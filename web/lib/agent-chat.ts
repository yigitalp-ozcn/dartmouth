"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { request } from "@/lib/api";
import { streamSse } from "@/lib/sse";
import { AGENT } from "@/lib/copy";
import type { Finding } from "@/lib/types";
import type { Step } from "@/components/agent/steps";

/** startedAt / endedAt: the thinking time (question sent → first answer text). */
export interface Msg { id: number; role: "user" | "assistant"; text: string; steps: Step[]; findings: Finding[]; running?: boolean; error?: string; startedAt?: number; endedAt?: number }

/** Close every open step at `now` (a step ends when the next one starts or the answer is done). */
const closeSteps = (steps: Step[], now: number) => steps.map((s) => (s.done ? s : { ...s, done: true, end: now }));

/** Screen context sent with a question (api.md, POST /api/agent/chat): filters and a screen description, no numbers. */
export interface AgentContext {
  page?: string;
  from?: string;
  to?: string;
  filters?: { ad_id?: string; device?: string; source?: string; browser?: string; utm_campaign?: string; goal?: number; missing?: string[] };
  view?: Record<string, string | boolean | null | string[]>;
}

let uid = 1;

export function normalize(raw: unknown): Msg[] {
  const arr: unknown[] = Array.isArray(raw) ? raw : Array.isArray((raw as { messages?: unknown[] })?.messages) ? (raw as { messages: unknown[] }).messages : [];
  return arr.map((m) => {
    const o = (m && typeof m === "object" ? m : {}) as Record<string, unknown>;
    const content = o.content && typeof o.content === "object" ? o.content as Record<string, unknown> : o;
    const fs = content.findings ?? (content.finding ? [content.finding] : o.findings ?? (o.finding ? [o.finding] : []));
    const text = typeof o.content === "string" ? o.content : content.text ?? o.text;
    return { id: uid++, role: o.role === "user" ? "user" : "assistant", text: typeof text === "string" ? text : "", steps: [], findings: Array.isArray(fs) ? fs.filter((f) => f && typeof f === "object") : [] } as Msg;
  });
}

/** One agent conversation (threads, streaming, abort). Shared by the full-screen /agent page and the agent sheet. */
export function useAgentChat() {
  const qc = useQueryClient();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [threadId, setThreadId] = useState<string | number | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingThread, setLoadingThread] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const threadRef = useRef<string | number | null>(null);
  useEffect(() => { threadRef.current = threadId; }, [threadId]);

  const patchLast = (fn: (m: Msg) => Msg) => setMsgs((ms) => ms.map((m, i) => (i === ms.length - 1 ? fn(m) : m)));

  const run = useCallback(async (userText: string | null, path: string, body: unknown, params?: Record<string, string | undefined | null>) => {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true);
    setMsgs((ms) => [...ms, ...(userText ? [{ id: uid++, role: "user", text: userText, steps: [], findings: [] } as Msg] : []), { id: uid++, role: "assistant", text: "", steps: [], findings: [], running: true, startedAt: Date.now() }]);
    try {
      await streamSse(path, {
        body, params, signal: ac.signal,
        onEvent: (e) => {
          if (e.event === "thread") { setThreadId(e.data.thread_id); threadRef.current = e.data.thread_id; }
          else if (e.event === "step") {
            const now = Date.now();
            patchLast((m) => ({ ...m, steps: [...closeSteps(m.steps, now), { id: uid++, tool: e.data.tool, label: e.data.label, done: false, at: now }] }));
          }
          else if (e.event === "text") patchLast((m) => ({ ...m, text: m.text + e.data.delta, endedAt: m.endedAt ?? Date.now(), steps: closeSteps(m.steps, Date.now()) }));
          else if (e.event === "finding") patchLast((m) => ({ ...m, findings: [...m.findings, e.data] }));
          else if (e.event === "done") patchLast((m) => ({ ...m, running: false, endedAt: m.endedAt ?? Date.now(), steps: closeSteps(m.steps, Date.now()) }));
        },
      });
      patchLast((m) => ({ ...m, running: false, endedAt: m.endedAt ?? Date.now(), steps: closeSteps(m.steps, Date.now()) }));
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

  const send = useCallback((site: string, text: string, context: AgentContext) => {
    const t = text.trim();
    if (!t) return;
    run(t, "/api/agent/chat", { site, thread_id: threadRef.current, message: t, context });
  }, [run]);

  const investigate = useCallback((site: string, adId: string, label: string, from?: string, to?: string) => {
    run(label, "/api/agent/investigate", undefined, { site, ad_id: adId, from, to });
  }, [run]);

  const openThread = useCallback(async (site: string, id: string | number) => {
    abort.current?.abort();
    setBusy(false);
    setThreadId(id);
    setLoadingThread(true);
    try { setMsgs(normalize(await request<unknown>(`/api/agent/threads/${id}`, { params: { site } }))); }
    catch { setMsgs([{ id: uid++, role: "assistant", text: "", steps: [], findings: [], error: AGENT.threadError }]); }
    finally { setLoadingThread(false); }
  }, []);

  const reset = useCallback(() => { abort.current?.abort(); setBusy(false); setThreadId(null); threadRef.current = null; setMsgs([]); }, []);
  const stop = useCallback(() => abort.current?.abort(), []);

  return { msgs, threadId, busy, loadingThread, send, investigate, openThread, reset, stop };
}
