"""Sipariş portalı: üretim takibi.

Pay = davet_kalem.atanan > 0 olan satır. Aşama saklanmaz, miktarlardan çıkar (biten, sevk_adet, teslim_adet); böylece
pay büyüyünce ya da küçülünce (devir) aşama kendiliğinden doğru kalır. Durum (yolunda, riskli, gecikti…) okunurken
hesaplanır. Fonksiyonlar çağıranın bağlantısıyla çalışır; bildirimler commit'ten sonra uçlardan gönderilir.
"""
import io
import math
import uuid
import warnings
from datetime import date

from fastapi import HTTPException

import sp_is as I
import sp_kargo as KR
import sp_sevkiyat as SV
import sp_veri as V

EPS = 1e-9
SAPMA = 0.15                  # planın bu kadar gerisindeki pay riskli
GEC_BASLAMA = 0.20            # sürenin bu kadarı geçip başlanmadıysa riskli
SESSIZ_GUN = 5                # bu kadar gündür haber yoksa riskli
FOTO_SINIR = 30               # pay başına fotoğraf
FOTO_KENAR, FOTO_KUCUK = 1600, 480
FOTO_PIKSEL = 60_000_000      # JPEG dışındaki resimde açılacak en çok piksel (bellek için)
BITEN_GUN = 60                # panoda tamamlanan projelerin kalma süresi
KOTU = {"yetismiyor": 0, "gecikti": 1, "riskli": 2, "yolunda": 3, "sevk": 4, "teslim": 5}
KIRMIZI = ("yetismiyor", "gecikti")
FIRMA_ISLEM = ("basladi", "ilerleme", "hazir", "sevk", "tarih", "not", "sorun_kapat")
PANEL_ISLEM = FIRMA_ISLEM + ("teslim", "geri_al", "tarih_kabul")

_SQL = """
select dk.davet_id, dk.kalem_id, dk.atanan, dk.teslim, dk.birim_fiyat, d.proje_id, d.firma_anahtar, d.firma_ad,
  k.ad kalem_ad, k.tur kalem_tur, k.birim, k.malzeme, k.aciklama kalem_aciklama,
  p.kod, p.baslik, p.durum proje_durum, p.karar_tarih, p.bitis, p.para_birimi, p.guncelleme proje_gunc,
  coalesce(u.biten,0) biten, coalesce(u.sevk_adet,0) sevk_adet, coalesce(u.teslim_adet,0) teslim_adet,
  u.basladi_z, u.hazir_z, u.sevk_z, u.teslim_z, u.tahmini, coalesce(u.takip,'') takip,
  coalesce(u.sorun_adet,0) sorun_adet, coalesce(u.sorun,'') sorun, u.sorun_z, u.guncelleme, s.baslar,
  (select coalesce(sum(v.adet),0) from devir v where v.hedef_davet_id=dk.davet_id and v.kalem_id=dk.kalem_id) devir_adet,
  (select min(v.olusturma) from devir v where v.hedef_davet_id=dk.davet_id and v.kalem_id=dk.kalem_id) devir_z,
  (select coalesce(sum(t.adet),0) from teslim_sorun t join sevkiyat s2 on s2.id=t.sevkiyat_id where s2.davet_id=dk.davet_id
    and s2.kalem_id=dk.kalem_id and s2.iptal=0 and t.durum='acik') teslim_sorun,
  (select coalesce(sum(s3.adet-s3.geri),0) from sevkiyat s3 where s3.davet_id=dk.davet_id and s3.kalem_id=dk.kalem_id
    and s3.iptal=0 and s3.yer='musteri') musteri_adet,
  (select max(coalesce(s3.musteri_z,s3.gonderim)) from sevkiyat s3 where s3.davet_id=dk.davet_id and s3.kalem_id=dk.kalem_id
    and s3.iptal=0 and s3.yer='musteri') musteri_z,
  (select count(*) from uretim_foto f where f.davet_id=dk.davet_id and f.kalem_id=dk.kalem_id) foto_say
from davet_kalem dk join davet d on d.id=dk.davet_id join kalem k on k.id=dk.kalem_id join proje p on p.id=d.proje_id
left join uretim u on u.davet_id=dk.davet_id and u.kalem_id=dk.kalem_id
left join davet_sonra s on s.davet_id=d.id
where d.durum='kabul' and dk.atanan>0 and p.durum in ({durum}){ek}
order by d.proje_id, d.id, k.sira, k.id"""


