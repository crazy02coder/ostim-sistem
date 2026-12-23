"""Sipariş portalı: kalite belgeleri (ölçüm raporu, ilk parça onayı, malzeme sertifikası) ve OSTİM onayı kapısı.

Müşteri talep açarken belge isteyebilir. Firma belgeyi yükler, OSTİM onaylar. Kapı açıkken OSTİM'deki mal, OSTİM onayı
verilmeden müşteriye gönderilemez. Kapı iş bazında açılır kapanır; seçilmemişse istenen belge varsa açıktır.
Firma belgesinde firmanın adı olabileceği için müşteri belgeyi ancak OSTİM açarsa görür.
"""
import json
import traceback

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

import sp_bildirim as B
import sp_is as I
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]
TUR = {"olcum": "Ölçüm raporu", "ilk_parca": "İlk parça onayı", "sertifika": "Malzeme sertifikası"}
BELGE_SINIR = 60          # bir projede en çok belge


def _sessiz(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        traceback.print_exc()


# ---------------- istek ve kapı ----------------
def istek(pr: dict) -> dict:
    k = V.jyukle(pr.get("kalite") or "", {})
    k = k if isinstance(k, dict) else {}
    return {**{t: bool(k.get(t)) for t in TUR}, "notu": str(k.get("notu") or "")}


def istek_yaz(c, pid, ham) -> None:
    """ham: JSON {olcum, ilk_parca, sertifika, notu}; None ise dokunmaz."""
    if ham is None:
        return
    try:
        k = json.loads(ham) if str(ham).strip() else {}
    except ValueError:
        k = None
    if not isinstance(k, dict):
        raise HTTPException(400, "Kalite istekleri okunamadı.")
    v = {t: I.evet(k.get(t)) for t in TUR}
    v["notu"] = I.metin(k.get("notu"), 0, 500, "Kalite notu en çok 500 harf olmalı.", cok=True)
    c.execute("update proje set kalite=? where id=?", (json.dumps(v, ensure_ascii=False), pid))


def istenen(pr: dict) -> list[str]:
    k = istek(pr)
    return [t for t in TUR if k[t]]


def kapi_acik(pr: dict) -> bool:
    return bool(pr["kalite_kapi"]) if pr.get("kalite_kapi") is not None else bool(istenen(pr))


def eksik_belge(c, pr: dict, s: dict) -> list[str]:
    """Bu gönderim için istenip OSTİM'in onaylamadığı belge türleri."""
    var = {r[0] for r in c.execute("select tur from kalite_belge where davet_id=? and durum='onay' and (kalem_id is null or kalem_id=?)",
                                   (s["davet_id"], s["kalem_id"]))}
    return [t for t in istenen(pr) if t not in var]


def kapi_denetle(c, s: dict) -> None:
    """OSTİM'deki mal müşteriye çıkarken çağrılır."""
    if s["kalem_tur"] in V.DIJITAL or s.get("kalite_z"):
        return
    pr = I.proje_al(c, s["proje_id"])
    if kapi_acik(pr):
        raise HTTPException(409, "Bu iş OSTİM onayı istiyor. Önce ürünü kontrol edip OSTİM onayını ver.")


# ---------------- görünüm ----------------
def _belge(r, kim: str) -> dict:
    kok = "/api/panel" if kim == "panel" else "/api/portal"
    x = {"id": r["id"], "tur": r["tur"], "tur_ad": TUR.get(r["tur"], r["tur"]), "kalem_id": r["kalem_id"], "kalem_ad": r["kalem_ad"] or "",
         "durum": r["durum"], "olusturma": r["olusturma"], "karar_z": r["karar_z"], "url": f"{kok}/kalite-dosya/{r['id']}"}
    if kim == "musteri":
        return x                      # dosya adı firmayı ele verebilir
    x.update(ad=r["ad"], notu=r["notu"], neden=r["neden"])
    if kim == "panel":
        x.update(davet_id=r["davet_id"], firma_ad=r["firma_ad"], yukleyen=r["yukleyen"], karar_veren=r["karar_veren"],
                 musteriye_acik=bool(r["musteriye_acik"]))
    return x


_SQL = ("select b.*, d.firma_ad, d.firma_anahtar, k.ad kalem_ad from kalite_belge b join davet d on d.id=b.davet_id "
        "left join kalem k on k.id=b.kalem_id where ")


def gorunum(c, pr: dict, kim: str, did=None) -> dict:
    ek, deg = "", []
    if kim == "firma":
        ek, deg = " and b.davet_id=?", [did]
    elif kim == "musteri":
        ek = " and b.durum='onay' and b.musteriye_acik=1"
    out = {"istek": istek(pr), "istenen": [{"tur": t, "ad": TUR[t]} for t in istenen(pr)], "kapi": kapi_acik(pr), "durum": pr["durum"],
           "belgeler": [_belge(r, kim) for r in c.execute(_SQL + "b.proje_id=?" + ek + " order by b.id desc", (pr["id"], *deg))]}
    if kim == "panel":
        out["kapi_elle"] = pr.get("kalite_kapi") is not None
        out["firmalar"] = [dict(r) for r in c.execute(
            "select distinct d.id davet_id, d.firma_ad from davet d join davet_kalem dk on dk.davet_id=d.id "
            "where d.proje_id=? and d.durum='kabul' and dk.atanan>0 order by d.firma_ad", (pr["id"],))]
        out["gonderimler"] = []
        for r in c.execute("select s.*, k.ad kalem_ad, k.birim, k.tur kalem_tur, d.firma_ad from sevkiyat s join kalem k on k.id=s.kalem_id "
                           "join davet d on d.id=s.davet_id where s.proje_id=? and s.iptal=0 and s.yer='ostimde' order by s.id", (pr["id"],)):
            s = dict(r)
            out["gonderimler"].append({"id": s["id"], "kalem_ad": s["kalem_ad"], "birim": s["birim"], "firma_ad": s["firma_ad"],
                                       "adet": s["adet"] - s["geri"], "kalite_z": s["kalite_z"], "kalite_veren": s["kalite_veren"],
                                       "eksik": [TUR[t] for t in eksik_belge(c, pr, s)]})
    elif kim == "firma":
        out["yuklenebilir"] = pr["durum"] == "uretimde" and _payli(c, did)
        out["kalemler"] = [dict(r) for r in c.execute("select k.id, k.ad from davet_kalem dk join kalem k on k.id=dk.kalem_id "
                                                      "where dk.davet_id=? and dk.atanan>0 order by k.sira", (did,))]
    return out


def _payli(c, did) -> bool:
    return bool(c.execute("select 1 from davet d join davet_kalem dk on dk.davet_id=d.id where d.id=? and d.durum='kabul' "
                          "and dk.atanan>0", (did,)).fetchone())


def _panel_gorunum(pid) -> dict:
    with V.baglan() as c:
        return gorunum(c, I.panel_proje(c, pid), "panel")


# ---------------- belge yükleme ----------------
def _yukle(pid: int, did: int, tur: str, kalem_id: str, notu: str, dosya, yukleyen_tur: str, yukleyen: str) -> int:
    if tur not in TUR:
        raise HTTPException(400, "Belge türünü seç.")
    if dosya is None:
        raise HTTPException(400, "Dosya seç.")
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    kid = I.tam_sayi(kalem_id)
    with V.baglan() as c:
        if not c.execute("select 1 from davet where id=? and proje_id=?", (did, pid)).fetchone() or not _payli(c, did):
            raise HTTPException(409, "Belge yalnız iş verilen firma için eklenebilir.")
        if kid and not c.execute("select 1 from davet_kalem where davet_id=? and kalem_id=? and atanan>0", (did, kid)).fetchone():
            raise HTTPException(400, "Kalem bu firmaya verilmemiş.")
        if c.execute("select count(*) from kalite_belge where proje_id=?", (pid,)).fetchone()[0] >= BELGE_SINIR:
            raise HTTPException(409, f"Bir projede en çok {BELGE_SINIR} kalite belgesi olabilir.")
    r = I.dosya_yaz(dosya.file, dosya.filename, pid)
    if r["mime"] != "application/pdf" and not r["mime"].startswith("image/"):
        I.dosya_diskten_sil(r["yol"])
        raise HTTPException(415, "Belge PDF ya da fotoğraf olmalı.")
    try:
        with I.yaz() as c:
            return c.execute("insert into kalite_belge(proje_id, davet_id, kalem_id, tur, ad, mime, boyut, yol, notu, yukleyen_tur, "
                             "yukleyen, olusturma) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                             (pid, did, kid or None, tur, r["ad"], r["mime"], r["boyut"], r["yol"], notu, yukleyen_tur, yukleyen,
                              V.simdi())).lastrowid
    except BaseException:
        I.dosya_diskten_sil(r["yol"])
        raise


