"use client";
import { useMemo, useState } from "react";
import { Flame, MousePointerClick, MoveVertical, Smartphone, Monitor, AlertTriangle } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, CardSkeleton } from "@/components/states";
import { LowDataNote } from "@/components/low-data-note";
import { ClickMap, labelOf } from "@/components/heatmap/click-map";
import { ScrollMap, reachColor } from "@/components/heatmap/scroll-map";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { absUrl, useHeatmapClicks, useHeatmapPages, useHeatmapScroll } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import { int, pct } from "@/lib/format";
import { cn } from "@/lib/utils";

type Mode = "click" | "scroll";

function Seg<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { v: T; label: string; icon: React.ReactNode }[] }) {
  return (
    <div className="inline-flex rounded-lg border bg-card p-0.5 shadow-sm" role="tablist">
      {items.map((i) => (
        <button key={i.v} role="tab" aria-selected={value === i.v} onClick={() => onChange(i.v)}
          className={cn("inline-flex h-7 items-center gap-1.5 rounded-md px-3 text-sm font-medium transition-colors",
            value === i.v ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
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
  const empty = mode === "click" ? cd && cd.total === 0 : sd && sd.views === 0;
  const total = cd?.total ?? 0;
  const els = cd?.elements ?? [];

  const controls = (
    <div className="flex flex-wrap items-center gap-3">
      <Select value={path ?? ""} onValueChange={(v) => setPath(v as string)}>
        <SelectTrigger className="h-8 min-w-56 bg-card font-mono text-[13px]" aria-label="Sayfa"><SelectValue placeholder="Sayfa seç" /></SelectTrigger>
        <SelectContent>
          {pages.map((p) => <SelectItem key={p.path} value={p.path}>{p.path} <span className="ml-2 text-muted-foreground">{int(p.views)} görüntüleme</span></SelectItem>)}
        </SelectContent>
      </Select>
      <Seg value={device ?? "desktop"} onChange={(v) => f.set({ device: v })} items={[
        { v: "mobile", label: "Mobil", icon: <Smartphone className="size-3.5" /> }, { v: "desktop", label: "Masaüstü", icon: <Monitor className="size-3.5" /> }]} />
      <Seg value={mode} onChange={setMode} items={[
        { v: "click", label: "Tıklama", icon: <MousePointerClick className="size-3.5" /> }, { v: "scroll", label: "Kaydırma", icon: <MoveVertical className="size-3.5" /> }]} />
      {f.adId && <span className="rounded-full bg-accent px-2.5 py-1 text-xs font-medium text-accent-foreground">Yalnızca seçili reklamdan gelenler</span>}
    </div>
  );

  const frame = (child: React.ReactNode) => (
    <div className={cn("mx-auto w-full", device === "mobile" ? "max-w-[390px]" : "max-w-none")}>
      <div className={cn("overflow-hidden border bg-card shadow-lg", device === "mobile" ? "rounded-[2rem] border-[7px] border-slate-900 dark:border-slate-700" : "rounded-xl")}>
        {device === "desktop" && (
          <div className="flex items-center gap-1.5 border-b bg-muted/60 px-3 py-2"><span className="size-2.5 rounded-full bg-red-400" /><span className="size-2.5 rounded-full bg-amber-400" /><span className="size-2.5 rounded-full bg-green-400" />
            <span className="ml-3 truncate rounded bg-background px-2 py-0.5 font-mono text-[11px] text-muted-foreground">{path}</span></div>)}
        {child}
      </div>
    </div>
  );

  return (
    <PageFrame routeKey="/heatmap" adFilter agentPath={path}>
      {controls}
      {(pagesQ.isLoading || (path && q.isLoading)) && <CardSkeleton className="h-96" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {pagesQ.data && !pages.length && <EmptyState title={PAGES["/heatmap"].empty.title} body={PAGES["/heatmap"].empty.body} />}
      {empty && <EmptyState title={PAGES["/heatmap"].empty.title} body={PAGES["/heatmap"].empty.body} icon={<Flame className="size-5" />} />}
      {!empty && (mode === "click" ? cd?.low_data : sd?.low_data) && <LowDataNote>{`Bu sayfada seçili cihazda ${int((mode === "click" ? cd?.views : sd?.views) ?? 0)} sayfa görüntüleme var; 30'un altında harita yanıltıcı olabilir.`}</LowDataNote>}

      {mode === "click" && cd && !empty && (
        <div className={cn("grid items-start gap-5", device === "mobile" ? "lg:grid-cols-[minmax(0,1fr)_420px]" : "xl:grid-cols-[minmax(0,1fr)_340px]")}>
          <div className={cn(device === "mobile" && "lg:order-2")}>{frame(<ClickMap src={absUrl(cd.snapshot_url)} data={cd} highlight={hl} />)}</div>
          <section className={cn("rounded-xl border bg-card p-4 shadow-sm", device === "mobile" && "lg:order-1 lg:sticky lg:top-4")}>
            <h2 className="text-sm font-semibold">En çok tıklanan öğeler</h2>
            <p className="mb-3 mt-0.5 text-xs text-muted-foreground tabular-nums">{int(total)} tıklama · {path}</p>
            <ol className="space-y-1.5">
              {els.map((e, i) => {
                const share = total ? (e.clicks + e.rage) / total : 0;
                return (
                  <li key={e.key ?? JSON.stringify([e.selector, e.text.trim(), e.href ?? ""])} onMouseEnter={() => setHl(i)} onMouseLeave={() => setHl(null)}
                    className="rounded-lg border px-3 py-2 transition-colors hover:bg-accent/50">
                    <div className="flex items-center gap-2">
                      <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-slate-900 text-[10px] font-bold text-white">{i + 1}</span>
                      <span className="min-w-0 flex-1 truncate text-sm font-medium">{labelOf(e.selector, e.text)}</span>
                      <span className="text-sm font-semibold tabular-nums">{int(e.clicks + e.rage)}</span>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2 pl-7">
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(2, share * 100)}%` }} /></div>
                      <span className="w-10 text-right text-xs tabular-nums text-muted-foreground">{pct(share)}</span>
                    </div>
                    {e.rage > 0 && (
                      <p className="mt-1.5 flex items-center gap-1 pl-7 text-xs font-medium text-red-600"><AlertTriangle className="size-3" />{int(e.rage)} öfke tıklaması — tıklıyorlar ama bir şey olmuyor</p>
                    )}
                  </li>
                );
              })}
            </ol>
            <div className="mt-4 flex items-center gap-2 text-[11px] text-muted-foreground">
              <span>Az</span><span className="h-2 flex-1 rounded-full" style={{ background: "linear-gradient(90deg,#38bdf8,#4ade80,#facc15,#fb923c,#ef4444)" }} /><span>Çok</span>
            </div>
          </section>
        </div>
      )}

      {mode === "scroll" && sd && !empty && (
        <div className={cn("grid items-start gap-5", device === "mobile" ? "lg:grid-cols-[minmax(0,1fr)_420px]" : "xl:grid-cols-[minmax(0,1fr)_340px]")}>
          <div className={cn(device === "mobile" && "lg:order-2")}>{frame(<ScrollMap src={absUrl(sd.snapshot_url)} data={sd} />)}</div>
          <section className={cn("rounded-xl border bg-card p-4 shadow-sm", device === "mobile" && "lg:order-1 lg:sticky lg:top-4")}>
            <h2 className="text-sm font-semibold">Sayfanın ne kadarı görülüyor?</h2>
            <p className="mb-3 mt-0.5 text-xs text-muted-foreground tabular-nums">{int(sd.views ?? 0)} sayfa görüntüleme</p>
            <ul className="space-y-1">
              {sd.bands.map((b) => (
                <li key={b.from_pct} className="flex items-center gap-2 text-xs">
                  <span className="w-16 tabular-nums text-muted-foreground">%{b.from_pct}–{b.to_pct}</span>
                  <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full" style={{ width: `${b.reach * 100}%`, background: reachColor(b.reach) }} /></div>
                  <span className="w-9 text-right font-medium tabular-nums">{pct(b.reach)}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </PageFrame>
  );
}
