"""Investigation agent (contracts/agent.md): LangChain agent driven by a scripted fake model (no network),
tool-level guards (numbers, cohort test, compute_losses money) and the off / no-data states."""
import json
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app import config, query as q
from app.agent import agent as A, chat as chat_mod, model as M, tools as T
from app.db import conn, fetchall, fetchone, init_schema

SITE = "demo"
AD1 = "120210000000000001"
EMPTY = "agempty"
PASS_RULE = {"cohort": {"ad_id": AD1, "device": "mobile"}, "condition": {"after_event": "size_chart_open"},
             "outcome": {"not_event": "purchase"}}
FAIL_RULE = {"cohort": {"ad_id": AD1}, "condition": {"after_event": "purchase"}, "outcome": {"not_event": "purchase"}}


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    r = fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic")
    if not r or r["n"] < 3000 or not fetchone("SELECT 1 FROM meta_ad_accounts WHERE site_id='demo' AND is_selected"):
        from app.seed.gen import run
        from app.seed.record import attach
        run(verbose=False)  # also seeds the sample Meta account (meta_* tables)
        attach(verbose=False)
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))
        c.execute("INSERT INTO sites (id,name,domain) VALUES (%s,'E','e.example')", (EMPTY,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)", (EMPTY,))
        for i, (k, n, kind, m) in enumerate([("landing", "L", "session", None), ("purchase", "B", "event", "purchase")]):
            c.execute("INSERT INTO funnel_steps VALUES (%s,%s,%s,%s,%s,%s)", (EMPTY, i, k, n, kind, m))
    yield
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (EMPTY,))


@pytest.fixture(autouse=True)
def cleanup():
    def wipe():
        with conn() as c:
            c.execute("DELETE FROM findings WHERE site_id=%s AND origin='agent'", (SITE,))
            c.execute("DELETE FROM agent_threads WHERE site_id IN (%s,%s)", (SITE, EMPTY))
    wipe()
    yield
    wipe()


class Scripted(GenericFakeChatModel):
    """Replays AIMessages in order; tool binding is a no-op (the script already contains the tool calls)."""
    def bind_tools(self, tools, **kw):
        return self


class Broken(Scripted):
    def _generate(self, *a, **k):
        raise ConnectionError("provider down")

    def _stream(self, *a, **k):
        raise ConnectionError("provider down")


def call(name, args, i=1):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{i}-{name}"}])


@pytest.fixture
def script(monkeypatch):
    """script([...AIMessages]) makes the agent use a fake model replaying them (correction round included)."""
    def use(messages, cls=Scripted):
        fake = cls(messages=iter(messages))
        monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
        monkeypatch.setattr(M, "build_model", lambda: fake)
        return fake
    return use


def run(gen):
    return list(gen)


def of(events, name):
    return [e["data"] for e in events if e["event"] == name]


def text(events):
    return "".join(d["delta"] for d in of(events, "text"))


def top_ad():
    rows, _ = T.ad_table(q.Filters(site=SITE).resolved())
    return rows[0]


# ---------------------------------------------------------------- the free agent loop
def test_tool_loop_finding_and_money_from_compute_losses(script):
    top = top_ad()
    money = T.money(top["lost_per_day"], top["currency"])
    answer = f"“{top['name']}” günde yaklaşık {money} kaybettiriyor. Önerim: beden tablosunu düzelt."
    script([call("get_ad_metrics", {}, 1), call("get_funnel", {"ad_id": AD1, "breakdown": "device"}, 2),
            call("compare_cohorts", {"rule": PASS_RULE}, 3),
            call("draft_action", {"ad_id": AD1, "rule": PASS_RULE,
                                  "title": "Mobilde beden tablosunu açanlar satın almıyor"}, 4),
            AIMessage(content=answer)])
    ev = run(chat_mod.chat_stream(SITE, None, "Kış kabanı neden satmıyor?", {}))
    assert [e["event"] for e in ev][0] == "thread" and ev[-1]["event"] == "done"
    assert [s["tool"] for s in of(ev, "step")] == ["get_ad_metrics", "get_funnel", "compare_cohorts", "draft_action"]
    assert "mobilde" in of(ev, "step")[2]["label"]
    f = of(ev, "finding")[0]
    assert f["ad_id"] == AD1 and f["status"] == "pending" and f["origin"] == "agent"
    assert f["title"] == "Mobilde beden tablosunu açanlar satın almıyor"  # no digits -> model text kept
    assert f["p_value"] < 0.05 and f["n_ad"] >= 30 and f["n_cmp"] >= 30 and f["rate_ad"] < f["rate_cmp"]
    assert 0 < f["lost_per_day"] <= top["lost_per_day"]
    assert text(ev) == answer
    tid = of(ev, "thread")[0]["thread_id"]
    roles = [m["role"] for m in fetchall("SELECT role FROM agent_messages WHERE thread_id=%s ORDER BY id", (tid,))]
    assert roles == ["user", "assistant", "assistant"]  # question, answer text, finding


