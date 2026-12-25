# STU Plus — Arayüz ve Tasarım Standartları için Doğrulamalı Asistan

STU Plus, Sayısal Tasarım Uzmanı'nın (STU) yeni teknolojilerin denendiği ayrı sürümüdür. Kendi adını, sürüm
numarasını ve ayar klasörlerini kullanır; STU ile aynı bilgisayarda yan yana kurulabilir (bkz. 2.3).

Kullanıcının arayüz/standart sorularını (ARINC, JEDEC DDR, PCIe, Ethernet, DisplayPort, USB, RS-422, I²C,
genel tasarım standartları …) **yalnızca yüklü dokümanlardan** cevaplayan, her ifadeyi **[n] atfıyla kaynağına**
bağlayan, ifadeleri kullanıcıya göstermeden önce **kaynaklara karşı denetleyen** ve atfa tıklanınca dayanılan
cümleyi / tablo hücresini **PDF sayfası üzerinde vurgulayan** bir masaüstü uygulaması.

Öncelik doğruluktur: kanıt yetersizse uygulama "bulunamadı" der; doğrulanamayan bir ifadeyi kesin bilgi olarak
göstermez. Bu, hatasızlık garantisi değildir — denetimler yanlışların bir kısmını yakalar, bir kısmı kaçabilir
(bkz. "Bilinen sınırlar"). Doğruluk ancak kendi dokümanlarınızla, uzman onaylı bir soru setiyle ölçülebilir (§5).

* Windows için tek `STUPlus.exe` (tarayıcı açılmaz; yerel pencere — Microsoft Edge WebView2).
* Tüm modeller kurum içindeki **vLLM / SGLang** sunucularından (OpenAI uyumlu API) kullanılır:
  sohbet modeli, görsel model, embedding ve reranker ayrı ayrı ayarlanır. Yerelde ağır hiçbir şey çalışmaz.
* Arayüz Türkçe / İngilizce (tek tıkla değişir). Cevap, sorunun dilinde verilir; teknik terimler İngilizce kalır.

---

## 1. Mimari

```mermaid
flowchart TB
    subgraph Ingest["İndeksleme (bir kez, kütüphaneyi hazırlayan kişi)"]
        A["PDF / DOCX / MD"] --> B["PyMuPDF: metin, yer imleri, cetvelli tablolar,<br/>her sayfanın kelime konumları (döndürme + CropBox ile)"]
        B --> C["Temizlik: üst/alt bilgi, sayfa no, içindekiler sayfaları"]
        C --> M["Meta veri: standart/sürüm varlığı (DDR5, PCIe 5.0 …), doküman serisi,<br/>sürüm, revizyon, tür (base / errata / ECN / guide), eski revizyon tespiti"]
        C --> V["Tablo sayfaları -> VLM (görüntü + metin katmanı)<br/>-> her değer HÜCRE düzeyinde metin katmanına bağlanır<br/>(satır etiketi + sütun başlığı + birim + koşul)"]
        V --> P[("Tipli parametre deposu: yalnızca doğrulanmış satırlar cevapta kullanılır")]
        C --> D["Bölüm yolu + bölüm sınırına saygılı parçalar<br/>(doğrulanmamış VLM tablosu = yalnızca arama içeriği)"]
        D --> E["Embedding (API)"]
        E --> F[("library/index.sqlite<br/>FTS5-BM25 + vektörler + tablolar + parametreler + sayfa geometrisi")]
    end
    subgraph Ask["Soru"]
        Q["Soru + sohbet geçmişi"] --> PL["Planlayıcı (LLM): bağımsız soru, İngilizce terminoloji, parametreler"]
        PL --> R["Kapsam: soruda adı geçen standart/sürüme KESİN filtre; yüklü değilse açıkça söylenir;<br/>cevabı değiştiren eksik koşul varsa (sürüm, hız sınıfı, çalışma koşulu, uyumlulukta<br/>gerilim / TX-RX / sonlandırma) netleştirici soru sorulur"]
        R --> S["BM25 + vektör -> RRF -> rerank (API) -> bölüme genişletme;<br/>karşılaştırmalarda her standart için ayrı kanıt"]
        F --> S
        P --> S
        S --> AG["Ajan (tool calling): search_docs, get_parameter, get_table,<br/>find_figure, get_page_image, calculate - hepsi aynı kapsamda"]
        AG --> VE["Doğrulama: atıf + birim duyarlı sayı kontrolü (soru kanıt sayılmaz)<br/>-> katı bağımsız denetçi -> hatalı cümlelerin 1 kez düzeltilmesi<br/>-> cevap yalnızca doğrulanmış ifadelerden yeniden kurulur"]
        VE --> L["Kanıt konumu: her ifade/atıf için cümle veya hücre koordinatları"]
        L --> X["Cevap + doğrulama durumu + [n] -> PDF sayfasında vurgu"]
    end
```

### Hatalara karşı katmanlar

| Hata kaynağı | Önlem |
|---|---|
| Yanlış standart / sürüm (DDR4 değeri DDR5 cevabında) | Dokümanlar standart+sürüm varlığıyla etiketlenir. Soruda adı geçen standart aramayı **kesin** olarak o etiketi taşıyan dokümanlara daraltır; **etiketsiz dokümanlar kesin eşleşme sayılmaz**. İstenen standart/sürüm yüklü değilse kapsam **genişletilmez**: cevap "yüklü dokümanlarda yok" der ve ilgili yüklü dokümanları listeler. Araçlar (arama, parametre, tablo, sayfa görüntüsü) aynı kapsamı ve kullanıcının doküman/koleksiyon seçimini uygular; başka bir sürüme kaçamaz. Karşılaştırmalarda her standardın kanıtı ayrı toplanır. Standart adı verilmemişse ve kanıt kardeş sürümlerden (DDR4/DDR5 …) geliyorsa sistem cevap yerine **hangi sürümü kastettiğinizi sorar**; bir parametrenin doğrulanmış tablo satırları hız sınıfına / yoğunluğa / sıcaklığa göre farklı değer veriyorsa ve soru bunu söylemiyorsa o koşulu sorar (bkz. "Netleştirici sorular"). |
| Revizyon / belge türü karışması | Kimlik alanları ayrıdır: standart, doküman serisi (JESD79-5, "PCI Express Base", "PCI Express CEM"), sürüm, revizyon, tür. Yalnızca **aynı serinin aynı sürümünün** eski revizyonu yenisiyle geçersiz olur; Base ile CEM veya bir tasarım kılavuzu birbirinin revizyonu sayılmaz. Guide/appnote "bilgilendirici, spesifikasyonu geçersiz kılmaz" diye işaretlenir. Errata/ECN yalnızca ilgili serinin ilgili sürümüne bağlanır ve mümkünse maddeye (§4.2.6.3) bağlanır. Eski bir revizyonu soruda açıkça adlandırırsanız (ör. "JESD79-4B") o revizyon kullanılır. Kaynaklar farklı değer veriyorsa model çelişkiyi iki atıfla belirtmek zorundadır. |
| Tablo hücresinin yanlış okunması (min/max yer değişimi, yanlış birim, yanlış satır) | VLM yalnızca yapı önerir. Her değer, PDF metin katmanında **parametre satırı ile sütun başlığının (ve çok seviyeli başlıkta grup başlığının) kesiştiği tek hücrede** bulunmalı; birim satırda/başlıkta yazmalı; koşullar (8 Gb, DDR4-3200 …) sayfada ve gerekiyorsa aynı satırda olmalı. Sayfada başka yerde geçen aynı sayı kabul edilmez; iki eşit aday varsa belirsizdir. Aynı koşulu taşıyan başka bir parametrenin değeri de kabul edilmez ("8 Gb" hem tRFC1 hem tRFC2 satırında yazar). Doğrulanamayan satır **cevapta kullanılmaz** (araçla da geri alınamaz). `max(10 ns, 4 tCK)` gibi ifadeler tek sayıya indirgenmez; bilinmeyen birimler ve "1,200" gibi belirsiz sayı biçimleri SI değerine çevrilmez. |
| Tablonun biçimi (birleşik hücre, iki katlı başlık, yan sayfa) | Çizgili her PDF tablosunun **hangi hücresinin sayfada nerede durduğu** indekse yazılır; değer aranmaz, kendi hücresinden bilinir. Birkaç satıra yayılan ad (tRFC1 → 4 Gb / 8 Gb / 16 Gb) her satıra, iki katlı başlık tek ada ("DDR4-3200 / Min") yazılır; tablonun içine basılmış ad üst satıra alınır. Sonraki sayfada başlıksız süren tablo önceki sayfanın başlığını alır (başlık satırı sayfanın altında tek başına kalmışsa da): yalnızca tablo sayfanın sonunda bitip yenisinin başında sürüyorsa, sütunları aynıysa ve arada yeni bir tablo adı yoksa. Yan (`/Rotate`) sayfalarda tablo ile metin aynı yönde karşılaştırılır. Çizgisiz tablolarda ve eski indekslerde kelime konumlarıyla aranır. |
| Değer doğru, parametre yanlış ("tRCD 350 ns", kaynakta tRFC) | Cevap bir değeri sembolüyle veriyorsa kaynağa bakılır: o değer kaynakta geçtiği her yerde başka bir parametreye aitse ifade durdurulur. Emin olunamayan yerde karar denetçinindir. |
| Çizgisiz tabloda başka parametrenin değeri | Hücre sınırı çizilmemiş tablolarda değerin yanındaki ad okunur: değer başka bir parametrenin satırındaysa kabul edilmez, hangisine ait olduğu belli değilse "doğrulanmadı" kalır. |
| Taranmış (resim) sayfa | Metin katmanı olmayan sayfalar program içindeki OCR ile okunur (bilgisayarın kendisinde, internet ve model gerekmez). Tablo çizgileri resimden bulunur, her hücre ayrı okunur. İçinde rakam olan her kelime iki kez daha, farklı büyüklükte okunur; okumalar tutmuyorsa değer yerine **[?]** yazılır, **tahmin edilmez** ve hiçbir ifadeyi doğrulayamaz. Ondalık noktası görülüp okunmayan sayı da böyledir. Eğik (5 dereceye kadar), yan yatmış ya da ters taranmış sayfa önce düzeltilir; işaret yine sayfanın göründüğü yere konur. Taranmış sayfaya dayanan cevapta bu ayrıca yazar. OCR yine de yanılabilir: değeri sayfadan kontrol edin. |
| VLM birleştirmesinde veri kaybı | Birleştirme **tablo bazındadır**: yalnızca doğrulanmış ve içerik + konum + başlıkla güvenilir eşleşen PDF tablosu değiştirilir. Doğrulanmayan VLM tablosu hiçbir şeyin yerine geçmez; orijinal PDF metni kanıt olarak kalır, VLM sürümü yalnızca aramada kullanılır. Arama böyle bir tabloyu bulursa model sayfanın PDF metnini alır, eşleşmeyen VLM tablosu da yanına **atıf yapılamaz bir okuma yardımı** olarak eklenir (hangi değerin hangi satır/sütuna ait olduğunu görmek için). Doğrulama, denetçi ve kanıt konumu yalnızca PDF metnine bakar; yalnızca okuma yardımında geçen bir değer "doğrulanamadı" sayılır. Gösterilen rerank puanı da modele verilen metnin puanıdır. |
| Dizgi ayrıntıları (alt simge, iki satıra taşan ad, dipnot işareti) | Standartlarda "t" + alt simge "RFC" metin katmanında iki kelime çıkar; bitişik kelimeler tek etiket olarak da aranır. Hücresinde iki-üç satıra taşan parametre adı satır satır, her parça bir öncekinin hemen altında ve aynı hücrede aranır (ikinci satır hangi satır olduğunu belirler: 8Gb / 16Gb). Değerden sonra yükseltilmiş dipnot işareti ("295" + üst simge "1") metin katmanında "2951" diye birleşir; yazı boyutu ve taban çizgisinden ayırt edilir, ayrı tutulur ve hiçbir zaman değer sayılmaz ("2951" artık basılı değer kabul edilmez). Metinde ve tablolarda "295⁽1⁾" (295, dipnot 1) ve "10^-12" (on üzeri −12) olarak görünür. Kelime içindeki üst simge (I²C), sıra eki (1st), TM ve birim üssü (mm²) değişmez. Değer yine satır etiketi ile sütun başlığının kesişiminde olmalıdır. |
| Model "biliyorum" diye uyduruyor | Cevap sözleşmesi: giriş cümlesi dahil her teknik ifade [n] atıflı; mühendislik yorumu dayandığı kaynakları ve varsayımlarını gösterir. Atıfsız teknik ifade (başlıktan önce veya sonra, sayılı veya sayısız) denetimden kaçamaz. |
| Sorudaki değerin "standart değeri" gibi sunulması | Kullanıcının verdiği değerler ayrı bir **kullanıcı girdisi** kaynağıdır; belgeye dayanan ifadeler yalnızca atıf yapılan belge metniyle doğrulanır. Kullanıcı değeri hesapta kullanılabilir ama standart değeri gibi sunulamaz. |
| Hesap hatası / kaynaksız girdi | Hesaplar `calculate` aracıyla yapılır; ifadedeki her sayı bir kaynağa veya kullanıcı girdisine **izlenir**. Kaynaksız girdi içeren hesap, aritmetiği doğru olsa da doğrulanmış ifadeyi desteklemez. |
| Yine de hatalı ifade | **Deterministik kontrol** (atıf var mı, sayı+birim atıf yapılan kaynakta mı — 0,35 µs = 350 ns) → **bağımsız denetçi** (taze bağlam: yalnızca iddia + atıf yapılan kaynak). Denetçinin yalnızca o iddia kimliği için açık ve geçerli bir "supported" kararı onay sayılır; zaman aşımı, API hatası, bozuk/eksik/tekrarlı karar, token sınırında kesilmiş yanıt **onay değildir**. Denetçi istekleri modelin bağlam uzunluğuna (ayar veya sunucunun bildirdiği `max_model_len`, hangisi küçükse) yanıt payıyla birlikte sığacak şekilde gruplanır; başarısız bir istek ifade ifade, bağlam aşımı veya kesik yanıtta daha kısa alıntılarla yeniden denenir. Token sınırında kesilen bir kararın tekrarında yanıt için daha geniş yer (2048 token) ayrılır; kesilen yanıtın ne kadarının düşünme olduğu da bildirilir (sunucu düşünmeyi kapatmadıysa). Doğrulama kutusunda yalnızca sonuçsuz kalan denetçi hataları listelenir; tekrar denemede tamamlananlar "n ifade için denetçi tekrar denendi ve tamamlandı" diye ayrıca belirtilir. Teknik bir denetçi hatası "doğrulanamadı" olarak, denetçinin "desteklenmiyor" kararından ayrı gösterilir. Desteklenmeyen ifadeler bir kez düzelttirilir: model yalnızca o cümleleri yeniden yazar (veya kaldırır), diğer cümlelere dokunulmaz ve düzeltilen cümleler yeniden denetlenir; cevap yalnızca **doğrulanmış ifadelerden** yeniden kurulur. |
| Cevabın içindeki tabloda yanlış sütun ya da birim ("Max" altında min değeri) | Cevap tablosunun her satırı sütun başlığıyla birlikte denetlenir: birim başlıkta yazıyorsa sayıya uygulanır ("Min (ns)" altında 350 = 350 ns), denetçi satırı "Parametre: tRFC, Min (ns): 350" diye görür, kaynağın tablosunda başka bir sütunda duran değer kabul edilmez. Birim, kalın yazılmış, LaTeX ile ya da Türkçe ekle yazılmış olsa da okunur ("**350** ns", "350 ns'dir", "350 (µs)"); aralıklar ("1.14–1.26"), "tAA max" gibi satır adları ve yazıyla yazılmış sayılar ("üç yüz elli nanosaniye") da denetlenir. Satır numarası sütunu ("#", "No") değer sayılmaz. |
| Yanlış atıf (değer doğru, köşeli parantezdeki kaynak yanlış) | Bir ifadenin **tek** sorunu değerlerinin atıf yaptığı kaynakta olmaması ise ve cevapla birlikte verilen başka bir doğrulanmış kaynak bu değerlerin **hepsini** yazıyorsa, o kaynağın atfı mevcut atfın yanına eklenir (önce aynı belgeden kaynak). İfade baştan yeniden kontrol edilir ve **denetçinin onayı yine gerekir**; metnin geri kalanı değişmez. Düzeltme ifade ayrıntılarında "atıf düzeltildi" olarak gösterilir. Başka bir sorun varsa (atıfsız ifade, var olmayan kaynak, kaynakta hiç olmayan değer) düzeltme yapılmaz. |
| Soru tasarım dilinde, standart gereksinimi kendi terimleriyle yazıyor ("length matching gerekir mi?" ↔ intra/inter-pair skew sınırı) | Bunu bir eşleme tablosu değil LLM kurar, iki noktada: (1) planlayıcı, sorulan kavramı standartta hangi gereksinimin (sınır, zamanlama, elektriksel parametre, zorunlu prosedür) belirlediğini düşünüp onlar için de standardın terimleriyle arama sorgusu ve "standart bunu nasıl yazardı" diye değersiz (sayılar X) bir cümle üretir; bu cümle yalnızca anlamsal aramada kullanılır, kanıt olmaz ve gösterilmez. Ek model çağrısı yoktur. (2) Cevap modeli "bulunamadı" derse bir kez, ilgili gereksinimi araçlarla standardın terimleriyle araması istenir (araç çağırma açıksa; yalnızca bu cevaplarda bir model turu daha). Cevap kuralı: gereksinim atıfla verilir, tasarım sonucu "Mühendislik yorumu" bölümünde açıklanır; kaynakta olmayan bir değere dayanan sayısal dönüşüm (ör. ps → mm için kartın mm başına gecikmesi) sayı olarak verilmez — kullanıcı o değeri soruda verirse hesap onun varsayımı olarak yapılır. Doğrulama aynı. |
| Kanıt başka tabloda / bölümde ("bkz. Tablo 4-12") | Bulunan bir pasaj "Table 4-12", "Section 3.2", "clause 5.4.1", "§ 4.5" diye başka bir tabloya/bölüme başvuruyorsa, o tablo (başlık satırından bulunur; düz metindeki bir anma değil) veya bölüm ayrı bir kaynak olarak eklenir — en fazla 3 başvuru, her biri ~1200 token; kaynak listesinde "↪ başvurulan Tablo 4-12" diye işaretlenir. Başvuru başka bir belgeyi adıyla gösteriyorsa ("Table 4-12 of JESD79-5") tablo **o belgeden** alınır: belge yüklüyse, güncelse, tek anlamlıysa ve sorunun kapsamına giriyorsa. Değilse hiçbir şey eklenmez; pasajın kendi belgesindeki aynı numaralı tablo onun yerine konmaz. |
| Kaynak yüklü olmayan bir standarda gönderiyor ("… JESD22-A114'e göre test edilir") | Cevabın dayandığı kaynaklar okuyucuyu kütüphanede olmayan bir standarda gönderiyorsa ve o cümle soruyla ilgiliyse cevabın üstünde adı, kaynağı ve sayfasıyla yazar (en fazla 3). "Bulunamadı" cevabında da yazar: bilgi o belgede olabilir. Yalnızca adı geçen (karşılaştırma, kaynakça) ya da başka revizyonu yüklü olan standartlar yazılmaz. Bütün kütüphanenin listesi kalite raporundadır (3.3). |
| Şekilde görünen ama metinde yazmayan bilgi (zamanlama diyagramı, durum makinesi) | Şekiller adlarından bulunur ("Figure 27 — Read burst operation"): soru bir şekli soruyorsa ya da kaynak "Figure 27'ye bakın" diyorsa şekil hangi sayfada olursa olsun getirilir. Modelin yalnızca şekilden okuduğu ifade metinle doğrulanamaz; sayfanın görsel modelle çıkarılan dökümüne karşı **ikinci kez** denetlenir, orada da yoksa çıkarılır, varsa cevapta *(şekilden okundu)* diye **ayrı işaretlenir**. Hiçbir zaman "doğrulandı" sayılmaz. İçindeki her sayı yine sayfada metin olarak basılı olmalıdır: eğriden ya da eksenden okunan değer kabul edilmez. Atfa tıklayınca şeklin adı işaretlenir. |

