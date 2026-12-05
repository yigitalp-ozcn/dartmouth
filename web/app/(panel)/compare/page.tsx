"use client";
import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { PageFrame } from "@/components/page-frame";
import { HeatTable } from "@/components/compare/heat-table";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useGoals } from "@/lib/api";
import { request } from "@/lib/client";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import type { Compare, CompareMetric } from "@/lib/types";

const DIMS: Record<string, string> = { ad: "Reklam", device: "Cihaz", source: "Kaynak", browser: "Tarayıcı" };
const METRICS: Record<CompareMetric, string> = { conversion: "Dönüşüm oranı", visitors: "Ziyaretçi", events: "Olay" };
const SESSION_PARAM: Record<string, string> = { ad: "ad_id", device: "device" };

function Pick({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: Record<string, string> }) {
  return (
    <label className="flex items-center gap-2 text-sm text-muted-foreground">
      {label}
      <Select value={value} onValueChange={(v) => onChange(v as string)}>
        <SelectTrigger className="h-8 min-w-32 bg-card text-foreground" aria-label={label}><SelectValue>{options[value] ?? value}</SelectValue></SelectTrigger>
        <SelectContent>{Object.entries(options).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
      </Select>
    </label>
  );
}

export default function ComparePage() {
  const f = useFilters();
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const rows = sp.get("rows") && DIMS[sp.get("rows")!] ? sp.get("rows")! : "ad";
  const cols = sp.get("cols") && DIMS[sp.get("cols")!] ? sp.get("cols")! : "device";
  const metric = (["conversion", "visitors", "events"].includes(sp.get("metric") ?? "") ? sp.get("metric") : "conversion") as CompareMetric;
  const set = useCallback((patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k); }
    router.replace(`${pathname}?${n.toString()}`, { scroll: false });
  }, [sp, router, pathname]);

  const goals = useGoals();
  const p = f.params();
  p.set("rows", rows); p.set("cols", cols); p.set("metric", metric);
  const q = useQuery({ queryKey: ["compare", p.toString()], queryFn: () => request<Compare>("/api/compare", { params: p }), enabled: f.ready });
  const d = q.data;
  const goalOpts = Object.fromEntries((goals.data ?? []).map((g) => [String(g.id), g.name]));
  const goalVal = f.goal ?? String((goals.data ?? []).find((g) => g.is_primary)?.id ?? "");

  const open = (r: string, c: string) => {
    const extra: Record<string, string | null> = {};
    for (const [dim, key] of [[rows, r], [cols, c]] as const) {
      const prm = SESSION_PARAM[dim];
      if (prm && key !== "none") extra[prm] = key;
    }
    router.push(f.href("/sessions", extra));
  };

  return (
    <PageFrame routeKey="/compare">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <Pick label="Satırlar" value={rows} onChange={(v) => set({ rows: v })} options={DIMS} />
        <Pick label="Sütunlar" value={cols} onChange={(v) => set({ cols: v })} options={DIMS} />
        <Pick label="Ölçü" value={metric} onChange={(v) => set({ metric: v })} options={METRICS} />
        {Object.keys(goalOpts).length > 0 && <Pick label="Hedef" value={goalVal} onChange={(v) => f.set({ goal: v })} options={goalOpts} />}
      </div>
      {q.isLoading && <TableSkeleton rows={5} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && (d.rows.length === 0 || d.total.sessions === 0) && <EmptyState title={PAGES["/compare"].empty.title} body={PAGES["/compare"].empty.body} />}
      {d && d.rows.length > 0 && d.total.sessions > 0 && (
        <>
          <HeatTable data={d} metric={metric} rowLabel={DIMS[rows]} colLabel={DIMS[cols]} onCell={open} />
          <p className="text-xs text-muted-foreground">Hücreye tıklayınca o gruptaki oturumlar açılır. Soluk hücrelerde 30&apos;dan az oturum var; oran güvenilir değil.</p>
        </>
      )}
    </PageFrame>
  );
}
