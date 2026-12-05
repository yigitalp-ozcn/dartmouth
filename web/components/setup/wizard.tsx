"use client";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, Copy, ExternalLink, Loader2, Sparkles } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { markSetup, request, useCreateSite, useGoalMutations, useGoals, useMetaStatus, useSites } from "@/lib/api";
import { BRAND, META } from "@/lib/copy";
import { MetaConnectionCard } from "@/components/meta/connection-card";
import { LinkCheckTable } from "@/components/meta/link-check";
import { cn } from "@/lib/utils";
import { eventLabel } from "@/components/reports/spec";
import type { EventCatalogItem, SetupInfo } from "@/lib/types";

const STEPS = ["Takip kodu", "Hedef", META.stepLabel, "URL parametreleri"];

function Code({ text, onCopy }: { text: string; onCopy?: () => void }) {
  const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      setStatus("error");
      return;
    }
    setStatus("copied");
    onCopy?.();
  }
  return (
    <div className="space-y-2">
      <div className="flex items-start gap-2 rounded-lg border bg-muted/50 p-2">
        <pre className="min-w-0 flex-1 select-all overflow-x-auto whitespace-pre-wrap break-all px-1 py-1 font-mono text-xs leading-relaxed">{text}</pre>
        <Button size="sm" variant="outline" onClick={copy}>
          {status === "copied" ? <Check /> : <Copy />}{status === "copied" ? "Kopyalandı" : "Kopyala"}
        </Button>
      </div>
      {status === "error" && <p role="status" className="text-xs text-muted-foreground">Panoya erişilemedi. Metni seçip kopyalayabilirsin.</p>}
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
  const [step, setStep] = useState(() => (sp.get("step") === "meta" ? 2 : 0));
  const [picked, setSiteId] = useState<string | null>(null);
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const create = useCreateSite();

  const real = (sites.data ?? []).filter((s) => !s.is_sample);
  const siteId = picked ?? real.find((s) => s.id === sp.get("site"))?.id ?? "";
  const setup = useQuery({
    queryKey: ["setup-wizard", siteId],
    queryFn: () => request<SetupInfo>(`/api/sites/${siteId}/setup`),
    enabled: !!siteId && step === 0,
    refetchInterval: (q) => (q.state.data?.first_event_at ? false : 2000),
  });
  const got = !!setup.data?.first_event_at;
  const site = sites.data?.find((s) => s.id === siteId);


  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !domain.trim()) return;
    create.mutate({ name: name.trim(), domain: domain.trim() }, { onSuccess: (site) => setSiteId(site.id) });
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
                <p className="mt-1 text-sm text-muted-foreground">Sitenin ziyaretlerini ölçmek için tek satırlık kodu ekle.</p>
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
                    {<button type="button" className="text-xs text-muted-foreground hover:text-foreground" onClick={() => setSiteId("")}>Değiştir</button>}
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
                      {!got && <a href={`/store/?site=${encodeURIComponent(siteId)}`} target="_blank" rel="noreferrer" className="text-xs font-medium text-primary hover:underline">Demo mağazada dene</a>}
                    </div>
                  )}

                  <div className="flex justify-end pt-1">
                    <Button disabled={!got} onClick={() => setStep(1)}>İleri<ArrowRight /></Button>
                  </div>
                </>
              )}
            </div>
          )}
          {step === 1 && <GoalStep siteId={siteId} onBack={() => setStep(0)} onNext={() => setStep(2)} />}
          {step === 2 && <MetaStep siteId={siteId} onBack={() => setStep(1)} onNext={() => setStep(3)} />}
          {step === 3 && <LinkStep siteId={siteId} onBack={() => setStep(2)} />}
        </div>
      </main>
    </div>
  );
}

