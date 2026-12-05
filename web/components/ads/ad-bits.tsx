"use client";
import { useState } from "react";
import { ImageIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { absUrl } from "@/lib/api";

export function AdThumb({ src, className }: { src: string | null; className?: string }) {
  const [bad, setBad] = useState(false);
  return (
    <div className={cn("flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-muted text-muted-foreground/60", className)}>
      {src && !bad ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={absUrl(src)} alt="" className="size-full object-cover" loading="lazy" onError={() => setBad(true)} />
      ) : <ImageIcon className="size-1/2" />}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const active = status === "ACTIVE";
  const label = active ? "Aktif" : status === "PAUSED" ? "Durduruldu" : status;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-medium", active ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300" : "bg-muted text-muted-foreground")}>
      <span className={cn("size-1.5 rounded-full", active ? "bg-emerald-500" : "bg-muted-foreground/60")} />{label}
    </span>
  );
}
