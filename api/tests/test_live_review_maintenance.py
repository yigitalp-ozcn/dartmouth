"""Run only against an isolated test database: restoration preserves real data and previews never write."""
import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.db import conn, fetchone, init_schema
from app.main import app
from app.query import privacy
from app.seed import gen, maintenance, record

UTC = timezone.utc
REAL = "s-d702a5b5-47fc-49a0-96d5-3a573635730b"


def _session(c, site, sid, vid, at, *, synthetic=False):
    c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (vid, site, at))
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count,is_synthetic) "
              "VALUES (%s,%s,%s,%s,%s,'desktop',1,%s)", (sid, site, vid, at, at + timedelta(seconds=121), synthetic))
    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view','/')", (site, sid, vid, at))


@pytest.fixture
def sample_environment(tmp_path, monkeypatch):
    init_schema()
    # Never touches the normal DATA_DIR, even in the isolated test database.
    monkeypatch.setattr(maintenance, "DATA_DIR", tmp_path)
    monkeypatch.setattr(record, "DATA_DIR", tmp_path)
    monkeypatch.setattr(record, "TEMPLATES", tmp_path / "templates")
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('demo','Lina Studio','lina-studio.example') ON CONFLICT DO NOTHING")
        c.execute("DELETE FROM sessions WHERE id=%s", (REAL,))
        _session(c, "demo", REAL, "review-real-v", datetime.now(UTC))
        c.execute("INSERT INTO agent_threads (id,site_id,title) VALUES ('review-real-thread','demo','Keep this') ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO agent_messages (thread_id,role,content) VALUES ('review-real-thread','user','{\"text\":\"Keep this\"}')")
    folder = tmp_path / "recordings" / REAL
    folder.mkdir(parents=True)
    path = folder / "00000.json.gz"
    with gzip.open(path, "wt") as f:
        json.dump([{"type": 2, "timestamp": 1, "data": {}}], f)
    with conn() as c:
        c.execute("INSERT INTO recording_chunks VALUES (%s,0,now(),%s)", (REAL, str(path)))
        c.execute("UPDATE sessions SET has_recording=true,has_full_snapshot=true WHERE id=%s", (REAL,))
    yield tmp_path
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE id=%s", (REAL,))
        c.execute("DELETE FROM visitors WHERE id='review-real-v'")
        c.execute("DELETE FROM agent_threads WHERE id='review-real-thread'")


