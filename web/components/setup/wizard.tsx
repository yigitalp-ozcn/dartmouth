"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, Copy, ExternalLink, Loader2, Sparkles } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { API_URL, request, useCreateSite, useMetaConnect, useSites } from "@/lib/api";
import { BRAND } from "@/lib/copy";
import { cn } from "@/lib/utils";
import type { LinkCheck, SetupInfo } from "@/lib/types";

const STEPS = ["Takip kodu", "Meta hesabı", "Reklam bağlantısı"];

function CopyButton({ text, label = "Kopyala" }: { text: string; label?: string }) {
  const [ok, setOk] = useState(false);
  return (
    <Button size="sm" variant="outline" onClick={() => { navigator.clipboard?.writeText(text); setOk(true); setTimeout(() => setOk(false), 1800); }}>
      {ok ? <Check className="text-emerald-600" /> : <Copy />}{ok ? "Kopyalandı" : label}
    </Button>
  );
}

function Code({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border bg-muted/50 p-2">
      <pre className="min-w-0 flex-1 overflow-x-auto whitespace-pre-wrap break-all px-1 py-1 font-mono text-xs leading-relaxed">{text}</pre>
      <CopyButton text={text} />
    </div>
  );
}

function Progress({ step }: { step: number }) {
  return (
    <ol className="mx-auto flex w-full max-w-xl items-center">
      {STEPS.map((s, i) => (
        <li key={s} className={cn("flex items-center", i < STEPS.length - 1 && "flex-1")}>
          <div className="flex items-center gap-2">
            <span className={cn("flex size-7 items-center justify-center rounded-full border text-xs font-semibold tabular-nums transition",
              i < step ? "border-primary bg-primary text-primary-foreground" : i === step ? "border-primary text-primary ring-4 ring-primary/15" : "text-muted-foreground")}>
              {i < step ? <Check className="size-3.5" /> : i + 1}
            </span>
            <span className={cn("hidden text-sm sm:inline", i === step ? "font-medium" : "text-muted-foreground")}>{s}</span>
          </div>
          {i < STEPS.length - 1 && <div className={cn("mx-3 h-px flex-1", i < step ? "bg-primary" : "bg-border")} />}
        </li>
      ))}
    </ol>
  );
}

