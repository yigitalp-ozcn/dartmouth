"use client";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { cn } from "@/lib/utils";
import { deltaPct } from "@/lib/format";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { T } from "@/lib/copy";

/** Green for up, red for down (design: red only for negative deltas). `invert` flips meaning (e.g. cost). */
export function DeltaBadge({ pct, prev, invert, className }: { pct: number | null | undefined; prev?: string; invert?: boolean; className?: string }) {
  if (pct === null || pct === undefined) return <span className="text-xs text-muted-foreground">—</span>;
  const up = pct > 0.0005, down = pct < -0.0005;
  const good = invert ? down : up, bad = invert ? up : down;
  const Icon = up ? ArrowUpRight : down ? ArrowDownRight : Minus;
  const badge = (
    <span className={cn("inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-xs font-medium tabular-nums",
      good && "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400",
      bad && "bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-400",
      !good && !bad && "bg-muted text-muted-foreground", className)}>
      <Icon className="size-3" />{deltaPct(pct)}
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
