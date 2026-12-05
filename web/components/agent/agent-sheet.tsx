"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { ArrowUp, Eye, EyeOff, HelpCircle, Maximize2, Plus, Sparkles, Square } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Conversation } from "./conversation";
import { useAgentChat, type AgentContext } from "@/lib/agent-chat";
import { contextLabel, screenContext } from "@/lib/screen-context";
import { useAgentStatus, useGoals, useMetaCampaigns } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { AGENT, T } from "@/lib/copy";
import { cn } from "@/lib/utils";

type View = NonNullable<AgentContext["view"]>;

interface SheetApi {
  /** true only while the agent is on (mode "llm"); every entry point is hidden otherwise */
  enabled: boolean;
  /** open the sheet and send `question` with the current screen as context (+ `view` details) */
  ask: (question: string, view?: View) => void;
  /** open the sheet and start the investigation of an ad */
  investigate: (adId: string, adName: string) => void;
  open: () => void;
}

const Ctx = createContext<SheetApi>({ enabled: false, ask: () => {}, investigate: () => {}, open: () => {} });
export const useAgentSheet = () => useContext(Ctx);

/** Right-hand agent panel available on every page (design.md, "Agent panel and Neden?"). */
export function AgentSheetProvider({ children }: { children: React.ReactNode }) {
  const f = useFilters();
  const pathname = usePathname();
  const sp = useSearchParams();
  const status = useAgentStatus();
  const enabled = status.data?.mode === "llm";
  const chat = useAgentChat();
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<View>({});
  const [withContext, setWithContext] = useState(true);
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const meta = useMetaCampaigns();
  const goals = useGoals();

  const ctx = useMemo(() => screenContext(pathname, sp, view), [pathname, sp, view]);
  const adName = ctx.filters?.ad_id
    ? meta.data?.campaigns.flatMap((c) => c.adsets.flatMap((s) => s.ads)).find((a) => a.id === ctx.filters?.ad_id)?.name ?? null
    : null;
  const goalName = ctx.filters?.goal !== undefined ? goals.data?.find((g) => g.id === ctx.filters?.goal)?.name ?? null : null;
  const label = contextLabel(ctx, f.from, f.to, { ad: adName, goal: goalName });

  const { send: chatSend, reset, investigate: chatInvestigate } = chat;
  const sendWith = useCallback((text: string, context: AgentContext | null) => {
    if (!enabled || !f.site) return;
    // without context: no page, no filters, the default period (agent.md, "Screen context")
    chatSend(f.site, text, context ?? {});
  }, [enabled, f.site, chatSend]);

  const ask = useCallback((question: string, v?: View) => {
    if (!enabled) return;
    const nextView = v ?? {};
    reset();
    setView(nextView);
    setWithContext(true);
    setOpen(true);
    sendWith(question, screenContext(pathname, sp, nextView));
  }, [enabled, reset, sendWith, pathname, sp]);

  const investigate = useCallback((adId: string, name: string) => {
    if (!enabled) return;
    reset();
    setView({});
    setOpen(true);
    chatInvestigate(f.site, adId, `${name} incele`, f.from, f.to);
  }, [enabled, reset, chatInvestigate, f.site, f.from, f.to]);

  const api = useMemo<SheetApi>(() => ({ enabled, ask, investigate, open: () => enabled && setOpen(true) }), [enabled, ask, investigate]);

  const submit = () => {
    const t = input.trim();
    if (!t || chat.busy) return;
    setInput("");
    sendWith(t, withContext ? ctx : null);
  };

  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [chat.msgs]);
  const currency = meta.data?.currency ?? null;
  const thread = chat.threadId;

  return (
    <Ctx.Provider value={api}>
      {children}
      {enabled && (
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetContent side="right" data-testid="agent-sheet" className="w-full gap-0 sm:max-w-md">
            <SheetHeader className="border-b pr-12">
              <SheetTitle className="flex items-center gap-2"><Sparkles className="size-4 text-accent" />{AGENT.sheetTitle}</SheetTitle>
              <SheetDescription>{AGENT.sheetDescription}</SheetDescription>
              <div className="mt-1.5 flex gap-3 text-xs">
                <button type="button" onClick={() => { reset(); setView({}); }} className="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"><Plus className="size-3.5" />{AGENT.newChat}</button>
                <Link href={f.href("/agent", thread ? { thread: String(thread) } : undefined)} onClick={() => setOpen(false)} className="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"><Maximize2 className="size-3.5" />{AGENT.fullScreen}</Link>
              </div>
            </SheetHeader>
            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {chat.msgs.length === 0 && <p className="py-8 text-center text-sm text-muted-foreground">{AGENT.sheetEmpty}</p>}
              <Conversation msgs={chat.msgs} currency={currency} compact />
              <div ref={endRef} />
            </div>
            <div className="space-y-2 border-t p-3">
              <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="flex items-end gap-2 rounded-xl border bg-card p-2 focus-within:border-border-strong">
                <textarea value={input} onChange={(e) => setInput(e.target.value)} rows={1} aria-label={T.agentPlaceholder} placeholder={T.agentPlaceholder}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
                  className="min-h-8 flex-1 resize-none bg-transparent px-1.5 py-1 text-sm outline-none placeholder:text-muted-foreground" />
                {chat.busy
                  ? <button type="button" onClick={chat.stop} aria-label={AGENT.stop} className="flex size-8 items-center justify-center rounded-lg bg-muted"><Square className="size-3.5 fill-current" /></button>
                  : <button type="submit" disabled={!input.trim()} aria-label={T.agentSubmit} className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground disabled:opacity-30"><ArrowUp className="size-4" /></button>}
              </form>
              <button type="button" data-testid="agent-context" aria-pressed={withContext} onClick={() => setWithContext((v) => !v)}
                title={withContext ? AGENT.contextOffHint : AGENT.contextOnHint}
                className={cn("flex w-full items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-xs transition hover:bg-muted",
                  withContext ? "text-muted-foreground" : "text-muted-foreground/70 line-through decoration-muted-foreground/40")}>
                {withContext ? <Eye className="size-3.5 shrink-0 text-accent" /> : <EyeOff className="size-3.5 shrink-0" />}
                <span className="truncate">{withContext ? AGENT.sees(label) : AGENT.noContext}</span>
              </button>
            </div>
          </SheetContent>
        </Sheet>
      )}
    </Ctx.Provider>
  );
}

/** Small "Neden?" button: opens the agent sheet with a prepared question. Hidden while the agent is off. */
export function WhyButton({ question, view, className }: { question: string; view?: View; className?: string }) {
  const s = useAgentSheet();
  if (!s.enabled) return null;
  return (
    <button type="button" data-testid="why" title={question}
      onClick={(e) => { e.preventDefault(); e.stopPropagation(); s.ask(question, view); }}
      className={cn("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-accent-text transition hover:bg-accent-subtle", className)}>
      <HelpCircle className="size-3" />{AGENT.why}
    </button>
  );
}
