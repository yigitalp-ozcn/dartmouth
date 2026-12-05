"""Metric tests on a tiny hand-built fixture site 'qtest' (cleaned up afterwards)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timedelta, timezone

import pytest

from app import query as q
from app.db import conn, init_schema

SITE = "qtest"
UTC = timezone.utc


@pytest.fixture(scope="module", autouse=True)
def fixture_site():
    init_schema()
    now = datetime.now(UTC).replace(hour=1, minute=0, second=0, microsecond=0)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'Q','q.example','UTC')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,sort) VALUES (%s,'Receipt','page',%s,2)",
                  (SITE, "/order_done/100%/"))
        for i, (k, n, kind, m) in enumerate([("landing", "L", "session", None), ("product", "P", "event", "view_item"),
                                               ("cart", "C", "event", "add_to_cart"), ("purchase", "B", "event", "purchase"),
                                               ("receipt", "R", "page", "/order_done/100%/")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (SITE, i, k, n, kind, m))
        n = 0
        # q1: 40 sessions, 4 purchases (3 mobile-ish) ; q2: 40 sessions 12 purchases ; q3: 10 sessions 0 purchases
        for aid, total, buys in (("q1", 40, 4), ("q2", 40, 12), ("q3", 10, 0)):
            for i in range(total):
                n += 1
                sid = f"qs{n}"
                start = now + timedelta(minutes=n)
                device = "mobile" if i % 2 == 0 else "desktop"
                vid = f"qv{i}"  # Returning visitors can visit more than one campaign.
                c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                          (vid, SITE, start))
                campaign = "Kış" if aid != "q3" else "none"
                if aid == "q3" and i == 0:
                    campaign = "(yok)"
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,utm_campaign,source,device,browser,page_count) "
                          "VALUES (%s,%s,%s,%s,%s,%s,%s,'meta',%s,'Chrome',1)",
                          (sid, SITE, vid, start, start + timedelta(seconds=60), aid, campaign, device))
                evs = ["page_view", "view_item"]
                if i < buys:
                    evs += ["add_to_cart", "purchase", "purchase"]
                for k, t in enumerate(evs):
                    path = {1: "/order_done/100%/a", 2: "/orderXdone/100%/b", 3: "/order_done/100X/c"}.get(n, "/p")
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,ad_id,device) "
                              "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                              (SITE, sid, vid, start + timedelta(seconds=k), t, path, aid, device))
        # one organic session without ad (purchase)
        n += 1
        start = now + timedelta(minutes=n)
        c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s)", (f"qv{n}", SITE, start))
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,page_count) VALUES "
                  "(%s,%s,%s,%s,%s,'google','desktop',1)", (f"qs{n}", SITE, f"qv{n}", start, start))
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'purchase','/')",
                  (SITE, f"qs{n}", f"qv{n}", start))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


F = q.Filters(site=SITE, date_from=datetime.now(UTC).date(), date_to=datetime.now(UTC).date())


def test_campaign_metrics_and_missing_values():
    rows = q.campaigns(F, "ad_id")["rows"]
    by = {r["key"]: r for r in rows}
    assert by["q1"] == {"key": "q1", "visitors": 40, "sessions": 40, "goal_sessions": 4, "cvr": 0.1,
                       "low_data": False}
    assert by["q2"]["cvr"] == 0.3
    assert by[None]["sessions"] == by[None]["goal_sessions"] == 1
    assert len(q.sessions(F.with_(missing=("utm_campaign",)))["rows"]) == 1
    assert q.sessions(F.with_(utm_campaign="none"))["total"] == 9
    with pytest.raises(ValueError):
        q.campaigns(F, "unknown")


def test_overview_consistency():
    ov = q.overview(F)
    assert ov["cards"]["visitors"]["value"] == 41
    assert ov["sources"] == q.campaigns(F, "source")["rows"]
    assert ov["campaigns"] == q.campaigns(F, "utm_campaign")["rows"]
    assert ov["campaigns"][0] == {"key": "Kış", "visitors": 40, "sessions": 80, "goal_sessions": 16, "cvr": 0.2,
                                  "low_data": False}
    assert sum(r["sessions"] for r in ov["series"]) == ov["cards"]["sessions"]["value"] == 91
    assert sum(r["goal_sessions"] for r in ov["series"]) == ov["cards"]["goal_sessions"]["value"] == 17
    assert ov["cards"]["cvr"]["prev"] == 0.0 and ov["cards"]["cvr"]["delta_pct"] is None


def test_funnel_and_sessions():
    fu = q.funnel(F)
    assert fu["steps"][0]["count"] == 91 and fu["steps"][3]["count"] == 17
    assert q.sessions(F, reached="cart", not_reached="purchase")["total"] == 0
    assert q.sessions(F, goal_reached=True)["total"] == 17


def test_compare_matrix():
    cmp = q.compare(F, "ad", "device")
    tot = sum(c["sessions"] for c in cmp["cells"])
    assert tot == cmp["total"]["sessions"] == 91
    cell = next(c for c in cmp["cells"] if c["row"] == "q3" and c["col"] == "mobile")
    assert cell["low_data"] is True


def test_campaign_comparison():
    cmp = q.compare(F, "utm_campaign", "device", "visitors")
    assert cmp["total"]["value"] == 41
    assert {r["key"] for r in cmp["rows"]} == {"Kış", "none", "(yok)", None}
    for cell in cmp["cells"]:
        f = F.with_(device=cell["col"], utm_campaign=cell["row"],
                    missing=("utm_campaign",) if cell["row"] is None else ())
        assert q.sessions(f)["total"] == cell["sessions"]


def test_empty_site_setup():
    site = q.create_site("New", "shop.example")
    try:
        f = q.Filters(site=site["id"])
        assert q.overview(f)["goal"] is None
        assert q.campaigns(f)["rows"] == []
        assert all(not step["done"] for step in q.setup(f.site)["checklist"])
        q.create_goal(f.site, "Buy", "event", "purchase", True)
        assert q.setup(f.site)["checklist"] == [
            {"key": "snippet", "label": "Takip kodunu kur", "done": False},
            {"key": "goal", "label": "Hedef tanımla", "done": True},
            {"key": "meta", "label": "Meta hesabını bağla", "done": False},
            {"key": "url_params", "label": "URL parametrelerini kopyala", "done": False},
        ]
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id=%s", (site["id"],))


def test_query_whitelist():
    ok = q.run_query(F, event="purchase", measure="sessions", breakdown="ad")
    assert ok["total"] == 17
    day = q.run_query(F, event="purchase", granularity="day", filters=[{"field": "device", "op": "in", "value": ["mobile"]}])
    assert day["rows"][0][0] == str(F.date_from)
    for bad in ({"filters": [{"field": "password", "op": "eq", "value": "x"}]},
                {"filters": [{"field": "device", "op": "like", "value": "x"}]},
                {"breakdown": "id; DROP TABLE x"}, {"measure": "sum"}):
        with pytest.raises(ValueError):
            q.run_query(F, **bad)


def test_report_keeps_missing_and_literal_campaign_separate():
    result = q.run_query(F, measure="sessions", breakdown="utm_campaign")
    assert {row[1]: row[2] for row in result["rows"]} == {"Kış": 80, "none": 9, "(yok)": 1, None: 1}
    assert result["total"] == 91


def test_page_goal_and_funnel_step_use_literal_prefix():
    goal = next(g for g in q.list_goals(SITE) if g["name"] == "Receipt")
    f = F.with_(goal_id=goal["id"])
    assert q.overview(f)["cards"]["goal_sessions"]["value"] == 1
    assert q.funnel(f)["steps"][-1]["count"] == 1
    assert [row["id"] for row in q.sessions(f, reached="receipt")["rows"]] == ["qs1"]


def test_sessions_total_when_offset_is_past_filtered_rows():
    f = F.with_(device="mobile", ad_id="q1")
    r = q.sessions(f, goal_reached=True, offset=50)
    assert r["rows"] == [] and r["total"] == 2


def test_funnel_without_steps_is_empty():
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('qnosteps','Q','q2.example')")
    try:
        f = q.Filters(site="qnosteps")
        assert q.funnel(f) == {"steps": [], "breakdown": [], "low_data": True}
        assert q.funnel(f, "device") == {"steps": [], "breakdown": [], "low_data": True}
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id='qnosteps'")


def test_click_heatmap_ignores_rage_clicks():
    from datetime import datetime
    with conn() as c:
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count) "
                  "VALUES ('qhm',%s,'qv',%s,%s,'mobile',1)", (SITE, datetime.now(UTC), datetime.now(UTC)))
        for t in ("click", "rage_click"):
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,x,y,page_w,device) "
                      "VALUES (%s,'qhm','qv',now(),%s,'/hm',100,100,390,'mobile')", (SITE, t))
    try:
        r = q.heatmap_clicks(F.with_(date_from=None), "/hm", "mobile", 390, 800)
        assert r["total"] == 1
    finally:
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE id='qhm'")


def test_heatmap_groups_text_href_and_scroll_per_visit():
    from psycopg.types.json import Jsonb
    from app.query.heatmap import heatmap_scroll
    sid = "qhm-instances"
    now = datetime.now(UTC) - timedelta(minutes=5)
    with conn() as c:
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count) "
                  "VALUES (%s,%s,'qv',%s,%s,'desktop',2)", (sid, SITE, now, now))
        rows = [("page_view", None, None, {}, None),
                ("click", "Kaban", 100, {"href": "/kaban"}, None),
                ("click", " Triko  Kazak ", 300, {"href": "/triko"}, None),
                ("click", "Kaban", 110, {"href": "/kaban-2"}, None),
                ("rage_click", "Kaban", 100, {"href": "/kaban"}, None),
                ("scroll", None, None, {}, 100),
                ("page_view", None, None, {}, None),
                ("scroll", None, None, {}, 25)]
        for index, (kind, text, x, props, depth) in enumerate(rows):
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,selector,text,x,y,page_w,device,scroll_pct,props) "
                      "VALUES (%s,%s,'qv',%s,%s,'/hm-visit','a.card',%s,%s,100,1440,'desktop',%s,%s)",
                      (SITE, sid, now + timedelta(seconds=index), kind, text, x, depth, Jsonb(props)))
    try:
        result = q.heatmap_clicks(F.with_(date_from=None), "/hm-visit", "desktop", 1440, 1200)
        assert result["total"] == 3 and len(result["elements"]) == 3
        assert len({row["key"] for row in result["elements"]}) == 3
        assert {row["text"] for row in result["elements"]} == {"Kaban", "Triko Kazak"}
        assert all(row["clicks"] == 1 for row in result["elements"])
        assert sum(row["rage"] for row in result["elements"]) == 1
        scroll = heatmap_scroll(F.with_(date_from=None), "/hm-visit", "desktop")
        assert scroll["views"] == 2
        assert next(b for b in scroll["bands"] if b["from_pct"] == 50)["reach"] == 0.5
    finally:
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE id=%s", (sid,))


def test_query_api_validation_and_limits():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    base = {"site": SITE}
    for flt in ({"field": "device", "op": "eq"}, {"field": "device", "op": "eq", "value": None},
                {"field": "device", "op": "eq", "value": ["a"]}, {"field": ["x"], "op": "eq", "value": "a"},
                {"field": {"a": 1}, "op": "eq", "value": "a"}, {"field": "device", "op": ["eq"], "value": "a"},
                {"field": "device", "op": "in", "value": "mobile"}):
        assert c.post("/api/query", json={**base, "filters": [flt]}).status_code == 422, flt
    assert c.post("/api/query", json={**base, "filters": [{"field": "device", "op": "eq", "value": "mobile"}]}).status_code == 200
    assert c.post("/api/query", json={**base, "measure": "bogus"}).status_code == 400


def test_recording_id_and_site_scoping():
    assert q.recording("..") is None and q.recording(".") is None
    assert q.recording("nonexistent", SITE) is None


def test_goal_scoping_by_site():
    g = q.create_goal(SITE, "Tmp", "event", "tmp_ev")
    try:
        assert q.update_goal(g["id"], site="other-site", name="x") is None
        assert q.delete_goal(g["id"], "other-site") is False
        assert q.update_goal(g["id"], site=SITE, name="Tmp2")["name"] == "Tmp2"
    finally:
        q.delete_goal(g["id"], SITE)


def test_heatmap_scroll_counts_view_outside_date_and_device_window():
    """The page-view boundary is computed over the session's whole event stream: the page_view lies before the
    selected period (and its event row carries another device label) while the scroll is inside; the view must still
    get its depth, not 0."""
    from psycopg.types.json import Jsonb
    from app.query.heatmap import heatmap_scroll
    sid = "qhm-window"
    today = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)
    with conn() as c:
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count) "
                  "VALUES (%s,%s,'qv',%s,%s,'desktop',1)", (sid, SITE, today, today))
        for ts, kind, depth, dev in ((today - timedelta(days=2), "page_view", None, "mobile"),
                                     (today, "scroll", 80, "desktop")):
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,device,scroll_pct,props) "
                      "VALUES (%s,%s,'qv',%s,%s,'/hm-window',%s,%s,%s)", (SITE, sid, ts, kind, dev, depth, Jsonb({})))
    try:
        r = heatmap_scroll(F, "/hm-window", "desktop")
        assert r["views"] == 1
        assert next(b for b in r["bands"] if b["from_pct"] == 70)["reach"] == 1.0
        assert next(b for b in r["bands"] if b["from_pct"] == 90)["reach"] == 0.0
    finally:
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE id=%s", (sid,))


def test_automatic_domains_follow_public_api_url(monkeypatch):
    from app.query.admin import automatic_domains
    monkeypatch.setenv("PUBLIC_API_URL", "https://demo.postclick.example")
    monkeypatch.setenv("STORE_URL", "http://store.internal:8080")
    assert automatic_domains("demo") == ["demo.postclick.example"]
    assert automatic_domains(SITE) == []
    monkeypatch.setenv("PUBLIC_API_URL", "")
    assert automatic_domains("demo") == []
    monkeypatch.delenv("PUBLIC_API_URL")
    assert automatic_domains("demo") == []
    assert automatic_domains(SITE) == []
