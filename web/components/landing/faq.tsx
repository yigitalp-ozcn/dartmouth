"use client";
import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

export function Faq() {
  const F = LANDING.faq;
  const [open, setOpen] = useState<number | null>(0);
  return (
    <section className="bg-stone-50 py-24">
      <div className="container mx-auto max-w-3xl px-4 md:px-6">
        <h2 className="text-center text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{F.title}</h2>
        <div className="mt-12 divide-y divide-zinc-200 rounded-3xl border border-zinc-200 bg-white">
          {F.items.map((it, i) => {
            const on = open === i;
            return (
              <div key={it.q}>
                <button type="button" aria-expanded={on} onClick={() => setOpen(on ? null : i)}
                  className="flex w-full items-center justify-between gap-4 px-6 py-5 text-left font-medium text-zinc-900 transition-colors hover:text-brand">
                  {it.q}<ChevronDown className={cn("size-5 shrink-0 text-zinc-400 transition-transform duration-300", on && "rotate-180 text-brand")} />
                </button>
                <div className={cn("grid transition-all duration-300", on ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")}>
                  <div className="overflow-hidden"><p className="px-6 pb-5 text-zinc-600">{it.a}</p></div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
