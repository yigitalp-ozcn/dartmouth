# Meta bağlantısı: gerçek hesapla deneme kontrol listesi

Postclick, Meta'dan yalnızca okuma izni (`ads_read`) ister ve reklamlarda hiçbir şeyi değiştirmez. Bu liste Meta uygulamasının kurulumunu, `.env` değerlerini ve ilk denemeyi adım adım anlatır. Meta'nın ekran ve menü adları zaman zaman değişir; adlar birebir tutmazsa en yakın seçeneği kullan.

## 1. Meta uygulamasını oluştur
- [ ] [developers.facebook.com](https://developers.facebook.com) → **Uygulamalarım → Uygulama oluştur**.
- [ ] Kullanım durumu olarak **Diğer**, uygulama türü olarak **İşletme (Business)** seç.
- [ ] Uygulamayı reklam hesabının bağlı olduğu **Business portföyüne (Business Manager)** bağla.
- [ ] **Uygulama ayarları → Temel**:
  - **Uygulama kimliği** → `META_APP_ID`
  - **Uygulama gizli anahtarı** → `META_APP_SECRET`
  - **Uygulama alan adları**: panelin alan adı (ör. `analytics.ornek.com`)
  - Canlıya almak için gizlilik politikası URL'si gerekir. Geliştirme modunda şart değildir.
- [ ] **Uygulama ayarları → Gelişmiş → "Uygulama gizli anahtarı zorunlu"** seçeneğini açabilirsin. Postclick her isteğe `appsecret_proof` ekler.

## 2. Facebook Login for Business
- [ ] **Ürün ekle → Facebook Login for Business**.
- [ ] **Ayarlar**:
  - **Geçerli OAuth Yönlendirme URI'leri**: `https://ALAN_ADIN/api/meta/callback`. Bu değer `META_REDIRECT_URI` ile birebir aynı olmalı.
  - Yerelde denenecekse `http://localhost:3000/api/meta/callback` adresini de ekle.
  - **Client OAuth giriş** ve **Web OAuth giriş** açık olmalı. **HTTPS zorunlu** ve **katı mod** açık kalabilir.
- [ ] **Yapılandırmalar → Yapılandırma oluştur**:
  - Ad: ör. "Postclick salt okuma".
  - Giriş varyasyonu: **Genel**.
  - Erişim token'ı türü: **Kullanıcı erişim token'ı**.
  - Varlıklar: **Reklam hesapları**.
  - İzinler: yalnızca **ads_read**. `ads_management` gerekmez, ekleme.
  - Kaydettikten sonra görünen **Yapılandırma kimliği** → `META_CONFIG_ID`.

## 3. Takım rolleri (geliştirme modunda)
- [ ] Uygulama **Geliştirme** modundayken yalnızca uygulamada rolü olan kişiler giriş yapabilir.
- [ ] **Uygulama rolleri → Roller**: deneme yapacak kişiyi **Yönetici**, **Geliştirici** ya da **Test kullanıcısı** olarak ekle. Davet, kişinin Facebook hesabından kabul edilmeli.
- [ ] Bu kişinin reklam hesabında da yetkisi olmalı: **İşletme ayarları → Hesaplar → Reklam hesapları → Kişiler**, en az **Performansı görüntüle** (Analist).
- [ ] Rolü olmayan müşterilerin bağlanabilmesi için `ads_read` izninde **Gelişmiş erişim** gerekir. Bunun için Uygulama İncelemesi ve İşletme doğrulaması lazım; ilk deneme için gerekmez.

## 4. Alternatif: sistem kullanıcısı token'ı (OAuth olmadan)
Süresi dolmayan bir token istiyorsan ya da OAuth ekranını atlamak istiyorsan:
- [ ] **İşletme ayarları → Hesaplar → Uygulamalar**: uygulamanın işletmeye ekli olduğundan emin ol.
- [ ] **İşletme ayarları → Kullanıcılar → Sistem kullanıcıları → Ekle**. Rol olarak **Çalışan** yeterli.
- [ ] **Varlık ata → Reklam hesapları**: hesabı seç, **Performansı görüntüle** yetkisini ver.
- [ ] **Yeni token oluştur**:
  - Uygulama: bu uygulama.
  - Son kullanma: **Hiçbir zaman**.
  - İzin: yalnızca **ads_read**.
- [ ] Token'ı `META_ACCESS_TOKEN`'a yaz. `META_CONFIG_ID` bu durumda gerekmez, ama `META_APP_ID`, `META_APP_SECRET` ve `TOKEN_ENCRYPTION_KEY` yine gerekir.
- [ ] Postclick token'ı `debug_token` ile kontrol eder:
  - Süresiz token olduğu gibi kullanılır.
  - Süreli bir kullanıcı token'ı (ör. Graph API Explorer'dan) uzun ömürlü token'a çevrilir.
  - Çevrilemezse Ayarlar'da bitiş zamanıyla birlikte bir uyarı görünür.
