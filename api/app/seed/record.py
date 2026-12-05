"""Real rrweb recordings for the sample data.

  python -m app.seed.record                    preview template inventory only
  python -m app.seed.record --apply [--force]   generate templates in an isolated recording rig
  attach()                              (called by `python -m app.seed`) copy templates to demo sessions

Templates live in data/templates/<persona>/<run>/ (00000.json.gz ... + meta.json).
"""
import gzip
import json
import os
import random
import shutil
import sys
import time
from datetime import datetime, timezone
from uuid import uuid4

from ..config import DATA_DIR, PUBLIC_API_URL
from ..db import conn, fetchall

STORE = os.getenv("STORE_URL", PUBLIC_API_URL.rstrip("/") + "/store").rstrip("/")
REC_SITE = "rec-" + uuid4().hex
TEMPLATES = DATA_DIR / "templates"
AD1, AD2, AD3 = (f"12021000000000000{i}" for i in (1, 2, 3))
UTC = timezone.utc

UA_IG = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
         "Mobile/21E219 Instagram 330.0.0.20.113 (iPhone14,5; iOS 17_4; tr_TR; tr; scale=3.00; 1170x2532; 600000000)")
UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
             "Version/17.4 Mobile/15E148 Safari/604.1")
UA_SAFARI = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
             "Version/17.4 Safari/605.1.15")
UA_CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/124.0.0.0 Safari/537.36")


def tags(ad):
    return f"utm_source=facebook&utm_medium=paid_social&utm_campaign=Kis+2026&ad_id={ad}"


def q(extra=""):
    return f"?site={REC_SITE}" + (f"&{extra}" if extra else "")


# ---------------- persona scripts: (viewport, ua, mobile, fn(page, j)) ----------------
def _tap_center(pg, sel):
    b = pg.locator(sel).bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    pg.touchscreen.tap(x, y)
    return x, y


def _scroll(pg, y, ms=500):
    pg.mouse.wheel(0, y)
    pg.wait_for_timeout(ms)


def villain(pg, j):
    pg.goto(f"{STORE}/products/kaban/{q(tags(AD1))}")
    pg.wait_for_timeout(1500 + 300 * j)
    _scroll(pg, 300, 900)
    _scroll(pg, 250, 800)
    pg.locator('.size[data-size="M"]').tap()
    pg.wait_for_timeout(1100)
    pg.locator("#size-chart-link").tap()
    pg.wait_for_timeout(1800 + 400 * j)
    for i in range(4):  # the covered add-to-cart: hammer the same spot
        x, y = _tap_center(pg, "button#add-to-cart")
        pg.wait_for_timeout(180 + 40 * j)
    pg.wait_for_timeout(2200)
    _tap_center(pg, "button#add-to-cart")
    pg.wait_for_timeout(1800)


def carousel_buyer(pg, j):
    pg.goto(f"{STORE}/products/kaban/{q(tags(AD2))}")
    pg.wait_for_timeout(1400)
    _scroll(pg, 400, 900)
    pg.locator('.size[data-size="M"]').tap()
    pg.wait_for_timeout(900 + 200 * j)
    pg.locator("button#add-to-cart").tap()
    pg.wait_for_timeout(1500)
    pg.goto(f"{STORE}/cart/{q()}")
    pg.wait_for_timeout(1500)
    pg.locator("#checkout-btn").tap()
    pg.wait_for_url("**/checkout/**")
    pg.wait_for_timeout(1200)
    for name, val in [("fullname", "Ayşe Demir"), ("email", "ayse@example.com"), ("address", "Atatürk Cd. 12"),
                      ("city", "İstanbul"), ("zip", "34000"), ("card", "4242424242424242"), ("exp", "12/28"),
                      ("cvc", "123")]:
        f = pg.locator(f'form#checkout-form [name="{name}"], form#checkout-form #{name}').first
        f.tap()
        f.fill(val)
        pg.wait_for_timeout(250)
    pg.wait_for_timeout(600)
    pg.locator("#pay-btn").tap()
    pg.wait_for_url("**/thanks/**")
    pg.wait_for_timeout(2200)