def _inventory(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_seed_twice_preserves_real_session_recording_and_conversation(sample_environment):
    before = _inventory(sample_environment)
    at = datetime.now(UTC)
    first = gen.run(False, now=at)
    second = gen.run(False, now=at)
    assert first["sessions"] == second["sessions"]
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic")["n"] == first["sessions"]
    assert fetchone("SELECT is_synthetic FROM sessions WHERE id=%s", (REAL,))["is_synthetic"] is False
    assert fetchone("SELECT 1 FROM recording_chunks WHERE session_id=%s", (REAL,))
    assert fetchone("SELECT count(*) n FROM agent_messages WHERE thread_id='review-real-thread'")["n"] == 1
    assert before == _inventory(sample_environment)
    assert q.get_site("demo")["is_sample"] is True
    assert q.meta_campaigns(q.Filters(site="demo"))["currency"] == "TRY"
    assert fetchone("SELECT count(*) n FROM events WHERE site_id='demo' AND type='purchase' AND props->>'currency' <> 'TRY'")["n"] == 0


def test_seed_preview_is_read_only_and_stale_manifest_rejected(sample_environment):
    templates = sample_environment / "templates" / "organic-browser" / "run0"
    templates.mkdir(parents=True)
    (templates / "meta.json").write_text(json.dumps({"first_ts": 1, "events": [], "duration_ms": 1000}), encoding="utf-8")
    with gzip.open(templates / "00000.json.gz", "wt") as f:
        json.dump([{"type": 2, "timestamp": 1, "data": {}}], f)
    before = _inventory(sample_environment)
    with conn() as c:
        before_db = maintenance._snapshot(c)
    plan = maintenance.preview()
    with conn() as c:
        assert maintenance._snapshot(c) == before_db
    assert _inventory(sample_environment) == before
    assert REAL in plan["preserve"]["real_sessions"]
    assert plan["other_sites_affected"] == 0
    assert not plan["warnings"]
    with conn() as c:
        c.execute("UPDATE sessions SET ended_at=ended_at+interval '1 second' WHERE id=%s", (REAL,))
    with pytest.raises(ValueError, match="stale"):
        maintenance.apply_manifest(plan)
    assert _inventory(sample_environment) == before
    changed = {**plan, "site": "someone-else"}
    with pytest.raises(ValueError, match="Invalid"):
        maintenance.apply_manifest(changed)


def test_retention_exempts_only_synthetic_sample_and_keeps_shared_visitor(tmp_path, monkeypatch):
    init_schema()
    monkeypatch.setattr(privacy, "DATA_DIR", tmp_path)
    now = datetime.now(UTC)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id IN ('review-sample','review-real')")
        c.execute("INSERT INTO sites (id,name,domain,is_sample) VALUES ('review-sample','T','t.example',true),('review-real','R','r.example',false)")
        _session(c, "review-sample", "review-synthetic", "review-shared", now - timedelta(days=500), synthetic=True)
        _session(c, "review-sample", "review-expired-real", "review-shared", now - timedelta(days=500))
        _session(c, "review-real", "review-real-synthetic", "review-other", now - timedelta(days=500), synthetic=True)
        for sid in ("review-synthetic", "review-expired-real", "review-real-synthetic"):
            directory = tmp_path / "recordings" / sid
            directory.mkdir(parents=True)
            chunk = directory / "0.json.gz"
            chunk.write_bytes(b"recording")
            c.execute("INSERT INTO recording_chunks VALUES (%s,0,%s,%s)", (sid, now, str(chunk)))
    try:
        preview = privacy.retention_preview("review-sample", now=now)
        assert preview == {"sessions": 1, "events": 1, "recordings": 1, "visitors": 0}
        assert privacy.apply_retention("review-sample", now=now) == preview
        assert fetchone("SELECT 1 FROM sessions WHERE id='review-synthetic'")
        assert (tmp_path / "recordings" / "review-synthetic" / "0.json.gz").exists()
        assert fetchone("SELECT 1 FROM visitors WHERE id='review-shared'")
        assert privacy.apply_retention("review-real", now=now)["sessions"] == 1
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id IN ('review-sample','review-real')")


def test_account_selection_controls_checklist_and_agent_readiness():
    init_schema()
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id='review-setup'")
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('review-setup','T','t.example')")
    client = TestClient(app)
    try:
        assert client.get("/api/agent/status?site=review-setup").json()["reason_code"] == "not_connected"
        with conn() as c:
            c.execute("INSERT INTO meta_connections (site_id,source,token_encrypted) VALUES ('review-setup','oauth','dummy-test-token')")
        step = next(s for s in q.setup("review-setup")["checklist"] if s["key"] == "meta")
        assert step["done"] is False and step["label"] == "Reklam hesabını seç"
        status = client.get("/api/agent/status?site=review-setup").json()
        assert status["ready"] is False and status["reason_code"] == "account_not_selected"
        with conn() as c:
            c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,is_selected) VALUES ('review-setup','a','Test',true)")
        assert next(s for s in q.setup("review-setup")["checklist"] if s["key"] == "meta")["done"] is True
        assert client.get("/api/agent/status?site=review-setup").json()["reason_code"] == "no_data"
        q.mark_setup("review-setup", "meta_skipped")
        with conn() as c:
            c.execute("UPDATE meta_ad_accounts SET is_selected=false WHERE site_id='review-setup'")
        assert next(s for s in q.setup("review-setup")["checklist"] if s["key"] == "meta")["done"] is True
        for page in ("journeys", "paths", "heatmap", "settings"):
            response = client.get("/api/agent/suggestions", params={"site": "review-setup", "page": page, "path": "/cart"}).json()
            assert all("reklam" not in question.lower() for question in response["questions"])
            if page == "heatmap":
                assert all("/cart" in question for question in response["questions"])
            if page == "settings":
                assert response["questions"] == []
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id='review-setup'")


def test_recordings_cannot_attach_to_real_sites():
    with pytest.raises(ValueError, match="synthetic demo"):
        record.attach("review-real")


def test_manifest_lists_protected_sessions_affected_ids_and_computed_other_sites(sample_environment):
    plan = maintenance.preview()
    protected = {p["id"]: p["events"] for p in plan["preserve"]["protected_sessions"]}
    assert protected[REAL] == 1  # found by query, with its event count
    affected = plan["snapshot"]["affected"]
    for table in ("sessions", "events", "findings", "meta_connections", "recording_chunks"):
        entry = affected[table]
        assert set(entry) == {"count", "ids", "ids_truncated", "ids_sha256"}
        assert len(entry["ids"]) <= maintenance.ID_SAMPLE_MAX
        assert entry["ids_truncated"] == (entry["count"] > len(entry["ids"]))
    assert REAL not in affected["sessions"]["ids"]  # real sessions are never in the replaced set
    assert plan["other_sites_affected"] == plan["other_sites"]["affected"] == 0
    assert plan["other_sites"]["rows"]["sessions"] == fetchone("SELECT count(*) n FROM sessions WHERE site_id<>'demo'")["n"]
    conversion = plan["meta_conversion"]
    assert conversion["to"] == {"source": "sample", "account": "Lina Studio Reklam Hesabı", "currency": "TRY",
                                "timezone": "Europe/Istanbul"}
    assert set(conversion["from"]) == {"source", "account", "currency", "timezone"}


