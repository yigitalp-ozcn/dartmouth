"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ErrorState, TableSkeleton } from "@/components/states";
import { useGoalMutations, useGoals, useMetaActionTypes } from "@/lib/api";
import { EV, INSIGHTS } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import type { Goal } from "@/lib/types";

function MappingPicker({ goal, suggestions }: { goal: Goal; suggestions: string[] }) {
  const m = useGoalMutations();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "saved" | "error">("idle");
  const save = async (value: string | null) => {
    setOpen(false);
    setText("");
    if ((value ?? null) === goal.meta_action_type) return;
    try {
      await m.update.mutateAsync({ id: goal.id, meta_action_type: value });
      setState("saved");
    } catch {
      setState("error");
    }
  };
  const typed = text.trim();
  const options = Array.from(new Set([...(goal.meta_action_type ? [goal.meta_action_type] : []), ...suggestions]));
  return (
    <div className="flex items-center gap-2">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger render={<Button variant="outline" size="sm" className="w-80 max-w-full justify-between font-normal"
          aria-label={`${goal.name}: ${INSIGHTS.goalsColMeta}`} />}>
          <span className={goal.meta_action_type ? "truncate font-mono text-xs" : "text-muted-foreground"}>
            {goal.meta_action_type ?? INSIGHTS.goalsNone}
          </span>
          {m.update.isPending ? <Loader2 className="animate-spin" /> : <ChevronsUpDown className="opacity-50" />}
        </PopoverTrigger>
        <PopoverContent align="start" className="w-80 p-0">
          <Command>
            <CommandInput value={text} onValueChange={setText} placeholder={INSIGHTS.goalsPlaceholder} />
            <CommandList>
              <CommandEmpty>{typed ? null : INSIGHTS.goalsSuggestEmpty}</CommandEmpty>
              {typed && !options.includes(typed) && (
                <CommandGroup>
                  <CommandItem value={`__custom ${typed}`} onSelect={() => save(typed)}>{INSIGHTS.goalsCustom(typed)}</CommandItem>
                </CommandGroup>
              )}
              {options.length > 0 && (
                <CommandGroup heading={INSIGHTS.goalsSeen}>
                  {options.map((o) => (
                    <CommandItem key={o} value={o} onSelect={() => save(o)} data-checked={o === goal.meta_action_type}>
                      <span className="truncate font-mono text-xs">{o}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              <CommandGroup>
                <CommandItem value="__none" onSelect={() => save(null)} data-checked={!goal.meta_action_type}>{INSIGHTS.goalsNone}</CommandItem>
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {state === "saved" && <span className="inline-flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400"><Check className="size-3.5" />{INSIGHTS.goalsSaved}</span>}
      {state === "error" && <span className="text-xs text-red-600 dark:text-red-400">{INSIGHTS.goalsSaveError}</span>}
    </div>
  );
}

export function GoalsTab() {
  const f = useFilters();
  const goals = useGoals();
  const types = useMetaActionTypes();
  const suggestions = (types.data ?? []).map((t) => t.action_type);
  return (
    <section className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
      <div>
        <h2 className="text-base font-semibold">{INSIGHTS.goalsMappingTitle}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{EV.goalsHint}</p>
        <p className="mt-1 text-sm text-muted-foreground">{INSIGHTS.goalsMappingHint}</p>
      </div>
      {goals.isLoading && <TableSkeleton rows={3} />}
      {goals.isError && <ErrorState error={goals.error} onRetry={() => goals.refetch()} />}
      {goals.data && (goals.data.length === 0
        ? <p className="text-sm text-muted-foreground">{INSIGHTS.goalsEmpty}</p>
        : (
          <div className="overflow-auto rounded-lg border">
            <table className="w-full text-sm">
              <thead className="bg-muted/40 text-xs text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">{INSIGHTS.goalsColGoal}</th>
                  <th className="px-3 py-2 text-left font-medium">{INSIGHTS.goalsColMatch}</th>
                  <th className="px-3 py-2 text-left font-medium">{INSIGHTS.goalsColMeta}</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {goals.data.map((g) => (
                  <tr key={g.id}>
                    <td className="px-3 py-2 font-medium">
                      {g.name}
                      {g.is_primary && <span className="ml-2 rounded-full bg-primary/10 px-1.5 py-0.5 text-[11px] font-medium text-primary">{INSIGHTS.goalsPrimary}</span>}
                    </td>
                    <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{g.match}</td>
                    <td className="px-3 py-2"><MappingPicker goal={g} suggestions={suggestions} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      <Link href={f.href("/events")} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
        {INSIGHTS.goalsMore}<ArrowRight className="size-4" />
      </Link>
    </section>
  );
}
