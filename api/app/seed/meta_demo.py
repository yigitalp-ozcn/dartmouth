"""Sample Meta account for the demo site. Never talks to Meta: rows are derived from the seeded sessions.

Link clicks = sessions / arrival rate, spend = link clicks x cost per click, impressions = link clicks / CTR,
all per ad per account-local day (Europe/Istanbul), so cost per session lands in a believable range.

`actions` also carries the conversions Meta would report, derived from our goal sessions on the same day with a
per-ad multiplier (contracts/sample-scenario.md, "Measurement audit"): the returning-shoppers ad double counts
purchases, the knitwear ad's Pixel misses half of them, everything else is about 1x.

The 90-day history ("90-day history") has its own random stream and running totals, so the last 28 days keep their
numbers; there the multipliers start on their story day and the video ad's click-through rate falls (ad fatigue).
"""
import json
import random
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..db import conn
from .gen import (AD1, AD2, AD3, AD4, AD4_DOUBLE_FROM, ADSET_IDS, CAMPAIGN_ID, HIST_PREFIX, HISTORY_DAYS, SITE,
                  TRIKO_PIXEL_FROM)

ACCOUNT_ID = "100000000000001"
TZ = "Europe/Istanbul"
CREATED_BEFORE = timedelta(days=95)   # the campaign exists a little before the 90-day history starts
HIST_RNG_SEED = 2027
# history: the video ad's CTR falls from FATIGUE_CTR[0] (89 days ago) to its current CTR (28 days ago), CPC rises
FATIGUE_CTR, FATIGUE_CPC = 0.017, 2.8
UTM = "utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}"

# our goal event -> Meta action types written for it (omni_purchase repeats the Pixel purchase: same sales)
EVENT_ACTIONS = {"purchase": ("offsite_conversion.fb_pixel_purchase", "omni_purchase"),
                 "add_to_cart": ("offsite_conversion.fb_pixel_add_to_cart",),
                 "form_submit": ("lead",)}
# (ad, event) -> multiplier on our goal sessions; default 1.0
MULTIPLIER = {(AD4, "purchase"): 2.0, (AD3, "purchase"): 0.5}

# ad_id: (ad name, ad set name, thumbnail, title, body, url_tags, arrival rate, cost per click TRY, CTR)
ADS = {
    AD1: ("Kış kabanı — video", "Kaban — mobil", "/store/img/ad1.svg", "Kış kabanı yeni sezon",
          "Soğuğa hazır mısın? Yün karışımlı kaban şimdi %20 indirimde.", UTM + "&ad_id={{ad.id}}", 0.82, 3.4, 0.011),
    AD2: ("Kış kabanı — carousel", "Kaban — geniş kitle", "/store/img/ad2.svg", "Kabanı her açıdan gör",
          "Beş renk, beş beden. Ücretsiz kargo ve 30 gün iade.", UTM + "&ad_id={{ad.id}}", 0.88, 4.1, 0.014),
    AD3: ("Triko — görsel", "Triko — ilgi alanı", "/store/img/ad3.svg", "Yumuşacık triko",
          "Kışın en rahat parçası. İkinciye %30 indirim.", UTM, 0.79, 2.7, 0.009),  # no ad_id: link check = partial
    AD4: ("Geri dönen müşteriler — katalog", "Yeniden pazarlama", "/store/img/ad4.svg", "Sepetinde unuttukların",
          "Beğendiğin ürünler hâlâ seni bekliyor.", UTM + "&ad_id={{ad.id}}", 0.9, 5.2, 0.021),
}


def _history_terms(ad: str, off: int, cpc: float, ctr: float) -> tuple[float, float]:
    """(cost per click, CTR) of a history day `off` days before the run date: the video ad tires over the weeks."""
    if ad != AD1:
        return cpc, ctr
    k = max(0.0, min(1.0, (off - 28) / (HISTORY_DAYS - 1)))   # 1 = oldest day, 0 = the window's edge
    return cpc + (FATIGUE_CPC - cpc) * k, ctr + (FATIGUE_CTR - ctr) * k


def _multiplier(ad: str, ev: str, off: int | None) -> float:
    m = MULTIPLIER.get((ad, ev), 1.0)
    if off is None:
        return m
    if (ad, ev) == (AD4, "purchase") and off > AD4_DOUBLE_FROM:
        return 1.0
    if (ad, ev) == (AD3, "purchase") and off > TRIKO_PIXEL_FROM:
        return 1.0
    return m


