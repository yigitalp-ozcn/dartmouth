"""Faz 3: visitor quality score (contracts/metrics.md, "Visitor quality score"). Hand-built sites; every expected number
is worked out in the comments."""
import json
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import query as q
from app.agent import tools as T
from app.db import conn, fetchall, fetchone
from app.main import app
from app.query import quality as Q
from app.query.meta import _derive

UTC = timezone.utc
client = TestClient(app)
GOAL = {"kind": "event", "match": "purchase"}


def new_site(prefix: str, consent: str = "persistent") -> str:
    site = f"{prefix}-{uuid.uuid4().hex[:8]}"
    with conn() as c:
        c.execute("INSERT INTO sites (id,name,domain,timezone,consent_mode) VALUES (%s,%s,%s,'UTC',%s)",
                  (site, site, f"{site}.example", consent))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,'Buy','event','purchase',true,1)",
                  (site,))
    return site


def drop(site: str):
    with conn() as c:
        c.execute("DELETE FROM sites WHERE id=%s", (site,))


def add_session(c, site, sid, t, vid=None, ad=None, device="mobile", dur=120, landing="/", source=None):
    c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,ad_id,source,device,browser,page_count,"
              "landing_path) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'Safari',1,%s)",
              (sid, site, vid or "v-" + sid, t, t + timedelta(seconds=dur), ad, source or ("meta" if ad else "direct"),
               device, landing))


def ev(c, site, sid, t, type_, vid=None, **kw):
    cols = ["site_id", "session_id", "visitor_id", "ts", "type"] + list(kw)
    vals = [site, sid, vid or "v-" + sid, t, type_] + [json.dumps(v) if k == "props" else v for k, v in kw.items()]
    c.execute(f"INSERT INTO events ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))})", vals)


def E(t0, s, type_, **kw):
    return {"ts": t0 + timedelta(seconds=s), "type": type_, **kw}


T0 = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
SESSION = {"started_at": T0, "device": "mobile", "in_app_browser": True, "landing_path": "/products/kaban", "source": "meta"}


# ====================================================================== features and the window
def test_window_cuts_at_goal_and_60_seconds():
    evs = [E(T0, 0, "page_view", path="/products/kaban"), E(T0, 4, "scroll", scroll_pct=25),
           E(T0, 9, "scroll", scroll_pct=50), E(T0, 12, "size_chart_open"), E(T0, 15, "click"),
           E(T0, 20, "add_to_cart"), E(T0, 30, "purchase"),                  # goal: everything from here is cut
           E(T0, 35, "click"), E(T0, 40, "scroll", scroll_pct=100), E(T0, 70, "page_view", path="/x")]
    f = Q.features(SESSION, evs, GOAL, returning=False, tz="UTC")
    assert f["pages"] == 1 and f["max_scroll"] == 50 and f["product_view"] == 1 and f["custom_events"] == 1
    assert f["add_to_cart"] == 1 and f["clicks"] == 1 and f["first_interaction_s"] == 4 and f["frustration"] == 0
    assert f["device_mobile"] == 1 and f["device_tablet"] == 0 and f["in_app_browser"] == 1
    assert f["landing_product"] == 1 and sum(f[f"landing_{k}"] for k in Q.LANDINGS) == 1
    assert f["source_meta"] == 1 and sum(f[f"source_{k}"] for k in Q.SOURCES) == 1
    assert f["hour_sin"] == pytest.approx(-0.5) and f["hour_cos"] == pytest.approx(-0.8660, abs=1e-4)   # 14:00 = 210°
    # without a goal the window is the first 60 s: the click at 35 s and the 100 % scroll count, the 70 s page does not
    g = Q.features(SESSION, evs, None, returning=False, tz="UTC")
    assert g["clicks"] == 2 and g["max_scroll"] == 100 and g["pages"] == 1


