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
