"""Faz 0.3: report delete and goal PATCH/DELETE require `site` (another site's record is 404); ranges over 400 days
are 422 on analytics, heatmap and agent endpoints; the sessions(site_id, ended_at) index exists."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db import conn, fetchone
from app.main import app

S1, S2 = "scope1", "scope2"
client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def sites():
    with conn() as c:
        for s in (S1, S2):
            c.execute("DELETE FROM sites WHERE id=%s", (s,))
            c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'T','s.example','UTC')", (s,))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id IN (%s,%s)", (S1, S2))


def test_report_delete_is_site_scoped():
    rid = client.post("/api/saved_reports", json={"site": S1, "name": "r", "spec": {}}).json()["id"]
    assert client.delete(f"/api/saved_reports/{rid}").status_code == 422
    assert client.delete(f"/api/saved_reports/{rid}", params={"site": S2}).status_code == 404
    assert fetchone("SELECT 1 FROM saved_reports WHERE id=%s", (rid,))
    assert client.delete(f"/api/saved_reports/{rid}", params={"site": S1}).status_code == 200


def test_goal_patch_delete_are_site_scoped():
    g = client.post("/api/goals", json={"site": S1, "name": "Buy", "kind": "event", "match": "purchase"}).json()
    assert client.patch(f"/api/goals/{g['id']}", json={"name": "X"}).status_code == 422
    assert client.patch(f"/api/goals/{g['id']}", params={"site": S2}, json={"name": "X"}).status_code == 404
    assert client.delete(f"/api/goals/{g['id']}").status_code == 422
    assert client.delete(f"/api/goals/{g['id']}", params={"site": S2}).status_code == 404
    assert fetchone("SELECT name FROM goals WHERE id=%s", (g["id"],))["name"] == "Buy"
    assert client.patch(f"/api/goals/{g['id']}", params={"site": S1}, json={"name": "X"}).json()["name"] == "X"
    assert client.delete(f"/api/goals/{g['id']}", params={"site": S1}).status_code == 200


@pytest.mark.parametrize("path", ["/api/overview", "/api/sessions", "/api/heatmap/pages", "/api/agent/suggestions"])
def test_range_limit_400_days(path):
    to = date(2026, 12, 1)
    ok = {"site": S1, "from": str(to - timedelta(days=399)), "to": str(to)}     # 400 days inclusive
    long = {"site": S1, "from": str(to - timedelta(days=400)), "to": str(to)}   # 401 days
    assert client.get(path, params=ok).status_code == 200, path
    r = client.get(path, params=long)
    assert r.status_code == 422 and "400" in r.json()["detail"], path


def test_agent_context_range_limit():
    r = client.post("/api/agent/chat", json={"site": S1, "message": "x",
                                             "context": {"from": "2024-01-01", "to": "2026-12-01"}})
    assert r.status_code == 422


def test_sessions_ended_index_exists():
    assert fetchone("SELECT 1 FROM pg_indexes WHERE indexname='sessions_site_ended'")
