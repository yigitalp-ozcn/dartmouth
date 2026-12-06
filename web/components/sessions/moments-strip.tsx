"use client";
import { MOMENTS } from "@/lib/copy";
import { clock } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MomentKind, SessionMoment } from "@/lib/types";

/** Marker colours per kind (design.md, "Faz 2 additions"). */
export const MOMENT_COLOR: Record<MomentKind, string> = {
  frustration: "bg-danger", error: "bg-warning", goal: "bg-success", cart: "bg-accent", page: "bg-subtle-foreground",
};

/** Jump target for "Sadece önemli anlar": 1 s before the next marker when it is more than 4 s ahead (metrics.md). */
export function nextSkip(moments: SessionMoment[], curMs: number): number | null {
  const next = moments.find((m) => m.t_ms > curMs);
  if (!next) return null;
  return next.t_ms - curMs > 4000 ? next.t_ms - 1000 : null;
}

/** A horizontal strip under the player: one marker per moment, click to seek; plus the "only moments" switch. */
export function MomentsStrip({ moments, durationMs, currentMs, onSeek, onlyMoments, onOnlyMoments }: {
  moments: SessionMoment[]; durationMs: number; currentMs?: number; onSeek: (ms: number) => void;
  onlyMoments: boolean; onOnlyMoments: (v: boolean) => void;
}) {
  const span = Math.max(durationMs, ...moments.map((m) => m.t_ms), 1);
  const kinds = Array.from(new Set(moments.map((m) => m.kind)));
  return (
    <div className="mt-3 rounded-xl border bg-card px-4 py-3" data-testid="moments-strip">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <h2 className="text-sm font-semibold">{MOMENTS.title}</h2>
        <ul className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
          {kinds.map((k) => <li key={k} className="inline-flex items-center gap-1.5"><span aria-hidden className={cn("size-2 rounded-full", MOMENT_COLOR[k])} />{MOMENTS.kinds[k]}</li>)}
        </ul>
        <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-xs font-medium" title={MOMENTS.onlyImportantHint}>
          <input type="checkbox" className="accent-[var(--accent)]" checked={onlyMoments} disabled={!moments.length}
            onChange={(e) => onOnlyMoments(e.target.checked)} data-testid="moments-only" />
          {MOMENTS.onlyImportant}
        </label>
      </div>
      {!moments.length ? <p className="mt-2 text-xs text-muted-foreground">{MOMENTS.none}</p> : (
        <div className="relative mt-3 h-6">
          <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-muted" />
          {currentMs != null && (
            <div className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-accent/40" style={{ width: `${Math.min(100, (currentMs / span) * 100)}%` }} />
          )}
          {moments.map((m, i) => (
            <button key={`${m.t_ms}-${i}`} type="button" data-testid="moment-marker" data-kind={m.kind}
              aria-label={MOMENTS.at(clock(m.t_ms), `${MOMENTS.kinds[m.kind]}: ${m.label}`)} title={MOMENTS.at(clock(m.t_ms), m.label)}
              onClick={() => onSeek(m.t_ms)}
              className={cn("absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-card transition-transform hover:scale-150 focus-visible:scale-150 focus-visible:outline-none focus-visible:ring-accent",
                MOMENT_COLOR[m.kind], m.kind === "page" && "size-2")}
              style={{ left: `${(m.t_ms / span) * 100}%` }} />
          ))}
        </div>
      )}
    </div>
  );
}
