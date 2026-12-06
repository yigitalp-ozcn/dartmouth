"use client";
import { WhyButton } from "@/components/agent/agent-sheet";
import { UI, WHY } from "@/lib/copy";
import { Fragment, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Columns3, Info, ImageOff, Clock } from "lucide-react";
import { DeltaLine } from "@/components/delta-badge";
import { LOW_ROW, LowDataMark, RateCell } from "@/components/rate-cell";
import { AdLossSheet } from "@/components/campaigns/ad-loss-sheet";
import { LossRanking, SpendSummary } from "@/components/campaigns/spend-overview";
import { LinkStatusBadge } from "@/components/meta/link-check";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useFilters } from "@/lib/filters";
import { FRUSTRATION, INSIGHTS, META, QUALITY, SPEND, T } from "@/lib/copy";
import { int, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MetaAdRow, MetaCampaigns, MetaMetrics } from "@/lib/types";

type SortKey = "spend" | "impressions" | "inline_link_clicks" | "sessions" | "click_to_site" | "goal_sessions" | "cvr"
  | "cost_per_session" | "cost_per_goal" | "lost_money" | "lost_per_day" | "frustrated_share"
  | "avg_quality" | "qualified_share";
type Sort = { key: SortKey; dir: "asc" | "desc" };
const DEFAULT_SORT: Sort = { key: "lost_money", dir: "desc" };

/** True while a filter Meta cannot split (device, browser, source, missing attribution) is selected. */
export function useSessionOnlyFilter() {
  const f = useFilters();
  const sp = useSearchParams();
  return !!(f.device || sp.get("source") || sp.get("browser") || sp.get("missing"));
}

/** Sort rows by a metric; null values always last, ties by name. */
function sortRows<T extends MetaMetrics & { name: string | null; id: string | null }>(rows: T[], s: Sort): T[] {
  return [...rows].sort((a, b) => {
    const x = a[s.key] ?? null, y = b[s.key] ?? null;
    if (x === null && y === null) return (a.name ?? a.id ?? "").localeCompare(b.name ?? b.id ?? "", "tr");
    if (x === null) return 1;
    if (y === null) return -1;
    if (x !== y) return s.dir === "desc" ? y - x : x - y;
    return (a.name ?? a.id ?? "").localeCompare(b.name ?? b.id ?? "", "tr");
  });
}

type Col = { key: SortKey; label: string; kind: "money" | "int" | "pct" | "loss" | "frustration" | "quality_avg" | "quality_share"; core?: boolean };
/** Core columns fit a laptop screen with the loss next to the spend; "Tüm sütunlar" adds the rest. */
const ALL_COLS: Col[] = [
  { key: "spend", label: META.colSpend, kind: "money", core: true },
  { key: "lost_money", label: INSIGHTS.colLost, kind: "loss", core: true },
  { key: "lost_per_day", label: INSIGHTS.colLostPerDay, kind: "loss", core: true },
  { key: "impressions", label: META.colImpressions, kind: "int" },
  { key: "inline_link_clicks", label: META.colLinkClicks, kind: "int" },
  { key: "sessions", label: META.colSessions, kind: "int", core: true },
  { key: "click_to_site", label: META.colClickToSite, kind: "pct" },
  { key: "goal_sessions", label: META.colGoals, kind: "int", core: true },
  { key: "cvr", label: META.colCvr, kind: "pct", core: true },
  { key: "cost_per_session", label: META.colCps, kind: "money" },
  { key: "cost_per_goal", label: META.colCpg, kind: "money" },
  { key: "frustrated_share", label: FRUSTRATION.frustratedShare, kind: "frustration", core: true },
  { key: "avg_quality", label: QUALITY.avgCol, kind: "quality_avg" },
  { key: "qualified_share", label: QUALITY.sharePctCol, kind: "quality_share", core: true },
];

function Explained({ text, children, className }: { text: string; children: React.ReactNode; className?: string }) {
  return (
    <Tooltip>
      <TooltipTrigger render={<span tabIndex={0} className={cn("cursor-help underline decoration-dotted underline-offset-4", className)} />}>{children}</TooltipTrigger>
      <TooltipContent>{text}</TooltipContent>
    </Tooltip>
  );
}

