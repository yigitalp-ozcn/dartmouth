"""Faz 4: Meta Pixel and Conversions API (contracts/metrics.md, "Meta Pixel and Conversions API", "Pixel health").
Hand-built sites against a fake Graph API; every expected number is worked out in the comments."""
import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import config
from app.agent import tools as T
from app.db import conn, fetchall, fetchone
from app.main import app
from app.meta import capi, graph
from app.query import alerts, pixel
from app.query.core import Filters
from app.query.insights import meta_measurement

UTC = timezone.utc
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
      "Version/17.0 Mobile/15E148 Safari/604.1")
client = TestClient(app, headers={"User-Agent": UA})
TOKEN = "EAAtesttokentesttokentesttoken1234567890"
PIXEL = "555000111"


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setattr(config, "TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(config, "META_APP_SECRET", "s3cret")
    monkeypatch.setattr(config, "PANEL_PASSWORD", "")
    monkeypatch.setattr(config, "AUTH_SECRET", "")


class FakeCapi:
    def __init__(self, status=200):
        self.status, self.calls = status, []

    def __call__(self, req: httpx.Request):
        body = json.loads(req.content or b"{}")
        self.calls.append({"url": str(req.url), "method": req.method, "body": body})
        if self.status >= 400:
            return httpx.Response(self.status, json={"error": {"message": "Invalid parameter", "code": 100}})
        return httpx.Response(200, json={"events_received": len(body.get("data", [])), "fbtrace_id": "TRACE1"})


@pytest.fixture()
def fake(monkeypatch):
    f = FakeCapi()
    monkeypatch.setattr(graph, "_transport_override", httpx.MockTransport(f))
    return f


def new_site(consent="persistent", sample=False, enabled=True, token=True, quality_event=False) -> str:
    site = f"f4-{uuid.uuid4().hex[:8]}"
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain,timezone,consent_mode,is_sample) VALUES (%s,%s,%s,'UTC',%s,%s)",
                  (site, site, f"{site}.example", consent, sample))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort,meta_action_type) "
                  "VALUES (%s,'Satın alma','event','purchase',true,1,'offsite_conversion.fb_pixel_purchase')", (site,))
        c.execute("INSERT INTO meta_pixels (site_id,id,name,is_selected) VALUES (%s,%s,'Test Pixel',true)", (site, PIXEL))
    capi.ensure_defaults(site)
    capi.save_config(site, pixel_id=PIXEL, enabled=enabled, quality_event=quality_event,
                     token=TOKEN if token and not sample else None)
    return site


def drop(site):
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (site,))


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def collect(site, sid, vid, events, consent=True, fbp="fb.1.1700000000000.123", fbc=None, test=False):
    body = {"site": site, "visitor_id": vid, "session_id": sid,
            "context": {"url": f"https://{site}.example/products/kaban?utm_source=x", "screen_w": 390, "ua": UA,
                        "fbp": fbp, "fbc": fbc, "consent": consent, "test": test or None},
            "attribution": {"ad_id": "AD1", "fbclid": "IwAR1"}, "events": events}
    r = client.post("/collect", json=body)
    assert r.status_code == 204, r.text


def purchase_batch(t0):
    """page view (Pixel loaded), the Pixel's own Purchase with an event id, and our purchase 0.2 s before it."""
    return [
        {"type": "page_view", "ts": iso(t0), "path": "/products/kaban",
         "props": {"page_view_id": "pv1", "pixel_present": True, "pixel_loaded": True}},
        {"type": "purchase", "ts": iso(t0 + timedelta(seconds=5)), "path": "/products/kaban",
         "props": {"page_view_id": "pv1", "value": 2890, "currency": "try"}},
        {"type": "pixel_event", "ts": iso(t0 + timedelta(seconds=5.2)), "path": "/products/kaban",
         "props": {"page_view_id": "pv1", "event_name": "Purchase", "event_id": "pc-browser-1", "custom": False}},
    ]


