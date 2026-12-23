"""Sipariş portalı: gönderimler, teslim alma, teslimat sorunu (eksik, hasarlı, yanlış) ve iade.

Her "yola çıktı" işareti bir sevkiyat satırıdır. uretim.sevk_adet ve teslim_adet bu satırlardan hesaplanır; başka yerde
yazılmaz. Sorunu müşteri (ya da onun adına OSTİM) bildirir, kararı OSTİM verir:
- yeniden_gonder: eksik kalan mal ya da fazladan sağlam ürün firmada duruyor; miktar "gönderilmeyi bekliyor"a döner,
- yeniden_yap: ürün kusurlu; miktar "üretilecek"e döner,
- kapat: müşteri ürünü bu hâliyle kabul etti ya da sorun giderildi; teslim alınmış sayılır.
Mal firmadan doğrudan müşteriye gitmez (sevkiyat.yer): ostime (firma yolladı) -> ostimde (OSTİM teslim aldı) -> musteri
(OSTİM yolladı). Dijital iş doğrudan müşteriye gider. OSTİM'de çıkan sorunun (teslim_sorun.yer='ostim')
yalnız türünü ve miktarını müşteri de görür; yazılan metni ve karar notunu görmez.
İade müşteriden doğrudan firmaya gitmez: bekliyor -> yolda (müşteri gönderdi) -> ostimde -> firmaya (OSTİM gönderdi) -> alindi.
Müşteri firma adını, firma da müşterinin kim olduğunu ve yazdığı metni görmez.
"""
from fastapi import HTTPException

import sp_is as I
import sp_takvim as T
import sp_veri as V

EPS = 1e-9
CIFT_SN = 10                  # aynı gönderim bu süre içinde ikinci kez kaydedilmez
SORUN_TUR = {"eksik": "Eksik geldi", "hasarli": "Hasarlı geldi", "yanlis": "Yanlış ya da kusurlu geldi"}
COZUM = {"yeniden_gonder": "Yeniden gönderilecek", "yeniden_yap": "Yeniden yapılıp gönderilecek", "kapat": "Sorun kapatıldı"}

_SQL = ("select s.*, k.ad kalem_ad, k.birim, k.tur kalem_tur, d.firma_ad, d.firma_anahtar, "
        "coalesce((select sum(t.adet) from teslim_sorun t where t.sevkiyat_id=s.id and t.durum='acik'),0) sorunlu "
        "from sevkiyat s join kalem k on k.id=s.kalem_id join davet d on d.id=s.davet_id where s.iptal=0 ")


# ---------------- okuma ----------------
def al(c, sid) -> dict:
    s = V.satir(c.execute(_SQL + "and s.id=?", (sid,)).fetchone())
    if not s:
        raise I.bulunamadi()
    return s


def bekleyen(s: dict) -> float:
    """Yolda olan, hakkında henüz bir şey söylenmemiş miktar."""
    x = s["adet"] - s["alinan"] - s["geri"] - s["sorunlu"]
    return x if x > EPS else 0.0


def durum(s: dict) -> str:
    if s["sorunlu"] > EPS:
        return "sorun"
    if bekleyen(s):
        return s["yer"] if s["yer"] in ("ostime", "ostimde") else "yolda"
    return "teslim" if s["alinan"] > EPS else "iade"


