"use client";
import { REPORT_VIEW } from "@/lib/copy";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Download, Plus, Save, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DataTable, type Column } from "@/components/data-table";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/states";
import { useEvents, useReport, useSaveReport } from "@/lib/api";
import { useFilters, iso } from "@/lib/filters";
import { dateShort, int } from "@/lib/format";
import { LowDataNote } from "@/components/low-data-note";
import { LOW_ROW, LowDataMark, RateCell } from "@/components/rate-cell";
import { DeltaLine } from "@/components/delta-badge";
import { cn } from "@/lib/utils";
import type { ReportField, ReportFilter, ReportMeasure, ReportResult, ReportRow } from "@/lib/types";
import { ReportChart, fmtMeasure } from "./report-chart";
import { FIELDS, GRANULARITIES, MEASURES, OPS, TOPS, activeFilters, encodeSpec, eventLabel, measureLabel, reportTitle, toQuery, type RSpec } from "./spec";
import { NATIVE_SELECT } from "@/components/field-classes";

const sel = cn(NATIVE_SELECT, "w-full");
const CITY = REPORT_VIEW.cities;

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="space-y-1.5"><span className="block text-xs font-medium text-muted-foreground">{label}</span>{children}</div>;
}
function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: { v: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="grid gap-1 rounded-lg bg-muted p-0.5" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map((o) => (
        <button key={o.v} type="button" aria-pressed={value === o.v} onClick={() => onChange(o.v)}
          className={cn("rounded-md py-1 text-sm transition", value === o.v ? "bg-background font-medium" : "text-muted-foreground hover:text-foreground")}>{o.label}</button>
      ))}
    </div>
  );
}

/** "22 Kas–5 Ara (İstanbul) · 920 oturum · bot 12, test 3, sayfasız 40 hariç · 84 ms" (design.md) */
export function infoLine(res: ReportResult): string {
  const m = res.meta;
  const city = m.timezone.split("/").pop()!.replace(/_/g, " ");
  const ex = m.excluded;
  return REPORT_VIEW.info(`${dateShort(m.from)}–${dateShort(m.to)}`, CITY[city] ?? city, int(m.sessions), int(ex.bot), int(ex.test), int(ex.no_page_view), int(m.elapsed_ms));
}

function csv(res: ReportResult, spec: RSpec): string {
  const extra = !spec.measures.includes("sessions");    // the sessions behind each row, unless already a measure
  const head = res.columns.map((c) => c.label).concat(extra ? ["Oturum"] : []);
  const q = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = res.rows.map((r) => {
    const cells: unknown[] = [];
    for (const c of res.columns) {
      if (c.kind === "date") cells.push(r.date);
      else if (c.kind === "dimension") cells.push(r.labels[spec.breakdown.indexOf(c.key as ReportField)]);
      else cells.push(r.values[c.key as ReportMeasure]);
    }
    if (extra) cells.push(r.sessions);
    return cells.map(q).join(";");
  });
  return "﻿" + [head.map(q).join(";"), ...lines].join("\r\n");
}

