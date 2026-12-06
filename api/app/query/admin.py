"""Sites, goals, saved reports (CRUD-ish; still the single data layer)."""
import json
import os
import re
import secrets
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..config import PUBLIC_API_URL
from ..db import conn, fetchall, fetchone
from .core import forget_site_tz, iso
from .insights import default_meta_action_type

DEFAULT_STEPS = [(0, "landing", "Giriş", "session", None), (1, "product", "Ürün", "event", "view_item"),
                 (2, "cart", "Sepet", "event", "add_to_cart"), (3, "checkout", "Ödeme", "event", "begin_checkout"),
                 (4, "purchase", "Satın alma", "event", "purchase")]


# ---------- sites ----------
def automatic_domains(site_id: str) -> list[str]:
    """Hosts accepted without being listed: the demo store, served from PUBLIC_API_URL. Empty when that is unset
    (never a localhost fallback); the internal STORE_URL is never exposed."""
    if site_id != "demo":
        return []
    host = urlparse((os.getenv("PUBLIC_API_URL") or "").strip()).hostname
    return [host] if host else []


def _site(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "domain": r["domain"], "extra_domains": list(r["extra_domains"] or []),
            "timezone": r["timezone"], "is_sample": r["is_sample"], "first_event_at": iso(r["first_event_at"]),
            "automatic_domains": automatic_domains(r["id"]),
            "rejected_count": r["rejected_count"], "rejected_last_at": iso(r["rejected_last_at"]),
            "rejected_host_mismatch": r.get("rejected_host_mismatch", 0), "rejected_foreign_id": r.get("rejected_foreign_id", 0),
            "rate_limited_count": r.get("rate_limited_count", 0),
            "consent_mode": r["consent_mode"], "consent_mode_changed_at": iso(r["consent_mode_changed_at"]),
            "retention_days": r["retention_days"], "recording_retention_days": r["recording_retention_days"],
            "url": r.get("url"), "profile": r.get("profile"), "install_method": r.get("install_method")}


def list_sites(owner_user_id: int | None = None) -> list[dict]:
    """Every site, or with owner_user_id only that account's sites plus sample sites (api.md, "Site isolation")."""
    if owner_user_id is None:
        return [_site(r) for r in fetchall("SELECT * FROM sites ORDER BY (id='demo') DESC, created_at")]
    return [_site(r) for r in fetchall("SELECT * FROM sites WHERE owner_user_id=%(u)s OR is_sample "
                                       "ORDER BY (id='demo') DESC, created_at", {"u": owner_user_id})]


def get_site(site_id: str) -> dict | None:
    r = fetchone("SELECT * FROM sites WHERE id=%(i)s", {"i": site_id})
    return _site(r) if r else None


HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")


def clean_domain(value: str) -> str:
    """'https://www.Shop.com/x' -> 'shop.com'. ValueError when it is not a host name."""
    from ..collect.routes import norm_host
    h = norm_host(value)
    if not h or not HOST_RE.match(h):
        raise ValueError(f"not a domain: {str(value)[:60]}")
    return h


class NeedsConfirm(ValueError):
    """Shorter retention periods would delete data now: the caller must confirm (HTTP 409 with the preview)."""
    def __init__(self, preview: dict):
        super().__init__("confirm_delete required")
        self.preview = preview


INSTALL_METHODS = ("script", "gtm", "shopify", "wordpress")


