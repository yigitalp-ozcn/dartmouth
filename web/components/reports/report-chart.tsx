"use client";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis, Legend } from "recharts";
import { useFilters } from "@/lib/filters";
import { consentMark, markLabelPosition } from "@/lib/consent";
import { ConsentChangeNote } from "@/components/overview-chart";
import { dateShort, int, pct } from "@/lib/format";
import type { ReportMeasure, ReportResult } from "@/lib/types";
import { CHART_ANNOTATION, CHART_GRID, CHART_SERIES, CHART_TICK, CHART_TOOLTIP_STYLE } from "@/lib/chart-colors";
import type { ChartKind } from "./spec";
import { T, UI } from "@/lib/copy";
import { PARTIAL_DASH, splitPartial } from "@/lib/partial";

const COLORS = CHART_SERIES;
const tick = CHART_TICK;

export function fmtMeasure(m: ReportMeasure, v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (m === "cvr") return pct(v);
  if (m === "events_per_session" || m === "avg_prop" || m === "sum_prop")
    return v.toLocaleString("tr-TR", { maximumFractionDigits: m === "sum_prop" ? 0 : 2 });
  return int(v);
}

/** Chart data for the first measure: categories (total) or a time series, one line per breakdown value (top 6). */
export function shape(res: ReportResult, measure: ReportMeasure) {
  const label = (r: ReportResult["rows"][number]) => r.labels.join(" · ") || "Toplam";
  const hasDate = res.rows.some((r) => r.date);
  if (!hasDate) {
    return { kind: "cat" as const, series: ["value"], labels: {} as Record<string, string>,
      rows: res.rows.map((r) => ({ name: label(r), value: r.values[measure] ?? 0 })) };
  }
  const totals = new Map<string, number>();
  for (const r of res.rows) totals.set(label(r), (totals.get(label(r)) ?? 0) + Number(r.values[measure] ?? 0));
  const groups = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k]) => k);
  const keys = new Map(groups.map((g, i) => [g, `series${i}`]));
  const byDate = new Map<string, Record<string, number | string>>();
  for (const r of res.rows) {
    const point = byDate.get(r.date!) ?? { name: r.date! };
    const k = keys.get(label(r));
    if (k) point[k] = Number(r.values[measure] ?? 0);
    byDate.set(r.date!, point);
  }
  return { kind: "time" as const, series: [...keys.values()], labels: Object.fromEntries(groups.map((g, i) => [`series${i}`, g])),
    rows: [...byDate.values()].sort((a, b) => String(a.name).localeCompare(String(b.name))) };
}

export function ReportChart({ res, measure, kind, label }: { res: ReportResult; measure: ReportMeasure; kind: Exclude<ChartKind, "table">; label: string }) {
  const s = shape(res, measure);
  const isTime = s.kind === "time";
  const multi = s.series.length > 1 || s.series[0] !== "value";
  const site = useFilters().siteObj;
  const mark = isTime && site ? consentMark(site.consent_mode_changed_at, site.timezone, s.rows.map((r) => String(r.name))) : null;
  // design.md "Unfinished today": the last day/week contains today -> dashed tail (lines) or a hatched bar
  const partial = isTime && res.meta.partial_today && s.rows.length > 0;
  const lineRows = kind === "line" ? splitPartial(s.rows as Record<string, unknown>[], s.series, partial) : s.rows;
  const common = { data: lineRows as Record<string, unknown>[], margin: { top: 6, right: 8, left: -8, bottom: 0 } };
  const lastIndex = s.rows.length - 1;
  const axes = (
    <>
      <CartesianGrid vertical={false} stroke={CHART_GRID} />
      <XAxis dataKey="name" tickLine={false} axisLine={false} tick={tick} minTickGap={20} interval={isTime ? "preserveStartEnd" : 0}
        tickFormatter={(v) => (isTime ? dateShort(String(v)) : String(v).length > 22 ? String(v).slice(0, 21) + "…" : String(v))} />
      <YAxis allowDecimals={measure === "cvr" || measure === "avg_prop" || measure === "events_per_session"} tickLine={false} axisLine={false} tick={tick}
        tickFormatter={(v) => (measure === "cvr" ? pct(Number(v)) : String(v))} />
      <RTooltip cursor={{ fill: "var(--muted)", opacity: 0.5 }} formatter={(v) => fmtMeasure(measure, Number(v))} labelFormatter={(l) => (isTime ? dateShort(String(l)) : String(l))}
        contentStyle={CHART_TOOLTIP_STYLE} />
      {multi && <Legend wrapperStyle={{ fontSize: 11 }} />}
      {mark && <ReferenceLine x={mark} stroke={CHART_ANNOTATION} strokeWidth={1.5} strokeDasharray="3 3" label={{ value: UI.consent.markLabel, position: markLabelPosition(mark, s.rows.map((r) => String(r.name))), fontSize: 11, fill: CHART_ANNOTATION }} />}
    </>
  );
  return (
    <div>
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        {kind === "line" ? (
          <LineChart {...common}>{axes}
            {s.series.map((k, i) => <Line key={k} dataKey={k} name={k === "value" ? label : s.labels[k] ?? k} type="monotone" stroke={COLORS[i % COLORS.length]} strokeWidth={2.5} dot={s.rows.length < 16} isAnimationActive={false} />)}
            {partial && s.series.map((k, i) => <Line key={`${k}Tail`} dataKey={`${k}Tail`} legendType="none" name={`${k === "value" ? label : s.labels[k] ?? k} · ${T.partialLegend}`} type="monotone" stroke={COLORS[i % COLORS.length]} strokeWidth={2.5} strokeDasharray={PARTIAL_DASH} dot={false} isAnimationActive={false} />)}
          </LineChart>
        ) : (
          <BarChart {...common}>{axes}
            {s.series.map((k, i) => (
              <Bar key={k} dataKey={k} name={k === "value" ? label : s.labels[k] ?? k} fill={COLORS[i % COLORS.length]} radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false}>
                {s.rows.map((_, j) => <Cell key={j} fillOpacity={partial && j === lastIndex ? 0.35 : 1} stroke={partial && j === lastIndex ? COLORS[i % COLORS.length] : undefined} strokeDasharray={partial && j === lastIndex ? PARTIAL_DASH : undefined} />)}
              </Bar>
            ))}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
    {partial && <p data-testid="report-partial" className="mt-2 flex items-center gap-2 text-xs text-muted-foreground"><span className="h-0.5 w-4 rounded border-t-2 border-dotted border-muted-foreground" />{T.partialPeriodTip}</p>}
    {mark && <ConsentChangeNote day={mark} />}
    </div>
  );
}
