"use client";
import { Suspense, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { SampleBand } from "@/components/sample-band";
import { useSites } from "@/lib/api";
import { ErrorState, PageSkeleton } from "@/components/states";
import { AgentSheetProvider } from "@/components/agent/agent-sheet";

export default function PanelLayout({ children }: { children: React.ReactNode }) {
  const sites = useSites();
  const router = useRouter();
  const none = !!sites.data && sites.data.length === 0;
  // no site yet: the first visit is the onboarding flow
  useEffect(() => { if (none) router.replace("/setup"); }, [none, router]);
  if (sites.isLoading || none) return <div className="p-8"><PageSkeleton /></div>;
  if (sites.isError) return <ErrorState error={sites.error} onRetry={() => sites.refetch()} />;
  return (
    <Suspense fallback={<div className="p-8"><PageSkeleton /></div>}>
      <AgentSheetProvider>
        <Sidebar />
        <div className="lg:pl-60">
          <Topbar />
          <SampleBand />
          <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">{children}</main>
        </div>
      </AgentSheetProvider>
    </Suspense>
  );
}
