"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, Copy, ExternalLink, Globe, Loader2, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { markSetup, request, saveInstallMethod, useAnalyzeSite, useConfirmSite, useCreateSite, useMetaStatus, useSites } from "@/lib/api";
import { BRAND, META, ONBOARDING as O } from "@/lib/copy";
import { MetaConnectionCard } from "@/components/meta/connection-card";
import { cn } from "@/lib/utils";
import { eventLabel } from "@/components/reports/spec";
import type { InstallMethod, SetupInfo, Site, SiteProfile } from "@/lib/types";

function Code({ text }: { text: string }) {
  const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      setStatus("error");
      return;
    }
    setStatus("copied");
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
  const steps = O.steps;
  return (
    <ol className="mx-auto flex w-full max-w-xl items-center">
      {steps.map((s, i) => (
        <li key={s} className={cn("flex items-center", i < steps.length - 1 && "flex-1")}>
          <div className="flex items-center gap-2">
            <span className={cn("flex size-7 items-center justify-center rounded-full border text-xs font-semibold tabular-nums transition",
              i < step ? "border-accent bg-accent text-accent-foreground" : i === step ? "border-accent text-accent-text" : "text-muted-foreground")}>
              {i < step ? <Check className="size-3.5" /> : i + 1}
            </span>
            <span className={cn("hidden text-sm sm:inline", i === step ? "font-medium" : "text-muted-foreground")}>{s}</span>
          </div>
          {i < steps.length - 1 && <div className={cn("mx-3 h-px flex-1", i < step ? "bg-accent" : "bg-border")} />}
        </li>
      ))}
    </ol>
  );
}

export function SetupWizard() {
  const sp = useSearchParams();
  const sites = useSites();
  const metaOnly = sp.get("step") === "meta";
  const [step, setStep] = useState(0);
  const [siteId, setSiteId] = useState<string>(() => sp.get("site") ?? "");
  const site = sites.data?.find((s) => s.id === siteId);

  const pick = (s: Site) => { setSiteId(s.id); setStep(s.profile ? 2 : 1); };
  // /setup?site=<id> (checklist, empty states): continue that site where it stands
  const resumed = useRef(false);
  useEffect(() => {
    if (resumed.current || metaOnly || !sites.data) return;
    resumed.current = true;
    const s = sites.data.find((x) => x.id === sp.get("site") && !x.is_sample);
    if (s) setStep(s.first_event_at ? 2 : s.profile ? 2 : 1);
    else setSiteId("");
  }, [sites.data, sp, metaOnly]);

  return (
    <div className="min-h-screen bg-background">
      <header className="mx-auto flex max-w-3xl items-center justify-between px-6 pt-6">
        <Link href="/" className="flex items-center gap-2 text-sm font-semibold">
          <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground"><Sparkles className="size-4" /></span>{BRAND}
        </Link>
        {(sites.data ?? []).length > 0 && (
          <Link href={siteId ? `/?site=${siteId}` : "/"} className="text-sm text-muted-foreground hover:text-foreground">{O.backToPanel}</Link>
        )}
      </header>
      <main className="mx-auto max-w-3xl space-y-8 px-6 py-10">
        {!metaOnly && <Progress step={step} />}
        <div className="mx-auto max-w-xl rounded-2xl border bg-card p-7 shadow-sm">
          {metaOnly && <MetaStep siteId={siteId} />}
          {!metaOnly && step === 0 && <UrlStep sites={(sites.data ?? []).filter((s) => !s.is_sample)} onCreated={(s) => { setSiteId(s.id); setStep(1); }} onPick={pick} />}
          {!metaOnly && step === 1 && siteId && <AnalyzeStep site={site} siteId={siteId} onBack={() => setStep(0)} onNext={() => setStep(2)} />}
          {!metaOnly && step === 2 && siteId && <InstallStep siteId={siteId} profile={site?.profile ?? null} onBack={() => setStep(1)} onNext={() => setStep(3)} />}
          {!metaOnly && step === 3 && siteId && <TestStep siteId={siteId} site={site} onBack={() => setStep(2)} />}
        </div>
      </main>
    </div>
  );
}

