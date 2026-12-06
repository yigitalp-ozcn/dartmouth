// Types for every response in contracts/api.md. Keep in sync with the contract.

export type Device = "mobile" | "tablet" | "desktop";

export interface Site {
  id: string;
  name: string;
  domain: string;
  extra_domains: string[];
  automatic_domains?: string[];
  timezone: string;
  is_sample: boolean;
  first_event_at: string | null;
  rejected_count: number;
  rejected_host_mismatch?: number;
  rejected_foreign_id?: number;
  rate_limited_count?: number;
  rejected_last_at: string | null;
  consent_mode: ConsentMode;
  consent_mode_changed_at: string | null;
  retention_days: number;
  recording_retention_days: number;
  /** onboarding (api.md, "Onboarding") */
  url?: string | null;
  profile?: SiteProfile | null;
  install_method?: InstallMethod | null;
}
export type InstallMethod = "script" | "gtm" | "shopify" | "wordpress";
export interface SiteProfile {
  name: string | null;
  purpose: string;
  purpose_edited?: boolean;
  category: "ecommerce" | "lead_gen" | "content" | "saas" | "other";
  category_label: string;
  audience: string | null;
  suggested_goal: string;
  suggested_goal_label: string;
  key_pages: { path: string; title: string }[];
  platforms: ("shopify" | "wordpress" | "gtm")[];
  platform_labels: string[];
  tracker_installed: boolean;
  lang: string | null;
  pages_read: number;
  source: "model" | "rules";
  crawled_at: string;
  error: string | null;
}

/** contracts/metrics.md, "Consent mode" / "Retention" / "Visitor data request" */
export type ConsentMode = "persistent" | "ask_first" | "daily";
export interface PrivacyInfo { consent_mode: ConsentMode; consent_mode_changed_at: string | null }
export interface RetentionPreview { sessions: number; events: number; recordings: number; visitors: number }
export interface DeletedCounts { sessions: number; events: number; recordings: number }
export interface PrivacyLogRow extends DeletedCounts { at: string; action: "visitor_delete" | "retention" }

export interface SetupChecklistItem {
  key: "snippet" | "goal" | "meta" | "url_params";
  label: string;
  done: boolean;
}
export interface SetupInfo {
  snippet: string;
  first_event_at: string | null;
  first_event?: { type: string; path: string | null; ts: string } | null;
  checklist: SetupChecklistItem[];
}

export interface Delta {
  value: number;
  prev: number;
  delta_pct: number | null;
  /** rates only: point difference (0-1), null without a previous base */
  delta_pp?: number | null;
}
export interface GoalCard extends Delta {
  id: number;
  name: string;
  sessions: number;
  low_data: boolean;
}
export interface SeriesPoint {
  date: string;
  sessions: number;
  goal_sessions: number;
  prev_sessions: number;
  prev_goal_sessions: number;
  partial: boolean;
}

export type CampaignDimension = "source" | "utm_campaign" | "ad_id";
export interface CampaignRow {
  key: string | null;
  visitors: number;
  sessions: number;
  goal_sessions: number;
  cvr: number;
  low_data: boolean;
}

export interface Overview {
  period: { from: string; to: string; days: number; partial_today: boolean; as_of: string };
  privacy: PrivacyInfo;
  goal: { id: number; name: string } | null;
  goals: GoalCard[];
  cards: {
    visitors: Delta;
    sessions: Delta;
    goal_sessions: Delta;
    cvr: Delta;
  };
  series: SeriesPoint[];
  sources: CampaignRow[];
  campaigns: CampaignRow[];
  timezone: string;
  low_data: boolean;
  recording_rate: number | null;
  recorded_sessions?: number;
}

export interface FunnelStep {
  key: string;
  name: string;
  count: number;
  prev_count: number;
  rate_prev: number;
  rate_first: number;
  low_data: boolean;
}
export interface Funnel {
  low_data: boolean;
  steps: FunnelStep[];
  breakdown?: { key: string; label: string; steps: FunnelStep[] }[];
}

