# OSTİM Sipariş Portalı: Tasarım (POC)

Tarih: 2026-12-11. Durum: Akış ve ekranlar kullanıcıyla konuşulup onaylandı ("olur başla"). Teknik bağlantılar mevcut kodun taramasına göre yazıldı.

## 1. Amaç ve neden

Tek bir OSTİM firmasının kapasitesinin yetmediği üretim taleplerini OSTİM birden çok firmaya böler ve müşteri için tek sipariş gibi yürütür: "OSTİM'e söyle, OSTİM halleder." Örnek: Müşteri 35.000 kauçuk conta istiyor. A firması 20.000, B 10.000, C 5.000 adet yapabiliyor. OSTİM bu sipariş için bir konsorsiyum kurar.

Xometry'den farkı: Xometry işi genelde tek atölyeye verir. Burada OSTİM bölgeyi tek büyük fabrika gibi çalıştırır.

Bu aşama bir POC. Gerçek firma verisiyle eşleştirme yapan, uçtan uca çalışan, sunuma ve birkaç gerçek firmayla denemeye hazır ilk sürüm.

Başarı ölçüsü: Bir talep müşteri formundan başlar; AI incelemesi, firma önerisi, konsorsiyum, firma cevapları, teklif ve müşteri onayı adımlarının hepsi ekranlardan yürür. Her adımda ilgili taraf anında haberdar olur.

## 2. Hedefler

- **Müşteri paneli:** Kayıt ve giriş. Talep açma: açıklama, foto/PDF, kalemler (miktar ve birim), bütçe, başlangıç ve bitiş tarihi. Taleplerini ve durumlarını görme, teklifi onaylama ya da reddetme, OSTİM ile mesajlaşma.
- **Yönetim paneli (mevcut panel):**
  - Yeni "Projeler" sekmesi: durum süzgeci, proje detayı, "İncele" (AI), konsorsiyum oluşturma, davetler ve cevaplar, açık adet takibi, müşteriye teklif, firma ve müşteriyle ayrı ayrı mesajlaşma.
  - "Firmalar" sekmesinde "Panel kullanıcısı aç".
  - E-posta ayarı.
- **Firma paneli:** Giriş ve ilk girişte şifre değiştirme. Gelen projeler: davete "varım" (kalem başına adet, birim fiyat, teslim tarihi) ya da "yokum" (sebep). OSTİM ile mesajlaşma. Profil: ürün ve hizmetler, elindeki malzemeler, kapasite, sorumlu kişi (ad, telefon, e-posta). Firma müşteri de olabilir; aynı panelde "Taleplerim" bulunur.
- **Bildirimler:** Sayfa açıkken canlı bildirim (ses, tarayıcı bildirimi, bildirim merkezi). Önemli olaylarda e-posta (Gmail). Yeni projede yöneticinin WhatsApp "kendine mesaj" sohbetine haber.
- **Uyarılar:** firma cevap verdi ya da reddetti, açık adet kaldı, adet karşılandı, müşteri onayladı ya da reddetti, yeni mesaj, cevap süresi yaklaştı ya da geçti, proje tarihi yaklaştı ya da geçti.
- **Arayüz:** İş dünyasına yakışan, animasyonlu, etkileşimli. OSTİM kimliğinde, koyu temalı, mobilde düzgün ve erişilebilir.

## 3. Hedef olmayanlar (bu aşamada yok)

- CAD/3D çizim analizi ve anında fiyat.
- Ödeme, fatura, sözleşme, garanti ve bakım süreçleri. Bunlar sonraki aşamada gelir. Veri modeli hangi firmanın hangi payı yaptığını tutar, böylece garanti sonra eklenebilir.
- Firmalara WhatsApp mesajı. Bu, sonra ayrı bir OSTİM numarasıyla gelir.
- Firmaların birbirini görmesi, firmayla müşterinin doğrudan konuşması.
- Ayrıntılı üretim takibi. Onaydan sonra yalnız "üretimde" ve "tamamlandı" durumları olur.
- Çoklu dil.

## 4. Anti-hedefler (çalışsa bile başarısızlık sayılır)

- Canlı sistemi bozmak. 2026-12-14 Pazartesi sunumundan önce canlıya hiçbir şey çıkmaz.
- Bir firmanın başka bir firmanın ya da müşterinin bilgisini görmesi.
- Müşteri bütçesinin firmalara sızması.
- Kişisel WhatsApp numarasından firmalara otomatik mesaj.
- Gmail hesabını spam'e düşürecek gönderim.
- Kasan, göz yoran, anlamsız animasyon.

## 5. Kısıtlar

