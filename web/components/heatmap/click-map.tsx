"use client";
import { useEffect, useRef, useState } from "react";
import simpleheat from "simpleheat";
import type { HeatmapClicks } from "@/lib/types";

export const ELEMENT_LABELS: Record<string, string> = {
  "button#add-to-cart": "Sepete ekle düğmesi", "a.size-chart-link": "Beden tablosu bağlantısı", "div.gallery img": "Ürün görseli",
  "a.cart-link": "Sepet bağlantısı", "select#size": "Beden seçimi", "h1.product-title": "Ürün başlığı", "span.price": "Fiyat",
  "div.description": "Açıklama", "button#checkout": "Ödemeye geç", "button#pay": "Ödemeyi tamamla", "a.hero-cta": "Ana sayfa butonu",
  "a.product-card": "Ürün kartı", "input#newsletter-email": "Bülten e-posta alanı", "button#newsletter-submit": "Bülten abone ol",
};
export const labelOf = (sel: string, text?: string) => text?.trim() ? `“${text.trim()}”` : ELEMENT_LABELS[sel] ?? sel;

/** Snapshot image + simpleheat canvas overlay (+ numbered hotspot markers), scaled to the rendered width. */
export function ClickMap({ src, data, highlight }: { src: string; data: HeatmapClicks; highlight: number | null }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [w, setW] = useState(0);
  const scale = w && data.width ? w / data.width : 1;
  const h = Math.round(data.height * scale);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el); setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !w) return;
    c.width = w; c.height = h;
    const heat = new simpleheat(c);
    heat.data(data.points.map((p) => [p.x * scale, p.y * scale, p.v] as [number, number, number]));
    heat.max(Math.max(1, data.max * 0.55));
    heat.radius(Math.max(9, 15 * scale), Math.max(8, 13 * scale));
    heat.gradient({ 0.2: "#38bdf8", 0.45: "#4ade80", 0.65: "#facc15", 0.85: "#fb923c", 1: "#ef4444" });
    heat.draw(0.05);
  }, [data, w, h, scale]);

  return (
    <div ref={wrap} className="relative w-full select-none overflow-hidden bg-white">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt="Sayfa görüntüsü" className="block w-full" draggable={false} />
      <div className="pointer-events-none absolute inset-0 bg-slate-950/10" />
      <canvas ref={canvas} className="pointer-events-none absolute left-0 top-0 mix-blend-multiply dark:mix-blend-normal" style={{ width: w, height: h, opacity: 0.9 }} />
      {(data.elements ?? []).slice(0, 5).map((e, i) => (
        <span key={e.key ?? JSON.stringify([e.selector, e.text.trim(), e.href ?? ""])} style={{ left: Math.min(Math.max(e.x * scale, 12), w - 12), top: e.y * scale }}
          className={`pointer-events-none absolute flex size-5 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-white text-[10px] font-bold text-slate-900 shadow-md ring-2 transition-transform ${highlight === i ? "scale-125 ring-primary" : "ring-slate-900/70"}`}>{i + 1}</span>
      ))}
    </div>
  );
}
