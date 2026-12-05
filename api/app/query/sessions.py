"""Sessions list/detail, recording merge, compare matrix, free-form report query."""
import gzip
import json
from datetime import timedelta

from ..config import DATA_DIR
from ..db import fetchall, fetchone
from .core import (Filters, DEVICE_LABELS, UTC, _ts, get_goals, get_steps, goal_sql, iso, primary_goal,
                   ratio, step_selects, where)
from .metrics import LOW_DATA


# ---------------- sessions ----------------
def _row(r: dict, steps: list[dict]) -> dict:
    furthest = None
    for st in steps:
        if r.get(f"r{st['idx']}"):
            furthest = st["key"]
    return {"id": r["id"], "started_at": iso(r["started_at"]), "duration_s": int(r["duration_s"] or 0),
            "page_count": r["page_count"], "device": r["device"], "browser": r["browser"], "os": r["os"],
            "ad_id": r["ad_id"], "ad_name": r.get("ad_name"), "source": r["source"],
            "landing_path": r["landing_path"], "furthest_step": furthest, "goal_reached": bool(r["goal_hit"]),
            "has_rage_click": r["has_rage_click"], "has_error": r["has_error"], "has_recording": r["has_recording"]}


def sessions(f: Filters, goal_reached: bool | None = None, reached: str | None = None,
             not_reached: str | None = None, has_rage_click: bool | None = None,
             has_error: bool | None = None, limit: int = 50, offset: int = 0) -> dict:
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    steps = get_steps(f.site)
    keys = {st["key"]: st["idx"] for st in steps}
    params: dict = {}
    w = where(f, params)
    inner = (f"SELECT s.*, a.name AS ad_name, EXTRACT(EPOCH FROM (s.ended_at - s.started_at)) AS duration_s, "
             f"({goal_sql(goal, params)}) AS goal_hit, "
             + ", ".join(step_selects(steps, params)) +
             f" FROM sessions s LEFT JOIN ads a ON a.id=s.ad_id WHERE {w}")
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
    params.update(lim=max(1, min(int(limit), 500)), off=max(0, int(offset)))
    rows = fetchall(f"SELECT q.*, count(*) OVER() AS total_n FROM ({inner}) q "
                    f"{'WHERE ' + ' AND '.join(cond) if cond else ''} "
                    f"ORDER BY q.started_at DESC, q.id LIMIT %(lim)s OFFSET %(off)s", params)
    total = rows[0]["total_n"] if rows else 0
    if not rows and offset:
        # offset beyond the end: total unknown cheaply, recount
        total = 0
    return {"total": total, "rows": [_row(r, steps) for r in rows]}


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
    else:
        txt = _TL.get(ty, ty)
        if ty == "form_submit" and (e.get("props") or {}).get("form_id"):
            txt += f" ({e['props']['form_id']})"
    return f"{ts} {txt}"


def session_detail(session_id: str) -> dict | None:
    s = fetchone("SELECT site_id FROM sessions WHERE id=%(i)s", {"i": session_id})
    if not s:
        return None
    f = Filters(site=s["site_id"], date_from=None, date_to=None)
    goal = primary_goal(s["site_id"])
    steps = get_steps(s["site_id"])
    params: dict = {"i": session_id}
    r = fetchone(f"SELECT s.*, a.name AS ad_name, EXTRACT(EPOCH FROM (s.ended_at - s.started_at)) AS duration_s, "
                 f"({goal_sql(goal, params)}) AS goal_hit, " + ", ".join(step_selects(steps, params)) +
                 " FROM sessions s LEFT JOIN ads a ON a.id=s.ad_id WHERE s.id=%(i)s", params)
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
    out["timeline_text"] = "\n".join(timeline_line(e) for e in events if e["type"] != "scroll"
                                     or e["props"].get("scroll_pct") in (50, 100))
    return out


