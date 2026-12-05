"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useGoalMutations } from "@/lib/api";
import type { Goal } from "@/lib/types";

const sel = "h-8 w-full rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";
const HINT: Record<string, string> = { event: "Olay adı, örneğin purchase", page: "Sayfa yolu, örneğin /tesekkurler", custom: "Özel olay adı" };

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
          <DialogTitle>{goal ? "Hedefi düzenle" : "Yeni hedef"}</DialogTitle>
          <DialogDescription>Bu olay ya da sayfaya ulaşan oturumlar dönüşüm sayılır.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">Ad</span><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Örneğin Bülten kaydı" autoFocus /></label>
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">Tür</span>
            <select className={sel} value={kind} onChange={(e) => setKind(e.target.value)}><option value="event">Olay</option><option value="page">Sayfa</option><option value="custom">Özel</option></select></label>
          <label className="block space-y-1.5"><span className="text-xs font-medium text-muted-foreground">Eşleşme</span><Input value={match} onChange={(e) => setMatch(e.target.value)} placeholder={HINT[kind]} className="font-mono" /></label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} />Birincil hedef yap</label>
          {mut.isError && <p className="text-sm text-red-600">{(mut.error as Error).message || "Kaydedilemedi."}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Vazgeç</Button>
          <Button onClick={submit} disabled={!name.trim() || !match.trim() || mut.isPending}>Kaydet</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
