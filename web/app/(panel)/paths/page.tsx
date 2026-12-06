import { redirect } from "next/navigation";

/** Yollar is a tab of Huni (design.md, "Navigation and controls"): keep every query parameter, add tab=paths. */
export default async function PathsRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const next = new URLSearchParams();
  for (const [k, v] of Object.entries(await searchParams)) {
    for (const one of Array.isArray(v) ? v : v === undefined ? [] : [v]) next.append(k, one);
  }
  next.set("tab", "paths");
  redirect(`/funnel?${next.toString()}`);
}