# ====================================================================== outbox and sending
def test_collect_enqueues_and_worker_sends_with_dedup(fake):
    site = new_site()
    try:
        sid, vid = "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex
        t0 = datetime.now(UTC) - timedelta(minutes=2)
        collect(site, sid, vid, purchase_batch(t0), fbc="fb.1.1700000000000.IwAR1")
        rows = fetchall("SELECT source, event_name, status, event_id FROM capi_outbox WHERE site_id=%s ORDER BY event_time",
                        (site,))
        # two mapped events (page_view -> PageView, purchase -> Purchase); the pixel_event itself is never queued
        assert [(r["source"], r["event_name"], r["status"], r["event_id"]) for r in rows] == [
            ("page_view", "PageView", "pending", None), ("purchase", "Purchase", "pending", None)]
        # pixel_event is internal: not counted in the session's events
        assert fetchone("SELECT event_count FROM sessions WHERE id=%s", (sid,))["event_count"] == 2
        # nothing is sent before the rows settle (20 s); then one POST with both events
        assert capi.process_due(now=datetime.now(UTC), site=site)["sent"] == 0 and fake.calls == []
        out = capi.process_due(now=datetime.now(UTC) + timedelta(minutes=1), site=site)
        assert out["sent"] == 2 and len(fake.calls) == 1
        call = fake.calls[0]
        assert call["method"] == "POST" and call["url"].endswith(f"/{PIXEL}/events")
        assert TOKEN not in call["url"] and call["body"]["access_token"] == TOKEN and "appsecret_proof" not in call["body"]
        pv, buy = call["body"]["data"]
        assert buy["event_name"] == "Purchase" and buy["event_id"] == "pc-browser-1"     # the Pixel twin: deduplicated
        assert pv["event_name"] == "PageView" and pv["event_id"].startswith("pc-") and pv["event_id"] != "pc-browser-1"
        assert buy["action_source"] == "website" and buy["event_source_url"] == f"https://{site}.example/products/kaban"
        assert buy["custom_data"] == {"value": 2890, "currency": "TRY"}
        ud = buy["user_data"]
        assert "client_ip_address" not in ud                     # the test client has no IP address ("testclient")
        assert ud["client_user_agent"] == UA and ud["fbp"] == "fb.1.1700000000000.123" and ud["fbc"].endswith("IwAR1")
        assert ud["external_id"] == [hashlib.sha256(vid.encode()).hexdigest()]
        assert not ({"em", "ph"} & set(ud))                                                 # never e-mail or phone
        saved = fetchone("SELECT status, response, sent_at FROM capi_outbox WHERE site_id=%s AND event_name='Purchase'",
                         (site,))
        assert saved["status"] == "sent" and saved["response"] == {"events_received": 2, "fbtrace_id": "TRACE1"}
    finally:
        drop(site)


def test_ip_is_masked_in_stored_payload():
    assert capi.mask_ip("203.0.113.77") == "203.0.113.0"
    assert capi.mask_ip("2001:db8:abcd:12:1:2:3:4") == "2001:db8:abcd::"
    assert capi.mask_ip("testclient") is None
    p = capi.masked({"user_data": {"client_ip_address": "198.51.100.9", "fbp": "x"}})
    assert p["user_data"] == {"client_ip_address": "198.51.100.0", "fbp": "x"}


def test_build_payload_ip_and_consent():
    row = {"event_name": "Purchase", "event_time": datetime(2026, 12, 1, tzinfo=UTC), "event_id": "e1", "source": "purchase",
           "payload": {"_src": {"path": "/thanks", "value": 10}}}
    ctx = {"ip": "203.0.113.7", "ua": "UA", "fbp": None, "fbc": None, "consent_ok": True, "persistent": False,
           "visitor_id": "v1", "origin": "https://a.example"}
    p, why = capi.build_payload(row, ctx, {"consent_mode": "daily"}, None)
    # daily id: no external_id; currency falls back to TRY; full IP goes to Meta (masked only when stored)
    assert why is None and p["user_data"] == {"client_ip_address": "203.0.113.7", "client_user_agent": "UA"}
    assert p["custom_data"] == {"value": 10, "currency": "TRY"} and p["event_time"] == 1796083200   # 2026-12-01 00:00 UTC
    assert p["event_source_url"] == "https://a.example/thanks"
    assert capi.build_payload(row, {**ctx, "consent_ok": False}, {"consent_mode": "ask_first"}, None) == (None, "no_consent")


