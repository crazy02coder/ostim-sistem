"""Üretim, yedek firma ve kapasite bildirimleri: uygulama içi, e-posta ve WhatsApp; bir de zamanlı tarama.

Uçlar işi commit ettikten sonra gonder([(tür, değerler)]) çağırır. Kim neyi görür:
- OSTİM her şeyi görür. WhatsApp yalnız karar isteyen işlerde: yetişmiyor, gecikti, yeni tarih, yedek cevabı, üretim bitti.
- Müşteri yalnız kendi siparişinin ilerlemesini görür; firma adı, gecikme sebebi ve devir geçmez.
- Firma yalnız kendi payını görür; kimin yerine çağrıldığı geçmez.
- Portal hesabı olmayan firma konsorsiyumda değildir; ona hiçbir bildirim gitmez.
"""
import logging
from datetime import datetime
from urllib.parse import urlencode

import sp_bildirim as B
import sp_is as I
import sp_kapasite as K
import sp_sevkiyat as SV
import sp_uretim as U
import sp_veri as V

log = logging.getLogger("uvicorn.error")
SAAT = (8, 20)                # zamanlı uyarılar yalnız bu saatler arasında (İstanbul)
YAKIN_GUN = 3
EPS = 1e-9


# ---------------- gönderim ----------------
def _panel_link(pid) -> str:
    return "#projeler?" + urlencode({"id": pid, "s": "uretim"})


def _ostim(tur: str, baslik: str, metin: str, pid, wa: str = "", satirlar=None, link: str = "") -> None:
    """OSTİM'e bildirim. wa doluysa yöneticiye WhatsApp; satirlar verilirse OSTİM'in adresine e-posta."""
    link = link or _panel_link(pid)
    url = B._url(link, panel=True)
    B.bildir("ostim", tur, baslik, metin, pid, link)
    if wa:
        B.wa_bildir(f"{B._hitap()}, {wa}" + (f"\n\nPanel: {url}" if url else ""))
    hedef = V.ayar().get("ostim_eposta") if satirlar is not None else ""
    if hedef:
        m, g = B.sablon(baslik, [metin], satirlar, dugme="Projeyi aç", url=url)
        B.eposta_kuyrukla(hedef, f"{baslik}: {metin}", m, g)


def _disari(alici: str, tur: str, baslik: str, metin: str, pid, link: str, eposta: str = "", paragraf: str = "",
            satirlar=(), dugme: str = "Portalda aç", wa: str = "", dip: str = "") -> None:
    """Müşteriye ya da portal hesabı olan firmaya bildirim; eposta ve wa verilirse onlar da gider."""
    if not alici or not _girebilir(alici):
        return
    B.bildir(alici, tur, baslik, metin, pid, link)
    url = B._url(link)
    if eposta:
        m, g = B.sablon(baslik, [paragraf or metin], satirlar, dugme=dugme, url=url, dip=dip)
        B.eposta_kuyrukla(eposta, f"{baslik}: {metin}", m, g)
    if wa:
        tel = B._telefon(alici)
        if tel:
            B.wa_numaraya(tel, wa + (f"\n\n{url}" if url else ""))


def _girebilir(alici: str) -> bool:
    """Alıcının portal hesabı açık mı? Müşterinin hesabı her zaman vardır."""
    if not alici.startswith("firma:"):
        return True
    with V.baglan() as c:
        return B._hesap_aktif(c, alici[6:])


def _miktar(x, birim: str) -> str:
    return f"{V.sayi_tr(x)} {birim}"


def _pay(did, kid) -> tuple[dict, dict, list[dict], dict]:
    """(pay, proje, projenin bütün payları, proje sahibi)"""
    with V.baglan() as c:
        r = U.pay_al(c, did, kid, yazma=False)
        pr = I.proje_al(c, r["proje_id"])
        return r, pr, U.satirlar(c, "d.proje_id=?", (pr["id"],)), I.sahip_bilgi(c, pr)


def _firma(anahtar: str) -> dict:
    with V.baglan() as c:
        return {"alici": f"firma:{anahtar}", "eposta": I.firma_eposta(c, anahtar)}