def seed_meta(verbose: bool = True, *, connection=None, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    CREATED = now - CREATED_BEFORE
    rng = random.Random(2026)
    with (nullcontext(connection) if connection is not None else conn()) as c, c.transaction():
        c.execute("DELETE FROM meta_connections WHERE site_id=%s", (SITE,))
        for t in ("meta_insights_daily", "meta_ads", "meta_adsets", "meta_campaigns", "meta_ad_accounts"):
            c.execute(f"DELETE FROM {t} WHERE site_id=%s", (SITE,))
        c.execute("INSERT INTO meta_connections (site_id,meta_user_id,source,permissions,last_sync_at) "
                  "VALUES (%s,'sample','sample',%s::jsonb,now())",
                  (SITE, json.dumps([{"permission": "ads_read", "status": "granted"}])))
        c.execute("INSERT INTO meta_ad_accounts (site_id,id,name,currency,timezone_name,account_status,is_selected) "
                  "VALUES (%s,%s,'Lina Studio Reklam Hesabı','TRY',%s,1,true)", (SITE, ACCOUNT_ID, TZ))
        c.execute("INSERT INTO meta_campaigns (site_id,id,account_id,name,effective_status,created_time,updated_time) "
                  "VALUES (%s,%s,%s,'Kış 2026','ACTIVE',%s,%s)", (SITE, CAMPAIGN_ID, ACCOUNT_ID, CREATED, CREATED))
        for ad, (name, set_name, thumb, title, body, tags, *_rest) in ADS.items():
            c.execute("INSERT INTO meta_adsets (site_id,id,account_id,campaign_id,name,effective_status,created_time,"
                      "updated_time) VALUES (%s,%s,%s,%s,%s,'ACTIVE',%s,%s)",
                      (SITE, ADSET_IDS[ad], ACCOUNT_ID, CAMPAIGN_ID, set_name, CREATED, CREATED))
            c.execute("INSERT INTO meta_ads (site_id,id,account_id,campaign_id,adset_id,name,effective_status,"
                      "created_time,updated_time,creative_title,creative_body,image_url,thumbnail_url,link_url,url_tags) "
                      "VALUES (%s,%s,%s,%s,%s,%s,'ACTIVE',%s,%s,%s,%s,%s,%s,%s,%s)",
                      (SITE, ad, ACCOUNT_ID, CAMPAIGN_ID, ADSET_IDS[ad], name, CREATED, CREATED, title, body, thumb,
                       thumb, "https://lina-studio.example/products/" + ("triko/" if ad == AD3 else "kaban/"), tags))
        # Bucket by account-local day in Python (the database may not ship a timezone database).
        tz, buckets, goals, hist = ZoneInfo(TZ), Counter(), Counter(), set()
        for s in c.execute("SELECT s.ad_id, s.started_at, s.id LIKE %s AS hist, ARRAY(SELECT DISTINCT e.type FROM events e "
                           "WHERE e.session_id=s.id AND e.type = ANY(%s)) AS hit FROM sessions s "
                            "WHERE s.site_id=%s AND s.is_synthetic AND s.ad_id = ANY(%s)",
                           (HIST_PREFIX + "%", list(EVENT_ACTIONS), SITE, list(ADS))):
            key = (s["ad_id"], s["started_at"].astimezone(tz).date())
            buckets[key] += 1
            if s["hist"]:
                hist.add(key)      # the generator keeps history sessions off the window's Istanbul-local days
            for ev in s["hit"]:
                goals[(*key, ev)] += 1
        today = now.astimezone(tz).date()
        counts = [{"ad_id": a, "d": d, "n": n, "off": None} for (a, d), n in sorted(buckets.items()) if (a, d) not in hist]
        counts += [{"ad_id": a, "d": d, "n": n, "off": (today - d).days, "hist": True}
                   for (a, d), n in sorted(buckets.items()) if (a, d) in hist]
        # Cumulative rounding per (ad, event): daily values wobble, the period total keeps the multiplier. The history
        # has its own random stream and running totals, so the last 28 days keep their numbers.
        exact, sent = Counter(), Counter()
        hrng, hexact, hsent = random.Random(HIST_RNG_SEED), Counter(), Counter()
        for r in counts:
            *_x, arrival, cpc, ctr = ADS[r["ad_id"]]
            rng_, exact_, sent_ = (hrng, hexact, hsent) if r.get("hist") else (rng, exact, sent)
            if r.get("hist"):
                cpc, ctr = _history_terms(r["ad_id"], r["off"], cpc, ctr)
            clicks = max(r["n"], round(r["n"] / (arrival * rng_.uniform(0.95, 1.05))))
            spend = round(clicks * cpc * rng_.uniform(0.9, 1.1), 2)
            impressions = round(clicks / (ctr * rng_.uniform(0.9, 1.1)))
            all_clicks = round(clicks * rng_.uniform(1.3, 1.6))
            actions = [{"action_type": "link_click", "value": str(clicks)},
                       {"action_type": "landing_page_view", "value": str(r["n"])}]
            for ev, types in EVENT_ACTIONS.items():
                k = (r["ad_id"], ev)
                exact_[k] += goals[(r["ad_id"], r["d"], ev)] * _multiplier(*k, r["off"]) * rng_.uniform(0.9, 1.1)
                n = max(0, round(exact_[k]) - sent_[k])
                sent_[k] += n
                if n:
                    actions += [{"action_type": t, "value": str(n)} for t in types]
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,clicks,inline_link_clicks,"
                      "currency,actions,action_values) VALUES (%s,%s,%s,%s,%s,%s,%s,'TRY',%s::jsonb,'[]'::jsonb)",
                      (SITE, r["ad_id"], r["d"], spend, impressions, all_clicks, clicks, json.dumps(actions)))
    if verbose:
        print(f"seeded sample Meta account: {len(ADS)} ads, {len(counts)} insight rows")
    return len(counts)
