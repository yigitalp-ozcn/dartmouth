"use client";
import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";
import { Eyebrow } from "@/components/eyebrow";
import { useFilters } from "@/lib/filters";
import { T } from "@/lib/copy";

export function SampleBand() {
  const f = useFilters();
  if (!f.siteObj?.is_sample) return null;
  return (
    // Gutters match <main> (16px / 32px) so the band lines up with the content.
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b bg-accent-subtle px-4 py-2.5 text-sm lg:px-8">
      <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <Eyebrow dot className="text-accent-text">{T.sampleTag}</Eyebrow>
        <span className="text-muted-foreground">{T.sampleBand}</span>
      </span>
      <Link href="/setup" className={buttonVariants({ size: "sm" })}>{T.sampleCta}</Link>
    </div>
  );
}
