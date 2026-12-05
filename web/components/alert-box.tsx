import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export type AlertTone = "info" | "warning" | "danger" | "success";

/** `-subtle` ground, tone-coloured icon on the left, body text in `--foreground`
 *  so the copy keeps full contrast instead of being tinted. */
const GROUND: Record<AlertTone, string> = {
  info: "bg-muted",
  warning: "bg-warning-subtle",
  danger: "bg-danger-subtle",
  success: "bg-success-subtle",
};

const ICON_TONE: Record<AlertTone, string> = {
  info: "text-muted-foreground",
  warning: "text-warning",
  danger: "text-danger",
  success: "text-success",
};

const DEFAULT_ICON: Record<AlertTone, typeof Info> = {
  info: Info,
  warning: AlertTriangle,
  danger: XCircle,
  success: CheckCircle2,
};

export function AlertBox({ tone = "info", icon, children, className, ...props }: {
  tone?: AlertTone;
  /** Overrides the default glyph; pass `null` for no icon. */
  icon?: React.ReactNode | null;
  children: React.ReactNode;
  className?: string;
} & Omit<React.ComponentProps<"div">, "children" | "className">) {
  const Fallback = DEFAULT_ICON[tone];
  return (
    <div
      data-slot="alert-box"
      data-tone={tone}
      className={cn("flex items-start gap-2.5 rounded-xl px-3.5 py-3 text-sm", GROUND[tone], className)}
      {...props}
    >
      {icon === null ? null : (
        <span aria-hidden className={cn("mt-px shrink-0 [&>svg]:size-4", ICON_TONE[tone])}>
          {icon ?? <Fallback />}
        </span>
      )}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
