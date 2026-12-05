"use client";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Download, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DataTable, type Column } from "@/components/data-table";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/states";
import { useEvents, useQueryReport, useSaveReport } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { dateShort, dimLabel, int } from "@/lib/format";
import { LowDataNote } from "@/components/low-data-note";
import { LOW_ROW, LowDataMark } from "@/components/rate-cell";
import { cn } from "@/lib/utils";
import { ReportChart } from "./report-chart";
import { BREAKDOWNS, DEVICES, GRANULARITIES, MEASURES, encodeSpec, eventLabel, toQuery, type RSpec } from "./spec";

const sel = "h-8 w-full rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">{label}</span>{children}</label>;
}

export function ReportView({ spec, title }: { spec: RSpec; title?: string }) {
  const f = useFilters();
  const router = useRouter();
  const events = useEvents();
  const q = useQueryReport(f.ready ? toQuery(spec, f.site, f.from, f.to) : null);
  const save = useSaveReport();
  const [saveOpen, setSaveOpen] = useState(false);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(false);

  const set = (patch: Partial<RSpec>) => router.replace(f.href("/reports", { r: encodeSpec({ ...spec, ...patch }) }), { scroll: false });
  const evOptions = useMemo(() => {
    const t = new Set((events.data ?? []).map((e) => e.type)); t.add(spec.event);
    return [...t];
  }, [events.data, spec.event]);

  const measureLabel = MEASURES.find((m) => m.v === spec.measure)!.label;
  const bdLabel = BREAKDOWNS.find((b) => b.v === (spec.breakdown ?? "none"))!.label;
  const heading = title ?? `${eventLabel(spec.event)}${spec.breakdown ? ` · ${bdLabel} kırılımı` : ""}${spec.device ? ` · ${DEVICES.find((d) => d.v === spec.device)?.label}` : ""}`;
  const res = q.data;

  // rows: [date, breakdown, value, sessions, low_data] (api.md)
  type Row = (string | number | boolean | null)[];
  const cols: Column<Row>[] = [
    ...(spec.granularity === "day" ? [{ key: "d", header: "Tarih", sortValue: (r: Row) => String(r[0]), cell: (r: Row) => dateShort(String(r[0])) }] : []),
    ...(spec.breakdown ? [{ key: "b", header: bdLabel, sortValue: (r: Row) => String(r[1]), cell: (r: Row) => <span className="inline-flex items-center gap-1.5 font-medium">{dimLabel(spec.breakdown, r[1] === null ? null : String(r[1])) ?? "(yok)"}{r[4] === true && <LowDataMark />}</span> }] : []),
    { key: "v", header: measureLabel, numeric: true, sortValue: (r) => Number(r[2]), cell: (r) => int(Number(r[2])) },
    { key: "n", header: "Oturum", numeric: true, sortValue: (r) => Number(r[3]), cell: (r) => <span className="text-muted-foreground">{int(Number(r[3]))}</span> },
  ];

  function exportCsv() {
    if (!res) return;
    const head = [spec.granularity === "day" ? "Tarih" : null, spec.breakdown ? bdLabel : null, measureLabel, "Oturum"].filter(Boolean) as string[];
    const lines = res.rows.map((r) => [spec.granularity === "day" ? r[0] : null, spec.breakdown ? r[1] : null, r[2], r[3]].filter((_, i) => (i === 0 ? spec.granularity === "day" : i === 1 ? !!spec.breakdown : true)).map((c) => `"${String(c ?? "").replace(/"/g, '""')}"`).join(","));
    const blob = new Blob(["﻿" + [head.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = `rapor-${spec.event}-${f.from}_${f.to}.csv`; a.click(); URL.revokeObjectURL(a.href);
  }

  async function doSave() {
    if (!name.trim()) return;
    await save.mutateAsync({ name: name.trim(), spec: { ...toQuery(spec, f.site, f.from, f.to), chart: spec.chart } as never });
    setSaveOpen(false); setSaved(true); setName("");
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={() => router.push(f.href("/reports", { r: null }))}><ArrowLeft />Raporlar</Button>
        <div className="flex items-center gap-2">
          {saved && <span className="text-xs text-muted-foreground">Kaydedildi</span>}
          <Button variant="outline" size="sm" onClick={exportCsv} disabled={!res?.rows.length}><Download />Dışa aktar</Button>
          <Button size="sm" onClick={() => { setSaved(false); setSaveOpen(true); }}><Save />Kaydet</Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="space-y-4">
          <section className="rounded-xl border bg-card p-5 shadow-sm">
            <p className="text-sm text-muted-foreground">{heading}</p>
            {q.isLoading ? <CardSkeleton className="mt-2 h-14 w-40" /> : (
              <p className="mt-1 text-5xl font-semibold tracking-tight tabular-nums">{int(res?.total ?? 0)}
                <span className="ml-2 text-sm font-normal text-muted-foreground">{measureLabel.toLowerCase()} · {dateShort(f.from)} – {dateShort(f.to)}</span></p>
            )}
            <div className="mt-4 space-y-3">
              {res && res.low_data && res.rows.length > 0 && <LowDataNote sessions={res.sessions} />}
              {q.isLoading && <CardSkeleton className="h-72" />}
              {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
              {res && res.rows.length === 0 && <EmptyState title="Bu seçimde veri yok" body="Seçili tarih aralığında bu olay için kayıt bulunamadı. Olayı ya da tarih aralığını değiştir." className="py-10" />}
              {res && res.rows.length > 0 && <ReportChart res={res} spec={spec} kind={spec.chart} label={eventLabel(spec.event)} />}
            </div>
          </section>
          {res && res.rows.length > 0 && <DataTable columns={cols} rows={res.rows} rowKey={(r) => `${r[0]}|${r[1]}`} defaultSort={spec.granularity === "day" ? { key: "d", dir: "asc" } : { key: "v", dir: "desc" }} maxHeight="22rem"
            rowClassName={(r) => (r[4] === true ? LOW_ROW : "")} />}
        </div>

        <aside className="h-fit space-y-4 rounded-xl border bg-card p-4 shadow-sm lg:sticky lg:top-4">
          <h2 className="text-sm font-semibold">Rapor ayarları</h2>
          <Field label="Olay">
            <select className={sel} value={spec.event} onChange={(e) => set({ event: e.target.value })}>
              {evOptions.map((t) => <option key={t} value={t}>{eventLabel(t)}</option>)}
            </select>
          </Field>
          <Field label="Ölçü">
            <select className={sel} value={spec.measure} onChange={(e) => set({ measure: e.target.value as RSpec["measure"] })}>
              {MEASURES.map((m) => <option key={m.v} value={m.v}>{m.label}</option>)}
            </select>
          </Field>
          <Field label="Kırılım">
            <select className={sel} value={spec.breakdown ?? "none"} onChange={(e) => set({ breakdown: e.target.value === "none" ? null : (e.target.value as RSpec["breakdown"]) })}>
              {BREAKDOWNS.map((b) => <option key={b.v} value={b.v}>{b.label}</option>)}
            </select>
          </Field>
          <Field label="Gruplama">
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-0.5">
              {GRANULARITIES.map((g) => (
                <button key={g.v} type="button" onClick={() => set({ granularity: g.v, chart: g.v === "day" ? "line" : "bar" })}
                  className={cn("rounded-md py-1 text-sm transition", spec.granularity === g.v ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>{g.label}</button>
              ))}
            </div>
          </Field>
          <Field label="Filtre: cihaz">
            <select className={sel} value={spec.device ?? "all"} onChange={(e) => set({ device: e.target.value === "all" ? null : e.target.value })}>
              {DEVICES.map((d) => <option key={d.v} value={d.v}>{d.label}</option>)}
            </select>
          </Field>
          <Field label="Grafik türü">
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-0.5">
              {([["bar", "Çubuk"], ["line", "Çizgi"]] as const).map(([v, l]) => (
                <button key={v} type="button" onClick={() => set({ chart: v })}
                  className={cn("rounded-md py-1 text-sm transition", spec.chart === v ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>{l}</button>
              ))}
            </div>
          </Field>
        </aside>
      </div>

      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Raporu kaydet</DialogTitle>
            <DialogDescription>Kaydedilen raporlar Raporlar sayfasında listelenir.</DialogDescription>
          </DialogHeader>
          <Input autoFocus placeholder="Rapor adı" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && doSave()} />
          {save.isError && <p className="text-sm text-red-600">Kaydedilemedi. Tekrar dene.</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setSaveOpen(false)}>Vazgeç</Button>
            <Button onClick={doSave} disabled={!name.trim() || save.isPending}>Kaydet</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
