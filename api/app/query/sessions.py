"""Sessions list/detail, recording merge, compare matrix, free-form report query."""
import gzip
import json
import re
from dataclasses import replace
from pathlib import Path
from ..config import DATA_DIR
from ..db import fetchall, fetchone
from ..pageviews import canonical_timeline
from .errors import group_cond_sql, valid_id
from .frustration import FRUSTRATED_MIN, SIGNALS, breakdown
from .quality import qualified, qualified_sql, reasons_out, session_quality
from .core import (LOW_DATA_MIN, BadQuery, Filters, DEVICE_LABELS, countable, day_bucket, get_goals, get_steps, goal_sql,
                   iso, low, period_bounds, period_days, primary_goal, ratio, step_selects, where)


# ---------------- sessions ----------------
def _row(r: dict, steps: list[dict]) -> dict:
    furthest = None
    for st in steps:
        if r.get(f"r{st['idx']}"):
            furthest = st["key"]
    return {"id": r["id"], "visitor_id": r["visitor_id"], "started_at": iso(r["started_at"]), "duration_s": int(r["duration_s"] or 0),
            "page_count": r["page_count"], "device": r["device"], "browser": r["browser"], "os": r["os"],
            "ad_id": r["ad_id"], "utm_source": r["utm_source"], "utm_campaign": r["utm_campaign"], "source": r["source"],
            "landing_path": r["landing_path"], "furthest_step": furthest, "goal_reached": bool(r["goal_hit"]),
            "has_rage_click": r["has_rage_click"], "has_error": r["has_error"], "has_recording": r["has_recording"],
            "frustration_score": r.get("frustration_score"), "frustration_signals": r.get("frustration_signals"),
            "quality_score": r.get("quality_score"), "quality_model_version": r.get("quality_model_version"),
            "quality_qualified": qualified(r.get("quality_score"), r.get("quality_model_version")),
            "quality_reasons": reasons_out(r.get("quality_reasons")),
            "recording": ("ok" if r["has_recording"] and r.get("has_full_snapshot")
                          else "expired" if r.get("recording_deleted_at") else "missing")}


def _session_select(goal, steps, params: dict) -> str:
    fields = ["s.*", "EXTRACT(EPOCH FROM (s.ended_at - s.started_at)) AS duration_s",
              f"({goal_sql(goal, params)}) AS goal_hit", *step_selects(steps, params)]
    return f"SELECT {', '.join(fields)} FROM sessions s"


