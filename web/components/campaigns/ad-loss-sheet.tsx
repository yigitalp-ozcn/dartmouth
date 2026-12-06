"use client";
import Link from "next/link";
import { ArrowRight, Info } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { INSIGHTS } from "@/lib/copy";
import { int, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MetaAdRow } from "@/lib/types";

const dec = (n: number | null) => (n === null ? "—" : n.toLocaleString("tr-TR", { maximumFractionDigits: 2 }));

function Step({ n, label, value, hint, strong }: { n: number; label: string; value: string; hint?: string; strong?: boolean }) {
  return (
    <li className={cn("flex items-start gap-3 rounded-lg border px-3 py-2.5", strong && "border-transparent bg-danger-subtle")}>
      <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-[11px] font-medium">{n}</span>
      <div className="min-w-0 flex-1">
        <div className="text-xs text-muted-foreground">{label}</div>
        {hint && <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">{hint}</div>}
      </div>
      <div className={cn("text-right tabular-nums", strong ? "text-base font-semibold text-danger" : "font-medium")}>{value}</div>
    </li>
  );
}

/** Lost money for one ad, step by step (contracts/metrics.md, "Lost money"). */
export function AdLossSheet({ ad, days, currency, costOk, sessionsHref, onClose }: {
  ad: MetaAdRow | null; days: number; currency: string | null; costOk: boolean; sessionsHref: string; onClose: () => void;
}) {
  const note = !ad ? null
    : !costOk ? INSIGHTS.costHiddenCell
    : ad.loss_status !== "ok" ? INSIGHTS.status[ad.loss_status ?? ""] ?? null
    : ad.goal_sessions === 0 ? INSIGHTS.sheetZeroGoals
    : ad.lost_money === 0 ? INSIGHTS.sheetBetter : null;
  return (
    <Sheet open={!!ad} onOpenChange={(o) => { if (!o) onClose(); }}>
      <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-md">
        {ad && (
          <>
            <SheetHeader>
              <SheetTitle>{INSIGHTS.sheetTitle}</SheetTitle>
              <SheetDescription>{ad.name ?? ad.id}</SheetDescription>
            </SheetHeader>
            <div className="space-y-4 px-4 pb-6">
              <ol className="space-y-2">
                <Step n={1} label={INSIGHTS.sheetSessions} value={int(ad.sessions)} />
                <Step n={2} label={INSIGHTS.sheetGoals} value={int(ad.goal_sessions)} />
                <Step n={3} label={INSIGHTS.sheetBaseline} value={pct(ad.baseline_cvr, 2)}
                  hint={ad.baseline_cvr !== null ? INSIGHTS.baselineOf(int(ad.baseline_goals), int(ad.baseline_sessions)) : undefined} />
                <Step n={4} label={INSIGHTS.sheetExpected} value={dec(ad.expected_goals)}
                  hint={ad.baseline_cvr !== null ? INSIGHTS.sheetExpectedHint(int(ad.sessions), pct(ad.baseline_cvr, 2)) : undefined} />
                <Step n={5} label={INSIGHTS.sheetSpend} value={money(ad.spend, currency)} />
                <Step n={6} label={INSIGHTS.sheetLost} value={money(ad.lost_money, currency)} strong={!!ad.lost_money}
                  hint={ad.lost_money !== null && ad.expected_goals ? INSIGHTS.sheetLostHint(money(ad.spend, currency), int(ad.goal_sessions), dec(ad.expected_goals)) : undefined} />
                <Step n={7} label={INSIGHTS.sheetPerDay(days)} value={money(ad.lost_per_day, currency)} />
              </ol>
              {note && <p className="flex items-start gap-1.5 text-xs text-muted-foreground"><Info className="mt-0.5 size-3.5 shrink-0" />{note}</p>}
              <p className="text-xs text-muted-foreground">{INSIGHTS.oneLiner}</p>
              <Link href={sessionsHref} className="inline-flex items-center gap-1 text-sm font-medium text-accent-text hover:underline">
                {INSIGHTS.sheetSessionsLink}<ArrowRight className="size-4" />
              </Link>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
