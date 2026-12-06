# adnostic.

**Reklama harcanan paranın tıklamadan sonra nerede kaybolduğunu bulan, yapay zekâ destekli veri analisti.**

| | |
| --- | --- |
| **Takım** | Dartmouth |
| **Kategori** | A4: Martech & AI Tools |
| **Canlı uygulama** | https://dartmouth.crawagency.com | https://dartmouth.crawagency.com/dashboard
| **Demo hesabı** | E-posta: `demo@gmail.com` · Şifre: `demo` |
| **Ana model** | Meta Muse Glimmer (`meta/muse-glimmer-30b`, OpenRouter üzerinden) |

---

## Özet

### Problem

Bir e-ticaret sitesi Meta'da reklam verir. Meta "tıklama aldın" der, site "satış yok" der. Arada ne olduğunu kimse görmez:
- Ziyaretçi mobilde beden tablosunu açıp çıkmış olabilir.
- Ödeme sayfasında bir hata çıkmış olabilir.
- Pixel satın almayı iki kez saymış ve reklam olduğundan iyi görünüyor olabilir.

Reklam paneli tıklamayı ve harcamayı, site analitiği sayfa görüntülemeyi gösterir. İkisini birleştirip "sorun reklamda mı, sitede mi?" sorusunu cevaplamak bir analist gerektirir. Küçük ve orta ölçekli satıcıların çoğunda bu analist yoktur. Bütçe harcanır ama neyin düzeltileceği bilinmez; hatta işe yarayan bir reklam, ölçüm hatası yüzünden "satış getirmiyor" diye kapatılabilir.

### Çözüm

Adnostic, ziyaretçileri tanıyıp reklam bütçesini kazandıran kitleye yönlendirmeye yardım eden, yapay zekâ destekli bir reklam analitiği aracıdır. Dört adımda çalışır:

1. **Topla.** Meta reklam verisini salt okunur bağlantıyla (`ads_read`) çeker. Siteye eklenen tek satırlık takip kodu, ziyaretçinin tıklamadan **sonra** yaptığı her şeyi kaydeder: sayfalar, tıklamalar, kaydırma, öfkeli tıklamalar, hatalar ve oturum kayıtları. Pixel ve Conversions API durumu da izlenir.
2. **Tanı.** Her oturuma, ilk 60 saniyedeki davranışına bakarak 0–1 arası bir satın alma olasılığı verilir (ziyaretçi kalite skoru). Veri azken açıklanabilir bir puan tablosu kullanılır. Yeterli veri biriktiğinde site için kendi verisiyle ayrı bir makine öğrenmesi modeli eğitilir.
3. **Karşılaştır.** Her reklamın harcaması, getirdiği ziyaretçilerin kalitesi ve dönüşümü yan yana konur. Sorunun yeri ayrılır:
   - **Reklamda:** reklam niteliksiz ziyaretçi getiriyor (yanlış kitle ya da vaat).
   - **Sitede:** ziyaretçi nitelikli ama bir huni adımında, bir hatada ya da kötü bir deneyimde kayboluyor.
   - **Ölçümde:** Meta'nın saydığı dönüşüm, sitede gerçekleşenle tutmuyor (Pixel/CAPI farkı).
4. **Öner.** Veri analisti ajan oturumları ve metrikleri kendisi inceler, bir hipotez kurar ve bunu kohort testiyle sınar. Testi geçen bulguyu kanıt oturumlarıyla birlikte, kayba etkisine göre sıralı bir öneri olarak yazar. Öneri işletme sahibinin onayına düşer; son kararı o verir.

Böylece şu sorular tek panelde cevaplanır:

- **Hangi reklam ne kadar para kaybettiriyor?** Her reklamın dönüşümü diğer reklamların ortalamasıyla kıyaslanır, aradaki fark TL olarak gösterilir ("Para nereye kaçıyor?").
- **Sorun nerede?** Reklamda mı, sitede mi, ölçümde mi?
- **Ne yapmalı?** Ajanın kanıtlı ve sıralı önerileri.

### Neyi farklı yapıyor?

