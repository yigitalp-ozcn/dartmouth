"""Impact card (contracts/metrics.md, "Impact card"): sessions that meet one condition vs the rest of the same population,
the two-proportion z-test of the cohort test, and the condition's share of the ad's lost money (the finding formula)."""
from ..db import fetchone
from .cohort import _cond_sql, z_test
from .core import LOW_DATA_MIN, Filters, get_steps, goal_sql, low, primary_goal, ratio, step_sql, where
from .errors import group_cond_sql, valid_id
from .frustration import SIGNALS

CONDITIONS = ("has_signal", "has_event", "page_prefix", "clicked", "dropped_before_step", "error_group")


def validate_condition(cond, site: str) -> dict:
    """Exactly one known condition with a usable value; raises ValueError otherwise."""
    if not isinstance(cond, dict) or len(cond) != 1:
        raise ValueError("condition needs exactly one of " + ", ".join(CONDITIONS))
    (k, v), = cond.items()
    if k not in CONDITIONS:
        raise ValueError(f"unknown condition {k}")
    if k == "has_signal":
        if v not in SIGNALS:
            raise ValueError(f"unknown signal {v}")
    elif k == "has_event":
        if not isinstance(v, str) or not v.strip() or len(v) > 60:
            raise ValueError("has_event needs an event type")
    elif k == "page_prefix":
        if not isinstance(v, str) or not v.startswith("/") or len(v) > 300:
            raise ValueError("page_prefix must start with /")
    elif k == "clicked":
        if not isinstance(v, dict) or not isinstance(v.get("selector"), str) or not v["selector"].strip():
            raise ValueError("clicked needs a selector")
        if v.get("path") is not None and (not isinstance(v["path"], str) or not v["path"].startswith("/")):
            raise ValueError("clicked.path must start with /")
        v = {"selector": v["selector"][:200], **({"path": v["path"][:300]} if v.get("path") else {})}
    elif k == "error_group":
        if not valid_id(v):
            raise ValueError("error_group needs a group id")
    elif k == "dropped_before_step":
        keys = [st["key"] for st in get_steps(site)]
        if v not in keys:
            raise ValueError(f"unknown step {v}")
        if keys.index(v) == 0:
            raise ValueError("the first step has no drop before it")
    return {k: v}


def _condition_sql(cond: dict, site: str, params: dict) -> str:
    if "dropped_before_step" in cond:
        steps = get_steps(site)
        i = next(i for i, st in enumerate(steps) if st["key"] == cond["dropped_before_step"])
        prev = step_sql(steps[i - 1], params, "s", "ip_prev")
        this = step_sql(steps[i], params, "s", "ip_this")
        return f"(({prev}) AND NOT ({this}))"
    if "error_group" in cond:
        return group_cond_sql(params, cond["error_group"], "ic_eg")
    return " AND ".join(_cond_sql(cond, params, "ic_")) or "TRUE"


def _side(n: int, h: int) -> dict:
    return {"sessions": n, "goal_sessions": h, "rate": round(ratio(h, n), 4) if n else None, "low_data": low(n)}


def _ad_loss(f: Filters, ad_id: str) -> dict | None:
    """The ad's lost money as Kampanyalar shows it; session-only filters (device, …) left out, as Meta cannot split them."""
    from .meta import meta_campaigns
    tree = meta_campaigns(Filters(site=f.site, date_from=f.date_from, date_to=f.date_to, goal_id=f.goal_id, now=f.now))
    for c in tree.get("campaigns", []):
        for s in c["adsets"]:
            for a in s["ads"]:
                if a["id"] == ad_id:
                    return {**a, "currency": tree.get("currency")}
    return None


def impact(f: Filters, condition) -> dict:
    f = f.resolved()
    cond = validate_condition(condition, f.site)
    goal = primary_goal(f.site, f.goal_id)
    params: dict = {}
    w = where(f, params, "s", "i_")
    g = goal_sql(goal, params, "s", "i_g")
    c = f"coalesce(({_condition_sql(cond, f.site, params)}), false)"
    r = fetchone(
        f"SELECT count(*) FILTER (WHERE {c}) AS nm, count(*) FILTER (WHERE {c} AND {g}) AS hm, "
        f"count(*) FILTER (WHERE NOT {c}) AS no, count(*) FILTER (WHERE NOT {c} AND {g}) AS ho "
        f"FROM sessions s WHERE {w}", params)
    nm, hm, no, ho = r["nm"], r["hm"], r["no"], r["ho"]
    p = z_test(hm, nm, ho, no)[1] if nm and no else None
    rm, ro = (hm / nm if nm else None), (ho / no if no else None)
    direction = ("same" if rm is None or ro is None or abs(rm - ro) < 1e-12 else "worse" if rm < ro else "better")
    significant = p is not None and p < 0.05 and nm >= LOW_DATA_MIN and no >= LOW_DATA_MIN
    out = {"condition": cond, "goal": {"id": goal["id"], "name": goal["name"]} if goal else None,
           "matched": _side(nm, hm), "others": _side(no, ho),
           "p_value": None if p is None else round(p, 4), "significant": significant, "direction": direction,
           "loss": None, "reason": None}
    if nm < LOW_DATA_MIN or no < LOW_DATA_MIN:
        out["reason"] = "low_data"
    elif not significant:
        out["reason"] = "not_significant"
    elif direction != "worse":
        out["reason"] = "better"
    elif not f.ad_id:
        out["reason"] = "no_ad"
    else:
        out["loss"] = _loss_share(f, cond, goal)
        if out["loss"] is None:
            out["reason"] = "no_loss"
    return out


def _loss_share(f: Filters, cond: dict, goal) -> dict | None:
    """Finding formula: the ad's loss × share of its non-goal sessions (all devices) that meet the condition and the
    device filter; capped at the ad's loss."""
    ad = _ad_loss(f, f.ad_id)
    if not ad or ad.get("loss_status") != "ok" or not ad.get("lost_money"):
        return None
    params: dict = {}
    w_all = where(f.with_(device=None, browser=None, source=None, missing=()), params, "s", "la_")
    g_all = goal_sql(goal, params, "s", "la_g")
    w = where(f, params, "s", "lm_")
    g = goal_sql(goal, params, "s", "lm_g")
    c = f"coalesce(({_condition_sql(cond, f.site, params)}), false)"
    tot = fetchone(f"SELECT count(*) AS n FROM sessions s WHERE {w_all} AND NOT ({g_all})", params)["n"]
    hit = fetchone(f"SELECT count(*) AS n FROM sessions s WHERE {w} AND {c} AND NOT ({g})", params)["n"]
    share = hit / tot if tot else 0.0
    lost, lpd = float(ad["lost_money"]), float(ad.get("lost_per_day") or 0.0)
    return {"ad_id": ad["id"], "ad_name": ad.get("name"), "currency": ad.get("currency"), "share": round(share, 4),
            "lost_money": round(min(lost, lost * share), 2), "lost_per_day": round(min(lpd, lpd * share), 2)}
