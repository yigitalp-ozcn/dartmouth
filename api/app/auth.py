"""Panel access: e-mail/password accounts plus the optional admin password (api.md, "Accounts").

Cookie `pc_session` has two forms:
- account:  "u.{user_id}.{expiry_unix}.{hex HMAC-SHA256(key=signing_key(), msg='postclick-user.{user_id}.{expiry_unix}')}"
- admin:    "{expiry_unix}.{hex HMAC-SHA256(key=PANEL_PASSWORD, msg='postclick-panel.{expiry_unix}')}" (sees every site)
web/proxy.ts verifies the same formats for pages; this module guards /api/* when the API is reached directly too.

Protection is on when AUTH_SECRET or PANEL_PASSWORD is set. With neither (local development only; production refuses
to start, config.check_panel_password) every request is the "open" principal and sees every site, as before
accounts existed. An account session always sees only its own sites (app.tenancy).
"""
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time
from dataclasses import dataclass

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import config
from .collect.routes import RateLimiter, client_ip
from .db import fetchone

COOKIE = "pc_session"
MAX_AGE = 30 * 24 * 3600
OPEN_API = ("/api/auth/", "/api/meta/callback", "/api/leads")
DEV_SECRET = "postclick-dev-only-secret"  # never used in production: startup requires AUTH_SECRET or PANEL_PASSWORD

router = APIRouter(prefix="/api/auth")
# login: per e-mail (and per IP); signup and leads: per IP. One worker, in-process like the /collect limiter.
limiter = RateLimiter(limit=10, window=60)


# ---------- principal ----------
@dataclass(frozen=True)
class Principal:
    kind: str  # open | admin | user
    user_id: int | None = None
    email: str | None = None
    name: str | None = None

    @property
    def sees_all(self) -> bool:
        return self.kind in ("open", "admin")


OPEN = Principal("open")
ADMIN = Principal("admin")


def required() -> bool:
    return bool(config.PANEL_PASSWORD or config.AUTH_SECRET)


def signing_key() -> str:
    return config.AUTH_SECRET or config.PANEL_PASSWORD or DEV_SECRET


# ---------- admin cookie (PANEL_PASSWORD) ----------
def _sig(password: str, exp: int) -> str:
    return hmac.new(password.encode(), f"postclick-panel.{exp}".encode(), hashlib.sha256).hexdigest()


def make_cookie(password: str, now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + MAX_AGE)
    return f"{exp}.{_sig(password, exp)}"


def valid_cookie(value: str | None, password: str, now: float | None = None) -> bool:
    if not value or "." not in value or not password:
        return False
    exp_s, sig = value.split(".", 1)
    if not exp_s.isdigit() or int(exp_s) < (time.time() if now is None else now):
        return False
    return hmac.compare_digest(sig, _sig(password, int(exp_s)))


# ---------- account cookie ----------
def _user_sig(key: str, uid: int, exp: int) -> str:
    return hmac.new(key.encode(), f"postclick-user.{uid}.{exp}".encode(), hashlib.sha256).hexdigest()


def make_user_cookie(uid: int, key: str | None = None, now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + MAX_AGE)
    return f"u.{uid}.{exp}.{_user_sig(key or signing_key(), uid, exp)}"


def user_id_from_cookie(value: str | None, key: str | None = None, now: float | None = None) -> int | None:
    if not value or not value.startswith("u."):
        return None
    parts = value.split(".")
    if len(parts) != 4 or not parts[1].isdigit() or not parts[2].isdigit():
        return None
    uid, exp = int(parts[1]), int(parts[2])
    if exp < (time.time() if now is None else now):
        return None
    return uid if hmac.compare_digest(parts[3], _user_sig(key or signing_key(), uid, exp)) else None


def principal_from_cookie(value: str | None) -> Principal | None:
    """The session behind a cookie value; with protection off and no account cookie: OPEN. None = not signed in."""
    uid = user_id_from_cookie(value)
    if uid is not None:
        u = fetchone("SELECT id, email, name FROM users WHERE id=%(i)s", {"i": uid})
        if u:
            return Principal("user", u["id"], u["email"], u["name"])
    if config.PANEL_PASSWORD and valid_cookie(value, config.PANEL_PASSWORD):
        return ADMIN
    return None if required() else OPEN


def principal(request: Request) -> Principal | None:
    """Set by PanelAuth for /api/* requests; computed from the cookie elsewhere."""
    p = request.scope.get("state", {}).get("principal")
    return p if p is not None else principal_from_cookie(request.cookies.get(COOKIE))


