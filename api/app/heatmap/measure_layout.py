"""Measure element boxes of the demo store pages -> demo-store/layout.json. Run: uv run python -m app.heatmap.measure_layout"""
import json

from playwright.sync_api import sync_playwright

from ..config import DEMO_STORE_DIR, PUBLIC_API_URL
from .snapshot import DEMO_PATHS, DEVICES, open_page

PDP = {"gallery": ".pimg", "title": "h1", "price": ".price-row", "size_selector": "#size-options",
       "size_chart_link": "#size-chart-link", "add_to_cart": "#add-to-cart", "description": "ul.details",
       "nav_cart": "#cart-link"}
SEL = {
    "/": {"hero_cta": "#hero-cta", "product_card": ".card", "newsletter_input": "#newsletter input",
          "newsletter_btn": "#newsletter button", "nav_cart": "#cart-link"},
    "/products/kaban": PDP, "/products/triko": PDP,
    "/cart": {"checkout_btn": "#checkout-btn", "nav_cart": "#cart-link"},
    "/checkout": {"pay_btn": "#pay-btn"},
    "/blog/kis-kombinleri": {"product_card": "a[href*='/products/']", "newsletter_input": "#newsletter input",
                             "newsletter_btn": "#newsletter button"},
}


def main():
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path in DEMO_PATHS:
            for dev in DEVICES:
                pg = open_page(b, PUBLIC_API_URL.rstrip("/") + "/store" + path, dev, path)
                d = out.setdefault(path, {}).setdefault(dev, {})
                dims = pg.evaluate("[document.documentElement.scrollWidth, Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)]")
                d["_page"] = [DEVICES[dev]["viewport"]["width"], dims[1]]
                for el, sel in SEL.get(path, {}).items():
                    box = pg.evaluate("""s => { const e = document.querySelector(s); if(!e) return null;
                        const r = e.getBoundingClientRect(); return [r.left+scrollX, r.top+scrollY, r.width, r.height]; }""", sel)
                    if box and box[2] > 0:
                        d[el] = [round(v) for v in box]
                    else:
                        print("missing", path, dev, el)
                pg.context.close()
        b.close()
    (DEMO_STORE_DIR / "layout.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out)[:1500])


if __name__ == "__main__":
    main()
