"""Sipariş portalı: yedek firma.

Bir firma payını yetiştiremezse OSTİM açık kalan miktar için başka firmalara acil çağrı açar, "Yaparım" diyene payı
devreder. Devir tek işlemdir: kaynak firmanın payı küçülür, yeni firmanın payı açılır, ikisi de yalnız kendi tarafını
görür. Firma kimin yerine çağrıldığını ve eski fiyatı, müşteri ise devri hiç görmez.
"""
import math

from fastapi import HTTPException

import sp_ai
import sp_is as I
import sp_kapasite as K
import sp_uretim as U
import sp_veri as V

EPS = 1e-9
FIRMA_SINIR = 20              # bir çağrıdaki en çok firma
ONERI_N = 30


# ---------------- okuma yardımcıları ----------------
def _cagri(c, yid) -> tuple[dict, dict]:
    y = V.satir(c.execute("select y.*, k.ad kalem_ad, k.birim, k.malzeme, k.aciklama from yedek y join kalem k on k.id=y.kalem_id "
                          "where y.id=?", (yid,)).fetchone())
    if not y:
        raise I.bulunamadi()
    y["verilen"] = c.execute("select coalesce(sum(adet),0) from devir where yedek_id=?", (yid,)).fetchone()[0]
    return y, I.proje_al(c, y["proje_id"])


def _acik(y: dict, pr: dict) -> bool:
    return y["durum"] == "acik" and pr["durum"] == "uretimde"


def _acik_olmali(y: dict, pr: dict) -> None:
    if not _acik(y, pr):
        raise HTTPException(409, "Bu çağrı kapandı.")


def cagri_firmasi(c, ydid) -> tuple[dict, dict, dict]:
    yd = V.satir(c.execute("select * from yedek_davet where id=?", (ydid,)).fetchone())
    if not yd:
        raise I.bulunamadi()
    return (yd, *_cagri(c, yd["yedek_id"]))


def _kalan(c, y: dict) -> float:
    """Hâlâ devredilebilecek miktar: çağrıdan kalan, ama kaynak firmanın bitirmediğinden çok değil."""
    r = c.execute("select dk.atanan - coalesce(u.biten,0) from davet_kalem dk left join uretim u on u.davet_id=dk.davet_id "
                  "and u.kalem_id=dk.kalem_id where dk.davet_id=? and dk.kalem_id=?", (y["davet_id"], y["kalem_id"])).fetchone()
    return max(min(y["adet"] - y["verilen"], r[0] if r else 0), 0)


