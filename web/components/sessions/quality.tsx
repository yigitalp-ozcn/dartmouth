"use client";
import { Sparkles } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { QUALITY } from "@/lib/copy";
import { int } from "@/lib/format";
import type { QualityReason, SessionDetail } from "@/lib/types";

const COUNT_FEATURES = new Set(["pages", "custom_events", "clicks", "frustration"]);

/** A reason's value as people read it (metrics.md, "Visitor quality score"; flags carry no value). */
function reasonValue(r: QualityReason): string {
  if (r.value === null || r.value === undefined) return "";
  if (r.feature === "max_scroll") return `%${int(r.value)}`;
  if (r.feature === "first_interaction_s") return `${int(r.value)} sn`;
  if (COUNT_FEATURES.has(r.feature)) return int(r.value);
  return "";
}

export const reasonText = (r: QualityReason) => QUALITY.reasonLine(r.direction, r.label, reasonValue(r));

/** Score cell: 0-100, green when qualified, muted below the threshold, "—" when not scored; reasons in the title. */
export function QualityScore({ score, qualified, reasons, version }: {
  score: number | null | undefined; qualified: boolean | null | undefined; reasons?: QualityReason[]; version?: number | null;
}) {
  if (score === null || score === undefined) return <span className="text-muted-foreground" title={QUALITY.notScored}>—</span>;
  const n = Math.round(score * 100);
  const title = [QUALITY.scoreTitle(n), QUALITY.modeShort(version ? "learned" : "simple", version ?? 0),
    qualified ? QUALITY.qualified : QUALITY.notQualified, ...(reasons ?? []).map(reasonText)].join("\n");
  return (
    <span title={title} data-testid="quality-score" data-qualified={qualified ? "true" : "false"}>
      <StatusBadge tone={qualified ? "success" : "neutral"}>{n}</StatusBadge>
    </span>
  );
}

/** Session detail: score, mode and the three reasons as + / − chips. */
export function QualityPanel({ d }: { d: SessionDetail }) {
  const q = d.quality;
  return (
    <section className="rounded-xl border bg-card p-3" data-testid="quality-panel">
      <h2 className="mb-2 flex flex-wrap items-center gap-2 px-2 text-sm font-semibold">
        <Sparkles className="size-4 text-muted-foreground" />{QUALITY.detailTitle}
        {q && <StatusBadge tone={q.qualified ? "success" : "neutral"}>{QUALITY.scoreTitle(Math.round(q.score * 100))}</StatusBadge>}
        {q && <span className="text-xs font-normal text-muted-foreground">{QUALITY.modeShort(q.mode, q.model_version)} · {q.qualified ? QUALITY.qualified : QUALITY.notQualified}</span>}
      </h2>
      {!q && <p className="px-2 text-sm text-muted-foreground">{QUALITY.notScored}</p>}
      {q && q.reasons.length > 0 && (
        <ul className="flex flex-wrap gap-1.5 px-2" aria-label={QUALITY.reasons}>
          {q.reasons.map((r) => (
            <li key={r.feature} data-testid="quality-reason" data-direction={r.direction === "+" ? "plus" : "minus"}
              className={r.direction === "+" ? "rounded-md bg-success-subtle px-2 py-0.5 text-xs text-success" : "rounded-md bg-danger-subtle px-2 py-0.5 text-xs text-danger"}>
              {reasonText(r)}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 px-2 text-xs text-muted-foreground">{QUALITY.detailHint}</p>
    </section>
  );
}
