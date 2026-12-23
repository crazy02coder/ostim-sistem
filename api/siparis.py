"""Sipariş portalı: uç noktalar (panel ve portal) ve modül kurulumu.

main.py dosya sonunda: import siparis; siparis.kur(sys.modules[__name__]); app.include_router(siparis.router)
main'deki adlara çağrı anında sp_veri.M üzerinden erişilir. İş kuralları ve görünümler sp_is'te, oturum ve yetki
sp_yetki'de. Bildirim ve canlı akış (sp_bildirim) iş commit edildikten sonra çağrılır.
"""
import json
import re
import traceback
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

import sp_ai
import sp_bildirim as B
import sp_is as I
import sp_uretim_uc
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]       # durum değiştiren her POST


def kur(ana):
    """main içe aktarılırken bir kez çağrılır: M'yi verir, arka plan işlerini (uyarı, e-posta) başlatır."""
    V.kur(ana)
    for adim in (B.baslat, B.loop_yakala):
        try:
            adim()
        except Exception:
            traceback.print_exc()


@router.get("/portal", include_in_schema=False)
def portal_sayfa():
    return FileResponse(V.M.WEB / "portal.html", media_type="text/html; charset=utf-8")


# ---------------- yardımcılar ----------------
def _sessiz(fn, *a, **k) -> None:
    """Bildirim ve canlı akış: iş kaydedildi; buradaki bir hata kullanıcının işlemini bozmasın."""
    try:
        fn(*a, **k)
    except Exception:
        traceback.print_exc()


def _okuyan(u: dict) -> str:
    return f"panel:{u['ad']}"


def _sayi(s) -> int:
    return max(0, I.tam_sayi(s) or 0)


def _proje_panel(pid: int, u: dict) -> dict:
    with V.baglan() as c:
        return I.proje_panel(c, pid, _okuyan(u))


def _talep(pid: int, k: dict) -> dict:
    with V.baglan() as c:
        return I.talep_detay(c, I.talep_al(c, pid, k), k)


def _davet_detay(did: int, k: dict) -> dict:
    with V.baglan() as c:
        d, pr = I.davet_al(c, did, k)
        return I.davet_detay(c, d, pr, k)


def _yenile(k: dict, pr: dict, neden: str) -> None:
    """Taslak yalnız sahibine görünür; gönderilmiş projede OSTİM, sahip ve davetli firmalar yenilenir."""
    if pr["durum"] == "taslak":
        _sessiz(B.yenile, k["alici"], pr["id"], neden)
    else:
        _sessiz(B.yenile_proje, pr["id"], neden)


_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def _dosya_yaniti(r) -> FileResponse:
    yol = I.dosya_yolu(r["yol"])
    if not yol:
        raise I.bulunamadi()
    yedek = re.sub(r"[^A-Za-z0-9._ -]", "_", r["ad"].translate(_ASCII))
    return FileResponse(yol, media_type=r["mime"], headers={
        "Content-Disposition": f"inline; filename=\"{yedek}\"; filename*=UTF-8''{quote(r['ad'], safe='')}",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})


# ---------------- bildirim olayları (commit'ten sonra, _sessiz ile) ----------------
def _davet_haberi(pid: int, davet_idler: list[int], F: dict) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        ozet = V.kalem_ozet(I.kalem_listesi(c, pid))
        davetler = [(d, I.firma_eposta(c, d["firma_anahtar"], F)) for d in (I.davet_satir(c, x) for x in davet_idler)]
    for d, eposta in davetler:
        _sessiz(B.olay, "davet", proje=I.proje_ozet(pr), davet={"id": d["id"], "cevap_son": d["cevap_son"], "notu": d["notu"]},
                alici=f"firma:{d['firma_anahtar']}", eposta=eposta, kalem_ozet=ozet)


def _cevap_haberi(did: int, gecis: dict) -> None:
    with V.baglan() as c:
        d = I.davet_satir(c, did)
        pr = I.proje_al(c, d["proje_id"])
        baslar = I.baslar_al(c, did=did).get(did)
    _sessiz(B.olay, "cevap", proje=I.proje_ozet(pr),
            davet={"id": d["id"], "firma_ad": d["firma_ad"], "durum": d["durum"], "baslar": baslar},
            hepsi=gecis["hepsi"], karsilanabilir=gecis["karsilanabilir"])
    _sessiz(B.yenile_proje, pr["id"], "cevap")


def _teklif_haberi(pid: int, t: dict) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        s = I.sahip_bilgi(c, pr)
    B.olay("teklif", proje=I.proje_ozet(pr), alici=s["alici"], eposta=s["eposta"],
           tutar_metin=V.para_tr(t["tutar"], pr["para_birimi"]), teslim=t["teslim"],
           eksik="" if t["tam"] else t["eksik"], verilen=t["verilen"])


