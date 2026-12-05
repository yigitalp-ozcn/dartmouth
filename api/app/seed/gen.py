"""Deterministic (seed 42) generator for site 'demo' (Lina Studio). See contracts/sample-scenario.md."""
import json
import random
import time
from datetime import datetime, timedelta, timezone

from ..db import conn, init_schema
from .layout import click_position

SITE = "demo"
UTC = timezone.utc
AD1, AD2, AD3, AD4, AD5 = (f"12021000000000000{i}" for i in range(1, 6))
URL_TAGS = ("utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}&ad_id={{ad.id}}"
            "&adset_id={{adset.id}}&campaign_id={{campaign.id}}")
CAMPAIGN = ("23850000000000001", "Kış 2026")
PRICE = {"/products/kaban": 89.90, "/products/triko": 49.90}

ADS = [
    dict(id=AD1, name="Kış kabanı — video (Reels)", adset=("23851000000000001", "Kış kabanı — Reels"), status="ACTIVE",
         dest="/products/kaban", tags=URL_TAGS, title="Kışın tek ihtiyacı olan kaban", body="Sıcacık, şık, hemen keşfet."),
    dict(id=AD2, name="Kış kabanı — carousel", adset=("23851000000000002", "Kış kabanı — Carousel"), status="ACTIVE",
         dest="/products/kaban", tags=URL_TAGS, title="Kış kabanı koleksiyonu", body="Üç renk, tek kaban."),
    dict(id=AD3, name="Triko — tek görsel", adset=("23851000000000003", "Triko"), status="ACTIVE",
         dest="/products/triko", tags=URL_TAGS, title="Triko kazakta %30 indirim", body="Sınırlı süre, kaçırma."),
    dict(id=AD4, name="Retargeting — sepette kalanlar", adset=("23851000000000004", "Retargeting"), status="ACTIVE",
         dest="/products/kaban", tags=URL_TAGS, title="Sepetinde unuttukların var", body="Tamamla, kargo bizden."),
    dict(id=AD5, name="Eski kampanya — yaz", adset=("23851000000000005", "Yaz"), status="PAUSED",
         dest="/", tags="utm_source=facebook&utm_medium=paid_social&utm_campaign=yaz", title="Yaz koleksiyonu",
         body="Yaz bitmeden."),
]

# behaviour profiles. chart = P(size chart opens | engaged product view); atc_* = P(add to cart)
BASE = dict(bounce=0.14, chart={"mobile": 0.5, "desktop": 0.4}, atc_chart=0.36,
            atc_nochart={"mobile": 0.13, "desktop": 0.3}, co=0.45, co_d=0.8, pu_d=0.5, pu=0.35, nav_p=0.5, news=0.0, rage=0.0,
            landing=[("/products/kaban", 1)], mobile=0.7, tablet=0.03)
PROFILES = {
    "ad1": dict(BASE, ad=AD1, cur=128, prev=60, mobile=0.88, factor=1.25, cpc=0.25, chart={"mobile": 0.83, "desktop": 0.35},
                rage=0.5, atc_chart=0.12, atc_nochart={"mobile": 0.12, "desktop": 0.3}, mob_co=0.45, mob_pu=0.30,
                bounce=0.14),
    "ad2": dict(BASE, ad=AD2, cur=37, prev=35, mobile=0.70, factor=1.18, cpc=0.55, bounce=0.12,
                chart={"mobile": 0.5, "desktop": 0.45}, atc_chart=0.38, atc_nochart={"mobile": 0.17, "desktop": 0.2}),
    "ad3": dict(BASE, ad=AD3, cur=27, prev=26, mobile=0.75, factor=1.2, cpc=0.45, bounce=0.42,
                landing=[("/products/triko", 1)], chart={"mobile": 0.3, "desktop": 0.3}, atc_chart=0.3,
                atc_nochart={"mobile": 0.16, "desktop": 0.22}),
    "ad4": dict(BASE, ad=AD4, cur=11, prev=11, mobile=0.65, factor=1.15, cpc=0.60, bounce=0.1,
                chart={"mobile": 0.25, "desktop": 0.25}, atc_chart=0.3, atc_nochart={"mobile": 0.25, "desktop": 0.28},
                co=0.65, pu=0.5, pu_d=0.55),
    "organic": dict(BASE, ad=None, cur=24, prev=23, mobile=0.55, source="google", bounce=0.28, news=0.07, nav_p=0.45,
                    landing=[("/", 40), ("/blog/kis-kombinleri", 33), ("/products/kaban", 17), ("/products/triko", 10)],
                    atc_nochart={"mobile": 0.1, "desktop": 0.16}, atc_chart=0.3, co=0.5),
    "direct": dict(BASE, ad=None, cur=8, prev=8, mobile=0.45, source="direct", bounce=0.15, news=0.05, nav_p=0.6,
                   landing=[("/", 55), ("/products/kaban", 30), ("/products/triko", 15)],
                   atc_nochart={"mobile": 0.2, "desktop": 0.3}, atc_chart=0.4, co=0.55, pu=0.5),
    "insta": dict(BASE, ad=None, cur=6, prev=6, mobile=0.9, source="organic_social", bounce=0.25, news=0.04,
                  landing=[("/", 60), ("/products/kaban", 25), ("/products/triko", 15)],
                  atc_nochart={"mobile": 0.1, "desktop": 0.12}, atc_chart=0.25),
}

