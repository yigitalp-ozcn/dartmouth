"use client";
import { AdFilter } from "@/components/ad-filter";
import { AgentBar } from "@/components/agent-bar";
import { PageHeader } from "@/components/page-header";
import { PAGES } from "@/lib/copy";

/** Standard frame for panel pages: PageHeader (copy.ts PAGES[routeKey]) + AgentBar + children. */
export function PageFrame({ routeKey, title, description, actions, adFilter, agentPage, agentPath, showAgentBar = true, children }: {
  routeKey: string; title?: string; description?: string; actions?: React.ReactNode; adFilter?: boolean; agentPage?: string; agentPath?: string; showAgentBar?: boolean; children?: React.ReactNode;
}) {
  const p = PAGES[routeKey];
  return (
    <>
      <PageHeader title={title ?? p.title} description={description ?? p.description} actions={<>{adFilter && <AdFilter />}{actions}</>} />
      {showAgentBar && <AgentBar page={agentPage} path={agentPath} />}
      {children}
    </>
  );
}
