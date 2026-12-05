"""Ingestion: /t.js, /collect, /record and the static demo store (/store/*)."""
import gzip
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, ValidationError
from user_agents import parse as parse_ua

from ..config import DATA_DIR, DEMO_STORE_DIR, TRACKER_JS
from ..db import conn

router = APIRouter()

SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
META_SOURCES = {"facebook", "instagram", "fb", "ig", "meta"}
SEARCH_HOSTS = ("google.", "bing.", "duckduckgo.", "yandex.", "ecosia.", "yahoo.")
SOCIAL_HOSTS = ("facebook.", "instagram.", "l.instagram.", "t.co", "twitter.", "x.com", "tiktok.",
                "pinterest.", "youtube.", "fb.com", "lnkd.in", "linkedin.")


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
    screen_w: int | None = None
    ua: str | None = None


class Attr(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ad_id: str | None = None
    adset_id: str | None = None
    campaign_id: str | None = None
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    fbclid: str | None = None


class CollectBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: str
    visitor_id: str
    session_id: str
    context: Ctx = Ctx()
    attribution: Attr = Attr()
    events: list[Ev] = []


class RecordBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: str
    session_id: str
    seq: int
    visitor_id: str | None = None
    events: list[dict] = []


# ---------- helpers ----------
async def _parse(request: Request, model):
    raw = await request.body()
    try:
        return model.model_validate(json.loads(raw or b"{}"))
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, f"invalid body: {str(e)[:200]}")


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


def _device(ua_str: str) -> dict:
    ua = parse_ua(ua_str or "")
    in_app = bool(re.search(r"FBAN|FBAV|FB_IAB|Instagram", ua_str or ""))
    device = "tablet" if ua.is_tablet else "mobile" if ua.is_mobile else "desktop"
    browser = ua.browser.family or "Other"
    if "Instagram" in (ua_str or ""):
        browser = "Instagram"
    elif re.search(r"FBAN|FBAV", ua_str or ""):
        browser = "Facebook"
    return {"device": device, "browser": browser, "os": ua.os.family or "Other", "in_app": in_app}


def classify_source(attr: Attr, referrer: str | None, site_host: str | None) -> str:
    us = (attr.utm_source or "").lower()
    if attr.ad_id or attr.fbclid or us in META_SOURCES:
        return "meta"
    if (attr.utm_medium or "").lower() == "email" or us in {"email", "newsletter", "mailchimp"}:
        return "email"
    if us == "google":
        return "google"
    host = (urlparse(referrer or "").hostname or "").lower()
    if host and host != site_host:
        if any(h in host for h in SEARCH_HOSTS):
            return "google"
        if any(host == h.rstrip(".") or host.startswith(h) or ("." + h) in host for h in SOCIAL_HOSTS):
            return "organic_social"
        return "referral"
    return "direct"


def _get_site(c, site_id: str):
    row = c.execute("SELECT id, domain FROM sites WHERE id=%(i)s", {"i": site_id}).fetchone()
    if not row:
        raise HTTPException(404, "unknown site")
    return row


def _ensure_session(c, site, sid, vid, started, ua_str, referrer=None, attr: Attr | None = None,
                    url=None, landing_path=None, screen_w=None):
    attr = attr or Attr()
    d = _device(ua_str)
    host = urlparse(url or "").hostname
    src = classify_source(attr, referrer, host)
    c.execute(
        """INSERT INTO sessions (id, site_id, visitor_id, started_at, ended_at, landing_url, landing_path, referrer,
             ad_id, adset_id, campaign_id, utm_source, utm_medium, utm_campaign, fbclid, source,
             device, browser, os, screen_w, in_app_browser)
           VALUES (%(id)s,%(site)s,%(vid)s,%(t)s,%(t)s,%(url)s,%(lp)s,%(ref)s,
             %(ad)s,%(adset)s,%(camp)s,%(us)s,%(um)s,%(uc)s,%(fb)s,%(src)s,
             %(dev)s,%(br)s,%(os)s,%(sw)s,%(iab)s)
           ON CONFLICT (id) DO UPDATE SET
             started_at = LEAST(sessions.started_at, EXCLUDED.started_at),
             -- fill in details if the row was created as a placeholder by /record
             device = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.device ELSE sessions.device END,
             browser = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.browser ELSE sessions.browser END,
             os = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.os ELSE sessions.os END,
             in_app_browser = CASE WHEN sessions.visitor_id='unknown' THEN EXCLUDED.in_app_browser ELSE sessions.in_app_browser END,
             source = CASE WHEN sessions.visitor_id='unknown' OR sessions.source='direct' THEN EXCLUDED.source ELSE sessions.source END,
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
             screen_w = COALESCE(sessions.screen_w, EXCLUDED.screen_w)""",
        {"id": sid, "site": site["id"], "vid": vid, "t": started, "url": url, "lp": landing_path,
         "ref": referrer or None, "ad": attr.ad_id, "adset": attr.adset_id, "camp": attr.campaign_id,
         "us": attr.utm_source, "um": attr.utm_medium, "uc": attr.utm_campaign, "fb": attr.fbclid,
         "src": src, "dev": d["device"], "br": d["browser"], "os": d["os"], "sw": screen_w,
         "iab": d["in_app"]})


