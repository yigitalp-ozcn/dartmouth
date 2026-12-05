import { cn } from "@/lib/utils";

export type StatusTone = "success" | "danger" | "warning" | "neutral" | "accent";

/** `-subtle` ground with text in the same hue. Contrast of every pair is verified
 *  in contracts/design.md > "Görsel dil". */
const TONE: Record<StatusTone, string> = {
  success: "bg-success-subtle text-success",
  danger: "bg-danger-subtle text-danger",
  warning: "bg-warning-subtle text-warning",
  neutral: "bg-muted text-muted-foreground",
  accent: "bg-accent-subtle text-accent-text",
};

const DOT: Record<StatusTone, string> = {
  success: "bg-success",
  danger: "bg-danger",
  warning: "bg-warning",
  neutral: "bg-muted-foreground",
  accent: "bg-accent",
};

/**
 * The single status pill for the panel: measurement-audit badges, link status,
 * session marks, agent model state, recording state, connection state.
 *
 * Colour is never the only signal — every badge shows its label, plus an icon or
 * a dot. Pass `icon` for a lucide glyph, or `dot` for the plain marker; with
 * neither (the count-chip form) the label alone carries the meaning.
 */
export function StatusBadge({ tone = "neutral", icon, dot, children, className, ...props }: {
  tone?: StatusTone;
  icon?: React.ReactNode;
  dot?: boolean;
  children: React.ReactNode;
  className?: string;
} & Omit<React.ComponentProps<"span">, "children" | "className">) {
  return (
    <span
      data-slot="status-badge"
      data-tone={tone}
      className={cn(
        "inline-flex w-fit items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium [&>svg]:size-3",
        TONE[tone],
        className,
      )}
      {...props}
    >
      {dot && <span aria-hidden className={cn("size-1.5 shrink-0 rounded-full", DOT[tone])} />}
      {icon}
      {children}
    </span>
  );
}
