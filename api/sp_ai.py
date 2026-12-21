"""Sipariş portalı: yapay zekâ incelemesi ve firma önerisi.

İncele arka plan iş parçacığında yürür: dosyalar okunur (görsel, PDF, OCR), panelde seçilen model önce olmak üzere
BahadırAI (Kaggle/Ollama) ya da BahadırLLM Finder talebin yapılandırılmış özetini çıkarır, sonra firmalar puanlanır. Her adım
proje.ai_durum/ai_adim'a yazılır ve panele yayınlanır. Model cevap vermezse öneri kural taramasıyla yine hesaplanır.
Bütçe modele hiç gitmez; istemde "OSTIMAI" geçmez (Kaggle'daki arama katmanı devreye girmesin).
"""
import base64
import io
import json
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import sp_bildirim as B
import sp_veri as V

ASILI_SN = 600                       # bu süreden eski 'calisiyor' asılı sayılır, yeniden başlatılabilir
MAX_TOKEN = 2000
OLLAMA_SURE, BULUCU_SURE = 150, 110
GIRDI_SINIR = 13000                  # kullanıcı mesajı (harf); Kaggle'da bağlam 8192 token
GORSEL_SINIR, GORSEL_KENAR = 6, 1280
PDF_SAYFA, PDF_METIN, PDF_OCR_ESIK = 8, 12000, 200
GEMINI_PDF, GEMINI_PDF_TOPLAM = 8 << 20, 12 << 20
OCR_SURE, OCR_METIN = 120, 4000      # dosya adımında OCR'a ayrılan süre (sn) ve metin sınırı
LISTE, KALEM_SINIR, SIK_KELIME = 20, 50, 6
ONERI_N, ONERI_ESIK = 20, 3
TURLER = ("parca", "makine", "yazilim", "hizmet", "diger")
KALEM_EKLE_DURUM = ("yeni",) + V.CEVAP_ACIK_DURUM
HATA_AI_NEDEN = {
    "sinir": "Açık yapay zekâ modellerinin ücretsiz kullanım sınırı doldu. 1–2 dakika sonra tekrar dene.",
    "sure": "Yapay zekâ modelleri zamanında cevap vermedi. Biraz sonra tekrar dene.",
    "anahtar": "Yapay zekâ sağlayıcısı anahtarı kabul etmedi. Yapay zekâ sayfasından anahtarları kontrol et.",
}
HATA_AI = "Açık yapay zekâ modellerinden cevap alınamadı. Biraz sonra tekrar dene."
HATA_AI_EK = " Beklemeden ilerlemek istersen firma önerisini kural taramasıyla alabilirsin."
HATA_IC = ("İnceleme beklenmeyen bir hatayla durdu. Kalemleri elle düzenleyebilir, "
           "firma önerisini kural taramasıyla alabilirsin.")

# Eşleştirmede terim sayılmayan genel kelimeler (V.katla biçiminde) ve kökler
GENEL = set("""
adet parca uretim imalat hizmet ve ile icin veya ya yada bir iki bu su da de ki mi gibi kadar olarak olan olup her
tum butun cok az en daha ise ama fakat ancak hem ne nasil uzere gore sonra once ayni diger baska yeni toplam miktar
birim tane ozel uygun kalite kaliteli standart seri toplu acil lazim gerekli istenen talep teklif fiyat teslim
teslimat siparis urun firma sirket musteri proje calisma mevcut ihtiyac malzeme model tip tipi boyut olcu ekte ekli
dosya resim foto fotograf cizim teknik detay bilgi hakkinda lutfen merhaba yil ay gun hafta tarih sure icinde
arasinda yaklasik maksimum minimum max min the and for with test tasarim design olcum entegrasyon sistem sistemi
cihaz makina makine gelistirme
""".split())
YAYGIN_YETENEK = {"Ar-Ge / tasarım", "Test / ölçüm", "Montaj / entegrasyon"}   # çoğu firmada var; "ana işi" sayılmaz
GENEL_KOK = ("uret", "imal", "istiyor", "isten", "gerek", "yapil", "yaptir", "olacak", "olmas", "talep", "teklif",
             "siparis", "teslim", "firma", "sirket", "musteri", "urun", "parca", "adet", "hizmet", "fiyat", "ihtiyac",
             "tesekkur", "malzeme")

_KILIT = threading.Lock()
_IS: dict = {}                       # proje_id -> çalışan işin jetonu; yerine yenisi başlarsa eskisi yazmaz
_FIRMA_ONB = None                    # (_index() sözlüğü, firma başına katlanmış metinler)


def test_sifirla() -> None:
    global _FIRMA_ONB
    with _KILIT:
        _IS.clear()
    _FIRMA_ONB = None


# ---------------- inceleme işi ----------------
def incele_calisiyor(proje_id: int) -> bool:
    with V.baglan() as c:
        r = c.execute("select ai_durum, ai_alindi from proje where id=?", (proje_id,)).fetchone()
    return _calisiyor(r)


def _calisiyor(r) -> bool:
    return bool(r) and r["ai_durum"] == "calisiyor" and V.simdi() - (r["ai_alindi"] or 0) < ASILI_SN


def incele_baslat(proje_id: int, baslatan: str = "") -> bool:
    """İncelemeyi arka planda başlatır ve hemen döner; zaten çalışıyorsa False. Başlangıç durumu dönmeden yazılır."""
    with _KILIT:
        simdi = V.simdi()
        with V.baglan() as c:
            r = c.execute("select durum, ai_durum, ai_alindi from proje where id=?", (proje_id,)).fetchone()
            if r is None or _calisiyor(r):
                return False
            c.execute("update proje set ai_durum='calisiyor', ai_adim='dosyalar', ai_hata='', ai_alindi=?, "
                      "durum=case when durum='yeni' then 'incelemede' else durum end, guncelleme=? where id=?",
                      (simdi, simdi, proje_id))
        jeton = uuid.uuid4().hex
        _IS[proje_id] = jeton
    _yayinla(proje_id)
    if r["durum"] == "yeni":
        _guvenli(B.yenile_proje, proje_id, "durum")
    threading.Thread(target=_calis, args=(proje_id, jeton, baslatan), name=f"sp-incele-{proje_id}",
                     daemon=True).start()
    return True


def _calis(pid: int, jeton: str, baslatan: str) -> None:
    try:
        try:
            sonuc = _incele(pid, jeton)
        except Exception as e:
            print(f"sp_ai: #{pid} inceleme hatası ({baslatan or '-'}): {type(e).__name__}: {e}")
            sonuc = (_oneriler_dene(pid), "", HATA_IC)
        if sonuc:
            _bitir(pid, jeton, *sonuc)
    except Exception as e:
        print(f"sp_ai: #{pid} sonuç yazılamadı: {type(e).__name__}: {e}")
    finally:
        _serbest(pid, jeton)


