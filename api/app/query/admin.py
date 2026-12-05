"""Sites, goals, saved reports (CRUD-ish; still the single data layer)."""
import json
import secrets

from ..config import PUBLIC_API_URL
from ..db import conn, fetchall, fetchone
from .core import iso

DEFAULT_STEPS = [(0, "landing", "İniş", "session", None), (1, "product", "Ürün", "event", "view_item"),
                 (2, "cart", "Sepet", "event", "add_to_cart"), (3, "checkout", "Ödeme", "event", "begin_checkout"),
                 (4, "purchase", "Satın alma", "event", "purchase")]


# ---------- sites ----------
def _site(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "domain": r["domain"], "is_sample": r["is_sample"],
            "meta_connected": r["meta_account_id"] is not None, "first_event_at": iso(r["first_event_at"])}


def list_sites() -> list[dict]:
    return [_site(r) for r in fetchall("SELECT * FROM sites ORDER BY (id='demo') DESC, created_at")]


def get_site(site_id: str) -> dict | None:
    r = fetchone("SELECT * FROM sites WHERE id=%(i)s", {"i": site_id})
    return _site(r) if r else None


def create_site(name: str, domain: str) -> dict:
    if not name.strip() or not domain.strip():
        raise ValueError("name and domain required")
    sid = "s" + secrets.token_hex(4)
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,%s,%s)", (sid, name.strip(), domain.strip()))
        for idx, key, nm, kind, match in DEFAULT_STEPS:
            c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES (%s,%s,%s,%s,%s,%s)",
                      (sid, idx, key, nm, kind, match))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Satın alma','event',"
                  "'purchase',true,1)", (sid,))
    return get_site(sid)


def setup(site_id: str) -> dict | None:
    r = fetchone("SELECT * FROM sites WHERE id=%(i)s", {"i": site_id})
    if not r:
        return None
    goals = fetchone("SELECT count(*) n FROM goals WHERE site_id=%(i)s", {"i": site_id})["n"]
    ads = fetchall("SELECT url_tags FROM ads WHERE site_id=%(i)s", {"i": site_id})
    params_ok = bool(ads) and all("ad_id" in (a["url_tags"] or "") for a in ads)
    snippet = f'<script async src="{PUBLIC_API_URL}/t.js" data-site="{site_id}"></script>'
    return {"snippet": snippet, "first_event_at": iso(r["first_event_at"]),
            "meta_connected": r["meta_account_id"] is not None,
            "checklist": [
                {"key": "snippet", "label": "Takip kodunu kur", "done": r["first_event_at"] is not None},
                {"key": "meta", "label": "Meta hesabını bağla", "done": r["meta_account_id"] is not None},
                {"key": "goal", "label": "Hedef tanımla", "done": goals > 0},
                {"key": "url_params", "label": "Reklam linklerine parametre ekle", "done": params_ok}]}


# ---------- goals ----------
def _goal(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "kind": r["kind"], "match": r["match"], "is_primary": r["is_primary"]}


def list_goals(site: str) -> list[dict]:
    return [_goal(r) for r in fetchall("SELECT * FROM goals WHERE site_id=%(s)s ORDER BY sort,id", {"s": site})]


def _check_goal(kind, match, name):
    if kind not in ("event", "page", "custom"):
        raise ValueError("kind must be event|page|custom")
    if not match or not name:
        raise ValueError("name and match required")


def create_goal(site: str, name: str, kind: str, match: str, is_primary: bool = False) -> dict:
    _check_goal(kind, match, name)
    with conn() as c:
        if is_primary:
            c.execute("UPDATE goals SET is_primary=false WHERE site_id=%s", (site,))
        r = c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,%s,%s,%s,%s,"
                      "(SELECT coalesce(max(sort),0)+1 FROM goals WHERE site_id=%s)) RETURNING *",
                      (site, name, kind, match, is_primary, site)).fetchone()
    return _goal(r)


def update_goal(goal_id: int, **kw) -> dict | None:
    cur = fetchone("SELECT * FROM goals WHERE id=%(i)s", {"i": goal_id})
    if not cur:
        return None
    new = {k: kw[k] if kw.get(k) is not None else cur[k] for k in ("name", "kind", "match", "is_primary")}
    _check_goal(new["kind"], new["match"], new["name"])
    with conn() as c:
        if new["is_primary"] and not cur["is_primary"]:
            c.execute("UPDATE goals SET is_primary=false WHERE site_id=%s", (cur["site_id"],))
        r = c.execute("UPDATE goals SET name=%s,kind=%s,match=%s,is_primary=%s WHERE id=%s RETURNING *",
                      (new["name"], new["kind"], new["match"], new["is_primary"], goal_id)).fetchone()
    return _goal(r)


def delete_goal(goal_id: int) -> bool:
    return fetchone("DELETE FROM goals WHERE id=%(i)s RETURNING id", {"i": goal_id}) is not None


# ---------- saved reports ----------
def _rep(r):
    return {"id": r["id"], "name": r["name"], "spec": r["spec"]}


def list_reports(site: str) -> list[dict]:
    return [_rep(r) for r in fetchall("SELECT * FROM saved_reports WHERE site_id=%(s)s ORDER BY id", {"s": site})]


def create_report(site: str, name: str, spec: dict) -> dict:
    return _rep(fetchone("INSERT INTO saved_reports (site_id,name,spec) VALUES (%(s)s,%(n)s,%(sp)s::jsonb) "
                         "RETURNING *", {"s": site, "n": name, "sp": json.dumps(spec)}))


def delete_report(rid: int) -> bool:
    return fetchone("DELETE FROM saved_reports WHERE id=%(i)s RETURNING id", {"i": rid}) is not None
