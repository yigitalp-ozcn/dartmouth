"""Ingestion: /t.js, /collect, /record and the static demo store (/store/*)."""
import gzip
import json
import logging
import math
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse, urljoin, parse_qsl, urlencode, urlunparse

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, ValidationError
from user_agents import parse as parse_ua

from ..config import COLLECT_ALLOW_LOCALHOST, DATA_DIR, DEMO_STORE_DIR, PUBLIC_API_URL, TRACKER_JS
from ..db import conn
from ..pageviews import instance_keys

router = APIRouter()
log = logging.getLogger("postclick.collect")

# ids may contain dots, but never consist only of dots ('.', '..') - they become directory names
SAFE_ID = re.compile(r"^(?!\.+$)[A-Za-z0-9_.:-]{1,80}$")
MAX_COLLECT_BYTES = 1_000_000
MAX_RECORD_BYTES = 2_000_000
META_SOURCES = {"facebook", "instagram", "fb", "ig", "meta"}
# label stays "google" for the whole search bucket (panel and seed expect it)
SEARCH_HOST_RE = re.compile(r"^(www\.|search\.|m\.)?(google|bing|duckduckgo|yahoo|yandex|ecosia)\.[a-z]{2,}(\.[a-z]{2,})?$")
SOCIAL_EXACT = {"t.co", "x.com", "fb.com", "lnkd.in"}
SOCIAL_HOSTS = ("facebook.", "instagram.", "l.instagram.", "twitter.", "tiktok.", "pinterest.", "youtube.", "linkedin.")
# metrics.md, "Countable sessions": tools and headless browsers; generic crawlers via ua-parser's is_bot
BOT_UA_RE = re.compile(
    r"curl|wget|python-requests|python-urllib|httpx|aiohttp|go-http-client|okhttp|axios|node-fetch|undici|"
    r"headlesschrome|playwright|puppeteer|phantomjs|selenium|webdriver|"
    r"(?:^|[^a-z])(?:bot|spider|crawler|crawl)(?:[^a-z]|$)", re.I)
DEMO_SITE = "demo"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_EVENT_AGE = timedelta(hours=24)  # older event times are pulled to the server time (props.ts_clamped)
RATE_LIMIT = 600  # requests per RATE_WINDOW seconds per (site, client IP); api.md "Ingestion"
RATE_WINDOW = 60.0


