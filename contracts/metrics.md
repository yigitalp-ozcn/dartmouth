# Behavioral analytics metrics

## Attribution and period

Session metrics use the session's start time and inclusive UTC dates, defaulting to today and the preceding 13 days. The previous period has equal length. Explicit filters always include the site. The tracker reuses a visitor ID across visits and rotates the session after 30 minutes of inactivity. The 30-minute window uses the most recent activity across all tabs, so an idle tab does not split a session that another tab keeps alive. Session attribution includes the landing URL, referrer, classified source, UTM fields, click ID and any supplied ad identifiers. Ad identifiers are text.

Source classification, checked in this order:
- `meta`: an `ad_id` or `fbclid`, or a Meta `utm_source`.
- `email`: `utm_medium=email`, or an email `utm_source` (email, newsletter, mailchimp).
- `google`: `utm_source=google`, or search hosts (Google, Bing, DuckDuckGo, Yahoo, Yandex, Ecosia; subdomains such as `docs.google.com` excluded).
- `organic_social`: social hosts (short hosts such as `t.co` are matched exactly).
- `referral`: any other referrer.
- `direct`: no referrer.

Source is fixed when the session is created. The only later change allowed is from `direct` to `meta`, when attribution arrives in a later batch.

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

Overview cards compare current values with the previous period. Relative change equals (current − previous) / previous, or null when the previous value is zero. The series includes every day in the selected period, including days with zero sessions.

The comparison matrix intersects two session dimensions and displays either conversion, distinct visitors or event count. Each cell, row total, column total and grand total is calculated over its own matching sessions. A cell with fewer than 30 sessions has `low_data=true`.

## Funnel and reports

Each configured funnel step counts sessions reaching its matching event or page. The landing step counts all sessions. Step counts use presence within a session. `rate_prev` and `rate_first` divide by the previous and first step counts respectively. The landing step uses 1 for both rates. Later steps with an empty denominator return zero. A funnel with no configured steps returns empty `steps` and `breakdown`.

Free-form reports count events in the UTC period, or distinct visitors or sessions that emitted those events. Goal conversion uses session start time. Report day grouping uses event time.

## Heatmaps

The click map counts `click` events only; a `rage_click` is already a click and is not counted twice.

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

**Dates.** Meta reports days in the ad account's timezone (`timezone_name`); session days are UTC. A selected day therefore means the account-local day for spend and the UTC day for sessions. The panel shows this as a note next to the cost columns.

**Matching.**
- A session whose `ad_id` equals a synced `meta_ads.id` of the same site is matched to that ad. Missing `adset_id` and `campaign_id` on the session are taken from the ad.
- A session without `ad_id` whose `utm_campaign` equals a Meta campaign name after Turkish-aware lowercasing is a weak match. Both sides go through the same `tr_lower`: trim, map I→ı, İ→i, Ş→ş, Ğ→ğ, Ü→ü, Ö→ö, Ç→ç, then lowercase, so “KIŞ 2026” matches “Kış 2026”. The SQL function `tr_lower` and the Python `app.meta.text.tr_lower` use the identical mapping. Weak matches are listed separately per campaign and never enter spend or cost figures.
- `fbclid` alone never matches a session to an ad.
- A session `ad_id` that is not among the synced ads is unmatched and listed separately.

**Filters.** Date and ad/campaign filters apply to both spend and sessions. Filters that exist only on sessions (device, browser, source, missing attribution) cannot split Meta spend: while one is active, sessions still filter but `cost_per_session`, `cost_per_goal` and `click_to_site` are null and `cost_available=false`, with an explanation in the panel.

**Sync window.** The first sync fetches the last 30 account-local days including today; later syncs refetch the last 3 days, because Meta revises recent data. Rows are upserted by (site, ad, date). Each row also stores Meta's `actions` and `action_values` arrays unchanged (JSONB). They are not shown or used in any metric yet; they are kept for a later measurement audit.

**Link check.** The creative's `url_tags` and the query string of its destination URL are read together.
- `ok`: an `ad_id` parameter whose value is `{{ad.id}}` or the ad's own ID.
- `partial`: at least one `utm_*` parameter but no valid `ad_id`.
- `missing`: neither.
