"use client";
import { StatusBadge } from "@/components/status-badge";
import { useMemo, useState } from "react";
import { Columns2, Flame, MousePointerClick, MoveVertical, Smartphone, Monitor, AlertTriangle } from "lucide-react";
import { ImpactButton } from "@/components/impact/impact-button";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, CardSkeleton } from "@/components/states";
import { LowDataNote } from "@/components/low-data-note";
import { ClickMap, labelOf } from "@/components/heatmap/click-map";
import { ScrollMap, reachColor } from "@/components/heatmap/scroll-map";
import { HeatmapCompareView } from "@/components/heatmap/compare-view";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { absUrl, useHeatmapClicks, useHeatmapPages, useHeatmapScroll } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { COMMON, HEATMAP, HEATMAP_COMPARE, PAGES } from "@/lib/copy";
import { int, pct, ratioText } from "@/lib/format";
import { cn } from "@/lib/utils";
import { HEAT_GRADIENT_CSS } from "@/lib/chart-colors";

type Mode = "click" | "scroll" | "compare";

function Seg<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { v: T; label: string; icon: React.ReactNode }[] }) {
  return (
    <div className="inline-flex rounded-lg border bg-card p-0.5" role="tablist">
      {items.map((i) => (
        <button key={i.v} role="tab" aria-selected={value === i.v} onClick={() => onChange(i.v)}
          className={cn("inline-flex h-7 items-center gap-1.5 rounded-md px-3 text-sm font-medium transition-colors",
            value === i.v ? "bg-raised text-foreground" : "text-muted-foreground hover:text-foreground")}>
          {i.icon}{i.label}
        </button>
      ))}
    </div>
  );
}

