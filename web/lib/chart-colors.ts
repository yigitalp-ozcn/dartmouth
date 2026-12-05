/**
 * Chart colours, as CSS-variable strings. Recharts passes these straight into SVG
 * `stroke`/`fill` attributes, so the charts follow the theme with no JS.
 *
 * Values live in `app/globals.css`; see contracts/design.md > "Görsel dil".
 */

/** Categorical palette, in order. Series 1 is the accent; 6 is "Diğer". */
export const CHART_SERIES = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
  "var(--chart-6)",
] as const;

/** Main series (goal sessions). */
export const CHART_MAIN = "var(--chart-1)";
/** Comparison series (total sessions). */
export const CHART_COMPARE = "var(--chart-2)";
/** "Diğer" buckets and "Henüz dönüşmedi". */
export const CHART_OTHER = "var(--chart-6)";
/** Converted outcome. */
export const CHART_CONVERTED = "var(--success)";

export const CHART_GRID = "var(--chart-grid)";
export const CHART_AXIS = "var(--chart-axis)";
/** Vertical consent-mode-change marker. */
export const CHART_ANNOTATION = "var(--chart-annotation)";

/** 11px mono axis labels. */
export const CHART_TICK = { fontSize: 11, fill: CHART_AXIS, fontFamily: "var(--font-mono)" } as const;

/** Tooltip surface: `--raised` with a `--border-strong` hairline. */
export const CHART_TOOLTIP_STYLE = {
  borderRadius: 12,
  fontSize: 12,
  border: "1px solid var(--border-strong)",
  background: "var(--raised)",
  color: "var(--foreground)",
} as const;

/** Click-density scale, as the CSS gradient used by the heatmap legend. */
export const HEAT_GRADIENT_CSS =
  "linear-gradient(90deg, var(--heat-1), var(--heat-2), var(--heat-3), var(--heat-4), var(--heat-5))";

const HEAT_STOPS: ReadonlyArray<readonly [number, string]> = [
  [0.2, "--heat-1"],
  [0.45, "--heat-2"],
  [0.65, "--heat-3"],
  [0.85, "--heat-4"],
  [1, "--heat-5"],
];

/**
 * The same scale for a `<canvas>`. Canvas `addColorStop` rejects `var(...)`, so
 * the tokens are resolved against the document here. Falls back to the raw
 * variable name only if called before styles are applied, which keeps the call
 * site honest rather than silently drawing nothing.
 */
export function heatGradientStops(): Record<number, string> {
  const style = typeof window === "undefined" ? null : getComputedStyle(document.documentElement);
  const out: Record<number, string> = {};
  for (const [stop, token] of HEAT_STOPS) {
    out[stop] = style?.getPropertyValue(token).trim() || `var(${token})`;
  }
  return out;
}
