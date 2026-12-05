import Link from "next/link";
import { ArrowLeft, Compass } from "lucide-react";
import { BRAND, NOT_FOUND } from "@/lib/copy";

export const metadata = { title: `${NOT_FOUND.title} — ${BRAND}` };

/** Turkish 404 for every unmatched URL (renders inside the root layout, so theme and fonts apply). */
export default function NotFound() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="flex max-w-md flex-col items-center gap-4 rounded-xl border bg-card px-8 py-10 text-center shadow-sm">
        <div className="flex size-12 items-center justify-center rounded-2xl bg-accent-subtle text-accent-text"><Compass className="size-6" /></div>
        <div>
          <p className="text-sm font-medium text-muted-foreground">404</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">{NOT_FOUND.title}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{NOT_FOUND.body}</p>
        </div>
        <Link href="/" className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition hover:bg-primary/90">
          <ArrowLeft className="size-4" />{NOT_FOUND.back}
        </Link>
      </div>
    </main>
  );
}
