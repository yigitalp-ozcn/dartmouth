"""Live browser acceptance checks. Set E2E_URL and E2E_MODE=sample|live.

Use an isolated DATABASE_URL and DATA_DIR matching the API under test.
Screenshots and a machine-readable result are saved in DATA_DIR/acceptance.
"""
import gzip
import json
import os
from pathlib import Path
import re
import pytest
from playwright.sync_api import sync_playwright, expect
from app.config import DATA_DIR
from app.db import fetchall

URL = os.getenv("E2E_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="E2E_URL requires a running isolated stack")
OUT = DATA_DIR / "acceptance"


def open_panel(page, path):
    response = page.goto(URL + path)
    assert response.status == 200
    page.wait_for_timeout(1200)
    expect(page.locator("main")).to_be_visible()
    assert page.locator("main").inner_text().strip()


def test_panel_navigation_and_real_recording():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width":1440,"height":1000})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        sites = page.request.get(URL + "/api/sites").json()
        if os.getenv("E2E_MODE", "sample") == "sample":
            assert any(s["is_sample"] for s in sites)
            open_panel(page, "/dashboard?site=demo")
            links = page.locator("aside a[href]").evaluate_all("els => els.map(e => e.getAttribute('href'))")
            assert links
            assert not any(re.match(r"/ads(/|\?|$)", h) for h in links)
            assert any(re.match(r"/agent(\?|$)", h) for h in links)
            for href in links:
                open_panel(page, "/dashboard?site=demo")
                page.locator(f'aside a[href="{href}"]').first.click()
                page.wait_for_timeout(1000)
                expect(page.locator("main")).to_be_visible()
                assert page.locator("main").inner_text().strip()
            for path in ["/", "/agent", "/campaigns", "/sessions", "/heatmap", "/compare", "/reports", "/funnel", "/events", "/settings"]:
                open_panel(page, path + "?site=demo")
                page.screenshot(path=str(OUT / (path.strip("/") or "overview")) + ".png", full_page=True)
            page.keyboard.press("Control+k")
            expect(page.get_by_role("dialog")).to_be_visible()
            page.keyboard.press("Escape")
        else:
            assert not sites, "Live acceptance must start with zero sites and no sample seed"
            open_panel(page, "/")  # no site: the panel sends the first visit to onboarding
            page.wait_for_url(re.compile(r"/setup"))
            page.get_by_role("textbox").first.fill(URL + "/store")
            page.get_by_role("button", name="Devam et", exact=True).click()
            page.get_by_role("button", name="Doğru, devam et").click(timeout=40_000)  # crawl card (or fill-by-hand card)
            expect(page.get_by_role("tab", name="Script")).to_have_attribute("aria-selected", "true")
            page.get_by_role("button", name="Kodu ekledim").click()
            page.get_by_text("İlk olay bekleniyor…", exact=True).wait_for()
            sites = page.request.get(URL + "/api/sites").json()
            site = sites[0]["id"]
            evidence = []
            for device, vp in [("desktop", {"width":1440,"height":900}), ("mobile", {"width":390,"height":844})]:
                options = {"viewport":vp, "is_mobile":device == "mobile", "has_touch":device == "mobile"}
                if device == "mobile":
                    options["user_agent"] = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"
                ctx = browser.new_context(**options)
                ctx.add_init_script("sessionStorage.setItem('pc_site', " + json.dumps(site) + ")")
                store = ctx.new_page()
                store.goto(URL + "/store/?ad_id=test123&utm_source=facebook")
                store.wait_for_function("!!window.postclick")
                visitor = store.evaluate("window.postclick.visitor_id")
                store.locator('a[href="/store/products/kaban/"]:visible').first.click()
                store.wait_for_timeout(1000)
                store.locator('.size[data-size="M"]').click()
                store.locator("#add-to-cart").click()
                store.goto(URL + "/store/blog/kis-kombinleri/")
                sentinel = f"mask-{device}-9cf6dc53@example.com"
                store.locator('#newsletter input[type="email"]').fill(sentinel)
                store.wait_for_timeout(800)
                store.locator("#newsletter button").click()
                store.wait_for_timeout(5500)
                store.goto("about:blank")
                store.wait_for_timeout(1500)
                ctx.close()
                sessions = fetchall("SELECT * FROM sessions WHERE site_id=%s AND visitor_id=%s", (site, visitor))
                assert len(sessions) == 1
                session = sessions[0]
                assert session["ad_id"] == "test123" and session["utm_source"] == "facebook"
                assert session["device"] == device and session["has_recording"]
                events = fetchall("SELECT type,ad_id,props,text FROM events WHERE session_id=%s", (session["id"],))
                assert all(e["ad_id"] == "test123" for e in events)
                assert {"page_view", "view_item", "add_to_cart", "form_start", "form_submit"} <= {e["type"] for e in events}
                assert sentinel not in json.dumps(events)
                chunks = fetchall("SELECT path FROM recording_chunks WHERE session_id=%s ORDER BY seq", (session["id"],))
                recording = []
                for chunk in chunks:
                    with gzip.open(chunk["path"], "rt", encoding="utf8") as f:
                        recording.extend(json.load(f))
                assert sentinel not in json.dumps(recording)
                masked = [e for e in recording if e["type"] == 3 and e.get("data", {}).get("source") == 5 and "*" in e["data"].get("text", "")]
                assert masked, "rrweb must contain masked input mutations"
                evidence.append({"session": session["id"], "device":device, "events":len(events), "ad_id":session["ad_id"], "utm_source":session["utm_source"], "masked_mutations":len(masked)})
            page.get_by_text("İlk olay geldi!", exact=True).wait_for(timeout=15000)
            for tab in ["Geliştiriciye gönder", "Shopify tema", "Kendim kuracağım"]:
                page.get_by_role("tab", name=tab, exact=True).click()
            # scope to the active panel: the previous panel may still be visible for a frame after switching
            page.get_by_role("tabpanel", name="Kendim kuracağım").get_by_role("button", name="Kopyala", exact=True).click()
            page.get_by_role("button", name="İleri", exact=True).click()
            page.get_by_role("combobox").select_option("event:form_submit")
            page.get_by_role("button", name="İleri", exact=True).click()
            page.get_by_role("button", name="Geri", exact=True).click()
            page.get_by_role("button", name="İleri", exact=True).click()
            page.get_by_role("button", name="Kopyala", exact=True).click()
            assert "ad_id=" in page.evaluate("navigator.clipboard.readText()")
            page.get_by_role("link", name="Panele git", exact=True).click()
            page.wait_for_timeout(800)
            page.get_by_role("button", name=re.compile("Kurulum")).click()
            page.get_by_text("URL parametrelerini kopyala", exact=True).wait_for()
            page.keyboard.press("Escape")
            (OUT / "attribution-masking.json").write_text(json.dumps(evidence, indent=2), encoding="utf8")
        sessions = page.request.get(URL + "/api/sessions", params={"site": "demo" if os.getenv("E2E_MODE", "sample") == "sample" else site, "limit":500}).json()
        replay_rows = [next(r for r in sessions["rows"] if r["has_recording"])]
        if os.getenv("E2E_MODE", "sample") == "live":
            replay_rows = [r for r in sessions["rows"] if r["has_recording"]]
            assert len(replay_rows) == 2
        for row in replay_rows:
            open_panel(page, "/sessions/" + row["id"])
            page.locator(".rr-player iframe").wait_for(timeout=30000)
            controller = page.locator(".rr-controller")
            before = controller.inner_text()
            controller.locator("button").first.click()
            page.wait_for_timeout(2200)
            assert controller.inner_text() != before
            controller.locator("button").first.click()
            page.screenshot(path=str(OUT / ("replay-" + row["device"] + ".png")), full_page=True)
        (OUT / "browser-errors.json").write_text(json.dumps(errors, indent=2), encoding="utf8")
        assert not errors, errors
        browser.close()


def test_sample_interactions():
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample interaction matrix")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width":1440,"height":1000})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        open_panel(page, "/dashboard?site=demo")
        for card in page.locator('main section[aria-label] button').all():
            card.click()
        page.get_by_role("button", name=re.compile("tema", re.I)).click()
        page.get_by_role("button", name=re.compile("tema", re.I)).click()
        open_panel(page, "/sessions?site=demo")
        for name in ["Öfkeli tıklama", "Hata"]:
            page.get_by_role("button", name=name, exact=True).click()
            page.wait_for_timeout(500)
            page.get_by_role("button", name=name, exact=True).click()
        page.get_by_role("button", name="Sonraki", exact=True).click()
        page.get_by_role("button", name="Önceki", exact=True).click()
        open_panel(page, "/heatmap?site=demo")
        for name in ["Kaydırma", "Masaüstü", "Tıklama", "Mobil"]:
            page.get_by_role("tab", name=name, exact=True).click()
            page.wait_for_timeout(1500)
        open_panel(page, "/reports?site=demo")
        page.get_by_role("link", name="Boş rapor", exact=True).click()
        page.get_by_role("button", name="Kaydet", exact=True).click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_role("textbox").fill("Playwright kabul raporu")
        dialog.get_by_role("button", name="Kaydet", exact=True).click()
        page.wait_for_timeout(600)
        with page.expect_download() as download:
            page.get_by_role("button", name="CSV indir", exact=True).click()
        download.value.save_as(str(OUT / "report.csv"))
        page.get_by_role("button", name="Raporlar", exact=True).click()
        page.get_by_role("link", name="Playwright kabul raporu").click()
        page.get_by_role("button", name="Raporlar", exact=True).click()
        row = page.locator("div").filter(has=page.get_by_role("link", name="Playwright kabul raporu")).filter(has=page.get_by_role("button", name="Sil", exact=True)).last
        row.get_by_role("button", name="Sil", exact=True).click()
        open_panel(page, "/events?site=demo")
        page.get_by_role("button", name="Hedef ekle", exact=True).click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_role("textbox", name="Ad", exact=True).fill("Playwright hedef")
        dialog.get_by_role("textbox", name="Eşleşme", exact=True).fill("acceptance_custom")
        dialog.get_by_role("button", name="Kaydet", exact=True).click()
        page.wait_for_timeout(700)
        row = page.locator("div").filter(has=page.get_by_text("Playwright hedef", exact=True)).filter(has=page.get_by_role("button", name="Düzenle", exact=True)).last
        row.get_by_role("button", name="Düzenle", exact=True).click()
        page.get_by_role("dialog").get_by_role("textbox", name="Ad", exact=True).fill("Playwright düzenlendi")
        page.get_by_role("dialog").get_by_role("button", name="Kaydet", exact=True).click()
        page.wait_for_timeout(500)
        row = page.locator("div").filter(has=page.get_by_text("Playwright düzenlendi", exact=True)).filter(has=page.get_by_role("button", name="Sil", exact=True)).last
        row.get_by_role("button", name="Sil", exact=True).click()
        open_panel(page, "/settings?site=demo")
        for name in ["Hedefler", "Gizlilik", "Takip kodu"]:
            page.get_by_role("tab", name=name, exact=True).click()
        copy_btn = page.get_by_role("tabpanel").get_by_role("button", name="Kodu kopyala", exact=True)
        expect(copy_btn).to_be_visible()          # the tab panel swap settles before the click
        page.wait_for_timeout(300)
        copy_btn.click()
        assert "/t.js" in page.evaluate("navigator.clipboard.readText()")
        page.set_viewport_size({"width":390,"height":844})
        page.get_by_role("button", name="Menü", exact=True).click()
        page.get_by_role("dialog").get_by_role("link", name="Kampanyalar", exact=True).click()
        page.screenshot(path=str(OUT / "mobile-panel.png"), full_page=True)
        assert not errors, errors
        browser.close()


