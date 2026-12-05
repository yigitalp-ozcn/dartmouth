"""Chat: LLM tool loop (max 6 calls) with a heuristic fallback; persists threads. Yields SSE-ready dicts."""
import json
import re
import uuid

from .. import query as q
from ..db import fetchall, fetchone, conn
from . import llm, prompts, tools as T
from .investigate import investigate

MAX_TOOL_CALLS = 6
_FOLD = str.maketrans("ğüşıöçâîû", "gusiocaiu")


def fold(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)


def _step(label, tool="chat", **kw):
    return {"event": "step", "data": {"tool": tool, "label": label, **kw}}


def _text(t):
    return {"event": "text", "data": {"delta": t}}


def chunks(text: str, n: int = 4):
    words = text.split(" ")
    for i in range(0, len(words), n):
        yield " ".join(words[i:i + n]) + (" " if i + n < len(words) else "")


def tr(x, nd=1) -> str:
    return f"{x:.{nd}f}".replace(".", ",")




# ---------------------------------------------------------------- persistence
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
    rows = fetchall("SELECT role, content FROM agent_messages WHERE thread_id=%s AND role IN ('user','assistant') "
                    "ORDER BY id DESC LIMIT %s", (thread_id, limit * 2))
    out = [{"role": r["role"], "content": r["content"]["text"]} for r in reversed(rows) if r["content"].get("text")]
    return out[-limit:]


# ---------------------------------------------------------------- ad-name matching
GENERIC = {"reklam", "reklami", "tek", "gorsel", "video", "campaign"}


def match_ad(message: str, ads: list[dict]) -> dict | None:
    """Fuzzy: count distinctive name tokens (prefix-matched) found in the message; tie -> larger lost_money."""
    words = re.findall(r"[a-z0-9]+", fold(message))
    best = None
    for a in ads:
        toks = [t for t in re.findall(r"[a-z0-9]+", fold(a["name"])) if len(t) >= 3]
        hit = [t for t in toks if any(w == t or (len(w) >= 4 and (t.startswith(w[:5]) and w.startswith(t[:5]))) for w in words)]
        distinctive = [t for t in hit if t not in GENERIC] or []
        if not hit or (not distinctive and len(hit) < 2):
            continue
        score = (len(hit), len(distinctive), a["lost_money"] or 0)
        if best is None or score > best[0]:
            best = (score, a)
    return best[1] if best else None


# ---------------------------------------------------------------- heuristic answers
def _top_ads_answer(site, base):
    yield _step("Reklam metrikleri okunuyor", "get_ad_metrics")
    rows, bench = T.ad_table(base)
    live = [r for r in rows if r["loss_status"] == "ok"]
    if not live:
        yield _text(T.NO_DATA + " Kampanyalar sayfasında reklam hesabının bağlı olduğunu ve izleme kodunun çalıştığını "
                    "kontrol etmeyi öneririm.")
        return
    lost = [r for r in live if (r["lost_money"] or 0) > 0]
    if not lost:
        yield _text("Bu dönemde site ortalamasının altında kalıp para kaybettiren bir reklam görünmüyor. "
                    "Önerim: dönemi genişletip tekrar bakmak.")
        return
    top = lost[0]
    ws = top["worst_step"]

    def usd(x):  # name kept from the original; formats in the ad account's currency
        return T.money(x, top["currency"])
    parts = [f"Bu dönemde en çok para kaybettiren reklam “{top['name']}”: tıklama sonrası site ortalamasının "
             f"altında kaldığı için yaklaşık {usd(top['lost_money'])} kaybetti (günde yaklaşık {usd(top['lost_per_day'])})."]
    parts.append(f"{usd(top['spend'])} harcamada {top['sessions']} oturum geldi, dönüşüm oranı %{tr(top['cvr'] * 100)}; "
                 f"tüm reklamlarda ortalama %{tr(bench * 100)}.")
    if ws:
        parts.append(f"En zayıf adım “{ws['name']}”: %{tr(ws['rate'] * 100)} (diğer reklamlarda %{tr(ws['benchmark_rate'] * 100)}).")
    if len(lost) > 1:
        s = lost[1]
        parts.append(f"Sırada “{s['name']}” var (günde yaklaşık {usd(s['lost_per_day'])}).")
    parts.append(f"Önerim: “{top['name']} neden satmıyor?” diye sorarak incelemeyi başlat.")
    yield _text(" ".join(parts))
    fd = q.findings(site, ad_id=top["ad_id"], limit=1)
    if fd:
        yield {"event": "finding", "data": fd[0]}


