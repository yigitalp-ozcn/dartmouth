"""Session summary (contracts/metrics.md, "Session summary"): the model reads the masked Turkish timeline and a few facts,
writes 3-4 sentences; the number guard checks them against that input; model / corrected summaries are cached."""
import hashlib
from datetime import datetime, timezone


from .. import query as q
from ..db import conn, fetchone
from ..query.frustration import breakdown
from . import model as M, prompts, tools as T
from .redact import redact_text

MAX_LINES = 60
DEVICE = {"mobile": "mobil", "desktop": "masaüstü", "tablet": "tablet"}
SIGNAL = {"rage_click": "öfkeli tıklama", "dead_click": "ölü tıklama", "js_error": "JavaScript hatası",
          "api_error": "API hatası", "slow_load": "yavaş yükleme", "button_retry": "butona tekrar tıklama",
          "field_retry": "alana tekrar tıklama", "page_loop": "sayfa döngüsü", "quick_skim": "hızlı tüketim",
          "low_activity": "düşük etkinlik"}


class AgentOff(Exception):
    pass


def _input(d: dict, step_names: dict) -> tuple[str, dict]:
    """The masked text the model reads, and the facts the template uses."""
    lines = d["timeline_text"].splitlines()
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES - 1] + ["... (devamı kısaltıldı)"]
    sig = breakdown((d.get("frustration_signals") or {}))
    facts = {"device": DEVICE.get(d["device"], d["device"] or "bilinmeyen"), "duration_s": int(d["duration_s"] or 0),
             "goal_reached": bool(d["goal_reached"]), "furthest": step_names.get(d["furthest_step"], d["furthest_step"]),
             "source": d.get("source") or "", "signals": [(SIGNAL.get(x["kind"], x["kind"]), x["count"]) for x in sig]}
    head = [f"Cihaz: {facts['device']}", f"Kaynak: {facts['source'] or 'bilinmiyor'}", f"Süre: {facts['duration_s']} saniye",
            f"En uzak huni adımı: {facts['furthest']}", f"Hedefe ulaştı: {'evet' if facts['goal_reached'] else 'hayır'}"]
    if facts["signals"]:
        head.append("Zorlanma sinyalleri: " + ", ".join(f"{n} × {k}" for k, n in facts["signals"]))
    return redact_text("\n".join(head) + "\n\nZaman çizelgesi:\n" + "\n".join(lines)), facts


def template(facts: dict) -> str:
    out = [f"Ziyaretçi {facts['device']} cihazdan geldi ve {facts['duration_s']} saniye kaldı; en uzak adım {facts['furthest']}."]
    if facts["signals"]:
        out.append("Oturumda " + ", ".join(f"{n} {k}" for k, n in facts["signals"]) + " görüldü.")
    out.append("Hedefe ulaştı." if facts["goal_reached"] else "Hedefe ulaşmadı.")
    return " ".join(out)


def _detail(session_id: str, site: str) -> dict | None:
    return q.session_detail(session_id, site)


def _step_names(site: str) -> dict:
    return {st["key"]: st["name"] for st in q.core.get_steps(site)}


def cached(session_id: str, site: str) -> dict | None:
    """The cached summary when it was made from the session's current input; None otherwise (or for another site)."""
    d = _detail(session_id, site)
    if not d:
        raise LookupError(session_id)
    text, _ = _input(d, _step_names(site))
    r = fetchone("SELECT text, source, created_at FROM session_summaries WHERE session_id=%s AND site_id=%s AND input_hash=%s",
                 (session_id, site, _hash(text)))
    return _out(r) if r else None


def _hash(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _out(r: dict) -> dict:
    ca = r["created_at"]
    return {"text": r["text"], "source": r["source"], "created_at": ca.isoformat() if hasattr(ca, "isoformat") else ca}


def summarize(session_id: str, site: str, model=None) -> dict:
    """Cached summary for the same input, else a new one (model -> one correction -> template). Raises LookupError for an
    unknown / other site's session and AgentOff while the agent is off."""
    d = _detail(session_id, site)
    if not d:
        raise LookupError(session_id)
    if model is None and not M.configured():
        raise AgentOff()
    text, facts = _input(d, _step_names(site))
    h = _hash(text)
    r = fetchone("SELECT text, source, created_at FROM session_summaries WHERE session_id=%s AND site_id=%s AND input_hash=%s",
                 (session_id, site, h))
    if r:
        return _out(r)
    allowed = T.digits(text) | T.allowed_numbers(range(0, 11))
    llm = model or M.build_model()
    msgs = [{"role": "system", "content": prompts.SUMMARY_SYSTEM}, {"role": "user", "content": text}]
    out, source = "", "model"
    try:
        out = _content(llm.invoke(msgs))
        bad = T.unverified_numbers(out, allowed)
        if out and bad:
            source = "corrected"
            out = _content(llm.invoke(msgs + [{"role": "assistant", "content": out},
                                              {"role": "user", "content": prompts.summary_correction(bad)}]))
            if T.unverified_numbers(out, allowed):
                out = ""
    except Exception:  # noqa: BLE001 - provider errors fall back to the template
        out = ""
    now = datetime.now(timezone.utc)
    if not out:
        return {"text": template(facts), "source": "template", "created_at": now.isoformat()}
    with conn() as c:
        c.execute("INSERT INTO session_summaries (session_id, site_id, text, source, model, input_hash, created_at) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (session_id) DO UPDATE SET text=EXCLUDED.text, "
                  "source=EXCLUDED.source, model=EXCLUDED.model, input_hash=EXCLUDED.input_hash, created_at=EXCLUDED.created_at",
                  (session_id, site, out, source, M.model_name() if model is None else "test", h, now))
    return {"text": out, "source": source, "created_at": now.isoformat()}


def _content(msg) -> str:
    c = getattr(msg, "content", msg)
    if isinstance(c, list):
        c = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)
    return (c or "").strip()
