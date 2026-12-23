"""Sipariş portalı: iş kuralları (doğrulama, durum geçişleri, paylaştırma, karşılanma, cevap, teklif, mesaj, dosya)
ve uçların döndürdüğü görünümler (ProjeSatir, ProjePanel, TalepDetay, DavetDetay, Adim, izinler).

Fonksiyonlar çağıranın bağlantısıyla çalışır. Bildirim ve canlı akış çağrıları siparis.py'de, commit'ten sonra yapılır.
"""
import json
import math
import re
import uuid
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from fastapi import HTTPException

import sp_veri as V

KAPALI_DURUM = ("reddedildi", "musteri_reddetti", "iptal")
DUZENLEME_DURUM = ("yeni", "incelemede", "firmalara_soruldu")     # inceleme, kalem, davet, reddet
TEKLIF_DURUM = ("incelemede", "firmalara_soruldu")                # teklif bu durumlardan gönderilir
TEKLIF_GORUNUR = ("teklif_musteride", "uretimde", "tamamlandi", "musteri_reddetti")
MUSTERI_IPTAL = ("taslak", "yeni", "incelemede", "firmalara_soruldu")
PANEL_IPTAL_DEGIL = ("taslak", "tamamlandi", "reddedildi", "iptal")
DOSYA_EKLE_DURUM = ("taslak", "yeni", "incelemede")
DOSYA_SIL_DURUM = ("taslak", "yeni")
AI_ZAMAN_ASIMI = 600          # sn; bundan eski 'calisiyor' yarıda kalmış sayılır
DOSYA_SINIR = 15 * 1024 * 1024
DOSYA_ADET = 10
DOSYA_TUR = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "pdf": "application/pdf",
             "stl": "model/stl", "step": "model/step"}
MODEL_SINIR = 50 * 1024 * 1024   # 3B dosyalar (STL, STEP) daha büyük olabilir
UZANTI = {"jpg": ("jpg", "jpeg", "jfif"), "png": ("png",), "webp": ("webp",), "pdf": ("pdf",), "stl": ("stl",),
          "step": ("step", "stp")}
MESAJ_SINIR = 500             # bir kanalda gösterilen son mesaj sayısı


# ---------------- bağlantı ve hata ----------------
@contextmanager
def yaz():
    """Yazma işlemi: baştan yazma kilidi alır; denetleme ile yazma arasına başka yazar giremez."""
    with V.baglan() as c:
        c.execute("begin immediate")
        yield c


def bulunamadi() -> HTTPException:
    return HTTPException(404, "Kayıt bulunamadı.")


def kilitli(mesaj: str = "Teklif müşteriye gitti; cevaplar ve paylar artık değiştirilemez.") -> HTTPException:
    return HTTPException(409, {"kod": "kilitli", "mesaj": mesaj})


# ---------------- girdi okuma ----------------
def tek_satir(s) -> str:
    return " ".join(str(s if s is not None else "").split())