def test_window_is_the_only_input_no_leakage():
    """Two sessions identical up to the goal give the same features whatever happens after it."""
    head = [E(T0, 0, "page_view", path="/"), E(T0, 3, "click"), E(T0, 10, "purchase")]
    a = Q.features(SESSION, head + [E(T0, 11, "rage_click"), E(T0, 12, "js_error")], GOAL, False, "UTC")
    b = Q.features(SESSION, head + [E(T0, 15, "form_start")], GOAL, False, "UTC")
    assert a == b and a["frustration"] == 0 and a["form_start"] == 0


def test_custom_events_exclude_builtin_and_commerce():
    evs = [E(T0, 0, "page_view", path="/"), E(T0, 1, "view_item"), E(T0, 2, "begin_checkout"), E(T0, 3, "form_submit"),
           E(T0, 4, "size_chart_open"), E(T0, 5, "video_play")]
    f = Q.features(SESSION, evs, GOAL, False, "UTC")
    assert f["custom_events"] == 2 and f["product_view"] == 1        # view_item marks a product view


# ====================================================================== Basit mod
def test_simple_score_hand_computed():
    evs = [E(T0, 0, "page_view", path="/products/kaban"), E(T0, 5, "scroll", scroll_pct=50),
           E(T0, 8, "size_chart_open"), E(T0, 20, "add_to_cart")]
    f = Q.features(SESSION, evs, GOAL, returning=False, tz="UTC")
    score, why = Q.simple_score(f)
    assert score == 0.80                                        # 10 + 15 product + 10 scroll + 10 custom + 35 cart
    # largest |points| first; the two 10-point rules tie and follow the feature order (max_scroll before custom_events)
    assert [r["feature"] for r in why] == ["add_to_cart", "product_view", "max_scroll"]
    assert all(r["direction"] == "+" for r in why)

    idle = Q.features({**SESSION, "landing_path": "/"}, [E(T0, 0, "page_view", path="/")], GOAL, False, "UTC")
    assert Q.simple_score(idle) == (0.0, [{"feature": "first_interaction_s", "direction": "−", "value": 60.0}])  # 10 − 10

    bad = [E(T0, 0, "page_view", path="/products/kaban"), E(T0, 2, "click")] + [E(T0, 3 + i, "rage_click") for i in range(4)]
    s3, w3 = Q.simple_score(Q.features(SESSION, bad, GOAL, returning=True, tz="UTC"))
    assert s3 == 0.05 and w3[0] == {"feature": "frustration", "direction": "−", "value": 4.0}   # 10+15+10(ret)−30 (cap)


def test_qualified_threshold_depends_on_mode():
    assert Q.qualified(0.5, 0) is True and Q.qualified(0.49, 0) is False          # Basit mod: ≥ 0.50
    assert Q.qualified(0.2, 3) is True and Q.qualified(0.19, 3) is False          # Öğrenen mod: ≥ 0.20
    assert Q.qualified(None, None) is None


def test_drift_boundaries():
    assert not Q.drifted(299, 100, 160)                     # fewer than 300 sessions
    assert Q.drifted(1000, 100, 131)                        # gap 31 > 3·√100 = 30 and > 30 % of 100
    assert not Q.drifted(1000, 100, 130)                    # gap 30 is not > 30
    assert not Q.drifted(5000, 400, 461)                    # gap 61 > 60 but not > 120 (30 %)
    assert Q.drifted(5000, 400, 270)                        # gap 130 > 60 and > 120


