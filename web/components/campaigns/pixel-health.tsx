"use client";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Info, Settings2 } from "lucide-react";
import { AlertBox } from "@/components/alert-box";
import { StatusBadge } from "@/components/status-badge";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { buttonVariants } from "@/components/ui/button";
import { usePixelHealth } from "@/lib/api";
import { PIXEL } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import { browserLabel, deviceLabel, int, pct, ratioText } from "@/lib/format";
import type { PixelHealth, PixelSplit } from "@/lib/types";
import { CAPI_TONE } from "@/components/settings/pixel-tab";

const H = PIXEL.health;
const card = "space-y-3 rounded-xl border bg-card p-5";
const num = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toLocaleString("tr-TR", { maximumFractionDigits: 2 }));

/** The numbers of one status, written out (always numerator / denominator). */
function statusNumbers(code: string, n: Record<string, unknown>): string[] {
  const rows: string[] = [];
  if (code === "pixel_missing_pages") for (const p of (n.paths as { path: string; without: number; page_views: number; share: number }[]) ?? [])
    rows.push(`${p.path}: ${ratioText(p.without, p.page_views)} (${pct(p.share, 1)})`);
  if (code === "pixel_blocked_high") for (const g of (n.groups as { by: string; key: string; sessions: number; base: number; share: number }[]) ?? [])
    rows.push(`${g.by === "all" ? "Tümü" : g.by === "browser" ? browserLabel(g.key) : deviceLabel(g.key)}: ${ratioText(g.sessions, g.base)} (${pct(g.share, 1)})`);
  if (code === "pixel_undercount" || code === "pixel_overcount") for (const e of (n.events as { meta_event: string; ours: number; pixel: number; ratio: number }[]) ?? [])
    rows.push(`${e.meta_event}: Pixel ${int(e.pixel)} / bizim ${int(e.ours)} (${pct(e.ratio, 0)})`);
  if (code === "capi_failing") rows.push(`${ratioText(n.failed as number, n.base as number)} (${pct(n.share as number, 1)})`);
  if (code === "no_dedup") rows.push(`${ratioText(n.matched as number, n.base as number)} (${pct(n.rate as number, 1)})`);
  if (code === "no_pixel") rows.push(`${int(n.page_views as number)} sayfa görüntüleme`);
  return rows;
}

function Statuses({ data }: { data: PixelHealth }) {
  if (!data.statuses.length) return <AlertBox tone="success" icon={<CheckCircle2 />} data-testid="pixel-ok"><p>{H.ok}</p></AlertBox>;
  return (
    <div className="grid gap-3 md:grid-cols-2" data-testid="pixel-statuses">
      {data.statuses.map((s) => (
        <div key={s.code} className="space-y-2 rounded-xl border bg-card p-4" data-testid={`pixel-status-${s.code}`}>
          <div className="flex items-center gap-2 text-sm font-semibold"><AlertTriangle className="size-4 text-warning" />{H.statusTitle[s.code]}</div>
          <ul className="space-y-0.5 text-sm tabular-nums">{statusNumbers(s.code, s.numbers).map((l) => <li key={l}>{l}</li>)}</ul>
          <p className="text-xs text-muted-foreground"><span className="font-medium">Nerede kontrol edilir: </span>{H.where[s.code]}</p>
        </div>
      ))}
    </div>
  );
}

