"""Faz 4: live visitors, channel journey and path exploration (contracts/metrics.md "Live visitors",
"Channel journey", "Path exploration"; api.md /api/live, /api/journeys/channels, /api/paths)."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.db import conn, init_schema
from app.main import app

UTC = timezone.utc
D = date(2026, 11, 12)
T0 = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
LIVE, JR, PT = "tlive", "tjr", "tpth"


def _site(c, site):
    c.execute("DELETE FROM sites WHERE id=%s", (site,))
    c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'T','t.example','UTC')", (site,))
    c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (site,))


def _session(c, site, sid, vid, t0, tokens, source="direct", ad=None, bot=False, end=None, device="mobile"):
    """tokens: '/path' = page view, '!type' = event on the current page; one second apart."""
    pages = sum(1 for x in tokens if x.startswith("/"))
    t = t0
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,page_count,event_count,"
              "is_bot) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
              (sid, site, vid, t0, end or t0 + timedelta(seconds=len(tokens)), ad, source, device, pages, len(tokens), bot))
    cur = None
    for x in tokens:
        t += timedelta(seconds=1)
        if x.startswith("/"):
            cur = x
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,'page_view',%s)",
                      (site, sid, vid, t, x))
        else:
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,%s,%s)",
                      (site, sid, vid, t, x[1:], cur))


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    with conn() as c, c.transaction():
        # ---- live
        _site(c, LIVE)
        c.execute("INSERT INTO meta_ads (site_id,id,account_id,name) VALUES (%s,'A','acc','Reklam A')", (LIVE,))
        for sid, start, end, kw in [
            ("l1", NOW - timedelta(minutes=9), NOW - timedelta(minutes=4), dict(source="meta", ad="A")),
            ("l2", NOW - timedelta(minutes=20), NOW - timedelta(minutes=6), {}),                      # too old
            ("l3", NOW - timedelta(minutes=2), NOW - timedelta(minutes=1), dict(bot=True)),           # bot
            ("l4", NOW - timedelta(days=1), NOW - timedelta(minutes=2), dict(source="meta", ad="Q")),  # unknown ad
        ]:
            _session(c, LIVE, sid, "v" + sid, start, ["/", "/p/kaban", "!add_to_cart"], end=end, **kw)
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,page_count) "
                  "VALUES ('l5',%s,'vl5',%s,%s,'direct','mobile',0)", (LIVE, NOW - timedelta(minutes=1), NOW))

        # ---- journeys (period D .. D+1)
        _site(c, JR)
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name) VALUES (%s,'K1','acc','Kış')", (JR,))
        for ad in "AB":
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,name) VALUES (%s,%s,'acc','K1',%s)",
                      (JR, ad, f"Reklam {ad}"))
        n = 0

        def visitor(first_source, first_ad, visits, first_seen=T0):
            nonlocal n
            n += 1
            vid = f"jv{n}"
            c.execute("INSERT INTO visitors (id,site_id,first_seen,first_ad_id,first_source) VALUES (%s,%s,%s,%s,%s)",
                      (vid, JR, first_seen, first_ad, first_source))
            for i, (day, source, ad, buy) in enumerate(visits):
                _session(c, JR, f"{vid}s{i}", vid, T0 + timedelta(days=day, seconds=n),
                         ["/", "!purchase"] if buy else ["/"], source=source, ad=ad)

        for _ in range(40):   # ad A, back directly and buys
            visitor("meta", "A", [(0, "meta", "A", False), (1, "direct", None, True)])
        for _ in range(30):   # google buys, later an ad without buying: last touch stays google
            visitor("google", None, [(0, "google", None, True), (1, "meta", "B", False)])
        for _ in range(20):   # ad B, then google, no buy
            visitor("meta", "B", [(0, "meta", "B", False), (1, "google", None, False)])
        for _ in range(10):   # first touch before the period
            visitor("meta", "A", [(1, "direct", None, False)], first_seen=T0 - timedelta(days=10))
        for src, k in (("email", 3), ("referral", 2), ("organic_social", 1)):
            for _ in range(k):
                visitor(src, None, [(0, src, None, False)])
        visitor("meta", "Z", [(0, "meta", "Z", False)])       # an ad unknown to Meta
        c.execute("INSERT INTO visitors (id,site_id,first_seen,first_source) VALUES ('jbot',%s,%s,'direct')", (JR, T0))
        _session(c, JR, "jbots", "jbot", T0, ["/"], bot=True)

        # ---- paths (day D)
        _site(c, PT)
        k = 0

        def path(tokens, times, **kw):
            nonlocal k
            for _ in range(times):
                k += 1
                _session(c, PT, f"p{k}", f"pv{k}", T0 + timedelta(minutes=k), tokens, **kw)

        path(["/", "/", "/p/a", "/p/b", "/cart", "!purchase"], 40, device="desktop")
        path(["/", "/p/a", "!add_to_cart"], 30)
        path(["/blog"], 20)
        for x in range(1, 6):
            path([f"/x{x}"], 2)
    yield
    with conn() as c:
        for s in (LIVE, JR, PT):
            c.execute("DELETE FROM sites WHERE id=%s", (s,))


# ---------------- live
def test_live_window_countable_and_names():
    r = q.live(LIVE, now=NOW)
    assert r["count"] == 2 and r["from_meta"] == 2
    assert [x["session_id"] for x in r["rows"]] == ["l4", "l1"]      # newest last event first
    l1 = r["rows"][1]
    assert (l1["ad_name"], l1["page"], l1["event_count"], l1["duration_s"]) == ("Reklam A", "/p/kaban", 3, 300)
    assert r["rows"][0]["ad_name"] == "Q"                             # raw id when Meta does not know it
    assert q.live(LIVE, now=NOW + timedelta(hours=1))["count"] == 0
    empty = q.live(LIVE, now=NOW + timedelta(hours=1))
    assert empty["rows"] == [] and empty["from_meta"] == 0


def test_live_route_ignores_dates():
    c = TestClient(app)
    assert c.get("/api/live", params={"site": LIVE}).json()["count"] == 0   # real clock: these are old
    assert c.get("/api/live", params={"site": "nope"}).status_code == 404


# ---------------- journeys
def JF(**kw):
    return q.Filters(site=JR, date_from=D, date_to=D + timedelta(days=1), **kw)


def nodes(r):
    return {n["id"]: n for n in r["nodes"]}


def test_journey_source_level():
    r = q.channels(JF(), "source")
    n = nodes(r)
    assert r["total_visitors"] == 107 and r["converted"] == 70
    assert (n["first:meta"]["visitors"], n["first:google"]["visitors"]) == (71, 30)
    assert n["first:__other__"]["label"] == "Diğer (3)"
    assert sorted(n["first:__other__"]["members"]) == ["email", "organic_social", "referral"]
    assert (n["last:direct"]["visitors"], n["last:google"]["visitors"]) == (50, 50)
    assert n["last:__other__"]["label"] == "Diğer (4)" and n["last:__other__"]["visitors"] == 7
    assert (n["outcome:converted"]["visitors"], n["outcome:not_converted"]["visitors"]) == (70, 37)
    assert n["last:google"]["conversions"] == 30 and n["last:google"]["rate"] == 0.6
    links = {(x["source"], x["target"]): x["visitors"] for x in r["links"]}
    assert links[("first:meta", "last:direct")] == 50 and links[("last:direct", "outcome:converted")] == 40
    assert n["first:meta"]["label"] == "Meta" and n["last:direct"]["label"] == "Doğrudan"
    assert [x["column"] for x in r["nodes"]] == sorted(x["column"] for x in r["nodes"])


def test_journey_ad_and_campaign_levels():
    n = nodes(q.channels(JF(), "ad"))
    a = n["first:ad:A"]
    assert (a["label"], a["visitors"], a["conversions"], a["rate"], a["low_data"]) == ("Reklam A", 50, 40, 0.8, False)
    assert n["first:ad:B"]["low_data"] is True and n["first:ad:B"]["conversions"] == 0
    assert "ad:Z" in n["first:__other__"]["members"]
    c = nodes(q.channels(JF(), "campaign"))
    assert c["first:campaign:K1"]["label"] == "Kış" and c["first:campaign:K1"]["visitors"] == 70
    with pytest.raises(ValueError):
        q.channels(JF(), "country")


def test_journey_node_opens_its_visitors():
    vids = q.journey_visitors(JF(), "source", "last:direct")
    assert len(vids) == 50
    api = TestClient(app).get("/api/sessions", params={"site": JR, "from": str(D), "to": str(D + timedelta(days=1)),
                                                      "journey": "last:direct", "level": "source", "limit": 500}).json()
    assert api["total"] == 90 and len({r["visitor_id"] for r in api["rows"]}) == 50
    assert len(q.journey_visitors(JF(), "source", "first:__other__")) == 6
    assert q.journey_visitors(JF(), "source", "outcome:converted").__len__() == 70


# ---------------- paths
def PF(**kw):
    return q.Filters(site=PT, date_from=D, date_to=D, **kw)


def kid(node, path):
    return next(c for c in node["children"] if c["path"] == path)


def test_paths_forward_collapse_other_and_exits():
    root = q.paths(PF())["root"]
    assert (root["path"], root["sessions"], root["goal_sessions"], root["exits"]) == ("Oturum başı", 100, 40, 0)
    assert [c["path"] for c in root["children"]] == ["/", "/blog", "/x1", "/x2", "/x3", "Diğer"]
    other = root["children"][-1]
    assert other["other"] and other["sessions"] == 4 and other["children"] == []
    home = kid(root, "/")
    assert (home["sessions"], home["goal_sessions"], home["rate"], home["exits"]) == (70, 40, round(40 / 70, 4), 0)
    pa = kid(home, "/p/a")                       # "/", "/" counted once
    assert (pa["sessions"], pa["exits"]) == (70, 30) and kid(pa, "/p/b")["sessions"] == 40
    assert kid(root, "/blog")["low_data"] is True and home["low_data"] is False
    assert kid(root, "/blog")["exits"] == 20


def test_paths_group_start_kinds_and_backward():
    seg = q.paths(PF(), group="first_segment")["root"]
    p = kid(kid(seg, "/"), "/p/*")
    assert p["sessions"] == 70 and [c["path"] for c in p["children"]] == ["/cart"]
    page = q.paths(PF(), start_kind="page", start="/p/a")["root"]
    assert (page["path"], page["sessions"], page["exits"]) == ("/p/a", 70, 30) and kid(page, "/p/b")["sessions"] == 40
    ev = q.paths(PF(), start_kind="event", start="add_to_cart")["root"]
    assert (ev["sessions"], ev["exits"], ev["children"]) == (30, 30, [])
    back = q.paths(PF(), direction="backward")["root"]
    assert (back["path"], back["sessions"]) == ("Buy", 40)
    assert kid(kid(kid(back, "/cart"), "/p/b"), "/p/a")["sessions"] == 40
    dev = q.paths(PF(device="desktop"))["root"]
    assert dev["sessions"] == 40


def test_paths_node_sessions_and_errors():
    assert len(q.path_sessions(PF(), {"seq": ["/", "/p/a"]})) == 70
    assert len(q.path_sessions(PF(), {"seq": [None]})) == 4
    assert q.path_sessions(PF(), {"seq": ["/nope"]}) == []
    c = TestClient(app)
    base = {"site": PT, "from": str(D), "to": str(D)}
    spec = {"start_kind": "session", "direction": "forward", "group": "exact", "seq": ["/", "/p/a", "/p/b"]}
    assert c.get("/api/sessions", params={**base, "path": json.dumps(spec)}).json()["total"] == 40
    assert c.get("/api/paths", params=base).json()["root"]["sessions"] == 100
    for bad in ({"start_kind": "tag"}, {"direction": "up"}, {"steps": 6}, {"steps": 0}, {"group": "x"},
                {"start_kind": "page"}):
        assert c.get("/api/paths", params={**base, **bad}).status_code in (400, 422), bad
    assert c.get("/api/sessions", params={**base, "path": "{"}).status_code == 422


def test_group_path():
    g = q.paths.__globals__["group_path"]
    assert [g(p, "first_segment") for p in ("/", "/cart", "/products/kaban", "/products/*", None)] == [
        "/", "/cart", "/products/*", "/products/*", "/"]
    assert g("/products/kaban", "exact") == "/products/kaban"


def test_agent_get_paths_tool():
    from app.agent import tools as T
    r = T.get_paths(PT, None, "forward", date_from=str(D), date_to=str(D))
    assert r["tree"]["sessions"] == 100 and r["anchor"]["kind"] == "session"
    home = next(c for c in r["tree"]["children"] if c["path"] == "/")
    assert home["rate_pct"] == round(40 / 70 * 100, 1) and "Diğer" not in [c["path"] for c in r["tree"]["children"]]
    assert T.get_paths(PT, "/p/a", date_from=str(D), date_to=str(D))["anchor"] == {"kind": "page", "start": "/p/a"}
    assert T.get_paths(PT, "add_to_cart", date_from=str(D), date_to=str(D))["tree"]["sessions"] == 30
    assert T.get_paths(PT, None, "backward", date_from=str(D), date_to=str(D))["tree"]["path"] == "Buy"
    assert "error" in T.get_paths(PT, None, "sideways", date_from=str(D), date_to=str(D))