def liste(c, pid, kim: str, did=None) -> list[dict]:
    """kim: panel | firma | musteri. Yeni gönderim önce."""
    sorunlar: dict[int, list] = {}
    for t in c.execute("select t.* from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id where s.proje_id=? order by t.id", (pid,)):
        x = {"id": t["id"], "tur": t["tur"], "tur_ad": SORUN_TUR.get(t["tur"], t["tur"]), "adet": t["adet"], "durum": t["durum"],
             "olusturma": t["olusturma"], "cozum": t["cozum"], "cozum_ad": COZUM.get(t["cozum"], ""), "cozum_not": t["cozum_not"],
             "cozum_z": t["cozum_z"], "yer": t["yer"], "iade": t["iade"], "iade_z": t["iade_z"], "iade_yol_z": t["iade_yol_z"], "iade_ostim_z": t["iade_ostim_z"]}
        if kim != "firma":
            x["iade_takip"] = t["iade_takip"]
        if kim != "musteri":
            x["iade_f_takip"], x["iade_firma_z"] = t["iade_f_takip"], t["iade_firma_z"]
        elif t["iade"] in ("firmaya", "alindi"):         # müşterinin işi OSTİM teslim alınca biter
            x["iade"], x["iade_z"] = "ostimde", t["iade_ostim_z"]
        if kim != "firma":
            x["metin"] = t["metin"]
        if kim == "panel":
            x["bildiren"] = t["bildiren"]
        sorunlar.setdefault(t["sevkiyat_id"], []).append(x)
    try:
        import sp_ek
        fot = sp_ek.sorun_fotolari(c, [x["id"] for l in sorunlar.values() for x in l])
        for l in sorunlar.values():
            for x in l:
                x["fotolar"] = fot.get(x["id"], [])
    except Exception:
        __import__("traceback").print_exc()
    ek, deg = ("and s.davet_id=? ", (did,)) if did is not None else ("", ())
    out = []
    for r in c.execute(_SQL + "and s.proje_id=? " + ek + "order by s.id desc", (pid, *deg)):
        s, l = dict(r), sorunlar.get(r["id"], [])
        if kim == "musteri":                             # OSTİM'de ayrılan ürün müşterinin gönderiminden düşer
            ayri = sum(t["adet"] for t in l if t["yer"] == "ostim" and t["cozum"] != "kapat")
            acik = sum(t["adet"] for t in l if t["yer"] == "ostim" and t["durum"] == "acik")
            l = [t for t in l if t["yer"] != "ostim"]
            s["adet"], s["sorunlu"], s["geri"] = s["adet"] - ayri, s["sorunlu"] - acik, s["geri"] - (ayri - acik)
            if s["adet"] <= EPS:
                continue
        x = {"id": s["id"], "kalem_id": s["kalem_id"], "kalem_ad": s["kalem_ad"], "birim": s["birim"], "tur": s["kalem_tur"],
             "adet": s["adet"], "alinan": s["alinan"], "geri": s["geri"], "bekleyen": bekleyen(s), "sorunlu": s["sorunlu"],
             "takip": s["takip"], "durum": durum(s), "gonderim": s["gonderim"], "teslim_z": s["teslim_z"],
             "yer": s["yer"], "ostim_z": s["ostim_z"], "musteri_z": s["musteri_z"],
             "aktarma": s["yer"] != "musteri" or bool(s["musteri_z"]), "sorunlar": l}
        x["bildirilebilir"] = x["bekleyen"] or s["alinan"]
        x["itiraz"] = T.itiraz(s) if kim != "firma" else None
        if kim == "musteri" and not x["bekleyen"] and x["itiraz"] and not x["itiraz"]["acik"]:
            x["bildirilebilir"] = 0                      # itiraz süresi doldu
        if kim == "panel":
            x["musteri_takip"] = s["musteri_takip"]
        elif kim == "musteri" and x["aktarma"]:          # firmanın kargosu müşteriyi ilgilendirmez
            x["takip"] = s["musteri_takip"]
            x["ayrilan"] = ayri
            if s["yer"] != "musteri":
                x["bekleyen"] = x["bildirilebilir"] = 0
        if kim != "musteri":
            x["davet_id"] = s["davet_id"]
        if kim == "panel":
            x["firma_ad"] = s["firma_ad"]
        out.append(x)
    return out


# ---------------- yazma ----------------
def _esitle(c, did, kid, **ek) -> None:
    import sp_uretim as U
    r = c.execute("select coalesce(sum(adet-geri),0), coalesce(sum(alinan),0), max(gonderim), max(teslim_z) from sevkiyat "
                  "where davet_id=? and kalem_id=? and iptal=0", (did, kid)).fetchone()
    U.uretim_yaz(c, did, kid, sevk_adet=max(r[0], 0), teslim_adet=max(r[1], 0), sevk_z=r[2] if r[0] > EPS else None,
                 teslim_z=r[3] if r[1] > EPS else None, guncelleme=V.simdi(), **ek)


