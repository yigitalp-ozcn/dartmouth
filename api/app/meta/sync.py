"""Pull campaign/ad set/ad structure and daily ad insights for a site's selected account.

Everything is fetched into memory first; only then is anything written. Structure and insights are written in
two separate transactions, so a failure never leaves half a structure or half an insights window. On failure the
Turkish message goes to meta_connections.last_error and previously synced rows stay untouched.
"""
import json
import logging
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..db import conn, fetchall, fetchone
from . import store
from .crypto import CryptoUnavailable
from .graph import Graph, MetaError

log = logging.getLogger("postclick.meta")
UTC = timezone.utc
FIRST_DAYS = 30
REFRESH_DAYS = 3

CAMPAIGN_FIELDS = "id,name,effective_status,created_time,updated_time"
ADSET_FIELDS = "id,name,campaign_id,effective_status,created_time,updated_time"
AD_FIELDS = ("id,name,adset_id,campaign_id,effective_status,created_time,updated_time,"
             "creative{title,body,image_url,thumbnail_url,url_tags,object_story_spec,asset_feed_spec}")
INSIGHT_FIELDS = "ad_id,spend,impressions,clicks,inline_link_clicks,account_currency,actions,action_values,date_start"


class SyncSkipped(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def account_today(tz_name: str | None, now: datetime | None = None) -> date:
    try:
        tz = ZoneInfo(tz_name) if tz_name else UTC
    except (ZoneInfoNotFoundError, ValueError):
        tz = UTC
    return (now or datetime.now(UTC)).astimezone(tz).date()


def insights_window(tz_name: str | None, first: bool, now: datetime | None = None) -> tuple[date, date]:
    until = account_today(tz_name, now)
    return until - timedelta(days=(FIRST_DAYS if first else REFRESH_DAYS) - 1), until


def creative_link(creative: dict) -> str | None:
    spec = creative.get("object_story_spec") or {}
    link = (spec.get("link_data") or {}).get("link")
    if not link:
        cta = ((spec.get("video_data") or {}).get("call_to_action") or {}).get("value") or {}
        link = cta.get("link")
    if not link:
        urls = (creative.get("asset_feed_spec") or {}).get("link_urls") or []
        link = urls[0].get("website_url") if urls else None
    return link


def creative_fields(creative: dict | None) -> dict:
    c = creative or {}
    spec = c.get("object_story_spec") or {}
    link_data = spec.get("link_data") or {}
    video = spec.get("video_data") or {}
    return {"creative_title": c.get("title") or link_data.get("name") or video.get("title"),
            "creative_body": c.get("body") or link_data.get("message") or video.get("message"),
            "image_url": c.get("image_url") or link_data.get("picture") or video.get("image_url"),
            "thumbnail_url": c.get("thumbnail_url"),
            "link_url": creative_link(c), "url_tags": c.get("url_tags")}


def _num(v, cast=int):
    try:
        return cast(v) if v not in (None, "") else cast(0)
    except (ValueError, InvalidOperation):
        return cast(0)


def fetch_all(graph: Graph, account_id: str, since: date, until: date) -> dict:
    act = f"act_{account_id}"
    return {
        "campaigns": graph.paginate(f"{act}/campaigns", {"fields": CAMPAIGN_FIELDS, "limit": 200}),
        "adsets": graph.paginate(f"{act}/adsets", {"fields": ADSET_FIELDS, "limit": 200}),
        "ads": graph.paginate(f"{act}/ads", {"fields": AD_FIELDS, "limit": 200}),
        "insights": graph.paginate(f"{act}/insights", {
            "level": "ad", "time_increment": 1, "fields": INSIGHT_FIELDS, "limit": 500,
            "time_range": json.dumps({"since": str(since), "until": str(until)})}),
    }


def write_structure(site: str, account_id: str, data: dict) -> None:
    with conn() as c, c.transaction():
        for r in data["campaigns"]:
            c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status,created_time,"
                      "updated_time,synced_at) VALUES (%s,%s,%s,%s,%s,%s,%s,now()) ON CONFLICT (site_id,id) DO UPDATE "
                      "SET account_id=EXCLUDED.account_id, name=EXCLUDED.name, effective_status=EXCLUDED.effective_status, "
                      "created_time=EXCLUDED.created_time, updated_time=EXCLUDED.updated_time, synced_at=now()",
                      (site, r["id"], account_id, r.get("name"), r.get("effective_status"),
                       r.get("created_time"), r.get("updated_time")))
        for r in data["adsets"]:
            c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name,effective_status,created_time,"
                      "updated_time,synced_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,now()) ON CONFLICT (site_id,id) DO UPDATE "
                      "SET account_id=EXCLUDED.account_id, campaign_id=EXCLUDED.campaign_id, name=EXCLUDED.name, "
                      "effective_status=EXCLUDED.effective_status, created_time=EXCLUDED.created_time, "
                      "updated_time=EXCLUDED.updated_time, synced_at=now()",
                      (site, r["id"], account_id, r.get("campaign_id"), r.get("name"), r.get("effective_status"),
                       r.get("created_time"), r.get("updated_time")))
        for r in data["ads"]:
            cf = creative_fields(r.get("creative"))
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name,effective_status,"
                      "created_time,updated_time,creative_title,creative_body,image_url,thumbnail_url,link_url,url_tags,"
                      "synced_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()) "
                      "ON CONFLICT (site_id,id) DO UPDATE SET account_id=EXCLUDED.account_id, "
                      "campaign_id=EXCLUDED.campaign_id, adset_id=EXCLUDED.adset_id, name=EXCLUDED.name, "
                      "effective_status=EXCLUDED.effective_status, created_time=EXCLUDED.created_time, "
                      "updated_time=EXCLUDED.updated_time, creative_title=EXCLUDED.creative_title, "
                      "creative_body=EXCLUDED.creative_body, image_url=EXCLUDED.image_url, "
                      "thumbnail_url=EXCLUDED.thumbnail_url, link_url=EXCLUDED.link_url, url_tags=EXCLUDED.url_tags, "
                      "synced_at=now()",
                      (site, r["id"], account_id, r.get("campaign_id"), r.get("adset_id"), r.get("name"),
                       r.get("effective_status"), r.get("created_time"), r.get("updated_time"),
                       cf["creative_title"], cf["creative_body"], cf["image_url"], cf["thumbnail_url"],
                       cf["link_url"], cf["url_tags"]))


