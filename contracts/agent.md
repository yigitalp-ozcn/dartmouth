# Investigation agent — design (binding for api/app/agent/)

Principle: **the model proposes, code verifies.** The LLM never produces a number shown to the user; every rate, count, p-value and money amount comes from the query layer. A hypothesis that fails the cohort test is never shown as a finding.

## Data sources
- **Ads and money:** `tools.ad_table(filters)` is the agent's only ad source. It reads the Meta tree (`q.meta_campaigns`, i.e. the `meta_*` tables) whose loss fields come from `app.query.insights.compute_losses`. The agent therefore always states exactly what Kampanyalar shows (`lost_money`, `lost_per_day`, `loss_status`, currency). The agent never computes loss itself.
- **Behaviour:** `sessions`, `events`, `funnel_steps` through the existing query functions (`funnel`, `sessions`, `session_detail`, `events_catalogue`, `run_query`) and `app.query.cohort` (rules, z-test, evidence).
- The prototype's `ads` / `ad_insights` tables no longer exist (dropped by `schema.sql`); nothing may reference them.
- Agent output: `findings`, `agent_threads`, `agent_messages`.

## Model
- OpenAI-compatible client (`openai` SDK, `base_url=LLM_BASE_URL`, `api_key=LLM_API_KEY`, `model=LLM_MODEL`, default `meta/muse-glimmer-30b` via OpenRouter `https://openrouter.ai/api/v1`). Uses: tool calling (chat), structured JSON output (hypotheses, finding text), optional vision when `LLM_VISION_MODEL` is set.
- **Basit mod:** with an empty `LLM_API_KEY`, or when an LLM call fails, the agent runs rule-based (below). The SSE `mode` step says "Basit mod (model kapalı)", `GET /api/agent/status` returns `mode: "basic"` and the panel shows a "Basit mod" badge. The demo must never break because of the model.

## Tools (Python functions over the query layer; same functions exposed to the LLM as JSON-schema tools)
| tool | returns |
|---|---|
| `get_ad_metrics(ad_id?, from?, to?)` | ad rows from `ad_table`: spend, sessions, goal sessions, cvr, `lost_money`, `lost_per_day`, `loss_status`, `low_data`, mobile share, `worst_step`; plus `currency` and pooled `benchmark_cvr_pct` |
| `get_funnel(ad_id, breakdown?)` | funnel steps (+ by device or ad) |
| `list_sessions(ad_id, reached?, not_reached?, device?, goal_reached?, limit)` | session rows (ad name from `meta_ads`) |
| `get_session_timeline(session_id)` | Turkish timeline text + signals (rage, error, size chart, exit time) |
| `get_snapshot(session_id, t_ms)` | (P2) not available yet |
| `compare_cohorts(rule)` | rate_ad/n_ad vs rate_cmp/n_cmp (other ads, same device), p_value, passed |
| `query(spec)` | POST /api/query result |
| `draft_action(ad_id, finding)` | persists a pending finding, returns it |

`worst_step` = the funnel step (after the first) where the ad's step rate trails the **other** ads' rate most (leave-one-out; all ads when the others have < 30 sessions).

## Investigation loop (`investigate(site, ad_id=None)`)
1. **Pick ad**: only ads with `loss_status = "ok"`, highest `lost_money` first (> 0). An explicitly given ad that is not `ok` is explained, not investigated. **Pick step & device**: `worst_step`; device = the device with the largest gap at that step.
2. **Sample**: 12 sessions of that ad+device that reached the previous step but not the worst step; prefer `has_recording`. Also 6 sessions of other ads that passed the step (contrast).
3. **Read**: timelines of all 18 (text, compact).
4. **Hypothesise** (LLM, structured output): 1–3 hypotheses `{reason_tr, rule}`; `rule` follows metrics.md §Rules and may only reference event types that exist for the site. Invalid rules are dropped by code.
   Basit mod: candidate rules = event types / flags (rage_click, js_error, page_prefix) of the dropped sessions ranked by `lift = share_in_dropped / share_in_contrast`; top 3 per round.
5. **Verify** each with `compare_cohorts`. Pass = p<0.05, n≥30 both sides, direction correct. None pass → one more round (max 2). Still none → "Yeterli kanıt bulamadım" with the numbers, no finding.
6. **Write** (LLM, structured): `{title, detail, action}` in plain Turkish from ONLY the verified numbers; code re-checks that every number in the text is a verified number (else the template). Finding `lost_per_day` per metrics.md §Rules, from the ad's `lost_per_day` of `compute_losses`. Evidence = up to 6 matching sessions with t_ms of the condition event.
7. **Persist** via `draft_action` (status pending). Approved/rejected findings of that ad are passed as context next time; an equivalent pending/approved finding is shown instead of a duplicate.

## No data
When no ad has `loss_status = "ok"` (no Meta account selected, no spend, fewer than 30 sessions, nothing to compare with) the agent never errors. Investigation, chat and `GET /api/agent/status` (`ready: false`, `reason`) say: **"İnceleme için en az 30 oturumu ve harcaması olan bir reklam gerekiyor."** The panel shows the same sentence as its empty state, with links to Kampanyalar and Ayarlar > Meta bağlantısı.

## Chat (`POST /api/agent/chat`, SSE)
- System prompt: role (analyst for Meta ad post-click behaviour), the page context (page, date range, ad filter), hard rules (never invent numbers, cite sessions by id, answer in Turkish, ≤6 sentences, end with one recommended next action, money in the ad account's currency).
- Tool loop max 6 calls; emit `step` per tool with a Turkish label. "why/incele/neden" about an ad → run `investigate` and stream its steps and the resulting `finding`.
- Basit mod intents: "para kaybettiren/kaybettiriyor" → top ads by `lost_money`; "neden/incele/neden satmıyor" + ad mention or current ad filter → investigate; otherwise → short summary of the period + top pending finding.
- Persist thread + messages. Thread title = first question (≤60 chars).
