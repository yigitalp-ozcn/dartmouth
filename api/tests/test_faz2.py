"""Faz 2: error groups, spike alerts, session moments, session summary, heatmap comparison and the three agent tools.
Hand-built sites; every expected number is worked out in the comments."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app import config, query as q
from app.agent import model as M, summary as S, tools as T
from app.db import conn, fetchone
from app.heatmap import snapshot
from app.main import app
from app.query import alerts as AL
from app.query.cohort import z_test
from app.query.heatmap import _band

UTC = timezone.utc
client = TestClient(app)


def new_site(prefix: str, goal: str | None = "purchase") -> str:
    site = f"{prefix}-{uuid.uuid4().hex[:8]}"
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,%s,%s,'UTC')", (site, site, f"{site}.example"))
        if goal:
            c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event',%s,true,1)",
                      (site, goal))
    return site


def drop(site: str):
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (site,))


def add_session(c, site, sid, t, ad=None, device="mobile", browser="Safari", dur=60):
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,browser,page_count) "
              "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1)", (sid, site, "v-" + sid, t, t + timedelta(seconds=dur), ad,
                                                        "meta" if ad else "direct", device, browser))


def ev(c, site, sid, t, type_, **kw):
    cols = ["site_id", "session_id", "visitor_id", "ts", "type"] + list(kw)
    vals = [site, sid, "v-" + sid, t, type_] + [json.dumps(v) if k == "props" else v for k, v in kw.items()]
    c.execute(f"INSERT INTO events ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))})", vals)


# ====================================================================== error groups
@pytest.fixture(scope="module")
def err_site():
    """40 sessions on one day. JS 'TypeError: x' at /a.js:10 in sessions 0..11 (file with ?v=1 and ?v=2: one group;
    session 0 has it twice -> 13 events). API GET /api/cart/<id> -> 500 in sessions 20..24 (ids 123 / 456: one group)."""
    site = new_site("err")
    d = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    with conn() as c:
        for k in range(40):
            sid = f"{site}-{k}"
            add_session(c, site, sid, d, ad="A" if k % 2 else None, device="mobile" if k < 30 else "desktop")
            ev(c, site, sid, d, "page_view", path="/")
            if k < 12:
                ev(c, site, sid, d + timedelta(seconds=5), "js_error",
                   props={"message": "TypeError: x", "file": f"/a.js?v={1 + k % 2}", "line": 10})
            if k == 0:
                ev(c, site, sid, d + timedelta(seconds=6), "js_error", props={"message": "TypeError: x", "file": "/a.js", "line": 10})
            if 20 <= k < 25:
                ev(c, site, sid, d + timedelta(seconds=5), "api_error",
                   props={"method": "get", "path": f"/api/cart/{123 if k % 2 else 456}", "status": 500})
    yield site, d.date()
    drop(site)


def test_error_groups_hand_computed(err_site):
    site, day = err_site
    r = q.errors(q.Filters(site=site, date_from=day, date_to=day))
    assert r["total_sessions"] == 40 and r["error_sessions"] == 17 and not r["low_data"]
    js, api = r["groups"]
    assert js["kind"] == "js" and js["message"] == "TypeError: x" and js["file"] == "/a.js" and js["line"] == 10
    assert js["sessions"] == 12 and js["events"] == 13 and js["share"] == 0.3
    assert js["devices"] == {"mobile": 12} and js["browsers"] == {"Safari": 12}
    assert {a["ad_id"]: a["sessions"] for a in js["ads"]} == {"A": 6}        # odd sessions 1..11
    assert len(js["sample_sessions"]) == 5 and js["condition"] == {"error_group": js["id"]}
    assert api["kind"] == "api" and api["method"] == "GET" and api["path"] == "/api/cart/:id" and api["status"] == 500
    assert api["sessions"] == 5 and api["share"] == 0.125 and api["message"] is None


def test_error_group_filter_and_impact(err_site):
    site, day = err_site
    f = q.Filters(site=site, date_from=day, date_to=day)
    gid = q.errors(f)["groups"][0]["id"]
    assert q.sessions(f, error_group=gid)["total"] == 12
    imp = q.impact(f, {"error_group": gid})
    assert imp["matched"]["sessions"] == 12 and imp["others"]["sessions"] == 28
    with pytest.raises(ValueError):
        q.impact(f, {"error_group": "not-an-id"})
    res = client.get("/api/errors", params={"site": site, "from": day.isoformat(), "to": day.isoformat()})
    assert res.status_code == 200 and len(res.json()["groups"]) == 2
    res = client.get("/api/sessions", params={"site": site, "from": day.isoformat(), "to": day.isoformat(), "error_group": gid})
    assert res.json()["total"] == 12


def test_error_groups_low_data(err_site):
    site, day = err_site
    r = q.errors(q.Filters(site=site, date_from=day, date_to=day, device="desktop"))   # 10 sessions, no errors
    assert r["total_sessions"] == 10 and r["low_data"] and r["groups"] == []


# ====================================================================== spike alerts
def test_spike_boundaries():
    assert AL.spike(10, 0.31, 0.1)
    assert not AL.spike(9, 0.9, 0.1)          # fewer than 10 affected
    assert not AL.spike(10, 0.3, 0.1)         # exactly 3 x baseline is not more than 3 x
    assert AL.spike(10, 0.01, 0.0)            # no baseline: any rate with 10 affected


@pytest.fixture
def alert_site():
    """Now = 12:30 UTC. Last hour: 20 sessions with events, 10 with JS 'Boom' (rate 0.5) and 9 with API POST /x 503
    (rate 0.45, too few). Each of the 7 previous days, same hour: 20 sessions, 1 'Boom' (0.05) -> baseline 0.05,
    0.5 > 0.15 -> one error_spike. Frustration: 12 sessions ended 60 min ago, 11 scored 45 (rate 0.917) vs 1 / 12 on
    earlier days (0.083) -> frustration_spike."""
    site = new_site("alr")
    now = datetime.now(UTC).replace(hour=12, minute=30, second=0, microsecond=0)
    with conn() as c:
        for day in range(8):
            t = now - timedelta(days=day, minutes=20)
            for k in range(20):
                sid = f"{site}-{day}-{k}"
                add_session(c, site, sid, t)
                ev(c, site, sid, t, "page_view", path="/")
                if (day == 0 and k < 10) or (day > 0 and k == 0):
                    ev(c, site, sid, t, "js_error", props={"message": "Boom", "file": "/b.js", "line": 1})
                if day == 0 and 10 <= k < 19:
                    ev(c, site, sid, t, "api_error", props={"method": "POST", "path": "/x", "status": 503})
            te = now - timedelta(days=day, minutes=60)
            for k in range(12):
                sid = f"{site}-f{day}-{k}"
                fr = k < 11 if day == 0 else k == 0
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count,"
                          "frustration_score,frustration_at) VALUES (%s,%s,%s,%s,%s,'mobile',1,%s,%s)",
                          (sid, site, "v" + sid, te - timedelta(minutes=2), te, 45 if fr else 0, te))
    yield site, now
    drop(site)


def test_alert_checks_and_quiet_period(alert_site):
    site, now = alert_site
    errs = AL.check_errors(site, now)
    assert [a["data"]["message"] for a in errs] == ["Boom"]
    a = errs[0]["data"]
    assert a["affected"] == 10 and a["base"] == 20 and a["rate"] == 0.5 and a["baseline"] == 0.05   # the 12 frustration sessions have no events
    fr = AL.check_frustration(site, now)
    assert len(fr) == 1 and fr[0]["data"]["affected"] == 11 and fr[0]["data"]["base"] == 12
    assert AL.check_site(site, now, daily=False) == 2
    assert AL.check_site(site, now, daily=False) == 0                         # same window: no duplicate
    assert AL.check_site(site, now + timedelta(hours=1), daily=False) == 0     # within 6 hours: quiet
    lst = AL.list_alerts(site, now)
    assert lst["unread"] == 2 and {x["kind"] for x in lst["alerts"]} == {"error_spike", "frustration_spike"}


def test_alert_routes(alert_site):
    site, now = alert_site
    AL.check_site(site, now, daily=False)
    r = client.get("/api/alerts", params={"site": site})
    ids = [x["id"] for x in r.json()["alerts"]]
    assert r.status_code == 200 and r.json()["unread"] == 2
    assert client.post("/api/alerts/read", params={"site": site}, json={"ids": ids[:1]}).json() == {"updated": 1}
    other = new_site("alo")
    try:
        assert client.post("/api/alerts/read", params={"site": other}, json={"ids": ids}).json() == {"updated": 0}
    finally:
        drop(other)
    assert client.post("/api/alerts/read", params={"site": site}).json() == {"updated": 1}
    assert client.get("/api/alerts", params={"site": site}).json()["unread"] == 0
    assert client.get("/api/alerts", params={"site": "nope-" + uuid.uuid4().hex}).status_code == 404
    assert client.post("/api/alerts/read", params={"site": "nope-" + uuid.uuid4().hex}).status_code == 404


# ====================================================================== moments and summary
@pytest.fixture
def one_session():
    site = new_site("mom")
    t = datetime.now(UTC) - timedelta(hours=2)
    sid = f"{site}-s"
    with conn() as c:
        add_session(c, site, sid, t, dur=40)
        ev(c, site, sid, t, "page_view", path="/")
        ev(c, site, sid, t + timedelta(seconds=3), "rage_click", path="/", selector="button#go", props={"count": 4})
        ev(c, site, sid, t + timedelta(seconds=8), "page_view", path="/cart")
        ev(c, site, sid, t + timedelta(seconds=10), "add_to_cart", path="/cart")
        ev(c, site, sid, t + timedelta(seconds=12), "js_error", path="/cart", props={"message": "Oops", "file": "/c.js", "line": 3})
        ev(c, site, sid, t + timedelta(seconds=20), "purchase", path="/cart")
        ev(c, site, sid, t + timedelta(seconds=25), "purchase", path="/cart")
    yield site, sid
    drop(site)


def test_moments(one_session):
    site, sid = one_session
    d = q.session_detail(sid, site)
    got = [(m["t_ms"], m["kind"]) for m in d["moments"]]
    # first page view is not a marker; only the first purchase is the goal
    assert got == [(3000, "frustration"), (8000, "page"), (10000, "cart"), (12000, "error"), (20000, "goal")]


class Fake(GenericFakeChatModel):
    pass


def test_summary_model_cache_and_guard(one_session, monkeypatch):
    site, sid = one_session
    ok = "Ziyaretçi mobil cihazdan geldi, sepete ekledi ve satın aldı."
    r = S.summarize(sid, site, model=Fake(messages=iter([AIMessage(content=ok)])))
    assert r == {**r, "text": ok, "source": "model"}
    assert S.cached(sid, site)["text"] == ok
    boom = Fake(messages=iter([]))                       # would fail if it were called: the cache answers
    assert S.summarize(sid, site, model=boom)["text"] == ok


def test_summary_correction_then_template(one_session):
    site, sid = one_session
    bad, good = "Ziyaretçi 345 saniye kaldı.", "Ziyaretçi 40 saniye kaldı ve satın aldı."
    r = S.summarize(sid, site, model=Fake(messages=iter([AIMessage(content=bad), AIMessage(content=good)])))
    assert r["source"] == "corrected" and r["text"] == good
    with conn() as c:
        c.execute("DELETE FROM session_summaries WHERE session_id=%s", (sid,))
    r = S.summarize(sid, site, model=Fake(messages=iter([AIMessage(content=bad), AIMessage(content="Hâlâ 999.")])))
    assert r["source"] == "template" and "345" not in r["text"] and "Hedefe ulaştı." in r["text"]
    assert S.cached(sid, site) is None                   # the template is not cached


def test_summary_routes(one_session, monkeypatch):
    site, sid = one_session
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    assert client.post(f"/api/sessions/{sid}/summary", params={"site": site}).status_code == 409
    g = client.get(f"/api/sessions/{sid}/summary", params={"site": site}).json()
    assert g == {"available": False, "summary": None}
    other = new_site("mo2")
    try:
        assert client.get(f"/api/sessions/{sid}/summary", params={"site": other}).status_code == 404
    finally:
        drop(other)
    monkeypatch.setattr(config, "LLM_API_KEY", "k")
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://x")
    monkeypatch.setattr(M, "build_model", lambda: Fake(messages=iter([AIMessage(content="Ziyaretçi satın aldı.")])))
    p = client.post(f"/api/sessions/{sid}/summary", params={"site": site})
    assert p.status_code == 200 and p.json()["summary"]["source"] == "model"
    assert client.get(f"/api/sessions/{sid}/summary", params={"site": site}).json()["summary"]["text"] == "Ziyaretçi satın aldı."


# ====================================================================== heatmap comparison
def test_band():
    assert [_band(x) for x in (0.0, 0.1, 0.25, 0.26, 0.6, 0.75, 0.76, 1.0)] == [25, 25, 25, 50, 75, 75, 100, 100]


@pytest.fixture(scope="module")
def hm_site():
    """Path /p, mobile. Ad A: 40 page views, 30 scroll to 75 % and 10 to 25 %; 20 of the deep ones click button#buy
    (y 600 / page 1000 -> band 75), 10 of those buy; sessions 0..4 also click a.link (y 100 -> band 25).
    Organic (others): 40 page views, 20 deep, 20 shallow; 4 click button#buy, 2 buy. One desktop A session is ignored."""
    site = new_site("hmc")
    d = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    with conn() as c:
        def visit(sid, ad, deep, device="mobile"):
            add_session(c, site, sid, d, ad=ad, device=device)
            pv = {"page_view_id": "pv-" + sid}
            ev(c, site, sid, d, "page_view", path="/p", props=pv)
            ev(c, site, sid, d + timedelta(seconds=1), "scroll", path="/p", scroll_pct=25, props=pv)
            if deep:
                ev(c, site, sid, d + timedelta(seconds=2), "scroll", path="/p", scroll_pct=75, props=pv)
            return pv
        for k in range(40):
            sid = f"{site}-a{k}"
            pv = visit(sid, "A", deep=k < 30)
            if k < 20:
                ev(c, site, sid, d + timedelta(seconds=3), "click", path="/p", selector="button#buy", text="Al",
                   x=100, y=600, page_w=390, page_h=1000, props=pv)
                if k < 10:
                    ev(c, site, sid, d + timedelta(seconds=4), "purchase", path="/p")
            if k < 5:
                ev(c, site, sid, d + timedelta(seconds=3), "click", path="/p", selector="a.link", text="Link",
                   x=50, y=100, page_w=390, page_h=1000, props=pv)
        for k in range(40):
            sid = f"{site}-o{k}"
            pv = visit(sid, None, deep=k < 20)
            if k < 4:
                ev(c, site, sid, d + timedelta(seconds=3), "click", path="/p", selector="button#buy", text="Al",
                   x=100, y=600, page_w=390, page_h=1000, props=pv)
                if k < 2:
                    ev(c, site, sid, d + timedelta(seconds=4), "purchase", path="/p")
        visit(f"{site}-desk", "A", deep=True, device="desktop")
    yield site, d.date()
    drop(site)


