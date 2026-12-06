# Veri motoru ve analitik temeli

Bu adım GrainQL'in çekirdeğini kurar: tek takip kodu, olay ve oturum verisi, kayıt oynatma ve bu verinin üstünde beş ekran. Her ekranın ilk sürümü ince tutulur ve hepsi reklama göre filtrelenir; farkımız orada.

## Ekranlar ve ilk sürümleri

Karşılaştırma tek bir soruyu cevaplar: hangi grup hedefe daha sık ulaşıyor? Raporlar ise kullanıcının kendi sorusunu seçip grafiğini kurduğu ekrandır. Hepsi aynı olay verisinden beslenir.

| Ekran | GrainQL'de ne yapıyor | Bizdeki ilk sürüm |
| --- | --- | --- |
| Genel bakış | Seçili hedefin sayısı, trend grafiği, dönüşüm oranı ve en çok dönüşüm getiren kaynaklar | Ziyaretçi, oturum, hedef ve dönüşüm oranı kartları; reklam ve kaynak tablosu |
| Oturumlar | Her ziyaretin listesi; tıklayınca ziyaret video gibi tekrar oynatılır | Reklam, cihaz ve "hedefe ulaştı mı" filtreli liste + kayıt oynatıcı |
| Isı haritası | Sayfa görüntüsü üstünde tıklama yoğunluğu ve kaydırma derinliği | Sayfa, cihaz ve reklam seçilir; tıklama haritası ve kaydırma haritası |
| Karşılaştırma | Bir hedefin dönüşüm oranını iki boyutlu tabloda gösterir (ör. satırlar cihaz, sütunlar trafik kaynağı); az ziyaretli hücreleri işaretler | Satırlar reklam, sütunlar cihaz; her hücrede oran ve "kaçta kaç" |
| Raporlar | Kendi grafiğini kurma: olay, ölçü ve kırılım seçilir ("son 30 günde satın alan ziyaretçiler, kaynağa göre") | Olay + ölçü (sayı, tekil ziyaretçi) + kırılım (reklam, cihaz, sayfa, kaynak) + tarih; çubuk ya da çizgi grafik |

## Mimari

&#91;embedded content: veri motoru mimarisi · toplama, depolama, sorgu, ekranlar\]

Ekranlar veritabanına doğrudan gitmez; hepsi aynı sorgu katmanını kullanır. Böylece Adım 4'teki ajan için ayrı sorgu yazılmaz ve Adım 2'deki Meta verisi aynı veritabanına eklenince her ekran onu da görür.

## Takip kodu neyi toplar

Kod kurulunca aşağıdaki olaylar kendiliğinden toplanır; işletmenin ayrıca olay tanımlaması gerekmez.

| Olay | Ne zaman | Taşıdığı bilgi |
| --- | --- | --- |
| `page_view` | Sayfa açılınca | Temizlenmiş URL, sayfa başlığı, nereden gelindiği, ekran genişliği |
| `click` | Her tıklamada | Tıklanan öğenin seçicisi ve metni, sayfadaki x/y konumu, sayfa genişliği |
| `scroll` | Sayfadan çıkarken | Ulaşılan en derin kaydırma yüzdesi |
| `form_start` | Bir form alanına ilk dokunulunca | Form kimliği (alan değerleri asla) |
| `form_submit` | Form gönderilince | Form kimliği |
| `form_abandon` | Form başlayıp gönderilmeden sayfa kapanınca | Son dokunulan alanın adı |
| `rage_click` | Kısa sürede aynı yere art arda tıklama | Öğenin seçicisi |
| `js_error` | Sayfada JavaScript hatası olunca | Hata mesajı, dosya, satır |
| `dead_click` | Etkileşimli görünen öğeye tıklandıktan sonra 1 sn içinde hiçbir şey olmayınca | Öğenin seçicisi |
| `api_error` | fetch/XHR yanıtı 400 ve üstü ya da ağ hatası | Durum, yöntem, URL yolu (gövde asla) |
| `slow_load` | Sayfa yüklenmesi 3 sn ve üstü | Yüklenme süresi |
| `pixel_event` | Sayfadaki Meta Pixel bir `track` çağrısı yapınca (iç olay; raporlarda görünmez) | Olay adı, `eventID` |

