"use client";
import { CampaignTable } from "@/components/ad-filter";
import { consentMark, visitorsLabel } from "@/lib/consent";
import { PageFrame } from "@/components/page-frame";
import { LiveIndicator } from "@/components/overview/live-indicator";
import { KpiCard } from "@/components/kpi-card";
import { EmptyState, ErrorState, KpiSkeletons, CardSkeleton, TableSkeleton } from "@/components/states";
import { OverviewChart, toChart } from "@/components/overview-chart";
import { LostMoneyCard } from "@/components/overview/lost-money-card";
import { LowDataNote } from "@/components/low-data-note";
import { useOverview } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES, T, UI, UI2 } from "@/lib/copy";
import { int, pct, deltaPoints, ratioText } from "@/lib/format";
import { LowDataMark } from "@/components/rate-cell";
import { SummaryCard } from "@/components/overview/summary-card";
import { WhyButton } from "@/components/agent/agent-sheet";
import { WHY } from "@/lib/copy";

export default function OverviewPage() {
  const f = useFilters();
  const query = useOverview();
  const overview = query.data;
  // total sessions always (traffic is visible even with zero goals), goal sessions on top; the previous period
  // comes aligned in the same response (metrics.md, "Today and the previous period")
  const chart = overview ? toChart(overview.series, !!overview.goal) : [];
  const consentDay = overview ? consentMark(overview.privacy?.consent_mode_changed_at, overview.timezone, overview.series.map((p) => p.date)) : null;
  const c = overview?.cards;
  const empty = PAGES["/dashboard"].empty;

  return (
    <PageFrame routeKey="/dashboard" adFilter actions={<LiveIndicator />}>
      {query.isLoading && <><KpiSkeletons /><CardSkeleton className="h-80" /><TableSkeleton /></>}
      {query.isError && <ErrorState error={query.error} onRetry={() => query.refetch()} />}
      {overview && (overview.cards.sessions.value === 0
        ? <EmptyState title={empty.title} body={empty.body} cta={empty.cta} href={f.siteObj?.is_sample ? "/setup" : f.href("/setup")} />
        : <>
          {overview.low_data && <LowDataNote sessions={overview.cards.sessions.value} />}
          <SummaryCard />
          {c && (
            <section aria-label={T.trafficCards} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard label={visitorsLabel(overview.privacy?.consent_mode, T.visitors)} value={int(c.visitors.value)} delta={c.visitors.delta_pct} prev={int(c.visitors.prev)}
                action={<WhyButton question={WHY.count(UI.overview.visitorsCount, c.visitors.delta_pct)} view={{ card: "visitors" }} />} />
              <KpiCard label={T.sessions} value={int(c.sessions.value)} delta={c.sessions.delta_pct} prev={int(c.sessions.prev)}
                action={<WhyButton question={WHY.count(UI.overview.sessionsCount, c.sessions.delta_pct)} view={{ card: "sessions" }} />} />
              <KpiCard label={overview.goal ? `${T.cvr} · ${overview.goal.name}` : T.cvr} value={overview.goal ? pct(c.cvr.value) : "—"}
                base={overview.goal ? `${int(c.goal_sessions.value)} / ${int(c.sessions.value)}` : undefined}
                deltaPp={overview.goal ? c.cvr.delta_pp ?? null : undefined} prev={pct(c.cvr.prev)}
                action={overview.goal ? <WhyButton question={WHY.rate(c.cvr.delta_pp ? deltaPoints(Math.abs(c.cvr.delta_pp)).replace("+", "") : null, (c.cvr.delta_pp ?? 0) < 0)} view={{ card: "cvr" }} /> : undefined} />
              <KpiCard label={T.recordingRate} value={pct(overview.recording_rate)} hint={T.recordingRateHint}
                base={overview.recording_rate !== null ? ratioText(overview.recorded_sessions, c.sessions.value) : undefined} />
            </section>
          )}
          {overview.goals.length > 0 ? (
            <section aria-label={T.goalCards} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {overview.goals.map((goal) => <KpiCard key={goal.id} label={goal.name} value={int(goal.value)}
                base={<span className={goal.low_data ? "inline-flex items-center gap-1 opacity-70" : undefined}>
                  {goal.low_data && <LowDataMark />}{pct(goal.sessions ? goal.value / goal.sessions : null)} · {int(goal.value)} / {int(goal.sessions)}</span>}
                delta={goal.delta_pct} prev={int(goal.prev)} selected={goal.id === overview.goal?.id}
                onClick={() => f.set({ goal: String(goal.id) })} />)}
            </section>
          ) : <EmptyState title={UI.overview.noGoalTitle} body={UI.overview.noGoalBody} cta={UI.overview.noGoalCta} href={f.href("/setup")} />}
          <LostMoneyCard />
          <section className="rounded-xl border bg-card p-4">
            <h2 className="mb-3 text-sm font-semibold">{T.chartTitle2}</h2>
            <OverviewChart data={chart} goalLabel={overview.goal?.name ?? null} asOf={overview.period.as_of} timezone={overview.timezone} consentDay={consentDay} />
          </section>
          <section className="space-y-3">
            <h2 className="text-base font-semibold">{UI2.sources}</h2>
            <CampaignTable dimension="source" rows={overview.sources} />
          </section>
          <section className="space-y-3">
            <h2 className="text-base font-semibold">{UI2.campaigns}</h2>
            <CampaignTable dimension="utm_campaign" rows={overview.campaigns} />
          </section>
        </>)}
    </PageFrame>
  );
}