function UrlStep({ sites, onCreated, onPick }: { sites: Site[]; onCreated: (s: Site) => void; onPick: (s: Site) => void }) {
  const [url, setUrl] = useState("");
  const create = useCreateSite();
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    create.mutate({ url: url.trim() }, { onSuccess: onCreated });
  };
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{O.urlTitle}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{O.urlBody}</p>
      </div>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm font-medium">{O.urlLabel}
          <div className="relative mt-1.5">
            <Globe className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input className="h-10 pl-8" value={url} onChange={(e) => setUrl(e.target.value)} placeholder={O.urlPlaceholder} inputMode="url" autoFocus />
          </div>
        </label>
        {create.isError && <p role="alert" className="text-sm text-danger">{O.createError}: {(create.error as Error).message}</p>}
        <Button type="submit" className="w-full" disabled={!url.trim() || create.isPending}>
          {create.isPending && <Loader2 className="animate-spin" />}{O.urlSubmit}
        </Button>
      </form>
      {sites.length > 0 && (
        <div className="space-y-2 border-t pt-4">
          <p className="text-xs font-medium text-muted-foreground">{O.existing}</p>
          <ul className="space-y-1.5">
            {sites.map((s) => (
              <li key={s.id}><button type="button" onClick={() => onPick(s)} className="flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-left text-sm transition hover:border-border-strong">
                <span><b className="font-medium">{s.name}</b><span className="ml-2 text-muted-foreground">{s.domain}</span></span><ArrowRight className="size-4 text-muted-foreground" />
              </button></li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Phases({ running }: { running: boolean }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setI((n) => Math.min(n + 1, O.analyzePhases.length - 1)), 2200);
    return () => clearInterval(t);
  }, [running]);
  return (
    <ul className="space-y-2.5" aria-live="polite">
      {O.analyzePhases.map((p, n) => (
        <li key={p} className={cn("flex items-center gap-2.5 text-sm transition", n > i && "text-muted-foreground/60")}>
          {n < i ? <CheckCircle2 className="size-4 text-success" /> : n === i ? <Loader2 className="size-4 animate-spin text-accent-text" /> : <span className="size-4 rounded-full border" />}
          {p}
        </li>
      ))}
    </ul>
  );
}

function AnalyzeStep({ site, siteId, onBack, onNext }: { site?: Site; siteId: string; onBack: () => void; onNext: () => void }) {
  const analyze = useAnalyzeSite();
  const confirm = useConfirmSite();
  const started = useRef(false);
  const [name, setName] = useState<string | null>(null);
  const [purpose, setPurpose] = useState<string | null>(null);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    analyze.mutate(siteId);
  }, [analyze, siteId]);
  const p: SiteProfile | undefined = analyze.data;

  if (!p) {
    return (
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{O.analyzeTitle}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{site?.url ?? site?.domain}</p>
        </div>
        {analyze.isError
          ? <p role="alert" className="text-sm text-danger">{(analyze.error as Error).message}</p>
          : <Phases running={analyze.isPending} />}
        <div className="flex justify-between">
          <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />{O.back}</Button>
          {analyze.isError && <Button variant="outline" onClick={() => analyze.mutate(siteId)}>Tekrar dene</Button>}
        </div>
      </div>
    );
  }
  const nm = name ?? site?.name ?? p.name ?? "";
  const pu = purpose ?? p.purpose;
  const save = () => confirm.mutate({ id: siteId, name: nm.trim() || undefined, purpose: pu.trim() || undefined }, { onSuccess: onNext });
  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{O.analyzeTitle}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{site?.url ?? site?.domain}</p>
        </div>
        {!p.error && <Badge variant="secondary"><Sparkles className="size-3" />{p.source === "model" ? O.sourceModel : O.sourceRules}</Badge>}
      </div>
      {p.error && <p role="status" className="rounded-lg bg-warning-subtle px-3 py-2 text-sm">{O.analyzeErrors[p.error] ? `${O.analyzeErrors[p.error]} ` : ""}{O.analyzeFailed}</p>}
      {p.tracker_installed && <p role="status" className="rounded-lg bg-success-subtle px-3 py-2 text-sm">{O.trackerFound}</p>}
      <label className="block text-sm font-medium">{O.nameLabel}
        <Input className="mt-1.5 h-9" value={nm} onChange={(e) => setName(e.target.value)} maxLength={120} />
      </label>
      <label className="block text-sm font-medium">{O.purposeLabel}
        <Textarea className="mt-1.5 min-h-20" value={pu} onChange={(e) => setPurpose(e.target.value)} placeholder={O.purposePlaceholder} maxLength={500} />
      </label>
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <div><dt className="text-xs text-muted-foreground">{O.category}</dt><dd className="mt-1"><Badge>{p.category_label}</Badge></dd></div>
        <div><dt className="text-xs text-muted-foreground">{O.platform}</dt><dd className="mt-1 flex flex-wrap gap-1">
          {p.platform_labels.length ? p.platform_labels.map((l) => <Badge key={l} variant="outline">{l}</Badge>) : <span className="text-muted-foreground">{O.platformNone}</span>}
        </dd></div>
        {p.audience && <div className="sm:col-span-2"><dt className="text-xs text-muted-foreground">{O.audience}</dt><dd className="mt-1">{p.audience}</dd></div>}
        {p.key_pages.length > 0 && (
          <div className="sm:col-span-2"><dt className="text-xs text-muted-foreground">{O.keyPages}</dt>
            <dd className="mt-1 flex flex-wrap gap-1">{p.key_pages.map((k) => <Badge key={k.path} variant="outline" className="font-mono text-[11px]" title={k.title}>{k.path}</Badge>)}</dd>
          </div>
        )}
      </dl>
      <p className="rounded-lg bg-muted/60 px-3 py-2 text-sm">{O.goalNote(p.suggested_goal_label)}</p>
      {confirm.isError && <p role="alert" className="text-sm text-danger">{(confirm.error as Error).message}</p>}
      <div className="flex justify-between">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />{O.back}</Button>
        <Button onClick={save} disabled={confirm.isPending}>{confirm.isPending && <Loader2 className="animate-spin" />}{O.confirm}<ArrowRight /></Button>
      </div>
    </div>
  );
}

