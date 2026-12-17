"""Sipariş portalı: kargo hareketleri dökümü (yalnız okur).

Ne zaman, kaç adet, kimden kime gitti ve biten sayı neden değişti. Kayıtlardan her okumada yeniden çıkarılır, ayrıca saklanmaz.
Müşteri firma adını ve biten sayıyı görmez; OSTİM'in kontrolde ayırdığı ürünü tür ve miktar olarak görür. Firma yalnız kendi payını görür. Dijital işte kargo yoktur.
"""
import sp_veri as V

EPS = 1e-9
_TUR = {"eksik": "eksik", "hasarli": "hasarlı", "yanlis": "yanlış ya da kusurlu"}


def _satirlar(kim: str, kayit: list, sevk: dict, sorun: list, sinir: dict) -> tuple[list[dict], dict]:
    """Döner: (satırlar, borç). Borç: sorunlu ürün yüzünden yeniden üretilecek ve yerine gönderilecek miktar; üretim ve
    gönderim önce borcu kapatır. sinir: iş başına en çok (üretilecek, gönderilecek) miktar."""
    m, f = kim == "musteri", kim == "firma"
    sec = lambda musteri, firma, panel: musteri if m else firma if f else panel
    o, bitenler, uret, yolla, elle = [], {}, {}, {}, {}

    def ekle(z, sira, metin, adet, ton="", pay=None, biten=None, duser=0.0, giden=0.0, red=0.0):
        if z:
            o.append({"zaman": z, "sira": sira, "metin": metin, "adet": adet, "ton": ton,
                      "pay": pay, "biten": biten, "duser": duser, "giden": giden, "red": red})

    for y in kayit:
        tur, a, pay, s = y["tur"], y["adet"] or 0, y["davet_id"], sevk.get(y["sevkiyat_id"])
        if tur in ("ilerleme", "hazir"):
            ekle(y["olusturma"], 0, "", a, pay=pay, biten=a)
            continue
        dogrudan = not s or (s["yer"] == "musteri" and not s["musteri_z"])      # OSTİM'e uğramayan eski gönderim
        if a <= EPS:
            continue
        if tur == "sevk":
            metin = sec("Size gönderildi", "Siz müşteriye gönderdiniz", "Firma müşteriye gönderdi") if dogrudan else \
                sec("OSTİM'e gönderildi", "OSTİM'e gönderdiniz", "Firma OSTİM'e gönderdi")
            ekle(y["olusturma"], 1, metin, a, pay=pay, giden=a)
        elif tur == "ostimde":
            ekle(y["olusturma"], 2, "OSTİM teslim aldı", a)
        elif tur == "musteriye":
            ekle(y["olusturma"], 5, sec("OSTİM size gönderdi", "OSTİM müşteriye gönderdi", "OSTİM müşteriye gönderdi"), a)
        elif tur == "teslim":
            ekle(y["olusturma"], 6, sec("Teslim aldınız", "Müşteri teslim aldı", "Müşteri teslim aldı"), a, "iyi")
    for t in sorun:
        bizde, a, ne = t["yer"] == "ostim", t["adet"], _TUR.get(t["tur"], t["tur"])
        ekle(t["olusturma"], 7, f"OSTİM kontrolünde {ne} çıktı" if bizde else
             sec(f"Sorun bildirdiniz: {ne} geldi", f"Müşteri sorun bildirdi: {ne} geldi", f"Müşteri sorun bildirdi: {ne} geldi"), a, "sorun")
        if t["cozum_z"]:
            yap = t["cozum"] == "yeniden_yap"
            metin = {"yeniden_gonder": sec("OSTİM karar verdi: yenisi gönderilecek", "OSTİM karar verdi: yeniden göndereceksiniz",
                                           "Karar: firma yeniden gönderecek"),
                     "yeniden_yap": sec("OSTİM karar verdi: yeniden üretilip gönderilecek", "OSTİM karar verdi: yeniden üreteceksiniz",
                                        "Karar: firma yeniden üretecek"),
                     "kapat": sec("Sorun kapandı, size gönderilecek", *["Sorun kapandı, müşteriye gönderilecek"] * 2) if bizde else "Sorun kapandı, teslim alındı sayıldı"}.get(t["cozum"], "")
            if t.get("cozum_not") and not m:
                metin += f". Neden: {t['cozum_not'][:200]}"
            ekle(t["cozum_z"], 8, metin, a, "iyi" if t["cozum"] == "kapat" else "", pay=t["davet_id"],
                 duser=a if yap else 0.0, red=a if t["cozum"] != "kapat" else 0.0)
        if not t["iade"]:
            continue
        if not bizde:
            ekle(t["iade_yol_z"], 9, sec("OSTİM'e geri gönderdiniz", "Müşteri OSTİM'e geri gönderdi", "Müşteri OSTİM'e geri gönderdi"), a, "geri")
            ekle(t["iade_ostim_z"], 10, "OSTİM geri gelen ürünü teslim aldı", a, "geri")
        if bizde or not m:
            ekle(t["iade_firma_z"], 11, sec("OSTİM üreticiye geri gönderdi", "OSTİM size geri gönderdi", "OSTİM firmaya geri gönderdi"), a, "geri")
            if t["iade"] == "alindi" and not m:
                ekle(t["iade_z"], 12, sec("", "Geri gelen ürünü teslim aldınız", "Firma geri gelen ürünü teslim aldı"), a, "geri")
    o.sort(key=lambda x: (x["zaman"], x["sira"]))
    out = []
    for x in o:
        once = bitenler.get(x["pay"], 0.0)
        sonra = x["biten"] if x["biten"] is not None else max(once - x["duser"], 0.0)
        if x["pay"] is not None:
            bitenler[x["pay"]] = sonra
        fark, p, yerine = sonra - once if x["pay"] is not None else 0.0, x["pay"], 0.0
        if x["red"]:
            yolla[p] = yolla.get(p, 0.0) + x["red"]
            uret[p] = uret.get(p, 0.0) + x["duser"]
        elif x["giden"]:
            yerine = min(yolla.get(p, 0.0), x["giden"])
            yolla[p] = yolla.get(p, 0.0) - yerine
        elif fark < 0:                                   # elle düşürülen sayı yeniden yazılınca borç kapanmış sayılmaz
            elle[p] = elle.get(p, 0.0) - fark
        elif fark > 0:
            d = min(elle.get(p, 0.0), fark)
            elle[p] = elle.get(p, 0.0) - d
            uret[p] = max(uret.get(p, 0.0) - (fark - d), 0.0)
        if m and x["biten"] is not None:
            continue
        if x["biten"] is not None:
            if abs(fark) <= EPS:
                continue
            x["metin"] = sec("", "Ürettiniz", "Firma üretti") if fark > 0 else "Biten sayısı elle düşürüldü"
            x["adet"] = abs(fark)
        y = {"zaman": x["zaman"], "metin": x["metin"], "adet": x["adet"], "ton": "sorun" if fark < -EPS and not m else x["ton"]}
        if yerine > EPS:
            y["yerine"] = round(yerine, 4)
        if not m:
            y["biten"] = sum(bitenler.values())
            if fark < -EPS:
                y["dustu"] = [once, sonra]
        out.append(y)
    topla = lambda l, i: round(sum(max(min(n, sinir[p][i]), 0) for p, n in l.items() if p in sinir), 4)
    return out, {"uret": topla(uret, 0), "gonder": topla(yolla, 1)}