def test_heatmap_compare_hand_computed(hm_site):
    site, day = hm_site
    r = q.heatmap_compare(q.Filters(site=site, date_from=day, date_to=day), "/p", "mobile", "A", "others", 390, 1000)
    assert r["a"]["views"] == 40 and r["b"]["views"] == 40 and r["b"]["key"] == "others" and r["b"]["label"] is None
    assert r["a"]["total"] == 25 and r["b"]["total"] == 4 and r["goal"]["name"] == "Buy"
    buy, link = r["elements"]
    assert buy["selector"] == "button#buy" and buy["y_pct"] == 0.6 and buy["band"] == 75
    a, b = buy["a"], buy["b"]
    assert (a["visible"], a["visible_rate"], b["visible"], b["visible_rate"]) == (30, 0.75, 20, 0.5)
    assert (a["clicked"], a["click_rate"], b["clicked"], b["click_rate"]) == (20, 0.5, 4, 0.1)
    assert (a["clickers"], a["goal_clickers"], a["goal_rate"]) == (20, 10, 0.5)
    assert (b["clickers"], b["goal_clickers"], b["goal_rate"]) == (4, 2, 0.5)
    assert a["low_data"] == {"visible": False, "click": False, "goal": True}
    assert buy["p"]["visible"] == round(z_test(30, 40, 20, 40)[1], 4) < 0.05            # z = 2.31, p = 0.021
    assert buy["differs"] == ["visible", "click"] and buy["significant"]                 # goal: 20 and 4 clickers < 30
    assert link["band"] == 25 and link["a"]["visible"] == 40 and link["b"]["clicked"] == 0
    assert link["a"]["click_rate"] == 0.125 and link["b"]["goal_rate"] is None           # no clickers in B


