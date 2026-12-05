"""Onboarding (api.md, "Onboarding"): guarded crawl (no network: httpx.MockTransport + fake resolver), rule and
model profiles, analyze/confirm on a site, site deletion with files, the demo-site startup flag, Meta popup return."""
import json

import httpx
import pytest
from langchain_core.messages import AIMessage

from app import config, query as q
from app.agent import model as M
from app.db import conn, fetchone, init_schema
from app.meta import oauth
from app.onboarding import crawl as C, profile as P, service as S

PUBLIC = {"shop.example": "93.184.216.34", "lead.example": "93.184.216.35", "evil.example": "10.0.0.5",
          "meta-local.example": "169.254.169.254"}

SHOP_HOME = """<html lang="tr"><head><title>Lina Studio | Kadın Giyim</title>
<meta name="description" content="El yapımı triko ve kabanlar.">
<script src="https://cdn.shopify.com/s/files/theme.js"></script>
<script type="application/ld+json">{"@type": "Organization", "name": "Lina"}</script></head>
<body><h1>Kış koleksiyonu</h1><p>Triko kazak ₺1.299</p><button>Sepete ekle</button>
<a href="/products/kazak">Kazak</a><a href="/cart">Sepet</a><a href="/iletisim">İletişim</a>
<a href="https://instagram.com/lina">Instagram</a><a href="/img/a.jpg">x</a><a href="#top">yukarı</a></body></html>"""
PRODUCT = """<html><head><title>Kazak</title><script type="application/ld+json">
{"@type": "Product", "offers": {"@type": "Offer", "price": "1299"}}</script></head><body><h1>Kazak</h1></body></html>"""
LEAD_HOME = """<html lang="tr"><head><title>Ege Diş Kliniği - Randevu</title>
<meta name="generator" content="WordPress 6.5"><link rel="stylesheet" href="/wp-content/themes/x.css">
<script src="https://www.googletagmanager.com/gtm.js?id=GTM-ABC123"></script></head>
<body><h1>Ücretsiz muayene</h1><form><input name="ad"><button>Randevu al</button></form></body></html>"""


def handler(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    html = {("shop.example", "/"): SHOP_HOME, ("shop.example", "/products/kazak"): PRODUCT,
            ("shop.example", "/cart"): "<html><title>Sepet</title><body>Ödeme</body></html>",
            ("lead.example", "/"): LEAD_HOME}.get((host, path))
    if (host, path) == ("shop.example", "/go-internal"):
        return httpx.Response(302, headers={"location": "http://evil.example/admin"})
    if (host, path) == ("shop.example", "/file.pdf"):
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")
    if html is None:
        return httpx.Response(404, headers={"content-type": "text/html"}, text="yok")
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=html)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def resolve(host):
        if host not in PUBLIC:
            raise __import__("socket").gaierror("unknown")
        return [PUBLIC[host]]
    monkeypatch.setattr(C, "resolve", resolve)
    monkeypatch.setattr(C, "_transport", httpx.MockTransport(handler))
    monkeypatch.setattr(config, "LLM_API_KEY", "")


# ---------------- guard ----------------
@pytest.mark.parametrize("url, code", [
    ("ftp://shop.example/", "bad_url"), ("http://127.0.0.1:5432/", "blocked_host"), ("http://10.1.2.3/", "blocked_host"),
    ("http://evil.example/", "blocked_host"), ("http://meta-local.example/latest", "blocked_host"),
    ("http://[::1]/", "blocked_host"), ("http://nowhere.example/", "dns")])
def test_check_url_refuses_non_public_hosts(url, code):
    with pytest.raises(C.CrawlError) as e:
        C.check_url(url)
    assert e.value.code == code