# element -> (selector, text)
ELEMENTS = {
    "gallery": ("div.gallery img", ""), "title": ("h1.product-title", ""), "price": ("span.price", ""),
    "size_selector": ("select#size", "Beden"), "size_chart_link": ("a.size-chart-link", "Beden tablosu"),
    "add_to_cart": ("button#add-to-cart", "Sepete ekle"), "description": ("div.description", ""),
    "nav_cart": ("a.cart-link", "Sepet"), "checkout_btn": ("button#checkout", "Ödemeye geç"),
    "pay_btn": ("button#pay", "Ödemeyi tamamla"), "hero_cta": ("a.hero-cta", "Koleksiyonu keşfet"),
    "product_card": ("a.product-card", "Ürüne git"), "newsletter_input": ("input#newsletter-email", ""),
    "newsletter_btn": ("button#newsletter-submit", "Abone ol"),
}
TITLES = {"/": "Lina Studio", "/products/kaban": "Kış Kabanı", "/products/triko": "Triko Kazak", "/cart": "Sepet",
          "/checkout": "Ödeme", "/thanks": "Teşekkürler", "/blog/kis-kombinleri": "Kış kombinleri"}
HOUR_W = [1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 7, 8, 8, 7, 7, 7, 8, 9, 10, 11, 11, 8, 4]


def wchoice(rng, pairs):
    tot = sum(w for _, w in pairs)
    r = rng.uniform(0, tot)
    for v, w in pairs:
        r -= w
        if r <= 0:
            return v
    return pairs[-1][0]


