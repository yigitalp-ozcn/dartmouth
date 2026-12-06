"use client";
import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from "@tanstack/react-query";
import { request, useSites, apiUrl, ApiError } from "./client";
import { useFilters } from "./filters";
import type { CapiOverview, CapiTestResult, MetaPixels, PixelHealth, QualityModelInfo, QualityRetrain } from "./types";
import type { Impact, ImpactCondition, ErrorsResponse, AlertsResponse, SessionSummaryText, HeatmapCompare,
  Summary, Attribution, ReportQuery, ReportResult, Live, Journeys, JourneyLevel, Paths, PathStartKind,
  CampaignDimension, CampaignRow, Compare, CompareMetric, EventCatalogItem, Funnel, Goal, GoalInput,
  HeatmapClicks, HeatmapPage, HeatmapScroll, Overview, QueryResult, QuerySpec, Recording, SavedReport,
  SessionDetail, SessionsResponse, SetupInfo, Site, ConsentMode, RetentionPreview, DeletedCounts, PrivacyLogRow,
  AgentStatus, AgentSuggestions, AgentThread, Finding,
  AuthStatus, LinkCheck, MetaActionType, MetaAdAccount, MetaCampaigns, MetaMeasurement, MetaStatus,
  SiteProfile, InstallMethod,
} from "./types";

export { useSites, apiUrl, ApiError, request };

type Extra = Record<string, string | number | boolean | null | undefined>;

