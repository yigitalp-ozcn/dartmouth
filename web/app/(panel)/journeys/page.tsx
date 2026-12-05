"use client";
import { useMemo } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Info, TriangleAlert } from "lucide-react";
import { crossDayWarning } from "@/lib/consent";
import { Layer, Rectangle, ResponsiveContainer, Sankey, Tooltip as RTooltip } from "recharts";
import { PageFrame } from "@/components/page-frame";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/states";
import { useJourneys } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { int, pct } from "@/lib/format";
import { PAGES } from "@/lib/copy";
import { cn } from "@/lib/utils";
import type { JourneyLevel, JourneyNode, Journeys } from "@/lib/types";

const LEVELS: { v: JourneyLevel; label: string }[] = [{ v: "source", label: "Kaynak" }, { v: "campaign", label: "Kampanya" }, { v: "ad", label: "Reklam" }];
const COLUMNS = ["İlk temas", "Son temas", "Sonuç"];
const COLORS = ["#2563eb", "#f97316", "#10b981", "#a855f7", "#0ea5e9", "#ef4444", "#64748b"];
const nodeLine = (n: JourneyNode) => `${int(n.visitors)} kişi · ${n.rate === null ? "—" : pct(n.rate)} · ${int(n.conversions)} dönüşüm`;

function color(n: JourneyNode, order: Map<string, number>) {
  if (n.id === "outcome:converted") return "#10b981";
  if (n.id === "outcome:not_converted") return "#94a3b8";
  if (n.id.endsWith("__other__")) return "#64748b";
  return COLORS[(order.get(n.id.split(":").slice(1).join(":")) ?? 0) % COLORS.length];
}

/** Recharts Sankey with node labels outside the bars: left of the first column, right of the others. */
function Chart({ data, onOpen }: { data: Journeys; onOpen: (n: JourneyNode) => void }) {
  const { nodes, links, order } = useMemo(() => {
    const idx = new Map(data.nodes.map((n, i) => [n.id, i]));
    const keys = [...new Set(data.nodes.filter((n) => n.column < 2).map((n) => n.id.split(":").slice(1).join(":")))];
    return {
      order: new Map(keys.map((k, i) => [k, i])),
      nodes: data.nodes.map((n) => ({ ...n, name: n.label })),
      links: data.links.map((l) => ({ source: idx.get(l.source)!, target: idx.get(l.target)!, value: l.visitors })),
    };
  }, [data]);
  const height = Math.max(380, 46 * Math.max(...[0, 1, 2].map((c) => data.nodes.filter((n) => n.column === c).length)));

  const Node = (p: { x: number; y: number; width: number; height: number; payload: JourneyNode & { name: string } }) => {
    const n = p.payload;
    const left = n.column === 0;
    const tx = left ? p.x - 8 : p.x + p.width + 8;
    const cy = p.y + p.height / 2;
    return (
      <Layer>
        <g data-testid="journey-node" data-node={n.id} role="button" aria-label={`${n.label}: ${nodeLine(n)}`} className="cursor-pointer"
          opacity={n.low_data ? 0.55 : 1} onClick={() => onOpen(n)}>
          <Rectangle x={p.x} y={p.y} width={p.width} height={Math.max(p.height, 2)} fill={color(n, order)} radius={2} />
          <text x={tx} y={cy - 4} textAnchor={left ? "end" : "start"} className="fill-foreground text-[12px] font-medium"
            stroke="var(--card)" strokeWidth={4} paintOrder="stroke">{n.label}{n.low_data ? " · Az veri" : ""}</text>
          <text x={tx} y={cy + 11} textAnchor={left ? "end" : "start"} className="fill-muted-foreground text-[11px] tabular-nums"
            stroke="var(--card)" strokeWidth={4} paintOrder="stroke">{nodeLine(n)}</text>
        </g>
      </Layer>
    );
  };

  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <Sankey data={{ nodes, links }} nodeWidth={12} nodePadding={26} iterations={64} margin={{ top: 8, bottom: 8, left: 220, right: 230 }}
          link={{ stroke: "var(--primary)", strokeOpacity: 0.16 }} node={Node as never}>
          <RTooltip formatter={(v) => `${int(Number(v))} kişi`} contentStyle={{ borderRadius: 8, fontSize: 12, border: "1px solid var(--border)", background: "var(--popover)", color: "var(--popover-foreground)" }} />
        </Sankey>
      </ResponsiveContainer>
    </div>
  );
}

export default function JourneysPage() {
  const f = useFilters();
  const router = useRouter();
  const sp = useSearchParams();
  const level = (LEVELS.find((l) => l.v === sp.get("level"))?.v ?? "source") as JourneyLevel;
  const q = useJourneys(level);
  const d = q.data;
  const warn = crossDayWarning(f.siteObj?.consent_mode);
  const open = (n: JourneyNode) => router.push(f.href("/sessions", { journey: n.id, level, node_label: `${COLUMNS[n.column]}: ${n.label}` }, { keepAd: false }));

  return (
    <PageFrame routeKey="/journeys">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <div role="group" aria-label="Düzey" className="inline-flex rounded-lg bg-muted p-0.5">
            {LEVELS.map((l) => (
              <button key={l.v} type="button" aria-pressed={level === l.v} onClick={() => router.replace(f.href("/journeys", { level: l.v === "source" ? null : l.v }), { scroll: false })}
                className={cn("rounded-md px-3 py-1 text-sm transition", level === l.v ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>{l.label}</button>
            ))}
          </div>
          {d?.goal && <span className="text-sm text-muted-foreground">Hedef: <span className="font-medium text-foreground">{d.goal.name}</span></span>}
          {d && <span className="ml-auto text-sm tabular-nums text-muted-foreground">{int(d.total_visitors)} ziyaretçi · {int(d.converted)} dönüştü</span>}
        </div>
        {f.siteObj?.consent_mode !== "daily" && <p data-testid="journey-note" className="flex items-start gap-2 rounded-lg border bg-card px-3 py-2 text-sm text-muted-foreground">
          <Info className="mt-0.5 size-4 shrink-0" />Aynı kişinin farklı günlerdeki ziyaretleri birleştirilir. Ziyaretçi kimliği tarayıcıda saklanır; farklı cihazlar ayrı kişi sayılır.
        </p>}
        {warn && (
          <p data-testid="cross-day-warning" className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
            <TriangleAlert className="mt-0.5 size-4 shrink-0" />{warn} (Ayarlar &gt; Gizlilik &gt; Onay modu)
          </p>
        )}
        {q.isLoading && <CardSkeleton className="h-96" />}
        {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
        {d && d.total_visitors === 0 && <EmptyState title={PAGES["/journeys"].empty.title} body={PAGES["/journeys"].empty.body} className="py-12" />}
        {d && d.total_visitors > 0 && (
          <section className="rounded-xl border bg-card p-4 shadow-sm">
            <div className="mb-1 grid grid-cols-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {COLUMNS.map((c, i) => <span key={c} className={cn(i === 0 ? "pl-[150px]" : i === 1 ? "text-center" : "pr-[60px] text-right")}>{c}</span>)}
            </div>
            <Chart data={d} onOpen={open} />
            <p className="mt-2 text-xs text-muted-foreground">Çizgi kalınlığı ziyaretçi sayısıdır. Bir düğüme tıklayınca o ziyaretçilerin oturumları açılır. Payı %3&apos;ün altındaki kanallar “Diğer” altında birleşir.</p>
          </section>
        )}
      </div>
    </PageFrame>
  );
}