def cok_satir(s) -> str:
    t = str(s if s is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    t = "".join(ch for ch in t if ch in "\n\t" or ch.isprintable())
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def metin(s, en_az: int, en_cok: int, mesaj: str, cok: bool = False) -> str:
    t = cok_satir(s) if cok else tek_satir(s)
    if not en_az <= len(t) <= en_cok:
        raise HTTPException(400, mesaj)
    return t


def evet(s) -> bool:
    return str(s if s is not None else "").strip().lower() in ("1", "true", "on", "evet", "yes")


def sayi_oku(v) -> float | None:
    """35000, '35000', '35.000', '12,5', '1.250.000,75' -> float; okunamazsa None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    else:
        s = str(v).strip().replace(" ", "")
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1:
            s = s.replace(".", "")
        try:
            x = float(s)
        except ValueError:
            return None
    return x if math.isfinite(x) else None


def tam_sayi(v) -> int | None:
    if isinstance(v, bool):
        return None
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def json_liste(ham, mesaj: str) -> list:
    if isinstance(ham, list):
        return ham
    try:
        ls = json.loads(ham) if str(ham or "").strip() else []
    except ValueError:
        raise HTTPException(400, mesaj)
    if not isinstance(ls, list):
        raise HTTPException(400, mesaj)
    return ls


def tarih_araligi(baslangic, bitis) -> tuple[str, str]:
    bit = V.iso_tarih(bitis)
    if not bit:
        raise HTTPException(400, "Bitiş tarihini seç.")
    bugun = V.bugun_iso()
    if bit < bugun:
        raise HTTPException(400, "Bitiş tarihi bugünden önce olamaz.")
    bas = bugun
    if str(baslangic or "").strip():
        bas = V.iso_tarih(baslangic)
        if not bas:
            raise HTTPException(400, "Başlangıç tarihi geçersiz.")
    if bit < bas:
        raise HTTPException(400, "Bitiş tarihi başlangıçtan önce olamaz.")
    return bas, bit


def kalemler_oku(ham, en_az: int) -> list[dict]:
    ls = json_liste(ham, "Kalemler okunamadı.")
    if len(ls) < en_az:
        raise HTTPException(400, "En az bir kalem gir.")
    if len(ls) > 50:
        raise HTTPException(400, "En çok 50 kalem girebilirsin.")
    out = []
    for i, k in enumerate(ls, 1):
        if not isinstance(k, dict):
            raise HTTPException(400, "Kalemler okunamadı.")
        kid = None
        if k.get("id") not in (None, ""):
            kid = tam_sayi(k.get("id"))
            if kid is None:
                raise HTTPException(400, "Kalem listesi okunamadı. Sayfayı yenileyip tekrar dene.")
        miktar = sayi_oku(k.get("miktar"))
        if miktar is None or not 0 < miktar <= 1e9:
            raise HTTPException(400, f"{i}. kalemin miktarı 0'dan büyük olmalı.")
        out.append({
            "id": kid,
            "ad": metin(k.get("ad"), 1, 200, f"{i}. kalemin adını yaz (en çok 200 harf)."),
            "miktar": miktar,
            "birim": metin(tek_satir(k.get("birim")) or "adet", 1, 20, f"{i}. kalemin birimi en çok 20 harf olmalı."),
            "malzeme": metin(k.get("malzeme"), 0, 120, f"{i}. kalemin malzemesi en çok 120 harf olmalı."),
            "aciklama": metin(k.get("aciklama"), 0, 500, f"{i}. kalemin açıklaması en çok 500 harf olmalı.", cok=True),
            "tur": k["tur"] if k.get("tur") in V.IS_TURU else None,
        })
    return out


def talep_oku(baslik, aciklama, kalemler, butce, para_birimi, baslangic, bitis) -> dict:
    t = {"baslik": metin(baslik, 3, 160, "Başlık 3-160 harf olmalı."),
         "aciklama": metin(aciklama, 10, 5000, "Açıklama 10-5000 harf olmalı; ihtiyacını birkaç cümleyle anlat.", cok=True),
         "kalemler": kalemler_oku(kalemler, 0), "butce": None}
    if str(butce if butce is not None else "").strip():
        t["butce"] = sayi_oku(butce)
        if t["butce"] is None or not 0 <= t["butce"] <= 1e12:
            raise HTTPException(400, "Bütçe geçerli bir tutar olmalı (boş da bırakabilirsin).")
    t["para_birimi"] = str(para_birimi or "").strip().upper() or "TRY"
    if t["para_birimi"] not in V.PARA_BIRIMI:
        raise HTTPException(400, "Para birimi TRY, USD ya da EUR olmalı.")
    t["baslangic"], t["bitis"] = tarih_araligi(baslangic, bitis)
    return t


# ---------------- proje, sahip, firma ----------------
def proje_al(c, pid) -> dict | None:
    return V.satir(c.execute("select * from proje where id=?", (pid,)).fetchone())


def proje_ozet(pr: dict) -> dict:
    """olay() yükündeki proje (bütçe ve sahip yok)."""
    return {"id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"], "bitis": pr["bitis"]}


def panel_proje(c, pid) -> dict:
    pr = proje_al(c, pid)
    if not pr or pr["durum"] == "taslak":
        raise bulunamadi()
    return pr


def sahip_mi(pr: dict, kim: dict) -> bool:
    return pr["sahip_tur"] == kim["tur"] and pr["sahip_id"] == kim["id"]


def talep_al(c, pid, kim: dict) -> dict:
    pr = proje_al(c, pid)
    if not pr or not sahip_mi(pr, kim):
        raise bulunamadi()
    return pr


def davet_satir(c, did) -> dict | None:
    return V.satir(c.execute("select * from davet where id=?", (did,)).fetchone())


def panel_davet(c, did) -> tuple[dict, dict]:
    d = davet_satir(c, did)
    pr = proje_al(c, d["proje_id"]) if d else None
    if not pr or pr["durum"] == "taslak":
        raise bulunamadi()
    return d, pr


def davet_al(c, did, kim: dict) -> tuple[dict, dict]:
    """Firmanın kendi, geri alınmamış daveti; değilse 404."""
    d = davet_satir(c, did)
    if not d or kim["tur"] != "firma" or d["firma_anahtar"] != kim["firma_anahtar"] or d["durum"] == "geri_alindi":
        raise bulunamadi()
    pr = proje_al(c, d["proje_id"])
    if not pr or pr["durum"] == "taslak":
        raise bulunamadi()
    return d, pr


def aktif_hesaplar(c) -> set:
    return {r[0] for r in c.execute("select firma_anahtar from firma_hesap where aktif=1")}


def hesap_gerek(c, firmalar: list[tuple[str, str]]) -> None:
    """Portal hesabı olmayan firma konsorsiyuma giremez: davet, yedek çağrısı ve bildirim gitmez."""
    hesaplar = aktif_hesaplar(c)
    yok = [ad for a, ad in firmalar if a not in hesaplar]
    if yok:
        raise HTTPException(409, f"{', '.join(yok[:3])}{' ve ötekiler' if len(yok) > 3 else ''}: portal hesabı yok. "
                                 "Önce \"Hesap aç\" düğmesiyle hesabını aç.")


def firma_eposta(c, anahtar: str, F: dict | None = None) -> str:
    """Firmaya giden e-posta: profildeki sorumlu, yoksa firma dizinindeki adres."""
    r = c.execute("select sorumlu_eposta from firma_profil where firma_anahtar=?", (anahtar,)).fetchone()
    e = (r[0] if r else "") or ((F if F is not None else V.M._index()).get(anahtar) or {}).get("eposta") or ""
    e = e.strip().lower()
    return e if len(e) <= 120 and V.M.EPOSTA_RE.fullmatch(e) else ""


def sahip_kisa(c, pr: dict) -> dict:
    if pr["sahip_tur"] == "musteri":
        r = c.execute("select unvan, ad, soyad from musteri where id=?", (pr["sahip_id"],)).fetchone()
        return {"tur": "musteri", "ad": f"{r['ad']} {r['soyad']}" if r else "", "unvan": r["unvan"] if r else ""}
    r = c.execute("select firma_ad from firma_hesap where id=?", (pr["sahip_id"],)).fetchone()
    return {"tur": "firma", "ad": r["firma_ad"] if r else "", "unvan": r["firma_ad"] if r else ""}


def sahip_bilgi(c, pr: dict, F: dict | None = None) -> dict:
    """Panel görünümü ve bildirim alıcısı için proje sahibi (alici dahil)."""
    sid = pr["sahip_id"]
    if pr["sahip_tur"] == "musteri":
        r = V.satir(c.execute("select unvan, ad, soyad, eposta, telefon, adres, vergi_no from musteri where id=?",
                              (sid,)).fetchone()) or {}
        return {"tur": "musteri", "id": sid, "ad": f"{r.get('ad', '')} {r.get('soyad', '')}".strip(),
                "unvan": r.get("unvan", ""), "eposta": r.get("eposta", ""), "telefon": r.get("telefon", ""),
                "adres": r.get("adres", ""), "vergi_no": r.get("vergi_no", ""), "alici": f"musteri:{sid}"}
    h = V.satir(c.execute("select firma_anahtar, firma_ad from firma_hesap where id=?", (sid,)).fetchone()) or {}
    anahtar = h.get("firma_anahtar", "")
    F = F if F is not None else V.M._index()
    f = F.get(anahtar) or {}
    p = c.execute("select sorumlu_telefon from firma_profil where firma_anahtar=?", (anahtar,)).fetchone()
    return {"tur": "firma", "id": sid, "ad": h.get("firma_ad", ""), "unvan": h.get("firma_ad", ""),
            "eposta": firma_eposta(c, anahtar, F), "telefon": (p[0] if p else "") or f.get("telefon") or "",
            "adres": f.get("adres") or "", "vergi_no": "", "alici": f"firma:{anahtar}"}


def sahip_firma_anahtari(c, pr: dict) -> str:
    if pr["sahip_tur"] != "firma":
        return ""
    r = c.execute("select firma_anahtar from firma_hesap where id=?", (pr["sahip_id"],)).fetchone()
    return r[0] if r else ""


# ---------------- kalemler ----------------
def kalem_nesne(r) -> dict:
    return {"id": r["id"], "sira": r["sira"], "ad": r["ad"], "miktar": r["miktar"], "birim": r["birim"],
            "malzeme": r["malzeme"], "aciklama": r["aciklama"], "tur": r["tur"]}


def kalem_listesi(c, pid) -> list[dict]:
    return [kalem_nesne(r) for r in c.execute("select * from kalem where proje_id=? order by sira, id", (pid,))]


def _kalem_ekle(c, pid, sira: int, k: dict) -> None:
    c.execute("insert into kalem(proje_id, sira, ad, miktar, birim, malzeme, aciklama, tur) values (?,?,?,?,?,?,?,?)",
              (pid, sira, k["ad"], k["miktar"], k["birim"], k["malzeme"], k["aciklama"], k.get("tur") or "urun"))


def _paylari_kirp(c, kid: int, miktar: float) -> None:
    """Kalem miktarı düşünce pay toplamını miktara indirir; ucuz ve erken teslim eden payını korur."""
    kalan = miktar
    for r in c.execute("select dk.davet_id, dk.atanan from davet_kalem dk join davet d on d.id=dk.davet_id "
                       "where dk.kalem_id=? and dk.atanan>0 order by dk.birim_fiyat, dk.teslim, d.cevap_tarih, d.id",
                       (kid,)).fetchall():
        yeni = min(r["atanan"], max(kalan, 0))
        if yeni != r["atanan"]:
            c.execute("update davet_kalem set atanan=? where davet_id=? and kalem_id=?", (yeni, r["davet_id"], kid))
        kalan -= yeni


def kalemleri_kaydet(c, pr: dict, ls: list[dict]) -> None:
    """Panel: id'li kalem güncellenir, id'siz eklenir, listede olmayan silinir."""
    if pr["durum"] not in DUZENLEME_DURUM:
        raise HTTPException(409, "Bu aşamada kalemler değiştirilemez.")
    pid = pr["id"]
    eski = {r["id"]: dict(r) for r in c.execute("select * from kalem where proje_id=?", (pid,))}
    ids = [k["id"] for k in ls if k["id"] is not None]
    if len(ids) != len(set(ids)) or any(i not in eski for i in ids):
        raise HTTPException(400, "Kalem listesi güncel değil. Sayfayı yenileyip tekrar dene.")
    for kid in set(eski) - set(ids):
        if c.execute("select 1 from davet_kalem dk join davet d on d.id=dk.davet_id where dk.kalem_id=? and dk.adet>0 "
                     "and d.durum!='geri_alindi'", (kid,)).fetchone():
            raise HTTPException(409, f"“{eski[kid]['ad']}” kalemine firma cevabı var; silinemez.")
        c.execute("delete from kalem where id=?", (kid,))
    for sira, k in enumerate(ls):
        if k["id"] is None:
            _kalem_ekle(c, pid, sira, k)
            continue
        c.execute("update kalem set sira=?, ad=?, miktar=?, birim=?, malzeme=?, aciklama=?, tur=coalesce(?,tur) where id=?",
                  (sira, k["ad"], k["miktar"], k["birim"], k["malzeme"], k["aciklama"], k["tur"], k["id"]))
        if k["miktar"] < eski[k["id"]]["miktar"]:
            _paylari_kirp(c, k["id"], k["miktar"])
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pid))


# ---------------- talep (müşteri) ----------------
def talep_olustur(c, kim: dict, t: dict) -> int:
    simdi = V.simdi()
    pid = c.execute("insert into proje(sahip_tur, sahip_id, baslik, aciklama, butce, para_birimi, baslangic, bitis, durum, "
                    "olusturma, guncelleme) values (?,?,?,?,?,?,?,?,'taslak',?,?)",
                    (kim["tur"], kim["id"], t["baslik"], t["aciklama"], t["butce"], t["para_birimi"], t["baslangic"],
                     t["bitis"], simdi, simdi)).lastrowid
    V.kod_ver(c, pid)
    for sira, k in enumerate(t["kalemler"]):
        _kalem_ekle(c, pid, sira, k)
    return pid


def talep_guncelle(c, pr: dict, t: dict) -> None:
    if pr["durum"] != "taslak":
        raise HTTPException(409, "Gönderilen talep değiştirilemez. Değişiklik için OSTİM'e mesaj yaz.")
    c.execute("update proje set baslik=?, aciklama=?, butce=?, para_birimi=?, baslangic=?, bitis=?, guncelleme=? where id=?",
              (t["baslik"], t["aciklama"], t["butce"], t["para_birimi"], t["baslangic"], t["bitis"], V.simdi(), pr["id"]))
    c.execute("delete from kalem where proje_id=?", (pr["id"],))
    for sira, k in enumerate(t["kalemler"]):
        _kalem_ekle(c, pr["id"], sira, k)


def talep_gonder(c, pr: dict) -> None:
    if pr["durum"] != "taslak":
        raise HTTPException(409, "Talep zaten gönderildi.")
    tarih_araligi(pr["baslangic"], pr["bitis"])
    simdi = V.simdi()
    c.execute("update proje set durum='yeni', gonderim=?, guncelleme=? where id=?", (simdi, simdi, pr["id"]))


def talep_iptal(c, pr: dict) -> None:
    if pr["durum"] not in MUSTERI_IPTAL:
        raise HTTPException(409, "Bu aşamada talep iptal edilemez. OSTİM'e mesaj yaz.")
    c.execute("update proje set durum='iptal', guncelleme=? where id=?", (V.simdi(), pr["id"]))


def talep_karar(c, pr: dict, karar: str, notu: str, kalan: str = "") -> None:
    """kalan: teklif talebin bir bölümünü karşılıyorsa müşteri eksik kalan için de teklif istiyor mu (1/0)."""
    if pr["durum"] != "teklif_musteride":
        raise HTTPException(409, "Bu talepte karar bekleyen bir teklif yok.")
    if karar not in ("onay", "ret"):
        raise HTTPException(400, "Teklifi onayla ya da reddet.")
    simdi = V.simdi()
    c.execute("update proje set durum=?, karar=?, karar_tarih=?, karar_not=?, guncelleme=? where id=?",
              ("uretimde" if karar == "onay" else "musteri_reddetti", karar, simdi, notu, simdi, pr["id"]))
    if karar == "onay" and str(kalan or "").strip() and not pay_ozet(pay_yukle(c, pr["id"]))["tam"]:
        c.execute("update proje set kalan_istek=? where id=?", (int(evet(kalan)), pr["id"]))
    c.execute("update teklif_gecmis set karar=?, karar_tarih=?, karar_not=? "
              "where id=(select max(id) from teklif_gecmis where proje_id=?)", (karar, simdi, notu, pr["id"]))


# ---------------- panel durum işlemleri ----------------
PANEL_ISLEM = {
    "reddet": (DUZENLEME_DURUM, "reddedildi"),
    "iptal": (tuple(d for d in V.PROJE_DURUM if d not in PANEL_IPTAL_DEGIL), "iptal"),
    "tamamla": (("uretimde",), "tamamlandi"),
    "yeniden": (("teklif_musteride", "musteri_reddetti"), "firmalara_soruldu"),
    "uretime_al": (("tamamlandi",), "uretimde"),
}


def panel_durum_degistir(c, pr: dict, islem: str, notu: str) -> None:
    if islem not in PANEL_ISLEM:
        raise HTTPException(400, "Geçersiz işlem.")
    kaynak, hedef = PANEL_ISLEM[islem]
    if pr["durum"] not in kaynak:
        raise HTTPException(409, f"Bu işlem “{V.PROJE_DURUM.get(pr['durum'], pr['durum'])}” durumundaki projede yapılamaz.")
    if islem == "tamamla" and c.execute("select 1 from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id where s.proje_id=? "
                                        "and s.iptal=0 and t.durum='acik'", (pr["id"],)).fetchone():
        raise HTTPException(409, "Müşterinin bildirdiği teslimat sorunu karar bekliyor. Önce Üretim sekmesinde onu çöz.")
    simdi = V.simdi()
    if islem in ("reddet", "iptal"):
        c.execute("update proje set durum=?, red_not=?, guncelleme=? where id=?", (hedef, notu, simdi, pr["id"]))
    elif islem == "yeniden":
        c.execute("update proje set durum=?, teklif_tutar=null, teklif_maliyet=null, teklif_teslim=null, teklif_not='', "
                  "teklif_tarih=null, karar='', karar_tarih=null, karar_not='', guncelleme=? where id=?",
                  (hedef, simdi, pr["id"]))
    else:
        c.execute("update proje set durum=?, guncelleme=? where id=?", (hedef, simdi, pr["id"]))
    if pr["durum"] == "uretimde":
        import sp_yedek
        sp_yedek.proje_kapandi(c, pr["id"])


def durum_firmalari(c, pid, sadece_payli: bool) -> list[str]:
    """Durum bildirimi gidecek firmalar: tamamlamada payı olanlar, diğerlerinde geri alınmamış davetliler."""
    if sadece_payli:
        sql = ("select distinct d.firma_anahtar from davet d join davet_kalem dk on dk.davet_id=d.id "
               "where d.proje_id=? and d.durum='kabul' and dk.atanan>0")
    else:
        sql = "select firma_anahtar from davet where proje_id=? and durum!='geri_alindi'"
    return [r[0] for r in c.execute(sql, (pid,))]


# ---------------- paylaştırma ve karşılanma ----------------
def pay_yukle(c, pid) -> dict:
    davetler = [dict(r) for r in c.execute("select * from davet where proje_id=? order by id", (pid,))]
    for i, d in enumerate(davetler, 1):
        d["sira"] = i
    hucre = {(r["davet_id"], r["kalem_id"]): dict(r) for r in c.execute(
        "select dk.* from davet_kalem dk join davet d on d.id=dk.davet_id where d.proje_id=?", (pid,))}
    return {"kalemler": kalem_listesi(c, pid), "davetler": davetler, "hucre": hucre}


def pay_ozet(p: dict) -> dict:
    """Karşılanma (kalem başına), maliyet, hesaplanan teslim, firma sayısı, tam, karşılanabilir, oran."""
    kabul = [d for d in p["davetler"] if d["durum"] == "kabul"]
    kars, maliyet, teslim, payli = [], 0.0, None, set()
    for k in p["kalemler"]:
        atanan = teklif_edilen = 0.0
        paylar = []
        for d in kabul:
            h = p["hucre"].get((d["id"], k["id"]))
            if not h:
                continue
            teklif_edilen += h["adet"] or 0
            if h["atanan"] > 0:
                atanan += h["atanan"]
                maliyet += h["atanan"] * (h["birim_fiyat"] or 0)
                payli.add(d["id"])
                if h["teslim"] and (teslim is None or h["teslim"] > teslim):
                    teslim = h["teslim"]
                paylar.append({"davet_id": d["id"], "ad": d["firma_ad"], "atanan": h["atanan"], "sira": d["sira"]})
        kars.append({"kalem_id": k["id"], "ad": k["ad"], "birim": k["birim"], "miktar": k["miktar"], "atanan": atanan,
                     "acik": max(k["miktar"] - atanan, 0), "teklif_edilen": teklif_edilen, "paylar": paylar})
    toplam = sum(k["miktar"] for k in kars)
    return {"karsilanma": kars, "maliyet": round(maliyet, 2), "teslim_hesap": teslim, "firma_sayisi": len(payli),
            "tam": bool(kars) and all(k["acik"] <= 1e-9 for k in kars),
            "karsilanabilir": bool(kars) and all(k["teklif_edilen"] >= k["miktar"] for k in kars),
            "oran": sum(min(k["atanan"], k["miktar"]) for k in kars) / toplam if toplam else 0}


def kapsam(o: dict) -> list[dict]:
    """Kalem başına istenen, verilen ve eksik miktar (firma adı yok; müşteri de görür)."""
    return [{"kalem_id": k["kalem_id"], "ad": k["ad"], "birim": k["birim"], "miktar": k["miktar"],
             "verilen": min(k["atanan"], k["miktar"]), "eksik": k["acik"] if k["acik"] > 1e-9 else 0} for k in o["karsilanma"]]


def eksik_metni(ks: list[dict]) -> str:
    return ", ".join(f"{V.sayi_tr(k['eksik'])} {k['birim']} {k['ad']}" for k in ks if k["eksik"])


def kalan_projesi(c, pid) -> dict | None:
    """Eksik kalan miktar için açılmış, hâlâ geçerli talep."""
    return V.satir(c.execute("select id, kod, baslik, durum from proje where kaynak_id=? and durum not in ('iptal','reddedildi') "
                             "order by id desc limit 1", (pid,)).fetchone())


def kaynak_projesi(c, pr: dict) -> dict | None:
    return V.satir(c.execute("select id, kod, baslik, durum from proje where id=?", (pr["kaynak_id"],)).fetchone()) \
        if pr["kaynak_id"] else None


def kalan_ac(c, pr: dict) -> int:
    """Onaylanan kısmi teklifte eksik kalan miktarı yeni talep yapar; OSTİM firmalara yeniden sorup ikinci teklifi verir."""
    if pr["durum"] not in ("uretimde", "tamamlandi"):
        raise HTTPException(409, "Kalan miktar, müşteri bu teklifi onayladıktan sonra yeniden teklife çıkarılır.")
    var = kalan_projesi(c, pr["id"])
    if var:
        raise HTTPException(409, f"Kalan miktar için {var['kod']} zaten açıldı.")
    eksik = {k["kalem_id"]: k["eksik"] for k in kapsam(pay_ozet(pay_yukle(c, pr["id"]))) if k["eksik"]}
    if not eksik:
        raise HTTPException(409, "Eksik kalan miktar yok.")
    simdi, bugun = V.simdi(), V.bugun_iso()
    bitis = pr["bitis"] if pr["bitis"] and pr["bitis"] > bugun else V.gun_ekle(gun=30)
    yeni = c.execute("insert into proje(sahip_tur, sahip_id, baslik, aciklama, para_birimi, baslangic, bitis, durum, olusturma, "
                     "guncelleme, gonderim, kaynak_id, kalite, kalite_kapi) values (?,?,?,?,?,?,?,'incelemede',?,?,?,?,?,?)",
                     (pr["sahip_tur"], pr["sahip_id"], f"{pr['baslik'][:140]} (kalan miktar)", pr["aciklama"], pr["para_birimi"],
                      bugun, bitis, simdi, simdi, simdi, pr["id"], pr.get("kalite") or "", pr.get("kalite_kapi"))).lastrowid
    V.kod_ver(c, yeni)
    for sira, k in enumerate(x for x in kalem_listesi(c, pr["id"]) if x["id"] in eksik):
        _kalem_ekle(c, yeni, sira, {**k, "miktar": eksik[k["id"]]})
    c.execute("insert into dosya(proje_id, yukleyen_tur, yukleyen_id, ad, mime, boyut, yol, firmaya_acik, olusturma) "
              "select ?, yukleyen_tur, yukleyen_id, ad, mime, boyut, yol, firmaya_acik, ? from dosya where proje_id=?",
              (yeni, simdi, pr["id"]))
    c.execute("update proje set guncelleme=? where id=?", (simdi, pr["id"]))
    return yeni


def oneri_uygula(c, pr: dict) -> None:
    """Önerilen dağılım: her kalemde kabul edenler birim fiyat, teslim ve cevap sırasıyla, kalan miktara kadar."""
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        raise kilitli()
    p = pay_yukle(c, pr["id"])
    c.execute("update davet_kalem set atanan=0 where davet_id in (select id from davet where proje_id=?)", (pr["id"],))
    kabul = [d for d in p["davetler"] if d["durum"] == "kabul"]
    for k in p["kalemler"]:
        adaylar = []
        for d in kabul:
            h = p["hucre"].get((d["id"], k["id"]))
            if h and (h["adet"] or 0) > 0:
                adaylar.append((h["birim_fiyat"] if h["birim_fiyat"] is not None else math.inf, h["teslim"] or "9999-12-31",
                                d["cevap_tarih"] or math.inf, d["id"], h["adet"]))
        kalan = k["miktar"]
        for *_, did, adet in sorted(adaylar):
            if kalan <= 0:
                break
            ver = min(adet, kalan)
            c.execute("update davet_kalem set atanan=? where davet_id=? and kalem_id=?", (ver, did, k["id"]))
            kalan -= ver
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pr["id"]))


def atamalari_yaz(c, pr: dict, ham) -> None:
    """Elle pay: [{davet_id, kalem_id, atanan}]; 0 ≤ atanan ≤ firmanın adedi, kalem başına toplam ≤ miktar."""
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        raise kilitli()
    p = pay_yukle(c, pr["id"])
    davetler = {d["id"]: d for d in p["davetler"]}
    kalemler = {k["id"]: k for k in p["kalemler"]}
    for a in json_liste(ham, "Paylar okunamadı."):
        if not isinstance(a, dict):
            raise HTTPException(400, "Paylar okunamadı.")
        d, k = davetler.get(tam_sayi(a.get("davet_id"))), kalemler.get(tam_sayi(a.get("kalem_id")))
        x = sayi_oku(a.get("atanan"))
        if not d or not k:
            raise HTTPException(400, "Pay listesi güncel değil. Sayfayı yenileyip tekrar dene.")
        if x is None or x < 0:
            raise HTTPException(400, f"{d['firma_ad']} için “{k['ad']}” payı geçerli bir sayı olmalı.")
        h = p["hucre"].get((d["id"], k["id"]))
        if x > 0 and d["durum"] != "kabul":
            raise HTTPException(400, f"{d['firma_ad']} “Varım” demedi; pay verilemez.")
        adet = (h["adet"] or 0) if h else 0
        if x > adet:
            raise HTTPException(400, f"{d['firma_ad']} için “{k['ad']}” payı, firmanın verdiği adetten "
                                     f"({V.sayi_tr(adet)}) büyük olamaz.")
        if h:
            h["atanan"] = x
            c.execute("update davet_kalem set atanan=? where davet_id=? and kalem_id=?", (x, d["id"], k["id"]))
    for k in p["kalemler"]:
        toplam = sum(h["atanan"] for (did, kid), h in p["hucre"].items()
                     if kid == k["id"] and davetler[did]["durum"] == "kabul")
        if toplam > k["miktar"] + 1e-9:
            raise HTTPException(400, f"“{k['ad']}” kaleminde payların toplamı istenen miktarı "
                                     f"({V.sayi_tr(k['miktar'])} {k['birim']}) aşıyor.")
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pr["id"]))


# ---------------- davet ve firma cevabı ----------------
def davet_et(c, pr: dict, F: dict, firmalar, cevap_son, notu, eden: str) -> list[int]:
    """Yeni davet açar; geri alınmış ya da süresi dolmuş daveti yeniden 'bekliyor' yapar. Eklenen davet id'leri."""
    if pr["durum"] not in DUZENLEME_DURUM:
        raise HTTPException(409, "Bu aşamada firma davet edilemez.")
    pid = pr["id"]
    if not c.execute("select 1 from kalem where proje_id=? limit 1", (pid,)).fetchone():
        raise HTTPException(400, "Önce kalemleri gir; firmalar kalem başına cevap verir.")
    anahtarlar = list(dict.fromkeys(tek_satir(a) for a in json_liste(firmalar, "Firma listesi okunamadı.") if tek_satir(a)))
    if not anahtarlar:
        raise HTTPException(400, "En az bir firma seç.")
    if len(anahtarlar) > 50:
        raise HTTPException(400, "Bir seferde en çok 50 firma davet edilebilir.")
    son = V.iso_tarih(cevap_son) if str(cevap_son or "").strip() else V.gun_ekle(gun=3)
    if not son:
        raise HTTPException(400, "Cevap son tarihi geçersiz.")
    if son < V.bugun_iso():
        raise HTTPException(400, "Cevap son tarihi bugünden önce olamaz.")
    notu = metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    sahip = sahip_firma_anahtari(c, pr)
    for a in anahtarlar:
        if a not in F:
            raise HTTPException(404, "Firma bulunamadı.")
        if a == sahip:
            raise HTTPException(400, "Projenin sahibi firma bu projeye davet edilemez.")
    hesap_gerek(c, [(a, F[a]["ad"]) for a in anahtarlar])
    simdi, eklenen = V.simdi(), []
    for a in anahtarlar:
        d = c.execute("select id, durum from davet where proje_id=? and firma_anahtar=?", (pid, a)).fetchone()
        if d and d["durum"] not in ("geri_alindi", "suresi_doldu"):
            continue
        if d:
            c.execute("delete from davet_kalem where davet_id=?", (d["id"],))
            c.execute("update davet set durum='bekliyor', firma_ad=?, cevap_son=?, notu=?, davet_eden=?, ret_sebep='', "
                      "cevap_giren='', cevap_tarih=null, davet_z=? where id=?", (F[a]["ad"], son, notu, eden, simdi, d["id"]))
            c.execute("delete from davet_sira where davet_id=?", (d["id"],))
            c.execute("delete from uyari_izi where anahtar in (?,?)", (f"davet:{d['id']}:24s", f"davet:{d['id']}:gecti"))
            c.execute("delete from davet_sonra where davet_id=?", (d["id"],))
            eklenen.append(d["id"])
        else:
            eklenen.append(c.execute("insert into davet(proje_id, firma_anahtar, firma_ad, durum, cevap_son, notu, davet_eden, "
                                     "olusturma) values (?,?,?,'bekliyor',?,?,?,?)",
                                     (pid, a, F[a]["ad"], son, notu, eden, simdi)).lastrowid)
    if eklenen:
        c.execute("update proje set durum=case when durum in ('yeni','incelemede') then 'firmalara_soruldu' else durum end, "
                  "guncelleme=? where id=?", (simdi, pid))
    return eklenen


def davet_geri_al(c, d: dict, pr: dict) -> bool:
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        raise kilitli("Teklif müşteriye gittikten sonra davet geri alınamaz.")
    if d["durum"] == "geri_alindi":
        return False
    c.execute("update davet set durum='geri_alindi' where id=?", (d["id"],))
    c.execute("update davet_kalem set atanan=0 where davet_id=?", (d["id"],))
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pr["id"]))
    return True


