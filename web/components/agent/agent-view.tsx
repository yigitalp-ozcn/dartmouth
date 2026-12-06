"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, ArrowUp, CalendarDays, Info, Megaphone, MessageSquare, Plus, Search, Sparkles, Square, Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Conversation } from "./conversation";
import { useAgentStatus, useAgentSuggestions, useAgentThreads, useFindings, useMetaCampaigns } from "@/lib/api";
import { useAgentChat } from "@/lib/agent-chat";
import { screenContext, PAGE_LABELS } from "@/lib/screen-context";
import { useFilters } from "@/lib/filters";
import { AGENT, PAGES, T } from "@/lib/copy";
import { dateShort, money } from "@/lib/format";
import { cn } from "@/lib/utils";

export function AgentView() {
  const f = useFilters();
  const router = useRouter();
  const sp = useSearchParams();
  const status = useAgentStatus();
  const suggestionNames = useAgentSuggestions(status.data?.mode === "llm", "agent");
  const threads = useAgentThreads();
  const pending = useFindings("pending");
  const meta = useMetaCampaigns();
  const currency = meta.data?.currency ?? null;
  const chat = useAgentChat();
  const { msgs, threadId, busy, loadingThread } = chat;
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const sentQ = useRef(false);

  const page = sp.get("page");
  const adName = f.adId
    ? meta.data?.campaigns.flatMap((c) => c.adsets.flatMap((s) => s.ads)).find((a) => a.id === f.adId)?.name ?? null
    : null;

  const chatSend = chat.send;
  const send = useCallback((text: string) => {
    const t = text.trim();
    if (!t || busy || status.data?.mode === "off") return;
    setInput("");
    const ctx = screenContext(page ? (page === "overview" ? "/" : `/${page}`) : "/agent", sp);
    chatSend(f.site, t, { ...ctx, page: page ?? "agent" });
  }, [busy, chatSend, f.site, page, sp, status.data?.mode]);

  const investigate = () => {
    if (!f.adId || busy) return;
    chat.investigate(f.site, f.adId, `${adName ?? AGENT.thisAd} incele`, f.from, f.to);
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

  // ?thread= : open a thread started in the agent sheet
  const openedThread = useRef(false);
  const openThread = chat.openThread;
  useEffect(() => {
    const t = sp.get("thread");
    if (!t || !f.ready || openedThread.current) return;
    openedThread.current = true;
    openThread(f.site, t);
  }, [sp, f.ready, f.site, openThread]);
  const newChat = chat.reset;

  const sug = suggestionNames.data?.questions ?? [];
  const empty = msgs.length === 0 && !loadingThread;
  const st = status.data;
  const off = st?.mode === "off";
  const notReady = !off && st?.ready === false;

  const box = (big: boolean) => (
    <form onSubmit={(e) => { e.preventDefault(); send(input); }}
      className={cn("rounded-2xl border bg-card transition focus-within:border-border-strong focus-within:ring-0", big ? "p-3" : "p-2")}>
      <textarea value={input} onChange={(e) => setInput(e.target.value)} rows={big ? 3 : 1} autoFocus={big && !off} disabled={off}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
        placeholder={T.agentPlaceholder} aria-label={T.agentPlaceholder}
        className={cn("w-full resize-none bg-transparent px-2 py-1.5 outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed", big ? "text-base" : "text-sm")} />
      <div className="flex items-center justify-between px-1">
        <span className="text-[11px] text-muted-foreground">{AGENT.sendHint}</span>
        {busy ? (
          <button type="button" onClick={chat.stop} aria-label={AGENT.stop} className="flex size-8 items-center justify-center rounded-lg bg-muted text-foreground"><Square className="size-3.5 fill-current" /></button>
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
              <span className="size-1.5 rounded-full bg-success" />{AGENT.model(st.model)}</span>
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
                  <button type="button" onClick={() => openThread(f.site, t.id)}
                    className={cn("flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition hover:bg-muted", String(t.id) === String(threadId) && "bg-muted font-medium")}>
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
                  <Link href={f.href("/campaigns", undefined, { keepAd: false })} className="block rounded-lg border bg-card p-2.5 text-sm transition hover:border-border-strong">
                    <span className="line-clamp-2 font-medium leading-snug">{p.title}</span>
                    <span className="mt-1 block text-xs text-accent-text tabular-nums">{p.lost_per_day < 1 ? AGENT.lessThan(money(1, currency)) : AGENT.perDay(money(p.lost_per_day, currency))}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </aside>

        <div className="min-w-0">
          {empty ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center gap-5 py-10 text-center">
              <div className="flex size-12 items-center justify-center rounded-2xl bg-accent-subtle text-accent-text"><Sparkles className="size-6" /></div>
              {off ? (
                <div data-testid="agent-off-panel" className="w-full rounded-xl border border-dashed bg-card px-5 py-4 text-left">
                  <h2 className="text-base font-semibold">{AGENT.offTitle}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{AGENT.offBody}</p>
                </div>
              ) : (
                <div>
                  <h2 className="text-2xl font-semibold tracking-tight">{PAGES["/agent"].empty.title}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{PAGES["/agent"].empty.body}</p>
                </div>
              )}
              {!off && notReady && (
                // ad-loss readiness is a note, not a gate: the analyst answers traffic, site and measurement questions anyway
                <div data-testid="agent-not-ready" className="w-full rounded-xl border border-dashed bg-card px-4 py-3 text-left">
                  <h3 className="text-sm font-medium">{(st?.reason_code && AGENT.reasons[st.reason_code]?.title) || AGENT.notReadyTitle}</h3>
                  <p className="mt-0.5 text-xs text-muted-foreground">{AGENT.notReadyBody}</p>
                  <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs font-medium">
                    <Link href={f.href("/campaigns")} className="inline-flex items-center gap-1 text-accent-text hover:underline">{AGENT.notReadyCampaigns}<ArrowRight className="size-3.5" /></Link>
                    <Link href={f.href("/settings", { tab: "meta" })} className="inline-flex items-center gap-1 text-accent-text hover:underline">{AGENT.notReadyMeta}<ArrowRight className="size-3.5" /></Link>
                  </div>
                </div>
              )}
              <div className="w-full text-left">{box(true)}</div>
              <div className="flex flex-wrap justify-center gap-2">
                {!off && sug.map((s) => <button key={s} type="button" onClick={() => send(s)} className="rounded-full border bg-card px-3.5 py-1.5 text-sm text-muted-foreground transition hover:border-border-strong hover:text-foreground">{s}</button>)}
              </div>
              {chips}
            </div>
          ) : (
            <div className="flex min-h-[60vh] flex-col">
              <div className="flex-1 space-y-5 pb-4">
                <Conversation msgs={msgs} loading={loadingThread} currency={currency} />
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