# ---------------- hesap ----------------
def gun_say(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _yuzde(x: float) -> int:
    return round(x * 100)


def satirlar(c, ek: str = "", degerler: tuple = (), durumlar: tuple = ("uretimde", "tamamlandi")) -> list[dict]:
    """Payları plan, aşama ve durumlarıyla okur. `ek` sabit SQL parçasıdır (kullanıcı metni konmaz)."""
    sql = _SQL.format(durum=",".join("?" * len(durumlar)), ek=f" and {ek}" if ek else "")
    bugun = V.bugun_iso()
    return [_hesapla(dict(r), bugun) for r in c.execute(sql, (*durumlar, *degerler)).fetchall()]


def _asama(r: dict) -> str:
    a = r["atanan"] - EPS
    if r["teslim_adet"] >= a:
        return "teslim"
    if r["sevk_adet"] >= a:
        return "sevk"
    if r["biten"] >= a:
        return "hazir"
    return "uretimde" if r["biten"] > EPS or r["basladi_z"] else "bekliyor"


def _hesapla(r: dict, bugun: str) -> dict:
    atanan = r["atanan"]
    r["teslim_adet_ham"] = r["teslim_adet"]
    if r["proje_durum"] == "tamamlandi":          # kapanan proje bitmiş sayılır; firma son adımı işaretlememiş olabilir
        r["biten"] = r["sevk_adet"] = r["teslim_adet"] = r["musteri_adet"] = atanan
    for k in ("biten", "sevk_adet", "teslim_adet", "musteri_adet"):
        r[k] = min(max(r[k], 0), atanan)
    r["asama"] = _asama(r)
    r["oran"] = r["biten"] / atanan
    onay = V.gun_iso(r["karar_tarih"]) or bugun
    r["devirden"] = r["devir_adet"] > 0 and r["devir_adet"] >= atanan - EPS
    basla = (V.gun_iso(r["devir_z"]) if r["devirden"] else None) or onay
    if r["baslar"] and not r["devirden"] and r["baslar"] > basla:
        basla = r["baslar"]
    soz = V.iso_tarih(r["teslim"])
    eskimis = bool(soz and soz < basla)           # teklif beklerken tarihi geçmiş söz: firmanın yeni tarihi söz yerine geçer
    if eskimis and V.iso_tarih(r["tahmini"]):
        soz, eskimis = r["tahmini"], False
    r["basla"], r["soz"] = basla, soz
    gecen = gun_say(basla, bugun)
    toplam = max(1, gun_say(basla, soz)) if soz else 0
    r["beklenen"] = min(1.0, max(0.0, gecen / toplam)) if soz else None
    r["kalan_gun"] = gun_say(bugun, soz) if soz else None
    r["hizla"] = _hizla(r, gecen, bugun)
    r["sessiz"] = max(0, min(gecen, gun_say(V.gun_iso(r["guncelleme"]) or basla, bugun)))
    r["durum"], r["neden"], r["neden_f"] = _durum(r, bugun, gecen, eskimis)
    r["bitis_tahmini"] = _bitis_tahmini(r, bugun)
    return r


def _hizla(r: dict, gecen: int, bugun: str) -> str | None:
    """Bugüne kadarki hızla bitiş günü."""
    if r["biten"] <= EPS or r["biten"] >= r["atanan"] - EPS or gecen < 1:
        return None
    gun = math.ceil((r["atanan"] - r["biten"]) / (r["biten"] / gecen))
    return V.gun_ekle(bugun, gun) if gun <= 730 else None


def _durum(r: dict, bugun: str, gecen: int, eskimis: bool) -> tuple[str, str, str]:
    """(durum, OSTİM'e neden, firmaya neden). Sıra önemli: ilk uyan geçerli."""
    a, soz, tahmini = r["asama"], r["soz"], V.iso_tarih(r["tahmini"])
    if r["teslim_sorun"] > EPS and r["proje_durum"] == "uretimde":
        m = f"Gönderilen {V.sayi_tr(r['teslim_sorun'])} {r['birim']} için sorun bildirildi."
        return "riskli", m + " Ne yapılacağına karar ver.", m + " OSTİM karar verince size bildirilecek."
    if a in ("teslim", "sevk"):
        return a, "", ""
    if r["sorun_adet"] > EPS:
        m = f"{V.sayi_tr(r['sorun_adet'])} {r['birim']} yetişmiyor" + (f": {r['sorun']}" if r["sorun"] else "") + "."
        return "yetismiyor", m, m + " OSTİM çözüm arıyor."
    if eskimis:
        return ("gecikti", f"Firmanın verdiği tarih ({V.tarih_tr(soz)}) onaydan önce kaldı; yeni tarih iste.",
                f"Verdiğiniz tarih ({V.tarih_tr(soz)}) onaydan önce kaldı; yeni tarih verin.")
    if soz and bugun > soz:
        ek = " Ürünler hazır, sevk bekliyor." if a == "hazir" else ""
        yeni = tahmini and tahmini >= bugun
        bas = f"Teslim tarihi {gun_say(soz, bugun)} gün geçti.{ek}"
        return ("gecikti", bas + (f" Firmanın yeni tarihi {V.tarih_tr(tahmini)}." if yeni else ""),
                bas + (f" Yeni tarihiniz {V.tarih_tr(tahmini)}." if yeni else ""))
    if a == "hazir":
        return "yolunda", "", ""
    if soz and tahmini and tahmini > soz:
        return ("riskli", f"Firma {V.tarih_tr(tahmini)} diyor; söz verdiği tarih {V.tarih_tr(soz)}.",
                f"Yeni tarihiniz {V.tarih_tr(tahmini)}; söz verdiğiniz tarih {V.tarih_tr(soz)}.")
    bek = r["beklenen"] or 0
    if a == "bekliyor" and bek >= GEC_BASLAMA and gecen >= 2:
        m = f"Henüz başlamadı. {gecen} gün geçti, {r['kalan_gun']} gün kaldı."
        return "riskli", m, m
    if bek - r["oran"] >= SAPMA and gecen >= 2:
        m = f"Bugün %{_yuzde(bek)} bitmeliydi, şu an %{_yuzde(r['oran'])}."
        if r["hizla"] and r["hizla"] > soz:
            m += f" Bu hızla bitiş {V.tarih_tr(r['hizla'])}."
        return "riskli", m, m
    if r["sessiz"] >= SESSIZ_GUN:
        return ("riskli", f"{r['sessiz']} gündür güncelleme yok.",
                f"{r['sessiz']} gündür güncelleme girmediniz; son durumu yazın.")
    return "yolunda", "", ""


def _bitis_tahmini(r: dict, bugun: str) -> str | None:
    if r["asama"] in ("sevk", "teslim"):
        return V.gun_iso(r["sevk_z"] or r["teslim_z"])
    tahmini = V.iso_tarih(r["tahmini"])
    if tahmini and tahmini >= bugun:
        return tahmini
    if r["asama"] == "hazir":
        return max(bugun, r["soz"] or bugun)
    if r["soz"] and r["soz"] >= bugun and r["durum"] == "yolunda":
        return r["soz"]
    return max(x for x in (r["hizla"], r["soz"], bugun) if x)


def oran_hesapla(rs: list[dict], alan: str = "biten") -> float:
    """Genel oran: kalem başına biten/atanan, kalemler eşit ağırlıkta (adet ile kg toplanmaz)."""
    k: dict[int, list] = {}
    for r in rs:
        x = k.setdefault(r["kalem_id"], [0.0, 0.0])
        x[0] += r[alan]
        x[1] += r["atanan"]
    return round(sum(min(1.0, a / b) for a, b in k.values() if b) / len(k), 4) if k else 0.0


# ---------------- görünümler ----------------
def pay_dis(r: dict, panel: bool, sira: int = 0, hesap_var: bool = False, yedek: dict | None = None) -> dict:
    d = {"anahtar": f"{r['davet_id']}:{r['kalem_id']}", "davet_id": r["davet_id"], "kalem_id": r["kalem_id"],
         "proje_id": r["proje_id"], "kalem_ad": r["kalem_ad"], "birim": r["birim"], "malzeme": r["malzeme"], "tur": r["kalem_tur"],
         "teslim_sorun": r["teslim_sorun"],
         "atanan": r["atanan"], "biten": r["biten"], "kalan": max(r["atanan"] - r["biten"], 0),
         "sevk_adet": r["sevk_adet"], "teslim_adet": r["teslim_adet"], "oran": round(r["oran"], 4),
         "beklenen": None if r["beklenen"] is None else round(r["beklenen"], 4), "asama": r["asama"],
         "durum": r["durum"], "neden": r["neden"] if panel else r["neden_f"], "basla": r["basla"], "teslim": r["soz"],
         "tahmini": V.iso_tarih(r["tahmini"]) if r["asama"] not in ("sevk", "teslim") else None,
         "bitti": V.gun_iso(r["sevk_z"] or r["teslim_z"]) if r["asama"] in ("sevk", "teslim") else None,
         "kalan_gun": r["kalan_gun"], "guncelleme": r["guncelleme"],
         "sorun": {"adet": r["sorun_adet"], "metin": r["sorun"], "zaman": r["sorun_z"]}
         if r["durum"] == "yetismiyor" else None,
         "takip": r["takip"], "foto_say": r["foto_say"], "devirden": r["devirden"]}
    if panel:
        d.update(firma_ad=r["firma_ad"], firma_anahtar=r["firma_anahtar"], sira=sira, hesap_var=hesap_var,
                 birim_fiyat=r["birim_fiyat"], yedek=yedek)
    return d


def siralar(c, pid=None) -> dict[int, int]:
    """davet_id -> projedeki renk sırası (Konsorsiyum'daki ile aynı)."""
    out, say = {}, {}
    for r in c.execute("select id, proje_id from davet" + (" where proje_id=?" if pid else "") + " order by id",
                       (pid,) if pid else ()):
        out[r["id"]] = say[r["proje_id"]] = say.get(r["proje_id"], 0) + 1
    return out


def acik_yedekler(c, pid=None) -> dict[tuple, dict]:
    """(davet_id, kalem_id) -> açık çağrının özeti."""
    out = {}
    for r in c.execute(
            "select y.id, y.davet_id, y.kalem_id, y.adet, coalesce((select sum(v.adet) from devir v where v.yedek_id=y.id),0) "
            "verilen, coalesce(sum(f.durum='bekliyor'),0) bekliyor, coalesce(sum(f.durum='var'),0) var, "
            "coalesce(sum(f.durum='yok'),0) yok from yedek y left join yedek_davet f on f.yedek_id=y.id "
            "where y.durum='acik'" + (" and y.proje_id=?" if pid else "") + " group by y.id", (pid,) if pid else ()):
        out[(r["davet_id"], r["kalem_id"])] = {"id": r["id"], "adet": r["adet"], "kalan": max(r["adet"] - r["verilen"], 0),
                                               "bekliyor": r["bekliyor"], "var": r["var"], "yok": r["yok"]}
    return out


def musteri_tarihi(c, pr: dict) -> dict:
    """Müşteriye söylenen teslim tarihi: {ilk_teslim (yalnız değiştiyse), teslim, notu, zaman}."""
    r = c.execute("select * from proje_uretim where proje_id=?", (pr["id"],)).fetchone()
    ilk = pr["teklif_teslim"] or pr["bitis"]
    if not r or r["teslim"] == ilk:
        return {"ilk_teslim": None, "teslim": ilk, "notu": r["notu"] if r else "", "zaman": r["guncelleme"] if r else None}
    return {"ilk_teslim": ilk, "teslim": r["teslim"], "notu": r["notu"], "zaman": r["guncelleme"]}


def erken_bitis(rs: list[dict], teslim: str | None) -> str | None:
    """Firma yeni bir tarih verdiyse ve kalan işlerin hepsi müşteriye söylenen tarihten önce bitecekse o tarih."""
    acik = [r for r in rs if r["asama"] not in ("sevk", "teslim")]
    if not teslim or not any(V.iso_tarih(r["tahmini"]) for r in acik):
        return None
    son = max((r["bitis_tahmini"] for r in acik if r["bitis_tahmini"]), default=None)
    return son if son and son < teslim else None


def proje_nesnesi(c, pr: dict, rs: list[dict], sira: dict, hesaplar: set, yedekler: dict, firmalar: dict | None = None) -> dict:
    if firmalar is None:
        firmalar = V.M._index() if rs else {}
    m, s = musteri_tarihi(c, pr), I.sahip_kisa(c, pr)
    en_kotu = min(rs, key=lambda r: (KOTU[r["durum"]], r["soz"] or "9999")) if rs else None
    say = {d: 0 for d in KOTU}
    for r in rs:
        say[r["durum"]] += 1
    tahmini = max((r["bitis_tahmini"] for r in rs if r["bitis_tahmini"]), default=None)
    acik = [r for r in rs if r["asama"] not in ("sevk", "teslim")]
    fark = c.execute("select coalesce(sum((coalesce(yeni_fiyat,0)-coalesce(eski_fiyat,0))*adet),0) from devir "
                     "where proje_id=?", (pr["id"],)).fetchone()[0]
    return {"id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"],
            "sahip_ad": s["unvan"] or s["ad"], "teslim_adres": pr.get("teslim_adres") or s.get("adres") or "", "bitis": pr["bitis"], "onay": V.gun_iso(pr["karar_tarih"]),
            "musteri_teslim": m["teslim"], "tahmini_bitis": tahmini,
            "musteri_gec": bool(acik and tahmini and m["teslim"] and tahmini > m["teslim"]),
            "erken_bitis": erken_bitis(rs, m["teslim"]),
            "oran": oran_hesapla(rs), "uretim_durum": en_kotu["durum"] if en_kotu else "yolunda",
            "neden": en_kotu["neden"] if en_kotu else "Bu projede firmalara pay verilmemiş.",
            "paylar": [dict(pay_dis(r, True, sira.get(r["davet_id"], 0), r["firma_anahtar"] in hesaplar,
                               yedekler.get((r["davet_id"], r["kalem_id"]))), logo=firmalar.get(r["firma_anahtar"], {}).get("logo", "")) for r in rs],
            "say": {"toplam": len(rs), **say},
            "hepsi_teslim": pr["durum"] == "uretimde" and bool(rs) and all(r["asama"] == "teslim" for r in rs),
            "yedek_acik": sum(1 for r in rs if (r["davet_id"], r["kalem_id"]) in yedekler),
            "maliyet_fark": round(fark, 2), "para_birimi": pr["para_birimi"]}


