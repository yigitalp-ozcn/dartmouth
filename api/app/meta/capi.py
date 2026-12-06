"""Meta Pixel selection and the Conversions API (contracts/metrics.md, "Meta Pixel and Conversions API").

The only code in Postclick that writes to Meta: events go to the Pixel the site selected, only while the site has CAPI
turned on. Ads are never changed. `/collect` only inserts outbox rows (`enqueue`); `process_due` (background, every
10 s) resolves the event id against the Pixel's own browser event, builds the payload and sends in batches.
A sample site never calls Meta: its rows become `preview`."""
import hashlib
import ipaddress
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from psycopg.types.json import Jsonb

from .. import config
from ..db import conn, fetchall, fetchone
from . import crypto, graph
from .policy import is_sample

log = logging.getLogger("postclick.capi")
UTC = timezone.utc

STANDARD_EVENTS = ("PageView", "ViewContent", "AddToCart", "InitiateCheckout", "AddPaymentInfo", "Purchase", "Lead",
                   "CompleteRegistration")
DEFAULT_MAPPINGS = {"page_view": "PageView", "view_item": "ViewContent", "add_to_cart": "AddToCart",
                    "begin_checkout": "InitiateCheckout", "purchase": "Purchase", "form_submit": "Lead"}
# Meta event -> the insights action types that count it (the measurement audit's goals.meta_action_type must be one)
ACTION_TYPES = {
    "Purchase": ("purchase", "omni_purchase", "offsite_conversion.fb_pixel_purchase"),
    "AddToCart": ("add_to_cart", "omni_add_to_cart", "offsite_conversion.fb_pixel_add_to_cart"),
    "Lead": ("lead", "offsite_conversion.fb_pixel_lead"),
    "InitiateCheckout": ("initiate_checkout", "omni_initiated_checkout", "offsite_conversion.fb_pixel_initiate_checkout"),
    "ViewContent": ("view_content", "omni_view_content", "offsite_conversion.fb_pixel_view_content"),
    "AddPaymentInfo": ("add_payment_info", "offsite_conversion.fb_pixel_add_payment_info"),
    "CompleteRegistration": ("complete_registration", "offsite_conversion.fb_pixel_complete_registration"),
    "PageView": (),
}
# the one action type the Pixel health compares for each event (Pixel purchases, not omni: no double counting)
HEALTH_ACTION = {"Purchase": "offsite_conversion.fb_pixel_purchase", "AddToCart": "offsite_conversion.fb_pixel_add_to_cart",
                 "Lead": "lead", "InitiateCheckout": "offsite_conversion.fb_pixel_initiate_checkout",
                 "ViewContent": "offsite_conversion.fb_pixel_view_content",
                 "AddPaymentInfo": "offsite_conversion.fb_pixel_add_payment_info",
                 "CompleteRegistration": "offsite_conversion.fb_pixel_complete_registration"}
CUSTOM_ACTIONS = ("offsite_conversion.fb_pixel_custom",)
EVENT_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,49}$")
QUALITY_EVENT = "PostclickQualifiedVisit"
SOURCE_LABELS = {"page_view": "Sayfa görüntüleme", "view_item": "Ürün görüntüleme", "add_to_cart": "Sepete ekleme",
                 "begin_checkout": "Ödemeye geçiş", "add_payment_info": "Ödeme bilgisi", "purchase": "Satın alma",
                 "form_submit": "Form gönderimi"}
CANDIDATE_SOURCES = ("page_view", "view_item", "add_to_cart", "begin_checkout", "add_payment_info", "purchase",
                     "form_submit")
INTERNAL_TYPES = {"pixel_event"}
SETTLE_S = 20          # rows wait this long so the Pixel's browser event (same batch or the next) has arrived
TWIN_WINDOW_S = 10     # a Pixel event within 10 s of ours is its browser twin
BATCH = 1000
MAX_ATTEMPTS = 5
CTX_KEEP = timedelta(days=3)
OUTBOX_KEEP = timedelta(days=90)


