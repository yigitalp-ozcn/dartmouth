"use client";
import { useQuery } from "@tanstack/react-query";
import { subDays, parseISO, differenceInCalendarDays } from "date-fns";
import { CampaignTable } from "@/components/ad-filter";
import { PageFrame } from "@/components/page-frame";
import { KpiCard } from "@/components/kpi-card";
import { EmptyState, ErrorState, KpiSkeletons, CardSkeleton, TableSkeleton } from "@/components/states";
import { OverviewChart } from "@/components/overview-chart";
import { LostMoneyCard } from "@/components/overview/lost-money-card";
import { useOverview, request } from "@/lib/api";
import { iso, useFilters } from "@/lib/filters";
import { T, PAGES } from "@/lib/copy";
import { int } from "@/lib/format";
import type { Overview } from "@/lib/types";

export default function OverviewPage() {
  const f = useFilters();
  const query = useOverview();
  const overview = query.data;
  const days = differenceInCalendarDays(parseISO(f.to), parseISO(f.from)) + 1;
  const previousParams = f.params();
  previousParams.set("from", iso(subDays(parseISO(f.from), days)));
  previousParams.set("to", iso(subDays(parseISO(f.from), 1)));
  if (overview?.goal) previousParams.set("goal", String(overview.goal.id));
  const previous = useQuery({
    queryKey: ["overview-previous", previousParams.toString()],
    enabled: f.ready && !!overview && overview.cards.sessions.value > 0,
    queryFn: () => request<Overview>("/api/overview", { params: previousParams }),
  });
  const metric = overview?.goal ? "goal_sessions" : "sessions";
  const chart = overview?.series.map((point, i) => ({
    date: point.date, value: point[metric], prev: previous.data?.series[i]?.[metric] ?? null,
  })) ?? [];
  const empty = PAGES["/"].empty;

  return (
    <PageFrame routeKey="/" adFilter>
      {query.isLoading && <><KpiSkeletons /><CardSkeleton className="h-80" /><TableSkeleton /></>}
      {query.isError && <ErrorState error={query.error} onRetry={() => query.refetch()} />}
      {overview && (overview.cards.sessions.value === 0
        ? <EmptyState title={empty.title} body={empty.body} cta={empty.cta} href={f.siteObj?.is_sample ? "/setup" : f.href("/setup")} />
        : <>
          {overview.goals.length > 0 ? (
            <section aria-label={T.goalCards} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {overview.goals.map((goal) => <KpiCard key={goal.id} label={goal.name} value={int(goal.value)}
                delta={goal.delta_pct} prev={int(goal.prev)} selected={goal.id === overview.goal?.id}
                onClick={() => f.set({ goal: String(goal.id) })} />)}
            </section>
          ) : <EmptyState title="Henüz hedef seçilmedi" body="Dönüşümleri ölçmek için bir hedef tanımla." cta="Hedef seç" href={f.href("/setup")} />}
          <LostMoneyCard />
          <section className="rounded-xl border bg-card p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold">{overview.goal?.name ?? "Oturumlar"} · Günlük oturum sayısı</h2>
            <OverviewChart data={chart} label={overview.goal?.name ?? T.sessions} />
          </section>
          <section className="space-y-3">
            <h2 className="text-base font-semibold">Kaynaklar</h2>
            <CampaignTable dimension="source" rows={overview.sources} />
          </section>
          <section className="space-y-3">
            <h2 className="text-base font-semibold">Kampanyalar</h2>
            <CampaignTable dimension="utm_campaign" rows={overview.campaigns} />
          </section>
        </>)}
    </PageFrame>
  );
}
