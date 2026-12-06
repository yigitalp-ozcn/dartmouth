"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { ReportsLanding } from "@/components/reports/landing";
import { ReportView } from "@/components/reports/report-view";
import { decodeSpec } from "@/components/reports/spec";

function Body() {
  const spec = decodeSpec(useSearchParams().get("r"));
  return spec ? <ReportView spec={spec} /> : <ReportsLanding />;
}

export default function Page() {
  return <PageFrame routeKey="/reports"><Suspense><Body /></Suspense></PageFrame>;
}