def test_model_note_next_to_a_tool_call_is_a_reasoning_step(script):
    note = AIMessage(content="Önce reklamların kaybına bakıyorum, sorun bir reklamda toplanıyor olabilir.",
                     tool_calls=[{"name": "get_ad_metrics", "args": {}, "id": "t1"}])
    with_number = AIMessage(content="Şimdi 3 adımlı huniye bakıyorum.",
                            tool_calls=[{"name": "get_funnel", "args": {"ad_id": AD1}, "id": "t2"}])
    script([note, with_number, AIMessage(content="Tamam.")])
    steps = of(run(chat_mod.chat_stream(SITE, None, "Ne oluyor?", {})), "step")
    assert [s["tool"] for s in steps] == ["thought", "get_ad_metrics", "get_funnel"]   # a note with a digit is not shown
    assert steps[0]["label"].startswith("Önce reklamların kaybına bakıyorum")


def test_prompt_is_a_data_analyst_named_adnostic():
    from app.agent import prompts
    text = prompts.system_prompt(SITE, {}, {"from": "2026-11-23", "to": "2026-12-06", "days": 14}, "TRY", None)
    assert "Adnostic" in text and "veri analisti" in text and "Postclick" not in text


def test_invented_number_corrected_or_replaced(script):
    script([call("get_ad_metrics", {}), AIMessage(content="Bu reklam ₺9999 kaybettirdi."),
            AIMessage(content="Yine ₺9999.")])
    ev = run(chat_mod.chat_stream(SITE, None, "Hangi reklam para kaybettiriyor?", {}))
    assert "9999" not in text(ev) and text(ev) == A.UNSURE
    assert any(s["tool"] == "number_check" for s in of(ev, "step"))
    top = top_ad()
    good = f"En çok kaybettiren “{top['name']}”, günde yaklaşık {T.money(top['lost_per_day'], top['currency'])}."
    script([call("get_ad_metrics", {}), AIMessage(content="Bu reklam ₺9999 kaybettirdi."), AIMessage(content=good)])
    assert text(run(chat_mod.chat_stream(SITE, None, "Hangi reklam para kaybettiriyor?", {}))) == good


def test_failed_hypothesis_and_invented_event_write_nothing(script):
    before = [f["id"] for f in q.findings(SITE, ad_id=AD1)]
    bad_event = {"cohort": {"ad_id": AD1}, "condition": {"after_event": "magic_click"}, "outcome": {"not_event": "purchase"}}
    fake = script([call("compare_cohorts", {"rule": FAIL_RULE}, 1), call("draft_action", {"ad_id": AD1, "rule": FAIL_RULE}, 2),
                   call("draft_action", {"ad_id": AD1, "rule": bad_event}, 3),
                   AIMessage(content="Yeterli kanıt bulamadım. Önerim: dönemi genişletmek.")])
    ev = run(chat_mod.chat_stream(SITE, None, "Kış kabanını incele", {}))
    assert not of(ev, "finding") and [f["id"] for f in q.findings(SITE, ad_id=AD1)] == before
    assert text(ev).startswith("Yeterli kanıt bulamadım")
    assert fake is not None


def test_tool_errors_are_returned_not_raised():
    sink = T.Sink()
    tools = {t.name: t for t in T.make_tools(SITE, None, None, sink)}
    out = json.loads(tools["draft_action"].invoke({"ad_id": AD1, "rule": {"condition": {"after_event": "magic_click"},
                                                                          "outcome": {"not_event": "purchase"}}}))
    assert "error" in out and "magic_click" in out["error"]
    out = json.loads(tools["draft_action"].invoke({"ad_id": AD1, "rule": FAIL_RULE}))
    assert "failed the cohort test" in out["error"] and not sink.findings
    out = json.loads(tools["compare_cohorts"].invoke({"rule": {"condition": {"sql": "1=1"}, "outcome": {}}}))
    assert "invalid rule" in out["error"]
    names = {e["type"] for e in json.loads(tools["list_event_types"].invoke({}))}
    assert {"size_chart_open", "purchase"} <= names
    assert sink.numbers  # every tool output feeds the number guard


