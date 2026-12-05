import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gzip
import json
import shutil
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import DATA_DIR
from app.db import conn, fetchall, fetchone
from app.main import app

SITE = "atest"
MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Mobile/15E148 Instagram 300.0.0.0")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with conn() as db:
            db.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'Test','t.example') ON CONFLICT DO NOTHING", (SITE,))
        yield c
        with conn() as db:
            db.execute("DELETE FROM sites WHERE id=%s", (SITE,))  # cascades


def _cleanup_rec(sid):
    shutil.rmtree(DATA_DIR / "recordings" / sid, ignore_errors=True)


def test_collect_and_record(client):
    sid, vid = "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex
    body = {
        "site": SITE, "visitor_id": vid, "session_id": sid,
        "context": {"url": "https://shop/products/kaban?ad_id=1", "referrer": "", "screen_w": 390, "ua": MOBILE_UA},
        "attribution": {"ad_id": "120210000000000001", "utm_source": "facebook"},
        "events": [
            {"type": "page_view", "ts": "2026-12-05T10:00:00.000Z", "path": "/products/kaban", "title": "Kaban"},
            {"type": "click", "ts": "2026-12-05T10:00:03.000Z", "path": "/products/kaban", "selector": "button#add",
             "text": "Sepete ekle", "x": 200, "y": 840, "page_w": 390, "page_h": 2400},
            {"type": "rage_click", "ts": "2026-12-05T10:00:04.000Z", "path": "/products/kaban", "x": 200, "y": 840},
            {"type": "add_to_cart", "ts": "2026-12-05T10:00:05.000Z", "path": "/products/kaban", "props": {"value": 89.9}},
        ],
    }
    # text/plain like sendBeacon
    r = client.post("/collect", content=json.dumps(body), headers={"Content-Type": "text/plain;charset=UTF-8"})
    assert r.status_code == 204
    s = fetchone("SELECT * FROM sessions WHERE id=%s", (sid,))
    assert s["ad_id"] == "120210000000000001" and s["source"] == "meta"
    assert s["device"] == "mobile" and s["in_app_browser"] and s["browser"] == "Instagram"
    assert s["page_count"] == 1 and s["event_count"] == 4 and s["has_rage_click"] and not s["has_error"]
    assert s["landing_path"] == "/products/kaban"
    ev = fetchall("SELECT * FROM events WHERE session_id=%s ORDER BY ts", (sid,))
    assert len(ev) == 4 and all(e["ad_id"] == "120210000000000001" and e["device"] == "mobile" for e in ev)
    assert ev[3]["props"]["value"] == 89.9
    assert fetchone("SELECT first_event_at FROM sites WHERE id=%s", (SITE,))["first_event_at"] is not None
    assert fetchone("SELECT 1 AS x FROM visitors WHERE id=%s", (vid,))

    # second batch extends the same session (JSON content-type)
    body["events"] = [{"type": "js_error", "ts": "2026-12-05T10:01:00.000Z", "path": "/x", "props": {"message": "boom"}}]
    assert client.post("/collect", json=body).status_code == 204
    s = fetchone("SELECT * FROM sessions WHERE id=%s", (sid,))
    assert s["event_count"] == 5 and s["has_error"]

    # recording chunk
    rec = {"site": SITE, "session_id": sid, "seq": 0, "events": [{"type": 4, "timestamp": 1764928800000, "data": {}}]}
    assert client.post("/record", content=json.dumps(rec), headers={"Content-Type": "text/plain"}).status_code == 204
    f = DATA_DIR / "recordings" / sid / "00000.json.gz"
    try:
        assert f.exists()
        assert json.loads(gzip.open(f, "rt").read())[0]["type"] == 4
        assert fetchone("SELECT has_recording FROM sessions WHERE id=%s", (sid,))["has_recording"]
        assert fetchone("SELECT 1 AS x FROM recording_chunks WHERE session_id=%s AND seq=0", (sid,))
    finally:
        _cleanup_rec(sid)


