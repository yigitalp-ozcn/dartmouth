"""Meta connection, sync, link check and matching against a fake Graph API (httpx.MockTransport).
No request ever leaves the machine."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import hashlib
import hmac
import json
import logging
import threading
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import config
from app import query as q
from app.db import conn, fetchall, fetchone
from app.main import app
from app.meta import graph, store, sync
from app.meta.linkcheck import fix_text, link_status
from app.meta.text import tr_lower

SITE = "mtest"
UTC = timezone.utc
SHORT = "EAAshortSECRETtoken111"
LONG = "EAAlongSECRETtoken222"
ENV = "EAAenvSECRETtoken333"
SECRET = "app-secret-xyz"
ACCT = "555"


class FakeMeta:
    """Answers the Graph endpoints this integration uses and records every request."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.perms = [{"permission": "ads_read", "status": "granted"}, {"permission": "public_profile", "status": "granted"}]
        self.exchange_fails = False
        self.debug_expires = 1_900_000_000
        self.fail: dict[str, list] = {}  # path suffix -> queued (status, json, headers)
        self.spend = "10.50"
        self.ads_pages = 3

    def page(self, req, rows, key):
        """Split rows into pages linked by paging.next (absolute URLs, as Meta sends)."""
        n = int(parse_qs(urlsplit(str(req.url)).query).get("p", ["0"])[0])
        size = max(1, -(-len(rows) // self.ads_pages)) if key == "ads" else len(rows) or 1
        chunk = rows[n * size:(n + 1) * size]
        body = {"data": chunk}
        if (n + 1) * size < len(rows):
            body["paging"] = {"next": f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/act_{ACCT}/{key}"
                                      f"?p={n + 1}&access_token=LEAKED&limit=200"}
        return body

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        path = req.url.path.split(f"/{config.META_GRAPH_VERSION}/", 1)[-1]
        qs = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        for suffix, queue in self.fail.items():
            if path.endswith(suffix) and queue:
                status, body, headers = queue.pop(0)
                return httpx.Response(status, json=body, headers=headers)
        if path == "oauth/access_token":
            if qs.get("grant_type") == "fb_exchange_token":
                if self.exchange_fails:
                    return httpx.Response(400, json={"error": {"code": 100, "message": "nope"}})
                return httpx.Response(200, json={"access_token": LONG, "expires_in": 5184000})
            if qs.get("code") == "good":
                return httpx.Response(200, json={"access_token": SHORT, "expires_in": 3600})
            return httpx.Response(400, json={"error": {"code": 100, "message": "bad code"}})
        if path == "debug_token":
            return httpx.Response(200, json={"data": {"expires_at": self.debug_expires, "is_valid": True}})
        if path == "me":
            return httpx.Response(200, json={"id": "u1"})
        if path == "me/permissions":
            return httpx.Response(200, json={"data": self.perms})
        if path == "me/adaccounts":
            return httpx.Response(200, json={"data": [{"id": f"act_{ACCT}", "account_id": ACCT, "name": "Test hesap",
                                                       "currency": "TRY", "timezone_name": "Europe/Istanbul",
                                                       "account_status": 1}]})
        if path.endswith("/campaigns"):
            return httpx.Response(200, json={"data": [{"id": "c1", "name": "Kış 2026", "effective_status": "ACTIVE",
                                                       "created_time": "2026-11-01T10:00:00+0000",
                                                       "updated_time": "2026-11-02T10:00:00+0000"}]})
        if path.endswith("/adsets"):
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Set 1", "campaign_id": "c1",
                                                       "effective_status": "ACTIVE"}]})
        if path.endswith("/ads"):
            ads = [{"id": f"a{i}", "name": f"Reklam {i}", "adset_id": "s1", "campaign_id": "c1",
                    "effective_status": "ACTIVE" if i < 4 else "PAUSED",
                    "creative": {"title": f"Başlık {i}", "body": "Metin", "thumbnail_url": f"https://cdn/{i}.jpg",
                                 "url_tags": "utm_source=facebook&ad_id={{ad.id}}" if i != 2 else "utm_source=facebook",
                                 "object_story_spec": {"link_data": {"link": "https://shop.example/p"}}}}
                   for i in range(1, 7)]
            return httpx.Response(200, json=self.page(req, ads, "ads"))
        if path.endswith("/insights"):
            tr = json.loads(qs["time_range"])
            rows = [{"ad_id": "a1", "date_start": tr["until"], "date_stop": tr["until"], "spend": self.spend,
                     "impressions": "1000", "clicks": "30", "inline_link_clicks": "20", "account_currency": "TRY",
                     "actions": [{"action_type": "link_click", "value": "20"}],
                     "action_values": [{"action_type": "purchase", "value": "99.90"}]}]
            return httpx.Response(200, json={"data": rows})
        return httpx.Response(404, json={"error": {"code": 803, "message": f"unknown {path}"}})


