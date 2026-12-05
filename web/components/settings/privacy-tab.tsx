"use client";
import { useState } from "react";
import { Download, EyeOff, Fingerprint, History, Link2, MousePointerClick, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ApiError, exportVisitor, useDeleteVisitor, usePrivacyLog, useRetentionPreview, useUpdateSite } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { dateTime, int } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ConsentMode, DeletedCounts, Site } from "@/lib/types";

const sel = "h-8 rounded-lg border border-input bg-card px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";
const card = "space-y-4 rounded-xl border bg-card p-5 shadow-sm";

export const CONSENT_LABELS: Record<ConsentMode, string> = { persistent: "Kalıcı kimlik", ask_first: "Önce onay iste", daily: "Günlük kimlik" };
const MODES: { v: ConsentMode; body: string }[] = [
  { v: "persistent", body: "Ziyaretçi kimliği tarayıcıda kalır. Geri dönen ziyaretçiler ve günler arası yolculuk görünür." },
  { v: "ask_first", body: "Onay verene kadar günlük kimlik kullanılır; sitende postclick.consent(true) çağrılınca kalıcı olur." },
  { v: "daily", body: "Her gün yeni bir kimlik; tarayıcıda kalıcı bir şey saklanmaz. Ziyaretçi sayısı “günlük tekil ziyaretçi” olur." },
];
const EFFECTS: [string, Record<ConsentMode, string>][] = [
  ["Ziyaretçi kimliği", { persistent: "Kalıcı, rastgele", ask_first: "Onaya kadar günlük, sonra kalıcı", daily: "Her gün yeni, rastgele" }],
  ["Tarayıcıda saklanan", { persistent: "localStorage (pc_v)", ask_first: "Onaya kadar yalnızca gün sonuna kadar çerez", daily: "Gece yarısı silinen çerez (pc_vd)" }],
  ["Ziyaretçi sayısı", { persistent: "Tekil ziyaretçi", ask_first: "Onaylılar tekil, diğerleri günlük", daily: "Günlük tekil ziyaretçi" }],
  ["Geri dönen ziyaretçi", { persistent: "Görünür", ask_first: "Yalnızca onay verenler", daily: "Görünmez" }],
  ["Yolculuk (günler arası)", { persistent: "Birleştirilir", ask_first: "Yalnızca onay verenler", daily: "Birleştirilmez" }],
  ["Reklam ve UTM atıfı", { persistent: "Her oturumda", ask_first: "Her oturumda", daily: "Her oturumda (ilk reklam: o gün)" }],
  ["Oturum, hedef, dönüşüm oranı", { persistent: "Etkilenmez", ask_first: "Etkilenmez", daily: "Etkilenmez" }],
];