def test_heatmap_compare_two_ads_and_errors(hm_site):
    site, day = hm_site
    f = q.Filters(site=site, date_from=day, date_to=day)
    r = q.heatmap_compare(f, "/p", "mobile", "A", "Z")                                   # Z has no sessions
    assert r["b"]["views"] == 0 and r["b"]["low_data"] and r["elements"][0]["b"]["visible_rate"] is None
    assert r["elements"][0]["p"]["visible"] is None and r["elements"][0]["differs"] == []
    with pytest.raises(ValueError):
        q.heatmap_compare(f, "/p", "mobile", "A", "A")
    assert q.heatmap_compare(f, "/p", "desktop", "A")["a"]["views"] == 1


def test_heatmap_compare_route(hm_site, monkeypatch):
    site, day = hm_site
    monkeypatch.setattr(snapshot, "get_snapshot", lambda *a: (_ for _ in ()).throw(RuntimeError("offline")))
    base = {"site": site, "from": day.isoformat(), "to": day.isoformat(), "path": "/p", "device": "mobile"}
    r = client.get("/api/heatmap/compare", params={**base, "a": "A"})
    assert r.status_code == 200 and r.json()["snapshot_url"] is None and r.json()["b"]["key"] == "others"
    assert client.get("/api/heatmap/compare", params={**base, "a": "A", "b": "A"}).status_code == 400
    assert client.get("/api/heatmap/compare", params={**base}).status_code == 422


