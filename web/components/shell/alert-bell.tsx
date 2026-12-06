"use client";
import { useState } from "react";
import Link from "next/link";
import { Bell } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useAlerts, useMarkAlertsRead } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ALERTS, ERRORS } from "@/lib/copy";
import { ago, int, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AlertItem } from "@/lib/types";

const num = (v: unknown) => (typeof v === "number" ? v : null);

/** The alert's sentence from its stored numbers only (metrics.md, "Spike alerts"). */
function line(a: AlertItem): string {
  const d = a.data;
  if (a.kind === "error_spike") {
    return ALERTS.errorLine(ERRORS.groupLabel(d as Parameters<typeof ERRORS.groupLabel>[0]), pct(num(d.rate), 1), pct(num(d.baseline), 1), int(num(d.affected)));
  }
  if (a.kind === "frustration_spike") return ALERTS.frustrationLine(pct(num(d.rate), 1), pct(num(d.baseline), 1), int(num(d.affected)));
  if (a.kind === "ad_loss_spike") {
    const cur = typeof d.currency === "string" ? d.currency : null;
    return ALERTS.adLossLine(String(d.ad_name ?? a.key), money(num(d.lost_money), cur), money(num(d.baseline_lost), cur));
  }
  if (a.kind === "pixel") return ALERTS.pixelLine(a.key);
  if (a.kind === "quality_drift") return ALERTS.driftLine(int(num(d.expected_goals)), int(num(d.actual_goals)), int(num(d.sessions)));
  return ALERTS.kinds[a.kind] ?? a.kind;
}

function target(a: AlertItem): [string, Record<string, string | null>] {
  if (a.kind === "error_spike") return ["/errors", {}];
  if (a.kind === "frustration_spike") return ["/sessions", { frustrated: "true" }];
  if (a.kind === "ad_loss_spike") return ["/campaigns", { ad_id: a.key }];
  if (a.kind === "quality_drift") return ["/settings", { tab: "quality" }];
  if (a.kind === "pixel") return ["/campaigns", { meta_tab: "pixel" }];
  return ["/dashboard", {}];
}

export function AlertBell() {
  const f = useFilters();
  const q = useAlerts();
  const read = useMarkAlertsRead();
  const unread = q.data?.unread ?? 0;
  const [open, setOpen] = useState(false);   // following an alert closes the list
  const list = q.data?.alerts ?? [];
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={<Button variant="outline" size="icon" className="relative bg-card" aria-label={unread ? ALERTS.unread(unread) : ALERTS.bell} data-testid="alert-bell" />}>
        <Bell aria-hidden strokeWidth={1.5} className="size-4" />
        {unread > 0 && (
          <span data-testid="alert-unread" className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-semibold tabular-nums text-danger-foreground">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 gap-2 p-3" data-testid="alert-list">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold">{ALERTS.bell}</span>
          {unread > 0 && (
            <button type="button" className="text-xs font-medium text-accent-text hover:underline disabled:opacity-50" disabled={read.isPending}
              onClick={() => read.mutate(undefined)}>{ALERTS.markAll}</button>
          )}
        </div>
        {!list.length && <p className="py-4 text-center text-sm text-muted-foreground">{ALERTS.empty}</p>}
        <ul className="max-h-96 space-y-1 overflow-y-auto">
          {list.map((a) => {
            const [path, extra] = target(a);
            return (
              <li key={a.id}>
                <Link href={f.href(path, extra)} onClick={() => { setOpen(false); if (!a.read_at) read.mutate([a.id]); }}
                  className={cn("block rounded-md px-2 py-1.5 text-sm hover:bg-muted", !a.read_at && "bg-accent-subtle/40")}>
                  <span className="flex items-center gap-1.5 text-xs font-semibold">
                    {!a.read_at && <span aria-hidden className="size-1.5 rounded-full bg-accent" />}
                    {ALERTS.kinds[a.kind] ?? a.kind}
                    <span className="ml-auto font-normal text-muted-foreground">{ago(a.created_at)}</span>
                  </span>
                  <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">{line(a)}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
