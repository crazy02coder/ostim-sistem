"""Küme adayları: bir kümenin işine benzeyen ama kümede olmayan firmalar.

İki kaynak: (1) kayıtlı OSTİM firmaları, vektör benzerliği ve ortak iş alanlarıyla; (2) internette bulunan, kaydımızda
olmayan firmalar (arama motoru + firmanın kendi sitesi). Her adayın nedeni yazılır. Kimseye mesaj gitmez: davet metnini
hazırlar, göndermek ve sonucu işaretlemek OSTİM çalışanının işidir. Kayıt: data/aday.db.
"""
import json
import math
import re
import sqlite3
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from fastapi import APIRouter, Depends, Form, HTTPException, Request

M = None
_HESAP: dict = {}          # (index version, member count) -> {cluster: [candidates]}
_HESAP_KILIT = threading.Lock()
_TARAMA: dict = {}         # cluster -> {"durum", "adim", "bulunan"}; one web scan at a time
_TARAMA_KILIT = threading.Lock()
DURUMLAR = ("", "davet", "sonra", "uygun_degil", "uye_oldu")
ADAY_N = 40
# e5 vectors sit in a narrow range; after removing the common mean, unrelated firms score around 0
ESIK = 0.30


def kur(ana):
    global M
    M = ana


def _giris(request: Request):
    return M.panel_auth(request)


router = APIRouter(prefix="/api/panel/kume-aday", dependencies=[Depends(_giris)])


def _db():
    yol = M.VERI / "aday.db"
    c = sqlite3.connect(yol, timeout=20)
    c.row_factory = sqlite3.Row
    c.executescript("""
    create table if not exists isaret(kume text, anahtar text, durum text, notu text, kim text, zaman real, primary key(kume, anahtar));
    create table if not exists dis(kume text, site text, ad text, veri text, puan real, bulundu real, primary key(kume, site));
    """)
    return c


# ======================= kayıtlı firmalar =======================
def _vektorler():
    v, k = M._vektor._yukle("firma", "firma.json")
    if v is None:
        return None, {}, None
    v = v.astype(np.float32)
    ort = v.mean(0)
    v = v - ort
    v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return v, {a: i for i, a in enumerate(k)}, ort


def _ayirt(uyeler: list, hepsi: list, alan: str) -> dict:
    """Terms clearly more common in the cluster than overall: {term: lift}."""
    say, gen = {}, {}
    for f in uyeler:
        for x in f[alan]:
            say[x] = say.get(x, 0) + 1
    for f in hepsi:
        for x in f[alan]:
            gen[x] = gen.get(x, 0) + 1
    nu, nh = max(1, len(uyeler)), max(1, len(hepsi))
    return {x: (n / nu) / (gen[x] / nh) for x, n in say.items() if n >= 3 and n / nu >= 0.04 and (n / nu) / (gen[x] / nh) >= 1.8}


def _sirali(terimler: list, kaldirac: dict) -> list:
    return sorted((x for x in terimler if x in kaldirac), key=lambda x: -kaldirac[x])


def _guc(ortak: list, kaldirac: dict) -> float:
    """0-1: how much of the cluster's most telling work the firm shares. A term every firm has (R&D) weighs little."""
    tavan = sum(sorted((math.log2(x) for x in kaldirac.values()), reverse=True)[:3])
    return min(1.0, sum(math.log2(kaldirac[x]) for x in ortak) / tavan) if tavan else 0.0


def _iz(f: dict) -> set:
    """Marks that say two records are the same firm: its site, or its own first word (not a generic trade word)."""
    out = set()
    if f["web"]:
        h = M._arama._host(M._firma.site_kok(f["web"]))
        if h and not M._arama._dizin_mi(h):
            out.add(h)
    kel = [k for k in re.findall(r"[a-z0-9]+", M._arama._katla(f["ad"]))]
    if kel and len(kel[0]) >= 5 and kel[0] not in M._arama.GENEL and kel[0] not in _GENEL_AD:
        out.add("ad:" + kel[0])
    return out