@pytest.fixture(scope="module")
def mp():
    m = pytest.MonkeyPatch()
    m.setattr(config, "META_APP_ID", "123")
    m.setattr(config, "META_APP_SECRET", SECRET)
    m.setattr(config, "META_CONFIG_ID", "cfg9")
    m.setattr(config, "META_REDIRECT_URI", "http://testserver/api/meta/callback")
    m.setattr(config, "META_ACCESS_TOKEN", "")
    m.setattr(config, "TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    m.setattr(config, "META_SYNC_INTERVAL_MIN", 0)
    m.setattr(config, "PANEL_PASSWORD", "")
    m.setattr(config, "AUTH_SECRET", "")
    yield m
    m.undo()


@pytest.fixture()
def fake(monkeypatch):
    f = FakeMeta()
    monkeypatch.setattr(graph, "_transport_override", httpx.MockTransport(f))
    monkeypatch.setattr(graph.time, "sleep", lambda s: f.__dict__.setdefault("slept", []).append(s))
    return f


@pytest.fixture(scope="module")
def client(mp):
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_site(mp):
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'M','m.example')", (SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)",
                  (SITE,))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (SITE,))


def _connect(client, fake, ret="settings"):
    r = client.get(f"/api/meta/connect?site={SITE}&return={ret}", follow_redirects=False)
    assert r.status_code == 302
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    return client.get(f"/api/meta/callback?code=good&state={state}", follow_redirects=False)


def _connected(client, fake):
    assert "meta=connected" in _connect(client, fake).headers["location"]
    client.get(f"/api/meta/ad-accounts?site={SITE}")
    assert store.select_account(SITE, ACCT)


# ---------------- OAuth ----------------
def test_connect_redirects_to_meta_dialog(client, fake):
    r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    assert r.status_code == 302
    loc = urlsplit(r.headers["location"])
    qs = parse_qs(loc.query)
    assert loc.netloc == "www.facebook.com" and loc.path.endswith("/dialog/oauth")
    assert qs["config_id"] == ["cfg9"] and qs["response_type"] == ["code"] and qs["client_id"] == ["123"]
    assert fetchone("SELECT 1 FROM meta_oauth_states WHERE state=%s AND site_id=%s", (qs["state"][0], SITE))


def test_callback_valid_state_stores_encrypted_long_token(client, fake):
    r = _connect(client, fake)
    assert r.headers["location"] == f"/settings?site={SITE}&tab=meta&meta=connected"
    row = store.get_connection(SITE)
    assert row["source"] == "oauth" and row["meta_user_id"] == "u1"
    assert LONG.encode() not in bytes(row["token_encrypted"]) and store.get_token(SITE) == LONG
    assert row["token_expires_at"] > datetime.now(UTC) + timedelta(days=50)
    assert {"permission": "ads_read", "status": "granted"} in row["permissions"]


def test_callback_returns_to_setup(client, fake):
    assert _connect(client, fake, ret="setup").headers["location"] == f"/setup?site={SITE}&step=meta&meta=connected"


