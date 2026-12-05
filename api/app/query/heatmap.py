"""Heatmap queries: pages, click points (binned), scroll reach bands."""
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
        f"SELECT coalesce(e.selector,'?') AS selector, max(e.text) AS text, count(*) FILTER (WHERE e.type='click') AS clicks, "
        f"count(*) FILTER (WHERE e.type='rage_click') AS rage, "
        f"avg(e.x::float*%(w)s/e.page_w) AS cx, avg(e.y::float*%(w)s/e.page_w) AS cy "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type IN ('click','rage_click') AND e.path=%(path)s "
        f"AND e.x IS NOT NULL AND e.page_w > 0 AND {dev} AND {w} GROUP BY 1 ORDER BY count(*) DESC LIMIT 8", p)
    total = sum(pt["v"] for pt in pts)
    views = _views(f, path, device)
    return {"width": width, "height": height, "points": pts, "max": max((pt["v"] for pt in pts), default=0), "total": total,
            "views": views, "low_data": views < LOW_DATA_MIN,
            "elements": [{"selector": r["selector"], "text": r["text"] or "", "clicks": int(r["clicks"]), "rage": int(r["rage"]),
                          "x": round(r["cx"]), "y": round(r["cy"])} for r in elems]}


def heatmap_scroll(f: Filters, path: str, device: str) -> dict:
    p: dict = {"path": path}
    w = where(f, p, skip=("device",))
    dev = _SESS_DEV["desktop"] if device == "desktop" else _SESS_DEV["mobile"]
    row = fetchall(
        f"WITH v AS (SELECT e.session_id, coalesce((SELECT max(x.scroll_pct) FROM events x WHERE x.session_id=e.session_id "
        f"AND x.type='scroll' AND x.path=e.path), 0) AS m "
        f"FROM events e JOIN sessions s ON s.id=e.session_id WHERE e.type='page_view' AND e.path=%(path)s AND {dev} AND {w}) "
        f"SELECT count(*) AS n, " + ",".join(f"count(*) FILTER (WHERE m >= {b}) AS b{b}" for b in range(0, 100, 10)) + " FROM v", p)[0]
    n = int(row["n"])
    return {"views": n, "low_data": n < LOW_DATA_MIN, "bands": [{"from_pct": b, "to_pct": b + 10, "reach": round(row[f"b{b}"] / n, 4) if n else 0.0}
                                  for b in range(0, 100, 10)]}
