"use client";
import Link from "next/link";
import { AlertTriangle, ArrowRight, CheckCircle2, CircleDashed, Info, Link2Off, TrendingDown, TrendingUp } from "lucide-react";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useMetaMeasurement } from "@/lib/api";
import { INSIGHTS, UI } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import { int } from "@/lib/format";
import { AlertBox } from "@/components/alert-box";
import { StatusBadge, type StatusTone } from "@/components/status-badge";
import { cn } from "@/lib/utils";
import type { AuditStatus } from "@/lib/types";

// Meta over-counting is a measurement fault, not a loss: danger reads it as "wrong".
const STYLE: Record<AuditStatus, { icon: typeof Info; tone: StatusTone }> = {
  over: { icon: TrendingUp, tone: "danger" },
  under: { icon: TrendingDown, tone: "warning" },
  consistent: { icon: CheckCircle2, tone: "success" },
  insufficient: { icon: CircleDashed, tone: "neutral" },
  no_mapping: { icon: Link2Off, tone: "neutral" },
};
const ORDER: AuditStatus[] = ["over", "under", "insufficient", "consistent", "no_mapping"];

export function AuditBadge({ status }: { status: AuditStatus }) {
  const { icon: Icon, tone } = STYLE[status];
  return (
    <Tooltip>
      <TooltipTrigger render={<StatusBadge tone={tone} tabIndex={0} className="cursor-help" icon={<Icon />}>{INSIGHTS.auditStatus[status]}</StatusBadge>} />
      <TooltipContent className="block max-w-sm text-left">{INSIGHTS.auditHint[status]}</TooltipContent>
    </Tooltip>
  );
}

function signed(n: number | null) {
  if (n === null) return "—";
  return (n > 0 ? "+" : "") + n.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
}

/** Meta's count (top) and ours (bottom) on one scale: the gap reads at a glance (design.md "Ölçüm denetimi"). */
function PairBars({ meta, ours, max, status }: { meta: number | null; ours: number; max: number; status: string | null }) {
  const w = (v: number) => `${Math.max(2, (v / max) * 100)}%`;
  const tone = status === "over" ? "bg-danger" : status === "under" ? "bg-warning" : "bg-chart-1";
  return (
    <div className="space-y-1" aria-hidden>
      <div className="h-1.5 rounded-full bg-muted"><div className={cn("h-1.5 rounded-full", tone)} style={{ width: meta === null ? 0 : w(meta) }} /></div>
      <div className="h-1.5 rounded-full bg-muted"><div className="h-1.5 rounded-full bg-foreground/60" style={{ width: w(ours) }} /></div>
    </div>
  );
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

  const barMax = Math.max(1, ...(data?.rows ?? []).map((r) => Math.max(r.meta_count ?? 0, r.our_goal_sessions ?? 0)));
  return (
    <div className="space-y-4">
      <AlertBox tone="info" icon={<Info />}>
        <p>{INSIGHTS.auditBox}</p>
        <p className="mt-1.5 text-xs text-muted-foreground">{INSIGHTS.auditNote}</p>
      </AlertBox>

      {data.goal ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <span><span className="text-muted-foreground">{INSIGHTS.auditGoal}:</span> <span className="font-medium">{data.goal.name}</span></span>
          <span><span className="text-muted-foreground">{INSIGHTS.auditMapping}:</span>{" "}
            <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{data.goal.meta_action_type ?? INSIGHTS.goalsNone}</code></span>
          <Link href={goalsHref} className="inline-flex items-center gap-1 text-accent-text hover:underline">{INSIGHTS.auditEditMapping}<ArrowRight className="size-3.5" /></Link>
          {data.available && mapped && (
            <span className="flex flex-wrap gap-1.5 sm:ml-auto" aria-label={UI.statusSummary}>
              {ORDER.filter((s) => s !== "no_mapping" && data.counts[s] > 0).map((s) => (
                <StatusBadge key={s} tone={STYLE[s].tone}>{INSIGHTS.auditStatus[s]}: {data.counts[s]}</StatusBadge>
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
          <Link href={goalsHref} className="inline-flex items-center gap-1 text-sm font-medium text-accent-text hover:underline">{INSIGHTS.auditEditMapping}<ArrowRight className="size-4" /></Link>
        </div>
      )}

      {data.goal && data.available && mapped && (
        <div className="overflow-auto rounded-xl border bg-card" data-bar-max={barMax}>
          <table className="w-full text-sm">
            <thead className="text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
              <tr>
                <th className="px-3 py-2.5 text-left font-medium">{INSIGHTS.auditColAd}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColMeta}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColOurs}</th>
                <th className="px-3 py-2.5 text-right font-medium">{INSIGHTS.auditColDiff}</th>
                <th className="hidden w-48 px-3 py-2.5 text-left font-medium md:table-cell">{INSIGHTS.auditColBars}</th>
                <th className="px-3 py-2.5 text-left font-medium">{INSIGHTS.auditColStatus}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.rows.length === 0 && <tr><td colSpan={6} className="py-10 text-center text-muted-foreground">{INSIGHTS.auditNoRows}</td></tr>}
              {data.rows.map((r) => (
                <tr key={r.ad_id}>
                  <td className="px-3 py-2">
                    <Link href={f.href("/sessions", { ad_id: r.ad_id })} className="font-medium hover:text-accent-text hover:underline">{r.ad_name ?? r.ad_id}</Link>
                    {r.campaign_name && <div className="text-xs text-muted-foreground">{r.campaign_name}</div>}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{r.meta_count === null ? "—" : r.meta_count.toLocaleString("tr-TR", { maximumFractionDigits: 2 })}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{int(r.our_goal_sessions)}</td>
                  <td className={cn("px-3 py-2 text-right tabular-nums", (r.status === "over" || r.status === "under") && "font-medium")}>{signed(r.diff)}</td>
                  <td className="hidden px-3 py-2 md:table-cell"><PairBars meta={r.meta_count} ours={r.our_goal_sessions ?? 0} max={barMax} status={r.status} /></td>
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
