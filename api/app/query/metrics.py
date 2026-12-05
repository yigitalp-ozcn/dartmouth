"""Ads table, overview, funnel, ad detail. Definitions: contracts/metrics.md."""
from datetime import timedelta

from ..db import fetchall, fetchone
from .core import (Filters, DEVICE_LABELS, delta, get_goals, get_steps, goal_sql, iso, num,
                   primary_goal, ratio, step_selects, step_sql, where)

LOW_DATA = 30


# ---------------- findings (read) ----------------
def _finding(r: dict) -> dict:
    return {"id": r["id"], "ad_id": r["ad_id"], "ad_name": r.get("ad_name"), "created_at": iso(r["created_at"]),
            "title": r["title"], "detail": r["detail"], "step_key": r["step_key"], "device": r["device"],
            "rule": r["rule"], "rate_ad": r["rate_ad"], "n_ad": r["n_ad"], "rate_cmp": r["rate_cmp"],
            "n_cmp": r["n_cmp"], "p_value": r["p_value"], "lost_per_day": num(r["lost_per_day"]),
            "evidence": r["evidence"], "action": r["action"], "status": r["status"], "origin": r["origin"]}


def findings(site: str, status: str | None = None, ad_id: str | None = None, limit: int | None = None) -> list[dict]:
    p = {"s": site, "st": status, "ad": ad_id, "lim": limit}
    rows = fetchall(
        "SELECT f.*, a.name AS ad_name FROM findings f LEFT JOIN ads a ON a.id=f.ad_id "
        "WHERE f.site_id=%(s)s AND (%(st)s::text IS NULL OR f.status=%(st)s) "
        "AND (%(ad)s::text IS NULL OR f.ad_id=%(ad)s) "
        "ORDER BY (f.status='pending') DESC, f.lost_per_day DESC, f.id LIMIT %(lim)s", p)
    return [_finding(r) for r in rows]


def set_finding_status(fid: int, status: str) -> dict | None:
    if status not in ("approved", "rejected", "pending"):
        raise ValueError("bad status")
    r = fetchone("UPDATE findings SET status=%(st)s WHERE id=%(i)s RETURNING id", {"st": status, "i": fid})
    if not r:
        return None
    return _finding(fetchone("SELECT f.*, a.name AS ad_name FROM findings f LEFT JOIN ads a ON a.id=f.ad_id "
                             "WHERE f.id=%(i)s", {"i": fid}))


