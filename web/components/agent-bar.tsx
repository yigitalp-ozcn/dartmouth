"use client";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { ArrowUp, Sparkles } from "lucide-react";
import { useAgentSuggestions } from "@/lib/api";
import { useAgentSheet } from "@/components/agent/agent-sheet";
import { T } from "@/lib/copy";

/** Top-of-page agent input; opens the agent sheet with the question and this screen as context.
 *  `page` overrides the suggestion key (default: current route; /ads/[id] -> /ads). */
export function AgentBar({ page, path }: { page?: string; path?: string }) {
  const pathname = usePathname();
  const key = page ?? (pathname.startsWith("/sessions/") ? "/sessions" : pathname);
  const [q, setQ] = useState("");
  const sheet = useAgentSheet();
  const suggestions = useAgentSuggestions(sheet.enabled, key === "/" ? "overview" : key.replace(/^\//, ""), path).data;
  const go = (text: string) => {
    const t = text.trim();
    if (!t) return;
    setQ("");
    sheet.ask(t);
  };
  if (!sheet.enabled) return null; // hidden while loading and while the agent is off
  return (
    <div data-testid="agent-bar" className="rounded-xl border bg-card p-2 shadow-sm">
      <form onSubmit={(e) => { e.preventDefault(); go(q); }} className="flex items-center gap-2">
        <Sparkles className="ml-2 size-4 shrink-0 text-primary" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={T.agentPlaceholder} aria-label={T.agentPlaceholder}
          className="h-9 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground" />
        <button type="submit" disabled={!q.trim()} aria-label={T.agentSubmit}
          className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground transition disabled:opacity-30">
          <ArrowUp className="size-4" />
        </button>
      </form>
      <div className="mt-1.5 flex flex-wrap gap-1.5 px-1 pb-0.5">
        {(suggestions?.questions ?? []).map((s) => (
          <button key={s} type="button" onClick={() => go(s)}
            className="rounded-full border bg-background px-3 py-1 text-xs text-muted-foreground transition hover:border-primary/40 hover:text-foreground">{s}</button>
        ))}
      </div>
    </div>
  );
}
