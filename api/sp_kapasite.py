"""Sipariş portalı: firma kapasitesi ve doluluk.

Firma aylık kapasitesini satır satır girer (alan, birim, aylık miktar) ve isterse "şu tarihe kadar doluyum" der.
Onaylı paylar günlere eşit yayılır, uyan satıra yazılır; ay doluluğu, en erken boş gün ve "bu iş sığar mı" cevabı
buradan çıkar. Yalnız uyarır, hiçbir şeyi engellemez. Teklif aşamasındaki işler sayılmaz, ayrı listelenir.
"""
import calendar
import re
from datetime import date, datetime, timedelta
from functools import lru_cache

from fastapi import HTTPException

import sp_ai
import sp_is as I
import sp_uretim as U
import sp_veri as V

UFUK = 400                    # gün; bu kadar ileriye bakılır
AY_SAYI = 6                   # ekranda gösterilen ay
DOLU, DOLUYOR = 0.995, 0.8
BOS_GUN = 0.2                 # günlük kapasitenin en az bu kadarı boşsa yeni iş başlayabilir
GEC_IS_GUN = 7                # tarihi geçmiş işin kalanı bu kadar güne yayılır
HAT_SINIR = 12
EPS = 1e-9
BIRIMLER = ("adet", "kg", "ton", "m", "m²", "lt", "takım", "set", "saat")
_BIRIM_ES = {"ad": "adet", "parca": "adet", "tane": "adet", "pcs": "adet", "kilo": "kg", "kilogram": "kg", "metre": "m",
             "mt": "m", "metrekare": "m2", "litre": "lt", "l": "lt", "sa": "saat", "takim": "takim"}
_GENEL_KOK = {"islem", "hizme", "ureti", "imala", "parca", "malze", "tekni", "genel", "diger"}


# ---------------- takvim ----------------
def takvim() -> dict:
    """Bu ayın ilk gününden başlayan gün dizisi: {ilk, bugun (dizideki yeri), n, aylar}."""
    b = V.bugun()
    ilk, aylar, i = b.replace(day=1), [], 0
    while i < UFUK:
        d = ilk + timedelta(days=i)
        n = calendar.monthrange(d.year, d.month)[1]
        aylar.append({"ay": f"{d:%Y-%m}", "ad": f"{V.AYLAR[d.month - 1]} {d.year}", "kisa": V.AYLAR[d.month - 1],
                      "tam": V.AYLAR_TAM[d.month - 1], "bas": i, "gun": n})
        i += n
    return {"ilk": ilk, "bugun": (b - ilk).days, "n": i, "aylar": aylar}


def _yer(T: dict, iso: str) -> int:
    return (date.fromisoformat(iso) - T["ilk"]).days


def _gun(T: dict, i: int | None) -> str | None:
    return (T["ilk"] + timedelta(days=i)).isoformat() if i is not None else None


def aylar_dis(T: dict) -> list[dict]:
    return [{"ay": a["ay"], "ad": a["ad"], "kisa": a["kisa"]} for a in T["aylar"][:AY_SAYI]]


# ---------------- iş hangi satıra yazılır ----------------
def _birim(b) -> str:
    k = V.katla(b)
    return _BIRIM_ES.get(k, k)


@lru_cache(maxsize=4096)
def _isaret(metin: str) -> tuple[frozenset, frozenset]:
    """Metnin yetenek etiketleri ve kelime kökleri (ilk 5 harf, genel kelimeler hariç)."""
    kokler = {w[:5] for w in V.katla(metin).split() if len(w) >= 3}
    return frozenset(sp_ai.kural_cikar(metin)["yetenekler"]), frozenset(kokler - _GENEL_KOK)


