# Üretim takibi, yedek firma, kapasite: sözleşme (2026-12-12)

Sipariş portalına üç özellik ekleniyor. Mevcut akış (talep → inceleme → firmalara sor → teklif → onay) aynen durur.
Eski kayıtlara dokunulmaz; yalnız yeni tablolar eklenir. Test yazılmaz, sunucu açılmaz; yalnız statik denetim.

1. **Üretim takibi:** Onaydan sonra her firma kendi payını günceller. Müşteri kargo takibi gibi tek ekranda görür. Geciken pay OSTİM'de kırmızıya düşer.
2. **Yedek firma:** Firma yetiştiremezse OSTİM açık adedi görür, uygun firmalara acil çağrı atar, "Yaparım" diyene payı devreder.
3. **Kapasite:** Firma aylık kapasitesini girer. Doluluk kendiliğinden hesaplanır. Dolunca "Bu ay üretim kapasitenize geldiniz" denir; yeni projeye "Şu tarihten sonra" diye cevap verilebilir.

## 0. Değişmez gizlilik kuralları
- Firma; müşterinin kim olduğunu, bütçeyi, teklif tutarını, öteki firmaları, kendisinden önce kimin yapamadığını ve onun fiyatını **görmez**.
- Müşteri firma adı **görmez** (ekran, bildirim, fotoğraf notu dahil). Üretim fotoğrafı OSTİM "müşteriye aç" diyene kadar müşteriye kapalıdır.
- Müşteriye devir, risk, gecikme sebebi gösterilmez; yalnız ilerleme, sevk ve teslim tarihi gösterilir.

## 1. Kavramlar
**Pay:** `davet_kalem.atanan > 0` olan satır; anahtarı `"<davet_id>:<kalem_id>"`.

**Aşama** (saklanmaz, miktarlardan çıkar; ilk uyan):
`teslim` teslim_adet ≥ atanan · `sevk` sevk_adet ≥ atanan · `hazir` biten ≥ atanan · `uretimde` başladı ya da biten > 0 · `bekliyor`.
Kısmi sevk serbest: firma biten kısmı gönderebilir.

**Plan:** `basla` = onay günü, devir günü ve firmanın "şu tarihten sonra" tarihinden en geç olanı. `teslim` = firmanın verdiği tarih. `beklenen` = geçen gün / toplam gün (0..1).

