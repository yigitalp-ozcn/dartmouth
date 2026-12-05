"""Browser checks for tracker/src/t.js privacy and robustness. Set E2E_URL to a running stack
(panel + API on one address, demo store at /store/ loading /t.js)."""
import json
import os
import pytest
from playwright.sync_api import sync_playwright

URL = os.getenv("E2E_URL", "").rstrip("/")
pytestmark = pytest.mark.skipif(not URL, reason="E2E_URL requires a running isolated stack")
SECRET = "SECRET-TEXTAREA-123"


def body_of(req):
    try:
        buf = req.post_data_buffer
        return buf.decode("utf-8", "replace") if buf else ""
    except Exception:
        return ""


def wait_for(page, pred, timeout_ms=8000):
    waited = 0
    while waited < timeout_ms:
        if pred():
            return True
        page.wait_for_timeout(200)
        waited += 200
    return pred()


def flush_now(page):
    # pagehide triggers the tracker's end(): emits scroll/form events and beacons everything
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")


@pytest.fixture()
def captured():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context()
        # Playwright cannot read sendBeacon Blob bodies; force the tracker's fetch fallback (same payload)
        context.add_init_script("navigator.sendBeacon = function () { return false; };")
        page = context.new_page()
        reqs = []

        def on_request(r):
            if r.method == "POST" and (r.url.endswith("/collect") or r.url.endswith("/record")):
                reqs.append((r.url.rsplit("/", 1)[1], body_of(r)))

        page.on("request", on_request)
        yield page, reqs
        browser.close()


def collects(reqs):
    out = []
    for kind, body in reqs:
        if kind == "collect":
            try:
                out.append(json.loads(body))
            except ValueError:
                pass
    return out


def test_typed_content_and_query_not_sent(captured):
    page, reqs = captured
    page.goto(URL + "/store/?ad_id=test123&utm_source=facebook&email=x@y.z")
    page.wait_for_selector("input[name=email]", state="attached")
    # the demo store has no textarea: inject one next to the real input and use both
    page.evaluate("var t=document.createElement('textarea');t.id='pc-ta';document.body.appendChild(t)")
    for sel in ("#pc-ta", "input[name=email]"):
        el = page.locator(sel).first
        el.scroll_into_view_if_needed()
        el.click()
        el.type(SECRET)
        el.click()
    flush_now(page)
    assert wait_for(page, lambda: any(k == "collect" for k, _ in reqs)), "no /collect request seen"
    page.wait_for_timeout(500)
    page.goto(URL + "/store/cart/")  # second flush path via real navigation
    page.wait_for_timeout(1500)

    assert reqs
    for kind, body in reqs:
        assert SECRET not in body, f"typed content leaked in /{kind}"
        assert "x@y.z" not in body and "x%40y.z" not in body, f"non-attribution query param leaked in /{kind}"
    cs = collects(reqs)
    assert cs
    for c in cs:
        assert "email=" not in json.dumps(c)
    assert any(c["attribution"].get("ad_id") == "test123" for c in cs)
    assert any(c["attribution"].get("first_ad_id") == "test123" for c in cs)
    urls = [c["context"]["url"] for c in cs]
    assert any("ad_id=test123" in u and "utm_source=facebook" in u for u in urls)
    clicks = [e for c in cs for e in c["events"] if e["type"] == "click"]
    assert clicks and all(not e.get("text") or SECRET not in e["text"] for e in clicks)


def test_bad_track_payload_does_not_wedge(captured):
    page, reqs = captured
    page.goto(URL + "/store/")
    page.wait_for_function("!!(window.postclick && window.postclick.track)")
    page.evaluate(
        """() => {
        var o = {n: 1}; o.self = o;
        window.postclick.track('circular_evt', o);
        window.postclick.track('big_evt', {big: 10n, f: function () {}, ok: 'fine'});
        window.postclick.track('after_bad_evt', {a: 1});
    }"""
    )
    flush_now(page)

    def seen():
        names = {e["type"] for c in collects(reqs) for e in c["events"]}
        return "after_bad_evt" in names

    assert wait_for(page, seen), "events after a bad track() payload were never sent"
    page.evaluate("window.postclick.track('later_evt', {b: 2})")
    page.wait_for_timeout(3500)  # periodic 3s flush
    names = {e["type"] for c in collects(reqs) for e in c["events"]}
    assert "later_evt" in names
