"""Impact card, frustration in the comparison / session list / Meta tree, and the agent tools (Faz 1).
A hand-built site with a sample Meta account; every expected number is computed by hand in the comments.

Ad A: 200 sessions, 4 goals, spend 1000; ad B: 200 sessions, 20 goals, spend 1000. One day.
  A's lost money = 1000 x (1 - 4 / (200 x 20/200)) = 800 (lost_per_day 800); B beats its baseline (0).
100 of A's sessions (none with a goal) have a rage click (score 45, frustrated); every other session scores 0.
40 of B's sessions (4 with a goal) have a JS error (score 20, not frustrated)."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.agent import tools as T
from app.db import conn
from app.main import app
from app.query.cohort import z_test

UTC = timezone.utc
SITE = "imp-" + uuid.uuid4().hex[:8]


@pytest.fixture(scope="module")
def day():
    d = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    with conn() as c, c.transaction():
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'Imp','imp.example','UTC')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)",
                  (SITE,))
        c.execute("INSERT INTO meta_connections (site_id,meta_user_id,source,permissions) "
                  "VALUES (%s,'sample','sample','[]'::jsonb)", (SITE,))
        c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,timezone_name,account_status,is_selected) "
                  "VALUES (%s,'acc','Hesap','TRY','UTC',1,true)", (SITE,))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status) VALUES (%s,'c1','acc','K','ACTIVE')",
                  (SITE,))
        c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name,effective_status) "
                  "VALUES (%s,'s1','acc','c1','S','ACTIVE')", (SITE,))
        n = 0
        for ad, goals in (("A", 4), ("B", 20)):
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name,effective_status) "
                      "VALUES (%s,%s,'acc','c1','s1',%s,'ACTIVE')", (SITE, ad, "Ad " + ad))
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,inline_link_clicks,actions) "
                      "VALUES (%s,%s,%s,1000,1000,200,'[]'::jsonb)", (SITE, ad, d.date()))
            for k in range(200):
                n += 1
                sid, vid = f"{SITE}-{n}", f"{SITE}-v{n}"
                rage = ad == "A" and k >= 100            # A: sessions 100..199 (no goals) rage-click
                err = ad == "B" and 0 <= k - 16 < 40      # B: sessions 16..55 (4 of them, 16..19, have a goal)
                score, signals = (45, {"rage_click": {"count": 3, "points": 45}}) if rage else \
                    (20, {"js_error": {"count": 1, "points": 20}}) if err else (0, {})
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,page_count,"
                          "frustration_score,frustration_signals,frustration_at) "
                          "VALUES (%s,%s,%s,%s,%s,%s,'meta',%s,1,%s,%s::jsonb,%s)",
                          (sid, SITE, vid, d, d + timedelta(seconds=30), ad, "mobile" if k % 2 else "desktop", score,
                           json.dumps(signals), d))
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,selector) "
                          "VALUES (%s,%s,%s,%s,'page_view','/p',NULL)", (SITE, sid, vid, d))
                if rage:
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,selector) "
                              "VALUES (%s,%s,%s,%s,'click','/p','button#pay')", (SITE, sid, vid, d))
                if k < goals:
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type) VALUES (%s,%s,%s,%s,'purchase')",
                              (SITE, sid, vid, d))
    yield d.date()
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def F(day, **kw):
    return q.Filters(site=SITE, date_from=day, date_to=day, **kw)


# ---------------- impact card ----------------
def test_impact_with_ad_hand_computed(day):
    r = q.impact(F(day, ad_id="A"), {"has_signal": "rage_click"})
    assert r["matched"] == {"sessions": 100, "goal_sessions": 0, "rate": 0.0, "low_data": False}
    assert r["others"] == {"sessions": 100, "goal_sessions": 4, "rate": 0.04, "low_data": False}
    p = z_test(0, 100, 4, 100)[1]                  # pooled 0.02 -> z = -2.02, p = 0.0433
    assert r["p_value"] == round(p, 4) and p < 0.05
    assert r["significant"] and r["direction"] == "worse" and r["reason"] is None
    # share = matched non-goal sessions of A / all non-goal sessions of A = 100 / 196; loss = 800 x share
    loss = r["loss"]
    assert loss["ad_id"] == "A" and loss["currency"] == "TRY"
    assert loss["share"] == round(100 / 196, 4)
    assert loss["lost_money"] == round(800 * 100 / 196, 2) == 408.16
    assert loss["lost_per_day"] == 408.16


def test_impact_reasons(day):
    no_ad = q.impact(F(day), {"has_signal": "rage_click"})        # 100 (0 goals) vs 300 (24 goals)
    assert no_ad["significant"] and no_ad["loss"] is None and no_ad["reason"] == "no_ad"
    ns = q.impact(F(day), {"has_signal": "js_error"})              # 40 (4) vs 360 (20): p = 0.26
    assert ns["matched"]["sessions"] == 40 and not ns["significant"] and ns["reason"] == "not_significant"
    assert ns["loss"] is None
    # not rage-clicked (300 sessions, 24 goals) vs rage-clicked (100, 0): the inverse is better
    better = q.impact(F(day), {"clicked": {"selector": "button#none"}})
    assert better["matched"]["sessions"] == 0 and better["reason"] == "low_data"
    with conn() as c:
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) SELECT site_id,id,visitor_id,started_at,"
                  "'page_view','/ok' FROM sessions WHERE site_id=%s AND NOT frustration_signals ? 'rage_click'", (SITE,))
    try:
        better = q.impact(F(day), {"page_prefix": "/ok"})
        assert better["matched"]["sessions"] == 300 and better["significant"]
        assert better["direction"] == "better" and better["reason"] == "better" and better["loss"] is None
    finally:
        with conn() as c:
            c.execute("DELETE FROM events WHERE site_id=%s AND path='/ok'", (SITE,))
    low = q.impact(F(day, ad_id="A", device="mobile"), {"has_signal": "js_error"})
    assert low["matched"]["sessions"] == 0 and low["reason"] == "low_data" and low["p_value"] is None
    b_loss = q.impact(F(day, ad_id="B"), {"has_signal": "js_error"})
    assert b_loss["loss"] is None


def test_impact_no_loss_when_ad_has_none(day, monkeypatch):
    # significant and worse, but the ad's loss is not computable (or zero): no amount, reason no_loss
    import sys
    im = sys.modules["app.query.impact"]
    for ad in ({"id": "A", "loss_status": "low_data", "lost_money": None}, {"id": "A", "loss_status": "ok", "lost_money": 0}):
        monkeypatch.setattr(im, "_ad_loss", lambda f, ad_id, ad=ad: ad)
        r = q.impact(F(day, ad_id="A"), {"has_signal": "rage_click"})
        assert r["significant"] and r["loss"] is None and r["reason"] == "no_loss"


def test_impact_conditions_and_validation(day):
    clicked = q.impact(F(day), {"clicked": {"selector": "button#pay", "path": "/p"}})
    assert clicked["matched"]["sessions"] == 100
    assert q.impact(F(day), {"clicked": {"selector": "button#pay", "path": "/other"}})["matched"]["sessions"] == 0
    for bad in ({}, {"has_signal": "nope"}, {"x": 1}, {"has_signal": "rage_click", "has_event": "purchase"},
                {"page_prefix": "p"}, {"clicked": {"path": "/p"}}, {"dropped_before_step": "cart"}, "text"):
        with pytest.raises(ValueError):
            q.impact(F(day), bad)


def test_impact_device_filter_keeps_loss_share_denominator(day):
    # mobile = odd k: 50 of the 100 rage sessions; the ad's non-goal sessions stay all devices (196)
    r = q.impact(F(day, ad_id="A", device="mobile"), {"has_signal": "rage_click"})
    assert r["matched"]["sessions"] == 50 and r["others"]["sessions"] == 50
    if r["loss"]:
        assert r["loss"]["share"] == round(50 / 196, 4)


def test_dropped_before_step(day):
    with conn() as c:
        c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES (%s,0,'landing','Giriş','session',NULL),"
                  "(%s,1,'buy','Satın alma','event','purchase')", (SITE, SITE))
    try:
        r = q.impact(F(day), {"dropped_before_step": "buy"})     # reached landing, not purchase: 400 - 24
        assert r["matched"]["sessions"] == 376 and r["matched"]["goal_sessions"] == 0
        with pytest.raises(ValueError):
            q.impact(F(day), {"dropped_before_step": "landing"})
    finally:
        with conn() as c:
            c.execute("DELETE FROM funnel_steps WHERE site_id=%s", (SITE,))


def test_impact_route(day):
    with TestClient(app) as client:
        ok = client.get("/api/impact", params={"site": SITE, "from": str(day), "to": str(day), "ad_id": "A",
                                                "condition": json.dumps({"has_signal": "rage_click"})})
        assert ok.status_code == 200 and ok.json()["loss"]["lost_money"] == 408.16
        assert client.get("/api/impact", params={"site": SITE, "condition": "{"}).status_code == 400
        assert client.get("/api/impact", params={"site": SITE, "condition": '{"bogus": 1}'}).status_code == 400


# ---------------- frustration elsewhere ----------------
def test_sessions_filters_and_fields(day):
    assert q.sessions(F(day), frustrated=True)["total"] == 100
    assert q.sessions(F(day), frustrated=False)["total"] == 300
    assert q.sessions(F(day), signal="js_error")["total"] == 40
    row = q.sessions(F(day), signal="rage_click", limit=1)["rows"][0]
    assert row["frustration_score"] == 45 and row["frustration_signals"]["rage_click"]["count"] == 3
    with pytest.raises(ValueError):
        q.sessions(F(day), signal="nope")
    d = q.session_detail(row["id"], SITE)
    assert d["frustration"] == {"score": 45, "signals": [{"kind": "rage_click", "count": 3, "points": 45}]}


def test_compare_frustration_metric(day):
    r = q.compare(F(day), "ad", "device", metric="frustration")
    assert r["total"]["numerator"] == 100 and r["total"]["denominator"] == 400 and r["total"]["value"] == 0.25
    rows = {x["key"]: x for x in r["row_totals"]}
    assert rows["A"]["numerator"] == 100 and rows["A"]["denominator"] == 200 and rows["A"]["rate"] == 0.5
    assert rows["B"]["numerator"] == 0 and rows["B"]["rate"] == 0.0
    cell = next(c for c in r["cells"] if c["row"] == "A" and c["col"] == "mobile")
    assert (cell["numerator"], cell["denominator"]) == (50, 100) and cell["flag"] is None


def test_meta_tree_frustrated_share(day):
    tree = q.meta_campaigns(F(day))
    ads = {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    assert (ads["A"]["frustrated_sessions"], ads["A"]["scored_sessions"], ads["A"]["frustrated_share"]) == (100, 200, 0.5)
    assert ads["B"]["frustrated_share"] == 0.0
    assert tree["totals"]["frustrated_share"] == 0.25 and tree["totals"]["scored_sessions"] == 400
    assert ads["A"]["lost_money"] == 800.0


def test_unscored_sessions_are_left_out(day):
    with conn() as c:
        c.execute("UPDATE sessions SET frustration_score=NULL WHERE id=%s", (f"{SITE}-1",))
    try:
        r = q.compare(F(day), "ad", "device", metric="frustration")
        assert r["total"]["denominator"] == 399
        assert q.sessions(F(day), frustrated=False)["total"] == 299
    finally:
        with conn() as c:
            c.execute("UPDATE sessions SET frustration_score=0 WHERE id=%s", (f"{SITE}-1",))


# ---------------- agent ----------------
def test_rule_grammar_has_signal(day):
    rule = T.validate_rule({"cohort": {"ad_id": "A"}, "condition": {"has_signal": "rage_click"},
                            "outcome": {"not_event": "purchase"}}, {"purchase"})
    assert rule["condition"] == {"has_signal": "rage_click"}
    with pytest.raises(ValueError):
        T.validate_rule({"condition": {"has_signal": "nope"}, "outcome": {"event": "purchase"}}, {"purchase"})
    t = q.cohort_rate(rule, F(day, ad_id="A"))
    assert (t["n"], t["hits"]) == (100, 100)       # every rage session of A has no purchase


def test_agent_tools(day):
    fr = T.get_frustration(SITE, ad_id="A", date_from=str(day), date_to=str(day))
    assert fr["scored_sessions"] == 200 and fr["frustrated_sessions"] == 100 and fr["frustrated_share"] == 0.5
    assert fr["avg_score"] == 22.5
    assert fr["signals"] == [{"kind": "rage_click", "sessions": 100, "share": 0.5}]
    assert fr["others"]["frustrated_share"] == 0.0 and fr["others"]["scored_sessions"] == 200
    imp = T.get_impact(SITE, {"has_signal": "rage_click"}, ad_id="A", date_from=str(day), date_to=str(day))
    assert imp["matched"]["rate_pct"] == 0.0 and imp["others"]["rate_pct"] == 4.0 and imp["loss"]["lost_money"] == 408.16
    sink = T.Sink()
    tools = {t.name: t for t in T.make_tools(SITE, str(day), str(day), sink)}
    assert {"get_frustration", "get_impact"} <= set(tools)
    out = json.loads(tools["get_impact"].invoke({"condition": {"has_signal": "rage_click"}, "ad_id": "A"}))
    assert out["significant"] is True and "408.16" in sink.outputs[-1]
    bad = json.loads(tools["get_impact"].invoke({"condition": {"nope": 1}}))
    assert "error" in bad
