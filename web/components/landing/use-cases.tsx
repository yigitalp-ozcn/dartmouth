"use client";
import Link from "next/link";
import { motion } from "motion/react";
import { ArrowRight } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { ICONS } from "./icons";

export function UseCases() {
  const U = LANDING.useCases;
  return (
    <section id="cozumler" className="scroll-mt-24 bg-stone-50 py-24">
      <div className="container mx-auto px-4 md:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{U.title}</h2>
          <p className="mt-4 text-lg text-zinc-600">{U.sub}</p>
        </div>
        <div className="mx-auto mt-14 grid max-w-4xl gap-6 md:grid-cols-2">
          {LANDING.solutions.map((s, i) => {
            const Icon = ICONS[s.icon];
            return (
              <motion.div key={s.slug} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: i * 0.1 }}>
                <Link href={`/cozumler/${s.slug}`}
                  className="group flex h-full flex-col rounded-3xl border border-zinc-200 bg-white p-8 shadow-sm transition-all hover:border-orange-200 hover:shadow-lg">
                  <span className="flex size-12 items-center justify-center rounded-2xl bg-orange-50 text-brand"><Icon className="size-6" /></span>
                  <h3 className="mt-6 text-2xl font-semibold text-zinc-900">{s.title}</h3>
                  <p className="mt-2 flex-1 text-zinc-600">{s.body}</p>
                  <span className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-brand">
                    {U.more}<ArrowRight className="size-4 -translate-x-1 transition-transform group-hover:translate-x-0.5" />
                  </span>
                </Link>
              </motion.div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
