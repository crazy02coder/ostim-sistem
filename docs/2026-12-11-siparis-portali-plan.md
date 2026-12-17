# OSTİM Sipariş Portalı: Uygulama Planı (sözleşme)

**Amaç:** Tasarımdaki POC'yi yazmak: müşteri talebi → AI incelemesi → firma önerisi → konsorsiyum → firma cevabı → pay → teklif → müşteri onayı; canlı bildirim, e-posta, WhatsApp (yalnız yönetici).
**Tasarım:** `docs/2026-12-11-siparis-portali-tasarim.md` (önce onu oku; bu plan onun teknik sözleşmesidir).
**Yığın:** FastAPI (tek dosya main.py + yeni router), SQLite (`data/portal.db`), düz JS/CSS (derleme yok).

## Genel kurallar (her görev için geçerli)

- Kullanıcı test istemiyor: **test yazma, tarayıcıda deneme yapma.** Yalnız derleme/içe aktarma kontrolü:
  - Python: `cd /Users/admin/Desktop/Project/ostim-sistem && python3 -m py_compile api/*.py && OSTIM_DATA=/private/tmp/claude-501/s/559435472772/scratchpad/bos-veri OSTIM_ISLER=0 OSTIM_WA=0 OSTIM_PORTAL_UYARI=0 python3 -c "import sys; sys.path.insert(0,'.'); import api.main"`
  - JS: `node --check web/<dosya>.js`
- Yalnız kendi dosyalarına dokun. `radar/`, main.py'nin var olan kısmı, `panel.css`, `app.js`, `index.html` değişmez (panel.js/panel.html'e yalnız Görev 6 küçük bağlantı ekler).
- Yeni bağımlılık yok (stdlib + mevcut fastapi/pillow/pypdf).
- Arayüz metinleri Türkçe, cümle düzeninde, etken çatı; eylem adı akış boyunca aynı ("Daveti gönder" → "Davet gönderildi"). Emoji ikon yok, SVG ikon.
- Sırlar (Gmail şifresi, anahtarlar) hiçbir yanıtta, logda, e-postada dönmez.
- Firma görünümünde müşteri kimliği/iletişimi/bütçe ve diğer firmalar; müşteri görünümünde firma adları hiçbir alanda (bildirim metni, SSE verisi, e-posta dahil) yer almaz.
- Saatler Unix saniye (float); tarihler `YYYY-MM-DD` metin. Son tarih = o günün İstanbul 23:59:59'u (`V.gun_sonu`).
- Hazır: `api/sp_veri.py` (şema, `baglan()`, zaman, biçim, ayar, `katla`, `M`), main.py sonundaki bağlantı, `api/siparis.py` iskeleti, `api/sp_ai.py` ve `api/sp_bildirim.py` geçici iskeletleri (imzalar sözleşmedir; sahibi tamamen yeniden yazar).

## Dosyalar ve sahipleri

| Görev | Dosyalar |
|---|---|
| 2 Bildirim | `api/sp_bildirim.py` |
| 3 AI | `api/sp_ai.py` |
| 4 Uç noktalar | `api/sp_yetki.py`, `api/sp_is.py`, `api/siparis.py` |
| 5 Ortak arayüz | `web/sp-ortak.js`, `web/sp.css` |
| 6 Panel | `web/panel-siparis.js`, `web/panel.js` (yalnız bağlantı satırları), `web/panel.html` |
| 7 Portal | `web/portal.html`, `web/portal.js`, `web/portal.css` |

Modüller main'e `V.M` ile erişir (`import sp_veri as V`; `V.M._index()`, `V.M._hash`, `V.M._dogru`, `V.M.panel_auth`, `V.M.admin_auth`, `V.M._birincil()`, `V.M.MODEL_CFG`, `V.M.GEMINI_KEY`, `V.M.GEMINI_MODEL`, `V.M._firma`, `V.M._ocr`, `V.M._wa`, `V.M._WA_SIRA`, `V.M._kume`, `V.M.WEB`, `V.M.AD_RE`, `V.M.EPOSTA_RE`, `V.M._ip`). `from main import` yasak.

**İşlem kuralı:** `bildir()`, `olay()`, `eposta_kuyrukla()`, `wa_bildir()`, `yenile_proje()` kendi bağlantılarını açar; **iş işlemi commit edildikten sonra** (`with V.baglan()` bloğunun dışında) çağrılır. Aksi halde SQLite kilitlenir.

## Durumlar

- Proje: `taslak` → `yeni` → `incelemede` → `firmalara_soruldu` → `teklif_musteride` → `uretimde` → `tamamlandi`; yan: `reddedildi`, `musteri_reddetti`, `iptal`. Etiketler `V.PROJE_DURUM`.
- Geçişler:
  - müşteri `gonder`: taslak → yeni
  - panel `incele` başlatınca: yeni → incelemede
  - ilk davet: yeni|incelemede → firmalara_soruldu
  - `teklif`: incelemede|firmalara_soruldu → teklif_musteride (tüm kalemler tam karşılanmış olmalı)
  - müşteri `karar=onay`: teklif_musteride → uretimde; `karar=ret`: → musteri_reddetti
  - panel `durum` işlemleri: `reddet` (yeni|incelemede|firmalara_soruldu → reddedildi, not müşteriye gider), `iptal` (taslak/tamamlandi/reddedildi/iptal dışı her durum → iptal), `tamamla` (uretimde → tamamlandi), `yeniden` (teklif_musteride|musteri_reddetti → firmalara_soruldu; cevaplar ve paylar açılır)
  - müşteri `iptal`: taslak|yeni|incelemede|firmalara_soruldu → iptal
- Davet: `bekliyor` → `kabul` (varım) | `ret` (yokum) | `geri_alindi` | `suresi_doldu` (zamanlı tarama; geç cevap yine kabul edilir).
- Firma cevabı ve pay ataması yalnız `V.CEVAP_ACIK_DURUM` (incelemede, firmalara_soruldu) içinde değişir; aksi 409 `{"kod":"kilitli"}`.

## Paylaştırma kuralları (sp_is)

- `teklif_edilen(kalem)` = durum `kabul` davetlerin `adet` toplamı; `atanan(kalem)` = aynı davetlerin `atanan` toplamı; `acik = miktar − atanan`.
- Atama: `0 ≤ atanan ≤ adet`; kalem başına Σatanan ≤ miktar; yalnız `kabul` davetler. Davet ret/geri_alindi olunca o davetin atananları 0. Firma adetini düşürürse `atanan = min(atanan, adet)`.
- Önerilen dağılım: her kalemde kabul edenleri (birim_fiyat ↑, teslim ↑, cevap_tarih ↑) sırala, kalan miktara kadar `min(adet, kalan)` ver.
- Maliyet = Σ atanan × birim_fiyat. Varsayılan teslim = atananı olan satırların en geç `teslim`i. `firma_sayisi` = atananı > 0 olan davet sayısı.
- Teklif gönderilince `teklif_gecmis`'e satır eklenir; karar o satıra da yazılır.
- `karsilanabilir` = her kalemde teklif_edilen ≥ miktar. `tam` = her kalemde atanan == miktar (en az 1 kalem varsa).

## Doğrulama sınırları

