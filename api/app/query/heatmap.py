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
