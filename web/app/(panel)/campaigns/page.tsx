"use client";
import { useState } from "react";
import { Link2, Megaphone } from "lucide-react";
import { CampaignTable, dimensionLabels } from "@/components/ad-filter";
import { MetaTree } from "@/components/campaigns/meta-tree";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { buttonVariants } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { metaConnectUrl, useCampaigns, useMetaCampaigns, useMetaStatus } from "@/lib/api";
import { META, PAGES } from "@/lib/copy";
import { useFilters } from "@/lib/filters";
import type { CampaignDimension } from "@/lib/types";

type View = CampaignDimension | "meta";

function ConnectCta({ site }: { site: string }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed bg-card px-4 py-3">
      <div className="flex items-start gap-3">
        <Megaphone className="mt-0.5 size-5 text-primary" />
        <div>
          <div className="text-sm font-medium">{META.ctaTitle}</div>
          <p className="text-sm text-muted-foreground">{META.ctaBody}</p>
        </div>
      </div>
      <a href={metaConnectUrl(site)} className={buttonVariants({ size: "sm" })}><Link2 />{META.connect}</a>
    </div>
  );
}

export default function CampaignsPage() {
  const f = useFilters();
  const status = useMetaStatus();
  const meta = useMetaCampaigns();
  const hasMeta = !!status.data?.connected || (meta.data?.campaigns.length ?? 0) > 0;
  const [picked, setPicked] = useState<View | null>(null);
  const view: View = picked ?? (hasMeta ? "meta" : "utm_campaign");
  const dimension: CampaignDimension = view === "meta" ? "utm_campaign" : view;
  const query = useCampaigns(dimension);
  const empty = PAGES["/campaigns"].empty;
  const metaReady = status.isSuccess && meta.isSuccess;
  return (
    <PageFrame routeKey="/campaigns" adFilter>
      {metaReady && !hasMeta && f.site && <ConnectCta site={f.site} />}
      <Tabs value={view} onValueChange={(value) => setPicked(value as View)}>
        <TabsList aria-label="Kampanya kırılımı">
          {hasMeta && <TabsTrigger value="meta">{META.viewMeta}</TabsTrigger>}
          {Object.entries(dimensionLabels).map(([key, label]) => <TabsTrigger key={key} value={key}>{label}</TabsTrigger>)}
        </TabsList>
      </Tabs>
      {view === "meta" ? (
        <>
          {meta.isLoading && <TableSkeleton />}
          {meta.isError && <ErrorState error={meta.error} onRetry={() => meta.refetch()} />}
          {meta.data && <MetaTree data={meta.data} />}
        </>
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