def update_site(site_id: str, extra_domains: list[str] | None = None, timezone: str | None = None,
                consent_mode: str | None = None, retention_days: int | None = None,
                recording_retention_days: int | None = None, confirm_delete: bool = False,
                name: str | None = None, purpose: str | None = None, install_method: str | None = None) -> dict | None:
    from . import privacy
    cur = fetchone("SELECT consent_mode FROM sites WHERE id=%(i)s", {"i": site_id})
    if not cur:
        return None
    sets, params = [], {"i": site_id}
    if consent_mode is not None:
        if consent_mode not in privacy.CONSENT_MODES:
            raise ValueError("consent_mode must be persistent|ask_first|daily")
        if consent_mode != cur["consent_mode"]:
            params["cm"] = consent_mode
            sets += ["consent_mode=%(cm)s", "consent_mode_changed_at=now()"]
    deleted = None
    if retention_days is not None or recording_retention_days is not None:
        preview = privacy.retention_preview(site_id, retention_days, recording_retention_days)
        if (preview["sessions"] or preview["recordings"]) and not confirm_delete:
            raise NeedsConfirm(preview)
        if retention_days is not None:
            params["rd"] = retention_days
            sets.append("retention_days=%(rd)s")
        if recording_retention_days is not None:
            params["rrd"] = recording_retention_days
            sets.append("recording_retention_days=%(rrd)s")
        deleted = True
    if extra_domains is not None:
        if len(extra_domains) > 20:
            raise ValueError("at most 20 extra domains")
        params["ed"] = list(dict.fromkeys(clean_domain(d) for d in extra_domains if str(d).strip()))
        sets.append("extra_domains=%(ed)s")
    if name is not None:
        if not name.strip() or len(name) > 120:
            raise ValueError("name must be 1-120 characters")
        params["nm"] = name.strip()
        sets.append("name=%(nm)s")
    if purpose is not None:  # the owner's correction of the crawl's purpose sentence
        params["pu"] = json.dumps({"purpose": purpose.strip()[:500], "purpose_edited": True}, ensure_ascii=False)
        sets.append("profile=coalesce(profile, '{}'::jsonb) || %(pu)s::jsonb")
    if install_method is not None:
        if install_method not in INSTALL_METHODS:
            raise ValueError("install_method must be script|gtm|shopify|wordpress")
        params["im"] = install_method
        sets.append("install_method=%(im)s")
    if timezone is not None:
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"unknown timezone {timezone[:60]}")
        params["tz"] = timezone
        sets.append("timezone=%(tz)s")
    if sets:
        fetchone(f"UPDATE sites SET {', '.join(sets)} WHERE id=%(i)s RETURNING id", params)
        forget_site_tz(site_id)
    out = get_site(site_id)
    if deleted:
        out["deleted"] = privacy.apply_retention(site_id)
    return out


def clean_url(value: str) -> str:
    """What the owner typed -> an absolute http(s) URL ('shop.com/store' -> 'https://shop.com/store')."""
    v = (value or "").strip()
    if not v:
        raise ValueError("url required")
    if "//" not in v:
        v = "https://" + v
    u = urlparse(v)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"not a URL: {v[:60]}")
    return v[:2048]


def create_site(name: str | None = None, domain: str | None = None, url: str | None = None,
                owner_user_id: int | None = None) -> dict:
    """Onboarding sends only `url` (name = host until the crawl names it); the older form sends name + domain."""
    if url:
        url = clean_url(url)
        domain = domain or url
    if not domain or not domain.strip():
        raise ValueError("url or domain required")
    host = clean_domain(domain)
    name = (name or "").strip() or host
    sid = "s" + secrets.token_hex(4)
    with conn() as c, c.transaction():
        c.execute("INSERT INTO sites (id,name,domain,url,owner_user_id) VALUES (%s,%s,%s,%s,%s)",
                  (sid, name[:120], host, url, owner_user_id))
        for idx, key, nm, kind, match in DEFAULT_STEPS:
            c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES (%s,%s,%s,%s,%s,%s)",
                      (sid, idx, key, nm, kind, match))
    return get_site(sid)


def site_overview() -> list[dict]:
    """Every site with its size, for the cleanup CLI (maintenance/sites.py)."""
    return [{"id": r["id"], "name": r["name"], "domain": r["domain"], "is_sample": r["is_sample"],
             "sessions": int(r["sessions"]), "last_event_at": iso(r["last_event_at"])}
            for r in fetchall("SELECT s.id, s.name, s.domain, s.is_sample, "
                              "(SELECT count(*) FROM sessions x WHERE x.site_id=s.id) AS sessions, "
                              "(SELECT max(x.ended_at) FROM sessions x WHERE x.site_id=s.id) AS last_event_at "
                              "FROM sites s ORDER BY s.created_at")]


