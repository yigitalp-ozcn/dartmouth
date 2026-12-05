"use client";
import Link from "next/link";
import { Check, PlayCircle, X, Lightbulb } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { AGENT, T } from "@/lib/copy";
import { clock, deviceLabel, int, money, pct } from "@/lib/format";
import { useFindingAction } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import type { Finding } from "@/lib/types";

export function pText(p: number) {
  if (p === null || p === undefined) return "";
  const s = p < 0.001 ? "p<0,001" : `p=${p.toLocaleString("tr-TR", { maximumFractionDigits: 3 })}`;
  return p < 0.05 ? `istatistiksel olarak anlamlı (${s})` : `istatistiksel olarak anlamlı değil (${s})`;
}

/** Large finding card used inside the agent conversation. */
export function FindingCard({ finding, currency, className }: { finding: Finding; currency?: string | null; className?: string }) {
  const f = useFilters();
  const { approve, reject } = useFindingAction();
  const busy = approve.isPending || reject.isPending;
  const status = approve.isSuccess ? "approved" : reject.isSuccess ? "rejected" : finding.status;
  const lost = finding.lost_per_day;
  const firstLive = finding.evidence.find((e) => !e.deleted);
  return (
    <div className={cn("overflow-hidden rounded-xl border bg-card shadow-sm", className)}>
      <div className="flex items-start justify-between gap-4 p-5">
        <div className="min-w-0">
          <div className="text-xs font-medium text-muted-foreground">{finding.ad_name}{finding.device ? ` · ${deviceLabel(finding.device)}` : ""}</div>
          <h3 className="mt-1 text-base font-semibold leading-snug">{finding.title}</h3>
        </div>
        <div className="shrink-0 text-right">
          <div className="text-3xl font-semibold tabular-nums leading-none text-accent-text">{lost < 1 ? `<${money(1, currency)}` : money(lost, currency)}</div>
          <div className="mt-1 text-[11px] text-muted-foreground">{lost < 1 ? AGENT.lessThan(money(1, currency)) : AGENT.perDay(money(lost, currency))}</div>
        </div>
      </div>
      <div className="px-5 pb-4">
        <p className="text-sm text-muted-foreground">{finding.detail}</p>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <div className="rounded-lg bg-accent-subtle p-3">
            <div className="text-[11px] text-muted-foreground">{AGENT.thisAd}</div>
            <div className="text-2xl font-semibold tabular-nums text-accent-text">{pct(finding.rate_ad)}</div>
            <div className="text-[11px] text-muted-foreground tabular-nums">{AGENT.sessions(int(finding.n_ad))}</div>
          </div>
          <div className="rounded-lg bg-muted/60 p-3">
            <div className="text-[11px] text-muted-foreground">{AGENT.comparison}</div>
            <div className="text-2xl font-semibold tabular-nums">{pct(finding.rate_cmp)}</div>
            <div className="text-[11px] text-muted-foreground tabular-nums">{AGENT.sessions(int(finding.n_cmp))}</div>
          </div>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">{pText(finding.p_value)}</p>
      </div>
      {finding.evidence.length > 0 && (
        <div className="border-t px-5 py-3">
          <div className="mb-1.5 text-xs font-medium text-muted-foreground">{AGENT.evidence(finding.evidence.length)}</div>
          <ul className="space-y-1">
            {finding.evidence.map((e, i) => (
              <li key={i}>
                {e.deleted ? (
                  <span data-testid="evidence-deleted" className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm text-muted-foreground">
                    <PlayCircle className="size-4 shrink-0 opacity-40" />
                    <span className="min-w-0 flex-1 truncate line-through decoration-muted-foreground/50">{e.note}</span>
                    <span className="shrink-0 rounded bg-muted px-1.5 text-xs">{T.evidenceDeleted}</span>
                  </span>
                ) : <Link href={f.href(`/sessions/${e.session_id}`, { t: String(e.t_ms) }, { keepAd: false })}
                  className="group flex items-center gap-2 rounded-md px-2 py-1.5 text-sm transition hover:bg-muted">
                  <PlayCircle className="size-4 shrink-0 text-accent" />
                  <span className="min-w-0 flex-1 truncate">{e.note}</span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground group-hover:text-foreground">{clock(e.t_ms)}</span>
                </Link>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {finding.action && (
        <div className="flex gap-2 border-t bg-muted/50 px-5 py-3 text-sm">
          <Lightbulb className="mt-0.5 size-4 shrink-0 text-accent" />
          <div><span className="font-medium">{T.recommended}: </span>{finding.action}</div>
        </div>
      )}
      <div className="flex items-center justify-between gap-2 border-t px-5 py-3">
        {firstLive ? (
          <Link href={f.href(`/sessions/${firstLive.session_id}`, { t: String(firstLive.t_ms) }, { keepAd: false })} className={buttonVariants({ size: "sm", variant: "outline" })}><PlayCircle />{T.watchEvidence}</Link>
        ) : <span />}
        {status === "pending" ? (
          <div className="flex items-center gap-1.5">
            <Button variant="ghost" size="sm" disabled={busy} onClick={() => reject.mutate(finding.id)}><X />{T.reject}</Button>
            <Button size="sm" disabled={busy} onClick={() => approve.mutate(finding.id)}><Check />{T.approve}</Button>
          </div>
        ) : status === "approved" ? <span className="text-sm font-medium text-success">{T.approved}</span>
          : <span className="text-sm text-muted-foreground">{T.rejected}</span>}
      </div>
    </div>
  );
}
