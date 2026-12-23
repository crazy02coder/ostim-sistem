"""Sipariş portalı ekleri: ödeme takibi, firma karnesi, bekleyen mal uyarısı, aylık rapor, puan, tekrar sipariş,
hasar fotoğrafı, müşteri şifre sıfırlama, teslimat adresi.

Müşteri havaleyi yapıp bildirir (dekont isteğe bağlı); OSTİM onaylayınca alınan ödeme olur.
Ödemeler elle işlenir (gerçek ödeme altyapısı yok): OSTİM 'müşteri şu kadar ödedi', 'firmaya şu kadar ödendi' yazar,
sistem farkı hesaplar. siparis.py bu modülün router'ını ekler; import edilince uyarı taraması B.EK_TARAMA'ya girer.
"""
import csv
import html
import io
import secrets
import threading
import time
import traceback
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

import sp_bildirim as B
import sp_is as I
import sp_sevkiyat as SV
import sp_uretim as U
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]
EPS = 1e-9
SORUN_FOTO_SINIR = 6
UYARI_GUN = {"ostime": 3, "ostimde": 2, "musteri": 7, "sorun": 2}   # bu kadar gün beklerse OSTİM'e hatırlatma


def _sessiz(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        traceback.print_exc()


def _tl(x) -> str:
    return f"{(x or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _iso(z) -> str:
    return datetime.fromtimestamp(z).date().isoformat() if z else ""


def _duyur(pid) -> None:
    _sessiz(B.yenile_proje, pid, "uretim")


# ======================= ödeme =======================
def _firma_borclari(c, pid) -> list[dict]:
    """Projede iş alan firmalar: hak ediş = atanan x birim fiyat."""
    return [dict(r) for r in c.execute(
        "select d.id davet_id, d.firma_anahtar, d.firma_ad, coalesce(sum(dk.atanan*coalesce(dk.birim_fiyat,0)),0) borc "
        "from davet d join davet_kalem dk on dk.davet_id=d.id where d.proje_id=? and d.durum='kabul' and dk.atanan>0 "
        "group by d.id order by d.firma_ad", (pid,))]


def odeme_ozet(c, pid) -> dict:
    pr = I.proje_al(c, pid)
    if not pr:
        raise I.bulunamadi()
    satirlar = [dict(r) for r in c.execute("select * from odeme where proje_id=? order by tarih, id", (pid,))]
    onayli = pr["durum"] in ("uretimde", "tamamlandi")
    alinacak = (pr["teklif_tutar"] or 0) if onayli else 0
    alinan = sum(o["tutar"] for o in satirlar if o["tur"] == "musteri")
    firmalar = []
    for f in _firma_borclari(c, pid) if onayli else []:
        od = sum(o["tutar"] for o in satirlar if o["tur"] == "firma" and o["davet_id"] == f["davet_id"])
        firmalar.append({**f, "borc": round(f["borc"], 2), "odenen": round(od, 2), "kalan": round(f["borc"] - od, 2)})
    borc = sum(f["borc"] for f in firmalar)
    odenen = sum(f["odenen"] for f in firmalar)
    ad = {f["davet_id"]: f["firma_ad"] for f in firmalar}
    for o in satirlar:
        o["firma_ad"] = ad.get(o["davet_id"], "") if o["tur"] == "firma" else ""
    return {"proje_id": pid, "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"], "para_birimi": pr["para_birimi"],
            "onayli": onayli, "musteri": {"alinacak": round(alinacak, 2), "alinan": round(alinan, 2), "kalan": round(alinacak - alinan, 2)},
            "firmalar": firmalar, "firma_borc": round(borc, 2), "firma_odenen": round(odenen, 2), "firma_kalan": round(borc - odenen, 2),
            "ostim_pay": round(alinacak - borc, 2), "kasada": round(alinan - odenen, 2), "satirlar": satirlar,
            "bildirimler": _odeme_bildirimleri(c, pid)}


def _odeme_bildirimleri(c, pid) -> list[dict]:
    l = [dict(r) for r in c.execute("select id, tutar, tarih, aciklama, dekont_yol, durum, neden, bildiren, karar_veren, olusturma, karar_z "
                                    "from odeme_bildirim where proje_id=? order by id desc", (pid,))]
    for b in l:
        b["dekont"] = bool(b.pop("dekont_yol"))
    return l


