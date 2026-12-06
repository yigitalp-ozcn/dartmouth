"use client";
import { UI } from "@/lib/copy";
import { useState } from "react";
import { Menu } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { SidebarNav } from "./sidebar";
import { SiteSelector } from "./site-selector";
import { CommandPalette } from "./command-palette";
import { DateRangePicker } from "./date-range";
import { SetupPopover } from "./setup-popover";
import { ThemeToggle } from "./theme-toggle";
import { AlertBell } from "./alert-bell";

export function Topbar() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-20 flex min-h-14 min-w-0 flex-wrap items-center gap-2 border-b bg-background/80 px-4 py-2 backdrop-blur-md lg:px-8">
      <Button variant="ghost" size="icon" className="lg:hidden" aria-label={UI.menu} onClick={() => setOpen(true)}><Menu strokeWidth={1.5} className="size-4" /></Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-64 p-0"><SheetTitle className="sr-only">{UI.menu}</SheetTitle><SidebarNav onNavigate={() => setOpen(false)} /></SheetContent>
      </Sheet>
      <SiteSelector />
      <div className="ml-auto flex max-w-full min-w-0 flex-wrap items-center gap-2">
        <div className="hidden md:block"><CommandPalette /></div>
        <DateRangePicker />
        <div className="hidden sm:block"><SetupPopover /></div>
        <AlertBell />
        <ThemeToggle />
      </div>
    </header>
  );
}