def test_callback_invalid_reused_and_expired_state(client, fake):
    assert client.get("/api/meta/callback?code=good&state=forged", follow_redirects=False).headers["location"] \
        .endswith("meta_error=state")
    r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    assert "meta=connected" in client.get(f"/api/meta/callback?code=good&state={state}", follow_redirects=False).headers["location"]
    assert "meta_error=state" in client.get(f"/api/meta/callback?code=good&state={state}", follow_redirects=False).headers["location"]
    r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    with conn() as c:
        c.execute("UPDATE meta_oauth_states SET created_at=now()-interval '11 minutes' WHERE state=%s", (state,))
    assert "meta_error=state" in client.get(f"/api/meta/callback?code=good&state={state}", follow_redirects=False).headers["location"]


def test_callback_denied_bad_code_and_no_ads_read(client, fake):
    def go(qs):
        r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
        state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
        return client.get(f"/api/meta/callback?{qs}&state={state}", follow_redirects=False).headers["location"]
    assert go("error=access_denied").endswith("meta_error=denied")
    # Facebook's error_code=200: no app role / ads_read missing from the login configuration
    assert go("error=access_denied&error_code=200&error_reason=user_denied").endswith("meta_error=permissions")
    assert go("error_code=200&error_message=Permissions+error").endswith("meta_error=permissions")
    assert go("code=bad").endswith("meta_error=exchange")
    fake.perms = [{"permission": "ads_read", "status": "declined"}]
    assert go("code=good").endswith("meta_error=no_ads_read")
    assert store.get_connection(SITE) is None


def test_long_lived_exchange_failure_keeps_short_token_with_warning(client, fake):
    fake.exchange_fails = True
    assert "meta=connected" in _connect(client, fake).headers["location"]
    st = client.get(f"/api/meta/status?site={SITE}").json()
    assert st["token_warning"] and "çevrilemedi" in st["token_warning"] and st["token_expires_at"]
    assert store.get_token(SITE) == SHORT