- **Hedeflenen ↔ gelen müşteri karşılaştırması.** Reklamın getirdiği ziyaretçinin kalitesi ölçüldüğü için, düşük satışın hedeflemeden mi yoksa siteden mi kaynaklandığı ayrılabilir.
- **Uydurma sayı yok.** Ajanın cevabındaki her sayı, veri katmanının döndürdüğü sayılarla karşılaştırılır. Ajan sayı üretmez, yalnızca okuduğu veriye dayanarak yanıt verir.
- **Gizlilik.** Meta'da yalnızca okuma izni istenir. Form alanları tarayıcıda maskelenir. E-posta, telefon, IBAN, kart ve TC kimlik numarası modele gitmeden temizlenir.


## Özellikler

| Ekran | Ne gösterir |
| --- | --- |
| **Genel bakış** | Oturum, hedef ve dönüşüm trendleri; kural tabanlı durum özeti ve sıradaki adımlar; "şu an sitede" canlı ziyaretçiler |
| **Ajan** | Doğal dille soru sorulan veri analisti. Akıl yürütme adımları canlı görünür, bulgular onaya düşer |
| **Kampanyalar** | Meta kampanya, reklam seti ve reklam ağacı; reklam başına kaybedilen para; Ölçüm denetimi (Meta'nın saydığı ve bizim saydığımız); Pixel sağlığı |
| **Karşılaştırma / Yolculuk** | Kaynak, cihaz ve reklam kıyasları; ziyaretçinin reklamdan satışa kadar yolu |
| **Huni ve Yollar** | Adım adım düşüş; her adımdan sonra ziyaretçilerin nereye gittiği |
| **Oturumlar** | Oturum kayıtlarını izleme (rrweb), zorlanma işaretleri, yapay zekâ oturum özeti |
| **Hatalar / Isı haritası** | JS ve API hataları ve satışa etkileri; tıklama ve kaydırma ısı haritası |
| **Raporlar** | Olay ve kırılım seçerek kaydedilen özel raporlar |

## Teknoloji

| Katman | Teknolojiler |
| --- | --- |
| **Panel (web)** | Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui, TanStack Query, Recharts, rrweb-player |
| **API** | Python 3.12, FastAPI, Uvicorn, Pydantic, psycopg 3 |
| **Veritabanı** | PostgreSQL 16 |
| **Yapay zekâ** | LangChain 1.x ajanı (`create_agent`, araç çağırma), OpenRouter, Meta Muse Glimmer |
| **Makine öğrenmesi** | scikit-learn: lojistik regresyon ve HistGradientBoosting, olasılık kalibrasyonu |
| **Takip kodu** | Saf JavaScript + rrweb, esbuild ile tek dosyaya paketlenir (`/t.js`) |
| **Entegrasyonlar** | Meta Marketing API (yalnızca okuma, `ads_read`), Meta Conversions API, Playwright (ısı haritası ekran görüntüleri) |
| **Dağıtım** | Docker Compose, Coolify, Traefik |

## Mimari

```
   Müşterinin sitesi                          Meta
  ┌──────────────────┐                ┌──────────────────────┐
  │  <script t.js>   │                │ Marketing API (okuma)│
  │  rrweb kaydı     │                │ Conversions API      │
  └────────┬─────────┘                └──────────┬───────────┘
           │ /collect, /record                   │ reklam, harcama, Pixel
           ▼                                     ▼
  ┌────────────────────────────────────────────────────────────┐
  │ api  (FastAPI)                                             │
  │  collect/   olay ve kayıt toplama, bot ve kişisel veri     │
  │             süzgeci                                        │
  │  query/     metrik katmanı: huni, kayıp para, zorlanma,    │
  │             yollar, ölçüm denetimi, kalite skoru (ML)      │
  │  meta/      OAuth, senkronizasyon, CAPI gönderimi          │
  │  agent/     LangChain ajanı + 19 araç + sayı denetimi +    │
  │             maskeleme                                      │
  │  seed/      90 günlük deterministik demo verisi            │
  └───────────────┬────────────────────────────┬───────────────┘
                  │ SQL                        │ OpenRouter
                  ▼                            ▼
          PostgreSQL 16              Meta Muse Glimmer (LLM)
                  ▲
                  │ /api/* (aynı alan adı, proxy)
  ┌───────────────┴────────────────────────────────────────────┐
  │ web  (Next.js panel)                                       │
  └────────────────────────────────────────────────────────────┘
```

- Dışarıya yalnızca `web:3000` açılır. `/api/*`, `/t.js`, `/collect`, `/record` ve `/store/*` istekleri web üzerinden API'ye iletilir. Böylece her şey tek alan adında çalışır.
- **Metrikler tek yerde hesaplanır** (`api/app/query`). Panel, ajan ve uyarılar aynı fonksiyonları çağırır, bu yüzden ekranlar arasında sayılar tutarlıdır.
- Demo mağaza (`demo-store/`) API tarafından `/store/` altında sunulur ve gerçek takip koduyla çalışır.

## Yapay zekâ ajanı nasıl çalışır?

Ajan, cevabı tek seferde üreten bir sohbet botu değil. Araç kullanan bir **veri analistidir**:

1. **Bağlam:** Kullanıcının o an baktığı ekran (sayfa, tarih aralığı, filtreler, seçili reklam) soruya eklenir. "Bu reklam neden satmıyor?" sorusunda hangi reklamın kastedildiğini bilir.
2. **Araç seçimi (tool calling):** Model hangi veriye bakacağına kendisi karar verir. 19 araç vardır, başlıcaları:
   - **Genel durum:** `get_overview`, `compare`
   - **Reklam:** `get_ad_metrics`
   - **Site davranışı:** `get_funnel`, `get_paths`
   - **Oturumlar:** `list_sessions`, `get_session_timeline`, `summarize_sessions`
   - **Sorunlar:** `get_errors`, `get_frustration`, `get_element_metrics`
   - **Kitle ve ölçüm:** `get_audience_quality`, `get_pixel_health`
   - **Hipotez ve bulgu:** `compare_cohorts`, `draft_action`
   - **Serbest sorgu:** `query`
3. **Görünür akıl yürütme:** Model her araç çağrısından önce kısa bir "ne yapıyorum ve neden" cümlesi yazar. Panel bunu canlı bir zaman çizgisi olarak gösterir: "Analiz ediyor… 12 sn", adımlar ve süreleri.
4. **Hipotez testi:** "Neden satmıyor?" sorularında ajan şöyle ilerler:
   - Kaybın en büyük olduğu reklamı ve en zayıf huni adımını bulur.
   - Cihaz kırılımına bakar.
   - Düşen ve geçen oturumları okuyup ölçülebilir bir kural yazar (ör. "mobilde beden tablosunu açtı").
   - Bu kuralı `compare_cohorts` ile istatistiksel olarak sınar.
   - Yalnızca testi geçen hipotezi **yapılandırılmış bir bulgu** olarak kaydeder (`draft_action`: başlık, kanıt, öneri, kural). Bulgu kullanıcı onayına düşer.
5. **Sayı denetimi:** Modelin cevabındaki her sayı, araçların döndürdüğü sayılarla karşılaştırılır. Uydurma bir sayı bulunursa model bir kez düzeltmeye zorlanır. Yine düzelmezse cevap, yalnız doğrulanmış sayılar içeren bir şablona döner. Ajan **sayı üretmez**; sayıları sorgu katmanından alır.
6. **Gizlilik:** Araç çıktıları, soru ve sohbet geçmişi modele gitmeden önce maskelenir: e-posta, telefon, IBAN, kart ve TC kimlik numarası. Kişisel veri hiçbir zaman modelin özelliği (feature) olmaz.
7. **Sınırlar:** Bir inceleme en çok 15 araç çağrısı, 20 model çağrısı ve 150 saniye sürer. Sınıra gelince ajan temiz bir mesajla durur.

## Potansiyel müşteri skoru (makine öğrenmesi)

Her oturuma, **ilk 60 saniyedeki davranışına bakarak** 0–1 arası bir "satın almaya yakınlık" skoru verilir. Bu skor iki işe yarar:
- **Reklam kitlesinin kalitesini ölçmek:** Bir reklam az satış getiriyor olabilir ama gelen ziyaretçiler nitelikliyse sorun sitededir. Ziyaretçiler niteliksizse sorun reklamın hedeflemesindedir.
- **Meta'ya sinyal göndermek:** Nitelikli ziyaret, Conversions API ile `PostclickQualifiedVisit` olayı olarak Meta'ya gönderilebilir. Meta reklamı satın alma beklemeden optimize edebilir.

**Özellikler (feature).** İlk 60 saniyeden, ya da hedefe ulaşılan ana kadar, hesaplanır:
- **Davranış:** sayfa sayısı, kaydırma derinliği, ürün/fiyat sayfası görme, sitenin özel olayları, sepete ekleme, form başlatma, tıklama sayısı, sorun işaretleri (öfkeli/ölü tıklama, JS/API hatası, yavaş yükleme), ilk etkileşime kadar geçen süre.
- **Bağlam:** cihaz, uygulama içi tarayıcı, giriş sayfası grubu, trafik kaynağı, günün saati (sin/cos ile kodlanır), geri gelen ziyaretçi.

**İki mod:**
- **Basit mod:** Veri azken çalışır. Açıklanabilir sabit bir puan tablosudur (ör. sepete ekledi +35, her sorun işareti −10).
- **Öğrenen mod:** Site en az 1000 oturum ve 50 hedefe ulaştığında her site için **kendi verisiyle** ayrı bir model eğitilir.
  - **Algoritma:** İki aday denenir: `StandardScaler + LogisticRegression` ve `HistGradientBoostingClassifier`. İkisi de `CalibratedClassifierCV` ile kalibre edilir (az veride sigmoid, en az 200 hedefte isotonic). Brier skoru en iyi olan aday seçilir.
  - **Doğrulama:** Zamana göre bölünür; verinin son %20'si test kümesidir. ROC AUC, PR AUC ve Brier skoru hesaplanır.
  - **Yayına alma kuralı:**
    - İlk model, test AUC değeri en az 0,60 ise devreye girer.
    - Yeni bir model, etkin modelin AUC değerini en az 0,01 geçmeli ve Brier skoru daha kötü olmamalıdır. Aksi halde eski model kalır, gerekçesi panelde yazılır.
  - **Açıklama:** Her skorun yanında en etkili üç neden gösterilir. Model önemi permutation importance ile hesaplanır.
  - **İzleme:** Model her gece yeniden eğitilir ve skor dağılımındaki kayma (drift) izlenir.

## Model kullanımı (Model Usage)

| Model | Nerede | Nasıl |
| --- | --- | --- |
| **Meta Muse Glimmer** (`meta/muse-glimmer-30b`) | Ajan ve oturum özetleri | OpenRouter'ın OpenAI uyumlu API'si üzerinden, LangChain `ChatOpenAI` ile. Araç çağırma (tool calling), canlı akış (streaming), yapılandırılmış bulgu kaydı |
| **scikit-learn modelleri** | Ziyaretçi kalite skoru | Site başına eğitilen lojistik regresyon ya da gradient boosting, kalibre edilmiş olasılık |

- **Kullanılan teknikler:**
  - **Tool calling:** 19 veri aracı.
  - **Yapılandırılmış çıktı:** `draft_action` bulgu şeması, kural dilbilgisi.
  - **Bağlamdan veri çekme (retrieval):** Ekran bağlamı, önceki bulgular ve oturum zaman çizgileri araçlarla getirilir.
  - **Doğrulama:** Sayı denetimi ve maskeleme.
- **Ayarlar:** Model `LLM_MODEL`, `LLM_BASE_URL` ve `LLM_API_KEY` ortam değişkenleriyle seçilir; OpenAI uyumlu her sağlayıcı çalışır. Anahtar yoksa ajan "Ajan kapalı" durumuna geçer. Panelin geri kalanı modelsiz çalışmaya devam eder.

## Çalıştırma

### Docker ile (önerilen)

```sh
cp .env.example .env          # yerelde değerler boş kalabilir
# Ajan için: .env içine LLM_API_KEY=<OpenRouter anahtarı>
docker compose up --build
```

Panel http://localhost:3000 adresinde açılır. Demo hesabını ve 90 günlük örnek veriyi yüklemek için:

```sh
docker compose exec api python -m app.maintenance.demo_account --email demo@gmail.com --password demo --apply
```

### Geliştirme ortamı

```sh
# Veritabanı (gömülü Postgres 16, 127.0.0.1:65200)
cd api && uv sync && uv run python dev_db.py

# API
cd api && uv run uvicorn app.main:app --reload --port 8000

# Panel
cd web && npm install && npm run dev

# Takip kodu (isteğe bağlı, yeniden paketlemek için)
cd tracker && npm install && npm run build
```

Testler: `cd api && uv run pytest` (backend ve Playwright ile panel e2e testleri).

### Ortam değişkenleri

Tam liste `.env.example` dosyasında. Başlıcaları:

| Değişken | Açıklama |
| --- | --- |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Ajan modeli (OpenRouter + Muse Glimmer) |
| `AUTH_SECRET` | Oturum çerezi imzası. Production'da zorunlu |
| `PUBLIC_API_URL`, `WEB_ORIGINS` | Uygulamanın dış adresi (https) |
| `POSTGRES_PASSWORD` | Veritabanı parolası |
| `META_*`, `TOKEN_ENCRYPTION_KEY` | Meta reklam hesabı bağlantısı (isteğe bağlı) |

### Coolify'da yayınlama

Coolify'da kaynak tipi olarak **Docker Compose** seçilir; compose dosyası `docker-compose.yml`, dal `main`dir. Alan adı yalnızca `web` servisine ve 3000 portuna verilir. Demo hesabı için Post-deployment command (`api` container'ında) şudur:
`python -m app.maintenance.demo_account --email demo@gmail.com --password demo --apply`