function LossCell({ m, v, currency, costOk, why }: { m: MetaMetrics; v: number | null; currency: string | null; costOk: boolean; why?: { name: string; view: Record<string, string> } }) {
  if (v === null) {
    const why = !costOk ? INSIGHTS.costHiddenCell : INSIGHTS.status[m.loss_status ?? ""] ?? INSIGHTS.status.low_data;
    return <Explained text={why} className="text-muted-foreground">—</Explained>;
  }
  return (
    <span className={cn(v > 0 && "font-medium text-danger")}>
      {money(v, currency)}
      {m.loss_partial && <Explained text={INSIGHTS.partialHint} className="ml-1 text-[11px] font-normal text-muted-foreground">{INSIGHTS.partial}</Explained>}
      {why && v > 0 && <span className="block"><WhyButton className="-mr-1.5" question={WHY.lost(why.name, money(v, currency))} view={{ column: "lost_money", ...why.view }} /></span>}
    </span>
  );
}

/** Columns that carry a previous-period value (metrics.md, "Lost money", compare=previous). */
const PREV_COLS: Partial<Record<SortKey, { rate?: boolean; invert?: boolean }>> = {
  spend: {}, sessions: {}, goal_sessions: {}, cvr: { rate: true }, lost_money: { invert: true },
};

function Cells({ cols, m, currency, costOk, compare, why }: { cols: Col[]; m: MetaMetrics; currency: string | null; costOk: boolean; compare?: boolean; why?: { name: string; view: Record<string, string> } }) {
  return <>{cols.map((c) => {
    const v = (m[c.key] ?? null) as number | null;
    const pc = compare && m.prev ? PREV_COLS[c.key] : undefined;
    return <td key={c.key} className="whitespace-nowrap px-3 py-2 text-right align-top tabular-nums">
      {c.kind === "loss" ? <LossCell m={m} v={v} currency={currency} costOk={costOk} why={c.key === "lost_money" ? why : undefined} />
        : c.kind === "frustration" ? <span title={FRUSTRATION.frustratedShareHint} data-testid="frustrated-share">
            <RateCell num={m.frustrated_sessions ?? 0} den={m.scored_sessions ?? 0} rate={m.frustrated_share ?? null} lowData={(m.scored_sessions ?? 0) < 30} fade={false} /></span>
        : c.kind === "quality_avg" ? <span title={QUALITY.avgHint} data-testid="avg-quality"
            className={cn((m.quality_scored ?? 0) < 30 && "opacity-60")}>{v === null ? "—" : int(v * 100)}</span>
        : c.kind === "quality_share" ? <span title={QUALITY.shareHint} data-testid="qualified-share">
            <RateCell num={m.qualified_sessions ?? 0} den={m.quality_scored ?? 0} rate={m.qualified_share ?? null} lowData={(m.quality_scored ?? 0) < 30} fade={false} /></span>
        : c.key === "cvr" ? <RateCell num={m.goal_sessions} den={m.sessions} rate={m.cvr} lowData={m.low_data} fade={false} />
          : c.kind === "money" ? money(v, currency) : c.kind === "pct" ? pct(v) : int(v)}
      {pc && m.prev && <DeltaLine cur={v} prev={m.prev[c.key as keyof typeof m.prev]} rate={pc.rate} invert={pc.invert} />}
    </td>;
  })}</>;
}

function NameMark({ m }: { m: MetaMetrics }) {
  return m.low_data ? <LowDataMark className="ml-1.5" /> : null;
}

function HeaderCell({ col, sort, onSort, baseline }: {
  col: Col; sort: Sort; onSort: (k: SortKey) => void; baseline: number | null | undefined;
}) {
  const active = sort.key === col.key;
  const Arrow = sort.dir === "desc" ? ArrowDown : ArrowUp;
  return (
    <th className="px-3 py-2.5 text-right font-medium" aria-sort={active ? (sort.dir === "desc" ? "descending" : "ascending") : "none"}>
      <span className="inline-flex items-center justify-end gap-1">
        {col.key === "lost_money" && (
          <Tooltip>
            <TooltipTrigger render={<button type="button" aria-label={INSIGHTS.lossInfoLabel} className="text-muted-foreground hover:text-foreground" />}>
              <Info className="size-3.5" />
            </TooltipTrigger>
            <TooltipContent className="block max-w-sm space-y-1.5 text-left">
              <p>{INSIGHTS.oneLiner}</p>
              <p className="opacity-80">{INSIGHTS.formula}</p>
              {baseline !== null && baseline !== undefined && <p className="font-medium">{INSIGHTS.baselineNow(pct(baseline, 1))}</p>}
            </TooltipContent>
          </Tooltip>
        )}
        <button type="button" onClick={() => onSort(col.key)} aria-label={INSIGHTS.sortBy(col.label)}
          className={cn("inline-flex items-center gap-1 whitespace-nowrap hover:text-foreground", active && "text-foreground")}>
          {col.label}{active && <Arrow className="size-3" />}
        </button>
      </span>
    </th>
  );
}