function GoalStep({ siteId, onBack, onNext }: { siteId: string; onBack: () => void; onNext: () => void }) {
  const goals = useGoals(siteId);
  const events = useQuery({ queryKey: ["setup-events", siteId],
    queryFn: () => request<EventCatalogItem[]>("/api/events", { params: { site: siteId } }) });
  const mutations = useGoalMutations(siteId);
  const [choice, setChoice] = useState<string | null>(null);
  const current = goals.data?.find((goal) => goal.is_primary);
  const selected = choice ?? (current ? `goal:${current.id}` : "event:purchase");
  const known = goals.data ?? [];
  const available = [...new Set(["purchase", "form_submit", ...(events.data ?? []).map((e) => e.type)])]
    .filter((type) => !known.some((goal) => goal.kind === "event" && goal.match === type));
  const save = () => {
    const goal = known.find((g) => `goal:${g.id}` === selected);
    if (goal?.is_primary) { onNext(); return; }
    if (goal) { mutations.update.mutate({ id: goal.id, is_primary: true }, { onSuccess: onNext }); return; }
    const event = selected.slice("event:".length);
    const existing = known.find((g) => g.kind === "event" && g.match === event);
    if (existing) mutations.update.mutate({ id: existing.id, is_primary: true }, { onSuccess: onNext });
    else mutations.create.mutate({ name: eventLabel(event), kind: "event", match: event, is_primary: true }, { onSuccess: onNext });
  };
  return (
    <div className="space-y-5">
      <h1 className="text-xl font-semibold">Hedefi seç</h1>
      <label className="block text-sm font-medium">Birincil hedef
        <select className="mt-2 w-full rounded-lg border bg-background px-3 py-2" value={selected} onChange={(e) => setChoice(e.target.value)}>
          {known.map((g) => <option key={g.id} value={`goal:${g.id}`}>{g.name}</option>)}
          {available.map((event) => <option key={event} value={`event:${event}`}>{eventLabel(event)}</option>)}
        </select>
      </label>
      {(mutations.create.isError || mutations.update.isError) && <p role="alert">Hedef kaydedilemedi. Tekrar dene.</p>}
      <div className="flex justify-between">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />Geri</Button>
        <Button disabled={!goals.data || mutations.create.isPending || mutations.update.isPending} onClick={save}>İleri<ArrowRight /></Button>
      </div>
    </div>
  );
}

function MetaStep({ siteId, onBack, onNext }: { siteId: string; onBack: () => void; onNext: () => void }) {
  const status = useMetaStatus(siteId);
  const qc = useQueryClient();
  const done = !!status.data?.connected && !!status.data.account;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">{META.stepTitle}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{META.stepBody}</p>
      </div>
      {siteId && <MetaConnectionCard siteId={siteId} ret="setup" />}
      <div className="flex items-center justify-between">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />Geri</Button>
        {done ? <Button onClick={onNext}>İleri<ArrowRight /></Button>
          : <Button variant="outline" onClick={() => { void markSetup(siteId, "meta_skipped", qc); onNext(); }}>{META.skip}<ArrowRight /></Button>}
      </div>
    </div>
  );
}

function LinkStep({ siteId, onBack }: { siteId: string; onBack: () => void }) {
  const status = useMetaStatus(siteId);
  const qc = useQueryClient();
  const meta = !!status.data?.connected && !!status.data.account;
  return (
    <div className="space-y-5">
      <h1 className="text-xl font-semibold">Kampanya bağlantılarının URL parametreleri</h1>
      <p className="text-sm text-muted-foreground">
        {meta ? META.paramsHint
          : "Kaynak, kampanya ve reklam kimliğini kendi değerlerinle değiştir. Parametreleri bağlantıya ekle."}
      </p>
      <Code text={meta ? META.paramsTemplate
        : "utm_source=facebook&utm_medium=paid_social&utm_campaign=kampanya_adi&ad_id=reklam_kimligi"} onCopy={() => void markSetup(siteId, "url_params", qc)} />
      {meta && (
        <div className="space-y-2">
          <h2 className="text-sm font-semibold">{META.linkTitle}</h2>
          <LinkCheckTable siteId={siteId} compact />
        </div>
      )}
      <div className="flex items-center justify-between">
        <Button variant="ghost" onClick={onBack}><ArrowLeft />Geri</Button>
        <Link href={`/?site=${encodeURIComponent(siteId)}`} className={buttonVariants()}>Panele git<ArrowRight /></Link>
      </div>
    </div>
  );
}