# ---------------- configuration ----------------
def get_config(site: str) -> dict:
    return fetchone("SELECT * FROM capi_config WHERE site_id=%s", (site,)) or {
        "site_id": site, "pixel_id": None, "token_encrypted": None, "test_event_code": None, "enabled": False,
        "quality_event": False}


def ensure_defaults(site: str) -> None:
    with conn() as c:
        if c.execute("SELECT 1 FROM capi_mappings WHERE site_id=%s LIMIT 1", (site,)).fetchone():
            return
        for src, ev in DEFAULT_MAPPINGS.items():
            c.execute("INSERT INTO capi_mappings (site_id,source,meta_event,send_capi) VALUES (%s,%s,%s,true) "
                      "ON CONFLICT DO NOTHING", (site, src, ev))


def save_config(site: str, **kw) -> None:
    cols = {k: v for k, v in kw.items() if k in ("pixel_id", "test_event_code", "enabled", "quality_event")}
    if "token" in kw and kw["token"]:
        cols["token_encrypted"] = crypto.encrypt(kw["token"].strip())
    if kw.get("clear_token"):
        cols["token_encrypted"] = None
    with conn() as c:
        c.execute("INSERT INTO capi_config (site_id) VALUES (%s) ON CONFLICT DO NOTHING", (site,))
        if cols:
            sets = ", ".join(f"{k}=%({k})s" for k in cols)
            c.execute(f"UPDATE capi_config SET {sets}, updated_at=now() WHERE site_id=%(s)s", {**cols, "s": site})


def token(site: str) -> str | None:
    cfg = get_config(site)
    if is_sample(site) or not cfg.get("token_encrypted"):
        return None
    return crypto.decrypt(cfg["token_encrypted"])


def valid_event_name(name: str) -> bool:
    return bool(name) and (name in STANDARD_EVENTS or bool(EVENT_NAME.match(name)))


def expected_action_types(meta_event: str) -> tuple:
    return ACTION_TYPES.get(meta_event, CUSTOM_ACTIONS) if meta_event in ACTION_TYPES else CUSTOM_ACTIONS


def conflicts(meta_event: str, action_type: str | None) -> bool:
    """A goal's measurement-audit action type must count the Meta event its source sends (metrics.md)."""
    if not action_type or meta_event == "PageView":
        return False
    if meta_event not in ACTION_TYPES:
        return not (action_type in CUSTOM_ACTIONS or action_type.startswith("offsite_conversion.custom."))
    return action_type not in ACTION_TYPES[meta_event]


def mappings(site: str) -> list[dict]:
    """Rows for Ayarlar > Meta Pixel: candidate sources, observed events, page goals, with their goals and conflicts."""
    ensure_defaults(site)
    stored = {r["source"]: r for r in fetchall("SELECT * FROM capi_mappings WHERE site_id=%s", (site,))}
    seen = {r["type"]: int(r["n"]) for r in fetchall(
        "SELECT type, count(*) n FROM events WHERE site_id=%s AND ts > now() - interval '30 days' GROUP BY 1", (site,))}
    goals = fetchall("SELECT id,name,kind,match,is_primary,meta_action_type FROM goals WHERE site_id=%s ORDER BY sort,id",
                     (site,))
    from ..query.quality import BUILTIN
    sources = list(CANDIDATE_SOURCES)
    sources += sorted(t for t in seen if t not in BUILTIN and t not in INTERNAL_TYPES and t not in sources)
    sources += [g for g in (f"goal:{g['id']}" for g in goals if g["kind"] == "page")]
    sources += [s for s in stored if s not in sources]
    out = []
    for src in sources:
        goal = next((g for g in goals if (src == f"goal:{g['id']}") or (g["kind"] == "event" and g["match"] == src)), None)
        row = stored.get(src)
        ev = row["meta_event"] if row else None
        at = goal.get("meta_action_type") if goal else None
        out.append({"source": src, "kind": "goal" if src.startswith("goal:") else "event",
                    "label": (goal["name"] if src.startswith("goal:") and goal else SOURCE_LABELS.get(src, src)),
                    "goal": ({"id": goal["id"], "name": goal["name"], "is_primary": goal["is_primary"],
                              "meta_action_type": at} if goal else None),
                    "meta_event": ev, "send_capi": bool(row and row["send_capi"]),
                    "seen": seen.get(src, 0) if not src.startswith("goal:") else None,
                    "conflict": bool(ev and conflicts(ev, at)),
                    "expected_action_types": list(expected_action_types(ev)) if ev else []})
    return out


