import { Suspense } from "react";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { SampleBand } from "@/components/sample-band";
import { PageSkeleton } from "@/components/states";

export default function PanelLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div className="p-8"><PageSkeleton /></div>}>
      <Sidebar />
      <div className="lg:pl-60">
        <Topbar />
        <SampleBand />
        <main className="mx-auto max-w-[1400px] space-y-5 px-4 py-6 lg:px-8">{children}</main>
      </div>
    </Suspense>
  );
}
