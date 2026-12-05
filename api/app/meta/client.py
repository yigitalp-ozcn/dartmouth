"""Meta Marketing API (Graph) client. Read-only (ads_read). All errors surface as MetaError with a Turkish message."""
from __future__ import annotations

import httpx

from ..config import META_GRAPH_VERSION

BASE = f"https://graph.facebook.com/{META_GRAPH_VERSION}"
AD_FIELDS = ("id,name,status,effective_status,campaign{id,name},adset{id,name},"
             "creative{title,body,image_url,thumbnail_url,object_story_spec,url_tags,link_url}")
INSIGHT_FIELDS = "ad_id,spend,impressions,inline_link_clicks,actions"
PURCHASE_TYPES = ("purchase", "offsite_conversion.fb_pixel_purchase", "omni_purchase")
MAX_PAGES = 50


class MetaError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def _explain(err: dict | None, http_status: int) -> str:
    err = err or {}
    code, sub = err.get("code"), err.get("error_subcode")
    if code == 190 or sub in (458, 459, 460, 463, 467):
        return "Meta erişim anahtarının süresi dolmuş ya da geçersiz. Yeni bir anahtar oluşturup tekrar bağla."
    if code in (4, 17, 32, 613) or http_status == 429:
        return "Meta istek sınırına ulaşıldı. Birkaç dakika sonra tekrar dene."
    if code in (10, 200, 294):
        return "Bu anahtarın reklam verilerini okuma izni yok. ads_read iznini ver."
    if code == 100:
        return "Reklam hesabı kimliği geçersiz görünüyor. act_ ile başlayan kimliği kontrol et."
    return "Meta'dan yanıt alınamadı: " + str(err.get("message") or f"HTTP {http_status}")


def _get(url: str, token: str, params: dict | None = None) -> dict:
    p = dict(params or {})
    p["access_token"] = token
    try:
        r = httpx.get(url, params=p, timeout=30)
    except httpx.HTTPError:
        raise MetaError("Meta sunucusuna ulaşılamadı. İnternet bağlantını kontrol edip tekrar dene.", 502)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or "error" in data:
        raise MetaError(_explain(data.get("error"), r.status_code), 429 if r.status_code == 429 else 400)
    return data


def _paged(url: str, token: str, params: dict) -> list[dict]:
    out: list[dict] = []
    data = _get(url, token, params)
    for _ in range(MAX_PAGES):
        out.extend(data.get("data", []))
        nxt = (data.get("paging") or {}).get("next")
        if not nxt:
            break
        # `next` already carries the query string incl. token
        try:
            r = httpx.get(nxt, timeout=30)
            data = r.json()
        except (httpx.HTTPError, ValueError):
            raise MetaError("Meta sunucusuna ulaşılamadı. İnternet bağlantını kontrol edip tekrar dene.", 502)
        if r.status_code >= 400 or "error" in data:
            raise MetaError(_explain(data.get("error"), r.status_code))
    return out


def norm_account(account_id: str) -> str:
    a = account_id.strip()
    return a if a.startswith("act_") else f"act_{a}"


def validate_token(token: str) -> list[dict]:
    """Returns the ad accounts the token can see ([{id,name}]). Raises MetaError."""
    return _paged(f"{BASE}/me/adaccounts", token, {"fields": "id,name,account_status", "limit": 100})


def list_ads(account_id: str, token: str) -> list[dict]:
    return _paged(f"{BASE}/{norm_account(account_id)}/ads", token, {"fields": AD_FIELDS, "limit": 100})


def fetch_insights(account_id: str, token: str, since: str, until: str) -> list[dict]:
    return _paged(f"{BASE}/{norm_account(account_id)}/insights", token, {
        "level": "ad", "time_increment": 1, "fields": INSIGHT_FIELDS, "limit": 500,
        "time_range": f'{{"since":"{since}","until":"{until}"}}'})


def purchases_from(actions: list[dict] | None) -> int:
    best = 0
    for a in actions or []:
        if a.get("action_type") in PURCHASE_TYPES:
            best = max(best, int(float(a.get("value", 0))))  # types overlap; don't double count
    return best


def destination_of(creative: dict) -> str | None:
    if creative.get("link_url"):
        return creative["link_url"]
    oss = creative.get("object_story_spec") or {}
    for key in ("link_data", "video_data"):
        d = oss.get(key) or {}
        if d.get("link"):
            return d["link"]
        cta = (d.get("call_to_action") or {}).get("value") or {}
        if cta.get("link"):
            return cta["link"]
    return None
