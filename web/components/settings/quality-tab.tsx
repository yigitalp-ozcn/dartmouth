"use client";
import { useState } from "react";
import { Loader2, RefreshCw, Sparkles } from "lucide-react";
import { AlertBox } from "@/components/alert-box";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { ApiError, useQualityModel, useRetrainQuality } from "@/lib/api";
import { QUALITY } from "@/lib/copy";
import { dateTime, int, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { QualityCalibrationBin, QualityMetrics, QualityModelRow } from "@/lib/types";

const S = QUALITY.settings;
const card = "space-y-3 rounded-xl border bg-card p-5";
const dec = (v: number | null | undefined, d = 3) => (v === null || v === undefined ? "—" : v.toFixed(d).replace(".", ","));

function Metric({ label, hint, value }: { label: string; hint: string; value: string }) {
  return (
    <div className="rounded-lg border p-3" title={hint}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
    </div>
  );
}

/** Predicted vs observed per bin, with the diagonal (one series: the title names it, no legend). */
function CalibrationChart({ bins }: { bins: QualityCalibrationBin[] }) {
  const W = 300, H = 230, P = 46, R = 18;
  const x = (v: number) => P + v * (W - P - R);
  const y = (v: number) => H - P - v * (H - P - 8);
  const pts = bins.filter((b) => b.sessions > 0 && b.predicted !== null && b.observed !== null);
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-sm" role="img" aria-label={S.calibration} data-testid="calibration-chart">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} className="stroke-border" strokeWidth={1} />
          <text x={x(0) - 6} y={y(t) + 3} textAnchor="end" className="fill-muted-foreground text-[9px]">{pct(t, 0)}</text>
          <text x={x(t)} y={H - P + 14} textAnchor="middle" className="fill-muted-foreground text-[9px]">{pct(t, 0)}</text>
        </g>
      ))}
      <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} className="stroke-muted-foreground" strokeWidth={1} strokeDasharray="4 3" />
      <polyline fill="none" className="stroke-accent" strokeWidth={2} points={pts.map((b) => `${x(b.predicted!)},${y(b.observed!)}`).join(" ")} />
      {pts.map((b) => (
        <g key={b.bin}>
          <circle cx={x(b.predicted!)} cy={y(b.observed!)} r={12} fill="transparent">
            <title>{`${S.predicted} ${pct(b.predicted, 1)} · ${S.observed} ${pct(b.observed, 1)} · ${int(b.sessions)} ${S.sessions.toLowerCase()}`}</title>
          </circle>
          <circle cx={x(b.predicted!)} cy={y(b.observed!)} r={4} className="fill-accent stroke-card" strokeWidth={2} pointerEvents="none" />
        </g>
      ))}
      <text x={(x(0) + x(1)) / 2} y={H - 4} textAnchor="middle" className="fill-muted-foreground text-[10px]">{S.predicted}</text>
      <text x={9} y={(y(0) + y(1)) / 2} textAnchor="middle" transform={`rotate(-90 9 ${(y(0) + y(1)) / 2})`} className="fill-muted-foreground text-[10px]">{S.observed}</text>
    </svg>
  );
}