class RateLimiter:
    """In-process sliding window (the API runs one worker). Keys idle for a full window are dropped."""

    def __init__(self, limit: int = RATE_LIMIT, window: float = RATE_WINDOW):
        self.limit, self.window = limit, window
        self._hits: dict[tuple[str, str], deque] = {}
        self._lock = threading.Lock()
        self._last_sweep = 0.0

    def allow(self, site: str, ip: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        cut = now - self.window
        with self._lock:
            if now - self._last_sweep > self.window:
                for k in [k for k, q in self._hits.items() if not q or q[-1] <= cut]:
                    del self._hits[k]
                self._last_sweep = now
            q = self._hits.setdefault((site, ip), deque())
            while q and q[0] <= cut:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return (request.client.host if request.client else "") or "unknown"


# ---------- models ----------
class Ev(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str
    ts: str | None = None
    path: str | None = None
    title: str | None = None
    selector: str | None = None
    text: str | None = None
    x: float | None = None
    y: float | None = None
    page_w: float | None = None
    page_h: float | None = None
    scroll_pct: float | None = None
    props: dict | None = None


class Ctx(BaseModel):
    model_config = ConfigDict(extra="ignore")
    url: str | None = None
    referrer: str | None = None
    screen_w: float | None = None
    ua: str | None = None
    test: bool | None = None
    fbp: str | None = None       # _fbp cookie (metrics.md, "Meta Pixel and Conversions API")
    fbc: str | None = None
    consent: bool | None = None  # the tracker uses a persistent id


class Attr(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ad_id: str | None = None
    adset_id: str | None = None
    campaign_id: str | None = None
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    fbclid: str | None = None
    first_ad_id: str | None = None


class CollectBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: str
    visitor_id: str
    session_id: str
    context: Ctx = Ctx()
    attribution: Attr = Attr()
    events: list = []


class RecordBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: str
    session_id: str
    seq: int
    visitor_id: str | None = None
    test: bool | None = None
    events: list[dict] = []


# ---------- helpers ----------
def _clean(o):
    """Strip NUL from every string (keys and values) of a parsed JSON structure."""
    if isinstance(o, str):
        return o.replace("\x00", "")
    if isinstance(o, list):
        return [_clean(v) for v in o]
    if isinstance(o, dict):
        return {_clean(k): _clean(v) for k, v in o.items()}
    return o


def _clamp(v, lo, hi):
    """Round to int within [lo, hi]; None for missing / non-finite."""
    if v is None or not math.isfinite(v):
        return None
    return int(min(max(round(v), lo), hi))


async def _parse(request: Request, model, limit: int):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > limit:
        raise HTTPException(413, "body too large")
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > limit:
            raise HTTPException(413, "body too large")
    try:
        return model.model_validate(_clean(json.loads(raw or b"{}")))
    except (ValueError, ValidationError, RecursionError) as e:
        raise HTTPException(422, f"invalid body: {str(e)[:200]}")


def _valid_events(raw_events: list, now: datetime) -> list[tuple[Ev, datetime]]:
    """Validate events one by one; a malformed event is skipped, not fatal for the batch."""
    out = []
    for raw in raw_events[:500]:
        try:
            e = Ev.model_validate(raw)
        except (ValidationError, ValueError):
            continue
        if not e.type.strip():
            continue
        t = _parse_ts(e.ts, now)
        if t < now - MAX_EVENT_AGE:
            t = now
            e.props = {**(e.props or {}), "ts_clamped": True}
        out.append((e, t))
    return out


def _event_props(props: dict | None, base_url: str | None) -> dict:
    out = dict(props or {})
    page_id = out.get("page_view_id")
    if page_id is not None:
        if isinstance(page_id, str) and SAFE_ID.fullmatch(page_id):
            out["page_view_id"] = page_id
        else:
            out.pop("page_view_id", None)
    if "href" in out:
        out["href"] = ""
        href = (props or {}).get("href")
        if isinstance(href, str):
            try:
                target = urlparse(urljoin(base_url or "", href))
                base = urlparse(base_url or "")
                if target.scheme in ("http", "https") and target.hostname and not target.username and not target.password:
                    query = urlencode([(key, value) for key, value in parse_qsl(target.query)
                                       if (key.startswith("utm_") or key in ("ad_id", "adset_id", "campaign_id", "fbclid"))])
                    if (target.scheme, target.netloc) != (base.scheme, base.netloc):
                        query = ""
                    out["href"] = urlunparse(target._replace(query=query, fragment=""))[:2048]
            except ValueError:
                pass
    return out


def _accepted_events(c, body: CollectBody, events: list[tuple[Ev, datetime]]) -> list[tuple[Ev, datetime]]:
    """Session is locked by the caller, so concurrent batches share one high-water mark."""
    prior = c.execute("SELECT id,ts,type,path,scroll_pct,props FROM events WHERE session_id=%s "
                      "AND type IN ('page_view','scroll') ORDER BY ts,id", (body.session_id,)).fetchall()
    pending = []
    for index, (event, ts) in enumerate(events):
        event.props = _event_props(event.props, body.context.url)
        pending.append({"id": "incoming:" + str(index), "ts": ts, "type": event.type,
                        "path": (event.path or "").split("?")[0][:300] or None,
                        "scroll_pct": _clamp(event.scroll_pct, 0, 100), "props": event.props,
                        "incoming": index})
    combined = sorted([*prior, *pending], key=lambda row: (row["ts"],
                      (1, row["incoming"]) if "incoming" in row else (0, row["id"])))
    keys = instance_keys(combined)
    maxima = {}
    for row, key in zip(combined, keys):
        if "incoming" not in row and row["type"] == "scroll" and key is not None and row["scroll_pct"] is not None:
            maxima[key] = max(maxima.get(key, -1), row["scroll_pct"])
    accepted = set()
    for row, key in zip(combined, keys):
        if "incoming" not in row:
            continue
        if row["type"] == "scroll" and key is not None and row["scroll_pct"] is not None:
            if row["scroll_pct"] <= maxima.get(key, -1):
                continue
            maxima[key] = row["scroll_pct"]
        accepted.add(row["incoming"])
    return [event for index, event in enumerate(events) if index in accepted]


def _parse_ts(s: str | None, now: datetime) -> datetime:
    if s:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return min(d, now)
        except ValueError:
            pass
    return now


def is_bot_ua(ua_str: str | None) -> bool:
    if not (ua_str or "").strip():
        return True
    return bool(BOT_UA_RE.search(ua_str)) or parse_ua(ua_str).is_bot


def _device(ua_str: str) -> dict:
    ua = parse_ua(ua_str or "")
    in_app = bool(re.search(r"FBAN|FBAV|FB_IAB|Instagram", ua_str or ""))
    device = "tablet" if ua.is_tablet else "mobile" if ua.is_mobile else "desktop"
    browser = ua.browser.family or "Other"
    if "Instagram" in (ua_str or ""):
        browser = "Instagram"
    elif re.search(r"FBAN|FBAV", ua_str or ""):
        browser = "Facebook"
    return {"device": device, "browser": browser, "os": ua.os.family or "Other", "in_app": in_app,
            "is_bot": is_bot_ua(ua_str)}


def classify_source(attr: Attr, referrer: str | None, site_host: str | None) -> str:
    us = (attr.utm_source or "").lower()
    if attr.ad_id or attr.fbclid or us in META_SOURCES:
        return "meta"
    if (attr.utm_medium or "").lower() == "email" or us in {"email", "newsletter", "mailchimp"}:
        return "email"
    if us == "google":
        return "google"
    try:
        host = (urlparse(referrer or "").hostname or "").lower()
    except ValueError:
        host = ""
    if host and host != site_host:
        if SEARCH_HOST_RE.match(host):
            return "google"
        if host in SOCIAL_EXACT or any(host.startswith(h) or ("." + h) in host for h in SOCIAL_HOSTS):
            return "organic_social"
        return "referral"
    return "direct"


def _get_site(c, site_id: str):
    row = c.execute("SELECT id, domain, extra_domains FROM sites WHERE id=%(i)s", {"i": site_id}).fetchone()
    if not row:
        raise HTTPException(404, "unknown site")
    return row


# ---------- site boundary (api.md, "Site boundary") ----------
def norm_host(value: str | None) -> str | None:
    """'https://WWW.Shop.com:443/x' or 'shop.com' -> 'shop.com'. None when nothing usable."""
    v = (value or "").strip().lower()
    if not v:
        return None
    try:
        host = urlparse(v if "//" in v else "//" + v).hostname
    except ValueError:
        return None
    if not host:
        return None
    host = host.rstrip(".")
    return host[4:] if host.startswith("www.") else host


def allowed_hosts(site) -> set[str]:
    hosts = {h for h in (norm_host(d) for d in [site["domain"], *(site.get("extra_domains") or [])]) if h}
    if site["id"] == DEMO_SITE:  # the demo store: public origin, and the internal origin snapshots open
        for u in (PUBLIC_API_URL, os.getenv("STORE_URL", "")):
            h = norm_host(u)
            if h:
                hosts.add(h)
    return hosts


def host_allowed(site, host: str | None) -> bool:
    if not host:
        return False
    if COLLECT_ALLOW_LOCALHOST and host in LOCAL_HOSTS:
        return True
    return any(host == d or host.endswith("." + d) for d in allowed_hosts(site))


def _host_of(v: str | None) -> str | None:
    return norm_host(v) if v and v != "null" else None


def request_host(request: Request, url: str | None = None) -> tuple[str | None, bool]:
    """(host, conflict). Order: Origin, Referer, then the body URL (api.md "Site boundary"). conflict is True when a
    header host exists and the body URL names a different host."""
    header = _host_of(request.headers.get("origin")) or _host_of(request.headers.get("referer"))
    body = _host_of(url)
    if header:
        return header, bool(body and body != header)
    return body, False


REJECT_COLUMNS = {"host": None, "host_mismatch": "rejected_host_mismatch", "foreign_id": "rejected_foreign_id"}


def _reject(c, site_id: str, host: str | None, where: str, reason: str = "host") -> None:
    extra = REJECT_COLUMNS[reason]
    c.execute("UPDATE sites SET rejected_count = rejected_count + 1, rejected_last_at = now()"
              + (f", {extra} = {extra} + 1" if extra else "") + " WHERE id=%(i)s", {"i": site_id})
    log.info("%s rejected for site %s: %s (host %r)", where, site_id, reason, host)


def _rate_limited(site_id: str, request: Request) -> bool:
    """Count and drop a request over the per-site, per-IP limit (no row is written except the counter)."""
    if rate_limiter.allow(site_id, client_ip(request)):
        return False
    with conn() as c:
        c.execute("UPDATE sites SET rate_limited_count = rate_limited_count + 1 WHERE id=%(i)s", {"i": site_id})
    return True


def _foreign(c, table: str, row_id: str, site_id: str) -> bool:
    """True when the id already belongs to another site (locks the row for the rest of the transaction)."""
    row = c.execute(f"SELECT site_id FROM {table} WHERE id=%(i)s FOR UPDATE", {"i": row_id}).fetchone()
    return bool(row and row["site_id"] != site_id)


def _is_test(request: Request, flag: bool | None) -> bool:
    return bool(flag) or request.headers.get("x-postclick-test") == "1"


def _ensure_session(c, site, sid, vid, started, ua_str, referrer=None, attr: Attr | None = None,
                    url=None, landing_path=None, screen_w=None, is_test=False, context_ua=None):
    attr = attr or Attr()
    d = _device(ua_str)
    try:
        host = urlparse(url or "").hostname
    except ValueError:
        host = None
    src = classify_source(attr, referrer, host)
    c.execute(
        """INSERT INTO sessions (id, site_id, visitor_id, started_at, ended_at, landing_url, landing_path, referrer,
             ad_id, adset_id, campaign_id, utm_source, utm_medium, utm_campaign, fbclid, source,
             device, browser, os, screen_w, in_app_browser, is_bot, is_test, context_ua)
           VALUES (%(id)s,%(site)s,%(vid)s,%(t)s,%(t)s,%(url)s,%(lp)s,%(ref)s,
             %(ad)s,%(adset)s,%(camp)s,%(us)s,%(um)s,%(uc)s,%(fb)s,%(src)s,
             %(dev)s,%(br)s,%(os)s,%(sw)s,%(iab)s,%(bot)s,%(test)s,%(cua)s)
           ON CONFLICT (id) DO UPDATE SET
             started_at = LEAST(sessions.started_at, EXCLUDED.started_at),
             -- a placeholder takes the tracker's UA verdict; otherwise once a bot or a test, always one
             is_bot = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.is_bot
                           ELSE sessions.is_bot OR EXCLUDED.is_bot END,
             is_test = sessions.is_test OR EXCLUDED.is_test,
             -- fill in details if the row was created as a placeholder by /record
             device = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.device ELSE sessions.device END,
             browser = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.browser ELSE sessions.browser END,
             os = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.os ELSE sessions.os END,
             in_app_browser = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.in_app_browser ELSE sessions.in_app_browser END,
             -- source is fixed at creation; only a placeholder or a late meta attribution may change it
             source = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.source
                           WHEN sessions.source='direct' AND EXCLUDED.source='meta' THEN 'meta'
                           ELSE sessions.source END,
             visitor_id = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.visitor_id ELSE sessions.visitor_id END,
             landing_url = COALESCE(sessions.landing_url, EXCLUDED.landing_url),
             landing_path = COALESCE(sessions.landing_path, EXCLUDED.landing_path),
             referrer = COALESCE(sessions.referrer, EXCLUDED.referrer),
             ad_id = COALESCE(sessions.ad_id, EXCLUDED.ad_id),
             adset_id = COALESCE(sessions.adset_id, EXCLUDED.adset_id),
             campaign_id = COALESCE(sessions.campaign_id, EXCLUDED.campaign_id),
             utm_source = COALESCE(sessions.utm_source, EXCLUDED.utm_source),
             utm_medium = COALESCE(sessions.utm_medium, EXCLUDED.utm_medium),
             utm_campaign = COALESCE(sessions.utm_campaign, EXCLUDED.utm_campaign),
             fbclid = COALESCE(sessions.fbclid, EXCLUDED.fbclid),
             screen_w = COALESCE(sessions.screen_w, EXCLUDED.screen_w),
             context_ua = COALESCE(sessions.context_ua, EXCLUDED.context_ua)""",
        {"id": sid, "site": site["id"], "vid": vid, "t": started, "url": url, "lp": landing_path,
         "ref": referrer or None, "ad": attr.ad_id, "adset": attr.adset_id, "camp": attr.campaign_id,
         "us": attr.utm_source, "um": attr.utm_medium, "uc": attr.utm_campaign, "fb": attr.fbclid,
         "src": src, "dev": d["device"], "br": d["browser"], "os": d["os"], "sw": screen_w,
         "iab": d["in_app"], "bot": d["is_bot"], "test": bool(is_test), "cua": (context_ua or "")[:400] or None})


# ---------- endpoints ----------
@router.get("/t-config")
def tracker_config(site: str):
    """The site's consent mode for the tracker (metrics.md, "Consent mode"); browsers cache it for at most an hour."""
    from ..query.privacy import consent_mode
    mode = consent_mode(site) if SAFE_ID.match(site or "") else None
    if mode is None:
        raise HTTPException(404, "unknown site")
    return JSONResponse({"consent_mode": mode}, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/t.js")
def tracker_js():
    if not TRACKER_JS.exists():
        raise HTTPException(404, "tracker not built (cd tracker && npm run build)")
    return FileResponse(TRACKER_JS, media_type="application/javascript",
                        headers={"Cache-Control": "no-cache, must-revalidate"})


def _bad_request(where: str):
    """Unexpected failure: log the traceback, answer 400 (client batches are not retried forever)."""
    log.exception("%s failed", where)
    return HTTPException(400, "request could not be processed")


@router.post("/collect", status_code=204)
async def collect(request: Request):
    b = await _parse(request, CollectBody, MAX_COLLECT_BYTES)
    if not SAFE_ID.match(b.session_id) or not SAFE_ID.match(b.visitor_id):
        raise HTTPException(422, "bad ids")
    try:
        _collect(b, request)
    except HTTPException:
        raise
    except Exception:
        raise _bad_request("collect")
    return Response(status_code=204)


def _enqueue_capi(c, b: CollectBody, request: Request, ua_str: str, evs):
    """Outbox rows for mapped events (metrics.md, "Meta Pixel and Conversions API"); never calls Meta here."""
    from ..meta import capi
    from ..query.privacy import consent_mode
    mode = consent_mode(b.site) or "persistent"
    persistent = bool(b.context.consent) if b.context.consent is not None else mode == "persistent"
    origin = None
    try:
        u = urlparse(b.context.url or "")
        if u.scheme in ("http", "https") and u.hostname:
            origin = f"{u.scheme}://{u.netloc}"
    except ValueError:
        pass
    consent_ok = mode != "ask_first" or persistent
    ctx = {"ip": client_ip(request) if consent_ok else None, "ua": ua_str if consent_ok else None,
           "fbp": ((b.context.fbp or "")[:200] or None) if consent_ok else None,
           "fbc": ((b.context.fbc or "")[:300] or None) if consent_ok else None,
           "consent_ok": consent_ok, "persistent": persistent and consent_ok, "origin": origin}
    capi.enqueue(c, b.site, b.session_id,
                 [{"type": e.type, "ts": t, "path": (e.path or "").split("?")[0][:300] or None, "props": e.props or {}}
                  for e, t in evs], ctx)


def _collect(b: CollectBody, request: Request):
    now = datetime.now(timezone.utc)
    if not SAFE_ID.match(b.site) or _rate_limited(b.site, request):
        return
    ua_str = request.headers.get("user-agent", "")  # bots are judged by the header only; context.ua is informational
    evs = _valid_events(b.events, now)
    attr = b.attribution
    ad = attr.ad_id
    first_ad = (attr.first_ad_id or attr.ad_id or "")[:200] or None
    sw = _clamp(b.context.screen_w, 0, 100000)
    host, conflict = request_host(request, b.context.url)
    with conn() as c, c.transaction():
        site = _get_site(c, b.site)
        if not host_allowed(site, host):
            _reject(c, b.site, host, "collect")
            return
        if conflict:
            _reject(c, b.site, host, "collect", "host_mismatch")
            return
        if _foreign(c, "sessions", b.session_id, b.site) or _foreign(c, "visitors", b.visitor_id, b.site):
            _reject(c, b.site, host, "collect", "foreign_id")
            return
        c.execute("UPDATE sites SET first_event_at=%(n)s WHERE id=%(i)s AND first_event_at IS NULL",
                  {"n": now, "i": b.site})
        first_ts = min((t for _, t in evs), default=now)
        last_ts = max((t for _, t in evs), default=now)
        pv = next((e.path for e, _ in evs if e.type == "page_view" and e.path), None)
        url = b.context.url
        landing_path = pv or (urlparse(url).path if url else None)
        _ensure_session(c, site, b.session_id, b.visitor_id, first_ts, ua_str, b.context.referrer,
                        attr, url, landing_path, sw, _is_test(request, b.context.test), b.context.ua)
        srow = c.execute("SELECT source, device, is_bot, is_test FROM sessions WHERE id=%(i)s FOR UPDATE",
                         {"i": b.session_id}).fetchone()
        evs = _accepted_events(c, b, evs)
        c.execute(
            """INSERT INTO visitors (id, site_id, first_seen, first_ad_id, first_source)
               VALUES (%(v)s,%(s)s,%(t)s,%(ad)s,%(src)s)
               ON CONFLICT (id) DO UPDATE SET first_ad_id = COALESCE(visitors.first_ad_id, EXCLUDED.first_ad_id)""",
            {"v": b.visitor_id, "s": b.site, "t": first_ts, "ad": first_ad, "src": srow["source"]})
        if evs:
            sess_device = srow["device"]
            with c.cursor() as cur:
                cur.executemany(
                    """INSERT INTO events (site_id, session_id, visitor_id, ts, type, path, title, ad_id, device,
                         selector, text, x, y, page_w, page_h, scroll_pct, props)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [(b.site, b.session_id, b.visitor_id, t, e.type[:60],
                      (e.path or "").split("?")[0][:300] or None, (e.title or "")[:200] or None, ad, sess_device,
                      (e.selector or "")[:200] or None, (e.text or "")[:80] or None,
                      _clamp(e.x, 0, 100000), _clamp(e.y, 0, 100000),
                      _clamp(e.page_w, 0, 100000), _clamp(e.page_h, 0, 100000),
                      _clamp(e.scroll_pct, 0, 100), Jsonb(e.props or {}))
                     for e, t in evs])
            pages = sum(1 for e, _ in evs if e.type == "page_view")
            rage = any(e.type == "rage_click" for e, _ in evs)
            err = any(e.type == "js_error" for e, _ in evs)
            c.execute(
                """UPDATE sessions SET ended_at = GREATEST(ended_at, %(t)s),
                     page_count = page_count + %(p)s, event_count = event_count + %(n)s,
                     has_rage_click = has_rage_click OR %(r)s, has_error = has_error OR %(e)s
                   WHERE id=%(i)s""",
                {"t": last_ts, "p": pages, "n": sum(1 for e, _ in evs if e.type != "pixel_event"), "r": rage, "e": err, "i": b.session_id})
            if not srow["is_bot"] and not srow["is_test"]:
                _enqueue_capi(c, b, request, ua_str, evs)


@router.post("/record", status_code=204)
async def record(request: Request):
    b = await _parse(request, RecordBody, MAX_RECORD_BYTES)
    if not SAFE_ID.match(b.session_id) or not (0 <= b.seq < 100000):
        raise HTTPException(422, "bad ids")
    try:
        _record(b, request)
    except HTTPException:
        raise
    except Exception:
        raise _bad_request("record")
    return Response(status_code=204)


def _record(b: RecordBody, request: Request):
    now = datetime.now(timezone.utc)
    ts0 = now
    if b.events and isinstance(b.events[0], dict):
        try:
            ts0 = datetime.fromtimestamp(float(b.events[0].get("timestamp")) / 1000, tz=timezone.utc)
        except (TypeError, ValueError, OSError, OverflowError):
            pass
    if not SAFE_ID.match(b.site) or _rate_limited(b.site, request):
        return
    host, _ = request_host(request)
    full = any(isinstance(e, dict) and e.get("type") == 2 for e in b.events)
    with conn() as c:
        site = _get_site(c, b.site)  # validate the site and its host before touching the filesystem
        if not host_allowed(site, host):
            with c.transaction():
                _reject(c, b.site, host, "record")
            return
        owner = c.execute("SELECT site_id FROM sessions WHERE id=%(i)s", {"i": b.session_id}).fetchone()
        if owner and owner["site_id"] != b.site:
            with c.transaction():
                _reject(c, b.site, host, "record", "foreign_id")
            raise HTTPException(409, "session belongs to another site")
        d = DATA_DIR / "recordings" / b.session_id
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{b.seq:05d}.json.gz"
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            json.dump(b.events, fh, separators=(",", ":"))
        with c.transaction():
            # placeholder session if /collect has not arrived yet; /collect fills the details later
            _ensure_session(c, site, b.session_id, "unknown", ts0, request.headers.get("user-agent", ""),
                            is_test=_is_test(request, b.test))
            c.execute(
                """INSERT INTO recording_chunks (session_id, seq, first_ts, path)
                   VALUES (%(s)s,%(q)s,%(t)s,%(p)s)
                   ON CONFLICT (session_id, seq) DO UPDATE SET first_ts=EXCLUDED.first_ts, path=EXCLUDED.path""",
                {"s": b.session_id, "q": b.seq, "t": ts0, "p": str(f.resolve())})
            c.execute("UPDATE sessions SET has_recording=true, has_full_snapshot = has_full_snapshot OR %(f)s, "
                      "ended_at=GREATEST(ended_at,%(t)s) WHERE id=%(i)s",
                      {"t": now, "f": full, "i": b.session_id})


# ---------- static demo store (APIRouter mounts are dropped by include_router, so a catch-all route) ----------
@router.get("/store")
def store_root_redirect():
    return RedirectResponse("/store/")


@router.get("/store/{path:path}")
def store(path: str, request: Request):
    root = DEMO_STORE_DIR.resolve()
    target = (root / path).resolve()
    if root != target and root not in target.parents:
        raise HTTPException(404)
    if target.is_dir():
        if path and not path.endswith("/"):
            q = request.url.query
            return RedirectResponse(f"/store/{path}/" + (f"?{q}" if q else ""))
        target = target / "index.html"
    if not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, headers={"Cache-Control": "no-cache"})
