"""Behavior and attribution assertions for the single sample scenario."""
from app import query as q
from app.db import fetchall, fetchone, init_schema
import pytest


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    from app.seed.gen import run
    from app.seed.record import attach
    run(verbose=False)
    attach(verbose=False)  # keep the sample recordings the browser tests replay


def test_sample_volume_and_campaigns():
    f = q.Filters(site="demo")
    overview = q.overview(f)
    assert 2500 <= overview["cards"]["sessions"]["value"] <= 4200
    rows = q.campaigns(f, "ad_id")["rows"]
    assert any(r["key"] == "120210000000000001" for r in rows)
    assert all(0 <= r["cvr"] <= 1 for r in rows)
    assert sum(r["sessions"] for r in rows) == overview["cards"]["sessions"]["value"]


def test_behavior_profiles():
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND has_rage_click AND ad_id='120210000000000001' AND device='mobile'")["n"] > 100
    assert fetchone("SELECT count(*) n FROM events WHERE site_id='demo' AND type='js_error' AND path='/checkout'")["n"] > 10
    assert fetchone("SELECT count(*) n FROM events WHERE site_id='demo' AND type='form_submit'")["n"] > 10
    sources = {r["source"] for r in fetchall("SELECT DISTINCT source FROM sessions WHERE site_id='demo'")}
    assert {"meta", "google", "direct", "organic_social"} <= sources
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND ad_id IS NOT NULL AND utm_campaign IS NOT NULL")["n"] > 1000


def test_previous_period_available():
    overview = q.overview(q.Filters(site="demo"))
    assert overview["cards"]["sessions"]["prev"] > 1500


def _ads_by_name(tree):
    return {a["name"]: a for c in tree["campaigns"] for st in c["adsets"] for a in st["ads"]}


def test_lost_money_story():
    """contracts/sample-scenario.md: the video ad loses by far the most, carousel and returning shoppers ~0,
    knitwear in between; every ad has enough data in the default 14 days."""
    tree = q.meta_campaigns(q.Filters(site="demo"))
    ads = _ads_by_name(tree)
    video, carousel = ads["Kış kabanı — video"], ads["Kış kabanı — carousel"]
    knit, returning = ads["Triko — görsel"], ads["Geri dönen müşteriler — katalog"]
    assert {a["loss_status"] for a in ads.values()} == {"ok"}
    assert video["lost_money"] > 2 * knit["lost_money"] > 0
    assert carousel["lost_money"] <= 0.05 * carousel["spend"] and returning["lost_money"] <= 0.05 * returning["spend"]
    assert knit["lost_money"] > 0.2 * knit["spend"]
    assert tree["top_loss_ad"]["name"] == "Kış kabanı — video"
    # each ad is rounded to cents on its own, so the sum may differ from the rounded total by rounding only
    assert abs(tree["totals"]["lost_money"] - sum(a["lost_money"] for a in ads.values())) <= 0.005 * len(ads)


def test_measurement_story():
    rows = {r["ad_name"]: r for r in q.meta_measurement(q.Filters(site="demo"))["rows"]}
    assert rows["Geri dönen müşteriler — katalog"]["status"] == "over"
    assert 1.6 <= rows["Geri dönen müşteriler — katalog"]["ratio"] <= 2.4
    assert rows["Triko — görsel"]["status"] == "under" and 0.3 <= rows["Triko — görsel"]["ratio"] <= 0.7
    assert rows["Kış kabanı — video"]["status"] == "consistent"
    assert rows["Kış kabanı — carousel"]["status"] == "consistent"
    goals = {g["match"]: g["meta_action_type"] for g in q.get_goals("demo")}
    assert goals == {"purchase": "offsite_conversion.fb_pixel_purchase",
                     "add_to_cart": "offsite_conversion.fb_pixel_add_to_cart", "form_submit": "lead"}


# ---------------- 90-day history (sample-scenario.md, "90-day history") ----------------
def test_history_keeps_every_number_of_the_last_28_days():
    from datetime import datetime, timezone
    from app.seed import gen
    now = datetime(2026, 12, 6, 7, 30, tzinfo=timezone.utc)
    plain, full = gen.generate(now, history=False), gen.generate(now)
    assert [r for r in full["sessions"] if not r[0].startswith(gen.HIST_PREFIX)] == plain["sessions"]
    assert [e for e in full["events"] if not e[1].startswith(gen.HIST_PREFIX)] == plain["events"]
    hist = [r for r in full["sessions"] if r[0].startswith(gen.HIST_PREFIX)]
    window = datetime(2026, 11, 9, tzinfo=timezone.utc)
    assert len(hist) > 10000 and max(r[3] for r in hist) < window - __import__("datetime").timedelta(hours=3)
    assert min(r[3] for r in hist).date().isoformat() == "2026-09-08"     # 89 days before the run date