export default function HeatmapPage() {
  const f = useFilters();
  const [mode, setMode] = useState<Mode>("click");
  const [picked, setPath] = useState<string | undefined>();
  const [hl, setHl] = useState<number | null>(null);

  const pagesQ = useHeatmapPages();
  const pages = useMemo(() => pagesQ.data ?? [], [pagesQ.data]);
  // default page until the user picks one: the most viewed (derived, not synced via an effect)
  const path = picked ?? pages[0]?.path;
  const page = pages.find((p) => p.path === path);
  // an explicit device filter wins; otherwise open the device that has the clicks (desktop on a tie)
  const device: "mobile" | "desktop" | undefined = f.device === "desktop" ? "desktop"
    : f.device === "mobile" || f.device === "tablet" ? "mobile"
    : page ? (page.clicks_mobile > page.clicks_desktop ? "mobile" : "desktop") : undefined;

  const clicksQ = useHeatmapClicks(mode === "click" ? path : undefined, device);
  const scrollQ = useHeatmapScroll(mode === "scroll" ? path : undefined, device);
  const q = mode === "click" ? clicksQ : scrollQ;
  const cd = clicksQ.data, sd = scrollQ.data;
  const empty = mode === "click" ? cd && cd.total === 0 : mode === "scroll" ? sd && sd.views === 0 : false;
  const total = cd?.total ?? 0;
  const els = cd?.elements ?? [];

  const controls = (
    <div className="flex flex-wrap items-center gap-3">
      <Select value={path ?? ""} onValueChange={(v) => setPath(v as string)}>
        <SelectTrigger className="h-8 min-w-56 bg-card font-mono text-[13px]" aria-label={HEATMAP.page}><SelectValue placeholder={HEATMAP.pickPage} /></SelectTrigger>
        <SelectContent>
          {pages.map((p) => <SelectItem key={p.path} value={p.path}>{p.path} <span className="ml-2 text-muted-foreground">{HEATMAP.views(int(p.views))}</span></SelectItem>)}
        </SelectContent>
      </Select>
      <Seg value={device ?? "desktop"} onChange={(v) => f.set({ device: v })} items={[
        { v: "mobile", label: COMMON.mobile, icon: <Smartphone className="size-3.5" /> }, { v: "desktop", label: COMMON.desktop, icon: <Monitor className="size-3.5" /> }]} />
      <Seg value={mode} onChange={setMode} items={[
        { v: "click", label: HEATMAP.click, icon: <MousePointerClick className="size-3.5" /> }, { v: "scroll", label: HEATMAP.scroll, icon: <MoveVertical className="size-3.5" /> },
        { v: "compare", label: HEATMAP_COMPARE.mode, icon: <Columns2 className="size-3.5" /> }]} />
      {f.adId && mode !== "compare" && <StatusBadge tone="accent">{HEATMAP.adOnly}</StatusBadge>}
    </div>
  );

  const frame = (child: React.ReactNode) => (
    <div className={cn("mx-auto w-full", device === "mobile" ? "max-w-[390px]" : "max-w-none")}>
      <div className={cn("overflow-hidden border bg-card", device === "mobile" ? "rounded-[2rem] border-[7px] border-snapshot-ink" : "rounded-xl")}>
        {device === "desktop" && (
          <div className="flex items-center gap-1.5 border-b bg-muted/60 px-3 py-2"><span className="size-2.5 rounded-full bg-danger" /><span className="size-2.5 rounded-full bg-warning" /><span className="size-2.5 rounded-full bg-success" />
            <span className="ml-3 truncate rounded bg-background px-2 py-0.5 font-mono text-[11px] text-muted-foreground">{path}</span></div>)}
        {child}
      </div>
    </div>
  );

  return (
    <PageFrame routeKey="/heatmap" adFilter agentPath={path}>
      {controls}
      {(pagesQ.isLoading || (path && mode !== "compare" && q.isLoading)) && <CardSkeleton className="h-96" />}
      {mode !== "compare" && q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {mode === "compare" && pages.length > 0 && <HeatmapCompareView path={path} device={device} frame={frame} />}
      {pagesQ.data && !pages.length && <EmptyState title={PAGES["/heatmap"].empty.title} body={PAGES["/heatmap"].empty.body} />}
      {empty && <EmptyState title={PAGES["/heatmap"].empty.title} body={PAGES["/heatmap"].empty.body} icon={<Flame className="size-5" />} />}
      {!empty && mode !== "compare" && (mode === "click" ? cd?.low_data : sd?.low_data) && <LowDataNote>{HEATMAP.lowData(int((mode === "click" ? cd?.views : sd?.views) ?? 0))}</LowDataNote>}

      {mode === "click" && cd && !empty && (
        <div className={cn("grid items-start gap-5", device === "mobile" ? "lg:grid-cols-[minmax(0,1fr)_420px]" : "xl:grid-cols-[minmax(0,1fr)_340px]")}>
          <div className={cn(device === "mobile" && "lg:order-2")}>{frame(<ClickMap src={absUrl(cd.snapshot_url)} data={cd} highlight={hl} />)}</div>
          <section className={cn("rounded-xl border bg-card p-4", device === "mobile" && "lg:order-1 lg:sticky lg:top-4")}>
            <h2 className="text-sm font-semibold">{HEATMAP.topElements}</h2>
            <p className="mb-3 mt-0.5 text-xs text-muted-foreground tabular-nums">{HEATMAP.clicksOn(int(total), path ?? "")}</p>
            <ol className="space-y-1.5">
              {els.map((e, i) => {
                const share = total ? (e.clicks + e.rage) / total : 0;
                return (
                  <li key={e.key ?? JSON.stringify([e.selector, e.text.trim(), e.href ?? ""])} onMouseEnter={() => setHl(i)} onMouseLeave={() => setHl(null)}
                    className="rounded-lg border px-3 py-2 transition-colors hover:bg-muted">
                    <div className="flex items-center gap-2">
                      <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-snapshot-ink text-[10px] font-bold text-snapshot-bg">{i + 1}</span>
                      <span className="min-w-0 flex-1 truncate text-sm font-medium">{labelOf(e.selector, e.text)}</span>
                      <span className="text-sm font-semibold tabular-nums">{int(e.clicks + e.rage)}</span>
                      {e.selector && <ImpactButton compact condition={{ clicked: { selector: e.selector, ...(path ? { path } : {}) } }} adId={f.adId} />}
                    </div>
                    <div className="mt-1.5 flex items-center gap-2 pl-7">
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-chart-1" style={{ width: `${Math.max(2, share * 100)}%` }} /></div>
                      <span data-testid="heat-share" className="text-right text-xs tabular-nums text-muted-foreground" title={HEATMAP.shareOf(int(e.clicks + e.rage), int(total))}>{pct(share)} <span className="text-[11px]">({ratioText(e.clicks + e.rage, total)})</span></span>
                    </div>
                    {e.rage > 0 && (
                      <p className="mt-1.5 flex items-center gap-1 pl-7 text-xs font-medium text-danger"><AlertTriangle className="size-3" />{HEATMAP.rage(int(e.rage))}</p>
                    )}
                  </li>
                );
              })}
            </ol>
            <div className="mt-4 flex items-center gap-2 text-[11px] text-muted-foreground">
              <span>{HEATMAP.less}</span><span className="h-2 flex-1 rounded-full" style={{ background: HEAT_GRADIENT_CSS }} /><span>{HEATMAP.more}</span>
            </div>
          </section>
        </div>
      )}

      {mode === "scroll" && sd && !empty && (
        <div className={cn("grid items-start gap-5", device === "mobile" ? "lg:grid-cols-[minmax(0,1fr)_420px]" : "xl:grid-cols-[minmax(0,1fr)_340px]")}>
          <div className={cn(device === "mobile" && "lg:order-2")}>{frame(<ScrollMap src={absUrl(sd.snapshot_url)} data={sd} />)}</div>
          <section className={cn("rounded-xl border bg-card p-4", device === "mobile" && "lg:order-1 lg:sticky lg:top-4")}>
            <h2 className="text-sm font-semibold">{HEATMAP.howMuchSeen}</h2>
            <p className="mb-3 mt-0.5 text-xs text-muted-foreground tabular-nums">{HEATMAP.pageViews(int(sd.views ?? 0))}</p>
            <ul className="space-y-1">
              {sd.bands.map((b) => (
                <li key={b.from_pct} className="flex items-center gap-2 text-xs">
                  <span className="w-16 tabular-nums text-muted-foreground">%{b.from_pct}–{b.to_pct}</span>
                  <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full" style={{ width: `${b.reach * 100}%`, background: reachColor(b.reach) }} /></div>
                  <span data-testid="heat-reach" className="text-right font-medium tabular-nums" title={HEATMAP.reachOf(int(b.reached), int(sd.views ?? 0))}>{pct(b.reach)} <span className="text-[11px] font-normal text-muted-foreground">({ratioText(b.reached, sd.views ?? 0)})</span></span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </PageFrame>
  );
}
