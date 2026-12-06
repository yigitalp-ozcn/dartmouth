"use client";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, Loader2 } from "lucide-react";
import { AUTH } from "@/lib/copy";
import { LANDING } from "@/lib/landing-copy";
import { cn } from "@/lib/utils";

const INPUT = "mt-1.5 h-11 w-full rounded-xl border border-zinc-200 bg-white px-3.5 text-sm text-zinc-900 outline-none transition placeholder:text-zinc-400 focus:border-brand focus:ring-2 focus:ring-brand/20";

/** Only same-site relative paths: never redirect to another origin after login. */
export function safeNext(raw: string | null) {
  return raw && raw.startsWith("/") && !raw.startsWith("//") && !raw.startsWith("/\\") ? raw : "/dashboard";
}

async function detail(r: Response, fallback: string) {
  const j = await r.json().catch(() => null);
  return typeof j?.detail === "string" ? j.detail : fallback;
}

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const sp = useSearchParams();
  const [admin, setAdmin] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";
  const plan = LANDING.pricing.plans.find((p) => p.key === sp.get("plan"));
  const next = safeNext(sp.get("next"));
  const other = `${signup ? "/login" : "/signup"}${sp.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setError(null);
    try {
      const body = signup ? { name: f.name, email: f.email, password: f.password }
        : admin ? { password: f.password } : { email: f.email, password: f.password };
      const r = await fetch(signup ? "/api/auth/signup" : "/api/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (r.ok) { window.location.assign(next); return; }
      setError(r.status === 429 ? AUTH.tooMany : r.status === 401 ? (admin ? AUTH.wrong : AUTH.wrongCredentials) : await detail(r, AUTH.failed));
    } catch {
      setError(AUTH.failed);
    }
    setBusy(false);
  }

  return (
    <div>
      <h1 className="text-3xl font-bold tracking-tight">{signup ? AUTH.signupTitle : AUTH.loginTitle}</h1>
      <p className="mt-2 text-zinc-500">{signup ? AUTH.signupLead : AUTH.loginLead}</p>
      {signup && plan && (
        <p className="mt-4 inline-flex rounded-full border border-orange-200 bg-orange-50 px-3 py-1 text-xs font-medium text-brand-deep">{LANDING.pricing.eyebrow}: {plan.name}</p>
      )}
      <form onSubmit={submit} className="mt-8 space-y-4">
        {signup && (
          <label className="block text-sm font-medium text-zinc-700">{AUTH.name}
            <input name="name" required maxLength={120} autoComplete="name" autoFocus className={INPUT} />
          </label>
        )}
        {!admin && (
          <label className="block text-sm font-medium text-zinc-700">{AUTH.email}
            <input name="email" type="email" required maxLength={254} autoComplete="email" autoFocus={!signup} className={INPUT} />
          </label>
        )}
        <label className="block text-sm font-medium text-zinc-700">{admin ? AUTH.password : AUTH.passwordLabel}
          <input name="password" type="password" required minLength={signup ? 8 : undefined} maxLength={200} autoFocus={admin}
            autoComplete={signup ? "new-password" : "current-password"} className={INPUT} />
          {signup && <span className="mt-1 block text-xs font-normal text-zinc-400">{AUTH.passwordHint}</span>}
        </label>
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        <button type="submit" disabled={busy}
          className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-brand to-brand-soft text-sm font-medium text-white shadow-[0_6px_24px_rgba(255,74,0,0.3)] transition hover:brightness-110 disabled:opacity-60">
          {busy ? <Loader2 className="size-4 animate-spin" /> : null}
          {signup ? AUTH.signupSubmit : AUTH.loginSubmit}
          {!busy && <ArrowRight className="size-4" />}
        </button>
        {signup && <p className="text-xs leading-relaxed text-zinc-400">{AUTH.terms}</p>}
      </form>
      <p className="mt-8 text-sm text-zinc-500">
        {signup ? AUTH.haveAccount : AUTH.noAccount}{" "}
        <Link href={other} className="font-medium text-brand hover:underline">{signup ? AUTH.toLogin : AUTH.toSignup}</Link>
      </p>
      {!signup && (
        <button type="button" onClick={() => { setAdmin((v) => !v); setError(null); }}
          className={cn("mt-3 text-xs text-zinc-400 underline-offset-4 hover:text-zinc-600 hover:underline")}>
          {admin ? AUTH.accountToggle : AUTH.adminToggle}
        </button>
      )}
    </div>
  );
}