const METHODS: InstallMethod[] = ["script", "gtm", "shopify", "wordpress"];
const STEPS_BY_METHOD: Record<InstallMethod, readonly string[]> = {
  script: O.scriptSteps, gtm: O.gtmSteps, shopify: O.shopifySteps, wordpress: O.wordpressSteps,
};

function useSetupInfo(siteId: string, poll: boolean) {
  return useQuery({
    queryKey: ["setup-wizard", siteId],
    queryFn: () => request<SetupInfo>(`/api/sites/${siteId}/setup`),
    enabled: !!siteId,
    refetchInterval: (q) => (poll && !q.state.data?.first_event_at ? 2000 : false),
  });
}

function InstallStep({ siteId, profile, onBack, onNext }: { siteId: string; profile: SiteProfile | null; onBack: () => void; onNext: () => void }) {
  const setup = useSetupInfo(siteId, false);
  const [method, setMethod] = useState<InstallMethod>("script");
  const found = new Set(profile?.platforms ?? []);
  const next = () => { void saveInstallMethod(siteId, method); onNext(); };
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{O.installTitle}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{O.installBody}</p>
      </div>
      {setup.isLoading && <div className="h-24 animate-pulse rounded-lg bg-muted" />}
      {setup.isError && <p role="alert" className="text-sm text-danger">Kurulum bilgisi alınamadı. Sunucu çalışıyor mu?</p>}
      {setup.data && (
        <Tabs value={method} onValueChange={(v) => setMethod(v as InstallMethod)}>
          <TabsList className="flex h-auto flex-wrap">
            {METHODS.map((m) => (
              <TabsTrigger key={m} value={m} className="gap-1.5">
                {O.methods[m]}
                {found.has(m as "gtm" | "shopify" | "wordpress") && <span className="size-1.5 rounded-full bg-success" aria-label={O.foundOnSite} />}
              </TabsTrigger>
            ))}
          </TabsList>
          {METHODS.map((m) => (
            <TabsContent key={m} value={m} className="space-y-3 pt-3">
              {found.has(m as "gtm" | "shopify" | "wordpress") && <Badge variant="secondary"><CheckCircle2 className="size-3" />{O.foundOnSite}</Badge>}
              {(m === "shopify" || m === "wordpress") && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed px-3 py-2.5">
                  <span className="text-sm">{O.methods[m]} uygulaması</span>
                  <span className="flex items-center gap-2"><Badge variant="outline">{O.soon}</Badge><Button size="sm" disabled>{O.installApp}</Button></span>
                </div>
              )}
              <ol className="list-decimal space-y-1 pl-5 text-sm text-muted-foreground">
                {STEPS_BY_METHOD[m].map((s) => <li key={s}>{s}</li>)}
              </ol>
              <Code text={setup.data.snippet} />
              <a className="inline-flex items-center gap-1 text-xs font-medium text-accent-text hover:underline"
                href={`mailto:?subject=${encodeURIComponent(`${BRAND} takip kodu kurulumu`)}&body=${encodeURIComponent(`Merhaba,\n\nLütfen aşağıdaki satırı sitemizin tüm sayfalarında </head> etiketinden önce ekler misin?\n\n${setup.data.snippet}\n\nTeşekkürler!`)}`}>
                {O.sendDev}<ExternalLink className="size-3" />
              </a>
            </TabsContent>
          ))}
        </Tabs>
      )}
      <div className="flex justify-between">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />{O.back}</Button>
        <Button onClick={next} disabled={!setup.data}>{O.installed}<ArrowRight /></Button>
      </div>
    </div>
  );
}

