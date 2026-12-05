"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Loader2, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AUTH, BRAND } from "@/lib/copy";

/** Only same-site relative paths: never redirect to another origin after login. */
function safeNext(raw: string | null) {
  return raw && raw.startsWith("/") && !raw.startsWith("//") && !raw.startsWith("/\\") ? raw : "/";
}

function LoginForm() {
  const sp = useSearchParams();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) });
      if (r.ok) { window.location.assign(safeNext(sp.get("next"))); return; }
      setError(r.status === 401 ? AUTH.wrong : AUTH.failed);
    } catch {
      setError(AUTH.failed);
    }
    setBusy(false);
  }
  return (
    <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border bg-card p-7 shadow-sm">
      <div className="flex items-center gap-2 text-sm font-semibold">
        <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground"><Lock className="size-4" /></span>{BRAND}
      </div>
      <h1 className="text-xl font-semibold tracking-tight">{AUTH.title}</h1>
      <label className="block text-sm font-medium">{AUTH.password}
        <Input type="password" autoFocus autoComplete="current-password" className="mt-1.5 h-9" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <Button type="submit" className="w-full" disabled={!password || busy}>{busy && <Loader2 className="animate-spin" />}{AUTH.submit}</Button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-zinc-50 p-6 dark:bg-background">
      <Suspense><LoginForm /></Suspense>
    </main>
  );
}
