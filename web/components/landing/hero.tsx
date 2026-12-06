"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, BadgeCheck, Check, Loader2, SendHorizontal, Sparkles } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";
import { ICONS } from "./icons";

const H = LANDING.hero;
const D = H.demo;
const S = D.steps.length;
// Phases: 0 empty · 1 question · 2..S+1 reasoning steps · S+2 answer · S+3 diagnosis · S+4 recommendations · S+5 approved
const LAST = S + 5;
const DELAY = (p: number) => (p === 0 ? 700 : p === 1 ? 1100 : p <= S + 1 ? 1000 : p === S + 2 ? 2400 : p === LAST ? 4200 : 1500);

/** Typed text for the newest line; earlier lines are shown whole. */
function Typed({ text, active }: { text: string; active: boolean }) {
  const [n, setN] = useState(active ? 0 : text.length);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setN((v) => (v >= text.length ? v : v + 1)), 18);
    return () => clearInterval(id);
  }, [active, text]);
  return <>{active ? text.slice(0, n) : text}{active && n < text.length && <span className="ml-0.5 inline-block h-3.5 w-px animate-pulse bg-zinc-300 align-middle" />}</>;
}

const fadeIn = { initial: { opacity: 0, y: 6 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0 }, transition: { duration: 0.25 } };

/** The agent chat from the panel (/agent), as a looping demo: question → live reasoning → diagnosis → ranked advice. */
function AgentChatDemo() {
  const [p, setP] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => setP((v) => (v >= LAST ? 0 : v + 1)), DELAY(p));
    return () => clearTimeout(t);
  }, [p]);
  const stepsShown = Math.max(0, Math.min(S, p - 1));
  const thinking = p >= 2 && p <= S + 1;
  const answered = p >= S + 2;
  return (
    <div className="relative mx-auto w-full max-w-md">
      <div aria-hidden className="absolute -inset-6 rounded-[2rem] bg-brand/15 blur-[60px]" />
      <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-900/80 shadow-[0_24px_80px_rgba(0,0,0,0.6)] backdrop-blur-xl">
        <div className="flex items-center justify-between gap-3 border-b border-white/5 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex size-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand to-brand-amber text-white"><Sparkles className="size-4" /></span>
            <p className="text-sm font-medium text-white">{D.agent}</p>
          </div>
          <span className="flex items-center gap-1.5 rounded-full border border-white/10 bg-black/40 px-2.5 py-1 text-[11px] text-zinc-300">
            <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-brand opacity-70" /><span className="relative inline-flex size-2 rounded-full bg-brand" /></span>
            {D.live}
          </span>
        </div>

        <div className="min-h-[392px] space-y-3 px-5 py-4">
          <AnimatePresence initial={false}>
            {p >= 1 && (
              <motion.div key="q" {...fadeIn} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-white/10 px-3.5 py-2 text-[13px] text-white">
                <Typed text={D.question} active={p === 1} />
              </motion.div>
            )}
            {p >= 2 && (
              <motion.div key="steps" {...fadeIn} className="rounded-2xl border border-white/5 bg-black/30 px-3.5 py-3">
                <p className="flex items-center gap-2 text-xs text-zinc-400">
                  {thinking ? <Loader2 className="size-3.5 animate-spin text-brand-soft" /> : <Check className="size-3.5 text-emerald-400" />}
                  {thinking ? D.thinking : D.thought(S)}
                </p>
                <div className="mt-2 space-y-1.5">
                  {D.steps.slice(0, stepsShown).map((s, i) => {
                    const Icon = ICONS[s.icon];
                    const cur = thinking && i === stepsShown - 1;
                    return (
                      <motion.div key={s.text} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} className="flex items-center gap-2 text-[12px]">
                        <Icon className={cn("size-3.5 shrink-0", cur ? "text-brand-soft" : "text-zinc-500")} />
                        <span className={cur ? "text-zinc-200" : "text-zinc-400"}>{s.text}</span>
                        <span className="ml-auto truncate text-[11px] text-zinc-600">{s.meta}</span>
                      </motion.div>
                    );
                  })}
                </div>
              </motion.div>
            )}
            {answered && (
              <motion.div key="a" {...fadeIn} className="space-y-3">
                <p className="text-[13px] leading-relaxed text-zinc-200"><Typed text={D.answer} active={p === S + 2} /></p>
                {p >= S + 3 && (
                  <motion.div {...fadeIn} className="flex items-center gap-2">
                    <span className="text-[11px] text-zinc-500">{D.diagnosisLabel}</span>
                    {D.diagnosis.map((d, i) => (
                      <span key={d} className={cn("rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                        i === D.diagnosisActive ? "border-brand/50 bg-brand/15 text-brand-soft" : "border-white/10 text-zinc-600")}>{d}</span>
                    ))}
                  </motion.div>
                )}
                {p >= S + 4 && (
                  <motion.ol {...fadeIn} className="space-y-1.5">
                    {D.recs.map((r, i) => (
                      <li key={r} className="flex gap-2.5 rounded-xl border border-white/5 bg-white/[0.03] px-3 py-2 text-[13px] text-zinc-200">
                        <span className="font-mono text-brand-soft">{i + 1}.</span>{r}
                      </li>
                    ))}
                  </motion.ol>
                )}
                {p >= S + 5 && (
                  <motion.p {...fadeIn} className="flex items-center gap-1.5 text-xs text-emerald-300"><BadgeCheck className="size-4" />{D.approve}</motion.p>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <div className="border-t border-white/5 px-4 py-3">
          <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-black/40 px-3 py-2 text-[13px] text-zinc-500">
            {D.input}<SendHorizontal className="ml-auto size-4" />
          </div>
        </div>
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
          <AgentChatDemo />
        </motion.div>
      </div>
    </section>
  );
}
