import type { QuerySpec, ReportField, ReportFilter, ReportMeasure, ReportQuery } from "@/lib/types";
import { dateShort } from "@/lib/format";

export type ChartKind = "bar" | "line" | "table";
/** Report definition in the URL (?r=) and in saved reports (version 2; api.md "Report query v2"). */
export interface RSpec {
  version: 2;
  event: string | null;
  measures: ReportMeasure[];
  prop: string | null;
  breakdown: ReportField[];
  granularity: "total" | "day" | "week";
  compare: "none" | "previous";
  top: number;
  filters: ReportFilter[];
  chart: ChartKind;
}

export const DEFAULT_SPEC: RSpec = { version: 2, event: "page_view", measures: ["events"], prop: null, breakdown: [],
  granularity: "total", compare: "none", top: 10, filters: [], chart: "bar" };

export const MEASURES: { v: ReportMeasure; label: string; phrase: (prop: string | null) => string }[] = [
  { v: "events", label: "Olay sayısı", phrase: () => "olaylar" },
  { v: "visitors", label: "Tekil ziyaretçi", phrase: () => "ziyaretçiler" },
  { v: "sessions", label: "Oturum", phrase: () => "oturumlar" },
  { v: "goal_sessions", label: "Hedefe ulaşan oturum", phrase: () => "hedefe ulaşan oturumlar" },
  { v: "cvr", label: "Dönüşüm oranı", phrase: () => "dönüşüm oranı" },
  { v: "events_per_session", label: "Oturum başına olay", phrase: () => "oturum başına olay" },
  { v: "sum_prop", label: "Özellik toplamı", phrase: (p) => `toplam ${p ?? "değer"}` },
  { v: "avg_prop", label: "Özellik ortalaması", phrase: (p) => `ortalama ${p ?? "değer"}` },
];
export const measureLabel = (m: ReportMeasure) => MEASURES.find((x) => x.v === m)?.label ?? m;

/** label and the dative used in titles ("reklama göre") */
export const FIELDS: { v: ReportField; label: string; dative: string }[] = [
  { v: "ad", label: "Reklam", dative: "reklama" }, { v: "adset", label: "Reklam seti", dative: "reklam setine" },
  { v: "campaign", label: "Meta kampanyası", dative: "Meta kampanyasına" },
  { v: "utm_source", label: "UTM kaynağı", dative: "UTM kaynağına" }, { v: "utm_medium", label: "UTM ortamı", dative: "UTM ortamına" },
  { v: "utm_campaign", label: "UTM kampanyası", dative: "UTM kampanyasına" }, { v: "source", label: "Kaynak", dative: "kaynağa" },
  { v: "device", label: "Cihaz", dative: "cihaza" }, { v: "browser", label: "Tarayıcı", dative: "tarayıcıya" },
  { v: "os", label: "İşletim sistemi", dative: "işletim sistemine" }, { v: "path", label: "Sayfa", dative: "sayfaya" },
  { v: "landing_path", label: "Giriş sayfası", dative: "giriş sayfasına" }, { v: "type", label: "Olay türü", dative: "olay türüne" },
  { v: "in_app_browser", label: "Uygulama içi tarayıcı", dative: "tarayıcı türüne" },
];
export const fieldLabel = (f: string) => FIELDS.find((x) => x.v === f)?.label ?? f;
export const OPS: { v: ReportFilter["op"]; label: string }[] = [
  { v: "eq", label: "eşittir" }, { v: "neq", label: "eşit değil" }, { v: "in", label: "şunlardan biri" }, { v: "contains", label: "içerir" },
];
export const GRANULARITIES: { v: RSpec["granularity"]; label: string }[] = [
  { v: "total", label: "Toplam" }, { v: "day", label: "Günlük" }, { v: "week", label: "Haftalık" },
];
export const TOPS = [5, 10, 20, 50];

export const EVENT_LABELS: Record<string, string> = {
  page_view: "Sayfa görüntüleme", click: "Tıklama", view_item: "Ürün görüntüleme", add_to_cart: "Sepete ekleme",
  begin_checkout: "Ödemeye başlama", purchase: "Satın alma", form_submit: "Form gönderimi", scroll: "Kaydırma",
  rage_click: "Öfkeli tıklama", error: "Hata", js_error: "Sayfa hatası", add_payment_info: "Ödeme bilgisi girişi", form_start: "Form doldurmaya başlama", form_abandon: "Formu yarım bırakma", size_chart_open: "Beden tablosu açma",
};
export const eventLabel = (t: string) => EVENT_LABELS[t] ?? t;

