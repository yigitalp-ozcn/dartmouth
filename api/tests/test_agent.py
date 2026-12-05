"""Agent tests: heuristic mode (LLM forced off) and mock-LLM mode. Needs the seeded 'demo' site."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app import query as q
from app.agent import chat as chat_mod, investigate as inv_mod, llm, tools as T
from app.agent.investigate import investigate
from app.db import conn, fetchall, fetchone, init_schema

SITE = "demo"
AD1 = "120210000000000001"
EMPTY = "agempty"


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
    top = T.ad_table(q.Filters(site=SITE).resolved())[0][0]
    assert top["ad_id"] == AD1 and top["loss_status"] == "ok"
    worst_event = next(s["match"] for s in q.get_steps(SITE) if s["key"] == top["worst_step"]["key"])
    assert f["rule"]["outcome"] == {"not_event": worst_event} and f["device"] == "mobile"
    assert f["p_value"] < 0.05 and f["n_ad"] >= 30 and f["n_cmp"] >= 30 and f["rate_ad"] < f["rate_cmp"]
    assert 0 < f["lost_per_day"] <= top["lost_per_day"]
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
    assert T.NO_DATA in " ".join(d["delta"] for d in of(ev, "text"))
    assert of(ev, "done")


# ---------------------------------------------------------------- heuristic chat
def test_chat_top_lost_ad(no_llm, cleanup_agent_findings):
    ev = run(chat_mod.chat_stream(SITE, None, "En çok para kaybettiren reklam hangisi?", {"page": "ads"}))
    names = [e["event"] for e in ev]
    assert names[0] == "thread" and names[-1] == "done"
    assert "step" in names
    text = "".join(d["delta"] for d in of(ev, "text"))
    assert "Kış kabanı — video" in text and "₺" in text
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
    assert T.NO_DATA in text and "₺" not in text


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
    state = {"n": 0, "final": "En çok kaybettiren reklam Kış kabanı — video, yaklaşık ₺6.548 kayıp. Önerim: incele."}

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
    assert "₺6.548" in "".join(d["delta"] for d in of(ev, "text"))
    # invented number -> answer rejected, heuristic (verified) answer shown instead
    state.update(n=0, final="Bu reklam yaklaşık ₺9999 kaybettirdi.")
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


# ---------------------------------------------------------------- new structure (compute_losses, meta_*, no ads tables)
def test_agent_loss_equals_campaigns(no_llm, cleanup_agent_findings):
    """The ad and money the agent states are exactly Kampanyalar's (meta_campaigns -> compute_losses)."""
    f = q.Filters(site=SITE).resolved()
    tree = q.meta_campaigns(f)
    ads = {a["id"]: a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    rows, _ = T.ad_table(f)
    assert {r["ad_id"] for r in rows} == set(ads)
    for r in rows:
        a = ads[r["ad_id"]]
        assert (r["lost_money"], r["lost_per_day"], r["loss_status"]) == (a["lost_money"], a["lost_per_day"], a["loss_status"])
    top = tree["top_loss_ad"]
    assert rows[0]["ad_id"] == top["id"]
    m = T.get_ad_metrics(SITE)
    assert m["ads"][0]["lost_money"] == round(top["lost_money"]) and m["currency"] == tree["currency"]
    text = "".join(d["delta"] for d in of(run(chat_mod.chat_stream(SITE, None, "En çok para kaybettiren reklam hangisi?", {})), "text"))
    assert T.money(top["lost_money"], tree["currency"]) in text
    assert T.money(ads[top["id"]]["lost_per_day"], tree["currency"]) in text
    fnd = of(run(investigate(SITE)), "finding")[0]
    assert fnd["ad_id"] == top["id"] and 0 < fnd["lost_per_day"] <= ads[top["id"]]["lost_per_day"]


def test_not_ok_ads_are_never_picked(no_llm, monkeypatch):
    real = T.ad_table

    def patched(status_for_top):
        def fake(base):
            rows, bench = real(base)
            rows = [dict(r) for r in rows]
            rows[0].update(loss_status=status_for_top, lost_money=None, lost_per_day=None)
            return rows, bench
        return fake
    for st in ("low_data", "no_spend", "no_baseline"):
        monkeypatch.setattr(T, "ad_table", patched(st))
        rows, _ = T.ad_table(T.base_filters(SITE))
        row, msg = inv_mod.pick_target(SITE, T.base_filters(SITE), None)
        assert msg is None and row["ad_id"] != rows[0]["ad_id"] and row["loss_status"] == "ok"
        _, msg = inv_mod.pick_target(SITE, T.base_filters(SITE), rows[0]["ad_id"])
        assert msg and T.NO_DATA in msg  # asked for explicitly: explained, not investigated
    monkeypatch.setattr(T, "ad_table", lambda base: ([dict(r, loss_status="low_data", lost_money=None)
                                                      for r in real(base)[0]], 0.0))
    row, msg = inv_mod.pick_target(SITE, T.base_filters(SITE), None)
    assert row is None and msg == T.NO_DATA


def test_no_data_empty_answer(no_llm):
    for gen in (investigate(EMPTY), chat_mod.chat_stream(EMPTY, None, "Kış kabanı neden satmıyor?", {}),
                chat_mod.chat_stream(EMPTY, None, "En çok para kaybettiren reklam hangisi?", {})):
        ev = run(gen)
        assert of(ev, "done") and not of(ev, "finding")
        assert T.NO_DATA in "".join(d["delta"] for d in of(ev, "text"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        st = c.get("/api/agent/status", params={"site": EMPTY}).json()
        assert st["ready"] is False and st["reason"] == T.NO_DATA and st["mode"] in ("basic", "llm")
        assert c.get("/api/agent/status", params={"site": SITE}).json()["ready"] is True
        assert c.get("/api/findings", params={"site": EMPTY}).json() == []


def test_no_query_touches_old_ad_tables(no_llm, cleanup_agent_findings):
    import re as _re
    for t in ("ads", "ad_insights"):
        assert fetchone("SELECT to_regclass(%s) r", (t,))["r"] is None
    pat = _re.compile(r"\b(FROM|JOIN|INTO|UPDATE|TABLE)\s+(IF\s+(NOT\s+)?EXISTS\s+)?(ads|ad_insights)\b", _re.I)
    app_dir = Path(__file__).resolve().parents[1] / "app"
    hits = [str(p) for p in app_dir.rglob("*.py") if pat.search(p.read_text(encoding="utf-8"))]
    assert hits == []
    sql = (app_dir / "schema.sql").read_text(encoding="utf-8")
    lines = [sql[sql.rfind("\n", 0, m.start()) + 1:sql.find("\n", m.end())] for m in pat.finditer(sql)]
    assert lines == ["DROP TABLE IF EXISTS ad_insights;", "DROP TABLE IF EXISTS ads CASCADE;"]  # only the DROPs
    # a full investigation + chat would raise UndefinedTable if anything still read them
    assert of(run(investigate(SITE)), "done")
    assert of(run(chat_mod.chat_stream(SITE, None, "Genel durum nasıl?", {})), "done")


def test_schema_drops_old_ad_tables_keeps_findings():
    """On a database from the prototype (ads + FK from findings), the schema drops ads/ad_insights and keeps findings
    rows (rolled back afterwards)."""
    import psycopg
    sql = (Path(__file__).resolve().parents[1] / "app" / "schema.sql").read_text(encoding="utf-8")
    got = {}
    with conn() as c:
        with c.transaction():
            c.execute("CREATE TABLE ads (id text PRIMARY KEY, site_id text, name text)")
            c.execute("CREATE TABLE ad_insights (ad_id text REFERENCES ads(id), date date)")
            c.execute("INSERT INTO ads VALUES ('xad', %s, 'Eski')", (SITE,))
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
