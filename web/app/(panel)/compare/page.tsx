"use client";
import { WhyButton } from "@/components/agent/agent-sheet";
import { WHY } from "@/lib/copy";
import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { HeatLegend, HeatTable } from "@/components/compare/heat-table";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useCompare, useGoals } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import { dimLabel } from "@/lib/format";
import { LowDataNote } from "@/components/low-data-note";
import type { Compare, CompareMetric } from "@/lib/types";

const DIMS: Record<string, string> = { ad: "Reklam kimliği", utm_campaign: "Kampanya", device: "Cihaz", source: "Kaynak", browser: "Tarayıcı" };
const METRICS: Record<CompareMetric, string> = { conversion: "Dönüşüm oranı", visitors: "Ziyaretçi", events: "Olay" };
// The heat table needs stable string keys, including for unattributed traffic.
// Browser names are labelled like everywhere else ("Other" -> "Bilinmiyor").
function tableData(data: Compare<string | null>, rowDim: string, colDim: string): Compare {
  const key = (value: string | null) => JSON.stringify(value);
  const label = (dim: string, k: { key: string | null; label: string }) => (k.key === null ? k.label : dimLabel(dim, k.key) ?? k.label);
  return { ...data,
    rows: data.rows.map((r) => ({ ...r, key: key(r.key), label: label(rowDim, r) })),
    cols: data.cols.map((c) => ({ ...c, key: key(c.key), label: label(colDim, c) })),
    cells: data.cells.map((c) => ({ ...c, row: key(c.row), col: key(c.col) })),
    row_totals: data.row_totals.map((r) => ({ ...r, key: key(r.key) })),
    col_totals: data.col_totals.map((c) => ({ ...c, key: key(c.key) })),
  };
}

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
  const q = useCompare(rows, cols, metric);
  const d = q.data && tableData(q.data, rows, cols);
  const goalOpts = Object.fromEntries((goals.data ?? []).map((g) => [String(g.id), g.name]));
  const goalVal = f.goal ?? String((goals.data ?? []).find((g) => g.is_primary)?.id ?? "");

  const open = (r: string, c: string) => {
    const extra: Record<string, string | null> = {};
    const missing = new Set<string>();
    for (const [dim, encoded] of [[rows, r], [cols, c]] as const) {
      const field = dim === "ad" ? "ad_id" : dim;
      const value: string | null = JSON.parse(encoded);
      extra[field] = value;
      if (value === null) missing.add(field);
    }
    if (missing.size) extra.missing = [...missing].join(",");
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
          {d.total.low_data && <LowDataNote sessions={d.total.sessions} />}
          <HeatTable data={d} metric={metric} rowLabel={DIMS[rows]} colLabel={DIMS[cols]} onCell={open}
            whyFor={(r, c, value) => <WhyButton question={WHY.cell(r.label, c.label, value, METRICS[metric].toLocaleLowerCase("tr-TR"))} view={{ rows, cols, metric, row: r.key, col: c.key }} />} />
          <HeatLegend metric={metric} />
          <p className="text-xs text-muted-foreground">Hücreye tıklayınca o gruptaki oturumlar açılır.</p>
        </>
      )}
    </PageFrame>
  );
}
