"""Page-instance semantics and review-first historical cleanup."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app.pageviews import canonical_timeline, instance_keys
from app.maintenance import scroll_duplicates as cleanup
from app.db import conn, init_schema


def event(index, kind, path="/", depth=None, page=None):
    return {"id": index, "session_id": "s", "ts": index, "type": kind, "path": path,
            "scroll_pct": depth, "props": {"page_view_id": page} if page else {}}


def test_canonical_scroll_uses_instances_and_preserves_revisits():
    events = [event(1, "scroll", depth=100),  # no boundary: never silently merge
              event(2, "page_view"), event(3, "scroll", depth=25), event(4, "click"),
              event(5, "scroll", depth=100), event(6, "scroll", depth=100),
              event(7, "page_view", "/other"), event(8, "scroll", "/other", 50),
              event(9, "page_view"), event(10, "scroll", depth=25)]
    visible = canonical_timeline(events)
    assert [e["id"] for e in visible] == [1, 2, 4, 5, 7, 8, 9, 10]
    assert instance_keys(events)[5] != instance_keys(events)[9]


def test_explicit_instances_support_interleaved_tabs():
    events = [event(1, "page_view", page="a"), event(2, "page_view", page="b"),
              event(3, "scroll", depth=25, page="a"), event(4, "scroll", depth=100, page="b"),
              event(5, "scroll", depth=50, page="a")]
    assert [e["id"] for e in canonical_timeline(events)] == [1, 2, 4, 5]


def test_manifest_only_lists_proven_equal_lower_depths():
    events = [event(1, "scroll", depth=100), event(2, "page_view"),
              event(3, "scroll", depth=50), event(4, "scroll", depth=50),
              event(5, "scroll", depth=25), event(6, "scroll", depth=100),
              event(7, "page_view"), event(8, "scroll", depth=25)]
    manifest = cleanup.build_manifest(events, [], [])
    assert [e["id"] for e in manifest["candidates"]] == [4, 5]
    assert manifest["ambiguous_event_ids"] == [1]
    assert manifest["counters"] == [{"session_id": "s", "before": 8, "after": 6}]
    changed = [dict(e) for e in events]
    changed[-1]["scroll_pct"] = 50
    assert cleanup.build_manifest(changed, [], [])["fingerprint"] != manifest["fingerprint"]


def test_reviewed_cleanup_rejects_stale_snapshot_and_preserves_recording(monkeypatch):
    """All fixture writes and cleanup changes are rolled back, even on assertion failure."""
    sid = "scroll-review-" + uuid.uuid4().hex
    now = datetime.now(timezone.utc) - timedelta(minutes=2)
    init_schema()
    with conn() as c, c.transaction(force_rollback=True):
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('demo','Test demo','demo.example') ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count,event_count,is_synthetic) "
                  "VALUES (%s,'demo',%s,%s,%s,'desktop',1,3,false)", (sid, sid, now, now))
        for index, (kind, depth) in enumerate((("page_view", None), ("scroll", 100), ("scroll", 100))):
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,scroll_pct) "
                      "VALUES ('demo',%s,%s,%s,%s,'/cleanup',%s)",
                      (sid, sid, now + timedelta(seconds=index), kind, depth))
        c.execute("INSERT INTO recording_chunks (session_id,seq,first_ts,path) VALUES (%s,0,%s,'fixture-not-a-file')", (sid, now))

        @contextmanager
        def same_connection():
            yield c
        monkeypatch.setattr(cleanup, "conn", same_connection)
        reviewed = json.loads(json.dumps(cleanup.plan(c), default=str))
        assert any(row["session_id"] == sid for row in reviewed["candidates"])
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES ('demo',%s,%s,%s,'click','/cleanup')",
                  (sid, sid, now + timedelta(seconds=5)))
        with pytest.raises(ValueError, match="stale"):
            cleanup.apply_manifest(reviewed)
        assert c.execute("SELECT count(*) AS n FROM events WHERE session_id=%s", (sid,)).fetchone()["n"] == 4
        fresh = cleanup.plan(c)
        result = cleanup.apply_manifest(fresh)
        assert result["remaining"]["summary"]["duplicates"] == 0
        assert c.execute("SELECT event_count,is_synthetic FROM sessions WHERE id=%s", (sid,)).fetchone() == {
            "event_count": 3, "is_synthetic": False}
        assert c.execute("SELECT count(*) AS n FROM recording_chunks WHERE session_id=%s", (sid,)).fetchone()["n"] == 1


def test_cleanup_preview_to_apply_equality(monkeypatch):
    """Deleted ids == manifest candidates; per-session event counters after apply == manifest 'after'.
    Everything is rolled back."""
    tag = uuid.uuid4().hex[:8]
    now = datetime.now(timezone.utc) - timedelta(minutes=5)
    init_schema()
    with conn() as c, c.transaction(force_rollback=True):
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('demo','Test demo','demo.example') ON CONFLICT DO NOTHING")
        shapes = {"dup": (("page_view", None), ("scroll", 50), ("scroll", 50), ("scroll", 25), ("click", None)),
                  "dup2": (("page_view", None), ("scroll", 100), ("scroll", 100)),
                  "clean": (("page_view", None), ("scroll", 25), ("scroll", 50), ("click", None))}
        for name, events in shapes.items():
            sid = f"scroll-eq-{tag}-{name}"
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count,event_count,is_synthetic) "
                      "VALUES (%s,'demo',%s,%s,%s,'desktop',1,%s,false)", (sid, sid, now, now, len(events)))
            for i, (kind, depth) in enumerate(events):
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,scroll_pct) "
                          "VALUES ('demo',%s,%s,%s,%s,'/eq',%s)", (sid, sid, now + timedelta(seconds=i), kind, depth))

        @contextmanager
        def same_connection():
            yield c
        monkeypatch.setattr(cleanup, "conn", same_connection)
        manifest = json.loads(json.dumps(cleanup.plan(c), default=str))
        mine = [r for r in manifest["candidates"] if r["session_id"].startswith(f"scroll-eq-{tag}-")]
        assert len(mine) == 3 and all(not r["session_id"].endswith("clean") for r in mine)
        all_ids = sorted(r["id"] for r in manifest["candidates"])
        events_before = {r["id"] for r in c.execute("SELECT id FROM events WHERE site_id='demo'")}
        result = cleanup.apply_manifest(manifest)
        events_after = {r["id"] for r in c.execute("SELECT id FROM events WHERE site_id='demo'")}
        assert result["deleted_event_ids"] == all_ids
        assert events_before - events_after == set(all_ids) and not events_after - events_before
        for counter in manifest["counters"]:
            actual = c.execute("SELECT s.event_count AS stored, (SELECT count(*) FROM events e WHERE e.session_id=s.id) AS n "
                               "FROM sessions s WHERE s.id=%s", (counter["session_id"],)).fetchone()
            assert actual["n"] == counter["after"] and actual["stored"] == counter["after"], counter
        untouched = c.execute("SELECT event_count FROM sessions WHERE id=%s", (f"scroll-eq-{tag}-clean",)).fetchone()
        assert untouched["event_count"] == 4
        assert result["remaining"]["summary"]["duplicates"] == 0
