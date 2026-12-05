"use client";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { cn } from "@/lib/utils";
import { deltaPct, deltaPoints } from "@/lib/format";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { T } from "@/lib/copy";

/** Change against the previous period (metrics.md, "Change"): counts use `pct` (relative), rates use `pp`
 *  (points). Green for up, red for down; `invert` flips meaning (e.g. cost). Null -> "önceki dönemde veri yok". */
export function DeltaBadge({ pct, pp, prev, invert, caption, className }: {
  pct?: number | null; pp?: number | null; prev?: string; invert?: boolean;
  /** show "öncekine göre" after a relative change */
  caption?: boolean; className?: string;
}) {
  const isPp = pp !== undefined;
  const v = isPp ? pp : pct;
  if (v === null || v === undefined) return <span data-testid="delta-none" className="text-xs text-muted-foreground">{T.noPrev}</span>;
  const eps = isPp ? 0.00005 : 0.0005;
  const up = v > eps, down = v < -eps;
  const good = invert ? down : up, bad = invert ? up : down;
  const Icon = up ? ArrowUpRight : down ? ArrowDownRight : Minus;
  const text = isPp ? T.points(deltaPoints(v)) : deltaPct(v);
  const badge = (
    <span data-testid="delta" className="inline-flex items-center gap-1.5">
      <span className={cn("inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-xs font-medium tabular-nums",
        good && "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400",
        bad && "bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-400",
        !good && !bad && "bg-muted text-muted-foreground", className)}>
        <Icon className="size-3" />{text}
      </span>
      {caption && !isPp && <span className="text-xs text-muted-foreground">öncekine göre</span>}
    </span>
  );
  if (!prev) return badge;
  return (
    <Tooltip>
      <TooltipTrigger render={<span className="cursor-default" />}>{badge}</TooltipTrigger>
      <TooltipContent>{T.prevPeriod}: {prev}</TooltipContent>
    </Tooltip>
  );
}

/** Small change line under a number in a table cell (Meta tree compare mode). */
export function DeltaLine({ cur, prev, rate, invert }: { cur: number | null; prev: number | null | undefined; rate?: boolean; invert?: boolean }) {
  if (cur === null || prev === null || prev === undefined) return <span className="block text-[11px] text-muted-foreground">—</span>;
  const d = rate ? cur - prev : prev ? (cur - prev) / prev : null;
  if (d === null) return <span className="block text-[11px] text-muted-foreground" title={T.noPrev}>yeni</span>;
  const up = d > (rate ? 0.00005 : 0.0005), down = d < -(rate ? 0.00005 : 0.0005);
  const good = invert ? down : up, bad = invert ? up : down;
  return (
    <span data-testid="delta-line" className={cn("block text-[11px] tabular-nums", good ? "text-emerald-600 dark:text-emerald-400" : bad ? "text-red-600 dark:text-red-400" : "text-muted-foreground")}>
      {rate ? T.points(deltaPoints(d)) : deltaPct(d)}
    </span>
  );
}