def _ozet(kim: str, sevk: list, sorun: list, atanan: float, acik_is: bool, borc: float) -> list[list]:
    """[ad, miktar]; sıfır olanlar yazılmaz. Firma ve panelde parçaların toplamı gönderilene eşittir."""
    t = lambda kosul: sum(x["adet"] for x in sorun if kosul(x))
    alinan = sum(s["alinan"] for s in sevk)
    bekler = lambda *yer: sum(max(s["adet"] - s["alinan"] - s["geri"] - t(lambda x: x["sevkiyat_id"] == s["id"] and x["durum"] == "acik"), 0)
                              for s in sevk if s["yer"] in yer)
    if kim == "musteri":
        bende = lambda x: x["yer"] != "ostim" and x["cozum"] != "kapat"
        gelen = alinan + t(lambda x: bende(x) and x["tur"] != "eksik")
        geri = t(lambda x: bende(x) and x["iade"] not in ("", "bekliyor"))
        yolda = bekler("musteri")
        l = [["Size gelen", gelen], ["Geri gönderdiğiniz", geri], ["Elinizde", gelen - geri], ["Size doğru yolda", yolda],
             ["Sorunlu ürünün yerine gelecek", borc], ["Daha gönderilecek", max(atanan - alinan - yolda - borc, 0) if acik_is else 0]]
    else:
        f, red = kim == "firma", lambda x: x["durum"] != "acik" and x["cozum"] != "kapat"
        l = [["Gönderdiğiniz" if f else "Gönderdi", sum(s["adet"] for s in sevk)], ["Müşteri teslim aldı", alinan],
             ["Size geri gelen" if f else "Firmaya geri döndü", t(lambda x: red(x) and x["iade"] == "alindi")],
             ["Size geri gelecek" if f else "Firmaya dönecek", t(lambda x: red(x) and x["iade"] not in ("", "alindi"))],
             ["Kabul edilmeyen", t(lambda x: red(x) and not x["iade"])], ["Karar bekleyen", t(lambda x: x["durum"] == "acik")],
             ["OSTİM'e yolda", bekler("ostime")], ["OSTİM'de", bekler("ostimde")], ["Müşteriye yolda", bekler("musteri")]]
    return [[ad, round(n, 4)] for ad, n in l if n > EPS]


