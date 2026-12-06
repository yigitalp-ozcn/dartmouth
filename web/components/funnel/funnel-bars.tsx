"use client";
import { FUNNEL } from "@/lib/copy";
import Link from "next/link";
import { ArrowRight, ChevronsDown, GitFork } from "lucide-react";
import { cn } from "@/lib/utils";
import { int, pct, ratioText } from "@/lib/format";
import type { FunnelStep } from "@/lib/types";
import { LowDataMark } from "@/components/rate-cell";

/** The largest step-to-step drop, only among transitions with enough sessions before them (`low_data` false,
 *  i.e. at least 30; metrics.md). Null when every transition is low on data. */
export function biggestDrop(steps: FunnelStep[]) {
  let best: { from: FunnelStep; to: FunnelStep; drop: number } | null = null;
  for (let i = 1; i < steps.length; i++) {
    const drop = 1 - steps[i].rate_prev;
    if (steps[i].low_data || steps[i - 1].count <= 0) continue;
    if (!best || drop > best.drop) best = { from: steps[i - 1], to: steps[i], drop };
  }
  return best;
}

/** Horizontal step bars; the drop between two steps is a link to the sessions that fell off there. */
export function FunnelBars({ steps, hrefFor, highlightKey, whyFor, nextFor }: { steps: FunnelStep[]; hrefFor?: (prev: FunnelStep, step: FunnelStep) => string; highlightKey?: string;
  /** "Sonra nereye?": the Yollar tab anchored at this step (design.md, "Yollar") */
  nextFor?: (step: FunnelStep) => string;
  /** a control after the drop line, e.g. the "Neden?" button */
  whyFor?: (prev: FunnelStep, step: FunnelStep, drop: number) => React.ReactNode }) {
  const max = Math.max(steps[0]?.count ?? 1, 1);
  return (
    <div>
      {steps.map((s, i) => {
        const prev = steps[i - 1];
        const drop = prev ? 1 - s.rate_prev : 0;
        const worst = highlightKey === s.key;
        return (
          <div key={s.key}>
            {prev && <div className="my-1 ml-[7.5rem] flex items-center gap-1">{(
              hrefFor ? (
                <Link href={hrefFor(prev, s)} title={FUNNEL.droppedSessions} className={cn("group flex items-center gap-1.5 rounded-md px-2 py-1 text-xs transition hover:bg-muted", worst ? "font-semibold text-accent-text" : "text-muted-foreground")}>
                  <ChevronsDown className="size-3.5" /><span className="tabular-nums">{FUNNEL.dropped(pct(drop))}</span>
                  {s.low_data && <LowDataMark />}
                  <span className="hidden items-center gap-1 text-accent-text group-hover:flex">{FUNNEL.droppedLink}<ArrowRight className="size-3" /></span>
                </Link>
              ) : (
                <div className={cn("flex items-center gap-1.5 px-2 py-1 text-xs", worst ? "font-semibold text-accent-text" : "text-muted-foreground")}><ChevronsDown className="size-3.5" /><span className="tabular-nums">{FUNNEL.dropped(pct(drop))}</span>{s.low_data && <LowDataMark />}</div>
              )
            )}{whyFor && s.prev_count > 0 && !s.low_data && whyFor(prev, s, drop)}</div>}
            <div className="flex items-center gap-4">
              <div className="w-[6.5rem] shrink-0 text-sm font-medium">{s.name}
                {nextFor && s.count > 0 && (
                  <Link href={nextFor(s)} data-testid="funnel-next-paths" data-step={s.key} title={FUNNEL.nextPathsTitle}
                    className="mt-0.5 flex w-fit items-center gap-1 rounded text-[11px] font-normal text-muted-foreground transition hover:text-accent-text">
                    <GitFork aria-hidden className="size-3" />{FUNNEL.nextPaths}
                  </Link>
                )}
              </div>
              <div className="relative h-11 flex-1 rounded-lg bg-muted/60">
                <div className={cn("h-full rounded-lg bg-chart-1 transition-all", worst ? "opacity-100" : "opacity-80")} style={{ width: `${Math.max((s.count / max) * 100, s.count > 0 ? 1.5 : 0)}%` }} />
              </div>
              <div className={cn("w-56 shrink-0 text-right tabular-nums", s.low_data && i > 0 && "opacity-60")}>
                <span className="text-lg font-semibold">{int(s.count)}</span>
                <span className="block text-xs text-muted-foreground">{i === 0 ? FUNNEL.firstStep
                  : FUNNEL.ofPrev(s.prev_count ? pct(s.rate_prev) : "—", steps[0]?.count ? pct(s.rate_first) : "—")}</span>
                {i > 0 && <span data-testid="funnel-base" className="block text-[11px] text-muted-foreground">{ratioText(s.count, s.prev_count)}</span>}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