def test_ask_first_without_consent_is_skipped_never_sent(fake):
    site = new_site(consent="ask_first")
    try:
        sid = "s-" + uuid.uuid4().hex
        collect(site, sid, "v-" + uuid.uuid4().hex, purchase_batch(datetime.now(UTC) - timedelta(minutes=2)),
                consent=False)
        ctx = fetchone("SELECT ip, ua, fbp, fbc, consent_ok FROM capi_session_ctx WHERE session_id=%s", (sid,))
        assert ctx == {"ip": None, "ua": None, "fbp": None, "fbc": None, "consent_ok": False}   # nothing kept
        out = capi.process_due(now=datetime.now(UTC) + timedelta(minutes=1), site=site)
        assert out == {"sent": 0, "preview": 0, "failed": 0, "retry": 0, "skipped": 2} and fake.calls == []
        assert {r["last_error"] for r in fetchall("SELECT last_error FROM capi_outbox WHERE site_id=%s", (site,))} == \
            {"no_consent"}
        # after consent the same site sends
        sid2 = "s-" + uuid.uuid4().hex
        collect(site, sid2, "v-" + uuid.uuid4().hex, purchase_batch(datetime.now(UTC) - timedelta(minutes=2)), consent=True)
        assert capi.process_due(now=datetime.now(UTC) + timedelta(minutes=1), site=site)["sent"] == 2
    finally:
        drop(site)


