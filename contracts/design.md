# Panel design

Postclick is a Turkish-language behavioral analytics panel. The product name is defined in `web/lib/copy.ts`.

## Navigation and controls

| Route | Purpose |
| --- | --- |
| `/` | Genel bakış. Goal cards, traffic over time, source and campaign tables. |
| `/campaigns` | Kampanyalar. Group visitors, sessions, goal sessions and conversion by source, UTM campaign or ad ID. Open a group's matching sessions. |
| `/reports` | Raporlar. Select events, measures and breakdowns and save report definitions. |
| `/compare` | Karşılaştırma. Compare two dimensions and open the corresponding sessions. |
| `/funnel` | Huni. Inspect step counts and open sessions reaching or dropping out of a step. |
| `/sessions`, `/sessions/{id}` | Oturumlar. Filter visits, inspect event timelines and play available recordings. |
| `/heatmap` | Isı haritası. Explore clicks and scroll depth by page and device. |
| `/events` | Olaylar ve hedefler. Review tracked event types and manage conversion goals. |
| `/settings` | Ayarlar. Installation snippet, goal definitions and privacy information. |

Use the same sidebar, top bar and URL-based site/date filters throughout the panel. The top bar offers a site selector, command palette (⌘K), date range, setup checklist and theme toggle. Sample sites show “Örnek veri görüyorsunuz” with a route into installation. Empty sites have an onboarding path. Empty filtered results explain how to change the selection.

## Setup

The full-screen `/setup` flow has three steps.

1. Create or choose the site, copy its installation snippet and display “İlk olay bekleniyor…” until collection sets the first-event timestamp.
2. Choose or define the primary conversion goal for this site.
3. Copy the URL parameter template and replace its example values before adding it to a campaign link. The panel records successful copying locally per site.

## Presentation

Keep metric labels and numbers legible in light and dark themes. Use Turkish labels consistently in navigation, tables, charts and empty states. Show an explicit label for a missing campaign or ad ID. Use the actual attribution string when present. Distinguish a zero metric from an unavailable recording. Display sample recordings alongside their event timeline.