def test_call_limits_end_the_run_cleanly(script):
    """A model that never stops calling tools: tool calls past the limit are blocked, the run ends at the
    model-call limit with a Turkish message (the middleware's English text never reaches the user)."""
    script([call("list_event_types", {}, i) for i in range(A.MAX_MODEL_CALLS + 5)])
    ev = run(chat_mod.chat_stream(SITE, None, "Sonsuza kadar araç çağır", {}))
    assert text(ev) == A.LIMIT and ev[-1]["event"] == "done"
    assert len(of(ev, "step")) == A.MAX_MODEL_CALLS


def test_model_failure_is_a_clean_message(script):
    script([], cls=Broken)
    ev = run(chat_mod.chat_stream(SITE, None, "Kış kabanı neden satmıyor?", {}))
    assert text(ev) == A.DOWN and ev[-1]["event"] == "done" and not of(ev, "finding")
    # the client learns the kind of failure (a type name, never the provider's text) next to the thread id
    assert ev[-1]["data"]["mode"] == "llm" and ev[-1]["data"]["error"] and ev[-1]["data"]["thread_id"]


def test_investigate_endpoint_uses_the_agent(script):
    from fastapi.testclient import TestClient
    from app.main import app
    script([AIMessage(content="Tamam.")])
    with TestClient(app) as c:
        body = c.post("/api/agent/investigate", params={"site": SITE, "ad_id": AD1}).text
    assert "event: thread" in body and "Tamam." in body and body.rstrip().endswith("}")
    t = fetchone("SELECT title FROM agent_threads WHERE site_id=%s ORDER BY created_at DESC LIMIT 1", (SITE,))
    assert t["title"].startswith("“Kış kabanı — video” reklamını incele")