def save_mappings(site: str, rows: list[dict]) -> None:
    for r in rows:
        if r.get("meta_event") and not valid_event_name(r["meta_event"]):
            raise ValueError(f"geçersiz Meta olay adı: {r['meta_event']}")
    with conn() as c:
        for r in rows:
            if not r.get("meta_event"):
                c.execute("DELETE FROM capi_mappings WHERE site_id=%s AND source=%s", (site, r["source"]))
            else:
                c.execute("INSERT INTO capi_mappings (site_id,source,meta_event,send_capi) VALUES (%s,%s,%s,%s) "
                          "ON CONFLICT (site_id,source) DO UPDATE SET meta_event=EXCLUDED.meta_event, "
                          "send_capi=EXCLUDED.send_capi", (site, r["source"][:80], r["meta_event"], bool(r.get("send_capi"))))


# ---------------- Pixels ----------------
def list_pixels(site: str) -> dict:
    rows = fetchall("SELECT id,name,last_fired_time,is_selected,fetched_at FROM meta_pixels WHERE site_id=%s "
                    "ORDER BY is_selected DESC, name, id", (site,))
    return {"pixels": [{"id": r["id"], "name": r["name"], "is_selected": r["is_selected"],
                        "last_fired_time": r["last_fired_time"].isoformat() if r["last_fired_time"] else None}
                       for r in rows],
            "fetched_at": max((r["fetched_at"] for r in rows), default=None)}


def refresh_pixels(site: str) -> dict:
    """GET /act_{account}/adspixels with the Meta connection (ads_read); a sample site keeps its sample Pixel."""
    if is_sample(site):
        return list_pixels(site)
    from . import store
    acct = store.selected_account(site)
    tok = store.get_token(site)
    if not acct or not tok:
        raise ValueError("Önce Meta hesabını bağlayıp bir reklam hesabı seçin.")
    with graph.Graph(tok) as g:
        data = g.paginate(f"act_{acct['id']}/adspixels", {"fields": "id,name,last_fired_time", "limit": 100})
    with conn() as c:
        for p in data:
            c.execute("INSERT INTO meta_pixels (site_id,id,account_id,name,last_fired_time,fetched_at) "
                      "VALUES (%s,%s,%s,%s,%s,now()) ON CONFLICT (site_id,id) DO UPDATE SET name=EXCLUDED.name, "
                      "last_fired_time=EXCLUDED.last_fired_time, account_id=EXCLUDED.account_id, fetched_at=now()",
                      (site, str(p["id"]), acct["id"], p.get("name"), p.get("last_fired_time")))
    return list_pixels(site)


def select_pixel(site: str, pixel_id: str) -> bool:
    with conn() as c:
        if not c.execute("SELECT 1 FROM meta_pixels WHERE site_id=%s AND id=%s", (site, pixel_id)).fetchone():
            return False
        c.execute("UPDATE meta_pixels SET is_selected=false WHERE site_id=%s AND is_selected", (site,))
        c.execute("UPDATE meta_pixels SET is_selected=true WHERE site_id=%s AND id=%s", (site, pixel_id))
        c.execute("INSERT INTO capi_config (site_id,pixel_id) VALUES (%s,%s) ON CONFLICT (site_id) DO UPDATE "
                  "SET pixel_id=EXCLUDED.pixel_id, updated_at=now()", (site, pixel_id))
    return True