# ====================================================================== scoring sessions in the database
@pytest.fixture()
def small_site():
    """Four sessions 2 hours ago: s1 visitor V lands on a product page and adds to cart; s2 visitor V comes back later;
    s3 only a page view; s4 is a bot (never scored)."""
    site = new_site("qs")
    t = datetime.now(UTC) - timedelta(hours=2)
    with conn() as c:
        add_session(c, site, f"{site}-1", t, vid="V", landing="/products/kaban")
        ev(c, site, f"{site}-1", t, "page_view", vid="V", path="/products/kaban")
        ev(c, site, f"{site}-1", t + timedelta(seconds=10), "add_to_cart", vid="V")
        add_session(c, site, f"{site}-2", t + timedelta(minutes=40), vid="V")
        ev(c, site, f"{site}-2", t + timedelta(minutes=40), "page_view", vid="V", path="/")
        ev(c, site, f"{site}-2", t + timedelta(minutes=40, seconds=3), "click", vid="V")
        add_session(c, site, f"{site}-3", t)
        ev(c, site, f"{site}-3", t, "page_view", path="/")
        add_session(c, site, f"{site}-4", t)
        c.execute("UPDATE sessions SET is_bot=true WHERE id=%s", (f"{site}-4",))
    yield site
    drop(site)


def _scores(site):
    return {r["id"].rsplit("-", 1)[1]: (r["quality_score"], r["quality_model_version"])
            for r in fetchall("SELECT id, quality_score, quality_model_version FROM sessions WHERE site_id=%s", (site,))}


def test_score_sessions_returning_and_countable(small_site):
    site = small_site
    assert Q.score_sessions("s.quality_at IS NULL", {}, site=site) == 3      # the bot is not countable
    s = _scores(site)
    assert s["1"] == (pytest.approx(0.50), 0)    # 10 + 15 product + 35 cart − 10 (no click or scroll)
    assert s["2"] == (pytest.approx(0.20), 0)    # 10 + 10 returning (V had s1 before)
    assert s["3"] == (pytest.approx(0.00), 0)    # 10 − 10 no interaction
    assert s["4"] == (None, None)
    # in daily mode a visitor is one day: returning is never a feature
    with conn() as c:
        c.execute("UPDATE sites SET consent_mode='daily' WHERE id=%s", (site,))
    Q.score_sessions("TRUE", {}, site=site)
    assert _scores(site)["2"] == (pytest.approx(0.10), 0)
    # the list filter and columns: qualified = ≥ 0.50 in Basit mod -> only s1
    f = q.Filters(site=site)
    assert q.sessions(f, quality="high")["total"] == 1 and q.sessions(f, quality="low")["total"] == 2
    assert q.sessions(f, quality="none")["total"] == 0
    row = q.sessions(f, quality="high")["rows"][0]
    assert row["quality_qualified"] is True and row["quality_reasons"][0]["label"] == "Sepete ekledi"
    d = q.session_detail(f"{site}-1")
    assert d["quality"]["mode"] == "simple" and d["quality"]["qualified"] and d["quality"]["score"] == pytest.approx(0.5)
    with pytest.raises(ValueError):
        q.sessions(f, quality="great")


def test_live_scores_sessions_once_60_seconds_old():
    site = new_site("ql")
    now = datetime.now(UTC)
    try:
        with conn() as c:
            add_session(c, site, f"{site}-old", now - timedelta(seconds=90), dur=89)    # 90 s old: scored on read
            ev(c, site, f"{site}-old", now - timedelta(seconds=90), "page_view", path="/products/kaban")
            add_session(c, site, f"{site}-new", now - timedelta(seconds=30), dur=29)    # 30 s old: not yet
            ev(c, site, f"{site}-new", now - timedelta(seconds=30), "page_view", path="/")
        r = {x["session_id"].rsplit("-", 1)[1]: x for x in client.get(f"/api/live?site={site}").json()["rows"]}
        assert r["old"]["quality_score"] == pytest.approx(0.15) and r["old"]["qualified"] is False   # 10 + 15 − 10 idle
        assert r["new"]["quality_score"] is None and r["new"]["qualified"] is None
    finally:
        drop(site)


