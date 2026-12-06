"""E2E only: serves the API with a deterministic stand-in for the language model, so the panel tests can drive the
agent sheet without a model key. It is never used in production and invents nothing: it calls get_overview and
repeats the numbers that tool returned (the number guard still checks them).

    python -m tests.e2e_stub_agent 8411
"""
import json
import sys
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app import config
from app.agent import model as M, prompts


def _answer(data: dict) -> str:
    s = data.get("sessions") or {}
    if data.get("note"):
        return (f"Bu seçimde yalnızca {s.get('value', 0)} oturum var; güvenilir bir neden söyleyemem. "
                f"Tarih aralığını genişletip tekrar sor.")
    out = [f"Oturumlar önceki dönemde {s.get('prev')}, bu dönemde {s.get('value')}."]
    src = (data.get("by_source") or [])[:1]
    if src:
        r = src[0]
        out.append(f"En büyük değişim '{r['key']}' kaynağında: {r['prev_sessions']} → {r['sessions']} oturum.")
    ad = (data.get("by_ad") or [])[:1]
    if ad:
        r = ad[0]
        out.append(f"Reklamlarda en çok '{r.get('name', r['key'])}' değişti: {r['prev_sessions']} → {r['sessions']}.")
    out.append("Sonraki adım: bu kaynağın oturumlarını Oturumlar ekranında aç.")
    return " ".join(out)


class EchoModel(BaseChatModel):
    """First turn: call get_overview. Next turn: answer from that tool's JSON only."""

    @property
    def _llm_type(self) -> str:
        return "e2e-echo"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        if messages and messages[0].content == prompts.SUMMARY_SYSTEM:   # "Özetle": words from the input only, no numbers
            facts = dict(line.split(": ", 1) for line in str(messages[-1].content).splitlines()[:6] if ": " in line)
            goal = "hedefe ulaştı" if facts.get("Hedefe ulaştı") == "evet" else "hedefe ulaşmadan ayrıldı"
            text = (f"Ziyaretçi {facts.get('Cihaz', 'bilinmeyen')} cihazdan geldi ve en uzak {facts.get('En uzak huni adımı', '?')} "
                    f"adımına kadar ilerledi. Oturum boyunca sayfalar arasında gezindi ve {goal}.")
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])
        tool_out = [m for m in messages if isinstance(m, ToolMessage)]
        if not tool_out:
            msg = AIMessage(content="", tool_calls=[{"name": "get_overview", "args": {}, "id": f"e2e-{uuid.uuid4().hex[:8]}"}])
        else:
            try:
                data = json.loads(tool_out[-1].content)
            except (TypeError, ValueError):
                data = {}
            msg = AIMessage(content=_answer(data))
        return ChatResult(generations=[ChatGeneration(message=msg)])


def main(port: int):
    import uvicorn
    config.LLM_API_KEY = "e2e-stub"
    config.LLM_MODEL = "e2e-stub (test)"
    M.build_model = lambda: EchoModel()
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8411)
