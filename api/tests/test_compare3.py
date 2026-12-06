"""Faz 3.1: comparison dimensions (Meta ad / ad set / campaign, landing path, furthest funnel step), the reach metric,
numerator/denominator, last vs first attribution and the pattern flag (contracts/metrics.md "Comparison pattern")."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import query as q
from app.db import conn, init_schema

SITE = "tcmp"
D = date(2026, 11, 10)
T0 = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)
# ad -> (sessions, reached product, bought)
ADS = {"A": (200, 100, 4), "B": (200, 100, 20), "C": (29, 10, 0), "E": (30, 15, 3)}
NO_AD = 20
FIRST_B = 10          # 10 of A's sessions belong to visitors whose first ad was B


def F(**kw):
    return q.Filters(site=SITE, date_from=D, date_to=D, **kw)


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    n = 0
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'C','c.example','UTC')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (SITE,))
        for i, (k, nm, kind, m) in enumerate([("landing", "Giriş", "session", None), ("product", "Ürün", "page", "/p"),
                                              ("buy", "Satın alma", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (SITE, i, k, nm, kind, m))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name) VALUES (%s,'K1','acc','Kış')", (SITE,))
        c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name) VALUES (%s,'S1','acc','K1','Set 1')", (SITE,))
        for ad in ADS:
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name) "
                      "VALUES (%s,%s,'acc','K1','S1',%s)", (SITE, ad, f"Reklam {ad}"))

        def sess(ad, product, buy, first):
            nonlocal n
            n += 1
            sid, vid, t = f"cs{n}", f"cv{n}", T0 + timedelta(seconds=n)
            c.execute("INSERT INTO visitors (id,site_id,first_seen,first_ad_id) VALUES (%s,%s,%s,%s)", (vid, SITE, t, first))
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,utm_campaign,source,device,"
                      "landing_path,page_count) VALUES (%s,%s,%s,%s,%s,%s,'utm-kis',%s,'mobile','/',1)",
                      (sid, SITE, vid, t, t, ad, "meta" if ad else "direct"))
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view','/')",
                      (SITE, sid, vid, t))
            if product:
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view','/p')",
                          (SITE, sid, vid, t))
            if buy:
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'purchase','/ok')",
                          (SITE, sid, vid, t))

        for ad, (k, prod, buys) in ADS.items():
            for i in range(k):
                first = "B" if ad == "A" and i >= k - FIRST_B else ad
                sess(ad, i < prod, i < buys, first)
        for i in range(NO_AD):
            sess(None, i < 10, False, None)
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def cells(res):
    return {(c["row"], c["col"]): c for c in res["cells"]}


def test_reach_matches_funnel_and_carries_base():
    res = q.compare(F(), "ad", "funnel_step", "reach")
    assert [c["key"] for c in res["cols"]] == ["landing", "product", "buy"]
    assert [c["label"] for c in res["cols"]] == ["Giriş", "Ürün", "Satın alma"]
    cs = cells(res)
    for ad in ADS:
        steps = {s["key"]: s["count"] for s in q.funnel(F(ad_id=ad))["steps"]}
        for st, n in steps.items():
            c = cs[(ad, st)]
            assert c["numerator"] == n and c["denominator"] == ADS[ad][0]
            assert c["rate"] == round(n / ADS[ad][0], 4)
        assert cs[(ad, "landing")]["rate"] == 1.0
    assert cs[(None, "product")]["numerator"] == 10 and cs[(None, "product")]["denominator"] == NO_AD


def test_reach_column_totals_and_labels():
    res = q.compare(F(), "ad", "funnel_step", "reach")
    total = sum(v[0] for v in ADS.values()) + NO_AD
    ct = {c["key"]: c for c in res["col_totals"]}
    assert ct["buy"]["numerator"] == 27 and ct["buy"]["denominator"] == total
    labels = {r["key"]: r["label"] for r in res["rows"]}
    assert labels["A"] == "Reklam A" and labels[None] == "Reklamsız / bilinmiyor"
    assert res["total"]["denominator"] == total


def test_pattern_flag_only_when_significant_and_enough_data():
    cs = cells(q.compare(F(), "ad", "funnel_step", "reach"))
    assert cs[("A", "buy")]["flag"] == "below"           # 2% vs the other rows' pooled rate, n=200
    assert cs[("A", "product")]["flag"] is None          # same 50% as the others
    assert cs[("B", "buy")]["flag"] is None              # above, never highlighted
    assert cs[("C", "buy")]["low_data"] and cs[("C", "buy")]["flag"] is None  # 0% but only 29 sessions
    assert cs[("E", "buy")]["low_data"] is False         # 30 sessions is enough data


def test_conversion_cells_have_numerator_denominator():
    res = q.compare(F(), "ad", "device", "conversion")
    a = cells(res)[("A", "mobile")]
    assert (a["numerator"], a["denominator"], a["rate"]) == (4, 200, 0.02)
    v = cells(q.compare(F(), "ad", "device", "visitors"))[("A", "mobile")]
    assert v["numerator"] is None and v["denominator"] is None and v["flag"] is None


def test_first_attribution_moves_sessions_and_filters():
    last = {r["key"]: r["sessions"] for r in q.compare(F(), "ad", "device", "conversion")["row_totals"]}
    first = {r["key"]: r["sessions"] for r in q.compare(F(), "ad", "device", "conversion", "first")["row_totals"]}
    assert last["A"] == 200 and last["B"] == 200
    assert first["A"] == 200 - FIRST_B and first["B"] == 200 + FIRST_B
    assert q.sessions(F(ad_id="B", attribution="first"), limit=1)["total"] == 200 + FIRST_B
    assert q.sessions(F(ad_id="B"), limit=1)["total"] == 200


def test_meta_campaign_adset_and_utm_are_separate():
    camp = q.compare(F(), "campaign", "device", "conversion")
    assert {r["label"] for r in camp["rows"]} == {"Kış", "Reklamsız / bilinmiyor"}
    adset = q.compare(F(), "adset", "device", "conversion")
    assert {r["label"] for r in adset["rows"]} == {"Set 1", "Reklamsız / bilinmiyor"}
    utm = q.compare(F(), "utm_campaign", "device", "conversion")
    assert [r["label"] for r in utm["rows"]] == ["utm-kis"]
    lp = q.compare(F(), "landing_path", "funnel_step", "conversion")
    assert [r["key"] for r in lp["rows"]] == ["/"]
    # furthest step: A has 4 buyers, 96 product-only, 100 landing-only (no step after purchase)
    fs = {r["key"]: r["sessions"] for r in q.compare(F(ad_id="A"), "funnel_step", "device", "visitors")["row_totals"]}
    assert fs == {"buy": 4, "product": 96, "landing": 100}


def test_invalid_and_empty():
    for args in [("ad", "device", "reach"), ("funnel_step", "funnel_step", "reach"), ("ad", "country", "conversion")]:
        with pytest.raises(ValueError):
            q.compare(F(), *args)
    with pytest.raises(ValueError):
        q.compare(F(), "ad", "device", "conversion", "middle")
    empty = q.compare(q.Filters(site=SITE, date_from=D + timedelta(days=5), date_to=D + timedelta(days=5)),
                      "ad", "funnel_step", "reach")
    assert empty["cells"] == [] and empty["total"]["low_data"] and empty["total"]["denominator"] == 0


def test_agent_compare_tool_equals_query_and_keeps_site():
    import json
    from app.agent import tools as T
    f = q.Filters(site=SITE, date_from=D, date_to=D).resolved()
    tools = {t.name: t for t in T.make_tools(SITE, f.date_from, f.date_to, T.Sink(), {})}
    out = json.loads(tools["compare"].invoke({}))
    a_buy = next(c for c in out["cells"] if c["row"] == "Reklam A" and c["col"] == "Satın alma")
    assert (a_buy["numerator"], a_buy["denominator"], a_buy["flag"]) == (4, 200, "below")
    assert "Reklam A / Satın alma" in out["below"]
    assert "error" in json.loads(tools["compare"].invoke({"cols": "device"}))


def test_grand_total_low_data_boundary_0_29_30():
    """total.low_data flips exactly at LOW_DATA_MIN (30) sessions; an empty selection is low data."""
    day = date(2026, 11, 11)
    f = q.Filters(site=SITE, date_from=day, date_to=day)
    # 0 sessions that day
    t0 = q.compare(f, "device", "source", "conversion")["total"]
    assert t0["sessions"] == 0 and t0["low_data"] is True
    for n, low_expected in ((29, True), (30, False)):
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE site_id=%s AND id LIKE 'bd%%'", (SITE,))
            for i in range(n):
                t = datetime(2026, 11, 11, 9, 0, tzinfo=timezone.utc) + timedelta(seconds=i)
                c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (f"bdv{i}", SITE, t))
                c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,source,landing_path,page_count) "
                          "VALUES (%s,%s,%s,%s,%s,'mobile','direct','/',1)", (f"bd{i}", SITE, f"bdv{i}", t, t))
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view','/')",
                          (SITE, f"bd{i}", f"bdv{i}", t))
        for metric in ("conversion", "visitors"):
            tot = q.compare(f, "device", "source", metric)["total"]
            assert tot["sessions"] == n and tot["low_data"] is low_expected, (n, metric, tot)
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE site_id=%s AND id LIKE 'bd%%'", (SITE,))
        c.execute("DELETE FROM visitors WHERE site_id=%s AND id LIKE 'bdv%%'", (SITE,))
