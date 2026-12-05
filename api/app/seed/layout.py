"""Click coordinates for the demo store. Reads demo-store/layout.json when present:
{path: {device: {element: [x, y, w, h], "_page": [page_w, page_h]}}}; otherwise uses fallback boxes."""
import json
import random

from ..config import DEMO_STORE_DIR

_FALLBACK_PAGE = {  # path -> {device: (w, h)}
    "/": {"mobile": (390, 2600), "desktop": (1440, 1700)},
    "/products/kaban": {"mobile": (390, 2400), "desktop": (1440, 1500)},
    "/products/triko": {"mobile": (390, 2400), "desktop": (1440, 1500)},
    "/cart": {"mobile": (390, 900), "desktop": (1440, 900)},
    "/checkout": {"mobile": (390, 1500), "desktop": (1440, 1000)},
    "/thanks": {"mobile": (390, 800), "desktop": (1440, 800)},
    "/blog/kis-kombinleri": {"mobile": (390, 3200), "desktop": (1440, 2200)},
}
_PRODUCT_M = {"gallery": [0, 70, 390, 420], "title": [20, 500, 350, 40], "price": [20, 545, 120, 30],
              "size_selector": [20, 590, 350, 44], "size_chart_link": [20, 640, 200, 36],
              "add_to_cart": [20, 770, 350, 54], "description": [20, 900, 350, 300],
              "nav_cart": [330, 12, 44, 44]}
_PRODUCT_D = {"gallery": [120, 120, 640, 640], "title": [820, 140, 500, 50], "price": [820, 200, 150, 36],
              "size_selector": [820, 360, 500, 50], "size_chart_link": [820, 420, 200, 30],
              "add_to_cart": [820, 500, 420, 56], "description": [820, 640, 500, 300],
              "nav_cart": [1340, 20, 60, 40]}
_FALLBACK = {
    "/": {"mobile": {"hero_cta": [20, 420, 350, 52], "product_card": [20, 900, 350, 420],
                     "newsletter_input": [20, 2300, 260, 44], "newsletter_btn": [290, 2300, 80, 44],
                     "nav_cart": [330, 12, 44, 44]},
          "desktop": {"hero_cta": [120, 460, 220, 56], "product_card": [120, 800, 560, 520],
                      "newsletter_input": [480, 1550, 320, 48], "newsletter_btn": [820, 1550, 140, 48],
                      "nav_cart": [1340, 20, 60, 40]}},
    "/products/kaban": {"mobile": _PRODUCT_M, "desktop": _PRODUCT_D},
    "/products/triko": {"mobile": _PRODUCT_M, "desktop": _PRODUCT_D},
    "/cart": {"mobile": {"checkout_btn": [20, 640, 350, 54], "nav_cart": [330, 12, 44, 44]},
              "desktop": {"checkout_btn": [980, 520, 300, 56], "nav_cart": [1340, 20, 60, 40]}},
    "/checkout": {"mobile": {"pay_btn": [20, 1380, 350, 54]}, "desktop": {"pay_btn": [900, 760, 360, 56]}},
    "/blog/kis-kombinleri": {"mobile": {"product_card": [20, 1800, 350, 300], "newsletter_input": [20, 3000, 260, 44],
                                        "newsletter_btn": [290, 3000, 80, 44]},
                             "desktop": {"product_card": [900, 900, 400, 300], "newsletter_input": [480, 2000, 320, 48],
                                         "newsletter_btn": [820, 2000, 140, 48]}},
}
_layout = None


def _load() -> dict:
    global _layout
    if _layout is None:
        p = DEMO_STORE_DIR / "layout.json"
        try:
            _layout = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except Exception:
            _layout = {}
    return _layout


def click_position(path: str, element: str, device: str, rng: random.Random | None = None) -> tuple[int, int, int, int]:
    """(x, y, page_w, page_h) of a click on `element` of `path` for device 'mobile'|'desktop' (tablet -> mobile)."""
    rng = rng or random
    dev = "desktop" if device == "desktop" else "mobile"
    lay = _load().get(path, {}).get(dev) or {}
    fb_page = _FALLBACK_PAGE.get(path, {}).get(dev, (390 if dev == "mobile" else 1440, 2000))
    page = lay.get("_page") or fb_page
    box = lay.get(element) or _FALLBACK.get(path, {}).get(dev, {}).get(element)
    if not box:
        return rng.randint(0, page[0] - 1), rng.randint(0, min(page[1], 1200)), int(page[0]), int(page[1])
    x, y, w, h = box
    # cluster toward the centre (gaussian), clamp to the box
    cx = min(max(rng.gauss(x + w / 2, w / 5), x), x + w)
    cy = min(max(rng.gauss(y + h / 2, h / 5), y), y + h)
    return int(cx), int(cy), int(page[0]), int(page[1])
