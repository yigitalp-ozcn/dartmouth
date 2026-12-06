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


def test_scroll_thresholds_hide_show_revisit_and_sanitized_href(captured):
    page, reqs = captured
    page.set_viewport_size({"width": 1000, "height": 800})
    fixture_url = URL + "/scroll-fixture"
    page.route(fixture_url, lambda route: route.fulfill(content_type="text/html", body="""
      <!doctype html><html><head><style>html,body{margin:0;padding:0}body{height:4000px}</style>
      <script defer src='/t.js' data-site='demo'></script></head><body>
      <a id='card' href='/store/products/kaban/?email=private@example.com&utm_source=meta#private'
         onclick='event.preventDefault()'>Kaban</a></body></html>"""))
    page.goto(fixture_url)
    page.wait_for_function("window.postclick && window.postclick.visitorId()")
    for y in (200, 1200, 400, 2200, 3200):
        page.evaluate("y => window.scrollTo(0,y)", y)
        page.wait_for_timeout(150)
    page.evaluate("""() => {
      document.getElementById('card').click();
      Object.defineProperty(document, 'visibilityState', {configurable:true,get:()=>window.__visibility || 'visible'});
      for(var i=0;i<2;i++){
        window.__visibility='hidden';document.dispatchEvent(new Event('visibilitychange'));
        window.__visibility='visible';document.dispatchEvent(new Event('visibilitychange'));
      }
    }""")
    flush_now(page)
    assert wait_for(page, lambda: any(e["type"] == "scroll" and e.get("scroll_pct") == 100
                                     for body in collects(reqs) for e in body["events"]))
    first = [e for body in collects(reqs) for e in body["events"]]
    depths = [e["scroll_pct"] for e in first if e["type"] == "scroll"]
    assert depths == [25, 50, 75, 100]
    pv = next(e for e in first if e["type"] == "page_view")
    assert all(e["props"]["page_view_id"] == pv["props"]["page_view_id"] for e in first)
    click = next(e for e in first if e["type"] == "click")
    assert "email" not in click["props"]["href"] and "#" not in click["props"]["href"]
    assert "utm_source=meta" in click["props"]["href"]
    page.goto(fixture_url)
    page.wait_for_function("window.postclick && window.postclick.visitorId()")
    page.evaluate("window.scrollTo(0,200)")
    page.wait_for_timeout(150)
    flush_now(page)
    assert wait_for(page, lambda: len([e for body in collects(reqs) for e in body["events"] if e["type"] == "page_view"]) == 2)
    pageviews = [e for body in collects(reqs) for e in body["events"] if e["type"] == "page_view"]
    assert pageviews[0]["props"]["page_view_id"] != pageviews[1]["props"]["page_view_id"]


def test_demo_store_legacy_cart_uses_try_catalogue(captured):
    page, reqs = captured
    page.goto(URL + "/store/")
    page.evaluate("localStorage.setItem('ls_cart', JSON.stringify([{id:'kaban',price:89.9,size:'M',qty:2}]))")
    page.goto(URL + "/store/cart/")
    assert "₺5.780" in page.locator("#cart-total").inner_text()
    page.goto(URL + "/store/checkout/")
    page.wait_for_function("window.postclick && window.postclick.visitorId()")
    flush_now(page)
    assert wait_for(page, lambda: any(e["type"] == "begin_checkout" for body in collects(reqs) for e in body["events"]))
    checkout = next(e for body in collects(reqs) for e in body["events"] if e["type"] == "begin_checkout")
    assert checkout["props"]["value"] == 5780 and checkout["props"]["currency"] == "TRY"
    page.evaluate("localStorage.setItem('ls_order_v2', JSON.stringify({value:5780,currency:'TRY'}))")
    page.goto(URL + "/store/thanks/")
    page.wait_for_function("window.postclick && window.postclick.visitorId()")
    flush_now(page)
    assert wait_for(page, lambda: any(e["type"] == "purchase" for body in collects(reqs) for e in body["events"]))
    purchase = next(e for body in collects(reqs) for e in body["events"] if e["type"] == "purchase")
    assert purchase["props"]["value"] == 5780 and purchase["props"]["currency"] == "TRY"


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


# ---------------- recording privacy (api.md "Ingestion": rrweb masking, pc-block, ask_first) ----------------
MASKED = "MASKED-PERSONAL-TEXT-42"
BLOCKED = "BLOCKED-WIDGET-TEXT-77"
VISIBLE = "VISIBLE-HEADLINE-TEXT"
PRIVACY_PAGE = f"""<!doctype html><html><head><script defer src='/t.js' data-site='demo'></script></head><body>
  <h1>{VISIBLE}</h1>
  <p data-pc-mask>{MASKED}</p>
  <div class='pc-block'><span>{BLOCKED}</span></div>
  <a href='mailto:someone@example.com'>someone@example.com</a>
</body></html>"""


def _privacy_page(p, mode):
    browser, context, page, _ = _mode_page(p, mode)
    records = []
    page.on("request", lambda r: records.append(body_of(r)) if r.method == "POST" and r.url.endswith("/record") else None)
    url = URL + "/privacy-fixture"
    page.route(url, lambda route: route.fulfill(content_type="text/html", body=PRIVACY_PAGE))
    page.goto(url)
    page.wait_for_function("window.postclick && window.postclick.visitorId()")
    return browser, page, records


