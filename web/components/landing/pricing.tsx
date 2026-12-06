"use client";
import Link from "next/link";
import { motion } from "motion/react";
import { Check } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const P = LANDING.pricing;

export function Pricing() {
  return (
    <section id="fiyatlandirma" className="relative scroll-mt-24 overflow-hidden bg-white py-24">
      <div aria-hidden className="pointer-events-none absolute top-40 left-1/2 h-[480px] w-[900px] -translate-x-1/2 rounded-full bg-brand/5 blur-[120px]" />
      <div className="relative container mx-auto px-4 md:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="font-mono text-xs font-medium tracking-[0.12em] text-brand uppercase">{P.eyebrow}</p>
          <h2 className="mt-3 text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{P.title}</h2>
          <p className="mt-4 text-lg text-zinc-600">{P.sub}</p>
        </div>
        <div className="mx-auto mt-14 grid max-w-7xl items-stretch gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {P.plans.map((plan, i) => {
            const custom = plan.price === null;
            const href = custom ? "#iletisim" : `/signup?plan=${plan.key}`;
            const cta = custom ? P.contactCta : plan.price === 0 ? P.cta : P.ctaPaid;
            return (
              <motion.div key={plan.key} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: i * 0.08 }}
                className={cn("relative rounded-3xl p-px", plan.popular ? "bg-gradient-to-b from-brand via-brand-soft to-brand-amber shadow-[0_24px_60px_rgba(255,74,0,0.18)]" : "bg-zinc-200")}>
                <div className={cn("flex h-full flex-col rounded-[calc(1.5rem-1px)] p-6", plan.popular ? "bg-zinc-950 text-white" : "bg-white text-zinc-900")}>
                  <p className={cn("font-mono text-[11px] font-medium tracking-[0.1em] uppercase", plan.popular ? "text-brand-soft" : "text-brand-deep")}>{plan.segment}</p>
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <h3 className="text-xl font-semibold">{plan.name}</h3>
                    {plan.popular && <span className="rounded-full bg-gradient-to-r from-brand to-brand-soft whitespace-nowrap px-2.5 py-0.5 text-[11px] font-medium text-white">{P.popular}</span>}
                  </div>
                  <div className="mt-5 flex items-baseline gap-1">
                    <span className="text-4xl font-bold tracking-tight tabular-nums">{custom ? P.quote : `$${plan.price}`}</span>
                    {!custom && <span className={plan.popular ? "text-zinc-400" : "text-zinc-500"}>{P.perMonth}</span>}
                  </div>
                  <p className={cn("mt-1 text-sm", plan.popular ? "text-zinc-400" : "text-zinc-600")}>{plan.visits}</p>
                  <Link href={href}
                    className={cn("mt-6 inline-flex h-10 items-center justify-center rounded-full text-sm font-medium transition",
                      plan.popular ? "bg-gradient-to-r from-brand to-brand-soft text-white hover:brightness-110"
                        : custom ? "border border-zinc-300 text-zinc-900 hover:bg-zinc-50" : "bg-zinc-900 text-white hover:bg-zinc-800")}>
                    {cta}
                  </Link>
                  <ul className="mt-6 space-y-2.5 text-sm">
                    {plan.features.map((f) => (
                      <li key={f} className="flex gap-2.5">
                        <Check className={cn("mt-0.5 size-4 shrink-0", plan.popular ? "text-brand-soft" : "text-brand")} strokeWidth={2.5} />
                        <span className={plan.popular ? "text-zinc-300" : "text-zinc-700"}>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </motion.div>
            );
          })}
        </div>
        <p className="mt-10 text-center text-zinc-600">
          {P.custom}{" "}
          <Link href="#iletisim" className="font-medium text-brand underline-offset-4 hover:underline">{P.customCta}</Link>
        </p>
      </div>
    </section>
  );
}