def pano(c) -> dict:
    """Panel #uretim: üretimdeki projeler (en kötü önce) ve son tamamlananlar."""
    sinir = V.simdi() - BITEN_GUN * 86400
    projeler = [dict(r) for r in c.execute("select * from proje where durum='uretimde' or (durum='tamamlandi' and "
                                           "guncelleme>=?)", (sinir,))]
    gruplar: dict[int, list] = {}
    for r in satirlar(c):
        gruplar.setdefault(r["proje_id"], []).append(r)
    sira, hesaplar, yedekler = siralar(c), I.aktif_hesaplar(c), acik_yedekler(c)
    firmalar = V.M._index() if gruplar else {}
    ls = [proje_nesnesi(c, pr, gruplar.get(pr["id"], []), sira, hesaplar, yedekler, firmalar) for pr in projeler]
    ls.sort(key=lambda p: (p["durum"] == "tamamlandi", KOTU[p["uretim_durum"]], p["musteri_teslim"] or "9999", p["id"]))
    acik = [p for p in ls if p["durum"] == "uretimde"]
    return {"projeler": ls, "ozet": {
        "proje": len(acik), "geciken": sum(p["uretim_durum"] in KIRMIZI for p in acik),
        "riskli": sum(p["uretim_durum"] == "riskli" for p in acik),
        "yolunda": sum(p["uretim_durum"] in ("yolunda", "sevk", "teslim") for p in acik), "biten": len(ls) - len(acik),
        "yedek_acik": sum(p["yedek_acik"] for p in acik),
        "firma": len({x["firma_anahtar"] for p in acik for x in p["paylar"]})}}


def kayitlar(c, pid, did=None, n: int = 200) -> list[dict]:
    """Geçmiş, yeni önce. did verilirse firmanın göreceği biçimde (kendi payı, öteki firma adı olmadan)."""
    panel = did is None
    sira = siralar(c, pid) if panel else {}
    sql = ("select y.*, k.ad kalem_ad, d.firma_ad from uretim_kayit y left join kalem k on k.id=y.kalem_id "
           "left join davet d on d.id=y.davet_id where y.proje_id=? " + ("" if panel else "and y.davet_id=? and y.metin!='' ")
           + "order by y.id desc limit ?")
    out = []
    for r in c.execute(sql, (pid, n) if panel else (pid, did, n)):
        firmadan = r["yazan_tur"] == "firma"
        x = {"id": r["id"], "zaman": r["olusturma"], "tur": r["tur"], "davet_id": r["davet_id"], "kalem_id": r["kalem_id"],
             "kalem_ad": r["kalem_ad"] or "", "metin": (r["panel_metin"] or r["metin"]) if panel else r["metin"],
             "geri": bool(r["geri"]),
             "kim": ((r["firma_ad"] or "Firma") if firmadan else r["yazan"] or "OSTİM") if panel
             else ("Siz" if firmadan else "OSTİM")}
        if panel:
            x.update(firma_ad=r["firma_ad"] or "", sira=sira.get(r["davet_id"], 0))
        out.append(x)
    return out