function withExtra(p: URLSearchParams, extra?: Extra) {
  if (extra) for (const [k, v] of Object.entries(extra)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  return p;
}

/** Generic filtered GET: common params (site/from/to/ad_id/device/goal) + extra. */
function useFiltered<T>(
  key: string,
  path: string,
  extra?: Extra,
  opts?: { enabled?: boolean; omit?: ("ad_id" | "device" | "goal")[] },
  qopts?: Partial<UseQueryOptions<T>>,
) {
  const f = useFilters();
  const p = f.params();
  for (const o of opts?.omit ?? []) p.delete(o);
  withExtra(p, extra);
  const qs = p.toString();
  return useQuery<T>({
    queryKey: [key, qs],
    queryFn: () => request<T>(path, { params: p }),
    enabled: f.ready && (opts?.enabled ?? true),
    ...qopts,
  });
}

/** Image/PNG url for the heatmap snapshot etc. (relative -> absolute). */
export const absUrl = (u: string | null | undefined) => u ?? "";

// ---- Sites & setup
/** The four wizard steps, all tracked on the server (design.md, "Setup"). */
export function useSetup(siteId?: string) {
  const f = useFilters();
  const id = siteId ?? f.site;
  return useQuery({ queryKey: ["setup", id], queryFn: () => request<SetupInfo>(`/api/sites/${id}/setup`), enabled: !!id, refetchInterval: 15_000 });
}
/** Record a setup step done on the server: the URL template was copied, or the Meta step skipped. */
export async function markSetup(site: string, key: "url_params" | "meta_skipped", qc?: ReturnType<typeof useQueryClient>) {
  try { await request<void>(`/api/sites/${site}/setup/${key}`, { method: "POST" }); } catch { /* best effort */ }
  qc?.invalidateQueries({ queryKey: ["setup", site] });
}
export function useUpdateSite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...b }: {
      id: string; extra_domains?: string[]; timezone?: string; consent_mode?: ConsentMode;
      retention_days?: number; recording_retention_days?: number; confirm_delete?: boolean;
    }) => request<Site & { deleted?: DeletedCounts & { visitors: number } }>(`/api/sites/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries(),
  });
}
// ---- Privacy (api.md, "Privacy")
export function useRetentionPreview(site: string, retention_days: number, recording_retention_days: number, enabled: boolean) {
  return useQuery({
    queryKey: ["retention-preview", site, retention_days, recording_retention_days],
    queryFn: () => request<RetentionPreview>("/api/privacy/retention/preview",
      { params: { site, retention_days: String(retention_days), recording_retention_days: String(recording_retention_days) } }),
    enabled: !!site && enabled,
  });
}
export function usePrivacyLog(site: string) {
  return useQuery({ queryKey: ["privacy-log", site], queryFn: () => request<PrivacyLogRow[]>("/api/privacy/log", { params: { site } }), enabled: !!site });
}
export const exportVisitor = (site: string, id: string) =>
  request<unknown>(`/api/privacy/visitor/${encodeURIComponent(id)}`, { params: { site } });
export function useDeleteVisitor() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ site, id }: { site: string; id: string }) =>
      request<DeletedCounts>(`/api/privacy/visitor/${encodeURIComponent(id)}`, { method: "DELETE", params: { site } }),
    onSuccess: () => qc.invalidateQueries(),
  });
}
export function useCreateSite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { url: string } | { name: string; domain: string }) => request<Site>("/api/sites", { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sites"] }),
  });
}
// ---- Onboarding (api.md, "Onboarding")
export function useAnalyzeSite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request<SiteProfile>(`/api/sites/${id}/analyze`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sites"] }),
  });
}
export function useConfirmSite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...b }: { id: string; name?: string; purpose?: string }) =>
      request<{ site: Site; goal: Goal | null }>(`/api/sites/${id}/confirm`, { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries(),
  });
}
export async function saveInstallMethod(id: string, install_method: InstallMethod) {
  try { await request<Site>(`/api/sites/${id}`, { method: "PATCH", body: JSON.stringify({ install_method }) }); } catch { /* best effort */ }
}
// ---- Analysis
export const useOverview = () => useFiltered<Overview>("overview", "/api/overview");
export const useSummary = () => useFiltered<Summary>("summary", "/api/summary");
export function useCampaigns(groupBy: CampaignDimension, allAdIds = false) {
  return useFiltered<{ rows: CampaignRow[] }>("campaigns", "/api/campaigns", { group_by: groupBy },
    { omit: allAdIds ? ["ad_id"] : [] });
}
export const useFunnel = (breakdown?: "device" | "ad") => useFiltered<Funnel>("funnel", "/api/funnel", { breakdown });
export interface SessionsQuery {
  source?: string | null; utm_campaign?: string | null; browser?: string | null; missing?: string | null;
  goal_reached?: boolean; reached?: string; not_reached?: string; has_rage_click?: boolean; has_error?: boolean;
  recording?: "missing" | "ok" | null; limit?: number; offset?: number; attribution?: "first";
  /** Yolculuk node id with its level, or a Yollar node (JSON; api.md) */
  journey?: string | null; level?: string | null; path?: string | null;
  /** frustration score >= 30 (true) or below (false); sessions with this signal */
  frustrated?: boolean; signal?: string | null;
  /** sessions with an event of this error group (api.md, "Errors and alerts") */
  error_group?: string | null;
  /** visitor quality: qualified, scored below the threshold, or not scored */
  quality?: "high" | "low" | "none" | null;
}
/** Impact card (api.md, GET /api/impact); adId overrides the panel's ad filter when given. */
export const useImpact = (condition: ImpactCondition | null, adId?: string | null) =>
  useFiltered<Impact>("impact", "/api/impact", { condition: condition ? JSON.stringify(condition) : undefined, ...(adId ? { ad_id: adId } : {}) },
    { enabled: !!condition, omit: adId ? ["ad_id"] : [] });
export const useSessions = (q: SessionsQuery = {}) => useFiltered<SessionsResponse>("sessions", "/api/sessions", q as Extra);
export function useSession(id: string | undefined) {
  const f = useFilters();
  return useQuery({ queryKey: ["session", f.site, id], queryFn: () => request<SessionDetail>(`/api/sessions/${id}`, { params: { site: f.site } }), enabled: !!id && f.ready });
}
export function useRecording(id: string | undefined, enabled = true) {
  const f = useFilters();
  return useQuery({ queryKey: ["recording", f.site, id], queryFn: () => request<Recording>(`/api/sessions/${id}/recording`, { params: { site: f.site } }), enabled: !!id && enabled && f.ready, retry: false });
}
export const useCompare = (rows: string, cols: string, metric: CompareMetric = "conversion", attribution: Attribution = "last") =>
  useFiltered<Compare<string | null>>("compare", "/api/compare", { rows, cols, metric, attribution: attribution === "first" ? "first" : undefined });
/** Live visitors: every 10 seconds, independent of the date range (design.md, "Şu an sitede") */
export function useLive() {
  const { site, ready } = useFilters();
  return useQuery({ queryKey: ["live", site], queryFn: () => request<Live>("/api/live", { params: { site } }), enabled: ready,
    refetchInterval: 10_000, refetchIntervalInBackground: false });
}
export const useJourneys = (level: JourneyLevel) =>
  useFiltered<Journeys>("journeys", "/api/journeys/channels", { level }, { omit: ["ad_id", "device"] });
export const usePaths = (q: { start_kind: PathStartKind; start: string | null; direction: "forward" | "backward"; steps: number; group: "exact" | "first_segment" }) =>
  useFiltered<Paths>("paths", "/api/paths", q, { enabled: q.start_kind === "session" || !!q.start });
/** Heatmap comparison (api.md): ad `a` vs ad `b` or "others"; the panel's own ad filter is not applied. */
export const useHeatmapCompare = (path: string | undefined, device: string | undefined, a: string | null, b: string) =>
  useFiltered<HeatmapCompare>("hm-compare", "/api/heatmap/compare", { path, device, a, b }, { enabled: !!path && !!device && !!a && a !== b, omit: ["ad_id"] });
export const useHeatmapPages = () => useFiltered<HeatmapPage[]>("hm-pages", "/api/heatmap/pages");
export const useHeatmapClicks = (path: string | undefined, device: string | undefined) => useFiltered<HeatmapClicks>("hm-clicks", "/api/heatmap/clicks", { path, device }, { enabled: !!path && !!device });
export const useHeatmapScroll = (path: string | undefined, device: string | undefined) => useFiltered<HeatmapScroll>("hm-scroll", "/api/heatmap/scroll", { path, device }, { enabled: !!path && !!device });
export function heatmapSnapshotUrl(site: string, path: string, device?: string | null) {
  return apiUrl("/api/heatmap/snapshot", { site, path, device });
}

// ---- Reports
export function useQueryReport(spec: QuerySpec | null) {
  return useQuery({ queryKey: ["query", spec], queryFn: () => request<QueryResult>("/api/query", { method: "POST", body: JSON.stringify(spec) }), enabled: !!spec?.site && !!spec.event });
}
/** report query v2: the goal filter of the panel applies to goal_sessions / cvr */
export function useReport(spec: ReportQuery | null, goal: string | null) {
  const body = spec && { ...spec, goal: goal ? Number(goal) : undefined };
  return useQuery({ queryKey: ["report2", body], queryFn: () => request<ReportResult>("/api/query", { method: "POST", body: JSON.stringify(body) }),
    enabled: !!spec?.site && spec.measures.length > 0, placeholderData: (prev) => prev });
}
export function useSavedReports() {
  const f = useFilters();
  return useQuery({ queryKey: ["saved", f.site], queryFn: () => request<SavedReport[]>("/api/saved_reports", { params: { site: f.site } }), enabled: f.ready });
}
export function useSaveReport() {
  const qc = useQueryClient();
  const { site } = useFilters();
  return useMutation({
    mutationFn: (b: { name: string; spec: QuerySpec | (ReportQuery & { chart?: string }) }) => request<SavedReport>("/api/saved_reports", { method: "POST", body: JSON.stringify({ site, ...b }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }),
  });
}
export function useDeleteReport() {
  const qc = useQueryClient();
  const { site } = useFilters();
  return useMutation({
    mutationFn: (id: number) => request<void>(`/api/saved_reports/${id}`, { method: "DELETE", params: { site } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }),
  });
}

// ---- Events & goals
export const useEvents = () => useFiltered<EventCatalogItem[]>("events", "/api/events");
export function useGoals(siteId?: string) {
  const f = useFilters();
  const site = siteId ?? f.site;
  return useQuery({ queryKey: ["goals", site], queryFn: () => request<Goal[]>("/api/goals", { params: { site } }), enabled: !!site });
}
export function useGoalMutations(siteId?: string) {
  const qc = useQueryClient();
  const f = useFilters();
  const site = siteId ?? f.site;
  const inv = () => qc.invalidateQueries();
  return {
    create: useMutation({ mutationFn: (g: GoalInput) => request<Goal>("/api/goals", { method: "POST", params: { site }, body: JSON.stringify({ site, ...g }) }), onSuccess: inv }),
    update: useMutation({ mutationFn: ({ id, ...g }: Partial<GoalInput> & { id: number }) => request<Goal>(`/api/goals/${id}`, { method: "PATCH", params: { site }, body: JSON.stringify(g) }), onSuccess: inv }),
    remove: useMutation({ mutationFn: (id: number) => request<void>(`/api/goals/${id}`, { method: "DELETE", params: { site } }), onSuccess: inv }),
  };
}

// ---- Meta (read-only)
export function useMetaStatus(siteId?: string) {
  const f = useFilters();
  const site = siteId ?? f.site;
  return useQuery({
    queryKey: ["meta-status", site],
    queryFn: () => request<MetaStatus>("/api/meta/status", { params: { site } }),
    enabled: !!site,
    refetchInterval: (q) => (q.state.data?.sync_running ? 2000 : false),
  });
}
export function useMetaAccounts(siteId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ["meta-accounts", siteId],
    queryFn: () => request<MetaAdAccount[]>("/api/meta/ad-accounts", { params: { site: siteId } }),
    enabled: !!siteId && enabled,
    retry: false,
  });
}
export function useMetaLinkCheck(siteId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ["meta-link-check", siteId],
    queryFn: () => request<LinkCheck>("/api/meta/link-check", { params: { site: siteId } }),
    enabled: !!siteId && enabled,
  });
}
/** The Meta tree; `compare` adds each node's previous-period values (`prev`). */
export const useMetaCampaigns = (compare = false) =>
  useFiltered<MetaCampaigns>("meta-campaigns", "/api/meta/campaigns", { compare: compare ? "previous" : undefined });
export const useMetaMeasurement = () => useFiltered<MetaMeasurement>("meta-measurement", "/api/meta/measurement");
export function useMetaActionTypes(siteId?: string) {
  const f = useFilters();
  const site = siteId ?? f.site;
  return useQuery({
    queryKey: ["meta-action-types", site],
    queryFn: () => request<MetaActionType[]>("/api/meta/action-types", { params: { site } }),
    enabled: !!site,
  });
}
export function useMetaMutations(siteId?: string) {
  const qc = useQueryClient();
  const f = useFilters();
  const site = siteId ?? f.site;
  const inv = () => {
    for (const k of ["meta-status", "meta-accounts", "meta-link-check", "meta-campaigns", "meta-measurement", "meta-action-types"]) qc.invalidateQueries({ queryKey: [k] });
  };
  return {
    sync: useMutation({ mutationFn: () => request<{ sync_running?: boolean; skipped?: string }>("/api/meta/sync", { method: "POST", body: JSON.stringify({ site }) }), onSettled: inv }),
    select: useMutation({ mutationFn: (account_id: string) => request<{ sync_running: boolean }>("/api/meta/ad-accounts/select", { method: "POST", body: JSON.stringify({ site, account_id }) }), onSettled: inv }),
    disconnect: useMutation({ mutationFn: () => request<void>("/api/meta/connection", { method: "DELETE", params: { site } }), onSettled: inv }),
  };
}
export function metaConnectUrl(site: string, ret: "settings" | "setup" | "popup" = "settings") {
  return apiUrl("/api/meta/connect", { site, return: ret });
}

// ---- Panel access
export function useAuthStatus() {
  return useQuery({ queryKey: ["auth-status"], queryFn: () => request<AuthStatus>("/api/auth/status"), staleTime: 300_000 });
}

// ---------- errors, alerts, session summary (Faz 2) ----------
export const useErrors = () => useFiltered<ErrorsResponse>("errors", "/api/errors");
export function useAlerts() {
  const { site, ready } = useFilters();
  return useQuery({ queryKey: ["alerts", site], queryFn: () => request<AlertsResponse>("/api/alerts", { params: { site } }), enabled: ready,
    refetchInterval: 60_000, refetchIntervalInBackground: false });
}
export function useMarkAlertsRead() {
  const { site } = useFilters();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids?: number[]) => request<{ updated: number }>("/api/alerts/read", { method: "POST", params: { site }, body: JSON.stringify(ids ? { ids } : {}) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts", site] }),
  });
}
/** Ayarlar > Kalite modeli (api.md, "Visitor quality") */
export function useQualityModel() {
  const { site, ready } = useFilters();
  return useQuery({ queryKey: ["quality-model", site], queryFn: () => request<QualityModelInfo>("/api/quality/model", { params: { site } }), enabled: ready });
}
export function useRetrainQuality() {
  const { site } = useFilters();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => request<QualityRetrain>("/api/quality/retrain", { method: "POST", params: { site } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["quality-model", site] }); qc.invalidateQueries({ queryKey: ["sessions"] }); qc.invalidateQueries({ queryKey: ["meta-campaigns"] }); },
  });
}
export function useSessionSummary(id: string | undefined, enabled = true) {
  const f = useFilters();
  return useQuery({ queryKey: ["session-summary", f.site, id],
    queryFn: () => request<{ available: boolean; summary: SessionSummaryText | null }>(`/api/sessions/${id}/summary`, { params: { site: f.site } }),
    enabled: !!id && f.ready && enabled, retry: false });
}
export function useCreateSessionSummary(id: string | undefined) {
  const f = useFilters();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => request<{ summary: SessionSummaryText }>(`/api/sessions/${id}/summary`, { method: "POST", params: { site: f.site } }),
    onSuccess: (r) => qc.setQueryData(["session-summary", f.site, id], { available: true, summary: r.summary }),
  });
}

// ---------- investigation agent ----------
export function useAgentStatus() {
  const f = useFilters();
  return useQuery({
    queryKey: ["agent-status", f.site, f.from, f.to],
    queryFn: () => request<AgentStatus>("/api/agent/status", { params: { site: f.site, from: f.from, to: f.to } }),
    enabled: f.ready, retry: false, staleTime: 60_000,
  });
}
export function useAgentSuggestions(enabled = true, page = "overview", path?: string) {
  const f = useFilters();
  return useQuery({
    queryKey: ["agent-suggestions", f.site, f.from, f.to, page, path],
    queryFn: () => request<AgentSuggestions>("/api/agent/suggestions", { params: { site: f.site, from: f.from, to: f.to, page, path } }),
    enabled: f.ready && enabled, retry: false, staleTime: 300_000,
  });
}
export function useFindings(status: string = "pending") {
  const f = useFilters();
  return useQuery({ queryKey: ["findings", f.site, status, f.adId], queryFn: () => request<Finding[]>("/api/findings", { params: { site: f.site, status, ad_id: f.adId } }), enabled: f.ready });
}
export function useFindingAction() {
  const qc = useQueryClient();
  const f = useFilters();
  const inv = () => { qc.invalidateQueries({ queryKey: ["findings"] }); };
  return {
    approve: useMutation({ mutationFn: (id: number) => request<Finding>(`/api/findings/${id}/approve`, { method: "POST", params: { site: f.site } }), onSuccess: inv }),
    reject: useMutation({ mutationFn: (id: number) => request<Finding>(`/api/findings/${id}/reject`, { method: "POST", params: { site: f.site } }), onSuccess: inv }),
  };
}
export function useAgentThreads() {
  const f = useFilters();
  return useQuery({ queryKey: ["threads", f.site], queryFn: () => request<AgentThread[]>("/api/agent/threads", { params: { site: f.site } }), enabled: f.ready });
}

// ---------- Meta Pixel and Conversions API (Faz 4) ----------
export const usePixelHealth = () => useFiltered<PixelHealth>("pixel-health", "/api/meta/pixel-health");
export function useCapi() {
  const { site, ready } = useFilters();
  return useQuery({ queryKey: ["capi", site], queryFn: () => request<CapiOverview>("/api/meta/capi", { params: { site } }), enabled: ready });
}
export function useMetaPixels() {
  const { site, ready } = useFilters();
  return useQuery({ queryKey: ["meta-pixels", site], queryFn: () => request<MetaPixels>("/api/meta/pixels", { params: { site } }), enabled: ready });
}
export function useCapiMutations() {
  const { site } = useFilters();
  const qc = useQueryClient();
  const inv = () => { for (const k of ["capi", "meta-pixels", "pixel-health"]) qc.invalidateQueries({ queryKey: [k] }); };
  const json = (body: object) => JSON.stringify({ site, ...body });
  return {
    refresh: useMutation({ mutationFn: () => request<MetaPixels>("/api/meta/pixels/refresh", { method: "POST", body: json({}) }), onSettled: inv }),
    select: useMutation({ mutationFn: (pixel_id: string) => request<MetaPixels>("/api/meta/pixels/select", { method: "POST", body: json({ pixel_id }) }), onSettled: inv }),
    save: useMutation({ mutationFn: (b: { token?: string; clear_token?: boolean; test_event_code?: string; enabled?: boolean; quality_event?: boolean }) =>
      request<CapiOverview>("/api/meta/capi", { method: "PUT", body: json(b) }), onSettled: inv }),
    mappings: useMutation({ mutationFn: (rows: { source: string; meta_event: string | null; send_capi: boolean }[]) =>
      request<CapiOverview>("/api/meta/capi/mappings", { method: "PUT", body: json({ rows }) }), onSettled: inv }),
    test: useMutation({ mutationFn: () => request<CapiTestResult>("/api/meta/capi/test", { method: "POST", body: json({}) }), onSettled: inv }),
  };
}