# ---------------- aday firmalar ----------------
def adaylar(did, kid, F: dict) -> dict:
    """Adaylar: aynı projede fazla adet teklif etmiş firmalar ve bu kaleme uyan öteki firmalar."""
    with V.baglan() as c:
        r = U.pay_al(c, did, kid)
        pr = I.proje_al(c, r["proje_id"])
        acik = r["atanan"] - r["biten"]
        if acik <= EPS:
            raise HTTPException(409, "Bu işin tamamı bitti; yedek gerekmiyor.")
        hesaplar, sahip = I.aktif_hesaplar(c), I.sahip_firma_anahtari(c, pr)
        cagrida = {x[0] for x in c.execute("select f.firma_anahtar from yedek_davet f join yedek y on y.id=f.yedek_id "
                                           "where y.davet_id=? and y.kalem_id=? and y.durum='acik'", (did, kid))}
        haric = cagrida | {r["firma_anahtar"], sahip}
        projede = [dict(x) for x in c.execute(
            "select d.firma_anahtar, d.firma_ad, dk.adet, dk.atanan, dk.birim_fiyat, dk.teslim from davet d "
            "join davet_kalem dk on dk.davet_id=d.id where d.proje_id=? and dk.kalem_id=? and d.durum='kabul' "
            "and dk.adet-dk.atanan>0 order by dk.birim_fiyat, dk.teslim, d.id", (pr["id"], kid))
            if x["firma_anahtar"] not in haric]
        musteri = U.musteri_tarihi(c, pr)["teslim"]
        eposta = {x["firma_anahtar"]: bool(I.firma_eposta(c, x["firma_anahtar"], F)) for x in projede}
    oneriler = [o for o in sp_ai.oneriler_hesapla(pr["id"], ONERI_N, kid)["oneriler"]
                if o["anahtar"] not in haric and o["anahtar"] not in {x["firma_anahtar"] for x in projede}]
    kalem = {"ad": r["kalem_ad"], "malzeme": r["malzeme"], "aciklama": r["kalem_aciklama"], "birim": r["birim"]}
    with V.baglan() as c:
        rozet = K.rozetler(c, [x["firma_anahtar"] for x in projede] + [o["anahtar"] for o in oneriler], [kalem])
    bugun = V.bugun_iso()

    def riskli(a):
        ls = (F.get(a) or {}).get("risk") or []
        return (1, ls[0].get("baslik") or "") if ls else (0, "")

    return {
        "davet_id": r["davet_id"], "kalem_id": r["kalem_id"], "kalem_ad": r["kalem_ad"], "birim": r["birim"],
        "kaynak_firma": r["firma_ad"], "atanan": r["atanan"], "biten": r["biten"], "acik": acik,
        "onerilen": _onerilen(r, acik, bugun), "eski_fiyat": r["birim_fiyat"], "para_birimi": pr["para_birimi"],
        "teslim": next((t for t in (r["soz"], musteri) if t and t > bugun), None) or V.gun_ekle(gun=14),
        "sebep": r["sorun"] or r["neden"],
        "projede": [{"firma_anahtar": x["firma_anahtar"], "firma_ad": x["firma_ad"], "bos_adet": x["adet"] - x["atanan"],
                     "birim_fiyat": x["birim_fiyat"], "teslim": x["teslim"],
                     "nedenler": [f"Bu projede {V.sayi_tr(x['adet'])} {r['birim']} teklif etmişti"],
                     "risk": riskli(x["firma_anahtar"])[0], "risk_not": riskli(x["firma_anahtar"])[1],
                     "hesap_var": x["firma_anahtar"] in hesaplar, "eposta_var": eposta[x["firma_anahtar"]],
                     "kapasite": rozet.get(x["firma_anahtar"])} for x in projede],
        "oneriler": [{"firma_anahtar": o["anahtar"], "firma_ad": o["ad"], "bos_adet": None, "birim_fiyat": None, "teslim": None,
                      "nedenler": o["nedenler"][:3], "risk": int(bool(o["risk"])), "risk_not": o["risk_not"],
                      "hesap_var": o["hesap_var"], "eposta_var": o["eposta_var"], "kapasite": rozet.get(o["anahtar"])}
                     for o in oneriler]}


def _onerilen(r: dict, acik: float, bugun: str) -> float:
    """Çağrı için önerilen miktar: firmanın söylediği, yoksa bu hızla sözüne yetişmeyecek kısım, yoksa kalanın hepsi."""
    if r["sorun_adet"] > EPS:
        return min(r["sorun_adet"], acik)
    if r["durum"] == "riskli" and r["soz"] and r["biten"] > EPS:
        gecen = max(1, U.gun_say(r["basla"], bugun))
        yetisen = r["biten"] / gecen * max(0, U.gun_say(bugun, r["soz"]))
        return min(max(math.ceil(acik - yetisen), 1), acik)
    return acik


# ---------------- çağrı açma, kapatma ----------------
def _firmalari_oku(c, ham, F: dict, pr: dict, kaynak_did) -> list[tuple[str, str]]:
    kaynak = c.execute("select firma_anahtar from davet where id=?", (kaynak_did,)).fetchone()[0]
    sahip, out = I.sahip_firma_anahtari(c, pr), {}
    for a in I.json_liste(ham, "Firma listesi okunamadı."):
        a = str(a or "").strip()
        f = F.get(a)
        if not f:
            raise HTTPException(400, "Seçilen firmalardan biri bulunamadı. Sayfayı yenileyip tekrar dene.")
        if a == kaynak:
            raise HTTPException(400, "İşi yetiştiremeyen firma kendine yedek olamaz.")
        if a == sahip:
            raise HTTPException(400, f"{f.get('ad') or a} bu projenin sahibi; yedek olarak çağrılamaz.")
        out[a] = f.get("ad") or a
    if not out:
        raise HTTPException(400, "En az bir firma seç.")
    I.hesap_gerek(c, list(out.items()))
    return list(out.items())


