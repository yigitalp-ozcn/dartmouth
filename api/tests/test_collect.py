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
ORIGIN = {"Origin": "https://t.example"}  # /record carries no URL: its host comes from the headers
MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Mobile/15E148 Instagram 300.0.0.0")


@pytest.fixture(scope="module")
def client():
    with TestClient(app, headers={"User-Agent": MOBILE_UA}) as c:  # device and bot come from the header
        with conn() as db:
            db.execute("INSERT INTO sites (id,name,domain,extra_domains) VALUES (%s,'Test','t.example','{shop}') "
                       "ON CONFLICT DO NOTHING", (SITE,))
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
    assert client.post("/record", content=json.dumps(rec),
                       headers={"Content-Type": "text/plain", **ORIGIN}).status_code == 204
    f = DATA_DIR / "recordings" / sid / "00000.json.gz"
    try:
        assert f.exists()
        assert json.loads(gzip.open(f, "rt").read())[0]["type"] == 4
        assert fetchone("SELECT has_recording FROM sessions WHERE id=%s", (sid,))["has_recording"]
        assert fetchone("SELECT 1 AS x FROM recording_chunks WHERE session_id=%s AND seq=0", (sid,))
        # no rrweb full snapshot (type 2) yet: stored but not playable
        assert not fetchone("SELECT has_full_snapshot FROM sessions WHERE id=%s", (sid,))["has_full_snapshot"]
        rec = {**rec, "seq": 1, "events": [{"type": 2, "timestamp": 1764928800001, "data": {}}]}
        assert client.post("/record", json=rec, headers=ORIGIN).status_code == 204
        assert fetchone("SELECT has_full_snapshot FROM sessions WHERE id=%s", (sid,))["has_full_snapshot"]
    finally:
        _cleanup_rec(sid)


def test_record_before_collect_is_robust(client):
    sid = "s-" + uuid.uuid4().hex
    rec = {"site": SITE, "session_id": sid, "seq": 1, "events": []}
    try:
        assert client.post("/record", json=rec, headers=ORIGIN).status_code == 204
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


# ---------- data quality (api.md "Site boundary", metrics.md "Countable sessions") ----------
def _rejected():
    return fetchone("SELECT rejected_count FROM sites WHERE id=%s", (SITE,))["rejected_count"]


@pytest.mark.parametrize("url,ok", [
    ("https://t.example/a", True), ("https://www.t.example/a", True), ("https://shop.t.example:8443/", True),
    ("https://shop/x", True), ("https://evil.example/", False), ("https://t.example.evil.com/", False),
    ("https://nott.example/", False)])
def test_site_boundary_collect(client, url, ok):
    before = _rejected()
    b = _body(context={"url": url, "ua": MOBILE_UA}, events=[{"type": "page_view", "path": "/"}])
    assert client.post("/collect", json=b).status_code == 204
    stored = fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (b["session_id"],)) is not None
    assert stored is ok
    assert _rejected() == before + (0 if ok else 1)


def test_site_boundary_falls_back_to_origin_and_rejects_no_host(client):
    b = _body(context={"ua": MOBILE_UA})
    assert client.post("/collect", json=b, headers={"Origin": "https://t.example"}).status_code == 204
    assert fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (b["session_id"],))
    b = _body(context={"ua": MOBILE_UA})
    before = _rejected()
    assert client.post("/collect", json=b).status_code == 204
    assert fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (b["session_id"],)) is None
    assert _rejected() == before + 1


def test_record_rejected_from_foreign_host(client):
    sid = "s-" + uuid.uuid4().hex
    rec = {"site": SITE, "session_id": sid, "seq": 0, "events": [{"type": 2, "timestamp": 1, "data": {}}]}
    assert client.post("/record", json=rec, headers={"Origin": "https://evil.example"}).status_code == 204
    assert not (DATA_DIR / "recordings" / sid).exists()
    assert fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (sid,)) is None


def test_store_host_only_for_demo(client, monkeypatch):
    import app.collect.routes as routes
    monkeypatch.setattr(routes, "PUBLIC_API_URL", "https://panel.example")
    assert routes.host_allowed({"id": "demo", "domain": "lina-studio.example", "extra_domains": []}, "panel.example")
    assert not routes.host_allowed({"id": SITE, "domain": "t.example", "extra_domains": []}, "panel.example")
    b = _body(context={"url": "https://panel.example/store/", "ua": MOBILE_UA})
    client.post("/collect", json=b)
    assert fetchone("SELECT 1 AS x FROM sessions WHERE id=%s", (b["session_id"],)) is None


def test_localhost_only_with_flag(monkeypatch):
    import app.collect.routes as routes
    site = {"id": SITE, "domain": "t.example", "extra_domains": []}
    monkeypatch.setattr(routes, "COLLECT_ALLOW_LOCALHOST", False)
    assert not routes.host_allowed(site, "localhost")
    monkeypatch.setattr(routes, "COLLECT_ALLOW_LOCALHOST", True)
    assert routes.host_allowed(site, "127.0.0.1")


@pytest.mark.parametrize("ua", ["curl/8.4.0", "python-requests/2.31.0",
                                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                "HeadlessChrome/124.0.0.0 Safari/537.36",
                                "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", ""])
def test_bot_sessions_flagged(client, ua):
    b = _body(context={"url": "https://t.example/", "ua": ua}, events=[{"type": "page_view", "path": "/"}])
    assert client.post("/collect", json=b, headers={"User-Agent": ua or "x"} if ua else {}).status_code == 204
    if not ua:  # an empty context ua falls back to the request header
        return
    assert fetchone("SELECT is_bot FROM sessions WHERE id=%s", (b["session_id"],))["is_bot"]


