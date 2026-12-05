"use client";
import { cn } from "@/lib/utils";
import { int, pct } from "@/lib/format";
import { T } from "@/lib/copy";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** Small "Az veri" mark with the one tooltip text (design.md, "Rates with their base"). */
export function LowDataMark({ className }: { className?: string }) {
  return (
    <Tooltip>
      <TooltipTrigger render={<span data-testid="low-data-mark" className={cn("inline-flex cursor-default items-center rounded bg-amber-500/15 px-1 text-[10px] font-medium leading-4 text-amber-800 dark:text-amber-300", className)} />}>
        {T.lowData}
      </TooltipTrigger>
      <TooltipContent>{T.lowDataTip}</TooltipContent>
    </Tooltip>
  );
}

/** A rate with its base: "%2,1" over a small grey "14 / 662". Zero denominator shows "—" with a tooltip;
 *  `lowData` fades the cell and adds the "Az veri" mark. */
export function RateCell({ num, den, rate, lowData, align = "right", fade = true, className }: {
  num: number; den: number; rate?: number | null; lowData?: boolean; align?: "left" | "right";
  /** false when the whole row is already faded (LOW_ROW) */
  fade?: boolean; className?: string;
}) {
  const value = den ? pct(rate ?? num / den) : null;
  return (
    <span data-testid="rate-cell" className={cn("inline-flex flex-col leading-tight", align === "right" ? "items-end" : "items-start", lowData && fade && "opacity-60", className)}>
      <span className="inline-flex items-center gap-1 tabular-nums">
        {lowData && <LowDataMark />}
        {value ?? (
          <Tooltip>
            <TooltipTrigger render={<span className="cursor-default text-muted-foreground" />}>—</TooltipTrigger>
            <TooltipContent>{T.noBaseTip}</TooltipContent>
          </Tooltip>
        )}
      </span>
      <span className="text-[11px] tabular-nums text-muted-foreground">{int(num)} / {int(den)}</span>
    </span>
  );
}

/** Row class for a table row with `low_data` (design.md): faded, like a low-data cell. */
export const LOW_ROW = "opacity-60";
