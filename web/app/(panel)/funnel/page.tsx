"use client";
import { WhyButton } from "@/components/agent/agent-sheet";
import { WHY } from "@/lib/copy";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, CardSkeleton, TableSkeleton } from "@/components/states";
import { FunnelBars, biggestDrop } from "@/components/funnel/funnel-bars";
import { LowDataNote } from "@/components/low-data-note";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { buttonVariants } from "@/components/ui/button";
import { request } from "@/lib/client";
import { useFilters } from "@/lib/filters";
import { PAGES, T } from "@/lib/copy";
import { int, pct } from "@/lib/format";
import type { Funnel, FunnelStep } from "@/lib/types";

function useBreakdown(kind: "device" | "ad", enabled: boolean) {
  const f = useFilters();
  const p = f.params();
  p.delete("device");
  if (kind === "ad") p.delete("ad_id");
  p.set("breakdown", kind);
  return useQuery({ queryKey: ["funnel-bd", kind, p.toString()], queryFn: () => request<Funnel>("/api/funnel", { params: p }), enabled: f.ready && enabled });
}

function BreakdownTable({ title, dimensionLabel, rows }: { title: string; dimensionLabel: string; rows: { key: string; label: string; steps: FunnelStep[] }[] }) {
  if (!rows.length) return null;
  const names = rows[0].steps.map((s) => s.name);
  return (
    <section className="space-y-3">
      <h2 className="text-base font-semibold">{title}</h2>
      <div className="overflow-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead><tr className="border-b text-xs text-muted-foreground">
            <th className="h-10 px-4 text-left font-medium">{dimensionLabel}</th>
            {names.map((n) => <th key={n} className="px-4 text-right font-medium">{n}</th>)}
            <th className="px-4 text-right font-medium">Dönüşüm</th>
          </tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-b last:border-0">
                <td className="px-4 py-3 font-medium">{r.label}</td>
                {r.steps.map((s, i) => (
                  <td key={s.key} className="px-4 py-3 text-right tabular-nums">{int(s.count)}{i > 0 && <span className="block text-xs text-muted-foreground">{pct(s.rate_prev)}</span>}</td>
                ))}
                <td className="px-4 py-3 text-right font-semibold tabular-nums">{pct(r.steps.at(-1)?.rate_first)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function FunnelPage() {
  const f = useFilters();
  const p = f.params();
  p.set("breakdown", "device");
  const q = useQuery({ queryKey: ["funnel-main", p.toString()], queryFn: () => request<Funnel>("/api/funnel", { params: p }), enabled: f.ready });
  const byDevice = useBreakdown("device", true);
  const byAd = useBreakdown("ad", !f.adId);
  const steps = q.data?.steps ?? [];
  const empty = q.data && (steps.length === 0 || steps[0].count === 0);
  const worst = biggestDrop(steps);

  const sessionsHref = (prev: FunnelStep, s: FunnelStep) => f.href("/sessions", { reached: prev.key, not_reached: s.key });

  return (
    <PageFrame routeKey="/funnel" adFilter>
      <Tabs value={f.device ?? "all"} onValueChange={(v) => f.set({ device: v === "all" ? null : (v as string) })}>
        <TabsList>
          <TabsTrigger value="all">Tümü</TabsTrigger>
          <TabsTrigger value="mobile">Mobil</TabsTrigger>
          <TabsTrigger value="desktop">Masaüstü</TabsTrigger>
        </TabsList>
      </Tabs>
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
                  <div className="text-sm font-semibold">En büyük kayıp: {worst.from.name} → {worst.to.name} (%{Math.round(worst.drop * 100)} düşüyor)</div>
                  <div className="text-xs text-muted-foreground tabular-nums">{int(worst.from.count - worst.to.count)} oturum bu adımda ayrıldı</div>
                </div>
              </div>
              <Link href={sessionsHref(worst.from, worst.to)} className={buttonVariants({ size: "sm" })}>Düşen oturumları aç<ArrowRight /></Link>
            </div>
          )}
          <section className="rounded-xl border bg-card p-5 shadow-sm">
            <FunnelBars steps={steps} hrefFor={sessionsHref} highlightKey={worst?.to.key}
              whyFor={(p, s, drop) => <WhyButton question={WHY.drop(p.name, s.name, `%${Math.round(drop * 100)}`)} view={{ step: s.key, from_step: p.key }} />} />
          </section>
          {byDevice.isLoading && <TableSkeleton rows={3} />}
          <BreakdownTable title="Cihaza göre" dimensionLabel="Cihaz" rows={byDevice.data?.breakdown ?? []} />
          {!f.adId && <BreakdownTable title="Reklama göre" dimensionLabel="Reklam" rows={byAd.data?.breakdown ?? []} />}
        </>
      )}
    </PageFrame>
  );
}
