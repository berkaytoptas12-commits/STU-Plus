
## STU Plus — Windows masaüstü uygulaması

### 0.1.1 — vurgu çıkmayan atıflarda nedeni
- PDF'te vurgu çıkmadığında şeritteki **"⚠ Konum eşleştirilemedi"** ve **"Konum belirsiz"** etiketinin açıklaması
  (üzerine gelince) artık hangi adımın tutmadığını da söyler:
  - kaynakta ifadeyle ortak sayı ya da teknik terim içeren cümle yok (ör. Türkçe ifade, İngilizce kaynak);
  - ifadedeki sayılar kaynakta yok;
  - kaynakta ifadeyi eşit derecede taşıyan birden fazla cümle var, hiçbiri seçilmedi;
  - seçilen cümle sayfanın metin katmanıyla en fazla %62 örtüştü (en az %80 gerekir; en yakın sayfa);
  - seçilen cümle sayfada birkaç yerde geçiyor;
  - tablo değeri sayfada yok / satır etiketinin yanında değil / üstünde eşleşen sütun başlığı yok / başka bir
    başlığın altında / birkaç hücreye uyuyor;
  - parametre satırının hücre konumları indekste yok (tablosu hücre hücre doğrulanamamış olabilir);
  - atıf yapılan sayfanın konum verisi indekste yok, ya da belge artık kütüphanede değil.
- Aynı neden cevabın altındaki **İfade ayrıntıları**'nda her atıf için yazar ("[2] Konum eşleştirilemedi — seçilen
  kaynak cümle … en fazla %62 örtüştü …") ve günlük dosyasına (`%APPDATA%\STUPlus\STUPlus.log`) belge ve cevap
  metni olmadan tek satır olarak düşer. Bu satırlar toplanarak gerçek belgelerde vurgunun en çok hangi nedenle
  çıkmadığı görülebilir.
- Neyin işaretlendiği değişmedi; yalnızca neden yazılıyor. Bu sürümden önce kaydedilmiş sohbetlerde neden bilgisi
  yoktur, eski açıklama görünür.
- Doğrulanan: testler (her neden için sentetik PDF'ler; tablo hücresinde hangi ilişkinin tutmadığı; günlük satırında
  belge ve cevap metni olmaması; her nedenin Türkçe ve İngilizce metni) ve tarayıcıda şerit ile İfade ayrıntıları
  metinleri. Gerçek belgelerle ve gerçek modelle denenmedi.

### 0.1.0 — STU Plus'ın ilk sürümü
- STU Plus, Sayısal Tasarım Uzmanı'nın (STU) 0.15.7 sürümünden ayrılan ayrı bir depodur; yeni teknolojiler burada
  denenir. Özellikler ve davranış STU 0.15.7 ile aynıdır.
- **Kendi adı ve dosyaları:** uygulama "STU Plus" adıyla açılır; exe `STUPlus.exe` (taşınabilir: `STUPlus-portable.exe`),
  kurum ayarları işaretçisi `STUPlus.kurum.txt`.
- **STU ile yan yana:** ayarlar, API anahtarları, sohbetler ve günlük `%APPDATA%\STUPlus`, önbellek
  `%LOCALAPPDATA%\STUPlus`, varsayılan kütüphane ve kişisel klasör `%USERPROFILE%\STUPlus` altındadır. STU'nun
  `SayisalTasarimUzmani` ve `TechRAG` klasörleri okunmaz, onlara yazılmaz; STU'nun ayarları da taşınmaz (ilk açılışta
  Ayarlar'dan girilir ya da kurum ayarlarından gelir). Simge STU ile aynıdır.
- STU'nun önceki sürüm notları ve commit geçmişi bu depoya taşınmadı; onlar STU deposunda durur. Kodda ve README'de
  geçen "STU 0.x.y" atıfları o eski sürümleri gösterir (ör. eski ayar ve günlük dosyalarının nasıl çevrildiği).