def _incele(pid: int, jeton: str):
    """Adımlar: dosyalar → ai → eslestirme. Döner (oneriler, model, hata); iş geçersizleştiyse None."""
    with V.baglan() as c:
        p = V.satir(c.execute("select id, baslik, aciklama, baslangic, bitis from proje where id=?",
                              (pid,)).fetchone())
        kalemler = [dict(r) for r in c.execute("select ad, miktar, birim, malzeme, aciklama, tur from kalem "
                                               "where proje_id=? order by sira, id", (pid,))]
        dosyalar = [dict(r) for r in c.execute("select ad, yol from dosya where proje_id=? order by id", (pid,))]
    if p is None:
        return None
    girdi = girdi_hazirla(p, kalemler, dosyalar)
    if not _adim(pid, jeton, "ai"):
        return None
    mesajlar = [{"role": "system", "content": _sistem()}, {"role": "user", "content": girdi["metin"]}]
    d, model = json_any(mesajlar, _sema(), girdi["gorseller"], girdi["pdfler"], MAX_TOKEN, girdi["ocr_metin"])
    sonuc = sonuc_temizle(d) if d else None
    if sonuc is not None and not _dolu(sonuc):
        sonuc = None
    kural = kural_cikar("\n".join((_duz_metin(p, kalemler), girdi["pdf_metin"], girdi["ocr_metin"])))
    eklendi = _eslestirme_adimi(pid, jeton, sonuc, kural)
    if eklendi is None:
        return None
    if eklendi:
        _guvenli(B.yenile_proje, pid, "kalem")
    oneriler = oneriler_hesapla(pid, ONERI_N)
    return (oneriler, model, "") if sonuc else (oneriler, "", HATA_AI_NEDEN.get(V.M._bulucu.neden(), HATA_AI) + HATA_AI_EK)


@contextmanager
def _yaz(pid: int, jeton: str):
    """İş hâlâ bu jetonunsa yazma bağlantısı (kilit altında), değilse None."""
    with _KILIT:
        if _IS.get(pid) != jeton:
            yield None
        else:
            with V.baglan() as c:
                yield c


def _adim(pid: int, jeton: str, adim: str) -> bool:
    with _yaz(pid, jeton) as c:
        n = c.execute("update proje set ai_adim=? where id=? and ai_durum='calisiyor'", (adim, pid)).rowcount if c else 0
    if n:
        _yayinla(pid)
    return bool(n)


def _eslestirme_adimi(pid: int, jeton: str, sonuc: dict | None, kural: dict):
    """Sonucu yazar (model cevap vermediyse önceki sonuç kalır); projede kalem yoksa AI kalemlerini ekler.
    Döner: kalem eklendi mi; iş geçersizleştiyse None."""
    eklendi = False
    with _yaz(pid, jeton) as c:
        if c is None:
            return None
        c.execute("begin immediate")
        r = c.execute("select durum, ai from proje where id=? and ai_durum='calisiyor'", (pid,)).fetchone()
        if r is None:
            return None
        ai = _ai_json(r["ai"])
        ai["kural"] = kural
        if sonuc:
            ai["sonuc"], ai["kaynak"] = sonuc, "ai"
        c.execute("update proje set ai=?, ai_adim='eslestirme' where id=?", (_json(ai), pid))
        if sonuc and sonuc["kalemler"] and r["durum"] in KALEM_EKLE_DURUM \
                and c.execute("select 1 from kalem where proje_id=? limit 1", (pid,)).fetchone() is None:
            c.executemany("insert into kalem(proje_id, sira, ad, miktar, birim, malzeme, aciklama, tur) values (?,?,?,?,?,?,?,?)",
                          [(pid, i, k["ad"], k["miktar"], k["birim"], k["malzeme"], k["aciklama"], k["is_turu"])
                           for i, k in enumerate(sonuc["kalemler"])])
            eklendi = True
    _yayinla(pid)
    return eklendi


def _bitir(pid: int, jeton: str, oneriler: dict | None, model: str, hata: str) -> None:
    """Son durumu yazar. Hatada önceki model sonucu ve etiketi korunur (firmalar AI özetini görmeye devam eder)."""
    simdi = V.simdi()
    durum = "hata" if hata else "hazir"
    with _yaz(pid, jeton) as c:
        if c is None:
            return
        r = c.execute("select id, kod, baslik, durum, ai, ai_model from proje where id=?", (pid,)).fetchone()
        if r is None:
            return
        ai = _ai_json(r["ai"])
        if oneriler is not None:
            ai["oneriler"], ai["kaynak"] = oneriler["oneriler"], oneriler["kaynak"]
        c.execute("update proje set ai=?, ai_durum=?, ai_adim='', ai_hata=?, ai_alindi=?, ai_model=?, guncelleme=? "
                  "where id=?", (_json(ai), durum, hata, simdi, model or r["ai_model"], simdi, pid))
        proje = {k: r[k] for k in ("id", "kod", "baslik", "durum")}
    _yayinla(pid)
    _guvenli(B.olay, "ai_bitti", proje=proje, basarili=not hata, hata=hata)


def _serbest(pid: int, jeton: str) -> None:
    """İş biterken jetonu bırakır; durum hâlâ 'calisiyor' kaldıysa (sonuç yazılamadıysa) 'hata' yapar."""
    n = 0
    with _KILIT:
        if _IS.get(pid) != jeton:
            return
        del _IS[pid]
        try:
            with V.baglan() as c:
                n = c.execute("update proje set ai_durum='hata', ai_adim='', ai_hata=? "
                              "where id=? and ai_durum='calisiyor'", (HATA_IC, pid)).rowcount
        except Exception as e:
            print(f"sp_ai: #{pid} durum bırakılamadı: {type(e).__name__}: {e}")
    if n:
        _yayinla(pid)


def _oneriler_dene(pid: int) -> dict | None:
    try:
        return oneriler_hesapla(pid, ONERI_N)
    except Exception as e:
        print(f"sp_ai: #{pid} öneri hesaplanamadı: {type(e).__name__}: {e}")
        return None


def _yayinla(pid: int) -> None:
    """Panele adım haberi: yenile (neden 'ai'); sp_bildirim bununla canlı akışa veritabanındaki durumdan
    ai olayını ({proje_id, durum, adim}) da yayar. Durum yazıldıktan (commit) sonra çağrılır."""
    _guvenli(B.yenile, "ostim", pid, "ai")


def _guvenli(fn, *a, **k) -> None:
    """Bildirim hatası inceleme işini durdurmaz."""
    try:
        fn(*a, **k)
    except Exception as e:
        print(f"sp_ai: {getattr(fn, '__name__', 'bildirim')}: {type(e).__name__}: {e}")


def _ai_json(s) -> dict:
    d = V.jyukle(s, {})
    d = d if isinstance(d, dict) else {}
    sonuc = d.get("sonuc") if isinstance(d.get("sonuc"), dict) else None
    kural = d.get("kural") if isinstance(d.get("kural"), dict) else None
    if kural is not None:
        kural = {k: list(kural.get(k) or []) for k in ("yetenekler", "sertifikalar", "arama_terimleri")}
    kaynak = d.get("kaynak") if d.get("kaynak") in ("ai", "kural") else ("ai" if sonuc else "kural")
    oneriler = d.get("oneriler") if isinstance(d.get("oneriler"), list) else []
    return {"sonuc": sonuc, "kural": kural, "oneriler": oneriler, "kaynak": kaynak}


def _json(d) -> str:
    return json.dumps(d, ensure_ascii=False)


