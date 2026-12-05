"use client";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { dateShort, int, money } from "@/lib/format";
import type { AdDaily } from "@/lib/types";

export function AdDailyChart({ data }: { data: AdDaily[] }) {
  const tick = { fontSize: 11, fill: "var(--muted-foreground)" };
  return (
    <div>
      <div className="mb-2 flex items-center gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-primary/25" />Harcama ($)</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-primary" />Oturum</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded border-t-2 border-dashed border-foreground" />Hedef</span>
      </div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 6, right: 0, left: -12, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis dataKey="date" tickFormatter={dateShort} tickLine={false} axisLine={false} tick={tick} minTickGap={24} />
            <YAxis yAxisId="l" allowDecimals={false} tickLine={false} axisLine={false} tick={tick} />
            <YAxis yAxisId="r" orientation="right" allowDecimals={false} tickLine={false} axisLine={false} tick={tick} />
            <RTooltip cursor={{ fill: "var(--accent)", opacity: 0.4 }} content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as AdDaily;
              return (
                <div className="rounded-lg border bg-popover px-3 py-2 text-xs shadow-md tabular-nums">
                  <div className="mb-1 font-medium">{dateShort(String(label))}</div>
                  <div>Harcama: <b>{money(p.spend, true)}</b></div><div>Oturum: <b>{int(p.sessions)}</b></div><div>Hedef: <b>{int(p.goal_sessions)}</b></div>
                </div>);
            }} />
            <Bar yAxisId="r" dataKey="spend" fill="var(--primary)" fillOpacity={0.25} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Line yAxisId="l" dataKey="sessions" type="monotone" stroke="var(--primary)" strokeWidth={2.5} dot={false} isAnimationActive={false} />
            <Line yAxisId="l" dataKey="goal_sessions" type="monotone" stroke="var(--foreground)" strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
