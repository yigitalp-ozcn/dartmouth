import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.meta import client, sync

c = TestClient(app)


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    from app.db import conn
    with conn() as cx:
        cx.execute("DELETE FROM sites WHERE domain IN (%s,%s)", ("t.example", "n.example"))


def test_purchases_from_no_double_count():
    acts = [{"action_type": "purchase", "value": "3"}, {"action_type": "offsite_conversion.fb_pixel_purchase", "value": "3"},
            {"action_type": "link_click", "value": "99"}]
    assert client.purchases_from(acts) == 3
    assert client.purchases_from(None) == 0


def test_error_messages_turkish():
    assert "süresi dolmuş" in client._explain({"code": 190}, 400)
    assert "istek sınırı" in client._explain({"code": 17}, 400)


def test_link_check_demo_flags_paused_ad():
    r = c.get("/api/ads/link-check", params={"site": "demo"})
    assert r.status_code == 200
    d = r.json()
    assert "ad_id={{ad.id}}" in d["url_tags"]
    assert any(m["status"] == "PAUSED" for m in d["missing"])
    assert d["ok_count"] >= 1


def test_connect_bad_token_gives_turkish_error(monkeypatch):
    def boom(token):
        raise client.MetaError("Meta erişim anahtarının süresi dolmuş ya da geçersiz.", 400)
    monkeypatch.setattr(client, "validate_token", boom)
    r = c.post("/api/meta/connect", json={"site": "demo", "account_id": "123", "token": "x"})
    assert r.status_code == 400 and "süresi dolmuş" in r.json()["detail"]


def test_sync_upserts(monkeypatch):
    site = c.post("/api/sites", json={"name": "T", "domain": "t.example"}).json()["id"]
    sync.save_credentials(site, "999", "tok")
    monkeypatch.setattr(client, "list_ads", lambda a, t: [{
        "id": "mt_ad_1", "name": "Test ad", "status": "ACTIVE", "campaign": {"id": "c1", "name": "C"},
        "adset": {"id": "a1", "name": "A"},
        "creative": {"title": "T", "body": "B", "thumbnail_url": "http://x/y.png", "url_tags": "utm_source=fb",
                     "object_story_spec": {"link_data": {"link": "https://t.example/p"}}}}])
    monkeypatch.setattr(client, "fetch_insights", lambda a, t, s, u: [{
        "ad_id": "mt_ad_1", "date_start": "2026-12-01", "spend": "12.5", "impressions": "1000",
        "inline_link_clicks": "40", "actions": [{"action_type": "purchase", "value": "2"}]}])
    res = sync.sync_site(site)
    assert res["ads"] == 1 and res["insights"] == 1
    assert sync.status(site)["last_sync"]
    lc = c.get("/api/ads/link-check", params={"site": site}).json()
    assert lc["missing"][0]["ad_id"] == "mt_ad_1"
    # idempotent
    assert sync.sync_site(site)["insights"] == 1


def test_sync_without_token():
    site = c.post("/api/sites", json={"name": "N", "domain": "n.example"}).json()["id"]
    r = c.post("/api/meta/sync", params={"site": site})
    assert r.status_code == 400
