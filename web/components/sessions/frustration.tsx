"use client";
import { Gauge } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { ImpactButton } from "@/components/impact/impact-button";
import { FRUSTRATION } from "@/lib/copy";
import type { FrustrationSignal, SessionDetail, SessionRow } from "@/lib/types";

const FRUSTRATED_MIN = 30; // metrics.md, "Frustration score"
const label = (k: string) => FRUSTRATION.signals[k] ?? k;

/** Score cell for the session list: number + tone; the breakdown in the title. */
export function FrustrationScore({ score, signals }: { score: number | null; signals: SessionRow["frustration_signals"] }) {
  if (score === null) return <span className="text-muted-foreground" title={FRUSTRATION.notScored}>—</span>;
  const lines = Object.entries(signals ?? {}).sort((a, b) => (b[1]?.points ?? 0) - (a[1]?.points ?? 0))
    .map(([k, v]) => FRUSTRATION.line(v!.count, label(k), v!.points));
  const tone = score >= FRUSTRATED_MIN ? "danger" : score > 0 ? "warning" : "neutral";
  return (
    <span title={[FRUSTRATION.scoreTitle(score), ...lines].join("\n")} data-testid="frustration-score">
      <StatusBadge tone={tone}>{score}</StatusBadge>
    </span>
  );
}

/** Session detail: score and the signal breakdown, each signal with its impact card. */
export function FrustrationPanel({ d }: { d: SessionDetail }) {
  const fr = d.frustration;
  if (!fr) return null;
  return (
    <section className="rounded-xl border bg-card p-3" data-testid="frustration-panel">
      <h2 className="mb-2 flex items-center gap-2 px-2 text-sm font-semibold">
        <Gauge className="size-4 text-muted-foreground" />{FRUSTRATION.detailTitle}
        {fr.score !== null && <StatusBadge tone={fr.score >= FRUSTRATED_MIN ? "danger" : fr.score > 0 ? "warning" : "neutral"}>{FRUSTRATION.scoreTitle(fr.score)}</StatusBadge>}
      </h2>
      {fr.score === null && <p className="px-2 text-sm text-muted-foreground">{FRUSTRATION.notScored}</p>}
      {fr.score !== null && fr.signals.length === 0 && <p className="px-2 text-sm text-muted-foreground">{FRUSTRATION.detailNone}</p>}
      {fr.signals.length > 0 && (
        <ul className="divide-y">
          {fr.signals.map((s) => (
            <li key={s.kind} className="flex items-center gap-3 px-2 py-2 text-sm" data-testid="frustration-signal" data-kind={s.kind}>
              <span className="min-w-0 flex-1">
                <span className="tabular-nums">{s.count} × {label(s.kind)}</span>
                <span className="block text-xs text-muted-foreground">{FRUSTRATION.signalHints[s.kind]}</span>
              </span>
              <span className="font-medium tabular-nums">{FRUSTRATION.points(s.points)}</span>
              <ImpactButton condition={{ has_signal: s.kind as FrustrationSignal }} adId={d.ad_id} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
