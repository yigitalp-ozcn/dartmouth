"""Behavior and attribution assertions for the single sample scenario."""
from app import query as q
from app.db import fetchall, fetchone, init_schema
import pytest


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    from app.seed.gen import run
    run(verbose=False)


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