def test_own_origin_is_trusted_exactly(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_API_URL", "http://localhost:3000")
    assert C.check_url("http://localhost:3000/store") == "http://localhost:3000/store"
    with pytest.raises(C.CrawlError):
        C.check_url("http://localhost:5432/")


def test_redirect_to_private_host_is_refused_and_non_html_rejected():
    with httpx.Client(transport=C._transport) as client:
        with pytest.raises(C.CrawlError) as e:
            C.fetch(client, "http://shop.example/go-internal")
        assert e.value.code == "blocked_host"
        with pytest.raises(C.CrawlError) as e:
            C.fetch(client, "http://shop.example/file.pdf")
        assert e.value.code == "not_html"


# ---------------- crawl + profile ----------------
def test_crawl_reads_home_and_same_site_pages():
    r = C.crawl("http://shop.example/")
    paths = [p["path"] for p in r["pages"]]
    assert paths[0] == "/" and {"/products/kazak", "/cart"} <= set(paths)
    assert not any("instagram" in p["url"] or p["path"].endswith(".jpg") for p in r["pages"])
    assert any(e["url"].endswith("/iletisim") for e in r["errors"])  # 404 kept as error
    home = r["pages"][0]
    assert home["platforms"] == ["shopify"] and home["prices"] and home["cart"] and home["lang"] == "tr"


def test_rules_profile_ecommerce_and_lead():
    shop = P.build_profile(C.crawl("http://shop.example/"), "shop.example")
    assert shop["category"] == "ecommerce" and shop["suggested_goal"] == "purchase" and shop["source"] == "rules"
    assert shop["name"] == "Lina Studio" and "triko" in shop["purpose"] and shop["platform_labels"] == ["Shopify"]
    assert {p["path"] for p in shop["key_pages"]} >= {"/products/kazak", "/cart"}
    lead = P.build_profile(C.crawl("http://lead.example/"), "lead.example")
    assert lead["category"] == "lead_gen" and lead["suggested_goal"] == "form_submit"
    assert lead["platforms"] == ["gtm", "wordpress"] and lead["name"] == "Ege Diş Kliniği"


class Fake:
    def __init__(self, content):
        self.content = content

    def invoke(self, prompt):
        assert "[e-posta]" in prompt or "@" not in prompt  # page text is redacted before the model
        return AIMessage(content=self.content)


def test_model_profile_is_used_when_valid_and_ignored_when_not(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "k")
    good = {"name": "Lina", "purpose": "Kadınlara el yapımı triko satan butik.", "category": "ecommerce",
            "audience": "25-45 yaş kadınlar", "suggested_goal": "purchase"}
    monkeypatch.setattr(M, "build_model", lambda: Fake("İşte: " + json.dumps(good, ensure_ascii=False)))
    p = P.build_profile(C.crawl("http://shop.example/"), "shop.example")
    assert p["source"] == "model" and p["purpose"] == good["purpose"] and p["audience"] == good["audience"]
    for bad in ("düz metin", json.dumps({**good, "category": "shop"}), json.dumps({**good, "suggested_goal": "x"})):
        monkeypatch.setattr(M, "build_model", lambda bad=bad: Fake(bad))
        assert P.build_profile(C.crawl("http://shop.example/"), "shop.example")["source"] == "rules"


# ---------------- site row: create, analyze, confirm, setup, delete ----------------
@pytest.fixture
def site():
    init_schema()
    s = q.create_site(url="shop.example")
    yield s["id"]
    q.delete_site(s["id"])


def test_create_from_url_analyze_and_confirm(site):
    row = q.get_site(site)
    assert row["url"] == "https://shop.example" and row["domain"] == "shop.example" and row["name"] == "shop.example"
    prof = S.analyze(site)
    row = q.get_site(site)
    assert row["profile"]["category"] == "ecommerce" and row["name"] == "Lina Studio" and prof["error"] is None
    out = S.confirm(site, purpose="Triko butiği.")
    assert out["goal"]["match"] == "purchase" and out["goal"]["is_primary"]
    assert out["site"]["profile"]["purpose"] == "Triko butiği." and out["site"]["profile"]["purpose_edited"]
    assert S.confirm(site)["goal"] is None and len(q.list_goals(site)) == 1  # never a second goal


def test_unreadable_site_gives_a_profile_with_error():
    s = q.create_site(url="http://evil.example/")
    try:
        p = S.analyze(s["id"])
        assert p["error"] == "blocked_host" and p["pages_read"] == 0
    finally:
        q.delete_site(s["id"])


def test_http_endpoints(site, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.post("/api/sites", json={"url": "ftp://x"}).status_code == 400
    assert c.post(f"/api/sites/{site}/analyze").json()["category"] == "ecommerce"
    assert c.post("/api/sites/nope/analyze").status_code == 404
    assert c.post(f"/api/sites/{site}/confirm", json={"name": "Lina"}).json()["site"]["name"] == "Lina"
    assert c.patch(f"/api/sites/{site}", json={"install_method": "gtm"}).json()["install_method"] == "gtm"
    assert c.patch(f"/api/sites/{site}", json={"install_method": "ftp"}).status_code == 422
    assert c.delete(f"/api/sites/{site}", params={"confirm": "wrong"}).status_code == 422
    assert q.get_site(site) is not None


def test_setup_reports_first_event_and_delete_removes_rows_and_files(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    s = q.create_site(url="https://shop.example/")["id"]
    with conn() as c:
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,device,page_count) "
                  "VALUES (%s,%s,'v1',now(),now(),'mobile',1)", (s + "-s1", s))
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,'v1',now(),'page_view','/urun')",
                  (s, s + "-s1"))
        c.execute("UPDATE sites SET first_event_at=now() WHERE id=%s", (s,))
    (tmp_path / "recordings" / (s + "-s1")).mkdir(parents=True)
    (tmp_path / "snapshots" / s).mkdir(parents=True)
    fe = q.setup(s)["first_event"]
    assert fe["type"] == "page_view" and fe["path"] == "/urun"
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).delete(f"/api/sites/{s}", params={"confirm": s})
    assert r.json() == {"site": s, "sessions": 1, "events": 1}
    assert q.get_site(s) is None and not fetchone("SELECT 1 FROM events WHERE site_id=%s", (s,))
    assert not (tmp_path / "recordings" / (s + "-s1")).exists() and not (tmp_path / "snapshots" / s).exists()
    assert q.delete_site(s) is None


def test_demo_site_is_created_on_startup_only_with_the_flag(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main
    calls = []
    monkeypatch.setattr(main, "ensure_demo_site", lambda: calls.append(1))
    for flag, want in ((False, 0), (True, 1)):
        calls.clear()
        monkeypatch.setattr(config, "ENABLE_DEMO_SITE", flag)
        with TestClient(main.app):
            pass
        assert len(calls) == want


# ---------------- Meta popup ----------------
def test_meta_popup_return_and_dialog(monkeypatch):
    assert oauth.return_path("s1", "popup", meta="connected") == "/meta/done?site=s1&meta=connected"
    assert oauth.return_path("s1", "popup", meta_error="denied") == "/meta/done?site=s1&meta_error=denied"
    assert "display=popup" in oauth.dialog_url("st", popup=True) and "display" not in oauth.dialog_url("st")
    assert oauth.return_path("s1", "setup", meta="connected").startswith("/setup?site=s1&step=meta")