# ====================================================================== agent tools
def test_agent_tools(err_site, hm_site, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    site, day = err_site
    sink = T.Sink()
    tools = {t.name: t for t in T.make_tools(site, day, day, sink, {})}
    assert {"summarize_sessions", "get_element_metrics", "get_errors"} <= set(tools)
    e = json.loads(tools["get_errors"].invoke({}))
    assert e["groups"][0]["sessions"] == 12 and e["groups"][0]["share_pct"] == 30.0
    assert e["groups"][0]["condition"]["error_group"] == e["groups"][0]["id"]
    s = json.loads(tools["summarize_sessions"].invoke({"goal_reached": False}))
    assert s["count"] == 10 and s["matching_sessions"] == 40 and all(x["source"] == "template" for x in s["sessions"])
    s = json.loads(tools["summarize_sessions"].invoke({"session_ids": [f"{site}-{k}" for k in range(12)]}))
    assert s["count"] == 10                                                               # at most 10
    assert 12.0 in sink.numbers and 30.0 in sink.numbers                                  # number guard sees the outputs
    hsite, hday = hm_site
    tools = {t.name: t for t in T.make_tools(hsite, hday, hday, T.Sink(), {})}
    m = json.loads(tools["get_element_metrics"].invoke({"path": "/p", "ad_ids": ["A"], "device": "mobile"}))
    assert m["elements"][0]["a"]["click_rate_pct"] == 50.0 and m["elements"][0]["differs"] == ["visible", "click"]
    assert "points" not in m["a"]
    assert "error" in json.loads(tools["get_element_metrics"].invoke({"path": "/p", "ad_ids": [], "device": "mobile"}))
