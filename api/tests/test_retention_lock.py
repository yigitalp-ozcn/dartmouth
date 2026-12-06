"""Faz 0.2: retention deletes in batches of 5,000 under a per-site advisory lock, never a table lock, so /collect
does not wait behind it (metrics.md "Retention")."""
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db import conn, fetchone
from app.main import app
from app.query import privacy

SITE, OTHER = "tretlock", "tretlive"
UTC = timezone.utc


@pytest.fixture(autouse=True)
def sites():
    with conn() as c:
        for s, d in ((SITE, "r.example"), (OTHER, "live.example")):
            c.execute("DELETE FROM sites WHERE id=%s", (s,))
            c.execute("DELETE FROM visitors WHERE site_id=%s", (s,))
            c.execute("INSERT INTO sites (id,name,domain,timezone,retention_days) VALUES (%s,'T',%s,'UTC',30)", (s, d))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id IN (%s,%s)", (SITE, OTHER))


def _bulk_old_sessions(n: int):
    p = {"s": SITE, "t": datetime.now(UTC) - timedelta(days=40), "n": n, "tag": uuid.uuid4().hex[:8]}
    with conn() as c, c.transaction():
        c.execute("INSERT INTO visitors (id,site_id,first_seen) "
                  "SELECT 'rv'||%(tag)s||g, %(s)s, %(t)s FROM generate_series(1,%(n)s) g", p)
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device) "
                  "SELECT 'rs'||%(tag)s||g, %(s)s, 'rv'||%(tag)s||g, %(t)s, %(t)s, 'direct', 'mobile' "
                  "FROM generate_series(1,%(n)s) g", p)
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) "
                  "SELECT %(s)s, 'rs'||%(tag)s||g, 'rv'||%(tag)s||g, %(t)s, 'page_view', '/' "
                  "FROM generate_series(1,%(n)s) g", p)


def test_batches_of_5000(monkeypatch):
    _bulk_old_sessions(12000)
    calls = []
    orig = privacy._delete_old_batch
    monkeypatch.setattr(privacy, "_delete_old_batch", lambda *a: calls.append(1) or orig(*a))
    out = privacy.apply_retention(SITE)
    assert out["sessions"] == 12000 and out["events"] == 12000 and out["visitors"] == 12000
    assert len(calls) == 3  # 5000 + 5000 + 2000
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id=%s", (SITE,))["n"] == 0
    log = fetchone("SELECT sessions_deleted FROM privacy_log WHERE site_id=%s ORDER BY id DESC LIMIT 1", (SITE,))
    assert log["sessions_deleted"] == 12000


def test_collect_does_not_wait_for_retention():
    """Hold a retention batch transaction open (advisory lock taken, rows being deleted) and ingest meanwhile."""
    _bulk_old_sessions(2000)
    holding, release = threading.Event(), threading.Event()

    def retention_batch():
        with conn() as c, c.transaction():
            privacy.site_lock(c, SITE)
            c.execute("DELETE FROM sessions WHERE site_id=%s AND id IN (SELECT id FROM sessions WHERE site_id=%s LIMIT 1000)",
                      (SITE, SITE))
            holding.set()
            release.wait(10)

    t = threading.Thread(target=retention_batch)
    t.start()
    assert holding.wait(10)
    try:
        client = TestClient(app, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36"})
        for site, host in ((SITE, "r.example"), (OTHER, "live.example")):
            sid = "s-" + uuid.uuid4().hex
            t0 = time.monotonic()
            r = client.post("/collect", json={"site": site, "session_id": sid, "visitor_id": "v-" + uuid.uuid4().hex,
                                              "context": {"url": f"https://{host}/"}, "attribution": {},
                                              "events": [{"type": "page_view", "path": "/"}]})
            assert r.status_code == 204 and time.monotonic() - t0 < 1.0, site
            assert fetchone("SELECT 1 FROM sessions WHERE id=%s", (sid,))
    finally:
        release.set()
        t.join()


def test_no_table_lock_in_retention_code():
    import inspect
    assert "LOCK TABLE" not in inspect.getsource(privacy)