- [ ] Ayarlar'da **"Geliştirici token'ı kullanılıyor"** rozeti görünür.

## 5. `.env` değerleri
Coolify'da bunları **api** servisinin ortam değişkenlerine yaz. `PANEL_PASSWORD` hem **api** hem **web** servisinde olmalı (compose dosyası ikisine de geçirir).

```sh
PANEL_PASSWORD=uzun-rastgele-bir-sifre              # boş bırakılırsa panel herkese açık olur
META_APP_ID=1234567890
META_APP_SECRET=abcdef0123456789
META_CONFIG_ID=987654321                            # sistem kullanıcısı token'ı kullanılıyorsa boş kalabilir
META_REDIRECT_URI=https://ALAN_ADIN/api/meta/callback
META_GRAPH_VERSION=v23.0                             # kullanılan Graph sürümü; Meta eskisini kapatınca yükselt
TOKEN_ENCRYPTION_KEY=...                            # aşağıdaki komutla üret, bir kez belirle, değiştirme
META_ACCESS_TOKEN=                                  # yalnızca 4. adımı kullanıyorsan
META_SYNC_INTERVAL_MIN=60                           # otomatik senkronizasyon aralığı (dakika), 0 = kapalı
```

Şifreleme anahtarını üret:
```sh
cd api && uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
`TOKEN_ENCRYPTION_KEY` değişirse saklanan token çözülemez ve hesabı yeniden bağlaman gerekir.

## 6. İlk deneme
1. [ ] Değerleri yazıp servisleri yeniden başlat. `PANEL_PASSWORD` verdiysen `/login` açılır; şifreyle gir.
2. [ ] Kendi siteni seç (örnek site `demo` Meta'ya hiç istek atmaz) → **Ayarlar → Meta bağlantısı → Meta hesabını bağla**.
3. [ ] Meta penceresinde işletmeyi ve reklam hesabını seç, izni onayla. Panele dönünce "Meta hesabı bağlandı." yazmalı.
   - "ads_read iznini vermedi" uyarısı: yapılandırmada izin eksik ya da onay ekranında kaldırılmış.
   - "Bağlantı isteğinin süresi doldu": 10 dakikadan uzun sürdü ya da sayfa yenilendi; tekrar dene.
4. [ ] Reklam hesabını seç. İlk senkronizasyon son 30 günü çeker; bu sırada "Senkronize ediliyor…" görünür.
5. [ ] Bitince **Son senkronizasyon** zamanı dolar. **Reklam bağlantısı kontrolü** tablosunda `ad_id` eksik olan reklamlar ve eklenecek metin listelenir.
6. [ ] **Kampanyalar → Meta reklamları**: harcamanın Ads Manager ile tuttuğunu kontrol et.
   - Ads Manager'ın tarih aralığını panelle aynı yap.
   - Meta günleri hesabın saat dilimine göre sayar; panelde bu not yazıyor.
7. [ ] Eksik bir reklamın URL parametrelerine metni ekle → **Şimdi senkronize et** → durum "Tamam" olmalı.
8. [ ] Hata durumu: **Son hata** kutusu Türkçe açıklama gösterir; önceki veriler silinmez.
9. [ ] **Bağlantıyı kes**: token silinir, çekilmiş kampanya ve harcama verileri kalır.

## Bilinen sınırlar
- Yalnızca seçili tek reklam hesabı senkronize edilir.
- Meta silinmiş/arşivlenmiş reklamları varsayılan listelerde döndürmeyebilir. Bunların eski harcaması tabloda kalır ama yapısı güncellenmez.
- Otomatik senkronizasyon API sürecinin içinde çalışır. Birden fazla API kopyası çalışırsa aynı site için Postgres kilidi yalnızca birinin senkronize etmesine izin verir.