def _kayit(c, s: dict, tur: str, metin: str, yazan_tur: str, yazan: str, adet=None, panel_metin: str = "") -> None:
    import sp_uretim as U
    i = U.kayit_ekle(c, s["proje_id"], s["davet_id"], s["kalem_id"], tur, metin, yazan_tur, yazan, adet, panel_metin)
    c.execute("update uretim_kayit set sevkiyat_id=? where id=?", (s["id"], i))
    c.execute("update proje set guncelleme=? where id=?", (V.simdi(), s["proje_id"]))


def takip_oku(ham, kalem_tur: str) -> str:
    """Kargo/irsaliye numarası; dijital işte teslim bağlantısı."""
    if kalem_tur in V.DIJITAL:
        t = I.metin(ham, 0, 500, "Teslim bağlantısı en çok 500 harf olmalı.")
        if t and not t.lower().startswith(("http://", "https://")):
            raise HTTPException(400, "Teslim bağlantısı http:// ya da https:// ile başlamalı.")
        return t
    return I.metin(ham, 0, 80, "İrsaliye ya da kargo numarası en çok 80 harf olmalı.")


def gonder(c, r: dict, adet: float, takip: str, yazan_tur: str, yazan: str, ek: str = "") -> int:
    """r: sp_uretim pay satırı. Miktar sınırlarını çağıran denetler."""
    simdi = V.simdi()
    if c.execute("select 1 from sevkiyat where davet_id=? and kalem_id=? and iptal=0 and abs(adet-?)<1e-9 and takip=? and gonderim>?",
                 (r["davet_id"], r["kalem_id"], adet, takip, simdi - CIFT_SN)).fetchone():
        raise HTTPException(409, "Bu gönderim az önce kaydedildi.")
    dijital = r["kalem_tur"] in V.DIJITAL
    sid = c.execute("insert into sevkiyat(proje_id, davet_id, kalem_id, adet, takip, gonderen_tur, gonderen, gonderim, yer) "
                    "values (?,?,?,?,?,?,?,?,?)", (r["proje_id"], r["davet_id"], r["kalem_id"], adet, takip, yazan_tur, yazan,
                                                  simdi, "musteri" if dijital else "ostime")).lastrowid
    _esitle(c, r["davet_id"], r["kalem_id"], **({"takip": takip} if takip else {}))
    no = "" if not takip else f" Teslim bağlantısı: {takip}" if dijital else f" İrsaliye/kargo no: {takip}."
    ne = "incelemeye gönderildi" if dijital else "OSTİM'e doğru yola çıktı"
    _kayit(c, al(c, sid), "sevk", f"{V.sayi_tr(adet)} {r['birim']} {ne}.{no}{ek}",
           yazan_tur, yazan, adet)
    return sid


def _yazilabilir(c, s: dict) -> None:
    if I.proje_al(c, s["proje_id"])["durum"] != "uretimde":
        raise HTTPException(409, "Bu sipariş tamamlandı; teslimat artık değiştirilemez. OSTİM'e yazın.")


def _itiraz(c, s: dict, yazan_tur: str) -> None:
    if yazan_tur != "musteri" or bekleyen(s) or s["alinan"] <= EPS:
        return
    it = T.itiraz(s)
    if it and not it["acik"]:
        raise HTTPException(409, f"İtiraz süresi {V.tarih_tr(it['son'])} günü doldu (teslimden sonra {it['gun']} iş günü). OSTİM'e mesaj yazabilirsiniz.")
    if it:
        c.execute("update proje set durum='uretimde', guncelleme=? where id=? and durum='tamamlandi'", (V.simdi(), s["proje_id"]))


def ostim_al(c, s: dict, yazan: str) -> float:
    """Firmanın gönderdiği mal OSTİM'e ulaştı."""
    _yazilabilir(c, s)
    if s["yer"] != "ostime":
        raise HTTPException(409, "Bu gönderim OSTİM'e zaten ulaştı.")
    c.execute("update sevkiyat set yer='ostimde', ostim_z=? where id=?", (V.simdi(), s["id"]))
    x = bekleyen(s)
    _kayit(c, s, "ostimde", f"{V.sayi_tr(x)} {s['birim']} OSTİM'e ulaştı.", "ostim", yazan, x)
    return x


