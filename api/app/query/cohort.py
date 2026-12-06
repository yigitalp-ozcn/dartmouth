"""Cohort rules + two-proportion z-test (metrics.md §Cohort test / §Rules). Used by the agent and seed."""
import math

from ..db import fetchall, fetchone
from .core import LOW_DATA_MIN, Filters, where

COHORT_KEYS = {"ad_id": "ad_id", "device": "device", "browser": "browser", "source": "source"}


def filters_from_rule(rule: dict, base: Filters) -> Filters:
    """Group A filters: base period/site + rule.cohort keys (ad_id, device, browser, source)."""
    kw = {v: rule.get("cohort", {}).get(k) for k, v in COHORT_KEYS.items() if rule.get("cohort", {}).get(k)}
    return base.with_(**kw)


def _cond_sql(cond: dict, params: dict, pfx: str) -> list[str]:
    out = []
    if cond.get("after_event"):
        params[pfx + "ae"] = cond["after_event"]
        out.append(f"EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id AND e.type=%({pfx}ae)s)")
    if cond.get("has_event"):
        params[pfx + "he"] = cond["has_event"]
        out.append(f"EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id AND e.type=%({pfx}he)s)")
    if cond.get("has_rage_click"):
        out.append("s.has_rage_click")
    if cond.get("has_error"):
        out.append("s.has_error")
    if cond.get("has_signal"):      # a frustration signal in the session's breakdown (metrics.md, "Frustration score")
        params[pfx + "sg"] = cond["has_signal"]
        out.append(f"s.frustration_signals ? %({pfx}sg)s")
    if cond.get("clicked"):         # a click on one element (impact card from a heatmap element)
        ck = cond["clicked"]
        params[pfx + "cs"] = ck["selector"]
        page = ""
        if ck.get("path"):
            params[pfx + "cp"] = ck["path"]
            page = f" AND e.path=%({pfx}cp)s"
        out.append(f"EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id AND e.type IN ('click','rage_click','dead_click') "
                   f"AND e.selector=%({pfx}cs)s{page})")
    if cond.get("page_prefix"):
        params[pfx + "pp"] = cond["page_prefix"]
        out.append(f"EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id AND e.type='page_view' "
                   f"AND e.path LIKE %({pfx}pp)s || '%%')")
    return out


def _outcome_sql(rule: dict, params: dict, pfx: str) -> str:
    oc, cond = rule.get("outcome", {}), rule.get("condition", {})
    if "exit_within_s" in oc:
        params[pfx + "ex"] = float(oc["exit_within_s"])
        return "EXTRACT(EPOCH FROM (s.ended_at - s.started_at)) <= %(" + pfx + "ex)s"
    ev = oc.get("event") or oc.get("not_event")
    if not ev:
        raise ValueError("outcome needs event | not_event | exit_within_s")
    params[pfx + "oe"] = ev
    extra = ""
    if cond.get("after_event"):
        params[pfx + "ae2"] = cond["after_event"]
        extra = (f" AND e.ts >= (SELECT min(x.ts) FROM events x WHERE x.session_id=s.id "
                 f"AND x.type=%({pfx}ae2)s)")
    has = f"EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id AND e.type=%({pfx}oe)s{extra})"
    return has if "event" in oc else f"NOT {has}"


def _is_negative(rule: dict) -> bool:
    """True if a HIGHER outcome rate means worse (not_event / exit_within_s)."""
    oc = rule.get("outcome", {})
    return "not_event" in oc or "exit_within_s" in oc


def cohort_rate(rule: dict, f: Filters, pfx: str = "c_") -> dict:
    """Sessions matching filters+condition = n; those matching outcome = hits. Rule uses its own condition/outcome;
    `f` carries site/period/ad/device (use filters_from_rule(rule, base) for the rule's own cohort)."""
    f = f.resolved()
    params: dict = {}
    w = where(f, params, "s", pfx)
    conds = [w] + _cond_sql(rule.get("condition", {}), params, pfx)
    oc = _outcome_sql(rule, params, pfx)
    r = fetchone(f"SELECT count(*) AS n, count(*) FILTER (WHERE {oc}) AS hits FROM sessions s "
                 f"WHERE {' AND '.join(conds)}", params)
    n, hits = r["n"], r["hits"]
    rate = hits / n if n else 0.0
    return {"n": n, "hits": hits, "rate": rate,
            "positive_rate": (1 - rate) if ("not_event" in rule.get("outcome", {}) and n) else rate}


