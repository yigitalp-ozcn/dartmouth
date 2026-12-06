import { Geist } from "next/font/google";

// The landing family (same as the reference design). Turkish characters need latin-ext.
export const geist = Geist({
  subsets: ["latin", "latin-ext"],
  display: "swap",
  variable: "--font-geist-sans",
  fallback: ["system-ui", "Segoe UI", "Helvetica Neue", "Arial", "sans-serif"],
});
