"use client";
/** Kampanyalar > Meta reklamları > Harcama, above the tree (design.md "Kampanyalar"): the period in four numbers and
 * the ads ranked by the money they lose. Every number comes from /api/meta/campaigns (the same rows as the tree). */
import { ImageOff } from "lucide-react";
import { WhyButton } from "@/components/agent/agent-sheet";
import { DeltaLine } from "@/components/delta-badge";
import { SPEND, WHY } from "@/lib/copy";
import { int, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MetaAdRow, MetaCampaigns, MetaMetrics } from "@/lib/types";

const RANK_MAX = 6;

function Card({ label, value, sub, tone, children }: {
  label: string; value: string; sub?: string; tone?: "danger"; children?: React.ReactNode;
}) {
  return (
    <div className={cn("rounded-xl border bg-card px-4 py-3.5", tone === "danger" && "border-danger/40 bg-danger-subtle")}>
      <div className={cn("text-xs text-muted-foreground", tone === "danger" && "text-danger")}>{label}</div>
      <div className={cn("mt-1 text-2xl font-semibold tabular-nums tracking-tight", tone === "danger" && "text-danger")}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div>}
      {children}
    </div>
  );
}

export function SpendSummary({ data, compare }: { data: MetaCampaigns; compare?: boolean }) {
  const t = data.totals;
  if (!t) return null;
  const cur = data.currency;
  const prev = compare ? t.prev : undefined;
  const lost = t.lost_money;
  return (
    <section aria-label={SPEND.summaryLabel} data-testid="spend-summary" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Card label={SPEND.spend} value={money(t.spend, cur)} sub={SPEND.spendSub(data.days, int(t.inline_link_clicks))}>
        {prev && <DeltaLine cur={t.spend} prev={prev.spend} />}
      </Card>
      <Card label={SPEND.sessions} value={int(t.sessions)} sub={t.click_to_site !== null ? SPEND.sessionsSub(pct(t.click_to_site)) : undefined}>
        {prev && <DeltaLine cur={t.sessions} prev={prev.sessions} />}
      </Card>
      <Card label={SPEND.goals} value={int(t.goal_sessions)} sub={SPEND.goalsSub(pct(t.cvr, 1), pct(t.baseline_cvr, 1))}>
        {prev && <DeltaLine cur={t.cvr} prev={prev.cvr} rate />}
      </Card>
      <Card label={SPEND.lost} tone={lost ? "danger" : undefined} value={money(lost, cur)}
        sub={lost ? SPEND.lostSub(money(t.lost_per_day, cur), pct(t.spend ? lost / t.spend : null)) : SPEND.lostNone}>
        {prev && <DeltaLine cur={lost} prev={prev.lost_money} invert />}
      </Card>
    </section>
  );
}

type Ranked = MetaAdRow & { campaign: string | null; adset: string | null };

function flatAds(data: MetaCampaigns): Ranked[] {
  return data.campaigns.flatMap((c) => c.adsets.flatMap((s) => s.ads.map((a) => ({ ...a, campaign: c.name, adset: s.name }))));
}

function Thumb({ src }: { src: string | null }) {
  if (!src) return <span className="flex size-11 shrink-0 items-center justify-center rounded-lg border bg-muted"><ImageOff className="size-4 text-muted-foreground" /></span>;
  // eslint-disable-next-line @next/next/no-img-element -- Meta CDN / store URLs, not optimizable assets
  return <img src={src} alt="" className="size-11 shrink-0 rounded-lg border object-cover" loading="lazy" />;
}

function LossBar({ m, max }: { m: MetaMetrics; max: number }) {
  const width = max > 0 ? Math.max(4, (m.spend / max) * 100) : 0;
  const lostPart = m.spend > 0 && m.lost_money ? Math.min(1, m.lost_money / m.spend) * 100 : 0;
  return (
    <div className="h-2 w-full rounded-full bg-muted" aria-hidden>
      <div className="flex h-2 overflow-hidden rounded-full bg-chart-1/45" style={{ width: `${width}%` }}>
        <div className="h-full bg-danger" style={{ width: `${lostPart}%` }} />
      </div>
    </div>
  );
}

export function LossRanking({ data, onOpen }: { data: MetaCampaigns; onOpen: (ad: MetaAdRow) => void }) {
  const ads = flatAds(data).sort((a, b) => (b.lost_money ?? -1) - (a.lost_money ?? -1) || b.spend - a.spend);
  if (!ads.length || !data.cost_available) return null;
  const shown = ads.slice(0, RANK_MAX);
  const max = Math.max(...ads.map((a) => a.spend));
  const cur = data.currency;
  return (
    <section data-testid="loss-ranking" className="rounded-xl border bg-card">
      <div className="border-b px-4 py-3">
        <h2 className="text-sm font-semibold">{SPEND.rankTitle}</h2>
        <p className="text-xs text-muted-foreground">{SPEND.rankHint}</p>
      </div>
      <ol className="divide-y">
        {shown.map((a) => {
          const name = a.name ?? a.id;
          const losing = !!a.lost_money && a.lost_money > 0;
          return (
            <li key={a.id} data-testid="loss-rank-row" className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-2 px-4 py-3 md:grid-cols-[auto_minmax(0,15rem)_minmax(0,1fr)_15rem]">
              <Thumb src={a.thumbnail_url} />
              <div className="min-w-0">
                <div className="truncate text-sm font-medium">{name}</div>
                <div className="truncate text-xs text-muted-foreground">{[a.campaign, a.adset].filter(Boolean).join(" · ")}</div>
              </div>
              <div className="col-span-2 min-w-0 space-y-1.5 md:col-span-1">
                <LossBar m={a} max={max} />
                <div className="flex justify-between gap-2 text-xs text-muted-foreground tabular-nums">
                  <span>{money(a.spend, cur)}</span>
                  <span>{SPEND.rankCvr(pct(a.cvr, 1), pct(a.baseline_cvr, 1))}</span>
                </div>
              </div>
              <div className="col-span-2 flex items-center justify-between gap-2 md:col-span-1 md:justify-end">
                <div className="text-right">
                  {losing ? (
                    <>
                      <div className="text-sm font-semibold text-danger tabular-nums">{money(a.lost_money, cur)}</div>
                      <div className="text-xs text-muted-foreground tabular-nums">{SPEND.perDay(money(a.lost_per_day, cur))}</div>
                    </>
                  ) : (
                    <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium",
                      a.lost_money === 0 ? "bg-success-subtle text-success" : "bg-muted text-muted-foreground")}>
                      {a.lost_money === 0 ? SPEND.noLoss : SPEND.notJudged}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  {losing && <WhyButton question={WHY.lost(name, money(a.lost_money, cur))} view={{ column: "lost_money", ad_id: a.id }} />}
                  <button type="button" onClick={() => onOpen(a)} aria-label={SPEND.detail(name)}
                    className="rounded-md border px-2 py-0.5 text-[11px] font-medium text-muted-foreground transition hover:bg-muted hover:text-foreground">
                    {SPEND.detailShort}
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
      {ads.length > RANK_MAX && <p className="border-t px-4 py-2 text-xs text-muted-foreground">{SPEND.more(ads.length - RANK_MAX)}</p>}
    </section>
  );
}
