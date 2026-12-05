"use client";
import { CheckCircle2, AlertTriangle, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { CopyButton } from "@/components/settings/copy-button";
import { ErrorState, TableSkeleton } from "@/components/states";
import { useMetaLinkCheck } from "@/lib/api";
import { META } from "@/lib/copy";
import { cn } from "@/lib/utils";
import type { LinkStatus } from "@/lib/types";

const ICON = { ok: CheckCircle2, partial: AlertTriangle, missing: XCircle } as const;
const TONE: Record<LinkStatus, string> = {
  ok: "text-emerald-600 dark:text-emerald-400",
  partial: "text-amber-600 dark:text-amber-400",
  missing: "text-red-600 dark:text-red-400",
};

export function LinkStatusBadge({ status }: { status: LinkStatus }) {
  const Icon = ICON[status];
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", TONE[status])} title={META.linkStatusHint[status]}>
      <Icon className="size-3.5" />{META.linkStatus[status]}
    </span>
  );
}

/** Ads whose links lack ad_id={{ad.id}}, active ads first. `compact` shows only problems (wizard). */
export function LinkCheckTable({ siteId, compact = false }: { siteId: string; compact?: boolean }) {
  const q = useMetaLinkCheck(siteId);
  if (q.isLoading) return <TableSkeleton rows={3} />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data!;
  const rows = compact ? data.rows.filter((r) => r.status !== "ok") : data.rows;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{META.linkCounts(data.counts.ok, data.counts.partial, data.counts.missing)}</span>
        {(data.counts.partial > 0 || data.counts.missing > 0) && <span className="text-xs text-muted-foreground">{META.linkFixWhere}</span>}
      </div>
      {data.rows.length === 0 ? <p className="text-sm text-muted-foreground">{META.linkEmpty}</p> : rows.length > 0 && (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">{META.colAd}</th>
                <th className="px-3 py-2 font-medium">{META.colCampaign}</th>
                <th className="px-3 py-2 font-medium">{META.colStatus}</th>
                <th className="px-3 py-2 font-medium">{META.linkFix}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((r) => (
                <tr key={r.ad_id}>
                  <td className="px-3 py-2">
                    <div className="font-medium">{r.ad_name ?? r.ad_id}</div>
                    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <span className="font-mono">{r.ad_id}</span>
                      {r.effective_status && r.effective_status !== "ACTIVE" && <Badge variant="outline" className="h-4 px-1 text-[10px]">{r.effective_status}</Badge>}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">{r.campaign_name ?? "—"}</td>
                  <td className="px-3 py-2"><LinkStatusBadge status={r.status} /></td>
                  <td className="px-3 py-2">
                    {r.fix ? (
                      <div className="flex items-center gap-2">
                        <code className="max-w-72 truncate rounded bg-muted px-1.5 py-0.5 font-mono text-xs" title={r.fix}>{r.fix}</code>
                        <CopyButton text={r.fix} />
                      </div>
                    ) : <span className="text-muted-foreground">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
