"use client";
import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { dateShort, int } from "@/lib/format";
import { T } from "@/lib/copy";

export interface ChartPoint { date: string; value: number; prev: number | null }

export function OverviewChart({ data, label }: { data: ChartPoint[]; label: string }) {
  return (
    <div>
      <div className="mb-2 flex items-center gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-primary" />{T.chartCurrent}</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded border-t border-dashed border-muted-foreground" />{T.chartPrev}</span>
      </div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
            <defs>
              <linearGradient id="pc-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.22} />
                <stop offset="100%" stopColor="var(--primary)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis dataKey="date" tickFormatter={dateShort} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} minTickGap={24} />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} />
            <RTooltip
              cursor={{ stroke: "var(--border)" }}
              content={({ active, payload, label: l }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as ChartPoint;
                return (
                  <div className="rounded-lg border bg-popover px-3 py-2 text-xs shadow-md">
                    <div className="mb-1 font-medium">{dateShort(String(l))}</div>
                    <div className="tabular-nums">{label}: <b>{int(p.value)}</b></div>
                    {p.prev !== null && <div className="tabular-nums text-muted-foreground">{T.chartPrev}: {int(p.prev)}</div>}
                  </div>
                );
              }}
            />
            <Line dataKey="prev" type="monotone" stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeWidth={1.5} dot={false} connectNulls isAnimationActive={false} />
            <Area dataKey="value" type="monotone" stroke="var(--primary)" strokeWidth={2.5} fill="url(#pc-fill)" dot={false} activeDot={{ r: 4 }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
