"""Faz 0.2 collection security (api.md "Ingestion"): header-first site boundary and header/body conflict,
bot from the User-Agent header only, ids owned by another site, event time floor, per-site/IP rate limit."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.collect import routes as R
from app.db import conn, fetchall, fetchone
from app.main import app

A, B = "secA", "secB"
CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0.0.0 Safari/537.36")
client = TestClient(app, headers={"User-Agent": CHROME})


@pytest.fixture(scope="module", autouse=True)
def sites():
    with conn() as c:
        for s, d in ((A, "a.example"), (B, "b.example")):
            c.execute("DELETE FROM sites WHERE id=%s", (s,))
            c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'T',%s)", (s, d))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id IN (%s,%s)", (A, B))


def counters(site):
    return fetchone("SELECT rejected_count, rejected_host_mismatch, rejected_foreign_id, rate_limited_count "
                    "FROM sites WHERE id=%s", (site,))


def body(site=A, url="https://a.example/", sid=None, vid=None, events=None, ua=None):
    ctx = {"url": url} if url else {}
    if ua:
        ctx["ua"] = ua
    return {"site": site, "session_id": sid or "s-" + uuid.uuid4().hex, "visitor_id": vid or "v-" + uuid.uuid4().hex,
            "context": ctx, "attribution": {}, "events": events or [{"type": "page_view", "path": "/"}]}


def session(sid):
    return fetchone("SELECT * FROM sessions WHERE id=%s", (sid,))


# ---- site boundary: Origin -> Referer -> body URL; header vs body conflict is rejected
def test_origin_conflicting_with_body_url_is_rejected():
    before = counters(A)
    b = body(url="https://b.example/")
    assert client.post("/collect", json=b, headers={"Origin": "https://a.example"}).status_code == 204
    assert session(b["session_id"]) is None
    after = counters(A)
    assert after["rejected_host_mismatch"] == before["rejected_host_mismatch"] + 1
    assert after["rejected_count"] == before["rejected_count"] + 1


def test_origin_wins_over_body_url_for_the_boundary():
    """A body URL naming the allowed host cannot launder a request whose Origin is another host."""
    b = body(url="https://a.example/")
    client.post("/collect", json=b, headers={"Origin": "https://evil.example"})
    assert session(b["session_id"]) is None


def test_referer_used_when_origin_missing():
    b = body(url=None)
    client.post("/collect", json=b, headers={"Referer": "https://a.example/page"})
    assert session(b["session_id"]) is not None
    b = body(url=None)
    client.post("/collect", json=b, headers={"Referer": "https://evil.example/page"})
    assert session(b["session_id"]) is None


def test_body_url_used_only_without_headers():
    b = body(url="https://a.example/x")
    assert client.post("/collect", json=b).status_code == 204
    assert session(b["session_id"]) is not None


def test_matching_header_and_body_is_accepted():
    b = body(url="https://www.a.example/p")
    client.post("/collect", json=b, headers={"Origin": "https://a.example"})
    assert session(b["session_id"]) is not None


# ---- bot verdict from the header only
def test_body_ua_does_not_decide_bot():
    b = body(ua="curl/8.4.0")  # body claims a bot, header is Chrome
    client.post("/collect", json=b)
    s = session(b["session_id"])
    assert not s["is_bot"] and s["context_ua"] == "curl/8.4.0" and s["browser"] == "Chrome"
    b = body(ua=CHROME)  # body claims Chrome, header is a bot
    client.post("/collect", json=b, headers={"User-Agent": "python-requests/2.31.0"})
    assert session(b["session_id"])["is_bot"]


# ---- ids that belong to another site
def test_foreign_session_id_is_rejected_and_row_unchanged():
    b = body(site=B, url="https://b.example/")
    client.post("/collect", json=b)
    orig = session(b["session_id"])
    before = counters(A)
    hijack = body(site=A, sid=b["session_id"], events=[{"type": "page_view", "path": "/x"}, {"type": "click"}])
    assert client.post("/collect", json=hijack).status_code == 204
    s = session(b["session_id"])
    assert s["site_id"] == B and s["event_count"] == orig["event_count"] and s["ended_at"] == orig["ended_at"]
    assert fetchone("SELECT count(*) n FROM events WHERE session_id=%s AND site_id=%s", (b["session_id"], A))["n"] == 0
    assert counters(A)["rejected_foreign_id"] == before["rejected_foreign_id"] + 1


def test_foreign_visitor_id_is_rejected():
    b = body(site=B, url="https://b.example/", events=[{"type": "page_view", "path": "/"}])
    client.post("/collect", json=b)
    before = counters(A)
    hijack = body(site=A, vid=b["visitor_id"])
    client.post("/collect", json=hijack)
    assert session(hijack["session_id"]) is None
    assert fetchone("SELECT site_id, first_ad_id FROM visitors WHERE id=%s", (b["visitor_id"],))["site_id"] == B
    assert counters(A)["rejected_foreign_id"] == before["rejected_foreign_id"] + 1


def test_record_foreign_session_counts_and_409():
    b = body(site=B, url="https://b.example/")
    client.post("/collect", json=b)
    before = counters(A)
    r = client.post("/record", json={"site": A, "session_id": b["session_id"], "seq": 0, "events": [{"type": 3}]},
                    headers={"Origin": "https://a.example"})
    assert r.status_code == 409
    assert counters(A)["rejected_foreign_id"] == before["rejected_foreign_id"] + 1


# ---- event time floor (now - 24 h)
def test_old_event_time_is_clamped_and_marked():
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=3)).isoformat()
    edge = (now - timedelta(hours=23)).isoformat()
    b = body(events=[{"type": "page_view", "path": "/", "ts": old}, {"type": "click", "path": "/", "ts": edge}])
    client.post("/collect", json=b)
    evs = {e["type"]: e for e in fetchall(
        "SELECT type, ts, props FROM events WHERE session_id=%s", (b["session_id"],))}
    assert evs["page_view"]["props"].get("ts_clamped") is True
    assert abs((evs["page_view"]["ts"] - now).total_seconds()) < 60
    assert "ts_clamped" not in evs["click"]["props"]
    assert abs((evs["click"]["ts"] - (now - timedelta(hours=23))).total_seconds()) < 2


# ---- rate limit: 600 per minute per (site, IP)
def test_rate_limiter_boundary_unit():
    rl = R.RateLimiter(limit=600, window=60)
    assert all(rl.allow("s", "1.1.1.1", now=100.0 + i * 0.01) for i in range(600))  # the 600th passes
    assert not rl.allow("s", "1.1.1.1", now=106.5)                                   # the 601st is dropped
    assert rl.allow("s", "2.2.2.2", now=106.5) and rl.allow("t", "1.1.1.1", now=106.5)  # per site and per IP
    assert rl.allow("s", "1.1.1.1", now=161.0)                                       # window slides


def test_rate_limited_request_writes_nothing_and_counts(monkeypatch):
    monkeypatch.setattr(R, "rate_limiter", R.RateLimiter(limit=3, window=60))
    before = counters(A)
    ok = [body() for _ in range(3)]
    for b in ok:
        assert client.post("/collect", json=b).status_code == 204
    over = body()
    assert client.post("/collect", json=over).status_code == 204
    assert all(session(b["session_id"]) for b in ok) and session(over["session_id"]) is None
    assert counters(A)["rate_limited_count"] == before["rate_limited_count"] + 1
