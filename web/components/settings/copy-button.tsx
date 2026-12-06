"use client";
import { UI } from "@/lib/copy";
import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

export function CopyButton({ text, label = "Kopyala" }: { text: string; label?: string }) {
  const [ok, setOk] = useState(false);
  return (
    <Button variant="outline" size="sm" onClick={async () => {
      try { await navigator.clipboard.writeText(text); } catch {
        const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
      }
      setOk(true); setTimeout(() => setOk(false), 1800);
    }}>{ok ? <Check /> : <Copy />}{ok ? UI.copied : label}</Button>
  );
}