# ---------------- girdi ----------------
def girdi_hazirla(proje, kalemler, dosyalar) -> dict:
    """Modele giden girdi (bütçe yok): metin, görseller (≤6, uzun kenar 1280 px, base64 JPEG), PDF
    baytları (base64) ve görsellerden OCR metni. pdf_metin kural çıkarımı içindir."""
    p = dict(proje)
    kalemler = [dict(k) for k in kalemler or ()]
    son = time.monotonic() + OCR_SURE
    adlar, gorseller, ocr, pdf_metin, pdfler = [], [], [], [], []
    pdf_bayt = pdf_harf = 0
    for d in (dict(x) for x in dosyalar or ()):
        ham = _dosya_oku(d.get("yol"))
        tur = _tur(ham)
        if not tur:
            continue
        ad = _yazi(d.get("ad"), 120) or "dosya"
        adlar.append(f"{ad} ({'PDF' if tur == 'pdf' else 'görsel'})")
        if tur == "gorsel":
            if len(gorseller) < GORSEL_SINIR and (g := _gorsel_b64(ham)):
                gorseller.append(g)
                if time.monotonic() < son and (y := _ocr_gorsel(ham)):
                    ocr.append(f"[{ad}]\n{y}")
            continue
        if pdf_harf < PDF_METIN and (y := _pdf_metin(ham, time.monotonic() < son)):
            y = f"[{ad}]\n{y}"[:PDF_METIN - pdf_harf]
            pdf_metin.append(y)
            pdf_harf += len(y)
        if len(ham) <= GEMINI_PDF and pdf_bayt + len(ham) <= GEMINI_PDF_TOPLAM:
            pdfler.append(base64.b64encode(ham).decode())
            pdf_bayt += len(ham)
    ust = _istem_ust(p, kalemler, adlar)[:GIRDI_SINIR - 2000]
    pdf = "\n\n".join(pdf_metin)
    metin = ust + (f"\n\nPDF dosyalarından okunan metin:\n{pdf[:GIRDI_SINIR - len(ust)]}" if pdf else "")
    return {"metin": _ostimai_sil(metin), "gorseller": gorseller, "pdfler": pdfler,
            "ocr_metin": _ostimai_sil("\n\n".join(ocr)[:OCR_METIN]), "pdf_metin": pdf}


def _istem_ust(p: dict, kalemler: list, adlar: list) -> str:
    s = [f"Talep başlığı: {p.get('baslik') or ''}", "", "Açıklama:", (p.get("aciklama") or "").strip(), ""]
    if kalemler:
        s.append("Müşterinin girdiği kalemler:")
        for i, k in enumerate(kalemler, 1):
            ek = [f"{V.sayi_tr(k.get('miktar'))} {k.get('birim') or 'adet'}"]
            ek += [f"iş türü: {V.IS_TURU[k['tur']]}"] if k.get("tur") in V.IS_TURU else []
            ek += [f"malzeme: {k['malzeme']}"] if k.get("malzeme") else []
            ek += [f"not: {k['aciklama']}"] if k.get("aciklama") else []
            s.append(f"{i}. {k.get('ad') or ''}: " + "; ".join(ek))
    else:
        s.append("Müşteri kalem girmedi; kalemleri açıklamadan ve dosyalardan çıkar.")
    s += ["", f"İstenen başlangıç: {V.tarih_tr(p.get('baslangic')) or 'belirtilmedi'}; "
              f"istenen bitiş: {V.tarih_tr(p.get('bitis')) or 'belirtilmedi'}"]
    if adlar:
        s.append("Ekli dosyalar: " + ", ".join(adlar))
    return "\n".join(s)


def _duz_metin(p: dict, kalemler: list) -> str:
    """Kural çıkarımı için etiketsiz düz metin."""
    satir = [p.get("baslik") or "", p.get("aciklama") or ""]
    satir += [" ".join(x for x in (k.get("ad"), k.get("malzeme"), k.get("aciklama")) if x) for k in kalemler]
    return "\n".join(satir)


def _ostimai_sil(s: str) -> str:
    return re.sub(r"(?i)ostimai", "OSTİM AI", s)


def _dosya_yolu(yol) -> Path | None:
    """dosya.yol (mutlak ya da siparis/veri köküne göre) → yalnız siparis klasöründeki gerçek dosya."""
    if not yol:
        return None
    kok = V.dosya_kok().resolve()
    p = Path(str(yol))
    for aday in ([p] if p.is_absolute() else [kok / p, V.veri() / p]):
        try:
            aday = aday.resolve()
        except OSError:
            continue
        if aday.is_relative_to(kok) and aday.is_file():
            return aday
    return None


def _dosya_oku(yol) -> bytes:
    p = _dosya_yolu(yol)
    try:
        return p.read_bytes() if p and p.stat().st_size <= 16 << 20 else b""
    except OSError:
        return b""


def _tur(ham: bytes) -> str:
    if ham[:4] == b"%PDF":
        return "pdf"
    if ham[:3] == b"\xff\xd8\xff" or ham[:8] == b"\x89PNG\r\n\x1a\n" or (ham[:4] == b"RIFF" and ham[8:12] == b"WEBP"):
        return "gorsel"
    return ""


def _gorsel_b64(ham: bytes) -> str | None:
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(ham))
        im.draft("RGB", (GORSEL_KENAR, GORSEL_KENAR))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            zemin = Image.new("RGB", im.size, "white")
            zemin.paste(im, mask=im.getchannel("A"))
            im = zemin
        im = im.convert("RGB")
        im.thumbnail((GORSEL_KENAR, GORSEL_KENAR))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        print(f"sp_ai: görsel okunamadı: {type(e).__name__}")
        return None


def _ocr_gorsel(ham: bytes) -> str:
    try:
        return V.M._ocr.gorsel(ham)
    except Exception:
        return ""


def _pdf_metin(ham: bytes, ocr_olur: bool) -> str:
    """pypdf ile ilk 8 sayfa; 200 harften azsa (taranmış belge) OCR. Araç yoksa sessiz geçer."""
    metin = ""
    try:
        from pypdf import PdfReader
        parca = []
        for s in PdfReader(io.BytesIO(ham)).pages[:PDF_SAYFA]:
            try:
                parca.append(s.extract_text() or "")
            except Exception:
                continue
        metin = "\n".join(" ".join(x.split()) for x in "\n".join(parca).splitlines() if x.strip())
    except Exception:
        pass
    if len(metin) < PDF_OCR_ESIK and ocr_olur:
        try:
            okunan, _ = V.M._ocr.pdf(ham)
            if len(okunan) > len(metin):
                metin = okunan
        except Exception:
            pass
    return metin[:PDF_METIN]


