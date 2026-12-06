"use client";
import { useState } from "react";
import { StatusBadge } from "@/components/status-badge";
import { EmptyState, ErrorState, CardSkeleton } from "@/components/states";
import { LowDataNote } from "@/components/low-data-note";
import { AlertBox } from "@/components/alert-box";
import { ClickMap, labelOf } from "@/components/heatmap/click-map";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { absUrl, useCampaigns, useHeatmapCompare } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { HEATMAP_COMPARE as C } from "@/lib/copy";
import { int, pct, ratioText } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { CompareSideMetrics, HeatmapCompare, HeatmapCompareCohort } from "@/lib/types";

const OTHERS = "others";
type Metric = "visible" | "click" | "goal";

function cell(s: CompareSideMetrics, m: Metric) {
  if (m === "visible") return { rate: s.visible_rate, num: s.visible, den: s.views, low: s.low_data.visible };
  if (m === "click") return { rate: s.click_rate, num: s.clicked, den: s.views, low: s.low_data.click };
  return { rate: s.goal_rate, num: s.goal_clickers, den: s.clickers, low: s.low_data.goal };
}

function Rate({ s, m, testid }: { s: CompareSideMetrics; m: Metric; testid: string }) {
  const c = cell(s, m);
  return (
    <span className={cn("block tabular-nums", c.low && "text-muted-foreground")} data-testid={testid}>
      <span className="font-medium">{pct(c.rate, 1)}</span>
      <span className="block text-[11px] text-muted-foreground">({ratioText(c.num, c.den)}){c.low && ` · ${C.lowMark}`}</span>
    </span>
  );
}

function asClicks(d: HeatmapCompare, c: HeatmapCompareCohort, marked: Set<number>) {
  return {
    snapshot_url: d.snapshot_url ?? "", width: d.width, height: d.height, points: c.points, max: c.max, total: c.total,
    elements: d.elements.flatMap((e, i) => e.x == null || e.y == null ? [] : [{ key: e.key, selector: e.selector, text: e.text, clicks: 0, rage: 0, x: e.x, y: e.y, _i: i }])
      .map(({ _i, ...e }) => ({ ...e, significant: marked.has(_i) })),
  };
}

function AdSelect({ value, onChange, ids, withOthers, label, testid }: {
  value: string | null; onChange: (v: string) => void; ids: string[]; withOthers?: boolean; label: string; testid: string;
}) {
  return (
    <Select value={value ?? ""} onValueChange={(v) => onChange(String(v))}>
      <SelectTrigger className="h-8 min-w-48 bg-card font-mono text-[13px]" aria-label={label} data-testid={testid}>
        <span className="truncate">{value === OTHERS ? C.others : value ?? C.pickAd}</span>
      </SelectTrigger>
      <SelectContent>
        {withOthers && <SelectItem value={OTHERS}>{C.others}</SelectItem>}
        {ids.map((id) => <SelectItem key={id} value={id}>{id}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

/** Heatmap "Karşılaştır" (metrics.md, "Heatmap comparison"): two cohorts side by side on the same page and device. */
export function HeatmapCompareView({ path, device, frame }: { path?: string; device?: "mobile" | "desktop"; frame: (c: React.ReactNode) => React.ReactNode }) {
  const f = useFilters();
  const ads = useCampaigns("ad_id", true);
  const ids = (ads.data?.rows ?? []).flatMap((r) => (r.key === null ? [] : [r.key]));
  const [pickedA, setA] = useState<string | null>(null);
  const [b, setB] = useState<string>(OTHERS);
  const a = pickedA ?? f.adId ?? ids[0] ?? null;
  const q = useHeatmapCompare(path, device, a, b);
  const d = q.data;
  const [hl, setHl] = useState<number | null>(null);
  const marked = new Set((d?.elements ?? []).flatMap((e, i) => (e.significant ? [i] : [])));
  const metrics: Metric[] = d?.goal ? ["visible", "click", "goal"] : ["visible", "click"];
  const hint = { visible: C.visibleHint, click: C.clickHint, goal: C.goalHint };
  const head = { visible: C.visible, click: C.click, goal: C.goal };
  const sideLabel = (c: HeatmapCompareCohort) => (c.key === OTHERS ? C.others : c.label ?? c.key);

  return (
    <div className="space-y-4" data-testid="heatmap-compare">
      <div className="flex flex-wrap items-center gap-2">
        <AdSelect value={a} onChange={setA} ids={ids.filter((x) => x !== b)} label={C.a} testid="compare-a" />
        <span className="text-sm text-muted-foreground">{C.vs}</span>
        <AdSelect value={b} onChange={setB} ids={ids.filter((x) => x !== a)} withOthers label={C.b} testid="compare-b" />
      </div>
      {ads.data && !ids.length && <EmptyState title={C.noAds} body={C.needAd} />}
      {q.isLoading && <CardSkeleton className="h-96" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && (
        <>
          {[d.a, d.b].filter((c) => c.low_data).map((c) => <LowDataNote key={c.key}>{C.lowData(sideLabel(c), int(c.views))}</LowDataNote>)}
          <div className="grid gap-4 md:grid-cols-2">
            {[d.a, d.b].map((c, i) => (
              <div key={i} className="space-y-2">
                <p className="text-sm font-semibold">{i === 0 ? C.sideA : C.sideB} · {sideLabel(c)} <span className="font-normal text-muted-foreground tabular-nums">{C.views(int(c.views))}</span></p>
                {d.snapshot_url && d.width > 0 && frame(<ClickMap src={absUrl(d.snapshot_url)} data={asClicks(d, c, marked)} highlight={hl} markers={8} />)}
              </div>
            ))}
          </div>
          <section className="rounded-xl border bg-card p-4">
            <h2 className="text-sm font-semibold">{C.table}</h2>
            {!d.goal && <p className="mt-1 text-xs text-muted-foreground">{C.noGoal}</p>}
            {!d.elements.length ? <p className="mt-2 text-sm text-muted-foreground">{C.noElements}</p> : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-xs text-muted-foreground">
                      <th className="py-2 pr-3 font-medium">{C.element}</th>
                      {metrics.map((m) => <th key={m} colSpan={2} className="px-2 py-2 font-medium" title={hint[m]}>{head[m]}<span className="block font-normal">{C.sides}</span></th>)}
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {d.elements.map((e, i) => (
                      <tr key={e.key} className={cn("border-b last:border-0", e.significant && "bg-accent-subtle/40")} data-testid="compare-row"
                        onMouseEnter={() => setHl(i)} onMouseLeave={() => setHl(null)}>
                        <td className="py-2 pr-3"><span className="flex items-center gap-2">
                          <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-snapshot-ink text-[10px] font-bold text-snapshot-bg">{i + 1}</span>
                          <span className="max-w-56 truncate font-medium">{labelOf(e.selector, e.text)}</span></span></td>
                        {metrics.map((m) => (
                          [<td key={`${m}a`} className={cn("px-2 py-2", e.differs.includes(m) && "font-semibold")}><Rate s={e.a} m={m} testid={`rate-${m}-a`} /></td>,
                           <td key={`${m}b`} className={cn("px-2 py-2", e.differs.includes(m) && "font-semibold")}><Rate s={e.b} m={m} testid={`rate-${m}-b`} /></td>]
                        ))}
                        <td className="py-2 pl-2 text-right">{e.significant && <StatusBadge tone="accent" data-testid="compare-significant">{C.significant}</StatusBadge>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <AlertBox tone="info" className="mt-3 text-xs">{C.method}</AlertBox>
          </section>
        </>
      )}
    </div>
  );
}