def triko_bounce(pg, j):
    pg.goto(f"{STORE}/products/triko/{q(tags(AD3))}")
    pg.wait_for_timeout(2000 + 500 * j)
    _scroll(pg, 350, 1500)
    _scroll(pg, 300, 1800)
    pg.wait_for_timeout(2500)


def desktop_error(pg, j):
    pg.goto(f"{STORE}/products/kaban/{q()}")
    pg.wait_for_timeout(1500)
    pg.mouse.move(700, 400)
    _scroll(pg, 300, 900)
    pg.locator('.size[data-size="M"]').click()
    pg.wait_for_timeout(700)
    pg.locator("#size-chart-link").click()
    pg.wait_for_timeout(1300)
    pg.locator("#size-close").click()
    pg.wait_for_timeout(600 + 200 * j)
    pg.locator("button#add-to-cart").click()
    pg.wait_for_timeout(1200)
    pg.goto(f"{STORE}/cart/{q()}")
    pg.wait_for_timeout(1200)
    pg.locator("#checkout-btn").click()
    pg.wait_for_url("**/checkout/**")
    pg.wait_for_timeout(1000)
    for name, val in [("fullname", "Mehmet Kaya"), ("email", "mehmet@example.com"), ("address", "Bağdat Cd. 5"),
                      ("city", "Ankara"), ("zip", "06000"), ("card", "4242424242424242"), ("exp", "11/27"),
                      ("cvc", "321")]:
        pg.locator(f'form#checkout-form [name="{name}"], form#checkout-form #{name}').first.fill(val)
        pg.wait_for_timeout(200)
    pg.locator("#pay-btn").click()  # throws in desktop Safari UA
    pg.wait_for_timeout(1800)
    pg.locator("#pay-btn").click()
    pg.wait_for_timeout(2200)


def organic(pg, j):
    pg.goto(f"{STORE}/{q()}")
    pg.wait_for_timeout(1500)
    _scroll(pg, 400, 1000)
    pg.goto(f"{STORE}/blog/kis-kombinleri/{q()}")
    pg.wait_for_timeout(1600)
    _scroll(pg, 500, 1100)
    _scroll(pg, 600, 1100)
    em = pg.locator('#newsletter input[type="email"]').first
    em.scroll_into_view_if_needed()
    em.click()
    em.fill("okur@example.com")
    pg.wait_for_timeout(500)
    pg.locator("#newsletter button").click()
    pg.wait_for_timeout(1800)


PERSONAS = {
    "villain-mobile-ragequit": dict(vp=(390, 844), ua=UA_IG, mobile=True, fn=villain),
    "carousel-buyer": dict(vp=(390, 844), ua=UA_MOBILE, mobile=True, fn=carousel_buyer),
    "triko-bounce": dict(vp=(390, 844), ua=UA_MOBILE, mobile=True, fn=triko_bounce),
    "desktop-checkout-error": dict(vp=(1440, 900), ua=UA_SAFARI, mobile=False, fn=desktop_error),
    "organic-browser": dict(vp=(1440, 900), ua=UA_CHROME, mobile=False, fn=organic),
}
RUNS = 3


def _ev_ms(meta_ts):
    return int(meta_ts.timestamp() * 1000)


def _record_run(browser, name, spec, j) -> str | None:
    w, h = spec["vp"]
    ctx = browser.new_context(viewport={"width": w, "height": h}, user_agent=spec["ua"], is_mobile=spec["mobile"],
                              has_touch=spec["mobile"], device_scale_factor=2 if spec["mobile"] else 1)
    pg = ctx.new_page()
    try:
        spec["fn"](pg, j)
        pg.goto("about:blank")  # pagehide -> tracker flushes
        pg.wait_for_timeout(1500)
    finally:
        ctx.close()
    time.sleep(1.0)
    rows = fetchall("SELECT id FROM sessions WHERE site_id=%(s)s AND has_recording ORDER BY started_at DESC LIMIT 1",
                    {"s": REC_SITE})
    return rows[0]["id"] if rows else None