**Durum** (ilk uyan): `teslim` · `sevk` · `yetismiyor` (firma "yetiştiremiyorum" dedi) · `gecikti` (teslim geçti, hepsi sevk edilmedi) · `riskli` (yeni tahmin sözden geç; sürenin %20'si geçti, başlamadı; plandan 15 puan geride; 5 gündür haber yok) · `yolunda`.
Renk ve ad: `SPO.URETIM[durum]`, çip: `SPO.uretimCip(durum)`. Aşama adı: `SPO.UASAMA[asama]`. Her riskli/kırmızı payda `neden` cümlesi gelir, aynen gösterilir.

**Kapasite:** firma satır girer (alan, birim, aylık miktar) ve istersen "şu tarihe kadar doluyum". Onaylı paylar günlere eşit yayılır, aylara toplanır. `oran` ≥ 1 `dolu`, ≥ 0,8 `doluyor`, altı `bos`. Uyarır, engellemez. Teklif aşamasındaki işler sayılmaz, ayrı listelenir.

## 2. Ortak parçalar (hazır; `web/sp-ortak.js`, `web/sp.css`; DEĞİŞTİRME)
- `SPO.ilerleme({atanan, biten, birim, oran, beklenen, durum, asama, anahtar}, {mini})` → html. Dolu plaka = biten, ince çizgi = bugün olması gereken yer, aradaki şerit = gerideki iş. Pay nesnesi doğrudan verilebilir.
- `SPO.serit({bas, bit, satirlar, isaretler})` → html. Zaman şeridi; kırmızı dikey çizgi bugün. Satır: `{anahtar, ad, alt, sag, alt2 (hepsi html), basla, teslim, tahmini, bitti, oran, durum, veri}`; `veri` `<li>`ye eklenecek hazır öznitelik metnidir (boşlukla başlar: `' data-pay="12:34"'`). `isaretler: [{tarih, ad}]` (ör. müşteri teslimi). Mobilde kendiliğinden alt alta dizilir.
- `SPO.ayHucre({ad, oran, durum})` → kapasite ısı hücresi (doluluk alttan yükselir).
- `SPO.URETIM / UASAMA / YEDEK / KAPASITE` sözlükleri, `SPO.uretimCip / yedekCip / kapasiteCip(durum)`, `SPO.gunKisa(iso)` ("14 Oca").
- `SPO.canlandir(kap)` çizimden sonra çağrılır: çubuk, ilerleme, şerit ve sayılar eski değerden yenisine akar (`anahtar` verilirse yeniden çizimde de).
- Eskiler: `ik, esc, sayi, para, tarih, saat, tarihSaat, zaman, kalan, tarihCip, adimlar, cubuk, tost, onay, bos, iskelet, yuklePost, sohbet, yukleyici`.
- Yeni ikonlar: `kamyon, kamera, takas, gosterge, cark, oynat, yarim`.

## 3. Nesneler
**Pay**
```json
{"anahtar":"12:34","davet_id":12,"kalem_id":34,"proje_id":5,"kalem_ad":"Paslanmaz flanş","birim":"adet","malzeme":"AISI 304",
 "atanan":4000,"biten":1500,"kalan":2500,"sevk_adet":0,"teslim_adet":0,"oran":0.375,"beklenen":0.52,
 "asama":"uretimde","durum":"riskli","neden":"Bugün %52 olmalıydı, %38'de. Bu hızla 18 Oca 2027'de biter.",
 "basla":"2026-12-01","teslim":"2027-01-10","tahmini":null,"bitti":null,"kalan_gun":29,"guncelleme":1765500000.0,
 "sorun":null,"takip":"","foto_say":2,"devirden":false}
```
`sorun`: `{"adet":1000,"metin":"Kapasite yetmedi","zaman":1765500000.0}` ya da null. `bitti`: hepsi yola çıktıysa o gün.
Panelde ayrıca: `firma_ad, firma_anahtar, sira (renk sırası), hesap_var, birim_fiyat, yedek` (`yedek`: açık çağrı varsa `{"id":3,"adet":1000,"kalan":400,"bekliyor":1,"var":2,"yok":0}`, yoksa null).

**ProjeU** (yalnız panel)
```json
{"id":5,"kod":"OST-2026-0005","baslik":"Paslanmaz flanş","durum":"uretimde","sahip_ad":"ABC Makina","bitis":"2027-01-15","onay":"2026-12-01",
 "musteri_teslim":"2027-01-12","tahmini_bitis":"2027-01-14","musteri_gec":true,
 "oran":0.42,"uretim_durum":"riskli","neden":"…","paylar":[Pay],
 "say":{"toplam":3,"yetismiyor":0,"gecikti":0,"riskli":1,"yolunda":1,"sevk":1,"teslim":0},
 "hepsi_teslim":false,"yedek_acik":1,"maliyet_fark":3000,"para_birimi":"TRY"}
```
`musteri_gec`: beklenen bitiş müşteriye söylenen tarihten geç; ekranda "Müşteriye yeni tarih bildir" önerilir. `uretim_durum` payların en kötüsü. `maliyet_fark`: devirlerin maliyete etkisi (artı = OSTİM'e pahalı).

**Kayit** `{"id","zaman","tur","davet_id","kalem_id","kalem_ad","metin","kim"}`; panelde ayrıca `firma_ad, sira`. `tur`: `basladi ilerleme hazir sevk teslim tarih sorun sorun_kapandi foto devir_cikti devir_girdi not geri yedek musteri_tarih`. `metin` hazır cümledir ("1.500 adet bitti"), aynen yazılır.

**Foto** `{"id","kucuk","buyuk" (hazır adresler),"notu","zaman","davet_id","kalem_id","kalem_ad","genislik","yukseklik","musteriye_acik":false,"silinebilir":true}`; panelde ayrıca `firma_ad`.

**Yedek** (panel)
```json
{"id":3,"davet_id":12,"kalem_id":34,"kalem_ad":"Paslanmaz flanş","birim":"adet","kaynak_firma":"A Döküm","sira":0,
 "adet":1000,"kalan":400,"teslim":"2027-01-08","sebep":"Kapasite yetmedi","notu":"","durum":"acik","acan":"Orhan Aydın","olusturma":1765500000.0,
 "eski_fiyat":120,"para_birimi":"TRY",
 "firmalar":[{"id":7,"firma_anahtar":"…","firma_ad":"B Makina","durum":"var","adet":600,"verilen":0,"birim_fiyat":125,"teslim":"2027-01-06",
   "notu":"","cevap_giren":"","cevap_tarih":1765500000.0,"fark":3000,"yetisir":true,"hesap_var":true,"kapasite":Rozet}]}
```
`durum`: `acik | kapandi | iptal`. Firma `durum`u: `SPO.YEDEK`. `fark`: eski fiyata göre maliyet farkı.

**Rozet** `{"durum":"dolu","oran":1.04,"ay":"Ara 2026","hat":"CNC işleme","erken":"2027-01-14","metin":"Ara 2026'da %104 dolu, en erken 14 Oca 2027"}`; firma kapasite girmediyse `null` (hiçbir şey gösterme).

**FirmaK** (kapasite)
```json
{"firma_anahtar":"…","firma_ad":"B Makina","hesap_var":true,"dolu_bitis":null,"dolu_not":"","guncelleme":1765500000.0,"giren":"firma",
 "aylar":[{"ay":"2026-12","ad":"Ara 2026","kisa":"Ara"}],
 "hatlar":[{"id":4,"alan":"CNC işleme","birim":"adet","aylik":8000,"durum":"dolu","oran":1.04,"erken":"2027-01-14",
   "aylar":[{"ay":"2026-12","ad":"Ara 2026","oran":1.04,"yuk":8320,"aylik":8000,"bos":0,"durum":"dolu"}]}],
 "isler":[{"davet_id":12,"kalem_id":34,"kod":"OST-2026-0005","baslik":"…","kalem_ad":"…","atanan":4000,"birim":"adet","basla":"…","teslim":"…","oran":0.37,"hat_id":4,"elle":false}],
 "bekleyen":[{"…isler ile aynı alanlar…":0}],
 "ozet":{"durum":"dolu","baslik":"Bu ay üretim kapasitenize geldiniz","metin":"CNC işleme Aralık ayında %104 dolu. Yeni iş için en erken 14 Oca 2027.","erken":"2027-01-14"}}
```
Satır yoksa `hatlar: []` ve `ozet: null`. `hat_id: null` = iş hiçbir satıra bağlı değil, sayılmıyor (firma seçer). Portalda da aynı nesne gelir. Tekil firma yanıtında ayrıca `alanlar` (önerilen alan adları) ve `birimler` listesi vardır.

## 4. Panel uçları (hata `{"detail":"…"}`; `post()` form gönderir)
| Uç | Girdi | Döner |
|---|---|---|
| `GET /api/panel/uretim` | | `{"projeler":[ProjeU],"ozet":{"proje","geciken","riskli","yolunda","biten","yedek_acik","firma"}}`; `uretimde` olanlar ve son 60 günde tamamlananlar; en kötü önce |
| `GET /api/panel/proje/{pid}/uretim` | | **UretimDetay** `{"proje":ProjeU,"kayitlar":[Kayit] (yeni önce),"fotolar":[Foto],"yedekler":[Yedek],"musteri":{"ilk_teslim","teslim","notu","zaman"},"yazabilir":true}` |
| `POST /api/panel/uretim/{did}/{kid}` | `islem`, `adet`, `tarih`, `takip`, `notu` | UretimDetay |
| `POST /api/panel/uretim/{did}/{kid}/yetismiyor` | `adet`, `sebep` | UretimDetay (firma telefonda söylerse OSTİM girer) |
| `POST /api/panel/uretim/{did}/{kid}/foto` | dosya `dosya`, `notu` | Foto |
| `GET /api/panel/uretim-foto/{fid}?k=1` | | resim (`k=1` küçük) |
| `POST /api/panel/uretim-foto/{fid}/musteriye` | `acik` 1/0 | Foto |
| `POST /api/panel/uretim-foto/{fid}/sil` | | `{"tamam":true}` |
| `POST /api/panel/proje/{pid}/teslim-tarihi` | `tarih`, `notu` | UretimDetay (müşteriye haber gider) |
| `GET /api/panel/uretim/{did}/{kid}/yedek-adaylar` | | **Adaylar** |
| `POST /api/panel/yedek` | `davet_id`, `kalem_id`, `adet`, `teslim`, `sebep`, `notu`, `firmalar` (JSON anahtar listesi) | UretimDetay |
| `POST /api/panel/yedek/{yid}/firma` | `firmalar` | UretimDetay (açık çağrıya firma ekler) |
| `POST /api/panel/yedek/{yid}/kapat` | | UretimDetay (çağrıyı iptal) |
| `POST /api/panel/yedek-davet/{ydid}/cevap` | `karar` var/yok, `adet`, `birim_fiyat`, `teslim`, `notu` | UretimDetay (firma adına) |
| `POST /api/panel/yedek-davet/{ydid}/sec` | `adet` (boşsa alabileceği kadar) | UretimDetay; pay devredilir |
| `POST /api/panel/davet/{did}/sonra-kabul` | | mevcut proje detayı (`GET /api/panel/proje/{pid}` ile aynı) |
| `GET /api/panel/kapasite` | | `{"aylar":[6 ay],"firmalar":[FirmaK; isler/bekleyen yok],"girmeyenler":[{"firma_anahtar","firma_ad","hesap_var"}],"ozet":{"firma","dolu","doluyor","bos"}}` |
| `GET /api/panel/kapasite/firma?anahtar=` | | FirmaK + `alanlar`, `birimler` |
| `POST /api/panel/kapasite/firma` | `anahtar`, `hatlar` (JSON `[{"id"?, "alan","birim","aylik"}]`; listede olmayan satır silinir), `dolu_bitis`, `dolu_not` | FirmaK |
| `POST /api/panel/kapasite/bag` | `davet_id`, `kalem_id`, `kapasite_id` (0 = hiçbiri) | FirmaK |

`islem` değerleri: `basladi`, `ilerleme` (`adet` = toplam biten), `hazir` (hepsi bitti), `sevk` (`adet` = bu sefer yola çıkan; boşsa biten ama gönderilmeyen hepsi; `takip` isteğe bağlı irsaliye/kargo no), `tarih` (`tarih` = yeni tahmini bitiş; boş = sil), `not` (`notu`), `sorun_kapat`. Yalnız panel: `teslim` (`adet` boşsa yoldakilerin hepsi), `geri_al` (son sevk ya da teslim işaretini geri alır), `tarih_kabul` (firmanın sözünden geç verdiği `tahmini` tarihi yeni teslim tarihi yapar). `notu` her işlemde isteğe bağlı.

**Adaylar** `{"davet_id","kalem_id","kalem_ad","birim","kaynak_firma","atanan","biten","acik" (devredilebilir en çok),"onerilen","teslim","eski_fiyat","para_birimi","sebep","projede":[Aday],"oneriler":[Aday]}`
**Aday** `{"firma_anahtar","firma_ad","bos_adet":3000|null,"birim_fiyat":118|null,"teslim":"2027-01-05"|null,"nedenler":["…"],"risk":0,"risk_not":"","hesap_var":true,"eposta_var":true,"kapasite":Rozet|null}`; `projede` = aynı projede fazla adet teklif etmiş firmalar (`bos_adet` boşta kalan teklifleri).

Var olan yanıtlara eklenenler:
- `GET /api/panel/proje/{pid}`: her davette `baslar` (iso/null), `baslar_gec` (proje bitişinden kaç gün sonra bitiriyor; 0 = sığıyor), `kapasite` (Rozet/null). Davet durumu `sonra` olabilir.
- `GET /api/panel/proje/{pid}/oneriler`: her öneride `kapasite` (Rozet/null).
- `GET /api/panel/sp-ozet`: `uretim_kirmizi` (kırmızı pay sayısı).
- `POST /api/panel/davet/{did}/cevap`: `karar=sonra` ve `baslar` (firma adına).

## 5. Portal uçları
| Uç | Girdi | Döner |
|---|---|---|
| `GET /api/portal/uretimim` | | `{"projeler":[{"davet_id","proje":{"id","kod","baslik","durum"},"durum","paylar":[Pay]}],"ozet":{"pay","kirmizi","riskli"},"kapasite":ozet|null}`; açık işler önce |
| `GET /api/portal/uretim/{did}` | | **FirmaUretim** `{"davet_id","proje":{…},"paylar":[Pay],"kayitlar":[Kayit],"fotolar":[Foto],"yazabilir":true}` |
| `POST /api/portal/uretim/{did}/{kid}` | `islem`, `adet`, `tarih`, `takip`, `notu` | FirmaUretim |
| `POST /api/portal/uretim/{did}/{kid}/yetismiyor` | `adet`, `sebep` | FirmaUretim |
| `POST /api/portal/uretim/{did}/{kid}/foto` | dosya `dosya`, `notu` | Foto |
| `GET /api/portal/uretim-foto/{fid}?k=1` | | resim (firma kendi payı; müşteri yalnız açılmış olanlar) |
| `POST /api/portal/uretim-foto/{fid}/sil` | | `{"tamam":true}` |
| `GET /api/portal/yedekler` | | `{"yedekler":[YedekF]}` (cevap bekleyen önce) |
| `GET /api/portal/yedek/{ydid}` | | YedekF |
| `POST /api/portal/yedek/{ydid}/cevap` | `karar` var/yok, `adet`, `birim_fiyat`, `teslim`, `notu` | YedekF |
| `GET /api/portal/kapasite` | | FirmaK + `alanlar`, `birimler` |
| `POST /api/portal/kapasite` | `hatlar`, `dolu_bitis`, `dolu_not` | FirmaK |
| `POST /api/portal/kapasite/bag` | `davet_id`, `kalem_id`, `kapasite_id` | FirmaK |

**YedekF** `{"id","durum":"bekliyor|var|yok|secildi|secilmedi","acik":true,"proje":{"kod","baslik"},"kalem_ad","malzeme","aciklama","birim","adet" (istenen; kalan),"teslim","notu" (OSTİM'in notu),"olusturma","cevap":{"adet","birim_fiyat","teslim","notu"}|null,"verilen":0,"para_birimi","dosyalar":[mevcut dosya nesnesi],"kapasite":Uyum|null,"davet_id":null}`; `secildi` olunca `davet_id` gelir, `#uretimim/<davet_id>` açılır.

**Uyum** (bu iş firmanın kapasitesine sığıyor mu)
`{"durum":"dolu","baslik":"Bu ay üretim kapasitenize geldiniz","metin":"CNC işleme Aralık ayında %104 dolu. Bu işin tamamı için en erken 14 Oca 2027'de başlayıp 2 Şub 2027'de bitirebilirsiniz.","erken_basla":"2027-01-14","erken_bit":"2027-02-02","kalemler":[{"kalem_id":34,"hat":"CNC işleme","durum":"dolu","oran":1.04,"erken_basla":"2027-01-14","erken_bit":"2027-02-02","sigar":false}]}`. Kapasite girilmemişse `null`.

Var olan yanıtlara eklenenler:
- `GET /api/portal/davet/{did}`: `baslar`, `kapasite` (Uyum/null), `kapasite_girildi` (bool). Davet durumu `sonra` olabilir.
- `POST /api/portal/davet/{did}/cevap`: `karar=sonra` + `baslar` (iso, bugün ya da sonrası); `kalemler` "var" ile aynı, her teslim `baslar`dan sonra olmalı.
- `GET /api/portal/davetler`: `sonra` durumu ve `baslar`.
- `GET /api/portal/talep/{id}`: `uretim` (**MusteriUretim**/null). `GET /api/portal/talepler`: `uretim_oran` (0..1/null), `uretim_asama`.
- `GET /api/portal/ozet`: `yedek_bekleyen`, `uretim_kirmizi`.

**MusteriUretim**
```json
{"asama":"uretimde","oran":0.42,"baslik":"Üretim sürüyor","metin":"Siparişinizin %42'si üretildi.",
 "adimlar":[{"anahtar":"onay","ad":"Onaylandı","durum":"tamam","tarih":"2026-12-01"},{"anahtar":"uretimde","ad":"Üretimde","durum":"simdi","tarih":null},{"anahtar":"hazir","ad":"Hazır","durum":"bekliyor","tarih":null},{"anahtar":"yolda","ad":"Yolda","durum":"bekliyor","tarih":null},{"anahtar":"teslim","ad":"Teslim edildi","durum":"bekliyor","tarih":null}],
 "kalemler":[{"kalem_id":34,"ad":"Paslanmaz flanş","birim":"adet","miktar":12000,"biten":5000,"yolda":0,"teslim":0,"oran":0.42,"asama":"uretimde"}],
 "teslim":"2027-01-14","ilk_teslim":"2027-01-12","teslim_not":"Kaplama bir gün uzadı.",
 "fotolar":[Foto],"olaylar":[{"zaman":1765500000.0,"tur":"uretim","metin":"Üretimin yarısı tamamlandı"}],"guncelleme":1765500000.0}
```
`asama`: `onay|uretimde|hazir|yolda|teslim`. `adimlar` doğrudan `SPO.adimlar`a verilir. `ilk_teslim` yalnız tarih değiştiyse dolu. `olaylar` yeni önce; `tur`: `onay uretim hazir yolda teslim tarih foto`.

## 6. Canlı yenileme ve bağlantılar
- Sunucu her yazmadan sonra SSE `yenile` `{"proje_id","neden"}` yollar; neden: `uretim`, `yedek`, `kapasite` (kapasitede `proje_id` null). Açık ekran kendini yeniden okur; yazılmakta olan form silinmez.
- Bildirim bağlantıları. Panel: `#projeler?id=5&s=uretim`. Firma: `#uretimim/<davet_id>`, `#yedek/<ydid>`, `#kapasite`, `#davet/<did>`. Müşteri: `#talep/<pid>/uretim` (takip bölümüne kaydırır).
- Bildirim `tur` değerleri: `yetismiyor gecikti uretim uretim_tarih yola_cikti teslim_edildi yedek yedek_cevap yedek_kapandi devir devir_cikti sonra_kabul teslim_tarihi kapasite`.

## 7. Dosya sahipliği (her dosyanın tek yazarı var)
| Kim | Dosyalar |
|---|---|
| Ana oturum | `api/*`, `web/sp-ortak.js`, `web/sp.css`, `web/panel.html`, `web/portal.html`, bu belge |
| A: panel üretim | `web/panel-uretim.js`, `web/panel-uretim.css` (yeni) |
| B: panel kapasite ve bağlama | `web/panel-kapasite.js`, `web/panel-kapasite.css` (yeni), `web/panel-siparis.js`, `web/panel-siparis.css`, `web/panel.js` |
| C: portal üretim | `web/portal-uretim.js`, `web/portal-uretim.css` (yeni) |
| D: portal kapasite ve bağlama | `web/portal-kapasite.js`, `web/portal-kapasite.css` (yeni), `web/portal.js`, `web/portal.css` |

Yükleme sırası. Panel: sp-ortak → panel-siparis → panel-kapasite → panel-uretim → panel. Portal: sp-ortak → portal-uretim → portal-kapasite → portal. (HTML etiketlerini ana oturum ekler.)

### 7.1 Panel modül sözleşmesi
- B, `window.SP`ye ekler: `SP.dinle(fn) → birak()` (SSE: `fn(tur, veri)`, tur `bildirim|yenile|ai|yeniden|git`), `SP.modal(baslik, alt, govde)` (= modalSP), `SP.islem(dug, fn, ops)`, `SP.odakKoru(kap, fn)`, `SP.resim(url, ad, alt)` (verilen adresteki resmi `sp-p-resim` penceresinde açar), `SP.bugun()`, `SP.firmaSec(ops)` (aşağıda).
- B: `window.SPK = { kapasite(sec, p) → temizle, rozetHtml(rozet) → html ("" = yok), firmaAc(anahtar, ad) }`.
- A: `window.SPU = { uretim(sec, p) → temizle, sekme(kap, pid, {projeYenile}) → {yenile(), kapat()}, yedekAc(did, kid, {bitince}) }`.
- B, proje detayına `uretim` sekmesini ekler (yalnız `uretimde`/`tamamlandi`; `uretimde` iken ilk açılan sekme, adreste `s` yoksa), içini `SPU.sekme` çizer; proje `yenile` aldığında `yenile()` çağırır. Pay devri proje rakamlarını değiştirir: A, yazma işlemlerinden sonra `projeYenile()` çağırır.
- `SP.firmaSec({baslik, alt, haric:[anahtar], sec: async f => {}})`: firma arama penceresi (`/api/panel/ara?q=`), yedek çağrısına elle firma eklemek ve kapasite girilecek firmayı seçmek için ortak.
- Menü (panel.js): Sipariş grubunda Projeler'in altına `uretim` ("Üretim", ikon `fabrika`, sayaç `uretim` kırmızı) ve `kapasite` ("Kapasite", ikon `gosterge`).

### 7.2 Portal modül sözleşmesi
D, portal.js içinde yardımcı torbası kurar ve iki fabrikayı bir kez çağırır:
`const P = { $, $$, S, esc, AZ, GENIS, ik, api, alan, alanHata, formHata, hatalariTemizle, ilkHata, dugmeYukle, formIsle, bugun, tarihMi, aralik, sayiOku, sayiYaz, zamanSayi, rozet, durumCip, baslikHtml, geriHtml, yuklemeHata, hataTost, duyur, sekmeKur, sekmeIsaretle, sayfaHazir, bulunamadi, ozetGecikmeli, ilgili, hashYaz, ben: () => BEN, ozet: () => OZET }`
- C: `window.PT_URETIM = P => ({ uretimimEkrani(e, did), yedekEkrani(e, ydid), yedekKutusu(kap, e), takip(kap, u, {pid}), kartSatiri(t) })`.
  - `uretimimEkrani(e, 0)` liste, `uretimimEkrani(e, 12)` o işin sayfası. `e.yenile = v => …` tanımlanır (`P.ilgili(v, pid)`).
  - `yedekKutusu(kap, e)` Gelen projeler ekranının en üstüne acil iş kartlarını çizer; kart yoksa kabı boşaltır; `{yenile()}` döner.
  - `takip(kap, u, {pid})` müşteri takip bölümünü çizer; yeniden çağrılınca yalnız değişen yer canlanır.
  - `kartSatiri(t)` Taleplerim kartı için küçük satır (`uretim_oran`, `uretim_asama`); yoksa `""`.
- D: `window.PT_KAPASITE = P => ({ kapasiteEkrani(e), uyariHtml(ozet), uyumHtml(uyum) })`. `uyariHtml` C'nin `uretimimEkrani` ekranında da kullanılır: `P.kapasite.uyariHtml(r.kapasite)` (D torbaya `kapasite` fabrikasının sonucunu koyar; C çağrı anında okur).
- D rotaları ve menüyü ekler: firma menüsü `Gelen projeler, Üretimim, Kapasitem, Projelerim, Taleplerim, Mesajlar, Profil`; `#uretimim`, `#uretimim/<did>`, `#yedek/<id>` (menü: davetler), `#kapasite`, `#talep/<id>/uretim`.

## 8. Ekranlar
**Panel `#uretim` (A).** Üstte dört sayı-süzgeç: Geciken, Riskli, Yolunda, Biten (adreste `d=`); açılışta kötü olan önce. Her proje bir kart: kod, başlık, müşteri, genel oran, müşteriye söylenen tarih, sonra `SPO.serit` ile bütün paylar aynı zaman ekseninde (işaret: müşteri teslimi). Satırın sağında durum çipi ve kalan gün, altında `neden` ve kırmızıda "Yedek bul". Satıra basınca pay penceresi: ilerleme, hızlı düğmeler (firma adına), sevk/teslim, not, yeni tarih, fotoğraflar, geçmiş.
**Proje içi Üretim sekmesi (A).** Aynı şerit, açık yedek çağrıları (firma cevapları yan yana: adet, fiyat, fark, tarih, kapasite, "İşi ver"), fotoğraflar ("Müşteriye aç"), geçmiş, müşteri teslim tarihi. Hepsi teslimse "Projeyi tamamla" (mevcut uç: `POST /api/panel/proje/{pid}/durum`, `islem=tamamla`).
**Yedek penceresi (A).** Adet, istenen tarih, sebep, not; aday listesi (önce projedekiler, sonra öneriler, elle firma ekle); seçilenlere "Acil çağrı gönder".
**Panel `#kapasite` (B).** Firma × ay ısı tablosu; firma satırına basınca düzenleme penceresi. Öneri listesinde, Konsorsiyum kartlarında ve yedek penceresinde rozet. Konsorsiyum'da "Şu tarihten sonra" kartı: tarih, proje bitişine sığıyor mu, "Tarihi kabul et".
**Firma `#uretimim` (C).** Atölyede telefonla kullanılır: büyük düğmeler, her payda bir sonraki adım tek ana düğme (Başladık → Yarısı bitti / Miktar gir → Hepsi bitti → Sevk ettik), fotoğraf çek, yeni tarih ver, "Yetiştiremiyorum".
**Firma `#yedek/<id>` (C).** Acil iş: ne, kaç adet, ne zamana; Yaparım (adet, birim fiyat, tarih) / Yapamam.
**Firma `#kapasite` (D).** Satırları gir, altı ay doluluk, "şu tarihe kadar doluyum", işler hangi satıra yazılıyor.
**Firma davet ekranı (D).** Uyum şeridi ve üçüncü cevap "Şu tarihten sonra"; doluysa "Bu tarihle cevap ver" düğmesi formu doldurur.
**Müşteri talep ekranı (C çizer, D yerleştirir).** Kargo takibi: adımlar, oran, kalem kalem ilerleme, fotoğraflar, olay listesi, teslim tarihi ve değiştiyse eskisi.

## 9. Arayüz kuralları
Türkçe, kısa, düz dil; panelde "sen", portalda "siz". Düğme ne yapıyorsa onu yazar. Emoji yok, `·` ile birleştirilmiş etiket dizisi yok, büyük harfli etiket yok, `→` yok. Renk tek başına bilgi taşımaz (yanında yazı). Dokunma alanı en az 44 px. Her şey 375 px genişlikte yatay kaydırmadan çalışır. Koyu tema yalnız değişkenlerle. `prefers-reduced-motion` gözetilir. Sunucudan gelen her metin `esc` ile yazılır. Düğme meşgulken döner, çift gönderim olmaz, hata alanın yanında görünür. Yeni CSS sınıfları: panel `sp-u-` (A), `sp-k-` (B); portal `pt-u-` (C), `pt-k-` (D). Kapsayıcılar `sp-` ya da `pt-` önekli olmalı (`.dug.ana` satır düzeni buna bağlı).
