import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { UseCaseLayout } from "@/components/landing/use-case-layout";
import { BRAND } from "@/lib/copy";
import { SOLUTIONS } from "@/lib/landing-copy";

export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(SOLUTIONS).map((slug) => ({ slug }));
}

export async function generateMetadata({ params }: PageProps<"/cozumler/[slug]">): Promise<Metadata> {
  const s = SOLUTIONS[(await params).slug];
  return s ? { title: `${s.eyebrow} — ${BRAND}`, description: s.sub } : {};
}

export default async function SolutionPage({ params }: PageProps<"/cozumler/[slug]">) {
  const { slug } = await params;
  if (!SOLUTIONS[slug]) notFound();
  return <UseCaseLayout slug={slug} />;
}
