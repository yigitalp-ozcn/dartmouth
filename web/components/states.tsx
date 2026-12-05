"use client";
import Link from "next/link";
import { AlertTriangle, Inbox } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { T } from "@/lib/copy";

export function EmptyState({ title, body, cta, href, onClick, icon, className }: {
  title: string; body?: string; cta?: string; href?: string; onClick?: () => void; icon?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border border-dashed bg-card px-6 py-14 text-center", className)}>
      <div className="mb-3 flex size-10 items-center justify-center rounded-full bg-accent text-accent-foreground">{icon ?? <Inbox className="size-5" />}</div>
      <h3 className="text-base font-semibold">{title}</h3>
      {body && <p className="mt-1 max-w-md text-sm text-muted-foreground">{body}</p>}
      {cta && href && <Link href={href} className={cn(buttonVariants(), "mt-4")}>{cta}</Link>}
      {cta && !href && onClick && <Button className="mt-4" onClick={onClick}>{cta}</Button>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error?: unknown; onRetry?: () => void; className?: string }) {
  const msg = error instanceof Error && error.message ? error.message : T.errorBody;
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border bg-card px-6 py-12 text-center", className)}>
      <div className="mb-3 flex size-10 items-center justify-center rounded-full bg-red-50 text-red-600 dark:bg-red-500/15"><AlertTriangle className="size-5" /></div>
      <h3 className="text-base font-semibold">{T.errorTitle}</h3>
      <p className="mt-1 max-w-md text-sm text-muted-foreground">{msg}</p>
      {onRetry && <Button variant="outline" className="mt-4" onClick={onRetry}>{T.retry}</Button>}
    </div>
  );
}

export function CardSkeleton({ className }: { className?: string }) {
  return <Skeleton className={cn("h-28 rounded-xl", className)} />;
}
export function KpiSkeletons({ n = 3 }: { n?: number }) {
  return <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>{Array.from({ length: n }, (_, i) => <CardSkeleton key={i} />)}</div>;
}
export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return <div className="space-y-2 rounded-xl border bg-card p-4">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-9" />)}</div>;
}
export function PageSkeleton() {
  return <div className="space-y-4"><KpiSkeletons /><CardSkeleton className="h-72" /><TableSkeleton /></div>;
}