def sessions(f: Filters, goal_reached: bool | None = None, reached: str | None = None,
             not_reached: str | None = None, has_rage_click: bool | None = None,
             has_error: bool | None = None, recording: str | None = None, limit: int = 50, offset: int = 0,
             session_ids: list[str] | None = None, visitor_ids: list[str] | None = None,
             frustrated: bool | None = None, signal: str | None = None, error_group: str | None = None,
             quality: str | None = None) -> dict:
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    steps = get_steps(f.site)
    keys = {st["key"]: st["idx"] for st in steps}
    params: dict = {}
    w = where(f, params)
    inner = _session_select(goal, steps, params) + f" WHERE {w}"
    cond = []
    if goal_reached is not None:
        cond.append("q.goal_hit" if goal_reached else "NOT q.goal_hit")
    for lst, neg in ((reached, False), (not_reached, True)):
        for k in [x for x in (lst or "").split(",") if x]:
            if k not in keys:
                raise ValueError(f"unknown step {k}")
            cond.append(("NOT " if neg else "") + f"q.r{keys[k]}")
    if has_rage_click is not None:
        cond.append("q.has_rage_click" if has_rage_click else "NOT q.has_rage_click")
    if has_error is not None:
        cond.append("q.has_error" if has_error else "NOT q.has_error")
    if frustrated is not None:      # metrics.md, "Frustration score": frustrated = score >= 30; unscored never match
        params["fmin"] = FRUSTRATED_MIN
        cond.append("q.frustration_score >= %(fmin)s" if frustrated else "q.frustration_score < %(fmin)s")
    if signal:
        if signal not in SIGNALS:
            raise ValueError(f"unknown signal {signal}")
        params["sig"] = signal
        cond.append("q.frustration_signals ? %(sig)s")
    if quality not in (None, "", "high", "low", "none"):
        raise ValueError("quality must be high|low|none")
    if quality == "high":           # metrics.md, "Visitor quality score": qualified by the threshold of its mode
        cond.append(qualified_sql("q"))
    elif quality == "low":
        cond.append(f"q.quality_score IS NOT NULL AND NOT {qualified_sql('q')}")
    elif quality == "none":
        cond.append("q.quality_score IS NULL")
    if error_group:                 # Hatalar: the sessions of one error group (metrics.md, "Error groups")
        if not valid_id(error_group):
            raise ValueError("error_group must be a group id")
        cond.append(group_cond_sql(params, error_group, "egf", "q"))
    if session_ids is not None:     # Yollar: the sessions of one path node (app.query.paths.path_sessions)
        params["only_ids"] = session_ids
        cond.append("q.id = ANY(%(only_ids)s)")
    if visitor_ids is not None:     # Yolculuk: the visitors of one journey node (app.query.journeys.journey_visitors)
        params["only_vids"] = visitor_ids
        cond.append("q.visitor_id = ANY(%(only_vids)s)")
    if recording not in (None, "", "missing", "ok"):
        raise ValueError("recording must be missing|ok")
    if recording == "missing":
        cond.append("NOT (q.has_recording AND q.has_full_snapshot)")
    elif recording == "ok":
        cond.append("q.has_recording AND q.has_full_snapshot")
    params.update(lim=max(1, min(int(limit), 500)), off=max(0, int(offset)))
    condition = "WHERE " + " AND ".join(cond) if cond else ""
    rows = fetchall(
        f"WITH matching AS (SELECT q.* FROM ({inner}) q {condition}), "
        "page AS (SELECT * FROM matching ORDER BY started_at DESC, id LIMIT %(lim)s OFFSET %(off)s) "
        "SELECT totals.total_n, totals.playable_n, page.* FROM (SELECT count(*) AS total_n, "
        "count(*) FILTER (WHERE has_recording AND has_full_snapshot) AS playable_n FROM matching) totals "
        "LEFT JOIN page ON true ORDER BY page.started_at DESC, page.id", params)
    total = rows[0]["total_n"]
    return {"total": total, "recording_rate": round(ratio(rows[0]["playable_n"], total), 4) if total else None,
            "recorded_sessions": int(rows[0]["playable_n"] or 0) if rows else 0,
            "rows": [_row(r, steps) for r in rows if r["id"] is not None]}


_TL = {
    "view_item": "ürün görüntülendi", "size_chart_open": "beden tablosu açıldı",
    "add_to_cart": "sepete eklendi", "begin_checkout": "ödemeye geçildi",
    "add_payment_info": "ödeme bilgisi girildi", "purchase": "satın alma tamamlandı",
    "form_start": "forma başlandı", "form_submit": "form gönderildi", "form_abandon": "form yarım bırakıldı",
}