function TestStep({ siteId, site, onBack }: { siteId: string; site?: Site; onBack: () => void }) {
  const router = useRouter();
  const setup = useSetupInfo(siteId, true);
  const got = !!setup.data?.first_event_at;
  const fe = setup.data?.first_event;
  const panel = `/?site=${encodeURIComponent(siteId)}`;
  useEffect(() => {
    if (!got) return;
    const t = setTimeout(() => router.replace(panel), 3000);
    return () => clearTimeout(t);
  }, [got, panel, router]);
  const siteUrl = site?.url ?? (site ? `https://${site.domain}` : null);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{O.testTitle}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{O.testBody}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {siteUrl && <a href={siteUrl} target="_blank" rel="noreferrer" className={buttonVariants({ variant: "outline", size: "sm" })}>{O.openSite}<ExternalLink /></a>}
        <a href={`/store/?site=${encodeURIComponent(siteId)}`} target="_blank" rel="noreferrer" className={buttonVariants({ variant: "outline", size: "sm" })}>{O.tryDemo}<ExternalLink /></a>
      </div>
      <div className={cn("flex items-center gap-3 rounded-xl border px-4 py-3 transition", got ? "border-transparent bg-success-subtle" : "bg-muted/40")}>
        {got ? <CheckCircle2 className="size-5 text-success" /> : <span className="relative flex size-3"><span className="absolute inline-flex size-full animate-ping rounded-full bg-accent/60" /><span className="relative inline-flex size-3 rounded-full bg-accent" /></span>}
        <div className="flex-1 text-sm" role="status">
          <div className="font-medium">{got ? O.got : O.waiting}</div>
          <div className="text-xs text-muted-foreground">
            {got ? (fe ? `${O.gotDetail(eventLabel(fe.type), fe.path)} · ${O.redirecting}` : O.redirecting) : O.waitingHint}
          </div>
        </div>
      </div>
      <div className="flex justify-between">
        <Button type="button" variant="ghost" onClick={onBack}><ArrowLeft />{O.back}</Button>
        <Link href={panel} className={buttonVariants({ variant: got ? "default" : "ghost" })}>{O.toPanel}<ArrowRight /></Link>
      </div>
    </div>
  );
}

/** /setup?step=meta: where the full-page Meta OAuth returns (the popup flow returns to /meta/done). */
function MetaStep({ siteId }: { siteId: string }) {
  const status = useMetaStatus(siteId);
  const qc = useQueryClient();
  const done = !!status.data?.connected && !!status.data.account;
  const panel = `/?site=${encodeURIComponent(siteId)}`;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">{META.stepTitle}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{META.stepBody}</p>
      </div>
      {siteId && <MetaConnectionCard siteId={siteId} ret="setup" />}
      <div className="flex items-center justify-end">
        {done ? <Link href={panel} className={buttonVariants()}>{O.toPanel}<ArrowRight /></Link>
          : <Link href={panel} onClick={() => { void markSetup(siteId, "meta_skipped", qc); }} className={buttonVariants({ variant: "outline" })}>{META.skip}<ArrowRight /></Link>}
      </div>
    </div>
  );
}