def foto_dis(r: dict, kim: str) -> dict:
    """kim: panel | firma | musteri. Firmanın fotoğraf notu müşteriye gitmez (firma adı geçebilir)."""
    kok = f"/api/{'panel' if kim == 'panel' else 'portal'}/uretim-foto/{r['id']}"
    f = {"id": r["id"], "kucuk": kok + "?k=1", "buyuk": kok, "notu": "" if kim == "musteri" else r["notu"],
         "zaman": r["olusturma"], "davet_id": r["davet_id"] if kim != "musteri" else None, "kalem_id": r["kalem_id"],
         "kalem_ad": r["kalem_ad"], "genislik": r["genislik"], "yukseklik": r["yukseklik"],
         "musteriye_acik": bool(r["musteriye_acik"]),
         "silinebilir": kim == "panel" or (kim == "firma" and r["yukleyen_tur"] == "firma" and not r["musteriye_acik"])}
    if kim == "panel":
        f["firma_ad"] = r["firma_ad"]
    return f


_FOTO_SQL = ("select f.*, k.ad kalem_ad, d.firma_ad, d.firma_anahtar, d.durum davet_durum from uretim_foto f "
             "join kalem k on k.id=f.kalem_id join davet d on d.id=f.davet_id ")


def fotolar(c, kim: str, pid, did=None) -> list[dict]:
    ek, deg = {"panel": ("", ()), "firma": (" and f.davet_id=?", (did,)), "musteri": (" and f.musteriye_acik=1", ())}[kim]
    return [foto_dis(dict(r), kim) for r in c.execute(_FOTO_SQL + "where f.proje_id=?" + ek + " order by f.id desc",
                                                      (pid, *deg))]


def detay(c, pid) -> dict:
    """UretimDetay (panel)."""
    import sp_yedek as YD                         # sp_yedek bu modülü kullanıyor
    pr = I.panel_proje(c, pid)
    rs = satirlar(c, "d.proje_id=?", (pid,))
    eksik = [k for k in I.kapsam(I.pay_ozet(I.pay_yukle(c, pid))) if k["eksik"]]
    return {"proje": proje_nesnesi(c, pr, rs, siralar(c, pid), I.aktif_hesaplar(c), acik_yedekler(c, pid)),
            "kayitlar": kayitlar(c, pid), "fotolar": fotolar(c, "panel", pid),
            "sevkiyatlar": SV.liste(c, pid, "panel"), "kargo": KR.dokum(c, pid, "panel"), "eksik": eksik, "yedekler": YD.panel_listesi(c, pr),
            "musteri": musteri_tarihi(c, pr), "yazabilir": pr["durum"] == "uretimde"}


def firma_proje(pr: dict) -> dict:
    return {"id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"], "durum": pr["durum"]}


def firma_detay(c, d: dict, pr: dict) -> dict:
    """FirmaUretim: firmanın bu projedeki payları."""
    rs = satirlar(c, "dk.davet_id=?", (d["id"],))
    if not rs:
        raise I.bulunamadi()
    return {"davet_id": d["id"], "proje": firma_proje(pr), "paylar": [pay_dis(r, False) for r in rs],
            "kayitlar": kayitlar(c, pr["id"], d["id"], 100), "fotolar": fotolar(c, "firma", pr["id"], d["id"]),
            "sevkiyatlar": SV.liste(c, pr["id"], "firma", d["id"]), "kargo": KR.dokum(c, pr["id"], "firma", d["id"]),
            "yazabilir": pr["durum"] == "uretimde"}


def firma_listesi(c, kim: dict) -> dict:
    gruplar: dict[int, list] = {}
    for r in satirlar(c, "d.firma_anahtar=?", (kim["firma_anahtar"],)):
        gruplar.setdefault(r["davet_id"], []).append(r)
    ls = []
    for did, rs in gruplar.items():
        r0 = min(rs, key=lambda r: KOTU[r["durum"]])
        ls.append(((r0["proje_durum"] == "tamamlandi", KOTU[r0["durum"]], r0["soz"] or "9999", -did), {
            "davet_id": did, "proje": {"id": r0["proje_id"], "kod": r0["kod"], "baslik": r0["baslik"],
                                       "durum": r0["proje_durum"]},
            "durum": r0["durum"], "paylar": [pay_dis(r, False) for r in rs],
            "sevkiyatlar": SV.liste(c, r0["proje_id"], "firma", did), "kargo": KR.dokum(c, r0["proje_id"], "firma", did)}))
    ls.sort(key=lambda x: x[0])
    acik = [p for _, x in ls if x["proje"]["durum"] == "uretimde" for p in x["paylar"]]
    return {"projeler": [x for _, x in ls[:60]],
            "ozet": {"pay": len(acik), "kirmizi": sum(p["durum"] in KIRMIZI for p in acik),
                     "riskli": sum(p["durum"] == "riskli" for p in acik)}}


def kirmizi_say(c, anahtar: str | None = None) -> int:
    ek, deg = ("d.firma_anahtar=?", (anahtar,)) if anahtar else ("", ())
    return sum(r["durum"] in KIRMIZI for r in satirlar(c, ek, deg, ("uretimde",)))


# ---------------- müşteri görünümü (firma adı, risk ve devir yok) ----------------
_M_ASAMA = ("onay", "uretimde", "hazir", "yolda", "teslim")
_M_AD = {"onay": "Onaylandı", "uretimde": "Üretimde", "hazir": "Hazır", "yolda": "Yolda", "teslim": "Teslim edildi"}
_ESIK = ((0.25, "Üretimin dörtte biri tamamlandı"), (0.5, "Üretimin yarısı tamamlandı"),
         (0.75, "Üretimin dörtte üçü tamamlandı"), (1.0, "Üretim tamamlandı"))


def _musteri_asama(atanan: float, biten: float, yolda: float, teslim: float, basladi: bool) -> str:
    a = atanan - EPS
    return ("teslim" if teslim >= a else "yolda" if yolda >= a else "hazir" if biten >= a
            else "uretimde" if basladi or biten > EPS else "onay")


def musteri_kalemler(rs: list[dict]) -> list[dict]:
    k: dict[int, dict] = {}
    for r in rs:
        x = k.setdefault(r["kalem_id"], {"kalem_id": r["kalem_id"], "ad": r["kalem_ad"], "birim": r["birim"], "miktar": 0.0,
                                         "tur": r["kalem_tur"], "biten": 0.0, "yolda": 0.0, "teslim": 0.0, "basladi": False})
        x["miktar"] += r["atanan"]
        x["biten"] += r["biten"]
        x["yolda"] += r["musteri_adet"]               # OSTİM'e giden mal müşteri için daha yolda değil
        x["teslim"] += r["teslim_adet"]
        x["basladi"] = x["basladi"] or bool(r["basladi_z"])
    out = []
    for x in k.values():
        x["asama"] = _musteri_asama(x["miktar"], x["biten"], x["yolda"], x["teslim"], x.pop("basladi"))
        x["oran"] = round(min(1.0, x["biten"] / x["miktar"]), 4) if x["miktar"] else 0
        out.append(x)
    return out


