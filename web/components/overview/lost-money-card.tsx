"use client";
import Link from "next/link";
import { ArrowRight, Info, TrendingDown } from "lucide-react";
import { useSessionOnlyFilter } from "@/components/campaigns/meta-tree";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useMetaCampaigns, useMetaStatus } from "@/lib/api";
import { INSIGHTS, META } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import { int, money, pct } from "@/lib/format";

/** Genel bakış: lost money of the period, from the totals row of the Meta tree (same numbers as Kampanyalar). */
export function LostMoneyCard() {
  const f = useFilters();
  const status = useMetaStatus();
  const meta = useMetaCampaigns();
  const filtered = useSessionOnlyFilter();
  const data = meta.data;
  // synced data is enough: a disconnected site keeps showing its last sync (labelled), metrics.md "Lost money"
  if (!data || !data.totals) return null;
  const disconnected = status.data ? !status.data.connected : false;
  const t = data.totals;
  const cur = data.currency;
  const value = !data.cost_available ? "—" : t.lost_money === null ? "—" : money(t.lost_money, cur);
  const sub = !data.cost_available
    ? (filtered ? META.costHidden : INSIGHTS.costHiddenCell)
    : t.lost_money === null ? INSIGHTS.cardNotOk
    : t.lost_money === 0 ? INSIGHTS.cardNone
    : INSIGHTS.cardPerDay(money(t.lost_per_day, cur));

  return (
    <section aria-label={INSIGHTS.cardTitle} className="rounded-xl border bg-card p-4">
      <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <TrendingDown className="size-3.5 text-danger" />{INSIGHTS.cardTitle}
        <Tooltip>
          <TooltipTrigger render={<button type="button" aria-label={INSIGHTS.lossInfoLabel} className="hover:text-foreground" />}>
            <Info className="size-3.5" />
          </TooltipTrigger>
          <TooltipContent className="block max-w-sm space-y-1.5 text-left">
            <p>{INSIGHTS.oneLiner}</p>
            {t.baseline_cvr !== null && <p className="font-medium">{INSIGHTS.baselineNow(pct(t.baseline_cvr))} {INSIGHTS.baselineOf(int(t.baseline_goals), int(t.baseline_sessions))}</p>}
          </TooltipContent>
        </Tooltip>
      </div>
      <div className="mt-1.5 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <div className="text-3xl font-semibold leading-none tracking-tight tabular-nums" data-testid="lost-money-total">{value}</div>
          <div className="mt-2 text-xs text-muted-foreground">{sub}</div>
          {disconnected && <div data-testid="lost-money-disconnected" className="mt-1 text-xs text-warning">{INSIGHTS.cardDisconnected}</div>}
        </div>
        <div className="space-y-1 text-sm sm:text-right">
          {data.cost_available && data.top_loss_ad && (
            <div><span className="text-muted-foreground">{INSIGHTS.cardTop}</span>{" "}
              <span className="font-medium">{data.top_loss_ad.name ?? data.top_loss_ad.id}</span>{" "}
              <span className="tabular-nums text-danger">({money(data.top_loss_ad.lost_money, cur)})</span></div>
          )}
          {data.cost_available && t.loss_partial && <div className="text-xs text-muted-foreground">{INSIGHTS.cardPartial}</div>}
          <Link href={f.href("/campaigns")} className="inline-flex items-center gap-1 text-sm font-medium text-accent-text hover:underline">
            {INSIGHTS.cardOpen}<ArrowRight className="size-4" />
          </Link>
        </div>
      </div>
    </section>
  );
}
