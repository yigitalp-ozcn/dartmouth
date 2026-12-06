// Landing page and solution pages: every user-facing Turkish string lives here (design.md "Landing").
// Rule: claim only what the panel actually does (README "Özellikler"). Prices follow the pitch deck.
import { BRAND } from "./copy";

export const LANDING = {
  meta: {
    title: `${BRAND} — Reklam paran nerede kayboluyor?`,
    description: "Meta reklam verini sitedeki ziyaretçi davranışıyla birleştiren yapay zekâ destekli reklam analitiği: sorunun reklamda mı, sitede mi, ölçümde mi olduğunu bulur ve neyi değiştireceğini söyler.",
  },
  nav: {
    product: "Ürün",
    how: "Nasıl çalışır",
    solutions: "Çözümler",
    pricing: "Fiyatlandırma",
    security: "Güvenlik",
    login: "Giriş yap",
    dashboard: "Dashboard",
    menu: "Menü",
  },
  solutions: [
    { slug: "reklamverenler", title: "Küçük ve orta ölçekli reklamverenler", body: "Meta'ya bütçe ayırıyor ama analist tutamıyorsan: paranın nerede kaybolduğunu reklam bazında, TL olarak gör. Hedefin satış, form ya da kayıt olabilir.", icon: "Megaphone" },
    { slug: "ajanslar", title: "Sosyal medya ajansları", body: "Birden çok reklamverenin hesabını yönetiyorsan: her müşterinin analizini saatler yerine dakikalarda bitir, sonucu kanıtla göster.", icon: "Users" },
  ],
  hero: {
    titleA: "Reklam paran",
    titleB: "nerede kayboluyor?",
    sub: `${BRAND}, Meta reklam verini sitedeki ziyaretçi davranışıyla birleştirir. Sorunun reklamda mı, sitede mi, ölçümde mi olduğunu bulur ve neyi değiştireceğini söyler.`,
    primary: "Ücretsiz başla",
    secondary: "Detaylı bilgi al",
    note: "Kurulum tek satır kod · Meta'da yalnızca okuma izni",
    demo: {
      agent: `${BRAND} ajanı`,
      live: "Veri analisti",
      question: "Bu hafta reklamdan neden satış gelmedi?",
      thinking: "Analiz ediyor…",
      thought: (n: number) => `${n} adımda analiz etti`,
      steps: [
        { icon: "Megaphone", text: "Reklam metrikleri alındı", meta: "12 reklam · son 7 gün" },
        { icon: "Filter", text: "En zayıf huni adımı bulundu", meta: "Ürün → Sepet" },
        { icon: "Smartphone", text: "Cihaz kırılımına bakıldı", meta: "mobilde düşüş" },
        { icon: "FlaskConical", text: "Kohort testi", meta: "hipotez doğrulandı" },
      ],
      answer: "Reklam hızlı alışveriş vadediyor, ama mobilde ziyaretçilerin çoğu beden seçimi adımında çıkıyor.",
      diagnosisLabel: "Sorunun yeri",
      diagnosis: ["Reklam", "Site", "Ölçüm"],
      diagnosisActive: 1,
      recs: ["Beden seçimini sadeleştir.", "Reklam mesajını sayfayla uyumlu yap."],
      approve: "Onayına sunuldu",
      input: "Ajana bir soru sor…",
    },
  },
  strip: [
    { icon: "Sparkles", title: "Yapay zekâ analisti", body: "Sorunu bulur, veriyle sınar, öneri yazar." },
    { icon: "Target", title: "Ziyaretçi kalite skoru", body: "İlk 60 saniyeden satın alma olasılığı." },
    { icon: "Wallet", title: "Kaybedilen para", body: "Her reklamın boşa giden harcaması, TL olarak." },
    { icon: "Scale", title: "Ölçüm denetimi", body: "Meta'nın saydığı ile sitende olan yan yana." },
    { icon: "PlayCircle", title: "Oturum kayıtları", body: "Kanıt oturumlarını ve ısı haritalarını izle." },
    { icon: "ShieldCheck", title: "Salt okunur, KVKK uyumlu", body: "Reklamlarına dokunmaz; kişisel veri maskelenir." },
  ],
  how: {
    eyebrow: "Nasıl çalışır",
    title: `${BRAND} ne yapar?`,
    quote: "Ziyaretçileri tanıyıp reklam bütçeni kazandıran kitleye yönlendiren, yapay zekâ destekli reklam analitiği.",
    steps: [
      {
        icon: "Database", n: "01", title: "Topla", tag: "Reklam + site verisi",
        body: "Meta reklam verisini salt okunur bağlantıyla, Pixel ve Conversions API durumunu ve sitedeki her ziyareti tek satırlık takip koduyla toplar.",
        items: ["Meta Marketing API (ads_read)", "Meta Pixel + Conversions API", "Sayfa, tıklama, hata, oturum kaydı"],
      },
      {
        icon: "Brain", n: "02", title: "Tanı", tag: "Ziyaretçiyi puanlar",
        body: "Her oturuma, ilk 60 saniyedeki davranışından satın alma olasılığı verir. Veri biriktikçe siten için kendi modeli eğitilir.",
        items: ["Basit mod: açıklanabilir puan tablosu", "Öğrenen mod: sitenin kendi verisiyle model", "Her skorun yanında en etkili 3 neden"],
      },
      {
        icon: "GitCompareArrows", n: "03", title: "Karşılaştır", tag: "Hedeflenen ↔ gelen",
        body: "Reklamın getirdiği ziyaretçinin kalitesini satışla karşılaştırır ve sorunun yerini ayırır.",
        items: ["Ziyaretçi niteliksiz → sorun reklamda (kitle)", "Ziyaretçi nitelikli, satış yok → sorun sitede", "Meta ile site uyuşmuyor → sorun ölçümde"],
      },
      {
        icon: "ListChecks", n: "04", title: "Öner", tag: "Neyi değiştireceğin",
        body: "Ajan hipotezini veriyle sınar ve yalnız testi geçen bulguyu, kanıt oturumlarıyla birlikte öneri olarak yazar.",
        items: ["Kayba etkisine göre sıralı öneriler", "Her bulgu kanıt oturumuyla gelir", "Son karar sende: onayla ya da reddet"],
      },
    ],
  },
  value: {
    eyebrow: "Yapay zekâ analisti",
    title: `Arkada bir analist çalışıyor: ${BRAND} ajanı.`,
    body: "Ajan tek seferde cevap üreten bir sohbet botu değil. Hangi veriye bakacağına kendisi karar verir; her adımını canlı görürsün.",
    points: [
      { title: "Veriyi kendisi toplar", body: "Meta reklam verisine, Pixel'e, huniye ve oturumlara kendi araçlarıyla bakar. Baktığın ekranı ve tarih aralığını bilir." },
      { title: "Nedeni kendisi bulur", body: "Sorunun reklamda mı, sitede mi, ölçümde mi olduğunu ayırır; hipotezini kohort testiyle sınar." },
      { title: "Öneri üretip sıralar", body: "Ne yapılması gerektiğini, etkisi en büyük olandan başlayarak yazar. Bulgu onayına düşer, son karar sende." },
      { title: "Uydurma sayı yok", body: "Cevaptaki her sayı veriyle karşılaştırılır; tutmayan sayı düzeltilir. Kişisel veri modele gitmeden maskelenir." },
    ],
    feedTitle: "Ajan analiz ediyor",
    feed: [
      { kind: "info", title: "Reklam metrikleri alındı", body: "12 reklam · son 14 gün · ₺48.200 harcama" },
      { kind: "work", title: "Huni ve cihaz kırılımı", body: "En büyük düşüş: ürün → sepet, mobilde" },
      { kind: "signal", title: "Oturumlar okundu", body: "Düşen oturumlarda ortak işaret: mobilde beden tablosu açılıp çıkılmış" },
      { kind: "test", title: "Kohort testi", body: "Bu kuralı yaşayanlar %1,2, diğerleri %4,8 dönüştü · p < 0,05" },
      { kind: "money", title: "Etki hesaplandı", body: "Reklam “Yaz %30” kaybının ≈ %38'i bu sorundan" },
      { kind: "done", title: "Bulgu onayına sunuldu", body: "Öneri + 3 kanıt oturumu eklendi" },
    ],
  },
  features: {
    title: "Reklamdan satışa giden yolun tamamı",
    sub: "Sorunun yerini bulmak için gereken her ekran tek panelde.",
    audience: {
      title: "Hedeflenen ↔ gelen ziyaretçi",
      body: "Her reklamın getirdiği ziyaretçilerin ne kadarının nitelikli olduğunu gör. Az satan reklam nitelikli ziyaretçi getiriyorsa sorun sitede, getirmiyorsa hedeflemede.",
      head: ["Reklam", "Kaliteli ziyaretçi payı"],
      rows: [
        { name: "Yaz %30 · Video", share: 0.18, tag: "Sorun reklamda", tone: "ad" },
        { name: "Keten gömlek · Carousel", share: 0.46, tag: "Sorun sitede", tone: "site" },
        { name: "Yeni sezon · Reels", share: 0.52, tag: "Sağlıklı", tone: "ok" },
      ],
      note: "Kalite bir tahmindir, ölçülmüş dönüşüm değildir.",
    },
    funnel: {
      title: "Huni ve yolculuk",
      body: "Ziyaretçinin hangi adımda koptuğunu reklam, cihaz ve kaynak bazında gör.",
      steps: ["Reklam", "Ürün", "Sepet", "Ödeme", "Satın alma"],
      values: ["1.240", "812", "264", "131", "58"],
    },
    audit: {
      title: "Ölçüm denetimi ve Pixel sağlığı",
      body: "Bizim kaydımız, Pixel, Conversions API ve Meta raporu yan yana. Eksik ya da çift sayımı yakala.",
      rows: [
        { label: "Sitede gerçekleşen", value: "58" },
        { label: "Pixel", value: "116" },
        { label: "Conversions API", value: "0" },
        { label: "Meta raporu", value: "112" },
      ],
      warn: "Meta fazla sayıyor · Pixel satın almayı iki kez gönderiyor",
    },
    errors: {
      title: "Hata grupları",
      body: "JS ve API hataları gruplanır; hangi reklamın ziyaretçisini ve kaç oturumu etkilediği görünür.",
      rows: [
        { label: "TypeError: payment is undefined", meta: "142 oturum" },
        { label: "POST /api/cart 500", meta: "37 oturum" },
        { label: "Yavaş yükleme · /odeme", meta: "88 oturum" },
      ],
    },
    install: {
      title: "Dakikalar içinde kurulum",
      body: "Tek satır takip kodu; Google Tag Manager, Shopify ve WordPress için adım adım talimat.",
      items: ["Script", "Google Tag Manager", "Shopify", "WordPress", "Meta", "UTM"],
    },
    loss: {
      title: "Para nereye kaçıyor?",
      body: "Her reklam diğerlerinin ortalamasıyla kıyaslanır; aradaki fark harcamanın boşa giden kısmıdır. Reklamlar kayba göre sıralanır, her satırda “Neden?” ile ajana sorarsın.",
      head: ["Reklam", "Harcama", "Dönüşüm", "Kayıp"],
      rows: [
        { name: "Yaz %30 · Video", spend: "₺14.200", conv: "%1,4", loss: "₺6.150", w: 0.82 },
        { name: "Keten gömlek · Carousel", spend: "₺9.800", conv: "%2,9", loss: "₺1.320", w: 0.24 },
        { name: "Yeni sezon · Reels", spend: "₺11.400", conv: "%3,8", loss: "₺0", w: 0.02 },
      ],
      tag: "Neden?",
    },
  },
  useCases: {
    title: "Kimler için?",
    sub: "Meta'da reklam veren küçük ve orta ölçekli işletmeler ve onların reklamlarını yöneten ajanslar için. Analiz ekibin yoksa analistin biz oluruz.",
    more: "Detayları gör",
  },
  trust: {
    eyebrow: "Güvenlik ve gizlilik",
    title: "KVKK uyumlu, salt okunur, kaynağında maskeli.",
    body: `${BRAND} Meta'dan yalnızca okuma izni (ads_read) ister; reklamlarında hiçbir şeyi değiştiremez. Ziyaretçi verisi senin kontrolündedir.`,
    more: "Detaylı bilgi al",
    boxTitle: "Güvenlik özellikleri",
    items: [
      "Meta'da yalnızca ads_read izni, şifreli saklanan erişim anahtarı",
      "Form alanları ve hassas metin tarayıcıda, gönderilmeden maskelenir",
      "E-posta, telefon, IBAN, kart ve TC kimlik no. yapay zekâya gitmeden maskelenir",
      "Onay (consent) modları ve site bazında veri saklama süresi",
      "Ziyaretçi verisini dışa aktarma ve silme",
      "Her hesap yalnızca kendi sitelerini görür",
    ],
  },
  pricing: {
    eyebrow: "Fiyatlandırma",
    title: "Ücretsiz başla, büyüdükçe yüksel.",
    sub: "Aylık abonelik. Fiyat, analiz edilen ziyaret sayısıyla ölçeklenir.",
    perMonth: "/ay",
    popular: "En popüler",
    cta: "Ücretsiz başla",
    ctaPaid: "Başla",
    contactCta: "Teklif al",
    quote: "Teklif",
    plans: [
      {
        key: "free", name: "Free", segment: "Ücretsiz giriş", price: 0, visits: "0–5K ziyaret / ay", popular: false,
        features: ["Temel reklam özeti", "Sınırlı davranış analizi"],
      },
      {
        key: "basic", name: "Basic", segment: "Küçük satıcı", price: 39, visits: "5K–50K ziyaret / ay", popular: false,
        features: ["Reklam + site analizi", "Hedef müşteri uyumu"],
      },
      {
        key: "growth", name: "Growth", segment: "Büyüyen satıcı", price: 99, visits: "50K–250K ziyaret / ay", popular: true,
        features: ["Basic'teki her şey", "5 kat daha fazla ziyaret"],
      },
      {
        key: "premium", name: "Premium", segment: "Orta ölçekli satıcı", price: 249, visits: "250K–1M ziyaret / ay", popular: false,
        features: ["Yüksek ziyaret hacmi", "Öncelikli teşhis"],
      },
      {
        key: "enterprise", name: "Enterprise", segment: "Çoklu marka", price: null, visits: "1M+ ziyaret / ay", popular: false,
        features: ["Çoklu marka", "Çoklu reklam hesabı"],
      },
    ] as { key: string; name: string; segment: string; price: number | null; visits: string; popular: boolean; features: string[] }[],
    custom: "Ajans olarak birden çok markayı mı yönetiyorsun?",
    customCta: "Detaylı bilgi al",
  },
  faq: {
    title: "Sık sorulan sorular",
    items: [
      { q: "Kurulum ne kadar sürer?", a: "Sitene tek satır script eklemen yeterli; Google Tag Manager, Shopify ve WordPress için adım adım talimat panelde. İlk ziyaret birkaç dakika içinde panelde görünür." },
      { q: "Meta hesabıma erişim vermek güvenli mi?", a: `${BRAND} yalnızca ads_read (okuma) izni ister. Reklam oluşturamaz, bütçe değiştiremez, hiçbir şeyi yayından kaldıramaz. Erişim anahtarı şifreli saklanır ve bağlantıyı istediğin an kesebilirsin.` },
      { q: "Yapay zekâ ajanı sayı uydurur mu?", a: "Ajan sayı üretmez; sayıları veri katmanından alır. Cevaptaki her sayı araçların döndürdüğü sayılarla karşılaştırılır, tutmayan sayı düzeltilir. Bulgular da ancak istatistiksel testi geçerse önerilir ve senin onayına düşer." },
      { q: "Ziyaretçi kalite skoru nedir?", a: "Her oturumun ilk 60 saniyesindeki davranışından hesaplanan satın alma olasılığıdır. Veri azken açıklanabilir bir puan tablosu kullanılır; yeterli veri birikince siten için kendi modeli eğitilir. Bir tahmindir; kişisel veri ve ziyaretçi kimliği modelde kullanılmaz." },
      { q: "KVKK açısından nasıl çalışıyor?", a: "Form alanları ve işaretlediğin hassas alanlar tarayıcıda, sunucuya gönderilmeden maskelenir. Onay modları, veri saklama süreleri ve ziyaretçi verisini dışa aktarma/silme araçları panelde hazır." },
      { q: "Sitemi yavaşlatır mı?", a: "Takip kodu asenkron yüklenir ve sayfanın açılmasını beklemez. Kayıt verisi parçalar hâlinde, arka planda gönderilir." },
      { q: "Ajans olarak birden çok müşteriyi yönetebilir miyim?", a: "Evet. Her müşteri sitesi ayrı bir site olarak eklenir; veriler birbirine karışmaz. Çoklu marka ve çoklu reklam hesabı için Enterprise paketi var." },
      { q: "Ücretsiz deneyebilir miyim?", a: "Evet. Free paket ayda 5.000 ziyarete kadar ücretsiz, kredi kartı gerekmez. İstersen önce demo mağaza verisiyle paneli gez." },
    ],
  },
  contact: {
    eyebrow: "Detaylı bilgi al",
    title: "Reklam bütçenin nereye gittiğini birlikte görelim.",
    body: "Bize birkaç satırla işini anlat; sitene ve reklam yapına uygun kurulumu ve paketi birlikte belirleyelim.",
    name: "Ad soyad",
    email: "E-posta",
    company: "Şirket / marka",
    kind: "İşletme türü",
    kinds: [
      { value: "ecommerce", label: "Reklamveren (marka / işletme)" },
      { value: "agency", label: "Sosyal medya / performans ajansı" },
      { value: "other", label: "Diğer" },
    ],
    budget: "Aylık reklam bütçesi (isteğe bağlı)",
    budgets: ["", "₺25.000'den az", "₺25.000 – ₺100.000", "₺100.000 – ₺500.000", "₺500.000'den fazla"],
    budgetNone: "Seç",
    message: "Mesajın (isteğe bağlı)",
    submit: "Gönder",
    sending: "Gönderiliyor…",
    successTitle: "Teşekkürler!",
    successBody: "Mesajın bize ulaştı. 1 iş günü içinde e-postayla dönüyoruz.",
    error: "Gönderilemedi. Lütfen tekrar dene.",
    note: "Bilgilerini yalnızca seninle iletişim kurmak için kullanırız.",
  },
  footer: {
    rights: "Tüm hakları saklıdır.",
    links: [
      { label: "Güvenlik", href: "/#guvenlik" },
      { label: "Fiyatlandırma", href: "/#fiyatlandirma" },
      { label: "İletişim", href: "/#iletisim" },
    ],
  },
};

