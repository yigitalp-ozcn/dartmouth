"use client";
import { motion } from "motion/react";
import { LANDING } from "@/lib/landing-copy";
import { ICONS } from "./icons";

export function PlatformStrip() {
  return (
    <section className="bg-white px-4 py-16 md:px-6">
      <motion.div initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-80px" }} transition={{ duration: 0.5 }}
        className="relative mx-auto max-w-6xl overflow-hidden rounded-3xl bg-zinc-900 p-8">
        <div aria-hidden className="pointer-events-none absolute -top-24 right-0 h-64 w-64 rounded-full bg-brand/20 blur-[100px]" />
        <div className="relative grid grid-cols-2 gap-8 md:grid-cols-3 lg:grid-cols-6">
          {LANDING.strip.map((s) => {
            const Icon = ICONS[s.icon];
            return (
              <div key={s.title} className="group">
                <span className="flex size-10 items-center justify-center rounded-xl bg-zinc-800 text-zinc-400 transition-colors group-hover:bg-brand/15 group-hover:text-brand-soft"><Icon className="size-5" /></span>
                <p className="mt-3 text-sm font-semibold text-white">{s.title}</p>
                <p className="mt-1 text-xs leading-relaxed text-zinc-400">{s.body}</p>
              </div>
            );
          })}
        </div>
      </motion.div>
    </section>
  );
}
