import { BRAND } from "@/lib/copy";
import { cn } from "@/lib/utils";

/** Wordmark (brand deck): lowercase bold "adnostic", tight tracking, orange full stop. `tone` follows the surface the
 * logo sits on; "current" inherits the text colour (panel sidebar, both themes). The accessible name is BRAND. */
export function Logo({ tone = "light", className }: { tone?: "light" | "dark" | "current"; className?: string }) {
  return (
    <span className={cn("inline-flex items-baseline text-[22px] font-bold lowercase leading-none tracking-[-0.04em]",
      tone === "light" ? "text-white" : tone === "dark" ? "text-zinc-900" : "text-foreground", className)}>
      {BRAND}
      <span aria-hidden className="ml-[0.05em] inline-block size-[0.2em] rounded-full bg-brand" />
    </span>
  );
}
