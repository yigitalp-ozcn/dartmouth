"use client";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { DataTable, type Column } from "@/components/data-table";
import { EmptyState, ErrorState, TableSkeleton, CardSkeleton } from "@/components/states";
import { AdPanel } from "@/components/ads/ad-panel";
import { AdThumb, StatusBadge } from "@/components/ads/ad-bits";
import { useAds } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import { int, money, pct } from "@/lib/format";
import type { AdRow } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function AdsPage() {
  const f = useFilters();
  const sp = useSearchParams();
  const q = useAds();
  const rows = q.data?.rows ?? [];
  const [local, setLocal] = useState<string | null>(null);
  const selId = local ?? sp.get("sel");
  const top = [...rows].sort((a, b) => b.lost_money - a.lost_money)[0];
  const selected = rows.find((r) => r.ad_id === selId) ?? top;

  const cols: Column<AdRow>[] = [
    { key: "name", header: "Reklam", sortValue: (r) => r.name, className: "w-48 max-w-48", cell: (r) => (
      <div className="flex items-center gap-2.5">
        <AdThumb src={r.image_url} />
        <div className="min-w-0">
          <div className="flex items-center gap-1"><span className="truncate font-medium" title={r.name}>{r.name}</span><Link href={f.href(`/ads/${r.ad_id}`, undefined, { keepAd: false })} onClick={(e) => e.stopPropagation()} aria-label="Reklam detayı" className="shrink-0 rounded p-0.5 text-muted-foreground hover:bg-accent hover:text-primary"><ArrowUpRight className="size-3.5" /></Link></div>
          <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground"><StatusBadge status={r.status} /><span className="truncate" title={r.campaign_name}>{r.campaign_name}</span></div>
        </div>
      </div>) },
    { key: "spend", header: "Harcama", numeric: true, sortValue: (r) => r.spend, cell: (r) => money(r.spend) },
    { key: "clicks", header: "Tıklama", numeric: true, sortValue: (r) => r.link_clicks, cell: (r) => int(r.link_clicks) },
    { key: "sessions", header: "Oturum", numeric: true, sortValue: (r) => r.sessions, cell: (r) => int(r.sessions) },
    { key: "goals", header: "Hedef", numeric: true, sortValue: (r) => r.goal_sessions, cell: (r) => int(r.goal_sessions) },
    { key: "cpg", header: "Hedef maliyeti", numeric: true, sortValue: (r) => r.cost_per_goal, cell: (r) => money(r.cost_per_goal, true) },
    { key: "loss", header: "Tık.→iniş kaybı", numeric: true, sortValue: (r) => r.landing_loss_rate, cell: (r) => pct(r.landing_loss_rate) },
    { key: "lost", header: "Kaybedilen para", numeric: true, sortValue: (r) => r.lost_money, cell: (r) => (
      <span className={cn("font-semibold", r.lost_money > 0 && "text-primary")}>{money(r.lost_money)}
        <span className="block text-xs font-normal text-muted-foreground">{r.lost_money <= 0 ? "" : r.lost_per_day < 1 ? "<$1/gün" : `~${money(r.lost_per_day)}/gün`}</span></span>) },
  ];

  return (
    <PageFrame routeKey="/ads">
      {q.isLoading && <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]"><div className="min-w-0"><TableSkeleton /></div><CardSkeleton className="h-96" /></div>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && rows.length === 0 && <EmptyState title={PAGES["/ads"].empty.title} body={PAGES["/ads"].empty.body} cta={PAGES["/ads"].empty.cta} href={f.href("/settings")} />}
      {rows.length > 0 && selected && (
        <div className="grid items-start gap-4 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <DataTable columns={cols} rows={rows} rowKey={(r) => r.ad_id} defaultSort={{ key: "lost", dir: "desc" }}
              rowClassName={(r) => (r.ad_id === selected.ad_id ? "bg-accent/60 hover:bg-accent/60" : "")}
              onRowClick={(r) => setLocal(r.ad_id)} />
          </div>
          <AdPanel ad={selected} />
        </div>
      )}
    </PageFrame>
  );
}
