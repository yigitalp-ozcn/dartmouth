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
