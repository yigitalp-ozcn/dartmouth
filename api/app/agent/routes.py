"""/api/agent/* and /api/findings* (the agent's output; approve/reject from the panel)."""
import json
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .. import query as q
from ..db import fetchall, fetchone
from ..query.core import iso
from ..meta import store as meta_store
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


PAGES = ("overview", "campaigns", "compare", "funnel", "sessions", "reports", "heatmap", "events", "settings", "agent", "journeys", "paths", "errors")


def _no_numbers(value, path: str = "view"):
    """The context describes the screen, never its numbers (agent.md, "Screen context")."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, (int, float)):
        raise ValueError(f"{path}: bağlam sayı taşıyamaz")
    if isinstance(value, dict):
        for k, v in value.items():
            _no_numbers(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _no_numbers(v, f"{path}[{i}]")
    else:
        raise ValueError(f"{path}: desteklenmeyen değer")


class CtxFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ad_id: str | None = None
    device: str | None = None
    source: str | None = None
    browser: str | None = None
    utm_campaign: str | None = None
    goal: int | None = None          # a goal id, the only number allowed
    missing: list[str] = Field(default_factory=list)

    @field_validator("missing")
    @classmethod
    def _missing(cls, v):
        bad = set(v) - {"ad_id", "utm_campaign", "source", "browser"}
        if bad:
            raise ValueError(f"unknown missing dimension {sorted(bad)}")
        return v


class AgentContext(BaseModel):
    """What the user is looking at (api.md): filters and a screen description, no numbers."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    page: str | None = None
    date_from: date | None = Field(None, alias="from")
    date_to: date | None = Field(None, alias="to")
    filters: CtxFilters = Field(default_factory=CtxFilters)
    view: dict[str, Any] = Field(default_factory=dict)
    ad_id: str | None = None        # legacy top-level field, read as filters.ad_id

    @field_validator("page")
    @classmethod
    def _page(cls, v):
        if v is not None and v not in PAGES:
            raise ValueError(f"unknown page {v}")
        return v

    @field_validator("view")
    @classmethod
    def _view(cls, v):
        _no_numbers(v)
        return v

    @model_validator(mode="after")
    def _range(self):
        if q.range_too_long(self.date_from, self.date_to):
            raise ValueError(f"date range longer than {q.MAX_RANGE_DAYS} days")
        return self

    @model_validator(mode="after")
    def _legacy(self):
        if self.ad_id and not self.filters.ad_id:
            self.filters.ad_id = self.ad_id
        self.ad_id = None
        return self

    def plain(self) -> dict:
        """The dict the agent reads: {page, from, to, filters, view} with ISO dates and only set filters."""
        return {"page": self.page, "from": self.date_from and str(self.date_from),
                "to": self.date_to and str(self.date_to),
                "filters": {k: v for k, v in self.filters.model_dump().items() if v not in (None, [], "")},
                "view": self.view}


class ChatIn(BaseModel):
    site: str
    thread_id: str | None = None
    message: str = Field(min_length=1)
    context: AgentContext = Field(default_factory=AgentContext)


def _check_range(date_from, date_to):
    if q.range_too_long(date_from, date_to):
        raise HTTPException(422, f"date range longer than {q.MAX_RANGE_DAYS} days")


@router.post("/api/agent/chat")
def chat(body: ChatIn):
    _site(body.site)
    return _stream(chat_mod.chat_stream(body.site, body.thread_id, body.message, body.context.plain()))


@router.post("/api/agent/investigate")
def investigate(site: str, ad_id: str | None = None, date_from: date | None = Query(None, alias="from"),
                date_to: date | None = Query(None, alias="to")):
    """The panel's "Bu reklamı incele": a chat turn with a fixed instruction for the free agent."""
    _site(site)
    _check_range(date_from, date_to)
    name = T.ad_names(site).get(ad_id, ad_id) if ad_id else None
    msg = (f"“{name}” reklamını incele: neden satmadığını bul ve kanıtla." if name
           else "En çok para kaybettiren reklamı incele: neden satmadığını bul ve kanıtla.")
    ctx = {"page": "agent", "from": date_from and str(date_from), "to": date_to and str(date_to),
           "filters": {"ad_id": ad_id} if ad_id else {}, "view": {}}
    return _stream(chat_mod.chat_stream(site, None, msg, ctx))


