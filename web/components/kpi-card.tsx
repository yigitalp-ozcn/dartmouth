"use client";
import { cn } from "@/lib/utils";
import { Eyebrow } from "./eyebrow";
import { DeltaBadge } from "./delta-badge";

/** `delta` = relative change (counts), `deltaPp` = point difference (rates); pass one of them. */
export function KpiCard({ label, value, delta, deltaPp, prev, invert, selected, onClick, className, hint, base, action }: {
  label: string; value: React.ReactNode; delta?: number | null; deltaPp?: number | null; prev?: string; invert?: boolean;
  selected?: boolean; onClick?: () => void; className?: string; hint?: React.ReactNode;
  /** small grey line under the value, e.g. "14 / 662" */
  base?: React.ReactNode;
  /** small control at the top right, e.g. the "Neden?" button (not with onClick: no nested buttons) */
  action?: React.ReactNode;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      aria-pressed={onClick ? !!selected : undefined}
      className={cn(
        "rounded-xl border bg-card p-5 text-left transition-colors duration-150",
        onClick && "cursor-pointer hover:border-border-strong",
        selected && "border-accent ring-2 ring-accent/40",
        className,
      )}
    >
      <div className="flex min-h-5 items-start justify-between gap-2"><Eyebrow>{label}</Eyebrow>{!onClick && action}</div>
      <div className="mt-2.5 text-[36px] font-normal tabular-nums leading-[1.05] tracking-[-0.03em]">{value}</div>
      {base && <div data-testid="kpi-base" className="mt-1 text-[11px] tabular-nums text-muted-foreground">{base}</div>}
      {deltaPp !== undefined
        ? <div className="mt-2"><DeltaBadge pp={deltaPp} prev={prev} invert={invert} /></div>
        : delta !== undefined && <div className="mt-2"><DeltaBadge pct={delta} prev={prev} invert={invert} caption /></div>}
      {hint && <div className="mt-2 text-xs text-muted-foreground">{hint}</div>}
    </Tag>
  );
}
