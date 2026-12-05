"use client";
import Link from "next/link";
import { AlertTriangle, ArrowRight, CheckCircle2, CircleDashed, Info, Link2Off, TrendingDown, TrendingUp } from "lucide-react";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useMetaMeasurement } from "@/lib/api";
import { INSIGHTS } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import { int } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AuditStatus } from "@/lib/types";

const STYLE: Record<AuditStatus, { icon: typeof Info; cls: string }> = {
  over: { icon: TrendingUp, cls: "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300" },
  under: { icon: TrendingDown, cls: "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300" },
  consistent: { icon: CheckCircle2, cls: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300" },
  insufficient: { icon: CircleDashed, cls: "border-border bg-muted text-muted-foreground" },
  no_mapping: { icon: Link2Off, cls: "border-border bg-muted text-muted-foreground" },
};
const ORDER: AuditStatus[] = ["over", "under", "insufficient", "consistent", "no_mapping"];

export function AuditBadge({ status }: { status: AuditStatus }) {
  const { icon: Icon, cls } = STYLE[status];
  return (
    <Tooltip>
      <TooltipTrigger render={<span tabIndex={0} className={cn("inline-flex cursor-help items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap", cls)} />}>
        <Icon className="size-3.5" />{INSIGHTS.auditStatus[status]}
      </TooltipTrigger>
      <TooltipContent className="block max-w-sm text-left">{INSIGHTS.auditHint[status]}</TooltipContent>
    </Tooltip>
  );
}

function signed(n: number | null) {
  if (n === null) return "—";
  return (n > 0 ? "+" : "") + n.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
}

export function MeasurementAudit() {
  const f = useFilters();
  const q = useMetaMeasurement();
  if (q.isLoading) return <TableSkeleton />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data;
  if (!data) return null;
  const goalsHref = f.href("/settings", { tab: "goals" });
  const mapped = !!data.goal?.meta_action_type;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-sky-200 bg-sky-50/70 px-4 py-3 text-sm dark:border-sky-900 dark:bg-sky-950/30">
        <p className="flex items-start gap-2"><Info className="mt-0.5 size-4 shrink-0 text-sky-700 dark:text-sky-400" />{INSIGHTS.auditBox}</p>
        <p className="mt-1.5 pl-6 text-xs text-muted-foreground">{INSIGHTS.auditNote}</p>
      </div>

      {data.goal ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <span><span className="text-muted-foreground">{INSIGHTS.auditGoal}:</span> <span className="font-medium">{data.goal.name}</span></span>
          <span><span className="text-muted-foreground">{INSIGHTS.auditMapping}:</span>{" "}
            <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{data.goal.meta_action_type ?? INSIGHTS.goalsNone}</code></span>
          <Link href={goalsHref} className="inline-flex items-center gap-1 text-primary hover:underline">{INSIGHTS.auditEditMapping}<ArrowRight className="size-3.5" /></Link>
          {data.available && mapped && (
            <span className="flex flex-wrap gap-1.5 sm:ml-auto" aria-label="Durum özeti">
              {ORDER.filter((s) => s !== "no_mapping" && data.counts[s] > 0).map((s) => (
                <span key={s} className={cn("rounded-full border px-2 py-0.5 text-xs", STYLE[s].cls)}>{INSIGHTS.auditStatus[s]}: {data.counts[s]}</span>
              ))}
            </span>
          )}
        </div>
      ) : <EmptyState title={INSIGHTS.auditNoGoal} body={INSIGHTS.auditNoMappingBody} />}

      {data.goal && !data.available && (
        <p className="flex items-start gap-1.5 text-sm text-muted-foreground"><AlertTriangle className="mt-0.5 size-4 shrink-0" />{INSIGHTS.auditUnavailable}</p>
      )}

      {data.goal && data.available && !mapped && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed bg-card px-4 py-3">
          <div>
            <div className="text-sm font-medium">{INSIGHTS.auditNoMappingTitle}</div>
            <p className="text-sm text-muted-foreground">{INSIGHTS.auditNoMappingBody}</p>
          </div>
          <Link href={goalsHref} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">{INSIGHTS.auditEditMapping}<ArrowRight className="size-4" /></Link>
        </div>
      )}

      {data.goal && data.available && mapped && (
        <div className="overflow-auto rounded-xl border bg-card shadow-sm">
          <table className="w-full text-sm">
            <thead className="text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
              <tr>
                <th className="px-3 py-2.5 text-left font-medium">{INSIGHTS.auditColAd}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColMeta}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColOurs}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColDiff}</th>
                <th className="px-3 py-2.5 text-left font-medium">{INSIGHTS.auditColStatus}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.rows.length === 0 && <tr><td colSpan={5} className="py-10 text-center text-muted-foreground">{INSIGHTS.auditNoRows}</td></tr>}
              {data.rows.map((r) => (
                <tr key={r.ad_id}>
                  <td className="px-3 py-2">
                    <Link href={f.href("/sessions", { ad_id: r.ad_id })} className="font-medium hover:text-primary hover:underline">{r.ad_name ?? r.ad_id}</Link>
                    {r.campaign_name && <div className="text-xs text-muted-foreground">{r.campaign_name}</div>}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{r.meta_count === null ? "—" : r.meta_count.toLocaleString("tr-TR", { maximumFractionDigits: 2 })}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{int(r.our_goal_sessions)}</td>
                  <td className={cn("px-3 py-2 text-right tabular-nums", (r.status === "over" || r.status === "under") && "font-medium")}>{signed(r.diff)}</td>
                  <td className="px-3 py-2">{r.status ? <AuditBadge status={r.status} /> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