def hat_bul(hatlar: list[dict], birim: str, metin: str, elle: int | None = None) -> dict | None:
    """Kalemin yazılacağı satır. elle: firmanın seçtiği satır (0 = hiçbiri). Aynı birimde tek satır varsa odur;
    birden çoksa metni en çok uyan, hiçbiri uymuyorsa None (firma seçer)."""
    if elle is not None:
        return next((h for h in hatlar if h["id"] == elle), None)
    aday = [h for h in hatlar if _birim(h["birim"]) == _birim(birim)]
    if len(aday) < 2:
        return aday[0] if aday else None
    yet, kok = _isaret(metin)
    en_iyi, puan = None, 0
    for h in aday:
        y, k = _isaret(h["alan"])
        p = 3 * len(yet & y) + len(kok & k)
        if p > puan:
            en_iyi, puan = h, p
    return en_iyi


def _kalem_metni(k) -> str:
    return " ".join(str(k[a] or "") for a in ("ad", "malzeme", "aciklama"))


# ---------------- doluluk hesabı ----------------
def _parcalar(r: dict, T: dict) -> list[tuple[int, int, float]]:
    """Payın günlere yayılacak parçaları: biten kısım bugüne kadar, kalan kısım söz verilen güne kadar."""
    bugun = T["bugun"]
    if r["asama"] in ("hazir", "sevk", "teslim"):
        son = _yer(T, V.gun_iso(r["hazir_z"] or r["sevk_z"] or r["teslim_z"] or r["proje_gunc"]))
        return [(min(_yer(T, r["basla"]), son), son, r["atanan"])]
    out, basla = [], _yer(T, r["basla"])
    if r["biten"] > EPS:
        out.append((min(basla, bugun), bugun, r["biten"]))
    tarihler = [x for x in (r["soz"], V.iso_tarih(r["tahmini"])) if x]
    bas = max(basla, bugun)
    bit = _yer(T, max(tarihler)) if tarihler else bas + 29
    out.append((bas, bit if bit >= bas else bas + GEC_IS_GUN - 1, r["atanan"] - r["biten"]))
    return out


def _durum(oran: float) -> str:
    return "dolu" if oran >= DOLU else "doluyor" if oran >= DOLUYOR else "bos"


def _hat_hesapla(h: dict, parcalar: list, dolu_yer: int, T: dict) -> None:
    """Satıra ay doluluklarını, gün gün boş kapasiteyi ve en erken boş günü yazar. dolu_yer: "şu güne kadar doluyum"
    gününün yeri (yoksa -1). Günlük kapasiteyi aşan iş sonraki günlere, ay sonunda da sonraki ayın yüküne kayar;
    dolan ay bütünüyle kapalı sayılır."""
    n = T["n"]
    yuk = [0.0] * n
    for bas, bit, miktar in parcalar:
        gunluk = miktar / (bit - bas + 1)
        for i in range(max(0, bas), min(n, bit + 1)):
            yuk[i] += gunluk
    h["aylar"], h["bos"], tasan = [], [0.0] * n, 0.0
    for a in T["aylar"]:
        cap = h["aylik"] / a["gun"]
        gunler = range(a["bas"], a["bas"] + a["gun"])
        is_yuku = sum(yuk[i] for i in gunler)
        toplam = tasan + sum(max(yuk[i], cap) if i <= dolu_yer else yuk[i] for i in gunler)
        oran = toplam / h["aylik"]
        h["aylar"].append({"ay": a["ay"], "ad": a["ad"], "tam": a["tam"], "oran": oran, "is_oran": is_yuku / h["aylik"],
                           "yuk": toplam, "aylik": h["aylik"], "durum": _durum(oran)})
        for i in gunler:
            if i < T["bugun"]:
                continue
            t = (max(yuk[i], cap) if i <= dolu_yer else yuk[i]) + tasan
            kullanilan = min(t, cap)
            tasan = t - kullanilan
            h["bos"][i] = 0.0 if oran >= DOLU else cap - kullanilan
    h["esik"] = [BOS_GUN * h["aylik"] / a["gun"] for a in T["aylar"] for _ in range(a["gun"])]
    h["erken"] = next((i for i in range(T["bugun"], n) if h["bos"][i] >= h["esik"][i]), None)


