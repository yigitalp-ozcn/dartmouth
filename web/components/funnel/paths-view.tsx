"use client";
import { useCallback, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ChevronRight, LogOut } from "lucide-react";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/states";
import { RateCell } from "@/components/rate-cell";
import { useEvents, useHeatmapPages, usePaths } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { int } from "@/lib/format";
import { COMMON, PAGES, PATHS } from "@/lib/copy";
import { cn } from "@/lib/utils";
import { eventLabel } from "@/components/reports/spec";
import type { FunnelStep, PathNode, PathStartKind } from "@/lib/types";
import { NATIVE_SELECT } from "@/components/field-classes";

const sel = NATIVE_SELECT;
const START_KINDS: PathStartKind[] = ["session", "page", "event", "step"];

function Seg<V extends string>({ label, value, options, onChange }: { label: string; value: V; options: [V, string][]; onChange: (v: V) => void }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg bg-muted p-0.5">
      {options.map(([v, l]) => (
        <button key={v} type="button" aria-pressed={value === v} onClick={() => onChange(v)}
          className={cn("rounded-md px-3 py-1 text-sm transition", value === v ? "bg-background font-medium" : "text-muted-foreground hover:text-foreground")}>{l}</button>
      ))}
    </div>
  );
}

/** One node and, to its right, its children (design.md, "Yollar"). `seq` is the path from the anchor (null = Diğer). */
function Branch({ node, seq, depth, open, toggle, onPick, rootLabel, backward }: {
  backward: boolean; node: PathNode; seq: (string | null)[]; depth: number; open: Set<string>; toggle: (k: string) => void;
  onPick: (seq: (string | null)[], label: string) => void; rootLabel: string;
}) {
  const key = JSON.stringify(seq);
  const isOpen = !open.has(key);
  const kids = node.children;
  const label = depth === 0 ? rootLabel : node.path;
  const trail = [rootLabel, ...seq.map((p) => p ?? COMMON.other)].join(" → ");
  return (
    <div className="flex items-start gap-2">
      <div data-testid="path-node" data-path={node.path} data-depth={depth}
        className={cn("relative w-52 shrink-0 rounded-lg border bg-card p-2.5 transition", node.low_data && "opacity-60", kids.length > 0 && !isOpen && "border-dashed bg-muted",
          depth === 0 && "border-border-strong bg-accent-subtle")}>
        <button type="button" onClick={() => onPick(seq, trail)} className="block w-full text-left" title={PATHS.openTrail}>
          <span className={cn("block truncate text-sm font-medium", node.other ? "italic text-muted-foreground" : depth > 0 && "font-mono text-[13px]")}>{label}</span>
          <span className="mt-1 flex items-end justify-between gap-2">
            <span className="text-xs tabular-nums text-muted-foreground">
              <span className="block"><span data-testid={depth === 0 ? "path-root-sessions" : undefined} className="font-medium text-foreground">{int(node.sessions)}</span> {PATHS.sessions}</span>
              {node.exits > 0 && <span className="inline-flex items-center gap-1"><LogOut className={cn("size-3", backward && "rotate-180")} />{int(node.exits)} {backward ? PATHS.startedHere : PATHS.exited}</span>}
            </span>
            <RateCell num={node.goal_sessions} den={node.sessions} rate={node.rate} lowData={node.low_data} className="text-xs" />
          </span>
        </button>
        {kids.length > 0 && !isOpen && (
          <span data-testid="path-collapsed-badge" className="mt-1.5 inline-block rounded-full border border-dashed px-2 py-0.5 text-[11px] text-muted-foreground">{PATHS.collapsed(kids.length)}</span>
        )}
        {kids.length > 0 && (
          <button type="button" aria-label={isOpen ? PATHS.closeBranches : PATHS.openBranches} aria-expanded={isOpen}
            onClick={() => toggle(key)}
            className="absolute -right-3 top-1/2 flex size-6 -translate-y-1/2 items-center justify-center rounded-full border bg-background text-muted-foreground hover:text-foreground">
            <ChevronRight className={cn("size-3.5 transition", isOpen && "rotate-180")} />
            <span className="sr-only">{isOpen ? PATHS.open : PATHS.collapsed(kids.length)}</span>
          </button>
        )}
      </div>
      {isOpen && kids.length > 0 && (
        <div className="ml-3 flex flex-col gap-4 border-l border-dashed pl-3">
          {kids.map((c) => (
            <Branch key={c.other ? "__other" : c.path} node={c} seq={[...seq, c.other ? null : c.path]} depth={depth + 1}
              open={open} toggle={toggle} onPick={onPick} rootLabel={rootLabel} backward={backward} />
          ))}
        </div>
      )}
    </div>
  );
}

/** The Yollar tab of Huni (design.md, "Yollar"). Device and ad filters come from the Huni page; `steps` are the
 *  funnel steps for the "Huni adımı" anchor. */