@router.get("/api/agent/status")
def status(site: str | None = None, date_from: date | None = Query(None, alias="from"),
           date_to: date | None = Query(None, alias="to")):
    """mode: llm | off (no LLM_API_KEY). ready: at least one ad with loss_status=ok, i.e. something the
    investigation can work on; reason is the sentence the agent says otherwise."""
    on = M.configured()
    out = {"llm": on, "model": M.model_name(), "mode": "llm" if on else "off",
           "redaction": True}  # visitor data is masked before the model (agent.md, "Privacy")
    if site:
        _site(site)
        _check_range(date_from, date_to)
        out.update(_readiness(site, date_from, date_to))
    return out


def _readiness(site, date_from=None, date_to=None):
    meta = meta_store.status(site)
    if not meta["connected"]:
        code, reason = "not_connected", "Meta hesabı bağlı değil."
    elif not meta["account"]:
        code, reason = "account_not_selected", "Reklam hesabı seçilmedi"
    else:
        rows, _ = T.ad_table(T.base_filters(site, date_from, date_to))
        if any(r["loss_status"] == "ok" for r in rows):
            return {"ready": True, "reason": None, "reason_code": None}
        # no_data: nothing to judge yet (never synced, or no ad has spend or sessions in the period).
        # insufficient_data: data exists but no ad reaches LOW_DATA_MIN sessions with spend (metrics.md).
        has_data = any((r.get("spend") or 0) > 0 or (r.get("sessions") or 0) > 0 for r in rows)
        if meta["last_sync_at"] is None and not has_data:
            code, reason = "no_data", "Meta verisi henüz senkronize edilmedi."
        elif not has_data:
            code, reason = "no_data", "Seçili dönemde harcaması ya da oturumu olan reklam yok."
        else:
            code, reason = "insufficient_data", T.NO_DATA
    return {"ready": False, "reason": reason, "reason_code": code}


@router.get("/api/agent/suggestions")
def suggestions(site: str, date_from: date | None = Query(None, alias="from"),
                date_to: date | None = Query(None, alias="to"), page: str | None = None,
                path: str | None = Query(None, max_length=2048)):
    """Names from the site's own data for the panel's suggested questions (api.md): never a sample ad name
    on a site that does not have that ad."""
    _site(site)
    _check_range(date_from, date_to)
    screen = page or "overview"
    if screen not in PAGES:
        raise HTTPException(422, "unknown page")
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
    selected_path = path if path and path.startswith("/") else (pages[0]["path"] if pages else "/")
    questions = {
        "overview": ["Hangi kaynaktan gelenler hedefe ulaşıyor?", "Ziyaretçiler en çok hangi adımda çıkıyor?"],
        "campaigns": ["Hangi trafik kaynağı en çok hedef getiriyor?", "Trafik kaynakları arasında dönüşüm farkı var mı?"],
        "compare": ["Hangi kaynak mobilde kötü?", "Masaüstü ile mobil farkı nereden geliyor?"],
        "funnel": ["Mobilde en çok nerede kaybediyoruz?", "Ziyaretçiler en çok hangi adımda çıkıyor?"],
        "sessions": ["Öfkeli tıklama olan oturumlarda ortak ne var?", "Hedefe ulaşmayan oturumlar nerede bitiyor?"],
        "reports": ["Hangi kaynakta hedefe ulaşan oturum daha fazla?", "Hedef dönüşümleri önceki döneme göre nasıl değişti?"],
        "journeys": ["İlk temas hangi kaynaklardan geliyor?", "Dönüşümden önceki son temas hangi kaynaklardan geliyor?"],
        "paths": ["Ziyaretçiler en çok hangi sayfadan çıkıyor?", "Hedeften önce en çok hangi sayfalar görülüyor?"],
        "errors": ["Hangi hata en çok oturumu etkiliyor?", "Hatalar hangi reklamdan gelenleri daha çok etkiliyor?"],
        "heatmap": [f"{selected_path} sayfasında insanlar nereye tıklıyor?", f"{selected_path} sayfasının ne kadarı görülüyor?"],
        "events": ["En çok hangi olaylar gerçekleşiyor?", "Hedef olayları hangi sayfalarda gerçekleşiyor?"],
        "settings": [],
        "agent": ["Hangi kaynaktan gelenler hedefe ulaşıyor?", "Ziyaretçiler en çok hangi adımda çıkıyor?"],
    }[screen]
    if screen in ("overview", "campaigns", "agent") and _readiness(site, date_from, date_to)["ready"]:
        questions = ["En çok para kaybettiren reklam hangisi?", "Sitede satışı en çok engelleyen sorun ne?"]
    return {"ad": ad, "page": selected_path if path else (pages[0]["path"] if pages else None),
            "goal": goal["name"] if goal else None, "questions": questions}


