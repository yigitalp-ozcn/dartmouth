"""Optional single-password panel access (PANEL_PASSWORD). Empty password = protection off.

Cookie `pc_session` = "{expiry_unix}.{hex HMAC-SHA256(key=PANEL_PASSWORD, msg='postclick-panel.{expiry_unix}')}".
web/proxy.ts verifies the same format for pages; this module guards /api/* when the API is reached directly too.
"""
import hashlib
import hmac
import json
import time

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config

COOKIE = "pc_session"
MAX_AGE = 30 * 24 * 3600
OPEN_API = ("/api/auth/", "/api/meta/callback")

router = APIRouter(prefix="/api/auth")


def _sig(password: str, exp: int) -> str:
    return hmac.new(password.encode(), f"postclick-panel.{exp}".encode(), hashlib.sha256).hexdigest()


def make_cookie(password: str, now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + MAX_AGE)
    return f"{exp}.{_sig(password, exp)}"


def valid_cookie(value: str | None, password: str, now: float | None = None) -> bool:
    if not value or "." not in value:
        return False
    exp_s, sig = value.split(".", 1)
    if not exp_s.isdigit() or int(exp_s) < (time.time() if now is None else now):
        return False
    return hmac.compare_digest(sig, _sig(password, int(exp_s)))


def required() -> bool:
    return bool(config.PANEL_PASSWORD)


class PanelAuth:
    """ASGI guard for /api/* (except login/logout/status and the Meta OAuth callback)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (scope["type"] != "http" or not required() or not path.startswith("/api/")
                or path.startswith(OPEN_API) or path == "/api/meta/callback" or scope.get("method") == "OPTIONS"):
            return await self.app(scope, receive, send)
        cookie = None
        for k, v in scope.get("headers", []):
            if k == b"cookie":
                for part in v.decode("latin-1").split(";"):
                    name, _, val = part.strip().partition("=")
                    if name == COOKIE:
                        cookie = val
        if valid_cookie(cookie, config.PANEL_PASSWORD):
            return await self.app(scope, receive, send)
        body = json.dumps({"detail": "Giriş gerekli"}).encode()
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class LoginIn(BaseModel):
    password: str


def _secure() -> bool:
    return config.PUBLIC_API_URL.startswith("https://")


@router.post("/login", status_code=204)
def login(body: LoginIn):
    if not required():
        return Response(status_code=204)
    if not hmac.compare_digest(body.password.encode(), config.PANEL_PASSWORD.encode()):
        time.sleep(0.5)
        return JSONResponse({"detail": "Şifre yanlış."}, status_code=401)
    r = Response(status_code=204)
    r.set_cookie(COOKIE, make_cookie(config.PANEL_PASSWORD), max_age=MAX_AGE, httponly=True, samesite="lax",
                 secure=_secure(), path="/")
    return r


@router.post("/logout", status_code=204)
def logout():
    r = Response(status_code=204)
    r.delete_cookie(COOKIE, path="/")
    return r


@router.get("/status")
def status(request: Request):
    if not required():
        return {"required": False, "authenticated": True}
    return {"required": True, "authenticated": valid_cookie(request.cookies.get(COOKIE), config.PANEL_PASSWORD)}
