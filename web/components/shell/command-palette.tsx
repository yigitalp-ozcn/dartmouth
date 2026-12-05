"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Megaphone, PlayCircle, Search } from "lucide-react";
import { CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Button } from "@/components/ui/button";
import { useAds } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { NAV, T } from "@/lib/copy";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const router = useRouter();
  const f = useFilters();
  const ads = useAds();
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);
  const go = (url: string) => { setOpen(false); setQ(""); router.push(url); };
  const pages = [...NAV.top, ...NAV.analysis.items, ...NAV.bottom];
  const sid = q.trim();
  return (
    <>
      <Button variant="outline" className="w-56 justify-between bg-card text-muted-foreground" onClick={() => setOpen(true)}>
        <span className="flex items-center gap-2"><Search className="size-3.5" />{T.search}</span>
        <kbd className="rounded border bg-muted px-1.5 text-[10px] font-medium">⌘K</kbd>
      </Button>
      <CommandDialog open={open} onOpenChange={setOpen}>
        <CommandInput value={q} onValueChange={setQ} placeholder={T.searchPlaceholder} />
        <CommandList>
          <CommandEmpty>{T.searchEmpty}</CommandEmpty>
          <CommandGroup heading={T.groupPages}>
            {pages.map((p) => <CommandItem key={p.href} value={`sayfa ${p.label}`} onSelect={() => go(f.href(p.href, undefined, { keepAd: false }))}>{p.label}</CommandItem>)}
          </CommandGroup>
          {!!ads.data?.rows.length && (
            <CommandGroup heading={T.groupAds}>
              {ads.data.rows.map((a) => (
                <CommandItem key={a.ad_id} value={`reklam ${a.name} ${a.ad_id}`} onSelect={() => go(f.href(`/ads/${a.ad_id}`, undefined, { keepAd: false }))}>
                  <Megaphone />{a.name}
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
      </CommandDialog>
    </>
  );
}
