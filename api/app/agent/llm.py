"""OpenAI-compatible client. Any failure -> LLMUnavailable so callers fall back to heuristic mode."""
import json
import re
import time

from .. import config


class LLMUnavailable(Exception):
    pass


_client = None
_down_until = 0.0  # cooldown after a failure so the demo does not wait 30s on every call
COOLDOWN_S = 45.0
TIMEOUT_S = 30.0


def configured() -> bool:
    return bool(config.LLM_API_KEY and config.LLM_BASE_URL)


def available() -> bool:
    return configured() and time.time() >= _down_until


def model_name() -> str:
    return config.LLM_MODEL


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=TIMEOUT_S, max_retries=0,
                         default_headers={"HTTP-Referer": "https://postclick.app", "X-Title": "Postclick"})
    return _client


def extract_json(text: str):
    """Parse JSON from a model reply (tolerates ```json fences and surrounding prose)."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S).strip()
    try:
        return json.loads(t)
    except ValueError:
        pass
    m = re.search(r"[\{\[]", t)
    if m:
        end = max(t.rfind("}"), t.rfind("]"))
        if end > m.start():
            return json.loads(t[m.start():end + 1])
    raise ValueError("no JSON in reply")


def _call(messages, tools, response_format, model):
    kw = {"model": model or config.LLM_MODEL, "messages": messages, "temperature": 0.2}
    if tools:
        kw["tools"] = tools
        kw["tool_choice"] = "auto"
    if response_format:
        kw["response_format"] = response_format
    msg = _get_client().chat.completions.create(**kw).choices[0].message
    calls = []
    for tc in (msg.tool_calls or []):
        try:
            args = json.loads(tc.function.arguments or "{}")
        except ValueError:
            args = {}
        calls.append({"id": tc.id, "name": tc.function.name, "arguments": args, "raw_arguments": tc.function.arguments})
    return {"content": msg.content or "", "tool_calls": calls}


def chat(messages: list[dict], tools: list[dict] | None = None, response_format: dict | None = None,
         model: str | None = None) -> dict:
    """Returns {"content": str, "tool_calls": [{id,name,arguments}]}. Raises LLMUnavailable on any failure.
    Retries once; if the server rejects response_format, retries with a 'JSON only' instruction instead."""
    global _down_until
    if not configured():
        raise LLMUnavailable("LLM_BASE_URL / LLM_API_KEY not set")
    rf, msgs = response_format, messages
    last: Exception | None = None
    for attempt in range(2):
        try:
            return _call(msgs, tools, rf, model)
        except Exception as e:  # noqa: BLE001
            last = e
            status = getattr(e, "status_code", None)
            if rf is not None and status in (400, 404, 415, 422, 501):
                schema = (rf.get("json_schema") or {}).get("schema") if rf.get("type") == "json_schema" else None
                hint = "Respond with a single JSON object only, no prose, no code fences."
                if schema:
                    hint += " It must match this JSON schema: " + json.dumps(schema, ensure_ascii=False)
                msgs = list(messages) + [{"role": "system", "content": hint}]
                rf = None
                continue
            if status in (401, 403):
                break
    _down_until = time.time() + COOLDOWN_S
    raise LLMUnavailable(f"{type(last).__name__}: {last}")


def chat_json(messages: list[dict], schema: dict, name: str = "out", model: str | None = None) -> dict:
    """Structured output: json_schema response_format with JSON-only fallback; always returns parsed JSON."""
    rf = {"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}
    out = chat(messages, response_format=rf, model=model)
    try:
        data = extract_json(out.get("content", ""))
    except ValueError as e:
        raise LLMUnavailable(f"unparseable JSON: {e}")
    if not isinstance(data, dict):
        raise LLMUnavailable("JSON reply is not an object")
    return data
