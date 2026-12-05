"use client";
import { cn } from "@/lib/utils";
import { DeltaBadge } from "./delta-badge";

export function KpiCard({ label, value, delta, prev, invert, selected, onClick, className, hint }: {
  label: string; value: React.ReactNode; delta?: number | null; prev?: string; invert?: boolean; selected?: boolean; onClick?: () => void; className?: string; hint?: React.ReactNode;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      aria-pressed={onClick ? !!selected : undefined}
      className={cn(
        "rounded-xl border bg-card p-4 text-left shadow-sm transition",
        onClick && "cursor-pointer hover:border-primary/40 hover:shadow-md focus-visible:outline-2 focus-visible:outline-ring",
        selected && "border-primary ring-2 ring-primary/20",
        className,
      )}
    >
      <div className="text-xs font-medium text-muted-foreground">{label}</div>
      <div className="mt-1.5 flex items-end justify-between gap-2">
        <div className="text-3xl font-semibold tabular-nums leading-none tracking-tight">{value}</div>
        {delta !== undefined && <DeltaBadge pct={delta} prev={prev} invert={invert} />}
      </div>
      {hint && <div className="mt-2 text-xs text-muted-foreground">{hint}</div>}
    </Tag>
  );
}
