import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/auth/auth-form";
import { AUTH, BRAND } from "@/lib/copy";

export const metadata: Metadata = { title: `${AUTH.loginSubmit} — ${BRAND}` };

export default function LoginPage() {
  return <Suspense><AuthForm mode="login" /></Suspense>;
}
