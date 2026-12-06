"use client";
import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ChevronLeft, ChevronRight, PlayCircle, X, Flame, AlertTriangle, VideoOff } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { DataTable, type Column } from "@/components/data-table";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DeviceIcon, SessionBadges, STEP_LABEL } from "@/components/sessions/labels";
import { useSessions } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ERRORS, COMMON, FRUSTRATION, QUALITY, PAGES, SESSIONS_UI, T, UI2, dimensionLabel, missingDimensionLabel } from "@/lib/copy";
import { FrustrationScore } from "@/components/sessions/frustration";
import { QualityScore } from "@/components/sessions/quality";
import { browserLabel, dateTime, deviceLabel, duration, int, osLabel, pct, ratioText, sourceLabel } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { SessionRow } from "@/lib/types";

const PAGE = 50;
const stepName = (k: string) => STEP_LABEL[k] ?? k;
const dat = (k: string) => (k === "checkout" ? "ye" : k === "purchase" ? "ya" : "e");

function Toggle({ on, onClick, icon, children }: { on: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick}
      className={cn("inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-sm transition [&>svg]:size-3.5",
        on ? "border-border-strong bg-accent-subtle font-medium text-foreground" : "bg-card text-muted-foreground hover:text-foreground")}>
      {icon}{children}
    </button>
  );
}

