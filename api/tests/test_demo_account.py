"""Demo account (app.maintenance.demo_account): the account owns the sample site, logs in with a short password set
by the operator, may write to it; another account still sees the sample read-only."""
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import conn, fetchone
from app.main import app
from app.maintenance import demo_account as D


@pytest.fixture()
def protected(monkeypatch):
    monkeypatch.setattr(config, "AUTH_SECRET", "test-secret-" + "y" * 20)
    monkeypatch.setattr(config, "PANEL_PASSWORD", "yönetici-şifre")


@pytest.fixture()
def demo_owner_restored():
    before = fetchone("SELECT owner_user_id, is_sample FROM sites WHERE id='demo'")
    yield
    if before:
        with conn() as c:
            c.execute("UPDATE sites SET owner_user_id=%(o)s, is_sample=%(s)s WHERE id='demo'",
                      {"o": before["owner_user_id"], "s": before["is_sample"]})


def test_needs_seed_rules():
    now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    st = {"synthetic_sessions": 0, "newest_synthetic": None}
    assert D.needs_seed(st, "auto", now) and not D.needs_seed(st, "never", now)
    fresh = {"synthetic_sessions": 10, "newest_synthetic": (now - timedelta(hours=3)).isoformat()}
    stale = {"synthetic_sessions": 10, "newest_synthetic": (now - timedelta(days=2)).isoformat()}
    assert not D.needs_seed(fresh, "auto", now) and D.needs_seed(fresh, "always", now)
    assert D.needs_seed(stale, "auto", now)


def test_demo_account_owns_sample_and_others_stay_read_only(protected, demo_owner_restored):
    email = f"demo{secrets.token_hex(3)}@example.com"
    out = D.apply(email, "demo", seed="never")
    assert out["account"]["owns"] == "demo"
    site = fetchone("SELECT owner_user_id, is_sample FROM sites WHERE id='demo'")
    assert site["is_sample"] and site["owner_user_id"] == out["account"]["id"]

    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": "demo"}).status_code == 204
    assert "demo" in [s["id"] for s in c.get("/api/sites").json()]
    assert c.get("/api/funnel", params={"site": "demo"}).status_code == 200
    # the owner may write to its site (here a harmless rename back to the same name)
    name = fetchone("SELECT name FROM sites WHERE id='demo'")["name"]
    assert c.patch("/api/sites/demo", json={"name": name}).status_code == 200

    other = TestClient(app)
    r = other.post("/api/auth/signup", json={"name": "B", "email": f"b{secrets.token_hex(3)}@example.com",
                                              "password": "uzun-şifre-1"})
    assert r.status_code == 201
    assert "demo" in [s["id"] for s in other.get("/api/sites").json()]          # still visible as a sample
    assert other.patch("/api/sites/demo", json={"name": "x"}).status_code == 403  # but read-only

    # running it again resets the password and keeps one account
    D.apply(email, "yeni-demo", seed="never")
    assert fetchone("SELECT count(*) AS n FROM users WHERE email=%(e)s", {"e": email})["n"] == 1
    assert TestClient(app).post("/api/auth/login", json={"email": email, "password": "demo"}).status_code == 401
