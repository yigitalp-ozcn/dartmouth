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
        r = q.update_site(site_id, body.extra_domains, body.timezone)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if r is None:
        raise HTTPException(404, "site not found")
    return r


@router.post("/api/sites/{site_id}/setup/{key}", status_code=204)
def mark_setup(site_id: str, key: str):
    try:
        ok = q.mark_setup(site_id, key)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not ok:
        raise HTTPException(404, "site not found")
