"""/api/sites*"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import query as q

router = APIRouter()


class SiteIn(BaseModel):
    name: str
    domain: str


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