def _sigdir(h: dict, miktar: float, T: dict) -> tuple[int | None, int | None]:
    """Miktarın boş günlere yerleşeceği (ilk, son) gün; ufukta bitmiyorsa son None."""
    ilk, toplam = h["erken"], 0.0
    if ilk is None:
        return None, None
    for i in range(ilk, T["n"]):
        if h["bos"][i] >= h["esik"][i]:
            toplam += h["bos"][i]
            if toplam >= miktar - EPS:
                return ilk, i
    return ilk, None


def yukle(c, anahtarlar=None) -> dict[str, dict]:
    """firma_anahtar -> {anahtar, hatlar, dolu, isler, T}; kapasite ya da doluluk bilgisi girmemiş firma yoktur."""
    T = takvim()
    tek = next(iter(anahtarlar)) if anahtarlar is not None and len(set(anahtarlar)) == 1 else None
    kume = None if anahtarlar is None else set(anahtarlar)
    ek, deg = (" where firma_anahtar=?", (tek,)) if tek else ("", ())
    out: dict[str, dict] = {}
    yeni = lambda a: {"anahtar": a, "hatlar": [], "dolu": None, "isler": [], "T": T}
    for r in c.execute("select * from kapasite" + ek + " order by firma_anahtar, sira, id", deg):
        if kume is None or r["firma_anahtar"] in kume:
            out.setdefault(r["firma_anahtar"], yeni(r["firma_anahtar"]))["hatlar"].append(dict(r))
    for r in c.execute("select * from musaitlik" + ek, deg):
        if (kume is None or r["firma_anahtar"] in kume) and r["dolu_bitis"] >= V.bugun_iso():
            out.setdefault(r["firma_anahtar"], yeni(r["firma_anahtar"]))["dolu"] = dict(r)
    if not out:
        return out
    ay_basi = datetime(T["ilk"].year, T["ilk"].month, 1, tzinfo=V.TZ).timestamp()
    kosul, deger = "(p.durum='uretimde' or p.guncelleme>=?)", [ay_basi]
    if len(out) == 1:
        kosul, deger = kosul + " and d.firma_anahtar=?", deger + [next(iter(out))]
    elle = {(r["davet_id"], r["kalem_id"]): r["kapasite_id"] for r in c.execute("select * from yuk_hat")}
    for r in U.satirlar(c, kosul, tuple(deger)):
        f = out.get(r["firma_anahtar"])
        if f:
            sec = elle.get((r["davet_id"], r["kalem_id"]))
            hat = hat_bul(f["hatlar"], r["birim"], f"{r['kalem_ad']} {r['malzeme']} {r['kalem_aciklama']}", sec)
            f["isler"].append({"pay": r, "hat_id": hat["id"] if hat else None, "elle": sec is not None})
    for f in out.values():
        dolu_yer = _yer(T, f["dolu"]["dolu_bitis"]) if f["dolu"] else -1
        for h in f["hatlar"]:
            _hat_hesapla(h, [x for i in f["isler"] if i["hat_id"] == h["id"] for x in _parcalar(i["pay"], T)], dolu_yer, T)
    return out


def firma(c, anahtar: str) -> dict | None:
    return yukle(c, [anahtar]).get(anahtar)


# ---------------- cümleler ----------------
def _yuzde(x: float) -> str:
    return V.sayi_tr(round(x * 100))


def _en_dolu(hatlar: list[dict]) -> dict | None:
    return max(hatlar, key=lambda h: h["aylar"][0]["oran"], default=None)


def _hat_dis(h: dict, T: dict) -> dict:
    yuvarla = lambda x: round(x) if x >= 100 or _birim(h["birim"]) in ("adet", "takim", "set") else round(x, 1)
    a0 = h["aylar"][0]
    return {"id": h["id"], "alan": h["alan"], "birim": h["birim"], "aylik": h["aylik"], "durum": a0["durum"],
            "oran": round(a0["oran"], 4), "erken": _gun(T, h["erken"]),
            "aylar": [{"ay": a["ay"], "ad": a["ad"], "oran": round(a["oran"], 4), "yuk": yuvarla(a["yuk"]), "aylik": a["aylik"],
                       "bos": yuvarla(max(a["aylik"] - a["yuk"], 0)), "durum": a["durum"]} for a in h["aylar"][:AY_SAYI]]}


