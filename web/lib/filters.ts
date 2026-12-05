"use client";
import { useCallback, useMemo } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { format, subDays } from "date-fns";
import { useSites } from "./client";
import type { Device, Site } from "./types";

export const FILTER_KEYS = ["site", "from", "to", "ad_id", "device", "goal"] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
/** Page-level URL state that is not a shared filter (e.g. the Meta tree's compare switch). */
export type PageKey = "compare";

export const iso = (d: Date) => format(d, "yyyy-MM-dd");

export function defaultRange(days = 14) {
  const to = new Date();
  return { from: iso(subDays(to, days - 1)), to: iso(to) };
}

export interface Filters {
  /** resolved site id ("" while sites are loading) */
  site: string;
  siteObj: Site | undefined;
  sites: Site[];
  from: string;
  to: string;
  adId: string | null;
  device: Device | null;
  goal: string | null;
  /** true once a site id is known; hooks should be `enabled: ready` */
  ready: boolean;
  /** update URL filters; pass null/"" to clear */
  set: (patch: Partial<Record<FilterKey | PageKey, string | null>>) => void;
  /** build a link to another page that keeps global filters (+ extra params) */
  href: (path: string, extra?: Record<string, string | null | undefined>, opts?: { keepAd?: boolean }) => string;
  /** URLSearchParams with the common params for GET /api/* */
  params: () => URLSearchParams;
}

export function useFilters(): Filters {
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const sitesQ = useSites();
  const sites = useMemo(() => sitesQ.data ?? [], [sitesQ.data]);

  const siteParam = sp.get("site");
  const site = sites.find((s) => s.id === siteParam)?.id ?? sites[0]?.id ?? "";
  const siteObj = sites.find((s) => s.id === site);
  const def = useMemo(() => defaultRange(14), []);
  const from = sp.get("from") || def.from;
  const to = sp.get("to") || def.to;
  const adId = sp.get("ad_id");
  const device = (sp.get("device") as Device | null) || null;
  const goal = sp.get("goal");

  const set = useCallback(
    (patch: Partial<Record<FilterKey | PageKey, string | null>>) => {
      const next = new URLSearchParams(sp.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v === null || v === undefined || v === "") next.delete(k);
        else next.set(k, v);
      }
      if ("site" in patch) {
        for (const key of ["goal", "ad_id", "source", "browser", "utm_campaign", "missing", "page"]) next.delete(key);
      }
      if ("device" in patch || "ad_id" in patch) next.delete("page");
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [sp, router, pathname],
  );

  const href = useCallback(
    (path: string, extra?: Record<string, string | null | undefined>, opts?: { keepAd?: boolean }) => {
      const next = new URLSearchParams();
      for (const k of FILTER_KEYS) {
        if (k === "ad_id" && opts?.keepAd === false) continue;
        const v = sp.get(k);
        if (v) next.set(k, v);
      }
      if (extra) for (const [k, v] of Object.entries(extra)) {
        if (v === null || v === undefined || v === "") next.delete(k);
        else next.set(k, v);
      }
      const qs = next.toString();
      return qs ? `${path}?${qs}` : path;
    },
    [sp],
  );

  const params = useCallback(() => {
    const p = new URLSearchParams();
    p.set("site", site);
    p.set("from", from);
    p.set("to", to);
    if (adId) p.set("ad_id", adId);
    if (device) p.set("device", device);
    if (goal) p.set("goal", goal);
    return p;
  }, [site, from, to, adId, device, goal]);

  return { site, siteObj, sites, from, to, adId, device, goal, ready: !!site, set, href, params };
}
