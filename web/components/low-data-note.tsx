"use client";
import { TriangleAlert } from "lucide-react";
import { T } from "@/lib/copy";
import { cn } from "@/lib/utils";

/** The one "Az veri" note every screen uses when its population has fewer than 30 sessions (metrics.md). */
export function LowDataNote({ sessions, children, className }: { sessions?: number; children?: React.ReactNode; className?: string }) {
  return (
    <div role="note" className={cn("flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-900 dark:text-amber-200", className)}>
      <TriangleAlert className="mt-0.5 size-4 shrink-0" />
      <div><b className="font-semibold">{T.lowData}.</b> {children ?? T.lowDataBody(sessions)}</div>
    </div>
  );
}