def test_not_enqueued_when_off_or_test_or_unmapped(fake):
    off = new_site(enabled=False)
    no_token = new_site(token=False)
    on = new_site()
    try:
        for s in (off, no_token):
            collect(s, "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex, purchase_batch(datetime.now(UTC)))
            assert fetchone("SELECT count(*) n FROM capi_outbox WHERE site_id=%s", (s,))["n"] == 0
        collect(on, "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex, purchase_batch(datetime.now(UTC)), test=True)
        assert fetchone("SELECT count(*) n FROM capi_outbox WHERE site_id=%s", (on,))["n"] == 0     # test visit
        capi.save_mappings(on, [{"source": "page_view", "meta_event": "PageView", "send_capi": False}])
        collect(on, "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex, purchase_batch(datetime.now(UTC)))
        assert [r["event_name"] for r in fetchall("SELECT event_name FROM capi_outbox WHERE site_id=%s", (on,))] == \
            ["Purchase"]
    finally:
        for s in (off, no_token, on):
            drop(s)


def test_failure_retries_then_fails(fake):
    fake.status = 400
    site = new_site()
    try:
        collect(site, "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex,
                purchase_batch(datetime.now(UTC) - timedelta(minutes=2))[:2])
        t = datetime.now(UTC) + timedelta(minutes=1)
        out = capi.process_due(now=t, site=site)
        assert out["retry"] == 2 and out["sent"] == 0
        r = fetchone("SELECT attempts, next_attempt_at, last_error, status FROM capi_outbox WHERE site_id=%s LIMIT 1", (site,))
        assert r["attempts"] == 1 and r["status"] == "pending" and "Invalid parameter" in r["last_error"]
        assert r["next_attempt_at"] == t + timedelta(minutes=2)                    # 2^1 minutes
        assert capi.process_due(now=t + timedelta(minutes=1), site=site)["retry"] == 0   # not due yet
        for k in range(2, 6):                                                      # attempts 2..5: the 5th fails
            t = t + timedelta(minutes=2 ** (k - 1))
            out = capi.process_due(now=t, site=site)
        assert out["failed"] == 2
        assert {r["status"] for r in fetchall("SELECT status FROM capi_outbox WHERE site_id=%s", (site,))} == {"failed"}
        assert len(fake.calls) == 5
    finally:
        drop(site)


def test_sample_site_previews_and_never_calls_meta(fake):
    site = new_site(sample=True)
    try:
        collect(site, "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex,
                purchase_batch(datetime.now(UTC) - timedelta(minutes=2)))
        out = capi.process_due(now=datetime.now(UTC) + timedelta(minutes=1), site=site)
        assert out["preview"] == 2 and fake.calls == []
        t = capi.send_test(site, "203.0.113.5", "UA")
        assert t["preview"] and not t["sent"] and t["payload"]["user_data"]["client_ip_address"] == "203.0.113.0"
        assert fake.calls == []
    finally:
        drop(site)


def test_test_event_sends_with_code(fake):
    site = new_site()
    try:
        capi.save_config(site, test_event_code="TEST123")
        r = client.post("/api/meta/capi/test", json={"site": site})
        assert r.status_code == 200 and r.json()["sent"] and r.json()["events_received"] == 1
        assert r.json()["fbtrace_id"] == "TRACE1"
        assert fake.calls[0]["body"]["test_event_code"] == "TEST123"
        assert fake.calls[0]["body"]["data"][0]["event_name"] == "PageView"
    finally:
        drop(site)


# ====================================================================== settings API
def test_capi_settings_never_echo_the_token():
    site = new_site(token=False)
    try:
        r = client.put("/api/meta/capi", json={"site": site, "token": TOKEN, "test_event_code": " T9 "})
        assert r.status_code == 200 and TOKEN not in r.text
        b = r.json()
        assert b["token_set"] and b["can_send"] and b["test_event_code"] == "T9" and b["pixel"]["id"] == PIXEL
        stored = fetchone("SELECT token_encrypted FROM capi_config WHERE site_id=%s", (site,))["token_encrypted"]
        assert TOKEN.encode() not in bytes(stored)
        assert client.get(f"/api/meta/capi?site={site}").text.count(TOKEN) == 0
        r = client.put("/api/meta/capi", json={"site": site, "clear_token": True})
        assert not r.json()["token_set"] and not r.json()["can_send"]
        assert client.put("/api/meta/capi", json={"site": site, "token": "short"}).status_code == 400
    finally:
        drop(site)


def test_sample_site_refuses_a_token():
    site = new_site(sample=True)
    try:
        assert client.put("/api/meta/capi", json={"site": site, "token": TOKEN}).status_code == 409
    finally:
        drop(site)


def test_mappings_conflicts_and_validation():
    assert capi.conflicts("Purchase", "lead") and not capi.conflicts("Purchase", "omni_purchase")
    assert not capi.conflicts("Purchase", None) and not capi.conflicts("PageView", "lead")
    assert not capi.conflicts("MyEvent", "offsite_conversion.custom.123") and capi.conflicts("MyEvent", "purchase")
    site = new_site()
    try:
        with conn() as c:
            c.execute("UPDATE goals SET meta_action_type='lead' WHERE site_id=%s", (site,))
        rows = {m["source"]: m for m in client.get(f"/api/meta/capi?site={site}").json()["mappings"]}
        p = rows["purchase"]
        assert p["meta_event"] == "Purchase" and p["conflict"] and p["goal"]["is_primary"]
        assert "offsite_conversion.fb_pixel_purchase" in p["expected_action_types"]
        assert rows["page_view"]["meta_event"] == "PageView" and not rows["page_view"]["conflict"]
        assert client.put("/api/meta/capi/mappings", json={"site": site, "rows": [
            {"source": "purchase", "meta_event": "bad name!", "send_capi": True}]}).status_code == 400
        r = client.put("/api/meta/capi/mappings", json={"site": site, "rows": [
            {"source": "purchase", "meta_event": "Lead", "send_capi": True}]})
        assert not {m["source"]: m for m in r.json()["mappings"]}["purchase"]["conflict"]   # lead counts Lead
    finally:
        drop(site)


def test_refresh_pixels_reads_adspixels(monkeypatch):
    site = new_site(token=False)
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, json={"data": [{"id": "777", "name": "Mağaza Pixel", "last_fired_time": "2026-12-01T10:00:00+0000"}]})
    monkeypatch.setattr(graph, "_transport_override", httpx.MockTransport(handler))
    from app.meta import store
    monkeypatch.setattr(store, "selected_account", lambda s: {"id": "42"})
    monkeypatch.setattr(store, "get_token", lambda s: "CONN-TOKEN")
    try:
        r = client.post("/api/meta/pixels/refresh", json={"site": site})
        assert r.status_code == 200 and "/act_42/adspixels" in seen[0] and "CONN-TOKEN" not in seen[0]
        ids = {p["id"]: p for p in r.json()["pixels"]}
        assert ids["777"]["name"] == "Mağaza Pixel" and ids[PIXEL]["is_selected"]
        r = client.post("/api/meta/pixels/select", json={"site": site, "pixel_id": "777"})
        assert [p["id"] for p in r.json()["pixels"] if p["is_selected"]] == ["777"]
        assert capi.get_config(site)["pixel_id"] == "777"
        assert client.post("/api/meta/pixels/select", json={"site": site, "pixel_id": "nope"}).status_code == 404
    finally:
        drop(site)


# ====================================================================== Pixel health
D = date(2026, 11, 20)
NOW = datetime(2026, 11, 26, 12, tzinfo=UTC)


def health_site(n_sessions=40, missing_checkout=4, blocked=10, purchases=30, pixel_purchases=22, dup=0):
    """n sessions on one day; each: a product page view (Pixel present) and a checkout page view. The first
    `missing_checkout` checkouts have no Pixel; the first `blocked` sessions never load it. The first `purchases`
    sessions buy on the checkout page; the Pixel fires Purchase in the first `pixel_purchases` of them."""
    site = new_site()
    t = datetime(2026, 11, 20, 10, tzinfo=UTC)
    with conn() as c:
        c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,is_selected) VALUES (%s,'A1','Acc','TRY',true)",
                  (site,))
        c.execute("INSERT INTO meta_ads (site_id,id,account_id,name) VALUES (%s,'AD1','A1','Reklam 1')", (site,))
        c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,actions) VALUES (%s,'AD1',%s,100,%s)",
                  (site, D, json.dumps([{"action_type": "offsite_conversion.fb_pixel_purchase", "value": "25"},
                                        {"action_type": "omni_purchase", "value": "25"}])))
        for i in range(n_sessions):
            sid = f"{site}-s{i}"
            st = t + timedelta(minutes=i)
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,browser,page_count) "
                      "VALUES (%s,%s,%s,%s,%s,'AD1','meta','mobile',%s,2)",
                      (sid, site, "v" + sid, st, st + timedelta(seconds=60), "Safari" if i < 20 else "Chrome"))
            loaded = i >= blocked
            for k, (path, present) in enumerate((("/p", True), ("/checkout", i >= missing_checkout))):
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,props) VALUES "
                          "(%s,%s,%s,%s,'page_view',%s,%s)",
                          (site, sid, "v" + sid, st + timedelta(seconds=k * 10), path,
                           json.dumps({"page_view_id": f"pv{k}", "pixel_present": present,
                                       "pixel_loaded": present and loaded})))
            if i < purchases:
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,props) VALUES "
                          "(%s,%s,%s,%s,'purchase','/checkout',%s)",
                          (site, sid, "v" + sid, st + timedelta(seconds=15), json.dumps({"page_view_id": "pv1"})))
            if i < pixel_purchases:
                for d in range(1 + (i < dup)):
                    c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path,props) VALUES "
                              "(%s,%s,%s,%s,'pixel_event','/checkout',%s)",
                              (site, sid, "v" + sid, st + timedelta(seconds=15.3 + d),
                               json.dumps({"page_view_id": "pv1", "event_name": "Purchase", "event_id": f"px-{i}-{d}"})))
    return site