baslik 3–160; aciklama 10–5000; kalemler 0–50 (müşteri), 1–50 (panel kaydı); kalem ad 1–200, miktar 0 < x ≤ 1e9, birim 1–20 (varsayılan "adet"), malzeme ≤120, kalem aciklama ≤500; butce boş ya da 0–1e12; para_birimi `V.PARA_BIRIMI`; bitis zorunlu (≥ bugün), baslangic isteğe bağlı (boşsa bugün; bitis ≥ baslangic); mesaj 1–4000; sebep 3–500; notu ≤1000; unvan 2–160; ad/soyad `M.AD_RE`; eposta `M.EPOSTA_RE` ≤120 (küçük harfe çevrilir); telefon 7–20 karakter `[0-9+()\s-]`, en az 7 rakam; adres 5–300; vergi_no boş ya da 10–11 rakam; şifre 8–128; kullanici_adi `^[a-z0-9][a-z0-9._-]{2,31}$` (girişte küçük harfe çevrilir); cevap: adet 0–kalem miktarı, adet>0 ise birim_fiyat 0 < x ≤ 1e9 ve teslim ≥ bugün, "var" için en az bir adet>0; teklif tutar 0 < x ≤ 1e12; cevap_son ≥ bugün (varsayılan bugün+3).
Dosya: jpg/png/webp/pdf, ilk baytlarla denetlenir (`FFD8FF`, `89504E47`, `RIFF....WEBP`, `%PDF`), en çok 15 MB, projede en çok 10; ad gösterim için ≤120 harf, diskte `data/siparis/<proje_id>/<uuid>.<uzantı>`; boş dosya reddedilir.
Hız sınırları: portal girişi 10 dakikada 8 hata (IP ve hesap ayrı); kayıt saatte 5/IP; mesaj dakikada 20/gönderen.

## Hata biçimi

`{"detail": "Türkçe mesaj"}`; özel durumlarda `{"detail": {"kod": "...", "mesaj": "..."}}`: portal 401 `giris`, 403 `sifre_degis`, 409 `kilitli`. Var olmayan ya da yetkisiz kayıt her zaman 404 (varlık sızmasın).

## Görev 2: `api/sp_bildirim.py` (canlı akış, bildirim, e-posta, WhatsApp, zamanlı uyarı)

İmzalar (iskelettekilerle aynı, hepsi sözleşme):
- `test_sifirla()`, `baslat()` (siparis.kur çağırır: `OSTIM_PORTAL_UYARI != "0"` ise 10 dakikada bir `uyari_tara` çalıştıran daemon iş parçacığı; e-posta göndericisi ilk kuyruklamada tembel başlar), `loop_yakala()` (async uçlar çağırır; olay döngüsünü saklar).
- `bildir(alici, tur, baslik, metin="", proje_id=None, link="") -> int`: satır yazar, `bildirim` olayı yayınlar.
- `yenile(alici, proje_id, neden)`: kalıcı olmayan `yenile` olayı. `yenile_proje(proje_id, neden)`: 'ostim', proje sahibi ve geri alınmamış davetli firmalara `yenile` yayınlar (veri yalnız `{proje_id, neden}`).
- `okundu_isaretle(okuyan, kanal, son_id)`, `bildirimler(okuyan, alici, sonra=0, n=30) -> {bildirimler:[Bildirim], okunmamis, son_id}`.
- `async akis_yaniti(request, alici, okuyan) -> StreamingResponse` (SSE).
- `eposta_kuyrukla(alici, konu, metin, html="", anahtar="", aralik_sn=0) -> bool`, `eposta_dene(alici) -> {ok, hata}`, `eposta_durum() -> {gunluk_sinir:150, bugun, bekleyen}`.
- `wa_bildir(metin) -> bool`, `olay(tur, **v)`, `uyari_tara(simdi=None) -> int` (üretilen uyarı sayısı).

Davranış:
- Alıcı anahtarları: `ostim` (tüm panel kullanıcıları), `musteri:<id>`, `firma:<anahtar>`. Okuyan: `panel:<kullanıcı adı>` ya da portal kullanıcısının alıcı anahtarı. Bildirim okundu filigranı `okuma(okuyan, 'bildirim')`.
- Bellek içi yayın: alıcı → abone kuyrukları (asyncio.Queue). Her yerden (iş parçacığı dahil) `loop.call_soon_threadsafe(q.put_nowait, ...)`.
- SSE kablosu: ilk `retry: 3000`; bildirim: `id: <id>\nevent: bildirim\ndata: <Bildirim JSON>`; diğerleri: `event: yenile` / `event: ai` (`{proje_id, durum, adim}`); 15 sn'de bir `: ping`; akış `AKIS_SN = 25` sn sonra kapanır. `Last-Event-ID` başlığı ya da `?son=` > 0 ise o alıcının sonraki en çok 50 bildirimi önce gönderilir. Başlıklar: `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`. İstemci koparsa abonelik silinir.
- Bildirim nesnesi: `{id, tur, baslik, metin, link, proje_id, olusturma, okundu}`. `link` alıcının uygulamasına göre hash: panel `#projeler?id=5` (`&s=mesajlar&k=<kanal>` olabilir); portal `#talep/5`, `#talep/5/mesajlar`, `#davet/12`.
- `olay` tablosu (çağıran görev 4; `proje` = en az `{id, kod, baslik, durum}`):

| tur | yük | etki (bildirim `tur`) |
|---|---|---|
| talep_geldi | proje, musteri_ad | ostim `talep`; WhatsApp: "{hitap}, yeni bir proje talebi geldi: {kod} {baslik} ({musteri_ad}). Panel: {taban}/panel#projeler?id={id}"; ayar.ostim_eposta doluysa e-posta |
| ai_bitti | proje, basarili, hata | ostim `ai` (çağıran görev 3) |
| davet | proje, davet{id,cevap_son,notu}, alici, eposta, kalem_ozet | firma `davet` + e-posta (müşteri adı/bütçe yok) |
| davet_geri | proje, davet, alici | firma `davet_geri` |
| cevap | proje, davet{id,firma_ad,durum}, hepsi, karsilanabilir | ostim `cevap`; hepsi → ostim `hepsi`; karsilanabilir → ostim `karsilanabilir` |
| teklif | proje, alici, eposta, tutar_metin, teslim | müşteri `teklif` + e-posta |
| karar | proje, karar(onay/ret), notu, musteri_ad, firmalar[{alici,eposta,firma_ad,pay_metin}] | ostim `karar` + WhatsApp + ostim_eposta; onay → her firmaya `onay` ("Onaylandı. Payınız: …") + e-posta |
| durum | proje, islem(reddet/iptal/tamamla), notu, alicilar[{alici,eposta}] | her alıcıya `durum_<islem>`; reddet/iptal müşteriye e-posta |
| mesaj | proje, kanal, gonderen_tur, gonderen_ad, metin, alici, eposta | alıcıya `mesaj`; gönderen ostim ve e-posta varsa e-posta (anahtar `mesaj:<proje_id>:<kanal>`, aralık 1800 sn) |

