"use client";
import { AlertTriangle, BadgeCheck, Bug, CreditCard, Eye, FileText, Flame, MousePointerClick, Monitor, Ruler, ShoppingCart, Smartphone, Tablet, TextCursorInput, ArrowDownToLine, CircleDot } from "lucide-react";
import { cn } from "@/lib/utils";
import { clock } from "@/lib/format";
import type { SessionEvent } from "@/lib/types";

export const STEP_LABEL: Record<string, string> = { landing: "İniş", product: "Ürün", cart: "Sepet", checkout: "Ödeme", purchase: "Satın alma" };

export function DeviceIcon({ device, className }: { device: string; className?: string }) {
  const I = device === "mobile" ? Smartphone : device === "tablet" ? Tablet : Monitor;
  return <I className={cn("size-4", className)} aria-hidden />;
}

export function Pill({ tone, icon, children }: { tone: "red" | "amber" | "green" | "muted"; icon?: React.ReactNode; children: React.ReactNode }) {
  const t = {
    red: "bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300",
    amber: "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
    green: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
    muted: "bg-muted text-muted-foreground",
  }[tone];
  return <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium [&>svg]:size-3", t)}>{icon}{children}</span>;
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
    case "rage_click": return { icon: <Flame className={c} />, tone: "bg-red-100 text-red-600 dark:bg-red-500/20" };
    case "scroll": return { icon: <ArrowDownToLine className={c} />, tone: "bg-muted text-muted-foreground" };
    case "view_item": return { icon: <Eye className={c} />, tone: "bg-accent text-accent-foreground" };
    case "size_chart_open": return { icon: <Ruler className={c} />, tone: "bg-amber-100 text-amber-700 dark:bg-amber-500/20" };
    case "add_to_cart": return { icon: <ShoppingCart className={c} />, tone: "bg-accent text-accent-foreground" };
    case "begin_checkout": case "add_payment_info": return { icon: <CreditCard className={c} />, tone: "bg-accent text-accent-foreground" };
    case "purchase": return { icon: <BadgeCheck className={c} />, tone: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20" };
    case "js_error": return { icon: <Bug className={c} />, tone: "bg-red-100 text-red-600 dark:bg-red-500/20" };
    case "form_start": case "form_submit": case "form_abandon": return { icon: <TextCursorInput className={c} />, tone: "bg-muted text-muted-foreground" };
    default: return { icon: <CircleDot className={c} />, tone: "bg-muted text-muted-foreground" };
  }
}

export { clock };
