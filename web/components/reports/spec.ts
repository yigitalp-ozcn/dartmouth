import type { QuerySpec } from "@/lib/types";

export type ChartKind = "bar" | "line";
export interface RSpec {
  event: string;
  measure: QuerySpec["measure"];
  breakdown: QuerySpec["breakdown"];
  granularity: QuerySpec["granularity"];
  device: string | null;
  chart: ChartKind;
}

export const DEFAULT_SPEC: RSpec = { event: "page_view", measure: "count", breakdown: null, granularity: "total", device: null, chart: "bar" };

export const MEASURES: { v: RSpec["measure"]; label: string }[] = [
  { v: "count", label: "Sayı" }, { v: "visitors", label: "Tekil ziyaretçi" }, { v: "sessions", label: "Oturum" },
];
export const BREAKDOWNS: { v: string; label: string }[] = [
  { v: "none", label: "Yok" }, { v: "ad", label: "Reklam kimliği" }, { v: "utm_campaign", label: "Kampanya" }, { v: "device", label: "Cihaz" }, { v: "path", label: "Sayfa" }, { v: "source", label: "Kaynak" },
];
export const DEVICES: { v: string; label: string }[] = [
  { v: "all", label: "Tüm cihazlar" }, { v: "mobile", label: "Mobil" }, { v: "desktop", label: "Masaüstü" }, { v: "tablet", label: "Tablet" },
];
export const GRANULARITIES: { v: RSpec["granularity"]; label: string }[] = [{ v: "total", label: "Toplam" }, { v: "day", label: "Günlük" }];

export const EVENT_LABELS: Record<string, string> = {
  page_view: "Sayfa görüntüleme", click: "Tıklama", view_item: "Ürün görüntüleme", add_to_cart: "Sepete ekleme",
  begin_checkout: "Ödemeye başlama", purchase: "Satın alma", form_submit: "Form gönderimi", scroll: "Kaydırma",
  rage_click: "Öfkeli tıklama", error: "Hata", js_error: "Sayfa hatası", add_payment_info: "Ödeme bilgisi girişi", form_start: "Form doldurmaya başlama", form_abandon: "Formu yarım bırakma", size_chart_open: "Beden tablosu açma",
};
export const eventLabel = (t: string) => EVENT_LABELS[t] ?? t;

export const PRESETS: { title: string; body: string; spec: RSpec }[] = [
  { title: "Kampanyaya göre form gönderimleri", body: "Form gönderimlerini UTM kampanyasına göre karşılaştır.", spec: { ...DEFAULT_SPEC, event: "form_submit", breakdown: "utm_campaign" } },
  { title: "Mobil sepete eklemeler", body: "Mobil oturumlarda sepete eklemeleri reklam kimliğine göre gör.", spec: { ...DEFAULT_SPEC, event: "add_to_cart", breakdown: "ad", device: "mobile" } },
  { title: "Günlük satın almalar", body: "Satın alma sayısının gün gün seyri.", spec: { ...DEFAULT_SPEC, event: "purchase", granularity: "day", chart: "line" } },
  { title: "Sayfalara göre sepete ekleme", body: "Hangi sayfada sepete ekleme oluyor?", spec: { ...DEFAULT_SPEC, event: "add_to_cart", breakdown: "path" } },
];

export function encodeSpec(s: RSpec): string {
  const bytes = new TextEncoder().encode(JSON.stringify(s));
  let bin = ""; bytes.forEach((b) => (bin += String.fromCharCode(b)));
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
export function decodeSpec(r: string | null): RSpec | null {
  if (!r) return null;
  try {
    const b64 = r.replace(/-/g, "+").replace(/_/g, "/");
    const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
    const o = JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0))));
    return { ...DEFAULT_SPEC, ...o };
  } catch { return null; }
}

/** Saved reports store a full QuerySpec; convert both ways. */
export function toQuery(s: RSpec, site: string, from: string, to: string): QuerySpec {
  return { site, from, to, event: s.event, measure: s.measure, breakdown: s.breakdown, granularity: s.granularity,
    filters: s.device ? [{ field: "device", op: "eq", value: s.device }] : [] };
}
export function fromQuery(q: QuerySpec & { chart?: ChartKind }): RSpec {
  const dev = q.filters?.find((f) => f.field === "device")?.value ?? null;
  return { event: q.event, measure: q.measure, breakdown: q.breakdown ?? null, granularity: q.granularity ?? "total", device: dev,
    chart: q.chart ?? (q.granularity === "day" ? "line" : "bar") };
}
