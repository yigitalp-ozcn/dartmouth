"use client";
import { AlertTriangle, BadgeCheck, Bug, CreditCard, Eye, FileText, Flame, MousePointerClick, Monitor, Ruler, ShoppingCart, Smartphone, Tablet, TextCursorInput, ArrowDownToLine, CircleDot, Hourglass } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { cn } from "@/lib/utils";
import { clock } from "@/lib/format";
import { COMMON, SESSIONS_UI } from "@/lib/copy";
import type { SessionEvent } from "@/lib/types";

export const STEP_LABEL: Record<string, string> = SESSIONS_UI.steps;

export function DeviceIcon({ device, className }: { device: string; className?: string }) {
  const I = device === "mobile" ? Smartphone : device === "tablet" ? Tablet : Monitor;
  return <I className={cn("size-4", className)} aria-hidden />;
}

const PILL_TONE = { red: "danger", amber: "warning", green: "success", muted: "neutral" } as const;

export function Pill({ tone, icon, children }: { tone: "red" | "amber" | "green" | "muted"; icon?: React.ReactNode; children: React.ReactNode }) {
  return <StatusBadge tone={PILL_TONE[tone]} icon={icon}>{children}</StatusBadge>;
}

export function SessionBadges({ rage, error, goal }: { rage: boolean; error: boolean; goal: boolean }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {rage && <Pill tone="red" icon={<Flame />}>{COMMON.rage}</Pill>}
      {error && <Pill tone="amber" icon={<AlertTriangle />}>{COMMON.error}</Pill>}
      {goal && <Pill tone="green" icon={<BadgeCheck />}>{COMMON.goalReached}</Pill>}
    </span>
  );
}

const TL = SESSIONS_UI.timeline;

export function eventLabel(e: SessionEvent): string {
  const p = e.props ?? {};
  switch (e.type) {
    case "page_view": return SESSIONS_UI.opened(e.path ?? "/");
    case "click": return SESSIONS_UI.clicked(e.text || e.selector || SESSIONS_UI.page);
    case "rage_click": return SESSIONS_UI.rageLine;
    case "scroll": return SESSIONS_UI.scrolled(String(p.scroll_pct ?? ""));
    case "js_error": return SESSIONS_UI.jsError(String(p.message ?? "").slice(0, 70));
    case "dead_click": return SESSIONS_UI.deadClick(e.text || e.selector || SESSIONS_UI.page);
    case "api_error": return SESSIONS_UI.apiError(String(p.method ?? ""), Number(p.status ?? 0), String(p.path ?? ""));
    case "slow_load": return SESSIONS_UI.slowLoad((Number(p.load_ms ?? 0) / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 }));
    case "form_submit": return SESSIONS_UI.formSent(p.form_id ? String(p.form_id) : null);
    default: return TL[e.type] ?? e.type;
  }
}

export function eventIcon(type: string): { icon: React.ReactNode; tone: string } {
  const c = "size-3.5";
  switch (type) {
    case "page_view": return { icon: <FileText className={c} />, tone: "bg-muted text-muted-foreground" };
    case "click": return { icon: <MousePointerClick className={c} />, tone: "bg-muted text-muted-foreground" };
    case "rage_click": return { icon: <Flame className={c} />, tone: "bg-danger-subtle text-danger" };
    case "scroll": return { icon: <ArrowDownToLine className={c} />, tone: "bg-muted text-muted-foreground" };
    case "view_item": return { icon: <Eye className={c} />, tone: "bg-muted text-muted-foreground" };
    case "size_chart_open": return { icon: <Ruler className={c} />, tone: "bg-warning-subtle text-warning" };
    case "add_to_cart": return { icon: <ShoppingCart className={c} />, tone: "bg-muted text-muted-foreground" };
    case "begin_checkout": case "add_payment_info": return { icon: <CreditCard className={c} />, tone: "bg-muted text-muted-foreground" };
    case "purchase": return { icon: <BadgeCheck className={c} />, tone: "bg-success-subtle text-success" };
    case "js_error": case "api_error": return { icon: <Bug className={c} />, tone: "bg-danger-subtle text-danger" };
    case "dead_click": return { icon: <MousePointerClick className={c} />, tone: "bg-warning-subtle text-warning" };
    case "slow_load": return { icon: <Hourglass className={c} />, tone: "bg-warning-subtle text-warning" };
    case "form_start": case "form_submit": case "form_abandon": return { icon: <TextCursorInput className={c} />, tone: "bg-muted text-muted-foreground" };
    default: return { icon: <CircleDot className={c} />, tone: "bg-muted text-muted-foreground" };
  }
}

export { clock };
