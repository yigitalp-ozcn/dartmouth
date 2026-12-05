"use client";
import { cn } from "@/lib/utils";
import { int, pct } from "@/lib/format";
import type { Compare, CompareMetric } from "@/lib/types";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { T } from "@/lib/copy";

type Cell = { goal_sessions: number; sessions: number; rate: number; visitors?: number; events?: number; value?: number; low_data?: boolean };

function main(c: Cell, metric: CompareMetric) {
  if (metric === "visitors") return { big: int(c.visitors ?? 0), small: `${int(c.sessions)} oturum`, v: c.visitors ?? 0 };
  if (metric === "events") return { big: int(c.events ?? 0), small: `${int(c.sessions)} oturum`, v: c.events ?? 0 };
  return { big: pct(c.rate), small: `${int(c.goal_sessions)} / ${int(c.sessions)}`, v: c.rate };
}

/** Heat table: accent-scale background by value, low_data cells faded. */
export function HeatTable({ data, metric, rowLabel, colLabel, onCell }: {
  data: Compare; metric: CompareMetric; rowLabel: string; colLabel: string; onCell: (row: string, col: string) => void;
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
                const body = (
                  <button type="button" onClick={() => onCell(r.key, c.key)}
                    className={cn("w-full rounded-lg p-3 text-center transition hover:ring-2 hover:ring-primary/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      cell.low_data && "opacity-45")}
                    style={{ background: cell.low_data ? "var(--muted)" : bg(m.v) }}>
                    <span className="block text-lg font-semibold leading-tight tabular-nums">{m.big}</span>
                    <span className="block text-xs text-foreground/70 tabular-nums">{m.small}</span>
                  </button>
                );
                return (
                  <td key={c.key} className="border-t p-1.5">
                    {cell.low_data
                      ? <Tooltip><TooltipTrigger render={<div />}>{body}</TooltipTrigger><TooltipContent>{T.lowDataCell}</TooltipContent></Tooltip>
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
  return <div className="p-3 text-center"><span className="block font-semibold tabular-nums">{m.big}</span><span className="block text-xs text-muted-foreground tabular-nums">{m.small}</span></div>;
}
