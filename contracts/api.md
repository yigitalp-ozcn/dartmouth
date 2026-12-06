# Analytics API

The public panel, tracker, demo store and API share an origin. The browser uses relative URLs. JSON uses snake_case, dates use YYYY-MM-DD and timestamps use UTC ISO 8601. Rates are numbers from 0 to 1. Errors return a 4xx response with a `detail` field.

## Panel access

Protection is on when `AUTH_SECRET` or `PANEL_PASSWORD` is set. With both empty it is off, but only in local development: in production (`ENV=production`, or `PUBLIC_API_URL` whose host is not `localhost`/`127.0.0.1`) the API stops at startup with a clear error and the web proxy answers 503. Always open: `/` (landing), `/cozumler/*`, `/login`, `/signup`, `/t.js`, `/t-config`, `/collect`, `/record`, `/store` and its children, `/health`, `/api/auth/*`, `/api/leads`, `/api/meta/callback`, files from `public/` and Next.js static assets. A signed-in user opening `/login` or `/signup` goes to `/dashboard`.

### Accounts

- `POST /api/auth/signup` takes `{"name","email","password"}` (e-mail stored lower-cased; password at least 8 characters, hashed with scrypt). 201 returns `{"id","email","name"}` and sets the session cookie; 409 when the e-mail exists; 422 for an invalid e-mail or short password.
- `POST /api/auth/login` takes `{"email","password"}` for an account (401 "E-posta ya da şifre yanlış." after a short delay) or `{"password"}` alone for the admin password. Both return 204 and set the cookie.
- Demo account: `python -m app.maintenance.demo_account --email … --password … [--seed auto|always|never] --apply` (preview without `--apply`) creates the `demo` sample site when missing, refreshes its synthetic data (`auto`: only without synthetic sessions or when the newest is older than a day), creates the account or resets its password (set by the operator, so the signup minimum length does not apply) and makes it the owner of `demo`. The site stays `is_sample`: no Meta calls, read-only for every other account; its owner may write to it.
- Rate limits (in process, per minute): 10 login attempts per e-mail and per IP, 10 sign-ups per IP; over the limit 429.
- `POST /api/auth/logout` clears the cookie (204). `GET /api/auth/status` returns `{"required", "authenticated", "user": {"id","email","name"} | null, "admin"}`; `admin` is true for the admin session and in open development mode.
- Cookie `pc_session` (HttpOnly, SameSite=Lax, Secure on https, 30 days) has two forms. Account: `u.{user_id}.{expiry_unix}.{hex HMAC-SHA256(key=AUTH_SECRET or else PANEL_PASSWORD, msg="postclick-user.{user_id}.{expiry_unix}")}`. Admin: `{expiry_unix}.{hex HMAC-SHA256(key=PANEL_PASSWORD, msg="postclick-panel.{expiry_unix}")}`. Changing the key signs everyone out.
- Without a valid session `/api/*` returns 401 `{"detail":"Giriş gerekli"}` and pages redirect to `/login?next=…`. The web proxy and the API check the cookie the same way.

### Site isolation

An account sees only the sites it owns (`sites.owner_user_id`, set by `POST /api/sites`) and sample sites. Every `/api/*` request names its site in the `site` query parameter, the `site_id` path parameter or `site` in a JSON body; one global dependency (`app.tenancy`) checks all three, so a new route is covered without opting in. Another account's site answers 404, the same as a missing site. Sample sites are read-only for accounts (403 "Örnek site salt okunur."), except the read-like POSTs `/api/agent/chat`, `/api/agent/investigate`, `/api/query` and `/api/sessions/{id}/summary`. `GET /api/sites` lists only the account's own and sample sites. The admin and open development mode see every site. Sites created before accounts have no owner; `python -m app.maintenance.users --claim EMAIL --site ID | --all-unowned [--apply]` hands them to an account.

### Leads

`POST /api/leads` (open) stores the landing page's "Detaylı bilgi al" form: `{"name","email","company"?,"kind": "ecommerce"|"agency"|"other","budget"?,"message"?}` → 204; 422 for an invalid e-mail or kind; 429 over 10 per minute per IP. A non-empty `website` (hidden honeypot) answers 204 and stores nothing. `python -m app.maintenance.leads` prints the latest rows.

## Health

`GET /health` (open) returns `{"status":"ok","commit":"781d9c8…"}`. `commit` is the deployed git commit from `SOURCE_COMMIT` (set by Coolify), `"unknown"` when absent.

## Ingestion

- `GET /t.js` serves the tracker. The site-specific installation snippet includes an absolute script URL and a `data-site` attribute.
- `POST /collect` accepts JSON or a sendBeacon text payload containing `site`, `visitor_id`, `session_id`, `context`, `attribution` and `events`. Context carries the URL, referrer, screen width and user agent. The tracker strips every query parameter except `utm_*`, `ad_id`, `adset_id`, `campaign_id` and `fbclid` from the URL, and sends only the origin and path of a cross-site referrer. Attribution accepts text values for `ad_id`, `adset_id`, `campaign_id`, `utm_source`, `utm_medium`, `utm_campaign`, `fbclid` and `first_ad_id` (the first ad the visitor ever arrived from; it fills `visitors.first_ad_id` once).
- Event fields include `type`, `ts`, `path`, `title`, click coordinates and selector, scroll depth and custom `props`. Click text is never taken from form controls or editable content, and `props` holds only primitive values. The server strips NUL characters, clamps coordinates and widths to 0–100000 and scroll depth to 0–100, and skips malformed events without rejecting the batch. Session, visitor, events and counters are written in one transaction, which also updates the site's first event indicator. The response is 204.
- `POST /record` accepts `site`, `session_id`, `seq` and a list of rrweb events, and returns 204. The server checks the site before writing anything, then stores compressed chunks under the session ID. rrweb masks every input, masks the text of `[data-pc-mask]` elements and common personal-data fields (e-mail, phone, card autocomplete/name/type), and blocks elements with class `pc-block` (replaced by an empty box). `mailto:` and `tel:` link targets keep only their scheme in the recording (rrweb does not mask attributes, the tracker scrubs them). In `ask_first` mode recording starts only after `postclick.consent(true)`.
- Site boundary: a site accepts data only from its allowed hosts, which are `domain` plus `extra_domains`. A host matches when it equals an allowed domain or ends with `.` + domain; case, port and a leading `www.` are ignored. The host is read from the `Origin` header, then `Referer`, and only when both are missing from `context.url` (`/collect`). When a header host exists and the body's `context.url` host differs, the request is rejected (`host_mismatch`). `/record` uses only the headers. The demo site `demo` also allows the hosts of `PUBLIC_API_URL`, which serves the `/store` pages, and `STORE_URL` (the internal store address that snapshots open). No other site lists that host, so `/store` traffic cannot be written to another site. `localhost` and `127.0.0.1` are allowed for every site only when `COLLECT_ALLOW_LOCALHOST=1` (development and tests). A request with no host at all is rejected. A rejected request writes nothing, increments `sites.rejected_count` (and the reason counter: `rejected_host_mismatch`, `rejected_foreign_id`), sets `rejected_last_at` and still returns 204, so the tracker does not retry.
- Foreign ids: when `session_id` or `visitor_id` already belongs to another site, no row is updated and nothing is written; the request is rejected (`foreign_id`, 204 on `/collect`, 409 on `/record`).
- Event time: an event `ts` in the future becomes the server time; one older than now − 24 hours also becomes the server time and carries `props.ts_clamped = true`.
- Rate limit: at most 600 requests a minute per site and client IP (sliding window, `/collect` and `/record` together). Excess requests write nothing, increment `sites.rate_limited_count` and return 204.
- Bots and tests (metrics.md, "Countable sessions"): the session's `is_bot` is set from the `User-Agent` request header only; Device, browser and OS also come from the header. `context.ua` in the body is stored once as `sessions.context_ua` for information and never decides a bot. `is_test` is set when `context.test` is true or the `X-Postclick-Test: 1` header is present. Both kinds are stored but excluded from every metric.
- Frustration events (metrics.md, "Frustration score"): `dead_click` (selector, text, x, y like a click), `api_error`
  (`props`: `status` (0 = network error), `method`, `path` — the URL path only, never query or body; at most 20 a page;
  the tracker's own `/collect`, `/record` and `/t-config` calls are never reported) and `slow_load` (`props.load_ms`, once a
  page when the navigation load takes ≥ 3000 ms).