class PanelAuth:
    """ASGI guard for /api/* (except auth, leads and the Meta OAuth callback). Stores the principal in scope state."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/api/"):
            return await self.app(scope, receive, send)
        cookie = None
        for k, v in scope.get("headers", []):
            if k == b"cookie":
                for part in v.decode("latin-1").split(";"):
                    name, _, val = part.strip().partition("=")
                    if name == COOKIE:
                        cookie = val
        p = principal_from_cookie(cookie)
        scope.setdefault("state", {})["principal"] = p
        if p is not None or path.startswith(OPEN_API) or scope.get("method") == "OPTIONS":
            return await self.app(scope, receive, send)
        body = json.dumps({"detail": "Giriş gerekli"}).encode()
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


# ---------- passwords ----------
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${h.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, want = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(want) // 2)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), want)


_DUMMY_HASH = hash_password(secrets.token_hex(8))  # equal work for unknown e-mails


def clean_email(value: str) -> str | None:
    e = (value or "").strip().lower()
    return e if len(e) <= 254 and EMAIL_RE.match(e) else None


def request_ip(request: Request) -> str:
    """The client address; behind the web server's rewrite (a loopback/private peer) the first X-Forwarded-For."""
    ip = client_ip(request)
    try:
        trusted = ipaddress.ip_address(ip).is_private or ipaddress.ip_address(ip).is_loopback
    except ValueError:
        trusted = ip in ("testclient", "unknown")
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd if trusted and fwd else ip


def _secure() -> bool:
    return config.PUBLIC_API_URL.startswith("https://")


def _with_cookie(r: Response, value: str) -> Response:
    r.set_cookie(COOKIE, value, max_age=MAX_AGE, httponly=True, samesite="lax", secure=_secure(), path="/")
    return r


def _too_many() -> JSONResponse:
    return JSONResponse({"detail": "Çok fazla deneme. Biraz sonra tekrar dene."}, status_code=429)


def _user_json(p: Principal) -> dict:
    return {"id": p.user_id, "email": p.email, "name": p.name}


# ---------- endpoints ----------
class LoginIn(BaseModel):
    email: str | None = Field(None, max_length=254)
    password: str = Field(max_length=200)


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


@router.post("/signup", status_code=201)
def signup(body: SignupIn, request: Request):
    if not limiter.allow("signup", request_ip(request)):
        return _too_many()
    email = clean_email(body.email)
    if not email:
        return JSONResponse({"detail": "Geçerli bir e-posta adresi gir."}, status_code=422)
    if len(body.password) < 8:
        return JSONResponse({"detail": "Şifre en az 8 karakter olmalı."}, status_code=422)
    name = body.name.strip()[:120]
    row = fetchone("INSERT INTO users (email, name, password_hash) VALUES (%(e)s, %(n)s, %(h)s) "
                   "ON CONFLICT (email) DO NOTHING RETURNING id",
                   {"e": email, "n": name, "h": hash_password(body.password)})
    if not row:
        return JSONResponse({"detail": "Bu e-posta ile bir hesap var. Giriş yapmayı dene."}, status_code=409)
    r = JSONResponse({"id": row["id"], "email": email, "name": name}, status_code=201)
    return _with_cookie(r, make_user_cookie(row["id"]))


@router.post("/login", status_code=204)
def login(body: LoginIn, request: Request):
    if body.email is not None:  # account login
        email = clean_email(body.email) or ""
        if not limiter.allow("login:" + email, "") or not limiter.allow("login-ip", request_ip(request)):
            return _too_many()
        u = fetchone("SELECT id, password_hash FROM users WHERE email=%(e)s", {"e": email}) if email else None
        ok = check_password(body.password, u["password_hash"] if u else _DUMMY_HASH) and u is not None
        if not ok:
            time.sleep(0.5)
            return JSONResponse({"detail": "E-posta ya da şifre yanlış."}, status_code=401)
        return _with_cookie(Response(status_code=204), make_user_cookie(u["id"]))
    # admin login with the panel password
    if not required():
        return Response(status_code=204)
    if not limiter.allow("login-ip", request_ip(request)):
        return _too_many()
    if not config.PANEL_PASSWORD or not hmac.compare_digest(body.password.encode(), config.PANEL_PASSWORD.encode()):
        time.sleep(0.5)
        return JSONResponse({"detail": "Şifre yanlış."}, status_code=401)
    return _with_cookie(Response(status_code=204), make_cookie(config.PANEL_PASSWORD))


@router.post("/logout", status_code=204)
def logout():
    r = Response(status_code=204)
    r.delete_cookie(COOKIE, path="/")
    return r


@router.get("/status")
def status(request: Request):
    p = principal_from_cookie(request.cookies.get(COOKIE))
    return {"required": required(), "authenticated": p is not None,
            "user": _user_json(p) if p and p.kind == "user" else None, "admin": p is not None and p.sees_all}