def _musteri_genel(kalemler: list[dict]) -> str:
    if not kalemler:
        return "onay"
    i = [_M_ASAMA.index(k["asama"]) for k in kalemler]
    return _M_ASAMA[min(i)] if min(i) >= 2 else ("uretimde" if max(i) >= 1 else "onay")


def musteri_ozet(rs: list[dict]) -> tuple[float, str]:
    """(oran, aşama): Taleplerim kartı için."""
    return oran_hesapla(rs), _musteri_genel(musteri_kalemler(rs))


_M_OLAY = {"teslim_sorun": "teslimat sorunu bildirildi", "teslim_cozum": "OSTİM sorunu karara bağladı",
           "ostim_sorun": "OSTİM kontrolünde sorunlu bulundu", "ostim_cozum": "OSTİM, kontrolde bulduğu sorunu karara bağladı"}


def _musteri_olaylari(c, pr: dict, rs: list[dict]) -> list[dict]:
    """Kargo hareketleri gibi olay listesi, yeni önce. Yüzde eşikleri geçmişteki biten miktarlardan bulunur."""
    o = [(pr["karar_tarih"], "onay", "Teklifi onayladınız")] if pr["karar_tarih"] else []
    atanan = {(r["davet_id"], r["kalem_id"]): r["atanan"] for r in rs}
    biten, esik = {k: 0.0 for k in atanan}, 0
    kalem_ad = {r["kalem_id"]: (r["kalem_ad"], r["birim"]) for r in rs}
    dijital = {r["kalem_id"] for r in rs if r["kalem_tur"] in V.DIJITAL}
    basladi = False
    aktarma = {r[0] for r in c.execute("select id from sevkiyat where proje_id=? and (yer!='musteri' or musteri_z is not null)", (pr["id"],))}
    for y in c.execute("select * from uretim_kayit where proje_id=? and geri=0 order by id", (pr["id"],)):
        anahtar, t = (y["davet_id"], y["kalem_id"]), y["olusturma"]
        if y["tur"] in ("basladi", "ilerleme", "hazir") and not basladi and (y["tur"] == "basladi" or y["adet"]):
            basladi = True
            o.append((t, "uretim", "Üretim başladı"))
        if y["tur"] in ("ilerleme", "hazir") and anahtar in atanan:
            biten[anahtar] = min(y["adet"] or 0, atanan[anahtar])
            oran = oran_hesapla([{"kalem_id": k[1], "biten": biten[k], "atanan": atanan[k]} for k in atanan])
            gecilen = [m for e, m in _ESIK[esik:] if oran >= e - EPS]
            if gecilen:
                esik += len(gecilen)
                o.append((t, "hazir" if esik == len(_ESIK) else "uretim", gecilen[-1]))
        elif y["tur"] in ("sevk", "ostimde", "musteriye") and y["sevkiyat_id"] in aktarma and y["kalem_id"] in kalem_ad and y["adet"]:
            ad, birim = kalem_ad[y["kalem_id"]]
            o.append((t, "hazir" if y["tur"] == "ostimde" else "yolda", f"{V.sayi_tr(y['adet'])} {birim} {ad} "
                      + {"sevk": "OSTİM'e gönderildi", "ostimde": "OSTİM'e ulaştı", "musteriye": "size doğru yola çıktı"}[y["tur"]]))
        elif y["tur"] in ("sevk", "teslim") and y["kalem_id"] in kalem_ad and y["adet"]:
            ad, birim = kalem_ad[y["kalem_id"]]
            o.append((t, "yolda" if y["tur"] == "sevk" else "teslim",
                      f"{V.sayi_tr(y['adet'])} {birim} {ad} "
                      + (("incelemenize gönderildi" if y["kalem_id"] in dijital else "yola çıktı") if y["tur"] == "sevk"
                         else "teslim alındı")))
        elif y["tur"] in _M_OLAY and y["kalem_id"] in kalem_ad and y["adet"]:
            ad, birim = kalem_ad[y["kalem_id"]]
            o.append((t, "sorun", f"{V.sayi_tr(y['adet'])} {birim} {ad}: {_M_OLAY[y['tur']]}"))
        elif y["tur"] == "musteri_tarih":
            o.append((t, "tarih", y["metin"]))
    for r in c.execute("select t.adet, t.iade_firma_z, s.kalem_id from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id "
                       "where s.proje_id=? and t.yer='ostim' and t.iade_firma_z is not null", (pr["id"],)):
        if r["kalem_id"] in kalem_ad:
            ad, birim = kalem_ad[r["kalem_id"]]
            o.append((r["iade_firma_z"], "iade", f"{V.sayi_tr(r['adet'])} {birim} sorunlu {ad} üreticiye geri gönderildi"))
    for r in c.execute("select t.adet, t.iade_yol_z, t.iade_ostim_z, s.kalem_id from teslim_sorun t join sevkiyat s on s.id=t.sevkiyat_id "
                       "where s.proje_id=? and t.yer!='ostim' and t.iade!=''", (pr["id"],)):
        if r["kalem_id"] in kalem_ad:
            ad, birim = kalem_ad[r["kalem_id"]]
            o += [(z, "iade", f"{V.sayi_tr(r['adet'])} {birim} {ad} {ne}") for z, ne in
                  ((r["iade_yol_z"], "OSTİM'e geri gönderildi"), (r["iade_ostim_z"], "geri geldi, OSTİM teslim aldı")) if z]
    acilan: dict[str, list] = {}
    for f in c.execute("select acik_z from uretim_foto where proje_id=? and musteriye_acik=1 and acik_z is not null",
                       (pr["id"],)):
        acilan.setdefault(V.gun_iso(f[0]), []).append(f[0])
    for ts in acilan.values():
        o.append((max(ts), "foto", "Üretimden fotoğraf eklendi" if len(ts) == 1 else f"Üretimden {len(ts)} fotoğraf eklendi"))
    if pr["durum"] == "tamamlandi":
        o.append((pr["guncelleme"], "teslim", "Sipariş tamamlandı"))
    o.sort(key=lambda x: x[0], reverse=True)
    return [{"zaman": t, "tur": tur, "metin": m} for t, tur, m in o[:60]]


