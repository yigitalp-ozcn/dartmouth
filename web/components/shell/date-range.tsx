"use client";
import { useState } from "react";
import { CalendarDays } from "lucide-react";
import { subDays, parseISO } from "date-fns";
import { tr } from "react-day-picker/locale";
import type { DateRange } from "react-day-picker";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { iso, useFilters } from "@/lib/filters";
import { dateShort } from "@/lib/format";
import { T } from "@/lib/copy";

const PRESETS = [
  { days: 1, label: T.ranges.today },
  { days: 7, label: T.ranges.d7 },
  { days: 14, label: T.ranges.d14 },
  { days: 30, label: T.ranges.d30 },
  { days: 90, label: T.ranges.d90 },
];

export function DateRangePicker() {
  const f = useFilters();
  const [open, setOpen] = useState(false);
  const [custom, setCustom] = useState(false);
  const [range, setRange] = useState<DateRange | undefined>();
  const today = iso(new Date());
  const preset = PRESETS.find((p) => f.to === today && f.from === iso(subDays(new Date(), p.days - 1)));
  const label = preset ? preset.label : `${dateShort(f.from)} – ${dateShort(f.to)}`;
  const apply = (days: number) => { f.set({ from: iso(subDays(new Date(), days - 1)), to: today }); setOpen(false); setCustom(false); };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={<Button variant="outline" className="rounded-full bg-card" />}>
        <CalendarDays aria-hidden strokeWidth={1.5} className="size-3.5 text-muted-foreground" />{label}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-auto p-1.5">
        <div className="flex">
          <div className="flex w-36 flex-col gap-0.5">
            {PRESETS.map((p) => (
              <button key={p.days} onClick={() => apply(p.days)} className={`rounded-md px-2.5 py-1.5 text-left text-sm hover:bg-muted ${preset?.days === p.days && !custom ? "bg-accent-subtle font-medium text-foreground" : ""}`}>{p.label}</button>
            ))}
            <button onClick={() => setCustom(true)} className={`rounded-md px-2.5 py-1.5 text-left text-sm hover:bg-muted ${custom || !preset ? "bg-accent-subtle font-medium text-foreground" : ""}`}>{T.ranges.custom}</button>
            <p className="mt-1 border-t px-2.5 pt-1.5 text-[11px] leading-snug text-muted-foreground">{T.daysIn(f.siteObj?.timezone ?? "Europe/Istanbul")}</p>
          </div>
          {(custom || !preset) && (
            <div className="border-l pl-1.5">
              <Calendar mode="range" locale={tr} numberOfMonths={1} selected={range ?? { from: parseISO(f.from), to: parseISO(f.to) }} onSelect={setRange} disabled={{ after: new Date() }} />
              <div className="flex justify-end p-1.5">
                <Button size="sm" disabled={!range?.from} onClick={() => { if (range?.from) { f.set({ from: iso(range.from), to: iso(range.to ?? range.from) }); setOpen(false); } }}>{T.rangeApply}</Button>
              </div>
            </div>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
