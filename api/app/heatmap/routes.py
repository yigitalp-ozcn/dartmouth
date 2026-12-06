"""/api/heatmap/*"""
from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from .. import query as q
from . import snapshot

router = APIRouter()


def filters(site: str, date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
            ad_id: str | None = None, device: str | None = None, goal: int | None = None) -> q.Filters:
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    if q.range_too_long(date_from, date_to):
        raise HTTPException(422, f"date range longer than {q.MAX_RANGE_DAYS} days")
    return q.Filters(site=site, date_from=date_from, date_to=date_to, ad_id=ad_id, device=device, goal_id=goal)


def _dev(f: q.Filters, path: str | None = None) -> str:
    """Explicit device wins; otherwise the device with more clicks on this page (desktop on a tie)."""
    if f.device == "desktop":
        return "desktop"
    if f.device in ("mobile", "tablet"):
        return "mobile"
    if path:
        for p in q.heatmap_pages(f):
            if p["path"] == path:
                return "mobile" if p["clicks_mobile"] > p["clicks_desktop"] else "desktop"
    return "desktop"


@router.get("/api/heatmap/pages")
def pages(f: q.Filters = Depends(filters)):
    return q.heatmap_pages(f)


@router.get("/api/heatmap/clicks")
def clicks(path: str, f: q.Filters = Depends(filters)):
    dev = _dev(f, path)
    try:
        snap = snapshot.get_snapshot(f.site, path, dev)
    except Exception as e:  # page unreachable
        raise HTTPException(502, f"snapshot failed: {e}")
    r = q.heatmap_clicks(f, path, dev, snap["width"], snap["height"])
    r["snapshot_url"] = "/api/heatmap/snapshot?" + urlencode({"site": f.site, "path": path, "device": dev})
    r["device"] = dev
    return r


@router.get("/api/heatmap/scroll")
def scroll(path: str, f: q.Filters = Depends(filters)):
    dev = _dev(f, path)
    r = q.heatmap_scroll(f, path, dev)
    s = snapshot.peek(f.site, path, dev)
    r.update(device=dev, snapshot_url="/api/heatmap/snapshot?" + urlencode({"site": f.site, "path": path, "device": dev}),
             width=s["width"] if s else None, height=s["height"] if s else None)
    return r


@router.get("/api/heatmap/compare")
def compare(path: str, a: str, b: str = q.heatmap.OTHERS, f: q.Filters = Depends(filters)):
    """Two cohorts side by side on one page and device (contracts/api.md, metrics.md "Heatmap comparison")."""
    if not a or a == b:
        raise HTTPException(400, "a and b must be two different cohorts")
    dev = _dev(f.with_(ad_id=None), path)
    try:
        snap = snapshot.get_snapshot(f.site, path, dev)
        width, height = snap["width"], snap["height"]
    except Exception:  # no snapshot: the numbers still work, the panel shows no image
        width, height = 0, 0
    r = q.heatmap_compare(f, path, dev, a, b, width, height)
    r["snapshot_url"] = ("/api/heatmap/snapshot?" + urlencode({"site": f.site, "path": path, "device": dev})) if width else None
    return r


@router.get("/api/heatmap/snapshot")
def snap(site: str, path: str, device: str = "mobile"):
    if not q.site_exists(site):
        raise HTTPException(404, "site not found")
    device = "desktop" if device == "desktop" else "mobile"
    try:
        row = snapshot.get_snapshot(site, path, device)
    except Exception as e:
        raise HTTPException(502, f"snapshot failed: {e}")
    return FileResponse(row["image_path"], media_type="image/png", headers={"Cache-Control": "public, max-age=300"})