def musteri_gorunumu(c, pr: dict) -> dict | None:
    """MusteriUretim; proje üretimde ya da tamamlanmış değilse None."""
    if pr["durum"] not in ("uretimde", "tamamlandi"):
        return None
    rs = satirlar(c, "d.proje_id=?", (pr["id"],))
    kalemler = musteri_kalemler(rs)
    asama, oran, m = _musteri_genel(kalemler), oran_hesapla(rs), musteri_tarihi(c, pr)
    if pr["durum"] == "tamamlandi":
        asama = "teslim"
    i = _M_ASAMA.index(asama)
    ilk = lambda alan, fn: fn([r[alan] for r in rs if r[alan]], default=None)
    tarih = {"onay": pr["karar_tarih"], "uretimde": ilk("basladi_z", min), "hazir": ilk("hazir_z", max),
             "yolda": ilk("musteri_z", max), "teslim": ilk("teslim_z", max)}
    adimlar = [{"anahtar": a, "ad": _M_AD[a],
                "durum": "tamam" if j < i or asama == "teslim" else "simdi" if j == i else "bekliyor",
                "tarih": tarih[a] if j <= i else None} for j, a in enumerate(_M_ASAMA)]
    kismi = asama in ("uretimde", "hazir") and any(k["yolda"] - k["teslim"] > EPS for k in kalemler)
    dijital = bool(rs) and all(r["kalem_tur"] in V.DIJITAL for r in rs)
    if dijital:
        for a in adimlar:
            a["ad"] = {"uretimde": "Yapılıyor", "yolda": "İncelemenizde", "teslim": "Kabul edildi"}.get(a["anahtar"], a["ad"])
    baslik, metin = {
        "onay": ("Siparişiniz onaylandı", "Üretim hazırlığı yapılıyor. Başlayınca burada göreceksiniz."),
        "uretimde": ("Üretim sürüyor", f"Siparişinizin %{_yuzde(oran)} bölümü tamamlandı."),
        "hazir": ("Siparişiniz hazır", "Üretim tamamlandı, gönderim hazırlanıyor."),
        "yolda": ("Siparişiniz yolda", "Bütün ürünler yola çıktı."),
        "teslim": ("Siparişiniz teslim edildi", "Bütün ürünler teslim edildi."),
    }[asama]
    if dijital:
        baslik, metin = {
            "onay": ("Siparişiniz onaylandı", "Çalışma hazırlığı yapılıyor. Başlayınca burada göreceksiniz."),
            "uretimde": ("İşiniz yapılıyor", f"%{_yuzde(oran)} bölümü tamamlandı."),
            "hazir": ("İşiniz hazır", "Çalışma bitti, size gönderilecek."),
            "yolda": ("İşiniz incelemenizi bekliyor", "Aşağıdan inceleyip kabul edin ya da düzeltme isteyin."),
            "teslim": ("İşiniz tamamlandı", "Bütün işleri kabul ettiniz."),
        }[asama]
    sevkiyatlar = SV.liste(c, pr["id"], "musteri")
    if any(s["sorunlu"] > EPS for s in sevkiyatlar):
        metin += " Bildirdiğiniz sorunu OSTİM inceliyor."
    elif any(s["bekleyen"] > EPS for s in sevkiyatlar) and pr["durum"] == "uretimde":
        metin += " Size ulaşan gönderimi aşağıdan onaylayın."
    if pr["durum"] == "tamamlandi" and any(r["teslim_adet_ham"] < r["atanan"] - EPS for r in rs):
        baslik, metin = "Siparişiniz tamamlandı", "OSTİM siparişi tamamlandı olarak kapattı."
    olaylar = _musteri_olaylari(c, pr, rs)
    return {"asama": asama, "oran": oran, "baslik": baslik, "metin": metin + (" Bir bölümü yola çıktı." if kismi and not dijital else ""),
            "sevkiyatlar": sevkiyatlar, "kargo": KR.dokum(c, pr["id"], "musteri"), "yazabilir": pr["durum"] == "uretimde", "dijital": dijital,
            "adimlar": adimlar, "kalemler": kalemler, "teslim": m["teslim"], "ilk_teslim": m["ilk_teslim"],
            "teslim_not": m["notu"], "erken_bitis": erken_bitis(rs, m["teslim"]) if pr["durum"] == "uretimde" else None,
            "fotolar": fotolar(c, "musteri", pr["id"]), "olaylar": olaylar,
            "guncelleme": olaylar[0]["zaman"] if olaylar else None}


# ---------------- yazma ----------------
def kayit_ekle(c, pid, did, kid, tur: str, metin: str, yazan_tur: str, yazan: str, adet=None, panel_metin: str = "") -> int:
    return c.execute("insert into uretim_kayit(proje_id, davet_id, kalem_id, tur, adet, metin, panel_metin, yazan_tur, "
                     "yazan, olusturma) values (?,?,?,?,?,?,?,?,?,?)",
                     (pid, did, kid, tur, adet, metin, panel_metin, yazan_tur, yazan, V.simdi())).lastrowid


def uretim_yaz(c, did, kid, **alanlar) -> None:
    c.execute("insert or ignore into uretim(davet_id, kalem_id) values (?,?)", (did, kid))
    if alanlar:
        c.execute(f"update uretim set {', '.join(f'{k}=?' for k in alanlar)} where davet_id=? and kalem_id=?",
                  (*alanlar.values(), did, kid))


def pay_al(c, did, kid, yazma: bool = True) -> dict:
    rs = satirlar(c, "dk.davet_id=? and dk.kalem_id=?", (did, kid))
    if not rs:
        raise I.bulunamadi()
    if yazma and rs[0]["proje_durum"] != "uretimde":
        raise HTTPException(409, "Bu proje artık üretimde değil; değişiklik yapılamaz.")
    return rs[0]


def _adet_oku(ham, bos, en_az: float, en_cok: float, mesaj: str) -> float:
    x = I.sayi_oku(ham) if str(ham if ham is not None else "").strip() else bos
    if x is None or not en_az <= x <= en_cok + EPS:
        raise HTTPException(400, mesaj)
    return min(x, en_cok)