# ---------------- ads ----------------
def ad_rows(f: Filters, with_benchmark: bool = False):
    """AdRow list sorted by lost_money desc. Per-ad benchmark = pooled cvr of the OTHER ads (leave-one-out),
    so a dominant ad cannot drag its own benchmark down. Response benchmark_cvr = pooled cvr of all ads."""
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    steps = get_steps(f.site)
    days = f.days
    params: dict = {}
    w = where(f, params, "s", skip=("ad_id", "device"))
    dev = "TRUE"
    if f.device:
        params["dev"] = f.device
        dev = "s.device=%(dev)s"
    sel = ["s.ad_id", "count(*) AS n_all", f"count(*) FILTER (WHERE {dev}) AS n",
           f"count(*) FILTER (WHERE {dev} AND s.device='mobile') AS n_mobile",
           f"count(*) FILTER (WHERE {dev} AND g) AS goal_n"]
    for st in steps:
        sel.append(f"count(*) FILTER (WHERE {dev} AND r{st['idx']}) AS r{st['idx']}")
    inner = ["s.ad_id", "s.device", f"({goal_sql(goal, params)}) AS g"] + step_selects(steps, params)
    sess = {r["ad_id"]: r for r in fetchall(
        f"SELECT {', '.join(sel)} FROM (SELECT {', '.join(inner)} FROM sessions s "
        f"WHERE {w} AND s.ad_id IS NOT NULL) s GROUP BY s.ad_id", params)}
    ads = fetchall("SELECT * FROM ads WHERE site_id=%(s)s ORDER BY id", {"s": f.site})
    ins = {r["ad_id"]: r for r in fetchall(
        "SELECT i.ad_id, sum(spend) spend, sum(impressions) impressions, sum(link_clicks) link_clicks "
        "FROM ad_insights i JOIN ads a ON a.id=i.ad_id WHERE a.site_id=%(s)s AND i.date BETWEEN %(d0)s AND %(d1)s "
        "GROUP BY i.ad_id", {"s": f.site, "d0": f.date_from, "d1": f.date_to})}
    tot_n = sum(r["n"] for r in sess.values())
    tot_g = sum(r["goal_n"] for r in sess.values())
    bench = ratio(tot_g, tot_n)
    tot_steps = {st["idx"]: sum(r[f"r{st['idx']}"] for r in sess.values()) for st in steps}

    def step_rate(c, idx):
        return ratio(c[idx], c[idx - 1]) if idx > 0 else 1.0

    bench_rates = {st["idx"]: step_rate(tot_steps, st["idx"]) for st in steps}
    fnd = {}
    for x in fetchall("SELECT id, ad_id FROM findings WHERE site_id=%(s)s AND ad_id IS NOT NULL "
                      "ORDER BY (status='pending') DESC, lost_per_day DESC, id DESC", {"s": f.site}):
        fnd.setdefault(x["ad_id"], x["id"])
    rows = []
    for a in ads:
        s = sess.get(a["id"])
        i = ins.get(a["id"])
        share = ratio(s["n"], s["n_all"]) if s else 0.0
        spend = float(i["spend"]) * share if i else 0.0
        imps = round(int(i["impressions"]) * share) if i else 0
        clicks = round(int(i["link_clicks"]) * share) if i else 0
        n = s["n"] if s else 0
        g = s["goal_n"] if s else 0
        cvr = ratio(g, n)
        low = n < LOW_DATA
        o_n, o_g = tot_n - n, tot_g - g
        ad_bench = ratio(o_g, o_n) if o_n >= LOW_DATA else bench
        lost = None if low else spend * max(0.0, 1 - (cvr / ad_bench if ad_bench else 1))
        worst = None
        if s and n:
            cnt = {st["idx"]: s[f"r{st['idx']}"] for st in steps}
            other = {k: tot_steps[k] - cnt[k] for k in cnt}
            ad_bench_rates = ({st["idx"]: step_rate(other, st["idx"]) for st in steps}
                              if other[steps[0]["idx"]] >= LOW_DATA else bench_rates)
            best = None
            for st in steps[1:]:
                gap = step_rate(cnt, st["idx"]) - ad_bench_rates[st["idx"]]
                if gap < 0 and (best is None or gap < best[0]):
                    best = (gap, st)
            if best:
                st = best[1]
                worst = {"key": st["key"], "name": st["name"], "rate": round(step_rate(cnt, st["idx"]), 4),
                         "benchmark_rate": round(ad_bench_rates[st["idx"]], 4)}
        rows.append({
            "ad_id": a["id"], "name": a["name"], "campaign_name": a["campaign_name"], "status": a["status"],
            "image_url": a["image_url"], "spend": round(spend, 2), "impressions": imps, "link_clicks": clicks,
            "sessions": n, "goal_sessions": g, "cvr": round(cvr, 4),
            "cost_per_session": round(spend / n, 2) if n else None,
            "cost_per_goal": round(spend / g, 2) if g else None,
            "landing_loss_rate": round(max(0.0, ratio(clicks - n, clicks)), 4) if clicks else 0.0,
            "lost_money": None if lost is None else round(lost, 2),
            "lost_per_day": None if lost is None else round(lost / days, 2),
            "worst_step": worst,
            "mobile_share": round(ratio(s["n_mobile"], n), 4) if s and n else 0.0,
            "low_data": low, "finding_id": fnd.get(a["id"]),
        })
    rows.sort(key=lambda r: (r["lost_money"] is None, -(r["lost_money"] or 0), -r["spend"]))
    if f.ad_id:
        rows = [r for r in rows if r["ad_id"] == f.ad_id]
    return rows, round(bench, 4)


def ads(f: Filters) -> dict:
    rows, bench = ad_rows(f)
    return {"benchmark_cvr": bench, "rows": rows}


