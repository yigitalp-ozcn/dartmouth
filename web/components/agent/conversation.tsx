"use client";
import { AlertTriangle, Sparkles } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertBox } from "@/components/alert-box";
import { FindingCard } from "./finding-card";
import { Steps } from "./steps";
import type { Msg } from "@/lib/agent-chat";

/** The message list of an agent conversation (steps, answer, finding cards). */
export function Conversation({ msgs, loading, currency, compact }: { msgs: Msg[]; loading?: boolean; currency: string | null; compact?: boolean }) {
  return (
    <>
      {loading && <><Skeleton className="h-12" /><Skeleton className="h-32" /></>}
      {msgs.map((m) => m.role === "user" ? (
        <div key={m.id} className="flex justify-end"><div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm text-primary-foreground">{m.text}</div></div>
      ) : (
        <div key={m.id} data-testid="agent-answer" className={compact ? "flex gap-2" : "flex gap-3"}>
          <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-accent-subtle text-accent-text"><Sparkles className="size-3.5" /></div>
          <div className="min-w-0 flex-1 space-y-3">
            {(m.steps.length > 0 || (m.running && !m.text)) && <Steps steps={m.steps} running={!!m.running && !m.text} startedAt={m.startedAt} endedAt={m.endedAt} />}
            {m.text && <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.text}{m.running && <span className="ml-0.5 inline-block h-4 w-1.5 translate-y-0.5 animate-pulse bg-accent/60" />}</p>}
            {m.findings.map((fi) => <FindingCard key={fi.id} finding={fi} currency={currency} />)}
            {m.error && <AlertBox tone="danger" icon={<AlertTriangle />}>{m.error}</AlertBox>}
          </div>
        </div>
      ))}
    </>
  );
}
