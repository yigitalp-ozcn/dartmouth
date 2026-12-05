# Panel design

Postclick is a Turkish-language behavioral analytics panel. The product name is defined in `web/lib/copy.ts`.

## Navigation and controls

| Route | Purpose |
| --- | --- |
| `/` | Genel bakış. Goal cards, traffic over time, source and campaign tables. |
| `/campaigns` | Kampanyalar. Group visitors, sessions, goal sessions and conversion by source, UTM campaign or ad ID. Open a group's matching sessions. With a Meta connection (or earlier synced data) the default view is “Meta reklamları”: a campaign > ad set > ad tree with spend. |
| `/reports` | Raporlar. Select events, measures and breakdowns and save report definitions. |
| `/compare` | Karşılaştırma. Compare two dimensions and open the corresponding sessions. |
| `/funnel` | Huni. Inspect step counts and open sessions reaching or dropping out of a step. |
| `/sessions`, `/sessions/{id}` | Oturumlar. Filter visits, inspect event timelines and play available recordings. |
| `/heatmap` | Isı haritası. Explore clicks and scroll depth by page and device. |
| `/events` | Olaylar ve hedefler. Review tracked event types and manage conversion goals. |
| `/settings` | Ayarlar. Installation snippet, goal definitions, Meta connection and privacy information. |

Use the same sidebar, top bar and URL-based site/date filters throughout the panel. The top bar offers a site selector, command palette (⌘K), date range, setup checklist and theme toggle. Sample sites show “Örnek veri görüyorsunuz” with a route into installation. Empty sites have an onboarding path. Empty filtered results explain how to change the selection.

## Setup

The full-screen `/setup` flow has four steps.

1. Create or choose the site, copy its installation snippet and display “İlk olay bekleniyor…” until collection sets the first-event timestamp.
2. Choose or define the primary conversion goal for this site.
3. Meta hesabı (optional). “Meta hesabını bağla” starts OAuth and returns to this step (`/setup?site=…&step=meta`); after connecting, the user picks an ad account. “Bu adımı atla” continues without Meta. Connection errors are shown in Turkish on this step.
4. Copy the URL parameter template and replace its example values before adding it to a campaign link. The panel records successful copying locally per site. With a Meta connection the step also shows the link check: how many ads are ok, partial or missing, and the text to add for each.

## Meta connection (Ayarlar > Meta bağlantısı)

A `meta` tab in Ayarlar. Not connected: a short read-only explanation (“Yalnızca okuma izni; reklamlarında hiçbir şey değiştirilmez.”) and “Meta hesabını bağla”. Connected: the ad account (selector when there are several), currency, timezone, last sync time, last error (if any, in a warning box), “Şimdi senkronize et” (spinner while a sync runs) and “Bağlantıyı kes” with a confirmation that synced data stays. A badge “Geliştirici token'ı kullanılıyor” appears for `source=env`; the token expiry is shown (or “Süresiz”), and `token_warning`, if any, appears in a warning box; sample sites say the account is sample data and syncing does nothing. The tab ends with the link check table (ad, campaign, status, text to add with a copy button), active ads first.

## Campaigns with Meta spend

The “Meta reklamları” view of `/campaigns` lists campaigns, expandable to ad sets and ads. Columns: Harcama, Gösterim, Link tıklaması, Oturum, Tıklamadan siteye geliş, Hedef, Dönüşüm oranı, Oturum başına maliyet, Hedef başına maliyet. Money uses the account currency. Meta names are shown; a missing name shows the raw ID. Ad rows show the creative thumbnail and a link-check badge when `ad_id` is missing. Below the tree, “Zayıf eşleşme (yalnızca kampanya adı)” and “Eşleşmeyen reklam kimlikleri” are separate tables without cost columns. A note explains that Meta days use the account timezone and sessions use UTC; another explains when a session-only filter hides cost figures. Without a connection or synced data the page keeps today's views, hides the spend columns and shows a “Meta hesabını bağla” call to action.

## Panel access

When `PANEL_PASSWORD` is set, `/login` shows a single password field (“Panel şifresi”) and a “Giriş yap” button; a wrong password shows “Şifre yanlış.”. After login the user returns to the requested page. The sidebar offers “Çıkış yap” only while protection is on.

## Presentation

Keep metric labels and numbers legible in light and dark themes. Use Turkish labels consistently in navigation, tables, charts and empty states. Show an explicit label for a missing campaign or ad ID. Use the actual attribution string when present. Distinguish a zero metric from an unavailable recording, and an unavailable cost (null, shown as “—”) from zero. Display sample recordings alongside their event timeline.
