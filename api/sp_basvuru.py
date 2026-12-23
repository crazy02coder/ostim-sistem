"""Sipariş portalı: firma başvurusu. Firma dışarıdan başvurur, OSTİM onaylayınca portal hesabı açılır.

Firma rehberde varsa başvuru o kayda bağlanır; yoksa onayla birlikte rehbere eklenir (ilan veritabanı, basvuru_firma;
main._index okur). İlk şifre yalnız onaylayan yöneticiye bir kez gösterilir, e-postaya yazılmaz.
"""
import re
import secrets
import traceback

from fastapi import APIRouter, Depends, Form, HTTPException, Request

import sp_bildirim as B
import sp_is as I
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]
Y.HIZ.setdefault("basvuru", (3, 3600))
Y._iz.setdefault("basvuru", {})
ALAN = ("unvan", "vergi_no", "ad", "eposta", "telefon", "web", "adres", "urunler", "makineler", "malzemeler", "sertifikalar", "notu")


def _sessiz(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        traceback.print_exc()


def _web(s) -> str:
    t = I.tek_satir(s)
    if not t:
        return ""
    if not re.match(r"https?://", t, re.I):
        t = "https://" + t
    if len(t) > 200 or not re.fullmatch(r"https?://[^\s/?#@]+\.[^\s/?#@]{2,}(/\S*)?", t, re.I):
        raise HTTPException(400, "Web sitesi adresi geçerli değil.")
    return t


def _anahtar(ad: str) -> str:
    return V.M._kume.anahtar(ad) or ""


def _nesne(c, r, F: dict) -> dict:
    d = dict(r)
    a = d["firma_anahtar"] or _anahtar(d["unvan"])
    f = F.get(a)
    h = c.execute("select kullanici_adi from firma_hesap where firma_anahtar=?", (a,)).fetchone() if a else None
    d["rehber"] = {"anahtar": a, "ad": f["ad"], "telefon": f["telefon"], "eposta": f["eposta"], "web": f["web"]} if f else None
    d["hesap"] = h[0] if h else ""
    d["kullanici_oner"] = Y.kullanici_oner(c, d["unvan"]) if d["durum"] == "bekliyor" and not h else ""
    return d


# ---------------- dışarıdan ----------------
@router.post("/api/portal/firma-basvuru", dependencies=_O)
def basvur(request: Request, unvan: str = Form(""), vergi_no: str = Form(""), ad: str = Form(""), eposta: str = Form(""),
           telefon: str = Form(""), web: str = Form(""), adres: str = Form(""), urunler: str = Form(""),
           makineler: str = Form(""), malzemeler: str = Form(""), sertifikalar: str = Form(""), notu: str = Form(""),
           ostimde: str = Form(""), kvkk: str = Form("")):
    v = {"unvan": I.metin(I.tek_satir(unvan), 3, 160, "Şirket unvanını yazın (3-160 harf)."),
         "vergi_no": Y.vergi_dogrula(vergi_no),
         "ad": Y.ad_dogrula(ad, "Yetkilinin adını soyadını yazın."),
         "eposta": Y.eposta_dogrula(eposta, "Geçerli bir e-posta adresi yazın."),
         "telefon": Y.telefon_dogrula(telefon), "web": _web(web),
         "adres": I.metin(adres, 5, 300, "Adresi yazın (5-300 harf).", cok=True),
         "urunler": I.metin(urunler, 3, 1000, "Ne ürettiğinizi yazın (3-1000 harf).", cok=True),
         "makineler": I.metin(makineler, 0, 1000, "Makineler en çok 1000 harf olmalı.", cok=True),
         "malzemeler": I.metin(malzemeler, 0, 500, "Malzemeler en çok 500 harf olmalı.", cok=True),
         "sertifikalar": I.metin(sertifikalar, 0, 500, "Belgeler en çok 500 harf olmalı.", cok=True),
         "notu": I.metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)}
    if not v["vergi_no"]:
        raise HTTPException(400, "Vergi numarasını yazın (10 ya da 11 rakam).")
    if not _anahtar(v["unvan"]):
        raise HTTPException(400, "Şirket unvanını tam yazın.")
    if not I.evet(kvkk):
        raise HTTPException(400, "Devam etmek için aydınlatma metnini onaylayın.")
    Y.hiz_harca("basvuru", V.M._ip(request), "Bu bağlantıdan kısa sürede çok başvuru yapıldı. Bir saat sonra tekrar deneyin.")
    simdi = V.simdi()
    with I.yaz() as c:
        if c.execute("select 1 from firma_basvuru where durum='bekliyor' and (vergi_no=? or eposta=?)",
                     (v["vergi_no"], v["eposta"])).fetchone():
            raise HTTPException(409, "Başvurunuz zaten elimizde. OSTİM inceleyince size haber verecek.")
        c.execute(f"insert into firma_basvuru({','.join(ALAN)}, ostimde, kvkk_zaman, kvkk_surum, olusturma) "
                  f"values ({','.join('?' * len(ALAN))},?,?,?,?)",
                  (*[v[a] for a in ALAN], 1 if I.evet(ostimde) else 0, simdi, V.KVKK_SURUM, simdi))
    _sessiz(B.bildir, "ostim", "basvuru", "Yeni firma başvurusu", v["unvan"], None, "#basvurular")
    _sessiz(B.wa_bildir, f"Yeni firma başvurusu: {v['unvan']}. Panelde Firma başvuruları sayfasından inceleyebilirsiniz.")
    metin, govde = B.sablon("Başvurunuzu aldık", [f"{v['unvan']} adına yaptığınız başvuru OSTİM'e ulaştı.",
                                                  "İnceleme bitince size haber vereceğiz."])
    _sessiz(B.eposta_kuyrukla, v["eposta"], "Başvurunuzu aldık", metin, govde, "basvuru:" + v["eposta"], 3600)
    return {"tamam": True}


