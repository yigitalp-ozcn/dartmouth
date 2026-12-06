/** "Unfinished today" (design.md): the last point of a day/week series that contains today is drawn dashed.
 *  For each key, the solid series stops before the last point and `${key}Tail` covers the last two points, so
 *  the dashed segment joins the solid line. Shared by the overview chart and report charts. */
export function splitPartial<R extends Record<string, unknown>>(rows: R[], keys: string[], partialLast: boolean): (R & Record<string, unknown>)[] {
  const last = rows.length - 1;
  if (!partialLast || last < 0) return rows;
  return rows.map((r, i) => {
    const out: Record<string, unknown> = { ...r };
    for (const k of keys) {
      out[k] = i === last ? null : r[k];
      out[`${k}Tail`] = i >= last - 1 ? r[k] : null;
    }
    return out as R & Record<string, unknown>;
  });
}

export const PARTIAL_DASH = "2 4";