def test_record_before_collect_is_robust(client):
    sid = "s-" + uuid.uuid4().hex
    rec = {"site": SITE, "session_id": sid, "seq": 1, "events": []}
    try:
        assert client.post("/record", json=rec).status_code == 204
        assert fetchone("SELECT has_recording FROM sessions WHERE id=%s", (sid,))["has_recording"]
    finally:
        _cleanup_rec(sid)


def test_unknown_site_and_bad_body(client):
    b = {"site": "nope-nope", "visitor_id": "v", "session_id": "s", "events": []}
    assert client.post("/collect", json=b).status_code == 404
    assert client.post("/collect", content="not json").status_code == 422


def test_source_classification():
    from app.collect.routes import Attr, classify_source
    assert classify_source(Attr(), "https://www.google.com/", "shop") == "google"
    assert classify_source(Attr(), "https://l.instagram.com/x", "shop") == "organic_social"
    assert classify_source(Attr(fbclid="x"), "", "shop") == "meta"
    assert classify_source(Attr(), "", "shop") == "direct"
    assert classify_source(Attr(utm_source="newsletter"), "", "shop") == "email"


# ---------- hardening ----------
def _body(sid=None, vid=None, **kw):
    b = {"site": SITE, "visitor_id": vid or "v-" + uuid.uuid4().hex, "session_id": sid or "s-" + uuid.uuid4().hex,
         "context": {"url": "https://t.example/", "ua": MOBILE_UA}, "events": []}
    b.update(kw)
    return b


def test_record_unknown_site_creates_no_dir(client):
    sid = "s-" + uuid.uuid4().hex
    r = client.post("/record", json={"site": "nope-nope", "session_id": sid, "seq": 0, "events": []})
    assert r.status_code == 404
    assert not (DATA_DIR / "recordings" / sid).exists()


@pytest.mark.parametrize("bad", [".", "..", "...", "a/b", "a\\b"])
def test_dot_only_and_path_ids_rejected(client, bad):
    assert client.post("/record", json={"site": SITE, "session_id": bad, "seq": 0, "events": []}).status_code == 422
    assert client.post("/collect", json=_body(sid=bad)).status_code == 422
    assert client.post("/collect", json=_body(vid=bad)).status_code == 422


def test_body_size_caps(client):
    big = "x" * 1_100_000
    assert client.post("/collect", content=json.dumps(_body(events=[{"type": "t", "text": big}]))).status_code == 413
    huge = json.dumps({"site": SITE, "session_id": "s-big", "seq": 0, "events": ["y" * 2_100_000]})
    assert client.post("/record", content=huge).status_code == 413
    assert not (DATA_DIR / "recordings" / "s-big").exists()


def test_bad_event_skipped_good_stored_and_clamped(client):
    b = _body(events=[
        {"type": "page_view", "path": "/a\x00b"},
        {"type": "click", "x": 1e12, "y": -5, "page_w": 390, "text": "hi\x00there", "props": {"k\x00": "v\x00"}},
        {"type": "scroll", "scroll_pct": 250, "path": "/a"},
        {"type": ["oops"]}, "junk", {"type": "click", "x": "abc"}, {"type": "  "},
        {"type": "click", "x": 1e999},
    ])
    r = client.post("/collect", content=json.dumps(b))
    assert r.status_code == 204
    sid = b["session_id"]
    ev = fetchall("SELECT * FROM events WHERE session_id=%s ORDER BY id", (sid,))
    assert [e["type"] for e in ev] == ["page_view", "click", "scroll", "click"]
    assert ev[0]["path"] == "/ab" and ev[1]["text"] == "hithere" and ev[1]["props"] == {"k": "v"}
    assert ev[1]["x"] == 100000 and ev[1]["y"] == 0 and ev[2]["scroll_pct"] == 100 and ev[3]["x"] is None
    s = fetchone("SELECT event_count, page_count FROM sessions WHERE id=%s", (sid,))
    assert s["event_count"] == 4 and s["page_count"] == 1


