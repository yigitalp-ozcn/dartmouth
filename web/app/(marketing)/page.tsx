import type { Metadata } from "next";
import { ContactSection } from "@/components/landing/contact-section";
import { Faq } from "@/components/landing/faq";
import { FeaturesBento } from "@/components/landing/features-bento";
import { Hero } from "@/components/landing/hero";
import { HowItWorks } from "@/components/landing/how-it-works";
import { PlatformStrip } from "@/components/landing/platform-strip";
import { Pricing } from "@/components/landing/pricing";
import { Trust } from "@/components/landing/trust";
import { UseCases } from "@/components/landing/use-cases";
import { ValueProp } from "@/components/landing/value-prop";
import { LANDING } from "@/lib/landing-copy";

export const metadata: Metadata = { title: LANDING.meta.title, description: LANDING.meta.description };

export default function HomePage() {
  return (
    <>
      <Hero />
      <PlatformStrip />
      <HowItWorks />
      <ValueProp />
      <FeaturesBento />
      <UseCases />
      <Trust />
      <Pricing />
      <Faq />
      <ContactSection />
    </>
  );
}
