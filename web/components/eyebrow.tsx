import { cn } from "@/lib/utils";

/**
 * Small mono label above a card or next to a banner: `● ÖRNEK VERİ`.
 * Uppercased in CSS, never in the string, so accessible names stay as written
 * (several e2e selectors match label text exactly) and Turkish "i" maps to "İ"
 * through `lang="tr"` on <html> rather than through JS casing.
 */
export function Eyebrow({ children, dot, className }: { children: React.ReactNode; dot?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-mono text-[11px] uppercase leading-[1.3] tracking-[0.06em] text-muted-foreground", className)}>
      {dot && <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-accent" />}
      {children}
    </span>
  );
}
