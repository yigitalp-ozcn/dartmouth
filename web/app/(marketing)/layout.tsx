import { geist } from "@/components/landing/fonts";
import { Footer } from "@/components/landing/footer";
import { Navbar } from "@/components/landing/navbar";

/** Public pages (design.md "Landing"): own font and fixed light/dark surfaces, independent of the panel theme. */
export default function MarketingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={`landing ${geist.variable} min-h-screen bg-white font-[family-name:var(--font-geist-sans)] text-zinc-900 selection:bg-orange-100 selection:text-zinc-900`}>
      <Navbar />
      <main>{children}</main>
      <Footer />
    </div>
  );
}
