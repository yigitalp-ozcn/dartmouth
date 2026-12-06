"""Campaigns, overview and funnel. Metric definitions live in contracts/metrics.md."""
from ..db import fetchall, fetchone
from .core import (DEVICE_LABELS, LOW_DATA_MIN, Filters, day_bucket, delta, delta_pp, get_goals, get_steps, goal_sql,
                   iso, low, num, period_days, primary_goal, ratio, step_selects, where)
from .privacy import privacy_info
from .labels import attribution_label


# ---------------- findings (agent output; read) ----------------
_FINDING_SELECT = ("SELECT f.*, m.name AS ad_name FROM findings f "
                   "LEFT JOIN meta_ads m ON m.site_id=f.site_id AND m.id=f.ad_id ")


def _finding(r: dict) -> dict:
    return {"id": r["id"], "ad_id": r["ad_id"], "ad_name": r.get("ad_name"), "created_at": iso(r["created_at"]),
            "title": r["title"], "detail": r["detail"], "step_key": r["step_key"], "device": r["device"],
            "rule": r["rule"], "rate_ad": r["rate_ad"], "n_ad": r["n_ad"], "rate_cmp": r["rate_cmp"],
            "n_cmp": r["n_cmp"], "p_value": r["p_value"], "lost_per_day": num(r["lost_per_day"]),
            "evidence": r["evidence"], "action": r["action"], "status": r["status"], "origin": r["origin"]}


def _mark_deleted(out: list[dict]) -> list[dict]:
    """Evidence sessions removed by retention or a visitor deletion are marked `deleted` (metrics.md, "Retention")."""
    ids = {e.get("session_id") for f in out for e in (f["evidence"] or []) if isinstance(e, dict)}
    if not ids:
        return out
    alive = {r["id"] for r in fetchall("SELECT id FROM sessions WHERE id = ANY(%(i)s)", {"i": list(ids)})}
    for f in out:
        for e in f["evidence"] or []:
            if isinstance(e, dict):
                e["deleted"] = e.get("session_id") not in alive
    return out


def findings(site: str, status: str | None = None, ad_id: str | None = None, limit: int | None = None) -> list[dict]:
    p = {"s": site, "st": status, "ad": ad_id, "lim": limit}
    rows = fetchall(
        _FINDING_SELECT + "WHERE f.site_id=%(s)s AND (%(st)s::text IS NULL OR f.status=%(st)s) "
        "AND (%(ad)s::text IS NULL OR f.ad_id=%(ad)s) "
        "ORDER BY (f.status='pending') DESC, f.lost_per_day DESC, f.id LIMIT %(lim)s", p)
    return _mark_deleted([_finding(r) for r in rows])


def get_finding(fid: int, site: str | None = None) -> dict | None:
    """None when the finding does not exist or (with `site`) belongs to another site."""
    r = fetchone(_FINDING_SELECT + "WHERE f.id=%(i)s AND (%(s)s::text IS NULL OR f.site_id=%(s)s)",
                 {"i": fid, "s": site})
    return _mark_deleted([_finding(r)])[0] if r else None


def set_finding_status(fid: int, status: str, site: str | None = None) -> dict | None:
    if status not in ("approved", "rejected", "pending"):
        raise ValueError("bad status")
    r = fetchone("UPDATE findings SET status=%(st)s WHERE id=%(i)s AND (%(s)s::text IS NULL OR site_id=%(s)s) "
                 "RETURNING id", {"st": status, "i": fid, "s": site})
    return get_finding(fid, site) if r else None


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
        row["low_data"] = low(row["sessions"])
    return {"rows": rows}


# ---------------- funnel ----------------
def _funnel_steps(row: dict, steps: list[dict]) -> list[dict]:
    counts = {st["idx"]: row[f"r{st['idx']}"] for st in steps}
    out = []
    first = counts.get(steps[0]["idx"], 0) if steps else 0
    for k, st in enumerate(steps):
        c = counts.get(st["idx"], 0)
        prev = counts.get(steps[k - 1]["idx"], 0) if k else c
        out.append({"key": st["key"], "name": st["name"], "count": c, "prev_count": prev,
                    "rate_prev": round(ratio(c, prev), 4) if k else 1.0,
                    "rate_first": round(ratio(c, first), 4) if k else 1.0,
                    "low_data": prev < LOW_DATA_MIN})
    return out


