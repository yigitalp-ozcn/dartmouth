"""/api/sites*"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .. import query as q
from ..auth import principal
from ..onboarding import service as onboarding

router = APIRouter()


class SiteIn(BaseModel):
    """Onboarding sends `url`; the older form sends `name` + `domain`."""
    url: str | None = Field(None, max_length=2048)
    name: str | None = Field(None, max_length=120)
    domain: str | None = Field(None, max_length=255)


class ConfirmIn(BaseModel):
    name: str | None = Field(None, max_length=120)
    purpose: str | None = Field(None, max_length=500)


class SitePatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    purpose: str | None = Field(None, max_length=500)
    install_method: str | None = None
    extra_domains: list[str] | None = None
    timezone: str | None = None
    consent_mode: str | None = None
    retention_days: int | None = None
    recording_retention_days: int | None = None
    confirm_delete: bool = False


def _owner(request: Request) -> int | None:
    """The account a request acts for; None for the admin and open development mode (every site)."""
    p = principal(request)
    return p.user_id if p is not None and p.kind == "user" else None


@router.get("/api/sites")
def sites(request: Request):
    return q.list_sites(_owner(request))


@router.post("/api/sites")
def create_site(body: SiteIn, request: Request):
    try:
        return q.create_site(body.name, body.domain, body.url, owner_user_id=_owner(request))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/sites/{site_id}/analyze")
def analyze_site(site_id: str):
    """Crawl the site and save its profile (api.md, "Onboarding"). An unreadable site is 200 with profile.error."""
    r = onboarding.analyze(site_id)
    if r is None:
        raise HTTPException(404, "site not found")
    return r


@router.post("/api/sites/{site_id}/confirm")
def confirm_site(site_id: str, body: ConfirmIn):
    try:
        r = onboarding.confirm(site_id, body.name, body.purpose)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if r is None:
        raise HTTPException(404, "site not found")
    return r


@router.delete("/api/sites/{site_id}")
def delete_site(site_id: str, confirm: str):
    """Delete a site with all its data and files. `confirm` must repeat the id. Cannot be undone."""
    if confirm != site_id:
        raise HTTPException(422, "confirm must equal the site id")
    r = q.delete_site(site_id)
    if r is None:
        raise HTTPException(404, "site not found")
    return r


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
                          body.recording_retention_days, body.confirm_delete, name=body.name, purpose=body.purpose,
                          install_method=body.install_method)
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
