"use client";
import { UI } from "@/lib/copy";
import { useState } from "react";
import { Check, ChevronDown, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export interface Step { id: number; tool: string; label: string; done: boolean }

export function Steps({ steps, running }: { steps: Step[]; running: boolean }) {
  const [open, setOpen] = useState<boolean | null>(null);
  if (!steps.length) return null;
  const isOpen = open ?? running; // auto-open while working, auto-collapse when done
  return (
    <div className="mb-3 rounded-lg border bg-muted/30">
      <button type="button" onClick={() => setOpen(!isOpen)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs font-medium text-muted-foreground">
        {running ? <Loader2 className="size-3.5 animate-spin text-accent" /> : <Check className="size-3.5 text-success" />}
        <span className="flex-1">{running ? UI.agentRunning : UI.agentDid} <span className="tabular-nums">({steps.length})</span></span>
        <ChevronDown className={cn("size-3.5 transition", isOpen && "rotate-180")} />
      </button>
      {isOpen && (
        <ul className="space-y-1.5 border-t px-3 py-2.5">
          {steps.map((s) => (
            <li key={s.id} className="flex items-center gap-2 text-sm">
              {s.done ? <Check className="size-3.5 shrink-0 text-success" /> : <Loader2 className="size-3.5 shrink-0 animate-spin text-accent" />}
              <span className={cn(s.done && "text-muted-foreground")}>{s.label}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
