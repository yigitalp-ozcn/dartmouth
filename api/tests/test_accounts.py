"""Accounts, per-account site isolation and landing-page leads (api.md, "Accounts", "Site isolation", "Leads")."""
import secrets

import pytest
from fastapi.testclient import TestClient

from app import auth, config
from app.db import conn, fetchone
from app.main import app

PANEL = "yönetici-şifre"


@pytest.fixture()
def protected(monkeypatch):
    monkeypatch.setattr(config, "AUTH_SECRET", "test-secret-" + "x" * 20)
    monkeypatch.setattr(config, "PANEL_PASSWORD", PANEL)


def _email():
    return f"u{secrets.token_hex(4)}@example.com"


def _client():
    return TestClient(app)


def _signup(c, email=None, password="uzun-şifre-1"):
    email = email or _email()
    r = c.post("/api/auth/signup", json={"name": "Ayşe", "email": email, "password": password})
    assert r.status_code == 201, r.text
    return email, r.json()


def _site(c, domain):
    r = c.post("/api/sites", json={"url": f"https://{domain}"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture()
def sample_site():
    sid = "smp" + secrets.token_hex(3)
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain,is_sample) VALUES (%s,'S','sample.example',true)", (sid,))
    yield sid
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (sid,))


def test_signup_login_status_logout(protected):
    c = _client()
    assert c.get("/api/sites").status_code == 401
    email, user = _signup(c)
    assert auth.COOKIE in c.cookies
    st = c.get("/api/auth/status").json()
    assert st == {"required": True, "authenticated": True, "user": {"id": user["id"], "email": email, "name": "Ayşe"},
                  "admin": False}
    assert c.post("/api/auth/logout").status_code == 204
    c.cookies.clear()
    assert c.get("/api/auth/status").json()["authenticated"] is False
    assert c.post("/api/auth/login", json={"email": email, "password": "yanlış-şifre"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": email.upper(), "password": "uzun-şifre-1"})
    assert r.status_code == 204 and auth.COOKIE in r.cookies
    assert c.get("/api/sites").status_code == 200
    row = fetchone("SELECT password_hash FROM users WHERE email=%s", (email,))
    assert row["password_hash"].startswith("scrypt$") and "uzun" not in row["password_hash"]


def test_signup_validation_and_duplicate(protected):
    c = _client()
    email, _ = _signup(c)
    assert c.post("/api/auth/signup", json={"name": "B", "email": email, "password": "başka-şifre-2"}).status_code == 409
    assert c.post("/api/auth/signup", json={"name": "B", "email": "geçersiz", "password": "uzun-şifre-1"}).status_code == 422
    assert c.post("/api/auth/signup", json={"name": "B", "email": _email(), "password": "kısa"}).status_code == 422


def test_cookie_tampering_and_expiry(protected):
    c = _client()
    _, user = _signup(c)
    good = auth.make_user_cookie(user["id"])
    assert auth.user_id_from_cookie(good) == user["id"]
    forged = good.replace(f"u.{user['id']}.", f"u.{user['id'] + 1}.", 1)
    assert auth.user_id_from_cookie(forged) is None
    assert auth.user_id_from_cookie(auth.make_user_cookie(user["id"], now=0)) is None
    assert auth.user_id_from_cookie(auth.make_user_cookie(user["id"], key="başka-anahtar")) is None


def test_login_rate_limit(protected):
    c = _client()
    email, _ = _signup(c)
    codes = [c.post("/api/auth/login", json={"email": email, "password": f"yanlış-{i}"}).status_code
             for i in range(11)]
    assert codes[-1] == 429


def test_admin_password_still_works_and_sees_all(protected):
    a, b = _client(), _client()
    _signup(a)
    sid = _site(a, f"a{secrets.token_hex(3)}.example")
    assert b.post("/api/auth/login", json={"password": "yanlış"}).status_code == 401
    assert b.post("/api/auth/login", json={"password": PANEL}).status_code == 204
    assert b.get("/api/auth/status").json()["admin"] is True
    assert sid in [s["id"] for s in b.get("/api/sites").json()]
    assert b.get("/api/goals", params={"site": sid}).status_code == 200


def test_site_isolation(protected, sample_site):
    a, b = _client(), _client()
    _signup(a)
    _signup(b)
    sa = _site(a, f"a{secrets.token_hex(3)}.example")
    sb = _site(b, f"b{secrets.token_hex(3)}.example")
    assert fetchone("SELECT owner_user_id FROM sites WHERE id=%s", (sa,))["owner_user_id"] is not None
    ids_a = [s["id"] for s in a.get("/api/sites").json()]
    assert sa in ids_a and sample_site in ids_a and sb not in ids_a
    # query parameter
    assert a.get("/api/goals", params={"site": sa}).status_code == 200
    assert a.get("/api/goals", params={"site": sb}).status_code == 404
    assert a.get("/api/overview", params={"site": sb}).status_code == 404
    assert a.get("/api/heatmap/pages", params={"site": sb}).status_code == 404
    assert a.get("/api/meta/status", params={"site": sb}).status_code == 404
    # path parameter
    assert a.get(f"/api/sites/{sb}/setup").status_code == 404
    assert a.patch(f"/api/sites/{sb}", json={"name": "ele geçirildi"}).status_code == 404
    assert a.delete(f"/api/sites/{sb}", params={"confirm": sb}).status_code == 404
    assert fetchone("SELECT name FROM sites WHERE id=%s", (sb,))["name"] != "ele geçirildi"
    # JSON body
    assert a.post("/api/query", json={"site": sb, "metrics": ["sessions"]}).status_code == 404
    assert a.post("/api/agent/chat", json={"site": sb, "message": "merhaba"}).status_code == 404
    assert a.post("/api/meta/ad-accounts/select", json={"site": sb, "account_id": "1"}).status_code == 404
    assert a.post("/api/saved_reports", json={"site": sb, "name": "x", "spec": {}}).status_code == 404
    assert a.post("/api/goals", json={"site": sb, "name": "x", "kind": "event", "match": "x"}).status_code == 404
    # body site cannot be laundered through an owned query site
    assert a.post("/api/goals", params={"site": sa},
                  json={"site": sb, "name": "x", "kind": "event", "match": "x"}).status_code == 404


def test_sample_site_is_read_only_for_accounts(protected, sample_site):
    c = _client()
    _signup(c)
    assert c.get("/api/goals", params={"site": sample_site}).status_code == 200
    assert c.delete(f"/api/sites/{sample_site}", params={"confirm": sample_site}).status_code == 403
    assert c.patch(f"/api/sites/{sample_site}", json={"name": "x"}).status_code == 403
    assert fetchone("SELECT 1 FROM sites WHERE id=%s", (sample_site,))


def test_open_dev_mode_unchanged(monkeypatch):
    monkeypatch.setattr(config, "AUTH_SECRET", "")
    monkeypatch.setattr(config, "PANEL_PASSWORD", "")
    c = _client()
    assert c.get("/api/sites").status_code == 200
    assert c.get("/api/auth/status").json() == {"required": False, "authenticated": True, "user": None, "admin": True}


def test_leads(protected):
    c = _client()
    email = _email()
    r = c.post("/api/leads", json={"name": "Mert", "email": email, "company": "Ajans X", "kind": "agency",
                                   "message": "Detay istiyorum"})
    assert r.status_code == 204
    row = fetchone("SELECT * FROM leads WHERE email=%s", (email,))
    assert row and row["kind"] == "agency" and row["company"] == "Ajans X"
    assert c.post("/api/leads", json={"name": "M", "email": "geçersiz"}).status_code == 422
    assert c.post("/api/leads", json={"name": "M", "email": email, "kind": "başka"}).status_code == 422
    bot = _email()
    assert c.post("/api/leads", json={"name": "B", "email": bot, "website": "http://spam"}).status_code == 204
    assert fetchone("SELECT 1 FROM leads WHERE email=%s", (bot,)) is None
