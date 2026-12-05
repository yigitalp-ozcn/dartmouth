"use client";
import { cn } from "@/lib/utils";
import { int, pct } from "@/lib/format";
import type { Compare, CompareMetric } from "@/lib/types";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { T } from "@/lib/copy";
import { LowDataMark } from "@/components/rate-cell";

type Cell = { goal_sessions: number; sessions: number; rate: number; visitors?: number; events?: number; value?: number; low_data?: boolean;
  numerator?: number | null; denominator?: number | null; flag?: "below" | null };
// Totals are faded like cells when their own sessions are below 30 (`low_data` from the API).

function main(c: Cell, metric: CompareMetric) {
  if (metric === "visitors") return { big: int(c.visitors ?? 0), small: `${int(c.sessions)} oturum`, v: c.visitors ?? 0 };
  if (metric === "events") return { big: int(c.events ?? 0), small: `${int(c.sessions)} oturum`, v: c.events ?? 0 };
  // an empty population has rate 0 in the API; shown as "—" (metrics.md, "Rates carry their base")
  const num = c.numerator ?? c.goal_sessions, den = c.denominator ?? c.sessions;
  return { big: den ? pct(c.rate) : "—", small: `${int(num)} / ${int(den)}`, v: c.rate };
}

/** Heat table: accent-scale background by value, low_data cells faded. */
export function HeatTable({ data, metric, rowLabel, colLabel, onCell, whyFor }: {
  data: Compare; metric: CompareMetric; rowLabel: string; colLabel: string; onCell: ((row: string, col: string) => void) | null;
  /** a control shown on hover in a cell with enough data, e.g. the "Neden?" button */
  whyFor?: (row: { key: string; label: string }, col: { key: string; label: string }, value: string) => React.ReactNode;
}) {
  const cells = new Map(data.cells.map((c) => [`${c.row}\u0000${c.col}`, c as Cell & { row: string; col: string }]));
  const vals = data.cells.filter((c) => !c.low_data).map((c) => main(c as Cell, metric).v);
  const max = Math.max(...vals, 1e-9);
  const rt = new Map(data.row_totals.map((t) => [t.key, t as Cell]));
  const ct = new Map(data.col_totals.map((t) => [t.key, t as Cell]));
  const tot = main(data.total as Cell, metric);

  const bg = (v: number) => `color-mix(in oklab, var(--primary) ${Math.round(8 + 62 * Math.min(1, v / max))}%, var(--card))`;

  return (
    <div className="overflow-auto rounded-xl border bg-card shadow-sm">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead>
          <tr>
            <th className="sticky left-0 z-10 bg-card p-3 text-left text-xs font-medium text-muted-foreground">{rowLabel} ↓ · {colLabel} →</th>
            {data.cols.map((c) => <th key={c.key} className="min-w-32 p-3 text-center text-xs font-medium text-foreground">{c.label}</th>)}
            <th className="min-w-28 border-l p-3 text-center text-xs font-medium text-muted-foreground">Toplam</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.key}>
              <th className="sticky left-0 z-10 max-w-60 border-t bg-card p-3 text-left text-sm font-medium"><span className="line-clamp-2">{r.label}</span></th>
              {data.cols.map((c) => {
                const cell = cells.get(`${r.key}\u0000${c.key}`);
                if (!cell) return <td key={c.key} className="border-t p-1.5"><div className="rounded-lg p-3 text-center text-muted-foreground">—</div></td>;
                const m = main(cell, metric);
                const below = cell.flag === "below";
                const Tag = onCell ? "button" : "div";
                const body = (
                  <Tag type={onCell ? "button" : undefined} onClick={onCell ? () => onCell(r.key, c.key) : undefined}
                    data-flag={below ? "below" : undefined}
                    className={cn("w-full rounded-lg p-3 text-center transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      onCell && "hover:ring-2 hover:ring-primary/50",
                      cell.low_data && "opacity-45",
                      below && "ring-2 ring-red-600 ring-offset-1 ring-offset-card dark:ring-red-400")}
                    style={{ background: cell.low_data ? "var(--muted)" : bg(m.v) }}>
                    <span className="flex items-center justify-center gap-1 text-lg font-semibold leading-tight tabular-nums">{cell.low_data && <LowDataMark />}{m.big}</span>
                    <span className="block text-xs text-foreground/70 tabular-nums">{m.small}</span>
                  </Tag>
                );
                return (
                  <td key={c.key} className="group/cell relative border-t p-1.5">
                    {whyFor && !cell.low_data && cell.sessions > 0 && (
                      <span className="absolute right-2 top-2 z-10 rounded-md bg-card/90 opacity-0 shadow-sm transition group-hover/cell:opacity-100 focus-within:opacity-100">{whyFor(r, c, m.big)}</span>
                    )}
                    {cell.low_data
                      ? <Tooltip><TooltipTrigger render={<div />}>{body}</TooltipTrigger><TooltipContent>{T.lowDataTip}</TooltipContent></Tooltip>
                      : below ? <Tooltip><TooltipTrigger render={<div />}>{body}</TooltipTrigger><TooltipContent>{T.compareBelowTip}</TooltipContent></Tooltip>
                      : body}
                  </td>
                );
              })}
              <td className="border-l border-t p-1.5"><Total t={rt.get(r.key)} metric={metric} /></td>
            </tr>
          ))}
          <tr>
            <th className="sticky left-0 z-10 border-t bg-card p-3 text-left text-xs font-medium text-muted-foreground">Toplam</th>
            {data.cols.map((c) => <td key={c.key} className="border-t p-1.5"><Total t={ct.get(c.key)} metric={metric} /></td>)}
            <td className="border-l border-t p-1.5"><div className="p-3 text-center"><span className="block text-lg font-semibold tabular-nums">{tot.big}</span><span className="block text-xs text-muted-foreground tabular-nums">{tot.small}</span></div></td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function Total({ t, metric }: { t?: Cell; metric: CompareMetric }) {
  if (!t) return <div className="p-3 text-center text-muted-foreground">—</div>;
  const m = main(t, metric);
  return <div className={cn("p-3 text-center", t.low_data && "opacity-60")}><span className="flex items-center justify-center gap-1 font-semibold tabular-nums">{t.low_data && <LowDataMark />}{m.big}</span><span className="block text-xs text-muted-foreground tabular-nums">{m.small}</span></div>;
}

/** Legend under the comparison (design.md, "Rates with their base"). */
export function HeatLegend({ metric }: { metric: CompareMetric }) {
  return (
    <div data-testid="compare-legend" className="space-y-1.5 rounded-lg border bg-card px-3 py-2.5 text-xs text-muted-foreground">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
        <span className="inline-flex items-center gap-2">
          <span className="h-2.5 w-24 rounded-sm" style={{ background: "linear-gradient(90deg, color-mix(in oklab, var(--primary) 8%, var(--card)), color-mix(in oklab, var(--primary) 70%, var(--card)))" }} />
          {metric === "conversion" ? T.compareLegendScale : metric === "reach" ? T.compareLegendReach : "Renk: değer, açıktan koyuya artar."}
        </span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm bg-muted opacity-60" /><LowDataMark />{T.compareLegendLow}</span>
        {(metric === "conversion" || metric === "reach") && <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm ring-2 ring-red-600" />{T.compareLegendBelow}</span>}
      </div>
      {(metric === "conversion" || metric === "reach") && <p data-testid="compare-pattern" className="font-medium text-foreground/80">{T.comparePattern}</p>}
      <p>{T.compareLegendCells}</p>
    </div>
  );
}
