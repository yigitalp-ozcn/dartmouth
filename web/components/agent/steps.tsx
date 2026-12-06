"use client";
/** The agent's reasoning, shown while it works (design.md "Ajan"): a header with the elapsed time and a vertical
 * timeline of steps. "thought" steps are the model's own one-line "what and why" (no numbers); the others are the
 * tools it reads. Open while running, collapsed to one line once the answer is there. */
import { AGENT_STEPS, UI } from "@/lib/copy";
import { useEffect, useState } from "react";
import {
  AlertOctagon, BarChart3, Brain, ChevronDown, Filter, Footprints, Gauge, GitCompare, LineChart, ListChecks,
  MousePointerClick, PenLine, Radar, ScrollText, Search, ShieldCheck, Users,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface Step { id: number; tool: string; label: string; done: boolean; at?: number; end?: number }

const ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  thought: Brain, get_overview: LineChart, get_ad_metrics: BarChart3, compare: GitCompare, get_paths: Footprints,
  get_funnel: Filter, list_sessions: Users, get_session_timeline: ScrollText, list_event_types: ListChecks,
  get_findings: Search, compare_cohorts: GitCompare, get_frustration: Gauge, get_impact: Radar, query: Search,
  draft_action: PenLine, summarize_sessions: ScrollText, get_element_metrics: MousePointerClick,
  get_errors: AlertOctagon, get_audience_quality: Users, get_pixel_health: ShieldCheck, number_check: ShieldCheck,
};

function secs(ms: number) {
  return Math.max(0, Math.round(ms / 1000));
}

/** Re-renders every second while running, so the header and the open step show a live clock. */
function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return now;
}

export function Steps({ steps, running, startedAt, endedAt }: { steps: Step[]; running: boolean; startedAt?: number; endedAt?: number }) {
  const [open, setOpen] = useState<boolean | null>(null);
  const now = useNow(running);
  if (!steps.length && !running) return null;
  const isOpen = open ?? running; // auto-open while working, auto-collapse when done
  const tools = steps.filter((s) => s.tool !== "thought").length;
  const elapsed = startedAt ? secs((running ? now : endedAt ?? now) - startedAt) : null;
  const title = running ? AGENT_STEPS.running : AGENT_STEPS.done(tools);
  return (
    <div data-testid="agent-steps" className="mb-3">
      <button type="button" onClick={() => setOpen(!isOpen)} aria-expanded={isOpen}
        className="group flex items-center gap-2 rounded-md py-1 text-left text-[13px] text-muted-foreground transition hover:text-foreground">
        <Brain className={cn("size-4 shrink-0", running ? "text-accent" : "text-muted-foreground")} />
        <span className={cn("font-medium", running && "agent-shimmer")}>{title}</span>
        {elapsed !== null && <span className="tabular-nums text-muted-foreground/80">· {AGENT_STEPS.seconds(elapsed)}</span>}
        <span className="sr-only">{running ? UI.agentRunning : UI.agentDid} ({steps.length})</span>
        <ChevronDown className={cn("size-3.5 transition", isOpen && "rotate-180")} />
      </button>
      {isOpen && steps.length > 0 && (
        <ol className="relative mt-1.5 ml-[7px] space-y-0 border-l border-border pl-5">
          {steps.map((s) => {
            const Icon = ICONS[s.tool] ?? Search;
            const thought = s.tool === "thought";
            const dur = s.at ? secs((s.end ?? now) - s.at) : null;
            return (
              <li key={s.id} data-testid="agent-step" data-tool={s.tool} className="relative py-1.5">
                <span className={cn("absolute top-2 -left-[27px] flex size-[15px] items-center justify-center rounded-full border bg-background",
                  !s.done && "border-accent")}>
                  {s.done ? <Icon className="size-2.5 text-muted-foreground" /> : <span className="size-1.5 animate-pulse rounded-full bg-accent" />}
                </span>
                <div className="flex items-baseline gap-2">
                  <span className={cn("text-sm leading-snug", thought ? "italic text-foreground/85" : s.done ? "text-muted-foreground" : "text-foreground",
                    !s.done && !thought && "agent-shimmer")}>{s.label}</span>
                  {!thought && dur !== null && (s.done || running) && <span className="shrink-0 text-[11px] tabular-nums text-muted-foreground/70">{AGENT_STEPS.seconds(dur)}</span>}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
