# Investigation agent — design (binding for api/app/agent/)

A **free LangChain agent**: the model decides which tools to call, in what order, and when it has enough evidence. Principle stays **"the model proposes, code verifies"**: the guards live in the tools and around the final answer, not in a fixed pipeline. Every rate, count, p-value and money amount shown to the user comes from the query layer; a hypothesis that fails the cohort test never becomes a finding.

## Model
- `langchain-openai` `ChatOpenAI` on any OpenAI-compatible endpoint: `base_url=LLM_BASE_URL` (default OpenRouter `https://openrouter.ai/api/v1`), `api_key=LLM_API_KEY`, `model=LLM_MODEL` (default `meta/muse-glimmer-30b`); temperature 0.2, 60 s timeout, one retry. The model must support tool calling.
- **Off:** without `LLM_API_KEY` the agent is off. There is no rule-based fallback. `GET /api/agent/status` returns `mode: "off"`; chat and investigate answer "Ajan kapalı: model anahtarı (LLM_API_KEY) tanımlı değil." and end. The panel shows "Ajan kapalı", disables the question box and hides the agent bar on other pages.
- **Model failure** (network, auth, provider): "Model şu anda yanıt vermiyor; biraz sonra tekrar dene." and the stream ends normally.

## Runtime (`agent.py`)
- `langchain.agents.create_agent(model, tools, system_prompt, middleware)` with `ToolCallLimitMiddleware(run_limit=15, exit_behavior="continue")` (extra tool calls are blocked, the model must answer) and `ModelCallLimitMiddleware(run_limit=20, exit_behavior="end")`, a graph recursion limit derived from it and a 150 s wall-clock limit. Hitting a limit without an answer → "İnceleme adım sınırına ulaştı ve bir sonuca varamadı. Soruyu daraltıp tekrar dene."
- Memory: the thread's last 8 user/assistant turns (`agent_messages`).
- Streaming (`stream_mode="updates"`) is mapped to the SSE events `step` (one per tool call, Turkish label), `finding` (when `draft_action` creates one), `text` (the validated final answer) and `done`. The final answer is taken only from the `model` node; middleware messages never reach the user.

