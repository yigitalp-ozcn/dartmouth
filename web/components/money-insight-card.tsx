"use client";
import Link from "next/link";
import { Check, PlayCircle, X } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { T } from "@/lib/copy";
import { money, pct, perDay, deviceLabel } from "@/lib/format";
import { useFindingAction } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import type { Finding } from "@/lib/types";

/** Finding -> sentence + "günde yaklaşık $X" + rates + evidence link + ONE action button (+ small approve/reject). */
export function MoneyInsightCard({ finding, showDecision = true, compact, className }: { finding: Finding; showDecision?: boolean; compact?: boolean; className?: string }) {
  const f = useFilters();
  const { approve, reject } = useFindingAction();
  const first = finding.evidence[0];
  const evHref = first ? f.href(`/sessions/${first.session_id}`, { t: String(first.t_ms) }, { keepAd: false }) : null;
  const busy = approve.isPending || reject.isPending;
  return (
    <div className={cn("rounded-xl border bg-card p-4 shadow-sm", className)}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-xs font-medium text-muted-foreground">{finding.ad_name}{finding.device ? ` · ${deviceLabel(finding.device)}` : ""}</div>
          <h3 className="mt-1 text-[15px] font-semibold leading-snug">{finding.title}</h3>
        </div>
        <div className="shrink-0 text-right">
          <div className="text-2xl font-semibold tabular-nums leading-none text-primary">{finding.lost_per_day < 1 ? "<$1" : money(finding.lost_per_day)}</div>
          <div className="mt-1 text-[11px] text-muted-foreground">{finding.lost_per_day < 1 ? "günde $1'den az" : perDay(finding.lost_per_day)}</div>
        </div>
      </div>
      {!compact && <p className="mt-2 text-sm text-muted-foreground">{finding.detail}</p>}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span><b className="tabular-nums text-foreground">{pct(finding.rate_ad)}</b> {T.vs} <b className="tabular-nums text-foreground">{pct(finding.rate_cmp)}</b></span>
        <span className="tabular-nums">{finding.evidence.length} {T.evidenceSessions}</span>
      </div>
      {!compact && finding.action && (
        <div className="mt-3 rounded-lg bg-accent/60 px-3 py-2 text-sm"><span className="font-medium text-accent-foreground">{T.recommended}: </span>{finding.action}</div>
      )}
      <div className="mt-3 flex items-center justify-between gap-2">
        {evHref ? (
          <Link href={evHref} className={buttonVariants({ size: "sm" })}><PlayCircle />{T.watchEvidence}</Link>
        ) : <span />}
        {showDecision && finding.status === "pending" && (
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="xs" disabled={busy} onClick={() => reject.mutate(finding.id)}><X />{T.reject}</Button>
            <Button variant="outline" size="xs" disabled={busy} onClick={() => approve.mutate(finding.id)}><Check />{T.approve}</Button>
          </div>
        )}
        {finding.status === "approved" && <span className="text-xs font-medium text-emerald-600">{T.approved}</span>}
        {finding.status === "rejected" && <span className="text-xs text-muted-foreground">{T.rejected}</span>}
      </div>
    </div>
  );
}