def _durum_haberi(pid: int, islem: str, notu: str, panelden: bool) -> None:
    """Panel işleminde proje sahibine (not ve e-postayla), müşteri iptalinde OSTİM'e; davetli firmalara notsuz."""
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        s = I.sahip_bilgi(c, pr) if panelden else None
        firmalar = I.durum_firmalari(c, pid, sadece_payli=islem in ("tamamla", "uretime_al"))
    P = I.proje_ozet(pr)
    ilk = {"alici": s["alici"], "eposta": s["eposta"]} if panelden else {"alici": "ostim", "eposta": ""}
    B.olay("durum", proje=P, islem=islem, notu=notu, alicilar=[ilk])
    if firmalar:
        B.olay("durum", proje=P, islem=islem, notu="", alicilar=[{"alici": f"firma:{a}", "eposta": ""} for a in firmalar])


def _karar_haberi(pid: int, karar: str, notu: str, musteri_ad: str) -> None:
    F = V.M._index() if karar == "onay" else {}
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        firmalar = I.karar_firmalari(c, pid, F) if karar == "onay" else []
        eksik = I.eksik_metni(I.kapsam(I.pay_ozet(I.pay_yukle(c, pid)))) if karar == "onay" else ""
    kalan = "" if not eksik else (f"Eksik kalan {eksik} için de teklif istiyor. " if pr["kalan_istek"]
                                  else f"Eksik kalan {eksik} için teklif istemiyor. ")
    B.olay("karar", proje=I.proje_ozet(pr), karar=karar, notu=notu, musteri_ad=musteri_ad, firmalar=firmalar,
           kalan_metin=kalan)


def _panel_mesaj_haberi(pid: int, kanal: str, yazi: str) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        if kanal == "musteri":
            s = I.sahip_bilgi(c, pr)
            alici, eposta = s["alici"], s["eposta"]
        else:
            alici, eposta = kanal, I.firma_eposta(c, kanal[len("firma:"):])
    B.olay("mesaj", proje=I.proje_ozet(pr), kanal=kanal, gonderen_tur="ostim", gonderen_ad="OSTİM", metin=yazi,
           alici=alici, eposta=eposta)


