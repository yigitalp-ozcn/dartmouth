"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ExternalLink, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { CardSkeleton } from "@/components/states";
import { useLinkCheck, useMetaConnect, useMetaSync } from "@/lib/api";
import { request } from "@/lib/client";
import { useFilters } from "@/lib/filters";
import { dateTime } from "@/lib/format";
import { CopyButton } from "./copy-button";

interface MetaStatus { connected: boolean; has_token: boolean; account_id: string | null; last_sync: string | null }
const errText = (e: unknown) => (e instanceof Error && e.message ? e.message : "Bir hata oluştu. Tekrar dene.");

export function MetaTab() {
  const f = useFilters();
  const st = useQuery({ queryKey: ["meta-status", f.site], queryFn: () => request<MetaStatus>("/api/meta/status", { params: { site: f.site } }), enabled: f.ready });
  const connect = useMetaConnect();
  const sync = useMetaSync();
  const lc = useLinkCheck();
  const [acc, setAcc] = useState("");
  const [token, setToken] = useState("");
  const s = st.data;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    await connect.mutateAsync({ site: f.site, account_id: acc, token });
    setToken(""); st.refetch();
  }

  return (
    <div className="space-y-4">
      <section className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold">Meta bağlantısı</h2>
            <p className="text-sm text-muted-foreground">Reklam, harcama ve gösterim verileri salt okunur (ads_read) olarak çekilir.</p>
          </div>
          {st.isLoading ? null : s?.connected ? (
            <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400"><CheckCircle2 className="size-3.5" />Bağlı{f.siteObj?.is_sample ? " (örnek veri)" : ""}</span>
          ) : <span className="rounded-full bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground">Bağlı değil</span>}
        </div>

        {st.isLoading && <CardSkeleton className="h-16" />}
        {s?.connected && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-muted/40 px-4 py-3 text-sm">
            <div>
              <div>Hesap: <span className="font-mono">{s.account_id}</span></div>
              <div className="text-xs text-muted-foreground">{s.last_sync ? `Son senkronizasyon: ${dateTime(s.last_sync)}` : s.has_token ? "Henüz senkronize edilmedi." : "Örnek veri kullanılıyor; gerçek hesap bağlayınca değişir."}</div>
            </div>
            {s.has_token && <Button variant="outline" size="sm" disabled={sync.isPending} onClick={() => sync.mutate(undefined, { onSuccess: () => st.refetch() })}><RefreshCw className={sync.isPending ? "animate-spin" : ""} />Şimdi senkronize et</Button>}
          </div>
        )}
        {sync.isError && <p className="text-sm text-red-600">{errText(sync.error)}</p>}
        {sync.isSuccess && <p className="text-sm text-emerald-600">Senkronizasyon tamamlandı.</p>}

        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[200px_1fr_auto] sm:items-end">
          <label className="space-y-1.5"><span className="text-xs font-medium text-muted-foreground">Reklam hesabı kimliği</span>
            <Input value={acc} onChange={(e) => setAcc(e.target.value)} placeholder="act_1234567890" className="font-mono" /></label>
          <label className="space-y-1.5"><span className="text-xs font-medium text-muted-foreground">Erişim anahtarı (token)</span>
            <Input type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="EAAB…" autoComplete="off" className="font-mono" /></label>
          <Button type="submit" disabled={!acc.trim() || !token.trim() || connect.isPending}>{connect.isPending ? "Bağlanıyor…" : s?.has_token ? "Yeniden bağla" : "Bağla"}</Button>
        </form>
        {connect.isError && <p className="flex items-start gap-1.5 text-sm text-red-600"><AlertTriangle className="mt-0.5 size-4 shrink-0" />{errText(connect.error)}</p>}
        {connect.isSuccess && <p className="text-sm text-emerald-600">Bağlandı. Reklamlar ve son 30 günün verileri çekildi.</p>}
        <p className="text-xs text-muted-foreground">Anahtarı Meta for Developers &gt; Graph API Explorer üzerinden <code className="rounded bg-muted px-1">ads_read</code> iznini seçerek oluştur. Anahtar yalnızca sunucuda saklanır.</p>
      </section>

      <section className="space-y-4 rounded-xl border bg-card p-5 shadow-sm">
        <div>
          <h2 className="text-base font-semibold">Reklam bağlantısı kontrolü</h2>
          <p className="text-sm text-muted-foreground">Postclick, ziyaretçiyi hangi reklamın getirdiğini bağlantıdaki <code className="rounded bg-muted px-1">ad_id</code> parametresinden anlar. Her reklamın &quot;URL parametreleri&quot; alanında aşağıdaki satır olmalı.</p>
        </div>
        {lc.isLoading && <CardSkeleton className="h-24" />}
        {lc.data && (
          <>
            <div className="space-y-2">
              <pre className="overflow-x-auto whitespace-pre-wrap break-all rounded-lg border bg-muted/50 p-3 font-mono text-xs">{lc.data.url_tags}</pre>
              <CopyButton text={lc.data.url_tags} label="Parametreleri kopyala" />
            </div>
            <ol className="list-decimal space-y-1 pl-5 text-sm text-muted-foreground">
              <li>Meta Reklam Yöneticisi&apos;nde reklamı aç, <b className="text-foreground">Düzenle</b>&apos;ye tıkla.</li>
              <li>Aşağı in: <b className="text-foreground">İzleme &gt; URL parametreleri</b> alanına satırı yapıştır.</li>
              <li><b className="text-foreground">Yayınla</b>&apos;ya tıkla. Yeni tıklamalar reklamla eşleşir.</li>
            </ol>
            <div>
              <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
                {lc.data.missing.length === 0 ? <><CheckCircle2 className="size-4 text-emerald-600" />Tüm reklamlarda ad_id var ({lc.data.ok_count})</> : <><AlertTriangle className="size-4 text-amber-600" />ad_id eksik olan reklamlar ({lc.data.missing.length})</>}
              </h3>
              {lc.data.missing.length > 0 && (
                <div className="divide-y rounded-lg border">
                  {lc.data.missing.map((m) => (
                    <div key={m.ad_id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                      <div className="min-w-0"><div className="truncate font-medium">{m.name}</div><div className="text-xs text-muted-foreground">{m.reason}</div></div>
                      <span className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">{m.status === "PAUSED" ? "Duraklatıldı" : "Aktif"}
                        <a href="https://adsmanager.facebook.com/adsmanager/manage/ads" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">Aç<ExternalLink className="size-3" /></a></span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
