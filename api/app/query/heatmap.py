"""Heatmap queries: pages, click points (binned), scroll reach bands."""
import json
from ..db import fetchall
from .core import LOW_DATA_MIN, Filters, where

BIN = 8
_DEV = {"mobile": "e.page_w < 768", "desktop": "e.page_w >= 768"}
_SESS_DEV = {"mobile": "s.device IN ('mobile','tablet')", "desktop": "s.device='desktop'"}


def heatmap_pages(f: Filters) -> list[dict]:
    """Paths by page views, with click counts per heatmap device (so the panel opens the device that has data)."""
    p: dict = {}
    w = where(f, p)
    rows = fetchall(
        f"SELECT e.path, count(*) FILTER (WHERE e.type='page_view') AS views, "
        f"count(*) FILTER (WHERE e.type='click' AND e.page_w > 0 AND {_DEV['mobile']}) AS cm, "
        f"count(*) FILTER (WHERE e.type='click' AND {_DEV['desktop']}) AS cd "
        f"FROM events e JOIN sessions s ON s.id=e.session_id "
        f"WHERE e.type IN ('page_view','click') AND e.path IS NOT NULL AND {w} "
        f"GROUP BY e.path HAVING count(*) FILTER (WHERE e.type='page_view') > 0 ORDER BY views DESC, e.path", p)
    return [{"path": r["path"], "views": int(r["views"]), "clicks_mobile": int(r["cm"]),
             "clicks_desktop": int(r["cd"])} for r in rows]


def _views(f: Filters, path: str, device: str) -> int:
    p: dict = {"path": path}
    w = where(f, p, skip=("device",))
    return int(fetchall(f"SELECT count(*) AS n FROM events e JOIN sessions s ON s.id=e.session_id "
                        f"WHERE e.type='page_view' AND e.path=%(path)s AND {_SESS_DEV.get(device, _SESS_DEV['mobile'])} "
                        f"AND {w}", p)[0]["n"])


def heatmap_clicks(f: Filters, path: str, device: str, width: int, height: int) -> dict:
    """Points binned to BIN px in snapshot coordinates (scaled from each click's page_w)."""
    p: dict = {"path": path, "w": width, "bin": BIN}
    w = where(f, p, skip=("device",))
    dev = _DEV.get(device, _DEV["mobile"])
    rows = fetchall(
        f"SELECT (floor(e.x::float*%(w)s/e.page_w/%(bin)s)*%(bin)s + %(bin)s/2)::int AS x, "
        f"(floor(e.y::float*%(w)s/e.page_w/%(bin)s)*%(bin)s + %(bin)s/2)::int AS y, count(*) AS v "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type='click' AND e.path=%(path)s "
        f"AND e.x IS NOT NULL AND e.y IS NOT NULL AND e.page_w > 0 AND {dev} AND {w} GROUP BY 1,2", p)
    pts = [{"x": r["x"], "y": r["y"], "v": int(r["v"])} for r in rows]
    elems = fetchall(
        f"SELECT coalesce(e.selector,'?') AS selector, "
        f"left(trim(regexp_replace(coalesce(e.text,''), '\\s+', ' ', 'g')),80) AS text, "
        f"coalesce(e.props->>'href','') AS href, count(*) FILTER (WHERE e.type='click') AS clicks, "
        f"count(*) FILTER (WHERE e.type='rage_click') AS rage, "
        f"avg(e.x::float*%(w)s/e.page_w) AS cx, avg(e.y::float*%(w)s/e.page_w) AS cy "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type IN ('click','rage_click') AND e.path=%(path)s "
        f"AND e.x IS NOT NULL AND e.page_w > 0 AND {dev} AND {w} GROUP BY 1,2,3 "
        f"ORDER BY clicks DESC, selector, text, href LIMIT 8", p)
    total = sum(pt["v"] for pt in pts)
    views = _views(f, path, device)
    return {"width": width, "height": height, "points": pts, "max": max((pt["v"] for pt in pts), default=0), "total": total,
            "views": views, "low_data": views < LOW_DATA_MIN,
            "elements": [{"key": json.dumps([r["selector"], r["text"], r["href"]], ensure_ascii=False, separators=(',', ':')),
                          "selector": r["selector"], "text": r["text"] or "", "href": r["href"], "clicks": int(r["clicks"]), "rage": int(r["rage"]),
                          "x": round(r["cx"]), "y": round(r["cy"])} for r in elems]}