def ad_summary(rows: list[dict], days: int) -> dict:
    spend = round(sum(r["spend"] for r in rows), 2)
    goals = sum(r["goal_sessions"] for r in rows)
    lost = round(sum(r["lost_money"] or 0 for r in rows), 2)
    return {"spend": spend, "cost_per_goal": round(spend / goals, 2) if goals else None,
            "lost_money": lost, "lost_per_day": round(lost / days, 2)}


def ad_detail(f: Filters, ad_id: str) -> dict | None:
    f = f.resolved().with_(ad_id=ad_id)
    rows, _ = ad_rows(f)
    if not rows:
        return None
    row = rows[0]
    goal = primary_goal(f.site, f.goal_id)
    params: dict = {}
    w = where(f, params)
    sess = {r["d"]: r for r in fetchall(
        f"SELECT (s.started_at AT TIME ZONE 'UTC')::date AS d, count(*) n, "
        f"count(*) FILTER (WHERE {goal_sql(goal, params)}) g FROM sessions s WHERE {w} GROUP BY 1", params)}
    spend = {r["date"]: float(r["spend"]) for r in fetchall(
        "SELECT date, spend FROM ad_insights WHERE ad_id=%(a)s AND date BETWEEN %(d0)s AND %(d1)s",
        {"a": ad_id, "d0": f.date_from, "d1": f.date_to})}
    daily = []
    d = f.date_from
    while d <= f.date_to:
        s = sess.get(d)
        daily.append({"date": str(d), "spend": round(spend.get(d, 0.0), 2), "sessions": s["n"] if s else 0,
                      "goal_sessions": s["g"] if s else 0})
        d += timedelta(days=1)
    return {**row, "daily": daily, "funnel": funnel(f), "findings": findings(f.site, ad_id=ad_id)}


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
    inner = ["s.ad_id", "s.device"] + step_selects(steps, params)
    sums = ", ".join(f"count(*) FILTER (WHERE r{st['idx']}) AS r{st['idx']}" for st in steps) or "0"
    base = f"FROM (SELECT {', '.join(inner)} FROM sessions s WHERE {w}) q"
    tot = fetchone(f"SELECT {sums} {base}", params)
    out = {"steps": _funnel_steps(tot, steps), "breakdown": []}
    if breakdown:
        col = "device" if breakdown == "device" else "coalesce(ad_id,'none')"
        rows = fetchall(f"SELECT {col} AS k, {sums} {base} GROUP BY 1", params)
        names = {a["id"]: a["name"] for a in fetchall("SELECT id,name FROM ads WHERE site_id=%(s)s", {"s": f.site})}
        for r in sorted(rows, key=lambda r: -r[f"r{steps[0]['idx']}"]):
            label = (DEVICE_LABELS.get(r["k"], r["k"]) if breakdown == "device"
                     else names.get(r["k"], "Reklam dışı"))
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
    sp = {"s": f.site, "d0": f.date_from, "d1": f.date_to, "ad": f.ad_id}
    spend = {r["date"]: float(r["spend"]) for r in fetchall(
        "SELECT i.date, sum(i.spend) spend FROM ad_insights i JOIN ads a ON a.id=i.ad_id "
        "WHERE a.site_id=%(s)s AND i.date BETWEEN %(d0)s AND %(d1)s "
        "AND (%(ad)s::text IS NULL OR i.ad_id=%(ad)s) GROUP BY 1", sp)}
    series = []
    d = f.date_from
    while d <= f.date_to:
        s = sess.get(d)
        series.append({"date": str(d), "sessions": s["n"] if s else 0, "goal_sessions": s["g"] if s else 0,
                       "spend": round(spend.get(d, 0.0), 2)})
        d += timedelta(days=1)
    rows, _ = ad_rows(f)
    return {"period": {"from": str(f.date_from), "to": str(f.date_to), "days": f.days},
            "goal": {"id": goal["id"], "name": goal["name"]} if goal else None,
            "goals": [{"id": g["id"], "name": g["name"], "value": cur[f"g{g['id']}"],
                       "prev": prv[f"g{g['id']}"], "delta_pct": delta(cur[f"g{g['id']}"], prv[f"g{g['id']}"])}
                      for g in goals],
            "cards": cards, "series": series, "ad_summary": ad_summary(rows, f.days),
            "top_findings": findings(f.site, limit=3), "ads": rows}
