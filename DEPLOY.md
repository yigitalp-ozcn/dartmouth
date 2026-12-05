# Coolify'da kurulum

Uygulama üç servisten oluşur: `db` (Postgres 16), `api` (FastAPI, takip kodu, toplama, demo mağaza) ve `web` (Next.js panel). Dışarıya yalnızca `web:3000` açılır. `/api/*`, `/t.js`, `/t-config`, `/collect`, `/record`, `/store/*` ve `/health` istekleri `web` üzerinden `api`'ye iletilir, böylece her şey tek alan adında çalışır.

## 1. Kaynağı oluştur
1. Coolify'da **New Resource → Docker Compose** seç, repoyu bağla, dalı `core-analytics` yap.
2. Compose dosyası `docker-compose.yml`, build context kök dizindir; başka ayar gerekmez.
3. **Domains** bölümünde alan adını yalnızca `web` servisine ve **3000** portuna ver (ör. `https://analytics.ornek.com`). `api` ve `db` servislerine alan adı verme.

## 2. Ortam değişkenleri
| Değişken | Değer |
| --- | --- |
| `POSTGRES_PASSWORD` | Uzun, rastgele bir parola |
| `PUBLIC_API_URL` | `https://analytics.ornek.com`: takip kodu bu adresten yüklenir, mutlaka `https` olmalı |
| `WEB_ORIGINS` | `https://analytics.ornek.com`: `/api/*` yalnızca bu adrese açıktır |
| `PANEL_PASSWORD` | Panel ve `/api/*` için şifre; boş bırakılırsa panel herkese açıktır |

Meta reklam hesabı bağlantısı için `META_*` ve `TOKEN_ENCRYPTION_KEY` değişkenleri gerekir; adım adım liste `META.md`'de. Başka değişken gerekmez. `DATABASE_URL`, `DATA_DIR`, `STORE_URL` ve `INTERNAL_API_URL` compose içinde ayarlı.

## 3. Deploy
**Deploy**'a bas. İlk build Chromium indirdiği için birkaç dakika sürer. Sağlık kontrolleri: `api` için `/health`, `web` için de `/health` (web üzerinden api'ye gider). İkisi de yeşil olunca panel açılır.

Kalıcı veri iki volume'da durur; silinmemeleri gerekir:
- `pgdata`: veritabanı
- `appdata`: oturum kayıtları ve ısı haritası görüntüleri (`/data`)

## 4. Örnek veri (isteğe bağlı, demo için)
Coolify'da `api` servisinin **Terminal** sekmesinden sırayla çalıştır:

```sh
python -m app.seed.record   # demo mağazada Playwright ile gerçek oturum kayıtları üretir (bir kez)
python -m app.seed          # "demo" sitesine 28 günlük örnek veri yükler ve kayıtları bağlar
```

İlk komut kayıtları `appdata` volume'una yazar; sonraki deploylarda tekrar gerekmez.

**Canlı ziyaretçiyi göstermek:** Örnek veriye sahte canlı ziyaretçi eklenmez. Panelde Genel bakış açıkken başka bir sekmede `https://<api alan adı>/store/` mağazasını gez (reklamdan gelmiş gibi görünmesi için sonuna `?ad_id=120210000000000001` ekleyebilirsin). Birkaç saniye içinde Genel bakıştaki “Şu an sitede” göstergesinde görünürsün; liste 10 saniyede bir yenilenir ve son 5 dakikada olay gönderen ziyaretleri gösterir. Mağaza trafiği yalnızca `PUBLIC_API_URL` adresinden gelirse `demo` sitesine yazılır, o yüzden bu değişken API'nin gerçek adresi olmalı.

## 5. Gerçek siteye kurulum
Panelde **Kurulum** sihirbazı siteyi ekler ve şu tek satırı verir:

```html
<script async src="https://analytics.ornek.com/t.js" data-site="SITE_ID"></script>
```

Bunu sitenin `<head>` bölümüne ekle; ilk olay birkaç saniye içinde sihirbazda görünür. Reklam ve kampanya linklerine `utm_source`, `utm_medium`, `utm_campaign` ve `ad_id` parametrelerini eklemek için sihirbazın 3. adımındaki metni kopyala.

## Sorun giderme
- **Takip kodu yüklenmiyor ya da "mixed content" hatası:** `PUBLIC_API_URL` `https` ile başlamalı. Değiştirdikten sonra yeniden deploy et.
- **Panelde veri yok:** `api` loglarında `/collect` isteklerine bak. Tarayıcı konsolunda `t.js` 404 veriyorsa build'in tracker aşaması başarısız olmuştur.
- **Isı haritası görüntüsü yok:** `api` konteyneri demo mağazaya `http://api:8000/store` adresinden ulaşır. Gerçek sitelerde görüntü, sayfanın kendi adresinden alınır; site dışarıdan erişilebilir olmalıdır.
