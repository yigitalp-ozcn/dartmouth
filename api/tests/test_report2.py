"""Faz 3.2: report query v2 (contracts/api.md "Report query v2", metrics.md "Report measures")."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.db import conn, init_schema
from app.main import app

SITE = "trep"
D = date(2026, 11, 11)          # a Wednesday
PATHS = ["/a", "/b", "/c", "/d"]


def F(**kw):
    return q.Filters(site=SITE, date_from=D, date_to=D, **kw)


def run(**spec):
    return q.run_report(F(), spec)


def row(res, *labels):
    return next(r for r in res["rows"] if r["labels"] == list(labels))


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    n = 0
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'R','r.example','UTC')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (SITE,))
        for ad in ("A", "B"):
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,name) VALUES (%s,%s,'acc',%s)", (SITE, ad, f"Reklam {ad}"))

        def sess(day, ad, device, buy_value=None, page_count=1, bot=False, test=False):
            nonlocal n
            n += 1
            sid, vid = f"rs{n}", f"rv{n}"
            t = datetime(day.year, day.month, day.day, 10, tzinfo=timezone.utc) + timedelta(seconds=n)
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,page_count,"
                      "is_bot,is_test) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                      (sid, SITE, vid, t, t, ad, "meta" if ad else "direct", device, page_count, bot, test))
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view',%s)",
                      (SITE, sid, vid, t, PATHS[n % 4]))
            if buy_value is not None:
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,props) "
                          "VALUES (%s,%s,%s,%s,'purchase','/ok',%s::jsonb)", (SITE, sid, vid, t, f'{{"value": "{buy_value}"}}'))

        for i in range(40):
            sess(D, "A", "mobile", 100 if i < 4 else None)
        for i in range(20):
            sess(D, "A", "desktop", 50 if i < 4 else None)
        for i in range(30):
            sess(D, "B", "mobile")
        for i in range(10):
            sess(D, None, "desktop", 20 if i < 1 else None)
        for i in range(20):                               # previous day
            sess(D - timedelta(days=1), "A", "mobile", 100 if i < 2 else None)
        sess(D, "A", "mobile", bot=True)                  # excluded
        sess(D, "A", "mobile", test=True)
        sess(D, "A", "mobile", bot=True, test=True)
        for _ in range(3):
            sess(D, "A", "mobile", page_count=0)
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def test_two_breakdowns_two_measures():
    res = run(measures=["sessions", "cvr"], breakdown=["ad", "device"])
    assert [c["key"] for c in res["columns"]] == ["ad", "device", "sessions", "cvr"]
    assert [c["kind"] for c in res["columns"]] == ["dimension", "dimension", "count", "rate"]
    a_m = row(res, "Reklam A", "Mobil")
    assert a_m["values"] == {"sessions": 40, "cvr": 0.1} and a_m["low_data"] is False
    a_d = row(res, "Reklam A", "Masaüstü")
    assert a_d["values"] == {"sessions": 20, "cvr": 0.2} and a_d["low_data"] is True
    assert row(res, "Reklam B", "Mobil")["values"] == {"sessions": 30, "cvr": 0.0}
    assert row(res, "Reklamsız / bilinmiyor", "Masaüstü")["values"] == {"sessions": 10, "cvr": 0.1}
    assert res["totals"] == {"sessions": 100, "cvr": 0.09} and res["sessions"] == 100


def test_cvr_denominator_is_the_rows_sessions():
    # with an event, the denominator is the sessions that emitted it (every purchaser reached the goal)
    res = run(measures=["sessions", "goal_sessions", "cvr"], event="purchase", breakdown="ad")
    a = row(res, "Reklam A")
    assert a["values"] == {"sessions": 8, "goal_sessions": 8, "cvr": 1.0}
    # without one, all sessions with events of the period
    tot = run(measures=["goal_sessions", "cvr"])["totals"]
    assert tot == {"goal_sessions": 9, "cvr": 0.09}


def test_other_row_and_totals():
    res = run(measures=["events"], breakdown="path", top=2)
    shown = [r for r in res["rows"] if not r["other"]]
    other = [r for r in res["rows"] if r["other"]]
    assert len(shown) == 2 and len(other) == 1 and other[0]["labels"] == ["Diğer"] and other[0]["keys"] == [None]
    assert res["rows"][-1]["other"]
    assert sum(r["values"]["events"] for r in res["rows"]) == res["totals"]["events"] == 109
    assert all(r["values"]["events"] >= shown[-1]["values"]["events"] for r in shown)


def test_compare_previous():
    res = run(measures=["sessions", "cvr"], breakdown=["ad", "device"], compare="previous")
    a_m = row(res, "Reklam A", "Mobil")
    assert a_m["prev"] == {"sessions": 20, "cvr": 0.1}
    assert a_m["change"] == {"sessions": 1.0, "cvr": 0.0}
    b = row(res, "Reklam B", "Mobil")
    assert b["prev"] == {"sessions": 0, "cvr": None} and b["change"] == {"sessions": None, "cvr": None}
    assert res["prev_totals"] == {"sessions": 20, "cvr": 0.1}
    assert res["total_change"]["sessions"] == 4.0 and res["total_change"]["cvr"] == -0.01
    assert res["meta"]["previous"]["from"] == str(D - timedelta(days=1))
    assert "prev" not in run(measures=["sessions"])["rows"][0]


def test_property_sum_and_mean():
    res = run(measures=["sum_prop", "avg_prop"], prop="value", event="purchase")
    assert res["totals"] == {"sum_prop": 620.0, "avg_prop": round(620 / 9, 2)}
    assert [c["label"] for c in res["columns"]] == ["Toplam value", "Ortalama value"]


def test_filters_empty_ignored_and_contains():
    res = run(measures=["sessions"], filters=[{"field": "device", "op": "eq", "value": "mobile"},
                                                 {"field": "source", "op": "eq", "value": ""},
                                                 {"field": "ad", "op": "in", "value": []}])
    assert res["totals"]["sessions"] == 70
    assert res["meta"]["ignored_filters"] == [{"field": "source", "op": "eq"}, {"field": "ad", "op": "in"}]
    assert run(measures=["events"], filters=[{"field": "path", "op": "contains", "value": "OK"}])["totals"]["events"] == 9
    assert run(measures=["sessions"], filters=[{"field": "ad", "op": "neq", "value": "A"}])["totals"]["sessions"] == 40


def test_meta_excluded_and_week():
    m = run(measures=["sessions"])["meta"]
    assert m["excluded"] == {"bot": 2, "test": 1, "no_page_view": 3}
    assert m["timezone"] == "UTC" and m["is_sample"] is False and m["sessions"] == 100 and m["elapsed_ms"] >= 0
    wk = q.run_report(q.Filters(site=SITE, date_from=D - timedelta(days=1), date_to=D),
                      {"measures": ["sessions"], "granularity": "week"})
    assert [r["date"] for r in wk["rows"]] == ["2026-11-09"] and wk["rows"][0]["values"]["sessions"] == 120
    day = q.run_report(q.Filters(site=SITE, date_from=D - timedelta(days=1), date_to=D),
                       {"measures": ["sessions"], "granularity": "day"})
    assert [(r["date"], r["values"]["sessions"]) for r in day["rows"]] == [(str(D - timedelta(days=1)), 20), (str(D), 100)]


def test_empty_period():
    res = q.run_report(q.Filters(site=SITE, date_from=D + timedelta(days=3), date_to=D + timedelta(days=3)),
                       {"measures": ["sessions", "cvr"], "breakdown": "ad", "compare": "previous"})
    assert res["rows"] == [] and res["totals"] == {"sessions": 0, "cvr": 0.0} and res["low_data"] is True
    assert res["total_change"] == {"sessions": None, "cvr": None}


def test_api_v2_legacy_and_errors():
    c = TestClient(app)
    base = {"site": SITE, "from": str(D), "to": str(D)}
    legacy = c.post("/api/query", json={**base, "measure": "sessions", "breakdown": "device"}).json()
    assert legacy["columns"] == ["date", "breakdown", "value", "sessions", "low_data"]
    v2 = c.post("/api/query", json={**base, "measures": ["sessions"], "breakdown": ["ad", "device"]}).json()
    assert v2["version"] == 2 and v2["totals"]["sessions"] == 100
    for bad in ({"measures": ["sessions"], "breakdown": ["ad", "device", "os"]}, {"measures": ["clicks"]},
                {"measures": ["sum_prop"]}, {"measures": ["sessions"], "breakdown": ["country"]},
                {"measures": ["sessions"], "filters": [{"field": "path", "op": "like", "value": "x"}]},
                {"measures": ["sessions"], "top": 0}, {"breakdown": ["ad", "device"]}):
        assert c.post("/api/query", json={**base, **bad}).status_code == 422, bad


def test_legacy_spec_opens_as_v2():
    assert q.legacy_to_v2({"event": "purchase", "measure": "count", "breakdown": "device", "granularity": "day"}) == {
        "version": 2, "event": "purchase", "measures": ["events"], "breakdown": ["device"], "granularity": "day",
        "filters": [], "compare": "none", "top": 10}
    v2 = {"version": 2, "measures": ["cvr"]}
    assert q.legacy_to_v2(v2) is v2


def test_cvr_rows_carry_their_numerator():
    res = run(measures=["cvr"], breakdown="ad")
    a = row(res, "Reklam A")
    assert (a["goal_sessions"], a["sessions"], a["values"]["cvr"]) == (8, 60, round(8 / 60, 4))
    assert res["goal_sessions"] == 9 and "goal_sessions" not in run(measures=["sessions"])["rows"][0]
