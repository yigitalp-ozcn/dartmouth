"use client";
import { MetaConnectionCard } from "@/components/meta/connection-card";
import { LinkCheckTable } from "@/components/meta/link-check";
import { useMetaStatus } from "@/lib/api";
import { META } from "@/lib/copy";
import { useFilters } from "@/lib/filters";

export function MetaTab() {
  const f = useFilters();
  const status = useMetaStatus(f.site);
  if (!f.site) return null;
  return (
    <div className="space-y-4">
      <MetaConnectionCard siteId={f.site} />
      {status.data?.account && (
        <section className="space-y-3 rounded-xl border bg-card p-5 shadow-sm">
          <div>
            <h2 className="text-base font-semibold">{META.linkTitle}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{META.linkHint}</p>
          </div>
          <LinkCheckTable siteId={f.site} />
        </section>
      )}
    </div>
  );
}