def selected_pixel(site: str) -> dict | None:
    return fetchone("SELECT id, name FROM meta_pixels WHERE site_id=%s AND is_selected", (site,))


# ---------------- privacy helpers ----------------
def mask_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return None
    if a.version == 4:
        return str(ipaddress.ip_network(f"{ip}/24", strict=False).network_address)
    return str(ipaddress.ip_network(f"{ip}/48", strict=False).network_address)


def sha256(v: str) -> str:
    return hashlib.sha256(v.strip().lower().encode()).hexdigest()


def masked(payload: dict) -> dict:
    p = dict(payload)
    ud = dict(p.get("user_data") or {})
    if ud.get("client_ip_address"):
        ud["client_ip_address"] = mask_ip(ud["client_ip_address"])
    p["user_data"] = ud
    return p


# ---------------- enqueue (inside /collect) ----------------
def _key(session_id: str, typ: str, ts: datetime, pv: str | None) -> str:
    return hashlib.sha1(f"{session_id}|{typ}|{ts.isoformat()}|{pv or ''}".encode()).hexdigest()[:24]


def _active(c, site: str) -> dict | None:
    """Config when this site enqueues: CAPI on and (a token and a Pixel, or a sample site)."""
    cfg = c.execute("SELECT * FROM capi_config WHERE site_id=%s AND enabled", (site,)).fetchone()
    if not cfg or not cfg["pixel_id"]:
        return None
    if not cfg["token_encrypted"] and not is_sample(site):
        return None
    return cfg


def _source_map(c, site: str) -> tuple[dict, list]:
    rows = c.execute("SELECT source, meta_event FROM capi_mappings WHERE site_id=%s AND send_capi", (site,)).fetchall()
    by_type = {r["source"]: r["meta_event"] for r in rows if not r["source"].startswith("goal:")}
    page_goals = []
    ids = [int(r["source"][5:]) for r in rows if r["source"].startswith("goal:") and r["source"][5:].isdigit()]
    if ids:
        ev = {f"goal:{r['source'][5:]}": r["meta_event"] for r in rows if r["source"].startswith("goal:")}
        for g in c.execute("SELECT id, match FROM goals WHERE site_id=%s AND kind='page' AND id = ANY(%s)", (site, ids)):
            page_goals.append((g["match"], ev[f"goal:{g['id']}"], f"goal:{g['id']}"))
    return by_type, page_goals


def save_ctx(c, site: str, session_id: str, ctx: dict) -> None:
    """Matching data of the session for the worker (IP, UA, fbp, fbc, consent); dropped after 3 days."""
    c.execute("INSERT INTO capi_session_ctx (session_id,site_id,ip,ua,fbp,fbc,consent_ok,persistent,origin,updated_at) "
              "VALUES (%(i)s,%(s)s,%(ip)s,%(ua)s,%(fbp)s,%(fbc)s,%(ok)s,%(p)s,%(o)s,now()) ON CONFLICT (session_id) DO UPDATE "
              "SET ip=EXCLUDED.ip, ua=EXCLUDED.ua, fbp=COALESCE(EXCLUDED.fbp, capi_session_ctx.fbp), "
              "fbc=COALESCE(EXCLUDED.fbc, capi_session_ctx.fbc), consent_ok=EXCLUDED.consent_ok, "
              "persistent=EXCLUDED.persistent, origin=COALESCE(EXCLUDED.origin, capi_session_ctx.origin), updated_at=now()",
              {"i": session_id, "s": site, "ip": ctx.get("ip"), "ua": (ctx.get("ua") or "")[:400] or None,
               "fbp": ctx.get("fbp"), "fbc": ctx.get("fbc"), "ok": bool(ctx.get("consent_ok")),
               "p": bool(ctx.get("persistent")), "o": ctx.get("origin")})


