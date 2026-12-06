"use client";
import { useState } from "react";
import Link from "next/link";
import { motion } from "motion/react";
import { Check } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const P = LANDING.pricing;
const tl = (n: number) => "₺" + Math.round(n).toLocaleString("tr-TR");

export function Pricing() {
  const [yearly, setYearly] = useState(false);
  return (
    <section id="fiyatlandirma" className="relative scroll-mt-24 overflow-hidden bg-white py-24">
      <div aria-hidden className="pointer-events-none absolute top-40 left-1/2 h-[480px] w-[900px] -translate-x-1/2 rounded-full bg-brand/5 blur-[120px]" />
      <div className="relative container mx-auto px-4 md:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="font-mono text-xs font-medium tracking-[0.12em] text-brand uppercase">{P.eyebrow}</p>
          <h2 className="mt-3 text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{P.title}</h2>
          <p className="mt-4 text-lg text-zinc-600">{P.sub}</p>
          <div role="radiogroup" className="mt-8 inline-flex items-center rounded-full border border-zinc-200 bg-stone-50 p-1 text-sm">
            {[false, true].map((y) => (
              <button key={String(y)} type="button" role="radio" aria-checked={yearly === y} onClick={() => setYearly(y)}
                className={cn("relative rounded-full px-5 py-2 font-medium transition-colors", yearly === y ? "text-white" : "text-zinc-600 hover:text-zinc-900")}>
                {yearly === y && <motion.span layoutId="billing" className="absolute inset-0 rounded-full bg-zinc-900" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
                <span className="relative flex items-center gap-2">
                  {y ? P.yearly : P.monthly}
                  {y && <span className={cn("rounded-full px-2 py-0.5 text-[11px]", yearly ? "bg-brand text-white" : "bg-orange-100 text-brand-deep")}>{P.yearlyNote}</span>}
                </span>
              </button>
            ))}
          </div>
        </div>
        <div className="mx-auto mt-14 grid max-w-6xl items-stretch gap-6 lg:grid-cols-3">
          {P.plans.map((plan, i) => {
            const price = yearly ? (plan.price * 10) / 12 : plan.price;
            return (
              <motion.div key={plan.key} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: i * 0.1 }}
                className={cn("relative rounded-3xl p-px", plan.popular ? "bg-gradient-to-b from-brand via-brand-soft to-brand-amber shadow-[0_24px_60px_rgba(255,74,0,0.18)]" : "bg-zinc-200")}>
                <div className={cn("flex h-full flex-col rounded-[calc(1.5rem-1px)] p-8", plan.popular ? "bg-zinc-950 text-white" : "bg-white text-zinc-900")}>
                  <div className="flex items-center justify-between">
                    <h3 className="text-xl font-semibold">{plan.name}</h3>
                    {plan.popular && <span className="rounded-full bg-gradient-to-r from-brand to-brand-soft px-3 py-1 text-xs font-medium text-white">{P.popular}</span>}
                  </div>
                  <p className={cn("mt-3 min-h-12 text-sm leading-relaxed", plan.popular ? "text-zinc-400" : "text-zinc-600")}>{plan.body}</p>
                  <div className="mt-6 flex items-baseline gap-1">
                    <span className="text-5xl font-bold tracking-tight tabular-nums">{tl(price)}</span>
                    <span className={plan.popular ? "text-zinc-400" : "text-zinc-500"}>{P.perMonth}</span>
                  </div>
                  <p className={cn("mt-1 h-5 text-xs", plan.popular ? "text-zinc-500" : "text-zinc-400")}>{yearly ? `${tl(plan.price * 10)} ${P.billedYearly}` : ""}</p>
                  <Link href={`/signup?plan=${plan.key}`}
                    className={cn("mt-6 inline-flex h-11 items-center justify-center rounded-full text-sm font-medium transition",
                      plan.popular ? "bg-gradient-to-r from-brand to-brand-soft text-white hover:brightness-110" : "bg-zinc-900 text-white hover:bg-zinc-800")}>
                    {P.cta}
                  </Link>
                  <ul className="mt-8 space-y-3 text-sm">
                    {plan.features.map((f) => (
                      <li key={f} className="flex gap-3">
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
