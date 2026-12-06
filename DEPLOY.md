# Coolify'da kurulum

Uygulama üç servisten oluşur: `db` (Postgres 16), `api` (FastAPI, takip kodu, toplama, demo mağaza) ve `web` (Next.js panel). Dışarıya yalnızca `web:3000` açılır. `/api/*`, `/t.js`, `/t-config`, `/collect`, `/record`, `/store/*` ve `/health` istekleri `web` üzerinden `api`'ye iletilir, böylece her şey tek alan adında çalışır.

## 1. Kaynağı oluştur
1. Coolify'da **New Resource → Docker Compose** seç, repoyu bağla, dalı **`main`** yap. Deploy dalı `main`dir; özellik dalları (ör. `feature/final`) onaydan sonra `main`e birleştirilir ve Coolify webhook'u o push ile deploy eder.
2. Compose dosyası `docker-compose.yml`, build context kök dizindir; başka ayar gerekmez.
3. **Domains** bölümünde alan adını yalnızca `web` servisine ve **3000** portuna ver (ör. `https://analytics.ornek.com`). `api` ve `db` servislerine alan adı verme.

## 2. Ortam değişkenleri
| Değişken | Değer |
| --- | --- |
| `POSTGRES_PASSWORD` | Uzun, rastgele bir parola |
| `PUBLIC_API_URL` | `https://analytics.ornek.com`: takip kodu bu adresten yüklenir, mutlaka `https` olmalı |
| `WEB_ORIGINS` | `https://analytics.ornek.com`: `/api/*` yalnızca bu adrese açıktır |
| `AUTH_SECRET` | E-posta/şifre hesaplarının oturum çerezini imzalar (uzun, rastgele bir değer). API ve web servisinde **aynı** olmalı. Değiştirmek tüm hesapların oturumunu kapatır. |
| `PANEL_PASSWORD` | Yönetici şifresi: giriş ekranındaki “Yönetici şifresiyle giriş” ile tüm siteleri görür. **Production'da `AUTH_SECRET` ve `PANEL_PASSWORD`'den en az biri zorunlu:** ikisi de boşsa API açılmaz ve web 503 döner. Yalnız yerel geliştirmede ikisi de boş bırakılabilir. Hesaplardan önce oluşturulmuş sitelerin sahibi yoktur; bir hesaba vermek için: `uv run python -m app.maintenance.users --claim e-posta@ornek.com --all-unowned --apply`. Landing formundan gelen talepler: `uv run python -m app.maintenance.leads`. |
| `ENV` | İsteğe bağlı. `production` yazılırsa adres ne olursa olsun production kuralları uygulanır. |
| `SOURCE_COMMIT` | Coolify bunu kendisi doldurur (gerekirse **Include Source Commit in Build** ayarını aç); `/health` cevabındaki `commit` alanı buradan gelir. |
| `ENABLE_DEMO_SITE` | İsteğe bağlı. `1` olursa API açılışta boş `demo` örnek site satırını oluşturur. Varsayılan kapalı: ilk ziyaret onboarding akışına (`/setup`) gider. |

Meta reklam hesabı bağlantısı için `META_*` ve `TOKEN_ENCRYPTION_KEY` değişkenleri gerekir; adım adım liste `META.md`'de. Başka değişken gerekmez. `DATABASE_URL`, `DATA_DIR`, `STORE_URL` ve `INTERNAL_API_URL` compose içinde ayarlı.

## 3. Deploy
**Deploy**'a bas. İlk build Chromium indirdiği için birkaç dakika sürer. Sağlık kontrolleri: `api` için `/health`, `web` için de `/health` (web üzerinden api'ye gider). İkisi de yeşil olunca panel açılır.

Hangi sürümün canlıda olduğunu görmek için:

```sh
curl https://analytics.ornek.com/health
# {"status":"ok","commit":"<git commit>"}
```

`commit` `unknown` görünüyorsa `SOURCE_COMMIT` build'e geçmiyordur; yukarıdaki ayarı kontrol et.

Kalıcı veri iki volume'da durur; silinmemeleri gerekir:
- `pgdata`: veritabanı
- `appdata`: oturum kayıtları ve ısı haritası görüntüleri (`/data`)

## 4. Örnek veri (isteğe bağlı, demo için)
Deploy ve API başlangıcı seed çalıştırmaz; `demo` satırı yalnız `ENABLE_DEMO_SITE=1` ile ya da seed ile oluşur. Boş demo site satırının varlığı örnek veri yüklendiği
anlamına gelmez. Ayrı kayıt ortamında üretilen şablonlar hazır olduğunda Coolify `api` servisinde
önce salt okunur manifest üret ve kullanıcıya göster:

```sh
python -m app.seed > reviewed-seed.json
# Yalnız aynı manifest için açık kullanıcı onayından sonra:
python -m app.seed --apply --plan reviewed-seed.json
```