def dokum(c, pid, kim: str, did=None) -> list[dict]:
    """kim: panel | firma | musteri. Gönderimi olan her iş için özet ve eskiden yeniye hareketler."""
    kosul, deg = ("and d.id=? ", (did,)) if did is not None else ("", ())
    paylar = [dict(r) for r in c.execute(
        "select d.id davet_id, d.firma_ad, k.id kalem_id, k.ad kalem_ad, k.birim, k.tur, dk.atanan, p.durum, "
        "coalesce(u.biten,0) biten, coalesce(u.sevk_adet,0) sevk_adet from davet_kalem dk "
        "left join uretim u on u.davet_id=dk.davet_id and u.kalem_id=dk.kalem_id "
        "join davet d on d.id=dk.davet_id join kalem k on k.id=dk.kalem_id join proje p on p.id=d.proje_id where d.proje_id=? "
        + kosul + "order by k.sira, k.id, d.id", (pid, *deg))]
    sevk = [dict(r) for r in c.execute("select * from sevkiyat where proje_id=? and iptal=0 order by id", (pid,))]
    if not sevk:
        return []
    sorun = [dict(r) for r in c.execute("select t.*, s.davet_id, s.kalem_id from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id "
                                        "where s.proje_id=? and s.iptal=0 order by t.id", (pid,))]
    kayit = [dict(r) for r in c.execute("select davet_id, kalem_id, tur, adet, olusturma, sevkiyat_id from uretim_kayit where proje_id=? and geri=0 "
                                        "and tur in ('ilerleme','hazir','sevk','ostimde','musteriye','teslim') order by id", (pid,))]
    gruplar: dict = {}
    for p in paylar:
        if p["tur"] not in V.DIJITAL:
            gruplar.setdefault(p["kalem_id"] if kim == "musteri" else (p["davet_id"], p["kalem_id"]), []).append(p)
    out = []
    for ps in gruplar.values():
        kimler = {(p["davet_id"], p["kalem_id"]) for p in ps}
        benim = lambda l: [x for x in l if (x["davet_id"], x["kalem_id"]) in kimler]
        sv = benim(sevk)
        if not sv:
            continue
        sr, p = benim(sorun), ps[0]
        acik_is = p["durum"] == "uretimde"
        satirlar, borc = _satirlar(kim, benim(kayit), {s["id"]: s for s in sv}, sr,
                                   {q["davet_id"]: (q["atanan"] - q["biten"], q["atanan"] - q["sevk_adet"]) for q in ps})
        if not acik_is:
            borc = {"uret": 0, "gonder": 0}
        x = {"kalem_id": p["kalem_id"], "kalem_ad": p["kalem_ad"], "birim": p["birim"],
             "ozet": _ozet(kim, sv, sr, sum(q["atanan"] for q in ps), acik_is, borc["gonder"]),
             "satirlar": satirlar}
        if kim != "musteri":
            x["borc"] = borc
        if kim == "panel":
            x.update(davet_id=p["davet_id"], firma_ad=p["firma_ad"])
        if x["satirlar"]:
            out.append(x)
    return out
