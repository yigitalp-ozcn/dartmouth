"use client";
import { Loader2, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AlertBox } from "@/components/alert-box";
import { useAgentSheet } from "@/components/agent/agent-sheet";
import { useCreateSessionSummary, useSessionSummary } from "@/lib/api";
import { SUMMARY } from "@/lib/copy";
import { dateTime } from "@/lib/format";

/** "Özetle": model text from the masked timeline (metrics.md, "Session summary"); hidden while the agent is off. */
export function SessionSummaryCard({ id }: { id: string }) {
  const agent = useAgentSheet();
  const cached = useSessionSummary(id, agent.enabled);
  const create = useCreateSessionSummary(id);
  if (!agent.enabled) return null;
  const s = cached.data?.summary ?? create.data?.summary ?? null;
  const status = (create.error as { status?: number } | null)?.status;
  return (
    <section className="rounded-xl border bg-card p-4" data-testid="session-summary">
      <div className="flex items-center gap-2">
        <h2 className="text-sm font-semibold">{SUMMARY.title}</h2>
        {!s && (
          <Button size="sm" variant="outline" className="ml-auto" onClick={() => create.mutate()} disabled={create.isPending || cached.isLoading}
            data-testid="summary-create">
            {create.isPending ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
            {create.isPending ? SUMMARY.working : SUMMARY.button}
          </Button>
        )}
      </div>
      {s && (
        <>
          <p className="mt-2 text-sm leading-relaxed" data-testid="summary-text">{s.text}</p>
          <p className="mt-2 text-[11px] leading-snug text-muted-foreground">
            {s.source === "template" ? SUMMARY.template : SUMMARY.note} · {dateTime(s.created_at)}
          </p>
        </>
      )}
      {create.isError && <AlertBox tone="warning" className="mt-2">{status === 409 ? SUMMARY.agentOff : SUMMARY.failed}</AlertBox>}
    </section>
  );
}