export function SetupWizard() {
  const sp = useSearchParams();
  const sites = useSites();
  const [step, setStep] = useState(0);
  const [siteId, setSiteId] = useState<string>(sp.get("site") ?? "");
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const create = useCreateSite();

  const real = (sites.data ?? []).filter((s) => !s.is_sample);
  const setup = useQuery({
    queryKey: ["setup-wizard", siteId],
    queryFn: () => request<SetupInfo>(`/api/sites/${siteId}/setup`),
    enabled: !!siteId && step === 0,
    refetchInterval: (q) => (q.state.data?.first_event_at ? false : 2000),
  });
  const got = !!setup.data?.first_event_at;
  const site = sites.data?.find((s) => s.id === siteId);

  useEffect(() => { if (sp.get("site") && !siteId) setSiteId(sp.get("site")!); }, [sp, siteId]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !domain.trim()) return;
    const s = await create.mutateAsync({ name: name.trim(), domain: domain.trim() });
    setSiteId(s.id);
  };

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-background">
      <header className="mx-auto flex max-w-3xl items-center justify-between px-6 pt-6">
        <Link href="/" className="flex items-center gap-2 text-sm font-semibold">
          <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground"><Sparkles className="size-4" /></span>{BRAND}
        </Link>
        <Link href={siteId ? `/?site=${siteId}` : "/"} className="text-sm text-muted-foreground hover:text-foreground">Panele dön</Link>
      </header>
      <main className="mx-auto max-w-3xl space-y-8 px-6 py-10">
        <Progress step={step} />
        <div className="mx-auto max-w-xl rounded-2xl border bg-card p-7 shadow-sm">
          {step === 0 && (
            <div className="space-y-5">
              <div>
                <h1 className="text-xl font-semibold tracking-tight">Takip kodunu kur</h1>
                <p className="mt-1 text-sm text-muted-foreground">Reklamdan gelen ziyaretçileri sitende izlemek için tek satırlık kodu ekle.</p>
              </div>

              {!siteId && (
                <>
                  {real.length > 0 && (
                    <div className="inline-flex rounded-lg bg-muted p-0.5 text-sm">
                      {(["new", "existing"] as const).map((m) => (
                        <button key={m} type="button" onClick={() => setMode(m)} className={cn("rounded-md px-3 py-1 transition", mode === m ? "bg-card font-medium shadow-sm" : "text-muted-foreground")}>{m === "new" ? "Yeni site" : "Mevcut site"}</button>
                      ))}
                    </div>
                  )}
                  {mode === "new" || real.length === 0 ? (
                    <form onSubmit={submit} className="space-y-3">
                      <label className="block text-sm font-medium">Site adı<Input className="mt-1.5 h-9" value={name} onChange={(e) => setName(e.target.value)} placeholder="Lina Studio" /></label>
                      <label className="block text-sm font-medium">Alan adı<Input className="mt-1.5 h-9" value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="linastudio.com" /></label>
                      {create.isError && <p className="text-sm text-red-600">Site oluşturulamadı: {(create.error as Error).message}</p>}
                      <Button type="submit" className="w-full" disabled={!name.trim() || !domain.trim() || create.isPending}>
                        {create.isPending && <Loader2 className="animate-spin" />}Devam et
                      </Button>
                    </form>
                  ) : (
                    <ul className="space-y-1.5">
                      {real.map((s) => (
                        <li key={s.id}><button type="button" onClick={() => setSiteId(s.id)} className="flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-left text-sm transition hover:border-primary/40">
                          <span><b className="font-medium">{s.name}</b><span className="ml-2 text-muted-foreground">{s.domain}</span></span><ArrowRight className="size-4 text-muted-foreground" />
                        </button></li>
                      ))}
                    </ul>
                  )}
                </>
              )}

              {siteId && (
                <>
                  <div className="flex items-center justify-between rounded-lg bg-muted/60 px-3 py-2 text-sm">
                    <span className="font-medium">{site?.name ?? siteId}<span className="ml-2 font-normal text-muted-foreground">{site?.domain}</span></span>
                    {!sp.get("site") && <button type="button" className="text-xs text-muted-foreground hover:text-foreground" onClick={() => setSiteId("")}>Değiştir</button>}
                  </div>
                  {setup.isLoading && <div className="h-20 animate-pulse rounded-lg bg-muted" />}
                  {setup.isError && <p className="text-sm text-red-600">Kurulum bilgisi alınamadı. Sunucu çalışıyor mu?</p>}
                  {setup.data && (
                    <Tabs defaultValue="self">
                      <TabsList>
                        <TabsTrigger value="self">Kendim kuracağım</TabsTrigger>
                        <TabsTrigger value="dev">Geliştiriciye gönder</TabsTrigger>
                        <TabsTrigger value="shopify">Shopify tema</TabsTrigger>
                      </TabsList>
                      <TabsContent value="self" className="space-y-2 pt-2">
                        <p className="text-sm text-muted-foreground">Bu satırı sitenin tüm sayfalarında <code className="rounded bg-muted px-1">&lt;/head&gt;</code> etiketinden önce yapıştır.</p>
                        <Code text={setup.data.snippet} />
                      </TabsContent>
                      <TabsContent value="dev" className="space-y-3 pt-2">
                        <p className="text-sm text-muted-foreground">Kodu ve kurulum talimatını geliştiricine e-posta ile gönder.</p>
                        <a className={buttonVariants({ variant: "outline" })}
                          href={`mailto:?subject=${encodeURIComponent(`${BRAND} takip kodu kurulumu`)}&body=${encodeURIComponent(`Merhaba,\n\nLütfen aşağıdaki satırı sitemizin tüm sayfalarında </head> etiketinden önce ekler misin?\n\n${setup.data.snippet}\n\nTeşekkürler!`)}`}>
                          E-posta taslağı oluştur<ExternalLink />
                        </a>
                      </TabsContent>
                      <TabsContent value="shopify" className="space-y-2 pt-2">
                        <ol className="list-decimal space-y-1 pl-5 text-sm text-muted-foreground">
                          <li>Shopify yönetiminde <b className="text-foreground">Online Mağaza → Temalar → Kodu düzenle</b> yolunu aç.</li>
                          <li><b className="text-foreground">theme.liquid</b> dosyasını seç.</li>
                          <li>Aşağıdaki satırı <code className="rounded bg-muted px-1">&lt;/head&gt;</code> etiketinden hemen önce yapıştır ve kaydet.</li>
                        </ol>
                        <Code text={setup.data.snippet} />
                      </TabsContent>
                    </Tabs>
                  )}

                  {setup.data && (
                    <div className={cn("flex items-center gap-3 rounded-xl border px-4 py-3 transition", got ? "border-emerald-200 bg-emerald-50 dark:border-emerald-500/30 dark:bg-emerald-500/10" : "bg-muted/30")}>
                      {got ? <CheckCircle2 className="size-5 text-emerald-600" /> : <span className="relative flex size-3"><span className="absolute inline-flex size-full animate-ping rounded-full bg-primary/60" /><span className="relative inline-flex size-3 rounded-full bg-primary" /></span>}
                      <div className="flex-1 text-sm">
                        <div className="font-medium">{got ? "İlk olay geldi!" : "İlk olay bekleniyor…"}</div>
                        {!got && <div className="text-xs text-muted-foreground">Kodu ekleyip sitede bir sayfa aç; burada otomatik algılanır.</div>}
                      </div>
                      {!got && <a href={`${API_URL}/store/?site=${siteId}`} target="_blank" rel="noreferrer" className="text-xs font-medium text-primary hover:underline">Demo mağazada dene</a>}
                    </div>
                  )}

                  <div className="flex justify-end pt-1">
                    <Button disabled={!got} onClick={() => setStep(1)}>İleri<ArrowRight /></Button>
                  </div>
                </>
              )}
            </div>
          )}
          {step === 1 && <MetaStep siteId={siteId} onBack={() => setStep(0)} onNext={() => setStep(2)} />}
          {step === 2 && <AdLinkStep siteId={siteId} onBack={() => setStep(1)} />}
        </div>
      </main>
    </div>
  );
}

