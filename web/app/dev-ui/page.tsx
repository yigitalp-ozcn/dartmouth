import { notFound } from "next/navigation";
import { AlertTriangle, Check, Link2, Trash2 } from "lucide-react";
import { AlertBox } from "@/components/alert-box";
import { DeltaBadge } from "@/components/delta-badge";
import { Eyebrow } from "@/components/eyebrow";
import { KpiCard } from "@/components/kpi-card";
import { LowDataNote } from "@/components/low-data-note";
import { RateCell } from "@/components/rate-cell";
import { StatusBadge, type StatusTone } from "@/components/status-badge";
import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

/** Development-only component gallery. Not reachable in a production build. */
export const metadata = { robots: { index: false, follow: false } };

const VARIANTS = ["default", "secondary", "outline", "ghost", "destructive", "accent", "link"] as const;
const SIZES = ["xs", "sm", "default", "lg"] as const;
const TONES: StatusTone[] = ["success", "danger", "warning", "neutral", "accent"];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4">
      <Eyebrow dot>{title}</Eyebrow>
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </section>
  );
}

export default function DevUiPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return (
    <main className="mx-auto max-w-[1440px] space-y-12 px-4 py-10 lg:px-8">
      <header>
        <h1 className="text-[32px] font-[450] leading-[1.1] tracking-[-0.03em]">Bileşen vitrini</h1>
        <p className="mt-1.5 text-base text-muted-foreground">Yalnızca geliştirme ortamında görünür. Tema anahtarıyla iki temada kontrol et.</p>
      </header>

      <Section title="Button · variant">
        {VARIANTS.map((v) => <Button key={v} variant={v}>{v}</Button>)}
      </Section>
      <Section title="Button · size (32 / 36 / 40)">
        {SIZES.map((s) => <Button key={s} size={s}>{s}</Button>)}
        <Button disabled>disabled</Button>
        <Button loading>yükleniyor</Button>
        <Button variant="outline" loading>aynı genişlik</Button>
      </Section>
      <Section title="Button · with icon">
        <Button><Link2 />Meta hesabını bağla</Button>
        <Button variant="destructive"><Trash2 />Sil</Button>
        <Button variant="accent"><Check />Onayla</Button>
      </Section>

      <Section title="StatusBadge">
        {TONES.map((t) => <StatusBadge key={t} tone={t} dot>{t}</StatusBadge>)}
        <StatusBadge tone="success" icon={<Check />}>Tutarlı</StatusBadge>
        <StatusBadge tone="danger" icon={<AlertTriangle />}>Meta fazla sayıyor</StatusBadge>
        <StatusBadge tone="neutral">Yetersiz veri: 3</StatusBadge>
      </Section>
      <Section title="Badge">
        {(["default", "secondary", "outline", "ghost", "destructive"] as const).map((v) => <Badge key={v} variant={v}>{v}</Badge>)}
      </Section>
      <Section title="DeltaBadge · RateCell">
        <DeltaBadge pct={0.18} prev="öncekine göre" />
        <DeltaBadge pct={-0.12} prev="öncekine göre" />
        <DeltaBadge pp={0.4} />
        <DeltaBadge pct={null} />
        <RateCell num={14} den={662} />
        <RateCell num={2} den={18} lowData />
        <RateCell num={0} den={0} />
      </Section>

      <Section title="Field · 36px">
        <Input placeholder="Site adı" className="max-w-56" />
        <Input placeholder="Devre dışı" disabled className="max-w-40" />
        <Input aria-invalid placeholder="Hatalı" className="max-w-40" />
        <Textarea placeholder="Ajana sor…" className="max-w-72" />
      </Section>
      <Section title="Tabs · segmented">
        <Tabs defaultValue="a">
          <TabsList>
            <TabsTrigger value="a">Harcama</TabsTrigger>
            <TabsTrigger value="b">Ölçüm denetimi</TabsTrigger>
          </TabsList>
        </Tabs>
      </Section>

      <section className="space-y-4">
        <Eyebrow dot>Card · KPI</Eyebrow>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard label="Ziyaretçi" value="12.480" delta={0.18} prev="öncekine göre" />
          <KpiCard label="Dönüşüm oranı" value="%2,1" deltaPp={0.4} base="14 / 662" />
          <KpiCard label="Kaybedilen para" value={<span className="text-danger">₺4.820</span>} delta={-0.3} invert prev="öncekine göre" />
          <Card>
            <CardHeader><CardTitle>Kart başlığı</CardTitle></CardHeader>
            <CardContent className="text-muted-foreground">12px köşe, ince çizgi, 20px iç boşluk.</CardContent>
          </Card>
        </div>
      </section>

      <section className="space-y-4">
        <Eyebrow dot>Alert · note</Eyebrow>
        <div className="grid gap-3 lg:grid-cols-2">
          {(["info", "warning", "danger", "success"] as const).map((t) => (
            <AlertBox key={t} tone={t}>Bu bir {t} kutusudur. Gövde metni tam kontrastta kalır.</AlertBox>
          ))}
          <LowDataNote>30&apos;dan az oturuma dayanıyor; dikkatle yorumla.</LowDataNote>
        </div>
      </section>

      <section className="space-y-4">
        <Eyebrow dot>Table</Eyebrow>
        <div className="overflow-hidden rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow><TableHead>Reklam</TableHead><TableHead className="text-right">Oturum</TableHead><TableHead className="text-right">Dönüşüm oranı</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {[["Kış kabanı — video", "1.284", 42, 1284], ["Triko — görsel", "318", 6, 318]].map(([n, s, num, den]) => (
                <TableRow key={String(n)}>
                  <TableCell>{n}</TableCell>
                  <TableCell className="text-right tabular-nums">{s}</TableCell>
                  <TableCell className="text-right"><RateCell num={Number(num)} den={Number(den)} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>

      <section className="space-y-4">
        <Eyebrow dot>Skeleton · empty</Eyebrow>
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-2"><Skeleton className="h-9" /><Skeleton className="h-9" /><Skeleton className="h-28" /></div>
          <EmptyState title="Henüz veri yok" body="Takip kodunu kurduğunda ziyaretler burada görünür." cta="Takip kodunu kur" href="/setup" />
        </div>
      </section>
    </main>
  );
}