def _dolu_sonrasi(f: dict) -> str:
    return V.gun_ekle(f["dolu"]["dolu_bitis"], 1)


def ozet(f: dict | None, panel: bool = False) -> dict | None:
    """Firmanın bu ayki durumu tek cümlede; hiç bilgi girilmemişse None."""
    if not f:
        return None
    h, T = _en_dolu(f["hatlar"]), f["T"]
    a = h["aylar"][0] if h else None
    if f["dolu"] and (not a or a["is_oran"] < DOLU):
        gun = V.tarih_tr(f["dolu"]["dolu_bitis"])
        erken = _gun(T, h["erken"]) if h else _dolu_sonrasi(f)
        return {"durum": "dolu", "erken": erken,
                "baslik": "Firma dolu olduğunu bildirdi" if panel else "Dolu olduğunuzu bildirdiniz",
                "metin": f"{gun} gününe kadar yeni iş almıyor." if panel else f"{gun} gününe kadar yeni iş almıyorsunuz."}
    if not a:
        return None
    erken = _gun(T, h["erken"])
    metin = f"{h['alan']} {a['tam']} ayında %{_yuzde(a['oran'])} dolu."
    if a["durum"] == "dolu":
        metin += f" Yeni iş için en erken {V.tarih_tr(erken)}." if erken else ""
    else:
        metin += f" Boş kalan {V.sayi_tr(_hat_dis(h, T)['aylar'][0]['bos'])} {h['birim']}."
    basliklar = {"dolu": ("Bu ay üretim kapasitenize geldiniz", "Firma bu ay kapasitesine geldi"),
                 "doluyor": ("Bu ay kapasiteniz dolmak üzere", "Firmanın bu ayki kapasitesi dolmak üzere"),
                 "bos": ("Bu ay yeni iş alabilirsiniz", "Firma bu ay yeni iş alabilir")}
    return {"durum": a["durum"], "baslik": basliklar[a["durum"]][panel], "metin": metin, "erken": erken}


def rozet(f: dict | None, kalemler=()) -> dict | None:
    """Panelde firma adının yanındaki küçük doluluk bilgisi. kalemler verilirse onların yazılacağı satıra bakılır."""
    if not f:
        return None
    T = f["T"]
    uyan = {h["id"]: h for k in kalemler if (h := hat_bul(f["hatlar"], k["birim"], _kalem_metni(k)))}
    h = _en_dolu(list(uyan.values()) or f["hatlar"])
    a = h["aylar"][0] if h else None
    if f["dolu"] and (not a or a["is_oran"] < DOLU):
        return {"durum": "dolu", "oran": round(a["oran"], 4) if a else 1, "ay": T["aylar"][0]["ad"], "hat": h["alan"] if h else "",
                "erken": _gun(T, h["erken"]) if h else _dolu_sonrasi(f),
                "metin": f"{V.tarih_tr(f['dolu']['dolu_bitis'])} gününe kadar dolu"}
    if not a:
        return None
    erken = _gun(T, h["erken"])
    metin = (f"{h['alan']}, " if len(f["hatlar"]) > 1 else "") + f"{a['ad']}: %{_yuzde(a['oran'])} dolu"
    if a["durum"] == "dolu" and erken:
        metin += f", en erken {V.tarih_tr(erken)}"
    return {"durum": a["durum"], "oran": round(a["oran"], 4), "ay": a["ad"], "hat": h["alan"], "erken": erken, "metin": metin}


def rozetler(c, anahtarlar, kalemler=()) -> dict[str, dict]:
    """firma_anahtar -> rozet (yalnız kapasite girmiş firmalar)."""
    ls = [a for a in dict.fromkeys(anahtarlar) if a]
    if not ls:
        return {}
    return {a: r for a, f in yukle(c, ls).items() if (r := rozet(f, kalemler))}