# ---------------- model ----------------
def _sistem() -> str:
    return (
        "Sen OSTİM Organize Sanayi Bölgesi'nde müşterilerin üretim taleplerini inceleyen deneyimli bir teknik satın "
        "alma uzmanısın. Talebi oku ve yalnız istenen JSON'u döndür. Türkçe yaz, bilgi uydurma; emin olmadığını "
        "belirsizliklere yaz.\n"
        "- ozet: talebi 2-3 cümleyle özetle. Bu özet üretici firmalara da gösterilir: kişi ya da şirket adı, "
        "iletişim bilgisi, fiyat ve bütçe yazma.\n"
        "- tur: parca (parça, bileşen), makine (makine, ekipman), yazilim, hizmet (montaj, bakım, kaplama gibi iş) "
        "ya da diger.\n"
        f"- kalemler: istenen her ürün ya da hizmet bir kalem (en çok {KALEM_SINIR}). miktar sayı olsun; "
        "belirtilmemişse 1 yaz ve belirsizliklere ekle. birim: adet, kg, m, m², lt, takım, set ya da saat; "
        "dijital işlerde proje, ekran, sayfa, modül, dakika, saniye, video, tasarım, gün ya da ay. is_turu: urun (parça, "
        "makine, malzeme), baski3d (3D baskı), yazilim, mobil (mobil uygulama), yapayzeka, grafik (grafik tasarım), animasyon "
        "(animasyon, video) ya da hizmet. "
        "malzeme bilinmiyorsa boş. surecler: gereken üretim süreçleri (ör. kauçuk kalıplama, CNC işleme). "
        "aciklama: ölçü, tolerans gibi kısa teknik not. Müşteri kalem girdiyse onları temel al, düzelt ve eksikleri "
        "ekle.\n"
        "- yetenekler: işi yapacak firmada gereken yetenekler; yalnız şu listeden seç: "
        f"{', '.join(V.M._firma.YETENEK)}.\n"
        "- arama_terimleri: firma web sitelerinde aranacak 3-8 kısa Türkçe ifade (1-3 kelime; ürün, malzeme ve süreç "
        "adları; ör. EPDM conta, kauçuk kalıplama).\n"
        "- sertifikalar: talepte açıkça istenen belgeler (ör. ISO 9001, AS 9100); istenmiyorsa boş liste.\n"
        "- belirsizlikler: teklif vermek için eksik ya da belirsiz bilgiler.\n"
        "- musteriye_sorular: bu belirsizlikleri gidermek için müşteriye sorulacak kısa sorular.")


def _sema() -> dict:
    yazi, liste = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
    kalem = {"type": "object",
             "properties": {"ad": yazi, "miktar": {"type": "number"}, "birim": yazi, "malzeme": yazi,
                            "is_turu": {"type": "string", "enum": list(V.IS_TURU)}, "surecler": liste, "aciklama": yazi},
             "required": ["ad", "is_turu", "miktar", "birim", "malzeme", "surecler", "aciklama"]}
    alanlar = {"ozet": yazi, "tur": {"type": "string", "enum": list(TURLER)},
               "kalemler": {"type": "array", "items": kalem},
               "yetenekler": {"type": "array", "items": {"type": "string", "enum": list(V.M._firma.YETENEK)}},
               "arama_terimleri": liste, "sertifikalar": liste, "belirsizlikler": liste, "musteriye_sorular": liste}
    return {"type": "object", "properties": alanlar, "required": list(alanlar)}


def json_any(mesajlar: list, sema: dict, gorseller: list | None = None, pdfler: list | None = None,
             max_token: int = MAX_TOKEN, ocr_metin: str = ""):
    """Panelde seçilen model önce, cevap vermezse diğeri. Döner (sözlük|None, model etiketi)."""
    sira = ("bulucu", "bahadirai") if V.M._birincil() == "bulucu" else ("bahadirai", "bulucu")
    for ad in sira:
        if ad == "bulucu":
            d, model = _bulucu_json(mesajlar, sema, gorseller, max_token, ocr_metin)
            etiket = f"bulucu:{model}"
        else:
            d, model = _ollama_json(mesajlar, sema, gorseller, max_token, ocr_metin)
            etiket = f"bahadirai:{model}"
        if d:
            return d, etiket
    if V.M._bulucu.neden() == "sinir":      # hepsi dolu: sınırın açılması kısa süre beklenip bir kez daha sorulur
        msj = _ocr_ekle(mesajlar, ocr_metin) if gorseller else mesajlar
        metin, model = V.M._bulucu.sor(msj, None, sema, max_token, BULUCU_SURE, 0.2, bekle=True)
        d = _json_ayikla(metin)
        if d:
            return d, f"bulucu:{model}"
    return None, ""


def _ollama(mesajlar: list, sema: dict, gorseller: list | None, max_token: int):
    """Kaggle'daki Ollama /api/chat. Döner (metin|None, model, HTTP hata kodu ya da 0)."""
    try:
        cfg = json.loads(Path(V.M.MODEL_CFG).read_text())
        url, model = cfg["url"].rstrip("/") + "/api/chat", cfg["model"]
    except Exception:
        return None, "", 0
    msj = [dict(m) for m in mesajlar]
    if gorseller:
        msj[_son_kullanici(msj)]["images"] = list(gorseller)
    govde = {"model": model, "stream": False, "think": False, "messages": msj, "format": sema,
             "options": {"temperature": 0.2, "num_predict": max_token}}
    istek = urllib.request.Request(url, data=json.dumps(govde).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=OLLAMA_SURE) as r:
            return json.loads(r.read())["message"]["content"], model, 0
    except urllib.error.HTTPError as e:
        return None, model, e.code
    except Exception:
        return None, model, 0


def _ollama_json(mesajlar, sema, gorseller, max_token, ocr_metin):
    metin, model, kod = _ollama(mesajlar, sema, gorseller, max_token)
    if metin is None and gorseller and 0 < kod < 502:   # model görsel okumuyor: görselsiz, OCR metniyle bir kez daha
        metin, model, kod = _ollama(_ocr_ekle(mesajlar, ocr_metin), sema, None, max_token)
    return _json_ayikla(metin), model


def _bulucu_json(mesajlar, sema, gorseller, max_token, ocr_metin):
    """BahadırLLM Finder. Görsel okuyan sağlayıcı bulunamazsa görselsiz, OCR metniyle bir kez daha sorar."""
    sor = V.M._bulucu.sor
    metin, model = sor(mesajlar, gorseller, sema, max_token, BULUCU_SURE, 0.2)
    d = _json_ayikla(metin)
    if d is None and gorseller:
        metin, model = sor(_ocr_ekle(mesajlar, ocr_metin), None, sema, max_token, BULUCU_SURE, 0.2)
        d = _json_ayikla(metin)
    return d, model


def _son_kullanici(mesajlar: list) -> int:
    return max((i for i, m in enumerate(mesajlar) if m.get("role") == "user"), default=len(mesajlar) - 1)


def _ocr_ekle(mesajlar: list, ocr_metin: str) -> list:
    msj = [dict(m) for m in mesajlar]
    i = _son_kullanici(msj)
    ek = (ocr_metin or "").strip()
    sinir = max(800, GIRDI_SINIR + 1500 - len(msj[i]["content"]))
    msj[i]["content"] += (f"\n\nGörsellerden okunan yazı:\n{ek[:sinir]}" if ek
                          else "\n\n(Görseller okunamadı; yalnız yazılı bilgilere dayan.)")
    return msj


def _json_ayikla(metin) -> dict | None:
    """Dayanıklı ayrıştırma: düşünme bloğu ve ```json çitleri atılır, ilk {…} bloğu alınır."""
    if not metin:
        return None
    t = str(metin)
    if "</think>" in t:
        t = t.split("</think>", 1)[1]
    cit = re.search(r"```(?:json)?\s*(.*?)```", t, re.S | re.I)
    if cit:
        t = cit.group(1)
    coz, i = json.JSONDecoder(), t.find("{")
    for _ in range(5):
        if i < 0:
            break
        try:
            d = coz.raw_decode(t, i)[0]
            if isinstance(d, dict) and d:
                return d
        except ValueError:
            pass
        i = t.find("{", i + 1)
    return None


