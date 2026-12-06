"""Chat entry: persists threads + messages and streams the LangChain agent's events (agent.py)."""
import json
import uuid

from ..db import conn, fetchall, fetchone
from . import agent


def ensure_thread(site: str, thread_id: str | None, first_message: str) -> str:
    if thread_id and fetchone("SELECT id FROM agent_threads WHERE id=%s AND site_id=%s", (thread_id, site)):
        return thread_id
    tid = uuid.uuid4().hex[:16]
    title = " ".join(first_message.split())[:60] or "Yeni sohbet"
    with conn() as c:
        c.execute("INSERT INTO agent_threads (id,site_id,title) VALUES (%s,%s,%s)", (tid, site, title))
    return tid


def add_message(thread_id: str, role: str, content: dict) -> None:
    with conn() as c:
        c.execute("INSERT INTO agent_messages (thread_id,role,content) VALUES (%s,%s,%s::jsonb)",
                  (thread_id, role, json.dumps(content, ensure_ascii=False, default=str)))


def history(thread_id: str, limit: int = 8) -> list[dict]:
    """Last `limit` user/assistant turns (text only) as conversation memory."""
    rows = fetchall("SELECT role, content FROM agent_messages WHERE thread_id=%s AND role IN ('user','assistant') "
                    "ORDER BY id DESC LIMIT %s", (thread_id, limit * 2))
    out = [{"role": r["role"], "content": r["content"]["text"]} for r in reversed(rows) if r["content"].get("text")]
    return out[-limit * 2:]


def chat_stream(site: str, thread_id: str | None, message: str, context: dict | None = None):
    context = context or {}
    tid = ensure_thread(site, thread_id, message)
    yield {"event": "thread", "data": {"thread_id": tid}}
    hist = history(tid)
    add_message(tid, "user", {"text": message, "context": context})
    text_parts, fids, end = [], [], {}
    try:
        for ev in agent.run(site, message, context, hist):
            if ev["event"] == "text":
                text_parts.append(ev["data"]["delta"])
            elif ev["event"] == "finding":
                fids.append(ev["data"]["id"])
            elif ev["event"] == "done":
                end = {k: v for k, v in (ev.get("data") or {}).items() if k in ("mode", "error", "status", "limited")}
                continue
            yield ev
    except Exception as e:  # noqa: BLE001 - the stream must always end cleanly
        msg = f"Bir hata oluştu ({type(e).__name__}); lütfen tekrar dene."
        text_parts.append(msg)
        yield {"event": "text", "data": {"delta": msg}}
    if text_parts:
        add_message(tid, "assistant", {"text": "".join(text_parts)})
    for fid in dict.fromkeys(fids):
        add_message(tid, "assistant", {"finding_id": fid})
    yield {"event": "done", "data": {**end, "thread_id": tid}}   # mode / error / limited from the agent run
