"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, BarChart3, Megaphone, Smartphone, CalendarDays, FileText, Sparkles, Trash2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/states";
import { useDeleteReport, useSavedReports } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES } from "@/lib/copy";
import { DEFAULT_SPEC, PRESETS, encodeSpec, fromQuery, eventLabel } from "./spec";

const ICONS = [Megaphone, Smartphone, CalendarDays, FileText];

export function ReportsLanding() {
  const f = useFilters();
  const router = useRouter();
  const [q, setQ] = useState("");
  const saved = useSavedReports();
  const del = useDeleteReport();
  const go = (e: React.FormEvent) => { e.preventDefault(); if (q.trim()) router.push(f.href("/agent", { q: q.trim() })); };

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border bg-card px-6 py-8 shadow-sm">
        <h2 className="text-xl font-semibold tracking-tight">Ne görmek istiyorsun?</h2>
        <p className="mt-1 text-sm text-muted-foreground">Sorunu yaz, ajan verine bakıp yanıtlasın; ya da aşağıdan hazır bir rapor aç.</p>
        <form onSubmit={go} className="mt-4 flex gap-2">
          <div className="relative flex-1">
            <Sparkles className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-primary" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Örneğin: Hangi reklam form getiriyor?"
              className="h-11 w-full rounded-xl border border-input bg-background pl-9 pr-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" />
          </div>
          <Button type="submit" size="lg" className="h-11 px-5" disabled={!q.trim()}>Sor<ArrowRight /></Button>
        </form>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Reklam soruları</h2>
          <Link href={f.href("/reports", { r: encodeSpec(DEFAULT_SPEC) })} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"><Plus className="size-4" />Boş rapor</Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {PRESETS.map((p, i) => {
            const Icon = ICONS[i] ?? BarChart3;
            return (
              <Link key={p.title} href={f.href("/reports", { r: encodeSpec(p.spec) })}
                className="group flex flex-col gap-2 rounded-xl border bg-card p-4 shadow-sm transition hover:border-primary/40 hover:shadow">
                <span className="flex size-9 items-center justify-center rounded-lg bg-accent text-accent-foreground"><Icon className="size-4.5" /></span>
                <span className="text-sm font-semibold leading-snug">{p.title}</span>
                <span className="text-xs text-muted-foreground">{p.body}</span>
                <span className="mt-auto flex items-center gap-1 pt-1 text-xs font-medium text-primary opacity-0 transition group-hover:opacity-100">Raporu aç<ArrowRight className="size-3" /></span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold">Kayıtlı raporlar</h2>
        {saved.data && saved.data.length === 0 && <EmptyState title={PAGES["/reports"].empty.title} body={PAGES["/reports"].empty.body} className="py-10" />}
        <div className="divide-y rounded-xl border bg-card shadow-sm">
          {(saved.data ?? []).map((r) => {
            const s = fromQuery(r.spec);
            return (
              <div key={r.id} className="flex items-center gap-3 px-4 py-3">
                <Link href={f.href("/reports", { r: encodeSpec(s) })} className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium hover:text-primary">{r.name}</span>
                  <span className="text-xs text-muted-foreground">{eventLabel(s.event)}{s.breakdown ? ` · ${s.breakdown}` : ""}{s.granularity === "day" ? " · günlük" : ""}</span>
                </Link>
                <Button variant="ghost" size="icon-sm" aria-label="Sil" onClick={() => del.mutate(r.id)}><Trash2 /></Button>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