function ActiveModel({ m, sample }: { m: QualityModelRow; sample: boolean }) {
  const met = m.metrics as QualityMetrics;
  const bins = met.calibration ?? [];
  const maxImp = Math.max(...m.importances.map((i) => i.importance), 0) || 1;
  return (
    <>
      <section className={card} data-testid="quality-active">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold">{S.activeVersion}: {m.version}</h3>
          <StatusBadge tone="accent">{S.kind[m.kind ?? ""] ?? m.kind}</StatusBadge>
          {sample && <StatusBadge tone="warning" data-testid="quality-sample">{S.sample}</StatusBadge>}
          <span className="ml-auto text-xs text-muted-foreground">{S.trainedAt} {dateTime(m.created_at)}</span>
        </div>
        {sample && <p className="text-xs text-muted-foreground">{S.sampleHint}</p>}
        <p className="text-sm text-muted-foreground">{S.dataLine(int(m.train_sessions), int(m.train_goals), int(m.test_sessions), int(m.test_goals))}</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Metric label={S.auc} hint={S.aucHint} value={dec(met.auc)} />
          <Metric label={S.prAuc} hint={S.prAucHint} value={dec(met.pr_auc)} />
          <Metric label={S.brier} hint={S.brierHint} value={dec(met.brier, 4)} />
          <Metric label={S.baseRate} hint={S.baseRate} value={pct(met.base_rate, 1)} />
        </div>
      </section>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className={card}>
          <h3 className="text-sm font-semibold">{S.calibration}</h3>
          <p className="text-xs text-muted-foreground">{S.calibrationHint}</p>
          <CalibrationChart bins={bins} />
          <table className="w-full text-xs tabular-nums" data-testid="calibration-table">
            <thead className="text-muted-foreground"><tr>
              <th className="py-1 text-left font-medium">{S.predicted}</th><th className="py-1 text-right font-medium">{S.observed}</th>
              <th className="py-1 text-right font-medium">{S.sessions}</th></tr></thead>
            <tbody>
              {bins.filter((b) => b.sessions > 0).map((b) => (
                <tr key={b.bin} className="border-t"><td className="py-1">{pct(b.lo, 0)}–{pct(b.hi, 0)} · {pct(b.predicted, 1)}</td>
                  <td className="py-1 text-right">{pct(b.observed, 1)}</td><td className="py-1 text-right">{int(b.sessions)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className={card}>
          <h3 className="text-sm font-semibold">{S.importances}</h3>
          <ul className="space-y-1.5" data-testid="quality-importances">
            {m.importances.map((i) => (
              <li key={i.feature} className="grid grid-cols-[minmax(0,11rem)_1fr] items-center gap-2 text-sm">
                <span className="truncate" title={i.label}>{i.label}</span>
                <span className="h-2 rounded-full bg-muted"><span className="block h-2 rounded-full bg-accent" style={{ width: `${(i.importance / maxImp) * 100}%` }} /></span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

export function QualityTab() {
  const q = useQualityModel();
  const retrain = useRetrainQuality();
  const [msg, setMsg] = useState<string | null>(null);
  if (q.isLoading) return <div className="h-40 animate-pulse rounded-xl bg-muted" />;
  if (q.error || !q.data) return <AlertBox tone="danger">{String(q.error ?? "")}</AlertBox>;
  const d = q.data;
  const run = () => {
    setMsg(null);
    retrain.mutate(undefined, {
      onSuccess: (r) => setMsg(S.retrainResult[r.result]),
      onError: (e) => setMsg(e instanceof ApiError && e.status === 403 ? S.retrainForbidden : String(e)),
    });
  };
  return (
    <div className="space-y-4" data-testid="quality-tab">
      <section className={card}>
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="flex items-center gap-2 text-base font-semibold"><Sparkles className="size-4 text-accent" />{S.title}</h2>
            <p className="text-sm text-muted-foreground">{S.intro}</p>
          </div>
          <Button variant="outline" size="sm" onClick={run} disabled={retrain.isPending} data-testid="quality-retrain">
            {retrain.isPending ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
            {retrain.isPending ? S.retraining : S.retrain}
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">{S.mode}:</span>
          <StatusBadge tone={d.mode === "learned" ? "success" : "neutral"} data-testid="quality-mode">{QUALITY.modes[d.mode]}</StatusBadge>
          <span className="text-muted-foreground">{QUALITY.threshold(pct(d.qualified_min, 0))}</span>
        </div>
        <p className="text-xs text-muted-foreground">{d.mode === "learned" ? S.learnedExplain : S.simpleExplain}</p>
        {msg && <p className="text-sm" role="status" data-testid="quality-retrain-msg">{msg}</p>}
      </section>

      {!d.progress.eligible && (
        <section className={card} data-testid="quality-progress">
          <h3 className="text-sm font-semibold">{S.progressTitle}</h3>
          <p className="text-sm">{S.progressLine(int(d.progress.missing_sessions), int(d.progress.missing_goals))}</p>
          <p className="text-xs text-muted-foreground">{S.progressHave(int(d.progress.sessions), int(d.progress.min_sessions), int(d.progress.goals), int(d.progress.min_goals))}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {([[d.progress.sessions, d.progress.min_sessions], [d.progress.goals, d.progress.min_goals]] as const).map(([have, need], i) => (
              <span key={i} className="h-2 rounded-full bg-muted"><span className="block h-2 rounded-full bg-accent" style={{ width: `${Math.min(100, (have / need) * 100)}%` }} /></span>
            ))}
          </div>
        </section>
      )}

      {d.active && <ActiveModel m={d.active} sample={d.active.is_sample} />}

      <section className={card}>
        <h3 className="text-sm font-semibold">{S.history}</h3>
        {d.history.length === 0 ? <p className="text-sm text-muted-foreground">{S.noHistory}</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums" data-testid="quality-history">
              <thead className="text-left text-xs text-muted-foreground"><tr>
                <th className="py-1.5 pr-3 font-medium">{S.historyCols.version}</th><th className="py-1.5 pr-3 font-medium">{S.historyCols.date}</th>
                <th className="py-1.5 pr-3 font-medium">{S.historyCols.data}</th><th className="py-1.5 pr-3 font-medium">{S.historyCols.auc}</th>
                <th className="py-1.5 pr-3 font-medium">{S.historyCols.brier}</th><th className="py-1.5 font-medium">{S.historyCols.decision}</th></tr></thead>
              <tbody>
                {d.history.map((h) => {
                  const met = h.metrics as QualityMetrics;
                  return (
                    <tr key={h.version} className="border-t align-top">
                      <td className="py-1.5 pr-3">{h.version}{h.active && <StatusBadge tone="success" className="ml-1.5">{S.activeBadge}</StatusBadge>}</td>
                      <td className="whitespace-nowrap py-1.5 pr-3">{dateTime(h.created_at)}</td>
                      <td className="whitespace-nowrap py-1.5 pr-3">{int(h.train_sessions + h.test_sessions)} / {int(h.train_goals + h.test_goals)}</td>
                      <td className="py-1.5 pr-3">{dec(met.auc)}</td>
                      <td className="py-1.5 pr-3">{dec(met.brier, 4)}</td>
                      <td className="py-1.5">
                        <span className={cn("font-medium", h.decision === "accepted" ? "text-success" : "text-muted-foreground")} data-testid="quality-decision">
                          {h.decision === "accepted" ? S.accepted : S.rejected}</span>
                        <span className="block max-w-md text-xs text-muted-foreground">{h.reason}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={card}>
          <h3 className="text-sm font-semibold">{S.simpleRules}</h3>
          <p className="text-xs text-muted-foreground">{S.simpleBase(d.simple_base)}</p>
          <ul className="space-y-1 text-sm">
            {d.simple_rules.map((r) => (
              <li key={r.key} className="flex justify-between gap-3"><span>{r.label}</span>
                <span className={cn("tabular-nums font-medium", r.points > 0 ? "text-success" : "text-danger")}>{r.points > 0 ? `+${r.points}` : `−${Math.abs(r.points)}`}</span></li>
            ))}
          </ul>
        </section>
        <section className={card}>
          <h3 className="text-sm font-semibold">{S.features}</h3>
          {(["behaviour", "context"] as const).map((g) => (
            <div key={g}>
              <div className="mt-1 text-xs font-medium text-muted-foreground">{S.featureGroups[g]}</div>
              <ul className="text-sm">
                {d.features.filter((x) => x.group === g).map((x) => <li key={x.key} title={x.definition}>{x.label} <span className="text-xs text-muted-foreground">— {x.definition}</span></li>)}
              </ul>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
