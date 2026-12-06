"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Megaphone, MousePointerClick } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const H = LANDING.hero;
const D = H.demo;
const EVENTS = D.events;
const SCORES = [0, 4, 8, 12, 40, 62, 72]; // frustration score after each event (index = events shown)

const TONE: Record<string, string> = {
  muted: "bg-zinc-500",
  success: "bg-emerald-400",
  warning: "bg-amber-400",
  danger: "bg-rose-500",
};

/** Typed text for the newest line; earlier lines are shown whole. */
function Typed({ text, active }: { text: string; active: boolean }) {
  const [n, setN] = useState(active ? 0 : text.length);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setN((v) => (v >= text.length ? v : v + 1)), 22);
    return () => clearInterval(id);
  }, [active, text]);
  return <>{text.slice(0, n)}{active && n < text.length && <span className="ml-0.5 inline-block h-3.5 w-px animate-pulse bg-zinc-300 align-middle" />}</>;
}

function SessionDemo() {
  const [shown, setShown] = useState(0); // number of events visible
  const [done, setDone] = useState(false);
  useEffect(() => {
    let t: ReturnType<typeof setTimeout>;
    if (shown < EVENTS.length) t = setTimeout(() => setShown((s) => s + 1), shown === 0 ? 700 : 1300);
    else if (!done) t = setTimeout(() => setDone(true), 900);
    else t = setTimeout(() => { setShown(0); setDone(false); }, 4200);
    return () => clearTimeout(t);
  }, [shown, done]);
  const score = SCORES[shown];
  const stage = done ? 2 : shown >= 4 ? 1 : 0;
  return (
    <div className="relative mx-auto w-full max-w-md">
      <div aria-hidden className="absolute -inset-6 rounded-[2rem] bg-brand/15 blur-[60px]" />
      <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-900/80 shadow-[0_24px_80px_rgba(0,0,0,0.6)] backdrop-blur-xl">
        {/* header: ad -> landing page */}
        <div className="flex items-center justify-between gap-3 border-b border-white/5 px-5 py-4">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-[#1877f2]/20 text-[#5b9dff]"><Megaphone className="size-4" /></span>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-white">{D.ad}</p>
              <p className="truncate font-mono text-[11px] text-zinc-500">{D.page}</p>
            </div>
          </div>
          <span className="flex shrink-0 items-center gap-1.5 rounded-full border border-white/10 bg-black/40 px-2.5 py-1 text-[11px] text-zinc-300">
            <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-brand opacity-70" /><span className="relative inline-flex size-2 rounded-full bg-brand" /></span>
            {D.live}
          </span>
        </div>
        {/* timeline */}
        <div className="min-h-[248px] space-y-2.5 px-5 py-4">
          <AnimatePresence initial={false}>
            {EVENTS.slice(0, shown).map((e, i) => (
              <motion.div key={`${e.t}-${i}`} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}
                className="flex items-start gap-3">
                <span className="mt-0.5 w-10 shrink-0 font-mono text-[11px] text-zinc-500">{e.t}</span>
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", TONE[e.tone])} />
                <span className={cn("text-[13px] leading-snug", e.tone === "danger" ? "text-rose-300" : e.tone === "warning" ? "text-amber-200" : "text-zinc-300")}>
                  {e.tone === "warning" && <MousePointerClick className="mr-1 inline size-3.5 -translate-y-px" />}
                  <Typed text={e.text} active={i === shown - 1 && !done} />
                </span>
              </motion.div>
            ))}
          </AnimatePresence>
          {shown === 0 && (
            <div className="flex items-center gap-1.5 pt-2 pl-[52px]">
              <span className="size-1.5 animate-bounce rounded-full bg-zinc-500" />
              <span className="size-1.5 animate-bounce rounded-full bg-zinc-500 [animation-delay:120ms]" />
              <span className="size-1.5 animate-bounce rounded-full bg-zinc-500 [animation-delay:240ms]" />
            </div>
          )}
        </div>
        {/* frustration score */}
        <div className="border-t border-white/5 px-5 py-4">
          <div className="flex items-center justify-between text-xs">
            <span className="text-zinc-400">{D.score}</span>
            <span className={cn("font-mono text-sm font-semibold tabular-nums", score >= 30 ? "text-brand-soft" : "text-zinc-300")}>{score}<span className="text-zinc-600">/100</span></span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/5">
            <motion.div className="h-full rounded-full bg-gradient-to-r from-brand-amber via-brand-soft to-brand" animate={{ width: `${score}%` }} transition={{ type: "spring", stiffness: 80, damping: 18 }} />
          </div>
          <AnimatePresence>
            {done && (
              <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                className="mt-3 flex items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2">
                <span className="text-xs text-rose-200">{D.loss}</span>
                <span className="font-mono text-sm font-semibold text-rose-300">{D.lossValue}</span>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
      {/* status pills */}
      <div className="relative mt-5 flex flex-wrap justify-center gap-2">
        {D.states.map((s, i) => (
          <span key={s} className={cn("rounded-full border px-3 py-1 text-xs font-medium transition-all duration-300",
            i === stage ? "border-brand/40 bg-brand/15 text-brand-soft" : i < stage ? "border-white/10 bg-white/5 text-zinc-300" : "border-white/5 bg-transparent text-zinc-600")}>
            {s}
          </span>
        ))}
      </div>
    </div>
  );
}

export function Hero() {
  return (
    <section className="relative flex min-h-screen items-center overflow-hidden bg-[#050505] pt-24 pb-16 text-white">
      <div aria-hidden className="pointer-events-none absolute top-1/4 left-1/2 h-[800px] w-[800px] -translate-x-1/2 rounded-full bg-brand/10 blur-[150px]" />
      <div aria-hidden className="pointer-events-none absolute bottom-0 left-0 h-[600px] w-[600px] rounded-full bg-amber-500/5 blur-[120px]" />
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgba(255,255,255,0.03)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:64px_64px] [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)]" />
      <div className="relative z-10 container mx-auto grid items-center gap-16 px-4 md:px-6 lg:grid-cols-2">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }} className="space-y-8">
          <h1 className="text-5xl leading-[1.1] font-bold tracking-tight md:text-7xl">
            {H.titleA}{" "}
            <span className="bg-gradient-to-r from-brand via-brand-soft to-brand-amber bg-clip-text text-transparent">{H.titleB}</span>
          </h1>
          <p className="max-w-lg text-xl leading-relaxed text-zinc-400">{H.sub}</p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Link href="/signup" className="inline-flex h-12 items-center justify-center gap-2 rounded-full bg-white px-8 text-base font-medium text-black transition hover:bg-zinc-200">
              {H.primary}<ArrowRight className="size-4" />
            </Link>
            <Link href="#iletisim" className="inline-flex h-12 items-center justify-center rounded-full border border-zinc-700 px-8 text-base font-medium text-white transition hover:bg-zinc-900">
              {H.secondary}
            </Link>
          </div>
          <p className="text-sm text-zinc-500">{H.note}</p>
        </motion.div>
        <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, delay: 0.15 }}>
          <SessionDemo />
        </motion.div>
      </div>
    </section>
  );
}