export function PathsView({ steps }: { steps: FunnelStep[] }) {
  const f = useFilters();
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const go = useCallback((patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k); }
    router.replace(`${pathname}?${n.toString()}`, { scroll: false });
  }, [sp, router, pathname]);

  const startKind = (START_KINDS.includes(sp.get("start_kind") as PathStartKind) ? sp.get("start_kind") : "session") as PathStartKind;
  const direction = sp.get("direction") === "backward" ? "backward" : "forward";
  const depth = Math.min(5, Math.max(1, Number(sp.get("steps") || 4)));
  const group = sp.get("group") === "first_segment" ? "first_segment" : "exact";
  const pages = useHeatmapPages();
  const events = useEvents();
  const fallback = startKind === "page" ? pages.data?.[0]?.path
    : startKind === "event" ? events.data?.find((e) => e.type !== "page_view")?.type
    : startKind === "step" ? (steps[1] ?? steps[0])?.key : undefined;
  const start = startKind === "session" ? null : sp.get("start") || fallback || null;
  const q = usePaths({ start_kind: startKind, start, direction, steps: depth, group });
  const treeKey = JSON.stringify([f.site, f.from, f.to, f.adId, f.device, f.goal, startKind, start, direction, depth, group]);
  const [collapsed, setCollapsed] = useState<{ key: string; nodes: Set<string> }>({ key: treeKey, nodes: new Set() });
  const open = collapsed.key === treeKey ? collapsed.nodes : new Set<string>();
  const toggle = (k: string) => setCollapsed((s) => {
    const n = new Set(s.key === treeKey ? s.nodes : []);
    if (n.has(k)) n.delete(k); else n.add(k);
    return { key: treeKey, nodes: n };
  });
  const d = q.data;
  const rootLabel = d ? (startKind === "event" ? eventLabel(d.root.path) : d.root.path) : "";
  const pick = (seq: (string | null)[], label: string) => router.push(f.href("/sessions", {
    path: JSON.stringify({ start_kind: startKind, start, direction, group, seq }), node_label: label,
  }));
  const stepName = steps.find((s) => s.key === start)?.name;

  return (
    <div className="space-y-4" data-testid="paths-view">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border bg-card p-3">
        <label className="flex items-center gap-2 text-sm"><span className="text-muted-foreground">{PATHS.start}</span>
          <select aria-label={PATHS.start} className={sel} value={startKind} onChange={(e) => go({ start_kind: e.target.value === "session" ? null : e.target.value, start: null })}>
            <option value="session">{direction === "backward" ? PATHS.goal : PATHS.sessionStart}</option>
            <option value="page">{PATHS.page}</option>
            <option value="event">{PATHS.event}</option>
            <option value="step">{PATHS.step}</option>
          </select>
        </label>
        {startKind === "page" && (
          <select aria-label={PATHS.page} className={cn(sel, "max-w-56 font-mono")} value={start ?? ""} onChange={(e) => go({ start: e.target.value })}>
            {(pages.data ?? []).map((p) => <option key={p.path} value={p.path}>{p.path}</option>)}
          </select>
        )}
        {startKind === "event" && (
          <select aria-label={PATHS.event} className={cn(sel, "max-w-56")} value={start ?? ""} onChange={(e) => go({ start: e.target.value })}>
            {(events.data ?? []).filter((e) => e.type !== "page_view").map((e) => <option key={e.type} value={e.type}>{eventLabel(e.type)}</option>)}
          </select>
        )}
        {startKind === "step" && (
          <select aria-label={PATHS.step} className={cn(sel, "max-w-56")} value={start ?? ""} onChange={(e) => go({ start: e.target.value })}>
            {steps.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
          </select>
        )}
        <Seg label={PATHS.direction} value={direction} options={[["forward", PATHS.forward], ["backward", PATHS.backward]]} onChange={(v) => go({ direction: v === "forward" ? null : v })} />
        <label className="flex items-center gap-2 text-sm"><span className="text-muted-foreground">{PATHS.steps}</span>
          <select aria-label={PATHS.steps} className={sel} value={depth} onChange={(e) => go({ steps: e.target.value === "4" ? null : e.target.value })}>
            {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <Seg label={PATHS.grouping} value={group} options={[["exact", PATHS.exact], ["first_segment", PATHS.firstSegment]]} onChange={(v) => go({ group: v === "exact" ? null : v })} />
      </div>
      <p className="text-xs text-muted-foreground">
        {direction === "backward" ? PATHS.backwardNote : startKind === "step" && stepName ? PATHS.stepNote(stepName) : PATHS.forwardNote}{" "}
        {PATHS.rules}
      </p>
      {q.isLoading && <CardSkeleton className="h-96" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && d.root.sessions === 0 && <EmptyState title={PAGES["/paths"].empty.title} body={PAGES["/paths"].empty.body} className="py-12" />}
      {d && d.root.sessions > 0 && (
        <section data-testid="path-tree" className="max-w-full overflow-x-auto rounded-xl border bg-card/50 p-4">
          <Branch node={d.root} seq={[]} depth={0} open={open} toggle={toggle} onPick={pick} rootLabel={rootLabel} backward={direction === "backward"} />
        </section>
      )}
    </div>
  );
}
