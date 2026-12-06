"use client";
import Link from "next/link";
import { ArrowRight, Bug, Globe } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { LowDataNote } from "@/components/low-data-note";
import { StatusBadge } from "@/components/status-badge";
import { ImpactButton } from "@/components/impact/impact-button";
import { useErrors } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ERRORS, PAGES } from "@/lib/copy";
import { browserLabel, dateTime, deviceLabel, int, pct, ratioText } from "@/lib/format";
import type { ErrorGroup } from "@/lib/types";

function Split({ title, items, label }: { title: string; items: Record<string, number>; label: (k: string) => string }) {
  const entries = Object.entries(items);
  if (!entries.length) return null;
  return (
    <div>
      <dt className="text-muted-foreground">{title}</dt>
      <dd className="mt-0.5 tabular-nums">{entries.slice(0, 4).map(([k, n]) => `${label(k)} ${int(n)}`).join(" · ")}</dd>
    </div>
  );
}

function GroupCard({ g, total }: { g: ErrorGroup; total: number }) {
  const f = useFilters();
  const label = ERRORS.groupLabel(g);
  return (
    <li className="rounded-xl border bg-card p-4" data-testid="error-group">
      <div className="flex flex-wrap items-start gap-2">
        <StatusBadge tone={g.kind === "js" ? "danger" : "warning"} icon={g.kind === "js" ? <Bug /> : <Globe />}>{g.kind === "js" ? ERRORS.js : ERRORS.api}</StatusBadge>
        <div className="min-w-0 flex-1">
          <p className="break-words font-mono text-[13px] font-medium">{label}</p>
          {g.kind === "js" && g.file && <p className="mt-0.5 font-mono text-xs text-muted-foreground">{g.file}{g.line != null ? `:${g.line}` : ""}</p>}
        </div>
        <div className="text-right">
          <p className="text-lg font-semibold tabular-nums">{int(g.sessions)} <span className="text-xs font-normal text-muted-foreground">{ERRORS.sessions}</span></p>
          <p className="text-xs tabular-nums text-muted-foreground" title={ERRORS.shareOf(int(g.sessions), int(total))}>
            {ERRORS.share} {pct(g.share, 1)} ({ratioText(g.sessions, total)}) · {ERRORS.events(int(g.events))}
          </p>
        </div>
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div><dt className="text-muted-foreground">{ERRORS.firstSeen}</dt><dd className="mt-0.5 tabular-nums">{dateTime(g.first_seen)}</dd></div>
        <div><dt className="text-muted-foreground">{ERRORS.lastSeen}</dt><dd className="mt-0.5 tabular-nums">{dateTime(g.last_seen)}</dd></div>
        <Split title={ERRORS.devices} items={g.devices} label={deviceLabel} />
        <Split title={ERRORS.browsers} items={g.browsers} label={browserLabel} />
        {g.ads.length > 0 && (
          <div className="sm:col-span-2 lg:col-span-4">
            <dt className="text-muted-foreground">{ERRORS.ads}</dt>
            <dd className="mt-0.5 flex flex-wrap gap-x-3 gap-y-1 tabular-nums">
              {g.ads.map((a) => (
                <Link key={a.ad_id} href={f.href("/sessions", { error_group: g.id, ad_id: a.ad_id }, { keepAd: false })} className="hover:underline">
                  {a.name ?? a.ad_id} <span className="text-muted-foreground">{int(a.sessions)}</span>
                </Link>
              ))}
            </dd>
          </div>
        )}
      </dl>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-3 text-sm">
        <span className="text-xs text-muted-foreground">{ERRORS.samples}:</span>
        {g.sample_sessions.slice(0, 5).map((sid) => (
          <Link key={sid} href={f.href(`/sessions/${sid}`)} className="font-mono text-xs text-accent-text hover:underline" data-testid="error-sample">{sid.slice(0, 12)}</Link>
        ))}
        <Link href={f.href("/sessions", { error_group: g.id })} className="inline-flex items-center gap-1 text-xs font-medium text-accent-text hover:underline" data-testid="error-sessions">
          {ERRORS.allSessions}<ArrowRight className="size-3.5" />
        </Link>
        <ImpactButton condition={g.condition} adId={f.adId} label={label} className="ml-auto" />
      </div>
    </li>
  );
}

export default function ErrorsPage() {
  const q = useErrors();
  const d = q.data;
  return (
    <PageFrame routeKey="/errors" adFilter>
      {q.isLoading && <TableSkeleton />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && d.low_data && <LowDataNote>{ERRORS.lowData(int(d.total_sessions))}</LowDataNote>}
      {d && !d.groups.length && <EmptyState title={PAGES["/errors"].empty.title} body={PAGES["/errors"].empty.body} icon={<Bug className="size-5" />} />}
      {d && d.groups.length > 0 && (
        <>
          <p className="text-sm text-muted-foreground tabular-nums" data-testid="errors-summary">
            {ERRORS.summary(int(d.error_sessions), int(d.total_sessions), pct(d.total_sessions ? d.error_sessions / d.total_sessions : null, 1))}
          </p>
          <ul className="space-y-3">{d.groups.map((g) => <GroupCard key={g.id} g={g} total={d.total_sessions} />)}</ul>
        </>
      )}
    </PageFrame>
  );
}
