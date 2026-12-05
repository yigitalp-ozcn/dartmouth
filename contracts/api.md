# Analytics API

The public panel, tracker, demo store and API share an origin. The browser uses relative URLs. JSON uses snake_case, dates use YYYY-MM-DD and timestamps use UTC ISO 8601. Rates are numbers from 0 to 1. Errors return a 4xx response with a `detail` field.

## Ingestion

- `GET /t.js` serves the tracker. The site-specific installation snippet includes an absolute script URL and a `data-site` attribute.
- `POST /collect` accepts JSON or a sendBeacon text payload containing `site`, `visitor_id`, `session_id`, `context`, `attribution` and `events`. Context carries the URL, referrer, screen width and user agent. The tracker strips every query parameter except `utm_*`, `ad_id`, `adset_id`, `campaign_id` and `fbclid` from the URL, and sends only the origin and path of a cross-site referrer. Attribution accepts text values for `ad_id`, `adset_id`, `campaign_id`, `utm_source`, `utm_medium`, `utm_campaign`, `fbclid` and `first_ad_id` (the first ad the visitor ever arrived from; it fills `visitors.first_ad_id` once).
- Event fields include `type`, `ts`, `path`, `title`, click coordinates and selector, scroll depth and custom `props`. Click text is never taken from form controls or editable content, and `props` holds only primitive values. The server strips NUL characters, clamps coordinates and widths to 0–100000 and scroll depth to 0–100, and skips malformed events without rejecting the batch. Session, visitor, events and counters are written in one transaction, which also updates the site's first event indicator. The response is 204.
- `POST /record` accepts `site`, `session_id`, `seq` and a list of rrweb events, and returns 204. The server checks the site before writing anything, then stores compressed chunks under the session ID. rrweb masks every input.
- Limits: the body may be at most 1 MB for `/collect` and 2 MB for `/record` (413 above that). IDs match `[A-Za-z0-9_.:-]{1,80}` and cannot consist only of dots (422). An unknown site returns 404, and an unexpected error is logged and returns 400.
- CORS: `/collect`, `/record` and `/t.js` answer any origin (`Access-Control-Allow-Origin: *`, error responses included), because the tracker runs on customer sites. `/api/*` is open only to the `WEB_ORIGINS` origins.
- `GET /store/` and its child paths serve the demo store. The store's `site` URL parameter selects a real test site for the current browser session.

## Sites, setup and goals

| Operation | Response |
| --- | --- |
| `GET /api/sites` | Array of sites with `id`, `name`, `domain`, `is_sample` and `first_event_at` |
| `POST /api/sites` | Takes `name` and `domain`. Returns the site. Its funnel is initialized and goal definitions start empty. |
| `GET /api/sites/{id}/setup` | Returns `snippet`, `first_event_at` and `checklist`. Entries have `key`, `label` and `done`. The `snippet` entry tracks the first event and `goal` tracks whether a goal exists. |
| `GET /api/goals?site=…` | Returns goals with `id`, `name`, `kind`, `match` and `is_primary`. |
| `POST /api/goals` | Creates a goal for `site` with `name`, `kind`, `match` and optional `is_primary`. |
| `PATCH /api/goals/{id}?site=…`, `DELETE /api/goals/{id}?site=…` | Updates the supplied fields or deletes the goal. When `site` is given, a goal of another site is not found. Resetting the primary goal and saving happen in one transaction. |

The wizard displays the URL parameter template locally. Copying the template requires no network request.

## Analytics

Session analytics accept a required `site`, optional inclusive `from` and `to` dates, and optional `device`, `ad_id`, `source`, `utm_campaign`, `browser` and `goal` filters. Dates default to the last 14 UTC days. To select missing attribution, pass `missing=utm_campaign`, for example. The comma-separated list accepts `source`, `ad_id`, `utm_campaign` and `browser`.

- `GET /api/campaigns?site=…&group_by=utm_campaign` groups sessions by `source`, `utm_campaign` (default) or `ad_id`. The response is `{"rows":[{"key":"Kış 2026","visitors":25,"sessions":30,"goal_sessions":3,"cvr":0.1}]}`. Missing values have a JSON null key. Rows are ordered by session count, then key.
- `GET /api/overview` returns `period`, selected `goal` (nullable), all configured `goals` with current and previous counts, and four `cards` for visitors, sessions, goal sessions and conversion rate. Cards have `value`, `prev` and `delta_pct`. Daily `series` entries have `date`, `sessions` and `goal_sessions`. The `sources` and `campaigns` arrays use the campaign row shape.
- `GET /api/funnel` returns `steps` with `key`, `name`, `count`, `rate_prev` and `rate_first`. Optional `breakdown=device|ad` returns groups with `key`, `label` and the same steps.
- `GET /api/sessions` returns `total` and `rows`. Additional filters are `goal_reached`, `reached`, `not_reached`, `has_rage_click` and `has_error`. Pagination uses `limit` (default 50) and `offset`. Rows carry session ID, start and duration, device/browser/OS, `source`, `ad_id`, `utm_source`, `utm_campaign`, landing path, page count, furthest step and flags for goal, rage clicks, errors and recording.
- `GET /api/sessions/{id}` adds chronological `events` and `timeline_text`. Each event contains `ts`, relative `t_ms`, `type`, `path`, `selector`, `text`, `x`, `y` and `props`. `GET /api/sessions/{id}/recording` (optional `site`) returns `{"events":[…]}` sorted by rrweb timestamp, built from the `recording_chunks` rows in `seq` order. It returns 404 when no recording is available or when the session belongs to another site.
- `GET /api/compare` accepts row and column dimensions `ad` (alias `ad_id`), `utm_campaign` (alias `campaign`), `device`, `source` and `browser`. Metrics are `conversion`, `visitors` and `events`. The response contains `rows`, `cols`, `cells`, `row_totals`, `col_totals` and `total`. Each value includes `goal_sessions`, `sessions`, `rate`, `visitors`, `events` and the selected metric `value`. Cells also carry `low_data`. Missing dimension keys are null.
- `GET /api/events?site=…` returns event types for the period with their `count`, `last_seen` and `is_goal` flag.

## Reports and heatmaps

- `POST /api/query` accepts `site`, dates, optional `event`, `measure` (count, visitors or sessions), `granularity` (total or day), optional `breakdown` and `filters`. Available fields are ad/ad_id, campaign/utm_campaign, device, path, source, browser, os and type. Filters use `field`, `op` (eq, neq or in) and `value`; a missing value, or a non-text field or op, returns 422. At most 5000 rows are returned. The response has `columns` (date, breakdown, value), `rows` and an independently computed `total`.
- `GET /api/saved_reports?site=…` lists reports. `POST /api/saved_reports` accepts `site`, `name` and query `spec`. `DELETE /api/saved_reports/{id}` removes one.
- `GET /api/heatmap/pages` lists paths and page-view counts. `GET /api/heatmap/clicks` accepts a path and device and returns points, maximum density, dimensions and a snapshot URL. `GET /api/heatmap/scroll` returns scroll-depth bands and snapshot metadata. `GET /api/heatmap/snapshot` serves the page image.
