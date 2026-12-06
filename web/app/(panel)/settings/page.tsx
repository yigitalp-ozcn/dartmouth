"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { GoalsTab } from "@/components/settings/goals-tab";
import { TrackingTab } from "@/components/settings/tracking-tab";
import { PrivacyTab } from "@/components/settings/privacy-tab";
import { MetaTab } from "@/components/settings/meta-tab";
import { QualityTab } from "@/components/settings/quality-tab";
import { PixelTab } from "@/components/settings/pixel-tab";
import { useFilters } from "@/lib/filters";
import { META, UI2 } from "@/lib/copy";

function Body() {
  const f = useFilters();
  const sp = useSearchParams();
  const requested = sp.get("tab");
  const tab = requested === "goals" || requested === "privacy" || requested === "meta" || requested === "quality" || requested === "pixel" ? requested : "tracking";
  return (
    <Tabs value={tab} onValueChange={(v) => f.set({ tab: v } as never)}>
      <TabsList>
        <TabsTrigger value="tracking">{UI2.settingsTabs.tracking}</TabsTrigger>
        <TabsTrigger value="goals">{UI2.settingsTabs.goals}</TabsTrigger>
        <TabsTrigger value="meta">{META.tab}</TabsTrigger>
        <TabsTrigger value="pixel">{UI2.settingsTabs.pixel}</TabsTrigger>
        <TabsTrigger value="privacy">{UI2.settingsTabs.privacy}</TabsTrigger>
        <TabsTrigger value="quality">{UI2.settingsTabs.quality}</TabsTrigger>
      </TabsList>
      <TabsContent value="tracking" className="pt-4"><TrackingTab /></TabsContent>
      <TabsContent value="goals" className="pt-4"><GoalsTab /></TabsContent>
      <TabsContent value="meta" className="pt-4"><MetaTab /></TabsContent>
      <TabsContent value="pixel" className="pt-4"><PixelTab /></TabsContent>
      <TabsContent value="privacy" className="pt-4"><PrivacyTab /></TabsContent>
      <TabsContent value="quality" className="pt-4"><QualityTab /></TabsContent>
    </Tabs>
  );
}

export default function Page() {
  return <PageFrame routeKey="/settings" showAgentBar={false}><Suspense><Body /></Suspense></PageFrame>;
}
