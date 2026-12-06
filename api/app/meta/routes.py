"""/api/meta/* — read-only Meta connection. The token never appears in a response."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from .. import config
from .. import query as q
from ..routes.analytics import filters
from . import linkcheck, oauth, store, sync
from .crypto import CryptoUnavailable
from .graph import MetaError
from .policy import is_sample as _is_sample, SAMPLE_MESSAGE

router = APIRouter(prefix="/api/meta")
log = logging.getLogger("postclick.meta")


def _site(site: str) -> str:
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return site


def _real_site(site: str) -> str:
    _site(site)
    if _is_sample(site):
        raise HTTPException(409, SAMPLE_MESSAGE)
    return site


@router.get("/connect")
def connect(site: str, return_to: str = Query("settings", alias="return")):
    _real_site(site)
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
    return RedirectResponse(oauth.dialog_url(state, popup=return_to == "popup"), 302)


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
    _real_site(body.site)
    if not store.select_account(body.site, body.account_id.removeprefix("act_")):
        raise HTTPException(404, "Reklam hesabı bulunamadı.")
    sync.start_background(body.site)
    return {"sync_running": store.sync_running(body.site)}


class SiteIn(BaseModel):
    site: str


@router.post("/sync", status_code=202)
def run_sync(body: SiteIn, response: Response):
    site = _real_site(body.site)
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
    _real_site(site)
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


# ---------------- Meta Pixel and Conversions API (api.md) ----------------
class PixelBody(BaseModel):
    site: str
    pixel_id: str | None = None


class CapiBody(BaseModel):
    site: str
    token: str | None = None
    clear_token: bool = False
    test_event_code: str | None = None
    enabled: bool | None = None
    quality_event: bool | None = None
    pixel_id: str | None = None


class MappingRow(BaseModel):
    source: str
    meta_event: str | None = None
    send_capi: bool = True


class MappingsBody(BaseModel):
    site: str
    rows: list[MappingRow]


@router.get("/pixels")
def pixels(site: str):
    from . import capi
    return capi.list_pixels(_site(site))


@router.post("/pixels/refresh")
def pixels_refresh(b: PixelBody):
    from . import capi
    _site(b.site)
    try:
        return capi.refresh_pixels(b.site)
    except ValueError as e:
        raise HTTPException(409, str(e))
    except (MetaError, CryptoUnavailable) as e:
        raise HTTPException(502, getattr(e, "message", None) or str(e))


@router.post("/pixels/select")
def pixels_select(b: PixelBody):
    from . import capi
    _site(b.site)
    if not b.pixel_id or not capi.select_pixel(b.site, b.pixel_id):
        raise HTTPException(404, "Pixel bulunamadı; listeyi yenileyin.")
    return capi.list_pixels(b.site)


@router.get("/capi")
def capi_get(site: str):
    from . import capi
    return capi.overview(_site(site))


@router.put("/capi")
def capi_put(b: CapiBody):
    from . import capi
    _site(b.site)
    if b.token is not None and _is_sample(b.site):
        raise HTTPException(409, SAMPLE_MESSAGE)
    if b.token is not None and not (20 <= len(b.token.strip()) <= 1000):
        raise HTTPException(400, "Token geçersiz görünüyor.")
    if b.pixel_id is not None and not capi.select_pixel(b.site, b.pixel_id):
        raise HTTPException(404, "Pixel bulunamadı; listeyi yenileyin.")
    code = (b.test_event_code or "").strip()[:40] or None if b.test_event_code is not None else None
    kw = {k: v for k, v in (("enabled", b.enabled), ("quality_event", b.quality_event)) if v is not None}
    if b.test_event_code is not None:
        kw["test_event_code"] = code
    try:
        capi.save_config(b.site, token=b.token, clear_token=b.clear_token, **kw)
    except CryptoUnavailable as e:
        raise HTTPException(503, str(e))
    return capi.overview(b.site)


@router.put("/capi/mappings")
def capi_mappings(b: MappingsBody):
    from . import capi
    _site(b.site)
    try:
        capi.save_mappings(b.site, [r.model_dump() for r in b.rows])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return capi.overview(b.site)


@router.post("/capi/test")
def capi_test(b: PixelBody, request: Request):
    from ..collect.routes import client_ip
    from . import capi
    _site(b.site)
    return capi.send_test(b.site, client_ip(request), request.headers.get("user-agent"))


@router.get("/pixel-health")
def pixel_health(f: q.Filters = Depends(filters)):
    from ..query.pixel import pixel_health as ph
    try:
        return ph(f)
    except ValueError as e:
        raise HTTPException(400, str(e))