def uyum(f: dict | None, kalemler: list[dict], bitis: str | None) -> dict | None:
    """Bu iş firmanın kapasitesine sığıyor mu. kalemler: {id, ad, malzeme, aciklama, birim, miktar}.
    Aynı satıra düşen kalemler birlikte yerleştirilir. İlgili satır yoksa None."""
    if not f:
        return None
    T, gruplar = f["T"], {}
    for k in kalemler:
        h = hat_bul(f["hatlar"], k["birim"], _kalem_metni(k))
        if h:
            gruplar.setdefault(h["id"], (h, []))[1].append(k)
    if not gruplar and not f["dolu"]:
        return None
    bitis = V.iso_tarih(bitis)
    dis, ilkler, sonlar, sigmayan, biten_yok = [], [], [], False, False
    for h, ks in gruplar.values():
        ilk, son = _sigdir(h, sum(k["miktar"] for k in ks), T)
        sigar = son is not None and (not bitis or _gun(T, son) <= bitis)
        sigmayan, biten_yok = sigmayan or not sigar, biten_yok or son is None
        ilkler += [ilk] if ilk is not None else []
        sonlar += [son] if son is not None else []
        dis += [{"kalem_id": k["id"], "hat": h["alan"], "durum": h["aylar"][0]["durum"], "oran": round(h["aylar"][0]["oran"], 4),
                 "erken_basla": _gun(T, ilk), "erken_bit": _gun(T, son), "sigar": sigar} for k in ks]
    basla, bit = _gun(T, max(ilkler, default=None)), None if biten_yok else _gun(T, max(sonlar, default=None))
    h = _en_dolu([g[0] for g in gruplar.values()])
    a = h["aylar"][0] if h else None
    if f["dolu"] and (not a or a["is_oran"] < DOLU):
        basla = basla or _dolu_sonrasi(f)
        return {"durum": "dolu", "baslik": "Dolu olduğunuzu bildirdiniz", "erken_basla": basla, "erken_bit": bit, "kalemler": dis,
                "metin": f"{V.tarih_tr(f['dolu']['dolu_bitis'])} gününe kadar yeni iş almıyorsunuz."
                         + (f" Bu işi en erken {V.tarih_tr(bit)} bitirebilirsiniz." if bit else "")}
    oran = f"{h['alan']} {a['tam']} ayında %{_yuzde(a['oran'])} dolu."
    sonra = ("Daha az adet ya da ileri bir tarih yazabilirsiniz." if sigmayan else "")
    if a["durum"] == "dolu":
        aralik = f" Bu işi en erken {V.tarih_tr(basla)} ile {V.tarih_tr(bit)} arasında yapabilirsiniz." if basla and bit else ""
        istenen = (f" İstenen bitiş {V.tarih_tr(bitis)}." if sigmayan else " İstenen bitiş tarihine yetişiyor.") if bitis else ""
        return {"durum": "dolu", "baslik": "Bu ay üretim kapasitenize geldiniz", "erken_basla": basla, "erken_bit": bit,
                "kalemler": dis, "metin": oran + aralik + istenen}
    if sigmayan:
        metin = (f"İstenen bitiş {V.tarih_tr(bitis)}. " if bitis else "") + (
            f"Hepsini en erken {V.tarih_tr(bit)} bitirebilirsiniz. " if bit else "Hepsi önünüzdeki bir yıla sığmıyor. ") + sonra
        return {"durum": "doluyor", "baslik": "Bu işin tamamı kapasitenize sığmıyor", "metin": metin, "erken_basla": basla,
                "erken_bit": bit, "kalemler": dis}
    yetisir = " Bu iş istenen bitiş tarihine sığıyor." if bitis else ""
    return {"durum": a["durum"], "baslik": "Bu ay kapasiteniz dolmak üzere" if a["durum"] == "doluyor"
            else "Kapasiteniz bu işe uygun", "metin": oran + yetisir, "erken_basla": basla, "erken_bit": bit, "kalemler": dis}