function EventsTable({ data }: { data: PixelHealth }) {
  return (
    <section className={card}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="pixel-events">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th className="py-2 pr-3 font-medium">{H.cols.event}</th>
              <th className="py-2 pr-3 text-right font-medium">{H.cols.ours}</th>
              <th className="py-2 pr-3 text-right font-medium">{H.cols.pixel}</th>
              <th className="py-2 pr-3 text-right font-medium">{H.cols.ratio}</th>
              <th className="py-2 pr-3 font-medium">{H.cols.capi}</th>
              <th className="py-2 text-right font-medium">{H.cols.meta}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.events.map((e) => (
              <tr key={e.source} data-testid={`pixel-row-${e.meta_event}`}>
                <td className="py-2 pr-3">
                  <div className="font-medium">{e.meta_event} {e.is_primary && <StatusBadge tone="accent" className="ml-1">{H.primary}</StatusBadge>}</div>
                  <div className="font-mono text-xs text-muted-foreground">{e.source}</div>
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{int(e.ours)}{e.goal_sessions !== null && <div className="text-xs text-muted-foreground">{H.goalSessions(int(e.goal_sessions))}</div>}</td>
                <td className="py-2 pr-3 text-right tabular-nums">{int(e.pixel)}</td>
                <td className="py-2 pr-3 text-right tabular-nums">{e.pixel_ratio === null ? "—" : pct(e.pixel_ratio, 0)}{e.ours < data.low_data_min && <div className="text-xs text-muted-foreground">{H.lowData}</div>}</td>
                <td className="py-2 pr-3">
                  <div className="flex flex-wrap gap-1">
                    {Object.entries(e.capi).map(([k, v]) => <StatusBadge key={k} tone={CAPI_TONE[k]}>{PIXEL.settings.status[k]}: {int(v)}</StatusBadge>)}
                    {!Object.keys(e.capi).length && <span className="text-muted-foreground">—</span>}
                  </div>
                </td>
                <td className="py-2 text-right tabular-nums" data-testid={e.is_primary ? "pixel-meta-primary" : undefined}>
                  {e.meta_reported === null ? <span className="text-xs text-muted-foreground">{e.action_type ? H.nullMeta : "—"}</span> : num(e.meta_reported)}
                  {e.action_type && <div className="font-mono text-[11px] text-muted-foreground">{e.action_type}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function SplitTable({ title, rows, label }: { title: string; rows: PixelSplit[]; label: (k: string) => string }) {
  return (
    <div>
      <h3 className="mb-1 text-xs font-medium text-muted-foreground">{title}</h3>
      <table className="w-full text-sm">
        <tbody className="divide-y">
          {rows.map((r) => (
            <tr key={r.key}>
              <td className="py-1.5 pr-3">{label(r.key)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{ratioText(r.sessions, r.base)}</td>
              <td className="py-1.5 text-right tabular-nums">{pct(r.share, 1)}{r.low_data && <span className="ml-1 text-xs text-muted-foreground">({H.lowData})</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PixelHealthView() {
  const f = useFilters();
  const q = usePixelHealth();
  if (q.isLoading) return <TableSkeleton />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data;
  if (!data) return null;
  const settings = f.href("/settings", { tab: "pixel" });
  if (!data.pixel) return <EmptyState title={H.noPixelSelected} cta={H.toSettings} href={settings} />;
  const dq = data.dataset_quality;
  return (
    <div className="space-y-4" data-testid="pixel-health">
      <AlertBox tone="info" icon={<Info />}>
        <p>{H.intro}</p>
        <p className="mt-1.5 text-xs text-muted-foreground">Pixel: {data.pixel.name ?? data.pixel.id} · <Link className="underline" href={settings}>{H.toSettings}</Link></p>
      </AlertBox>
      <Statuses data={data} />
      <EventsTable data={data} />
      <div className="grid gap-4 lg:grid-cols-2">
        <section className={card} data-testid="pixel-pages">
          <div><h2 className="text-base font-semibold">{H.pages}</h2><p className="text-sm text-muted-foreground">{H.pagesHint}</p></div>
          {data.pages_without_pixel.length === 0 ? <p className="text-sm text-muted-foreground">—</p> : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground"><tr>
                <th className="py-1.5 pr-3 font-medium">{H.pagesCols.path}</th><th className="py-1.5 pr-3 text-right font-medium">{H.pagesCols.without}</th>
                <th className="py-1.5 pr-3 text-right font-medium">{H.pagesCols.share}</th><th className="py-1.5 text-right font-medium">{H.pagesCols.sessions}</th></tr></thead>
              <tbody className="divide-y">
                {data.pages_without_pixel.map((p) => (
                  <tr key={p.path}><td className="py-1.5 pr-3 font-mono text-xs">{p.path}</td><td className="py-1.5 pr-3 text-right tabular-nums">{ratioText(p.without, p.page_views)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{pct(p.share, 1)}{p.low_data && <span className="ml-1 text-xs text-muted-foreground">({H.lowData})</span>}</td><td className="py-1.5 text-right tabular-nums">{int(p.sessions)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className={card} data-testid="pixel-not-loaded">
          <div>
            <h2 className="text-base font-semibold">{H.notLoaded}: {ratioText(data.not_loaded.sessions, data.not_loaded.base)} ({pct(data.not_loaded.share, 1)})</h2>
            <p className="text-sm text-muted-foreground">{H.notLoadedHint}</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <SplitTable title={H.byBrowser} rows={data.not_loaded.by_browser} label={browserLabel} />
            <SplitTable title={H.byDevice} rows={data.not_loaded.by_device} label={deviceLabel} />
          </div>
        </section>
      </div>
      <section className={card}>
        <div className="grid gap-4 sm:grid-cols-3">
          <div title={H.dedupHint}><div className="text-xs text-muted-foreground">{H.dedup}</div><div className="text-xl font-semibold tabular-nums" data-testid="pixel-dedup">{pct(data.dedup.rate, 1)}</div><div className="text-xs text-muted-foreground tabular-nums">{ratioText(data.dedup.matched, data.dedup.base)}</div></div>
          <div><div className="text-xs text-muted-foreground">{H.latency}</div><div className="text-xl font-semibold tabular-nums">{data.latency_s === null ? "—" : H.seconds(num(data.latency_s))}</div></div>
          <div><div className="text-xs text-muted-foreground">{H.emq}</div>
            {dq?.available ? <ul className="text-sm tabular-nums">{dq.events.map((e) => <li key={e.event_name}>{e.event_name}: {e.score === null ? "—" : num(e.score)} / 10</li>)}</ul>
              : <div className="text-sm text-muted-foreground" data-testid="pixel-emq">{H.emqUnavailable[dq?.reason ?? "meta_error"] ?? H.emqUnavailable.meta_error}</div>}
          </div>
        </div>
      </section>
      <Link href={settings} className={buttonVariants({ size: "sm", variant: "outline" })}><Settings2 />{H.toSettings}</Link>
    </div>
  );
}
