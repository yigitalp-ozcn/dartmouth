"""Data quality rules (contracts/metrics.md "Countable sessions", api.md "Site boundary") on fixture site 'dqtest'."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gzip
import json
import shutil
from datetime import date, datetime, timedelta, timezone

import pytest

from app import query as q
from app.config import DATA_DIR
from app.db import conn, fetchone, init_schema
from app.maintenance import cleanup

SITE = "dqtest"
UTC = timezone.utc
DAY = date(2026, 3, 10)  # Istanbul is UTC+3 all year (no DST)


def _sess(c, sid, start, *, pages=1, bot=False, test=False, device="desktop", browser="Chrome", rec=False, full=False,
          landing="https://dq.example/"):
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,browser,page_count,is_bot,is_test,"
              "has_recording,has_full_snapshot,landing_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
              (sid, SITE, "v" + sid, start, start, device, browser, pages, bot, test, rec, full, landing))
    if pages:
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view','/p')",
                  (SITE, sid, "v" + sid, start))


@pytest.fixture(scope="module", autouse=True)
def site():
    init_schema()
    t = datetime(DAY.year, DAY.month, DAY.day, 12, tzinfo=UTC)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'DQ','dq.example')", (SITE,))
        c.execute("INSERT INTO funnel_steps VALUES (%s,0,'landing','L','session',NULL)", (SITE,))
        c.execute("INSERT INTO funnel_steps VALUES (%s,1,'buy','B','event','purchase')", (SITE,))
        _sess(c, "dq-ok1", t, rec=True, full=True)
        _sess(c, "dq-ok2", t, rec=True, full=False)        # recording without full snapshot
        _sess(c, "dq-empty", t, pages=0)                  # no page view: not counted
        _sess(c, "dq-bot", t, bot=True, browser="curl")
        _sess(c, "dq-test", t, test=True)
        # 22:30 UTC on DAY is 01:30 on DAY+1 in Istanbul
        _sess(c, "dq-late", datetime(DAY.year, DAY.month, DAY.day, 22, 30, tzinfo=UTC))
    q.core.forget_site_tz(SITE)
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
    q.core.forget_site_tz(SITE)


F = q.Filters(site=SITE, date_from=DAY, date_to=DAY + timedelta(days=1))


def test_only_countable_sessions_are_counted():
    ov = q.overview(F)
    assert ov["cards"]["sessions"]["value"] == 3
    assert ov["low_data"] is True and ov["timezone"] == "Europe/Istanbul"
    assert ov["recording_rate"] == round(1 / 3, 4)
    assert q.sessions(F)["total"] == 3
    assert q.run_query(F, event="page_view")["total"] == 3
    assert {e["type"]: e["count"] for e in q.events_catalogue(F)} == {"page_view": 3}
    assert q.campaigns(F, "source")["rows"][0]["sessions"] == 3


def test_days_are_cut_in_site_timezone():
    ov = q.overview(F)
    assert [(s["date"], s["sessions"]) for s in ov["series"]] == [(str(DAY), 2), (str(DAY + timedelta(days=1)), 1)]
    r = q.run_query(F, event="page_view", granularity="day")
    assert [(row[0], row[2]) for row in r["rows"]] == [(str(DAY), 2), (str(DAY + timedelta(days=1)), 1)]
    with conn() as c:
        c.execute("UPDATE sites SET timezone='UTC' WHERE id=%s", (SITE,))
    q.core.forget_site_tz(SITE)
    try:
        ov = q.overview(F)
        assert [s["sessions"] for s in ov["series"]] == [3, 0]
    finally:
        with conn() as c:
            c.execute("UPDATE sites SET timezone='Europe/Istanbul' WHERE id=%s", (SITE,))
        q.core.forget_site_tz(SITE)


def test_low_data_flags():
    fu = q.funnel(F)
    assert fu["low_data"] is True and all(s["low_data"] for s in fu["steps"])
    assert q.run_query(F)["low_data"] is True and q.run_query(F)["sessions"] == 3


def test_recording_status_and_filter():
    rows = {r["id"]: r for r in q.sessions(F)["rows"]}
    assert rows["dq-ok1"]["recording"] == "ok" and rows["dq-ok2"]["recording"] == "missing"
    assert rows["dq-late"]["recording"] == "missing"
    assert {r["id"] for r in q.sessions(F, recording="missing")["rows"]} == {"dq-ok2", "dq-late"}
    with pytest.raises(ValueError):
        q.sessions(F, recording="nope")


def test_heatmap_pages_carry_device_clicks():
    with conn() as c:
        for i, w in enumerate((1440, 1440, 390)):
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,x,y,page_w) "
                      "VALUES (%s,'dq-ok1','vdq-ok1',%s,'click','/p',10,10,%s)",
                      (SITE, datetime(DAY.year, DAY.month, DAY.day, 12, i, tzinfo=UTC), w))
    try:
        p = next(p for p in q.heatmap_pages(F) if p["path"] == "/p")
        assert p == {"path": "/p", "views": 3, "clicks_mobile": 1, "clicks_desktop": 2}
    finally:
        with conn() as c:
            c.execute("DELETE FROM events WHERE session_id='dq-ok1' AND type='click'")


def test_cleanup_plan_and_apply():
    t = datetime(DAY.year, DAY.month, DAY.day, 12, tzinfo=UTC)
    d = DATA_DIR / "recordings"
    ids = ("dq-curl", "dq-diag-e2e-1", "dq-move", "dq-gone", "dq-chunk")
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id='dqother'")
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('dqother','Other','other.example')")
        _sess(c, "dq-curl", t, browser="curl")
        _sess(c, "dq-diag-e2e-1", t)
        _sess(c, "dq-move", t, landing="https://shop.other.example/store/", rec=True, full=True)
        c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES ('vdq-move',%s,%s)", (SITE, t))
        _sess(c, "dq-gone", t, landing="https://nowhere.example/", rec=True, full=True)
        _sess(c, "dq-chunk", t, rec=True, full=True)
    (d / "dq-gone").mkdir(parents=True, exist_ok=True)
    chunk = d / "dq-chunk" / "00000.json.gz"
    chunk.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(chunk, "wt", encoding="utf-8") as fh:
        json.dump([{"type": 4, "timestamp": 1}], fh)  # no full snapshot
    with conn() as c:
        c.execute("INSERT INTO recording_chunks (session_id,seq,first_ts,path) VALUES ('dq-chunk',0,%s,%s)",
                  (t, str(chunk.resolve())))
    try:
        p = cleanup.plan()
        mine = {k: {r["id"] for r in v if r["site_id"] == SITE} for k, v in p.items() if k != "sites"}
        assert {"dq-curl", "dq-bot", "dq-diag-e2e-1", "dq-gone"} <= mine["delete"]
        assert "dq-move" not in mine["delete"] and mine["move"] == {"dq-move"}
        assert next(r for r in p["move"] if r["id"] == "dq-move")["target"] == "dqother"
        assert "dq-chunk" in mine["snap_off"] and "dq-ok2" not in mine["snap_off"]
        assert "dq-move" in cleanup.report(p)
        cleanup.apply({k: ([r for r in v if r["site_id"] == SITE] if k != "sites" else v) for k, v in p.items()})
        gone = {r: fetchone("SELECT 1 FROM sessions WHERE id=%s", (r,)) for r in ("dq-curl", "dq-diag-e2e-1", "dq-gone")}
        assert all(v is None for v in gone.values())
        assert not (d / "dq-gone").exists()
        assert fetchone("SELECT site_id FROM sessions WHERE id='dq-move'")["site_id"] == "dqother"
        assert fetchone("SELECT count(*) AS n FROM events WHERE session_id='dq-move' AND site_id='dqother'")["n"] == 1
        assert fetchone("SELECT site_id FROM visitors WHERE id='vdq-move'")["site_id"] == "dqother"
        assert not fetchone("SELECT has_full_snapshot FROM sessions WHERE id='dq-chunk'")["has_full_snapshot"]
    finally:
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE id = ANY(%s)", (list(ids),))
            c.execute("DELETE FROM sites WHERE id='dqother'")
        shutil.rmtree(d / "dq-chunk", ignore_errors=True)
        shutil.rmtree(d / "dq-gone", ignore_errors=True)
