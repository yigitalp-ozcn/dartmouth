"""Faz 0.2 number guard (agent.md "Number guard"): numbers in the question are user claims; tool output over
7,000 characters stays valid JSON with truncated: true."""
import json

import pytest
from langchain_core.messages import AIMessage

from app import config
from app.agent import agent as A, chat as chat_mod, model as M, tools as T
from tests.test_agent import Scripted, call, of, text, seeded, cleanup, SITE  # noqa: F401 (fixtures)


def test_claim_only_number_needs_its_source():
    allowed = T.allowed_numbers([18]) | T.allowed_numbers(range(0, 11))
    claims = T.digits("Neden %90 düştü?") - allowed
    assert T.unverified_numbers("Satışlar %90 düştü.", allowed, claims) == ["90"]
    assert T.unverified_numbers("Sorduğun %90 değil; düşüş %18.", allowed, claims) == []
    assert T.unverified_numbers("Dediğin gibi %90 değil, %18.", allowed, claims) == []
    assert T.unverified_numbers("Düşüş %18.", allowed, claims) == []
    # the source must be near the number (window 30 characters)
    far = "Sorduğun soruya gelince, " + "x" * 40 + " düşüş %90 oldu."
    assert T.unverified_numbers(far, allowed, claims) == ["90"]
    # a number in both the question and a tool result is verified on its own
    assert T.unverified_numbers("Düşüş %18.", allowed, T.digits("Neden %18 düştü?") - allowed) == []
    # a number that is neither a tool result nor in the question is never allowed, even with a source word
    assert T.unverified_numbers("Sorduğun %55", allowed, claims) == ["55"]


@pytest.fixture
def script(monkeypatch):
    def use(messages):
        fake = Scripted(messages=iter(messages))
        monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
        monkeypatch.setattr(M, "build_model", lambda: fake)
    return use


def test_agent_does_not_confirm_the_users_90(script, monkeypatch):
    monkeypatch.setattr(T, "get_session_timeline", lambda site, session_id, **k: {
        "session_id": session_id, "drop_pct": 18, "timeline": "", "_types": [], "_pages": []})
    sid = "s-numbers"
    # the model repeats the claim twice (draft and correction): replaced by the safe template
    script([call("get_session_timeline", {"session_id": sid}), AIMessage(content="Evet, satışlar %90 düştü."),
            AIMessage(content="Satışlar %90 düştü.")])
    ev = list(chat_mod.chat_stream(SITE, None, "Neden %90 düştü?", {}))
    assert "%90" not in text(ev) and any(s["tool"] == "number_check" for s in of(ev, "step"))
    # citing the claim and giving the real number passes unchanged
    good = "Sorduğun %90 değil; düşüş %18. Önerim: bu oturumu izle."
    script([call("get_session_timeline", {"session_id": sid}), AIMessage(content=good)])
    ev = list(chat_mod.chat_stream(SITE, None, "Neden %90 düştü?", {}))
    assert text(ev) == good and not any(s["tool"] == "number_check" for s in of(ev, "step"))


def test_prompt_states_the_claim_rule():
    from app.agent import prompts
    p = prompts.system_prompt("demo", {}, {"from": "2026-11-01", "to": "2026-11-14", "days": 14}, "TRY", None)
    assert "KULLANICI İDDİASIDIR" in p and "sorduğun %90" in p


def test_fit_output_keeps_json_valid():
    big = {"rows": [{"id": i, "path": "/p/" + "x" * 50} for i in range(400)], "total": 400,
           "nested": {"items": list(range(50))}}
    s = T.fit_output(big)
    assert len(s) <= T.MAX_TOOL_OUTPUT
    out = json.loads(s)
    assert out["truncated"] is True and out["total"] == 400 and 0 < len(out["rows"]) < 400
    assert out["rows"][0] == big["rows"][0]
    small = {"a": 1}
    assert json.loads(T.fit_output(small)) == small  # untouched below the limit, no flag
    assert json.loads(T.fit_output([{"v": "y" * 100}] * 200))["truncated"] is True  # a bare list is wrapped