def test_collect_is_atomic(client, monkeypatch):
    import app.collect.routes as routes
    b = _body()
    monkeypatch.setattr(routes, "_clamp", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    b["events"] = [{"type": "click", "x": 1}]
    assert client.post("/collect", json=b).status_code == 400
    assert fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (b["session_id"],)) is None
    assert fetchone("SELECT 1 AS x FROM visitors WHERE id=%s", (b["visitor_id"],)) is None


def test_first_ad_id(client):
    vid = "v-" + uuid.uuid4().hex
    assert client.post("/collect", json=_body(vid=vid, attribution={"first_ad_id": "AD1", "ad_id": "AD2"})).status_code == 204
    assert fetchone("SELECT first_ad_id FROM visitors WHERE id=%s", (vid,))["first_ad_id"] == "AD1"
    # no first_ad_id yet -> filled by the first ad that arrives, then never overwritten
    vid2 = "v-" + uuid.uuid4().hex
    client.post("/collect", json=_body(vid=vid2))
    assert fetchone("SELECT first_ad_id FROM visitors WHERE id=%s", (vid2,))["first_ad_id"] is None
    client.post("/collect", json=_body(vid=vid2, attribution={"ad_id": "AD9"}))
    client.post("/collect", json=_body(vid=vid2, attribution={"first_ad_id": "AD10"}))
    assert fetchone("SELECT first_ad_id FROM visitors WHERE id=%s", (vid2,))["first_ad_id"] == "AD9"


def test_source_not_flipped_mid_session_but_upgraded_to_meta(client):
    sid = "s-" + uuid.uuid4().hex
    client.post("/collect", json=_body(sid=sid, context={"url": "https://t.example/", "referrer": ""}))
    assert fetchone("SELECT source FROM sessions WHERE id=%s", (sid,))["source"] == "direct"
    client.post("/collect", json=_body(sid=sid, context={"url": "https://t.example/", "referrer": "https://blog.example/"}))
    assert fetchone("SELECT source FROM sessions WHERE id=%s", (sid,))["source"] == "direct"
    client.post("/collect", json=_body(sid=sid, attribution={"ad_id": "A1"}))
    assert fetchone("SELECT source FROM sessions WHERE id=%s", (sid,))["source"] == "meta"


@pytest.mark.parametrize("ref,expected", [
    ("https://www.google.com/", "google"), ("https://google.co.uk/search", "google"),
    ("https://docs.google.com/doc", "referral"), ("https://www.bing.com/", "google"),
    ("https://duckduckgo.com/", "google"), ("https://search.yahoo.com/", "google"),
    ("https://yandex.ru/", "google"), ("https://t.co/abc", "organic_social"),
    ("https://not.co/abc", "referral"), ("https://best.co/", "referral"),
    ("https://x.com/a", "organic_social"), ("https://l.instagram.com/", "organic_social"),
    ("https://example.com/", "referral"), ("", "direct")])
def test_referrer_classification(ref, expected):
    from app.collect.routes import Attr, classify_source
    assert classify_source(Attr(), ref, "shop") == expected


def test_cors(client):
    evil = {"Origin": "https://evil.example"}
    r = client.get("/api/goals?site=" + SITE, headers=evil)
    assert r.headers.get("access-control-allow-origin") is None
    r = client.post("/collect", json=_body(), headers=evil)
    assert r.status_code == 204 and r.headers["access-control-allow-origin"] == "*"
    r = client.post("/collect", json=_body(site="nope-nope"), headers=evil)
    assert r.status_code == 404 and r.headers["access-control-allow-origin"] == "*"
    r = client.options("/collect", headers={**evil, "Access-Control-Request-Method": "POST"})
    assert r.status_code == 204 and r.headers["access-control-allow-origin"] == "*"
    r = client.options("/api/goals", headers={**evil, "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") is None