def test_sample_extended_controls():
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Extended controls use the sample scenario")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        main = page.locator("main")

        def choose(label, option):
            page.get_by_role("combobox", name=label, exact=True).click()
            page.get_by_role("option", name=option, exact=True).click()

        open_panel(page, "/campaigns?site=demo")
        for dimension in ["Kaynak", "Reklam kimliği", "Kampanya"]:
            main.get_by_role("tab", name=dimension, exact=True).click()
            header = main.get_by_role("columnheader", name=dimension, exact=True)
            expect(header).to_be_visible()
            for button in main.locator("thead button").all():
                button.click()
                button.click()
            first_link = main.locator("tbody a").first
            expect(first_link).to_be_visible()
            destination = first_link.get_attribute("href")
            first_link.click()
            expect(page).to_have_url(URL + destination)
            expect(main.get_by_role("heading", name="Oturumlar", exact=True)).to_be_visible()
            page.go_back()
            expect(main.get_by_role("heading", name="Kampanyalar", exact=True)).to_be_visible()
        ad = page.get_by_role("combobox", name="Reklam kimliği", exact=True)
        ad.click()
        option = page.get_by_role("option").nth(1)
        identifier = option.inner_text()
        option.click()
        expect(ad).to_contain_text(identifier)
        choose("Reklam kimliği", "Tüm reklam kimlikleri")

        date_button = page.locator("header button").filter(has=page.locator("svg.lucide-calendar-days"))
        for preset in ["Bugün", "Son 7 gün", "Son 14 gün", "Son 30 gün", "Son 90 gün"]:
            date_button.click()
            page.locator('[data-slot="popover-content"]').get_by_role("button", name=preset, exact=True).click()
            expect(date_button).to_have_text(preset)
        date_button.click()
        page.get_by_role("button", name="Özel", exact=True).click()
        calendar = page.locator('[data-slot="calendar"]')
        calendar.locator("nav button").first.click()
        calendar.locator("nav button").last.click()
        calendar.locator("button[data-day]:enabled").first.click()
        page.get_by_role("button", name="Uygula", exact=True).click()
        expect(calendar).to_be_hidden()
        page.get_by_role("combobox", name="Site", exact=True).click()
        page.get_by_role("option").first.click()
        page.get_by_role("button", name=re.compile("Kurulum")).click()
        expect(page.get_by_text("URL parametrelerini kopyala", exact=True)).to_be_visible()
        page.get_by_role("link", name=re.compile("Kurulum sayfasını aç|Kurulum tamamlandı")).click()
        # onboarding wizard (b10f1a3): 4 steps, the install step is "Takip kodu"
        expect(main.get_by_role("listitem").filter(has_text="Takip kodu")).to_be_visible()
        expect(main.get_by_role("heading", level=1)).to_be_visible()

        open_panel(page, "/compare?site=demo")
        for dim in ["Kaynak", "Tarayıcı", "UTM kampanyası"]:
            choose("Satırlar", dim)
        choose("Sütunlar", "Reklam")
        for metric in ["Ziyaretçi", "Olay", "Dönüşüm oranı"]:
            choose("Ölçü", metric)
        goal = page.get_by_role("combobox", name="Hedef", exact=True)
        goal.click()
        page.get_by_role("option").last.click()
        main.locator("tbody td button").first.click()
        expect(page).to_have_url(re.compile(r"/sessions\?"))
        expect(main.get_by_role("heading", name="Oturumlar", exact=True)).to_be_visible()
        main.get_by_role("button", name="Filtreleri temizle", exact=True).click()
        for device in ["Mobil", "Masaüstü", "Tablet", "Tüm cihazlar"]:
            choose("Cihaz", device)
        for outcome in ["Evet", "Hayır", "Hedefe ulaştı mı: hepsi"]:
            choose("Hedefe ulaştı mı", outcome)

        open_panel(page, "/funnel?site=demo")
        for device in ["Mobil", "Masaüstü", "Tümü"]:
            main.get_by_role("tab", name=device, exact=True).click()
        main.get_by_role("link", name="Düşen oturumları aç").click()
        expect(page).to_have_url(re.compile(r"/sessions\?.*not_reached="))
        main.get_by_role("button", name="Filtreyi kaldır").first.click()

        open_panel(page, "/heatmap?site=demo")
        page.get_by_role("combobox", name="Sayfa", exact=True).click()
        page.get_by_role("option").first.click()

        open_panel(page, "/reports?site=demo")
        for preset in main.locator('a.group[href*="r="]').all():
            preset.click()
            expect(main.get_by_role("heading", name="Rapor ayarları")).to_be_visible()
            main.get_by_role("button", name="Raporlar", exact=True).click()
        main.get_by_role("link", name="Boş rapor", exact=True).click()
        settings = main.locator("aside")
        expect(settings.get_by_role("heading", name="Rapor ayarları")).to_be_visible()
        for select in settings.locator("select").all():
            if select.is_disabled():
                continue
            values = select.locator("option").evaluate_all("options => options.map(o => o.value)")
            for value in values:
                select.select_option(value)
                expect(select).to_have_value(value)
        for label in ["Günlük", "Çizgi", "Toplam", "Çubuk"]:
            settings.locator("button").filter(has_text=re.compile("^" + label + "$" )).click()
        main.get_by_role("button", name="Kaydet", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Vazgeç", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_hidden()
        assert not errors, errors
        browser.close()



def test_sample_button_sweep():
    """Click every visible, non-destructive button on every panel page; no 4xx/5xx, console error or empty main."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Button sweep uses the sample scenario")
    skip = re.compile(r"^(Sil|Kaydet|Dışa aktar|Kopyala|Kodu kopyala)$")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        open_panel(page, "/dashboard?site=demo")
        hrefs = page.locator("aside a[href]").evaluate_all("els => [...new Set(els.map(e => e.getAttribute('href')))]")
        clicked = 0
        for href in hrefs:
            path = href if "site=" in href else href + ("&" if "?" in href else "?") + "site=demo"
            open_panel(page, path)
            count = page.locator("main button:visible").count()
            for i in range(count):
                if page.url.split("#")[0] != URL + path:
                    open_panel(page, path)
                buttons = page.locator("main button:visible")
                if i >= buttons.count():
                    break
                b = buttons.nth(i)
                name = (b.get_attribute("aria-label") or b.inner_text() or "").strip()
                if skip.match(name) or not b.is_enabled():
                    continue
                try:
                    b.click(timeout=3000)
                except Exception:
                    continue  # covered by an overlay opened by a previous click
                clicked += 1
                page.wait_for_timeout(250)
                page.keyboard.press("Escape")
            expect(page.locator("main")).to_be_visible()
            assert page.locator("main").inner_text().strip(), f"empty main on {path}"
        assert clicked > 20
        assert not errors, errors
        browser.close()


META_E2E_SITE = "e2e-meta"


def _meta_copy_of_demo(source):
    """A real (non-sample) site whose Meta rows are a copy of the demo account, so the wizard can show them."""
    from app.db import conn
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (META_E2E_SITE,))
        c.execute("INSERT INTO sites (id,name,domain,first_event_at) VALUES (%s,'E2E Meta','e2e.example',now())", (META_E2E_SITE,))
        c.execute("INSERT INTO goals (site_id,name,kind,match,is_primary) VALUES (%s,'Satın alma','event','purchase',true)", (META_E2E_SITE,))
        if source is None:
            return
        c.execute("INSERT INTO meta_connections (site_id,source,token_encrypted,permissions) VALUES (%s,%s,'\\x00'::bytea,'[]')",
                  (META_E2E_SITE, source))
        for t in ("meta_ad_accounts", "meta_campaigns", "meta_adsets", "meta_ads"):
            cols = [r["column_name"] for r in c.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name=%s AND column_name<>'site_id'", (t,)).fetchall()]
            c.execute(f"INSERT INTO {t} (site_id,{','.join(cols)}) SELECT %s,{','.join(cols)} FROM {t} WHERE site_id='demo'",
                      (META_E2E_SITE,))


def _ad_order(page):
    """Ad names in the Meta tree, top to bottom (all sets expanded)."""
    return [t.strip() for t in page.locator("tbody tr td:first-child button.truncate").all_inner_texts()]


def _insights_screens(page):
    """Lost money and measurement audit on the sample site (contracts/design.md)."""
    from app import query as q
    tree = q.meta_campaigns(q.Filters(site="demo"))
    lost = {a["name"]: a["lost_money"] for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]}
    expected_order = sorted(lost, key=lambda n: -lost[n])

    # Genel bakış: lost money card with the tree's total and the top loser
    open_panel(page, "/dashboard?site=demo")
    card = page.get_by_role("region", name="Kaybedilen para")
    card.wait_for()
    expect(card).to_contain_text("En çok kaybettiren")
    expect(card).to_contain_text("Kış kabanı — video")
    total_text = card.get_by_test_id("lost-money-total").inner_text()
    assert "₺" in total_text
    card.get_by_role("button", name="Kaybedilen para nasıl hesaplanır?").hover()
    expect(page.locator("[data-slot=tooltip-content]").last).to_contain_text("diğer reklamların ortalama dönüşümüyle")
    page.screenshot(path=str(OUT / "insights-overview.png"), full_page=True)
    card.get_by_role("link", name="Reklamları gör").click()
    page.wait_for_url(re.compile(r"/campaigns"))

    # Kampanyalar > Meta reklamları > Harcama: loss columns, default sort, info icon, no false cost note
    open_panel(page, "/campaigns?site=demo")
    expect(page.get_by_role("tab", name="Harcama")).to_have_attribute("aria-selected", "true")
    assert page.get_by_text("filtresi açıkken Meta harcaması bölünemez", exact=False).count() == 0
    for name in ["Kaban — mobil", "Kaban — geniş kitle", "Triko — ilgi alanı", "Yeniden pazarlama"]:
        page.get_by_role("button", name=name).click()
    assert _ad_order(page) == expected_order, (_ad_order(page), expected_order)
    tfoot = page.locator("tfoot").inner_text()
    assert total_text in tfoot, (total_text, tfoot)  # overview card total = tree total
    head = page.get_by_role("columnheader", name=re.compile("Kaybedilen para"))
    expect(head).to_have_attribute("aria-sort", "descending")
    page.locator("thead").get_by_role("button", name="Kaybedilen para nasıl hesaplanır?").hover()
    expect(page.locator("[data-slot=tooltip-content]").last).to_contain_text("Reklamların ortalama dönüşümü: %")
    page.screenshot(path=str(OUT / "insights-campaigns.png"), full_page=True)
    # sorting: ascending lost money, then by spend
    page.get_by_role("button", name="Kaybedilen para sütununa göre sırala").click()
    expect(head).to_have_attribute("aria-sort", "ascending")
    assert _ad_order(page)[-1] == expected_order[0]
    page.get_by_role("button", name="Harcama sütununa göre sırala").click()
    expect(page.get_by_role("columnheader", name=re.compile("^Harcama"))).to_have_attribute("aria-sort", "descending")
    page.get_by_role("button", name="Günlük kayıp sütununa göre sırala").click()
    page.get_by_role("button", name="Kaybedilen para sütununa göre sırala").click()
    expect(head).to_have_attribute("aria-sort", "descending")
    # step-by-step sheet
    page.get_by_role("button", name="Kış kabanı — video").click()
    sheet = page.get_by_role("dialog")
    for label in ["Oturum", "Gerçek hedef", "Kıyas oranı", "Beklenen hedef", "Harcama", "Kaybedilen para"]:
        expect(sheet).to_contain_text(label)
    page.wait_for_timeout(400)  # let the sheet finish sliding in
    page.screenshot(path=str(OUT / "insights-ad-sheet.png"), full_page=True)
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)

    # a device filter: cost note appears, loss cells are "—" with an explanation
    open_panel(page, "/campaigns?site=demo&device=mobile")
    page.get_by_text("filtresi açıkken Meta harcaması bölünemez", exact=False).wait_for()
    page.get_by_role("button", name="Kış 2026").wait_for()

    # Ölçüm denetimi
    open_panel(page, "/campaigns?site=demo")
    page.get_by_role("tab", name="Ölçüm denetimi").click()
    page.get_by_text("görüntüleme sonrası dönüşümleri", exact=False).wait_for()
    page.get_by_text("hedefe ulaşan oturum", exact=False).wait_for()
    rows = page.locator("table tbody tr")
    expect(rows.first).to_contain_text("Geri dönen müşteriler")
    expect(rows.first).to_contain_text("Meta fazla sayıyor")
    expect(rows.nth(1)).to_contain_text("Triko")
    expect(rows.nth(1)).to_contain_text("Meta az sayıyor")
    expect(rows.nth(2)).to_contain_text("Tutarlı")
    page.get_by_text("Meta fazla sayıyor", exact=True).first.hover()
    expect(page.locator("[data-slot=tooltip-content]").last).to_contain_text("Events Manager")
    page.mouse.move(0, 0)
    page.wait_for_timeout(400)
    page.get_by_text("Meta az sayıyor", exact=True).first.hover()
    expect(page.locator("[data-slot=tooltip-content]").last).to_contain_text("Pixel")
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / "insights-audit.png"), full_page=True)
    page.get_by_role("tab", name="Harcama").click()
    page.get_by_role("tab", name="Ölçüm denetimi").click()

    # Ayarlar > Hedefler: Meta mapping, change and restore; audit follows
    page.get_by_role("link", name="Eşlemeyi değiştir").first.click()
    page.wait_for_url(re.compile(r"/settings\?.*tab=goals"))
    picker = page.get_by_role("button", name="Satın alma: Meta'daki karşılığı")
    expect(picker).to_contain_text("offsite_conversion.fb_pixel_purchase")
    picker.click()
    expect(page.get_by_role("option", name="omni_purchase")).to_be_visible()
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / "insights-goal-mapping.png"), full_page=True)
    page.get_by_role("option", name="Eşleme yok").click()
    expect(picker).to_contain_text("Eşleme yok")
    page.get_by_text("Kaydedildi").first.wait_for()
    open_panel(page, "/campaigns?site=demo")
    page.get_by_role("tab", name="Ölçüm denetimi").click()
    page.get_by_text("Meta'daki karşılığı seçilmemiş", exact=False).wait_for()
    open_panel(page, "/settings?site=demo&tab=goals")
    picker = page.get_by_role("button", name="Satın alma: Meta'daki karşılığı")
    picker.click()
    page.get_by_placeholder("Olay türü seç ya da yaz").fill("purchase_custom_test")
    page.get_by_role("option", name="“purchase_custom_test” kullan").click()
    expect(picker).to_contain_text("purchase_custom_test")
    picker.click()
    page.get_by_role("option", name="offsite_conversion.fb_pixel_purchase").click()
    expect(picker).to_contain_text("offsite_conversion.fb_pixel_purchase")
    page.get_by_role("link", name=re.compile("Olaylar ve hedefler sayfasına git")).click()
    page.wait_for_url(re.compile(r"/events"))

    # OAuth error_code=200 is explained in Turkish
    open_panel(page, "/settings?site=demo&tab=meta&meta_error=permissions")
    page.get_by_text("Meta izin vermedi", exact=False).first.wait_for()


def test_meta_screens():
    """Every Meta button on the sample site, the wizard's Meta step and disconnect; no browser errors."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample interaction matrix")
    from app.seed.gen import run as reseed
    from app.seed.record import attach
    reseed(verbose=False)  # earlier sweeps edit the demo goals; the Meta story needs the seeded state
    attach(verbose=False)  # as `python -m app.seed` does, so later runs still find recordings
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        # Ayarlar > Meta bağlantısı (sample account)
        open_panel(page, "/settings?site=demo&tab=meta")
        page.get_by_text("Lina Studio Reklam Hesabı").wait_for()
        expect(page.get_by_text("Örnek hesap", exact=True)).to_be_visible()
        # sample accounts show the button; it only explains (see test_live_review_account_empty_total_badge...)
        assert page.get_by_role("button", name="Bağlantıyı kes").count() == 1
        page.get_by_role("button", name="Şimdi senkronize et").click()
        page.get_by_text("Bu örnek sitedir, gerçek hesabını kendi sitende bağla", exact=False).wait_for()  # explained locally, no Meta/API call
        page.get_by_text("3 tamam · 1 kısmi · 0 eksik").wait_for()
        page.get_by_role("button", name="Kopyala").first.click()
        assert "ad_id={{ad.id}}" in page.evaluate("navigator.clipboard.readText()")
        for tab in ["Takip kodu", "Hedefler", "Gizlilik", "Meta bağlantısı"]:
            page.get_by_role("tab", name=tab, exact=True).click()
            page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "meta-settings.png"), full_page=True)

        # Kampanyalar: Meta tree is the default view
        open_panel(page, "/campaigns?site=demo")
        expect(page.get_by_role("tab", name="Meta reklamları")).to_have_attribute("aria-selected", "true")
        page.get_by_role("button", name="Kış 2026").wait_for()
        assert page.get_by_role("link", name="Meta hesabını bağla").count() == 0
        for name in ["Kaban — mobil", "Kaban — geniş kitle", "Triko — ilgi alanı", "Yeniden pazarlama"]:
            page.get_by_role("button", name=name).click()
        page.get_by_role("button", name="Kış kabanı — video").wait_for()
        expect(page.get_by_text("Kısmi", exact=True).first).to_be_visible()
        assert "₺" in page.locator("tfoot").inner_text()
        page.get_by_text("Europe/Istanbul", exact=False).first.wait_for()
        page.screenshot(path=str(OUT / "meta-campaigns.png"), full_page=True)
        page.get_by_role("button", name="Kış 2026").click()
        page.get_by_role("button", name="Kış 2026").click()
        for tab in ["Kaynak", "Kampanya", "Reklam kimliği", "Meta reklamları"]:
            page.get_by_role("tab", name=tab, exact=True).click()
            page.wait_for_timeout(500)
        page.get_by_role("button", name="Kaban — mobil").click()
        page.get_by_role("button", name="Kış kabanı — video").click()
        sheet = page.get_by_role("dialog")
        expect(sheet).to_contain_text("Kaybedilen para hesabı")
        sheet.get_by_role("link", name="Bu reklamın oturumları").click()
        page.wait_for_url(re.compile(r"/sessions\?.*ad_id=120210000000000001"))

        _insights_screens(page)

        # Not connected: page works as before, spend hidden, CTA shown
        _meta_copy_of_demo(None)
        open_panel(page, f"/campaigns?site={META_E2E_SITE}")
        cta = page.get_by_role("link", name="Meta hesabını bağla")
        cta.wait_for()
        assert "/api/meta/connect?site=" + META_E2E_SITE in cta.get_attribute("href")
        assert page.get_by_role("tab", name="Meta reklamları").count() == 0

        # Wizard, Meta step not connected: connect link + skip
        open_panel(page, f"/setup?site={META_E2E_SITE}&step=meta")
        link = page.get_by_role("link", name="Meta hesabını bağla")
        assert "return=setup" in link.get_attribute("href")
        # the Meta step is one card (onboarding, b10f1a3): skipping goes to the panel
        skip = page.get_by_role("link", name=re.compile("Bu adımı atla"))
        assert skip.get_attribute("href").startswith(f"/dashboard?site={META_E2E_SITE}")

        # OAuth error coming back to the wizard is explained in Turkish
        open_panel(page, f"/setup?site={META_E2E_SITE}&step=meta&meta_error=no_ads_read")
        page.get_by_text("ads_read", exact=False).first.wait_for()
        expect(page.get_by_role("alert").filter(has_text="ads_read")).to_contain_text("izni")

        # Wizard with a connected account: link check in the last step
        _meta_copy_of_demo("oauth")
        open_panel(page, f"/setup?site={META_E2E_SITE}&step=meta")
        page.get_by_text("Lina Studio Reklam Hesabı").first.wait_for()
        page.screenshot(path=str(OUT / "meta-wizard.png"), full_page=True)
        page.get_by_role("link", name=re.compile("Panele git")).click()
        page.wait_for_timeout(800)
        # the link check lives in Settings > Meta
        open_panel(page, f"/settings?site={META_E2E_SITE}&tab=meta")
        page.get_by_text("3 tamam · 1 kısmi · 0 eksik").wait_for()
        page.get_by_text("Triko — görsel").first.wait_for()

        # Sync with an unusable token surfaces last_error, then disconnect keeps the data
        open_panel(page, f"/settings?site={META_E2E_SITE}&tab=meta")
        page.get_by_role("button", name="Şimdi senkronize et").click()
        page.get_by_text("Son hata", exact=False).wait_for(timeout=15000)
        panel = page.get_by_role("tabpanel", name="Meta bağlantısı")
        panel.get_by_role("button", name="Bağlantıyı kes").click()
        page.get_by_role("dialog").get_by_role("button", name="Vazgeç").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        panel.get_by_role("button", name="Bağlantıyı kes").click()
        page.get_by_role("dialog").get_by_role("button", name="Bağlantıyı kes").click()
        page.get_by_role("link", name="Meta hesabını bağla").wait_for()
        open_panel(page, f"/campaigns?site={META_E2E_SITE}")
        page.get_by_text("Meta bağlantısı kesik", exact=False).wait_for()

        from app.db import conn
        with conn() as c:
            c.execute("DELETE FROM sites WHERE id=%s", (META_E2E_SITE,))
        (OUT / "meta-browser-errors.json").write_text(json.dumps(errors, indent=2), encoding="utf8")
        assert not errors, errors
        browser.close()


