# API contract (FastAPI, port 8000)

Web uses `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). CORS open for the web origin.
JSON keys are snake_case. Money is a number in dollars (2 decimals). Rates are 0..1 floats. Dates `YYYY-MM-DD`, timestamps ISO-8601 UTC.

## Common query params (every `/api/*` GET that returns data)
`site` (required, e.g. `demo`) · `from`, `to` (default: last 14 days incl. today) · `ad_id` (optional) · `device` (optional: mobile|tablet|desktop) · `goal` (goal id; default primary goal)

Errors: `{"detail": "..."}` with 4xx.

---
## Ingestion (owned by collect module)
- `GET /t.js` → tracker bundle. Install snippet: `<script async src="https://API/t.js" data-site="SITE_ID"></script>`
- `POST /collect` body (text/plain or JSON, sendBeacon-safe):
```json
{"site":"demo","visitor_id":"v-uuid","session_id":"s-uuid",
 "context":{"url":"https://shop/products/kaban?ad_id=1&utm_source=facebook","referrer":"","screen_w":390,"ua":"..."},
 "attribution":{"ad_id":"120210000000000001","adset_id":"..","campaign_id":"..","utm_source":"facebook","utm_medium":"paid_social","utm_campaign":"..","fbclid":".."},
 "events":[{"type":"page_view","ts":"2026-12-05T10:00:00.000Z","path":"/products/kaban","title":"Kaban"},
           {"type":"click","ts":"...","path":"/products/kaban","selector":"button#add","text":"Sepete ekle","x":200,"y":840,"page_w":390,"page_h":2400},
           {"type":"add_to_cart","ts":"...","path":"/products/kaban","props":{"value":89.9}}]}
```
→ `204`. Upserts site.first_event_at, visitor, session (extends ended_at, counters, flags), inserts events.
- `POST /record` body `{"site","session_id","seq":0,"events":[...rrweb events...]}` → `204`; writes gzip chunk.
- `GET /store/*` → static demo store (`demo-store/`), tracker included with `data-site="demo"`.

## Sites & setup
- `GET /api/sites` → `[{"id":"demo","name":"Lina Studio","domain":"lina-studio.example","is_sample":true,"meta_connected":true,"first_event_at":null}]`
- `POST /api/sites` `{"name","domain"}` → site
- `GET /api/sites/{id}/setup` → `{"snippet":"<script ...>","first_event_at":null,"meta_connected":false,"checklist":[{"key":"snippet","label":"Takip kodunu kur","done":false},{"key":"meta","label":"Meta hesabını bağla","done":false},{"key":"goal","label":"Hedef tanımla","done":true},{"key":"url_params","label":"Reklam linklerine parametre ekle","done":false}]}`

## Overview — `GET /api/overview`
```json
{"period":{"from":"2026-11-22","to":"2026-12-05","days":14},
 "goal":{"id":1,"name":"Satın alma"},
 "goals":[{"id":1,"name":"Satın alma","value":61,"prev":70,"delta_pct":-0.128},
          {"id":2,"name":"Sepete ekleme","value":402,"prev":380,"delta_pct":0.058},
          {"id":3,"name":"Bülten kaydı","value":44,"prev":40,"delta_pct":0.1}],
 "cards":{"visitors":{"value":2410,"prev":2300,"delta_pct":0.048},"sessions":{"value":3020,"prev":2900,"delta_pct":0.041},
          "goal_sessions":{"value":61,"prev":70,"delta_pct":-0.128},"cvr":{"value":0.0202,"prev":0.0241,"delta_pct":-0.162}},
 "series":[{"date":"2026-11-22","sessions":210,"goal_sessions":5,"spend":118.4}],
 "ad_summary":{"spend":1650.2,"cost_per_goal":27.05,"lost_money":512.4,"lost_per_day":36.6},
 "top_findings":[ /* Finding objects, max 3, pending first, sorted by lost_per_day desc */ ],
 "ads":[ /* AdRow, sorted by lost_money desc */ ]}
```

## Ads — `GET /api/ads` → `{"benchmark_cvr":0.021,"rows":[AdRow]}`
AdRow:
```json
{"ad_id":"120210000000000001","name":"Kış kabanı — video","campaign_name":"Kış 2026","status":"ACTIVE","image_url":"/store/img/ad1.jpg",
 "spend":560.0,"impressions":61000,"link_clicks":2240,"sessions":1830,"goal_sessions":9,"cvr":0.0049,
 "cost_per_session":0.31,"cost_per_goal":62.2,"landing_loss_rate":0.183,"lost_money":430.1,"lost_per_day":30.7,
 "worst_step":{"key":"cart","name":"Sepet","rate":0.08,"benchmark_rate":0.29},
 "mobile_share":0.86,"low_data":false,"finding_id":12}
```
- `GET /api/ads/{ad_id}` → AdRow + `"daily":[{"date","spend","sessions","goal_sessions"}]` + `"funnel"` (same as /api/funnel) + `"findings":[Finding]`
- `GET /api/ads/link-check` → `{"url_tags":"utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}&ad_id={{ad.id}}&adset_id={{adset.id}}&campaign_id={{campaign.id}}","missing":[{"ad_id","name","status","reason":"URL parametrelerinde ad_id yok"}],"ok_count":4}`

## Funnel — `GET /api/funnel` (+ `breakdown=device|ad` optional)
```json
{"steps":[{"key":"landing","name":"İniş","count":1830,"rate_prev":1.0,"rate_first":1.0},
          {"key":"product","name":"Ürün","count":1400,"rate_prev":0.765,"rate_first":0.765}],
 "breakdown":[{"key":"mobile","label":"Mobil","steps":[...same shape...]}]}