def test_every_token_request_has_appsecret_proof_and_no_token_in_url(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    with_token = [r for r in fake.requests if r.headers.get("authorization")]
    assert len(with_token) >= 6
    for r in with_token:
        token = r.headers["authorization"].removeprefix("Bearer ")
        proof = hmac.new(SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
        qs = parse_qs(r.url.query.decode())
        assert qs["appsecret_proof"] == [proof]
        assert "access_token" not in qs
        # Meta requires the token as a parameter only for the exchange and debug_token calls
        if not ({"fb_exchange_token", "input_token"} & qs.keys()):
            assert token not in str(r.url)


def test_no_request_without_app_secret(client, fake, monkeypatch):
    _connected(client, fake)
    monkeypatch.setattr(config, "META_APP_SECRET", "")
    n = len(fake.requests)
    res = sync.sync_site(SITE)
    assert not res["ok"] and "META_APP_SECRET" in res["error"] and len(fake.requests) == n


# ---------------- env token ----------------
def test_env_token_system_user_kept_without_exchange(client, fake, monkeypatch):
    monkeypatch.setattr(config, "META_ACCESS_TOKEN", ENV)
    fake.debug_expires = 0
    r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    assert r.headers["location"] == f"/settings?site={SITE}&tab=meta&meta=connected"
    st = client.get(f"/api/meta/status?site={SITE}").json()
    assert st["using_dev_token"] and st["token_expires_at"] is None and st["token_warning"] is None
    assert store.get_token(SITE) == ENV
    assert not any(parse_qs(r.url.query.decode()).get("grant_type") for r in fake.requests)


def test_env_token_exchanged_or_warned(client, fake, monkeypatch):
    monkeypatch.setattr(config, "META_ACCESS_TOKEN", ENV)
    client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    assert store.get_token(SITE) == LONG and store.get_connection(SITE)["token_warning"] is None
    fake.exchange_fails = True
    client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    st = client.get(f"/api/meta/status?site={SITE}").json()
    assert store.get_token(SITE) == ENV
    assert st["token_expires_at"].startswith(datetime.fromtimestamp(fake.debug_expires, UTC).strftime("%Y-%m-%d"))
    assert "Geliştirici token'ı uzun ömürlü" in st["token_warning"]


# ---------------- sync ----------------
def test_ad_accounts_listed(client, fake):
    _connect(client, fake)
    rows = client.get(f"/api/meta/ad-accounts?site={SITE}").json()
    assert rows == [{"id": ACCT, "name": "Test hesap", "currency": "TRY", "timezone_name": "Europe/Istanbul",
                     "account_status": 1, "is_selected": False}]


def test_pagination_follows_every_page_and_drops_leaked_token(client, fake):
    _connected(client, fake)
    res = sync.sync_site(SITE)
    assert res["ok"] and res["ads"] == 6
    assert fetchone("SELECT count(*) n FROM meta_ads WHERE site_id=%s", (SITE,))["n"] == 6
    pages = [r for r in fake.requests if r.url.path.endswith("/ads")]
    assert len(pages) == 3 and all("LEAKED" not in str(r.url) for r in pages)
    ad = fetchone("SELECT * FROM meta_ads WHERE site_id=%s AND id='a1'", (SITE,))
    assert ad["creative_title"] == "Başlık 1" and ad["link_url"] == "https://shop.example/p"
    assert ad["thumbnail_url"] == "https://cdn/1.jpg" and "{{ad.id}}" in ad["url_tags"]


def test_rate_limit_retried_with_backoff(client, fake):
    _connected(client, fake)
    usage = json.dumps({ACCT: [{"type": "ads_insights", "estimated_time_to_regain_access": 0}]})
    fake.fail["/insights"] = [(400, {"error": {"code": 613, "message": "rate"}}, {"x-business-use-case-usage": usage}),
                              (400, {"error": {"code": 80004, "message": "rate"}}, {})]
    assert sync.sync_site(SITE)["ok"]
    assert fake.slept == [1.0, 2.0]


def test_rate_limit_exhausted_records_turkish_error_and_keeps_data(client, fake):
    _connected(client, fake)
    assert sync.sync_site(SITE)["ok"]
    before = fetchone("SELECT count(*) n FROM meta_insights_daily WHERE site_id=%s", (SITE,))["n"]
    fake.fail["/insights"] = [(400, {"error": {"code": 17, "message": "rate"}}, {})] * 3
    res = sync.sync_site(SITE)
    assert not res["ok"] and len(fake.slept) == 2
    st = client.get(f"/api/meta/status?site={SITE}").json()
    assert "istek sınırına" in st["last_error"]
    assert fetchone("SELECT count(*) n FROM meta_insights_daily WHERE site_id=%s", (SITE,))["n"] == before
    fake.fail.clear()
    assert sync.sync_site(SITE)["ok"] and client.get(f"/api/meta/status?site={SITE}").json()["last_error"] is None


def test_upsert_updates_without_duplicates_and_keeps_actions(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    fake.spend = "42.00"
    sync.sync_site(SITE)
    rows = fetchall("SELECT * FROM meta_insights_daily WHERE site_id=%s", (SITE,))
    assert len(rows) == 1 and float(rows[0]["spend"]) == 42.0
    assert rows[0]["actions"] == [{"action_type": "link_click", "value": "20"}]
    assert rows[0]["action_values"] == [{"action_type": "purchase", "value": "99.90"}]


def test_failed_fetch_writes_nothing(client, fake):
    _connected(client, fake)
    fake.fail["/insights"] = [(400, {"error": {"code": 100, "message": "bad"}}, {})]
    assert not sync.sync_site(SITE)["ok"]
    assert fetchone("SELECT count(*) n FROM meta_ads WHERE site_id=%s", (SITE,))["n"] == 0
    assert fetchone("SELECT count(*) n FROM meta_campaigns WHERE site_id=%s", (SITE,))["n"] == 0


def test_first_sync_30_days_then_3(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    sync.sync_site(SITE)
    ranges = [json.loads(parse_qs(r.url.query.decode())["time_range"][0]) for r in fake.requests
              if r.url.path.endswith("/insights")]
    spans = [(date.fromisoformat(t["until"]) - date.fromisoformat(t["since"])).days + 1 for t in ranges]
    assert spans == [30, 3]


def test_timezone_window_uses_account_day():
    now = datetime(2026, 12, 5, 22, 30, tzinfo=UTC)  # 01:30 on Dec 6 in Istanbul
    assert sync.insights_window("Europe/Istanbul", False, now) == (date(2026, 12, 4), date(2026, 12, 6))
    assert sync.insights_window("America/Los_Angeles", False, now) == (date(2026, 12, 3), date(2026, 12, 5))
    assert sync.insights_window("Europe/Istanbul", True, now)[0] == date(2026, 11, 7)


def test_sync_running_comes_from_advisory_lock(client, fake):
    _connected(client, fake)
    holding, release = threading.Event(), threading.Event()

    def hold():
        with store.site_lock(SITE) as got:
            assert got
            holding.set()
            release.wait(5)
    t = threading.Thread(target=hold)
    t.start()
    holding.wait(5)
    try:
        assert client.get(f"/api/meta/status?site={SITE}").json()["sync_running"] is True
        assert client.post("/api/meta/sync", json={"site": SITE}).status_code == 409
        with pytest.raises(sync.SyncSkipped):
            sync.sync_site(SITE)
    finally:
        release.set()
        t.join()
    assert client.get(f"/api/meta/status?site={SITE}").json()["sync_running"] is False


def test_manual_sync_endpoint_runs_in_background(client, fake):
    _connected(client, fake)
    r = client.post("/api/meta/sync", json={"site": SITE})
    assert r.status_code == 202
    for t in threading.enumerate():
        if t.name == f"meta-sync-{SITE}":
            t.join(10)
    assert fetchone("SELECT count(*) n FROM meta_ads WHERE site_id=%s", (SITE,))["n"] == 6


def test_disconnect_deletes_token_keeps_data(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    assert client.delete(f"/api/meta/connection?site={SITE}").status_code == 204
    row = store.get_connection(SITE)
    assert row["token_encrypted"] is None and not client.get(f"/api/meta/status?site={SITE}").json()["connected"]
    assert fetchone("SELECT count(*) n FROM meta_ads WHERE site_id=%s", (SITE,))["n"] == 6
    tree = client.get(f"/api/meta/campaigns?site={SITE}").json()
    assert tree["connected"] is False and tree["campaigns"]


def test_sample_site_never_calls_meta(client, fake):
    with conn() as c:
        c.execute("INSERT INTO meta_connections (site_id,source) VALUES (%s,'sample')", (SITE,))
    r = client.post("/api/meta/sync", json={"site": SITE})
    assert r.status_code == 409 and "örnek site" in r.json()["detail"]
    assert client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False).status_code == 409
    assert client.delete(f"/api/meta/connection?site={SITE}").status_code == 409
    assert fake.requests == []


@pytest.mark.parametrize("flag,site", [(True, SITE), (False, "demo")])
def test_sample_policy_survives_oauth_source_drift(client, fake, flag, site):
    with conn() as c:
        if site == "demo":
            original = c.execute("SELECT is_sample FROM sites WHERE id='demo'").fetchone()["is_sample"]
        else:
            original = False
        c.execute("UPDATE sites SET is_sample=%s WHERE id=%s", (flag, site))
    try:
        # Even before a sample connection exists, connect cannot access Graph or create OAuth state.
        assert client.get(f"/api/meta/connect?site={site}", follow_redirects=False).status_code == 409
        assert client.post("/api/meta/ad-accounts/select", json={"site": site, "account_id": "123"}).status_code == 409
        assert client.post("/api/meta/sync", json={"site": site}).status_code == 409
        assert client.delete(f"/api/meta/connection?site={site}").status_code == 409
        from app.meta import oauth
        state = oauth.new_state(site, "settings")
        loc = client.get(f"/api/meta/callback?site={site}&code=good&state={state}", follow_redirects=False).headers["location"]
        assert "meta_error=sample" in loc
        assert fake.requests == []
    finally:
        with conn() as c:
            c.execute("UPDATE sites SET is_sample=%s WHERE id=%s", (original, site))


# ---------------- link check ----------------
@pytest.mark.parametrize("tags,link,expected", [
    ("utm_source=facebook&ad_id={{ad.id}}", None, "ok"),
    ("ad_id=%7B%7Bad.id%7D%7D", None, "ok"),
    (None, "https://s.example/p?utm_campaign=x&ad_id=987", "ok"),
    ("utm_source=facebook&utm_campaign={{campaign.name}}", None, "partial"),
    ("utm_source=facebook&ad_id=reklam_kimligi", None, "partial"),
    (None, "https://s.example/p", "missing"),
    ("", None, "missing"),
])
def test_link_status(tags, link, expected):
    assert link_status(tags, link, "987") == expected


def test_link_check_endpoint_orders_active_first(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    body = client.get(f"/api/meta/link-check?site={SITE}").json()
    assert body["counts"] == {"ok": 5, "partial": 1, "missing": 0}
    statuses = [r["effective_status"] for r in body["rows"]]
    assert statuses == sorted(statuses, key=lambda s: s != "ACTIVE")
    partial = next(r for r in body["rows"] if r["status"] == "partial")
    assert partial["ad_id"] == "a2" and partial["fix"] == "&ad_id={{ad.id}}"
    assert fix_text("missing", None).endswith("ad_id={{ad.id}}")


# ---------------- matching ----------------
def _session(i, ad_id=None, utm=None, fbclid=None, buy=False, device="mobile"):
    sid = f"ms{i}"
    t = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    with conn() as c:
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,utm_campaign,fbclid,source,device,page_count) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'meta',%s,1)", (sid, SITE, f"mv{i}", t, t, ad_id, utm, fbclid, device))
        if buy:
            c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type) VALUES (%s,%s,%s,%s,'purchase')",
                      (SITE, sid, f"mv{i}", t))


def test_matching_ad_id_weak_unmatched_and_fbclid(client, fake):
    _connected(client, fake)
    sync.sync_site(SITE)
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date()
    with conn() as c:  # spend for a1 on the sessions' day: 40 TRY, 20 link clicks
        c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,clicks,inline_link_clicks) "
                  "VALUES (%s,'a1',%s,40,1000,30,20) ON CONFLICT (site_id,ad_id,date) DO UPDATE SET spend=40, "
                  "inline_link_clicks=20, impressions=1000", (SITE, yesterday))
    for i in range(16):
        _session(i, ad_id="a1", buy=i < 2)
    for i in range(16, 19):
        _session(i, utm="KIŞ 2026")  # weak: Turkish-aware match to "Kış 2026"
    _session(19, ad_id="zz-unknown")
    _session(20, fbclid="fb.1.abc")  # fbclid alone: never matched
    f = q.Filters(site=SITE, date_from=yesterday, date_to=yesterday)
    tree = q.meta_campaigns(f)
    ad = next(a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"] if a["id"] == "a1")
    assert ad["sessions"] == 16 and ad["goal_sessions"] == 2 and ad["spend"] == 40.0
    assert ad["click_to_site"] == 0.8 and ad["cost_per_session"] == 2.5 and ad["cost_per_goal"] == 20.0
    assert tree["weak"] == [{"campaign_name": "Kış 2026", "campaign_id": "c1", "sessions": 3, "goal_sessions": 0, "cvr": 0.0, "low_data": True}]
    assert tree["unmatched"] == [{"ad_id": "zz-unknown", "sessions": 1, "goal_sessions": 0, "cvr": 0.0, "low_data": True}]
    assert tree["totals"]["sessions"] == 16  # weak, unmatched and fbclid-only sessions are not costed
    camp = tree["campaigns"][0]
    assert camp["id"] == "c1" and camp["adsets"][0]["id"] == "s1"  # ad set / campaign filled from the ad
    zero = next(a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"] if a["id"] == "a3")
    assert zero["sessions"] == 0 and zero["cost_per_session"] is None and zero["cost_per_goal"] is None
    assert zero["click_to_site"] is None
    # a session-only filter leaves spend unsplittable: cost is null
    dev = q.meta_campaigns(f.with_(device="mobile"))
    assert dev["cost_available"] is False and dev["totals"]["cost_per_session"] is None


def test_tr_lower_python_and_sql_agree():
    samples = ["KIŞ 2026", "Kış 2026", "  İSTANBUL ", "ığüşöç IĞÜŞÖÇ", "Iİ", "plain ASCII"]
    assert tr_lower("KIŞ 2026") == tr_lower("Kış 2026") == "kış 2026"
    for s in samples:
        assert fetchone("SELECT tr_lower(%s) v", (s,))["v"] == tr_lower(s)


# ---------------- token never leaks ----------------
def test_token_never_in_responses_or_logs(client, fake, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    bodies = []
    r = client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False)
    bodies.append(r.headers["location"])
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    r = client.get(f"/api/meta/callback?code=good&state={state}", follow_redirects=False)
    bodies.append(r.headers["location"] + r.text)
    for path in ("status", "ad-accounts", "link-check", "campaigns"):
        bodies.append(client.get(f"/api/meta/{path}?site={SITE}").text)
    store.select_account(SITE, ACCT)
    sync.sync_site(SITE)
    fake.fail["/insights"] = [(400, {"error": {"code": 190, "message": f"bad token {LONG}"}}, {})]
    sync.sync_site(SITE)
    bodies.append(client.get(f"/api/meta/status?site={SITE}").text)
    monkeypatch.setattr(config, "META_ACCESS_TOKEN", ENV)
    bodies.append(client.get(f"/api/meta/connect?site={SITE}", follow_redirects=False).text)
    bodies.append(client.get(f"/api/meta/status?site={SITE}").text)
    text = "\n".join(bodies) + "\n" + caplog.text + "\n".join(str(r.args) for r in caplog.records)
    for secret in (SHORT, LONG, ENV, SECRET):
        assert secret not in text


# ---------------- panel access ----------------
def test_panel_password_guards_api(client, monkeypatch):
    from app import auth
    monkeypatch.setattr(config, "PANEL_PASSWORD", "gizli-şifre")
    monkeypatch.setattr(config, "AUTH_SECRET", "")
    client.cookies.clear()
    assert client.get("/api/sites").status_code == 401
    assert client.get("/api/auth/status").json() == {"required": True, "authenticated": False, "user": None,
                                                     "admin": False}
    assert client.get("/api/meta/callback?state=x", follow_redirects=False).status_code == 302
    assert client.get("/health").status_code == 200
    assert client.post("/api/auth/login", json={"password": "yanlış"}).status_code == 401
    r = client.post("/api/auth/login", json={"password": "gizli-şifre"})
    assert r.status_code == 204 and auth.COOKIE in r.cookies
    assert client.get("/api/sites").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.get("/api/sites").status_code == 401
    old = auth.make_cookie("gizli-şifre", now=0)  # expired long ago
    assert not auth.valid_cookie(old, "gizli-şifre")
    assert not auth.valid_cookie(auth.make_cookie("başka"), "gizli-şifre")
    monkeypatch.setattr(config, "PANEL_PASSWORD", "")
    assert client.get("/api/sites").status_code == 200