# ---------------- görünümler ----------------
def _is_dis(x: dict) -> dict:
    r = x["pay"]
    return {"davet_id": r["davet_id"], "kalem_id": r["kalem_id"], "kod": r["kod"], "baslik": r["baslik"], "kalem_ad": r["kalem_ad"],
            "atanan": r["atanan"], "birim": r["birim"], "basla": r["basla"], "teslim": r["soz"], "oran": round(r["oran"], 4),
            "durum": r["durum"], "hat_id": x["hat_id"], "elle": x["elle"]}


def _bekleyen(c, f: dict) -> list[dict]:
    """Teklif aşamasındaki işler: firma "Varım" ya da "Şu tarihten sonra" demiş, karar çıkmamış. Doluluğa sayılmaz."""
    elle = {(r["davet_id"], r["kalem_id"]): r["kapasite_id"] for r in c.execute(
        "select y.* from yuk_hat y join davet d on d.id=y.davet_id where d.firma_anahtar=?", (f["anahtar"],))}
    out = []
    for r in c.execute(
            "select dk.*, p.kod, p.baslik, k.ad, k.birim, k.malzeme, k.aciklama, s.baslar from davet_kalem dk "
            "join davet d on d.id=dk.davet_id join proje p on p.id=d.proje_id join kalem k on k.id=dk.kalem_id "
            "left join davet_sonra s on s.davet_id=d.id where d.firma_anahtar=? and ((d.durum in ('kabul','sonra') and "
            "p.durum in ('incelemede','firmalara_soruldu') and dk.adet>0) or (d.durum='kabul' and p.durum='teklif_musteride' "
            "and dk.atanan>0)) order by dk.teslim, p.id, k.sira", (f["anahtar"],)):
        sec = elle.get((r["davet_id"], r["kalem_id"]))
        hat = hat_bul(f["hatlar"], r["birim"], _kalem_metni(r), sec)
        out.append({"davet_id": r["davet_id"], "kalem_id": r["kalem_id"], "kod": r["kod"], "baslik": r["baslik"],
                    "kalem_ad": r["ad"], "atanan": r["atanan"] or r["adet"], "birim": r["birim"], "basla": r["baslar"],
                    "teslim": r["teslim"], "oran": 0, "durum": "bekliyor", "hat_id": hat["id"] if hat else None,
                    "elle": sec is not None})
    return out


def firma_dis(c, anahtar: str, ad: str, hesap_var: bool, panel: bool, f: dict | None = None, tam: bool = True) -> dict:
    """FirmaK. tam: işler, bekleyen işler ve giriş seçenekleri de gelsin (tek firma ekranı)."""
    f = f or firma(c, anahtar) or {"anahtar": anahtar, "hatlar": [], "dolu": None, "isler": [], "T": takvim()}
    kayitlar = f["hatlar"] + ([f["dolu"]] if f["dolu"] else [])
    son = max(kayitlar, key=lambda x: x["guncelleme"], default=None)
    out = {"firma_anahtar": anahtar, "firma_ad": ad, "hesap_var": hesap_var,
           "dolu_bitis": f["dolu"]["dolu_bitis"] if f["dolu"] else None, "dolu_not": f["dolu"]["notu"] if f["dolu"] else "",
           "guncelleme": son["guncelleme"] if son else None, "giren": son["giren"] if son else "",
           "aylar": aylar_dis(f["T"]), "hatlar": [_hat_dis(h, f["T"]) for h in f["hatlar"]], "ozet": ozet(f, panel)}
    if tam:
        isler = [x for x in f["isler"] if x["pay"]["proje_durum"] == "uretimde"]
        isler.sort(key=lambda x: (x["pay"]["asama"] in ("sevk", "teslim"), x["pay"]["soz"] or "9999"))
        out.update(isler=[_is_dis(x) for x in isler], bekleyen=_bekleyen(c, f), alanlar=_alanlar(anahtar),
                   birimler=list(BIRIMLER))
    return out