def _firmalari_yaz(c, yid: int, firmalar: list[tuple[str, str]]) -> list[int]:
    eklenen = []
    for a, ad in firmalar:
        cur = c.execute("insert or ignore into yedek_davet(yedek_id, firma_anahtar, firma_ad, olusturma) values (?,?,?,?)",
                        (yid, a, ad, V.simdi()))
        if cur.rowcount == 1:
            eklenen.append(cur.lastrowid)
    if c.execute("select count(*) from yedek_davet where yedek_id=?", (yid,)).fetchone()[0] > FIRMA_SINIR:
        raise HTTPException(400, f"Bir çağrıya en çok {FIRMA_SINIR} firma eklenebilir.")
    return eklenen


def cagri_ac(c, did, kid, adet, teslim, sebep, notu, firmalar, F: dict, acan: str) -> tuple[int, int, list[int]]:
    """Döner: (proje_id, çağrı id, yeni yedek_davet id'leri)."""
    r = U.pay_al(c, did, kid)
    pr = I.proje_al(c, r["proje_id"])
    acik = r["atanan"] - r["biten"]
    if acik <= EPS:
        raise HTTPException(409, "Bu işin tamamı bitti; yedek gerekmiyor.")
    if c.execute("select 1 from yedek where davet_id=? and kalem_id=? and durum='acik'", (did, kid)).fetchone():
        raise HTTPException(409, "Bu iş için açık bir çağrı zaten var. Ona firma ekleyebilirsin.")
    x = I.sayi_oku(adet)
    if x is None or not 0 < x <= acik + EPS:
        raise HTTPException(400, f"Yedek istenecek miktar en çok {V.sayi_tr(acik)} {r['birim']} olabilir.")
    t = V.iso_tarih(teslim)
    if not t or not V.bugun_iso() <= t <= V.gun_ekle(gun=730):
        raise HTTPException(400, "İstenen teslim tarihini seç (bugün ya da sonrası).")
    sebep = I.metin(sebep, 0, 300, "Sebep en çok 300 harf olmalı.", cok=True)
    notu = I.metin(notu, 0, 1000, "Firmalara not en çok 1000 harf olmalı.", cok=True)
    secilen = _firmalari_oku(c, firmalar, F, pr, did)
    simdi = V.simdi()
    yid = c.execute("insert into yedek(proje_id, davet_id, kalem_id, adet, teslim, sebep, notu, acan, olusturma) "
                    "values (?,?,?,?,?,?,?,?,?)", (pr["id"], did, kid, min(x, acik), t, sebep, notu, acan, simdi)).lastrowid
    eklenen = _firmalari_yaz(c, yid, secilen)
    U.kayit_ekle(c, pr["id"], did, kid, "yedek", "", "ostim", acan, adet=min(x, acik),
                 panel_metin=f"{V.sayi_tr(min(x, acik))} {r['birim']} için {len(eklenen)} firmaya yedek çağrısı gönderildi.")
    c.execute("update proje set guncelleme=? where id=?", (simdi, pr["id"]))
    return pr["id"], yid, eklenen


def firma_ekle(c, yid, firmalar, F: dict, yapan: str) -> tuple[int, list[int]]:
    y, pr = _cagri(c, yid)
    _acik_olmali(y, pr)
    eklenen = _firmalari_yaz(c, yid, _firmalari_oku(c, firmalar, F, pr, y["davet_id"]))
    if not eklenen:
        raise HTTPException(400, "Seçtiğin firmalar zaten bu çağrıda.")
    U.kayit_ekle(c, pr["id"], y["davet_id"], y["kalem_id"], "yedek", "", "ostim", yapan,
                 panel_metin=f"Yedek çağrısına {len(eklenen)} firma daha eklendi.")
    return pr["id"], eklenen


def _cagriyi_bitir(c, y: dict, durum: str) -> list[int]:
    """Çağrıyı kapatır; işi almayan ve "Yapamam" dememiş firmaların yedek_davet id'lerini döner."""
    ls = [r[0] for r in c.execute("select id from yedek_davet where yedek_id=? and durum in ('bekliyor','var')", (y["id"],))]
    c.execute("update yedek_davet set durum='secilmedi' where yedek_id=? and durum in ('bekliyor','var')", (y["id"],))
    c.execute("update yedek set durum=?, kapanma=? where id=?", (durum, V.simdi(), y["id"]))
    return ls