def _dosya(r) -> FileResponse:
    y = I.dosya_yolu(r["yol"])
    if not y:
        raise I.bulunamadi()
    return FileResponse(y, media_type=r["mime"], headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                                                          "Content-Disposition": f'inline; filename="belge-{r["id"]}{y.suffix}"'})


# ---------------- panel ----------------
@router.get("/api/panel/proje/{pid}/kalite")
def panel_kalite(pid: int, u: dict = Depends(Y.panel)):
    return _panel_gorunum(pid)


@router.post("/api/panel/proje/{pid}/kalite", dependencies=_O)
def panel_kalite_yaz(pid: int, istek_json: str | None = Form(None), kapi: str | None = Form(None), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        I.panel_proje(c, pid)
        istek_yaz(c, pid, istek_json)
        if kapi is not None:
            c.execute("update proje set kalite_kapi=? where id=?", (1 if I.evet(kapi) else 0, pid))
    _sessiz(B.yenile_proje, pid, "uretim")
    return _panel_gorunum(pid)


@router.post("/api/panel/proje/{pid}/kalite-belge", dependencies=_O)
def panel_belge_yukle(pid: int, davet_id: str = Form(""), tur: str = Form(""), kalem_id: str = Form(""), notu: str = Form(""),
                      dosya: UploadFile | None = File(None), u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        I.panel_proje(c, pid)
    _yukle(pid, I.tam_sayi(davet_id) or 0, tur, kalem_id, notu, dosya, "ostim", u["ad"])
    return _panel_gorunum(pid)


@router.post("/api/panel/kalite-belge/{bid}", dependencies=_O)
def panel_belge_karar(bid: int, islem: str = Form(""), neden: str = Form(""), u: dict = Depends(Y.panel)):
    """islem: onay | ret | ac (müşteri görsün) | kapat"""
    with I.yaz() as c:
        r = V.satir(c.execute(_SQL + "b.id=?", (bid,)).fetchone())
        if not r:
            raise I.bulunamadi()
        pr = I.proje_al(c, r["proje_id"])
        if islem in ("onay", "ret"):
            neden = I.metin(neden, 3 if islem == "ret" else 0, 500, "Nedeni kısaca yaz (3-500 harf).", cok=True)
            c.execute("update kalite_belge set durum=?, neden=?, karar_veren=?, karar_z=?, musteriye_acik=case when ?='ret' then 0 "
                      "else musteriye_acik end where id=?", (islem, neden, u["ad"], V.simdi(), islem, bid))
        elif islem in ("ac", "kapat"):
            if islem == "ac" and r["durum"] != "onay":
                raise HTTPException(409, "Önce belgeyi onayla.")
            c.execute("update kalite_belge set musteriye_acik=? where id=?", (1 if islem == "ac" else 0, bid))
        else:
            raise HTTPException(400, "Geçersiz işlem.")
        sahip = I.sahip_bilgi(c, pr)["alici"]
    ad, tur = f"{pr['kod']} {pr['baslik']}", TUR.get(r["tur"], "Belge")
    if islem in ("onay", "ret"):
        ek = " Seri üretime geçebilirsiniz." if islem == "onay" and r["tur"] == "ilk_parca" else ""
        _sessiz(B.bildir, "firma:" + r["firma_anahtar"], "kalite", f"{tur}: OSTİM {'onayladı' if islem == 'onay' else 'onaylamadı'}",
                f"{ad}.{ek}{' ' + neden if neden else ''}", pr["id"], f"#davet/{r['davet_id']}")
    elif islem == "ac":
        _sessiz(B.bildir, sahip, "kalite", f"{tur} hazır", ad, pr["id"], f"#talep/{pr['id']}")
    _sessiz(B.yenile_proje, pr["id"], "uretim")
    return _panel_gorunum(pr["id"])


@router.post("/api/panel/sevkiyat/{sid}/kalite", dependencies=_O)
def panel_sevkiyat_onay(sid: int, islem: str = Form("onay"), notu: str = Form(""), u: dict = Depends(Y.panel)):
    """OSTİM onayı: ürün OSTİM'deyken verilir ya da geri alınır."""
    import sp_sevkiyat as SV
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    with I.yaz() as c:
        s = SV.al(c, sid)
        pr = I.proje_al(c, s["proje_id"])
        if s["yer"] != "ostimde":
            raise HTTPException(409, "OSTİM onayı ürün OSTİM'deyken verilir.")
        if islem == "onay":
            eksik = eksik_belge(c, pr, s)
            if eksik:
                raise HTTPException(409, "Önce şu belgeleri onayla: " + ", ".join(TUR[t] for t in eksik) + ".")
            if s["sorunlu"] > SV.EPS:
                raise HTTPException(409, "Önce sorunlu ürün için ne yapılacağına karar ver.")
            c.execute("update sevkiyat set kalite_z=?, kalite_veren=?, kalite_not=? where id=?", (V.simdi(), u["ad"], notu, sid))
        elif islem == "geri":
            c.execute("update sevkiyat set kalite_z=null, kalite_veren='', kalite_not='' where id=?", (sid,))
        else:
            raise HTTPException(400, "Geçersiz işlem.")
        SV._kayit(c, s, "kalite", "", "ostim", u["ad"], None,
                  "OSTİM onayı verildi." + (f" Not: {notu}" if notu else "") if islem == "onay" else "OSTİM onayı geri alındı.")
    _sessiz(B.yenile_proje, pr["id"], "uretim")
    return _panel_gorunum(pr["id"])


@router.get("/api/panel/kalite-dosya/{bid}")
def panel_kalite_dosya(bid: int, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        r = V.satir(c.execute(_SQL + "b.id=?", (bid,)).fetchone())
    if not r:
        raise I.bulunamadi()
    return _dosya(r)


# ---------------- portal ----------------
@router.get("/api/portal/talep/{pid}/kalite")
def portal_kalite(pid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        return gorunum(c, I.talep_al(c, pid, k), "musteri")


@router.get("/api/portal/davet/{did}/kalite")
def portal_davet_kalite(did: int, k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        _, pr = I.davet_al(c, did, k)
        return gorunum(c, pr, "firma", did)


@router.post("/api/portal/davet/{did}/kalite", dependencies=_O)
def portal_davet_belge(did: int, tur: str = Form(""), kalem_id: str = Form(""), notu: str = Form(""),
                       dosya: UploadFile | None = File(None), k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        _, pr = I.davet_al(c, did, k)
    if pr["durum"] != "uretimde":
        raise HTTPException(409, "Belge yalnız üretim sürerken yüklenebilir.")
    Y.hiz_harca("foto", k["alici"], "Kısa sürede çok dosya yüklendi. Biraz sonra tekrar deneyin.")
    _yukle(pr["id"], did, tur, kalem_id, notu, dosya, "firma", k["ad"])
    _sessiz(B.bildir, "ostim", "kalite", f"{TUR[tur]} geldi", f"{pr['kod']} {pr['baslik']}. {k['firma_ad']} yükledi, onayını bekliyor.",
            pr["id"], f"#projeler?id={pr['id']}&s=uretim")
    _sessiz(B.yenile, "ostim", pr["id"], "uretim")
    with V.baglan() as c:
        return gorunum(c, I.proje_al(c, pr["id"]), "firma", did)


@router.get("/api/portal/kalite-dosya/{bid}")
def portal_kalite_dosya(bid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        r = V.satir(c.execute(_SQL + "b.id=?", (bid,)).fetchone())
        if not r:
            raise I.bulunamadi()
        firma = k["tur"] == "firma" and k.get("firma_anahtar") == r["firma_anahtar"]
        sahip = I.sahip_mi(I.proje_al(c, r["proje_id"]), k) and r["durum"] == "onay" and r["musteriye_acik"]
    if not (firma or sahip):
        raise I.bulunamadi()
    return _dosya(r)