def test_agent_screens():
    """Ajan without LLM_API_KEY: off state (badge, panel, disabled input, no agent bar elsewhere); Turkish 404."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Uses the sample scenario")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "404" not in m.text else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}")
                if r.status >= 400 and "olmayan-sayfa" not in r.url else None)
        if page.request.get(URL + "/api/agent/status", params={"site": "demo"}).json()["mode"] != "off":
            pytest.skip("The stack under test has LLM_API_KEY; this checks the off state")

        open_panel(page, "/agent?site=demo")
        badge = page.get_by_test_id("agent-off")
        expect(badge).to_have_text(re.compile("Ajan kapalı"))
        badge.hover()
        expect(page.locator("[data-slot=tooltip-content]").last).to_contain_text("LLM_API_KEY")
        expect(page.get_by_test_id("agent-off-panel")).to_contain_text("Model anahtarı (LLM_API_KEY) henüz tanımlı değil")
        expect(page.get_by_role("textbox", name="Ajana sor…")).to_be_disabled()
        expect(page.get_by_role("button", name="Sor")).to_be_disabled()
        assert page.get_by_role("button", name="Kış kabanı reklamını incele").count() == 0
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "agent-off.png"), full_page=True)

        open_panel(page, "/campaigns?site=demo")
        page.wait_for_timeout(800)
        assert page.get_by_role("textbox", name="Ajana sor…").count() == 0  # agent bar hidden while off

        r = page.goto(URL + "/olmayan-sayfa")
        assert r.status == 404
        expect(page.get_by_role("heading", name="Sayfa bulunamadı")).to_be_visible()
        page.screenshot(path=str(OUT / "not-found.png"), full_page=True)
        page.get_by_role("link", name="Genel bakış'a dön").click()
        page.wait_for_url(re.compile(r"/(\?.*)?$"))
        page.wait_for_timeout(800)
        assert not errors, errors
        browser.close()


def test_phase1_data_trust():
    """Faz 1: rates with their base and low-data marks, dashed unfinished today, previous period, Meta compare."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        # Genel bakış: changes vs previous period, the conversion card in points, today dashed with its tooltip
        open_panel(page, "/dashboard?site=demo")
        chart = page.get_by_test_id("overview-chart")
        chart.wait_for()
        expect(page.get_by_text("öncekine göre").first).to_be_visible()
        expect(page.get_by_text("puan", exact=False).first).to_be_visible()
        expect(page.get_by_text("Önceki dönem", exact=True).first).to_be_visible()
        expect(page.get_by_text("Bugün (tamamlanmadı)")).to_be_visible()
        chart.scroll_into_view_if_needed()
        box = chart.locator(".recharts-surface").bounding_box()
        page.mouse.move(box["x"] + box["width"] - 20, box["y"] + box["height"] / 2)
        page.mouse.move(box["x"] + box["width"] - 12, box["y"] + box["height"] / 2)
        expect(page.get_by_test_id("partial-tip")).to_contain_text("henüz tamamlanmadı")
        page.screenshot(path=str(OUT / "phase1-overview.png"), full_page=True)

        # Kampanyalar > Meta reklamları with the previous period switched on
        open_panel(page, "/campaigns?site=demo&compare=previous")
        switch = page.get_by_test_id("meta-compare")
        expect(switch).to_have_attribute("aria-checked", "true")
        for name in ["Kaban — mobil", "Kaban — geniş kitle", "Triko — ilgi alanı"]:
            page.get_by_role("button", name=name).click()
        expect(page.get_by_test_id("delta-line").first).to_be_visible()
        expect(page.get_by_test_id("rate-cell").first).to_be_visible()
        expect(page.get_by_test_id("meta-partial-today")).to_be_visible()
        page.screenshot(path=str(OUT / "phase1-campaigns-meta-compare.png"), full_page=True)
        switch.click()
        page.wait_for_timeout(800)
        assert "compare=previous" not in page.url and page.get_by_test_id("delta-line").count() == 0

        # Kampanyalar > UTM: rate cells with numerator / denominator
        open_panel(page, "/campaigns?site=demo")
        page.get_by_role("tab", name="Kampanya", exact=True).click()
        expect(page.get_by_test_id("rate-cell").first).to_contain_text("/")

        # Karşılaştırma: legend, low-data marks on small cells
        open_panel(page, "/compare?site=demo&rows=ad&cols=browser")
        expect(page.get_by_test_id("compare-legend")).to_contain_text("toplanmaz")
        assert page.get_by_test_id("low-data-mark").count() > 0
        page.screenshot(path=str(OUT / "phase1-compare.png"), full_page=True)

        # Huni: each step shows count / previous step count
        open_panel(page, "/funnel?site=demo")
        expect(page.get_by_test_id("funnel-base").first).to_contain_text("/")
        page.screenshot(path=str(OUT / "phase1-funnel.png"), full_page=True)

        # Raporlar: rows carry their sessions; low-data rows are marked
        open_panel(page, "/reports?site=demo")
        page.get_by_text("Kampanyaya göre form gönderimleri").click()
        page.get_by_role("columnheader", name="Oturum").wait_for()
        page.screenshot(path=str(OUT / "phase1-reports.png"), full_page=True)

        browser.close()
    assert not errors, errors


def _phase2_page(p):
    OUT.mkdir(parents=True, exist_ok=True)
    browser = p.chromium.launch()
    page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    return browser, page, errors


