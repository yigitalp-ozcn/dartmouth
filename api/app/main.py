"""Postclick ingestion and analytics API."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .collect.routes import router as collect_router
from .config import WEB_ORIGINS
from .db import init_schema
from .heatmap.routes import router as heatmap_router
from .routes.analytics import router as analytics_router
from .routes.sites import router as sites_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_schema()
    yield


app = FastAPI(title="Postclick API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS + ["*"], allow_methods=["*"],
                   allow_headers=["*"])
app.include_router(collect_router)
app.include_router(sites_router)
app.include_router(analytics_router)
app.include_router(heatmap_router)


@app.get("/health")
def health():
    return {"ok": True}
