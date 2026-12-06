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
  const suggestions = useAgentSuggestions(sheet.enabled, key === "/dashboard" ? "overview" : key.replace(/^\//, ""), path).data;
  const go = (text: string) => {
    const t = text.trim();
    if (!t) return;
    setQ("");
    sheet.ask(t);
  };
  if (!sheet.enabled) return null; // hidden while loading and while the agent is off
  return (
    <div data-testid="agent-bar" className="flex flex-wrap items-center gap-2">
      <form onSubmit={(e) => { e.preventDefault(); go(q); }}
        className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-full border bg-card pr-1.5 pl-4 transition-colors duration-150 focus-within:border-border-strong">
        <Sparkles aria-hidden strokeWidth={1.5} className="size-4 shrink-0 text-accent" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={T.agentPlaceholder} aria-label={T.agentPlaceholder}
          className="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground" />
        <button type="submit" disabled={!q.trim()} aria-label={T.agentSubmit}
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition-opacity duration-150 disabled:opacity-30">
          <ArrowUp strokeWidth={1.5} className="size-4" />
        </button>
      </form>
      <div className="flex flex-wrap gap-1.5">
        {(suggestions?.questions ?? []).map((s) => (
          <button key={s} type="button" onClick={() => go(s)}
            className="rounded-full border bg-card px-3.5 py-2 text-xs text-muted-foreground transition-colors duration-150 hover:border-border-strong hover:text-foreground">{s}</button>
        ))}
      </div>
    </div>
  );
}