def _save_template(sid: str, name: str, j: int) -> bool:
    chunks = fetchall("SELECT seq,path FROM recording_chunks WHERE session_id=%(i)s ORDER BY seq", {"i": sid})
    srow = fetchall("SELECT started_at FROM sessions WHERE id=%(i)s", {"i": sid})[0]
    evs = fetchall("SELECT ts,type,path,selector,text,x,y,props FROM events WHERE session_id=%(i)s ORDER BY ts,id",
                   {"i": sid})
    if not chunks:
        return False
    d = TEMPLATES / name / f"run{j}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    first = None
    last = 0
    for i, c in enumerate(chunks):
        with gzip.open(c["path"], "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        for e in data:
            t = e.get("timestamp", 0)
            first = t if first is None else min(first, t)
            last = max(last, t)
        with gzip.open(d / f"{i:05d}.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(data, fh, separators=(",", ":"))
    marks = [{"type": e["type"], "path": e["path"], "t_ms": int(e["ts"].timestamp() * 1000 - first)} for e in evs]
    meta = {"first_ts": first, "duration_ms": last - first, "events": marks, "persona": name}
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return True


def record(force: bool = False) -> None:
    have = all((TEMPLATES / name / f"run{j}" / "meta.json").is_file()
               for name in PERSONAS for j in range(RUNS))
    if have and not force:
        print("templates exist (use --force to re-record)")
        return
    from playwright.sync_api import sync_playwright
    with conn() as c:
        # the rig's pages are served by the demo store, so its temporary site allows the store host
        from urllib.parse import urlparse
        c.execute("INSERT INTO sites (id,name,domain,is_sample) VALUES (%s,'Recording rig',%s,false)",
                  (REC_SITE, urlparse(STORE).hostname or "localhost"))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, spec in PERSONAS.items():
                for j in range(RUNS):
                    sid = _record_run(browser, name, spec, j)
                    ok = bool(sid) and _save_template(sid, name, j)
                    if not ok:
                        raise RuntimeError(f"No recording for {name} run{j}")
                    print(f"{name} run{j}: ok {sid}")
                    with conn() as c:
                        c.execute("DELETE FROM sessions WHERE id=%s", (sid,))
                    shutil.rmtree(DATA_DIR / "recordings" / sid, ignore_errors=True)
            browser.close()
    finally:
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id=%s", (REC_SITE,))


# ---------------- attach ----------------
KEY = {"villain-mobile-ragequit": "size_chart_open", "desktop-checkout-error": "js_error",
       "triko-bounce": "view_item", "carousel-buyer": "add_to_cart", "organic-browser": None}


def _load_templates() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    if not TEMPLATES.is_dir():
        return out
    for name in PERSONAS:
        for d in sorted((TEMPLATES / name).glob("*/meta.json")):
            if d.is_symlink() or not d.resolve().is_relative_to(TEMPLATES.resolve()):
                raise ValueError("Unsafe recording template path")
            m = json.loads(d.read_text(encoding="utf-8"))
            if not isinstance(m, dict) or not isinstance(m.get("events"), list) or "first_ts" not in m:
                raise ValueError("Invalid recording template metadata")
            m["dir"] = d.parent
            out.setdefault(name, []).append(m)
    return out


def _persona_for(s: dict, evtypes: set[str]) -> str | None:
    d, ad = s["device"], s["ad_id"]
    if ad == "120210000000000001" and d == "mobile":
        return "villain-mobile-ragequit" if s["has_rage_click"] else None
    if d == "mobile" and "purchase" in evtypes:
        return "carousel-buyer"
    if ad == AD3 and d == "mobile" and s["page_count"] == 1 and "add_to_cart" not in evtypes:
        return "triko-bounce"
    if d == "desktop" and s["browser"] == "Safari" and s["has_error"]:
        return "desktop-checkout-error"
    if d == "desktop" and not ad and s["landing_path"] in ("/", "/blog/kis-kombinleri") and "purchase" not in evtypes:
        return "organic-browser"
    return None


def attach(site: str = "demo", verbose: bool = True) -> int:
    if site != "demo":
        raise ValueError("Recording templates can only be attached to synthetic demo sessions")
    tpl = _load_templates()
    if not tpl:
        if verbose:
            print("no recording templates; generate them in an isolated rig before reviewing a seed plan")
        return 0
    rng = random.Random(7)
    n = 0
    with conn() as c:
        with c.transaction():
            c.execute("SET LOCAL lock_timeout='10s'")
            c.execute("LOCK TABLE sessions,events,recording_chunks IN SHARE ROW EXCLUSIVE MODE")
            rows = list(c.execute("SELECT s.id,s.started_at,s.device,s.browser,s.ad_id,s.has_rage_click,s.has_error,s.page_count,"
                                  "s.landing_path FROM sessions s WHERE s.site_id=%(s)s AND s.is_synthetic ORDER BY s.id", {"s": site}))
            types: dict[str, dict[str, int]] = {}
            for r in c.execute("SELECT e.session_id,e.type,min(extract(epoch from e.ts)*1000)::bigint AS ms FROM events e "
                               "JOIN sessions s ON s.id=e.session_id WHERE s.site_id=%(s)s AND s.is_synthetic "
                               "AND e.type IN ('purchase','add_to_cart','size_chart_open','js_error','view_item') GROUP BY 1,2", {"s": site}):
                types.setdefault(r["session_id"], {})[r["type"]] = r["ms"]
            c.execute("DELETE FROM recording_chunks WHERE session_id IN (SELECT id FROM sessions WHERE site_id=%s AND is_synthetic)", (site,))
            c.execute("UPDATE sessions SET has_recording=false, has_full_snapshot=false "
                      "WHERE site_id=%s AND is_synthetic", (site,))
            for s in rows:
                sid = s["id"]
                evtypes = types.get(sid, {})
                persona = _persona_for(s, set(evtypes))
                if not tpl.get(persona) or rng.random() >= (0.35 if persona == "villain-mobile-ragequit" else 0.12):
                    continue
                m = rng.choice(tpl[persona])
                started = _ev_ms(s["started_at"])
                key = KEY[persona]
                tkey = next((e["t_ms"] for e in m["events"] if e["type"] == key), None) if key else None
                if key in evtypes and tkey is not None:
                    shift = evtypes[key] - (m["first_ts"] + tkey)
                else:
                    shift = started - m["first_ts"]
                out = DATA_DIR / "recordings" / sid
                if out.is_symlink() or not out.resolve().is_relative_to((DATA_DIR / "recordings").resolve()):
                    raise ValueError("Unsafe synthetic recording path")
                shutil.rmtree(out, ignore_errors=True)
                out.mkdir(parents=True)
                full = False
                for seq, src in enumerate(sorted(m["dir"].glob("*.json.gz"))):
                    if src.is_symlink() or not src.resolve().is_relative_to(TEMPLATES.resolve()):
                        raise ValueError("Unsafe recording template chunk path")
                    with gzip.open(src, "rt", encoding="utf-8") as fh:
                        data = json.load(fh)
                    for e in data:
                        e["timestamp"] = int(e["timestamp"] + shift)
                        full = full or e.get("type") == 2
                    dst = out / f"{seq:05d}.json.gz"
                    with gzip.open(dst, "wt", encoding="utf-8") as fh:
                        json.dump(data, fh, separators=(",", ":"))
                    first = datetime.fromtimestamp(data[0]["timestamp"] / 1000, tz=UTC) if data else s["started_at"]
                    c.execute("INSERT INTO recording_chunks (session_id,seq,first_ts,path) VALUES (%s,%s,%s,%s)",
                              (sid, seq, first, str(dst.resolve())))
                c.execute("UPDATE sessions SET has_recording=true, has_full_snapshot=%s WHERE id=%s", (full, sid))
                n += 1
    if verbose:
        print(f"attached recordings to {n} sessions")
    return n


if __name__ == "__main__":
    if "--attach" in sys.argv:
        raise SystemExit("Use python -m app.seed and its reviewed manifest to attach recordings")
    elif "--apply" not in sys.argv:
        print(json.dumps({"operation": "record_templates", "templates": {k: len(v) for k, v in _load_templates().items()},
                          "apply": "Generate templates only in an isolated rig: --apply [--force]"}, ensure_ascii=False, indent=2))
    else:
        record(force="--force" in sys.argv)
