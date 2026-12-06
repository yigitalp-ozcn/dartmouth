"""Faz 0.2: an empty PANEL_PASSWORD must stop a production API; local development keeps working without one."""
import pytest

from app import config


@pytest.mark.parametrize("env,url", [("production", "http://localhost:3000"), ("", "https://analytics.example.com"),
                                     ("", "http://10.0.0.5:3000")])
def test_production_without_password_refuses_to_start(env, url):
    with pytest.raises(RuntimeError, match="PANEL_PASSWORD"):
        config.check_panel_password(env=env, public_url=url, password="", secret="")


def test_production_with_only_auth_secret_starts():
    config.check_panel_password(env="production", public_url="https://a.example", password="", secret="s" * 32)


@pytest.mark.parametrize("url", ["http://localhost:3000", "http://127.0.0.1:8000"])
def test_local_without_password_starts(url):
    config.check_panel_password(env="", public_url=url, password="", secret="")


def test_production_with_password_starts():
    config.check_panel_password(env="production", public_url="https://a.example", password="secret")


def test_lifespan_runs_the_check(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(config, "PANEL_PASSWORD", "")
    monkeypatch.setattr(config, "AUTH_SECRET", "")
    monkeypatch.setattr(config, "ENV", "production")
    with pytest.raises(RuntimeError, match="PANEL_PASSWORD"):
        with TestClient(app):
            pass


def test_health_reports_commit(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(config, "COMMIT", "abc1234")
    r = TestClient(app).get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "commit": "abc1234"}