# ---------------- one session ----------------
def sim(rng, P, device, browser, os_):
    """Returns (events[{t,type,path,...}], flags). t = seconds since session start."""
    lay = "desktop" if device == "desktop" else "mobile"
    evs: list[dict] = []
    st = {"t": 0.0, "rage": False, "err": False}

    def add(typ, path, dt=None, **kw):
        st["t"] += rng.uniform(0.8, 3.0) if dt is None else dt
        evs.append({"t": st["t"], "type": typ, "path": path, **kw})

    def click(path, el, dt=None):
        x, y, w, h = click_position(path, el, lay, rng)
        sel, text = ELEMENTS[el]
        add("click", path, dt, selector=sel, text=text, x=x, y=y, page_w=w, page_h=h)

    def scroll(path, pct, dt=None):
        add("scroll", path, dt, scroll_pct=pct)

    def pageview(path, dt=None):
        add("page_view", path, dt, title=TITLES.get(path, path))

    def newsletter(path):
        click(path, "newsletter_input", rng.uniform(2, 6))
        add("form_start", path, 0.3, props={"form_id": "newsletter"})
        if rng.random() < 0.6:
            click(path, "newsletter_btn", rng.uniform(4, 9))
            add("form_submit", path, 0.3, props={"form_id": "newsletter"})
        else:
            add("form_abandon", path, rng.uniform(3, 8), props={"form_id": "newsletter"})

    land = wchoice(rng, P["landing"])
    path = land
    pageview(path, 0.0)
    if land == "/" or land.startswith("/blog"):
        scroll(path, 25, rng.uniform(2, 5))
        if rng.random() < P["news"]:
            scroll(path, 75, rng.uniform(3, 8))
            newsletter(path)
        if rng.random() < P["nav_p"]:
            click(path, "hero_cta" if land == "/" else "product_card", rng.uniform(2, 8))
            path = "/products/kaban" if rng.random() < 0.65 else "/products/triko"
            pageview(path, 0.5)
        else:
            if st["t"] < 25:
                scroll(path, 100, 25 - st["t"] + rng.uniform(0, 20))
            return evs, st
    if path.startswith("/products/"):
        add("view_item", path, rng.uniform(0.3, 1.0), props={"item": path.rsplit("/", 1)[1], "value": PRICE[path]})
        if rng.random() < P["bounce"]:
            if rng.random() < 0.6:
                scroll(path, 25, rng.uniform(2, 5))
            st["t"] = min(st["t"], 12.5)
            return evs, st
        scroll(path, 25, rng.uniform(2, 5))
        if rng.random() < 0.5:
            click(path, "gallery", rng.uniform(1, 4))
        scroll(path, 50, rng.uniform(2, 6))
        atc = False
        if rng.random() < P["chart"][lay]:
            click(path, "size_chart_link", rng.uniform(1, 4))
            add("size_chart_open", path, 0.3, props={"item": path.rsplit("/", 1)[1]})
            if P["rage"] and device == "mobile" and rng.random() < P["rage"]:
                # overlay covers the sticky button: user hammers the same spot, then leaves
                x, y, w, h = click_position(path, "add_to_cart", "mobile", rng)
                n = rng.randint(3, 5)
                for i in range(n):
                    sel, text = ELEMENTS["add_to_cart"]
                    add("click", path, 0.9 if i == 0 else rng.uniform(0.2, 0.45), selector=sel, text=text,
                        x=x + rng.randint(-3, 3), y=y + rng.randint(-3, 3), page_w=w, page_h=h)
                add("rage_click", path, 0.1, selector="button#add-to-cart", text="Sepete ekle", x=x, y=y,
                    page_w=w, page_h=h, props={"count": n})
                st["rage"] = True
                scroll(path, 100, rng.uniform(3, 8))
                return evs, st
            atc = rng.random() < P["atc_chart"]
        else:
            atc = rng.random() < P["atc_nochart"][lay]
        if not atc:
            scroll(path, rng.choice([75, 100]), rng.uniform(4, 25))
            if st["t"] < 20:
                scroll(path, 100, 20 - st["t"] + rng.uniform(0, 15))
            return evs, st
        click(path, "add_to_cart", rng.uniform(2, 8))
        add("add_to_cart", path, 0.2, props={"value": PRICE[path], "item": path.rsplit("/", 1)[1]})
    else:
        return evs, st
    co = P.get("mob_co", P["co"]) if device == "mobile" else P["co_d"]
    pu = P.get("mob_pu", P["pu"]) if device == "mobile" else P["pu_d"]
    if rng.random() >= co:
        scroll(path, 100, rng.uniform(5, 30))
        return evs, st
    click(path, "nav_cart", rng.uniform(2, 6))
    pageview("/cart", 0.4)
    click("/cart", "checkout_btn", rng.uniform(3, 10))
    add("begin_checkout", "/cart", 0.2, props={"value": PRICE[land if land in PRICE else "/products/kaban"]})
    pageview("/checkout", 0.5)
    add("add_payment_info", "/checkout", rng.uniform(8, 25))
    if device == "desktop" and browser == "Safari" and rng.random() < 0.75:
        add("js_error", "/checkout", rng.uniform(0.5, 3),
            props={"message": "TypeError: Cannot read properties of undefined (reading 'validate')",
                   "file": "/static/checkout.js", "line": 218})
        st["err"] = True
        pu = 0.03
    if rng.random() < pu:
        click("/checkout", "pay_btn", rng.uniform(4, 12))
        add("purchase", "/checkout", 0.3, props={"value": PRICE[path], "currency": "USD",
                                                 "item": path.rsplit("/", 1)[1]})
        pageview("/thanks", 0.6)
    else:
        scroll("/checkout", 100, rng.uniform(5, 20))
    return evs, st


# ---------------- device / browser ----------------
def pick_device(rng, P):
    r = rng.random()
    if r < P["mobile"]:
        return "mobile"
    if r < P["mobile"] + P["tablet"]:
        return "tablet"
    return "desktop"


def pick_client(rng, P, device):
    """-> browser, os, screen_w, in_app"""
    if device == "mobile":
        if P.get("ad"):
            b = wchoice(rng, [("Instagram", 50), ("Facebook", 15), ("Safari", 20), ("Chrome", 15)])
        else:
            b = wchoice(rng, [("Safari", 40), ("Chrome", 45), ("Instagram", 15 if P.get("source") == "organic_social" else 0)])
        if b == "Chrome":
            os_ = "Android"
        elif b == "Safari":
            os_ = "iOS"
        else:
            os_ = "iOS" if rng.random() < 0.6 else "Android"
        return b, os_, rng.choice([390, 393, 412, 375, 360]), b in ("Instagram", "Facebook")
    if device == "tablet":
        return "Safari", "iOS", 820, False
    b = wchoice(rng, [("Chrome", 40), ("Safari", 45), ("Firefox", 8), ("Edge", 7)])
    os_ = "macOS" if b == "Safari" else ("Windows" if b == "Edge" else rng.choice(["Windows", "macOS"]))
    return b, os_, rng.choice([1440, 1536, 1920, 1280]), False


