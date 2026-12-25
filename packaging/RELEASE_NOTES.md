
## STU Plus — Windows masaüstü uygulaması

### 0.1.16 — çizgisiz tablolar, PowerPoint, Word metin kutuları
- **Kaldırıldı:** 0.1.15'teki **Araçlar** bölümü (parametre arama, belge karşılaştırma, gereksinim listesi).
- **Çizgisiz tablolar okunur:** değerler başlıklarıyla birlikte okunur ve atıfta kendi yerinde işaretlenir. Emin olunmayan tablo
  metin olarak kalır, tahmin edilmez.
- **Önemli düzeltme, yalnızca yatay çizgili tablolar:** satırları tek hücreye yığılıyordu ("295 15 1.06"); hangi değerin hangi
  satıra ait olduğu kayboluyordu.
- **PowerPoint dosyaları** (.pptx) kütüphaneye eklenebilir; cevap slayt numarasını gösterir.
- **Word dosyalarında metin kutuları** okunur.
- **Önemli düzeltme, dipnotlar:** Word'de 295 ve küçük yazılmış 1, "2951" olarak okunuyordu.
- **Önemli düzeltme, atılan sayfalar:** noktalı satırları özel işaretlerle basılmış bir sayfa "okunamayan yazı" sanılıp tamamen
  atılabiliyordu.
- **Yapmanız gereken:** Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**). Belgeler bir kez
  yeniden okunur; model sunucularına yalnızca değişen parçalar gönderilir.
- Doğrulanan: testler ve internette herkese açık gerçek belgeler (standart değil). Gerçek model sunucusu ve gerçek standartlarla
  denenmedi.

### 0.1.15 — Araçlar: parametre arama, belge karşılaştırma, gereksinim listesi
- **Araçlar** düğmesi (üstte): üç yeni sayfa. Model kullanılmaz, sonuç hemen gelir; satıra tıklayınca belgenin sayfası işaretli açılır.
  - **Parametre ara:** tRFC, VDD gibi bir değeri bütün belgelerde birden bulur.
  - **Belgeleri karşılaştır:** iki revizyon arasında değişen değerler, gereksinimler ve başlıklar; Excel'e aktarılır.
  - **Gereksinim listesi:** "shall" cümleleri maddesi ve sayfasıyla; **uygunluk matrisi** olarak Excel'e aktarılır.
- **"Hangi belgeler yüklü?"** sorusunu program kendisi, hemen cevaplar. Selamlama için de model beklenmez.
- **Önemli düzeltme, kaybolan cümleler:** sayfanın son satırındaki "Interface 22 shall provide:" gibi cümleler ve her bölümde
  tekrarlanan liste maddeleri sayfa altlığı sanılıp atılabiliyordu; bu cümleler aramada bulunmuyordu.
- **Önemli düzeltme, tablolar:** başlık satırı sayfanın altında tek başına kalan tabloda, sonraki sayfadaki ilk değer satırı başlık
  sanılıyordu.
- **Denetçi** artık "not", en az/en çok, shall/should ve atlanmış koşul farklarına yönlendirilir.
- Ekran okuyucular için bütün düğme ve kutuların adı var; küçük düğmeler büyütüldü.
- **Yapmanız gereken:** Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**). Belgeler bir kez
  yeniden okunur; model sunucularına yalnızca değişen parçalar gönderilir.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler). Gerçek model sunucusu ve gerçek standartlarla
  denenmedi.

### 0.1.14 — donma giderildi, zor PDF'ler, yedek, Excel
- **Önemli düzeltme, donma:** taranmış belge okunurken program 25 saniyeye kadar yanıt vermiyordu. Okuma artık ayrı
  süreçlerde yapılıyor: program çalışmaya devam eder, sayfalar yan yana okunur.
- **Önemli düzeltme, sessizce boş kalan belgeler:** üzerine lisans satırı basılmış taramalar ("Provided by IHS…") ve şeritler
  halinde kaydedilmiş taramalar okunmuyor, raporda "sorunsuz" görünüyordu. Artık okunur. İçindeki yazı anlamsız harflerden
  oluşan PDF'ler de fark edilir; mümkünse resminden okunur, değilse raporda yazar.