def _kapi(c, s: dict) -> None:
    import sp_kalite                                     # sp_kalite de bu modülü kullanıyor
    sp_kalite.kapi_denetle(c, s)


def musteriye_gonder(c, s: dict, takip, yazan: str) -> float:
    """OSTİM teslim aldığı malı müşteriye yolladı."""
    _yazilabilir(c, s)
    if s["yer"] != "ostimde":
        raise HTTPException(409, "Önce gönderimi teslim aldığını işaretle." if s["yer"] == "ostime"
                            else "Bu gönderim müşteriye zaten yollandı.")
    if s["sorunlu"] > EPS:
        raise HTTPException(409, "Önce sorunlu ürün için ne yapılacağına karar ver.")
    x = bekleyen(s)
    if not x:
        raise HTTPException(409, "Müşteriye gönderilecek ürün yok.")
    _kapi(c, s)
    no = takip_oku(takip, s["kalem_tur"])
    c.execute("update sevkiyat set yer='musteri', musteri_z=?, musteri_takip=? where id=?", (V.simdi(), no, s["id"]))
    metin = f"{V.sayi_tr(x)} {s['birim']} OSTİM'den müşteriye gönderildi."
    _kayit(c, s, "musteriye", metin, "ostim", yazan, x, metin + f" Kargo no: {no}." if no else "")
    return x


def teslim_al(c, s: dict, yazan_tur: str, yazan: str, adet: float | None = None, ek: str = "") -> float:
    """Gönderimin bekleyen kısmını teslim alınmış yapar; alınan miktarı döner."""
    _yazilabilir(c, s)
    b = bekleyen(s)
    if not b:
        raise HTTPException(409, "Bu gönderim zaten teslim alındı." if not s["sorunlu"]
                            else "Bu gönderimde açık bir sorun var; OSTİM karar verince kapanır.")
    if s["yer"] != "musteri":
        if yazan_tur == "musteri":
            raise HTTPException(409, "Bu gönderim henüz OSTİM'den size yollanmadı.")
        _kapi(c, s)
        c.execute("update sevkiyat set yer='musteri', ostim_z=coalesce(ostim_z,?), musteri_z=? where id=?",
                  (V.simdi(), V.simdi(), s["id"]))        # OSTİM "müşteri aldı" diyorsa ara adımlar geçilmiştir
    x = b if adet is None else min(adet, b)
    c.execute("update sevkiyat set alinan=alinan+?, teslim_z=? where id=?", (x, V.simdi(), s["id"]))
    _esitle(c, s["davet_id"], s["kalem_id"])
    _kayit(c, s, "teslim", f"{V.sayi_tr(x)} {s['birim']} teslim alındı.{ek}", yazan_tur, yazan, x,
           f"{V.sayi_tr(x)} {s['birim']} teslim alındı (müşteri onayladı).{ek}" if yazan_tur == "musteri" else "")
    return x


