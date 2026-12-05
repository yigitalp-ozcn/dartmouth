"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, ArrowUp, CalendarDays, Info, Megaphone, MessageSquare, Plus, Search, Sparkles, Square, Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { FindingCard } from "./finding-card";
import { Steps, type Step } from "./steps";
import { useAgentStatus, useAgentSuggestions, useAgentThreads, useFindings, useMetaCampaigns, request } from "@/lib/api";
import { streamSse } from "@/lib/sse";
import { useFilters } from "@/lib/filters";
import { AGENT, PAGES, T, suggestionsFor } from "@/lib/copy";
import { dateShort, money } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Finding } from "@/lib/types";

interface Msg { id: number; role: "user" | "assistant"; text: string; steps: Step[]; findings: Finding[]; running?: boolean; error?: string }

const PAGE_LABELS: Record<string, string> = { overview: "Genel bakış", campaigns: "Kampanyalar", funnel: "Huni", sessions: "Oturumlar", compare: "Karşılaştırma", reports: "Raporlar", heatmap: "Isı haritası", agent: "Ajan" };

let uid = 1;

function normalize(raw: unknown): Msg[] {
  const arr: unknown[] = Array.isArray(raw) ? raw : Array.isArray((raw as { messages?: unknown[] })?.messages) ? (raw as { messages: unknown[] }).messages : [];
  return arr.map((m) => {
    const o = m as Record<string, unknown>;
    const fs = (o.findings ?? (o.finding ? [o.finding] : [])) as Finding[];
    return { id: uid++, role: o.role === "user" ? "user" : "assistant", text: String(o.content ?? o.text ?? ""), steps: [], findings: Array.isArray(fs) ? fs : [] } as Msg;
  });
}

