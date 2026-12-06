# Panel tasarımı

Panel GrainQL'in iskeletini izler: solda gruplanmış menü, üstte arama ve tarih seçici, her sayfanın tepesinde ajana soru çubuğu, veri yokken örnek veri. Farkımız iki yerde: her ekran reklama göre filtrelenir ve ana sayfa tıklamadan sonra kaybedilen parayı gösterir. Yapıyı ve kalıpları alıyoruz; marka, renk ve metinler bizim.

## Ortak iskelet

Her sayfa aynı kabuğun içinde açılır. GrainQL'den aldığımız kalıplar:

- **Sol menü, gruplu:** en üstte Genel bakış ve Ajan; **Reklamlar** grubunda Kampanyalar (alt sekmeler: Harcama, Ölçüm denetimi, Pixel sağlığı), Karşılaştırma, Yolculuk; **Site** grubunda Huni (Yollar sekmesiyle), Oturumlar, Hatalar, Isı haritası, Raporlar; en altta Olaylar ve hedefler, Ayarlar ve kullanıcı. Yollar ayrı menü öğesi değildir: Huni'nin sekmesidir ve her huni adımındaki "Sonra nereye?" bağlantısıyla açılır; eski `/paths` adresi oraya yönlenir. Sıra `web/lib/copy.ts` içindeki `NAV`'da tek yerde durur.
- **Üst bar:** site seçici (bir ajans birden çok müşteri sitesi görebilir), arama (⌘K), tarih aralığı (bugün, 7, 14, 30, 90 gün, özel), kurulum kontrol listesi.
- **Ajan çubuğu:** her sayfanın tepesinde ajana soru sorma alanı ve o sayfaya özel iki hazır soru (Reklamlar'da "En çok para kaybettiren reklam hangisi?").
- **Örnek veri:** takip kodu kurulmadan her ekran örnek veriyle dolu görünür; tepede "Örnek veri görüyorsunuz" bandı ve "Takip kodunu kur" butonu. Demo için de işe yarar.
- **İçgörü dili:** her bulgu bir para karşılığı ("günde yaklaşık X dolar") ve kanıt oturumlarıyla gelir, sonunda tek bir aksiyon butonu olur.
- **Görünüm:** açık gri zemin, beyaz kartlar, tek vurgu rengi, büyük sayılar, sade etiketler; koyu tema anahtarı.

## Menü: GrainQL'den bize

GrainQL'in 16 sayfasından 13'ünü bizdeki sayfalarda karşılıyoruz; reklamla ilgisi olmayan üçü MVP dışında. Menüde iki grup var: reklamın kendisine bakan **Reklamlar** ve reklamdan sonra sitede olanlara bakan **Site**.

| GrainQL sayfası | Bizdeki sayfa | Ne yapar | Hangi adımda |
| --- | --- | --- | --- |
| Neo | Ajan | Sohbetle soru sorma, ajanın bulguları ve raporları | İnceleme ajanı |
| Mission Control (+ First hour) | Genel bakış | Hedef sayıları, trend, ajan özeti, "sıradaki adımlar" kartları | Veri motoru |
| Channels + Campaigns | Reklamlar > Kampanyalar | Meta reklamları; harcama, oturum, hedef, kaybedilen para, kalite; Ölçüm denetimi ve Pixel sağlığı alt sekmeleri | Meta bağlantısı |
| Channels (akış) | Reklamlar > Yolculuk | İlk temas → son temas → sonuç akışı | Panel |
| Events | Olaylar ve hedefler | Gelen olaylar ve hangilerinin hedef sayılacağı | Veri motoru |
| Reports | Site > Raporlar | Olay, ölçü ve kırılım seçip grafik kurma | Veri motoru |
| Compare | Reklamlar > Karşılaştırma | Reklam × cihaz (ve Reklam × huni) dönüşüm tablosu | Veri motoru |
| Tracks | Site > Huni | Reklam bazında adım adım düşüş; **Yollar** sekmesi: bir adımdan sonra (ya da hedeften önce) hangi sayfalara gidildiği | Panel |
| Sessions | Site > Oturumlar | Liste, kayıt oynatıcı, zorlanma ve kalite | Veri motoru |
| — | Site > Hatalar | JS ve API hata grupları, etkilenen reklamlar | Panel |
| Heatmaps + Studio | Site > Isı haritası | Tıklama ve kaydırma haritası, iki reklamı yan yana karşılaştırma | Veri motoru |
| Settings | Ayarlar | Takip kodu, Meta bağlantısı, hedefler, gizlilik | Veri motoru ve Meta bağlantısı |
| Rescue, Features, Data Explorer | — | Sitede açılır mesaj, özellik bayrağı, ham olay sorgusu | MVP dışı |

## Sayfa sayfa

Görüntüler GrainQL'in örnek veriyle dolu ekranlarından. Oturumlar ve ısı haritası GrainQL'de boş olduğu için görüntüsü yok; onların ayrıntısı "Veri motoru ve analitik" sekmesinde.

### Genel bakış

GrainQL'de (Mission Control): üstte hedef kartları; seçili hedefin grafiği ve önceki döneme göre değişimi; sağda kısa özet; altta Neo'nun düz yazıyla yorumu ve "sıradaki adımlar" kartları; sağ altta dönüşümlerin kaynakları.

&#91;image: GrainQL Mission Control: hedef kartları, grafik ve kısa özet\]

&#91;image: GrainQL Mission Control: Neo'nun yorumu, sıradaki adımlar ve kaynaklar\]

Bizde:

- Hedef kartları aynı kalır (form gönderimi, randevu, satın alma).
- Sağdaki kısa özet reklam özetine döner: toplam harcama, hedef başına maliyet, tıklamadan sonra kaybedilen para.
- Neo'nun yorumu yerine ajanın en önemli üç bulgusu, her biri para karşılığıyla; altında "Kayıtları aç" ve "Raporu gör" kartları.
- Kaynak listesi yerine reklam listesi; en çok para kaybettiren en üstte.

### Reklamlar

GrainQL'de iki parça var: tanıtım sayfasındaki kart, kaynak tablosunu ve para karşılığına göre sıralanmış önerileri yan yana koyar; Channels sayfası ise ziyaretlerin ilk temas, son temas ve sonuç arasındaki akışını çizer.

&#91;image: GrainQL tanıtım sayfası: kaynak tablosu ve para karşılığıyla öneriler\]

&#91;image: GrainQL Channels: ilk temas, son temas ve sonuç akışı\]

Bizde:

- Solda reklam tablosu: harcama, tıklama, siteye gelen oturum, hedef, hedef başına maliyet, kaybedilen para.
- Sağda seçili reklam için ajanın önerisi, para karşılığı ve arkasındaki oturum sayısı; "Oturumları aç" butonu.
- İlk ve son temas akışı vakit kalırsa.

### Karşılaştırma

GrainQL'de (Compare): satır ve sütun boyutu seçilir (örnekte cihaz × kaynak türü); her hücrede oran ve "kaçta kaç", renk orana göre koyulaşır; az veri olan hücreler işaretli; ilk ve son temas ile tarih aralığı seçilir.

&#91;image: GrainQL Compare: cihaz × kaynak türü dönüşüm tablosu\]

Bizde: varsayılan satır reklam, sütun cihaz; hücreye tıklayınca o gruptaki oturumlar açılır.

### Raporlar

GrainQL'de (Reports): üstte "Ne görmek istiyorsun?" kutusu, altında hazır rapor kartları. Rapor açılınca solda büyük sayı ve grafik, sağda ayar paneli (ölçü, kırılım, tarih, karşılaştırma, filtre, grafik türü), üstte Kaydet ve Dışa aktar.

&#91;image: GrainQL Reports: grafik ve sağda ayar paneli\]

Bizde: aynı düzen; hazır kartlar reklam soruları olur ("Hangi reklam form getiriyor?", "Mobilde hangi reklam kaybettiriyor?").

### Ajan

GrainQL'de (Neo): solda geçmiş sorular, ortada tek soru kutusu ve iki hazır soru; sorunun bağlamı (zaman aralığı, açık sayfa) kutunun altında etiket olarak görünür.

&#91;image: GrainQL Neo: soru kutusu ve hazır sorular\]

Bizde: aynı sohbet düzeni; cevaplar bulgu kartı olarak gelir: bulgu, oranlar, kaybedilen para, kanıt kayıtları, onayla/reddet.

### Kurulum ve reklam bağlantısı

GrainQL'de: ilk girişte tam ekran kurulum sayfası; siteye özel tek satır kod, "ilk olay bekleniyor" sayacı, ilk olay gelene kadar kilitli "İleri" butonu, "Geliştiriciye gönder" ve "Tag Manager ile kur" seçenekleri. Kampanya oluşturucuda kullanıcı ne yayınladığını yazar, Neo izleme parametreli linki doldurur.

&#91;image: GrainQL kurulum ekranı: tek satır kod ve ilk olay sayacı\]

&#91;image: GrainQL kampanya oluşturucu: yazıyla anlatılan kampanyadan link\]

Bizde: kurulum ekranı aynı; ikinci adımda Meta hesabı bağlanır. Kampanya oluşturucu yerine "Reklam bağlantısı kontrolü": Ads Manager'a yapıştırılacak URL parametrelerini verir ve hangi reklamlarda `ad_id` eksik olduğunu listeler.

## Kaçınılacaklar

GrainQL'i incelerken gördüğümüz hatalar; demoda jürinin gözüne batacak türden şeyler:

- **Tutarsız örnek veri:** Mission Control bitki dükkanı verisi gösterirken Reports bir SaaS verisi gösteriyor; aynı sayfada bile "en iyi kaynak Instagram %32" yazıp listede %7.6 gösteriyor. Bizde tek bir örnek veri seti olacak.
- **Çelişkili metinler:** Events sayfasında "hiçbir şey dönüşüm sayılmıyor" ile "gönderdiğin her olay dönüşüm sayılıyor" alt alta; 0 olay varken Neo "olaylarını okudum" diyor. Boş durum metinleri tek elden yazılacak.
- **Eski tasarımda kalmış sayfalar:** Tracks ve Data Explorer diğerlerinden farklı görünüyor ve örnek veri göstermiyor. Bizde her sayfa aynı kabuk ve bileşenlerle.
- **Kırık linkler:** Ürün sayfasındaki "Custom events" linki 404 veriyor. Demo provasında her link tıklanacak.