def _overview_answer(site, base):
    yield _step("Genel özet okunuyor", "get_ad_metrics")
    ov = q.overview(base)
    c = ov["cards"]
    if not c["sessions"]["value"]:
        yield _text("Bu dönemde oturum verisi yok; özet çıkaramıyorum. " + T.NO_DATA)
        return
    rows, _ = T.ad_table(base)
    ok = [r for r in rows if r["loss_status"] == "ok"]
    lost = sum(r["lost_money"] or 0 for r in ok)
    goal = (ov.get("goal") or {}).get("name") or "hedef"
    parts = [f"Son {ov['period']['days']} günde {c['sessions']['value']} oturum, {c['goal_sessions']['value']} {goal} "
             f"(dönüşüm %{tr(c['cvr']['value'] * 100)}) var."]
    if lost:
        cur = ok[0]["currency"]
        parts.append(f"Reklam trafiğinin tıklama sonrası kaybı yaklaşık {T.money(lost, cur)} "
                     f"(günde yaklaşık {T.money(sum(r['lost_per_day'] or 0 for r in ok), cur)}).")
    elif not ok:
        parts.append(T.NO_DATA)
    tf = q.findings(site, status="pending", limit=3)
    if tf:
        parts.append(f"Bekleyen en önemli bulgu: {tf[0]['title']}.")
    parts.append("Önerim: “En çok para kaybettiren reklam hangisi?” diye sorabilir veya bir reklam seçip neden satmadığını isteyebilirsin.")
    yield _text(" ".join(parts))
    if tf:
        yield {"event": "finding", "data": tf[0]}


def heuristic_answer(site, message, context, base, ads):
    m = fold(message)
    ad = match_ad(message, ads) or next((a for a in ads if a["ad_id"] == (context or {}).get("ad_id")), None)
    invest = any(k in m for k in ("neden", "niye", "incele", "satm", "sorun", "arastir", "analiz", "problem"))
    money = any(k in m for k in ("para kaybet", "kaybettir", "kayip", "zarar", "en cok para"))
    if invest and ad:
        yield _step(f"“{ad['name']}” inceleniyor", "investigate", ad_id=ad["ad_id"])
        for ev in investigate(site, ad["ad_id"], base.date_from, base.date_to):
            yield ev
        return
    if money:
        yield from _top_ads_answer(site, base)
    else:
        if invest:
            yield _text("Hangi reklamı incelememi istediğini anlayamadım; reklam adını yazman yeterli. ")
        yield from _overview_answer(site, base)


# ---------------------------------------------------------------- LLM path
def _digits(s: str) -> set[float]:
    out = set()
    for tok in T._NUM.findall(s or ""):
        for c in (tok.replace(",", "."), re.sub(r"[.,]", "", tok)):
            if re.fullmatch(r"\d+(?:\.\d+)?", c):
                out |= T.allowed_numbers([float(c)])
    return out


def _tool_label(name, args):
    if name == "compare_cohorts":
        c = (args.get("rule") or {}).get("condition") or {}
        return "Hipotez sınanıyor" + (f": {next(iter(c.values()))}" if c else "")
    if name == "get_session_timeline":
        return "1 oturum izleniyor"
    return T.TOOL_LABELS.get(name, name)