/** Solution pages (/cozumler/[slug]). */
export const SOLUTIONS: Record<string, {
  eyebrow: string; title: string; sub: string; problemTitle: string; problems: { title: string; body: string }[];
  solutionTitle: string; solutions: { title: string; body: string }[]; resultTitle: string;
  results: { title: string; body: string }[]; ctaTitle: string; ctaBody: string;
}> = {
  reklamverenler: {
    eyebrow: "Küçük ve orta ölçekli reklamverenler",
    title: "Reklam bütçen nerede kayboluyor: reklamda mı, sitede mi?",
    sub: "Meta'ya her ay bütçe ayırıyorsun ama analiz ekibin yok. Reklam tıklama getiriyor ama satış, form ya da kayıt gelmiyorsa, sorunun reklamda mı sitede mi olduğunu tahmin etmek zorunda değilsin.",
    problemTitle: "Bugün ne oluyor?",
    problems: [
      { title: "Tıklama var, sonuç yok", body: "Reklam paneli iyi görünüyor; site analitiği sadece sayfa görüntülemesi söylüyor. Satışın ya da formun neden gelmediği belirsiz." },
      { title: "Yanlış kitle mi, kötü sayfa mı?", body: "Hedeflediğin müşteriyle sitene gelen müşteri farklı olabilir; küçük bir ekipte bunu görecek araç ve analist yok." },
      { title: "Meta ile site uyuşmuyor", body: "Meta'nın saydığı dönüşümlerle sitedeki sipariş ve başvurular tutmaz; işe yarayan reklam yanlışlıkla kapatılabilir." },
    ],
    solutionTitle: `${BRAND} ile`,
    solutions: [
      { title: "Reklam bazında kaybedilen para", body: "Her reklamın, diğerlerinin ortalaması kadar dönüştürseydi getireceği sonuçla farkı TL olarak görünür; reklamlar kayba göre sıralanır." },
      { title: "Ziyaretçi kalite skoru", body: "Reklamın getirdiği ziyaretçilerin satın almaya ya da form doldurmaya ne kadar yakın olduğunu gör; sorun kitlede mi sayfada mı, ayır." },
      { title: "Yapay zekâ analisti", body: "“Bu reklam neden satmıyor?” diye sor; ajan veriye bakar, hipotezini sınar ve kanıt oturumlarıyla öneri getirir." },
      { title: "Ölçüm denetimi", body: "Meta sayımını sitedeki gerçek hedeflerle karşılaştır; Pixel ya da Conversions API sorunlarını yakala." },
    ],
    resultTitle: "Ne kazanırsın?",
    results: [
      { title: "Bütçeyi doğru reklama", body: "Para kaybettiren reklamı kapatmadan önce sorunun sitede olup olmadığını bilirsin." },
      { title: "Daha hızlı düzeltme", body: "Geliştirici ekibine tahmin değil, izlenebilir oturum ve hata grubu gönderirsin." },
      { title: "Güvenilir rakamlar", body: "Raporladığın dönüşüm, sitende gerçekten olanla aynı olur." },
    ],
    ctaTitle: "Reklamından sonra sitende ne olduğunu görmeye hazır mısın?",
    ctaBody: "Siteni dakikalar içinde bağla ya da ekibimizden detaylı bilgi al.",
  },
  ajanslar: {
    eyebrow: "Sosyal medya ajansları",
    title: "Müşteri raporunu saatlerce değil, dakikalar içinde hazırla.",
    sub: `Reklam verisini, site davranışını ve dönüşümü elle birleştirmek ekibinin haftasını alıyor. ${BRAND} bu analizi her müşteri için hazır getirir.`,
    problemTitle: "Bugün ne oluyor?",
    problems: [
      { title: "Veri analizi zaman yiyor", body: "Meta, analitik aracı ve müşterinin paneli arasında tablo birleştirmek her ay aynı saatleri tüketiyor." },
      { title: "“Reklam çalışmıyor” tartışması", body: "Satış düştüğünde suç reklama kalıyor; sorunun sitede olduğunu kanıtlamak zor." },
      { title: "Kişi başına sınırlı müşteri", body: "Analiz elle yapıldıkça bir uzmanın yönetebileceği müşteri sayısı sınırlı kalıyor." },
    ],
    solutionTitle: `${BRAND} ile`,
    solutions: [
      { title: "Her müşteri ayrı site", body: "Müşteri sitelerini ayrı ayrı ekle; veriler birbirine karışmaz, her biri kendi paneline sahip olur." },
      { title: "Yapay zekâ analisti", body: "“Bu reklam neden kaybettiriyor?” sorusuna kanıt oturumları ve kohort testiyle yanıt gelir." },
      { title: "Sorunun yeri ayrı ayrı", body: "Ziyaretçi kalite skoru ve ölçüm denetimiyle sorunun reklamda, sitede ya da ölçümde olduğunu müşteriye gösterirsin." },
      { title: "Kayıtlı raporlar", body: "Kendi raporlarını kur ve kaydet, CSV olarak indir; her ay yeniden kurma." },
    ],
    resultTitle: "Ne kazanırsın?",
    results: [
      { title: "Zaman ve insan gücü tasarrufu", body: "Veri birleştirme ve analiz aşaması otomatikleşir; ekip strateji ve kreatife odaklanır." },
      { title: "Kanıtla konuşan raporlar", body: "Müşteriye “sorun ödeme sayfasında” demek yerine o oturumu gösterirsin." },
      { title: "Daha fazla müşteri, aynı ekip", body: "Analiz yükü azaldıkça her uzman daha fazla hesabı yönetebilir." },
    ],
    ctaTitle: "Ajansının analiz yükünü hafifletelim.",
    ctaBody: "Çoklu marka ve çoklu reklam hesabı kurulumu için detaylı bilgi al.",
  },
};