def sorun_bildir(c, s: dict, tur, adet, metin, yazan_tur: str, yazan: str) -> dict:
    """Bekleyen miktarın `adet` kadarı sorunlu, kalanı teslim alınmış olur. Teslim aldıktan sonra fark edilen sorun
    alınan miktardan düşer. Mal daha OSTİM'deyken yalnız OSTİM bildirir; kalanı OSTİM'de bekler.
    Müşteri teslimden sonra yalnız itiraz süresi içinde bildirebilir; tamamlanmış sipariş bunun için yeniden açılır."""
    _itiraz(c, s, yazan_tur)
    _yazilabilir(c, s)
    ostimde = s["yer"] != "musteri"
    if ostimde and yazan_tur == "musteri":
        raise HTTPException(409, "Bu gönderim henüz OSTİM'den size yollanmadı.")
    b, n = bekleyen(s), V.sayi_tr
    sonradan = not b and s["alinan"] > EPS
    b = s["alinan"] if sonradan else b
    if not b:
        raise HTTPException(409, "Bu gönderimde sorun bildirilecek ürün kalmadı.")
    if tur not in SORUN_TUR:
        raise HTTPException(400, "Sorunu seçin: eksik, hasarlı ya da yanlış.")
    x = I.sayi_oku(adet)
    if x is None or not EPS < x <= b + EPS:
        raise HTTPException(400, f"Sorunlu miktar 0'dan büyük, en çok {n(b)} {s['birim']} olmalı.")
    x = min(x, b)
    metin = I.metin(metin, 0 if tur == "eksik" else 3, 1000, "Sorunu kısaca yazın (3-1000 harf).", cok=True)
    if ostimde:
        if s["yer"] == "ostime":
            ostim_al(c, s, yazan)
    elif sonradan:
        c.execute("update sevkiyat set alinan=max(alinan-?,0) where id=?", (x, s["id"]))
        _esitle(c, s["davet_id"], s["kalem_id"])
    elif b - x > EPS:
        teslim_al(c, s, yazan_tur, yazan, b - x)
    tid = c.execute("insert into teslim_sorun(sevkiyat_id, tur, adet, metin, bildiren, olusturma, yer) values (?,?,?,?,?,?,?)",
                    (s["id"], tur, x, metin, "Müşteri" if yazan_tur == "musteri" else yazan, V.simdi(),
                     "ostim" if ostimde else "musteri")).lastrowid
    ozet = f"{n(x)} {s['birim']} için {'OSTİM kontrolünde sorun' if ostimde else 'teslimat sorunu'}: {SORUN_TUR[tur].lower()}."
    _kayit(c, s, "ostim_sorun" if ostimde else "teslim_sorun", ozet + " OSTİM karar verecek.", yazan_tur, yazan, x, ozet + (f" {metin}" if metin else ""))
    return {"id": tid, "adet": x, "tur": tur, "metin": metin}


def sorun_al(c, tid) -> tuple[dict, dict]:
    t = V.satir(c.execute("select * from teslim_sorun where id=?", (tid,)).fetchone())
    if not t:
        raise I.bulunamadi()
    return t, al(c, t["sevkiyat_id"])


def karar(c, tid, cozum, notu, iade: bool, yazan: str) -> tuple[dict, dict]:
    t, s = sorun_al(c, tid)
    _yazilabilir(c, s)
    if t["durum"] != "acik":
        raise HTTPException(409, "Bu sorun için karar zaten verildi.")
    if cozum not in COZUM:
        raise HTTPException(400, "Ne yapılacağını seç.")
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    x, n = t["adet"], V.sayi_tr
    ostimde = t["yer"] == "ostim"                         # ürün zaten OSTİM'de; iade firmaya gönderme adımından başlar
    iade = ("ostimde" if ostimde else "bekliyor") if iade and cozum != "kapat" and t["tur"] != "eksik" and s["kalem_tur"] not in V.DIJITAL else ""
    c.execute("update teslim_sorun set durum='cozuldu', cozum=?, cozum_not=?, cozen=?, cozum_z=?, iade=?, iade_ostim_z=? where id=?",
              (cozum, notu, yazan, V.simdi(), iade, V.simdi() if iade == "ostimde" else None, tid))
    ek, dustu = {}, ""
    if cozum == "kapat" and ostimde:
        pass                                             # miktar yeniden OSTİM'de bekler, müşteriye gönderilir
    elif cozum == "kapat":
        c.execute("update sevkiyat set alinan=alinan+?, teslim_z=? where id=?", (x, V.simdi(), s["id"]))
    else:
        c.execute("update sevkiyat set geri=geri+? where id=?", (x, s["id"]))
        if cozum == "yeniden_yap":
            biten = c.execute("select biten from uretim where davet_id=? and kalem_id=?", (s["davet_id"], s["kalem_id"])).fetchone()
            once = biten[0] if biten else 0
            ek = {"biten": max(once - x, 0), "hazir_z": None}
            dustu = f" Biten sayısı düştü: {n(once)} iken {n(ek['biten'])} oldu."
    _esitle(c, s["davet_id"], s["kalem_id"], **ek)
    m = f"{n(x)} {s['birim']}"
    metin = {"yeniden_gonder": f"OSTİM'in kararı: {m} yeniden gönderilecek.",
             "yeniden_yap": f"OSTİM'in kararı: {m} yeniden yapılıp gönderilecek.",
             "kapat": f"{m} için sorun kapandı; müşteriye gönderilecek." if ostimde
             else f"{m} için teslimat sorunu kapandı; teslim alındı sayıldı."}[cozum]
    _kayit(c, s, "ostim_cozum" if ostimde else "teslim_cozum", metin
           + (" Sorunlu ürün OSTİM'den firmaya geri gönderilecek." if iade == "ostimde" else
              " Sorunlu ürün önce OSTİM'e gelecek, sonra firmaya gönderilecek." if iade else "") + dustu + (f" Not: {notu}" if notu else ""),
           "ostim", yazan, x)
    return sorun_al(c, tid)


