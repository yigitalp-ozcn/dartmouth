"use client";
import { Globe } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { useFilters } from "@/lib/filters";
import { T, UI } from "@/lib/copy";

export function SiteSelector() {
  const f = useFilters();
  return (
    <Select value={f.site || null} onValueChange={(v) => f.set({ site: v as string })}>
      <SelectTrigger className="h-8 max-w-full min-w-0 gap-2 rounded-full bg-card" aria-label={T.site}>
        <Globe aria-hidden strokeWidth={1.5} className="size-3.5 text-muted-foreground" />
        <span className="min-w-0 max-w-40 truncate">{f.siteObj?.name ?? "…"}</span>
        {f.siteObj?.is_sample && <Badge variant="secondary" className="h-4 px-1.5 text-[10px]">{UI.sample}</Badge>}
      </SelectTrigger>
      <SelectContent>
        {f.sites.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}
