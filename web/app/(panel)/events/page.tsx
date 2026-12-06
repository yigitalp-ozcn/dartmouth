"use client";
import { useState } from "react";
import { Pencil, Plus, Star, Trash2 } from "lucide-react";
import { ImpactButton } from "@/components/impact/impact-button";
import { PageFrame } from "@/components/page-frame";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { DataTable, type Column } from "@/components/data-table";
import { GoalDialog } from "@/components/settings/goal-dialog";
import { eventLabel } from "@/components/reports/spec";
import { useEvents, useGoalMutations, useGoals } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { EV, IMPACT, T, UI, UI2 } from "@/lib/copy";
import { dateTime, int } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { EventCatalogItem, Goal } from "@/lib/types";

const KIND: Record<string, string> = UI.events.kinds;

export default function Page() {
  const f = useFilters();
  const events = useEvents();
  const goals = useGoals();
  const m = useGoalMutations();
  const [dlg, setDlg] = useState<{ open: boolean; goal?: Goal; match?: string }>({ open: false });

  const goalFor = (t: string) => goals.data?.find((g) => g.kind !== "page" && g.match === t);
  const toggle = (e: EventCatalogItem) => {
    const g = goalFor(e.type);
    if (g) m.remove.mutate(g.id);
    else m.create.mutate({ name: eventLabel(e.type), kind: "event", match: e.type, is_primary: false });
  };

  const evCols: Column<EventCatalogItem>[] = [
    { key: "t", header: "Olay", sortValue: (r) => r.type, cell: (r) => <span className="font-medium">{eventLabel(r.type)}<span className="ml-2 font-mono text-xs font-normal text-muted-foreground">{r.type}</span></span> },
    { key: "c", header: UI.events.count, numeric: true, sortValue: (r) => r.count, cell: (r) => int(r.count) },
    { key: "l", header: UI.events.lastSeen, sortValue: (r) => r.last_seen, cell: (r) => <span className="text-muted-foreground">{r.last_seen ? dateTime(r.last_seen) : "—"}</span> },
    { key: "impact", header: IMPACT.title, cell: (r) => <ImpactButton condition={{ has_event: r.type }} adId={f.adId} /> },
    { key: "g", header: "Hedef", cell: (r) => {
      const on = !!goalFor(r.type);
      return (
        <button type="button" role="switch" aria-checked={on} aria-label={`${eventLabel(r.type)} hedef`} onClick={(e) => { e.stopPropagation(); toggle(r); }}
          className={cn("relative h-5 w-9 rounded-full transition", on ? "bg-accent" : "bg-muted-foreground/30")}>
          <span className={cn("absolute top-0.5 size-4 rounded-full bg-background shadow transition-all", on ? "left-[18px]" : "left-0.5")} />
        </button>
      );
    } },
  ];

  return (
    <PageFrame routeKey="/events">
      {(events.isLoading || goals.isLoading) && <TableSkeleton />}
      {events.isError && <ErrorState error={events.error} onRetry={() => events.refetch()} />}

      {events.data && events.data.length === 0 && (
        <EmptyState title={EV.noEvents} body={EV.noEventsBody} cta={T.sampleCta} href={f.href("/settings")} />
      )}

      {events.data && events.data.length > 0 && (
        <>
          <section className="space-y-3">
            <div><h2 className="text-base font-semibold">{EV.eventsTitle}</h2><p className="text-sm text-muted-foreground">{EV.eventsHint}</p></div>
            <DataTable columns={evCols} rows={events.data} rowKey={(r) => r.type} defaultSort={{ key: "c", dir: "desc" }} />
          </section>

          <section className="space-y-3">
            <div className="flex items-end justify-between gap-3">
              <div><h2 className="text-base font-semibold">{EV.goalsTitle}</h2><p className="text-sm text-muted-foreground">{EV.goalsHint}</p></div>
              <Button size="sm" onClick={() => setDlg({ open: true })}><Plus />{UI2.addGoal}</Button>
            </div>
            {goals.data && goals.data.length === 0 && <EmptyState title={EV.noGoals} body={EV.noGoalsBody} className="py-8" />}
            {goals.data && goals.data.length > 0 && (
              <div className="divide-y rounded-xl border bg-card">
                {goals.data.map((g) => (
                  <div key={g.id} className="flex items-center gap-3 px-4 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 text-sm font-medium">{g.name}{g.is_primary && <Badge>{UI2.primary}</Badge>}</div>
                      <div className="text-xs text-muted-foreground">{KIND[g.kind] ?? g.kind} · <span className="font-mono">{g.match}</span></div>
                    </div>
                    {!g.is_primary && <Button variant="ghost" size="sm" onClick={() => m.update.mutate({ id: g.id, is_primary: true })}><Star />{UI2.makePrimary}</Button>}
                    <Button variant="ghost" size="icon-sm" aria-label={UI.events.edit} onClick={() => setDlg({ open: true, goal: g })}><Pencil /></Button>
                    <Button variant="ghost" size="icon-sm" aria-label={UI2.remove} disabled={g.is_primary && goals.data!.length > 1} onClick={() => m.remove.mutate(g.id)}><Trash2 /></Button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
      <GoalDialog open={dlg.open} goal={dlg.goal} onClose={() => setDlg({ open: false })} />
    </PageFrame>
  );
}