# ---------------- sonuç ve kural ----------------
def sonuc_temizle(d) -> dict:
    """Model çıktısını şemaya zorlar: türler, uzunluklar (kalem ≤50, liste ≤20), sistemdeki yetenek adları,
    sayıya çevrilmiş miktar (geçersizse kalem atılır)."""
    d = d if isinstance(d, dict) else {}
    kalemler = []
    for k in d.get("kalemler") if isinstance(d.get("kalemler"), list) else ():
        if not isinstance(k, dict):
            continue
        ad, miktar = _yazi(k.get("ad"), 200), _miktar(k.get("miktar"))
        if not ad or miktar is None:
            continue
        kalemler.append({"ad": ad, "miktar": miktar, "birim": _yazi(k.get("birim"), 20) or "adet",
                         "is_turu": k["is_turu"] if k.get("is_turu") in V.IS_TURU else "urun",
                         "malzeme": _yazi(k.get("malzeme"), 120), "surecler": _liste(k.get("surecler"), 120),
                         "aciklama": _yazi(k.get("aciklama"), 500)})
        if len(kalemler) == KALEM_SINIR:
            break
    tur = V.katla(d.get("tur")).replace(" ", "")
    return {"ozet": _yazi(d.get("ozet"), 1500), "tur": tur if tur in TURLER else "diger", "kalemler": kalemler,
            "yetenekler": _yetenek_adlari(d.get("yetenekler")),
            "arama_terimleri": _liste(d.get("arama_terimleri"), 80),
            "sertifikalar": _sertifika_adlari(d.get("sertifikalar")),
            "belirsizlikler": _liste(d.get("belirsizlikler"), 300),
            "musteriye_sorular": _liste(d.get("musteriye_sorular"), 300)}


def _dolu(s: dict) -> bool:
    return bool(s["ozet"] or s["kalemler"] or s["yetenekler"] or s["arama_terimleri"])


def kural_cikar(metin: str) -> dict:
    """Model yokken: yetenekler (firma._YETENEK_RE, eşik 1), sertifikalar ve arama terimleri (yetenek desenlerinin
    eşleşen ifadeleri, sonra metnin en sık anlamlı kelimeleri)."""
    kucuk = _kucuk(metin)
    sayi, terimler = {}, []
    for ad, desenler in V.M._firma._YETENEK_RE.items():
        bulunan = [m.group(0).strip() for d in desenler for m in d.finditer(kucuk)]
        if bulunan:
            sayi[ad] = len(bulunan)
            terimler += bulunan
    kelimeler, ilk = Counter(), {}
    for w in re.findall(r"[^\W\d_]{3,}", kucuk):
        k = V.katla(w)
        if _anlamli(k):
            kelimeler[k] += 1
            ilk.setdefault(k, w)
    terimler += [ilk[k] for k, _ in kelimeler.most_common(SIK_KELIME)]
    return {"yetenekler": sorted(sayi, key=lambda a: -sayi[a])[:LISTE],
            "sertifikalar": V.M._firma._sertifikalar(metin or "")[:LISTE],
            "arama_terimleri": _liste([t for t in terimler if _anlamli_kelimeler(t)], 80)}


def _yazi(x, n: int) -> str:
    if isinstance(x, bool) or not isinstance(x, (str, int, float)):
        return ""
    return " ".join(str(x).split())[:n]


def _liste(x, n: int) -> list:
    """Metin listesi: boşlar ve (katlanmış hâliyle) tekrarlar atılır, en çok LISTE öğe, öğe başına n harf."""
    if isinstance(x, str):
        x = [x]
    out, gor = [], set()
    for o in x if isinstance(x, list) else ():
        s = _yazi(o, n)
        k = V.katla(s)
        if k and k not in gor:
            gor.add(k)
            out.append(s)
            if len(out) == LISTE:
                break
    return out


_SAYI_RE = re.compile(r"\d[\d.,]*")


