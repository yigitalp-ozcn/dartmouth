"""Does each ad's link carry ad_id={{ad.id}}? Reads url_tags and the destination URL's query together."""
from urllib.parse import parse_qsl, urlsplit

from ..db import fetchall
from . import store

TEMPLATE = "utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}&ad_id={{ad.id}}"
AD_PARAM = "ad_id={{ad.id}}"


def _params(url_tags: str | None, link_url: str | None) -> list[tuple[str, str]]:
    out = parse_qsl((url_tags or "").lstrip("?&"), keep_blank_values=True)
    if link_url:
        try:
            out += parse_qsl(urlsplit(link_url).query, keep_blank_values=True)
        except ValueError:
            pass
    return [(k.strip().lower(), v.strip()) for k, v in out]


def link_status(url_tags: str | None, link_url: str | None, ad_id: str) -> str:
    """ok: ad_id is {{ad.id}} or the ad's own id; partial: utm_* but no valid ad_id; missing: neither."""
    params = _params(url_tags, link_url)
    if any(k == "ad_id" and v.replace(" ", "") in ("{{ad.id}}", ad_id) for k, v in params):
        return "ok"
    if any(k.startswith("utm_") for k, _ in params):
        return "partial"
    return "missing"


def fix_text(status: str, url_tags: str | None) -> str | None:
    if status == "ok":
        return None
    if status == "partial":
        return ("&" if (url_tags or "").strip() else "") + AD_PARAM
    return TEMPLATE


def link_check(site: str) -> dict:
    acct = store.selected_account(site)
    rows = fetchall(
        "SELECT a.id, a.name, a.effective_status, a.url_tags, a.link_url, c.name AS campaign_name "
        "FROM meta_ads a LEFT JOIN meta_campaigns c ON c.site_id=a.site_id AND c.id=a.campaign_id "
        "WHERE a.site_id=%(s)s AND a.account_id=%(a)s "
        "ORDER BY (a.effective_status='ACTIVE') DESC, c.name NULLS LAST, a.name NULLS LAST, a.id",
        {"s": site, "a": acct["id"] if acct else None})
    out, counts = [], {"ok": 0, "partial": 0, "missing": 0}
    for r in rows:
        st = link_status(r["url_tags"], r["link_url"], r["id"])
        counts[st] += 1
        out.append({"ad_id": r["id"], "ad_name": r["name"], "campaign_name": r["campaign_name"],
                    "effective_status": r["effective_status"], "status": st, "fix": fix_text(st, r["url_tags"])})
    return {"rows": out, "counts": counts}
