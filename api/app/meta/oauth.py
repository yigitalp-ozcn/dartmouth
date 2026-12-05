"""Facebook Login for Business (config_id) and the META_ACCESS_TOKEN development fallback."""
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .. import config
from ..db import fetchone
from . import store
from .graph import Graph, MetaConfigError, MetaError
from .policy import is_sample

UTC = timezone.utc
STATE_TTL = timedelta(minutes=10)


class OAuthFailure(Exception):
    """Ends the callback with a redirect carrying meta_error=<code>."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def oauth_configured() -> bool:
    return bool(config.META_APP_ID and config.META_APP_SECRET and config.META_CONFIG_ID and config.TOKEN_ENCRYPTION_KEY)


def missing_settings() -> list[str]:
    names = ["META_APP_ID", "META_APP_SECRET", "TOKEN_ENCRYPTION_KEY"]
    if not config.META_ACCESS_TOKEN:
        names.append("META_CONFIG_ID")
    return [n for n in names if not getattr(config, n)]


# ---------- state (CSRF) ----------
RETURNS = ("settings", "setup", "popup")  # popup: the dialog runs in a small window that reports back and closes


def new_state(site: str, return_to: str) -> str:
    state = secrets.token_urlsafe(32)
    fetchone("DELETE FROM meta_oauth_states WHERE created_at < now() - interval '1 day' RETURNING 1")
    fetchone("INSERT INTO meta_oauth_states (state,site_id,return_to) VALUES (%(st)s,%(s)s,%(r)s) RETURNING state",
             {"st": state, "s": site, "r": return_to if return_to in RETURNS else "settings"})
    return state


def consume_state(state: str | None) -> dict | None:
    """Single use: the row is deleted whether or not it is still fresh."""
    if not state:
        return None
    row = fetchone("DELETE FROM meta_oauth_states WHERE state=%(st)s RETURNING site_id, return_to, created_at",
                   {"st": state})
    if not row or datetime.now(UTC) - row["created_at"] > STATE_TTL:
        return None
    return row


def dialog_url(state: str, popup: bool = False) -> str:
    q = {"client_id": config.META_APP_ID, "redirect_uri": config.META_REDIRECT_URI, "state": state,
         "config_id": config.META_CONFIG_ID, "response_type": "code", "override_default_response_type": "true"}
    if popup:
        q["display"] = "popup"  # Facebook's layout for a small window
    return f"https://www.facebook.com/{config.META_GRAPH_VERSION}/dialog/oauth?{urlencode(q)}"


def return_path(site: str, return_to: str, **params) -> str:
    if return_to == "popup":  # web /meta/done posts the result to the opener and closes the window
        return "/meta/done?" + urlencode({"site": site, **params})
    if return_to == "setup":
        q = {"site": site, "step": "meta", **params}
        return "/setup?" + urlencode(q)
    return "/settings?" + urlencode({"site": site, "tab": "meta", **params})


# ---------- token steps ----------
def _expiry(seconds) -> datetime | None:
    try:
        s = int(seconds)
    except (TypeError, ValueError):
        return None
    return datetime.now(UTC) + timedelta(seconds=s) if s > 0 else None


def exchange_code(code: str) -> tuple[str, datetime | None]:
    with Graph() as g:  # no token yet: nothing to prove
        r = g.get("oauth/access_token", {"client_id": config.META_APP_ID, "client_secret": config.META_APP_SECRET,
                                         "redirect_uri": config.META_REDIRECT_URI, "code": code})
    return r["access_token"], _expiry(r.get("expires_in"))


def exchange_long_lived(token: str) -> tuple[str, datetime | None]:
    with Graph(token) as g:
        r = g.get("oauth/access_token", {"grant_type": "fb_exchange_token", "client_id": config.META_APP_ID,
                                         "client_secret": config.META_APP_SECRET, "fb_exchange_token": token})
    return r["access_token"], _expiry(r.get("expires_in"))


def debug_token(token: str) -> dict:
    with Graph(token) as g:
        return g.get("debug_token", {"input_token": token}).get("data") or {}


def finish(site: str, token: str, *, source: str, expires_at: datetime | None, warning: str | None = None) -> None:
    """Read identity and permissions, refuse without ads_read, store the token encrypted."""
    if is_sample(site):
        raise OAuthFailure("sample")
    with Graph(token) as g:
        me = g.get("me", {"fields": "id"})
        perms = g.get("me/permissions").get("data") or []
    if not any(p.get("permission") == "ads_read" and p.get("status") == "granted" for p in perms):
        raise OAuthFailure("no_ads_read")
    store.save_connection(site, token=token, source=source, meta_user_id=me.get("id"), expires_at=expires_at,
                          permissions=perms, warning=warning)


def handle_callback(code: str | None, state: str | None, error: str | None,
                    error_code: str | None = None) -> tuple[str, str]:
    """Returns (site, return_to). Raises OAuthFailure(code) with site info attached when known."""
    row = consume_state(state)
    if not row:
        raise OAuthFailure("state")
    site, ret = row["site_id"], row["return_to"]
    try:
        if is_sample(site):
            raise OAuthFailure("sample")
        if (error_code or "").strip() == "200":  # no app role / ads_read missing from the login configuration
            raise OAuthFailure("permissions")
        if error or not code:
            raise OAuthFailure("denied")
        try:
            short, short_exp = exchange_code(code)
        except MetaError:
            raise OAuthFailure("exchange")
        token, expires, warning = short, short_exp, None
        try:
            token, expires = exchange_long_lived(short)
        except MetaError:
            warning = _warning(short_exp)
        try:
            finish(site, token, source="oauth", expires_at=expires, warning=warning)
        except MetaError:
            raise OAuthFailure("exchange")
    except OAuthFailure as f:
        f.site, f.return_to = site, ret
        raise
    return site, ret


def _warning(expires: datetime | None) -> str:
    when = expires.strftime("%Y-%m-%d %H:%M UTC") if expires else None
    tail = f"{when}'de sona erecek." if when else "bitiş zamanı bilinmiyor."
    return f"Token uzun ömürlü token'a çevrilemedi; {tail}"


def connect_env(site: str) -> None:
    """META_ACCESS_TOKEN: a non-expiring (system user) token is kept; otherwise exchange for a long-lived one.
    If that fails, keep the original, store its expiry and a warning."""
    if is_sample(site):
        raise OAuthFailure("sample")
    raw = config.META_ACCESS_TOKEN
    info: dict = {}
    try:
        info = debug_token(raw)
    except MetaConfigError:
        raise
    except MetaError:
        info = {}
    raw_exp = info.get("expires_at")
    if raw_exp == 0:  # never expires (system user token)
        token, expires, warning = raw, None, None
    else:
        known = datetime.fromtimestamp(raw_exp, UTC) if isinstance(raw_exp, int) and raw_exp > 0 else None
        try:
            token, expires = exchange_long_lived(raw)
            warning = None
        except MetaConfigError:
            raise
        except MetaError:
            token, expires = raw, known
            warning = "Geliştirici token'ı uzun ömürlü token'a çevrilemedi; " + (
                f"{known.strftime('%Y-%m-%d %H:%M UTC')}'de sona erecek." if known else "bitiş zamanı bilinmiyor.")
    finish(site, token, source="env", expires_at=expires, warning=warning)


def fetch_accounts(site: str) -> list[dict]:
    token = store.get_token(site)
    if not token:
        return store.list_accounts(site)
    with Graph(token) as g:
        rows = g.paginate("me/adaccounts", {"fields": "account_id,name,currency,timezone_name,account_status",
                                            "limit": 100})
    store.save_accounts(site, [{"id": r.get("account_id") or str(r.get("id", "")).removeprefix("act_"),
                                "name": r.get("name"), "currency": r.get("currency"),
                                "timezone_name": r.get("timezone_name"),
                                "account_status": r.get("account_status")} for r in rows])
    return store.list_accounts(site)
