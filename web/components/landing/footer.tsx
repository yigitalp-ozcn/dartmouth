import Link from "next/link";
import { BRAND } from "@/lib/copy";
import { LANDING } from "@/lib/landing-copy";
import { Logo } from "./logo";

export function Footer() {
  return (
    <footer className="border-t border-zinc-100 bg-white py-8">
      <div className="container mx-auto flex flex-col items-center justify-between gap-4 px-4 md:flex-row md:px-6">
        <div className="flex items-center gap-3 text-sm text-zinc-500">
          <Logo tone="dark" />
          <span className="hidden text-zinc-300 sm:inline">|</span>
          <span>© {BRAND} {new Date().getFullYear()} {LANDING.footer.rights}</span>
        </div>
        <nav className="flex gap-6 text-sm text-zinc-500">
          {LANDING.footer.links.map((l) => <Link key={l.href} href={l.href} className="hover:text-zinc-900">{l.label}</Link>)}
        </nav>
      </div>
    </footer>
  );
}
