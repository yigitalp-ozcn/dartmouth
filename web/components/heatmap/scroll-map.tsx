"use client";
import type { HeatmapScroll } from "@/lib/types";

/** reach 1 -> hot red, 0 -> cool blue */
export function reachColor(r: number, a = 1) {
  const hue = 215 - r * 215; // 215 blue .. 0 red
  return `hsla(${hue}, 85%, 52%, ${a})`;
}

export function ScrollMap({ src, data }: { src: string; data: HeatmapScroll }) {
  const bands = data.bands;
  const half = bands.find((b) => b.reach < 0.5);
  const halfY = half ? half.from_pct : null;
  const last = bands[bands.length - 1]?.reach ?? 0;
  return (
    <div className="relative w-full select-none overflow-hidden bg-snapshot-bg">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt="Sayfa görüntüsü" className="block w-full" draggable={false} />
      <div className="pointer-events-none absolute inset-0 flex flex-col">
        {bands.map((b) => <div key={b.from_pct} className="flex-1" style={{ background: reachColor(b.reach, 0.22) }} />)}
      </div>
      <div className="absolute inset-y-0 right-0 flex w-9 flex-col">
        {bands.map((b) => (
          <div key={b.from_pct} className="flex flex-1 items-center justify-center text-[10px] font-semibold tabular-nums text-snapshot-bg [text-shadow:0_1px_2px_var(--snapshot-ink)]"
            style={{ background: reachColor(b.reach, 0.95) }} title={`%${b.from_pct}-${b.to_pct}: ziyaretçilerin %${Math.round(b.reach * 100)}'i`}>
            %{Math.round(b.reach * 100)}
          </div>
        ))}
      </div>
      {halfY !== null && (
        <div className="pointer-events-none absolute inset-x-0 z-10" style={{ top: `${halfY}%` }}>
          <div className="border-t-2 border-dashed border-snapshot-ink" />
          <span className="absolute left-2 top-1 rounded-md bg-snapshot-ink px-2 py-1 text-xs font-semibold text-snapshot-bg shadow-lg">%50 burada bırakıyor</span>
        </div>
      )}
      {halfY === null && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10">
          <span className="absolute bottom-2 left-2 rounded-md bg-snapshot-ink px-2 py-1 text-xs font-semibold text-snapshot-bg shadow-lg">Ziyaretçilerin %{Math.round(last * 100)}&apos;i sayfa sonuna ulaşıyor</span>
        </div>
      )}
    </div>
  );
}
