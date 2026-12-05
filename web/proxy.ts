import { createHmac, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

// Optional single-password panel access. Mirrors api/app/auth.py (same cookie format and key).
// PANEL_PASSWORD empty = protection off (local development).
const COOKIE = "pc_session";
const OPEN = ["/t.js", "/t-config", "/collect", "/record", "/health", "/login", "/api/auth/", "/api/meta/callback"];

function isOpen(path: string) {
  if (path === "/store" || path.startsWith("/store/")) return true;
  return OPEN.some((p) => (p.endsWith("/") ? path.startsWith(p) : path === p));
}

function valid(value: string | undefined, password: string) {
  if (!value) return false;
  const dot = value.indexOf(".");
  if (dot < 1) return false;
  const exp = value.slice(0, dot);
  if (!/^\d+$/.test(exp) || Number(exp) < Date.now() / 1000) return false;
  const want = Buffer.from(createHmac("sha256", password).update(`postclick-panel.${exp}`).digest("hex"));
  const got = Buffer.from(value.slice(dot + 1));
  return got.length === want.length && timingSafeEqual(got, want);
}

export function proxy(req: NextRequest) {
  const password = process.env.PANEL_PASSWORD ?? "";
  const path = req.nextUrl.pathname;
  if (!password || isOpen(path) || valid(req.cookies.get(COOKIE)?.value, password)) return NextResponse.next();
  if (path.startsWith("/api/")) return NextResponse.json({ detail: "Giriş gerekli" }, { status: 401 });
  const login = new URL("/login", req.url);
  login.searchParams.set("next", path + req.nextUrl.search);
  return NextResponse.redirect(login);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