- **Sayfadaki resim tablolar** da okunur; ona dayanan cevapta bu yazar.
- **Denetim:** basınç, kütle, °F, süre, çevrim ve başka birimler artık denetlenir ("100 kPa" yerine "100 Pa" geçemez). Bir değer
  kaynakta başka parametreye verilmişse ("tRCD 350 ns", kaynakta tRFC) ifade durdurulur.
- **Doğru cümleler eleniyordu:** "14. pini", "3. saat çevrimi" gibi sıra sayılarında ve "eksi 40 °C" yazımında düzeltildi.
- **Yedek:** kütüphane değiştirilmeden önce dizinin günde bir kopyası alınır. Bozulursa Admin › Ortak kütüphane › **Yedekler**'den
  geri dönülür.
- **Eski sürüm uyarısı:** kütüphaneyi daha yeni bir sürüm yazmışsa üst şeritte söylenir.
- **Excel dosyaları** (.xlsx) kütüphaneye eklenebilir; cevap sayfa adını ve hücre aralığını gösterir.
- **Sohbetlerde arama** kutusu.
- **Kullanıcı bildirimleri:** isterseniz 👍 / 👎 ve düzeltmeler ortak klasörde toplanır ve Admin › Kullanım günlüğü'nde okunur
  (varsayılan: kapalı; açıkken kullanıcıya söylenir).
- Parolalı ve yarım inmiş dosyalar raporda adıyla söylenir. Dar pencerede "Süre" düğmesi taşmaz.
- **Yapmanız gereken:** Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**). Belgeler önce kısaca
  kontrol edilir, yalnızca gerekenler yeniden işlenir. Birden çok yönetici varsa hepsi güncellensin.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler ve yapay taramalar). Gerçek model sunucusu,
  gerçek taranmış standartlar ve gerçek ağ klasöründe iki bilgisayarla denenmedi.

### 0.1.13 — eğik ve daktilo taramalar, cevap tablosu düzeltmeleri
- **Taranmış belgeler çok daha iyi okunur:** eğik, yan yatmış ve ters taranmış sayfalar düzeltilerek okunur; işaret yine
  sayfanın göründüğü yere konur. Eski MIL-STD'lerdeki daktilo yazısında yapay taramalarda okunan kelime oranı %83'ten %99'a
  çıktı. Kaç sayının okunamadığı ve hangi sayfada olduğu kalite raporunda yazar.
- **Önemli düzeltme, taranmış sayfalar:** 0.1.12 bir sayının son rakamını ("4-12" → "4-1") ya da madde numarasının noktasını
  ("4.4.1.1" → "44.1.1") düşürebiliyordu; kalın yazılmış satırları çizgi sanıp silebiliyordu.
- **Önemli düzeltme, cevap tabloları:** "#" ya da "No" sütunu olan bir tabloda doğru satır elenebiliyordu. Aralıklar
  ("1.14–1.26") ve "tAA max" gibi satır adları artık denetlenir.
- **Yazıyla yazılmış sayılar** ("üç yüz elli nanosaniye") artık denetlenir.
- **PDF çıktısı:** çok sütunlu tablonun sağdaki sütunları sayfa dışında kalıp kayboluyordu; artık sayfa yatay çevrilir.
- `V_{DD}`, `R\_ON` gibi yazımlar ekranda düzgün görünür (VDD, R_ON).
- **Sürüm sayfası:** yayımlanan sürümler artık GitHub'daki **Releases** sayfasında durur ve silinmez.
- **Yapmanız gereken:** Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**). 0.1.12'de
  taradıysanız yalnızca taranmış belgeler yeniden okunur; daha eski bir sürümden geçiyorsanız aşağıdaki 0.1.12 notu geçerlidir.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler ve yapay taramalar). Gerçek model sunucusu,
  gerçek taranmış standartlar ve gerçek ağ klasöründe iki bilgisayarla denenmedi.