def kapat(c, yid, yapan: str) -> tuple[int, list[int]]:
    y, pr = _cagri(c, yid)
    if y["durum"] != "acik":
        raise HTTPException(409, "Bu çağrı zaten kapalı.")
    ls = _cagriyi_bitir(c, y, "kapandi" if y["verilen"] > EPS else "iptal")
    U.kayit_ekle(c, pr["id"], y["davet_id"], y["kalem_id"], "yedek", "", "ostim", yapan, panel_metin="Yedek çağrısı kapatıldı.")
    return pr["id"], ls


def proje_kapandi(c, pid) -> None:
    """Proje üretimden çıkınca açık çağrılar kapanır."""
    for r in c.execute("select * from yedek where proje_id=? and durum='acik'", (pid,)).fetchall():
        _cagriyi_bitir(c, dict(r), "iptal")


# ---------------- firma cevabı ve devir ----------------
def cevap(c, yd: dict, y: dict, pr: dict, karar, adet, fiyat, teslim, notu, giren: str) -> None:
    _acik_olmali(y, pr)
    if yd["durum"] == "secildi":
        raise HTTPException(409, "Bu iş firmaya verildi; cevap değiştirilemez.")
    kalan, karar = _kalan(c, y), I.tek_satir(karar)
    if kalan <= EPS:
        raise HTTPException(409, "Bu iş için artık yedek gerekmiyor.")
    notu = I.metin(notu, 0, 500, "Not en çok 500 harf olmalı.", cok=True)
    if karar == "var":
        x = I.sayi_oku(adet)
        if x is None or not 0 < x <= kalan + EPS:
            raise HTTPException(400, f"Miktar en çok {V.sayi_tr(kalan)} {y['birim']} olabilir.")
        f = I.sayi_oku(fiyat)
        if f is None or not 0 < f <= 1e9:
            raise HTTPException(400, "Birim fiyatı yaz.")
        t = V.iso_tarih(teslim)
        if not t or not V.bugun_iso() <= t <= V.gun_ekle(gun=730):
            raise HTTPException(400, "Teslim tarihini seç (bugün ya da sonrası).")
        deger = ("var", min(x, kalan), f, t)
    elif karar == "yok":
        deger = ("yok", None, None, None)
    else:
        raise HTTPException(400, "“Yaparım” ya da “Yapamam” seç.")
    c.execute("update yedek_davet set durum=?, adet=?, birim_fiyat=?, teslim=?, notu=?, cevap_giren=?, cevap_tarih=? where id=?",
              (*deger, notu, giren, V.simdi(), yd["id"]))


