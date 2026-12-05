"""Meta connection rows, token storage and the per-site sync lock."""
import json
from contextlib import contextmanager
from datetime import datetime, timezone

from ..db import conn, fetchall, fetchone
from ..query.core import iso
from . import crypto

UTC = timezone.utc
LOCK_NS = 7310  # advisory lock namespace (first key); second key = hashtext(site_id)


# ---------- sync lock (the only source of "sync running") ----------
@contextmanager
def site_lock(site: str):
    """Hold a session-level advisory lock on one pooled connection for the duration of a sync.
    Yields False if another sync holds it. A crash closes the connection and frees the lock."""
    with conn() as c:
        got = c.execute("SELECT pg_try_advisory_lock(%s, hashtext(%s)) AS ok", (LOCK_NS, site)).fetchone()["ok"]
        try:
            yield got
        finally:
            if got:
                c.execute("SELECT pg_advisory_unlock(%s, hashtext(%s))", (LOCK_NS, site))


def sync_running(site: str) -> bool:
    with site_lock(site) as got:
        return not got


# ---------- connection ----------
def get_connection(site: str) -> dict | None:
    return fetchone("SELECT * FROM meta_connections WHERE site_id=%(s)s", {"s": site})


def is_connected(row: dict | None) -> bool:
    if not row or row["disconnected_at"] is not None:
        return False
    return row["source"] == "sample" or row["token_encrypted"] is not None


def save_connection(site: str, *, token: str, source: str, meta_user_id: str | None,
                    expires_at: datetime | None, permissions: list, warning: str | None = None) -> None:
    from .policy import is_sample, SAMPLE_MESSAGE
    if is_sample(site):
        raise ValueError(SAMPLE_MESSAGE)
    blob = crypto.encrypt(token)
    with conn() as c:
        c.execute(
            "INSERT INTO meta_connections (site_id,meta_user_id,token_encrypted,token_expires_at,token_warning,"
            "permissions,source,connected_at,disconnected_at,last_error,last_error_at) "
            "VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,now(),NULL,NULL,NULL) "
            "ON CONFLICT (site_id) DO UPDATE SET meta_user_id=EXCLUDED.meta_user_id, "
            "token_encrypted=EXCLUDED.token_encrypted, token_expires_at=EXCLUDED.token_expires_at, "
            "token_warning=EXCLUDED.token_warning, permissions=EXCLUDED.permissions, source=EXCLUDED.source, "
            "connected_at=now(), disconnected_at=NULL, last_error=NULL, last_error_at=NULL",
            (site, meta_user_id, blob, expires_at, warning, json.dumps(permissions), source))


def get_token(site: str) -> str | None:
    from .policy import is_sample
    if is_sample(site):
        return None
    row = get_connection(site)
    if not is_connected(row) or row["source"] == "sample":
        return None
    return crypto.decrypt(row["token_encrypted"])


def disconnect(site: str) -> bool:
    return fetchone("UPDATE meta_connections SET token_encrypted=NULL, disconnected_at=now() "
                    "WHERE site_id=%(s)s RETURNING site_id", {"s": site}) is not None


def set_error(site: str, message: str | None) -> None:
    if message is None:
        fetchone("UPDATE meta_connections SET last_error=NULL, last_error_at=NULL, last_sync_at=now() "
                 "WHERE site_id=%(s)s RETURNING site_id", {"s": site})
    else:
        fetchone("UPDATE meta_connections SET last_error=%(m)s, last_error_at=now() WHERE site_id=%(s)s "
                 "RETURNING site_id", {"s": site, "m": message})


# ---------- ad accounts ----------
def selected_account(site: str) -> dict | None:
    return fetchone("SELECT * FROM meta_ad_accounts WHERE site_id=%(s)s AND is_selected", {"s": site})


def list_accounts(site: str) -> list[dict]:
    return [_account(r) for r in fetchall(
        "SELECT * FROM meta_ad_accounts WHERE site_id=%(s)s ORDER BY is_selected DESC, name, id", {"s": site})]


def _account(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "currency": r["currency"], "timezone_name": r["timezone_name"],
            "account_status": r["account_status"], "is_selected": r["is_selected"]}


def save_accounts(site: str, accounts: list[dict]) -> None:
    with conn() as c, c.transaction():
        for a in accounts:
            c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,timezone_name,account_status) "
                      "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (site_id,id) DO UPDATE SET name=EXCLUDED.name, "
                      "currency=EXCLUDED.currency, timezone_name=EXCLUDED.timezone_name, "
                      "account_status=EXCLUDED.account_status",
                      (site, a["id"], a.get("name"), a.get("currency"), a.get("timezone_name"),
                       a.get("account_status")))


def select_account(site: str, account_id: str) -> bool:
    with conn() as c, c.transaction():
        if not c.execute("SELECT 1 FROM meta_ad_accounts WHERE site_id=%s AND id=%s", (site, account_id)).fetchone():
            return False
        c.execute("UPDATE meta_ad_accounts SET is_selected=false WHERE site_id=%s AND is_selected", (site,))
        c.execute("UPDATE meta_ad_accounts SET is_selected=true WHERE site_id=%s AND id=%s", (site, account_id))
    return True


# ---------- status ----------
def status(site: str) -> dict:
    row = get_connection(site)
    acct = selected_account(site)
    connected = is_connected(row)
    return {
        "connected": connected,
        "source": row["source"] if row and connected else None,
        "using_dev_token": bool(row and connected and row["source"] == "env"),
        "permissions": (row["permissions"] if row and connected else []),
        "token_expires_at": iso(row["token_expires_at"]) if row and connected else None,
        "token_warning": row["token_warning"] if row and connected else None,
        "account": ({"id": acct["id"], "name": acct["name"], "currency": acct["currency"],
                     "timezone_name": acct["timezone_name"]} if acct and connected else None),
        "last_sync_at": iso(row["last_sync_at"]) if row else None,
        "last_error": row["last_error"] if row else None,
        "sync_running": sync_running(site),
    }


def now() -> datetime:
    return datetime.now(UTC)
