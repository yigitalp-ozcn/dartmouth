"use client";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { Button } from "@/components/ui/button";
import { T } from "@/lib/copy";

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  return (
    <Button variant="ghost" size="icon" aria-label={T.theme} onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
      <Sun aria-hidden strokeWidth={1.5} className="size-4 dark:hidden" /><Moon aria-hidden strokeWidth={1.5} className="hidden size-4 dark:block" />
    </Button>
  );
}