# ---------------- run ----------------
def run(verbose: bool = True) -> dict:
    t_start = time.time()
    rng = random.Random(42)
    init_schema()
    now = datetime.now(UTC)
    today = now.date()
    days = [today - timedelta(days=27 - i) for i in range(28)]  # prev 14 + current 14

    # 1) plan sessions per stream/day
    plan = []  # (start_dt, key)
    for key, P in PROFILES.items():
        for d in days:
            cur = d > today - timedelta(days=14)
            base = P["cur"] if cur else P["prev"] * (1.0 if key == "ad1" else 1.3)
            wk = 1.18 if d.weekday() >= 5 else 1.0
            n = max(0, round(base * wk * rng.gauss(1.0, 0.08)))
            for _ in range(n):
                h = wchoice(rng, list(enumerate(HOUR_W)))
                sec = h * 3600 + rng.uniform(0, 3600)
                if d == today:
                    sec = rng.uniform(0, max(60, (now - datetime(d.year, d.month, d.day, tzinfo=UTC)).total_seconds() - 600))
                plan.append((datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(seconds=sec), key))
    plan.sort(key=lambda x: (x[0], x[1]))

    # 2) simulate
    visitors: dict[str, dict] = {}
    pool: dict[str, list[str]] = {"mobile": [], "tablet": [], "desktop": []}
    sessions, events = [], []
    per_ad_day: dict[tuple, dict] = {}
    for i, (start, key) in enumerate(plan):
        P = PROFILES[key]
        device = pick_device(rng, P)
        reuse = rng.random() < (0.35 if key == "ad4" else 0.10)
        if reuse and pool[device]:
            vid = rng.choice(pool[device])
            v = visitors[vid]
            browser, os_, screen_w, in_app = v["browser"], v["os"], v["screen_w"], v["in_app"]
        else:
            browser, os_, screen_w, in_app = pick_client(rng, P, device)
            vid = f"v-{rng.getrandbits(64):016x}"
            visitors[vid] = dict(first_seen=start, first_ad=P.get("ad"), first_source=None, browser=browser, os=os_,
                                 screen_w=screen_w, in_app=in_app)
            pool[device].append(vid)
        evs, st = sim(rng, P, device, browser, os_)
        sid = f"s-{rng.getrandbits(64):016x}"
        ad = P.get("ad")
        if ad:
            source, medium, ref = "meta", "paid_social", rng.choice(["https://l.instagram.com/", "https://m.facebook.com/"])
        else:
            source = P["source"]
            medium = {"google": "organic", "direct": None, "organic_social": "social"}[source]
            ref = {"google": "https://www.google.com/", "direct": "", "organic_social": "https://l.instagram.com/"}[source]
        landing = evs[0]["path"]
        qs = (f"?utm_source=facebook&utm_medium=paid_social&utm_campaign=K%C4%B1%C5%9F+2026&ad_id={ad}"
              f"&adset_id={next(a['adset'][0] for a in ADS if a['id'] == ad)}&campaign_id={CAMPAIGN[0]}"
              if ad else "")
        end = start + timedelta(seconds=evs[-1]["t"])
        if visitors[vid]["first_source"] is None:
            visitors[vid]["first_source"] = source
        adset = next((a["adset"][0] for a in ADS if a["id"] == ad), None)
        sessions.append((sid, SITE, vid, start, end, f"https://lina-studio.example{landing}{qs}", landing, ref, ad,
                         adset, CAMPAIGN[0] if ad else None, "facebook" if ad else (source if source != "direct" else None),
                         medium, "Kış 2026" if ad else None, f"IwAR{rng.getrandbits(40):x}" if ad else None, source, device,
                         browser, os_, screen_w, in_app, sum(1 for e in evs if e["type"] == "page_view"), len(evs),
                         st["rage"], st["err"], False, True))
        for e in evs:
            props = dict(e.get("props") or {})
            events.append((SITE, sid, vid, start + timedelta(seconds=e["t"]), e["type"], e["path"], e.get("title"),
                           ad, device, e.get("selector"), e.get("text"), e.get("x"), e.get("y"), e.get("page_w"),
                           e.get("page_h"), e.get("scroll_pct"), json.dumps(props)))
        if ad:
            k = (ad, start.date())
            c = per_ad_day.setdefault(k, {"n": 0, "mobile": 0, "pur": 0})
            c["n"] += 1
            c["mobile"] += device == "mobile"
            c["pur"] += any(e["type"] == "purchase" for e in evs)

    # 3) insights
    insights = []
    for a in ADS:
        key = next((k for k, P in PROFILES.items() if P.get("ad") == a["id"]), None)
        if not key:
            continue
        P = PROFILES[key]
        for d in days:
            c = per_ad_day.get((a["id"], d))
            if not c:
                continue
            clicks = round(c["n"] * (P["factor"] + rng.uniform(-0.02, 0.02) if a["id"] == AD1 else rng.uniform(1.15, 1.25)))
            spend = round(clicks * P["cpc"] * rng.uniform(0.96, 1.04), 2)
            imps = round(clicks / rng.uniform(0.009, 0.014))
            share = c["mobile"] / c["n"]
            insights.append((a["id"], d, spend, imps, clicks, round(c["pur"] * rng.uniform(1.0, 1.6)),
                             json.dumps({"mobile": round(share, 2), "desktop": round(1 - share, 2)})))

    # 4) write
    with conn() as c:
        with c.transaction():
            c.execute("DELETE FROM sites WHERE id=%s", (SITE,))
            c.execute("INSERT INTO sites (id,name,domain,is_sample,meta_account_id) VALUES (%s,%s,%s,true,'act_demo')",
                      (SITE, "Lina Studio", "lina-studio.example"))
            for g in [(1, "Satın alma", "event", "purchase", True, 1), (2, "Sepete ekleme", "event", "add_to_cart", False, 2),
                      (3, "Bülten kaydı", "event", "form_submit", False, 3)]:
                c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort) VALUES (%s,%s,%s,%s,%s,%s)",
                          (SITE, *g[1:]))
            for idx, key, nm, kind, match in [(0, "landing", "İniş", "session", None), (1, "product", "Ürün", "event", "view_item"),
                                              (2, "cart", "Sepet", "event", "add_to_cart"),
                                              (3, "checkout", "Ödeme", "event", "begin_checkout"),
                                              (4, "purchase", "Satın alma", "event", "purchase")]:
                c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES (%s,%s,%s,%s,%s,%s)",
                          (SITE, idx, key, nm, kind, match))
            for n, a in enumerate(ADS, 1):
                c.execute("INSERT INTO ads (id,site_id,campaign_id,campaign_name,adset_id,adset_name,name,status,"
                          "creative_title,creative_body,image_url,destination_url,url_tags) "
                          "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                          (a["id"], SITE, CAMPAIGN[0], CAMPAIGN[1], a["adset"][0], a["adset"][1], a["name"], a["status"],
                           a["title"], a["body"], f"/store/img/ad{n}.jpg", f"https://lina-studio.example{a['dest']}", a["tags"]))
            c.cursor().executemany("INSERT INTO ad_insights (ad_id,date,spend,impressions,link_clicks,purchases,device_split) "
                                   "VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)", insights)
            with c.cursor().copy("COPY visitors (id,site_id,first_seen,first_ad_id,first_source) FROM STDIN") as cp:
                for vid, v in visitors.items():
                    cp.write_row((vid, SITE, v["first_seen"], v["first_ad"], v["first_source"]))
            cols = ("id,site_id,visitor_id,started_at,ended_at,landing_url,landing_path,referrer,ad_id,adset_id,campaign_id,"
                    "utm_source,utm_medium,utm_campaign,fbclid,source,device,browser,os,screen_w,in_app_browser,page_count,"
                    "event_count,has_rage_click,has_error,has_recording,is_synthetic")
            with c.cursor().copy(f"COPY sessions ({cols}) FROM STDIN") as cp:
                for r in sessions:
                    cp.write_row(r)
            with c.cursor().copy("COPY events (site_id,session_id,visitor_id,ts,type,path,title,ad_id,device,selector,"
                                 "text,x,y,page_w,page_h,scroll_pct,props) FROM STDIN") as cp:
                for r in events:
                    cp.write_row(r)
    if verbose:
        print(f"seeded {len(sessions)} sessions, {len(events)} events, {len(visitors)} visitors "
              f"in {time.time() - t_start:.1f}s")
    from .findings import create_findings
    ids = create_findings(verbose)
    return {"sessions": len(sessions), "events": len(events), "findings": ids, "seconds": time.time() - t_start}
