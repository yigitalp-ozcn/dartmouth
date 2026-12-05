# Metrics — single definitions (implemented once in `api/app/query/metrics.py`)

Every screen and every agent tool reads these from the query layer. Never recompute in the frontend.

## Scope
- Period = `[from, to]` inclusive dates in site timezone (demo: UTC). `days = to - from + 1`.
- **Ad sessions** = sessions with `ad_id IS NOT NULL` (Meta). Sessions without ad_id are "organic/other".
- **Goal reached (session)** for goal g:
  - `kind=event`: session has an event with `type = g.match`
  - `kind=page`: session has a `page_view` with `path LIKE g.match || '%'`
  - `kind=custom`: session has an event with `type = g.match` (custom from `track()`)
- Default goal = the site's `is_primary` goal (demo: Satın alma = `purchase`).

## Per ad (period)
| Name | Formula |
|---|---|
| spend, impressions, link_clicks | SUM over ad_insights in period |
| sessions | COUNT ad sessions with that ad_id |
| goal_sessions | sessions where goal reached |
| cvr | goal_sessions / sessions (0 if sessions = 0) |
| cost_per_session | spend / sessions |
| cost_per_goal (CPA) | spend / goal_sessions (null if 0) |
| landing_loss_rate | max(0, (link_clicks − sessions) / link_clicks) — Meta clicks that never opened a session |
| benchmark_cvr | per ad: cvr of the site's **other** ad sessions in the period (leave-one-out; falls back to all ads if others < 30 sessions). Response field `benchmark_cvr` = all ads pooled. |
| **lost_money** | `spend × max(0, 1 − cvr / benchmark_cvr)` — post-click money lost vs. the site's own ad average. 0 for ads at/above average. If `sessions < 30` → `null` and `low_data=true`. |
| lost_per_day | lost_money / days |
| worst_step | funnel step with the largest negative gap `(step_rate_ad − step_rate_benchmark)` where step_rate = reached(step)/reached(previous step) |

Why this definition: "spend × non-converting share" is ~98% of spend for every ad and does not discriminate; comparing with the site's own average answers "how much would this ad have saved if it converted after the click like your other ads". It is the number on the home page and the ads table. Sum of `lost_money` over ads = the home page "Kaybedilen para" total (must match exactly).

## Funnel (fixed, `funnel_steps`)
`landing (every session) → product (page /products/ or event view_item) → cart (add_to_cart) → checkout (begin_checkout) → purchase (purchase)`.
A session "reaches" step k if it has step k's event (order not enforced; hackathon simplification). Response returns count per step, rate vs previous step, rate vs first step.

## Overview cards
visitors (distinct visitor_id), sessions, goal_sessions, cvr, each with `prev` = same metrics for the previous period of equal length, and `delta_pct`.

## Compare cell
`rows × cols` dims ∈ {ad, device, source, browser}; cell = {goal_sessions, sessions, rate}; `low_data = sessions < 30`.

## Cohort test (agent, `compare_cohorts`)
Two-proportion z-test (scipy/statsmodels-free implementation fine). Pass iff `p < 0.05` AND `n_ad ≥ 30` AND `n_cmp ≥ 30` AND effect direction matches the hypothesis. Comparison group = sessions of **other ads** with the same device filter, same period.

## Rules (measurable hypothesis, JSON in findings.rule)
```json
{ "cohort": {"ad_id": "120210000000000001", "device": "mobile"},
  "condition": {"after_event": "size_chart_open"},
  "outcome":   {"not_event": "add_to_cart"} }
```
Supported: `condition.after_event` (optional), `condition.has_event`, `condition.has_rage_click`, `condition.has_error`, `condition.page_prefix`; `outcome.event` / `outcome.not_event` / `outcome.exit_within_s`. rate = sessions matching outcome among sessions matching cohort+condition.
Finding `lost_per_day` = ad.lost_per_day × share of the ad's lost sessions that match the rule (cap at ad.lost_per_day).

## Money display
Always `"günde yaklaşık $X"` rounded to whole dollars; totals `$1.234`. Currency USD for demo.
