"use client";
import { ImpactButton } from "@/components/impact/impact-button";
import { WhyButton } from "@/components/agent/agent-sheet";
import { WHY } from "@/lib/copy";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, CardSkeleton, TableSkeleton } from "@/components/states";
import { FunnelBars, biggestDrop } from "@/components/funnel/funnel-bars";
import { LowDataNote } from "@/components/low-data-note";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PathsView } from "@/components/funnel/paths-view";
import { buttonVariants } from "@/components/ui/button";
import { request } from "@/lib/client";
import { FILTER_KEYS, useFilters } from "@/lib/filters";
import { COMMON, FUNNEL, PAGES, T, dimensionLabel } from "@/lib/copy";
import { LOW_DATA_MIN, int, pct, ratioText } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Funnel, FunnelStep } from "@/lib/types";

function useBreakdown(kind: "device" | "ad", enabled: boolean) {
  const f = useFilters();
  const p = f.params();
  p.delete("device");
  if (kind === "ad") p.delete("ad_id");
  p.set("breakdown", kind);
  return useQuery({ queryKey: ["funnel-bd", kind, p.toString()], queryFn: () => request<Funnel>("/api/funnel", { params: p }), enabled: f.ready && enabled });
}

type BreakdownQuery = { isLoading: boolean; isError: boolean; error: unknown; refetch: () => unknown; data?: Funnel };