function Thumb({ src }: { src: string | null }) {
  if (!src) return <span className="flex size-8 shrink-0 items-center justify-center rounded border bg-muted"><ImageOff className="size-3.5 text-muted-foreground" /></span>;
  // eslint-disable-next-line @next/next/no-img-element -- Meta CDN / store URLs, not optimizable assets
  return <img src={src} alt="" className="size-8 shrink-0 rounded border object-cover" loading="lazy" />;
}

function Note({ children }: { children: React.ReactNode }) {
  return <p className="flex items-start gap-1.5 text-xs text-muted-foreground"><Info className="mt-0.5 size-3.5 shrink-0" />{children}</p>;
}

export function MetaTree({ data, compare, onCompare }: { data: MetaCampaigns; compare?: boolean; onCompare?: (on: boolean) => void }) {
  const f = useFilters();
  const filtered = useSessionOnlyFilter();
  const [sort, setSort] = useState<Sort>(DEFAULT_SORT);
  const [detail, setDetail] = useState<MetaAdRow | null>(null);
  const [allCols, setAllCols] = useState(false);
  const cols = allCols ? ALL_COLS : ALL_COLS.filter((c) => c.core);
  const campaigns = useMemo(() => sortRows(data.campaigns, sort).map((c) => ({
    ...c, adsets: sortRows(c.adsets, sort).map((s) => ({ ...s, ads: sortRows(s.ads, sort) })),
  })), [data.campaigns, sort]);
  const onSort = (key: SortKey) => setSort((s) => (s.key === key ? { key, dir: s.dir === "desc" ? "asc" : "desc" } : { key, dir: "desc" }));
  const [open, setOpen] = useState<Set<string>>(() => new Set(campaigns.slice(0, 1).map((c) => `c:${c.id}`)));
  const toggle = (k: string) => setOpen((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const cur = data.currency;
  const label = (name: string | null, id: string | null) => name ?? id ?? "—";

  return (
    <div className="space-y-4">
      {!data.connected && <Note>{META.disconnectedNote}</Note>}
      {!data.cost_available && filtered && <Note>{META.costHidden}</Note>}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
        {data.partial_today && (
          <span data-testid="meta-partial-today" className="inline-flex items-center gap-1.5 text-warning">
            <Clock className="size-3.5 shrink-0" />{T.metaPartialToday}
          </span>
        )}
        {data.timezone_name && (
          <Explained text={META.tzNote(data.timezone_name, f.siteObj?.timezone)} className="inline-flex items-center gap-1.5">
            <Info className="size-3.5" />{SPEND.tzLabel}
          </Explained>
        )}
        {onCompare && (
          <label className="ml-auto inline-flex cursor-pointer select-none items-center gap-2 text-sm text-foreground">
            <button type="button" role="switch" aria-checked={!!compare} data-testid="meta-compare" onClick={() => onCompare(!compare)}
              className={cn("relative h-5 w-9 rounded-full border transition", compare ? "border-accent bg-accent" : "bg-muted")}>
              <span className={cn("absolute top-0.5 size-3.5 rounded-full bg-background shadow transition-all", compare ? "left-[1.15rem]" : "left-0.5")} />
            </button>
            {T.comparePrev}
          </label>
        )}
      </div>

      <SpendSummary data={data} compare={compare} />
      <LossRanking data={data} onOpen={setDetail} />

      <div className="flex items-center justify-between gap-3 pt-2">
        <h2 className="text-sm font-semibold">{SPEND.tableTitle}</h2>
        <button type="button" onClick={() => setAllCols((v) => !v)} aria-pressed={allCols} data-testid="meta-all-cols"
          className="inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium text-muted-foreground transition hover:bg-muted hover:text-foreground">
          <Columns3 className="size-3.5" />{allCols ? SPEND.fewCols : SPEND.allCols}
        </button>
      </div>
      <div className="overflow-auto rounded-xl border bg-card">
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
            <tr>
              <th className="min-w-64 px-3 py-2.5 text-left font-medium">{META.colName}</th>
              {cols.map((c) => <HeaderCell key={c.key} col={c} sort={sort} onSort={onSort} baseline={data.totals?.baseline_cvr} />)}
            </tr>
          </thead>
          <tbody className="divide-y">
            {campaigns.length === 0 && <tr><td colSpan={cols.length + 1} className="py-10 text-center text-muted-foreground">{META.noRows}</td></tr>}
            {campaigns.map((c) => {
              const ck = `c:${c.id}`;
              return (
                <Fragment key={ck}>
                  <tr className={cn("bg-muted/20 font-medium", c.low_data && LOW_ROW)}>
                    <td className="px-3 py-2">
                      <button type="button" onClick={() => toggle(ck)} aria-expanded={open.has(ck)} className="inline-flex items-center gap-1.5 text-left hover:text-accent-text">
                        {open.has(ck) ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}{label(c.name, c.id)}
                      </button>
                      <NameMark m={c} />
                    </td>
                    <Cells cols={cols} m={c} currency={cur} costOk={data.cost_available} compare={compare} why={{ name: c.name ?? c.id ?? "", view: { campaign_id: c.id ?? "" } }} />
                  </tr>
                  {open.has(ck) && c.adsets.map((s) => {
                    const sk = `s:${c.id}:${s.id}`;
                    return (
                      <Fragment key={sk}>
                        <tr className={cn(s.low_data && LOW_ROW)}>
                          <td className="py-2 pr-3 pl-8">
                            <button type="button" onClick={() => toggle(sk)} aria-expanded={open.has(sk)} className="inline-flex items-center gap-1.5 text-left hover:text-accent-text">
                              {open.has(sk) ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}{label(s.name, s.id)}
                            </button>
                            <NameMark m={s} />
                          </td>
                          <Cells cols={cols} m={s} currency={cur} costOk={data.cost_available} compare={compare} why={{ name: s.name ?? s.id ?? "", view: { adset_id: s.id ?? "" } }} />
                        </tr>
                        {open.has(sk) && s.ads.map((a) => (
                          <tr key={a.id} className={cn("text-[13px]", a.low_data && LOW_ROW)}>
                            <td className="py-2 pr-3 pl-14">
                              <div className="flex items-center gap-2">
                                <Thumb src={a.thumbnail_url} />
                                <div className="min-w-0">
                                  <button type="button" onClick={() => setDetail(a)} title={INSIGHTS.openDetail} className="block max-w-full truncate text-left font-medium hover:text-accent-text hover:underline">{label(a.name, a.id)}</button>
                                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                                    <span className="font-mono">{a.id}</span>
                                    {a.link_status !== "ok" && <LinkStatusBadge status={a.link_status} />}
                                    <NameMark m={a} />
                                  </div>
                                </div>
                              </div>
                            </td>
                            <Cells cols={cols} m={a} currency={cur} costOk={data.cost_available} compare={compare} why={{ name: a.name ?? a.id, view: { ad_id: a.id } }} />
                          </tr>
                        ))}
                      </Fragment>
                    );
                  })}
                </Fragment>
              );
            })}
          </tbody>
          {data.totals && campaigns.length > 0 && (
            <tfoot className="border-t-2 font-semibold">
              <tr><td className="px-3 py-2">{META.total}<NameMark m={data.totals} /></td><Cells cols={cols} m={data.totals} currency={cur} costOk={data.cost_available} compare={compare} why={{ name: UI.allAds, view: { level: "total" } }} /></tr>
            </tfoot>
          )}
        </table>
      </div>

      <AdLossSheet ad={detail} days={data.days} currency={cur} costOk={data.cost_available}
        sessionsHref={detail ? f.href("/sessions", { ad_id: detail.id }) : ""} onClose={() => setDetail(null)} />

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
  rows: { key: string; label: string; href: string; mono?: boolean; sessions: number; goal_sessions: number; cvr: number; low_data: boolean }[];
}) {
  return (
    <section className="space-y-2">
      <div>
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </div>
      <div className="overflow-auto rounded-xl border bg-card">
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
                <td className="px-3 py-2"><Link href={r.href} className={cn("hover:text-accent-text hover:underline", r.mono && "font-mono text-xs")}>{r.label}</Link></td>
                <td className="px-3 py-2 text-right tabular-nums">{int(r.sessions)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{int(r.goal_sessions)}</td>
                <td className="px-3 py-2 text-right"><RateCell num={r.goal_sessions} den={r.sessions} rate={r.cvr} lowData={r.low_data} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
