"use client";
import { Fragment, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, Info, ImageOff } from "lucide-react";
import { LinkStatusBadge } from "@/components/meta/link-check";
import { useFilters } from "@/lib/filters";
import { META } from "@/lib/copy";
import { int, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MetaCampaigns, MetaMetrics } from "@/lib/types";

const COLS: { key: keyof MetaMetrics; label: string; kind: "money" | "int" | "pct" }[] = [
  { key: "spend", label: META.colSpend, kind: "money" },
  { key: "impressions", label: META.colImpressions, kind: "int" },
  { key: "inline_link_clicks", label: META.colLinkClicks, kind: "int" },
  { key: "sessions", label: META.colSessions, kind: "int" },
  { key: "click_to_site", label: META.colClickToSite, kind: "pct" },
  { key: "goal_sessions", label: META.colGoals, kind: "int" },
  { key: "cvr", label: META.colCvr, kind: "pct" },
  { key: "cost_per_session", label: META.colCps, kind: "money" },
  { key: "cost_per_goal", label: META.colCpg, kind: "money" },
];

function Cells({ m, currency }: { m: MetaMetrics; currency: string | null }) {
  return <>{COLS.map((c) => {
    const v = m[c.key] as number | null;
    return <td key={c.key} className="whitespace-nowrap px-3 py-2 text-right tabular-nums">
      {c.kind === "money" ? money(v, currency) : c.kind === "pct" ? pct(v) : int(v)}
    </td>;
  })}</>;
}

function Thumb({ src }: { src: string | null }) {
  if (!src) return <span className="flex size-8 shrink-0 items-center justify-center rounded border bg-muted"><ImageOff className="size-3.5 text-muted-foreground" /></span>;
  // eslint-disable-next-line @next/next/no-img-element -- Meta CDN / store URLs, not optimizable assets
  return <img src={src} alt="" className="size-8 shrink-0 rounded border object-cover" loading="lazy" />;
}

function Note({ children }: { children: React.ReactNode }) {
  return <p className="flex items-start gap-1.5 text-xs text-muted-foreground"><Info className="mt-0.5 size-3.5 shrink-0" />{children}</p>;
}

export function MetaTree({ data }: { data: MetaCampaigns }) {
  const f = useFilters();
  const [open, setOpen] = useState<Set<string>>(() => new Set(data.campaigns.slice(0, 1).map((c) => `c:${c.id}`)));
  const toggle = (k: string) => setOpen((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const cur = data.currency;
  const label = (name: string | null, id: string | null) => name ?? id ?? "—";

  return (
    <div className="space-y-4">
      {!data.connected && <Note>{META.disconnectedNote}</Note>}
      {!data.cost_available && <Note>{META.costHidden}</Note>}
      {data.timezone_name && <Note>{META.tzNote(data.timezone_name)}</Note>}

      <div className="overflow-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
            <tr>
              <th className="min-w-64 px-3 py-2.5 text-left font-medium">{META.colName}</th>
              {COLS.map((c) => <th key={c.key} className="px-3 py-2.5 text-right font-medium">{c.label}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.campaigns.length === 0 && <tr><td colSpan={COLS.length + 1} className="py-10 text-center text-muted-foreground">{META.noRows}</td></tr>}
            {data.campaigns.map((c) => {
              const ck = `c:${c.id}`;
              return (
                <Fragment key={ck}>
                  <tr className="bg-muted/20 font-medium">
                    <td className="px-3 py-2">
                      <button type="button" onClick={() => toggle(ck)} aria-expanded={open.has(ck)} className="inline-flex items-center gap-1.5 text-left hover:text-primary">
                        {open.has(ck) ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}{label(c.name, c.id)}
                      </button>
                    </td>
                    <Cells m={c} currency={cur} />
                  </tr>
                  {open.has(ck) && c.adsets.map((s) => {
                    const sk = `s:${c.id}:${s.id}`;
                    return (
                      <Fragment key={sk}>
                        <tr>
                          <td className="py-2 pr-3 pl-8">
                            <button type="button" onClick={() => toggle(sk)} aria-expanded={open.has(sk)} className="inline-flex items-center gap-1.5 text-left hover:text-primary">
                              {open.has(sk) ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}{label(s.name, s.id)}
                            </button>
                          </td>
                          <Cells m={s} currency={cur} />
                        </tr>
                        {open.has(sk) && s.ads.map((a) => (
                          <tr key={a.id} className="text-[13px]">
                            <td className="py-2 pr-3 pl-14">
                              <div className="flex items-center gap-2">
                                <Thumb src={a.thumbnail_url} />
                                <div className="min-w-0">
                                  <Link href={f.href("/sessions", { ad_id: a.id })} className="block truncate font-medium hover:text-primary hover:underline">{label(a.name, a.id)}</Link>
                                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                                    <span className="font-mono">{a.id}</span>
                                    {a.link_status !== "ok" && <LinkStatusBadge status={a.link_status} />}
                                  </div>
                                </div>
                              </div>
                            </td>
                            <Cells m={a} currency={cur} />
                          </tr>
                        ))}
                      </Fragment>
                    );
                  })}
                </Fragment>
              );
            })}
          </tbody>
          {data.totals && data.campaigns.length > 0 && (
            <tfoot className="border-t-2 font-semibold">
              <tr><td className="px-3 py-2">{META.total}</td><Cells m={data.totals} currency={cur} /></tr>
            </tfoot>
          )}
        </table>
      </div>

      {data.weak.length > 0 && (
        <SmallTable title={META.weakTitle} hint={META.weakHint} head={META.colCampaign}
          rows={data.weak.map((w) => ({ key: w.campaign_id, label: w.campaign_name, href: f.href("/sessions", { utm_campaign: w.campaign_name, missing: "ad_id" }), ...w }))} />
      )}
      {data.unmatched.length > 0 && (
        <SmallTable title={META.unmatchedTitle} hint={META.unmatchedHint} head={META.colAd}
          rows={data.unmatched.map((u) => ({ key: u.ad_id, label: u.ad_id, href: f.href("/sessions", { ad_id: u.ad_id }), mono: true, ...u }))} />
      )}
    </div>
  );
}

function SmallTable({ title, hint, head, rows }: {
  title: string; hint: string; head: string;
  rows: { key: string; label: string; href: string; mono?: boolean; sessions: number; goal_sessions: number; cvr: number }[];
}) {
  return (
    <section className="space-y-2">
      <div>
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </div>
      <div className="overflow-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead className="text-xs text-muted-foreground"><tr>
            <th className="px-3 py-2 text-left font-medium">{head}</th>
            <th className="px-3 py-2 text-right font-medium">{META.colSessions}</th>
            <th className="px-3 py-2 text-right font-medium">{META.colGoals}</th>
            <th className="px-3 py-2 text-right font-medium">{META.colCvr}</th>
          </tr></thead>
          <tbody className="divide-y">
            {rows.map((r) => (
              <tr key={r.key}>
                <td className="px-3 py-2"><Link href={r.href} className={cn("hover:text-primary hover:underline", r.mono && "font-mono text-xs")}>{r.label}</Link></td>
                <td className="px-3 py-2 text-right tabular-nums">{int(r.sessions)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{int(r.goal_sessions)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(r.cvr)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