def test_meta_tree_quality_fields():
    m = _derive({"spend": 10.0, "impressions": 0, "inline_link_clicks": 0, "sessions": 40, "goal_sessions": 4,
                 "frustrated_sessions": 0, "scored_sessions": 0, "quality_scored": 40, "qualified_sessions": 10,
                 "quality_sum": 12.0}, True)
    assert m["avg_quality"] == 0.3 and m["qualified_share"] == 0.25 and "quality_sum" not in m
    z = _derive({"spend": 0.0, "impressions": 0, "inline_link_clicks": 0, "sessions": 0, "goal_sessions": 0,
                 "frustrated_sessions": 0, "scored_sessions": 0, "quality_scored": 0, "qualified_sessions": 0,
                 "quality_sum": 0.0}, True)
    assert z["avg_quality"] is None and z["qualified_share"] is None                # null, never 0


# ====================================================================== Öğrenen mod
def build_learning_site(n: int = 1200, seed: int = 7) -> str:
    """n sessions over the last 60 days, one every ~70 minutes, closed. Half add to cart; a cart session buys with
    p = 0.35 (after 40 s), a non-cart session with p = 0.02: about 0.5·n·0.37 ≈ 220 goals at n = 1200."""
    site = new_site("qm")
    rng = random.Random(seed)
    start = datetime.now(UTC) - timedelta(days=60)
    with conn() as c:
        for k in range(n):
            sid = f"{site}-{k:05d}"
            t = start + timedelta(minutes=70 * k)
            cart = rng.random() < 0.5
            ad = "AD1" if k % 3 else "AD2"
            add_session(c, site, sid, t, ad=ad, landing="/products/kaban" if cart else "/")
            ev(c, site, sid, t, "page_view", path="/products/kaban" if cart else "/")
            if cart:
                ev(c, site, sid, t + timedelta(seconds=5), "scroll", scroll_pct=50)
                ev(c, site, sid, t + timedelta(seconds=20), "add_to_cart")
            if rng.random() < (0.35 if cart else 0.02):
                ev(c, site, sid, t + timedelta(seconds=40), "purchase")
    return site


@pytest.fixture(scope="module")
def learning_site(tmp_path_factory):
    import app.query.quality as mod
    old = mod.DATA_DIR
    mod.DATA_DIR = tmp_path_factory.mktemp("qdata")
    site = build_learning_site()
    yield site
    drop(site)
    mod.DATA_DIR = old


def test_not_eligible_below_threshold():
    site = build_learning_site(n=200, seed=1)
    try:
        r = Q.train(site)
        p = r["progress"]
        assert r["result"] == "not_eligible" and r["model"] is None and not p["eligible"]
        assert p["sessions"] == 200 and p["missing_sessions"] == 800 and p["missing_goals"] == max(0, 50 - p["goals"])
        info = client.get(f"/api/quality/model?site={site}").json()
        assert info["mode"] == "simple" and info["active"] is None and info["qualified_min"] == 0.5
        assert info["progress"]["missing_sessions"] == 800 and len(info["simple_rules"]) == 9
        assert {"key": "returning", "label": "Geri gelen ziyaretçi"}.items() <= next(
            f for f in info["features"] if f["key"] == "returning").items()
        assert client.post(f"/api/quality/retrain?site={site}").json()["result"] == "not_eligible"
    finally:
        drop(site)


