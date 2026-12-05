"use client";
import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from "@tanstack/react-query";
import { request, useSites, API_URL, apiUrl, ApiError } from "./client";
import { useFilters } from "./filters";
import type {
  AdDetail, AdsResponse, AgentThread, Compare, CompareMetric, EventCatalogItem, Finding, Funnel, Goal, GoalInput,
  HeatmapClicks, HeatmapPage, HeatmapScroll, LinkCheck, Overview, QueryResult, QuerySpec, Recording, SavedReport,
  SessionDetail, SessionsResponse, SetupInfo, Site,
} from "./types";

export { useSites, API_URL, apiUrl, ApiError, request };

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
export const absUrl = (u: string | null | undefined) => (!u ? "" : u.startsWith("http") ? u : API_URL + u);

// ---- Sites & setup
export function useSetup(siteId?: string) {
  const f = useFilters();
  const id = siteId ?? f.site;
  return useQuery({ queryKey: ["setup", id], queryFn: () => request<SetupInfo>(`/api/sites/${id}/setup`), enabled: !!id, refetchInterval: 15_000 });
}
export function useCreateSite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { name: string; domain: string }) => request<Site>("/api/sites", { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sites"] }),
  });
}
export function useMetaConnect() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { site: string; account_id: string; token: string }) => request<unknown>("/api/meta/connect", { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries(),
  });
}
export function useMetaSync() {
  const f = useFilters();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => request<unknown>("/api/meta/sync", { method: "POST", params: { site: f.site } }),
    onSuccess: () => qc.invalidateQueries(),
  });
}

// ---- Analysis
export const useOverview = () => useFiltered<Overview>("overview", "/api/overview");
export const useAds = () => useFiltered<AdsResponse>("ads", "/api/ads", undefined, { omit: ["ad_id"] });
export function useAd(adId: string | undefined) {
  return useFiltered<AdDetail>("ad", `/api/ads/${adId}`, undefined, { enabled: !!adId, omit: ["ad_id"] });
}
export const useLinkCheck = () => useFiltered<LinkCheck>("link-check", "/api/ads/link-check");
export const useFunnel = (breakdown?: "device" | "ad") => useFiltered<Funnel>("funnel", "/api/funnel", { breakdown });
export interface SessionsQuery {
  goal_reached?: boolean; reached?: string; not_reached?: string; has_rage_click?: boolean; has_error?: boolean; limit?: number; offset?: number;
}
export const useSessions = (q: SessionsQuery = {}) => useFiltered<SessionsResponse>("sessions", "/api/sessions", q as Extra);
export function useSession(id: string | undefined) {
  return useQuery({ queryKey: ["session", id], queryFn: () => request<SessionDetail>(`/api/sessions/${id}`), enabled: !!id });
}
export function useRecording(id: string | undefined, enabled = true) {
  return useQuery({ queryKey: ["recording", id], queryFn: () => request<Recording>(`/api/sessions/${id}/recording`), enabled: !!id && enabled, retry: false });
}
export const useCompare = (rows: string, cols: string, metric: CompareMetric = "conversion") =>
  useFiltered<Compare>("compare", "/api/compare", { rows, cols, metric });
export const useHeatmapPages = () => useFiltered<HeatmapPage[]>("hm-pages", "/api/heatmap/pages");
export const useHeatmapClicks = (path: string | undefined, device: string = "mobile") => useFiltered<HeatmapClicks>("hm-clicks", "/api/heatmap/clicks", { path, device }, { enabled: !!path });
export const useHeatmapScroll = (path: string | undefined, device: string = "mobile") => useFiltered<HeatmapScroll>("hm-scroll", "/api/heatmap/scroll", { path, device }, { enabled: !!path });
export function heatmapSnapshotUrl(site: string, path: string, device?: string | null) {
  return apiUrl("/api/heatmap/snapshot", { site, path, device });
}

// ---- Reports
export function useQueryReport(spec: QuerySpec | null) {
  return useQuery({ queryKey: ["query", spec], queryFn: () => request<QueryResult>("/api/query", { method: "POST", body: JSON.stringify(spec) }), enabled: !!spec?.site && !!spec.event });
}
export function useSavedReports() {
  const f = useFilters();
  return useQuery({ queryKey: ["saved", f.site], queryFn: () => request<SavedReport[]>("/api/saved_reports", { params: { site: f.site } }), enabled: f.ready });
}
export function useSaveReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { name: string; spec: QuerySpec }) => request<SavedReport>("/api/saved_reports", { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }),
  });
}
export function useDeleteReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => request<void>(`/api/saved_reports/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }),
  });
}

// ---- Events & goals
export const useEvents = () => useFiltered<EventCatalogItem[]>("events", "/api/events");
export const useGoals = () => useFiltered<Goal[]>("goals", "/api/goals");
export function useGoalMutations() {
  const qc = useQueryClient();
  const inv = () => { qc.invalidateQueries({ queryKey: ["goals"] }); qc.invalidateQueries({ queryKey: ["events"] }); qc.invalidateQueries({ queryKey: ["overview"] }); };
  const f = useFilters();
  return {
    create: useMutation({ mutationFn: (g: GoalInput) => request<Goal>("/api/goals", { method: "POST", params: { site: f.site }, body: JSON.stringify({ site: f.site, ...g }) }), onSuccess: inv }),
    update: useMutation({ mutationFn: ({ id, ...g }: Partial<GoalInput> & { id: number }) => request<Goal>(`/api/goals/${id}`, { method: "PATCH", body: JSON.stringify(g) }), onSuccess: inv }),
    remove: useMutation({ mutationFn: (id: number) => request<void>(`/api/goals/${id}`, { method: "DELETE" }), onSuccess: inv }),
  };
}

// ---- Findings & agent
export function useFindings(status: string = "pending") {
  const f = useFilters();
  return useQuery({ queryKey: ["findings", f.site, status, f.adId], queryFn: () => request<Finding[]>("/api/findings", { params: { site: f.site, status, ad_id: f.adId } }), enabled: f.ready });
}
export function useFindingAction() {
  const qc = useQueryClient();
  const inv = () => { qc.invalidateQueries({ queryKey: ["findings"] }); qc.invalidateQueries({ queryKey: ["overview"] }); qc.invalidateQueries({ queryKey: ["ad"] }); };
  return {
    approve: useMutation({ mutationFn: (id: number) => request<Finding>(`/api/findings/${id}/approve`, { method: "POST" }), onSuccess: inv }),
    reject: useMutation({ mutationFn: (id: number) => request<Finding>(`/api/findings/${id}/reject`, { method: "POST" }), onSuccess: inv }),
  };
}
export function useAgentThreads() {
  const f = useFilters();
  return useQuery({ queryKey: ["threads", f.site], queryFn: () => request<AgentThread[]>("/api/agent/threads", { params: { site: f.site } }), enabled: f.ready });
}
export function useAgentThread(id: string | number | null | undefined) {
  return useQuery({ queryKey: ["thread", id], queryFn: () => request<unknown>(`/api/agent/threads/${id}`), enabled: id !== null && id !== undefined });
}