def _cevap_durumu(c, pid) -> tuple[bool, bool]:
    """(geri alınmamış davetlilerin hepsi cevap verdi mi, her kalem karşılanabiliyor mu)."""
    r = c.execute("select coalesce(sum(durum in ('bekliyor','suresi_doldu')),0), coalesce(sum(durum in ('kabul','ret','sonra')),0) "
                  "from davet where proje_id=?", (pid,)).fetchone()
    return r[0] == 0 and r[1] > 0, pay_ozet(pay_yukle(c, pid))["karsilanabilir"]


def cevap_yaz(c, d: dict, pr: dict, karar, kalemler, sebep, notu, giren: str, baslar="") -> dict:
    """Firma cevabı (firma ya da panel adına). Firmanın notu davet.ret_sebep alanında tutulur. "sonra": aynı kalem
    cevapları, en erken başlama tarihiyle; OSTİM tarihi kabul edene kadar pay verilemez.
    Döner: {hepsi, karsilanabilir}; ikisi de bu cevapla yeni gerçekleştiyse True."""
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        raise kilitli()
    if d["durum"] == "geri_alindi":
        raise HTTPException(409, "Davet geri alındı; cevap girilemez.")
    pid, simdi = pr["id"], V.simdi()
    karar = tek_satir(karar)
    notu = metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    once = _cevap_durumu(c, pid)
    sonra, ilk_gun = karar == "sonra", V.bugun_iso()
    if sonra:
        ilk_gun = V.iso_tarih(baslar)
        if not ilk_gun or not V.bugun_iso() <= ilk_gun <= V.gun_ekle(gun=730):
            raise HTTPException(400, "En erken ne zaman başlayabileceğini seç (bugün ya da sonrası).")
    if karar in ("var", "sonra"):
        ks = {k["id"]: k for k in kalem_listesi(c, pid)}
        girdi = {}
        for g in json_liste(kalemler, "Kalem cevapları okunamadı."):
            k = ks.get(tam_sayi(g.get("kalem_id"))) if isinstance(g, dict) else None
            if not k:
                raise HTTPException(400, "Kalem listesi güncel değil. Sayfayı yenileyip tekrar dene.")
            adet = sayi_oku(g["adet"]) if str(g.get("adet") or "").strip() else 0.0
            if adet is None or not 0 <= adet <= k["miktar"]:
                raise HTTPException(400, f"“{k['ad']}” için adet 0 ile {V.sayi_tr(k['miktar'])} arasında olmalı.")
            fiyat = teslim = None
            if adet > 0:
                fiyat = sayi_oku(g.get("birim_fiyat"))
                if fiyat is None or not 0 < fiyat <= 1e9:
                    raise HTTPException(400, f"“{k['ad']}” için birim fiyatı yaz.")
                teslim = V.iso_tarih(g.get("teslim"))
                if not teslim or teslim < ilk_gun:
                    raise HTTPException(400, f"“{k['ad']}” için teslim tarihi başlangıçtan önce olamaz." if sonra
                                        else f"“{k['ad']}” için bugün ya da sonrası bir teslim tarihi seç.")
            girdi[k["id"]] = (adet, fiyat, teslim)
        if not any(a > 0 for a, _, _ in girdi.values()):
            raise HTTPException(400, "Cevap için en az bir kaleme adet yaz." if sonra
                                else "“Varım” için en az bir kaleme adet yaz.")
        for kid in ks:
            adet, fiyat, teslim = girdi.get(kid, (0.0, None, None))
            c.execute("insert into davet_kalem(davet_id, kalem_id, adet, birim_fiyat, teslim, atanan) values (?,?,?,?,?,0) "
                      "on conflict(davet_id, kalem_id) do update set adet=excluded.adet, birim_fiyat=excluded.birim_fiyat, "
                      "teslim=excluded.teslim, atanan=min(atanan, excluded.adet)", (d["id"], kid, adet, fiyat, teslim))
        c.execute("update davet set durum=?, ret_sebep=?, cevap_tarih=?, cevap_giren=? where id=?",
                  ("sonra" if sonra else "kabul", notu, simdi, giren, d["id"]))
        c.execute("delete from davet_sonra where davet_id=?", (d["id"],))
        if sonra:
            c.execute("update davet_kalem set atanan=0 where davet_id=?", (d["id"],))
            c.execute("insert into davet_sonra(davet_id, baslar, olusturma) values (?,?,?)", (d["id"], ilk_gun, simdi))
    elif karar == "yok":
        sebep = metin(sebep, 3, 500, "Neden katılamadığını kısaca yaz (3-500 harf).", cok=True)
        c.execute("delete from davet_kalem where davet_id=?", (d["id"],))
        c.execute("delete from davet_sonra where davet_id=?", (d["id"],))
        c.execute("update davet set durum='ret', ret_sebep=?, cevap_tarih=?, cevap_giren=? where id=?",
                  ("\n".join(x for x in (sebep, notu) if x), simdi, giren, d["id"]))
    else:
        raise HTTPException(400, "“Varım”, “Şu tarihten sonra” ya da “Yokum” seç.")
    c.execute("update proje set guncelleme=? where id=?", (simdi, pid))
    yeni = _cevap_durumu(c, pid)
    return {"hepsi": yeni[0] and not once[0], "karsilanabilir": yeni[1] and not once[1]}


