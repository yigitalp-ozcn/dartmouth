"use client";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { Link2, Megaphone } from "lucide-react";
import { CampaignTable, dimensionLabels } from "@/components/ad-filter";
import { MeasurementAudit } from "@/components/campaigns/measurement-audit";
import { MetaTree } from "@/components/campaigns/meta-tree";
import { PixelHealthView } from "@/components/campaigns/pixel-health";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { buttonVariants } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { metaConnectUrl, useCampaigns, useMetaCampaigns, useMetaStatus } from "@/lib/api";
import { INSIGHTS, META, PAGES, PIXEL, UI } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import type { CampaignDimension } from "@/lib/types";

const LOW_DATA_MIN = 30; // metrics.md: the one low-data threshold

type View = CampaignDimension | "meta";

function ConnectCta({ site }: { site: string }) {
  const f = useFilters();
  const sample = !!f.siteObj?.is_sample;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed bg-card px-4 py-3">
      <div className="flex items-start gap-3">
        <Megaphone className="mt-0.5 size-5 text-accent" />
        <div>
          <div className="text-sm font-medium">{META.ctaTitle}</div>
          <p className="text-sm text-muted-foreground">{META.ctaBody}</p>
        </div>
      </div>
      {sample ? <span className="text-sm text-muted-foreground">{META.errors.sample}</span>
        : <a href={metaConnectUrl(site)} className={buttonVariants({ size: "sm" })}><Link2 />{META.connect}</a>}
    </div>
  );
}

export default function CampaignsPage() {
  const f = useFilters();
  const status = useMetaStatus();
  const compare = useSearchParams().get("compare") === "previous";
  const meta = useMetaCampaigns(compare);
  const hasMeta = !!status.data?.connected || (meta.data?.campaigns.length ?? 0) > 0;
  const [picked, setPicked] = useState<View | null>(null);
  const requestedTab = useSearchParams().get("meta_tab");
  const [metaTab, setMetaTab] = useState<"spend" | "audit" | "pixel">(requestedTab === "audit" || requestedTab === "pixel" ? requestedTab : "spend");
  const view: View = picked ?? (hasMeta ? "meta" : "utm_campaign");
  const dimension: CampaignDimension = view === "meta" ? "utm_campaign" : view;
  const query = useCampaigns(dimension);
  const empty = PAGES["/campaigns"].empty;
  const metaReady = status.isSuccess && meta.isSuccess;
  const needsAccount = !!status.data?.connected && !status.data.account;
  const noCampaigns = !!meta.data && meta.data.campaigns.length === 0;
  const neverSynced = !status.data?.last_sync_at;
  const fewSessions = !!meta.data && !noCampaigns && (meta.data.totals?.sessions ?? 0) < LOW_DATA_MIN;
  return (
    <PageFrame routeKey="/campaigns" adFilter>
      {metaReady && !hasMeta && f.site && <ConnectCta site={f.site} />}
      <Tabs value={view} onValueChange={(value) => setPicked(value as View)}>
        <TabsList aria-label={UI.campaignsTabs} className="max-w-full justify-start overflow-x-auto">
          {hasMeta && <TabsTrigger value="meta">{META.viewMeta}</TabsTrigger>}
          {Object.entries(dimensionLabels).map(([key, label]) => <TabsTrigger key={key} value={key}>{label}</TabsTrigger>)}
        </TabsList>
      </Tabs>
      {view === "meta" ? (
        <Tabs value={metaTab} onValueChange={(v) => setMetaTab(v as "spend" | "audit" | "pixel")}>
          <TabsList variant="line" aria-label={META.viewMeta}>
            <TabsTrigger value="spend">{INSIGHTS.tabSpend}</TabsTrigger>
            <TabsTrigger value="audit">{INSIGHTS.tabAudit}</TabsTrigger>
            <TabsTrigger value="pixel">{PIXEL.health.tab}</TabsTrigger>
          </TabsList>
          <TabsContent value="spend" className="pt-3">
            {meta.isLoading && <TableSkeleton />}
            {meta.isError && <ErrorState error={meta.error} onRetry={() => meta.refetch()} />}
            {needsAccount ? <EmptyState title={META.empty.accountTitle} body={META.empty.accountBody} cta={META.empty.accountCta} href={f.href("/settings", { tab: "meta" })} />
              : noCampaigns && hasMeta ? (neverSynced
                ? <EmptyState title={META.empty.noSyncTitle} body={META.empty.noSyncBody} cta={META.tab} href={f.href("/settings", { tab: "meta" })} />
                : <EmptyState title={META.empty.noDataTitle} body={META.empty.noDataBody} />)
              : meta.data && (
                <>
                  {fewSessions && <p data-testid="campaigns-few-sessions" className="mb-3 rounded-lg border border-dashed bg-card px-4 py-2.5 text-sm text-muted-foreground"><span className="font-medium text-foreground">{META.empty.fewSessionsTitle}. </span>{META.empty.fewSessionsBody(meta.data.totals?.sessions ?? 0)}</p>}
                  <MetaTree data={meta.data} compare={compare} onCompare={(on) => f.set({ compare: on ? "previous" : null })} />
                </>
              )}
          </TabsContent>
          <TabsContent value="audit" className="pt-3">{needsAccount ? <EmptyState title={META.empty.accountTitle} cta={META.empty.accountCta} href={f.href("/settings", { tab: "meta" })} /> : <MeasurementAudit />}</TabsContent>
          <TabsContent value="pixel" className="pt-3"><PixelHealthView /></TabsContent>
        </Tabs>
      ) : (
        <>
          {query.isLoading && <TableSkeleton />}
          {query.isError && <ErrorState error={query.error} onRetry={() => query.refetch()} />}
          {query.data && (query.data.rows.length
            ? <CampaignTable dimension={dimension} rows={query.data.rows} />
            : <EmptyState title={empty.title} body={empty.body} />)}
        </>
      )}
    </PageFrame>
  );
}