def enqueue(c, site: str, session_id: str, events: list[dict], ctx: dict | None = None) -> int:
    """events: {type, ts, path, props}. Inserts outbox rows for mapped events; returns the number inserted."""
    cfg = _active(c, site)
    if not cfg:
        return 0
    by_type, page_goals = _source_map(c, site)
    rows = []
    for e in events:
        if e["type"] in INTERNAL_TYPES:
            continue
        props = e.get("props") or {}
        pv = props.get("page_view_id")
        hits = []
        if e["type"] in by_type:
            hits.append((e["type"], by_type[e["type"]]))
        if e["type"] == "page_view":
            for match, ev, src in page_goals:
                if (e.get("path") or "").startswith(match):
                    hits.append((src, ev))
        for src, ev in hits:
            key = _key(session_id, src, e["ts"], pv)
            data = {"path": e.get("path")}
            if isinstance(props.get("value"), (int, float)):
                data["value"] = props["value"]
            if isinstance(props.get("currency"), str):
                data["currency"] = props["currency"][:3].upper()
            rows.append((site, key, session_id, pv, src, ev, e["ts"], Jsonb({"_src": data})))
    if ctx is not None:
        save_ctx(c, site, session_id, ctx)
    if not rows:
        return 0
    with c.cursor() as cur:
        cur.executemany("INSERT INTO capi_outbox (site_id,source_key,session_id,page_view_id,source,event_name,"
                        "event_time,payload,next_attempt_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,now()) "
                        "ON CONFLICT (site_id,source_key) DO NOTHING", rows)
    return len(rows)


def enqueue_quality(site: str, sessions: list[tuple[str, float, int, datetime]]) -> int:
    """PostclickQualifiedVisit once per session that reached the qualified threshold (metrics.md)."""
    with conn() as c:
        cfg = _active(c, site)
        if not cfg or not cfg["quality_event"] or not sessions:
            return 0
        rows = [(site, f"pcq-{sid}", sid, "quality", QUALITY_EVENT, f"pcq-{sid}", ts,
                 Jsonb({"_src": {"quality_score": round(float(score), 4), "model_version": ver}}))
                for sid, score, ver, ts in sessions]
        with c.cursor() as cur:
            cur.executemany("INSERT INTO capi_outbox (site_id,source_key,session_id,source,event_name,event_id,event_time,"
                            "payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (site_id,source_key) DO NOTHING", rows)
        return len(rows)


# ---------------- the worker ----------------
def _site_meta(site: str) -> dict:
    r = fetchone("SELECT s.domain, s.consent_mode, (SELECT currency FROM meta_ad_accounts a WHERE a.site_id=s.id "
                 "AND a.is_selected) AS currency FROM sites s WHERE s.id=%s", (site,))
    return r or {}


def _origin(site_meta: dict, ctx: dict | None) -> str:
    if ctx and ctx.get("origin"):
        return ctx["origin"]
    return f"https://{site_meta.get('domain') or 'example.com'}"


def resolve_twin(c, row: dict, used: set) -> str | None:
    """The Pixel's browser event for this row: same session (and page view when known), same name, within 10 s."""
    if not row.get("session_id"):
        return None
    cands = c.execute(
        "SELECT props->>'event_id' AS eid, ts FROM events WHERE session_id=%(s)s AND type='pixel_event' "
        "AND props->>'event_name' = %(n)s AND ts BETWEEN %(t0)s AND %(t1)s "
        "AND (%(pv)s::text IS NULL OR props->>'page_view_id' IS NULL OR props->>'page_view_id' = %(pv)s) "
        "ORDER BY abs(extract(epoch FROM ts - %(t)s)), ts",
        {"s": row["session_id"], "n": row["event_name"], "t": row["event_time"], "pv": row.get("page_view_id"),
         "t0": row["event_time"] - timedelta(seconds=TWIN_WINDOW_S),
         "t1": row["event_time"] + timedelta(seconds=TWIN_WINDOW_S)}).fetchall()
    for r in cands:
        if r["eid"] and r["eid"] not in used:
            return r["eid"]
    return None


