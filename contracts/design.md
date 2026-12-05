# Panel design rules (web/)

Structure follows GrainQL's skeleton; brand, colours and copy are ours. Product name is a placeholder: `BRAND = "Postclick"` in `web/lib/copy.ts` (one place to rename).

## Shell (every page, same components — no page may look different)
- **Sidebar, grouped:** top: Ajan (`/agent`), Genel bakış (`/`). Group "Analiz": Reklamlar (`/ads`), Raporlar (`/reports`), Karşılaştırma (`/compare`), Huni (`/funnel`), Oturumlar (`/sessions`), Isı haritası (`/heatmap`). Bottom: Olaylar ve hedefler (`/events`), Ayarlar (`/settings`), user chip. Setup: `/setup` (full screen, no shell).
- **Top bar:** site selector (agency sees many sites), search ⌘K (command palette: pages + ads + sessions by id), date range (Bugün, 7, 14, 30, 90 gün, Özel), setup checklist popover (from `/api/sites/{id}/setup`), dark-mode toggle.
- **Global filters live in the URL:** `?site=demo&from=&to=&ad_id=&device=`; every page reads them; ad filter chip on every analysis page.
- **Agent bar** at top of every page: input "Ajana sor…" + two page-specific suggested questions (from `copy.ts`); submitting goes to `/agent?q=...&page=...` with context.
- **Sample band:** when site `is_sample`: "Örnek veri görüyorsunuz — takip kodunu kurunca kendi verin görünür." + button "Takip kodunu kur" → `/setup`.

## Visual
- Light grey background (`zinc-50`), white cards (`rounded-xl border shadow-sm`), ONE accent colour (indigo-600; money-lost uses the same accent, not red-everywhere; red only for negative deltas), big numbers (`text-3xl font-semibold tabular-nums`), small muted labels. Dark theme via `next-themes` (`class`).
- Font: Inter (next/font). Charts: Recharts, accent + zinc only.
- Insight language: every finding card = sentence + "günde yaklaşık $X" + evidence sessions count/link + exactly ONE action button.

## Suggested questions per page (copy.ts)
- `/`: "Bu hafta en çok para kaybettiren reklam hangisi?", "Satın almalar neden düştü?"
- `/ads`: "En çok para kaybettiren reklam hangisi?", "Hangi reklamın sayfası reklamla uyumsuz?"
- `/funnel`: "Mobilde en çok nerede kaybediyoruz?", "Kış kabanı reklamı neden sepete dönmüyor?"
- `/sessions`: "Öfkeli tıklama olan oturumlarda ortak ne var?", "Bu reklamdan gelenler nerede çıkıyor?"
- `/compare`: "Hangi reklam mobilde kötü?", "Masaüstü ile mobil farkı nereden geliyor?"
- `/reports`: "Hangi reklam form getiriyor?", "Mobilde hangi reklam kaybettiriyor?"
- `/heatmap`: "Kaban sayfasında insanlar nereye tıklıyor?", "Sayfanın ne kadarı görülüyor?"
- `/agent`: "En çok para kaybettiren reklam hangisi?", "Kış kabanı reklamını incele"

## Copy rules
- All user-facing strings in Turkish, in `web/lib/copy.ts` (empty states, errors, labels). No contradictory empty states: one empty state per page, written once.
- The agent never claims to have read data it did not get (if 0 events: say so).
- Every link/button must go somewhere real (e2e test clicks all).