def sonra_kabul(c, d: dict, pr: dict, eden: str) -> dict:
    """OSTİM firmanın verdiği başlangıç tarihini kabul eder: davet 'kabul' olur, pay verilebilir. {baslar, hepsi, …}"""
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        raise kilitli()
    r = c.execute("select baslar from davet_sonra where davet_id=?", (d["id"],)).fetchone()
    if d["durum"] != "sonra" or not r:
        raise HTTPException(409, "Bu firmanın kabul bekleyen bir tarihi yok.")
    once, simdi = _cevap_durumu(c, pr["id"]), V.simdi()
    c.execute("update davet set durum='kabul' where id=?", (d["id"],))
    c.execute("update davet_sonra set kabul_eden=?, kabul_z=? where davet_id=?", (eden, simdi, d["id"]))
    c.execute("update proje set guncelleme=? where id=?", (simdi, pr["id"]))
    return {"baslar": r[0], "karsilanabilir": _cevap_durumu(c, pr["id"])[1] and not once[1]}


def baslar_al(c, *, pid=None, did=None) -> dict[int, str]:
    """davet_id -> firmanın 'şu tarihten sonra' dediği gün."""
    if did is not None:
        return {r[0]: r[1] for r in c.execute("select davet_id, baslar from davet_sonra where davet_id=?", (did,))}
    return {r[0]: r[1] for r in c.execute("select s.davet_id, s.baslar from davet_sonra s join davet d on d.id=s.davet_id "
                                          "where d.proje_id=?", (pid,))}