def _days_ago(col="s.started_at"):
    return f"(current_date - ({col} AT TIME ZONE 'UTC')::date)"


def test_history_timeline():
    d = _days_ago()
    # the video ad was healthy before the site update
    assert fetchone(f"SELECT count(*) n FROM sessions s WHERE site_id='demo' AND ad_id='120210000000000001' "
                    f"AND has_rage_click AND {d} > 42")["n"] == 0
    assert fetchone(f"SELECT count(*) n FROM sessions s WHERE site_id='demo' AND ad_id='120210000000000001' "
                    f"AND has_rage_click AND {d} BETWEEN 29 AND 42")["n"] > 50
    # the payment outage: only inside its days, then fixed
    pay = fetchall(f"SELECT {d} AS ago FROM sessions s JOIN events e ON e.session_id=s.id AND e.type='api_error' "
                   f"AND e.props->>'path'='/api/payment/init' WHERE s.site_id='demo'")
    assert len(pay) > 50 and all(57 <= r["ago"] <= 70 for r in pay)
    # Safari checkout error only from its day
    saf = fetchall(f"SELECT {d} AS ago FROM sessions s JOIN events e ON e.session_id=s.id AND e.type='js_error' "
                   f"AND e.props->>'file'='/static/checkout.js' WHERE s.site_id='demo' AND s.is_synthetic")
    assert saf and max(r["ago"] for r in saf) <= 29
    # knitwear checkout Pixel and the double Purchase start on their days
    nopix = fetchall(f"SELECT DISTINCT {d} AS ago FROM sessions s JOIN events e ON e.session_id=s.id AND e.type='page_view' "
                     f"AND e.props->>'pixel_present'='false' WHERE s.site_id='demo' AND s.is_synthetic")
    assert nopix and max(r["ago"] for r in nopix) <= 33
    twice = fetchall(f"SELECT {d} AS ago FROM sessions s JOIN events e ON e.session_id=s.id AND e.type='pixel_event' "
                     f"AND e.props->>'event_name'='Purchase' WHERE s.site_id='demo' "
                     f"AND s.ad_id='120210000000000004' GROUP BY s.id, 1 HAVING count(*) > 1")
    assert twice and max(r["ago"] for r in twice) <= 38


def _meta_vs_ours(ad, older_than):
    di = "(current_date - i.date)"
    meta = fetchone(f"SELECT coalesce(sum((x->>'value')::int),0) n FROM meta_insights_daily i, jsonb_array_elements(i.actions) x "
                    f"WHERE i.site_id='demo' AND i.ad_id=%s AND x->>'action_type'='offsite_conversion.fb_pixel_purchase' "
                    f"AND {di} {older_than}", (ad,))["n"]
    ours = fetchone(f"SELECT count(DISTINCT s.id) n FROM sessions s JOIN events e ON e.session_id=s.id AND e.type='purchase' "
                    f"WHERE s.site_id='demo' AND s.is_synthetic AND s.ad_id=%s "
                    f"AND (current_date - (s.started_at AT TIME ZONE 'UTC' + interval '3 hours')::date) {older_than}", (ad,))["n"]
    return meta, ours


def test_history_meta_counts_and_fatigue():
    for ad in ("120210000000000003", "120210000000000004"):       # consistent before the Pixel broke
        meta, ours = _meta_vs_ours(ad, "> 45")
        assert ours >= 30 and abs(meta - ours) <= 0.15 * ours
    meta, ours = _meta_vs_ours("120210000000000004", "< 28")
    assert meta > 1.6 * ours
    ctr = fetchall("SELECT (current_date - date) > 60 AS old, sum(inline_link_clicks)::float / sum(impressions) AS ctr "
                   "FROM meta_insights_daily WHERE site_id='demo' AND ad_id='120210000000000001' GROUP BY 1")
    by = {r["old"]: r["ctr"] for r in ctr}
    assert by[True] > 1.3 * by[False]                              # the video ad tires


def test_history_quality_model_versions():
    rows = fetchall("SELECT version, created_at, decision, active FROM quality_models WHERE site_id='demo' ORDER BY version")
    assert len(rows) >= 10 and sum(r["active"] for r in rows) <= 1
    assert [r["version"] for r in rows] == list(range(1, len(rows) + 1))
    assert rows[0]["decision"] == "accepted"
    assert fetchone("SELECT count(*) n FROM quality_models WHERE site_id='demo' AND created_at < now() - interval '50 days'")["n"] >= 2
