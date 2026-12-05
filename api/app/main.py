"""App entry. Each module exposes `router` (APIRouter); registered here only.
Modules missing a router are skipped so parallel work never breaks startup."""
import importlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import WEB_ORIGINS
from .db import init_schema

log = logging.getLogger("app")
app = FastAPI(title="Postclick API")
app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS + ["*"], allow_methods=["*"],
                   allow_headers=["*"])

ROUTER_MODULES = [
    "app.collect.routes",   # /t.js, /collect, /record, /store/*
    "app.routes.sites",     # /api/sites*
    "app.routes.analytics", # /api/overview, /api/ads*, /api/funnel, /api/sessions*, /api/compare, /api/query, /api/events, /api/goals, /api/saved_reports
    "app.heatmap.routes",   # /api/heatmap/*
    "app.meta.routes",      # /api/meta/*, /api/ads/link-check
    "app.agent.routes",     # /api/findings*, /api/agent/*
]

for name in ROUTER_MODULES:
    try:
        mod = importlib.import_module(name)
        app.include_router(mod.router)
    except ModuleNotFoundError as e:
        if e.name != name:
            raise
        log.warning("router %s not present yet", name)


@app.on_event("startup")
def _startup() -> None:
    init_schema()
    try:
        from .meta.scheduler import start as start_scheduler  # optional
        start_scheduler()
    except ModuleNotFoundError:
        pass


@app.get("/health")
def health():
    return {"ok": True}
