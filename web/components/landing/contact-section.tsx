"use client";
import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";

const C = LANDING.contact;
const FIELD = "h-12 w-full rounded-2xl border border-zinc-700 bg-zinc-900 px-4 text-sm text-white placeholder:text-zinc-500 outline-none transition focus:border-brand focus:ring-2 focus:ring-brand/30";

/** "Detaylı bilgi al": stores a lead (POST /api/leads). `kind` preselects the business type on solution pages. */
export function ContactSection({ kind = "ecommerce", title = C.title, body = C.body }: { kind?: string; title?: string; body?: string }) {
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setState("sending");
    setError(null);
    try {
      const r = await fetch("/api/leads", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      if (r.ok) { setState("sent"); return; }
      const j = await r.json().catch(() => null);
      setError(typeof j?.detail === "string" ? j.detail : C.error);
    } catch {
      setError(C.error);
    }
    setState("error");
  }
  return (
    <section id="iletisim" className="relative scroll-mt-24 overflow-hidden bg-[#050505] py-24 text-white">
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-brand/10 blur-[100px]" />
      <div aria-hidden className="pointer-events-none absolute -bottom-40 left-1/2 h-[420px] w-[820px] -translate-x-1/2 rounded-full bg-brand/20 blur-[140px]" />
      <div className="relative container mx-auto grid gap-12 px-4 md:px-6 lg:grid-cols-[1fr_1.1fr] lg:items-center">
        <div>
          <p className="font-mono text-xs font-medium tracking-[0.12em] text-brand-soft uppercase">{C.eyebrow}</p>
          <h2 className="mt-4 text-4xl font-bold tracking-tight md:text-5xl">{title}</h2>
          <p className="mt-5 max-w-lg text-lg leading-relaxed text-zinc-400">{body}</p>
        </div>
        <div className="rounded-3xl border border-white/10 bg-zinc-900/60 p-6 backdrop-blur-xl md:p-8">
          <AnimatePresence mode="wait">
            {state === "sent" ? (
              <motion.div key="ok" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col items-center py-10 text-center" role="status">
                <span className="flex size-14 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-400"><CheckCircle2 className="size-7" /></span>
                <p className="mt-5 text-2xl font-semibold">{C.successTitle}</p>
                <p className="mt-2 max-w-sm text-zinc-400">{C.successBody}</p>
              </motion.div>
            ) : (
              <motion.form key="form" onSubmit={submit} exit={{ opacity: 0 }} className="grid gap-4 sm:grid-cols-2">
                <label className="text-sm text-zinc-300">{C.name}
                  <input name="name" required maxLength={120} autoComplete="name" className={`${FIELD} mt-1.5`} />
                </label>
                <label className="text-sm text-zinc-300">{C.email}
                  <input name="email" type="email" required maxLength={254} autoComplete="email" className={`${FIELD} mt-1.5`} />
                </label>
                <label className="text-sm text-zinc-300">{C.company}
                  <input name="company" maxLength={160} autoComplete="organization" className={`${FIELD} mt-1.5`} />
                </label>
                <label className="text-sm text-zinc-300">{C.kind}
                  <select name="kind" defaultValue={kind} className={`${FIELD} mt-1.5 appearance-none`}>
                    {C.kinds.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
                  </select>
                </label>
                <label className="text-sm text-zinc-300 sm:col-span-2">{C.budget}
                  <select name="budget" defaultValue="" className={`${FIELD} mt-1.5 appearance-none`}>
                    {C.budgets.map((b) => <option key={b} value={b}>{b || C.budgetNone}</option>)}
                  </select>
                </label>
                <label className="text-sm text-zinc-300 sm:col-span-2">{C.message}
                  <textarea name="message" rows={4} maxLength={2000} className={`${FIELD} mt-1.5 h-auto py-3`} />
                </label>
                {/* honeypot: hidden from people, bots fill it */}
                <input name="website" tabIndex={-1} autoComplete="off" aria-hidden className="absolute -left-[9999px] h-0 w-0 opacity-0" />
                {error && <p role="alert" className="text-sm text-rose-400 sm:col-span-2">{error}</p>}
                <div className="flex flex-col gap-3 sm:col-span-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-zinc-500">{C.note}</p>
                  <button type="submit" disabled={state === "sending"}
                    className="inline-flex h-12 items-center justify-center gap-2 rounded-full bg-white px-8 text-sm font-medium text-black transition hover:bg-zinc-200 disabled:opacity-60">
                    {state === "sending" ? <><Loader2 className="size-4 animate-spin" />{C.sending}</> : <>{C.submit}<ArrowRight className="size-4" /></>}
                  </button>
                </div>
              </motion.form>
            )}
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}
