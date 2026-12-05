"use client";
import { AgentBar } from "@/components/agent-bar";
import { AdFilter } from "@/components/ad-filter";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states";
import { PAGES } from "@/lib/copy";
import { useFilters } from "@/lib/filters";

/**
 * Standard frame for every panel page: PageHeader (title/description from copy.ts PAGES[routeKey]) + AgentBar + children.
 * `adFilter` adds the ad chip to the header actions. `agentPage` overrides which suggestions the bar shows.
 */
export function PageFrame({ routeKey, title, description, actions, adFilter, agentPage, children }: {
  routeKey: string; title?: string; description?: string; actions?: React.ReactNode; adFilter?: boolean; agentPage?: string; children?: React.ReactNode;
}) {
  const p = PAGES[routeKey];
  return (
    <>
      <PageHeader title={title ?? p.title} description={description ?? p.description} actions={<>{adFilter && <AdFilter />}{actions}</>} />
      <AgentBar page={agentPage} />
      {children}
    </>
  );
}

/** Placeholder body used until a page is built: the page's single empty state from copy.ts. */
export function PlaceholderPage({ routeKey, adFilter, agentPage }: { routeKey: string; adFilter?: boolean; agentPage?: string }) {
  const f = useFilters();
  const e = PAGES[routeKey].empty;
  return (
    <PageFrame routeKey={routeKey} adFilter={adFilter} agentPage={agentPage}>
      <EmptyState title={e.title} body={e.body} cta={e.cta} href={e.cta ? f.href("/setup") : undefined} />
    </PageFrame>
  );
}