## Proje yapısı

```
api/          FastAPI: toplama, metrikler, Meta, ajan, ML, demo verisi, testler
web/          Next.js panel
tracker/      Sitelere eklenen takip kodu (t.js)
demo-store/   Demo mağaza (takip kodu kurulu örnek site)
docker-compose.yml
```

## Ekran görüntüleri

Görüntüler canlı uygulamadan, demo hesabıyla alındı (örnek mağaza: Lina Studio, son 14 gün).

### Tanıtım sayfası

**Ana sayfa.** Ajan sohbeti demosu: soru, akıl yürütme adımları, sorunun yeri ve sıralı öneriler.

![Tanıtım sayfası](docs/screenshots/01-landing-hero.png)

**Nasıl çalışır.** Topla → Tanı → Karşılaştır → Öner.

![Nasıl çalışır](docs/screenshots/02-landing-nasil-calisir.png)

### Panel

**Genel bakış.** Kural tabanlı özet (en çok kaybettiren reklam, çift sayım, en büyük huni kaybı), sıradaki adımlar ve "Neden?" butonlu metrik kartları.

![Genel bakış](docs/screenshots/03-genel-bakis.png)

**Ajan.** Veri analistine doğal dille soru sorulur. Solda geçmiş sohbetler ve onay bekleyen öneriler bulunur.