def llm_answer(site, message, context, base, ads, hist):
    period = {"from": str(base.date_from), "to": str(base.date_to)}
    msgs = [{"role": "system", "content": prompts.chat_system(site, context, period)}, *hist,
            {"role": "user", "content": message}]
    allowed = _digits(message) | T.allowed_numbers(range(0, 11)) | {float(base.days)}
    calls = 0
    answer_events = []
    while True:
        force = calls >= MAX_TOOL_CALLS
        if force:
            msgs.append({"role": "system", "content": "Araç limiti doldu; şimdi eldeki sonuçlarla cevap ver."})
        resp = llm.chat(msgs, tools=None if force else T.TOOL_SCHEMAS)
        tcs = resp["tool_calls"]
        if not tcs or force:
            text = (resp["content"] or "").strip()
            if not text:
                raise llm.LLMUnavailable("empty answer")
            if not T.numbers_ok(text, allowed):
                raise llm.LLMUnavailable("answer contains numbers not present in tool results")
            for part in chunks(text):
                yield _text(part)
            return
        msgs.append({"role": "assistant", "content": resp["content"] or None, "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"],
                                                             "arguments": json.dumps(c["arguments"], ensure_ascii=False)}}
            for c in tcs]})
        for c in tcs:
            calls += 1
            name, args = c["name"], c["arguments"] or {}
            yield _step(_tool_label(name, args), name)
            if calls > MAX_TOOL_CALLS:
                result = {"error": "tool limit reached"}
            elif name == "investigate":
                result = {}
                for ev in investigate(site, args.get("ad_id") or (context or {}).get("ad_id"), base.date_from, base.date_to):
                    if ev["event"] == "finding":
                        yield ev
                        f = ev["data"]
                        result = {"finding": {k: f[k] for k in ("id", "ad_name", "title", "detail", "action", "rate_ad",
                                                                "rate_cmp", "n_ad", "n_cmp", "p_value", "lost_per_day")},
                                  "evidence_sessions": [e["session_id"] for e in f["evidence"][:3]]}
                    elif ev["event"] == "step":
                        yield ev
                    elif ev["event"] == "text" and not result:
                        result = {"message": ev["data"]["delta"]}
            else:
                result = T.call_tool(site, name, args, base.date_from, base.date_to)
            s = json.dumps(result, ensure_ascii=False, default=str)[:7000]
            allowed |= _digits(s)
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": s})


# ---------------------------------------------------------------- entry
def _respond(site, message, context, base, hist):
    ads, _ = T.ad_table(base)
    if llm.available():
        buf = []
        try:
            for ev in llm_answer(site, message, context, base, ads, hist):
                if ev["event"] == "text":
                    buf.append(ev)  # hold text until validated; steps/findings stream live
                else:
                    yield ev
            yield from buf
            return
        except llm.LLMUnavailable:
            yield _step("Model yanıtı doğrulanamadı veya ulaşılamadı; Basit moda geçildi", "mode", mode="heuristic")
    else:
        yield _step("Basit mod (model kapalı)", "mode", mode="heuristic")
    yield from heuristic_answer(site, message, context, base, ads)


def chat_stream(site: str, thread_id: str | None, message: str, context: dict | None = None):
    context = context or {}
    tid = ensure_thread(site, thread_id, message)
    yield {"event": "thread", "data": {"thread_id": tid}}
    hist = history(tid)
    add_message(tid, "user", {"text": message, "context": context})
    text_parts, fids = [], []
    try:
        base = T.base_filters(site, context.get("from"), context.get("to"))
        for ev in _respond(site, message, context, base, hist):
            if ev["event"] == "text":
                text_parts.append(ev["data"]["delta"])
                if len(ev["data"]["delta"]) > 60:
                    for part in chunks(ev["data"]["delta"]):
                        yield _text(part)
                    continue
            elif ev["event"] == "finding":
                fids.append(ev["data"]["id"])
            elif ev["event"] == "done":
                continue
            yield ev
    except Exception as e:  # noqa: BLE001
        msg = f"Bir hata oluştu ({type(e).__name__}); lütfen tekrar dene."
        text_parts.append(msg)
        yield _text(msg)
    if text_parts:
        add_message(tid, "assistant", {"text": "".join(text_parts)})
    for fid in dict.fromkeys(fids):
        add_message(tid, "assistant", {"finding_id": fid})
    yield {"event": "done", "data": {"thread_id": tid}}
