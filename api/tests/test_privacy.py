"""Faz 5: consent mode, retention and visitor data requests (contracts/metrics.md "Consent mode", "Retention",
"Visitor data request"; api.md "Privacy")."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.config import DATA_DIR
from app.db import conn, fetchall, fetchone, init_schema
from app.main import app

UTC = timezone.utc
RT, VD, PM = "tret", "tvdel", "tpm"
client = TestClient(app)


def _site(c, site):
    c.execute("DELETE FROM sites WHERE id=%s", (site,))
    c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'T','t.example','UTC')", (site,))


def _session(c, site, sid, vid, age_days, events=3, recording=False):
    t0 = datetime.now(UTC) - timedelta(days=age_days)
    c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (vid, site, t0))
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,page_count,event_count,"
              "has_recording,has_full_snapshot) VALUES (%s,%s,%s,%s,%s,'direct','mobile',1,%s,%s,%s)",
              (sid, site, vid, t0, t0 + timedelta(minutes=2), events, recording, recording))
    for i in range(events):
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,%s,'/')",
                  (site, sid, vid, t0 + timedelta(seconds=i), "page_view" if i == 0 else "click"))
    if recording:
        d = DATA_DIR / "recordings" / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / "0.json.gz").write_bytes(b"x")
        c.execute("INSERT INTO recording_chunks (session_id,seq,first_ts,path) VALUES (%s,0,%s,%s)", (sid, t0, str(d / "0.json.gz")))


@pytest.fixture(autouse=True)
def seeded():
    init_schema()
    with conn() as c, c.transaction():
        _site(c, RT)
        _session(c, RT, "rt-old1", "rv1", 400, recording=True)   # past 365 days: deleted with its recording
        _session(c, RT, "rt-old2", "rv2", 380)                   # past 365 days; rv2 also has a recent session
        _session(c, RT, "rt-mid", "rv2", 100, recording=True)    # past 90-day recording period: recording only
        _session(c, RT, "rt-new", "rv3", 5, recording=True)      # kept
        c.execute("INSERT INTO meta_ads (site_id,id,account_id,name) VALUES (%s,'A','acc','Reklam A')", (RT,))
        c.execute("INSERT INTO findings (site_id,title,detail,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,lost_per_day,"
                  "evidence,action) VALUES (%s,'t','d','{}',0.1,40,0.2,40,0.01,5,%s,'a')",
                  (RT, json.dumps([{"session_id": "rt-old1", "t_ms": 0, "note": "x"},
                                   {"session_id": "rt-new", "t_ms": 0, "note": "y"}])))
        _site(c, VD)
        _session(c, VD, "vd-1", "pv1", 3, events=4, recording=True)
        _session(c, VD, "vd-2", "pv1", 1, events=2)
        _session(c, VD, "vd-3", "pv2", 1, events=2)
        _site(c, PM)
    yield


def test_preview_matches_what_cleanup_deletes():
    pv = q.retention_preview(RT)                                      # defaults 365 / 90
    assert pv == {"sessions": 2, "events": 6, "recordings": 2, "visitors": 1}
    assert q.retention_preview(RT, retention_days=30) == {"sessions": 3, "events": 9, "recordings": 2, "visitors": 2}
    out = q.apply_retention(RT)
    assert out == pv
    assert {r["id"] for r in fetchall("SELECT id FROM sessions WHERE site_id=%s", (RT,))} == {"rt-mid", "rt-new"}
    assert {r["id"] for r in fetchall("SELECT id FROM visitors WHERE site_id=%s", (RT,))} == {"rv2", "rv3"}
    assert not (DATA_DIR / "recordings" / "rt-old1").exists() and not (DATA_DIR / "recordings" / "rt-mid").exists()
    assert (DATA_DIR / "recordings" / "rt-new").exists()
    mid = fetchone("SELECT has_recording, recording_deleted_at FROM sessions WHERE id='rt-mid'")
    assert mid["has_recording"] is False and mid["recording_deleted_at"] is not None
    assert q.session_detail("rt-mid")["recording"] == "expired" and q.session_detail("rt-new")["recording"] == "ok"
    assert fetchone("SELECT count(*) AS n FROM meta_ads WHERE site_id=%s", (RT,))["n"] == 1        # Meta kept
    ev = q.findings(RT)[0]["evidence"]                                                            # finding kept
    assert [e["deleted"] for e in ev] == [True, False]
    log = q.privacy_log(RT)
    assert len(log) == 1 and log[0]["action"] == "retention" and log[0]["sessions"] == 2 and log[0]["recordings"] == 2
    assert q.apply_retention(RT) == {"sessions": 0, "events": 0, "recordings": 0, "visitors": 0}
    assert len(q.privacy_log(RT)) == 1                                # nothing deleted, nothing logged


def test_patch_validates_and_needs_confirmation():
    for body in ({"consent_mode": "never"}, {"retention_days": 60}, {"recording_retention_days": 365}):
        assert client.patch(f"/api/sites/{RT}", json=body).status_code == 422
    r = client.patch(f"/api/sites/{RT}", json={"retention_days": 30})
    assert r.status_code == 409 and r.json()["detail"]["preview"]["sessions"] == 3
    assert fetchone("SELECT retention_days FROM sites WHERE id=%s", (RT,))["retention_days"] == 365   # unchanged
    r = client.patch(f"/api/sites/{RT}", json={"retention_days": 30, "confirm_delete": True})
    assert r.status_code == 200 and r.json()["retention_days"] == 30 and r.json()["deleted"]["sessions"] == 3
    # lengthening deletes nothing and needs no confirmation
    r = client.patch(f"/api/sites/{RT}", json={"retention_days": 730, "recording_retention_days": 30})
    assert r.status_code == 200 and r.json()["deleted"]["sessions"] == 0


def test_consent_mode_change_and_tracker_config():
    assert client.get("/t-config", params={"site": PM}).json() == {"consent_mode": "persistent"}
    assert client.get("/t-config", params={"site": "nope"}).status_code == 404
    r = client.patch(f"/api/sites/{PM}", json={"consent_mode": "daily"}).json()
    assert r["consent_mode"] == "daily" and r["consent_mode_changed_at"]
    first = r["consent_mode_changed_at"]
    assert client.patch(f"/api/sites/{PM}", json={"consent_mode": "daily"}).json()["consent_mode_changed_at"] == first
    assert client.get("/t-config", params={"site": PM}).json() == {"consent_mode": "daily"}
    assert client.get("/api/overview", params={"site": PM}).json()["privacy"] == {"consent_mode": "daily",
                                                                                 "consent_mode_changed_at": first}


def test_visitor_export_and_delete():
    r = client.get("/api/privacy/visitor/pv1", params={"site": VD})
    assert r.status_code == 200
    d = r.json()
    assert d["visitor"]["id"] == "pv1" and [s["id"] for s in d["sessions"]] == ["vd-1", "vd-2"]
    assert d["sessions"][0]["has_recording"] is True and len(d["sessions"][0]["events"]) == 4
    assert "path" not in json.dumps(d["sessions"][0].get("recording", {}))           # no recording content
    assert client.get("/api/privacy/visitor/pv1", params={"site": RT}).status_code == 404   # other site
    assert client.get("/api/privacy/visitor/nobody", params={"site": VD}).status_code == 404
    r = client.delete("/api/privacy/visitor/pv1", params={"site": VD})
    assert r.status_code == 200 and r.json() == {"sessions": 2, "events": 6, "recordings": 1}
    assert not (DATA_DIR / "recordings" / "vd-1").exists()
    assert fetchone("SELECT count(*) AS n FROM sessions WHERE visitor_id='pv1'")["n"] == 0
    assert fetchone("SELECT count(*) AS n FROM visitors WHERE id='pv1'")["n"] == 0
    assert fetchone("SELECT count(*) AS n FROM sessions WHERE visitor_id='pv2'")["n"] == 1     # others untouched
    log = client.get("/api/privacy/log", params={"site": VD}).json()
    assert log[0]["action"] == "visitor_delete" and log[0]["sessions"] == 2
    assert "pv1" not in json.dumps(fetchall("SELECT * FROM privacy_log WHERE site_id=%s", (VD,)), default=str)
    assert client.delete("/api/privacy/visitor/pv1", params={"site": VD}).status_code == 404