- **Sunucu ve yığın:** Oracle ARM (4 çekirdek, 23 GB). Tek FastAPI uygulaması (ostim-api) Caddy arkasında çalışır, veri SQLite'ta (data/ostim.db). Ağır yeni bağımlılık eklenmez.
- **Geliştirme ve canlı:** Geliştirme yerelde yapılır. Canlıya Pazartesi sunumundan sonra, yedekli ve geri dönülebilir şekilde alınır. Site taraması (ostim-tara) çalışmaya devam eder.
- **AI:** Model Kaggle'da (BahadırAI, gemma3:27b) ya da Gemini'de çalışır; panelde hangisi seçiliyse o kullanılır. Kaggle her zaman açık olmayabilir.
- **KVKK:** Müşteri kaydında KVKK onayı alınır. Yüklenen dosyalar yalnız yetkili kişilere açılır.
- **E-posta:** Gmail uygulama şifresini yönetici panelden kendisi girer. Gönderimde günlük sınır vardır.

## 6. Yaklaşımlar

1. **Mevcut sistemin içinde ayrı modül (seçilen):** Yeni bir backend dosyası (router), yeni tablolar, yeni portal sayfası; yönetici tarafı mevcut panele eklenir. Bu sistemde zaten olanları kullanır: firma verisi, AI seçimi, WhatsApp oturumu, panel girişi.
2. **Ayrı servis (reddedildi):** WhatsApp oturumu yalnız tek süreçte tutulabilir. AI seçimi, firma verisi ve giriş sistemi ikiye katlanır.
3. **Hazır yazılım, örneğin Odoo portalı (reddedildi):** Firma verisi ve AI ile bağı kopuk kalır, ARM sunucuda da ağır çalışır.

## 7. Roller ve giriş

- **OSTİM yönetimi:** Mevcut panel girişini kullanır. Projeler sekmesi tüm panel kullanıcılarına görünür. Firma kullanıcısı açmak ve e-posta ayarı yalnız admin'e açıktır.
- **Firma kullanıcısı:** Hesabı yönetici açar: benzersiz kullanıcı adı ve ilk şifre. İlk girişte şifre değiştirmek zorunludur. POC'de bir firmaya bir kullanıcı açılır. Kullanıcı açılınca firma profili bizdeki veriyle (web profili, yetenekler, iletişim) dolu gelir, firma düzeltir.
- **Müşteri:** Kendisi kaydolur. Alanlar: unvan (tüzel kişi), vergi no (isteğe bağlı), ad soyad, e-posta, telefon, adres, şifre, KVKK onayı.
- **Giriş sayfası:** Tek portal adresi: /portal. "Müşteri" ve "Firma" diye iki sekme vardır; müşteri e-postayla, firma kullanıcı adıyla girer. Müşteri kaydı da bu sayfadadır.

## 8. Akış ve durumlar

### Akış

1. Müşteri (ya da müşteri gibi davranan bir firma) talep açar.
2. Talep panele "Yeni" olarak düşer. Panel kullanıcılarına canlı bildirim, yöneticinin WhatsApp kendine mesaj sohbetine haber gider: "Orhan başkanım, yeni bir proje talebi geldi: …"
3. Yönetici "İncele"ye basar. AI kalemleri, miktarları, malzeme ve süreçleri, gereken yetenekleri ve belirsizlikleri çıkarır. Yönetici kalemleri düzeltir.
4. "Konsorsiyum oluştur" açılır. Sistem firma önerir; her öneri neden önerildiğini gösterir. Yönetici seçer, cevap için son tarih belirler, daveti gönderir.
5. Firma, panelde ve e-postada daveti görür. "Varım" diyorsa kalem başına yapabileceği adedi, birim fiyatı ve teslim tarihini yazar. "Yokum" diyorsa sebebini yazar. Teklif müşteriye gidene kadar cevabını değiştirebilir.
6. Yönetici payları atar. Varsayılan dağılımı sistem önerir: firmaların verdiği adetlere göre, en ucuz ve en erken teslim edenden başlar. Bir firma reddederse onun payı açık kalır ve "5.000 adet açık" görünür. Yönetici yeni firma davet eder ya da payı başka firmaya kaydırır.
7. Tüm kalemler karşılanınca yönetici müşteriye teklif gönderir. Varsayılan fiyat firmaların toplamıdır; yönetici değiştirebilir, fark yalnız yöneticiye görünür. Teslim tarihi en geç teslim eden firmanın tarihidir.
8. Müşteri onaylar ya da reddeder. Onayda firmalara "Onaylandı, payınız: X adet" bildirimi gider ve proje "Üretimde" olur. Sonra yönetici "Tamamlandı" der.

### Durumlar

- **Proje:** `taslak` (yalnız müşteride) → `yeni` → `incelemede` → `firmalara_soruldu` → `teklif_musteride` → `uretimde` → `tamamlandi`. Yan dallar: `reddedildi` (OSTİM uygun görmedi), `musteri_reddetti` (yönetici yeniden açabilir), `iptal`.
- **Davet:** `bekliyor` → `kabul` | `ret` | `geri_alindi` (OSTİM vazgeçti) | `suresi_doldu`.
- **Pay:** `davet_kalem.atanan` alanında tutulur ve teklif kesinleşene kadar değişebilir.

