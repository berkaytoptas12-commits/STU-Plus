"use strict";
// STU Plus - desktop UI. Offline: no external libraries, no requests except to this app's own /api.

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const TOKEN = new URLSearchParams(location.search).get("token") || "";
const SERVICES = ["llm", "vision", "embedding", "reranker"];
const MASK = "••••••••";

// ------------------------------------------------------------------ i18n
const I18N = {
  tr: {
    newChat: "Yeni sohbet", library: "Kütüphane", settings: "Ayarlar", sources: "Kaynaklar",
    sourcesHint: "Seçim yapmazsanız tüm kaynaklarda aranır. Soruda adı geçen standart (DDR5, PCIe 4.0, ARINC 429 …) aramayı yalnızca o standarda kesin olarak daraltır.",
    addDocs: "Doküman ekle", collection: "Koleksiyon (klasör)", chooseFiles: "Dosya seç…", reindex: "Yeniden indeksle",
    emptyTitle: "Standartlara sorun", emptyText: "Cevaplar yalnızca yüklü dokümanlardan üretilir; her ifade [n] atfıyla kaynağına bağlanır, sayılar ve iddialar cevaptan önce kaynaklara karşı denetlenir.",
    ask: "Sor", tabSource: "Kaynak", viewerEmpty: "Bir [n] atfına veya bir dokümana tıklayın.",
    answering: "Cevaplama", thinking: "Kapsamlı model: düşünme modu",
    thinkingControl: "Kapsamlı model: düşünme kontrolü", tools: "Araç kullanımı (tool calling)", judge: "Bağımsız denetçi (her iddia için ayrı LLM kontrolü)",
    regenerate: "Doğrulanamayan ifadeleri bir kez düzelttir (yalnızca o cümleler yeniden yazılır)", failedClaims: "Doğrulanamayan iddialar", strip: "Kaldır", flag: "İşaretle",
    visionEnabled: "VLM ile tablo çıkarımı ve sayfa görüntüleri", cancel: "Vazgeç", save: "Kaydet", close: "Kapat",
    currentLibrary: "Açık kütüphane", libraryHint: "Kütüphane klasörü: sources/<koleksiyon>/*.pdf + index.sqlite + cache/. Bir kişi indeksler, diğerleri kopyasını veya ağ paylaşımındaki yayımlanmış sürümü salt-okunur açar.",
    libraryFolder: "Kütüphane klasörü", openReadOnly: "Salt-okunur aç (paylaşılan kütüphane)", openLibrary: "Aç",
    publishTo: "Yayımlanacak hedef klasör (ör. ağ paylaşımı)", publish: "Yayımla", rebuild: "Tamamen yeniden oluştur",
    reasoning: "Model düşünmesi", copy: "Kopyala", copied: "Kopyalandı ✓",
    placeholder: "Sorunuzu yazın (Türkçe veya İngilizce)… Enter: gönder, Shift+Enter: yeni satır",
    stPlanning: "Soru çözümleniyor ve kaynaklar aranıyor…", stAnswering: "Cevap yazılıyor…", stVerifying: "İfadeler kaynaklara karşı doğrulanıyor…", stLocating: "Alıntıların yeri sayfada aranıyor…",
    stRegenerating: "{0} ifade doğrulanamadı, düzeltiliyor…", stNoTools: "Sunucu araç çağrısını desteklemiyor; araçsız devam ediliyor.",
    stAnsweringAgain: "Model cevap yazmadan durdu; düşünmeden yeniden soruluyor…", stContextFull: "Araç sonuçları modelin bağlamına sığmadı; ilk kaynaklarla cevaplanıyor…",
    scopeEntity: "kapsam: {0} (soruda geçen standart)", scopeUser: "kapsam: seçili bucket / dokümanlar", scopeDomain: "koleksiyon: {0}", scopeAll: "kapsam: tüm kütüphane",
    thinkingOn: "düşünme açık", searchAs: "arama",
    stop: "Durdur", stopTitle: "Cevabı durdur (modele giden istek de kesilir)", stopping: "Durduruluyor…",
    stoppedNote: "Durduruldu. Taslak doğrulanmadığı için cevap olarak kullanılmaz.", elapsed: "Geçen süre: {0}",
    durSec: "{0} sn", durMin: "{0} dk {1} sn", timingShow: "Süre: {0}", timingTitle: "Sürenin nereye gittiğini göster", timingFast: " · Hızlı",
    tPlan: "Soru çözümleme (planlayıcı)", tSearch: "Arama (anahtar kelime, anlamsal, yeniden sıralama)",
    tFigures: "Şekil sayfaları (görsel model)", tGenerate: "Cevap yazma ({0} model çağrısı)", tGenerateThink: "Cevap yazma ({0} model çağrısı, düşünme açık)",
    tTools: "— bunun {0} araç çağrısı", tVerify: "Doğrulama (bağımsız denetçi)", tRegenerate: "Hatalı ifadeleri düzeltme",
    tLocate: "Kanıt konumu", tTotal: "Toplam", tCalls: "Model çağrıları",
    cStage_plan: "planlayıcı", cStage_answer: "cevap", cStage_judge: "denetçi", cStage_regenerate: "düzeltme", cStage_quote: "alıntı yeri", cStage_figure: "görsel model", cStage_tools: "araçlar", cStage_other: "diğer",
    cLine: "{0}: {1} çağrı, {2} — {3} token{4}{7}{5}{6}", cPrompt: ", istem {0} token", cCached: " (önbellekten: {0})", cTotal: "Toplam: {0} token (düşünme dahil)", cThink: " (düşünme {0})", cSpeed: ", {0} token/sn", cFirst: ", ilk token en geç {0}",
    notifySetting: "Pencere küçültülmüş, gizli veya arkadayken cevap hazır olunca Windows bildirimi göster",
    advToolRounds: "En fazla araç turu (her tur ayrı bir model çağrısı; az tur daha hızlı)",
    vSupported: "✓ Cevaptaki {0} ifadenin tamamı kaynaklarla doğrulandı (sayı/atıf kontrolü ve bağımsız denetçi).",
    vCorrected: "✓ Kalan {0} ifade doğrulandı; doğrulanamayan {1} ifade cevaptan çıkarıldı.",
    vFigure: "◫ {0} ifade yalnızca sayfadaki şekilden okundu (“şekilden okundu” ile işaretli): metinde yazmaz, metinle doğrulanamaz. Atfa tıklayıp şekle kendiniz bakın.",
    vFigureOthers: "Kalan {0} ifade metinle doğrulandı.", figRelated: "İlgili şekiller", figName: "Şekil {0}",
    advFigures: "Yalnızca şekilden okunan ifadeleri işaretleyerek göster (kapalıysa cevaptan çıkarılır)",
    vWarning: "⚠ {0} ifade doğrulanamadı (⚠ ile işaretli) — kesin bilgi değildir, orijinal sayfadan kontrol edin.",
    vNotFound: "Yüklü dokümanlarda bu sorunun cevabı bulunamadı.",
    vUnverified: "⚠ Doğrulama tamamlanamadı; doğrulanamayan ifadeler cevap olarak gösterilmiyor.",
    vNotChecked: "Doğrulama uygulanmadı (Ayarlar'da kapalı): ifadeler kaynaklarla denetlenmedi, doğrulanmış sayılmaz.",
    vNotCheckedJudge: "Bağımsız denetçi kapalı: ifadeler yalnızca sayı/atıf kontrolünden geçti; anlamsal olarak doğrulanmadı.",
    vLibrary: "Bu liste programın kendi kaydından geldi; model kullanılmadı.",
    vClarify: "Netleştirme gerekiyor: cevap, soruda belirtilmeyen bir koşula göre değişiyor. Bu bir “bulunamadı” sonucu değildir; koşulu belirtince cevap kaynaklardan verilir.",
    clarifySend: "Yanıtı gönder", dontKnow: "Bilmiyorum", pendingNote: "Sonraki mesajınız şu soruya yanıt olarak birleştirilecek: “{0}”",
    pendingCancel: "Vazgeç", mergedAs: "soru: “{0}”", carried: "sohbetten: {0}",
    gapsTitle: "Eksik standartlar", gapsHint: "Belgelerin okuyucuyu gönderdiği (“… JESD22-A114'e göre test edilir”) ama kütüphanede olmayan standartlar; en çok belgede geçen önce. Hangi belgeyi eklemenin işe yarayacağını gösterir.",
    gapsNone: "Yüklü olmayan bir standarda gönderme bulunmadı.", gapsLine: "{0} belgede, {1} yerde",
    qualityReport: "İndeksleme kalite raporu", qShowAll: "Sorunsuz belgeleri de göster",
    qualityHint: "Bu rapor indekslemenin ne yaptığını anlatır (işlenen/atlanan belgeler, VLM sayfaları, tablo ve satır doğrulaması). Bir cevap doğruluğu ölçüsü değildir; her oranın paydası yanında yazılıdır.",
    qNone: "Henüz kalite kaydı yok.", qUnavailable: "Bu kütüphanede kalite bilgisi mevcut değil (eski sürümle oluşturulmuş, salt okunur indeks).",
    qLastRun: "Son indeksleme", qRuns: "Önceki çalıştırmalar", qKind_sync: "ekleme/eşitleme", qKind_rescan: "yeniden tarama", qKind_folder: "klasör ekleme",
    qKind_upload: "dosya yükleme", qKind_add: "dosya ekleme", qKind_retry: "yeniden deneme", qKind_ingest: "indeksleme",
    qRun_done: "tamamlandı", qRun_done_with_errors: "hatalarla tamamlandı", qRun_running: "sürüyor", qRun_interrupted: "yarıda kesildi", qRun_failed: "hatayla bitti",
    qDocsLine: "Belgeler: {0} işlendi ({1} yeni, {2} güncellendi) · {3} değişmediği için atlandı · {4} yeniden kullanıldı (taşınmış/kopya) · {5} kısmen işlendi · {6} başarısız · {7} erişilemedi · {8} kaynağı yok",
    qVlmOff: "Görsel model (VLM) bu çalıştırmada kapalıydı: tablolar yalnızca PDF metin katmanından okundu, hücre hücre tablo doğrulaması yapılmadı.",
    qVlmLine: "VLM: {0} belgede {1} sayfa incelendi ({2} önbellekten) — {3} sayfada tablo bulundu, {4} sayfa incelendi ama tablo yok, {5} sayfada VLM başarısız. {6} sayfada tablo işareti (tablo başlığı, PDF tablosu veya hizalı sütunlar) bulunmadı ya da puanı eşiğin altında kaldı (incelenmedi), {7} sayfa sayfa sınırı yüzünden incelenmedi.",
    qTablesLine: "Tablolar: {0} çıkarıldı · {1} PDF metniyle hücre hücre eşleşti · {2} eşleşmedi (orijinal PDF metni kanıt, VLM sürümü yalnızca aramada).",
    qRowsLine: "Parametre satırları: {0}/{1} doğrulandı{2} — payda: VLM'in çıkardığı satırlar. Doğrulanmamış {3} satır cevaplarda kullanılmaz.",
    qStages: "Aşama hataları: okuma {0} · ayrıştırma {1} · embedding {2} · indeks yazımı {3} · diğer {4}", qEmb: "Embedding: {0} parça gönderildi, {1} değişmemiş parça mevcut vektörünü korudu.",
    qUnreachableFolders: "Erişilemeyen klasörler: {0}",
    qRetryTitle: "Başarısız işlemleri yeniden dene", qRetryNone: "Yeniden denenecek başarısız işlem yok.",
    qRetryScope: "{0} belge yeniden denenecek: {1} belgede yalnızca başarısız VLM sayfaları ({2} sayfa; başarılı sayfalar önbellekten, değişmeyen parçalar mevcut vektörüyle), {3} belge belge düzeyinde yeniden işlenecek.",
    qRetryFolders: "{0} erişilemeyen klasör yeniden taranacak.", qRetryKeep: "Başarısız bir deneme mevcut indeksi silmez; daha kötü sonuç veren deneme yazılmaz.",
    qRetryRunning: "Yeniden deneniyor", qRetryDone: "Yeniden deneme: {0}",
    qRes_ok: "tamamlandı", qRes_partial: "hâlâ kısmi", qRes_failed: "yine başarısız (mevcut indeks korundu)", qRes_kept_existing: "sonuç daha iyi değil, mevcut indeks korundu", qRes_file_missing: "kaynak dosya yok",
    qSt_ok: "sorunsuz", qSt_partial: "kısmen işlendi", qSt_failed: "başarısız", qSt_none: "kalite bilgisi yok",
    qNoRecord: "Kalite bilgisi mevcut değil: bu belge rapor özelliğinden önce indekslendi. Tahmin yapılmaz; yeniden taramada belge değişmişse veya yeniden işlenirse bilgi oluşur.",
    qProcessed: "son işlem: {0}", qNeeds: "yeniden işleme gerekli", qKept: "Önceki indeks korunuyor ve cevaplarda kullanılıyor (son başarılı işlem: {0}).", qNotIndexed: "Bu belge hiç indekslenemedi; cevaplarda kullanılmıyor.",
    qMissingFile: "Kaynak dosya bulunamadı: belge cevaplardan çıkarıldı (indeks korunuyor).",
    qVlmDoc: "VLM: {0} sayfa incelendi — {1} tablolu, {2} tablosuz, {3} başarısız; {4} sayfa filtre altında, {5} sayfa sınır dışı.",
    qVlmDocOff: "VLM kapalıydı: tablolar yalnızca PDF metninden.", qVlmDocNotPdf: "PDF değil: VLM tablo çıkarımı uygulanmaz.",
    qTablesDoc: "Tablolar: {0} ({1} eşleşti) · satırlar {2}/{3} doğrulandı.", qRetried: "Son yeniden deneme: {0}.",
    qGoto: "Sayfaya git", qAction: "Önerilen:",
    qi_vlm_failed: "Sayfa {page}: VLM tablo çıkarımı başarısız ({detail}).", qa_vlm_failed: "Görsel model sunucusunu kontrol edip yeniden deneyin.", qa_vlm_cut: "vision.max_tokens değerini artırıp yeniden deneyin.",
    qi_metadata_failed: "Belge bilgisi (standart/revizyon) modelle okunamadı; dosya adı ve ön sayfalardan çıkarıldı ({detail}).", qa_metadata_failed: "Model sunucusu erişilebilir olduğunda yeniden deneyin.",
    qi_no_text: "Metin çıkarılamadı (taranmış PDF olabilir).", qa_no_text: "Sayfalar resimse ve yazı okunamadıysa belgenin daha iyi bir kopyasını ekleyin. Bu belge aranmaz.",
    qi_ocr_pages: "{count} taranmış sayfa resimden okundu (OCR; toplam {total} sayfa).", qa_ocr_pages: "Bu sayfalara dayanan cevaplarda değerleri sayfa görüntüsünden kontrol edin; [?] okunamayan sayıdır.",
    qi_ocr_doubtful: "Taranmış sayfalarda {count} sayı güvenle okunamadı, yerlerinde [?] yazıyor (sayfa {pages}).", qa_ocr_doubtful: "Bu sayılar aranmaz ve hiçbir cevabı doğrulamaz; gerekirse sayfaya bakın.",
    qi_ocr_foreign: "{count} taranmış sayfanın yazısını başka bir program okumuş (sayfa {pages}); o yazı kullanıldı.", qa_ocr_foreign: "Bir rakam yanlış olabilir; bu sayfalara dayanan değerleri sayfadan kontrol edin.",
    qi_ocr_pictures: "{count} sayfadaki resmin içindeki yazı ya da tablo OCR ile okundu (sayfa {pages}).", qa_ocr_pictures: "Bunlara dayanan cevaplarda bu yazar; değerleri sayfadan kontrol edin.",
    qi_garbled: "{count} sayfanın içindeki yazı okunamıyor, anlamsız harflerden oluşuyor (sayfa {pages}).", qa_garbled: "Belgeyi yeniden PDF'e aktarın ya da OCR'ı açıp yeniden tarayın. Bu sayfalar aranmaz.",
    qi_cut_off: "Dosyanın sonu eksik: yarım inmiş ya da yarım kopyalanmış olabilir.", qa_cut_off: "Dosyayı yeniden indirin ya da kopyalayın, sonra yeniden tarayın.",
    qi_pages_unread: "{count} sayfada yazı bulunamadı (resim): {pages}.", qa_pages_unread: "Bu sayfalarda bilgi varsa aranmaz; sayfaya bakın.",
    qi_vlm_disabled: "VLM kapalıydı: tablolar yalnızca PDF metninden okundu.", qa_vlm_disabled: "Tablo doğrulaması için Ayarlar'dan görsel modeli etkinleştirip yeniden tarayın.",
    qi_vlm_over_limit: "{count} tablo adayı sayfa, belge başına sayfa sınırı nedeniyle incelenmedi.", qa_vlm_over_limit: "vision.max_pages_per_doc değerini artırıp yeniden tarayın.",
    qi_table_not_grounded: "Sayfa {page}, {table}: tablo PDF metniyle hücre hücre eşleştirilemedi ({status}); orijinal PDF metni kanıt olarak kullanılıyor, VLM sürümü yalnızca aramada.", qa_table_not_grounded: "Sayfayı kontrol edin.",
    qi_rows_unverified: "Sayfa {page}, {table}: {count}/{total} parametre satırı doğrulanamadı; bu satırlar cevaplarda kullanılmaz.", qa_rows_unverified: "Sayfayı kontrol edin.",
    qi_table_match_uncertain: "Sayfa {page}, {table}: VLM tablosu PDF'teki tabloyla güvenle eşleştirilemedi; orijinali korundu.", qa_table_match_uncertain: "",
    qi_read_failed: "Dosya okunamadı ({detail}).", qa_read_failed: "Dosyanın açık/kilitli olmadığını ve erişim izni olduğunu kontrol edip yeniden deneyin.",
    qi_password: "Dosya parolayla korunuyor, açılamadı.", qa_password: "Parolasız bir kopyasını kaydedip klasöre koyun, sonra yeniden tarayın.",
    qi_parse_failed: "Dosya ayrıştırılamadı ({detail}).", qa_parse_failed: "Dosyanın bozuk olmadığını kontrol edin (yeniden kaydedin/indirin) ve yeniden deneyin.",
    qi_embedding_failed: "Embedding servisi hata verdi ({detail}).", qa_embedding_failed: "Embedding sunucusunu kontrol edip yeniden deneyin.",
    qi_index_write_failed: "İndekse yazılamadı ({detail}).", qa_index_write_failed: "Disk alanını ve yazma iznini kontrol edip yeniden deneyin.",
    qi_other_failed: "İşlenemedi ({detail}).", qa_other_failed: "Yeniden deneyin; sorun sürerse günlüğe bakın.",
    qStage_read: "okuma", qStage_parse: "ayrıştırma", qStage_embedding: "embedding", qStage_index_write: "indeks yazımı", qStage_other: "diğer", qStage_vlm: "VLM", qStage_metadata: "belge bilgisi",
    qOpenReport: "Kalite raporu",
    vRegenerated: "Doğrulanamayan ifadeler bir kez düzeltildi; diğer cümlelere dokunulmadı.",
    judgeDone: "bağımsız denetçi tamamlandı", judgeFailed: "bağımsız denetçi tamamlanamadı", judgeOff: "bağımsız denetçi kapalı", judgeNone: "denetçi gerekmedi",
    judgeRetried: "{0} ifade için denetçi tekrar denendi ve tamamlandı",
    judgeCut: "Denetçinin cevabı {0} token sınırında kesildi.",
    judgeCutThinking: "Denetçi {0} token sınırının {1} token'ını düşünmeye harcadı ve cevabı kesildi: model sunucusu düşünmeyi kapatmadı (Admin › Ayarlar › Cevaplama › Düşünme kontrolü).",
    rc_invalid_citation: "Var olmayan kaynağa atıf: {sources}.",
    rc_no_citation: "Atıf yok: teknik bir ifade dayandığı kaynağı göstermeli.",
    rc_no_citation_inf: "Atıf yok: bir mühendislik yorumu, öncüllerinin geldiği kaynakları göstermeli.",
    rc_unverified_source: "Yalnızca doğrulanmamış bir çıkarıma ({sources}) dayanıyor; kanıt olarak kullanılamaz.",
    rc_calc_input_unsourced: "Hesaplama [{source}], hiçbir kaynakta bulunmayan girdi kullanıyor: {values}.",
    rc_calc_no_input: "Hesaplama [{source}] kaynaktan alınmış bir girdi içermiyor.",
    rc_value_unverified_extraction: "'{value}' değeri yalnızca doğrulanmamış bir çıkarımda geçiyor.",
    rc_value_image_only: "'{value}' değeri yalnızca sayfa görüntüsünün okunmasında geçiyor, PDF'in metin katmanında yok.",
    rc_value_not_found: "'{value}' değeri atıf yapılan kaynaklarda bulunamadı.",
    rc_value_elsewhere: "'{value}' değeri atıf yapılan kaynaklarda yok; {elsewhere} kaynağında geçiyor (yanlış atıf).",
    rc_number_unverified_extraction: "'{value}' sayısı yalnızca doğrulanmamış bir çıkarımda geçiyor.",
    rc_number_not_found: "'{value}' sayısı atıf yapılan kaynaklarda bulunamadı.",
    rc_user_value_as_documented: "Soruda kullanıcının verdiği bir değer, belgede yazıyormuş gibi sunulmuş; kullanıcı girdisi / varsayım olduğu belirtilmeli.",
    rc_judge_unsupported: "Bağımsız denetleyici: atıf yapılan kaynaklar bu ifadeyi desteklemiyor.",
    rc_value_other_parameter: "'{value}' değeri kaynakta {found} için verilmiş, {symbol} için değil", rc_value_other_column: "'{value}' değeri kaynakta bu sütunda ({column}) değil, {found} sütununda yazıyor.",
    rc_read_from_figure: "Metinde yazmıyor; sayfadaki şekilden okundu.",
    rc_judge_partial: "Bağımsız denetleyici: kaynaklar ifadeyi yalnızca kısmen destekliyor.",
    rc_judge_no_verdict: "Denetleyici bu ifade için geçerli bir karar döndürmedi (teknik sorun; ifade yanlış bulunmadı, doğrulanamadı).",
    rc_judge_error: "Denetleyiciye ulaşılamadı ya da yanıtı tamamlanmadı (teknik sorun; ifade yanlış bulunmadı, doğrulanamadı).",
    rc_judge_cut_off: "Denetleyicinin cevabı {tokens} token sınırında kesildi (teknik sorun; ifade yanlış bulunmadı, doğrulanamadı).",
    rc_judge_cut_off_thinking: "Denetleyici {tokens} token sınırının {thinking} token'ını düşünmeye harcadı ve cevabı kesildi; model sunucusu düşünmeyi kapatmadı (teknik sorun; ifade yanlış bulunmadı, doğrulanamadı).",
    refTable: "başvurulan Tablo {0}", refSection: "başvurulan Bölüm {0}",
    stSearchingMore: "Doğrudan bulunamadı — standardın ilgili gereksinimi aranıyor…",
    rcDetail: "gerekçe: {0}", rcTechnical: "teknik ayrıntı: {0}",
    citeFixed: "atıf düzeltildi: {0} eklendi ({1} bu kaynakta geçiyor)", vCiteFixed: "{0} ifadede atıf düzeltildi",
    evaluation: "Değerlendirme", advanced: "Gelişmiş", general: "Genel", admSettings: "Ayarlar",
    adminSettingsHint: "Cevaplama, gelişmiş ayarlar, bağlantı güvenliği, görsel model, embedding ve reranker: Admin › Ayarlar.",
    adminSettingsIntro: "Admin ayarları: görsel model, embedding ve reranker sunucuları, cevaplama, gelişmiş ayarlar ve bağlantı güvenliği. Ortak API anahtarı ve sohbet modeli Ayarlar penceresindedir.",
    advMaxTokens: "Cevap uzunluğu sınırı (token)", advThinkTokens: "Düşünme için ek yer (token; düşünme açıkken sınıra eklenir)",
    admBackups: "Yedekler", admBackupsHint: "Kütüphane değiştirilmeden önce dizinin günde en çok bir kopyası alınır, son iki kopya saklanır. Dizin bozulursa buradan geri dönülür; belgelerin kendisi etkilenmez.",
    admBackupsNone: "Henüz yedek yok. İlk yedek bir sonraki taramada alınır.", backupNow: "Şimdi yedekle", backupMaking: "Kopyalanıyor…", backupMade: "Yedek alındı.",
    backupNotMade: "Yedek alınmadı: kütüphane boş ya da diskte yeterli yer yok.", backupLine: "{0} belge · {1} MB", backupRestoreTitle: "Yedeğe dön",
    backupRestoreText: "Kütüphane {0} tarihli hâline döner. O tarihten sonra eklenen belgeler bir sonraki “Yeniden tara” ile yeniden işlenir. Şimdiki dizin silinmez, başka adla saklanır.",
    backupRestoring: "Yedek geri yükleniyor…", backupRestored: "Yedeğe dönüldü. Önceki dizin {0} adıyla duruyor. Şimdi “Yeniden tara” deyin.",
    err_index_damaged: "Kütüphanenin dizin dosyası bozulmuş, okunamıyor.", damagedAdmin: "Admin › Ortak kütüphane › Yedekler bölümünden geri yükleyin.", damagedUser: "Yöneticinize haber verin; belgeleriniz ve sohbetleriniz etkilenmez.",
    newerLibrary: "Bu kütüphaneyi daha yeni bir sürüm ({0}) hazırlamış; sizdeki {1}. Yeni sürümü yöneticinizden alın.",
    libraryNewer: "Bu kütüphaneyi değiştirmek için en az {0} sürümü gerekir; sizdeki {1}. Soru sorabilirsiniz, ama indekslemek için programı güncelleyin.",
    libraryBusy: "Ortak kütüphaneye şu anda {0} ({1}) yazıyor; başlangıç: {2}. İki kişi aynı anda yazarsa indeks bozulabilir. Onun işi bitince yeniden deneyin.",
    rebuildNote: "“Tamamen yeniden oluştur” işaretli: değişmemiş olanlar da dahil bütün belgeler ({0}) baştan işlenir. Bu uzun sürebilir.",
    advContext: "Model bağlam uzunluğu (token)", ctxInfo: "sunucunun bildirdiği: {0} · kullanılan: {1}",
    ctxUnknown: "sunucu bağlam uzunluğunu bildirmiyor; bu değer kullanılır",
    advJudgeBatch: "Denetleyici: bir istekte en fazla ifade", advRepair: "Yanlış atıfı düzelt (değer, verilen başka bir kaynakta geçiyorsa)",
    advQuotes: "Yeri bulunamayan alıntı için kaynağın kendi cümlesini modele sor (yalnızca kaynakta aynen geçiyorsa işaretlenir)",
    advSearchMore: "\"Bulunamadı\" demeden önce modele ilgili gereksinimi bir kez daha arat",
    advRefs: "İzlenecek tablo / bölüm başvurusu (0 = kapalı)", advPageScore: "VLM tablo sayfası eşiği", advMaxPages: "Belge başına en fazla VLM sayfası",
    advTopK: "Modele verilen pasaj sayısı (top k)", advRerankCand: "Rerank'e giden aday sayısı",
    advBm25K: "Anahtar kelime araması aday sayısı (BM25 top k)", advDenseK: "Vektör araması aday sayısı (dense top k)",
    advTopKHint: "Top k: her soruda modele verilen en fazla pasaj (varsayılan 8, 1–30). Pasajlar bağlam bütçesine (bağlam uzunluğunun %60'ı) sığdığı kadar verilir; bütçe dolunca kalanlar eklenmez. Aday sayıları (varsayılan BM25 50, vektör 50, rerank 40) aramanın ne kadar geniş bakacağını belirler: büyütmek aramayı ve rerank'i yavaşlatır. Rerank aday sayısı top k'den küçük olamaz.",
    topKCandErr: "Rerank'e giden aday sayısı ({0}), modele verilen pasaj sayısından (top k = {1}) küçük olamaz.",
    judgeOffHint: "Denetçi kapalı: ifadeler yalnızca sayı/birim ve atıf kontrolünden geçer, anlamsal olarak denetlenmez. Cevaplar daha hızlı gelir ama kaynakla desteklenmeyen bir ifade yakalanmayabilir; cevabın doğrulama kutusunda bu belirtilir.",
    advHint: "Bağlam uzunluğu sunucunun bildirdiğinden büyük girilirse sunucunun değeri kullanılır. VLM eşiği veya sayfa sınırı değişirse belgeler bir sonraki taramada yeniden işlenir (daha önce okunan sayfalar önbellekten gelir).",
    fbUp: "Doğru / faydalı", fbDown: "Yanlış veya eksik — düzeltme ekle", fbSaved: "geri bildirim kaydedildi", fbSent: "kaydedildi, yöneticinize de iletildi",
    fbTitle: "Cevap hakkında geri bildirim",
    fbHint: "Doğru değeri ve nerede yazdığını biliyorsanız ekleyin; bilmiyorsanız boş bırakabilirsiniz. Kütüphaneye bir şey yazılmaz; düzeltmeler bir mühendis belgeye karşı kontrol edene kadar doğrulanmış sayılmaz.",
    fbLocal: "Kayıt yalnızca bu bilgisayarda, kullanıcı klasörünüzde tutulur.",
    fbValue: "Doğru değer", fbUnit: "Birim", fbParameter: "Parametre", fbDocument: "Belge (ad veya numara)", fbPage: "Sayfa (PDF sayfa no.)",
    fbNote: "Not", fbUnanswerable: "Kütüphanedeki belgeler bu soruyu cevaplamıyor (cevap vermemeliydi)", fbSend: "Gönder",
    fbHeading: "Cevap geri bildirimleri", fbSummary: "{0} kayıt: {1} 👍, {2} 👎 ({3} tanesinde doğru değer var) — {4} aday değerlendirme maddesi",
    fbExport: "Aday maddeleri dışa aktar (.yaml)", fbList: "Son kayıtlar", fbNone: "Henüz geri bildirim yok.", fbDelete: "Sil",
    evalHint: "Soru setini mevcut kütüphaneye karşı arka planda çalıştırır; pencere kullanılabilir kalır. Örnek set ve geri bildirimden çıkan maddeler bir uzman doğrulamadıkça benchmark değildir; sonuçlar göstergedir. Her oran pay/payda ile gösterilir; paydası 0 olan oran ölçülmemiştir.",
    evalSetBundled: "Örnek soru seti ({0} soru, taslak)", evalSetFeedback: "Geri bildirimden aday maddeler ({0})", evalSetLibrary: "Kütüphanenin kendi tablolarından otomatik sorular ({0} soru çıkarılabiliyor)",
    evalLibraryLimit: "Kaç soru", evalLibraryHint: "Cevabı, dizinleme sırasında sayfadaki hücreyle karşılaştırılmış tablo değerlerinden değer soruları üretir; model kullanılmaz ve aynı kütüphane hep aynı soruları verir. Bir ayarı değiştirmeden önce ve sonra çalıştırıp karşılaştırmak içindir. Yalnızca değer sorularını ölçer: dizinlemenin kaçırdığı değerleri, kural ve tasarım sorularını ölçmez; uzman sorularının yerini tutmaz.", evalSetCustom: "Kendi soru dosyam (.yaml)",
    evalRetrievalOnly: "Yalnızca erişim (model cevabı üretmeden recall@k / MRR)", evalRun: "Çalıştır", evalStop: "Durdur",
    evalRunning: "{0}/{1} soru", evalDone: "Tamamlandı — rapor kaydedildi", evalCancelled: "Durduruldu (rapor kaydedilmedi)",
    evalFailed: "Başarısız: {0}", evalNoFile: "Bir .yaml dosyası seçin.", evalHistory: "Önceki raporlar", evalNoReports: "Kayıtlı rapor yok.",
    evalSetExpert: "Uzman soruları ({0} onaylı, {1} taslak bekliyor)", exCount: "Yeni taslak sayısı", exMake: "Taslak üret", exReview: "Taslakları incele", exOpen: "Sayfayı aç",
    exHint: "Model belgelerdeki kurallardan soru taslağı yazar; siz sayfasına bakıp onaylar, düzeltir ya da silersiniz. Yalnızca onayladıklarınız ölçülür. Kişisel belgeler kullanılmaz.",
    exQuestion: "Soru", exKeywords: "Doğru cevapta geçmesi gerekenler (; ile ayırın, | ile seçenek: 32 | otuz iki)", exNote: "Beklenen cevap", exPage: "Sayfa",
    exApprove: "Doğru, onayla", exSave: "Kaydet", exReject: "Sil", exApproved: "✓ onaylı", exDraft: "taslak", exNone: "Henüz soru yok. “Taslak üret” ile başlayın.",
    exportWord: "Cevabı kaynaklarıyla Word dosyası olarak kaydet", exportPdf: "Cevabı kaynaklarıyla PDF olarak kaydet", exportChat: "Kaydet:",
    exportRunning: "Dosya hazırlanıyor…", exportDone: "Dosya hazır.", exportEmpty: "Bu sohbette kaydedilecek cevap yok.",
    toolsBtn: "Araçlar", questionBox: "Sorunuz", toolsTitle: "Araçlar: parametre arama, belge karşılaştırma, gereksinim listesi (model beklemeden)", toolsClose: "Sohbete dön",
    toolLookup: "Parametre ara", toolCompare: "Belgeleri karşılaştır", toolReq: "Gereksinim listesi", toolFind: "Ara", toolLookupPh: "Sembol ya da İngilizce adı: tRFC, VDD, response time…",
    toolLookupHint: "Belgelerin tablolarında ve değer veren cümlelerinde arar; model kullanılmaz, sonuç hemen gelir. Soldan belge seçiliyse yalnızca onlarda arar. Satıra tıklayınca sayfası açılır.",
    toolOld: "Eski belge", toolNew: "Yeni belge", toolDoc: "Belge", toolDoCompare: "Karşılaştır", toolExcel: "Excel'e aktar", toolList: "Listele", toolMatrix: "Uygunluk matrisi (Excel)",
    toolCompareHint: "Tablo değerlerini ve “shall” cümlelerini karşılaştırır; model kullanılmaz. Resim ya da çizgisiz tablolar ve yeniden düzenlenmiş tablolar eksik kalabilir; kullanmadan önce sayfadan kontrol edin.",
    toolReqHint: "Belgedeki “shall”, “must”, “should” ve benzeri cümleleri maddesi ve sayfasıyla olduğu gibi listeler. Resim içindekiler eksik kalabilir; listeyi belgeyle karşılaştırın.",
    reqMust: "Zorunlu (shall)", reqNever: "Yasak (shall not)", reqShould: "Öneri (should)", toolSearching: "Aranıyor…", toolComparing: "Karşılaştırılıyor…",
    toolAsked: "İngilizce karşılığıyla arandı: {0}",
    toolNothing: "“{0}” için değer veren satır ya da cümle bulunamadı. Sembolü ya da İngilizce adını deneyin.", toolMore: "Daha fazla sonuç var; aramayı daraltın.", toolSentences: "Metinde",
    toolSuperseded: "eski revizyon", toolGo: "Sayfayı aç (s. {0})", toolTwoDocs: "İki farklı belge seçin.", toolCompared: "{0} değer değişmiş, {1} aynı · gereksinim: {2} değişmiş, {3} eklenmiş, {4} çıkarılmış",
    toolChangedValues: "Değişen değerler", toolAddedValues: "Eklenen değerler", toolRemovedValues: "Çıkarılan değerler", toolChangedReqs: "Değişen gereksinimler",
    toolAddedReqs: "Eklenen gereksinimler", toolRemovedReqs: "Çıkarılan gereksinimler", toolSections: "Eklenen ve çıkarılan başlıklar", toolParam: "Parametre", toolColumn: "Sütun",
    toolSame: "Tablo değerlerinde ve gereksinimlerde fark bulunmadı.", toolCut: "İlk {0} satır gösteriliyor (toplam {1}); tamamı Excel çıktısında.", toolReqCount: "{0} gereksinim bulundu.",
    toolReqNone: "Bu belgede böyle bir cümle bulunamadı.", toolNoKind: "En az bir tür seçin.", toolFilterPh: "Listede süz…",
    chatsNotFound: "Bu kelimelerin geçtiği sohbet yok.", chatFilter: "Sohbetlerde ara…",
    shareFeedback: "Kullanıcıların 👍 / 👎 bildirimlerini ve düzeltmelerini de bu klasörde topla (adlarıyla; kullanıcıya formda söylenir)",
    sharedFeedback: "Kullanıcı bildirimleri", sharedFeedbackNone: "Henüz bildirim yok.", fbCorrection: "Düzeltme", fbAnswer: "Verilen cevap", fbPageShort: "s. {0}",
    fbNotInDocs: "belgeler bu soruyu cevaplamıyor", fbShared: "Bu bildirim adınızla birlikte yöneticinize de gider.",
    exMaking: "Taslak yazılıyor: {0}/{1}", exMade: "{0} taslak hazır ({1} parçaya bakıldı). Kullanılamayan taslaklar gösterilmez.", exNothing: "Yeni taslak çıkmadı: {0} parçaya bakıldı, hiçbirinden denetimden geçen bir soru yazılamadı.",
    evalNotBenchmark: "Doğrulanmış benchmark değil: maddelerin beklenen değerleri belgelerinize karşı bir uzman tarafından kontrol edilmedi; sayılar göstergedir.",
    evalBenchmark: "Tüm maddeler uzman tarafından belgelere karşı doğrulanmış.",
    evalHead: "{0} soru ({1} cevaplanabilir, {2} cevaplanamaz), {3} hata, {4} uzman doğrulamalı madde",
    evalNotMeasured: "ölçülmedi", evalRetrievalNote: "yalnızca erişim ölçüldü",
    m_recall: "İlgili parça ilk {0} sonuçta (recall@{0})", m_mrr: "MRR (ilk ilgili parçanın sırası)",
    m_answered_rate: "Cevap verilen", m_abstention_rate: "Cevap verilmeyen", m_fact_accuracy_of_answered: "Doğru cevap (cevap verilenler içinde)",
    m_fact_accuracy_of_all_answerable: "Doğru cevap (cevaplanabilir sorular içinde)", m_wrong_answer_rate_of_answered: "Yanlış cevap (cevap verilenler içinde)",
    m_wrong_answer_rate_of_all: "Yanlış cevap (tüm sorular içinde)", m_correct_abstention_rate: "Doğru çekimserlik (cevaplanamaz sorularda)",
    m_unnecessary_abstention_rate: "Gereksiz çekimserlik (cevaplanabilir sorularda)", m_source_accuracy: "Doğru kaynak belge",
    m_page_accuracy: "Doğru sayfa", m_evidence_location_accuracy: "Doğru kanıt konumu",
    m_internal_verification_pass_rate: "İç doğrulamanın kabul ettiği ifadeler (bağımsız doğruluk ölçüsü değildir)", m_avg_seconds: "Ortalama süre (sn)",
    evalDownload: "Dosyayı indir (düzenleyip kendi dosyanız olarak yükleyin)",
    evalSetNameBundled: "örnek soru seti", evalSetNameFeedback: "geri bildirimden", evalSetNameLibrary: "kütüphane tablolarından", evalSetNameExpert: "uzman soruları",
    evalCompare: "Karşılaştırma", cmpRun: "Karşılaştır", cmpBefore: "Önce", cmpAfter: "Sonra", cmpDiff: "Fark",
    cmpHint: "İki raporu yan yana koyar: neyin düzeldiğini, neyin bozulduğunu ve iki çalıştırma arasında neyin değiştiğini gösterir.",
    cmpN: "{0} soru", cmpCorrect: "{0} doğru", cmpPoints: "{0} puan", cmpOn: "açık", cmpOff: "kapalı", cmpUnknown: "bilinmiyor",
    cmpSame: "İki farklı rapor seçin.", cmpNoCommon: "Bu iki raporda karşılaştırılabilecek ortak soru yok.",
    cmpCounts: "{0} ortak soru: {1} iyileşti, {2} kötüleşti, {3} aynı kaldı.",
    cmpNewWrong: "yeni yanlış", cmpNewWrongN: "{0} soruda yeni yanlış cevap var. Bunlara tek tek bakın: yanlış cevap, cevap vermemekten kötüdür.",
    cmpNothing: "Hiçbir sorunun sonucu değişmedi.",
    cmpClear: "Fark, rastlantıyla açıklanamayacak kadar belirgin.",
    cmpChance: "Bu kadar az değişen soruyla fark rastlantı da olabilir; emin olmak için daha çok soru gerekir.",
    cmpLeftChanged: "Karşılaştırılmadı, beklenen cevabı değişmiş ({0}): {1}", cmpLeftErrors: "Karşılaştırılmadı, bir çalıştırmada hata vermiş ({0}): {1}",
    cmpLeftOnlyA: "Yalnızca önceki raporda ({0}): {1}", cmpLeftOnlyB: "Yalnızca sonraki raporda ({0}): {1}",
    cmpRetrievalOnly: "Raporlardan biri yalnızca erişimi ölçtüğü için yalnızca erişim karşılaştırıldı.",
    cmpDiffs: "İki çalıştırma arasında ne değişti", cmpNoDiffs: "Sürüm, model, ayarlar ve kütüphane aynı. Buna rağmen değişen sonuçlar modelin doğal oynamasıdır.",
    cmpNoSetup: "Raporlardan en az biri 0.1.5'ten önce alınmış: sürümü ve ayarları kaydedilmemiş.",
    cmpLibrary: "Kütüphanenin içeriği değişti: {0} belge, {1} parça → {2} belge, {3} parça",
    cmpMetrics: "Ölçümler (yalnızca ortak sorular)", cmp_better: "iyileşti", cmp_worse: "kötüleşti",
    cmpQuestions: "Sonucu değişen sorular", cmpShowSame: "Aynı kalan {0} soruyu da göster",
    cmpSet_version: "Uygulama sürümü", cmpSet_model: "Sohbet modeli", cmpSet_mode: "Cevaplayan", cmpSet_llm_context_tokens: "Bağlam uzunluğu (token)",
    cmpSet_llm_thinking: "Düşünme", cmpSet_llm_tools: "Araç kullanımı", cmpSet_llm_max_tool_rounds: "En fazla araç turu", cmpSet_llm_temperature: "Sıcaklık",
    cmpSet_answer_verify: "Doğrulama", cmpSet_answer_judge: "Bağımsız denetçi", cmpSet_answer_judge_batch: "Denetçiye bir istekte giden ifade",
    cmpSet_answer_regenerate: "Hatalı ifadeleri düzeltme", cmpSet_answer_repair_citations: "Atıf düzeltme", cmpSet_answer_source_quotes: "Alıntı yerini kaynağın cümlesiyle bulma", cmpSet_answer_figure_statements: "Şekilden okunan ifadeleri gösterme", cmpSet_answer_search_before_not_found: "Bulunamadı demeden önce yeniden arama",
    cmpSet_retrieval_final_top_k: "Modele verilen pasaj (top k)", cmpSet_retrieval_bm25_top_k: "Anahtar kelime arama adayı", cmpSet_retrieval_dense_top_k: "Vektör arama adayı",
    cmpSet_retrieval_follow_references: "Takip edilen başvuru", cmpSet_reranker_enabled: "Reranker", cmpSet_reranker_candidates: "Rerank adayı", cmpSet_vision_enabled: "Görsel model (VLM)",
    evResults: "Sorular ve cevaplar", evOnlyProblems: "Yalnızca sorunlu olanları göster", evAskChat: "Sohbette sor",
    evExpected: "Beklenen", evSystem: "Sistem", evCited: "Atıf yapılan kaynaklar", evRemoved: "Doğrulamanın çıkardığı ifadeler",
    evFacts: "Olgular", evNoAnswer: "(cevap yok)", evNote: "Kontrol notu", evHit: "ilgili parça {0}. sırada", evNoHit: "ilgili parça ilk sonuçlarda yok",
    evOk: "Doğru", evWrong: "Yanlış", evMiss: "Cevap yok", evErr: "Hata", evUnscored: "Değerlendirilmedi",
    evClarOk: "Doğru: netleştirme sordu", evClarUnexpected: "Netleştirme sordu", evAbstainOk: "Doğru: bulunamadı dedi",
    evAnsweredBad: "Yanlış: cevap verdi", evRetrOk: "Bulundu", evRetrBad: "Bulunamadı",
    evFactRes_correct: "doğru", evFactRes_conflict: "farklı / çelişkili", evFactRes_absent: "cevapta yok",
    evKind_value: "değer", evKind_design: "tasarım", evKind_condition: "koşula bağlı", evKind_comparison: "karşılaştırma",
    evKind_unanswerable: "cevapsız", evAnswerable: "kütüphane cevaplamamalı", evClarify: "netleştirme sorması beklenir",
    evDoc: "belge", evPages: "sayfa", evKeywords: "geçmesi gerekenler", evSeconds: "{0} sn",
    m_clarification_rate: "Netleştirme sordu (koşula bağlı sorularda)", m_unexpected_clarification_rate: "Gereksiz netleştirme (diğer sorularda)",
    removedList: "Çıkarılan / işaretlenen ifadeler", claimDetails: "İfade ayrıntıları", usesUser: "kullanıcı girdisi içerir", usesCalc: "hesap içerir",
    st_supported: "destekleniyor", st_unsupported: "desteklenmiyor", st_unverified: "doğrulanamadı", st_not_checked: "uygulanmadı", st_figure: "şekilden okundu",
    prev: "‹ Önceki", next: "Sonraki ›", zoom: "Yakınlaştır", zoomIn: "Yakınlaştır", zoomOut: "Uzaklaştır", openOriginal: "Orijinal dosyayı aç",
    inspectText: "Kaynak metnini incele", noPageImage: "Bu kaynak PDF değil, bu yüzden sayfa görüntüsü yok.",
    docGone: "Bu cevabın dayandığı belge kütüphanede artık yok ya da dosyası değişmiş; başka bir belgenin sayfası gösterilmez. Cevabın dayandığı metin aşağıdadır.",
    pageUnavailable: "Sayfa görüntülenemiyor: kaynak dosya bulunamadı, taşınmış veya okunamıyor.",
    highlight: "Vurgu", openShort: "Orijinali aç", prevEv: "‹ Önceki kanıt", nextEv: "Sonraki kanıt ›", printed: "basılı", verifStatus: "Doğrulama", locStatus: "Konum",
    loc_located: "kanıt sayfada işaretlendi", loc_partial: "kanıtın bir kısmı işaretlendi",
    loc_not_located: "Kaynak sayfası bulundu, kesin konum eşleştirilemedi.", loc_ambiguous: "Kaynak sayfası bulundu, kesin konum eşleştirilemedi (metin sayfada birden fazla yerde geçiyor).",
    loc_no_text_layer: "Bu sayfada metin katmanı yok (taranmış olabilir); konum gösterilemiyor.",
    loc_legacy_index: "Bu doküman eski sürümle indekslenmiş; vurgulama için Kütüphane > 'Konum verisini oluştur'.",
    loc_not_pdf: "PDF değil: kanıt aşağıdaki metinde işaretlendi.", loc_none: "Bu kaynak için konum bilgisi yok (cevapta atıf almadı).",
    locShort_not_located: "Konum eşleştirilemedi", locShort_ambiguous: "Konum belirsiz", locShort_no_text_layer: "Metin katmanı yok",
    locShort_legacy_index: "Eski indeks: konum yok", locQuoteShort: "Cümleyi model gösterdi",
    locQuote: "Bu ifadenin kaynaktaki yeri sayılar ve terimlerle tek başına bulunamadı; dayandığı cümleyi model gösterdi. İşaretlenen cümle kaynakta aynen geçiyor; ifadeyi destekleyip desteklemediğini kendiniz okuyun.",
    locWhy: "Neden: {0}", claimLoc: "[{0}] {1}",
    locWhy_no_support_numbers: "ifadedeki sayılar bu kaynağın metninde bulunamadı.",
    locWhy_no_support_terms: "kaynakta bu ifadeyle ortak sayı ya da teknik terim içeren bir cümle yok (ör. Türkçe ifade, İngilizce kaynak).",
    locWhy_tie: "kaynakta ifadeyi eşit derecede taşıyan birden fazla cümle ya da tablo satırı var; hiçbiri seçilmedi.",
    locWhy_low_match: "seçilen kaynak cümle sayfanın metin katmanıyla en fazla %{0} örtüştü (en az %80 gerekir).",
    locWhy_low_match_page: "seçilen kaynak cümle sayfanın metin katmanıyla en fazla %{0} örtüştü (en az %80 gerekir; en yakın: sayfa {1}).",
    locWhy_repeated: "seçilen kaynak cümle sayfa {1} üzerinde {0} yerde geçiyor.",
    locWhy_cell_value_missing: "tablo değeri '{0}' sayfanın metin katmanında yok.",
    locWhy_cell_row_missing: "'{0}' değeri sayfada var, ama satır etiketinin yanında bulunamadı.",
    locWhy_cell_header_missing: "'{0}' değeri satırında bulundu, ama üstünde eşleşen bir sütun başlığı yok.",
    locWhy_cell_conflict: "'{0}' değeri satırında, ama başka bir sütun başlığının altında.",
    locWhy_cell_ambiguous: "'{0}' değeri satırı ve sütunuyla birden fazla hücreye uyuyor.",
    locWhy_value_repeated: "'{0}' sayfada birden fazla yerde geçiyor.",
    locWhy_param_no_position: "bu parametre satırının hücre konumları indekste yok (tablosu hücre hücre doğrulanamamış olabilir).",
    locWhy_figure_only: "ifade sayfadaki şekilden okundu; işaretlenecek bir metin yok. Şekle kendiniz bakın.",
    locWhy_no_page: "atıf yapılan sayfanın kelime konumları indekste yok.",
    locWhy_no_document: "belge artık kütüphanede değil.",
    locWhy_error: "konum aranırken bir hata oluştu ({0}).",
    loc_calc: "Hesap sonucu PDF'de yer almaz; girdileri ve kaynakları:", loc_user: "Kullanıcı girdisi — sorudan alınan değerler, bir doküman değildir.",
    locNote: "Vurgu kanıtın sayfadaki yerini gösterir; ifadenin doğru olup olmadığını 'Doğrulama' durumu belirtir.",
    role_value: "değer", role_label: "parametre", role_header: "sütun başlığı", role_unit: "birim", role_condition: "koşul", role_footnote: "dipnot", role_text: "metin", role_row: "tablo satırı", role_figure: "şekil",
    inputs: "Girdiler", noSource: "kaynak yok", draftProgress: "Taslak yazılıyor — henüz doğrulanmadı", showDraft: "Taslağı göster (doğrulanmamış)",
    legacyNotice: "{0} doküman eski indeks biçiminde: PDF vurgulama ve hücre düzeyi tablo doğrulaması için geçiş gerekir.",
    migrate: "Konum verisini oluştur (hızlı geçiş)", legacyTag: "eski indeks", userKind: "kullanıcı girdisi",
    scopeMissing: "yüklü değil: {0}",
    toggleLeft: "Kaynak panelini aç/kapat", collapseLeft: "Paneli daralt", toggleRight: "Kaynak paneli", hideRight: "Kaynak panelini gizle",
    splitter: "Sürükleyerek veya ← → tuşlarıyla kaynak panelinin genişliğini ayarlayın",
    addFolder: "Belge klasörü ekle", rescan: "Yeniden tara", filterPh: "Belge veya bucket ara…",
    scopeLine: "Kapsam: {0}", scopeLibrary: "tüm kütüphane", scopeDocsN: "{0} belge", clearScope: "Temizle",
    generalBucket: "Genel (ana klasör)", docsShort: "belge", missingNotice: "{0} belgenin kaynak dosyası bulunamadı; cevaplarda kullanılmıyor.",
    showMissing: "Listele", purgeMissing: "İndeksten kaldır", confirmPurge: "Kaynağı bulunamayan {0} belge indeksten kaldırılsın mı? (Dosyalarınıza dokunulmaz.)",
    missingTag: "kaynak yok", jobLog: "Ayrıntılı günlük", indexNow: "İndeksle", reindexAll: "Tümünü yeniden tara",
    folderPrompt: "Belge klasörünün yolu:", folderTitle: "Belge klasörü: {0}", rescanTitle: "Yeniden tara",
    folderIntro: "Belgeler bulundukları yerden okunur; klasöre hiçbir şey yazılmaz, dosyalar taşınmaz veya yeniden adlandırılmaz.",
    colBucket: "Bucket", colDocs: "Belge", colFolders: "Alt klasörler", totalDocs: "Toplam {0} desteklenen belge",
    unsupportedN: "{0} desteklenmeyen dosya atlanacak", emptyDirsN: "{0} boş klasör", linksN: "{0} bağlantı/junction izlenmeyecek",
    unreadableN: "{0} okunamayan öğe", notReachable: "Klasöre erişilemiyor: {0}", nothingFound: "Desteklenen belge bulunamadı.",
    planTitle: "Yapılacaklar", act_new: "yeni", act_changed: "değişmiş", act_settings: "ayar değişikliği nedeniyle yeniden", act_check: "taranmış/bozuk sayfa var mı diye kısaca bakılacak", act_moved: "taşınmış (yeniden kullanılır)",
    act_duplicate: "kopya (yeniden kullanılır)", act_touched: "aynı içerik", act_restored: "geri gelen", act_unchanged: "değişmemiş",
    act_missing: "kaynağı silinmiş", act_unreachable: "erişilemeyen (dokunulmaz)", apiNote: "Yalnızca yeni/değişmiş belgeler model API'lerine gönderilir.",
    jobScan: "Taranıyor…", jobIndex: "İndeksleniyor", jobDoneTitle: "İndeksleme bitti", jobFailedTitle: "İndeksleme hatalarla bitti",
    jobErrors: "{0} hata", reportLine: "{0} yeni, {1} güncellendi, {2} değişmemiş, {3} yeniden kullanıldı, {4} kaynağı yok, {5} erişilemedi, {6} hata",
    relPath: "Konum",

    page: "Sayfa", pages: "sayfa", chunks: "parça", superseded: "eski revizyon", toc: "İçindekiler", noToc: "Bu dokümanda yer imi yok.",
    readOnly: "salt-okunur", docs: "doküman", params: "parametre", modelsLoad: "Modelleri getir", test: "Test et",
    sameAsChat: "Sohbet modeliyle aynı", baseUrl: "API adresi (…/v1)", apiKey: "Ortak API anahtarı", model: "Model",
    apiKeyHint: "Tek anahtar: sohbet (vLLM), görsel model, embedding ve reranker sunucularının hepsine bu anahtar gönderilir.",
    keyLocked: "Kilitli: değiştirmek için kilidi açın", keyUnlocked: "Kilidi açık: yeni anahtarı yazıp kaydedin (tekrar kilitlemek için tıklayın)",
    keyFromOrg: "Anahtar kurum ayarlarından geliyor.", keyOwn: "Anahtar bu bilgisayarda değiştirildi; kurumun anahtarı yerine bu kullanılıyor.",
    keyUseOrg: "Kurum anahtarına dön", keyUsedOrg: "Kurum anahtarına dönüldü.",
    orgIncludeKey: "Ortak API anahtarını da kurum ayarlarına yaz",
    orgIncludeKeyHint: "Anahtar dosyaya düz metin olarak yazılır: klasörü okuyabilen herkes görebilir. Klasörün okuma iznini yalnızca uygulamayı kullanacak kişilere açın.",
    orgKeyOpen: "⚠ Anahtarın durduğu dosyayı şu gruplar okuyabiliyor: {0}. Yani ağdaki hemen herkes anahtarı görebilir. BT biriminden klasörün okuma iznini yalnızca uygulamayı kullanan gruba vermesini isteyin ya da kutunun işaretini kaldırın (kullanıcılar anahtarı bir kez kendileri girer).",
    orgKeyOpenUnknown: "Anahtarın durduğu dosyanın okuma izinleri öğrenilemedi; klasörü kimlerin okuyabildiğini BT biriminize sorun.",
    rd_everyone: "Everyone (herkes)", rd_authenticated: "Authenticated Users (oturum açan herkes)", rd_users: "Users (bütün kullanıcılar)", rd_domain_users: "Domain Users (şirketteki bütün kullanıcılar)",
    orgKeyIncluded: "Ortak API anahtarı da yazıldı; kullanıcılar ayrıca girmeden kullanır.", orgKeyMissing: "Kaydedilecek bir API anahtarı yok; anahtar yazılmadı.",
    replyForm_enforced: "Denetçi kalıbı: sunucu uyguluyor (karar yalnızca beklenen biçimde yazılabilir).",
    replyForm_ignored: "Denetçi kalıbı: sunucu kabul ediyor ama uygulamıyor; karar eskisi gibi sonradan denetlenir.",
    replyForm_refused: "Denetçi kalıbı: sunucu desteklemiyor; karar eskisi gibi sonradan denetlenir.",
    orgKeyRemoved: "Ortak API anahtarı kurum ayarlarından kaldırıldı: kullanıcılar kendi anahtarlarını girer.",
    adminLocked: "Admin yetkiniz yok. Yetki için yöneticinize başvurun.",
    orgAdmins: "Admin yetkisi olan kullanıcı adları (her satıra bir ad)",
    orgAdminsHint: "Boş bırakılırsa herkes Admin'i kullanabilir. Alan adı ve büyük-küçük harf dikkate alınmaz (ŞİRKET\\ahmet = ahmet). Ayarlar penceresi herkese açık kalır.",
    orgAdminsMe: "Sizin kullanıcı adınız: {0}",
    orgSelfNotListed: "Kendi kullanıcı adınız ({0}) listede yok: böyle kaydedilirse Admin'e siz de giremezsiniz. Adınızı listeye ekleyin.",
    orgAdminsSaved: "Admin yetkisi: {0}.", orgAdminsEveryone: "Admin yetkisi: herkes (liste boş).",
    svc_llm: "Sohbet modeli — Kapsamlı", svc_llm_fast: "Sohbet modeli — Hızlı", svc_vision: "Görsel model (VLM)", svc_embedding: "Embedding", svc_reranker: "Reranker",
    fastHint: "Sohbette “Hızlı” seçilince bu model kullanılır: soru çözümleme, cevap, denetçi ve atıf düzeltme. Model boşsa sohbette seçim gösterilmez. Sunucu boşsa kapsamlı modelin sunucusu kullanılır.",
    fastSameServer: "(boş: kapsamlı modelin sunucusu)", fastThinking: "Hızlı model: düşünme modu",
    fastThinkingControl: "Hızlı model: düşünme kontrolü", sameAsDeep: "Kapsamlı modelle aynı",
    modeDeep: "Kapsamlı", modeFast: "Hızlı", modeTitle: "Bu soruyu cevaplayacak model: {0}", tModel: "Model", evalMode: "Cevaplayan model",
    enabled: "etkin", notOnServer: "(sunucuda yok)", savedSettings: "Ayarlar kaydedildi.", noModels: "Model listesi alınamadı",
    errorPrefix: "Hata", needToken: "Bu sunucu bir API anahtarı istiyor:",
    themeSetting: "Tema", themeDark: "Koyu", themeLight: "Açık", themeHint: "Hemen uygulanır; bu bilgisayarda sizin için hatırlanır.",
    pStatusTitle: "Kişisel dosyaların indeksleme durumu", pStatusRefresh: "Yenile",
    pStatusHint: "Kişisel klasördeki ve bağlı klasörlerdeki her belge: indekslenip indekslenmediği, ne zaman indekslendiği ve hangi parçalara bölündüğü. Beklemedeki dosyalar Kaynaklar › Kişisel › “Yeniden indeksle” ile işlenir.",
    pStatusNone: "Henüz kişisel dosya yok. Kaynaklar › Kişisel bölümünden dosya veya klasör ekleyin.",
    pStatusSummary: "{0} belge: {1} indekslendi, {2} kısmen, {3} beklemede, {4} hata, {5} dosya yok.",
    pStatusRunning: "İndeksleme sürüyor; bittiğinde liste kendiliğinden güncellenir.",
    pStatusUnreachable: "Ulaşılamayan bağlı klasör(ler): {0}. Bu klasörlerdeki belgeler olduğu gibi duruyor.",
    pColStatus: "Durum", pColDoc: "Belge", pColDate: "İndekslendiği tarih", pColContent: "İçerik",
    pst_indexed: "İndekslendi", pst_partial: "Kısmen", pst_pending: "Beklemede", pst_failed: "Hata", pst_missing: "Dosya yok",
    pr_new: "Yeni dosya, henüz indekslenmedi.", pr_changed: "Dosya indekslendikten sonra değişti; yeni hâli henüz indekslenmedi (önceki hâli aranıyor).",
    pr_settings: "İndeksleme ayarları değişti; bir sonraki indekslemede yeniden işlenir.", pr_restored: "Dosya yeniden bulundu; bir sonraki indekslemede yeniden kullanılır.",
    pr_failed_kept: "Son indeksleme başarısız oldu; önceki indeksi kullanılıyor ({0}).", pr_failed_new: "İndekslenemedi; cevaplarda kullanılmıyor.",
    pr_partial: "İndekslendi, ama bazı adımlar tamamlanamadı (ayrıntıda).", pr_missing: "Dosya klasöründe yok; cevaplarda kullanılmıyor.",
    pr_unreachable: "Klasörüne şu an ulaşılamıyor; belge olduğu gibi duruyor.",
    pContent: "{0} sayfa · {1} parça", pTables: "{0} tablo ({1} doğrulandı)", pParams: "{0} parametre satırı ({1} doğrulandı)",
    pDetail: "Ayrıntı", pDetailClose: "Kapat", pChunks: "Parçalar: {0} / {1}", pMore: "Daha fazla parça",
    pChunkMeta: "#{0} · s. {1} · {2}", pChunkSearchOnly: "yalnızca arama (PDF metniyle eşleşmeyen tablo okuması)",
    pChunkTable: "tablo", pNoChunks: "Bu belgenin indekste parçası yok.", pStandard: "Standart: {0}",
    err_memory: "Bu bilgisayarda yeterli boş bellek yok: kütüphanenin arama verisi belleğe yüklenemedi. Açık programları kapatıp soruyu yeniden sorun; sorun sürerse uygulamadan çıkıp (simgeye sağ tık › Uygulamadan çık) yeniden açın.",
    err_connect: "Model sunucusuna bağlanılamadı. Ağ bağlantısını ve Ayarlar'daki sunucu adresini kontrol edip yeniden deneyin.",
    err_tls: "Model sunucusunun sertifikası doğrulanamadı. Admin › Ayarlar › Bağlantı güvenliği bölümüne bakın.",
    err_timeout: "Model sunucusu zamanında cevap vermedi; sunucu yoğun olabilir. Biraz sonra yeniden deneyin.",
    err_answer_cut_off: "Model cevap yazamadı: uzunluk sınırı cevap başlamadan doldu. Bu, bilginin belgelerde olmadığı anlamına gelmez. Soruyu daha dar sorun ya da Admin › Ayarlar › Cevaplama'da düşünmeyi kapatın.",
    err_answer_empty: "Model boş cevap verdi. Bu, bilginin belgelerde olmadığı anlamına gelmez. Soruyu yeniden sorun; tekrarlarsa model sunucusunun günlüğüne bakın.",
    err_answer_broken: "Cevap yarıda kesildi: model sunucusu ya da bağlantı durdu. Soruyu yeniden sorun; tekrarlarsa model sunucusunu kontrol edin.",
    err_answer_context: "Soru ve kaynaklar modelin bağlamına sığmadı. Admin › Ayarlar › Gelişmiş'te model bağlam uzunluğunu küçültün ya da yeni bir sohbet başlatın.",
    err_auth: "Model sunucusu isteği reddetti (yetki). Ayarlar'daki API anahtarını kontrol edin.",
    errDetail: "Teknik ayrıntı",
    newChatStarted: "Yeni sohbet başladı.", calc: "hesap", parameter: "parametre", table: "tablo", pageKind: "sayfa", unverified: "doğrulanmamış çıkarım",
    tlsTitle: "Bağlantı güvenliği (HTTPS sertifikaları)",
    tlsSystem: "Windows sertifika deposuna güven (BT'nin dağıttığı şirket CA sertifikaları)",
    tlsProxy: "Sistem proxy ayarlarını kullan (model sunucuları yerel ağdaysa kapalı bırakın)",
    tlsCa: "Ek CA / sunucu sertifika dosyaları (.pem, .crt, .cer — birden fazlaysa ; ile ayırın)",
    tlsHint: "Bu bölümdeki değişiklikler hemen uygulanır. 'Bu sunucuya güven' ile kaydedilen sertifikalar da bu listeye eklenir.",
    tlsApplied: "TLS ayarları uygulandı.", insecure: "SSL doğrulamasını kapat (güvensiz — yalnızca test için)",
    trustServer: "Bu sunucuya güven…", trust: "Güven", certTitle: "Sunucunun sunduğu sertifika",
    certSubject: "Konu", certIssuer: "Veren", certValid: "Geçerlilik", certFp: "SHA-256 parmak izi", certNames: "Adlar",
    certSelf: "kendinden imzalı", certCheck: "Bu parmak izini sunucu yöneticisinden doğrulayın; aynıysa güvenin.",
    certAlreadyOk: "Mevcut ayarlarla bu sertifika zaten doğrulanıyor.", trusted: "Sertifika kaydedildi ve güvenilenlere eklendi: {0}",
    details: "Ayrıntı",
    err_tls_untrusted: "Sunucu sertifikasına güvenilmiyor (kendinden imzalı ya da bu bilgisayarın tanımadığı bir şirket CA'sı). Şirket kök CA'sını Windows'a yükletin, CA dosyasını aşağıdaki TLS bölümüne ekleyin ya da parmak izini kontrol edip 'Bu sunucuya güven'i kullanın.",
    err_tls_hostname: "Sertifika başka bir ad/IP için verilmiş. API adresinde sertifikadaki adı kullanın (ör. IP yerine https://vllm.sirket.local:8000/v1).",
    err_tls_expired: "Sunucu sertifikasının süresi dolmuş ya da henüz geçerli değil (bu bilgisayarın saatini de kontrol edin).",
    err_tls_protocol: "TLS el sıkışması başarısız: sunucu büyük olasılıkla düz HTTP konuşuyor. https:// yerine http:// deneyin.",
    err_tls_other: "TLS bağlantısı kurulamadı.", err_probe_connect: "Bağlanılamadı: adresi/portu, sunucunun çalıştığını ve güvenlik duvarını kontrol edin.",
    err_model: "Seçilen model bu sunucuda yok.",
    published: "Yayımlandı: {0}", opened: "Kütüphane açıldı.", pickFolderPrompt: "Klasör yolu:",
    admin: "Admin", admShared: "Ortak kütüphane", admTrace: "Düşünme ve aramalar", admUsage: "Kullanım günlüğü",
    admSharedSource: "Ortak kütüphane dosyaları nereden geliyor",
    admSharedHint: "Ortak belgeler bu kütüphaneden ve aşağıdaki belge klasörlerinden okunur. Kişisel dosyalar burada değil, her kullanıcının kendi klasöründedir.",
    rootsLibrary: "Kütüphanenin kendi klasörü", rootsNone: "Henüz belge klasörü eklenmedi.", rootsDocs: "{0} belge",
    rootsBuckets: "Bucket'lar", sharedGroup: "Ortak", personalGroup: "Kişisel", personalAdd: "Dosya seç…",
    personalRescan: "Kişisel klasördeki ve bağlı klasörlerdeki yeni ve değişmiş dosyaları indeksle (değişmeyenler atlanır)",
    personalReindex: "Yeniden indeksle", personalDir: "Klasör", personalChange: "değiştir",
    personalEmpty: "Henüz kişisel dosya yok. Seçtiğiniz dosyalar bu klasöre kopyalanır ve yalnızca sizin kişisel indeksinizde aranır.",
    personalIndexing: "Kişisel dosyalar indeksleniyor", personalDirPrompt: "Kişisel dosyaların kaydedileceği klasör:",
    personalSaved: "Kişisel klasör değişti.",
    chats: "Sohbetler", chatsClear: "Tümünü sil", chatsNone: "Henüz kayıtlı sohbet yok.", chatsTurns: "{0} soru",
    chatsHint: "Sohbetleriniz yalnızca bu bilgisayarda, kendi ayarlar klasörünüzde saklanır; ortak kütüphaneye ve kullanım günlüğüne yazılmaz.",
    chatsDelete: "Sohbeti sil", chatsDeleteConfirm: "“{0}” sohbeti silinsin mi?", chatsClearConfirm: "Bütün sohbetler silinsin mi? Geri alınamaz.",
    personalDelete: "Kişisel kütüphaneden kaldır", srcSplitter: "Ortak ve kişisel listelerin arasını ayarla (sürükleyin; ↑/↓; çift tık: ortala)",
    personalDeleteConfirm: "“{0}” kişisel kütüphaneden kaldırılsın mı?\n\nDosyanın kişisel klasördeki kopyası Geri Dönüşüm Kutusu'na taşınır; bilgisayarınızda seçtiğiniz asıl dosyaya dokunulmaz.",
    personalDeletedBin: "“{0}” kaldırıldı; kopyası Geri Dönüşüm Kutusu'nda.", personalDeletedFolder: "“{0}” kaldırıldı; kopyası şu klasöre taşındı: {1}",
    personalDeletedIndex: "“{0}” indeksten kaldırıldı.",
    personalDeletedKept: "“{0}” kişisel indeksten kaldırıldı; dosyası klasöründe duruyor, sonraki taramalarda atlanır.",
    personalFolder: "Klasör ekle…", personalFolderTitle: "Bir klasör seçin: tek bir bucket olur, içindeki bütün belgeler (alt klasörler dahil) yerinde indekslenir; hiçbir şey kopyalanmaz.",
    personalLinked: "Bağlı klasör: {0}", personalUnlink: "Bu klasörü kişisel kaynaklardan çıkar (dosyalara dokunulmaz)",
    personalUnlinkConfirm: "“{0}” klasörü kişisel kaynaklardan çıkarılsın mı?\n\nBelgeleri kişisel indeksten kaldırılır; klasör ve içindeki dosyalar olduğu gibi kalır.",
    personalUnlinked: "“{0}” klasörü çıkarıldı ({1} belge indeksten kaldırıldı; dosyalara dokunulmadı).",
    personalFolderEmpty: "henüz belge yok", personalFolderAdded: "“{0}” klasörü eklendi; içindeki belgeler indeksleniyor.",
    personalDeleteLinkedConfirm: "“{0}” kişisel kütüphaneden kaldırılsın mı?\n\nDosya bağlı klasörde olduğu gibi kalır; yalnızca indeksten çıkar ve sonraki taramalarda atlanır.",
    mirrorUse: "Ağdaki ortak kütüphanenin yerel kopyasını kullan (arama hızlanır)", mirrorSync: "Şimdi denetle",
    mirrorReady: "Yerel kopya güncel ({0}; son eşitleme {1}). Ağdaki kütüphane uygulama açılırken denetlenir; güncellendiyse yeni kopya kendiliğinden alınır. Hemen almak için “Şimdi denetle”.",
    mirrorCopying: "Ortak kütüphanenin yerel kopyası alınıyor: %{0}. Bu sırada önceki kopya ya da ağdaki kütüphane kullanılıyor.",
    mirrorBannerFirst: "Ortak kütüphanenin yerel kopyası alınıyor: %{0} (ilk açılış, bir kez). Bu sırada sorular ağdaki kütüphaneden cevaplanır; bitince kopyaya kendiliğinden geçilir.",
    mirrorBannerRenew: "Ortak kütüphanenin güncel kopyası alınıyor: %{0}. Bu sırada önceki kopya kullanılır; bitince yenisine kendiliğinden geçilir.",
    mirrorNetwork: "Yerel kopya hazırlanıyor; şimdilik ağdaki kütüphane kullanılıyor.",
    mirrorStale: "Kütüphanenin yeni sürümü alınamadı ({0}); önceki kopya kullanılıyor, kısa süre sonra yeniden denenecek.",
    mirrorOffline: "Ağdaki ortak kütüphaneye ulaşılamıyor; yerel kopya kullanılıyor (son eşitleme {0}). Belge sayfaları ağa bağlanınca görüntülenebilir.",
    mirrorError: "Yerel kopya alınamadı ({0}); ağdaki kütüphane kullanılıyor.",
    mirrorOff: "Yerel kopya kapalı: arama ağdaki kütüphaneden yapılıyor.", mirrorWritable: "Kütüphane yazılabilir açık: yerel kopya kullanılmaz (yazan kişi ağdaki dosyayı kullanır).",
    mirrorLocal: "Kütüphane bu bilgisayarda: yerel kopya gerekmiyor.",
    libPending: "Klasör değişikliği henüz uygulanmadı: uygulamak için “Aç”a basın.",
    libPendingConfirm: "Kütüphane klasörünü “{0}” olarak değiştirdiniz ama açmadınız. Şimdi açılsın mı?",
    libNoIndex: "Bu klasörde indeks (index.sqlite) yok. Salt-okunur yalnızca indekslenmiş bir kütüphane açılabilir; yeni bir kütüphane için “Salt-okunur aç” işaretini kaldırın.",
    tocClose: "İçindekileri kapat (Ctrl+B)",
    srcCollapse: "Daralt / genişlet", tocShow: "İçindekiler (aç / kapat, Ctrl+B)", tocResize: "İçindekiler genişliğini ayarla (sürükleyin; ←/→; çift tık: varsayılan)",
    orgTitle: "Kurum ayarları", orgFolder: "Kaydedileceği klasör (ağ klasörü; ör. ortak kütüphane klasörü)",
    orgHint: "Kayıtlı ayarlarınız (model sunucuları ve modeller, cevaplama ve gelişmiş ayarlar, bağlantı güvenliği, ortak kütüphane klasörü, kullanım günlüğü klasörü) bu klasöre kurum-ayarlari.yaml olarak yazılır; aşağıdaki kutu işaretliyse ortak API anahtarı da. Kişisel klasörler yazılmaz. Exe'nin yanına da bu klasörü gösteren STUPlus.kurum.txt bırakılır: exe'yi bu dosyayla birlikte verdiğiniz kullanıcılar ayarları buradan alır (anahtar dosyada yoksa yalnızca API anahtarını girer). Kurum ayarları varsayılandır, kullanıcı değiştirebilir. Önce yukarıdaki ayarları kaydedin.",
    orgReadOnly: "Diğer kullanıcılar ortak kütüphaneyi salt-okunur açsın", orgSave: "Kurum ayarlarını kaydet",
    orgDamaged: "Kurum ayarları: {0} (dosya boş ya da bozuk; kurum ayarları kullanılamıyor — yeniden kaydedin)", orgDamagedCached: "Kurum ayarları: {0} (dosya boş ya da bozuk; son okunan kopya kullanılıyor — yeniden kaydedin)",
    orgIgnored: "Kurum dosyasında kullanılamayan değerler atlandı: {0}.",
    orgNone: "Kurum ayarı kullanılmıyor.", orgFrom: "Kurum ayarları: {0}", orgFromCached: "Kurum ayarları: {0} (klasöre ulaşılamadı; son okunan kopya kullanılıyor)",
    orgFromError: "Kurum ayarları okunamadı: {0}", orgSrc_pointer: "exe'nin yanındaki dosyadan", orgSrc_user: "ilk açılışta verilen klasörden",
    orgSrc_env: "ortam değişkeninden", orgSrc_saved: "bu bilgisayardan kaydedildi",
    orgReplaced: "Kurum ayarlarında sonradan değiştirildiği için şu kişisel ayarlarınızın yerine kurum değeri geçti: {0}. İsterseniz yeniden değiştirebilirsiniz.",
    orgSet_paths_library_dir: "ortak kütüphane klasörü", orgSet_llm_model: "sohbet modeli", orgSet_llm_base_url: "sohbet modeli sunucusu",
    orgSet_vision_model: "görsel model (VLM)", orgSet_vision_base_url: "görsel model sunucusu", orgSet_embedding_model: "embedding modeli",
    orgSet_embedding_base_url: "embedding sunucusu", orgSet_reranker_model: "reranker modeli", orgSet_reranker_base_url: "reranker sunucusu",
    orgSet_usage_log_dir: "kullanım günlüğü klasörü",
    orgSaved: "Kaydedildi: {0}", orgPointer: "Exe'nin yanına {0} yazıldı. Exe'yi dağıtırken bu dosyayı da verin (zip sürümünde klasörün içinde kalır).",
    orgPointerFailed: "Exe'nin yanına işaretçi dosyası yazılamadı ({0}). Exe'nin yanına STUPlus.kurum.txt adında bir dosya koyup içine şu satırı yazın: {1}",
    orgPointerDev: "Uygulama exe olarak çalışmadığı için işaretçi dosyası yazılmadı. Exe'nin yanına STUPlus.kurum.txt koyup içine şu satırı yazın: {0}",
    orgLibraryLocal: "Uyarı: ortak kütüphane yolu yerel görünüyor ({0}); diğer bilgisayarlar bu yola erişemeyebilir. Ağ yolunu kullanın (\\\\sunucu\\paylasim\\...).",
    orgAskTitle: "Kurum ayarları", orgAskText: "Uygulama henüz ayarlanmamış. Kurumunuz ayarları ortak bir klasörde tutuyorsa o klasörü girin (yöneticinizden öğrenebilirsiniz; ör. \\\\sunucu\\paylasim\\library). Sunucular, modeller ve ortak kütüphane oradan gelir; siz yalnızca API anahtarınızı girersiniz.",
    orgAskUse: "Kullan", orgAskNone: "Kurum ayarı kullanmıyorum", orgAskBad: "Bu klasörde kurum-ayarlari.yaml bulunamadı.",
    orgKeyHint: "Kurum ayarları yüklendi ({0}). Kurum ayarlarında API anahtarı yok: anahtarınızı girip kaydedin.",
    admDocs: "Belgeler", admDocFilter: "Belge veya bucket ara",
    admDocsHint: "Ortak kütüphanedeki bir belgeyi 🗑 ile kaldırabilirsiniz. Belge yalnızca indeksten çıkar: dosyası silinmez, yerinde kalır ve sonraki taramalarda atlanır. Kütüphaneyi kullanan herkes için kaldırılır; “Kaldırılan belgeler”den geri alınabilir.",
    admDocsMore: "… ve {0} belge daha (aramayı daraltın)", admDocsNone: "Belge yok.", admDocsReadOnly: "Kütüphane salt-okunur açık: belge kaldırılamaz.",
    sharedDelete: "Ortak kütüphaneden kaldır",
    sharedDeleteConfirm: "“{0}” ortak kütüphaneden kaldırılsın mı?\n\nDosyası silinmez ve yerinde kalır; yalnızca indeksten çıkar ve sonraki taramalarda atlanır. Kütüphaneyi kullanan herkes için kaldırılır. “Kaldırılan belgeler”den geri alınabilir.",
    sharedDeleted: "“{0}” ortak kütüphaneden kaldırıldı (dosyası yerinde duruyor).",
    admRemoved: "Kaldırılan belgeler", admRemovedHint: "Geri alınan belge, klasörü yeniden taranarak tekrar indekslenir.",
    admRemovedNone: "Kaldırılan belge yok.", restore: "Geri al", restoring: "Belge geri alınıyor",
    traceHint: "Bu oturumdaki sorular. Her sorunun altında modelin düşünmesi ve aradığı belgeler açılır-kapanır bölümlerde durur; sohbette gösterilmez.",
    traceNone: "Bu oturumda henüz soru sorulmadı.", traceThinking: "Düşünme", traceNoThinking: "Bu soruda düşünme metni yok (düşünme kapalıydı ya da sunucu göndermedi).",
    traceSearches: "Aranan belgeler", traceTools: "Aramalar", traceSources: "Modele verilen kaynaklar", traceCited: "atıf yapıldı",
    traceRunning: "cevaplanıyor…",
    usageHint: "Her soru, soranın Windows kullanıcı adı, sorusu, süresi ve harcanan token sayısıyla bu klasörde kullanıcı başına bir CSV dosyasına yazılır (Excel: ';' ayraçlı). Cevap metni yazılmaz.",
    usageEnabled: "Kullanım günlüğünü tut", usageDir: "Günlük klasörü (boş: bu bilgisayardaki ayarlar klasörü; ağ klasörü olabilir)",
    openFolder: "Klasörü aç", usageMe: "Bu bilgisayar: {0} @ {1} → {2}", usageSaved: "Kaydedildi.",
    usageUser: "Kullanıcı", usageQuestions: "Soru", usageTokens: "Toplam token", usageAvg: "Soru başına ortalama",
    usageTokensHint: "Token: modellerin bir soru için ürettiği metin, düşünme dahil. Cevabın altındaki \"Süre\" dökümündeki toplamla aynıdır.",
    usageLast: "Son soru", usageNone: "Henüz kayıt yok.", usageError: "Günlük klasörüne yazılamadı ({0}); kayıtlar yerel klasöre yazılıyor.",
  },
  en: {
    newChat: "New chat", library: "Library", settings: "Settings", sources: "Sources",
    sourcesHint: "With nothing selected, all sources are searched. A standard named in the question (DDR5, PCIe 4.0, ARINC 429 …) hard-restricts the search to that standard.",
    addDocs: "Add documents", collection: "Collection (folder)", chooseFiles: "Choose files…", reindex: "Re-index",
    emptyTitle: "Ask the standards", emptyText: "Answers come only from the loaded documents; every statement is tied to its source with an [n] citation, and numbers and claims are checked against the sources before you see the answer.",
    ask: "Ask", tabSource: "Source", viewerEmpty: "Click an [n] citation or a document.",
    answering: "Answering", thinking: "Thorough model: thinking mode",
    thinkingControl: "Thinking control", tools: "Tool calling", judge: "Independent judge (separate LLM check per claim)",
    regenerate: "Correct failed statements once (only those sentences are rewritten)", failedClaims: "Unverifiable claims", strip: "Remove", flag: "Flag",
    visionEnabled: "VLM table extraction and page images", cancel: "Cancel", save: "Save", close: "Close",
    currentLibrary: "Open library", libraryHint: "A library folder holds sources/<collection>/*.pdf + index.sqlite + cache/. One person indexes; others open a copy or a published version on a network share read-only.",
    libraryFolder: "Library folder", openReadOnly: "Open read-only (shared library)", openLibrary: "Open",
    publishTo: "Publish to folder (e.g. a network share)", publish: "Publish", rebuild: "Full rebuild",
    reasoning: "Model reasoning", copy: "Copy", copied: "Copied ✓",
    placeholder: "Type your question (English or Turkish)… Enter: send, Shift+Enter: new line",
    stPlanning: "Analysing the question and searching…", stAnswering: "Writing the answer…", stVerifying: "Checking statements against the sources…", stLocating: "Finding the quotations on the page…",
    stRegenerating: "{0} statement(s) failed verification, correcting…", stNoTools: "The server does not support tool calls; continuing without tools.",
    stAnsweringAgain: "The model stopped without an answer; asking again without thinking…", stContextFull: "The tool results do not fit the model's context; answering from the first sources…",
    scopeEntity: "scope: {0} (named in the question)", scopeUser: "scope: selected buckets / documents", scopeDomain: "collection: {0}", scopeAll: "scope: whole library",
    thinkingOn: "thinking on", searchAs: "search",
    stop: "Stop", stopTitle: "Stop the answer (the request to the model is cancelled too)", stopping: "Stopping…",
    stoppedNote: "Stopped. The draft was not verified and is not used as an answer.", elapsed: "Elapsed: {0}",
    durSec: "{0} s", durMin: "{0} min {1} s", timingShow: "Time: {0}", timingTitle: "Show where the time went", timingFast: " · Fast",
    tPlan: "Question analysis (planner)", tSearch: "Search (keyword, semantic, reranking)",
    tFigures: "Figure pages (vision model)", tGenerate: "Writing the answer ({0} model calls)", tGenerateThink: "Writing the answer ({0} model calls, thinking on)",
    tTools: "— of which {0} tool calls", tVerify: "Verification (independent judge)", tRegenerate: "Correcting failed statements",
    tLocate: "Evidence location", tTotal: "Total", tCalls: "Model calls",
    cStage_plan: "planner", cStage_answer: "answer", cStage_judge: "judge", cStage_regenerate: "correction", cStage_quote: "quotation", cStage_figure: "vision model", cStage_tools: "tools", cStage_other: "other",
    cLine: "{0}: {1} calls, {2} — {3} tokens{4}{7}{5}{6}", cPrompt: ", prompt {0} tokens", cCached: " ({0} from cache)", cTotal: "Total: {0} tokens (thinking included)", cThink: " (thinking {0})", cSpeed: ", {0} tokens/s", cFirst: ", first token at most {0}",
    notifySetting: "Show a Windows notification when an answer is ready while the window is minimized, hidden or behind",
    advToolRounds: "Maximum tool rounds (each round is a separate model call; fewer rounds are faster)",
    vSupported: "✓ All {0} statements of the answer were verified against the sources (number/citation check and independent judge).",
    vCorrected: "✓ The remaining {0} statements were verified; {1} unverifiable statement(s) were removed.",
    vFigure: "◫ {0} statement(s) were only read from a figure on the page (marked “read from the figure”): no text states them, so they cannot be verified. Click the citation and look at the figure yourself.",
    vFigureOthers: "The other {0} statement(s) were verified against the text.", figRelated: "Related figures", figName: "Figure {0}",
    advFigures: "Show statements read only from a figure, marked as such (off: they are removed from the answer)",
    vWarning: "⚠ {0} statement(s) could not be verified (marked ⚠) — not established facts; check the original page.",
    vNotFound: "The loaded documents do not answer this question.",
    vUnverified: "⚠ Verification could not be completed; unverified statements are not shown as the answer.",
    vNotChecked: "Verification not applied (switched off in Settings): statements were not checked against the sources.",
    vNotCheckedJudge: "Independent judge switched off: statements passed only the number/citation check and are not semantically verified.",
    vLibrary: "This list comes from the program's own records; no model was asked.",
    vClarify: "Clarification needed: the answer depends on a condition the question does not state. This is not a “not found” result; once you specify it, the answer comes from the sources.",
    clarifySend: "Send answer", dontKnow: "I don't know", pendingNote: "Your next message will be merged as a reply to: “{0}”",
    pendingCancel: "Cancel", mergedAs: "question: “{0}”", carried: "from the conversation: {0}",
    gapsTitle: "Missing standards", gapsHint: "Standards the documents send the reader to (“… tested per JESD22-A114”) that are not in the library; those referred to by most documents first. A hint which document to add next.",
    gapsNone: "No reference to a standard that is not loaded was found.", gapsLine: "in {0} document(s), {1} place(s)",
    qualityReport: "Indexing quality report", qShowAll: "Also show documents without problems",
    qualityHint: "This report describes what indexing did (processed/skipped documents, VLM pages, table and row verification). It is not a measure of answer accuracy; every ratio states its denominator.",
    qNone: "No quality records yet.", qUnavailable: "No quality information in this library (an index created by an older version, opened read-only).",
    qLastRun: "Last indexing", qRuns: "Earlier runs", qKind_sync: "add/sync", qKind_rescan: "rescan", qKind_folder: "folder added",
    qKind_upload: "upload", qKind_add: "files added", qKind_retry: "retry", qKind_ingest: "indexing",
    qRun_done: "finished", qRun_done_with_errors: "finished with errors", qRun_running: "running", qRun_interrupted: "interrupted", qRun_failed: "ended with an error",
    qDocsLine: "Documents: {0} processed ({1} new, {2} updated) · {3} skipped as unchanged · {4} reused (moved/copies) · {5} partially processed · {6} failed · {7} unreachable · {8} source missing",
    qVlmOff: "The vision model (VLM) was off for this run: tables were read from the PDF text layer only, no cell-level table verification was done.",
    qVlmLine: "VLM: {1} pages examined in {0} documents ({2} from the cache) — tables on {3} pages, {4} pages examined without a table, VLM failed on {5} pages. {6} pages had no table signal (table caption, PDF table or aligned columns) or scored below the threshold (not examined), {7} pages were not examined because of the page limit.",
    qTablesLine: "Tables: {0} extracted · {1} matched the PDF text cell by cell · {2} did not (the original PDF text is the evidence, the VLM version is search-only).",
    qRowsLine: "Parameter rows: {0}/{1} verified{2} — denominator: rows extracted by the VLM. The {3} unverified rows are not used in answers.",
    qStages: "Stage failures: read {0} · parse {1} · embedding {2} · index write {3} · other {4}", qEmb: "Embedding: {0} chunks sent, {1} unchanged chunks kept their vector.",
    qUnreachableFolders: "Unreachable folders: {0}",
    qRetryTitle: "Retry failed operations", qRetryNone: "Nothing failed that could be retried.",
    qRetryScope: "{0} documents will be retried: {1} only their failed VLM pages ({2} pages; successful pages from the cache, unchanged chunks keep their vectors), {3} processed again as a whole.",
    qRetryFolders: "{0} unreachable folder(s) will be scanned again.", qRetryKeep: "A failed retry never deletes the existing index; a retry with a worse result is not written.",
    qRetryRunning: "Retrying", qRetryDone: "Retry: {0}",
    qRes_ok: "done", qRes_partial: "still partial", qRes_failed: "failed again (existing index kept)", qRes_kept_existing: "not better, existing index kept", qRes_file_missing: "source file missing",
    qSt_ok: "no problems", qSt_partial: "partially processed", qSt_failed: "failed", qSt_none: "no quality info",
    qNoRecord: "No quality information: this document was indexed before the report existed. Nothing is guessed; the information appears once it is processed again.",
    qProcessed: "last processed: {0}", qNeeds: "needs reprocessing", qKept: "The earlier index is kept and used in answers (last success: {0}).", qNotIndexed: "This document was never indexed; it is not used in answers.",
    qMissingFile: "Source file not found: the document is excluded from answers (its index is kept).",
    qVlmDoc: "VLM: {0} pages examined — {1} with tables, {2} without, {3} failed; {4} pages below the filter, {5} over the limit.",
    qVlmDocOff: "VLM was off: tables from the PDF text only.", qVlmDocNotPdf: "Not a PDF: no VLM table extraction.",
    qTablesDoc: "Tables: {0} ({1} matched) · rows {2}/{3} verified.", qRetried: "Last retry: {0}.",
    qGoto: "Go to page", qAction: "Suggested:",
    qi_vlm_failed: "Page {page}: VLM table extraction failed ({detail}).", qa_vlm_failed: "Check the vision model server and retry.", qa_vlm_cut: "Raise vision.max_tokens and retry.",
    qi_metadata_failed: "Document info (standard/revision) could not be read by the model; taken from the file name and front pages ({detail}).", qa_metadata_failed: "Retry when the model server is reachable.",
    qi_no_text: "No text could be extracted (scanned PDF?).", qa_no_text: "If the pages are pictures no text could be read on, add a better copy of the document. This one is not searched.",
    qi_ocr_pages: "{count} scanned page(s) were read from the picture (OCR; {total} pages in all).", qa_ocr_pages: "Check the values on the page's picture for answers resting on them; [?] is a number that could not be read.",
    qi_ocr_doubtful: "{count} number(s) on scanned pages could not be read for certain and stand as [?] (page {pages}).", qa_ocr_doubtful: "They are not searched and verify no answer; look at the page if needed.",
    qi_ocr_foreign: "Another program read the text of {count} scanned page(s) (page {pages}); that text is used.", qa_ocr_foreign: "A digit may be wrong; check values resting on these pages.",
    qi_ocr_pictures: "Writing or a table inside a picture was read by OCR on {count} page(s) (page {pages}).", qa_ocr_pictures: "Answers resting on it say so; check the values on the page.",
    qi_garbled: "The text layer of {count} page(s) is nonsense characters (page {pages}).", qa_garbled: "Export the PDF again, or turn OCR on and rescan. These pages are not searched.",
    qi_cut_off: "The end of the file is missing: an unfinished download or copy.", qa_cut_off: "Download or copy the file again, then rescan.",
    qi_pages_unread: "No text was found on {count} page(s) (pictures): {pages}.", qa_pages_unread: "If they hold information it is not searched; look at the pages.",
    qi_vlm_disabled: "VLM was off: tables were read from the PDF text only.", qa_vlm_disabled: "Enable the vision model in Settings and rescan to verify tables.",
    qi_vlm_over_limit: "{count} table-like pages were not examined because of the per-document page limit.", qa_vlm_over_limit: "Raise vision.max_pages_per_doc and rescan.",
    qi_table_not_grounded: "Page {page}, {table}: the table could not be matched to the PDF text cell by cell ({status}); the original PDF text is the evidence, the VLM version is search-only.", qa_table_not_grounded: "Check the page.",
    qi_rows_unverified: "Page {page}, {table}: {count}/{total} parameter rows could not be verified; they are not used in answers.", qa_rows_unverified: "Check the page.",
    qi_table_match_uncertain: "Page {page}, {table}: the VLM table could not be matched to a PDF table reliably; the original is kept.", qa_table_match_uncertain: "",
    qi_read_failed: "The file could not be read ({detail}).", qa_read_failed: "Check that the file is not open/locked and readable, then retry.",
    qi_password: "The file is protected by a password and could not be opened.", qa_password: "Save a copy without the password in the folder, then rescan.",
    qi_parse_failed: "The file could not be parsed ({detail}).", qa_parse_failed: "Check that the file is not damaged (save/download it again), then retry.",
    qi_embedding_failed: "The embedding service failed ({detail}).", qa_embedding_failed: "Check the embedding server and retry.",
    qi_index_write_failed: "The index could not be written ({detail}).", qa_index_write_failed: "Check disk space and write permission, then retry.",
    qi_other_failed: "Could not be processed ({detail}).", qa_other_failed: "Retry; if it keeps failing, see the log.",
    qStage_read: "read", qStage_parse: "parse", qStage_embedding: "embedding", qStage_index_write: "index write", qStage_other: "other", qStage_vlm: "VLM", qStage_metadata: "document info",
    qOpenReport: "Quality report",
    vRegenerated: "Failed statements were corrected once; the other sentences were left as they were.",
    judgeDone: "independent judge completed", judgeFailed: "independent judge NOT completed", judgeOff: "independent judge off", judgeNone: "judge not needed",
    judgeRetried: "the judge was asked again for {0} statement(s) and completed",
    judgeCut: "The judge's reply was cut off at its {0}-token limit.",
    judgeCutThinking: "The judge spent {1} of its {0}-token limit thinking and its reply was cut off: the model server did not turn thinking off (Admin › Settings › Answering › Thinking control).",
    rc_invalid_citation: "Cites a source that does not exist: {sources}.",
    rc_no_citation: "No citation: a technical statement must cite the source it comes from.",
    rc_no_citation_inf: "No citation: an engineering inference must cite the sources its premises come from.",
    rc_unverified_source: "Cites only an unverified extraction ({sources}); not usable as evidence.",
    rc_calc_input_unsourced: "Calculation [{source}] uses input(s) found in no source: {values}.",
    rc_calc_no_input: "Calculation [{source}] has no input taken from a source.",
    rc_value_unverified_extraction: "Value '{value}' appears only in an unverified extraction.",
    rc_value_image_only: "Value '{value}' appears only in a reading of the page image, not in the PDF text layer.",
    rc_value_not_found: "Value '{value}' was not found in the cited sources.",
    rc_value_elsewhere: "Value '{value}' is not in the cited sources; it appears in {elsewhere} (wrong citation).",
    rc_number_unverified_extraction: "Number '{value}' appears only in an unverified extraction.",
    rc_number_not_found: "Number '{value}' was not found in the cited sources.",
    rc_user_value_as_documented: "A value given by the user in the question is presented as documented; say it is the user's input / an assumption.",
    rc_judge_unsupported: "Independent checker: the cited sources do not support this statement.",
    rc_value_other_parameter: "the source gives '{value}' for {found}, not for {symbol}", rc_value_other_column: "The source gives '{value}' as {found}, not as {column}.",
    rc_read_from_figure: "Not stated by the text; read from the figure on the page.",
    rc_judge_partial: "Independent checker: the sources support the statement only partly.",
    rc_judge_no_verdict: "The checker returned no valid verdict for this statement (technical problem; the statement was not found wrong, it could not be verified).",
    rc_judge_error: "The checker could not be reached or its reply was incomplete (technical problem; the statement was not found wrong, it could not be verified).",
    rc_judge_cut_off: "The checker's reply was cut off at its {tokens}-token limit (technical problem; the statement was not found wrong, it could not be verified).",
    rc_judge_cut_off_thinking: "The checker spent {thinking} of its {tokens}-token limit thinking and its reply was cut off; the model server did not turn thinking off (technical problem; the statement was not found wrong, it could not be verified).",
    refTable: "referenced Table {0}", refSection: "referenced Section {0}",
    stSearchingMore: "Not found directly — searching for the standard's governing requirement…",
    rcDetail: "reason: {0}", rcTechnical: "technical detail: {0}",
    citeFixed: "citation repaired: {0} added ({1} appears in that source)", vCiteFixed: "citation repaired in {0} statement(s)",
    evaluation: "Evaluation", advanced: "Advanced", general: "General", admSettings: "Settings",
    adminSettingsHint: "Answering, advanced settings, connection security, vision model, embedding and reranker: Admin › Settings.",
    adminSettingsIntro: "Admin settings: the vision, embedding and reranker servers, answering, advanced settings and connection security. The shared API key and the chat model are in the Settings window.",
    advMaxTokens: "Length limit of an answer (tokens)", advThinkTokens: "Extra room for thinking (tokens; added to the limit while the model thinks)",
    admBackups: "Copies", admBackupsHint: "Before the library is changed its index is copied, at most once a day; the last two copies are kept. If the index is damaged you can go back to one; the documents themselves are not affected.",
    admBackupsNone: "No copy yet. The first is made with the next rescan.", backupNow: "Copy now", backupMaking: "Copying…", backupMade: "The copy was made.",
    backupNotMade: "No copy was made: the library is empty or the disk is too full.", backupLine: "{0} documents · {1} MB", backupRestoreTitle: "Go back to a copy",
    backupRestoreText: "The library goes back to its state of {0}. Documents added after that are processed again by the next “Rescan”. The present index is not deleted but kept under another name.",
    backupRestoring: "Going back to the copy…", backupRestored: "The copy is in use. The former index is kept as {0}. Now click “Rescan”.",
    err_index_damaged: "The library's index file is damaged and cannot be read.", damagedAdmin: "Go back to a copy in Admin › Shared library › Copies.", damagedUser: "Tell your administrator; your documents and conversations are not affected.",
    newerLibrary: "This library was prepared by a later version ({0}); yours is {1}. Ask your administrator for the new version.",
    libraryNewer: "Changing this library needs version {0} or later; yours is {1}. You can ask questions, but update the app to index.",
    libraryBusy: "The shared library is being written by {0} ({1}) now, since {2}. Two people writing at once could damage the index. Try again when they are done.",
    rebuildNote: "“Full rebuild” is ticked: all documents ({0}), unchanged ones included, are processed from scratch. This can take long.",
    advContext: "Model context length (tokens)", ctxInfo: "server reports: {0} · used: {1}",
    ctxUnknown: "the server does not report its context length; this value is used",
    advJudgeBatch: "Checker: statements per request (max)", advRepair: "Repair wrong citations (value found in another given source)",
    advQuotes: "Ask the model for the source's own sentence when a quotation was not found (marked only when the source has it word for word)",
    advSearchMore: "Before a \"not found\" answer, let the model search once more for the governing requirement",
    advRefs: "Table / section references to follow (0 = off)", advPageScore: "VLM table page threshold", advMaxPages: "Max VLM pages per document",
    advTopK: "Passages given to the model (top k)", advRerankCand: "Candidates sent to the reranker",
    advBm25K: "Keyword search candidates (BM25 top k)", advDenseK: "Vector search candidates (dense top k)",
    advTopKHint: "Top k: the most passages given to the model per question (default 8, 1–30). Passages are given as far as they fit the context budget (60% of the context length); the rest are left out. The candidate counts (default BM25 50, vector 50, reranker 40) set how widely the search looks: larger is slower. The reranker candidates cannot be fewer than top k.",
    topKCandErr: "The reranker candidates ({0}) cannot be fewer than the passages given to the model (top k = {1}).",
    judgeOffHint: "Judge off: statements pass only the number/unit and citation checks and are not checked for meaning. Answers come faster, but a statement the sources do not support may go unnoticed; the answer's verification box says so.",
    advHint: "A context length larger than the server reports is capped at the server's value. Changing the VLM threshold or page limit re-processes documents on the next scan (pages read before come from the cache).",
    fbUp: "Correct / helpful", fbDown: "Wrong or incomplete — add a correction", fbSaved: "feedback saved", fbSent: "saved, and sent to your administrator",
    fbTitle: "Feedback on the answer",
    fbHint: "Add the correct value and where it is written if you know it; otherwise leave the fields empty. Nothing is written into the library; corrections count as verified only after an engineer checks them against the document.",
    fbLocal: "Feedback is kept only on this computer, in your user folder.",
    fbValue: "Correct value", fbUnit: "Unit", fbParameter: "Parameter", fbDocument: "Document (name or number)", fbPage: "Page (PDF page no.)",
    fbNote: "Note", fbUnanswerable: "The library's documents do not answer this question (it should not have answered)", fbSend: "Send",
    fbHeading: "Answer feedback", fbSummary: "{0} entries: {1} 👍, {2} 👎 ({3} with the correct value) — {4} candidate evaluation items",
    fbExport: "Export candidate items (.yaml)", fbList: "Recent entries", fbNone: "No feedback yet.", fbDelete: "Delete",
    evalHint: "Runs a question set against the current library in the background; the window stays usable. The example set and items from feedback are not a benchmark until an expert verifies them; results are indicative. Every rate shows its numerator/denominator; a rate with denominator 0 was not measured.",
    evalSetBundled: "Example question set ({0} questions, draft)", evalSetFeedback: "Candidate items from feedback ({0})", evalSetLibrary: "Automatic questions from the library's own tables ({0} available)",
    evalLibraryLimit: "How many", evalLibraryHint: "Makes value questions whose answer is a table value that was checked against the cell on the page while indexing; no model is used and the same library always gives the same questions. Run it before and after changing a setting and compare. It measures value questions only: not values the indexing missed, nor rules or design questions, and it does not replace questions checked by an expert.", evalSetCustom: "My own question file (.yaml)",
    evalRetrievalOnly: "Retrieval only (recall@k / MRR, no model answers)", evalRun: "Run", evalStop: "Stop",
    evalRunning: "{0}/{1} questions", evalDone: "Finished — report saved", evalCancelled: "Stopped (no report saved)",
    evalFailed: "Failed: {0}", evalNoFile: "Choose a .yaml file.", evalHistory: "Previous reports", evalNoReports: "No saved reports.",
    evalSetExpert: "Expert questions ({0} approved, {1} drafts waiting)", exCount: "New drafts", exMake: "Draft questions", exReview: "Review the drafts", exOpen: "Open the page",
    exHint: "The model drafts questions from the rules in the documents; you look at the page and approve, correct or delete them. Only what you approve is measured. Personal documents are not used.",
    exQuestion: "Question", exKeywords: "What a right answer must contain (separate with ; alternatives with | : 32 | thirty-two)", exNote: "Expected answer", exPage: "Page",
    exApprove: "Right, approve", exSave: "Save", exReject: "Delete", exApproved: "✓ approved", exDraft: "draft", exNone: "No questions yet. Start with “Draft questions”.",
    exportWord: "Save the answer with its sources as a Word file", exportPdf: "Save the answer with its sources as a PDF", exportChat: "Save:",
    exportRunning: "Preparing the file…", exportDone: "The file is ready.", exportEmpty: "This conversation has no answer to save.",
    toolsBtn: "Tools", questionBox: "Your question", toolsTitle: "Tools: find a parameter, compare documents, list requirements (no waiting for a model)", toolsClose: "Back to the chat",
    toolLookup: "Find a parameter", toolCompare: "Compare documents", toolReq: "List requirements", toolFind: "Find", toolLookupPh: "Symbol or name: tRFC, VDD, response time…",
    toolLookupHint: "Searches the documents' tables and the sentences that state a value; no model is asked, the result is there at once. With documents selected at the left only those are searched. Click a row to open its page.",
    toolOld: "Older document", toolNew: "Newer document", toolDoc: "Document", toolDoCompare: "Compare", toolExcel: "Save as Excel", toolList: "List", toolMatrix: "Compliance matrix (Excel)",
    toolCompareHint: "Compares table values and “shall” sentences; no model is asked. Pictures of tables, tables without lines and rearranged tables can be missing; check on the page before use.",
    toolReqHint: "Lists the sentences with “shall”, “must”, “should” and the like word by word, with paragraph and page. Those inside pictures can be missing; compare the list with the document.",
    reqMust: "Mandatory (shall)", reqNever: "Forbidden (shall not)", reqShould: "Recommended (should)", toolSearching: "Searching…", toolComparing: "Comparing…",
    toolAsked: "Searched by the English terms: {0}",
    toolNothing: "No row or sentence gives a value for “{0}”. Try the symbol or the English name.", toolMore: "There are more results; narrow the search.", toolSentences: "In the text",
    toolSuperseded: "older revision", toolGo: "Open page {0}", toolTwoDocs: "Choose two different documents.", toolCompared: "{0} values changed, {1} the same · requirements: {2} changed, {3} added, {4} removed",
    toolChangedValues: "Changed values", toolAddedValues: "Added values", toolRemovedValues: "Removed values", toolChangedReqs: "Changed requirements",
    toolAddedReqs: "Added requirements", toolRemovedReqs: "Removed requirements", toolSections: "Headings added and removed", toolParam: "Parameter", toolColumn: "Column",
    toolSame: "No difference found in table values and requirements.", toolCut: "The first {0} lines are shown ({1} in all); Excel gets all of them.", toolReqCount: "{0} requirements found.",
    toolReqNone: "No such sentence was found in this document.", toolNoKind: "Choose at least one kind.", toolFilterPh: "Filter the list…",
    chatsNotFound: "No conversation holds these words.", chatFilter: "Search conversations…",
    shareFeedback: "Also collect the users' 👍 / 👎 and corrections in this folder (with their names; the form tells the user)",
    sharedFeedback: "Users' feedback", sharedFeedbackNone: "No feedback yet.", fbCorrection: "Correction", fbAnswer: "The answer given", fbPageShort: "p. {0}",
    fbNotInDocs: "the documents do not answer this", fbShared: "This feedback also goes to your administrator, with your name.",
    exMaking: "Writing drafts: {0}/{1}", exMade: "{0} draft(s) ready ({1} passages looked at). Unusable drafts are not shown.", exNothing: "No new draft: {0} passages were looked at, none gave a question that passed the checks.",
    evalNotBenchmark: "Not a validated benchmark: the items' expected values were not checked against your documents by an expert; the numbers are indicative.",
    evalBenchmark: "All items are expert-verified against the documents.",
    evalHead: "{0} questions ({1} answerable, {2} unanswerable), {3} errors, {4} expert-verified items",
    evalNotMeasured: "not measured", evalRetrievalNote: "retrieval only",
    m_recall: "Relevant passage in the first {0} results (recall@{0})", m_mrr: "MRR (rank of the first relevant passage)",
    m_answered_rate: "Answered", m_abstention_rate: "Not answered", m_fact_accuracy_of_answered: "Correct answer (of answered)",
    m_fact_accuracy_of_all_answerable: "Correct answer (of answerable questions)", m_wrong_answer_rate_of_answered: "Wrong answer (of answered)",
    m_wrong_answer_rate_of_all: "Wrong answer (of all questions)", m_correct_abstention_rate: "Correct abstention (unanswerable questions)",
    m_unnecessary_abstention_rate: "Unnecessary abstention (answerable questions)", m_source_accuracy: "Correct source document",
    m_page_accuracy: "Correct page", m_evidence_location_accuracy: "Correct evidence location",
    m_internal_verification_pass_rate: "Statements accepted by the internal checks (not an independent accuracy measure)", m_avg_seconds: "Average time (s)",
    evalDownload: "Download the file (edit it and load it as your own file)",
    evalSetNameBundled: "example set", evalSetNameFeedback: "from feedback", evalSetNameLibrary: "from the library's tables", evalSetNameExpert: "expert questions",
    evalCompare: "Comparison", cmpRun: "Compare", cmpBefore: "Before", cmpAfter: "After", cmpDiff: "Change",
    cmpHint: "Puts two reports side by side: what got better, what got worse, and what was different between the two runs.",
    cmpN: "{0} questions", cmpCorrect: "{0} correct", cmpPoints: "{0} points", cmpOn: "on", cmpOff: "off", cmpUnknown: "unknown",
    cmpSame: "Choose two different reports.", cmpNoCommon: "These two reports have no question in common that can be compared.",
    cmpCounts: "{0} questions in common: {1} got better, {2} got worse, {3} stayed the same.",
    cmpNewWrong: "new wrong answer", cmpNewWrongN: "{0} question(s) have a new wrong answer. Look at each of them: a wrong answer is worse than none.",
    cmpNothing: "No question's outcome changed.",
    cmpClear: "The difference is too clear to be explained by chance.",
    cmpChance: "With so few changed questions the difference may also be chance; more questions are needed to be sure.",
    cmpLeftChanged: "Not compared, the expected answer changed ({0}): {1}", cmpLeftErrors: "Not compared, failed in one of the runs ({0}): {1}",
    cmpLeftOnlyA: "Only in the earlier report ({0}): {1}", cmpLeftOnlyB: "Only in the later report ({0}): {1}",
    cmpRetrievalOnly: "One of the reports measured retrieval only, so only retrieval was compared.",
    cmpDiffs: "What was different between the two runs", cmpNoDiffs: "Version, model, settings and library are the same. Results that still changed are the model's natural variation.",
    cmpNoSetup: "At least one of the reports is from before 0.1.5: its version and settings were not recorded.",
    cmpLibrary: "The library's content changed: {0} documents, {1} passages → {2} documents, {3} passages",
    cmpMetrics: "Measures (questions in common only)", cmp_better: "better", cmp_worse: "worse",
    cmpQuestions: "Questions whose outcome changed", cmpShowSame: "Also show the {0} questions that stayed the same",
    cmpSet_version: "Application version", cmpSet_model: "Chat model", cmpSet_mode: "Answered by", cmpSet_llm_context_tokens: "Context length (tokens)",
    cmpSet_llm_thinking: "Thinking", cmpSet_llm_tools: "Tool use", cmpSet_llm_max_tool_rounds: "Tool rounds at most", cmpSet_llm_temperature: "Temperature",
    cmpSet_answer_verify: "Verification", cmpSet_answer_judge: "Independent judge", cmpSet_answer_judge_batch: "Statements per judge request",
    cmpSet_answer_regenerate: "Correcting failed statements", cmpSet_answer_repair_citations: "Citation repair", cmpSet_answer_source_quotes: "Finding quotations by the source's sentence", cmpSet_answer_figure_statements: "Showing what was read from a figure", cmpSet_answer_search_before_not_found: "Another search before 'not found'",
    cmpSet_retrieval_final_top_k: "Passages given to the model (top k)", cmpSet_retrieval_bm25_top_k: "Keyword search candidates", cmpSet_retrieval_dense_top_k: "Vector search candidates",
    cmpSet_retrieval_follow_references: "References followed", cmpSet_reranker_enabled: "Reranker", cmpSet_reranker_candidates: "Rerank candidates", cmpSet_vision_enabled: "Vision model (VLM)",
    evResults: "Questions and answers", evOnlyProblems: "Show only the problems", evAskChat: "Ask in the chat",
    evExpected: "Expected", evSystem: "System", evCited: "Cited sources", evRemoved: "Statements removed by verification",
    evFacts: "Facts", evNoAnswer: "(no answer)", evNote: "Check note", evHit: "relevant passage at rank {0}", evNoHit: "relevant passage not in the first results",
    evOk: "Correct", evWrong: "Wrong", evMiss: "No answer", evErr: "Error", evUnscored: "Not scored",
    evClarOk: "Correct: asked to clarify", evClarUnexpected: "Asked to clarify", evAbstainOk: "Correct: said not found",
    evAnsweredBad: "Wrong: answered", evRetrOk: "Found", evRetrBad: "Not found",
    evFactRes_correct: "correct", evFactRes_conflict: "different / conflicting", evFactRes_absent: "not in the answer",
    evKind_value: "value", evKind_design: "design", evKind_condition: "condition", evKind_comparison: "comparison",
    evKind_unanswerable: "unanswerable", evAnswerable: "the library should not answer", evClarify: "should ask to clarify",
    evDoc: "document", evPages: "page", evKeywords: "must contain", evSeconds: "{0} s",
    m_clarification_rate: "Asked to clarify (condition questions)", m_unexpected_clarification_rate: "Unneeded clarification (other questions)",
    removedList: "Removed / flagged statements", claimDetails: "Statement details", usesUser: "uses user input", usesCalc: "uses a calculation",
    st_supported: "supported", st_unsupported: "unsupported", st_unverified: "unverified", st_not_checked: "not applied", st_figure: "read from the figure",
    prev: "‹ Prev", next: "Next ›", zoom: "Zoom", zoomIn: "Zoom in", zoomOut: "Zoom out", openOriginal: "Open original file",
    inspectText: "Inspect source text", noPageImage: "This source is not a PDF, so there is no page image.",
    docGone: "The document this answer rests on is no longer in the library, or its file was replaced; another document's page is not shown instead. The text the answer rests on is below.",
    pageUnavailable: "The page cannot be shown: the source file is missing, moved or unreadable.",
    highlight: "Highlight", openShort: "Open original", prevEv: "‹ Previous evidence", nextEv: "Next evidence ›", printed: "printed", verifStatus: "Verification", locStatus: "Location",
    loc_located: "evidence marked on the page", loc_partial: "part of the evidence marked",
    loc_not_located: "Source page found; the exact location could not be matched.", loc_ambiguous: "Source page found; the exact location could not be matched (the text occurs in several places).",
    loc_no_text_layer: "This page has no text layer (possibly scanned); no location can be shown.",
    loc_legacy_index: "This document was indexed by an older version; for highlights use Library > 'Build location data'.",
    loc_not_pdf: "Not a PDF: the evidence is marked in the text below.", loc_none: "No location for this source (not cited in the answer).",
    locShort_not_located: "Location not matched", locShort_ambiguous: "Location ambiguous", locShort_no_text_layer: "No text layer",
    locShort_legacy_index: "Old index: no location", locQuoteShort: "Sentence named by the model",
    locQuote: "The place of this statement in the source was not found by its numbers and terms alone; the model named the sentence it rests on. The marked sentence stands in the source word for word; read for yourself whether it supports the statement.",
    locWhy: "Why: {0}", claimLoc: "[{0}] {1}",
    locWhy_no_support_numbers: "the statement's numbers are not in this source's text.",
    locWhy_no_support_terms: "no sentence of the source shares a number or a technical term with the statement (e.g. a Turkish statement, an English source).",
    locWhy_tie: "several sentences or table rows of the source carry the statement equally well; none was chosen.",
    locWhy_low_match: "the chosen source sentence matches the page's text layer by {0}% at most (80% needed).",
    locWhy_low_match_page: "the chosen source sentence matches the page's text layer by {0}% at most (80% needed; nearest: page {1}).",
    locWhy_repeated: "the chosen source sentence occurs in {0} places on page {1}.",
    locWhy_cell_value_missing: "the table value '{0}' is not in the page's text layer.",
    locWhy_cell_row_missing: "the value '{0}' is on the page, but not next to its row label.",
    locWhy_cell_header_missing: "the value '{0}' was found in its row, but no matching column header is above it.",
    locWhy_cell_conflict: "the value '{0}' is in its row, but under another column header.",
    locWhy_cell_ambiguous: "the value '{0}' fits more than one cell by its row and column.",
    locWhy_value_repeated: "'{0}' is printed in more than one place on the page.",
    locWhy_param_no_position: "the index has no cell positions for this parameter row (its table may not have been verified cell by cell).",
    locWhy_figure_only: "the statement was read from the figure on the page; there is no text to mark. Look at the figure.",
    locWhy_no_page: "the index has no word positions for the cited page.",
    locWhy_no_document: "the document is no longer in the library.",
    locWhy_error: "locating failed ({0}).",
    loc_calc: "A calculated result is not in any PDF; its inputs and their sources:", loc_user: "User input — values taken from the question, not a document.",
    locNote: "The highlight shows where the evidence is on the page; whether the statement is right is given by its 'Verification' status.",
    role_value: "value", role_label: "parameter", role_header: "column header", role_unit: "unit", role_condition: "condition", role_footnote: "footnote", role_text: "text", role_row: "table row", role_figure: "figure",
    inputs: "Inputs", noSource: "no source", draftProgress: "Writing a draft — not verified yet", showDraft: "Show draft (unverified)",
    legacyNotice: "{0} document(s) use an older index format: PDF highlights and cell-level table checks need a migration.",
    migrate: "Build location data (quick migration)", legacyTag: "legacy index", userKind: "user input",
    scopeMissing: "not loaded: {0}",
    toggleLeft: "Show/hide the sources panel", collapseLeft: "Collapse panel", toggleRight: "Source panel", hideRight: "Hide the source panel",
    splitter: "Drag, or use ← →, to resize the source panel",
    addFolder: "Add document folder", rescan: "Rescan", filterPh: "Filter documents or buckets…",
    scopeLine: "Scope: {0}", scopeLibrary: "whole library", scopeDocsN: "{0} document(s)", clearScope: "Clear",
    generalBucket: "General (top folder)", docsShort: "docs", missingNotice: "{0} document(s) have no source file any more; they are not used in answers.",
    showMissing: "List", purgeMissing: "Remove from index", confirmPurge: "Remove the {0} document(s) without a source file from the index? (Your files are not touched.)",
    missingTag: "source missing", jobLog: "Detailed log", indexNow: "Index", reindexAll: "Rescan everything",
    folderPrompt: "Path of the document folder:", folderTitle: "Document folder: {0}", rescanTitle: "Rescan",
    folderIntro: "Documents are read where they are; nothing is written into the folder and no file is moved or renamed.",
    colBucket: "Bucket", colDocs: "Docs", colFolders: "Sub-folders", totalDocs: "{0} supported document(s) in total",
    unsupportedN: "{0} unsupported file(s) will be skipped", emptyDirsN: "{0} empty folder(s)", linksN: "{0} link(s)/junction(s) not followed",
    unreadableN: "{0} unreadable item(s)", notReachable: "The folder is not reachable: {0}", nothingFound: "No supported document found.",
    planTitle: "What will happen", act_new: "new", act_changed: "changed", act_settings: "re-processed (settings changed)", act_check: "a quick look for scanned or unreadable pages", act_moved: "moved (index reused)",
    act_duplicate: "copy (index reused)", act_touched: "same content", act_restored: "back again", act_unchanged: "unchanged",
    act_missing: "source deleted", act_unreachable: "unreachable (left as is)", apiNote: "Only new or changed documents are sent to the model APIs.",
    jobScan: "Scanning…", jobIndex: "Indexing", jobDoneTitle: "Indexing finished", jobFailedTitle: "Indexing finished with errors",
    jobErrors: "{0} error(s)", reportLine: "{0} new, {1} updated, {2} unchanged, {3} reused, {4} missing, {5} unreachable, {6} failed",
    relPath: "Location",

    page: "Page", pages: "pages", chunks: "chunks", superseded: "superseded", toc: "Contents", noToc: "This document has no outline.",
    readOnly: "read-only", docs: "documents", params: "parameters", modelsLoad: "Load models", test: "Test",
    sameAsChat: "Same as chat model", baseUrl: "API base URL (…/v1)", apiKey: "Shared API key", model: "Model",
    apiKeyHint: "One key: it is sent to every model server (chat/vLLM, vision, embedding and reranker).",
    keyLocked: "Locked: unlock to change it", keyUnlocked: "Unlocked: type the new key and save (click to lock again)",
    keyFromOrg: "The key comes from the organization settings.", keyOwn: "The key was changed on this computer; it is used instead of the organization's.",
    keyUseOrg: "Use the organization's key", keyUsedOrg: "Back to the organization's key.",
    orgIncludeKey: "Also write the shared API key into the organization settings",
    orgIncludeKeyHint: "The key is written to the file in plain text: anyone who can read the folder can see it. Give read access to the folder only to the people who use the app.",
    orgKeyOpen: "⚠ These groups can read the file that holds the key: {0}. So nearly everyone on the network can see it. Ask IT to give read permission on the folder only to the group that uses the app, or untick the box (users then enter the key once themselves).",
    orgKeyOpenUnknown: "The read permissions of the file that holds the key could not be found out; ask your IT who can read the folder.",
    rd_everyone: "Everyone", rd_authenticated: "Authenticated Users (everyone signed in)", rd_users: "Users (all users)", rd_domain_users: "Domain Users (all users of the company)",
    orgKeyIncluded: "The shared API key was written too; users use it without entering it.", orgKeyMissing: "There is no API key to save; no key was written.",
    replyForm_enforced: "Judge reply form: enforced by the server (a verdict can only be written in the expected form).",
    replyForm_ignored: "Judge reply form: the server accepts it but does not apply it; verdicts are checked afterwards as before.",
    replyForm_refused: "Judge reply form: not supported by the server; verdicts are checked afterwards as before.",
    orgKeyRemoved: "The shared API key was taken out of the organization settings: users enter their own key.",
    adminLocked: "You have no Admin rights. Ask your administrator for access.",
    orgAdmins: "User names with Admin rights (one per line)",
    orgAdminsHint: "Left empty, everyone can use Admin. The domain part and letter case do not matter (COMPANY\\ahmet = ahmet). The Settings window stays open to everyone.",
    orgAdminsMe: "Your user name: {0}",
    orgSelfNotListed: "Your own user name ({0}) is not in the list: saved like this, you could not open Admin either. Add your name to the list.",
    orgAdminsSaved: "Admin rights: {0}.", orgAdminsEveryone: "Admin rights: everyone (the list is empty).",
    svc_llm: "Chat model — Thorough", svc_llm_fast: "Chat model — Fast", svc_vision: "Vision model (VLM)", svc_embedding: "Embedding", svc_reranker: "Reranker",
    fastHint: "Used when “Fast” is chosen in the chat: planning the question, the answer, the judge and citation repair. No model: the chat offers no choice. No server: the thorough model's server.",
    fastSameServer: "(empty: the thorough model's server)", fastThinking: "Fast model: thinking mode",
    fastThinkingControl: "Fast model: thinking control", sameAsDeep: "Same as the thorough model",
    modeDeep: "Thorough", modeFast: "Fast", modeTitle: "Model answering this question: {0}", tModel: "Model", evalMode: "Answering model",
    enabled: "enabled", notOnServer: "(not on server)", savedSettings: "Settings saved.", noModels: "Could not load models",
    errorPrefix: "Error", needToken: "This server requires an API token:",
    themeSetting: "Theme", themeDark: "Dark", themeLight: "Light", themeHint: "Applied at once; remembered for you on this computer.",
    pStatusTitle: "Indexing status of personal files", pStatusRefresh: "Refresh",
    pStatusHint: "Every document in the personal folder and the linked folders: whether it is indexed, when, and which pieces it was split into. Waiting files are processed with Sources › Personal › “Re-index”.",
    pStatusNone: "No personal files yet. Add files or a folder under Sources › Personal.",
    pStatusSummary: "{0} document(s): {1} indexed, {2} partly, {3} waiting, {4} failed, {5} file missing.",
    pStatusRunning: "Indexing is running; the list updates when it ends.",
    pStatusUnreachable: "Linked folder(s) not reachable: {0}. Their documents are left as they are.",
    pColStatus: "Status", pColDoc: "Document", pColDate: "Indexed", pColContent: "Content",
    pst_indexed: "Indexed", pst_partial: "Partly", pst_pending: "Waiting", pst_failed: "Failed", pst_missing: "File missing",
    pr_new: "New file, not indexed yet.", pr_changed: "The file changed after it was indexed; its new version is not indexed yet (the previous one is searched).",
    pr_settings: "Indexing settings changed; it is processed again at the next indexing.", pr_restored: "The file is back; it is used again at the next indexing.",
    pr_failed_kept: "The last indexing failed; its previous index is used ({0}).", pr_failed_new: "Could not be indexed; not used in answers.",
    pr_partial: "Indexed, but some steps did not complete (see details).", pr_missing: "The file is not in its folder; not used in answers.",
    pr_unreachable: "Its folder cannot be reached now; the document is left as it is.",
    pContent: "{0} page(s) · {1} piece(s)", pTables: "{0} table(s) ({1} verified)", pParams: "{0} parameter row(s) ({1} verified)",
    pDetail: "Details", pDetailClose: "Close", pChunks: "Pieces: {0} of {1}", pMore: "More pieces",
    pChunkMeta: "#{0} · p. {1} · {2}", pChunkSearchOnly: "search only (a table reading that did not match the PDF text)",
    pChunkTable: "table", pNoChunks: "This document has no pieces in the index.", pStandard: "Standard: {0}",
    err_memory: "This computer does not have enough free memory: the library's search data could not be loaded. Close other programs and ask again; if it persists, quit the app (right-click the icon › Quit) and start it again.",
    err_connect: "The model server cannot be reached. Check the network and the server address in Settings, then try again.",
    err_tls: "The model server's certificate could not be verified. See Admin › Settings › Connection security.",
    err_timeout: "The model server did not answer in time; it may be busy. Try again a little later.",
    err_answer_cut_off: "The model could not write an answer: the length limit was used up before it began. This does not mean the documents lack the information. Ask a narrower question, or turn thinking off in Admin › Settings › Answering.",
    err_answer_empty: "The model gave an empty answer. This does not mean the documents lack the information. Ask again; if it persists, look at the model server's log.",
    err_answer_broken: "The answer broke off: the model server or the connection stopped. Ask again; if it persists, check the model server.",
    err_answer_context: "The question and its sources do not fit the model's context. Lower the model context length in Admin › Settings › Advanced, or start a new chat.",
    err_auth: "The model server refused the request (authorization). Check the API key in Settings.",
    errDetail: "Technical detail",
    newChatStarted: "New chat started.", calc: "calculation", parameter: "parameter", table: "table", pageKind: "page", unverified: "unverified extraction",
    tlsTitle: "Connection security (HTTPS certificates)",
    tlsSystem: "Trust the Windows certificate store (company CA certificates deployed by IT)",
    tlsProxy: "Use system proxy settings (leave off when the model servers are on the LAN)",
    tlsCa: "Extra CA / server certificate files (.pem, .crt, .cer — separate several with ;)",
    tlsHint: "Changes in this section apply immediately. Certificates saved with 'Trust this server' are added to this list.",
    tlsApplied: "TLS settings applied.", insecure: "Disable SSL verification (insecure — testing only)",
    trustServer: "Trust this server…", trust: "Trust", certTitle: "Certificate presented by the server",
    certSubject: "Subject", certIssuer: "Issuer", certValid: "Valid", certFp: "SHA-256 fingerprint", certNames: "Names",
    certSelf: "self-signed", certCheck: "Confirm this fingerprint with the server administrator; trust it only if it matches.",
    certAlreadyOk: "This certificate already verifies with the current settings.", trusted: "Certificate saved and trusted: {0}",
    details: "Details",
    err_tls_untrusted: "The server certificate is not trusted (self-signed, or issued by a company CA this PC does not know). Have IT install the company root CA, add the CA file in the TLS section below, or check the fingerprint and use 'Trust this server'.",
    err_tls_hostname: "The certificate was issued for a different name/IP. Use the name in the certificate in the base URL (e.g. https://vllm.company.local:8000/v1 instead of the IP).",
    err_tls_expired: "The server certificate has expired or is not yet valid (also check this PC's clock).",
    err_tls_protocol: "TLS handshake failed: the server probably speaks plain HTTP. Try http:// instead of https://.",
    err_tls_other: "TLS connection failed.", err_probe_connect: "Cannot connect: check the address/port, that the server is running and the firewall.",
    err_model: "The selected model is not served here.",
    published: "Published: {0}", opened: "Library opened.", pickFolderPrompt: "Folder path:",
    admin: "Admin", admShared: "Shared library", admTrace: "Thinking and searches", admUsage: "Usage log",
    admSharedSource: "Where the shared library files come from",
    admSharedHint: "Shared documents are read from this library and the document folders below. Personal files are not here: they stay in each user's own folder.",
    rootsLibrary: "The library's own folder", rootsNone: "No document folder added yet.", rootsDocs: "{0} documents",
    rootsBuckets: "Buckets", sharedGroup: "Shared", personalGroup: "Personal", personalAdd: "Choose files…",
    personalRescan: "Index new and changed files in the personal folder and the linked folders (unchanged ones are skipped)",
    personalReindex: "Re-index", personalDir: "Folder", personalChange: "change",
    personalEmpty: "No personal files yet. The files you choose are copied into this folder and searched only in your personal index.",
    personalIndexing: "Indexing personal files", personalDirPrompt: "Folder for your personal files:",
    personalSaved: "Personal folder changed.",
    chats: "Chats", chatsClear: "Delete all", chatsNone: "No saved chats yet.", chatsTurns: "{0} questions",
    chatsHint: "Your chats are kept only on this computer, in your own settings folder; never in the shared library or the usage log.",
    chatsDelete: "Delete chat", chatsDeleteConfirm: "Delete the chat “{0}”?", chatsClearConfirm: "Delete all chats? This cannot be undone.",
    personalDelete: "Remove from the personal library", srcSplitter: "Resize the shared and personal lists (drag; ↑/↓; double click: middle)",
    personalDeleteConfirm: "Remove “{0}” from your personal library?\n\nIts copy in the personal folder goes to the Recycle Bin; the file you originally chose on your computer is not touched.",
    personalDeletedBin: "“{0}” removed; its copy is in the Recycle Bin.", personalDeletedFolder: "“{0}” removed; its copy was moved to: {1}",
    personalDeletedIndex: "“{0}” removed from the index.",
    personalDeletedKept: "“{0}” removed from the personal index; its file stays in its folder and later scans leave it out.",
    personalFolder: "Add folder…", personalFolderTitle: "Choose a folder: it becomes one bucket and every document in it (sub-folders included) is indexed where it is; nothing is copied.",
    personalLinked: "Linked folder: {0}", personalUnlink: "Take this folder out of your personal sources (its files are not touched)",
    personalUnlinkConfirm: "Take the folder “{0}” out of your personal sources?\n\nIts documents leave the personal index; the folder and its files stay as they are.",
    personalUnlinked: "Folder “{0}” taken out ({1} documents removed from the index; no file touched).",
    personalFolderEmpty: "no documents yet", personalFolderAdded: "Folder “{0}” added; its documents are being indexed.",
    personalDeleteLinkedConfirm: "Remove “{0}” from your personal library?\n\nThe file stays in the linked folder; it only leaves the index and later scans leave it out.",
    mirrorUse: "Use a local copy of the shared library on the network (faster search)", mirrorSync: "Check now",
    mirrorReady: "Local copy up to date ({0}; last synced {1}). The network library is checked when the app starts; a new copy is taken when it changed. To take it at once: “Check now”.",
    mirrorCopying: "Taking the local copy of the shared library: {0}%. Meanwhile the previous copy or the network library is used.",
    mirrorBannerFirst: "Taking the local copy of the shared library: {0}% (first start, once). Meanwhile questions are answered from the network library; the app switches to the copy when it is done.",
    mirrorBannerRenew: "Taking the current copy of the shared library: {0}%. Meanwhile the previous copy is used; the app switches to the new one when it is done.",
    mirrorNetwork: "The local copy is being prepared; the network library is used for now.",
    mirrorStale: "The library's new version could not be taken ({0}); the previous copy is used and it is tried again shortly.",
    mirrorOffline: "The shared library on the network cannot be reached; the local copy is used (last synced {0}). Document pages show when the network is back.",
    mirrorError: "The local copy could not be taken ({0}); the network library is used.",
    mirrorOff: "Local copy off: searching reads the network library.", mirrorWritable: "The library is open for writing: no local copy (whoever writes uses the network file).",
    mirrorLocal: "The library is on this computer: no local copy needed.",
    libPending: "The folder change is not applied yet: press “Open” to apply it.",
    libPendingConfirm: "You changed the library folder to “{0}” but did not open it. Open it now?",
    libNoIndex: "This folder holds no index (index.sqlite). Only an indexed library can be opened read-only; for a new library untick “Open read-only”.",
    tocClose: "Hide the contents (Ctrl+B)",
    srcCollapse: "Collapse / expand", tocShow: "Contents (show / hide, Ctrl+B)", tocResize: "Resize the contents (drag; ←/→; double click: default)",
    orgTitle: "Organization settings", orgFolder: "Folder to save them to (a network folder; e.g. the shared library's)",
    orgHint: "Your saved settings (model servers and models, answering and advanced settings, connection security, the shared library folder, the usage log folder) are written into this folder as kurum-ayarlari.yaml; the shared API key too when the box below is ticked. Never personal folders. Next to the exe, STUPlus.kurum.txt pointing to this folder is left: users you give the exe with this file get the settings from here (and only enter the API key when the file holds none). Organization settings are defaults; users can change them. Save the settings above first.",
    orgReadOnly: "Other users open the shared library read-only", orgSave: "Save organization settings",
    orgDamaged: "Organization settings: {0} (the file is empty or damaged; no organization settings in use — save them again)", orgDamagedCached: "Organization settings: {0} (the file is empty or damaged; the copy read last time is used — save them again)",
    orgIgnored: "Values in the organization file that cannot be used were passed over: {0}.",
    orgNone: "No organization settings in use.", orgFrom: "Organization settings: {0}", orgFromCached: "Organization settings: {0} (folder not reachable; the copy read last time is used)",
    orgFromError: "Organization settings could not be read: {0}", orgSrc_pointer: "from the file next to the exe", orgSrc_user: "from the folder given at first start",
    orgSrc_env: "from the environment variable", orgSrc_saved: "saved from this computer",
    orgReplaced: "Changed later in the organization settings, so the organization's value replaced your own: {0}. You can change them again.",
    orgSet_paths_library_dir: "shared library folder", orgSet_llm_model: "chat model", orgSet_llm_base_url: "chat model server",
    orgSet_vision_model: "vision model (VLM)", orgSet_vision_base_url: "vision model server", orgSet_embedding_model: "embedding model",
    orgSet_embedding_base_url: "embedding server", orgSet_reranker_model: "reranker model", orgSet_reranker_base_url: "reranker server",
    orgSet_usage_log_dir: "usage log folder",
    orgSaved: "Saved: {0}", orgPointer: "{0} was written next to the exe. Hand it out with the exe (in the zip version it stays in the folder).",
    orgPointerFailed: "The pointer file could not be written next to the exe ({0}). Put a file named STUPlus.kurum.txt next to the exe with this line in it: {1}",
    orgPointerDev: "The app does not run as an exe, so no pointer file was written. Put STUPlus.kurum.txt next to the exe with this line in it: {0}",
    orgLibraryLocal: "Note: the shared library path looks local ({0}); other computers may not reach it. Use the network path (\\\\server\\share\\...).",
    orgAskTitle: "Organization settings", orgAskText: "The app is not set up yet. If your organization keeps its settings in a shared folder, enter that folder (ask your administrator; e.g. \\\\server\\share\\library). The servers, models and shared library come from there; you only enter your API key.",
    orgAskUse: "Use", orgAskNone: "I do not use organization settings", orgAskBad: "No kurum-ayarlari.yaml in this folder.",
    orgKeyHint: "Organization settings loaded ({0}). They hold no API key: enter yours and save.",
    admDocs: "Documents", admDocFilter: "Search documents or buckets",
    admDocsHint: "A document of the shared library is removed with 🗑. It only leaves the index: its file is not deleted, stays where it is and later scans leave it out. It is removed for everyone using the library; it can be restored under “Removed documents”.",
    admDocsMore: "… and {0} more (narrow the search)", admDocsNone: "No documents.", admDocsReadOnly: "The library is opened read-only: documents cannot be removed.",
    sharedDelete: "Remove from the shared library",
    sharedDeleteConfirm: "Remove “{0}” from the shared library?\n\nIts file is not deleted and stays where it is; it only leaves the index and later scans leave it out. It is removed for everyone using the library. It can be restored under “Removed documents”.",
    sharedDeleted: "“{0}” removed from the shared library (its file stays where it is).",
    admRemoved: "Removed documents", admRemovedHint: "A restored document is indexed again by a scan of its folder.",
    admRemovedNone: "No removed documents.", restore: "Restore", restoring: "Restoring a document",
    traceHint: "Questions of this session. Under each, the model's thinking and the documents it searched are in collapsible sections; the chat does not show them.",
    traceNone: "No question asked in this session yet.", traceThinking: "Thinking", traceNoThinking: "No thinking text for this question (thinking was off or the server sent none).",
    traceSearches: "Searched documents", traceTools: "Searches", traceSources: "Sources given to the model", traceCited: "cited",
    traceRunning: "answering…",
    usageHint: "Each question is written with the asker's Windows user name, the question, its duration and the tokens spent, into one CSV file per user in this folder (Excel: ';'-separated). The answer text is not written.",
    usageEnabled: "Keep the usage log", usageDir: "Log folder (empty: the settings folder on this PC; a network folder is fine)",
    openFolder: "Open folder", usageMe: "This computer: {0} @ {1} → {2}", usageSaved: "Saved.",
    usageUser: "User", usageQuestions: "Questions", usageTokens: "Total tokens", usageAvg: "Average per question",
    usageTokensHint: "Tokens: the text the models generated for a question, thinking included. The same total as in the \"Time\" breakdown under the answer.",
    usageLast: "Last question", usageNone: "No entries yet.", usageError: "The log folder could not be written ({0}); entries go to a local folder.",
  },
};
let LANG = "tr";
function t(key, ...args) {
  let s = (I18N[LANG] && I18N[LANG][key]) ?? I18N.en[key] ?? key;
  args.forEach((a, i) => { s = String(s).split(`{${i}}`).join(a); });   // every {0}, and "$" in a value is a "$"
  return s;
}
// Theme: dark unless the user chose light (Ayarlar). The page arrives with it already set (the server writes it into
// the page), so nothing flashes; a change applies at once and is saved as the user's own setting.
function applyTheme(theme) {
  const th = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = th;
  $$(".theme").forEach((b) => b.classList.toggle("active", b.dataset.themeChoice === th));
}
async function chooseTheme(theme) {
  const before = document.documentElement.dataset.theme;
  applyTheme(theme);
  try {
    await postJSON("/api/settings", { ui: { theme } }, "PUT");
    if (state.info) state.info.theme = theme;
  } catch (e) {
    applyTheme(before);
    alert(`${t("errorPrefix")}: ${e.message}`);
  }
}
// An error that ended a question: what it means and what to do, when its kind is known (memory, connection,
// certificate, timeout, authorization); the technical message stays available under it.
function errorHtml(message, code) {
  const key = code ? `err_${code}` : "";
  if (!key || !I18N.en[key]) return `${esc(t("errorPrefix"))}: ${esc(message)}`;
  return `${esc(t(key))}<details class="err-detail small"><summary>${esc(t("errDetail"))}</summary>${esc(message)}</details>`;
}
function applyI18n() {
  document.documentElement.lang = LANG;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); el.setAttribute("aria-label", el.title); });
  $$("[data-i18n-aria]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });     // a field without words of its own
  $("#question").placeholder = t("placeholder");
  $("#doc-filter").placeholder = t("filterPh");
  $("#adm-doc-filter").placeholder = t("admDocFilter");
  $("#chat-filter").placeholder = t("chatFilter");
  $("#lookup-q").placeholder = t("toolLookupPh");
  $("#lookup-q").setAttribute("aria-label", t("toolLookup"));
  $("#req-filter").placeholder = t("toolFilterPh");
  $("#req-filter").setAttribute("aria-label", t("toolFilterPh"));
  $("#chat-filter").setAttribute("aria-label", t("chatFilter"));
  $$(".lang").forEach((b) => b.classList.toggle("active", b.dataset.lang === LANG));
}

// ------------------------------------------------------------------ state + api
const state = { info: null, docs: [], selected: new Set(), selectedBuckets: new Set(), history: [], busy: false,
  token: TOKEN, filter: "", ui: loadUi(), chatId: 0, abort: null, viewSeq: 0, pendingClarify: null,
  traces: [], adminPage: "adm-library", conv: null };

// Panel layout preferences (per user, kept across restarts; never affect what is searched).
function loadUi() {
  const d = { leftCollapsed: false, rightHidden: false, rightW: 440, openBuckets: [], srcSplit: 0.5,
    srcCollapsed: { shared: false, personal: false }, tocW: 220, tocOpen: { doc: true, src: false } };
  try { return Object.assign(d, JSON.parse(localStorage.getItem("techrag.ui") || "{}")); } catch { return d; }
}
function saveUi() { safeSet("techrag.ui", JSON.stringify(state.ui)); }

function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
function safeSet(k, v) { try { localStorage.setItem(k, v); } catch { /* unavailable */ } }
const desk = () => (window.pywebview && window.pywebview.api) || null;

// The desktop app hides this window instead of closing it: the page, the chat and running jobs stay as they are. While
// it is hidden nothing is polled (indexing goes on in the backend); progress is fetched again once it is shown.
const host = { hidden: false, waiters: [], iconArea: null };
const pageHidden = () => host.hidden || document.hidden;
function wakeUp() { if (!pageHidden()) host.waiters.splice(0).forEach((r) => r()); }
const whenShown = () => (pageHidden() ? new Promise((r) => host.waiters.push(r)) : Promise.resolve());
document.addEventListener("visibilitychange", wakeUp);
window.techragHost = {
  setVisible(v) { host.hidden = !v; wakeUp(); return !host.hidden; },
  openSettings() { if (!$("#dlg-settings").open) openSettings().catch((e) => alert(e.message)); return true; },
  // The launcher icon stays on top of this window; area = the part of the window it covers ([x0, y0, x1, y1] as
  // fractions of the width and height) or null. The send row moves left of it, so the icon never hides it.
  setIconArea(area) { host.iconArea = Array.isArray(area) && area.length === 4 ? area : null; applyIconGuard(); return true; },
  iconArea() { return host.iconArea; },
};
function iconGuardPx() {
  const a = host.iconArea;
  const comp = $("#composer");
  if (!a || !comp) return 0;
  const W = window.innerWidth, H = window.innerHeight;
  const x0 = a[0] * W, y0 = a[1] * H, x1 = a[2] * W, y1 = a[3] * H;
  comp.style.paddingRight = "";
  const r = comp.getBoundingClientRect();
  const hit = x0 < r.right && x1 > r.left && y0 < r.bottom && y1 > r.top;
  const px = Math.ceil(r.right - x0 + 8);
  return hit && px <= r.width / 2 ? px : 0;   // the icon dragged onto the middle of the box: leave the layout alone
}
function applyIconGuard() {
  const comp = $("#composer");
  if (!comp) return;
  const px = iconGuardPx();
  comp.style.paddingRight = px ? `${px}px` : "";
  document.body.classList.toggle("icon-over-composer", px > 0);
}
window.addEventListener("resize", () => applyIconGuard());
// The chat column changes width when a panel is resized or toggled: the send row may move under the icon.
{
  const chatPanel = document.querySelector(".panel.chat");   // this script runs after the page body
  if (chatPanel && window.ResizeObserver) new ResizeObserver(() => applyIconGuard()).observe(chatPanel);
}

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(path, Object.assign({}, opts, { headers }));
  if (res.status === 401 && !TOKEN) {
    const tok = prompt(t("needToken"));
    if (tok) { state.token = tok.trim(); return api(path, opts); }
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { const j = await res.json(); msg = j.detail || msg; } catch { /* not json */ }
    if (res.status === 409 && String(msg).startsWith("library_busy|")) {
      const [, user, machine, since] = String(msg).split("|");
      msg = t("libraryBusy", user, machine, fmtTime(since));
    }
    if (msg === "index_damaged") msg = damagedText();
    if (String(msg).startsWith("library_newer|")) msg = t("libraryNewer", String(msg).split("|")[1], (state.info || {}).version || "");
    if (res.status === 403 && msg === "admin_required") {
      msg = t("adminLocked");
      if (path !== "/api/info") loadInfo().catch(() => {});   // the list may have changed since the page loaded
    }
    throw new Error(msg);
  }
  return res;
}
const damagedText = () => `${t("err_index_damaged")} ${t(isAdmin() ? "damagedAdmin" : "damagedUser")}`;
const getJSON = async (p) => (await api(p)).json();
const postJSON = async (p, body, method = "POST") =>
  (await api(p, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })).json();
const tokenQ = () => (state.token ? `?token=${encodeURIComponent(state.token)}` : "");
const pageUrl = (docId, page, dpi, sha) => {
  const q = [tokenQ().slice(1), dpi ? `dpi=${dpi}` : "", sha ? `sha=${encodeURIComponent(sha)}` : ""].filter(Boolean).join("&");
  return `/api/documents/${docId}/page/${page}.png${q ? "?" + q : ""}`;
};

// ------------------------------------------------------------------ markdown
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function expandCites(inner) {
  const out = [];
  for (const part of inner.split(/\s*,\s*/)) {
    const r = part.match(/^(\d+)\s*[–-]\s*(\d+)$/);
    // Same rule as the server (verify.parse_citations): button i must match cite_claims[i].
    if (r) { const a = +r[1], b = +r[2]; if (b > a && b - a < 50) for (let i = a; i <= b; i++) out.push(i); }
    else if (/^\d+$/.test(part)) out.push(+part);
  }
  return out;
}
function inline(s, cites) {
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (m, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:)]|$)/g, "$1<em>$2</em>");
  if (cites) {
    s = s.replace(/\[(\d+(?:\s*[,–-]\s*\d+)*)\]/g, (m, inner) =>
      expandCites(inner).map((n) => `<button class="cite" data-n="${n}">${n}</button>`).join(""));
    s = s.replace(/⚠/g, '<span class="flag">⚠</span>');
  }
  return s.replace(/\u0000(\d+)\u0000/g, (m, i) => `<code>${codes[+i]}</code>`);
}
const LIST_RE = /^\s*([-*•]|\d+[.)])\s+/;
const RULE_RE = /^\s*([-*_])(?:\s*\1){2,}\s*$/;
const indentOf = (line) => line.match(/^\s*/)[0].replace(/\t/g, "    ").length;
// A list from line i on: items may stand apart by blank lines (the numbering goes on), an item further in is a list of its
// own inside the one before it. Returns [html, next line].
function renderList(lines, i, inl) {
  const indent = indentOf(lines[i]);
  const ordered = /^\s*\d+[.)]/.test(lines[i]);
  const start = ordered ? parseInt(lines[i], 10) : 1;
  const items = [];
  while (i < lines.length) {
    if (!lines[i].trim()) {     // the list goes on after a blank line only with another item or text inside this one
      let j = i;
      while (j < lines.length && !lines[j].trim()) j++;
      if (j >= lines.length || !(LIST_RE.test(lines[j]) || indentOf(lines[j]) > indent + 1) || indentOf(lines[j]) < indent) break;
      if (LIST_RE.test(lines[j]) && indentOf(lines[j]) <= indent + 1 && ordered !== /^\s*\d+[.)]/.test(lines[j])) break;
      i = j;
      continue;
    }
    if (LIST_RE.test(lines[i]) && !RULE_RE.test(lines[i])) {
      const d = indentOf(lines[i]);
      if (d < indent) break;
      if (d > indent + 1 && items.length) {
        const [html, next] = renderList(lines, i, inl);
        items[items.length - 1] += html;
        i = next;
        continue;
      }
      if (ordered !== /^\s*\d+[.)]/.test(lines[i])) break;
      items.push(inl(lines[i].replace(LIST_RE, "")));
      i++;
    } else if (indentOf(lines[i]) >= indent + 2 && items.length) {
      items[items.length - 1] += " " + inl(lines[i].trim());
      i++;
    } else break;
  }
  const tag = ordered ? "ol" : "ul";
  return [`<${tag}${ordered && start !== 1 ? ` start="${start}"` : ""}>${items.map((x) => `<li>${x}</li>`).join("")}</${tag}>`, i];
}
function renderTable(rows, cites) {
  // a | inside `code` divides no cells
  const cells = (r) => r.trim().replace(/^\|/, "").replace(/\|$/, "").replace(/`[^`]*`/g, (c) => c.replace(/\|/g, "\u0001")).split("|")
    .map((c) => c.trim().replace(/\u0001/g, "|"));
  const body = rows.filter((r) => !/^\s*\|?\s*:?-{2,}/.test(r));
  if (!body.length) return "";
  let h = "<table><thead><tr>" + cells(body[0]).map((c) => `<th>${inline(c, cites)}</th>`).join("") + "</tr></thead><tbody>";
  for (const r of body.slice(1)) h += "<tr>" + cells(r).map((c) => `<td>${inline(c, cites)}</td>`).join("") + "</tr>";
  return h + "</tbody></table>";
}
function renderMarkdown(md, cites = true) {
  const lines = esc(md).split("\n");
  const inl = (x) => inline(x, cites);
  let html = "";
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      const buf = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      html += `<pre><code>${buf.join("\n")}</code></pre>`;
      continue;
    }
    if (/^\s*\|/.test(line)) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      html += renderTable(rows, cites);
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) { const lvl = Math.min(h[1].length + 1, 4); html += `<h${lvl}>${inl(h[2])}</h${lvl}>`; i++; continue; }
    if (RULE_RE.test(line)) { html += "<hr>"; i++; continue; }
    if (LIST_RE.test(line)) {
      const [list, next] = renderList(lines, i, inl);
      html += list;
      i = next;
      continue;
    }
    if (!line.trim()) { i++; continue; }
    const para = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !/^(\s*```|\s*\||#{1,6}\s)/.test(lines[i]) && !LIST_RE.test(lines[i])) para.push(lines[i++]);
    html += `<p>${inl(para.join("<br>"))}</p>`;
  }
  return html;
}

// ------------------------------------------------------------------ info + sources panel
async function loadInfo() {
  state.info = await getJSON("/api/info");
  if (!safeGet("techrag.lang")) LANG = state.info.language || LANG;
  if (state.info.theme) applyTheme(state.info.theme);
  renderInfo();
  const ids = new Set((state.info.buckets || []).map((b) => b.id));
  for (const id of [...state.selectedBuckets]) if (!ids.has(id)) state.selectedBuckets.delete(id);
}
// Which chat model answers ("Kapsamlı" / "Hızlı"): offered only when a fast model is set; the last choice is
// remembered on this computer.
function chatMode() {
  const i = state.info || {};
  return i.models && i.models.llm_fast && safeGet("techrag.mode") === "fast" ? "fast" : "deep";
}
function renderModePick() {
  const i = state.info || {};
  const box = $("#mode-pick");
  const models = i.models || {};
  box.hidden = !models.llm_fast;
  const mode = chatMode();
  $$("button", box).forEach((b) => {
    b.setAttribute("aria-checked", String(b.dataset.mode === mode));
    b.title = t("modeTitle", b.dataset.mode === "fast" ? models.llm_fast || "" : models.llm || "");
  });
  $("#eval-mode-row").hidden = !models.llm_fast;
}
// While the local copy of the shared library is taken, a line at the top says how far it is (questions are
// answered meanwhile, from the network library or the previous copy); it goes away when the copy is in use.
let bannerPoll = null;
const mirrorCopying = (i) => !!(i && i.mirror && i.mirror.enabled && i.mirror.state === "copying");
function mirrorBannerText(m) {
  const pct = Math.round((m.progress || 0) * 100);
  return t(m.synced_at ? "mirrorBannerRenew" : "mirrorBannerFirst", pct);
}
function pollWhileCopying(i) {
  clearTimeout(bannerPoll);
  if (mirrorCopying(i)) bannerPoll = setTimeout(() => loadInfo().catch(() => {}), 2000);
}
function renderInfo() {
  const i = state.info;
  if (!i) return;
  pollWhileCopying(i);
  renderModePick();
  const ro = i.read_only ? ` · ${t("readOnly")}` : "";
  $("#lib-info").textContent = `${i.library} · ${i.stats.documents} ${t("docs")} · ${i.stats.parameters || 0} ${t("params")}${ro}`;
  applyAdminLock();
  $("#add-box").hidden = !i.allow_upload;
  $("#adm-shared-actions").hidden = !i.allow_upload;
  const pers = i.personal || {};
  $("#personal-dir").textContent = pers.dir || "";
  $("#personal-box").hidden = pers.can_add === false;
  $("#btn-personal-rescan").hidden = pers.can_add === false;
  const banner = $("#banner");
  const missing = SERVICES.filter((s) => s !== "vision" && !i.models[s]);
  if (i.error) { banner.hidden = false; banner.textContent = `${t("errorPrefix")}: ${i.error === "index_damaged" ? damagedText() : i.error}`; }
  else if (i.newer_library) { banner.hidden = false; banner.textContent = t("newerLibrary", i.newer_library, i.version); }
  else if (i.legacy_documents && !i.read_only && isAdmin()) { banner.hidden = false; banner.textContent = `${t("legacyNotice", i.legacy_documents)} → ${t("admin")} › ${t("admShared")} › ${t("migrate")}`; }
  else if (mirrorCopying(i)) { banner.hidden = false; banner.textContent = mirrorBannerText(i.mirror); }
  else if (i.org && i.org.path && (i.org.cached || !i.org.loaded)) { banner.hidden = false; banner.textContent = orgLine(i.org); }
  else if (i.mirror && i.mirror.enabled && i.mirror.state === "offline") { banner.hidden = false; banner.textContent = mirrorText(i.mirror); }
  else if (missing.length) { banner.hidden = false; banner.textContent = `${t("settings")}: ${missing.map((s) => t("svc_" + s)).join(", ")} — ${t("model")}?`; }
  else banner.hidden = true;
  $("#collection-list").innerHTML = (i.buckets || []).filter((b) => b.name && !b.personal).map((b) => `<option value="${esc(b.name)}"></option>`).join("");
  if ($("#dlg-admin").open && state.adminPage === "adm-library") renderAdminLibrary();
}

async function loadDocs() {
  try { state.docs = await getJSON("/api/documents"); } catch { state.docs = []; }
  for (const k of Object.keys(docCache)) delete docCache[k];  // re-indexed documents get new page info
  const ids = new Set(state.docs.map((d) => d.id));
  for (const id of [...state.selected]) if (!ids.has(id)) state.selected.delete(id);
  renderCollections();
  if ($("#dlg-admin").open && state.adminPage === "adm-library") renderAdminDocs();
}

function docTags(d) {
  const tags = (d.entities || []).slice(0, 2).map((e) => `<span class="tag">${esc(e)}</span>`);
  if (d.doc_type && d.doc_type !== "base") tags.push(`<span class="tag errata">${esc(d.doc_type.toUpperCase())}</span>`);
  if (d.revision) tags.push(`<span class="tag">rev ${esc(d.revision)}</span>`);
  if (d.superseded_by) tags.push(`<span class="tag">${t("superseded")}</span>`);
  if (d.legacy) tags.push(`<span class="tag errata" title="${esc(t("loc_legacy_index"))}">${t("legacyTag")}</span>`);
  if (d.missing) tags.push(`<span class="tag errata">${t("missingTag")}</span>`);
  return tags.join("");
}

const bucketName = (b) => (b && b.name) || t("generalBucket");
const fold = (x) => String(x || "").toLocaleLowerCase("tr").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ı/g, "i");
const docLocation = (d) => [d.bucket || t("generalBucket"), d.subpath, (d.rel_path || d.path).split("/").pop()].filter(Boolean).join(" / ");

const linkedFolders = () => ((state.info && state.info.personal) || {}).folders || [];

function renderCollections() {
  const all = (state.info && state.info.buckets) || [];
  const q = fold(state.filter.trim());
  fillBuckets($("#collections"), all.filter((b) => !b.personal), q, t("viewerEmpty").replace(/\s*\[n\].*$/, ""));
  fillBuckets($("#personal-collections"), all.filter((b) => b.personal), q, linkedFolders().length ? "" : t("personalEmpty"));
  // a linked folder without indexed documents yet (being indexed, or empty) is still listed, so it can be taken out
  for (const f of linkedFolders().filter((x) => !x.documents)) {
    const row = document.createElement("div");
    row.className = "bucket linked-empty";
    row.innerHTML = `<div class="bucket-head"><span class="link-ic" title="${esc(t("personalLinked", f.path))}">🔗</span>
      <span class="bucket-name" title="${esc(f.path)}"></span><span class="small muted">${esc(t("personalFolderEmpty"))}</span>
      <button type="button" class="ghost icon small bucket-unlink" title="${esc(t("personalUnlink"))}" aria-label="${esc(t("personalUnlink"))}">✕</button></div>`;
    $(".bucket-name", row).textContent = f.name;
    $(".bucket-unlink", row).addEventListener("click", () => unlinkPersonalFolder(f));
    const wrap = $("#personal-collections");
    if (wrap.firstElementChild && wrap.firstElementChild.matches("p.muted")) wrap.innerHTML = "";
    wrap.append(row);
  }
  $("#doc-count").textContent = state.docs.length ? String(state.docs.length) : "";
  $("#doc-count").title = state.docs.length ? `${state.docs.length} ${t("docsShort")}` : "";
  renderScopeLine();
  renderMissing();
}

// One bucket list (the shared library's or the personal one): a bucket opens into its documents; a bucket or single
// documents can be selected to restrict the search.
function fillBuckets(wrap, buckets, q, emptyText) {
  wrap.innerHTML = "";
  for (const b of buckets) {
    const docs = state.docs.filter((x) => (x.bucket_id || "") === b.id);
    const bucketHit = !q || fold(bucketName(b)).includes(q);
    const visibleDocs = bucketHit ? docs : docs.filter((d) => fold(`${d.title} ${d.rel_path || d.path}`).includes(q));
    if (!visibleDocs.length && !bucketHit) continue;
    const open = q ? visibleDocs.length > 0 : state.ui.openBuckets.includes(b.id);
    const bsel = state.selectedBuckets.has(b.id);
    const sec = document.createElement("div");
    sec.className = "bucket" + (open ? " open" : "") + (bsel ? " selected" : "");
    sec.dataset.bucket = b.id;
    const miss = b.missing ? ` <span class="tag errata" title="${esc(t("missingNotice", b.missing))}">⚠${b.missing}</span>` : "";
    const linked = b.personal ? linkedFolders().find((f) => f.bucket_id === b.id) : null;
    sec.innerHTML = `<div class="bucket-head"><button type="button" class="chev" aria-label="${esc(bucketName(b))}" aria-expanded="${open}">${open ? "▾" : "▸"}</button>
      <input type="checkbox" class="bucket-cb" ${bsel ? "checked" : ""} title="${esc(t("scopeLine", bucketName(b)))}">
      ${linked ? `<span class="link-ic" title="${esc(t("personalLinked", linked.path))}">🔗</span>` : ""}<span class="bucket-name" title="${esc(linked ? linked.path : bucketName(b))}">${esc(bucketName(b))}</span>${miss}<span class="count">${docs.length}</span>${linked
        ? `<button type="button" class="ghost icon small bucket-unlink" title="${esc(t("personalUnlink"))}" aria-label="${esc(t("personalUnlink"))}">✕</button>` : ""}</div>`;
    if (linked) $(".bucket-unlink", sec).addEventListener("click", () => unlinkPersonalFolder(linked));
    const list = document.createElement("div");
    list.className = "bucket-docs";
    list.hidden = !open;
    for (const doc of visibleDocs) {
      const row = document.createElement("div");
      row.className = "doc" + (doc.superseded_by ? " superseded" : "") + (doc.missing ? " missing" : "");
      const warn = doc.warnings && doc.warnings.length ? ` <span class="tag errata" title="${esc(doc.warnings.join("\n"))}">⚠</span>` : "";
      const checked = bsel || state.selected.has(doc.id);
      row.innerHTML = `<input type="checkbox" aria-label="${esc(t("scopeLine", doc.title))}" ${checked ? "checked" : ""} ${bsel ? "disabled" : ""}>
        <a href="#" class="doc-name"></a><span class="doc-tags">${docTags(doc)}${warn}</span>${b.personal
          ? `<button type="button" class="ghost icon small doc-del" title="${esc(t("personalDelete"))}" aria-label="${esc(t("personalDelete"))}">🗑</button>` : ""}`;
      const a = $("a", row);
      a.textContent = doc.title;
      a.title = `${doc.title}\n${t("relPath")}: ${docLocation(doc)}`;
      $("input", row).addEventListener("change", (e) => { e.target.checked ? state.selected.add(doc.id) : state.selected.delete(doc.id); renderCollections(); });
      a.addEventListener("click", (e) => { e.preventDefault(); showDocument(doc.id); });
      const del = $(".doc-del", row);
      if (del) del.addEventListener("click", () => deletePersonal(doc, !!linked));
      list.append(row);
    }
    $(".chev", sec).addEventListener("click", () => toggleBucket(b.id));
    $(".bucket-name", sec).addEventListener("click", () => toggleBucket(b.id));
    $(".bucket-cb", sec).addEventListener("change", (e) => {
      if (e.target.checked) { state.selectedBuckets.add(b.id); docs.forEach((d) => state.selected.delete(d.id)); }
      else state.selectedBuckets.delete(b.id);
      renderCollections();
    });
    sec.append(list);
    wrap.append(sec);
  }
  if (!wrap.children.length && (q || emptyText)) wrap.innerHTML = `<p class="muted small">${esc(q ? t("nothingFound") : emptyText)}</p>`;
}

function renderMissing() {
  const missing = state.docs.filter((d) => d.missing);
  const mb = $("#missing-box");
  mb.hidden = !missing.length;
  if (missing.length) {
    mb.innerHTML = `⚠ ${esc(t("missingNotice", missing.length))} <a href="#" class="show-missing">${t("showMissing")}</a>
      ${state.info && !state.info.read_only && isAdmin() ? `· <a href="#" class="purge-missing">${t("purgeMissing")}</a>` : ""}
      <ul class="missing-list" hidden>${missing.map((d) => `<li title="${esc(d.rel_path || d.path)}">${esc(docLocation(d))}</li>`).join("")}</ul>`;
    $(".show-missing", mb).addEventListener("click", (e) => { e.preventDefault(); $(".missing-list", mb).hidden = !$(".missing-list", mb).hidden; });
    const purge = $(".purge-missing", mb);
    if (purge) purge.addEventListener("click", async (e) => {
      e.preventDefault();
      if (!confirm(t("confirmPurge", missing.length))) return;
      try { await postJSON("/api/documents/purge-missing", {}); await loadInfo(); await loadDocs(); } catch (err) { alert(err.message); }
    });
  }
}

function toggleBucket(id) {
  const open = new Set(state.ui.openBuckets);
  open.has(id) ? open.delete(id) : open.add(id);
  state.ui.openBuckets = [...open];
  saveUi();
  renderCollections();
}

function renderScopeLine() {
  const buckets = ((state.info && state.info.buckets) || []).filter((b) => state.selectedBuckets.has(b.id));
  const parts = buckets.map((b) => bucketName(b));
  if (state.selected.size) parts.push(t("scopeDocsN", state.selected.size));
  const line = $("#scope-line");
  line.innerHTML = `${esc(t("scopeLine", parts.length ? parts.join(", ") : t("scopeLibrary")))}`
    + (parts.length ? ` <a href="#" class="clear-scope">${t("clearScope")}</a>` : "");
  line.classList.toggle("active", parts.length > 0);
  const c = $(".clear-scope", line);
  if (c) c.addEventListener("click", (e) => { e.preventDefault(); state.selected.clear(); state.selectedBuckets.clear(); renderCollections(); });
  $("#btn-toggle-left").classList.toggle("scoped", parts.length > 0);
  $("#btn-toggle-left").title = `${t("toggleLeft")} — ${t("scopeLine", parts.length ? parts.join(", ") : t("scopeLibrary"))}`;
}

const scope = () => {
  const out = {};
  if (state.selected.size) out.doc_ids = [...state.selected];
  if (state.selectedBuckets.size) out.buckets = [...state.selectedBuckets];
  return out;
};

// ------------------------------------------------------------------ layout: left panel, splitter, right panel
const MIN_RIGHT = 300, MIN_CHAT = 380, NARROW = 980;
const isNarrow = () => window.innerWidth < NARROW;
function leftWidth() {
  const el = $("#sources-panel");
  return state.ui.leftCollapsed || isNarrow() || !el ? 0 : el.getBoundingClientRect().width;
}
function maxRight() { return Math.max(MIN_RIGHT, window.innerWidth - leftWidth() - MIN_CHAT - 48); }
function setRightWidth(w, persist) {
  const clamped = Math.round(Math.min(Math.max(w, MIN_RIGHT), maxRight()));
  document.documentElement.style.setProperty("--right-w", `${clamped}px`);
  const sp = $("#splitter");
  sp.setAttribute("aria-valuenow", clamped);
  sp.setAttribute("aria-valuemin", MIN_RIGHT);
  sp.setAttribute("aria-valuemax", maxRight());
  if (persist) { state.ui.rightW = clamped; saveUi(); }
  return clamped;
}
function applyLayout() {
  // Wide window: panels follow the saved preferences. Narrow window: they become drawers, closed by default.
  const narrow = isNarrow();
  const b = document.body;
  b.classList.toggle("narrow", narrow);
  b.classList.toggle("left-collapsed", narrow ? !state.narrowLeft : !!state.ui.leftCollapsed);
  b.classList.toggle("right-hidden", narrow ? !state.narrowRight : !!state.ui.rightHidden);
  $("#btn-toggle-left").setAttribute("aria-expanded", String(!b.classList.contains("left-collapsed")));
  $("#btn-toggle-right").setAttribute("aria-pressed", String(!b.classList.contains("right-hidden")));
  setRightWidth(state.ui.rightW || 440, false); // a width saved on a larger screen is clamped, not overwritten
  applyIconGuard();
}
function setLeftCollapsed(v) {
  if (isNarrow()) state.narrowLeft = !v; else { state.ui.leftCollapsed = v; saveUi(); }
  applyLayout();
}
function setRightHidden(v) {
  if (isNarrow()) state.narrowRight = !v; else { state.ui.rightHidden = v; saveUi(); }
  applyLayout();
}
const leftOpen = () => !document.body.classList.contains("left-collapsed");
const rightOpen = () => !document.body.classList.contains("right-hidden");
function showRight() { if (!rightOpen()) setRightHidden(false); }

function bindSplitter() {
  const sp = $("#splitter");
  let startX = 0, startW = 0;
  const move = (e) => setRightWidth(startW + (startX - e.clientX), false);
  const up = (e) => {
    sp.releasePointerCapture(e.pointerId);
    document.body.classList.remove("resizing");
    sp.removeEventListener("pointermove", move);
    sp.removeEventListener("pointerup", up);
    state.ui.rightW = parseInt(getComputedStyle(document.documentElement).getPropertyValue("--right-w"), 10) || state.ui.rightW;
    saveUi();
  };
  sp.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault(); // no text selection while dragging
    startX = e.clientX;
    startW = $("#viewer-panel").getBoundingClientRect().width;
    sp.setPointerCapture(e.pointerId);
    document.body.classList.add("resizing");
    sp.addEventListener("pointermove", move);
    sp.addEventListener("pointerup", up);
  });
  sp.addEventListener("keydown", (e) => {
    const cur = $("#viewer-panel").getBoundingClientRect().width;
    const step = e.shiftKey ? 80 : 20;
    const keys = { ArrowLeft: cur + step, ArrowRight: cur - step, Home: maxRight(), End: MIN_RIGHT };
    if (e.key in keys) { e.preventDefault(); setRightWidth(keys[e.key], true); }
    else if (e.key === "Enter") { e.preventDefault(); setRightHidden(true); }
  });
  sp.addEventListener("dblclick", () => setRightWidth(440, true));
  window.addEventListener("resize", () => applyLayout());
}

// ------------------------------------------------------------------ viewer
const ZOOMS = [1, 1.5, 2, 3];
const docCache = {};
async function docInfo(id) {
  if (!docCache[id]) docCache[id] = getJSON(`/api/documents/${id}`).catch(() => ({ page_labels: {} }));
  return docCache[id];
}

// The loaded document a saved reference means. Numbers change when documents are indexed again and mean other documents in
// another library: the content decides (doc_sha); answers saved by older versions name only file and title. null: that
// document is not here any more, or its file was replaced - never another document's page in its place.
const docPath = (d) => d.path || "";
function knownDoc(ref) {
  if (ref.doc_sha) {
    const same = state.docs.filter((d) => d.sha256 === ref.doc_sha);
    return same.find((d) => d.id === ref.doc_id) || same.find((d) => docPath(d) === ref.doc_path) || same[0] || null;
  }
  const fits = (d) => d.title === ref.doc_title && (!ref.doc_path || docPath(d) === ref.doc_path);
  return state.docs.find((d) => d.id === ref.doc_id && fits(d)) || (ref.doc_path ? state.docs.find(fits) : null) || null;
}
async function findDoc(ref) {
  const d = knownDoc(ref);
  // The list here may be older than the index (the shared library was indexed again meanwhile): ask what the number means now.
  const now = d ? await getJSON(`/api/documents/${d.id}/page/1/info`).catch(() => null) : null;
  if (now && now.sha256 === d.sha256) return d;
  await loadDocs();
  return knownDoc(ref);
}

// Page image + highlight overlay. Region rects are fractions (0..1) of the rendered page (rotation and
// CropBox already applied server-side), so the overlay stays aligned at any zoom level, DPI or screen scaling.
function pageViewer(container, docId, page, nPages, opts = {}) {
  const regions = (opts.regions || []).filter((r) => r.doc_id === undefined || r.doc_id === docId);
  const st = { p: page, zoom: 0, show: true, cur: regions.length ? Math.max(0, Math.min(opts.focus || 0, regions.length - 1)) : -1, labels: {} };
  if (st.cur >= 0) st.p = regions[st.cur].page;
  const box = document.createElement("div");
  box.className = "pv-box";
  const tocKey = opts.toc || "";
  const shell = document.createElement("div");
  shell.className = "pv-shell";
  // The page takes the whole panel; its controls sit in a translucent strip over the bottom of the page.
  const evCtl = regions.length ? `<span class="pv-sep"></span><span class="pv-ev"><label title="${esc(t("highlight"))}"><input type="checkbox" class="pv-hl" checked> ${t("highlight")}</label>
      <button type="button" class="pv-btn pv-evprev" title="${esc(t("prevEv"))}" aria-label="${esc(t("prevEv"))}">◂</button><span class="pv-evlabel"></span>
      <button type="button" class="pv-btn pv-evnext" title="${esc(t("nextEv"))}" aria-label="${esc(t("nextEv"))}">▸</button></span>` : "";
  box.innerHTML = `<div class="pv-fail" hidden></div>
    <div class="page-view"><div class="page-wrap"><img alt=""><div class="hl-layer"></div></div></div>
    <div class="pv-bar" role="toolbar">${tocKey ? `<button type="button" class="pv-btn pv-toc" title="${esc(t("tocShow"))}" aria-label="${esc(t("tocShow"))}" aria-pressed="false" hidden>☰</button>` : ""}<button type="button" class="pv-btn pv-prev" title="${esc(t("prev"))}" aria-label="${esc(t("prev"))}">‹</button>
      <span class="pv-label"></span><button type="button" class="pv-btn pv-next" title="${esc(t("next"))}" aria-label="${esc(t("next"))}">›</button>
      <span class="pv-sep"></span><button type="button" class="pv-btn pv-zout" title="${esc(t("zoomOut"))}" aria-label="${esc(t("zoomOut"))}">−</button><span class="pv-zl"></span>
      <button type="button" class="pv-btn pv-zin" title="${esc(t("zoomIn"))}" aria-label="${esc(t("zoomIn"))}">+</button>
      ${evCtl}${opts.note ? `<span class="pv-sep"></span><span class="pv-note" title="${esc(opts.note.full)}">${opts.note.icon || "⚠"} ${esc(opts.note.short)}</span>` : ""}${state.info && state.info.desktop ? `<span class="pv-sep"></span><button type="button" class="pv-btn pv-open" title="${esc(t("openOriginal"))}">${t("openShort")}</button>` : ""}</div>`;
  const img = $("img", box);
  const wrap = $(".page-wrap", box);
  const layer = $(".hl-layer", box);
  const draw = () => {
    layer.innerHTML = "";
    layer.hidden = !st.show;
    regions.forEach((r, i) => {
      if (r.page !== st.p) return;
      for (const rc of r.rects || []) {
        const d = document.createElement("div");
        d.className = `hl role-${r.role || "text"}${i === st.cur ? " current" : ""}`;
        d.style.left = `${rc[0] * 100}%`;
        d.style.top = `${rc[1] * 100}%`;
        d.style.width = `${Math.max(rc[2] - rc[0], 0.002) * 100}%`;
        d.style.height = `${Math.max(rc[3] - rc[1], 0.002) * 100}%`;
        d.title = `${t("role_" + (r.role || "text"))}${r.quote ? ": " + r.quote : ""}`;
        layer.append(d);
      }
    });
    const cur = regions[st.cur];
    const el = $(".pv-evlabel", box);
    if (el) {
      el.textContent = `${st.cur + 1}/${regions.length}`;
      el.title = cur ? `${t("role_" + (cur.role || "text"))}${cur.quote ? " — " + cur.quote.slice(0, 160) : ""}` : "";
    }
  };
  const show = () => {
    const z = ZOOMS[st.zoom];
    wrap.style.width = `${z * 100}%`;
    img.src = pageUrl(docId, st.p, Math.min(220, Math.round(110 * z)), opts.sha);
    const lab = st.labels[st.p] || (regions.find((r) => r.page === st.p && r.page_label) || {}).page_label || "";
    $(".pv-label", box).textContent = `${t("page")} ${st.p}${nPages ? " / " + nPages : ""}${lab && lab !== String(st.p) ? ` (${t("printed")}: ${lab})` : ""}`;
    $(".pv-zl", box).textContent = `${Math.round(z * 100)}%`;
    $(".pv-prev", box).disabled = st.p <= 1;
    $(".pv-next", box).disabled = nPages ? st.p >= nPages : false;
    draw();
  };
  img.addEventListener("load", () => {
    $(".pv-fail", box).hidden = true;
    $(".page-view", box).hidden = false;
    $(".pv-bar", box).hidden = false;
    const c = $(".hl.current", box);
    if (c && st.show) c.scrollIntoView({ block: "center", inline: "center" });
  });
  img.addEventListener("error", () => {  // file moved/missing: say so instead of an empty frame
    const fail = $(".pv-fail", box);
    fail.innerHTML = `<div class="small muted">${esc(t("pageUnavailable"))}</div>${opts.fallback ? opts.fallback() : ""}`;
    fail.hidden = false;
    $(".page-view", box).hidden = true;
    $(".pv-bar", box).hidden = true;
  });
  const go = (i) => { st.cur = (i + regions.length) % regions.length; if (regions[st.cur].page !== st.p) { st.p = regions[st.cur].page; show(); } else { draw(); const c = $(".hl.current", box); if (c) c.scrollIntoView({ block: "center", inline: "center" }); } };
  $(".pv-prev", box).addEventListener("click", () => { if (st.p > 1) { st.p--; show(); } });
  $(".pv-next", box).addEventListener("click", () => { st.p++; show(); });
  $(".pv-zin", box).addEventListener("click", () => { if (st.zoom < ZOOMS.length - 1) { st.zoom++; show(); } });
  $(".pv-zout", box).addEventListener("click", () => { if (st.zoom > 0) { st.zoom--; show(); } });
  if (regions.length) {
    $(".pv-hl", box).addEventListener("change", (e) => { st.show = e.target.checked; draw(); });
    $(".pv-evprev", box).addEventListener("click", () => go(st.cur - 1));
    $(".pv-evnext", box).addEventListener("click", () => go(st.cur + 1));
  }
  const open = $(".pv-open", box);
  if (open) open.addEventListener("click", () => postJSON(`/api/documents/${docId}/open`, {}).catch((e) => alert(e.message)));
  shell.append(box);
  container.append(shell);
  docInfo(docId).then((d) => {
    st.labels = d.page_labels || {};
    show();
    if (tocKey && (d.toc || []).length) addToc(shell, box, d.toc, tocKey, (p) => { st.p = p; show(); $(".page-view", box).scrollTop = 0; });
  });
  show();
  return box;
}

// The document's contents to the left of the page: opened and closed from the strip (☰), its width dragged on the
// bar between them (or ←/→); both kept across restarts. A click on an entry turns to that page.
const TOC_MIN = 140;
const clampToc = (w, shell) => Math.round(Math.min(Math.max(TOC_MIN, Number.isFinite(w) ? w : 220),
  Math.max(TOC_MIN, (shell.getBoundingClientRect().width || 600) * 0.6)));
function addToc(shell, box, toc, key, go) {
  const side = document.createElement("aside");
  side.className = "toc-side";
  side.innerHTML = `<div class="toc-head"><span>${esc(t("toc"))}</span><button type="button" class="ghost icon small toc-close" title="${esc(t("tocClose"))}" aria-label="${esc(t("tocClose"))}">‹</button></div><ul class="toc">${toc.slice(0, 2000).map(([lvl, title, page]) =>
    `<li style="padding-left:${Math.max(0, lvl - 1) * 12}px"><a href="#" data-page="${+page}" title="${esc(title)}"></a><span class="pg">${+page}</span></li>`).join("")}</ul>`;
  $$("a", side).forEach((a, i) => { a.textContent = toc[i][1]; a.addEventListener("click", (e) => { e.preventDefault(); go(+a.dataset.page); }); });
  const bar = document.createElement("div");
  bar.className = "toc-split";
  bar.setAttribute("role", "separator");
  bar.setAttribute("aria-orientation", "vertical");
  bar.tabIndex = 0;
  bar.title = t("tocResize");
  shell.prepend(side, bar);
  const btn = $(".pv-toc", box);
  const opener = document.createElement("button");
  opener.type = "button";
  opener.className = "toc-open";
  opener.textContent = `☰ ${t("toc")}`;
  opener.title = t("tocShow");
  box.append(opener);
  const apply = () => {
    const opened = !!(state.ui.tocOpen || {})[key];
    side.hidden = bar.hidden = !opened;
    opener.hidden = opened;
    side.style.width = `${clampToc(state.ui.tocW, shell)}px`;
    btn.setAttribute("aria-pressed", String(opened));
    btn.classList.toggle("on", opened);
  };
  const toggle = () => {
    state.ui.tocOpen = Object.assign({ doc: true, src: false }, state.ui.tocOpen, { [key]: !(state.ui.tocOpen || {})[key] });
    saveUi();
    apply();
  };
  btn.hidden = false;
  btn.addEventListener("click", toggle);
  opener.addEventListener("click", toggle);
  $(".toc-close", side).addEventListener("click", toggle);
  const set = (w) => { state.ui.tocW = clampToc(w, shell); side.style.width = `${state.ui.tocW}px`; };
  bar.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    bar.setPointerCapture(e.pointerId);
    document.body.classList.add("resizing-toc");
    const left = shell.getBoundingClientRect().left;
    const move = (ev) => set(ev.clientX - left);
    const up = () => {
      bar.removeEventListener("pointermove", move);
      bar.removeEventListener("pointerup", up);
      bar.removeEventListener("pointercancel", up);
      document.body.classList.remove("resizing-toc");
      saveUi();
    };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("pointerup", up);
    bar.addEventListener("pointercancel", up);
  });
  bar.addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 60 : 20;
    const next = { ArrowLeft: state.ui.tocW - step, ArrowRight: state.ui.tocW + step, Home: TOC_MIN, Enter: 220 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    set(next);
    saveUi();
  });
  bar.addEventListener("dblclick", () => { set(220); saveUi(); });
  if (!state.ui.tocOpen) state.ui.tocOpen = { doc: true, src: false };
  apply();
}

// A source added because another source refers to it ("see Table 4-12").
function refLabel(r) {
  const m = /^(Table|Section) (.+)$/.exec(r);
  return m ? t(m[1] === "Table" ? "refTable" : "refSection", m[2]) : r;
}
function kindLabel(s) {
  return { parameter: t("parameter"), table: t("table"), page: t("pageKind"), calc: t("calc"), user: t("userKind") }[s.kind] || "";
}

// Why a cited source got no highlight, for the strip over the page (the full text in its tooltip, with the step
// that failed when the record says).
function locNote(recs) {
  const st = ["no_text_layer", "legacy_index", "ambiguous", "not_located"].find((k) => (recs || []).some((r) => r.status === k));
  if (!st) return null;
  const why = locWhy((recs || []).find((r) => r.status === st && r.reason));
  return { short: t("locShort_" + st), full: t("loc_" + st) + (why ? " " + t("locWhy", why) : "") };
}

// The marked sentence was named by the model because its numbers and terms did not single it out: said so on the page.
function quoteNote(recs) {
  return (recs || []).some((r) => r.by_model && (r.regions || []).length) ? { icon: "ⓘ", short: t("locQuoteShort"), full: t("locQuote") } : null;
}

// The step that failed for a location record (its reason and figures); "" for a record without one (older answers).
function locWhy(rec) {
  if (!rec || !rec.reason) return "";
  const d = rec.diag || {};
  const key = rec.reason === "low_match" && d.page ? "locWhy_low_match_page" : "locWhy_" + rec.reason;
  if (!(key in I18N.en)) return "";
  const args = {
    low_match: [Math.round((d.coverage || 0) * 100), d.page],
    repeated: [d.alternatives || 2, d.page || ""],
    error: [rec.error || ""],
  }[rec.reason] || [d.value || ""];
  return t(key, ...args);
}

// Location records of the claims that cite source s (or of one claim) in an answer message.
function evidenceOf(msg, s, claimId) {
  const v = msg && msg._verification;
  if (!v) return [];
  const out = [];
  for (const c of v.details || []) {
    if (claimId ? c.id !== claimId : !(c.citations || []).includes(s.n)) continue;
    if (c.outcome !== "kept" && c.outcome !== "flagged") continue;
    for (const e of c.evidence || []) if (e.n === s.n) out.push({ claim: c, rec: e });
  }
  return out;
}

function markQuotes(html, quotes) {
  let out = html;
  for (const q of quotes || []) {
    const e = esc(q.replace(/\[\d+(?:\s*[,–-]\s*\d+)*\]/g, "").trim());
    if (e.length < 4) continue;
    const i = out.indexOf(e);
    if (i >= 0) out = out.slice(0, i) + `<mark>${e}</mark>` + out.slice(i + e.length);
  }
  return out;
}

async function showSource(s, msg, claimId, override) {
  const seq = ++state.viewSeq;
  showRight();
  const pane = $("#tab-source");
  $$(".cite-chip.active").forEach((c) => c.classList.remove("active"));
  const evSha = s.doc_id && !s.doc_sha ? (evidenceOf(msg, s, null).flatMap((x) => x.rec.regions || []).find((g) => g.doc_id === s.doc_id) || {}).doc_sha256 : "";
  const doc = s.doc_id ? await findDoc(evSha ? Object.assign({}, s, { doc_sha: evSha }) : s) : null;
  if (seq !== state.viewSeq) return;  // the user opened something else meanwhile
  const ev = override ? [] : evidenceOf(msg, s, claimId);
  const recs = override ? [override] : ev.map((x) => x.rec);
  const regions = [];
  for (const r of recs) for (const g of r.regions || []) {
    if (!regions.some((x) => x.page === g.page && JSON.stringify(x.rects) === JSON.stringify(g.rects))) {
      regions.push(doc && g.doc_id === s.doc_id ? Object.assign({}, g, { doc_id: doc.id }) : g);
    }
  }
  const quotes = recs.flatMap((r) => r.quotes || []);
  const label = s.page_label && s.page_label !== String(s.page_start) ? ` (${t("printed")}: ${s.page_label})` : "";
  const pages = s.page_start === s.page_end ? `${t("page")} ${s.page_start}${label}` : `${t("page")} ${s.page_start}–${s.page_end}`;
  const metaParts = [(s.entities || []).join(", "), s.doc_type && s.doc_type !== "base" ? s.doc_type.toUpperCase() : "", s.section,
    s.doc_id ? pages : "", kindLabel(s), s.verified === false ? t("unverified") : ""].filter(Boolean);
  const meta = metaParts.map(esc).join(" · ");
  let inputs = "";
  if (s.kind === "calc") {
    const recInputs = (recs[0] && recs[0].inputs) || (s.extra && s.extra.inputs) || [];
    inputs = `<div class="calc-inputs"><b>${t("inputs")}:</b><ul>${recInputs.map((inp, i) => `<li><code>${esc(inp.value)}</code> — ${
      (inp.sources || []).length ? inp.sources.map((n) => `<button type="button" class="cite" data-input="${i}" data-n="${n}">${n}</button>`).join("") : `<span class="flag">${t("noSource")}</span>`}</li>`).join("")}</ul></div>`;
  }
  const title = s.kind === "calc" ? t("calc") : s.kind === "user" ? t("userKind") : s.doc_title;
  // A PDF source shows its page (with the highlights) and nothing else: the extracted text stays in the index for
  // search, verification and evidence matching, it is just not repeated under the page. A source without a page
  // image (Markdown, DOCX, text) keeps its document info and the passage behind an "inspect" toggle.
  const isPdf = !!doc && /\.pdf$/i.test(doc.rel_path || doc.path || "");
  const inspect = (open) => `<details class="source-excerpt"${open ? " open" : ""}><summary>${t("inspectText")}</summary>
    <div class="source-text markdown">${markQuotes(renderMarkdown(s.text, false), quotes)}</div></details>`;
  let body = "";
  if (isPdf) body = `<div class="pv"></div>`;
  else if (s.doc_id && !doc) body = `<div class="verify warning doc-gone">${esc(t("docGone"))}</div>${inspect(true)}`;
  else if (s.doc_id) {
    body = `<div class="small muted no-page">${esc(t("noPageImage"))}</div>${state.info && state.info.desktop
      ? `<button type="button" class="ghost small src-open">${t("openOriginal")}</button>` : ""}${inspect(false)}`;
  } else body = `<div class="source-text markdown">${renderMarkdown(s.text, false)}</div>`;  // calculation / user input
  // Only the citation number and the document title above the page; section, pages, revision and how the source
  // relates to the question are in the title's tooltip.
  const tip = [metaParts.join(" · "), s.revision ? `rev ${s.revision}` : "", s.relation || ""].filter(Boolean).join("\n");
  pane.innerHTML = `<div class="source-card${isPdf ? " pdf" : ""}"><h3 class="source-title" title="${esc(tip)}">[${s.n}] ${esc(title)}</h3>
    ${isPdf ? "" : `<div class="source-meta">${meta}</div>`}${inputs}${body}</div>`;
  const srcOpen = $(".src-open", pane);
  if (srcOpen) srcOpen.addEventListener("click", () => postJSON(`/api/documents/${doc.id}/open`, {}).catch((e) => alert(e.message)));
  if (s.kind === "calc") {
    $$(".calc-inputs .cite", pane).forEach((b) => b.addEventListener("click", () => {
      const src = (msg._sources || []).find((x) => x.n === +b.dataset.n);
      const inp = ((recs[0] && recs[0].inputs) || [])[+b.dataset.input] || {};
      const loc = (inp.locations || []).find((l) => l.n === +b.dataset.n);
      if (src) showSource(src, msg, null, loc || { n: src.n, status: "not_located", regions: [], quotes: [inp.value] });
    }));
  }
  if (isPdf) {
    pageViewer($(".pv", pane), doc.id, s.page_start || 1, doc.n_pages,
      { sha: doc.sha256, regions, note: regions.length ? quoteNote(recs) : locNote(recs), fallback: () => inspect(true), toc: "src" });
  }
}

async function showDocument(id, page) {
  const seq = ++state.viewSeq;
  showRight();
  const d = await getJSON(`/api/documents/${id}`);
  if (seq !== state.viewSeq) return;  // the user opened something else meanwhile
  docCache[id] = Promise.resolve(d);
  const pane = $("#tab-source");
  const warn = (d.warnings || []).map((w) => `<li>${esc(w)}</li>`).join("");
  const isPdf = /\.pdf$/i.test(d.rel_path || d.path || "");
  pane.innerHTML = `<div class="source-card${isPdf ? " pdf" : ""}"><h3>${esc(d.title)} ${docTags(d)}</h3>
    <div class="source-meta">${esc(d.domain)} · ${d.n_pages} ${t("pages")} · ${d.n_chunks} ${t("chunks")} · ${esc(d.doc_date || "")}${
      (d.toc || []).length ? "" : ` · ${esc(t("noToc"))}`}</div>
    ${warn ? `<div class="verify warning"><ul>${warn}</ul></div>` : ""}<div class="pv"></div></div>`;
  const pv = $(".pv", pane);
  if (!isPdf) {  // no page image: document info + open, never an empty frame
    pv.innerHTML = `<div class="small muted no-page">${esc(t("noPageImage"))}</div>${state.info && state.info.desktop
      ? `<button type="button" class="ghost small src-open">${t("openOriginal")}</button>` : ""}`;
    const o = $(".src-open", pv);
    if (o) o.addEventListener("click", () => postJSON(`/api/documents/${d.id}/open`, {}).catch((e) => alert(e.message)));
    return;
  }
  pageViewer(pv, d.id, page || 1, d.n_pages, { sha: d.sha256, toc: "doc" });
}

// ------------------------------------------------------------------ chat
const scrollDown = () => { const m = $("#messages"); m.scrollTop = m.scrollHeight; };
// A finished answer is shown from its first line, not from the end of the chat.
const scrollToAnswer = (el) => {
  const m = $("#messages");
  m.scrollTop += el.getBoundingClientRect().top - m.getBoundingClientRect().top - 8;
};

function renderChips(el) {
  const wrap = $(".cites", el);
  wrap.innerHTML = "";
  const list = [...el._sources].sort((a, b) => (b.cited === true) - (a.cited === true) || a.n - b.n);
  for (const s of list) {
    if (el._final && s.cited === false && list.some((x) => x.cited)) continue;
    const b = document.createElement("button");
    b.className = "cite-chip" + (s.cited === false ? " uncited" : "");
    const where = s.kind === "calc" ? s.text.split("\n")[0] : s.kind === "user" ? t("loc_user").split(" — ")[0]
      : `${s.doc_title}${s.section ? " — " + s.section.split(" > ").pop() : ""} — ${t("page")} ${s.page_start}`;
    const ref = s.extra && s.extra.referenced_as ? refLabel(s.extra.referenced_as) : "";
    b.innerHTML = `<b>[${s.n}]</b> ${kindLabel(s) ? `<i>${esc(kindLabel(s))}</i> ` : ""}${esc(where)}${ref ? ` <span class="small muted">↪ ${esc(ref)}</span>` : ""}`;
    b.title = s.text.slice(0, 400);
    b.addEventListener("click", () => { showSource(s, el); b.classList.add("active"); });
    wrap.append(b);
  }
}

// Why a statement was removed, in the interface language. The verifier sends reason codes; the English reason
// texts are the fallback for answers saved by an older version.
const citeRefs = (ns) => (ns || []).map((n) => `[${n}]`).join(", ");
function claimReasons(c) {
  if (!c.codes || !c.codes.length) return (c.reasons || []).concat(c.judge && c.judge.error ? [c.judge.error] : []);
  return c.codes.map((k) => {
    let key = "rc_" + k.code;
    if (k.code === "no_citation" && k.inference) key = "rc_no_citation_inf";
    if (k.code === "value_not_found" && (k.elsewhere || []).length) key = "rc_value_elsewhere";
    if (k.code === "judge_cut_off" && k.thinking) key = "rc_judge_cut_off_thinking";
    const vals = { value: k.value ?? "", sources: citeRefs(k.sources), source: k.source ?? "", elsewhere: citeRefs(k.elsewhere),
      values: (k.values || []).join(", "), column: k.column ?? "", found: (k.found || []).join("/"), tokens: k.tokens ?? "", thinking: k.thinking ?? "" };
    let s = t(key);
    if (s === key) return k.detail || k.code;
    s = s.replace(/\{(\w+)\}/g, (_, n) => vals[n] ?? "");
    if (k.detail && k.code !== "judge_cut_off") s += " " + t(k.code === "judge_error" || k.code === "judge_no_verdict" ? "rcTechnical" : "rcDetail", k.detail);
    return s;
  });
}
function citeFixText(c) {
  return t("citeFixed", `[${c.citation_fix.added}]`, (c.citation_fix.values || []).join(", "));
}

function renderVerification(el, v, confidence) {
  const box = $(".verify", el);
  if (!v) { box.hidden = true; return; }
  box.hidden = false;
  box.className = "verify " + v.status;
  if (v.status === "greeting") { box.hidden = true; return; }
  if (v.status === "library") { box.innerHTML = `<div>${esc(t("vLibrary"))}</div>`; return; }     // nothing to verify, no judge
  const j = v.judge || {};
  let html = "";
  if (v.status === "supported") html = t("vSupported", v.kept);
  else if (v.status === "corrected") html = t("vCorrected", v.kept, (v.removed || []).length);
  else if (v.status === "not_found") html = t("vNotFound");
  else if (v.status === "clarify") html = t("vClarify");
  else if (v.status === "unverified") html = t("vUnverified");
  else if (v.status === "not_checked") html = (v.deterministic || {}).enabled === false ? t("vNotChecked") : t("vNotCheckedJudge");
  else if (v.status === "figure") html = t("vFigure", v.figure) + (v.supported ? " " + t("vFigureOthers", v.supported) : "");
  else html = t("vWarning", (v.flagged || []).length);
  const notes = [];
  if (v.status !== "clarify") {
    notes.push(!j.enabled ? t("judgeOff") : j.completed ? t("judgeDone") : j.called ? t("judgeFailed") : t("judgeNone"));
    if (j.retried) notes.push(t("judgeRetried", j.retried));
    if (v.regenerated) notes.push(t("vRegenerated"));
    if (v.citation_fixes) notes.push(t("vCiteFixed", v.citation_fixes));
    if (confidence != null) notes.push(`rerank ${(confidence * 100).toFixed(0)}%`);
  }
  html += `<div class="small">${notes.map(esc).join(" · ")}</div>`;
  // Only what stayed unresolved (answers saved by older versions list every failed try); a cut-off reply in words.
  const probs = j.problems === undefined ? null : j.problems.filter((k) => k.code === "judge_cut_off")
    .map((k) => k.thinking ? t("judgeCutThinking", k.tokens, k.thinking) : t("judgeCut", k.tokens));
  const errs = probs === null ? (j.errors || []) : probs.concat((j.errors || []).filter((e) => !/JudgeCutOff/.test(e)));
  if (errs.length) html += `<div class="small muted judge-errors">${esc(errs.join(" | "))}</div>`;
  const failed = (v.details || []).filter((c) => c.outcome === "removed" || c.outcome === "flagged");
  if (failed.length) {
    html += `<details><summary>${t("removedList")} (${failed.length})</summary><ul>${failed.map((c) =>
      `<li><span class="badge st-${c.status}">${esc(t("st_" + c.status))}</span> ${esc(c.text)}<br><span class="small">${esc(claimReasons(c).join(" "))}</span>${c.citation_fix && c.citation_fix.added ? `<br><span class="small muted">${esc(citeFixText(c))}</span>` : ""}</li>`).join("")}</ul></details>`;
  }
  const kept = (v.details || []).filter((c) => c.outcome === "kept" || c.outcome === "flagged");
  if (kept.length) {
    html += `<details><summary>${t("claimDetails")} (${kept.length})</summary><ul>${kept.map((c) => {
      const extra = [c.uses_user_input ? t("usesUser") : "", c.uses_calculation ? t("usesCalc") : ""].filter(Boolean).join(", ");
      const fix = c.citation_fix && c.citation_fix.added ? `<br><span class="small muted">${esc(citeFixText(c))}</span>` : "";
      // A cited source without a highlight: which step failed.
      const loc = (c.evidence || []).filter((e) => e.reason && (e.status === "not_located" || e.status === "ambiguous"))
        .map((e) => `<br><span class="small muted">${esc(t("claimLoc", e.n, `${t("locShort_" + e.status)} — ${locWhy(e)}`))}</span>`).join("");
      return `<li><span class="badge st-${c.status}">${esc(t("st_" + c.status))}</span> ${esc(c.text)}${extra ? ` <span class="small muted">(${esc(extra)})</span>` : ""}${fix}${loc}</li>`;
    }).join("")}</ul></details>`;
  }
  box.innerHTML = html;
}

function fmtDuration(sec) {
  if (sec == null || !Number.isFinite(sec)) return "";
  if (sec < 60) return t("durSec", sec < 10 ? sec.toFixed(1) : Math.round(sec));
  const m = Math.floor(sec / 60);
  return t("durMin", m, Math.round(sec - m * 60));
}
const fmtInt = (n) => Number(n || 0).toLocaleString(LANG === "tr" ? "tr-TR" : "en-US");

// Where an answer's time went: the stages in order, then the model calls of each stage (tokens, speed, wait for
// the first token). Counts marked ≈ are estimated from the text (the server reported no token usage).
function timingDetailHtml(ev) {
  const tm = ev.timings || {};
  const search = ["bm25", "vectors", "dense", "rerank"].reduce((a, k) => a + (tm[k] || 0), 0);
  const rows = [
    [t("tPlan"), tm.plan],
    [t("tSearch"), search || null],
    [t("tFigures"), tm.figures],
    [t(ev.thinking ? "tGenerateThink" : "tGenerate", tm.model_calls || 1), tm.generate],
    [tm.tool_calls ? t("tTools", tm.tool_calls) : "", tm.tool_calls ? tm.tools : null],
    [t("tVerify"), tm.verify],
    [t("tRegenerate"), tm.regenerate],
    [t("tLocate"), tm.locate],
  ].filter(([label, v]) => label && v != null);
  const m = ev.model;
  let html = m && m.name ? `<div class="small muted">${esc(t("tModel"))}: ${esc(t(m.mode === "fast" ? "modeFast" : "modeDeep"))} — ${esc(m.name)}</div>` : "";
  html += `<table>${rows.map(([label, v]) => `<tr><td>${esc(label)}</td><td class="num">${esc(fmtDuration(v))}</td></tr>`).join("")}`;
  html += `<tr><td><b>${esc(t("tTotal"))}</b></td><td class="num"><b>${esc(fmtDuration(tm.total))}</b></td></tr></table>`;
  const calls = ev.calls || {};
  const order = ["plan", "figure", "answer", "tools", "judge", "regenerate", "quote", "other"];
  const lines = Object.keys(calls).sort((a, b) => order.indexOf(a) - order.indexOf(b)).map((k) => {
    const c = calls[k];
    const approx = c.estimated ? "≈" : "";
    // The prompt the server read, and how much of it came from its prefix cache (only when the server reports it:
    // vLLM --enable-prompt-tokens-details).
    const prompt = c.prompt_tokens ? t("cPrompt", fmtInt(c.prompt_tokens))
      + (c.cached_tokens ? t("cCached", fmtInt(c.cached_tokens)) : "") : "";
    return t("cLine", t("cStage_" + k) || k, c.calls, fmtDuration(c.seconds), approx + fmtInt(c.completion_tokens),
      c.reasoning_tokens ? t("cThink", approx + fmtInt(c.reasoning_tokens)) : "",
      c.tokens_per_second ? t("cSpeed", c.tokens_per_second) : "",
      c.first_token_max ? t("cFirst", fmtDuration(c.first_token_max)) : "", prompt);
  });
  if (lines.length) {
    // the question's total: the same number the usage log records for it
    const total = Object.values(calls).reduce((n, c) => n + (c.completion_tokens || 0), 0);
    const approx = Object.values(calls).some((c) => c.estimated) ? "≈" : "";
    html += `<div class="calls">${esc(t("tCalls"))}:<br>${lines.map(esc).join("<br>")}`
      + `<br><b class="calls-total">${esc(t("cTotal", approx + fmtInt(total)))}</b></div>`;
  }
  return html;
}

function stageText(ev) {
  return { planning: t("stPlanning"), answering: t("stAnswering"), verifying: t("stVerifying"), locating: t("stLocating"),
    regenerating: t("stRegenerating", ev.failed || ""), tools_unsupported: t("stNoTools"),
    searching_more: t("stSearchingMore"), answering_again: t("stAnsweringAgain"), context_full: t("stContextFull") }[ev.stage] || "";
}

// A clarifying question waits for the user's reply: the next message is merged into the question it belongs to
// (the server decides; a new question of its own drops it). Shown above the input so it is never a surprise.
function setPending(p) {
  state.pendingClarify = p || null;
  const box = $("#pending-clarify");
  box.hidden = !state.pendingClarify;
  if (state.pendingClarify) $("#pending-text").textContent = t("pendingNote", state.pendingClarify.question);
}

function renderClarify(el, body, clar) {
  if (clar.questions && clar.questions.length) {
    body.innerHTML = `<p>${esc(clar.intro || "")}</p>`;
    const picks = {};
    const multi = clar.questions.length > 1;
    const send = document.createElement("button");
    const reply = () => clar.questions.map((q) => picks[q.kind]).filter(Boolean).join(", ");
    clar.questions.forEach((q, i) => {
      const block = document.createElement("div");
      block.className = "clarify-q";
      block.innerHTML = `<div>${multi ? `${i + 1}. ` : ""}${esc(q.text)}</div>`;
      if (q.options.length) {
        const row = document.createElement("div");
        row.className = "clarify";
        for (const o of q.options) {
          const b = document.createElement("button");
          b.className = "example";
          b.textContent = o.label;
          b.title = o.value;
          b.addEventListener("click", () => {
            if (!multi) { ask(o.value, clar.pending || null); return; }
            picks[q.kind] = picks[q.kind] === o.value ? null : o.value;
            $$("button", row).forEach((x) => x.classList.toggle("active", x === b && picks[q.kind] === o.value));
            send.disabled = !reply();
          });
          row.append(b);
        }
        block.append(row);
      }
      body.append(block);
    });
    const acts = document.createElement("div");
    acts.className = "clarify clarify-actions";
    if (multi && clar.questions.some((q) => q.options.length)) {
      send.className = "example";
      send.textContent = t("clarifySend");
      send.disabled = true;
      send.addEventListener("click", () => { const r = reply(); if (r) ask(r, clar.pending || null); });
      acts.append(send);
    }
    const dk = document.createElement("button");
    dk.className = "example";
    dk.textContent = t("dontKnow");
    dk.addEventListener("click", () => ask(clar.dont_know || t("dontKnow"), clar.pending || null));
    acts.append(dk);
    body.append(acts);
    const outro = document.createElement("p");
    outro.className = "small muted";
    outro.textContent = clar.outro || "";
    body.append(outro);
    return;
  }
  if (clar.options) {  // an older server: one list of ready-made questions
    const box = document.createElement("div");
    box.className = "clarify";
    for (const o of clar.options) {
      const b = document.createElement("button");
      b.className = "example";
      b.textContent = o.label;
      b.title = o.question;
      b.addEventListener("click", () => ask(o.question));
      box.append(b);
    }
    body.append(box);
  }
}

function newChat(note) {
  showTools(false);
  state.chatId++;  // events of an answer still streaming no longer touch the new chat
  if (state.stopAsk) state.stopAsk();  // the model stops working on it too
  if (state.abort) state.abort.abort();
  state.history = [];
  state.conv = emptyConv();
  setPending(null);
  $("#messages").innerHTML = note ? `<div class="empty" id="empty-state"><p>${esc(note)}</p></div>` : "";
  if (!$("#side-chats").hidden) renderChats();
}

// The final answer of a message (live, or from a saved conversation): answer, citations, verification, clarifying
// options, notice and the actions under it. Returns the answer text.
function renderFinal(el, ev, opts = {}) {
  const body = $(".body", el);
  el._final = true;
  $(".status", el).textContent = "";
  const text = ev.answer || "";
  body.innerHTML = renderMarkdown(text);
  $$("button.cite", body).forEach((b, i) => { const c = (ev.cite_claims || [])[i]; if (c != null) b.dataset.claim = c; });
  el._sources = ev.sources || el._sources || [];
  el._verification = ev.verification;
  renderChips(el);
  renderVerification(el, ev.verification, opts.confidence);
  if (ev.clarify) {
    renderClarify(el, body, ev.clarify);
    if (opts.live && ev.clarify.pending) setPending(ev.clarify.pending);
  }
  if (ev.notice) {
    const n = document.createElement("div");
    n.className = "notice";
    n.textContent = ev.notice;
    body.prepend(n);
  }
  if ((ev.figures || []).length) {      // where to look, not what they say
    const box = document.createElement("div");
    box.className = "rel-figs small";
    box.append(`${t("figRelated")}: `);
    for (const f of ev.figures) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ghost small";
      b.textContent = `${t("figName", f.label)}${f.title ? " — " + f.title : ""} · ${LANG === "tr" ? "s." : "p."} ${f.page}`;
      b.title = f.doc_title;
      b.addEventListener("click", async () => {
        const d = await findDoc(f);
        if (d) showDocument(d.id, f.page); else { b.disabled = true; b.title = t("docGone"); }
      });
      box.append(b);
    }
    body.append(box);
  }
  const acts = $(".msg-actions", el);
  acts.hidden = false;
  if (ev.timings && ev.timings.total) {
    const tb = $(".timing", acts);
    const detail = $(".timing-detail", el);
    tb.hidden = false;
    tb.textContent = t("timingShow", fmtDuration(ev.timings.total)) + (ev.model && ev.model.mode === "fast" ? t("timingFast") : "");
    tb.title = t("timingTitle");
    tb.addEventListener("click", () => {
      if (detail.hidden) detail.innerHTML = timingDetailHtml(ev);
      detail.hidden = !detail.hidden;
    });
  }
  $(".btn-copy", acts).addEventListener("click", (e) => {
    const refs = el._sources.filter((s) => s.cited).map((s) => `[${s.n}] ${s.doc_title} — ${s.section} — p.${s.page_start}`).join("\n");
    navigator.clipboard && navigator.clipboard.writeText(`${text}\n\n${refs}`);
    e.target.textContent = t("copied");
  });
  const turn = { q: opts.asked || ev.merged_question || "", final: ev };
  $$(".btn-export", acts).forEach((b) => {
    b.hidden = !!ev.clarify;        // a question asked back is no answer to hand on
    b.addEventListener("click", () => exportTurns(b, b.dataset.format, "", [turn], $(".fb-state", acts)));
  });
  const fbCtx = { question: ev.merged_question || opts.asked || "", answer: text,
    verification_status: (ev.verification || {}).status || "", sources: (el._sources || []).filter((s) => s.cited) };
  if ((state.info || {}).feedback_shared) $(".btn-fb-up", acts).title = `${t("fbUp")} — ${t("fbShared")}`;
  $(".btn-fb-up", acts).addEventListener("click", () => sendFeedback(el, fbCtx, "up"));
  $(".btn-fb-down", acts).addEventListener("click", () => openFeedback(el, fbCtx));
  return text;
}

// ------------------------------------------------------------------ conversations (Sohbetler)
// Kept on this computer, per user (server: user settings folder/chats); never in the library or the usage log.
const randomId = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
const emptyConv = () => ({ id: randomId(), title: "", created: new Date().toISOString(), turns: [] });
async function saveConv(conv) {
  if (!conv.turns.length) return;
  if (!conv.title) conv.title = conv.turns[0].q.slice(0, 120);
  try { await postJSON(`/api/chats/${conv.id}`, conv, "PUT"); }
  catch (e) { console.warn("conversation not saved:", e.message); return; }
  if (!$("#side-chats").hidden) renderChats();
}
function msgElement(question) {
  const u = document.createElement("div");
  u.className = "msg user";
  u.textContent = question;
  const el = $("#tpl-answer").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", el).forEach((x) => { x.textContent = t(x.dataset.i18n); });
  $$("[data-i18n-title]", el).forEach((x) => { x.title = t(x.dataset.i18nTitle); x.setAttribute("aria-label", x.title); });
  el._sources = [];
  el._final = false;
  $("#messages").append(u, el);
  return el;
}
async function openConv(id) {
  showTools(false);
  let conv;
  try { conv = await getJSON(`/api/chats/${encodeURIComponent(id)}`); }
  catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); return; }
  newChat(null);
  state.conv = conv;
  $("#messages").innerHTML = "";
  for (const turn of conv.turns || []) {
    const el = msgElement(turn.q);
    if (turn.final) {
      const text = renderFinal(el, turn.final, { confidence: turn.confidence, asked: turn.asked || turn.q, live: false });
      state.history.push({ role: "user", content: turn.asked || turn.q }, { role: "assistant", content: text });
    } else {
      const n = document.createElement("div");
      n.className = turn.cancelled ? "notice stopped" : "verify warning";
      if (turn.cancelled) n.textContent = t("stoppedNote");
      else n.innerHTML = errorHtml(turn.error || "", turn.errorCode);
      $(".body", el).append(n);
    }
  }
  state.history = state.history.slice(-12);
  const last = $$("#messages .msg.assistant");
  if (last.length) scrollToAnswer(last[last.length - 1]); else scrollDown();
  renderChats();
}
async function renderChats() {
  const box = $("#chat-list");
  const q = $("#chat-filter").value.trim();
  let list = [];
  try { list = (await getJSON("/api/chats" + (q ? `?q=${encodeURIComponent(q)}` : ""))).chats || []; }
  catch (e) { box.innerHTML = `<p class="small bad">${esc(e.message)}</p>`; return; }
  if (q !== $("#chat-filter").value.trim()) return;     // typed on meanwhile: the later answer counts
  if (!list.length) { box.innerHTML = `<p class="muted small">${esc(t(q ? "chatsNotFound" : "chatsNone"))}</p>`; return; }
  box.innerHTML = "";
  for (const c of list) {
    const row = document.createElement("div");
    row.className = "chat-item" + (state.conv && state.conv.id === c.id ? " active" : "");
    row.dataset.id = c.id;
    row.innerHTML = `<div class="chat-text"><span class="chat-title"></span><span class="chat-meta">${esc(fmtTime(c.updated))} · ${esc(t("chatsTurns", c.turns))}</span></div>
      <button type="button" class="ghost icon small chat-del" title="${esc(t("chatsDelete"))}" aria-label="${esc(t("chatsDelete"))}">🗑</button>`;
    $(".chat-title", row).textContent = c.title || "—";
    $(".chat-title", row).title = c.title || "";
    if (c.found) { const f = document.createElement("span"); f.className = "chat-found"; f.textContent = c.found; $(".chat-text", row).append(f); }
    row.addEventListener("click", (e) => { if (!e.target.closest(".chat-del")) openConv(c.id); });
    $(".chat-del", row).addEventListener("click", async () => {
      if (!confirm(t("chatsDeleteConfirm", c.title || ""))) return;
      try { await api(`/api/chats/${encodeURIComponent(c.id)}`, { method: "DELETE" }); } catch (e) { alert(e.message); return; }
      if (state.conv && state.conv.id === c.id) newChat(t("newChatStarted"));
      renderChats();
    });
    box.append(row);
  }
}
function showSide(page) {
  $$(".side-tab").forEach((b) => {
    const on = b.dataset.side === page;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", String(on));
  });
  $$(".side-page").forEach((x) => { x.hidden = x.id !== page; });
  if (page === "side-chats") renderChats();
}

// `reply`: the clarifying question this message answers (an option button of that question); by default the one
// pending above the input.
async function ask(question, reply) {
  if (state.busy || !question.trim()) return;
  state.busy = true;
  const chat = state.chatId;
  const ctrl = new AbortController();
  state.abort = ctrl;
  const pendingClarify = reply !== undefined ? reply : state.pendingClarify;
  setPending(null);
  let asked = question;
  $("#btn-send").disabled = true;
  $("#btn-send").hidden = true;
  const stopBtn = $("#btn-stop");
  stopBtn.hidden = false;
  stopBtn.disabled = true;   // until the server says which answer this is
  stopBtn.textContent = t("stop");
  const empty = $("#empty-state");
  if (empty) empty.remove();
  const el = msgElement(question);
  // Thinking and searches are not shown in the chat: they are kept for Settings › Thinking and searches.
  const trace = { question, at: new Date(), plan: "", reasoning: "", tools: [], sources: [], status: "" };
  // Every question is saved in the conversation it was asked in (Sohbetler), once it has an outcome.
  const conv = state.conv;
  let recorded = false;
  const record = (outcome) => {
    if (recorded) return;
    recorded = true;
    conv.turns.push(Object.assign({ q: question, asked, at: new Date().toISOString(), confidence }, outcome));
    saveConv(conv);
  };
  state.traces.unshift(trace);
  state.traces.length = Math.min(state.traces.length, 50);
  const body = $(".body", el);
  const status = $(".status", el);
  let text = "";
  let confidence = null;
  let pending = false;
  // The streamed draft is progress only: it is shown collapsed and greyed, never as the answer.
  const render = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      if (el._final) return; // a draft frame queued before the final answer must not overwrite it
      let d = $(".draft-box", body);
      if (!d) {
        body.innerHTML = `<details class="draft-box"><summary>${t("showDraft")} <span class="small muted draft-len"></span></summary><div class="markdown draft"></div></details>`;
        d = $(".draft-box", body);
      }
      $(".draft", d).innerHTML = renderMarkdown(text, false);
      $(".draft-len", d).textContent = text ? `(${text.length})` : "";
      scrollDown();
    });
  };
  scrollDown();
  const elapsed = $(".elapsed", el);
  const started = Date.now();
  const tick = () => { elapsed.hidden = false; elapsed.textContent = t("elapsed", fmtDuration((Date.now() - started) / 1000)); };
  const timer = setInterval(tick, 1000);
  let askId = null;
  const stop = () => {
    if (!askId) return;
    stopBtn.disabled = true;
    stopBtn.textContent = t("stopping");
    postJSON(`/api/ask/${askId}/stop`, {}).catch(() => {});
  };
  stopBtn.onclick = stop;
  state.stopAsk = stop;

  const handle = (ev) => {
    switch (ev.type) {
      case "started": askId = ev.id; stopBtn.disabled = false; break;
      case "cancelled": {
        el._final = true;
        trace.status = "cancelled";
        record({ cancelled: true });
        status.textContent = "";
        const n = document.createElement("div");
        n.className = "notice stopped";
        n.textContent = t("stoppedNote");
        body.prepend(n);
        break;
      }
      case "status": status.textContent = stageText(ev); break;
      case "plan": {
        const s = ev.scope || {};
        const parts = [];
        if (s.missing && s.missing.length) parts.push(t("scopeMissing", esc(s.missing.join(", "))));
        if (s.reason === "entity") parts.push(t("scopeEntity", esc((s.entities || []).join(", "))));
        else if (s.reason === "user" || (s.buckets || []).length) parts.push(t("scopeUser"));
        else if (s.reason === "domain") parts.push(t("scopeDomain", esc((s.domains || []).join(", "))));
        else parts.push(t("scopeAll"));
        if (ev.merged_question) { asked = ev.merged_question; parts.push(esc(t("mergedAs", ev.merged_question))); }
        if ((ev.plan.carried_entities || []).length) parts.push(esc(t("carried", ev.plan.carried_entities.join(", "))));
        if (ev.plan.english && ev.plan.english !== ev.plan.question) parts.push(`${t("searchAs")}: “${esc(ev.plan.english)}”`);
        if (ev.thinking) parts.push(t("thinkingOn"));
        trace.plan = parts.join(" · ");
        break;
      }
      // The sources are listed with the answer (renderFinal), not one by one while it is being written.
      case "sources": el._sources = ev.sources; trace.sources = el._sources; confidence = ev.confidence; break;
      case "sources_add": el._sources = el._sources.concat(ev.sources); trace.sources = el._sources; break;
      case "reasoning": trace.reasoning += ev.text; break;
      case "tool": trace.tools.push(`${ev.name}: ${ev.summary}`); break;
      case "draft": status.textContent = t("draftProgress"); text += ev.text; render(); break;
      case "draft_reset": text = ""; render(); break;
      case "clarify": el._clarify = ev; break;
      case "final": {
        const clarified = Object.assign({}, ev, { clarify: ev.clarify || el._clarify || null });
        text = renderFinal(el, clarified, { confidence, asked, live: chat === state.chatId });
        trace.sources = el._sources;
        trace.status = (ev.verification || {}).status || "final";
        if (chat === state.chatId) {
          state.history.push({ role: "user", content: asked }, { role: "assistant", content: text });
          state.history = state.history.slice(-12);
        }
        record({ final: clarified });
        break;
      }
      case "error": el._final = true; trace.status = "error"; status.textContent = ""; body.innerHTML = `<div class="verify warning">${errorHtml(ev.message, ev.code)}</div>`; record({ error: ev.message, errorCode: ev.code || "" }); break;
      default: break;
    }
  };

  try {
    const res = await api("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, signal: ctrl.signal,
      body: JSON.stringify(Object.assign({ question, history: state.history.slice(-6), stream: true,
        clarification: pendingClarify, mode: chatMode() }, scope())) });
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        const data = chunk.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("");
        if (data) handle(JSON.parse(data));
      }
    }
    // The stream ended without an outcome (the app's own server stopped): never leave the draft standing as if it were one.
    if (!recorded) handle({ type: "error", message: "the connection closed before the answer was complete", code: "answer_broken" });
  } catch (e) {
    el._final = true;  // a draft frame still queued must not replace the error
    status.textContent = "";
    body.innerHTML = `<div class="verify warning">${t("errorPrefix")}: ${esc(e.message)}</div>`;
    record(chat !== state.chatId ? { cancelled: true } : { error: e.message });
  } finally {
    if (!trace.status) trace.status = "error";
    clearInterval(timer);
    elapsed.hidden = true;
    if (state.abort === ctrl) state.abort = null;
    if (state.stopAsk === stop) state.stopAsk = null;
    state.busy = false;
    stopBtn.hidden = true;
    stopBtn.onclick = null;
    $("#btn-send").hidden = false;
    $("#btn-send").disabled = false;
    if (chat === state.chatId) scrollToAnswer(el);
  }
}

// ------------------------------------------------------------------ jobs / adding documents
// Indexing runs on the server in the background; this only polls, so the window never freezes.
let jobChain = Promise.resolve();
function pollJob(job, title) {
  const run = jobChain.then(() => followJob(job, title));
  jobChain = run.catch(() => {});
  return run;
}
async function followJob(job, title) {
  const box = $("#job-box");
  box.hidden = false;
  $("#job-title").textContent = title || t("jobIndex");
  const log = $("#job-log");
  let j = null;
  for (;;) {
    await new Promise((r) => setTimeout(r, 900));
    await whenShown();
    j = await getJSON(`/api/jobs/${job}`);
    const p = j.progress || {};
    const pct = p.total ? Math.round((100 * (p.done || 0)) / p.total) : (j.status === "done" ? 100 : 5);
    $("#job-bar").style.width = `${pct}%`;
    $("#job-now").textContent = p.phase === "scan" ? t("jobScan")
      : p.file ? `${p.bucket || t("generalBucket")} · ${p.file} (${(p.done || 0) + 1}/${p.total})` : (p.total ? `${p.done}/${p.total}` : "");
    $("#job-errors").textContent = p.errors ? t("jobErrors", p.errors) : "";
    log.textContent = j.messages.slice(-300).join("\n");
    log.scrollTop = log.scrollHeight;
    if (j.status === "done" || j.status === "failed" || j.status === "cancelled") break;
  }
  const r = j.report || {};
  $("#job-title").textContent = j.status === "done" && !Object.keys(r.failed || {}).length ? t("jobDoneTitle") : t("jobFailedTitle");
  $("#job-bar").style.width = "100%";
  if (r.summary) {
    $("#job-now").textContent = t("reportLine", (r.added || []).length, (r.updated || []).length, r.unchanged || 0,
      (r.reused || []).length, (r.missing || []).length, (r.unreachable || []).length, Object.keys(r.failed || {}).length);
    const failed = Object.entries(r.failed || {});
    $("#job-errors").innerHTML = failed.slice(0, 20).map(([k, v]) => `<div title="${esc(v)}">✕ ${esc(k.replace(/^@\d+\//, ""))}</div>`).join("")
      + `<button type="button" class="ghost small" id="btn-job-quality">${esc(t("qOpenReport"))}</button>`;
    $("#btn-job-quality").addEventListener("click", openQuality);
  } else if (j.status === "failed") {
    $("#job-errors").textContent = j.messages.slice(-1)[0] || "";
  }
  await loadInfo();
  await loadDocs();
  return j;
}

async function addFiles() {
  const collection = $("#add-collection").value.trim() || "general";
  try {
    if (desk()) {
      const paths = await desk().pick_files();
      if (!paths || !paths.length) return;
      const r = await postJSON("/api/sources/add", { paths, collection });
      await pollJob(r.job);
    } else {
      $("#add-file-input").click();
    }
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}
async function uploadFiles(files) {
  const collection = $("#add-collection").value.trim() || "general";
  for (const f of files) {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("domain", collection);
    try { const r = await (await api("/api/upload", { method: "POST", body: fd })).json(); await pollJob(r.job); }
    catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
  }
}

function planHtml(plan) {
  const counts = (plan && plan.counts) || {};
  const order = ["new", "changed", "settings", "check", "moved", "duplicate", "restored", "touched", "unchanged", "missing", "unreachable"];
  const rows = order.filter((k) => counts[k]).map((k) => `<li><b>${counts[k]}</b> ${esc(t("act_" + k))}</li>`).join("");
  return rows ? `<h3>${t("planTitle")}</h3><ul class="plan-list">${rows}</ul><p class="small muted">${t("apiNote")}</p>` : "";
}

function scanHtml(sc) {
  if (!sc.reachable) return `<div class="verify warning">${esc(t("notReachable", sc.error || sc.root))}</div>`;
  const rows = (sc.buckets || []).map((b) => `<tr><td>${esc(bucketName(b))}</td><td class="num">${b.documents}</td>
    <td class="small muted">${esc((b.folders || []).slice(0, 6).join(", "))}${(b.folders || []).length > 6 ? " …" : ""}</td></tr>`).join("");
  const notes = [];
  if (sc.unsupported_count) notes.push(`<li title="${esc((sc.unsupported || []).join("\n"))}">${esc(t("unsupportedN", sc.unsupported_count))}</li>`);
  if ((sc.empty_dirs || []).length) notes.push(`<li title="${esc(sc.empty_dirs.join("\n"))}">${esc(t("emptyDirsN", sc.empty_dirs.length))}</li>`);
  if ((sc.skipped_links || []).length) notes.push(`<li title="${esc(sc.skipped_links.join("\n"))}">${esc(t("linksN", sc.skipped_links.length))}</li>`);
  if ((sc.unreadable || []).length) notes.push(`<li class="bad" title="${esc(sc.unreadable.join("\n"))}">${esc(t("unreadableN", sc.unreadable.length))}</li>`);
  return `${rows ? `<table class="bucket-table"><thead><tr><th>${t("colBucket")}</th><th>${t("colDocs")}</th><th>${t("colFolders")}</th></tr></thead><tbody>${rows}</tbody></table>`
    : `<p>${t("nothingFound")}</p>`}<p class="small"><b>${esc(t("totalDocs", sc.documents))}</b></p>${notes.length ? `<ul class="small scan-notes">${notes.join("")}</ul>` : ""}`;
}

function confirmDialog(title, html, canGo, go = "") {
  return new Promise((resolve) => {
    const dlg = $("#dlg-folder");
    $("#folder-title").textContent = title;
    $("#folder-body").innerHTML = html;
    $("#folder-status").textContent = "";
    $("#btn-folder-go").disabled = !canGo;
    $$("#dlg-folder [data-i18n]").forEach((x) => { x.textContent = t(x.dataset.i18n); });
    if (go) $("#btn-folder-go").textContent = go;
    const done = () => { dlg.removeEventListener("close", done); resolve(dlg.returnValue === "default"); };
    dlg.addEventListener("close", done);
    dlg.returnValue = "";
    dlg.showModal();
  });
}

async function addFolder() {
  let path = null;
  try {
    if (desk()) path = await desk().pick_folder();
    else path = prompt(t("folderPrompt"), "");
    if (!path) return;
    const pv = await postJSON("/api/folders/preview", { path });
    const ok = await confirmDialog(t("folderTitle", path), `<p class="small muted">${t("folderIntro")}</p>${scanHtml(pv.scan)}${pv.known ? planHtml(pv.plan) : ""}`,
      pv.scan.reachable && pv.scan.documents > 0);
    if (!ok) return;
    const r = await postJSON("/api/folders", { path });
    await pollJob(r.job, `${t("jobIndex")}: ${path}`);
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}

async function rescan(rebuild) {
  try {
    const pv = await postJSON("/api/rescan/preview", {});
    const roots = pv.roots.filter((r) => !r.library || r.scan.documents || r.plan.counts.missing);
    const body = roots.map((r) => `<div class="rescan-root"><div class="small"><b>${esc(r.root)}</b></div>${r.scan.reachable && !rebuild ? planHtml(r.plan) : scanHtml(r.scan)}</div>`).join("");
    const total = roots.reduce((n, r) => n + (r.scan.documents || 0), 0);
    const note = rebuild ? `<div class="verify warning rebuild-note">${esc(t("rebuildNote", total))}</div>` : "";
    const ok = await confirmDialog(t(rebuild ? "rebuild" : "rescanTitle"), note + (body || `<p>${t("nothingFound")}</p>`), true);
    $("#lib-rebuild").checked = false;     // for this time only: left ticked, the next small rescan took hours
    if (!ok) return;
    const r = await postJSON("/api/rescan", { rebuild: !!rebuild });
    await pollJob(r.job, t("rescan"));
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}

// ------------------------------------------------------------------ indexing quality report
// What the last indexing runs did and, per document, what its last processing produced. Counts only: no answer
// accuracy is claimed, and every ratio names its denominator.
const QFAIL = { failed: 0, partial: 1, none: 2, ok: 3 };
function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString(LANG === "tr" ? "tr-TR" : "en-GB");
}
function qIssue(it) {
  const fill = (s) => String(s).replace(/\{(\w+)\}/g, (_, k) => (it[k] ?? "") === "" ? "?" : (k === "pages" ? it[k].join(", ") : it[k]));
  const text = fill(t("qi_" + it.code));
  const act = it.code === "vlm_failed" && it.cut_off ? t("qa_vlm_cut") : t("qa_" + it.code);
  return { text, act: act && act !== "qa_" + it.code ? act : "" };
}
function qRunHtml(run) {
  const q = run.summary || {};
  const v = q.vlm || {}, tb = q.tables || {}, st = q.stage_failures || {}, em = q.embedding || {};
  const n = tb.rows ? Math.round((100 * tb.rows_verified) / tb.rows) : 0;
  const pct = tb.rows ? (LANG === "tr" ? ` (%${n})` : ` (${n}%)`) : "";
  const lines = [t("qDocsLine", q.processed || 0, q.added || 0, q.updated || 0, q.skipped_unchanged || 0, q.reused || 0,
    q.partial || 0, q.failed || 0, q.unreachable || 0, q.missing || 0)];
  if (v.enabled === false) lines.push(t("qVlmOff"));
  else lines.push(t("qVlmLine", v.documents || 0, v.selected || 0, v.cached || 0, v.with_tables || 0, v.no_table || 0,
    v.failed || 0, v.filtered_out || 0, v.over_limit || 0));
  lines.push(t("qTablesLine", tb.extracted || 0, tb.grounded || 0, tb.not_grounded || 0));
  if (tb.rows) lines.push(t("qRowsLine", tb.rows_verified || 0, tb.rows, pct, tb.rows_unverified || 0));
  if (Object.values(st).some((n) => n)) lines.push(t("qStages", st.read || 0, st.parse || 0, st.embedding || 0, st.index_write || 0, st.other || 0));
  if (em.embedded || em.reused) lines.push(t("qEmb", em.embedded || 0, em.reused || 0));
  if ((q.unreachable_folders || []).length) lines.push(t("qUnreachableFolders", q.unreachable_folders.join("; ")));
  if (q.retry) {
    const res = Object.entries(q.retry).map(([k, r]) => `${k.replace(/^@\d+\//, "")}: ${t("qRes_" + (r.result || "ok"))}`);
    if (res.length) lines.push(t("qRetryDone", res.join(" · ")));
  }
  return lines.map((l) => `<p>${esc(l)}</p>`).join("");
}
function qDocHtml(d) {
  const q = d.quality;
  const st = q ? q.status : "none";
  const data = (q && q.data) || {};
  const head = `<div class="q-head"><span class="q-st ${st}">${esc(t("qSt_" + st))}</span><b>${esc(d.title)}</b>
    <span class="muted small">${esc(d.bucket || t("generalBucket"))} · ${esc(d.rel_path)}</span>
    ${q ? `<span class="muted small">${esc(t("qProcessed", fmtTime(q.processed_at)))}</span>` : ""}
    ${q && q.needs_reprocess ? `<span class="pill">${esc(t("qNeeds"))}</span>` : ""}</div>`;
  const items = [];
  if (!q) items.push(`<li class="muted">${esc(t("qNoRecord"))}</li>`);
  if (d.missing) items.push(`<li>${esc(t("qMissingFile"))}</li>`);
  if (q && q.status === "failed") items.push(`<li>${esc(q.index_kept ? t("qKept", fmtTime(q.last_ok_at)) : t("qNotIndexed"))}</li>`);
  const v = data.vlm || (data.previous || {}).vlm;
  if (q && v) {
    if (v.enabled === false) items.push(`<li class="muted">${esc(v.off_reason === "not_pdf" ? t("qVlmDocNotPdf") : t("qVlmDocOff"))}</li>`);
    else items.push(`<li class="muted">${esc(t("qVlmDoc", (v.selected || []).length, (v.with_tables || []).length, (v.no_table || []).length,
      Object.keys(v.failed || {}).length, v.filtered_out || 0, (v.over_limit || []).length))}</li>`);
  }
  const tb = data.tables || (data.previous || {}).tables;
  if (q && tb && tb.extracted) items.push(`<li class="muted">${esc(t("qTablesDoc", tb.extracted, tb.grounded || 0, tb.rows_verified || 0, tb.rows || 0))}</li>`);
  if (data.retry) items.push(`<li class="muted">${esc(t("qRetried", fmtTime(data.retry.at)))}</li>`);
  for (const it of (data.issues || []).filter((x) => x.code !== "vlm_disabled")) {
    const { text, act } = qIssue(it);
    const go = d.doc_id && d.pdf && !d.missing && it.page ? `<button type="button" class="ghost small goto" data-doc="${d.doc_id}" data-page="${it.page}">${esc(t("qGoto"))}</button>` : "";
    items.push(`<li>${esc(text)}${go}${act ? `<br><span class="q-act small">${esc(t("qAction"))} ${esc(act)}</span>` : ""}</li>`);
  }
  return `<div class="q-doc ${st}">${head}<ul>${items.join("")}</ul></div>`;
}
let QUALITY = null;
function renderQuality() {
  const r = QUALITY;
  if (!r) return;
  const run = $("#q-run");
  if (!r.available) {
    run.innerHTML = `<p>${esc(t("qUnavailable"))}</p>`;
  } else if (!r.runs.length) {
    run.innerHTML = `<p>${esc(t("qNone"))}</p>`;
  } else {
    const last = r.runs[0];
    run.innerHTML = `<h3>${esc(t("qLastRun"))}: ${esc(t("qKind_" + last.kind) !== "qKind_" + last.kind ? t("qKind_" + last.kind) : last.kind)} · ${esc(fmtTime(last.finished_at || last.started_at))} · ${esc(t("qRun_" + last.status))}</h3>${qRunHtml(last)}`
      + (r.runs.length > 1 ? `<details class="q-runs"><summary class="small">${esc(t("qRuns"))}</summary><ul>${r.runs.slice(1).map((x) =>
        `<li>${esc(fmtTime(x.finished_at || x.started_at))} · ${esc(t("qKind_" + x.kind))} · ${esc(t("qRun_" + x.status))} · ${esc(t("qDocsLine", ...["processed", "added", "updated", "skipped_unchanged", "reused", "partial", "failed", "unreachable", "missing"].map((k) => (x.summary || {})[k] || 0)))}</li>`).join("")}</ul></details>` : "");
  }
  const box = $("#q-retry");
  const plan = r.retry || [];
  box.hidden = !r.available;
  if (r.available) {
    const docs = plan.filter((p) => p.scope !== "folder");
    const pages = docs.filter((p) => p.scope === "pages");
    const lines = plan.length ? [t("qRetryScope", docs.length, pages.length, pages.reduce((a, p) => a + p.pages.length, 0), docs.length - pages.length)] : [t("qRetryNone")];
    const folders = plan.filter((p) => p.scope === "folder").length;
    if (folders) lines.push(t("qRetryFolders", folders));
    if (plan.length) lines.push(t("qRetryKeep"));
    box.innerHTML = `<h3>${esc(t("qRetryTitle"))}</h3>${lines.map((l) => `<p>${esc(l)}</p>`).join("")}
      <div class="row"><button type="button" id="btn-q-retry"${!plan.length || r.read_only ? " disabled" : ""}>${esc(t("qRetryTitle"))}</button></div>`;
    $("#btn-q-retry").addEventListener("click", retryFailed);
  }
  const all = $("#q-all").checked;
  const docs = (r.documents || []).slice().sort((a, b) => QFAIL[a.quality ? a.quality.status : "none"] - QFAIL[b.quality ? b.quality.status : "none"]
    || String(a.title).localeCompare(String(b.title)));
  const shown = docs.filter((d) => all || !d.quality || d.quality.status !== "ok" || d.missing || (d.quality.data.issues || []).some((i) => i.code !== "vlm_disabled"));
  $("#q-count").textContent = `${shown.length}/${docs.length}`;
  $("#q-docs").innerHTML = shown.map(qDocHtml).join("");
  $$("#q-docs .goto").forEach((b) => b.addEventListener("click", () => {
    $("#dlg-quality").close();
    showDocument(+b.dataset.doc, +b.dataset.page);
  }));
}
async function loadGaps() {
  const box = $("#q-gaps-list");
  box.textContent = "…";
  try {
    const list = (await getJSON("/api/library/gaps")).standards;
    const place = (d) => `<button type="button" class="ghost small goto" data-doc="${+d.doc_id}" data-page="${+d.page}">${esc(d.title)} · ${LANG === "tr" ? "s." : "p."} ${+d.page}</button>`;
    box.innerHTML = list.length ? `<ul>${list.map((g) => `<li><b>${esc(g.name)}</b> <span class="muted small">${esc(t("gapsLine", g.n_documents, g.count))}</span><br>${g.documents.map(place).join(" ")}</li>`).join("")}</ul>`
      : `<p>${esc(t("gapsNone"))}</p>`;
    $$("#q-gaps-list .goto").forEach((b) => b.addEventListener("click", () => {
      $("#dlg-quality").close();
      showDocument(+b.dataset.doc, +b.dataset.page);
    }));
  } catch (e) { box.textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function openQuality() {
  const dlg = $("#dlg-quality");
  if (!dlg.open) dlg.showModal();
  $("#q-status").textContent = "…";
  try {
    QUALITY = await getJSON("/api/quality");
    renderQuality();
    $("#q-status").textContent = "";
  } catch (e) { $("#q-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function retryFailed() {
  try {
    $("#btn-q-retry").disabled = true;
    const r = await postJSON("/api/quality/retry", {});
    await pollJob(r.job, t("qRetryRunning"));
    if ($("#dlg-quality").open) await openQuality();
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}

// ------------------------------------------------------------------ settings dialog
let SETTINGS = null;
// The shared key as typed in Settings, or the stored one (MASK: the server uses it) when that window was not opened.
const probeKey = () => { const k = $("#set-api-key"); return k.dataset.loaded ? k.value : MASK; };
function svcCard(svc) {
  const div = document.createElement("div");
  div.className = "svc";
  div.dataset.svc = svc;
  const s = SETTINGS[svc];
  const fast = svc === "llm_fast";
  const extra = svc === "vision" ? `<label><input type="checkbox" class="same"> ${t("sameAsChat")}</label>`
    : svc === "reranker" ? `<label><input type="checkbox" class="enabled"> ${t("enabled")}</label>`
    : fast ? `<p class="hint">${esc(t("fastHint"))}</p>` : "";
  div.innerHTML = `<h3>${t("svc_" + svc)}</h3>${extra}
    <label>${t("baseUrl")}<input class="url" value="${esc(s.base_url)}" placeholder="${fast ? esc(t("fastSameServer")) : "http://server:8000/v1"}"></label>
    <label>${t("model")}<div class="row"><select class="model"></select><button type="button" class="ghost load">${t("modelsLoad")}</button><button type="button" class="ghost test">${t("test")}</button></div></label>
    <label class="insecure-row"><input type="checkbox" class="insecure"> ${t("insecure")}</label>
    <div class="result"></div>`;
  $(".insecure", div).checked = s.verify_ssl === false;
  const same = $(".same", div);
  if (same) {
    same.checked = !s.base_url && !s.model;
    const sync = () => $$(".url,.model,.load,.test,.insecure", div).forEach((x) => { x.disabled = same.checked; });
    same.addEventListener("change", sync);
    sync();
  }
  const en = $(".enabled", div);
  if (en) en.checked = !!s.enabled;
  const sel = $(".model", div);
  const setOptions = (models) => {
    const cur = s.model;
    const opts = [...new Set([...(models || []), ...(cur ? [cur] : [])])];
    sel.innerHTML = `<option value=""></option>` + opts.map((m) =>
      `<option value="${esc(m)}" ${m === cur ? "selected" : ""}>${esc(m)}${models && !models.includes(m) ? " " + t("notOnServer") : ""}</option>`).join("");
  };
  setOptions(null);
  const load = async () => {
    const res = $(".result", div);
    res.className = "result";
    res.textContent = "…";
    try {
      const r = await postJSON("/api/settings/models", probe());
      s.model = sel.value || s.model;
      if (r.ok) { setOptions(r.models); res.textContent = `${r.models.length} model`; }
      else showError(res, r, t("noModels"));
    } catch (e) { res.className = "result bad"; res.textContent = e.message; }
  };
  const probe = (extra) => Object.assign({ service: svc, base_url: $(".url", div).value, api_key: probeKey(),
    verify_ssl: !$(".insecure", div).checked }, extra || {});
  const showError = (res, r, prefix) => {
    res.className = "result bad";
    const key = "err_" + (r.code === "connect" ? "probe_connect" : r.code);
    const hint = I18N[LANG][key] || I18N.en[key];
    res.innerHTML = `<div class="hint-text">✕ ${esc(hint || prefix || "")}</div>` +
      (r.error ? `<details><summary>${t("details")}</summary>${esc(r.error)}</details>` : "");
    if (r.code === "tls_untrusted" && /^https:/i.test($(".url", div).value.trim())) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ghost small";
      b.textContent = t("trustServer");
      b.addEventListener("click", () => trustFlow(res));
      res.append(b);
    }
  };
  const trustFlow = async (res) => {
    const base = $(".url", div).value.trim();
    const info = await postJSON("/api/settings/certificate", { base_url: base });
    if (!info.ok) { showError(res, info); return; }
    const leaf = info.chain[0];
    const panel = document.createElement("div");
    panel.className = "cert-panel";
    const rows = [[t("certSubject"), leaf.subject + (leaf.self_signed ? ` (${t("certSelf")})` : "")], [t("certIssuer"), leaf.issuer],
      [t("certNames"), (leaf.names || []).join(", ")], [t("certValid"), `${leaf.not_before} → ${leaf.not_after}`]];
    panel.innerHTML = `<b>${t("certTitle")}</b> — ${esc(info.host)}:${info.port}
      <dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v || "—")}</dd>`).join("")}
      <dt>${t("certFp")}</dt><dd><code>${esc(leaf.sha256)}</code></dd></dl>
      <div>${info.verify.ok ? t("certAlreadyOk") : t("certCheck")}</div>
      <div class="row" style="margin-top:6px"><button type="button" class="do-trust">${t("trust")}</button><button type="button" class="ghost no-trust">${t("cancel")}</button></div>`;
    $(".no-trust", panel).addEventListener("click", () => panel.remove());
    $(".do-trust", panel).addEventListener("click", async () => {
      try {
        const r = await postJSON("/api/settings/trust", { base_url: base, sha256: leaf.sha256 });
        SETTINGS.tls = r.settings.tls;
        $("#set-tls-ca").value = SETTINGS.tls.ca_bundle;
        panel.remove();
        $("#adm-settings-status").textContent = $("#settings-status").textContent = t("trusted", r.path);
        await load();
      } catch (e) { panel.innerHTML = `<span class="hint-text">${esc(e.message)}</span>`; }
    });
    res.append(panel);
  };
  $(".load", div).addEventListener("click", load);
  $(".insecure", div).addEventListener("change", load);
  $(".url", div).addEventListener("change", load);
  $(".test", div).addEventListener("click", async () => {
    const res = $(".result", div);
    res.className = "result";
    res.textContent = "…";
    const r = await postJSON("/api/settings/test", probe({ model: sel.value }));
    if (r.ok) {
      res.className = "result ok";
      res.textContent = `✓ ${r.detail || ""}${r.latency_ms ? ` (${r.latency_ms} ms)` : ""}`;
      if (r.reply_form) {   // whether the server holds the judge's reply to its form
        const form = document.createElement("div");
        form.className = "small muted";
        form.textContent = t("replyForm_" + r.reply_form);
        res.append(form);
      }
    }
    else showError(res, r, r.error || r.detail);
  });
  if ((s.base_url || (fast && s.model)) && !(same && same.checked)) load();
  return div;
}
// ------------------------------------------------------------------ answer feedback
// 👍 is saved at once; 👎 opens a short form for the correct value / document / page. Kept per user on this
// computer (never in the library); exported as candidate evaluation items that an engineer still has to verify.
async function sendFeedback(el, ctx, rating, extra = {}) {
  const st = $(".fb-state", el);
  try {
    const r = await postJSON("/api/feedback", Object.assign({ rating }, ctx, extra));
    $(".btn-fb-up", el).classList.toggle("chosen", rating === "up");
    $(".btn-fb-down", el).classList.toggle("chosen", rating === "down");
    st.textContent = t(r.shared ? "fbSent" : "fbSaved");
    return true;
  } catch (e) {
    st.textContent = `${t("errorPrefix")}: ${e.message}`;
    return false;
  }
}
function openFeedback(el, ctx) {
  const d = $("#dlg-feedback");
  state.fbTarget = { el, ctx };
  $("#fb-question").textContent = ctx.question;
  for (const id of ["#fb-value", "#fb-unit", "#fb-parameter", "#fb-document", "#fb-page", "#fb-note"]) $(id).value = "";
  $("#fb-unanswerable").checked = false;
  $("#fb-status").textContent = "";
  $$("#dlg-feedback [data-i18n]").forEach((x) => { x.textContent = t(x.dataset.i18n); });
  $("#fb-where").textContent = t((state.info || {}).feedback_shared ? "fbShared" : "fbLocal");
  d.showModal();
}
async function submitFeedback(e) {
  e.preventDefault();
  const target = state.fbTarget;
  if (!target) return;
  const correction = { value: $("#fb-value").value.trim(), unit: $("#fb-unit").value.trim(), parameter: $("#fb-parameter").value.trim(),
    document: $("#fb-document").value.trim(), page: parseInt($("#fb-page").value, 10) || null, note: $("#fb-note").value.trim() };
  const ok = await sendFeedback(target.el, target.ctx, "down", { correction, unanswerable: $("#fb-unanswerable").checked });
  if (ok) $("#dlg-feedback").close();
  else $("#fb-status").textContent = $(".fb-state", target.el).textContent;
}

// ------------------------------------------------------------------ evaluation
const EVAL_RATES = ["answered_rate", "abstention_rate", "fact_accuracy_of_answered", "fact_accuracy_of_all_answerable",
  "wrong_answer_rate_of_answered", "wrong_answer_rate_of_all", "correct_abstention_rate", "unnecessary_abstention_rate",
  "clarification_rate", "unexpected_clarification_rate", "source_accuracy", "page_accuracy", "evidence_location_accuracy"];

// One line per question of a report: the verdict, and on opening what was expected next to what the system said.
function evVerdict(r) {
  const e = r.expected || {};
  if (r.error) return ["err", "evErr"];
  if (r.answered == null) return r.first_hit_rank ? ["ok", "evRetrOk"] : ["bad", "evRetrBad"];
  if (r.clarified) return e.clarify ? ["ok", "evClarOk"] : ["miss", "evClarUnexpected"];
  if (r.answerable === false) return r.answered ? ["bad", "evAnsweredBad"] : ["ok", "evAbstainOk"];
  if (r.correct) return ["ok", "evOk"];
  if (r.wrong) return ["bad", "evWrong"];
  if (!r.answered) return ["miss", "evMiss"];
  return ["none", "evUnscored"];
}
function evExpectedHtml(e) {
  const parts = [];
  if (e.kind) parts.push(t("evKind_" + e.kind));
  if (e.answerable === false) parts.push(t("evAnswerable"));
  if (e.clarify) parts.push(t("evClarify"));
  for (const f of e.facts || []) {
    parts.push(`${(f.parameter || [])[0] || ""} = ${f.value}${f.unit ? " " + f.unit : ""}${f.qualifier ? ` (${f.qualifier})` : ""}${(f.conditions || []).length ? ` [${f.conditions.join(", ")}]` : ""}`);
  }
  if ((e.keywords || []).length) {
    parts.push(`${t("evKeywords")}: ${e.keywords.map((k) => Array.isArray(k) ? k.join(" / ") : k).join("; ")}`);
  }
  if (e.document) parts.push(`${t("evDoc")}: ${e.document}${(e.pages || []).length ? `, ${t("evPages")} ${e.pages.join(", ")}` : ""}`);
  let h = esc(parts.join(" · "));
  if (e.note) h += `<br><span class="muted">${esc(t("evNote"))}: ${esc(e.note)}</span>`;
  return h;
}
// What the system did with one question: search rank and time, the answer, facts, cited sources, removed statements.
function evSystemHtml(r, withAnswer = true) {
  const sys = [r.verification_status || "", r.first_hit_rank ? t("evHit", r.first_hit_rank) : t("evNoHit"),
    r.seconds != null ? t("evSeconds", r.seconds) : ""].filter(Boolean).join(" · ");
  const facts = (r.facts || []).map((f) => `${f.parameter} = ${f.value}${f.unit ? " " + f.unit : ""}: ${t("evFactRes_" + f.result)}`);
  const removed = (r.removed || []).map((c) => `<li>${esc(c.text)}<br><span class="muted">${esc(claimReasons(c).join(" "))}</span></li>`).join("");
  return `<div class="small"><b>${esc(t("evSystem"))}:</b> ${esc(sys)}</div>
        ${r.error ? `<div class="small bad">${esc(r.error)}</div>` : ""}
        ${withAnswer ? `<div class="markdown ev-answer">${r.answer ? renderMarkdown(r.answer, false) : `<p class="muted">${esc(t("evNoAnswer"))}</p>`}</div>` : ""}
        ${facts.length ? `<div class="small"><b>${esc(t("evFacts"))}:</b> ${esc(facts.join("; "))}</div>` : ""}
        ${(r.cited || []).length ? `<div class="small"><b>${esc(t("evCited"))}:</b> ${esc(r.cited.join(" | "))}</div>` : ""}
        ${removed ? `<div class="small"><b>${esc(t("evRemoved"))}:</b><ul>${removed}</ul></div>` : ""}`;
}
function evalResultsHtml(rep) {
  const results = rep.results || [];
  if (!results.length) return "";
  const items = results.map((r, i) => {
    const [cls, label] = evVerdict(r);
    const e = r.expected || {};
    return `<li class="ev-item ev-${cls}" data-problem="${cls === "ok" ? 0 : 1}"><details><summary>
      <span class="ev-badge ev-${cls}">${esc(t(label))}</span> <b>${esc(r.id)}</b> ${esc(r.question)}${e.kind ? ` <span class="muted small">(${esc(t("evKind_" + e.kind))})</span>` : ""}</summary>
      <div class="ev-body">
        <div class="small"><b>${esc(t("evExpected"))}:</b> ${evExpectedHtml(e)}</div>
        ${evSystemHtml(r)}
        <button type="button" class="ghost small ev-ask" data-i="${i}">${esc(t("evAskChat"))}</button>
      </div></details></li>`;
  }).join("");
  return `<h3>${esc(t("evResults"))}</h3>
    <label class="small"><input type="checkbox" class="ev-only-problems"> ${esc(t("evOnlyProblems"))}</label>
    <ul class="ev-items">${items}</ul>`;
}
function showEvalReport(rep) {
  const box = $("#eval-result");
  box.innerHTML = evalSummaryHtml(rep.summary, rep) + evalResultsHtml(rep);
  const only = $(".ev-only-problems", box);
  if (only) only.addEventListener("change", () => {
    $$(".ev-item", box).forEach((li) => { li.hidden = only.checked && li.dataset.problem === "0"; });
  });
  $$(".ev-ask", box).forEach((b) => b.addEventListener("click", () => {
    const r = rep.results[+b.dataset.i];
    $("#dlg-admin").close();
    if (!state.busy) ask(r.question);
  }));
}
function pct(v) {
  const n = (100 * v).toFixed(1).replace(/\.0$/, "");
  return LANG === "tr" ? `%${n.replace(".", ",")}` : `${n}%`;
}
// " · Hızlı — model" / " · Kapsamlı — model" for a report or an answer (nothing for reports made before)
function modeLabel(m) {
  return m && m.name ? ` · ${esc(t(m.mode === "fast" ? "modeFast" : "modeDeep"))} — ${esc(m.name)}` : "";
}
function evalSummaryHtml(s, meta = {}) {
  const c = s.counts || {};
  const row = (label, name) => {
    const v = s[name];
    const [num, den] = c[name] || [];
    const val = v == null ? `<span class="muted">${esc(t("evalNotMeasured"))}</span>` : esc(pct(v));
    const frac = den != null ? `${num}/${den}` : "";
    return `<tr><td>${esc(label)}</td><td class="num">${val}</td><td class="num muted">${frac}</td></tr>`;
  };
  let h = `<p>${esc(t("evalHead", s.n, s.answerable, s.unanswerable, s.errors, s.expert_verified_items))}${meta.retrieval_only ? ` · ${esc(t("evalRetrievalNote"))}` : ""}${modeLabel(meta.model)}</p>`;
  h += `<p class="${s.benchmark ? "small" : "note small"}">${esc(t(s.benchmark ? "evalBenchmark" : "evalNotBenchmark"))}</p><table>`;
  for (const k of [1, 3, 5, 8]) h += row(t("m_recall", k), `recall@${k}`);
  if (s.mrr != null) h += `<tr><td>${esc(t("m_mrr"))}</td><td class="num">${s.mrr}</td><td></td></tr>`;
  if (s.answered_rate !== undefined) {
    for (const k of EVAL_RATES) h += row(t("m_" + k), k);
    if (s.internal_verification_pass_rate != null) h += `<tr><td>${esc(t("m_internal_verification_pass_rate"))}</td><td class="num">${esc(pct(s.internal_verification_pass_rate))}</td><td></td></tr>`;
  }
  if (s.avg_seconds != null) h += `<tr><td>${esc(t("m_avg_seconds"))}</td><td class="num">${s.avg_seconds}</td><td></td></tr>`;
  return h + "</table>";
}
function evalSetName(set) {
  return set === "bundled" ? t("evalSetNameBundled") : set === "feedback" ? t("evalSetNameFeedback") : set === "library" ? t("evalSetNameLibrary")
    : set === "expert" ? t("evalSetNameExpert") : set || "";
}

// ---- two reports side by side (/api/eval/compare)
function cmpReportLabel(r) {
  const acc = r.summary.fact_accuracy_of_all_answerable;
  return [fmtTime(r.timestamp), r.version || "", evalSetName(r.set), t("cmpN", r.summary.n), r.model && r.model.name ? r.model.name : "",
    r.retrieval_only ? t("evalRetrievalNote") : acc != null ? t("cmpCorrect", pct(acc)) : ""].filter(Boolean).join(" · ");
}
// The two pickers: by default the newest report against the one before it that ran the same way.
function fillCompare(reports) {
  $("#eval-compare").hidden = reports.length < 2;
  if (reports.length < 2) return;
  const [a, b] = [$("#eval-cmp-a"), $("#eval-cmp-b")];
  for (const s of [a, b]) s.innerHTML = reports.map((r) => `<option value="${esc(r.name)}">${esc(cmpReportLabel(r))}</option>`).join("");
  const last = reports[0];
  const before = reports.slice(1).find((r) => r.set === last.set && r.retrieval_only === last.retrieval_only
    && (r.model || {}).mode === (last.model || {}).mode) || reports[1];
  b.value = last.name;
  a.value = before.name;
}
async function runCompare() {
  const box = $("#eval-result");
  const [a, b] = [$("#eval-cmp-a").value, $("#eval-cmp-b").value];
  if (a === b) { box.innerHTML = `<p class="note">${esc(t("cmpSame"))}</p>`; return; }
  try {
    showCompare(await getJSON(`/api/eval/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`));
  } catch (e) { box.innerHTML = `<p class="note">${esc(t("errorPrefix"))}: ${esc(e.message)}</p>`; }
}
function cmpValue(v) {
  if (v == null || v === "") return t("cmpUnknown");
  if (typeof v === "boolean") return t(v ? "cmpOn" : "cmpOff");
  if (v === "deep" || v === "fast") return t(v === "fast" ? "modeFast" : "modeDeep");
  return String(v);
}
function cmpDiffHtml(c) {
  const name = (n) => {
    for (const k of ["cmpSet_", "orgSet_"]) { const key = k + n.replace(/\./g, "_"); if (key in I18N.en) return t(key); }
    return n;
  };
  const rows = c.differences.map((d) => d.name === "library"
    ? `<li>${esc(t("cmpLibrary", ...d.a, ...d.b))}</li>`
    : `<li><b>${esc(name(d.name))}:</b> ${esc(cmpValue(d.a))} → ${esc(cmpValue(d.b))}</li>`);
  if (!c.setup_known) rows.push(`<li class="muted">${esc(t("cmpNoSetup"))}</li>`);
  return `<h3>${esc(t("cmpDiffs"))}</h3>${rows.length ? `<ul class="cmp-diffs">${rows.join("")}</ul>` : `<p class="small muted">${esc(t("cmpNoDiffs"))}</p>`}`;
}
function cmpMetricsHtml(c) {
  const dec = (v) => (LANG === "tr" ? v.replace(".", ",") : v);
  const raw = (n) => n === "mrr" || n === "avg_seconds";
  const show = (m, side) => {
    const v = m[side], cnt = m.counts[side === "a" ? 0 : 1];
    if (v == null) return `<td class="num muted">${esc(t("evalNotMeasured"))}</td>`;
    return `<td class="num">${esc(raw(m.name) ? dec(String(v)) : pct(v))}${cnt ? ` <span class="muted">(${cnt[0]}/${cnt[1]})</span>` : ""}</td>`;
  };
  const diff = (m) => {
    if (m.a == null || m.b == null) return "";
    const d = m.b - m.a;
    if (Math.abs(d) < 1e-9) return "=";
    const n = raw(m.name) ? Math.abs(d).toFixed(m.name === "mrr" ? 3 : 1) : t("cmpPoints", Math.abs(100 * d).toFixed(1).replace(/\.0$/, ""));
    return `${d > 0 ? "+" : "−"}${dec(n)}`;
  };
  const label = (n) => (n.startsWith("recall@") ? t("m_recall", n.slice(7)) : t("m_" + n));
  return `<h3>${esc(t("cmpMetrics"))}</h3><table class="cmp-metrics"><tr><th></th><th class="num">${esc(t("cmpBefore"))}</th><th class="num">${esc(t("cmpAfter"))}</th><th class="num">${esc(t("cmpDiff"))}</th><th></th></tr>${
    c.metrics.map((m) => `<tr class="cmp-${m.change || "same"}"><td>${esc(label(m.name))}</td>${show(m, "a")}${show(m, "b")}<td class="num">${esc(diff(m))}</td><td class="cmp-word">${m.change ? esc(t("cmp_" + m.change)) : ""}</td></tr>`).join("")}</table>`;
}
function cmpQuestionsHtml(c) {
  const seen = (r) => (c.retrieval_only ? { ...r, answered: null } : r);   // a full run compared by its search only
  const side = (r, label) => {
    const [cls, word] = evVerdict(seen(r));
    return `<div class="cmp-side"><div><b>${esc(label)}</b> <span class="ev-badge ev-${cls}">${esc(t(word))}</span></div>
      ${evSystemHtml(r, !c.retrieval_only)}</div>`;
  };
  const items = c.questions.map((q) => {
    const [ca, wa] = evVerdict(seen(q.a)), [cb, wb] = evVerdict(seen(q.b));
    const box = q.change === "worse" ? "ev-bad" : q.change === "better" ? "ev-good" : "";
    return `<li class="ev-item ${box}" data-change="${q.change}"${q.change === "same" ? " hidden" : ""}><details><summary>
      <span class="ev-badge ev-${ca}">${esc(t(wa))}</span> → <span class="ev-badge ev-${cb}">${esc(t(wb))}</span>${q.new_wrong ? ` <span class="ev-badge ev-bad">⚠ ${esc(t("cmpNewWrong"))}</span>` : ""}
      <b>${esc(q.id)}</b> ${esc(q.question)}</summary>
      <div class="ev-body"><div class="small"><b>${esc(t("evExpected"))}:</b> ${evExpectedHtml(q.b.expected || {})}</div>
      <div class="cmp-sides">${side(q.a, t("cmpBefore"))}${side(q.b, t("cmpAfter"))}</div></div></details></li>`;
  }).join("");
  const changed = c.better + c.worse;
  return `<h3>${esc(t("cmpQuestions"))}</h3>
    ${changed ? "" : `<p class="small muted">${esc(t("cmpNothing"))}</p>`}
    ${c.same ? `<label class="small"><input type="checkbox" class="cmp-all"> ${esc(t("cmpShowSame", c.same))}</label>` : ""}
    <ul class="ev-items">${items}</ul>`;
}
function showCompare(c) {
  const box = $("#eval-result");
  const head = (r) => esc([fmtTime(r.timestamp), r.version, evalSetName(r.set)].filter(Boolean).join(" · ")) + modeLabel(r.model);
  const left = [["changed", "cmpLeftChanged"], ["errors", "cmpLeftErrors"], ["only_a", "cmpLeftOnlyA"], ["only_b", "cmpLeftOnlyB"]]
    .filter(([k]) => c.left_out[k].length).map(([k, s]) => t(s, c.left_out[k].length, c.left_out[k].slice(0, 12).join(", ") + (c.left_out[k].length > 12 ? " …" : "")));
  let h = `<h3>${esc(t("evalCompare"))}</h3><p class="small">${esc(t("cmpBefore"))}: ${head(c.a)}<br>${esc(t("cmpAfter"))}: ${head(c.b)}</p>`;
  if (!c.common) h += `<p class="note">${esc(t("cmpNoCommon"))}</p>`;
  else {
    const changed = c.better + c.worse;
    h += `<div class="cmp-verdict"><b>${esc(t("cmpCounts", c.common, c.better, c.worse, c.same))}</b>
      ${c.new_wrong ? `<div class="cmp-alarm">⚠ ${esc(t("cmpNewWrongN", c.new_wrong))}</div>` : ""}
      <div class="small">${esc(!changed ? t("cmpNothing") : t(c.clear ? "cmpClear" : "cmpChance"))}</div></div>`;
  }
  if (left.length) h += `<p class="small muted">${left.map(esc).join("<br>")}</p>`;
  if (c.a.retrieval_only !== c.b.retrieval_only) h += `<p class="small muted">${esc(t("cmpRetrievalOnly"))}</p>`;
  h += cmpDiffHtml(c);
  if (c.common) h += cmpMetricsHtml(c) + cmpQuestionsHtml(c);
  box.innerHTML = h;
  const all = $(".cmp-all", box);
  if (all) all.addEventListener("change", () => $$('.ev-item[data-change="same"]', box).forEach((li) => { li.hidden = !all.checked; }));
}
async function loadEvalInfo() {
  const info = await getJSON("/api/eval");
  fillCompare(info.reports);
  $("#eval-set-bundled").textContent = t("evalSetBundled", info.sets.bundled);
  $("#eval-set-feedback").textContent = t("evalSetFeedback", info.sets.feedback);
  $("#eval-set-library").textContent = t("evalSetLibrary", info.sets.library);
  const ex = info.sets.expert || { approved: 0, drafts: 0 };
  $("#eval-set-expert").textContent = t("evalSetExpert", ex.approved, ex.drafts);
  $("input[name=eval-set][value=expert]").disabled = $("#btn-ex-download").disabled = !ex.approved;
  $("input[name=eval-set][value=library]").disabled = $("#btn-eval-download-library").disabled = !info.sets.library;
  const box = $("#eval-reports");
  if (!info.reports.length) box.innerHTML = `<p class="small muted">${esc(t("evalNoReports"))}</p>`;
  else {
    box.innerHTML = `<ul>${info.reports.map((r) => `<li><a data-name="${esc(r.name)}">${esc(fmtTime(r.timestamp))}</a>${r.version ? ` (${esc(r.version)})` : ""} — ${esc(evalSetName(r.set))} — ${r.summary.n}${r.retrieval_only ? ` · ${esc(t("evalRetrievalNote"))}` : ""}${modeLabel(r.model)}${r.summary["recall@5"] != null ? ` · recall@5 ${esc(pct(r.summary["recall@5"]))}` : ""}${r.summary.fact_accuracy_of_answered != null ? ` · ${esc(t("m_fact_accuracy_of_answered"))} ${esc(pct(r.summary.fact_accuracy_of_answered))}` : ""}</li>`).join("")}</ul>`;
    $$("a", box).forEach((a) => a.addEventListener("click", async () => {
      showEvalReport(await getJSON(`/api/eval/reports/${encodeURIComponent(a.dataset.name)}`));
    }));
  }
  return info;
}
async function loadFeedbackInfo() {
  const fb = await getJSON("/api/feedback");
  const s = fb.summary;
  $("#fb-summary").textContent = t("fbSummary", s.total, s.up, s.down, s.with_correction, s.candidates);
  const ul = $("#fb-list");
  ul.innerHTML = fb.items.length ? "" : `<li class="muted">${esc(t("fbNone"))}</li>`;
  for (const d of fb.items.slice(0, 20)) {
    const li = document.createElement("li");
    const corr = d.correction || {};
    const what = corr.value ? ` → ${corr.value}${corr.unit ? " " + corr.unit : ""}${corr.document ? ` (${corr.document}${corr.page ? ", s." + corr.page : ""})` : ""}` : "";
    li.innerHTML = `${d.rating === "up" ? "👍" : "👎"} ${esc(d.question)}${esc(what)} <button type="button" class="ghost small">${esc(t("fbDelete"))}</button>`;
    $("button", li).addEventListener("click", async () => {
      await api(`/api/feedback/${encodeURIComponent(d.id)}`, { method: "DELETE" });
      loadFeedbackInfo();
      loadEvalInfo();
    });
    ul.append(li);
  }
}
async function loadEvalPage() {
  $("#eval-status").textContent = "";
  try {
    const info = await loadEvalInfo();
    await loadFeedbackInfo();
    if (info.running) pollEval(info.running);
    if (info.drafting) pollDrafts(info.drafting);
  } catch (e) { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
// Questions drafted by the model: each one is looked at by a person, with its page open beside it, before it counts.
const exWords = (text) => text.split(";").map((k) => k.split("|").map((x) => x.trim()).filter(Boolean)).filter((k) => k.length).map((k) => (k.length > 1 ? k : k[0]));
const exText = (keywords) => (keywords || []).map((k) => (Array.isArray(k) ? k.join(" | ") : k)).join("; ");
function exCard(q) {
  const div = document.createElement("div");
  const approved = q.status === "expert_verified";
  div.className = "ex-card";
  div.dataset.id = q.id;
  div.innerHTML = `<div class="small muted"><span class="ex-state${approved ? " ok" : ""}">${esc(t(approved ? "exApproved" : "exDraft"))}</span> ${esc(q.doc_title || q.document || "")}</div>
    <label class="small">${esc(t("exQuestion"))}<textarea class="ex-q" rows="2" maxlength="600"></textarea></label>
    <label class="small">${esc(t("exNote"))}<textarea class="ex-n" rows="3" maxlength="1500"></textarea></label>
    <label class="small">${esc(t("exKeywords"))}<input class="ex-k" maxlength="600"></label>
    <div class="row"><label class="small ex-page">${esc(t("exPage"))}<input class="ex-p" type="number" min="1"></label>
      <button type="button" class="ghost small ex-open"${q.doc_id ? "" : " disabled"}>${esc(t("exOpen"))}</button>
      <button type="button" class="small ex-ok">${esc(t(approved ? "exSave" : "exApprove"))}</button>
      <button type="button" class="ghost small ex-no">${esc(t("exReject"))}</button><span class="small muted ex-msg"></span></div>`;
  $(".ex-q", div).value = q.question;
  $(".ex-n", div).value = q.note || "";
  $(".ex-k", div).value = exText(q.keywords);
  $(".ex-p", div).value = (q.pages || [])[0] || 1;
  const send = async (change) => {
    try {
      await api(`/api/eval/drafts/${encodeURIComponent(q.id)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(change) });
      await loadEvalInfo();
      if (change.status === "rejected") div.remove();
      else { const s = $(".ex-state", div); s.textContent = t("exApproved"); s.classList.add("ok"); $(".ex-ok", div).textContent = t("exSave"); $(".ex-msg", div).textContent = ""; }
    } catch (e) { $(".ex-msg", div).textContent = `${t("errorPrefix")}: ${e.message}`; }
  };
  $(".ex-ok", div).addEventListener("click", () => send({ status: "expert_verified", question: $(".ex-q", div).value, note: $(".ex-n", div).value,
    keywords: exWords($(".ex-k", div).value), pages: [Math.max(1, parseInt($(".ex-p", div).value, 10) || 1)] }));
  $(".ex-no", div).addEventListener("click", () => send({ status: "rejected" }));
  $(".ex-open", div).addEventListener("click", () => {
    $("#dlg-admin").close();
    showDocument(q.doc_id, parseInt($(".ex-p", div).value, 10) || 1);
  });
  return div;
}
async function loadDrafts() {
  const box = $("#ex-list");
  box.hidden = false;
  const qs = (await getJSON("/api/eval/drafts")).questions;
  box.innerHTML = qs.length ? "" : `<p class="small muted">${esc(t("exNone"))}</p>`;
  for (const q of qs) box.append(exCard(q));
}
async function makeDrafts() {
  const n = Math.min(100, Math.max(1, parseInt($("#ex-count").value, 10) || 20));
  try { pollDrafts((await postJSON("/api/eval/drafts", { count: n })).job); } catch (e) { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function pollDrafts(id) {
  const status = $("#eval-status");
  state.evalJob = id;
  $("#btn-ex-make").disabled = $("#btn-eval-run").disabled = true;
  $("#btn-eval-stop").hidden = false;
  for (;;) {
    let job;
    try { job = await getJSON(`/api/jobs/${id}`); } catch (e) { status.textContent = `${t("errorPrefix")}: ${e.message}`; break; }
    const p = job.progress || {};
    status.textContent = t("exMaking", p.done || 0, p.total || 0);
    if (job.status === "done" || job.status === "cancelled") {
      const r = job.report || {};
      try { await loadEvalInfo(); await loadDrafts(); } catch (e) { /* the page shows them when it is opened again */ }
      status.textContent = r.made ? t("exMade", r.made, r.tried) : t("exNothing", r.tried || 0);
      break;
    }
    if (job.status === "failed") { status.textContent = t("evalFailed", (job.messages || []).slice(-1)[0] || ""); break; }
    await new Promise((r) => setTimeout(r, 1000));
  }
  state.evalJob = null;
  $("#btn-ex-make").disabled = $("#btn-eval-run").disabled = false;
  $("#btn-eval-stop").hidden = true;
}
function evalLibraryLimit() {
  const n = parseInt($("#eval-library-limit").value, 10);
  return Number.isFinite(n) ? Math.min(2000, Math.max(1, n)) : 100;
}
async function runEval() {
  const set = ($("input[name=eval-set]:checked") || {}).value || "bundled";
  const body = { set, retrieval_only: $("#eval-retrieval-only").checked,
    mode: $("#eval-mode-row").hidden ? "deep" : $("#eval-mode").value };
  if (set === "library") body.limit = evalLibraryLimit();
  if (set === "custom") {
    const f = $("#eval-file").files[0];
    if (!f) { $("#eval-status").textContent = t("evalNoFile"); return; }
    body.yaml = await f.text();
    body.name = f.name;
  }
  try {
    const r = await postJSON("/api/eval/run", body);
    $("#eval-result").innerHTML = "";
    pollEval(r.job);
  } catch (e) { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function pollEval(id) {
  state.evalJob = id;
  $("#btn-eval-run").disabled = true;
  $("#btn-eval-stop").hidden = false;
  $("#eval-bar-box").hidden = false;
  for (;;) {
    let job;
    try { job = await getJSON(`/api/jobs/${id}`); } catch (e) { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; break; }
    const p = job.progress || {};
    $("#eval-bar").style.width = p.total ? `${(100 * p.done) / p.total}%` : "0";
    $("#eval-status").textContent = t("evalRunning", p.done || 0, p.total || 0);
    if (job.status === "done") {
      try {
        showEvalReport(await getJSON(`/api/eval/reports/${encodeURIComponent(job.report.name)}`));
      } catch (e) {
        $("#eval-result").innerHTML = evalSummaryHtml(job.report.summary, { retrieval_only: $("#eval-retrieval-only").checked, model: job.report.model });
      }
      $("#eval-status").textContent = t("evalDone");   // after the report is drawn
      loadEvalInfo();
      break;
    }
    if (job.status === "cancelled") { $("#eval-status").textContent = t("evalCancelled"); break; }
    if (job.status === "failed") { $("#eval-status").textContent = t("evalFailed", (job.messages || []).slice(-1)[0] || ""); break; }
    await new Promise((r) => setTimeout(r, 1000));
  }
  state.evalJob = null;
  $("#btn-eval-run").disabled = false;
  $("#btn-eval-stop").hidden = true;
}
// One answer or a whole conversation as a Word / PDF file: made by the app from what the page holds.
async function exportTurns(btn, format, title, turns, status) {
  btn.disabled = true;
  status.textContent = t("exportRunning");
  try {
    const res = await api("/api/export", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format, title, lang: LANG, turns }) });
    const m = /filename\*=UTF-8''([^;]+)/.exec(res.headers.get("Content-Disposition") || "");
    saveBlob(await res.blob(), m ? decodeURIComponent(m[1]) : `STU Plus.${format}`);
    status.textContent = t("exportDone");
  } catch (e) { status.textContent = `${t("errorPrefix")}: ${e.message}`; }
  btn.disabled = false;
}
async function downloadText(path, name) {
  saveBlob(await (await api(path)).blob(), name);
}
function saveBlob(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 60000);   // (the desktop window asks where to save it first)
}
async function exportFeedback() {
  try {
    await downloadText("/api/feedback/export", "feedback_candidates.yaml");
  } catch (e) { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}

// Settings (every user): the shared API key, the chat model and the notification. Everything else is in
// Admin › Ayarlar.
async function openSettings() {
  $("#settings-org-hint").hidden = true;
  SETTINGS = await getJSON("/api/settings");
  const k = $("#set-api-key");
  showKey(SETTINGS.auth || {});   // before the card: it lists models with it
  k.dataset.loaded = "1";
  k.onchange = () => $$("#svc-grid .load").forEach((b) => { if (!b.disabled) b.click(); });
  const grid = $("#svc-grid");
  grid.innerHTML = "";
  grid.append(svcCard("llm"), svcCard("llm_fast"));
  $("#set-notify").checked = !SETTINGS.ui || SETTINGS.ui.notify !== false;
  applyTheme(document.documentElement.dataset.theme);
  $("#settings-status").textContent = "";
  $$("#dlg-settings [data-i18n]").forEach((x) => { x.textContent = t(x.dataset.i18n); });
  $("#admin-settings-hint").hidden = !isAdmin();
  renderTraces();
  $("#dlg-settings").showModal();
  refreshPersonalStatus().catch(() => {});
}
// The shared key: locked while there is one (against changing it by accident - anyone can unlock it), with where it
// comes from. A key changed here stays on this computer; "Kurum anahtarına dön" drops it.
function setKeyLock(locked) {
  const k = $("#set-api-key"), b = $("#btn-key-lock");
  k.readOnly = locked;
  k.classList.toggle("locked", locked);
  b.textContent = locked ? "🔒" : "🔓";
  b.title = t(locked ? "keyLocked" : "keyUnlocked");
  b.setAttribute("aria-label", b.title);
  b.setAttribute("aria-pressed", locked ? "true" : "false");
}
function showKey(auth) {
  const k = $("#set-api-key");
  k.value = auth.api_key || "";
  k.setAttribute("aria-label", t("apiKey"));
  const has = !!auth.api_key;
  $("#btn-key-lock").hidden = !has;
  setKeyLock(has);
  const src = auth.source === "org" ? t("keyFromOrg") : (auth.source === "own" && auth.org_key ? t("keyOwn") : "");
  $("#key-source-text").textContent = src;
  $("#btn-key-org").hidden = !(auth.source === "own" && auth.org_key);
  $("#key-source").hidden = !src;
}
function toggleKeyLock() {
  const k = $("#set-api-key");
  if (k.readOnly) {
    setKeyLock(false);
    k.focus();
    k.select();
  } else {
    k.value = (SETTINGS.auth && SETTINGS.auth.api_key) || "";   // locking again forgets what was typed
    setKeyLock(true);
  }
}
async function useOrgKey() {
  try {
    const r = await postJSON("/api/settings", { auth: { use_org_key: true } }, "PUT");
    SETTINGS = r.settings;
    showKey(SETTINGS.auth || {});
    $("#settings-status").textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("keyUsedOrg");
    await loadInfo();
  } catch (err) { $("#settings-status").textContent = `${t("errorPrefix")}: ${err.message}`; }
}
function cardPatch(card) {
  const same = $(".same", card);
  if (same && same.checked) return { base_url: "", model: "" };
  const out = { base_url: $(".url", card).value.trim(), model: $(".model", card).value, verify_ssl: !$(".insecure", card).checked };
  const en = $(".enabled", card);
  if (en) out.enabled = en.checked;
  return out;
}
async function saveSettings(e) {
  e.preventDefault();
  const patch = { auth: { api_key: $("#set-api-key").value }, llm: cardPatch($('#svc-grid .svc[data-svc="llm"]')),
    llm_fast: cardPatch($('#svc-grid .svc[data-svc="llm_fast"]')), ui: { notify: $("#set-notify").checked } };
  try {
    const r = await postJSON("/api/settings", patch, "PUT");
    $("#settings-status").textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("savedSettings");
    await loadInfo();
    await loadDocs();
    if (!r.error) setTimeout(() => $("#dlg-settings").close(), 500);
  } catch (err) { $("#settings-status").textContent = `${t("errorPrefix")}: ${err.message}`; }
}

// Admin › Ayarlar: answering, advanced, connection security and the vision, embedding and reranker services.
async function loadAdminSettings() {
  SETTINGS = await getJSON("/api/settings");
  const grid = $("#adm-svc-grid");
  grid.innerHTML = "";
  for (const svc of SERVICES.filter((x) => x !== "llm")) grid.append(svcCard(svc));
  $("#set-thinking").value = SETTINGS.llm.thinking;
  $("#set-thinking-control").value = SETTINGS.llm.thinking_control;
  $("#set-fast-thinking").value = (SETTINGS.llm_fast || {}).thinking || "on";
  $("#set-fast-thinking-control").value = (SETTINGS.llm_fast || {}).thinking_control || "";
  $("#set-tools").value = SETTINGS.llm.tools;
  $("#set-judge").checked = SETTINGS.answer.judge;
  syncJudge();
  $("#set-regenerate").checked = SETTINGS.answer.regenerate;
  $("#set-failed").value = SETTINGS.answer.failed_claims;
  $("#set-vision-enabled").checked = SETTINGS.vision.enabled;
  $("#set-tool-rounds").value = SETTINGS.llm.max_tool_rounds ?? 4;
  $("#set-context").value = SETTINGS.llm.context_tokens;
  $("#set-max-tokens").value = SETTINGS.llm.max_tokens;
  $("#set-think-tokens").value = SETTINGS.llm.thinking_tokens ?? 4096;
  $("#set-judge-batch").value = SETTINGS.answer.judge_batch;
  $("#set-top-k").value = SETTINGS.retrieval.final_top_k;
  $("#set-rerank-cand").value = SETTINGS.reranker.candidates;
  $("#set-bm25-k").value = SETTINGS.retrieval.bm25_top_k;
  $("#set-dense-k").value = SETTINGS.retrieval.dense_top_k;
  $("#set-repair-cites").checked = SETTINGS.answer.repair_citations !== false;
  $("#set-quotes").checked = SETTINGS.answer.source_quotes !== false;
  $("#set-figures").checked = SETTINGS.answer.figure_statements !== false;
  $("#set-search-more").checked = SETTINGS.answer.search_before_not_found !== false;
  $("#set-follow-refs").value = SETTINGS.retrieval.follow_references ?? 3;
  $("#set-page-score").value = SETTINGS.vision.min_page_score;
  $("#set-max-pages").value = SETTINGS.vision.max_pages_per_doc;
  $("#ctx-info").textContent = "";
  getJSON("/api/settings/context").then((c) => {
    $("#ctx-info").textContent = c.server ? t("ctxInfo", c.server, c.used) : t("ctxUnknown");
  }).catch(() => {});
  $("#set-tls-system").checked = SETTINGS.tls.system_store;
  $("#set-tls-proxy").checked = SETTINGS.tls.use_system_proxy;
  $("#set-tls-ca").value = SETTINGS.tls.ca_bundle || "";
  $("#adm-settings-status").textContent = "";
  renderOrgStatus();
}

// ------------------------------------------------------------------ organization settings
// Saved by an admin into a shared folder; every user's app reads them at start as defaults (techrag/org.py).
function orgLine(o) {
  if (!o || !o.path) return t("orgNone");
  const where = `${o.path} — ${t("orgSrc_" + o.source) || o.source}`;
  if (o.error === "damaged") return t(o.cached ? "orgDamagedCached" : "orgDamaged", where);
  if (o.cached) return t("orgFromCached", where);
  if (!o.loaded) return t("orgFromError", where);
  return t("orgFrom", where);
}
// Own settings the organization replaced at this start (it changed them after the user chose theirs).
function orgIgnoredLine(o) {
  const names = (o && o.ignored) || [];
  return names.length ? " " + t("orgIgnored", names.join(", ")) : "";
}
function orgReplacedLine(o) {
  const names = (o && o.replaced) || [];
  if (!names.length) return "";
  const label = (n) => { const k = "orgSet_" + n.replace(/\./g, "_"); const s = t(k); return s !== k ? s : n; };
  return " " + t("orgReplaced", names.map(label).join(", "));
}
// Whole crowds that can read the organization file while it holds the shared key: "" when there are none.
function orgKeyOpenLine(crowds) {
  if (crowds === null) return t("orgKeyOpenUnknown");
  return (crowds || []).length ? t("orgKeyOpen", crowds.map((c) => t("rd_" + c)).join(", ")) : "";
}
async function checkOrgKey() {
  const box = $("#org-key-open");
  box.textContent = "";
  if (!((state.info || {}).org || {}).org_key) return;
  try {
    const r = await getJSON("/api/org/key-readers");
    if (r.key) box.textContent = orgKeyOpenLine(r.readers);
  } catch (e) { /* the hint above says what to look after */ }
}
function renderOrgStatus() {
  const o = (state.info || {}).org || {};
  $("#org-status").textContent = orgLine(o) + orgIgnoredLine(o) + orgReplacedLine(o);
  if (!$("#org-path").value) {
    const lib = (state.info || {}).library || "";
    $("#org-path").value = o.path ? o.path.replace(/[\\/][^\\/]+\.ya?ml$/i, "") : (lib.startsWith("\\\\") ? lib : "");
  }
  $("#org-admins").value = (o.admins || []).join("\n");
  // The shared key goes into the file only when asked: off for a new setup, on when the file already holds one (so
  // saving again does not take it away from everyone by accident).
  $("#org-include-key").checked = !!o.org_key;
  $("#org-admins-me").innerHTML = t("orgAdminsMe", `<code>${esc((state.info || {}).user || "?")}</code>`);
  $("#org-save-status").textContent = "";
  checkOrgKey();
}
async function saveOrg() {
  const st = $("#org-save-status");
  const path = $("#org-path").value.trim();
  if (!path) { $("#org-path").focus(); return; }
  try {
    const includeKey = $("#org-include-key").checked;
    const names = adminNames($("#org-admins").value);
    const me = (state.info || {}).user || "";
    if (names.length && !names.some((n) => normUser(n) === normUser(me))) {   // the server refuses it too
      st.textContent = t("orgSelfNotListed", me);
      $("#org-admins").focus();
      return;
    }
    const r = await postJSON("/api/org/save", { path, others_read_only: $("#org-readonly").checked, include_key: includeKey,
      admins: names });
    const folder = r.file.replace(/[\\/][^\\/]+$/, "");
    const lines = [t("orgSaved", r.file)];
    if (includeKey) lines.push(t(r.key_included ? "orgKeyIncluded" : "orgKeyMissing"));
    else if (((state.info || {}).org || {}).org_key) lines.push(t("orgKeyRemoved"));
    lines.push(names.length ? t("orgAdminsSaved", names.join(", ")) : t("orgAdminsEveryone"));
    if (r.pointer) lines.push(t("orgPointer", r.pointer));
    else if (r.pointer_error === "no_exe") lines.push(t("orgPointerDev", folder));
    else lines.push(t("orgPointerFailed", r.pointer_error, folder));
    if ((r.warnings || []).includes("library_local")) lines.push(t("orgLibraryLocal", (state.info || {}).library || ""));
    st.innerHTML = lines.map((x) => `<div>${esc(x)}</div>`).join("");
    $("#org-key-open").textContent = r.key_included ? orgKeyOpenLine(r.key_readers) : "";
    await loadInfo();
    $("#org-status").textContent = orgLine(state.info.org);
  } catch (e) {
    const m = /^self_not_listed:(.*)$/.exec(e.message);
    st.textContent = m ? t("orgSelfNotListed", m[1]) : `${t("errorPrefix")}: ${e.message}`;
  }
}
// First start: nothing set up and no organization settings found - ask once where they are.
let orgKeyAsked = false;
async function checkOrgOnStart() {
  const o = (state.info || {}).org || {};
  if (o.ask) { $("#org-ask-status").textContent = ""; $("#dlg-org").showModal(); return; }
  if (o.needs_key && !orgKeyAsked) {
    orgKeyAsked = true;
    await openSettings();
    const h = $("#settings-org-hint");
    h.textContent = t("orgKeyHint", o.path);
    h.hidden = false;
    $("#set-api-key").focus();
  }
}
async function useOrg(path) {
  const st = $("#org-ask-status");
  try {
    await postJSON("/api/org/use", { path });
    $("#dlg-org").close();
    await loadInfo();
    await loadDocs();
    if (path) await checkOrgOnStart();
  } catch (e) { st.textContent = /no organization settings file/.test(e.message) ? t("orgAskBad") : `${t("errorPrefix")}: ${e.message}`; }
}
// The judge switch: what turning it off means is said under it; its batch size only matters while it is on.
function syncJudge() {
  const on = $("#set-judge").checked;
  $("#judge-off-hint").hidden = on;
  $("#set-judge-batch").disabled = !on;
}
async function saveAdminSettings() {
  const patch = { answer: { judge: $("#set-judge").checked, regenerate: $("#set-regenerate").checked, failed_claims: $("#set-failed").value } };
  for (const card of $$("#adm-svc-grid .svc")) patch[card.dataset.svc] = cardPatch(card);
  patch.llm = { thinking: $("#set-thinking").value, thinking_control: $("#set-thinking-control").value, tools: $("#set-tools").value };
  patch.llm_fast = { thinking: $("#set-fast-thinking").value, thinking_control: $("#set-fast-thinking-control").value };
  patch.vision = Object.assign(patch.vision || {}, { enabled: $("#set-vision-enabled").checked });
  const num = (id, int) => { const v = int ? parseInt($(id).value, 10) : parseFloat($(id).value); return Number.isFinite(v) ? v : undefined; };
  const adv = { llm: { context_tokens: num("#set-context", true), max_tokens: num("#set-max-tokens", true), thinking_tokens: num("#set-think-tokens", true), max_tool_rounds: num("#set-tool-rounds", true) }, answer: { judge_batch: num("#set-judge-batch", true),
    repair_citations: $("#set-repair-cites").checked, source_quotes: $("#set-quotes").checked, figure_statements: $("#set-figures").checked, search_before_not_found: $("#set-search-more").checked },
    retrieval: { follow_references: num("#set-follow-refs", true), final_top_k: num("#set-top-k", true),
      bm25_top_k: num("#set-bm25-k", true), dense_top_k: num("#set-dense-k", true) },
    reranker: { candidates: num("#set-rerank-cand", true) },
    vision: { min_page_score: num("#set-page-score"), max_pages_per_doc: num("#set-max-pages", true) } };
  for (const [sec, vals] of Object.entries(adv)) {
    for (const [k, v] of Object.entries(vals)) if (v !== undefined) (patch[sec] = patch[sec] || {})[k] = v;
  }
  patch.tls = tlsPatch();
  const k = (patch.retrieval || {}).final_top_k, cand = (patch.reranker || {}).candidates;
  if (k !== undefined && cand !== undefined && cand < k) {
    $("#adm-settings-status").textContent = `${t("errorPrefix")}: ${t("topKCandErr", cand, k)}`;
    return;
  }
  try {
    const r = await postJSON("/api/settings", patch, "PUT");
    $("#adm-settings-status").textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("savedSettings");
    await loadInfo();
    await loadDocs();
  } catch (err) { $("#adm-settings-status").textContent = `${t("errorPrefix")}: ${err.message}`; }
}

function tlsPatch() {
  return { system_store: $("#set-tls-system").checked, use_system_proxy: $("#set-tls-proxy").checked,
    ca_bundle: $("#set-tls-ca").value.trim() };
}
async function applyTls() {
  try {
    const r = await postJSON("/api/settings", { tls: tlsPatch() }, "PUT");
    SETTINGS.tls = r.settings.tls;
    $("#adm-settings-status").textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("tlsApplied");
  } catch (e) { $("#adm-settings-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function pickCaFiles() {
  let paths = [];
  if (desk()) paths = (await desk().pick_files()) || [];
  else { const p = prompt(t("tlsCa"), ""); if (p) paths = [p]; }
  if (!paths.length) return;
  const cur = $("#set-tls-ca").value.split(/[;\n]/).map((x) => x.trim()).filter(Boolean);
  $("#set-tls-ca").value = [...new Set([...cur, ...paths])].join(";");
  await applyTls();
}

// ------------------------------------------------------------------ library dialog
async function pickFolder(input) {
  if (desk()) { const p = await desk().pick_folder(); if (p) input.value = p; }
  else { const p = prompt(t("pickFolderPrompt"), input.value); if (p) input.value = p; }
}
// A typed or picked library folder is applied with "Open" (it starts a new chat: ids belong to a library). A
// change not applied yet is pointed out, and offered when Admin is closed - it is never dropped silently.
function libPendingPath() {
  const i = state.info || {};
  const v = $("#lib-new-path").value.trim();
  if (!v) return "";
  return v !== (i.library || "") || $("#lib-readonly").checked !== !!i.read_only ? v : "";
}
function showLibPending() {
  const el = $("#lib-pending");
  el.hidden = !libPendingPath();
  el.textContent = el.hidden ? "" : t("libPending");
}
async function openLibraryNow() {
  const st = $("#lib-status");
  st.classList.remove("bad");
  try {
    const r = await postJSON("/api/library/open", { path: $("#lib-new-path").value.trim(), read_only: $("#lib-readonly").checked });
    st.textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("opened");
    st.classList.toggle("bad", !!r.error);
    if (!r.error) {  // document ids belong to a library: nothing selected or cited in the old one carries over
      state.selected.clear();
      state.selectedBuckets.clear();
      newChat(t("newChatStarted"));
      $("#tab-source").innerHTML = `<p class="muted">${esc(t("viewerEmpty"))}</p>`;
      state.viewSeq++;
    }
    await loadInfo();
    await loadDocs();
    $("#lib-path").textContent = state.info.library;
    renderAdminLibrary();
    showLibPending();
    return !r.error;
  } catch (e) {
    st.textContent = `${t("errorPrefix")}: ${/no index\.sqlite/.test(e.message) ? t("libNoIndex") : e.message}`;
    st.classList.add("bad");
    return false;
  }
}
// The local copy of a read-only network library (techrag/mirror.py): its state, "check now", on/off.
const fmtMB = (b) => `${(Number(b || 0) / 1048576).toLocaleString(LANG === "tr" ? "tr-TR" : "en-US", { maximumFractionDigits: 0 })} MB`;
let mirrorPoll = null;
function mirrorText(m) {
  if (!m) return "";
  if (!m.enabled) return t(!m.read_only ? "mirrorWritable" : m.mode === "off" ? "mirrorOff" : "mirrorLocal");
  const err = String(m.error || "").replace(/^\w+: /, "");
  return { ready: t("mirrorReady", fmtMB(m.size), fmtTime(m.synced_at)), copying: t("mirrorCopying", Math.round((m.progress || 0) * 100)),
    network: t("mirrorNetwork"), stale: t("mirrorStale", err), offline: t("mirrorOffline", fmtTime(m.synced_at)),
    error: t("mirrorError", err) }[m.state] || "";
}
function renderMirror() {
  const m = (state.info || {}).mirror;
  $("#lib-mirror").hidden = !m || !m.read_only;
  if (!m) return;
  $("#lib-mirror-text").textContent = mirrorText(m);
  $("#btn-mirror-sync").hidden = !m.enabled;
  $("#lib-mirror-on").checked = m.mode !== "off";
  clearTimeout(mirrorPoll);
  if (m.enabled && ["copying", "network"].includes(m.state) && $("#dlg-admin").open) {
    mirrorPoll = setTimeout(async () => { try { await loadInfo(); } catch { /* next time */ } renderMirror(); }, 2000);
  }
}
function fillLibrary() {
  const i = state.info;
  renderMirror();
  $("#lib-path").textContent = i ? i.library : "";
  $("#lib-ro").hidden = !(i && i.read_only);
  $("#lib-new-path").value = i ? i.library : "";
  $("#lib-readonly").checked = !!(i && i.read_only);
  $("#lib-status").textContent = "";
  showLibPending();
  const legacy = (i && i.legacy_documents) || 0;
  $("#lib-legacy").hidden = !legacy || (i && i.read_only);
  $("#lib-legacy-text").textContent = legacy ? t("legacyNotice", legacy) : "";
}

// ------------------------------------------------------------------ Admin: shared library, settings, evaluation,
// usage log. Open to the users in the organization settings' admin list (everyone while it is empty); the server checks
// it too. The thinking and searches of the session are in Settings, for everyone.
function isAdmin() { return !state.info || state.info.admin !== false; }
const normUser = (s) => String(s || "").normalize("NFKC").trim().split("\\").pop().split("@")[0].trim()
  .replace(/İ/g, "I").toLowerCase();
const adminNames = (text) => {
  const seen = new Set();
  return String(text || "").split(/[\r\n,;]+/).map((x) => x.trim()).filter((x) => {
    const k = normUser(x);
    if (!k || seen.has(k)) return false;
    seen.add(k);
    return true;
  });
};
function applyAdminLock() {
  const locked = !isAdmin();
  const btn = $("#btn-admin"), wrap = $("#admin-wrap");
  btn.disabled = locked;
  btn.classList.toggle("locked", locked);
  wrap.classList.toggle("locked", locked);
  wrap.dataset.tip = locked ? t("adminLocked") : "";
  wrap.tabIndex = locked ? 0 : -1;
  if (locked) { wrap.setAttribute("role", "note"); wrap.setAttribute("aria-label", `${t("admin")}: ${t("adminLocked")}`); }
  else { wrap.removeAttribute("role"); wrap.removeAttribute("aria-label"); wrap.classList.remove("show-tip"); }
  if (locked && $("#dlg-admin").open) $("#dlg-admin").close();
}
function openAdmin(page) {
  if (!isAdmin()) return;
  const dlg = $("#dlg-admin");
  $$("#dlg-admin [data-i18n]").forEach((x) => { x.textContent = t(x.dataset.i18n); });
  if (!dlg.open) dlg.showModal();
  showAdminPage(page || state.adminPage);
}
function showAdminPage(page) {
  state.adminPage = page;
  $$(".adm-tab").forEach((b) => {
    const on = b.dataset.page === page;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", String(on));
  });
  $$(".adm-page").forEach((x) => { x.hidden = x.id !== page; });
  if (page === "adm-library") { fillLibrary(); renderAdminLibrary(); }
  else if (page === "adm-settings") loadAdminSettings().catch((e) => { $("#adm-settings-status").textContent = `${t("errorPrefix")}: ${e.message}`; });
  else if (page === "adm-eval") loadEvalPage();
  else if (page === "adm-usage") loadUsage();
}
function renderAdminLibrary() {
  const i = state.info || {};
  const roots = i.roots || [];
  const rows = [`<li><b>${esc(t("rootsLibrary"))}:</b> <code>${esc(i.library || "")}</code>${i.read_only ? ` <span class="pill">${esc(t("readOnly"))}</span>` : ""}</li>`]
    .concat(roots.map((r) => `<li><code>${esc(r.path)}</code> — ${esc(t("rootsDocs", r.documents))}${r.missing ? ` · ⚠${r.missing}` : ""}${String(r.last_status || "").startsWith("unreachable") ? ` · <span class="bad">${esc(r.last_status)}</span>` : ""}</li>`));
  const buckets = (i.buckets || []).filter((b) => !b.personal).map((b) => `<span class="tag">${esc(bucketName(b))} · ${b.documents}</span>`).join(" ");
  $("#adm-roots").innerHTML = `<ul class="roots-list">${rows.join("")}</ul>${roots.length ? "" : `<p class="muted">${esc(t("rootsNone"))}</p>`}`
    + `<div class="roots-buckets"><b>${esc(t("rootsBuckets"))}:</b> ${buckets || "—"}</div>`;
  renderAdminDocs();
  loadRemoved();
  loadBackups();
}

// The shared library's documents in Admin: one can be taken out of the index (its file stays where it is and
// later scans leave it out); the removed ones are listed below and can be restored.
const isPersonalDoc = (d) => String(d.bucket_id || "").startsWith("kisisel:");
const ADMIN_DOCS_SHOWN = 300;
function renderAdminDocs() {
  const i = state.info || {};
  const docs = state.docs.filter((d) => !isPersonalDoc(d));
  const q = fold($("#adm-doc-filter").value.trim());
  const hits = q ? docs.filter((d) => fold(`${d.title} ${d.bucket || ""} ${d.rel_path || d.path}`).includes(q)) : docs;
  const canRemove = !i.read_only;
  $("#adm-docs-count").textContent = `(${docs.length})`;
  const box = $("#adm-docs");
  box.innerHTML = (canRemove ? "" : `<p class="muted">${esc(t("admDocsReadOnly"))}</p>`)
    + (hits.length ? "" : `<p class="muted">${esc(t("admDocsNone"))}</p>`);
  const ul = document.createElement("ul");
  ul.className = "adm-doc-list";
  for (const d of hits.slice(0, ADMIN_DOCS_SHOWN)) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="adm-doc-name"></span> <span class="muted adm-doc-loc"></span>${canRemove
      ? ` <button type="button" class="ghost icon small adm-doc-del" title="${esc(t("sharedDelete"))}" aria-label="${esc(t("sharedDelete"))}">🗑</button>` : ""}`;
    $(".adm-doc-name", li).textContent = d.title;
    $(".adm-doc-loc", li).textContent = docLocation(d);
    const del = $(".adm-doc-del", li);
    if (del) del.addEventListener("click", () => removeShared(d));
    ul.append(li);
  }
  box.append(ul);
  if (hits.length > ADMIN_DOCS_SHOWN) box.insertAdjacentHTML("beforeend", `<p class="muted">${esc(t("admDocsMore", hits.length - ADMIN_DOCS_SHOWN))}</p>`);
}
async function removeShared(doc) {
  if (!confirm(t("sharedDeleteConfirm", doc.title))) return;
  const st = $("#adm-docs-status");
  try {
    await api(`/api/library/documents/${doc.id}`, { method: "DELETE" });
    st.textContent = t("sharedDeleted", doc.title);
    $("#adm-removed-box").open = true;   // where it went, and how it comes back
    state.selected.delete(doc.id);
    await loadInfo();
    await loadDocs();
    renderAdminDocs();
    loadRemoved();
  } catch (e) { st.textContent = `${t("errorPrefix")}: ${e.message}`; }
}
// Copies of the library's index (techrag/backup.py), also when the index itself cannot be opened.
async function loadBackups() {
  const box = $("#adm-backups");
  let list = [];
  try { list = await getJSON("/api/library/backups"); } catch (e) { box.innerHTML = `<p class="bad">${esc(e.message)}</p>`; return; }
  const ro = (state.info || {}).read_only;
  $("#btn-backup").hidden = !!ro;
  $("#adm-backups-count").textContent = list.length ? `(${list.length})` : "";
  box.innerHTML = list.length ? "" : `<p class="muted">${esc(t("admBackupsNone"))}</p>`;
  const ul = document.createElement("ul");
  ul.className = "adm-doc-list";
  for (const b of list) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="adm-doc-name">${esc(fmtTime(b.made))}</span> <span class="muted">${esc(t("backupLine", b.documents, Math.max(1, Math.round(b.size / 1048576))))}</span>${ro
      ? "" : ` <button type="button" class="ghost small backup-restore">${esc(t("restore"))}</button>`}`;
    const btn = $(".backup-restore", li);
    if (btn) btn.addEventListener("click", async () => {
      if (!(await confirmDialog(t("backupRestoreTitle"), `<p>${esc(t("backupRestoreText", fmtTime(b.made)))}</p>`, true, t("restore")))) return;
      btn.disabled = true;
      $("#adm-backups-status").textContent = t("backupRestoring");
      try {
        const r = await postJSON("/api/library/backups/restore", { name: b.name });
        $("#adm-backups-status").textContent = t("backupRestored", r.kept);
        await loadInfo();
        await loadDocs();
      } catch (e) { $("#adm-backups-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
      btn.disabled = false;
    });
    ul.append(li);
  }
  if (list.length) box.append(ul);
}
async function backupNow() {
  const btn = $("#btn-backup"), line = $("#adm-backups-status");
  btn.disabled = true;
  line.textContent = t("backupMaking");
  try {
    const r = await postJSON("/api/library/backups", {});
    line.textContent = t(r.ok ? "backupMade" : "backupNotMade");
    loadBackups();
  } catch (e) { line.textContent = `${t("errorPrefix")}: ${e.message}`; }
  btn.disabled = false;
}
async function loadRemoved() {
  const box = $("#adm-removed");
  let list = [];
  try { list = await getJSON("/api/library/removed"); } catch (e) { box.innerHTML = `<p class="bad">${esc(e.message)}</p>`; return; }
  $("#adm-removed-count").textContent = list.length ? `(${list.length})` : "";
  if (!list.length) { box.innerHTML = `<p class="muted">${esc(t("admRemovedNone"))}</p>`; return; }
  const ro = (state.info || {}).read_only;
  box.innerHTML = "";
  const ul = document.createElement("ul");
  ul.className = "adm-doc-list";
  for (const e of list) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="adm-doc-name"></span> <span class="muted adm-doc-loc"></span> <span class="muted">${esc(fmtTime(e.removed_at))}</span>${ro
      ? "" : ` <button type="button" class="ghost small adm-restore">${esc(t("restore"))}</button>`}`;
    $(".adm-doc-name", li).textContent = e.title;
    $(".adm-doc-loc", li).textContent = [e.bucket || t("generalBucket"), e.rel_path].join(" / ");
    const b = $(".adm-restore", li);
    if (b) b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        const r = await postJSON("/api/library/removed/restore", { path: e.path });
        loadRemoved();
        await pollJob(r.job, t("restoring"));
      } catch (err) { b.disabled = false; alert(`${t("errorPrefix")}: ${err.message}`); }
    });
    ul.append(li);
  }
  box.append(ul);
}
function renderTraces() {
  const box = $("#trace-list");
  if (!state.traces.length) { box.innerHTML = `<p class="muted small">${esc(t("traceNone"))}</p>`; return; }
  box.innerHTML = state.traces.map((tr, i) => {
    const time = tr.at.toLocaleTimeString(LANG === "tr" ? "tr-TR" : "en-GB");
    const srcs = tr.sources || [];
    const src = srcs.map((x) => `<li>[${esc(x.n)}] ${esc(x.doc_title || "")}${x.section ? ` — ${esc(x.section)}` : ""}${x.page_start ? ` — s. ${esc(x.page_start)}` : ""}${x.cited ? ` <span class="tag">${esc(t("traceCited"))}</span>` : ""}</li>`).join("");
    const tools = tr.tools.map((x) => `<li>${esc(x)}</li>`).join("");
    return `<details class="trace"${i === 0 ? " open" : ""}><summary><span class="muted small">${esc(time)}</span> ${esc(tr.question)}
        <span class="small muted">(${esc(tr.status || t("traceRunning"))})</span></summary>
      ${tr.plan ? `<div class="small muted trace-plan">${tr.plan}</div>` : ""}
      <details class="trace-part trace-thinking-box"><summary>${esc(t("traceThinking"))}${tr.reasoning ? ` (${fmtInt(tr.reasoning.length)})` : ""}</summary>
        ${tr.reasoning ? `<pre class="trace-thinking">${esc(tr.reasoning)}</pre>` : `<p class="small muted">${esc(t("traceNoThinking"))}</p>`}</details>
      <details class="trace-part trace-search-box"><summary>${esc(t("traceSearches"))} (${srcs.length})</summary>
        ${tools ? `<div class="small"><b>${esc(t("traceTools"))}</b><ul>${tools}</ul></div>` : ""}
        <div class="small"><b>${esc(t("traceSources"))}</b><ol class="trace-sources">${src || "<li>—</li>"}</ol></div></details>
    </details>`;
  }).join("");
}
async function loadUsage() {
  $("#usage-status").textContent = "";
  try {
    const u = await getJSON("/api/usage");
    $("#usage-enabled").checked = u.enabled;
    $("#usage-share-feedback").checked = !!u.share_feedback;
    $("#usage-dir").value = u.custom ? u.dir : "";
    loadSharedFeedback(!!u.share_feedback);
    $("#usage-dir").placeholder = u.custom ? "" : u.dir;
    $("#usage-me").textContent = t("usageMe", u.user, u.machine, u.file);
    $("#btn-usage-open").hidden = !(state.info && state.info.desktop);
    const head = `<tr><th>${esc(t("usageUser"))}</th><th class="num">${esc(t("usageQuestions"))}</th><th class="num">${esc(t("usageTokens"))}</th>`
      + `<th class="num">${esc(t("usageAvg"))}</th><th>${esc(t("usageLast"))}</th></tr>`;
    const rows = (u.users || []).map((x) => `<tr><td>${esc(x.user)}</td><td class="num">${fmtInt(x.questions)}</td><td class="num">${fmtInt(x.tokens)}</td>`
      + `<td class="num">${fmtInt(x.avg_tokens)}</td><td>${esc(fmtTime(x.last))}</td></tr>`).join("");
    $("#usage-table").innerHTML = (u.last_error ? `<div class="verify warning">${esc(t("usageError", u.last_error))}</div>` : "")
      + (rows ? `<table class="usage-table"><thead>${head}</thead><tbody>${rows}</tbody></table>`
        + `<p class="hint">${esc(t("usageTokensHint"))}</p>` : `<p class="muted small">${esc(t("usageNone"))}</p>`)
      + ((u.errors || []).length ? `<ul class="small bad">${u.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "");
  } catch (e) { $("#usage-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}
async function loadSharedFeedback(on) {
  const box = $("#usage-feedback");
  let items = [];
  try { items = (await getJSON("/api/feedback/shared")).items || []; } catch { /* the folder is away: the list stays empty */ }
  $("#usage-feedback-box").hidden = !on && !items.length;
  $("#usage-feedback-count").textContent = items.length ? `(${items.length})` : "";
  box.innerHTML = items.length ? items.map((f) => {
    const c = f.correction || {};
    const fix = [[c.value, c.unit].filter(Boolean).join(" "), c.parameter, c.document, c.page ? t("fbPageShort", c.page) : ""].filter(Boolean).join(" · ");
    return `<div class="fb-item"><div>${f.rating === "up" ? "👍" : "👎"} <b>${esc(f.question || "")}</b></div>
      <div class="muted">${esc(f.user || "")} · ${esc(fmtTime(f.created_at))}${f.unanswerable ? ` · ${esc(t("fbNotInDocs"))}` : ""}</div>
      ${fix ? `<div>${esc(t("fbCorrection"))}: ${esc(fix)}</div>` : ""}${c.note ? `<div>${esc(c.note)}</div>` : ""}
      <details><summary>${esc(t("fbAnswer"))}</summary><div class="fb-answer">${esc(f.answer || "")}</div></details></div>`;
  }).join("") : `<p class="muted">${esc(t("sharedFeedbackNone"))}</p>`;
}
async function saveUsage() {
  try {
    const r = await postJSON("/api/settings", { usage: { enabled: $("#usage-enabled").checked, share_feedback: $("#usage-share-feedback").checked, log_dir: $("#usage-dir").value.trim() } }, "PUT");
    await loadUsage();
    $("#usage-status").textContent = r.error ? `${t("errorPrefix")}: ${r.error}` : t("usageSaved");
  } catch (e) { $("#usage-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
}

// ------------------------------------------------------------------ personal library
// The user's own files: copied into their personal folder and indexed there, searched with the shared library.
async function addPersonalFiles() {
  try {
    if (desk()) {
      const paths = await desk().pick_files();
      if (!paths || !paths.length) return;
      const r = await postJSON("/api/personal/add", { paths });
      await pollJob(r.job, t("personalIndexing"));
    } else {
      $("#personal-file-input").click();
    }
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}
async function uploadPersonal(files) {
  for (const f of files) {
    const fd = new FormData();
    fd.append("file", f);
    try { const r = await (await api("/api/personal/upload", { method: "POST", body: fd })).json(); await pollJob(r.job, t("personalIndexing")); }
    catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
  }
}
async function addPersonalFolder() {
  const p = desk() ? await desk().pick_folder() : prompt(t("pickFolderPrompt"), "");
  if (!p) return;
  const st = $("#personal-status");
  try {
    const r = await postJSON("/api/personal/folder", { path: p });
    st.textContent = t("personalFolderAdded", p.split(/[\\/]/).filter(Boolean).pop() || p);
    st.hidden = false;
    await loadInfo();
    renderCollections();
    await pollJob(r.job, t("personalIndexing"));
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}
async function unlinkPersonalFolder(f) {
  if (!confirm(t("personalUnlinkConfirm", f.name))) return;
  const st = $("#personal-status");
  try {
    const r = await api(`/api/personal/folders/${f.id}`, { method: "DELETE" }).then((x) => x.json());
    st.textContent = t("personalUnlinked", f.name, r.removed);
    st.hidden = false;
    if (f.bucket_id) state.selectedBuckets.delete(f.bucket_id);
    await loadInfo();
    await loadDocs();
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}
async function deletePersonal(doc, linked = false) {
  if (!confirm(t(linked ? "personalDeleteLinkedConfirm" : "personalDeleteConfirm", doc.title))) return;
  const st = $("#personal-status");
  try {
    const r = await api(`/api/personal/documents/${doc.id}`, { method: "DELETE" }).then((x) => x.json());
    st.textContent = r.trash === "recycle_bin" ? t("personalDeletedBin", doc.title)
      : r.trash === "folder" ? t("personalDeletedFolder", doc.title, r.path)
      : r.trash === "kept" ? t("personalDeletedKept", doc.title) : t("personalDeletedIndex", doc.title);
    st.hidden = false;
    state.selected.delete(doc.id);
    await loadInfo();
    await loadDocs();
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}

// The bar between the shared and the personal list: dragged with the mouse, ↑/↓ with the keyboard, double click or
// Enter puts it back in the middle. Kept across restarts.
const clampSplit = (r) => Math.min(0.85, Math.max(0.15, Number.isFinite(r) ? r : 0.5));
function applySrcSplit() {
  const r = clampSplit(state.ui.srcSplit);
  const c = Object.assign({ shared: false, personal: false }, state.ui.srcCollapsed);
  for (const [pane, closed] of Object.entries(c)) {
    $(`#src-${pane}`).classList.toggle("collapsed", closed);
    const btn = $(`.src-toggle[data-pane=${pane}]`);
    btn.setAttribute("aria-expanded", String(!closed));
    btn.title = t("srcCollapse");
  }
  // a collapsed list is only its title; the open one takes the room (both open: the bar divides it)
  $("#src-shared").style.flex = c.shared ? "0 0 auto" : c.personal ? "1 1 0" : `${r} 1 0`;
  $("#src-personal").style.flex = c.personal ? "0 0 auto" : c.shared ? "1 1 0" : `${1 - r} 1 0`;
  $("#src-splitter").hidden = c.shared || c.personal;
  $("#src-splitter").setAttribute("aria-valuenow", String(Math.round(r * 100)));
}
function toggleSrcPane(pane) {
  const c = Object.assign({ shared: false, personal: false }, state.ui.srcCollapsed);
  c[pane] = !c[pane];
  state.ui.srcCollapsed = c;
  saveUi();
  applySrcSplit();
}
function bindSrcSplitter() {
  const sp = $("#src-splitter");
  const set = (r) => { state.ui.srcSplit = clampSplit(r); applySrcSplit(); };
  sp.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    sp.setPointerCapture(e.pointerId);
    document.body.classList.add("resizing-src");
    const move = (ev) => { const box = $("#src-split").getBoundingClientRect(); set((ev.clientY - box.top) / box.height); };
    const up = () => {
      sp.removeEventListener("pointermove", move);
      sp.removeEventListener("pointerup", up);
      sp.removeEventListener("pointercancel", up);
      document.body.classList.remove("resizing-src");
      saveUi();
    };
    sp.addEventListener("pointermove", move);
    sp.addEventListener("pointerup", up);
    sp.addEventListener("pointercancel", up);
  });
  sp.addEventListener("keydown", (e) => {
    const r = clampSplit(state.ui.srcSplit);
    const step = e.shiftKey ? 0.15 : 0.05;
    const next = { ArrowUp: r - step, ArrowDown: r + step, Home: 0.15, End: 0.85, Enter: 0.5 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    set(next);
    saveUi();
  });
  sp.addEventListener("dblclick", () => { set(0.5); saveUi(); });
  applySrcSplit();
}

// Ayarlar › personal files: what the personal index holds of every document (indexed / partly / waiting / failed /
// file missing), when it was indexed, and - on demand - the pieces it was split into. Only reads.
let pstatusTimer = null;
async function refreshPersonalStatus() {
  if (!$("#dlg-settings").open) return;
  clearTimeout(pstatusTimer);
  const list = $("#pstatus-list");
  let r;
  try { r = await getJSON("/api/personal/status"); }
  catch (e) { list.innerHTML = `<p class="small bad">${esc(e.message)}</p>`; return; }
  const docs = r.documents || [];
  const c = r.counts || {};
  const parts = [];
  if (docs.length) parts.push(t("pStatusSummary", docs.length, c.indexed || 0, c.partial || 0, c.pending || 0, c.failed || 0, c.missing || 0));
  if (r.running) parts.push(t("pStatusRunning"));
  if ((r.unreachable || []).length) parts.push(t("pStatusUnreachable", r.unreachable.join(", ")));
  $("#pstatus-summary").textContent = parts.join(" ");
  if (!docs.length) list.innerHTML = `<p class="small muted pstatus-empty">${esc(t("pStatusNone"))}</p>`;
  else {
    const rows = docs.map((d, i) => {
      const content = [];
      if (d.n_chunks || d.n_pages) content.push(t("pContent", d.n_pages || 0, d.n_chunks || 0));
      if (d.tables) content.push(t("pTables", d.tables, d.tables_grounded || 0));
      if (d.parameters) content.push(t("pParams", d.parameters, d.parameters_verified || 0));
      if ((d.entities || []).length) content.push(t("pStandard", d.entities.join(", ")));
      return `<tr data-i="${i}"><td><span class="pst ${esc(d.status)}">${esc(t("pst_" + d.status))}</span></td>
        <td class="pst-doc"><b>${esc(d.title)}</b><br><span class="muted">${esc(d.bucket || t("personalGroup"))} · ${esc(d.file)}</span></td>
        <td>${d.ingested_at ? esc(fmtTime(d.ingested_at)) : "—"}</td>
        <td>${esc(content.join(" · ") || "—")}</td>
        <td><button type="button" class="ghost small pst-more" data-i="${i}">${esc(t("pDetail"))}</button></td></tr>`;
    }).join("");
    list.innerHTML = `<table class="pstatus-table"><thead><tr><th>${esc(t("pColStatus"))}</th><th>${esc(t("pColDoc"))}</th>
      <th>${esc(t("pColDate"))}</th><th>${esc(t("pColContent"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
    $$(".pst-more", list).forEach((b) => b.addEventListener("click", () => togglePersonalDetail(b, docs[Number(b.dataset.i)])));
  }
  if (r.running) pstatusTimer = setTimeout(() => refreshPersonalStatus().catch(() => {}), 3000);
}
function personalReason(d) {
  const lines = [];
  if (d.reason) lines.push(t("pr_" + d.reason, fmtTime((d.quality || {}).last_ok_at || d.ingested_at)));
  if (d.unreachable) lines.push(t("pr_unreachable"));
  return lines;
}
async function togglePersonalDetail(btn, d) {
  const row = btn.closest("tr");
  const open = row.nextElementSibling && row.nextElementSibling.classList.contains("pst-detail") ? row.nextElementSibling : null;
  if (open) { open.remove(); btn.textContent = t("pDetail"); return; }
  btn.textContent = t("pDetailClose");
  const detail = document.createElement("tr");
  detail.className = "pst-detail";
  detail.innerHTML = `<td colspan="5"><div class="pst-body"></div></td>`;
  row.after(detail);
  const body = $(".pst-body", detail);
  const issues = ((d.quality || {}).issues || []).map((it) => {
    const { text, act } = qIssue(it);
    return `<li>${esc(text)}${act ? `<br><span class="q-act small">${esc(t("qAction"))} ${esc(act)}</span>` : ""}</li>`;
  });
  const notes = personalReason(d).map((l) => `<li>${esc(l)}</li>`);
  body.innerHTML = (notes.length || issues.length) ? `<ul class="pst-issues small">${notes.join("")}${issues.join("")}</ul>` : "";
  if (!d.doc_id) return;
  const box = document.createElement("div");
  body.append(box);
  await loadPersonalChunks(d, box, 0);
}
async function loadPersonalChunks(d, box, offset) {
  let r;
  try { r = await getJSON(`/api/personal/documents/${d.doc_id}/chunks?offset=${offset}&limit=40`); }
  catch (e) { box.insertAdjacentHTML("beforeend", `<p class="small bad">${esc(e.message)}</p>`); return; }
  $(".pst-more-chunks", box)?.remove();
  if (!r.total && !r.chunks.length) { box.innerHTML = `<p class="small muted">${esc(t("pNoChunks"))}</p>`; return; }
  let ul = $(".pst-chunks", box);
  if (!ul) {
    box.insertAdjacentHTML("beforeend", `<p class="small pst-count"></p><ul class="pst-chunks"></ul>`);
    ul = $(".pst-chunks", box);
  }
  ul.insertAdjacentHTML("beforeend", r.chunks.map((ch) => {
    const pages = ch.page_start === ch.page_end ? ch.page_start : `${ch.page_start}–${ch.page_end}`;
    const kind = [ch.kind === "table" ? t("pChunkTable") : "", ch.evidence ? "" : t("pChunkSearchOnly"), `~${ch.tokens} token`].filter(Boolean).join(" · ");
    return `<li><div class="meta">${esc(t("pChunkMeta", ch.n, pages, ch.section || "—"))}${kind ? ` · ${esc(kind)}` : ""}</div>
      <div class="txt">${esc(ch.text)}${ch.cut ? " …" : ""}</div></li>`;
  }).join(""));
  const shown = $$("li", ul).length;
  $(".pst-count", box).textContent = t("pChunks", shown, r.total);
  if (shown < r.total) {
    const more = document.createElement("button");
    more.type = "button";
    more.className = "ghost small pst-more-chunks";
    more.textContent = t("pMore");
    more.addEventListener("click", () => loadPersonalChunks(d, box, shown));
    box.append(more);
  }
}
async function rescanPersonal() {
  try { const r = await postJSON("/api/personal/rescan", {}); await pollJob(r.job, t("personalIndexing")); }
  catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
  refreshPersonalStatus();
}
async function changePersonalDir() {
  const cur = ((state.info || {}).personal || {}).dir || "";
  const p = desk() ? await desk().pick_folder() : prompt(t("personalDirPrompt"), cur);
  if (!p || p === cur) return;
  try {
    const r = await postJSON("/api/settings", { paths: { personal_dir: p } }, "PUT");
    if (r.error) alert(`${t("errorPrefix")}: ${r.error}`);
    // another personal folder is another personal library: nothing selected or cited in the old one carries over
    state.selected.clear();
    state.selectedBuckets.clear();
    newChat(t("personalSaved"));
    await loadInfo();
    await loadDocs();
  } catch (e) { alert(`${t("errorPrefix")}: ${e.message}`); }
}

// ------------------------------------------------------------------ tools (techrag/facts.py): what the documents say, no model asked
const TOOL_MAX = 300;           // lines of a list on the page; Excel gets all of them
function showTools(on) {
  $("#tools").hidden = !on;
  $("#layout").classList.toggle("with-tools", on);
  $("#btn-tools").setAttribute("aria-expanded", String(on));
  $("#btn-tools").classList.toggle("active", on);
  if (on) { fillToolDocs(); const f = $(".tool-page:not([hidden]) input, .tool-page:not([hidden]) select"); if (f) f.focus(); }
}
function showTool(id) {
  $$(".tool-tab").forEach((b) => { const on = b.dataset.tool === id; b.classList.toggle("active", on); b.setAttribute("aria-selected", String(on)); });
  $$(".tool-page").forEach((p) => { p.hidden = p.id !== id; });
}
const docName = (d) => d.full_title || d.title;
function fillToolDocs() {
  const docs = state.docs.filter((d) => !d.missing).slice().sort((a, b) => docName(a).localeCompare(docName(b), LANG, { numeric: true }));
  const options = docs.map((d) => `<option value="${d.id}">${esc(docName(d))}</option>`).join("");
  for (const id of ["#revs-a", "#revs-b", "#req-doc"]) {
    const sel = $(id), was = sel.value;
    sel.innerHTML = options;
    if (docs.some((d) => String(d.id) === was)) sel.value = was;
  }
  if (docs.length > 1 && $("#revs-a").value === $("#revs-b").value) {
    // two revisions of one standard stand next to each other in the list; the older one is marked as superseded
    const old = docs.find((d) => d.superseded_by && docs.some((x) => x.id === d.superseded_by));
    $("#revs-a").value = old ? old.id : docs[0].id;
    $("#revs-b").value = old ? old.superseded_by : docs[1].id;
  }
}
// Opens a page at the right with the sentence or the table value marked on it.
async function showPlace(docId, page, what) {
  const seq = ++state.viewSeq;
  showRight();
  const doc = state.docs.find((d) => d.id === docId);
  const pane = $("#tab-source");
  let r = { regions: [], n_pages: page, sha256: "" };
  try { r = await postJSON(`/api/documents/${docId}/place`, Object.assign({ page }, what)); } catch { /* the page is shown without a mark */ }
  if (seq !== state.viewSeq) return;
  if (doc && !/\.pdf$/i.test(doc.rel_path || doc.path || "")) { showDocument(docId, page); return; }
  pane.innerHTML = `<div class="source-card pdf"><h3 class="source-title">${esc(doc ? docName(doc) : "")}</h3><div class="pv"></div></div>`;
  pageViewer($(".pv", pane), docId, page, r.n_pages, { sha: r.sha256, regions: r.regions, toc: "src" });
}
function wireGo(box) {
  $$(".tool-go", box).forEach((el) => {
    const go = () => showPlace(+el.dataset.doc, +el.dataset.page, JSON.parse(el.dataset.what || "{}"));
    el.tabIndex = 0;
    el.setAttribute("role", "button");
    el.addEventListener("click", go);
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
  });
}
const goAttr = (doc, page, what) => `class="tool-go" data-doc="${doc}" data-page="${page}" data-what="${esc(JSON.stringify(what))}" title="${esc(t("toolGo", page))}"`;
const pageTag = (p) => `<span class="page">${esc(t("fbPageShort", p))}</span>`;
// The documents chosen at the left, one by one or by their bucket; none: all.
const scopedDocs = () => (state.selected.size || state.selectedBuckets.size
  ? state.docs.filter((d) => state.selected.has(d.id) || state.selectedBuckets.has(d.bucket_id)).map((d) => d.id) : []);
async function runLookup() {
  const q = $("#lookup-q").value.trim(), out = $("#lookup-out");
  if (!q) return;
  out.innerHTML = `<p class="muted">${esc(t("toolSearching"))}</p>`;
  let r;
  try { r = await getJSON(`/api/tools/lookup?q=${encodeURIComponent(q)}${scopedDocs().map((id) => `&doc=${id}`).join("")}`); }
  catch (e) { out.innerHTML = `<p class="bad">${esc(e.message)}</p>`; return; }
  const name = (id) => { const d = state.docs.find((x) => x.id === id); return d ? docName(d) + (d.superseded_by ? ` (${t("toolSuperseded")})` : "") : "?"; };
  let html = "", last = "", doc = 0;
  for (const row of r.rows) {
    const group = JSON.stringify([row.doc_id, row.caption, row.header]);
    if (group !== last) {
      html += (last ? "</tbody></table>" : "") + (row.doc_id !== doc ? `<h3>${esc(name(row.doc_id))}</h3>` : "")
        + `<h4>${esc(row.caption || row.section || "")}</h4><table><thead><tr>${row.header.map((h) => `<th>${esc(h)}</th>`).join("")}<th></th></tr></thead><tbody>`;
      last = group; doc = row.doc_id;
    }
    const at = row.cells.findIndex((c, i) => i > 0 && /\d/.test(c) && /min|max|typ|nom|value|değer/i.test(row.header[i] || ""));
    const what = { cells: row.cells, value: at > 0 ? row.cells[at] : row.cells.find((c, i) => i > 0 && /\d/.test(c)) || "", header: at > 0 ? row.header[at] : "" };
    html += `<tr ${goAttr(row.doc_id, row.page, what)}>${row.cells.map((c) => `<td>${esc(c)}</td>`).join("")}<td>${pageTag(row.page)}</td></tr>`;
  }
  if (last) html += "</tbody></table>";
  if (r.asked && (r.rows.length || r.sentences.length)) html = `<p class="muted small">${esc(t("toolAsked", r.asked))}</p>${html}`;
  if (r.sentences.length) {
    html += `<h3>${esc(t("toolSentences"))}</h3>` + r.sentences.slice(0, 60).map((s) => `<div class="req-item"><div ${goAttr(s.doc_id, s.page, { text: s.text })}>
      <div class="small muted">${esc(name(s.doc_id))} · ${esc(s.section || "")} · ${pageTag(s.page)}</div><div class="req-text">${esc(s.text)}</div></div></div>`).join("");
  }
  out.innerHTML = html ? html + (r.more ? `<p class="muted small">${esc(t("toolMore"))}</p>` : "") : `<p class="muted">${esc(t("toolNothing", q))}</p>`;
  wireGo(out);
}
async function compareRevisions() {
  const a = +$("#revs-a").value, b = +$("#revs-b").value, out = $("#revs-out"), line = $("#revs-status");
  $("#btn-compare-xlsx").hidden = true;
  if (!a || !b || a === b) { line.textContent = t("toolTwoDocs"); return; }
  line.textContent = t("toolComparing");
  out.innerHTML = "";
  let r;
  try { r = await getJSON(`/api/tools/compare?a=${a}&b=${b}`); } catch (e) { line.textContent = `${t("errorPrefix")}: ${e.message}`; return; }
  const v = r.values, q = r.requirements, s = r.sections;
  line.textContent = t("toolCompared", v.changed.length, v.same, q.changed.length, q.added.length, q.removed.length);
  $("#btn-compare-xlsx").hidden = false;
  $("#btn-compare-xlsx").dataset.url = `/api/tools/compare?a=${a}&b=${b}&format=xlsx&lang=${LANG}`;
  const what = (x) => ({ cells: x.cells, value: x.value.replace(/^([-+±<>≤≥~ ]*[\d.,]+).*$/, "$1"), header: x.column });
  const cell = (doc, x) => (x ? `<td ${goAttr(doc, x.page, what(x))}>${esc(x.value)} ${pageTag(x.page)}</td>` : "<td>—</td>");
  const cut = (list) => (list.length > TOOL_MAX ? `<p class="muted small">${esc(t("toolCut", TOOL_MAX, list.length))}</p>` : "");
  const table = (title, list, line_) => (list.length ? `<h3>${esc(title)} (${list.length})</h3><table><thead><tr><th>${esc(t("toolParam"))}</th><th>${esc(t("toolColumn"))}</th><th>${esc(r.old)}</th><th>${esc(r.new)}</th></tr></thead><tbody>${
    list.slice(0, TOOL_MAX).map(line_).join("")}</tbody></table>${cut(list)}` : "");
  const reqs = (title, list, doc) => (list.length ? `<h3>${esc(title)} (${list.length})</h3>${list.slice(0, TOOL_MAX).map((x) => `<div class="req-item"><div ${goAttr(doc, x.page, { text: x.text })}>
    <div class="small muted">${esc([x.number, x.title].filter(Boolean).join(" "))} · ${pageTag(x.page)}</div><div class="req-text">${esc(x.text)}</div></div></div>`).join("")}${cut(list)}` : "");
  out.innerHTML = [
    table(t("toolChangedValues"), v.changed, (x) => `<tr><td>${esc(x.new.label)}</td><td>${esc(x.new.column)}</td>${cell(a, x.old)}${cell(b, x.new)}</tr>`),
    table(t("toolAddedValues"), v.added, (x) => `<tr><td>${esc(x.label)}</td><td>${esc(x.column)}</td><td>—</td>${cell(b, x)}</tr>`),
    table(t("toolRemovedValues"), v.removed, (x) => `<tr><td>${esc(x.label)}</td><td>${esc(x.column)}</td>${cell(a, x)}<td>—</td></tr>`),
    q.changed.length ? `<h3>${esc(t("toolChangedReqs"))} (${q.changed.length})</h3>${q.changed.slice(0, TOOL_MAX).map((x) => `<div class="req-item"><div ${goAttr(b, x.new.page, { text: x.new.text })}>
      <div class="small muted">${esc([x.new.number, x.new.title].filter(Boolean).join(" "))} · ${pageTag(x.old.page)} → ${pageTag(x.new.page)}</div>
      <div class="req-text">${x.diff.map(([op, w]) => (op === "=" ? esc(w) : op === "-" ? `<del>${esc(w)}</del>` : `<ins>${esc(w)}</ins>`)).join(" ")}</div></div></div>`).join("")}${cut(q.changed)}` : "",
    reqs(t("toolAddedReqs"), q.added, b), reqs(t("toolRemovedReqs"), q.removed, a),
    s.added.length || s.removed.length ? `<h3>${esc(t("toolSections"))}</h3><ul>${s.added.map((x) => `<li><ins>+ ${esc(x)}</ins></li>`).join("")}${s.removed.map((x) => `<li><del>− ${esc(x)}</del></li>`).join("")}</ul>` : "",
  ].join("") || `<p class="muted">${esc(t("toolSame"))}</p>`;
  wireGo(out);
}
let reqItems = [];
function renderReqs() {
  const words = $("#req-filter").value.trim().toLowerCase().split(/\s+/).filter(Boolean), out = $("#req-out"), doc = +$("#req-out").dataset.doc;
  const list = reqItems.filter((r) => words.every((w) => `${r.number} ${r.title} ${r.text}`.toLowerCase().includes(w)));
  out.innerHTML = list.slice(0, TOOL_MAX).map((r) => `<div class="req-item"><div ${goAttr(doc, r.page, { text: r.text.split("\n")[0] })}>
    <div class="small muted">${esc([r.number, r.title].filter(Boolean).join(" "))} · ${pageTag(r.page)} · ${esc(t({ must: "reqMust", never: "reqNever", should: "reqShould" }[r.kind]))}</div>
    <div class="req-text">${esc(r.text)}</div></div></div>`).join("") + (list.length > TOOL_MAX ? `<p class="muted small">${esc(t("toolCut", TOOL_MAX, list.length))}</p>` : "");
  wireGo(out);
}
async function runReqs() {
  const doc = +$("#req-doc").value, line = $("#req-status"), kinds = $$(".req-kind:checked").map((x) => x.value).join(",");
  $("#btn-req-xlsx").hidden = $("#req-filter").hidden = true;
  $("#req-out").innerHTML = "";
  if (!doc) return;
  if (!kinds) { line.textContent = t("toolNoKind"); return; }
  line.textContent = t("toolSearching");
  try { reqItems = (await getJSON(`/api/tools/requirements/${doc}?kinds=${kinds}`)).items; } catch (e) { line.textContent = `${t("errorPrefix")}: ${e.message}`; return; }
  line.textContent = reqItems.length ? t("toolReqCount", reqItems.length) : t("toolReqNone");
  $("#req-out").dataset.doc = doc;
  $("#req-filter").value = "";
  $("#btn-req-xlsx").hidden = $("#req-filter").hidden = !reqItems.length;
  $("#btn-req-xlsx").dataset.url = `/api/tools/requirements/${doc}?kinds=${kinds}&format=xlsx&lang=${LANG}`;
  renderReqs();
}
async function saveSheet(btn, line) {
  btn.disabled = true;
  try {
    const res = await api(btn.dataset.url);
    const m = /filename\*=UTF-8''([^;]+)/.exec(res.headers.get("Content-Disposition") || "");
    saveBlob(await res.blob(), m ? decodeURIComponent(m[1]) : "STU Plus.xlsx");
    line.textContent = t("exportDone");
  } catch (e) { line.textContent = `${t("errorPrefix")}: ${e.message}`; }
  btn.disabled = false;
}

// ------------------------------------------------------------------ wiring
function bind() {
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("#question").value.trim();
    if (q && !state.busy) { $("#question").value = ""; ask(q); }  // while answering, the typed question stays
  });
  $("#question").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); } });
  $("#messages").addEventListener("click", (e) => {
    const c = e.target.closest("button.cite");
    if (!c || c.closest(".source-card")) return;
    const msg = c.closest(".msg");
    const s = (msg && msg._sources || []).find((x) => x.n === +c.dataset.n);
    if (s) showSource(s, msg, c.dataset.claim ? +c.dataset.claim : null);
  });
  $("#btn-new-chat").addEventListener("click", () => newChat(t("newChatStarted")));
  $("#btn-chat-new").addEventListener("click", () => newChat(t("newChatStarted")));
  $("#btn-chat-clear").addEventListener("click", async () => {
    if (!confirm(t("chatsClearConfirm"))) return;
    try { await api("/api/chats", { method: "DELETE" }); } catch (e) { alert(e.message); return; }
    newChat(t("newChatStarted"));
    renderChats();
  });
  $$(".chat-export").forEach((b) => b.addEventListener("click", () => {
    const turns = ((state.conv || {}).turns || []).filter((x) => x.final && !x.final.clarify);
    if (!turns.length) { $("#chat-export-status").textContent = t("exportEmpty"); return; }
    exportTurns(b, b.dataset.format, state.conv.title || "", turns, $("#chat-export-status"));
  }));
  $("#btn-backup").addEventListener("click", backupNow);
  $("#btn-tools").addEventListener("click", () => showTools($("#tools").hidden));
  $("#btn-tools-close").addEventListener("click", () => showTools(false));
  $$(".tool-tab").forEach((b) => b.addEventListener("click", () => showTool(b.dataset.tool)));
  $("#lookup-form").addEventListener("submit", (e) => { e.preventDefault(); runLookup(); });
  $("#btn-compare").addEventListener("click", compareRevisions);
  $("#btn-req").addEventListener("click", runReqs);
  $("#req-filter").addEventListener("input", renderReqs);
  $("#btn-compare-xlsx").addEventListener("click", (e) => saveSheet(e.target, $("#revs-status")));
  $("#btn-req-xlsx").addEventListener("click", (e) => saveSheet(e.target, $("#req-status")));
  let chatTimer = null;
  $("#chat-filter").addEventListener("input", () => { clearTimeout(chatTimer); chatTimer = setTimeout(renderChats, 250); });
  $$(".side-tab").forEach((b) => b.addEventListener("click", () => showSide(b.dataset.side)));
  $("#btn-pending-cancel").addEventListener("click", () => setPending(null));
  $$("dialog [data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close("cancel")));
  $$(".lang").forEach((b) => b.addEventListener("click", () => {
    LANG = b.dataset.lang;
    safeSet("techrag.lang", LANG);
    applyI18n();
    renderInfo();
    renderCollections();
    postJSON("/api/settings", { ui: { language: LANG } }, "PUT").catch(() => {});
  }));
  $("#btn-settings").addEventListener("click", () => openSettings().catch((e) => alert(e.message)));
  $("#set-judge").addEventListener("change", syncJudge);
  $$("#mode-pick button").forEach((b) => b.addEventListener("click", () => {
    safeSet("techrag.mode", b.dataset.mode);
    renderModePick();
    $("#question").focus();
  }));
  $("#btn-save-settings").addEventListener("click", saveSettings);
  $("#btn-save-admin-settings").addEventListener("click", saveAdminSettings);
  ["#set-tls-system", "#set-tls-proxy", "#set-tls-ca"].forEach((id) => $(id).addEventListener("change", applyTls));
  $("#btn-pick-ca").addEventListener("click", pickCaFiles);
  $("#btn-admin").addEventListener("click", () => openAdmin());
  $("#admin-wrap").addEventListener("click", () => {   // locked: the reason, also on a touch screen
    const w = $("#admin-wrap");
    if (!w.classList.contains("locked")) return;
    w.classList.add("show-tip");
    clearTimeout(w.tipTimer);
    w.tipTimer = setTimeout(() => w.classList.remove("show-tip"), 3500);
  });
  $$(".adm-tab").forEach((b) => b.addEventListener("click", () => showAdminPage(b.dataset.page)));
  $("#btn-usage-save").addEventListener("click", saveUsage);
  $("#btn-usage-open").addEventListener("click", () => postJSON("/api/usage/open", {})
    .catch((e) => { $("#usage-status").textContent = `${t("errorPrefix")}: ${e.message}`; }));
  $("#btn-pick-usage").addEventListener("click", () => pickFolder($("#usage-dir")));
  $("#btn-personal-add").addEventListener("click", addPersonalFiles);
  $("#btn-personal-folder").addEventListener("click", addPersonalFolder);
  $("#btn-org-save").addEventListener("click", saveOrg);
  $("#btn-key-lock").addEventListener("click", toggleKeyLock);
  $("#btn-key-org").addEventListener("click", useOrgKey);
  $("#btn-mirror-sync").addEventListener("click", async () => {
    try { await postJSON("/api/library/mirror/sync", {}); setTimeout(async () => { await loadInfo(); renderMirror(); }, 800); }
    catch (e) { $("#lib-mirror-text").textContent = `${t("errorPrefix")}: ${e.message}`; }
  });
  $("#lib-mirror-on").addEventListener("change", async (e) => {
    try { await postJSON("/api/settings", { paths: { mirror: e.target.checked ? "auto" : "off" } }, "PUT"); await loadInfo(); await loadDocs(); renderMirror(); }
    catch (err) { alert(`${t("errorPrefix")}: ${err.message}`); }
  });
  $("#btn-pick-org").addEventListener("click", () => pickFolder($("#org-path")));
  $("#btn-pick-org-ask").addEventListener("click", () => pickFolder($("#org-ask-path")));
  $("#btn-org-use").addEventListener("click", () => { const p = $("#org-ask-path").value.trim(); if (p) useOrg(p); else $("#org-ask-path").focus(); });
  $("#btn-org-none").addEventListener("click", () => useOrg(""));
  $("#org-ask-path").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#btn-org-use").click(); } });
  $$(".src-toggle").forEach((b) => b.addEventListener("click", () => toggleSrcPane(b.dataset.pane)));
  $("#adm-doc-filter").addEventListener("input", renderAdminDocs);
  $("#btn-personal-rescan").addEventListener("click", rescanPersonal);
  $$(".theme").forEach((b) => b.addEventListener("click", () => chooseTheme(b.dataset.themeChoice)));
  $("#btn-pstatus-refresh").addEventListener("click", () => refreshPersonalStatus().catch(() => {}));
  $("#personal-change").addEventListener("click", (e) => { e.preventDefault(); changePersonalDir(); });
  bindSrcSplitter();
  $("#personal-file-input").addEventListener("change", (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    uploadPersonal(files);
  });
  $("#btn-eval-run").addEventListener("click", runEval);
  $("#btn-eval-compare").addEventListener("click", runCompare);
  $("#btn-eval-stop").addEventListener("click", () => { if (state.evalJob) postJSON(`/api/jobs/${state.evalJob}/cancel`, {}); });
  $("#btn-fb-export").addEventListener("click", exportFeedback);
  $("#btn-eval-download").addEventListener("click", () => downloadText("/api/eval/questions", "questions.yaml")
    .catch((e) => { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }));
  $("#btn-eval-download-library").addEventListener("click", () =>
    downloadText(`/api/eval/questions?set=library&limit=${evalLibraryLimit()}`, "library_questions.yaml")
      .catch((e) => { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }));
  $("#btn-ex-make").addEventListener("click", makeDrafts);
  $("#btn-ex-review").addEventListener("click", () => {
    if (!$("#ex-list").hidden) { $("#ex-list").hidden = true; return; }
    loadDrafts().catch((e) => { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; });
  });
  $("#btn-ex-download").addEventListener("click", () => downloadText("/api/eval/questions?set=expert", "expert_questions.yaml")
    .catch((e) => { $("#eval-status").textContent = `${t("errorPrefix")}: ${e.message}`; }));
  $("#btn-fb-send").addEventListener("click", submitFeedback);
  $("#btn-pick-lib").addEventListener("click", async () => { await pickFolder($("#lib-new-path")); showLibPending(); });
  $("#lib-new-path").addEventListener("input", showLibPending);
  $("#lib-readonly").addEventListener("change", showLibPending);
  $("#dlg-admin").addEventListener("close", async () => {
    const p = libPendingPath();
    if (!p) return;
    if (confirm(t("libPendingConfirm", p))) {
      if (!(await openLibraryNow())) { openAdmin("adm-library"); }   // the reason is shown there
    } else fillLibrary();
  });
  // Ctrl+B: the contents of the PDF shown in the source panel
  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || (e.key !== "b" && e.key !== "B")) return;
    const b = $("#tab-source .pv-toc:not([hidden])");
    if (b) { e.preventDefault(); b.click(); }
  });
  $("#btn-pick-publish").addEventListener("click", () => pickFolder($("#lib-publish-path")));
  $("#btn-open-lib").addEventListener("click", () => { openLibraryNow(); });
  $("#btn-publish").addEventListener("click", async () => {
    try { const r = await postJSON("/api/library/publish", { dest: $("#lib-publish-path").value }); $("#lib-status").textContent = t("published", r.path); }
    catch (e) { $("#lib-status").textContent = `${t("errorPrefix")}: ${e.message}`; }
  });
  $("#btn-reindex-all").addEventListener("click", () => { $("#dlg-admin").close(); rescan($("#lib-rebuild").checked); });
  $("#btn-migrate").addEventListener("click", async () => {
    $("#dlg-admin").close();
    try { const r = await postJSON("/api/library/migrate", {}); await pollJob(r.job, t("migrate")); }
    catch (e) { alert(e.message); }
  });
  $("#btn-add-files").addEventListener("click", addFiles);
  $("#add-file-input").addEventListener("change", (e) => {
    const files = [...e.target.files];
    e.target.value = "";  // choosing the same file again (e.g. after a failed upload) must work
    uploadFiles(files);
  });
  $("#lib-new-path").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#btn-open-lib").click(); } });
  $("#btn-add-folder").addEventListener("click", addFolder);
  $("#btn-rescan").addEventListener("click", () => rescan(false));
  $("#btn-quality").addEventListener("click", openQuality);
  $("#q-gaps").addEventListener("toggle", () => { if ($("#q-gaps").open) loadGaps(); });
  $("#q-all").addEventListener("change", renderQuality);
  $("#btn-job-close").addEventListener("click", () => { $("#job-box").hidden = true; });
  $("#doc-filter").addEventListener("input", (e) => { state.filter = e.target.value; renderCollections(); });
  $("#btn-toggle-left").addEventListener("click", () => setLeftCollapsed(leftOpen()));
  $("#btn-collapse-left").addEventListener("click", () => setLeftCollapsed(true));
  $("#btn-toggle-right").addEventListener("click", () => setRightHidden(rightOpen()));
  $("#btn-close-right").addEventListener("click", () => setRightHidden(true));
  bindSplitter();
}

(async function init() {
  LANG = safeGet("techrag.lang") || LANG;
  state.conv = emptyConv();
  bind();
  applyLayout();
  applyI18n();
  try {
    await loadInfo();
    applyI18n();
    await loadDocs();
    await checkOrgOnStart();
  } catch (e) {
    const b = $("#banner");
    b.hidden = false;
    b.textContent = `${t("errorPrefix")}: ${e.message}`;
  }
})();