_GENEL_AD = {"anadolu", "ankara", "baskent", "yildiz", "yilmaz", "ozdemir", "demir", "kaya", "celik", "turkuaz", "modern", "teknik", "guven",
             "gunes", "ozturk", "aydin", "arslan", "aslan", "mehmet", "mustafa", "ahmet", "murat", "atlas", "ideal", "oztek", "global",
             "universal", "ozgur", "birlik", "dogan", "sahin", "kardesler", "emniyet", "yeni", "genel", "buyuk", "merkez"}


def _hesapla(kod: str) -> list[dict]:
    F = M._index()
    anahtar = (id(F), kod, M._vektor._dizin.get("firma", {}).get("zaman"))
    if anahtar in _HESAP:
        return _HESAP[anahtar]
    with _HESAP_KILIT:
        if anahtar in _HESAP:
            return _HESAP[anahtar]
        v, sira, _ = _vektorler()
        hepsi = list(F.values())
        uye = [f for f in hepsi if kod in f["kumeler"]]
        yet, sek = _ayirt(uye, hepsi, "yetenekler"), _ayirt(uye, hepsi, "sektorler")
        # only members with a real description teach the cluster's vector
        dolu = [f for f in uye if f["anahtar"] in sira and (f["yetenekler"] or f["alanlar"] or len(f["aciklama"]) > 60)]
        U = v[[sira[f["anahtar"]] for f in dolu]] if v is not None and dolu else None
        out = []
        uye_iz = {x for f in uye for x in _iz(f)}
        for f in hepsi:
            if kod in f["kumeler"] or uye_iz & _iz(f) or not (f["yetenekler"] or f["sektorler"] or len(f["aciklama"]) > 60):
                continue
            oy, os_ = _sirali(f["yetenekler"], yet), _sirali(f["sektorler"], sek)
            if not oy and not os_:
                continue
            benzer, puan_v = [], 0.0
            if U is not None and f["anahtar"] in sira:
                s = U @ v[sira[f["anahtar"]]]
                ust = np.argsort(-s)[:5]
                puan_v = float(s[ust].mean())
                benzer = [dolu[i]["ad"] for i in ust[:3]]
            if puan_v < ESIK:
                continue
            puan = 0.6 * puan_v + 0.4 * max(_guc(oy, yet), 0.7 * _guc(os_, sek))
            if len(f["aciklama"]) < 60 and not f["yetenekler"]:
                puan -= 0.12                       # little is known about the firm
            out.append({**M._kisa(f), "puan": puan, "ortak": oy[:4] + os_[:3], "benzer": benzer,
                        "aciklama": (f["aciklama"] or "")[:260], "tur": "ostim"})
        out.sort(key=lambda x: -x["puan"])
        for k in [k for k in _HESAP if k[1] == kod or k[0] != id(F)]:
            _HESAP.pop(k, None)
        _HESAP[anahtar] = out
        return out


def _yuzde(p: float) -> int:
    return max(1, min(99, round(p * 100)))


def _neden(a: dict) -> list[str]:
    n = []
    if a.get("ortak"):
        n.append("Kümenin işleriyle ortak: " + ", ".join(a["ortak"]))
    if a.get("benzer"):
        n.append("İşi en çok benzeyen üyeler: " + ", ".join(a["benzer"]))
    if a.get("sertifikalar"):
        n.append("Sertifika: " + ", ".join(a["sertifikalar"][:4]))
    if a.get("risk"):
        n.append("Dikkat: adına konkordato ya da iflas ilanı eşleşmiş, davetten önce bakın")
    if a.get("kumeler"):
        n.append("Başka kümede üye: " + ", ".join(M.KUME_KISA.get(k, k) for k in a["kumeler"]))
    return n


