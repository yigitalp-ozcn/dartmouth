"use client";
import { useMemo, useState } from "react";
import { Plus, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUpdateSite } from "@/lib/api";
import { AUTOMATIC_DOMAIN_LABEL, UI, UI2 } from "@/lib/copy";
import { dateTime, int } from "@/lib/format";
import type { Site } from "@/lib/types";
import { NATIVE_SELECT } from "@/components/field-classes";
import { cn } from "@/lib/utils";

const COMMON_TZ = ["Europe/Istanbul", "Europe/Berlin", "Europe/London", "Europe/Amsterdam", "America/New_York", "UTC"];

function allZones(): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (k: string) => string[] };
  const list = intl.supportedValuesOf?.("timeZone") ?? [];
  return [...new Set([...COMMON_TZ, ...list])];
}

/** Allowed domains (api.md, "Site boundary") and the timezone days are cut in. */
export function SiteBoundaryCard({ site }: { site: Site }) {
  const update = useUpdateSite();
  const [domains, setDomains] = useState<string[]>(site.extra_domains);
  const [draft, setDraft] = useState("");
  const [tz, setTz] = useState(site.timezone);
  const zones = useMemo(() => allZones(), []);
  const dirty = tz !== site.timezone || domains.join(",") !== site.extra_domains.join(",");
  const add = () => {
    const v = draft.trim();
    if (v && !domains.includes(v)) setDomains([...domains, v]);
    setDraft("");
  };
  const save = () => update.mutate({ id: site.id, extra_domains: domains, timezone: tz }, {
    onSuccess: (s) => { setDomains(s.extra_domains); setTz(s.timezone); },
  });
  const error = update.error ? UI.boundary.saveError : null;

  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><ShieldCheck className="size-4 text-accent" />{UI.boundary.title}</h2>
        <p className="text-sm text-muted-foreground">
          {UI.boundary.body}
        </p>
      </div>
      <ul className="flex flex-wrap gap-2">
        <li className="inline-flex h-8 items-center rounded-lg border bg-muted/50 px-2.5 font-mono text-sm">{site.domain}<span className="ml-2 font-sans text-xs text-muted-foreground">{UI.boundary.main}</span></li>
        {(site.automatic_domains ?? []).map((d) => <li key={`automatic:${d}`} data-testid="automatic-domain" className="inline-flex min-h-8 max-w-full flex-wrap items-center rounded-lg border bg-muted/50 px-2.5 font-mono text-sm break-all">{d}<span className="ml-2 font-sans text-xs text-muted-foreground">{AUTOMATIC_DOMAIN_LABEL}</span></li>)}
        {domains.map((d) => (
          <li key={d} className="inline-flex h-8 items-center gap-1 rounded-lg border pl-2.5 pr-1 font-mono text-sm">
            {d}
            <button type="button" aria-label={UI.boundary.remove(d)} onClick={() => setDomains(domains.filter((x) => x !== d))} className="rounded-md p-1 hover:bg-muted"><X className="size-3.5" /></button>
          </li>
        ))}
      </ul>
      <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); add(); }}>
        <Input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={UI.boundary.placeholder} aria-label={UI.boundary.add} />
        <Button type="submit" variant="outline" size="sm" disabled={!draft.trim()}><Plus />{UI2.add}</Button>
      </form>
      <p className="text-sm text-muted-foreground tabular-nums">
        {UI.boundary.rejected} <b className="text-foreground">{int(site.rejected_count)}</b>
        {site.rejected_last_at && UI.boundary.last(dateTime(site.rejected_last_at))}
        {(site.rejected_host_mismatch || site.rejected_foreign_id || site.rate_limited_count) ? <span data-testid="reject-breakdown" className="block text-xs">{UI.boundary.breakdown(int(site.rejected_host_mismatch ?? 0), int(site.rejected_foreign_id ?? 0), int(site.rate_limited_count ?? 0))}</span> : null}
      </p>

      <div className="border-t pt-4">
        <label className="block max-w-md space-y-1.5">
          <span className="text-sm font-semibold">{UI.boundary.timezone}</span>
          <span className="block text-sm text-muted-foreground">{UI.boundary.timezoneBody}</span>
          <select value={tz} onChange={(e) => setTz(e.target.value)}
            className={cn(NATIVE_SELECT, "w-full")}>
            {zones.map((z) => <option key={z} value={z}>{z}</option>)}
          </select>
        </label>
      </div>
      <div className="flex items-center gap-3">
        <Button size="sm" disabled={!dirty || update.isPending} onClick={save}>{UI2.save}</Button>
        {error && <span className="text-sm text-destructive">{error}</span>}
        {update.isSuccess && !dirty && <span className="text-sm text-muted-foreground">{UI2.saved}</span>}
      </div>
    </section>
  );
}
