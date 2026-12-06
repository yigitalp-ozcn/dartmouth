# Lina Studio sample scenario

The seed creates one sample site, `demo`, for Lina Studio, an online clothing store. Its domain is `lina-studio.example`. All panels read this site's data through the analytics API. The seed uses 90 consecutive UTC days ending on the run date: the last 28 days enable a 14-day overview and an equally long comparison period, and the 62 days before them are the scenario's history, in which each problem starts on its own day (see “90-day history”).

## Safe maintenance

The seed is an explicit maintenance command, never an automatic deploy/startup action. Its default is a read-only dry run; application requires an explicit apply command and the reviewed plan. It upserts the demo site with `is_sample=true` and replaces only seed-owned synthetic data. It must not delete the site row, real sessions, real recordings, real conversations or any other site's data. In particular `s-d702a5b5-47fc-49a0-96d5-3a573635730b` remains real (`is_synthetic=false`) and its recording is preserved. Repeated application is idempotent. The preview lists, per table, the exact affected row count with its ids (a sample of at most 200 ids when longer, plus a checksum over all ids), the protected real sessions found by query (demo-site sessions with `is_synthetic=false`, with their event counts), the Meta conversion (current source/account to sample / “Lina Studio Reklam Hesabı” / TRY / Europe/Istanbul) and `other_sites_affected`, computed from generated ids that collide with other sites' rows and from row counts outside the demo site (apply compares them before and after the write inside the transaction and rolls back on any difference), without credentials. After the commit, apply attaches recordings, creates sample findings (a rule that fails verification is reported in `findings_warnings`, never skipped silently) and only then removes the replaced sessions' recording folders; if a post-commit step fails the error says what is done and that re-running with a fresh plan is safe and idempotent.

Retention exempts only synthetic sessions of a sample site and their recordings; real visits on that site follow its normal retention settings. Preview and deletion use the same rule. The run-relative 90-day generation remains; refreshing it is manual and requires another reviewed dry run. Demo restoration removes the demo's real OAuth token and pending OAuth states, then installs the token-free sample connection; it never moves credentials to another site.

Store prices and new synthetic purchase values use TRY: coat 2890, knitwear 1590 (old price 1987.50, 20% discount). Static labels, the JS catalogue and seed values agree. Old real events and replay contents retain their historical values; old browser carts resolve current catalogue prices rather than reusing stored USD prices.

## Store and traffic

The storefront includes home, coat and knitwear products, cart, checkout, thank-you and editorial pages. The mobile coat size chart covers the add-to-cart control. The knitwear promotion differs from the landing-page discount. The desktop Safari checkout path can emit a JavaScript error. These behaviors support timeline, funnel, replay and heatmap inspection.

| Traffic | Session attribution and behavior |
| --- | --- |
| Coat video | `ad_id=120210000000000001`. Predominantly mobile. Some visitors open the size chart, click repeatedly and leave. |
| Coat carousel | `ad_id=120210000000000002`. A healthier purchase path for conversion comparison. |
| Knitwear | `ad_id=120210000000000003`. More single-page sessions on the product detail page. |
| Returning shoppers | `ad_id=120210000000000004`. Lower-volume visits with stronger buying intent. |
| Other visits | Search, direct and organic social traffic include visits without an ad or campaign tag. |

The four tagged profiles have UTM source `facebook`, medium `paid_social` and campaign `Kış 2026`. Sessions also retain the campaign/ad-set identifiers and `fbclid`. Events carry the session's ad ID. Some visitors return for multiple sessions. Total visitors, sessions and conversion rates come from stored data.

## Meta ad account

The seed also creates a sample Meta connection (`source=sample`) without a token: account “Lina Studio Reklam Hesabı” (TRY, Europe/Istanbul), campaign `23850000000000001` “Kış 2026”, one ad set per ad and the four ads “Kış kabanı — video”, “Kış kabanı — carousel”, “Triko — görsel” and “Geri dönen müşteriler — katalog” with sample creatives (`/store/img/ad1.svg` … `ad4.svg`). Daily insights cover the same 90 days and follow each ad's session counts: link clicks are sessions divided by an arrival rate of roughly 0.8–0.9, spend uses a fixed cost per click per ad, and impressions follow from a click-through rate. The knitwear ad's `url_tags` has UTM parameters but no `ad_id`, so the link check shows one partial ad. The sample never sends a request to Meta.

**Lost money (default 14-day view, primary goal).** “Kış kabanı — video” is by far the largest loss: its mobile visitors hit the size chart that covers the add-to-cart button, so its conversion stays well below the other ads' while it has the most spend. “Kış kabanı — carousel” and “Geri dönen müşteriler — katalog” convert at or above their baseline and lose 0 or close to 0. “Triko — görsel” converts somewhat below its baseline (many single-page product visits, and the promotion differs from the landing page) and loses a medium amount. All four ads have at least 30 sessions in the period, so every loss is `ok`.

**Measurement audit.** Each daily insight row's `actions` also carries the conversions Meta would report, derived from that ad's goal sessions on that account-local day: `offsite_conversion.fb_pixel_purchase` and an equal `omni_purchase` (the same sales; the audit must not add them), `offsite_conversion.fb_pixel_add_to_cart` and `lead` (for the newsletter form). Multipliers on our counts: “Geri dönen müşteriler — katalog” about 2× for purchases (double counting, `over`), “Triko — görsel” about 0.5× for purchases (Pixel missing on the knitwear checkout path, `under`), all other ads and all other events about 1× (`consistent`). Every ad has at least 10 purchases on one side in the default period. The seed's goals carry their default `meta_action_type`.