def F(site):
    return Filters(site=site, date_from=D, date_to=D, now=NOW)


def test_pixel_health_hand_worked():
    # 40 sessions; checkout without Pixel in 4 -> 4 / 40 = 10 % (not > 10 %: no missing-pages status yet)
    # blocked 10 of 40 Pixel sessions = 25 % > 20 % -> pixel_blocked_high (Safari 10 / 20 = 50 %)
    # purchases 30; the Pixel fired 22, but sessions 0-9 never loaded it -> 12 loaded; 12 / 30 = 40 % < 75 % -> undercount
    site = health_site()
    try:
        h = pixel.pixel_health(F(site))
        codes = [s["code"] for s in h["statuses"]]
        assert codes == ["pixel_blocked_high", "pixel_undercount"] and h["status"] == "pixel_blocked_high"
        ck = next(p for p in h["pages_without_pixel"] if p["path"] == "/checkout")
        assert (ck["without"], ck["page_views"], ck["share"]) == (4, 40, 0.1)
        nl = h["not_loaded"]
        assert (nl["sessions"], nl["base"], nl["share"]) == (10, 40, 0.25)
        saf = next(b for b in nl["by_browser"] if b["key"] == "Safari")
        assert (saf["sessions"], saf["base"], saf["share"]) == (10, 20, 0.5)
        buy = next(e for e in h["events"] if e["meta_event"] == "Purchase")
        assert (buy["ours"], buy["goal_sessions"], buy["pixel"], buy["pixel_ratio"]) == (30, 30, 12, 0.4)
        # Meta's number is the measurement audit's: the Pixel purchase action only (omni is the same sales) = 25
        assert buy["meta_reported"] == 25.0 and buy["is_primary"]
        audit = meta_measurement(F(site))
        assert sum(r["meta_count"] for r in audit["rows"]) == buy["meta_reported"]
        ev = {e["meta_event"]: e for e in h["events"]}
        assert ev["AddToCart"]["meta_reported"] is None     # never reported by Meta: unknown, not zero
        assert h["dataset_quality"] == {"available": False, "reason": "no_token", "events": []} or \
            h["dataset_quality"]["available"] is False
    finally:
        drop(site)