def sec(c, yd: dict, y: dict, pr: dict, adet, yapan: str) -> dict:
    """Payı yedek firmaya devreder. Döner: {hedef_did, kaynak_did, adet, kaynak_kalan, kapanan, yeni_is}."""
    _acik_olmali(y, pr)
    if yd["durum"] != "var":
        raise HTTPException(409, "Bu firma “Yaparım” demedi; iş verilemez.")
    if yd["teslim"] < V.bugun_iso():
        raise HTTPException(409, "Firmanın verdiği teslim tarihi geçti; yeni bir tarih iste.")
    pid, kid, birim, n, simdi = pr["id"], y["kalem_id"], y["birim"], V.sayi_tr, V.simdi()
    kaynak = U.pay_al(c, y["davet_id"], kid)
    en_cok = min(yd["adet"], _kalan(c, y))
    if en_cok <= EPS:
        raise HTTPException(409, "Devredilecek miktar kalmadı; kaynak firma işi bitirmiş.")
    x = I.sayi_oku(adet) if str(adet or "").strip() else en_cok
    if x is None or not 0 < x <= en_cok + EPS:
        raise HTTPException(400, f"Bu firmaya en çok {n(en_cok)} {birim} verilebilir.")
    x = min(x, en_cok)

    # kaynak firmanın payı küçülür
    yeni_kaynak = max(kaynak["atanan"] - x, 0)
    yeni_kaynak = 0 if yeni_kaynak <= EPS else yeni_kaynak
    c.execute("update davet_kalem set atanan=? where davet_id=? and kalem_id=?", (yeni_kaynak, y["davet_id"], kid))
    if kaynak["sorun_adet"] > EPS:
        kalan_sorun = min(kaynak["sorun_adet"] - x, yeni_kaynak - kaynak["biten"])
        acik_sorun = kalan_sorun > EPS
        U.uretim_yaz(c, y["davet_id"], kid, sorun_adet=kalan_sorun if acik_sorun else None,
                     sorun=kaynak["sorun"] if acik_sorun else "", sorun_z=kaynak["sorun_z"] if acik_sorun else None)
    if 0 < yeni_kaynak <= kaynak["biten"] + EPS and not kaynak["hazir_z"]:
        U.uretim_yaz(c, y["davet_id"], kid, hazir_z=simdi)

    # yeni firmanın payı açılır ya da büyür
    d = V.satir(c.execute("select * from davet where proje_id=? and firma_anahtar=?", (pid, yd["firma_anahtar"])).fetchone())
    if d:
        hedef = d["id"]
        if d["durum"] != "kabul":
            c.execute("update davet_kalem set atanan=0 where davet_id=?", (hedef,))
            c.execute("delete from davet_sonra where davet_id=?", (hedef,))
            c.execute("update davet set durum='kabul', cevap_tarih=?, cevap_giren=? where id=?",
                      (yd["cevap_tarih"], yd["cevap_giren"], hedef))
    else:
        hedef = c.execute("insert into davet(proje_id, firma_anahtar, firma_ad, durum, davet_eden, cevap_giren, olusturma, "
                          "cevap_tarih) values (?,?,?,'kabul',?,?,?,?)",
                          (pid, yd["firma_anahtar"], yd["firma_ad"], yapan, yd["cevap_giren"], yd["olusturma"],
                           yd["cevap_tarih"])).lastrowid
    dk = c.execute("select * from davet_kalem where davet_id=? and kalem_id=?", (hedef, kid)).fetchone()
    eski = dk["atanan"] if dk else 0
    toplam = eski + x
    if eski > EPS and dk["birim_fiyat"] is not None:        # firmanın zaten payı var: ortalama fiyat, geç olan tarih
        fiyat, teslim = round((eski * dk["birim_fiyat"] + x * yd["birim_fiyat"]) / toplam, 4), max(dk["teslim"] or "", yd["teslim"])
    else:
        fiyat, teslim = yd["birim_fiyat"], yd["teslim"]
    c.execute("insert into davet_kalem(davet_id, kalem_id, adet, birim_fiyat, teslim, atanan) values (?,?,?,?,?,?) "
              "on conflict(davet_id, kalem_id) do update set adet=max(coalesce(adet,0), excluded.atanan), "
              "birim_fiyat=excluded.birim_fiyat, teslim=excluded.teslim, atanan=excluded.atanan",
              (hedef, kid, toplam, fiyat, teslim, toplam))
    sifirla = {} if eski > EPS else {"basladi_z": None, "sevk_z": None, "teslim_z": None, "tahmini": None, "takip": "",
                                     "sorun_adet": None, "sorun": "", "sorun_z": None}      # eski, bitmiş bir payın izi kalmasın
    U.uretim_yaz(c, hedef, kid, hazir_z=None, guncelleme=simdi, **sifirla)

    c.execute("insert into devir(proje_id, kalem_id, kaynak_davet_id, hedef_davet_id, yedek_id, adet, eski_fiyat, yeni_fiyat, "
              "teslim, yapan, olusturma) values (?,?,?,?,?,?,?,?,?,?,?)",
              (pid, kid, y["davet_id"], hedef, y["id"], x, kaynak["birim_fiyat"], yd["birim_fiyat"], yd["teslim"], yapan, simdi))
    miktar = f"{n(x)} {birim}"
    U.kayit_ekle(c, pid, y["davet_id"], kid, "devir_cikti",
                 f"{miktar} OSTİM tarafından başka bir firmaya verildi. "
                 + (f"Sizde kalan {n(yeni_kaynak)} {birim}." if yeni_kaynak else "Bu işte payınız kalmadı."), "ostim", yapan, adet=x,
                 panel_metin=f"{miktar} {yd['firma_ad']} firmasına devredildi. "
                             + (f"Kalan pay {n(yeni_kaynak)} {birim}." if yeni_kaynak else "Bu firmada pay kalmadı."))
    U.kayit_ekle(c, pid, hedef, kid, "devir_girdi", f"{miktar} size verildi. Teslim {V.tarih_tr(yd['teslim'])}.", "ostim", yapan,
                 adet=x, panel_metin=f"{miktar} {kaynak['firma_ad']} firmasından devralındı. Teslim {V.tarih_tr(yd['teslim'])}.")
    c.execute("update yedek_davet set durum='secildi', verilen=? where id=?", (x, yd["id"]))
    c.execute("update proje set guncelleme=? where id=?", (simdi, pid))
    y["verilen"] += x
    kapanan = _cagriyi_bitir(c, y, "kapandi") if _kalan(c, y) <= EPS else []
    return {"hedef_did": hedef, "kaynak_did": y["davet_id"], "kalem_id": kid, "adet": x, "kaynak_kalan": yeni_kaynak,
            "kapanan": kapanan, "teslim": yd["teslim"], "birim_fiyat": yd["birim_fiyat"], "firma_anahtar": yd["firma_anahtar"]}


