"use client";
import { useState } from "react";
import { AlertTriangle, CheckCircle2, Info, KeyRound, Loader2, RefreshCw, Send } from "lucide-react";
import { AlertBox } from "@/components/alert-box";
import { NATIVE_SELECT } from "@/components/field-classes";
import { StatusBadge, type StatusTone } from "@/components/status-badge";
import { ErrorState, TableSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ApiError, useCapi, useCapiMutations, useMetaPixels } from "@/lib/api";
import { PIXEL } from "@/lib/copy";
import { dateTime, int } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { CapiMapping, CapiOverview } from "@/lib/types";

const S = PIXEL.settings;
const card = "space-y-3 rounded-xl border bg-card p-5";
const STANDARD = ["PageView", "ViewContent", "AddToCart", "InitiateCheckout", "AddPaymentInfo", "Purchase", "Lead", "CompleteRegistration"];
const CUSTOM_RE = /^[A-Za-z][A-Za-z0-9_]{0,49}$/;
export const CAPI_TONE: Record<string, StatusTone> = { sent: "success", preview: "neutral", pending: "warning", failed: "danger", skipped: "neutral" };

function errText(e: unknown) {
  return e instanceof ApiError ? e.message : S.failed;
}

function PixelCard({ data }: { data: CapiOverview }) {
  const pixels = useMetaPixels();
  const m = useCapiMutations();
  return (
    <section className={card} data-testid="pixel-card">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">{S.pixelTitle}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{S.pixelHint}</p>
        </div>
        {!data.is_sample && (
          <Button size="sm" variant="outline" disabled={m.refresh.isPending} onClick={() => m.refresh.mutate()}>
            {m.refresh.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}{S.refresh}
          </Button>
        )}
      </div>
      {m.refresh.isError && <p className="text-sm text-destructive">{errText(m.refresh.error)}</p>}
      {pixels.data && pixels.data.pixels.length === 0 && <p className="text-sm text-muted-foreground">{S.noPixels}</p>}
      <ul className="divide-y rounded-lg border">
        {pixels.data?.pixels.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm">
            <div>
              <div className="font-medium">{p.name ?? p.id} <span className="font-mono text-xs text-muted-foreground">{p.id}</span></div>
              <div className="text-xs text-muted-foreground">{p.last_fired_time ? S.lastFired(dateTime(p.last_fired_time)) : S.neverFired}</div>
            </div>
            {p.is_selected ? <StatusBadge tone="success" icon={<CheckCircle2 />}>{S.selected}</StatusBadge>
              : <Button size="sm" variant="outline" disabled={m.select.isPending} onClick={() => m.select.mutate(p.id)}>{S.select}</Button>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function TokenCard({ data }: { data: CapiOverview }) {
  const m = useCapiMutations();
  const [token, setToken] = useState("");
  const [edited, setCode] = useState<string | null>(null);   // null: show the saved value
  const code = edited ?? data.test_event_code ?? "";
  const test = m.test.data;
  return (
    <section className={card} data-testid="capi-card">
      {!data.is_sample && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold">{S.tokenTitle}</h2>
            {data.token_set ? <StatusBadge tone="success" icon={<KeyRound />}>{S.tokenSet}</StatusBadge>
              : <StatusBadge tone="neutral">{S.tokenMissing}</StatusBadge>}
          </div>
          <p className="text-sm text-muted-foreground">{S.tokenHint}</p>
          <div className="flex flex-wrap gap-2">
            <Input type="password" autoComplete="off" className="max-w-md font-mono" value={token} placeholder={S.tokenPlaceholder}
              onChange={(e) => setToken(e.target.value)} aria-label={S.tokenTitle} />
            <Button size="sm" disabled={token.trim().length < 20 || m.save.isPending}
              onClick={() => m.save.mutate({ token: token.trim() }, { onSuccess: () => setToken("") })}>{S.saveToken}</Button>
            {data.token_set && <Button size="sm" variant="outline" disabled={m.save.isPending} onClick={() => m.save.mutate({ clear_token: true })}>{S.removeToken}</Button>}
          </div>
          {m.save.isError && <p className="text-sm text-destructive">{errText(m.save.error)}</p>}
        </div>
      )}
      <div className="space-y-2">
        <h3 className="text-sm font-semibold">{S.testCodeTitle}</h3>
        <p className="text-sm text-muted-foreground">{S.testCodeHint}</p>
        <div className="flex flex-wrap gap-2">
          <Input className="max-w-48 font-mono" value={code} onChange={(e) => setCode(e.target.value)} aria-label={S.testCodeTitle} placeholder="TEST12345" />
          <Button size="sm" variant="outline" disabled={code === (data.test_event_code ?? "") || m.save.isPending}
            onClick={() => m.save.mutate({ test_event_code: code }, { onSuccess: () => setCode(null) })}>{S.saveCode}</Button>
        </div>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={data.enabled} disabled={m.save.isPending}
          onChange={(e) => m.save.mutate({ enabled: e.target.checked })} data-testid="capi-enabled" />
        <span><span className="font-medium">{S.enabled}</span><span className="block text-muted-foreground">{S.enabledHint}</span></span>
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" disabled={m.test.isPending || (!data.can_send && !data.is_sample)} onClick={() => m.test.mutate()} data-testid="capi-test">
          {m.test.isPending ? <Loader2 className="animate-spin" /> : <Send />}{S.test}
        </Button>
        {test?.sent && <span className="text-sm text-success" data-testid="capi-test-result">{S.testSent(int(test.events_received ?? 0), test.fbtrace_id ?? "—")}</span>}
        {test?.preview && <span className="text-sm text-muted-foreground" data-testid="capi-test-result">{S.testPreview}</span>}
        {test?.error && <span className="text-sm text-destructive" data-testid="capi-test-result">{test.error}</span>}
      </div>
      {test && <PayloadBlock payload={test.payload} />}
    </section>
  );
}

function PayloadBlock({ payload }: { payload: unknown }) {
  return (
    <pre className="max-h-72 overflow-auto rounded-lg border bg-muted/40 p-3 font-mono text-xs leading-relaxed" data-testid="capi-payload">
      {JSON.stringify(payload, null, 2)}
    </pre>
  );
}

type Row = { source: string; meta_event: string | null; send_capi: boolean };

function MappingCard({ data }: { data: CapiOverview }) {
  const m = useCapiMutations();
  const [edits, setEdits] = useState<Record<string, Row>>({});   // local changes over the saved mapping
  const saved = (r: CapiMapping): Row => ({ source: r.source, meta_event: r.meta_event, send_capi: r.send_capi });
  const rowOf = (r: CapiMapping) => edits[r.source] ?? saved(r);
  const dirty = data.mappings.some((r) => edits[r.source] && (edits[r.source].meta_event !== r.meta_event || edits[r.source].send_capi !== r.send_capi));
  const set = (r: CapiMapping, patch: Partial<Row>) => setEdits((o) => ({ ...o, [r.source]: { ...rowOf(r), ...patch } }));
  const pick = (r: CapiMapping, v: string) => {
    if (v === "__custom") {
      const name = window.prompt(S.customPrompt, "")?.trim();
      if (name && CUSTOM_RE.test(name)) set(r, { meta_event: name });
      return;
    }
    set(r, { meta_event: v || null });
  };
  return (
    <section className={card} data-testid="capi-mappings">
      <div>
        <h2 className="text-base font-semibold">{S.mappingTitle}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{S.mappingHint}</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th className="py-2 pr-3 font-medium">{S.cols.source}</th>
              <th className="py-2 pr-3 font-medium">{S.cols.goal}</th>
              <th className="py-2 pr-3 font-medium">{S.cols.metaEvent}</th>
              <th className="py-2 pr-3 font-medium">{S.cols.send}</th>
              <th className="py-2 text-right font-medium">{S.cols.seen}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.mappings.map((r) => {
              const cur = rowOf(r);
              const ev = cur.meta_event ?? "";
              const options = ev && !STANDARD.includes(ev) ? [...STANDARD, ev] : STANDARD;
              return (
                <tr key={r.source} data-testid={`mapping-${r.source}`}>
                  <td className="py-2 pr-3"><div className="font-medium">{r.label}</div><div className="font-mono text-xs text-muted-foreground">{r.source}</div></td>
                  <td className="py-2 pr-3">
                    {r.goal ? (
                      <div className="space-y-1">
                        <div>{r.goal.name}</div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs text-muted-foreground">{r.goal.meta_action_type ?? "—"}</span>
                          {r.conflict && (
                            <Tooltip>
                              <TooltipTrigger render={<StatusBadge tone="warning" icon={<AlertTriangle />} tabIndex={0} className="cursor-help" data-testid="mapping-conflict">{S.conflict}</StatusBadge>} />
                              <TooltipContent className="block max-w-sm text-left">{S.conflictHint(r.expected_action_types.join(", "))}</TooltipContent>
                            </Tooltip>
                          )}
                          {!r.goal.meta_action_type && r.expected_action_types[0] && <span className="text-xs text-muted-foreground">{S.suggest(r.expected_action_types[r.expected_action_types.length - 1])}</span>}
                        </div>
                      </div>
                    ) : <span className="text-muted-foreground">—</span>}
                  </td>
                  <td className="py-2 pr-3">
                    <select className={cn(NATIVE_SELECT, "min-w-40")} value={ev} onChange={(e) => pick(r, e.target.value)} aria-label={`${S.cols.metaEvent}: ${r.label}`}>
                      <option value="">{S.none}</option>
                      {options.map((o) => <option key={o} value={o}>{o}</option>)}
                      <option value="__custom">{S.custom}</option>
                    </select>
                  </td>
                  <td className="py-2 pr-3"><input type="checkbox" checked={cur.send_capi} disabled={!cur.meta_event} onChange={(e) => set(r, { send_capi: e.target.checked })} aria-label={`${S.cols.send}: ${r.label}`} /></td>
                  <td className="py-2 text-right tabular-nums">{r.seen === null ? "—" : int(r.seen)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-3">
        <Button size="sm" disabled={!dirty || m.mappings.isPending} onClick={() => m.mappings.mutate(Object.values(edits), { onSuccess: () => setEdits({}) })}>{S.saveMappings}</Button>
        {m.mappings.isError && <span className="text-sm text-destructive">{errText(m.mappings.error)}</span>}
        {m.mappings.isSuccess && !dirty && <span className="text-sm text-muted-foreground">{S.saved}</span>}
      </div>
    </section>
  );
}

function QualityEventCard({ data }: { data: CapiOverview }) {
  const m = useCapiMutations();
  const [confirm, setConfirm] = useState(false);
  return (
    <section className={card} data-testid="capi-quality">
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={data.quality_event} disabled={m.save.isPending}
          onChange={(e) => (e.target.checked ? setConfirm(true) : m.save.mutate({ quality_event: false }))} data-testid="capi-quality-toggle" />
        <span><span className="font-medium">{S.qualityTitle}</span><span className="block text-muted-foreground">{S.qualityHint}</span></span>
      </label>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{S.qualityConfirmTitle}</DialogTitle>
            <DialogDescription>{S.qualityConfirm}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>{S.cancel}</Button>
            <Button onClick={() => m.save.mutate({ quality_event: true }, { onSettled: () => setConfirm(false) })}>{S.qualityOn}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}

function OutboxCard({ data }: { data: CapiOverview }) {
  return (
    <section className={card} data-testid="capi-outbox">
      <h2 className="text-base font-semibold">{S.outboxTitle}</h2>
      <div className="flex flex-wrap gap-2">
        {(["pending", "sent", "failed", "preview", "skipped"] as const).map((k) => (
          <StatusBadge key={k} tone={CAPI_TONE[k]}>{S.status[k]}: {int(data.outbox[k])}</StatusBadge>
        ))}
      </div>
      {data.recent.length > 0 && (
        <>
          <h3 className="pt-1 text-sm font-semibold">{S.recentTitle}</h3>
          <ul className="space-y-2">
            {data.recent.slice(0, 5).map((r, i) => (
              <li key={i}>
                <details className="rounded-lg border" open={i === 0}>
                  <summary className="flex cursor-pointer flex-wrap items-center gap-2 px-3 py-2 text-sm">
                    <span className="font-medium">{r.event_name}</span>
                    <StatusBadge tone={CAPI_TONE[r.status]}>{S.status[r.status]}</StatusBadge>
                    <span className="text-xs text-muted-foreground">{dateTime(r.event_time)}</span>
                    {r.last_error && <span className="text-xs text-destructive">{S.skipReason[r.last_error] ?? r.last_error}</span>}
                  </summary>
                  <div className="px-3 pb-3"><PayloadBlock payload={r.payload} /></div>
                </details>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export function PixelTab() {
  const q = useCapi();
  if (q.isLoading) return <TableSkeleton />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data;
  if (!data) return null;
  return (
    <div className="space-y-4" data-testid="pixel-tab">
      <AlertBox tone="info" icon={<Info />}><p>{S.scope}</p>{data.is_sample && <p className="mt-1.5 text-xs text-muted-foreground">{S.sample}</p>}</AlertBox>
      <PixelCard data={data} />
      <TokenCard data={data} />
      <MappingCard data={data} />
      <QualityEventCard data={data} />
      <OutboxCard data={data} />
    </div>
  );
}