def z_test(h1: int, n1: int, h2: int, n2: int) -> tuple[float, float]:
    if not n1 or not n2:
        return 0.0, 1.0
    p1, p2 = h1 / n1, h2 / n2
    pp = (h1 + h2) / (n1 + n2)
    se = (pp * (1 - pp) * (1 / n1 + 1 / n2)) ** 0.5
    if se == 0:
        return 0.0, 1.0
    z = (p1 - p2) / se
    return z, math.erfc(abs(z) / math.sqrt(2))  # = 2 * norm.sf(|z|)


def compare_cohorts(rule: dict, group_a: Filters, group_b: Filters, rule_b: dict | None = None) -> dict:
    """Two-proportion z-test A vs B. Pass iff p<0.05, n_a>=30, n_b>=30 and A is *worse* than B
    (higher rate for not_event/exit_within_s outcomes, lower for event outcomes).
    rule_b optionally overrides the condition used for group B (default: same rule)."""
    a = cohort_rate(rule, group_a, "a_")
    b = cohort_rate(rule_b or rule, group_b, "b_")
    z, p = z_test(a["hits"], a["n"], b["hits"], b["n"])
    worse = (a["rate"] > b["rate"]) if _is_negative(rule) else (a["rate"] < b["rate"])
    passed = p < 0.05 and a["n"] >= LOW_DATA_MIN and b["n"] >= LOW_DATA_MIN and worse
    return {"a": a, "b": b, "z": z, "p_value": p, "direction_ok": worse, "passed": passed}


def lost_share(rule: dict, f: Filters, goal_id: int | None = None) -> float:
    """Share of the ad's lost (non-goal) sessions that match the rule cohort + condition + outcome."""
    from .core import goal_sql, primary_goal
    f = f.resolved()
    goal = primary_goal(f.site, goal_id)
    params: dict = {}
    w = where(f.with_(device=None, browser=None, source=None), params, "s", "l_")
    gs = goal_sql(goal, params, "s", "l_g")
    sub = filters_from_rule(rule, f)
    wc = where(sub, params, "s", "m_")
    conds = [wc] + _cond_sql(rule.get("condition", {}), params, "m_") + [_outcome_sql(rule, params, "m_"),
                                                                       f"NOT ({gs})"]
    tot = fetchone(f"SELECT count(*) AS n FROM sessions s WHERE {w} AND NOT ({gs})", params)["n"]
    hit = fetchone(f"SELECT count(*) AS n FROM sessions s WHERE {' AND '.join(conds)}", params)["n"]
    return hit / tot if tot else 0.0


def evidence(rule: dict, f: Filters, limit: int = 5, only_hits: bool = True, key_event: str | None = None) -> list[dict]:
    """4-6 example sessions of the rule cohort; prefers rage-click / error sessions. t_ms = key event time."""
    f = f.resolved()
    params: dict = {}
    w = where(f, params, "s", "ev_")
    cond = rule.get("condition", {})
    conds = [w] + _cond_sql(cond, params, "ev_")
    if only_hits:
        conds.append(_outcome_sql(rule, params, "ev_o_"))
    key_type = key_event or cond.get("after_event") or ("js_error" if cond.get("has_error") else
                                           "rage_click" if cond.get("has_rage_click") else cond.get("has_event"))
    params["kt"] = key_type
    params["lim"] = limit
    rows = fetchall(
        f"SELECT s.id, s.has_rage_click, s.has_error, s.started_at, s.ended_at, "
        f"(SELECT min(e.ts) FROM events e WHERE e.session_id=s.id AND e.type=%(kt)s) AS kts, "
        f"(SELECT coalesce(sum(coalesce((e.props->>'count')::int,1)),0) FROM events e WHERE e.session_id=s.id AND e.type='rage_click') AS rage, "
        f"(SELECT max(e.props->>'message') FROM events e WHERE e.session_id=s.id AND e.type='js_error') AS err "
        f"FROM sessions s WHERE {' AND '.join(conds)} "
        f"ORDER BY (s.has_rage_click OR s.has_error) DESC, s.started_at DESC, s.id LIMIT %(lim)s", params)
    out = []
    for r in rows:
        if r["kts"]:
            t_ms = int((r["kts"] - r["started_at"]).total_seconds() * 1000)
        else:
            t_ms = int((r["ended_at"] - r["started_at"]).total_seconds() * 1000)
        note = {"size_chart_open": "beden tablosu açıldı", "js_error": "JS hatası", "rage_click": "öfke tıklaması",
                "begin_checkout": "ödemeye geçildi"}.get(key_type, "oturum")
        if r["rage"]:
            note += f", {r['rage']} kez aynı yere tıklama"
        elif r["err"]:
            note += f": {r['err']}"
        elif "exit_within_s" in rule.get("outcome", {}):
            note = f"{t_ms // 1000} sn içinde çıkış"
        out.append({"session_id": r["id"], "t_ms": t_ms, "note": note})
    return out