export const PRESETS: { title: string; body: string; spec: RSpec }[] = [
  { title: "Reklama göre satın alma ve dönüşüm", body: "Her reklamın satın alma oturumları ve dönüşüm oranı, önceki dönemle.", spec: { ...DEFAULT_SPEC, event: null, measures: ["goal_sessions", "cvr"], breakdown: ["ad"], compare: "previous", chart: "table" } },
  { title: "Reklam ve cihaza göre dönüşüm", body: "İki kırılım: reklam × cihaz, oturum ve dönüşüm oranı.", spec: { ...DEFAULT_SPEC, event: null, measures: ["sessions", "cvr"], breakdown: ["ad", "device"], chart: "table" } },
  { title: "Günlük ciro", body: "Satın almalardaki value toplamı gün gün.", spec: { ...DEFAULT_SPEC, event: "purchase", measures: ["sum_prop"], prop: "value", granularity: "day", chart: "line" } },
  { title: "Kampanyaya göre form gönderimleri", body: "Form gönderimlerini UTM kampanyasına göre karşılaştır.", spec: { ...DEFAULT_SPEC, event: "form_submit", breakdown: ["utm_campaign"] } },
  { title: "Sayfalara göre sepete ekleme", body: "Hangi sayfada sepete ekleme oluyor? İlk 5 ve Diğer.", spec: { ...DEFAULT_SPEC, event: "add_to_cart", breakdown: ["path"], top: 5 } },
];

/** An old (v1) definition, from an old link or a saved report, as v2 (api.md: saved specs without version). */
export function normalizeSpec(o: Record<string, unknown> | null | undefined): RSpec {
  if (!o) return DEFAULT_SPEC;
  if (o.version === 2 || Array.isArray(o.measures)) {
    const s = { ...DEFAULT_SPEC, ...(o as Partial<RSpec>) };
    return { ...s, version: 2, measures: s.measures.length ? s.measures : ["events"],
      breakdown: (Array.isArray(s.breakdown) ? s.breakdown : s.breakdown ? [s.breakdown as ReportField] : []).slice(0, 2),
      filters: Array.isArray(s.filters) ? s.filters : [] };
  }
  const old = o as Partial<QuerySpec> & { device?: string | null; chart?: string };
  const measure = ({ count: "events", visitors: "visitors", sessions: "sessions" } as const)[old.measure ?? "count"] ?? "events";
  const filters: ReportFilter[] = (old.filters ?? []).map((f) => ({ field: f.field as ReportField, op: (f.op as ReportFilter["op"]) || "eq", value: f.value }));
  if (old.device) filters.push({ field: "device", op: "eq", value: old.device });
  return { ...DEFAULT_SPEC, event: old.event ?? "page_view", measures: [measure], breakdown: old.breakdown ? [old.breakdown as ReportField] : [],
    granularity: old.granularity === "day" ? "day" : "total", filters,
    chart: old.chart === "line" ? "line" : old.chart === "table" ? "table" : old.granularity === "day" ? "line" : "bar" };
}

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
    return normalizeSpec(JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)))));
  } catch { return null; }
}

/** a filter takes part only with a value (design.md: empty filters are neither queried nor titled) */
export const activeFilters = (fs: ReportFilter[]) => fs.filter((f) => (Array.isArray(f.value) ? f.value.some((v) => v.trim()) : String(f.value).trim() !== ""));

export function toQuery(s: RSpec, site: string, from: string, to: string): ReportQuery {
  const needsProp = s.measures.some((m) => m === "sum_prop" || m === "avg_prop");
  return { site, from, to, version: 2, event: s.event || null, measures: s.measures, prop: needsProp ? (s.prop || "value") : null,
    breakdown: s.breakdown, granularity: s.granularity, compare: s.compare, top: s.top, filters: activeFilters(s.filters) };
}

function joinTr(parts: string[]) {
  return parts.length <= 1 ? parts.join("") : `${parts.slice(0, -1).join(", ")} ve ${parts[parts.length - 1]}`;
}
const lower = (t: string) => t.toLocaleLowerCase("tr-TR");

/** "Son 14 günde reklama göre satın alma oturumları ve dönüşüm oranı" (design.md, "Raporlar: report builder") */
export function reportTitle(s: RSpec, from: string, to: string, today: string): string {
  const days = Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000) + 1;
  const period = to === today ? (days === 1 ? "Bugün" : `Son ${days} günde`) : `${dateShort(from)}–${dateShort(to)} arasında`;
  const by = s.breakdown.length ? `${joinTr(s.breakdown.map((b) => FIELDS.find((f) => f.v === b)?.dative ?? b))} göre ` : "";
  const ev = s.event ? `${lower(eventLabel(s.event))} ` : "";
  const what = joinTr(s.measures.map((m) => MEASURES.find((x) => x.v === m)!.phrase(s.prop || "value")));
  const fl = activeFilters(s.filters).map((f) => `${lower(fieldLabel(f.field))} ${OPS.find((o) => o.v === f.op)?.label} ${Array.isArray(f.value) ? f.value.join(", ") : `“${f.value}”`}`);
  const tail = s.compare === "previous" ? ", önceki dönemle" : "";
  return `${period} ${by}${ev}${what}${fl.length ? ` (${fl.join("; ")})` : ""}${tail}`;
}
