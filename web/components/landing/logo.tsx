import { MousePointerClick } from "lucide-react";
import { BRAND } from "@/lib/copy";
import { cn } from "@/lib/utils";

/** Wordmark: orange gradient mark + name. `tone` follows the surface the logo sits on. */
export function Logo({ tone = "light", className }: { tone?: "light" | "dark"; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-[17px] font-semibold tracking-tight", tone === "light" ? "text-white" : "text-zinc-900", className)}>
      <span aria-hidden className="flex size-8 items-center justify-center rounded-[10px] bg-gradient-to-br from-brand to-brand-amber shadow-[0_4px_16px_rgba(255,74,0,0.35)]">
        <MousePointerClick className="size-[18px] text-white" strokeWidth={2} />
      </span>
      {BRAND}
    </span>
  );
}