### 0.1.12 — taranmış belgeler, Word/PDF kaydı, tablo denetimi, tek yazan
- **Taranmış belgeler okunur:** resimden ibaret PDF sayfaları artık program içindeki OCR ile okunur (internet ve model
  gerekmez, yalnızca İngilizce metin). Önceden bu belgeler boş kalıyor, raporda "sorunsuz" görünüyordu. Güvenle okunamayan
  sayı **[?]** olarak yazılır, tahmin edilmez. Böyle bir sayfaya dayanan cevapta bu yazar.
- **Word / PDF:** cevabın altındaki düğmeler cevabı doğrulama durumu, kaynakları ve sayfanın işaretli parçasıyla dosyaya
  yazar. Sohbetler sekmesinde bütün sohbet için de var.
- **Önemli düzeltme, cevap tabloları:** cevaptaki tablonun sütun başlığı denetlenmiyordu; "Max" altına yazılmış bir min
  değeri geçebiliyordu. Artık her satır başlığı ve birimiyle denetlenir.
- **Önemli düzeltme, birimler:** kalın, LaTeX ya da Türkçe ekle yazılmış bir birim yanlış olsa da fark edilmiyordu.
- **Önemli düzeltme, eski sohbetler:** belgeler yeniden indekslendikten sonra eski bir sohbetteki atıf başka bir belgenin
  sayfasını açabiliyordu. Belge artık içeriğinden bulunur.
- **Çizgisiz tablolar:** başka parametrenin satırındaki değer artık "doğrulandı" sayılmaz.
- **Düşünme sınırı:** düşünme için ayrıca yer ayrılır (Admin › Ayarlar › Gelişmiş'te iki yeni ayar). Yine dolarsa cevabın
  düşünmeden yazıldığı söylenir; önceden sessizce oluyordu.
- **Ortak kütüphaneye aynı anda tek bilgisayar yazar.** İkinci yöneticiye kimin yazdığı söylenir.
- "DDR5 tRFC 16Gb" gibi yalnızca sembolden oluşan sorular arayüz dilinde cevaplanır. Numaralı listeler 1, 1, 1 diye
  görünmez. "Tamamen yeniden oluştur" kutusu tek seferliktir ve onay penceresi ne yapılacağını yazar.
- **Yapmanız gereken:** bir kez Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**).
  Çizgisiz tablo düzeltmesi ve taranmış sayfalar için bütün belgeler bir kez yeniden okunur; görsel modelin cevapları
  önbellekten gelir, o zamana kadar eski indeks çalışır. Birden çok yönetici varsa hepsi bu sürüme geçmeli: eski sürüm
  yazma kilidini tanımaz.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler). OCR: yapay taramalardaki 445 sayının %94'ü
  aynen okundu, yanlış okunmuş ölçü değeri çıkmadı; gerçekte olabilir, taranmış sayfadaki değeri sayfadan kontrol edin. Gerçek model sunucusu,
  gerçek taranmış standartlar ve gerçek ağ klasöründe iki bilgisayarla denenmedi.

### 0.1.11 — eksik standart uyarısı, şekiller, uzman soruları
- **Eksik standart uyarısı:** cevabın kaynağı "… JESD22-A114'e göre test edilir" deyip kütüphanede olmayan bir standarda
  gönderiyorsa cevabın üstünde adı ve sayfasıyla yazar. "Bulunamadı" cevabında da yazar. Bütün kütüphanenin eksik
  listesi: Admin › Ortak kütüphane › İndeksleme kalite raporu › **Eksik standartlar**.
- **Şekiller:** "read burst zamanlama diyagramı" gibi sorularda şekil adından bulunur, başka sayfada olsa da getirilir.
  Cevabın altında **İlgili şekiller** düğmeleri çıkar.
- **Davranış değişikliği:** yalnızca şekilden okunan ifade artık silinmez; ikinci bir denetimden geçerse
  *(şekilden okundu)* işaretiyle gösterilir ve doğrulama kutusu sarı olur. Bu ifadeler doğrulanmış **değildir**, şekle
  kendiniz bakın. İçindeki sayılar yine sayfada yazılı olmak zorundadır. Eskisi gibi silinsin isterseniz: Admin ›
  Ayarlar › Gelişmiş.