def iade_ilerlet(c, tid, islem: str, takip, yazan_tur: str, yazan: str) -> tuple[dict, dict]:
    """islem: iade_gonder (müşteri OSTİM'e yolladı) | iade_ostim (OSTİM teslim aldı) | iade_firma (OSTİM firmaya yolladı)
    | iade_al (firma teslim aldı). Sipariş tamamlanmış olsa da iade yürür."""
    t, s = sorun_al(c, tid)
    m, simdi = f"{V.sayi_tr(t['adet'])} {s['birim']}", V.simdi()
    no = I.metin(takip, 0, 80, "Kargo numarası en çok 80 harf olmalı.") if islem in ("iade_gonder", "iade_firma") else ""
    ek = ""
    if islem == "iade_gonder":
        if t["iade"] != "bekliyor":
            raise HTTPException(409, "Bu iade zaten gönderildi." if t["iade"] else "Bu ürün için iade istenmedi.")
        c.execute("update teslim_sorun set iade='yolda', iade_takip=?, iade_yol_z=?, iade_z=? where id=?", (no, simdi, simdi, tid))
        metin, ek = f"{m} iade müşteriden OSTİM'e doğru yola çıktı.", f" Kargo no: {no}." if no else ""
    elif islem == "iade_ostim":
        if t["iade"] not in ("bekliyor", "yolda"):
            raise HTTPException(409, "OSTİM'in teslim alacağı bir iade yok.")
        c.execute("update teslim_sorun set iade='ostimde', iade_ostim_z=?, iade_z=? where id=?", (simdi, simdi, tid))
        metin = f"{m} iadeyi OSTİM teslim aldı."
    elif islem == "iade_firma":
        if t["iade"] != "ostimde":
            raise HTTPException(409, "Önce iadenin OSTİM'e ulaştığını işaretle." if t["iade"] in ("bekliyor", "yolda")
                                else "Firmaya gönderilecek bir iade yok.")
        c.execute("update teslim_sorun set iade='firmaya', iade_f_takip=?, iade_firma_z=?, iade_z=? where id=?",
                  (no, simdi, simdi, tid))
        metin = f"{m} iadeyi OSTİM firmaya gönderdi." + (f" Kargo no: {no}." if no else "")
    elif islem == "iade_al":
        if t["iade"] != "firmaya":
            raise HTTPException(409, "Teslim alınacak bir iade yok.")
        c.execute("update teslim_sorun set iade='alindi', iade_z=? where id=?", (simdi, tid))
        metin = f"{m} iade firmaya geri geldi."
    else:
        raise HTTPException(400, "Geçersiz işlem.")
    _kayit(c, s, "iade", metin, yazan_tur, yazan, t["adet"], metin + ek if ek else "")
    return sorun_al(c, tid)