def karar_firmalari(c, pid, F: dict) -> list[dict]:
    """Onayda bildirim gidecek, payı olan firmalar: {alici, eposta, firma_ad, pay_metin}."""
    firmalar: dict[int, dict] = {}
    paylar: dict[int, list] = {}
    for r in c.execute("select d.id, d.firma_anahtar, d.firma_ad, k.ad, k.birim, dk.atanan from davet d "
                       "join davet_kalem dk on dk.davet_id=d.id join kalem k on k.id=dk.kalem_id "
                       "where d.proje_id=? and d.durum='kabul' and dk.atanan>0 order by d.id, k.sira, k.id",
                       (pid,)).fetchall():
        if r["id"] not in firmalar:
            firmalar[r["id"]] = {"alici": f"firma:{r['firma_anahtar']}", "eposta": firma_eposta(c, r["firma_anahtar"], F),
                                 "firma_ad": r["firma_ad"]}
        paylar.setdefault(r["id"], []).append(f"{V.sayi_tr(r['atanan'])} {r['birim']} {r['ad']}")
    return [{**f, "pay_metin": ", ".join(paylar[did])} for did, f in firmalar.items()]


# ---------------- teklif ----------------
def teklif_gonder(c, pr: dict, tutar, teslim, notu) -> dict:
    if pr["durum"] not in TEKLIF_DURUM:
        raise HTTPException(409, "Teklif bu aşamada gönderilemez; daha önce gönderilmiş olabilir.")
    o = pay_ozet(pay_yukle(c, pr["id"]))
    if not o["firma_sayisi"]:
        raise HTTPException(409, "Önce en az bir firmaya iş ver. Müşteriye hiç karşılanmayan bir teklif gönderilemez.")
    ks = kapsam(o)
    t = sayi_oku(tutar) if str(tutar or "").strip() else o["maliyet"]
    if t is None or not 0 < t <= 1e12:
        raise HTTPException(400, "Teklif tutarı 0'dan büyük olmalı.")
    tes = V.iso_tarih(teslim) if str(teslim or "").strip() else o["teslim_hesap"]
    if not tes:
        raise HTTPException(400, "Teslim tarihini seç.")
    if tes < V.bugun_iso():
        raise HTTPException(400, "Teslim tarihi bugünden önce olamaz.")
    notu = metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    simdi = V.simdi()
    c.execute("update proje set durum='teklif_musteride', teklif_tutar=?, teklif_maliyet=?, teklif_teslim=?, teklif_not=?, "
              "teklif_tarih=?, karar='', karar_tarih=null, karar_not='', kalan_istek=null, guncelleme=? where id=?",
              (t, o["maliyet"], tes, notu, simdi, simdi, pr["id"]))
    c.execute("insert into teklif_gecmis(proje_id, tutar, maliyet, teslim, notu, tarih, kapsam) values (?,?,?,?,?,?,?)",
              (pr["id"], t, o["maliyet"], tes, notu, simdi, json.dumps(ks, ensure_ascii=False)))
    return {"tutar": t, "teslim": tes, "tam": o["tam"], "eksik": eksik_metni(ks),
            "verilen": ", ".join(f"{V.sayi_tr(k['verilen'])} {k['birim']} {k['ad']}" for k in ks if k["verilen"])}


# ---------------- mesajlar ve okunmamış ----------------
def mesaj_nesne(r, panel: bool) -> dict:
    ostim = r["gonderen_tur"] == "ostim"
    return {"id": r["id"], "gonderen_tur": r["gonderen_tur"],
            "gonderen_ad": r["gonderen_ad"] if panel or not ostim else "OSTİM",
            "metin": r["metin"], "olusturma": r["olusturma"], "benim": ostim if panel else not ostim}


def mesaj_listesi(c, pid, kanal: str, panel: bool) -> list[dict]:
    rows = c.execute("select * from (select * from mesaj where proje_id=? and kanal=? order by id desc limit ?) order by id",
                     (pid, kanal, MESAJ_SINIR)).fetchall()
    return [mesaj_nesne(r, panel) for r in rows]


def mesaj_ekle(c, pid, kanal: str, gonderen_tur: str, gonderen_ad: str, yazi: str) -> dict:
    mid = c.execute("insert into mesaj(proje_id, kanal, gonderen_tur, gonderen_ad, metin, olusturma) values (?,?,?,?,?,?)",
                    (pid, kanal, gonderen_tur, gonderen_ad, yazi, V.simdi())).lastrowid
    return dict(c.execute("select * from mesaj where id=?", (mid,)).fetchone())


def panel_kanal(c, pr: dict, kanal: str) -> tuple[str, str, dict | None]:
    """(kanal, görünen ad, davet). Kanal 'musteri' ya da projede davetli bir firmanın 'firma:<anahtar>'ı."""
    kanal = tek_satir(kanal) or "musteri"
    if kanal == "musteri":
        return kanal, "Müşteri", None
    if kanal.startswith("firma:"):
        d = V.satir(c.execute("select * from davet where proje_id=? and firma_anahtar=?", (pr["id"], kanal[6:])).fetchone())
        if d:
            return kanal, d["firma_ad"], d
    raise bulunamadi()


def portal_kanal(c, pid, kim: dict) -> tuple[dict, str]:
    """Portal kullanıcısının bu projedeki tek kanalı: sahibiyse 'musteri', davetli firmaysa kendi kanalı."""
    pr = proje_al(c, pid)
    if pr and sahip_mi(pr, kim):
        return pr, "musteri"
    if pr and pr["durum"] != "taslak" and kim["tur"] == "firma" and c.execute(
            "select 1 from davet where proje_id=? and firma_anahtar=? and durum!='geri_alindi'",
            (pid, kim["firma_anahtar"])).fetchone():
        return pr, f"firma:{kim['firma_anahtar']}"
    raise bulunamadi()


def okunmamis(c, okuyan: str, pid, kanal: str, panel: bool) -> int:
    """Panelde karşı tarafın (ostim dışı), portalda OSTİM'in okunmamış mesajları."""
    r = c.execute("select son_id from okuma where okuyan=? and kanal=?", (okuyan, f"mesaj:{pid}:{kanal}")).fetchone()
    return c.execute(f"select count(*) from mesaj where proje_id=? and kanal=? and id>? and "
                     f"gonderen_tur{'!=' if panel else '='}'ostim'", (pid, kanal, r[0] if r else 0)).fetchone()[0]


_OKUMA_JOIN = "left join okuma o on o.okuyan=? and o.kanal='mesaj:'||m.proje_id||':'||m.kanal"


def panel_okunmamis(c, okuyan: str) -> dict:
    """proje_id -> panel kullanıcısının okunmamış mesaj sayısı."""
    return {r[0]: r[1] for r in c.execute(
        f"select m.proje_id, count(*) from mesaj m {_OKUMA_JOIN} where m.gonderen_tur!='ostim' "
        f"and m.id>coalesce(o.son_id,0) group by m.proje_id", (okuyan,))}


def portal_okunmamis(c, kim: dict) -> dict:
    """{'talep': {proje_id: n}, 'davet': {proje_id: n}}: portal kullanıcısının kanallarında okunmamış OSTİM mesajları."""
    talep = {r[0]: r[1] for r in c.execute(
        f"select m.proje_id, count(*) from mesaj m join proje p on p.id=m.proje_id and p.sahip_tur=? and p.sahip_id=? "
        f"{_OKUMA_JOIN} where m.kanal='musteri' and m.gonderen_tur='ostim' and m.id>coalesce(o.son_id,0) "
        f"group by m.proje_id", (kim["tur"], kim["id"], kim["alici"]))}
    davet = {}
    if kim["tur"] == "firma":
        davet = {r[0]: r[1] for r in c.execute(
            f"select m.proje_id, count(*) from mesaj m join davet d on d.proje_id=m.proje_id and d.firma_anahtar=? "
            f"and d.durum!='geri_alindi' {_OKUMA_JOIN} where m.kanal=? and m.gonderen_tur='ostim' "
            f"and m.id>coalesce(o.son_id,0) group by m.proje_id",
            (kim["firma_anahtar"], kim["alici"], f"firma:{kim['firma_anahtar']}"))}
    return {"talep": talep, "davet": davet}


def panel_kanallari(c, pid, davetler: list[dict], okuyan: str) -> list[dict]:
    son = {r["kanal"]: {"metin": r["metin"][:160], "olusturma": r["olusturma"], "gonderen_tur": r["gonderen_tur"]}
           for r in c.execute("select kanal, metin, olusturma, gonderen_tur from mesaj where id in "
                              "(select max(id) from mesaj where proje_id=? group by kanal)", (pid,))}
    okun = {r[0]: r[1] for r in c.execute(
        f"select m.kanal, count(*) from mesaj m {_OKUMA_JOIN} where m.proje_id=? and m.gonderen_tur!='ostim' "
        f"and m.id>coalesce(o.son_id,0) group by m.kanal", (okuyan, pid))}
    kanallar = [("musteri", "Müşteri")] + [(f"firma:{d['firma_anahtar']}", d["firma_ad"]) for d in davetler]
    return [{"kanal": k, "ad": ad, "okunmamis": okun.get(k, 0), "son": son.get(k)} for k, ad in kanallar]


# ---------------- dosyalar ----------------
def dosya_nesne(r, panel: bool) -> dict:
    d = {"id": r["id"], "ad": r["ad"], "mime": r["mime"], "boyut": r["boyut"], "gorsel": r["mime"].startswith("image/"), "model": r["mime"].startswith("model/"),
         "url": f"/api/panel/sp-dosya/{r['id']}" if panel else f"/api/portal/dosya/{r['id']}"}
    if panel:
        d["firmaya_acik"] = bool(r["firmaya_acik"])
    return d


def dosya_turu(bas: bytes) -> str | None:
    if bas[:3] == b"\xff\xd8\xff":
        return "jpg"
    if bas[:4] == b"\x89PNG":
        return "png"
    if bas[:4] == b"RIFF" and bas[8:12] == b"WEBP":
        return "webp"
    if bas[:4] == b"%PDF":
        return "pdf"
    if bas[:12] == b"ISO-10303-21":
        return "step"
    return None


def _uzanti(ad) -> str:
    return str(ad or "").rsplit(".", 1)[-1].lower() if "." in str(ad or "") else ""