export function ReportView({ spec, title }: { spec: RSpec; title?: string }) {
  const f = useFilters();
  const router = useRouter();
  const events = useEvents();
  const q = useReport(f.ready ? toQuery(spec, f.site, f.from, f.to) : null, f.goal);
  const save = useSaveReport();
  const [saveOpen, setSaveOpen] = useState(false);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(false);

  const set = (patch: Partial<RSpec>) => router.replace(f.href("/reports", { r: encodeSpec({ ...spec, ...patch }) }), { scroll: false });
  const evOptions = useMemo(() => {
    const t = new Set((events.data ?? []).map((e) => e.type)); if (spec.event) t.add(spec.event);
    return [...t];
  }, [events.data, spec.event]);
  const heading = title ?? reportTitle(spec, f.from, f.to, iso(new Date()));
  const res = q.data;
  const first = spec.measures[0];
  const cmp = spec.compare === "previous";
  const needsProp = spec.measures.some((m) => m === "sum_prop" || m === "avg_prop");

  const toggleMeasure = (m: ReportMeasure) => {
    const has = spec.measures.includes(m);
    if (has && spec.measures.length === 1) return;
    if (!has && spec.measures.length >= 4) return;
    const measures = has ? spec.measures.filter((x) => x !== m) : [...spec.measures, m];
    set({ measures, prop: measures.some((x) => x === "sum_prop" || x === "avg_prop") ? spec.prop || "value" : null });
  };
  const setFilter = (i: number, patch: Partial<ReportFilter>) =>
    set({ filters: spec.filters.map((fl, j) => (j === i ? { ...fl, ...patch } : fl)) });

  const valueCell = (m: ReportMeasure, r: ReportRow) => {
    const v = r.values[m] ?? null;
    const main = m === "cvr"
      ? <RateCell num={r.goal_sessions ?? 0} den={r.sessions} rate={v} lowData={false} fade={false} />
      : <span>{fmtMeasure(m, v)}</span>;
    return <>{main}{cmp && r.prev && <DeltaLine cur={v} prev={r.prev[m]} rate={m === "cvr"} />}</>;
  };
  const cols: Column<ReportRow>[] = res ? res.columns.map((c, i): Column<ReportRow> => {
    if (c.kind === "date") return { key: "date", header: c.label, cell: (r) => <span className="whitespace-nowrap tabular-nums">{r.date ? dateShort(r.date) : ""}</span> };
    if (c.kind === "dimension") {
      const idx = spec.breakdown.indexOf(c.key as ReportField);
      return { key: c.key, header: c.label, cell: (r) => (
        <span className={cn("inline-flex items-center gap-1.5", idx === 0 && "font-medium", r.other && "italic text-muted-foreground")}>
          {r.labels[idx]}{idx === spec.breakdown.length - 1 && r.low_data && <LowDataMark />}
        </span>) };
    }
    return { key: c.key, header: c.label, numeric: true, cell: (r) => valueCell(c.key as ReportMeasure, r), className: i === 0 ? "" : undefined };
  }).concat(spec.measures.includes("sessions") ? [] : [{ key: "n", header: REPORT_VIEW.sessions, numeric: true, cell: (r) => <span className="text-muted-foreground">{int(r.sessions)}</span> }]) : [];

  function exportCsv() {
    if (!res) return;
    const blob = new Blob([csv(res, spec)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = `rapor-${f.from}_${f.to}.csv`; a.click(); URL.revokeObjectURL(a.href);
  }

  async function doSave() {
    if (!name.trim()) return;
    // the definition only: the period comes from the date picker when the report is opened
    const qy = toQuery(spec, f.site, f.from, f.to);
    delete qy.from; delete qy.to;
    await save.mutateAsync({ name: name.trim(), spec: { ...qy, chart: spec.chart } });
    setSaveOpen(false); setSaved(true); setName("");
  }

  const totalRow: ReportRow | null = res ? { date: null, keys: [], labels: [], other: false, values: res.totals, sessions: res.sessions,
    low_data: res.low_data, goal_sessions: res.goal_sessions, prev: res.prev_totals, change: res.total_change } : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={() => router.push(f.href("/reports", { r: null }))}><ArrowLeft />{REPORT_VIEW.back}</Button>
        <div className="flex items-center gap-2">
          {saved && <span className="text-xs text-muted-foreground">{REPORT_VIEW.saved}</span>}
          <Button variant="outline" size="sm" onClick={exportCsv} disabled={!res?.rows.length}><Download />{REPORT_VIEW.csv}</Button>
          <Button size="sm" onClick={() => { setSaved(false); setSaveOpen(true); }}><Save />{REPORT_VIEW.save}</Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-4">
          <section className="rounded-xl border bg-card p-5">
            <h2 data-testid="report-title" className="text-base font-semibold leading-snug">{heading}</h2>
            {q.isLoading ? <CardSkeleton className="mt-3 h-14 w-60" /> : totalRow && (
              <div className="mt-3 flex flex-wrap gap-x-8 gap-y-3">
                {spec.measures.map((m) => (
                  <div key={m} data-testid={`report-total-${m}`}>
                    <div className="text-xs text-muted-foreground">{measureLabel(m)}{m === "sum_prop" || m === "avg_prop" ? ` · ${spec.prop || "value"}` : ""}</div>
                    <div className="text-3xl font-semibold tracking-tight tabular-nums">{fmtMeasure(m, totalRow.values[m])}</div>
                    {m === "cvr" && <div className="text-[11px] text-muted-foreground tabular-nums">{int(totalRow.goal_sessions ?? 0)} / {int(totalRow.sessions)}</div>}
                    {cmp && totalRow.prev && <DeltaLine cur={totalRow.values[m] ?? null} prev={totalRow.prev[m]} rate={m === "cvr"} />}
                  </div>
                ))}
              </div>
            )}
            <div className="mt-4 space-y-3">
              {res && res.low_data && res.rows.length > 0 && <LowDataNote sessions={res.sessions} />}
              {q.isLoading && <CardSkeleton className="h-72" />}
              {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
              {res && res.rows.length === 0 && <EmptyState title={REPORT_VIEW.emptyTitle} body={REPORT_VIEW.emptyBody} className="py-10" />}
              {res && res.rows.length > 0 && spec.chart !== "table" && (
                <>
                  <ReportChart res={res} measure={first} kind={spec.chart} label={measureLabel(first)} />
                  {spec.measures.length > 1 && <p className="text-[11px] text-muted-foreground">{REPORT_VIEW.firstMeasure(measureLabel(first).toLocaleLowerCase("tr-TR"))}</p>}
                </>
              )}
            </div>
            {res && <p data-testid="report-info" className="mt-3 border-t pt-2.5 text-xs text-muted-foreground tabular-nums">{infoLine(res)}
              {res.meta.previous && <>{REPORT_VIEW.previous(`${dateShort(res.meta.previous.from)}–${dateShort(res.meta.previous.to)}`)}{res.meta.previous.cut_at ? REPORT_VIEW.cutAt(res.meta.previous.cut_at) : ""}</>}</p>}
          </section>
          {res && res.rows.length > 0 && <DataTable columns={cols} rows={res.rows} rowKey={(r) => `${r.date}|${r.other}|${r.keys.join("|")}`} maxHeight="30rem"
            rowClassName={(r) => cn(r.low_data && LOW_ROW, r.other && "bg-muted/40")} />}
        </div>

        <aside className="h-fit space-y-4 rounded-xl border bg-card p-4 lg:sticky lg:top-4">
          <h2 className="text-sm font-semibold">{REPORT_VIEW.settings}</h2>
          <Field label={REPORT_VIEW.measures}>
            <div role="group" aria-label={REPORT_VIEW.measure} className="flex flex-wrap gap-1.5">
              {MEASURES.map((m) => {
                const on = spec.measures.includes(m.v);
                return <button key={m.v} type="button" aria-pressed={on} onClick={() => toggleMeasure(m.v)}
                  className={cn("rounded-full border px-2.5 py-1 text-xs transition", on ? "border-accent bg-accent-subtle text-foreground" : "bg-background text-muted-foreground hover:border-border-strong hover:text-foreground")}>{m.label}</button>;
              })}
            </div>
            {needsProp && <Input aria-label={REPORT_VIEW.propName} className="mt-1.5 h-8" value={spec.prop ?? "value"} placeholder="value"
              onChange={(e) => set({ prop: e.target.value.replace(/[^A-Za-z0-9_]/g, "").slice(0, 40) || "value" })} />}
          </Field>
          <Field label={REPORT_VIEW.event}>
            <select aria-label={REPORT_VIEW.event} className={sel} value={spec.event ?? ""} onChange={(e) => set({ event: e.target.value || null })}>
              <option value="">{REPORT_VIEW.allEvents}</option>
              {evOptions.map((t) => <option key={t} value={t}>{eventLabel(t)}</option>)}
            </select>
          </Field>
          <Field label={REPORT_VIEW.breakdown}>
            {[0, 1].map((i) => (
              <select key={i} aria-label={REPORT_VIEW.breakdownN(i + 1)} className={cn(sel, i && "mt-1.5")} disabled={i === 1 && !spec.breakdown[0]}
                value={spec.breakdown[i] ?? ""}
                onChange={(e) => {
                  const v = e.target.value as ReportField | "";
                  const next = [...spec.breakdown];
                  if (v) next[i] = v; else next.splice(i, i === 0 ? 2 : 1);
                  set({ breakdown: [...new Set(next.filter(Boolean))].slice(0, 2) });
                }}>
                <option value="">{i === 0 ? REPORT_VIEW.none : REPORT_VIEW.noSecond}</option>
                {FIELDS.filter((x) => x.v !== spec.breakdown[1 - i]).map((x) => <option key={x.v} value={x.v}>{x.label}</option>)}
              </select>
            ))}
          </Field>
          <Field label={REPORT_VIEW.range}>
            <p className="text-sm tabular-nums">{dateShort(f.from)} – {dateShort(f.to)} <span className="text-xs text-muted-foreground">{REPORT_VIEW.fromPicker}</span></p>
          </Field>
          <Field label={REPORT_VIEW.grouping}><Seg label={REPORT_VIEW.grouping} value={spec.granularity} options={GRANULARITIES} onChange={(g) => set({ granularity: g, chart: g === "total" ? (spec.chart === "line" ? "bar" : spec.chart) : spec.chart === "bar" ? "line" : spec.chart })} /></Field>
          <Field label={REPORT_VIEW.compare}><Seg label={REPORT_VIEW.compare} value={spec.compare} options={[{ v: "none", label: REPORT_VIEW.none }, { v: "previous", label: REPORT_VIEW.previousPeriod }]} onChange={(c) => set({ compare: c })} /></Field>
          <Field label={REPORT_VIEW.topN}>
            <select aria-label={REPORT_VIEW.topN} className={sel} value={spec.top} disabled={!spec.breakdown.length} onChange={(e) => set({ top: Number(e.target.value) })}>
              {TOPS.map((n) => <option key={n} value={n}>{REPORT_VIEW.topOption(n)}</option>)}
            </select>
          </Field>
          <Field label={REPORT_VIEW.filters}>
            <div className="space-y-2">
              {spec.filters.map((fl, i) => (
                <div key={`${i}:${spec.filters.length}:${JSON.stringify(fl)}`} data-testid="report-filter" className="space-y-1 rounded-lg border p-2">
                  <div className="flex gap-1">
                    <select aria-label={REPORT_VIEW.filterField} className={sel} value={fl.field} onChange={(e) => setFilter(i, { field: e.target.value as ReportField })}>
                      {FIELDS.map((x) => <option key={x.v} value={x.v}>{x.label}</option>)}
                    </select>
                    <button type="button" aria-label={REPORT_VIEW.removeFilter} onClick={() => set({ filters: spec.filters.filter((_, j) => j !== i) })} className="rounded-md px-1.5 text-muted-foreground hover:bg-muted"><X className="size-3.5" /></button>
                  </div>
                  <select aria-label={REPORT_VIEW.condition} className={sel} value={fl.op} onChange={(e) => {
                    const op = e.target.value as ReportFilter["op"];
                    const val = Array.isArray(fl.value) ? fl.value.join(", ") : fl.value;
                    setFilter(i, { op, value: op === "in" ? val.split(",").map((x) => x.trim()).filter(Boolean) : val });
                  }}>
                    {OPS.map((o) => <option key={o.v} value={o.v}>{o.label}</option>)}
                  </select>
                  <Input aria-label={REPORT_VIEW.value} className="h-8" placeholder={fl.op === "in" ? REPORT_VIEW.commaSeparated : REPORT_VIEW.valuePlaceholder} defaultValue={Array.isArray(fl.value) ? fl.value.join(", ") : fl.value}
                    onBlur={(e) => setFilter(i, { value: fl.op === "in" ? e.target.value.split(",").map((x) => x.trim()).filter(Boolean) : e.target.value })}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
                </div>
              ))}
              <button type="button" onClick={() => set({ filters: [...spec.filters, { field: "device", op: "eq", value: "" }] })}
                className="inline-flex items-center gap-1 text-xs font-medium text-accent-text hover:underline"><Plus className="size-3.5" />{REPORT_VIEW.addFilter}</button>
              {spec.filters.length > activeFilters(spec.filters).length && <p className="text-[11px] text-muted-foreground">{REPORT_VIEW.emptyFiltersIgnored}</p>}
            </div>
          </Field>
          <Field label={REPORT_VIEW.chart}><Seg label={REPORT_VIEW.chart} value={spec.chart} options={[{ v: "bar", label: REPORT_VIEW.charts.bar }, { v: "line", label: REPORT_VIEW.charts.line }, { v: "table", label: REPORT_VIEW.charts.table }]} onChange={(c) => set({ chart: c })} /></Field>
        </aside>
      </div>

      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{REPORT_VIEW.saveTitle}</DialogTitle>
            <DialogDescription>{REPORT_VIEW.saveBody}</DialogDescription>
          </DialogHeader>
          <Input autoFocus placeholder={REPORT_VIEW.reportName} value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && doSave()} />
          {save.isError && <p className="text-sm text-danger">{REPORT_VIEW.saveError}</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setSaveOpen(false)}>{REPORT_VIEW.cancel}</Button>
            <Button onClick={doSave} disabled={!name.trim() || save.isPending}>{REPORT_VIEW.save}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