def test_other_site_id_collision_is_counted_in_other_sites_affected(sample_environment):
    data = gen.generate(datetime.now(UTC))
    vid = next(iter(data["visitors"]))
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id='review-other'")
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('review-other','O','o.example')")
        c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,'review-other',now()) "
                  "ON CONFLICT (id) DO UPDATE SET site_id='review-other'", (vid,))
    try:
        assert maintenance.preview(data["as_of"])["other_sites_affected"] >= 1
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id='review-other'")


def test_ensure_demo_site_creates_a_sample_site():
    from app.db import using_connection
    from app.query.admin import ensure_demo_site

    class Rollback(Exception):
        pass

    init_schema()
    with conn() as c:
        try:
            with c.transaction():
                c.execute("DELETE FROM sites WHERE id='demo'")
                with using_connection(c):
                    ensure_demo_site()
                assert c.execute("SELECT is_sample FROM sites WHERE id='demo'").fetchone()["is_sample"] is True
                raise Rollback
        except Rollback:
            pass


def test_apply_reports_other_sites_and_finding_warnings_and_failure_is_clear(sample_environment, monkeypatch):
    templates = sample_environment / "templates" / "organic-browser" / "run0"
    templates.mkdir(parents=True)
    (templates / "meta.json").write_text(json.dumps({"first_ts": 1, "events": [], "duration_ms": 1000}), encoding="utf-8")
    with gzip.open(templates / "00000.json.gz", "wt") as f:
        json.dump([{"type": 2, "timestamp": 1, "data": {}}], f)
    plan = maintenance.preview()
    assert not plan["warnings"], plan["warnings"]
    result = maintenance.apply_manifest(plan)
    assert result["other_sites_affected"] == 0
    assert isinstance(result["findings_warnings"], list) and result["warnings"] == result["findings_warnings"]
    assert fetchone("SELECT 1 FROM recording_chunks WHERE session_id=%s", (REAL,))
    # A failure after the commit names the failed step and says that re-running with a fresh plan is safe.
    from app.seed import findings
    with monkeypatch.context() as patch:
        patch.setattr(findings, "seed_findings", lambda now: (_ for _ in ()).throw(RuntimeError("boom")))
        with pytest.raises(RuntimeError, match=r"committed.*sample findings.*boom.*idempotent"):
            maintenance.apply_manifest(maintenance.preview())
    maintenance.apply_manifest(maintenance.preview())  # re-running with a fresh plan succeeds
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND NOT is_synthetic")["n"] == 1


def _ids(c, table, condition="TRUE"):
    key = maintenance.ID_EXPR[table]
    return {r["k"] for r in c.execute(f"SELECT {key} AS k FROM {table} t WHERE {condition}")}


def test_seed_apply_changes_exactly_the_rows_listed_in_the_manifest(sample_environment):
    templates = sample_environment / "templates" / "organic-browser" / "run0"
    templates.mkdir(parents=True)
    (templates / "meta.json").write_text(json.dumps({"first_ts": 1, "events": [], "duration_ms": 1000}), encoding="utf-8")
    with gzip.open(templates / "00000.json.gz", "wt") as f:
        json.dump([{"type": 2, "timestamp": 1, "data": {}}], f)
    maintenance.apply_manifest(maintenance.preview())  # first run: makes the second one replace existing synthetic rows
    plan = maintenance.preview()
    assert not plan["warnings"], plan["warnings"]
    affected = plan["snapshot"]["affected"]
    with conn() as c:
        before = {t: _ids(c, t) for t in maintenance.TABLES}
        listed = {t: _ids(c, t, cond) for t, cond in maintenance.AFFECTED.items()}
    for table, ids in listed.items():  # the manifest describes exactly the rows that exist now
        assert affected[table]["count"] == len(ids), table
        assert set(affected[table]["ids"]) == (ids if not affected[table]["ids_truncated"] else set(affected[table]["ids"]))
        assert affected[table]["ids_sha256"] == _md5_of(ids), table
    assert affected["sessions"]["count"] > 0 and affected["events"]["count"] > 0
    maintenance.apply_manifest(plan)
    with conn() as c:
        after = {t: _ids(c, t) for t in maintenance.TABLES}
    for table in maintenance.TABLES:
        removed, added = before[table] - after[table], after[table] - before[table]
        if table in listed:
            assert removed <= listed[table], (table, sorted(removed - listed[table])[:5])  # only manifest rows disappear
            assert len(removed) <= affected[table]["count"], table
            assert (before[table] - listed[table]) <= after[table], table  # everything unlisted survives
        else:
            assert before[table] == after[table], table  # unlisted tables are untouched
    assert REAL in after["sessions"] and REAL not in listed["sessions"]
    assert "review-real-thread" in after["agent_threads"]
    # synthetic sessions are regenerated deterministically for the same day: same count as listed
    with conn() as c:
        assert c.execute("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic").fetchone()["n"] == affected["sessions"]["count"]


def _md5_of(ids):
    import hashlib
    return hashlib.md5(",".join(sorted(ids)).encode()).hexdigest()
