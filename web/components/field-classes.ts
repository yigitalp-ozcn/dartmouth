/** Shared class for the native `<select>` elements in the panel.
 *  They stay native on purpose: the acceptance suite drives them with
 *  Playwright's `select_option()`, which only works on a real `<select>`. */
export const NATIVE_SELECT =
  "h-9 rounded-md border border-border-strong bg-muted px-3 text-sm outline-none transition-colors duration-150 disabled:opacity-50";
