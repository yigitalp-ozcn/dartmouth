"use client";
import { UI, UI2 } from "./copy";
import type { AgentContext } from "@/lib/agent-chat";
import { dateShort, deviceLabel, browserLabel } from "@/lib/format";

/** Panel route -> context page key (api.md, POST /api/agent/chat). */
export function pageKey(pathname: string): string | undefined {
  if (pathname === "/dashboard") return "overview";
  const first = pathname.split("/")[1];
  const map: Record<string, string> = { campaigns: "campaigns", ads: "campaigns", compare: "compare", funnel: "funnel", sessions: "sessions", reports: "reports", heatmap: "heatmap", events: "events", settings: "settings", agent: "agent", journeys: "journeys", paths: "paths", errors: "errors" };
  return map[first];
}

export const PAGE_LABELS: Record<string, string> = UI2.screens;

type View = NonNullable<AgentContext["view"]>;

/** What the user is looking at: page, period, URL filters and the screen's own view state. Never numbers from the
 *  screen (the goal id is the only number; agent.md, "Screen context"). */
export function screenContext(pathname: string, sp: URLSearchParams | { get(k: string): string | null }, extraView?: View): AgentContext {
  const g = (k: string) => sp.get(k) || undefined;
  // Yollar is the tab=paths view of Huni (design.md, "Yollar"); the agent still sees the Yollar screen.
  const page = pageKey(pathname) === "funnel" && g("tab") === "paths" ? "paths" : pageKey(pathname);
  const filters: NonNullable<AgentContext["filters"]> = {};
  for (const k of ["ad_id", "device", "source", "browser", "utm_campaign"] as const) { const v = g(k); if (v) filters[k] = v; }
  const goal = g("goal");
  if (goal && /^\d+$/.test(goal)) filters.goal = Number(goal);
  const missing = g("missing");
  if (missing) filters.missing = missing.split(",").filter(Boolean);
  const view: View = {};
  if (page === "compare") { view.rows = g("rows") ?? "ad"; view.cols = g("cols") ?? "device"; view.metric = g("metric") ?? "conversion"; view.attribution = g("attribution") ?? "last"; }
  if (page === "campaigns" && g("compare")) view.compare = "previous";
  if (page === "journeys") view.level = g("level") ?? "source";
  if (page === "paths") { view.start_kind = g("start_kind") ?? "session"; if (g("start")) view.start = g("start")!; view.direction = g("direction") ?? "forward"; }
  if (page === "sessions") {
    const id = pathname.split("/")[2];
    if (id) view.session_id = decodeURIComponent(id);
    for (const k of ["reached", "not_reached", "goal_reached"]) { const v = g(k); if (v) view[k] = v; }
  }
  if (page === "reports" && g("report")) view.report = g("report")!;
  return { page, from: g("from"), to: g("to"), filters, view: { ...view, ...(extraView ?? {}) } };
}

/** Label under the agent sheet: "Kampanyalar · 22 Kas–5 Ara · Mobil" (design.md, "Agent panel"). */
export function contextLabel(ctx: AgentContext, from: string, to: string, names: { ad?: string | null; goal?: string | null } = {}): string {
  const parts: string[] = [];
  if (ctx.page) parts.push(PAGE_LABELS[ctx.page] ?? ctx.page);
  parts.push(`${dateShort(ctx.from ?? from)}–${dateShort(ctx.to ?? to)}`);
  const fl = ctx.filters ?? {};
  if (fl.device) parts.push(deviceLabel(fl.device));
  if (fl.ad_id) parts.push(names.ad ?? UI.screen.selectedAd);
  if (fl.source) parts.push(`Kaynak: ${fl.source}`);
  if (fl.utm_campaign) parts.push(`Kampanya: ${fl.utm_campaign}`);
  if (fl.browser) parts.push(browserLabel(fl.browser));
  if (fl.goal !== undefined && names.goal) parts.push(`Hedef: ${names.goal}`);
  if (fl.missing?.length) parts.push(UI.screen.missingFields);
  return parts.join(" · ");
}