def islem_yap(c, did, kid, islem: str, adet, tarih, takip, notu, yazan_tur: str, yazan: str) -> list[tuple]:
    """Payın üretim hareketi. Döner: gönderilecek haberler [(tür, değerler)]."""
    if islem not in (PANEL_ISLEM if yazan_tur == "ostim" else FIRMA_ISLEM):
        raise HTTPException(400, "Geçersiz işlem.")
    r = pay_al(c, did, kid)
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    pid, simdi, birim, n = r["proje_id"], V.simdi(), r["birim"], V.sayi_tr
    ek = f" Not: {notu}" if notu else ""
    haber, deg = [], {"guncelleme": simdi}
    proje_basladi = bool(c.execute("select 1 from uretim u join davet d on d.id=u.davet_id where d.proje_id=? and "
                                   "(u.biten>0 or u.basladi_z is not null) limit 1", (pid,)).fetchone())
    firmadan = yazan_tur == "firma"

    if islem == "basladi":
        if r["asama"] != "bekliyor":
            raise HTTPException(409, "Bu iş zaten başladı.")
        deg["basladi_z"] = simdi
        kayit_ekle(c, pid, did, kid, "basladi", "Üretime başlandı." + ek, yazan_tur, yazan)
    elif islem in ("ilerleme", "hazir"):
        en_az = r["sevk_adet"]
        x = r["atanan"] if islem == "hazir" else _adet_oku(
            adet, None, en_az, r["atanan"],
            f"Biten miktar {n(en_az)} ile {n(r['atanan'])} {birim} arasında olmalı."
            + (f" {n(en_az)} {birim} zaten yola çıktı." if en_az > EPS else ""))
        tamam = x >= r["atanan"] - EPS
        if not tamam and not notu and r["biten"] > EPS and abs(x - r["biten"]) <= EPS:
            raise HTTPException(400, f"Biten miktar zaten {n(x)} {birim}; sayı değişmedi.")
        if tamam and r["asama"] in ("hazir", "sevk", "teslim"):
            raise HTTPException(409, "Bu işin tamamı zaten bitti.")
        deg.update(biten=x, hazir_z=simdi if tamam else None)
        if x > EPS:
            deg["basladi_z"] = r["basladi_z"] or simdi
        if r["sorun_adet"] > r["atanan"] - x + EPS:      # yetişmeyen kısım küçüldü ya da bitti
            kalan = max(r["atanan"] - x, 0)
            deg.update(sorun_adet=kalan or None, sorun=r["sorun"] if kalan else "", sorun_z=r["sorun_z"] if kalan else None)
        kayit_ekle(c, pid, did, kid, "hazir" if tamam else "ilerleme",
                   (f"Tamamı bitti: {n(x)} {birim}." if tamam else f"{n(x)} {birim} bitti, %{_yuzde(x / r['atanan'])}.") + ek,
                   yazan_tur, yazan, adet=x)
        if tamam:
            haber.append(("hazir", {"did": did, "kid": kid, "firmadan": firmadan}))
    elif islem == "sevk":
        hazir = r["biten"] - r["sevk_adet"]
        if hazir <= EPS:
            raise HTTPException(400, "Gönderilecek biten iş yok. Önce biten miktarı yaz.")
        x = _adet_oku(adet, hazir, EPS, hazir, f"Gönderilen miktar en çok {n(hazir)} {birim} olabilir.")
        takip = SV.takip_oku(takip, r["kalem_tur"])
        ilk = not c.execute("select 1 from uretim u join davet d on d.id=u.davet_id where d.proje_id=? and u.sevk_adet>0 "
                            "limit 1", (pid,)).fetchone()
        sid = SV.gonder(c, r, x, takip, yazan_tur, yazan, ek)
        haber.append(("sevk", {"did": did, "kid": kid, "adet": x, "ilk": ilk, "firmadan": firmadan, "takip": takip, "sid": sid}))
    elif islem == "teslim":
        yolda = SV.acik_gonderimler(c, did, kid)
        en_cok = sum(SV.bekleyen(s) for s in yolda) + r["biten"] - r["sevk_adet"]
        if en_cok <= EPS:
            raise HTTPException(409, "Teslim alınacak iş yok; hepsi zaten teslim alındı ya da sorun kaydı var.")
        x = _adet_oku(adet, sum(SV.bekleyen(s) for s in yolda) or en_cok, EPS, en_cok,
                      f"Teslim alınan miktar en çok {n(en_cok)} {birim} olabilir.")
        kalan = x
        for s in yolda:
            if kalan > EPS:
                kalan -= SV.teslim_al(c, s, yazan_tur, yazan, kalan, ek)
        if kalan > EPS:                                  # firma "yola çıktı" demeden gelen mal
            SV.teslim_al(c, SV.al(c, SV.gonder(c, r, kalan, "", yazan_tur, yazan)), yazan_tur, yazan, None, ek)
        haber.append(("teslim", {"did": did, "kid": kid, "adet": x}))
    elif islem == "geri_al":
        s = SV.son_gonderim(c, did, kid)
        if not s:
            raise HTTPException(409, "Geri alınacak gönderim ya da teslim işareti yok.")
        miktar = s["alinan"] if s["alinan"] > EPS else s["adet"]
        haber.append(("sevk_geri", {"did": did, "kid": kid, "adet": miktar, "tur": SV.geri_al(c, s, yazan)}))
    elif islem == "tarih":
        t = V.iso_tarih(tarih) if str(tarih or "").strip() else ""
        if t is None or (t and not V.bugun_iso() <= t <= V.gun_ekle(gun=730)):
            raise HTTPException(400, "Bugün ya da sonrası bir tarih seç.")
        if r["asama"] in ("sevk", "teslim"):
            raise HTTPException(409, "Bu işin tamamı yola çıktı; yeni tarih gerekmiyor.")
        deg["tahmini"] = t or None
        kayit_ekle(c, pid, did, kid, "tarih", (f"Yeni tahmini bitiş {V.tarih_tr(t)}." if t else "Yeni tahmini tarih kaldırıldı.")
                   + ek, yazan_tur, yazan)
        if t and firmadan and r["soz"] and t > r["soz"]:
            haber.append(("tarih", {"did": did, "kid": kid, "tarih": t, "notu": notu}))
    elif islem == "tarih_kabul":                         # firmanın yeni tarihi artık sözü olur
        t = V.iso_tarih(r["tahmini"])
        if not t or not r["soz"] or t <= r["soz"] or r["asama"] in ("sevk", "teslim"):
            raise HTTPException(409, "Kabul bekleyen yeni bir tarih yok.")
        if t < V.bugun_iso():
            raise HTTPException(409, "Firmanın verdiği yeni tarih de geçti; güncel bir tarih iste.")
        c.execute("update davet_kalem set teslim=? where davet_id=? and kalem_id=?", (t, did, kid))
        deg["tahmini"] = None
        kayit_ekle(c, pid, did, kid, "tarih", f"OSTİM yeni teslim tarihini kabul etti: {V.tarih_tr(t)}." + ek, yazan_tur, yazan)
        haber.append(("tarih_kabul", {"did": did, "kid": kid, "tarih": t}))
    elif islem == "not":
        if len(notu) < 2:
            raise HTTPException(400, "Notu yaz.")
        kayit_ekle(c, pid, did, kid, "not", notu, yazan_tur, yazan)
        if firmadan:
            haber.append(("not", {"did": did, "kid": kid, "notu": notu}))
    else:                                                # sorun_kapat
        if r["sorun_adet"] <= EPS:
            raise HTTPException(409, "Açık bir sorun yok.")
        if (did, kid) in acik_yedekler(c, pid):
            raise HTTPException(409, "OSTİM bu iş için başka firmalara sordu. Vazgeçmek için OSTİM'e yazın." if firmadan
                                else "Önce açık yedek çağrısını kapat.")
        deg.update(sorun_adet=None, sorun="", sorun_z=None)
        kayit_ekle(c, pid, did, kid, "sorun_kapandi", "Yetişmeyen kısım kapandı; üretim sürüyor." + ek, yazan_tur, yazan)
        if firmadan:
            haber.append(("sorun_kapandi", {"did": did, "kid": kid}))

    uretim_yaz(c, did, kid, **deg)
    c.execute("update proje set guncelleme=? where id=?", (simdi, pid))
    if not proje_basladi and (deg.get("basladi_z") or deg.get("biten")):
        haber.insert(0, ("basladi", {"pid": pid}))
    return haber


def yetismiyor(c, did, kid, adet, sebep, yazan_tur: str, yazan: str) -> list[tuple]:
    r = pay_al(c, did, kid)
    kalan = r["atanan"] - r["biten"]
    if kalan <= EPS:
        raise HTTPException(409, "Bu işin tamamı bitti; yetişmeyen kısım yok.")
    x = _adet_oku(adet, None, EPS, kalan, f"Yetişmeyen miktar en çok {V.sayi_tr(kalan)} {r['birim']} olabilir.")
    if x <= EPS:
        raise HTTPException(400, "Yetişmeyen miktarı yaz.")
    sebep = I.metin(sebep, 2, 300, "Sebebi kısaca yaz.", cok=True)
    simdi = V.simdi()
    uretim_yaz(c, did, kid, sorun_adet=x, sorun=sebep, sorun_z=simdi, guncelleme=simdi)
    kayit_ekle(c, r["proje_id"], did, kid, "sorun", f"{V.sayi_tr(x)} {r['birim']} yetişmiyor: {sebep}", yazan_tur, yazan, adet=x)
    c.execute("update proje set guncelleme=? where id=?", (simdi, r["proje_id"]))
    return [("sorun", {"did": did, "kid": kid, "adet": x, "sebep": sebep})] if yazan_tur == "firma" else []


