import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";
import { BRAND } from "@/lib/copy";

export const metadata: Metadata = {
  title: `${BRAND} — Davranış analitiği`,
  description: "Ziyaretçileri, kampanyaları ve hedef dönüşümlerini incele.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr" suppressHydrationWarning className="h-full antialiased" style={{ "--font-inter": "system-ui, sans-serif" } as React.CSSProperties}>
      <body className="min-h-full bg-background text-foreground">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