export function AgentView() {
  const f = useFilters();
  const router = useRouter();
  const sp = useSearchParams();
  const qc = useQueryClient();
  const status = useAgentStatus();
  const suggestionNames = useAgentSuggestions(status.data?.mode === "llm");
  const threads = useAgentThreads();
  const pending = useFindings("pending");
  const meta = useMetaCampaigns();
  const currency = meta.data?.currency ?? null;
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [threadId, setThreadId] = useState<string | number | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadingThread, setLoadingThread] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const sentQ = useRef(false);
  const threadRef = useRef<string | number | null>(null);
  useEffect(() => { threadRef.current = threadId; }, [threadId]);

  const page = sp.get("page");
  const adName = f.adId
    ? meta.data?.campaigns.flatMap((c) => c.adsets.flatMap((s) => s.ads)).find((a) => a.id === f.adId)?.name ?? null
    : null;

  const patchLast = (fn: (m: Msg) => Msg) => setMsgs((ms) => ms.map((m, i) => (i === ms.length - 1 ? fn(m) : m)));

  const run = useCallback(async (userText: string | null, path: string, body: unknown, params?: Record<string, string | undefined | null>) => {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true);
    setMsgs((ms) => [...ms, ...(userText ? [{ id: uid++, role: "user", text: userText, steps: [], findings: [] } as Msg] : []), { id: uid++, role: "assistant", text: "", steps: [], findings: [], running: true }]);
    try {
      await streamSse(path, {
        body, params, signal: ac.signal,
        onEvent: (e) => {
          if (e.event === "thread") { setThreadId(e.data.thread_id); }
          else if (e.event === "step") patchLast((m) => ({ ...m, steps: [...m.steps.map((s) => ({ ...s, done: true })), { id: uid++, tool: e.data.tool, label: e.data.label, done: false }] }));
          else if (e.event === "text") patchLast((m) => ({ ...m, text: m.text + e.data.delta }));
          else if (e.event === "finding") patchLast((m) => ({ ...m, findings: [...m.findings, e.data] }));
          else if (e.event === "done") patchLast((m) => ({ ...m, running: false, steps: m.steps.map((s) => ({ ...s, done: true })) }));
        },
      });
      patchLast((m) => ({ ...m, running: false, steps: m.steps.map((s) => ({ ...s, done: true })) }));
    } catch (err) {
      if ((err as Error).name === "AbortError") patchLast((m) => ({ ...m, running: false }));
      else patchLast((m) => ({ ...m, running: false, error: AGENT.unreachable }));
    } finally {
      setBusy(false);
      qc.invalidateQueries({ queryKey: ["threads"] });
      qc.invalidateQueries({ queryKey: ["findings"] });
      qc.invalidateQueries({ queryKey: ["agent-status"] });
    }
  }, [qc]);

  const send = useCallback((text: string) => {
    const t = text.trim();
    if (!t || busy || status.data?.mode === "off") return;
    setInput("");
    run(t, "/api/agent/chat", { site: f.site, thread_id: threadRef.current, message: t, context: { page: page ?? undefined, from: f.from, to: f.to, ad_id: f.adId } });
  }, [busy, run, f.site, f.from, f.to, f.adId, page, status.data?.mode]);

  const investigate = () => {
    if (!f.adId || busy) return;
    run(`${adName ?? AGENT.thisAd} incele`, "/api/agent/investigate", undefined, { site: f.site, ad_id: f.adId });
  };

  // ?q= : auto-send once, then drop it from the URL
  useEffect(() => {
    const q = sp.get("q");
    if (!q || !f.ready || sentQ.current) return;
    sentQ.current = true;
    const next = new URLSearchParams(sp.toString());
    next.delete("q");
    router.replace(`/agent?${next.toString()}`, { scroll: false });
    send(q);
  }, [sp, f.ready, router, send]);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs]);

  const openThread = async (id: string | number) => {
    abort.current?.abort();
    setBusy(false);
    setThreadId(id);
    setLoadingThread(true);
    try { setMsgs(normalize(await request<unknown>(`/api/agent/threads/${id}`))); }
    catch { setMsgs([{ id: uid++, role: "assistant", text: "", steps: [], findings: [], error: AGENT.threadError }]); }
    finally { setLoadingThread(false); }
  };
  const newChat = () => { abort.current?.abort(); setBusy(false); setThreadId(null); setMsgs([]); };

  const names = suggestionNames.data;
  const sug = suggestionsFor("/agent", { ad: names?.ad?.name, page: names?.page, goal: names?.goal });
  const empty = msgs.length === 0 && !loadingThread;
  const st = status.data;
  const off = st?.mode === "off";
  const notReady = !off && st?.ready === false;

  const box = (big: boolean) => (
    <form onSubmit={(e) => { e.preventDefault(); send(input); }}
      className={cn("rounded-2xl border bg-card shadow-sm transition focus-within:border-primary/50 focus-within:ring-3 focus-within:ring-primary/10", big ? "p-3" : "p-2")}>
      <textarea value={input} onChange={(e) => setInput(e.target.value)} rows={big ? 3 : 1} autoFocus={big && !off} disabled={off}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
        placeholder={T.agentPlaceholder} aria-label={T.agentPlaceholder}
        className={cn("w-full resize-none bg-transparent px-2 py-1.5 outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed", big ? "text-base" : "text-sm")} />
      <div className="flex items-center justify-between px-1">
        <span className="text-[11px] text-muted-foreground">{AGENT.sendHint}</span>
        {busy ? (
          <button type="button" onClick={() => abort.current?.abort()} aria-label={AGENT.stop} className="flex size-8 items-center justify-center rounded-lg bg-muted text-foreground"><Square className="size-3.5 fill-current" /></button>
        ) : (
          <button type="submit" disabled={off || !input.trim()} aria-label={T.agentSubmit} className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground transition disabled:opacity-30"><ArrowUp className="size-4" /></button>
        )}
      </div>
    </form>
  );

  const chips = (
    <div className="flex flex-wrap items-center justify-center gap-2">
      <Chip icon={<CalendarDays className="size-3.5" />}>{dateShort(f.from)} – {dateShort(f.to)}</Chip>
      <Chip icon={<Megaphone className="size-3.5" />}>{f.adId ? (adName ?? AGENT.selectedAd) : T.allAds}</Chip>
      {page && <Chip icon={<Layers className="size-3.5" />}>{AGENT.fromPage(PAGE_LABELS[page] ?? page)}</Chip>}
    </div>
  );

  return (
    <>
      <PageHeader title={PAGES["/agent"].title} description={PAGES["/agent"].description}
        actions={<>
          {f.adId && <Button variant="outline" size="sm" disabled={busy || notReady || off} onClick={investigate}><Search />{AGENT.investigateAd}</Button>}
          {st && (st.mode === "llm" ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-2.5 py-1 text-xs font-medium text-muted-foreground">
              <span className="size-1.5 rounded-full bg-emerald-500" />{AGENT.model(st.model)}</span>
          ) : (
            <Tooltip>
              <TooltipTrigger render={<span tabIndex={0} data-testid="agent-off"
                className="inline-flex cursor-help items-center gap-1.5 rounded-full border bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground" />}>
                <span className="size-1.5 rounded-full bg-muted-foreground/60" />{AGENT.off}<Info className="size-3.5" />
              </TooltipTrigger>
              <TooltipContent className="block max-w-sm text-left">{AGENT.offHint}</TooltipContent>
            </Tooltip>
          ))}
        </>} />
      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="space-y-5 lg:sticky lg:top-20 lg:self-start">
          <Button className="w-full" variant="outline" onClick={newChat}><Plus />{AGENT.newChat}</Button>
          <section>
            <h2 className="mb-1.5 px-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{AGENT.threads}</h2>
            {threads.isLoading && <div className="space-y-1.5"><Skeleton className="h-8" /><Skeleton className="h-8" /></div>}
            {threads.data?.length === 0 && <p className="px-1 text-sm text-muted-foreground">{AGENT.noThreads}</p>}
            <ul className="max-h-64 space-y-0.5 overflow-y-auto">
              {threads.data?.map((t) => (
                <li key={t.id}>
                  <button type="button" onClick={() => openThread(t.id)}
                    className={cn("flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition hover:bg-accent", String(t.id) === String(threadId) && "bg-accent font-medium")}>
                    <MessageSquare className="size-3.5 shrink-0 text-muted-foreground" /><span className="truncate">{t.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="mb-1.5 px-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{AGENT.pending}</h2>
            {pending.data?.length === 0 && <p className="px-1 text-sm text-muted-foreground">{AGENT.noPending}</p>}
            <ul className="space-y-1.5">
              {pending.data?.slice(0, 5).map((p) => (
                <li key={p.id}>
                  <Link href={f.href("/campaigns", undefined, { keepAd: false })} className="block rounded-lg border bg-card p-2.5 text-sm shadow-sm transition hover:border-primary/40">
                    <span className="line-clamp-2 font-medium leading-snug">{p.title}</span>
                    <span className="mt-1 block text-xs text-primary tabular-nums">{p.lost_per_day < 1 ? AGENT.lessThan(money(1, currency)) : AGENT.perDay(money(p.lost_per_day, currency))}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </aside>

        <div className="min-w-0">
          {empty ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center gap-5 py-10 text-center">
              <div className="flex size-12 items-center justify-center rounded-2xl bg-primary/10 text-primary"><Sparkles className="size-6" /></div>
              {off ? (
                <div data-testid="agent-off-panel" className="w-full rounded-xl border border-dashed bg-card px-5 py-4 text-left">
                  <h2 className="text-base font-semibold">{AGENT.offTitle}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{AGENT.offBody}</p>
                </div>
              ) : notReady ? (
                <div data-testid="agent-not-ready" className="w-full rounded-xl border border-dashed bg-card px-5 py-4 text-left">
                  <h2 className="text-base font-semibold">{AGENT.notReadyTitle}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{AGENT.notReadyBody}</p>
                  <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
                    <Link href={f.href("/campaigns")} className="inline-flex items-center gap-1 text-primary hover:underline">{AGENT.notReadyCampaigns}<ArrowRight className="size-4" /></Link>
                    <Link href={f.href("/settings", { tab: "meta" })} className="inline-flex items-center gap-1 text-primary hover:underline">{AGENT.notReadyMeta}<ArrowRight className="size-4" /></Link>
                  </div>
                </div>
              ) : (
                <div>
                  <h2 className="text-2xl font-semibold tracking-tight">{PAGES["/agent"].empty.title}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{PAGES["/agent"].empty.body}</p>
                </div>
              )}
              <div className="w-full text-left">{box(true)}</div>
              <div className="flex flex-wrap justify-center gap-2">
                {!off && sug.map((s) => <button key={s} type="button" onClick={() => send(s)} className="rounded-full border bg-card px-3.5 py-1.5 text-sm text-muted-foreground shadow-sm transition hover:border-primary/40 hover:text-foreground">{s}</button>)}
              </div>
              {chips}
            </div>
          ) : (
            <div className="flex min-h-[60vh] flex-col">
              <div className="flex-1 space-y-5 pb-4">
                {loadingThread && <><Skeleton className="h-12" /><Skeleton className="h-32" /></>}
                {msgs.map((m) => m.role === "user" ? (
                  <div key={m.id} className="flex justify-end"><div className="max-w-[80%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm text-primary-foreground">{m.text}</div></div>
                ) : (
                  <div key={m.id} className="flex gap-3">
                    <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary"><Sparkles className="size-3.5" /></div>
                    <div className="min-w-0 flex-1 space-y-3">
                      <Steps steps={m.steps} running={!!m.running} />
                      {m.text && <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.text}{m.running && <span className="ml-0.5 inline-block h-4 w-1.5 translate-y-0.5 animate-pulse bg-primary/60" />}</p>}
                      {m.running && !m.text && m.steps.length === 0 && <div className="flex gap-1 py-2">{[0, 1, 2].map((i) => <span key={i} className="size-1.5 animate-bounce rounded-full bg-muted-foreground/50" style={{ animationDelay: `${i * 120}ms` }} />)}</div>}
                      {m.findings.map((fi) => <FindingCard key={fi.id} finding={fi} currency={currency} />)}
                      {m.error && <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"><AlertTriangle className="size-4" />{m.error}</div>}
                    </div>
                  </div>
                ))}
                <div ref={endRef} />
              </div>
              <div className="sticky bottom-4 space-y-2">{box(false)}<div className="text-center text-[11px] text-muted-foreground">{AGENT.footer}</div></div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function Chip({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return <span className="inline-flex items-center gap-1.5 rounded-full bg-muted px-2.5 py-1 text-xs text-muted-foreground">{icon}{children}</span>;
}