# ---------- endpoints ----------
@router.get("/t.js")
def tracker_js():
    if not TRACKER_JS.exists():
        raise HTTPException(404, "tracker not built (cd tracker && npm run build)")
    return FileResponse(TRACKER_JS, media_type="application/javascript",
                        headers={"Cache-Control": "no-cache, must-revalidate"})


@router.post("/collect", status_code=204)
async def collect(request: Request):
    b = await _parse(request, CollectBody)
    if not SAFE_ID.match(b.session_id) or not SAFE_ID.match(b.visitor_id):
        raise HTTPException(422, "bad ids")
    now = datetime.now(timezone.utc)
    ua_str = b.context.ua or request.headers.get("user-agent", "")
    d = _device(ua_str)
    evs = [(e, _parse_ts(e.ts, now)) for e in b.events[:500]]
    with conn() as c:
        site = _get_site(c, b.site)
        c.execute("UPDATE sites SET first_event_at=%(n)s WHERE id=%(i)s AND first_event_at IS NULL",
                  {"n": now, "i": b.site})
        first_ts = min((t for _, t in evs), default=now)
        last_ts = max((t for _, t in evs), default=now)
        pv = next((e.path for e, _ in evs if e.type == "page_view" and e.path), None)
        url = b.context.url
        landing_path = pv or (urlparse(url).path if url else None)
        _ensure_session(c, site, b.session_id, b.visitor_id, first_ts, ua_str, b.context.referrer,
                        b.attribution, url, landing_path, b.context.screen_w)
        srow = c.execute("SELECT source, device FROM sessions WHERE id=%(i)s", {"i": b.session_id}).fetchone()
        src = srow["source"]
        sess_device = srow["device"]
        c.execute(
            """INSERT INTO visitors (id, site_id, first_seen, first_ad_id, first_source)
               VALUES (%(v)s,%(s)s,%(t)s,%(ad)s,%(src)s) ON CONFLICT (id) DO NOTHING""",
            {"v": b.visitor_id, "s": b.site, "t": first_ts, "ad": b.attribution.ad_id, "src": src})
        if evs:
            pages = sum(1 for e, _ in evs if e.type == "page_view")
            rage = any(e.type == "rage_click" for e, _ in evs)
            err = any(e.type == "js_error" for e, _ in evs)
            c.execute(
                """UPDATE sessions SET ended_at = GREATEST(ended_at, %(t)s),
                     page_count = page_count + %(p)s, event_count = event_count + %(n)s,
                     has_rage_click = has_rage_click OR %(r)s, has_error = has_error OR %(e)s
                   WHERE id=%(i)s""",
                {"t": last_ts, "p": pages, "n": len(evs), "r": rage, "e": err, "i": b.session_id})
            ad = b.attribution.ad_id
            with c.cursor() as cur:
                cur.executemany(
                    """INSERT INTO events (site_id, session_id, visitor_id, ts, type, path, title, ad_id, device,
                         selector, text, x, y, page_w, page_h, scroll_pct, props)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [(b.site, b.session_id, b.visitor_id, t, e.type[:60],
                      (e.path or "").split("?")[0][:300] or None, (e.title or "")[:200] or None, ad, sess_device,
                      (e.selector or "")[:200] or None, (e.text or "")[:80] or None,
                      None if e.x is None else round(e.x), None if e.y is None else round(e.y),
                      None if e.page_w is None else round(e.page_w), None if e.page_h is None else round(e.page_h),
                      None if e.scroll_pct is None else round(e.scroll_pct), Jsonb(e.props or {}))
                     for e, t in evs])
    return Response(status_code=204)


@router.post("/record", status_code=204)
async def record(request: Request):
    b = await _parse(request, RecordBody)
    if not SAFE_ID.match(b.session_id) or not (0 <= b.seq < 100000):
        raise HTTPException(422, "bad ids")
    now = datetime.now(timezone.utc)
    ts0 = now
    if b.events:
        try:
            ts0 = datetime.fromtimestamp(float(b.events[0].get("timestamp")) / 1000, tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            pass
    d = DATA_DIR / "recordings" / b.session_id
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{b.seq:05d}.json.gz"
    with conn() as c:
        site = _get_site(c, b.site)
        # placeholder session if /collect has not arrived yet; /collect fills the details later
        _ensure_session(c, site, b.session_id, "unknown", ts0,
                        request.headers.get("user-agent", ""))
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            json.dump(b.events, fh, separators=(",", ":"))
        c.execute(
            """INSERT INTO recording_chunks (session_id, seq, first_ts, path)
               VALUES (%(s)s,%(q)s,%(t)s,%(p)s)
               ON CONFLICT (session_id, seq) DO UPDATE SET first_ts=EXCLUDED.first_ts, path=EXCLUDED.path""",
            {"s": b.session_id, "q": b.seq, "t": ts0, "p": str(f.resolve())})
        c.execute("UPDATE sessions SET has_recording=true, ended_at=GREATEST(ended_at,%(t)s) WHERE id=%(i)s",
                  {"t": now, "i": b.session_id})
    return Response(status_code=204)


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
