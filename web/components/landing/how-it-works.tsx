"use client";
import { motion } from "motion/react";
import { ArrowRight, Check } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { ICONS } from "./icons";

const W = LANDING.how;

/** Topla → Tanı → Karşılaştır → Öner: the pitch deck's four steps, each backed by a panel feature. */
export function HowItWorks() {
  return (
    <section id="nasil-calisir" className="scroll-mt-24 bg-white py-24">
      <div className="container mx-auto px-4 md:px-6">
        <div className="mx-auto max-w-3xl text-center">
          <p className="font-mono text-xs font-medium tracking-[0.12em] text-brand uppercase">{W.eyebrow}</p>
          <h2 className="mt-3 text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{W.title}</h2>
          <p className="mt-5 text-lg leading-relaxed text-zinc-600">“{W.quote}”</p>
        </div>
        <div className="mx-auto mt-14 grid max-w-6xl gap-4 md:grid-cols-2 lg:grid-cols-4">
          {W.steps.map((s, i) => {
            const Icon = ICONS[s.icon];
            return (
              <motion.div key={s.title} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }}
                transition={{ duration: 0.5, delay: i * 0.1 }}
                className="relative flex flex-col rounded-3xl border border-zinc-200 bg-stone-50 p-6">
                <div className="flex items-center justify-between">
                  <span className="flex size-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand to-brand-soft text-white"><Icon className="size-5" /></span>
                  <span className="font-mono text-sm font-semibold text-zinc-300">{s.n}</span>
                </div>
                <h3 className="mt-5 text-xl font-semibold text-zinc-900">{s.title}</h3>
                <p className="mt-1 text-xs font-medium tracking-wide text-brand-deep uppercase">{s.tag}</p>
                <p className="mt-3 text-sm leading-relaxed text-zinc-600">{s.body}</p>
                <ul className="mt-5 space-y-2 border-t border-zinc-200 pt-4">
                  {s.items.map((it) => (
                    <li key={it} className="flex gap-2 text-[13px] text-zinc-700">
                      <Check className="mt-0.5 size-3.5 shrink-0 text-brand" strokeWidth={2.5} />{it}
                    </li>
                  ))}
                </ul>
                {i < W.steps.length - 1 && (
                  <span aria-hidden className="absolute top-1/2 -right-3 z-10 hidden size-6 -translate-y-1/2 items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-400 lg:flex">
                    <ArrowRight className="size-3.5" />
                  </span>
                )}
              </motion.div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