Önizleme DB/dosya değiştirmez ve Meta çağrısı yapmaz; eksik şema/şablon varsa uygulamadan önce çöz.
Manifest veri veya şablon değişince geçersiz olur. Uygulama `demo` satırını silmez; yalnız sentetik
veriyi yeniler, gerçek oturum/kayıt/sohbetleri ve diğer siteleri korur. Demo'nun gerçek OAuth token'ı
örnek bağlantıyla değiştirilir ve başka siteye aktarılmaz. Şablon üretiminin açık yazma adımı ve
olay temizliği dahil bakım kuralları [README.md](README.md) içindedir. Güncel 28 günlük senaryoyu
yenilemek otomatik değildir; yeni manifest ve onay gerekir. `appdata` kalıcı volume'u korunur.

**Canlı ziyaretçiyi göstermek:** Örnek veriye sahte canlı ziyaretçi eklenmez. Panelde Genel bakış açıkken başka bir sekmede `https://<api alan adı>/store/` mağazasını gez (reklamdan gelmiş gibi görünmesi için sonuna `?ad_id=120210000000000001` ekleyebilirsin). Birkaç saniye içinde Genel bakıştaki “Şu an sitede” göstergesinde görünürsün; liste 10 saniyede bir yenilenir ve son 5 dakikada olay gönderen ziyaretleri gösterir. Mağaza trafiği yalnızca `PUBLIC_API_URL` adresinden gelirse `demo` sitesine yazılır, o yüzden bu değişken API'nin gerçek adresi olmalı.

### Demo hesabı
Sunum için tek bir hesap örnek sitenin (`demo`) sahibi olur; e-posta ve şifreyle girince bütün ekranlar örnek
senaryoyla dolu açılır (kaybettiren video reklamı, ölçüm denetimi, huni düşüşü, zorlanma, hatalar, kalite skoru,
Meta Pixel ve CAPI önizlemesi). Coolify'da uygulamanın **Post-deployment command**'ı (container: `api`):

```sh
python -m app.maintenance.demo_account --email demo@gmail.com --password demo --apply
```

Her deploy'dan sonra çalışır ve aynı sonucu verir: site yoksa oluşturur, örnek veri yoksa ya da en yeni oturumu bir
günden eskiyse 90 günlük örnek veriyi bugüne göre yeniden üretir (yaklaşık 2–3 dakika), hesabı oluşturur ya da şifresini sıfırlar ve
siteyi bu hesaba verir. Site örnek site olarak kalır: Meta'ya istek atmaz, başka hesaplara salt okunur görünür.
Hesap sitenin sahibi olduğu için şifreyi bilen ayarları değiştirebilir; sunumdan sonra komutu kaldırıp şifreyi
değiştirmek için aynı komutu başka `--password` ile çalıştır. Oturum kayıtları için `/data/templates` şablonları
gerekir; yoksa veri yine üretilir, yalnız oynatıcıda kayıt görünmez.

## 5. Gerçek siteye kurulum
Panelde **Kurulum** sihirbazı siteyi ekler ve şu tek satırı verir:

```html
<script async src="https://analytics.ornek.com/t.js" data-site="SITE_ID"></script>
```

Bunu sitenin `<head>` bölümüne ekle; ilk olay birkaç saniye içinde sihirbazda görünür. Reklam ve kampanya linklerine `utm_source`, `utm_medium`, `utm_campaign` ve `ad_id` parametrelerini eklemek için sihirbazın 3. adımındaki metni kopyala.

## Sorun giderme
- **Takip kodu yüklenmiyor ya da "mixed content" hatası:** `PUBLIC_API_URL` `https` ile başlamalı. Değiştirdikten sonra yeniden deploy et.
- **Panelde veri yok:** `api` loglarında `/collect` isteklerine bak. Tarayıcı konsolunda `t.js` 404 veriyorsa build'in tracker aşaması başarısız olmuştur.
- **Zorlanma puanı boş (—):** Oturumlar kapandıktan (30 dakika etkinliksiz) sonra API içindeki iş 5 dakikada bir puanlar; gece son 35 günü yeniden hesaplar. Hemen hesaplamak için `api` konteynerinde `python -m app.maintenance.frustration --all`. İş `FRUSTRATION_DISABLED=1` ile kapanır.
- **Isı haritası görüntüsü yok:** `api` konteyneri demo mağazaya `http://api:8000/store` adresinden ulaşır. Gerçek sitelerde görüntü, sayfanın kendi adresinden alınır; site dışarıdan erişilebilir olmalıdır.

## Site silme
Siteler ve bütün verileri (oturumlar, olaylar, kayıt ve anlık görüntü dosyaları) `api` servisinde silinir; geri alınamaz.

```bash
python -m app.maintenance.sites                       # siteleri listele
python -m app.maintenance.sites --delete ID1 ID2       # önizleme
python -m app.maintenance.sites --delete ID1 ID2 --apply
```

Shell yoksa: `DELETE /api/sites/{id}?confirm={id}`.