Kurallar:

- **Ziyaretçi ve oturum:** ziyaretçi kimliğinin nasıl saklandığı sitenin onay moduna bağlıdır (`persistent`, `daily`, `ask_first`; metrics.md "Consent mode"); 30 dakika hareketsizlikte yeni oturum başlar.
- **Reklam bilgisi:** ilk sayfada `ad_id`, UTM ve `fbclid` okunur, oturuma yazılır ve o oturumun tüm olaylarına eklenir. Ziyaretçinin ilk geldiği reklam ayrıca saklanır.
- **Hedefler:** panelde tanımlanır (bir olay, bir sayfa ziyareti ya da özel olay); takip kodu ayrıca bir şey göndermez. Özel olaylar için tek satırlık `track("olay_adi")` fonksiyonu vardır.
- **Gönderim:** olaylar birkaç saniyede bir ve sayfa kapanırken toplu gönderilir (`sendBeacon`).
- **Gizlilik:** form alanlarının değerleri hiç toplanmaz, kayıtta tüm alanlar ve `[data-pc-mask]` öğeleri maskelidir, `pc-block` öğeleri kaydedilmez; `ask_first` modunda onay gelene kadar kayıt başlamaz; URL'den UTM ve reklam parametreleri dışındaki parametreler silinir.
- **Kayıt:** hackathon trafiğinde her oturum kaydedilir; gerçek kullanımda örnekleme eklenir.

## Sonradan eklenenler