export interface SessionRow {
  id: string;
  started_at: string;
  duration_s: number;
  page_count: number;
  device: Device;
  browser: string;
  os: string;
  ad_id: string | null;
  utm_source: string | null;
  utm_campaign: string | null;
  source: string;
  landing_path: string;
  furthest_step: string;
  goal_reached: boolean;
  has_rage_click: boolean;
  has_error: boolean;
  has_recording: boolean;
  recording: "ok" | "missing" | "expired";
  /** Frustration score 0-100 (metrics.md, "Frustration score"); null until the closed session is scored */
  frustration_score?: number | null;
  frustration_signals?: Partial<Record<FrustrationSignal, { count: number; points: number }>> | null;
  /** Visitor quality 0-1 (metrics.md, "Visitor quality score"); null until the session is 60 s old and scored */
  quality_score?: number | null;
  /** 0 = Basit mod, else the model version */
  quality_model_version?: number | null;
  quality_qualified?: boolean | null;
  quality_reasons?: QualityReason[];
}
export interface QualityReason { feature: string; label: string; direction: "+" | "−"; value: number | null }
export interface SessionQuality {
  score: number; mode: "simple" | "learned"; model_version: number; qualified: boolean; reasons: QualityReason[];
}
export interface QualityCalibrationBin { bin: number; lo: number; hi: number; sessions: number; predicted: number | null; observed: number | null }
export interface QualityMetrics { auc: number | null; pr_auc: number | null; brier: number; base_rate: number | null; calibration?: QualityCalibrationBin[] }
export interface QualityModelRow {
  version: number; created_at: string; kind: "logistic" | "boosting" | null;
  train_sessions: number; train_goals: number; test_sessions: number; test_goals: number;
  data_from: string | null; test_from: string | null; data_to: string | null;
  metrics: QualityMetrics | Record<string, never>; candidates: Partial<Record<"logistic" | "boosting", QualityMetrics>>;
  active_metrics: (QualityMetrics & { version: number }) | null;
  importances: { feature: string; label: string; importance: number }[];
  active: boolean; decision: "accepted" | "rejected"; reason: string; is_sample: boolean;
}
export interface QualityProgress {
  sessions: number; goals: number; min_sessions: number; min_goals: number;
  missing_sessions: number; missing_goals: number; eligible: boolean;
}
export interface QualityModelInfo {
  mode: "simple" | "learned"; qualified_min: number; qualified_mins: { simple: number; learned: number };
  active: QualityModelRow | null; history: QualityModelRow[]; progress: QualityProgress;
  features: { key: string; label: string; group: "behaviour" | "context"; definition: string }[];
  simple_rules: { key: string; label: string; points: number }[]; simple_base: number; is_sample: boolean;
}
export interface QualityRetrain { result: "accepted" | "rejected" | "not_eligible"; model: QualityModelRow | null; progress: QualityProgress }
export type FrustrationSignal = "rage_click" | "dead_click" | "js_error" | "api_error" | "slow_load" | "button_retry"
  | "field_retry" | "page_loop" | "quick_skim" | "low_activity";
export type ImpactCondition =
  | { has_signal: FrustrationSignal } | { has_event: string } | { page_prefix: string }
  | { clicked: { selector: string; path?: string } } | { dropped_before_step: string } | { error_group: string };
export interface ImpactSide { sessions: number; goal_sessions: number; rate: number | null; low_data: boolean }
export interface Impact {
  condition: ImpactCondition;
  goal: { id: number; name: string } | null;
  matched: ImpactSide;
  others: ImpactSide;
  p_value: number | null;
  significant: boolean;
  direction: "worse" | "better" | "same";
  loss: { ad_id: string; ad_name: string | null; currency: string | null; share: number; lost_money: number; lost_per_day: number } | null;
  reason: "low_data" | "not_significant" | "better" | "no_ad" | "no_loss" | null;
}
export interface SessionsResponse {
  total: number;
  recording_rate: number | null;
  recorded_sessions?: number;
  rows: SessionRow[];
}
export interface SessionEvent {
  ts: string;
  t_ms: number;
  type: string;
  path: string | null;
  selector: string | null;
  text: string | null;
  x: number | null;
  y: number | null;
  props: Record<string, unknown> | null;
}
export interface SessionDetail extends SessionRow {
  events: SessionEvent[];
  timeline_events?: SessionEvent[];
  timeline_text: string;
  frustration?: { score: number | null; signals: { kind: FrustrationSignal; count: number; points: number }[] };
  /** player markers (metrics.md, "Session moments") */
  moments?: SessionMoment[];
  quality?: SessionQuality | null;
}
export type MomentKind = "frustration" | "error" | "goal" | "cart" | "page";
export interface SessionMoment { t_ms: number; kind: MomentKind; type: string; label: string }
export interface SessionSummaryText { text: string; source: "model" | "corrected" | "template"; created_at: string }

