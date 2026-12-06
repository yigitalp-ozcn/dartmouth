# Behavioral analytics metrics

> **Kaybedilen para, tek cümle:** Her reklamı diğer reklamların ortalama dönüşümüyle kıyaslıyoruz; o kadar dönüştürseydi elde edeceği sonuçla gerçekte elde ettiği arasındaki fark, harcamasının boşa giden kısmıdır.

## Attribution and period

Session metrics use the session's start time and inclusive dates in the site's timezone (`sites.timezone`, default `Europe/Istanbul`), defaulting to today and the preceding 13 days. Daily buckets use the same timezone; Meta insights keep the ad account's timezone. The previous period has equal length. Explicit filters always include the site. The tracker reuses a visitor ID across visits and rotates the session after 30 minutes of inactivity. The 30-minute window uses the most recent activity across all tabs, so an idle tab does not split a session that another tab keeps alive. Session attribution includes the landing URL, referrer, classified source, UTM fields, click ID and any supplied ad identifiers. Ad identifiers are text.

Source classification, checked in this order:
- `meta`: an `ad_id` or `fbclid`, or a Meta `utm_source`.
- `email`: `utm_medium=email`, or an email `utm_source` (email, newsletter, mailchimp).
- `google`: `utm_source=google`, or search hosts (Google, Bing, DuckDuckGo, Yahoo, Yandex, Ecosia; subdomains such as `docs.google.com` excluded).
- `organic_social`: social hosts (short hosts such as `t.co` are matched exactly).
- `referral`: any other referrer.
- `direct`: no referrer.

Source is fixed when the session is created. The only later change allowed is from `direct` to `meta`, when attribution arrives in a later batch.

**Ad attribution.** `last` (default): a session belongs to its own `ad_id` (last touch of that visit). `first`: a session belongs to its visitor's first ad, `visitors.first_ad_id` (first touch, for every later visit of that visitor too). Ad set and campaign follow the chosen ad through `meta_ads`. Only the comparison offers `first`; every other screen uses `last`.

## Countable sessions

Every session metric (overview, campaigns, compare, funnel, sessions list, heatmaps, reports, event catalogue, lost money, cohort tests) counts only countable sessions: at least one `page_view` (`page_count > 0`), not a bot (`is_bot`) and not test traffic (`is_test`). A session is a bot when its user agent is a known crawler or tool (the ua-parser bot flag, or curl, wget, python-requests, httpx, aiohttp, Go-http-client, okhttp, axios, node-fetch, HeadlessChrome, Playwright, Puppeteer, PhantomJS, Selenium, "bot", "spider", "crawl"). A session is test traffic when the tracker was opened with `?pc_test=1` (kept for the browser tab) or a request carries `X-Postclick-Test: 1`. Bot and test sessions are stored but excluded. Seeded demo sessions (`is_synthetic`) are countable. Session detail and recording endpoints still open any session by ID.

Low data: a population with fewer than 30 sessions has `low_data=true`. One constant serves every screen: `LOW_DATA_MIN = 30` in `app.query.core`; lost money, cohort tests and every `low_data` flag import it.

**Rates carry their base.** Every rate the API returns comes with its numerator and denominator on the same row (`goal_sessions` / `sessions`, a funnel step's `count` / `prev_count`, a report row's `value` / `sessions`), and every row with a rate carries its own `low_data` (its denominator below `LOW_DATA_MIN`). On Meta rows `low_data` looks only at matched sessions and is independent of `loss_status`. An empty population still returns a rate of 0 (see `cvr` below); the panel shows a rate with a zero denominator as “—” with a tooltip, never as %0.

Recording rate: playable recordings divided by countable sessions. A recording is playable when its chunks contain an rrweb full snapshot (event type 2); otherwise the session's `recording` is `missing`.

## Goals and campaign rows

| Field | Definition |
| --- | --- |
| visitors | Distinct visitor IDs among matching sessions |
| sessions | Number of matching sessions |
| goal_sessions | Matching sessions with at least one event satisfying the selected goal |
| cvr | Goal sessions divided by sessions, rounded to four decimal places. An empty population yields zero. |

An event or custom goal matches its event type. A page goal matches a page-view path by prefix. Repeated matching events in one session count once. By default the primary goal is selected, falling back to the first configured goal. With no configured goal the selected goal is null and goal counts are zero.

A campaign row groups by the classified session source, the captured `utm_campaign` or the captured `ad_id`. Missing and empty dimension values share a null group. Direct and untagged visits are included. The overview's source and campaign tables use the same definitions. A visitor who appears in two groups counts in each and once in the overall distinct-visitor total.

## Overview and comparison

Overview cards compare current values with the previous period. The series includes every day in the selected period, including days with zero sessions.

**Comparison pattern.** In the comparison, each rate cell (`conversion`, `reach`) is tested against the other rows of the same column pooled together (their numerators and denominators summed) with the two-proportion z-test of the cohort test (`app.query.cohort.z_test`). The cell gets `flag = "below"` only when its rate is lower, p < 0.05, and both sides have a denominator of at least `LOW_DATA_MIN`. No other difference is highlighted. Reds that gather in one row point at the ad; reds that gather in one column point at that step of the site.

**Reach.** With columns `funnel_step`, the `reach` cell is the share of the row's sessions that reached that step (the funnel's `rate_first` logic: presence within the session, steps counted independently). The landing step is always 100%.

## Today and the previous period

**Unfinished day.** When the last day of the selected period is today in the site's timezone, that day is unfinished: its series point has `partial=true`, `period.partial_today=true`, and `period.as_of` gives the server time (UTC ISO). Meta spend days use the ad account's timezone, so the Meta tree's period is unfinished when its last day is today in the account's timezone (`partial_today` on that response); lost money is computed unchanged.

