"""Faz 5: Yollar from a funnel step (contracts/metrics.md "Path exploration", start_kind=step; api.md /api/paths).
The root of a step-anchored tree is the step's funnel count (same presence rule)."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.db import conn, init_schema
from app.main import app

UTC = timezone.utc
D = date(2026, 11, 14)
T0 = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)
SITE = "tf5steps"
STEPS = [("landing", "Giriş", "session", None), ("product", "Ürün", "page", "/p/"),
         ("cart", "Sepet", "event", "add_to_cart"), ("purchase", "Satın alma", "event", "purchase")]


def _session(c, sid, t0, tokens, device="mobile"):
    """tokens: '/path' = page view, '!type' = event on the current page; one second apart."""
    pages = sum(1 for x in tokens if x.startswith("/"))
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,page_count,event_count) "
              "VALUES (%s,%s,%s,%s,%s,'direct',%s,%s,%s)",
              (sid, SITE, "v" + sid, t0, t0 + timedelta(seconds=len(tokens)), device, pages, len(tokens)))
    t, cur = t0, None
    for x in tokens:
        t += timedelta(seconds=1)
        kind, path = ("page_view", x) if x.startswith("/") else (x[1:], cur)
        cur = path
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,%s,%s)",
                  (SITE, sid, "v" + sid, t, kind, path))


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'T','t5.example','UTC')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)",
                  (SITE,))
        for i, (key, name, kind, match) in enumerate(STEPS):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (SITE, i, key, name, kind, match))
        k = 0
        for tokens, times in [
            (["/", "/p/a", "/p/b", "!add_to_cart", "/cart", "/checkout", "!purchase"], 35),   # buys
            (["/", "/p/a", "!add_to_cart", "/cart"], 25),                                    # cart, leaves
            (["/", "/p/b", "/"], 15),                                                        # product, back home
            (["/blog"], 20),                                                                 # never a product
        ]:
            for _ in range(times):
                k += 1
                _session(c, f"s{k}", T0 + timedelta(minutes=k), tokens)
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def F(**kw):
    return q.Filters(site=SITE, date_from=D, date_to=D, **kw)


def kid(node, path):
    return next(c for c in node["children"] if c["path"] == path)


def funnel_counts():
    return {s["key"]: s["count"] for s in q.funnel(F())["steps"]}


def test_step_root_equals_funnel_count_for_every_step():
    counts = funnel_counts()
    assert counts == {"landing": 95, "product": 75, "cart": 60, "purchase": 35}
    for key, name, _, _ in STEPS:
        r = q.paths(F(), start_kind="step", start=key)
        assert r["root"]["sessions"] == counts[key], key
        assert r["anchor"] == {"kind": "step", "start": key}
        assert r["root"]["path"] == ("Oturum başı" if key == "landing" else name)


def test_page_step_matches_by_prefix_and_drops_the_anchor_page():
    root = q.paths(F(), start_kind="step", start="product")["root"]
    # the first product page view is the anchor; the next different page is step 1 (prefix /p/ covers /p/a and /p/b)
    assert {c["path"]: c["sessions"] for c in root["children"]} == {"/p/b": 35, "/cart": 25, "/": 15}
    assert kid(root, "/p/b")["goal_sessions"] == 35 and kid(root, "/cart")["goal_sessions"] == 0


def test_event_step_and_exits():
    root = q.paths(F(), start_kind="step", start="cart")["root"]
    # add_to_cart happens on /p/b (35) or /p/a (25); the next different page is /cart for all of them
    cart = kid(root, "/cart")
    assert (root["sessions"], cart["sessions"], root["exits"]) == (60, 60, 0)
    assert (kid(cart, "/checkout")["sessions"], cart["exits"]) == (35, 25)


def test_landing_step_is_session_start_and_backward_goal():
    assert q.paths(F(), start_kind="step", start="landing")["root"] == q.paths(F())["root"]
    back = q.paths(F(), start_kind="step", start="landing", direction="backward")["root"]
    assert (back["path"], back["sessions"]) == ("Buy", 35)
    back_cart = q.paths(F(), start_kind="step", start="cart", direction="backward")["root"]
    # backward from the step: the page the anchor happened on, then the different page before it
    assert {c["path"]: c["sessions"] for c in back_cart["children"]} == {"/p/b": 35, "/p/a": 25}


def test_step_sessions_api_and_errors():
    c = TestClient(app)
    base = {"site": SITE, "from": str(D), "to": str(D)}
    r = c.get("/api/paths", params={**base, "start_kind": "step", "start": "product"})
    assert r.status_code == 200 and r.json()["root"]["sessions"] == 75
    spec = {"start_kind": "step", "start": "product", "direction": "forward", "group": "exact", "seq": ["/cart"]}
    assert c.get("/api/sessions", params={**base, "path": json.dumps(spec)}).json()["total"] == 25
    for bad in ({"start_kind": "step"}, {"start_kind": "step", "start": "nope"}):
        assert c.get("/api/paths", params={**base, **bad}).status_code == 422, bad
    # the other anchors are unchanged
    assert c.get("/api/paths", params={**base, "start_kind": "page", "start": "/p/a"}).json()["root"]["sessions"] == 60


def test_agent_suggestions_for_every_menu_screen():
    """Every panel screen with an agent bar has its suggestions (Hatalar asked page=errors and got 422 before)."""
    c = TestClient(app)
    for page in ("errors", "paths", "funnel", "journeys"):
        r = c.get("/api/agent/suggestions", params={"site": SITE, "from": str(D), "to": str(D), "page": page})
        assert r.status_code == 200, (page, r.text)
        assert len(r.json()["questions"]) == 2, page