### Doğrulama durumları

Her ifade için: **destekleniyor** · **desteklenmiyor** · **doğrulanamadı** (kontrol tamamlanamadı, ör. denetçi
hata verdi) · **şekilden okundu** (metinde yazmıyor, sayfadaki şekilden okundu; kendiniz bakın) · **uygulanmadı**
(doğrulama veya denetçi Ayarlar'da kapalı). Cevap düzeyinde: tümü doğrulandı /
bazıları çıkarıldı / şekilden okunan ifade var / bulunamadı / doğrulama tamamlanamadı / uygulanmadı / **netleştirme gerekiyor** (cevap,
belirtilmemiş bir koşula bağlı; "kaynakta bulunamadı" sonucundan ayrıdır). "Denetçi çağrıldı" ile
"denetçi başarıyla tamamlandı" ayrı alanlardır; arayüz yalnızca kontrol denendi diye "doğrulandı" demez.

**Denetçiye ipucu:** cümle ile dayandığı yer arasında anlamı çeviren bir kelime farklıysa ("not" var/yok, en az ↔ en çok, shall ↔
should, atlanmış bir "unless", başka standart) denetçiye oraya bakması söylenir. İpucu karar değildir: kararı denetçi kaynaktan verir.

**Kısa hükümler:** "Hayır, desteklenmez." gibi bir iki kelimelik cevaplar da ifadedir ve atıf ister; selamlama ve "Kısaca:"
gibi bağlayıcılar istemez. **Cevap yazılamaması** (sınırın dolması, sunucunun durması, boş cevap) hata olarak söylenir; hiçbir
zaman "bulunamadı" diye gösterilmez.

**Denetçinin cevap kalıbı:** denetçiden her karar bir JSON şemasıyla istenir; bunu destekleyen model sunucusu (vLLM
"structured outputs") modeli yazarken bu kalıba uydurur: yalnızca sorulan ifadelerin numaraları, yalnızca üç geçerli
karar, eksik ifade yok. Böylece doğru bir ifade, denetçi kararı yanlış biçimde yazdığı için cevaptan düşmez. Kalıp
kararın **doğru** olmasını sağlamaz, yalnızca okunabilir olmasını. Sunucu şemayı reddederse, onunla hata verirse ya da
kabul edip uygulamazsa eski yol sürer: cevap sonradan katı biçimde denetlenir, geçersiz karar tek tek yeniden sorulur.
Sunucunuzun kalıbı uygulayıp uygulamadığını Ayarlar'da sohbet modelinin **Test et** düğmesi ve `STUPlus.exe doctor`
yazar.
Akış sırasında yazılan taslak yalnızca ilerleme olarak (katlanmış, "doğrulanmamış" etiketiyle) gösterilir.

### Yerel hesaplama bütçesi

| Yerelde (exe) | Sunucuda (vLLM) |
|---|---|
| PDF ayrıştırma (PyMuPDF), kelime konumlarının çıkarılması (~2 ms/sayfa, indekslemede bir kez), sayfa render (yalnızca VLM sayfaları ve görüntülenen sayfalar), SQLite FTS5, numpy ile vektör arama, birim/sayı doğrulama, hücre eşleştirme ve kanıt konumu (cevap başına onlarca ms) | Sohbet + görsel model, embedding, reranker |

Exe ~65 MB (tek dosya); GPU, torch veya model dosyası gerektirmez. Sayfa geometrisi indekste sayfa başına
yaklaşık 4–8 KB yer kaplar (1000 sayfalık bir standart ≈ 5–8 MB). Vurgulama için tıklama başına model çağrısı
yapılmaz; konumlar indekslemede bir kez çıkarılır.

**Soru başına LLM çağrısı (doğruluk öncelikli mod):** planlayıcı 1 + cevap 1 (+ araç turları, en fazla 4) +
denetçi: bağlama sığan bir veya birkaç istek (paralel; başarısız istekteki ifadeler tek tek, bağlam aşımı veya
kesik yanıtta bir kez daha kısa alıntılarla) + gerekirse hatalı cümlelerin düzeltilmesi 1 + yalnızca düzeltilen cümlelerin yeniden denetimi. Model ilk turda
"bulunamadı" derse bir tur daha (ilgili gereksinimi arama hatırlatması; araç turu sınırı içinde). Embedding 1, rerank 1 istek (karşılaştırma sorularında standart başına 1). Standart yüklü
değilse veya netleştirici soru soruluyorsa cevap modeli hiç çağrılmaz.

**Süre nereye gidiyor:** her cevabın altındaki **"Süre: …"** düğmesi dökümü açar: soru çözümleme, arama,
şekil sayfaları, cevap yazma (kaç model çağrısı, düşünme açık mı, araç çağrılarının payı), doğrulama, hatalı
ifadeleri düzeltme, kanıt konumu; ayrıca her aşamanın model çağrıları (sayı, süre, üretilen token, bunun
düşünme kısmı, sunucunun okuduğu istem token'ları ve bunun önbellekten gelen kısmı, token/sn, ilk token'a kadar en
uzun bekleme). "Önbellekten" yalnızca sunucu bunu bildirince görünür (vLLM `--enable-prompt-tokens-details`; bkz.
2.2). Sunucu token sayısını bildirmiyorsa sayılar metin
uzunluğundan tahmin edilir (≈). Aynı döküm günlüğe de yazılır. Tipik olarak sürenin büyük kısmı cevap modelinin
ürettiği token'lardır: düşünme açıkken her araç turu ayrı ayrı düşünür. Hızlandırmak için (doğrulama
gevşetilmeden): Ayarlar → Düşünme `auto`/`off`, Gelişmiş → en fazla araç turu (varsayılan 4), sunucuda vLLM önek
önbelleği (prefix caching; araç turları aynı uzun istemi paylaşır) ve modelin token/sn hızı. Hatalı ifadeleri
düzeltme turu düşünmeden ve yalnızca hatalı cümleleri yeniden yazarak çalışır; şekil sayfası dökümleri (en fazla
2) aynı anda yapılır. Speculative decoding ve quantization gibi hızlandırmalar model sunucusunun (vLLM)
ayarlarıdır; uygulamadan açılamaz.

---

## 2. Kurulum

### 2.1 Exe'yi almak

Yayımlanan sürümler **[Releases](https://github.com/berkaytoptas12-commits/STU-Plus/releases)** sayfasındadır; bu dosyalar
silinmez. Ara derlemeler: GitHub Actions her push'ta Windows derlemesi yapar (**Actions → Build Windows exe → Artifacts →
STUPlus-windows**), bunlar 30 gün sonra silinir. İkisinde de aynı iki dosya vardır:

* `STUPlus-portable.exe` — tek dosya, kopyala-çalıştır.
* `STUPlus-win64.zip` — klasör sürümü (daha hızlı açılır; `STUPlus.exe` içinde).

Yeni bir sürüm yayımlamak: **Actions → Build Windows exe → Run workflow**, `release_tag` alanına etiketi yazın (ör. `v0.1.13`).
Derleme ve testler geçerse sürüm sayfası oluşur; geçmezse hiçbir şey yayımlanmaz. (`v*` etiketi göndermek de aynı işi yapar.)
Derleme, dondurulmuş exe üzerinde `STUPlus.exe selftest` çalıştırarak PDF ayrıştırma, indeksleme, arama,
gömülü arayüz ve pywebview'in pakete girdiğini doğrular. Exe'yi kapalı ağa normal dosya olarak taşıyın.
Derleme, kütüphanelerin `packaging/constraints.txt` dosyasında sabitlenmiş sürümleriyle yapılır (STU v0.14.2'nin
derlendiği ve test edildiği sürümler): bir kütüphanenin yeni sürümü exe'yi depoda hiçbir şey değişmeden değiştiremez.
Bir kütüphaneyi güncellemek için o satır bilerek değiştirilir; testler ve exe öz denetimi yeniden çalışır.

**Gereksinim:** Microsoft Edge **WebView2 Runtime** (Windows 11'de hazır; Windows 10'da yoksa Microsoft'un
"Evergreen Standalone Installer" çevrimdışı kurulumunu bir kez çalıştırın).

### 2.2 Model sunucuları (vLLM)

`deploy/vllm-serve-example.sh` dört uç nokta için örnek komutları içerir. Önemli bayraklar:

* Sohbet modeli: `--enable-auto-tool-choice --tool-call-parser hermes` (araçlar için) ve
  `--reasoning-parser qwen3` (düşünme metni cevaba karışmasın). Görsel giriş için `--limit-mm-per-prompt`.
  Modelinizin kartında önerilen parser adlarını kullanın.
* Önek önbelleği: `--enable-prefix-caching` (yeni vLLM sürümlerinde zaten açık) istemin daha önce hesaplanmış
  başını yeniden kullanır. Uygulamanın istemleri buna göre dizilidir: her istek sabit talimatlar ve araç
  tanımlarıyla başlar; bir sorunun araç turları ve düzeltme adımı aynı mesajları uzatır, kaynaklar her turda
  yeniden hesaplanmaz. `--enable-prompt-tokens-details` önbellekten gelen kısmı bildirir; cevabın altındaki
  "Süre" dökümünde aşama başına "istem N token (önbellekten: M)" olarak görünür. Araç turu olan bir soruda cevap
  aşamasında "önbellekten" hiç görünmüyorsa önbellek kapalı ya da sunucu bunu bildirmiyor demektir.
* Embedding: `--runner pooling` (eski sürümlerde `--task embed`), ör. Qwen3-Embedding-0.6B.
* Reranker: Qwen3-Reranker için `--hf_overrides` (dosyada); bge-reranker-v2-m3 ek ayar istemez.

Sunucu araç çağrısını desteklemiyorsa uygulama bunu fark eder ve araçsız (ön-getirilmiş kaynaklarla) devam eder.

### 2.3 İlk açılış: Ayarlar

**Ayarlar** penceresinde yalnızca her kullanıcının ihtiyaç duyduğu üç şey vardır: **tek bir ortak API anahtarı**
(sohbet/vLLM, görsel model, embedding ve reranker sunucularının hepsine bu anahtar gönderilir; servis başına ayrı
anahtar yoktur), **sohbet modelleri** (Kapsamlı ve Hızlı, aşağıda) ve **bildirim**. Görsel model, embedding ve
reranker sunucuları, cevaplama,
gelişmiş ayarlar ve bağlantı güvenliği **Admin › Ayarlar** sekmesindedir (aşağıdaki maddeler orada). Her servis için
yalnızca **API adresi** (`http://sunucu:8000/v1`) ve **Model** girilir. Eski bir sürümde servis başına girilmiş
anahtarlar ilk kayıtta ortak anahtara taşınır (sohbet modelininki esas alınır; şifreli hâliyle taşınır).
Anahtar varken alan **kilitlidir (🔒)**: kazayla değiştirilmesin diye maskeli ve salt okunur durur; kilide tıklayan
herkes açıp (🔓) yeni anahtarı yazabilir, kaydedince alan yeniden kilitlenir. Alanın altında anahtarın nereden
geldiği yazar: **kurum ayarlarından** ya da **bu bilgisayarda değiştirildi** (bu durumda **Kurum anahtarına dön**
bağlantısı çıkar). Kullanıcının değiştirdiği anahtar yalnızca kendi bilgisayarında geçerlidir; alanı boşaltıp kaydetmek
de kurum anahtarına döner. Model listesi sunucunun `/v1/models` ucundan **otomatik çekilir** ve açılır listede gösterilir;
**Test et** düğmesi bağlantıyı ve modeli dener (embedding boyutu, rerank skoru, LLM cevabı; sohbet modellerinde ayrıca
sunucunun denetçi kalıbını uygulayıp uygulamadığı).

* **İki sohbet modeli: Kapsamlı ve Hızlı.** Ayarlar'da **Sohbet modeli — Kapsamlı** (önceki "sohbet modeli") ve
  **Sohbet modeli — Hızlı** ayrı ayrı seçilir. Hızlı model seçiliyse sohbet kutusunun solunda küçük bir
  **Kapsamlı | Hızlı** seçimi çıkar; her soru seçili modelle cevaplanır ve seçim bu bilgisayarda hatırlanır
  (ilk açılışta Kapsamlı). Hızlı seçildiğinde sohbet modelinin yaptığı **her iş** o soru için hızlı modelle yapılır:
  soru çözümleme, cevap, bağımsız denetçi ve atıf düzeltme. Arama, rerank, sayı/birim kontrolü ve doğrulama
  kuralları iki modda da aynıdır; görsel model (VLM) de değişmez.
  * Hızlı modelin **API adresi** boş bırakılırsa kapsamlı modelin sunucusu kullanılır (aynı vLLM sunucusunda iki
    model varsa). Model boşsa sohbette seçim gösterilmez ve her şey eskisi gibi çalışır.
  * İki modelin düşünme ayarları **Admin › Ayarlar**'da yan yanadır: "Kapsamlı model: düşünme modu / düşünme
    kontrolü" ve "Hızlı model: düşünme modu / düşünme kontrolü". Düşünme modu iki model için de varsayılan olarak
    `on`; hızlı modelin düşünme kontrolü varsayılan olarak kapsamlı modelle aynıdır (farklı aileden bir model için
    ör. Qwen → `chat_template`, Gemma 4 → `reasoning_effort`). Araç kullanımı, bağlam bütçesi ve diğer cevaplama
    ayarları iki model için ortaktır.
  * Cevabın altındaki süre düğmesi hızlı modelle cevaplanan sorularda "· Hızlı" der; ayrıntıda cevaplayan modelin
    adı yazar. Kullanım günlüğü cevaplayan modeli kaydeder. **Admin › Değerlendirme**'de soru setini hangi modelle
    çalıştıracağınız seçilir (iki modelin doğruluğunu karşılaştırmak için); raporda model yazar.
  * Görsel model "Sohbet modeliyle aynı" ise kapsamlı modeldir: hızlı modelle cevaplanan bir soruda şekil sayfaları
    kapsamlı model tarafından metne dökülür (hızlı model görüntü okuyamayabilir).
  * Hızlı model kurum ayarlarına da yazılır.
* Görsel model: "Sohbet modeliyle aynı" (çok kipli Qwen: şekil sayfaları cevap modeline görüntü olarak gider)
  veya ayrı bir VLM (sohbet modeli yalnızca metin alıyorsa sayfa görüntüleri VLM tarafından metne dökülür).