def _alanlar(anahtar: str) -> list[str]:
    """Alan adı önerileri: önce firmanın bilinen yetenekleri, sonra bütün yetenek listesi."""
    kendi = (V.M._index().get(anahtar) or {}).get("yetenekler") or ()
    return list(dict.fromkeys([*kendi, *V.M._firma.YETENEK]))


def pano(c) -> dict:
    """Panel #kapasite: kapasite giren firmalar (en dolu önce) ve girmesi beklenenler."""
    F, hesaplar, T = V.M._index(), I.aktif_hesaplar(c), takvim()
    adlar = {r[0]: r[1] for r in c.execute("select firma_anahtar, firma_ad from davet union "
                                           "select firma_anahtar, firma_ad from firma_hesap")}
    ad = lambda a: (F.get(a) or {}).get("ad") or adlar.get(a) or a
    yuklu = yukle(c)
    ls = [firma_dis(c, a, ad(a), a in hesaplar, True, f, tam=False) for a, f in yuklu.items()]
    sira = {"dolu": 0, "doluyor": 1, "bos": 2}
    ls.sort(key=lambda x: (sira[x["ozet"]["durum"]], -max((h["oran"] for h in x["hatlar"]), default=1), V.M._tr_sira(x["firma_ad"])))
    uretimde = {r[0] for r in c.execute(
        "select distinct d.firma_anahtar from davet d join davet_kalem dk on dk.davet_id=d.id join proje p on p.id=d.proje_id "
        "where d.durum='kabul' and dk.atanan>0 and p.durum='uretimde'")}
    eksik = sorted(((hesaplar | uretimde) - {a for a, f in yuklu.items() if f["hatlar"]}),
                   key=lambda a: (a not in uretimde, V.M._tr_sira(ad(a))))
    say = {d: sum(x["ozet"]["durum"] == d for x in ls) for d in sira}
    return {"aylar": aylar_dis(T), "firmalar": ls,
            "girmeyenler": [{"firma_anahtar": a, "firma_ad": ad(a), "hesap_var": a in hesaplar} for a in eksik],
            "ozet": {"firma": len(ls), **say}}


# ---------------- yazma ----------------
def kaydet(c, anahtar: str, hatlar, dolu_bitis, dolu_not, giren: str) -> None:
    """Satırları (gönderildiyse) ve "şu tarihe kadar doluyum" bilgisini yazar; listede olmayan satır silinir."""
    if str(hatlar or "").strip():
        _hatlari_yaz(c, anahtar, hatlar, giren)
    _dolu_yaz(c, anahtar, dolu_bitis, dolu_not, giren)


def _hatlari_yaz(c, anahtar: str, hatlar, giren: str) -> None:
    simdi, gorulen, yeni = V.simdi(), set(), []
    eski = {r["id"]: r for r in c.execute("select * from kapasite where firma_anahtar=?", (anahtar,))}
    for i, x in enumerate(I.json_liste(hatlar, "Kapasite satırları okunamadı.")):
        if not isinstance(x, dict):
            raise HTTPException(400, "Kapasite satırları okunamadı.")
        alan = I.metin(x.get("alan"), 2, 60, f"{i + 1}. satıra ne ürettiğini yaz (2-60 harf).")
        birim = I.metin(x.get("birim"), 1, 20, f"{i + 1}. satıra birim yaz.")
        aylik = I.sayi_oku(x.get("aylik"))
        if aylik is None or not 0 < aylik <= 1e9:
            raise HTTPException(400, f"“{alan}” için aylık kapasiteyi yaz.")
        anahtar2 = (V.katla(alan), _birim(birim))
        if anahtar2 in gorulen:
            raise HTTPException(400, f"“{alan}” aynı birimle iki kez yazılmış.")
        gorulen.add(anahtar2)
        yeni.append((I.tam_sayi(x.get("id")), alan, birim, aylik))
    if len(yeni) > HAT_SINIR:
        raise HTTPException(400, f"En çok {HAT_SINIR} satır girilebilir.")
    kalan = set()
    for sira, (hid, alan, birim, aylik) in enumerate(yeni):
        r = eski.get(hid)
        if r and hid not in kalan:
            kalan.add(hid)
            if (r["alan"], r["birim"], r["aylik"]) != (alan, birim, aylik):
                c.execute("update kapasite set alan=?, birim=?, aylik=?, sira=?, giren=?, guncelleme=? where id=?",
                          (alan, birim, aylik, sira, giren, simdi, hid))
            else:
                c.execute("update kapasite set sira=? where id=?", (sira, hid))
        else:
            c.execute("insert into kapasite(firma_anahtar, alan, birim, aylik, sira, giren, guncelleme) values (?,?,?,?,?,?,?)",
                      (anahtar, alan, birim, aylik, sira, giren, simdi))
    for hid in set(eski) - kalan:
        c.execute("delete from yuk_hat where kapasite_id=?", (hid,))
        c.execute("delete from kapasite where id=?", (hid,))


