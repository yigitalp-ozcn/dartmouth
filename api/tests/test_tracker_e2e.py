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


# ---------------- consent modes (contracts/metrics.md, "Consent mode") ----------------
def _mode_page(p, mode, seed_storage=None):
    """A store tab whose /t-config answers `mode` (None: the request fails) and whose /collect bodies are captured."""
    browser = p.chromium.launch()
    context = browser.new_context()
    context.add_init_script("navigator.sendBeacon = function () { return false; };")
    if seed_storage:
        context.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');"
                                + "".join(f"localStorage.setItem('{k}', '{v}');" for k, v in seed_storage.items()) + "}")

    def cfg(route):
        if mode is None:
            route.abort()
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"consent_mode": mode}))
    context.route("**/t-config*", cfg)
    page = context.new_page()
    reqs = []
    page.on("request", lambda r: reqs.append(json.loads(body_of(r))) if r.method == "POST" and r.url.endswith("/collect") else None)
    return browser, context, page, reqs


def _local_keys(page):
    return page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('pc_')).sort()")


def _cookie(context, name):
    return next((c for c in context.cookies() if c["name"] == name), None)


def test_persistent_mode_keeps_the_id():
    with sync_playwright() as p:
        browser, context, page, reqs = _mode_page(p, "persistent")
        page.goto(URL + "/store/?ad_id=modeP")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") is not None)
        vid = page.evaluate("window.postclick.visitorId()")
        assert page.evaluate("localStorage.getItem('pc_v')") == vid and not vid.startswith("d-")
        assert "pc_first" in _local_keys(page) and _cookie(context, "pc_vd") is None
        flush_now(page)
        assert wait_for(page, lambda: any(b["visitor_id"] == vid for b in reqs))
        page.goto(URL + "/store/products/kaban/")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") == vid)
        browser.close()


def test_daily_mode_keeps_nothing_in_local_storage():
    with sync_playwright() as p:
        browser, context, page, reqs = _mode_page(p, "daily", {"pc_v": "old-id", "pc_first": "{}", "pc_consent": "1"})
        page.goto(URL + "/store/?ad_id=modeD&utm_source=facebook")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") is not None)
        vid = page.evaluate("window.postclick.visitorId()")
        assert vid.startswith("d-") and _local_keys(page) == []          # left-over keys removed too
        ck = _cookie(context, "pc_vd")
        assert ck and ck["expires"] > 0 and json.loads(__import__("urllib.parse").parse.unquote(ck["value"]))["id"] == vid
        flush_now(page)
        assert wait_for(page, lambda: any(b["visitor_id"] == vid for b in reqs))
        body = next(b for b in reqs if b["visitor_id"] == vid)
        assert body["attribution"]["ad_id"] == "modeD" and "first_ad_id" not in body["attribution"]
        page.goto(URL + "/store/products/kaban/")                        # same day, same id
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") == vid)
        assert _local_keys(page) == []
        browser.close()


def test_ask_first_then_consent_and_withdraw():
    with sync_playwright() as p:
        browser, context, page, reqs = _mode_page(p, "ask_first")
        page.goto(URL + "/store/")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") is not None)
        day = page.evaluate("window.postclick.visitorId()")
        assert day.startswith("d-") and _local_keys(page) == []
        page.evaluate("window.postclick.consent(true)")
        assert page.evaluate("window.postclick.visitorId()") == day        # the day's id becomes persistent
        assert page.evaluate("[localStorage.getItem('pc_v'), localStorage.getItem('pc_consent')]") == [day, "1"]
        page.goto(URL + "/store/products/kaban/")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") == day)
        page.evaluate("window.postclick.consent(false)")
        assert _local_keys(page) == [] and page.evaluate("window.postclick.visitorId()").startswith("d-")
        browser.close()


def test_without_config_the_page_uses_daily():
    with sync_playwright() as p:
        browser, context, page, reqs = _mode_page(p, None)
        page.goto(URL + "/store/")
        assert wait_for(page, lambda: page.evaluate("window.postclick && window.postclick.visitorId()") is not None, 6000)
        assert page.evaluate("window.postclick.visitorId()").startswith("d-") and _local_keys(page) == []
        flush_now(page)
        assert wait_for(page, lambda: len(reqs) > 0)
        browser.close()