![Ajan](docs/screenshots/04-ajan.png)

**Kampanyalar › Harcama.** Dönem özeti ve "Para nereye kaçıyor?": reklamlar kaybettirdikleri paraya göre sıralanır, çubuğun kırmızı kısmı kaybedilen parayı gösterir.

![Kampanyalar](docs/screenshots/05-kampanyalar.png)

**Huni.** Adım adım düşüş, cihaz kırılımı, en büyük kayıp ve düşen oturumlara geçiş.

![Huni](docs/screenshots/06-huni.png)

**Ölçüm denetimi.** Her reklam için Meta'nın saydığı dönüşüm ile bizim saydığımız yan yana; fazla ve eksik sayım işaretlenir.

![Ölçüm denetimi](docs/screenshots/07-olcum-denetimi.png)

**Pixel sağlığı.** Bizim kaydımız, Pixel, Conversions API ve Meta raporu; Pixel'in eksik olduğu sayfalar ve yüklenmediği tarayıcılar.

![Pixel sağlığı](docs/screenshots/08-pixel-sagligi.png)

**Hatalar.** JS ve API hata grupları, etkilenen reklamlar, örnek oturumlar ve satışa etkisi.

![Hatalar](docs/screenshots/09-hatalar.png)

**Karşılaştırma.** Reklam × cihaz dönüşüm ısı tablosu; son ya da ilk tıklama atfı, az veri uyarısı.

![Karşılaştırma](docs/screenshots/10-karsilastirma.png)

**Kalite modeli.** Öğrenen moddaki ziyaretçi kalite modeli: AUC, PR-AUC, Brier, kalibrasyon ve en güçlü özellikler.

![Kalite modeli](docs/screenshots/11-kalite-modeli.png)
