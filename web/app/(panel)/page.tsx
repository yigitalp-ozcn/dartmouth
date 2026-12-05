"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { subDays, parseISO, differenceInCalendarDays } from "date-fns";
import { PlayCircle, FileBarChart } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { KpiCard } from "@/components/kpi-card";
import { StatRow } from "@/components/stat-row";
import { MoneyInsightCard } from "@/components/money-insight-card";
import { DataTable, type Column } from "@/components/data-table";
import { EmptyState, ErrorState, KpiSkeletons, CardSkeleton, TableSkeleton } from "@/components/states";
import { OverviewChart, type ChartPoint } from "@/components/overview-chart";
import { useOverview } from "@/lib/api";
import { request } from "@/lib/client";
import { iso, useFilters } from "@/lib/filters";
import { T, PAGES } from "@/lib/copy";
import { int, money, pct, perDay } from "@/lib/format";
import type { AdRow, Overview } from "@/lib/types";

export default function OverviewPage() {
  const f = useFilters();
  const router = useRouter();
  const q = useOverview();
  const o = q.data;

  // previous period series (same length, directly before `from`) for the chart comparison
  const days = differenceInCalendarDays(parseISO(f.to), parseISO(f.from)) + 1;
  const pFrom = iso(subDays(parseISO(f.from), days));
  const pTo = iso(subDays(parseISO(f.from), 1));
  const prevQ = useQuery({
    queryKey: ["overview-prev", f.site, pFrom, pTo, o?.goal.id],
    enabled: f.ready && !!o,
    queryFn: () => {
      const p = f.params();
      p.set("from", pFrom); p.set("to", pTo); p.delete("ad_id");
      if (o) p.set("goal", String(o.goal.id));
      return request<Overview>("/api/overview", { params: p });
    },
  });

  const chart: ChartPoint[] = (o?.series ?? []).map((s, i) => ({ date: s.date, value: s.goal_sessions, prev: prevQ.data?.series[i]?.goal_sessions ?? null }));

  const cols: Column<AdRow>[] = [
    { key: "name", header: T.colAd, sortValue: (r) => r.name, cell: (r) => (
      <Link href={f.href(`/ads/${r.ad_id}`, undefined, { keepAd: false })} className="font-medium hover:text-primary" onClick={(e) => e.stopPropagation()}>
        {r.name}<span className="block text-xs font-normal text-muted-foreground">{r.campaign_name}</span>
      </Link>) },
    { key: "spend", header: T.colSpend, numeric: true, sortValue: (r) => r.spend, cell: (r) => money(r.spend) },
    { key: "sessions", header: T.colSessions, numeric: true, sortValue: (r) => r.sessions, cell: (r) => int(r.sessions) },
    { key: "cvr", header: T.colCvr, numeric: true, sortValue: (r) => r.cvr, cell: (r) => <>{pct(r.cvr)}{r.low_data && <span className="ml-1.5 text-[10px] text-muted-foreground">{T.lowData}</span>}</> },
    { key: "lost", header: T.colLost, numeric: true, sortValue: (r) => r.lost_money, cell: (r) => (
      <span className="font-semibold text-primary">{money(r.lost_money)}<span className="block text-xs font-normal text-muted-foreground">{perDay(r.lost_per_day)}</span></span>) },
  ];

  const empty = o && o.cards.sessions.value === 0 && o.ads.length === 0;

  return (
    <PageFrame routeKey="/" adFilter>
      {q.isLoading && <><KpiSkeletons /><div className="grid gap-4 lg:grid-cols-3"><CardSkeleton className="h-80 lg:col-span-2" /><CardSkeleton className="h-80" /></div><TableSkeleton /></>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {empty && <EmptyState title={PAGES["/"].empty.title} body={PAGES["/"].empty.body} cta={PAGES["/"].empty.cta} href={f.href("/setup")} />}
      {o && !empty && (
        <>
          <section aria-label={T.goalCards} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.max(o.goals.length, 1)}, minmax(0, 1fr))` }}>
            {o.goals.map((g) => (
              <KpiCard key={g.id} label={g.name} value={int(g.value)} delta={g.delta_pct} prev={int(g.prev)}
                selected={g.id === o.goal.id} onClick={() => f.set({ goal: String(g.id) })} />
            ))}
          </section>

          <div className="grid gap-4 lg:grid-cols-3">
            <section className="rounded-xl border bg-card p-4 shadow-sm lg:col-span-2">
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-sm font-semibold">{o.goal.name} <span className="font-normal text-muted-foreground">· {T.chartTitle}</span></h2>
                <span className="text-xs text-muted-foreground tabular-nums">{o.period.days} gün</span>
              </div>
              <OverviewChart data={chart} label={o.goal.name} />
            </section>

            <section className="rounded-xl border bg-card p-4 shadow-sm">
              <h2 className="text-sm font-semibold">{T.adSummary}</h2>
              <div className="mt-1 divide-y">
                <StatRow label={T.spend} value={money(o.ad_summary.spend)} />
                <StatRow label={T.costPerGoal} value={money(o.ad_summary.cost_per_goal, true)} />
                <StatRow label={T.lostMoney} value={money(o.ad_summary.lost_money)} sub={perDay(o.ad_summary.lost_per_day)} emphasis />
              </div>
            </section>
          </div>

          <section className="space-y-3">
            <h2 className="text-base font-semibold">{T.findings}</h2>
            {o.top_findings.length === 0 && <EmptyState title={T.findings} body={T.findingsEmpty} className="py-8" />}
            <div className="grid gap-4 lg:grid-cols-3">
              {o.top_findings.slice(0, 3).map((fi) => (
                <div key={fi.id} className="flex flex-col gap-2">
                  <MoneyInsightCard finding={fi} compact className="flex-1" />
                  <div className="grid grid-cols-2 gap-2">
                    <Link href={f.href("/sessions", { ad_id: fi.ad_id, device: fi.device, not_reached: fi.step_key })} className="flex items-center gap-2 rounded-xl border bg-card px-3 py-2 text-sm font-medium shadow-sm transition hover:border-primary/40"><PlayCircle className="size-4 text-primary" />{T.openRecordings}</Link>
                    <Link href={f.href(fi.ad_id ? `/ads/${fi.ad_id}` : "/ads", undefined, { keepAd: false })} className="flex items-center gap-2 rounded-xl border bg-card px-3 py-2 text-sm font-medium shadow-sm transition hover:border-primary/40"><FileBarChart className="size-4 text-primary" />{T.seeReport}</Link>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="text-base font-semibold">{T.adsList}</h2>
            <DataTable columns={cols} rows={o.ads} rowKey={(r) => r.ad_id} defaultSort={{ key: "lost", dir: "desc" }}
              onRowClick={(r) => router.push(f.href(`/ads/${r.ad_id}`, undefined, { keepAd: false }))} />
          </section>
        </>
      )}
    </PageFrame>
  );
}
