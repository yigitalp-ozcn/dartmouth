"""/api/meta/* — read-only Meta connection. The token never appears in a response."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from .. import config
from .. import query as q
from ..routes.analytics import filters
from . import linkcheck, oauth, store, sync
from .crypto import CryptoUnavailable
from .graph import MetaError

router = APIRouter(prefix="/api/meta")
log = logging.getLogger("postclick.meta")


def _site(site: str) -> str:
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return site


def _is_sample(site: str) -> bool:
    row = store.get_connection(site)
    return bool(row and row["source"] == "sample")


@router.get("/connect")
def connect(site: str, return_to: str = Query("settings", alias="return")):
    _site(site)
    if _is_sample(site):
        return RedirectResponse(oauth.return_path(site, return_to, meta="sample"), 302)
    missing = oauth.missing_settings()
    if missing:
        raise HTTPException(503, "Meta bağlantısı yapılandırılmamış: " + ", ".join(missing) + " eksik.")
    if config.META_ACCESS_TOKEN:
        try:
            oauth.connect_env(site)
        except oauth.OAuthFailure as f:
            return RedirectResponse(oauth.return_path(site, return_to, meta_error=f.code), 302)
        except (MetaError, CryptoUnavailable):
            return RedirectResponse(oauth.return_path(site, return_to, meta_error="exchange"), 302)
        return RedirectResponse(oauth.return_path(site, return_to, meta="connected"), 302)
    state = oauth.new_state(site, return_to)
    return RedirectResponse(oauth.dialog_url(state), 302)


@router.get("/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             error_code: str | None = None):
    try:
        site, ret = oauth.handle_callback(code, state, error, error_code)
    except oauth.OAuthFailure as f:
        site = getattr(f, "site", None)
        if not site:
            return RedirectResponse("/settings?tab=meta&meta_error=" + f.code, 302)
        return RedirectResponse(oauth.return_path(site, f.return_to, meta_error=f.code), 302)
    except CryptoUnavailable:
        return RedirectResponse("/settings?tab=meta&meta_error=exchange", 302)
    return RedirectResponse(oauth.return_path(site, ret, meta="connected"), 302)


@router.get("/status")
def status(site: str):
    return store.status(_site(site))


@router.get("/ad-accounts")
def ad_accounts(site: str):
    _site(site)
    try:
        return oauth.fetch_accounts(site)
    except (MetaError, CryptoUnavailable) as e:
        stored = store.list_accounts(site)
        if stored:
            return stored
        raise HTTPException(502, getattr(e, "message", None) or str(e))


class SelectIn(BaseModel):
    site: str
    account_id: str


@router.post("/ad-accounts/select", status_code=202)
def select_account(body: SelectIn):
    _site(body.site)
    if not store.select_account(body.site, body.account_id.removeprefix("act_")):
        raise HTTPException(404, "Reklam hesabı bulunamadı.")
    if _is_sample(body.site):
        return {"sync_running": False}
    sync.start_background(body.site)
    return {"sync_running": store.sync_running(body.site)}


class SiteIn(BaseModel):
    site: str


@router.post("/sync", status_code=202)
def run_sync(body: SiteIn, response: Response):
    site = _site(body.site)
    if _is_sample(site):
        response.status_code = 200
        return {"skipped": "sample"}
    if not store.is_connected(store.get_connection(site)):
        raise HTTPException(400, "Meta hesabı bağlı değil.")
    if not store.selected_account(site):
        raise HTTPException(400, "Önce bir reklam hesabı seçin.")
    if store.sync_running(site):
        raise HTTPException(409, "Senkronizasyon zaten sürüyor.")
    sync.start_background(site)
    return {"sync_running": True}


@router.delete("/connection", status_code=204)
def disconnect(site: str):
    _site(site)
    store.disconnect(site)
    return Response(status_code=204)


@router.get("/link-check")
def link_check(site: str):
    return linkcheck.link_check(_site(site))


@router.get("/measurement")
def measurement(f: q.Filters = Depends(filters)):
    try:
        return q.meta_measurement(f)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/action-types")
def action_types(site: str):
    return q.action_types(_site(site))


@router.get("/campaigns")
def campaigns(f: q.Filters = Depends(filters), compare: str | None = None):
    try:
        return q.meta_campaigns(f, compare)
    except ValueError as e:
        raise HTTPException(400, str(e))
