
## STU Plus — Windows masaüstü uygulaması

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
