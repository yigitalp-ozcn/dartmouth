"use client";
import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { BadgeCheck, Check, Database, FlaskConical, Radar, Sparkles, TriangleAlert, Wallet, type LucideIcon } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const V = LANDING.value;
const KIND: Record<string, { icon: LucideIcon; active: string; tile: string }> = {
  info: { icon: Database, active: "border-sky-200 bg-sky-50", tile: "bg-sky-100 text-sky-600" },
  work: { icon: Radar, active: "border-zinc-300 bg-zinc-50", tile: "bg-zinc-100 text-zinc-600" },
  test: { icon: FlaskConical, active: "border-violet-200 bg-violet-50", tile: "bg-violet-100 text-violet-600" },
  signal: { icon: TriangleAlert, active: "border-amber-200 bg-amber-50", tile: "bg-amber-100 text-amber-600" },
  money: { icon: Wallet, active: "border-orange-200 bg-orange-50", tile: "bg-orange-100 text-brand" },
  done: { icon: BadgeCheck, active: "border-emerald-200 bg-emerald-50", tile: "bg-emerald-100 text-emerald-600" },
};

/** The agent's reasoning feed: steps light up one by one, finished ones fade. */
function AgentFeed() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => setStep((s) => (s + 1) % (V.feed.length + 2)), step >= V.feed.length ? 2600 : 1600);
    return () => clearTimeout(t);
  }, [step]);
  return (
    <div className="relative h-[580px] overflow-hidden rounded-3xl border border-zinc-200 bg-white p-6 shadow-[0_20px_60px_rgba(24,24,27,0.08)]">
      <div className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
        <span className="flex size-7 items-center justify-center rounded-lg bg-gradient-to-br from-brand to-brand-amber text-white"><Sparkles className="size-4" /></span>
        {V.feedTitle}
        <span className="ml-auto flex items-center gap-1.5 text-xs font-normal text-zinc-500"><span className="size-1.5 animate-pulse rounded-full bg-brand" />canlı</span>
      </div>
      <div className="mt-5 space-y-3">
        {V.feed.map((f, i) => {
          const k = KIND[f.kind];
          const Icon = k.icon;
          const state = i < step ? "done" : i === step ? "active" : "todo";
          return (
            <motion.div key={f.title} layout
              animate={{ opacity: state === "todo" ? 0.35 : state === "done" ? 0.6 : 1, filter: state === "done" ? "blur(0.3px)" : "blur(0px)", scale: state === "active" ? 1.02 : 1 }}
              transition={{ duration: 0.35 }}
              className={cn("flex items-start gap-3 rounded-2xl border p-3", state === "active" ? k.active : "border-zinc-100 bg-white")}>
              <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-xl", k.tile)}><Icon className="size-4" /></span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-zinc-900">{f.title}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-zinc-500">{f.body}</p>
              </div>
              <AnimatePresence>
                {state === "done" && (
                  <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }} transition={{ type: "spring", stiffness: 400, damping: 18 }}
                    className="mt-1 flex size-5 items-center justify-center rounded-full bg-emerald-500 text-white"><Check className="size-3" strokeWidth={3} /></motion.span>
                )}
              </AnimatePresence>
            </motion.div>
          );
        })}
      </div>
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-white to-transparent" />
    </div>
  );
}

export function ValueProp() {
  return (
    <section id="urun" className="scroll-mt-24 bg-stone-50 py-24">
      <div className="container mx-auto grid items-center gap-16 px-4 md:px-6 lg:grid-cols-2">
        <motion.div initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5 }}>
          <p className="font-mono text-xs font-medium tracking-[0.12em] text-brand uppercase">{V.eyebrow}</p>
          <h2 className="mt-3 text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{V.title}</h2>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-zinc-600">{V.body}</p>
          <ul className="mt-10 space-y-5">
            {V.points.map((p) => (
              <li key={p.title} className="flex gap-4">
                <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-orange-100"><Check className="size-4 text-brand" strokeWidth={2.5} /></span>
                <div>
                  <p className="font-semibold text-zinc-900">{p.title}</p>
                  <p className="mt-1 text-zinc-600">{p.body}</p>
                </div>
              </li>
            ))}
          </ul>
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: 0.1 }}>
          <AgentFeed />
        </motion.div>
      </div>
    </section>
  );
}
