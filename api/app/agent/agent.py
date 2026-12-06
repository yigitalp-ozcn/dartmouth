"""Free LangChain agent (contracts/agent.md): the model chooses tools and order; code guards the numbers.
`run` yields SSE-ready dicts: step | finding | text | done."""
import logging
import time

from . import model as M, prompts, tools as T
from .redact import redact_text

MAX_TOOL_CALLS = 15
MAX_MODEL_CALLS = 20
MAX_SECONDS = 150
RECURSION_LIMIT = MAX_MODEL_CALLS * 6 + 10  # one model turn = model + tools + ~3 middleware nodes
OFF = "Ajan kapalı: model anahtarı (LLM_API_KEY) tanımlı değil."
DOWN = "Model şu anda yanıt vermiyor; biraz sonra tekrar dene."
UNSURE = ("Güvenilir sayılarla kesin bir sonuç çıkaramadım. Soruyu bir reklam adıyla daraltırsan "
          "tekrar deneyebilirim.")
LIMIT = "İnceleme adım sınırına ulaştı ve bir sonuca varamadı. Soruyu daraltıp tekrar dene."
log = logging.getLogger("postclick.agent")


def _step(label, tool="agent", **kw):
    return {"event": "step", "data": {"tool": tool, "label": label, **kw}}


def _text(t):
    return {"event": "text", "data": {"delta": t}}


def _label(name: str, args: dict) -> str:
    base = T.TOOL_LABELS.get(name, name)
    if name in ("compare_cohorts", "draft_action"):
        c = ((args or {}).get("rule") or {}).get("condition") or {}
        if c:
            k, v = next(iter(c.items()))
            hint = T.EVENT_NOUN.get(v, v) if isinstance(v, str) else {"has_rage_click": "öfke tıklaması",
                                                                     "has_error": "JavaScript hatası"}.get(k, k)
            dev = T.DEVICE_ADV.get((((args or {}).get("rule") or {}).get("cohort") or {}).get("device"), "")
            return f"{base}: " + (f"{dev} + " if dev else "") + str(hint)
    if name == "get_session_timeline" and (args or {}).get("session_id"):
        return f"{base} ({args['session_id']})"
    return base


def _thought(text: str) -> str | None:
    """The model's short note next to a tool call, shown as a reasoning step. Numbers are not shown here: only the
    final answer carries numbers, and those pass the number guard (agent.md)."""
    text = redact_text(" ".join((text or "").split()))
    if not text or any(ch.isdigit() for ch in text):
        return None
    return text if len(text) <= 240 else text[:237].rstrip() + "…"


def _content(msg) -> str:
    c = msg.content
    if isinstance(c, list):
        c = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)
    return (c or "").strip()


def _bad_numbers(text: str, allowed: set[float], claims: set[float] = frozenset()) -> list[str]:
    return T.unverified_numbers(text, allowed, claims)


def build_agent(tools, system: str):
    from langchain.agents import create_agent
    from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
    return create_agent(M.build_model(), tools, system_prompt=system, middleware=[
        ToolCallLimitMiddleware(run_limit=MAX_TOOL_CALLS, exit_behavior="continue"),
        ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end"),
    ])


