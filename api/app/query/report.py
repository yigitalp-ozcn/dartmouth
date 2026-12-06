"""Report query v2 (POST /api/query with `measures`; contracts/api.md "Report query v2", metrics.md "Report measures")."""
import re
import time
from datetime import date, timedelta

from ..db import fetchall, fetchone
from .core import (BadQuery, DEVICE_LABELS, Filters, _ts, countable, delta, goal_sql, low, period_bounds, primary_goal,
                   ratio)

MEASURES = {
    "events": ("Olay", "count"), "visitors": ("Ziyaretçi", "count"), "sessions": ("Oturum", "count"),
    "goal_sessions": ("Hedefe ulaşan oturum", "count"), "cvr": ("Dönüşüm oranı", "rate"),
    "events_per_session": ("Oturum başına olay", "ratio"), "sum_prop": ("Toplam", "sum"), "avg_prop": ("Ortalama", "ratio"),
}
FIELDS = {
    "ad": ("Reklam", "{ad}"), "adset": ("Reklam seti", "COALESCE(ma.adset_id, NULLIF(s.adset_id, ''))"),
    "campaign": ("Meta kampanyası", "COALESCE(ma.campaign_id, NULLIF(s.campaign_id, ''))"),
    "utm_source": ("UTM kaynağı", "s.utm_source"), "utm_medium": ("UTM ortamı", "s.utm_medium"),
    "utm_campaign": ("UTM kampanyası", "s.utm_campaign"), "source": ("Kaynak", "s.source"),
    "device": ("Cihaz", "s.device"), "browser": ("Tarayıcı", "s.browser"), "os": ("İşletim sistemi", "s.os"),
    "path": ("Sayfa", "e.path"), "landing_path": ("Giriş sayfası", "s.landing_path"), "type": ("Olay türü", "e.type"),
    "in_app_browser": ("Uygulama içi tarayıcı", "CASE WHEN s.in_app_browser THEN 'true' ELSE 'false' END"),
}
ALIASES = {"ad_id": "ad"}
OPS = ("eq", "neq", "in", "contains")
AD_DIMS = ("ad", "adset", "campaign")
PROP_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")
NUM_RE = r"^-?[0-9]+(\.[0-9]+)?$"
MAX_ROWS = 5000
SEP = "\x1f"
OTHER = "Diğer"


def _field(name) -> str:
    if not isinstance(name, str):
        raise BadQuery("field must be text")
    name = ALIASES.get(name, name)
    if name not in FIELDS:
        raise BadQuery(f"unknown field {name[:40]}")
    return name


def _expr(field: str) -> str:
    return FIELDS[field][1].format(ad="NULLIF(s.ad_id, '')")


