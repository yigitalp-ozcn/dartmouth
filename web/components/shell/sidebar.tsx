"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, Columns3, Filter, Flame, GitFork, LayoutDashboard, Megaphone, PlayCircle, Route, Settings, Sparkles, Zap, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { AUTH, BRAND, NAV, T } from "@/lib/copy";
import { useAuthStatus } from "@/lib/api";
import { LogOut } from "lucide-react";
import { useFilters } from "@/lib/filters";

const ICONS: Record<string, LucideIcon> = { Sparkles, LayoutDashboard, Megaphone, BarChart3, Columns3, Filter, PlayCircle, Flame, Zap, Settings, Route, GitFork };

function Item({ href, label, icon, onNavigate }: { href: string; label: string; icon: string; onNavigate?: () => void }) {
  const f = useFilters();
  const pathname = usePathname();
  const active = href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
  const Icon = ICONS[icon] ?? Sparkles;
  return (
    <Link href={f.href(href, undefined, { keepAd: false })} onClick={onNavigate} aria-current={active ? "page" : undefined}
      className={cn("flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
        active ? "bg-sidebar-accent text-sidebar-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground")}>
      <Icon className={cn("size-4", active && "text-primary")} />{label}
    </Link>
  );
}

function LogoutButton() {
  const auth = useAuthStatus();
  const router = useRouter();
  if (!auth.data?.required) return null;
  return (
    <button type="button" title={AUTH.logout} aria-label={AUTH.logout}
      onClick={async () => { await fetch("/api/auth/logout", { method: "POST" }); router.replace("/login"); }}
      className="ml-auto rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground">
      <LogOut className="size-4" />
    </button>
  );
}

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col bg-sidebar">
      <Link href="/" className="flex items-center gap-2 px-5 py-4" onClick={onNavigate}>
        <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">{BRAND[0]}</span>
        <span className="text-[15px] font-semibold tracking-tight">{BRAND}</span>
      </Link>
      <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 pb-3">
        {NAV.top.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
        <div className="mt-4 mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground/70">{NAV.analysis.title}</div>
        {NAV.analysis.items.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
        <div className="mt-auto flex flex-col gap-0.5 pt-6">
          {NAV.bottom.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
        </div>
      </nav>
      <div className="border-t p-3">
        <div className="flex items-center gap-2.5 rounded-lg px-2 py-1.5">
          <span className="flex size-8 items-center justify-center rounded-full bg-accent text-xs font-semibold text-accent-foreground">P</span>
          <span className="text-sm font-medium">{T.user}</span>
          <LogoutButton />
        </div>
      </div>
    </div>
  );
}

export function Sidebar() {
  return <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r lg:block"><SidebarNav /></aside>;
}
