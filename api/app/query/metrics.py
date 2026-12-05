"""Campaigns, overview and funnel. Metric definitions live in contracts/metrics.md."""
from datetime import timedelta

from ..db import fetchall, fetchone
from .core import (DEVICE_LABELS, Filters, delta, get_goals, get_steps, goal_sql,
                   primary_goal, ratio, step_selects, where)

LOW_DATA = 30


def campaigns(f: Filters, group_by: str = "utm_campaign") -> dict:
    if group_by not in ("source", "utm_campaign", "ad_id"):
        raise ValueError("group_by must be source|utm_campaign|ad_id")
    goal = primary_goal(f.site, f.goal_id)
    params = {}
    w = where(f, params)
    match = goal_sql(goal, params)
    rows = fetchall(
        f"SELECT NULLIF(s.{group_by}, '') AS key, count(DISTINCT s.visitor_id) AS visitors, "
        f"count(*) AS sessions, count(*) FILTER (WHERE {match}) AS goal_sessions "
        f"FROM sessions s WHERE {w} GROUP BY 1 ORDER BY sessions DESC, key NULLS LAST", params)
    for row in rows:
        row["cvr"] = round(ratio(row["goal_sessions"], row["sessions"]), 4)
    return {"rows": rows}


# ---------------- funnel ----------------
def _funnel_steps(row: dict, steps: list[dict]) -> list[dict]:
    counts = {st["idx"]: row[f"r{st['idx']}"] for st in steps}
    out = []
    first = counts.get(steps[0]["idx"], 0) if steps else 0
    for k, st in enumerate(steps):
        c = counts.get(st["idx"], 0)
        prev = counts.get(steps[k - 1]["idx"], 0) if k else c
        out.append({"key": st["key"], "name": st["name"], "count": c,
                    "rate_prev": round(ratio(c, prev), 4) if k else 1.0,
                    "rate_first": round(ratio(c, first), 4) if k else 1.0})
    return out


def funnel(f: Filters, breakdown: str | None = None) -> dict:
    f = f.resolved()
    steps = get_steps(f.site)
    if breakdown not in (None, "device", "ad"):
        raise ValueError("breakdown must be device|ad")
    params: dict = {}
    w = where(f, params)
    if not steps:
        return {"steps": [], "breakdown": []}
    inner = ["s.ad_id", "s.device"] + step_selects(steps, params)
    sums = ", ".join(f"count(*) FILTER (WHERE r{st['idx']}) AS r{st['idx']}" for st in steps) or "0"
    base = f"FROM (SELECT {', '.join(inner)} FROM sessions s WHERE {w}) q"
    tot = fetchone(f"SELECT {sums} {base}", params)
    out = {"steps": _funnel_steps(tot, steps), "breakdown": []}
    if breakdown:
        col = "device" if breakdown == "device" else "NULLIF(ad_id, '')"
        rows = fetchall(f"SELECT {col} AS k, {sums} {base} GROUP BY 1", params)
        for r in sorted(rows, key=lambda r: -r[f"r{steps[0]['idx']}"]):
            label = (DEVICE_LABELS.get(r["k"], r["k"]) if breakdown == "device"
                     else r["k"] or "Belirtilmemiş")
            out["breakdown"].append({"key": r["k"], "label": label, "steps": _funnel_steps(r, steps)})
    return out


# ---------------- overview ----------------
def _period_counts(f: Filters, goals: list[dict]) -> dict:
    params: dict = {}
    w = where(f, params)
    sel = ["count(*) AS sessions", "count(DISTINCT s.visitor_id) AS visitors"]
    for g in goals:
        sel.append(f"count(*) FILTER (WHERE {goal_sql(g, params, 's', f'g{g['id']}')}) AS g{g['id']}")
    return fetchone(f"SELECT {', '.join(sel)} FROM sessions s WHERE {w}", params)


def overview(f: Filters) -> dict:
    f = f.resolved()
    goals = get_goals(f.site)
    goal = primary_goal(f.site, f.goal_id)
    cur = _period_counts(f, goals)
    prv = _period_counts(f.prev(), goals)
    gid = f"g{goal['id']}" if goal else None

    def card(c, p, k):
        return {"value": c[k], "prev": p[k], "delta_pct": delta(c[k], p[k])}

    cvr_c = ratio(cur[gid], cur["sessions"]) if gid else 0
    cvr_p = ratio(prv[gid], prv["sessions"]) if gid else 0
    cards = {"visitors": card(cur, prv, "visitors"), "sessions": card(cur, prv, "sessions"),
             "goal_sessions": {"value": cur[gid] if gid else 0, "prev": prv[gid] if gid else 0,
                               "delta_pct": delta(cur[gid], prv[gid]) if gid else None},
             "cvr": {"value": round(cvr_c, 4), "prev": round(cvr_p, 4), "delta_pct": delta(cvr_c, cvr_p)}}
    # series
    params: dict = {}
    w = where(f, params)
    sess = {r["d"]: r for r in fetchall(
        f"SELECT (s.started_at AT TIME ZONE 'UTC')::date AS d, count(*) n, "
        f"count(*) FILTER (WHERE {goal_sql(goal, params)}) g FROM sessions s WHERE {w} GROUP BY 1", params)}
    series = []
    d = f.date_from
    while d <= f.date_to:
        s = sess.get(d)
        series.append({"date": str(d), "sessions": s["n"] if s else 0, "goal_sessions": s["g"] if s else 0})
        d += timedelta(days=1)
    return {"period": {"from": str(f.date_from), "to": str(f.date_to), "days": f.days},
            "goal": {"id": goal["id"], "name": goal["name"]} if goal else None,
            "goals": [{"id": g["id"], "name": g["name"], "value": cur[f"g{g['id']}"],
                       "prev": prv[f"g{g['id']}"], "delta_pct": delta(cur[f"g{g['id']}"], prv[f"g{g['id']}"])}
                      for g in goals],
            "cards": cards, "series": series, "sources": campaigns(f, "source")["rows"],
            "campaigns": campaigns(f, "utm_campaign")["rows"]}
