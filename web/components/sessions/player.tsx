"use client";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import "rrweb-player/dist/style.css";
import { T } from "@/lib/copy";

/** A recording plays only with an rrweb full snapshot (event type 2); without it the player is a blank box. */
export const isPlayable = (events: unknown[] | undefined) =>
  !!events?.some((e) => (e as { type?: number })?.type === 2);

export interface PlayerHandle { seek: (sessionMs: number, play?: boolean) => void }

/**
 * rrweb-player, client-only. `startedAt` = session started_at (ms epoch); session t_ms are converted into
 * recording time (recording's first event may not coincide with started_at).
 */
export const RecordingPlayer = forwardRef<PlayerHandle, {
  events: unknown[]; startedAt: number; initialMs?: number; onTime?: (sessionMs: number) => void;
}>(function RecordingPlayer({ events, startedAt, initialMs, onTime }, ref) {
  const host = useRef<HTMLDivElement>(null);
  const player = useRef<any>(null); // eslint-disable-line @typescript-eslint/no-explicit-any
  const offset = useRef(0);
  const cb = useRef(onTime);
  cb.current = onTime;
  const [ready, setReady] = useState(false);

  useImperativeHandle(ref, () => ({
    seek: (ms, play = true) => {
      const p = player.current;
      if (!p) return;
      p.goto(Math.max(0, ms - offset.current), play);
    },
  }), []);

  useEffect(() => {
    let dead = false;
    const el = host.current;
    if (!el || !events.length) return;
    (async () => {
      const { default: RrwebPlayer } = await import("rrweb-player");
      if (dead || !el) return;
      const evs = events as { type: number; timestamp: number; data?: { width?: number; height?: number } }[];
      const first = evs[0].timestamp;
      offset.current = first - startedAt;
      const meta = evs.find((e) => e.type === 4);
      const vw = meta?.data?.width ?? 1440, vh = meta?.data?.height ?? 900;
      const avail = el.clientWidth || 640;
      const portrait = vh > vw;
      const h = portrait ? Math.min(600, Math.round(window.innerHeight * 0.62)) : Math.round((Math.min(avail, 960) * vh) / vw);
      const w = portrait ? Math.round((h * vw) / vh) : Math.min(avail, 960);
      el.innerHTML = "";
      const p = new RrwebPlayer({
        target: el,
        props: { events: events as never[], width: w, height: h, autoPlay: false, skipInactive: true, showController: true, speedOption: [1, 2, 4] },
      });
      player.current = p;
      // rrweb-player has no i18n: its controller labels are static text, translated once after mount
      el.querySelectorAll(".rr-controller .switch .label").forEach((n) => { n.textContent = T.skipInactive; });
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (p as any).addEventListener?.("ui-update-current-time", (e: { payload: number }) => cb.current?.(e.payload + offset.current));
      setReady(true);
      if (initialMs != null) p.goto(Math.max(0, initialMs - 2000 - offset.current), true);
    })();
    return () => { dead = true; player.current?.pause?.(); player.current = null; if (el) el.innerHTML = ""; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [events, startedAt]);

  return (
    <div className="relative flex min-h-64 items-start justify-center overflow-hidden rounded-xl border bg-muted/30 p-3">
      {!ready && <div className="absolute inset-0 flex items-center justify-center text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>}
      <div ref={host} className="rr-host w-full [&_.rr-player]:mx-auto [&_.rr-player]:shadow-md" />
    </div>
  );
});
