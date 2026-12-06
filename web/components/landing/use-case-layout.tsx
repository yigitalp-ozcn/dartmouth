"use client";
import Link from "next/link";
import { motion } from "motion/react";
import { ArrowRight, Check, X } from "lucide-react";
import { LANDING, SOLUTIONS } from "@/lib/landing-copy";
import { ContactSection } from "./contact-section";

const fade = { initial: { opacity: 0, y: 20 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true }, transition: { duration: 0.5 } };

/** Solution page: hero -> problem -> solution -> result -> "Detaylı bilgi al" (Adnostic use-case layout). */
export function UseCaseLayout({ slug }: { slug: string }) {
  const s = SOLUTIONS[slug];
  return (
    <>
      <section className="relative overflow-hidden bg-[#050505] pt-36 pb-24 text-white">
        <div aria-hidden className="pointer-events-none absolute top-0 left-1/2 h-[700px] w-[700px] -translate-x-1/2 rounded-full bg-brand/10 blur-[150px]" />
        <motion.div {...fade} className="relative container mx-auto max-w-4xl px-4 text-center md:px-6">
          <p className="inline-flex rounded-full border border-brand/30 bg-brand/10 px-4 py-1.5 text-xs font-medium text-brand-soft">{s.eyebrow}</p>
          <h1 className="mt-6 text-4xl leading-[1.1] font-bold tracking-tight md:text-6xl">{s.title}</h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-zinc-400">{s.sub}</p>
          <div className="mt-10 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/signup" className="inline-flex h-12 items-center justify-center gap-2 rounded-full bg-white px-8 font-medium text-black transition hover:bg-zinc-200">
              {LANDING.hero.primary}<ArrowRight className="size-4" />
            </Link>
            <Link href="#iletisim" className="inline-flex h-12 items-center justify-center rounded-full border border-zinc-700 px-8 font-medium text-white transition hover:bg-zinc-900">
              {LANDING.hero.secondary}
            </Link>
          </div>
        </motion.div>
      </section>

      <section className="bg-white py-24">
        <div className="container mx-auto px-4 md:px-6">
          <h2 className="text-center text-3xl font-bold tracking-tight text-zinc-900 md:text-4xl">{s.problemTitle}</h2>
          <div className="mx-auto mt-12 grid max-w-5xl gap-6 md:grid-cols-3">
            {s.problems.map((p, i) => (
              <motion.div key={p.title} {...fade} transition={{ duration: 0.5, delay: i * 0.08 }} className="rounded-3xl border border-zinc-200 bg-stone-50 p-7">
                <span className="flex size-9 items-center justify-center rounded-full bg-rose-100 text-rose-600"><X className="size-4" strokeWidth={2.5} /></span>
                <h3 className="mt-5 text-lg font-semibold text-zinc-900">{p.title}</h3>
                <p className="mt-2 text-zinc-600">{p.body}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      <section className="bg-stone-50 py-24">
        <div className="container mx-auto px-4 md:px-6">
          <h2 className="text-center text-3xl font-bold tracking-tight text-zinc-900 md:text-4xl">{s.solutionTitle}</h2>
          <div className="mx-auto mt-12 grid max-w-6xl gap-4 md:grid-cols-2 lg:grid-cols-4">
            {s.solutions.map((p, i) => (
              <motion.div key={p.title} {...fade} transition={{ duration: 0.5, delay: i * 0.08 }}
                className="relative overflow-hidden rounded-3xl border border-zinc-700 bg-gradient-to-br from-zinc-900 to-zinc-800 p-7 text-white">
                <div aria-hidden className="pointer-events-none absolute -top-16 -right-16 h-40 w-40 rounded-full bg-brand/15 blur-[70px]" />
                <span className="relative font-mono text-sm text-brand-soft">0{i + 1}</span>
                <h3 className="relative mt-4 text-lg font-semibold">{p.title}</h3>
                <p className="relative mt-2 text-sm leading-relaxed text-zinc-400">{p.body}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      <section className="bg-white py-24">
        <div className="container mx-auto px-4 md:px-6">
          <h2 className="text-center text-3xl font-bold tracking-tight text-zinc-900 md:text-4xl">{s.resultTitle}</h2>
          <div className="mx-auto mt-12 grid max-w-5xl gap-6 md:grid-cols-3">
            {s.results.map((p, i) => (
              <motion.div key={p.title} {...fade} transition={{ duration: 0.5, delay: i * 0.08 }} className="rounded-3xl border border-zinc-200 bg-white p-7 shadow-sm">
                <span className="flex size-9 items-center justify-center rounded-full bg-orange-100 text-brand"><Check className="size-4" strokeWidth={2.5} /></span>
                <h3 className="mt-5 text-lg font-semibold text-zinc-900">{p.title}</h3>
                <p className="mt-2 text-zinc-600">{p.body}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      <ContactSection kind={slug === "ajanslar" ? "agency" : "ecommerce"} title={s.ctaTitle} body={s.ctaBody} />
    </>
  );
}