**Previous period.** The previous period has the same number of days and ends the day before the selected period starts. While today is unfinished, the previous period's last day is cut at the current local time of day: at 14:30 the previous period's last day counts 00:00–14:30. Every `prev`, `delta_pct` and `delta_pp` uses the cut value. Series entries carry `prev_sessions` and `prev_goal_sessions`, aligned by position (day 1 ↔ the previous period's day 1).

**Change.** Counts and money use the relative change `delta_pct` = (current − previous) / previous. Rates use the point difference `delta_pp` = current − previous (both are 0–1 rates, so 0.004 reads “+0,4 puan”). When the previous value is missing or zero the change is null; for a rate, when the previous denominator is zero. The panel then says “önceki dönemde veri yok”.

The comparison matrix intersects two session dimensions and displays either conversion, distinct visitors or event count. Each cell, row total, column total and grand total is calculated over its own matching sessions. A cell with fewer than 30 sessions has `low_data=true`.

## Funnel and reports

Each configured funnel step counts sessions reaching its matching event or page and also returns the previous step's count as `prev_count` (the landing step returns its own count). The landing step counts all sessions. Step counts use presence within a session. `rate_prev` and `rate_first` divide by the previous and first step counts respectively. The landing step uses 1 for both rates. Later steps with an empty denominator return zero. A funnel with no configured steps returns empty `steps` and `breakdown`.

The biggest drop is chosen only among transitions whose previous step has at least 30 sessions; the funnel and each step carry `low_data`.

Free-form reports count events in the period (site timezone), or distinct visitors or sessions that emitted those events. Every result row also carries the distinct sessions behind it (`sessions`) and its `low_data`. Goal conversion uses session start time. Report day grouping uses event time.

Report measures (v2), over the events of the period (event time, site timezone) of countable sessions, after the event type and the filters: `events` = matching events; `visitors` = their distinct visitors; `sessions` = their distinct sessions; `goal_sessions` = those sessions that reached the goal (anywhere in the session); `cvr` = `goal_sessions / sessions` of the same row (0 when `sessions` is 0, shown “—”); `events_per_session` = `events / sessions`; `sum_prop` / `avg_prop` = sum / mean of the numeric values of the property `prop` on the matching events (events without a numeric value are left out of both). “Diğer” is computed like any row (distinct counts are not summed from the hidden rows). Totals are computed over all matching events, not summed from rows.

## Heatmaps

The click map counts `click` events only; a `rage_click` is already a click and is not counted twice.

Click elements are grouped by `(selector, normalized trimmed click text, sanitized href or empty string)`, never selector alone. Text uses the tracker's 80-character limit and collapsed whitespace. Each group returns a stable composite `key`; its label comes from that group's text, with selector fallback only for empty text. Legacy clicks without href remain valid.

Scroll is measured per page-view instance, not per session and URL. The tracker assigns `props.page_view_id` to the page view and its events, and emits the highest newly crossed threshold (25, 50, 75, 100), at most once per threshold. Hide/show and pagehide must not resend an equal or lower depth. Ingestion ignores equal/lower scroll depths for that instance, including concurrent batches; only accepted events increase event counts and `events_per_session`. Legacy events use the immediately preceding chronological page_view boundary; revisiting the same URL starts another instance. Timeline and `timeline_text` show one maximum scroll row per instance; scroll heatmaps use that same instance's maximum. Raw event responses retain accepted threshold events.

Historical duplicate cleanup is dry-run first, limited to explicitly identified equal/lower scroll events. Ambiguous page boundaries are reported and excluded. Applying requires the reviewed candidate manifest to still match; it never deletes sessions or recordings and recomputes affected event counters.

## Meta spend and cost

Meta data is read-only and comes from the selected ad account of the site.

| Field | Definition |
| --- | --- |
| spend | Sum of `meta_insights_daily.spend` for the selected days, inclusive. |
| impressions, inline_link_clicks | Sums of the same daily rows. |
| sessions, goal_sessions, cvr | As in campaign rows, over sessions matched to the ad (see matching). |
| click_to_site | Matched sessions divided by Meta's `inline_link_clicks`, four decimals. It can exceed 1 (returning tabs, several sessions per click). |
| cost_per_session | spend / matched sessions, two decimals. |
| cost_per_goal | spend / matched goal sessions, two decimals. |

A zero denominator returns null, never zero or infinity. Campaign and ad set rows sum their ads' spend and sessions; their rates are computed from those sums, not averaged.

**Dates.** Meta reports days in the ad account's timezone (`timezone_name`); session days use the site's timezone (`sites.timezone`). A selected day therefore means the account-local day for spend and the site-local day for sessions. The panel shows this as a note next to the cost columns.

**Matching.**
- A session whose `ad_id` equals a synced `meta_ads.id` of the same site is matched to that ad. Missing `adset_id` and `campaign_id` on the session are taken from the ad.
- A session without `ad_id` whose `utm_campaign` equals a Meta campaign name after Turkish-aware lowercasing is a weak match. Both sides go through the same `tr_lower`: trim, map I→ı, İ→i, Ş→ş, Ğ→ğ, Ü→ü, Ö→ö, Ç→ç, then lowercase, so “KIŞ 2026” matches “Kış 2026”. The SQL function `tr_lower` and the Python `app.meta.text.tr_lower` use the identical mapping. Weak matches are listed separately per campaign and never enter spend or cost figures.
- `fbclid` alone never matches a session to an ad.
- A session `ad_id` that is not among the synced ads is unmatched and listed separately.

**Filters.** Date and ad/campaign filters apply to both spend and sessions. Filters that exist only on sessions (device, browser, source, missing attribution) cannot split Meta spend: while one is active, sessions still filter but `cost_per_session`, `cost_per_goal` and `click_to_site` are null and `cost_available=false`, with an explanation in the panel.

**Sync window.** The first sync fetches the last 30 account-local days including today; later syncs refetch the last 3 days, because Meta revises recent data. Rows are upserted by (site, ad, date). Each row also stores Meta's `actions` and `action_values` arrays unchanged (JSONB). `actions` feeds the measurement audit below; `action_values` is stored but not used.

**Link check.** The creative's `url_tags` and the query string of its destination URL are read together.
- `ok`: an `ad_id` parameter whose value is `{{ad.id}}` or the ad's own ID.
- `partial`: at least one `utm_*` parameter but no valid `ad_id`.
- `missing`: neither.

## Lost money

Answers: “if this ad had converted as well as the other ads, how much of its spend would not have been wasted?” Computed in one place, `app.query.insights.compute_losses`; the campaign tree, the overview card and the investigation agent read the same result.

| Field | Definition |
| --- | --- |
| scope | Meta ads of the selected account with spend > 0 **and** at least one matched session in the selected period. Weak matches and unmatched `ad_id`s never enter. |
| baseline_cvr | Over the **other** in-scope ads: Σ goal_sessions / Σ sessions (ratio of sums, not an average of rates). The ad itself is excluded. Four decimals. |
| baseline_goals, baseline_sessions | The numerator and denominator of baseline_cvr (integers), shown next to the rate. Roll-up rows: their in-scope ads' sums. |
| expected_goals | ad sessions × baseline_cvr, two decimals. |
| lost_money | spend × (1 − goal_sessions / expected_goals), two decimals. Negative → 0. goal_sessions = 0 → the whole spend. |
| lost_per_day | lost_money / number of days in the selected period, two decimals. |

`loss_status`, checked in this order (the first that applies wins):
1. `no_spend`: spend is 0.
2. `no_baseline`: no other in-scope ad, or the other ads have 0 goal sessions.
3. `low_data`: the ad has fewer than 30 (`LOW_DATA_MIN`) matched sessions, or the other ads together have fewer than 30.
4. `ok`.

Unless the status is `ok`, `lost_money` and `lost_per_day` are null (`baseline_cvr` and `expected_goals` are still given when they can be computed). Calculations use unrounded values; only the output is rounded.

**Filters.** While a session-only filter (device, browser, source, missing attribution) is active, all five fields are null, like the other cost figures (`cost_available=false`). The ad and campaign filters only choose which rows are shown: the comparison group is always every ad of the account in the period, so filtering to one ad does not turn it into `no_baseline`, and an ad's number does not depend on what else is displayed. Accordingly, an ad's sessions and goal sessions in the Meta tree count every session matched to it in the period; the `utm_campaign` filter does not split them.

**Ad set, campaign and totals rows.**
- `lost_money`, `lost_per_day`, `expected_goals`: sums over the child ads whose status is `ok`; ads with null values do not enter. Null when no child ad is `ok`.
- `loss_partial`: true when at least one child ad has a null `lost_money` (panel mark “kısmi”).
- `baseline_cvr`: Σ goal_sessions / Σ sessions of the in-scope ads in the row. On the totals row this is the account's ad conversion rate, shown in the column header.
- `loss_status`: `ok` if any child is `ok`; otherwise the children's common status; `low_data` if they differ.

The overview's lost-money card reads the totals row of the same response, so its total always equals the sum of the ad rows.

**Previous period (`compare=previous`).** The tree is computed a second time for the previous period (“Today and the previous period”) and each node gets `prev` = `{spend, sessions, goal_sessions, cvr, lost_money}`; the previous lost money comes from the same `compute_losses` over every ad of the previous period. Spend is stored per account-local day, so a cut previous day keeps its whole-day spend while its sessions are cut. Without the parameter `prev` is not computed.

## Measurement audit

Puts the conversions Meta counts per ad next to the goal sessions we count, to catch measurement problems (double counting, a Pixel that does not fire).

**Mapping.** `goals.meta_action_type` (nullable) names the Meta `action_type` that corresponds to the goal. Defaults by the goal's event name, applied when a goal is created without one (and once to existing goals when the column is added):

| Goal event | meta_action_type |
| --- | --- |
| `purchase` | `offsite_conversion.fb_pixel_purchase` |
| `add_to_cart` | `offsite_conversion.fb_pixel_add_to_cart` |
| `form_submit`, `lead` | `lead` |
| `complete_registration` | `offsite_conversion.fb_pixel_complete_registration` |

Page goals and other events get no default. A user can clear or change the mapping; it is never re-filled automatically.

**Values per ad, selected period.**
- `meta_count`: the sum of `value` over the entries of `meta_insights_daily.actions` whose `action_type` equals the mapping exactly, on the selected (account-local) days. Several types are never added together: `purchase`, `omni_purchase` and `offsite_conversion.fb_pixel_purchase` describe the same sale.
- `our_goal_sessions`: matched goal sessions, as in the Meta tree.
- `diff` = meta_count − our_goal_sessions. `ratio` = meta_count / our_goal_sessions, four decimals, null when ours is 0.

`status`, checked in this order:
1. `no_mapping`: the goal's `meta_action_type` is empty (every row then has this status).
2. `insufficient`: both sides are below 10.
3. `consistent`: |meta − ours| / max(meta, ours) < 0.25.
4. `over` (Meta counts more): meta > 1.25 × ours — possible double counting or a wrong event.
5. `under` (Meta counts less): meta < 0.75 × ours — the Pixel may not fire on that page, or the event is missing.

Because `consistent` is checked first, a row is `over` only from about 1.33 × ours upwards (13 vs 10 is consistent, 14 vs 10 is over); every row that is not consistent is either `over` or `under`.

Our number counts **sessions** that reached the goal; Meta's counts **events** (including view-through conversions and other attribution windows). They are not the same thing; the panel shows this note next to the table. Rows: ads of the account with spend, a matched session or a non-zero `meta_count` in the period; the ad and campaign filters narrow them. While a session-only filter is active the audit is unavailable (`available=false`, numbers and statuses null), because Meta's counts cannot be split by device, browser or source.

## Summary (Genel bakış “Özet”, `app.query.summary`)

Rule-based, no model. Every number comes from the functions the other screens use, for the same period and filters, so the summary always equals them. Sentences, in this order, at most four; a sentence whose condition fails is left out:
1. `top_loss`: the Meta tree's `top_loss_ad` (an `ok` ad with the largest `lost_money` > 0): its lost money and daily loss, its conversion and its comparison rate (`baseline_cvr`, the other ads). Needs cost figures (`cost_available`).
2. `measurement`: among measurement-audit rows with status `over` or `under`, the one with the largest |diff|: Meta's count against our goal sessions, with the likely cause (double counting for `over`, a Pixel that does not fire for `under`).
3. `funnel_drop`: the largest drop among funnel transitions whose previous step has at least `LOW_DATA_MIN` sessions; plus the device where that drop is largest, only when that device's drop differs from the other devices' together by the two-proportion z-test (p < 0.05, both sides at least `LOW_DATA_MIN` sessions).
4. `trend`: the change against the previous period (“Today and the previous period”) of sessions (`delta_pct`) or of the conversion rate (relative change, shown in points), when its absolute value is above 10%; the larger of the two.

With no sentence the card reads “Henüz öne çıkan bir şey yok. Veri arttıkça burada özet görünecek.” Money is shown in whole units of the account currency, rates as in the panel.

Actions, in this order, at most three: “Bu reklamın oturumlarını izle” (the `top_loss` ad's sessions that did not reach the goal and have a playable recording), “Bekleyen bulguyu incele” (the pending finding with the largest `lost_per_day`), “Ajanla incele” (the investigation of the `top_loss` ad; agent only), “Ölçümü düzelt” (Ayarlar > Hedefler when the goal has no Meta mapping, otherwise the measurement audit), when a measurement sentence exists.

## Live visitors (`app.query.live`)
A live session is a countable session whose last event is at most 5 minutes old (`ended_at >= now() - 5 min`). It ignores the date filter and every other panel filter. `from_meta` counts live sessions with an `ad_id`. The current page is the path of the session's last `page_view`. The demo site gets no invented live visitors: only real visits (for example to `/store`) appear.

## Channel journey (`app.query.journeys`, Yolculuk)
Per visitor. The population is visitors with at least one countable session started in the period.
- **First touch** = the visitor's `first_source` (`visitors`; the source of their first session ever, which may lie before the period). Missing → `direct`.
- **Last touch** = the source of the visitor's first goal-reaching session in the period; without one, the source of their last session in the period.
- **Outcome** = "Dönüştü" when the visitor has a goal-reaching session in the period, else "Henüz dönüşmedi". The goal is the selected one (`goal`) or the primary goal.
- `level=source` uses the source (`meta`, `google`, `organic_social`, `referral`, `direct`, `email`). With `level=campaign|ad` a Meta touch is split by the Meta campaign / ad name (first touch from `visitors.first_ad_id`, last touch from the session's `ad_id`); an unknown ad id keeps its raw id, a Meta touch without an ad id is "Meta · Reklamsız / bilinmiyor". Non-Meta touches keep their source.
- A node's `visitors` are the visitors passing through it, `conversions` those of them who converted, `rate` = conversions / visitors, `low_data` = visitors < 30 (`LOW_DATA_MIN`).
- Nodes of the first two columns with fewer than 3% of the column's visitors merge into one "Diğer (n)" node per column, n = the number of merged channels. A merge of a single channel keeps it as is.
- A visitor id lives in one browser: different devices count as different visitors, and the panel says so.

## Path exploration (`app.query.paths`, Yollar)
Built from the `page_view` paths of countable sessions in the period (panel filters `ad_id`, `device` apply). Consecutive equal paths (after grouping) are one step. `group=first_segment` replaces a path with more than one segment by its first segment plus `/*` (`/products/kaban` → `/products/*`); `/` and one-segment paths (`/cart`) stay as they are.
- **Forward** from an anchor: `start_kind=session` → the session's first page is step 1; `start_kind=page` → sessions that viewed the page (`start`, grouped the same way); step 1 is the next different page after its first view; `start_kind=event` → sessions with the event `start`; step 1 is the first page viewed after the event that differs from the page the event happened on.
- **From a funnel step** (`start_kind=step`, `start` = a `funnel_steps.key`): the anchor is the step's own match, the same rule as the funnel (`core.step_sql`: a page step is a `page_view` whose path starts with `match`, an event step is the event `match`), at its first occurrence. Going forward, step 1 is the first page viewed after the anchor that differs from the page the anchor happened on (as for an event). The root's `sessions` equals that step's funnel `count` for the same filters, and its label is the step name. The landing step (kind `session`) is the same as `start_kind=session` (session start forward, the goal backward). An unknown step key is an error.
- **Backward** (“Hedeften önce”): sessions that reached the goal (`goal` or primary; `start_kind=page|event` with `start` sets another anchor). Step 1 is the page on which the anchor happened (the last page view at or before it), step 2 the different page before it, and so on.
- At most `steps` levels (1–5, default 4). Per level at most 5 branches by sessions, then one "Diğer" branch for the rest (a leaf: it is not opened further); sessions without a further step are the node's `exits`: shown as "çıktı" going forward and as "burada başladı" going backward (no earlier page).
- A node's `sessions` follow its whole path from the anchor; `goal_sessions` of them reached the goal in that session; `low_data` = sessions < 30.

## Consent mode (`sites.consent_mode`, tracker)
The site chooses how the tracker identifies a visitor; attribution never depends on it: `ad_id`, `adset_id`, `campaign_id`, `fbclid` and the UTMs are written to every session in every mode. Only the visitor id changes.
- `persistent` (default, the behaviour before this setting): a random visitor id kept in the browser (`localStorage.pc_v`).
- `daily`: a new random id every browser-local day, kept only in a cookie that expires at the next local midnight (`pc_vd`); nothing is kept in `localStorage`, and keys left from another mode are removed when the tracker loads. The same person on two days is two visitors. `first_ad_id` is the first ad of that day.
- `ask_first`: behaves as `daily` until the site calls `postclick.consent(true)`; from then on as `persistent`, starting from that day's id, and the browser remembers the consent (`localStorage.pc_consent`). `postclick.consent(false)` removes the persistent id and the consent and returns to `daily`.
- The tracker reads the mode from `GET /t-config` when it loads (browser cache at most 1 hour). Until the answer arrives events wait in memory; without an answer within 3 seconds that page uses `daily`.
- Effect on numbers: in `daily` the visitor count is “Günlük tekil ziyaretçi” (a visitor is a browser on one day); a visitor returning another day and the channel journey across days cannot be joined. Sessions, goals, conversion rates and attribution are unaffected. Visitor counts across `consent_mode_changed_at` are not comparable; charts mark that day.

## Retention (`sites.retention_days`, `sites.recording_retention_days`, `app.maintenance.retention`)
- `retention_days` ∈ {30, 90, 180, 365, 730} (default 365): sessions whose `started_at` is older than that many days are deleted with their events, recording chunks and recording files; a visitor left without sessions is deleted too.
- `recording_retention_days` ∈ {30, 60, 90} (default 90): recordings of older sessions are deleted (chunks and files); the session keeps its events, `has_recording` and `has_full_snapshot` become false and `recording_deleted_at` is set. Such a session's recording state is `expired`, not `missing`. “Kayıt oranı” counts recordings that still exist.
- Synthetic sessions of is_sample=true sites and their recordings are exempt from retention; real sessions follow normal periods. Preview and apply share this rule; retained synthetic visitors are preserved.
- Meta tables and findings are never deleted; a finding's evidence session that no longer exists is shown as deleted.
- The cleanup runs once a day for every site and immediately when a site shortens a period (the preview counts exactly what that run deletes). Every run that deletes something writes one `privacy_log` row (`retention`) with counts only. Deletion cannot be undone. Deletion runs in batches of 5,000 sessions, one short transaction each under a per-site advisory lock (no table lock), so `/collect` never waits behind it; files go after each batch commits.

## Visitor data request
`GET /api/privacy/visitor/{id}` exports one visitor's sessions and events (recordings excluded; per session whether one exists). `DELETE` removes the visitor's sessions, events, recording chunks and files and the `visitors` row, and writes one `privacy_log` row (`visitor_delete`) with counts only — never the visitor id. In `daily` mode an id covers one day only.

## Frustration score (`app.query.frustration`, `sessions.frustration_score`)
A rule-based 0–100 score per session with fixed weights, and an explicit breakdown (`sessions.frustration_signals`:
`{"rage_click": {"count": 2, "points": 30}, "js_error": {"count": 1, "points": 20}}`, only signals that occurred).
Score = min(100, Σ min(cap, count × points)). A session with no signal scores 0 with `{}`.

| signal | label | detected from | points | cap |
| --- | --- | --- | --- | --- |
| `rage_click` | öfkeli tıklama | tracker: ≥3 clicks within 1 s and 30 px | 15 | 45 |
| `dead_click` | ölü tıklama | tracker: a click on an interactive-looking element followed within 1 s by no DOM change, no navigation and no network request | 10 | 30 |
| `js_error` | JavaScript hatası | tracker `js_error` | 20 | 40 |
| `api_error` | API hatası | tracker: fetch/XHR status ≥ 400 or a network error (status 0); only status, method and URL path are kept | 15 | 30 |
| `slow_load` | yavaş yükleme | tracker: navigation load ≥ 3000 ms (Navigation Timing) | 10 | 20 |
| `button_retry` | butona tekrar tıklama | server: ≥3 clicks on the same button-like selector in one page view, when that selector had no rage click there | 10 | 20 |
| `field_retry` | alana tekrar tıklama | server: ≥3 clicks on the same form field selector (`input`, `select`, `textarea`) in one page view | 10 | 20 |
| `page_loop` | sayfa döngüsü | server: ≥2 returns between the same two pages (A→B→A→B; consecutive repeats of a page count once) | 10 | 20 |
| `quick_skim` | hızlı tüketim | server: ≥3 page views and on ≥60 % of them a stay < 2 s with < 2 clicks (stay = next page view, the last one until the session end) | 15 | 15 |
| `low_activity` | düşük etkinlik | server: a gap > 10 s without any click or scroll (between session start, clicks, scrolls and session end) | 5 | 5 |

Button-like selector: its last part is `button…`, `a…`, `input[type=submit|button]`, has `[role=button]`, or a class containing
`btn`/`button`. Page view = `props.page_view_id`, else the time between two `page_view` events.
**Frustrated session** = score ≥ 30 (`FRUSTRATED_MIN`). "Zorlanan oturum %" = frustrated / scored sessions (unscored, still-open
sessions are left out of both); low data below 30 scored sessions.
**When:** a session is scored once it is closed (`ended_at` older than 30 minutes; the API's 5-minute loop picks unscored or
changed sessions, `frustration_at < ended_at`) and all sessions that started in the last 35 days are rescored by the nightly job,
so a weight change reaches recent data; `python -m app.maintenance.frustration --all` rescores everything.

## Impact card (`app.query.impact`, `GET /api/impact`)
"Bu davranışı yaşayan N oturum: dönüşüm %a (diğerleri %b, M oturum). Fark anlamlı (p = …). Bu reklamın kaybındaki payı
yaklaşık ₺X." Population = countable sessions of the period with the usual filters (ad, device, …). Matched = sessions that
meet the condition; others = the rest of the same population. Conversion = the selected (else primary) goal.
Conditions (exactly one): `has_signal` (a frustration signal), `has_event` (event type), `page_prefix` (a page view under the
path), `clicked` (`{"selector": …, "path": …?}`: a click or rage click on the element, optionally on that page),
`dropped_before_step` (a funnel step key: reached the previous step, not this one), `error_group` (an error group id, see
"Error groups").
Test: the two-proportion z-test of the cohort test. **Significant** iff p < 0.05 and both groups have ≥ 30 sessions; otherwise
the card says the difference is not significant and shows **no amount**. Loss share (only with an ad, only when significant and
the matched group converts worse, and only when the ad has `loss_status: ok`): the finding formula — the ad's lost money (and
lost_per_day) × share of the ad's non-goal sessions (all devices) that meet the condition (and the device filter), capped at the
ad's lost money.

## Session moments (`session_detail.moments`, player markers)
Markers on the player's time line, in session time (`t_ms`), one per event of these kinds: `frustration` (`rage_click`,
`dead_click`, `slow_load`), `error` (`js_error`, `api_error`), `goal` (the first event that meets the primary goal: its event
type, or a page view under its path), `cart` (`add_to_cart`), `page` (every `page_view` but the first). "Sadece önemli
anlar" skips while playing: when the next marker is more than 4 s ahead, the player jumps to 1 s before it; after the last
marker it plays on.

## Session summary (`app.agent.summary`, `session_summaries`)
"Özetle" (session detail) and the agent tool `summarize_sessions`. The model reads only the session's masked Turkish timeline
(the redaction of agent.md, at most 60 lines) and a few facts (device, duration, goal reached, furthest step, frustration
signals with their counts), and writes 3–4 Turkish sentences. Number guard: every number in the summary must appear in that
input (0–10 are always allowed); a summary that fails gets one correction call, then the rule template (built from the facts
only). A model or corrected summary is cached in `session_summaries` with a hash of its input; a changed timeline makes a new
one. The template is not cached. Agent off: no summary (the button is hidden; the endpoint answers 409).

## Error groups (`app.query.errors`, `GET /api/errors`)
`js_error` and `api_error` events of the population grouped by a key: JS = message (first 200 characters) + file (without
query and fragment) + line; API = method + path (segments that are digits, UUIDs or 16+ hex characters become `:id`) + status
(0 = network error). Group id = first 12 hex of md5(key). Per group: events, sessions (distinct sessions with the error),
share = sessions / sessions of the population, first and last seen (within the period), the ads, devices and browsers of the
affected sessions (session counts), up to 5 recent sessions. Low data: fewer than 30 sessions in the population. The impact
card condition `{"error_group": id}` = the session had an event of that group.

## Spike alerts (`app.maintenance.alerts`, `alerts`)
Checked every 10 minutes (`ALERTS_DISABLED=1` turns it off). Rate in a window = affected / base; the baseline is the mean of
the same window's rate on each of the previous 7 days (a day with no base counts as 0). **Alert** iff affected ≥ 10 and rate
> 3 × baseline.
| kind | window | affected / base |
| --- | --- | --- |
| `error_spike` (per error group) | the last hour | sessions with an event of the group in the window / sessions with any event in the window |
| `frustration_spike` | sessions that ended 90–30 minutes ago (scored by then) | frustrated / scored sessions |
| `quality_drift` (per site, nightly) | the last 7 days | see "Visitor quality score" (≥ 300 sessions; actual vs expected goals) |
| `pixel` (per status, daily) | the last 7 days | see "Pixel health" |
| `ad_loss_spike` (per ad, daily) | yesterday (site timezone) | the ad's lost money yesterday vs the mean of its daily lost money on the 7 days before; affected = the ad's non-goal sessions yesterday; only `loss_status: ok` days |
One alert per (kind, key) per window (hour, or day for the ad), and none while the same (kind, key) has an alert from the last
6 hours. Pixel problems (Faz 4) use the same table. No e-mail or Slack.

## Heatmap comparison (`app.query.heatmap.heatmap_compare`, `GET /api/heatmap/compare`)
Two cohorts on the same page and device: ad A vs ad B, or ad A vs `others` (every session not from ad A, last touch). Unit =
page view of the path (`props.page_view_id`; device as in the scroll map: mobile includes tablet). Elements = the 5 most
clicked (selector + text, both cohorts together) and up to 3 more that lead to the goal (most goal sessions among their
clickers), at most 8. Element position = median of click y / page height. Per element and cohort:
- **görünme** = page views whose deepest scroll threshold (25/50/75/100, the tracker sends the first one on load) reaches the
  element's band (its position rounded up to the next 25, at least 25) / page views;
- **tıklama** = page views with a click on the element / page views;
- **hedef** = sessions that clicked it and reached the goal / sessions that clicked it.
Every rate carries its numerator and denominator and is low data below 30. A metric differs when the two-proportion z-test gives
p < 0.05 with both denominators ≥ 30; an element with such a metric is highlighted.

## Visitor quality score (`app.query.quality`, `sessions.quality_score`)
A 0–1 estimate, before the goal, of "will this session reach the primary goal?". It is computed from the **feature window**:
the session's events from its start up to 60 seconds, or up to (not including) the first event that meets the primary goal,
whichever comes first. Nothing after the window is used (no leakage). Only countable sessions (`core.where()`) are scored.
A session is scored once it is 60 seconds old or closed (30 minutes without events), also while it is live; the score is
written to `quality_score` (0–1), `quality_model_version` (0 = Basit mod) and `quality_reasons` (the three strongest
features), with `quality_at`. The background job scores every minute; `GET /api/live` scores its unscored sessions that are
60 seconds old before answering. The seed scores the sample site and trains its model.

**Features** (one definition, `app.query.quality.FEATURES`; the panel and the agent read their labels from it). The visitor
id, IP, city, the ad and any personal data are never features.

| key | group | definition (feature window) |
| --- | --- | --- |
| `pages` | behaviour | page views (capped at 10) |
| `max_scroll` | behaviour | deepest scroll threshold reached (0, 25, 50, 75, 100) |
| `product_view` | behaviour | 1 if a product or price page was seen: a `view_item` event, or a page under `/products/`, `/product/`, `/urun/`, `/p/`, `/pricing`, `/fiyat` |
| `custom_events` | behaviour | events other than the tracker's own types and the standard commerce events (`view_item`, `add_to_cart`, `begin_checkout`, `add_payment_info`, `purchase`), e.g. `size_chart_open`; capped at 10 |
| `add_to_cart` | behaviour | 1 if `add_to_cart` |
| `form_start` | behaviour | 1 if `form_start` |
| `clicks` | behaviour | clicks (capped at 30) |
| `frustration` | behaviour | `rage_click`, `dead_click`, `js_error`, `api_error`, `slow_load` events (capped at 10) |
| `first_interaction_s` | behaviour | seconds from the start to the first click or scroll (60 when none) |
| `device_mobile`, `device_tablet` | context | the session's device (desktop = both 0) |
| `in_app_browser` | context | 1 in the Facebook / Instagram in-app browser |
| `landing_<group>` | context | the landing page group: `home` (`/`), `product`, `blog` (`/blog`), `cart` (`/cart`, `/checkout`), `other` |
| `source_<source>` | context | `meta`, `google`, `organic_social`, `referral`, `email`, `direct` |
| `hour_sin`, `hour_cos` | context | the local hour of the start (site timezone) on a circle |
| `returning` | context | 1 if the visitor had an earlier session on the site; only when the site's `consent_mode` is `persistent` (otherwise 0: a visitor is a day) |

**Basit mod** (rule based, `model_version` 0): 10 points, plus the table, clamped to 0–100, divided by 100.

| rule | points |
| --- | --- |
| product or price page seen | +15 |
| scroll ≥ 50 % | +10 |
| a custom event (e.g. size chart) | +10 |
| 2 or more pages | +10 |
| form started | +10 |
| added to cart | +35 |
| returning visitor | +10 |
| no click or scroll in the window | −10 |
| each frustration event | −10 (at most −30) |
The reasons are the three rules with the largest absolute points.

**Öğrenen mod** (`quality_models`, scikit-learn). Training data: the site's closed countable sessions that started in the
last 90 days; label = the session reached the primary goal. **Threshold to learn: at least 1,000 such sessions and at
least 50 goal sessions** (`LEARN_MIN_SESSIONS`, `LEARN_MIN_GOALS`); below it the site stays in Basit mod and the panel shows
how many sessions and goals are missing.
- Split by time: sessions sorted by start; the last 20 % is the test set, the rest trains.
- Two candidates: logistic regression (L2, standardised features) and `HistGradientBoostingClassifier`; each is calibrated on
  the training set (`CalibratedClassifierCV`, 3 folds, isotonic with ≥ 200 training goals, otherwise sigmoid).
- Test metrics: AUC, PR-AUC (average precision), Brier score, base rate, and a 10-bin calibration table (mean predicted,
  observed rate, sessions per bin).
- Choice between the candidates: the lower test Brier score (calibration first); a tie goes to the higher AUC.
- **Promotion:** with no active model, the chosen candidate becomes active when its test AUC ≥ 0.60. With an active model,
  the active model is scored on the same new test window; the candidate becomes active iff its AUC ≥ active AUC + 0.01 and
  its Brier ≤ active Brier. Otherwise the active model stays and the training is recorded as rejected with the reason.
- Every training is a `quality_models` row: version, time, sessions and goals (train / test), both candidates' metrics,
  feature importances (logistic: |standardised coefficient|; boosting: permutation importance on the test set, AUC drop),
  `active`, `decision` and `reason`, and `is_sample` (trained on a sample site: the panel says "Örnek veride eğitildi").
- Retraining: nightly, and with "Şimdi yeniden eğit". After a promotion the last 35 days are rescored.
- Explanation per session (the three strongest features): logistic = coefficient × standardised value; boosting = the change
  in probability when the feature is set to its training median (occlusion). Each reason is `{feature, direction: "+"|"−",
  value}`. One-hot features (device, landing group, source) and the in-app browser explain a score only when present, and
  the hour features never do.
- **Drift check** (nightly, active model): closed sessions of the last 7 days scored by the active model; expected goals =
  Σ scores, actual = goal sessions. Alert `quality_drift` (bell) when there are ≥ 300 sessions and |actual − expected| >
  3 × √expected and > 30 % of expected.

**Kaliteli ziyaretçi** (`QUALIFIED_MIN`): score ≥ 0.50 in Basit mod, ≥ 0.20 in Öğrenen mod (a calibrated 20 % chance to
convert). Per ad (Meta tree, agent): average quality = mean score of the scored sessions; qualified share = qualified /
scored sessions (with both numbers; low data below 30 scored sessions). Unscored sessions are null, never 0.

## Meta Pixel and Conversions API (`app.meta.capi`, `capi_*` tables)
Postclick still never changes ads. From Faz 4 it **sends events to the Pixel (dataset) the site selects**, only when the
site turns CAPI on; the Ayarlar and Gizlilik texts say so.

**Pixel.** `GET /act_{account}/adspixels?fields=id,name,last_fired_time` with the Meta connection (stored in
`meta_pixels`; one `is_selected`). A sample site has a fixed sample Pixel and never calls Meta.

**Token.** Path A (default): the site pastes a Conversions API access token generated in Events Manager > the Pixel >
Settings > Conversions API. It is Fernet-encrypted (`capi_config.token_encrypted`) and never appears in a response or a
log (responses say only `token_set`). Path B (later): `business_management` in Facebook Login for Business; not enabled.

**Event mapping** (`capi_mappings`, one row per source). Source = a Postclick event type, or `goal:<id>` for a page goal.
Meta event = a standard event (`PageView`, `ViewContent`, `AddToCart`, `InitiateCheckout`, `AddPaymentInfo`, `Purchase`,
`Lead`, `CompleteRegistration`) or a custom name (`^[A-Za-z][A-Za-z0-9_]{0,49}$`). Each row has `send_capi`. Defaults
(created on first read): `page_view`→`PageView`, `view_item`→`ViewContent`, `add_to_cart`→`AddToCart`,
`begin_checkout`→`InitiateCheckout`, `purchase`→`Purchase`, `form_submit`→`Lead`, all with `send_capi` on.
Consistency with the measurement audit: a goal's `meta_action_type` must belong to the Meta event its source maps to
(`Purchase`: `purchase`, `omni_purchase`, `offsite_conversion.fb_pixel_purchase`; `AddToCart`: `add_to_cart`,
`omni_add_to_cart`, `offsite_conversion.fb_pixel_add_to_cart`; `Lead`: `lead`, `offsite_conversion.fb_pixel_lead`;
`InitiateCheckout`: `initiate_checkout`, `omni_initiated_checkout`, `offsite_conversion.fb_pixel_initiate_checkout`;
`ViewContent`: `view_content`, `omni_view_content`, `offsite_conversion.fb_pixel_view_content`; `AddPaymentInfo`:
`add_payment_info`, `offsite_conversion.fb_pixel_add_payment_info`; `CompleteRegistration`: `complete_registration`,
`offsite_conversion.fb_pixel_complete_registration`; a custom event: `offsite_conversion.fb_pixel_custom` or
`offsite_conversion.custom.*`). Otherwise the row shows `conflict` with the expected types; an empty `meta_action_type`
shows the suggestion. Saving a conflicting row is allowed but stays flagged.

**Qualified visit event** (`PostclickQualifiedVisit`, custom; `capi_config.quality_event`, default off). Sent once per
session when its quality score first reaches the qualified threshold of its mode, `event_id = "pcq-" + session id`,
`custom_data: {quality_score, model_version}`. Turning it on needs the confirmation "Bu bir tahmindir; Meta'da bu olaya
göre optimizasyon yaparsan kampanyan bu tahmine göre öğrenir."

**Tracker.** Each `page_view` carries `pixel_present` (a `fbq` function or a `connect.facebook.net/*/fbevents.js` script on
the page) and `pixel_loaded` (`fbevents.js` has run: `fbq.callMethod` exists), re-read 2.5 s after the page view, before
the first send. The tracker wraps `window.fbq` (also when the Pixel loads later: an accessor on `window.fbq`, and the
calls still waiting in the Pixel stub's queue): every `track`, `trackCustom` and `trackSingle(Custom)` call becomes a
`pixel_event` event `{event_name, event_id, custom}`; a call without `eventID` gets `"pc-" + uuid` added, so the Pixel
and our record carry the same id. `pixel_event` is internal: it is not a custom event, a funnel step, a report event or a
quality feature. `context.fbp` / `context.fbc` come from the `_fbp` / `_fbc` cookies (`fbc` built as
`fb.1.<ms>.<fbclid>` from the session's `fbclid` when there is no cookie), and `context.consent` is true while the tracker
uses a persistent id; in `ask_first` before consent the tracker sends no `fbp` / `fbc`.

**Outbox** (`capi_outbox`). `/collect` only inserts rows (never waits for Meta) and keeps the session's matching data
(IP, user agent, `fbp`, `fbc`, consent, the page origin) in `capi_session_ctx` for 3 days; outbox payloads never keep
the full IP: for each accepted event of a countable
session (not bot, not test) whose source maps with `send_capi`, when `capi_config.enabled`. The worker (every 10 s)
takes rows at least 20 s old:
- `event_id`: the `pixel_event` of the same session and page view with the mapped Meta event name, at most 10 s from the
  event and not already used; otherwise `"pc-" + <hash of the event>` (no browser twin: nothing to deduplicate).
- Payload: `event_name`, `event_time` (event, unix s), `event_id`, `action_source: "website"`, `event_source_url` (the
  site URL of the page, query cleaned like the tracker), `user_data` and `custom_data` (`purchase` / goal events with a
  `value`: `value`, `currency` (event currency, else the account currency, else TRY)). `user_data`:
  `client_ip_address`, `client_user_agent`, `fbp`, `fbc`, and `external_id` = SHA-256 of the visitor id only with a
  persistent id (`persistent` mode, or `ask_first` after consent). In `ask_first` without consent no user data may go to Meta, and Meta rejects
  a website event without user data, so such a row is `skipped` (`no_consent`) and never sent. E-mail and phone are never collected or
  sent. The stored payload keeps the IP masked (last octet / last 80 bits zeroed) once the row is sent or skipped.
- Sending: `POST /{pixel_id}/events` (`data` up to 1,000 events, `access_token` and `test_event_code` in the body, never
  the URL). Success: `sent`, `sent_at`, `response {events_received, fbtrace_id}`. Error: `attempts + 1`, next try after
  2^attempts minutes; after 5 attempts `failed` with `last_error`.
- Finished rows (sent, failed, skipped, preview) are deleted after 90 days. Deleting a visitor or sessions (privacy, retention) deletes their
  outbox rows and matching data too.
- A sample site never calls Meta: rows become `preview` ("gönderilecekti") with the full payload.
- "Test olayı gönder" sends one `PageView` now (test code included when set) and shows `events_received` and
  `fbtrace_id`; on a sample site it returns the payload only.

## Pixel health (`app.query.pixel`, `GET /api/meta/pixel-health`)
Period and site filters as everywhere (dates in the site timezone; countable sessions). Per mapped Meta event:
- `ours`: our events of the mapped source; for the primary goal also `goal_sessions`.
- `pixel`: `pixel_event` with that name in page views whose `pixel_loaded` is true (a Pixel that never loaded sent
  nothing).
- `capi`: outbox rows of the event by status (`sent`, `failed`, `preview`, `pending`, `skipped`).
- `meta_reported`: the event's action types summed over the insights of the selected account's ads (the measurement
  audit's numbers: for the primary goal exactly the audit's total `meta_count`); null without a mapping or a connection.
- `pixel_ratio` = pixel / ours (null when ours = 0).
Site-wide:
- `pages_without_pixel`: page paths whose page views have `pixel_present = false`: page views, sessions, share of the
  path's page views.
- `not_loaded`: sessions with a Pixel on a page but `pixel_loaded = false` on all of them, share of sessions with a
  Pixel; by browser and by device (with numerators and denominators).
- `dedup_rate`: CAPI rows (sent or preview) whose `event_id` is also a `pixel_event` of a loaded page view / CAPI rows.
- `latency_s`: median of `sent_at − event_time` over sent / preview rows.
- `dataset_quality`: Event Match Quality per event from `GET /{pixel}/dataset_quality?fields=web{event_match_quality,
  event_name}` when Meta allows it (CAPI token, then the connection token); otherwise `{available: false, reason}` —
  never invented. Not called for a sample site ("örnek sitede erişilemiyor").
Statuses (each with its numbers; low data = denominator below 30 never raises one):
| status | rule |
| --- | --- |
| `pixel_missing_pages` | a path with ≥ 30 page views has `pixel_present = false` on more than 10 % of them |
| `pixel_blocked_high` | `not_loaded` share > 20 % |
| `pixel_undercount` | an event with ours ≥ 30 has pixel < 75 % of ours |
| `pixel_overcount` | an event with ours ≥ 30 has pixel > 125 % of ours (double firing) |
| `capi_failing` | failed / (sent + failed) > 5 % with ≥ 30 rows |
| `no_dedup` | `dedup_rate` < 50 % with ≥ 30 CAPI rows |
A site with no Pixel on any page view in the period has status `no_pixel` and raises no alert. `pixel_blocked_high`
also applies when one browser or device with ≥ 30 Pixel sessions has a not-loaded share above 20 %.
`ok` when none applies. Each status raises the bell alert `pixel` (key = status, daily, quiet period as above).

## Cohort test (agent, `app.query.cohort.compare_cohorts`)
Two-proportion z-test (p from `math.erfc`, no scipy). Pass iff `p < 0.05` AND `n_ad ≥ 30` AND `n_cmp ≥ 30` (`LOW_DATA_MIN`) AND the effect direction matches the hypothesis. Comparison group = sessions of **other ads** with the same device filter, same period.

## Rules (measurable hypothesis, JSON in `findings.rule`)
```json
{ "cohort": {"ad_id": "120210000000000001", "device": "mobile"},
  "condition": {"after_event": "size_chart_open"},
  "outcome":   {"not_event": "purchase"} }
```
Supported: `condition.after_event` (optional), `condition.has_event`, `condition.has_rage_click`, `condition.has_error`, `condition.page_prefix`, `condition.has_signal` (a frustration signal key, the session's `frustration_signals` contains it); `outcome.event` / `outcome.not_event` / `outcome.exit_within_s`. rate = sessions matching outcome among sessions matching cohort+condition.
Finding `lost_per_day` = the ad's `lost_per_day` (Lost money, above) × share of the ad's non-goal sessions that match the rule, capped at the ad's `lost_per_day`. Agent texts show money in the ad account's currency, whole units (`günde yaklaşık ₺284`).