İlk sürümden sonra aynı olay verisinin üstüne kurulanlar (ayrıntı ve eşikler `contracts/metrics.md`'de):

- **Zorlanma puanı:** oturum başına 0–100, sabit ağırlıklı kurallar (öfkeli ve ölü tıklama, hatalar, döngü, hızlı tüketim, düşük etkinlik); her puanın dökümü saklanır.
- **Etki kartı:** bir davranışı yaşayan oturumların dönüşümünü diğerleriyle kıyaslar (iki oran z-testi) ve reklam kaybındaki payını verir.
- **Hata grupları ve uyarılar:** `js_error` ve `api_error` gruplanır; ani artışlar üst çubuktaki zile düşer.
- **Ziyaretçi kalite skoru:** her oturum için 0–1 tahmin. Veri azken kural tabanlı (Basit mod), yeterli veri olunca sitenin kendi verisiyle scikit-learn ile eğitilen model (Öğrenen mod); her gece yeniden eğitilir, yeni model yalnız eskisini geçerse aktif olur.
- **Meta Pixel ve Conversions API:** seçilen Pixel'e hedef olayları sunucudan gönderilir (Pixel ile aynı `event_id`, Meta tekilleştirir); Pixel sağlığı sekmesi Pixel'in kaçırdığı olayları ve yüklenmediği sayfaları gösterir.

## Ekranlar nasıl yapılır

Her ekran bir API ucundan beslenir; hepsi tarih aralığı ve `ad_id` filtresi alır.

### Genel bakış

- `GET /api/overview`: ziyaretçi, oturum, hedef sayısı, dönüşüm oranı ve önceki döneme göre değişim; reklam ve kaynak bazında tablo.
- Ekran: dört kart, günlük çizgi grafik, reklam tablosu.

### Oturumlar ve oynatıcı

- `GET /api/sessions`: süre, sayfa sayısı, ulaşılan son adım, ardı ardına tıklama veya hata olup olmadığı; reklam, cihaz ve "hedefe ulaştı mı" filtreleri.
- `GET /api/sessions/{id}/recording`: diskteki kayıt parçalarını birleştirip döner.
- Ekran: liste + `rrweb-player`; oynatıcının altında olayların zaman çizelgesi, tıklayınca o ana atlar.

### Isı haritası

- **Sayfa görüntüsü:** yeni bir sayfa ilk görüldüğünde Playwright o URL'yi 390 px (mobil) ve 1440 px (masaüstü) genişlikte açıp tam sayfa görüntüsünü kaydeder.
- **Tıklama haritası:** `click` olaylarındaki x/y konumları ekran genişliğine göre mobil ve masaüstü diye ayrılır, görüntünün genişliğine ölçeklenir. `GET /api/heatmap/clicks` noktaları döner, panel `simpleheat` ile görüntünün üstüne çizer.
- **Kaydırma haritası:** `scroll` olaylarından sayfanın her %10'luk diliminin ziyaretçilerin yüzde kaçı tarafından görüldüğü hesaplanır; görüntünün yanında renk şeridi olarak gösterilir.
- **Sınırı:** sayfa düzeni değişken sayfalarda noktalar kayabilir; ilk sürüm demo sitesi gibi sabit sayfalarda doğru çalışır. Sonraki sürüm tıklamayı öğenin seçicisine göre eşler.

### Karşılaştırma

- `GET /api/compare?goal=...&rows=ad&cols=device&metric=conversion`: her hücrede hedefe ulaşan oturum sayısı / toplam oturum, satır ve sütun toplamları.
- Ölçüler: dönüşüm oranı, ziyaretçi sayısı, olay sayısı. Satır ve sütun olarak reklam, cihaz, kaynak, tarayıcı seçilebilir.
- 30'dan az oturumlu hücreler soluk gösterilir.
- Ekran: rengi orana göre koyulaşan tablo; hücreye tıklayınca o gruptaki oturumlar açılır.

### Raporlar

- Tek uç: `POST /api/query`; gövdede olay, ölçü, kırılım, tarih aralığı, gruplama (toplam veya günlük) ve filtreler.
- SQL'i kullanıcı yazmaz; sorgu sadece izin verilen alan adlarından, parametreli olarak kurulur.
- Ekran: solda seçimler, ortada grafik (Recharts) ve tablo; "Kaydet" ile `saved_reports` tablosuna yazılır.
- İnceleme ajanı da aynı `/api/query` ucunu araç olarak kullanır; aynı kod iki iş görür.

## Yapım sırası

Çekirdek önce, ekranlar ajana en çok yarayandan en aza doğru. Saatler 36 saatlik plana göre tahminidir.

1. **Çekirdek (2–12. saat, şart):** takip kodu, `/collect`, `/record`, oturumlara ayırma, oturum listesi ve oynatıcı. Kontrol noktası 12. saat.
2. **Genel bakış (6–14. saat):** sahte veriyle başlar, çekirdek bitince gerçek veriye bağlanır.
3. **Karşılaştırma (12–16. saat):** reklam × cihaz tablosu; ajanın bulgularını da destekler.
4. **Isı haritası (14–20. saat):** Playwright görüntüsü, tıklama haritası, kaydırma haritası.
5. **Raporlar (18–22. saat):** sorgu ucu ajan için zaten yazılıyor; ekranı en sona kalır.

Zaman yetmezse şu sırayla kesilir: önce rapor ekranı (sorgu ucu kalır, ajan kullanır), sonra ısı haritasındaki kaydırma kısmı, sonra karşılaştırmadaki ölçü seçenekleri. Çekirdek ve oynatıcı kesilmez; ajan onlarsız çalışmaz.

Hackathon kuralları önceden yazılmış koda izin veriyorsa bu adımın tamamı hackathon'dan önce bitirilmeli; 36 saatin tamamı Meta bağlantısına ve ajana kalır.

## Ek teknolojiler

Ana tablodaki yığına bu adım için eklenenler:

| Araç | Ne için |
| --- | --- |
| Playwright (Python) | Isı haritası için sayfanın mobil ve masaüstü tam sayfa görüntüsü |
| `simpleheat` | Tıklama noktalarını görüntünün üstüne ısı haritası olarak çizmek (küçük bir JS kütüphanesi) |
| Recharts | Genel bakış ve raporlardaki grafikler |
| `user-agents` (Python) | Tarayıcı bilgisinden cihaz türü, tarayıcı ve işletim sistemini çıkarmak |
| Pydantic | `/collect` ucuna gelen olayları veri sözleşmesine göre doğrulamak (FastAPI ile gelir) |
