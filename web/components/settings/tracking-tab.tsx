"use client";
import { UI, UI2 } from "@/lib/copy";
import Link from "next/link";
import { CheckCircle2, Circle, Mail } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { CardSkeleton, ErrorState } from "@/components/states";
import { useSetup } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { dateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CopyButton } from "./copy-button";
import { SiteBoundaryCard } from "./site-boundary-card";

export function TrackingTab() {
  const f = useFilters();
  const q = useSetup();
  if (q.isLoading) return <CardSkeleton className="h-64" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const s = q.data!;
  const mail = `mailto:?subject=${encodeURIComponent(UI.tracking.mailSubject)}&body=${encodeURIComponent(UI.tracking.mailBody(s.snippet))}`;
  return (
    <div className="space-y-4">
      <section className="space-y-3 rounded-xl border bg-card p-5">
        <div>
          <h2 className="text-base font-semibold">{UI2.trackingCode}</h2>
          <p className="text-sm text-muted-foreground">{UI.tracking.placeA} <code className="rounded bg-muted px-1">&lt;/head&gt;</code> {UI.tracking.placeB}</p>
        </div>
        <pre className="overflow-x-auto rounded-lg border bg-muted/50 p-3 font-mono text-xs leading-relaxed"><code>{s.snippet}</code></pre>
        <div className="flex flex-wrap items-center gap-2">
          <CopyButton text={s.snippet} label={UI2.copyCode} />
          <a href={mail} className={cn(buttonVariants({ variant: "outline", size: "sm" }))}><Mail />{UI.tracking.sendDev}</a>
        </div>
      </section>

      <section className="rounded-xl border bg-card p-5">
        <h2 className="text-base font-semibold">{UI2.installStatus}</h2>
        <p className={cn("mt-1 flex items-center gap-2 text-sm", s.first_event_at ? "text-success" : "text-muted-foreground")}>
          {s.first_event_at ? <><CheckCircle2 className="size-4" />{UI.tracking.working(dateTime(s.first_event_at))}</> : <><Circle className="size-4" />{UI.tracking.notYet}</>}
        </p>
        <ul className="mt-3 divide-y text-sm">
          {s.checklist.map((c) => (
            <li key={c.key} className="flex items-center gap-2 py-2">
              {c.done ? <CheckCircle2 className="size-4 text-success" /> : <Circle className="size-4 text-muted-foreground" />}
              {c.key === "meta" && !c.done ? <Link href={f.href("/settings", { tab: "meta" })} className="text-accent-text hover:underline">{c.label}</Link>
                : <span className={c.done ? "" : "text-muted-foreground"}>{c.label}</span>}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">Site: <span className="font-mono">{f.site}</span></p>
      </section>
      {f.siteObj && <SiteBoundaryCard key={f.siteObj.id} site={f.siteObj} />}
    </div>
  );
}
