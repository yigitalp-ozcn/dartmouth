"""Lost money and the measurement audit (contracts/metrics.md). Pure calculations first, then a small hand-built
site 'itest' with a sample Meta account, read through the same query functions and HTTP routes as the panel."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import config
from app import query as q
from app.db import conn, fetchone, init_schema
from app.main import app

SITE = "itest"
UTC = timezone.utc


def ad(i, spend, sessions, goals):
    return {"id": i, "spend": spend, "sessions": sessions, "goal_sessions": goals}


# ---------------- lost money: pure ----------------
def test_three_ads_hand_computed():
    # A: others = B+C = 14 / 300 -> 0.046667; expected 400 x that = 18.6667; lost 1000 x (1 - 8/18.6667) = 571.43
    # B: others = A+C = 10 / 500 = 0.02; expected 4.0 < 12 actual -> 0
    # C: others = A+B = 20 / 600 = 0.033333; expected 3.3333; lost 400 x (1 - 2/3.3333) = 160.00
    r = q.compute_losses([ad("A", 1000, 400, 8), ad("B", 600, 200, 12), ad("C", 400, 100, 2)], days=10)
    assert q.insights.public(r["A"]) == {"baseline_cvr": 0.0467, "baseline_goals": 14, "baseline_sessions": 300, "expected_goals": 18.67, "lost_money": 571.43,
                                         "lost_per_day": 57.14, "loss_status": "ok"}
    assert q.insights.public(r["B"]) == {"baseline_cvr": 0.02, "baseline_goals": 10, "baseline_sessions": 500, "expected_goals": 4.0, "lost_money": 0.0,
                                         "lost_per_day": 0.0, "loss_status": "ok"}
    assert q.insights.public(r["C"]) == {"baseline_cvr": 0.0333, "baseline_goals": 20, "baseline_sessions": 600, "expected_goals": 3.33, "lost_money": 160.0,
                                         "lost_per_day": 16.0, "loss_status": "ok"}
    tot = q.roll_up(list(r.values()))
    assert tot == {"baseline_cvr": round(22 / 700, 4), "baseline_goals": 22, "baseline_sessions": 700, "expected_goals": 26.0, "lost_money": 731.43,
                   "lost_per_day": 73.14, "loss_status": "ok", "loss_partial": False}


def test_contract_example():
    """The example in contracts/api.md."""
    r = q.compute_losses([ad("v", 1500, 600, 9), ad("c", 900, 300, 21), ad("t", 120, 20, 1)], days=14)
    assert (r["v"]["baseline_cvr"], r["v"]["expected_goals"], r["v"]["lost_money"], r["v"]["lost_per_day"]) == \
        (0.0688, 41.25, 1172.73, 83.77)
    assert r["c"]["lost_money"] == 0.0 and r["c"]["expected_goals"] == 4.84
    assert r["t"]["loss_status"] == "low_data" and r["t"]["lost_money"] is None and r["t"]["expected_goals"] == 0.67
    tot = q.roll_up(list(r.values()))
    assert tot["lost_money"] == 1172.73 and tot["expected_goals"] == 46.09 and tot["loss_partial"] is True
    assert tot["baseline_cvr"] == 0.0337 and tot["loss_status"] == "ok"


def test_zero_goals_loses_whole_spend():
    r = q.compute_losses([ad("A", 250.5, 100, 0), ad("B", 100, 100, 10)], days=5)
    assert r["A"]["lost_money"] == 250.5 and r["A"]["lost_per_day"] == 50.1


def test_better_than_baseline_is_zero_not_negative():
    r = q.compute_losses([ad("A", 100, 100, 20), ad("B", 100, 100, 5)], days=1)
    assert r["A"]["lost_money"] == 0.0 and r["A"]["loss_status"] == "ok"


def test_single_ad_has_no_baseline():
    r = q.compute_losses([ad("A", 100, 500, 5)], days=7)
    assert r["A"]["loss_status"] == "no_baseline" and r["A"]["lost_money"] is None and r["A"]["lost_per_day"] is None
    # other ads without a single goal: no baseline either
    r = q.compute_losses([ad("A", 100, 500, 5), ad("B", 100, 500, 0)], days=7)
    assert r["A"]["loss_status"] == "no_baseline" and r["B"]["loss_status"] == "ok"


def test_out_of_scope_ads_are_not_a_baseline():
    # B has sessions but no spend, C spend but no sessions: neither is in scope, so A has nothing to compare with
    r = q.compute_losses([ad("A", 100, 500, 5), ad("B", 0, 500, 50), ad("C", 80, 0, 0)], days=7)
    assert r["A"]["loss_status"] == "no_baseline"
    assert r["B"]["loss_status"] == "no_spend" and r["B"]["lost_money"] is None
    assert r["C"]["loss_status"] == "low_data"


def test_low_data_below_30_sessions():
    r = q.compute_losses([ad("A", 100, 29, 1), ad("B", 100, 300, 30)], days=7)
    assert r["A"]["loss_status"] == "low_data" and r["A"]["lost_money"] is None
    assert r["B"]["loss_status"] == "low_data"  # its comparison group (A) has 29 sessions
    r = q.compute_losses([ad("A", 100, 30, 0), ad("B", 100, 30, 3)], days=7)
    assert r["A"]["loss_status"] == "ok" and r["A"]["lost_money"] == 100.0


def test_no_spend():
    r = q.compute_losses([ad("A", 0, 300, 1), ad("B", 100, 300, 30)], days=7)
    assert r["A"]["loss_status"] == "no_spend" and r["A"]["lost_money"] is None


def test_cost_unavailable_nulls_everything():
    r = q.compute_losses([ad("A", 100, 300, 1), ad("B", 100, 300, 30)], days=7, cost_ok=False)
    assert all(v is None for v in q.insights.public(r["A"]).values())
    assert q.roll_up(list(r.values()), cost_ok=False)["lost_money"] is None


def test_roll_up_partial_and_status():
    r = q.compute_losses([ad("A", 1000, 400, 8), ad("B", 600, 200, 12), ad("C", 50, 10, 0)], days=10)
    set_ab = q.roll_up([r["A"], r["B"]])
    assert set_ab["loss_partial"] is False and set_ab["lost_money"] == r["A"]["lost_money"]
    camp = q.roll_up([r["A"], r["B"], r["C"]])
    assert camp["loss_partial"] is True and camp["lost_money"] == r["A"]["lost_money"] and camp["loss_status"] == "ok"
    only_c = q.roll_up([r["C"]])
    assert only_c["lost_money"] is None and only_c["loss_status"] == "low_data" and only_c["loss_partial"] is True


# ---------------- measurement audit: pure ----------------
@pytest.mark.parametrize("meta,ours,mapped,status", [
    (5, 9, True, "insufficient"),
    (9, 9, True, "insufficient"),
    (10, 9, True, "consistent"),
    (12, 10, True, "consistent"),
    (13, 10, True, "consistent"),   # 3/13 = 0.23 < 0.25: consistent wins over the 1.25x rule
    (14, 10, True, "over"),
    (20, 10, True, "over"),
    (7, 10, True, "under"),
    (5, 10, True, "under"),
    (0, 12, True, "under"),
    (12, 0, True, "over"),
    (8, 10, True, "consistent"),
    (50, 50, False, "no_mapping"),
])
def test_audit_status(meta, ours, mapped, status):
    assert q.audit_status(meta, ours, mapped) == status


def test_default_mapping():
    assert q.default_meta_action_type("event", "purchase") == "offsite_conversion.fb_pixel_purchase"
    assert q.default_meta_action_type("event", "add_to_cart") == "offsite_conversion.fb_pixel_add_to_cart"
    assert q.default_meta_action_type("custom", "form_submit") == "lead"
    assert q.default_meta_action_type("event", "lead") == "lead"
    assert q.default_meta_action_type("event", "complete_registration") == \
        "offsite_conversion.fb_pixel_complete_registration"
    assert q.default_meta_action_type("event", "view_item") is None
    assert q.default_meta_action_type("page", "purchase") is None


# ---------------- DB: a small sample account ----------------
ADS = {  # ad: (spend per day, sessions, goal sessions, Meta purchases)
    "i1": (50.0, 60, 2, 2),      # weak converter
    "i2": (20.0, 40, 8, 16),     # Meta counts double
    "i3": (10.0, 40, 12, 5),     # Meta counts less than half
    "i4": (5.0, 3, 0, 0),        # tiny
}


@pytest.fixture(scope="module")
def itest():
    init_schema()
    day = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'I','i.example')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort,meta_action_type) "
                  "VALUES (%s,'Buy','event','purchase',true,1,'offsite_conversion.fb_pixel_purchase')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort,meta_action_type) "
                  "VALUES (%s,'Cart','event','add_to_cart',false,2,NULL)", (SITE,))
        c.execute("INSERT INTO meta_connections (site_id,meta_user_id,source,permissions) "
                  "VALUES (%s,'sample','sample','[]'::jsonb)", (SITE,))
        c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,timezone_name,account_status,is_selected) "
                  "VALUES (%s,'acc','I hesap','TRY','UTC',1,true)", (SITE,))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status) "
                  "VALUES (%s,'c1','acc','Kış','ACTIVE')", (SITE,))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status) "
                  "VALUES (%s,'c2','acc','Yaz','ACTIVE')", (SITE,))
        n = 0
        for i, (spend, sessions, goals, meta) in ADS.items():
            camp = "c2" if i == "i3" else "c1"
            c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name,effective_status) "
                      "VALUES (%s,%s,'acc',%s,%s,'ACTIVE')", (SITE, "s" + i, camp, "Set " + i))
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name,effective_status) "
                      "VALUES (%s,%s,'acc',%s,%s,%s,'ACTIVE')", (SITE, i, camp, "s" + i, "Ad " + i))
            actions = [{"action_type": "link_click", "value": str(sessions)},
                       {"action_type": "offsite_conversion.fb_pixel_purchase", "value": str(meta)},
                       {"action_type": "omni_purchase", "value": str(meta)},  # the same sales again: never added
                       {"action_type": "offsite_conversion.fb_pixel_add_to_cart", "value": "1"}]
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,inline_link_clicks,actions) "
                      "VALUES (%s,%s,%s,%s,1000,%s,%s::jsonb)", (SITE, i, day.date(), spend, sessions, json.dumps(actions)))
            for k in range(sessions):
                n += 1
                sid = f"is{n}"
                dev = "desktop" if k % 2 else "mobile"
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,page_count) "
                          "VALUES (%s,%s,%s,%s,%s,%s,'meta',%s,1)", (sid, SITE, f"iv{n}", day, day, i, dev))
                if k < goals:
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type) "
                              "VALUES (%s,%s,%s,%s,'purchase')", (SITE, sid, f"iv{n}", day))
    yield day.date()
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def _ads(tree):
    return {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}


def test_tree_carries_losses_and_totals_equal_ad_sum(itest):
    f = q.Filters(site=SITE, date_from=itest, date_to=itest)
    tree = q.meta_campaigns(f)
    ads = _ads(tree)
    expected = q.compute_losses([ad(i, s, n, g) for i, (s, n, g, _m) in ADS.items()], days=1)
    for i in ADS:
        assert q.insights.public(expected[i]) == {k: ads[i][k] for k in q.insights.LOSS_KEYS}
    assert ads["i1"]["loss_status"] == "ok" and ads["i1"]["lost_money"] > 0
    assert ads["i4"]["loss_status"] == "low_data"
    # overview card = totals row = sum of the ad rows
    total = sum(a["lost_money"] for a in ads.values() if a["lost_money"] is not None)
    assert tree["totals"]["lost_money"] == round(total, 2)
    assert tree["totals"]["loss_partial"] is True  # i4 is low_data
    assert tree["top_loss_ad"]["id"] == max((a for a in ads.values() if a["lost_money"]),
                                             key=lambda a: a["lost_money"])["id"]
    camps = {c["id"]: c for c in tree["campaigns"]}
    assert camps["c1"]["loss_partial"] is True and camps["c2"]["loss_partial"] is False
    assert camps["c1"]["lost_money"] == round(sum(ads[i]["lost_money"] or 0 for i in ("i1", "i2", "i4")), 2)
    assert tree["days"] == 1


def test_ad_filter_keeps_comparison_group(itest):
    f = q.Filters(site=SITE, date_from=itest, date_to=itest)
    full = _ads(q.meta_campaigns(f))
    one = q.meta_campaigns(f.with_(ad_id="i1"))
    assert list(_ads(one)) == ["i1"]
    assert {k: _ads(one)["i1"][k] for k in q.insights.LOSS_KEYS} == {k: full["i1"][k] for k in q.insights.LOSS_KEYS}
    assert one["totals"]["lost_money"] == full["i1"]["lost_money"]


def test_device_filter_nulls_losses(itest):
    f = q.Filters(site=SITE, date_from=itest, date_to=itest, device="mobile")
    tree = q.meta_campaigns(f)
    assert tree["cost_available"] is False and tree["top_loss_ad"] is None
    for a in _ads(tree).values():
        assert all(a[k] is None for k in q.insights.LOSS_KEYS)
    assert tree["totals"]["lost_money"] is None and tree["campaigns"][0]["lost_money"] is None


def test_empty_answer_cost_available_follows_filters():
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id='iempty'")
        c.execute("INSERT INTO sites (id,name,domain) VALUES ('iempty','E','e.example')")
    try:
        assert q.meta_campaigns(q.Filters(site="iempty"))["cost_available"] is True
        assert q.meta_campaigns(q.Filters(site="iempty", browser="Safari"))["cost_available"] is False
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id='iempty'")


def test_measurement_statuses_and_no_double_sum(itest):
    m = q.meta_measurement(q.Filters(site=SITE, date_from=itest, date_to=itest))
    rows = {r["ad_id"]: r for r in m["rows"]}
    # Meta's purchases only, never + omni_purchase
    assert rows["i2"]["meta_count"] == 16 and rows["i2"]["our_goal_sessions"] == 8
    assert rows["i2"]["status"] == "over" and rows["i2"]["diff"] == 8 and rows["i2"]["ratio"] == 2.0
    assert rows["i3"]["status"] == "under" and rows["i3"]["meta_count"] == 5 and rows["i3"]["diff"] == -7
    assert rows["i1"]["status"] == "insufficient" and rows["i4"]["status"] == "insufficient"
    assert rows["i4"]["ratio"] is None  # ours is 0
    assert [r["status"] for r in m["rows"]][:2] == ["over", "under"]  # problems first
    assert m["counts"] == {"over": 1, "under": 1, "insufficient": 2, "consistent": 0, "no_mapping": 0}
    assert m["available"] is True and m["goal"]["meta_action_type"] == "offsite_conversion.fb_pixel_purchase"


def test_measurement_consistent(itest):
    with conn() as c:
        c.execute("UPDATE meta_insights_daily SET actions = jsonb_set(actions, '{1,value}', '\"13\"') "
                  "WHERE site_id=%s AND ad_id='i3'", (SITE,))
    try:
        rows = {r["ad_id"]: r for r in q.meta_measurement(q.Filters(site=SITE, date_from=itest, date_to=itest))["rows"]}
        assert rows["i3"]["meta_count"] == 13 and rows["i3"]["status"] == "consistent"
    finally:
        with conn() as c:
            c.execute("UPDATE meta_insights_daily SET actions = jsonb_set(actions, '{1,value}', '\"5\"') "
                      "WHERE site_id=%s AND ad_id='i3'", (SITE,))


def test_measurement_no_mapping_and_filters(itest):
    cart = fetchone("SELECT id FROM goals WHERE site_id=%s AND match='add_to_cart'", (SITE,))["id"]
    f = q.Filters(site=SITE, date_from=itest, date_to=itest, goal_id=cart)
    m = q.meta_measurement(f)
    assert {r["status"] for r in m["rows"]} == {"no_mapping"} and m["counts"]["no_mapping"] == len(ADS)
    assert all(r["meta_count"] is None for r in m["rows"])
    m = q.meta_measurement(f.with_(goal_id=None, device="mobile"))
    assert m["available"] is False and all(r["status"] is None and r["meta_count"] is None for r in m["rows"])
    m = q.meta_measurement(f.with_(goal_id=None, utm_campaign="yaz"))
    assert [r["ad_id"] for r in m["rows"]] == ["i3"]


# ---------------- HTTP: routes and goal mapping ----------------
@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setattr(config, "PANEL_PASSWORD", "")
    mp.setattr(config, "AUTH_SECRET", "")
    with TestClient(app) as c:
        yield c
    mp.undo()


def test_routes_and_action_types(client, itest):
    d = itest.isoformat()
    r = client.get(f"/api/meta/measurement?site={SITE}&from={d}&to={d}")
    assert r.status_code == 200 and r.json()["counts"]["over"] == 1
    r = client.get(f"/api/meta/campaigns?site={SITE}&from={d}&to={d}")
    body = r.json()
    assert body["totals"]["loss_status"] == "ok" and "lost_per_day" in body["campaigns"][0]["adsets"][0]["ads"][0]
    types = client.get(f"/api/meta/action-types?site={SITE}").json()
    assert {t["action_type"] for t in types} == {"link_click", "offsite_conversion.fb_pixel_purchase",
                                                 "omni_purchase", "offsite_conversion.fb_pixel_add_to_cart"}
    assert client.get("/api/meta/measurement?site=nope").status_code == 404


def test_goal_mapping_create_patch_clear(client, itest):
    g = client.post("/api/goals", json={"site": SITE, "name": "Kayıt", "kind": "event",
                                        "match": "complete_registration"}).json()
    assert g["meta_action_type"] == "offsite_conversion.fb_pixel_complete_registration"  # default when omitted
    g2 = client.post("/api/goals", json={"site": SITE, "name": "Görüntüleme", "kind": "event", "match": "view_item"}).json()
    assert g2["meta_action_type"] is None
    g3 = client.post("/api/goals", json={"site": SITE, "name": "S", "kind": "event", "match": "purchase",
                                         "meta_action_type": None}).json()
    assert g3["meta_action_type"] is None  # explicit null: no mapping
    r = client.patch(f"/api/goals/{g['id']}?site={SITE}", json={"meta_action_type": " purchase "}).json()
    assert r["meta_action_type"] == "purchase"
    r = client.patch(f"/api/goals/{g['id']}?site={SITE}", json={"name": "Kayıt 2"}).json()
    assert r["meta_action_type"] == "purchase" and r["name"] == "Kayıt 2"  # omitted: unchanged
    r = client.patch(f"/api/goals/{g['id']}?site={SITE}", json={"meta_action_type": ""}).json()
    assert r["meta_action_type"] is None
    assert any(x["id"] == g["id"] and x["meta_action_type"] is None for x in client.get(f"/api/goals?site={SITE}").json())
    for x in (g, g2, g3):
        client.delete(f"/api/goals/{x['id']}?site={SITE}")


def test_migration_fills_defaults_once(itest):
    """Re-running the schema on a database that already has the column never re-fills a cleared mapping."""
    with conn() as c:
        c.execute("UPDATE goals SET meta_action_type=NULL WHERE site_id=%s AND match='purchase'", (SITE,))
    init_schema()
    assert fetchone("SELECT meta_action_type FROM goals WHERE site_id=%s AND match='purchase'",
                    (SITE,))["meta_action_type"] is None
    with conn() as c:
        c.execute("UPDATE goals SET meta_action_type='offsite_conversion.fb_pixel_purchase' "
                  "WHERE site_id=%s AND match='purchase'", (SITE,))


def test_migration_adds_column_with_defaults():
    """On a goals table without the column, the DO block adds it and fills the defaults (rolled back afterwards)."""
    sql = (Path(__file__).resolve().parents[1] / "app" / "schema.sql").read_text(encoding="utf-8")
    block = sql[sql.index("DO $$"):sql.index("END $$;") + len("END $$;")]
    got = {}
    with conn() as c:
        with c.transaction():
            c.execute("ALTER TABLE goals DROP COLUMN meta_action_type")
            c.execute("INSERT INTO sites (id,name,domain) VALUES ('imig','M','m.example') ON CONFLICT DO NOTHING")
            c.execute("INSERT INTO goals (site_id,name,kind,match) VALUES ('imig','a','event','purchase'),"
                      "('imig','b','event','form_submit'),('imig','c','page','/thanks'),('imig','d','event','x')")
            c.execute(block)
            got = {r["match"]: r["meta_action_type"] for r in
                   c.execute("SELECT match, meta_action_type FROM goals WHERE site_id='imig'").fetchall()}
            raise psycopg.Rollback()
    assert got == {"purchase": "offsite_conversion.fb_pixel_purchase", "form_submit": "lead", "/thanks": None, "x": None}
    assert fetchone("SELECT 1 FROM information_schema.columns WHERE table_name='goals' "
                    "AND column_name='meta_action_type'") is not None