# ======================= internetteki firmalar =======================
SORGU_N = 6            # searches per scan; keeps the free quota
SITE_N = 14            # sites read per scan
_FIRMA_DEGIL = re.compile(r"haber|gazete|dergi|blog|forum|wiki|sozluk|dernek|federasyon|kume(lenme)?|universite|belediye|\bosb\b|sanayi odasi|"
                          r"fuar|expo|teknopark|teknokent|holding|rehber|katalog|ilan|kariyer|nedir|liste(si)?\b|en iyi|firmalari\b", re.I)


def _sorgular(kod: str) -> list[str]:
    with M._kume_db() as c:
        alan = [r[0] for r in c.execute("select alan from firma_alan where kume=? group by alan order by count(*) desc limit 12", (kod,))]
    if not alan:
        uye = [f for f in M._index().values() if kod in f["kumeler"]]
        alan = [x for x, _ in sorted(_ayirt(uye, list(M._index().values()), "yetenekler").items(), key=lambda t: -t[1])]
    # rotate so that every scan asks about other areas
    with _db() as c:
        tur = c.execute("select count(*) from dis where kume=?", (kod,)).fetchone()[0]
    kay = (tur // 3) % max(1, len(alan)) if alan else 0
    sec = (alan[kay:] + alan[:kay])[:SORGU_N]
    kisa = M.KUME_KISA.get(kod, "")
    yer = "Türkiye" if kod == "arus" else "Ankara"
    return [f"{a} {kisa} üreticisi firma {yer}" for a in sec]


def _site_adi(host: str, org: dict, baslik: str) -> str:
    """Firm name from the site: structured data first, else the part of the page title that resembles the domain."""
    kok = re.sub(r"[^a-z0-9]", "", host.split(".")[0])
    parca = [x for t in (str(org.get("ad") or ""), baslik or "") for x in re.split(r"\s*[|·–—:]\s*|\s-\s", t)]
    parca = [" ".join(x.split()) for x in parca if x and x.strip()]
    for x in parca:
        kel = [k for k in re.findall(r"[a-z0-9]+", M._arama._katla(x)) if len(k) >= 3]
        if kel and len(x) <= 90 and any(k in kok or (len(kok) >= 4 and kok in k) for k in kel):
            return x
    return host.split(".")[0].capitalize()


def _dis_tara(kod: str):
    d = _TARAMA[kod]
    try:
        A, W = M._arama, M._firma
        F = M._index()
        bilinen = {A._host(W.site_kok(f["web"])) for f in F.values() if f["web"]}
        with _db() as c:
            bilinen |= {A._host(r[0]) for r in c.execute("select site from dis where kume=?", (kod,))}
        v, sira, ort = _vektorler()
        uye = [f for f in F.values() if kod in f["kumeler"]]
        hepsi = list(F.values())
        yet = _ayirt(uye, hepsi, "yetenekler")
        dolu = [f for f in uye if f["anahtar"] in sira and (f["yetenekler"] or f["alanlar"] or len(f["aciklama"]) > 60)]
        U = v[[sira[f["anahtar"]] for f in dolu]] if v is not None and dolu else None
        siteler = {}
        for i, q in enumerate(_sorgular(kod), 1):
            d["adim"] = f"Arama {i}/{SORGU_N}: {q}"
            try:
                r = A.ara(q)
            except A.AramaYok:
                raise
            except Exception as e:
                print("küme adayı araması:", type(e).__name__, e)
                continue
            for s in r.get("sonuclar") or []:
                h = A._host(s["url"])
                if not h or h in bilinen or h in siteler or A._dizin_mi(h) or _FIRMA_DEGIL.search(A._katla(h + " " + s["baslik"])):
                    continue
                siteler[h] = s
        def oku(h):
            try:
                return W.web_cek(h)
            except Exception as e:
                print("küme adayı sitesi:", h, type(e).__name__, e)
                return {}

        okunacak = list(siteler.items())[:SITE_N]
        d["adim"] = f"{len(okunacak)} firma sitesi okunuyor"
        with ThreadPoolExecutor(4) as hv:              # different hosts, so each site still gets one request at a time
            profiller = list(hv.map(oku, [h for h, _ in okunacak]))
        for (h, s), p in zip(okunacak, profiller):
            if p.get("durum") != "ok" or (p.get("kelime") or 0) < 60:
                continue
            tel = p.get("telefonlar") or []
            if not h.endswith(".tr") and not any(str(t).replace(" ", "").startswith(("+90", "0")) for t in tel):
                continue                               # foreign company
            org = p.get("yapisal") or {}
            ad = _site_adi(h, org, p.get("baslik") or s["baslik"])
            if ad and M._kume.anahtar(ad) in F:
                continue
            yetenek = [y["ad"] for y in p.get("yetenekler") or []]
            ortak = _sirali(yetenek, yet)
            metin = f"{', '.join(yetenek)}. {(p.get('aciklama') or '')[:300]} {(p.get('hakkinda') or '')[:500]}"
            g = M._vektor.gom([metin], "belge")
            benzer, pv = [], 0.0
            if g is not None and U is not None:
                x = g[0] - ort
                x /= max(float(np.linalg.norm(x)), 1e-9)
                sk = U @ x
                ust = np.argsort(-sk)[:5]
                pv, benzer = float(sk[ust].mean()), [dolu[j]["ad"] for j in ust[:3]]
            if pv < ESIK or _guc(ortak, yet) < 0.2:
                continue
            puan = 0.6 * pv + 0.4 * _guc(ortak, yet)
            veri = {"ortak": ortak[:5], "benzer": benzer, "aciklama": (p.get("aciklama") or p.get("hakkinda") or "")[:260],
                    "telefon": next(iter(p.get("telefonlar") or []), ""), "eposta": next(iter(p.get("epostalar") or []), ""),
                    "adres": str(p.get("adres") or org.get("adres") or "")[:200], "sertifikalar": (p.get("sertifikalar") or [])[:4]}
            with _db() as c:
                c.execute("insert or replace into dis values (?,?,?,?,?,?)",
                          (kod, W.site_kok(h), ad or h, json.dumps(veri, ensure_ascii=False), puan, time.time()))
            d["bulunan"] += 1
        d.update(durum="bitti", adim=f"{len(siteler)} yeni site bulundu, {d['bulunan']} tanesi kümenin işine uyuyor.")
    except Exception as e:
        traceback.print_exc()
        d.update(durum="hata", adim=f"Tarama tamamlanamadı: {e}"[:240])


# ======================= uçlar =======================
@router.get("")
def adaylar(kume: str = "ossa"):
    with M._kume_db() as c:
        ks = [dict(r) for r in c.execute("select kod, ad, site, firma_sayisi from kumeler order by firma_sayisi desc")]
    if not any(k["kod"] == kume for k in ks):
        raise HTTPException(404, "Küme bulunamadı.")
    with _db() as c:
        isaret = {r["anahtar"]: dict(r) for r in c.execute("select * from isaret where kume=?", (kume,))}
        dis = [dict(r) for r in c.execute("select * from dis where kume=? order by puan desc", (kume,))]
    hepsi = _hesapla(kume)
    F = M._index()
    l = [a for i, a in enumerate(hepsi) if i < ADAY_N or a["anahtar"] in isaret]
    out = [{**a, "puan": _yuzde(a["puan"]), "neden": _neden(a)} for a in l]
    for r in dis:
        v = json.loads(r["veri"])
        a = {"anahtar": "site:" + r["site"], "ad": r["ad"], "web": r["site"], "tur": "dis", "puan": _yuzde(r["puan"]), "bulundu": r["bulundu"], **v}
        out.append({**a, "neden": _neden(a)})
    for a in out:
        i = isaret.get(a["anahtar"]) or {}
        a.update(durum=i.get("durum") or "", notu=i.get("notu") or "", kim=i.get("kim") or "", zaman=i.get("zaman"))
    for an, i in isaret.items():              # invited firm has joined since: no longer a candidate, still shown as a result
        f = F.get(an)
        if f and kume in f["kumeler"] and i["durum"] == "davet":
            out.append({**M._kisa(f), "puan": 100, "neden": ["Davetten sonra kümeye üye oldu"], "tur": "ostim", "durum": "uye_oldu",
                        "notu": i["notu"] or "", "kim": i["kim"], "zaman": i["zaman"], "aciklama": ""})
    return {"kumeler": ks, "kume": kume, "adaylar": out, "toplam": len(hepsi), "tarama": _TARAMA.get(kume)}


@router.post("/isaret")
def isaretle(kume: str = Form(...), anahtar: str = Form(...), durum: str = Form(""), notu: str = Form(""), u: dict = Depends(_giris)):
    if durum not in DURUMLAR or kume not in M.KUME_KISA or len(anahtar) > 300:
        raise HTTPException(400, "Geçersiz işaret.")
    with _db() as c:
        c.execute("insert into isaret values (?,?,?,?,?,?) on conflict(kume, anahtar) do update set durum=excluded.durum, notu=excluded.notu, "
                  "kim=excluded.kim, zaman=excluded.zaman", (kume, anahtar, durum, " ".join(notu.split())[:500], u["ad"], time.time()))
    return {"ok": True}


@router.post("/internet")
def internet_tara(kume: str = Form(...)):
    if kume not in M.KUME_KISA:
        raise HTTPException(404, "Küme bulunamadı.")
    with _TARAMA_KILIT:
        if any(t["durum"] == "calisiyor" for t in _TARAMA.values()):
            raise HTTPException(409, "Şu an bir internet taraması sürüyor. Bitince yenisini başlatabilirsin.")
        _TARAMA[kume] = {"durum": "calisiyor", "adim": "Başlıyor", "bulunan": 0}
    threading.Thread(target=_dis_tara, args=(kume,), daemon=True).start()
    return _TARAMA[kume]


@router.get("/durum")
def tarama_durum(kume: str):
    return _TARAMA.get(kume) or {"durum": "", "adim": "", "bulunan": 0}


@router.get("/davet")
def davet_metni(kume: str, anahtar: str):
    """Gönderilmeye hazır davet metni. Göndermez."""
    with M._kume_db() as c:
        k = c.execute("select ad, site from kumeler where kod=?", (kume,)).fetchone()
    if not k:
        raise HTTPException(404, "Küme bulunamadı.")
    if anahtar.startswith("site:"):
        with _db() as c:
            r = c.execute("select ad, veri from dis where kume=? and site=?", (kume, anahtar[5:])).fetchone()
        if not r:
            raise HTTPException(404, "Aday bulunamadı.")
        a = {"ad": r["ad"], **json.loads(r["veri"])}
    else:
        a = next((x for x in _hesapla(kume) if x["anahtar"] == anahtar), None)
        if not a:
            raise HTTPException(404, "Aday bulunamadı.")
    is_ = ", ".join(a.get("ortak") or [])
    with M._kume_db() as c:
        uye = c.execute("select count(*) from kume_firma where kume=?", (kume,)).fetchone()[0]
    metin = (f"Sayın {a['ad']} yetkilisi,\n\n"
             f"{k['ad']}, bu alanda çalışan {str(uye) + ' firmayı' if uye else 'firmaları'} bir araya getiriyor."
             + (f" Firmanızın {is_} alanındaki çalışmaları kümemizin işleriyle örtüşüyor." if is_ else " Firmanızın çalışmaları kümemizin işleriyle örtüşüyor.")
             + "\n\nSizi de kümemizde görmek isteriz. Üyelik koşullarını ve kümenin çalışmalarını anlatmak için kısa bir görüşme yapabiliriz.\n\n"
             f"Küme hakkında bilgi: {k['site']}\n\nSaygılarımızla,\n{k['ad']}")
    return {"konu": f"{k['ad']} üyelik daveti", "metin": metin, "eposta": a.get("eposta") or "", "telefon": a.get("telefon") or ""}
