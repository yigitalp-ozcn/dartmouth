"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Megaphone, PlayCircle, Search } from "lucide-react";
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Button } from "@/components/ui/button";
import { useCampaigns } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { NAV, T, UI } from "@/lib/copy";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const router = useRouter();
  const f = useFilters();
  const campaigns = useCampaigns("utm_campaign");
  const names = (campaigns.data?.rows ?? []).flatMap((r) => r.key === null ? [] : [r.key]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);
  const go = (url: string) => { setOpen(false); setQ(""); router.push(url); };
  type Page = { href: string; label: string; params?: Record<string, string> };
  const groupItems: readonly Page[] = NAV.groups.flatMap((g): readonly Page[] => g.items);
  const pages: Page[] = [...NAV.top, ...groupItems, ...NAV.extra, ...NAV.bottom];
  const sid = q.trim();
  return (
    <>
      <Button variant="outline" className="w-56 justify-between rounded-full bg-card text-muted-foreground" onClick={() => setOpen(true)}>
        <span className="flex items-center gap-2"><Search aria-hidden strokeWidth={1.5} className="size-3.5" />{T.search}</span>
        <kbd className="rounded-md border bg-muted px-1.5 font-mono text-[10px] font-medium">⌘K</kbd>
      </Button>
      <CommandDialog open={open} onOpenChange={setOpen} title={UI.quickSearch} description={T.searchPlaceholder}>
        <Command>
        <CommandInput value={q} onValueChange={setQ} placeholder={T.searchPlaceholder} />
        <CommandList>
          <CommandEmpty>{T.searchEmpty}</CommandEmpty>
          <CommandGroup heading={T.groupPages}>
            {pages.map((p) => <CommandItem key={p.label} value={`sayfa ${p.label}`} onSelect={() => go(f.href(p.href, p.params, { keepAd: false }))}>{p.label}</CommandItem>)}
          </CommandGroup>
          {names.length > 0 && (
            <CommandGroup heading={T.groupCampaigns}>
              {names.map((name) => (
                <CommandItem key={name} value={`kampanya ${name}`} onSelect={() => go(f.href("/sessions", { utm_campaign: name }))}>
                  <Megaphone />{name}
                </CommandItem>
              ))}
            </CommandGroup>
          )}
          {sid.length >= 3 && (
            <CommandGroup heading={T.groupSessions}>
              <CommandItem value={`${sid} oturum`} onSelect={() => go(f.href(`/sessions/${encodeURIComponent(sid)}`, undefined, { keepAd: false }))}>
                <PlayCircle />{T.openSession}: {sid}
              </CommandItem>
            </CommandGroup>
          )}
        </CommandList>
        </Command>
      </CommandDialog>
    </>
  );
}
