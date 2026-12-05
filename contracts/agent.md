# Investigation agent — design (binding for api/app/agent/)

Principle: **the model proposes, code verifies.** The LLM never produces a number shown to the user; every rate, count, p-value and dollar amount comes from the query layer. A hypothesis that fails the cohort test is never shown as a finding.

## Model
- OpenAI-compatible client (`openai` SDK, `base_url=LLM_BASE_URL`, `api_key=LLM_API_KEY`, `model=LLM_MODEL`, default `meta/muse-glimmer-30b` via OpenRouter (`https://openrouter.ai/api/v1`)). Uses: tool calling (chat), structured JSON output (hypotheses, finding text), optional vision (snapshot of the critical moment) when `LLM_VISION_MODEL` is set.
- If the LLM call fails or no key is configured, the agent still works in **heuristic mode** (below) and labels itself so in the SSE `step` events. The demo must never break because of the model.

## Tools (Python functions over the query layer; same functions exposed to the LLM as JSON-schema tools)
| tool | returns |
|---|---|
| `get_ad_metrics(ad_id?, from?, to?)` | AdRow(s) incl. lost_money, worst_step |
| `get_funnel(ad_id, breakdown?)` | funnel steps (+ by device) |
| `list_sessions(ad_id, reached?, not_reached?, device?, goal_reached?, limit)` | session rows |
| `get_session_timeline(session_id)` | Turkish timeline text + signals (rage, error, size chart, exit time) |
| `get_snapshot(session_id, t_ms)` | (P2) PNG of that moment, for vision |
| `compare_cohorts(rule)` | rate_ad/n_ad vs rate_cmp/n_cmp (other ads, same device), p_value, passed |
| `query(spec)` | POST /api/query result |
| `draft_action(ad_id, finding)` | persists a pending finding, returns it |

## Investigation loop (`investigate(site, ad_id=None)`)
1. **Pick ad**: highest `lost_money` (or given). **Pick step & device**: `worst_step`; device = the device with the largest gap at that step (from funnel breakdown).
2. **Sample**: 12 sessions of that ad+device that reached the previous step but not the worst step; prefer `has_recording`. Also 6 sessions of other ads that passed the step (contrast).
3. **Read**: timelines of all 18 (text, compact). Optional snapshot at the last key moment of 2 dropped sessions.
4. **Hypothesise** (LLM, structured output): 1–3 hypotheses, each `{reason_tr, rule}` where `rule` follows the grammar in metrics.md §Rules and may only reference event types that exist in `/api/events` for the site. Invalid rules are dropped by code.
   Heuristic mode: candidate rules = for each event type / flag (rage_click, js_error, page_prefix) present in dropped sessions, `lift = share_in_dropped / share_in_contrast`; top 3 by lift become `{after_event: E} → not_event: <worst step event>` style rules.
5. **Verify** each with `compare_cohorts`. Pass = p<0.05, n≥30 both sides, direction correct. If none pass → one more LLM round with the failed results as feedback (max 2 rounds). Still none → answer "Yeterli kanıt bulamadım" with the numbers, no finding.
6. **Write** (LLM, structured): `{title, detail, action}` in plain Turkish, given ONLY the verified numbers as variables; code re-checks that every number in the text appears in the variable set (else falls back to a template). `lost_per_day` per metrics.md. Evidence = up to 6 matching sessions with t_ms of the condition event.
7. **Persist** via `draft_action` (status pending). Human approves/rejects in the panel; approved/rejected findings for that ad are passed as context on the next investigation.

## Chat (`POST /api/agent/chat`, SSE)
- System prompt: role (analyst for Meta ad post-click behaviour), the page context (page, date range, ad filter), hard rules (never invent numbers, cite sessions by id, answer in Turkish, ≤6 sentences, end with one recommended next action).
- Tool loop max 6 calls; emit `step` per tool with a Turkish label ("Reklam metrikleri okunuyor", "12 oturum izleniyor", "Hipotez sınanıyor: mobil + beden tablosu"). If the user asks "why/incele/neden" about an ad → run `investigate` and stream its steps and the resulting `finding`.
- Heuristic mode intents (no LLM): "para kaybettiren/kaybettiriyor" → top ads by lost_money; "neden/incele/neden satmıyor" + ad mention or current ad filter → investigate; otherwise → short summary of overview + top finding.
- Persist thread + messages. Thread title = first question (≤60 chars).