export interface ErrorGroup {
  id: string; kind: "js" | "api";
  message: string | null; file: string | null; line: number | null;
  method: string | null; path: string | null; status: number | null;
  events: number; sessions: number; share: number | null;
  first_seen: string; last_seen: string;
  ads: { ad_id: string; name: string | null; sessions: number }[];
  devices: Record<string, number>; browsers: Record<string, number>;
  sample_sessions: string[];
  condition: { error_group: string };
}
export interface ErrorsResponse { total_sessions: number; error_sessions: number; low_data: boolean; groups: ErrorGroup[] }

export interface AlertItem { id: number; kind: string; key: string; data: Record<string, unknown>; created_at: string; read_at: string | null }
export interface AlertsResponse { unread: number; alerts: AlertItem[] }

export interface CompareSideMetrics {
  views: number; visible: number; visible_rate: number | null; clicked: number; click_rate: number | null;
  clickers: number; goal_clickers: number | null; goal_rate: number | null;
  low_data: { visible: boolean; click: boolean; goal: boolean };
}
export interface HeatmapCompareCohort { key: string; label: string | null; views: number; low_data: boolean; points: { x: number; y: number; v: number }[]; max: number; total: number }
export interface HeatmapCompare {
  path: string; device: "mobile" | "desktop"; width: number; height: number; snapshot_url: string | null;
  a: HeatmapCompareCohort; b: HeatmapCompareCohort;
  elements: { key: string; selector: string; text: string; y_pct: number | null; band: number; x: number | null; y: number | null;
    a: CompareSideMetrics; b: CompareSideMetrics; p: { visible: number | null; click: number | null; goal: number | null };
    differs: ("visible" | "click" | "goal")[]; significant: boolean }[];
  goal: { id: number; name: string } | null;
}
export interface Recording {
  events: unknown[];
}

export type CompareMetric = "conversion" | "visitors" | "events" | "reach" | "frustration";
export type Attribution = "last" | "first";
export interface CompareKey<K> {
  key: K;
  label: string;
}
export interface CompareCell<K> {
  visitors?: number;
  events?: number;
  row: K;
  col: K;
  goal_sessions: number;
  sessions: number;
  rate: number;
  low_data: boolean;
  value?: number;
  /** rate metrics: x / n behind the rate; null for visitors / events */
  numerator?: number | null;
  denominator?: number | null;
  /** pattern test (metrics.md, "Comparison pattern") */
  flag?: "below" | null;
}
export interface CompareTotal {
  goal_sessions: number;
  sessions: number;
  rate: number;
  low_data?: boolean;
  visitors?: number;
  events?: number;
  value?: number;
  numerator?: number | null;
  denominator?: number | null;
}
export interface Compare<K extends string | null = string> {
  rows: CompareKey<K>[];
  cols: CompareKey<K>[];
  cells: CompareCell<K>[];
  row_totals: (CompareTotal & { key: K })[];
  col_totals: (CompareTotal & { key: K })[];
  total: CompareTotal;
  metric?: CompareMetric;
  attribution?: Attribution;
}

export interface HeatmapPage {
  path: string;
  views: number;
  clicks_mobile: number;
  clicks_desktop: number;
}
export interface HeatmapClicks {
  snapshot_url: string;
  width: number;
  height: number;
  points: { x: number; y: number; v: number }[];
  max: number;
  device?: "mobile" | "desktop";
  views?: number;
  low_data?: boolean;
  total?: number;
  elements?: { key?: string; selector: string; text: string; href?: string | null; clicks: number; rage: number; x: number; y: number; significant?: boolean }[];
}
export interface HeatmapScroll {
  bands: { from_pct: number; to_pct: number; reach: number; reached: number }[];
  views?: number;
  low_data?: boolean;
  width?: number | null;
  height?: number | null;
  snapshot_url?: string;
}

export interface QuerySpec {
  site: string;
  from?: string;
  to?: string;
  event: string;
  measure: "count" | "visitors" | "sessions";
  breakdown: "ad" | "utm_campaign" | "device" | "path" | "source" | null;
  granularity: "total" | "day";
  filters?: { field: string; op: "eq" | string; value: string }[];
}
export interface QueryResult {
  columns: string[];
  /** [date, breakdown, value, sessions, low_data] */
  rows: (string | number | boolean | null)[][];
  total: number;
  sessions: number;
  low_data: boolean;
}

export interface AgentSuggestions {
  ad: { id: string; name: string } | null;
  page: string | null;
  goal: string | null;
  questions: string[];
}
export interface SavedReport {
  id: number;
  name: string;
  spec: QuerySpec | (ReportQuery & { chart?: string });
}