def build_payload(row: dict, ctx: dict | None, site_meta: dict, currency: str | None) -> tuple[dict | None, str | None]:
    """(payload, skip_reason). Never includes e-mail or phone; external_id only with a persistent id."""
    if site_meta.get("consent_mode") == "ask_first" and not (ctx and ctx.get("consent_ok")):
        return None, "no_consent"
    src = (row.get("payload") or {}).get("_src") or {}
    ud: dict = {}
    if ctx:
        if ctx.get("ip") and mask_ip(ctx["ip"]):
            ud["client_ip_address"] = ctx["ip"]
        if ctx.get("ua"):
            ud["client_user_agent"] = ctx["ua"]
        if ctx.get("fbp"):
            ud["fbp"] = ctx["fbp"]
        if ctx.get("fbc"):
            ud["fbc"] = ctx["fbc"]
        if ctx.get("persistent") and ctx.get("visitor_id"):
            ud["external_id"] = [sha256(ctx["visitor_id"])]
    p = {"event_name": row["event_name"], "event_time": int(row["event_time"].timestamp()), "event_id": row["event_id"],
         "action_source": "website", "event_source_url": _origin(site_meta, ctx) + (src.get("path") or "/"),
         "user_data": ud}
    cd = {}
    if row["source"] == "quality":
        cd = {"quality_score": src.get("quality_score"), "model_version": src.get("model_version")}
    elif "value" in src:
        cd = {"value": src["value"], "currency": src.get("currency") or currency or "TRY"}
    if cd:
        p["custom_data"] = cd
    return p, None


def _post(pixel_id: str, tok: str, data: list[dict], test_code: str | None) -> dict:
    """POST /{pixel}/events. The token goes in the body, never the URL."""
    body = {"data": data, "access_token": tok}
    if test_code:
        body["test_event_code"] = test_code
    # no appsecret_proof: an Events Manager token belongs to Meta's own app, not to ours
    url = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/{pixel_id}/events"
    with httpx.Client(transport=graph._transport_override, timeout=30.0) as cl:
        r = cl.post(url, json=body)
    if r.status_code >= 400:
        e = graph.Graph._error(r)
        try:   # Meta's own text helps here (e.g. a wrong token or Pixel); it never contains the token
            detail = (r.json().get("error") or {}).get("message")
        except ValueError:
            detail = None
        if detail:
            e.message = f"{e.message} ({detail[:200]})"
        raise e
    try:
        js = r.json()
    except ValueError:
        js = {}
    return {"events_received": js.get("events_received"), "fbtrace_id": js.get("fbtrace_id")}


def get_with_capi_token(path: str, params: dict, tok: str) -> dict:
    """A read with the CAPI token (Authorization header, no appsecret_proof; see _post)."""
    url = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/{path}"
    with httpx.Client(transport=graph._transport_override, timeout=30.0,
                      headers={"Authorization": f"Bearer {tok}"}) as cl:
        r = cl.get(url, params=params)
    if r.status_code >= 400:
        raise graph.Graph._error(r)
    return r.json()


