import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";

export function Trust() {
  const T = LANDING.trust;
  return (
    <section id="guvenlik" className="scroll-mt-24 border-y border-zinc-100 bg-white py-20">
      <div className="container mx-auto grid items-center gap-12 px-4 md:px-6 lg:grid-cols-2">
        <div>
          <p className="flex items-center gap-2 font-mono text-xs font-medium tracking-[0.12em] text-brand uppercase"><ShieldCheck className="size-4" />{T.eyebrow}</p>
          <h2 className="mt-4 text-3xl font-bold tracking-tight text-zinc-900 md:text-4xl">{T.title}</h2>
          <p className="mt-4 max-w-lg text-lg leading-relaxed text-zinc-600">{T.body}</p>
          <Link href="#iletisim" className="mt-8 inline-flex h-11 items-center rounded-full border border-zinc-300 px-6 text-sm font-medium text-zinc-900 transition hover:bg-zinc-50">{T.more}</Link>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-stone-50 p-8">
          <p className="font-semibold text-zinc-900">{T.boxTitle}</p>
          <ul className="mt-5 space-y-4">
            {T.items.map((it) => (
              <li key={it} className="flex gap-3 text-zinc-700">
                <span className="mt-2 size-2 shrink-0 rounded-full bg-emerald-500" />{it}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
