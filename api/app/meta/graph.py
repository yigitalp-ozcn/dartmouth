"""Minimal Graph API client (GET only: this integration never writes to Meta).

- The token travels in the Authorization header, never in the URL, so no URL that may be logged carries it.
- Every request made with a token carries appsecret_proof = HMAC-SHA256(META_APP_SECRET, token).
- Rate limits and transient errors are retried with exponential backoff, at most MAX_ATTEMPTS attempts.
"""
import hashlib
import hmac
import json
import logging
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from .. import config

log = logging.getLogger("postclick.meta")
# httpx logs every request URL at INFO; OAuth exchanges carry client_secret/code in the query. Keep it quiet.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)

MAX_ATTEMPTS = 3
MAX_WAIT_S = 60
RETRY_CODES = {4, 17, 32, 613, 80004}  # app/user/ads-management rate limits
TOKEN_CODES = {190, 102, 463, 467}
PERMISSION_CODES = {10, 200, 294}
_SECRET_PARAMS = {"access_token", "appsecret_proof", "client_secret", "fb_exchange_token", "code", "input_token"}


class MetaError(Exception):
    """A Graph failure with a Turkish, user-facing message. Never contains the token."""

    def __init__(self, message: str, code: int | None = None, subcode: int | None = None,
                 status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.message, self.code, self.subcode, self.status, self.retryable = message, code, subcode, status, retryable


class MetaConfigError(MetaError):
    pass


def appsecret_proof(token: str) -> str:
    if not config.META_APP_SECRET:
        raise MetaConfigError("META_APP_SECRET tanımlı değil; Meta'ya istek gönderilemez.")
    return hmac.new(config.META_APP_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()


def _tr_message(code: int | None, status: int, retryable: bool) -> str:
    if code in TOKEN_CODES:
        return "Meta oturumunun süresi doldu ya da geçersiz. Meta hesabını yeniden bağlayın."
    if code in PERMISSION_CODES:
        return "Meta bu veriye erişim izni vermedi. Bağlantıda ads_read izninin verildiğinden emin olun."
    if code in RETRY_CODES:
        return "Meta istek sınırına ulaşıldı. Bir süre sonra otomatik olarak tekrar denenecek."
    if retryable or status >= 500:
        return "Meta geçici olarak yanıt vermiyor. Daha sonra tekrar denenecek."
    return f"Meta isteği reddetti (hata kodu {code if code is not None else status})."


def _usage_wait(resp: httpx.Response) -> float:
    """Seconds Meta asks us to wait, from x-business-use-case-usage (minutes per business), capped."""
    raw = resp.headers.get("x-business-use-case-usage")
    if not raw:
        return 0.0
    try:
        data = json.loads(raw)
        minutes = max((int(e.get("estimated_time_to_regain_access") or 0)
                       for entries in data.values() for e in entries), default=0)
    except (ValueError, AttributeError, TypeError):
        return 0.0
    return float(min(minutes * 60, MAX_WAIT_S))


def _strip_secrets(url: str) -> str:
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in _SECRET_PARAMS]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), ""))


class Graph:
    def __init__(self, token: str | None = None, *, transport: httpx.BaseTransport | None = None,
                 sleep=None):
        self.token = token
        self.sleep = sleep or (lambda s: time.sleep(s))
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._proof = appsecret_proof(token) if token else None
        self.base = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/"
        self.client = httpx.Client(transport=transport or _default_transport(), timeout=30.0, headers=headers)

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ---- requests ----
    def get(self, path: str, params: dict | None = None) -> dict:
        return self._request(self.base + path.lstrip("/"), dict(params or {}))

    def get_url(self, url: str) -> dict:
        """Follow an absolute paging URL from Meta; secrets in it are dropped and re-supplied by us."""
        return self._request(_strip_secrets(url), {})

    def paginate(self, path: str, params: dict | None = None) -> list[dict]:
        page = self.get(path, params)
        out = list(page.get("data") or [])
        seen = set()
        while (nxt := (page.get("paging") or {}).get("next")) and nxt not in seen:
            seen.add(nxt)
            page = self.get_url(nxt)
            out.extend(page.get("data") or [])
        return out

    def _request(self, url: str, params: dict) -> dict:
        # httpx replaces (not merges) a URL's query when params are given: fold it into params first.
        parts = urlsplit(url)
        if parts.query:
            params = {**dict(parse_qsl(parts.query, keep_blank_values=True)), **params}
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        if self._proof:
            params["appsecret_proof"] = self._proof
        last: MetaError | None = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                resp = self.client.get(url, params=params)
            except httpx.HTTPError as e:
                last = MetaError("Meta'ya bağlanılamadı. Daha sonra tekrar denenecek.", retryable=True)
                log.warning("meta request failed: %s (attempt %d)", type(e).__name__, attempt + 1)
                wait = 0.0
            else:
                if resp.status_code < 400:
                    try:
                        return resp.json()
                    except ValueError:
                        raise MetaError("Meta'dan anlaşılamayan bir yanıt geldi.", status=resp.status_code)
                last, wait = self._error(resp), _usage_wait(resp)
                log.warning("meta error code=%s subcode=%s status=%s (attempt %d)",
                            last.code, last.subcode, last.status, attempt + 1)
            if not last.retryable or attempt == MAX_ATTEMPTS - 1:
                break
            self.sleep(max(wait, 2.0 ** attempt))
        raise last

    @staticmethod
    def _error(resp: httpx.Response) -> MetaError:
        try:
            err = resp.json().get("error") or {}
        except ValueError:
            err = {}
        code, sub = err.get("code"), err.get("error_subcode")
        retryable = code in RETRY_CODES or bool(err.get("is_transient")) or resp.status_code >= 500
        return MetaError(_tr_message(code, resp.status_code, retryable), code, sub, resp.status_code, retryable)


# Tests replace this to route every client (including ones built deep inside a sync) to a MockTransport.
_transport_override: httpx.BaseTransport | None = None


def _default_transport():
    return _transport_override