- `/record` sets `sessions.has_full_snapshot` once a chunk contains an rrweb event of type 2.
- Limits: the body may be at most 1 MB for `/collect` and 2 MB for `/record` (413 above that). IDs match `[A-Za-z0-9_.:-]{1,80}` and cannot consist only of dots (422). An unknown site returns 404, and an unexpected error is logged and returns 400.
- CORS: `/collect`, `/record` and `/t.js` answer any origin (`Access-Control-Allow-Origin: *`, error responses included), because the tracker runs on customer sites. `/api/*` is open only to the `WEB_ORIGINS` origins.
- `GET /store/` and its child paths serve the demo store. The store writes to the demo site `demo`. The `?site=` URL parameter (kept for the browser tab) targets another site; the recording rig and live acceptance tests use it with a site that lists the store host. Every site that does not list the store host rejects its data, so the override cannot write into a customer site.

## Sites, setup and goals

| Operation | Response |
| --- | --- |
| `GET /api/sites` | Array of sites with `id`, `name`, `domain`, `extra_domains`, `timezone`, `is_sample`, `first_event_at`, `rejected_count`, `rejected_last_at` and the reason counters `rejected_host_mismatch`, `rejected_foreign_id`, `rate_limited_count` |
| `POST /api/sites` | Takes `url` (onboarding; `shop.com/store` becomes `https://shop.com/store`, `domain` is its host and `name` starts as the host) or the older `name` and `domain`. 400 for a non-http(s) URL or an invalid host. Returns the site, which also carries `url`, `profile` and `install_method`. Its funnel is initialized and goal definitions start empty. |
| `POST /api/sites/{id}/analyze` | Crawls the site (see “Onboarding”) and saves and returns `profile`. A site that cannot be read is still 200: `profile.error` is set (`dns`, `blocked_host`, `http_status`, `not_html`, `timeout`, `unreachable`, `too_many_redirects`) and the owner fills the card by hand. A name still equal to the host is replaced by the profile's name. 404 for an unknown site. |
| `POST /api/sites/{id}/confirm` | Takes optional `name` and `purpose` (the owner's edits; `purpose` is stored as `profile.purpose` with `purpose_edited: true`). When the site has no goal it creates the primary goal from `profile.suggested_goal` (`purchase`, `add_to_cart`, `begin_checkout`, `form_submit`; default `form_submit`). Returns `{site, goal}`; `goal` is null when goals already existed. |
| `DELETE /api/sites/{id}?confirm=<id>` | Deletes the site with all its rows (cascade) and its recording and snapshot files. `confirm` must equal the id (422 otherwise). Returns `{site, sessions, events}`. Cannot be undone. CLI: `python -m app.maintenance.sites [--delete ID… [--apply]]`, preview unless `--apply`. |
| `PATCH /api/sites/{id}` | Takes optional `name` (1-120 characters), `purpose` (as in confirm), `install_method` (`script`, `gtm`, `shopify`, `wordpress`; 422 otherwise), `extra_domains` (list of hosts, normalised to lower case without scheme, port or path, at most 20 entries) and `timezone` (an IANA name; 422 otherwise). Returns the site. |
| `GET /api/sites/{id}/setup` | Returns `snippet`, `first_event_at`, `first_event` (`{type, path, ts}` of the earliest event, a non-bot one first; null before any) and `checklist`. The checklist follows the wizard's four steps in order. Entries have `key`, `label` and `done`. `snippet` is done after the first event. `goal` is done once a goal exists. `meta` is done only when a non-disconnected Meta connection has a selected account or the step was skipped. Connected without an account stays incomplete, labelled “Reklam hesabını seç”, and links to Settings > Meta. `url_params` is done once the template was copied. |
| `POST /api/sites/{id}/setup/{key}` | `key` is `meta_skipped` or `url_params`. Records the skip or the copy on the server. Returns 204. |
| `GET /api/goals?site=…` | Returns goals with `id`, `name`, `kind`, `match`, `is_primary` and `meta_action_type` (nullable). |
| `POST /api/goals` | Creates a goal for `site` with `name`, `kind`, `match`, optional `is_primary` and optional `meta_action_type`. When `meta_action_type` is omitted the default for the goal's event applies (metrics.md, “Measurement audit”); an explicit `null` or empty string means no mapping. |
| `PATCH /api/goals/{id}?site=…`, `DELETE /api/goals/{id}?site=…` | `site` is required (422 without it). Updates the supplied fields or deletes the goal. A goal of another site is 404, like a missing one. Resetting the primary goal and saving happen in one transaction. |

The wizard displays the URL parameter template locally. Copying it calls `POST /api/sites/{id}/setup/url_params`.

### Onboarding

`/setup` is the first visit: the panel sends a browser with no site there. Steps: site URL → crawl card (editable name and purpose, category, platform, pages read, suggested goal; confirm creates the goal) → install tag (tabs Script, Google Tag Manager, Shopify, WordPress; all show the same snippet, Script is the default and the Shopify/WordPress app buttons are disabled “Yakında”; a platform found by the crawl is marked; the tab is saved as `install_method`) → test (polls setup every 2 s; on the first event it shows the event and opens the panel after 3 s). Meta and URL parameters stay in the setup checklist and Settings; `/setup?step=meta` still shows the Meta step for the full-page OAuth return.

The crawl (`app/onboarding/crawl.py`) fetches a user-typed URL, so every hop is guarded: http(s) only; the host must resolve only to global addresses (private, loopback, link-local, reserved, multicast refused); every redirect (at most 3) is checked again. The exact origins of `PUBLIC_API_URL` and `STORE_URL` (scheme, host and port) are trusted so the demo store can be read. Budgets: 8 s and 1.5 MB per page, HTML only, the start page plus at most 5 same-site links under the start path (product, cart, checkout, contact pages first), 25 s in total. It reads title, meta and Open Graph, `lang`, h1/h2, links, JSON-LD `@type`, forms, price/cart/checkout words, the platform (Shopify, WordPress, Google Tag Manager) and whether our tracker is already on the page.

The profile (`app/onboarding/profile.py`) has `name`, `purpose`, `category` (`ecommerce`, `lead_gen`, `content`, `saas`, `other`) with `category_label`, `audience`, `suggested_goal` with `suggested_goal_label`, `key_pages`, `platforms` with `platform_labels`, `tracker_installed`, `lang`, `pages_read`, `source`, `crawled_at` and `error`. Rules decide it from the page signals; when `LLM_API_KEY` is set the model writes the words from a page digest that went through `redact_text`, and code keeps them only when the category and goal are known values (`source: model`), otherwise the rules stand (`source: rules`).

## Privacy
- `GET /t-config?site=…` (tracker; CORS `*`) returns `{"consent_mode":"persistent"}` with `Cache-Control: public, max-age=3600`; an unknown site returns 404 (metrics.md, “Consent mode”).
- Site objects (`GET /api/sites`, `PATCH /api/sites/{id}`) carry `consent_mode`, `consent_mode_changed_at`, `retention_days` and `recording_retention_days`. `PATCH` accepts them: `consent_mode` ∈ `persistent|ask_first|daily` (a change sets `consent_mode_changed_at` to now), `retention_days` ∈ 30|90|180|365|730, `recording_retention_days` ∈ 30|60|90; other values return 422. When the new periods would delete data now, the request must carry `"confirm_delete": true`, otherwise it returns 409 with the preview; with it the cleanup runs at once and the response adds `deleted` (the counts).
- `GET /api/privacy/retention/preview?site&retention_days&recording_retention_days` returns `{"sessions":120,"events":3400,"recordings":40,"visitors":95}`: what those periods would delete now (missing parameters keep the site's current value).
- `GET /api/privacy/visitor/{visitor_id}?site=…` returns `{"visitor":{"id","first_seen","first_ad_id","first_source"},"sessions":[{"id","started_at","ended_at","landing_path","source","ad_id","utm_source","utm_medium","utm_campaign","device","browser","os","has_recording","events":[{"ts","type","path","title","selector","text","props"}]}]}`; 404 when the site has no such visitor.
- `DELETE /api/privacy/visitor/{visitor_id}?site=…` deletes them and returns `{"sessions":3,"events":41,"recordings":1}`; 404 when unknown. A `privacy_log` row records the counts without the id.
- `GET /api/privacy/log?site=…` returns the site's `privacy_log` rows, newest first (at most 50).
- `GET /api/overview` also returns `privacy`: `{"consent_mode":"daily","consent_mode_changed_at":"…Z"}`. Session rows and session detail carry `recording`: `ok`, `missing` or `expired` (deleted by retention).

## Analytics

Session analytics accept a required `site`, optional inclusive `from` and `to` dates, and optional `device`, `ad_id`, `source`, `utm_campaign`, `browser` and `goal` filters. Dates are days in the site's timezone and default to the last 14 days. A range longer than 400 days returns 422 (also on heatmap and agent endpoints); `from` after `to` returns 400. Only countable sessions are included (metrics.md). To select missing attribution, pass `missing=utm_campaign`, for example. The comma-separated list accepts `source`, `ad_id`, `utm_campaign` and `browser`.

- `GET /api/campaigns?site=…&group_by=utm_campaign` groups sessions by `source`, `utm_campaign` (default) or `ad_id`. The response is `{"rows":[{"key":"Kış 2026","visitors":25,"sessions":30,"goal_sessions":3,"cvr":0.1,"low_data":false}]}` (`low_data`: the row has fewer than 30 sessions). Missing values have a JSON null key. Rows are ordered by session count, then key.
- `GET /api/overview` returns `period`, selected `goal` (nullable), all configured `goals` with current and previous counts, and four `cards` for visitors, sessions, goal sessions and conversion rate. Cards have `value`, `prev` and `delta_pct`; the conversion card also has `delta_pp` (metrics.md, “Today and the previous period”). Each goal has `id`, `name`, `value`, `prev`, `delta_pct`, `sessions` (its denominator, the period's sessions) and `low_data`. Daily `series` entries have `date`, `sessions`, `goal_sessions`, `prev_sessions`, `prev_goal_sessions` and `partial`. `period` has `from`, `to`, `days`, `partial_today` and `as_of`. The `sources` and `campaigns` arrays use the campaign row shape. Also returned: `low_data` (fewer than 30 sessions), `recording_rate` (0–1, null with no sessions) with its numerator `recorded_sessions` (playable recordings; the denominator is the sessions card) and `timezone`.

```json
{"period": {"from": "2026-11-22", "to": "2026-12-05", "days": 14, "partial_today": true, "as_of": "2026-12-05T11:30:00Z"},
 "timezone": "Europe/Istanbul", "low_data": false, "recording_rate": 0.82,
 "goal": {"id": 1, "name": "Satın alma"},
 "goals": [{"id": 1, "name": "Satın alma", "value": 31, "prev": 27, "delta_pct": 0.1481, "sessions": 920, "low_data": false}],
 "cards": {"visitors": {"value": 700, "prev": 640, "delta_pct": 0.0938},
           "sessions": {"value": 920, "prev": 860, "delta_pct": 0.0698},
           "goal_sessions": {"value": 31, "prev": 27, "delta_pct": 0.1481},
           "cvr": {"value": 0.0337, "prev": 0.0314, "delta_pct": 0.0732, "delta_pp": 0.0023}},
 "series": [{"date": "2026-11-22", "sessions": 64, "goal_sessions": 2, "prev_sessions": 58, "prev_goal_sessions": 1, "partial": false},
            {"date": "2026-12-05", "sessions": 30, "goal_sessions": 1, "prev_sessions": 33, "prev_goal_sessions": 1, "partial": true}],
 "sources": [], "campaigns": []}
```
- `GET /api/funnel` returns `steps` with `key`, `name`, `count`, `prev_count` (the previous step's count; the first step repeats its own), `rate_prev`, `rate_first` and `low_data` (the step's previous step has fewer than 30 sessions; the first step uses its own count). It also returns a top-level `low_data`, true when the first step has fewer than 30 sessions. Optional `breakdown=device|ad` returns groups with `key`, `label` and the same steps.
- `GET /api/sessions` returns `total`, `rows`, `recording_rate` and `recorded_sessions` (its numerator; `total` is the denominator); each row carries its `visitor_id`. Additional filters are `goal_reached`, `reached`, `not_reached`, `has_rage_click`, `has_error`, `recording=missing`, `frustrated=true|false` (score ≥ 30 / scored below 30) and `signal=<signal key>` (the session's breakdown contains it). Each row carries `frustration_score` (null while the session is open) and `frustration_signals`. Each row carries `recording`: `ok`, `missing` (a recording exists but has no full snapshot, or there is no recording at all) or `expired` (deleted by retention). Pagination uses `limit` (default 50) and `offset`. Rows carry session ID, start and duration, device/browser/OS, `source`, `ad_id`, `utm_source`, `utm_campaign`, landing path, page count, furthest step and flags for goal, rage clicks, errors and recording.
- `GET /api/sessions/{id}?site=…` (`site` required) adds chronological `events`, `timeline_text` and `frustration`: `{"score": 45, "signals": [{"kind": "rage_click", "count": 2, "points": 30}, …]}` (signals by points, highest first; `score` null while the session is open); and `moments`: `[{"t_ms", "kind": "frustration"|"error"|"goal"|"cart"|"page", "type", "label"}]` (metrics.md, "Session moments"); a session of another site is 404, like a missing one. Each event contains `ts`, relative `t_ms`, `type`, `path`, `selector`, `text`, `x`, `y` and `props`. `GET /api/sessions/{id}/recording?site=…` (`site` required) returns `{"events":[…]}` sorted by rrweb timestamp, built from the `recording_chunks` rows in `seq` order. It returns 404 when no recording is available or when the session belongs to another site.
- `GET /api/compare` accepts row and column dimensions `ad` (alias `ad_id`), `adset`, `campaign` (Meta ad, ad set and campaign, labelled with their Meta names), `utm_campaign`, `device`, `source`, `browser`, `landing_path` and `funnel_step` (the furthest funnel step the session reached). `campaign` now means the Meta campaign; the UTM campaign is `utm_campaign` only. Metrics are `conversion`, `visitors`, `events`, `reach` (`reach` needs `cols=funnel_step` and rows other than `funnel_step`) and `frustration` (numerator: frustrated sessions, score ≥ 30; denominator: scored sessions; `low_data` below 30 scored sessions; with `cols=funnel_step` the column is the furthest step reached). `attribution=last|first` (default `last`; metrics.md, “Attribution”) decides which ad a session belongs to for `ad`, `adset` and `campaign`, and for the `ad_id` filter. The response contains `rows`, `cols`, `cells`, `row_totals`, `col_totals`, `total`, `metric` and `attribution`. Each value includes `goal_sessions`, `sessions`, `rate`, `visitors`, `events`, the selected metric `value`, `numerator`, `denominator` and `low_data` (its own denominator below 30). For `conversion` the numerator is goal sessions and the denominator sessions; for `reach` the numerator is the row's sessions that reached the column's step and the denominator all of the row's sessions; for `visitors` and `events` both are null and `low_data` uses sessions. Rate cells (`conversion`, `reach`) carry `flag`: `"below"` when the pattern test marks them (metrics.md, “Comparison pattern”), otherwise null. Missing dimension keys are null; for `ad`, `adset` and `campaign` their label is “Reklamsız / bilinmiyor”, for other dimensions “Belirtilmemiş”. For `funnel_step` the keys are step keys in funnel order and labels are step names.
- `GET /api/live?site=…` (metrics.md, “Live visitors”; ignores dates and filters) returns `{"count":3,"from_meta":2,"as_of":"…Z","rows":[{"session_id":"…","device":"mobile","source":"meta","ad_id":"1202…","ad_name":"Kış kabanı — video","page":"/products/kaban","duration_s":95,"event_count":14,"last_event_at":"…Z"}]}`. `ad_name` is the Meta name, else the raw id, null without an ad. Rows are ordered by `last_event_at` descending, at most 50. The panel polls it every 10 seconds.
- `GET /api/journeys/channels?site&from&to&goal&level=source|campaign|ad` (metrics.md, “Channel journey”) returns `nodes` with `id` (`first:meta`, `last:google`, `outcome:converted`, `first:__other__`), `label`, `column` (0 first touch, 1 last touch, 2 outcome), `visitors`, `conversions`, `rate`, `low_data` and, for a merged node, `members` (the merged keys); `links` with `source`, `target` (node ids) and `visitors`; `total_visitors`, `converted`, `level` and `goal`. Device and ad filters do not apply (the journey crosses sessions).
- `GET /api/paths?site&from&to&start_kind=session|page|event|step&start=…&direction=forward|backward&steps=4&group=exact|first_segment&goal&ad_id&device` (metrics.md, “Path exploration”) returns `{"root":{"path":"Oturum başı","sessions":920,"goal_sessions":31,"exits":0,"low_data":false,"children":[{"path":"/products/kaban","sessions":610,…,"children":[…]},{"path":"Diğer","other":true,…}]},"direction":"forward","steps":4,"group":"exact","anchor":{"kind":"session","start":null}}`. Each node has `path`, `sessions`, `goal_sessions`, `rate` (goal_sessions / sessions, null with no sessions), `exits`, `low_data`, `other` and `children` (at most 5 plus “Diğer”). `start` is required for `page`, `event` and `step` (`step`: a funnel step key; the root's `sessions` equals that step's `count` in `GET /api/funnel`); an unknown `start_kind`, `direction`, `group` or step key, or `steps` outside 1–5, returns 422 (every query-validation error of the analytics endpoints answers 422). The `path` filter of `GET /api/sessions` accepts the same `start_kind=step`.
- `GET /api/sessions` also accepts `journey=<node id>` with `level` (the visitors of that journey node; their countable sessions in the period) and `path=<JSON>` with `{"start_kind","start","direction","group","seq":[…]}` (the sessions that follow the node's path; a `null` element of `seq` is the “Diğer” branch at that level). Both are computed by the same functions as the screens: a path list's total equals the node's `sessions`, and a journey list holds exactly the node's `visitors` (each with all of their sessions in the period).
- `GET /api/events?site=…` returns event types for the period with their `count`, `last_seen` and `is_goal` flag.
- `GET /api/impact?site&from&to&goal&ad_id&device&condition=<JSON>` (metrics.md, "Impact card"): `condition` has exactly one
  of `has_signal`, `has_event`, `page_prefix`, `clicked` (`{"selector","path"?}`) or `dropped_before_step`; anything else is
  400. Response:
  `{"condition": {"has_signal": "rage_click"}, "goal": {"id": 1, "name": "Satın alma"},
    "matched": {"sessions": 41, "goal_sessions": 1, "rate": 0.0244, "low_data": false},
    "others": {"sessions": 1220, "goal_sessions": 38, "rate": 0.0311, "low_data": false},
    "p_value": 0.004, "significant": true, "direction": "worse",
    "loss": {"ad_id": "1202…", "ad_name": "Kış kabanı — video", "currency": "TRY", "share": 0.31, "lost_money": 1900.0,
             "lost_per_day": 135.71}, "reason": null}`.
  `direction` is `worse`, `better` or `same` (matched vs others). `loss` is null unless the difference is significant, the
  matched group is worse, `ad_id` is given and the ad has a loss (`loss_status: ok`); `reason` then says why:
  `low_data`, `not_significant`, `better`, `no_ad` or `no_loss`. `p_value` is null when a group is empty.

## Reports and heatmaps

- `POST /api/query` accepts `site`, dates, optional `event`, `measure` (count, visitors or sessions), `granularity` (total or day), optional `breakdown` and `filters`. Available fields are ad/ad_id, campaign/utm_campaign, device, path, source, browser, os and type. Filters use `field`, `op` (eq, neq or in) and `value`; a missing value, or a non-text field or op, returns 422. At most 5000 rows are returned. The response has `columns` (`date`, `breakdown`, `value`, `sessions`, `low_data`), `rows` (arrays in that order: each row's distinct matching sessions and its own `low_data`), an independently computed `total`, `sessions` (distinct matching sessions) and `low_data` (`sessions` below 30).
- **Report query v2.** A body with `measures` (or `version: 2`) gets the v2 answer; the body above keeps its old answer, so older callers and the agent's `query` tool keep working.
  - `measures`: one to four of `events`, `visitors`, `sessions`, `goal_sessions`, `cvr`, `events_per_session`, `sum_prop`, `avg_prop`. `sum_prop` and `avg_prop` need `prop`, the name of a numeric event property (letters, digits, `_`; for example `value` on `purchase`); only values that read as numbers count.
  - `event`: optional event type; without it every event of the period counts.
  - `breakdown`: a field name or a list of at most two: `ad`, `adset`, `campaign` (Meta, labelled with Meta names), `utm_source`, `utm_medium`, `utm_campaign`, `source`, `device`, `browser`, `os`, `path`, `landing_path`, `type`, `in_app_browser`. `ad_id` is an alias of `ad`. No country or city: they are not collected.
  - `filters`: a list joined with AND, each `{field, op, value}` with the breakdown fields and `op` `eq`, `neq`, `in` (list) or `contains` (case-insensitive substring). A filter whose value is empty (`""` or `[]`) is ignored and listed in `meta.ignored_filters`.
  - `granularity`: `total`, `day` or `week` (local dates of the event time in the site timezone; a week starts on Monday and is labelled by its first day).
  - `compare`: `none` (default) or `previous` (the previous period of metrics.md, today cut at the same local time).
  - `top`: the first N breakdown values (default 10, 1–50), ranked by the first measure over the whole period; every other value goes into one `Diğer` row per date bucket (`other: true`).
  - Answer:
```json
{"version": 2,
 "columns": [{"key": "ad", "label": "Reklam", "kind": "dimension"},
             {"key": "goal_sessions", "label": "Hedefe ulaşan oturum", "kind": "count"},
             {"key": "cvr", "label": "Dönüşüm oranı", "kind": "rate"}],
 "rows": [{"date": null, "keys": ["120210000000000001"], "labels": ["Kış kabanı — video"], "other": false,
           "values": {"goal_sessions": 23, "cvr": 0.0125}, "sessions": 1844, "low_data": false,
           "prev": {"goal_sessions": 20, "cvr": 0.0118}, "change": {"goal_sessions": 0.15, "cvr": 0.0007}}],
 "totals": {"goal_sessions": 137, "cvr": 0.036}, "prev_totals": {"goal_sessions": 120, "cvr": 0.037},
 "total_change": {"goal_sessions": 0.1417, "cvr": -0.001}, "sessions": 3811, "low_data": false,
 "meta": {"from": "2026-11-22", "to": "2026-12-05", "timezone": "Europe/Istanbul", "sessions": 3811,
          "excluded": {"bot": 12, "test": 3, "no_page_view": 40}, "elapsed_ms": 84, "is_sample": true,
          "previous": {"from": "2026-11-08", "to": "2026-11-21", "cut_at": "14:30"}, "ignored_filters": []}}
```
  `kind` of a measure: `count` (events, visitors, sessions, goal_sessions), `rate` (cvr), `ratio` (events_per_session, avg_prop), `sum` (sum_prop). `change` is the relative change for `count`, `ratio` and `sum`, and the difference in points (0–1 scale) for `rate`; null when the previous value is 0 or missing. `prev`, `change`, `prev_totals` and `total_change` are present only with `compare=previous`. `sessions` of a row is its distinct matching sessions, and `low_data` is `sessions` below 30. With `cvr` among the measures every row and the answer also carry `goal_sessions` (the numerator behind the rate). `meta.excluded` counts the sessions of the period (session start, site timezone) left out of every report: bots, then test traffic, then sessions without a page view, each session counted once in that order. At most 5000 rows.
- `GET /api/saved_reports?site=…` lists reports. `POST /api/saved_reports` accepts `site`, `name` and query `spec`. The panel saves v2 specs with `version: 2`; a saved spec without `version` is the old form and opens as `events` / `visitors` / `sessions` (from `measure` `count` / `visitors` / `sessions`) with its single breakdown. `DELETE /api/saved_reports/{id}?site=…` removes one; `site` is required (422 without it) and another site's report is 404.
- `GET /api/heatmap/pages` lists paths with `views`, `clicks_mobile` and `clicks_desktop`, most viewed first. With no device given, the panel opens a page on the device that has more clicks (desktop wins a tie). `GET /api/heatmap/clicks` accepts a path and device and returns points, maximum density, dimensions, a snapshot URL, `views` and `low_data` (fewer than 30 page views). `GET /api/heatmap/scroll` returns scroll-depth bands (`from_pct`, `to_pct`, `reach` with its numerator `reached`, page views that got that deep; the denominator is `views`), snapshot metadata, `views` and `low_data`. `GET /api/heatmap/snapshot` serves the page image.

- `GET /api/heatmap/compare?site&from&to&path&device&a=<ad_id>&b=<ad_id|others>` (metrics.md, "Heatmap comparison"):
  `{"path", "device", "width", "height", "snapshot_url" | null, "a": {"key", "label" (ad name; null for `others`),
  "views", "low_data", "points", "max", "total"}, "b": {…}, "elements": [{"key", "selector", "text", "y_pct", "band" (25/50/75/100),
  "x", "y" (mean click position in snapshot pixels, for the marker), "a": {"views", "visible", "visible_rate", "clicked",
  "click_rate", "clickers", "goal_clickers", "goal_rate", "low_data": {"visible": bool, "click": bool, "goal": bool}},
  "b": {…}, "p": {"visible", "click", "goal"} (null when a side has no denominator), "differs": ["click", …],
  "significant": bool}], "goal": {"id", "name"} | null}`. Width and height come from the page snapshot; without a snapshot
  they are 0 and `snapshot_url` is null (the numbers still come). `points` are binned like `/api/heatmap/clicks`. The panel's
  `ad_id` filter does not apply (the cohorts are `a` and `b`). `a` is required; `b` defaults to `others`; `a == b` is 400.

## Errors and alerts
- `GET /api/errors?site&from&to&…filters&limit=50` (metrics.md, "Error groups"):
  `{"total_sessions", "error_sessions", "low_data", "groups": [{"id", "kind": "js"|"api", "message", "file", "line",
  "method", "path", "status", "events", "sessions", "share", "first_seen", "last_seen", "ads": [{"ad_id", "name",
  "sessions"}], "devices": {"mobile": n, …}, "browsers": {"Safari": n, …}, "sample_sessions": [id, …],
  "condition": {"error_group": id}}]}`, most affected sessions first. JS fields are null for API groups and the reverse.
- `GET /api/sessions` also accepts `error_group=<id>`.
- `GET /api/alerts?site` → `{"unread", "alerts": [{"id", "kind", "key", "data", "created_at", "read_at"}]}`: the last 30
  days, newest first, at most 50. `data` holds the numbers behind the alert (`rate`, `baseline`, `affected`, `base`, and the
  group's label fields, the ad's name and `lost_money`, `baseline_lost`, `currency`); the panel words it from copy.ts.
- `POST /api/alerts/read?site` with `{"ids": [..]}` (or no body: all) marks alerts read; another site's id is ignored.

## Session summary
- `GET /api/sessions/{id}/summary?site` → `{"available": bool, "summary": {"text", "source": "model"|"corrected",
  "created_at"} | null}`: the cached summary; `available` is false while the agent is off.
- `POST /api/sessions/{id}/summary?site` creates it (or returns the cached one for the same input):
  `{"summary": {"text", "source": "model"|"corrected"|"template", "created_at"}}`. Agent off: 409. Another site's session: 404.

## Visitor quality (metrics.md, "Visitor quality score")
- `GET /api/sessions` rows also carry `quality_score` (0–1, null until scored), `quality_model_version` (0 = Basit mod) and
  `quality_reasons`; the filter `quality=high|low|none` keeps qualified (≥ `QUALIFIED_MIN` of the score's mode), scored
  below it, or unscored sessions. `GET /api/sessions/{id}` adds `quality: {"score", "mode": "simple"|"learned",
  "model_version", "qualified", "reasons": [{"feature", "label", "direction", "value"}]}`.
- `GET /api/live` rows carry `quality_score` and `qualified` (null before the session is 60 seconds old).
- `GET /api/meta/campaigns`: every ad, ad set, campaign and the totals carry `quality_scored`, `qualified_sessions`,
  `avg_quality` (mean of the scored sessions; null with none) and `qualified_share` (`qualified_sessions / quality_scored`).
- `GET /api/quality/model?site` → `{"mode": "simple"|"learned", "qualified_min", "active": {model row} | null,
  "history": [model rows, newest first, at most 30], "progress": {"sessions", "goals", "min_sessions", "min_goals",
  "missing_sessions", "missing_goals", "eligible"}, "features": [{"key", "label", "group", "definition"}], "simple_rules":
  [{"key", "label", "points"}], "is_sample"}`. A model row: `{"version", "created_at", "kind", "train_sessions", "train_goals",
  "test_sessions", "test_goals", "metrics": {"auc", "pr_auc", "brier", "base_rate", "calibration": [{"bin", "predicted",
  "observed", "sessions"}]}, "candidates", "active_metrics", "importances": [{"feature", "label", "importance"}], "active",
  "decision", "reason", "is_sample"}`.
- `POST /api/quality/retrain?site` trains now (metrics.md) and answers `{"result": "accepted"|"rejected"|"not_eligible",
  "model": {model row} | null, "progress"}`. A sample site is read-only for accounts (403, api.md "Site isolation"); its
  model is trained by the seed and by the nightly job like any other site's.

## Summary card

- `GET /api/summary?site&from&to&goal` (and the session filters) returns the overview's “Özet”: up to four sentences and up to three actions built by rules from the query layer (metrics.md, “Summary”). It never calls the model, so it works while the agent is off.

```json
{"sentences": [
   {"kind": "top_loss", "lead": "En çok kaybettiren reklam 'Kış kabanı — video'",
    "text": "En çok kaybettiren reklam 'Kış kabanı — video': bu dönemde yaklaşık ₺1.173 (günde ₺84). Dönüşümü %1,5, diğer reklamlarınki %6,9.",
    "numbers": {"lost_money": 1172.73, "lost_per_day": 83.77, "cvr": 0.015, "baseline_cvr": 0.0688},
    "link": "/campaigns?ad_id=120210000000000001", "link_label": "Kampanyalar'da gör"}],
 "actions": [
   {"kind": "watch_sessions", "title": "Bu reklamın oturumlarını izle", "detail": "Hedefe ulaşmayan, kaydı olan oturumlar",
    "link": "/sessions?ad_id=120210000000000001&goal_reached=false&recording=ok", "requires_agent": false},
   {"kind": "investigate", "title": "Ajanla incele", "detail": "'Kış kabanı — video' neden satmıyor?",
    "link": null, "ad_id": "120210000000000001", "requires_agent": true}],
 "currency": "TRY", "as_of": "2026-12-05T11:30:00Z"}
```
`kind` of a sentence: `top_loss`, `measurement`, `funnel_drop`, `trend`; `lead` is the opening phrase the panel shows in bold. `kind` of an action: `watch_sessions`, `review_finding` (with `finding_id`), `investigate` (with `ad_id`), `fix_measurement`; `investigate` (`requires_agent: true`) is returned only while the agent is on. Without sentences `sentences` is empty and `empty` holds the card's sentence ("Henüz öne çıkan bir şey yok. Veri arttıkça burada özet görünecek."), otherwise `empty` is null. `link` paths are relative and carry only their own parameters; the panel adds the current site, dates and filters.

## Investigation agent

See `agent.md`. Streams are `text/event-stream` with events `thread`, `step` (`tool`, `label`, optional `mode`), `text` (`delta`), `finding` (finding object) and `done`.

- `GET /api/agent/status?site=…&from&to` returns `{"llm": true, "model": "meta/muse-glimmer-30b", "mode": "llm", "redaction": true, "ready": true, "reason": null}`. `redaction` is always true: visitor data is masked before the model (agent.md, "Privacy"). `mode` is `off` without `LLM_API_KEY`; then chat and investigate stream one `text` ("Ajan kapalı: …") and `done`. With `site`, `ready` says whether any ad has `loss_status = "ok"`; otherwise `reason` carries the Turkish sentence the agent says. Unknown site 404.
- `GET /api/agent/suggestions?site=…&from&to` returns names taken from the site's own data, for the panel's suggested questions: `{"ad": {"id": "…", "name": "…"} | null, "page": "/pricing" | null, "goal": "Form gönderimi" | null}`. `ad` is the ad that lost the most money, then the ad with the most spend, then the ad with the most sessions (`meta_ads` name, falling back to the raw ID). `page` is the most viewed path. `goal` is the primary goal's name.
- `POST /api/agent/chat` accepts `site`, `thread_id` (nullable), `message` and `context`, and streams the answer. `context` describes the screen the user is on (agent.md, “Screen context”); every field is optional and it carries no numbers (a number anywhere except `filters.goal` → 422). A top-level `ad_id` is still accepted and read as `filters.ad_id`.

```json
{"site": "demo", "thread_id": null, "message": "Oturum sayısı öncekine göre neden %18 düştü?",
 "context": {"page": "overview", "from": "2026-11-22", "to": "2026-12-05",
             "filters": {"device": "mobile", "source": null, "browser": null, "ad_id": null, "utm_campaign": null,
                         "goal": 1, "missing": []},
             "view": {"card": "sessions"}}}
```
`page`: `overview`, `campaigns`, `compare`, `funnel`, `sessions`, `reports`, `heatmap`, `events`, `settings`, `agent`, `journeys`, `paths`. `view` keys (all text): `card`; `rows`, `cols`, `metric`, `row`, `col` (compare); `step` (funnel); `session_id` (sessions); `report_spec` (reports, the report's query spec without numbers); `ad_id`, `column` (campaigns).
- `POST /api/agent/investigate?site=…&ad_id&from&to` runs the agent with a fixed "investigate this ad" instruction (a new thread) and streams it.
- `GET /api/agent/threads?site=…` lists threads (`id`, `title`, `created_at`); `GET /api/agent/threads/{id}?site=…` (`site` required) returns its messages (a finding message carries the finding); a thread of another site is 404.
- `GET /api/findings?site=…&status&ad_id` lists findings, pending first then by `lost_per_day`. `POST /api/findings/{id}/approve?site=…` and `/reject?site=…` (`site` required) set the status and return the finding; an unknown id or a finding of another site is 404 and nothing changes. A finding has `id`, `ad_id`, `ad_name` (from `meta_ads`), `created_at`, `title`, `detail`, `step_key`, `device`, `rule`, `rate_ad`, `n_ad`, `rate_cmp`, `n_cmp`, `p_value`, `lost_per_day`, `evidence` (`session_id`, `t_ms`, `note`), `action`, `status` and `origin`.

Model settings (`.env`): `LLM_API_KEY` (empty = agent off), `LLM_BASE_URL`, `LLM_MODEL`, `LLM_VISION_MODEL`.

## Meta connection (read-only)

The connection uses Facebook Login for Business with the `ads_read` permission only; nothing is ever written to Meta. Settings come from `.env`: `META_APP_ID`, `META_APP_SECRET`, `META_CONFIG_ID`, `META_REDIRECT_URI` (`{PUBLIC_API_URL}/api/meta/callback`), `META_GRAPH_VERSION`, `TOKEN_ENCRYPTION_KEY` (Fernet) and the optional development token `META_ACCESS_TOKEN`. The access token is stored encrypted and never appears in a response or a log line; Graph calls send it in the `Authorization` header, not the URL (the only exceptions are the two calls where Meta requires the token as a parameter: `fb_exchange_token` and `debug_token`'s `input_token`; request URLs are never logged), and every Graph request carries `appsecret_proof` (hex HMAC-SHA256 of the token keyed with `META_APP_SECRET`); without `META_APP_SECRET` no request is sent. Sample sites never call Meta.

| Operation | Response |
| --- | --- |
| `GET /api/meta/connect?site=…&return=settings\|setup` | 302 to the Meta OAuth dialog with `client_id`, `redirect_uri`, `state`, `config_id`, `response_type=code` and `override_default_response_type=true`. The single-use `state` is stored for 10 minutes. If `META_ACCESS_TOKEN` is set, OAuth is skipped and the connection is created with `source=env`: the token is checked with `debug_token`; a token that never expires (system user) is kept as is, otherwise it is exchanged with `fb_exchange_token` for a long-lived one. The resulting token is stored encrypted like an OAuth token. If the exchange fails the original token is used, its expiry is stored and `token_warning` explains it. Permissions are checked as in the callback. The browser is then redirected straight back. Unknown site 404; missing Meta settings 503. |
| `GET /api/meta/callback?code=…&state=…` | Validates `state`, exchanges `code` server-side, exchanges again with `fb_exchange_token` for a long-lived token, reads `/me` and `/me/permissions`, then 302 back: `/settings?site=…&tab=meta&meta=connected` (or `/setup?site=…&step=meta&meta=connected`). Failures redirect with `meta_error=state` (invalid, expired or reused state), `permissions` (Meta answered `error_code=200`: the user has no role in the app or the Facebook Login for Business configuration does not include `ads_read`; checked before `error`), `denied` (user cancelled, `error=access_denied`), `no_ads_read` (permission not granted) or `exchange` (Meta rejected the code). |
| `GET /api/meta/status?site=…` | Connection state, below. |
| `GET /api/meta/ad-accounts?site=…` | Refreshes `/me/adaccounts` from Meta (stored copy for sample sites) and lists accounts. |
| `POST /api/meta/ad-accounts/select` | Body `{"site":"s1a2b3c4","account_id":"1234567890"}`. Selects one account and starts the first sync in the background. 202. |
| `POST /api/meta/sync` | Body `{"site":"s1a2b3c4"}`. Starts a sync in the background: 202 `{"sync_running":true}`. 409 when one is already running (the per-site advisory lock is held), 400 when no account is selected or no token. Sample site: 200 `{"skipped":"sample"}` with no request to Meta. |
| `DELETE /api/meta/connection?site=…` | Deletes the token; synced campaigns, ads and insights stay. 204. |
| `GET /api/meta/link-check?site=…` | Ad link check, below. |
| `GET /api/meta/campaigns?site=…` | Campaign tree with spend and lost money, below. Accepts the session analytics filters and dates, and `compare=previous`. |
| `GET /api/meta/measurement?site=…&from=…&to=…&goal=…` | Measurement audit per ad, below. `goal` defaults to the primary goal. Accepts the session analytics filters; `ad_id` and `utm_campaign` narrow the rows. |
| `GET /api/meta/action-types?site=…` | Distinct `action_type` values seen in the synced `actions` of the selected account, most frequent first: `[{"action_type": "offsite_conversion.fb_pixel_purchase", "days": 28}]` (`days` = number of insight rows carrying it). Empty array without synced data. |

`GET /api/meta/status?site=s1a2b3c4`:
```json
{"connected": true, "source": "oauth", "using_dev_token": false,
 "permissions": [{"permission": "ads_read", "status": "granted"}],
 "token_expires_at": "2027-02-03T10:00:00Z", "token_warning": null,
 "account": {"id": "1234567890", "name": "Lina Studio Reklam", "currency": "TRY", "timezone_name": "Europe/Istanbul"},
 "last_sync_at": "2026-12-05T09:00:12Z", "last_error": null, "sync_running": false}
```
Not connected: `{"connected": false, "source": null, "using_dev_token": false, "permissions": [], "token_expires_at": null, "token_warning": null, "account": null, "last_sync_at": null, "last_error": null, "sync_running": false}`. After a disconnect `connected` is false but earlier data is still served by the campaign tree. `sync_running` is read live from the per-site Postgres advisory lock that a sync holds (`pg_try_advisory_lock`), never from a stored flag, so a crash cannot leave it stuck. `token_expires_at` is null for a token that never expires. Example warning for `source=env`: `"token_warning": "Geliştirici token'ı uzun ömürlü token'a çevrilemedi; 2026-12-06 10:00 UTC'de sona erecek."`.

`GET /api/meta/ad-accounts?site=s1a2b3c4`:
```json
[{"id": "1234567890", "name": "Lina Studio Reklam", "currency": "TRY", "timezone_name": "Europe/Istanbul", "account_status": 1, "is_selected": true}]
```

`GET /api/meta/link-check?site=s1a2b3c4` (active ads first, then by campaign and ad name):
```json
{"rows": [
  {"ad_id": "120210000000000001", "ad_name": "Kış kabanı — video", "campaign_name": "Kış 2026", "effective_status": "ACTIVE", "status": "ok", "fix": null},
  {"ad_id": "120210000000000003", "ad_name": "Triko — görsel", "campaign_name": "Kış 2026", "effective_status": "ACTIVE", "status": "partial", "fix": "&ad_id={{ad.id}}"},
  {"ad_id": "120210000000000009", "ad_name": "Eski kampanya", "campaign_name": "Sonbahar", "effective_status": "PAUSED", "status": "missing", "fix": "utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.name}}&ad_id={{ad.id}}"}],
 "counts": {"ok": 1, "partial": 1, "missing": 1}}
```

`GET /api/meta/campaigns?site=demo&from=2026-11-22&to=2026-12-05`:
```json
{"connected": true, "currency": "TRY", "timezone_name": "Europe/Istanbul", "cost_available": true, "days": 14,
 "totals": {"spend": 2520.0, "impressions": 131000, "inline_link_clicks": 1100, "sessions": 920, "click_to_site": 0.8364,
            "goal_sessions": 31, "cvr": 0.0337, "cost_per_session": 2.74, "cost_per_goal": 81.29,
            "baseline_cvr": 0.0337, "expected_goals": 46.09, "lost_money": 1172.73, "lost_per_day": 83.77,
            "loss_status": "ok", "loss_partial": true},
 "top_loss_ad": {"id": "120210000000000001", "name": "Kış kabanı — video", "lost_money": 1172.73},
 "campaigns": [{"id": "23850000000000001", "name": "Kış 2026", "status": "ACTIVE", "spend": 2520.0, "…": "same metrics as totals",
   "adsets": [
    {"id": "23851000000000001", "name": "Kaban — mobil", "status": "ACTIVE", "spend": 1500.0, "…": "same metrics",
     "baseline_cvr": 0.015, "expected_goals": 41.25, "lost_money": 1172.73, "lost_per_day": 83.77, "loss_status": "ok", "loss_partial": false,
     "ads": [{"id": "120210000000000001", "name": "Kış kabanı — video", "status": "ACTIVE", "thumbnail_url": "/store/img/ad1.svg",
              "link_status": "ok", "spend": 1500.0, "impressions": 82000, "inline_link_clicks": 700, "sessions": 600,
              "click_to_site": 0.8571, "goal_sessions": 9, "cvr": 0.015, "cost_per_session": 2.5, "cost_per_goal": 166.67,
              "baseline_cvr": 0.0688, "expected_goals": 41.25, "lost_money": 1172.73, "lost_per_day": 83.77, "loss_status": "ok"}]},
    {"id": "23851000000000002", "name": "Kaban — geniş kitle", "…": "same metrics",
     "ads": [{"id": "120210000000000002", "name": "Kış kabanı — carousel", "spend": 900.0, "sessions": 300, "goal_sessions": 21,
              "…": "same metrics", "baseline_cvr": 0.0161, "expected_goals": 4.84, "lost_money": 0.0, "lost_per_day": 0.0,
              "loss_status": "ok"}]},
    {"id": "23851000000000003", "name": "Triko — ilgi alanı", "…": "same metrics", "loss_status": "low_data", "loss_partial": true,
     "lost_money": null, "lost_per_day": null, "expected_goals": null,
     "ads": [{"id": "120210000000000003", "name": "Triko — görsel", "spend": 120.0, "sessions": 20, "goal_sessions": 1,
              "…": "same metrics", "baseline_cvr": 0.0333, "expected_goals": 0.67, "lost_money": null, "lost_per_day": null,
              "loss_status": "low_data"}]}]}],
 "weak": [{"campaign_name": "Kış 2026", "campaign_id": "23850000000000001", "sessions": 12, "goal_sessions": 1, "cvr": 0.0833, "low_data": true}],
 "unmatched": [{"ad_id": "999", "sessions": 3, "goal_sessions": 0, "cvr": 0.0, "low_data": true}]}
```
In this example the video ad's comparison group is the other two ads: (21 + 1) / (300 + 20) = 0.06875, so 600 sessions should have brought 41.25 goal sessions; it brought 9, so 1500 × (1 − 9 / 41.25) = 1172.73 TRY was lost, 83.77 a day over 14 days. The carousel beat its baseline (0 lost); the knitwear ad has fewer than 30 sessions (`low_data`), so the totals are marked partial.

Lost-money fields (`baseline_cvr` with its numerator `baseline_goals` and denominator `baseline_sessions`, `expected_goals`, `lost_money`, `lost_per_day`, `loss_status`, and `loss_partial` on ad set, campaign and totals rows) follow metrics.md, “Lost money”. With `cost_available=false` they are all null. `top_loss_ad` is the visible ad with the largest non-null, non-zero `lost_money` (null if none). Every ad, ad set, campaign and totals node also has `frustrated_sessions`, `scored_sessions` and `frustrated_share` (frustrated / scored, null when none is scored; metrics.md, "Frustration score"). Every ad, ad set, campaign and totals node, and every weak and unmatched row, also has `low_data` (matched `sessions` below 30), independent of `loss_status`. `partial_today` is true when the period's last day is today in the ad account's timezone. With `compare=previous` every node also has `prev`: `{"spend": 2210.0, "sessions": 840, "goal_sessions": 30, "cvr": 0.0357, "lost_money": 980.4}` (metrics.md, “Lost money”, previous period); without it `prev` is absent. `days` is the number of days in the selected period. Names are null when Meta has none; the panel then shows the raw ID. With no connection and no synced data: `{"connected": false, "currency": null, "timezone_name": null, "cost_available": true, "days": 14, "totals": null, "top_loss_ad": null, "campaigns": [], "weak": [], "unmatched": []}`. `cost_available` always reflects only the filters (false exactly when a session-only filter is active), including in this empty answer.

`GET /api/meta/measurement?site=demo&from=2026-11-22&to=2026-12-05` (problem rows first: `over`, `under`, `insufficient`, `consistent`, then by |diff| descending):
```json
{"available": true,
 "goal": {"id": 1, "name": "Satın alma", "meta_action_type": "offsite_conversion.fb_pixel_purchase"},
 "rows": [
  {"ad_id": "120210000000000004", "ad_name": "Geri dönen müşteriler — katalog", "campaign_name": "Kış 2026",
   "meta_count": 46, "our_goal_sessions": 23, "diff": 23, "ratio": 2.0, "status": "over"},
  {"ad_id": "120210000000000003", "ad_name": "Triko — görsel", "campaign_name": "Kış 2026",
   "meta_count": 9, "our_goal_sessions": 18, "diff": -9, "ratio": 0.5, "status": "under"},
  {"ad_id": "120210000000000001", "ad_name": "Kış kabanı — video", "campaign_name": "Kış 2026",
   "meta_count": 40, "our_goal_sessions": 38, "diff": 2, "ratio": 1.0526, "status": "consistent"}],
 "counts": {"consistent": 1, "over": 1, "under": 1, "insufficient": 0, "no_mapping": 0}}
```
Statuses follow metrics.md, “Measurement audit”. Without a mapping every row has `status: "no_mapping"`, `meta_count: null`, `diff: null` and `ratio: null`. While a session-only filter is active: `"available": false` and every row's `meta_count`, `our_goal_sessions`, `diff`, `ratio` and `status` are null. With no goal configured `goal` is null and `rows` is empty. Without synced data: `{"available": true, "goal": {…}, "rows": [], "counts": {"consistent": 0, "over": 0, "under": 0, "insufficient": 0, "no_mapping": 0}}`.

## Meta Pixel and Conversions API (metrics.md, "Meta Pixel and Conversions API", "Pixel health")
Writes on a sample site answer 403 for accounts (site isolation); the admin may change the sample's settings, which never
reach Meta.
- `GET /api/meta/pixels?site` → `{"pixels": [{"id", "name", "last_fired_time", "is_selected"}], "fetched_at"}` (stored).
- `POST /api/meta/pixels/refresh {site}` fetches `adspixels` of the selected account (sample: the stored sample Pixel);
  `POST /api/meta/pixels/select {site, pixel_id}`.
- `GET /api/meta/capi?site` → `{"pixel": {id, name} | null, "token_set", "test_event_code", "enabled", "quality_event",
  "is_sample", "can_send": token and pixel and not sample, "mappings": [{"source", "label", "kind": "event"|"goal",
  "goal": {id, name, is_primary, meta_action_type} | null, "meta_event", "send_capi", "seen": events in 30 days,
  "conflict": bool, "expected_action_types": [...]}], "outbox": {"pending", "sent", "failed", "preview", "skipped"},
  "recent": [last 10 rows: {"event_name", "event_id", "event_time", "status", "source", "payload" (IP masked),
  "response", "last_error"}]}`.
- `PUT /api/meta/capi {site, token?, clear_token?, test_event_code?, enabled?, quality_event?, pixel_id?}`; the token is
  never echoed. `PUT /api/meta/capi/mappings {site, rows: [{source, meta_event, send_capi}]}` (400 on an invalid
  event name).
- `POST /api/meta/capi/test {site}` → `{"sent": bool, "preview": bool, "payload", "events_received", "fbtrace_id",
  "error"}`.
- `GET /api/meta/pixel-health?site&from&to` → `{"status": "ok"|..., "statuses": [{"code", "numbers"}], "events":
  [{"meta_event", "source", "ours", "goal_sessions", "pixel", "pixel_ratio", "capi": {status: n}, "meta_reported",
  "action_type"}], "pages_without_pixel": [{"path", "page_views", "without", "share", "sessions"}], "not_loaded":
  {"sessions", "base", "share", "by_browser": [{"key", "sessions", "base", "share"}], "by_device": [...]},
  "dedup": {"matched", "base", "rate"}, "latency_s", "dataset_quality": {"available", "reason", "events": [...]},
  "pixel": {id, name} | null, "low_data_min": 30}`.
- Alerts: kind `pixel`, key = status code, data = the status numbers.

## Live-review compatibility additions

These clarifications supersede the earlier generic labels and suggestion descriptions.
- Ingestion accepts optional primitive `props.page_view_id` and sanitized click `props.href`. Scroll thresholds, duplicate rejection and legacy page boundaries follow metrics.md; only accepted events update counters.
- Heatmap click elements include a stable composite `key` for selector/text/href groups; existing fields remain. Scroll aggregation is per page-view instance.
- Agent thread messages retain `{role, content}` with object content containing `text`, optional `context` and optional `finding`. Clients also read historical string content or top-level text/findings, never stringify objects as user text.
- `/api/agent/status` keeps `ready` and `reason`, adding `reason_code`: `not_connected`, `account_not_selected`, `no_data`, `insufficient_data`, or null when ready. Missing-account copy is “Reklam hesabı seçilmedi”. Campaign empty states make the same distinction and link to `/settings?tab=meta`. `no_data` means connected with an account selected but never synced, or no ad has spend or sessions in the period; `insufficient_data` means data exists but no ad reaches the 30-session rule (`LOW_DATA_MIN`). `/campaigns` shows separate states for not connected, account not selected, no sync / no data yet, and too few sessions (a note above the table). `ensure_demo_site()` creates a missing `demo` row with `is_sample=true`; it never changes an existing row.
- `/api/agent/suggestions` accepts optional `page` (screen name) and `path` (selected heatmap path), retaining existing `ad`, `page` and `goal` fields and adding `questions` (strings). The API composes questions from that context. Ad/lost-money questions require status `ready=true`; journeys uses first/last touch, paths uses exits/pre-goal, errors asks about the error groups, heatmap uses the selected path, settings returns no questions. Requests without context use overview defaults. Cache keys include screen/path.
- Sample protection uses `sites.is_sample` and reserved demo identity against flag/source drift, never connection.source alone. Connect/callback/disconnect/account selection/sync cannot initiate real Meta access for a sample site. Mutations return a sample-site error; UI says “Bu örnek sitedir, gerçek hesabını kendi sitende bağla”. Sample reads use stored data only.
- Site responses add read-only `automatic_domains`: only the public demo-store host, never the internal STORE_URL host. PATCH cannot edit it.
- Missing ad/adset/Meta-campaign labels are “Reklamsız / bilinmiyor”; missing UTM campaign is “Kampanyasız / bilinmiyor”; missing source is “Bilinmiyor”. Sources: direct → “Doğrudan”, meta → “Meta”, google → “Google”, organic_social → “Sosyal medya”, referral → “Yönlendirme”, email → “E-posta”. Panel and CSV agree; raw filter keys never change.