def _musteri(pr: dict, s: dict, tur: str, baslik: str, cumle: str, satirlar=()) -> None:
    """Proje sahibine takip bildirimi: uygulama içi, e-posta ve WhatsApp."""
    ad = B._ad(pr)
    _disari(s["alici"], tur, baslik, ad, pr["id"], f"#talep/{pr['id']}/uretim", eposta=s["eposta"],
            paragraf=cumle or f"{baslik}.", satirlar=[("Sipariş", ad), *satirlar], dugme="Siparişi takip et",
            wa=f"{baslik}.\nSipariş: {ad}\n{cumle}".strip())


# ---------------- üretim olayları ----------------
def _basladi(v: dict) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, v["pid"])
        s, teslim = I.sahip_bilgi(c, pr), U.musteri_tarihi(c, pr)["teslim"]
    _ostim("uretim", "Üretim başladı", B._ad(pr), pr["id"])
    _musteri(pr, s, "uretim", "Siparişinizin üretimi başladı", "İlerlemeyi portaldan adım adım takip edebilirsiniz.",
             satirlar=[("Teslim tarihi", V.tarih_tr(teslim))])


def _hazir(v: dict) -> None:
    r, pr, hepsi, s = _pay(v["did"], v["kid"])
    is_ = f"{r['firma_ad']}: {_miktar(r['atanan'], r['birim'])} {r['kalem_ad']}"
    if not all(x["asama"] in ("hazir", "sevk", "teslim") for x in hepsi):
        if v.get("firmadan"):
            _ostim("uretim", "Bir firma işini bitirdi", f"{is_} · {B._ad(pr)}", pr["id"])
        return
    if v.get("firmadan"):
        _ostim("uretim", "Üretimin tamamı bitti", f"{B._ad(pr)} · Son biten {is_}", pr["id"],
               wa=f"{B._ad(pr)} projesinde üretimin tamamı bitti. Sırada gönderim var.")
    if all(x["asama"] == "hazir" for x in hepsi):
        _musteri(pr, s, "uretim", "Siparişiniz hazır", "Üretim tamamlandı, gönderim hazırlanıyor.")


def _sevk(v: dict) -> None:
    r, pr, hepsi, s = _pay(v["did"], v["kid"])
    miktar, dijital = f"{_miktar(v['adet'], r['birim'])} {r['kalem_ad']}", r["kalem_tur"] in V.DIJITAL
    if v["firmadan"]:
        _ostim("yola_cikti", f"{r['firma_ad']} {'işini teslim etti' if dijital else 'gönderim yaptı'}",
               f"{miktar} {'müşterinin incelemesinde' if dijital else 'OSTİM yolunda. Gelince panelden teslim al'} · {B._ad(pr)}", pr["id"])
    if dijital:                                          # ürün müşteriye OSTİM'den gider: _musteriye
        _musteri(pr, s, "yola_cikti", f"İncelemenizi bekliyor: {miktar}",
                 "Portaldan inceleyip kabul edebilir ya da düzeltme isteyebilirsiniz.",
                 satirlar=[("Teslim bağlantısı", v["takip"])] if v.get("takip") else [])


