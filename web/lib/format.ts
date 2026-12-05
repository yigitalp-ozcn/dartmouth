const nf = (n: number, min = 0, max = 0) => n.toLocaleString("tr-TR", { minimumFractionDigits: min, maximumFractionDigits: max });

/** $1.234 (no decimals) ; use money(n, true) for cents: $27,05 */
export function money(n: number | null | undefined, cents = false): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return "$" + (cents ? nf(n, 2, 2) : nf(Math.round(n)));
}
/** "günde yaklaşık $27" */
export function perDay(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return `günde yaklaşık ${money(n)}`;
}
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
export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
export function deviceLabel(d: string | null | undefined): string {
  return d === "mobile" ? "Mobil" : d === "desktop" ? "Masaüstü" : d === "tablet" ? "Tablet" : d ?? "—";
}
