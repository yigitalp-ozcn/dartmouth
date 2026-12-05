"use client";
import { Suspense } from "react";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { SampleBand } from "@/components/sample-band";
import { useSites } from "@/lib/api";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { AgentSheetProvider } from "@/components/agent/agent-sheet";

export default function PanelLayout({ children }: { children: React.ReactNode }) {
  const sites = useSites();
  if (sites.isLoading) return <div className="p-8"><PageSkeleton /></div>;
  if (sites.isError) return <ErrorState error={sites.error} onRetry={() => sites.refetch()} />;
  if (!sites.data?.length) return <main className="mx-auto max-w-xl p-8"><EmptyState title="İlk siteni ekle" body="Takip kodunu kurarak ziyaretleri ve dönüşümleri ölçmeye başla." cta="Kurulumu aç" href="/setup" /></main>;
  return (
    <Suspense fallback={<div className="p-8"><PageSkeleton /></div>}>
      <AgentSheetProvider>
        <Sidebar />
        <div className="lg:pl-60">
          <Topbar />
          <SampleBand />
          <main className="mx-auto max-w-[1400px] space-y-5 px-4 py-6 lg:px-8">{children}</main>
        </div>
      </AgentSheetProvider>
    </Suspense>
  );
}