def timeline_line(e: dict) -> str:
    t = int(e["t_ms"] // 1000)
    ts = f"{t // 60:02d}:{t % 60:02d}"
    ty = e["type"]
    if ty == "page_view":
        txt = f"{e['path']} açıldı"
    elif ty == "click":
        what = e.get("text") or e.get("selector") or "sayfa"
        txt = f"'{what}' tıklandı"
    elif ty == "rage_click":
        txt = "aynı yere art arda tıklandı (öfke tıklaması)"
    elif ty == "scroll":
        txt = f"sayfa %{(e.get('props') or {}).get('scroll_pct', '')} kaydırıldı".replace("%%", "%")
    elif ty == "js_error":
        txt = f"JS hatası: {(e.get('props') or {}).get('message', '')}".strip()
    elif ty == "dead_click":
        what = e.get("text") or e.get("selector") or "sayfa"
        txt = f"'{what}' tıklandı, tepki yok (ölü tıklama)"
    elif ty == "api_error":
        pr = e.get("props") or {}
        txt = (f"API hatası: {pr.get('method', '')} {pr.get('path', '')} → {pr.get('status')}" if pr.get("status")
               else f"ağ hatası: {pr.get('method', '')} {pr.get('path', '')}")
    elif ty == "slow_load":
        txt = "sayfa yavaş yüklendi"
    else:
        txt = _TL.get(ty, ty)
        if ty == "form_submit" and (e.get("props") or {}).get("form_id"):
            txt += f" ({e['props']['form_id']})"
    return f"{ts} {txt}"


def session_detail(session_id: str, site: str | None = None) -> dict | None:
    """None when the session does not exist or (with `site`) belongs to another site."""
    s = fetchone("SELECT site_id FROM sessions WHERE id=%(i)s AND (%(s)s::text IS NULL OR site_id=%(s)s)",
                 {"i": session_id, "s": site})
    if not s:
        return None
    goal = primary_goal(s["site_id"])
    steps = get_steps(s["site_id"])
    params: dict = {"i": session_id}
    r = fetchone(_session_select(goal, steps, params) + " WHERE s.id=%(i)s", params)
    out = _row(r, steps)
    evs = fetchall("SELECT ts,type,path,selector,text,x,y,scroll_pct,props FROM events WHERE session_id=%(i)s "
                   "ORDER BY ts, id", {"i": session_id})
    t0 = r["started_at"]
    events = []
    for e in evs:
        props = dict(e["props"] or {})
        if e["scroll_pct"] is not None:
            props.setdefault("scroll_pct", e["scroll_pct"])
        events.append({"ts": iso(e["ts"]), "t_ms": max(0, int((e["ts"] - t0).total_seconds() * 1000)),
                       "type": e["type"], "path": e["path"], "selector": e["selector"], "text": e["text"],
                       "x": e["x"], "y": e["y"], "props": props})
    out["events"] = events
    out["frustration"] = {"score": r.get("frustration_score"), "signals": breakdown(r.get("frustration_signals"))}
    out["quality"] = session_quality(r)
    out["timeline_events"] = canonical_timeline(events)
    out["timeline_text"] = "\n".join(timeline_line(e) for e in out["timeline_events"])
    out["moments"] = moments(events, goal)
    return out


MOMENT_KIND = {"rage_click": "frustration", "dead_click": "frustration", "slow_load": "frustration",
               "js_error": "error", "api_error": "error", "add_to_cart": "cart"}


def moments(events: list[dict], goal: dict | None) -> list[dict]:
    """Player markers (metrics.md, "Session moments"): frustration, error, the first goal event, cart, page changes."""
    out, goal_done, first_page = [], False, True
    for e in events:
        ty, kind = e["type"], None
        hits_goal = bool(goal) and not goal_done and (
            (goal["kind"] == "page" and ty == "page_view" and bool(goal["match"]) and (e.get("path") or "").startswith(goal["match"]))
            or (goal["kind"] != "page" and ty == goal["match"]))
        if hits_goal:
            kind, goal_done = "goal", True
        elif ty in MOMENT_KIND:
            kind = MOMENT_KIND[ty]
        elif ty == "page_view" and not first_page:
            kind = "page"
        if ty == "page_view":
            first_page = False
        if kind:
            out.append({"t_ms": e["t_ms"], "kind": kind, "type": ty, "label": timeline_line(e).split(" ", 1)[1]})
    return out


SAFE_SESSION_ID = re.compile(r"^(?!\.+$)[A-Za-z0-9_.:-]{1,80}$")


def recording(session_id: str, site: str | None = None) -> dict | None:
    if not SAFE_SESSION_ID.match(session_id):
        return None
    if site is not None and not fetchone("SELECT 1 FROM sessions WHERE id=%(i)s AND site_id=%(s)s",
                                         {"i": session_id, "s": site}):
        return None
    root = (DATA_DIR / "recordings").resolve()
    d = root / session_id
    chunks = [Path(r["path"]) for r in fetchall(
        "SELECT path FROM recording_chunks WHERE session_id=%(i)s ORDER BY seq", {"i": session_id})]
    if not chunks:  # fallback for chunks written before the table existed
        if not d.is_dir():
            return None
        chunks = sorted(d.glob("*.json.gz"))
    events = []
    for p in chunks:
        if root not in p.resolve().parents or not p.is_file():
            continue
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        events.extend(data.get("events", []) if isinstance(data, dict) else data)
    if not events:
        return None
    events.sort(key=lambda e: e.get("timestamp", 0))
    return {"events": events}


# ---------------- compare ----------------
COMPARE_DIMS = ("ad", "adset", "campaign", "utm_campaign", "device", "source", "browser", "landing_path", "funnel_step")
DIM_ALIAS = {"ad_id": "ad"}
METRICS = ("conversion", "visitors", "events", "reach", "frustration")
from .labels import NO_AD, attribution_label


def _label(dim, value, names: dict | None = None):
    if not value or dim == "source":
        return attribution_label(dim, value)
    if dim == "device":
        return DEVICE_LABELS.get(value, value)
    return (names or {}).get(value) or value


def _meta_names(site: str, dim: str) -> dict:
    table = {"ad": "meta_ads", "adset": "meta_adsets", "campaign": "meta_campaigns"}.get(dim)
    if not table:
        return {}
    return {r["id"]: r["name"] for r in fetchall(f"SELECT id, name FROM {table} WHERE site_id=%(s)s", {"s": site})}


def _compare_inner(f: Filters, attribution: str, goal, steps: list[dict], with_steps: bool, params: dict) -> str:
    """One row per countable session with every comparison dimension as d_<dim> (and r<idx> when needed)."""
    w = where(f, params)
    ad = "NULLIF(fv.first_ad_id, '')" if attribution == "first" else "NULLIF(s.ad_id, '')"
    adset = "ma.adset_id" if attribution == "first" else "COALESCE(ma.adset_id, NULLIF(s.adset_id, ''))"
    camp = "ma.campaign_id" if attribution == "first" else "COALESCE(ma.campaign_id, NULLIF(s.campaign_id, ''))"
    cols = ["s.visitor_id", "s.event_count", "s.frustration_score AS fs", f"({goal_sql(goal, params)}) AS g", f"{ad} AS d_ad", f"{adset} AS d_adset",
            f"{camp} AS d_campaign", "NULLIF(s.utm_campaign, '') AS d_utm_campaign", "s.device AS d_device",
            "NULLIF(s.source, '') AS d_source", "NULLIF(s.browser, '') AS d_browser",
            "NULLIF(s.landing_path, '') AS d_landing_path"]
    if with_steps:
        cols += step_selects(steps, params)
    joins = "LEFT JOIN visitors fv ON fv.id=s.visitor_id AND fv.site_id=s.site_id " if attribution == "first" else ""
    joins += f"LEFT JOIN meta_ads ma ON ma.site_id=s.site_id AND ma.id={ad}"
    inner = f"SELECT {', '.join(cols)} FROM sessions s {joins} WHERE {w}"
    if not with_steps:
        return inner
    # furthest step reached (the last configured step present in the session); the landing step counts every session
    case = " ".join(f"WHEN r{st['idx']} THEN %(stk{st['idx']})s" for st in reversed(steps))
    for st in steps:
        params[f"stk{st['idx']}"] = st["key"]
    return f"SELECT q.*, CASE {case} ELSE NULL END AS d_funnel_step FROM ({inner}) q"


def _flag(num, den, onum, oden) -> str | None:
    """Pattern test (metrics.md, "Comparison pattern"): below the other rows of the column, p < 0.05."""
    from .cohort import z_test
    if den < LOW_DATA_MIN or oden < LOW_DATA_MIN or not den or not oden:
        return None
    if num / den >= onum / oden:
        return None
    return "below" if z_test(num, den, onum, oden)[1] < 0.05 else None


def compare(f: Filters, rows: str, cols: str, metric: str = "conversion", attribution: str = "last") -> dict:
    rows, cols = DIM_ALIAS.get(rows, rows), DIM_ALIAS.get(cols, cols)
    if rows not in COMPARE_DIMS or cols not in COMPARE_DIMS:
        raise ValueError("unknown comparison dimension")
    if metric not in METRICS:
        raise ValueError("metric must be conversion|visitors|events|reach|frustration")
    if attribution not in ("last", "first"):
        raise ValueError("attribution must be last|first")
    if metric == "reach" and (cols != "funnel_step" or rows == "funnel_step"):
        raise ValueError("reach needs cols=funnel_step and other rows")
    f = replace(f.resolved(), attribution=attribution)
    goal = primary_goal(f.site, f.goal_id)
    steps = get_steps(f.site)
    if "funnel_step" in (rows, cols) and not steps:
        raise ValueError("no funnel steps configured")
    params: dict = {}
    inner = _compare_inner(f, attribution, goal, steps, "funnel_step" in (rows, cols), params)
    r_e, c_e = f"d_{rows}", f"d_{cols}"
    step_sums = "".join(f", count(*) FILTER (WHERE r{st['idx']}) AS r{st['idx']}" for st in steps) if metric == "reach" else ""

    def run(keys: list[str]):
        sel = ", ".join(f"{k} AS k{i}" for i, k in enumerate(keys))
        grp = f"GROUP BY {', '.join(str(i + 1) for i in range(len(keys)))}" if keys else ""
        return fetchall(f"SELECT {sel + ', ' if sel else ''}count(*) AS sessions, "
                        f"count(*) FILTER (WHERE g) AS goal_sessions, count(DISTINCT visitor_id) AS visitors, "
                        f"coalesce(sum(event_count),0)::int AS events, count(fs) AS scored, "
                        f"count(*) FILTER (WHERE fs >= {FRUSTRATED_MIN}) AS frustrated{step_sums} "
                        f"FROM ({inner}) s {grp}", params)

    def val(r, num=None, den=None):
        if metric == "conversion":
            num, den = r["goal_sessions"], r["sessions"]
        elif metric == "frustration":   # frustrated / scored sessions (metrics.md, "Frustration score")
            num, den = r["frustrated"], r["scored"]
        rate = round(ratio(num, den), 4) if den is not None else round(ratio(r["goal_sessions"], r["sessions"]), 4)
        value = {"conversion": rate, "reach": rate, "frustration": rate, "visitors": r["visitors"],
                 "events": r["events"]}[metric]
        base = den if den is not None else r["sessions"]
        return {"goal_sessions": r["goal_sessions"], "sessions": r["sessions"],
                "rate": rate if metric in ("conversion", "reach", "frustration")
                else round(ratio(r["goal_sessions"], r["sessions"]), 4),
                "visitors": r["visitors"], "events": r["events"], "value": value,
                "numerator": num, "denominator": den, "low_data": low(base)}

    names_r, names_c = _meta_names(f.site, rows), _meta_names(f.site, cols)
    step_order = {st["key"]: i for i, st in enumerate(steps)}
    step_names = {st["key"]: st["name"] for st in steps}

    def order(dim, rs):
        if dim == "funnel_step":
            return sorted(rs, key=lambda r: step_order.get(r["k0"], 1e9))
        return sorted(rs, key=lambda r: (-r["sessions"], r["k0"] is None, str(r["k0"])))

    def label(dim, k, names):
        return step_names.get(k, k) if dim == "funnel_step" and k is not None else _label(dim, k, names)

    rt, tt = run([r_e]), run([])
    tot = tt[0] if tt else None
    rkeys = [r["k0"] for r in order(rows, rt)]
    if metric == "reach":
        ckeys = [st["key"] for st in steps]
        cells, col_tot = [], []
        for r in rt:
            for st in steps:
                cells.append({"row": r["k0"], "col": st["key"], **val(r, r[f"r{st['idx']}"], r["sessions"])})
        for st in steps:
            n = tot[f"r{st['idx']}"] if tot else 0
            col_tot.append({"key": st["key"], **val(tot, n, tot["sessions"])} if tot else
                           {"key": st["key"], **_empty()})
        row_tot = [{"key": r["k0"], **val(r, r["sessions"], r["sessions"])} for r in rt]
        total = {**val(tot, tot["sessions"], tot["sessions"])} if tot and tot["sessions"] else _empty()
    else:
        ct = run([c_e])
        ckeys = [r["k0"] for r in order(cols, ct)]
        cells = [{"row": r["k0"], "col": r["k1"], **val(r)} for r in run([r_e, c_e])]
        col_tot = [{"key": r["k0"], **val(r)} for r in ct]
        row_tot = [{"key": r["k0"], **val(r)} for r in rt]
        total = {**val(tot)} if tot and tot["sessions"] else _empty()
    if metric in ("conversion", "reach"):
        cmap = {c["key"]: c for c in col_tot}
        for c in cells:
            t = cmap.get(c["col"])
            c["flag"] = _flag(c["numerator"], c["denominator"], t["numerator"] - c["numerator"],
                              t["denominator"] - c["denominator"]) if t else None
    else:
        for c in cells:
            c["flag"] = None
    return {
        "metric": metric, "attribution": attribution,
        "rows": [{"key": k, "label": label(rows, k, names_r)} for k in rkeys],
        "cols": [{"key": k, "label": label(cols, k, names_c)} for k in ckeys],
        "cells": cells, "row_totals": row_tot, "col_totals": col_tot, "total": total,
    }


def _empty() -> dict:
    return {"goal_sessions": 0, "sessions": 0, "rate": 0.0, "visitors": 0, "events": 0, "value": 0,
            "numerator": 0, "denominator": 0, "low_data": True}


# ---------------- free-form query (POST /api/query) ----------------
FIELDS = {"ad": "s.ad_id", "ad_id": "s.ad_id", "campaign": "s.utm_campaign", "utm_campaign": "s.utm_campaign", "device": "s.device", "path": "e.path", "source": "s.source",
          "browser": "s.browser", "os": "s.os", "type": "e.type"}
MEASURES = {"count": "count(*)", "visitors": "count(DISTINCT e.visitor_id)",
            "sessions": "count(DISTINCT e.session_id)"}
OPS = ("eq", "neq", "in")
MAX_ROWS = 5000


def run_query(f: Filters, event: str | None = None, measure: str = "count", breakdown: str | None = None,
              granularity: str = "total", filters: list[dict] | None = None) -> dict:
    if measure not in MEASURES:
        raise ValueError(f"unknown measure {measure}")
    if breakdown not in (None, *FIELDS):
        raise ValueError(f"unknown breakdown {breakdown}")
    if granularity not in ("total", "day"):
        raise ValueError(f"unknown granularity {granularity}")
    f = f.resolved()
    t0, t1 = period_bounds(f)
    params = {"site": f.site, "t0": t0, "t1": t1}
    cond = ["e.site_id=%(site)s", "e.ts >= %(t0)s", "e.ts < %(t1)s", countable("s")]
    if event:
        params["ev"] = event
        cond.append("e.type=%(ev)s")
    for i, fl in enumerate(filters or []):
        if not isinstance(fl, dict):
            raise BadQuery("filter must be an object")
        field, op = fl.get("field"), fl.get("op", "eq")
        if not isinstance(field, str) or field not in FIELDS:
            raise BadQuery(f"unknown field {str(field)[:40]}")
        if not isinstance(op, str) or op not in OPS:
            raise BadQuery(f"unknown op {str(op)[:40]}")
        col = FIELDS[field]
        if op == "in":
            vals = fl.get("value")
            if not isinstance(vals, list):
                raise BadQuery("'in' needs a list")
            params[f"v{i}"] = [str(v) for v in vals]
            cond.append(f"{col} = ANY(%(v{i})s)")
        else:
            val = fl.get("value")
            if val is None or isinstance(val, (list, dict)):
                raise BadQuery(f"'{op}' needs a scalar value")
            params[f"v{i}"] = str(val)
            cond.append(f"{col} {'=' if op == 'eq' else 'IS DISTINCT FROM'} %(v{i})s")
    m = MEASURES[measure]
    date_e = day_bucket("e.ts", f, params) if granularity == "day" else "NULL::int"
    bd_e = f"NULLIF({FIELDS[breakdown]}, '')" if breakdown else "NULL::text"
    frm = "FROM events e JOIN sessions s ON s.id=e.session_id"
    cond.append("e.type <> 'pixel_event'")  # internal (metrics.md, "Meta Pixel and Conversions API")
    sql = (f"SELECT {date_e} AS d, {bd_e} AS b, {m} AS v, count(DISTINCT e.session_id) AS n {frm} "
           f"WHERE {' AND '.join(cond)} GROUP BY 1,2 ORDER BY 1,2 LIMIT {MAX_ROWS}")
    rows = fetchall(sql, params)
    tot = fetchone(f"SELECT {m} AS v, count(DISTINCT e.session_id) AS n {frm} WHERE {' AND '.join(cond)}", params)
    days = period_days(f)
    out = [[str(days[r["d"] - 1]) if r["d"] else None, r["b"], r["v"], r["n"], low(r["n"])] for r in rows]
    return {"columns": ["date", "breakdown", "value", "sessions", "low_data"], "rows": out, "total": tot["v"],
            "sessions": tot["n"], "low_data": low(tot["n"])}


# ---------------- events catalogue ----------------
def events_catalogue(f: Filters) -> list[dict]:
    f = f.resolved()
    goals = get_goals(f.site)
    gtypes = {g["match"] for g in goals if g["kind"] in ("event", "custom")}
    t0, t1 = period_bounds(f)
    rows = fetchall("SELECT e.type, count(*) AS count, max(e.ts) AS last_seen FROM events e "
                    "JOIN sessions s ON s.id=e.session_id "
                    f"WHERE e.site_id=%(s)s AND e.ts >= %(t0)s AND e.ts < %(t1)s AND {countable('s')} "
                    "AND e.type <> 'pixel_event' GROUP BY e.type ORDER BY count DESC",
                    {"s": f.site, "t0": t0, "t1": t1})
    return [{"type": r["type"], "count": r["count"], "last_seen": iso(r["last_seen"]),
             "is_goal": r["type"] in gtypes} for r in rows]
