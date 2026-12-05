"use client";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis, Legend } from "recharts";
import { dateShort, int } from "@/lib/format";
import type { QueryResult } from "@/lib/types";
import type { ChartKind, RSpec } from "./spec";

const COLORS = ["#2563eb", "#f97316", "#10b981", "#a855f7", "#ef4444", "#0ea5e9"];
const tick = { fontSize: 11, fill: "var(--muted-foreground)" };

export function shape(res: QueryResult, spec: RSpec) {
  const hasDate = spec.granularity === "day";
  const hasBd = !!spec.breakdown;
  if (!hasDate) {
    const rows = res.rows.map((r) => ({ name: String(r[1] ?? "(yok)"), value: Number(r[2]) })).sort((a, b) => b.value - a.value);
    return { kind: "cat" as const, rows, series: ["value"] };
  }
  if (!hasBd) return { kind: "time" as const, rows: res.rows.map((r) => ({ name: String(r[0]), value: Number(r[2]) })), series: ["value"] };
  const totals = new Map<string, number>();
  res.rows.forEach((r) => totals.set(String(r[1]), (totals.get(String(r[1])) ?? 0) + Number(r[2])));
  const series = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k]) => k);
  const by = new Map<string, Record<string, number | string>>();
  res.rows.forEach((r) => {
    const d = String(r[0]); const o = by.get(d) ?? { name: d }; if (series.includes(String(r[1]))) o[String(r[1])] = Number(r[2]); by.set(d, o);
  });
  return { kind: "time" as const, rows: [...by.values()].sort((a, b) => String(a.name).localeCompare(String(b.name))), series };
}

export function ReportChart({ res, spec, kind, label }: { res: QueryResult; spec: RSpec; kind: ChartKind; label: string }) {
  const s = shape(res, spec);
  const isTime = s.kind === "time";
  const multi = s.series.length > 1 || (s.series[0] !== "value");
  const common = { data: s.rows as Record<string, unknown>[], margin: { top: 6, right: 8, left: -8, bottom: 0 } };
  const axes = (
    <>
      <CartesianGrid vertical={false} stroke="var(--border)" />
      <XAxis dataKey="name" tickLine={false} axisLine={false} tick={tick} minTickGap={20} interval={isTime ? "preserveStartEnd" : 0}
        tickFormatter={(v) => (isTime ? dateShort(String(v)) : String(v).length > 22 ? String(v).slice(0, 21) + "…" : String(v))} />
      <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={tick} />
      <RTooltip cursor={{ fill: "var(--muted)", opacity: 0.5 }} formatter={(v) => int(Number(v))} labelFormatter={(l) => (isTime ? dateShort(String(l)) : String(l))}
        contentStyle={{ borderRadius: 8, fontSize: 12, border: "1px solid var(--border)", background: "var(--popover)", color: "var(--popover-foreground)" }} />
      {multi && <Legend wrapperStyle={{ fontSize: 11 }} />}
    </>
  );
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        {kind === "line" ? (
          <LineChart {...common}>{axes}
            {s.series.map((k, i) => <Line key={k} dataKey={k} name={k === "value" ? label : k} type="monotone" stroke={COLORS[i % COLORS.length]} strokeWidth={2.5} dot={s.rows.length < 16} isAnimationActive={false} />)}
          </LineChart>
        ) : (
          <BarChart {...common}>{axes}
            {s.series.map((k, i) => <Bar key={k} dataKey={k} name={k === "value" ? label : k} fill={COLORS[i % COLORS.length]} radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false} />)}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
