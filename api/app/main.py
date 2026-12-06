"""Postclick ingestion and analytics API."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agent.routes import router as agent_router
from .auth import PanelAuth, router as auth_router
from .collect.routes import router as collect_router
from . import config
from .config import WEB_ORIGINS
from .db import init_schema
from .heatmap.routes import router as heatmap_router
from .meta import scheduler as meta_scheduler
from .maintenance import alerts as alerts_job, capi as capi_job, frustration as frustration_job, quality as quality_job, retention
from .meta.routes import router as meta_router
from .query.admin import ensure_demo_site
from .routes.analytics import router as analytics_router
from .routes.leads import router as leads_router
from .routes.sites import router as sites_router
from .tenancy import require_site_access


OPEN_CORS_PATHS = {"/collect", "/record", "/t.js", "/t-config"}


class OpenCollectCORS:
    """The tracker runs on third-party sites: collection endpoints answer any origin (ACAO: *, no credentials).
    Every other path is left to CORSMiddleware (WEB_ORIGINS only)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] not in OPEN_CORS_PATHS:
            return await self.app(scope, receive, send)
        if scope["method"] == "OPTIONS":
            req_headers = dict(scope["headers"]).get(b"access-control-request-headers", b"content-type")
            await send({"type": "http.response.start", "status": 204, "headers": [
                (b"access-control-allow-origin", b"*"),
                (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
                (b"access-control-allow-headers", req_headers),
                (b"access-control-max-age", b"86400")]})
            return await send({"type": "http.response.body", "body": b""})

        async def send_cors(message):
            if message["type"] == "http.response.start":
                hs = [h for h in message.get("headers", []) if h[0].lower() != b"access-control-allow-origin"]
                hs.append((b"access-control-allow-origin", b"*"))
                message = {**message, "headers": hs}
            await send(message)

        await self.app(scope, receive, send_cors)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.check_panel_password()  # production without AUTH_SECRET or PANEL_PASSWORD must not start
    init_schema()
    if config.ENABLE_DEMO_SITE:
        ensure_demo_site()
    tasks = [t for t in (meta_scheduler.start(), retention.start(), frustration_job.start(), alerts_job.start(),
             quality_job.start(), capi_job.start()) if t]
    yield
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


# require_site_access: an account session reaches only its own (and sample) sites, on every route (app.tenancy)
app = FastAPI(title="Postclick API", lifespan=lifespan, dependencies=[Depends(require_site_access)])
app.add_middleware(PanelAuth)  # inside CORS, so a 401 still carries CORS headers
app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(OpenCollectCORS)  # added last = outermost: wins over CORSMiddleware for collection paths
app.include_router(collect_router)
app.include_router(sites_router)
app.include_router(analytics_router)
app.include_router(heatmap_router)
app.include_router(meta_router)
app.include_router(agent_router)
app.include_router(auth_router)
app.include_router(leads_router)


@app.get("/health")
def health():
    return {"status": "ok", "commit": config.COMMIT}