def takip_yaz(c, s: dict, takip, yazan_tur: str, yazan: str) -> None:
    _yazilabilir(c, s)
    takip = takip_oku(takip, s["kalem_tur"])
    if s["yer"] == "musteri" and s["musteri_z"]:         # OSTİM'in müşteriye yolladığı kargo
        if yazan_tur != "ostim":
            raise HTTPException(409, "Bu gönderim OSTİM'e ulaştı; numara artık değiştirilemez.")
        if takip == s["musteri_takip"]:
            raise HTTPException(400, "Yeni numarayı yaz.")
        c.execute("update sevkiyat set musteri_takip=? where id=?", (takip, s["id"]))
        _kayit(c, s, "takip", "", yazan_tur, yazan, None, f"Müşteriye giden kargo no düzeltildi: {takip}" if takip else "Müşteriye giden kargo no silindi.")
        return
    if takip == s["takip"]:
        raise HTTPException(400, "Yeni numarayı yaz." if s["kalem_tur"] not in V.DIJITAL else "Yeni bağlantıyı yaz.")
    c.execute("update sevkiyat set takip=? where id=?", (takip, s["id"]))
    _esitle(c, s["davet_id"], s["kalem_id"], takip=takip)
    ad = "Teslim bağlantısı" if s["kalem_tur"] in V.DIJITAL else "İrsaliye/kargo no"
    _kayit(c, s, "takip", f"{ad} düzeltildi: {takip}" if takip else f"{ad} silindi.", yazan_tur, yazan)


_GERI_AD = {"teslim": "teslim alındı", "musteriye": "müşteriye gönderildi", "ostimde": "OSTİM'e ulaştı", "sevk": "yola çıktı"}


def geri_al(c, s: dict, yazan: str) -> str:
    """Son işareti geri alır: teslim alındıysa yeniden yolda olur, OSTİM adımları birer birer
    geri döner, en sonda gönderim silinir. Döner: 'teslim' | 'musteriye' | 'ostimde' | 'sevk'."""
    _yazilabilir(c, s)
    if c.execute("select 1 from teslim_sorun where sevkiyat_id=?", (s["id"],)).fetchone():
        raise HTTPException(409, "Bu gönderim için sorun kaydı var; işaret geri alınamaz.")
    tur = ("teslim" if s["alinan"] > EPS else "musteriye" if s["yer"] == "musteri" and s["musteri_z"]
           else "ostimde" if s["yer"] == "ostimde" else "sevk")
    x = s["adet"]
    if tur == "musteriye":
        c.execute("update sevkiyat set yer='ostimde', musteri_z=null, musteri_takip='' where id=?", (s["id"],))
    elif tur == "ostimde":
        c.execute("update sevkiyat set yer='ostime', ostim_z=null, kalite_z=null, kalite_veren='', kalite_not='' where id=?", (s["id"],))
    elif tur == "teslim":
        x = s["alinan"]
        c.execute("update sevkiyat set alinan=0, teslim_z=null where id=?", (s["id"],))
    c.execute("update uretim_kayit set geri=1 where tur=? and (sevkiyat_id=? or (sevkiyat_id is null and davet_id=? and kalem_id=? "
              "and olusturma<=?))", (tur, s["id"], s["davet_id"], s["kalem_id"], (s["teslim_z"] or s["gonderim"]) + 1))
    _kayit(c, s, "geri", f"{V.sayi_tr(x)} {s['birim']} için {_GERI_AD[tur]} işareti geri alındı.",
           "ostim", yazan)
    if tur == "sevk":
        c.execute("update sevkiyat set iptal=1 where id=?", (s["id"],))
        c.execute("update uretim set takip=coalesce((select takip from sevkiyat where davet_id=? and kalem_id=? and iptal=0 "
                  "order by id desc limit 1),'') where davet_id=? and kalem_id=?", (s["davet_id"], s["kalem_id"]) * 2)
    _esitle(c, s["davet_id"], s["kalem_id"])
    return tur


def acik_gonderimler(c, did, kid) -> list[dict]:
    """Eskiden yeniye, bekleyen miktarı olan gönderimler."""
    return [s for s in map(dict, c.execute(_SQL + "and s.davet_id=? and s.kalem_id=? order by s.id", (did, kid))) if bekleyen(s)]


def son_gonderim(c, did, kid) -> dict | None:
    return V.satir(c.execute(_SQL + "and s.davet_id=? and s.kalem_id=? order by coalesce(s.teslim_z, s.gonderim) desc, s.id desc limit 1",
                             (did, kid)).fetchone())
