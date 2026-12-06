"""Pixel health (contracts/metrics.md, "Pixel health"): our events vs the Pixel's browser events vs CAPI vs what Meta
reports, pages without the Pixel, sessions where it never loaded, dedup and latency. Numbers only; never invented."""
import time
from datetime import datetime, timedelta, timezone

from ..db import fetchall, fetchone
from .core import LOW_DATA_MIN, Filters, goal_sql, period_bounds, primary_goal, where

UTC = timezone.utc
MISSING_SHARE = 0.10
BLOCKED_SHARE = 0.20
UNDER, OVER = 0.75, 1.25
CAPI_FAIL = 0.05
DEDUP_MIN = 0.50
STATUS_ORDER = ("no_pixel", "pixel_missing_pages", "pixel_blocked_high", "pixel_undercount", "pixel_overcount",
                "capi_failing", "no_dedup")
_DQ_CACHE: dict = {}
DQ_TTL = 3600

# a pixel_event counts only when its page view had the Pixel loaded (a blocked Pixel sent nothing)
_LOADED = ("EXISTS (SELECT 1 FROM events pv WHERE pv.session_id=e.session_id AND pv.type='page_view' "
           "AND pv.props->>'page_view_id' = e.props->>'page_view_id' AND pv.props->>'pixel_loaded'='true')")


def _ratio(a, b):
    return round(a / b, 4) if b else None


def _meta_reported(f: Filters, action: str | None) -> float | None:
    if not action:
        return None
    acct = fetchone("SELECT id FROM meta_ad_accounts WHERE site_id=%s AND is_selected", (f.site,))
    if not acct:
        return None
    r = fetchone("SELECT coalesce(sum((x->>'value')::numeric),0) AS n, count(*) AS k FROM meta_insights_daily i "
                 "JOIN meta_ads a ON a.site_id=i.site_id AND a.id=i.ad_id AND a.account_id=%(a)s "
                 "CROSS JOIN LATERAL jsonb_array_elements(i.actions) x "
                 "WHERE i.site_id=%(s)s AND i.date BETWEEN %(d0)s AND %(d1)s AND x->>'action_type'=%(t)s",
                 {"s": f.site, "a": acct["id"], "d0": f.date_from, "d1": f.date_to, "t": action})
    return float(r["n"]) if r["k"] else None   # Meta never reported this action: unknown, not zero


def _dataset_quality(site: str, pixel_id: str | None) -> dict:
    from ..meta import capi, graph, store
    from ..meta.policy import is_sample
    if is_sample(site):
        return {"available": False, "reason": "sample", "events": []}
    if not pixel_id:
        return {"available": False, "reason": "no_pixel", "events": []}
    hit = _DQ_CACHE.get((site, pixel_id))
    if hit and time.time() - hit[0] < DQ_TTL:
        return hit[1]
    path, params = f"{pixel_id}/dataset_quality", {"fields": "web{event_match_quality,event_name}"}
    tries = []
    if capi.token(site):
        tries.append(lambda: capi.get_with_capi_token(path, params, capi.token(site)))
    if store.get_token(site):
        def via_connection():
            with graph.Graph(store.get_token(site)) as g:
                return g.get(path, params)
        tries.append(via_connection)
    out = {"available": False, "reason": "no_token", "events": []}
    for call in tries:
        try:
            js = call()
            evs = []
            for w in (js.get("web") or []):
                emq = w.get("event_match_quality") or {}
                evs.append({"event_name": w.get("event_name"), "score": emq.get("composite_score")})
            out = {"available": True, "reason": None, "events": evs}
            break
        except graph.MetaError as e:
            out = {"available": False, "reason": "meta_error", "message": e.message[:200], "events": []}
        except Exception as e:  # network etc.: shown as unavailable, never invented
            out = {"available": False, "reason": "meta_error", "message": type(e).__name__, "events": []}
    _DQ_CACHE[(site, pixel_id)] = (time.time(), out)
    return out