def _dolu_yaz(c, anahtar: str, dolu_bitis, dolu_not, giren: str) -> None:
    if not str(dolu_bitis or "").strip():
        c.execute("delete from musaitlik where firma_anahtar=?", (anahtar,))
        return
    t = V.iso_tarih(dolu_bitis)
    if not t or not V.bugun_iso() <= t <= V.gun_ekle(gun=UFUK - 31):
        raise HTTPException(400, "“Şu tarihe kadar doluyum” için bugünden sonra, en çok bir yıl ilerisi bir tarih seç.")
    notu = I.metin(dolu_not, 0, 200, "Not en çok 200 harf olmalı.")
    r = c.execute("select * from musaitlik where firma_anahtar=?", (anahtar,)).fetchone()
    if not r or (r["dolu_bitis"], r["notu"]) != (t, notu):
        c.execute("insert into musaitlik(firma_anahtar, dolu_bitis, notu, giren, guncelleme) values (?,?,?,?,?) "
                  "on conflict(firma_anahtar) do update set dolu_bitis=excluded.dolu_bitis, notu=excluded.notu, "
                  "giren=excluded.giren, guncelleme=excluded.guncelleme", (anahtar, t, notu, giren, V.simdi()))


def bagla(c, did, kid, kapasite_id, anahtar: str | None = None) -> str:
    """İşin yazılacağı kapasite satırını seçer (0 = hiçbiri). anahtar: portalda firmanın kendisi. Döner: firma_anahtar."""
    r = c.execute("select d.firma_anahtar, k.birim from davet d join kalem k on k.proje_id=d.proje_id where d.id=? and k.id=?",
                  (did, kid)).fetchone()
    if not r or (anahtar and r["firma_anahtar"] != anahtar):
        raise I.bulunamadi()
    hid = I.tam_sayi(kapasite_id)
    if hid is None:
        raise HTTPException(400, "Kapasite satırını seç.")
    if hid:
        h = c.execute("select * from kapasite where id=? and firma_anahtar=?", (hid, r["firma_anahtar"])).fetchone()
        if not h:
            raise HTTPException(400, "Kapasite satırı bulunamadı. Sayfayı yenileyip tekrar dene.")
        if _birim(h["birim"]) != _birim(r["birim"]):
            raise HTTPException(400, f"Birimler farklı: iş {r['birim']}, satır {h['birim']}. "
                                     f"{r['birim']} birimiyle yeni bir satır ekle.")
    c.execute("insert into yuk_hat(davet_id, kalem_id, kapasite_id) values (?,?,?) on conflict(davet_id, kalem_id) "
              "do update set kapasite_id=excluded.kapasite_id", (did, kid, hid))
    return r["firma_anahtar"]


def firma_adi(c, anahtar: str) -> str:
    """Firmanın adı; dizinde ve kayıtlarda yoksa 404."""
    f = V.M._index().get(anahtar)
    if f:
        return f.get("ad") or anahtar
    r = c.execute("select firma_ad from firma_hesap where firma_anahtar=? union select firma_ad from davet where firma_anahtar=? "
                  "limit 1", (anahtar, anahtar)).fetchone()
    if not r:
        raise I.bulunamadi()
    return re.sub(r"\s+", " ", r[0])