def musteri_tarih_yaz(c, pr: dict, tarih, notu, yazan: str) -> dict:
    """Müşteriye söylenen teslim tarihini değiştirir; teklif satırı olduğu gibi kalır."""
    if pr["durum"] != "uretimde":
        raise HTTPException(409, "Teslim tarihi yalnız üretimdeki projede değişir.")
    t = V.iso_tarih(tarih)
    if not t or not V.bugun_iso() <= t <= V.gun_ekle(gun=1095):
        raise HTTPException(400, "Bugün ya da sonrası bir teslim tarihi seç.")
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    eski = musteri_tarihi(c, pr)["teslim"]
    if t == eski:
        raise HTTPException(400, "Müşteriye söylenen tarih zaten bu.")
    simdi = V.simdi()
    c.execute("insert into proje_uretim(proje_id, teslim, notu, yazan, guncelleme) values (?,?,?,?,?) on conflict(proje_id) "
              "do update set teslim=excluded.teslim, notu=excluded.notu, yazan=excluded.yazan, guncelleme=excluded.guncelleme",
              (pr["id"], t, notu, yazan, simdi))
    kayit_ekle(c, pr["id"], None, None, "musteri_tarih", f"Teslim tarihi {V.tarih_tr(t)} olarak güncellendi", "ostim", yazan,
               panel_metin=f"Müşteriye yeni teslim tarihi bildirildi: {V.tarih_tr(t)}." + (f" Not: {notu}" if notu else ""))
    c.execute("update proje set guncelleme=? where id=?", (simdi, pr["id"]))
    return {"eski": eski, "yeni": t, "notu": notu}


# ---------------- fotoğraf ----------------
def foto_hazirla(kaynak) -> dict:
    """Yüklenen resmi yeniden kaydeder: yönü düzeltir, konum gibi gizli bilgileri atar, büyük ve küçük JPEG üretir."""
    ham = kaynak.read(I.DOSYA_SINIR + 1)
    if not ham:
        raise HTTPException(400, "Fotoğraf seç.")
    if len(ham) > I.DOSYA_SINIR:
        raise HTTPException(413, "Fotoğraf 15 MB sınırını aşıyor.")
    if I.dosya_turu(ham[:16]) not in ("jpg", "png", "webp"):
        raise HTTPException(415, "Yalnız JPG, PNG ya da WEBP fotoğraf yükleyebilirsin.")
    from PIL import Image, ImageOps
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            im = Image.open(io.BytesIO(ham))
            if im.format != "JPEG" and im.width * im.height > FOTO_PIKSEL:
                raise ValueError("çok büyük")
            im.draft("RGB", (FOTO_KENAR, FOTO_KENAR))
            im = ImageOps.exif_transpose(im)
            im.thumbnail((FOTO_KENAR, FOTO_KENAR), Image.LANCZOS)
            im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P", "PA") else im.convert("RGB")
            temiz = Image.new("RGB", im.size, "white")        # yeni resim: EXIF ve öteki ekler taşınmaz
            temiz.paste(im, mask=im.getchannel("A") if im.mode == "RGBA" else None)
            out = {}
            for ad, kenar in (("buyuk", FOTO_KENAR), ("kucuk", FOTO_KUCUK)):
                x = temiz.copy()
                x.thumbnail((kenar, kenar), Image.LANCZOS)
                b = io.BytesIO()
                x.save(b, "JPEG", quality=84 if ad == "buyuk" else 78, optimize=True, progressive=True)
                out[ad] = b.getvalue()
    except Exception:
        raise HTTPException(400, "Fotoğraf okunamadı. Başka bir fotoğraf dene.")
    return {**out, "genislik": temiz.width, "yukseklik": temiz.height}


def foto_diske(pid, f: dict) -> dict:
    klasor = V.dosya_kok() / str(int(pid)) / "uretim"
    klasor.mkdir(parents=True, exist_ok=True)
    ad = uuid.uuid4().hex
    yol, kucuk = f"{int(pid)}/uretim/{ad}.jpg", f"{int(pid)}/uretim/{ad}-k.jpg"
    (klasor / f"{ad}.jpg").write_bytes(f["buyuk"])
    (klasor / f"{ad}-k.jpg").write_bytes(f["kucuk"])
    return {"yol": yol, "kucuk": kucuk, "boyut": len(f["buyuk"]), "genislik": f["genislik"], "yukseklik": f["yukseklik"]}


def foto_eklenebilir(c, did, kid) -> dict:
    r = pay_al(c, did, kid)
    if r["foto_say"] >= FOTO_SINIR:
        raise HTTPException(409, f"Bir işe en çok {FOTO_SINIR} fotoğraf eklenebilir.")
    return r


def foto_ekle(c, did, kid, disk: dict, notu, yazan_tur: str, yazan: str) -> dict:
    r = foto_eklenebilir(c, did, kid)
    notu = I.metin(notu, 0, 200, "Fotoğraf notu en çok 200 harf olmalı.")
    fid = c.execute("insert into uretim_foto(proje_id, davet_id, kalem_id, yol, kucuk, boyut, genislik, yukseklik, notu, "
                    "yukleyen_tur, yukleyen, olusturma) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r["proje_id"], did, kid, disk["yol"], disk["kucuk"], disk["boyut"], disk["genislik"], disk["yukseklik"],
                     notu, yazan_tur, yazan, V.simdi())).lastrowid
    kayit_ekle(c, r["proje_id"], did, kid, "foto", "Fotoğraf eklendi." + (f" {notu}" if notu else ""), yazan_tur, yazan)
    uretim_yaz(c, did, kid, guncelleme=V.simdi())
    return foto_satir(c, fid)


def foto_satir(c, fid) -> dict:
    r = V.satir(c.execute(_FOTO_SQL + "where f.id=?", (fid,)).fetchone())
    if not r:
        raise I.bulunamadi()
    return r


def portal_foto_al(c, fid, kim: dict) -> tuple[dict, str]:
    """(satır, bakan): işi yapan firma ya da fotoğraf açıldıysa proje sahibi; değilse 404."""
    r = foto_satir(c, fid)
    if kim["tur"] == "firma" and r["firma_anahtar"] == kim["firma_anahtar"] and r["davet_durum"] != "geri_alindi":
        return r, "firma"
    if r["musteriye_acik"] and I.sahip_mi(I.proje_al(c, r["proje_id"]), kim):
        return r, "musteri"
    raise I.bulunamadi()


def foto_ac(c, fid, acik: bool) -> dict:
    r = foto_satir(c, fid)
    if bool(r["musteriye_acik"]) != acik:
        c.execute("update uretim_foto set musteriye_acik=?, acik_z=? where id=?", (int(acik), V.simdi() if acik else None, fid))
    return foto_satir(c, fid)


def foto_sil(c, r: dict) -> None:
    c.execute("delete from uretim_foto where id=?", (r["id"],))
