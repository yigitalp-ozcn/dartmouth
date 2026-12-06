"use client";
import Link from "next/link";
import { ArrowRight, BarChart3, Megaphone, Smartphone, CalendarDays, FileText, Trash2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/states";
import { useDeleteReport, useSavedReports } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES, REPORT_VIEW } from "@/lib/copy";
import { DEFAULT_SPEC, PRESETS, encodeSpec, normalizeSpec, eventLabel, fieldLabel, measureLabel } from "./spec";

const ICONS = [Megaphone, Smartphone, CalendarDays, FileText, BarChart3];

export function ReportsLanding() {
  const f = useFilters();
  const saved = useSavedReports();
  const del = useDeleteReport();

  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">{REPORT_VIEW.presets}</h2>
          <Link href={f.href("/reports", { r: encodeSpec(DEFAULT_SPEC) })} className="inline-flex items-center gap-1 text-sm font-medium text-accent-text hover:underline"><Plus className="size-4" />{REPORT_VIEW.blank}</Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          {PRESETS.map((p, i) => {
            const Icon = ICONS[i] ?? BarChart3;
            return (
              <Link key={p.title} href={f.href("/reports", { r: encodeSpec(p.spec) })}
                className="group flex flex-col gap-2 rounded-xl border bg-card p-4 transition hover:border-border-strong hover:shadow">
                <span className="flex size-9 items-center justify-center rounded-lg bg-muted text-muted-foreground"><Icon className="size-4.5" /></span>
                <span className="text-sm font-semibold leading-snug">{p.title}</span>
                <span className="text-xs text-muted-foreground">{p.body}</span>
                <span className="mt-auto flex items-center gap-1 pt-1 text-xs font-medium text-accent-text opacity-0 transition group-hover:opacity-100">{REPORT_VIEW.openReport}<ArrowRight className="size-3" /></span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold">{REPORT_VIEW.savedReports}</h2>
        {saved.data && saved.data.length === 0 && <EmptyState title={PAGES["/reports"].empty.title} body={PAGES["/reports"].empty.body} className="py-10" />}
        <div className="divide-y rounded-xl border bg-card">
          {(saved.data ?? []).map((r) => {
            const s = normalizeSpec(r.spec as unknown as Record<string, unknown>);
            return (
              <div key={r.id} className="flex items-center gap-3 px-4 py-3">
                <Link href={f.href("/reports", { r: encodeSpec(s) })} className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium hover:text-accent-text">{r.name}</span>
                  <span className="text-xs text-muted-foreground">{s.event ? eventLabel(s.event) : REPORT_VIEW.allEvents} · {s.measures.map(measureLabel).join(", ")}
                    {s.breakdown.length ? ` · ${s.breakdown.map(fieldLabel).join(" × ")}` : ""}{s.granularity === "day" ? REPORT_VIEW.daily : s.granularity === "week" ? REPORT_VIEW.weekly : ""}</span>
                </Link>
                <Button variant="ghost" size="icon-sm" aria-label={REPORT_VIEW.remove} onClick={() => del.mutate(r.id)}><Trash2 /></Button>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
