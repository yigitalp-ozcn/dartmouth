"use client";
import Link from "next/link";
import { Info } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { useFilters } from "@/lib/filters";
import { T } from "@/lib/copy";

export function SampleBand() {
  const f = useFilters();
  if (!f.siteObj?.is_sample) return null;
  return (
    <div className="flex items-center justify-between gap-3 border-b bg-accent px-6 py-2 text-sm text-accent-foreground">
      <span className="flex items-center gap-2"><Info className="size-4 shrink-0" />{T.sampleBand}</span>
      <Link href={f.href("/setup")} className={buttonVariants({ size: "sm" })}>{T.sampleCta}</Link>
    </div>
  );
}