def test_real_browser_not_bot_and_test_flag(client):
    b = _body(events=[{"type": "page_view", "path": "/"}])
    client.post("/collect", json=b)
    s = fetchone("SELECT is_bot, is_test FROM sessions WHERE id=%s", (b["session_id"],))
    assert not s["is_bot"] and not s["is_test"]
    b = _body(context={"url": "https://t.example/", "ua": MOBILE_UA, "test": True})
    client.post("/collect", json=b)
    assert fetchone("SELECT is_test FROM sessions WHERE id=%s", (b["session_id"],))["is_test"]
    b = _body()
    client.post("/collect", json=b, headers={"X-Postclick-Test": "1"})
    assert fetchone("SELECT is_test FROM sessions WHERE id=%s", (b["session_id"],))["is_test"]


def test_site_patch_and_setup(client):
    r = client.patch(f"/api/sites/{SITE}", json={"extra_domains": ["https://WWW.Shop.com/x", "shop", "shop.com"],
                                                 "timezone": "Europe/Berlin"})
    assert r.status_code == 200
    j = r.json()
    assert j["extra_domains"] == ["shop.com", "shop"] and j["timezone"] == "Europe/Berlin"
    assert client.patch(f"/api/sites/{SITE}", json={"timezone": "Mars/Base"}).status_code == 422
    assert client.patch(f"/api/sites/{SITE}", json={"extra_domains": ["not a host"]}).status_code == 422
    assert client.patch("/api/sites/nope-nope", json={}).status_code == 404
    keys = [c["key"] for c in client.get(f"/api/sites/{SITE}/setup").json()["checklist"]]
    assert keys == ["snippet", "goal", "meta", "url_params"]
    assert client.post(f"/api/sites/{SITE}/setup/url_params").status_code == 204
    assert client.post(f"/api/sites/{SITE}/setup/meta_skipped").status_code == 204
    assert client.post(f"/api/sites/{SITE}/setup/nope").status_code == 422
    done = {c["key"]: c["done"] for c in client.get(f"/api/sites/{SITE}/setup").json()["checklist"]}
    assert done["meta"] and done["url_params"]
    client.patch(f"/api/sites/{SITE}", json={"extra_domains": ["shop"], "timezone": "Europe/Istanbul"})


def test_scroll_dedupe_counts_only_accepted_and_keeps_revisits(client):
    from datetime import datetime, timedelta, timezone
    from app.query.sessions import session_detail
    from app.query.report import run_report
    from app.query.core import Filters
    base = datetime.now(timezone.utc) - timedelta(minutes=5)
    def ev(index, kind, depth=None, page=None):
        return {"type": kind, "ts": (base + timedelta(seconds=index)).isoformat(), "path": "/scroll-case",
                "scroll_pct": depth, "props": {"page_view_id": page} if page else {}}
    body = _body(events=[ev(0, "page_view", page="pv-one"), ev(1, "scroll", 25, "pv-one"),
                         ev(2, "scroll", 50, "pv-one"), ev(3, "scroll", 50, "pv-one"),
                         ev(4, "scroll", 25, "pv-one")])
    assert client.post("/collect", json=body).status_code == 204
    body["events"] = [ev(5, "scroll", 50, "pv-one"), ev(6, "scroll", 100, "pv-one"),
                      ev(7, "page_view", page="pv-two"), ev(8, "scroll", 25, "pv-two")]
    assert client.post("/collect", json=body).status_code == 204
    stored = fetchall("SELECT type,scroll_pct FROM events WHERE session_id=%s ORDER BY ts,id", (body["session_id"],))
    assert [row["scroll_pct"] for row in stored if row["type"] == "scroll"] == [25, 50, 100, 25]
    assert fetchone("SELECT event_count FROM sessions WHERE id=%s", (body["session_id"],))["event_count"] == 6
    detail = session_detail(body["session_id"])
    assert len(detail["events"]) == 6
    assert [row["props"]["scroll_pct"] for row in detail["timeline_events"] if row["type"] == "scroll"] == [100, 25]
    assert detail["timeline_text"].count("kaydırıldı") == 2
    report = run_report(Filters(site=SITE), {"version": 2, "measures": ["events", "events_per_session"],
                                         "filters": [{"field": "path", "op": "eq", "value": "/scroll-case"}]})
    assert report["totals"]["events"] == 6
    assert report["totals"]["events_per_session"] == 6


def test_concurrent_scroll_batches_share_locked_high_water_mark(client):
    from concurrent.futures import ThreadPoolExecutor
    body = _body(events=[{"type": "page_view", "path": "/", "props": {"page_view_id": "parallel"}}])
    assert client.post("/collect", json=body).status_code == 204
    body["events"] = [{"type": "scroll", "path": "/", "scroll_pct": 100, "props": {"page_view_id": "parallel"}}]
    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(lambda _: client.post("/collect", json=body).status_code, range(2)))
    assert statuses == [204, 204]
    assert fetchone("SELECT event_count FROM sessions WHERE id=%s", (body["session_id"],))["event_count"] == 2


def test_click_href_sanitized_at_ingestion(client):
    body = _body(events=[{"type": "page_view", "path": "/"},
                         {"type": "click", "path": "/", "props": {
                             "href": "/product?email=private@example.com&utm_source=meta#private",
                             "page_view_id": "valid-view"}},
                         {"type": "click", "path": "/", "props": {"href": "javascript:alert(1)"}}])
    assert client.post("/collect", json=body).status_code == 204
    rows = fetchall("SELECT props FROM events WHERE session_id=%s AND type='click' ORDER BY id", (body["session_id"],))
    assert rows[0]["props"] == {"href": "https://t.example/product?utm_source=meta", "page_view_id": "valid-view"}
    assert rows[1]["props"]["href"] == ""
