import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/auth/auth-form";
import { AUTH, BRAND } from "@/lib/copy";

export const metadata: Metadata = { title: `${AUTH.toSignup} — ${BRAND}` };

export default function SignupPage() {
  return <Suspense><AuthForm mode="signup" /></Suspense>;
}
