"use client";
import { UI } from "@/lib/copy";
import { Suspense, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { Loader2 } from "lucide-react";

/** Where the popup Meta OAuth returns (api: return=popup). Reports to the opener and closes; opened directly,
 *  it forwards to Ayarlar > Meta with the same result. */
function Done() {
  const sp = useSearchParams();
  useEffect(() => {
    const site = sp.get("site") ?? "";
    const error = sp.get("meta_error");
    const msg = { type: "pc-meta", status: error ? "error" : "connected", code: error ?? undefined, site };
    if (window.opener && !window.opener.closed) {
      window.opener.postMessage(msg, window.location.origin);
      window.close();
      return;
    }
    const q = new URLSearchParams({ site, tab: "meta", ...(error ? { meta_error: error } : { meta: "connected" }) });
    window.location.replace(`/settings?${q}`);
  }, [sp]);
  return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />{UI.metaDone}</p>;
}

export default function Page() {
  return <main className="flex min-h-screen items-center justify-center p-6"><Suspense fallback={null}><Done /></Suspense></main>;
}