def heatmap_scroll(f: Filters, path: str, device: str) -> dict:
    p: dict = {"path": path}
    w = where(f, p, skip=("device",))
    dev = _SESS_DEV["desktop"] if device == "desktop" else _SESS_DEV["mobile"]
    row = fetchall(
        f"WITH ordered AS (SELECT e.*, sum((e.type='page_view')::int) OVER "
        f"(PARTITION BY e.session_id ORDER BY e.ts,e.id ROWS UNBOUNDED PRECEDING) AS visit "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type IN ('page_view','scroll') AND {dev} AND {w}), "
        f"boundaries AS (SELECT *, first_value(path) OVER pv AS visit_path, "
        f"first_value(nullif(props->>'page_view_id','')) OVER pv AS visit_id FROM ordered "
        f"WINDOW pv AS (PARTITION BY session_id,visit ORDER BY ts,id ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)), "
        f"keyed AS (SELECT *, CASE WHEN nullif(props->>'page_view_id','') IS NOT NULL THEN 'id:'||(props->>'page_view_id') "
        f"WHEN visit>0 AND path IS NOT DISTINCT FROM visit_path THEN coalesce('id:'||visit_id,'legacy:'||visit::text) END AS instance FROM boundaries), "
        f"depths AS (SELECT session_id,instance,max(scroll_pct) AS m FROM keyed WHERE type='scroll' AND instance IS NOT NULL GROUP BY 1,2), "
        f"v AS (SELECT coalesce(d.m,0) AS m FROM keyed e LEFT JOIN depths d USING (session_id,instance) "
        f"WHERE e.type='page_view' AND e.path=%(path)s) "
        f"SELECT count(*) AS n, " + ",".join(f"count(*) FILTER (WHERE m >= {b}) AS b{b}" for b in range(0, 100, 10)) + " FROM v", p)[0]
    n = int(row["n"])
    return {"views": n, "low_data": n < LOW_DATA_MIN, "bands": [{"from_pct": b, "to_pct": b + 10, "reach": round(row[f"b{b}"] / n, 4) if n else 0.0,
                                   "reached": int(row[f"b{b}"])}
                                  for b in range(0, 100, 10)]}


# ---------- comparison (contracts/metrics.md, "Heatmap comparison") ----------
OTHERS = "others"
_TOP_CLICKED, _GOAL_EXTRA, _MAX_ELEMENTS = 5, 3, 8
_SIG_P = 0.05