def test_train_promote_reject_and_rescore(learning_site):
    site = learning_site
    Q.score_sessions("TRUE", {}, site=site)                                  # Basit mod first
    assert {r["v"] for r in fetchall("SELECT DISTINCT quality_model_version v FROM sessions WHERE site_id=%s", (site,))} == {0}

    r = Q.train(site)
    m = r["model"]
    assert r["result"] == "accepted" and m["active"] and m["version"] == 1
    # time split: 1200 sessions, the last 20 % (240) test, the earlier 960 train
    assert m["train_sessions"] == 960 and m["test_sessions"] == 240
    assert m["test_from"] > m["data_from"] and m["metrics"]["auc"] >= Q.MIN_AUC
    assert set(m["candidates"]) == {"logistic", "boosting"}
    chosen = m["candidates"][m["kind"]]                                       # the lower Brier wins
    other = m["candidates"]["boosting" if m["kind"] == "logistic" else "logistic"]
    assert chosen["brier"] <= other["brier"]
    assert len(m["metrics"]["calibration"]) == 10 and sum(b["sessions"] for b in m["metrics"]["calibration"]) == 240
    assert m["importances"][0]["feature"] in ("add_to_cart", "landing_product", "product_view", "max_scroll", "clicks",
                                              "first_interaction_s")
    assert "İlk model" in m["reason"] and not m["is_sample"]
    # every session of the last 35 days is rescored by the model; reasons name present features only
    rows = fetchall("SELECT quality_model_version v, quality_reasons r, started_at FROM sessions WHERE site_id=%s", (site,))
    recent = [x for x in rows if x["started_at"] >= datetime.now(UTC) - timedelta(days=35)]
    assert recent and all(x["v"] == 1 for x in recent)
    for x in recent:
        assert len(x["r"]) <= 3 and not any(rr["feature"] in Q.NO_REASON for rr in x["r"])
        assert not any(rr["feature"] in Q.PRESENT_ONLY and not rr["value"] for rr in x["r"])
    assert Q.load_model(site) is not None and (Q.DATA_DIR / "models" / site / "1.joblib").exists()

    # retraining on the same data cannot beat the active AUC by 0.01: rejected, version 1 stays active
    r2 = Q.train(site)
    assert r2["result"] == "rejected" and r2["model"]["version"] == 2 and not r2["model"]["active"]
    assert r2["model"]["active_metrics"]["version"] == 1 and "Etkin model (sürüm 1) kaldı" in r2["model"]["reason"]
    assert fetchone("SELECT version FROM quality_models WHERE site_id=%s AND active", (site,))["version"] == 1

    info = client.get(f"/api/quality/model?site={site}").json()
    assert info["mode"] == "learned" and info["qualified_min"] == 0.2 and info["active"]["version"] == 1
    assert [h["decision"] for h in info["history"]] == ["rejected", "accepted"]

    # pending sessions scored by the learned model
    t = datetime.now(UTC) - timedelta(minutes=5)
    with conn() as c:
        add_session(c, site, f"{site}-late", t, landing="/products/kaban")
        ev(c, site, f"{site}-late", t, "page_view", path="/products/kaban")
        ev(c, site, f"{site}-late", t + timedelta(seconds=20), "add_to_cart")
    assert Q.score_pending() >= 1
    late = fetchone("SELECT quality_score, quality_model_version FROM sessions WHERE id=%s", (f"{site}-late",))
    assert late["quality_model_version"] == 1 and 0.1 < late["quality_score"] < 0.7     # a cart session: ~35 %

    # the drift check: the model is calibrated on its own data, so no alert
    assert Q.check_drift(site) == []

    # agent tool: per ad, comparison AD2 vs the other ads
    out = T.get_audience_quality(site, "AD2")
    assert out["mode"] == "Öğrenen mod" and out["model_version"] == 1 and out["qualified_threshold_pct"] == 20.0
    by = {a["ad"]: a for a in out["ads"]}
    raw = Q.audience(q.Filters(site=site), "AD2")
    a1 = next(a for a in raw["ads"] if a["ad_id"] == "AD1")
    assert by["AD1"]["scored_sessions"] == a1["scored"] > 0 and by["AD1"]["qualified_sessions"] == a1["qualified"]
    assert by["AD1"]["qualified_pct"] == round(a1["qualified"] / a1["scored"] * 100, 1)
    assert out["comparison"]["ad"]["ad"] == "AD2" and out["comparison"]["other_ads"]["scored_sessions"] == a1["scored"]
    assert out["comparison"]["p"] == raw["comparison"]["p"] and isinstance(out["comparison"]["significant"], bool)


def test_quality_routes_unknown_site():
    assert client.get("/api/quality/model?site=nope-x").status_code == 404
    assert client.post("/api/quality/retrain?site=nope-x").status_code == 404