function MetaStep({ siteId, onBack, onNext }: { siteId: string; onBack: () => void; onNext: () => void }) {
  const [account, setAccount] = useState("");
  const [token, setToken] = useState("");
  const m = useMetaConnect();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    await m.mutateAsync({ site: siteId, account_id: account.trim(), token: token.trim() });
    onNext();
  };
  return (
    <form onSubmit={submit} className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Meta hesabını bağla</h1>
        <p className="mt-1 text-sm text-muted-foreground">Harcama ve reklam adlarını çekebilmemiz için reklam hesabını bağla.</p>
      </div>
      <label className="block text-sm font-medium">Reklam hesabı kimliği<Input className="mt-1.5 h-9" value={account} onChange={(e) => setAccount(e.target.value)} placeholder="act_1234567890" /></label>
      <label className="block text-sm font-medium">Erişim anahtarı (access token)
        <Input className="mt-1.5 h-9" type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="EAAB…" />
        <span className="mt-1.5 block text-xs font-normal text-muted-foreground">Anahtar yalnızca <b>ads_read</b> iznine sahip olmalı. Meta İşletme Yöneticisi → Sistem kullanıcıları bölümünden oluşturabilirsin; yalnızca okuma yapılır.</span>
      </label>
      {m.isError && <p className="text-sm text-red-600">Bağlanılamadı: {(m.error as Error).message}</p>}
      <div className="flex items-center justify-between pt-1">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />Geri</Button>
        <div className="flex items-center gap-2">
          <Button type="button" variant="ghost" onClick={onNext}>Şimdilik atla</Button>
          <Button type="submit" disabled={!account.trim() || !token.trim() || m.isPending}>{m.isPending && <Loader2 className="animate-spin" />}Bağla</Button>
        </div>
      </div>
    </form>
  );
}

function AdLinkStep({ siteId, onBack }: { siteId: string; onBack: () => void }) {
  const q = useQuery({ queryKey: ["setup-linkcheck", siteId], queryFn: () => request<LinkCheck>("/api/ads/link-check", { params: { site: siteId } }), enabled: !!siteId });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Reklam bağlantısı</h1>
        <p className="mt-1 text-sm text-muted-foreground">Tıklamanın hangi reklamdan geldiğini bilmemiz için bu parametreleri Meta Reklam Yöneticisi&apos;nde reklamının <b>URL parametreleri</b> alanına yapıştır.</p>
      </div>
      {q.isLoading && <div className="h-16 animate-pulse rounded-lg bg-muted" />}
      {q.isError && <p className="text-sm text-red-600">Parametreler alınamadı.</p>}
      {q.data && <Code text={q.data.url_tags} />}
      {q.data && q.data.missing.length > 0 && <p className="text-xs text-muted-foreground">{q.data.missing.length} reklamda ad_id parametresi eksik; panelden sonra kontrol edebilirsin.</p>}
      <div className="flex items-center justify-between pt-1">
        <Button variant="ghost" onClick={onBack}><ArrowLeft />Geri</Button>
        <Link href={`/?site=${siteId}`} className={buttonVariants()}>Panele git<ArrowRight /></Link>
      </div>
    </div>
  );
}