def test_pixel_health_boundaries():
    # 5 of 40 checkouts without the Pixel = 12.5 % > 10 % -> pixel_missing_pages; nobody blocked
    # purchases 30, the Pixel fires 45 (15 sessions twice) -> 150 % > 125 % -> pixel_overcount
    site = health_site(missing_checkout=5, blocked=0, purchases=30, pixel_purchases=30, dup=15)
    try:
        h = pixel.pixel_health(F(site))
        # the fixture writes Pixel calls for sessions 0-4 too, but their checkout page view has pixel_loaded false,
        # so they do not count: sessions 5-29 = 25, plus the doubles of sessions 5-14 = 10 -> 35 / 30 = 116.7 %
        codes = [s["code"] for s in h["statuses"]]
        assert codes == ["pixel_missing_pages"]
        assert next(e for e in h["events"] if e["meta_event"] == "Purchase")["pixel"] == 35
    finally:
        drop(site)
    site = health_site(missing_checkout=0, blocked=0, purchases=30, pixel_purchases=30, dup=10)
    try:   # 40 / 30 = 133 % -> overcount
        assert [s["code"] for s in pixel.pixel_health(F(site))["statuses"]] == ["pixel_overcount"]
    finally:
        drop(site)
    site = health_site(n_sessions=29, missing_checkout=10, blocked=10, purchases=29, pixel_purchases=0)
    try:   # 29 sessions: every denominator is below 30 -> low data, no status at all
        assert pixel.pixel_health(F(site))["status"] == "ok"
    finally:
        drop(site)