def _miktar(x):
    """Miktarı sayıya çevirir ('35.000', '2,5', '35 bin' dahil); 0 < x ≤ 1e9 değilse None."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        v = float(x)
    elif isinstance(x, str):
        v = _sayi_oku(x)
    else:
        return None
    if v is None or not 0 < v <= 1e9:
        return None
    return int(v) if v.is_integer() else round(v, 4)


def _sayi_oku(s: str) -> float | None:
    m = _SAYI_RE.search(s)
    if not m:
        return None
    t = m.group(0).rstrip(".,")
    if "." in t and "," in t:
        ondalik = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if ondalik == "," else ",", "").replace(",", ".")
    elif re.fullmatch(r"[1-9]\d{0,2}([.,]\d{3})+", t):
        t = t.replace(".", "").replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    sonra = _kucuk(s[m.end():]).strip()
    return v * 1e6 if sonra.startswith("milyon") else v * 1e3 if sonra.startswith("bin") else v


def _yetenek_adlari(x) -> list:
    """Model yeteneklerini sistemdeki adlara eşler: aynı ad, ad içerme, sonra yetenek desenleri."""
    katli = {V.katla(a): a for a in V.M._firma.YETENEK}
    out = []
    for s in _liste(x, 80):
        k = V.katla(s)
        ad = katli.get(k) or next((a for ka, a in katli.items() if len(k) >= 3 and (k in ka or ka in k)), None) \
            or _desenle_yetenek(s)
        if ad and ad not in out:
            out.append(ad)
    return out


def _desenle_yetenek(s: str) -> str | None:
    k = _kucuk(s)
    return next((ad for ad, desenler in V.M._firma._YETENEK_RE.items() if any(d.search(k) for d in desenler)), None)


def _sertifika_adlari(x) -> list:
    """'ISO 9001:2015' gibi yazımları firma verisindeki adlara (ISO 9001) indirger."""
    out = []
    for s in _liste(x, 60):
        for ad in V.M._firma._sertifikalar(s) or [s]:
            if ad not in out:
                out.append(ad)
    return out[:LISTE]


def _kucuk(s) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def _anlamli(k: str) -> bool:
    """Katlanmış kelime terim sayılır mı: en az 3 harf, rakamsız, genel değil."""
    return len(k) >= 3 and k.isalpha() and k not in GENEL and not k.startswith(GENEL_KOK)


def _anlamli_kelimeler(terim) -> list:
    return list(dict.fromkeys(k for w in re.findall(r"[^\W_]+", str(terim or "")) if _anlamli(k := V.katla(w))))


# ---------------- site taraması (site.db) ----------------
def site_ara(terimler, n: int = 400) -> dict:
    """Firma sitelerinde tam metin arama (site.db yalnız okunur). Bir terimin kelimeleri birlikte, terimler OR
    aranır (≥4 harfe önek). Döner {firma anahtarı: {sayfa, ornek, url, terim, basliklar}}; basliklar: sayfa başlığında
    geçen terimler (firmanın o işe ayrı sayfa açtığını gösterir). Dosya yoksa ya da hata olursa {}."""
    gruplar, kelime_terim, terim_ad = [], {}, {}
    for t in terimler or ():
        kel = _anlamli_kelimeler(t)[:3]
        if kel and kel not in gruplar:
            gruplar.append(kel)
            terim_ad[tuple(kel)] = _yazi(t, 60)
            for k in kel:
                kelime_terim.setdefault(k, _yazi(t, 60))
            if len(gruplar) == 12:
                break
    yol = V.site_db_yol()
    if not gruplar or not yol.is_file():
        return {}
    sorgu = " OR ".join("(" + " ".join(f'"{k}"*' if len(k) >= 4 else f'"{k}"' for k in kel) + ")" for kel in gruplar)
    try:
        c = sqlite3.connect(f"{yol.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    except Exception as e:
        print(f"sp_ai: site.db açılamadı: {type(e).__name__}")
        return {}
    try:
        c.row_factory = sqlite3.Row
        sayfalar = c.execute("select s.id, s.site, s.url, s.baslik from (select rowid, bm25(sayfa_fts, 3.0, 1.0) puan "
                             "from sayfa_fts where sayfa_fts match ? order by puan limit ?) m "
                             "join sayfa s on s.id=m.rowid order by m.puan", (sorgu, int(n))).fetchall()
        siteler = list(dict.fromkeys(r["site"] for r in sayfalar))
        sahipler = {r["site"]: _site_firmalari(r["firmalar"]) for r in c.execute(
            f"select site, firmalar from site where site in ({','.join('?' * len(siteler))})", siteler)} if siteler else {}
        basliklar = {}
        for kel in gruplar:
            q = "baslik : (" + " ".join(f'"{k}"*' if len(k) >= 4 else f'"{k}"' for k in kel) + ")"
            for r in c.execute("select distinct t.firmalar from sayfa_fts m join sayfa s on s.id=m.rowid join site t on t.site=s.site "
                               "where sayfa_fts match ?", (q,)):
                for a in _site_firmalari(r[0]):
                    basliklar.setdefault(a, []).append(terim_ad[tuple(kel)])
        bulunan = {}
        for r in sayfalar:
            for a in sahipler.get(r["site"], ()):
                bulunan.setdefault(a, {"ilk": r, "sayfalar": set()})["sayfalar"].add(r["id"])
        ilkler = list({b["ilk"]["id"] for b in bulunan.values()})
        metinler = {r[0]: r[1] or "" for r in c.execute(
            f"select id, substr(metin, 1, 12000) from sayfa where id in ({','.join('?' * len(ilkler))})", ilkler)} \
            if ilkler else {}
    except Exception as e:
        print(f"sp_ai: site araması: {type(e).__name__}: {e}")
        return {}
    finally:
        c.close()
    desen = _desen(kelime_terim)
    out = {}
    for a, b in bulunan.items():
        r = b["ilk"]
        ornek, kelime = _pencere(metinler.get(r["id"], ""), desen)
        if not kelime:
            kelime = _pencere(r["baslik"] or "", desen)[1]
        out[a] = {"sayfa": len(b["sayfalar"]), "ornek": ornek or _yazi(r["baslik"], 120), "url": r["url"] or "",
                  "terim": kelime_terim.get(kelime, ""), "basliklar": []}
    for a, l in basliklar.items():
        out.setdefault(a, {"sayfa": 0, "ornek": "", "url": "", "terim": ""})["basliklar"] = list(dict.fromkeys(l))
    return out


def _site_firmalari(firmalar) -> list:
    """site.firmalar JSON [[url, ad], ...] → firma anahtarları."""
    try:
        liste = json.loads(firmalar or "[]")
    except ValueError:
        return []
    adlar = (x[1] for x in liste if isinstance(x, list) and len(x) > 1)
    return list(dict.fromkeys(a for a in map(V.M._kume.anahtar, adlar) if a))


_DUZ = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _pencere(metin: str, desen) -> tuple:
    """Metinde ilk eşleşen kelimenin çevresi (≤120 harf) ve o kelime. Katlama uzunluğu korur, konum metne denk."""
    duz = metin.replace("İ", "i").replace("I", "ı").lower().translate(_DUZ)
    m = desen.search(duz) if desen and len(duz) == len(metin) else None
    if not m:
        return "", ""
    bas, son = max(0, m.start() - 40), min(len(metin), m.start() + 78)
    return ("…" if bas else "") + " ".join(metin[bas:son].split()) + ("…" if son < len(metin) else ""), m.group(1)


# ---------------- firma önerisi ----------------
def oneriler_hesapla(proje_id: int, n: int = ONERI_N, kalem_id: int | None = None) -> dict:
    """Firma önerisi. proje.ai'de model sonucu varsa onun yetenek, terim ve sertifikaları (kaynak 'ai'), yoksa kural
    çıkarımı (kaynak 'kural'); projenin kalemleri terimlere eklenir. kalem_id verilirse yalnız o kalemin işine bakılır
    (kalemden yetenek çıkmazsa projenin tamamına). Yalnız okur, kaydetmez."""
    with V.baglan() as c:
        p = V.satir(c.execute("select id, sahip_tur, sahip_id, baslik, aciklama, ai from proje where id=?",
                              (proje_id,)).fetchone())
        if p is None:
            return {"oneriler": [], "kaynak": "kural"}
        kalemler = [dict(r) for r in c.execute("select id, ad, malzeme, aciklama from kalem where proje_id=? "
                                               "order by sira, id", (proje_id,))]
        profiller = {r["firma_anahtar"]: dict(r) for r in c.execute(
            "select firma_anahtar, urunler, malzemeler, kapasite, sorumlu_eposta from firma_profil")}
        hesaplar = {r[0] for r in c.execute("select firma_anahtar from firma_hesap where aktif=1")}
        davetliler = {r[0] for r in c.execute("select firma_anahtar from davet where proje_id=? and durum!='geri_alindi'",
                                              (proje_id,))}
        sahip = c.execute("select firma_anahtar from firma_hesap where id=?", (p["sahip_id"],)).fetchone() \
            if p["sahip_tur"] == "firma" else None
    ihtiyac = _kalem_ihtiyaci(p, kalemler, kalem_id) or _ihtiyac(p, kalemler)
    yakin = _anlam_yakin(p, kalemler, kalem_id)
    oneriler = _puanla(ihtiyac, profiller, hesaplar, davetliler, sahip[0] if sahip else None, yakin)
    secilen = _ai_sec(p, [k for k in kalemler if kalem_id is None or k["id"] == kalem_id] or kalemler, oneriler, yakin)
    if secilen is not None:
        oneriler, ihtiyac = secilen, {**ihtiyac, "kaynak": "ai"}
    else:
        oneriler = [o for o in oneriler if o["puan"] >= ONERI_ESIK]
    n = max(0, int(n))                                   # davet edilebilen (portal hesabı olan) firma sınırın dışında kalmasın
    return {"oneriler": oneriler[:n] + [o for o in oneriler[n:] if o["hesap_var"]], "kaynak": ihtiyac["kaynak"]}


AI_ADAY, AI_ESIK = 30, 40            # firms sent to the model; below this score a firm is not suggested
_PUAN = {"type": "object", "properties": {"no": {"type": "integer"}, "puan": {"type": "integer"},
         "kalemler": {"type": "array", "items": {"type": "integer"}}, "neden": {"type": "string"}}, "required": ["no", "puan", "kalemler", "neden"]}
SEMA_SEC = {"type": "object", "properties": {"firmalar": {"type": "array", "items": _PUAN}}, "required": ["firmalar"]}


def _anlam_yakin(p: dict, kalemler: list, kalem_id: int | None) -> list:
    """Anahtar kelimesi tutmasa da işi talebe anlamca yakın firmalar (en çok 12)."""
    k = [x for x in kalemler if kalem_id is None or x["id"] == kalem_id]
    try:
        return [a for a, _ in V.M._vektor.firma_ara(_duz_metin(p if kalem_id is None else {}, k)[:1000], 12)]
    except Exception as e:
        print(f"sp_ai: anlam araması: {type(e).__name__}")
        return []


def _ai_sec(p: dict, kalemler: list, aday: list, yakin: list) -> list | None:
    """Kuralların ve anlam aramasının bulduğu firmaları yapay zekâ talebe göre puanlar. Cevap yoksa None (kural sırası kalır)."""
    F = _firmalar()
    ilk = [o for o in aday if o["puan"] >= ONERI_ESIK]
    al = {o["anahtar"]: o for o in ilk[:AI_ADAY - 8]}
    al.update({o["anahtar"]: o for o in aday if o["anahtar"] in yakin[:8]})
    al.update({o["anahtar"]: o for o in ilk if o["hesap_var"] and len(al) < AI_ADAY + 10})   # firms that can be invited are always judged
    l = [o for o in al.values() if o["anahtar"] in F]
    if not l:
        return None

    def satir(i, o):
        f = F[o["anahtar"]]
        return (f"{i}. Alanları: {', '.join((list(f.get('alanlar') or ()) + list(f.get('sektorler') or ()))[:6]) or 'kayıtlı değil'}. "
                f"Tanıtımı: {_yazi(f.get('aciklama'), 450) or 'yok'}. Belgeleri: {', '.join(list(f.get('sertifikalar') or ())[:5]) or 'bilinmiyor'}."
                + (f" Kayıtlardan: {'; '.join(o['nedenler'][:4])}." if o["nedenler"] else ""))
    kl = kalemler[:KALEM_SINIR]
    istem = (f"TALEP:\n{_yazi(p.get('baslik'), 200)}\n{_yazi(p.get('aciklama'), 1800)}\n\nKALEMLER:\n"
             + ("\n".join(f"{i}. {_yazi(' '.join(str(x) for x in (k.get('ad'), k.get('malzeme'), k.get('aciklama')) if x), 220)}" for i, k in enumerate(kl, 1)) or "yok")
             + "\n\nFİRMALAR:\n" + "\n".join(satir(i, o) for i, o in enumerate(l, 1)))
    try:
        s = V.M._cv._sor(
            "Sen OSTİM'de bir siparişi üretici firmalara dağıtan teknik satın alma uzmanısın. Her firmaya bu talebin işini yapabilme puanı ver (0-100). Ölçü: "
            "90-100 asıl işi tam bu ve kaydında kanıtı var; 70-89 asıl işi bu türden; 40-69 işin bir bölümünü yapabilir; 0-39 uymuyor. Yalnız firmanın kaydına "
            "dayan, benzer kelime yetmez, uydurma. kalemler: firmanın yapabileceği kalem numaraları. Talepte belge isteniyorsa belgesi olana daha yüksek puan ver. "
            "neden: en çok 15 kelimelik bir cümle. Her firmaya puan ver.", _ostimai_sil(istem), SEMA_SEC, 3800)
    except Exception as e:
        print(f"sp_ai: firma seçimi: {type(e).__name__}: {e}")
        return None
    puan = {}
    for x in (s or {}).get("firmalar") or ():
        try:
            no = int(x["no"]) - 1
            if 0 <= no < len(l) and no not in puan:
                puan[no] = (max(0, min(100, int(x["puan"]))), x)
        except (KeyError, TypeError, ValueError):
            continue
    if not puan:
        return None
    out = []
    for i, o in enumerate(l):
        if i not in puan:
            continue
        n, x = puan[i]
        ad = [kl[k - 1]["ad"] for k in x.get("kalemler") or () if isinstance(k, int) and 0 < k <= len(kl)] if len(kl) > 1 else []
        n = min(100, round(n * (0.5 if o["risk"] else 1) * o["carpan"]))      # bankruptcy notice and firm record still count
        if n < AI_ESIK:
            continue
        neden = [_yazi(x.get("neden"), 180)] if x.get("neden") else []
        neden += ["Yapabileceği kalemler: " + ", ".join(dict.fromkeys(ad))[:200]] if ad else []
        out.append({**o, "puan": n, "nedenler": neden + o["nedenler"]})
    out.sort(key=lambda o: (-o["puan"], not o["hesap_var"], V.M._tr_sira(o["ad"])))
    return out


def _ihtiyac(p: dict, kalemler: list) -> dict:
    ai = _ai_json(p.get("ai"))
    sonuc = ai["sonuc"]
    kural = ai["kural"] or kural_cikar(_duz_metin(p, kalemler))
    kalem_terim = [x for k in kalemler for x in (k.get("ad"), k.get("malzeme")) if x]
    if sonuc:
        surec = [s for k in sonuc.get("kalemler") or () if isinstance(k, dict) for s in k.get("surecler") or ()]
        return {"kaynak": "ai", "yetenekler": list(sonuc.get("yetenekler") or kural["yetenekler"]),
                "terimler": _liste(list(sonuc.get("arama_terimleri") or []) + kalem_terim + surec, 80),
                "sertifikalar": _liste(list(sonuc.get("sertifikalar") or []) + kural["sertifikalar"], 60)}
    return {"kaynak": "kural", "yetenekler": kural["yetenekler"],
            "terimler": _liste(kural["arama_terimleri"] + kalem_terim, 80), "sertifikalar": kural["sertifikalar"]}


def _kalem_ihtiyaci(p: dict, kalemler: list, kalem_id: int | None) -> dict | None:
    """Tek kalemin ihtiyacı: kalem metni ve modelin o kaleme yazdığı süreçler. Yetenek çıkmazsa None."""
    k = next((k for k in kalemler if k["id"] == kalem_id), None)
    if not k:
        return None
    sonuc = _ai_json(p.get("ai"))["sonuc"] or {}
    surec = [s for x in sonuc.get("kalemler") or () if isinstance(x, dict) and V.katla(x.get("ad")) == V.katla(k["ad"])
             for s in x.get("surecler") or ()]
    kural = kural_cikar(" . ".join([k["ad"], k["malzeme"], k["aciklama"], *map(str, surec)]))
    if not kural["yetenekler"]:
        return None
    return {"kaynak": "kural", "yetenekler": kural["yetenekler"], "sertifikalar": kural["sertifikalar"],
            "terimler": _liste(kural["arama_terimleri"] + [k["ad"], k["malzeme"]] + surec, 80)}


def _puanla(ih: dict, profiller: dict, hesaplar: set, davetliler: set, sahip: str | None, yakin: list = ()) -> list:
    """Puan: ana işi (firma adı ya da sektörü istenen yetenek) +3; istenen iş için sitede ayrı sayfa +1 (her terim, en çok
    +3); panel profili +4; yetenek kesişimi +3 (her biri, en çok +6); faaliyet alanı/sektör/küme +2; sitede
    terim 1 sayfa +1, ≥2 sayfa +2; istenen sertifika +2 (her biri); ad/tanıtım +1. Risk kaydı puanı yarıya indirir.
    Puanı ≥3 olanlar puana, eşitse işe yakınlığa (ana iş + site sayfaları), sonra hesabı olana göre sıralanır."""
    F = _firmalar()
    if not F:
        return []
    metinler = _firma_metinleri(F)
    kelimeler = _kelimeler(ih["terimler"])
    desen = _desen(kelimeler)
    yetenek = {V.katla(y) for y in ih["yetenekler"]}
    sertifika = {V.katla(s) for s in ih["sertifikalar"]}
    site = site_ara(ih["terimler"]) if kelimeler else {}
    ana_re = {y: V.M._firma._YETENEK_RE[y] for y in ih["yetenekler"] if y in V.M._firma._YETENEK_RE and y not in YAYGIN_YETENEK}
    out = []
    for a, f in F.items():
        if a == sahip:
            continue
        m, pr = metinler[a], profiller.get(a)
        puan, neden, yakinlik = 0, [], 0
        ad_metin = _kucuk(" . ".join([f.get("ad") or "", *(x for x, _ in m["sektor"])]))
        ana = next((y for y, ds in ana_re.items() if any(d.search(ad_metin) for d in ds)), None)
        if ana:
            puan, yakinlik = puan + 3, 3
            neden.append(f"Ana işi: {ana}")
        es = _eslesen(desen, V.katla(" ".join((pr["urunler"], pr["malzemeler"], pr["kapasite"]))), kelimeler) \
            if pr else []
        if es:
            puan += 4
            neden.append("Firma profili: " + ", ".join(es[:3]))
        ortak = [y for k, y in m["yetenek"].items() if k in yetenek]
        if ortak:
            puan += min(6, 3 * len(ortak))
            neden += [f"Yetenek: {y}" for y in ortak]
        alan = _alan_nedenleri(m, desen)
        if alan:
            puan += 2
            yakinlik += len(alan)
            neden += alan
        s = site.get(a)
        if s and s["basliklar"]:
            puan += min(3, len(s["basliklar"]))
            yakinlik += len(s["basliklar"])
            neden.append("Sitesinde ayrı sayfası var: " + ", ".join(s["basliklar"][:3]))
        if s and s["sayfa"]:
            puan += 2 if s["sayfa"] >= 2 else 1
            neden.append(f"Sitesinde geçiyor: {s['terim'] or s['ornek'][:60]} ({s['sayfa']} sayfa)")
        ser = [x for k, x in m["sertifika"].items() if k in sertifika]
        if ser:
            puan += 2 * len(ser)
            neden += [f"Sertifika: {x}" for x in ser]
        es = _eslesen(desen, m["tanitim"], kelimeler)
        if es:
            puan += 1
            neden.append("Tanıtımında geçiyor: " + ", ".join(es[:3]))
        risk = bool(f.get("risk"))
        if risk:
            puan /= 2
        carpan = 1.0
        if puan >= ONERI_ESIK or a in yakin:             # firma karnesi: gecikme, sorunlu ürün, devir, müşteri puanı
            try:
                import sp_ek
                carpan, ek_puan, kn = sp_ek.karne_etkisi(a)
            except Exception:
                carpan, ek_puan, kn = 1.0, 0.0, ""
            if kn:
                puan = puan * carpan + ek_puan
                neden.append(kn)
        if puan < ONERI_ESIK and a not in yakin:
            continue
        out.append({"anahtar": a, "ad": f.get("ad") or a, "_yakin": yakinlik, "carpan": carpan, "puan": int(puan) if float(puan).is_integer() else puan,
                    "nedenler": neden, "risk": risk, "risk_not": (f["risk"][0].get("baslik") or "") if risk else "",
                    "hesap_var": a in hesaplar, "davetli": a in davetliler, "kumeler": m["kumeler"],
                    "logo": f.get("logo") or "", "web": f.get("web") or "",
                    "eposta_var": bool((pr or {}).get("sorumlu_eposta") or f.get("eposta"))})
    out.sort(key=lambda o: (-o["puan"], -o["_yakin"], not o["hesap_var"], V.M._tr_sira(o["ad"])))
    for o in out:
        del o["_yakin"]
    return out


def elle_firma(f: dict, eposta_var: bool) -> dict:
    """Listeye elle eklenen firma, öneri satırı biçiminde (puanı yok)."""
    risk = bool(f.get("risk"))
    return {"anahtar": f["anahtar"], "ad": f.get("ad") or f["anahtar"], "puan": None, "elle": True, "nedenler": [],
            "risk": risk, "risk_not": (f["risk"][0].get("baslik") or "") if risk else "", "hesap_var": False,
            "davetli": False, "kumeler": f.get("kumeler") or [], "logo": f.get("logo") or "", "web": f.get("web") or "",
            "eposta_var": eposta_var}


def _alan_nedenleri(m: dict, desen) -> list:
    if not desen:
        return []
    out = []
    for etiket, liste in (("Faaliyet alanı", m["alan"]), ("Sektör", m["sektor"]), ("Küme", m["kume"])):
        ad = next((ad for ad, k in liste if desen.search(k)), None)
        if ad:
            out.append(f"{etiket}: {ad}")
    return out[:2]


def _firmalar() -> dict:
    try:
        return V.M._index() or {}
    except Exception as e:
        print(f"sp_ai: firma dizini okunamadı: {type(e).__name__}: {e}")
        return {}


def _firma_metinleri(F: dict) -> dict:
    """Firma başına katlanmış metinler; _index() aynı sözlüğü döndükçe bellekten (sözlükler değiştirilmez)."""
    global _FIRMA_ONB
    onb = _FIRMA_ONB
    if onb and onb[0] is F:
        return onb[1]
    kisa = getattr(V.M, "KUME_KISA", {})
    d = {}
    for a, f in F.items():
        kumeler = [kisa.get(k, k) for k in f.get("kumeler") or ()]
        d[a] = {"alan": [(x, V.katla(x)) for x in f.get("alanlar") or ()],
                "sektor": [(x, V.katla(x)) for x in f.get("sektorler") or ()],
                "kume": [(x, V.katla(x)) for x in kumeler], "kumeler": kumeler,
                "tanitim": V.katla(f"{f.get('ad') or ''} {f.get('aciklama') or ''}"),
                "yetenek": {V.katla(y): y for y in f.get("yetenekler") or ()},
                "sertifika": {V.katla(s): s for s in f.get("sertifikalar") or ()}}
    _FIRMA_ONB = (F, d)
    return d


def _kelimeler(terimler) -> dict:
    """Terimlerin anlamlı kelimeleri: {katlanmış: görünen}."""
    out = {}
    for t in terimler:
        for w in re.findall(r"[^\W_]+", str(t)):
            k = V.katla(w)
            if _anlamli(k):
                out.setdefault(k, w)
    return out


def _desen(kelimeler):
    """Katlanmış metinde kelime başı eşleşmesi: ≥4 harf önek (contalar), 3 harf tam kelime."""
    if not kelimeler:
        return None
    parca = [re.escape(k) + ("" if len(k) >= 4 else r"\b") for k in sorted(kelimeler, key=len, reverse=True)]
    return re.compile(r"\b(" + "|".join(parca) + ")")


def _eslesen(desen, metin: str, kelimeler: dict) -> list:
    if not desen or not metin:
        return []
    return [kelimeler[k] for k in dict.fromkeys(desen.findall(metin)) if k in kelimeler]