function ConsentCard({ site }: { site: Site }) {
  const update = useUpdateSite();
  const [mode, setMode] = useState<ConsentMode>(site.consent_mode);
  const [confirm, setConfirm] = useState(false);
  const save = () => update.mutate({ id: site.id, consent_mode: mode }, { onSuccess: () => setConfirm(false) });
  return (
    <section className={card} data-testid="consent-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><Fingerprint className="size-4 text-primary" />Onay modu</h2>
        <p className="text-sm text-muted-foreground">Takip kodu ziyaretçiyi nasıl tanısın? Reklam ve UTM bilgisi her modda kaydedilir; yalnızca ziyaretçi kimliği değişir.</p>
      </div>
      <div role="radiogroup" aria-label="Onay modu" className="grid gap-2 sm:grid-cols-3">
        {MODES.map((m) => (
          <button key={m.v} type="button" role="radio" aria-checked={mode === m.v} onClick={() => setMode(m.v)}
            className={cn("rounded-lg border p-3 text-left transition", mode === m.v ? "border-primary bg-accent/50 ring-2 ring-primary/30" : "hover:bg-muted/50")}>
            <span className="flex items-center justify-between text-sm font-semibold">{CONSENT_LABELS[m.v]}
              {site.consent_mode === m.v && <span className="rounded bg-muted px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground">şu an</span>}</span>
            <span className="mt-1 block text-xs text-muted-foreground">{m.body}</span>
          </button>
        ))}
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm" aria-label="Modların veriye etkisi">
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr><th className="px-3 py-2 font-medium" />{MODES.map((m) => <th key={m.v} className={cn("px-3 py-2 font-medium", mode === m.v && "text-foreground")}>{CONSENT_LABELS[m.v]}</th>)}</tr>
          </thead>
          <tbody>
            {EFFECTS.map(([k, v]) => (
              <tr key={k} className="border-t">
                <td className="px-3 py-2 font-medium">{k}</td>
                {MODES.map((m) => <td key={m.v} className={cn("px-3 py-2 text-muted-foreground", mode === m.v && "bg-accent/30 text-foreground")}>{v[m.v]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        Sitende: onay alındığında <code className="rounded bg-muted px-1">postclick.consent(true)</code>, geri çekildiğinde{" "}
        <code className="rounded bg-muted px-1">postclick.consent(false)</code>. Ziyaretçiye kimliğini göstermek için{" "}
        <code className="rounded bg-muted px-1">postclick.visitorId()</code>. Mod değişikliği tarayıcılara en geç 1 saatte ulaşır.
        {site.consent_mode_changed_at && <> Son değişiklik: {dateTime(site.consent_mode_changed_at)}.</>}
      </p>
      <div className="flex items-center gap-3">
        <Button size="sm" disabled={mode === site.consent_mode || update.isPending} onClick={() => setConfirm(true)}>Kaydet</Button>
        {update.isError && <span className="text-sm text-destructive">Kaydedilemedi.</span>}
      </div>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Onay modu “{CONSENT_LABELS[mode]}” olsun mu?</DialogTitle>
            <DialogDescription>Ziyaretçi sayıları bu tarihten önceyle karşılaştırılamaz. Grafiklerde bu gün dikey bir çizgiyle işaretlenir.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>Vazgeç</Button>
            <Button onClick={save} disabled={update.isPending}>Modu değiştir</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}

const deleteLine = (n: { sessions: number; events: number; recordings: number }) =>
  `${int(n.sessions)} oturum, ${int(n.events)} olay ve ${int(n.recordings)} kayıt`;
/** accusative: “120 oturumu, 3.400 olayı ve 40 kaydı” */
const deleteObj = (n: { sessions: number; events: number; recordings: number }) =>
  `${int(n.sessions)} oturumu, ${int(n.events)} olayı ve ${int(n.recordings)} kaydı`;

function RetentionCard({ site }: { site: Site }) {
  const update = useUpdateSite();
  const [days, setDays] = useState(site.retention_days);
  const [rec, setRec] = useState(site.recording_retention_days);
  const [ok, setOk] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const dirty = days !== site.retention_days || rec !== site.recording_retention_days;
  const shorter = days < site.retention_days || rec < site.recording_retention_days;
  const pv = useRetentionPreview(site.id, days, rec, shorter);
  const deletes = !!pv.data && (pv.data.sessions > 0 || pv.data.recordings > 0);
  const save = () => update.mutate({ id: site.id, retention_days: days, recording_retention_days: rec, confirm_delete: shorter && ok }, {
    onSuccess: (s) => { setOk(false); setDone(s.deleted && (s.deleted.sessions || s.deleted.recordings) ? `${deleteLine(s.deleted)} silindi.` : "Kaydedildi."); },
  });
  const pick = (f: () => void) => { f(); setOk(false); setDone(null); };
  return (
    <section className={card} data-testid="retention-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><History className="size-4 text-primary" />Saklama süresi</h2>
        <p className="text-sm text-muted-foreground">Süresi dolan veriler her gün silinir. Meta verisi ve ajan bulguları silinmez; silinen oturumlara giden kanıtlar “silindi” görünür.</p>
      </div>
      <div className="flex flex-wrap gap-6">
        <label className="space-y-1.5 text-sm"><span className="block font-medium">Oturumlar ve olaylar</span>
          <select aria-label="Oturum saklama süresi" className={sel} value={days} onChange={(e) => pick(() => setDays(Number(e.target.value)))}>
            {[30, 90, 180, 365, 730].map((d) => <option key={d} value={d}>{d} gün</option>)}
          </select>
        </label>
        <label className="space-y-1.5 text-sm"><span className="block font-medium">Oturum kayıtları</span>
          <select aria-label="Kayıt saklama süresi" className={sel} value={rec} onChange={(e) => pick(() => setRec(Number(e.target.value)))}>
            {[30, 60, 90].map((d) => <option key={d} value={d}>{d} gün</option>)}
          </select>
        </label>
      </div>
      {shorter && (
        <div data-testid="retention-preview" className={cn("rounded-lg border p-3 text-sm", deletes ? "border-destructive/40 bg-destructive/5" : "bg-muted/40")}>
          {pv.isLoading && <span className="text-muted-foreground">Silinecek veri hesaplanıyor…</span>}
          {pv.data && !deletes && <span>Şu an silinecek veri yok.</span>}
          {pv.data && deletes && (
            <>
              <p className="font-medium">Bu değişiklik {deleteObj(pv.data)} silecek.</p>
              <p className="mt-1 text-muted-foreground">Silme hemen yapılır ve geri alınamaz.</p>
              <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} />Anladım, bu veriler silinsin</label>
            </>
          )}
        </div>
      )}
      <div className="flex items-center gap-3">
        <Button size="sm" variant={deletes ? "destructive" : "default"} disabled={!dirty || update.isPending || (shorter && (!pv.data || (deletes && !ok)))} onClick={save}>Kaydet</Button>
        {done && <span role="status" className="text-sm text-muted-foreground">{done}</span>}
        {update.isError && <span className="text-sm text-destructive">Kaydedilemedi.</span>}
      </div>
    </section>
  );
}

function VisitorCard({ site }: { site: Site }) {
  const del = useDeleteVisitor();
  const log = usePrivacyLog(site.id);
  const [id, setId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const v = id.trim();
  const notFound = (e: unknown) => setMsg(e instanceof ApiError && e.status === 404 ? "Bu kimlikle bir ziyaretçi yok." : "İşlem yapılamadı.");
  const download = async () => {
    setMsg(null);
    try {
      const data = await exportVisitor(site.id, v);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      a.download = `postclick-ziyaretci-${v}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
      setMsg("İndirildi.");
    } catch (e) { notFound(e); }
  };
  const remove = () => del.mutate({ site: site.id, id: v }, {
    onSuccess: (n: DeletedCounts) => { setConfirm(false); setMsg(`${deleteLine(n)} silindi.`); setId(""); },
    onError: (e) => { setConfirm(false); notFound(e); },
  });
  return (
    <section className={card} data-testid="visitor-card">
      <div>
        <h2 className="flex items-center gap-2 text-base font-semibold"><Download className="size-4 text-primary" />Ziyaretçi verisi</h2>
        <p className="text-sm text-muted-foreground">Bir ziyaretçi verisini isterse ya da silinmesini isterse: kimliği sitende <code className="rounded bg-muted px-1">postclick.visitorId()</code> ile görebilir. Günlük modda bir kimlik yalnızca bir günü kapsar.</p>
      </div>
      <form className="flex max-w-xl flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (v) download(); }}>
        <Input value={id} onChange={(e) => { setId(e.target.value); setMsg(null); }} placeholder="Ziyaretçi kimliği" aria-label="Ziyaretçi kimliği" className="max-w-xs font-mono" />
        <Button type="submit" variant="outline" size="sm" disabled={!v}><Download />İndir</Button>
        <Button type="button" variant="destructive" size="sm" disabled={!v} onClick={() => { setMsg(null); setConfirm(true); }}><Trash2 />Sil</Button>
      </form>
      {msg && <p role="status" data-testid="visitor-msg" className="text-sm">{msg}</p>}
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ziyaretçi silinsin mi?</DialogTitle>
            <DialogDescription>Bu ziyaretçinin (<span className="font-mono">{v}</span>) tüm oturumları, olayları ve kayıtları silinecek. Geri alınamaz.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>Vazgeç</Button>
            <Button variant="destructive" onClick={remove} disabled={del.isPending}>Kalıcı olarak sil</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {!!log.data?.length && (
        <div>
          <div className="mb-1.5 text-xs font-medium text-muted-foreground">Son silmeler (kim olduğu kaydedilmez)</div>
          <ul className="divide-y rounded-lg border text-sm" data-testid="privacy-log">
            {log.data.slice(0, 8).map((r, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 px-3 py-1.5 tabular-nums">
                <span>{r.action === "visitor_delete" ? "Ziyaretçi silme" : "Saklama süresi"}</span>
                <span className="text-muted-foreground">{deleteLine(r)} · {dateTime(r.at)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

const RULES = [
  { icon: Link2, title: "URL parametreleri temizlenir", body: "Adreslerde yalnızca utm_* , ad_id, adset_id, campaign_id ve fbclid kalır; diğer tüm sorgu parametreleri (e-posta, belirteç vb.) gönderilmeden silinir." },
  { icon: EyeOff, title: "Form alanları kayıtta maskelenir", body: "Oturum kayıtlarında tüm form alanları yıldızlanır; yazılan değer sunucuya hiç gelmez." },
  { icon: MousePointerClick, title: "Tıklama metni form alanından alınmaz", body: "Girdi, metin alanı, seçim kutusu ve düzenlenebilir alanlara tıklamada metin kaydedilmez." },
];
const KEYS: [string, string, string, string, string, string][] = [
  ["pc_v", "localStorage", "Rastgele ziyaretçi kimliği", "İlk ziyarette", "Silinene kadar", "Kalıcı · Önce onay (onaydan sonra)"],
  ["pc_sess", "localStorage", "Oturum kimliği, son etkinlik, oturumun kaynağı", "Her olayda", "30 dk hareketsizlikte yenilenir", "Kalıcı · Önce onay (onaydan sonra)"],
  ["pc_first", "localStorage", "İlk reklam teması (ad_id, UTM)", "İlk reklamlı ziyarette", "Silinene kadar", "Kalıcı · Önce onay (onaydan sonra)"],
  ["pc_consent", "localStorage", "Onay verildi işareti", "postclick.consent(true)", "consent(false) ile silinir", "Önce onay"],
  ["pc_vd", "Çerez", "Günün ziyaretçi kimliği", "Günün ilk ziyaretinde", "Yerel gece yarısı", "Günlük · Önce onay (onaydan önce)"],
  ["pc_sid", "Çerez", "Oturum durumu (alt alan adları arasında)", "Her olayda", "30 dk", "Hepsi"],
  ["pc_attr", "Çerez", "Oturumun reklam ve UTM bilgisi", "Kaynaklı ziyarette", "30 dk", "Hepsi"],
  ["pc_test", "sessionStorage", "Test trafiği işareti (sayılmaz)", "?pc_test=1 ile açılınca", "Sekme kapanınca", "Hepsi"],
];

function RulesCard() {
  return (
    <section className={card} data-testid="rules-card">
      <div>
        <h2 className="text-base font-semibold">Zaten uygulanan korumalar</h2>
        <p className="text-sm text-muted-foreground">Bunlar her sitede ve her modda geçerli; kapatılamaz.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {RULES.map((i) => (
          <div key={i.title} className="flex gap-3 rounded-lg border p-3">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground"><i.icon className="size-4" /></span>
            <div><div className="text-sm font-semibold">{i.title}</div><p className="mt-0.5 text-xs text-muted-foreground">{i.body}</p></div>
          </div>
        ))}
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm" aria-label="Tarayıcıda saklanan anahtarlar">
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr>{["Anahtar", "Yer", "Ne", "Ne zaman yazılır", "Ömür", "Mod"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {KEYS.map((r) => (
              <tr key={r[0]} className="border-t">
                <td className="px-3 py-2 font-mono text-[13px]">{r[0]}</td>
                {r.slice(1).map((c, i) => <td key={i} className="px-3 py-2 text-muted-foreground">{c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">Ad, e-posta gibi kişisel veri toplanmaz; veriler Postclick sunucusunda tutulur ve reklam ağlarıyla paylaşılmaz. Sitenin gizlilik politikasında analitik kullanımını belirtmeni öneririz.</p>
    </section>
  );
}

export function PrivacyTab() {
  const f = useFilters();
  const site = f.siteObj;
  if (!site) return null;
  return (
    <div className="space-y-4" key={site.id}>
      <ConsentCard site={site} />
      <RetentionCard site={site} />
      <VisitorCard site={site} />
      <RulesCard />
    </div>
  );
}
