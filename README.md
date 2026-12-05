# Postclick

Davranış analitiği paneli: `web/` (Next.js), `api/` (FastAPI/Postgres), `tracker/` ve `demo-store/`.
Kurulum ve Coolify dağıtımı [DEPLOY.md](DEPLOY.md), davranış/veri sözleşmeleri [contracts/](contracts/)
altındadır. Deploy veya API başlangıcı örnek veri yüklemez. İlk başlangıçta oluşturulan boş `demo` satırı,
28 günlük örnek senaryonun yüklendiğini göstermez.

## Güvenli canlı bakım

Bu komutları önce ayrı test veritabanı ve ayrı `DATA_DIR` ile doğrula. Canlıya yazan her adım için
kullanıcıya **o ortama ait** kuru çalışma çıktısını göster ve onayını bekle. Bu checkout'ta canlı
sunucu erişimi veya geçmiş seed çalıştırma kanıtı bulunması varsayılmaz. Yerel test çıktısı canlı
kuru çalışma çıktısının yerine geçmez. Token değerlerini veya `.env` içeriğini raporlama.

API servisinde seed varsayılanı salt okunur JSON önizlemedir; şema başlatmaz, veritabanını/dosyaları
değiştirmez, Meta'ya bağlanmaz. JSON'u açıkça bir manifest dosyasına yönlendirebilirsin:

```sh
python -m app.seed > reviewed-seed.json
# Kullanıcı aynı manifesti inceledikten ve onayladıktan sonra:
python -m app.seed --apply --plan reviewed-seed.json
```

Manifest DB kimliğini, demo satır parmak izlerini, gerçek oturum/kayıt korumasını, oluşturulacak
veriyi, şablonları ve token içermeyen örnek Meta bağlantısı değişimini gösterir. Veri/dosya/üreteç
değişmişse veya başka güne geçilmişse uygulama reddedilir; yeniden kuru çalışma ve onay gerekir.
Seed yalnız `demo` sitesinin sentetik verisini ve seed kökenli bulgularını yeniler. Gerçek
oturumlar, gerçek kayıtlar, gerçek sohbetler ve diğer siteler korunur. Gerçek demo OAuth token'ı
silinir; başka siteye aktarılmaz. Tekrarlanan uygulama veri çoğaltmaz. Örnek sitede yalnız sentetik
oturumlar ve kayıtları saklama görevinden muaftır; gerçek ziyaretlere normal süre uygulanır.

Kayıt şablonları ayrı bir kayıt ortamında üretilir. `python -m app.seed.record` yalnız envanteri
gösterir; `--apply` kayıt üretir. Bu seçenek tracker üzerinden geçici test verisi yazar, bu yüzden
canlıda kullanıcı onayı olmadan çalıştırılmaz. `--attach` doğrudan bakım yolu kapalıdır; kayıtlar
incelenmiş seed manifestinin parçası olarak bağlanır. Eksik veya geçersiz şablonlar düzeltilip
yeniden önizleme alınmadan seed uygulanmaz.

Tekrarlanan eski kaydırma olayları için ayrı, demo ile sınırlı bakım:

```sh
python -m app.maintenance.scroll_duplicates --output scroll-review.json
# Kullanıcı olay sayısını ve manifesti onayladıktan sonra:
python -m app.maintenance.scroll_duplicates --apply --manifest scroll-review.json
```

Bu işlem yalnız manifestteki fazla olayları siler ve olay sayaçlarını yeniler; oturum ve kayıtları
silmez. Snapshot değişirse iptal olur. Uygulama sırasında `sessions/events/recording_chunks` yazıları
kısa süreli kilitlenir. Seed uygulaması da ilişkili tabloları kısa süreli kilitler; bakım adımlarını
aynı anda çalıştırma. Önce seed veya olay temizliği uygulanmışsa diğerinin manifestini yenile.

Retention geçmişi için yalnız `privacy_log` ve API loglarını oku. Boş retention logu, seed'in hiç
çalışmadığını ispatlamaz. `cleanup` sentetik oturumları atlar; retention sample bayrağını değiştirmez.
