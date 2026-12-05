"""/api/agent/* and /api/findings* (the agent's output; approve/reject from the panel)."""
import json
from datetime import date

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import query as q
from ..db import fetchall, fetchone
from ..query.core import iso
from . import chat as chat_mod, model as M, tools as T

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
    """The panel's "Bu reklamı incele": a chat turn with a fixed instruction for the free agent."""
    _site(site)
    name = T.ad_names(site).get(ad_id, ad_id) if ad_id else None
    msg = (f"“{name}” reklamını incele: neden satmadığını bul ve kanıtla." if name
           else "En çok para kaybettiren reklamı incele: neden satmadığını bul ve kanıtla.")
    ctx = {"ad_id": ad_id, "from": date_from and str(date_from), "to": date_to and str(date_to), "page": "agent"}
    return _stream(chat_mod.chat_stream(site, None, msg, ctx))


@router.get("/api/agent/status")
def status(site: str | None = None, date_from: date | None = Query(None, alias="from"),
           date_to: date | None = Query(None, alias="to")):
    """mode: llm | off (no LLM_API_KEY). ready: at least one ad with loss_status=ok, i.e. something the
    investigation can work on; reason is the sentence the agent says otherwise."""
    on = M.configured()
    out = {"llm": on, "model": M.model_name(), "mode": "llm" if on else "off"}
    if site:
        _site(site)
        rows, _ = T.ad_table(T.base_filters(site, date_from, date_to))
        ready = any(r["loss_status"] == "ok" for r in rows)
        out.update(ready=ready, reason=None if ready else T.NO_DATA)
    return out


@router.get("/api/agent/suggestions")
def suggestions(site: str, date_from: date | None = Query(None, alias="from"),
                date_to: date | None = Query(None, alias="to")):
    """Names from the site's own data for the panel's suggested questions (api.md): never a sample ad name
    on a site that does not have that ad."""
    _site(site)
    f = q.Filters(site=site, date_from=date_from, date_to=date_to).resolved()
    ads = [a for c in q.meta_campaigns(f)["campaigns"] for s in c["adsets"] for a in s["ads"]]
    ad = None
    for key in ("lost_money", "spend", "sessions"):
        best = max((a for a in ads if (a.get(key) or 0) > 0), key=lambda a: a[key], default=None)
        if best:
            ad = {"id": best["id"], "name": best["name"] or best["id"]}
            break
    if ad is None:  # no Meta data: the most visited ad_id seen on the site
        row = next((r for r in q.campaigns(f, "ad_id")["rows"] if r["key"]), None)
        if row:
            ad = {"id": row["key"], "name": T.ad_names(site).get(row["key"]) or row["key"]}
    pages = q.heatmap_pages(f)
    goal = q.primary_goal(site)
    return {"ad": ad, "page": pages[0]["path"] if pages else None, "goal": goal["name"] if goal else None}


@router.get("/api/findings")
def findings(site: str, status: str | None = None, ad_id: str | None = None):
    _site(site)
    return q.findings(site, status, ad_id)


@router.post("/api/findings/{fid}/approve")
def approve(fid: int):
    r = q.set_finding_status(fid, "approved")
    if r is None:
        raise HTTPException(404, "finding not found")
    return r


@router.post("/api/findings/{fid}/reject")
def reject(fid: int):
    r = q.set_finding_status(fid, "rejected")
    if r is None:
        raise HTTPException(404, "finding not found")
    return r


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
