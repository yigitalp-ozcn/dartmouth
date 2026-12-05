"use client";
import { Area, ComposedChart, CartesianGrid, Line, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { CONSENT_CHANGE_NOTE, markLabelPosition } from "@/lib/consent";
import { dateShort, int, timeInZone } from "@/lib/format";
import { T } from "@/lib/copy";
import type { SeriesPoint } from "@/lib/types";

// second series colour of the report palette (components/reports/report-chart.tsx)
const GOAL_COLOR = "#f97316";

/** sessions / goal = the day's values (tooltip); value / goal are null on the unfinished day, whose segment is drawn
 *  by the dashed *Tail series instead (design.md, "Unfinished today"). prev = previous period, aligned by position. */
export interface ChartPoint {
  date: string; sessions: number; goalSessions: number | null; partial: boolean;
  value: number | null; goal: number | null; valueTail: number | null; goalTail: number | null; prev: number;
}

export function toChart(series: SeriesPoint[], withGoal: boolean): ChartPoint[] {
  const last = series.length - 1;
  const partial = last >= 0 && series[last].partial;
  return series.map((p, i) => {
    const solid = !(partial && i === last);
    const tail = partial && i >= last - 1;
    return {
      date: p.date, sessions: p.sessions, goalSessions: withGoal ? p.goal_sessions : null, partial: p.partial,
      value: solid ? p.sessions : null, goal: withGoal && solid ? p.goal_sessions : null,
      valueTail: tail ? p.sessions : null, goalTail: withGoal && tail ? p.goal_sessions : null,
      prev: p.prev_sessions,
    };
  });
}

export function OverviewChart({ data, goalLabel, asOf, timezone, consentDay = null }: { data: ChartPoint[]; goalLabel: string | null; asOf: string; timezone: string; consentDay?: string | null }) {
  return (
    <div data-testid="overview-chart">
      <div className="mb-2 flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm bg-chart-1/25 ring-1 ring-chart-1" />{T.chartSessions}</span>
        {goalLabel && <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: GOAL_COLOR }} />{goalLabel}</span>}
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded border-t border-dashed border-muted-foreground" />{T.chartPrev}</span>
        {data.some((p) => p.partial) && <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded border-t-2 border-dotted border-chart-1" />Bugün (tamamlanmadı)</span>}
      </div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
            <defs>
              <linearGradient id="pc-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.12} />
                <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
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
                    {p.partial && <div data-testid="partial-tip" className="mb-1 text-amber-700 dark:text-amber-300">{T.partialToday(timeInZone(asOf, timezone))}</div>}
                    <div className="tabular-nums">{T.chartSessions}: <b>{int(p.sessions)}</b></div>
                    {goalLabel && p.goalSessions !== null && <div className="tabular-nums">{goalLabel}: <b>{int(p.goalSessions)}</b></div>}
                    <div className="tabular-nums text-muted-foreground">{T.chartPrev}: {int(p.prev)}</div>
                  </div>
                );
              }}
            />
            <Line dataKey="prev" name={T.chartPrev} type="monotone" stroke="var(--muted-foreground)" strokeOpacity={0.7} strokeDasharray="4 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Area dataKey="value" type="monotone" stroke="var(--chart-1)" strokeWidth={2} fill="url(#pc-fill)" dot={false} activeDot={{ r: 4 }} isAnimationActive={false} />
            <Line dataKey="valueTail" type="monotone" stroke="var(--chart-1)" strokeWidth={2} strokeDasharray="2 4" dot={{ r: 3, fill: "var(--card)", strokeWidth: 2 }} activeDot={{ r: 4 }} isAnimationActive={false} />
            {goalLabel && <Line dataKey="goal" type="monotone" stroke={GOAL_COLOR} strokeWidth={2.5} dot={false} activeDot={{ r: 4 }} isAnimationActive={false} />}
            {consentDay && <ReferenceLine x={consentDay} stroke="#a855f7" strokeWidth={1.5} strokeDasharray="3 3" ifOverflow="extendDomain"
              label={{ value: "Onay modu", position: markLabelPosition(consentDay, data.map((p) => p.date)), fontSize: 11, fill: "#a855f7" }} />}
            {goalLabel && <Line dataKey="goalTail" type="monotone" stroke={GOAL_COLOR} strokeWidth={2.5} strokeDasharray="2 4" dot={false} activeDot={{ r: 4 }} isAnimationActive={false} />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {consentDay && <ConsentChangeNote day={consentDay} />}
    </div>
  );
}

export function ConsentChangeNote({ day }: { day: string }) {
  return (
    <p data-testid="consent-change-note" className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
      <span className="h-3 w-0 border-l-2 border-dashed" style={{ borderColor: "#a855f7" }} />{dateShort(day)}: {CONSENT_CHANGE_NOTE}
    </p>
  );
}