def _stl_dogru(yol: Path, boyut: int) -> bool:
    """ASCII STL 'solid' ile başlar; ikili STL'de boyut = 84 + 50 × üçgen sayısı."""
    with yol.open("rb") as f:
        bas = f.read(84)
    if bas[:5].lower() == b"solid" and b"facet" in yol.read_bytes()[:4096]:
        return True
    return len(bas) == 84 and boyut == 84 + 50 * int.from_bytes(bas[80:84], "little")


def gosterim_adi(ham, uz: str) -> str:
    """Yol parçasız, yazdırılabilir, ≤120 harf; uzantı içerikle uyuşmuyorsa düzeltilir."""
    ad = str(ham or "").replace("\\", "/").rsplit("/", 1)[-1]
    ad = "".join(ch for ch in ad if ch.isprintable()).strip().strip(".")
    kok, nokta, son = ad.rpartition(".")
    if not nokta or not re.fullmatch(r"[A-Za-z0-9]{1,5}", son):
        kok, son = ad, ""
    if son.lower() in UZANTI[uz]:
        uz = son
    kok = kok.strip()[: 120 - len(uz) - 1] or "dosya"
    return f"{kok}.{uz}"


def dosya_eklenebilir(c, pr: dict) -> None:
    if pr["durum"] not in DOSYA_EKLE_DURUM:
        raise HTTPException(409, "Bu aşamada dosya eklenemez.")
    if c.execute("select count(*) from dosya where proje_id=?", (pr["id"],)).fetchone()[0] >= DOSYA_ADET:
        raise HTTPException(409, f"Bir talebe en çok {DOSYA_ADET} dosya eklenebilir.")


def dosya_yaz(kaynak, ad_ham, pid: int) -> dict:
    """Yüklenen dosyayı parça parça diske yazar (data/siparis/<proje>/<uuid>.<uzantı>). Tür ilk baytlardan belirlenir."""
    bas = kaynak.read(16)
    if not bas:
        raise HTTPException(400, "Dosya boş.")
    uz = dosya_turu(bas) or ("stl" if _uzanti(ad_ham) == "stl" else None)
    if not uz:
        raise HTTPException(415, "Yalnız JPG, PNG, WEBP, PDF, STL ya da STEP yükleyebilirsin.")
    sinir = MODEL_SINIR if uz in ("stl", "step") else DOSYA_SINIR
    klasor = V.dosya_kok() / str(int(pid))
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / f"{uuid.uuid4().hex}.{uz}"
    boyut = len(bas)
    try:
        with hedef.open("wb") as out:
            out.write(bas)
            while parca := kaynak.read(1024 * 1024):
                boyut += len(parca)
                if boyut > sinir:
                    raise HTTPException(413, f"Dosya {sinir // 1048576} MB sınırını aşıyor.")
                out.write(parca)
        if uz == "stl" and not _stl_dogru(hedef, boyut):
            raise HTTPException(415, "STL dosyası okunamadı.")
    except BaseException:
        hedef.unlink(missing_ok=True)
        raise
    return {"ad": gosterim_adi(ad_ham, uz), "mime": DOSYA_TUR[uz], "boyut": boyut, "yol": f"{int(pid)}/{hedef.name}",
            "tam": hedef}


def dosya_ekle(c, pid, kim: dict, kayit: dict) -> dict:
    fid = c.execute("insert into dosya(proje_id, yukleyen_tur, yukleyen_id, ad, mime, boyut, yol, firmaya_acik, olusturma) "
                    "values (?,?,?,?,?,?,?,1,?)", (pid, kim["tur"], str(kim["id"]), kayit["ad"], kayit["mime"],
                                                   kayit["boyut"], kayit["yol"], V.simdi())).lastrowid
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pid))
    return dict(c.execute("select * from dosya where id=?", (fid,)).fetchone())


def dosya_yolu(yol: str) -> Path | None:
    """Kayıttaki göreli yol; veri klasörünün dışına çıkıyorsa ya da dosya yoksa None."""
    kok = V.dosya_kok().resolve()
    p = (kok / yol).resolve()
    return p if p.is_relative_to(kok) and p.is_file() else None


def dosya_diskten_sil(yol: str) -> None:
    p = dosya_yolu(yol)
    if p:
        p.unlink(missing_ok=True)


def portal_dosya_al(c, fid, kim: dict) -> dict:
    """Sahibe her dosya; geri alınmamış davetli firmaya yalnız firmalara açık dosya. Değilse 404."""
    r = V.satir(c.execute("select * from dosya where id=?", (fid,)).fetchone())
    pr = proje_al(c, r["proje_id"]) if r else None
    if pr and sahip_mi(pr, kim):
        return r
    if pr and r["firmaya_acik"] and pr["durum"] != "taslak" and kim["tur"] == "firma":
        import sp_yedek
        if c.execute("select 1 from davet where proje_id=? and firma_anahtar=? and durum!='geri_alindi'",
                     (pr["id"], kim["firma_anahtar"])).fetchone() \
                or sp_yedek.dosya_gorebilir(c, pr["id"], kim["firma_anahtar"]):
            return r
    raise bulunamadi()


# ---------------- görünümler: ortak ----------------
def ai_json(pr: dict) -> dict:
    a = V.jyukle(pr["ai"], {})
    return a if isinstance(a, dict) else {}


def ai_durum(pr: dict) -> dict:
    """AiDurum. 'calisiyor' kaydı AI_ZAMAN_ASIMI'ndan eskiyse yarıda kalmış sayılır (yeniden başlatılabilir)."""
    a = ai_json(pr)
    durum, hata = pr["ai_durum"] or "yok", pr["ai_hata"] or ""
    if durum == "calisiyor" and V.simdi() - (pr["ai_alindi"] or 0) > AI_ZAMAN_ASIMI:
        durum, hata = "hata", "İnceleme yarıda kaldı. Yeniden başlatabilirsin."
    return {"durum": durum, "adim": (pr["ai_adim"] or "") if durum == "calisiyor" else "",
            "hata": hata if durum == "hata" else "", "alindi": pr["ai_alindi"], "model": pr["ai_model"] or "",
            "sonuc": a.get("sonuc"), "kural": a.get("kural")}


ADIMLAR = (("talep", "Talep gönderildi"), ("inceleme", "OSTİM inceliyor"), ("firmalar", "Firmalardan teklif alınıyor"),
           ("teklif", "Teklif"), ("uretim", "Üretim"), ("tamam", "Tamamlandı"))
_ADIM_SIRA = {"taslak": 0, "yeni": 1, "incelemede": 1, "firmalara_soruldu": 2, "teklif_musteride": 3,
              "musteri_reddetti": 3, "uretimde": 4, "tamamlandi": len(ADIMLAR)}


def adimlar(pr: dict, ilk_davet: float | None) -> list[dict]:
    """Müşteri zaman çizelgesi. Reddedilen/iptal edilen projede o anki adım 'iptal' olur."""
    d = pr["durum"]
    if d in _ADIM_SIRA:
        simdi_i = _ADIM_SIRA[d]
    elif pr["karar"] == "onay":
        simdi_i = 4
    elif pr["teklif_tarih"]:
        simdi_i = 3
    elif ilk_davet:
        simdi_i = 2
    else:
        simdi_i = 1 if pr["gonderim"] else 0
    tarih = {"talep": pr["gonderim"], "inceleme": pr["ai_alindi"], "firmalar": ilk_davet, "teklif": pr["teklif_tarih"],
             "uretim": pr["karar_tarih"] if pr["karar"] == "onay" else None,
             "tamam": pr["guncelleme"] if d == "tamamlandi" else None}
    out = []
    for i, (anahtar, ad) in enumerate(ADIMLAR):
        if i < simdi_i:
            durum, t = "tamam", tarih[anahtar]
        elif i == simdi_i:
            durum, t = ("iptal", pr["guncelleme"]) if d in KAPALI_DURUM else ("simdi", tarih[anahtar])
        else:
            durum, t = "bekliyor", None
        out.append({"anahtar": anahtar, "ad": ad, "durum": durum, "tarih": t})
    return out


def en_yakin(pr: dict, cevap_son: str | None) -> dict | None:
    if pr["durum"] not in V.AKTIF_DURUM:
        return None
    adaylar = [(pr["bitis"], "bitis")] if pr["bitis"] else []
    if cevap_son and pr["durum"] in V.CEVAP_ACIK_DURUM:
        adaylar.append((cevap_son, "cevap"))
    if not adaylar:
        return None
    t, tur = min(adaylar)
    return {"tarih": t, "tur": tur}


# ---------------- görünümler: panel ----------------
def proje_listesi(c, durum: str, q: str, okuyan: str) -> dict:
    """{projeler:[ProjeSatir], sayac}. Taslak listelenmez; sayaç aramaya uyan projelerden."""
    kalemler: dict[int, list] = {}
    for r in c.execute("select k.proje_id, k.ad, k.miktar, k.birim, coalesce((select sum(dk.atanan) from davet_kalem dk "
                       "join davet d on d.id=dk.davet_id where dk.kalem_id=k.id and d.durum='kabul'),0) atanan "
                       "from kalem k join proje p on p.id=k.proje_id where p.durum!='taslak' order by k.proje_id, k.sira, k.id"):
        kalemler.setdefault(r["proje_id"], []).append(dict(r))
    davet = {r["proje_id"]: dict(r) for r in c.execute(
        "select proje_id, coalesce(sum(durum!='geri_alindi'),0) n, coalesce(sum(durum='kabul'),0) kabul, "
        "min(case when durum='bekliyor' then cevap_son end) cevap from davet group by proje_id")}
    okun = panel_okunmamis(c, okuyan)
    qk = V.katla(q)
    satirlar = []
    for pr in c.execute("select * from proje where durum!='taslak' order by guncelleme desc, id desc").fetchall():
        pr = dict(pr)
        s = sahip_kisa(c, pr)
        ks = kalemler.get(pr["id"], [])
        if qk and qk not in V.katla(" ".join([pr["kod"] or "", pr["baslik"], s["ad"], s["unvan"]] + [k["ad"] for k in ks])):
            continue
        toplam = sum(k["miktar"] for k in ks)
        dv = davet.get(pr["id"]) or {}
        satirlar.append({
            "id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"], "sahip": s,
            "kalem_ozet": V.kalem_ozet(ks), "kalem_sayisi": len(ks),
            "karsilanma": round(sum(min(k["atanan"], k["miktar"]) for k in ks) / toplam, 4) if toplam else 0,
            "davet_sayisi": dv.get("n", 0), "kabul_sayisi": dv.get("kabul", 0), "en_yakin": en_yakin(pr, dv.get("cevap")),
            "okunmamis": okun.get(pr["id"], 0), "ai_durum": ai_durum(pr)["durum"],
            "olusturma": pr["olusturma"], "guncelleme": pr["guncelleme"]})
    sayac = {d: 0 for d in V.PROJE_DURUM if d != "taslak"}
    for x in satirlar:
        sayac[x["durum"]] = sayac.get(x["durum"], 0) + 1
    sayac.update(aktif=sum(sayac[d] for d in V.AKTIF_DURUM), kapali=sum(sayac[d] for d in KAPALI_DURUM),
                 hepsi=len(satirlar))
    if durum == "aktif":
        satirlar = [x for x in satirlar if x["durum"] in V.AKTIF_DURUM]
    elif durum == "kapali":
        satirlar = [x for x in satirlar if x["durum"] in KAPALI_DURUM]
    elif durum and durum != "hepsi":
        satirlar = [x for x in satirlar if x["durum"] == durum]
    return {"projeler": satirlar, "sayac": sayac}