export interface EventCatalogItem {
  type: string;
  count: number;
  last_seen: string | null;
  is_goal: boolean;
}
export interface Goal {
  id: number;
  name: string;
  kind: string;
  match: string;
  is_primary: boolean;
  meta_action_type: string | null;
}
export type GoalInput = Omit<Goal, "id" | "meta_action_type"> & { meta_action_type?: string | null };

// ---- Meta (read-only)
export interface MetaStatus {
  connected: boolean;
  source: "oauth" | "env" | "sample" | null;
  using_dev_token: boolean;
  permissions: { permission: string; status: string }[];
  token_expires_at: string | null;
  token_warning: string | null;
  account: { id: string; name: string | null; currency: string | null; timezone_name: string | null } | null;
  last_sync_at: string | null;
  last_error: string | null;
  sync_running: boolean;
}
export interface MetaAdAccount {
  id: string;
  name: string | null;
  currency: string | null;
  timezone_name: string | null;
  account_status: number | null;
  is_selected: boolean;
}
export type LinkStatus = "ok" | "partial" | "missing";
export interface LinkCheckRow {
  ad_id: string;
  ad_name: string | null;
  campaign_name: string | null;
  effective_status: string | null;
  status: LinkStatus;
  fix: string | null;
}
export interface LinkCheck {
  rows: LinkCheckRow[];
  counts: Record<LinkStatus, number>;
}
export interface MetaMetrics {
  spend: number;
  impressions: number;
  inline_link_clicks: number;
  sessions: number;
  goal_sessions: number;
  cvr: number;
  click_to_site: number | null;
  cost_per_session: number | null;
  cost_per_goal: number | null;
  baseline_cvr: number | null;
  baseline_goals?: number | null;
  baseline_sessions?: number | null;
  expected_goals: number | null;
  lost_money: number | null;
  lost_per_day: number | null;
  loss_status: LossStatus | null;
  /** scored sessions with frustration score >= 30 / scored sessions (metrics.md, "Frustration score") */
  frustrated_sessions?: number;
  scored_sessions?: number;
  frustrated_share?: number | null;
  /** visitor quality (metrics.md, "Visitor quality score"): scored sessions, qualified ones, mean score, qualified share */
  quality_scored?: number;
  qualified_sessions?: number;
  avg_quality?: number | null;
  qualified_share?: number | null;
  /** ad set / campaign / totals rows only */
  loss_partial?: boolean | null;
  /** matched sessions below 30; independent of loss_status */
  low_data: boolean;
  /** only with compare=previous */
  prev?: MetaPrev;
}
export interface MetaPrev {
  spend: number;
  sessions: number;
  goal_sessions: number;
  cvr: number;
  lost_money: number | null;
}
export type LossStatus = "ok" | "low_data" | "no_baseline" | "no_spend";
export interface MetaAdRow extends MetaMetrics {
  id: string;
  name: string | null;
  status: string | null;
  thumbnail_url: string | null;
  link_status: LinkStatus;
}
export interface MetaAdsetRow extends MetaMetrics {
  id: string | null;
  name: string | null;
  status: string | null;
  ads: MetaAdRow[];
}
export interface MetaCampaignRow extends MetaMetrics {
  id: string | null;
  name: string | null;
  status: string | null;
  adsets: MetaAdsetRow[];
}
export interface MetaCampaigns {
  connected: boolean;
  currency: string | null;
  timezone_name: string | null;
  cost_available: boolean;
  days: number;
  partial_today: boolean;
  totals: MetaMetrics | null;
  top_loss_ad: { id: string; name: string | null; lost_money: number } | null;
  campaigns: MetaCampaignRow[];
  weak: { campaign_name: string; campaign_id: string; sessions: number; goal_sessions: number; cvr: number; low_data: boolean }[];
  unmatched: { ad_id: string; sessions: number; goal_sessions: number; cvr: number; low_data: boolean }[];
}
export type AuditStatus = "consistent" | "over" | "under" | "insufficient" | "no_mapping";
export interface MetaMeasurementRow {
  ad_id: string;
  ad_name: string | null;
  campaign_name: string | null;
  meta_count: number | null;
  our_goal_sessions: number | null;
  diff: number | null;
  ratio: number | null;
  status: AuditStatus | null;
}
export interface MetaMeasurement {
  available: boolean;
  goal: { id: number; name: string; meta_action_type: string | null } | null;
  rows: MetaMeasurementRow[];
  counts: Record<AuditStatus, number>;
}
export interface MetaActionType {
  action_type: string;
  days: number;
}
export interface AuthStatus {
  required: boolean;
  authenticated: boolean;
  /** The signed-in account; null for the admin (panel password) and open development mode. */
  user: { id: number; email: string; name: string } | null;
  /** Admin or open development mode: sees every site. */
  admin: boolean;
}