# ---------------------------------------------------------------- off / no data
def test_off_without_key(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    ev = run(chat_mod.chat_stream(SITE, None, "Merhaba", {}))
    assert text(ev) == A.OFF and ev[-1]["event"] == "done"
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        st = c.get("/api/agent/status", params={"site": SITE}).json()
        assert st["mode"] == "off" and st["llm"] is False and st["ready"] is True
        assert A.OFF in c.post("/api/agent/investigate", params={"site": SITE}).text


def test_no_data(monkeypatch):
    m = T.get_ad_metrics(EMPTY)
    assert m["ads"] == [] and m["note"] == T.NO_DATA
    assert T.get_ad_metrics(SITE)["note"] is None
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    with TestClient(app) as c:
        st = c.get("/api/agent/status", params={"site": EMPTY}).json()
        assert st == {"llm": True, "model": config.LLM_MODEL, "mode": "llm", "redaction": True, "ready": False,
                      "reason": "Meta hesabı bağlı değil.", "reason_code": "not_connected"}
        assert c.get("/api/findings", params={"site": EMPTY}).json() == []


# ---------------------------------------------------------------- guards and data source (kept)
def test_numbers_ok_formats():
    allowed = T.allowed_numbers([6.1, 38, 15, 1234, 0.001])
    assert T.numbers_ok("Oran %6,1; diğerlerinde %38. Günde yaklaşık ₺15.", allowed)
    assert T.numbers_ok("Toplam 1.234 oturum, p<0,001", allowed)
    assert T.numbers_ok("Sayı yok", allowed)
    assert not T.numbers_ok("Oran %99 olmuş", allowed)
    assert not T.numbers_ok("Günde ₺16 kayıp", allowed)
    assert not T.numbers_ok("Oran %6,2", allowed)


def test_validate_rule_drops_invented_events():
    types = {"size_chart_open", "add_to_cart", "page_view"}
    ok = T.validate_rule({"cohort": {"ad_id": "x"}, "condition": {"after_event": "size_chart_open"},
                          "outcome": {"not_event": "add_to_cart"}}, types)
    assert ok["outcome"] == {"not_event": "add_to_cart"}
    for bad in ({"condition": {"after_event": "magic_click"}, "outcome": {"not_event": "add_to_cart"}},
                {"condition": {"sql": "1=1"}, "outcome": {"not_event": "add_to_cart"}},
                {"condition": {}, "outcome": {"not_event": "add_to_cart", "event": "purchase"}}):
        with pytest.raises(ValueError):
            T.validate_rule(bad, types)


def test_agent_money_equals_campaigns():
    """The agent's ad data are exactly Kampanyalar's (meta_campaigns -> compute_losses), ok ads by loss first."""
    f = q.Filters(site=SITE).resolved()
    tree = q.meta_campaigns(f)
    ads = {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    rows, _ = T.ad_table(f)
    assert {r["ad_id"] for r in rows} == set(ads)
    for r in rows:
        a = ads[r["ad_id"]]
        assert (r["lost_money"], r["lost_per_day"], r["loss_status"]) == (a["lost_money"], a["lost_per_day"], a["loss_status"])
    assert rows[0]["ad_id"] == tree["top_loss_ad"]["id"]
    m = T.get_ad_metrics(SITE)
    assert m["ads"][0]["lost_money"] == round(tree["top_loss_ad"]["lost_money"]) and m["currency"] == tree["currency"]
    losses = [a["lost_money"] for a in m["ads"] if a["lost_money"] is not None]
    assert losses == sorted(losses, reverse=True)


def test_no_query_touches_old_ad_tables():
    import re as _re
    for t in ("ads", "ad_insights"):
        assert fetchone("SELECT to_regclass(%s) r", (t,))["r"] is None
    pat = _re.compile(r"\b(FROM|JOIN|INTO|UPDATE|TABLE)\s+(IF\s+(NOT\s+)?EXISTS\s+)?(ads|ad_insights)\b", _re.I)
    app_dir = Path(__file__).resolve().parents[1] / "app"
    assert [str(p) for p in app_dir.rglob("*.py") if pat.search(p.read_text(encoding="utf-8"))] == []
    sql = (app_dir / "schema.sql").read_text(encoding="utf-8")
    lines = [sql[sql.rfind("\n", 0, m.start()) + 1:sql.find("\n", m.end())] for m in pat.finditer(sql)]
    assert lines == ["DROP TABLE IF EXISTS ad_insights;", "DROP TABLE IF EXISTS ads CASCADE;"]  # only the DROPs


def test_schema_drops_old_ad_tables_keeps_findings():
    """On a prototype database (ads + FK from findings) the schema drops ads/ad_insights and keeps findings rows."""
    import psycopg
    sql = (Path(__file__).resolve().parents[1] / "app" / "schema.sql").read_text(encoding="utf-8")
    got = {}
    with conn() as c:
        with c.transaction():
            c.execute("CREATE TABLE ads (id text PRIMARY KEY, site_id text, name text)")
            c.execute("CREATE TABLE ad_insights (ad_id text REFERENCES ads(id), date date)")
            c.execute("INSERT INTO ads VALUES ('xad', %s, 'Eski')", (SITE,))
            c.execute("INSERT INTO ads SELECT DISTINCT ad_id,site_id,'Existing' FROM findings WHERE ad_id IS NOT NULL ON CONFLICT DO NOTHING")
            c.execute("ALTER TABLE findings ADD CONSTRAINT findings_ad_id_fkey FOREIGN KEY (ad_id) REFERENCES ads(id)")
            fid = c.execute("INSERT INTO findings (site_id,ad_id,title,detail,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,"
                            "lost_per_day,evidence,action) VALUES (%s,'xad','t','d','{}',0,0,0,0,1,0,'[]','a') "
                            "RETURNING id", (SITE,)).fetchone()["id"]
            c.execute(sql)
            got = {"ads": c.execute("SELECT to_regclass('ads') r").fetchone()["r"],
                   "ad_insights": c.execute("SELECT to_regclass('ad_insights') r").fetchone()["r"],
                   "finding": c.execute("SELECT ad_id FROM findings WHERE id=%s", (fid,)).fetchone()}
            raise psycopg.Rollback()
    assert got == {"ads": None, "ad_insights": None, "finding": {"ad_id": "xad"}}


# ---------------------------------------------------------------- real model (opt-in)
@pytest.mark.skipif(not (config.LLM_API_KEY and __import__("os").getenv("LLM_E2E") == "1"),
                    reason="LLM_E2E=1 and LLM_API_KEY run the real model")
def test_real_model_investigation():
    ev = run(chat_mod.chat_stream(SITE, None, "Kış kabanı — video reklamı neden satmıyor? İncele.", {}))
    tools = [s["tool"] for s in of(ev, "step")]
    assert "get_ad_metrics" in tools and "compare_cohorts" in tools
    assert text(ev) and ev[-1]["event"] == "done"


def test_readiness_separates_no_data_from_insufficient_data(monkeypatch):
    """no_data: connected + account selected but never synced / no ad has spend or sessions.
    insufficient_data: data exists but no ad reaches the 30-session rule."""
    from app.agent import routes

    def status(last_sync):
        return {"connected": True, "account": {"id": "a"}, "last_sync_at": last_sync}

    def ready(last_sync, rows):
        monkeypatch.setattr(routes.meta_store, "status", lambda site: status(last_sync))
        monkeypatch.setattr(routes.T, "ad_table", lambda f: (rows, 0.0))
        return routes._readiness("any-site")

    few = [{"spend": 12.0, "sessions": 5, "loss_status": "low_data"}]
    never = ready(None, [])
    assert never["reason_code"] == "no_data" and "senkronize" in never["reason"] and never["ready"] is False
    assert ready("2026-12-01T00:00:00+00:00", [])["reason_code"] == "no_data"
    assert ready("2026-12-01T00:00:00+00:00", [{"spend": 0, "sessions": 0, "loss_status": "no_spend"}])["reason_code"] == "no_data"
    low = ready("2026-12-01T00:00:00+00:00", few)
    assert low["reason_code"] == "insufficient_data" and low["reason"] == T.NO_DATA
    assert ready("2026-12-01T00:00:00+00:00", [{"spend": 9, "sessions": 40, "loss_status": "ok"}])["ready"] is True


def test_suggestions_question_sets_by_screen(monkeypatch):
    """Overview/campaigns get the ad and loss questions only when ready; compare keeps its own set."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.agent import routes
    client = TestClient(app)

    def questions(page, ready):
        monkeypatch.setattr(routes, "_readiness", lambda *a, **k: {"ready": ready, "reason_code": None, "reason": None})
        r = client.get("/api/agent/suggestions", params={"site": SITE, "page": page})
        assert r.status_code == 200
        return r.json()["questions"]

    ad_loss = ["En çok para kaybettiren reklam hangisi?", "Sitede satışı en çok engelleyen sorun ne?"]
    for page in ("overview", "campaigns"):
        assert questions(page, True) == ad_loss
        assert questions(page, False) != ad_loss
        assert not any("reklam" in s for s in questions(page, False))
    # compare is never replaced by the ad questions, ready or not
    assert questions("compare", True) == questions("compare", False) == [
        "Hangi kaynak mobilde kötü?", "Masaüstü ile mobil farkı nereden geliyor?"]


def test_thread_endpoint_returns_object_messages_with_text_and_findings():
    """GET /api/agent/threads/{id}: every message content is an object; text and finding_id/finding survive."""
    import uuid
    from fastapi.testclient import TestClient
    from app.main import app
    tid = "thr-" + uuid.uuid4().hex[:8]
    with conn() as c:
        c.execute("INSERT INTO agent_threads (id,site_id,title) VALUES (%s,%s,'Şekil')", (tid, SITE))
        fid = c.execute("INSERT INTO findings (site_id,origin,title,detail,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,lost_per_day,"
                        "evidence,action,status) VALUES (%s,'agent','T','D','{}'::jsonb,.01,100,.05,100,.01,1,'[]'::jsonb,'A','pending') "
                        "RETURNING id", (SITE,)).fetchone()
    fid = fid["id"]
    chat_mod.add_message(tid, "user", {"text": "Soru?", "context": {"page": "overview"}})
    chat_mod.add_message(tid, "assistant", {"text": "Yanıt"})
    chat_mod.add_message(tid, "assistant", {"finding_id": fid})
    body = TestClient(app).get(f"/api/agent/threads/{tid}", params={"site": SITE}).json()
    msgs = body["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "assistant"]
    assert all(isinstance(m["content"], dict) for m in msgs)
    assert msgs[0]["content"]["text"] == "Soru?" and msgs[1]["content"]["text"] == "Yanıt"
    assert msgs[2]["content"]["finding_id"] == fid and msgs[2]["content"]["finding"]["id"] == fid
    assert body["site"] == SITE and body["title"] == "Şekil"


def test_tool_output_is_redacted_before_the_model(monkeypatch):
    """agent.md "Privacy": visitor data in a tool result is masked; the number guard never sees the masked digits;
    session ids stay for evidence links."""
    sid = "3f2b8c1e-9a4d-4e2b-8f1a-2c3d4e5f6a7b"
    monkeypatch.setattr(T, "get_session_timeline", lambda site, session_id, **k: {
        "session_id": session_id, "ad": AD1, "duration_s": 42,
        "timeline": "00:03 /hesap/ayse@example.com açıldı\n00:09 '0532 987 65 43' tıklandı\n00:15 /siparis/7654321 açıldı",
        "_types": [], "_pages": []})
    sink = T.Sink()
    tools = {t.name: t for t in T.make_tools(SITE, None, None, sink)}
    out = json.loads(tools["get_session_timeline"].invoke({"session_id": sid}))
    assert out["session_id"] == sid and out["ad"] == AD1
    assert "ayse@example.com" not in out["timeline"] and "987 65 43" not in out["timeline"]
    assert "[e-posta]" in out["timeline"] and "[telefon]" in out["timeline"] and "/siparis/:id" in out["timeline"]
    assert not T.numbers_ok("7654321", sink.numbers) and not T.numbers_ok("987", sink.numbers)
    assert "ayse" not in "".join(sink.outputs)


def test_masked_path_inputs():
    """A path the model copied from masked output: page_prefix becomes its prefix; get_paths explains instead."""
    rule = T.validate_rule({"cohort": {"ad_id": AD1}, "condition": {"page_prefix": "/siparis/:id"},
                            "outcome": {"not_event": "purchase"}}, {"purchase"})
    assert rule["condition"]["page_prefix"] == "/siparis/"
    assert "first_segment" in T.get_paths(SITE, "/siparis/:id")["error"]


def test_session_thread_and_finding_endpoints_are_site_scoped():
    """api.md: session detail, recording, thread and finding approve/reject need `site`; another site's record is 404."""
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    # Prefer a recorded session whose files exist locally; a fresh seed may have none, then any session of the site.
    ids = [r["id"] for r in fetchall("SELECT id FROM sessions WHERE site_id=%s ORDER BY has_recording DESC, id LIMIT 100", (SITE,))]
    sid = next((i for i in ids if q.recording(i, SITE) is not None), ids[0])  # prefer one whose files exist locally
    assert c.get(f"/api/sessions/{sid}", params={"site": SITE}).status_code == 200
    assert c.get(f"/api/sessions/{sid}", params={"site": EMPTY}).status_code == 404
    assert c.get(f"/api/sessions/{sid}").status_code == 422
    if q.recording(sid, SITE) is not None:  # recording files may be absent in a local data dir
        assert c.get(f"/api/sessions/{sid}/recording", params={"site": SITE}).status_code == 200
    assert c.get(f"/api/sessions/{sid}/recording", params={"site": EMPTY}).status_code == 404
    assert c.get(f"/api/sessions/{sid}/recording").status_code == 422

    tid = "thr-scope"
    with conn() as cx:
        cx.execute("INSERT INTO agent_threads (id,site_id,title) VALUES (%s,%s,'Kapsam')", (tid, SITE))
        fid = cx.execute("INSERT INTO findings (site_id,origin,title,detail,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,lost_per_day,"
                         "evidence,action,status) VALUES (%s,'agent','T','D','{}'::jsonb,.01,100,.05,100,.01,1,'[]'::jsonb,'A','pending') "
                         "RETURNING id", (SITE,)).fetchone()["id"]
    assert c.get(f"/api/agent/threads/{tid}", params={"site": SITE}).status_code == 200
    assert c.get(f"/api/agent/threads/{tid}", params={"site": EMPTY}).status_code == 404
    assert c.post(f"/api/findings/{fid}/approve", params={"site": EMPTY}).status_code == 404
    assert c.post(f"/api/findings/{fid}/reject", params={"site": EMPTY}).status_code == 404
    assert fetchone("SELECT status FROM findings WHERE id=%s", (fid,))["status"] == "pending"
    assert c.post(f"/api/findings/{fid}/approve", params={"site": SITE}).json()["status"] == "approved"


def test_session_timeline_tool_refuses_another_sites_session():
    """The agent bound to one site never reads (or sends to the model) another site's session."""
    sid = fetchone("SELECT id FROM sessions WHERE site_id=%s ORDER BY id LIMIT 1", (SITE,))["id"]
    assert T.get_session_timeline(EMPTY, sid) == {"error": "session not found"}
    assert T.get_session_timeline(SITE, sid)["session_id"] == sid
    tools = {t.name: t for t in T.make_tools(EMPTY, None, None, T.Sink())}
    assert json.loads(tools["get_session_timeline"].invoke({"session_id": sid})) == {"error": "session not found"}
