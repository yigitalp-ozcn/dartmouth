from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..query import site_exists
from . import client, sync
from .client import MetaError

router = APIRouter()


class ConnectBody(BaseModel):
    site: str
    account_id: str
    token: str


def _err(e: MetaError):
    return HTTPException(e.status, e.message)


@router.post("/api/meta/connect")
def connect(b: ConnectBody):
    if not site_exists(b.site):
        raise HTTPException(404, "Site bulunamadı")
    if not b.account_id.strip() or not b.token.strip():
        raise HTTPException(400, "Hesap kimliği ve erişim anahtarı gerekli.")
    try:
        accounts = client.validate_token(b.token.strip())
        want = client.norm_account(b.account_id)
        if accounts and want not in {a.get("id") for a in accounts}:
            raise MetaError("Bu anahtar, girdiğin reklam hesabına erişemiyor. Hesap kimliğini kontrol et.", 400)
        sync.save_credentials(b.site, want, b.token.strip())
        res = sync.sync_site(b.site)
    except MetaError as e:
        raise _err(e)
    return {**res, "account_id": want}


@router.post("/api/meta/sync")
def run_sync(site: str):
    if not site_exists(site):
        raise HTTPException(404, "Site bulunamadı")
    try:
        return sync.sync_site(site)
    except MetaError as e:
        raise _err(e)


@router.get("/api/meta/status")
def meta_status(site: str):
    return sync.status(site)


@router.get("/api/ads/link-check")
def link_check(site: str):
    if not site_exists(site):
        raise HTTPException(404, "Site bulunamadı")
    return sync.link_check(site)
