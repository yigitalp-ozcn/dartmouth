"""Deterministic (seed 42) generator for site 'demo' (Lina Studio). See contracts/sample-scenario.md."""
import json
import random
import time
from datetime import datetime, timedelta, timezone

from urllib.parse import urlencode

from ..db import conn, init_schema
from ..query.insights import default_meta_action_type
from .layout import click_position

SITE = "demo"
UTC = timezone.utc
AD1, AD2, AD3, AD4 = (f"12021000000000000{i}" for i in range(1, 5))
ADSET_IDS = {ad: f"2385100000000000{i}" for i, ad in enumerate((AD1, AD2, AD3, AD4), 1)}
CAMPAIGN_ID = "23850000000000001"
CAMPAIGN_NAME = "Kış 2026"
PRICE = {"/products/kaban": 2890, "/products/triko": 1590}

# behaviour profiles. chart = P(size chart opens | engaged product view); atc_* = P(add to cart)
BASE = dict(bounce=0.14, chart={"mobile": 0.5, "desktop": 0.4}, atc_chart=0.36,
            atc_nochart={"mobile": 0.13, "desktop": 0.3}, co=0.45, co_d=0.8, pu_d=0.5, pu=0.35, nav_p=0.5, news=0.0, rage=0.0,
            landing=[("/products/kaban", 1)], mobile=0.7, tablet=0.03)
