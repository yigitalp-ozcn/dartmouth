"use client";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { AlertTriangle, CheckCircle2, Info, Link2, Loader2, RefreshCw, Unplug } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { CardSkeleton, ErrorState } from "@/components/states";
import { metaConnectUrl, useMetaAccounts, useMetaMutations, useMetaStatus, useSites } from "@/lib/api";
import { META } from "@/lib/copy";
import { dateTime } from "@/lib/format";
import { AlertBox, type AlertTone } from "@/components/alert-box";

const NOTICE_TONE: Record<"warn" | "ok" | "info", AlertTone> = { warn: "warning", ok: "success", info: "info" };

function Notice({ tone, children }: { tone: "warn" | "ok" | "info"; children: React.ReactNode }) {
  const Icon = tone === "ok" ? CheckCircle2 : tone === "info" ? Info : AlertTriangle;
  return <AlertBox tone={NOTICE_TONE[tone]} icon={<Icon />} role={tone === "warn" ? "alert" : "status"}>{children}</AlertBox>;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="flex items-baseline justify-between gap-4 py-1.5 text-sm"><dt className="text-muted-foreground">{label}</dt><dd className="text-right font-medium">{children}</dd></div>;
}

/** Connect / account / sync / disconnect. `ret` decides where OAuth returns. */
export function MetaConnectionCard({ siteId, ret = "settings" }: { siteId: string; ret?: "settings" | "setup" }) {
  const sp = useSearchParams();
  const status = useMetaStatus(siteId);
  const s = status.data;
  const sites = useSites();
  const isSample = siteId === "demo" || !!sites.data?.find((site) => site.id === siteId)?.is_sample || s?.source === "sample";
  const accounts = useMetaAccounts(siteId, !!s?.connected && !isSample && !s?.account);
  const m = useMetaMutations(siteId);
  const [confirm, setConfirm] = useState(false);
  const [sampleNotice, setSampleNotice] = useState(false);
  const [popupResult, setPopupResult] = useState<{ status: "connected" | "error"; code?: string } | null>(null);
  const urlError = popupResult ? (popupResult.status === "error" ? popupResult.code ?? "exchange" : null) : sp.get("meta_error");
  const justConnected = popupResult ? popupResult.status === "connected" : sp.get("meta") === "connected";
  const qc = useQueryClient();
  const popup = useRef<Window | null>(null);

  // the popup's /meta/done page posts {type: "pc-meta", status, code} to this window, then closes itself
  useEffect(() => {
    const refresh = () => ["meta-status", "meta-accounts", "meta-link-check", "setup"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== window.location.origin || e.data?.type !== "pc-meta") return;
      setPopupResult({ status: e.data.status === "connected" ? "connected" : "error", code: e.data.code });
      refresh();
    };
    window.addEventListener("message", onMessage);
    const closed = setInterval(() => {  // closed without finishing: just refresh the status
      if (popup.current?.closed) { popup.current = null; refresh(); }
    }, 800);
    return () => { window.removeEventListener("message", onMessage); clearInterval(closed); };
  }, [qc]);

  const connect = () => {
    const w = 600, h = 720;
    const left = window.screenX + Math.max(0, (window.outerWidth - w) / 2);
    const top = window.screenY + Math.max(0, (window.outerHeight - h) / 2);
    const win = window.open(metaConnectUrl(siteId, "popup"), "pc-meta", `popup=yes,width=${w},height=${h},left=${left},top=${top}`);
    if (!win) { window.location.assign(metaConnectUrl(siteId, ret)); return; }  // popup blocked: full-page flow
    setPopupResult(null);
    popup.current = win;
    win.focus();
  };

  if (status.isLoading || sites.isLoading) return <CardSkeleton className="h-48" />;
  if (status.isError) return <ErrorState error={status.error} onRetry={() => status.refetch()} />;
  const running = s!.sync_running || m.sync.isPending;

  return (
    <section className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold">{META.title}
            {isSample && <Badge variant="secondary">{META.sample}</Badge>}
            {s!.using_dev_token && <Badge variant="outline">{META.devToken}</Badge>}
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">{META.readOnly}</p>
        </div>
        {!s!.connected && (
          isSample ? <Button onClick={() => setSampleNotice(true)}><Link2 />{META.connect}</Button>
            : <a href={metaConnectUrl(siteId, ret)} onClick={(e) => { e.preventDefault(); connect(); }} className={buttonVariants()}><Link2 />{META.connect}</a>
        )}
      </div>

      {urlError && <Notice tone="warn">{META.errors[urlError] ?? META.errors.exchange}</Notice>}
      {justConnected && s!.connected && !urlError && <Notice tone="ok">{META.connectedToast}</Notice>}
      {isSample && <Notice tone="info">{META.sampleBody}</Notice>}
      {sampleNotice && <Notice tone="info">Bu örnek sitedir, gerçek hesabını kendi sitende bağla.</Notice>}
      {s!.token_warning && <Notice tone="warn">{s!.token_warning}</Notice>}
      {s!.last_error && <Notice tone="warn"><b className="font-medium">{META.lastError}:</b> {s!.last_error}</Notice>}
      {m.sync.isError && <Notice tone="warn">{META.syncError} {(m.sync.error as Error).message}</Notice>}
      {m.sync.data?.skipped === "sample" && <Notice tone="info">{META.syncSample}</Notice>}

      {s!.connected && !s!.account && !isSample && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium">{META.chooseAccount}</h3>
          <p className="text-xs text-muted-foreground">{META.chooseAccountHint}</p>
          {accounts.isLoading && <CardSkeleton className="h-16" />}
          {accounts.isError && <Notice tone="warn">{META.accountsError} {(accounts.error as Error).message}</Notice>}
          {accounts.data?.length === 0 && <p className="text-sm text-muted-foreground">{META.noAccounts}</p>}
          <ul className="space-y-1.5">
            {accounts.data?.map((a) => (
              <li key={a.id}>
                <button type="button" disabled={m.select.isPending} onClick={() => m.select.mutate(a.id)}
                  className="flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-left text-sm transition hover:border-border-strong disabled:opacity-60">
                  <span><b className="font-medium">{a.name ?? a.id}</b><span className="ml-2 font-mono text-xs text-muted-foreground">{a.id}</span></span>
                  <span className="text-xs text-muted-foreground">{a.currency} · {a.timezone_name}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {s!.connected && s!.account && (
        <dl className="divide-y rounded-lg border px-3">
          <Row label={META.connectedTo}>{s!.account.name ?? s!.account.id} <span className="ml-1 font-mono text-xs font-normal text-muted-foreground">{s!.account.id}</span></Row>
          <Row label={META.currency}>{s!.account.currency ?? "—"}</Row>
          <Row label={META.timezone}>{s!.account.timezone_name ?? "—"}</Row>
          <Row label={META.lastSync}>{running ? <span className="inline-flex items-center gap-1"><Loader2 className="size-3.5 animate-spin" />{META.syncing}</span> : s!.last_sync_at ? dateTime(s!.last_sync_at) : META.never}</Row>
          {!isSample && <Row label={META.tokenExpiry}>{s!.token_expires_at ? dateTime(s!.token_expires_at) : META.noExpiry}</Row>}
        </dl>
      )}

      {s!.connected && (
        <div className="flex flex-wrap gap-2">
          {s!.account && (
            <Button variant="outline" size="sm" disabled={running} onClick={() => (isSample ? setSampleNotice(true) : m.sync.mutate())}>
              {running ? <Loader2 className="animate-spin" /> : <RefreshCw />}{running ? META.syncing : META.syncNow}
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={() => isSample ? setSampleNotice(true) : setConfirm(true)}><Unplug />{META.disconnect}</Button>
        </div>
      )}

      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{META.disconnectTitle}</DialogTitle>
            <DialogDescription>{META.disconnectBody}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>{META.cancel}</Button>
            <Button variant="destructive" disabled={m.disconnect.isPending}
              onClick={() => m.disconnect.mutate(undefined, { onSuccess: () => setConfirm(false) })}>{META.disconnect}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