- **Uzman soruları:** Admin › Değerlendirme'de model belgelerden soru taslağı yazar, siz sayfasına bakıp onaylarsınız.
  Yalnızca onayladıklarınız ölçülür.
- **Ortak API anahtarı:** anahtarın durduğu dosyayı herkes okuyabiliyorsa Admin › Ayarlar kırmızıyla uyarır.
- **Yapmanız gereken:** belgeleri yeniden taramak gerekmez (0.1.10'a geçmediyseniz bir kez **Yeniden tara**). Kurum
  ayarları ve kütüphane eski sürümlerle uyumludur.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler; dosya izinleri gerçek Windows'ta). Gerçek
  model sunucusu ve gerçek standart belgeleriyle denenmedi.

### 0.1.10 — tablo değerleri kendi hücresinde işaretlenir
- **Tablo hücreleri:** çizgili PDF tablolarında her hücrenin sayfadaki yeri artık indekse yazılır. Değer sayfada aranmaz,
  doğrudan kendi hücresi işaretlenir. Standartlardakine benzeyen 824 yapay tablo değerinde: önceden 167'si, şimdi
  824'ü tam hücresinde (önceden çoğunda bütün satır boyanıyordu). 66 karışık gerçek PDF'teki 1066 değerde: doğru yer
  %64 → %77, yanlış yer %5,9 → %2,3.
- **Önemli düzeltme, yanlış satır:** aynı koşul iki parametrede de varsa (ör. "8 Gb" hem tRFC1 hem tRFC2 satırında)
  görsel modelin karıştırdığı bir değer "doğrulandı" sayılabiliyordu. Artık sayılmaz.
- **Önemli düzeltme, yan sayfalar:** yan çevrilmiş sayfalarda bazı paragraflar indekse hiç girmiyor, tablonun metni ikinci
  kez dağınık olarak giriyordu.
- Alt çizgili adlar (tWTR_L, CK_t, RESET_n) tablolardan bozuk okunuyordu ("tWTR L _") ve adıyla bulunamıyordu.
- Birkaç satıra yayılan adlar, iki katlı başlıklar ve sonraki sayfada başlıksız süren tablolar doğru okunur.
- Aynı değer birkaç sütundaysa ifadenin söylediği sütun ("DDR4-3200 için en az") işaretlenir. Hangi satır olduğu belli
  değilse artık ilki işaretlenmez; nedeni şeritte yazar.
- **Yapmanız gereken:** Admin › Ortak kütüphane › **Yeniden tara** (kişisel belgeler için **Yeniden indeksle**). Bütün
  belgeler bir kez yeniden okunur; görsel modelin cevapları önbellekten gelir. O zamana kadar eski indeks çalışmaya devam
  eder. "Tamamen yeniden oluştur" gerekmez.
- Doğrulanan: testler ve yukarıdaki ölçümler. Gerçek model sunucusu ve gerçek standart belgeleriyle denenmedi. Çizgisiz
  tablolarda iyileşme beklenmez.

### 0.1.9 — soru aramaya hazırlanamazsa söylenir
- Her soru önce İngilizceye çevrilip arama terimlerine ayrılır. Bu adım yanıt vermezse arama yalnızca yazılan Türkçe
  kelimelerle yapılıyor, cevapta **hiçbir şey yazmıyordu**; yanlış bir "bulunamadı" buradan gelebilirdi. Artık cevabın
  altında "Soru aramaya hazırlanamadı" notu çıkar ve değerlendirme böyle bir soruyu ölçmez, "hata" sayar.
- Bu adımın yanıtına ayrılan yer iki katına çıktı (700 → 1500 token): uzun sorularda yanıt yarıda kesilebiliyordu.
- Doğrulanan: testler (sunucu hatası, yarıda kesilen ve biçimsiz yanıt). Gerçek modelle denenmedi.

### 0.1.8 — kurum ayarları dosyası uygulamanın açılmasını engelleyemez
- **Önemli düzeltme:** `kurum-ayarlari.yaml` ya da exe'nin yanındaki işaretçi dosya Not Defteri'nde "ANSI" veya "Unicode"
  olarak kaydedilirse, ya da dosyada tek bir değer yanlış yazılırsa uygulama **hiçbir kullanıcıda açılmıyordu**. Artık bu
  biçimler okunur, yanlış değer atlanır ve Admin › Ayarlar'da adı yazar.
- Boş ya da bozuk kurum dosyası, son okunan sağlam kopyayı (ve Admin yetki listesini) silmiyor; kopya kullanılır ve
  üst şeritte yazar.
- **`config.yaml` içindeki `on` / `off`:** dosyadaki `thinking: on` düşünmeyi açmıyor, `mirror: off` yerel kopyayı
  kapatmıyordu. Yalnızca kaynak koddan çalıştırmayı etkiler (exe bu dosyayı kullanmaz); kaynak koddan alınmış
  değerlendirme sonuçları düşünme kapalıyken ölçülmüş olabilir.
- Doğrulanan: testler (bozuk ve farklı biçimde kaydedilmiş dosyalar, gerçek tarayıcı). Gerçek bir ağ klasöründe denenmedi.

### 0.1.7 — başka belgeye başvurular, eksik vurgular, otomatik sorular
- **Başka belgedeki tablo:** kaynak "Table 4-12 of JESD79-5" diyorsa tablo artık o belgeden getirilir (yüklüyse).
  **Düzeltme:** önceden yanlışlıkla pasajın kendi belgesindeki Tablo 4-12 getiriliyordu.
- **Yeri bulunamayan alıntılar:** denetçinin onayladığı ama sayfada işaretlenemeyen ifade için modele kaynağın kendi
  cümlesi sorulur. Cümle yalnızca kaynakta aynen geçiyorsa işaretlenir ve "Cümleyi model gösterdi" yazar.
  Admin › Ayarlar › Gelişmiş'ten kapatılır.
- **Otomatik soru seti:** Admin › Değerlendirme'de kütüphanenin doğrulanmış tablo değerlerinden yüzlerce değer sorusu
  üretilir (model kullanmadan, hep aynı sorular). İki ayarı karşılaştırmak içindir; uzman sorularının yerini tutmaz.
- **Birimler:** "5 volts", "10 saniye", "85 ºC", "%5", "8 Gb", "V/ns", "ppm/°C" gibi yazılışlar tanınır. Önceden bazı doğru
  ifadeler bu yüzden cevaptan çıkıyor, bazı yanlış birimler fark edilmiyordu. "DDR 5", "LPDDR 5", "USB-C" de tanınır.
- **Kaybolan metin:** Word'de içerik denetimlerindeki ve izlenen değişikliklerdeki metin okunmuyordu; PDF'te sayfanın ilk ya
  da son satırındaki değerler ve tablo başlıkları üstbilgi sanılıp atılabiliyordu. Okunamayan Word metin kutuları ve
  denklemleri artık belge uyarısında yazar.
- **Yayımlama yarıda kalırsa** önceki yayımlanmış indeks bozulmadan kalır ve hata gösterilir. Bozulmuş geri bildirim
  dosyasının üzerine yazılmaz, yedeği saklanır. Alınamayan yerel kopya kendiliğinden yeniden denenir.
- Belge bilgisi için gelen boş ya da yarım model cevabı artık kalıcı olarak saklanmaz, yeniden sorulur.
- Cevaptaki kaynaklar dosya adını taşır: geri bildirimde dosya adı boş kalıyordu ve değerlendirmede belgeyi dosya adıyla
  yazan sorular "yanlış belge" sayılıyordu.
- **Yapmanız gereken:** Word ve PDF okuma düzeltmeleri yalnızca yeni indekslenen belgelere uygulanır. Mevcut belgeler için
  kütüphaneyi bir kez "Tamamen yeniden oluştur" ile tarayın (VLM cevapları önbellekten gelir).
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı, yapay belgeler). Gerçek model sunucusu ve gerçek
  standart belgeleriyle denenmedi.

