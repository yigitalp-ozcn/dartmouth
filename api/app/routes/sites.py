"""/api/sites*"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import query as q

router = APIRouter()


class SiteIn(BaseModel):
    name: str
    domain: str


class SitePatch(BaseModel):
    extra_domains: list[str] | None = None
    timezone: str | None = None
    consent_mode: str | None = None
    retention_days: int | None = None
    recording_retention_days: int | None = None
    confirm_delete: bool = False


@router.get("/api/sites")
def sites():
    return q.list_sites()


@router.post("/api/sites")
def create_site(body: SiteIn):
    try:
        return q.create_site(body.name, body.domain)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/api/sites/{site_id}/setup")
def site_setup(site_id: str):
    r = q.setup(site_id)
    if r is None:
        raise HTTPException(404, "site not found")
    return r


@router.patch("/api/sites/{site_id}")
def patch_site(site_id: str, body: SitePatch):
    try:
        r = q.update_site(site_id, body.extra_domains, body.timezone, body.consent_mode, body.retention_days,
                          body.recording_retention_days, body.confirm_delete)
    except q.NeedsConfirm as e:
        raise HTTPException(409, {"message": "confirm_delete required", "preview": e.preview})
    except ValueError as e:
        raise HTTPException(422, str(e))
    if r is None:
        raise HTTPException(404, "site not found")
    return r


def _site_or_404(site: str):
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")


@router.get("/api/privacy/retention/preview")
def retention_preview(site: str, retention_days: int | None = None, recording_retention_days: int | None = None):
    _site_or_404(site)
    try:
        return q.retention_preview(site, retention_days, recording_retention_days)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/api/privacy/visitor/{visitor_id}")
def visitor_export(visitor_id: str, site: str):
    _site_or_404(site)
    r = q.visitor_export(site, visitor_id)
    if r is None:
        raise HTTPException(404, "visitor not found")
    return r


@router.delete("/api/privacy/visitor/{visitor_id}")
def visitor_delete(visitor_id: str, site: str):
    _site_or_404(site)
    r = q.visitor_delete(site, visitor_id)
    if r is None:
        raise HTTPException(404, "visitor not found")
    return r


@router.get("/api/privacy/log")
def privacy_log(site: str):
    _site_or_404(site)
    return q.privacy_log(site)


@router.post("/api/sites/{site_id}/setup/{key}", status_code=204)
def mark_setup(site_id: str, key: str):
    try:
        ok = q.mark_setup(site_id, key)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not ok:
        raise HTTPException(404, "site not found")