/** Funnel by device or ad, with its own loading / error / low-data states; every rate shows count / previous count. */
function BreakdownTable({ title, dimensionLabel, q, testId }: { title: string; dimensionLabel: string; q: BreakdownQuery; testId: string }) {
  const rows = q.data?.breakdown ?? [];
  const names = rows[0]?.steps.map((s) => s.name) ?? [];
  const lowRows = rows.filter((r) => (r.steps[0]?.count ?? 0) < LOW_DATA_MIN);
  return (
    <section className="space-y-3" data-testid={testId}>
      <h2 className="text-base font-semibold">{title}</h2>
      {q.isLoading && <TableSkeleton rows={3} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && !q.isLoading && lowRows.length > 0 && (
        <LowDataNote>{FUNNEL.breakdownLowData(int(Math.min(...lowRows.map((r) => r.steps[0]?.count ?? 0))))}</LowDataNote>
      )}
      {rows.length > 0 && (
        <div className="overflow-auto rounded-xl border bg-card">
          <table className="w-full text-sm">
            <thead><tr className="border-b text-xs text-muted-foreground">
              <th className="h-10 px-4 text-left font-medium">{dimensionLabel}</th>
              {names.map((n) => <th key={n} className="px-4 text-right font-medium">{n}</th>)}
              <th className="px-4 text-right font-medium">{FUNNEL.conversion}</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => {
                const first = r.steps[0]?.count ?? 0;
                const last = r.steps.at(-1);
                const low = first < LOW_DATA_MIN;
                return (
                  <tr key={r.key} className={cn("border-b last:border-0", low && "text-muted-foreground")}>
                    <td className="px-4 py-3 font-medium">{r.label}{low && <span className="ml-1.5 text-[11px] font-normal">· {FUNNEL.rowLowData}</span>}</td>
                    {r.steps.map((s, i) => (
                      <td key={s.key} className="px-4 py-3 text-right tabular-nums">{int(s.count)}
                        {i > 0 && <span className="block text-xs text-muted-foreground">{s.prev_count ? pct(s.rate_prev) : "—"} <span className="text-[11px]">({ratioText(s.count, s.prev_count)})</span></span>}
                      </td>
                    ))}
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">{first ? pct(last?.rate_first) : "—"}
                      <span className="block text-xs font-normal text-muted-foreground">{ratioText(last?.count, first)}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function FunnelPage() {
  const f = useFilters();
  const p = f.params();
  p.set("breakdown", "device");
  const q = useQuery({ queryKey: ["funnel-main", p.toString()], queryFn: () => request<Funnel>("/api/funnel", { params: p }), enabled: f.ready });
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const tab = sp.get("tab") === "paths" ? "paths" : "funnel";
  const byDevice = useBreakdown("device", tab === "funnel");
  const byAd = useBreakdown("ad", tab === "funnel" && !f.adId);
  const steps = q.data?.steps ?? [];
  const empty = q.data && (steps.length === 0 || steps[0].count === 0);
  const worst = biggestDrop(steps);

  const sessionsHref = (prev: FunnelStep, s: FunnelStep) => f.href("/sessions", { reached: prev.key, not_reached: s.key });
  const nextHref = (s: FunnelStep) => f.href("/funnel", { tab: "paths", start_kind: "step", start: s.key });
  // Huni | Yollar (design.md, "Yollar"): the tab lives in the URL; switching drops the other tab's own parameters.
  const setTab = (v: string) => {
    const n = new URLSearchParams();
    for (const k of FILTER_KEYS) { const x = sp.get(k); if (x) n.set(k, x); }
    if (v === "paths") n.set("tab", "paths");
    router.replace(`${pathname}?${n.toString()}`, { scroll: false });
  };
  const deviceTabs = (
    <Tabs value={f.device ?? "all"} onValueChange={(v) => f.set({ device: v === "all" ? null : (v as string) })}>
      <TabsList>
        <TabsTrigger value="all">{COMMON.all}</TabsTrigger>
        <TabsTrigger value="mobile">{COMMON.mobile}</TabsTrigger>
        <TabsTrigger value="desktop">{COMMON.desktop}</TabsTrigger>
      </TabsList>
    </Tabs>
  );
  const viewTabs = (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList variant="line" aria-label={FUNNEL.tabs}>
        <TabsTrigger value="funnel" data-testid="funnel-tab-funnel">{FUNNEL.tabFunnel}</TabsTrigger>
        <TabsTrigger value="paths" data-testid="funnel-tab-paths">{FUNNEL.tabPaths}</TabsTrigger>
      </TabsList>
    </Tabs>
  );

  if (tab === "paths") return (
    <PageFrame routeKey="/funnel" adFilter agentPage="/paths" description={PAGES["/paths"].description}>
      {viewTabs}
      {deviceTabs}
      <PathsView steps={steps} />
    </PageFrame>
  );

  return (
    <PageFrame routeKey="/funnel" adFilter>
      {viewTabs}
      {deviceTabs}
      {q.isLoading && <><CardSkeleton className="h-24" /><CardSkeleton className="h-80" /></>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {empty && <EmptyState title={PAGES["/funnel"].empty.title} body={PAGES["/funnel"].empty.body} />}
      {q.data && !empty && (
        <>
          {(q.data.low_data || !worst) && (
            <LowDataNote>{q.data.low_data ? T.lowDataBody(steps[0]?.count) : T.funnelLowData}</LowDataNote>
          )}
          {!q.data.low_data && worst && worst.drop > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-strong bg-accent-subtle px-4 py-3">
              <div className="flex items-center gap-3">
                <div className="flex size-9 items-center justify-center rounded-full bg-accent text-accent-foreground"><AlertTriangle className="size-4" /></div>
                <div>
                  <div className="text-sm font-semibold">{FUNNEL.biggestLoss(worst.from.name, worst.to.name, pct(worst.drop))}</div>
                  <div className="text-xs text-muted-foreground tabular-nums">{FUNNEL.leftHere(int(worst.from.count - worst.to.count))} ({ratioText(worst.from.count - worst.to.count, worst.from.count)})</div>
                </div>
              </div>
              <Link href={sessionsHref(worst.from, worst.to)} className={buttonVariants({ size: "sm" })}>{FUNNEL.openDropped}<ArrowRight /></Link>
            </div>
          )}
          <section className="rounded-xl border bg-card p-5">
            <FunnelBars steps={steps} hrefFor={sessionsHref} highlightKey={worst?.to.key} nextFor={nextHref}
              whyFor={(p, s, drop) => <span className="inline-flex items-center gap-1">
                <WhyButton question={WHY.drop(p.name, s.name, pct(drop))} view={{ step: s.key, from_step: p.key }} />
                <ImpactButton condition={{ dropped_before_step: s.key }} adId={f.adId} stepLabel={() => s.name} />
              </span>} />
          </section>
          <BreakdownTable title={FUNNEL.byDevice} dimensionLabel={dimensionLabel("device")} q={byDevice} testId="funnel-by-device" />
          {!f.adId && <BreakdownTable title={FUNNEL.byAd} dimensionLabel={dimensionLabel("ad")} q={byAd} testId="funnel-by-ad" />}
        </>
      )}
    </PageFrame>
  );
}
