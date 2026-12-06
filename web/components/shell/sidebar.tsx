"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Bug, Columns3, Filter, Flame, LayoutDashboard, Megaphone, PlayCircle, Route, Settings, Sparkles, Zap, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { Logo } from "@/components/landing/logo";
import { AUTH, NAV, T } from "@/lib/copy";
import { useAuthStatus } from "@/lib/api";
import { LogOut } from "lucide-react";
import { useFilters } from "@/lib/filters";

const ICONS: Record<string, LucideIcon> = { Sparkles, LayoutDashboard, Megaphone, BarChart3, Columns3, Filter, PlayCircle, Flame, Zap, Settings, Route, Bug };

function Item({ href, label, icon, onNavigate }: { href: string; label: string; icon: string; onNavigate?: () => void }) {
  const f = useFilters();
  const pathname = usePathname();
  const active = pathname === href || pathname.startsWith(href + "/");
  const Icon = ICONS[icon] ?? Sparkles;
  return (
    <Link href={f.href(href, undefined, { keepAd: false })} onClick={onNavigate} aria-current={active ? "page" : undefined}
      className={cn("relative flex items-center gap-2.5 rounded-lg py-2 pr-2.5 pl-4 text-[13px] transition-colors duration-150",
        active ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground")}>
      {/* The accent dot is the only marker of the active item; the label is also
          weighted and lightened, so colour is never the sole signal. */}
      {active && <span aria-hidden className="absolute left-0 size-1.5 rounded-full bg-accent" />}
      <Icon aria-hidden strokeWidth={1.5} className="size-4 shrink-0" />{label}
    </Link>
  );
}

function LogoutButton() {
  const auth = useAuthStatus();
  if (!auth.data?.required && !auth.data?.user) return null;
  return (
    <button type="button" title={AUTH.logout} aria-label={AUTH.logout}
      // Full navigation on purpose: drops every cached query of the signed-out account.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      onClick={async () => { await fetch("/api/auth/logout", { method: "POST" }); window.location.assign("/login"); }}
      className="ml-auto rounded-full p-1.5 text-muted-foreground transition-colors duration-150 hover:bg-muted hover:text-foreground">
      <LogOut strokeWidth={1.5} className="size-4" />
    </button>
  );
}

function Account() {
  const user = useAuthStatus().data?.user;
  const label = user ? (user.name || user.email) : T.user;
  return (
    <div className="flex items-center gap-2.5 rounded-lg px-2 py-1.5">
      <span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold uppercase text-muted-foreground">{label.slice(0, 1)}</span>
      <span className="min-w-0">
        <span className="block truncate text-[13px] font-medium">{label}</span>
        {user && <span className="block truncate text-[11px] text-muted-foreground">{user.email}</span>}
      </span>
      <LogoutButton />
    </div>
  );
}

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col bg-card">
      {/* Wordmark (brand deck), lowercase in CSS so the accessible name stays "Adnostic". */}
      <Link href="/dashboard" onClick={onNavigate} className="flex items-center px-5 py-4">
        <Logo tone="current" className="text-[19px]" />
      </Link>
      <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 pb-3">
        {NAV.top.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
        {NAV.groups.map((g) => (
          <div key={g.title} role="group" aria-labelledby={`nav-${g.title}`} className="flex flex-col gap-0.5">
            <div id={`nav-${g.title}`} data-testid="nav-group" className="mt-6 mb-2 px-4 font-mono text-[11px] uppercase tracking-[0.06em] text-muted-foreground">{g.title}</div>
            {g.items.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
          </div>
        ))}
        <div className="mt-auto flex flex-col gap-0.5 pt-6">
          {NAV.bottom.map((i) => <Item key={i.href} {...i} onNavigate={onNavigate} />)}
        </div>
      </nav>
      <div className="border-t p-3">
        <Account />
      </div>
    </div>
  );
}

export function Sidebar() {
  return <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r lg:block"><SidebarNav /></aside>;
}
