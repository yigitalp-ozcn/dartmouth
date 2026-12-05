"""Metric tests on a tiny hand-built fixture site 'qtest' (cleaned up afterwards)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json
from datetime import datetime, timedelta, timezone

import pytest

from app import query as q
from app.db import conn, init_schema
from app.query.cohort import z_test
from scipy.stats import norm

SITE = "qtest"
UTC = timezone.utc


@pytest.fixture(scope="module", autouse=True)
def fixture_site():
    init_schema()
    now = datetime.now(UTC).replace(hour=1, minute=0, second=0, microsecond=0)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'Q','q.example')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (SITE,))
        for i, (k, n, kind, m) in enumerate([("landing", "L", "session", None), ("product", "P", "event", "view_item"),
                                               ("cart", "C", "event", "add_to_cart"), ("purchase", "B", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (SITE, i, k, n, kind, m))
        for aid, name in (("q1", "Ad A"), ("q2", "Ad B"), ("q3", "Ad C")):
            c.execute("INSERT INTO ads (id,site_id,name) VALUES (%s,%s,%s)", (aid, SITE, name))
        c.execute("DELETE FROM ads WHERE id IN ('q1','q2','q3') AND site_id<>%s", (SITE,))
        today = now.date()
        for aid, spend in (("q1", 100), ("q2", 50), ("q3", 10)):
            c.execute("INSERT INTO ad_insights (ad_id,date,spend,impressions,link_clicks) VALUES (%s,%s,%s,1000,60)",
                      (aid, today, spend))
        n = 0
        # q1: 40 sessions, 4 purchases (3 mobile-ish) ; q2: 40 sessions 12 purchases ; q3: 10 sessions 0 purchases
        for aid, total, buys in (("q1", 40, 4), ("q2", 40, 12), ("q3", 10, 0)):
            for i in range(total):
                n += 1
                sid = f"qs{n}"
                start = now + timedelta(minutes=n)
                device = "mobile" if i % 2 == 0 else "desktop"
                c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s)", (f"qv{n}", SITE, start))
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,browser) "
                          "VALUES (%s,%s,%s,%s,%s,%s,'meta',%s,'Chrome')",
                          (sid, SITE, f"qv{n}", start, start + timedelta(seconds=60), aid, device))
                evs = ["page_view", "view_item"]
                if i < buys:
                    evs += ["add_to_cart", "purchase"]
                for k, t in enumerate(evs):
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,ad_id,device) "
                              "VALUES (%s,%s,%s,%s,%s,'/p',%s,%s)",
                              (SITE, sid, f"qv{n}", start + timedelta(seconds=k), t, aid, device))
        # one organic session without ad (purchase)
        n += 1
        start = now + timedelta(minutes=n)
        c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s)", (f"qv{n}", SITE, start))
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device) VALUES "
                  "(%s,%s,%s,%s,%s,'google','desktop')", (f"qs{n}", SITE, f"qv{n}", start, start))
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'purchase','/')",
                  (SITE, f"qs{n}", f"qv{n}", start))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


F = q.Filters(site=SITE, date_from=datetime.now(UTC).date(), date_to=datetime.now(UTC).date())


def rows():
    r, b = q.ad_rows(F)
    return {x["ad_id"]: x for x in r}, b


def test_cvr_and_benchmark():
    by, bench = rows()
    assert by["q1"]["sessions"] == 40 and by["q1"]["goal_sessions"] == 4 and by["q1"]["cvr"] == 0.1
    assert by["q2"]["cvr"] == 0.3
    assert bench == round(16 / 90, 4)  # pooled over ad sessions only (organic excluded)


def test_lost_money_formula():
    by, bench = rows()
    expected = 100 * max(0, 1 - 0.1 / (12 / 50))  # leave-one-out: other ads 12/50
    assert by["q1"]["lost_money"] == pytest.approx(expected, abs=0.01)
    assert by["q1"]["lost_per_day"] == pytest.approx(expected, abs=0.01)  # 1 day
    assert by["q2"]["lost_money"] == 0.0  # above average


def test_low_data():
    by, _ = rows()
    assert by["q3"]["low_data"] is True and by["q3"]["lost_money"] is None
    assert by["q1"]["low_data"] is False
    assert by["q1"]["cost_per_goal"] == 25.0
    assert by["q1"]["landing_loss_rate"] == pytest.approx(1 - 40 / 60, abs=1e-3)


def test_sum_lost_equals_overview():
    ov = q.overview(F)
    assert ov["ad_summary"]["lost_money"] == round(sum(r["lost_money"] or 0 for r in ov["ads"]), 2)
    assert ov["cards"]["sessions"]["value"] == 91 and ov["cards"]["goal_sessions"]["value"] == 17
    assert ov["cards"]["cvr"]["prev"] == 0.0 and ov["cards"]["cvr"]["delta_pct"] is None


def test_worst_step_and_funnel():
    by, _ = rows()
    assert by["q1"]["worst_step"]["key"] == "cart"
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


def test_z_test_and_cohorts():
    z, p = z_test(30, 100, 10, 100)
    pp = 40 / 200
    se = (pp * (1 - pp) * 2 / 100) ** 0.5
    assert z == pytest.approx(0.2 / se) and p == pytest.approx(2 * norm.sf(abs(z)))
    rule = {"cohort": {"ad_id": "q1"}, "condition": {"has_event": "view_item"}, "outcome": {"not_event": "purchase"}}
    a = q.filters_from_rule(rule, F)
    t = q.compare_cohorts(rule, a, F.with_(exclude_ad_id="q1"))
    assert t["a"]["n"] == 40 and t["a"]["hits"] == 36 and t["b"]["n"] == 50 and t["b"]["hits"] == 38
    assert t["a"]["rate"] == pytest.approx(0.9)
    assert t["passed"] is False  # 0.9 vs 0.76, n ok -> check p
    assert t["p_value"] == pytest.approx(z_test(36, 40, 38, 50)[1])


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
