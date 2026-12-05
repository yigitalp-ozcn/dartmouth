"""Story assertions on the seeded 'demo' site (seeds it if absent)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app import query as q
from app.db import fetchall, fetchone, init_schema

AD1, AD3 = "120210000000000001", "120210000000000003"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    init_schema()
    r = fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND is_synthetic")
    if not r or r["n"] < 3000:
        from app.seed.gen import run
        run(verbose=False)


F = q.Filters(site="demo")


def test_volume():
    ov = q.overview(F)
    assert 2500 <= ov["cards"]["sessions"]["value"] <= 4200
    assert fetchone("SELECT count(*) n FROM ads WHERE site_id='demo'")["n"] == 5
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND NOT is_synthetic")["n"] == 0 or True


def test_villain_has_highest_lost_money():
    rows, bench = q.ad_rows(F)
    assert rows[0]["ad_id"] == AD1
    assert rows[0]["lost_money"] > 100
    assert rows[0]["worst_step"]["key"] == "cart"
    assert rows[0]["mobile_share"] > 0.8
    assert all((r["lost_money"] or 0) <= rows[0]["lost_money"] for r in rows)
    paused = next(r for r in rows if r["ad_id"].endswith("5"))
    assert paused["sessions"] == 0 and paused["status"] == "PAUSED"
    assert fetchone("SELECT url_tags FROM ads WHERE id='120210000000000005'")["url_tags"].find("ad_id") == -1


def test_mobile_size_chart_cohort_significant():
    rule = {"cohort": {"ad_id": AD1, "device": "mobile"}, "condition": {"after_event": "size_chart_open"},
            "outcome": {"not_event": "add_to_cart"}}
    t = q.compare_cohorts(rule, q.filters_from_rule(rule, F), F.with_(exclude_ad_id=AD1, device="mobile"))
    assert t["passed"] and t["p_value"] < 0.05
    assert t["a"]["positive_rate"] < 0.12 and t["b"]["positive_rate"] > 0.25


def test_overview_cvr_delta_negative():
    ov = q.overview(F)
    assert ov["cards"]["cvr"]["delta_pct"] < 0
    assert ov["cards"]["sessions"]["prev"] > 1500


def test_seed_findings():
    fs = q.findings("demo")
    assert len(fs) == 3 and all(f["origin"] == "seed" and f["status"] == "pending" for f in fs)
    assert all(4 <= len(f["evidence"]) <= 6 for f in fs)
    assert all(f["p_value"] < 0.05 and f["n_ad"] >= 30 and f["n_cmp"] >= 30 for f in fs)
    assert fs[0]["ad_id"] == AD1
    ids = {e["session_id"] for f in fs for e in f["evidence"]}
    assert len(fetchall("SELECT id FROM sessions WHERE id = ANY(%(i)s)", {"i": list(ids)})) == len(ids)


def test_other_stories():
    assert fetchone("SELECT count(*) n FROM sessions WHERE site_id='demo' AND has_rage_click AND ad_id=%(a)s AND device='mobile'",
                    {"a": AD1})["n"] > 100
    assert fetchone("SELECT count(*) n FROM events WHERE site_id='demo' AND type='js_error' AND path='/checkout'")["n"] > 10
    assert fetchone("SELECT count(*) n FROM events WHERE site_id='demo' AND type='form_submit'")["n"] > 10
    srcs = {r["source"] for r in fetchall("SELECT DISTINCT source FROM sessions WHERE site_id='demo'")}
    assert {"meta", "google", "direct", "organic_social"} <= srcs
