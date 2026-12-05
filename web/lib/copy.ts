// ALL user-facing Turkish strings live here. Rename the product in one place.
export const BRAND = "Postclick";

export const NAV = {
  top: [
    { href: "/", label: "Genel bakış", icon: "LayoutDashboard" },
  ],
  analysis: {
    title: "Analiz",
    items: [
      { href: "/campaigns", label: "Kampanyalar", icon: "Megaphone" },
      { href: "/reports", label: "Raporlar", icon: "BarChart3" },
      { href: "/compare", label: "Karşılaştırma", icon: "Columns3" },
      { href: "/funnel", label: "Huni", icon: "Filter" },
      { href: "/sessions", label: "Oturumlar", icon: "PlayCircle" },
      { href: "/heatmap", label: "Isı haritası", icon: "Flame" },
    ],
  },
  bottom: [
    { href: "/events", label: "Olaylar ve hedefler", icon: "Zap" },
    { href: "/settings", label: "Ayarlar", icon: "Settings" },
  ],
} as const;

export const PAGES: Record<string, { title: string; description: string; empty: { title: string; body: string; cta?: string } }> = {
  "/": { title: "Genel bakış", description: "Ziyaretçi trafiğini, hedefleri ve kampanya dönüşümlerini izle.", empty: { title: "Henüz veri yok", body: "Takip kodunu kurduğunda sitene gelen ziyaretleri ve hedefleri burada görebilirsin.", cta: "Takip kodunu kur" } },
  "/campaigns": { title: "Kampanyalar", description: "Ziyaretçileri ve hedef dönüşümlerini trafik kaynağına, UTM kampanyasına ve reklam kimliğine göre incele.", empty: { title: "Henüz oturum yok", body: "Seçili tarih ve filtrelerle eşleşen bir ziyaret olduğunda burada görünür." } },
  "/reports": { title: "Raporlar", description: "Bir olayı seç, kırılımı seç, raporu kaydet.", empty: { title: "Henüz kayıtlı rapor yok", body: "Bir olay ve kırılım seçip raporu oluştur; kaydettiklerin burada durur." } },
  "/compare": { title: "Karşılaştırma", description: "Reklam, cihaz ve kaynakları yan yana koy; dönüşüm farkını gör.", empty: { title: "Karşılaştırılacak veri yok", body: "Seçili aralıkta yeterli oturum yok. Tarih aralığını genişletmeyi dene." } },
  "/funnel": { title: "Huni", description: "İnsanlar iniş sayfasından satın almaya giderken nerede düşüyor?", empty: { title: "Huni verisi yok", body: "Seçili aralıkta bu hunideki adımlara ulaşan oturum yok." } },
  "/sessions": { title: "Oturumlar", description: "Tek tek ziyaretleri izle; öfkeli tıklama ve hata olanları süz.", empty: { title: "Oturum bulunamadı", body: "Bu filtrelere uyan oturum yok. Filtreleri temizleyip tekrar dene." } },
  "/sessions/[id]": { title: "Oturum", description: "Ziyaretçinin bu oturumdaki yolculuğu.", empty: { title: "Oturum bulunamadı", body: "Bu kimlikle bir oturum yok." } },
  "/heatmap": { title: "Isı haritası", description: "Sayfada insanlar nereye tıklıyor, ne kadarını görüyor?", empty: { title: "Isı haritası için tıklama yok", body: "Seçili sayfa ve aralıkta kayıtlı tıklama yok." } },
  "/events": { title: "Olaylar ve hedefler", description: "Toplanan olaylar ve hangilerinin hedef sayıldığı.", empty: { title: "Henüz olay yok", body: "Takip kodu kurulunca gelen olaylar burada listelenir.", cta: "Takip kodunu kur" } },
  "/settings": { title: "Ayarlar", description: "Takip kodu, hedefler ve gizlilik ayarları.", empty: { title: "Ayar bulunamadı", body: "Önce bir site seç." } },
};

export const T = {
  sampleBand: "Örnek veri görüyorsunuz — takip kodunu kurunca kendi verin görünür.",
  sampleCta: "Takip kodunu kur",
  search: "Ara…",
  searchPlaceholder: "Sayfa, kampanya veya oturum kimliği ara…",
  searchEmpty: "Sonuç bulunamadı.",
  groupPages: "Sayfalar",
  groupCampaigns: "Kampanyalar",
  groupSessions: "Oturum",
  openSession: "Oturuma git",
  site: "Site",
  allAds: "Tüm reklam kimlikleri",
  adFilter: "Reklam kimliği",
  allDevices: "Tüm cihazlar",
  setup: "Kurulum",
  setupDone: "Kurulum tamamlandı",
  setupOpen: "Kurulum sayfasını aç",
  theme: "Tema",
  user: "Hesap",
  loading: "Yükleniyor…",
  errorTitle: "Veri alınamadı",
  errorBody: "Sunucuya ulaşılamıyor ya da bir hata oluştu. Biraz sonra tekrar dene.",
  retry: "Tekrar dene",
  noData: "Veri yok",
  ranges: { today: "Bugün", d7: "Son 7 gün", d14: "Son 14 gün", d30: "Son 30 gün", d90: "Son 90 gün", custom: "Özel" },
  rangeApply: "Uygula",
  // Overview
  goalCards: "Hedefler",
  chartTitle: "oturum sayısı",
  chartCurrent: "Bu dönem",
  chartPrev: "Önceki dönem",
  prevPeriod: "Önceki dönem",
  lowData: "Az veri",
  visitors: "Ziyaretçi",
  sessions: "Oturum",
  cvr: "Dönüşüm oranı",
};

export const EV = {
  eventsTitle: "Olaylar",
  eventsHint: "Sitede yakalanan olaylar. Hedef olarak işaretlediğin olaylar dönüşüm sayılır.",
  goalsTitle: "Hedefler",
  goalsHint: "Dönüşüm saydığın olaylar ve sayfalar. Birincil hedef, panelin her yerinde varsayılan olarak kullanılır.",
  noEvents: "Henüz olay yok",
  noEventsBody: "Takip kodu kurulunca gelen olaylar burada listelenir.",
  noGoals: "Henüz hedef tanımlı değil",
  noGoalsBody: "Bir olayı hedef olarak işaretle ya da yeni hedef ekle; dönüşümler ona göre sayılır.",
};
