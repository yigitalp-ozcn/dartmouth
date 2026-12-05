"""Reproduce sample findings through the existing statistical verifier, without an LLM."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from ..agent import tools
from ..db import conn
from .gen import AD1, AD3, SITE


def seed_findings(now) -> dict:
    """Returns {"created": n, "warnings": [...]}: a rule that fails verification is reported, never silently skipped."""
    end = now.astimezone(ZoneInfo("Europe/Istanbul")).date()
    rules = [
        {"cohort": {"ad_id": AD1, "device": "mobile"}, "condition": {"after_event": "size_chart_open"}, "outcome": {"not_event": "add_to_cart"}},
        {"cohort": {"ad_id": AD3}, "condition": {"page_prefix": "/products/triko"}, "outcome": {"exit_within_s": 25}},
        {"cohort": {"browser": "Safari", "device": "desktop"}, "condition": {"after_event": "begin_checkout"}, "outcome": {"not_event": "purchase"}},
    ]
    count, warnings = 0, []
    for idx, rule in enumerate(rules, 1):
        verified = tools.verify_rule(SITE, rule, end - timedelta(days=13), end)
        if not verified["passed"]:
            warnings.append(f"Sample finding rule {idx} failed verification and was not created "
                            f"(p={verified.get('p_value')}, n={verified.get('n_ad')}/{verified.get('n_cmp')}, "
                            f"direction_ok={verified.get('direction_ok')}): {rule['cohort']} / {rule['condition']}")
            continue
        text = tools.template_text(rule, tools.facts_of(verified))
        finding = tools.insert_finding(SITE, rule["cohort"].get("ad_id"), verified, text)
        with conn() as c:
            c.execute("UPDATE findings SET origin='seed' WHERE id=%s AND site_id=%s", (finding["id"], SITE))
        count += 1
    return {"created": count, "warnings": warnings}