- E-posta: `smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=30)`; `V.ayar()` eposta_acik + adres + `V.eposta_sifre()` doluysa kuyruğa alır; gönderici iş parçacığı sırayla yollar, 3 denemede `hata`. Günlük sınır 150 (İstanbul günü; aşılırsa `sinir`). `anahtar` + `aralik_sn` verilirse aynı anahtarla son `aralik_sn` içinde gönderilmiş/bekleyen varsa kuyruklamaz. UTF-8 başlıklar (`email.message.EmailMessage`), metin + HTML (satır içi stil, OSTİM kırmızısı #E31D1A başlık şeridi, tek düğme). Bağlantılar `V.taban_url()` + `/portal` + link (ostim için `/panel`). Şablon metinleri senin işin.
- WhatsApp: `V.ayar()["wa_acik"]` ve `V.M._wa.ready()` ise; saatte en çok 6; hitap `V.M._wa.ayar().get("hitap")` (boşsa "Merhaba"); metin "@OSTIMAI" ile başlamaz. Gönderim `async with V.M._WA_SIRA: await V.M._wa.reply(metin)`; olay döngüsündeysen `create_task`, iş parçacığından `asyncio.run_coroutine_threadsafe(..., LOOP)`. Hata yutulur.
- `uyari_tara`: (a) bekleyen davet: son tarihe ≤24 sa → firmaya `sure` ("Cevap süresi yarın doluyor") + e-posta; geçti → davet `suresi_doldu`, ostim `sure`. (b) aktif proje bitişi (firmalara_soruldu, teklif_musteride, uretimde): 3 gün, 1 gün, geçti → ostim `sure` (+ uretimde ise atananı olan firmalar). (c) teklif_musteride ≥3 gün → ostim + müşteri `sure`. Her uyarı `uyari_izi` anahtarıyla bir kez (`davet:<id>:24s`, `davet:<id>:gecti`, `proje:<id>:bitis3`, `bitis1`, `bitisgecti`, `teklif3`). Firma e-postası: `firma_profil.sorumlu_eposta`, yoksa `V.M._index()` kaydındaki eposta.

## Görev 3: `api/sp_ai.py` (inceleme ve firma önerisi)

- `test_sifirla()`, `incele_calisiyor(proje_id) -> bool`, `incele_baslat(proje_id, baslatan="") -> bool` (zaten çalışıyorsa False; değilse daemon iş parçacığı başlatır, hemen True döner), `oneriler_hesapla(proje_id, n=20) -> {oneriler:[Oneri], kaynak:"ai"|"kural"}`.
- Ek (iç ama adlandırılmış): `json_any(mesajlar, sema, gorseller=None, pdfler=None, max_token=2000) -> (dict|None, model_etiketi)`, `girdi_hazirla(proje, kalemler, dosyalar) -> {metin, gorseller, pdfler, ocr_metin}`, `sonuc_temizle(d) -> dict`, `kural_cikar(metin) -> {yetenekler, sertifikalar, arama_terimleri}`, `site_ara(terimler, n=400) -> {anahtar: {sayfa, ornek, url}}`.
- İş adımları; her adımda `proje.ai_durum/ai_adim` yazılır ve `sp_bildirim.yenile("ostim", pid, "ai")` + `ai` olayı yayınlanır:
  1. `ai_durum='calisiyor', ai_adim='dosyalar'`, proje `yeni` ise `incelemede`. Girdi: başlık, açıklama, kalemler, tarihler (**bütçe asla**). Görseller: en çok 6, uzun kenar 1280 px JPEG base64. PDF: pypdf ilk 8 sayfa ≤12000 harf; 200 harften azsa `V.M._ocr.pdf(ham)` (araç yoksa sessiz geç). Gemini'ye ayrıca ≤8 MB PDF baytları.
  2. `ai_adim='ai'`: `json_any`. Sıra `V.M._birincil()`; biri None verirse diğeri. Ollama: `V.M.MODEL_CFG` (url, model) `/api/chat`, `stream:false, think:false, format: şema`, görseller kullanıcı mesajının `images` alanında, `options {temperature:0.2, num_predict:max_token}`, zaman aşımı 150 sn; görsel hatasında görselsiz ve görsel OCR metniyle bir kez daha. Gemini: `V.M.GEMINI_KEY` dosyası, `x-goog-api-key` başlığı, `inline_data` (image/jpeg, application/pdf), `generationConfig {temperature:0.2, maxOutputTokens:max_token, responseMimeType:'application/json', responseSchema}`, zaman aşımı 90 sn. İstemde "OSTIMAI" geçmez. JSON ayrıştırma: ```json çitlerini at, ilk `{…}` bloğunu al. Model etiketi `"bahadirai:<model>"` ya da `"gemini:<GEMINI_MODEL>"`.
  3. Şema alanları: tasarım §10 (`ozet, tur, kalemler[{ad,miktar,birim,malzeme,surecler,aciklama}], yetenekler, arama_terimleri, sertifikalar, belirsizlikler, musteriye_sorular`). `sonuc_temizle`: türleri zorla, uzunlukları kırp (kalem ≤50, liste öğesi ≤20), `yetenekler`'i `V.M._firma.YETENEK` adlarıyla sınırla, miktarı sayıya çevir (geçersizse kalemi at). Projede kalem yoksa AI kalemleri `kalem` tablosuna eklenir; varsa yalnız `proje.ai` içinde kalır (panel "AI kalemlerini uygula" ile alır).
  4. `ai_adim='eslestirme'`: `oneriler_hesapla` → ilk 20 öneri `proje.ai` JSON'unun `oneriler` alanına. `ai_durum='hazir'`, `ai_alindi`, `ai_model`. `olay("ai_bitti", proje, basarili=True)`.
  5. Hata/iki model de yok: `ai_durum='hata'`, `ai_hata` = "Yapay zekâ şu an cevap vermiyor (Kaggle kapalı olabilir). Kalemleri elle düzenleyebilir, firma önerisini kural taramasıyla alabilirsin." Kural çıkarımıyla öneriler yine hesaplanıp saklanır (akış durmaz). `olay("ai_bitti", basarili=False, hata=...)`. İş parçacığı ne olursa olsun `calisiyor`'da kalmaz (try/finally). `calisiyor` ve `ai_alindi`'den (başlangıçta yazılır) 10 dk geçmişse `incele_calisiyor` False sayar, yeniden başlatmaya izin verir.
- `proje.ai` JSON: `{sonuc: <temiz şema>|null, kural: {yetenekler, sertifikalar, arama_terimleri}, oneriler:[Oneri], kaynak}`.
- Puan (`V.M._index()` bir kez; sözlükler değiştirilmez): firma panel profili (`firma_profil` ürün/malzeme/kapasite) terim içeriyor +4; yetenek kesişimi +3 (her biri, en çok +6); alan/sektör metninde terim +2; ad/açıklamada terim +1; site.db'de terim: 1 sayfa +1, ≥2 sayfa +2; istenen sertifika +2 (her biri). `risk` doluysa puan yarıya, `risk=True`, `risk_not` = ilk ilanın başlığı. Puanı ≥3 olanlar, puana göre, sonra hesabı olan önce; ilk `n`. Karşılaştırma `V.katla` ile; kısa (≤2 harf) ve genel kelimeler (adet, parça, üretim, imalat, hizmet, ve, ile, için…) terim sayılmaz.
- `site_ara`: `sqlite3.connect('file:<V.site_db_yol()>?mode=ro', uri=True)`; dosya yoksa ya da hata olursa `{}`. FTS5 `sayfa_fts MATCH` (terim kelimeleri OR, ≥4 harfe `*`), `bm25(sayfa_fts, 3.0, 1.0)`; `sayfa_fts.rowid = sayfa.id`; `site.firmalar` JSON `[[url, ad], ...]` → `V.M._kume.anahtar(ad)`; örnek = sayfa başlığı ya da metinden ≤120 harf.
- `Oneri`: `{anahtar, ad, puan, nedenler:[str], risk, risk_not, hesap_var, davetli, kumeler, logo, web, eposta_var}` (nedenler örn. "Yetenek: Kauçuk / sızdırmazlık", "Faaliyet alanı: Kauçuk ve plastik ürünler", "Sitesinde geçiyor: EPDM conta (3 sayfa)", "Firma profili: …", "Sertifika: ISO 9001", "Küme: Kauçuk"). `hesap_var`: aktif `firma_hesap`; `davetli`: bu projede geri alınmamış davet.

## Görev 4: `api/sp_yetki.py`, `api/sp_is.py`, `api/siparis.py` (uç noktalar)

- `siparis.kur(ana)`: `V.kur(ana)`, sonra `sp_bildirim.baslat()`; `sp_bildirim.loop_yakala()` dene. `router` üstünde `/portal` sayfası zaten var.
- **sp_yetki:** çerez `ostim_portal` (HttpOnly, SameSite=Lax, `secure = request.url.scheme == "https"`), 30 gün; `oturum.token_ozet = sha256(token)`. `kim(request) -> Kim|None`; bağımlılıklar `portal_kim` (401 kod giris), `portal_tam` (sifre_degismeli ise 403 kod sifre_degis), `portal_firma` (firma değilse 404). `origin_denetle(request)`: durum değiştiren her portal ve yeni panel POST'unda; `Origin` varsa `scheme://host` isteğin kendi kökü ile aynı değilse 403. Kapalı hesap ya da müşteri `aktif=0` oturumu geçersiz. Panel yetkisi `V.M.panel_auth` / `V.M.admin_auth` (Depends).
- `Kim`: `{tur:"musteri"|"firma", id, ad, unvan, eposta, telefon, firma_anahtar, firma_ad, kullanici_adi, sifre_degismeli, alici}`. Müşteri: ad="Ad Soyad", unvan=şirket. Firma: ad=unvan=firma_ad, eposta/telefon = profildeki sorumlu.
- Firma hem müşteri olabilir: talep uçları iki türe de açık; sahiplik `(sahip_tur, sahip_id) == (kim.tur, kim.id)`. Projenin sahibi firma o projeye davet edilemez (400).
- Mesaj kanalları: `musteri` (proje sahibiyle) ve `firma:<anahtar>`. Okundu filigranı `okuma(okuyan, "mesaj:<proje_id>:<kanal>")`. Panel okunmamış = gonderen_tur ≠ ostim olanlar; portal okunmamış = gonderen_tur = ostim olanlar. Portal görünümünde ostim mesajının `gonderen_ad`'ı "OSTİM".
- Panel dosyası ve portal dosyası: `FileResponse`, resim/pdf `inline`, `Content-Disposition` filename* UTF-8, `X-Content-Type-Options: nosniff`, `Cache-Control: private, max-age=3600`. Firma yalnız `firmaya_acik=1` dosyaları görür.
- Her değişiklikten sonra (commit dışında) `sp_bildirim.yenile_proje(pid, neden)` ve gerekiyorsa `olay(...)`. Talep gönderilince/karar verilince WhatsApp `olay` içinde.
- Firma hesabı açılınca `firma_profil` boşsa `_index` kaydından doldurulur: `sorumlu_eposta`=eposta, `sorumlu_telefon`=telefon, `urunler` = yetenekler virgülle.

### Ortak nesneler

- `Kalem` `{id, sira, ad, miktar, birim, malzeme, aciklama}` · `Dosya` `{id, ad, mime, boyut, gorsel, url, firmaya_acik}` (`firmaya_acik` yalnız panelde) · `Mesaj` `{id, gonderen_tur, gonderen_ad, metin, olusturma, benim}` · `Bildirim` (Görev 2).
- `Adim` (müşteri zaman çizelgesi): anahtarlar sırayla `talep` "Talep gönderildi", `inceleme` "OSTİM inceliyor", `firmalar` "Firmalardan teklif alınıyor", `teklif` "Teklif", `uretim` "Üretim", `tamam` "Tamamlandı"; her biri `{anahtar, ad, durum:"tamam"|"simdi"|"bekliyor"|"iptal", tarih}`; reddedildi/iptal/musteri_reddetti o anki adımı `iptal` yapar.
- `AiDurum` `{durum:"yok"|"calisiyor"|"hazir"|"hata", adim:"dosyalar"|"ai"|"eslestirme"|"", hata, alindi, model, sonuc, kural}`.
- `Karsilanma` (kalem başına) `{kalem_id, ad, birim, miktar, atanan, acik, teklif_edilen, paylar:[{davet_id, ad, atanan, sira}]}` (`sira` = davetin projedeki sırası, renk için).
- `DavetPanel` `{id, firma_anahtar, firma_ad, durum, cevap_son, cevap_tarih, ret_sebep, notu, cevap_giren, hesap_var, sira, kalemler:[{kalem_id, adet, birim_fiyat, teslim, atanan}]}`.

### Panel uçları (panel_auth; [A] = admin_auth)

| Uç | İstek (FormData) | Yanıt |
|---|---|---|
| GET `/api/panel/sp-ozet` | – | `{yeni, aktif, okunmamis_mesaj, okunmamis_bildirim}` |
| GET `/api/panel/projeler?durum=&q=` | durum: bir durum, `aktif`, `kapali` (reddedildi+musteri_reddetti+iptal) ya da `hepsi`; taslak hiç listelenmez | `{projeler:[ProjeSatir], sayac:{<durum>:n, aktif, kapali, hepsi}}` |
| GET `/api/panel/proje/{id}` | – | `ProjePanel` |
| POST `/api/panel/proje/{id}/incele` | – | `{ai: AiDurum}`; çalışıyorsa 409 |
| POST `/api/panel/proje/{id}/kalemler` | `kalemler` JSON `[{id?, ad, miktar, birim, malzeme, aciklama}]` (id'li güncellenir, id'siz eklenir, eksik id silinir; adet>0 cevabı olan kalem silinemez 409) | `{kalemler:[Kalem]}` |
| GET `/api/panel/proje/{id}/oneriler?yenile=0` | yenile=1 yeniden hesaplar | `{oneriler:[Oneri], kaynak}` |
| POST `/api/panel/proje/{id}/davet` | `firmalar` JSON `["anahtar",…]`, `cevap_son`, `notu` | `{davetler:[DavetPanel], eklenen}` (geri alınmış davet yeniden `bekliyor` olur) |
| POST `/api/panel/davet/{id}/geri` | – | `{davet}` |
| POST `/api/panel/davet/{id}/cevap` | portal cevabıyla aynı alanlar (firma adına; `cevap_giren = "panel:<ad>"`) | `{davet}` |
| POST `/api/panel/proje/{id}/atama` | `atamalar` JSON `[{davet_id, kalem_id, atanan}]` ya da `oneri=1` | `{karsilanma, davetler, teklif}` |
| POST `/api/panel/proje/{id}/teklif` | `tutar`, `teslim` (boşsa hesaplanan), `notu` | `ProjePanel`; tam değilse 409, durum uygun değilse 409 (ikinci tıklama dahil) |
| POST `/api/panel/proje/{id}/durum` | `islem` (reddet/iptal/tamamla/yeniden), `notu` | `ProjePanel` |
| GET `/api/panel/proje/{id}/mesajlar?kanal=` | okundu işaretler | `{kanal, ad, mesajlar:[Mesaj]}` |
| POST `/api/panel/proje/{id}/mesaj` | `kanal`, `metin` | `{mesaj}` |
| GET `/api/panel/sp-dosya/{id}` | – | dosya |
| POST `/api/panel/sp-dosya/{id}/firmaya` | `acik` 0/1 | `{dosya}` |
| GET `/api/panel/firma-hesaplar` | – | `{hesaplar:[{firma_anahtar, firma_ad, kullanici_adi, aktif, son_giris, sifre_degismeli}]}` |
| [A] GET `/api/panel/firma-hesap?anahtar=` | – | `{hesap|null, firma_ad, oneri_kullanici, profil|null, portal_url}` |
| [A] POST `/api/panel/firma-hesap` | `anahtar`, `kullanici_adi`, `sifre` | `{hesap}`; firmanın hesabı ya da kullanıcı adı varsa 409; anahtar index'te yoksa 404 |
| [A] POST `/api/panel/firma-hesap/sifirla` | `anahtar`, `sifre` | `{hesap}` (sifre_degismeli=1, oturumları sil) |
| [A] POST `/api/panel/firma-hesap/durum` | `anahtar`, `aktif` 0/1 | `{hesap}` (kapatınca oturumları sil) |
| [A] GET/POST `/api/panel/sp-ayar` | POST: `eposta_acik`, `adres`, `ad`, `sifre` (boşsa korunur), `sifre_sil`, `ostim_eposta`, `wa_acik`, `portal_url` | `{eposta:{acik, adres, ad, sifre_var, ostim_eposta, gunluk_sinir, bugun, bekleyen}, whatsapp:{acik, bagli, hitap}, portal_url}` |
| [A] POST `/api/panel/sp-ayar/dene` | `alici` (boşsa adres) | `{ok, hata}` |
| GET `/api/panel/sp-bildirimler?sonra=0` | – | `{bildirimler, okunmamis, son_id}` |
| POST `/api/panel/sp-bildirimler/okundu` | `son_id` | `{okunmamis}` |
| GET `/api/panel/sp-akis` | – | SSE (alıcı `ostim`) |

`ProjeSatir`: `{id, kod, baslik, durum, sahip:{tur, ad, unvan}, kalem_ozet, kalem_sayisi, karsilanma (0..1, Σmin(atanan,miktar)/Σmiktar), davet_sayisi, kabul_sayisi, en_yakin:{tarih, tur:"cevap"|"bitis"}|null, okunmamis, ai_durum, olusturma, guncelleme}`.
`ProjePanel`: `{id, kod, baslik, aciklama, durum, butce, para_birimi, baslangic, bitis, olusturma, guncelleme, gonderim, red_not, sahip:{tur, id, ad, unvan, eposta, telefon, adres, vergi_no}, dosyalar:[Dosya], kalemler:[Kalem], ai:AiDurum, davetler:[DavetPanel], karsilanma:[Karsilanma], teklif:{maliyet, tutar, teslim, teslim_hesap, notu, tarih, firma_sayisi, karar, karar_tarih, karar_not, tam, karsilanabilir}, gecmis:[teklif_gecmis satırları], kanallar:[{kanal, ad, okunmamis, son:{metin, olusturma, gonderen_tur}|null}], izin:{incele, kalem, davet, atama, teklif, reddet, iptal, tamamla, yeniden}}`.

### Portal uçları (portal oturumu; aksi belirtilmedikçe `portal_tam`)

| Uç | İstek | Yanıt |
|---|---|---|
| POST `/api/portal/kayit` | unvan, vergi_no, ad, soyad, eposta, telefon, adres, sifre, kvkk=1 | `{ben:Kim}` (oturum açar; `kvkk_surum = V.KVKK_SURUM`); e-posta varsa 409 |
| POST `/api/portal/giris` | tur (musteri/firma), kimlik (e-posta ya da kullanıcı adı), sifre | `{ben:Kim}`; kapalı hesap 403 |
| POST `/api/portal/cikis` | – | `{ok}` |
| GET `/api/portal/ben` (`portal_kim`) | – | `Kim` |
| POST `/api/portal/sifre` (`portal_kim`) | eski, yeni | `{ben:Kim}` (sifre_degismeli=0; diğer oturumlar silinir) |
| GET `/api/portal/ozet` | – | `{davet_bekleyen, talep_aktif, okunmamis_mesaj, okunmamis_bildirim}` |
| GET `/api/portal/talepler` | – | `{talepler:[{id, kod, baslik, durum, olusturma, guncelleme, kalem_ozet, teklif:{tutar, para_birimi, teslim}|null, okunmamis}]}` |
| POST `/api/portal/talep` | baslik, aciklama, kalemler JSON, butce, para_birimi, baslangic, bitis | `{talep:TalepDetay}` (durum taslak) |
| POST `/api/portal/talep/{id}/guncelle` | aynı alanlar (yalnız taslak) | `{talep}` |
| GET `/api/portal/talep/{id}` | – | `TalepDetay` |
| POST `/api/portal/talep/{id}/dosya` | multipart `dosya` (taslak/yeni/incelemede) | `{dosya}` |
| POST `/api/portal/talep/{id}/dosya/{dosya_id}/sil` | (taslak/yeni) | `{ok}` |
| POST `/api/portal/talep/{id}/gonder` | – | `{talep}` |
| POST `/api/portal/talep/{id}/iptal` | notu | `{talep}` |
| POST `/api/portal/talep/{id}/karar` | karar onay/ret, notu | `{talep}` |
| GET `/api/portal/davetler` (`portal_firma`) | – | `{davetler:[{id, durum, cevap_son, cevap_tarih, olusturma, kalem_ozet, istenen:{baslangic, bitis}, proje:{id, kod, baslik, asama}, atanan_toplam, kilitli, okunmamis}]}` |
| GET `/api/portal/davet/{id}` | – | `DavetDetay` |
| POST `/api/portal/davet/{id}/cevap` | karar var/yok; var: `kalemler` JSON `[{kalem_id, adet, birim_fiyat, teslim}]`; yok: `sebep`; `notu` | `DavetDetay` |
| GET `/api/portal/mesajlar?proje_id=` | okundu işaretler | `{kanal, mesajlar:[Mesaj]}` |
| POST `/api/portal/mesaj` | proje_id, metin | `{mesaj}` |
| GET `/api/portal/kutular` | – | `{kutular:[{proje_id, kod, baslik, rol:"talep"|"davet", link, okunmamis, son}]}` |
| GET/POST `/api/portal/profil` | firma: urunler, malzemeler, kapasite (≤2000), sorumlu_ad, sorumlu_telefon, sorumlu_eposta; müşteri: unvan, vergi_no, ad, soyad, telefon, adres | firma `{tur, firma_ad, kullanici_adi, urunler, malzemeler, kapasite, sorumlu_ad, sorumlu_telefon, sorumlu_eposta, guncelleme, bizdeki:{yetenekler, sertifikalar, web, telefon, eposta, adres}}`; müşteri `{tur, unvan, vergi_no, ad, soyad, eposta, telefon, adres}` |
| GET `/api/portal/bildirimler?sonra=` · POST `/api/portal/bildirimler/okundu` | son_id | Görev 2 biçimi |
| GET `/api/portal/akis` | – | SSE (alıcı `kim.alici`) |
| GET `/api/portal/dosya/{id}` | – | dosya (sahip; ya da geri alınmamış davetli firma ve `firmaya_acik`) |

`TalepDetay`: `{id, kod, baslik, aciklama, durum, butce, para_birimi, baslangic, bitis, olusturma, guncelleme, kalemler:[Kalem], dosyalar:[Dosya], adimlar:[Adim], teklif:{tutar, para_birimi, teslim, notu, tarih, firma_sayisi, karar, karar_tarih}|null (yalnız teklif_musteride/uretimde/tamamlandi/musteri_reddetti), red_not, izin:{duzenle, dosya, gonder, iptal, karar}, okunmamis}`.
`DavetDetay`: `{id, durum, cevap_son, cevap_tarih, ret_sebep, notu (OSTİM'in notu), kilitli, proje:{id, kod, baslik, aciklama, baslangic, bitis, ozet (AI özeti ya da ""), asama, dosyalar:[Dosya]}, kalemler:[{kalem_id, ad, miktar, birim, malzeme, aciklama, adet, birim_fiyat, teslim, atanan}], pay:{toplam_adet, tutar}|null (yalnız uretimde/tamamlandi ve atanan>0), okunmamis}`. `asama` (firmaya görünen): `cevap_bekleniyor` | `degerlendiriliyor` | `teklif_gitti` | `onaylandi` | `tamamlandi` | `kapandi`. Bütçe, müşteri, diğer firmalar, teklif tutarı yok.

## Görev 5: `web/sp-ortak.js` (`window.SPO`, IIFE) ve `web/sp.css`

Panel ve portal ikisi de yükler; panel.js'e bağımlı değil. `sp.css` `panel.css` değişkenlerini kullanır (`--kirmizi`, `--murekkep`, `--plaka`, `--plaka-2`, `--cizgi`, `--sis`, `--amber(-c,-z)`, `--yesil(-z)`, `--mavi(-z)`, `--golge`, `--pah`, `--pah-k`, `--hiz`, `--yay`, `--cik`, `--f`), koyu temada (`:root[data-tema=koyu]`) çalışır, sınıflar `sp-` önekli, `prefers-reduced-motion`'a uyar.

API (adlar ve dönüşler sözleşmedir):
- `SPO.IK` (yeni ikon yolları, 24×24 çizgi; panel IK'daki adlarla çakışmaz: genel, radar, uyari, firma, kume, ag, kirik, haber, veri, is, ai, kullanici, hesap, sohbet, ara, dis, yenile, oynat, dur, kapat, telefon, eposta, web, konum, sertifika, zincir, tema, cikis, arti, ok, kopru, belge, kalkan, grafik, wa, tik, harita, pdf, ucak, kule, kazici, kalp, simsek, lastik). En az: proje, zil, ses, sessiz, gonder, ek, saat, para, kilit, anahtar, kopyala, cop, duzenle, takvim, paket, anlasma, parilti, yukle, indir, goz, bina, fabrika, liste, gecmis, bayrak. `SPO.ik(ad, sinif="")` → `<svg class="i {sinif}" viewBox="0 0 24 24" aria-hidden="true">…</svg>` (SPO.IK yoksa `window.IK`).
- Biçim: `esc(s)`, `sayi(n)` "35.000", `para(n, birim="TRY")` "₺1.250.000", `tarih(iso)` "11 Ara 2026", `zaman(ts)` "5 dk önce", `kalan(iso)` → `{gun, metin, seviye}` (son gün sonu İstanbul; seviye `normal` >3 gün, `yakin` 1–3 gün, `acil` bugün, `gecti`; metin "3 gün kaldı" / "Bugün son gün" / "2 gün geçti"), `tarihCip(iso, etiket="")` → renk + ikon + metin çipi (iso boşsa "").
- Durum: `DURUM` (`{<proje durum>: {ad, ton}}`, ton mavi/amber/yesil/kirmizi/gri/koyu), `durumCip(d)`, `DAVET` + `davetCip(d)`; `adimlar(liste)` → yatay adım göstergesi (mobilde dikey; "simdi" adımında nabız, tamamlananlarda tik; `iptal` kırmızı çarpı).
- **Karşılanma çubuğu (akılda kalan öğe):** `cubuk(v, {mini=false})`, `v = {miktar, birim, atanan, teklif_edilen?, paylar:[{ad, atanan, sira}]}`. Paylar sırayla renkli dilimler (palet: OSTİM kırmızısı, mürekkep, çelik mavisi, amber, yeşil, arduvaz; `sira`'ya göre döner), açık kısım çapraz uyarı şeridi tarama, üstünde "35.000 adet hedef · 30.000 karşılandı · 5.000 açık" (sabit genişlikli rakamlar), altında renk anahtarı (ad + adet). `teklif_edilen` varsa ince işaret çizgisi. `role="img"` + tam cümle `aria-label`. Mini sürüm satır içinde tek ince çubuk + yüzde. `canlandir(kap)`: içindeki çubukları ilk görünüşte soldan sırayla doldurur (transform ile, dilim başına ~90 ms gecikme) ve `[data-sp-say]` sayıları artarak yazar; değer değişince yumuşak geçiş; azaltılmış harekette anında.
- **Ses:** `ses.kur()` (ilk kullanıcı etkileşiminde AudioContext açar; otomatik bağlanır), `ses.cal(tur)` — `bildirim`: iki tonlu çan (≈880→1320 Hz, sinüs, 10 ms atak, ≈0,3 sn üstel sönüm, ikinci nota +120 ms), `basari`: kısa yükselen üçlü, `uyari`: inen iki ton; ses ≈0,15; `ses.acik()`, `ses.degistir()`, `ses.dugme()` (aria-pressed; tıklamayı SPO dinler; tercih `localStorage['ostim-sp-ses']`). Ses dosyası kopyalanmaz, hep sentez.
- **Masaüstü bildirimi:** `masaustu.destek()`, `izin()`, `iste()` (yalnız düğmeyle), `goster(baslik, govde, link)` (yalnız `document.hidden` iken; tıklayınca pencereye odak + link), `dugme()`.
- **Canlı akış:** `akis(url, {olay(tur, veri, id), yeniden(), yokla: async (sonId) => [Bildirim], son})` → `{kapat(), son()}`. EventSource (`?son=`); 30 sn içinde 3 hata olursa 20 sn aralıklı `yokla`'ya geçer, 2 dk sonra yeniden EventSource dener. Yeniden bağlanınca `yeniden()` çağrılır. Aynı bildirim id'si iki kez işlenmez.
- `bildirimGeldi(b, {git})`: 1,5 sn içindeki bildirimler tek ses; `tost` gösterir; sekme gizliyse masaüstü bildirimi; `git(link)` tost eylemine bağlanır.
- `tost({baslik, metin="", tur="bilgi"|"basari"|"uyari"|"hata", link="", eylem="Aç", git, sure=4000})`: sağ üstte `#sp-tostlar` (yoksa oluşturur, `role=status`, `aria-live=polite`), en çok 3, üzerine gelince süre durur, kalan süre çizgisi.
- `sohbet(kap, {yukle: async () => [Mesaj], gonder: async (metin) => Mesaj, bos, yerTutucu})` → `{yenile(), ekle(m), kapat()}`: balonlar (benim sağda), gün ayraçları, yeni mesaj aşağıdan kayarak, otomatik kaydırma (kullanıcı yukarıdaysa "Yeni mesaj" düğmesi), textarea (Enter gönderir, Shift+Enter satır), gönderirken düğme durumu, hata satır içinde.
- `yukleyici(kap, {dosyalar, yukle: (file, ilerleme) => Promise<Dosya>, sil: (dosya) => Promise, salt=false, sinir={adet:10, boyut:15*1024*1024}})` → `{dosyalar()}`: sürükle bırak + tıkla seç (klavyeyle erişilir), istemci tarafı tür/boyut/adet denetimi ve açık hata, resim önizleme (object URL), PDF simgesi, ilerleme çubuğu, kaldır.
- `yuklePost(url, formData, ilerleme) -> Promise<json>` (XHR; hata `detail` metniyle reddeder).
- `onay({baslik, metin, evet="Onayla", hayir="Vazgeç", tehlike=false, alan=null})` → `Promise<false|true|string>`; kendi `<dialog class="sp-onay">`'ı; `alan = {etiket, zorunlu, yerTutucu}` verilirse girilen metni döndürür.
- `bos(baslik, alt="", ikon="proje")`, `iskelet(n=4)`.

## Görev 6: Panel (`web/panel-siparis.js` IIFE `window.SP`; panel.js bağlantıları; panel.html)

panel.js'teki küresel yardımcıları çağrı anında kullan: `api`, `post`, `esc`, `ik`, `tost`, `modalAc`, `modal`, `fmt`, `isk`, `bosDurum`, `hashYaz`, `BEN`, `AZ_HAREKET`, `$`, `$$`, `ZIL`. Yükleme anında bunlara dokunma (panel.js henüz çalışmadı). Kendi üst düzey `const/let` yok; her şey IIFE içinde.

panel.html: `<link rel="stylesheet" href="/static/sp.css?v=15">` panel.css'ten sonra; `<script src="/static/sp-ortak.js?v=15" defer>` ve `<script src="/static/panel-siparis.js?v=15" defer>` panel.js'ten **önce**; panel.css ve panel.js `?v=15`.

panel.js bağlantıları (başka satıra dokunma):
1. `const IK = {...};` bitişinden sonra: `if (window.SPO) Object.assign(IK, SPO.IK);`
2. MENU'de `{ v: "radar", ... }` satırından sonra: `{ g: "Sipariş" }, { v: "projeler", ad: "Projeler", i: "proje", say: "projeler", kirmizi: true, acik: "Müşteri talepleri, konsorsiyumlar ve teklifler" },`
3. `// ---------------- açılış` satırından önce: `if (window.SP) { GORUNUM.projeler = (sec, p) => SP.projeler(sec, p); const eskiZilYukle = zilYukle, eskiZilCiz = zilCiz; zilYukle = async () => { await eskiZilYukle(); SP.zilSayiYaz(); }; zilCiz = () => { eskiZilCiz(); SP.zilBolumEkle($("#zil-menu")); }; }`
4. `cekmeceCiz` içindeki `.c-eylem`'e (Profili şimdi oku düğmesinden sonra): `${BEN?.admin && window.SP ? `<button class="dug cam" id="c-hesap">${ik("anahtar")} Panel hesabı</button>` : ""}`; `$("#c-yenile").onclick = …;` satırından sonra: `const ch = $("#c-hesap"); if (ch) { ch.onclick = () => SP.firmaHesap(f); SP.firmaHesapDugme(ch, f); }`
5. `baslat` içinde `await yonlendir();` satırından sonra: `if (window.SP) SP.baslat();`

`SP` API: `projeler(sec, p) -> Promise<temizleyici>`, `baslat()` (sp-ozet → `#say-projeler` rozeti = yeni proje sayısı; `SPO.akis('/api/panel/sp-akis', …)`; bildirim → `SPO.bildirimGeldi(b, {git: l => location.hash = l})`, zil sayısı, açık görünüm yenileme), `okunmamis()`, `zilSayiYaz()` (`#zil-sayi` = `ZIL.yeni.length` + sipariş okunmamış), `zilBolumEkle(menuEl)` (menünün başına "Sipariş" bölümü: son 5 bildirim, okunmamışlar vurgulu; öğeler `<button class="bildirim" data-git="…">`; açınca okundu işaretle), `firmaHesap(f)`, `firmaHesapDugme(btn, f)` (hesap varsa "Panel hesabı açık", yoksa "Panel kullanıcısı aç").

Ekranlar (tasarım §9, §13):
- **Liste** `#projeler`: başlık + alt yazı; sağda ses düğmesi, masaüstü bildirimi düğmesi, [admin] "Ayarlar". Durum çipleri sayılarıyla (Aktif, Yeni, İncelemede, Firmalara soruldu, Teklif müşteride, Üretimde, Tamamlandı, Kapalı, Hepsi), arama. Satır: kod, başlık + kalem özeti, müşteri (firma ise "Firma" etiketi), durum çipi, mini karşılanma çubuğu, en yakın tarih çipi, okunmamış rozeti, "x önce". Satır `data-git="#projeler?id=…"`. Canlı yeni proje satırı girişle vurgulanır. Boş durum: portal adresini kopyala düğmesi.
- **Detay** `#projeler?id=12&s=<sekme>` (sekme değişimi `hashYaz`, görünüm yeniden kurulmaz): üstte geri, kod, durum çipi, adım göstergesi, başlık, müşteri, tarih çipleri, duruma göre tek birincil eylem (İncele / Konsorsiyum oluştur / Teklifi hazırla / Tamamlandı), ikincil eylemler (Reddet, İptal et, Teklifi yeniden hazırla) `izin`e göre. Sekmeler: Özet · İnceleme · Konsorsiyum · Mesajlar (rozet) · Teklif.
  - Özet: müşteri kartı (unvan, ad soyad, telefon, e-posta, adres, vergi no), açıklama, dosyalar (resim önizleme modalda, PDF yeni sekmede, "Firmalar görebilir" anahtarı), kalemler, bütçe ("Firmalara gösterilmez" notuyla), tarihler, teklif geçmişi.
  - İnceleme: "İncele" → 3 adımlı ilerleme (Dosyalar okunuyor → Yapay zekâ inceliyor → Firmalar eşleştiriliyor; `ai.adim`'dan; SSE yoksa çalışırken 3 sn'de bir yokla). Sonuç: özet, tür, yetenek çipleri, arama terimleri, sertifikalar, belirsizlikler (amber), müşteriye sorular ("Mesaja ekle" müşteri kanalına taslak koyar), model ve zaman. Düzenlenebilir kalemler tablosu (satır ekle/sil, Kaydet). AI kalemleri farklıysa "AI kalemlerini uygula". Hata durumunda açıklama + "Tekrar dene" + "Kural taramasıyla öner".
  - Konsorsiyum: davet yoksa boş durum + "Konsorsiyum oluştur" (öneri penceresi). Varsa kalem başına büyük karşılanma çubuğu; firma kartları (ad, durum çipi, bekliyorsa geri sayım, cevap: kalem başına adet × birim fiyat, teslim; kalem başına pay girişi (en çok adet); "Firma adına cevap gir"; "Daveti geri al"), "Önerilen dağılımı uygula", "Firma ekle", alt satırda maliyet ve karşılanma yüzdesi, tam karşılanınca "Teklifi hazırla". Öneri penceresi (`modalAc`): onay kutulu liste, puan çubuğu, nedenler, risk uyarısı, "Panel hesabı var" rozeti ya da "Hesap aç" kısayolu (`SP.firmaHesap`), cevap son tarihi (varsayılan +3 gün), not, "Daveti gönder (n firma)".
  - Mesajlar: solda kanallar (Müşteri, her firma) okunmamış rozetleriyle; sağda `SPO.sohbet`; `k` parametresiyle doğrudan kanal.
  - Teklif: maliyet dökümü (firma, kalem, pay, birim fiyat, tutar), müşteri fiyatı (varsayılan maliyet; fark tutar ve % canlı), teslim (varsayılan hesaplanan), not; "Müşteriye gönder" (`SPO.onay`). Gönderildiyse salt okunur teklif kartı, durum, "Teklifi yeniden hazırla". Geçmiş.
- **Firma hesabı penceresi** (`SP.firmaHesap(f)`, admin): hesap yoksa kullanıcı adı (öneri dolu) + şifre (12 karakter `crypto.getRandomValues` ile üretilir, göster/gizle, "Yeni öner") + "Hesabı aç" → başarı görünümü: kopyalanabilir blok ("Portal: <portal_url>/portal · Kullanıcı adı · İlk şifre · İlk girişte şifreyi değiştirmeniz istenecek."). Hesap varsa: durum, son giriş, "Şifre sıfırla" (yeni şifre üretip gösterir), "Hesabı kapat/aç".
- **Ayarlar penceresi** (admin): e-posta (açık anahtarı, Gmail adresi, gönderen adı, uygulama şifresi alanı (`sifre_var` ise yer tutucu "Kayıtlı"), "Şifreyi sil", OSTİM bildirim adresi, bugün gönderilen / günlük sınır, "Deneme e-postası gönder"), WhatsApp (anahtar, bağlı mı, hitap), portal adresi.
- Canlı: açık liste bildirimde (debounce 800 ms) yenilenir; açık detay aynı proje için yenilenir; düzenlenen form varsa üzerine yazılmaz, "Yeni değişiklikler var · Yenile" hapı çıkar.

## Görev 7: Portal (`web/portal.html`, `web/portal.js`, `web/portal.css`)

- portal.html: panel.html'deki tema ön yükleme betiği (aynı `ostim-tema` anahtarı), Mona Sans ön yükleme, `panel.css?v=15`, `sp.css?v=15`, `portal.css?v=1`; `sp-ortak.js` sonra `portal.js` (defer). KVKK aydınlatma metni `<template id="kvkk-metin">` içinde (sürüm 2026-12-11; kısa, sade: hangi veriler, amaç, saklama, haklar, iletişim OSTİM). panel.js eklenmez; yardımcılar portal.js içinde (IIFE).
- `api()` 401'de giriş ekranına döner (yönlendirme yok); 403 `sifre_degis` → zorunlu şifre değiştirme ekranı.
- Hash yönlendirme: `#giris`, `#kayit`, `#talepler`, `#talep/yeni`, `#talep/<id>`, `#talep/<id>/mesajlar`, `#davetler`, `#davet/<id>`, `#projelerim`, `#mesajlar`, `#profil`. Girişten sonra bekleyen hash'e gidilir (e-posta bağlantıları).
- Giriş öncesi: iki bölmeli ekran; solda marka bölmesi ("OSTİM'e söyle, OSTİM üretsin." ve tek talep → birçok firma → tek teklif fikrini anlatan, kendiliğinden dolan örnek karşılanma çubuğu), sağda kart: "Müşteri" / "Firma" sekmeleri. Müşteri: giriş (e-posta, şifre) ve "Hesap aç" kayıt formu (unvan, vergi no isteğe bağlı, ad, soyad, e-posta, telefon, adres, şifre göster/gizle, KVKK onayı + metni açan bağlantı). Firma: kullanıcı adı, şifre; "Hesabınızı OSTİM açar." notu. Hatalar alanın altında, `autocomplete` doğru, giriş alanları mobilde ≥16 px.
- Zorunlu şifre değiştirme (firma ilk giriş): eski (ilk şifre), yeni, yeni tekrar.
- Kabuk: üst çubuk (marka, zil + bildirim merkezi açılır listesi, ses ve masaüstü düğmeleri, kişi menüsü: Profil, tema, Çıkış), rol menüsü (masaüstünde yan, mobilde üstte yatay kaydırmalı ya da açılır). Müşteri menüsü: Taleplerim, Yeni talep, Mesajlar, Profil. Firma menüsü: Gelen projeler, Projelerim, Taleplerim, Mesajlar, Profil. Canlı akış `SPO.akis('/api/portal/akis')`, bildirimde `SPO.bildirimGeldi` + açık ekran yenileme + zil rozeti (`aria-live` tam cümle).
- **Taleplerim:** kartlar (kod, başlık, durum çipi, mini adım göstergesi, kalem özeti, teklif tutarı, okunmamış rozeti); boş durum "İlk talebini aç".
- **Yeni talep sihirbazı** (3 adım, adım göstergesi, geri/ileri, alan içi doğrulama): 1 İhtiyaç (başlık, açıklama); 2 Kalemler ve tarihler (kalem satırları: ad, miktar, birim seçimi adet/kg/m/m²/lt/takım/set/saat/diğer, malzeme, açıklama; ekle/sil; "Kalemleri bilmiyorum, OSTİM açıklamadan çıkarsın" seçeneği; bütçe isteğe bağlı + para birimi; başlangıç, bitiş); 3 Dosyalar ve gönder (adıma girerken taslak oluşturulur ya da `guncelle`; `SPO.yukleyici`; özet; "Talebi gönder") → başarı animasyonu (tik + "Talebiniz OSTİM'e ulaştı" + kod) → detay.
- **Talep detayı:** başlık, kod, durum; büyük zaman çizelgesi (`SPO.adimlar`); teklif varsa öne çıkan teklif kartı (tutar artarak, teslim, "N OSTİM firması birlikte üretecek", not, "Onayla" / "Reddet" `SPO.onay` ile, ret sebebi istenir); kalemler, dosyalar (izin varsa ekle/sil), tarihler, bütçe; mesajlar (`SPO.sohbet`); taslaksa "Gönder"; izin varsa "Talebi iptal et"; red notu.
- **Gelen projeler (firma):** süzgeç sekmeleri (Cevap bekleyen, Cevaplananlar, Hepsi); kartlar: başlık, kalem özeti, istenen tarih aralığı, cevap son tarihi geri sayım çipi, durum/aşama çipi, okunmamış rozeti.
- **Davet detayı:** proje başlığı, açıklama, AI özeti, dosyalar, istenen aralık, kalemler; iki büyük seçim kartı "Varım" / "Yokum". Varım: kalem başına adet (en çok istenen), birim fiyat, teslim tarihi; satır tutarı ve genel toplam canlı (artarak); "Cevabı gönder" (yükleniyor/başarı/hata durumları). Yokum: sebep + hızlı çipler ("Kapasite dolu", "Bu işi yapmıyoruz", "Süre yetmiyor", "Malzeme yok"). Kilitliyse salt okunur cevap + "Teklif müşteriye gitti; cevabınız kilitlendi." Onaylandıysa "Onaylandı. Payınız: …" kartı ve firmanın payını gösteren tek dilimli çubuk. Mesajlar (OSTİM ile).
- **Projelerim (firma):** atananı olan ya da kabul ettiği davetler, aşamalarıyla.
- **Mesajlar:** `kutular` listesi → seçilen sohbet (`SPO.sohbet`).
- **Profil:** firma: ürün ve hizmetler, elindeki malzemeler, kapasite (ör. "Aylık 50.000 adet conta, 2 vardiya"), sorumlu kişi ad/telefon/e-posta, "Bizdeki bilgiler" salt okunur kartı; müşteri: unvan, vergi no, ad, soyad, telefon, adres (e-posta salt okunur). İkisinde de şifre değiştirme.
- 375 px'te yatay taşma yok; klavyeyle tam kullanım; görünür odak; azaltılmış harekete uy; koyu tema.

## İnceleme odağı (test yok; kodu okuyan gözden geçirme bunlara bakar)

1. Yetkisiz erişim: id tahminiyle başka müşterinin talebi, başka firmanın daveti, dosya ve mesaj kanalı; firma görünümünde bütçe/müşteri bilgisinin, müşteri görünümünde firma adlarının bildirim, SSE ve e-posta dahil hiçbir yoldan sızmaması.
2. Canlı akış: akışın 25 sn'de kapanması (yeniden başlatmayı tutmaması), kopmada kaçırılan bildirimlerin tamamlanması, çok sekmede ses yağmuru olmaması, yoklamaya geçiş.
3. AI çıktısı bozuk/eksik ya da iki model de kapalı: iş `calisiyor`'da asılı kalmaz, kural tabanlı öneri yine gelir; uygulama yeniden başlarsa eski `calisiyor` 10 dk sonra serbest kalır.
4. Pay ve teklif yarışları: firma adetini düşürünce pay kırpılır; teklif ikinci kez gönderilemez; kilitli durumda cevap/pay değişmez.
5. Dosya: HEIC, sıfır bayt, 15 MB üstü, uzantısı yanlış PDF, Türkçe ve yol içeren adlar; nosniff ve doğru Content-Disposition; veri klasörü dışına yazılamaz.
