"""Faz 2: the agent's screen context (no numbers, default filters), get_overview, the low-data rule, and the
rule-based summary card (contracts/agent.md "Screen context", metrics.md "Summary")."""
import json
import re

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app import config, query as q
from app.agent import agent as A, model as M, prompts, tools as T
from app.db import conn, fetchone, init_schema
from app.main import app

SITE = "demo"
EMPTY = "agctxempty"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    r = fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic")
    if not r or r["n"] < 3000 or not fetchone("SELECT 1 FROM meta_ad_accounts WHERE site_id='demo' AND is_selected"):
        from app.seed.gen import run
        from app.seed.record import attach
        run(verbose=False)
        attach(verbose=False)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'E','e.example')", (EMPTY,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) "
                  "VALUES (%s,'Buy','event','purchase',true,1)", (EMPTY,))
        for i, (k, n, kind, m) in enumerate([("landing", "L", "session", None), ("purchase", "B", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (EMPTY, i, k, n, kind, m))
    yield
    with conn() as c:
        c.execute("DELETE FROM agent_threads WHERE site_id IN (%s,%s)", (SITE, EMPTY))
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


class Scripted(GenericFakeChatModel):
    def bind_tools(self, tools, **kw):
        return self


@pytest.fixture
def script(monkeypatch):
    def use(messages):
        fake = Scripted(messages=iter(messages))
        monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
        monkeypatch.setattr(M, "build_model", lambda: fake)
    return use


def call(name, args, i=1):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{i}-{name}"}])


def text_of(events):
    return "".join(e["data"]["delta"] for e in events if e["event"] == "text")


# ---------------- context schema ----------------
def test_context_rejects_numbers_and_unknown_fields(client, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    ok = {"page": "overview", "from": "2026-11-22", "to": "2026-12-05",
          "filters": {"device": "mobile", "goal": 1, "missing": []}, "view": {"card": "sessions"}}
    assert client.post("/api/agent/chat", json={"site": SITE, "message": "Neden?", "context": ok}).status_code == 200
    for bad in ({**ok, "view": {"card": "sessions", "value": 3794}},           # a number from the screen
                {**ok, "view": {"cells": [{"rate": 0.12}]}},
                {**ok, "sessions": 3794},                                     # unknown field
                {**ok, "page": "nowhere"},
                {**ok, "filters": {"goal": "1"}},                             # strict types
                {**ok, "filters": {"device": 3}},
                {**ok, "filters": {"missing": ["country"]}}):
        r = client.post("/api/agent/chat", json={"site": SITE, "message": "Neden?", "context": bad})
        assert r.status_code == 422, bad
    legacy = client.post("/api/agent/chat", json={"site": SITE, "message": "x", "context": {"page": "agent", "ad_id": "1"}})
    assert legacy.status_code == 200


def test_plain_context_moves_legacy_ad_id():
    from app.agent.routes import AgentContext
    c = AgentContext.model_validate({"page": "campaigns", "ad_id": "A1", "filters": {"device": "mobile"}})
    assert c.plain() == {"page": "campaigns", "from": None, "to": None,
                         "filters": {"ad_id": "A1", "device": "mobile"}, "view": {}}


def test_screen_text_never_carries_numbers_and_says_no_context():
    s = prompts.screen({"page": "compare", "filters": {"device": "mobile"}, "view": {"rows": "ad", "cols": "device"}})
    assert "Karşılaştırma" in s and "mobile" in s and '"rows": "ad"' in s
    assert prompts.screen({}).startswith("Bağlam yok")
    sp = prompts.system_prompt(SITE, {"page": "overview"}, {"from": "a", "to": "b", "days": 14}, "TRY", None)
    assert "AZ VERİ" in sp and "get_overview" in sp


# ---------------- default filters ----------------
def test_context_filters_are_tool_defaults_and_can_be_dropped():
    f = T.base_filters(SITE)
    sink = T.Sink()
    tools = {t.name: t for t in T.make_tools(SITE, f.date_from, f.date_to, sink, {"device": "mobile"})}
    mobile = json.loads(tools["get_funnel"].invoke({}))
    allf = json.loads(tools["get_funnel"].invoke({"device": ""}))
    desk = json.loads(tools["get_funnel"].invoke({"device": "desktop"}))
    assert mobile["steps"][0]["count"] == q.funnel(f.with_(device="mobile"))["steps"][0]["count"]
    assert allf["steps"][0]["count"] == q.funnel(f)["steps"][0]["count"]
    assert desk["steps"][0]["count"] == q.funnel(f.with_(device="desktop"))["steps"][0]["count"]
    ov = json.loads(tools["get_overview"].invoke({}))
    assert ov["sessions"]["value"] == q.overview(f.with_(device="mobile"))["cards"]["sessions"]["value"]


def test_get_overview_matches_overview_and_previous_period():
    f = T.base_filters(SITE)
    ov = T.get_overview(SITE, f.date_from, f.date_to)
    o = q.overview(f)
    assert ov["sessions"]["value"] == o["cards"]["sessions"]["value"]
    assert ov["sessions"]["prev"] == o["cards"]["sessions"]["prev"]
    assert sum(r["sessions"] for r in ov["by_source"]) <= o["cards"]["sessions"]["value"]
    assert ov["note"] is None and ov["low_data"] is False


def test_get_overview_low_data_note_on_empty_site():
    f = T.base_filters(EMPTY)
    ov = T.get_overview(EMPTY, f.date_from, f.date_to)
    assert ov["sessions"]["value"] == 0 and ov["low_data"] and "Az veri" in ov["note"]
    assert ov["sessions"]["delta_pct"] is None and ov["cvr"]["delta_pp"] is None


# ---------------- zero sessions: "Neden?" never gets made-up numbers ----------------
def test_why_on_zero_sessions_invented_numbers_are_removed(script):
    q_text = "Oturum sayısı öncekine göre neden %18 düştü?"
    script([call("get_overview", {}),
            AIMessage(content="Oturumlar %18 düştü çünkü 42 kişi mobilden 37 saniyede çıktı."),
            AIMessage(content="Düşüşün nedeni 42 ziyaretçi.")])          # the correction still invents
    ctx = {"page": "overview", "filters": {}, "view": {"card": "sessions"}}
    ev = list(A.run(EMPTY, q_text, ctx, []))
    out = text_of(ev)
    nums = set(re.findall(r"\d+", out))
    assert "42" not in nums and "37" not in nums
    assert nums <= {"18"}
    assert ev[-1]["data"]["text_source"] == "template"


def test_why_on_zero_sessions_honest_answer_passes(script):
    honest = "Bu seçimde yalnızca 0 oturum var; güvenilir bir neden söyleyemem. Tarih aralığını genişlet."
    script([call("get_overview", {}), AIMessage(content=honest)])
    ev = list(A.run(EMPTY, "Oturum sayısı neden düştü?", {"page": "overview"}, []))
    assert text_of(ev) == honest and ev[-1]["data"]["text_source"] == "model"
    assert any(e["event"] == "step" and e["data"]["tool"] == "get_overview" for e in ev)


# ---------------- summary card ----------------
def test_summary_loss_equals_meta_tree_and_limits():
    f = q.Filters(site=SITE).resolved()
    s = q.summary(f, agent_on=True)
    tree = q.meta_campaigns(f)
    ads = {a["id"]: a for c in tree["campaigns"] for x in c["adsets"] for a in x["ads"]}
    top = next(x for x in s["sentences"] if x["kind"] == "top_loss")
    ad_id = tree["top_loss_ad"]["id"]
    assert top["numbers"]["lost_money"] == ads[ad_id]["lost_money"] == tree["top_loss_ad"]["lost_money"]
    assert top["numbers"]["lost_per_day"] == ads[ad_id]["lost_per_day"]
    assert len(s["sentences"]) <= 4 and len(s["actions"]) <= 3
    assert [x["kind"] for x in s["sentences"]] == sorted(
        [x["kind"] for x in s["sentences"]], key=["top_loss", "measurement", "funnel_drop", "trend"].index)
    assert any(a["kind"] == "investigate" for a in s["actions"])


def test_summary_without_agent_has_no_investigate():
    s = q.summary(q.Filters(site=SITE).resolved(), agent_on=False)
    assert s["sentences"] and not any(a["requires_agent"] for a in s["actions"])


def test_summary_trend_matches_overview():
    f = q.Filters(site=SITE).resolved()
    s = q.summary(f)
    o = q.overview(f)
    t = next((x for x in s["sentences"] if x["kind"] == "trend"), None)
    if t and "delta_pct" in t["numbers"] and "delta_pp" not in t["numbers"]:
        assert t["numbers"]["delta_pct"] == o["cards"]["sessions"]["delta_pct"]
        assert abs(t["numbers"]["delta_pct"]) > 0.10


def test_summary_empty_site(client):
    r = client.get(f"/api/summary?site={EMPTY}")
    assert r.status_code == 200
    body = r.json()
    assert body["sentences"] == [] and body["actions"] == []
    assert body["empty"] == "Henüz öne çıkan bir şey yok. Veri arttıkça burada özet görünecek."


def test_summary_session_only_filter_drops_money():
    s = q.summary(q.Filters(site=SITE, device="mobile").resolved())
    assert not any(x["kind"] == "top_loss" for x in s["sentences"])
