"""Sipariş portalı: üretim takibi, yedek firma ve kapasite uçları (panel ve portal).

siparis.py dosya sonunda bu yönlendiriciyi kendi yönlendiricisine ekler. Kurallar sp_uretim, sp_yedek ve sp_kapasite'de;
bildirim ve canlı akış iş commit edildikten sonra gider ve hatası kullanıcının işlemini bozmaz.
"""
import traceback

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

import sp_bildirim as B
import sp_is as I
import sp_kapasite as K
import sp_sevkiyat as SV
import sp_uretim as U
import sp_uretim_haber as H
import sp_veri as V
import sp_yedek as YD
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]


# ---------------- yardımcılar ----------------
def _sessiz(fn, *a) -> None:
    try:
        fn(*a)
    except Exception:
        traceback.print_exc()


def _duyur(pid: int, haberler=(), neden: str = "uretim", firmalar=()) -> None:
    """Haberleri yollar ve açık ekranları yeniler. Yedek işlemleri yalnız OSTİM'e ve ilgili firmalara duyurulur:
    müşteri ve öteki firmalar çağrı açıldığını canlı akıştan da öğrenmez."""
    if haberler:
        _sessiz(H.gonder, list(haberler))
    if neden == "yedek":
        _sessiz(B.yenile, "ostim", pid, neden)
    else:
        _sessiz(B.yenile_proje, pid, neden)
    for a in set(firmalar):
        _sessiz(B.yenile, f"firma:{a}", pid, "yedek")


def _detay(pid: int) -> dict:
    with V.baglan() as c:
        return U.detay(c, pid)


def _firma_detay(did: int, k: dict) -> dict:
    with V.baglan() as c:
        return U.firma_detay(c, *I.davet_al(c, did, k))


