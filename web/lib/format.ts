import { COMMON, FORMAT, MISSING_DIMENSION, SOURCE_LABELS } from "./copy";
export { SOURCE_LABELS } from "./copy";
const nf = (n: number, min = 0, max = 0) => n.toLocaleString("tr-TR", { minimumFractionDigits: min, maximumFractionDigits: max });

/** metrics.md: a population below this many sessions is "Az veri" (same constant as api LOW_DATA_MIN) */
export const LOW_DATA_MIN = 30;

export function int(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : nf(Math.round(n));
}
export function compact(n: number): string {
  return n >= 1000 ? new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 }).format(n) : nf(n);
}
/** 0.049 -> %4,9 ; 0.38 -> %38 */
export function pct(r: number | null | undefined, digits?: number): string {
  if (r === null || r === undefined || Number.isNaN(r)) return "—";
  const v = r * 100;
  const d = digits ?? (Math.abs(v) < 10 && v !== 0 ? 1 : 0);
  return "%" + nf(v, 0, d);
}
/** numerator / denominator next to a rate (design.md: no rate without its base): "14 / 662" */
export function ratioText(num: number | null | undefined, den: number | null | undefined): string {
  return num === null || num === undefined || den === null || den === undefined ? "—" : `${int(num)} / ${int(den)}`;
}
/** signed delta: +%12,8 / -%5 */
export function deltaPct(r: number | null | undefined): string {
  if (r === null || r === undefined) return "—";
  const v = r * 100;
  const s = v > 0 ? "+" : v < 0 ? "-" : "";
  return `${s}%${nf(Math.abs(v), 0, Math.abs(v) < 10 ? 1 : 0)}`;
}
/** 74 -> "1 dk 14 sn" */
export function duration(sec: number | null | undefined): string {
  if (sec === null || sec === undefined) return "—";
  const s = Math.round(sec);
  if (s < 60) return `${s} sn`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (m < 60) return r ? `${m} dk ${r} sn` : `${m} dk`;
  const h = Math.floor(m / 60);
  return `${h} sa ${m % 60} dk`;
}
/** t_ms -> 00:09 */
export function clock(ms: number): string {
  const s = Math.floor(ms / 1000);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
export function dateShort(iso: string): string {
  const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
  return d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" });
}
/** Browser-local time with the zone abbreviation, e.g. "5 Ara 08:53 GMT+1" (design.md, "Times"). */
export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
}
export function deviceLabel(d: string | null | undefined): string {
  return d === "mobile" ? COMMON.mobile : d === "desktop" ? COMMON.desktop : d === "tablet" ? COMMON.tablet : d ?? "—";
}
// Automation tools and crawlers as ua-parser names them (their sessions are not counted, but may be opened by ID).
const TOOL_RE = /curl|wget|python|httpx|aiohttp|go-http-client|okhttp|axios|node-fetch|headless|playwright|puppeteer|phantomjs|selenium|java|apache-httpclient|bot\b|spider|crawl/i;
/** Browser / OS name for display: "Other" or empty -> "Bilinmiyor", tools -> "Otomatik araç". */
export function browserLabel(b: string | null | undefined): string {
  const v = (b ?? "").trim();
  if (!v || v === "Other") return FORMAT.unknown;
  return TOOL_RE.test(v) ? FORMAT.tool : v;
}
export const osLabel = browserLabel;
/** Label for a breakdown / comparison key of dimension `dim`. */
export function dimLabel(dim: string | null | undefined, value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  if (dim === "device") return deviceLabel(value);
  if (dim === "browser" || dim === "os") return browserLabel(value);
  return value;
}
/** 1234.5, "TRY" -> "₺1.234,50"; whole amounts drop decimals (2890 -> "₺2.890"); null -> "—" */
export function money(n: number | null | undefined, currency?: string | null): string {
  if (n === null || n === undefined) return "—";
  try {
    const d = Number.isInteger(Math.round(n * 100) / 100) ? 0 : 2;
    return n.toLocaleString("tr-TR", { style: "currency", currency: currency || "TRY", minimumFractionDigits: d, maximumFractionDigits: d });
  } catch {
    return `${nf(n, 2, 2)} ${currency ?? ""}`.trim();
  }
}
/** signed point difference of two 0-1 rates: 0.004 -> "+0,4" (metrics.md, "Change") */
export function deltaPoints(pp: number | null | undefined): string {
  if (pp === null || pp === undefined) return "—";
  const v = pp * 100;
  const s = v > 0.005 ? "+" : v < -0.005 ? "-" : "";
  return `${s}${nf(Math.abs(v), 0, 1)}`;
}
/** "14:30 GMT+3": the time of `iso` in the site's timezone with its offset */
export function timeInZone(iso: string, tz: string): string {
  try {
    return new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: tz, timeZoneName: "short" });
  } catch {
    return new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
  }
}
/** traffic source labels (the same names as the journey API, metrics.md "Channel journey") */
export const sourceLabel = (s: string | null | undefined) => (s ? SOURCE_LABELS[s] ?? s : MISSING_DIMENSION.source);
/** seconds since an ISO time, Turkish: "12 sn önce", "3 dk önce" */
export function ago(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  return s < 60 ? FORMAT.secondsAgo(s) : FORMAT.minutesAgo(Math.floor(s / 60));
}
/** Turkish possessive suffix after a number: 1 → "1'i", 2 → "2'si", 3 → "3'ü", 6 → "6'sı", 10 → "10'u" */
export function ofThem(n: number): string {
  const ones = ["", "i", "si", "ü", "ü", "i", "sı", "si", "i", "u"];
  const tens = ["", "u", "si", "u", "ı", "si", "ı", "i", "i", "ı"];
  let s: string;
  if (n === 0) s = "ı";
  else if (n % 10) s = ones[n % 10];
  else if (n % 100) s = tens[(n / 10) % 10];
  else if (n % 1000) s = "ü";
  else s = n % 1_000_000 ? "i" : "u";
  return `${int(n)}'${s}`;
}