def process_due(now: datetime | None = None, site: str | None = None, settle_s: int = SETTLE_S) -> dict:
    """Resolve, build and send (or preview) due pending rows. Returns counts by result."""
    now = now or datetime.now(UTC)
    out = {"sent": 0, "preview": 0, "failed": 0, "retry": 0, "skipped": 0}
    sites = [site] if site else [r["site_id"] for r in fetchall(
        "SELECT DISTINCT site_id FROM capi_outbox WHERE status='pending' AND next_attempt_at <= %s AND created_at <= %s",
        (now, now - timedelta(seconds=settle_s)))]
    for st in sites:
        cfg = get_config(st)
        sample = is_sample(st)
        sm = _site_meta(st)
        while True:
            with conn() as c:
                rows = c.execute("SELECT * FROM capi_outbox WHERE site_id=%s AND status='pending' AND next_attempt_at <= %s "
                                 "AND created_at <= %s ORDER BY event_time, id LIMIT %s FOR UPDATE SKIP LOCKED",
                                 (st, now, now - timedelta(seconds=settle_s), BATCH)).fetchall()
                if not rows:
                    break
                sids = list({r["session_id"] for r in rows if r["session_id"]})
                ctxs = {r["session_id"]: r for r in c.execute(
                    "SELECT x.*, s.visitor_id FROM capi_session_ctx x JOIN sessions s ON s.id=x.session_id "
                    "WHERE x.session_id = ANY(%s)", (sids,)).fetchall()}
                used = {r["event_id"] for r in c.execute(
                    "SELECT event_id FROM capi_outbox WHERE site_id=%s AND session_id = ANY(%s) AND event_id IS NOT NULL",
                    (st, sids)).fetchall()}
                ready, skipped = [], []
                for r in rows:
                    if not r["event_id"]:
                        twin = resolve_twin(c, r, used)
                        r["event_id"] = twin or f"pc-{r['source_key']}"
                        used.add(r["event_id"])
                    payload, why = build_payload(r, ctxs.get(r["session_id"]), sm, sm.get("currency"))
                    if why:
                        skipped.append((r, why))
                    elif not sample and not payload["user_data"]:
                        skipped.append((r, "no_user_data"))
                    else:
                        ready.append((r, payload))
                with c.cursor() as cur:
                    cur.executemany("UPDATE capi_outbox SET status='skipped', event_id=%s, last_error=%s, sent_at=%s, "
                                    "payload=payload - '_src' WHERE id=%s",
                                    [(r["event_id"], why, now, r["id"]) for r, why in skipped])
                out["skipped"] += len(skipped)
                if not ready:
                    continue
                if not sample and not (cfg.get("token_encrypted") and cfg.get("pixel_id")):
                    with c.cursor() as cur:     # the token or the Pixel was removed after these rows were queued
                        cur.executemany("UPDATE capi_outbox SET status='skipped', event_id=%s, last_error='no_token', "
                                        "sent_at=%s, payload=%s WHERE id=%s",
                                        [(r["event_id"], now, Jsonb(masked(p)), r["id"]) for r, p in ready])
                    out["skipped"] += len(ready)
                    continue
                if sample:
                    # a sample site never calls Meta: the payload is kept as "would have been sent"
                    with c.cursor() as cur:
                        cur.executemany("UPDATE capi_outbox SET status='preview', event_id=%s, payload=%s, sent_at=%s "
                                        "WHERE id=%s", [(r["event_id"], Jsonb(masked(p)), now, r["id"]) for r, p in ready])
                    out["preview"] += len(ready)
                    continue
                # still inside the transaction: the locked rows cannot be taken by another worker meanwhile
                try:
                    resp = _post(cfg["pixel_id"], crypto.decrypt(cfg["token_encrypted"]), [p for _, p in ready],
                                 cfg.get("test_event_code"))
                    with c.cursor() as cur:
                        cur.executemany("UPDATE capi_outbox SET status='sent', event_id=%s, payload=%s, sent_at=%s, "
                                        "response=%s, last_error=NULL WHERE id=%s",
                                        [(r["event_id"], Jsonb(masked(p)), now, Jsonb(resp), r["id"]) for r, p in ready])
                    out["sent"] += len(ready)
                    continue
                except (graph.MetaError, httpx.HTTPError, crypto.CryptoUnavailable) as e:
                    msg = getattr(e, "message", None) or type(e).__name__
                    log.warning("capi send failed for %s: %s", st, msg)
                    with c.cursor() as cur:
                        for r, p in ready:
                            n = r["attempts"] + 1
                            if n >= MAX_ATTEMPTS:
                                cur.execute("UPDATE capi_outbox SET status='failed', attempts=%s, last_error=%s, "
                                            "event_id=%s, payload=%s WHERE id=%s",
                                            (n, msg[:500], r["event_id"], Jsonb(masked(p)), r["id"]))
                                out["failed"] += 1
                            else:
                                cur.execute("UPDATE capi_outbox SET attempts=%s, last_error=%s, event_id=%s, "
                                            "next_attempt_at=%s WHERE id=%s",
                                            (n, msg[:500], r["event_id"], now + timedelta(minutes=2 ** n), r["id"]))
                                out["retry"] += 1
            break   # after a failure: retry later; do not spin on the same rows
    with conn() as c:
        c.execute("DELETE FROM capi_session_ctx WHERE updated_at < %s", (now - CTX_KEEP,))
        c.execute("DELETE FROM capi_outbox WHERE status <> 'pending' AND created_at < %s", (now - OUTBOX_KEEP,))
    return out


