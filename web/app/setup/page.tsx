"use client";
import { Suspense } from "react";
import { SetupWizard } from "@/components/setup/wizard";

export default function Page() {
  return <Suspense fallback={null}><SetupWizard /></Suspense>;
}