def recording(session_id: str) -> dict | None:
    d = DATA_DIR / "recordings" / session_id
    if not d.is_dir():
        return None
    events = []
    for p in sorted(d.glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        events.extend(data.get("events", []) if isinstance(data, dict) else data)
    if not events:
        return None
    events.sort(key=lambda e: e.get("timestamp", 0))
    return {"events": events}


# ---------------- compare ----------------
DIM_SQL = {"ad": "coalesce(s.ad_id,'none')", "device": "s.device", "source": "s.source",
           "browser": "coalesce(s.browser,'Diğer')"}


def _labels(dim: str, site: str) -> dict:
    if dim == "ad":
        d = {a["id"]: a["name"] for a in fetchall("SELECT id,name FROM ads WHERE site_id=%(s)s", {"s": site})}
        d["none"] = "Reklam dışı"
        return d
    if dim == "device":
        return DEVICE_LABELS
    return {}


def compare(f: Filters, rows: str, cols: str, metric: str = "conversion") -> dict:
    if rows not in DIM_SQL or cols not in DIM_SQL:
        raise ValueError("rows/cols must be ad|device|source|browser")
    if metric not in ("conversion", "visitors", "events"):
        raise ValueError("metric must be conversion|visitors|events")
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    params: dict = {}
    w = where(f, params)
    gs = goal_sql(goal, params)
    r_e, c_e = DIM_SQL[rows], DIM_SQL[cols]

    def run(keys: list[str]):
        sel = ", ".join(f"{k} AS k{i}" for i, k in enumerate(keys))
        grp = f"GROUP BY {', '.join(str(i + 1) for i in range(len(keys)))}" if keys else ""
        return fetchall(f"SELECT {sel + ', ' if sel else ''}count(*) AS sessions, "
                        f"count(*) FILTER (WHERE g) AS goal_sessions, count(DISTINCT visitor_id) AS visitors, "
                        f"coalesce(sum(event_count),0)::int AS events FROM "
                        f"(SELECT s.*, ({gs}) AS g FROM sessions s WHERE {w}) s {grp}", params)

    def val(r):
        return {"goal_sessions": r["goal_sessions"], "sessions": r["sessions"],
                "rate": round(ratio(r["goal_sessions"], r["sessions"]), 4),
                "visitors": r["visitors"], "events": r["events"],
                "value": {"conversion": round(ratio(r["goal_sessions"], r["sessions"]), 4),
                          "visitors": r["visitors"], "events": r["events"]}[metric]}

    cells = run([r_e, c_e])
    rt, ct, tt = run([r_e]), run([c_e]), run([])
    rl, cl = _labels(rows, f.site), _labels(cols, f.site)
    rkeys = [r["k0"] for r in sorted(rt, key=lambda r: -r["sessions"])]
    ckeys = [r["k0"] for r in sorted(ct, key=lambda r: -r["sessions"])]
    return {
        "rows": [{"key": k, "label": rl.get(k, k)} for k in rkeys],
        "cols": [{"key": k, "label": cl.get(k, k)} for k in ckeys],
        "cells": [{"row": r["k0"], "col": r["k1"], **val(r), "low_data": r["sessions"] < LOW_DATA} for r in cells],
        "row_totals": [{"key": r["k0"], **val(r)} for r in rt],
        "col_totals": [{"key": r["k0"], **val(r)} for r in ct],
        "total": val(tt[0]) if tt else {"goal_sessions": 0, "sessions": 0, "rate": 0.0},
    }


# ---------------- free-form query (POST /api/query) ----------------
FIELDS = {"ad": "s.ad_id", "device": "s.device", "path": "e.path", "source": "s.source",
          "browser": "s.browser", "os": "s.os", "type": "e.type"}
MEASURES = {"count": "count(*)", "visitors": "count(DISTINCT e.visitor_id)",
            "sessions": "count(DISTINCT e.session_id)"}
OPS = ("eq", "neq", "in")


def run_query(f: Filters, event: str | None = None, measure: str = "count", breakdown: str | None = None,
              granularity: str = "total", filters: list[dict] | None = None) -> dict:
    if measure not in MEASURES:
        raise ValueError(f"unknown measure {measure}")
    if breakdown not in (None, *FIELDS):
        raise ValueError(f"unknown breakdown {breakdown}")
    if granularity not in ("total", "day"):
        raise ValueError(f"unknown granularity {granularity}")
    f = f.resolved()
    params = {"site": f.site, "t0": _ts(f.date_from), "t1": _ts(f.date_to + timedelta(days=1))}
    cond = ["e.site_id=%(site)s", "e.ts >= %(t0)s", "e.ts < %(t1)s"]
    if event:
        params["ev"] = event
        cond.append("e.type=%(ev)s")
    for i, fl in enumerate(filters or []):
        field, op = fl.get("field"), fl.get("op", "eq")
        if field not in FIELDS:
            raise ValueError(f"unknown field {field}")
        if op not in OPS:
            raise ValueError(f"unknown op {op}")
        col = FIELDS[field]
        if op == "in":
            vals = fl.get("value")
            if not isinstance(vals, list):
                raise ValueError("'in' needs a list")
            params[f"v{i}"] = [str(v) for v in vals]
            cond.append(f"{col} = ANY(%(v{i})s)")
        else:
            params[f"v{i}"] = str(fl.get("value"))
            cond.append(f"{col} {'=' if op == 'eq' else 'IS DISTINCT FROM'} %(v{i})s")
    m = MEASURES[measure]
    date_e = "(e.ts AT TIME ZONE 'UTC')::date" if granularity == "day" else "NULL::date"
    bd_e = f"coalesce({FIELDS[breakdown]},'(yok)')" if breakdown else "NULL::text"
    frm = "FROM events e JOIN sessions s ON s.id=e.session_id LEFT JOIN ads a ON a.id=s.ad_id"
    sql = (f"SELECT {date_e} AS d, {bd_e} AS b, max(a.name) AS ad_name, {m} AS v {frm} "
           f"WHERE {' AND '.join(cond)} GROUP BY 1,2 ORDER BY 1,2")
    rows = fetchall(sql, params)
    total = fetchone(f"SELECT {m} AS v {frm} WHERE {' AND '.join(cond)}", params)["v"]
    out = []
    for r in rows:
        b = r["b"]
        if breakdown == "ad" and r["ad_name"]:
            b = r["ad_name"]
        out.append([str(r["d"]) if r["d"] else None, b, r["v"]])
    return {"columns": ["date", "breakdown", "value"], "rows": out, "total": total}


# ---------------- events catalogue ----------------
def events_catalogue(f: Filters) -> list[dict]:
    f = f.resolved()
    goals = get_goals(f.site)
    gtypes = {g["match"] for g in goals if g["kind"] in ("event", "custom")}
    rows = fetchall("SELECT type, count(*) AS count, max(ts) AS last_seen FROM events "
                    "WHERE site_id=%(s)s AND ts >= %(t0)s AND ts < %(t1)s GROUP BY type ORDER BY count DESC",
                    {"s": f.site, "t0": _ts(f.date_from), "t1": _ts(f.date_to + timedelta(days=1))})
    return [{"type": r["type"], "count": r["count"], "last_seen": iso(r["last_seen"]),
             "is_goal": r["type"] in gtypes} for r in rows]