def delete_site(site_id: str) -> dict | None:
    """Delete a site and everything under it: rows cascade from `sites` (sessions, events, recordings, goals, Meta,
    findings, agent threads, privacy_log); page_snapshots has no foreign key and is deleted here. Recording and
    snapshot files are removed after commit. Returns the counts, None for an unknown site. Cannot be undone."""
    import shutil
    from ..config import DATA_DIR
    with conn() as c, c.transaction():
        if not c.execute("SELECT 1 FROM sites WHERE id=%s FOR UPDATE", (site_id,)).fetchone():
            return None
        sids = [r["id"] for r in c.execute("SELECT id FROM sessions WHERE site_id=%s", (site_id,)).fetchall()]
        events = c.execute("SELECT count(*) n FROM events WHERE site_id=%s", (site_id,)).fetchone()["n"]
        c.execute("DELETE FROM page_snapshots WHERE site_id=%s", (site_id,))
        c.execute("DELETE FROM sites WHERE id=%s", (site_id,))
    rec = DATA_DIR / "recordings"
    for sid in sids:
        shutil.rmtree(rec / sid, ignore_errors=True)
    shutil.rmtree(DATA_DIR / "snapshots" / site_id, ignore_errors=True)
    shutil.rmtree(DATA_DIR / "models" / site_id, ignore_errors=True)   # visitor quality models (metrics.md)
    forget_site_tz(site_id)
    return {"site": site_id, "sessions": len(sids), "events": int(events)}


DEMO_GOALS = [("Satın alma", "event", "purchase", True, 1), ("Sepete ekleme", "event", "add_to_cart", False, 2),
              ("Bülten kaydı", "event", "form_submit", False, 3)]


def ensure_demo_site() -> None:
    """The demo store's tracker posts to site 'demo': create it on startup if missing, so its events are
    accepted before (or without) `python -m app.seed`. An existing row, seeded or not, is left alone (seed apply converts it). The new row is a sample site."""
    with conn() as c, c.transaction():
        created = c.execute("INSERT INTO sites (id,name,domain,is_sample) VALUES ('demo','Lina Studio','lina-studio.example',true) "
                            "ON CONFLICT (id) DO NOTHING RETURNING id").fetchone()
        if not created:
            return
        for idx, key, nm, kind, match in DEFAULT_STEPS:
            c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES ('demo',%s,%s,%s,%s,%s)",
                      (idx, key, nm, kind, match))
        for g in DEMO_GOALS:
            c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort,meta_action_type) "
                      "VALUES ('demo',%s,%s,%s,%s,%s,%s)", (*g, default_meta_action_type(g[1], g[2])))


def setup(site_id: str) -> dict | None:
    r = fetchone("SELECT * FROM sites WHERE id=%(i)s", {"i": site_id})
    if not r:
        return None
    goals = fetchone("SELECT count(*) n FROM goals WHERE site_id=%(i)s", {"i": site_id})["n"]
    connected = fetchone("SELECT 1 AS x FROM meta_connections WHERE site_id=%(i)s AND disconnected_at IS NULL "
                        "AND (source='sample' OR token_encrypted IS NOT NULL)",
                    {"i": site_id}) is not None
    selected = fetchone("SELECT 1 AS x FROM meta_ad_accounts WHERE site_id=%(i)s AND is_selected", {"i": site_id}) is not None
    meta = connected and selected
    snippet = f'<script async src="{PUBLIC_API_URL}/t.js" data-site="{site_id}"></script>'
    first = None
    if r["first_event_at"]:  # what the onboarding test step shows: a non-bot event first, else any
        first = fetchone("SELECT e.type, e.path, e.ts FROM events e JOIN sessions s ON s.id=e.session_id "
                         "WHERE e.site_id=%(i)s ORDER BY s.is_bot, e.ts, e.id LIMIT 1", {"i": site_id})
    # same four checklist steps as before (design.md, "Setup")
    return {"snippet": snippet, "first_event_at": iso(r["first_event_at"]),
            "first_event": {"type": first["type"], "path": first["path"], "ts": iso(first["ts"])} if first else None,
            "checklist": [
                {"key": "snippet", "label": "Takip kodunu kur", "done": r["first_event_at"] is not None},
                {"key": "goal", "label": "Hedef tanımla", "done": goals > 0},
                {"key": "meta", "label": "Reklam hesabını seç" if connected and not selected else "Meta hesabını bağla",
                 "done": meta or r["meta_skipped"]},
                {"key": "url_params", "label": "URL parametrelerini kopyala",
                 "done": r["url_params_copied_at"] is not None}]}


