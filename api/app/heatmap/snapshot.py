"""Full-page PNG snapshots of site pages (Playwright), cached in DATA_DIR/snapshots and page_snapshots."""
import os
import re
import sys
from pathlib import Path

from ..config import DATA_DIR, PUBLIC_API_URL
from ..db import conn, fetchone

DEVICES = {
    "mobile": dict(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True, has_touch=True,
                   user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
                              "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
    "desktop": dict(viewport={"width": 1440, "height": 900}, device_scale_factor=1),
}
DEMO_PATHS = ["/", "/products/kaban", "/products/triko", "/cart", "/checkout", "/thanks", "/blog/kis-kombinleri"]
_HIDE_CSS = "#postclick-banner,[data-postclick],.pc-banner{display:none!important}*{animation:none!important;transition:none!important}"
_UNFIX_JS = """() => {
  const els = [...document.querySelectorAll('*')].filter(e => getComputedStyle(e).position === 'fixed');
  for (const e of els) { const r = e.getBoundingClientRect(); e.style.position='absolute'; e.style.top=(r.top+scrollY)+'px';
    e.style.bottom='auto'; e.style.left=r.left+'px'; e.style.width=r.width+'px'; }
}"""
_SEED_CART = """() => { try { localStorage.setItem('ls_cart', JSON.stringify([{id:'kaban',name:'Kış Kabanı',price:89.9,size:'M',qty:1,art:'kaban'}])); } catch(e){} }"""


def slug(path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "home"


def base_url(site_id: str) -> str:
    if site_id == "demo":
        return os.getenv("STORE_URL", PUBLIC_API_URL.rstrip("/") + "/store").rstrip("/")
    row = fetchone("SELECT domain FROM sites WHERE id=%(s)s", {"s": site_id})
    if not row:
        raise ValueError(f"site '{site_id}' not found")
    d = row["domain"]
    return d.rstrip("/") if d.startswith("http") else "https://" + d


def open_page(browser, url: str, device: str, path: str = "/"):
    """Return a loaded, settled page (no tracking, fixed bars flattened)."""
    ctx = browser.new_context(**DEVICES[device])
    ctx.route(re.compile(r"/(collect|record|t\.js)(\?|$)"), lambda r: r.abort())
    pg = ctx.new_page()
    pg.add_init_script(_SEED_CART.replace("() =>", "(() =>") + ")()") if path in ("/cart", "/checkout") else None
    pg.goto(url, wait_until="networkidle", timeout=45000)
    pg.add_style_tag(content=_HIDE_CSS)
    pg.evaluate("document.fonts && document.fonts.ready")
    pg.wait_for_timeout(500)
    pg.evaluate(_UNFIX_JS)
    return pg


def generate(site_id: str, path: str, device: str, browser=None) -> Path:
    from playwright.sync_api import sync_playwright
    out = DATA_DIR / "snapshots" / site_id / device / f"{slug(path)}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    url = base_url(site_id) + (path if path != "/" else "/")

    def run(b):
        pg = open_page(b, url, device, path)
        pg.screenshot(path=str(out), full_page=True)
        h = pg.evaluate("Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)")
        pg.context.close()
        return h

    if browser is not None:
        h = run(browser)
    else:
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                h = run(b)
            finally:
                b.close()
    w = DEVICES[device]["viewport"]["width"]
    with conn() as c:
        c.execute("INSERT INTO page_snapshots (site_id,path,device,image_path,width,height) VALUES "
                  "(%(s)s,%(p)s,%(d)s,%(i)s,%(w)s,%(h)s) ON CONFLICT (site_id,path,device) DO UPDATE SET "
                  "image_path=EXCLUDED.image_path,width=EXCLUDED.width,height=EXCLUDED.height,created_at=now()",
                  {"s": site_id, "p": path, "d": device, "i": str(out), "w": w, "h": int(h)})
    return out


def get_snapshot(site_id: str, path: str, device: str) -> dict:
    """Existing snapshot row (generating it lazily if missing or file gone)."""
    row = fetchone("SELECT image_path,width,height FROM page_snapshots WHERE site_id=%(s)s AND path=%(p)s AND device=%(d)s",
                   {"s": site_id, "p": path, "d": device})
    if not row or not Path(row["image_path"]).exists():
        generate(site_id, path, device)
        row = fetchone("SELECT image_path,width,height FROM page_snapshots WHERE site_id=%(s)s AND path=%(p)s AND device=%(d)s",
                       {"s": site_id, "p": path, "d": device})
    return row


def peek(site_id: str, path: str, device: str) -> dict | None:
    return fetchone("SELECT image_path,width,height FROM page_snapshots WHERE site_id=%(s)s AND path=%(p)s AND device=%(d)s",
                    {"s": site_id, "p": path, "d": device})


def generate_all(site_id: str = "demo", paths: list[str] | None = None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path in paths or DEMO_PATHS:
            for dev in DEVICES:
                f = generate(site_id, path, dev, browser=b)
                print("ok", site_id, path, dev, f)
        b.close()


if __name__ == "__main__":
    site = sys.argv[1] if len(sys.argv) > 1 else "demo"
    generate_all(site, sys.argv[2:] or None)