@router.get("/api/panel/proje/{pid}/odeme")
def panel_odeme(pid: int, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        return odeme_ozet(c, pid)


@router.post("/api/panel/proje/{pid}/odeme", dependencies=_O)
def panel_odeme_ekle(pid: int, tur: str = Form(""), davet_id: str = Form(""), tutar: str = Form(""), tarih: str = Form(""),
                     aciklama: str = Form(""), u: dict = Depends(Y.panel)):
    if tur not in ("musteri", "firma"):
        raise HTTPException(400, "Ödeme türünü seç: müşteriden alınan ya da firmaya ödenen.")
    t = I.sayi_oku(tutar)
    if t is None or not 0 < t <= 1e12:
        raise HTTPException(400, "Tutar 0'dan büyük olmalı.")
    tarih = (tarih or "").strip() or date.today().isoformat()
    if not V.iso_tarih(tarih):
        raise HTTPException(400, "Tarih geçerli değil.")
    aciklama = I.metin(aciklama, 0, 300, "Açıklama en çok 300 harf olmalı.")
    with I.yaz() as c:
        pr = I.panel_proje(c, pid)
        did = None
        if tur == "firma":
            did = I.tam_sayi(davet_id)
            if not any(f["davet_id"] == did for f in _firma_borclari(c, pid)):
                raise HTTPException(400, "Ödenen firmayı seç.")
        c.execute("insert into odeme(proje_id, tur, davet_id, tutar, tarih, aciklama, kaydeden, olusturma) values (?,?,?,?,?,?,?,?)",
                  (pr["id"], tur, did, round(t, 2), tarih, aciklama, u["ad"], V.simdi()))
        f = next(f for f in _firma_borclari(c, pid) if f["davet_id"] == did) if did else None
    # after commit: bildir() writes on its own connection and would wait for this write lock
    if f:
        _sessiz(B.bildir, f"firma:{f['firma_anahtar']}", "odeme", "Ödeme yapıldı",
                f"{pr['kod']} için {_tl(t)} {pr['para_birimi']} ödendi.", pid, "#odemelerim")
    _duyur(pid)
    with V.baglan() as c:
        return odeme_ozet(c, pid)


@router.post("/api/panel/odeme/{oid}/sil", dependencies=_O)
def panel_odeme_sil(oid: int, u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        r = c.execute("select proje_id from odeme where id=?", (oid,)).fetchone()
        if not r:
            raise I.bulunamadi()
        c.execute("delete from odeme where id=?", (oid,))
        # the customer's notice goes back to the approval queue
        c.execute("update odeme_bildirim set durum='bekliyor', odeme_id=null, karar_z=null, karar_veren='' where odeme_id=?", (oid,))
    _duyur(r["proje_id"])
    with V.baglan() as c:
        return odeme_ozet(c, r["proje_id"])


@router.get("/api/panel/odemeler")
def panel_odemeler(u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        pids = [r[0] for r in c.execute("select id from proje where durum in ('uretimde','tamamlandi') order by karar_tarih desc")]
        l = [odeme_ozet(c, p) for p in pids]
    for o in l:
        o.pop("satirlar", None)
        o["bekleyen_bildirim"] = sum(1 for b in o.pop("bildirimler") if b["durum"] == "bekliyor")
    top = lambda f: round(sum(f(o) for o in l), 2)
    return {"projeler": l, "toplam": {"alinacak": top(lambda o: o["musteri"]["alinacak"]), "alinan": top(lambda o: o["musteri"]["alinan"]),
            "firma_borc": top(lambda o: o["firma_borc"]), "firma_odenen": top(lambda o: o["firma_odenen"]),
            "ostim_pay": top(lambda o: o["ostim_pay"]), "kasada": top(lambda o: o["kasada"])}}


# ---- müşterinin havale bildirimi ----
BILDIRIM_BEKLEYEN = 5      # bir projede aynı anda onay bekleyebilecek bildirim
DEKONT_TUR = ("image/jpeg", "image/png", "image/webp", "application/pdf")


def _musteri_odeme(c, pr: dict) -> dict:
    """Müşterinin ödeme görünümü: ne kadar, nereye, ne ödendi. Firma payları ve OSTİM payı burada yoktur."""
    a = V.ayar()
    o = odeme_ozet(c, pr["id"])
    m = o["musteri"]
    pesinat = round(m["alinacak"] * a["pesinat"] / 100, 2)
    for b in o["bildirimler"]:
        b.pop("karar_veren", None)
    return {"onayli": o["onayli"], "kod": pr["kod"], "para_birimi": pr["para_birimi"], **m,
            "pesinat_oran": a["pesinat"], "pesinat_kalan": max(0, round(pesinat - m["alinan"], 2)),
            "hesap": {"banka": a["banka"], "iban": a["iban"], "ad": a["hesap_ad"]} if a["iban"] else None,
            "odemeler": [{"tutar": x["tutar"], "tarih": x["tarih"]} for x in o["satirlar"] if x["tur"] == "musteri"],
            "bildirimler": o["bildirimler"]}


@router.get("/api/portal/talep/{pid}/odeme")
def portal_odeme(pid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        return _musteri_odeme(c, I.talep_al(c, pid, k))


@router.post("/api/portal/talep/{pid}/odeme", dependencies=_O)
def portal_odeme_bildir(pid: int, tutar: str = Form(""), tarih: str = Form(""), aciklama: str = Form(""),
                        dekont: UploadFile | None = File(None), k: dict = Depends(Y.portal_tam)):
    t = I.sayi_oku(tutar)
    if t is None or not 0 < t <= 1e12:
        raise HTTPException(400, "Yatırdığınız tutarı yazın.")
    tarih = (tarih or "").strip() or date.today().isoformat()
    if not V.iso_tarih(tarih) or tarih > date.today().isoformat():
        raise HTTPException(400, "Ödeme tarihi geçerli değil.")
    aciklama = I.metin(aciklama, 0, 300, "Not en çok 300 harf olmalı.")

    def denetle(c) -> dict:
        pr = I.talep_al(c, pid, k)
        if pr["durum"] not in ("uretimde", "tamamlandi"):
            raise HTTPException(409, "Ödeme bildirimi teklifi onayladıktan sonra açılır.")
        if c.execute("select count(*) from odeme_bildirim where proje_id=? and durum='bekliyor'", (pid,)).fetchone()[0] >= BILDIRIM_BEKLEYEN:
            raise HTTPException(409, "Onay bekleyen bildirimleriniz var. OSTİM onları kontrol edince yenisini ekleyebilirsiniz.")
        return pr

    with V.baglan() as c:
        denetle(c)
    kayit = I.dosya_yaz(dekont.file, dekont.filename, pid) if dekont is not None and dekont.filename else None
    try:
        if kayit and kayit["mime"] not in DEKONT_TUR:
            raise HTTPException(415, "Dekont PDF ya da fotoğraf olmalı.")
        with I.yaz() as c:
            pr = denetle(c)
            c.execute("insert into odeme_bildirim(proje_id, tutar, tarih, aciklama, dekont_yol, dekont_ad, dekont_mime, bildiren, olusturma) "
                      "values (?,?,?,?,?,?,?,?,?)", (pid, round(t, 2), tarih, aciklama, kayit["yol"] if kayit else "",
                                                     kayit["ad"] if kayit else "", kayit["mime"] if kayit else "", k["unvan"], V.simdi()))
    except BaseException:
        if kayit:
            kayit["tam"].unlink(missing_ok=True)
        raise
    _sessiz(B.bildir, "ostim", "odeme", "Müşteri ödeme yaptığını bildirdi",
            f"{pr['kod']}: {_tl(t)} {pr['para_birimi']}{', dekont ekli' if kayit else ''}. Hesabı kontrol edip onayla.", pid, f"#projeler?id={pid}")
    _duyur(pid)
    with V.baglan() as c:
        return _musteri_odeme(c, I.talep_al(c, pid, k))


@router.post("/api/panel/odeme-bildirim/{bid}", dependencies=_O)
def panel_odeme_bildirim(bid: int, karar: str = Form(""), neden: str = Form(""), u: dict = Depends(Y.panel)):
    if karar not in ("onay", "ret"):
        raise HTTPException(400, "Karar seç: onay ya da ret.")
    neden = I.metin(neden, 0, 300, "Neden en çok 300 harf olmalı.")
    if karar == "ret" and not neden:
        raise HTTPException(400, "Müşteriye gösterilecek nedeni yaz.")
    with I.yaz() as c:
        b = V.satir(c.execute("select * from odeme_bildirim where id=?", (bid,)).fetchone())
        if not b:
            raise I.bulunamadi()
        if b["durum"] != "bekliyor":
            raise HTTPException(409, "Bu bildirim zaten sonuçlanmış.")
        pr = I.panel_proje(c, b["proje_id"])
        oid = None
        if karar == "onay":
            oid = c.execute("insert into odeme(proje_id, tur, tutar, tarih, aciklama, kaydeden, olusturma) values (?,'musteri',?,?,?,?,?)",
                            (pr["id"], b["tutar"], b["tarih"], b["aciklama"] or "Müşteri havalesi", u["ad"], V.simdi())).lastrowid
        c.execute("update odeme_bildirim set durum=?, neden=?, odeme_id=?, karar_veren=?, karar_z=? where id=?",
                  (karar, neden, oid, u["ad"], V.simdi(), bid))
        alici = B._sahip_alici(c, pr["sahip_tur"], pr["sahip_id"])
    para = f"{_tl(b['tutar'])} {pr['para_birimi']}"
    _sessiz(B.bildir, alici, "odeme", "Ödemeniz onaylandı" if karar == "onay" else "Ödemeniz onaylanmadı",
            f"{pr['kod']}: {para}." + (f" {neden}" if neden else ""), pr["id"], f"#talep/{pr['id']}")
    _duyur(pr["id"])
    with V.baglan() as c:
        return odeme_ozet(c, pr["id"])


def _dekont_ver(b):
    import siparis
    if not b or not b["dekont_yol"]:
        raise I.bulunamadi()
    return siparis._dosya_yaniti({"yol": b["dekont_yol"], "ad": b["dekont_ad"], "mime": b["dekont_mime"]})


@router.get("/api/panel/dekont/{bid}")
def panel_dekont(bid: int, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        return _dekont_ver(c.execute("select * from odeme_bildirim where id=?", (bid,)).fetchone())


@router.get("/api/portal/dekont/{bid}")
def portal_dekont(bid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        b = c.execute("select * from odeme_bildirim where id=?", (bid,)).fetchone()
        if b:
            I.talep_al(c, b["proje_id"], k)
        return _dekont_ver(b)


@router.get("/api/portal/odemelerim")
def portal_odemelerim(k: dict = Depends(Y.portal_firma)):
    """Firma: iş başına hak ediş, ödenen, kalan. Müşteri fiyatını ve OSTİM payını görmez."""
    with V.baglan() as c:
        isler = []
        for r in c.execute("select d.id, d.proje_id, p.kod, p.baslik, p.para_birimi from davet d join proje p on p.id=d.proje_id "
                           "where d.firma_anahtar=? and d.durum='kabul' and p.durum in ('uretimde','tamamlandi') order by p.id desc",
                           (k["firma_anahtar"],)).fetchall():
            f = next((x for x in _firma_borclari(c, r["proje_id"]) if x["davet_id"] == r["id"]), None)
            if not f:
                continue
            od = [dict(o) for o in c.execute("select tutar, tarih, aciklama from odeme where davet_id=? and tur='firma' order by tarih",
                                             (r["id"],))]
            odenen = sum(o["tutar"] for o in od)
            isler.append({"davet_id": r["id"], "kod": r["kod"], "baslik": r["baslik"], "para_birimi": r["para_birimi"],
                          "borc": round(f["borc"], 2), "odenen": round(odenen, 2), "kalan": round(f["borc"] - odenen, 2), "odemeler": od})
    return {"isler": isler, "toplam_kalan": round(sum(i["kalan"] for i in isler), 2),
            "toplam_odenen": round(sum(i["odenen"] for i in isler), 2)}


# ======================= firma karnesi =======================
_KARNE: dict = {"z": 0, "v": {}}
_KARNE_KILIT = threading.Lock()


def karne_hesapla(c) -> dict:
    """anahtar -> iş, zamanında, geciken, gönderilen, sorunlu adet, devir, ortalama müşteri puanı."""
    k: dict = {}

    def kay(a, ad):
        return k.setdefault(a, {"anahtar": a, "ad": ad, "is": 0, "kalem": 0, "zamaninda": 0, "geciken": 0, "gecikme_gun": 0,
                                "sevk_adet": 0.0, "sorun_adet": 0.0, "hasarli": 0.0, "devir": 0, "puanlar": []})
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, count(distinct d.id) n, count(*) kn from davet d "
                       "join davet_kalem dk on dk.davet_id=d.id where d.durum='kabul' and dk.atanan>0 group by d.firma_anahtar"):
        x = kay(r["a"], r["ad"])
        x["is"], x["kalem"] = r["n"], r["kn"]
    # teslim sözü ile ilk gönderim (OSTİM'e varış varsa o) karşılaştırılır
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, dk.teslim soz, min(coalesce(s.ostim_z, s.gonderim)) ilk "
                       "from davet d join davet_kalem dk on dk.davet_id=d.id join sevkiyat s on s.davet_id=d.id and s.kalem_id=dk.kalem_id "
                       "where s.iptal=0 and dk.teslim is not null group by d.id, dk.kalem_id"):
        if not r["ilk"] or not V.iso_tarih(r["soz"]):
            continue
        x = kay(r["a"], r["ad"])
        gun = (date.fromisoformat(_iso(r["ilk"])) - date.fromisoformat(r["soz"])).days
        if gun > 0:
            x["geciken"] += 1
            x["gecikme_gun"] += gun
        else:
            x["zamaninda"] += 1
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, coalesce(sum(s.adet),0) n from sevkiyat s join davet d on d.id=s.davet_id "
                       "where s.iptal=0 group by d.firma_anahtar"):
        kay(r["a"], r["ad"])["sevk_adet"] = r["n"]
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, t.tur, sum(t.adet) n from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id "
                       "join davet d on d.id=s.davet_id where t.cozum!='kapat' or t.durum='acik' group by d.firma_anahtar, t.tur"):
        x = kay(r["a"], r["ad"])
        x["sorun_adet"] += r["n"] or 0
        if r["tur"] == "hasarli":
            x["hasarli"] += r["n"] or 0
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, count(*) n from devir v join davet d on d.id=v.kaynak_davet_id group by d.firma_anahtar"):
        kay(r["a"], r["ad"])["devir"] = r["n"]
    for r in c.execute("select d.firma_anahtar a, d.firma_ad ad, p.puan from puan p join davet d on d.proje_id=p.proje_id "
                       "join davet_kalem dk on dk.davet_id=d.id where d.durum='kabul' and dk.atanan>0 group by p.proje_id, d.firma_anahtar"):
        kay(r["a"], r["ad"])["puanlar"].append(r["puan"])
    for x in k.values():
        p = x.pop("puanlar")
        x["puan"] = round(sum(p) / len(p), 1) if p else None
        x["puan_say"] = len(p)
        olcu = x["zamaninda"] + x["geciken"]
        x["zamaninda_oran"] = round(x["zamaninda"] / olcu, 2) if olcu else None
        x["sorun_oran"] = round(x["sorun_adet"] / x["sevk_adet"], 3) if x["sevk_adet"] else None
        x["not"] = _karne_notu(x)
    return k


def _karne_notu(x: dict) -> str:
    """iyi | orta | zayif | yeni (yeterli veri yok)."""
    olcu = x["zamaninda"] + x["geciken"]
    if olcu < 2 and not x["sevk_adet"]:
        return "yeni"
    kotu = (x["zamaninda_oran"] is not None and x["zamaninda_oran"] < 0.5) or (x["sorun_oran"] or 0) > 0.1 or x["devir"] >= 2 \
        or (x["puan"] is not None and x["puan"] < 3)
    iyi = (x["zamaninda_oran"] is None or x["zamaninda_oran"] >= 0.8) and (x["sorun_oran"] or 0) <= 0.02 and not x["devir"] \
        and (x["puan"] is None or x["puan"] >= 4)
    return "zayif" if kotu else "iyi" if iyi else "orta"


def karne(taze: bool = False) -> dict:
    with _KARNE_KILIT:
        if taze or time.time() - _KARNE["z"] > 600:
            with V.baglan() as c:
                _KARNE["v"] = karne_hesapla(c)
            _KARNE["z"] = time.time()
        return _KARNE["v"]


def karne_etkisi(anahtar: str) -> tuple[float, float, str]:
    """Öneri puanına etkisi: (çarpan, ek, neden). Verisi olmayan firma etkilenmez."""
    try:
        x = karne().get(anahtar)
    except Exception:
        return 1.0, 0.0, ""
    if not x or x["not"] == "yeni":
        return 1.0, 0.0, ""
    ozet = karne_ozet(x)
    if x["not"] == "zayif":
        return 0.7, 0.0, f"Karnesi zayıf: {ozet}"
    if x["not"] == "iyi":
        return 1.0, 1.0, f"Karnesi iyi: {ozet}"
    return 1.0, 0.0, ""


def karne_ozet(x: dict) -> str:
    p = []
    if x["zamaninda"] + x["geciken"]:
        p.append(f"{x['zamaninda'] + x['geciken']} teslimden {x['geciken']} gecikme")
    if x["sorun_adet"]:
        p.append(f"{V.sayi_tr(x['sorun_adet'])} adet sorunlu ürün")
    if x["devir"]:
        p.append(f"{x['devir']} iş başka firmaya devredildi")
    if x["puan"] is not None:
        p.append(f"müşteri puanı {x['puan']}/5")
    return ", ".join(p) or "sorun yok"


@router.get("/api/panel/firma-karne")
def panel_firma_karne(u: dict = Depends(Y.panel)):
    l = sorted(karne(taze=True).values(), key=lambda x: ({"zayif": 0, "orta": 1, "iyi": 2, "yeni": 3}[x["not"]], -x["is"]))
    for x in l:
        x["ozet"] = karne_ozet(x)
    return {"firmalar": l}


# ======================= bekleyen mal uyarısı =======================
def tara() -> None:
    """Ürün OSTİM yolunda, OSTİM'de ya da müşteri teslimi bekliyorsa ve karar bekleyen sorun varsa OSTİM'e hatırlatır.
    Aynı durum için en çok 3 günde bir."""
    if not 8 <= datetime.now().hour < 20:
        return
    simdi = V.simdi()
    hatir = []
    with V.baglan() as c:
        for s in c.execute("select s.id, s.proje_id, s.yer, s.adet, s.alinan, s.geri, s.gonderim, s.ostim_z, s.musteri_z, "
                           "p.kod, d.firma_ad, k.ad kalem from sevkiyat s join proje p on p.id=s.proje_id join davet d on d.id=s.davet_id "
                           "join kalem k on k.id=s.kalem_id where s.iptal=0 and p.durum in ('uretimde','tamamlandi')").fetchall():
            if s["adet"] - s["alinan"] - s["geri"] <= EPS:
                continue
            bas = {"ostime": s["gonderim"], "ostimde": s["ostim_z"], "musteri": s["musteri_z"]}.get(s["yer"])
            if not bas:
                continue
            gun = int((simdi - bas) // 86400)
            if gun < UYARI_GUN[s["yer"]]:
                continue
            if not B._iz_al(c, f"bekleyen:{s['id']}:{s['yer']}:{gun // 3}"):
                continue
            ne = {"ostime": f"{s['firma_ad']} gönderdi, {gun} gündür OSTİM'e ulaşmadı",
                  "ostimde": f"{gun} gündür OSTİM'de bekliyor, müşteriye gönderilmedi",
                  "musteri": f"Müşteriye gönderileli {gun} gün oldu, teslim alındı işaretlenmedi"}[s["yer"]]
            hatir.append((s["proje_id"], f"Bekleyen ürün: {s['kod']}", f"{V.sayi_tr(s['adet'])} {s['kalem']}. {ne}."))
        for t in c.execute("select t.id, t.tur, t.adet, t.olusturma, s.proje_id, p.kod, k.ad kalem from teslim_sorun t "
                           "join sevkiyat s on s.id=t.sevkiyat_id join proje p on p.id=s.proje_id join kalem k on k.id=s.kalem_id "
                           "where t.durum='acik'").fetchall():
            gun = int((simdi - t["olusturma"]) // 86400)
            if gun < UYARI_GUN["sorun"] or not B._iz_al(c, f"sorun_bekliyor:{t['id']}:{gun // 3}"):
                continue
            hatir.append((t["proje_id"], f"Karar bekleyen sorun: {t['kod']}",
                          f"{V.sayi_tr(t['adet'])} {t['kalem']} {SV.SORUN_TUR.get(t['tur'], t['tur']).lower()}. {gun} gündür karar verilmedi."))
    for pid, baslik, metin in hatir[:30]:
        _sessiz(B.bildir, "ostim", "bekleyen", baslik, metin, pid, "#projeler?id=%d&s=uretim" % pid)
    if hatir:                                            # WhatsApp'a tek özet mesaj
        satir = [f"• {b}: {m}" for _, b, m in hatir[:8]] + ([f"… ve {len(hatir) - 8} hatırlatma daha (panelde)."] if len(hatir) > 8 else [])
        _sessiz(B.wa_bildir, "Bekleyen işler:\n" + "\n".join(satir))


if tara not in B.EK_TARAMA:
    B.EK_TARAMA.append(tara)


# ======================= aylık rapor =======================
def _ay_aralik(ay: str) -> tuple[float, float, str]:
    try:
        y, m = (int(x) for x in (ay or date.today().strftime("%Y-%m")).split("-"))
        bas = datetime(y, m, 1)
        son = datetime(y + (m == 12), m % 12 + 1, 1)
    except (ValueError, TypeError):
        raise HTTPException(400, "Ay YYYY-AA biçiminde olmalı.")
    return bas.timestamp(), son.timestamp(), f"{y}-{m:02d}"


def rapor(ay: str) -> dict:
    bas, son, ay = _ay_aralik(ay)
    ic = lambda z: z is not None and bas <= z < son
    with V.baglan() as c:
        pl = [dict(r) for r in c.execute("select id, kod, baslik, durum, gonderim, karar, karar_tarih, teklif_tutar, teklif_maliyet, "
                                         "para_birimi from proje where durum!='taslak'")]
        gelen = [p for p in pl if ic(p["gonderim"])]
        onay = [p for p in pl if p["karar"] == "onay" and ic(p["karar_tarih"])]
        biten = [dict(r) for r in c.execute("select p.id, p.kod, p.baslik from proje p where p.durum='tamamlandi' and "
                                            "(select max(teslim_z) from sevkiyat s where s.proje_id=p.id) between ? and ?", (bas, son))]
        tahsil = c.execute("select coalesce(sum(tutar),0) from odeme where tur='musteri' and tarih>=? and tarih<?",
                           (_iso(bas), _iso(son))).fetchone()[0]
        odenen = c.execute("select coalesce(sum(tutar),0) from odeme where tur='firma' and tarih>=? and tarih<?",
                           (_iso(bas), _iso(son))).fetchone()[0]
        gec = 0
        for r in c.execute("select dk.teslim soz, min(coalesce(s.ostim_z, s.gonderim)) ilk from sevkiyat s join davet_kalem dk "
                           "on dk.davet_id=s.davet_id and dk.kalem_id=s.kalem_id where s.iptal=0 group by s.davet_id, s.kalem_id"):
            if ic(r["ilk"]) and V.iso_tarih(r["soz"]) and _iso(r["ilk"]) > r["soz"]:
                gec += 1
        sorun = c.execute("select count(*), coalesce(sum(adet),0) from teslim_sorun where olusturma between ? and ?", (bas, son)).fetchone()
        sevk = c.execute("select count(*), coalesce(sum(adet),0) from sevkiyat where iptal=0 and gonderim between ? and ?", (bas, son)).fetchone()
    ciro = sum(p["teklif_tutar"] or 0 for p in onay)
    maliyet = sum(p["teklif_maliyet"] or 0 for p in onay)
    return {"ay": ay, "gelen_talep": len(gelen), "onaylanan": len(onay), "tamamlanan": len(biten),
            "ciro": round(ciro, 2), "firma_maliyet": round(maliyet, 2), "ostim_pay": round(ciro - maliyet, 2),
            "tahsilat": round(tahsil, 2), "firmalara_odenen": round(odenen, 2),
            "gonderim": sevk[0], "gonderim_adet": sevk[1], "geciken_teslim": gec, "sorun": sorun[0], "sorun_adet": sorun[1],
            "onaylanan_isler": [{"kod": p["kod"], "baslik": p["baslik"], "tutar": p["teklif_tutar"], "maliyet": p["teklif_maliyet"],
                                 "para_birimi": p["para_birimi"]} for p in onay],
            "tamamlanan_isler": biten}


_RAPOR_SATIR = (("Gelen talep", "gelen_talep", False), ("Onaylanan iş", "onaylanan", False), ("Tamamlanan iş", "tamamlanan", False),
                ("Ciro (onaylanan teklifler)", "ciro", True), ("Firmalara düşen", "firma_maliyet", True), ("OSTİM payı", "ostim_pay", True),
                ("Müşteriden tahsilat", "tahsilat", True), ("Firmalara ödenen", "firmalara_odenen", True),
                ("Gönderim", "gonderim", False), ("Geciken teslim", "geciken_teslim", False), ("Teslim sorunu", "sorun", False))


def _rapor_csv(r: dict) -> bytes:
    b = io.StringIO()
    w = csv.writer(b, delimiter=";")
    w.writerow([f"OSTİM sipariş raporu {r['ay']}"])
    for ad, k, para in _RAPOR_SATIR:
        w.writerow([ad, _tl(r[k]) if para else r[k]])
    w.writerow([])
    w.writerow(["Onaylanan işler", "Başlık", "Tutar", "Firma maliyeti", "Para birimi"])
    for p in r["onaylanan_isler"]:
        w.writerow([p["kod"], p["baslik"], _tl(p["tutar"]), _tl(p["maliyet"]), p["para_birimi"]])
    return ("﻿" + b.getvalue()).encode("utf-8")      # BOM: Excel Türkçe harfleri doğru açsın


def _rapor_html(r: dict) -> str:
    e = html.escape
    satir = "".join(f"<tr><th>{e(ad)}</th><td>{e(_tl(r[k]) + ' ₺' if para else str(r[k]))}</td></tr>" for ad, k, para in _RAPOR_SATIR)
    isler = "".join(f"<tr><td>{e(p['kod'] or '')}</td><td>{e(p['baslik'])}</td><td>{e(_tl(p['tutar']))} {e(p['para_birimi'])}</td></tr>"
                    for p in r["onaylanan_isler"]) or "<tr><td colspan=3>Bu ay onaylanan iş yok.</td></tr>"
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8"><style>
body{{font-family:'Mona Sans',Arial,sans-serif;color:#231F20;margin:32px}}h1{{font-size:22px;border-bottom:3px solid #E31D1A;padding-bottom:8px}}
table{{border-collapse:collapse;width:100%;margin:12px 0 24px}}th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid #ddd;font-size:13px}}
th{{width:45%}}h2{{font-size:16px}}small{{color:#777}}</style>
<h1>OSTİM sipariş raporu, {e(r['ay'])}</h1><table>{satir}</table>
<h2>Onaylanan işler</h2><table>{isler}</table><small>Ödemeler panelde elle işlenen kayıtlardan hesaplanır.</small></html>"""


@router.get("/api/panel/rapor/ay")
def panel_rapor(ay: str = "", bicim: str = "json", u: dict = Depends(Y.panel)):
    r = rapor(ay)
    if bicim == "csv":
        return Response(_rapor_csv(r), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="ostim-rapor-{r["ay"]}.csv"'})
    if bicim == "pdf":
        try:
            pdf = V.M._pdf.bas(_rapor_html(r))
        except Exception:
            traceback.print_exc()
            raise HTTPException(503, "PDF şu an üretilemedi. Excel çıktısını deneyin.")
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="ostim-rapor-{r["ay"]}.pdf"'})
    return r


# ======================= puan ve tekrar sipariş =======================
@router.get("/api/portal/talep/{pid}/ek")
def portal_talep_ek(pid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        pr = I.talep_al(c, pid, k)
        p = c.execute("select puan, yorum from puan where proje_id=?", (pid,)).fetchone()
    return {"puan": dict(p) if p else None, "puanlanabilir": pr["durum"] == "tamamlandi" and not p,
            "tekrarlanabilir": pr["durum"] not in ("taslak",), "teslim_adres": pr["teslim_adres"]}


@router.post("/api/portal/talep/{pid}/puan", dependencies=_O)
def portal_puan(pid: int, puan: str = Form(""), yorum: str = Form(""), k: dict = Depends(Y.portal_tam)):
    n = I.tam_sayi(puan)
    if n is None or not 1 <= n <= 5:
        raise HTTPException(400, "1 ile 5 arasında puan ver.")
    yorum = I.metin(yorum, 0, 1000, "Yorum en çok 1000 harf olmalı.", cok=True)
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        if pr["durum"] != "tamamlandi":
            raise HTTPException(409, "Puan iş tamamlanınca verilir.")
        if c.execute("select 1 from puan where proje_id=?", (pid,)).fetchone():
            raise HTTPException(409, "Bu işe zaten puan verdiniz.")
        c.execute("insert into puan(proje_id, musteri_id, puan, yorum, olusturma) values (?,?,?,?,?)", (pid, k["id"], n, yorum, V.simdi()))
    _sessiz(B.bildir, "ostim", "puan", f"Müşteri puanı: {pr['kod']}", f"{n}/5" + (f". {yorum[:140]}" if yorum else ""), pid,
            "#projeler?id=%d" % pid)
    _KARNE["z"] = 0
    return {"tamam": True}


@router.post("/api/portal/talep/{pid}/tekrar", dependencies=_O)
def portal_tekrar(pid: int, k: dict = Depends(Y.portal_tam)):
    """Aynı işi taslak olarak kopyalar; müşteri tarihleri seçip gönderir. Dosyalar kopyalanmaz."""
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        simdi = V.simdi()
        yeni = c.execute("insert into proje(sahip_tur, sahip_id, baslik, aciklama, butce, para_birimi, durum, olusturma, guncelleme, "
                         "teslim_adres, kalite) values (?,?,?,?,?,?,'taslak',?,?,?,?)",
                         (pr["sahip_tur"], pr["sahip_id"], pr["baslik"][:160], pr["aciklama"], pr["butce"], pr["para_birimi"],
                          simdi, simdi, pr["teslim_adres"], pr.get("kalite") or "")).lastrowid
        V.kod_ver(c, yeni)
        c.execute("insert into kalem(proje_id, sira, ad, miktar, birim, malzeme, aciklama, tur) "
                  "select ?, sira, ad, miktar, birim, malzeme, aciklama, tur from kalem where proje_id=? order by sira", (yeni, pid))
    _sessiz(B.yenile, k["alici"], yeni, "talep")
    return {"id": yeni}


# ======================= teslimat adresi =======================
def adres_yaz(c, pid, adres) -> None:
    adres = I.metin(adres or "", 0, 300, "Teslimat adresi en çok 300 harf olmalı.", cok=True)
    c.execute("update proje set teslim_adres=? where id=?", (adres, pid))


@router.post("/api/portal/talep/{pid}/adres", dependencies=_O)
def portal_adres(pid: int, adres: str = Form(""), k: dict = Depends(Y.portal_tam)):
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        if pr["durum"] in ("tamamlandi", "iptal", "reddedildi", "musteri_reddetti"):
            raise HTTPException(409, "Bu işin adresi artık değiştirilemez.")
        adres_yaz(c, pid, adres)
    if pr["durum"] != "taslak":
        _sessiz(B.bildir, "ostim", "adres", f"Teslimat adresi değişti: {pr['kod']}", (adres or "Kayıt adresi")[:200], pid,
                "#projeler?id=%d" % pid)
    return {"tamam": True}


# ======================= hasar fotoğrafı =======================
def sorun_fotolari(c, sorun_idleri) -> dict:
    ids = list(sorun_idleri)
    if not ids:
        return {}
    out: dict = {}
    for r in c.execute(f"select id, sorun_id from sorun_foto where sorun_id in ({','.join('?' * len(ids))}) order by id", ids):
        out.setdefault(r["sorun_id"], []).append(r["id"])
    return out


def _foto_kayit(c, fid) -> tuple[dict, dict]:
    r = V.satir(c.execute("select f.*, s.id sid from sorun_foto f join teslim_sorun t on t.id=f.sorun_id "
                          "join sevkiyat s on s.id=t.sevkiyat_id where f.id=?", (fid,)).fetchone())
    if not r:
        raise I.bulunamadi()
    return r, SV.al(c, r["sid"])


def _resim(yol) -> FileResponse:
    y = I.dosya_yolu(yol)
    if not y:
        raise I.bulunamadi()
    return FileResponse(y, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"})


@router.post("/api/portal/teslim-sorun/{tid}/foto", dependencies=_O)
def portal_sorun_foto(tid: int, dosya: UploadFile | None = File(None), k: dict = Depends(Y.portal_tam)):
    if dosya is None:
        raise HTTPException(400, "Fotoğraf seç.")
    with V.baglan() as c:
        _, s = SV.sorun_al(c, tid)
        if not I.sahip_mi(I.proje_al(c, s["proje_id"]), k):
            raise I.bulunamadi()
        if c.execute("select count(*) from sorun_foto where sorun_id=?", (tid,)).fetchone()[0] >= SORUN_FOTO_SINIR:
            raise HTTPException(409, f"Bir soruna en çok {SORUN_FOTO_SINIR} fotoğraf eklenebilir.")
    Y.hiz_harca("foto", k["alici"], "Kısa sürede çok fotoğraf yüklendi. Biraz sonra tekrar dene.")
    disk = U.foto_diske(s["proje_id"], U.foto_hazirla(dosya.file))
    try:
        with I.yaz() as c:
            fid = c.execute("insert into sorun_foto(sorun_id, yol, kucuk_yol, ekleyen, olusturma) values (?,?,?,?,?)",
                            (tid, disk["yol"], disk["kucuk"], k["ad"], V.simdi())).lastrowid
    except BaseException:
        I.dosya_diskten_sil(disk["yol"])
        I.dosya_diskten_sil(disk["kucuk"])
        raise
    _duyur(s["proje_id"])
    return {"id": fid}


@router.get("/api/portal/sorun-foto/{fid}")
def portal_sorun_foto_al(fid: int, kucuk: int = 0, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        r, s = _foto_kayit(c, fid)
        sahip = I.sahip_mi(I.proje_al(c, s["proje_id"]), k)
        firma = k["tur"] == "firma" and k.get("firma_anahtar") == s["firma_anahtar"]
    if not (sahip or firma):
        raise I.bulunamadi()
    return _resim(r["kucuk_yol"] if kucuk else r["yol"])


@router.get("/api/panel/sorun-foto/{fid}")
def panel_sorun_foto_al(fid: int, kucuk: int = 0, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        r, _ = _foto_kayit(c, fid)
    return _resim(r["kucuk_yol"] if kucuk else r["yol"])


# ======================= müşteri şifre sıfırlama =======================
@router.get("/api/panel/musteriler")
def panel_musteriler(q: str = "", u: dict = Depends(Y.admin)):
    q = f"%{(q or '').strip()}%"
    with V.baglan() as c:
        return {"musteriler": [dict(r) for r in c.execute(
            "select id, unvan, ad, soyad, eposta, telefon, olusturma, son_giris, aktif, sifre_degismeli from musteri "
            "where unvan like ? or ad like ? or soyad like ? or eposta like ? order by id desc limit 200", (q, q, q, q))]}


@router.post("/api/panel/musteri/{mid}/sifirla", dependencies=_O)
def panel_musteri_sifirla(mid: int, u: dict = Depends(Y.admin)):
    """Geçici şifre üretir ve bir kez gösterir; müşteri ilk girişte değiştirir, açık oturumları kapanır."""
    gecici = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
    with V.baglan() as c:
        r = c.execute("select id, eposta from musteri where id=?", (mid,)).fetchone()
        if not r:
            raise I.bulunamadi()
        c.execute("update musteri set sifre=?, sifre_degismeli=1 where id=?", (V.M._hash(gecici), mid))
        c.execute("delete from oturum where tur='musteri' and kimlik=?", (mid,))
    return {"eposta": r["eposta"], "gecici_sifre": gecici}
