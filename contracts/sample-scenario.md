# Lina Studio sample scenario

The seed creates one sample site, `demo`, for Lina Studio, an online clothing store. Its domain is `lina-studio.example`. All panels read this site's data through the analytics API. The seed uses 28 consecutive UTC days ending on the run date, enabling a 14-day overview and an equally long comparison period.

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

## Goals and events

The primary sample goal is Satın alma (`purchase`). Additional goals are Sepete ekleme (`add_to_cart`) and Bülten kaydı (`form_submit`). The funnel runs from landing to product view, cart, checkout and purchase.

Generated visits include page views, viewport-specific click coordinates, scroll depth, product actions, form activity, rage clicks and occasional errors. Sessions are flagged as synthetic and the site is flagged as sample. The checkout value and currency belong to the store purchase event.

## Recordings

Playwright drives the demo storefront with its installed tracker, creating real desktop and mobile rrweb templates. The generator attaches a matching template to a subset of synthetic sessions according to device, visit behavior and observed events. Timestamps are aligned to the session and its key event when available. The session detail view uses the same recording endpoint and player as a live visit.