## Tools (`tools.make_tools`; site and period are bound by code, never chosen by the model)
| tool | returns |
|---|---|
| `get_overview(ad_id?, device?, source?)` | the overview cards from `app.query.overview` (value, prev, `delta_pct`, `delta_pp` for the rate, `low_data`, `partial_today`) and sessions / goal sessions per source and per ad for the period and the previous period (`app.query.campaigns`); `note` when the population is low data |
| `get_ad_metrics(ad_id?)` | ad rows from `ad_table`: spend, sessions, goal sessions, cvr, `lost_money`, `lost_per_day`, `loss_status`, `low_data`, mobile share, `worst_step`; `currency`, pooled `benchmark_cvr_pct`; `note` = the no-data sentence when no ad is `ok` |
| `get_funnel(ad_id?, device?, breakdown?)` | funnel steps with `count`, `prev_count`, rate and `low_data` (+ by `device` or `ad`) |
| `list_sessions(ad_id, reached?, not_reached?, device?, goal_reached?, limit)` | session rows (recordings first; ad name from `meta_ads`) |
| `get_session_timeline(session_id)` | Turkish timeline text + signals |
| `list_event_types()` | event types of the period with counts; rules may only use these |
| `get_findings(ad_id?)` | earlier findings with status and rule (rejected rules are not proposed again) |
| `compare_cohorts(rule)` (condition may use `has_signal`) | rate_ad/n_ad vs rate_cmp/n_cmp (other ads, same device), p_value, passed |
| `compare(rows, cols, metric, attribution?)` | the comparison matrix of `app.query.compare` (Karşılaştırma): row and column labels, per cell `rate`, `numerator`, `denominator`, `low_data`, `flag`; for "is it the ad or the site?" use `rows="ad", cols="funnel_step", metric="reach"`: reds gathered in a row point at the ad, in a column at the site's step |
| `get_paths(start, direction, ad_id?, device?, start_kind?, steps?, group?)` | the path tree of `app.query.paths` (Yollar): per node `path`, `sessions`, `goal_sessions`, `rate`, `exits`, `low_data`, at most 3 levels and 5 branches per node in the tool output; `direction=backward` is “Hedeften önce” (pages before the goal); `start` is a page path or event name, `start_kind` defaults to `page` when `start` starts with `/`, `event` when it is another name, `session` when empty |
| `get_frustration(ad_id?, device?)` | frustration of the scope (metrics.md, "Frustration score"): `scored_sessions`, `frustrated_sessions`, `frustrated_share`, `avg_score`, `low_data`, per signal the sessions that had it and their share; with an ad, the same for the sessions of the other ads (`others`, same device; the cohort test's comparison group) |
| `get_impact(condition, ad_id?, device?)` | the impact card of `app.query.impact` (`GET /api/impact`): matched vs others conversion, `p_value`, `significant`, `direction`, `loss` (null unless significant and worse; `reason` says why) |
| `summarize_sessions(session_ids?, ad_id?, goal_reached?, device?)` | 3–4 sentence summaries of at most 10 sessions (metrics.md, "Session summary": masked timeline in, number guard, cached); without ids the 10 most recent sessions of the ad / goal filter (e.g. "bu reklamdan gelen ve hedefe ulaşmayan 10 oturum") |
| `get_element_metrics(path, ad_ids, device)` | the heatmap comparison of `app.query.heatmap.heatmap_compare`: one ad vs the other traffic or two ads; per element visibility, click and goal rates with numerators, denominators, low data and the z-test |
| `get_errors(ad_id?, device?)` | error groups (metrics.md, "Error groups") with sessions, share and the impact condition |
| `get_audience_quality(ad_id?)` | visitor quality (metrics.md, "Visitor quality score"): the mode and model version, per ad the scored sessions, average quality and qualified share (with ad = that ad vs the other ads), the qualified threshold and the strongest features of the active model |
| `get_pixel_health()` | Pixel health (metrics.md, "Pixel health"): statuses, per event ours / Pixel / CAPI / Meta reported, pages without Pixel, not-loaded sessions by browser and device, dedup rate; the agent suggests, never changes a setting |
| `query(spec)` | POST /api/query result; a spec with `measures` runs report query v2 (rows with labels, values, sessions, low_data; at most 30 rows) |
| `draft_action(ad_id, rule, title?, detail?, action?)` | re-validates and re-tests the rule; writes a pending finding only if it passes; model text is kept only if every number in it is verified, otherwise the template |

Tools never raise: errors return as `{"error": …}` so the model can correct itself. Outputs are JSON, at most 7000 characters. A longer output is never cut mid-JSON: its longest lists are shortened (halved until it fits) and `"truncated": true` is added.

**Ads and money:** `tools.ad_table(filters)` is the only ad source. It reads the Meta tree (`q.meta_campaigns`, the `meta_*` tables) whose loss fields come from `app.query.insights.compute_losses`, so the agent states exactly what Kampanyalar shows. The prototype's `ads` / `ad_insights` tables no longer exist.

## System prompt (`prompts.py`, Turkish)
Role (analyst of Meta ad visitors' post-click behaviour); context (site, period, currency, current page, its filters and view, the lost-money and `loss_status` definitions); for “why did this number change” questions start with `get_overview` (or the screen's own tool) and compare with the previous period; with low data or zero sessions say so and do not guess; a method for "why does this ad not sell" (metrics and weakest step → device gap → dropped vs passing sessions → read 6–10 timelines → measurable rule with valid event names → `compare_cohorts` → `draft_action` if it passes, otherwise another hypothesis, at most 3); for money questions start with `get_ad_metrics`; hard rules: no number that a tool did not return and no own arithmetic, the no-data sentence when nothing is `ok`, cite session ids, Turkish, at most 6 sentences, end with one next action, never present a failed hypothesis as a finding.

## Number guard (final answer)
Every number in the answer must appear in a tool result of this run (plus 0–10 and the period length); such a number is verified. A number in the user's question is a **user claim**, not a fact: it is verified only if a tool also returned it. The answer may repeat a claim-only number only with its source next to it (within about 30 characters, e.g. "sorduğun %90", "dediğin 120"); a bare repetition counts as unverified. Example: "Neden %90 düştü?" while the tool says 18 → the answer must not confirm %90; "Sorduğun %90 değil; düşüş %18" passes. Otherwise one correction call ("these numbers did not come from a tool …") is made; if it still fails, the answer is replaced by the created finding's title and action, or by a safe sentence without numbers.

## Privacy: what reaches the model
Visitor data is masked before it reaches the LLM provider (`agent/redact.py`); the database, the SSE stream and the panel keep the raw values.
- Masked: every tool output (in `emit`, before the number guard collects its numbers, so a masked number can never appear in an answer), the screen context's `filters` and `view` in the system prompt, the question and the history sent to the model (the stored message stays raw), and the correction call.
- Placeholders: e-mail `[e-posta]`, Turkish / international phone `[telefon]`, TR IBAN `[iban]`, card number passing Luhn `[kart]`, TC kimlik passing its checksum `[tc]`, IPv4 `[ip]`, JWT-like token `[anahtar]`. In URL and path segments e-mails, uuids, 16+ hex and runs of 5+ digits become `:id` (`/siparis/123456` → `/siparis/:id`). Money, percentages and dates are untouched.
- Never masked: values under `ad_id`, `id`, `session_id`, `finding_id`, `evidence_sessions`, `sample_session`, `ad`, `ad_name`, `name`, `campaign_name`, `rule` (advertiser / system ids and names; session ids are random and needed for evidence links).
- A masked path the model passes back: `page_prefix` is cut to the prefix before the first placeholder; `get_paths(start=…)` with a placeholder returns an error that points to the prefix and `group="first_segment"`.
- `GET /api/agent/status` carries `redaction: true`.

## No data
When no ad has `loss_status = "ok"`, `get_ad_metrics` carries **"İnceleme için en az 30 oturumu ve harcaması olan bir reklam gerekiyor."**, the prompt tells the model to say exactly that, and `GET /api/agent/status` returns `ready: false` with that `reason`; the panel shows it as its empty state.

## Screen context
The panel sends what the user is looking at, never what the screen shows: `context` = `{page, from, to, filters, view}` (schema in api.md). It carries filters and a screen description only, **no numbers**; a numeric value anywhere except `filters.goal` (a goal id) is rejected with 422. The agent always fetches numbers again with its tools.
- Site and period are bound by code from the request (`site`, `context.from`/`to`); the model cannot change them.
- `filters` (`ad_id`, `device`, `source`, `browser`, `utm_campaign`, `goal`, `missing`) become the tools' **default filters**: a tool argument left out takes the context value; the model may pass another value, or `""` to drop that filter. `goal` selects the goal every tool counts.
- `view` describes the screen (`compare`: `rows`, `cols`, `metric`; `funnel`: `step`; `paths` (the Yollar tab of Huni, `/funnel?tab=paths`): `start_kind`, `start`, `direction`; `sessions`: `session_id`; `reports`: `report_spec`) and goes into the system prompt as text.
- Without context (“bağlamsız sor”) the agent uses the default period and no filters.

**Low data.** When the population in context (or the one a tool returns) has `low_data` or zero sessions, the agent says so plainly (“Bu seçimde yalnızca N oturum var; güvenilir bir neden söyleyemem.”) and does not guess a cause. `get_overview` marks such a result with `note`. The number guard still applies, so a made-up number is never shown.

## Chat and investigate
- `POST /api/agent/chat`: persisted thread (title = first question, ≤ 60 chars) and messages.
- `POST /api/agent/investigate`: the same agent with a fixed instruction ("“{ad}” reklamını incele: neden satmadığını bul ve kanıtla.").