// ---------- investigation agent (contracts/agent.md) ----------
export interface FindingEvidence {
  session_id: string;
  t_ms: number;
  note: string;
  /** the session no longer exists (retention or a visitor deletion) */
  deleted?: boolean;
}
export interface Finding {
  id: number;
  ad_id: string | null;
  ad_name: string | null;
  created_at: string;
  title: string;
  detail: string;
  step_key: string | null;
  device: Device | null;
  rule: Record<string, unknown>;
  rate_ad: number;
  n_ad: number;
  rate_cmp: number;
  n_cmp: number;
  p_value: number;
  /** Share of the ad's lost_per_day from compute_losses (same number family as Kampanyalar). */
  lost_per_day: number;
  evidence: FindingEvidence[];
  action: string;
  status: "pending" | "approved" | "rejected" | string;
  origin: string;
}
export interface AgentThread {
  id: string | number;
  title: string;
  created_at: string;
}
/** mode "off" = no LLM_API_KEY (the agent needs a model). ready = at least one ad with loss_status "ok". */
export interface AgentStatus {
  llm: boolean;
  model: string;
  mode: "llm" | "off";
  redaction?: boolean;
  ready?: boolean;
  reason?: string | null;
  reason_code?: "not_connected" | "account_not_selected" | "no_data" | "insufficient_data" | null;
}
export type AgentSseEvent =
  | { event: "thread"; data: { thread_id: string | number } }
  | { event: "step"; data: { tool: string; label: string } }
  | { event: "text"; data: { delta: string } }
  | { event: "finding"; data: Finding }
  | { event: "done"; data: Record<string, unknown> };

/** GET /api/summary (api.md, "Summary card") */
export interface SummarySentence {
  kind: "top_loss" | "measurement" | "funnel_drop" | "trend";
  lead: string;
  text: string;
  numbers: Record<string, number | string>;
  link: string | null;
  link_label: string;
}
export interface SummaryAction {
  kind: "watch_sessions" | "review_finding" | "investigate" | "fix_measurement";
  title: string;
  detail: string;
  link: string | null;
  requires_agent: boolean;
  ad_id?: string;
  finding_id?: number;
}
export interface Summary { sentences: SummarySentence[]; empty: string | null; actions: SummaryAction[]; currency: string | null; as_of: string }

/** POST /api/query v2 (api.md, "Report query v2") */
export type ReportMeasure = "events" | "visitors" | "sessions" | "goal_sessions" | "cvr" | "events_per_session" | "sum_prop" | "avg_prop";
export type ReportField = "ad" | "adset" | "campaign" | "utm_source" | "utm_medium" | "utm_campaign" | "source" | "device"
  | "browser" | "os" | "path" | "landing_path" | "type" | "in_app_browser";
export interface ReportFilter { field: ReportField; op: "eq" | "neq" | "in" | "contains"; value: string | string[] }
export interface ReportQuery {
  site: string; from?: string; to?: string; version: 2; event: string | null; measures: ReportMeasure[]; prop: string | null;
  breakdown: ReportField[]; granularity: "total" | "day" | "week"; compare: "none" | "previous"; top: number; filters: ReportFilter[];
}
export interface ReportRow {
  date: string | null; keys: (string | null)[]; labels: string[]; other: boolean;
  values: Partial<Record<ReportMeasure, number | null>>; sessions: number; low_data: boolean; goal_sessions?: number;
  prev?: Partial<Record<ReportMeasure, number | null>>; change?: Partial<Record<ReportMeasure, number | null>>;
}
export interface ReportResult {
  version: 2;
  columns: { key: string; label: string; kind: "date" | "dimension" | "count" | "rate" | "ratio" | "sum" }[];
  rows: ReportRow[];
  totals: Partial<Record<ReportMeasure, number | null>>; sessions: number; low_data: boolean; goal_sessions?: number;
  prev_totals?: Partial<Record<ReportMeasure, number | null>>; total_change?: Partial<Record<ReportMeasure, number | null>>;
  meta: { from: string; to: string; days: number; timezone: string; sessions: number; elapsed_ms: number; is_sample: boolean;
    excluded: { bot: number; test: number; no_page_view: number }; partial_today: boolean;
    previous: { from: string; to: string; cut_at: string | null } | null; ignored_filters: { field: string; op: string }[] };
}