def normalize(spec: dict) -> dict:
    """Validated v2 spec (defaults filled). Raises BadQuery."""
    measures = spec.get("measures") or []
    if isinstance(measures, str):
        measures = [measures]
    if not isinstance(measures, list) or not 1 <= len(measures) <= 4 or any(m not in MEASURES for m in measures):
        raise BadQuery("measures: one to four of " + ", ".join(MEASURES))
    measures = list(dict.fromkeys(measures))
    prop = spec.get("prop")
    if {"sum_prop", "avg_prop"} & set(measures):
        if not isinstance(prop, str) or not PROP_RE.match(prop):
            raise BadQuery("sum_prop / avg_prop need prop (letters, digits, _)")
    bd = spec.get("breakdown") or []
    if isinstance(bd, str):
        bd = [bd]
    if not isinstance(bd, list) or len(bd) > 2:
        raise BadQuery("breakdown: at most two fields")
    bd = [_field(b) for b in bd]
    if len(set(bd)) != len(bd):
        raise BadQuery("breakdown fields must differ")
    gran = spec.get("granularity") or "total"
    if gran not in ("total", "day", "week"):
        raise BadQuery("granularity must be total|day|week")
    compare = spec.get("compare") or "none"
    if compare not in ("none", "previous"):
        raise BadQuery("compare must be none|previous")
    top = spec.get("top", 10)
    if not isinstance(top, int) or isinstance(top, bool) or not 1 <= top <= 50:
        raise BadQuery("top must be 1-50")
    event = spec.get("event") or None
    if event is not None and not isinstance(event, str):
        raise BadQuery("event must be text")
    filters, ignored = [], []
    for fl in spec.get("filters") or []:
        if not isinstance(fl, dict):
            raise BadQuery("filter must be an object")
        field, op, val = _field(fl.get("field")), fl.get("op", "eq"), fl.get("value")
        if not isinstance(op, str) or op not in OPS:
            raise BadQuery(f"unknown op {str(op)[:40]}")
        if op == "in":
            if not isinstance(val, list) or any(isinstance(v, (list, dict)) or v is None for v in val):
                raise BadQuery("'in' needs a list of values")
            val = [str(v) for v in val if str(v) != ""]
            if not val:
                ignored.append({"field": field, "op": op})
                continue
        else:
            if val is None or isinstance(val, (list, dict)):
                raise BadQuery(f"'{op}' needs a single value")
            val = str(val)
            if val.strip() == "":
                ignored.append({"field": field, "op": op})
                continue
        filters.append({"field": field, "op": op, "value": val})
    return {"version": 2, "measures": measures, "prop": prop, "event": event, "breakdown": bd, "granularity": gran,
            "compare": compare, "top": top, "filters": filters, "ignored_filters": ignored}


