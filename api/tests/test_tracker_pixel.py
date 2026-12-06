"""Faz 4 tracker: the Meta Pixel wrapper in a real browser (contracts/metrics.md, "Meta Pixel and Conversions API").
A page with the standard Pixel stub (fbevents.js never loads here) and the built t.js; every request is answered by
Playwright routes, so no server runs. Checks: pixel_event per track call with the same eventID the Pixel receives,
calls queued before t.js, a Pixel assigned later, pixel_present / pixel_loaded, fbp / fbc."""
import json
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
DIST = Path(__file__).resolve().parents[2] / "tracker" / "dist" / "t.js"
STUB = ("!function(f){if(f.fbq)return;var n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):"
        "n.queue.push(arguments)};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[]}(window);"
        "fbq('init','123');fbq('track','PageView');")


def _page(body_script: str, pixel: bool = True) -> str:
    head = f"<script>{STUB}</script>" if pixel else ""
    return (f"<!doctype html><html><head><title>Kaban</title>{head}"
            f"<script src='http://api.test/t.js' data-site='s1'></script></head>"
            f"<body><h1>Kaban</h1><script>{body_script}</script></body></html>")


def _run(html: str, url="http://shop.test/products/kaban?fbclid=IwAR9", wait_ms=4200, cookies=None):
    if not DIST.exists():
        pytest.skip("tracker not built (cd tracker && npm run build)")
    bodies = []
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context()
        if cookies:
            ctx.add_cookies(cookies)
        page = ctx.new_page()

        def route(r):
            u = r.request.url
            if u.startswith("http://shop.test/"):
                return r.fulfill(status=200, content_type="text/html", body=html)
            if u.startswith("http://api.test/t.js"):
                return r.fulfill(status=200, content_type="application/javascript", body=DIST.read_text(encoding="utf-8"))
            if u.startswith("http://api.test/t-config"):
                return r.fulfill(status=200, content_type="application/json", body='{"consent_mode":"persistent"}',
                                 headers={"Access-Control-Allow-Origin": "*"})
            if u.startswith("http://api.test/collect"):
                bodies.append(json.loads(r.request.post_data or "{}"))
            return r.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
        page.route("**/*", route)
        page.goto(url)
        page.wait_for_timeout(wait_ms)
        queue = page.evaluate("() => (window.fbq && window.fbq.queue || []).map(a => Array.from(a))")
        browser.close()
    events = [e for b in bodies for e in b.get("events", [])]
    return bodies, events, queue


def test_track_calls_get_event_ids_and_pixel_state():
    # PageView is queued before t.js; Purchase is called after it (with its own eventID kept); then fbevents "loads"
    script = ("fbq('track','Purchase',{value:2890,currency:'TRY'});"
              "fbq('trackCustom','SizeChart',{},{eventID:'own-1'});"
              "setTimeout(function(){ window.fbq.callMethod = function(){}; }, 600);")
    bodies, events, queue = _run(_page(script), cookies=[{"name": "_fbp", "value": "fb.1.1700000000000.42",
                                                          "url": "http://shop.test/"}])
    px = [e for e in events if e["type"] == "pixel_event"]
    names = [(e["props"]["event_name"], e["props"]["custom"]) for e in px]
    assert names == [("PageView", False), ("Purchase", False), ("SizeChart", True)], names
    ids = [e["props"]["event_id"] for e in px]
    assert ids[0].startswith("pc-") and ids[1].startswith("pc-") and ids[2] == "own-1"
    # the Pixel receives the same ids: each queued call carries {eventID}
    sent = {a[1]: (a[3] or {}).get("eventID") for a in queue if a and a[0] in ("track", "trackCustom")}
    assert sent == {"PageView": ids[0], "Purchase": ids[1], "SizeChart": "own-1"}, sent
    assert all(e["props"].get("page_view_id") for e in px)
    pv = next(e for e in events if e["type"] == "page_view")
    # re-read 2.5 s after the page view, before the first send: fbevents had loaded by then
    assert pv["props"]["pixel_present"] is True and pv["props"]["pixel_loaded"] is True
    ctx = bodies[0]["context"]
    assert ctx["consent"] is True and ctx["fbp"] == "fb.1.1700000000000.42"
    assert ctx["fbc"].startswith("fb.1.") and ctx["fbc"].endswith(".IwAR9")


def test_no_pixel_and_a_pixel_assigned_later():
    # no Pixel on the page: present and loaded are false, no pixel_event
    _, events, _ = _run(_page("", pixel=False), url="http://shop.test/checkout")
    pv = next(e for e in events if e["type"] == "page_view")
    assert pv["props"]["pixel_present"] is False and pv["props"]["pixel_loaded"] is False
    assert not [e for e in events if e["type"] == "pixel_event"]
    # a Pixel defined after t.js (e.g. a tag manager) is wrapped when assigned
    late = ("setTimeout(function(){ window.fbq = function(){ (window._calls = window._calls || []).push(arguments); };"
            "window.fbq.callMethod = function(){}; fbq('track','Lead'); }, 300);")
    _, events, _ = _run(_page(late, pixel=False), url="http://shop.test/form")
    px = [e for e in events if e["type"] == "pixel_event"]
    assert [e["props"]["event_name"] for e in px] == ["Lead"] and px[0]["props"]["event_id"].startswith("pc-")
    pv = next(e for e in events if e["type"] == "page_view")
    assert pv["props"]["pixel_present"] is True and pv["props"]["pixel_loaded"] is True
