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
