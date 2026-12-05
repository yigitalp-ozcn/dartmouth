import { apiUrl } from "./client";
import type { AgentSseEvent } from "./types";

/** POST + parse text/event-stream. Use for /api/agent/chat and /api/agent/investigate. */
export async function streamSse(
  path: string,
  opts: { body?: unknown; params?: Record<string, string | undefined | null>; signal?: AbortSignal; onEvent: (e: AgentSseEvent) => void },
) {
  const res = await fetch(apiUrl(path, opts.params), {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  });
  if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.search(/\r?\n\r?\n/)) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i).replace(/^\r?\n\r?\n/, "");
      let ev = "message";
      const data: string[] = [];
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trim());
      }
      if (!data.length) continue;
      try { opts.onEvent({ event: ev, data: JSON.parse(data.join("\n")) } as AgentSseEvent); } catch {}
    }
  }
}