### 0.1.6 — teknik arıza artık "bulunamadı" diye gösterilmez
- **Önemli düzeltme:** model cevap yazamadığında (düşünme uzunluk sınırını doldurunca, model sunucusu cevap ortasında
  durunca ya da boş cevap gelince) uygulama "Bu bilgi yüklenen dokümanlarda bulunamadı" diyordu. Artık önce düşünmeden
  bir kez daha sorar; yine olmazsa bunun teknik bir arıza olduğunu söyler. Değerlendirme de bunu çekimserlik değil hata
  sayar. **Önceki sürümlerdeki "bulunamadı" cevaplarının ve değerlendirme sonuçlarının bir kısmı bu yüzden yanlış olabilir.**
- **Kısa hükümler de denetlenir:** "Hayır, desteklenmez." gibi bir iki kelimelik cevaplar atıfsız ve denetlenmeden
  gösterilebiliyordu; artık her ifade gibi kaynak ister.
- Uzunluk sınırında kesilen cevap bunu bir notla söyler. Araç sonuçları modelin bağlamına sığmazsa soru hata vermek
  yerine ilk kaynaklarla cevaplanır.
- **Reranker sunucusu kapalıyken** sorular artık başarısız olmaz: cevap arama sırasıyla üretilir ve bir not bunu söyler.
- Bağlantı cevap bitmeden kapanırsa ekranda yarım taslak yerine hata mesajı kalır.
- Embedding sunucusunun eksik ya da bozuk (NaN) vektörleri indekse yazılmaz. Kullanım günlüğünde `=`, `+`, `-`, `@` ile
  başlayan bir soru Excel'de formül olarak çalışmaz (başına kesme işareti konur). Hesap aracı iç içe üslerle kilitlenmez.
