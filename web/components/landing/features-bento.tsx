"use client";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { Bug, Code2, Filter, Megaphone, Scale, ShoppingBag, Tag, Target, TriangleAlert, Wallet, Globe, Link2, type LucideIcon } from "lucide-react";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const F = LANDING.features;
const CARD = "relative overflow-hidden rounded-3xl border border-zinc-700 bg-gradient-to-br from-zinc-900 to-zinc-800 p-6 text-white";

function useTick(n: number, ms: number) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setI((v) => (v + 1) % n), ms);
    return () => clearInterval(id);
  }, [n, ms]);
  return i;
}

function CardHead({ icon: Icon, title, body }: { icon: LucideIcon; title: string; body: string }) {
  return (
    <div className="relative">
      <span className="flex size-9 items-center justify-center rounded-xl bg-brand/15 text-brand-soft"><Icon className="size-[18px]" /></span>
      <h3 className="mt-4 text-lg font-semibold">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm leading-relaxed text-zinc-400">{body}</p>
    </div>
  );
}

/** Funnel as a node flow: the active step glows, the connector fills, the bar shows who is left. */
function FunnelFlow() {
  const steps = F.funnel.steps;
  const active = useTick(steps.length + 1, 1100);
  const max = 1240;
  return (
    <div className="relative mt-8 overflow-x-auto rounded-2xl border border-zinc-700/60 bg-[#18181b] p-5 [background-image:radial-gradient(#3f3f46_1px,transparent_1px)] [background-size:16px_16px]">
      <div className="flex min-w-[520px] items-center">
        {steps.map((s, i) => {
          const on = i < active;
          const cur = i === active - 1;
          const n = Number(F.funnel.values[i].replace(".", ""));
          return (
            <div key={s} className="flex flex-1 items-center last:flex-none">
              <div className="flex flex-col items-center gap-2">
                <motion.div animate={{ scale: cur ? 1.08 : 1 }}
                  className={cn("rounded-xl border px-3 py-2 text-center transition-colors duration-300",
                    on ? "border-brand/60 bg-gradient-to-r from-brand to-brand-soft text-white" : "border-zinc-700 bg-zinc-800 text-zinc-400",
                    cur && "shadow-[0_0_24px_rgba(255,74,0,0.55)]")}>
                  <p className="text-[11px] font-medium whitespace-nowrap">{s}</p>
                  <p className="font-mono text-sm font-semibold tabular-nums">{F.funnel.values[i]}</p>
                </motion.div>
                <div className="h-1 w-14 overflow-hidden rounded-full bg-zinc-800">
                  <motion.div className="h-full rounded-full bg-brand-soft" animate={{ width: on ? `${(n / max) * 100}%` : "0%" }} transition={{ duration: 0.5 }} />
                </div>
              </div>
              {i < steps.length - 1 && (
                <div className="relative mx-1 mb-5 h-px flex-1 bg-zinc-700">
                  <motion.div className="absolute inset-y-0 left-0 bg-brand" animate={{ width: i < active - 1 ? "100%" : "0%" }} transition={{ duration: 0.4 }} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ErrorList() {
  const hot = useTick(F.errors.rows.length, 1600);
  return (
    <div className="relative mt-6 space-y-2">
      {F.errors.rows.map((r, i) => (
        <div key={r.label} className={cn("flex items-center gap-3 rounded-xl border px-3 py-2.5 transition-colors duration-300",
          i === hot ? "border-rose-500/40 bg-rose-500/10" : "border-zinc-700/60 bg-zinc-800/60")}>
          <span className="relative flex size-2 shrink-0">
            {i === hot && <span className="absolute inline-flex size-full animate-ping rounded-full bg-rose-500 opacity-70" />}
            <span className={cn("relative inline-flex size-2 rounded-full", i === hot ? "bg-rose-500" : "bg-zinc-500")} />
          </span>
          <span className="min-w-0 flex-1 truncate font-mono text-xs text-zinc-300">{r.label}</span>
          <span className="shrink-0 text-[11px] text-zinc-500">{r.meta}</span>
        </div>
      ))}
    </div>
  );
}

const INSTALL_ICONS: LucideIcon[] = [Code2, Tag, ShoppingBag, Globe, Megaphone, Link2];

function InstallGrid() {
  const hot = useTick(F.install.items.length, 900);
  return (
    <div className="relative mt-6 grid grid-cols-3 gap-2">
      {F.install.items.map((it, i) => {
        const Icon = INSTALL_ICONS[i];
        return (
          <div key={it} className={cn("flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-center transition-all duration-300",
            i === hot ? "border-brand/50 bg-brand/10 text-white" : "border-zinc-700/60 bg-zinc-800/60 text-zinc-400")}>
            <Icon className={cn("size-4", i === hot && "text-brand-soft")} />
            <span className="text-[11px] leading-tight font-medium">{it}</span>
          </div>
        );
      })}
    </div>
  );
}

function LossTable() {
  const L = F.loss;
  const [seen, setSeen] = useState(false);
  return (
    <motion.div onViewportEnter={() => setSeen(true)} viewport={{ once: true }} className="relative mt-6 overflow-hidden rounded-2xl border border-zinc-700/60">
      <div className="grid grid-cols-[1.6fr_1fr_0.8fr_1.4fr] gap-3 bg-zinc-800/80 px-4 py-2.5 text-[11px] font-medium tracking-wide text-zinc-500 uppercase">
        {L.head.map((h) => <span key={h}>{h}</span>)}
      </div>
      {L.rows.map((r, i) => (
        <div key={r.name} className="grid grid-cols-[1.6fr_1fr_0.8fr_1.4fr] items-center gap-3 border-t border-zinc-700/60 px-4 py-3 text-sm">
          <span className="truncate text-zinc-200">{r.name}</span>
          <span className="font-mono text-zinc-400 tabular-nums">{r.spend}</span>
          <span className="font-mono text-zinc-400 tabular-nums">{r.conv}</span>
          <span className="flex items-center gap-2">
            <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-800">
              <motion.span className="block h-full rounded-full bg-rose-500" initial={{ width: 0 }} animate={{ width: seen ? `${r.w * 100}%` : 0 }} transition={{ duration: 0.9, delay: 0.2 + i * 0.15 }} />
            </span>
            <span className={cn("w-16 text-right font-mono text-xs tabular-nums", r.w > 0.1 ? "text-rose-300" : "text-zinc-500")}>{r.loss}</span>
          </span>
        </div>
      ))}
      <div className="absolute top-1.5 right-3 rounded-full border border-brand/40 bg-brand/15 px-2.5 py-0.5 text-[11px] font-medium text-brand-soft">{L.tag}</div>
    </motion.div>
  );
}

const AUDIENCE_TONE: Record<string, { bar: string; tag: string }> = {
  ad: { bar: "bg-rose-500", tag: "border-rose-500/40 bg-rose-500/10 text-rose-300" },
  site: { bar: "bg-amber-400", tag: "border-amber-400/40 bg-amber-400/10 text-amber-200" },
  ok: { bar: "bg-emerald-400", tag: "border-emerald-400/40 bg-emerald-400/10 text-emerald-300" },
};

/** Per-ad visitor quality share: low quality points at targeting, good quality with no sales points at the site. */
function AudienceQuality() {
  const A = F.audience;
  const [seen, setSeen] = useState(false);
  return (
    <motion.div onViewportEnter={() => setSeen(true)} viewport={{ once: true }} className="relative mt-6 space-y-3">
      {A.rows.map((r, i) => {
        const t = AUDIENCE_TONE[r.tone];
        return (
          <div key={r.name} className="rounded-xl border border-zinc-700/60 bg-zinc-800/60 px-3 py-2.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate text-zinc-200">{r.name}</span>
              <span className={cn("shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium", t.tag)}>{r.tag}</span>
            </div>
            <div className="mt-2 flex items-center gap-2">
              <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-900">
                <motion.span className={cn("block h-full rounded-full", t.bar)} initial={{ width: 0 }} animate={{ width: seen ? `${r.share * 100}%` : 0 }} transition={{ duration: 0.9, delay: 0.2 + i * 0.15 }} />
              </span>
              <span className="w-9 text-right font-mono text-[11px] text-zinc-400 tabular-nums">%{Math.round(r.share * 100)}</span>
            </div>
          </div>
        );
      })}
      <p className="text-[11px] text-zinc-500">{A.head[1]} · {A.note}</p>
    </motion.div>
  );
}

/** Our count vs. Pixel vs. CAPI vs. Meta's report, with the double-count warning. */
function PixelAudit() {
  const A = F.audit;
  return (
    <div className="relative mt-6">
      <div className="grid grid-cols-2 gap-2">
        {A.rows.map((r, i) => (
          <div key={r.label} className={cn("rounded-xl border px-3 py-2.5", i === 0 ? "border-emerald-400/40 bg-emerald-400/10" : "border-zinc-700/60 bg-zinc-800/60")}>
            <p className="text-[11px] text-zinc-400">{r.label}</p>
            <p className={cn("mt-0.5 font-mono text-lg font-semibold tabular-nums", i === 0 ? "text-emerald-300" : "text-zinc-200")}>{r.value}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 flex items-start gap-2 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-[12px] text-amber-200">
        <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />{A.warn}
      </p>
    </div>
  );
}

export function FeaturesBento() {
  const cards = [
    { cls: "lg:col-span-2", icon: Wallet, title: F.loss.title, body: F.loss.body, el: <LossTable /> },
    { cls: "", icon: Scale, title: F.audit.title, body: F.audit.body, el: <PixelAudit /> },
    { cls: "", icon: Target, title: F.audience.title, body: F.audience.body, el: <AudienceQuality /> },
    { cls: "lg:col-span-2", icon: Filter, title: F.funnel.title, body: F.funnel.body, el: <FunnelFlow /> },
    { cls: "lg:col-span-2", icon: Bug, title: F.errors.title, body: F.errors.body, el: <ErrorList /> },
    { cls: "", icon: Code2, title: F.install.title, body: F.install.body, el: <InstallGrid /> },
  ];
  return (
    <section id="ozellikler" className="scroll-mt-24 bg-white py-24">
      <div className="container mx-auto px-4 md:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-4xl font-bold tracking-tight text-zinc-900 md:text-5xl">{F.title}</h2>
          <p className="mt-4 text-lg text-zinc-600">{F.sub}</p>
        </div>
        <div className="mx-auto mt-14 grid max-w-6xl gap-4 md:grid-cols-2 lg:grid-cols-3">
          {cards.map((c, i) => (
            <motion.div key={c.title} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }}
              transition={{ duration: 0.5, delay: (i % 2) * 0.1 }} className={cn(CARD, c.cls)}>
              <div aria-hidden className="pointer-events-none absolute -top-20 -right-20 h-48 w-48 rounded-full bg-brand/10 blur-[80px]" />
              <CardHead icon={c.icon} title={c.title} body={c.body} />
              {c.el}
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}