def davet_panel(d: dict, p: dict, hesap_var: bool, baslar: str | None = None, bitis: str | None = None,
                kapasite: dict | None = None) -> dict:
    """baslar: firmanın "şu tarihten sonra" dediği gün; baslar_gec: o tarihle proje bitişini kaç gün aştığı."""
    kalemler = []
    for k in p["kalemler"]:
        h = p["hucre"].get((d["id"], k["id"])) or {}
        kalemler.append({"kalem_id": k["id"], "adet": h.get("adet"), "birim_fiyat": h.get("birim_fiyat"),
                         "teslim": h.get("teslim"), "atanan": h.get("atanan") or 0})
    son = max((k["teslim"] for k in kalemler if k["teslim"]), default=None)
    gec = (date.fromisoformat(son) - date.fromisoformat(bitis)).days if baslar and son and V.iso_tarih(bitis) else 0
    return {"id": d["id"], "firma_anahtar": d["firma_anahtar"], "baslar": baslar, "baslar_gec": max(gec, 0), "kapasite": kapasite, "firma_ad": d["firma_ad"], "durum": d["durum"],
            "cevap_son": d["cevap_son"], "cevap_tarih": d["cevap_tarih"], "ret_sebep": d["ret_sebep"], "notu": d["notu"],
            "cevap_giren": d["cevap_giren"], "hesap_var": hesap_var, "sira": d["sira"], "kalemler": kalemler}


def davet_panel_listesi(c, pid, p: dict | None = None) -> list[dict]:
    p = p or pay_yukle(c, pid)
    if not p["davetler"]:
        return []
    import sp_kapasite
    hesaplar, baslar = aktif_hesaplar(c), baslar_al(c, pid=pid)
    bitis = c.execute("select bitis from proje where id=?", (pid,)).fetchone()[0]
    rozet = sp_kapasite.rozetler(c, [d["firma_anahtar"] for d in p["davetler"]], p["kalemler"])
    firmalar = V.M._index()
    return [dict(davet_panel(d, p, d["firma_anahtar"] in hesaplar, baslar.get(d["id"]), bitis, rozet.get(d["firma_anahtar"])),
                 logo=firmalar.get(d["firma_anahtar"], {}).get("logo", ""))
            for d in p["davetler"]]


def davet_panel_tek(c, did) -> dict:
    d = davet_satir(c, did)
    if not d:
        raise bulunamadi()
    return next(x for x in davet_panel_listesi(c, d["proje_id"]) if x["id"] == did)


def teklif_panel(pr: dict, o: dict) -> dict:
    return {"maliyet": o["maliyet"], "tutar": pr["teklif_tutar"], "teslim": pr["teklif_teslim"],
            "teslim_hesap": o["teslim_hesap"], "notu": pr["teklif_not"], "tarih": pr["teklif_tarih"],
            "firma_sayisi": o["firma_sayisi"], "karar": pr["karar"], "karar_tarih": pr["karar_tarih"],
            "karar_not": pr["karar_not"], "tam": o["tam"], "karsilanabilir": o["karsilanabilir"],
            "kapsam": kapsam(o), "kalan_istek": pr["kalan_istek"]}


def atama_gorunumu(c, pid) -> dict:
    pr = proje_al(c, pid)
    p = pay_yukle(c, pid)
    o = pay_ozet(p)
    return {"karsilanma": o["karsilanma"], "davetler": davet_panel_listesi(c, pid, p), "teklif": teklif_panel(pr, o)}


def panel_izin(pr: dict, o: dict, kalem_sayisi: int, ai_calisiyor: bool) -> dict:
    d = pr["durum"]
    acik = d in DUZENLEME_DURUM
    return {"incele": acik and not ai_calisiyor, "kalem": acik, "davet": acik and kalem_sayisi > 0,
            "atama": d in V.CEVAP_ACIK_DURUM, "teklif": d in TEKLIF_DURUM and o["firma_sayisi"] > 0, "reddet": acik,
            "iptal": d not in PANEL_IPTAL_DEGIL, "tamamla": d == "uretimde", "uretime_al": d == "tamamlandi",
            "yeniden": d in ("teklif_musteride", "musteri_reddetti")}


def proje_panel(c, pid, okuyan: str) -> dict:
    """ProjePanel (panel detay görünümü)."""
    import sp_kalite
    import sp_sira
    pr = panel_proje(c, pid)
    p = pay_yukle(c, pid)
    o = pay_ozet(p)
    s = sahip_bilgi(c, pr)
    ai = ai_durum(pr)
    izin, kalan = panel_izin(pr, o, len(p["kalemler"]), ai["durum"] == "calisiyor"), kalan_projesi(c, pid)
    izin["kalan"] = pr["durum"] in ("uretimde", "tamamlandi") and not o["tam"] and o["firma_sayisi"] > 0 and not kalan
    return {
        "id": pr["id"], "kaynak": kaynak_projesi(c, pr), "kalan_proje": kalan, "kod": pr["kod"], "baslik": pr["baslik"], "aciklama": pr["aciklama"], "durum": pr["durum"],
        "butce": pr["butce"], "para_birimi": pr["para_birimi"], "baslangic": pr["baslangic"], "bitis": pr["bitis"],
        "olusturma": pr["olusturma"], "guncelleme": pr["guncelleme"], "gonderim": pr["gonderim"], "red_not": pr["red_not"],
        "teslim_adres": pr.get("teslim_adres") or "",
        "sahip": {k: s[k] for k in ("tur", "id", "ad", "unvan", "eposta", "telefon", "adres", "vergi_no")},
        "dosyalar": [dosya_nesne(r, panel=True) for r in c.execute("select * from dosya where proje_id=? order by id", (pid,))],
        "kalemler": p["kalemler"], "ai": ai, "davetler": davet_panel_listesi(c, pid, p), "karsilanma": o["karsilanma"],
        "teklif": teklif_panel(pr, o),
        "gecmis": [{**dict(r), "kapsam": V.jyukle(r["kapsam"], [])} for r in c.execute(
            "select id, tutar, maliyet, teslim, notu, tarih, karar, karar_tarih, karar_not, kapsam "
            "from teklif_gecmis where proje_id=? order by id desc", (pid,))],
        "kanallar": panel_kanallari(c, pid, p["davetler"], okuyan),
        "izin": izin, "sira": sp_sira.panel_listesi(c, pr), "kalite": sp_kalite.istek(pr),
    }


def oneri_tazele(c, pr: dict, oneriler: list) -> list[dict]:
    """Saklı önerilerde 'davetli', 'hesap_var' ve 'kapasite' güncellenir; projenin sahibi firma listeden çıkar."""
    import sp_kapasite
    davetli = {r[0] for r in c.execute("select firma_anahtar from davet where proje_id=? and durum!='geri_alindi'",
                                       (pr["id"],))}
    hesaplar, sahip = aktif_hesaplar(c), sahip_firma_anahtari(c, pr)
    rozet = sp_kapasite.rozetler(c, [o.get("anahtar") for o in oneriler if isinstance(o, dict)], kalem_listesi(c, pr["id"]))
    return [{**o, "davetli": o.get("anahtar") in davetli, "hesap_var": o.get("anahtar") in hesaplar,
             "kapasite": rozet.get(o.get("anahtar"))}
            for o in oneriler if isinstance(o, dict) and o.get("anahtar") != sahip]


_AKTIF_YER = ",".join("?" * len(V.AKTIF_DURUM))


def panel_ozet_say(c, okuyan: str) -> dict:
    import sp_uretim
    r = c.execute(f"select coalesce(sum(durum='yeni'),0), coalesce(sum(durum in ({_AKTIF_YER})),0) from proje",
                  V.AKTIF_DURUM).fetchone()
    return {"yeni": r[0], "aktif": r[1], "okunmamis_mesaj": sum(panel_okunmamis(c, okuyan).values()),
            "uretim_kirmizi": sp_uretim.kirmizi_say(c)}


# ---------------- görünümler: portal ----------------
def talep_izin(pr: dict) -> dict:
    d = pr["durum"]
    return {"duzenle": d == "taslak", "dosya": d in DOSYA_EKLE_DURUM, "dosya_sil": d in DOSYA_SIL_DURUM,
            "gonder": d == "taslak", "iptal": d in MUSTERI_IPTAL, "karar": d == "teklif_musteride"}


def _musteri_teklifi(c, pr: dict) -> dict | None:
    if pr["durum"] not in TEKLIF_GORUNUR or not pr["teklif_tarih"]:
        return None
    o = pay_ozet(pay_yukle(c, pr["id"]))
    return {"tutar": pr["teklif_tutar"], "para_birimi": pr["para_birimi"], "teslim": pr["teklif_teslim"],
            "notu": pr["teklif_not"], "tarih": pr["teklif_tarih"],
            "firma_sayisi": o["firma_sayisi"], "karar": pr["karar"], "tam": o["tam"], "kapsam": kapsam(o),
            "kalan_istek": pr["kalan_istek"], "karar_tarih": pr["karar_tarih"]}