def _ostim_al(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    _firmaya(r, pr, "teslim_edildi", "Gönderiminiz OSTİM'e ulaştı", f"{_miktar(v['adet'], r['birim'])} {r['kalem_ad']}")


def _musteriye(v: dict) -> None:
    r, pr, hepsi, s = _pay(v["did"], v["kid"])
    miktar = f"{_miktar(v['adet'], r['birim'])} {r['kalem_ad']}"
    tam = all(x["musteri_adet"] >= x["atanan"] - U.EPS for x in hepsi)
    tek = tam and len(hepsi) == 1 and v["adet"] >= r["atanan"] - U.EPS
    _musteri(pr, s, "yola_cikti", "Siparişiniz yola çıktı" if tek else "Siparişinizin son bölümü yola çıktı" if tam
             else f"{miktar} yola çıktı",
             f"{miktar} OSTİM'den size doğru yola çıktı. Elinize ulaşınca portaldan \"Teslim aldım\" deyin; eksik ya da "
             "hasarlıysa yine oradan bildirin.", satirlar=[("Kargo / irsaliye no", v["takip"])] if v.get("takip") else [])


def _firmaya(r: dict, pr: dict, tur: str, baslik: str, metin: str) -> None:
    """Payın firmasına haber: uygulama içi, e-posta ve WhatsApp."""
    f = _firma(r["firma_anahtar"])
    _disari(f["alici"], tur, baslik, f"{metin} · {B._ad(pr)}", pr["id"], f"#uretimim/{r['davet_id']}",
            eposta=f["eposta"], paragraf=metin, satirlar=[("Proje", B._ad(pr)), ("İş", r["kalem_ad"])],
            dugme="İşi aç", wa=f"{baslik}.\nProje: {B._ad(pr)}\n{metin}")


def _teslim(v: dict) -> None:
    r, pr, hepsi, s = _pay(v["did"], v["kid"])
    miktar = f"{_miktar(v['adet'], r['birim'])} {r['kalem_ad']}"
    _firmaya(r, pr, "teslim_edildi", "Gönderiminiz teslim alındı", miktar)
    tam = all(x["asama"] == "teslim" for x in hepsi)
    if tam:
        _ostim("teslim_edildi", "Siparişin tamamı teslim edildi", f"{B._ad(pr)} · Projeyi tamamlayabilirsin", pr["id"])
    elif v.get("musteriden"):
        _ostim("teslim_edildi", "Müşteri teslim aldı", f"{miktar} · {B._ad(pr)}", pr["id"])
    if v.get("musteriden"):                              # müşteri kendi yaptığı işi bildirim olarak almaz
        return
    if tam:
        _musteri(pr, s, "teslim_edildi", "Siparişiniz teslim edildi", "Bütün ürünler teslim edildi. Teşekkür ederiz.")
    else:
        _musteri(pr, s, "teslim_edildi", f"{miktar} teslim edildi", "")


def _sevk_geri(v: dict) -> None:
    """Yanlış işaret düzeltildi: daha önce haber alan firma ve müşteri doğrusunu öğrenir."""
    r, pr, _, s = _pay(v["did"], v["kid"])
    miktar = f"{_miktar(v['adet'], r['birim'])} {r['kalem_ad']}"
    if v["tur"] == "teslim":
        _firmaya(r, pr, "uretim", "Düzeltme: gönderiminiz hâlâ yolda", f"{miktar} için \"teslim alındı\" işareti geri alındı.")
        _musteri(pr, s, "uretim", "Düzeltme: gönderiminiz hâlâ yolda", "")
    elif v["tur"] == "musteriye":
        _musteri(pr, s, "uretim", f"Düzeltme: {miktar} henüz yola çıkmadı", "")
    elif v["tur"] == "ostimde":
        _firmaya(r, pr, "uretim", "Düzeltme: gönderiminiz OSTİM'e henüz ulaşmadı", miktar)
    else:
        _firmaya(r, pr, "uretim", "Düzeltme: gönderim kaydı geri alındı",
                 f"{miktar} yeniden gönderilmeyi bekliyor. Mal çıktıysa yeniden işaretleyin.")
        if r["kalem_tur"] in V.DIJITAL:
            _musteri(pr, s, "uretim", f"Düzeltme: {miktar} henüz gönderilmedi", "")


def _sorun_oku(tid) -> tuple[dict, dict, dict, dict, str]:
    with V.baglan() as c:
        t, sv = SV.sorun_al(c, tid)
        r = U.pay_al(c, sv["davet_id"], sv["kalem_id"], yazma=False)
        pr = I.proje_al(c, sv["proje_id"])
        return t, r, pr, I.sahip_bilgi(c, pr), f"{_miktar(t['adet'], sv['birim'])} {sv['kalem_ad']}"


def _teslim_sorun(v: dict) -> None:
    t, r, pr, s, miktar = _sorun_oku(v["tid"])
    ad = SV.SORUN_TUR[t["tur"]].lower()
    if v["musteriden"]:
        _ostim("gecikti", f"Müşteri sorun bildirdi: {miktar} {ad}", f"{r['firma_ad']} · {B._ad(pr)}", pr["id"],
               wa=f"müşteri teslimatta sorun bildirdi.\nProje: {B._ad(pr)}\nÜrün: {miktar} ({r['firma_ad']})\nSorun: {ad}"
                  + (f"\nMüşterinin notu: {B._kisa(t['metin'], 300)}" if t["metin"] else "")
                  + "\n\nPanelden ne yapılacağına karar ver.",
               satirlar=[("Proje", B._ad(pr)), ("Ürün", miktar), ("Firma", r["firma_ad"]), ("Sorun", ad), ("Müşterinin notu", t["metin"])])
    elif t["yer"] != "ostim":
        _musteri(pr, s, "uretim", "Teslimat sorununuz kaydedildi", "")
    _firmaya(r, pr, "uretim", "Gönderiminizde sorun bildirildi", f"{miktar} {ad}. OSTİM karar verince size yazacağız.")


def _teslim_cozum(v: dict) -> None:
    t, r, pr, s, miktar = _sorun_oku(v["tid"])
    notu, iade = f" Not: {t['cozum_not']}" if t["cozum_not"] else "", t["iade"] == "bekliyor"
    if t["yer"] == "ostim":                              # OSTİM kontrolünde çıktı; müşterinin haberi olmaz
        kapat = t["cozum"] == "kapat"
        _firmaya(r, pr, "uretim", "Gönderiminizdeki sorun kapandı" if kapat else
                 f"{miktar} {'yeniden yapılacak' if t['cozum'] == 'yeniden_yap' else 'yeniden gönderilecek'}",
                 (f"{miktar} müşteriye gönderilecek." if kapat else
                  ("Sorunlu ürün OSTİM'den size geri gönderilecek. " if t["iade"] else "") + "Yenisini gönderince portalda işaretleyin.")
                 + notu)
        return
    if t["cozum"] == "kapat":
        _firmaya(r, pr, "uretim", "Teslimat sorunu kapandı", f"{miktar} teslim alındı sayıldı.{notu}")
        _musteri(pr, s, "uretim", "Teslimat sorununuz kapandı", f"{miktar} teslim alındı sayıldı.{notu}")
        return
    yap = t["cozum"] == "yeniden_yap"
    _firmaya(r, pr, "uretim", f"{miktar} {'yeniden yapılacak' if yap else 'yeniden gönderilecek'}",
             ("Bu miktar yeniden üretilecek. " if yap else "Bu miktar yeniden gönderilmeyi bekliyor. ")
             + ("Sorunlu ürün önce OSTİM'e gelecek, sonra size gönderilecek. " if iade else "") + "Gönderince portalda işaretleyin." + notu)
    _musteri(pr, s, "uretim", f"{miktar} {'yeniden yapılıp gönderilecek' if yap else 'yeniden gönderilecek'}",
             ("Lütfen sorunlu ürünü OSTİM'e geri gönderin ve portalda \"İadeyi gönderdim\" deyin." if iade else
              "Yola çıkınca size haber vereceğiz.") + notu)


def _iade_gonder(v: dict) -> None:
    t, r, pr, _, miktar = _sorun_oku(v["tid"])
    if not v.get("ostimden"):
        _ostim("uretim", f"Müşteri iadeyi OSTİM'e gönderdi: {miktar}",
               "Gelince panelden \"İade bize ulaştı\"ya bas" + (f" · Kargo no {t['iade_takip']}" if t["iade_takip"] else "")
               + f" · {B._ad(pr)}", pr["id"])
    _firmaya(r, pr, "uretim", f"İade yolda: {miktar}", "Ürün önce OSTİM'e geliyor, sonra size gönderilecek.")


def _iade_ostim(v: dict) -> None:
    _, r, pr, s, miktar = _sorun_oku(v["tid"])
    _firmaya(r, pr, "uretim", f"İade OSTİM'e ulaştı: {miktar}", "OSTİM ürünü size gönderince haber vereceğiz.")
    _musteri(pr, s, "uretim", f"İadeniz OSTİM'e ulaştı: {miktar}", "")


def _iade_firma(v: dict) -> None:
    t, r, pr, _, miktar = _sorun_oku(v["tid"])
    _firmaya(r, pr, "uretim", f"Size geri geliyor: {miktar}", "OSTİM iade edilen ürünü size gönderdi."
             + (f" Kargo no: {t['iade_f_takip']}." if t["iade_f_takip"] else "")
             + " Elinize ulaşınca portalda \"İadeyi teslim aldık\" deyin.")


def _iade_al(v: dict) -> None:
    _, r, pr, _, miktar = _sorun_oku(v["tid"])
    if v.get("ostimden"):
        _firmaya(r, pr, "uretim", f"İade size geri geldi: {miktar}", "OSTİM teslim aldığınızı kaydetti.")
    else:
        _ostim("uretim", f"Firma iadeyi teslim aldı: {miktar}", f"{r['firma_ad']} · {B._ad(pr)}", pr["id"])


def _tarih(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    yeni, soz = V.tarih_tr(v["tarih"]), V.tarih_tr(r["soz"])
    _ostim("uretim_tarih", f"{r['firma_ad']} yeni tarih verdi: {yeni}", f"{r['kalem_ad']}, söz verdiği tarih {soz} · {B._ad(pr)}",
           pr["id"], wa=f"{r['firma_ad']} yeni teslim tarihi verdi.\nİş: {r['kalem_ad']} ({B._ad(pr)})\nSöz verdiği tarih: {soz}\n"
                        f"Yeni tarih: {yeni}" + (f"\nNot: {B._kisa(v['notu'], 300)}" if v.get("notu") else ""))


def _tarih_kabul(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    _firmaya(r, pr, "uretim", "OSTİM yeni tarihinizi kabul etti", f"{r['kalem_ad']}: {V.tarih_tr(v['tarih'])}")


def _not(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    _ostim("uretim", f"{r['firma_ad']} not yazdı", f"{B._kisa(v['notu'], 200)} · {B._ad(pr)}", pr["id"])


def _sorun(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    miktar = _miktar(v["adet"], r["birim"])
    _ostim("yetismiyor", f"{r['firma_ad']}: {miktar} yetişmiyor", f"{r['kalem_ad']} · {B._ad(pr)}", pr["id"],
           wa=f"{r['firma_ad']} işin bir bölümünü yetiştiremiyor.\nİş: {r['kalem_ad']} ({B._ad(pr)})\nYetişmeyen: {miktar}\n"
              f"Sebep: {B._kisa(v['sebep'], 300)}\n\nPanelden yedek firma çağırabilirsin.",
           satirlar=[("Firma", r["firma_ad"]), ("Proje", B._ad(pr)), ("Yetişmeyen", miktar), ("Sebep", v["sebep"]),
                     ("Teslim tarihi", V.tarih_tr(r["soz"]))])


def _sorun_kapandi(v: dict) -> None:
    r, pr, _, _ = _pay(v["did"], v["kid"])
    _ostim("uretim", f"{r['firma_ad']} yetişeceğini bildirdi", f"{r['kalem_ad']} · {B._ad(pr)}", pr["id"])


def _teslim_tarihi(v: dict) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, v["pid"])
        s = I.sahip_bilgi(c, pr)
    yeni, eski = V.tarih_tr(v["yeni"]), V.tarih_tr(v["eski"])
    _musteri(pr, s, "teslim_tarihi", f"Yeni teslim tarihiniz {yeni}",
             f"Siparişinizin teslim tarihi {yeni} olarak güncellendi." + (f" OSTİM'in notu: {v['notu']}" if v.get("notu") else ""),
             satirlar=[("Önceki tarih", eski), ("Yeni tarih", yeni)])


# ---------------- yedek firma ----------------
def _yedek_oku(ydid) -> tuple[dict, dict, dict]:
    import sp_yedek
    with V.baglan() as c:
        return sp_yedek.cagri_firmasi(c, ydid)


def _yedek_cagri(v: dict) -> None:
    for ydid in v["idler"]:
        yd, y, pr = _yedek_oku(ydid)
        f, is_ = _firma(yd["firma_anahtar"]), f"{_miktar(y['adet'], y['birim'])} {y['kalem_ad']}"
        teslim = V.tarih_tr(y["teslim"])
        _disari(f["alici"], "yedek", f"Acil iş: {is_}", f"İstenen teslim {teslim} · {B._ad(pr)}", pr["id"], f"#yedek/{ydid}",
                eposta=f["eposta"],
                paragraf="OSTİM acil bir iş için firmanıza soruyor. Yapabiliyorsanız adet, birim fiyat ve tarih yazın; "
                         "yapamıyorsanız \"Yapamam\" demeniz yeterli.",
                satirlar=[("İş", is_), ("Malzeme", y["malzeme"]), ("İstenen teslim", teslim), ("OSTİM'in notu", y["notu"])],
                dugme="Cevap ver", dip="Portala OSTİM'in size ilettiği kullanıcı adıyla giriş yapabilirsiniz.",
                wa=f"OSTİM'den acil iş.\nİş: {is_}" + (f" ({y['malzeme']})" if y["malzeme"] else "")
                   + f"\nİstenen teslim: {teslim}" + (f"\nNot: {B._kisa(y['notu'], 400)}" if y["notu"] else "")
                   + "\n\nYapabilir misiniz? Cevap vermek için:")


def _yedek_cevap(v: dict) -> None:
    yd, y, pr = _yedek_oku(v["ydid"])
    if yd["durum"] == "var":
        cevap = (f"{_miktar(yd['adet'], y['birim'])}, birim fiyat {V.para_tr(yd['birim_fiyat'], pr['para_birimi'])}, "
                 f"teslim {V.tarih_tr(yd['teslim'])}")
        _ostim("yedek_cevap", f"{yd['firma_ad']}: Yaparım", f"{y['kalem_ad']}: {cevap} · {B._ad(pr)}", pr["id"],
               wa=f"{yd['firma_ad']} yedek iş için \"Yaparım\" dedi.\nİş: {y['kalem_ad']} ({B._ad(pr)})\n{cevap}"
                  + (f"\nNot: {B._kisa(yd['notu'], 300)}" if yd["notu"] else ""))
    else:
        _ostim("yedek_cevap", f"{yd['firma_ad']}: Yapamam", f"{y['kalem_ad']} · {B._ad(pr)}", pr["id"])


def _devir(v: dict) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, v["pid"])
        k = c.execute("select ad, birim from kalem where id=?", (v["kalem_id"],)).fetchone()
        kaynak = c.execute("select firma_anahtar from davet where id=?", (v["kaynak_did"],)).fetchone()[0]
    is_, f, teslim = f"{_miktar(v['adet'], k['birim'])} {k['ad']}", _firma(v["firma_anahtar"]), V.tarih_tr(v["teslim"])
    _disari(f["alici"], "devir", f"İş size verildi: {is_}", f"Teslim {teslim} · {B._ad(pr)}", pr["id"], f"#uretimim/{v['hedef_did']}",
            eposta=f["eposta"], paragraf="OSTİM bu işi firmanıza verdi. Üretime başladığınızda portalda işaretleyin.",
            satirlar=[("İş", is_), ("Birim fiyat", V.para_tr(v["birim_fiyat"], pr["para_birimi"])), ("Teslim", teslim)],
            dugme="İşi aç", wa=f"OSTİM bu işi size verdi.\nİş: {is_}\nTeslim: {teslim}")
    kalan = f"Sizde kalan {_miktar(v['kaynak_kalan'], k['birim'])}" if v["kaynak_kalan"] else "Bu işte payınız kalmadı"
    _disari(f"firma:{kaynak}", "devir_cikti", f"Payınız azaldı: {is_}", f"{kalan} · {B._ad(pr)}", pr["id"],
            f"#uretimim/{v['kaynak_did']}" if v["kaynak_kalan"] else "#uretimim", eposta=_firma(kaynak)["eposta"],
            wa=f"Payınız azaldı.\nProje: {B._ad(pr)}\nBaşka firmaya geçen: {is_}\n{kalan}.")
    _yedek_kapandi({"idler": v["kapanan"], "neden": "Bu iş için başka bir firma seçildi. Teşekkür ederiz."})


def _yedek_kapandi(v: dict) -> None:
    for ydid in v["idler"]:
        yd, y, pr = _yedek_oku(ydid)
        f, neden = _firma(yd["firma_anahtar"]), v.get("neden") or "OSTİM bu iş için artık firma aramıyor. Teşekkür ederiz."
        _disari(f["alici"], "yedek_kapandi", f"Acil iş kapandı: {y['kalem_ad']}", neden, pr["id"], f"#yedek/{ydid}",
                eposta=f["eposta"], wa=f"Acil iş kapandı: {y['kalem_ad']}.\n{neden}")


# ---------------- "şu tarihten sonra" ----------------
def _sonra_kabul(v: dict) -> None:
    with V.baglan() as c:
        d = I.davet_satir(c, v["did"])
        pr = I.proje_al(c, d["proje_id"])
    f, gun = _firma(d["firma_anahtar"]), V.tarih_tr(v["baslar"])
    _disari(f["alici"], "sonra_kabul", "OSTİM başlangıç tarihinizi kabul etti", f"{gun} · {B._ad(pr)}", pr["id"],
            f"#davet/{d['id']}", eposta=f["eposta"],
            paragraf=f"{B._ad(pr)} projesi için verdiğiniz başlangıç tarihi ({gun}) kabul edildi. "
                     "Proje kesinleşince payınızı ayrıca bildireceğiz.", satirlar=[("Başlangıç", gun)], dugme="Projeyi aç",
            wa=f"OSTİM başlangıç tarihinizi kabul etti.\nProje: {B._ad(pr)}\nBaşlangıç: {gun}\nİş kesinleşince ayrıca bildireceğiz.")


_ISLER = {"basladi": _basladi, "hazir": _hazir, "sevk": _sevk, "ostim_al": _ostim_al, "musteriye": _musteriye, "teslim": _teslim, "tarih": _tarih,
          "sevk_geri": _sevk_geri, "teslim_sorun": _teslim_sorun, "teslim_cozum": _teslim_cozum, "iade_gonder": _iade_gonder,
          "iade_ostim": _iade_ostim, "iade_firma": _iade_firma, "iade_al": _iade_al,
          "tarih_kabul": _tarih_kabul, "not": _not, "sorun": _sorun, "sorun_kapandi": _sorun_kapandi,
          "teslim_tarihi": _teslim_tarihi, "yedek_cagri": _yedek_cagri, "yedek_cevap": _yedek_cevap, "devir": _devir,
          "yedek_kapandi": _yedek_kapandi, "sonra_kabul": _sonra_kabul}


def gonder(haberler: list[tuple]) -> None:
    """Haberleri yollar. Hata yutulur: iş zaten kayıtlı."""
    for tur, v in haberler:
        try:
            _ISLER[tur](v)
        except Exception:
            log.exception("Üretim bildirimi gönderilemedi: %s", tur)


# ---------------- zamanlı tarama ----------------
def _grupla(rs: list[dict]) -> dict[int, list[dict]]:
    g: dict[int, list] = {}
    for r in rs:
        g.setdefault(r["davet_id"], []).append(r)
    return g


def _ilk_kez(rs: list[dict], anahtar) -> dict[int, list[dict]]:
    """Daha önce uyarılmamış payları davet başına toplar."""
    with V.baglan() as c:
        return _grupla([r for r in rs if B._iz_al(c, f"uretim:{r['davet_id']}:{r['kalem_id']}:{anahtar(r)}")])


def _is_metni(rs: list[dict]) -> str:
    return ", ".join(f"{r['kalem_ad']} ({V.sayi_tr(r['biten'])} / {_miktar(r['atanan'], r['birim'])})" for r in rs)


def _uyar_firma(rs: list[dict], tur: str, baslik: str, cumle: str) -> None:
    r, f = rs[0], _firma(rs[0]["firma_anahtar"])
    _disari(f["alici"], tur, baslik, f"{_is_metni(rs)} · {B._ad(r)}", r["proje_id"], f"#uretimim/{r['davet_id']}",
            eposta=f["eposta"], paragraf=cumle,
            satirlar=[("Proje", B._ad(r)), ("İş", _is_metni(rs))], dugme="Durumu güncelle",
            wa=f"{baslik}.\nProje: {B._ad(r)}\nİş: {_is_metni(rs)}\n{cumle}")


def tara(simdi: float | None = None) -> None:
    """Geciken, tarihi yaklaşan, haber gelmeyen ve riske giren paylar; kapasitesi dolan firmalar. Her uyarı bir kez."""
    saat = datetime.fromtimestamp(simdi or V.simdi(), V.TZ).hour
    if not SAAT[0] <= saat < SAAT[1]:
        return
    with V.baglan() as c:
        rs = U.satirlar(c, durumlar=("uretimde",))
        dolular = [(a, h, f) for a, f in K.yukle(c).items() for h in [K._en_dolu(f["hatlar"])]
                   if h and h["aylar"][0]["is_oran"] >= K.DOLU]
    for ls in _ilk_kez([r for r in rs if r["durum"] == "gecikti"], lambda r: f"gecti:{r['soz']}").values():
        r = ls[0]
        gun = V.tarih_tr(r["soz"])
        _ostim("gecikti", f"{r['firma_ad']} gecikti", f"{_is_metni(ls)} · {B._ad(r)}", r["proje_id"],
               wa=f"{r['firma_ad']} teslim tarihini geçirdi.\nProje: {B._ad(r)}\nİş: {_is_metni(ls)}\nTeslim tarihi: {gun}\n\n"
                  "Panelden yedek firma çağırabilirsin.",
               satirlar=[("Firma", r["firma_ad"]), ("Proje", B._ad(r)), ("İş", _is_metni(ls)), ("Teslim tarihi", gun)])
        _uyar_firma(ls, "gecikti", "Teslim tarihiniz geçti", f"Verdiğiniz teslim tarihi ({gun}) geçti. Son durumu yazın ya da yeni "
                                                             "bir tarih verin; yetişmeyecekse OSTİM başka bir çözüm bulabilir.")
    yakin = [r for r in rs if r["asama"] in ("bekliyor", "uretimde") and r["durum"] not in U.KIRMIZI and r["kalan_gun"] is not None
             and 0 <= r["kalan_gun"] <= YAKIN_GUN]
    for ls in _ilk_kez(yakin, lambda r: f"yakin:{r['soz']}").values():
        kalan = min(r["kalan_gun"] for r in ls)
        _uyar_firma(ls, "sure", "Teslim gününüz bugün" if kalan == 0 else f"Teslim tarihinize {kalan} gün kaldı",
                    "Son durumu portala yazın. Yetişmeyecekse şimdiden bildirmeniz OSTİM'in önlem almasını sağlar.")
    sessiz = [r for r in rs if r["asama"] in ("bekliyor", "uretimde") and r["durum"] not in U.KIRMIZI
              and r["sessiz"] >= U.SESSIZ_GUN]
    for ls in _ilk_kez(sessiz, lambda r: f"sessiz:{V.gun_iso(r['guncelleme']) or r['basla']}:{r['sessiz'] // U.SESSIZ_GUN}").values():
        _uyar_firma(ls, "uretim", "Üretim durumunu güncelleyin", f"{max(r['sessiz'] for r in ls)} gündür güncelleme girmediniz. "
                                                                 "Biten miktarı yazmanız yeterli.")
    for ls in _ilk_kez([r for r in rs if r["durum"] == "riskli"], lambda r: f"riskli:{r['soz']}").values():
        _ostim("uretim", f"Riskli: {ls[0]['firma_ad']}", f"{ls[0]['neden']} · {B._ad(ls[0])}", ls[0]["proje_id"])
    for anahtar, h, f in dolular:
        with V.baglan() as c:
            if not B._iz_al(c, f"kapasite:{anahtar}:{h['aylar'][0]['ay']}:dolu"):
                continue
            ad = K.firma_adi(c, anahtar)
        o = K.ozet(f)
        B.bildir(f"firma:{anahtar}", "kapasite", o["baslik"], o["metin"], None, "#kapasite")
        B.bildir("ostim", "kapasite", f"{ad} bu ay kapasitesine geldi", o["metin"], None, "#kapasite")


if tara not in B.EK_TARAMA:
    B.EK_TARAMA.append(tara)
