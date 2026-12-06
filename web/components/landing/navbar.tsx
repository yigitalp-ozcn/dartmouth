"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, ChevronDown, Menu, X } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";
import { ICONS } from "./icons";
import { Logo } from "./logo";

const N = LANDING.nav;
const LINKS = [
  { href: "/#urun", label: N.product },
  { href: "/#nasil-calisir", label: N.how },
  { href: "/#fiyatlandirma", label: N.pricing },
  { href: "/#guvenlik", label: N.security },
];

function SolutionsMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div ref={ref} className="relative" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 text-sm font-medium text-zinc-400 transition-colors hover:text-white">
        {N.solutions}<ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={{ duration: 0.15 }}
            className="absolute top-full left-1/2 w-[520px] -translate-x-1/2 pt-4">
            <div className="grid grid-cols-2 gap-2 rounded-2xl border border-white/10 bg-zinc-900/95 p-3 shadow-[0_16px_48px_rgba(0,0,0,0.45)] backdrop-blur-xl">
              {LANDING.solutions.map((s) => {
                const Icon = ICONS[s.icon];
                return (
                  <Link key={s.slug} href={`/cozumler/${s.slug}`} onClick={() => setOpen(false)}
                    className="group flex gap-3 rounded-xl p-3 transition-colors hover:bg-white/5">
                    <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-brand-soft"><Icon className="size-5" /></span>
                    <span>
                      <span className="block text-sm font-medium text-white">{s.title}</span>
                      <span className="mt-0.5 block text-xs leading-relaxed text-zinc-400">{s.body}</span>
                    </span>
                  </Link>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [mobile, setMobile] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 10);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  const glass = scrolled || mobile;
  return (
    <header className="fixed inset-x-0 top-0 z-50 px-4 py-3 md:px-6">
      <nav className={cn("mx-auto flex h-14 max-w-6xl items-center justify-between rounded-full px-4 transition-all duration-300 md:px-6",
        glass ? "border border-white/10 bg-zinc-900/80 shadow-[0_8px_32px_rgba(0,0,0,0.35)] backdrop-blur-xl" : "border border-transparent bg-transparent")}>
        <Link href="/" aria-label="Ana sayfa"><Logo /></Link>
        <div className="hidden items-center gap-8 md:flex">
          <Link href={LINKS[0].href} className="text-sm font-medium text-zinc-400 transition-colors hover:text-white">{LINKS[0].label}</Link>
          <Link href={LINKS[1].href} className="text-sm font-medium text-zinc-400 transition-colors hover:text-white">{LINKS[1].label}</Link>
          <SolutionsMenu />
          {LINKS.slice(2).map((l) => (
            <Link key={l.href} href={l.href} className="text-sm font-medium text-zinc-400 transition-colors hover:text-white">{l.label}</Link>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <Link href="/login" className="hidden rounded-full px-4 py-2 text-sm font-medium text-zinc-300 transition-colors hover:text-white sm:block">{N.login}</Link>
          <Link href="/dashboard" className="inline-flex h-9 items-center gap-1.5 rounded-full bg-gradient-to-r from-brand to-brand-soft px-5 text-sm font-medium text-white shadow-[0_4px_20px_rgba(255,74,0,0.35)] transition hover:brightness-110">
            {N.dashboard}<ArrowRight className="size-4" />
          </Link>
          <button type="button" aria-label={N.menu} aria-expanded={mobile} onClick={() => setMobile((v) => !v)}
            className="flex size-9 items-center justify-center rounded-full text-zinc-300 hover:bg-white/10 md:hidden">
            {mobile ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </nav>
      <AnimatePresence>
        {mobile && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}
            className="mx-auto mt-2 max-w-6xl rounded-3xl border border-white/10 bg-zinc-900/95 p-4 backdrop-blur-xl md:hidden">
            <div className="flex flex-col">
              {LINKS.map((l) => (
                <Link key={l.href} href={l.href} onClick={() => setMobile(false)} className="rounded-xl px-3 py-3 text-sm font-medium text-zinc-300 hover:bg-white/5 hover:text-white">{l.label}</Link>
              ))}
              <div className="mt-2 border-t border-white/10 pt-2">
                <p className="px-3 py-2 font-mono text-[11px] uppercase tracking-[0.08em] text-zinc-500">{N.solutions}</p>
                {LANDING.solutions.map((s) => (
                  <Link key={s.slug} href={`/cozumler/${s.slug}`} onClick={() => setMobile(false)} className="block rounded-xl px-3 py-3 text-sm font-medium text-zinc-300 hover:bg-white/5 hover:text-white">{s.title}</Link>
                ))}
              </div>
              <Link href="/login" onClick={() => setMobile(false)} className="mt-2 rounded-full border border-white/15 px-4 py-3 text-center text-sm font-medium text-white">{N.login}</Link>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