export default function SessionsPage() {
  const f = useFilters();
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const go = useCallback((patch: Record<string, string | null>, keepPage = false) => {
    const n = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k); }
    if (!keepPage) n.delete("page");
    const qs = n.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [sp, router, pathname]);

  const goal = sp.get("goal_reached");
  const rage = sp.get("has_rage_click") === "true";
  const err = sp.get("has_error") === "true";
  const reached = sp.get("reached");
  const notReached = sp.get("not_reached");
  const source = sp.get("source");
  const campaign = sp.get("utm_campaign");
  const browser = sp.get("browser");
  const missing = sp.get("missing");
  const recMissing = sp.get("recording") === "missing";
  const firstTouch = sp.get("attribution") === "first";
  const journey = sp.get("journey");
  const level = sp.get("level");
  const pathSpec = sp.get("path");
  const nodeLabel = sp.get("node_label");
  const page = Math.max(1, Number(sp.get("page") || 1));
  const frustrated = sp.get("frustrated");
  const signal = sp.get("signal");
  const errorGroup = sp.get("error_group");
  const qualityRaw = sp.get("quality");
  const quality = qualityRaw === "high" || qualityRaw === "low" || qualityRaw === "none" ? qualityRaw : null;
  const qLabel = quality ? QUALITY[quality] : QUALITY.all;
  const frVal = signal ? `sig:${signal}` : frustrated === "true" ? "yes" : frustrated === "false" ? "no" : "__all";
  const frLabel = signal ? FRUSTRATION.chip(FRUSTRATION.signals[signal] ?? signal)
    : frustrated === "true" ? FRUSTRATION.frustrated : frustrated === "false" ? FRUSTRATION.notFrustrated : FRUSTRATION.all;

  const q = useSessions({
    goal_reached: goal === "true" ? true : goal === "false" ? false : undefined,
    has_rage_click: rage || undefined, has_error: err || undefined,
    reached: reached || undefined, not_reached: notReached || undefined,
    source, utm_campaign: campaign, browser, missing, recording: recMissing ? "missing" : undefined,
    attribution: firstTouch ? "first" : undefined,
    journey, level: journey ? level : null, path: pathSpec,
    frustrated: frustrated === "true" ? true : frustrated === "false" ? false : undefined, signal,
    error_group: errorGroup, quality,
    limit: PAGE, offset: (page - 1) * PAGE,
  });
  const d = q.data;
  const pages = d ? Math.max(1, Math.ceil(d.total / PAGE)) : 1;

  const cols: Column<SessionRow>[] = [
    { key: "t", header: SESSIONS_UI.cols.time, sortValue: (r) => r.started_at, cell: (r) => <span className="whitespace-nowrap tabular-nums">{dateTime(r.started_at)}</span> },
    { key: "dur", header: SESSIONS_UI.cols.duration, numeric: true, sortValue: (r) => r.duration_s, cell: (r) => duration(r.duration_s) },
    { key: "dev", header: SESSIONS_UI.cols.device, cell: (r) => (
      <span className="inline-flex items-center gap-2" title={`${deviceLabel(r.device)} · ${browserLabel(r.browser)} · ${osLabel(r.os)}`}>
        <DeviceIcon device={r.device} className="text-muted-foreground" />
        <span>{browserLabel(r.browser)}<span className="block text-xs text-muted-foreground">{osLabel(r.os)}</span></span>
      </span>) },
    { key: "source", header: SESSIONS_UI.cols.source, cell: (r) => sourceLabel(r.source) },
    { key: "attribution", header: SESSIONS_UI.cols.attribution, cell: (r) => <span>{r.utm_campaign ?? "—"}<span className="block font-mono text-xs text-muted-foreground">{r.ad_id ?? "—"}</span></span> },
    { key: "path", header: dimensionLabel("landing_path"), cell: (r) => <span className="font-mono text-xs">{r.landing_path}</span> },
    { key: "step", header: SESSIONS_UI.cols.furthest, cell: (r) => stepName(r.furthest_step) },
    { key: "frustration", header: FRUSTRATION.column, numeric: true, sortValue: (r) => r.frustration_score ?? -1,
      cell: (r) => <FrustrationScore score={r.frustration_score ?? null} signals={r.frustration_signals ?? null} /> },
    { key: "quality", header: <span title={QUALITY.columnHint}>{QUALITY.column}</span>, numeric: true, sortValue: (r) => r.quality_score ?? -1,
      cell: (r) => <QualityScore score={r.quality_score} qualified={r.quality_qualified} reasons={r.quality_reasons} version={r.quality_model_version} /> },
    { key: "badges", header: SESSIONS_UI.cols.status, cell: (r) => <SessionBadges rage={r.has_rage_click} error={r.has_error} goal={r.goal_reached} /> },
    { key: "rec", header: "", className: "w-10", cell: (r) => r.recording === "ok"
      ? <PlayCircle className="size-5 text-accent" aria-label={SESSIONS_UI.hasRecording} />
      : <span title={r.recording === "expired" ? T.recordingExpiredHint : T.recordingMissingHint} className="inline-flex"><VideoOff className="size-4 text-muted-foreground/70" aria-label={T.recordingMissing} /></span> },
  ];

  const hasFilters = !!(quality || errorGroup || frustrated || signal || journey || pathSpec || recMissing || firstTouch || source || campaign || browser || missing || f.adId || f.device || goal || rage || err || reached || notReached);
  const chip = (label: string, onX: () => void) => (
    <span key={label} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-accent-subtle pl-2.5 pr-1 text-sm text-foreground">
      {label}
      <button type="button" aria-label={COMMON.removeFilter} onClick={onX} className="rounded-md p-1 hover:bg-accent-subtle"><X className="size-3.5" /></button>
    </span>
  );

  return (
    <PageFrame routeKey="/sessions" adFilter>
      <div className="flex flex-wrap items-center gap-2">
        <Select value={f.device ?? "__all"} onValueChange={(v) => f.set({ device: v === "__all" ? null : (v as string) })}>
          <SelectTrigger className="h-8 min-w-36 bg-card" aria-label={UI2.device}><SelectValue>{f.device ? deviceLabel(f.device) : T.allDevices}</SelectValue></SelectTrigger>
          <SelectContent>
            <SelectItem value="__all">{T.allDevices}</SelectItem>
            <SelectItem value="mobile">{COMMON.mobile}</SelectItem>
            <SelectItem value="desktop">{COMMON.desktop}</SelectItem>
            <SelectItem value="tablet">{COMMON.tablet}</SelectItem>
          </SelectContent>
        </Select>
        <Select value={goal ?? "__all"} onValueChange={(v) => go({ goal_reached: v === "__all" ? null : (v as string) })}>
          <SelectTrigger className="h-8 min-w-48 bg-card" aria-label={SESSIONS_UI.goalFilter}>
            <SelectValue>{goal === "true" ? SESSIONS_UI.goalYes : goal === "false" ? SESSIONS_UI.goalNo : SESSIONS_UI.goalAll}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="__all">{SESSIONS_UI.goalAll}</SelectItem>
            <SelectItem value="true">{COMMON.yes}</SelectItem>
            <SelectItem value="false">{COMMON.no}</SelectItem>
          </SelectContent>
        </Select>
        <Select value={frVal} onValueChange={(v) => {
          const x = v as string;
          go({ frustrated: x === "yes" ? "true" : x === "no" ? "false" : null, signal: x.startsWith("sig:") ? x.slice(4) : null });
        }}>
          <SelectTrigger className="h-8 min-w-44 bg-card" aria-label={FRUSTRATION.filter} data-testid="frustration-filter"><SelectValue>{frLabel}</SelectValue></SelectTrigger>
          <SelectContent>
            <SelectItem value="__all">{FRUSTRATION.all}</SelectItem>
            <SelectItem value="yes">{FRUSTRATION.frustrated}</SelectItem>
            <SelectItem value="no">{FRUSTRATION.notFrustrated}</SelectItem>
            {Object.entries(FRUSTRATION.signals).map(([k, l]) => <SelectItem key={k} value={`sig:${k}`}>{FRUSTRATION.signalOption(l)}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={quality ?? "__all"} onValueChange={(v) => go({ quality: v === "__all" ? null : (v as string) })}>
          <SelectTrigger className="h-8 min-w-40 bg-card" aria-label={QUALITY.filter} data-testid="quality-filter"><SelectValue>{qLabel}</SelectValue></SelectTrigger>
          <SelectContent>
            <SelectItem value="__all">{QUALITY.all}</SelectItem>
            <SelectItem value="high">{QUALITY.high}</SelectItem>
            <SelectItem value="low">{QUALITY.low}</SelectItem>
            <SelectItem value="none">{QUALITY.none}</SelectItem>
          </SelectContent>
        </Select>
        <Toggle on={rage} icon={<Flame />} onClick={() => go({ has_rage_click: rage ? null : "true" })}>{COMMON.rage}</Toggle>
        <Toggle on={err} icon={<AlertTriangle />} onClick={() => go({ has_error: err ? null : "true" })}>{COMMON.error}</Toggle>
        <Toggle on={recMissing} icon={<VideoOff />} onClick={() => go({ recording: recMissing ? null : "missing" })}>{T.recordingMissing}</Toggle>
        {firstTouch && chip(SESSIONS_UI.firstTouch, () => go({ attribution: null }))}
        {journey && chip(`Yolculuk · ${nodeLabel ?? journey}`, () => go({ journey: null, level: null, node_label: null }))}
        {pathSpec && chip(SESSIONS_UI.pathChip(nodeLabel), () => go({ path: null, node_label: null }))}
        {reached && notReached?.includes(",")
          ? chip(SESSIONS_UI.furthestChip(stepName(reached)), () => go({ reached: null, not_reached: null }))
          : reached && notReached
          ? chip(SESSIONS_UI.reachedNot(stepName(reached), dat(reached), stepName(notReached), dat(notReached)), () => go({ reached: null, not_reached: null }))
          : <>
              {reached && chip(SESSIONS_UI.reached(stepName(reached), dat(reached)), () => go({ reached: null }))}
              {notReached && chip(SESSIONS_UI.notReached(stepName(notReached), dat(notReached)), () => go({ not_reached: null }))}
            </>}
        {source && chip(`Kaynak · ${sourceLabel(source)}`, () => go({ source: null }))}
        {campaign && chip(`Kampanya · ${campaign}`, () => go({ utm_campaign: null }))}
        {browser && chip(SESSIONS_UI.browserChip(browserLabel(browser)), () => go({ browser: null }))}
        {missing && chip(missingDimensionLabel(missing), () => go({ missing: null }))}
        {errorGroup && chip(`${ERRORS.chip} · ${errorGroup}`, () => go({ error_group: null }))}
        {hasFilters && (
          <Button variant="ghost" size="sm" onClick={() => router.replace(f.href(pathname, { ad_id: null, device: null, journey: null, level: null, path: null, node_label: null, frustrated: null, signal: null, error_group: null, quality: null }, { keepAd: false }))}>{COMMON.clearFilters}</Button>
        )}
        <span className="ml-auto text-sm text-muted-foreground tabular-nums">
          {d ? SESSIONS_UI.count(int(d.total)) : ""}
          {d && !recMissing && d.recording_rate !== null && <span title={T.recordingRateHint} data-testid="sessions-recording-rate"> · {T.recordingRate} {pct(d.recording_rate)} ({ratioText(d.recorded_sessions, d.total)})</span>}
        </span>
      </div>

      {q.isLoading && <TableSkeleton rows={10} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && d.rows.length === 0 && <EmptyState title={PAGES["/sessions"].empty.title} body={PAGES["/sessions"].empty.body} />}
      {d && d.rows.length > 0 && (
        <>
          <DataTable columns={cols} rows={d.rows} rowKey={(r) => r.id} onRowClick={(r) => router.push(f.href(`/sessions/${r.id}`, undefined, { keepAd: false }))} />
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span className="tabular-nums">{int((page - 1) * PAGE + 1)}–{int(Math.min(page * PAGE, d.total))} / {int(d.total)}</span>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go({ page: String(page - 1) }, true)}><ChevronLeft className="size-4" />{COMMON.prev}</Button>
              <span className="tabular-nums">{page} / {pages}</span>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => go({ page: String(page + 1) }, true)}>{COMMON.next}<ChevronRight className="size-4" /></Button>
            </div>
          </div>
        </>
      )}
    </PageFrame>
  );
}