def test_no_pixel_anywhere_and_dedup_status():
    site = health_site(n_sessions=30, missing_checkout=30, blocked=0, purchases=0, pixel_purchases=0)
    try:
        with conn() as c:
            c.execute("UPDATE events SET props = props || '{\"pixel_present\": false, \"pixel_loaded\": false}' "
                      "WHERE site_id=%s", (site,))
            # 30 CAPI rows sent, none with a Pixel twin -> dedup 0 % -> no_dedup
            for i in range(30):
                c.execute("INSERT INTO capi_outbox (site_id,source_key,session_id,source,event_name,event_id,event_time,"
                          "status,sent_at) VALUES (%s,%s,%s,'page_view','PageView',%s,%s,'sent',%s)",
                          (site, f"k{i}", f"{site}-s{i}", f"pc-{i}", datetime(2026, 11, 20, 10, i, tzinfo=UTC),
                           datetime(2026, 11, 20, 10, i, 30, tzinfo=UTC)))
        h = pixel.pixel_health(F(site))
        assert [s["code"] for s in h["statuses"]] == ["no_pixel", "no_dedup"]
        assert h["dedup"] == {"matched": 0, "base": 30, "rate": 0.0, "low_data": False} and h["latency_s"] == 30.0
        # alerts: no_pixel never alerts; no_dedup does, once (quiet period)
        found = pixel.check_alerts(site, datetime(2026, 11, 21, 6, tzinfo=UTC))
        assert [a["key"] for a in found] == ["no_dedup"] and found[0]["kind"] == "pixel"
        assert alerts.store(site, found, datetime(2026, 11, 21, 6, tzinfo=UTC)) == 1
        assert alerts.store(site, found, datetime(2026, 11, 21, 7, tzinfo=UTC)) == 0
    finally:
        drop(site)


def test_pixel_event_is_internal():
    site = health_site(n_sessions=30)
    try:
        types = {r["type"] for r in client.get(f"/api/events?site={site}&from={D}&to={D}").json()}
        assert "pixel_event" not in types and "purchase" in types
        r = client.get(f"/api/meta/pixel-health?site={site}&from={D}&to={D}")
        assert r.status_code == 200 and r.json()["events"][0]["meta_event"] == "Purchase"
        assert client.get(f"/api/meta/pixel-health?site=nope-{uuid.uuid4().hex[:6]}").status_code == 404
    finally:
        drop(site)


def test_agent_tool_pixel_health():
    site = health_site()
    try:
        out = T.get_pixel_health(site, D, D)
        assert out["status"] == "pixel_blocked_high"
        assert out["statuses"][0]["meaning"] and out["statuses"][0]["numbers"]["groups"]
        buy = next(e for e in out["events"] if e["meta_event"] == "Purchase")
        assert buy["our_events"] == 30 and buy["pixel_events_loaded"] == 12 and buy["pixel_vs_ours_pct"] == 40.0
        assert buy["meta_reported"] == 25.0
        assert out["pixel_not_loaded"]["pct"] == 25.0
        assert T.TOOL_LABELS["get_pixel_health"] == "Pixel sağlığı okunuyor"
    finally:
        drop(site)


def test_quality_event_enqueued_once_when_qualified():
    site = new_site(quality_event=True)
    try:
        st = datetime.now(UTC) - timedelta(minutes=5)
        n = capi.enqueue_quality(site, [("s1", 0.7, 0, st), ("s2", 0.9, 3, st)])
        assert n == 2
        capi.enqueue_quality(site, [("s1", 0.8, 0, st)])                 # once per session
        rows = fetchall("SELECT source_key, event_name, event_id FROM capi_outbox WHERE site_id=%s ORDER BY 1", (site,))
        assert [(r["source_key"], r["event_name"], r["event_id"]) for r in rows] == [
            ("pcq-s1", "PostclickQualifiedVisit", "pcq-s1"), ("pcq-s2", "PostclickQualifiedVisit", "pcq-s2")]
        off = new_site(quality_event=False)
        try:
            assert capi.enqueue_quality(off, [("s3", 0.9, 0, st)]) == 0
        finally:
            drop(off)
    finally:
        drop(site)


def test_visitor_deletion_removes_capi_rows(fake):
    site = new_site()
    try:
        sid, vid = "s-" + uuid.uuid4().hex, "v-" + uuid.uuid4().hex
        collect(site, sid, vid, purchase_batch(datetime.now(UTC) - timedelta(minutes=2)))
        assert fetchone("SELECT count(*) n FROM capi_outbox WHERE session_id=%s", (sid,))["n"] == 2
        from app.query import privacy
        assert privacy.visitor_delete(site, vid)["sessions"] == 1
        assert fetchone("SELECT count(*) n FROM capi_outbox WHERE session_id=%s", (sid,))["n"] == 0
        assert fetchone("SELECT count(*) n FROM capi_session_ctx WHERE session_id=%s", (sid,))["n"] == 0
    finally:
        drop(site)