def _base(f: Filters, s: dict, params: dict, pfx: str) -> str:
    """One row per matching event: d (bucket), k0/k1 (breakdown keys, '' = missing), session, visitor, pv, g."""
    t0, t1 = period_bounds(f)
    params.update({pfx + "site": f.site, pfx + "t0": t0, pfx + "t1": t1, pfx + "tz": f.tz})
    cond = [f"e.site_id=%({pfx}site)s", f"e.ts >= %({pfx}t0)s", f"e.ts < %({pfx}t1)s", countable("s")]
    if s["event"]:
        params[pfx + "ev"] = s["event"]
        cond.append(f"e.type=%({pfx}ev)s")
    for i, fl in enumerate(s["filters"]):
        col, p = _expr(fl["field"]), f"{pfx}f{i}"
        if fl["op"] == "in":
            params[p] = fl["value"]
            cond.append(f"{col} = ANY(%({p})s)")
        elif fl["op"] == "contains":
            params[p] = "%" + fl["value"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            cond.append(f"{col} ILIKE %({p})s")
        else:
            params[p] = fl["value"]
            cond.append(f"{col} {'=' if fl['op'] == 'eq' else 'IS DISTINCT FROM'} %({p})s")
    # bucket index from bounds computed here (the database needs no timezone data, like core.day_bucket)
    d = "NULL::int"
    if s["granularity"] != "total":
        params[pfx + "bk"] = [_ts(b, f.tz) for b in buckets(f, s["granularity"])]
        d = f"width_bucket(e.ts, %({pfx}bk)s::timestamptz[])"
    keys = [f"COALESCE(NULLIF(({_expr(b)})::text, ''), '') AS k{i}" for i, b in enumerate(s["breakdown"])]
    keys += [f"''::text AS k{i}" for i in range(len(s["breakdown"]), 2)]
    pv = "NULL::numeric"
    if s["prop"] and {"sum_prop", "avg_prop"} & set(s["measures"]):
        params[pfx + "prop"] = s["prop"]
        pv = (f"CASE WHEN (e.props->>%({pfx}prop)s) ~ '{NUM_RE}' THEN (e.props->>%({pfx}prop)s)::numeric END")
    need_ma = any(b in AD_DIMS for b in s["breakdown"]) or any(fl["field"] in AD_DIMS for fl in s["filters"])
    join = "LEFT JOIN meta_ads ma ON ma.site_id=s.site_id AND ma.id=NULLIF(s.ad_id, '') " if need_ma else ""
    return (f"SELECT {d} AS d, {', '.join(keys)}, e.session_id, e.visitor_id, {pv} AS pv "
            f"FROM events e JOIN sessions s ON s.id=e.session_id {join}WHERE e.type <> 'pixel_event' AND {' AND '.join(cond)}")


def buckets(f: Filters, granularity: str) -> list[date]:
    """First local day of every bucket: each day, or the period start and then every Monday."""
    days = [f.date_from + timedelta(days=i) for i in range((f.date_to - f.date_from).days + 1)]
    if granularity == "day":
        return days
    return [d for i, d in enumerate(days) if i == 0 or d.weekday() == 0]


def bucket_label(f: Filters, granularity: str, idx: int | None) -> str | None:
    """Day: that day. Week: the Monday that starts it (may fall before the period start)."""
    if idx is None or granularity == "total":
        return None
    d = buckets(f, granularity)[idx - 1]
    return str(d - timedelta(days=d.weekday()) if granularity == "week" else d)


def _values(r: dict, measures: list[str]) -> dict:
    out = {}
    for m in measures:
        if m == "cvr":
            out[m] = round(ratio(r["goal_sessions"], r["sessions"]), 4)
        elif m == "events_per_session":
            out[m] = round(ratio(r["events"], r["sessions"]), 4)
        elif m == "sum_prop":
            out[m] = round(float(r["psum"]), 2) if r["psum"] is not None else 0
        elif m == "avg_prop":
            out[m] = round(float(r["psum"]) / r["pn"], 2) if r["pn"] else None
        else:
            out[m] = int(r[m])
    return out


def _change(cur: dict, prev: dict, measures: list[str]) -> dict:
    out = {}
    for m in measures:
        c, p = cur.get(m), prev.get(m)
        if MEASURES[m][1] == "rate":
            out[m] = None if p is None or c is None or not prev.get("_den") else round(c - p, 4)
        else:
            out[m] = delta(c, p)
    return out


def _labels(site: str, fields: list[str]) -> dict:
    out = {}
    for f in fields:
        table = {"ad": "meta_ads", "adset": "meta_adsets", "campaign": "meta_campaigns"}.get(f)
        if table:
            out[f] = {r["id"]: r["name"] for r in fetchall(f"SELECT id, name FROM {table} WHERE site_id=%(s)s", {"s": site})}
    return out


def _label(field: str, key: str | None, names: dict) -> str:
    from .labels import attribution_label
    if not key or field == "source":
        return attribution_label(field, key)
    if field == "device":
        return DEVICE_LABELS.get(key, key)
    if field == "in_app_browser":
        return "Uygulama içi tarayıcı" if key == "true" else "Normal tarayıcı"
    return (names.get(field) or {}).get(key) or key


def _run(f: Filters, s: dict, goal, top_keys: list[str] | None) -> tuple[list[dict], dict, list[str]]:
    """Rows and totals for one period in one statement. top_keys None = rank them here (current period)."""
    params: dict = {"top": s["top"]}
    with_goal = bool(goal is not None and ({"goal_sessions", "cvr"} & set(s["measures"])))
    cte = f"WITH b AS MATERIALIZED ({_base(f, s, params, 'p')})"
    if with_goal:
        cte += (f", gs AS (SELECT s.id, ({goal_sql(goal, params)}) AS g FROM sessions s "
                f"WHERE s.id IN (SELECT DISTINCT session_id FROM b)), "
                f"bj AS MATERIALIZED (SELECT b.*, gs.g FROM b LEFT JOIN gs ON gs.id=b.session_id)")
    else:
        cte += ", bj AS (SELECT b.*, false AS g FROM b)"
    nb = len(s["breakdown"])
    if nb and top_keys is None:
        first = s["measures"][0]
        order = {"cvr": "count(DISTINCT session_id) FILTER (WHERE g)::float / NULLIF(count(DISTINCT session_id), 0)",
                 "events_per_session": "count(*)::float / NULLIF(count(DISTINCT session_id), 0)",
                 "sum_prop": "sum(pv)", "avg_prop": "avg(pv)", "events": "count(*)",
                 "visitors": "count(DISTINCT visitor_id)", "sessions": "count(DISTINCT session_id)",
                 "goal_sessions": "count(DISTINCT session_id) FILTER (WHERE g)"}[first]
        cte += (f", rk AS (SELECT k0, k1 FROM bj GROUP BY 1, 2 ORDER BY {order} DESC NULLS LAST, "
                f"count(DISTINCT session_id) DESC, k0, k1 LIMIT %(top)s)")
    elif nb:
        params["tk0"] = [k.split(SEP)[0] for k in top_keys]
        params["tk1"] = [k.split(SEP)[1] for k in top_keys]
        cte += ", rk AS (SELECT * FROM unnest(%(tk0)s::text[], %(tk1)s::text[]) AS t(k0, k1))"
    if nb:
        cte += (", x AS (SELECT bj.*, rk.k0 IS NULL AS other FROM bj LEFT JOIN rk ON rk.k0=bj.k0 AND rk.k1=bj.k1)")
    else:
        cte += ", x AS (SELECT bj.*, false AS other FROM bj)"
    aggs = ("count(*) AS events, count(DISTINCT visitor_id) AS visitors, count(DISTINCT session_id) AS sessions, "
            "count(DISTINCT session_id) FILTER (WHERE g) AS goal_sessions, sum(pv) AS psum, count(pv) AS pn")
    res = fetchall(f"{cte} SELECT d, CASE WHEN other THEN NULL ELSE k0 END AS k0, CASE WHEN other THEN NULL ELSE k1 END AS k1, "
                   f"other, GROUPING(d) AS is_total, {aggs} FROM x "
                   f"GROUP BY GROUPING SETS ((d, CASE WHEN other THEN NULL ELSE k0 END, "
                   f"CASE WHEN other THEN NULL ELSE k1 END, other), ()) LIMIT {MAX_ROWS + 1}", params)
    tot = next((r for r in res if r["is_total"]), None) or         {"events": 0, "visitors": 0, "sessions": 0, "goal_sessions": 0, "psum": None, "pn": 0}
    rows = [r for r in res if not r["is_total"]]
    if top_keys is None:
        top_keys = sorted({(r["k0"] or "") + SEP + (r["k1"] or "") for r in rows if not r["other"]})
    return rows, tot, top_keys


def _excluded(f: Filters) -> dict:
    t0, t1 = period_bounds(f)
    r = fetchone("SELECT count(*) FILTER (WHERE is_bot) AS bot, count(*) FILTER (WHERE NOT is_bot AND is_test) AS test, "
                 "count(*) FILTER (WHERE NOT is_bot AND NOT is_test AND page_count = 0) AS no_page_view "
                 "FROM sessions WHERE site_id=%(s)s AND started_at >= %(t0)s AND started_at < %(t1)s",
                 {"s": f.site, "t0": t0, "t1": t1})
    return {k: int(r[k] or 0) for k in ("bot", "test", "no_page_view")}


def run_report(f: Filters, spec: dict) -> dict:
    t_start = time.perf_counter()
    s = normalize(spec)
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id) if {"goal_sessions", "cvr"} & set(s["measures"]) else None
    rows, tot, top_keys = _run(f, s, goal, None)
    names = _labels(f.site, s["breakdown"])
    days = (f.date_to - f.date_from).days + 1

    def key_of(r):
        return (r["other"], r["k0"] if r["k0"] != "" else None, r["k1"] if r["k1"] != "" else None)

    def out_row(r):
        keys = [] if not s["breakdown"] else [key_of(r)[1 + i] for i in range(len(s["breakdown"]))]
        labels = [OTHER] * len(keys) if r["other"] else [_label(b, k, names) for b, k in zip(s["breakdown"], keys)]
        return {"date": bucket_label(f, s["granularity"], r["d"]), "keys": [None] * len(keys) if r["other"] else keys,
                "labels": labels, "other": bool(r["other"]), "values": _values(r, s["measures"]),
                "sessions": int(r["sessions"]), "low_data": low(r["sessions"]), "_i": r["d"],
                **({"goal_sessions": int(r["goal_sessions"])} if "cvr" in s["measures"] else {})}

    out = [out_row(r) for r in rows]
    # rank inside each date bucket: by the first measure, Diğer last
    first = s["measures"][0]
    out.sort(key=lambda r: (r["date"] or "", r["other"], -(r["values"][first] or 0), r["labels"]))
    res = {"version": 2, "spec": {k: v for k, v in s.items() if k != "ignored_filters"},
           "columns": ([{"key": "date", "label": "Hafta" if s["granularity"] == "week" else "Tarih", "kind": "date"}]
                       if s["granularity"] != "total" else [])
           + [{"key": b, "label": FIELDS[b][0], "kind": "dimension"} for b in s["breakdown"]]
           + [{"key": m, "label": _measure_label(m, s["prop"]), "kind": MEASURES[m][1]} for m in s["measures"]],
           "rows": out, "totals": _values(tot, s["measures"]), "sessions": int(tot["sessions"]),
           **({"goal_sessions": int(tot["goal_sessions"])} if "cvr" in s["measures"] else {}),
           "low_data": low(tot["sessions"])}
    meta_prev = None
    if s["compare"] == "previous":
        pf = f.prev()
        prows, ptot, _ = _run(pf, s, goal, top_keys)
        # bucket i of the previous period lines up with bucket i of this one (days exactly, weeks by position)
        pmap = {(r["d"], *key_of(r)): r for r in prows}
        for o in out:
            pr = pmap.get((o["_i"], o["other"], *(o["keys"] + [None, None])[:2]))
            pv = (_values(pr, s["measures"]) if pr
                  else {m: (0 if MEASURES[m][1] in ("count", "sum") else None) for m in s["measures"]})
            o["prev"] = pv
            o["change"] = _change(o["values"], {**pv, "_den": pr and pr["sessions"]}, s["measures"])
        ptv = _values(ptot, s["measures"])
        res["prev_totals"] = ptv
        res["total_change"] = _change(res["totals"], {**ptv, "_den": ptot["sessions"]}, s["measures"])
        meta_prev = {"from": str(pf.date_from), "to": str(pf.date_to), "cut_at": pf.cut and pf.cut.strftime("%H:%M")}
    for o in out:
        o.pop("_i", None)
    site = fetchone("SELECT is_sample FROM sites WHERE id=%(s)s", {"s": f.site})
    res["meta"] = {"from": str(f.date_from), "to": str(f.date_to), "days": days, "timezone": f.tz,
                   "sessions": int(tot["sessions"]), "excluded": _excluded(f), "is_sample": bool(site and site["is_sample"]),
                   "previous": meta_prev, "ignored_filters": s["ignored_filters"], "partial_today": f.partial_today,
                   "elapsed_ms": round((time.perf_counter() - t_start) * 1000)}
    return res


def _measure_label(m: str, prop: str | None) -> str:
    if m == "sum_prop":
        return f"Toplam {prop}"
    if m == "avg_prop":
        return f"Ortalama {prop}"
    return MEASURES[m][0]


def legacy_to_v2(spec: dict) -> dict:
    """A saved spec without version (the old form) as a v2 spec (api.md, saved reports)."""
    if spec.get("version") == 2 or "measures" in spec:
        return spec
    m = {"count": "events", "visitors": "visitors", "sessions": "sessions"}.get(spec.get("measure") or "count", "events")
    bd = spec.get("breakdown")
    return {"version": 2, "event": spec.get("event"), "measures": [m], "breakdown": [bd] if bd else [],
            "granularity": spec.get("granularity") or "total", "filters": spec.get("filters") or [], "compare": "none",
            "top": 10}