# ---------------- görünümler ----------------
def panel_listesi(c, pr: dict) -> list[dict]:
    """Projenin yedek çağrıları: açık olanlar önce, sonra yeniler."""
    cagrilar = [dict(r) for r in c.execute(
        "select y.*, k.ad kalem_ad, k.birim, k.malzeme, k.aciklama, d.firma_ad kaynak_firma, dk.birim_fiyat eski_fiyat, "
        "coalesce((select sum(v.adet) from devir v where v.yedek_id=y.id),0) verilen from yedek y join kalem k on k.id=y.kalem_id "
        "join davet d on d.id=y.davet_id left join davet_kalem dk on dk.davet_id=y.davet_id and dk.kalem_id=y.kalem_id "
        "where y.proje_id=? order by y.durum!='acik', y.id desc", (pr["id"],))]
    if not cagrilar:
        return []
    firmalar: dict[int, list] = {}
    for r in c.execute("select f.* from yedek_davet f join yedek y on y.id=f.yedek_id where y.proje_id=? order by f.id",
                       (pr["id"],)):
        firmalar.setdefault(r["yedek_id"], []).append(dict(r))
    hesaplar, sira = I.aktif_hesaplar(c), U.siralar(c, pr["id"])
    yuklu = K.yukle(c, {f["firma_anahtar"] for y in cagrilar if y["durum"] == "acik" for f in firmalar.get(y["id"], ())}) \
        if any(y["durum"] == "acik" for y in cagrilar) else {}
    onem = {"secildi": 0, "var": 1, "bekliyor": 2, "yok": 3, "secilmedi": 4}
    out = []
    for y in cagrilar:
        acik, kalem, ls = _acik(y, pr), [{**y, "ad": y["kalem_ad"]}], []
        for f in sorted(firmalar.get(y["id"], ()), key=lambda f: (onem.get(f["durum"], 9), f["birim_fiyat"] or 0, f["id"])):
            adet = f["verilen"] or f["adet"]
            ls.append({"id": f["id"], "firma_anahtar": f["firma_anahtar"], "firma_ad": f["firma_ad"], "durum": f["durum"],
                       "adet": f["adet"], "verilen": f["verilen"], "birim_fiyat": f["birim_fiyat"], "teslim": f["teslim"],
                       "notu": f["notu"], "cevap_giren": f["cevap_giren"], "cevap_tarih": f["cevap_tarih"],
                       "fark": round((f["birim_fiyat"] - y["eski_fiyat"]) * adet, 2)
                       if adet and f["birim_fiyat"] is not None and y["eski_fiyat"] is not None else None,
                       "yetisir": f["teslim"] <= y["teslim"] if f["teslim"] else None,
                       "hesap_var": f["firma_anahtar"] in hesaplar,
                       "kapasite": K.rozet(yuklu.get(f["firma_anahtar"]), kalem) if acik else None})
        out.append({"id": y["id"], "davet_id": y["davet_id"], "kalem_id": y["kalem_id"], "kalem_ad": y["kalem_ad"],
                    "birim": y["birim"], "kaynak_firma": y["kaynak_firma"], "sira": sira.get(y["davet_id"], 0), "adet": y["adet"],
                    "kalan": _kalan(c, y) if acik else 0, "teslim": y["teslim"], "sebep": y["sebep"], "notu": y["notu"],
                    "durum": y["durum"] if acik or y["durum"] != "acik" else "kapandi", "acan": y["acan"],
                    "olusturma": y["olusturma"], "eski_fiyat": y["eski_fiyat"], "para_birimi": pr["para_birimi"], "firmalar": ls})
    return out


