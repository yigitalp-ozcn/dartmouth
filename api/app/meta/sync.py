"""Pull ads + 30d insights from Meta into ads / ad_insights. Query-ish helpers live here to keep routes thin."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from ..db import conn, fetchall, fetchone
from . import client
from .client import MetaError

log = logging.getLogger("meta")
LAST_SYNC: dict[str, str] = {}  # site -> ISO ts (in-memory; fine for the hackathon)

URL_TAGS = ("utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}"
            "&ad_id={{ad.id}}&adset_id={{adset.id}}&campaign_id={{campaign.id}}")


def site_creds(site: str) -> tuple[str, str] | None:
    r = fetchone("SELECT meta_account_id, meta_token FROM sites WHERE id=%(s)s", {"s": site})
    if r and r["meta_account_id"] and r["meta_token"]:
        return r["meta_account_id"], r["meta_token"]
    return None


def save_credentials(site: str, account_id: str, token: str) -> None:
    with conn() as c:
        c.execute("UPDATE sites SET meta_account_id=%s, meta_token=%s WHERE id=%s",
                  (client.norm_account(account_id), token, site))


def upsert_ads(site: str, ads: list[dict]) -> int:
    with conn() as c:
        for a in ads:
            cr = a.get("creative") or {}
            camp, aset = a.get("campaign") or {}, a.get("adset") or {}
            c.execute(
                "INSERT INTO ads (id,site_id,campaign_id,campaign_name,adset_id,adset_name,name,status,creative_title,"
                "creative_body,image_url,destination_url,url_tags) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (id) DO UPDATE SET campaign_id=EXCLUDED.campaign_id, campaign_name=EXCLUDED.campaign_name,"
                "adset_id=EXCLUDED.adset_id, adset_name=EXCLUDED.adset_name, name=EXCLUDED.name, status=EXCLUDED.status,"
                "creative_title=EXCLUDED.creative_title, creative_body=EXCLUDED.creative_body,"
                "image_url=EXCLUDED.image_url, destination_url=EXCLUDED.destination_url, url_tags=EXCLUDED.url_tags "
                "WHERE ads.site_id=EXCLUDED.site_id",
                (a["id"], site, camp.get("id"), camp.get("name"), aset.get("id"), aset.get("name"),
                 a.get("name") or a["id"], "ACTIVE" if a.get("status") == "ACTIVE" else "PAUSED",
                 cr.get("title"), cr.get("body"), cr.get("image_url") or cr.get("thumbnail_url"),
                 client.destination_of(cr), cr.get("url_tags")))
    return len(ads)


def upsert_insights(rows: list[dict]) -> int:
    n = 0
    with conn() as c:
        known = {r["id"] for r in c.execute("SELECT id FROM ads").fetchall()}
        for r in rows:
            if r.get("ad_id") not in known:
                continue
            c.execute(
                "INSERT INTO ad_insights (ad_id,date,spend,impressions,link_clicks,purchases) VALUES (%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (ad_id,date) DO UPDATE SET spend=EXCLUDED.spend, impressions=EXCLUDED.impressions,"
                "link_clicks=EXCLUDED.link_clicks, purchases=EXCLUDED.purchases",
                (r["ad_id"], r["date_start"], float(r.get("spend") or 0), int(r.get("impressions") or 0),
                 int(r.get("inline_link_clicks") or 0), client.purchases_from(r.get("actions"))))
            n += 1
    return n


def sync_site(site: str) -> dict:
    creds = site_creds(site)
    if not creds:
        raise MetaError("Bu site için Meta bağlantısı yok. Ayarlar'dan hesabını bağla.", 400)
    account, token = creds
    ads = client.list_ads(account, token)
    n_ads = upsert_ads(site, ads)
    until = date.today()
    ins = client.fetch_insights(account, token, (until - timedelta(days=30)).isoformat(), until.isoformat())
    n_ins = upsert_insights(ins)
    LAST_SYNC[site] = datetime.now(timezone.utc).isoformat()
    return {"ok": True, "ads": n_ads, "insights": n_ins, "synced_at": LAST_SYNC[site]}


def status(site: str) -> dict:
    r = fetchone("SELECT meta_account_id, meta_token IS NOT NULL AS has_token FROM sites WHERE id=%(s)s", {"s": site})
    return {"connected": bool(r and r["meta_account_id"]), "has_token": bool(r and r["has_token"]),
            "account_id": r["meta_account_id"] if r else None, "last_sync": LAST_SYNC.get(site)}


def link_check(site: str) -> dict:
    rows = fetchall("SELECT id,name,status,url_tags FROM ads WHERE site_id=%(s)s ORDER BY (status='ACTIVE') DESC, name",
                    {"s": site})
    missing = [{"ad_id": r["id"], "name": r["name"], "status": r["status"],
                "reason": "URL parametrelerinde ad_id yok"} for r in rows if "ad_id=" not in (r["url_tags"] or "")]
    return {"url_tags": URL_TAGS, "missing": missing, "ok_count": len(rows) - len(missing)}


def sites_with_token() -> list[str]:
    return [r["id"] for r in fetchall("SELECT id FROM sites WHERE meta_token IS NOT NULL AND meta_token<>''")]
