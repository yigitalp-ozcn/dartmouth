"use client";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis, Legend } from "recharts";
import { useFilters } from "@/lib/filters";
import { consentMark, markLabelPosition } from "@/lib/consent";
import { ConsentChangeNote } from "@/components/overview-chart";
import { dateShort, int, pct } from "@/lib/format";
import type { ReportMeasure, ReportResult } from "@/lib/types";
import type { ChartKind } from "./spec";

const COLORS = ["#2563eb", "#f97316", "#10b981", "#a855f7", "#ef4444", "#0ea5e9"];
const tick = { fontSize: 11, fill: "var(--muted-foreground)" };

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
  const common = { data: s.rows as Record<string, unknown>[], margin: { top: 6, right: 8, left: -8, bottom: 0 } };
  const axes = (
    <>
      <CartesianGrid vertical={false} stroke="var(--border)" />
      <XAxis dataKey="name" tickLine={false} axisLine={false} tick={tick} minTickGap={20} interval={isTime ? "preserveStartEnd" : 0}
        tickFormatter={(v) => (isTime ? dateShort(String(v)) : String(v).length > 22 ? String(v).slice(0, 21) + "…" : String(v))} />
      <YAxis allowDecimals={measure === "cvr" || measure === "avg_prop" || measure === "events_per_session"} tickLine={false} axisLine={false} tick={tick}
        tickFormatter={(v) => (measure === "cvr" ? pct(Number(v)) : String(v))} />
      <RTooltip cursor={{ fill: "var(--muted)", opacity: 0.5 }} formatter={(v) => fmtMeasure(measure, Number(v))} labelFormatter={(l) => (isTime ? dateShort(String(l)) : String(l))}
        contentStyle={{ borderRadius: 8, fontSize: 12, border: "1px solid var(--border)", background: "var(--popover)", color: "var(--popover-foreground)" }} />
      {multi && <Legend wrapperStyle={{ fontSize: 11 }} />}
      {mark && <ReferenceLine x={mark} stroke="#a855f7" strokeWidth={1.5} strokeDasharray="3 3" label={{ value: "Onay modu", position: markLabelPosition(mark, s.rows.map((r) => String(r.name))), fontSize: 11, fill: "#a855f7" }} />}
    </>
  );
  return (
    <div>
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        {kind === "line" ? (
          <LineChart {...common}>{axes}
            {s.series.map((k, i) => <Line key={k} dataKey={k} name={k === "value" ? label : s.labels[k] ?? k} type="monotone" stroke={COLORS[i % COLORS.length]} strokeWidth={2.5} dot={s.rows.length < 16} isAnimationActive={false} />)}
          </LineChart>
        ) : (
          <BarChart {...common}>{axes}
            {s.series.map((k, i) => <Bar key={k} dataKey={k} name={k === "value" ? label : s.labels[k] ?? k} fill={COLORS[i % COLORS.length]} radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false} />)}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
    {mark && <ConsentChangeNote day={mark} />}
    </div>
  );
}
