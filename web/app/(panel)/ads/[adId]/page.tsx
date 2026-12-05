"use client";
import { use } from "react";
import Link from "next/link";
import { ArrowLeft, Link2Off } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { KpiCard } from "@/components/kpi-card";
import { MoneyInsightCard } from "@/components/money-insight-card";
import { EmptyState, ErrorState, KpiSkeletons, CardSkeleton } from "@/components/states";
import { AdThumb, StatusBadge } from "@/components/ads/ad-bits";
import { AdDailyChart } from "@/components/ads/ad-daily-chart";
import { FunnelBars } from "@/components/funnel/funnel-bars";
import { useAd, useFunnel, useLinkCheck } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import { int, money, pct, perDay } from "@/lib/format";
import type { FunnelStep } from "@/lib/types";

export default function AdDetailPage({ params }: { params: Promise<{ adId: string }> }) {
  const { adId } = use(params);
  const f = useFilters();
  const q = useAd(adId);
  const all = useFunnel();
  const link = useLinkCheck();
  const a = q.data;
  const missing = link.data?.missing?.find((m) => m.ad_id === adId);
  const sessionsHref = (prev: FunnelStep, s: FunnelStep) => f.href("/sessions", { ad_id: adId, reached: prev.key, not_reached: s.key }, { keepAd: false });
  const notFound = q.isError && /404|bulun/i.test(String((q.error as Error)?.message));

  return (
    <PageFrame routeKey="/ads/[adId]" title={a?.name ?? PAGES["/ads/[adId]"].title} description={a?.campaign_name} agentPage="/ads"
      actions={<Link href={f.href("/ads", undefined, { keepAd: false })} className="inline-flex h-8 items-center gap-1.5 rounded-lg border bg-card px-3 text-sm hover:bg-accent"><ArrowLeft className="size-3.5" />Reklamlar</Link>}>
      {q.isLoading && <><KpiSkeletons n={5} /><CardSkeleton className="h-72" /></>}
      {q.isError && (notFound ? <EmptyState title={PAGES["/ads/[adId]"].empty.title} body={PAGES["/ads/[adId]"].empty.body} /> : <ErrorState error={q.error} onRetry={() => q.refetch()} />)}
      {a && (
        <>
          <div className="flex items-center gap-4 rounded-xl border bg-card p-4 shadow-sm">
            <AdThumb src={a.image_url} className="size-16" />
            <div className="min-w-0">
              <div className="flex items-center gap-2"><StatusBadge status={a.status} /><span className="text-xs text-muted-foreground">{a.campaign_name}</span></div>
              <div className="mt-1 truncate text-lg font-semibold">{a.name}</div>
              {(a as unknown as { creative?: { title?: string; body?: string } }).creative && (
                <p className="mt-0.5 line-clamp-2 text-sm text-muted-foreground">{(a as unknown as { creative: { title?: string; body?: string } }).creative.title} {(a as unknown as { creative: { body?: string } }).creative.body}</p>
              )}
            </div>
          </div>
          {missing && (
            <div className="flex items-start gap-3 rounded-xl border border-amber-300/60 bg-amber-50 px-4 py-3 text-sm dark:bg-amber-500/10">
              <Link2Off className="mt-0.5 size-4 shrink-0 text-amber-600" />
              <div><div className="font-medium">Reklam bağlantısı</div><div className="text-muted-foreground">{missing.reason}. Reklamın bağlantısına ad_id parametresi eklenmeden oturumlar bu reklama bağlanamaz.</div></div>
            </div>
          )}
          <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <KpiCard label="Harcama" value={money(a.spend)} />
            <KpiCard label="Oturum" value={int(a.sessions)} />
            <KpiCard label="Dönüşüm oranı" value={pct(a.cvr)} />
            <KpiCard label="Hedef başı maliyet" value={money(a.cost_per_goal, true)} />
            <KpiCard label="Kaybedilen para" value={money(a.lost_money)} hint={a.lost_per_day < 1 ? "günde $1'den az" : perDay(a.lost_per_day)} className="border-primary/30 [&>div:nth-child(2)]:text-primary" />
          </section>
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <section className="rounded-xl border bg-card p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold">Günlük seyir</h2>
              <AdDailyChart data={a.daily} />
            </section>
            <section className="rounded-xl border bg-card p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold">Huni <span className="font-normal text-muted-foreground">· bu reklam</span></h2>
              {a.funnel.steps.length > 0 && <FunnelBars steps={a.funnel.steps} hrefFor={sessionsHref} highlightKey={a.worst_step?.key} />}
              {all.data && (
                <div className="mt-4 border-t pt-3">
                  <div className="mb-2 text-xs font-medium text-muted-foreground">Önceki adımdan geçiş: bu reklam ve tüm reklamlar</div>
                  <div className="grid gap-1.5 text-sm">
                    {a.funnel.steps.slice(1).map((s, i) => {
                      const o = all.data!.steps[i + 1];
                      const worse = o && s.rate_prev < o.rate_prev * 0.8;
                      return (
                        <div key={s.key} className="flex items-center justify-between">
                          <span className="text-muted-foreground">{s.name}</span>
                          <span className="tabular-nums"><b className={worse ? "text-primary" : ""}>{pct(s.rate_prev)}</b> <span className="text-muted-foreground">karşı {pct(o?.rate_prev)}</span></span>
                        </div>);
                    })}
                  </div>
                </div>
              )}
            </section>
          </div>
          <section className="space-y-3">
            <h2 className="text-base font-semibold">Bulgular</h2>
            {a.findings.length === 0 && <EmptyState title="Bu reklam için henüz bulgu yok" body="Ajan bu reklamda bir sorun bulduğunda burada görünür." className="py-8" />}
            <div className="grid items-start gap-4 lg:grid-cols-2">{a.findings.map((fi) => <MoneyInsightCard key={fi.id} finding={fi} />)}</div>
          </section>
        </>
      )}
    </PageFrame>
  );
}
