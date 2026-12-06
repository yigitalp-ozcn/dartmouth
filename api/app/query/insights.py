"""Meta insights: lost money and the measurement audit. Definitions: contracts/metrics.md, "Lost money" and
"Measurement audit". The campaign tree, the overview card and any later agent use these functions only."""
from ..db import fetchall, fetchone
from .core import LOW_DATA_MIN, Filters, goal_sql, primary_goal, where

MIN_EVENTS = 10        # audit: both sides below this -> insufficient
LOSS_KEYS = ("baseline_cvr", "baseline_goals", "baseline_sessions", "expected_goals", "lost_money", "lost_per_day",
             "loss_status")  # baseline_goals / baseline_sessions = baseline_cvr (numerator and denominator)

DEFAULT_META_ACTION = {
    "purchase": "offsite_conversion.fb_pixel_purchase",
    "add_to_cart": "offsite_conversion.fb_pixel_add_to_cart",
    "form_submit": "lead",
    "lead": "lead",
    "complete_registration": "offsite_conversion.fb_pixel_complete_registration",
}


def default_meta_action_type(kind: str, match: str) -> str | None:
    return None if kind == "page" else DEFAULT_META_ACTION.get(match)


# ---------------- lost money ----------------
def _null_loss() -> dict:
    return {k: None for k in LOSS_KEYS}


def compute_losses(ads: list[dict], days: int, cost_ok: bool = True) -> dict[str, dict]:
    """ads: [{id, spend, sessions, goal_sessions}] for every ad of the account in the period (not only the visible
    ones). Returns {ad id: {baseline_cvr, expected_goals, lost_money, lost_per_day, loss_status}}."""
    if not cost_ok:
        return {a["id"]: _null_loss() for a in ads}
    scope = [a for a in ads if a["spend"] > 0 and a["sessions"] > 0]
    all_s = sum(a["sessions"] for a in scope)
    all_g = sum(a["goal_sessions"] for a in scope)
    in_scope = {a["id"] for a in scope}
    out: dict[str, dict] = {}
    for a in ads:
        mine = a["id"] in in_scope
        other_s = all_s - (a["sessions"] if mine else 0)
        other_g = all_g - (a["goal_sessions"] if mine else 0)
        others = len(scope) - (1 if mine else 0)
        baseline = other_g / other_s if other_s else None
        expected = a["sessions"] * baseline if baseline is not None else None
        if a["spend"] <= 0:
            status = "no_spend"
        elif others == 0 or not other_g:
            status = "no_baseline"
        elif a["sessions"] < LOW_DATA_MIN or other_s < LOW_DATA_MIN:
            status = "low_data"
        else:
            status = "ok"
        lost = per_day = None
        if status == "ok":
            if a["goal_sessions"] == 0:
                lost = a["spend"]
            else:
                lost = max(0.0, a["spend"] * (1 - a["goal_sessions"] / expected))
            per_day = lost / days
        out[a["id"]] = {
            "baseline_cvr": round(baseline, 4) if baseline is not None else None,
            "baseline_goals": int(other_g) if other_s else None,
            "baseline_sessions": int(other_s) if other_s else None,
            "expected_goals": round(expected, 2) if expected is not None else None,
            "lost_money": round(lost, 2) if lost is not None else None,
            "lost_per_day": round(per_day, 2) if per_day is not None else None,
            "loss_status": status,
            # unrounded values for roll-ups
            "_lost": lost, "_per_day": per_day, "_expected": expected if status == "ok" else None,
            "_in_scope": mine, "_s": a["sessions"], "_g": a["goal_sessions"],
        }
    return out


def roll_up(children: list[dict], cost_ok: bool = True) -> dict:
    """Ad set / campaign / totals row from its ads' compute_losses entries."""
    if not cost_ok:
        return {**_null_loss(), "loss_partial": None}
    if not children:
        return {**_null_loss(), "loss_partial": False}
    ok = [c for c in children if c["loss_status"] == "ok"]
    s = sum(c["_s"] for c in children if c["_in_scope"])
    g = sum(c["_g"] for c in children if c["_in_scope"])
    statuses = {c["loss_status"] for c in children}
    if ok:
        status = "ok"
    elif len(statuses) == 1:
        status = statuses.pop()
    else:
        status = "low_data"
    return {
        "baseline_cvr": round(g / s, 4) if s else None,
        "baseline_goals": int(g) if s else None,
        "baseline_sessions": int(s) if s else None,
        "expected_goals": round(sum(c["_expected"] for c in ok), 2) if ok else None,
        "lost_money": round(sum(c["_lost"] for c in ok), 2) if ok else None,
        "lost_per_day": round(sum(c["_per_day"] for c in ok), 2) if ok else None,
        "loss_status": status,
        "loss_partial": any(c["lost_money"] is None for c in children),
    }


def public(loss: dict) -> dict:
    return {k: loss[k] for k in LOSS_KEYS}


# ---------------- measurement audit ----------------
AUDIT_ORDER = {"over": 0, "under": 1, "insufficient": 2, "consistent": 3, "no_mapping": 4}


