"use client";
import Link from "next/link";
import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TrackingTab } from "@/components/settings/tracking-tab";
import { MetaTab } from "@/components/settings/meta-tab";
import { PrivacyTab } from "@/components/settings/privacy-tab";
import { useFilters } from "@/lib/filters";
import { EV } from "@/lib/copy";

function Body() {
  const f = useFilters();
  const sp = useSearchParams();
  const tab = sp.get("tab") ?? "tracking";
  return (
    <Tabs value={tab} onValueChange={(v) => f.set({ tab: v } as never)}>
      <TabsList>
        <TabsTrigger value="tracking">Takip kodu</TabsTrigger>
        <TabsTrigger value="meta">Meta bağlantısı</TabsTrigger>
        <TabsTrigger value="goals">Hedefler</TabsTrigger>
        <TabsTrigger value="privacy">Gizlilik</TabsTrigger>
      </TabsList>
      <TabsContent value="tracking" className="pt-4"><TrackingTab /></TabsContent>
      <TabsContent value="meta" className="pt-4"><MetaTab /></TabsContent>
      <TabsContent value="goals" className="pt-4">
        <section className="rounded-xl border bg-card p-5 shadow-sm">
          <h2 className="text-base font-semibold">{EV.goalsTitle}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{EV.goalsHint}</p>
          <Link href={f.href("/events")} className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">Olaylar ve hedefler sayfasına git<ArrowRight className="size-4" /></Link>
        </section>
      </TabsContent>
      <TabsContent value="privacy" className="pt-4"><PrivacyTab /></TabsContent>
    </Tabs>
  );
}

export default function Page() {
  return <PageFrame routeKey="/settings"><Suspense><Body /></Suspense></PageFrame>;
}
