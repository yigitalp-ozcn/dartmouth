"use client";
import { COMMON, UI, UI2 } from "@/lib/copy";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useGoalMutations } from "@/lib/api";
import type { Goal } from "@/lib/types";
import { NATIVE_SELECT } from "@/components/field-classes";
import { cn } from "@/lib/utils";

const sel = cn(NATIVE_SELECT, "w-full");
const HINT: Record<string, string> = UI.goalDialog.hints;

export function GoalDialog({ open, goal, onClose }: { open: boolean; goal?: Goal; onClose: () => void }) {
  const m = useGoalMutations();
  const [name, setName] = useState("");
  const [kind, setKind] = useState("event");
  const [match, setMatch] = useState("");
  const [primary, setPrimary] = useState(false);
  // reset the form when the dialog opens or switches goal (state adjusted during render, no effect)
  const formKey = open ? String(goal?.id ?? "new") : null;
  const [prevKey, setPrevKey] = useState<string | null>(null);
  if (formKey !== prevKey) {
    setPrevKey(formKey);
    if (open) { setName(goal?.name ?? ""); setKind(goal?.kind ?? "event"); setMatch(goal?.match ?? ""); setPrimary(goal?.is_primary ?? false); }
  }
  const mut = goal ? m.update : m.create;
  async function submit() {
    if (!name.trim() || !match.trim()) return;
    const body = { name: name.trim(), kind, match: match.trim(), is_primary: primary };
    if (goal) await m.update.mutateAsync({ id: goal.id, ...body }); else await m.create.mutateAsync(body);
    onClose();
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{goal ? UI.goalDialog.edit : UI.goalDialog.create}</DialogTitle>
          <DialogDescription>{UI.goalDialog.body}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">{UI.goalDialog.name}</span><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={UI.goalDialog.namePlaceholder} autoFocus /></label>
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">{UI.goalDialog.kind}</span>
            <select className={sel} value={kind} onChange={(e) => setKind(e.target.value)}><option value="event">{UI.goalDialog.kinds.event}</option><option value="page">{UI.goalDialog.kinds.page}</option><option value="custom">{UI.goalDialog.kinds.custom}</option></select></label>
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">{UI.goalDialog.match}</span><Input value={match} onChange={(e) => setMatch(e.target.value)} placeholder={HINT[kind]} className="font-mono" /></label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} />{UI2.makePrimaryGoal}</label>
          {mut.isError && <p className="text-sm text-danger">{(mut.error as Error).message || "Kaydedilemedi."}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>{COMMON.cancel}</Button>
          <Button onClick={submit} disabled={!name.trim() || !match.trim() || mut.isPending}>{UI2.save}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