## 9. Ekranlar

### Panel → Projeler (yeni sekme)

- **Liste:**
  - Üstte durum çipleri (sayılarıyla), arama ve sıralama.
  - Her satırda: proje kodu, başlık, müşteri, kalem özeti, karşılanma çubuğu, en yakın tarih çipi, okunmamış mesaj rozeti.
  - Yeni gelen proje animasyonla listeye girer.
- **Detay:** Geniş çekmece ya da tam sayfa; panelin mevcut düzenine uyan seçilir. Sekmeler:
  - **Özet:** müşteri ve iletişim bilgisi, açıklama, dosyalar (foto önizleme, PDF), kalemler, bütçe, tarihler, durum adımları.
  - **İnceleme:** "İncele" düğmesi ve AI sonucu. Kalemler düzenlenebilir tablo olarak gelir; belirsizlikler ve müşteriye sorulacaklar listelenir.
  - **Konsorsiyum:** Yoksa "Oluştur". Varsa her kalem için karşılanma çubuğu, firmalar ve durumları (bekliyor, kabul, ret), cevapları, pay atama, "Teklifi hazırla".
  - **Mesajlar:** Kanal listesi (her firma ayrı, müşteri ayrı) ve sohbet.
  - **Teklif:** maliyet, müşteri fiyatı, fark, teslim tarihi, not, "Müşteriye gönder".
- **Firma önerisi penceresi:**
  - Aday firmalar puanla ve neden önerildikleriyle gelir: yetenek etiketi, küme, sitesinde geçen ifade, firma profili, sertifika.
  - Konkordato riski olan firmada uyarı çıkar.
  - "Panel hesabı var" işareti görünür. Hesabı olmayan firma da seçilebilir; o zaman hesap açma kısayolu çıkar.

### Panel → Firmalar

- Firma satırında ya da çekmecesinde "Panel kullanıcısı aç": kullanıcı adı ve ilk şifre girilir (şifre önerilir, kopyalanabilir).
- Hesap açılmışsa "Şifre sıfırla" ve "Hesabı kapat" düğmeleri görünür. Bunlar yalnız admin'e açıktır.

### Panel → Ayarlar → E-posta (admin)

- Gmail adresi, gönderen adı, uygulama şifresi. Şifre arayüze geri gönderilmez.
- "Deneme e-postası gönder" düğmesi, günlük sınır ve bugün gönderilen sayısı.

### Firma paneli (/portal)

- **Gelen projeler:**
  - Davet kartında proje başlığı, kalemler ve miktarlar, istenen teslim aralığı, cevap için geri sayım bulunur. Müşteri kimliği ve bütçe görünmez.
  - "Varım" formunda kalem başına adet, birim fiyat ve teslim tarihi girilir; toplam canlı hesaplanır. "Yokum" seçilirse sebep yazılır.
- **Projelerim:** Kabul edilen ve onaylanan işler ile atanan pay.
- **Mesajlar:** OSTİM ile birebir sohbet.
- **Profil:** ürün ve hizmetler, elindeki malzemeler, kapasite, sorumlu kişi, şifre değiştirme.
- **Taleplerim:** Firma müşteri olarak da talep açabilir; müşteri panelindeki akışla aynıdır.

### Müşteri paneli (/portal)

- **Kayıt ve giriş:** KVKK onayı alınır.
- **Yeni talep (3 adımlı sihirbaz):**
  1. İhtiyaç: başlık ve açıklama.
  2. Dosyalar: sürükle bırak, önizleme.
  3. Kalemler, bütçe ve tarihler.
- **Taleplerim:** Her talep durum adımlarıyla birlikte bir zaman çizelgesinde görünür.
- **Teklif kartı:** tutar, teslim tarihi ve "3 OSTİM firması" gibi konsorsiyum büyüklüğü (firma adları görünmez). "Onayla" ve "Reddet" düğmeleri onay penceresiyle çalışır.
- **Mesajlar:** OSTİM ile.

## 10. AI incelemesi ve firma önerisi