def send_test(site: str, ip: str | None, ua: str | None) -> dict:
    """"Test olayı gönder": one PageView now (with the test code when set); a sample site returns the payload only."""
    cfg = get_config(site)
    sm = _site_meta(site)
    payload = {"event_name": "PageView", "event_time": int(datetime.now(UTC).timestamp()),
               "event_id": f"pc-test-{uuid.uuid4().hex[:12]}", "action_source": "website",
               "event_source_url": _origin(sm, None) + "/", "user_data": {k: v for k, v in (
                   ("client_ip_address", ip), ("client_user_agent", ua)) if v}}
    out = {"sent": False, "preview": False, "payload": masked(payload), "events_received": None, "fbtrace_id": None,
           "error": None, "test_event_code": cfg.get("test_event_code")}
    if is_sample(site):
        out["preview"] = True
        return out
    if not cfg.get("pixel_id"):
        out["error"] = "Önce bir Pixel seçin."
        return out
    if not cfg.get("token_encrypted"):
        out["error"] = "Önce Conversions API token'ını kaydedin."
        return out
    try:
        resp = _post(cfg["pixel_id"], crypto.decrypt(cfg["token_encrypted"]), [payload], cfg.get("test_event_code"))
        out.update(sent=True, **resp)
    except (graph.MetaError, httpx.HTTPError, crypto.CryptoUnavailable) as e:
        out["error"] = getattr(e, "message", None) or type(e).__name__
    return out


def overview(site: str) -> dict:
    cfg = get_config(site)
    counts = {r["status"]: int(r["n"]) for r in fetchall(
        "SELECT status, count(*) n FROM capi_outbox WHERE site_id=%s GROUP BY 1", (site,))}
    recent = fetchall("SELECT event_name, event_id, event_time, status, source, payload, response, last_error FROM capi_outbox "
                      "WHERE site_id=%s AND status <> 'pending' ORDER BY event_time DESC, id DESC LIMIT 10", (site,))
    px = selected_pixel(site)
    sample = is_sample(site)
    return {"pixel": px, "token_set": bool(cfg.get("token_encrypted")), "test_event_code": cfg.get("test_event_code"),
            "enabled": bool(cfg.get("enabled")), "quality_event": bool(cfg.get("quality_event")), "is_sample": sample,
            "can_send": bool(px and cfg.get("token_encrypted") and not sample), "mappings": mappings(site),
            "outbox": {k: counts.get(k, 0) for k in ("pending", "sent", "failed", "preview", "skipped")},
            "recent": [{**r, "event_time": r["event_time"].isoformat(), "payload": masked(r["payload"] or {})} for r in recent]}