def test_ask_first_sends_no_recording_before_consent_and_one_after():
    with sync_playwright() as p:
        browser, page, records = _privacy_page(p, "ask_first")
        page.wait_for_timeout(1500)
        flush_now(page)
        page.wait_for_timeout(1500)
        assert records == []                                    # no rrweb before consent
        page.evaluate("window.postclick.consent(true)")
        page.wait_for_timeout(500)
        flush_now(page)
        assert wait_for(page, lambda: len(records) > 0)
        assert VISIBLE in "".join(records)                      # the snapshot really was recorded
        browser.close()


def test_recording_masks_pc_mask_and_blocks_pc_block():
    with sync_playwright() as p:
        browser, page, records = _privacy_page(p, "persistent")
        page.wait_for_timeout(800)
        flush_now(page)
        assert wait_for(page, lambda: VISIBLE in "".join(records))
        allrec = "".join(records)
        assert MASKED not in allrec                              # [data-pc-mask] text masked
        assert BLOCKED not in allrec                             # .pc-block subtree not recorded
        assert "someone@example.com" not in allrec               # mailto: text masked
        browser.close()


# ---------------- frustration signals (metrics.md, "Frustration score") ----------------
FR_PAGE = """<!doctype html><html><head><script defer src='/t.js' data-site='demo'></script></head><body>
  <button id='dead'>Hiç</button>
  <button id='live' onclick="var d=document.createElement('p');d.textContent='ok';document.body.appendChild(d)">Değişir</button>
  <button id='net' onclick="fetch('/fr-api/ok')">İstek</button>
  <div id='plain'>Düz metin</div>
  <button id='fail' onclick="fetch('/fr-api/fail?token=SECRET-Q',{method:'POST',body:JSON.stringify({email:'a@b.c'})})">Hata</button>
  <button id='xhr' onclick="var x=new XMLHttpRequest();x.open('GET','/fr-api/missing');x.send()">XHR</button>
  <button id='down' onclick="fetch('/fr-api/down').catch(function(){})">Ağ</button>
</body></html>"""


def _fr_page(page, extra_head=""):
    url = URL + "/fr-fixture"
    page.route(url, lambda route: route.fulfill(content_type="text/html", body=FR_PAGE.replace("</head>", extra_head + "</head>")))
    page.route("**/fr-api/ok", lambda route: route.fulfill(status=200, body="{}"))
    page.route("**/fr-api/fail*", lambda route: route.fulfill(status=500, body='{"error":"x"}'))
    page.route("**/fr-api/missing", lambda route: route.fulfill(status=404, body=""))
    page.route("**/fr-api/down", lambda route: route.abort())
    page.goto(url)
    page.wait_for_function("window.postclick && window.postclick.visitorId()")


def _events(reqs, type_=None):
    return [e for body in collects(reqs) for e in body["events"] if type_ is None or e["type"] == type_]


def test_dead_click_only_without_dom_change_navigation_or_request(captured):
    page, reqs = captured
    _fr_page(page)
    for sel in ("#dead", "#live", "#net", "#plain"):
        page.click(sel)
        page.wait_for_timeout(1300)    # one click per 1 s window: another click's DOM change must not cancel it
    flush_now(page)
    assert wait_for(page, lambda: len(_events(reqs, "click")) >= 4)
    page.wait_for_timeout(300)
    dead = _events(reqs, "dead_click")
    assert len(dead) == 1 and "dead" in dead[0]["selector"]
    assert not _events(reqs, "slow_load")


def test_api_errors_keep_status_method_and_path_only(captured):
    page, reqs = captured
    _fr_page(page)
    for sel in ("#fail", "#xhr", "#down", "#net"):
        page.click(sel)
    page.wait_for_timeout(800)
    flush_now(page)
    assert wait_for(page, lambda: len(_events(reqs, "api_error")) >= 3)
    errs = {e["props"]["path"]: e["props"] for e in _events(reqs, "api_error")}
    assert errs["/fr-api/fail"] == {"status": 500, "method": "POST", "path": "/fr-api/fail", "page_view_id": errs["/fr-api/fail"]["page_view_id"]}
    assert errs["/fr-api/missing"]["status"] == 404 and errs["/fr-api/missing"]["method"] == "GET"
    assert errs["/fr-api/down"]["status"] == 0
    assert "/fr-api/ok" not in errs                      # a 200 is no error
    assert not any("collect" in p or "record" in p for p in errs)   # the tracker's own calls are never counted
    raw = "".join(body for kind, body in reqs if kind == "collect")
    assert "SECRET-Q" not in raw and "a@b.c" not in raw   # never the query string or the request body


def test_slow_load_from_navigation_timing(captured):
    page, reqs = captured
    _fr_page(page, "<script>var t0=Date.now();while(Date.now()-t0<3200){}</script>")
    flush_now(page)
    assert wait_for(page, lambda: len(_events(reqs, "slow_load")) == 1)
    assert _events(reqs, "slow_load")[0]["props"]["load_ms"] >= 3000
