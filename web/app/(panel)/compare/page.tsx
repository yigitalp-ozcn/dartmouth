"use client";
import { ImpactButton } from "@/components/impact/impact-button";
import { WhyButton } from "@/components/agent/agent-sheet";
import { UI2, WHY } from "@/lib/copy";
import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { HeatLegend, HeatTable } from "@/components/compare/heat-table";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useCompare, useGoals } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { COMPARE, PAGES, dimensionLabel } from "@/lib/copy";
import { dimLabel } from "@/lib/format";
import { LowDataNote } from "@/components/low-data-note";
import type { Attribution, Compare, CompareMetric } from "@/lib/types";
import { Rows3 } from "lucide-react";
import { cn } from "@/lib/utils";

const DIMS: Record<string, string> = Object.fromEntries(
  ["ad", "adset", "campaign", "utm_campaign", "device", "source", "browser", "landing_path", "funnel_step"].map((d) => [d, dimensionLabel(d)]));
const METRICS: Record<CompareMetric, string> = COMPARE.metrics;
const AD_DIMS = new Set(["ad", "adset", "campaign"]);
/** dimensions the session list can filter on (cell click) */
const SESSION_FIELD: Record<string, string> = { ad: "ad_id", utm_campaign: "utm_campaign", device: "device", source: "source", browser: "browser" };
// The heat table needs stable string keys, including for unattributed traffic.
// Browser names are labelled like everywhere else ("Other" -> "Bilinmiyor").
function tableData(data: Compare<string | null>, rowDim: string, colDim: string): Compare {
  const key = (value: string | null) => JSON.stringify(value);
  // the API already labels Meta names, funnel steps and missing keys; only device/browser get the panel's labels
  const label = (dim: string, k: { key: string | null; label: string }) =>
    (k.key === null || !["device", "browser"].includes(dim) ? k.label : dimLabel(dim, k.key) ?? k.label);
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
  const asked = (Object.keys(METRICS).includes(sp.get("metric") ?? "") ? sp.get("metric") : "conversion") as CompareMetric;
  // reach is only defined for funnel-step columns (api.md)
  const metric: CompareMetric = asked === "reach" && (cols !== "funnel_step" || rows === "funnel_step") ? "conversion" : asked;
  const attribution: Attribution = sp.get("attribution") === "first" ? "first" : "last";
  const adPreset = rows === "ad" && cols === "funnel_step" && metric === "reach";
  const set = useCallback((patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k); }
    router.replace(`${pathname}?${n.toString()}`, { scroll: false });
  }, [sp, router, pathname]);

  const goals = useGoals();
  const q = useCompare(rows, cols, metric, attribution);
  const metricOpts = Object.fromEntries(Object.entries(METRICS).filter(([k]) => k !== "reach" || (cols === "funnel_step" && rows !== "funnel_step")));
  const usesAd = AD_DIMS.has(rows) || AD_DIMS.has(cols);
  const d = q.data && tableData(q.data, rows, cols);
  const goalOpts = Object.fromEntries((goals.data ?? []).map((g) => [String(g.id), g.name]));
  const goalVal = f.goal ?? String((goals.data ?? []).find((g) => g.is_primary)?.id ?? "");

  // cell -> Oturumlar with the row/column filters; a step column opens the sessions that reached that step
  // (reach) or whose furthest step it is (grouping). Ad set, campaign and landing page have no session filter.
  const stepKeys = (q.data?.[rows === "funnel_step" ? "rows" : "cols"] ?? []).map((k) => k.key).filter((k): k is string => !!k);
  const canOpen = [rows, cols].every((d) => d in SESSION_FIELD || d === "funnel_step");
  const open = (r: string, c: string) => {
    const extra: Record<string, string | null> = { attribution: attribution === "first" ? "first" : null };
    const missing = new Set<string>();
    for (const [dim, encoded] of [[rows, r], [cols, c]] as const) {
      const value: string | null = JSON.parse(encoded);
      if (dim === "funnel_step") {
        if (!value) continue;
        extra.reached = value;
        if (metric !== "reach") {
          const later = stepKeys.slice(stepKeys.indexOf(value) + 1);
          if (later.length) extra.not_reached = later.join(",");
        }
        continue;
      }
      const field = SESSION_FIELD[dim];
      extra[field] = value;
      if (value === null && field !== "device") missing.add(field);
    }
    if (missing.size) extra.missing = [...missing].join(",");
    router.push(f.href("/sessions", extra));
  };

  return (
    <PageFrame routeKey="/compare">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <button type="button" data-testid="preset-ad-funnel" aria-pressed={adPreset}
          onClick={() => set({ rows: "ad", cols: "funnel_step", metric: "reach" })}
          className={cn("inline-flex h-8 items-center gap-1.5 rounded-lg border px-3 text-sm font-medium transition",
            adPreset ? "border-accent bg-accent-subtle text-foreground" : "bg-card hover:border-border-strong")}>
          <Rows3 className="size-4" />Reklam × huni
        </button>
        <Pick label={COMPARE.rows} value={rows} onChange={(v) => set({ rows: v })} options={DIMS} />
        <Pick label={COMPARE.cols} value={cols} onChange={(v) => set({ cols: v })} options={DIMS} />
        <Pick label={COMPARE.metric} value={metric} onChange={(v) => set({ metric: v })} options={metricOpts} />
        {usesAd && <Pick label={COMPARE.attribution} value={attribution} onChange={(v) => set({ attribution: v === "first" ? "first" : null })}
          options={{ last: COMPARE.last, first: COMPARE.first }} />}
        {Object.keys(goalOpts).length > 0 && <Pick label={UI2.goal} value={goalVal} onChange={(v) => f.set({ goal: v })} options={goalOpts} />}
      </div>
      {q.isLoading && <TableSkeleton rows={5} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && (d.rows.length === 0 || d.total.sessions === 0) && <EmptyState title={PAGES["/compare"].empty.title} body={PAGES["/compare"].empty.body} />}
      {d && d.rows.length > 0 && d.total.sessions > 0 && (
        <>
          {d.total.low_data && <LowDataNote sessions={d.total.sessions} />}
          {usesAd && <p className="text-xs text-muted-foreground">{attribution === "first"
            ? COMPARE.firstNote
            : COMPARE.lastNote}</p>}
          <HeatTable data={d} metric={metric} rowLabel={DIMS[rows]} colLabel={DIMS[cols]} onCell={canOpen ? open : null}
            whyFor={(r, c, value) => {
              const why = <WhyButton question={WHY.cell(r.label, c.label, value, METRICS[metric].toLocaleLowerCase("tr-TR"))} view={{ rows, cols, metric, row: r.key, col: c.key }} />;
              // Reklam × huni: the drop before this step for this ad (metrics.md, "Impact card")
              const ad: string | null = rows === "ad" ? JSON.parse(r.key) : null;
              const step: string | null = cols === "funnel_step" ? JSON.parse(c.key) : null;
              if (!ad || !step || step === stepKeys[0]) return why;
              return <span className="inline-flex items-center">{why}<ImpactButton compact condition={{ dropped_before_step: step }} adId={ad} stepLabel={() => c.label} /></span>;
            }} />
          <HeatLegend metric={metric} />
          <p className="text-xs text-muted-foreground">{canOpen ? COMPARE.canOpen : COMPARE.cannotOpen}</p>
        </>
      )}
    </PageFrame>
  );
}