def talep_detay(c, pr: dict, kim: dict) -> dict:
    """TalepDetay (sahibin görünümü; firma adı yok)."""
    import sp_kalite
    import sp_uretim
    pid = pr["id"]
    ilk_davet = c.execute("select min(olusturma) from davet where proje_id=?", (pid,)).fetchone()[0]
    return {
        "kaynak": kaynak_projesi(c, pr), "kalan_talep": kalan_projesi(c, pid),
        "id": pid, "kod": pr["kod"], "baslik": pr["baslik"], "aciklama": pr["aciklama"], "durum": pr["durum"],
        "butce": pr["butce"], "para_birimi": pr["para_birimi"], "baslangic": pr["baslangic"], "bitis": pr["bitis"], "teslim_adres": pr.get("teslim_adres") or "",
        "olusturma": pr["olusturma"], "guncelleme": pr["guncelleme"], "kalemler": kalem_listesi(c, pid),
        "dosyalar": [dosya_nesne(r, panel=False) for r in c.execute("select * from dosya where proje_id=? order by id", (pid,))],
        "adimlar": adimlar(pr, ilk_davet), "teklif": _musteri_teklifi(c, pr), "red_not": pr["red_not"],
        "izin": talep_izin(pr), "okunmamis": okunmamis(c, kim["alici"], pid, "musteri", panel=False),
        "uretim": sp_uretim.musteri_gorunumu(c, pr), "kalite": sp_kalite.istek(pr),
    }


def talep_listesi(c, kim: dict) -> list[dict]:
    import sp_uretim
    okun = portal_okunmamis(c, kim)["talep"]
    out = []
    for pr in c.execute("select * from proje where sahip_tur=? and sahip_id=? order by guncelleme desc, id desc",
                        (kim["tur"], kim["id"])).fetchall():
        teklif = None
        if pr["durum"] in TEKLIF_GORUNUR and pr["teklif_tarih"]:
            teklif = {"tutar": pr["teklif_tutar"], "para_birimi": pr["para_birimi"], "teslim": pr["teklif_teslim"],
                      "tam": pay_ozet(pay_yukle(c, pr["id"]))["tam"]}
        oran = asama = None
        if pr["durum"] in ("uretimde", "tamamlandi"):
            oran, asama = sp_uretim.musteri_ozet(sp_uretim.satirlar(c, "d.proje_id=?", (pr["id"],)))
        out.append({"id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"],
                    "olusturma": pr["olusturma"], "guncelleme": pr["guncelleme"],
                    "kalem_ozet": V.kalem_ozet(kalem_listesi(c, pr["id"])), "teklif": teklif,
                    "uretim_oran": oran, "uretim_asama": asama, "okunmamis": okun.get(pr["id"], 0)})
    return out


_PAYLI_ASAMA = {"teklif_musteride": "teklif_gitti", "uretimde": "onaylandi", "tamamlandi": "tamamlandi"}


def firma_asama(proje_durum: str, davet_durum: str, payli: bool) -> str:
    """Firmaya görünen aşama (müşteri kararının ayrıntısı ve diğer firmalar görünmez)."""
    if proje_durum in V.CEVAP_ACIK_DURUM or proje_durum == "yeni":
        return "cevap_bekleniyor" if davet_durum in ("bekliyor", "suresi_doldu") else "degerlendiriliyor"
    return _PAYLI_ASAMA.get(proje_durum, "kapandi") if payli else "kapandi"


def davet_detay(c, d: dict, pr: dict, kim: dict) -> dict:
    """DavetDetay (firma görünümü): bütçe, müşteri, diğer firmalar ve teklif tutarı yok."""
    import sp_kapasite
    pid, ks = pr["id"], kalem_listesi(c, pr["id"])
    dolu = sp_kapasite.firma(c, d["firma_anahtar"])
    hucre = {r["kalem_id"]: dict(r) for r in c.execute("select * from davet_kalem where davet_id=?", (d["id"],))}
    kalemler, toplam, tutar = [], 0.0, 0.0
    for k in ks:
        h = hucre.get(k["id"]) or {}
        atanan = (h.get("atanan") or 0) if d["durum"] == "kabul" else 0
        toplam += atanan
        tutar += atanan * (h.get("birim_fiyat") or 0)
        kalemler.append({"kalem_id": k["id"], "ad": k["ad"], "miktar": k["miktar"], "birim": k["birim"],
                         "malzeme": k["malzeme"], "aciklama": k["aciklama"], "tur": k["tur"], "adet": h.get("adet"),
                         "birim_fiyat": h.get("birim_fiyat"), "teslim": h.get("teslim"), "atanan": atanan})
    ozet = (ai_json(pr).get("sonuc") or {})
    ozet = ozet.get("ozet") if isinstance(ozet, dict) else ""
    return {
        "id": d["id"], "durum": d["durum"], "cevap_son": d["cevap_son"], "cevap_tarih": d["cevap_tarih"],
        "ret_sebep": d["ret_sebep"], "notu": d["notu"], "kilitli": pr["durum"] not in V.CEVAP_ACIK_DURUM,
        "para_birimi": pr["para_birimi"],
        "proje": {"id": pid, "kod": pr["kod"], "baslik": pr["baslik"], "aciklama": pr["aciklama"],
                  "baslangic": pr["baslangic"], "bitis": pr["bitis"], "ozet": ozet if isinstance(ozet, str) else "",
                  "asama": firma_asama(pr["durum"], d["durum"], toplam > 0),
                  "dosyalar": [dosya_nesne(r, panel=False) for r in c.execute(
                      "select * from dosya where proje_id=? and firmaya_acik=1 order by id", (pid,))]},
        "kalemler": kalemler,
        "pay": {"toplam_adet": toplam, "tutar": round(tutar, 2)}
        if pr["durum"] in ("uretimde", "tamamlandi") and toplam > 0 else None,
        "okunmamis": okunmamis(c, kim["alici"], pid, f"firma:{d['firma_anahtar']}", panel=False),
        "baslar": baslar_al(c, did=d["id"]).get(d["id"]), "kapasite_girildi": bool(dolu and dolu["hatlar"]),
        "kapasite": sp_kapasite.uyum(dolu, ks, pr["bitis"]) if pr["durum"] in V.CEVAP_ACIK_DURUM else None,
    }


def firma_davetleri(c, kim: dict) -> list[dict]:
    okun = portal_okunmamis(c, kim)["davet"]
    out = []
    for d in c.execute("select d.*, p.kod, p.baslik, p.durum proje_durum, p.baslangic, p.bitis, s.baslar from davet d "
                       "join proje p on p.id=d.proje_id left join davet_sonra s on s.davet_id=d.id where d.firma_anahtar=? and d.durum!='geri_alindi' "
                       "and p.durum!='taslak' order by d.id desc", (kim["firma_anahtar"],)).fetchall():
        atanan = c.execute("select coalesce(sum(atanan),0) from davet_kalem where davet_id=?",
                           (d["id"],)).fetchone()[0] if d["durum"] == "kabul" else 0
        out.append({"id": d["id"], "durum": d["durum"], "cevap_son": d["cevap_son"], "cevap_tarih": d["cevap_tarih"],
                    "olusturma": d["olusturma"], "baslar": d["baslar"],
                    "kalem_ozet": V.kalem_ozet(kalem_listesi(c, d["proje_id"])),
                    "istenen": {"baslangic": d["baslangic"], "bitis": d["bitis"]},
                    "proje": {"id": d["proje_id"], "kod": d["kod"], "baslik": d["baslik"],
                              "asama": firma_asama(d["proje_durum"], d["durum"], atanan > 0)},
                    "atanan_toplam": atanan, "kilitli": d["proje_durum"] not in V.CEVAP_ACIK_DURUM,
                    "okunmamis": okun.get(d["proje_id"], 0)})
    return out


def kutular(c, kim: dict) -> list[dict]:
    """Portal mesaj kutuları: sahibi olduğu talepler ve (firmaysa) geri alınmamış davetleri."""
    kutu = [(dict(r), "talep", "musteri", f"#talep/{r['id']}/mesajlar") for r in c.execute(
        "select id, kod, baslik, guncelleme from proje where sahip_tur=? and sahip_id=? and durum!='taslak'",
        (kim["tur"], kim["id"]))]
    if kim["tur"] == "firma":
        kanal = f"firma:{kim['firma_anahtar']}"
        kutu += [(dict(r), "davet", kanal, f"#davet/{r['davet_id']}") for r in c.execute(
            "select d.id davet_id, p.id, p.kod, p.baslik, p.guncelleme from davet d join proje p on p.id=d.proje_id "
            "where d.firma_anahtar=? and d.durum!='geri_alindi' and p.durum!='taslak'", (kim["firma_anahtar"],))]
    sirali = []
    for r, rol, kanal, link in kutu:
        son = c.execute("select metin, olusturma, gonderen_tur from mesaj where proje_id=? and kanal=? order by id desc "
                        "limit 1", (r["id"], kanal)).fetchone()
        sirali.append(((son["olusturma"] if son else 0, r["guncelleme"] or 0), {
            "proje_id": r["id"], "kod": r["kod"], "baslik": r["baslik"], "rol": rol, "link": link,
            "okunmamis": okunmamis(c, kim["alici"], r["id"], kanal, panel=False),
            "son": {"metin": son["metin"][:160], "olusturma": son["olusturma"], "gonderen_tur": son["gonderen_tur"]}
            if son else None}))
    sirali.sort(key=lambda x: x[0], reverse=True)
    return [k for _, k in sirali]


def portal_ozet_say(c, kim: dict) -> dict:
    talep_aktif = c.execute(f"select count(*) from proje where sahip_tur=? and sahip_id=? and durum in ({_AKTIF_YER})",
                            (kim["tur"], kim["id"], *V.AKTIF_DURUM)).fetchone()[0]
    davet_bekleyen = yedek_bekleyen = uretim_kirmizi = 0
    if kim["tur"] == "firma":
        import sp_uretim
        import sp_yedek
        yedek_bekleyen = sp_yedek.bekleyen_say(c, kim["firma_anahtar"])
        uretim_kirmizi = sp_uretim.kirmizi_say(c, kim["firma_anahtar"])
        davet_bekleyen = c.execute("select count(*) from davet d join proje p on p.id=d.proje_id where d.firma_anahtar=? "
                                   "and d.durum='bekliyor' and p.durum in (?,?)",
                                   (kim["firma_anahtar"], *V.CEVAP_ACIK_DURUM)).fetchone()[0]
    ok = portal_okunmamis(c, kim)
    return {"davet_bekleyen": davet_bekleyen, "talep_aktif": talep_aktif, "yedek_bekleyen": yedek_bekleyen,
            "uretim_kirmizi": uretim_kirmizi,
            "okunmamis_mesaj": sum(ok["talep"].values()) + sum(ok["davet"].values())}