def test_phase2_agent_sheet_and_why():
    """Faz 2 with the agent on (stand-in model, tests/e2e_stub_agent.py): agent bar opens the sheet with the context
    label, the label toggles "bağlamsız", a "Neden?" on an overview card sends the on-screen number and shows the
    answer, Neden? on Meta loss / funnel / compare; the Özet card with Ajanla incele."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        if page.request.get(URL + "/api/agent/status", params={"site": "demo"}).json()["mode"] != "llm":
            pytest.skip("needs the agent on (run the API with tests/e2e_stub_agent.py)")
        sent = []
        page.on("request", lambda r: sent.append(json.loads(r.post_data or "{}")) if r.url.endswith("/api/agent/chat") else None)

        # Kampanyalar on mobile: agent bar -> sheet; context label names page, period and filter
        open_panel(page, "/campaigns?site=demo&device=mobile")
        bar = page.get_by_test_id("agent-bar")
        bar.get_by_role("textbox").fill("Bu ekranda en çok ne dikkat çekiyor?")
        bar.get_by_role("textbox").press("Enter")
        sheet = page.get_by_test_id("agent-sheet")
        expect(sheet).to_be_visible()
        label = sheet.get_by_test_id("agent-context")
        expect(label).to_contain_text("Ajan bu ekranı görüyor: Kampanyalar")
        expect(label).to_contain_text("Mobil")
        expect(sheet.get_by_test_id("agent-answer").last).to_contain_text("Oturumlar önceki dönemde", timeout=20000)
        ctx = sent[-1]["context"]
        assert ctx["page"] == "campaigns" and ctx["filters"] == {"device": "mobile"}
        page.screenshot(path=str(OUT / "phase2-agent-sheet.png"))
        label.click()
        expect(label).to_contain_text("Bağlamsız soruluyor")
        sheet.get_by_role("textbox").fill("Genel olarak durum ne?")
        sheet.get_by_role("textbox").press("Enter")
        page.wait_for_timeout(800)
        assert sent[-1]["context"] == {}
        page.keyboard.press("Escape")

        # Genel bakış: Özet card, then "Neden?" on the sessions card with the on-screen change
        open_panel(page, "/dashboard?site=demo")
        card = page.get_by_test_id("summary-card")
        expect(card.get_by_test_id("summary-top_loss")).to_contain_text("En çok kaybettiren reklam")
        expect(card.get_by_test_id("summary-action-investigate")).to_be_visible()
        card.scroll_into_view_if_needed()
        page.screenshot(path=str(OUT / "phase2-summary.png"))
        why = page.locator('[data-testid="why"][title^="Oturum sayısı"]')
        question = why.get_attribute("title")
        assert re.search(r"Oturum sayısı öncekine göre neden %\d+ (düştü|arttı)\?", question), question
        why.click()
        expect(sheet).to_be_visible()
        expect(sheet.get_by_text(question)).to_be_visible()
        expect(sheet.get_by_test_id("agent-answer").last).to_contain_text("Oturumlar önceki dönemde", timeout=20000)
        assert sent[-1]["message"] == question and sent[-1]["context"]["view"] == {"card": "sessions"}
        assert sent[-1]["context"]["page"] == "overview"
        page.screenshot(path=str(OUT / "phase2-why-flow.png"))
        page.keyboard.press("Escape")

        # Neden? on the Meta loss cell, a funnel drop and a comparison cell
        open_panel(page, "/campaigns?site=demo")
        expect(page.get_by_test_id("why").first).to_be_visible()
        assert "kaybettirdi?" in page.get_by_test_id("why").first.get_attribute("title")
        open_panel(page, "/funnel?site=demo")
        assert "adımında oturumların neden" in page.get_by_test_id("why").first.get_attribute("title")
        open_panel(page, "/compare?site=demo")
        cell = page.locator("td.group\/cell").first
        cell.hover()
        assert "hücresinde" in cell.get_by_test_id("why").get_attribute("title")
        browser.close()
    assert not [e for e in errors if "/api/agent/chat" not in e], errors


def test_phase2_agent_off_and_summary():
    """Faz 2 with the agent off: no agent bar, no sheet, no Neden?, no Ajanla incele; the Özet card still works."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        if page.request.get(URL + "/api/agent/status", params={"site": "demo"}).json()["mode"] != "off":
            pytest.skip("needs the agent off")
        open_panel(page, "/dashboard?site=demo")
        card = page.get_by_test_id("summary-card")
        expect(card.get_by_test_id("summary-top_loss")).to_be_visible()
        expect(card.locator("strong").first).to_contain_text("En çok kaybettiren reklam")
        assert card.get_by_test_id("summary-action-investigate").count() == 0
        assert page.get_by_test_id("why").count() == 0 and page.get_by_test_id("agent-bar").count() == 0
        page.screenshot(path=str(OUT / "phase2-agent-off.png"), full_page=True)
        for path in ["/campaigns?site=demo", "/funnel?site=demo", "/compare?site=demo"]:
            open_panel(page, path)
            assert page.get_by_test_id("why").count() == 0
        # the source link keeps site and dates
        open_panel(page, "/dashboard?site=demo")
        href = page.get_by_test_id("summary-top_loss").get_by_role("link").get_attribute("href")
        assert href.startswith("/campaigns?") and "site=demo" in href and "ad_id=" in href
        browser.close()
    assert not errors, errors


def test_phase3_ad_funnel_compare():
    """Faz 3.1: Reklam × huni preset (Meta names, steps in order, x / n), red frames from the pattern test, faded
    low-data cells never framed, the pattern sentence, first-touch switch, and a cell opening the sessions behind it."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        open_panel(page, "/compare?site=demo")
        page.get_by_test_id("preset-ad-funnel").click()
        page.wait_for_url(re.compile(r"rows=ad.*cols=funnel_step.*metric=reach|metric=reach"))
        table = page.locator("table").first
        expect(table.get_by_text("Kış kabanı — video").first).to_be_visible()
        expect(table.get_by_text("Reklamsız / bilinmiyor").first).to_be_visible()
        heads = [t.strip() for t in table.locator("thead th").all_inner_texts()]
        assert heads[1:6] == ["Giriş", "Ürün", "Sepet", "Ödeme", "Satın alma"], heads
        api = page.request.get(URL + "/api/compare", params={"site": "demo", "rows": "ad", "cols": "funnel_step", "metric": "reach"}).json()
        flagged = [c for c in api["cells"] if c["flag"] == "below"]
        assert flagged and all(not c["low_data"] for c in flagged)
        expect(page.locator('[data-flag="below"]')).to_have_count(len(flagged))
        assert page.locator('.opacity-45[data-flag="below"]').count() == 0
        expect(page.get_by_test_id("compare-pattern")).to_contain_text("Bir satırda toplanan kırmızılar reklamı")
        # the video ad's purchase cell reads rate and x / n from the API
        video = next(r["key"] for r in api["rows"] if r["label"] == "Kış kabanı — video")
        cell = next(c for c in api["cells"] if c["row"] == video and c["col"] == "purchase")
        row = table.locator("tbody tr").filter(has_text="Kış kabanı — video")
        expect(row).to_contain_text(f"{cell['numerator']} / {cell['denominator']:,}".replace(",", "."))
        page.screenshot(path=str(OUT / "phase3-ad-funnel.png"), full_page=True)

        # a two-day range: framed cells and faded low-data cells side by side; low-data cells are never framed
        from datetime import date as _d, timedelta as _td
        to = _d.fromisoformat(page.request.get(URL + "/api/overview", params={"site": "demo"}).json()["period"]["to"])
        d0, d1 = str(to - _td(days=2)), str(to - _td(days=1))
        open_panel(page, f"/compare?site=demo&rows=ad&cols=funnel_step&metric=reach&from={d0}&to={d1}")
        short = page.request.get(URL + "/api/compare", params={"site": "demo", "rows": "ad", "cols": "funnel_step",
                                                                "metric": "reach", "from": d0, "to": d1}).json()
        if any(c["low_data"] for c in short["cells"]) and any(c["flag"] for c in short["cells"]):
            expect(page.locator('[data-flag="below"]')).to_have_count(sum(1 for c in short["cells"] if c["flag"]))
            assert page.locator("td .opacity-45").count() >= 1
            assert page.locator('.opacity-45[data-flag="below"]').count() == 0
            page.screenshot(path=str(OUT / "phase3-ad-funnel-short.png"), full_page=True)
        open_panel(page, "/compare?site=demo&rows=ad&cols=funnel_step&metric=reach")

        # first-touch switch changes the request
        page.get_by_role("combobox", name="Atıf").click()
        page.get_by_role("option", name="İlk tıklama").click()
        page.wait_for_url(re.compile(r"attribution=first"))
        expect(page.get_by_text("İlk tıklama: oturum, ziyaretçinin")).to_be_visible()
        page.get_by_role("combobox", name="Atıf").click()
        page.get_by_role("option", name="Son tıklama").click()
        page.wait_for_timeout(800)

        # click the video ad's purchase cell -> Oturumlar for that ad and step, same count as the cell
        row = page.locator("table").first.locator("tbody tr").filter(has_text="Kış kabanı — video")
        row.locator("td").nth(4).locator('[data-flag="below"]').click()
        page.wait_for_url(re.compile(r"/sessions\?.*reached=purchase"))
        assert f"ad_id={video}" in page.url
        expect(page.get_by_text(re.compile(rf"^{cell['numerator']} oturum"))).to_be_visible()
        page.screenshot(path=str(OUT / "phase3-cell-sessions.png"))
        browser.close()
    assert not errors, errors


def test_phase3_report_builder():
    """Faz 3.2: two breakdowns and two measures, the Turkish title, the query information line, rates with x / n,
    previous period, an empty filter that is neither queried nor titled, CSV, and saving as version 2."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        open_panel(page, "/reports?site=demo")
        page.get_by_text("Reklam ve cihaza göre dönüşüm").click()
        title = page.get_by_test_id("report-title")
        expect(title).to_have_text(re.compile(r"^Son 14 günde reklama ve cihaza göre oturumlar ve dönüşüm oranı$"))
        info = page.get_by_test_id("report-info")
        expect(info).to_have_text(re.compile(r"\(İstanbul\) · [\d.]+ oturum · bot \d+, test \d+, sayfasız \d+ hariç · [\d.]+ ms"))
        heads = [h.strip() for h in page.locator("table thead th").all_text_contents()]
        assert heads == ["Reklam", "Cihaz", "Oturum", "Dönüşüm oranı"], heads
        row = page.locator("table tbody tr").filter(has_text="Kış kabanı — video").filter(has_text="Mobil").first
        expect(row).to_contain_text(re.compile(r"%[\d,]+\s*\d+ / [\d.]+"))

        # previous period, then an empty filter: the title stays the same and a note says it is not applied
        aside = page.locator("aside")
        aside.get_by_role("group", name="Karşılaştır").get_by_role("button", name="Önceki dönem").click()
        expect(title).to_contain_text(", önceki dönemle")
        expect(page.get_by_test_id("delta-line").first).to_be_visible()
        before = title.inner_text()
        aside.get_by_role("button", name="Filtre ekle").click()
        expect(aside.get_by_text("Değeri boş filtreler uygulanmaz.")).to_be_visible()
        expect(title).to_have_text(before)
        assert '""' not in before and "kaynak" not in before
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "phase3-report.png"), full_page=True)

        with page.expect_download() as dl:
            page.get_by_role("button", name="CSV indir", exact=True).click()
        path = OUT / "phase3-report.csv"
        dl.value.save_as(str(path))
        head = path.read_text(encoding="utf-8-sig").splitlines()[0]
        assert head == '"Reklam";"Cihaz";"Oturum";"Dönüşüm oranı"', head

        page.get_by_role("button", name="Kaydet", exact=True).click()
        page.get_by_role("dialog").get_by_role("textbox").fill("Faz 3 iki boyutlu rapor")
        page.get_by_role("dialog").get_by_role("button", name="Kaydet", exact=True).click()
        page.wait_for_timeout(600)
        saved = page.request.get(URL + "/api/saved_reports", params={"site": "demo"}).json()
        mine = next(r for r in saved if r["name"] == "Faz 3 iki boyutlu rapor")
        assert mine["spec"]["version"] == 2 and mine["spec"]["breakdown"] == ["ad", "device"]
        assert mine["spec"]["measures"] == ["sessions", "cvr"] and mine["spec"]["filters"] == []
        page.request.delete(URL + f"/api/saved_reports/{mine['id']}")
        browser.close()
    assert not errors, errors


IPHONE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
             "Version/17.5 Mobile/15E148 Safari/604.1")
STORE_AD = "120210000000000001"