def funnel(f: Filters, breakdown: str | None = None) -> dict:
    f = f.resolved()
    steps = get_steps(f.site)
    if breakdown not in (None, "device", "ad"):
        raise ValueError("breakdown must be device|ad")
    params: dict = {}
    w = where(f, params)
    if not steps:
        return {"steps": [], "breakdown": [], "low_data": True}
    inner = ["s.ad_id", "s.device"] + step_selects(steps, params)
    sums = ", ".join(f"count(*) FILTER (WHERE r{st['idx']}) AS r{st['idx']}" for st in steps) or "0"
    base = f"FROM (SELECT {', '.join(inner)} FROM sessions s WHERE {w}) q"
    tot = fetchone(f"SELECT {sums} {base}", params)
    out = {"steps": _funnel_steps(tot, steps), "breakdown": [],
           "low_data": tot[f"r{steps[0]['idx']}"] < LOW_DATA_MIN}
    if breakdown:
        col = "device" if breakdown == "device" else "NULLIF(ad_id, '')"
        rows = fetchall(f"SELECT {col} AS k, {sums} {base} GROUP BY 1", params)
        for r in sorted(rows, key=lambda r: -r[f"r{steps[0]['idx']}"]):
            label = (DEVICE_LABELS.get(r["k"], r["k"]) if breakdown == "device"
                     else attribution_label("ad", r["k"]))
            out["breakdown"].append({"key": r["k"], "label": label, "steps": _funnel_steps(r, steps)})
    return out


# ---------------- overview ----------------
def _period_counts(f: Filters, goals: list[dict]) -> dict:
    params: dict = {}
    w = where(f, params)
    sel = ["count(*) AS sessions", "count(DISTINCT s.visitor_id) AS visitors",
           "count(*) FILTER (WHERE s.has_recording AND s.has_full_snapshot) AS playable"]
    for g in goals:
        sel.append(f"count(*) FILTER (WHERE {goal_sql(g, params, 's', f'g{g['id']}')}) AS g{g['id']}")
    return fetchone(f"SELECT {', '.join(sel)} FROM sessions s WHERE {w}", params)


def _daily(f: Filters, goal: dict | None) -> dict[int, dict]:
    """Sessions and goal sessions per site-local day of the period, keyed by 1-based day index."""
    params: dict = {}
    w = where(f, params)
    return {r["d"]: r for r in fetchall(
        f"SELECT {day_bucket('s.started_at', f, params)} AS d, count(*) n, "
        f"count(*) FILTER (WHERE {goal_sql(goal, params)}) g FROM sessions s WHERE {w} GROUP BY 1", params)}


def overview(f: Filters) -> dict:
    f = f.resolved()
    goals = get_goals(f.site)
    goal = primary_goal(f.site, f.goal_id)
    pf = f.prev()  # cut at the current local time while today is unfinished (metrics.md)
    partial = f.partial_today
    cur = _period_counts(f, goals)
    prv = _period_counts(pf, goals)
    gid = f"g{goal['id']}" if goal else None

    def card(c, p, k):
        return {"value": c[k], "prev": p[k], "delta_pct": delta(c[k], p[k])}

    cvr_c = ratio(cur[gid], cur["sessions"]) if gid else 0
    cvr_p = ratio(prv[gid], prv["sessions"]) if gid else 0
    cards = {"visitors": card(cur, prv, "visitors"), "sessions": card(cur, prv, "sessions"),
             "goal_sessions": {"value": cur[gid] if gid else 0, "prev": prv[gid] if gid else 0,
                               "delta_pct": delta(cur[gid], prv[gid]) if gid else None},
             "cvr": {"value": round(cvr_c, 4), "prev": round(cvr_p, 4),
                     "delta_pct": delta(cvr_c, cvr_p) if prv["sessions"] else None,
                     "delta_pp": delta_pp(cvr_c, cvr_p, prv["sessions"]) if gid else None}}
    # series: days cut in the site's timezone; the previous period aligned by position (day i <-> day i)
    sess, psess = _daily(f, goal), _daily(pf, goal)
    days = period_days(f)
    series = []
    for i, d in enumerate(days, start=1):
        s, p = sess.get(i), psess.get(i)
        series.append({"date": str(d), "sessions": s["n"] if s else 0, "goal_sessions": s["g"] if s else 0,
                       "prev_sessions": p["n"] if p else 0, "prev_goal_sessions": p["g"] if p else 0,
                       "partial": partial and i == len(days)})
    return {"period": {"from": str(f.date_from), "to": str(f.date_to), "days": f.days,
                       "partial_today": partial, "as_of": iso(f.as_of)},
            "timezone": f.tz, "low_data": low(cur["sessions"]),
            "recording_rate": round(ratio(cur["playable"], cur["sessions"]), 4) if cur["sessions"] else None,
            "recorded_sessions": int(cur["playable"] or 0),
            "goal": {"id": goal["id"], "name": goal["name"]} if goal else None,
            "goals": [{"id": g["id"], "name": g["name"], "value": cur[f"g{g['id']}"],
                       "prev": prv[f"g{g['id']}"], "delta_pct": delta(cur[f"g{g['id']}"], prv[f"g{g['id']}"]),
                       "sessions": cur["sessions"], "low_data": low(cur["sessions"])}
                      for g in goals],
            "cards": cards, "series": series, "sources": campaigns(f, "source")["rows"],
            "campaigns": campaigns(f, "utm_campaign")["rows"], "privacy": privacy_info(f.site)}