Generated values are deterministic (fixed random seeds), so every seed run shows the same numbers for the same run date.

## Pixel and Conversions API

The sample site has the sample Pixel "Lina Studio Pixel" (selected, CAPI on, no token: nothing reaches Meta) and the
default mappings. Derived from the seeded sessions with a separate random stream (seed 4040; the events above keep their
numbers): every page view carries `pixel_present` / `pixel_loaded` and the Pixel's own events (`PageView`, `ViewContent`,
`AddToCart`, `InitiateCheckout`, `AddPaymentInfo`, `Purchase`, `Lead`) are `pixel_event` rows with event ids:
- the knitwear checkout has no Pixel: `/checkout` and `/thanks` page views of sessions that land on `/products/triko`
  have `pixel_present = false` (the `under` story);
- “Geri dönen müşteriler — katalog” fires `Purchase` twice (the second with its own id: the `over` story);
- in Safari about 25 % of sessions never load the Pixel (blocked);
- CAPI preview rows (status `preview`) for the mapped events of the last 14 days, built by the same outbox code.

## Multi-session journeys

On top of the generated traffic, a second fixed random stream (seed 4242, so the sessions above keep their numbers) adds visitors who first arrive from a Meta ad and come back on a later day: about 40 % return directly, 35 % through Google search and 25 % through the same or another ad; returning visits come back to buy: roughly a third of them purchase. They are flagged `is_synthetic` like every seed session. They give Yolculuk paths such as “Kış kabanı — video → Doğrudan → Dönüştü”. In the default 14 days about 60 such visitors return; their ad sessions are part of the ads' sessions, so the ads' numbers in the tables above include them. The sample has no live visitors: browsing `/store` in another tab creates real live sessions.

## Goals and events

The primary sample goal is Satın alma (`purchase`). Additional goals are Sepete ekleme (`add_to_cart`) and Bülten kaydı (`form_submit`). The funnel runs from landing to product view, cart, checkout and purchase.

Generated visits include page views, viewport-specific click coordinates, scroll depth, product actions, form activity, rage clicks and occasional errors. Sessions are flagged as synthetic and the site is flagged as sample. Today is generated with the same hourly shape as any other day and keeps only visits that started at least 10 minutes before the seed ran, so the unfinished day compares fairly with the previous period's day cut at the same time. The checkout value and currency belong to the store purchase event.

## Recordings

Playwright drives the demo storefront with its installed tracker, creating real desktop and mobile rrweb templates. The generator attaches a matching template to a subset of synthetic sessions according to device, visit behavior and observed events. Timestamps are aligned to the session and its key event when available. The session detail view uses the same recording endpoint and player as a live visit.

## 90-day history

The 62 days before the last 28 come from their own fixed random streams (sessions 4343, journeys 4444, Meta 2027;
Pixel and recordings take the history after the last 28 days' sessions in their streams), so every number of the last
28 days, and so every number above, is the same as without the history. History session ids start with `sh-`. A
history session starts at least three hours before the 28 days, so no Istanbul-local day (Meta insights) mixes the
two. Traffic follows the previous period's volumes; days are counted back from the run date, both ends inclusive:

| Days ago | What happens | Where it shows |
| --- | --- | --- |
| 89–43 | “Kış kabanı — video” is healthy: the size chart does not cover the button (no rage clicks), it converts below the carousel but far above today. | Kampanyalar over 90 days: its loss per day is a fraction of today's. |
| 84–78 | Season opening week: traffic ×1.6. | Overview and Reports time charts. |
| 70–57 | The payment provider answers 502 on `/api/payment/init` for about 55 % of checkouts on every device (`api_error` + `js_error` “PaymentError: Ödeme sağlayıcısı yanıt vermedi (502)”); purchases drop, then the problem is fixed and they recover. | Hatalar over 90 days (a group that ends), Huni, Reports. |
| 42 → | A site update: the mobile size chart covers “Sepete ekle” on the video ad's visits (rage and dead clicks), the problem of the last 28 days. | Oturumlar, Hatalar/zorlanma, Kampanyalar trend. |
| 38 → | A GTM change: “Geri dönen müşteriler — katalog” fires `Purchase` twice; Meta counts about 2× from here (1× before). | Ölçüm denetimi and Pixel sağlığı with a range across the day. |
| 33 → | A theme change drops the Pixel from the knitwear checkout; Meta counts about 0.5× of knitwear purchases from here (1× before). | Same. |
| 29 → | The desktop Safari `checkout.js` validate error starts. | Hatalar. |
| 89–28 | Ad fatigue: the video ad's click-through rate falls linearly from 1.7 % to its current rate and its cost per click rises from ₺2.80 to its current ₺3.40. | Kampanyalar spend and CTR over 90 days. |

The campaign and its ads are created 95 days before the run date. The sample quality model has a weekly training
history: the seed replaces the sample site's model rows, trains as of every 7th day from 63 days ago (each run sees only
the data up to its day; accepted and rejected versions both stay with their reasons), then trains as of now as before.
The quality training window is 90 days, so the scores use the history as well.
