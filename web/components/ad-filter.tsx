"use client";
import { Megaphone } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAds } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { T } from "@/lib/copy";

const ALL = "__all";
/** Ad filter chip/select bound to ?ad_id. Place at the top of analysis pages. */
export function AdFilter() {
  const f = useFilters();
  const ads = useAds();
  const rows = ads.data?.rows ?? [];
  const label = f.adId ? rows.find((r) => r.ad_id === f.adId)?.name ?? f.adId : T.allAds;
  return (
    <Select value={f.adId ?? ALL} onValueChange={(v) => f.set({ ad_id: v === ALL ? null : (v as string) })}>
      <SelectTrigger className="h-8 min-w-44 gap-2 bg-card" aria-label={T.adFilter}>
        <Megaphone className="size-3.5 text-muted-foreground" />
        <span className="truncate">{label}</span>
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{T.allAds}</SelectItem>
        {rows.map((r) => <SelectItem key={r.ad_id} value={r.ad_id}>{r.name}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}