def mark_setup(site_id: str, key: str) -> bool:
    col = {"meta_skipped": "meta_skipped=true", "url_params": "url_params_copied_at=coalesce(url_params_copied_at, now())"}
    if key not in col:
        raise ValueError("key must be meta_skipped|url_params")
    return fetchone(f"UPDATE sites SET {col[key]} WHERE id=%(i)s RETURNING id", {"i": site_id}) is not None


# ---------- goals ----------
UNSET = object()  # meta_action_type not supplied


def _goal(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "kind": r["kind"], "match": r["match"], "is_primary": r["is_primary"],
            "meta_action_type": r["meta_action_type"]}


def _clean_action(v) -> str | None:
    v = (v or "").strip()
    if len(v) > 200:
        raise ValueError("meta_action_type too long")
    return v or None


def list_goals(site: str) -> list[dict]:
    return [_goal(r) for r in fetchall("SELECT * FROM goals WHERE site_id=%(s)s ORDER BY sort,id", {"s": site})]


def _check_goal(kind, match, name):
    if kind not in ("event", "page", "custom"):
        raise ValueError("kind must be event|page|custom")
    if not match or not name:
        raise ValueError("name and match required")


def create_goal(site: str, name: str, kind: str, match: str, is_primary: bool = False,
                meta_action_type=UNSET) -> dict:
    _check_goal(kind, match, name)
    action = default_meta_action_type(kind, match) if meta_action_type is UNSET else _clean_action(meta_action_type)
    with conn() as c, c.transaction():
        if is_primary:
            c.execute("UPDATE goals SET is_primary=false WHERE site_id=%s", (site,))
        r = c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,meta_action_type,sort) "
                      "VALUES (%s,%s,%s,%s,%s,%s,(SELECT coalesce(max(sort),0)+1 FROM goals WHERE site_id=%s)) RETURNING *",
                      (site, name, kind, match, is_primary, action, site)).fetchone()
    return _goal(r)


def update_goal(goal_id: int, site: str, meta_action_type=UNSET, **kw) -> dict | None:
    cur = fetchone("SELECT * FROM goals WHERE id=%(i)s AND site_id=%(s)s",
                   {"i": goal_id, "s": site})
    if not cur:
        return None
    new = {k: kw[k] if kw.get(k) is not None else cur[k] for k in ("name", "kind", "match", "is_primary")}
    _check_goal(new["kind"], new["match"], new["name"])
    action = cur["meta_action_type"] if meta_action_type is UNSET else _clean_action(meta_action_type)
    with conn() as c, c.transaction():
        if new["is_primary"] and not cur["is_primary"]:
            c.execute("UPDATE goals SET is_primary=false WHERE site_id=%s", (cur["site_id"],))
        r = c.execute("UPDATE goals SET name=%s,kind=%s,match=%s,is_primary=%s,meta_action_type=%s WHERE id=%s "
                      "RETURNING *", (new["name"], new["kind"], new["match"], new["is_primary"], action,
                                      goal_id)).fetchone()
    return _goal(r)


def delete_goal(goal_id: int, site: str) -> bool:
    return fetchone("DELETE FROM goals WHERE id=%(i)s AND site_id=%(s)s RETURNING id",
                    {"i": goal_id, "s": site}) is not None


# ---------- saved reports ----------
def _rep(r):
    return {"id": r["id"], "name": r["name"], "spec": r["spec"]}


def list_reports(site: str) -> list[dict]:
    return [_rep(r) for r in fetchall("SELECT * FROM saved_reports WHERE site_id=%(s)s ORDER BY id", {"s": site})]


def create_report(site: str, name: str, spec: dict) -> dict:
    return _rep(fetchone("INSERT INTO saved_reports (site_id,name,spec) VALUES (%(s)s,%(n)s,%(sp)s::jsonb) "
                         "RETURNING *", {"s": site, "n": name, "sp": json.dumps(spec)}))


def delete_report(rid: int, site: str) -> bool:
    return fetchone("DELETE FROM saved_reports WHERE id=%(i)s AND site_id=%(s)s RETURNING id",
                    {"i": rid, "s": site}) is not None