* Düşünme modu: `on` (varsayılan), `auto` (karşılaştırma / çok parçalı sorularda açık), `off`; kontrol yöntemi
  `chat_template` (Qwen `enable_thinking`) veya `reasoning_effort` (ör. vLLM'de Gemma 4). `reasoning_effort`
  düşünmeyi yalnızca açabildiği için düşünmemesi gereken çağrılar (denetçi, soru çözümleme, düzeltme) ayrıca
  `chat_template_kwargs: {"enable_thinking": false}` gönderir; sunucu bunu reddederse bir kez günlüğe yazılır ve
  gönderilmez.
* Doğrulanamayan iddialar: **Kaldır** (varsayılan) veya **İşaretle**.
* **Bildirim:** pencere küçültülmüş, simgenin arkasına gizlenmiş veya başka pencerelerin arkasındayken cevap
  hazır olunca Windows bildirimi (varsayılan açık; Windows'un odak yardımı / sessiz saatleri geçerlidir).
* **Tema:** uygulama **koyu** temayla açılır; Ayarlar › Genel › **Tema: Koyu | Açık** ile değiştirilir. İkisi de
  müdürlüğün "Yapay Zeka Asistanları" menüsünün renklerindedir: Koyu, menünün kendisi (kömür grisi paneller, bronz
  düğmeler ve vurgular, kırık beyaz yazılar); Açık, aynı bronzun açık zeminli eşi (açık sıcak gri zemin, kırık beyaz
  paneller, kömür grisi yazılar, bronz düğmeler; bağlantı ve atıflar okunsun diye daha koyu bronz). Seçim hemen
  uygulanır ve kullanıcının kendi ayarıdır (kurum ayarlarına yazılmaz). Sayfa sunucudan seçili temayla gelir, pencere
  açılırken diğer tema bir an bile görünmez.
* **Kişisel dosyaların indeksleme durumu** (Ayarlar'ın altında): kişisel klasördeki ve bağlı klasörlerdeki her
  belgenin durumu (bkz. 3.5).
* **Bağımsız denetçi açık/kapalı** (Cevaplama bölümünde): kapalıyken ifadeler yalnızca sayı/birim ve atıf
  kontrolünden geçer, anlamsal olarak denetlenmez; ayarın altında bu uyarı, cevabın doğrulama kutusunda "bağımsız
  denetçi kapalı" yazar.
* **Gelişmiş:** model bağlam uzunluğu (token; sunucunun bildirdiği değer yanında gösterilir, küçük olan
  kullanılır), denetçinin bir istekte göreceği en fazla ifade (denetçi kapalıyken devre dışı), **top k** ayarları (modele verilen en fazla pasaj, varsayılan 8,
  1–30; rerank'e giden aday sayısı, varsayılan 40; anahtar kelime ve vektör aramasının aday sayıları, varsayılan 50;
  pasajlar bağlam bütçesine — bağlam uzunluğunun %60'ı — sığdığı kadar verilir, rerank aday sayısı top k'den küçük
  olamaz), yanlış atıf düzeltmesi (açık/kapalı), yeri bulunamayan alıntı için kaynağın cümlesini modele sorma
  (açık/kapalı; bkz. "PDF'de kanıt vurgulama"), yalnızca şekilden okunan ifadeleri işaretleyerek gösterme (kapalıysa
  cevaptan çıkarılır), "bulunamadı"
  demeden önce ilgili gereksinimi bir kez daha aratma (açık/kapalı), en fazla araç turu (0–10, varsayılan 4;
  her tur ayrı bir model çağrısıdır), izlenecek
  tablo/bölüm başvurusu sayısı (0 = kapalı), VLM tablo sayfası eşiği ve belge başına VLM sayfa sınırı. Değerler
  aralık denetiminden geçer. VLM eşiği veya sayfa sınırı değişirse belgeler bir sonraki taramada yeniden işlenir
  (daha önce okunan sayfalar önbellekten gelir).

Ayarlar `%APPDATA%\STUPlus\settings.json` dosyasına yazılır; API anahtarları **Windows DPAPI** ile kullanıcı
hesabına bağlı şifrelenir.

**STU ile yan yana:** STU Plus yalnızca kendi `STUPlus` klasörlerini kullanır; Sayısal Tasarım Uzmanı'nın (STU)
`SayisalTasarimUzmani` ve eski adı `TechRAG` klasörlerini okumaz, onlara yazmaz. İki uygulama aynı bilgisayarda kendi
ayarlarıyla birlikte kurulabilir ve aynı anda çalışabilir; STU'nun ayarları ve API anahtarları STU Plus'a taşınmaz
(ilk açılışta Ayarlar'dan girilir ya da kurum ayarlarından gelir). Python paketi (`techrag`), komut satırı adı ve
`TECHRAG_*` ortam değişkenleri teknik ad olarak kaldı; bu ortam değişkenleri tanımlıysa iki uygulama da okur.

### 2.4 Kurum ayarları (exe'yi başkalarına verirken)

Ayarlar her Windows kullanıcısının kendi profilinde (`%APPDATA%\STUPlus\settings.json`) tutulur; exe'yi
başkasına verince ayarlar onunla gitmez. Bunun için ayarlar bir kez **ortak bir ağ klasörüne** kaydedilir:

1. Kendi bilgisayarınızda her şeyi ayarlayıp kaydedin (Ayarlar ve Admin › Ayarlar), ortak kütüphaneyi ağ yolundan
   açın (`\\sunucu\paylasim\library`).
2. **Admin › Ayarlar › Kurum ayarları**: klasörü seçin (ör. ortak kütüphane klasörü) ve **Kurum ayarlarını
   kaydet**. Klasöre `kurum-ayarlari.yaml` yazılır: model sunucuları ve modeller, düşünme/araç/cevaplama ve gelişmiş
   ayarlar, bağlantı güvenliği, ortak kütüphane klasörü (ve **diğer kullanıcıların onu salt-okunur açması**,
   varsayılan işaretli), kullanım günlüğü klasörü ve **"Ortak API anahtarını da kurum ayarlarına yaz"** işaretliyse
   **ortak API anahtarı**. Bu kutu yeni kurulumda kapalıdır; kurum dosyasında zaten anahtar varsa işaretli gelir
   (yeniden kaydetmek anahtarı kimseden almaz). İşareti kaldırıp kaydetmek anahtarı dosyadan çıkarır ve sonuç bunu
   söyler. Anahtar dosyaya **düz metin** olarak yazılır: klasörü okuyabilen herkes görebilir, bu yüzden klasörün okuma
   iznini yalnızca uygulamayı kullanacak kişilere açın. Uygulama dosyanın izinlerine bakar ve herkesi kapsayan bir grup
   (Everyone, Authenticated Users, Domain Users, Users) okuyabiliyorsa kırmızıyla yazar; paylaşımın kendi izinleri daha dar
   olabilir. **Kişisel klasörler
   yazılmaz.** **"Admin yetkisi olan kullanıcı adları"** alanına (her satıra bir ad) yazılan kullanıcılar Admin'i
   kullanabilir; boş bırakılırsa herkes (bkz. 3.6). Kendi adınız listede yoksa kaydedilmez (kendinizi kilitlememeniz
   için); alanın altında sizin kullanıcı adınız yazar. Dosya yarım kalmayacak şekilde yazılır; o klasöre yazma
   izniniz olmalıdır.
3. Aynı anda exe'nin yanına bu klasörü gösteren `STUPlus.kurum.txt` bırakılır. Exe'yi dağıtırken bu
   dosyayı da verin: zip sürümünde klasörün içinde kalır; portable exe'yi bu dosyayla aynı klasörde verin; exe ağ
   klasöründen çalıştırılıyorsa bir şey yapmanız gerekmez. Exe'nin klasörüne yazılamıyorsa uygulama dosyanın adını
   ve içine yazılacak satırı söyler.
4. Diğer kullanıcının uygulaması açılışta ayarları bu klasörden okur. Kurum dosyasında ortak API anahtarı varsa
   kullanıcı hiçbir şey girmeden başlar; yoksa ilk açılışta yalnızca **API anahtarı** sorulur (Ayarlar penceresi
   kendiliğinden açılır) ve o kullanıcıya şifreli kaydedilir. Kurum anahtarı kullanıcının ayar dosyasına hiçbir zaman
   yazılmaz (sonradan değişip değişmediğini anlamak için yalnızca geri çevrilemez bir parmak izi tutulur); klasöre
   ulaşılamayan günler için bilgisayarda tutulan kurum ayarları kopyasında da anahtar şifrelidir.

* **Ortak anahtarı korumanın yolları** (BT biriminizle seçin), en güvenliden başlayarak: (1) model sunucusunda ya da önündeki
  geçitte **kullanıcı başına anahtar**: biri sızarsa yalnızca o iptal edilir; (2) anahtarı dosyaya **yazmamak**: her kullanıcı
  bir kez girer, kendi bilgisayarında şifreli durur; (3) anahtar dosyada, ama klasörü yalnızca uygulamayı kullanan gruba
  açmak. Anahtarı "gizleyerek" dosyaya koymak koruma değildir: programın okuyabildiğini, dosyayı okuyabilen herkes çözebilir.
* **Kurum ayarları varsayılandır, kilit yoktur:** kullanıcı bir ayarı değiştirirse onun değeri geçerlidir. Kullanıcının
  kendi dosyasına yalnızca kurum ayarından farklı olan değerler yazılır; böylece kurum dosyasını sonradan
  değiştirdiğinizde (yeniden **Kurum ayarlarını kaydet**) değişiklik, o ayarı kendisi değiştirmemiş herkese bir sonraki
  açılışta uygulanır. Exe'yi yeniden dağıtmanız gerekmez.
* **En yeni karar geçerlidir:** kullanıcının kendi değeri, seçtiği anda kurum dosyasında o ayarın değeri neyse onunla
  birlikte kaydedilir. Siz kurum dosyasında **o ayarı** sonradan değiştirirseniz (ör. ortak kütüphane klasörünü
  taşırsınız) sizin yeni değeriniz, o ayarı kendisi değiştirmiş kullanıcılarda da bir sonraki açılışta geçerli olur;
  kullanıcı isterse yeniden değiştirebilir. Değiştirmediğiniz ayarlarda kullanıcıların kendi seçimleri kalır.
  Kurum dosyasını her kaydedişte **değeri değişen her ayar** yeni karar sayılır.
* **Eski kurulumlar:** STU 0.13.2'den önce kaydedilmiş kişisel değerlerin ne zaman seçildiği tek tek bilinmez. Bunun için
  dosya tarihlerine bakılır: kullanıcının ayar dosyası kurum dosyasının son kaydından **önce** yazıldıysa kurum değeri
  geçer (ör. sonradan kütüphaneyi taşıdığınız bir iş arkadaşı); **sonra** yazıldıysa kullanıcının değeri kalır (ör.
  yöneticinin kendi bilgisayarı: "Kurum ayarlarını kaydet" ayar dosyasını hemen ardından yazar). Bu karşılaştırma
  yalnızca bir kez, yeni sürümün ilk açılışında yapılır. **Kişisel klasör, dil ve kullanıcının ortak kütüphaneyi
  salt-okunur açıp açmadığı** her zaman kullanıcıda kalır. **Ortak API anahtarı** da diğer ayarlar gibidir: kullanıcının
  kendi bilgisayarında değiştirdiği anahtar geçerli kalır; siz kurum anahtarını sonradan değiştirirseniz yeni anahtar
  herkese geçer.
* Yerine kurum değeri geçen kişisel değerler silinmez: kullanıcının `settings.json` dosyasında `_org_replaced` altında
  saklanır ve uygulanmaz (API anahtarı hariç: onun yalnızca değiştirildiği ve ne zaman değiştirildiği tutulur). **Admin › Ayarlar**'daki kurum ayarları satırı o açılışta hangi ayarların değiştiğini söyler.
* **Yeni ayarlar uygulama yeniden başlayınca okunur.** Sohbet penceresinin ✕ düğmesi uygulamadan çıkmaz, exe'ye yeniden
  çift tıklamak da çalışan uygulamayı öne getirir; tam çıkış: simgeye sağ tık → **Uygulamadan çık**.
* **Bulunma sırası:** `TECHRAG_ORG_SETTINGS` ortam değişkeni (BT grup ilkesiyle verebilir; klasör veya dosya yolu) →
  exe'nin yanındaki `STUPlus.kurum.txt` → ilk açılışta verilen klasör. Hiçbiri yoksa ve uygulama hiç
  ayarlanmamışsa ilk açılışta bir kez "Kurum ayarları nerede?" diye sorulur ("Kurum ayarı kullanmıyorum" da
  seçilebilir).
* **Ağ klasörüne ulaşılamazsa** (ör. dizüstü ağ dışında) son okunan kopya kullanılır ve üst şeritte belirtilir.
* **Dosya elle düzenlenirse:** Not Defteri'nin her kayıt biçimi (UTF-8, ANSI, Unicode) okunur. Yanlış yazılmış tek bir değer
  atlanır, gerisi uygulanır (Admin › Ayarlar'da hangi değerin atlandığı yazar). Dosya boş ya da bozuksa son okunan kopya
  kullanılır ve üst şeritte yazar. Hiçbiri uygulamanın açılmasını engellemez.

### 2.5 Ağdaki ortak kütüphanenin yerel kopyası

Ağ klasöründeki bir indeks SQLite tarafından sayfa sayfa (4 KB) ağ üzerinden okunur; her yeni soru anahtar kelime
dizininin başka bölümlerini okuduğu için arama yerelde saniyeler sürerken ağda dakikalar sürebiliyordu. Ortak kütüphane
**salt-okunur ve bir ağ klasöründen** (UNC yolu veya ağ sürücüsü) açıldığında uygulama indeksin (`index.sqlite`) bir
kopyasını bu bilgisayara (`%LOCALAPPDATA%\STUPlus\cache\mirror\…`) alır ve aramayı oradan yapar.
Belgeler (PDF'ler) ağda kalır; bir sayfa yalnızca görüntülenirken okunur.

* **Kopyalama:** büyük bloklarla, tek seferde (ağda hızlı yol). Kopya kullanılmadan önce denetlenir: kopyalanırken
  ağdaki dosya değişmişse atılıp yeniden alınır, SQLite bütünlük denetiminden (`quick_check`) geçmeyen kopya
  kullanılmaz. Kopya tamamlanmadan devreye girmez; yer yoksa alınmaz (neden yazılır).
* **Güncellik:** ağdaki indeks **uygulama açılırken** denetlenir (sürüm damgası, boyut ve tarih: birkaç baytlık okuma;
  kütüphane Admin'den yeniden açıldığında ve **Şimdi denetle** ile de). Kütüphane ağda güncellendiyse (indeksleme,
  kaldırma, geri alma…) yeni kopya arka planda alınır ve uygulama ona geçer; o sırada önceki kopya cevap vermeye devam
  eder, süren bir soru başladığı kopyayla biter. Eski kopya silinir. Uygulama açıkken düzenli denetim yapılmaz.
* **İlk açılış:** kopya hazır olana kadar sorular ağdaki kütüphaneden cevaplanır (beklemez); ekranın üstündeki şerit
  kopyanın ilerlemesini gösterir ("Ortak kütüphanenin yerel kopyası alınıyor: %40 (ilk açılış, bir kez)") ve kopya
  devreye girince kaybolur. Sonraki açılışlarda kopya hemen kullanılır ve arkadan denetlenir.
* **Kopyaya geçiş ve bellek:** yeni kopyaya geçilirken önceki kütüphanenin arama vektörleri önce bellekten bırakılır,
  sonra yenisininki yüklenir; geçiş, süren bir soru varsa onun bitmesini bekler, geçiş sırasında sorulan soru birkaç
  saniye bekler. Böylece bellekte hiçbir zaman iki takım vektör bulunmaz (belleği az bir bilgisayarda kopya bitmeden
  soru sorulunca "MemoryError" veriyordu). Bu, Hızlı modelle süren bir soru veya değerlendirme için de geçerlidir:
  geçişten sonra o da yeni kopyadan cevaplar. Kütüphane güncellendiğinde (indeksleme, kaldırma) arama verisi yeniden
  yüklenirken de eskisi önce bırakılır.
* **Ağ yokken:** kopya çalışmaya devam eder (üst şeritte belirtilir); belge sayfaları ağa bağlanınca görüntülenir.
* **Admin › Ortak kütüphane:** kopyanın durumu (güncel / alınıyor / alınamadı, boyut, son eşitleme), **Şimdi denetle**
  ve kopyayı kapatma. Kütüphaneye yazan kişi (salt-okunur olmayan açış) her zaman ağdaki dosyayı kullanır.
* Bedeli: her kullanıcının diskinde indeks büyüklüğünde yer (indeks belgelerin metnini içerir); kütüphane
  güncellendikten sonra, kullanıcı uygulamayı yeniden açana (veya **Şimdi denetle**'ye basana) kadar önceki sürüm
  aranır.
* Ayar: `paths.mirror` = `auto` (ağ klasörleri; varsayılan) | `on` | `off`.
* **Arama vektörlerinin belleği:** vektörler bellekte indekste saklandıkları gibi 16 bit tutulur (ör. 51 749 parça ×
  4096 boyut: ~400 MB; önceden 32 bite çevrilip ~800 MB) ve yükleme anında ayrıca bütün satırların bir listesi
  tutulmaz. Benzerlik 32 bitle, bloklar hâlinde hesaplanır; 16→32 bit çevirme kayıpsız olduğu için bulunan kaynaklar
  ve sıraları aynıdır. Bedeli: soru başına birkaç yüz milisaniye hesaplama.
* Elle düzenlenmiş bir kurum dosyası yalnızca **ortak API anahtarını** (`auth: api_key`) koyabilir; servis başına
  anahtar, sunucu erişim anahtarı veya kişisel klasör yolu **koyamaz**, bu alanlar okunurken atılır.

---

## 3. Kütüphane

### 3.1 Belge klasörü ekle (önerilen)

Belgeleriniz zaten klasörlerde duruyorsa ana klasörü bir kez seçin:

```
Teknik_Belgeler\                    <- seçilen ana klasör
├── PCIe\        Base_Specification.pdf, CEM.pdf          -> bucket "PCIe"
├── Ethernet\    Standard.pdf, Design_Guide.pdf           -> bucket "Ethernet"
├── DDR\
│   ├── DDR4\    Specification.pdf                        -> bucket "DDR" (alt yol "DDR4")
│   └── DDR5\    Specification.pdf                        -> bucket "DDR" (alt yol "DDR5")
└── Genel_Not.pdf                                          -> "Genel (ana klasör)"
```

1. **Admin › Ortak kütüphane › Belge klasörü ekle** → Windows klasör seçme penceresinde ana klasörü seçin.
2. Önizleme penceresi bulunan **bucket'ları ve belge sayılarını**, atlanacak desteklenmeyen dosyaları, boş
   klasörleri, izlenmeyen bağlantıları ve okunamayan öğeleri gösterir (bu aşamada hiçbir şey indekslenmez).
3. **İndeksle** → tüm koleksiyon arka planda işlenir; panelde ilerleme (bucket, dosya, tamamlanan/toplam,
   hatalar) görünür, pencere donmaz. Bir dosyanın işlenememesi diğerlerini durdurmaz; hatalı dosyalar listelenir.

Kurallar:
* Ana klasörün **doğrudan altındaki klasörler** bucket'tır; daha derindeki klasörler aynı bucket'ta kalır ve
  göreli alt yol ayrıca saklanır. Bucket adı klasör adının kendisidir (Türkçe karakterler ve boşluklar korunur;
  içeride ayrı bir ASCII kimlik kullanılır). Dosya adından veya model tahmininden üretilmez.
* Klasör adı yalnızca **koleksiyon bilgisidir**; belgenin standart/revizyon kimliği belgenin kendisinden
  (başlık, ön sayfalar, meta veri) çıkarılır. `DDR/DDR5/Specification.pdf` klasöründe olduğu için DDR5 sayılmaz.
* Farklı klasörlerdeki aynı adlı dosyalar ayrı belgelerdir; birbirinin üzerine yazılmaz.
* Sembolik bağlantılar ve junction'lar izlenmez; seçilen klasörün dışına çıkılmaz, döngüye girilmez.
* Belgeler **bulundukları yerden okunur**: kaynak klasöre hiçbir şey yazılmaz, dosyalar taşınmaz veya yeniden
  adlandırılmaz, yazma izni gerekmez. İndeks ve önbellek kütüphane klasöründe tutulur.

### 3.2 Yeniden tara

**Admin › Ortak kütüphane › Yeniden tara** önce neyin değiştiğini gösterir, onaydan sonra uygular:

| Durum | Ne yapılır | API maliyeti |
|---|---|---|
| Yeni / içeriği değişmiş | Tam işlenir | VLM + embedding (+ meta veri LLM) |
| Ayrıştırma/tablo çıkarımı ayarları değişmiş ya da uygulamanın yeni sürümü belgeleri daha iyi okuyor | Yeniden işlenir | Yalnızca metni değişen parçaların embedding'i; VLM sonuçları model/ayar değişmediyse önbellekten |
| Değişmemiş (boyut+tarih aynı, ya da tarih değişse de SHA-256 aynı) | Atlanır | Yok |
| Taşınmış / başka klasöre kopyalanmış aynı içerik | İndeks satırları yeniden kullanılır | Yok |
| Kaynağı silinmiş | İndekste kalır ama **cevaplarda kullanılmaz**, kullanıcıya listelenir; "İndeksten kaldır" ile silinir | Yok |
| Klasör erişilemiyor (ör. ağ paylaşımı kopuk) / alt klasör okunamıyor | **Hiçbir belge silinmiş sayılmaz**, olduğu gibi bırakılır | Yok |

**Tamamen yeniden oluştur** kutusu değişmemiş belgeleri de baştan işler; onay penceresi bunu belge sayısıyla yazar. Kutu tek
seferliktir, taramadan sonra kendiliğinden kalkar.

**Aynı anda tek yazan:** ortak kütüphaneye aynı anda yalnızca bir bilgisayar yazar. Bir yönetici indekslerken başka bir
bilgisayardan tarama, belge kaldırma ya da aynı klasöre yayımlama başlatılırsa hiçbir şey yazılmaz; kimin, hangi bilgisayardan
ve ne zamandan beri yazdığı söylenir. Soru sormak etkilenmez. Bunun için indeksin yanında yazma süresince küçük bir dosya durur
(`yaziliyor.lock`: kullanıcı adı, bilgisayar adı, başlangıç). İş bitince ya da uygulamadan çıkılınca silinir; bilgisayar çöker ya
da ağdan koparsa bir dakika sonra geçersiz sayılır, elle silmek gerekmez. 0.1.12'den eski sürümler bu dosyayı tanımaz:
yöneticilerin hepsi güncellemelidir.

**Yedekler:** ortak kütüphane değiştirilmeden önce dizinin (`index.sqlite`) günde en çok bir kopyası kütüphanedeki `yedek`
klasörüne alınır; son iki kopya saklanır. Bozuk bir dizin yedeklenmez, iyi kopyaların üzerine yazmaz. Dizin okunamaz hale
gelirse program bunu adıyla söyler; **Admin › Ortak kütüphane › Yedekler**'den bir kopyaya dönülür. O tarihten sonra eklenen
belgeler sonraki taramada yeniden işlenir; önceki dizin silinmez, `index-onceki-…` adıyla kalır.

**Sürüm uyarısı:** kütüphane onu en son yazan program sürümünü saklar. Daha eski bir sürümle açan kullanıcı üst şeritte uyarılır.
İleride bir sürüm eski sürümlerin yazmasını engellemek zorunda kalırsa eski sürüm soru sormaya devam eder, indekslemez.
0.1.14'ten eski sürümler bu notu tanımaz ve uyarmaz.

Embedding modeli değiştiyse tam yeniden indeksleme gerekir (uygulama bunu söyler). Model sunucusu hız sınırına
takılırsa (HTTP 429/503) `Retry-After` beklemesine uyulur; servis başına en fazla 3 deneme, en fazla 60 sn
bekleme (`max_retries`, `max_retry_wait`). Eşzamanlılık sınırlıdır (`embedding.concurrency`,
`vision.concurrency`, varsayılan 4).

### 3.3 İndeksleme kalite raporu

**Admin › Ortak kütüphane › İndeksleme kalite raporu** (veya indeksleme bittiğinde iş kutusundaki "Kalite raporu")
raporu açar. Rapor
indekste kalıcıdır (yeniden açılışta kaybolmaz) ve **indekslemenin ne yaptığını** anlatır; cevap doğruluğu ölçüsü
değildir.

* **Son çalıştırma özeti:** işlenen (yeni/güncellenen), değişmediği için atlanan, yeniden kullanılan (taşınmış/kopya),
  kısmen işlenen, başarısız, erişilemeyen ve kaynağı olmayan belge sayıları; VLM için incelenen sayfa (kaçı
  önbellekten), tablo bulunan sayfa, **incelenip tablo bulunmayan** sayfa, **VLM'in başarısız olduğu** sayfa,
  tablo işareti bulunmayan veya eşiğin altında kalan (incelenmeyen) ve sayfa sınırı yüzünden incelenmeyen
  sayfalar (bkz. "VLM'e hangi sayfalar gider"); çıkarılan,
  PDF metniyle hücre hücre eşleşen ve eşleşmeyen tablolar; doğrulanan/doğrulanamayan parametre satırları (oran
  her zaman paydasıyla: "4/4 doğrulandı (%100) — payda: VLM'in çıkardığı satırlar"); embedding ve indeks yazma
  hataları. VLM kapalıysa bu açıkça yazılır ("tablolar yalnızca PDF metninden okundu").
* **Belge ayrıntıları:** belge adı, bucket, son işlem zamanı, yeniden işleme gerekip gerekmediği; her sorun için
  aşama (okuma / ayrıştırma / belge bilgisi / VLM / embedding / indeks yazımı), PDF sayfası, varsa tablo adı,
  anlaşılır neden ve önerilen işlem. Kaynak PDF mevcutsa **"Sayfaya git"** o sayfayı sağ panelde açar.
* **Eksik standartlar** (açınca hesaplanır): belgelerin okuyucuyu gönderdiği ama kütüphanede olmayan standartlar, en çok
  belgede geçen önce; her biri için kaç belgede geçtiği ve geçtiği sayfalar (tıklanınca açılır). Hangi belgeyi eklemenin
  işe yarayacağını gösterir. Model kullanılmaz; yalnızca yayın numarasıyla yazılmış standartlar bulunur (JESD, IEC, IEEE,
  MIL-STD, IPC, ISO …), "USB şartnamesi" gibi adlar bulunmaz.
  Başarısız bir belgenin önceki indeksi varsa "önceki indeks korunuyor ve cevaplarda kullanılıyor" yazar.
* **Taranmış sayfalar:** kaç sayfanın OCR ile okunduğu, okunamayan sayfalar ve güvenle okunamayan sayıların kaç tane ve hangi
  sayfalarda olduğu belge ayrıntılarında yazar. Hiç metni çıkarılamayan
  belge "kısmen işlendi" görünür; önceden "sorunsuz" görünüyordu.
* Doğrulanmamış tablo satırları raporda görünse de **cevaplarda kullanılmaz** (kurallar değişmedi).
* Bu sürümden önce indekslenmiş belgeler için "kalite bilgisi mevcut değil" yazar; tahmin yapılmaz. Bilgi, belge
  bir sonraki işlenişinde oluşur. "Tümünü yeniden tara" değişmemiş belgeleri yeniden işlemez; bu belgelerin kaydı
  ancak **Tamamen yeniden oluştur** ile (veya belge değişince) oluşur.
* **Yayımlanan kütüphane:** klasörden eklenmiş belgelerin kalite kayıtları pakete belgelerle birlikte taşınır.
  STU 0.13.2'den önce yayımlanmış bir pakette bu kayıtlar eski klasör anahtarında kalıyordu ve rapor bu belgeler için
  "kalite bilgisi yok" diyordu; paket Admin'de **yazılabilir** açılınca kayıtlar belgelerine yeniden bağlanır
  (yalnızca eşleşmenin kesin olduğu yerde: aynı göreli yol, aynı başlık ve sayfa sayısı; hiçbir kayıt silinmez).
* Rapora API anahtarı, sunucu adresi, IP veya erişim anahtarı yazılmaz: hata ayrıntılarından bunlar silinir.

**Başarısız işlemleri yeniden dene:** önce kapsamı gösterir, sonra uygular.

| Ne başarısız oldu | Yeniden denemede ne yapılır |
|---|---|
| Bazı sayfalarda VLM (belge kısmen işlendi) | Yalnızca başarısız sayfalar VLM'e gider; başarılı sayfalar önbellekten gelir, değişmeyen parçalar mevcut embedding'ini korur |
| Belge bilgisi (LLM) | Belge yeniden işlenir; VLM sayfaları önbellekten |
| Okuma / ayrıştırma / embedding / indeks yazımı | Belge düzeyinde yeniden işlenir (kapsam raporda "belge düzeyinde" olarak gösterilir) |
| Erişilemeyen belge klasörü | Klasör yeniden taranır |

Her belge tek bir SQLite işleminde (kalite kaydıyla birlikte) yazılır. **Başarısız bir deneme mevcut indeksi
silmez**; daha fazla başarısız sayfayla biten bir deneme de yazılmaz ("sonuç daha iyi değil, mevcut indeks
korundu"). Komut satırı: `quality` ve `retry`.

**VLM'e hangi sayfalar gider:** yalnızca gerçek bir tablo işareti olan sayfalar — satır başında bir tablo
başlığı ("Table 4-12 DC characteristics"; düz metinde geçen "Table 4-2 shows …" sayılmaz), PDF tablo
algılayıcısının bulduğu çizgili tablo veya kelime konumlarından bulunan, en az üç ortak sütunda hizalı satırlar
(çizgisiz tablo; döndürülmüş sayfalar dahil). Değerler ve "min/max/typical" kelimeleriyle dolu düz metin tek
başına yeterli değildir. Bu sayfalar arasında puan (başlık, tablo sözcükleri, değer sayısı) sıralama ve eşik
(`vision.min_page_score`) için kullanılır. Bu kural STU 0.7.0'da geldi; daha önce indekslenmiş belgeler yeniden
işlenmez (mevcut tablolar korunur), yeni/değişen belgelere ve yeniden indekslemeye uygulanır.

### 3.4 Kütüphane klasörü ve tek dosya ekleme

```
<kütüphane>\
├── sources\          tek tek eklenen dosyaların kopyaları (<koleksiyon>\dosya.pdf)
├── index.sqlite      (FTS5 + vektörler + tablolar + parametreler + sayfa geometrisi + belge klasörleri)
└── cache\vlm\        (VLM ve meta veri sonuçları; aynı sayfa ikinci kez ücretlendirilmez)
```

* Varsayılan konum `%USERPROFILE%\STUPlus\library`; **Admin › Ortak kütüphane** sekmesinden değiştirilir.
* **Doküman ekle** (Admin › Ortak kütüphane): koleksiyon adı + dosyalar → `sources\<koleksiyon>` içine kopyalanır ve
  indekslenir. Aynı adlı farklı bir dosya varsa `Ad (2).pdf` olarak kaydedilir.
* Dosya adına standart ve sürümü yazmak etiketlemeyi kesinleştirir (`JESD79-5B_DDR5.pdf`, `PCIe_Base_5.0.pdf`).
  Errata/ECN dosyalarının adında "Errata"/"ECN" geçsin.
* Standart/sürüm kalıpları `techrag/resources/domains.yaml` içindedir (koleksiyon klasörleri, desenler,
  kısaltma sözlüğü, Türkçe→İngilizce terimler). Yeni bir standart ailesi bir YAML bloğu ile eklenir.
* **Taranmış PDF'ler** program içindeki OCR ile okunur: kelimeler ve tablo hücreleri sayfadaki yerleriyle indekse girer, atıflar
  işaretlenir. Okuma ayrı ve düşük öncelikli yardımcı süreçlerde yapılır (en çok dört, işlemcinin yarısı kadar); bu sırada
  program kullanılabilir. Sık yazılı bir sayfa yaklaşık 20 saniye sürer, sayfalar yan yana okunur; okunan sayfa önbelleğe
  yazılır, ikinci kez okunmaz. Yalnızca İngilizce metin tanınır. İstemezseniz: `chunking.ocr: false`.
  Şunlar da taranmış sayılır ve okunur: üzerine lisans satırı ya da sayfa damgası basılmış taramalar ("Provided by IHS…"),
  şeritler halinde kaydedilmiş taramalar, harfleri çizim olarak konmuş sayfalar, yazısı ekranda düzgün ama içi anlamsız
  karakterlerden oluşan sayfalar (yalnızca OCR daha iyi okuyorsa). Başka bir programın OCR'ından geçmiş sayfada o yazı
  kullanılır ve OCR diye işaretlenir; rakamları harflerle karışmışsa ("l2.O") sayfa yeniden okunur.
* **Resim olarak konmuş tablo ve yazılar:** yazılı bir sayfadaki yeterince büyük ve net resmin içindeki yazı da okunur, sayfanın
  metnine "[Read from a picture…]" notuyla eklenir; ona dayanan cevapta bu yazar. Her sayfada yinelenen logolar okunmaz.
* **Excel dosyaları** (`.xlsx`, `.xlsm`): her görünür sayfa bir bölüm olur, dolu alanlar tablo olarak okunur; kaynakta yeri yazar
  ("Pinler!A4:E28"). Değerler Excel'in gösterdiği gibi alınır (yüzde, birimli sayı biçimi, tarih), birleşik hücre kapsadığı her
  satırda sayılır, hücre notları eklenir. Formül hesaplanmaz, Excel'in kaydettiği sonuç okunur. Gizli sayfa, satır ve sütunlar
  alınmaz; dosya başına en çok 20.000 satır. Eski `.xls` biçimi okunmaz.
* Daha önce indekslenmiş belgeler bir sonraki **Yeniden tara**'da kısaca kontrol edilir (sayfalarında bunlardan biri var mı);
  yalnızca gerekenler yeniden işlenir.
* Orijinal PDF'ler değiştirilmez: vurgular yalnızca arayüz katmanında çizilir, PDF'e annotation yazılmaz.

**0.5 ve öncesiyle oluşturulmuş kütüphane:** açılışta indeks şeması 5'e yükseltilir — yalnızca iki yeni tablo
(kalite raporu) eklenir; belgeler, parçalar, embedding'ler, tablolar ve ayarlar değişmez. Salt-okunur açılan eski
kütüphanede rapor "mevcut değil" der.

**Eski sürümle indekslenmiş kütüphane (STU 0.1.x):** açılışta şema yerinde güncellenir; eski sürümün sayfa
düzeyi kontrolle "doğrulanmış" saydığı parametre satırları ve VLM tabloları güvenilmez kabul edilir (cevapta
kullanılmaz). Arayüzde uyarı çıkar. **Admin › Ortak kütüphane → "Konum verisini oluştur (hızlı geçiş)"** (veya
`STUPlus.exe migrate`) kaynak PDF'lerden sayfa geometrisini çıkarır ve önbellekteki VLM tablolarını hücre
düzeyinde yeniden doğrular — **yeniden embedding ve VLM çağrısı yapmaz**. Eski sürüm, doğrulanan VLM tablosunun
orijinal PDF metnini indekse koymuyordu; hücre düzeyinde doğrulanamayan bu tür tablolar için geçiş raporu tam
yeniden indeksleme önerir (`ingest --rebuild`: VLM sonuçları önbellekten gelir, yalnızca embedding yeniden
hesaplanır). Salt-okunur paylaşılan kütüphaneler yerinde güncellenemez: hazırlayan kişi geçişi yapıp yeniden
yayımlamalıdır.

**Paylaşım:** kütüphaneyi hazırlayan kişi **Admin › Ortak kütüphane → Yayımla** ile temiz bir kopya üretir (tek dosya
indeks + kaynaklar + VLM önbelleği). Belge klasörlerinden okunan dosyalar pakete **açıkça kopyalanır**
(`sources\<bucket>\<alt yol>\...`) ve kopyadaki indeks bunları gösterir; böylece paket başka bilgisayarda da
çalışır. Belgelerin kalite kayıtları da yeni yollarına taşınır (pakete girmeyen, işlenememiş klasör dosyalarının
kayıtları pakete alınmaz). Kaynak dosyalar yalnızca okunur. Yeni indeks en son adımda eskisinin yerine geçer: disk dolar
ya da bağlantı koparsa daha önce yayımlanmış indeks olduğu gibi kalır ve hata yazılır. Diğer kullanıcılar bu klasörü (ağ paylaşımı dahil, `\\sunucu\paylaşım\...`)
**salt-okunur** açar: kilit kullanmaz, ağ paylaşımında güvenlidir. Güncellemeyi yeni bir klasöre yayımlayıp
kullanıcıların onu açması önerilir (açıkken üzerine yazmayın).

### 3.5 Kişisel dosyalar

Sol paneldeki **Kişisel** bölümü her kullanıcının kendi dosyaları içindir; ortak kütüphaneye hiçbir şey yazmaz,
ortak kütüphane salt-okunur açılmış olsa da çalışır.

* **Dosya seç…** ile bilgisayarınızdan dosya seçersiniz. Dosyalar **kişisel klasörünüze kopyalanır** (varsayılan
  `%USERPROFILE%\STUPlus\Kisisel`; "değiştir" ile istediğiniz klasörü seçin) ve o klasörün içindeki
  ayrı bir kişisel indekste (`<kişisel klasör>\_indeks`) indekslenir. Doğrudan klasördeki dosyalar **Kişisel**
  bucket'ında, klasöre elle açtığınız alt klasörler kendi kişisel bucket'larında görünür; klasöre elle
  kopyaladığınız veya sildiğiniz dosyalar **Yeniden indeksle** ile işlenir.
* **Yeniden indeksle** (Kaynaklar › Kişisel başlığının yanında): kişisel klasördeki ve bağlı klasörlerdeki **yeni ve
  değişmiş** dosyaları indeksler, değişmeyenleri atlar (kaldırılan dosyalar "dosya yok" olarak işaretlenir). Bir
  dosyanın güncellenmiş sürümünü aynı adla klasörüne koyduysanız (veya bağlı klasörde dosyayı güncellediyseniz) bu düğme
  yeni hâlini indeksler. "Dosya seç…" ile aynı adlı ama farklı içerikli bir dosya seçilirse eskisinin üzerine
  yazılmaz, `Ad (2).pdf` olarak eklenir ve iki sürüm de aranır.
* **İndeksleme durumu** (Ayarlar › Kişisel dosyaların indeksleme durumu): her belge için
  * durum: **İndekslendi**, **Kısmen** (indekslendi ama bazı adımlar, ör. bir tablo sayfası, tamamlanamadı),
    **Beklemede** (yeni dosya ya da indekslendikten sonra değişmiş; "Yeniden indeksle" ile işlenir), **Hata**
    (indekslenemedi; önceki indeksi varsa o kullanılır) veya **Dosya yok** (dosyası klasöründe yok; cevaplarda
    kullanılmaz);
  * indekslendiği tarih; içerik özeti (sayfa, parça, tablo ve doğrulanan parametre sayıları, standart etiketi);
  * **Ayrıntı:** sorunlar (aşama, sayfa, önerilen işlem) ve belgenin bölündüğü **parçalar** (sıra, sayfa, bölüm, yaklaşık
    token sayısı ve metnin başı; yalnızca aramada kullanılan, PDF metniyle eşleşmeyen tablo okumaları işaretli).
  Panel yalnızca okur: klasörler listelenir (boyut ve tarih; hiçbir dosya açılmaz), sonuç indeksle karşılaştırılır.
  İndeksleme sürerken liste kendiliğinden yenilenir.
* Soru sorulunca ortak ve kişisel kütüphane **birlikte** aranır; bir kişisel bucket'ı işaretleyip aramayı yalnızca
  ona sınırlayabilirsiniz. Kaynak, PDF görüntüsü ve kanıt vurgusu kişisel belgelerde de aynı şekilde çalışır.
* Kişisel indeks aynı embedding modelini kullanır. Başka bir klasöre geçmek başka bir kişisel kütüphaneye geçmektir
  (eski klasör ve indeksi olduğu gibi kalır).
* **Kaldırma:** kişisel bir belgenin satırındaki **🗑** düğmesi onu kişisel indeksten kaldırır; kişisel klasördeki
  kopyası **Geri Dönüşüm Kutusu'na** taşınır (geri alınabilir). Bilgisayarınızda seçtiğiniz asıl dosyaya dokunulmaz.
  Klasör bir ağ sürücüsündeyse veya Geri Dönüşüm Kutusu kullanılamıyorsa kopya
  `<kişisel klasör>\_indeks\silinenler` klasörüne taşınır; hiçbir dosya sorulmadan kalıcı olarak silinmez. Kişisel
  klasörün dışındaki bir dosyaya hiç dokunulmaz. İndeksleme sürerken kaldırma beklenir.
* **Klasör ekle…:** bilgisayarınızdaki bir klasörü seçersiniz; klasör **tek bir kişisel bucket** olur (adı klasörün
  adı, 🔗 işaretli, üzerine gelince yolu görünür) ve içindeki bütün desteklenen belgeler (PDF, DOCX, MD, TXT, HTML;
  alt klasörler dahil) **yerinde** indekslenir: hiçbir şey kopyalanmaz, klasöre bir şey yazılmaz. Klasöre sonradan
  eklenen veya değişen dosyalar **Yeniden indeksle** ile işlenir. Aynı adlı iki farklı klasör iki ayrı bucket'tır. Kişisel klasörün
  içindeki veya onu içeren bir klasör seçilemez (zaten taranıyor). Bucket satırındaki **✕** klasörü kişisel
  kaynaklardan çıkarır: belgeleri kişisel indeksten kaldırılır, klasöre ve dosyalara dokunulmaz. Böyle bir
  klasördeki tek bir belgenin **🗑** düğmesi onu yalnızca indeksten çıkarır; dosya yerinde kalır ve sonraki
  taramalarda atlanır.
* **Ortak / Kişisel bölme:** iki listenin arasındaki çizgi sürüklenerek (veya klavyeyle ↑/↓) ayarlanır; çift tık ya
  da Enter ortalar. Ayar bir sonraki açılışta korunur.
* **Daraltma:** **Ortak** ve **Kişisel** başlıklarına tıklayınca o liste daralır (yalnızca başlığı kalır) ve diğer
  liste boşalan yeri alır; tekrar tıklayınca açılır. Durum bir sonraki açılışta korunur.

### 3.6 Admin

Üst çubuktaki **Admin** düğmesi, normal bir sorunun gerektirmediği her şeyin toplandığı pencereyi açar (dört sekme:
Ortak kütüphane, Ayarlar, Değerlendirme, Kullanım günlüğü).

**Admin yetkisi:** Admin'i kimlerin kullanabileceği kurum ayarlarında yazar (bkz. 2.4, "Admin yetkisi olan
kullanıcı adları"). Liste boşsa ya da kurum ayarı yoksa herkes kullanır (STU 0.15.6'ya kadar olduğu gibi); yeni sürümü
dağıtmak kimseyi kilitlemez. Listede olmayan bir kullanıcıda Admin düğmesi **🔒 kilitli** ve tıklanamaz durur; üzerine
gelince "Admin yetkiniz yok. Yetki için yöneticinize başvurun." yazar. **Ayarlar** penceresi (API anahtarı, sohbet
modelleri, tema, bildirim, kişisel dosyalar, düşünme ve aramalar) herkese açık kalır.
* Kullanıcı, uygulamanın çalıştığı **Windows hesabının adıyla** tanınır (Windows'a sorulur; `USERNAME` ortam değişkenine
  bakılmaz). Alan adı ve büyük-küçük harf dikkate alınmaz: `ŞİRKET\ahmet`, `ahmet@sirket.local` ve `Ahmet` aynı
  kişidir. Başka bir bilgisayardaki aynı adlı yerel hesap da aynı kişi sayılır.
* Liste yalnızca kurum ayarları dosyasından (klasöre ulaşılamayan günlerde onun son okunan kopyasından) gelir;
  kullanıcının kendi ayarları, `config.yaml` veya ortam değişkenleri listeyi değiştiremez.
* Kontrol sunucu tarafında da yapılır: listede olmayan bir kullanıcının Admin işlemleri (ortak kütüphane, Admin ›
  Ayarlar'daki ayarlar, kurum ayarlarını kaydetme, değerlendirme, kullanım günlüğü) reddedilir. Ayarlar penceresinden
  yalnızca o pencerenin ayarları değiştirilebilir.
* Bu, ortak ayarların yetkisiz ya da kazayla değiştirilmesini önler. Uygulama kullanıcının kendi bilgisayarında, kendi
  hesabıyla çalıştığı için bunu bilerek aşmaya çalışan birine karşı bir duvar değildir: ortak kütüphaneyi ve kurum
  ayarları dosyasını asıl koruyan, o klasörlere kimin yazabildiğidir (klasör izinlerini buna göre verin).

Sekmeler:

* **Ayarlar:** görsel model (VLM), embedding ve reranker sunucuları; cevaplama (düşünme, araç kullanımı, denetçi,
  düzeltme, doğrulanamayan ifadeler, görsel model açık/kapalı); gelişmiş ayarlar (cevap uzunluğu sınırı ve düşünme için
  ek yer dahil); bağlantı güvenliği. Kendi
  "Kaydet" düğmesi vardır.
* **Ortak kütüphane:** ortak dosyaların nereden geldiği (kütüphane klasörü, eklenen belge klasörleri ve belge
  sayıları, bucket'lar), belge klasörü ekleme, yeniden tarama, kalite raporu, kütüphane açma/yayımlama.
  **Kütüphane klasörü** alanına yazılan veya "…" ile seçilen klasör **Aç** ile uygulanır ve kaydedilir (yeni bir sohbet
  başlar). Uygulanmamış bir değişiklik alanın altında belirtilir; Admin penceresi değişiklik uygulanmadan kapatılırsa
  açılıp açılmayacağı sorulur. "Salt-okunur aç" yalnızca indekslenmiş bir kütüphane (`index.sqlite`) için geçerlidir.
  **Belgeler** bölümünde ortak kütüphanenin belgeleri aranıp **🗑** ile kaldırılabilir: belge yalnızca indeksten
  çıkar, **dosyası silinmez** ve yerinde kalır (belge klasöründe de kütüphanenin kendi klasöründe de), sonraki
  taramalar onu atlar. Kaldırma kütüphaneyi kullanan herkes için geçerlidir; salt-okunur açılmış kütüphanede ve
  indeksleme sürerken yapılamaz. **Kaldırılan belgeler** bölümünden **Geri al** ile belge, klasörü yeniden taranarak
  tekrar indekslenir (embedding'ler yeniden hesaplanır, VLM sonuçları önbellekten gelir). Aynı dosya "Belge ekle"
  ile bilerek yeniden eklenirse kaldırılmışlıktan çıkar. Kaldırma kaydı indeksin içindedir (`excluded` tablosu;
  eski kütüphaneler açılışta yerinde güncellenir, mevcut kayıtlara dokunulmaz).
* **Değerlendirme:** soru setlerini çalıştırma ve raporlar (bkz. 5).
* **Kullanım günlüğü:** her soru, soranın **Windows kullanıcı adı** ve bilgisayar adıyla, sorunun kendisi, sonucu,
  süresi, **toplam token** (modellerin o soru için ürettiği metin, düşünme dahil; cevabın altındaki **Süre** dökümündeki
  "Toplam" ile aynı sayı) ve model çağrısı sayısıyla (sunucu token bildirmiyorsa tahmini olduğu belirtilir) seçilen
  klasörde **kullanıcı başına bir CSV dosyasına** (`<kullanıcı>.csv`; UTF-8, `;` ayraçlı, Excel'de doğrudan açılır)
  eklenir. STU 0.15.5'e kadar yazılmış bir dosya (istem, üretilen ve düşünme token sütunlarıyla) o kullanıcının bir sonraki
  sorusunda bir kez yeni biçime çevrilir: önce aynı klasöre `<kullanıcı>.csv.yedek` kopyası bırakılır, eski satırların
  toplamı yeni ölçüye (üretilen token) çevrilir. Dosya o sırada Excel'de açıksa çevirme sonraki soruya kalır; satır
  dosyanın eski biçiminde eklenir, sütunlar kaymaz. **Cevap metni yazılmaz.** Klasör bir ağ klasörü olabilir: her bilgisayar yalnızca
  kendi kullanıcısının dosyasına ekleme yaptığı için kullanıcılar birbirinin dosyasına yazmaz. Klasöre
  yazılamazsa (ağ kapalı) kayıt yerel ayarlar klasörüne (`usage_local`) yazılır ve Admin'de uyarı görünür.
  Sekmede kullanıcı başına soru sayısı, toplam token ve **soru başına ortalama** özetlenir. Varsayılan klasör `%APPDATA%\STUPlus\usage`;
  günlük kapatılabilir.

---

## 4. Kullanım

### Açılış: sohbet simgesi

* `STUPlus.exe` açılınca önce ekranın sağ alt köşesinde (görev çubuğunun üstünde) küçük bir
  **simge** belirir: kömür grisi bir daire üzerinde bronz devre yolları ve via'lar, "Yapay Zeka Asistanları"
  menüsündeki Sayısal Tasarım Uzmanı (STU) simgesiyle aynı (`techrag/resources/sayisal-tasarim.png`; uygulamanın içinde
  her monitörün ölçeğine küçültülür, internetten bir şey indirilmez, köşeleri saydamdır). Exe'nin simgesi de budur. Simge normal pencerelerin üzerinde kalır ama klavye odağını
  almaz; yazdığınız uygulama odakta kalır. Ayrı bir tarayıcı açılmaz.
* **Sol tık sohbet penceresini açar/gizler:** pencere gizliyse gösterilip öne alınır; görünür ve öndeyse
  gizlenir; simge durumuna küçültülmüş veya başka pencerelerin arkasındaysa gizlenmez, geri yüklenip öne
  getirilir. Çift tık pencereyi açık bırakır (ikinci tık kapatmaz); hızlı ardışık tıklamalar sırayla işlenir,
  ikinci bir pencere açılmaz. Gizlemek uygulamadan çıkmak değildir. Pencere normal bir penceredir:
  boyutlandırılabilir, ekranı kaplayabilir, üstte sabit kalmaz. Simge sohbet penceresinin de üzerinde kalır,
  pencere etkinken ve simgenin köşesini kapladığında (ör. ekranı kapladığında) bile kaybolmaz; simge gönder
  düğmesinin üstüne gelirse soru kutusu ve gönder düğmesi simgenin soluna kayar.
* **Sürükleyerek** simge taşınır (sürükleme sohbeti açmaz); yeri, bulunduğu monitör ve en yakın köşeye uzaklığıyla
  hatırlanır. Çözünürlük, ölçek (DPI) veya görev çubuğu değişince, monitör çıkarılınca simge görünür alana geri
  alınır; her monitörde o monitörün ölçeğinde çizilir.
* **Sağ tık menüsü:** "Sohbeti aç", "Ayarlar", "Uygulamadan çık" (arayüz dili TR/EN).
* Sohbet penceresinin **kapat (✕)** düğmesi de uygulamadan çıkmaz, pencereyi gizler (ilk seferde kısa bir bilgi
  gösterilir). Simgeyle veya ✕ ile gizlerken sohbet geçmişi, seçili bucket, açık PDF sayfası ve panel
  genişlikleri korunur; süren indeksleme arka planda devam eder. Gizliyken arayüz ilerleme sorgulamaz.
* **Tamamen çıkmak** için simgeye sağ tıklayıp "Uygulamadan çık". İndeksleme sürüyorsa onay istenir; o an
  yazılan belge kaydı tamamlanır, sonraki belgeler bir sonraki "Yeniden tara"da işlenir (indeks yarım kalmaz).
* `STUPlus.exe` ikinci kez çalıştırılırsa yeni bir arka uç başlatılmaz; çalışan uygulamanın sohbet penceresi öne
  gelir. Uygulama Windows başlangıcına eklenmez.
* Simgenin yeri ve tek seferlik bilgiler `%APPDATA%\STUPlus\desktop.json` dosyasındadır (silinirse simge
  varsayılan köşeye döner).

### Sohbet penceresi

* **Durdur:** model çalışırken gönder düğmesinin yerinde kırmızı **Durdur** düğmesi ve geçen süre görünür.
  Durdur, modele giden isteği de keser (sunucu o cevap için üretmeyi bırakır); yarım taslak doğrulanmadığı için
  cevap olarak gösterilmez. Sunucu henüz hiçbir şey göndermiyorken de (yoğun sunucuda kuyruk, uzun istemin okunması)
  hemen durur: bağlantı kesilir, sunucunun bir şey göndermesi beklenmez. "Yeni sohbet" de süren cevabı aynı şekilde
  durdurur.
* **Bildirim:** pencere küçültülmüş, gizli veya başka pencerelerin arkasındayken cevap (ya da netleştirme
  sorusu) hazır olunca Windows bildirimi çıkar; tıklayınca sohbet açılır. Küçültülmüş pencerenin görev çubuğu
  düğmesi de yanıp söner. Pencere öndeyken bildirim çıkmaz. Ayarlar'dan kapatılabilir.

* **Sol panel:** üstte **Kaynaklar | Sohbetler** sekmeleri. **Sohbetler** sekmesi kayıtlı sohbetleri yeniden eskiye
  listeler (başlık = ilk soru, tarih, soru sayısı); birine tıklayınca cevaplar, atıflar, doğrulama kutusu ve PDF
  vurgularıyla birlikte açılır, oradan devam edilebilir. Atıf, belgeyi numarasından değil **içeriğinden** bulur: belge yeniden
  indekslense ya da kütüphane değişse de başka bir belgenin sayfası açılmaz; belge artık yoksa bu yazar. Her soru, sonuçlandığında (cevap, netleştirme, hata veya
  durdurma) o sohbete kaydedilir. Sohbetler yalnızca bu bilgisayarda, kullanıcının kendi ayarlar klasöründe
  (`%APPDATA%\STUPlus\chats`) tutulur; ortak kütüphaneye ve kullanım günlüğüne yazılmaz. 🗑 ile tek tek,
  "Tümünü sil" ile hepsi silinir. Üstteki kutu sohbetlerde arar: soruların ve cevapların içinde geçen kelimeler (hepsi birden) bulunur,
  geçtiği yer satırın altında görünür.
* **Kaynaklar sekmesi:** iki bölümdür: **Ortak** (ortak kütüphanenin bucket'ları) ve **Kişisel** (kendi
  dosyalarınız; bkz. 3.5). Belgeler bucket başlıkları altında gruplanır; bucket'lar başlangıçta kapalıdır,
  başlığa tıklayınca açılır, yanında belge sayısı görünür. Üstteki arama kutusu belge ve bucket adına göre
  süzer. Uzun adlar üç noktayla kısalır; üzerine gelince tam ad ve göreli konum görünür. Liste kendi içinde
  kayar. Panel **«** ile tamamen daraltılır, üst çubuktaki **☰** ile yeniden açılır; açık/kapalı durumu ve
  açık bucket'lar bir sonraki açılışta korunur.
* **Kapsam:** bir bucket'ın kutusunu işaretlemek aramayı o bucket'ın belgeleriyle sınırlar; tek tek belge de
  seçilebilir. Seçim panelin üstünde "Kapsam: DDR, 2 belge" gibi gösterilir ("Temizle" ile kaldırılır); panel
  daraltılsa da seçim değişmez (☰ düğmesi kapsam varken renklenir). Bucket içinde de soruda geçen
  standart/sürüm filtresi ve revizyon kuralları uygulanır: DDR5 sorulup seçili bucket'ta DDR5 yoksa cevap
  "seçili kapsamda yok" der ve seçim dışındaki ilgili belgeleri listeler.
* **Sağ panel (Kaynak/PDF):** sohbetle arasındaki dikey ayırıcıyı fareyle sürükleyerek genişletip daraltın
  (klavye: ayırıcıya Tab ile gelip ← / → ile 20 px, Shift ile 80 px, Home/End en geniş/en dar, Enter gizle;
  çift tık varsayılan genişlik). Sohbet en az 380 px, kaynak paneli en az 300 px kalır. **Kaynak paneli**
  düğmesi paneli gizler/gösterir; bir atfa tıklamak paneli otomatik açar. Genişlik ve gizli/açık durumu
  korunur; daha küçük bir ekranda açılırsa pencereye göre sınırlanır. Pencere 980 px'ten darsa paneller
  taşmak yerine kayan çekmeceye dönüşür. PDF sayfası panel genişliğine uyar; vurgu koordinatları sayfaya oranla
  tutulduğu için genişlik ve yakınlaştırma değişse de hizalı kalır.
* **Soru:** Sorunuzu yazın. Soruda geçen standart/sürüm kapsamı belirler ("kapsam: DDR5"). Standart yüklü
  değilse "yüklü değil: DDR5" görünür ve cevap uydurulmaz. Sohbette daha önce adı geçen standart, standart
  belirtmeyen değer sorularında ("Peki tREFI?") korunur ("sohbetten: DDR4").
* **Netleştirici sorular:** cevap, soruda belirtilmeyen bir koşula göre gerçekten değişiyorsa sistem cevap yerine
  en fazla üç kısa soru sorar: kanıt birden çok standart/sürümden geliyorsa sürüm; bir parametrenin doğrulanmış
  tablo satırları hız sınıfına, yoğunluğa veya sıcaklığa göre farklıysa o koşul; elektriksel uyumluluk
  sorularında gerilim seviyeleri, TX/RX rolleri ve sonlandırma. Genel sorular ("DDR arayüzü nedir?") doğrudan
  cevaplanır; soruda, sohbette veya açıkça seçilen belgelerde zaten olan bilgi yeniden sorulmaz (seçili bir
  **bucket** sürüm seçimi sayılmaz). Seçenekler yalnızca kütüphanede bulunanlardan (yüklü standartlar, doğrulanmış
  tablo satırlarındaki koşullar) düğme olarak sunulur; serbest metin de yazılabilir. Kısa cevabınız ("DDR4, 2400
  MT/s") bekleyen soruyla birleştirilir (giriş kutusunun üstünde gösterilir, "Vazgeç" ile iptal edilir); yeni bir
  soru sormak veya "Yeni sohbet" bekleyen soruyu bırakır. "Bilmiyorum" derseniz kesin değer veya uyumluluk kararı
  verilmez; cevap, kaynaklarda yazdığı kadarıyla koşullara bağlı olarak açıklanır ve bu bir notla belirtilir.
  Netleştirme sorusu sabit bir şablondur, teknik iddia içermez; doğrulamayı atlatan bir yol değildir. Seçimle
  çelişen bir cevap (yalnız DDR4 seçiliyken "DDR5") sessizce kullanılmaz: "seçili kapsamda yok" denir.
* **Cevap biçimi:** önce doğrudan cevap, sonra kısa paragraflar. Liste yalnızca adımlar, birbirinden bağımsız
  koşullar, seçenekler veya kontrol listesi için; tablo karşılaştırma veya çok sayıda sayısal değer için
  kullanılır; "tablo halinde", "madde madde" gibi bir biçim isterseniz ona uyulur. Atıflar desteklediği ifadenin
  hemen yanındadır; paragraftaki her ifade ayrı ayrı doğrulanır (paragraf sonundaki tek atıf önceki ifadeleri
  doğrulamaz). Kaynakta yazan bilgi ile mühendislik yorumu ayrı bölümlerde kalır.
* **Cevap akışı:** taslak, "doğrulanmamış" etiketli katlanmış bir alanda ilerleme olarak görünür. Modelin
  düşünmesi, kapsam satırı, araç çağrıları ve aranan belgeler sohbette gösterilmez; **Ayarlar** penceresinin en
  altındaki **Düşünme ve aramalar** bölümünde (STU 0.15.6'ya kadar Admin'in bir sekmesiydi), bu oturumdaki her soru için
  açılır-kapanır bölümlerde durur: **Düşünme** (modelin düşünme metni) ve **Aranan belgeler** (araç çağrıları ve modele
  verilen kaynaklar, atıf yapılanlar işaretli). Doğrulama bitince yalnızca doğrulanmış ifadelerden
  kurulan son cevap gösterilir. Kaynak listesi (atıf düğmeleri) de cevapla birlikte gelir; cevap yazılırken bulunan
  kaynaklar tek tek eklenmez. Cevap gelince sohbet, sonuna değil **cevabın başladığı yere** kaydırılır; kayıtlı bir
  sohbet açıldığında da son cevabın başı gösterilir.
* **Doğrulama kutusu:** cevap durumu, denetçinin tamamlanıp tamamlanmadığı, çıkarılan/işaretlenen ifadeler
  (gerekçesi arayüz dilinde: "'1.25 V' değeri atıf yapılan kaynaklarda bulunamadı", "Bağımsız denetleyici:
  kaynaklar bu ifadeyi desteklemiyor", "Denetleyiciye ulaşılamadı … (teknik sorun; ifade yanlış bulunmadı)") ve
  "İfade ayrıntıları" (her ifadenin durumu; kullanıcı girdisi / hesap içerip içermediği; "atıf düzeltildi").
  Dipnot işaretli değerler "295⁽1⁾" (295, dipnot 1), on üzeri gösterimler "10^-12" olarak yazılır.
* **İlgili şekiller:** cevabın altında, soruyla ya da cevabın dayandığı cümlelerle ilgili en fazla dört şekil düğme olarak
  çıkar; tıklayınca sayfası sağda açılır. Yalnızca şeklin yerini gösterir, içeriği hakkında bir şey söylemez.
* **Word / PDF olarak kaydet:** her cevabın altındaki **Word** ve **PDF** düğmeleri soruyu, cevabı (tablolar ve atıflarla),
  doğrulama sonucunu, uyarıları ve atıf yapılan kaynakları bir dosyaya yazar: belge, revizyon, bölüm, sayfa, dayanılan cümle ve
  sayfanın işaretli parçası (en fazla 10 resim). **Sohbetler** sekmesindeki aynı düğmeler açık sohbetin tamamını kaydeder. Ekrandaki
  işaretler (*(şekilden okundu)*, ⚠, taranmış sayfa) dosyada da durur. Belge artık yüklü değilse sayfa resmi konmaz, metin kalır.
  PDF'e sığmayan geniş tabloda sayfa yatay çevrilir, gerekirse yazı küçülür; hiçbir sütun dışarıda kalmaz.
  Dosya bu bilgisayarda hazırlanır, modele yeniden sorulmaz. Lisanslı standartlardan alıntı içerir: paylaşırken buna dikkat edin.
* **Geri bildirim:** her cevabın altında 👍 (doğru/faydalı, hemen kaydedilir) ve 👎 (yanlış/eksik). 👎 kısa bir
  form açar: doğru değer, birim, parametre, belge, sayfa, not ve "belgeler bu soruyu cevaplamıyor". Kayıtlar
  bu bilgisayarda kullanıcı klasöründe (`%APPDATA%\STUPlus\feedback.json`) tutulur;
  kütüphaneye yazılmaz (salt okunur paylaşılan kütüphanede de çalışır). Kaynak metni, kütüphane yolu, sunucu
  adresi veya anahtar saklanmaz. **Admin › Değerlendirme** sekmesinden aday değerlendirme maddeleri olarak dışa
  aktarılabilir. **Admin › Kullanım günlüğü**'ndeki kutu açılırsa bildirimler ayrıca, kullanıcı ve
  bilgisayar adıyla, günlük klasöründeki `geri-bildirim` klasörüne yazılır ve yönetici onları aynı sekmede okur (varsayılan:
  kapalı). Açıkken bildirim formu bunu kullanıcıya söyler.

* **Kütüphane soruları:** "Hangi belgeler yüklü?", "I²C için hangi belgeler var?", "Kaç belge var?" gibi soruları program kendi
  kaydından cevaplar; arama yapılmaz, model kullanılmaz. Selamlama ve teşekkür de böyledir. Cümlede başka bir şey varsa ("Hangi
  belgede tRFC tanımlı?") soru her zamanki yoldan gider.

### Araçlar: model beklemeden

Üstteki **Araçlar** düğmesi sohbetin yerinde üç sayfa açar; sağdaki sayfa görüntüleyici yerinde kalır ve tıklanan satır orada
işaretli açılır. Üçü de belgelerin kendi tablolarını ve cümlelerini okur; model kullanılmaz, sonuç hemen gelir.

* **Parametre ara:** sembol ya da ad (tRFC, VDD, response time) bütün belgelerin tablolarında ve değer veren cümlelerinde aranır;
  soldan belge seçiliyse yalnızca onlarda. Türkçe ad bir şey bulmazsa İngilizce karşılığıyla aranır ("yenileme süresi" → refresh …)
  ve bu yazılır.
* **Belgeleri karşılaştır:** iki belge (genellikle bir standardın iki revizyonu) için değişen, eklenen ve çıkarılan tablo değerleri;
  değişen (kelime kelime), eklenen ve çıkarılan gereksinimler; eklenen ve çıkarılan başlıklar. Aynı değerin başka yazılışı
  (0,35 µs = 350 ns) değişiklik sayılmaz. Excel'e aktarılır.
* **Gereksinim listesi:** "shall", "shall not", "must", "should" (ve "-malı", "zorunlu", "önerilir") cümleleri maddesi ve
  sayfasıyla; "shall provide:" gibi bir girişin maddeleri onunla kalır. **Uygunluk matrisi (Excel)** düğmesi her gereksinim için
  Uygunluk (seçmeli), Kanıt ve Sorumlu sütunları olan bir tablo yazar.

Sınırı: yalnızca indekslenmiş yazıyı görür. Çizgisiz tablo, okunamayan resim, alışılmadık biçimde yazılmış gereksinim eksik kalabilir;
yeniden düzenlenmiş bir tablonun satırları "eklendi/çıkarıldı" görünebilir. Sonuçları kullanmadan önce sayfadan kontrol edin.

### PDF'de kanıt vurgulama

0. **İçindekiler:** PDF'in sol tarafında açılır-kapanır bir şerittir. Tek düğmeyle açılıp kapanır: açıkken
   başlığındaki **‹** kapatır, kapalıyken sayfanın sol üstündeki **☰ İçindekiler** açar; **Ctrl+B** ve alttaki
   şeritteki **☰** de aynı işi yapar. PDF ile arasındaki çizgi sürüklenerek (veya ←/→) genişliği ayarlanır (sayfa panelin en az %40'ını korur). Bir
   başlığa tıklamak o sayfaya gider. Sol listeden açılan belgede açık, atıftan açılan kaynakta kapalı başlar; açık/kapalı
   durumu ve genişlik bir sonraki açılışta korunur. PDF'in içindekiler bilgisi yoksa şerit görünmez.
1. Cevaptaki **[n]** atfına tıklayın: sağdaki kaynak paneli doğru dokümanı ve sayfayı açar.
2. O ifadeyi destekleyen **cümle**, ya da tablo değerlerinde **değer hücresi + parametre adı + sütun başlığı
   (+ birim, grup başlığı, dipnot)** sayfa üzerinde renkli kutularla işaretlenir. Aynı sayı sayfada birkaç yerde
   geçiyorsa yalnızca satır/sütun ilişkisiyle eşleşen hücre işaretlenir; eşleşme belirsizse hiçbiri. Bir satırda aynı
   değer birkaç sütunda yazıyorsa ifadenin adını verdiği sütun ("DDR4-3200 için", "en az", "en fazla") işaretlenir;
   ifade sütun söylemiyorsa hepsi. İfade satırı adıyla anmıyorsa ve değer birkaç satırda varsa hiçbiri işaretlenmez.
3. Panelin üstünde yalnızca **[n] ve doküman başlığı** durur (bölüm, sayfa, revizyon başlığın üzerine gelince
   görünür); altındaki alanın tamamı sayfa görüntüsüdür. Kontroller sayfanın altında, üzerine binen **yarı saydam bir
   şeritte**dir: **‹ Sayfa ›** sayfa değiştirir, **− / +** yakınlaştırır (vurgu hizası korunur), **Vurgu** kutusu
   vurguyu gizler/gösterir, **◂ n/m ▸** kanıt bölgeleri (başka sayfalardakiler dahil) arasında gezinir (üzerine
   gelince o bölgenin ne olduğu görünür), masaüstünde **Orijinali aç**. İfadenin doğrulama durumu cevabın altındaki
   doğrulama kutusunda ("İfade ayrıntıları") görünür.
4. Konum bulunması ifadenin doğru olduğu anlamına gelmez; eşleşme belirsizse hiçbir yer işaretlenmez.
   Kaynaktaki cümle/satır şöyle seçilir: ifadedeki sayılar (doğrulamanın birim çevrimleriyle: 1250 ps = 1.25 ns,
   1200 mV = 1.2 V — sayfada kaynağın yazdığı değer işaretlenir); sayı yoksa kelimeler, Türkçe cevapta İngilizce
   kaynağa karşı ise ortak **teknik terimler** (RTT, MR1, ODT, tRFC; belgenin kendi standardının adı sayılmaz) ve
   Türkçe harfler (ı, ş, ç, ğ, ö, ü) kelimeyi bölmez. İki farklı cümle ifadeyi eşit taşıyorsa hiçbiri seçilmez.
   Tablo başlık satırında yazan değerler (hız sınıfları: "DDR3-800 | DDR3-1066 | …") başlık hücresinde işaretlenir.
   **Kaynağın kendi cümlesi:** denetçinin onayladığı bir ifadenin yeri böyle bulunamadıysa (ör. Türkçe cümle, İngilizce
   belge, ortak sayı ve terim yok) modele bir kez "kaynakta bunu söyleyen cümleyi aynen kopyala" denir. Cümle yalnızca
   **kaynakta kelimesi kelimesine geçiyorsa**, başka yerde tekrarlanmıyorsa, ifadenin değeriyle çelişmiyorsa ve sayfada
   bulunuyorsa işaretlenir; şeritte "ⓘ Cümleyi model gösterdi" yazar. Uydurulan, çevrilen ya da kısaltılan cümle
   kullanılmaz; o zaman eski neden kalır. Cevabı ve doğrulama kararını değiştirmez. Yalnızca böyle ifadesi olan
   cevaplarda bir kısa model isteği ekler ("Süre" dökümünde "alıntı yeri"); **Admin › Ayarlar › Gelişmiş**'ten kapatılır.
5. Vurgu çıkmadığında nedeni şeritte kısaca yazar (⚠ "Konum eşleştirilemedi", "Konum belirsiz", "Metin katmanı
   yok", "Eski indeks: konum yok"; üzerine gelince açıklaması). "Eşleştirilemedi" ve "belirsiz" açıklaması hangi
   adımın tutmadığını da söyler: kaynakta ifadeyle ortak sayı ya da teknik terim içeren cümle yok; ifadedeki sayılar
   kaynakta yok; iki cümle ya da tablo satırı eşit derecede uygun (hiçbiri seçilmez); seçilen cümle sayfanın metin katmanıyla en fazla
   %62 örtüştü (en az %80 gerekir; en yakın sayfa); cümle sayfada birkaç yerde geçiyor; tablo değeri sayfada yok,
   satır etiketinin yanında değil, üstünde eşleşen sütun başlığı yok, başka bir başlığın altında ya da birkaç hücreye
   uyuyor; parametre satırının hücre konumları indekste yok; sayfanın konum verisi yok. Aynı neden cevabın altındaki
   **İfade ayrıntıları**'nda her atıf için yazar ("[2] Konum eşleştirilemedi — …") ve günlük dosyasına
   (`%APPDATA%\STUPlus\STUPlus.log`) belge ve cevap metni olmadan tek satır düşer
   (`evidence not located: claim 3 cites [1] 'PCIe Base 5.0' p. 12-12: not_located no_support_terms {}`); bu satırlar
   gerçek belgelerde vurgunun en çok hangi nedenle çıkmadığını gösterir (2 MB'ı geçen günlük açılışta
   `STUPlus.log.1` olarak saklanır, yenisi baştan başlar). Neden bilgisi neyin işaretlendiğini
   değiştirmez. Metin katmanı yoksa veya kütüphane eski sürümle indekslenmişse vurgu çıkmaz. Çıkarılan metin sayfanın altında
   ayrıca listelenmez (metin indekste kalır, arama ve doğrulama onu kullanır).
   Sayfa görüntülenemiyorsa (dosya taşınmış/silinmiş) bu yazılır ve alıntılanan metin incelenebilir. PDF olmayan
   kaynaklarda belge bilgisi, "Orijinal dosyayı aç" ve "Kaynak metnini incele" (kanıt işaretli) gösterilir. **Hesap** kaynaklarında sonuç PDF'te aranmaz; girdileri ve her girdinin kaynağı listelenir
   (tıklanınca o girdinin konumu gösterilir). **Kullanıcı girdisi** kaynağı bir doküman değildir.
6. Sayfa göstergesi fiziksel sayfa indeksini ve PDF'in basılı sayfa etiketini ayrı gösterir
   ("Sayfa 23 / 300 (basılı: 21)").

Kaynak kayıtları kalıcı bilgiler taşır: doküman SHA-256'sı, fiziksel sayfa, basılı etiket, eşleşen metin ve
hem ekran (0–1, döndürme/CropBox uygulanmış) hem PDF kullanıcı uzayı koordinatları.

### Komut satırı (aynı exe)

```bat
STUPlus.exe doctor                    :: uç noktalar, modeller, indeks kontrolü
STUPlus.exe models                    :: her uç noktanın sunduğu modeller
STUPlus.exe ingest                    :: artımlı indeksleme (VLM tablo çıkarımı dahil)
STUPlus.exe ingest --rebuild          :: embedding modeli değişince / eski indeksin tam yenilenmesi
STUPlus.exe migrate                   :: eski (STU 0.1.x) indeksi yerinde güncelle (embedding/VLM çağrısı yok)
STUPlus.exe add-folder D:\Teknik_Belgeler --preview   :: bucket'ları ve sayıları göster
STUPlus.exe add-folder D:\Teknik_Belgeler             :: belge klasörünü ekle ve indeksle (yerinde okunur)
STUPlus.exe rescan                    :: kütüphaneyi ve tüm belge klasörlerini yeniden tara
STUPlus.exe purge-missing             :: kaynağı silinmiş belgeleri indeksten kaldır
STUPlus.exe quality [--all]           :: indeksleme kalite raporu (son çalıştırma, sorunlu belgeler)
STUPlus.exe retry                     :: başarısız işlemleri yeniden dene (mümkünse yalnız başarısız sayfalar)
STUPlus.exe inspect dosya.pdf --table-pages   :: parçalama ve VLM'e gidecek sayfalar
STUPlus.exe search "DDR5 tRFC 16Gb"   :: yalnızca arama (kapsam, pasajlar, parametre satırları)
STUPlus.exe ask "PCIe 5.0 LTSSM Polling alt durumları?"
STUPlus.exe publish \\sunucu\paylasim\kutuphane-2026-10
STUPlus.exe eval                     :: değerlendirme (gömülü örnek set; kendi dosyanız: eval sorular.yaml)
```

Kaynak koddan: `pip install -r requirements-desktop.txt` → `python -m techrag.desktop` (pencere) veya
`python -m techrag <komut>`; tarayıcıda geliştirme için `python -m techrag serve` (adres erişim
anahtarıyla, `?token=…` ile yazdırılır; anahtarsız istekler reddedilir).

---

## 5. Doğruluğu ölçme

**Sorular ve cevaplar:** her raporda her soru için bir satır vardır: sonuç (doğru / yanlış / cevap yok /
netleştirme sordu / bulunamadı dedi / hata) ve açınca beklenen değer, belge, sayfa ve kontrol notu ile sistemin
cevabı, atıf yaptığı kaynaklar, doğrulamanın çıkardığı ifadeler (gerekçeleriyle) ve olgu sonuçları yan yana.
"Yalnızca sorunlu olanları göster" ile yanlış ve cevapsızlar süzülür; "Sohbette sor" soruyu sohbette sorar
(kaynaklar, PDF vurgusu ve 👍/👎 ile). Örnek set "Dosyayı indir" ile indirilip düzenlenebilir ve kendi dosya olarak
yüklenebilir.

**Admin › Değerlendirme** sekmesi: bir soru setini mevcut kütüphaneye karşı arka planda çalıştırır
(ilerleme çubuğu, "Durdur"; pencere kullanılabilir kalır). Set seçimi: uygulamayla gelen **örnek set** (30 taslak
soru), **geri bildirimden aday maddeler**, **kütüphanenin kendi tablolarından otomatik sorular**, **uzman soruları** veya **kendi `.yaml`
dosyanız**; "yalnızca erişim" seçeneği model
cevabı üretmeden recall@k/MRR ölçer. Sonuç tablosunda her oran **pay/payda** ile gösterilir ("1/1, %100");
paydası 0 olan oran "ölçülmedi" yazar (0 sayılmaz). Raporlar kullanıcı klasörüne
(`%APPDATA%\STUPlus\eval_reports`) kaydedilir ve pencerede listelenir; kütüphaneye yazılmaz, hata
metinlerinden sunucu adresi ve anahtarlar silinir. Aynı anda bir değerlendirme çalışır; uygulama kapanırken
durur. Aynı pencerede geri bildirim özeti ve **aday maddeleri dışa aktar (.yaml)** bulunur: 👍 verilen cevaptaki
değerler beklenen anahtar kelimeler, 👎 ile girilen doğru değer (parametre verildiyse olgu) olur; maddeler
`status: candidate` olarak çıkar ve bir mühendis belgeye karşı kontrol edip `expert_verified` yapana kadar
benchmark sayılmaz. 👎 verilip doğru değer girilmeyen kayıt madde üretmez.

**Otomatik sorular:** indeksleme sırasında sayfadaki hücresiyle karşılaştırılıp doğrulanmış her tablo değeri, cevabı
bilinen bir sorudur ("DDR5 için tRFC minimum değeri nedir? Koşul: 8Gb." → 295 ns, sayfa 6). Bunları model yazmaz; aynı
kütüphane hep aynı soruları verir. Böylece örnek setteki 30 soru yerine yüzlerce soruyla, bir ayar değişikliğinin
gerçek etkisi rastlantıdan ayrılabilir. Soru sayısını siz seçersiniz (varsayılan 100, belgelere eşit dağıtılır; büyük set
küçüğünü içerir); her soru modelle bir cevap demektir, önce "yalnızca erişim" ile deneyin. Cevabı tek olmayan satırlar
alınmaz: sembolü olmayan, ifade/aralık/belirsiz sayı ya da SI karşılığı olmayan birim içeren (tCK dahil), satırında birden
çok değer olan veya aynı sembole aynı koşulda başka değer verilen satırlar. **Neyi ölçmez:** indekslemenin kaçırdığı
değerleri, kural, karşılaştırma ve tasarım sorularını; bu yüzden uzman sorularının yerini tutmaz ve benchmark sayılmaz
(`status: candidate`). Kişisel kütüphaneden soru üretilmez.

**Uzman soruları:** asıl ölçü, konuyu bilen birinin onayladığı kural ve tasarım sorularıdır. **Taslak üret** ile sohbet
modeli belgelerdeki kural cümlelerinden Türkçe soru taslağı yazar (belgelere dağıtılır, aynı parça iki kez kullanılmaz,
kişisel belgeler kullanılmaz). Taslak şu denetimlerden geçmezse gösterilmez: dayandığı cümle belgede kelimesi kelimesine
geçmeli, beklenen cevaptaki her sayı ve aranacak sözcükler o cümlede olmalı, soru cevabı ele vermemeli. **Taslakları
incele** her soruyu beklenen cevabı, aranacak sözcükleri ve sayfasıyla gösterir; **Sayfayı aç** ile belgeye bakıp düzeltir,
**onaylar** ya da silersiniz. **Yalnızca onayladıklarınız ölçülür** (`status: expert_verified`); taslaklar hiçbir sonuca
girmez. Sorular kullanıcı klasöründe durur (`%APPDATA%\STUPlus\eval_questions.json`); **Dosyayı indir** ile `.yaml` olarak
paylaşılır ve başka bir bilgisayarda "kendi dosyanız" olarak yüklenir. Hedef: konulara dağılmış 30–50 onaylı soru.

**İki çalıştırmayı karşılaştırma:** aynı sekmedeki **Karşılaştırma** kutusunda "Önce" ve "Sonra" raporu seçilir (kendiliğinden
en yeni rapor ile aynı setle ondan önce alınan rapor gelir). Ekran şunları gösterir:

* **Sonuç:** kaç soru iyileşti, kötüleşti, aynı kaldı. Sıralama yanlış < cevap yok < doğru: yanlış cevabın yerini
  "bulunamadı"nın alması iyileşme, tersi kötüleşmedir. **Yeni yanlış cevaplar** ayrıca sayılır; genel oran artsa bile
  bunlara tek tek bakın.
* **Rastlantı mı:** yalnızca birkaç sorunun sonucu değiştiyse bu yazılır (iyileşen ve kötüleşen sorular üzerinde iki
  yönlü işaret testi, %5). Örneğin 5 iyileşme ve 0 kötüleşme henüz belirgin sayılmaz, 6'ya 0 sayılır.
* **Ne değişti:** sürüm, sohbet modeli, cevaplama ve arama ayarları, kütüphanenin içeriği. Bunlar 0.1.5'ten beri
  rapora yazılır (sunucu adresi ve anahtar yazılmaz). Daha eski raporlar da karşılaştırılır, ayar farkları bilinmez.
* **Ölçümler ve sorular:** ölçümler yalnızca **ortak sorular** üzerinden yeniden hesaplanır; beklenen cevabı değişmiş,
  hata vermiş ya da yalnızca bir raporda olan sorular dışarıda kalır ve listelenir. Sonucu değişen her soruda iki
  cevap yan yana durur.

Bir denemeden önce **hiçbir şeyi değiştirmeden iki kez** çalıştırıp karşılaştırın: çıkan fark modelin doğal
oynamasıdır; denemenizin farkı bundan büyük olmalıdır. Her denemede tek bir şeyi değiştirin.

```bat
STUPlus.exe eval --retrieval-only     :: LLM'siz: recall@1/3/5/8, MRR (doğru doküman/sayfa geldi mi?)
STUPlus.exe eval                      :: + cevap metrikleri
STUPlus.exe eval --library --limit 200   :: kütüphanenin kendi tablolarından 200 değer sorusu
```

Soru şeması (örnek set: `techrag/resources/eval/questions.yaml`, exe'nin içinde gömülü; ayrıntı
`techrag/evaluation.py`): doküman, revizyon, fiziksel sayfa ve
**olgular** (parametre, değer, birim, min/typ/max, koşullar); `kind` (value / design / condition / comparison /
unanswerable), `clarify: true` (cevap soruda yazmayan bir koşula bağlıysa netleştirme sorusu doğru davranıştır;
rapor "netleştirme sordu" oranını ayrı verir) ve `note` (belgede neyin kontrol edileceği). `answerable: false` ile cevabı kütüphanede
olmayan sorular eklenir; bunlarda doğru davranış cevap vermemektir. Rapor ayrı ayrı verir:

* cevaplanan soru oranı ve cevap vermeme oranı (gereksiz cevap vermeme dahil),
* cevaplananlarda olgu doğruluğu ve **hatalı cevap oranı** ("100 değil 999" gibi bir ifade, beklenen 100 olsa da
  yanlıştır; aynı parametre için ikinci bir değer de yanlış sayılır),
* cevapsız sorularda doğru şekilde cevap vermeme oranı,
* doğru kaynak, doğru sayfa ve **kanıt konumu** doğruluğu,
* sistemin kendi doğrulama geçiş oranı — ayrı ve açıkça "bağımsız doğruluk değildir" notuyla.

Örnek set **doğrulanmış bir benchmark değildir**: maddeler `status: draft`'tır, değerler
kamuya açık bilgilerdir ama sizin doküman revizyonlarınıza karşı kontrol edilmemiştir; rapor bunu
(`"benchmark": false`) belirtir. Gerçek ölçüm için mühendislerin gerçek sorularından, kendi PDF'lerinize karşı
uzman tarafından kontrol edilmiş (`status: expert_verified`) birkaç yüz soruluk bir set hazırlayın; önce
**recall@k** (ayrıştırma, parçalama, VLM sayfa eşiği `vision.min_page_score`, rerank aday sayısı), sonra
hatalı cevap ve cevap vermeme oranlarını izleyin. Yanlış cevapların kökü çoğunlukla ayrıştırma veya
standart/sürüm etiketlemesindedir: `STUPlus.exe docs` ve `inspect` ile kontrol edin.

**Kodu değiştirenler için:** `pip install -c packaging/constraints.txt -r requirements-dev.txt`, sonra `ruff check .` ve
`python -m pytest -q`. Arayüz testleri (`tests/test_ui*.py`) gerçek bir tarayıcı ister: `requirements-ui.txt`'i kurup bir kez
`python -m playwright install --only-shell chromium` çalıştırın (`-n 4` ile paralel koşar). Tarayıcı yoksa yerelde atlanırlar;
GitHub'daki derlemede ise zorunludurlar.

Testler (`tests/`) sentetik PDF'ler ve sahte bir OpenAI uyumlu sunucuyla çalışır: mekanizmaları (kapsam,
doğrulama, hücre eşleştirme, konum, geçiş) sınar, gerçek bir modelin doğruluğunu **ölçmez**.

## 6. Sorun giderme

| Belirti | Çözüm |
|---|---|
| Pencere açılmıyor | WebView2 Runtime kurulu mu? Günlük: `%APPDATA%\STUPlus\STUPlus.log` |
| Simge görünmüyor / tıklayınca bir şey olmuyor | Uygulama zaten çalışıyor olabilir: `STUPlus.exe`'yi yeniden çalıştırmak sohbeti öne getirir. Simgenin yerini sıfırlamak için uygulamadan çıkıp `%APPDATA%\STUPlus\desktop.json` dosyasını silin. Simge oluşturulamazsa sohbet penceresi doğrudan açılır (günlükte nedeni yazar). |
| Kapat düğmesi uygulamayı kapatmıyor | Bilerek böyle: pencere gizlenir. Çıkış: simgeye sağ tık → "Uygulamadan çık". |
| "no chat/embedding model configured" | Ayarlar → model seçin; `STUPlus.exe doctor` |
| "indexed with embedding model …" | Embedding modeli değişti: Admin › Ortak kütüphane → "Tamamen yeniden oluştur" veya `ingest --rebuild` |
| Araç kullanılmıyor | vLLM'i `--enable-auto-tool-choice --tool-call-parser …` ile başlatın |
| Cevapta `<think>` / düşünme metni | vLLM'de `--reasoning-parser` kullanın veya Ayarlar → Düşünme `off` |
| Cevap çok uzun sürüyor | Cevabın altındaki "Süre: …" dökümüne bakın. Cevap yazma uzunsa: düşünme token'ları ve araç turları (Ayarlar → Düşünme, Gelişmiş → en fazla araç turu); "ilk token" uzunsa sunucu kuyruğu veya uzun istem (vLLM önek önbelleği); doğrulama uzunsa denetçi çağrıları. Beklemek istemezseniz **Durdur**. |
| Bildirim gelmiyor | Ayarlar → bildirim açık mı; Windows odak yardımı / Rahatsız etmeyin kapalı mı; pencere öndeyken bildirim çıkmaz. Günlükte "notification" satırı nedeni yazar. |
| Tablolar/parametreler "doğrulanmadı" | Görsel model tanımlı mı, sayfa taranmış mı (okunamayan sayı doğrulanmaz)? Doküman uyarılarında hangi hücrenin neden eşleşmediği yazar (yanlış sütun, birim, satır koşulu). `inspect --table-pages` |
| "Kaynak sayfası bulundu, kesin konum eşleştirilemedi" | Kaynak metni sayfada tek bir yere eşlenemedi (tekrarlanan metin, metin katmanı farklı). Sayfa yine de doğrudur; ifadenin doğruluğu "Doğrulama" durumundadır. |
| "Eski indeks" uyarısı / vurgu yok | Admin › Ortak kütüphane → "Konum verisini oluştur" veya `STUPlus.exe migrate` |
| "Model cevap yazamadı: uzunluk sınırı…" / "Model boş cevap verdi" / "Cevap yarıda kesildi" | Teknik arıza; bilginin belgelerde olmadığı anlamına **gelmez**. Düşünme de cevabın uzunluk sınırından (`llm.max_tokens`, varsayılan 4096) kullanır; düşünme açıkken sınıra ek yer eklenir (`llm.thinking_tokens`, varsayılan 4096; sunucu bağlam uzunluğunu bildiriyorsa ve yer varsa). Yine dolarsa uygulama kendiliğinden düşünmeden bir kez daha sorar ve bunu cevabın altında yazar. Yine olmazsa soruyu daraltın, düşünmeyi kapatın ya da model sunucusunun günlüğüne bakın. |
| "Modelin düşünmesi uzunluk sınırını doldurdu" notu | Cevap düşünmeden yazıldı; denetimden yine geçti. Karşılaştırma gibi zor sorularda sık oluyorsa Admin › Ayarlar › Gelişmiş › "Düşünme için ek yer" değerini büyütün. |
| "Ortak kütüphaneye şu anda … yazıyor" | Başka bir yönetici indeksliyor. Bitince yeniden deneyin. O bilgisayar kapandıysa bir dakika bekleyin. |
| "Kütüphanenin dizin dosyası bozulmuş" | Admin › Ortak kütüphane › Yedekler'den son kopyaya dönün, sonra **Yeniden tara**. Belgelerin kendisi etkilenmez. |
| "Bu kütüphaneyi daha yeni bir sürüm hazırlamış" | Programın yeni sürümünü kurun. O zamana kadar soru sorabilirsiniz; bazı bilgiler eksik görünebilir. |
| Belge raporda "parolayla korunuyor" ya da "sonu eksik" | Parolasız bir kopyasını koyun; yarım inmiş dosyayı yeniden indirin. |
| Değer yerine `[?]` görünüyor | Taranmış sayfadaki sayı güvenle okunamadı. Atfa tıklayıp sayfaya kendiniz bakın. |
| "Cevap uzunluk sınırında kesildi" notu | Görünen ifadeler doğrulanmıştır ama cevabın sonu eksik olabilir. Soruyu bölün ya da düşünmeyi kapatın. |
| "Soru aramaya hazırlanamadı" notu | Soruyu İngilizceye çevirip arama terimlerini çıkaran adım yanıt vermedi; arama yalnızca yazdığınız kelimelerle yapıldı. "Bulunamadı" cevabı bu yüzden yanlış olabilir: soruyu yeniden sorun. Sık oluyorsa hızlı model (yoksa sohbet modeli) sunucusunu kontrol edin. Değerlendirme bu durumda soruyu "hata" sayar. |
| "Reranker sunucusuna ulaşılamadı" notu | Cevap, kaynaklar yeniden sıralanmadan üretildi; daha uygun bir kaynak gözden kaçmış olabilir. Reranker sunucusunu kontrol edin. Değerlendirme bu durumda soruyu "hata" sayar, ölçmez. |
| İndekslemede "vectors that are not numbers (NaN)" | Embedding sunucusu bozuk vektör döndürdü (çoğunlukla yarım duyarlıkta taşma). Sunucudaki modelin duyarlığını (dtype) değiştirip belgeyi yeniden işleyin; bozuk vektör indekse yazılmaz. |
| "Doğrulama tamamlanamadı" | Denetçi (sohbet modeli) hata verdi veya geçerli karar döndürmedi; sunucuyu/`STUPlus.log`'u kontrol edin. Bu durumda ifadeler bilerek gösterilmez. |
| Belge "kaynak yok" görünüyor | Dosya silinmiş/taşınmış ya da klasör yeniden adlandırılmış. Dosya geri gelirse yeniden taramada otomatik düzelir; gerçekten silindiyse sol paneldeki uyarıdan "İndeksten kaldır". |
| Yeniden tarama "erişilemeyen" diyor | Ağ paylaşımı bağlı mı / klasör yetkisi var mı? Belgeler bu durumda silinmiş sayılmaz. |
| Sürekli netleştirme sorusu | Soruya standart/sürümü ve koşulu (hız sınıfı, yoğunluk, sıcaklık) yazın ya da soldan belge seçin; "tüm değerleri listele" gibi bir istek koşul sorusunu atlar; tamamen kapatmak için `retrieval.clarify_ambiguous: false` |
| Bir belge "kısmen işlendi" / "başarısız" | Admin › Ortak kütüphane › Kalite raporunda aşama, sayfa ve önerilen işlem yazar; "Başarısız işlemleri yeniden dene" mevcut indeksi silmeden yeniden dener. |
| Soru yanlış standarda gidiyor / "yüklü değil" | `STUPlus.exe docs` ile doküman etiketlerini kontrol edin; etiketsiz dokümanlar adı geçen standarda dahil edilmez. Dosya adına standart/sürüm yazın veya `domains.yaml` desenlerini genişletin |
| `SSL: CERTIFICATE_VERIFY_FAILED` | Aşağıdaki "HTTPS sertifika hataları" bölümü |
| Cevap yerine "yeterli boş bellek yok" | Kütüphanenin arama verisi belleğe sığmadı (ör. ~52 bin parça: ~400 MB). Açık programları kapatıp yeniden sorun; sürerse uygulamadan çıkıp yeniden açın. "Teknik ayrıntı"da asıl hata yazar. |
| Cevap yerine "model sunucusuna bağlanılamadı" / "zamanında cevap vermedi" / "isteği reddetti" | Sırasıyla: ağ ve Ayarlar'daki sunucu adresi; sunucunun yoğunluğu; API anahtarı. Bir model sunucusu (sohbet, Hızlı, görsel model, embedding, reranker) bir isteğe **15 dakika** boyunca hiçbir şey göndermezse istek zaman aşımına düşer: kuyrukta bekleme, ilk kelimeden önce istemin okunması ve akan bir cevapta iki parça arasındaki sessizlik bu süreye girer; akış sürdükçe cevabın toplam süresi sınırsızdır. Bağlanma ayrıca en çok 10 sn beklenir (ulaşılamayan sunucu hemen bildirilir); Ayarlar'daki "Test et" / "Modelleri getir" kısa sürede sonuç verir. Süre `config.yaml`'da her sunucu için `timeout` (saniye) ile değiştirilebilir. Embedding ve reranker isteklerinde anlık bir bağlantı kopması (bağlantı reddedildi, yarıda kesildi) 1 ve 2 sn bekleyerek iki kez yeniden denenir; sertifika hataları ve zaman aşımları yeniden denenmez. |

### HTTPS sertifika hataları (`SSL: CERTIFICATE_VERIFY_FAILED`)

Kapalı ağdaki model sunucuları genelde kendinden imzalı ya da şirket içi CA'dan alınmış sertifika kullanır.
Uygulama sırasıyla şunlara güvenir: **Windows sertifika deposu** (BT'nin dağıttığı şirket CA'ları),
genel CA listesi ve **Ayarlar → Bağlantı güvenliği** bölümüne eklenen dosyalar. Ayarlar penceresi hatanın
türünü ayrıca söyler:

| Ayarlar'daki açıklama | Ne yapılmalı |
|---|---|
| Sertifikaya güvenilmiyor | En iyisi: BT şirket kök CA'sını Windows'a yüklesin. Ya da CA dosyasını (.pem/.crt/.cer) TLS bölümüne ekleyin. Kendinden imzalı sunucuda **"Bu sunucuya güven…"**: sertifikanın konusu ve SHA-256 parmak izi gösterilir; sunucu yöneticisinden doğruladıktan sonra **Güven** deyin. |
| Sertifika başka bir ad/IP için verilmiş | API adresinde sertifikadaki adı kullanın (IP yerine `https://vllm.sirket.local:8000/v1`) ya da sunucu sertifikasına IP'yi SAN olarak ekletin. |
| Süresi dolmuş / henüz geçerli değil | Sunucu sertifikasını yenileyin; bilgisayarın saatini kontrol edin. |
| TLS el sıkışması başarısız | Sunucu düz HTTP konuşuyor: adresi `http://` ile yazın. |

Komut satırından aynı teşhis: `STUPlus.exe cert https://vllm.sirket.local:8000/v1` (zinciri, parmak izini
ve mevcut ayarlarla doğrulama sonucunu gösterir); `--trust` ile onaylayıp güvenilenlere ekler.
Son çare (yalnızca test): servis kartındaki **"SSL doğrulamasını kapat"**. Şirket proxy'si TLS'i araya
girerek açıyorsa model sunucuları için **"Sistem proxy ayarlarını kullan"** kapalı kalmalı (varsayılan).

---

## 7. Bilinen sınırlar (gerçek PDF/VLM ile henüz doğrulanmayanlar)

* Hücre eşleştirme metin katmanındaki kelime konumlarına ve sütun başlığı yakınlığına dayanır. Sentetik
  tablolarla (cetvelli, çok seviyeli başlık, birleşik satır etiketi, sayfaya taşan tablo, ayrı sayfada dipnot)
  test edildi; gerçek JEDEC/PCI-SIG tablolarında (dönük sütun başlıkları, iç içe birleşik hücreler, sayfa
  kenarına taşan tablolar) bazı doğru satırlar "doğrulanmadı" kalabilir. Bu bilinçli bir tercihtir: emin
  olunamayan satır onaylanmaz, orijinal PDF metni kanıt olarak kalır.
* OCR, bilgisayarda çizilip bozulmuş (200–300 dpi, gürültülü, 2,5 dereceye kadar eğik) yapay taramalarla ölçüldü; ayarlamada
  kullanılmayan 16 sayfada: MIL-STD biçimindeki düz metinde 448 sayının 443'ü (%99), sık dizilmiş tablolarda 445 sayının 422'si
  (%95) aynen okundu. Kalanı `[?]` oldu, bitişik yazıldı ("2Gb") ya da bir adın parçasıydı ("DDR4-2400" yerine "DDR¢ -2400";
  böyle bir sütunun değeri doğrulanmaz). Yanlış okunmuş bir ölçü değeri çıkmadı; ayarlama sırasında 600 sayıda bir görüldü
  (85 → 35), gerçek belgelerde de görülebilir. Gerçek, kötü taranmış bir standartla denenmedi: soluk baskı, el yazısı, damga ve
  çok küçük yazıda daha çok `[?]` ve yanlış harf beklenir. Çizgileri taramada kaybolmuş bir tablo, tablo olarak değil düz metin
  olarak alınır. Türkçe harfler tanınmaz. Bozuk yazı katmanı, içinde gündelik hiçbir kelime olmayan ya da anlamsız karakterlerden oluşan sayfalarda fark edilir; tek
  tük yanlış harfler fark edilmez.
* Yazma kilidi, bir bilgisayardaki ayrı programlarla ve bir ağ klasörü taklidiyle test edildi; gerçek bir ağ paylaşımında iki
  bilgisayarla denenmedi.
* Yazıyla yazılmış sayılar yalnızca bir birimden önce geldiklerinde sayı sayılır ("iki aygıt", "bir saniye" kelime kalır);
  bunlara yalnızca denetçi bakar.
* Şekil/zamanlama diyagramlarındaki ve yalnızca görüntüde bulunan bilgiler metin katmanında yoksa
  doğrulanamaz; bu tür ifadeler "şekilden okundu" diye ayrı işaretlenir (ayarla kapatılabilir). İşaret, görsel modelin aynı
  sayfada aynı şeyi okuduğunu gösterir; görsel modelin **doğru** okuduğunu göstermez. Gerçek modelle ne sıklıkta yanıldığı
  ölçülmedi. Adı metin olarak basılmamış (yalnızca görüntü içinde) şekiller adıyla bulunamaz.
* Denetçi aynı (veya ayarlanan) LLM'dir; deterministik kontroller sayı/birim/atıf hatalarını yakalar ama
  anlamsal hataların yakalanması denetçi modelinin kalitesine bağlıdır.
* Standart/sürüm etiketleme `domains.yaml` desenleri + LLM meta verisiyle yapılır; olağan dışı dosya adları
  yanlış/eksik etiketlenebilir (`STUPlus.exe docs` ile kontrol edin).
* Errata'nın maddeye bağlanması, errata metninde "Section 4.2.6.3" gibi açık madde numarası varsa yapılır.
* Belge klasörleri yerel diskte ve sentetik ağaçlarla test edildi (iç içe klasör, Türkçe/boşluklu adlar, aynı adlı
  dosyalar, bağlantı döngüsü, okunamayan alt klasör, klasörün geçici olarak kaybolması). Gerçek bir SMB/DFS
  paylaşımı ve Windows junction'ları üzerinde henüz denenmedi. STU 0.2 ile indekslenmiş belgelerde dosya boyutu/tarihi
  kayıtlı olmadığından ilk yeniden taramada her dosyanın SHA-256'sı bir kez hesaplanır (yalnızca disk/ağ okuması,
  API maliyeti yok).
* Sohbet simgesi: CI'da gerçek Windows pencereleriyle (tek monitör, %100 ölçek) doğrulanır — simgenin önce
  açılması, sürüklemenin sohbeti açmaması, tıklamanın açması, öndeyken tıklamanın gizlemesi, gizliyken
  göstermesi, küçültülmüş veya başka pencerenin arkasında kalmış pencereyi öne getirmesi, kapatmanın gizlemesi ve
  sayfanın korunması, ikinci exe'nin devretmesi, menüden tam çıkış. Çoklu monitör, farklı DPI'lar arası sürükleme, monitör çıkarma ve
  görev çubuğu değişikliği kuralları birim testleriyle doğrulandı ama gerçek çoklu monitörlü bir makinede
  denenmedi; WebView2 penceresinin odak/öne getirme davranışı Windows'un odak kurallarına bağlıdır.
* Netleştirici sorular sezgiseldir: sürüm sorusu kanıtın kardeş sürümlerden gelmesine, koşul sorusu doğrulanmış
  tablo satırlarının koşula göre farklı değer vermesine (yalnızca VLM ile çıkarılmış ve doğrulanmış satırlarda
  çalışır; değer yalnızca metinde geçiyorsa sorulmaz), uyumluluk sorusu planlayıcı modelin sınıflandırmasına
  dayanır. Sahte model sunucusuyla test edildi; gerçek Qwen modeliyle ne sıklıkta gereksiz soru sorduğu veya
  gerekli bir soruyu atladığı ölçülmedi. Kısa cevabın bekleyen soruya mı yoksa yeni bir konuya mı ait olduğu
  kurallarla anlaşılır (soru işareti/soru kelimesi, uzunluk, seçenek eşleşmesi).
* Paragraf biçimi cevap sözleşmesiyle istenir; modelin buna ne ölçüde uyduğu gerçek modelle ölçülmedi. Doğrulama
  biçimden bağımsızdır (her cümle ayrı denetlenir).
* Kalite raporu indekslemenin sayımlarıdır; cevapların doğruluğunu ölçmez. Bu sürümden önce indekslenmiş
  belgeler için bilgi yoktur.
* Değerlendirme betiğindeki olgu eşleştirme sezgiseldir (parametre adı, değer+birim, koşul kelimeleri,
  olumsuzlama); şüpheli durumlarda yanlış sayar.
* VLM sayfa filtresinin "hizalı sütun" işareti kelime konumlarına dayanır; sentetik çizgili/çizgisiz/döndürülmüş
  tablolar ve iki sütunlu düz metinle test edildi. Gerçek standartlarda tablo başlığı olmayan, sütunları dar
  aralıklı bir tablo kaçabilir; zamanlama diyagramındaki hizalı etiketler sayfayı aday yapabilir (VLM o sayfada
  tablo bulamaz).
* Başvuru takibi yalnızca İngilizce/Türkçe kalıpları ("Table/Tablo 4-12", "Section/Bölüm 3.2", "clause",
  "§ 4.5") kapsar. Başka bir belgeye yapılan başvuru ("Table 4-12 of JESD79-5") yalnızca belge adı başvurunun hemen
  yanında yazıyorsa izlenir; adı uzakta geçen veya yüklü olmayan belge için kaynak eklenmez. Yüklü olmayan standart,
  cümle soruyla ortak bir terim taşıyorsa söylenir; ortak terim yoksa söylenmeyebilir.
  Sentetik belgelerle test edildi. Yanlış atıf düzeltmesi aynı değeri yazan birden çok kaynak varsa aynı belgedeki, sonra en üst
  sıradaki kaynağı seçer; doğru bağlamda olup olmadığına denetçi karar verir.
* Kaynağın kendi cümlesini modele sorma, sahte model sunucusuyla test edildi; gerçek modelin doğru cümleyi ne sıklıkta
  gösterdiği ölçülmedi. İşaretlenen cümlenin kaynakta aynen geçtiği kesindir, ifadeyi desteklediği modelin görüşüdür.
* Word belgelerinde metin kutuları ve denklemler okunmaz (belgenin uyarılarında yazar); izlenen değişiklikler kabul edilmiş
  hâliyle okunur (silinen metin alınmaz).
* Üst/alt simge ayırt etme yazı boyutuna ve taban çizgisine dayanır; sentetik PDF'lerle test edildi. Dipnot işaretini
  normal boyutta basan veya alt simgeyi aynı boyutta kaydıran belgelerde ayırt edilemez. Taşan parametre adı en
  fazla üç satıra kadar ve hücre içinde sola ya da ortaya hizalıysa bulunur. Bu iyileştirmeler STU 0.7.1'den sonra
  indekslenen belgelere uygulanır (mevcut belgeler için "yeniden oluştur" ile tam yeniden tarama; VLM cevapları
  önbellekten gelir). Daha önce VLM'in metin katmanından "2951" gibi birleşik bir değer kopyaladığı hücreler artık
  doğrulanmaz (sayfada basılı değer o değildir).
* Okuma yardımı yalnızca aramanın bulduğu eşleşmeyen tablolar için eklenir; PDF metninde tablo değerleri birimden
  ayrı ve karışık sırada geliyorsa doğru değer bile "doğrulanamadı" olarak çıkarılabilir. Yeniden puanlama, bu
  durum olduğunda reranker'a bir istek daha gönderir.
* Araçlar iki revizyonlu yapay bir belgeyle ölçüldü (20 sayfa, 235 gereksinim, 392 tablo değeri): gereksinimlerin tamamı, 55 değişen
  değerin tamamı ve gereksinimlerdeki 33 değişikliğin tamamı bulundu, fazladan bir şey çıkmadı. Gerçek standartlarda sayfa düzeni
  daha karışıktır; orada denenmedi.
* Tasarım dilindeki bir soruyu standardın gereksinimine bağlamak modelin bilgisine ve muhakemesine dayanır;
  sahte model sunucusuyla mekanizma test edildi, gerçek modelin bu bağı ne sıklıkta kurduğu ölçülmedi. Denetçi,
  dayandığı gereksinim kaynakta açıkça yazmayan bir sonucu yine "desteklenmiyor" bulabilir (bu durumda gösterilmez).
  Kütüphanede gerçekten cevabı olmayan sorularda hatırlatma bir model turu ekler; cevap yine "bulunamadı" olur.
* Denetçi istek boyutu için token sayısı karakter sayısından tahmin edilir (bilinçli olarak tutucu); sunucu
  `max_model_len` bildirmiyorsa ayardaki bağlam uzunluğu kullanılır.

---

## 8. Proje yapısı

```
techrag/
  desktop.py       exe giriş noktası: tek örnek, süreç içi FastAPI, gizli açılan pywebview sohbet penceresi,
                   gizle/göster, güvenli çıkış; argümanla CLI
  mirror.py        ağdaki salt-okunur kütüphanenin indeksinin yerel kopyası, açılışta güncellik denetimi
  org.py           kurum ayarları: ortak klasördeki kurum-ayarlari.yaml, exe'nin yanındaki işaretçi, yerel kopya
  readers.py       kurum dosyasını hangi geniş grupların okuyabildiği (Windows izin listesi)
  icon.py          uygulamanın simgesi (resources/sayisal-tasarim.png): PNG çözme ve ölçekleme (numpy),
                   derlemede exe'nin .ico'su olarak yazılır
  launcher.py      masaüstü simgesi (Win32 katmanlı pencere, DPI/çoklu monitör, sağ tık menüsü, aç/gizle için
                   "pencere önde mi" denetimi), tek örnek kilidi
  server.py        API: ayarlar, kütüphane (yayımla, geçiş), dokümanlar, sayfa görüntüsü/bilgisi, SSE soru akışı
  engine.py        plan -> kapsam -> arama -> ajan döngüsü -> doğrulama/denetçi/hatalı cümle düzeltmesi -> kanıt konumu
  tools.py         ajan araçları (ortak kapsam) + atıf kayıt defteri + izlenebilir hesap makinesi
  verify.py        çerçeve/teknik ifade ayrımı, deterministik kontrol, katı denetçi ayrıştırma, cevabı yeniden kurma
  plain.py         LaTeX/HTML/kalın yazılmış sayı ve birimleri düz metne çevirme (gösterim ve denetim için)
  evidence.py      ifade -> kaynak cümlesi/hücresi -> sayfa koordinatları
  geometry.py      sayfa kelime konumları, ekran/PDF dönüşümleri, metin ve hücre eşleştirme
  retrieval.py     varlık kapsamı (sessiz genişletme yok), BM25+vektör+RRF+rerank, standart başına kanıt
  crossref.py      bir başvurunun hangi belgeyi gösterdiği ("Table 4-12 of JESD79-5")
  gaps.py          kaynakların gönderdiği ama yüklü olmayan standartlar (cevapta ve kütüphane genelinde)
  backup.py        ortak kütüphanenin dizininin yedekleri ve geri yükleme
  facts.py         belgelerin söylediği, modelsiz: gereksinimler, parametre arama, iki belgenin farkları
  sheets.py        uygunluk matrisi ve farklar için Excel dosyaları
  smalltalk.py     programın kendisinin cevapladığı mesajlar (yüklü belgeler, selamlama)
  hints.py         denetçiye ipuçları: cümle ile kaynak arasında anlamı çeviren kelime farkları
  export.py        cevabı ya da sohbeti kaynaklarıyla Word / PDF dosyası olarak yazma
  liblock.py       ortak kütüphaneye aynı anda tek bilgisayarın yazması
  figures.py       şekillerin adlarından dizini: bir şekli bulma, "Figure 27" başvurusu, ilgili şekiller
  query.py         planlayıcı;  domains.py  koleksiyon/standart varlıkları, TR->EN terimler
  clarify.py       netleştirici sorular (eksik koşul, yalnız indeksten seçenekler, bekleyen soruyla birleştirme)
  ingest/          loaders, pagekind (sayfanın yazısına güvenilir mi), ocr ve ocrpool (taranmış sayfalar, ayrı süreçlerde),
                   excel, cleaning, structure, chunker, metadata (seri/sürüm/revizyon), vlm (hücre doğrulama),
                   sources (belge klasörü tarama, bucket'lar, değişiklik planı),
                   pipeline (artımlı senkronizasyon, tablo bazında birleştirme, eski indeks geçişi, yeniden deneme),
                   quality (kalite raporu kayıtları, gizli bilgi temizliği)
  store.py         SQLite indeks (şema v5 + yerinde geçiş), belge klasörleri, parametre deposu, sayfa geometrisi,
                   yayımlama (klasör belgelerini pakete kopyalar)
  library.py       ortak + kişisel kütüphaneyi tek indeks gibi okuyan görünüm (kimlik kaydırma, birleşik arama)
  usage.py         kullanım günlüğü: kullanıcı başına CSV (soru, sonuç, süre, token; cevap metni yok)
  chats.py         sohbet geçmişi (kullanıcının ayarlar klasöründe, sohbet başına bir JSON + liste)
  trash.py         kişisel belge kaldırma: Geri Dönüşüm Kutusu ya da _indeks\silinenler (kalıcı silme yok)
  evaluation.py    olgu tabanlı değerlendirme şeması, metrikler (pay/payda), raporlar
  evallibrary.py   kütüphanenin doğrulanmış tablo hücrelerinden değer soruları (model kullanmadan)
  evaldrafts.py    modelin yazdığı soru taslakları, denetimleri ve uzman onayı
  evalcompare.py   iki raporun karşılaştırılması; rapora yazılan sürüm, ayar ve kütüphane bilgisi
  feedback.py      cevap geri bildirimi (kullanıcı klasöründe) ve aday değerlendirme maddeleri
  api.py, llm.py, embeddings.py, reranker.py   OpenAI uyumlu istemciler (vLLM)
  units.py         nicelik ayrıştırma ve SI normalizasyonu (bilinmeyen birim / ifade / belirsiz sayı ayrı)
  config.py, settings.py   katmanlı ayarlar, tek ortak API anahtarı (DPAPI ile şifreli)
  web/             çevrimdışı arayüz (TR/EN, bucket paneli, yeniden boyutlanan kaynak paneli, PDF vurgu katmanı)
  resources/       domains.yaml, eval/questions.yaml (örnek soru seti), tessdata (OCR dil verisi); hepsi exe'ye gömülü
packaging/         PyInstaller spec + giriş;  .github/workflows/windows-build.yml
deploy/            vLLM örnek komutları
tests/             sentetik PDF'ler + sahte OpenAI uyumlu sunucu; Playwright ile arayüz testi (Chromium varsa)
```

> Standart dokümanları lisanslı içeriktir; kütüphane klasörü git'e eklenmez.
