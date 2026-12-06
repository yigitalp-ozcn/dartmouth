"use client";
import { QUALITY, UI } from "@/lib/copy";
import { QualityScore } from "@/components/sessions/quality";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { DeviceIcon } from "@/components/sessions/labels";
import { useLive } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ago, duration, int, ofThem, sourceLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

/** "Şu an sitede: 3 kişi (2'si Meta reklamından)" and the live list (design.md, "Overview: Şu an sitede") */
export function LiveIndicator() {
  const live = useLive();
  const f = useFilters();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const d = live.data;
  if (!d) return null;
  const text = d.count === 0 ? UI.live.nobody : UI.live.now(int(d.count), d.from_meta ? ofThem(d.from_meta) : null);
  return (
    <>
      <button type="button" data-testid="live-indicator" onClick={() => setOpen(true)}
        className="inline-flex min-h-8 max-w-full items-center gap-2 rounded-lg border bg-card px-2.5 py-1 text-left text-sm transition hover:border-border-strong">
        <span className={cn("relative flex size-2 shrink-0", d.count === 0 && "opacity-60")}>
          {d.count > 0 && <span className="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60" />}
          <span className={cn("relative inline-flex size-2 rounded-full", d.count > 0 ? "bg-accent" : "bg-muted-foreground")} />
        </span>
        <span className="tabular-nums">{text}</span>
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" data-testid="live-sheet" className="w-full gap-0 sm:max-w-md">
          <SheetHeader className="border-b pr-12">
            <SheetTitle>{UI.live.title}</SheetTitle>
            <SheetDescription>{UI.live.body}</SheetDescription>
          </SheetHeader>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {d.rows.length === 0 && <p className="px-4 py-10 text-center text-sm text-muted-foreground">{UI.live.nobodyDot}</p>}
            <ul className="divide-y">
              {d.rows.map((r) => (
                <li key={r.session_id}>
                  <button type="button" data-testid="live-row" onClick={() => { setOpen(false); router.push(f.href(`/sessions/${r.session_id}`, undefined, { keepAd: false })); }}
                    className="flex w-full items-start gap-3 px-4 py-3 text-left transition hover:bg-muted">
                    <DeviceIcon device={r.device} className="mt-0.5 text-muted-foreground" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{r.ad_name ?? sourceLabel(r.source)}</span>
                      <span className="block truncate font-mono text-xs text-muted-foreground">{r.page ?? "—"}</span>
                    </span>
                    <span className="shrink-0 text-right text-xs tabular-nums text-muted-foreground">
                      <span className="block">{duration(r.duration_s)} · {int(r.event_count)} olay</span>
                      <span className="block">{ago(r.last_event_at)}</span>
                      <span className="mt-0.5 flex items-center justify-end gap-1" data-testid="live-quality">{QUALITY.liveCol}
                        {r.quality_score === null || r.quality_score === undefined
                          ? <span>{QUALITY.liveWaiting}</span>
                          : <QualityScore score={r.quality_score} qualified={r.qualified} />}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