- Hatalı ifadeleri düzeltme isteği de JSON şemasıyla istenir. "Sunucuya bağlanılamadı" metninin sohbetteki hâli geri
  geldi (aynı anahtar iki kez tanımlıydı).
- **Testler:** gerçek tarayıcıdaki 56 arayüz testi derlemede hiç çalışmıyordu; artık 19 yenisiyle birlikte zorunlu.
- Doğrulanan: testler (sahte model sunucusu, gerçek tarayıcı). Gerçek model sunucusuyla denenmedi.

### 0.1.5 — iki değerlendirmeyi karşılaştırma
- **Admin › Değerlendirme › Karşılaştırma:** iki raporu yan yana koyar. Kaç sorunun iyileştiğini ve kötüleştiğini,
  **yeni yanlış cevapları**, ölçümlerin farkını ve sonucu değişen her sorunun iki cevabını gösterir. Yalnızca iki
  raporda da bulunan, beklenen cevabı aynı olan ve hata vermemiş sorular karşılaştırılır; dışarıda kalanlar yazılır.
- **Rastlantı uyarısı:** az sayıda soru değiştiyse farkın rastlantı da olabileceğini söyler (işaret testi, %5).
- **Ne değişti:** yeni raporlar uygulama sürümünü, cevaplama ve arama ayarlarını ve kütüphanenin içerik özetini de
  saklar (sunucu adresi ve anahtar yazılmaz); karşılaştırma farklı olanları listeler. 0.1.5'ten önceki raporlar da
  karşılaştırılır ama ayar farkları bilinmez.
- **Düzeltme:** ölçüm adlarında "recall@{0}" yerine artık sayı yazar.
- Komut satırındaki `eval` raporu artık modeli de saklar.
- Doğrulanan: testler ve tarayıcıda örnek raporlarla ekran (iki dil, iki tema, dar pencere). Gerçek modelle alınmış
  raporlarla denenmedi.