def firma_gorunumu(c, yd: dict, y: dict, pr: dict, kim: dict) -> dict:
    """YedekF: kaynak firma, sebep ve eski fiyat firmaya gitmez."""
    if yd["firma_anahtar"] != kim["firma_anahtar"]:
        raise I.bulunamadi()
    acik = _acik(y, pr) and yd["durum"] in ("bekliyor", "var", "yok")
    kalan = _kalan(c, y) if acik else 0
    acik = acik and kalan > EPS
    dosya_gorur = acik or yd["durum"] == "secildi"
    hedef = c.execute("select id from davet where proje_id=? and firma_anahtar=? and durum='kabul'",
                      (pr["id"], yd["firma_anahtar"])).fetchone() if yd["durum"] == "secildi" else None
    uyum = None
    if acik:
        uyum = K.uyum(K.firma(c, yd["firma_anahtar"]),
                      [{"id": y["kalem_id"], "ad": y["kalem_ad"], "malzeme": y["malzeme"], "aciklama": y["aciklama"],
                        "birim": y["birim"], "miktar": kalan}], y["teslim"])
    return {"id": yd["id"], "durum": yd["durum"], "acik": acik, "proje": {"id": pr["id"], "kod": pr["kod"], "baslik": pr["baslik"]},
            "kalem_ad": y["kalem_ad"], "malzeme": y["malzeme"], "aciklama": y["aciklama"], "birim": y["birim"],
            "adet": kalan if acik else y["adet"], "teslim": y["teslim"], "notu": y["notu"], "olusturma": yd["olusturma"],
            "cevap": {"adet": yd["adet"], "birim_fiyat": yd["birim_fiyat"], "teslim": yd["teslim"], "notu": yd["notu"]}
            if yd["cevap_tarih"] else None,
            "verilen": yd["verilen"], "para_birimi": pr["para_birimi"],
            "dosyalar": [I.dosya_nesne(r, panel=False) for r in c.execute(
                "select * from dosya where proje_id=? and firmaya_acik=1 order by id", (pr["id"],))] if dosya_gorur else [],
            "kapasite": uyum, "davet_id": hedef[0] if hedef else None}


def firma_listesi(c, kim: dict) -> list[dict]:
    """Cevap bekleyen açık çağrılar önce; kapananların son 20'si."""
    ls = [firma_gorunumu(c, *cagri_firmasi(c, r[0]), kim) for r in c.execute(
        "select id from yedek_davet where firma_anahtar=? order by id desc limit 60", (kim["firma_anahtar"],)).fetchall()]
    ls.sort(key=lambda x: (not x["acik"], x["durum"] != "bekliyor", x["teslim"] if x["acik"] else "", -x["id"]))
    acik = [x for x in ls if x["acik"]]
    return acik + [x for x in ls if not x["acik"]][:20]


def bekleyen_say(c, anahtar: str) -> int:
    return c.execute("select count(*) from yedek_davet f join yedek y on y.id=f.yedek_id join proje p on p.id=y.proje_id "
                     "where f.firma_anahtar=? and f.durum='bekliyor' and y.durum='acik' and p.durum='uretimde'",
                     (anahtar,)).fetchone()[0]


def dosya_gorebilir(c, pid, anahtar: str) -> bool:
    """Çağrıya cevap verebilen ya da işi alan firma projenin firmalara açık dosyalarını görebilir."""
    return bool(c.execute("select 1 from yedek_davet f join yedek y on y.id=f.yedek_id where y.proje_id=? and f.firma_anahtar=? "
                          "and (f.durum='secildi' or (f.durum in ('bekliyor','var','yok') and y.durum='acik'))",
                          (pid, anahtar)).fetchone())
