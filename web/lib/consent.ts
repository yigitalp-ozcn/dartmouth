import type { ConsentMode } from "./types";

/** YYYY-MM-DD of an instant in the site's timezone (days follow the site timezone). */
export function dayInZone(iso: string, tz: string): string {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));
  } catch {
    return iso.slice(0, 10);
  }
}

const addDays = (d: string, n: number) => new Date(Date.parse(d + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);

/** The chart point to mark for a consent-mode change (design.md, "Ayarlar > Gizlilik"): the day itself, or for a weekly
 *  series the week that contains it; null when the change is outside the charted dates. */
export function consentMark(changedAt: string | null | undefined, tz: string, dates: string[]): string | null {
  if (!changedAt || dates.length === 0) return null;
  const day = dayInZone(changedAt, tz);
  const sorted = [...dates].sort();
  const step = sorted.length > 1 ? Math.round((Date.parse(sorted[1]) - Date.parse(sorted[0])) / 864e5) : 1;
  if (day < sorted[0] || day > addDays(sorted[sorted.length - 1], Math.max(step, 1) - 1)) return null;
  return sorted.filter((d) => d <= day).pop() ?? null;
}

/** Recharts label position for the mark: right of the line in the first half of the chart, left of it after. */
export const markLabelPosition = (mark: string, dates: string[]) =>
  (dates.indexOf(mark) > dates.length / 2 ? "insideTopRight" : "insideTopLeft") as "insideTopRight" | "insideTopLeft";

export const CONSENT_CHANGE_NOTE = "Onay modu bu tarihte değişti; ziyaretçi sayıları öncesiyle karşılaştırılamaz.";
export const visitorsLabel = (mode: ConsentMode | undefined, plain: string) => (mode === "daily" ? "Günlük tekil ziyaretçi" : plain);
export function crossDayWarning(mode: ConsentMode | undefined): string | null {
  if (mode === "daily") return "Bu modda ziyaretçiler günler arasında birleştirilemez.";
  if (mode === "ask_first") return "Onay vermeyen ziyaretçiler günler arasında birleştirilemez.";
  return null;
}