PROFILES = {
    "ad1": dict(BASE, ad=AD1, cur=128, prev=60, mobile=0.88, chart={"mobile": 0.83, "desktop": 0.35},
                rage=0.5, atc_chart=0.12, atc_nochart={"mobile": 0.12, "desktop": 0.3}, mob_co=0.45, mob_pu=0.30,
                bounce=0.14),
    "ad2": dict(BASE, ad=AD2, cur=37, prev=35, mobile=0.70, bounce=0.12, co=0.6, pu=0.6, pu_d=0.65,
                chart={"mobile": 0.5, "desktop": 0.45}, atc_chart=0.38, atc_nochart={"mobile": 0.17, "desktop": 0.2}),
    "ad3": dict(BASE, ad=AD3, cur=50, prev=48, mobile=0.75, bounce=0.42,
                landing=[("/products/triko", 1)], chart={"mobile": 0.3, "desktop": 0.3}, atc_chart=0.3,
                atc_nochart={"mobile": 0.16, "desktop": 0.22}),
    "ad4": dict(BASE, ad=AD4, cur=11, prev=11, mobile=0.65, bounce=0.1,
                chart={"mobile": 0.25, "desktop": 0.25}, atc_chart=0.3, atc_nochart={"mobile": 0.25, "desktop": 0.28},
                co=0.75, pu=0.7, pu_d=0.7),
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
    st = {"t": 0.0, "rage": False, "err": False, "page_view": 0, "scroll": 0}

    def add(typ, path, dt=None, **kw):
        st["t"] += rng.uniform(0.8, 3.0) if dt is None else dt
        props = dict(kw.pop("props", {}) or {})
        props["page_view_id"] = f"pv-{st['page_view']}"
        kw["props"] = props
        evs.append({"t": st["t"], "type": typ, "path": path, **kw})

    def click(path, el, dt=None):
        x, y, w, h = click_position(path, el, lay, rng)
        sel, text = ELEMENTS[el]
        add("click", path, dt, selector=sel, text=text, x=x, y=y, page_w=w, page_h=h)

    def scroll(path, pct, dt=None):
        threshold = max(0, min(100, int(pct) // 25 * 25))
        add("scroll", path, dt, scroll_pct=threshold)
        if threshold <= st["scroll"]:
            evs.pop()  # consume the same random/time step without storing a duplicate threshold
        else:
            st["scroll"] = threshold

    def pageview(path, dt=None):
        st["page_view"] += 1
        st["scroll"] = 0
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
                # the overlay swallows the taps: nothing changes on the page (dead clicks; fixed dt keeps the rng sequence)
                for _ in range(2):
                    add("dead_click", path, 1.2, selector="button#add-to-cart", text="Sepete ekle", x=x, y=y,
                        page_w=w, page_h=h)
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
        add("api_error", "/checkout", 0.4, props={"status": 500, "method": "POST", "path": "/api/checkout/validate"})
        st["err"] = True
        pu = 0.03
    if rng.random() < pu:
        click("/checkout", "pay_btn", rng.uniform(4, 12))
        add("purchase", "/checkout", 0.3, props={"value": PRICE[path], "currency": "TRY",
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
def generate(now: datetime | None = None) -> dict:
    """Pure deterministic scenario generation; no database or filesystem changes."""
    rng = random.Random(42)
    now = (now or datetime.now(UTC)).astimezone(UTC)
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
                    rng.uniform(0, 1)  # keeps the random sequence (and so every other day) unchanged
                plan.append((datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(seconds=sec), key))
    # Today is unfinished: it gets the same hourly shape as any day and keeps only sessions that already started
    # (10 minutes ago at the latest), so today compares fairly with the previous period's day cut at the same time
    # (metrics.md, "Today and the previous period").
    plan = [p for p in plan if p[0] <= now - timedelta(minutes=10)]
    plan.sort(key=lambda x: (x[0], x[1]))

    # 2) simulate
    visitors: dict[str, dict] = {}
    pool: dict[str, list[str]] = {"mobile": [], "tablet": [], "desktop": []}
    sessions, events = [], []
    def emit(rng, start, P, vid, device, browser, os_, screen_w, in_app):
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
        adset = ADSET_IDS.get(ad)
        campaign = CAMPAIGN_NAME if ad else None
        campaign_id = CAMPAIGN_ID if ad else None
        fbclid = f"IwAR{rng.getrandbits(40):x}" if ad else None
        qs = ""
        if ad:
            qs = "?" + urlencode(dict(utm_source="facebook", utm_medium=medium, utm_campaign=campaign,
                                      ad_id=ad, adset_id=adset, campaign_id=campaign_id, fbclid=fbclid))
        end = start + timedelta(seconds=evs[-1]["t"])
        if visitors[vid]["first_source"] is None:
            visitors[vid]["first_source"] = source
        sessions.append((sid, SITE, vid, start, end, f"https://lina-studio.example{landing}{qs}", landing, ref, ad,
                         adset, campaign_id, "facebook" if ad else (source if source != "direct" else None),
                         medium, campaign, fbclid, source, device,
                         browser, os_, screen_w, in_app, sum(1 for e in evs if e["type"] == "page_view"), len(evs),
                         st["rage"], st["err"], False, True))
        for e in evs:
            props = dict(e.get("props") or {})
            events.append((SITE, sid, vid, start + timedelta(seconds=e["t"]), e["type"], e["path"], e.get("title"),
                           ad, device, e.get("selector"), e.get("text"), e.get("x"), e.get("y"), e.get("page_w"),
                           e.get("page_h"), e.get("scroll_pct"), json.dumps(props)))


    for start, key in plan:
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
        emit(rng, start, P, vid, device, browser, os_, screen_w, in_app)

    # 2b) multi-session journeys from a second random stream (sample-scenario.md, "Multi-session journeys"): the
    # sessions above keep their numbers. First visit from a Meta ad, a return 1-5 days later directly, through Google
    # or through an ad; about a third of the returns buy.
    jrng = random.Random(4242)
    back = dict(PROFILES["ad4"], landing=[("/", 30), ("/products/kaban", 50), ("/products/triko", 20)], nav_p=0.8,
                bounce=0.05, atc_chart=0.6, atc_nochart={"mobile": 0.6, "desktop": 0.6}, co=0.85, co_d=0.85, pu=0.75, pu_d=0.75)
    for d in days:
        for _ in range(4):
            P = PROFILES[wchoice(jrng, [("ad1", 50), ("ad2", 25), ("ad3", 25)])]
            start = datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(
                seconds=wchoice(jrng, list(enumerate(HOUR_W))) * 3600 + jrng.uniform(0, 3600))
            ret = start + timedelta(days=jrng.randint(1, 5), seconds=jrng.uniform(-3 * 3600, 3 * 3600))
            how = wchoice(jrng, [("direct", 40), ("google", 35), ("ad", 25)])
            ret_ad = wchoice(jrng, [(AD1, 2), (AD2, 1), (AD4, 1)])
            device = pick_device(jrng, P)
            browser, os_, screen_w, in_app = pick_client(jrng, P, device)
            vid = f"j-{jrng.getrandbits(64):016x}"
            if start > now - timedelta(minutes=10):
                continue
            visitors[vid] = dict(first_seen=start, first_ad=P["ad"], first_source=None, browser=browser, os=os_,
                                 screen_w=screen_w, in_app=in_app)
            emit(jrng, start, P, vid, device, browser, os_, screen_w, in_app)
            if ret <= now - timedelta(minutes=10):
                RP = dict(back, ad=ret_ad) if how == "ad" else dict(back, ad=None, source=how)
                emit(jrng, ret, RP, vid, device, browser, os_, screen_w, in_app)

    return {"as_of": now, "visitors": visitors, "sessions": sessions, "events": events}


def write_generated(data: dict, c) -> dict:
    """Replace seed-owned data only. Caller holds the transaction and maintenance locks."""
    visitors, sessions, events = data["visitors"], data["sessions"], data["events"]
    ids, vids = [r[0] for r in sessions], list(visitors)
    if c.execute("SELECT 1 FROM sessions WHERE id=ANY(%s) AND (site_id<>%s OR NOT is_synthetic) LIMIT 1", (ids, SITE)).fetchone():
        raise ValueError("Seed session ID collision with protected data")
    if c.execute("SELECT 1 FROM visitors v WHERE v.id=ANY(%s) AND (v.site_id<>%s OR EXISTS "
                 "(SELECT 1 FROM sessions s WHERE s.visitor_id=v.id AND NOT s.is_synthetic)) LIMIT 1", (vids, SITE)).fetchone():
        raise ValueError("Seed visitor ID collision with protected data")
    old = [r["id"] for r in c.execute("SELECT id FROM sessions WHERE site_id=%s AND is_synthetic", (SITE,))]
    old_visitors = [r["visitor_id"] for r in c.execute("SELECT DISTINCT visitor_id FROM sessions WHERE site_id=%s AND is_synthetic", (SITE,))]
    c.execute("INSERT INTO sites (id,name,domain,is_sample,first_event_at) VALUES (%s,%s,%s,true,%s) "
              "ON CONFLICT (id) DO UPDATE SET is_sample=true,name=EXCLUDED.name,domain=EXCLUDED.domain, "
              "first_event_at=LEAST(sites.first_event_at,EXCLUDED.first_event_at)",
              (SITE, "Lina Studio", "lina-studio.example", min(r[3] for r in sessions)))
    c.execute("DELETE FROM findings WHERE site_id=%s AND origin='seed'", (SITE,))
    c.execute("DELETE FROM sessions WHERE site_id=%s AND is_synthetic", (SITE,))
    c.execute("DELETE FROM visitors v WHERE site_id=%s AND id=ANY(%s) AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.visitor_id=v.id)", (SITE, old_visitors))
    c.execute("UPDATE goals SET is_primary=false WHERE site_id=%s AND is_primary", (SITE,))
    for name, match, primary, sort in [("Satın alma", "purchase", True, 1), ("Sepete ekleme", "add_to_cart", False, 2),
                                      ("Bülten kaydı", "form_submit", False, 3)]:
        goal = c.execute("SELECT id FROM goals WHERE site_id=%s AND kind='event' AND match=%s ORDER BY id LIMIT 1", (SITE, match)).fetchone()
        action = default_meta_action_type("event", match)
        if goal:
            c.execute("UPDATE goals SET name=%s,is_primary=%s,sort=%s,meta_action_type=%s WHERE id=%s",
                      (name, primary, sort, action, goal["id"]))
        else:
            c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary,sort,meta_action_type) VALUES (%s,%s,'event',%s,%s,%s,%s)",
                      (SITE, name, match, primary, sort, action))
    for idx, key, name, kind, match in [(0, "landing", "Giriş", "session", None), (1, "product", "Ürün", "event", "view_item"),
                                       (2, "cart", "Sepet", "event", "add_to_cart"),
                                       (3, "checkout", "Ödeme", "event", "begin_checkout"),
                                       (4, "purchase", "Satın alma", "event", "purchase")]:
        c.execute("INSERT INTO funnel_steps (site_id,idx,key,name,kind,match) VALUES (%s,%s,%s,%s,%s,%s) "
                  "ON CONFLICT (site_id,idx) DO UPDATE SET key=EXCLUDED.key,name=EXCLUDED.name,kind=EXCLUDED.kind,match=EXCLUDED.match",
                  (SITE, idx, key, name, kind, match))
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
    c.execute("DELETE FROM meta_oauth_states WHERE site_id=%s", (SITE,))
    from .meta_demo import seed_meta
    seed_meta(False, connection=c)
    from .pixel_demo import seed_pixel
    seed_pixel(c, data.get("as_of"))   # sample Pixel and CAPI previews (sample-scenario.md)
    return {"sessions": len(sessions), "events": len(events), "visitors": len(visitors), "old_synthetic_ids": old}


def run(verbose: bool = True, now: datetime | None = None) -> dict:
    """Internal fixture helper (tests). Public CLI requires a reviewed manifest. Also attaches recording templates."""
    t_start = time.time()
    init_schema()
    data = generate(now)
    from ..db import using_connection
    with conn() as c, c.transaction(), using_connection(c):
        from .maintenance import lock_tables
        lock_tables(c)
        result = write_generated(data, c)
        from .findings import seed_findings
        seed_findings(data["as_of"])
    from .maintenance import remove_old_synthetic_files
    from .record import attach
    # Same order as the reviewed apply: attach new recordings first, then drop the replaced sessions' folders.
    result["recordings"] = attach(verbose=False)
    remove_old_synthetic_files(result.pop("old_synthetic_ids"), [r[0] for r in data["sessions"]])
    from ..query.frustration import rescore_all
    result["scored"] = rescore_all(SITE)   # closed demo sessions get their frustration score now, not after 5 minutes
    from ..query.quality import score_site
    result["quality"] = score_site(SITE)   # visitor quality: scored, and the sample model trained (metrics.md)
    result["seconds"] = time.time() - t_start
    if verbose:
        print(f"seeded {result['sessions']} sessions, {result['events']} events, {result['visitors']} visitors")
    return result
