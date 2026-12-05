"""Data trust (faz 1): rate bases and row low_data, unfinished today, fair previous period, delta_pct / delta_pp.
Hand-built site 'ttrust' in Europe/Istanbul (UTC+3, no DST) with fixed past days and an injected clock."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date, datetime, timedelta, timezone

import pytest

from app import query as q
from app.db import conn, init_schema

SITE = "ttrust"
UTC = timezone.utc
IST = timezone(timedelta(hours=3))
D = date(2026, 11, 18)                                  # the busy day
NOW = datetime(2026, 11, 20, 11, 30, tzinfo=UTC)        # 14:30 in Istanbul on 2026-11-20


def local(d: date, h: int, m: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=IST)


@pytest.fixture(scope="module", autouse=True)
def site():
    init_schema()
    n = 0
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'T','t.example','Europe/Istanbul')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) "
                  "VALUES (%s,'Buy','event','purchase',true,1)", (SITE,))
        for i, (k, nm, kind, m) in enumerate([("landing", "L", "session", None), ("buy", "B", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (SITE, i, k, nm, kind, m))
        c.execute("INSERT INTO meta_connections (site_id,meta_user_id,source,permissions) "
                  "VALUES (%s,'sample','sample','[]'::jsonb)", (SITE,))
        c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,timezone_name,account_status,is_selected) "
                  "VALUES (%s,'tacc','T','TRY','Europe/Istanbul',1,true)", (SITE,))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status) "
                  "VALUES (%s,'tc','tacc','Kış','ACTIVE')", (SITE,))
        c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name,effective_status) "
                  "VALUES (%s,'ts','tacc','tc','Set','ACTIVE')", (SITE,))

        def sess(start, campaign=None, ad=None, buy=False):
            nonlocal n
            n += 1
            sid, vid = f"tr{n}", f"tv{n}"
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,utm_campaign,source,"
                      "device,page_count) VALUES (%s,%s,%s,%s,%s,%s,%s,'meta','mobile',1)",
                      (sid, SITE, vid, start, start, ad, campaign))
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) "
                      "VALUES (%s,%s,%s,%s,'page_view','/')", (SITE, sid, vid, start))
            if buy:
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) "
                          "VALUES (%s,%s,%s,%s,'purchase','/thanks')", (SITE, sid, vid, start))

        # 2026-11-18: campaign rows of 29 and 30 sessions (Meta ads m29 / m30), plus ad m40 (40 sessions, 8 buys)
        for ad, k, buys in (("m29", 29, 1), ("m30", 30, 3), ("m40", 40, 8)):
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name,effective_status) "
                      "VALUES (%s,%s,'tacc','tc','ts',%s,'ACTIVE')", (SITE, ad, "Ad " + ad))
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,inline_link_clicks) "
                      "VALUES (%s,%s,%s,%s,1000,%s)", (SITE, ad, D, 10.0 * k, k))
            for i in range(k):
                sess(local(D, 10) + timedelta(minutes=i), campaign="c" + ad[1:], ad=ad, buy=i < buys)
        # previous day for Meta compare: m30 had 30 sessions and 6 buys, spend 120
        c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,inline_link_clicks) "
                  "VALUES (%s,'m30',%s,120,1000,30)", (SITE, D - timedelta(days=1)))
        for i in range(30):
            sess(local(D - timedelta(days=1), 9) + timedelta(minutes=i), campaign="c30", ad="m30", buy=i < 6)
        # midnight boundary: 23:59 on 11-18 and 00:01 on 11-19 (Istanbul) are 20:59 / 21:01 UTC on 11-18
        sess(local(D, 23, 59))
        sess(local(D + timedelta(days=1), 0, 1))
        # today 2026-11-20: two sessions before 14:30, one buys
        sess(local(D + timedelta(days=2), 9), buy=True)
        sess(local(D + timedelta(days=2), 13))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def F(frm: date, to: date, **kw) -> q.Filters:
    return q.Filters(site=SITE, date_from=frm, date_to=to, **kw)


# ---------------- helpers ----------------
def test_one_low_data_constant():
    from app.query import cohort, core, insights
    assert core.LOW_DATA_MIN == 30
    assert not hasattr(insights, "MIN_SESSIONS") and not hasattr(cohort, "MIN_N")
    assert q.low(29) and not q.low(30) and q.low(0) and q.low(None)


def test_delta_and_delta_pp():
    assert q.delta(110, 100) == 0.1
    assert q.delta(5, 0) is None and q.delta(5, None) is None
    assert q.delta_pp(0.025, 0.021, 662) == 0.004          # up -> positive points
    assert q.delta_pp(0.021, 0.025, 662) == -0.004         # down -> negative points
    assert q.delta_pp(0.05, 0.0, 0) is None                # previous rate without a base
    assert q.delta_pp(0.05, 0.0, 40) == 0.05               # a real 0% before is a valid base


# ---------------- 1.1 rate bases and row low_data ----------------
def test_campaign_rows_low_data_boundary():
    rows = {r["key"]: r for r in q.campaigns(F(D, D))["rows"]}
    assert rows["c29"]["sessions"] == 29 and rows["c29"]["low_data"] is True
    assert rows["c30"]["sessions"] == 30 and rows["c30"]["low_data"] is False
    assert rows["c30"]["goal_sessions"] == 3 and rows["c30"]["cvr"] == 0.1


def test_overview_goals_carry_denominator():
    o = q.overview(F(D, D))
    g = o["goals"][0]
    assert g["sessions"] == o["cards"]["sessions"]["value"] == 100
    assert g["low_data"] is False


def test_empty_population_rate_is_zero_and_changes_null():
    o = q.overview(F(date(2026, 10, 1), date(2026, 10, 2)))
    assert o["cards"]["sessions"]["value"] == 0 and o["cards"]["cvr"]["value"] == 0
    assert o["cards"]["cvr"]["delta_pp"] is None and o["cards"]["sessions"]["delta_pct"] is None
    assert o["goals"][0]["low_data"] is True and o["low_data"] is True


def test_funnel_prev_count():
    steps = q.funnel(F(D, D))["steps"]
    assert [s["count"] for s in steps] == [100, 12]
    assert [s["prev_count"] for s in steps] == [100, 100]
    assert steps[1]["rate_prev"] == 0.12


def test_query_rows_carry_sessions_and_low_data():
    res = q.run_query(F(D, D), event="page_view", measure="sessions", breakdown="campaign")
    assert res["columns"] == ["date", "breakdown", "value", "sessions", "low_data"]
    rows = {r[1]: r for r in res["rows"]}
    assert rows["c29"][3] == 29 and rows["c29"][4] is True
    assert rows["c30"][3] == 30 and rows["c30"][4] is False


def test_compare_totals_carry_low_data():
    res = q.compare(F(D, D), "utm_campaign", "device")
    rt = {r["key"]: r for r in res["row_totals"]}
    assert rt["c29"]["low_data"] is True and rt["c30"]["low_data"] is False


def test_meta_nodes_low_data_independent_of_loss_status():
    tree = q.meta_campaigns(F(D, D))
    ads = {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    assert ads["m29"]["low_data"] is True and ads["m29"]["loss_status"] == "low_data"
    assert ads["m30"]["low_data"] is False
    assert tree["totals"]["low_data"] is False and tree["campaigns"][0]["low_data"] is False
    assert "prev" not in tree["totals"]


# ---------------- 1.2 unfinished today ----------------
def test_partial_today_and_fair_previous_day():
    today = D + timedelta(days=2)
    f = F(today - timedelta(days=1), today, now=NOW)
    assert f.partial_today
    o = q.overview(f)
    assert o["period"]["partial_today"] is True and o["period"]["as_of"] == "2026-11-20T11:30:00Z"
    assert [p["partial"] for p in o["series"]] == [False, True]
    # previous period 11-17..11-18, its last day cut at 14:30: the 10:00-ish ad sessions count, 23:59 does not
    p = f.prev()
    assert (p.date_from, p.date_to) == (date(2026, 11, 17), D) and p.cut.hour == 14 and p.cut.minute == 30
    assert o["cards"]["sessions"]["prev"] == 30 + 99
    assert [s["prev_sessions"] for s in o["series"]] == [30, 99]


def test_period_ending_yesterday_is_not_partial():
    f = F(D, D + timedelta(days=1), now=NOW)
    assert not f.partial_today and f.prev().cut is None
    o = q.overview(f)
    assert o["period"]["partial_today"] is False and not any(p["partial"] for p in o["series"])


def test_default_period_uses_the_clock():
    f = q.Filters(site=SITE, now=NOW).resolved()
    assert f.date_to == date(2026, 11, 20) and f.partial_today


def test_midnight_boundary_in_site_timezone():
    o = q.overview(F(D, D + timedelta(days=1)))
    assert [s["sessions"] for s in o["series"]] == [100, 1]   # 23:59 stays on 11-18, 00:01 goes to 11-19


def test_meta_partial_today_uses_account_day():
    assert q.meta_campaigns(F(D, D + timedelta(days=2), now=NOW))["partial_today"] is True
    assert q.meta_campaigns(F(D, D, now=NOW))["partial_today"] is False


# ---------------- 1.3 previous period ----------------
def test_overview_previous_series_alignment_and_cvr_points():
    o = q.overview(F(D, D))          # previous period = 11-17 only
    assert o["series"][0]["prev_sessions"] == 30 and o["series"][0]["prev_goal_sessions"] == 6
    cvr = o["cards"]["cvr"]
    assert cvr["value"] == 0.12 and cvr["prev"] == 0.2 and cvr["delta_pp"] == -0.08
    assert o["cards"]["sessions"]["delta_pct"] == round((100 - 30) / 30, 4)


def test_meta_compare_previous():
    tree = q.meta_campaigns(F(D, D), "previous")
    ads = {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    assert ads["m30"]["prev"]["spend"] == 120 and ads["m30"]["prev"]["sessions"] == 30
    assert ads["m30"]["prev"]["goal_sessions"] == 6 and ads["m30"]["prev"]["cvr"] == 0.2
    assert ads["m40"]["prev"]["sessions"] == 0 and ads["m40"]["prev"]["lost_money"] is None
    assert tree["totals"]["prev"]["spend"] == 120
    # previous lost money comes from the same compute_losses over the previous period's ads
    prev_tree = q.meta_campaigns(F(D - timedelta(days=1), D - timedelta(days=1)))
    assert tree["totals"]["prev"]["lost_money"] == prev_tree["totals"]["lost_money"]
    with pytest.raises(ValueError):
        q.meta_campaigns(F(D, D), "bogus")