### 0.1.4 — denetçinin cevabı kalıba bağlı
- **Denetçi kalıbı:** bağımsız denetçiden kararlar artık bir JSON şemasıyla istenir. Destekleyen model sunucusunda
  (vLLM) denetçi yalnızca sorulan ifadeler için ve yalnızca geçerli bir karar yazabilir. Kararı yanlış biçimde yazdığı
  için doğru bir ifadenin "doğrulanamadı" sayılıp cevaptan çıkması ve yeniden sorulması böylece önlenir.
- **Desteklemeyen sunucu:** şemayı reddeden, onunla hata veren ya da kabul edip uygulamayan sunucuda cevaplar eskisi
  gibi çalışır; kararlar her durumda sonradan da katı biçimde denetlenir.
- **Test et / doctor:** Ayarlar'da sohbet modelinin **Test et** düğmesi ve `STUPlus.exe doctor` sunucunun kalıbı
  gerçekten uygulayıp uygulamadığını yazar.
- **Düzeltme:** aynı anda giden istekler sunucunun desteklemediği bir seçenek yüzünden birlikte reddedilince yalnızca
  ilki yeniden gönderiliyor, diğerleri hata veriyordu; artık hepsi yeniden gönderilir.
- Doğrulanan: testler (sahte model sunucusu); şemanın vLLM'in kullandığı iki motorda (xgrammar, llguidance) doğru
  cevabı kabul edip bozuk cevapları reddettiği; Test et ve doctor üç tür sunucuyla. Gerçek bir vLLM sunucusu ve gerçek
  modelle denenmedi: kararların doğruluğuna etkisi değerlendirmeyle ölçülmelidir.

### 0.1.3 — ortak anahtar yalnızca istenince yazılır, günlük silinmez
- **Kurum ayarları:** "Ortak API anahtarını da kurum ayarlarına yaz" kutusu yeni kurulumda artık **kapalı** gelir
  (anahtar dosyaya düz metin yazılır). Kurum dosyasında zaten anahtar varsa kutu işaretli gelir; yeniden kaydetmek
  anahtarı kimseden almaz. İşareti kaldırıp kaydetmek anahtarı dosyadan çıkarır ve kayıt sonucu bunu söyler.
- **Günlük:** 2 MB'ı geçen `STUPlus.log` açılışta silinmek yerine `STUPlus.log.1` olarak saklanır.
- **Derleme:** iş akışı varsayılan olarak salt okunur çalışır; yazma yetkisi yalnızca sürüm yayınlayan ayrı işte.
  Eylemler sabit commit'lere bağlı, işlerin zaman aşımı var, her derlemede kod denetimi (ruff) çalışır.
- **Kaynaktan çalıştıranlar için:** en düşük Python sürümü 3.11 (exe kullananları etkilemez).
- Hiçbir yerde kullanılmayan işlevler kaldırıldı. Cevaplama, doğrulama ve arama değişmedi.
- Doğrulanan: testler; kutunun davranışı tarayıcıda uçtan uca (yeni kurulum, yeniden kaydetme, kaldırma). Sürüm
  yayınlayan iş henüz gerçek bir sürümle denenmedi.

### 0.1.2 — önek önbelleği görünür
- Cevabın altındaki **"Süre"** dökümü her aşama için sunucunun okuduğu istem token'larını ve bunun önek
  önbelleğinden gelen kısmını da gösterir: "Cevap: 3 çağrı, … — 1.234 token, istem 31.000 token (önbellekten:
  28.500), …". "Önbellekten" yalnızca model sunucusu bunu bildirince görünür.
- `deploy/vllm-serve-example.sh`: sohbet modeline `--enable-prefix-caching --enable-prompt-tokens-details`.
  Uygulamanın istemleri önbelleğe uygun dizilidir (sabit talimatlar ve araç tanımları başta; bir sorunun araç
  turları ve düzeltme adımı aynı mesajları uzatır), bu yüzden kodda değişiklik gerekmedi.
- Doğrulanan: tarayıcıda Süre dökümü (önbellek bildiren ve bildirmeyen sunucu, Türkçe/İngilizce). Gerçek bir vLLM
  sunucusuyla denenmedi.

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
