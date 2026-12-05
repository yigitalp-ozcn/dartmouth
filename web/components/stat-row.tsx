import { cn } from "@/lib/utils";

export function StatRow({ label, value, sub, emphasis, className }: { label: string; value: React.ReactNode; sub?: React.ReactNode; emphasis?: boolean; className?: string }) {
  return (
    <div className={cn("flex items-baseline justify-between gap-3 py-2.5", className)}>
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-right">
        <span className={cn("tabular-nums font-semibold", emphasis ? "text-xl text-primary" : "text-base")}>{value}</span>
        {sub && <span className="block text-xs text-muted-foreground">{sub}</span>}
      </span>
    </div>
  );
}