def _band(y_pct: float) -> int:
    """The element's scroll band: its position rounded up to the next 25, at least 25, at most 100."""
    import math
    return int(min(100, max(25, math.ceil(round(y_pct * 100, 6) / 25) * 25)))


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def heatmap_compare(f: Filters, path: str, device: str, a: str, b: str = OTHERS, width: int = 0, height: int = 0) -> dict:
    """Ad `a` vs ad `b` (or every other session, `others`) on one page and device. Unit = page view of `path`."""
    from .cohort import z_test
    from .core import goal_sql, primary_goal
    from .errors import ad_names_map
    if not a or a == b:
        raise ValueError("a and b must be two different cohorts")
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    p: dict = {"path": path, "ca": a}
    w = where(f.with_(ad_id=None), p, skip=("device",))
    dev = _SESS_DEV["desktop"] if device == "desktop" else _SESS_DEV["mobile"]
    if b == OTHERS:
        cohorts = "TRUE"  # a + everything else
        side = "CASE WHEN s.ad_id IS NOT DISTINCT FROM %(ca)s THEN 'a' ELSE 'b' END"
    else:
        p["cb"] = b
        cohorts = "s.ad_id IN (%(ca)s, %(cb)s)"
        side = "CASE WHEN s.ad_id=%(ca)s THEN 'a' ELSE 'b' END"
    gs = goal_sql(goal, p, "s", "hcg")
    rows = fetchall(
        f"WITH ordered AS (SELECT e.id, e.session_id, e.type, e.ts, e.path, e.props, e.scroll_pct, e.selector, e.x, e.y, "
        f"e.page_w, e.page_h, left(trim(regexp_replace(coalesce(e.text,''), '\\s+', ' ', 'g')),80) AS text, "
        f"{side} AS side, ({gs}) AS goal, "
        f"sum((e.type='page_view')::int) OVER (PARTITION BY e.session_id ORDER BY e.ts,e.id ROWS UNBOUNDED PRECEDING) AS visit "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type IN ('page_view','scroll','click') "
        f"AND {dev} AND {w} AND {cohorts} AND EXISTS (SELECT 1 FROM events e2 "
        f"  WHERE e2.session_id=e.session_id AND e2.type='page_view' AND e2.path=%(path)s)), "
        f"boundaries AS (SELECT *, first_value(path) OVER pv AS visit_path, "
        f"first_value(nullif(props->>'page_view_id','')) OVER pv AS visit_id FROM ordered "
        f"WINDOW pv AS (PARTITION BY session_id,visit ORDER BY ts,id ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)) "
        f"SELECT session_id, type, path, scroll_pct, selector, text, x, y, page_w, page_h, side, goal, "
        f"CASE WHEN nullif(props->>'page_view_id','') IS NOT NULL THEN 'id:'||(props->>'page_view_id') "
        f"WHEN visit>0 AND path IS NOT DISTINCT FROM visit_path THEN coalesce('id:'||visit_id,'legacy:'||visit::text) END AS instance "
        f"FROM boundaries ORDER BY ts, id", p)

    # page views of the path, per cohort; depth = deepest scroll of the same page view
    pv: dict[tuple, dict] = {}
    for r in rows:
        if r["type"] == "page_view" and r["path"] == path and r["instance"]:
            pv.setdefault((r["session_id"], r["instance"]), {"side": r["side"], "depth": 0, "clicked": set()})
    clicks = []
    for r in rows:
        k = (r["session_id"], r["instance"])
        if r["type"] == "scroll" and k in pv and r["scroll_pct"] is not None:
            pv[k]["depth"] = max(pv[k]["depth"], r["scroll_pct"])
        elif r["type"] == "click" and r["path"] == path:
            clicks.append(r)

    def ekey(r):
        return json.dumps([r["selector"] or "?", r["text"] or ""], ensure_ascii=False, separators=(",", ":"))

    # points per cohort, binned like /api/heatmap/clicks
    pts: dict[str, dict] = {"a": {}, "b": {}}
    for r in clicks:
        if r["x"] is None or r["y"] is None or not r["page_w"] or not width:
            continue
        bx = int((r["x"] * width / r["page_w"]) // BIN * BIN + BIN // 2)
        by = int((r["y"] * width / r["page_w"]) // BIN * BIN + BIN // 2)
        pts[r["side"]][(bx, by)] = pts[r["side"]].get((bx, by), 0) + 1

    # elements: 5 most clicked (both cohorts) + up to 3 more leading to the goal
    stats: dict[str, dict] = {}
    for r in clicks:
        e = stats.setdefault(ekey(r), {"selector": r["selector"] or "?", "text": r["text"] or "", "clicks": 0, "ys": [],
                                       "sessions": set(), "goal_sessions": set(), "xs": [], "yp": []})
        e["clicks"] += 1
        if width and r["x"] is not None and r["y"] is not None and r["page_w"]:
            e["xs"].append(r["x"] * width / r["page_w"])
            e["yp"].append(r["y"] * width / r["page_w"])
        if r["y"] is not None and r["page_h"]:
            e["ys"].append(min(1.0, max(0.0, r["y"] / r["page_h"])))
        e["sessions"].add(r["session_id"])
        if r["goal"]:
            e["goal_sessions"].add(r["session_id"])
    order = sorted(stats, key=lambda k: (-stats[k]["clicks"], k))
    chosen = order[:_TOP_CLICKED]
    if goal:
        extra = sorted((k for k in order[_TOP_CLICKED:] if stats[k]["goal_sessions"]),
                       key=lambda k: (-len(stats[k]["goal_sessions"]), k))
        chosen += extra[:_GOAL_EXTRA]
    chosen = chosen[:_MAX_ELEMENTS]

    views = {"a": sum(1 for v in pv.values() if v["side"] == "a"), "b": sum(1 for v in pv.values() if v["side"] == "b")}
    elements = []
    for k in chosen:
        st = stats[k]
        y_pct = _median(st["ys"])
        band = _band(y_pct) if y_pct is not None else 25
        sides = {}
        for sd in ("a", "b"):
            n = views[sd]
            visible = sum(1 for v in pv.values() if v["side"] == sd and v["depth"] >= band)
            clicked_pv = {(c["session_id"], c["instance"]) for c in clicks
                          if c["side"] == sd and ekey(c) == k and (c["session_id"], c["instance"]) in pv}
            clickers = {c["session_id"] for c in clicks if c["side"] == sd and ekey(c) == k}
            goal_clickers = {c["session_id"] for c in clicks if c["side"] == sd and ekey(c) == k and c["goal"]}
            sides[sd] = {"views": n, "visible": visible, "visible_rate": _rate(visible, n),
                         "clicked": len(clicked_pv), "click_rate": _rate(len(clicked_pv), n),
                         "clickers": len(clickers), "goal_clickers": len(goal_clickers) if goal else None,
                         "goal_rate": _rate(len(goal_clickers), len(clickers)) if goal else None,
                         "low_data": {"visible": n < LOW_DATA_MIN, "click": n < LOW_DATA_MIN,
                                      "goal": len(clickers) < LOW_DATA_MIN}}
        A, B = sides["a"], sides["b"]
        tests = {"visible": (A["visible"], A["views"], B["visible"], B["views"]),
                 "click": (A["clicked"], A["views"], B["clicked"], B["views"])}
        if goal:
            tests["goal"] = (A["goal_clickers"], A["clickers"], B["goal_clickers"], B["clickers"])
        pvals, differs = {"visible": None, "click": None, "goal": None}, []
        for m, (h1, n1, h2, n2) in tests.items():
            if n1 and n2:
                pvals[m] = round(z_test(h1, n1, h2, n2)[1], 4)
                if pvals[m] < _SIG_P and n1 >= LOW_DATA_MIN and n2 >= LOW_DATA_MIN:
                    differs.append(m)
        elements.append({"key": k, "selector": st["selector"], "text": st["text"],
                         "y_pct": round(y_pct, 4) if y_pct is not None else None, "band": band,
                         "x": round(sum(st["xs"]) / len(st["xs"])) if st["xs"] else None,
                         "y": round(sum(st["yp"]) / len(st["yp"])) if st["yp"] else None,
                         "a": A, "b": B, "p": pvals, "differs": differs, "significant": bool(differs)})

    names = ad_names_map(f.site)

    def cohort(sd: str, key: str) -> dict:
        ps = [{"x": x, "y": y, "v": v} for (x, y), v in pts[sd].items()]
        return {"key": key, "label": None if key == OTHERS else names.get(key, key), "views": views[sd],
                "low_data": views[sd] < LOW_DATA_MIN, "points": ps, "max": max((q["v"] for q in ps), default=0),
                "total": sum(q["v"] for q in ps)}

    return {"path": path, "device": "desktop" if device == "desktop" else "mobile", "width": width, "height": height,
            "a": cohort("a", a), "b": cohort("b", b), "elements": elements,
            "goal": {"id": goal["id"], "name": goal["name"]} if goal else None}
