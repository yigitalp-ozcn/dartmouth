"use client";
import Link from "next/link";
import { CheckCircle2, Circle, Mail } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { CardSkeleton, ErrorState } from "@/components/states";
import { useSetup } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { dateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CopyButton } from "./copy-button";
import { SiteBoundaryCard } from "./site-boundary-card";

export function TrackingTab() {
  const f = useFilters();
  const q = useSetup();
  if (q.isLoading) return <CardSkeleton className="h-64" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const s = q.data!;
  const mail = `mailto:?subject=${encodeURIComponent("Postclick takip kodu kurulumu")}&body=${encodeURIComponent(
    `Merhaba,\n\nLütfen aşağıdaki kodu sitemizin tüm sayfalarında </head> etiketinden hemen önce ekler misin?\n\n${s.snippet}\n\nKurulumdan sonra ilk ziyaret Postclick panelinde görünecek.\n\nTeşekkürler`)}`;
  return (
    <div className="space-y-4">
      <section className="space-y-3 rounded-xl border bg-card p-5 shadow-sm">
        <div>
          <h2 className="text-base font-semibold">Takip kodu</h2>
          <p className="text-sm text-muted-foreground">Bu satırı sitenin tüm sayfalarına, kapanış <code className="rounded bg-muted px-1">&lt;/head&gt;</code> etiketinden önce ekle.</p>
        </div>
        <pre className="overflow-x-auto rounded-lg border bg-muted/50 p-3 font-mono text-xs leading-relaxed"><code>{s.snippet}</code></pre>
        <div className="flex flex-wrap items-center gap-2">
          <CopyButton text={s.snippet} label="Kodu kopyala" />
          <a href={mail} className={cn(buttonVariants({ variant: "outline", size: "sm" }))}><Mail />Geliştiriciye gönder</a>
        </div>
      </section>

      <section className="rounded-xl border bg-card p-5 shadow-sm">
        <h2 className="text-base font-semibold">Kurulum durumu</h2>
        <p className={cn("mt-1 flex items-center gap-2 text-sm", s.first_event_at ? "text-emerald-600" : "text-muted-foreground")}>
          {s.first_event_at ? <><CheckCircle2 className="size-4" />Kod çalışıyor. İlk ziyaret {dateTime(s.first_event_at)} tarihinde geldi.</> : <><Circle className="size-4" />Henüz ziyaret gelmedi. Kodu ekleyip siteni bir kez aç; bu sayfa kendiliğinden güncellenir.</>}
        </p>
        <ul className="mt-3 divide-y text-sm">
          {s.checklist.map((c) => (
            <li key={c.key} className="flex items-center gap-2 py-2">
              {c.done ? <CheckCircle2 className="size-4 text-emerald-600" /> : <Circle className="size-4 text-muted-foreground" />}
              {c.key === "meta" && !c.done ? <Link href={f.href("/settings", { tab: "meta" })} className="text-primary hover:underline">{c.label}</Link>
                : <span className={c.done ? "" : "text-muted-foreground"}>{c.label}</span>}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">Site: <span className="font-mono">{f.site}</span></p>
      </section>
      {f.siteObj && <SiteBoundaryCard key={f.siteObj.id} site={f.siteObj} />}
    </div>
  );
}
