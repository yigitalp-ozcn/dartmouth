import Link from "next/link";
import { Check } from "lucide-react";
import { geist } from "@/components/landing/fonts";
import { Logo } from "@/components/landing/logo";
import { AUTH } from "@/lib/copy";

/** /login and /signup: landing-style split screen (dark brand panel + white form). */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={`landing ${geist.variable} grid min-h-screen bg-white font-[family-name:var(--font-geist-sans)] text-zinc-900 lg:grid-cols-2`}>
      <aside className="relative hidden overflow-hidden bg-[#050505] p-12 text-white lg:flex lg:flex-col">
        <div aria-hidden className="pointer-events-none absolute top-1/3 left-1/2 h-[600px] w-[600px] -translate-x-1/2 rounded-full bg-brand/15 blur-[140px]" />
        <div aria-hidden className="pointer-events-none absolute bottom-0 left-0 h-[400px] w-[400px] rounded-full bg-amber-500/5 blur-[120px]" />
        <Link href="/" className="relative w-fit"><Logo /></Link>
        <div className="relative my-auto max-w-md">
          <h2 className="text-4xl leading-tight font-bold tracking-tight">{AUTH.sideTitle}</h2>
          <p className="mt-5 text-lg leading-relaxed text-zinc-400">{AUTH.sideBody}</p>
          <ul className="mt-8 space-y-3">
            {AUTH.sidePoints.map((p) => (
              <li key={p} className="flex items-center gap-3 text-zinc-300">
                <span className="flex size-6 items-center justify-center rounded-full bg-brand/20 text-brand-soft"><Check className="size-3.5" strokeWidth={2.5} /></span>{p}
              </li>
            ))}
          </ul>
        </div>
      </aside>
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <div className="flex items-center justify-between">
          <Link href="/" className="lg:hidden"><Logo tone="dark" /></Link>
          <Link href="/" className="ml-auto text-sm text-zinc-500 hover:text-zinc-900">{AUTH.backHome}</Link>
        </div>
        <div className="my-auto w-full max-w-sm self-center py-10">{children}</div>
      </main>
    </div>
  );
}