# ---------------- panel ----------------
def _al(c, bid: int):
    r = c.execute("select * from firma_basvuru where id=?", (bid,)).fetchone()
    if not r:
        raise I.bulunamadi()
    if r["durum"] != "bekliyor":
        raise HTTPException(409, "Bu başvuru için karar zaten verildi.")
    return r


@router.get("/api/panel/basvurular")
def panel_basvurular(u: dict = Depends(Y.panel)):
    F = V.M._index()
    with V.baglan() as c:
        ls = [_nesne(c, r, F) for r in c.execute(
            "select * from firma_basvuru order by durum='bekliyor' desc, coalesce(karar_z, olusturma) desc limit 300")]
    return {"basvurular": ls, "bekleyen": sum(x["durum"] == "bekliyor" for x in ls)}


@router.post("/api/panel/basvuru/{bid}/onay", dependencies=_O)
def panel_basvuru_onay(bid: int, kullanici_adi: str = Form(""), anahtar: str = Form(""), u: dict = Depends(Y.admin)):
    """anahtar: başvuru rehberdeki başka adla kayıtlı bir firmaya bağlanacaksa onun anahtarı."""
    with V.baglan() as c:
        r = dict(_al(c, bid))
    F, a = V.M._index(), I.tek_satir(anahtar) or _anahtar(r["unvan"])
    if I.tek_satir(anahtar) and a not in F:
        raise HTTPException(404, "Seçilen firma rehberde bulunamadı.")
    if a not in F:
        with V.M._ilan_db() as c:
            c.execute("create table if not exists basvuru_firma(anahtar text primary key, ad text, telefon text, eposta text, "
                      "web text, adres text, aciklama text, alindi real)")
            c.execute("insert or replace into basvuru_firma values (?,?,?,?,?,?,?,?)",
                      (a, r["unvan"], r["telefon"], r["eposta"], r["web"], r["adres"], r["urunler"], V.simdi()))
    gecici = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
    hesap = Y.firma_hesap_ac(a, kullanici_adi, gecici, u["ad"])
    with I.yaz() as c:
        c.execute("update firma_basvuru set durum='onay', firma_anahtar=?, karar_veren=?, karar_z=? where id=?",
                  (a, u["ad"], V.simdi(), bid))
        c.execute("insert or ignore into firma_profil(firma_anahtar, guncelleme) values (?,?)", (a, V.simdi()))
        p = c.execute("select * from firma_profil where firma_anahtar=?", (a,)).fetchone()
        yeni = {"urunler": r["urunler"], "malzemeler": r["malzemeler"], "kapasite": r["makineler"], "sorumlu_ad": r["ad"],
                "sorumlu_telefon": r["telefon"], "sorumlu_eposta": r["eposta"]}
        c.execute("update firma_profil set " + ", ".join(f"{k}=?" for k in yeni) + ", guncelleme=? where firma_anahtar=?",
                  (*[v or p[k] for k, v in yeni.items()], V.simdi(), a))
    url = (V.taban_url() + "/portal") if V.taban_url() else ""
    metin, govde = B.sablon("Başvurunuz onaylandı", ["OSTİM Sipariş Portalı hesabınız açıldı.",
                            "İlk şifrenizi OSTİM size ayrıca iletecek. İlk girişte kendi şifrenizi belirlersiniz."],
                            [("Kullanıcı adı", hesap["kullanici_adi"])], dugme="Portalı aç", url=url)
    _sessiz(B.eposta_kuyrukla, r["eposta"], "Başvurunuz onaylandı", metin, govde)
    return {"kullanici_adi": hesap["kullanici_adi"], "gecici_sifre": gecici, "firma_ad": r["unvan"], "telefon": r["telefon"]}


@router.post("/api/panel/basvuru/{bid}/ret", dependencies=_O)
def panel_basvuru_ret(bid: int, neden: str = Form(""), u: dict = Depends(Y.admin)):
    neden = I.metin(neden, 3, 500, "Nedeni kısaca yaz (3-500 harf).", cok=True)
    with I.yaz() as c:
        r = dict(_al(c, bid))
        c.execute("update firma_basvuru set durum='ret', neden=?, karar_veren=?, karar_z=? where id=?", (neden, u["ad"], V.simdi(), bid))
    metin, govde = B.sablon("Başvurunuz hakkında", [f"{r['unvan']} adına yaptığınız başvuru şu an onaylanmadı."], alinti=neden)
    _sessiz(B.eposta_kuyrukla, r["eposta"], "Başvurunuz hakkında", metin, govde)
    return {"tamam": True}
