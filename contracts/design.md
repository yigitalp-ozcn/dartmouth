# Panel design

Adnostic (formerly Postclick) is a Turkish-language behavioral analytics panel. The product name is defined in `web/lib/copy.ts` (`BRAND`). The wordmark (`components/landing/logo.tsx`, from the brand deck) is the lowercase bold name with tight tracking followed by an orange (#FF4A00) full stop; the tab icon is `app/icon.svg`. Technical identifiers keep the old name so installed trackers and Meta mappings keep working: the tracker API `postclick.consent()` / `postclick.visitorId()`, the `X-Postclick-Test` header and the CAPI event `PostclickQualifiedVisit`.

## Navigation and controls

| Route | Purpose |
| --- | --- |
| `/dashboard` | Genel bakış. A row of Ziyaretçi, Oturum, Dönüşüm oranı and Kayıt oranı cards, then goal cards, then a daily chart of total sessions (area) and goal sessions (line), then source and campaign tables. |
| `/agent` | Ajan. Ask about the data; investigate an ad; approve or reject findings. While the agent is on, every analysis page except Settings carries the agent bar (question box + two suggestions) that opens the agent sheet with the question (see “Agent panel”). |
| `/campaigns` | Kampanyalar. Group visitors, sessions, goal sessions and conversion by source, UTM campaign or ad ID. Open a group's matching sessions. With a Meta connection (or earlier synced data) the default view is “Meta reklamları”: a campaign > ad set > ad tree with spend. |
| `/reports` | Raporlar. Report builder (see “Raporlar: report builder”): measures, up to two breakdowns, filters, grouping, previous period; save and CSV. Carries the agent bar like every analysis page. A time chart whose last day/week contains today draws that part dashed (“bugün tamamlanmadı”). |
| `/compare` | Karşılaştırma. Compare two dimensions and open the corresponding sessions. |
| `/funnel` | Huni. Two tabs: “Huni” (step counts; open sessions reaching or dropping out of a step; each step's “Sonra nereye?” opens Yollar from that step) and “Yollar” (`?tab=paths`, path exploration, see “Yollar”). |
| `/journeys` | Yolculuk. Channel journey: first source → later sources → goal, as a node graph. Nodes are focusable (Tab) and open with Enter/Space. |
| `/sessions`, `/sessions/{id}` | Oturumlar. Filter visits, inspect event timelines and play available recordings. |
| `/errors` | Hatalar. JS and API error groups with their sessions, distributions and impact. |
| `/heatmap` | Isı haritası. Explore clicks and scroll depth by page and device. |
| `/events` | Olaylar ve hedefler. Review tracked event types and manage conversion goals. |
| `/settings` | Ayarlar. Installation snippet, allowed domains (the main domain plus an editable list, "Reddedilen istek: N, son: …" and the reasons: host conflict, another site's id, rate limit), site timezone, goal definitions with their Meta mapping, Meta connection and privacy information. |

Sidebar, top to bottom: Genel bakış, Ajan; group **Reklamlar**: Kampanyalar (sub-tabs Harcama, Ölçüm denetimi, Pixel sağlığı), Karşılaştırma, Yolculuk; group **Site**: Huni (with the Yollar tab), Oturumlar, Hatalar, Isı haritası, Raporlar; at the bottom: Olaylar ve hedefler, Ayarlar. Group titles are small mono uppercase labels; the order lives in `copy.ts` `NAV`. Yollar has no menu item: `/paths` redirects to `/funnel?tab=paths` keeping every query parameter, and the command palette (⌘K) still lists “Yollar” pointing there.

Use the same sidebar, top bar and URL-based site/date filters throughout the panel. The top bar offers a site selector, command palette (⌘K), date range, setup checklist and theme toggle. Sample sites show “Örnek veri görüyorsunuz” with a route into installation. Empty sites have an onboarding path. Empty filtered results explain how to change the selection.

## Setup

The full-screen `/setup` flow has four steps.

1. Create or choose the site, copy its installation snippet and display “İlk olay bekleniyor…” until collection sets the first-event timestamp.
2. Choose or define the primary conversion goal for this site.
3. Meta hesabı (optional). “Meta hesabını bağla” starts OAuth and returns to this step (`/setup?site=…&step=meta`); after connecting, the user picks an ad account. “Bu adımı atla” continues without Meta. Connection errors are shown in Turkish on this step (and in Ayarlar > Meta bağlantısı); `meta_error=permissions` reads “Meta izin vermedi. Uygulamada rolünün olduğundan ve Facebook Login for Business yapılandırmasında ads_read izninin seçili olduğundan emin ol.”
4. Copy the URL parameter template and replace its example values before adding it to a campaign link. The panel records a successful copy on the server (`POST /api/sites/{id}/setup/url_params`). Skipping step 3 records `meta_skipped`. The top bar's setup indicator counts the same four steps ("Kurulum x/4"). With a Meta connection the step also shows the link check: how many ads are ok, partial or missing, and the text to add for each.

## Meta connection (Ayarlar > Meta bağlantısı)

A `meta` tab in Ayarlar. Not connected: a short read-only explanation (“Yalnızca okuma izni; reklamlarında hiçbir şey değiştirilmez.”) and “Meta hesabını bağla”. Connected: the ad account (selector when there are several), currency, timezone, last sync time, last error (if any, in a warning box), “Şimdi senkronize et” (spinner while a sync runs) and “Bağlantıyı kes” with a confirmation that synced data stays. A badge “Geliştirici token'ı kullanılıyor” appears for `source=env`; the token expiry is shown (or “Süresiz”), and `token_warning`, if any, appears in a warning box; sample sites say the account is sample data and syncing does nothing. The tab ends with the link check table (ad, campaign, status, text to add with a copy button), active ads first.

## Campaigns with Meta spend

The “Meta reklamları” view of `/campaigns` has two sub-tabs: “Harcama” (default) and “Ölçüm denetimi”.

**Harcama** opens with one line (Bugünün verileri henüz tamamlanmadı, a “Saat dilimleri” tooltip, the Önceki dönemle karşılaştır switch on the right), four summary cards from the tree's totals (Harcama with days and link clicks, Reklamdan gelen oturum with click-to-site, Hedefe ulaşan oturum with conversion and the ads' average, Kaybedilen para in the danger tone with per day and share of spend; previous-period deltas while comparing) and “Para nereye kaçıyor?”: ads ranked by lost money (at most 6), each with the creative, campaign · ad set, a spend bar whose red part is the lost money, conversion · kıyas, the loss and per day or “Ortalamanın üstünde”, “Neden?” and “Hesap” (the calculation sheet). Then the tree “Kampanya, reklam seti ve reklam”: campaigns, expandable to ad sets and ads. Summary columns by default (they fit a 1280 px screen): Harcama, Kaybedilen para, Günlük kayıp, Oturum, Hedef, Dönüşüm oranı, Zorlanan oturum %, Kaliteli %; “Tüm sütunlar” adds Gösterim, Link tıklaması, Tıklamadan siteye geliş, Oturum başına maliyet, Hedef başına maliyet and Ortalama kalite. Ölçüm denetimi rows also draw Meta's count over ours on one scale (red: Meta counts more, amber: less). Money uses the account currency. Meta names are shown; a missing name shows the raw ID. Ad rows show the creative thumbnail and a link-check badge when `ad_id` is missing. Below the tree, “Zayıf eşleşme (yalnızca kampanya adı)” and “Eşleşmeyen reklam kimlikleri” are separate tables without cost columns. A note explains that Meta days use the account timezone and sessions use the site timezone; another, shown only while a device, browser, source or missing-attribution filter is actually selected, explains that such a filter hides cost figures. Without a connection or synced data the page keeps today's views, hides the spend columns and shows a “Meta hesabını bağla” call to action.

- Column headers sort the tree at every level (campaigns, ad sets within a campaign, ads within a set); clicking a header toggles descending/ascending. Default: Kaybedilen para, descending; null values always last.
- Kaybedilen para / Günlük kayıp: `low_data`, `no_baseline` and `no_spend` show “—” with a Turkish tooltip (“Az veri: reklamın ya da diğer reklamların 30'dan az oturumu var.”, “Kıyaslanacak başka reklam yok ya da diğer reklamlar hiç hedef getirmedi.”, “Bu dönemde harcama yok.”). Ad set, campaign and total rows with `loss_partial` show a small “kısmi” mark with a tooltip that some ads are not included.
- The Kaybedilen para header has an info icon; its tooltip gives the one-sentence formula and the current rate (“Reklamların ortalama dönüşümü: %3,4 — her reklam kendisi hariç diğerleriyle kıyaslanır.”).
- Clicking an ad's name opens a right-hand sheet with the calculation step by step: Oturum, Gerçek hedef, Kıyas oranı (diğer reklamlar), Beklenen hedef, Harcama, Kaybedilen para (and Günlük kayıp), plus the status explanation when it is not `ok` and a link “Bu reklamın oturumları” to `/sessions?ad_id=…`.

**Ölçüm denetimi** compares Meta's conversions with our goal sessions per ad for the selected goal. On top, an explanation box: “Meta görüntüleme sonrası dönüşümleri ve farklı atıf pencerelerini de sayar; küçük farklar normaldir. Büyük farklar ölçüm sorununa işaret eder.” and the note that we count sessions that reached the goal while Meta counts events. The goal and its Meta action type are shown with a link to Ayarlar > Hedefler; summary chips count ads per status. Table: Reklam, Meta'nın saydığı, Bizim saydığımız, Fark, Durum (badge). Problem rows first. Badges: Tutarlı, Meta fazla sayıyor, Meta az sayıyor, Yetersiz veri, Eşleme yok. Hovering “Meta fazla sayıyor” lists likely causes (the Pixel and the Conversions API both sending the event without deduplication, the event firing twice on the thank-you page or on reload, a broader event mapped) and where to check (Events Manager > the Pixel > event details / test events); “Meta az sayıyor” lists the Pixel not loading on that page, the event not being sent, consent or ad blockers, and the same Events Manager place. Without a mapping, the table is replaced by a call to set “Meta'daki karşılığı” in Ayarlar > Hedefler. With a session-only filter, an explanation replaces the table.

## Overview: Kaybedilen para

When the site has a Meta connection (including the sample connection) or synced data, Genel bakış shows a “Kaybedilen para” card next to the goal cards: the period total, the daily average and “En çok kaybettiren: <reklam adı>” (linking to the Meta tree). It reads the totals row of `/api/meta/campaigns`, so it equals the tree. With a session-only filter it shows “—” and the cost note; without Meta the card is not rendered.

## Goals: Meta mapping (Ayarlar > Hedefler)

The Hedefler tab lists the site's goals. Each row has “Meta'daki karşılığı”: a combobox suggesting the `action_type`s seen in synced data (`/api/meta/action-types`), which also accepts free text, plus “Eşleme yok” to clear it. Saving uses `PATCH /api/goals/{id}`. A short hint says to pick one type only (`purchase`, `omni_purchase` and the Pixel purchase count the same sale). The link to “Olaylar ve hedefler” stays.

## Agent (Ajan)

Header badge: "Model: …", or "Ajan kapalı" (grey, tooltip explains the missing `LLM_API_KEY`). While off, the page shows an "Ajan kapalı" panel, the question box, send button, suggestions and "Bu reklamı incele" are disabled or hidden, and the agent bar is hidden on every other page. Left column: new chat, threads, pending findings (daily loss in the account currency). The conversation shows the collapsible step list ("Ajan ne yaptı?"), the answer text and finding cards (ad · device, title, daily loss, this ad vs comparison rate with session counts, p-value sentence, evidence sessions with timestamps, recommended fix, approve/reject). With nothing to investigate (`status.ready = false`) the empty state says "İnceleme için en az 30 oturumu ve harcaması olan bir reklam gerekiyor" with links to Kampanyalar and Ayarlar > Meta bağlantısı; the question box stays.

## Raporlar: report builder

The result on the left, a settings panel on the right with, top to bottom: Ölçü (one to four measures; property name for sum/average), Olay (optional), Kırılım (up to two), Aralık (the global date range), Gruplama (Toplam / Gün / Hafta), Karşılaştır (Önceki dönem on/off), İlk N, Filtreler (field, op, value; add / remove) and Grafik (çizgi, çubuk, tablo). The title is written from the choices in Turkish, e.g. “Son 14 günde reklama göre satın alma oturumları ve dönüşüm oranı”; filters with an empty value are not part of the title or the query. Under the result one information line: “22 Kas–5 Ara (İstanbul) · 920 oturum · bot 12, test 3, sayfasız 40 hariç · 84 ms”. The table shows every measure as a column (rates as `RateCell` with `x / n`), low-data rows faded, the Diğer row last, and with Karşılaştır a change line under each value. Kaydet stores the spec with `version: 2`; CSV indir downloads the table (UTF-8 with BOM, `;` separated, Turkish headers, numbers unformatted).

## Karşılaştırma: Reklam × huni

A ready choice “Reklam × huni” sets rows to Meta ads (by name; sessions without a matched ad in one “Reklamsız / bilinmiyor” row), columns to funnel steps in order and the measure to “Adıma ulaşma”. Each cell reads the rate with `x / n` under it. A cell flagged by the pattern test gets a red frame and a small “belirgin düşük” mark in its tooltip; low-data cells stay faded and are never framed. Under the table one sentence: “Bir satırda toplanan kırmızılar reklamı, bir sütunda toplananlar sitedeki adımı işaret eder.” An “Atıf” switch chooses Son tıklama (last) or İlk tıklama (first). Clicking a cell opens Oturumlar with that row's filter and, for a step column, the sessions that reached that step; the cell also has its “Neden?” button.

## Agent panel and “Neden?”

While the agent is on, the agent bar on every page opens a right-hand sheet instead of leaving the page; `/agent` stays the full-screen chat with threads and findings. The sheet holds the same conversation (steps, answer, finding cards) and, at its bottom, the context label “Ajan bu ekranı görüyor: Kampanyalar · 22 Kas–5 Ara · Mobil”: page name, period and active filters. Clicking the label removes the context (“Bağlamsız soruluyor”); clicking again restores it. A link opens the thread in `/agent`.

Small “Neden?” buttons sit on the overview cards, the Meta tree's Kaybedilen para cells, the funnel's drops and the comparison cells. A click opens the sheet and sends a ready question built from the value on screen, e.g. “Oturum sayısı öncekine göre neden %18 düştü?”. While the agent is off the sheet and every “Neden?” button are hidden.

## Overview: Özet

At the top of Genel bakış, an “Özet” card shows the sentences of `/api/summary`: each sentence's opening phrase in bold and a small source link at its end (“Kampanyalar'da gör”). Below them up to three action cards (title, one line, arrow). “Ajanla incele” opens the agent sheet and starts the investigation of that ad; it is hidden while the agent is off. The card works while the agent is off. Without sentences: “Henüz öne çıkan bir şey yok. Veri arttıkça burada özet görünecek.”

## Overview: Şu an sitede

Next to the Genel bakış title a small live indicator: a green dot and “Şu an sitede: 3 kişi (2'si Meta reklamından)”; with nobody “Şu an sitede kimse yok” and a grey dot. A click opens a right-hand sheet listing the live sessions (device, source or ad name, current page, duration, event count, last event “x sn önce”); a row opens the session. Indicator and list poll `/api/live` every 10 seconds (no WebSocket) and ignore the date range. Empty list: “Şu an sitede kimse yok.”

## Yolculuk (channel journey)

Menu item “Yolculuk” (`/journeys`). Above the chart one sentence: “Aynı kişinin farklı günlerdeki ziyaretleri birleştirilir. Ziyaretçi kimliği tarayıcıda saklanır; farklı cihazlar ayrı kişi sayılır.” A switch chooses the level (Kaynak / Kampanya / Reklam); the goal follows the global goal filter. A three-column Sankey (İlk temas → Son temas → Sonuç) is drawn with Recharts `Sankey`; link widths are visitors. Each node reads its label, visitors, conversion rate and conversions (“412 kişi · %3,4 · 14 dönüşüm”); low-data nodes are faded with the “Az veri” mark. Clicking a node opens Oturumlar with that node's visitors (a removable chip names the node). Empty state: “Bu aralıkta yolculuk yok.”

## Yollar (path exploration)

The “Yollar” tab of Huni (`/funnel?tab=paths`; the old `/paths` redirects here). Huni's device tabs (Tümü / Mobil / Masaüstü) and the ad filter apply to both tabs. At the top: Başlangıç (Oturum başı / Sayfa / Olay / Huni adımı, with a page, event or step picker), Yön (İleri / Hedeften önce), Adım (1–5), Gruplama (Tam yol / İlk bölüm). On the Huni tab every step carries a small “Sonra nereye?” link (title “Bu adımdan sonra nereye gittiler?”, `funnel-next-paths`) that opens this tab with `start_kind=step&start=<step key>`; the tree's root then counts exactly the step's sessions. The agent bar on this tab uses the Yollar suggestions and the screen context `page: "paths"`. The tree opens left to right: one column per step, each node a box with the path, “x oturum”, “y çıktı” (going backward “y burada başladı”) and the goal rate as `RateCell`; “Diğer” is italic, low-data nodes are faded. Clicking a node's caret opens or closes its children (all requested levels open by default; four steps means the anchor plus up to four page levels); clicking the box opens Oturumlar with the sessions that follow that path (a removable chip shows the path “/ → /products/kaban”). A collapsed node is marked visibly, not only by its caret: a dashed border and a “N dal kapalı” badge (`path-collapsed-badge`) counting its hidden child branches.

## Ayarlar > Gizlilik

Four parts, top to bottom.
1. **Onay modu**: three choices (Kalıcı kimlik / Önce onay iste / Günlük kimlik) with a table of their effect on the data: visitor id, kept in the browser, returning visitors, Yolculuk across days, attribution (always kept). Below it the integration line for `ask_first` (`postclick.consent(true)` / `false`) and `postclick.visitorId()`. Saving a different mode asks for confirmation: “Ziyaretçi sayıları bu tarihten önceyle karşılaştırılamaz.”
2. **Saklama süresi**: Oturum ve olaylar (30 / 90 / 180 / 365 / 730 gün) and Oturum kayıtları (30 / 60 / 90 gün). Choosing a shorter period shows the preview “Bu değişiklik 120 oturumu, 3.400 olayı ve 40 kaydı silecek.”, the sentence “Silme geri alınamaz.” and a checkbox “Anladım, bu veriler silinsin”; Kaydet is enabled only with the box ticked. With nothing to delete it says “Şu an silinecek veri yok.”
3. **Ziyaretçi verisi**: a visitor id field, İndir (downloads the JSON) and Sil; Sil opens a dialog with “Bu ziyaretçinin tüm oturumları, olayları ve kayıtları silinecek. Geri alınamaz.” and the result “3 oturum, 41 olay ve 1 kayıt silindi.” Below, the last deletions from `privacy_log` (time, kind, counts).
4. **Zaten uygulanan korumalar** (unchanged rules, listed): only `utm_*`, `ad_id`, `adset_id`, `campaign_id`, `fbclid` survive in URLs; every form field is masked in recordings; click text is never taken from form fields; and a table of the keys the tracker keeps in the browser: key, place, what, when written, lifetime, and in which mode.

In `daily` mode the overview card “Ziyaretçi” reads “Günlük tekil ziyaretçi”, and Yolculuk shows “Bu modda ziyaretçiler günler arasında birleştirilemez.” above the chart (in `ask_first`: “Onay vermeyen ziyaretçiler günler arasında birleştirilemez.”). When the period includes `consent_mode_changed_at`, the overview chart and the report time charts draw a vertical line on that day with the note “Onay modu bu tarihte değişti; ziyaretçi sayıları öncesiyle karşılaştırılamaz.” A session whose recording was deleted by retention reads “Kaydın saklama süresi doldu.” in place of the player.

## Not found

Every unknown URL renders a Turkish 404 inside the root layout: "Sayfa bulunamadı", one sentence and a "Genel bakış'a dön" link to `/dashboard`.

## Panel access

`/login` and `/signup` use the landing style (see "Landing"): a dark brand panel on the left, a white form on the right. Login asks for e-mail and password (“E-posta ya da şifre yanlış.” on failure) and offers “Yönetici şifresiyle giriş” for the admin password; sign-up asks for name, e-mail and password (at least 8 characters). After either, the user goes to the requested page (`next`, same-site only) or `/dashboard`. The sidebar footer shows the account's name and e-mail, and “Çıkış yap” whenever there is a session.

## Landing

`/` is the public landing page and `/cozumler/e-ticaret`, `/cozumler/ajanslar` are solution pages (route group `app/(marketing)`, components in `components/landing/`, copy in `lib/landing-copy.ts`). Order: floating glass pill navbar (Ürün, Nasıl çalışır, Çözümler menu, Fiyatlandırma, Güvenlik; “Giriş yap” and an orange “Dashboard” button), dark hero with an animated session demo, feature strip, value proposition with the agent feed, feature bento, “Kimler için?”, security, pricing (monthly/yearly), FAQ, “Detaylı bilgi al” form (`POST /api/leads`), footer. The landing is exempt from the panel's token rules: it uses the zinc/stone palette, the fixed brand colours `brand` (#FF4A00), `brand-soft`, `brand-amber`, `brand-deep` (`globals.css`), the Geist family, and keeps its shadows in the dark theme (`.landing`). Prices in `lib/landing-copy.ts` are placeholders.

## Görsel dil

The panel's visual language. Where code and this section disagree, this section wins.
Tokens live in `web/app/globals.css` as a single set: `:root` is the light theme and `.dark`
overrides the primitives. Every colour comes from a token; no component carries a `#hex`,
`rgb()` or Tailwind palette class (`text-red-600`, `bg-emerald-50`, `bg-slate-900`).

### Colour tokens

| Token | Dark (default) | Light | Used for |
| --- | --- | --- | --- |
| `--background` | `#000000` | `#F4F4F2` | Page ground |
| `--card` | `#0D0D0D` | `#FFFFFF` | Cards, tables, sidebar |
| `--raised` (= `--popover`) | `#151515` | `#FFFFFF` | Dropdown, dialog, sheet, tooltip |
| `--muted` | `#1A1A1A` | `#EDEDEB` | Selected row, input fill, tab track, hover surface |
| `--border` | `rgb(255 255 255 / 0.08)` | `rgb(0 0 0 / 0.08)` | Dividers and card hairlines |
| `--border-strong` (= `--input`) | `rgb(255 255 255 / 0.16)` | `rgb(0 0 0 / 0.16)` | Inputs, card border on hover |
| `--foreground` | `#FFFFFF` | `#0A0A0A` | Body text, large numbers |
| `--muted-foreground` | `#9B9B9B` | `#6B6B6B` | Secondary text, labels, axis text |
| `--subtle-foreground` | `#5C5C5C` | `#A3A3A3` | Disabled and decorative only — never readable information |
| `--accent` | `#FF4A00` | `#FF4A00` | Attention and brand: active nav dot, focus ring, main series, live marker |
| `--accent-text` | `#FF6A2B` | `#C53900` | Orange **text**; plain `--accent` fails 4.5:1 on light surfaces |
| `--accent-subtle` | `rgb(255 74 0 / 0.12)` | `rgb(255 74 0 / 0.10)` | Accent grounds: sample band, selected tab, active filter chip |
| `--primary` / `--primary-foreground` | `#FFFFFF` / `#0A0A0A` | `#0A0A0A` / `#FFFFFF` | Main pill button |
| `--danger` (= `--destructive`) | `#FF3B5C` | `#CE2547` | Lost money, errors, negative change |
| `--danger-foreground` | `#0A0A0A` | `#FFFFFF` | Ink on a solid danger button — it flips between themes, because white on the dark `--danger` is only 3.48:1 |
| `--success` | `#2EBD85` | `#127A52` | Positive change, “Tutarlı”, converted |
| `--warning` | `#F5B83D` | `#975F00` | Low data, partial, warning boxes |
| `-subtle` variants | 12% of the same colour | 10% of the same colour | Badge and alert-box grounds |
| `--ring` | `#FF4A00` | `#FF4A00` | Focus ring |
| `--overlay` | `rgb(0 0 0 / 0.6)` | `rgb(0 0 0 / 0.6)` | Dialog and sheet backdrop, with a light blur |

The orange accent means “look here / brand”. **Loss and error are always `--danger`, never orange** —
the “Kaybedilen para” card, the Günlük kayıp column and negative deltas all use `--danger`.

The light-theme `--danger`, `--success`, `--warning` and `--accent-text` values are deliberately
darker than a mid-tone of their hue: each has to clear 4.5:1 on `--card`, on `--background`, on
`--muted` **and** on its own `-subtle` badge ground, which a lighter value does not.

### Chart palette

`--chart-1` … `--chart-6`, exported as CSS-variable strings from `web/lib/chart-colors.ts`
(Recharts accepts them directly in SVG).

| Series | Dark | Light |
| --- | --- | --- |
| 1 — main series (goal sessions) | `#FF4A00` | `#FF4A00` |
| 2 — comparison (total sessions) | `#E6E6E6` | `#2A2A2A` |
| 3 | `#4C8DFF` | `#2F6FE0` |
| 4 | `#2EC4B6` | `#13998C` |
| 5 | `#A78BFA` | `#7C5CE0` |
| 6 — “Diğer” | `#6B6B6B` | `#888888` |

Also `--chart-grid` (`rgb(255 255 255 / 0.06)` / `rgb(0 0 0 / 0.06)`), `--chart-axis`
(= `--muted-foreground`) and `--chart-annotation` (consent-mode change line, = `--chart-5`).

Chart style: horizontal grid lines only, no axis lines, 11px mono axis labels in `--chart-axis`,
tooltip on `--raised` with a `--border-strong` hairline, 2px strokes, area fill a 12% → 0% gradient.

Two scales are data, not theme, and are identical in both themes so they stay readable over a
page screenshot: `--heat-1` … `--heat-5` (click density) and `--snapshot-bg` / `--snapshot-ink` /
`--snapshot-scrim` (the chrome and callouts drawn on top of a captured page).

### Non-text tokens

These never carry text that has to be read, because they do not reach 4.5:1: `--subtle-foreground`,
`--chart-6`, light `--accent` (3.37:1 on white — surfaces and strokes only) and light `--chart-4`.
Orange text uses `--accent-text`. On the orange pill button the label is `#0A0A0A` (5.87:1); white
on orange would be 3.37:1.

### Typography

**Inter** (variable) and **Geist Mono**, self-hosted through `next/font` with the `latin-ext` subset
for Turkish. `font-variant-numeric: tabular-nums` on `body`, so every number aligns in tables, KPI
cards and charts.

| Role | Font | Size / line | Weight | Tracking |
| --- | --- | --- | --- | --- |
| Login / setup display | Inter | 56–64px / 1.02 | 400 | -0.04em |
| Page title | Inter | 32px / 1.1 | 450 | -0.03em |
| KPI number | Inter | 36px / 1.05 | 400 | -0.03em |
| Card title | Inter | 15px / 1.3 | 500 | -0.01em |
| Body | Inter | 14px / 1.55 | 400 | -0.005em |
| Table cell | Inter | 13px / 1.4 | 400 | 0 |
| Eyebrow label | Geist Mono | 11px / 1.3, uppercase | 400 | 0.06em |
| Axis, badge, small note | Geist Mono or Inter | 11–12px | 400–500 | 0.02em |

Two recurring shapes:

- **Two-tone heading.** A page title in `--foreground` with its sentence directly under it in
  `--muted-foreground` at a size close to the title, so the pair reads as one block rather than a
  heading with a small caption. `components/page-header.tsx`; the sentence is the existing
  `PAGES[route].description`.
- **Dotted mono label.** `● CANLI`, `● ÖRNEK VERİ`: a 6px accent dot plus an uppercase Geist Mono
  label (`components/eyebrow.tsx`). Used for section labels above cards and for live markers.

Uppercasing is always done in CSS (`text-transform`), never by writing an uppercased string:
accessible names must keep their original casing (several acceptance selectors match label text
exactly), and `lang="tr"` on `<html>` is what maps “i” to “İ”. Headings set `text-wrap: balance`.

### Spacing and shape

- 4px spacing scale: 4, 8, 12, 16, 20, 24, 32, 48, 64. Page gutter 32px on desktop, 16px on mobile.
  16px between cards, 32–48px between sections. Content is at most 1440px wide, centred.
- `--radius: 12px`. Cards, table containers and dialogs 12px; inputs and small boxes 10px.
  Buttons, badges, tabs and segmented controls are pills (`rounded-full`).
- No shadows in the dark theme — depth comes from the surface step and the hairline. The light theme
  uses one soft shadow, on popovers and dialogs only.
- Icons are lucide, 16px, 1.5 stroke width.

### Component states

Every interactive component covers default, hover, focus-visible, active, disabled and loading.
Hover and colour transitions are 120–160 ms and nothing else moves. A button keeps its width while
loading. Buttons are 32 / 36 / 40px tall.

Button variants: `primary` (pill, `--primary`), `secondary` (`--muted`), `outline`
(`--border-strong` hairline), `ghost`, `destructive` (`--danger`) and `accent` (orange ground with
`#0A0A0A` text) — `accent` is for at most one call to action per screen.

`StatusBadge` is the single status pill: `success | danger | warning | neutral | accent`, 11px, a
`-subtle` ground with text in the same hue, plus a dot or icon. Every status in the panel uses it —
the measurement-audit badges (Tutarlı, Meta fazla sayıyor, Meta az sayıyor, Yetersiz veri, Eşleme
yok), the link-check badges (Tamam / Kısmi / Eksik), the session marks (Öfkeli tıklama, Hata, Hedefe
ulaştı), “Model: …” / “Ajan kapalı”, recording state and connection state. It also has a bare form,
without dot or icon, for the audit summary count chips (“Meta fazla sayıyor: 2”).

`AlertBox` is the single explanation / warning box: `info | warning | danger | success`, a `-subtle`
ground (plain `--muted` for `info`), the icon on the left in the tone colour, 12px corners, and body
text in `--foreground` rather than a tinted hue, so the copy keeps full contrast. The measurement-audit
explanation, the Meta connection notices, the “Az veri” note, the Yolculuk cross-day warning and the
agent's error line all use it; `role="alert"` / `role="status"` / `role="note"` pass through.

Native `<select>` elements keep a shared class (`components/field-classes.ts`). They stay native on
purpose: the acceptance suite drives them with Playwright's `select_option()`, which only works on a
real `<select>`.

A button keeps its exact width while loading: the label stays in the flow but hidden and the spinner
sits on top. Only `loading` buttons get that wrapper, so `justify-between` buttons are unaffected.

### Accessibility

- Text contrast is at least 4.5:1 in both themes; 3:1 for text at 24px and above and for icons and
  meaningful lines.
- Every interactive element has a visible `focus-visible` ring: 2px `--ring` with a 2px offset.
  Menus, table rows and dialogs are all reachable and operable by keyboard.
- Colour is never the only signal. Status badges carry text or an icon as well; the active nav item
  is lightened and weighted, not only dotted.
- With `prefers-reduced-motion` set, animation is off — including the live indicator's pulse and the
  skeleton shimmer, which become static.
- Loading is always a `Skeleton`, and empty and error states always come from `components/states.tsx`,
  so the layout does not jump on first paint.

## Presentation

Data trust rules:

- **Rates with their base.** Every rate in a table or card reads `%2,1` with a small grey `14 / 662` (numerator / denominator) under it (`RateCell`). A row or cell with `low_data` is faded and carries a small “Az veri” mark; its tooltip, defined once in `copy.ts`, reads “30'dan az oturuma dayanıyor; dikkatle yorumla.” A rate whose denominator is 0 shows “—” with a tooltip. Karşılaştırma ends with a legend: the colour scale, “30 oturumun altı — dikkatle oku” and “Hücreler bağımsız oranlardır, toplanmaz. Satır ve sütun toplamları kendi oturumları üzerinden hesaplanır.”
- **Unfinished today.** In daily charts the last point and the segment leading to it are dashed while today is unfinished; the tooltip reads “Bugün — henüz tamamlanmadı (14:30 GMT+3'e kadar)” (site timezone). The Meta tree's note says “Bugünün verileri henüz tamamlanmadı” when its period includes the account's today.
- **Previous period.** The overview chart draws the previous period as a dashed grey line (legend “Önceki dönem”). Cards read “+%12 öncekine göre” for counts and “+0,4 puan” for rates, or “önceki dönemde veri yok”. The Meta tree has an “Önceki dönemle karşılaştır” switch; while on, each numeric cell shows its small change underneath.
- **Low data.** Every screen with a rate or comparison shows the same "Az veri" note when its population has fewer than 30 sessions: Genel bakış, Huni, Raporlar, Isı haritası and Karşılaştırma. Huni names its biggest drop only among transitions with at least 30 sessions before the drop. Otherwise the drop banner is replaced by the note.
- **Times.** Timestamps are shown in the browser's timezone with its abbreviation (e.g. "08:53 GMT+1"). The date picker notes the site timezone that days are cut by. The Meta note about the ad account's timezone stays.
- **Recordings.** A session whose recording is missing or has no full snapshot shows a crossed-out camera icon (tooltip "Kayıt eksik") in the Oturumlar list, which has a "Kayıt eksik" filter. Its page shows "Bu oturumun kaydı eksik ya da bozuk; olay akışı yanda" in place of the player, and the event timeline stays. The Oturumlar header and the Genel bakış cards show "Kayıt oranı" (hidden in Oturumlar while the "Kayıt eksik" filter is on, where it is always 0).
- **Names.** Browser and OS values are labelled: "Other" or empty becomes "Bilinmiyor", and automation tools become "Otomatik araç". The player's controls are Turkish ("Boşlukları atla").
- **Heatmap.** Without an explicit device filter, the heatmap opens on the device with more clicks for that page. The default page is the most viewed one.
- **Agent suggestions.** Suggested questions come from `/api/agent/suggestions`: the site's own ad, page and goal names. Without data they are generic and name no ad.

Keep metric labels and numbers legible in light and dark themes. Use Turkish labels consistently in navigation, tables, charts and empty states. Show an explicit label for a missing campaign or ad ID. Use the actual attribution string when present. Distinguish a zero metric from an unavailable recording, and an unavailable cost (null, shown as “—”) from zero. Display sample recordings alongside their event timeline.

## Live-review interaction corrections

At widths >=1024 px the agent is a docked nonmodal aside beside the page: no backdrop, blur, body scroll lock, inert background or focus trap. Page and agent scroll independently. Below 1024 px retain the modal sheet, Escape and focus return. Other sheets are unchanged. Restored threads show text and findings from nested message content.

Paths initially render all requested levels (anchor plus steps); horizontal scrolling stays inside the tree. Carets visibly show open/closed state; tree-filter changes reset stale collapsed state. Comparison grand totals follow the same low-data rules as row/column totals. Funnel headers are explicitly “Cihaz” and “Reklam”.

Header actions wrap at 375/390 px; no page overflow or clipped live indicator. Wide tables scroll within their container. Source labels follow api.md and are centralized in copy.ts. Separate selector/text/href heatmap groups have separate rows and markers.

Suggestions use API screen/path context; ad/lost-money questions require ready=true. Settings has no question bar. Missing Meta account shows “Reklam hesabı seçilmedi” and Settings > Meta link in campaigns and agent readiness; setup links to account selection. Sample connection controls show “Bu örnek sitedir, gerçek hesabını kendi sitende bağla” instead of OAuth/disconnect. Settings displays the automatic public demo-store host read-only.

## Rates with their base (Faz 0 additions)

Every rate shows its numerator and denominator as “x / y” next to it (`ratioText` in `web/lib/format.ts`): the
Kayıt oranı card (recorded sessions / sessions), the Oturumlar header, heatmap click share and scroll reach,
the funnel breakdown tables (by device, by ad), and the lost-money baseline (“other ads: goals / sessions”).
Below `LOW_DATA_MIN` (30) sessions a population is faded and carries the “Az veri” mark.

## Labels

Dimension labels live in one place, `DIMENSIONS` in `web/lib/copy.ts`; the landing page is always “Giriş sayfası”
(never “İniş sayfası”). Every user-visible string in the panel comes from `copy.ts` (`app/dev-ui` is a
developer-only component gallery and is excluded).

## Faz 2 additions
- **Oturum detayı:** under the player a moments strip (markers coloured by kind: zorlanma red, hata amber, hedef green, sepet
  accent, sayfa muted; tooltip with the label; click seeks) and a "Sadece önemli anlar" switch. "Özetle" (agent on only) shows
  the 3–4 sentence summary in a card above the timeline; while loading a skeleton, on failure the error state.
- **Hatalar** (`/errors`, menu under Oturumlar): one card per error group, most affected first: kind badge (JavaScript / API),
  label (message, or method + path → status), file:line, sessions with share and base (x / n), events, first and last seen,
  the device and browser split, the affected ads (each opens the group's sessions of that ad), up to 5 example sessions,
  "Tüm oturumları aç" (`/sessions?error_group=…`, shown there as a removable chip) and the impact card. Above the cards
  "N / M oturumda en az bir hata"; low data note under 30 sessions.
- **Uyarılar:** a bell in the top bar with the unread count; the popover lists the alerts (newest first) with their sentence and
  a link (Hatalar, Oturumlar filtered to frustrated, Kampanyalar for the ad); following an alert marks it read and
  "Tümünü okundu say" marks all. Unread alerts carry the accent dot. The list refreshes every minute.
- **Isı haritası > Karşılaştır:** a third mode next to Tıklama/Kaydırma: two cohort pickers (ad A; ad B or "Diğer tüm trafik"),
  the two click maps side by side, and the element table with görünme / tıklama / hedef per cohort (pct with x / n, low data
  faded); an element whose difference is significant is highlighted and its differing metrics are bold.

## Faz 3 additions (visitor quality)
- **Oturumlar:** a "Kalite" column (0–100 = score × 100, coloured: qualified green, below the threshold muted, unscored "—")
  with the three reasons in its tooltip, and a filter "Kalite: hepsi / Kaliteli / Düşük / Puanlanmadı". Session detail: a
  quality line (score, mode, reasons as + / − chips).
- **Kampanyalar > Meta tree:** "Ort. kalite" and "Kaliteli %" columns next to "Kaybedilen para" (pct with x / n; low data faded),
  so cheap but low-quality traffic is visible.
- **Şu an sitede:** the quality of each live session once it is 60 seconds old.
- **Ayarlar > Kalite modeli:** mode (Basit / Öğrenen), active version, training date and data size, AUC, PR-AUC and Brier, a
  calibration chart (predicted vs observed per bin, with the diagonal), the strongest features, the training history
  (version, date, sessions / goals, AUC, Brier, kabul / ret with the reason), "Şimdi yeniden eğit", the progress to Öğrenen
  mod while below the threshold ("X oturum ve Y hedef daha gerekiyor"), the Basit mod rules, the feature definitions, and the
  "Örnek veride eğitildi" label on a sample site.

## Faz 4 additions (Meta Pixel and CAPI)
- **Ayarlar > Meta Pixel** (tab after Meta bağlantısı): the scope line ("Reklamlara dokunulmaz; seçtiğin Pixel'e olay
  gönderilir"), Pixel picker with "Listeyi yenile", CAPI token (paste, "kayıtlı" / "Kaldır", never shown), test event code,
  "CAPI gönderimi açık" switch, "Test olayı gönder" with Meta's answer, the mapping table (source, goal and its
  `meta_action_type` with a conflict / suggestion badge, Meta event select, "CAPI ile gönder" switch, seen count), the
  "Nitelikli ziyaretçi" event switch with the confirmation dialog, outbox counts and the last payloads (preview).
- **Kampanyalar > Pixel sağlığı** (sub-tab after Ölçüm denetimi): status cards (each with numbers and "Nerede kontrol
  edilir": the Events Manager path), the event table (bizim / Pixel / CAPI / Meta), pages without Pixel, not-loaded by
  browser and device, dedup and latency, Event Match Quality or "erişilemiyor".
- **Gizlilik:** "Meta'ya ne gider" card (CAPI fields, hashing, consent rule).
- **Bell:** `pixel` alerts open Pixel sağlığı.
