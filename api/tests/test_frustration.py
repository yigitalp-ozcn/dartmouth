"""Frustration score (contracts/metrics.md, "Frustration score"): every rule with its boundary, the caps, and the
closing / rescoring job against the database."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db import conn, fetchone
from app.query import frustration as fr

UTC = timezone.utc
T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)


def ev(t, type_="click", path="/a", selector=None, pv=None, **props):
    p = dict(props)
    if pv:
        p["page_view_id"] = pv
    return {"type": type_, "ts": T0 + timedelta(seconds=t), "path": path, "selector": selector, "props": p}


def score(events, end_s=None):
    end = T0 + timedelta(seconds=end_s if end_s is not None else (max((e["ts"] - T0).total_seconds() for e in events)
                                                                  if events else 0))
    return fr.compute(events, T0, end)


# ---------------- tracker signals, points and caps ----------------
def test_no_events_scores_zero():
    assert score([]) == (0, {})


def test_example_from_the_brief_two_rage_clicks_and_one_error():
    s, sig = score([ev(0, "page_view", pv="p1"), ev(1, "rage_click", selector="button#pay", pv="p1"),
                    ev(2, "rage_click", selector="button#pay", pv="p1"), ev(3, "js_error", pv="p1")])
    assert sig["rage_click"] == {"count": 2, "points": 30}
    assert sig["js_error"] == {"count": 1, "points": 20}
    assert s == 50


@pytest.mark.parametrize("kind,n,points", [
    ("rage_click", 3, 45), ("rage_click", 4, 45),      # cap 45
    ("dead_click", 3, 30), ("dead_click", 5, 30),      # cap 30
    ("js_error", 2, 40), ("js_error", 3, 40),          # cap 40
    ("api_error", 2, 30), ("api_error", 3, 30),        # cap 30
    ("slow_load", 1, 10), ("slow_load", 3, 20),        # cap 20
])
def test_tracker_signal_points_and_cap(kind, n, points):
    _, sig = score([ev(0, "page_view")] + [ev(i * 0.1 + 0.1, kind, selector="a.x") for i in range(n)])
    assert sig[kind] == {"count": n, "points": points}


def test_score_is_capped_at_100():
    evs = [ev(0, "page_view")] + [ev(0.1 * i, k, selector="a.x") for i in range(1, 6)
                                  for k in ("rage_click", "dead_click", "js_error", "api_error")]
    s, _ = score(evs)
    assert s == 100


# ---------------- server-derived signals ----------------
def test_button_retry_boundary_three_clicks_same_page_view():
    base = [ev(0, "page_view", pv="p1")]
    _, two = score(base + [ev(1, selector="button#pay", pv="p1"), ev(3, selector="button#pay", pv="p1")])
    _, three = score(base + [ev(1 + 2 * i, selector="button#pay", pv="p1") for i in range(3)])
    assert "button_retry" not in two
    assert three["button_retry"] == {"count": 1, "points": 10}


def test_button_retry_not_across_page_views_and_not_when_rage_clicked():
    split = [ev(0, "page_view", pv="p1"), ev(1, selector="button#pay", pv="p1"), ev(2, selector="button#pay", pv="p1"),
             ev(3, "page_view", pv="p2"), ev(4, selector="button#pay", pv="p2")]
    assert "button_retry" not in score(split)[1]
    raged = [ev(0, "page_view", pv="p1")] + [ev(1 + i, selector="button#pay", pv="p1") for i in range(3)] + \
            [ev(1.5, "rage_click", selector="button#pay", pv="p1")]
    sig = score(raged)[1]
    assert "button_retry" not in sig and sig["rage_click"]["count"] == 1


def test_non_button_elements_do_not_count_as_button_retry():
    _, sig = score([ev(0, "page_view", pv="p1")] + [ev(1 + i, selector="div.gallery img", pv="p1") for i in range(4)])
    assert "button_retry" not in sig and "field_retry" not in sig


def test_field_retry_three_clicks_on_one_field():
    _, sig = score([ev(0, "page_view", pv="p1")] + [ev(1 + 2 * i, selector="input#email", pv="p1") for i in range(3)])
    assert sig["field_retry"] == {"count": 1, "points": 10} and "button_retry" not in sig
    assert fr.is_field("select#size") and fr.is_field("textarea#note") and not fr.is_field("input.btn-submit")
    assert fr.is_button("a.cart-link") and fr.is_button("button#pay") and fr.is_button("div.add-btn")
    assert not fr.is_button("div.gallery img")


@pytest.mark.parametrize("paths,loops", [
    (["/a", "/b", "/a"], 0),               # one return
    (["/a", "/b", "/a", "/b"], 1),         # two returns: a loop
    (["/a", "/a", "/b", "/a", "/b"], 1),   # a repeated page counts once
    (["/a", "/b", "/a", "/b", "/c", "/d", "/c", "/d"], 2),
    (["/a", "/b", "/c", "/a"], 0),
])
def test_page_loop(paths, loops):
    evs = [ev(5 * i, "page_view", path=p, pv=f"p{i}") for i, p in enumerate(paths)]
    evs += [ev(5 * i + 1, "scroll", path=p, pv=f"p{i}") for i, p in enumerate(paths)]
    sig = score(evs, end_s=5 * len(paths))[1]
    assert sig.get("page_loop", {}).get("count", 0) == loops


def _pages(stays, clicks=None):
    evs, t = [], 0.0
    for i, st in enumerate(stays):
        evs.append(ev(t, "page_view", path=f"/p{i}", pv=f"p{i}"))
        for k in range((clicks or {}).get(i, 0)):
            evs.append(ev(t + 0.1 + 0.1 * k, selector=f"a.l{k}", pv=f"p{i}", path=f"/p{i}"))
        t += st
    return evs, t


def test_quick_skim_boundaries():
    evs, end = _pages([1, 1, 1])                       # 3 pages, all quick
    assert score(evs, end)[1]["quick_skim"] == {"count": 1, "points": 15}
    evs, end = _pages([1, 1])                          # fewer than 3 pages
    assert "quick_skim" not in score(evs, end)[1]
    evs, end = _pages([1, 1, 1, 5, 5])                 # 3 of 5 = 60 %: counts
    assert "quick_skim" in score(evs, end)[1]
    evs, end = _pages([1, 1, 5, 5, 5])                 # 2 of 5 = 40 %
    assert "quick_skim" not in score(evs, end)[1]
    evs, end = _pages([1, 1, 1], clicks={0: 2, 1: 2})  # two clicks make a page not quick: 1 of 3
    assert "quick_skim" not in score(evs, end)[1]
    evs, end = _pages([2, 2, 2])                       # exactly 2 s is not shorter than 2 s
    assert "quick_skim" not in score(evs, end)[1]


def test_low_activity_boundary_ten_seconds():
    at_10 = [ev(0, "page_view"), ev(10, "scroll")]
    over = [ev(0, "page_view"), ev(10.5, "scroll")]
    assert "low_activity" not in score(at_10, 10)[1]
    assert score(over, 10.5)[1]["low_activity"] == {"count": 1, "points": 5}
    tail = [ev(0, "page_view"), ev(1, "scroll")]       # the session end bounds the last gap
    assert score(tail, 12)[1]["low_activity"]["count"] == 1


def test_breakdown_order():
    rows = fr.breakdown({"low_activity": {"count": 1, "points": 5}, "js_error": {"count": 1, "points": 20},
                         "rage_click": {"count": 2, "points": 30}, "bogus": {"count": 1, "points": 99}})
    assert [r["kind"] for r in rows] == ["rage_click", "js_error", "low_activity"]


# ---------------- closing and rescoring (database) ----------------
@pytest.fixture()
def site():
    sid = "frt-" + uuid.uuid4().hex[:8]
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'F','f.example')", (sid,))
    yield sid
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (sid,))


def _session(c, site, sid, start, end):
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device) VALUES (%s,%s,'v',%s,%s,'mobile')",
              (sid, site, start, end))


def _event(c, site, sid, ts, type_, selector=None):
    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,selector,props) "
              "VALUES (%s,%s,'v',%s,%s,'/a',%s,'{}')", (site, sid, ts, type_, selector))


def test_only_closed_sessions_are_scored_and_changes_rescore(site):
    now = datetime.now(UTC).replace(microsecond=0)
    closed, open_ = f"{site}-c", f"{site}-o"
    with conn() as c:
        _session(c, site, closed, now - timedelta(hours=2), now - timedelta(minutes=31))
        _session(c, site, open_, now - timedelta(minutes=20), now - timedelta(minutes=29))
        for s, t in ((closed, now - timedelta(hours=2)), (open_, now - timedelta(minutes=20))):
            _event(c, site, s, t, "page_view")
            _event(c, site, s, t + timedelta(seconds=1), "rage_click", "button#pay")
    fr.score_pending(now=now)
    r = fetchone("SELECT frustration_score, frustration_signals FROM sessions WHERE id=%s", (closed,))
    assert r["frustration_score"] == 15 + 5 and r["frustration_signals"]["rage_click"]["count"] == 1
    assert fetchone("SELECT frustration_score FROM sessions WHERE id=%s", (open_,))["frustration_score"] is None
    # a later event (ended_at moves past frustration_at) makes it pending again
    with conn() as c:
        _event(c, site, closed, now - timedelta(minutes=40), "js_error")
        c.execute("UPDATE sessions SET ended_at=%s WHERE id=%s", (now - timedelta(minutes=31) + timedelta(seconds=1), closed))
        c.execute("UPDATE sessions SET frustration_at=%s WHERE id=%s", (now - timedelta(minutes=31), closed))
    fr.score_pending(now=now)
    assert fetchone("SELECT frustration_score FROM sessions WHERE id=%s", (closed,))["frustration_score"] == 15 + 20 + 5


def test_nightly_rescore_reaches_scored_sessions(site):
    now = datetime.now(UTC).replace(microsecond=0)
    sid = f"{site}-n"
    with conn() as c:
        _session(c, site, sid, now - timedelta(days=3), now - timedelta(days=3) + timedelta(seconds=5))
        _event(c, site, sid, now - timedelta(days=3), "page_view")
        c.execute("UPDATE sessions SET frustration_score=99, frustration_signals='{}', frustration_at=%s WHERE id=%s",
                  (now, sid))
    assert fr.score_pending(now=now) >= 0
    assert fetchone("SELECT frustration_score FROM sessions WHERE id=%s", (sid,))["frustration_score"] == 99
    fr.rescore_recent(now=now, site=site)
    assert fetchone("SELECT frustration_score FROM sessions WHERE id=%s", (sid,))["frustration_score"] == 0