/** GET /api/live (metrics.md, "Live visitors") */
export interface LiveRow {
  session_id: string; device: string; source: string; ad_id: string | null; ad_name: string | null; page: string | null;
  duration_s: number; event_count: number; last_event_at: string;
  /** null before the session is 60 seconds old */
  quality_score?: number | null; qualified?: boolean | null;
}
export interface Live { count: number; from_meta: number; as_of: string; rows: LiveRow[] }

/** GET /api/journeys/channels (metrics.md, "Channel journey") */
export type JourneyLevel = "source" | "campaign" | "ad";
export interface JourneyNode {
  id: string; label: string; column: 0 | 1 | 2; visitors: number; conversions: number; rate: number | null; low_data: boolean; members?: string[];
}
export interface Journeys {
  level: JourneyLevel; goal: { id: number; name: string } | null; total_visitors: number; converted: number;
  nodes: JourneyNode[]; links: { source: string; target: string; visitors: number }[];
}

/** GET /api/paths (metrics.md, "Path exploration") */
export interface PathNode {
  path: string; sessions: number; goal_sessions: number; rate: number | null; exits: number; low_data: boolean; other: boolean; children: PathNode[];
}
export type PathStartKind = "session" | "page" | "event" | "step";
export interface Paths { root: PathNode; direction: "forward" | "backward"; steps: number; group: "exact" | "first_segment"; anchor: { kind: string; start: string | null } }

// ---------- Meta Pixel and Conversions API (Faz 4; api.md) ----------
export interface MetaPixel { id: string; name: string | null; last_fired_time: string | null; is_selected: boolean }
export interface MetaPixels { pixels: MetaPixel[]; fetched_at: string | null }
export interface CapiMapping {
  source: string; label: string; kind: "event" | "goal";
  goal: { id: number; name: string; is_primary: boolean; meta_action_type: string | null } | null;
  meta_event: string | null; send_capi: boolean; seen: number | null; conflict: boolean; expected_action_types: string[];
}
export type CapiStatus = "pending" | "sent" | "failed" | "preview" | "skipped";
export interface CapiRecent {
  event_name: string; event_id: string | null; event_time: string; status: CapiStatus; source: string;
  payload: Record<string, unknown>; response: { events_received?: number; fbtrace_id?: string } | null; last_error: string | null;
}
export interface CapiOverview {
  pixel: { id: string; name: string | null } | null; token_set: boolean; test_event_code: string | null; enabled: boolean;
  quality_event: boolean; is_sample: boolean; can_send: boolean; mappings: CapiMapping[];
  outbox: Record<CapiStatus, number>; recent: CapiRecent[];
}
export interface CapiTestResult {
  sent: boolean; preview: boolean; payload: Record<string, unknown>; events_received: number | null; fbtrace_id: string | null;
  error: string | null; test_event_code: string | null;
}
export type PixelStatusCode = "no_pixel" | "pixel_missing_pages" | "pixel_blocked_high" | "pixel_undercount" | "pixel_overcount" | "capi_failing" | "no_dedup";
export interface PixelHealthEvent {
  meta_event: string; source: string; ours: number; goal_sessions: number | null; pixel: number; pixel_ratio: number | null;
  capi: Partial<Record<CapiStatus, number>>; send_capi: boolean; is_primary: boolean; action_type: string | null; meta_reported: number | null;
}
export interface PixelSplit { key: string; sessions: number; base: number; share: number | null; low_data: boolean }
export interface PixelHealth {
  status: "ok" | PixelStatusCode; statuses: { code: PixelStatusCode; numbers: Record<string, unknown> }[];
  events: PixelHealthEvent[];
  pages_without_pixel: { path: string; page_views: number; without: number; share: number | null; sessions: number; low_data: boolean }[];
  tracked_page_views: number;
  not_loaded: { sessions: number; base: number; share: number | null; low_data: boolean; by_browser: PixelSplit[]; by_device: PixelSplit[] };
  dedup: { matched: number; base: number; rate: number | null; low_data: boolean };
  latency_s: number | null; capi_failed: { failed: number; base: number };
  dataset_quality: { available: boolean; reason: string | null; message?: string; events: { event_name: string; score: number | null }[] } | null;
  pixel: { id: string; name: string | null } | null; low_data_min: number; period: { from: string; to: string };
}
