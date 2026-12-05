"""Sample Meta account for the demo site. Never talks to Meta: rows are derived from the seeded sessions.

Link clicks = sessions / arrival rate, spend = link clicks x cost per click, impressions = link clicks / CTR,
all per ad per account-local day (Europe/Istanbul), so cost per session lands in a believable range.

`actions` also carries the conversions Meta would report, derived from our goal sessions on the same day with a
per-ad multiplier (contracts/sample-scenario.md, "Measurement audit"): the returning-shoppers ad double counts
purchases, the knitwear ad's Pixel misses half of them, everything else is about 1x.
"""
import json
import random
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from ..db import conn
from .gen import AD1, AD2, AD3, AD4, ADSET_IDS, CAMPAIGN_ID, SITE

ACCOUNT_ID = "100000000000001"
TZ = "Europe/Istanbul"
CREATED = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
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


def seed_meta(verbose: bool = True, *, connection=None) -> int:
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
        tz, buckets, goals = ZoneInfo(TZ), Counter(), Counter()
        for s in c.execute("SELECT s.ad_id, s.started_at, ARRAY(SELECT DISTINCT e.type FROM events e "
                           "WHERE e.session_id=s.id AND e.type = ANY(%s)) AS hit FROM sessions s "
                            "WHERE s.site_id=%s AND s.is_synthetic AND s.ad_id = ANY(%s)", (list(EVENT_ACTIONS), SITE, list(ADS))):
            key = (s["ad_id"], s["started_at"].astimezone(tz).date())
            buckets[key] += 1
            for ev in s["hit"]:
                goals[(*key, ev)] += 1
        counts = [{"ad_id": a, "d": d, "n": n} for (a, d), n in sorted(buckets.items())]
        # Cumulative rounding per (ad, event): daily values wobble, the period total keeps the multiplier.
        exact, sent = Counter(), Counter()
        for r in counts:
            *_x, arrival, cpc, ctr = ADS[r["ad_id"]]
            clicks = max(r["n"], round(r["n"] / (arrival * rng.uniform(0.95, 1.05))))
            spend = round(clicks * cpc * rng.uniform(0.9, 1.1), 2)
            impressions = round(clicks / (ctr * rng.uniform(0.9, 1.1)))
            all_clicks = round(clicks * rng.uniform(1.3, 1.6))
            actions = [{"action_type": "link_click", "value": str(clicks)},
                       {"action_type": "landing_page_view", "value": str(r["n"])}]
            for ev, types in EVENT_ACTIONS.items():
                k = (r["ad_id"], ev)
                exact[k] += goals[(r["ad_id"], r["d"], ev)] * MULTIPLIER.get(k, 1.0) * rng.uniform(0.9, 1.1)
                n = max(0, round(exact[k]) - sent[k])
                sent[k] += n
                if n:
                    actions += [{"action_type": t, "value": str(n)} for t in types]
            c.execute("INSERT INTO meta_insights_daily (site_id,ad_id,date,spend,impressions,clicks,inline_link_clicks,"
                      "currency,actions,action_values) VALUES (%s,%s,%s,%s,%s,%s,%s,'TRY',%s::jsonb,'[]'::jsonb)",
                      (SITE, r["ad_id"], r["d"], spend, impressions, all_clicks, clicks, json.dumps(actions)))
    if verbose:
        print(f"seeded sample Meta account: {len(ADS)} ads, {len(counts)} insight rows")
    return len(counts)