def test_phase4_live_journeys_paths():
    """Faz 4: the store browsed in another tab shows up live ("Şu an sitede", list, row → session); the Yolculuk
    Sankey with its note, a node opening its visitors' sessions; the Yollar tree, a node opening the sessions that
    follow its path, and the "Hedeften önce" direction."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    api = os.getenv("E2E_API_URL", "http://127.0.0.1:8411")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        # another tab: a real visit to the demo store from a Meta ad link (an ordinary phone browser, not a bot)
        # the UA is set on the browser, not the context: Chromium sends unload beacons with the browser's own UA
        shop_browser = p.chromium.launch(args=[f"--user-agent={IPHONE_UA}"])
        shop = shop_browser.new_context(user_agent=IPHONE_UA, viewport={"width": 390, "height": 844}).new_page()
        shop.goto(f"{api}/store/?utm_source=facebook&utm_medium=paid_social&ad_id={STORE_AD}")
        shop.wait_for_timeout(1500)
        shop.goto(f"{api}/store/products/kaban/")
        shop.wait_for_timeout(2500)

        open_panel(page, "/dashboard?site=demo")
        live = page.get_by_test_id("live-indicator")
        expect(live).to_contain_text(re.compile(r"Şu an sitede: \d+ kişi \(\d+'\S+ Meta reklamından\)"), timeout=20000)
        page.screenshot(path=str(OUT / "phase4-live-indicator.png"), clip={"x": 240, "y": 100, "width": 1200, "height": 340})
        live.click()
        sheet = page.get_by_test_id("live-sheet")
        # the store strips its /store prefix (data-path-prefix); the list refreshes every 10 seconds
        row = sheet.get_by_test_id("live-row").filter(has_text="Kış kabanı — video").filter(has_text="/products/kaban").first
        expect(row).to_be_visible(timeout=25000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "phase4-live.png"))
        row.click()
        expect(page).to_have_url(re.compile(r"/sessions/[^?]+"))

        # Yolculuk
        open_panel(page, "/journeys?site=demo&level=ad")
        expect(page.get_by_test_id("journey-note")).to_contain_text("farklı cihazlar ayrı kişi sayılır")
        node = page.locator('[data-testid="journey-node"][data-node="last:direct"]')
        expect(node).to_have_count(1)
        expect(page.locator('[data-node="first:ad:120210000000000001"]')).to_have_count(1)
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "phase4-journeys.png"), full_page=True)
        want = page.request.get(URL + "/api/journeys/channels", params={"site": "demo", "level": "ad"}).json()
        direct = next(n for n in want["nodes"] if n["id"] == "last:direct")
        node.locator("text").first.click()
        expect(page).to_have_url(re.compile(r"/sessions\?.*journey=last%3Adirect"))
        expect(page.get_by_text("Yolculuk · Son temas: Doğrudan")).to_be_visible()
        listed = page.request.get(URL + "/api/sessions", params={"site": "demo", "journey": "last:direct", "level": "ad",
                                                                 "limit": 500}).json()
        assert len({r["visitor_id"] for r in listed["rows"]}) == direct["visitors"]
        expect(page.get_by_text(re.compile(rf"^{listed['total']} oturum"))).to_be_visible()

        # Yollar
        open_panel(page, "/funnel?site=demo&tab=paths")
        kaban = page.locator('[data-testid="path-node"][data-path="/products/kaban"][data-depth="1"]')
        expect(kaban).to_be_visible()
        n_text = kaban.inner_text()
        page.screenshot(path=str(OUT / "phase4-paths.png"), full_page=True)
        kaban.get_by_role("button").first.click()
        expect(page.get_by_text("Yol · Oturum başı → /products/kaban")).to_be_visible()
        n = re.search(r"([\d.]+)\s*oturum", n_text).group(1)
        expect(page.get_by_text(re.compile(rf"^{re.escape(n)} oturum"))).to_be_visible()

        open_panel(page, "/funnel?site=demo&tab=paths&direction=backward")
        root = page.locator('[data-testid="path-node"][data-depth="0"]')
        expect(root).to_contain_text("Satın alma")
        expect(page.locator('[data-testid="path-node"][data-path="/checkout"][data-depth="1"]')).to_be_visible()
        cart = page.locator('[data-testid="path-node"][data-path="/cart"][data-depth="2"]')
        expect(cart.get_by_role("button", name="Dalları kapat")).to_have_attribute("aria-expanded", "true")
        expect(page.locator('[data-testid="path-node"][data-depth="3"]').first).to_be_visible()
        page.screenshot(path=str(OUT / "phase4-paths-backward.png"), full_page=True)
        shop_browser.close()
        browser.close()
    assert not [e for e in errors if "/collect" not in e], errors


def test_phase5_privacy():
    """Faz 5: Ayarlar > Gizlilik (mode table, retention, visitor data, protections and storage keys); the retention
    preview when shortening, on a temporary test site holding old sessions (the demo covers only 28 days, less than the
    shortest period; the site is removed afterwards; nothing is saved); a visitor made by a real store visit is downloaded and
    deleted through the dialog; switching to `daily` relabels the visitor card, marks the change day on the chart and
    warns on Yolculuk. The mode is restored afterwards."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    from datetime import datetime, timedelta, timezone
    from app.db import conn, fetchone
    api = os.getenv("E2E_API_URL", "http://127.0.0.1:8411")
    OUT.mkdir(parents=True, exist_ok=True)
    RET = "e2eret"          # temporary test site (removed in finally); never the demo site
    now = datetime.now(timezone.utc)
    with conn() as c, c.transaction():
        c.execute("DELETE FROM sites WHERE id=%s", (RET,))
        c.execute("INSERT INTO sites (id,name,domain,timezone) VALUES (%s,'E2E saklama','e2e-ret.example','Europe/Istanbul')", (RET,))
        for i in range(60):
            age = 100 + i if i < 40 else (40 + i if i < 50 else i - 50)    # 40 older than 90 days, 10 at 90-99, 10 recent
            t0 = now - timedelta(days=age)
            sid, vid = f"e2eret-s{i}", f"e2eret-v{i}"
            c.execute("INSERT INTO visitors (id,site_id,first_seen) VALUES (%s,%s,%s)", (vid, RET, t0))
            c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,page_count,event_count,"
                      "has_recording,has_full_snapshot) VALUES (%s,%s,%s,%s,%s,'direct','mobile',1,2,true,true)",
                      (sid, RET, vid, t0, t0 + timedelta(minutes=1)))
            for k in range(2):
                c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES (%s,%s,%s,%s,%s,'/')",
                          (RET, sid, vid, t0 + timedelta(seconds=k), "page_view" if k == 0 else "click"))
            c.execute("INSERT INTO recording_chunks (session_id,seq,first_ts,path) VALUES (%s,0,%s,'none')", (sid, t0))
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        try:
            open_panel(page, "/settings?site=demo")
            page.get_by_role("tab", name="Gizlilik").click()
            expect(page.get_by_test_id("consent-card")).to_be_visible()
            expect(page.get_by_role("table", name="Modların veriye etkisi")).to_contain_text("Günlük tekil ziyaretçi")
            keys = page.get_by_role("table", name="Tarayıcıda saklanan anahtarlar")
            for k in ("pc_v", "pc_vd", "pc_consent", "pc_sid", "pc_test"):
                expect(keys).to_contain_text(k)
            expect(page.get_by_test_id("rules-card")).to_contain_text("fbclid")
            page.screenshot(path=str(OUT / "phase5-privacy.png"), full_page=True)

            # ---- retention preview (shorter period) on the test site; Kaydet only with the box ticked; not saved
            open_panel(page, f"/settings?site={RET}")
            page.get_by_role("tab", name="Gizlilik").click()
            page.get_by_label("Oturum saklama süresi").select_option("90")
            page.get_by_label("Kayıt saklama süresi").select_option("30")
            prev = page.get_by_test_id("retention-preview")
            expect(prev).to_contain_text("Bu değişiklik", timeout=10000)
            expect(prev).to_contain_text("geri alınamaz")
            want = page.request.get(f"{URL}/api/privacy/retention/preview?site={RET}&retention_days=90&recording_retention_days=30").json()
            assert want == {"sessions": 40, "events": 80, "recordings": 50, "visitors": 40}
            expect(prev).to_contain_text("40 oturumu, 80 olayı ve 50 kaydı silecek")
            save = page.get_by_test_id("retention-card").get_by_role("button", name="Kaydet")
            expect(save).to_be_disabled()
            prev.get_by_label("Anladım, bu veriler silinsin").check()
            expect(save).to_be_enabled()
            page.get_by_test_id("retention-card").screenshot(path=str(OUT / "phase5-retention-preview.png"))
            page.get_by_label("Oturum saklama süresi").select_option("365")
            page.get_by_label("Kayıt saklama süresi").select_option("90")
            expect(prev).to_have_count(0)
            assert fetchone("SELECT count(*) AS n FROM sessions WHERE site_id=%s", (RET,))["n"] == 60     # nothing deleted
            open_panel(page, "/settings?site=demo")
            page.get_by_role("tab", name="Gizlilik").click()

            # ---- a real store visit, then its visitor downloaded and deleted
            shop_browser = p.chromium.launch(args=[f"--user-agent={IPHONE_UA}"])
            shop = shop_browser.new_context(user_agent=IPHONE_UA, viewport={"width": 390, "height": 844}).new_page()
            shop.goto(f"{api}/store/?utm_source=facebook&ad_id={STORE_AD}")
            shop.wait_for_function("window.postclick && window.postclick.visitorId()")
            vid = shop.evaluate("window.postclick.visitorId()")
            shop.goto(f"{api}/store/products/kaban/")
            shop.wait_for_timeout(1200)
            shop_browser.close()
            for _ in range(30):
                if page.request.get(f"{URL}/api/privacy/visitor/{vid}?site=demo").ok:
                    break
                page.wait_for_timeout(500)
            exported = page.request.get(f"{URL}/api/privacy/visitor/{vid}?site=demo").json()
            n_sessions = len(exported["sessions"])
            assert n_sessions >= 1 and exported["sessions"][0]["ad_id"] == STORE_AD

            card = page.get_by_test_id("visitor-card")
            card.get_by_label("Ziyaretçi kimliği").fill(vid)
            with page.expect_download() as dl:
                card.get_by_role("button", name="İndir").click()
            data = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
            assert data["visitor"]["id"] == vid and len(data["sessions"]) == n_sessions
            card.get_by_role("button", name="Sil").click()
            dialog = page.get_by_role("dialog")
            expect(dialog).to_contain_text("Geri alınamaz")
            expect(dialog).to_contain_text(vid)
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "phase5-delete-confirm.png"))
            dialog.get_by_role("button", name="Kalıcı olarak sil").click()
            expect(page.get_by_test_id("visitor-msg")).to_contain_text(f"{n_sessions} oturum")
            expect(page.get_by_test_id("visitor-msg")).to_contain_text("silindi")
            expect(page.get_by_test_id("privacy-log")).to_contain_text("Ziyaretçi silme")
            card.screenshot(path=str(OUT / "phase5-delete-done.png"))
            assert page.request.get(f"{URL}/api/privacy/visitor/{vid}?site=demo").status == 404
            errors[:] = [e for e in errors if f"/api/privacy/visitor/{vid}" not in e]   # the 404 checks above

            # ---- daily mode: label, change line, Yolculuk warning
            page.get_by_role("radio", name=re.compile("Günlük kimlik")).click()
            page.get_by_test_id("consent-card").get_by_role("button", name="Kaydet").click()
            expect(page.get_by_role("dialog")).to_contain_text("karşılaştırılamaz")
            page.get_by_role("button", name="Modu değiştir").click()
            expect(page.get_by_role("dialog")).to_have_count(0)
            open_panel(page, "/dashboard?site=demo")
            expect(page.get_by_text("Günlük tekil ziyaretçi")).to_be_visible(timeout=10000)
            expect(page.get_by_test_id("consent-change-note")).to_contain_text("Onay modu bu tarihte değişti")
            page.wait_for_timeout(500)
            page.screenshot(path=str(OUT / "phase5-daily-overview.png"), full_page=True)
            open_panel(page, "/journeys?site=demo")
            expect(page.get_by_test_id("cross-day-warning")).to_contain_text("günler arasında birleştirilemez")
            expect(page.get_by_test_id("journey-note")).to_have_count(0)
            page.screenshot(path=str(OUT / "phase5-daily-journeys.png"), clip={"x": 0, "y": 0, "width": 1440, "height": 520})
        finally:
            page.request.patch(f"{URL}/api/sites/demo", data={"consent_mode": "persistent"})
            fetchone("UPDATE sites SET consent_mode_changed_at=NULL WHERE id='demo' RETURNING id")
            fetchone("DELETE FROM sites WHERE id=%s RETURNING id", (RET,))
            browser.close()
    assert not [e for e in errors if "/collect" not in e], errors


def test_live_review_history_and_findings_compatibility():
    """Read-only regression: persisted nested content, legacy text and finding-only messages survive reopening."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        page.route("**/api/agent/status*", lambda route: route.fulfill(json={
            "llm": True, "mode": "llm", "model": "test", "ready": False,
            "reason_code": "insufficient_data", "reason": "Az veri"}))
        page.route("**/api/agent/threads?*", lambda route: route.fulfill(json=[{
            "id": "review-history", "title": "Geçmiş biçim testi", "created_at": "2026-01-01T00:00:00Z"}]))
        finding = {"id": 991, "ad_id": None, "ad_name": "Test reklamı", "title": "Kaydedilmiş bulgu",
                   "detail": "Geçmişteki kanıt korunur", "device": None, "rate_ad": .01, "n_ad": 100,
                   "rate_cmp": .05, "n_cmp": 100, "p_value": .01, "lost_per_day": 10,
                   "evidence": [], "action": "Ödeme adımını incele", "status": "approved"}
        page.route("**/api/agent/threads/review-history*", lambda route: route.fulfill(json={"messages": [
            {"role": "user", "content": {"text": "Kayıtlı soru", "context": {"page": "overview"}}},
            {"role": "assistant", "content": {"text": "Kayıtlı yanıt"}},
            {"role": "assistant", "content": {"finding_id": 991, "finding": finding}},
            {"role": "assistant", "content": "Eski metin biçimi"},
            {"role": "assistant", "text": "Üst düzey eski metin"},
            {"role": "assistant", "content": {"unexpected": {"value": 1}}},
        ]}))
        open_panel(page, "/agent?site=demo")
        page.get_by_role("button", name="Geçmiş biçim testi", exact=True).click()
        for text in ["Kayıtlı soru", "Kayıtlı yanıt", "Kaydedilmiş bulgu", "Eski metin biçimi", "Üst düzey eski metin"]:
            expect(page.get_by_text(text, exact=True)).to_be_visible()
        expect(page.get_by_text("[object Object]", exact=True)).to_have_count(0)
        # Reopening uses the same adapter, rather than relying on the streamed message state.
        page.get_by_role("button", name="Yeni sohbet", exact=True).click()
        page.get_by_role("button", name="Geçmiş biçim testi", exact=True).click()
        expect(page.get_by_role("heading", name="Kaydedilmiş bulgu")).to_be_visible()
        page.screenshot(path=str(OUT / "review-chat-history.png"), full_page=True)
        browser.close()
    assert not errors, errors


def test_live_review_paths_render_api_depth_and_reset_collapse():
    """Every returned path node is initially rendered; changing the tree restores the full selected depth."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    def node_count(node):
        return 1 + sum(node_count(child) for child in node["children"])
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        open_panel(page, "/funnel?site=demo&tab=paths&steps=4")
        tree = page.request.get(URL + "/api/paths", params={"site": "demo", "steps": 4}).json()
        expect(page.get_by_test_id("path-node")).to_have_count(node_count(tree["root"]))
        root = page.locator('[data-testid="path-node"][data-depth="0"]')
        root.get_by_role("button", name="Dalları kapat").click()
        expect(page.get_by_test_id("path-node")).to_have_count(1)
        expect(root.get_by_test_id("path-collapsed-badge")).to_have_text(f"{len(tree['root']['children'])} dal kapalı")
        expect(root.get_by_role("button", name="Dalları aç")).to_have_attribute("aria-expanded", "false")
        page.get_by_label("Adım", exact=True).select_option("5")
        tree = page.request.get(URL + "/api/paths", params={"site": "demo", "steps": 5}).json()
        expect(page.get_by_test_id("path-node")).to_have_count(node_count(tree["root"]))
        # The wide tree scrolls inside its section, never widening the document.
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(OUT / "review-paths-all-levels.png"), full_page=True)
        browser.close()
    assert not errors, errors