@router.get("/api/findings")
def findings(site: str, status: str | None = None, ad_id: str | None = None):
    _site(site)
    return q.findings(site, status, ad_id)


@router.post("/api/findings/{fid}/approve")
def approve(fid: int, site: str):
    r = q.set_finding_status(fid, "approved", site)  # another site's finding is 404, like a missing one
    if r is None:
        raise HTTPException(404, "finding not found")
    return r


@router.post("/api/findings/{fid}/reject")
def reject(fid: int, site: str):
    r = q.set_finding_status(fid, "rejected", site)
    if r is None:
        raise HTTPException(404, "finding not found")
    return r


@router.get("/api/agent/threads")
def threads(site: str):
    _site(site)
    rows = fetchall("SELECT id,title,created_at FROM agent_threads WHERE site_id=%s ORDER BY created_at DESC LIMIT 50", (site,))
    return [{"id": r["id"], "title": r["title"], "created_at": iso(r["created_at"])} for r in rows]


@router.get("/api/agent/threads/{thread_id}")
def thread(thread_id: str, site: str):
    t = fetchone("SELECT id,site_id,title,created_at FROM agent_threads WHERE id=%s AND site_id=%s", (thread_id, site))
    if not t:
        raise HTTPException(404, "thread not found")
    msgs = fetchall("SELECT id,role,content,created_at FROM agent_messages WHERE thread_id=%s ORDER BY id", (thread_id,))
    out = []
    from .tools import get_finding
    for m in msgs:
        c = dict(m["content"])
        if c.get("finding_id"):
            c["finding"] = get_finding(c["finding_id"], site)
        out.append({"id": m["id"], "role": m["role"], "content": c, "created_at": iso(m["created_at"])})
    return {"id": t["id"], "site": t["site_id"], "title": t["title"], "created_at": iso(t["created_at"]), "messages": out}


# ---------------------------------------------------------------- session summary (metrics.md, "Session summary")
@router.get("/api/sessions/{sid}/summary")
def get_session_summary(sid: str, site: str = Query(...)):
    from . import summary as S
    _site(site)
    try:
        return {"available": M.configured(), "summary": S.cached(sid, site)}
    except LookupError:
        raise HTTPException(404, "session not found")


@router.post("/api/sessions/{sid}/summary")
def post_session_summary(sid: str, site: str = Query(...)):
    from . import summary as S
    _site(site)
    try:
        return {"summary": S.summarize(sid, site)}
    except LookupError:
        raise HTTPException(404, "session not found")
    except S.AgentOff:
        raise HTTPException(409, "agent_off")
