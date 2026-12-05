"use client";
import Link from "next/link";
import { CheckCircle2, Circle, Rocket } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSetup } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { T } from "@/lib/copy";

export function SetupPopover() {
  const f = useFilters();
  const q = useSetup();
  const list = q.data?.checklist ?? [];
  const done = list.filter((c) => c.done).length;
  const pctDone = list.length ? (done / list.length) * 100 : 0;
  return (
    <Popover>
      <PopoverTrigger render={<Button variant="outline" className="bg-card" />}>
        <Rocket aria-hidden strokeWidth={1.5} className="size-3.5 text-muted-foreground" />{T.setup}
        <span className="tabular-nums text-muted-foreground">{done}/{list.length || "–"}</span>
        {/* Orange dot only while the checklist is unfinished. */}
        {list.length > 0 && done < list.length && <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-accent" />}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 gap-3 p-3">
        <div>
          <div className="flex items-center justify-between text-sm font-semibold"><span>{T.setup}</span><span className="tabular-nums text-muted-foreground">{done}/{list.length}</span></div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-accent transition-all" style={{ width: `${pctDone}%` }} /></div>
        </div>
        <ul className="space-y-1">
          {list.map((c) => (
            <li key={c.key} className="flex items-center gap-2 rounded-md px-1 py-1 text-sm">
              {c.done ? <CheckCircle2 aria-hidden strokeWidth={1.5} className="size-4 text-success" /> : <Circle aria-hidden strokeWidth={1.5} className="size-4 text-subtle-foreground" />}
              {c.key === "meta" && !c.done ? <Link href={f.href("/settings", { tab: "meta" })} className="text-accent-text hover:underline">{c.label}</Link>
                : <span className={c.done ? "text-muted-foreground line-through" : ""}>{c.label}</span>}
            </li>
          ))}
        </ul>
        <Link href={f.href("/setup")} className={buttonVariants({ size: "sm" })}>{done === list.length && list.length ? T.setupDone : T.setupOpen}</Link>
      </PopoverContent>
    </Popover>
  );
}
