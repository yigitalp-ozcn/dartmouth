"use client";
import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Circle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSetup } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { BRAND } from "@/lib/copy";
import { CardSkeleton, ErrorState } from "@/components/states";

function Setup() {
  const f = useFilters();
  const q = useSetup();
  return (
    <div className="mx-auto max-w-2xl space-y-5 px-6 py-12">
      <Link href={f.href("/")} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{BRAND}</Link>
      <h1 className="text-2xl font-semibold tracking-tight">Kurulum</h1>
      {q.isLoading && <CardSkeleton className="h-48" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <>
          <div className="rounded-xl border bg-card p-4 shadow-sm">
            <div className="mb-2 text-sm font-medium">Takip kodu</div>
            <pre className="overflow-x-auto rounded-lg bg-muted p-3 text-xs">{q.data.snippet}</pre>
            <Button size="sm" variant="outline" className="mt-3" onClick={() => navigator.clipboard.writeText(q.data!.snippet)}>Kopyala</Button>
          </div>
          <ul className="space-y-2 rounded-xl border bg-card p-4 shadow-sm">
            {q.data.checklist.map((c) => (
              <li key={c.key} className="flex items-center gap-2 text-sm">
                {c.done ? <CheckCircle2 className="size-4 text-primary" /> : <Circle className="size-4 text-muted-foreground/60" />}{c.label}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={null}><Setup /></Suspense>;
}