def test_live_review_docked_agent_mobile_and_context():
    """The desktop helper never blocks the page; small screens retain the modal, without document overflow."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        page.route("**/api/agent/status*", lambda route: route.fulfill(json={
            "llm": True, "mode": "llm", "model": "test", "ready": True, "reason_code": None}))
        page.route("**/api/agent/chat", lambda route: route.fulfill(content_type="text/event-stream", body=
            'event: text\ndata: {"delta":"Yerel arayüz test yanıtı"}\n\nevent: done\ndata: {}\n\n'))
        seen_suggestions = []
        page.on("request", lambda request: seen_suggestions.append(request.url) if "/api/agent/suggestions?" in request.url else None)
        open_panel(page, "/dashboard?site=demo")
        bar = page.get_by_test_id("agent-bar")
        bar.get_by_role("textbox").fill("Bu ekranı açık tut")
        bar.get_by_role("textbox").press("Enter")
        sheet = page.get_by_test_id("agent-sheet")
        expect(sheet).to_have_attribute("data-mode", "docked")
        expect(sheet.get_by_test_id("agent-answer")).to_contain_text("Yerel arayüz test yanıtı")
        expect(page.locator('[data-slot="sheet-overlay"]')).to_have_count(0)
        # This ordinary page control remains actionable while the helper is open.
        bar.get_by_role("textbox").click()
        before = page.evaluate("scrollY")
        page.mouse.move(600, 600)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(150)
        assert page.evaluate("scrollY") > before
        page.screenshot(path=str(OUT / "review-agent-docked.png"), full_page=True)
        page.keyboard.press("Escape")
        expect(sheet).to_have_count(0)
        for width in (1023, 390):
            page.set_viewport_size({"width": width, "height": 844})
            open_panel(page, "/dashboard?site=demo")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            live = page.get_by_test_id("live-indicator")
            box = live.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= width
            bar.get_by_role("textbox").fill("Mobil panel")
            bar.get_by_role("textbox").press("Enter")
            expect(sheet).to_have_attribute("data-mode", "modal")
            expect(page.locator('[data-slot="sheet-overlay"]')).to_have_count(1)
            page.keyboard.press("Escape")
            expect(sheet).to_have_count(0)
        page.set_viewport_size({"width": 1440, "height": 1000})
        open_panel(page, "/settings?site=demo")
        expect(bar).to_have_count(0)
        # Each heatmap choice is sent in the suggestions request, and is part of its cache key.
        open_panel(page, "/heatmap?site=demo")
        first = page.get_by_role("combobox", name="Sayfa", exact=True)
        first.click()
        options = page.get_by_role("option")
        if options.count() > 1:
            chosen = options.nth(1).inner_text().split()[0]
            options.nth(1).click()
            page.wait_for_timeout(500)
            from urllib.parse import parse_qs, urlparse
            assert any(parse_qs(urlparse(url).query).get("path") == [chosen] and
                       parse_qs(urlparse(url).query).get("page") == ["heatmap"] for url in seen_suggestions)
        else:
            page.keyboard.press("Escape")
        browser.close()
    assert not errors, errors


def test_live_review_account_empty_total_badge_and_heatmap_groups():
    """Read-only response fixtures cover configuration errors and composite heatmap identities."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        status = page.request.get(URL + "/api/meta/status", params={"site": "demo"}).json()
        status.update(connected=True, source="oauth", account=None)
        page.route("**/api/meta/status*", lambda route: route.fulfill(json=status))
        open_panel(page, "/campaigns?site=demo")
        expect(page.get_by_role("heading", name="Reklam hesabı seçilmedi")).to_be_visible()
        expect(page.get_by_role("link", name="Reklam hesabını seç")).to_have_attribute("href", re.compile(r"/settings\?.*tab=meta"))
        page.unroute("**/api/meta/status*")
        compare = page.request.get(URL + "/api/compare", params={"site": "demo"}).json()
        compare["total"].update(sessions=1, denominator=1, goal_sessions=0, numerator=0, rate=0, low_data=True)
        page.route("**/api/compare?*", lambda route: route.fulfill(json=compare))
        open_panel(page, "/compare?site=demo")
        expect(page.get_by_test_id("compare-grand-total").get_by_text("Az veri", exact=True)).to_be_visible()
        pages = page.request.get(URL + "/api/heatmap/pages", params={"site": "demo"}).json()
        assert pages, "sample fixture must contain heatmap pages"
        heat = page.request.get(URL + "/api/heatmap/clicks", params={"site": "demo", "path": pages[0]["path"], "device": "desktop"}).json()
        heat.update(total=2, elements=[
            {"key": "kaban", "selector": "a.product-card", "text": "Kış Kabanı ₺2.890", "href": "/products/kaban", "clicks": 1, "rage": 0, "x": 100, "y": 200},
            {"key": "triko", "selector": "a.product-card", "text": "Triko Kazak ₺1.490", "href": "/products/triko", "clicks": 1, "rage": 0, "x": 300, "y": 200},
        ])
        page.route("**/api/heatmap/clicks?*", lambda route: route.fulfill(json=heat))
        open_panel(page, "/heatmap?site=demo&device=desktop")
        listing = page.get_by_role("heading", name="En çok tıklanan öğeler").locator("..")
        expect(listing.locator("ol > li")).to_have_count(2)
        expect(listing.get_by_text("“Kış Kabanı ₺2.890”", exact=True)).to_be_visible()
        expect(listing.get_by_text("“Triko Kazak ₺1.490”", exact=True)).to_be_visible()
        page.screenshot(path=str(OUT / "review-heatmap-distinct-groups.png"), full_page=True)
        open_panel(page, "/settings?site=demo&tab=meta")
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.get_by_role("button", name="Bağlantıyı kes", exact=True).click()
        expect(page.get_by_text("Bu örnek sitedir, gerçek hesabını kendi sitende bağla.", exact=True)).to_be_visible()
        assert not any("/api/meta/disconnect" in url or "/api/meta/connect?" in url for url in requests)
        browser.close()
    assert not errors, errors


