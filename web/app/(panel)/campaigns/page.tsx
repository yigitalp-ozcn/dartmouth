"use client";
import { useState } from "react";
import { CampaignTable, dimensionLabels } from "@/components/ad-filter";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/states";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCampaigns } from "@/lib/api";
import { PAGES } from "@/lib/copy";
import type { CampaignDimension } from "@/lib/types";

export default function CampaignsPage() {
  const [dimension, setDimension] = useState<CampaignDimension>("utm_campaign");
  const query = useCampaigns(dimension);
  const empty = PAGES["/campaigns"].empty;
  return (
    <PageFrame routeKey="/campaigns" adFilter>
      <Tabs value={dimension} onValueChange={(value) => setDimension(value as CampaignDimension)}>
        <TabsList aria-label="Kampanya kırılımı">
          {Object.entries(dimensionLabels).map(([key, label]) => <TabsTrigger key={key} value={key}>{label}</TabsTrigger>)}
        </TabsList>
      </Tabs>
      {query.isLoading && <TableSkeleton />}
      {query.isError && <ErrorState error={query.error} onRetry={() => query.refetch()} />}
      {query.data && (query.data.rows.length
        ? <CampaignTable dimension={dimension} rows={query.data.rows} />
        : <EmptyState title={empty.title} body={empty.body} />)}
    </PageFrame>
  );
}
