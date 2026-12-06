import { createHmac, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

// Panel access. Mirrors api/app/auth.py (same cookie formats and keys):
// - account session: "u.{uid}.{exp}.{HMAC(AUTH_SECRET || PANEL_PASSWORD || dev secret, 'postclick-user.{uid}.{exp}')}"
// - admin session:   "{exp}.{HMAC(PANEL_PASSWORD, 'postclick-panel.{exp}')}"
// AUTH_SECRET and PANEL_PASSWORD both empty = protection off, local development only: in production (ENV=production
// or a non-local PUBLIC_API_URL) that answers 503 instead of opening the panel (api.md "Panel access").
// The landing page, its solution pages and the auth screens are always public.
const COOKIE = "pc_session";
const DEV_SECRET = "postclick-dev-only-secret";
const OPEN = ["/", "/t.js", "/t-config", "/collect", "/record", "/health", "/login", "/signup", "/api/auth/",
  "/api/leads", "/api/meta/callback", "/cozumler/"];
const AUTH_PAGES = ["/login", "/signup"];

function isOpen(path: string) {
  if (path === "/store" || path.startsWith("/store/")) return true;
  if (/\.(svg|png|jpe?g|webp|gif|ico|txt|xml|webmanifest)$/i.test(path)) return true; // files from public/
  return OPEN.some((p) => (p.endsWith("/") && p !== "/" ? path.startsWith(p) : path === p));
}

function hmacHex(key: string, msg: string) {
  return createHmac("sha256", key).update(msg).digest("hex");
}

function same(a: string, b: string) {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}

function validAdmin(value: string, password: string) {
  if (!password) return false;
  const dot = value.indexOf(".");
  if (dot < 1) return false;
  const exp = value.slice(0, dot);
  if (!/^\d+$/.test(exp) || Number(exp) < Date.now() / 1000) return false;
  return same(value.slice(dot + 1), hmacHex(password, `postclick-panel.${exp}`));
}

function validUser(value: string, key: string) {
  const parts = value.split(".");
  if (parts.length !== 4 || parts[0] !== "u" || !/^\d+$/.test(parts[1]) || !/^\d+$/.test(parts[2])) return false;
  if (Number(parts[2]) < Date.now() / 1000) return false;
  return same(parts[3], hmacHex(key, `postclick-user.${parts[1]}.${parts[2]}`));
}

function signedIn(value: string | undefined, secret: string, password: string) {
  if (!value) return false;
  return validUser(value, secret || password || DEV_SECRET) || validAdmin(value, password);
}

function isProduction() {
  if ((process.env.ENV ?? "").toLowerCase() === "production") return true;
  try {
    const host = new URL(process.env.PUBLIC_API_URL ?? "http://localhost:3000").hostname;
    return !["localhost", "127.0.0.1", "[::1]", ""].includes(host);
  } catch {
    return false;
  }
}

export function proxy(req: NextRequest) {
  const password = process.env.PANEL_PASSWORD ?? "";
  const secret = process.env.AUTH_SECRET ?? "";
  const path = req.nextUrl.pathname;
  const required = Boolean(password || secret);
  if (!required && isProduction() && path !== "/health")
    return new NextResponse("AUTH_SECRET ya da PANEL_PASSWORD gerekli", { status: 503 });
  const ok = signedIn(req.cookies.get(COOKIE)?.value, secret, password);
  if (ok && AUTH_PAGES.includes(path)) return NextResponse.redirect(new URL("/dashboard", req.url));
  if (!required || ok || isOpen(path)) return NextResponse.next();
  if (path.startsWith("/api/")) return NextResponse.json({ detail: "Giriş gerekli" }, { status: 401 });
  const login = new URL("/login", req.url);
  login.searchParams.set("next", path + req.nextUrl.search);
  return NextResponse.redirect(login);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
