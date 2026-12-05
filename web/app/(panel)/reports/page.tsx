"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AgentBar } from "@/components/agent-bar";
import { PageHeader } from "@/components/page-header";
import { ReportsLanding } from "@/components/reports/landing";
import { ReportView } from "@/components/reports/report-view";
import { decodeSpec } from "@/components/reports/spec";
import { PAGES } from "@/lib/copy";

function Body() {
  const spec = decodeSpec(useSearchParams().get("r"));
  return spec ? <><AgentBar page="/reports" /><ReportView spec={spec} /></> : <ReportsLanding />;
}

export default function Page() {
  return <><PageHeader title={PAGES["/reports"].title} description={PAGES["/reports"].description} /><Suspense><Body /></Suspense></>;
}