def _resim(r: dict, kucuk: bool) -> FileResponse:
    yol = I.dosya_yolu(r["kucuk"] if kucuk else r["yol"])
    if not yol:
        raise I.bulunamadi()
    return FileResponse(yol, media_type="image/jpeg", headers={
        "Content-Disposition": "inline", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"})


def _foto_yukle(did: int, kid: int, dosya: UploadFile | None, notu: str, kim: str, yazan_tur: str, yazan: str) -> dict:
    """Ortak fotoğraf yükleme; yetki önceden denetlenmiştir. Döner: fotoğraf satırı."""
    if dosya is None:
        raise HTTPException(400, "Fotoğraf seç.")
    with V.baglan() as c:
        pid = U.foto_eklenebilir(c, did, kid)["proje_id"]
    Y.hiz_harca("foto", kim, "Kısa sürede çok fotoğraf yüklendi. Biraz sonra tekrar dene.")
    disk = U.foto_diske(pid, U.foto_hazirla(dosya.file))
    try:
        with I.yaz() as c:
            r = U.foto_ekle(c, did, kid, disk, notu, yazan_tur, yazan)
    except BaseException:
        I.dosya_diskten_sil(disk["yol"])
        I.dosya_diskten_sil(disk["kucuk"])
        raise
    _duyur(pid)
    return r


def _foto_sil(r: dict) -> dict:
    I.dosya_diskten_sil(r["yol"])
    I.dosya_diskten_sil(r["kucuk"])
    _duyur(r["proje_id"])
    return {"tamam": True}


# ======================= Panel: üretim =======================
@router.get("/api/panel/uretim")
def panel_uretim(u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        return U.pano(c)


@router.get("/api/panel/proje/{pid}/uretim")
def panel_proje_uretim(pid: int, u: dict = Depends(Y.panel)):
    return _detay(pid)


@router.post("/api/panel/uretim/{did}/{kid}", dependencies=_O)
def panel_uretim_islem(did: int, kid: int, islem: str = Form(""), adet: str = Form(""), tarih: str = Form(""),
                       takip: str = Form(""), notu: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        haber = U.islem_yap(c, did, kid, islem.strip(), adet, tarih, takip, notu, "ostim", u["ad"])
        pid = I.davet_satir(c, did)["proje_id"]
    _duyur(pid, haber)
    return _detay(pid)


@router.post("/api/panel/uretim/{did}/{kid}/yetismiyor", dependencies=_O)
def panel_yetismiyor(did: int, kid: int, adet: str = Form(""), sebep: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        haber = U.yetismiyor(c, did, kid, adet, sebep, "ostim", u["ad"])
        pid = I.davet_satir(c, did)["proje_id"]
    _duyur(pid, haber)
    return _detay(pid)


@router.post("/api/panel/uretim/{did}/{kid}/foto", dependencies=_O)
def panel_foto(did: int, kid: int, dosya: UploadFile | None = File(None), notu: str = Form(""), u: dict = Depends(Y.panel)):
    return U.foto_dis(_foto_yukle(did, kid, dosya, notu, f"panel:{u['ad']}", "ostim", u["ad"]), "panel")


@router.get("/api/panel/uretim-foto/{fid}")
def panel_foto_oku(fid: int, k: str = "", u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        r = U.foto_satir(c, fid)
    return _resim(r, k == "1")


@router.post("/api/panel/uretim-foto/{fid}/musteriye", dependencies=_O)
def panel_foto_musteriye(fid: int, acik: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        r = U.foto_ac(c, fid, I.evet(acik))
    _duyur(r["proje_id"])
    return U.foto_dis(r, "panel")


@router.post("/api/panel/uretim-foto/{fid}/sil", dependencies=_O)
def panel_foto_sil(fid: int, u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        r = U.foto_satir(c, fid)
        U.foto_sil(c, r)
    return _foto_sil(r)


@router.post("/api/panel/proje/{pid}/teslim-tarihi", dependencies=_O)
def panel_teslim_tarihi(pid: int, tarih: str = Form(""), notu: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        t = U.musteri_tarih_yaz(c, I.panel_proje(c, pid), tarih, notu, u["ad"])
    _duyur(pid, [("teslim_tarihi", {"pid": pid, **t})])
    return _detay(pid)


# ======================= Gönderim, teslim alma, sorun ve iade =======================
@router.post("/api/panel/sevkiyat/{sid}", dependencies=_O)
def panel_sevkiyat(sid: int, islem: str = Form(""), tur: str = Form(""), adet: str = Form(""), metin: str = Form(""),
                   takip: str = Form(""), u: dict = Depends(Y.panel)):
    """islem: ostim_al (OSTİM teslim aldı) | musteriye (OSTİM müşteriye yolladı) | teslim | sorun | takip | geri_al"""
    with I.yaz() as c:
        s = SV.al(c, sid)
        v = {"did": s["davet_id"], "kid": s["kalem_id"]}
        if islem == "ostim_al":
            haber = [("ostim_al", {**v, "adet": SV.ostim_al(c, s, u["ad"])})]
        elif islem == "musteriye":
            x = SV.musteriye_gonder(c, s, takip, u["ad"])
            haber = [("musteriye", {**v, "adet": x, "takip": SV.al(c, sid)["musteri_takip"]})]
        elif islem == "teslim":
            haber = [("teslim", {**v, "adet": SV.teslim_al(c, s, "ostim", u["ad"])})]
        elif islem == "sorun":
            t = SV.sorun_bildir(c, s, tur.strip(), adet, metin, "ostim", u["ad"])
            haber = [("teslim_sorun", {"tid": t["id"], "musteriden": False})]
        elif islem == "takip":
            SV.takip_yaz(c, s, takip, "ostim", u["ad"])
            haber = []
        elif islem == "geri_al":
            x = s["alinan"] if s["alinan"] > SV.EPS else s["adet"]
            haber = [("sevk_geri", {**v, "adet": x, "tur": SV.geri_al(c, s, u["ad"])})]
        else:
            raise HTTPException(400, "Geçersiz işlem.")
    _duyur(s["proje_id"], haber)
    return _detay(s["proje_id"])


@router.post("/api/panel/teslim-sorun/{tid}", dependencies=_O)
def panel_teslim_sorun(tid: int, islem: str = Form(""), cozum: str = Form(""), notu: str = Form(""), iade: str = Form(""),
                       takip: str = Form(""), u: dict = Depends(Y.panel)):
    """islem: karar (OSTİM'in kararı) | iade_gonder | iade_ostim | iade_firma | iade_al"""
    with I.yaz() as c:
        if islem == "karar":
            _, s = SV.karar(c, tid, cozum.strip(), notu, I.evet(iade), u["ad"])
            haber = [("teslim_cozum", {"tid": tid})]
        else:
            _, s = SV.iade_ilerlet(c, tid, islem, takip, "ostim", u["ad"])
            haber = [(islem, {"tid": tid, "ostimden": True})]
    _duyur(s["proje_id"], haber)
    return _detay(s["proje_id"])


@router.post("/api/portal/sevkiyat/{sid}", dependencies=_O)
def portal_sevkiyat(sid: int, islem: str = Form(""), tur: str = Form(""), adet: str = Form(""), metin: str = Form(""),
                    takip: str = Form(""), k: dict = Depends(Y.portal_tam)):
    """Müşteri: teslim | sorun. Firma: takip (kargo numarasını düzeltir)."""
    with I.yaz() as c:
        s = SV.al(c, sid)
        sahip = I.sahip_mi(I.proje_al(c, s["proje_id"]), k)
        firma = k["tur"] == "firma" and k.get("firma_anahtar") == s["firma_anahtar"]
        if islem in ("teslim", "sorun") and sahip:
            if islem == "teslim":
                haber = [("teslim", {"did": s["davet_id"], "kid": s["kalem_id"], "adet": SV.teslim_al(c, s, "musteri", k["ad"]),
                                     "musteriden": True})]
            else:
                t = SV.sorun_bildir(c, s, tur.strip(), adet, metin, "musteri", k["ad"])
                haber = [("teslim_sorun", {"tid": t["id"], "musteriden": True})]
                sorun_id = t["id"]
        elif islem == "takip" and firma:
            I.davet_al(c, s["davet_id"], k)
            SV.takip_yaz(c, s, takip, "firma", k["firma_ad"])
            haber = []
        elif sahip or firma:
            raise HTTPException(400, "Geçersiz işlem.")
        else:
            raise I.bulunamadi()
    _duyur(s["proje_id"], haber)
    return {"tamam": True, "sorun_id": locals().get("sorun_id")}


@router.post("/api/portal/teslim-sorun/{tid}", dependencies=_O)
def portal_teslim_sorun(tid: int, islem: str = Form(""), takip: str = Form(""), k: dict = Depends(Y.portal_tam)):
    """İade: müşteri ürünü OSTİM'e yolladığını (iade_gonder), firma OSTİM'den geri aldığını (iade_al) işaretler."""
    with I.yaz() as c:
        _, s = SV.sorun_al(c, tid)
        sahip = I.sahip_mi(I.proje_al(c, s["proje_id"]), k)
        firma = k["tur"] == "firma" and k.get("firma_anahtar") == s["firma_anahtar"]
        if not (sahip if islem == "iade_gonder" else firma and islem == "iade_al"):
            raise I.bulunamadi()
        SV.iade_ilerlet(c, tid, islem, takip, "musteri" if islem == "iade_gonder" else "firma", k["ad"])
    _duyur(s["proje_id"], [(islem, {"tid": tid})])
    return {"tamam": True}


# ======================= Panel: yedek firma =======================
@router.get("/api/panel/uretim/{did}/{kid}/yedek-adaylar")
def panel_yedek_adaylar(did: int, kid: int, u: dict = Depends(Y.panel)):
    return YD.adaylar(did, kid, V.M._index())


@router.post("/api/panel/yedek", dependencies=_O)
def panel_yedek_ac(davet_id: int = Form(...), kalem_id: int = Form(...), adet: str = Form(""), teslim: str = Form(""),
                   sebep: str = Form(""), notu: str = Form(""), firmalar: str = Form(""), u: dict = Depends(Y.panel)):
    F = V.M._index()
    with I.yaz() as c:
        pid, yid, idler = YD.cagri_ac(c, davet_id, kalem_id, adet, teslim, sebep, notu, firmalar, F, u["ad"])
        anahtarlar = _cagrilanlar(c, idler)
    _duyur(pid, [("yedek_cagri", {"idler": idler})], "yedek", anahtarlar)
    return _detay(pid)


def _cagrilanlar(c, idler) -> list[str]:
    return [c.execute("select firma_anahtar from yedek_davet where id=?", (x,)).fetchone()[0] for x in idler]


@router.post("/api/panel/yedek/{yid}/firma", dependencies=_O)
def panel_yedek_firma(yid: int, firmalar: str = Form(""), u: dict = Depends(Y.panel)):
    F = V.M._index()
    with I.yaz() as c:
        pid, idler = YD.firma_ekle(c, yid, firmalar, F, u["ad"])
        anahtarlar = _cagrilanlar(c, idler)
    _duyur(pid, [("yedek_cagri", {"idler": idler})], "yedek", anahtarlar)
    return _detay(pid)


@router.post("/api/panel/yedek/{yid}/kapat", dependencies=_O)
def panel_yedek_kapat(yid: int, u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        pid, idler = YD.kapat(c, yid, u["ad"])
        anahtarlar = _cagrilanlar(c, idler)
    _duyur(pid, [("yedek_kapandi", {"idler": idler})], "yedek", anahtarlar)
    return _detay(pid)


@router.post("/api/panel/yedek-davet/{ydid}/cevap", dependencies=_O)
def panel_yedek_cevap(ydid: int, karar: str = Form(""), adet: str = Form(""), birim_fiyat: str = Form(""),
                      teslim: str = Form(""), notu: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        yd, y, pr = YD.cagri_firmasi(c, ydid)
        YD.cevap(c, yd, y, pr, karar, adet, birim_fiyat, teslim, notu, f"panel:{u['ad']}")
    _duyur(pr["id"], (), "yedek", [yd["firma_anahtar"]])
    return _detay(pr["id"])


@router.post("/api/panel/yedek-davet/{ydid}/sec", dependencies=_O)
def panel_yedek_sec(ydid: int, adet: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        yd, y, pr = YD.cagri_firmasi(c, ydid)
        s = YD.sec(c, yd, y, pr, adet, u["ad"])
        kapanan = _cagrilanlar(c, s["kapanan"])
    _duyur(pr["id"], [("devir", {"pid": pr["id"], **s})], "uretim", [yd["firma_anahtar"], *kapanan])
    return _detay(pr["id"])


# ======================= Panel: "şu tarihten sonra" ve kapasite =======================
@router.post("/api/panel/davet/{did}/sonra-kabul", dependencies=_O)
def panel_sonra_kabul(did: int, u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        d, pr = I.panel_davet(c, did)
        s = I.sonra_kabul(c, d, pr, u["ad"])
    _duyur(pr["id"], [("sonra_kabul", {"did": did, "baslar": s["baslar"]})], "davet")
    with V.baglan() as c:
        return I.proje_panel(c, pr["id"], f"panel:{u['ad']}")


@router.get("/api/panel/kapasite")
def panel_kapasite(u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        return K.pano(c)


def _kapasite_panel(anahtar: str) -> dict:
    with V.baglan() as c:
        return K.firma_dis(c, anahtar, K.firma_adi(c, anahtar), anahtar in I.aktif_hesaplar(c), True)


def _kapasite_yenile(anahtar: str) -> None:
    _sessiz(B.yenile, "ostim", None, "kapasite")
    _sessiz(B.yenile, f"firma:{anahtar}", None, "kapasite")


@router.get("/api/panel/kapasite/firma")
def panel_kapasite_firma(anahtar: str = "", u: dict = Depends(Y.panel)):
    return _kapasite_panel(anahtar.strip())


@router.post("/api/panel/kapasite/firma", dependencies=_O)
def panel_kapasite_kaydet(anahtar: str = Form(""), hatlar: str = Form(""), dolu_bitis: str = Form(""),
                          dolu_not: str = Form(""), u: dict = Depends(Y.panel)):
    anahtar = anahtar.strip()
    with I.yaz() as c:
        K.firma_adi(c, anahtar)
        K.kaydet(c, anahtar, hatlar, dolu_bitis, dolu_not, u["ad"])
    _kapasite_yenile(anahtar)
    return _kapasite_panel(anahtar)


@router.post("/api/panel/kapasite/bag", dependencies=_O)
def panel_kapasite_bag(davet_id: int = Form(...), kalem_id: int = Form(...), kapasite_id: str = Form(""),
                       u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        anahtar = K.bagla(c, davet_id, kalem_id, kapasite_id)
    _kapasite_yenile(anahtar)
    return _kapasite_panel(anahtar)


# ======================= Portal: firmanın üretimi =======================
@router.get("/api/portal/uretimim")
def portal_uretimim(k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        return {**U.firma_listesi(c, k), "kapasite": K.ozet(K.firma(c, k["firma_anahtar"]))}


@router.get("/api/portal/uretim/{did}")
def portal_uretim(did: int, k: dict = Depends(Y.portal_firma)):
    return _firma_detay(did, k)


@router.post("/api/portal/uretim/{did}/{kid}", dependencies=_O)
def portal_uretim_islem(did: int, kid: int, islem: str = Form(""), adet: str = Form(""), tarih: str = Form(""),
                        takip: str = Form(""), notu: str = Form(""), k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        d, pr = I.davet_al(c, did, k)
        haber = U.islem_yap(c, did, kid, islem.strip(), adet, tarih, takip, notu, "firma", k["firma_ad"])
    _duyur(pr["id"], haber)
    return _firma_detay(did, k)


@router.post("/api/portal/uretim/{did}/{kid}/yetismiyor", dependencies=_O)
def portal_yetismiyor(did: int, kid: int, adet: str = Form(""), sebep: str = Form(""), k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        d, pr = I.davet_al(c, did, k)
        haber = U.yetismiyor(c, did, kid, adet, sebep, "firma", k["firma_ad"])
    _duyur(pr["id"], haber)
    return _firma_detay(did, k)


@router.post("/api/portal/uretim/{did}/{kid}/foto", dependencies=_O)
def portal_foto(did: int, kid: int, dosya: UploadFile | None = File(None), notu: str = Form(""),
                k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        I.davet_al(c, did, k)
    return U.foto_dis(_foto_yukle(did, kid, dosya, notu, k["alici"], "firma", k["firma_ad"]), "firma")


@router.get("/api/portal/uretim-foto/{fid}")
def portal_foto_oku(fid: int, k: str = "", kim: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        r, _ = U.portal_foto_al(c, fid, kim)
    return _resim(r, k == "1")


@router.post("/api/portal/uretim-foto/{fid}/sil", dependencies=_O)
def portal_foto_sil(fid: int, k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        r, bakan = U.portal_foto_al(c, fid, k)
        if bakan != "firma":
            raise I.bulunamadi()
        if not U.foto_dis(r, "firma")["silinebilir"]:
            raise HTTPException(409, "Bu fotoğrafı artık silemezsiniz; OSTİM kullanıyor.")
        U.foto_sil(c, r)
    return _foto_sil(r)


# ======================= Portal: acil işler =======================
@router.get("/api/portal/yedekler")
def portal_yedekler(k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        return {"yedekler": YD.firma_listesi(c, k)}


def _yedek_gorunum(ydid: int, k: dict) -> dict:
    with V.baglan() as c:
        return YD.firma_gorunumu(c, *YD.cagri_firmasi(c, ydid), k)


@router.get("/api/portal/yedek/{ydid}")
def portal_yedek(ydid: int, k: dict = Depends(Y.portal_firma)):
    return _yedek_gorunum(ydid, k)


@router.post("/api/portal/yedek/{ydid}/cevap", dependencies=_O)
def portal_yedek_cevap(ydid: int, karar: str = Form(""), adet: str = Form(""), birim_fiyat: str = Form(""),
                       teslim: str = Form(""), notu: str = Form(""), k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        yd, y, pr = YD.cagri_firmasi(c, ydid)
        if yd["firma_anahtar"] != k["firma_anahtar"]:
            raise I.bulunamadi()
        YD.cevap(c, yd, y, pr, karar, adet, birim_fiyat, teslim, notu, f"portal:{k['kullanici_adi']}")
    _duyur(pr["id"], [("yedek_cevap", {"ydid": ydid})], "yedek", [yd["firma_anahtar"]])
    return _yedek_gorunum(ydid, k)


# ======================= Portal: kapasite =======================
def _kapasite_portal(k: dict) -> dict:
    with V.baglan() as c:
        return K.firma_dis(c, k["firma_anahtar"], k["firma_ad"], True, False)


@router.get("/api/portal/kapasite")
def portal_kapasite(k: dict = Depends(Y.portal_firma)):
    return _kapasite_portal(k)


@router.post("/api/portal/kapasite", dependencies=_O)
def portal_kapasite_kaydet(hatlar: str = Form(""), dolu_bitis: str = Form(""), dolu_not: str = Form(""),
                           k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        K.kaydet(c, k["firma_anahtar"], hatlar, dolu_bitis, dolu_not, "firma")
    _kapasite_yenile(k["firma_anahtar"])
    return _kapasite_portal(k)


@router.post("/api/portal/kapasite/bag", dependencies=_O)
def portal_kapasite_bag(davet_id: int = Form(...), kalem_id: int = Form(...), kapasite_id: str = Form(""),
                        k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        K.bagla(c, davet_id, kalem_id, kapasite_id, k["firma_anahtar"])
    _kapasite_yenile(k["firma_anahtar"])
    return _kapasite_portal(k)
