"use client";
import { useEffect, useMemo, useRef } from "react";
import { cn } from "@/lib/utils";
import { clock } from "@/lib/format";
import type { SessionEvent } from "@/lib/types";
import { eventIcon, eventLabel } from "./labels";

export function visibleEvents(events: SessionEvent[]) {
  // Mirrors api/app/pageviews.py: an explicit page_view_id wins; a legacy event belongs to the preceding
  // page_view only when the paths match, otherwise its boundary is ambiguous and it stays as its own row.
  let current: string | null = null;
  let path: string | null | undefined = null;
  const best = new Map<string, { depth: number; event: SessionEvent }>();
  const keys = new Map<SessionEvent, string | null>();
  events.forEach((event, index) => {
    const raw = event.props?.page_view_id;
    const explicit = typeof raw === "string" && raw.trim() ? raw : null;
    if (event.type === "page_view") { current = explicit ? `id:${explicit}` : `legacy:${index}`; path = event.path; }
    const key = explicit ? `id:${explicit}` : event.path === path ? current : null;
    keys.set(event, key);
    if (event.type !== "scroll" || key === null) return;
    const pct = event.props?.scroll_pct;
    if (typeof pct !== "number" || !Number.isFinite(pct)) return;
    const depth = Math.max(0, Math.min(100, Math.round(pct)));
    const prev = best.get(key);
    if (!prev || depth > prev.depth) best.set(key, { depth, event });
  });
  return events.filter((event) => {
    const key = keys.get(event);
    return event.type !== "scroll" || key == null || !best.has(key) || best.get(key)!.event === event;
  });
}

/** Event timeline; clicking an item calls onSeek(t_ms). `currentMs` highlights the item being played. */
export function Timeline({ events, onSeek, currentMs, activeIndex }: { events: SessionEvent[]; onSeek: (ms: number) => void; currentMs?: number; activeIndex?: number | null }) {
  const list = useMemo(() => visibleEvents(events), [events]);
  const cur = useMemo(() => {
    if (activeIndex != null) return activeIndex;
    if (currentMs == null) return -1;
    let k = -1;
    list.forEach((e, i) => { if (e.t_ms <= currentMs + 150) k = i; });
    return k;
  }, [list, currentMs, activeIndex]);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    const el = refs.current[cur];
    const box = el?.parentElement;
    if (el && box) box.scrollTo({ top: el.offsetTop - box.clientHeight / 2 + el.clientHeight / 2, behavior: "smooth" });
  }, [cur]);

  return (
    <ol className="relative max-h-[640px] space-y-0.5 overflow-y-auto pr-1">
      {list.map((e, i) => {
        const { icon, tone } = eventIcon(e.type);
        const hot = e.type === "rage_click" || e.type === "js_error" || e.type === "size_chart_open";
        return (
          <li key={i} className="contents">
            <button ref={(el) => { refs.current[i] = el; }} type="button" onClick={() => onSeek(e.t_ms)}
              className={cn("group flex w-full items-start gap-2.5 rounded-lg px-2 py-1.5 text-left text-sm transition hover:bg-muted",
                i === cur && "bg-muted ring-1 ring-accent/40", i > cur && cur >= 0 && "opacity-70")}>
              <span className={cn("mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full", tone)}>{icon}</span>
              <span className="min-w-0 flex-1">
                <span className={cn("block leading-snug", hot && "font-medium")}>{eventLabel(e)}</span>
                {e.path && e.type !== "page_view" && <span className="block truncate text-xs text-muted-foreground">{e.path}</span>}
              </span>
              <span className="mt-0.5 font-mono text-xs tabular-nums text-muted-foreground group-hover:text-accent-text">{clock(e.t_ms)}</span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
