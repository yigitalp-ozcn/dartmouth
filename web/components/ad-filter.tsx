"use client";
import Link from "next/link";
import { DataTable, type Column } from "@/components/data-table";
import type { CampaignDimension, CampaignRow } from "@/lib/types";
import { int, sourceLabel } from "@/lib/format";
import { LOW_ROW, RateCell } from "@/components/rate-cell";
import { Megaphone } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { useCampaigns } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { T, UI, missingDimensionLabel } from "@/lib/copy";

const ALL = "__all";
/** Ad filter chip/select bound to ?ad_id. Place at the top of analysis pages. */
export function AdFilter() {
  const f = useFilters();
  const ads = useCampaigns("ad_id", true);
  const ids = (ads.data?.rows ?? []).flatMap((r) => r.key === null ? [] : [r.key]);
  const label = f.adId ?? T.allAds;
  return (
    <Select value={f.adId === null ? ALL : `id:${f.adId}`} onValueChange={(v) => f.set({ ad_id: v === ALL ? null : String(v).slice(3) })}>
      <SelectTrigger className="h-8 min-w-44 gap-2 bg-card" aria-label={T.adFilter}>
        <Megaphone className="size-3.5 text-muted-foreground" />
        <span className="truncate">{label}</span>
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{T.allAds}</SelectItem>
        {ids.map((id) => <SelectItem key={id} value={`id:${id}`}>{id}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

export const dimensionLabels: Record<CampaignDimension, string> = {
  source: UI.adFilter.source, utm_campaign: UI.adFilter.utm_campaign, ad_id: UI.adFilter.ad_id,
};
export function CampaignTable({ dimension, rows }: { dimension: CampaignDimension; rows: CampaignRow[] }) {
  const f = useFilters();
  const columns: Column<CampaignRow>[] = [
    { key: "group", header: dimensionLabels[dimension], sortValue: (r) => r.key, cell: (r) =>
      <Link className="font-medium hover:text-accent-text hover:underline" href={f.href("/sessions",
        r.key === null ? { [dimension]: null, missing: dimension } : { [dimension]: r.key })}>
        {dimension === "source" ? sourceLabel(r.key) : r.key ?? missingDimensionLabel(dimension)}
      </Link> },
    { key: "visitors", header: UI.adFilter.visitors, numeric: true, sortValue: (r) => r.visitors, cell: (r) => int(r.visitors) },
    { key: "sessions", header: "Oturum", numeric: true, sortValue: (r) => r.sessions, cell: (r) => int(r.sessions) },
    { key: "goals", header: UI.adFilter.goals, numeric: true, sortValue: (r) => r.goal_sessions, cell: (r) => int(r.goal_sessions) },
    { key: "cvr", header: UI.adFilter.cvr, numeric: true, sortValue: (r) => r.cvr, cell: (r) =>
      <RateCell num={r.goal_sessions} den={r.sessions} rate={r.cvr} lowData={r.low_data} fade={false} /> },
  ];
  return <DataTable columns={columns} rows={rows} rowKey={(r) => JSON.stringify(r.key)} defaultSort={{ key: "sessions", dir: "desc" }}
    rowClassName={(r) => (r.low_data ? LOW_ROW : "")} />;
}
