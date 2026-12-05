"use client";
import { TriangleAlert } from "lucide-react";
import { AlertBox } from "@/components/alert-box";
import { T } from "@/lib/copy";

/** The one "Az veri" note every screen uses when its population has fewer than 30 sessions (metrics.md). */
export function LowDataNote({ sessions, children, className }: { sessions?: number; children?: React.ReactNode; className?: string }) {
  return (
    <AlertBox role="note" tone="warning" icon={<TriangleAlert />} className={className}>
      <b className="font-semibold">{T.lowData}.</b> {children ?? T.lowDataBody(sessions)}
    </AlertBox>
  );
}