def test_live_review_compare_grand_total_low_data_boundary():
    """The grand total shows 'Az veri' for 0 and 29 sessions and not for 30 (LOW_DATA_MIN)."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        base = page.request.get(URL + "/api/compare", params={"site": "demo"}).json()
        state = {}
        page.route("**/api/compare?*", lambda route: route.fulfill(json={**base, "total": state["total"]}))
        for n, shown in ((0, True), (29, True), (30, False)):
            state["total"] = {**base["total"], "sessions": n, "denominator": n, "goal_sessions": 0, "numerator": 0,
                              "rate": 0, "value": 0, "visitors": n, "events": 0, "low_data": n < 30}
            open_panel(page, "/compare?site=demo")
            if n == 0:  # no sessions at all: the page shows its empty state, not a table (the API says low_data=true)
                expect(page.get_by_text("Karşılaştırılacak veri yok", exact=True)).to_be_visible()
                expect(page.get_by_test_id("compare-grand-total")).to_have_count(0)
                continue
            badge = page.get_by_test_id("compare-grand-total").get_by_text("Az veri", exact=True)
            expect(badge).to_have_count(1 if shown else 0)
        browser.close()
    assert not errors, errors


def test_live_review_375_no_overflow_and_1024_docked_content_clickable():
    """375 px has no horizontal overflow; exactly 1024 px docks the agent panel and the page behind it stays usable."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("requires the isolated sample fixture")
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        page.route("**/api/agent/status*", lambda route: route.fulfill(json={
            "llm": True, "mode": "llm", "model": "test", "ready": True, "reason_code": None}))
        page.route("**/api/agent/chat", lambda route: route.fulfill(content_type="text/event-stream", body=
            'event: text\ndata: {"delta":"Yerel arayüz test yanıtı"}\n\nevent: done\ndata: {}\n\n'))
        for width in (375, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for path in ("/", "/campaigns", "/compare"):
                open_panel(page, path + "?site=demo")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, path)
        page.set_viewport_size({"width": 1024, "height": 800})
        open_panel(page, "/dashboard?site=demo")
        bar = page.get_by_test_id("agent-bar")
        bar.get_by_role("textbox").fill("Bu ekranı açık tut")
        bar.get_by_role("textbox").press("Enter")
        sheet = page.get_by_test_id("agent-sheet")
        expect(sheet).to_have_attribute("data-mode", "docked")
        expect(page.locator('[data-slot="sheet-overlay"]')).to_have_count(0)
        expect(sheet.get_by_test_id("agent-answer")).to_contain_text("Yerel arayüz test yanıtı")
        # A real page link (not the agent input) receives the click while the panel is open.
        link = page.locator('main a[href*="/campaigns"], nav a[href*="/campaigns"], aside:not([data-testid="agent-sheet"]) a[href*="/campaigns"]').first
        expect(link).to_be_visible()
        box = link.bounding_box()
        assert box
        hit = page.evaluate("([x, y]) => !document.querySelector('[data-testid=\"agent-sheet\"]').contains(document.elementFromPoint(x, y))",
                            [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        assert hit
        link.click()
        page.wait_for_url(re.compile(r"/campaigns"))
        browser.close()
    assert not errors, errors


def test_final_faz0_screens():
    """Faz 0: rates with their base, Reports agent bar and dashed today, funnel breakdown states,
    keyboard journey nodes, translated close button, privacy masking notes, no shadows in the dark theme."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    ratio = re.compile(r"\d[\d.]* / \d[\d.]*")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        page.route("**/api/agent/status*", lambda route: route.fulfill(json={
            "llm": True, "mode": "llm", "model": "test", "ready": True, "reason_code": None}))

        open_panel(page, "/dashboard?site=demo")
        base = page.get_by_test_id("kpi-base").first
        expect(base).to_have_text(ratio)                                  # Kayıt oranı: recorded / sessions
        # dark theme (default): no element carries a box-shadow
        assert page.evaluate("document.documentElement.classList.contains('dark')")
        # Tailwind rings are box-shadows with no offset and no blur (0 0 0 Npx): outlines, not elevation
        shadowed = page.evaluate(r"""[...document.querySelectorAll('main *')].filter(e => {
          const s = getComputedStyle(e).boxShadow;
          return s !== 'none' && s.split(/,(?![^(]*\))/).some(l => !/rgba\(0, 0, 0, 0\)/.test(l) && !/0px 0px 0px [\d.]+px\s*$/.test(l.trim()));
        }).length""")
        assert shadowed == 0, shadowed
        page.screenshot(path=str(OUT / "faz0-overview.png"), full_page=True)

        open_panel(page, "/sessions?site=demo")
        expect(page.get_by_test_id("sessions-recording-rate")).to_contain_text(ratio)

        open_panel(page, "/reports?site=demo")
        expect(page.get_by_test_id("agent-bar")).to_be_visible()          # Reports now has the agent bar
        page.get_by_role("link").filter(has_text=re.compile("Raporu aç")).first.click()
        page.wait_for_timeout(1500)
        expect(page.get_by_test_id("report-info")).to_be_visible()
        if page.get_by_test_id("report-partial").count():
            expect(page.get_by_test_id("report-partial")).to_be_visible()
        page.screenshot(path=str(OUT / "faz0-report.png"), full_page=True)

        open_panel(page, "/funnel?site=demo")
        for tid in ("funnel-by-device", "funnel-by-ad"):
            tbl = page.get_by_test_id(tid)
            tbl.wait_for()
            text = tbl.inner_text()
            assert ratio.search(text) or "Az veri" in text or "veri yok" in text.lower(), (tid, text[:200])
        page.screenshot(path=str(OUT / "faz0-funnel.png"), full_page=True)

        open_panel(page, "/heatmap?site=demo")
        page.wait_for_timeout(1000)
        if page.get_by_test_id("heat-share").count():
            expect(page.get_by_test_id("heat-share").first).to_contain_text(ratio)
        page.screenshot(path=str(OUT / "faz0-heatmap.png"), full_page=True)

        open_panel(page, "/journeys?site=demo")
        node = page.get_by_test_id("journey-node").first
        node.wait_for()
        node.focus()
        page.keyboard.press("Enter")
        page.wait_for_url(re.compile(r"/sessions\?.*journey="))

        open_panel(page, "/settings?site=demo&tab=privacy")
        expect(page.get_by_test_id("mask-howto")).to_contain_text("data-pc-mask")
        expect(page.get_by_test_id("rules-card")).to_contain_text("pc-block")
        page.screenshot(path=str(OUT / "faz0-privacy.png"), full_page=True)

        open_panel(page, "/dashboard?site=demo")
        page.get_by_test_id("live-indicator").click()
        sheet = page.get_by_test_id("live-sheet")
        expect(sheet).to_be_visible()
        expect(sheet.get_by_role("button", name="Kapat")).to_be_visible()  # "Close" translated
        assert "Close" not in sheet.inner_text()
        browser.close()
    assert not errors, errors


def test_final_faz1_frustration_and_impact():
    """Faz 1: Zorlanma column and filter, session signal breakdown, Meta tree column, comparison metric and the
    impact card from session signals, funnel drops, Reklam × huni cells, heatmap elements and the Events list."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)

        def impact_sheet():
            sheet = page.get_by_test_id("impact-sheet")
            expect(sheet).to_be_visible()
            expect(sheet.get_by_test_id("impact-body")).to_contain_text("Bu davranışı yaşayan", timeout=15000)
            sig, not_sig = sheet.get_by_test_id("impact-significant"), sheet.get_by_test_id("impact-not-significant")
            assert sig.count() + not_sig.count() == 1
            if not_sig.count():                       # no amount unless the difference is significant
                assert sheet.get_by_test_id("impact-loss").count() == 0
            return sheet

        # Sessions: column + filter through the UI
        open_panel(page, "/sessions?site=demo")
        expect(page.get_by_role("columnheader").filter(has_text=re.compile("Zorlanma", re.I)).first).to_be_visible()
        page.get_by_test_id("frustration-filter").click()
        page.get_by_role("option", name="Zorlanan (puan 30+)", exact=True).click()
        page.wait_for_timeout(1500)
        assert "frustrated=true" in page.url
        scores = [int(t) for t in page.get_by_test_id("frustration-score").all_inner_texts()]
        assert scores and all(s >= 30 for s in scores), scores
        page.screenshot(path=str(OUT / "faz1-sessions.png"), full_page=True)

        # Session detail: breakdown + impact card from a signal
        page.locator("tbody tr").first.click()
        panel = page.get_by_test_id("frustration-panel")
        expect(panel).to_be_visible(timeout=15000)
        expect(panel.get_by_test_id("frustration-signal").first).to_be_visible()
        expect(panel).to_contain_text("+")
        panel.get_by_test_id("impact-open").first.click()
        impact_sheet()
        page.screenshot(path=str(OUT / "faz1-session-impact.png"), full_page=True)
        page.keyboard.press("Escape")

        # Meta tree: frustrated share column
        open_panel(page, "/campaigns?site=demo")
        expect(page.get_by_role("columnheader").filter(has_text=re.compile("Zorlanan oturum", re.I)).first).to_be_visible()
        expect(page.get_by_test_id("frustrated-share").first).to_be_visible()
        page.screenshot(path=str(OUT / "faz1-campaigns.png"), full_page=True)

        # Comparison: frustration metric, then Reklam × huni cell impact
        open_panel(page, "/compare?site=demo&rows=ad&cols=device&metric=frustration")
        expect(page.get_by_test_id("compare-legend")).to_contain_text("zorlanan")
        expect(page.get_by_test_id("compare-grand-total")).to_contain_text("%")
        page.screenshot(path=str(OUT / "faz1-compare-frustration.png"), full_page=True)
        open_panel(page, "/compare?site=demo&rows=ad&cols=funnel_step&metric=reach")
        cell_btn = page.get_by_test_id("impact-open").first
        cell_btn.locator("xpath=ancestor::td").hover()
        cell_btn.click()
        impact_sheet()
        page.screenshot(path=str(OUT / "faz1-compare-impact.png"), full_page=True)
        page.keyboard.press("Escape")

        # Funnel drop, heatmap element, Events list
        for path, name in (("/funnel?site=demo", "funnel"), ("/heatmap?site=demo", "heatmap"), ("/events?site=demo", "events")):
            open_panel(page, path)
            btn = page.get_by_test_id("impact-open").first
            expect(btn).to_be_visible(timeout=15000)
            btn.click()
            impact_sheet()
            page.screenshot(path=str(OUT / f"faz1-{name}-impact.png"), full_page=True)
            page.keyboard.press("Escape")
        browser.close()
        assert not errors, errors


def test_final_faz2_moments_summary_errors_bell_compare():
    """Faz 2: moment markers (seek and "Sadece önemli anlar"), "Özetle" with the stub model, the Hatalar page through to
    its impact card and the filtered sessions, the alert bell, and the heatmap "Karşılaştır" mode."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    from app.db import conn
    OUT.mkdir(parents=True, exist_ok=True)
    sid = fetchall("SELECT s.id FROM sessions s WHERE s.site_id='demo' AND EXISTS (SELECT 1 FROM events e WHERE "
                   "e.session_id=s.id AND e.type IN ('js_error','rage_click')) AND EXISTS (SELECT 1 FROM recording_chunks r "
                   "WHERE r.session_id=s.id) ORDER BY s.started_at DESC LIMIT 1")[0]["id"]
    with conn() as c:
        c.execute("DELETE FROM session_summaries WHERE session_id=%s", (sid,))
        c.execute("DELETE FROM alerts WHERE site_id='demo' AND key='e2e'")
        c.execute("INSERT INTO alerts (site_id,kind,key,bucket,data) VALUES ('demo','frustration_spike','e2e','e2e',"
                  "'{\"rate\": 0.42, \"baseline\": 0.1, \"affected\": 21, \"base\": 50}'::jsonb)")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)
        agent_on = page.request.get(URL + "/api/agent/status", params={"site": "demo"}).json()["mode"] == "llm"

        # Session detail: markers, seek, the switch, Özetle
        open_panel(page, f"/sessions/{sid}?site=demo")
        strip = page.get_by_test_id("moments-strip")
        expect(strip).to_be_visible(timeout=20000)
        markers = strip.get_by_test_id("moment-marker")
        assert markers.count() >= 2
        kinds = set(markers.evaluate_all("els => els.map(e => e.dataset.kind)"))
        assert kinds & {"frustration", "error"}, kinds
        page.wait_for_timeout(1500)
        before = page.locator(".rr-timeline__time").first.inner_text()
        target = strip.locator("[data-kind=error], [data-kind=frustration]").last
        target.click()
        page.wait_for_timeout(1200)
        assert page.locator(".rr-timeline__time").first.inner_text() != before
        page.get_by_test_id("moments-only").check()
        expect(page.get_by_test_id("moments-only")).to_be_checked()
        if agent_on:
            page.get_by_test_id("summary-create").click()
            expect(page.get_by_test_id("summary-text")).to_contain_text("Ziyaretçi", timeout=20000)
            expect(page.get_by_test_id("session-summary")).to_contain_text("metrik değildir")
        else:
            assert page.get_by_test_id("session-summary").count() == 0     # hidden while the agent is off
        page.screenshot(path=str(OUT / "faz2-session-moments.png"), full_page=True)

        # Hatalar: menu entry under Oturumlar, groups, impact card, filtered sessions
        open_panel(page, "/sessions?site=demo")
        nav = page.locator("nav a")
        labels = [t.strip() for t in nav.all_inner_texts()]
        assert labels.index("Hatalar") == labels.index("Oturumlar") + 1, labels
        nav.filter(has_text="Hatalar").first.click()
        group = page.get_by_test_id("error-group").first
        expect(group).to_be_visible(timeout=15000)
        expect(page.get_by_test_id("errors-summary")).to_contain_text("oturumda en az bir hata")
        expect(group).to_contain_text("/")
        page.screenshot(path=str(OUT / "faz2-errors.png"), full_page=True)
        group.get_by_test_id("impact-open").click()
        sheet = page.get_by_test_id("impact-sheet")
        expect(sheet.get_by_test_id("impact-body")).to_contain_text("Bu davranışı yaşayan", timeout=15000)
        if sheet.get_by_test_id("impact-not-significant").count():
            assert sheet.get_by_test_id("impact-loss").count() == 0
        page.screenshot(path=str(OUT / "faz2-errors-impact.png"), full_page=True)
        page.keyboard.press("Escape")
        n_group = int(re.sub(r"\D", "", group.locator("p.text-lg").inner_text()))
        group.get_by_test_id("error-sessions").click()
        page.wait_for_url(re.compile(r"error_group="), timeout=15000)
        expect(page.get_by_text(re.compile(r"Hata grubu ·"))).to_be_visible()
        page.wait_for_timeout(1500)
        count_text = page.locator("main").inner_text()
        assert f"{n_group} oturum" in count_text.replace(".", ""), count_text[:400]
        page.screenshot(path=str(OUT / "faz2-errors-sessions.png"), full_page=True)

        # Alert bell
        bell = page.get_by_test_id("alert-bell")
        expect(page.get_by_test_id("alert-unread")).to_be_visible()
        bell.click()
        lst = page.get_by_test_id("alert-list")
        expect(lst).to_contain_text("Zorlanma artışı")
        expect(lst).to_contain_text("%42")
        page.wait_for_timeout(600)                                    # popover fade-in
        page.screenshot(path=str(OUT / "faz2-alerts.png"))
        lst.get_by_role("button", name="Tümünü okundu say").click()
        expect(page.get_by_test_id("alert-unread")).to_have_count(0, timeout=10000)
        page.keyboard.press("Escape")

        # Heatmap: Karşılaştır
        open_panel(page, "/heatmap?site=demo")
        page.get_by_role("tab", name="Karşılaştır").click()
        cmp = page.get_by_test_id("heatmap-compare")
        expect(cmp.get_by_test_id("compare-row").first).to_be_visible(timeout=30000)
        expect(cmp.get_by_test_id("compare-b")).to_contain_text("Diğer tüm trafik")
        rate = cmp.get_by_test_id("rate-click-a").first.inner_text()
        assert "%" in rate and "/" in rate, rate                      # rate with its numerator / denominator
        assert cmp.get_by_test_id("compare-significant").count() >= 1
        page.screenshot(path=str(OUT / "faz2-heatmap-compare.png"), full_page=True)
        browser.close()
    with conn() as c:
        c.execute("DELETE FROM alerts WHERE site_id='demo' AND key='e2e'")
    assert not errors, errors


def test_final_faz3_visitor_quality():
    """Faz 3: the Kalite column and filter on Oturumlar, the quality line in session detail, the quality columns of the
    Meta tree, quality in Şu an sitede, Ayarlar > Kalite modeli (sample label, calibration, history, retrain) and the
    drift alert in the bell."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    from datetime import datetime, timedelta, timezone
    from app.db import conn
    OUT.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    live_id = "e2e-faz3-live"
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE id=%s", (live_id,))
        c.execute("INSERT INTO sessions (id,site_id,visitor_id,started_at,ended_at,source,device,browser,page_count,"
                  "landing_path) VALUES (%s,'demo','e2e-v',%s,%s,'direct','mobile','Safari',1,'/products/kaban')",
                  (live_id, now - timedelta(seconds=95), now))
        c.execute("INSERT INTO events (site_id,session_id,visitor_id,ts,type,path) VALUES ('demo',%s,'e2e-v',%s,"
                  "'page_view','/products/kaban')", (live_id, now - timedelta(seconds=95)))
        c.execute("DELETE FROM alerts WHERE site_id='demo' AND kind='quality_drift' AND key='e2e'")
        c.execute("INSERT INTO alerts (site_id,kind,key,bucket,data) VALUES ('demo','quality_drift','e2e','e2e',"
                  "'{\"model_version\": 1, \"sessions\": 900, \"expected_goals\": 40.2, \"actual_goals\": 71, \"days\": 7}'::jsonb)")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)

            # Oturumlar: column and the "Kaliteli" filter
            open_panel(page, "/sessions?site=demo")
            expect(page.get_by_test_id("quality-score").first).to_be_visible(timeout=20000)
            all_total = page.request.get(URL + "/api/sessions", params={"site": "demo", "limit": 1}).json()["total"]
            page.get_by_test_id("quality-filter").click()
            page.get_by_role("option", name="Kaliteli", exact=True).click()
            page.wait_for_url(lambda u: "quality=high" in u)
            expect(page.get_by_test_id("quality-score").first).to_be_visible(timeout=15000)
            flags = page.get_by_test_id("quality-score").evaluate_all("els => els.map(e => e.dataset.qualified)")
            assert flags and set(flags) == {"true"}, flags
            high = page.request.get(URL + "/api/sessions", params={"site": "demo", "quality": "high", "limit": 1}).json()["total"]
            low = page.request.get(URL + "/api/sessions", params={"site": "demo", "quality": "low", "limit": 1}).json()["total"]
            none = page.request.get(URL + "/api/sessions", params={"site": "demo", "quality": "none", "limit": 1}).json()["total"]
            assert high + low + none == all_total and 0 < high < all_total
            page.screenshot(path=str(OUT / "faz3-sessions.png"), full_page=True)

            # Session detail: score, mode and reasons
            page.get_by_test_id("quality-score").first.locator("xpath=ancestor::tr").click()
            panel = page.get_by_test_id("quality-panel")
            expect(panel).to_be_visible(timeout=20000)
            expect(panel).to_contain_text("Öğrenen mod")
            assert panel.get_by_test_id("quality-reason").count() >= 1
            page.screenshot(path=str(OUT / "faz3-session-quality.png"), full_page=True)

            # Kampanyalar: the Meta tree's quality columns
            open_panel(page, "/campaigns?site=demo")
            expect(page.get_by_test_id("qualified-share").first).to_be_visible(timeout=20000)
            assert page.get_by_test_id("avg-quality").count() == 0      # summary columns by default
            page.get_by_test_id("meta-all-cols").click()
            expect(page.get_by_test_id("avg-quality").first).to_be_visible()
            page.get_by_test_id("qualified-share").first.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "faz3-campaigns.png"))

            # Şu an sitede: the 95-second-old session has its quality
            open_panel(page, "/dashboard?site=demo")
            page.get_by_test_id("live-indicator").click()
            row = page.get_by_test_id("live-row").filter(has=page.get_by_test_id("live-quality").filter(
                has=page.get_by_test_id("quality-score")))
            expect(row.first).to_be_visible(timeout=20000)
            page.wait_for_timeout(700)
            page.screenshot(path=str(OUT / "faz3-live.png"))
            page.keyboard.press("Escape")

            # Bell: the drift alert leads to Ayarlar > Kalite modeli
            page.get_by_test_id("alert-bell").click()
            item = page.get_by_role("link").filter(has_text="Kalite modeli sapması").first
            expect(item).to_contain_text("71 gerçekleşti")
            item.click()
            page.wait_for_url(lambda u: "/settings" in u and "tab=quality" in u)
            tab = page.get_by_test_id("quality-tab")
            expect(tab).to_be_visible(timeout=20000)
            expect(page.get_by_test_id("quality-mode")).to_have_text("Öğrenen mod")
            expect(page.get_by_test_id("quality-sample")).to_be_visible()
            expect(page.get_by_test_id("calibration-chart")).to_be_visible()
            assert page.get_by_test_id("quality-importances").locator("li").count() >= 3
            n_hist = page.get_by_test_id("quality-history").locator("tbody tr").count()
            assert n_hist >= 1
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / "faz3-quality-model.png"), full_page=True)
            page.get_by_test_id("quality-retrain").click()
            expect(page.get_by_test_id("quality-retrain-msg")).to_be_visible(timeout=60000)
            expect(page.get_by_test_id("quality-history").locator("tbody tr")).to_have_count(n_hist + 1, timeout=15000)
            page.screenshot(path=str(OUT / "faz3-quality-retrain.png"), full_page=True)
            assert not errors, errors
            browser.close()
    finally:
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE id=%s", (live_id,))
            c.execute("DELETE FROM alerts WHERE site_id='demo' AND key='e2e'")


