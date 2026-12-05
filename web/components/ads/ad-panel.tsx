"use client";
import Link from "next/link";
import { ArrowUpRight, PlayCircle, Sparkles } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { MoneyInsightCard } from "@/components/money-insight-card";
import { StatRow } from "@/components/stat-row";
import { AdThumb, StatusBadge } from "@/components/ads/ad-bits";
import { useFilters } from "@/lib/filters";
import { useAd } from "@/lib/api";
import { int, money, pct, perDay } from "@/lib/format";
import type { AdRow } from "@/lib/types";

const STEP_ORDER = ["landing", "product", "cart", "checkout", "purchase"];

/** Sticky side panel for the selected ad on /ads. */
export function AdPanel({ ad }: { ad: AdRow }) {
  const f = useFilters();
  const detail = useAd(ad.ad_id);
  const finding = detail.data?.findings?.[0];
  const w = ad.worst_step;
  const prev = w ? STEP_ORDER[Math.max(STEP_ORDER.indexOf(w.key) - 1, 0)] : null;
  const evidenceN = finding?.evidence.length ?? 0;
  const sessionsHref = w ? f.href("/sessions", { ad_id: ad.ad_id, reached: prev, not_reached: w.key }, { keepAd: false }) : f.href("/sessions", { ad_id: ad.ad_id }, { keepAd: false });

  return (
    <aside className="space-y-3 lg:sticky lg:top-4">
      <div className="rounded-xl border bg-card p-4 shadow-sm">
        <div className="flex items-start gap-3">
          <AdThumb src={ad.image_url} className="size-14" />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-base font-semibold">{ad.name}</h2>
            <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground"><span className="truncate">{ad.campaign_name}</span><StatusBadge status={ad.status} /></div>
          </div>
          <Link href={f.href(`/ads/${ad.ad_id}`, undefined, { keepAd: false })} aria-label="Reklam detayı" className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-accent-foreground"><ArrowUpRight className="size-4" /></Link>
        </div>
        <div className="mt-3 divide-y border-t">
          <StatRow label="Kaybedilen para" value={money(ad.lost_money)} sub={ad.lost_per_day < 1 ? "günde $1'den az" : perDay(ad.lost_per_day)} emphasis />
          <StatRow label="Harcama" value={money(ad.spend)} />
          <StatRow label="Hedef başı maliyet" value={money(ad.cost_per_goal, true)} />
          {w && <StatRow label={`En zayıf adım: ${w.name}`} value={pct(w.rate)} sub={`diğer reklamlar ${pct(w.benchmark_rate)}`} />}
          <StatRow label="Kanıt oturumu" value={int(evidenceN)} />
        </div>
        <Link href={sessionsHref} className={buttonVariants({ className: "mt-3 w-full" })}><PlayCircle />Oturumları aç</Link>
      </div>

      {finding ? (
        <MoneyInsightCard finding={finding} />
      ) : (
        <div className="rounded-xl border border-dashed bg-card p-4 text-center">
          <p className="text-sm text-muted-foreground">Bu reklam için henüz bulgu yok</p>
          <Link href={f.href("/agent", { q: `${ad.name} reklamını incele`, ad_id: ad.ad_id }, { keepAd: false })} className={buttonVariants({ variant: "outline", size: "sm", className: "mt-3" })}><Sparkles />Ajanla incele</Link>
        </div>
      )}
    </aside>
  );
}