def pixel_health(f: Filters, with_quality: bool = True) -> dict:
    from ..meta import capi
    f = f.resolved()
    params: dict = {}
    w = where(f, params)
    t0, t1 = period_bounds(f)
    goal = primary_goal(f.site, f.goal_id)
    capi.ensure_defaults(f.site)
    maps = fetchall("SELECT source, meta_event, send_capi FROM capi_mappings WHERE site_id=%s ORDER BY source", (f.site,))
    goals = {f"goal:{g['id']}": g for g in fetchall("SELECT * FROM goals WHERE site_id=%s", (f.site,))}

    ev_counts = {r["type"]: int(r["n"]) for r in fetchall(
        f"SELECT e.type, count(*) n FROM events e JOIN sessions s ON s.id=e.session_id WHERE {w} GROUP BY 1", params)}
    px_counts = {r["name"]: int(r["n"]) for r in fetchall(
        f"SELECT e.props->>'event_name' AS name, count(*) n FROM events e JOIN sessions s ON s.id=e.session_id "
        f"WHERE {w} AND e.type='pixel_event' AND {_LOADED} GROUP BY 1", params)}
    capi_rows = fetchall("SELECT o.event_name, o.status, count(*) n FROM capi_outbox o WHERE o.site_id=%(s)s "
                         "AND o.event_time >= %(t0)s AND o.event_time < %(t1)s GROUP BY 1,2",
                         {"s": f.site, "t0": t0, "t1": t1})
    capi_by: dict = {}
    for r in capi_rows:
        capi_by.setdefault(r["event_name"], {})[r["status"]] = int(r["n"])
    audit = None

    events = []
    for m in maps:
        src, ev = m["source"], m["meta_event"]
        g = goals.get(src) if src.startswith("goal:") else next(
            (x for x in goals.values() if x["kind"] == "event" and x["match"] == src), None)
        if src.startswith("goal:"):
            gp: dict = {}
            ours = fetchone(f"SELECT count(*) n FROM sessions s WHERE {w} AND {goal_sql(g, gp)}", {**params, **gp})["n"] \
                if g else 0
        else:
            ours = ev_counts.get(src, 0)
        row = {"meta_event": ev, "source": src, "ours": int(ours), "goal_sessions": None, "pixel": px_counts.get(ev, 0),
               "capi": capi_by.get(ev, {}), "send_capi": m["send_capi"], "is_primary": False,
               "action_type": None, "meta_reported": None}
        row["pixel_ratio"] = _ratio(row["pixel"], row["ours"])
        if goal and g and g["id"] == goal["id"]:
            # the primary goal: Meta's number is exactly the measurement audit's (one definition, one query)
            from .insights import meta_measurement
            audit = audit or meta_measurement(f)
            gp = {}
            row["goal_sessions"] = int(fetchone(f"SELECT count(*) n FROM sessions s WHERE {w} AND {goal_sql(goal, gp)}",
                                                {**params, **gp})["n"])
            row["is_primary"] = True
            row["action_type"] = goal.get("meta_action_type") or None
            if audit["available"] and row["action_type"]:
                row["meta_reported"] = round(sum(float(r["meta_count"] or 0) for r in audit["rows"]), 2)
        else:
            row["action_type"] = (g or {}).get("meta_action_type") or capi.HEALTH_ACTION.get(ev)
            row["meta_reported"] = _meta_reported(f, row["action_type"])
        events.append(row)
    events.sort(key=lambda r: (not r["is_primary"], list(capi.STANDARD_EVENTS).index(r["meta_event"])
                               if r["meta_event"] in capi.STANDARD_EVENTS else 99, r["source"]))

    # pages without the Pixel (page views that carry the Pixel state)
    pages = fetchall(
        f"SELECT e.path, count(*) pv, count(*) FILTER (WHERE e.props->>'pixel_present'='false') AS without, "
        f"count(DISTINCT e.session_id) FILTER (WHERE e.props->>'pixel_present'='false') AS sessions "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE {w} AND e.type='page_view' "
        f"AND e.props ? 'pixel_present' GROUP BY 1", params)
    tracked_pv = sum(int(p["pv"]) for p in pages)
    with_pixel_pv = sum(int(p["pv"]) - int(p["without"]) for p in pages)
    missing = sorted(({"path": p["path"], "page_views": int(p["pv"]), "without": int(p["without"]),
                       "share": _ratio(int(p["without"]), int(p["pv"])), "sessions": int(p["sessions"]),
                       "low_data": int(p["pv"]) < LOW_DATA_MIN}
                      for p in pages if p["without"]), key=lambda r: (-r["without"], r["path"] or ""))[:20]

    # sessions with a Pixel on a page that never loaded it
    nl_sql = (f"SELECT s.browser, s.device, bool_or(e.props->>'pixel_loaded'='true') AS loaded FROM events e "
              f"JOIN sessions s ON s.id=e.session_id WHERE {w} AND e.type='page_view' "
              f"AND e.props->>'pixel_present'='true' GROUP BY s.id, s.browser, s.device")
    per = fetchall(nl_sql, params)

    def split(key):
        agg: dict = {}
        for r in per:
            k = r[key] or "?"
            a = agg.setdefault(k, [0, 0])
            a[1] += 1
            a[0] += 0 if r["loaded"] else 1
        return sorted(({"key": k, "sessions": v[0], "base": v[1], "share": _ratio(v[0], v[1]),
                        "low_data": v[1] < LOW_DATA_MIN} for k, v in agg.items()), key=lambda r: (-r["sessions"], r["key"]))
    nl_n = sum(1 for r in per if not r["loaded"])
    not_loaded = {"sessions": nl_n, "base": len(per), "share": _ratio(nl_n, len(per)), "low_data": len(per) < LOW_DATA_MIN,
                  "by_browser": split("browser"), "by_device": split("device")}

    # dedup and latency over CAPI rows that left (sent) or would have (preview)
    dd = fetchone(
        "SELECT count(*) base, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM events e WHERE e.session_id=o.session_id "
        f"AND e.type='pixel_event' AND e.props->>'event_id'=o.event_id AND {_LOADED})) matched, "
        "percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM o.sent_at - o.event_time)) AS lat "
        "FROM capi_outbox o WHERE o.site_id=%(s)s AND o.status IN ('sent','preview') AND o.source <> 'quality' "
        "AND o.event_time >= %(t0)s AND o.event_time < %(t1)s", {"s": f.site, "t0": t0, "t1": t1})
    dedup = {"matched": int(dd["matched"]), "base": int(dd["base"]), "rate": _ratio(int(dd["matched"]), int(dd["base"])),
             "low_data": int(dd["base"]) < LOW_DATA_MIN}
    fail = fetchone("SELECT count(*) FILTER (WHERE status='failed') f, count(*) FILTER (WHERE status IN ('sent','failed')) n "
                    "FROM capi_outbox WHERE site_id=%(s)s AND event_time >= %(t0)s AND event_time < %(t1)s",
                    {"s": f.site, "t0": t0, "t1": t1})

    statuses = []
    if with_pixel_pv == 0:
        statuses.append({"code": "no_pixel", "numbers": {"page_views": tracked_pv}})
    else:
        bad = [p for p in missing if p["page_views"] >= LOW_DATA_MIN and (p["share"] or 0) > MISSING_SHARE]
        if bad:
            statuses.append({"code": "pixel_missing_pages", "numbers": {
                "paths": [{k: p[k] for k in ("path", "without", "page_views", "share")} for p in bad[:5]]}})
        groups = [("all", None, not_loaded)] + [("browser", g["key"], g) for g in not_loaded["by_browser"]] + \
                 [("device", g["key"], g) for g in not_loaded["by_device"]]
        hot = [{"by": by, "key": k, "sessions": g["sessions"], "base": g["base"], "share": g["share"]}
               for by, k, g in groups if g["base"] >= LOW_DATA_MIN and (g["share"] or 0) > BLOCKED_SHARE]
        if hot:
            statuses.append({"code": "pixel_blocked_high", "numbers": {"groups": hot[:4]}})
        for code, test in (("pixel_undercount", lambda r: r["pixel"] < UNDER * r["ours"]),
                           ("pixel_overcount", lambda r: r["pixel"] > OVER * r["ours"])):
            hits = [{"meta_event": r["meta_event"], "ours": r["ours"], "pixel": r["pixel"], "ratio": r["pixel_ratio"]}
                    for r in events if r["ours"] >= LOW_DATA_MIN and r["meta_event"] != "PageView" and test(r)]
            if hits:
                statuses.append({"code": code, "numbers": {"events": hits}})
    if int(fail["n"]) >= LOW_DATA_MIN and int(fail["f"]) / int(fail["n"]) > CAPI_FAIL:
        statuses.append({"code": "capi_failing", "numbers": {"failed": int(fail["f"]), "base": int(fail["n"]),
                                                              "share": _ratio(int(fail["f"]), int(fail["n"]))}})
    if dedup["base"] >= LOW_DATA_MIN and (dedup["rate"] or 0) < DEDUP_MIN:
        statuses.append({"code": "no_dedup", "numbers": dedup})

    px = capi.selected_pixel(f.site)
    return {"status": statuses[0]["code"] if statuses else "ok", "statuses": statuses, "events": events,
            "pages_without_pixel": missing, "tracked_page_views": tracked_pv, "not_loaded": not_loaded, "dedup": dedup,
            "latency_s": round(float(dd["lat"]), 1) if dd["lat"] is not None else None,
            "capi_failed": {"failed": int(fail["f"]), "base": int(fail["n"])},
            "dataset_quality": _dataset_quality(f.site, px and px["id"]) if with_quality else None,
            "pixel": px, "low_data_min": LOW_DATA_MIN,
            "period": {"from": f.date_from.isoformat(), "to": f.date_to.isoformat()}}


def check_alerts(site: str, now: datetime | None = None) -> list[dict]:
    """Daily: the statuses of the last 7 days become `pixel` alerts (alerts.store applies the quiet period)."""
    now = now or datetime.now(UTC)
    from .core import today, site_tz
    tz = site_tz(site)
    d1 = today(tz, now) - timedelta(days=1)
    h = pixel_health(Filters(site=site, date_from=d1 - timedelta(days=6), date_to=d1, now=now), with_quality=False)
    return [{"kind": "pixel", "key": s["code"], "bucket": d1.isoformat(), "data": {**s["numbers"], "code": s["code"]}}
            for s in h["statuses"] if s["code"] != "no_pixel"]
