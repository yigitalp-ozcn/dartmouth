"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Info, Scale } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { ErrorState } from "@/components/states";
import { useImpact } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { FRUSTRATION, IMPACT } from "@/lib/copy";
import { int, money, pct, ratioText } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Impact, ImpactCondition } from "@/lib/types";

const pText = (p: number) => (p < 0.001 ? "p < 0,001" : `p = ${p.toLocaleString("tr-TR", { maximumFractionDigits: 3 })}`);

/** The label of a condition, e.g. "Sinyal: öfkeli tıklama" (copy.ts IMPACT.conditions). */
export function conditionLabel(c: ImpactCondition, stepLabel?: (k: string) => string): string {
  if ("has_signal" in c) return IMPACT.conditions.has_signal(FRUSTRATION.signals[c.has_signal] ?? c.has_signal);
  if ("has_event" in c) return IMPACT.conditions.has_event(c.has_event);
  if ("page_prefix" in c) return IMPACT.conditions.page_prefix(c.page_prefix);
  if ("clicked" in c) return IMPACT.conditions.clicked(c.clicked.selector);
  if ("error_group" in c) return IMPACT.conditions.error_group(c.error_group);
  return IMPACT.conditions.dropped_before_step(stepLabel?.(c.dropped_before_step) ?? c.dropped_before_step);
}

/** The card's sentences from the API answer only (metrics.md, "Impact card"); no amount unless significant. */
export function ImpactBody({ d }: { d: Impact }) {
  const m = d.matched, o = d.others;
  return (
    <div className="space-y-3 text-sm" data-testid="impact-body">
      <p className="leading-relaxed">
        {IMPACT.matched(int(m.sessions), pct(m.rate, 1))} {IMPACT.others(pct(o.rate, 1), int(o.sessions))}{" "}
        {d.significant && d.p_value !== null
          ? <span className="font-medium" data-testid="impact-significant">{IMPACT.significant(pText(d.p_value))}</span>
          : <span className="font-medium" data-testid="impact-not-significant">{IMPACT.notSignificant}</span>}{" "}
        {d.loss && <span className="font-semibold text-danger" data-testid="impact-loss">{IMPACT.lossLine(money(d.loss.lost_money, d.loss.currency))}</span>}
      </p>
      <dl className="grid grid-cols-2 gap-2 text-xs">
        <div className={cn("rounded-lg border px-3 py-2", d.significant && d.direction === "worse" && "border-transparent bg-danger-subtle")}>
          <dt className="text-muted-foreground">{IMPACT.matchedLabel}</dt>
          <dd className="mt-0.5 text-base font-semibold tabular-nums">{pct(m.rate, 1)}</dd>
          <dd className="tabular-nums text-muted-foreground">{ratioText(m.goal_sessions, m.sessions)}</dd>
        </div>
        <div className="rounded-lg border px-3 py-2">
          <dt className="text-muted-foreground">{IMPACT.othersLabel}</dt>
          <dd className="mt-0.5 text-base font-semibold tabular-nums">{pct(o.rate, 1)}</dd>
          <dd className="tabular-nums text-muted-foreground">{ratioText(o.goal_sessions, o.sessions)}</dd>
        </div>
      </dl>
      {d.loss && (
        <p className="text-xs text-muted-foreground">
          {IMPACT.lossShare(pct(d.loss.share, 1))} {IMPACT.lossPerDay(money(d.loss.lost_per_day, d.loss.currency))}
        </p>
      )}
      {d.reason && (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground" data-testid="impact-reason">
          <Info className="mt-0.5 size-3.5 shrink-0" />{IMPACT.reasons[d.reason]}
        </p>
      )}
      {d.goal && <p className="text-xs text-muted-foreground">{IMPACT.goal(d.goal.name)}</p>}
      <p className="text-xs text-muted-foreground">{IMPACT.method}</p>
    </div>
  );
}

/** A small button that opens the impact card for one condition (signal, event, page, element, funnel drop). */
export function ImpactButton({ condition, adId, stepLabel, className, compact, label: labelOverride }: {
  condition: ImpactCondition; adId?: string | null; stepLabel?: (k: string) => string; className?: string; compact?: boolean;
  /** shown instead of the generic condition label (e.g. an error group's message) */
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  const f = useFilters();
  const q = useImpact(open ? condition : null, adId);
  const label = labelOverride ?? conditionLabel(condition, stepLabel);
  const sessionsHref = "has_signal" in condition ? f.href("/sessions", { signal: condition.has_signal, ...(adId ? { ad_id: adId } : {}) })
    : "error_group" in condition ? f.href("/sessions", { error_group: condition.error_group, ...(adId ? { ad_id: adId } : {}) }) : null;
  return (
    <>
      <button type="button" data-testid="impact-open" aria-label={`${IMPACT.open}: ${label}`} title={IMPACT.open}
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}
        className={cn("inline-flex items-center gap-1 rounded-md text-xs font-medium text-accent-text hover:underline [&>svg]:size-3.5",
          compact ? "p-1" : "px-1.5 py-0.5", className)}>
        <Scale />{!compact && IMPACT.open}
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-md" data-testid="impact-sheet" onClick={(e) => e.stopPropagation()}>
          <SheetHeader>
            <SheetTitle>{IMPACT.title}</SheetTitle>
            <SheetDescription>{label}</SheetDescription>
          </SheetHeader>
          <div className="space-y-4 px-4 pb-6">
            {q.isLoading && <p className="text-sm text-muted-foreground">{IMPACT.loading}</p>}
            {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
            {q.data && <ImpactBody d={q.data} />}
            {sessionsHref && (
              <Link href={sessionsHref} className="inline-flex items-center gap-1 text-sm font-medium text-accent-text hover:underline">
                {IMPACT.sessionsLink}<ArrowRight className="size-4" />
              </Link>
            )}
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
