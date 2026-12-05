// Types for every response in contracts/api.md. Keep in sync with the contract.

export type Device = "mobile" | "tablet" | "desktop";

export interface Site {
  id: string;
  name: string;
  domain: string;
  is_sample: boolean;
  meta_connected: boolean;
  first_event_at: string | null;
}

export interface SetupChecklistItem {
  key: "snippet" | "meta" | "goal" | "url_params" | string;
  label: string;
  done: boolean;
}
export interface SetupInfo {
  snippet: string;
  first_event_at: string | null;
  meta_connected: boolean;
  checklist: SetupChecklistItem[];
}

export interface Delta {
  value: number;
  prev: number;
  delta_pct: number | null;
}
export interface GoalCard extends Delta {
  id: number;
  name: string;
}
export interface SeriesPoint {
  date: string;
  sessions: number;
  goal_sessions: number;
  spend: number;
  prev_goal_sessions?: number;
  prev_sessions?: number;
}
export interface AdSummary {
  spend: number;
  cost_per_goal: number | null;
  lost_money: number;
  lost_per_day: number;
}
export interface Overview {
  period: { from: string; to: string; days: number };
  goal: { id: number; name: string };
  goals: GoalCard[];
  cards: {
    visitors: Delta;
    sessions: Delta;
    goal_sessions: Delta;
    cvr: Delta;
  };
  series: SeriesPoint[];
  ad_summary: AdSummary;
  top_findings: Finding[];
  ads: AdRow[];
}

export interface WorstStep {
  key: string;
  name: string;
  rate: number;
  benchmark_rate: number;
}
export interface AdRow {
  ad_id: string;
  name: string;
  campaign_name: string;
  status: string;
  image_url: string | null;
  spend: number;
  impressions: number;
  link_clicks: number;
  sessions: number;
  goal_sessions: number;
  cvr: number;
  cost_per_session: number;
  cost_per_goal: number | null;
  landing_loss_rate: number;
  lost_money: number;
  lost_per_day: number;
  worst_step: WorstStep | null;
  mobile_share: number;
  low_data: boolean;
  finding_id: number | null;
}
export interface AdsResponse {
  benchmark_cvr: number;
  rows: AdRow[];
}
export interface AdDaily {
  date: string;
  spend: number;
  sessions: number;
  goal_sessions: number;
}
export interface AdDetail extends AdRow {
  daily: AdDaily[];
  funnel: Funnel;
  findings: Finding[];
}
export interface LinkCheck {
  url_tags: string;
  missing: { ad_id: string; name: string; status: string; reason: string }[];
  ok_count: number;
}

export interface FunnelStep {
  key: string;
  name: string;
  count: number;
  rate_prev: number;
  rate_first: number;
}
export interface Funnel {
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
  ad_name: string | null;
  source: string;
  landing_path: string;
  furthest_step: string;
  goal_reached: boolean;
  has_rage_click: boolean;
  has_error: boolean;
  has_recording: boolean;
}
export interface SessionsResponse {
  total: number;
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
  timeline_text: string;
}
export interface Recording {
  events: unknown[];
}

export type CompareMetric = "conversion" | "visitors" | "events";
export interface CompareKey {
  key: string;
  label: string;
}
export interface CompareCell {
  row: string;
  col: string;
  goal_sessions: number;
  sessions: number;
  rate: number;
  low_data: boolean;
}
export interface CompareTotal {
  key?: string;
  goal_sessions: number;
  sessions: number;
  rate: number;
}
export interface Compare {
  rows: CompareKey[];
  cols: CompareKey[];
  cells: CompareCell[];
  row_totals: (CompareTotal & { key: string })[];
  col_totals: (CompareTotal & { key: string })[];
  total: CompareTotal;
}

export interface HeatmapPage {
  path: string;
  views: number;
}
export interface HeatmapClicks {
  snapshot_url: string;
  width: number;
  height: number;
  points: { x: number; y: number; v: number }[];
  max: number;
  total?: number;
  elements?: { selector: string; text: string; clicks: number; rage: number; x: number; y: number }[];
}
export interface HeatmapScroll {
  bands: { from_pct: number; to_pct: number; reach: number }[];
  views?: number;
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
  breakdown: "ad" | "device" | "path" | "source" | null;
  granularity: "total" | "day";
  filters?: { field: string; op: "eq" | string; value: string }[];
}
export interface QueryResult {
  columns: string[];
  rows: (string | number | null)[][];
  total: number;
}
export interface SavedReport {
  id: number;
  name: string;
  spec: QuerySpec;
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
}
export type GoalInput = Omit<Goal, "id">;

export interface FindingEvidence {
  session_id: string;
  t_ms: number;
  note: string;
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
export interface AgentMessage {
  role: "user" | "assistant" | string;
  content: string;
  findings?: Finding[];
  [k: string]: unknown;
}
export interface AgentChatRequest {
  site: string;
  thread_id: string | number | null;
  message: string;
  context?: { page?: string; from?: string; to?: string; ad_id?: string | null };
}
export type AgentSseEvent =
  | { event: "thread"; data: { thread_id: string | number } }
  | { event: "step"; data: { tool: string; label: string } }
  | { event: "text"; data: { delta: string } }
  | { event: "finding"; data: Finding }
  | { event: "done"; data: Record<string, never> };

export interface MetaConnectRequest {
  site: string;
  account_id: string;
  token: string;
}