def test_final_faz4_pixel_and_capi():
    """Faz 4: Ayarlar > Meta Pixel (sample Pixel, mapping, test event preview, the qualified-visit confirmation, last
    payloads), Kampanyalar > Pixel sağlığı (statuses with numbers, the event table; the primary goal's Meta count equals
    the measurement audit's), the Gizlilik card and the pixel alert in the bell."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    from app.db import conn
    OUT.mkdir(parents=True, exist_ok=True)
    with conn() as c:
        c.execute("DELETE FROM alerts WHERE site_id='demo' AND kind='pixel' AND bucket='e2e'")
        c.execute("INSERT INTO alerts (site_id,kind,key,bucket,data) VALUES ('demo','pixel','pixel_missing_pages','e2e',"
                  "'{\"code\": \"pixel_missing_pages\"}'::jsonb)")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(viewport={"width": 1440, "height": 1000}).new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)

            # Ayarlar > Meta Pixel
            open_panel(page, "/settings?site=demo&tab=pixel")
            tab = page.get_by_test_id("pixel-tab")
            expect(tab).to_be_visible(timeout=20000)
            expect(page.get_by_test_id("pixel-card")).to_contain_text("Lina Studio Pixel")
            expect(page.get_by_test_id("pixel-card")).to_contain_text("Seçili")
            expect(page.get_by_test_id("mapping-purchase").locator("select")).to_have_value("Purchase")
            expect(page.get_by_test_id("mapping-purchase")).to_contain_text("offsite_conversion.fb_pixel_purchase")
            assert page.get_by_test_id("mapping-purchase").get_by_test_id("mapping-conflict").count() == 0
            expect(page.get_by_test_id("capi-outbox")).to_contain_text("Gönderilecekti")
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / "faz4-settings-pixel.png"), full_page=True)

            # Test event on the sample site: payload preview only
            page.get_by_test_id("capi-test").click()
            expect(page.get_by_test_id("capi-test-result")).to_contain_text("Örnek site", timeout=15000)
            payload = page.get_by_test_id("capi-card").get_by_test_id("capi-payload")
            expect(payload).to_contain_text('"action_source": "website"')
            expect(payload).to_contain_text('"event_name": "PageView"')
            # the last queued payloads: IP masked, hashed external_id, fbp
            recent = page.get_by_test_id("capi-outbox").get_by_test_id("capi-payload").first
            expect(recent).to_contain_text("external_id")
            expect(recent).to_contain_text(".0\"")
            recent.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "faz4-payload.png"))

            # the qualified-visit event asks for confirmation; cancelled here
            page.get_by_test_id("capi-quality-toggle").click()
            dlg = page.get_by_role("dialog")
            expect(dlg).to_contain_text("Bu bir tahmindir")
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "faz4-quality-confirm.png"))
            dlg.get_by_role("button", name="Vazgeç").click()
            expect(page.get_by_test_id("capi-quality-toggle")).not_to_be_checked()

            # Kampanyalar > Pixel sağlığı
            open_panel(page, "/campaigns?site=demo&meta_tab=pixel")
            expect(page.get_by_test_id("pixel-health")).to_be_visible(timeout=30000)
            expect(page.get_by_test_id("pixel-status-pixel_missing_pages")).to_contain_text("/checkout")
            expect(page.get_by_test_id("pixel-status-pixel_blocked_high")).to_contain_text("Safari")
            health = page.request.get(URL + "/api/meta/pixel-health", params={"site": "demo"}).json()
            audit = page.request.get(URL + "/api/meta/measurement", params={"site": "demo"}).json()
            primary = next(e for e in health["events"] if e["is_primary"])
            audit_meta = sum(r["meta_count"] or 0 for r in audit["rows"])
            assert primary["meta_reported"] == audit_meta, (primary["meta_reported"], audit_meta)
            expect(page.get_by_test_id("pixel-meta-primary")).to_contain_text(f"{int(audit_meta)}")
            expect(page.get_by_test_id("pixel-emq")).to_contain_text("Örnek sitede erişilemiyor")
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / "faz4-pixel-health.png"), full_page=True)

            # the agent answers "Meta neden az sayıyor?" from get_pixel_health (the e2e stub repeats the tool's numbers)
            bar = page.get_by_test_id("agent-bar")
            bar.get_by_role("textbox").fill("Meta neden az sayıyor?")
            bar.get_by_role("textbox").press("Enter")
            sheet = page.get_by_test_id("agent-sheet")
            expect(sheet.get_by_test_id("agent-answer").last).to_contain_text("/checkout sayfasında Pixel yok", timeout=30000)
            sheet.get_by_role("button", name="Ajan ne yaptı? (1)").click()
            expect(sheet).to_contain_text("Pixel sağlığı okunuyor")
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / "faz4-agent.png"))
            page.keyboard.press("Escape")

            # Gizlilik: what goes to Meta
            open_panel(page, "/settings?site=demo&tab=privacy")
            expect(page.get_by_test_id("privacy-meta")).to_contain_text("E-posta ve telefon hiçbir zaman")

            # Bell: the pixel alert opens Pixel sağlığı
            page.get_by_test_id("alert-bell").click()
            item = page.get_by_role("link").filter(has_text="Bazı sayfalarda Pixel yok").first
            item.click()
            page.wait_for_url(lambda u: "/campaigns" in u and "meta_tab=pixel" in u)
            expect(page.get_by_test_id("pixel-health")).to_be_visible(timeout=30000)
            assert not errors, errors
            browser.close()
    finally:
        with conn() as c:
            c.execute("DELETE FROM alerts WHERE site_id='demo' AND kind='pixel' AND bucket='e2e'")


def test_final_faz5_menu_and_paths():
    """Faz 5: grouped menu (Reklamlar / Site, no Yollar item), /paths redirects to Huni's Yollar tab with its
    parameters, a funnel step's "Sonra nereye?" opens Yollar anchored at that step (root = the step's count), a node
    opens Oturumlar, ⌘K still finds Yollar, and the agent context on the tab is the Yollar screen."""
    if os.getenv("E2E_MODE", "sample") != "sample":
        pytest.skip("Sample screens")
    with sync_playwright() as p:
        browser, page, errors = _phase2_page(p)
        suggest_pages = []
        page.on("request", lambda r: suggest_pages.append(re.search(r"[?&]page=([^&]*)", r.url).group(1))
                if "/api/agent/suggestions" in r.url and "page=" in r.url else None)

        # Menu
        open_panel(page, "/dashboard?site=demo")
        aside = page.locator("aside nav").first
        assert [t.strip() for t in aside.get_by_test_id("nav-group").all_inner_texts()] == ["REKLAMLAR", "SİTE"] or \
            [t.strip().lower() for t in aside.get_by_test_id("nav-group").all_inner_texts()] == ["reklamlar", "site"]
        labels = [t.strip() for t in aside.locator("a").all_inner_texts()]
        assert labels == ["Genel bakış", "Ajan", "Kampanyalar", "Karşılaştırma", "Yolculuk", "Huni", "Oturumlar",
                          "Hatalar", "Isı haritası", "Raporlar", "Olaylar ve hedefler", "Ayarlar"], labels
        assert aside.locator('a[href^="/paths"]').count() == 0
        page.screenshot(path=str(OUT / "faz5-menu.png"))

        # /paths keeps its parameters and lands on the Yollar tab
        response = page.goto(URL + "/paths?site=demo&direction=backward&steps=3")
        assert response.status == 200
        page.wait_for_url(re.compile(r"/funnel\?"))
        assert all(x in page.url for x in ("tab=paths", "direction=backward", "steps=3", "site=demo")), page.url
        expect(page.get_by_test_id("funnel-tab-paths")).to_have_attribute("aria-selected", "true")
        expect(page.locator('[data-testid="path-node"][data-depth="0"]')).to_contain_text("Satın alma", timeout=15000)
        expect(aside.locator('a[href^="/funnel"]')).to_have_attribute("aria-current", "page")
        page.screenshot(path=str(OUT / "faz5-funnel-paths.png"), full_page=True)

        # Huni: "Sonra nereye?" on the product step
        open_panel(page, "/funnel?site=demo")
        funnel = page.request.get(URL + "/api/funnel", params={"site": "demo"}).json()
        step = funnel["steps"][1]
        nxt = page.locator(f'[data-testid="funnel-next-paths"][data-step="{step["key"]}"]')
        expect(nxt).to_have_attribute("title", "Bu adımdan sonra nereye gittiler?")
        nxt.click()
        page.wait_for_url(re.compile(r"tab=paths"))
        assert "start_kind=step" in page.url and f"start={step['key']}" in page.url, page.url
        root = page.locator('[data-testid="path-node"][data-depth="0"]')
        expect(root).to_contain_text(step["name"], timeout=15000)
        shown = int(re.sub(r"\D", "", page.get_by_test_id("path-root-sessions").inner_text()))
        assert shown == step["count"], (shown, step)              # Yollar root = Huni step count
        expect(page.get_by_label("Huni adımı")).to_have_value(step["key"])
        page.screenshot(path=str(OUT / "faz5-step-next.png"), full_page=True)

        # agent bar on the tab asks for the Yollar screen's suggestions (only while the agent is on)
        if suggest_pages:
            assert "paths" in suggest_pages, suggest_pages
            expect(page.get_by_test_id("agent-bar")).to_contain_text("Hedeften önce en çok hangi sayfalar görülüyor?")

        # a node opens Oturumlar with the sessions following that path
        child = page.locator('[data-testid="path-node"][data-depth="1"]').first
        child_n = re.search(r"([\d.]+)\s*oturum", child.inner_text()).group(1)
        child.get_by_role("button").first.click()
        page.wait_for_url(re.compile(r"/sessions\?"))
        expect(page.get_by_text(re.compile(rf"^{re.escape(child_n)} oturum"))).to_be_visible(timeout=15000)

        # Tab switch back to Huni drops the Yollar parameters
        open_panel(page, "/funnel?site=demo&tab=paths&start_kind=step&start=" + step["key"])
        page.get_by_test_id("funnel-tab-funnel").click()
        page.wait_for_url(lambda u: "tab=paths" not in u)
        assert "start_kind" not in page.url
        expect(page.get_by_test_id("funnel-next-paths").first).to_be_visible()

        # ⌘K still finds Yollar
        page.keyboard.press("Control+k")
        page.get_by_placeholder("Sayfa, kampanya veya oturum kimliği ara…").fill("Yollar")
        page.get_by_role("option", name="Yollar", exact=True).click()
        page.wait_for_url(re.compile(r"tab=paths"))
        expect(page.get_by_test_id("paths-view")).to_be_visible()
        browser.close()
    assert not [e for e in errors if "/collect" not in e], errors
