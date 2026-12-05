"""/api/agent/* (findings list/approve/reject live in routes/analytics.py)."""
import json
from datetime import date

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import query as q
from ..db import fetchall, fetchone
from ..query.core import iso
from . import chat as chat_mod, investigate as inv_mod, llm

router = APIRouter()
HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def sse(events):
    for ev in events:
        yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False, default=str)}\n\n"


def _stream(gen):
    return StreamingResponse(sse(gen), media_type="text/event-stream", headers=HEADERS)


def _site(site: str):
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")


class ChatIn(BaseModel):
    site: str
    thread_id: str | None = None
    message: str = Field(min_length=1)
    context: dict = Field(default_factory=dict)


@router.post("/api/agent/chat")
def chat(body: ChatIn):
    _site(body.site)
    return _stream(chat_mod.chat_stream(body.site, body.thread_id, body.message, body.context))


@router.post("/api/agent/investigate")
def investigate(site: str, ad_id: str | None = None, date_from: date | None = Query(None, alias="from"),
                date_to: date | None = Query(None, alias="to")):
    _site(site)
    return _stream(_safe_investigate(site, ad_id, date_from, date_to))


def _safe_investigate(site, ad_id, df, dt):
    yield from inv_mod.investigate(site, ad_id, df, dt)


@router.get("/api/agent/status")
def status():
    return {"llm": llm.available(), "model": llm.model_name()}


@router.get("/api/agent/threads")
def threads(site: str):
    _site(site)
    rows = fetchall("SELECT id,title,created_at FROM agent_threads WHERE site_id=%s ORDER BY created_at DESC LIMIT 50", (site,))
    return [{"id": r["id"], "title": r["title"], "created_at": iso(r["created_at"])} for r in rows]


@router.get("/api/agent/threads/{thread_id}")
def thread(thread_id: str):
    t = fetchone("SELECT id,site_id,title,created_at FROM agent_threads WHERE id=%s", (thread_id,))
    if not t:
        raise HTTPException(404, "thread not found")
    msgs = fetchall("SELECT id,role,content,created_at FROM agent_messages WHERE thread_id=%s ORDER BY id", (thread_id,))
    out = []
    from .tools import get_finding
    for m in msgs:
        c = dict(m["content"])
        if c.get("finding_id"):
            c["finding"] = get_finding(c["finding_id"])
        out.append({"id": m["id"], "role": m["role"], "content": c, "created_at": iso(m["created_at"])})
    return {"id": t["id"], "site": t["site_id"], "title": t["title"], "created_at": iso(t["created_at"]), "messages": out}