# ======================= Panel (panel_auth; yönetici işleri admin_auth) =======================
@router.get("/api/panel/sp-ozet")
def panel_sp_ozet(u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        o = I.panel_ozet_say(c, _okuyan(u))
    o["okunmamis_bildirim"] = B.bildirimler(_okuyan(u), "ostim", 0, n=1)["okunmamis"]
    return o


@router.get("/api/panel/projeler")
def panel_projeler(durum: str = "", q: str = "", u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        return I.proje_listesi(c, durum.strip(), q.strip()[:100], _okuyan(u))


@router.get("/api/panel/proje/{pid}")
def panel_proje(pid: int, u: dict = Depends(Y.panel)):
    return _proje_panel(pid, u)


@router.post("/api/panel/proje/{pid}/incele", dependencies=_O)
def panel_incele(pid: int, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        pr = I.panel_proje(c, pid)
    if pr["durum"] not in I.DUZENLEME_DURUM:
        raise HTTPException(409, "Bu aşamada inceleme başlatılamaz.")
    if not sp_ai.incele_baslat(pid, baslatan=u["ad"]):
        raise HTTPException(409, "İnceleme zaten sürüyor.")
    with V.baglan() as c:
        return {"ai": I.ai_durum(I.panel_proje(c, pid))}


@router.post("/api/panel/proje/{pid}/kalemler", dependencies=_O)
def panel_kalemler(pid: int, kalemler: str = Form(""), u: dict = Depends(Y.panel)):
    ls = I.kalemler_oku(kalemler, 1)
    with I.yaz() as c:
        I.kalemleri_kaydet(c, I.panel_proje(c, pid), ls)
        sonuc = I.kalem_listesi(c, pid)
    _sessiz(B.yenile_proje, pid, "kalem")
    return {"kalemler": sonuc}


@router.get("/api/panel/proje/{pid}/oneriler")
def panel_oneriler(pid: int, yenile: str = "0", u: dict = Depends(Y.panel)):
    """Saklı öneriler; yenile=1 ya da hiç hesaplanmamışsa yeniden hesaplanıp saklanır (inceleme sürerken saklanmaz)."""
    with V.baglan() as c:
        pr = I.panel_proje(c, pid)
    ai = I.ai_json(pr)
    if I.evet(yenile) or not isinstance(ai.get("oneriler"), list):
        ai = sp_ai.oneriler_hesapla(pid)
        if I.ai_durum(pr)["durum"] != "calisiyor":
            with I.yaz() as c:
                sakli = I.ai_json(I.panel_proje(c, pid))
                sakli.update(oneriler=ai.get("oneriler") or [], kaynak=ai.get("kaynak") or "kural")
                c.execute("update proje set ai=? where id=?", (json.dumps(sakli, ensure_ascii=False), pid))
    with V.baglan() as c:
        return {"oneriler": I.oneri_tazele(c, pr, ai.get("oneriler") or []), "kaynak": ai.get("kaynak") or "kural"}


@router.get("/api/panel/proje/{pid}/firma-ekle")
def panel_firma_ekle(pid: int, anahtar: str = "", u: dict = Depends(Y.panel)):
    """Önerilerde olmayan, elle seçilen firma; öneri satırıyla aynı biçimde. Yalnız okur."""
    f = V.M._index().get(anahtar)
    if not f:
        raise HTTPException(404, "Firma bulunamadı.")
    with V.baglan() as c:
        l = I.oneri_tazele(c, I.panel_proje(c, pid), [sp_ai.elle_firma(f, bool(I.firma_eposta(c, anahtar)))])
    if not l:
        raise HTTPException(400, "Projenin sahibi firma bu projeye davet edilemez.")
    return {"firma": l[0]}


@router.post("/api/panel/proje/{pid}/davet", dependencies=_O)
def panel_davet(pid: int, firmalar: str = Form(""), cevap_son: str = Form(""), notu: str = Form(""),
                u: dict = Depends(Y.panel)):
    F = V.M._index()
    with I.yaz() as c:
        eklenen = I.davet_et(c, I.panel_proje(c, pid), F, firmalar, cevap_son, notu, u["ad"])
    if eklenen:
        _sessiz(_davet_haberi, pid, eklenen, F)
        _sessiz(B.yenile_proje, pid, "davet")
    with V.baglan() as c:
        return {"davetler": I.davet_panel_listesi(c, pid), "eklenen": len(eklenen)}


@router.post("/api/panel/davet/{did}/geri", dependencies=_O)
def panel_davet_geri(did: int, u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        d, pr = I.panel_davet(c, did)
        degisti = I.davet_geri_al(c, d, pr)
    if degisti:
        _sessiz(B.olay, "davet_geri", proje=I.proje_ozet(pr),
                davet={"id": d["id"], "cevap_son": d["cevap_son"], "notu": d["notu"]}, alici=f"firma:{d['firma_anahtar']}")
        _sessiz(B.yenile_proje, pr["id"], "davet")
        _sessiz(B.yenile, f"firma:{d['firma_anahtar']}", pr["id"], "davet")
    with V.baglan() as c:
        return {"davet": I.davet_panel_tek(c, did)}


@router.post("/api/panel/davet/{did}/cevap", dependencies=_O)
def panel_davet_cevap(did: int, karar: str = Form(""), kalemler: str = Form(""), sebep: str = Form(""),
                      notu: str = Form(""), baslar: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        d, pr = I.panel_davet(c, did)
        gecis = I.cevap_yaz(c, d, pr, karar, kalemler, sebep, notu, f"panel:{u['ad']}", baslar)
    _sessiz(_cevap_haberi, did, gecis)
    with V.baglan() as c:
        return {"davet": I.davet_panel_tek(c, did)}


@router.post("/api/panel/proje/{pid}/atama", dependencies=_O)
def panel_atama(pid: int, atamalar: str = Form(""), oneri: str = Form(""), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        pr = I.panel_proje(c, pid)
        if I.evet(oneri):
            I.oneri_uygula(c, pr)
        else:
            I.atamalari_yaz(c, pr, atamalar)
    _sessiz(B.yenile_proje, pid, "atama")
    with V.baglan() as c:
        return I.atama_gorunumu(c, pid)


@router.post("/api/panel/proje/{pid}/teklif", dependencies=_O)
def panel_teklif(pid: int, tutar: str = Form(""), teslim: str = Form(""), notu: str = Form(""),
                 u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        t = I.teklif_gonder(c, I.panel_proje(c, pid), tutar, teslim, notu)
    _sessiz(_teklif_haberi, pid, t)
    _sessiz(B.yenile_proje, pid, "teklif")
    return _proje_panel(pid, u)


@router.post("/api/panel/proje/{pid}/durum", dependencies=_O)
def panel_durum(pid: int, islem: str = Form(""), notu: str = Form(""), u: dict = Depends(Y.panel)):
    islem = I.tek_satir(islem)
    notu = I.metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    with I.yaz() as c:
        I.panel_durum_degistir(c, I.panel_proje(c, pid), islem, notu)
    _sessiz(_durum_haberi, pid, islem, notu, True)
    _sessiz(B.yenile_proje, pid, "durum")
    return _proje_panel(pid, u)


@router.post("/api/panel/proje/{pid}/kalan", dependencies=_O)
def panel_kalan(pid: int, u: dict = Depends(Y.panel)):
    """Onaylanan kısmi teklifte eksik kalan miktar için yeni talep açar. {yeni: id}"""
    with I.yaz() as c:
        yeni = I.kalan_ac(c, I.panel_proje(c, pid))
    _sessiz(_kalan_haberi, yeni)
    _sessiz(B.yenile_proje, pid, "durum")
    _sessiz(B.yenile_proje, yeni, "talep")
    return {"yeni": yeni}


def _kalan_haberi(pid: int) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, pid)
        s, ozet = I.sahip_bilgi(c, pr), V.kalem_ozet(I.kalem_listesi(c, pid))
    B.bildir(s["alici"], "talep", "Eksik kalan miktar için yeniden teklif topluyoruz", f"{pr['kod']}: {ozet}", pid, f"#talep/{pid}")


@router.get("/api/panel/proje/{pid}/mesajlar")
def panel_mesajlar(pid: int, kanal: str = "", u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        kanal, ad, _ = I.panel_kanal(c, I.panel_proje(c, pid), kanal)
        ls = I.mesaj_listesi(c, pid, kanal, panel=True)
    if ls:
        _sessiz(B.okundu_isaretle, _okuyan(u), f"mesaj:{pid}:{kanal}", ls[-1]["id"])
    return {"kanal": kanal, "ad": ad, "mesajlar": ls}


@router.post("/api/panel/proje/{pid}/mesaj", dependencies=_O)
def panel_mesaj(pid: int, kanal: str = Form(""), metin: str = Form(""), u: dict = Depends(Y.panel)):
    yazi = I.metin(metin, 1, 4000, "Mesaj 1-4000 harf olmalı.", cok=True)
    Y.hiz_harca("mesaj", _okuyan(u), "Çok hızlı mesaj gönderiyorsun. Biraz bekle.")
    with I.yaz() as c:
        kanal, _, d = I.panel_kanal(c, I.panel_proje(c, pid), kanal)
        if d and d["durum"] == "geri_alindi":
            raise HTTPException(409, "Davet geri alındı; firma bu mesajı göremez.")
        m = I.mesaj_ekle(c, pid, kanal, "ostim", u["ad"], yazi)
    _sessiz(_panel_mesaj_haberi, pid, kanal, yazi)
    _sessiz(B.yenile_proje, pid, "mesaj")
    return {"mesaj": I.mesaj_nesne(m, panel=True)}


_PANEL_DOSYA_SQL = "select f.* from dosya f join proje p on p.id=f.proje_id where f.id=? and p.durum!='taslak'"


@router.get("/api/panel/sp-dosya/{fid}")
def panel_dosya(fid: int, u: dict = Depends(Y.panel)):
    with V.baglan() as c:
        r = c.execute(_PANEL_DOSYA_SQL, (fid,)).fetchone()
    if not r:
        raise I.bulunamadi()
    return _dosya_yaniti(r)


@router.post("/api/panel/sp-dosya/{fid}/firmaya", dependencies=_O)
def panel_dosya_firmaya(fid: int, acik: str = Form("1"), u: dict = Depends(Y.panel)):
    with I.yaz() as c:
        if not c.execute(_PANEL_DOSYA_SQL, (fid,)).fetchone():
            raise I.bulunamadi()
        c.execute("update dosya set firmaya_acik=? where id=?", (1 if I.evet(acik) else 0, fid))
        r = c.execute("select * from dosya where id=?", (fid,)).fetchone()
    _sessiz(B.yenile_proje, r["proje_id"], "dosya")
    return {"dosya": I.dosya_nesne(r, panel=True)}


@router.get("/api/panel/firma-hesaplar")
def panel_firma_hesaplar(u: dict = Depends(Y.panel)):
    alan = ("firma_anahtar", "firma_ad", "kullanici_adi", "aktif", "son_giris", "sifre_degismeli")
    return {"hesaplar": [{a: h[a] for a in alan} for h in Y.firma_hesaplari()]}


@router.get("/api/panel/firma-hesap")
def panel_firma_hesap(anahtar: str = "", u: dict = Depends(Y.admin)):
    return Y.firma_hesap_bilgi(anahtar)


@router.post("/api/panel/firma-hesap", dependencies=_O)
def panel_firma_hesap_ac(anahtar: str = Form(""), kullanici_adi: str = Form(""), sifre: str = Form(""),
                         u: dict = Depends(Y.admin)):
    return {"hesap": Y.firma_hesap_ac(anahtar, kullanici_adi, sifre, u["ad"])}


@router.post("/api/panel/firma-hesap/sifirla", dependencies=_O)
def panel_firma_hesap_sifirla(anahtar: str = Form(""), sifre: str = Form(""), u: dict = Depends(Y.admin)):
    return {"hesap": Y.firma_hesap_sifirla(anahtar, sifre)}


@router.post("/api/panel/firma-hesap/durum", dependencies=_O)
def panel_firma_hesap_durum(anahtar: str = Form(""), aktif: str = Form(""), u: dict = Depends(Y.admin)):
    return {"hesap": Y.firma_hesap_durum(anahtar, I.evet(aktif))}


def _ayar_gorunumu() -> dict:
    a, d = V.ayar(), B.eposta_durum()
    try:
        bagli, hitap = bool(V.M._wa.ready()), (V.M._wa.ayar() or {}).get("hitap") or ""
    except Exception:
        bagli, hitap = False, ""
    return {"eposta": {"acik": bool(a["eposta_acik"]), "adres": a["adres"], "ad": a["ad"],
                       "sifre_var": bool(V.eposta_sifre()), "ostim_eposta": a["ostim_eposta"],
                       "gunluk_sinir": d.get("gunluk_sinir", 150), "bugun": d.get("bugun", 0),
                       "bekleyen": d.get("bekleyen", 0)},
            "whatsapp": {"acik": bool(a["wa_acik"]), "bagli": bagli, "hitap": hitap, "bugun": (d.get("wa") or {}).get("gonderildi", 0),
                         "bekleyen": (d.get("wa") or {}).get("bekliyor", 0), "hata": (d.get("wa") or {}).get("hata", 0)},
            "portal_url": a["portal_url"],
            "havale": {"banka": a["banka"], "iban": a["iban"], "hesap_ad": a["hesap_ad"], "pesinat": a["pesinat"]},
            "kurallar": {k: a[k] for k in ("itiraz_gun", "ek_tatil", "sira_saat", "sira_oto")}}


def _iban(s: str) -> str:
    """TR IBAN, ISO 13616 check digits verified; empty clears it."""
    t = "".join(s.split()).upper()
    if not t:
        return ""
    if not re.fullmatch(r"TR\d{24}", t) or int("".join(str(int(ch, 36)) for ch in t[4:] + t[:4])) % 97 != 1:
        raise HTTPException(400, "IBAN hatalı. TR ile başlayan 26 haneyi kontrol et.")
    return t


def _portal_url(s: str) -> str:
    """Kök adres (sonundaki /portal atılır); boş bırakılırsa son isteğin adresi kullanılır."""
    t = s.strip().rstrip("/")
    if t.endswith("/portal"):
        t = t[: -len("/portal")]
    if not t:
        return ""
    p = urlsplit(t)
    if p.scheme not in ("http", "https") or not p.netloc or p.query or p.fragment or len(t) > 200:
        raise HTTPException(400, "Portal adresi http:// ya da https:// ile başlayan kök adres olmalı "
                                 "(ör. https://ostim.example.com).")
    return t


@router.get("/api/panel/sp-ayar")
def panel_sp_ayar(u: dict = Depends(Y.admin)):
    return _ayar_gorunumu()


@router.post("/api/panel/sp-ayar", dependencies=_O)
def panel_sp_ayar_kaydet(eposta_acik: str | None = Form(None), adres: str | None = Form(None),
                         ad: str | None = Form(None), sifre: str | None = Form(None), sifre_sil: str | None = Form(None),
                         ostim_eposta: str | None = Form(None), wa_acik: str | None = Form(None),
                         portal_url: str | None = Form(None), banka: str | None = Form(None), iban: str | None = Form(None),
                         hesap_ad: str | None = Form(None), pesinat: str | None = Form(None), itiraz_gun: str | None = Form(None),
                         ek_tatil: str | None = Form(None), sira_saat: str | None = Form(None), sira_oto: str | None = Form(None),
                         u: dict = Depends(Y.admin)):
    """Yalnız gönderilen alanlar değişir; şifre boşsa korunur ve hiçbir yanıtta dönmez."""
    yeni = {}
    if adres is not None:
        yeni["adres"] = Y.eposta_dogrula(adres, "Gönderen Gmail adresi geçerli değil.") if adres.strip() else ""
    if ad is not None:
        yeni["ad"] = I.metin(ad, 0, 80, "Gönderen adı en çok 80 harf olmalı.") or V.AYAR_VARSAYILAN["ad"]
    if ostim_eposta is not None:
        yeni["ostim_eposta"] = (Y.eposta_dogrula(ostim_eposta, "OSTİM bildirim adresi geçerli değil.")
                                if ostim_eposta.strip() else "")
    if portal_url is not None:
        yeni["portal_url"] = _portal_url(portal_url)
    if banka is not None:
        yeni["banka"] = I.metin(banka, 0, 80, "Banka adı en çok 80 harf olmalı.")
    if hesap_ad is not None:
        yeni["hesap_ad"] = I.metin(hesap_ad, 0, 120, "Hesap sahibi en çok 120 harf olmalı.")
    if iban is not None:
        yeni["iban"] = _iban(iban)
    if pesinat is not None:
        p = I.tam_sayi(pesinat) if pesinat.strip() else 0
        if p is None or not 0 <= p <= 100:
            raise HTTPException(400, "Peşinat 0 ile 100 arasında olmalı.")
        yeni["pesinat"] = p
    if itiraz_gun is not None:
        g = I.tam_sayi(itiraz_gun)
        if g is None or not 0 <= g <= 60:
            raise HTTPException(400, "İtiraz süresi 0 ile 60 iş günü arasında olmalı.")
        yeni["itiraz_gun"] = g
    if sira_saat is not None:
        g = I.sayi_oku(sira_saat)
        if g is None or not 0 <= g <= 100:
            raise HTTPException(400, "Sıradaki firma süresi 0 ile 100 saat arasında olmalı.")
        yeni["sira_saat"] = g
    if sira_oto is not None:
        yeni["sira_oto"] = I.evet(sira_oto)
    if ek_tatil is not None:
        gunler = [x for x in re.split(r"[\s,;]+", ek_tatil) if x]
        if len(gunler) > 100 or any(not V.iso_tarih(x) for x in gunler):
            raise HTTPException(400, "Ek tatilleri 2029-02-14 biçiminde yaz.")
        yeni["ek_tatil"] = sorted(set(gunler))
    if eposta_acik is not None:
        yeni["eposta_acik"] = I.evet(eposta_acik)
    if wa_acik is not None:
        yeni["wa_acik"] = I.evet(wa_acik)
    if yeni.get("eposta_acik") and not yeni.get("adres", V.ayar()["adres"]):
        raise HTTPException(400, "E-postayı açmak için gönderen Gmail adresini yaz.")
    sifre = "".join((sifre or "").split())
    if len(sifre) > 200:
        raise HTTPException(400, "Uygulama şifresi çok uzun.")
    if I.evet(sifre_sil):
        V.eposta_sifre_sil()
    elif sifre:
        V.eposta_sifre_yaz(sifre)
    V.ayar_kaydet(yeni)
    return _ayar_gorunumu()


@router.post("/api/panel/sp-ayar/dene", dependencies=_O)
def panel_sp_ayar_dene(alici: str = Form(""), u: dict = Depends(Y.admin)):
    return B.eposta_dene(I.tek_satir(alici)[:120])


@router.get("/api/panel/sp-bildirimler")
def panel_sp_bildirimler(sonra: str = "0", u: dict = Depends(Y.panel)):
    return B.bildirimler(_okuyan(u), "ostim", _sayi(sonra))


@router.post("/api/panel/sp-bildirimler/okundu", dependencies=_O)
def panel_sp_bildirim_okundu(son_id: str = Form("0"), u: dict = Depends(Y.panel)):
    B.okundu_isaretle(_okuyan(u), "bildirim", _sayi(son_id))
    return {"okunmamis": B.bildirimler(_okuyan(u), "ostim", 0, n=1)["okunmamis"]}


@router.get("/api/panel/sp-akis")
async def panel_sp_akis(request: Request, u: dict = Depends(Y.panel)):
    B.loop_yakala()
    return await B.akis_yaniti(request, "ostim", _okuyan(u))


# ======================= Portal (aksi yazılmadıkça portal_tam) =======================
@router.post("/api/portal/kayit", dependencies=_O)
def portal_kayit(request: Request, response: Response, unvan: str = Form(""), vergi_no: str = Form(""),
                 ad: str = Form(""), soyad: str = Form(""), eposta: str = Form(""), telefon: str = Form(""),
                 adres: str = Form(""), sifre: str = Form(""), kvkk: str = Form("")):
    alanlar = {"unvan": unvan, "vergi_no": vergi_no, "ad": ad, "soyad": soyad, "telefon": telefon, "adres": adres}
    return {"ben": Y.kayit(request, response, alanlar, eposta, sifre, kvkk)}


@router.post("/api/portal/giris", dependencies=_O)
def portal_giris(request: Request, response: Response, tur: str = Form(""), kimlik: str = Form(""),
                 sifre: str = Form("")):
    return {"ben": Y.giris(request, response, tur, kimlik, sifre)}


@router.post("/api/portal/cikis", dependencies=_O)
def portal_cikis(request: Request, response: Response):
    Y.oturum_kapat(request, response)
    return {"ok": True}


@router.get("/api/portal/ben")
def portal_ben(k: dict = Depends(Y.portal_kim)):
    return k


@router.post("/api/portal/sifre", dependencies=_O)
def portal_sifre(request: Request, eski: str = Form(""), yeni: str = Form(""), k: dict = Depends(Y.portal_kim)):
    return {"ben": Y.sifre_degistir(request, k, eski, yeni)}


@router.get("/api/portal/ozet")
def portal_ozet(k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        o = I.portal_ozet_say(c, k)
    o["okunmamis_bildirim"] = B.bildirimler(k["alici"], k["alici"], 0, n=1)["okunmamis"]
    return o


@router.get("/api/portal/talepler")
def portal_talepler(k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        return {"talepler": I.talep_listesi(c, k)}


@router.post("/api/portal/talep", dependencies=_O)
def portal_talep_ac(baslik: str = Form(""), aciklama: str = Form(""), kalemler: str = Form(""), butce: str = Form(""),
                    para_birimi: str = Form(""), baslangic: str = Form(""), bitis: str = Form(""),
                    teslim_adres: str = Form(""), kalite: str | None = Form(None), k: dict = Depends(Y.portal_tam)):
    t = I.talep_oku(baslik, aciklama, kalemler, butce, para_birimi, baslangic, bitis)
    with I.yaz() as c:
        pid = I.talep_olustur(c, k, t)
        sp_ek.adres_yaz(c, pid, teslim_adres)
        sp_kalite.istek_yaz(c, pid, kalite)
    _sessiz(B.yenile, k["alici"], pid, "talep")
    return {"talep": _talep(pid, k)}


@router.post("/api/portal/talep/{pid}/guncelle", dependencies=_O)
def portal_talep_guncelle(pid: int, baslik: str = Form(""), aciklama: str = Form(""), kalemler: str = Form(""),
                          butce: str = Form(""), para_birimi: str = Form(""), baslangic: str = Form(""),
                          bitis: str = Form(""), teslim_adres: str | None = Form(None), kalite: str | None = Form(None),
                          k: dict = Depends(Y.portal_tam)):
    t = I.talep_oku(baslik, aciklama, kalemler, butce, para_birimi, baslangic, bitis)
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        I.talep_guncelle(c, pr, t)
        if teslim_adres is not None:
            sp_ek.adres_yaz(c, pid, teslim_adres)
        sp_kalite.istek_yaz(c, pid, kalite)
    _yenile(k, pr, "talep")
    return {"talep": _talep(pid, k)}


@router.get("/api/portal/talep/{pid}")
def portal_talep(pid: int, k: dict = Depends(Y.portal_tam)):
    return _talep(pid, k)


@router.post("/api/portal/talep/{pid}/dosya", dependencies=_O)
def portal_talep_dosya(pid: int, dosya: UploadFile | None = File(None), k: dict = Depends(Y.portal_tam)):
    if dosya is None:
        raise HTTPException(400, "Dosya seç.")
    with V.baglan() as c:
        I.dosya_eklenebilir(c, I.talep_al(c, pid, k))
    kayit = I.dosya_yaz(dosya.file, dosya.filename, pid)
    try:
        with I.yaz() as c:
            pr = I.talep_al(c, pid, k)
            I.dosya_eklenebilir(c, pr)
            r = I.dosya_ekle(c, pid, k, kayit)
    except BaseException:
        kayit["tam"].unlink(missing_ok=True)
        raise
    _yenile(k, pr, "dosya")
    return {"dosya": I.dosya_nesne(r, panel=False)}


@router.post("/api/portal/talep/{pid}/dosya/{fid}/sil", dependencies=_O)
def portal_talep_dosya_sil(pid: int, fid: int, k: dict = Depends(Y.portal_tam)):
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        r = c.execute("select yol from dosya where id=? and proje_id=?", (fid, pid)).fetchone()
        if not r:
            raise I.bulunamadi()
        if pr["durum"] not in I.DOSYA_SIL_DURUM:
            raise HTTPException(409, "Bu aşamada dosya silinemez.")
        c.execute("delete from dosya where id=?", (fid,))
        c.execute("update proje set guncelleme=? where id=?", (V.simdi(), pid))
    I.dosya_diskten_sil(r["yol"])
    _yenile(k, pr, "dosya")
    return {"ok": True}


@router.post("/api/portal/talep/{pid}/gonder", dependencies=_O)
def portal_talep_gonder(pid: int, k: dict = Depends(Y.portal_tam)):
    with I.yaz() as c:
        I.talep_gonder(c, I.talep_al(c, pid, k))
        pr = I.proje_al(c, pid)
    _sessiz(B.olay, "talep_geldi", proje=I.proje_ozet(pr), musteri_ad=k["unvan"])
    _sessiz(B.yenile_proje, pid, "talep")
    return {"talep": _talep(pid, k)}


@router.post("/api/portal/talep/{pid}/iptal", dependencies=_O)
def portal_talep_iptal(pid: int, notu: str = Form(""), k: dict = Depends(Y.portal_tam)):
    notu = I.metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    with I.yaz() as c:
        pr = I.talep_al(c, pid, k)
        I.talep_iptal(c, pr)
    if pr["durum"] != "taslak":
        _sessiz(_durum_haberi, pid, "iptal", notu, False)
    _yenile(k, pr, "durum")
    return {"talep": _talep(pid, k)}


@router.post("/api/portal/talep/{pid}/karar", dependencies=_O)
def portal_talep_karar(pid: int, karar: str = Form(""), notu: str = Form(""), kalan: str = Form(""),
                       k: dict = Depends(Y.portal_tam)):
    karar = I.tek_satir(karar)
    notu = I.metin(notu, 0, 1000, "Not en çok 1000 harf olmalı.", cok=True)
    with I.yaz() as c:
        I.talep_karar(c, I.talep_al(c, pid, k), karar, notu, kalan)
    _sessiz(_karar_haberi, pid, karar, notu, k["unvan"])
    _sessiz(B.yenile_proje, pid, "karar")
    return {"talep": _talep(pid, k)}


@router.get("/api/portal/davetler")
def portal_davetler(k: dict = Depends(Y.portal_firma)):
    with V.baglan() as c:
        return {"davetler": I.firma_davetleri(c, k)}


@router.get("/api/portal/davet/{did}")
def portal_davet(did: int, k: dict = Depends(Y.portal_firma)):
    return _davet_detay(did, k)


@router.post("/api/portal/davet/{did}/cevap", dependencies=_O)
def portal_davet_cevap(did: int, karar: str = Form(""), kalemler: str = Form(""), sebep: str = Form(""),
                       notu: str = Form(""), baslar: str = Form(""), k: dict = Depends(Y.portal_firma)):
    with I.yaz() as c:
        d, pr = I.davet_al(c, did, k)
        gecis = I.cevap_yaz(c, d, pr, karar, kalemler, sebep, notu, f"portal:{k['kullanici_adi']}", baslar)
    _sessiz(_cevap_haberi, did, gecis)
    return _davet_detay(did, k)


@router.get("/api/portal/mesajlar")
def portal_mesajlar(proje_id: str = "", k: dict = Depends(Y.portal_tam)):
    pid = _sayi(proje_id)
    with V.baglan() as c:
        _, kanal = I.portal_kanal(c, pid, k)
        ls = I.mesaj_listesi(c, pid, kanal, panel=False)
    if ls:
        _sessiz(B.okundu_isaretle, k["alici"], f"mesaj:{pid}:{kanal}", ls[-1]["id"])
    return {"kanal": kanal, "mesajlar": ls}


@router.post("/api/portal/mesaj", dependencies=_O)
def portal_mesaj(proje_id: str = Form(""), metin: str = Form(""), k: dict = Depends(Y.portal_tam)):
    pid = _sayi(proje_id)
    yazi = I.metin(metin, 1, 4000, "Mesaj 1-4000 harf olmalı.", cok=True)
    Y.hiz_harca("mesaj", k["alici"], "Çok hızlı mesaj gönderiyorsun. Biraz bekle.")
    with I.yaz() as c:
        pr, kanal = I.portal_kanal(c, pid, k)
        if pr["durum"] == "taslak":
            raise HTTPException(409, "Talebi gönderdikten sonra OSTİM'e mesaj yazabilirsin.")
        m = I.mesaj_ekle(c, pid, kanal, "musteri" if kanal == "musteri" else "firma", k["ad"], yazi)
    _sessiz(B.olay, "mesaj", proje=I.proje_ozet(pr), kanal=kanal, gonderen_tur=m["gonderen_tur"], gonderen_ad=k["ad"],
            metin=yazi, alici="ostim", eposta="")
    _yenile(k, pr, "mesaj")
    return {"mesaj": I.mesaj_nesne(m, panel=False)}


@router.get("/api/portal/kutular")
def portal_kutular(k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        return {"kutular": I.kutular(c, k)}


@router.get("/api/portal/profil")
def portal_profil(k: dict = Depends(Y.portal_tam)):
    return Y.profil(k)


@router.post("/api/portal/profil", dependencies=_O)
def portal_profil_kaydet(urunler: str | None = Form(None), malzemeler: str | None = Form(None),
                         kapasite: str | None = Form(None), sorumlu_ad: str | None = Form(None),
                         sorumlu_telefon: str | None = Form(None), sorumlu_eposta: str | None = Form(None),
                         cep: str | None = Form(None), unvan: str | None = Form(None), vergi_no: str | None = Form(None), ad: str | None = Form(None),
                         soyad: str | None = Form(None), telefon: str | None = Form(None), adres: str | None = Form(None),
                         k: dict = Depends(Y.portal_tam)):
    gelen = {"urunler": urunler, "malzemeler": malzemeler, "kapasite": kapasite, "sorumlu_ad": sorumlu_ad,
             "sorumlu_telefon": sorumlu_telefon, "sorumlu_eposta": sorumlu_eposta, "cep": cep, "unvan": unvan, "vergi_no": vergi_no,
             "ad": ad, "soyad": soyad, "telefon": telefon, "adres": adres}
    return Y.profil_kaydet(k, {a: v for a, v in gelen.items() if v is not None})


@router.get("/api/portal/bildirimler")
def portal_bildirimler(sonra: str = "0", k: dict = Depends(Y.portal_tam)):
    return B.bildirimler(k["alici"], k["alici"], _sayi(sonra))


@router.post("/api/portal/bildirimler/okundu", dependencies=_O)
def portal_bildirim_okundu(son_id: str = Form("0"), k: dict = Depends(Y.portal_tam)):
    B.okundu_isaretle(k["alici"], "bildirim", _sayi(son_id))
    return {"okunmamis": B.bildirimler(k["alici"], k["alici"], 0, n=1)["okunmamis"]}


@router.get("/api/portal/akis")
async def portal_akis(request: Request, k: dict = Depends(Y.portal_tam)):
    B.loop_yakala()
    return await B.akis_yaniti(request, k["alici"], k["alici"])


@router.get("/api/portal/dosya/{fid}")
def portal_dosya(fid: int, k: dict = Depends(Y.portal_tam)):
    with V.baglan() as c:
        r = I.portal_dosya_al(c, fid, k)
    return _dosya_yaniti(r)


# üretim takibi, yedek firma ve kapasite uçları
router.include_router(sp_uretim_uc.router)
import sp_ek  # noqa: E402  ödeme, karne, uyarı, rapor, puan, adres, hasar fotoğrafı
router.include_router(sp_ek.router)
import sp_fiyat  # noqa: E402  anında tahmini fiyat
router.include_router(sp_fiyat.router)
import sp_basvuru  # noqa: E402  firma başvurusu
router.include_router(sp_basvuru.router)
import sp_kalite  # noqa: E402  kalite belgeleri ve OSTİM onayı
router.include_router(sp_kalite.router)
import sp_sira  # noqa: E402  sıradaki firmaya geçiş
router.include_router(sp_sira.router)
import sp_dil  # noqa: E402  portal and panel languages
router.include_router(sp_dil.router)
