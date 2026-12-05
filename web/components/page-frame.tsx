"use client";
import { AdFilter } from "@/components/ad-filter";
import { PageHeader } from "@/components/page-header";
import { PAGES } from "@/lib/copy";

export function PageFrame({ routeKey, title, description, actions, adFilter, children }: {
  routeKey: string; title?: string; description?: string; actions?: React.ReactNode; adFilter?: boolean; children?: React.ReactNode;
}) {
  const p = PAGES[routeKey];
  return (
    <>
      <PageHeader title={title ?? p.title} description={description ?? p.description} actions={<>{adFilter && <AdFilter />}{actions}</>} />
      {children}
    </>
  );
}
