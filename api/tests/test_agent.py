"""Agent tests: heuristic mode (LLM forced off) and mock-LLM mode. Needs the seeded 'demo' site."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app import query as q
from app.agent import chat as chat_mod, llm, tools as T
from app.agent.investigate import investigate
from app.db import conn, fetchall, fetchone, init_schema

SITE = "demo"
AD1 = "120210000000000001"
EMPTY = "agempty"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    r = fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic")
    if not r or r["n"] < 3000:
        from app.seed.gen import run
        run(verbose=False)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'E','e.example')", (EMPTY,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (EMPTY,))
        for i, (k, n, kind, m) in enumerate([("landing", "L", "session", None), ("purchase", "B", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (EMPTY, i, k, n, kind, m))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))


@pytest.fixture
def no_llm(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: False)


@pytest.fixture
def cleanup_agent_findings():
    yield
    with conn() as c:
        c.execute("DELETE FROM findings WHERE site_id=%s AND origin='agent'", (SITE,))
        c.execute("DELETE FROM agent_threads WHERE site_id=%s", (SITE,))


def run(gen):
    return list(gen)


def of(events, name):
    return [e["data"] for e in events if e["event"] == name]


# ---------------------------------------------------------------- number check
def test_numbers_ok_formats():
    allowed = T.allowed_numbers([6.1, 38, 15, 1234, 0.001])
    assert T.numbers_ok("Oran %6,1; diğerlerinde %38. Günde yaklaşık $15.", allowed)
    assert T.numbers_ok("Toplam 1.234 oturum, p<0,001", allowed)
    assert T.numbers_ok("Sayı yok", allowed)
    assert not T.numbers_ok("Oran %99 olmuş", allowed)
    assert not T.numbers_ok("Günde $16 kayıp", allowed)
    assert not T.numbers_ok("Oran %6,2", allowed)


def test_validate_rule_drops_invented_events():
    types = {"size_chart_open", "add_to_cart", "page_view"}
    ok = T.validate_rule({"cohort": {"ad_id": "x"}, "condition": {"after_event": "size_chart_open"},
                          "outcome": {"not_event": "add_to_cart"}}, types)
    assert ok["outcome"] == {"not_event": "add_to_cart"}
    with pytest.raises(ValueError):
        T.validate_rule({"condition": {"after_event": "magic_click"}, "outcome": {"not_event": "add_to_cart"}}, types)
    with pytest.raises(ValueError):
        T.validate_rule({"condition": {"sql": "1=1"}, "outcome": {"not_event": "add_to_cart"}}, types)
    with pytest.raises(ValueError):
        T.validate_rule({"condition": {}, "outcome": {"not_event": "add_to_cart", "event": "purchase"}}, types)


# ---------------------------------------------------------------- heuristic investigate
def test_investigate_heuristic_and_no_duplicate(no_llm, cleanup_agent_findings, monkeypatch):
    # force the insert path once (a seed finding with the same rule normally exists)
    real = T.find_equivalent
    monkeypatch.setattr(T, "find_equivalent", lambda *a, **k: None)
    ev1 = run(investigate(SITE))
    monkeypatch.setattr(T, "find_equivalent", real)
    steps = of(ev1, "step")
    assert steps[0]["mode"] == "heuristic"
    assert any(s.get("passed") for s in steps)
    f = of(ev1, "finding")[0]
    assert f["ad_id"] == AD1 and f["origin"] == "agent" and f["status"] == "pending"
    assert f["rule"]["condition"] == {"after_event": "size_chart_open"}
    assert f["rule"]["outcome"] == {"not_event": "add_to_cart"} and f["device"] == "mobile"
    assert f["p_value"] < 0.05 and f["n_ad"] >= 30 and f["n_cmp"] >= 30 and f["rate_ad"] < f["rate_cmp"]
    assert 0 < f["lost_per_day"] <= q.ad_rows(q.Filters(site=SITE).resolved())[0][0]["lost_per_day"]
    assert 1 <= len(f["evidence"]) <= 6 and all(e["t_ms"] >= 0 for e in f["evidence"])
    assert f["ad_name"].startswith("Kış kabanı")
    assert of(ev1, "done")
    n = len(q.findings(SITE, ad_id=AD1))
    ev2 = run(investigate(SITE))
    assert len(q.findings(SITE, ad_id=AD1)) == n  # no duplicate
    f2 = of(ev2, "finding")[0]
    assert f2["rule"]["condition"] == f["rule"]["condition"] and f2.get("id")


def test_investigate_no_data():
    ev = run(investigate(EMPTY))
    assert not of(ev, "finding")
    assert "verisi yok" in " ".join(d["delta"] for d in of(ev, "text"))


# ---------------------------------------------------------------- heuristic chat
def test_chat_top_lost_ad(no_llm, cleanup_agent_findings):
    ev = run(chat_mod.chat_stream(SITE, None, "En çok para kaybettiren reklam hangisi?", {"page": "ads"}))
    names = [e["event"] for e in ev]
    assert names[0] == "thread" and names[-1] == "done"
    assert "step" in names
    text = "".join(d["delta"] for d in of(ev, "text"))
    assert "Kış kabanı — video" in text and "$" in text
    tid = of(ev, "thread")[0]["thread_id"]
    t = fetchone("SELECT title FROM agent_threads WHERE id=%s", (tid,))
    assert t["title"].startswith("En çok para")
    msgs = fetchall("SELECT role FROM agent_messages WHERE thread_id=%s", (tid,))
    assert {m["role"] for m in msgs} == {"user", "assistant"}


def test_chat_investigate_by_name_and_context(no_llm, cleanup_agent_findings):
    ev = run(chat_mod.chat_stream(SITE, None, "Kış kabanı neden satmıyor?", {}))
    assert of(ev, "finding") and of(ev, "finding")[0]["ad_id"] == AD1
    ev = run(chat_mod.chat_stream(SITE, None, "Bunu incele", {"ad_id": AD1}))
    assert of(ev, "finding")


def test_chat_no_data_says_so(no_llm):
    ev = run(chat_mod.chat_stream(EMPTY, None, "En çok para kaybettiren reklam hangisi?", {}))
    text = "".join(d["delta"] for d in of(ev, "text"))
    assert "yok" in text and "$" not in text


# ---------------------------------------------------------------- mock LLM
def _mock_investigate_llm(monkeypatch, title):
    def fake_chat(messages, tools=None, response_format=None, model=None):
        name = (response_format or {}).get("json_schema", {}).get("name")
        if name == "hypotheses":
            return {"content": json.dumps({"hypotheses": [
                {"reason_tr": "Beden tablosu açılınca sepete ekleme düşüyor.",
                 "rule": {"condition": {"after_event": "size_chart_open"}, "outcome": {"not_event": "add_to_cart"}}},
                {"reason_tr": "Uydurma olay.", "rule": {"condition": {"after_event": "magic_click"},
                                                        "outcome": {"not_event": "add_to_cart"}}}]}), "tool_calls": []}
        if name == "finding_text":
            return {"content": json.dumps({"title": title, "detail": "Beden tablosunu açanlar sepete eklemeden çıkıyor gibi görünüyor.",
                                           "action": "Beden tablosunu alt sayfa yap."}), "tool_calls": []}
        raise AssertionError(name)
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(T, "find_equivalent", lambda *a, **k: None)


def test_investigate_llm_verified_path(cleanup_agent_findings, monkeypatch):
    _mock_investigate_llm(monkeypatch, "Mobilde beden tablosu açanlar sepete eklemiyor")
    ev = run(investigate(SITE, AD1))
    steps = of(ev, "step")
    assert steps[0]["mode"] == "llm"
    tested = [s for s in steps if s["label"].startswith("Hipotez sınanıyor")]
    assert len(tested) == 1  # the invented event type was dropped by code
    f = of(ev, "finding")[0]
    assert f["title"] == "Mobilde beden tablosu açanlar sepete eklemiyor"  # no digits -> kept
    assert f["detail"].startswith("Beden tablosunu açanlar")
    assert f["origin"] == "agent" and f["p_value"] < 0.05
    assert of(ev, "done")[0]["text_source"] == "llm"


def test_investigate_llm_invented_number_falls_back(cleanup_agent_findings, monkeypatch):
    _mock_investigate_llm(monkeypatch, "Sepete ekleme oranı %99 düştü")
    f = of(run(investigate(SITE, AD1)), "finding")[0]
    assert "99" not in f["title"] and "%" in f["title"]  # template title with verified numbers
    assert f["detail"].startswith("Beden tablosunu açanlar")


def test_chat_llm_tool_loop_and_number_guard(cleanup_agent_findings, monkeypatch):
    state = {"n": 0, "final": "En çok kaybettiren reklam Kış kabanı — video (Reels), yaklaşık $351 kayıp. Önerim: incele."}

    def fake_chat(messages, tools=None, response_format=None, model=None):
        state["n"] += 1
        if state["n"] == 1:
            return {"content": "", "tool_calls": [{"id": "c1", "name": "get_ad_metrics", "arguments": {}}]}
        assert messages[-1]["role"] == "tool"
        return {"content": state["final"], "tool_calls": []}
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", fake_chat)
    ev = run(chat_mod.chat_stream(SITE, None, "Hangi reklam kaybettiriyor?", {}))
    assert any(s["tool"] == "get_ad_metrics" for s in of(ev, "step"))
    assert "$351" in "".join(d["delta"] for d in of(ev, "text"))
    # invented number -> answer rejected, heuristic (verified) answer shown instead
    state.update(n=0, final="Bu reklam yaklaşık $9999 kaybettirdi.")
    ev = run(chat_mod.chat_stream(SITE, None, "Hangi reklam para kaybettiriyor?", {}))
    text = "".join(d["delta"] for d in of(ev, "text"))
    assert "9999" not in text and "Kış kabanı — video" in text


def test_llm_unavailable_when_unconfigured(monkeypatch):
    monkeypatch.setattr(llm.config, "LLM_API_KEY", "")
    assert not llm.available()
    with pytest.raises(llm.LLMUnavailable):
        llm.chat([{"role": "user", "content": "x"}])


def test_extract_json_tolerant():
    assert llm.extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert llm.extract_json('Tamam: {"a": [1,2]} bitti') == {"a": [1, 2]}
