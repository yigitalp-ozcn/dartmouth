"use client";
import { AlertBox } from "@/components/alert-box";
import { useState } from "react";
import { Download, EyeOff, Fingerprint, History, Link2, MousePointerClick, ScanText, ShieldCheck, Square, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ApiError, exportVisitor, useDeleteVisitor, usePrivacyLog, useRetentionPreview, useUpdateSite } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { dateTime, int } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ConsentMode, DeletedCounts, Site } from "@/lib/types";
import { NATIVE_SELECT } from "@/components/field-classes";
import { PIXEL, PRIVACY, PRIVACY as P } from "@/lib/copy";

const sel = NATIVE_SELECT;
const card = "space-y-4 rounded-xl border bg-card p-5";

export const CONSENT_LABELS: Record<ConsentMode, string> = PRIVACY.consentLabels;
const MODES: { v: ConsentMode; body: string }[] = (["persistent", "ask_first", "daily"] as ConsentMode[]).map((v) => ({ v, body: PRIVACY.modeBodies[v] }));
const EFFECTS = PRIVACY.effects;

function ConsentCard({ site }: { site: Site }) {
  const update = useUpdateSite();
  const [mode, setMode] = useState<ConsentMode>(site.consent_mode);
  const [confirm, setConfirm] = useState(false);
  const save = () => update.mutate({ id: site.id, consent_mode: mode }, { onSuccess: () => setConfirm(false) });
  return (
    <section className={card} data-testid="consent-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><Fingerprint className="size-4 text-accent" />{P.consentTitle}</h2>
        <p className="text-sm text-muted-foreground">{P.consentBody}</p>
      </div>
      <div role="radiogroup" aria-label={P.consentTitle} className="grid gap-2 sm:grid-cols-3">
        {MODES.map((m) => (
          <button key={m.v} type="button" role="radio" aria-checked={mode === m.v} onClick={() => setMode(m.v)}
            className={cn("rounded-lg border p-3 text-left transition", mode === m.v ? "border-accent bg-accent-subtle" : "hover:bg-muted/50")}>
            <span className="flex items-center justify-between text-sm font-semibold">{CONSENT_LABELS[m.v]}
              {site.consent_mode === m.v && <span className="rounded bg-muted px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground">{P.current}</span>}</span>
            <span className="mt-1 block text-xs text-muted-foreground">{m.body}</span>
          </button>
        ))}
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm" aria-label={P.effectsTable}>
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr><th className="px-3 py-2 font-medium" />{MODES.map((m) => <th key={m.v} className={cn("px-3 py-2 font-medium", mode === m.v && "text-foreground")}>{CONSENT_LABELS[m.v]}</th>)}</tr>
          </thead>
          <tbody>
            {EFFECTS.map(([k, v]) => (
              <tr key={k} className="border-t">
                <td className="px-3 py-2 font-medium">{k}</td>
                {MODES.map((m) => <td key={m.v} className={cn("px-3 py-2 text-muted-foreground", mode === m.v && "bg-accent-subtle text-foreground")}>{v[m.v]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        {P.apiOnConsent} <code className="rounded bg-muted px-1">postclick.consent(true)</code>{P.apiOnWithdraw}{" "}
        <code className="rounded bg-muted px-1">postclick.consent(false)</code>{P.apiShowId}{" "}
        <code className="rounded bg-muted px-1">postclick.visitorId()</code>{P.apiDelay}
        {site.consent_mode_changed_at && P.lastChange(dateTime(site.consent_mode_changed_at))}
      </p>
      <div className="flex items-center gap-3">
        <Button size="sm" disabled={mode === site.consent_mode || update.isPending} onClick={() => setConfirm(true)}>{P.save}</Button>
        {update.isError && <span className="text-sm text-destructive">{P.saveFailed}</span>}
      </div>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{P.confirmTitle(CONSENT_LABELS[mode])}</DialogTitle>
            <DialogDescription>{P.confirmBody}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>{P.cancel}</Button>
            <Button onClick={save} disabled={update.isPending}>{P.changeMode}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}

const deleteLine = (n: { sessions: number; events: number; recordings: number }) =>
  P.deleteLine(int(n.sessions), int(n.events), int(n.recordings));
/** accusative: “120 oturumu, 3.400 olayı ve 40 kaydı” */
const deleteObj = (n: { sessions: number; events: number; recordings: number }) =>
  P.deleteObj(int(n.sessions), int(n.events), int(n.recordings));

function RetentionCard({ site }: { site: Site }) {
  const update = useUpdateSite();
  const [days, setDays] = useState(site.retention_days);
  const [rec, setRec] = useState(site.recording_retention_days);
  const [ok, setOk] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const dirty = days !== site.retention_days || rec !== site.recording_retention_days;
  const shorter = days < site.retention_days || rec < site.recording_retention_days;
  const pv = useRetentionPreview(site.id, days, rec, shorter);
  const deletes = !!pv.data && (pv.data.sessions > 0 || pv.data.recordings > 0);
  const save = () => update.mutate({ id: site.id, retention_days: days, recording_retention_days: rec, confirm_delete: shorter && ok }, {
    onSuccess: (s) => { setOk(false); setDone(s.deleted && (s.deleted.sessions || s.deleted.recordings) ? P.deleted(deleteLine(s.deleted)) : P.saved); },
  });
  const pick = (f: () => void) => { f(); setOk(false); setDone(null); };
  return (
    <section className={card} data-testid="retention-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><History className="size-4 text-accent" />{P.retentionTitle}</h2>
        <p className="text-sm text-muted-foreground">{P.retentionBody}</p>
      </div>
      <div className="flex flex-wrap gap-6">
        <label className="space-y-1.5 text-sm"><span className="block font-medium">{P.sessionsAndEvents}</span>
          <select aria-label={P.sessionRetention} className={sel} value={days} onChange={(e) => pick(() => setDays(Number(e.target.value)))}>
            {[30, 90, 180, 365, 730].map((d) => <option key={d} value={d}>{P.days(d)}</option>)}
          </select>
        </label>
        <label className="space-y-1.5 text-sm"><span className="block font-medium">{P.recordings}</span>
          <select aria-label={P.recordingRetention} className={sel} value={rec} onChange={(e) => pick(() => setRec(Number(e.target.value)))}>
            {[30, 60, 90].map((d) => <option key={d} value={d}>{P.days(d)}</option>)}
          </select>
        </label>
      </div>
      {shorter && (
        <AlertBox data-testid="retention-preview" tone={deletes ? "danger" : "info"} icon={null}><div>
          {pv.isLoading && <span className="text-muted-foreground">{P.computing}</span>}
          {pv.data && !deletes && <span>{P.nothingToDelete}</span>}
          {pv.data && deletes && (
            <>
              <p className="font-medium">{P.willDelete(deleteObj(pv.data))}</p>
              <p className="mt-1 text-muted-foreground">{P.irreversible}</p>
              <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} />{P.understood}</label>
            </>
          )}
        </div></AlertBox>
      )}
      <div className="flex items-center gap-3">
        <Button size="sm" variant={deletes ? "destructive" : "default"} disabled={!dirty || update.isPending || (shorter && (!pv.data || (deletes && !ok)))} onClick={save}>{P.save}</Button>
        {done && <span role="status" className="text-sm text-muted-foreground">{done}</span>}
        {update.isError && <span className="text-sm text-destructive">{P.saveFailed}</span>}
      </div>
    </section>
  );
}

function VisitorCard({ site }: { site: Site }) {
  const del = useDeleteVisitor();
  const log = usePrivacyLog(site.id);
  const [id, setId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const v = id.trim();
  const notFound = (e: unknown) => setMsg(e instanceof ApiError && e.status === 404 ? P.noVisitor : P.failed);
  const download = async () => {
    setMsg(null);
    try {
      const data = await exportVisitor(site.id, v);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      a.download = P.exportFile(v);
      a.click();
      URL.revokeObjectURL(a.href);
      setMsg(P.downloaded);
    } catch (e) { notFound(e); }
  };
  const remove = () => del.mutate({ site: site.id, id: v }, {
    onSuccess: (n: DeletedCounts) => { setConfirm(false); setMsg(P.deleted(deleteLine(n))); setId(""); },
    onError: (e) => { setConfirm(false); notFound(e); },
  });
  return (
    <section className={card} data-testid="visitor-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><Download className="size-4 text-accent" />{P.visitorTitle}</h2>
        <p className="text-sm text-muted-foreground">{P.visitorBodyA} <code className="rounded bg-muted px-1">postclick.visitorId()</code> {P.visitorBodyB}</p>
      </div>
      <form className="flex max-w-xl flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (v) download(); }}>
        <Input value={id} onChange={(e) => { setId(e.target.value); setMsg(null); }} placeholder={P.visitorId} aria-label={P.visitorId} className="max-w-xs font-mono" />
        <Button type="submit" variant="outline" size="sm" disabled={!v}><Download />{P.download}</Button>
        <Button type="button" variant="destructive" size="sm" disabled={!v} onClick={() => { setMsg(null); setConfirm(true); }}><Trash2 />{P.remove}</Button>
      </form>
      {msg && <p role="status" data-testid="visitor-msg" className="text-sm">{msg}</p>}
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{P.deleteTitle}</DialogTitle>
            <DialogDescription>{P.deleteBodyA}<span className="font-mono">{v}</span>{P.deleteBodyB}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>{P.cancel}</Button>
            <Button variant="destructive" onClick={remove} disabled={del.isPending}>{P.deleteForever}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {!!log.data?.length && (
        <div>
          <div className="mb-1.5 text-xs font-medium text-muted-foreground">{P.recentDeletes}</div>
          <ul className="divide-y rounded-lg border text-sm" data-testid="privacy-log">
            {log.data.slice(0, 8).map((r, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 px-3 py-1.5 tabular-nums">
                <span>{r.action === "visitor_delete" ? P.logVisitor : P.logRetention}</span>
                <span className="text-muted-foreground">{deleteLine(r)} · {dateTime(r.at)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

const RULES = [
  { icon: Link2, ...P.rules.url },
  { icon: EyeOff, ...P.rules.inputs },
  { icon: ScanText, ...P.rules.text },
  { icon: Square, ...P.rules.block },
  { icon: MousePointerClick, ...P.rules.clicks },
  { icon: ShieldCheck, ...P.rules.consent },
];
const KEYS = P.keys;

function RulesCard() {
  return (
    <section className={card} data-testid="rules-card">
      <div>
        <h2 className="text-base font-semibold">{P.rulesTitle}</h2>
        <p className="text-sm text-muted-foreground">{P.rulesBody}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {RULES.map((i) => (
          <div key={i.title} className="flex gap-3 rounded-lg border p-3">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground"><i.icon className="size-4" /></span>
            <div><div className="text-sm font-semibold">{i.title}</div><p className="mt-0.5 text-xs text-muted-foreground">{i.body}</p></div>
          </div>
        ))}
      </div>
      <p data-testid="mask-howto" className="text-xs text-muted-foreground">
        {P.maskHowto} <code className="rounded bg-muted px-1">data-pc-mask</code>{P.maskHowtoOr} <code className="rounded bg-muted px-1">class=&quot;pc-block&quot;</code> {P.maskHowtoEnd}
      </p>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm" aria-label={P.keysTable}>
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr>{P.keysHead.map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {KEYS.map((r) => (
              <tr key={r[0]} className="border-t">
                <td className="px-3 py-2 font-mono text-[13px]">{r[0]}</td>
                {r.slice(1).map((c, i) => <td key={i} className="px-3 py-2 text-muted-foreground">{c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">{P.footer}</p>
    </section>
  );
}

export function PrivacyTab() {
  const f = useFilters();
  const site = f.siteObj;
  if (!site) return null;
  return (
    <div className="space-y-4" key={site.id}>
      <ConsentCard site={site} />
      <RetentionCard site={site} />
      <VisitorCard site={site} />
      <RulesCard />
      <section className="space-y-2 rounded-xl border bg-card p-5" data-testid="privacy-meta">
        <h2 className="text-base font-semibold">{PIXEL.privacy.title}</h2>
        <p className="text-sm text-muted-foreground">{PIXEL.privacy.body}</p>
        <p className="text-sm text-muted-foreground">{PIXEL.privacy.consent}</p>
      </section>
    </div>
  );
}