def write_insights(site: str, account_id: str, rows: list[dict], since: date, until: date, currency: str | None) -> int:
    """Upsert the window. Days Meta no longer reports (spend revised to nothing) are removed for this account's
    ads inside the window only, in the same transaction."""
    keys = set()
    with conn() as c, c.transaction():
        for r in rows:
            if not r.get("ad_id") or not r.get("date_start"):
                continue
            keys.add((r["ad_id"], r["date_start"]))
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,clicks,inline_link_clicks,"
                      "currency,actions,action_values,synced_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,now()) "
                      "ON CONFLICT (site_id,ad_id,date) DO UPDATE SET spend=EXCLUDED.spend, "
                      "impressions=EXCLUDED.impressions, clicks=EXCLUDED.clicks, "
                      "inline_link_clicks=EXCLUDED.inline_link_clicks, currency=EXCLUDED.currency, "
                      "actions=EXCLUDED.actions, action_values=EXCLUDED.action_values, synced_at=now()",
                      (site, r["ad_id"], r["date_start"], _num(r.get("spend"), Decimal), _num(r.get("impressions")),
                       _num(r.get("clicks")), _num(r.get("inline_link_clicks")),
                       r.get("account_currency") or currency, json.dumps(r.get("actions") or []),
                       json.dumps(r.get("action_values") or [])))
        stale = c.execute("SELECT i.ad_id, i.date::text AS d FROM meta_insights_daily i JOIN meta_ads a "
                          "ON a.site_id=i.site_id AND a.id=i.ad_id WHERE i.site_id=%s AND a.account_id=%s "
                          "AND i.date BETWEEN %s AND %s", (site, account_id, since, until)).fetchall()
        for s in stale:
            if (s["ad_id"], s["d"]) not in keys:
                c.execute("DELETE FROM meta_insights_daily WHERE site_id=%s AND ad_id=%s AND date=%s",
                          (site, s["ad_id"], s["d"]))
    return len(keys)


def sync_site(site: str, now: datetime | None = None, on_locked=None) -> dict:
    """Run one sync. Returns a summary; raises SyncSkipped when nothing can run. Meta errors are recorded."""
    from .policy import is_sample
    row = store.get_connection(site)
    if is_sample(site) or (row and row["source"] == "sample"):
        raise SyncSkipped("sample")
    if not store.is_connected(row):
        raise SyncSkipped("not_connected")
    acct = store.selected_account(site)
    if not acct:
        raise SyncSkipped("no_account")
    with store.site_lock(site) as got:
        if not got:
            raise SyncSkipped("running")
        if on_locked:
            on_locked()
        try:
            token = store.get_token(site)
            has_rows = fetchone("SELECT 1 FROM meta_insights_daily i JOIN meta_ads a ON a.site_id=i.site_id "
                                "AND a.id=i.ad_id WHERE i.site_id=%(s)s AND a.account_id=%(a)s LIMIT 1",
                                {"s": site, "a": acct["id"]})
            first = row["last_sync_at"] is None or not has_rows
            since, until = insights_window(acct["timezone_name"], first, now)
            with Graph(token) as g:
                data = fetch_all(g, acct["id"], since, until)
            write_structure(site, acct["id"], data)
            n = write_insights(site, acct["id"], data["insights"], since, until, acct["currency"])
        except (MetaError, CryptoUnavailable) as e:
            msg = getattr(e, "message", None) or str(e)
            store.set_error(site, msg)
            log.warning("meta sync failed for site %s: %s", site, msg)
            return {"ok": False, "error": msg}
        except Exception:
            store.set_error(site, "Senkronizasyon beklenmeyen bir hatayla durdu. Önceki veriler korunuyor.")
            log.exception("meta sync crashed for site %s", site)
            return {"ok": False, "error": "unexpected"}
        store.set_error(site, None)
        return {"ok": True, "since": str(since), "until": str(until), "ads": len(data["ads"]), "insight_rows": n}


def start_background(site: str, wait_s: float = 2.0) -> threading.Thread:
    """Start a sync thread and wait briefly until it holds the lock, so an immediate status poll shows it running."""
    locked = threading.Event()

    def run():
        try:
            sync_site(site, on_locked=locked.set)
        except SyncSkipped:
            pass
        finally:
            locked.set()
    t = threading.Thread(target=run, name=f"meta-sync-{site}", daemon=True)
    t.start()
    locked.wait(wait_s)
    return t


def due_sites() -> list[str]:
    return [r["site_id"] for r in fetchall(
        "SELECT c.site_id FROM meta_connections c JOIN meta_ad_accounts a ON a.site_id=c.site_id AND a.is_selected "
        "JOIN sites s ON s.id=c.site_id WHERE NOT s.is_sample AND s.id <> 'demo' "
        "AND c.source <> 'sample' AND c.token_encrypted IS NOT NULL AND c.disconnected_at IS NULL")]
