# The one sample dataset (seed)

There is exactly ONE sample dataset. Every screen shows it while the site is `is_sample=true`. All numbers on every screen come from the DB through the query layer — no hard-coded figures in the frontend, ever. Dates are generated relative to the day the seed runs (last 14 days incl. today + previous 14 days for deltas = 28 days of data).

## Store
- Site `demo`, name **Lina Studio**, domain `lina-studio.example`, women's clothing (Shopify-like). Currency USD. `is_sample=true`, `meta_account_id='act_demo'`.
- Pages (same as `demo-store/`): `/` home, `/products/kaban` (Kış kabanı $89.90), `/products/triko` (Triko kazak $49.90), `/cart`, `/checkout`, `/thanks`, `/blog/kis-kombinleri`.
- Goals: 1 **Satın alma** (event `purchase`, primary) · 2 **Sepete ekleme** (`add_to_cart`) · 3 **Bülten kaydı** (`form_submit` with props.form_id=`newsletter` — use kind=event match `form_submit`).
- Funnel: İniş → Ürün (`view_item`) → Sepet (`add_to_cart`) → Ödeme (`begin_checkout`) → Satın alma (`purchase`).

## Ads (campaign "Kış 2026", ids are fixed strings)
| ad_id | name | daily spend | CPC | mobile share | story |
|---|---|---|---|---|---|
| 120210000000000001 | Kış kabanı — video (Reels) | ~$40 | $0.25 (cheapest) | 88% | **The villain.** Lands on /products/kaban. On mobile, the size chart (`size_chart_open`) opens as an overlay that covers the sticky "Sepete ekle" button; many rage-click on it and leave. Mobile cart rate after size chart ≈ 6% vs ≈ 38% for other ads. Desktop is normal. Highest lost_money. |
| 120210000000000002 | Kış kabanı — carousel | ~$25 | $0.55 | 70% | Healthy. Best CVR. |
| 120210000000000003 | Triko — tek görsel | ~$15 | $0.45 | 75% | Average; ad says "%30 indirim", site shows %20 → moderate drop at product step (second finding, smaller). |
| 120210000000000004 | Retargeting — sepette kalanlar | ~$8 | $0.60 | 65% | Good CVR, low volume (some cells low_data). |
| 120210000000000005 | Eski kampanya — yaz | $0 (PAUSED) | – | – | `url_tags` has no `ad_id` → appears in "Reklam bağlantısı kontrolü". No sessions. |

Also non-ad traffic: organic (google, ~25% of sessions), direct, instagram bio link. Total ≈ 3,000 sessions per 14 days. Meta `link_clicks` ≈ sessions × 1.15–1.25 (landing loss, villain higher ≈ 20%, in-app browser).

Previous 14-day period: villain ad was newer/smaller, so overall CVR this period is lower → home page shows negative delta on purchases, which the agent explains.

## Behaviour to generate (events per session)
page_view, scroll (exit), clicks with x/y on real element positions of the demo store (use the same coordinates the demo-store layout produces at 390 and 1440 px), view_item, size_chart_open, add_to_cart, begin_checkout, add_payment_info, purchase (props.value), form_start/form_submit (newsletter), occasional js_error on /checkout (desktop Safari, rare), rage_click (villain mobile).

## Seed findings (origin='seed', computed from the generated data via the query layer, not typed in)
1. Villain ad, mobile, rule `{after_event:size_chart_open} → not_event:add_to_cart`, action: "Beden tablosunu mobilde alt sayfa olarak aç; 'Sepete ekle' butonu sabit kalsın."
2. Triko ad, product step, rule `page_prefix:/products/triko → exit_within_s:15`, action: "Reklamdaki indirim oranını sayfayla eşitle (%30 ↔ %20)."
3. Desktop Safari checkout js_error, small $ — action: "Ödeme sayfasındaki JS hatasını düzelt."
Each with 4–6 evidence sessions that have recordings.

## Recordings
Real rrweb recordings are produced by `api/app/seed/record.py`: Playwright drives the demo store (with tracker) through persona scripts (villain-mobile-ragequit, carousel-buyer, triko-bounce, desktop-checkout-error, organic-browser), at 390/1440 px, ~3 runs each. Generated sessions that serve as evidence (and ~10% of others) get a copy of a matching persona recording (session ids rewritten), `has_recording=true`.