- **Girdi:** başlık, açıklama, müşterinin girdiği kalemler, tarihler. Görseller (en fazla 6 tane, uzun kenarı 1280 px'e küçültülür) ve PDF metni (mevcut PDF/OCR araçlarıyla çıkarılır, uzunsa kırpılır). Bütçe AI'ya gönderilmez.
- **Model:** Panelde seçili olan kullanılır (BahadırAI ya da Gemini); biri yoksa diğeri denenir. İkisi de yoksa açıklayıcı bir hata gelir ve yönetici kalemleri elle düzenler.
- **Çıktı (JSON):**
  ```json
  {
    "ozet": "...",
    "tur": "parca|makine|yazilim|hizmet|diger",
    "kalemler": [{"ad": "...", "miktar": 35000, "birim": "adet", "malzeme": "EPDM", "surecler": ["kauçuk kalıplama"], "aciklama": "..."}],
    "yetenekler": ["Kauçuk / sızdırmazlık"],
    "arama_terimleri": ["EPDM conta", "kauçuk kalıplama"],
    "sertifikalar": [],
    "belirsizlikler": ["Ölçü verilmemiş"],
    "musteriye_sorular": ["Conta iç ve dış çapı nedir?"]
  }
  ```
  `yetenekler` alanı, sistemdeki yetenek etiketleri listesinden seçilir; liste modele verilir, seçimi model yapar.
- **Firma önerisi puanı:** Her aday için şu kanıtlar toplanır ve her biri "neden" satırı olarak gösterilir:
  - firmanın kendi panel profilindeki ürün ve kapasite (en güçlü kanıt),
  - web sitesinden çıkan yetenek etiketi,
  - küme üyeliği ve faaliyet alanı,
  - rehberdeki sektör,
  - site taramasında arama terimlerinin geçtiği sayfalar,
  - istenen sertifika.

  Konkordato kaydı varsa uyarı eklenir ve puan düşer. İlk 20 aday gösterilir.

## 11. Paylaştırma ve teklif

- **Karşılanma:** Her kalem için `atanan` toplamı istenen miktarla karşılaştırılır. Çubuk her firmanın payını ayrı renkte, açık kalan kısmı taralı gösterir.
- **Önerilen dağılım:** Kabul eden firmalar birim fiyata, sonra teslim tarihine göre sıralanır. Her firmaya verdiği adet kadar pay verilir, toplam istenen miktarda durur. Yönetici payları elle değiştirebilir; payı firmanın verdiği adetten büyük olamaz.
- **Teklif:** Maliyet, kalem başına atanan adet ile birim fiyatın çarpımlarının toplamıdır. Müşteri fiyatını yönetici yazar (varsayılan maliyettir). Teslim tarihi atanan firmaların en geç tarihidir. Teklif gidince firma cevapları kilitlenir.

## 12. Bildirimler ve uyarılar

- **Olay tablosu:** Her olay bir bildirim kaydı üretir. Kayıtta alıcı (panel kullanıcısı, firma ya da müşteri), proje, tür, başlık, metin, bağlantı ve okundu bilgisi bulunur.
- **Canlı bildirim:**
  - Sayfa açıkken yeni bildirim sunucudan anında gelir (SSE; olmazsa 15 saniyede bir yoklama).
  - Bildirimle birlikte kısa bir zil sesi çalar. Ses Web Audio ile üretilir; Google'ın ses dosyası kopyalanmaz.
  - Sekme arka plandaysa tarayıcı bildirimi de çıkar; izin yalnız kullanıcı "Masaüstü bildirimlerini aç"a basınca istenir.
  - Ses ilk tıklamadan sonra açılır (tarayıcı kuralı). Sessize alma düğmesi vardır ve seçim hatırlanır. Art arda çok olay gelirse tek ses çalar.
- **Bildirim merkezi:** Zil simgesi ve okunmamış rozeti; rozet sayısı ekran okuyucuya anlamlı bir cümleyle duyurulur. Toast 4 saniyede kaybolur, kayıt merkezde kalır.
- **E-posta:** Yalnız önemli olaylarda gider: davet, teklif, onay/ret, yeni mesaj. Mesaj e-postası aynı kanal için en fazla 30 dakikada bir gönderilir. Günlük sınır vardır ve gönderimler kayda geçer. Firmaya giden e-postada müşteri kimliği ve bütçe yer almaz. Firmanın e-postası profildeki sorumlu kişiye gider.
- **WhatsApp:** Yalnız yöneticinin kendine mesaj sohbetine gider: yeni proje ve müşteri kararı. Mevcut hitap ayarı ("Orhan başkanım") kullanılır.
- **Zamanlı uyarılar:** 10 dakikada bir kontrol yapılır. Kontroller:
  - davetin cevap süresine 24 saat kaldıysa ya da süre geçtiyse,
  - projenin bitiş tarihine 3 gün ya da 1 gün kaldıysa ya da tarih geçtiyse,
  - teklif 3 gündür müşteride cevapsız bekliyorsa.

  Aynı uyarı ikinci kez gönderilmez.

## 13. Arayüz yönü

- **Kimlik:** Panelin mevcut dili kullanılır: OSTİM kırmızısı, mürekkep rengi, pahlı köşeler, mevcut yazı tipi. Portal, panelin renk ve gölge değişkenlerini paylaşır, kendi stil dosyasıyla genişletir. Koyu tema da desteklenir.
- **Akılda kalan öğe: karşılanma çubuğu.** Firmaların payları hedef miktara doğru dolar, sayılar artarak gelir, açık kısım taralı görünür. "OSTİM tek fabrika" fikrini gözle anlatır. Cesaret bu öğede harcanır; geri kalan sade ve disiplinli kalır.
- **Anlamlı hareket:**
  - Durum değiştiğinde adım göstergesi geçişle ilerler.
  - Yeni bildirim zili hafifçe sallanır.
  - Yeni mesaj aşağıdan kayarak girer.
  - Gönder düğmesi yükleniyor, başarılı ve hata durumlarını gösterir.
  - Yüklenirken iskelet ekranlar görünür.

  Bir görünümde en fazla 1-2 öğe hareket eder. Hareket azaltma tercihi açıksa geçişler kısalır ya da kalkar.
- **Aciliyet:** Tarih çipi renkle birlikte simge ve metin de taşır ("2 gün kaldı", "Süre geçti"); renk tek başına anlam taşımaz.
- **Düzen:** Sayılar sabit genişlikte yazılır; rozetler ve sayılar için yer ayrılır, içerik zıplamaz.
- **Erişilebilirlik:** Formlarda görünür etiket olur, hata alanın altında çıkar. Klavyeyle tam kullanılır, odak halkası görünür.
- **Mobil:** 375 px'te taşma olmaz.

## 14. Teknik yapı

- **Bağlama:** Yeni backend `api/siparis.py` (APIRouter, uç noktalar) ve yardımcı modülleri: `api/sp_veri.py` (veritabanı, şema, zaman, ayar; `M` yalnız burada tutulur), `api/sp_yetki.py` (portal oturumu ve yetki), `api/sp_is.py` (iş kuralları ve görünümler), `api/sp_ai.py` (inceleme ve eşleştirme), `api/sp_bildirim.py` (canlı akış, e-posta, WhatsApp, zamanlı uyarı). main.py'ye yalnız dosya sonuna 4 satır eklenir: yol, içe aktarma, `_siparis.kur(sys.modules[__name__])`, `app.include_router(_siparis.router)`. Modüller `from main import` yapmaz; main'deki fonksiyonlara çağrı anında `M` üzerinden erişir (`M._index`, `M.panel_auth`, `M.admin_auth`, `M._hash`, `M._dogru`, `M._birincil`, `M._gemini_key`, `M.GEMINI_MODEL`, `M.MODEL_CFG`, `M._dosya_icerik`, `M._wa`, `M._WA_SIRA`, `M._terimler`, `M._adim`, `M._kume`). İş zamanlayıcısına (isler) iş eklenmez.
- **Veritabanı:** Portal verisi ayrı dosyada: `data/portal.db` (WAL, timeout 30, Row). Firma verisi ostim.db'den yalnız okunur (`M._index()`, istek başına bir kez; dönen sözlükler değiştirilmez). Firmaya bağ `firma_anahtar` ile kurulur ve yanında firma adı saklanır (anahtar ünvan değişince değişebilir).
- **Tablolar (portal.db):**
  - `musteri(id, unvan, vergi_no, ad, soyad, eposta UNIQUE, telefon, adres, sifre, kvkk_zaman, kvkk_surum, olusturma, son_giris, aktif)`
  - `firma_hesap(id, firma_anahtar UNIQUE, firma_ad, kullanici_adi UNIQUE, sifre, sifre_degismeli, olusturan, olusturma, son_giris, aktif)`
  - `firma_profil(firma_anahtar PK, urunler, malzemeler, kapasite, sorumlu_ad, sorumlu_telefon, sorumlu_eposta, guncelleme)`
  - `oturum(token_ozet PK, tur, kimlik, olusturma, bitis)`. Token SHA-256 özetiyle saklanır.
  - `proje(id, kod UNIQUE, sahip_tur, sahip_id, baslik, aciklama, butce, para_birimi, baslangic, bitis, durum, ai, ai_durum, ai_adim, ai_hata, ai_alindi, ai_model, teklif_tutar, teklif_maliyet, teklif_teslim, teklif_not, teklif_tarih, karar, karar_tarih, karar_not, olusturma, guncelleme)`
  - `kalem(id, proje_id, sira, ad, miktar, birim, malzeme, aciklama)`
  - `dosya(id, proje_id, yukleyen_tur, yukleyen_id, ad, mime, boyut, yol, firmaya_acik, olusturma)`
  - `davet(id, proje_id, firma_anahtar, firma_ad, durum, cevap_son, ret_sebep, notu, davet_eden, cevap_giren, olusturma, cevap_tarih)`, `UNIQUE(proje_id, firma_anahtar)`
  - `teklif_gecmis(id, proje_id, tutar, maliyet, teslim, notu, tarih, karar, karar_tarih, karar_not)`
  - `davet_kalem(davet_id, kalem_id, adet, birim_fiyat, teslim, atanan, PRIMARY KEY(davet_id, kalem_id))`
  - `mesaj(id, proje_id, kanal, gonderen_tur, gonderen_ad, metin, olusturma)`. Kanal `firma:<anahtar>` ya da `musteri` olur.
  - `okuma(okuyan, kanal, son_id, PRIMARY KEY(okuyan, kanal))`. Mesaj ve bildirim okunmamış sayısı bu filigrandan hesaplanır.
  - `bildirim(id, alici, proje_id, tur, baslik, metin, link, olusturma)`. Alıcı `ostim` (tüm panel kullanıcıları), `firma:<anahtar>` ya da `musteri:<id>` olur.
  - `uyari_izi(anahtar PK, olusturma)`
  - `eposta(id, alici, konu, govde_html, govde_metin, durum, deneme, hata, olusturma, gonderim)`
- **Ayar dosyaları:** `data/portal_ayar.json` (gönderen adres ve adı, e-posta açık/kapalı, OSTİM bildirim adresi, WhatsApp bildirimi açık/kapalı, portal adresi). `data/portal_eposta_sifre` (0600). Hiçbir yanıtta şifre dönmez, yalnız `sifre_var` döner.
- **Dosyalar:** `data/siparis/<proje_id>/<uuid>.<uzantı>`. Dosya başına en fazla 15 MB, projede en fazla 10 dosya. Her istekte tek dosya yüklenir (Caddy sınırı 70 MB). Tür ilk baytlardan denetlenir (jpg, png, webp, pdf).
- **İnceleme işi:** "İncele" bir arka plan iş parçacığı başlatır ve hemen döner. Adımlar sırayla şöyle ilerler: dosyalar okunuyor → AI çıkarımı → firma eşleştirme → hazır (ya da hata). Her adım veritabanına ve canlı akışa yazılır. Arayüzdeki ilerleme animasyonu bu adımlardan beslenir.
- **AI çağrısı:** Modülde yeni bir `json_any(mesajlar, sema, gorseller, pdfler, max_token=2000)` yazılır. Sırayı `M._birincil()` belirler, biri başarısız olursa diğeri denenir.
  - Ollama (Kaggle): `/api/chat` çağrılır; şema `format` alanında, görseller `images` alanında gider. Görsel desteklenmezse görseller OCR metniyle yeniden denenir. Kaggle'da şu an yalnız metin okuyan `qwen3:30b-a3b` yüklü olabilir.
  - Gemini: `generateContent` çağrılır; görseller ve PDF'ler `inline_data` olarak gider, cevap `responseMimeType: application/json` ile istenir.
  - İstemlerde "OSTIMAI" geçmez (Kaggle'daki arama katmanı devreye girmesin). Bütçe AI'ya gönderilmez. JSON ayrıştırma hatalara dayanıklı olur.
- **Eşleştirme:** `M._index()` üzerinden puanlanır. Kanıtlar ve ağırlıkları:

  | Kanıt | Puan |
  |---|---|
  | Firmanın panel profili (ürün, malzeme, kapasite metni) | +4 |
  | Yetenek etiketi kesişimi | +3 |
  | Faaliyet alanı ya da sektör adımı (`M._terimler`) | +2 |
  | Ad ve açıklamada konu kelimeleri | +1 |
  | Site taramasında arama terimi (site.db yalnız okunur, yoksa atlanır) | +1 ile +2 arası |
  | İstenen sertifika | +2 |

  Risk kaydı varsa puan yarıya iner ve uyarı eklenir. AI kapalıysa gereken yetenekler kural taramasıyla bulunur (`firma._YETENEK_RE`, eşik 1).
- **Canlı akış:** Tek süreç (tek uvicorn worker) olduğu için bellek içi yayın yapılır.
  - SSE `StreamingResponse` ile verilir, böylece hem yereldeki FastAPI 0.116'da hem sunucudaki 0.165'te çalışır.
  - Akış 25 saniyede kapanır, istemci `retry: 3000` ile yeniden bağlanır. 15 saniyede bir ping gider. Başlıklar: `Cache-Control: no-cache, no-transform` ve `X-Accel-Buffering: no`.
  - Yeniden bağlanınca kaçırılan olaylar `Last-Event-ID` ile veritabanından tamamlanır.
  - İş parçacıklarından yayın `loop.call_soon_threadsafe` ile yapılır.
  - EventSource başarısız olursa istemci 20 saniyelik yoklamaya geçer.
- **E-posta:** Standart kütüphanedeki `smtplib.SMTP_SSL('smtp.gmail.com', 465)` kullanılır. Kuyruk tablosundan arka plan iş parçacığı gönderir. Günlük sınır 150'dir. Aynı mesaj kanalı için en fazla 30 dakikada bir mesaj e-postası gider.
- **WhatsApp:** Yalnız async uçlardan `asyncio.create_task` ile gönderilir: `async with M._WA_SIRA: await M._wa.reply(...)`. `M._wa.ready()` değilse sessizce geçilir. Saatte en fazla 6 mesaj gider; metin "@OSTIMAI" ile başlamaz.
- **Zamanlı uyarılar:** `kur()` içinde bir kez başlayan hafif bir daemon iş parçacığı 10 dakikada bir çalışır. Saatler `Europe/Istanbul` diliminde hesaplanır. `OSTIM_PORTAL_UYARI=0` ile kapatılabilir.

## 15. Arayüz bağlantıları

- **Panel:**
  - `MENU`'ye yeni grup eklenir: `{ g: 'Sipariş' }`, `{ v: 'projeler', ad: 'Projeler', i: 'proje', say: 'projeler', kirmizi: true }`. Tüm panel kullanıcılarına görünür.
  - `GORUNUM.projeler(sec, p)` liste ve detay olarak çalışır (`#projeler?id=12` tam sayfa; çekmece kullanılmaz). Zamanlayıcılar dönen temizleyicide temizlenir.
  - Yeni ikonlar `IK`'ya eklenir.
  - Firma çekmecesindeki `.c-eylem` alanına ve firma rehberi satırına admin'e özel "Panel kullanıcısı aç" ya da "Panel hesabı" eklenir; form `modalAc` ile açılır.
  - E-posta ayarı Projeler görünümünde, admin'e özel ayar penceresinde durur.
  - Zil: mevcut ilan bildirimleri aynen kalır. Zil menüsünün üstüne "Sipariş" bölümü eklenir ve rozet iki sayıyı toplar; mevcut fonksiyonların içi değişmez, sarmalanır.
  - Projeler görünümünün başında ses ve masaüstü bildirimi düğmeleri bulunur.
  - Panel kodu ayrı dosyadadır: `web/panel-siparis.js` (IIFE, `window.SP`). `panel.js`'e yalnız küçük bağlantılar eklenir (menü girdisi, `GORUNUM.projeler`, ikonlar, zil sarmalayıcısı, firma çekmecesinde düğme, açılışta `SP.baslat()`).
  - Panel ve portalın ortak parçaları `web/sp-ortak.js` (`window.SPO`: ses, canlı akış, karşılanma çubuğu, tarih çipi, adım göstergesi, sohbet, dosya yükleyici, onay penceresi) ve `web/sp.css` (`sp-` önekli sınıflar) dosyalarındadır. `panel.css` değişmez. `panel.html`'de sürüm `?v=15` yapılır.
- **Portal:** Tek sayfa: `GET /portal` → `web/portal.html` (+ `portal.js`, `portal.css`). `panel.css` de bağlanır (değişkenler ve bileşenler). Panelin yardımcıları kopyalanır; `panel.js` sayfaya eklenmez. 401 alınca giriş ekranı gösterilir. Hash ile gezilir (`#davetler`, `#talep/12` gibi), e-postadaki bağlantılar doğrudan ilgili ekrana açılır.
- **Ses:** WebAudio ile iki tonlu kısa bir çan sentezlenir (yaklaşık 880 Hz'den 1320 Hz'e, 0,3 sn, üstel sönüm). AudioContext ilk tıklamada açılır. Sessize alma seçimi `localStorage`'da tutulur. 1,5 saniye içinde gelen olaylar tek seste birleşir.

## 16. Güvenlik ve gizlilik

- **Ayrı oturum:** Portal oturumunun çerezi ayrıdır: `ostim_portal` (HttpOnly, SameSite=Lax; https'te Secure). Portal hesapları panel kullanıcı tablosuna asla eklenmez, panel uç noktalarına erişemez.
- **Yetki her istekte denetlenir:**
  - Firma yalnız kendi davetlerini ve o projelerin arındırılmış görünümünü görür (müşteri kimliği, bütçe ve diğer firmalar yok).
  - Müşteri yalnız kendi projelerini görür (firma adları yok).
  - Dosya indirme ve canlı akış da aynı kurala uyar.
- **Origin denetimi:** Durum değiştiren portal ve yeni panel isteklerinde Origin başlığı varsa sitenin kendi adresiyle aynı olmalıdır.
- **Şifre ve giriş:** Şifreler `M._hash`/`M._dogru` ile (PBKDF2) saklanır, en az 8 karakterdir. Giriş denemesi IP ve hesap başına sınırlanır (10 dakikada 8 hata). Kayıt IP başına saatte 5 ile sınırlıdır.
- **Girdi:** Uzunluk sınırları var; ekrana basılan her metin kaçışlanır.
- **KVKK:** Kayıtta onay kutusu bulunur ve onay zamanı ile metin sürümü saklanır. Aydınlatma metni portalda kısa bir sayfa olarak yer alır.
- **Sırlar:** Hiçbir yanıtta dönmez.

## 17. Geliştirme, deneme, canlıya alma

- **Yerel çalıştırma:** Yerel Python 3.11 ile (FastAPI 0.116 kurulu), `OSTIM_DATA=<yerel deneme klasörü> OSTIM_ISLER=0 OSTIM_WA=0 python3 -m uvicorn api.main:app --port 8001` komutuyla.
- **Yerel veri:** Sunucudan yalnız firma tabloları salt okunur alınır: rehber_firma, rehber_sektor, sektorler, firma_detay, web_profil, firma_alan, kume_firma, kumeler, firma_arama, firma_secim, ilanlar, ilan_detay (yaklaşık 24 MB). Kişisel veri tabloları (uyeler, sohbet, kullanicilar, oturumlar) alınmaz. Yerel panel girişi için yerel bir `panel_pass` kullanılır.
- **Uçtan uca deneme:** Tarayıcıda müşteri talebi → inceleme → konsorsiyum → firma cevabı → teklif → onay akışı yürütülür.
- **Canlıya alma (Pazartesiden sonra, kullanıcı onayıyla):**
  - Sunucudaki dosyalar yedeklenir, yeni dosyalar gönderilir ve sunucuda derlenir.
  - Uçuşta ajan adımı yoksa ostim-api yeniden başlatılır; smoke denemesi yapılır. Hata olursa otomatik geri alınır.
  - SSE akışları 25 saniyede kapandığı için yeniden başlatma en fazla bu kadar bekler.
  - Sonra `portal.db` ve `data/siparis/` için günlük yedek önerilir.

## 18. Kararlar

**Kullanıcının kararları:**
- Çizim/CAD bu aşamada yok; önce minimal POC.
- Müşteri kendi panelinde teklifi görür ve onaylar. Fiyat bütçeden yüksek olabilir.
- Firmalar birbirini görmez.
- Firma hesaplarını OSTİM açar ("Firmalar" sekmesinden, kullanıcı adı ve şifreyle); firma şifresini kendi değiştirir.
- Firma paneli: gelen projeler, elindeki malzemeler, yapabilecekleri, sitedeki bilgiden bağımsız sorumlu kişi iletişimi.
- Firma müşteri de olabilir.
- Müşteri kaydı: tüzel kişi, ad soyad, adres, telefon.
- Bildirim: e-posta (daha önce verilen Gmail), yöneticiye WhatsApp ("Orhan başkanım…"). Firmalara WhatsApp sonraya kaldı.
- Arayüz: animasyonlu, etkileşimli, sayfa açıkken bildirim sesi, ilerleme ve tarih uyarıları; "son raddeye kadar" iş dünyasına yakışır.

**Benim kararlarım (kullanıcı düzeltebilir):**
- Bu iş 14 Aralık Pazartesi sunumunun parçası değildir. Tam POC yerelde, alttan üste (veri ve giriş, akış, bildirim, arayüz) kurulur; canlıya sunumdan sonra alınır.
- Davet edilen firma; başlığı, açıklamayı, AI özetini ve dosyaları görür, çünkü bunlar olmadan fiyat veremez. Müşteri adı, iletişim bilgisi ve bütçe hiçbir zaman görünmez. Yönetici bir dosyayı firmalardan gizleyebilir ("firmalara açık" anahtarı, varsayılan açık).
- Hesabı olmayan firmaya da davet gönderilebilir; panel "hesabı yok" uyarısı ve hesap açma kısayolu gösterir. Giriş bilgisini yönetici kopyalayıp elle iletir; şifre e-postayla gönderilmez.
- Yönetici, telefonla aldığı cevabı firma adına girebilir. Kayıtta cevabı kimin girdiği tutulur.
- Müşteri teklifi reddederse yönetici "Teklifi yeniden hazırla" ile projeyi yeniden açar, firma cevapları açılır, yeni teklif gönderilir. Eski teklifler `teklif_gecmis` tablosunda saklanır.
- Müşteri onaylayınca proje doğrudan "Üretimde" olur; ayrı bir "onaylandı" durumu yoktur. Talep, dosyalar eklenip "Gönder"e basılana kadar müşteride "taslak" olarak kalır, panele düşmez.
- OSTİM için ayarlarda isteğe bağlı tek bir bildirim e-posta adresi bulunur. Doluysa yeni proje ve müşteri kararı oraya da e-postayla gider.
- Firma tek adımda cevap verir; verdiği adet, en fazla yapabileceği miktardır, payı yönetici atar.
- Ret gelirse pay açık kalır; teklif yalnız tüm kalemler karşılanınca gider.
- Müşteri fiyatını yönetici yazar, varsayılanı maliyettir.
- Müşteri firma adlarını görmez, yalnız konsorsiyumdaki firma sayısını görür.
- Projeler sekmesi tüm panel kullanıcılarına açıktır; hesap açma ve e-posta ayarı yalnız admin'e.
- İlk girişte şifre değiştirmek zorunludur.
- E-posta yalnız önemli olaylarda gider; mesaj bildirimi 30 dakikada en fazla bir kez gönderilir.
- Zamanlı uyarı eşikleri bölüm 12'deki gibidir.

## 19. Builder'a bırakılanlar

- Görsel ayrıntılar (bölüm 13'teki yön içinde).
- Metinler ve e-posta şablonları.
- Öneri puanının ağırlıkları.
- Uç noktaların tam listesi ve alan adları (planda sözleşme olarak yazılır).