```
Session list for a step: `GET /api/sessions?ad_id=..&reached=product&not_reached=cart`.

## Sessions — `GET /api/sessions`
Extra params: `goal_reached=true|false`, `reached`, `not_reached` (step keys), `has_rage_click`, `has_error`, `limit` (50), `offset`.
```json
{"total":1830,"rows":[{"id":"s-..","started_at":"..","duration_s":74,"page_count":3,"device":"mobile","browser":"Instagram","os":"iOS",
  "ad_id":"1202..","ad_name":"Kış kabanı — video","source":"meta","landing_path":"/products/kaban",
  "furthest_step":"product","goal_reached":false,"has_rage_click":true,"has_error":false,"has_recording":true}]}
```
- `GET /api/sessions/{id}` → row + `"events":[{"ts","t_ms","type","path","selector","text","x","y","props"}]` + `"timeline_text":"00:04 /products/kaban açıldı\n00:09 beden tablosu açıldı\n..."`
- `GET /api/sessions/{id}/recording` → `{"events":[...rrweb...]}` (all chunks merged, ordered) or 404 if none.

## Compare — `GET /api/compare?rows=ad&cols=device&metric=conversion`
metric ∈ conversion|visitors|events.
```json
{"rows":[{"key":"1202..","label":"Kış kabanı — video"}],"cols":[{"key":"mobile","label":"Mobil"}],
 "cells":[{"row":"1202..","col":"mobile","goal_sessions":4,"sessions":1570,"rate":0.0025,"low_data":false}],
 "row_totals":[{"key":"1202..","goal_sessions":9,"sessions":1830,"rate":0.0049}],
 "col_totals":[{"key":"mobile","goal_sessions":30,"sessions":2300,"rate":0.013}],
 "total":{"goal_sessions":61,"sessions":3020,"rate":0.0202}}
```

## Heatmap
- `GET /api/heatmap/pages` → `[{"path":"/products/kaban","views":1400}]`
- `GET /api/heatmap/clicks?path=/products/kaban&device=mobile` → `{"snapshot_url":"/api/heatmap/snapshot?...","width":390,"height":2400,"points":[{"x":120,"y":830,"v":1}],"max":40}`
- `GET /api/heatmap/scroll?path=..&device=..` → `{"bands":[{"from_pct":0,"to_pct":10,"reach":1.0},{"from_pct":10,"to_pct":20,"reach":0.92}]}`
- `GET /api/heatmap/snapshot?site&path&device` → PNG (generated by Playwright on first request if missing)

## Reports — `POST /api/query`
```json
{"site":"demo","from":"2026-11-22","to":"2026-12-05",
 "event":"add_to_cart","measure":"count|visitors|sessions","breakdown":"ad|device|path|source|null",
 "granularity":"total|day","filters":[{"field":"device","op":"eq","value":"mobile"}]}
```
→ `{"columns":["date","breakdown","value"],"rows":[["2026-11-22","Kış kabanı — video",12]],"total":402}`. Allowed fields only: ad, device, path, source, browser, os, type. Unknown → 400.
- `GET/POST/DELETE /api/saved_reports` (`{"id","name","spec"}`)

## Events & goals
- `GET /api/events` → `[{"type":"add_to_cart","count":402,"last_seen":"..","is_goal":true}]`
- `GET /api/goals` · `POST /api/goals` `{"name","kind","match","is_primary"}` · `PATCH/DELETE /api/goals/{id}`

## Meta
- `POST /api/meta/connect` `{"site","account_id","token"}` → validates via `/me/adaccounts`, saves, triggers sync.
- `POST /api/meta/sync?site=` → pulls ads + insights (last 30 days). Hourly via APScheduler when token present.
- If no token: seed data stays; nothing breaks.

## Agent
- `GET /api/findings?status=pending` → `[Finding]`
- `POST /api/findings/{id}/approve` · `POST /api/findings/{id}/reject`
Finding:
```json
{"id":12,"ad_id":"1202..","ad_name":"Kış kabanı — video","created_at":"..",
 "title":"Mobilde beden tablosu açılınca 'Sepete ekle' butonu görünmüyor",
 "detail":"Bu reklamdan mobilde gelenlerin %71'i beden tablosunu açıyor; açanların yalnızca %6'sı sepete ekliyor. Diğer reklamlarda bu oran %38.",
 "step_key":"cart","device":"mobile","rule":{},"rate_ad":0.06,"n_ad":640,"rate_cmp":0.38,"n_cmp":210,"p_value":0.0001,
 "lost_per_day":27.0,"evidence":[{"session_id":"s-..","t_ms":9000,"note":"beden tablosu açıldı, 4 kez aynı yere tıklama"}],
 "action":"Beden tablosunu mobilde tam ekran değil alt sayfa olarak aç; 'Sepete ekle' butonunu sabit tut.","status":"pending","origin":"agent"}
```
- `GET /api/agent/threads` → `[{"id","title","created_at"}]` · `GET /api/agent/threads/{id}` → messages
- `POST /api/agent/chat` `{"site","thread_id":null,"message":"En çok para kaybettiren reklam hangisi?","context":{"page":"ads","from","to","ad_id":null}}`
  → `text/event-stream`: `event: thread {"thread_id"}` · `event: step {"tool":"get_ad_metrics","label":"Reklam metrikleri okunuyor"}` · `event: text {"delta":"..."}` · `event: finding {Finding}` · `event: done {}`
- `POST /api/agent/investigate?site=&ad_id=` → runs full investigation loop (same SSE stream).
