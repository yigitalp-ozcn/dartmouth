// Landing page and solution pages: every user-facing Turkish string lives here (design.md "Landing").
// Prices are placeholders until pricing is decided: search for PLACEHOLDER.
import { BRAND } from "./copy";

export const LANDING = {
  meta: {
    title: `${BRAND} — Reklamdan sonra ne olduğunu gör`,
    description: "Meta reklam harcamanı sitedeki gerçek ziyaretçi davranışına bağla: hangi reklamın para kaybettirdiğini, ziyaretçinin nerede takıldığını ve nedenini tek panelde gör.",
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
    { slug: "e-ticaret", title: "E-ticaret markaları", body: "Sepetten ödemeye kaybı reklam bazında gör.", icon: "ShoppingBag" },
    { slug: "ajanslar", title: "Sosyal medya ajansları", body: "Müşteri analizini saatler yerine dakikalarda bitir.", icon: "Users" },
  ],
  hero: {
    titleA: "Reklama tıklayan ziyaretçi sitende",
    titleB: "ne yaşıyor?",
    sub: `${BRAND}, Meta reklam harcamanı sitedeki gerçek davranışa bağlar: hangi reklamın para kaybettirdiğini, ziyaretçinin nerede takıldığını ve nedenini tek panelde gösterir.`,
    primary: "Ücretsiz başla",
    secondary: "Detaylı bilgi al",
    note: "Kurulum tek satır kod · Meta'da yalnızca okuma izni",
    demo: {
      ad: "Meta reklamı · Yaz koleksiyonu %30",
      page: "/urun/keten-gomlek",
      live: "Canlı oturum",
      events: [
        { t: "00:02", text: "Reklamdan ürün sayfasına geldi", tone: "muted" },
        { t: "00:09", text: "Beden tablosunu açtı", tone: "muted" },
        { t: "00:21", text: "Sepete ekledi", tone: "success" },
        { t: "00:34", text: "“Ödemeye geç” butonuna 4 kez tıkladı", tone: "warning" },
        { t: "00:36", text: "JS hatası: ödeme formu yüklenmedi", tone: "danger" },
        { t: "00:41", text: "Siteden çıktı", tone: "danger" },
      ],
      score: "Hayal kırıklığı skoru",
      states: ["Kaydediliyor", "Sinyal bulundu", "Etki hesaplandı"],
      loss: "Bu sorunun bu reklamdaki payı",
      lossValue: "≈ ₺1.840 / gün",
    },
  },
  strip: [
    { icon: "PlayCircle", title: "Oturum kayıtları", body: "Ziyaretçinin ekranını olduğu gibi izle." },
    { icon: "Gauge", title: "Hayal kırıklığı skoru", body: "Öfke tıklaması, hata ve yavaşlık tek skorda." },
    { icon: "Megaphone", title: "Meta entegrasyonu", body: "Salt okunur; reklamlarına dokunmaz." },
    { icon: "Sparkles", title: "Yapay zekâ analisti", body: "Bulguyu kanıt oturumlarıyla getirir." },
    { icon: "Flame", title: "Isı haritaları", body: "Tıklama ve kaydırma, cihaz bazında." },
    { icon: "ShieldCheck", title: "KVKK uyumlu", body: "Form alanları kaynağında maskelenir." },
  ],
  value: {
    title: "Tıklamadan sonrası artık kara kutu değil.",
    body: "Reklam paneli sana tıklamayı ve harcamayı söyler; site analitiği sayfa görüntülemeyi. Aradaki boşlukta para kaybedersin. Postclick ikisini aynı ekranda birleştirir.",
    points: [
      { title: "Reklam ve site aynı ekranda", body: "Her reklamın harcaması, getirdiği oturumlar ve dönüşümü yan yana." },
      { title: "Kanıtla gelen bulgular", body: "Her bulgu ölçülebilir bir kurala, bir kohort testine ve izlenebilir oturumlara dayanır." },
      { title: "Ölçüm denetimi", body: "Meta'nın saydığı dönüşümle sitende gerçekleşeni karşılaştır; eksik ya da fazla sayımı yakala." },
    ],
    feedTitle: "Yapay zekâ analisti çalışıyor",
    feed: [
      { kind: "info", title: "Meta verisi alındı", body: "12 reklam · son 14 gün · ₺48.200 harcama" },
      { kind: "work", title: "Oturumlar tarandı", body: "1.240 oturum, 5 reklamdan geldi" },
      { kind: "signal", title: "Sinyal bulundu", body: "Ödeme butonunda öfke tıklaması, mobil Safari" },
      { kind: "test", title: "Kohort testi", body: "Bu sinyali yaşayanlar %1,2, diğerleri %4,8 dönüştü · p < 0,05" },
      { kind: "money", title: "Etki hesaplandı", body: "Reklam “Yaz %30” kaybının ≈ %38'i bu sorundan" },
      { kind: "done", title: "Bulgu onayına sunuldu", body: "3 kanıt oturumu eklendi" },
    ],
  },
  features: {
    title: "Reklamdan satışa giden yolun tamamı",
    sub: "Kurulumdan bulguya kadar ihtiyacın olan her şey tek panelde.",
    funnel: {
      title: "Huni ve yolculuk",
      body: "Ziyaretçinin hangi adımda koptuğunu reklam, cihaz ve kaynak bazında gör.",
      steps: ["Reklam", "Ürün", "Sepet", "Ödeme", "Satın alma"],
      values: ["1.240", "812", "264", "131", "58"],
    },
    errors: {
      title: "Hata grupları",
      body: "JS ve API hataları gruplanır; kaç oturumu ve ne kadar parayı etkilediği görünür.",
      rows: [
        { label: "TypeError: payment is undefined", meta: "142 oturum" },
        { label: "POST /api/cart 500", meta: "37 oturum" },
        { label: "Yavaş yükleme · /odeme", meta: "88 oturum" },
      ],
    },
    install: {
      title: "Dakikalar içinde kurulum",
      body: "Tek satır script ya da mevcut altyapın.",
      items: ["Script", "Google Tag Manager", "Shopify", "WordPress", "Meta", "UTM"],
    },
    loss: {
      title: "Kaybedilen para",
      body: "Her reklam diğerlerinin ortalamasıyla kıyaslanır; aradaki fark harcamanın boşa giden kısmıdır. Sorun reklamda mı sitede mi, ayrı ayrı görürsün.",
      head: ["Reklam", "Harcama", "Dönüşüm", "Kayıp"],
      rows: [
        { name: "Yaz %30 · Video", spend: "₺14.200", conv: "%1,4", loss: "₺6.150", w: 0.82 },
        { name: "Keten gömlek · Carousel", spend: "₺9.800", conv: "%2,9", loss: "₺1.320", w: 0.24 },
        { name: "Yeni sezon · Reels", spend: "₺11.400", conv: "%3,8", loss: "₺0", w: 0.02 },
      ],
      tag: "Sorun sitede",
    },
  },
  useCases: {
    title: "Kimler için?",
    sub: "Reklam bütçesi yöneten ve sonucunu kanıtla anlatması gereken ekipler için.",
    more: "Detayları gör",
  },
  trust: {
    eyebrow: "Güvenlik ve gizlilik",
    title: "KVKK uyumlu, salt okunur, kaynağında maskeli.",
    body: "Postclick Meta'dan yalnızca okuma izni (ads_read) ister; reklamlarında hiçbir şeyi değiştiremez. Ziyaretçi verisi senin kontrolündedir.",
    more: "Detaylı bilgi al",
    boxTitle: "Güvenlik özellikleri",
    items: [
      "Meta'da yalnızca ads_read izni, şifreli saklanan erişim anahtarı",
      "Form alanları ve hassas metin tarayıcıda, gönderilmeden maskelenir",
      "Onay (consent) modları ve site bazında veri saklama süresi",
      "Ziyaretçi verisini dışa aktarma ve silme",
      "Her hesap yalnızca kendi sitelerini görür",
    ],
  },
  pricing: {
    eyebrow: "Fiyatlandırma",
    title: "Büyüdükçe ölçeklenen paketler",
    sub: "Hesap oluşturmak ücretsiz, kredi kartı gerekmez. Paketi siten büyüdükçe seç.", // PLACEHOLDER terms
    monthly: "Aylık",
    yearly: "Yıllık",
    yearlyNote: "2 ay bizden",
    perMonth: "/ay",
    billedYearly: "yıllık faturalandırılır",
    popular: "En çok tercih edilen",
    cta: "Ücretsiz başla",
    contactCta: "Detaylı bilgi al",
    // PLACEHOLDER prices (TRY, monthly). Yearly = monthly × 10 / 12.
    plans: [
      {
        key: "baslangic", name: "Başlangıç", price: 1490, popular: false,
        body: "Tek markası olan ve reklamdan sonrasını görmeye başlayan işletmeler.",
        features: ["1 site", "Aylık 10.000 oturum", "Oturum kayıtları ve ısı haritaları", "Hayal kırıklığı skoru", "Huni ve yolculuk analizi"],
      },
      {
        key: "buyume", name: "Büyüme", price: 3990, popular: true,
        body: "Meta'ya düzenli bütçe ayıran ve kaybı reklam bazında görmek isteyen markalar.",
        features: ["3 site", "Aylık 50.000 oturum", "Meta entegrasyonu ve kaybedilen para", "Yapay zekâ analisti ve bulgular", "Ani artış uyarıları", "Ölçüm denetimi"],
      },
      {
        key: "ajans", name: "Ajans", price: 9990, popular: false,
        body: "Birden çok müşteri hesabını yöneten sosyal medya ve performans ajansları.",
        features: ["10 müşteri sitesi", "Aylık 250.000 oturum", "Büyüme paketindeki her şey", "Müşteri bazında raporlar", "Öncelikli destek"],
      },
    ],
    custom: "Daha fazla site ya da oturum mu lazım?",
    customCta: "Detaylı bilgi al",
  },
  faq: {
    title: "Sık sorulan sorular",
    items: [
      { q: "Kurulum ne kadar sürer?", a: "Sitene tek satır script eklemen ya da Google Tag Manager, Shopify veya WordPress yöntemlerinden birini seçmen yeterli. İlk ziyaret birkaç dakika içinde panelde görünür." },
      { q: "Meta hesabıma erişim vermek güvenli mi?", a: "Postclick yalnızca ads_read (okuma) izni ister. Reklam oluşturamaz, bütçe değiştiremez, hiçbir şeyi yayından kaldıramaz. Erişim anahtarı şifreli saklanır ve bağlantıyı istediğin an kesebilirsin." },
      { q: "KVKK açısından nasıl çalışıyor?", a: "Form alanları ve işaretlediğin hassas alanlar tarayıcıda, sunucuya gönderilmeden maskelenir. Onay modları, veri saklama süreleri ve ziyaretçi verisini dışa aktarma/silme araçları panelde hazır." },
      { q: "Sitemi yavaşlatır mı?", a: "Takip kodu asenkron yüklenir ve sayfanın açılmasını beklemez. Kayıt verisi parçalar hâlinde, arka planda gönderilir." },
      { q: "Ajans olarak birden çok müşteriyi yönetebilir miyim?", a: "Evet. Her müşteri sitesi ayrı bir site olarak eklenir; veriler birbirine karışmaz. Ajans paketi birden çok müşteri sitesi için tasarlandı." },
      { q: "Ücretsiz deneyebilir miyim?", a: "Hesabını ücretsiz oluşturup siteni bağlayabilir, ilk verilerini panelde görebilirsin. Paket ve deneme koşulları için “Detaylı bilgi al” formundan bize yaz." }, // PLACEHOLDER terms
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
      { value: "ecommerce", label: "E-ticaret markası" },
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

/** Solution pages (/cozumler/[slug]). Draft copy, to be refined with real cases. */
export const SOLUTIONS: Record<string, {
  eyebrow: string; title: string; sub: string; problemTitle: string; problems: { title: string; body: string }[];
  solutionTitle: string; solutions: { title: string; body: string }[]; resultTitle: string;
  results: { title: string; body: string }[]; ctaTitle: string; ctaBody: string;
}> = {
  "e-ticaret": {
    eyebrow: "E-ticaret markaları",
    title: "Reklam bütçen sepette mi kayboluyor, ödemede mi?",
    sub: "Meta reklamın tıklama getiriyor ama satış gelmiyorsa, sorunun reklamda mı sitede mi olduğunu tahmin etmek zorunda değilsin.",
    problemTitle: "Bugün ne oluyor?",
    problems: [
      { title: "Tıklama var, satış yok", body: "Reklam paneli iyi görünüyor; site analitiği sadece sayfa görüntülemesi söylüyor. Arada ne olduğu belirsiz." },
      { title: "Hatalar sessizce para yakar", body: "Mobilde açılmayan bir ödeme formu ya da yavaş bir sepet sayfası, kimse fark etmeden günlerce bütçe tüketir." },
      { title: "Meta ile site uyuşmuyor", body: "Meta'nın saydığı satın almalarla sitedeki siparişler tutmaz; hangisine güveneceğini bilemezsin." },
    ],
    solutionTitle: "Postclick ile",
    solutions: [
      { title: "Reklam bazında kaybedilen para", body: "Her reklamın, diğerlerinin ortalaması kadar dönüştürseydi getireceği sonuçla farkı TL olarak görünür." },
      { title: "Kanıt oturumları", body: "Öfke tıklaması, hata ve yavaşlık yaşayan oturumları izle; sorunu ekip arkadaşına linkle göster." },
      { title: "Ölçüm denetimi", body: "Meta sayımını sitedeki gerçek hedeflerle karşılaştır; piksel ya da dönüşüm API'si sorunlarını yakala." },
    ],
    resultTitle: "Ne kazanırsın?",
    results: [
      { title: "Bütçeyi doğru reklama", body: "Para kaybettiren reklamı kapatmadan önce sorunun sitede olup olmadığını bilirsin." },
      { title: "Daha hızlı düzeltme", body: "Geliştirici ekibine tahmin değil, izlenebilir oturum ve hata grubu gönderirsin." },
      { title: "Güvenilir rakamlar", body: "Raporladığın dönüşüm, sitende gerçekten olanla aynı olur." },
    ],
    ctaTitle: "Mağazanda ne olduğunu görmeye hazır mısın?",
    ctaBody: "Siteni dakikalar içinde bağla ya da ekibimizden detaylı bilgi al.",
  },
  ajanslar: {
    eyebrow: "Sosyal medya ajansları",
    title: "Müşteri raporunu saatlerce değil, dakikalar içinde hazırla.",
    sub: "Reklam verisini, site davranışını ve dönüşümü elle birleştirmek ekibinin haftasını alıyor. Postclick bu analizi her müşteri için hazır getirir.",
    problemTitle: "Bugün ne oluyor?",
    problems: [
      { title: "Veri analizi zaman yiyor", body: "Meta, GA ve müşterinin paneli arasında tablo birleştirmek her ay aynı saatleri tüketiyor." },
      { title: "“Reklam çalışmıyor” tartışması", body: "Satış düştüğünde suç reklama kalıyor; sorunun sitede olduğunu kanıtlamak zor." },
      { title: "Kişi başına sınırlı müşteri", body: "Analiz elle yapıldıkça bir uzmanın yönetebileceği müşteri sayısı sınırlı kalıyor." },
    ],
    solutionTitle: "Postclick ile",
    solutions: [
      { title: "Her müşteri ayrı site", body: "Müşteri sitelerini ayrı ayrı ekle; veriler birbirine karışmaz, her biri kendi paneline sahip olur." },
      { title: "Yapay zekâ analisti", body: "“Bu reklam neden kaybettiriyor?” sorusuna kanıt oturumları ve kohort testiyle yanıt gelir." },
      { title: "Hazır raporlar", body: "Kampanya, huni ve karşılaştırma raporlarını kaydet; her ay yeniden kurma." },
    ],
    resultTitle: "Ne kazanırsın?",
    results: [
      { title: "Zaman ve insan gücü tasarrufu", body: "Veri birleştirme ve analiz aşaması otomatikleşir; ekip strateji ve kreatife odaklanır." },
      { title: "Kanıtla konuşan raporlar", body: "Müşteriye “sorun ödeme sayfasında” demek yerine o oturumu gösterirsin." },
      { title: "Daha fazla müşteri, aynı ekip", body: "Analiz yükü azaldıkça her uzman daha fazla hesabı yönetebilir." },
    ],
    ctaTitle: "Ajansının analiz yükünü hafifletelim.",
    ctaBody: "Ajans paketi ve çoklu müşteri kurulumu için detaylı bilgi al.",
  },
};