def audit_status(meta: float | None, ours: int, mapped: bool) -> str:
    if not mapped:
        return "no_mapping"
    meta = meta or 0
    if meta < MIN_EVENTS and ours < MIN_EVENTS:
        return "insufficient"
    if abs(meta - ours) / max(meta, ours) < 0.25:
        return "consistent"
    if meta > 1.25 * ours:
        return "over"
    return "under"  # not consistent and not over => meta < 0.75 x ours


def _num(v: float):
    return int(v) if float(v).is_integer() else round(float(v), 2)


def meta_measurement(f: Filters) -> dict:
    from ..meta.text import tr_lower
    f = f.resolved()
    counts = {k: 0 for k in AUDIT_ORDER}
    available = not (f.device or f.browser or f.source or f.missing)
    goal = primary_goal(f.site, f.goal_id)
    gout = {"id": goal["id"], "name": goal["name"], "meta_action_type": goal.get("meta_action_type")} if goal else None
    acct = fetchone("SELECT id FROM meta_ad_accounts WHERE site_id=%(s)s AND is_selected", {"s": f.site})
    if not goal or not acct:
        return {"available": available, "goal": gout, "rows": [], "counts": counts}
    action = (goal.get("meta_action_type") or "").strip() or None
    site, aid = f.site, acct["id"]
    ads = fetchall("SELECT a.id, a.name, a.campaign_id, c.name AS campaign_name FROM meta_ads a "
                   "LEFT JOIN meta_campaigns c ON c.site_id=a.site_id AND c.id=a.campaign_id "
                   "WHERE a.site_id=%(s)s AND a.account_id=%(a)s", {"s": site, "a": aid})
    period = {"s": site, "a": aid, "d0": f.date_from, "d1": f.date_to}
    spend = {r["ad_id"]: float(r["spend"]) for r in fetchall(
        "SELECT ad_id, sum(spend) AS spend FROM meta_insights_daily WHERE site_id=%(s)s "
        "AND date BETWEEN %(d0)s AND %(d1)s GROUP BY 1", period)}
    meta = {}
    if action:
        meta = {r["ad_id"]: float(r["n"]) for r in fetchall(
            "SELECT i.ad_id, sum((x->>'value')::numeric) AS n FROM meta_insights_daily i "
            "CROSS JOIN LATERAL jsonb_array_elements(i.actions) x "
            "WHERE i.site_id=%(s)s AND i.date BETWEEN %(d0)s AND %(d1)s AND x->>'action_type' = %(t)s GROUP BY 1",
            {**period, "t": action})}
    params: dict = {}
    w = where(f, params, skip=("ad_id", "utm_campaign"))
    match = goal_sql(goal, params)
    ours = {r["ad"]: (r["sessions"], r["goals"]) for r in fetchall(
        f"SELECT s.ad_id AS ad, count(*) AS sessions, count(*) FILTER (WHERE {match}) AS goals "
        f"FROM sessions s WHERE {w} AND NULLIF(s.ad_id,'') IS NOT NULL GROUP BY 1", params)}
    camp_filter = tr_lower(f.utm_campaign) if f.utm_campaign else None

    rows = []
    for a in ads:
        if f.ad_id and a["id"] != f.ad_id:
            continue
        if camp_filter is not None and tr_lower(a["campaign_name"] or "") != camp_filter:
            continue
        sessions, goals = ours.get(a["id"], (0, 0))
        m = meta.get(a["id"], 0.0)
        if not (spend.get(a["id"]) or sessions or m):
            continue
        row = {"ad_id": a["id"], "ad_name": a["name"], "campaign_name": a["campaign_name"]}
        if not available:
            row.update(meta_count=None, our_goal_sessions=None, diff=None, ratio=None, status=None)
        elif not action:
            row.update(meta_count=None, our_goal_sessions=goals, diff=None, ratio=None, status="no_mapping")
        else:
            row.update(meta_count=_num(m), our_goal_sessions=goals, diff=_num(m - goals),
                       ratio=round(m / goals, 4) if goals else None, status=audit_status(m, goals, True))
        if row["status"]:
            counts[row["status"]] += 1
        rows.append(row)
    rows.sort(key=lambda r: (AUDIT_ORDER.get(r["status"], 9), -abs(r["diff"] or 0), r["ad_name"] or r["ad_id"]))
    return {"available": available, "goal": gout, "rows": rows, "counts": counts}


def action_types(site: str) -> list[dict]:
    return fetchall(
        "SELECT x->>'action_type' AS action_type, count(*)::int AS days FROM meta_insights_daily i "
        "JOIN meta_ad_accounts acc ON acc.site_id=i.site_id AND acc.is_selected "
        "JOIN meta_ads a ON a.site_id=i.site_id AND a.id=i.ad_id AND a.account_id=acc.id "
        "CROSS JOIN LATERAL jsonb_array_elements(i.actions) x "
        "WHERE i.site_id=%(s)s AND x->>'action_type' IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1", {"s": site})
