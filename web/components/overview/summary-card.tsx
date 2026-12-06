"use client";
import { UI } from "@/lib/copy";
import Link from "next/link";
import { ArrowRight, ClipboardCheck, Gauge, PlayCircle, Sparkles, Wrench } from "lucide-react";
import { useSummary } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { useAgentSheet } from "@/components/agent/agent-sheet";
import { CardSkeleton } from "@/components/states";
import type { SummaryAction, SummarySentence } from "@/lib/types";

const ICONS: Record<SummaryAction["kind"], React.ReactNode> = {
  watch_sessions: <PlayCircle className="size-4" />,
  review_finding: <ClipboardCheck className="size-4" />,
  investigate: <Sparkles className="size-4" />,
  fix_measurement: <Wrench className="size-4" />,
};

/** `link` from the API carries only its own params; keep the current site, dates and filters (api.md). */
function useLink() {
  const f = useFilters();
  return (link: string) => {
    const [path, qs] = link.split("?");
    const extra: Record<string, string> = {};
    new URLSearchParams(qs ?? "").forEach((v, k) => { extra[k] = v; });
    return f.href(path || "/", extra);
  };
}

/** Genel bakış "Özet": rule-based sentences and up to three actions (design.md, "Overview: Özet"). Works while the agent is off. */
export function SummaryCard() {
  const q = useSummary();
  const sheet = useAgentSheet();
  const link = useLink();
  if (q.isLoading) return <CardSkeleton className="h-40" />;
  const d = q.data;
  if (!d) return null;
  const actions = d.actions.filter((a) => !a.requires_agent || sheet.enabled);
  return (
    <section aria-label={UI.summary} data-testid="summary-card" className="rounded-xl border bg-card p-4">
      <h2 className="mb-2.5 flex items-center gap-1.5 text-sm font-semibold"><Gauge className="size-4 text-accent" />{UI.summary}</h2>
      {d.sentences.length === 0
        ? <p data-testid="summary-empty" className="text-sm text-muted-foreground">{d.empty}</p>
        : <ul className="space-y-2">{d.sentences.map((s) => <Sentence key={s.kind} s={s} href={s.link ? link(s.link) : null} />)}</ul>}
      {actions.length > 0 && (
        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
          {actions.map((a) => {
            const body = (
              <>
                <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-accent-subtle text-accent-text">{ICONS[a.kind]}</span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{a.title}</span>
                  <span className="block truncate text-xs text-muted-foreground">{a.detail}</span>
                </span>
                <ArrowRight className="size-4 shrink-0 text-muted-foreground transition group-hover:translate-x-0.5 group-hover:text-accent-text" />
              </>
            );
            const cls = "group flex min-w-0 items-center gap-3 rounded-lg border bg-background p-3 text-left transition hover:border-border-strong hover:";
            return a.kind === "investigate" && a.ad_id
              ? <button key={a.kind} type="button" data-testid={`summary-action-${a.kind}`} className={cls} onClick={() => sheet.investigate(a.ad_id!, a.detail.match(/'(.+)'/)?.[1] ?? a.ad_id!)}>{body}</button>
              : a.link ? <Link key={a.kind} href={link(a.link)} data-testid={`summary-action-${a.kind}`} className={cls}>{body}</Link> : null;
          })}
        </div>
      )}
    </section>
  );
}

function Sentence({ s, href }: { s: SummarySentence; href: string | null }) {
  const rest = s.text.startsWith(s.lead) ? s.text.slice(s.lead.length) : ` ${s.text}`;
  return (
    <li data-testid={`summary-${s.kind}`} className="text-sm leading-relaxed">
      <strong className="font-semibold">{s.lead}</strong>{rest}
      {href && <Link href={href} className="ml-1.5 inline-flex items-center gap-0.5 whitespace-nowrap text-xs font-medium text-accent-text hover:underline">{s.link_label}<ArrowRight className="size-3" /></Link>}
    </li>
  );
}