def run(site: str, message: str, context: dict, history: list[dict]):
    if not M.configured():
        yield _text(OFF)
        yield {"event": "done", "data": {"mode": "off"}}
        return
    from langchain_core.messages import AIMessage, HumanMessage

    flt = dict(context.get("filters") or {})
    if context.get("ad_id") and not flt.get("ad_id"):  # older callers
        flt["ad_id"] = context["ad_id"]
    defaults = T.context_defaults(flt)
    base = T.base_filters(site, context.get("from"), context.get("to"), goal_id=defaults.get("goal_id"))
    rows, _ = T.ad_table(base)
    currency = rows[0]["currency"] if rows else None
    ad_name = next((r["name"] for r in rows if r["ad_id"] == flt.get("ad_id")), None)
    period = {"from": str(base.date_from), "to": str(base.date_to), "days": base.days}
    system = prompts.system_prompt(site, {**context, "filters": flt}, period, currency, ad_name)
    sink = T.Sink()
    agent = build_agent(T.make_tools(site, base.date_from, base.date_to, sink, defaults), system)
    message = redact_text(message)  # the model sees masked text; chat.py stores the raw question
    msgs = [HumanMessage(redact_text(h["content"])) if h["role"] == "user" else AIMessage(redact_text(h["content"]))
            for h in history]
    msgs.append(HumanMessage(message))

    final, limited, t0 = None, False, time.monotonic()
    try:
        for update in agent.stream({"messages": msgs}, stream_mode="updates", config={"recursion_limit": RECURSION_LIMIT}):
            for node, val in (update or {}).items():
                for m in (val or {}).get("messages", []) if isinstance(val, dict) else []:
                    if isinstance(m, AIMessage) and node == "model":
                        if m.tool_calls and (thought := _thought(_content(m))):
                            yield _step(thought, "thought")   # the model's own "what and why" before its tools
                        for tc in m.tool_calls or []:
                            yield _step(_label(tc["name"], tc.get("args") or {}), tc["name"])
                        if not m.tool_calls and _content(m):
                            final = _content(m)
                    elif isinstance(m, AIMessage):
                        limited = True  # a middleware ended the run (call limit)
                for f in sink.new_findings():
                    yield {"event": "finding", "data": f}
            if time.monotonic() - t0 > MAX_SECONDS:
                limited = True
                break
    except Exception as e:  # noqa: BLE001 - network, auth, provider errors: never a 500 mid-stream
        if type(e).__name__ == "GraphRecursionError":
            yield _text(LIMIT)
            yield {"event": "done", "data": {"mode": "llm", "limited": True}}
            return
        # the provider's reason goes to the API log (never the key: provider messages do not carry it), the type name
        # to the client's done event, so "the model does not answer" can be told apart: auth, credits, model, timeout
        log.warning("agent model call failed after %.1fs: %s: %s", time.monotonic() - t0, type(e).__name__,
                    str(e)[:500])
        yield _text(DOWN)
        status = getattr(e, "status_code", None)   # e.g. 402: no credits left at the provider, 404: unknown model
        yield {"event": "done", "data": {"mode": "llm", "error": f"{type(e).__name__}"[:80],
                                         **({"status": status} if isinstance(status, int) else {})}}
        return

    # number guard: every number in the answer must come from a tool result; a number found only in the question is
    # the user's claim and may be repeated only with its source ("sorduğun %90"), never confirmed (agent.md)
    allowed = sink.numbers | T.allowed_numbers(range(0, 11)) | {float(base.days)}
    claims = T.digits(message) - allowed
    source = "model"
    if final and _bad_numbers(final, allowed, claims):
        yield _step("Cevaptaki sayılar doğrulanıyor", "number_check")
        try:
            fixed = _content(M.build_model().invoke([
                {"role": "system", "content": system},
                {"role": "user", "content": message},
                {"role": "user", "content": "Araç sonuçları:\n" + "\n".join(sink.outputs)[-12000:]},
                {"role": "assistant", "content": final},
                {"role": "user", "content": prompts.correction(_bad_numbers(final, allowed, claims))}]))
        except Exception:  # noqa: BLE001
            fixed = ""
        final, source = (fixed, "corrected") if fixed and not _bad_numbers(fixed, allowed, claims) else (None, "template")
    if not final:
        if sink.findings:
            f = sink.findings[-1]
            final = f"{f['title']}. Önerim: {f['action']}"
        else:
            final = LIMIT if limited else UNSURE
        source = "template"
    yield _text(final)
    yield {"event": "done", "data": {"mode": "llm", "text_source": source, "limited": limited}}
