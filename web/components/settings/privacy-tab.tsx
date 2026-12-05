import { EyeOff, Link2, ServerCog, ShieldCheck } from "lucide-react";

const ITEMS = [
  { icon: EyeOff, title: "Girdi alanları maskelenir", body: "Şifre, e-posta, kart gibi tüm form alanları kayıtta ve olaylarda yıldızlanır. Yazılan değerler toplanmaz; yalnızca formun gönderildiği bilinir." },
  { icon: Link2, title: "URL parametreleri temizlenir", body: "Adreslerdeki parametreler silinir; yalnızca utm_* ve ad_id, adset_id, campaign_id (reklam eşleştirme) saklanır." },
  { icon: ServerCog, title: "Veri senin sunucunda", body: "Olaylar ve oturum kayıtları Postclick sunucusunda tutulur; üçüncü taraf reklam ağlarıyla paylaşılmaz." },
  { icon: ShieldCheck, title: "KVKK ve GDPR", body: "Ziyaretçi kimliği tarayıcıda rastgele üretilir; ad, e-posta gibi kişisel veri toplanmaz. Sitenin gizlilik politikasında analitik kullanımını belirtmeni ve gerekiyorsa çerez onayına bağlamanı öneririz." },
];

export function PrivacyTab() {
  return (
    <section className="rounded-xl border bg-card p-5 shadow-sm">
      <h2 className="text-base font-semibold">Gizlilik</h2>
      <p className="text-sm text-muted-foreground">Postclick neyi toplar, neyi toplamaz.</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {ITEMS.map((i) => (
          <div key={i.title} className="flex gap-3 rounded-lg border p-4">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground"><i.icon className="size-4.5" /></span>
            <div><div className="text-sm font-semibold">{i.title}</div><p className="mt-0.5 text-sm text-muted-foreground">{i.body}</p></div>
          </div>
        ))}
      </div>
    </section>
  );
}
