"use client";
import { Globe } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { useFilters } from "@/lib/filters";
import { T } from "@/lib/copy";

export function SiteSelector() {
  const f = useFilters();
  return (
    <Select value={f.site || null} onValueChange={(v) => f.set({ site: v as string, ad_id: null })}>
      <SelectTrigger className="h-8 gap-2 bg-card" aria-label={T.site}>
        <Globe className="size-3.5 text-muted-foreground" />
        <span className="max-w-40 truncate">{f.siteObj?.name ?? "…"}</span>
        {f.siteObj?.is_sample && <Badge variant="secondary" className="h-4 px-1.5 text-[10px]">örnek</Badge>}
      </SelectTrigger>
      <SelectContent>
        {f.sites.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}
