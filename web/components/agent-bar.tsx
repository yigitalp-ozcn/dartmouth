"use client";
import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUp, Sparkles } from "lucide-react";
import { useAgentStatus, useAgentSuggestions } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { T, suggestionsFor } from "@/lib/copy";

/** Top-of-page agent input. `page` overrides the suggestion key (default: current route; /ads/[id] -> /ads). */
export function AgentBar({ page }: { page?: string }) {
  const f = useFilters();
  const router = useRouter();
  const pathname = usePathname();
  const key = page ?? (pathname.startsWith("/sessions/") ? "/sessions" : pathname);
  const [q, setQ] = useState("");
  const status = useAgentStatus();
  const names = useAgentSuggestions(status.data?.mode === "llm").data;
  const go = (text: string) => {
    const t = text.trim();
    if (!t) return;
    router.push(f.href("/agent", { q: t, page: key === "/" ? "overview" : key.slice(1) }));
  };
  if (status.data?.mode !== "llm") return null; // hidden while loading and while the agent is off
  return (
    <div className="rounded-xl border bg-card p-2 shadow-sm">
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
        {suggestionsFor(key, { ad: names?.ad?.name, page: names?.page, goal: names?.goal }).map((s) => (
          <button key={s} type="button" onClick={() => go(s)}
            className="rounded-full border bg-background px-3 py-1 text-xs text-muted-foreground transition hover:border-primary/40 hover:text-foreground">{s}</button>
        ))}
      </div>
    </div>
  );
}
