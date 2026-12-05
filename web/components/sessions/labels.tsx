"use client";
import { AlertTriangle, BadgeCheck, Bug, CreditCard, Eye, FileText, Flame, MousePointerClick, Monitor, Ruler, ShoppingCart, Smartphone, Tablet, TextCursorInput, ArrowDownToLine, CircleDot } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { cn } from "@/lib/utils";
import { clock } from "@/lib/format";
import type { SessionEvent } from "@/lib/types";

export const STEP_LABEL: Record<string, string> = { landing: "İniş", product: "Ürün", cart: "Sepet", checkout: "Ödeme", purchase: "Satın alma" };

export function DeviceIcon({ device, className }: { device: string; className?: string }) {
  const I = device === "mobile" ? Smartphone : device === "tablet" ? Tablet : Monitor;
  return <I className={cn("size-4", className)} aria-hidden />;
}

const PILL_TONE = { red: "danger", amber: "warning", green: "success", muted: "neutral" } as const;

export function Pill({ tone, icon, children }: { tone: "red" | "amber" | "green" | "muted"; icon?: React.ReactNode; children: React.ReactNode }) {
  return <StatusBadge tone={PILL_TONE[tone]} icon={icon}>{children}</StatusBadge>;
}

export function SessionBadges({ rage, error, goal }: { rage: boolean; error: boolean; goal: boolean }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {rage && <Pill tone="red" icon={<Flame />}>Öfkeli tıklama</Pill>}
      {error && <Pill tone="amber" icon={<AlertTriangle />}>Hata</Pill>}
      {goal && <Pill tone="green" icon={<BadgeCheck />}>Hedefe ulaştı</Pill>}
    </span>
  );
}

const TL: Record<string, string> = {
  view_item: "Ürün görüntülendi", size_chart_open: "Beden tablosu açıldı", add_to_cart: "Sepete eklendi",
  begin_checkout: "Ödemeye geçildi", add_payment_info: "Ödeme bilgisi girildi", purchase: "Satın alma tamamlandı",
  form_start: "Forma başlandı", form_submit: "Form gönderildi", form_abandon: "Form yarım bırakıldı",
};

export function eventLabel(e: SessionEvent): string {
  const p = e.props ?? {};
  switch (e.type) {
    case "page_view": return `${e.path ?? "/"} açıldı`;
    case "click": return `“${e.text || e.selector || "sayfa"}” tıklandı`;
    case "rage_click": return "Aynı yere art arda tıklandı (öfkeli tıklama)";
    case "scroll": return `Sayfanın %${p.scroll_pct ?? ""} kadarı kaydırıldı`;
    case "js_error": return `JS hatası: ${String(p.message ?? "").slice(0, 70)}`;
    case "form_submit": return `Form gönderildi${p.form_id ? ` (${String(p.form_id)})` : ""}`;
    default: return TL[e.type] ?? e.type;
  }
}

export function eventIcon(type: string): { icon: React.ReactNode; tone: string } {
  const c = "size-3.5";
  switch (type) {
    case "page_view": return { icon: <FileText className={c} />, tone: "bg-muted text-muted-foreground" };
    case "click": return { icon: <MousePointerClick className={c} />, tone: "bg-muted text-muted-foreground" };
    case "rage_click": return { icon: <Flame className={c} />, tone: "bg-danger-subtle text-danger" };
    case "scroll": return { icon: <ArrowDownToLine className={c} />, tone: "bg-muted text-muted-foreground" };
    case "view_item": return { icon: <Eye className={c} />, tone: "bg-muted text-muted-foreground" };
    case "size_chart_open": return { icon: <Ruler className={c} />, tone: "bg-warning-subtle text-warning" };
    case "add_to_cart": return { icon: <ShoppingCart className={c} />, tone: "bg-muted text-muted-foreground" };
    case "begin_checkout": case "add_payment_info": return { icon: <CreditCard className={c} />, tone: "bg-muted text-muted-foreground" };
    case "purchase": return { icon: <BadgeCheck className={c} />, tone: "bg-success-subtle text-success" };
    case "js_error": return { icon: <Bug className={c} />, tone: "bg-danger-subtle text-danger" };
    case "form_start": case "form_submit": case "form_abandon": return { icon: <TextCursorInput className={c} />, tone: "bg-muted text-muted-foreground" };
    default: return { icon: <CircleDot className={c} />, tone: "bg-muted text-muted-foreground" };
  }
}

export { clock };
