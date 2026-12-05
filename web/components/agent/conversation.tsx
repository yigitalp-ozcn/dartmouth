"use client";
import { AlertTriangle, Sparkles } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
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
          <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary"><Sparkles className="size-3.5" /></div>
          <div className="min-w-0 flex-1 space-y-3">
            <Steps steps={m.steps} running={!!m.running} />
            {m.text && <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.text}{m.running && <span className="ml-0.5 inline-block h-4 w-1.5 translate-y-0.5 animate-pulse bg-primary/60" />}</p>}
            {m.running && !m.text && m.steps.length === 0 && <div className="flex gap-1 py-2">{[0, 1, 2].map((i) => <span key={i} className="size-1.5 animate-bounce rounded-full bg-muted-foreground/50" style={{ animationDelay: `${i * 120}ms` }} />)}</div>}
            {m.findings.map((fi) => <FindingCard key={fi.id} finding={fi} currency={currency} />)}
            {m.error && <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"><AlertTriangle className="size-4" />{m.error}</div>}
          </div>
        </div>
      ))}
    </>
  );
}
