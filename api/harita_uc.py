"""Firma penceresindeki harita: yol tarifi (sunucudaki OSRM), yakındaki firmalar ve sevkiyat rotası.

OSRM yalnız 127.0.0.1'de dinler (araba 5000, yürüme 5001, bisiklet 5002; kurulu olmayan türün düğmesi çıkmaz); kullanıcının başlangıç noktası sunucudan dışarı çıkmaz ve kayda yazılmaz.
"""
import json
import math
import socket
import time
import urllib.request

from fastapi import APIRouter, Depends, Form, HTTPException, Request

OSRM = {"araba": 5000, "motor": 5000, "yurume": 5001, "bisiklet": 5002}
KUTU = (25.5, 35.5, 45.2, 42.5)                       # Türkiye: batı, güney, doğu, kuzey
OSTIM = {"lat": 39.9742647, "lon": 32.7428491}
M = None


def kur(ana):
    global M
    M = ana


def _giris(request: Request):
    return M.panel_auth(request)


router = APIRouter(dependencies=[Depends(_giris)])

YON = {"left": "sola dön", "right": "sağa dön", "slight left": "hafif sola dön", "slight right": "hafif sağa dön",
       "sharp left": "keskin sola dön", "sharp right": "keskin sağa dön", "straight": "düz devam et", "uturn": "geri dön"}
TARAF = {"left": "soldan", "slight left": "soldan", "sharp left": "soldan", "right": "sağdan", "slight right": "sağdan",
         "sharp right": "sağdan"}


def _tarif(s: dict) -> str:
    m, yol = s.get("maneuver") or {}, (s.get("name") or s.get("ref") or "").strip()
    tur, yon = m.get("type", ""), m.get("modifier", "")
    ek = f": {yol}" if yol else ""
    if tur == "depart":
        return f"Yola çık{ek}"
    if tur == "arrive":
        return "Varış noktası" + {"left": ", solunda", "right": ", sağında"}.get(yon, "")
    if tur in ("roundabout", "rotary", "roundabout turn"):
        return (f"Göbekten {m['exit']}. çıkış" if m.get("exit") else "Göbeğe gir") + ek
    if tur == "exit roundabout" or tur == "exit rotary":
        return f"Göbekten çık{ek}"
    if tur == "merge":
        return f"Yola katıl{ek}"
    if tur == "on ramp":
        return f"Bağlantı yoluna {TARAF.get(yon, 'düz')} gir{ek}"
    if tur == "off ramp":
        return f"{TARAF.get(yon, 'Düz').capitalize()} çıkışa gir{ek}"
    if tur == "fork":
        return f"Ayrımda {TARAF.get(yon, 'düz')} devam et{ek}"
    t = YON.get(yon, "devam et")
    return t[0].upper() + t[1:] + ek


def _icinde(lat: float, lon: float) -> bool:
    return math.isfinite(lat) and math.isfinite(lon) and KUTU[0] <= lon <= KUTU[2] and KUTU[1] <= lat <= KUTU[3]


_acik = {"z": 0.0, "turler": ["araba", "motor"]}


def _turler() -> list[str]:
    """Çalışan yol motorları; bir dakika akılda tutulur."""
    if time.time() - _acik["z"] > 60:
        t = ["araba", "motor"]                           # motor aynı yol verisini ve süreyi kullanır
        for ad in ("yurume", "bisiklet"):
            try:
                socket.create_connection(("127.0.0.1", OSRM[ad]), timeout=.3).close()
                t.append(ad)
            except OSError:
                pass
        _acik.update(z=time.time(), turler=t)
    return _acik["turler"]


def _yol(y: dict) -> dict:
    adimlar = []
    for s in (s for lg in y.get("legs", []) for s in lg.get("steps", [])):
        m = s.get("maneuver") or {}
        if m.get("type") in ("new name", "notification", "exit roundabout", "exit rotary"):
            if adimlar:                                  # atlanan adımın yolu öncekine eklenir, toplam tutar
                adimlar[-1]["metre"] += round(s.get("distance") or 0)
            continue
        yon = m["type"] if m.get("type") in ("depart", "arrive", "roundabout", "rotary") else m.get("modifier", "")
        adimlar.append({"yazi": _tarif(s), "metre": round(s.get("distance") or 0), "nokta": m.get("location"), "yon": yon})
    ozet = ", ".join(dict.fromkeys(p for lg in y.get("legs", []) for p in (lg.get("summary") or "").split(", ") if p))
    return {"metre": round(y["distance"]), "saniye": round(y["duration"]), "cizgi": y["geometry"], "uzerinden": ozet, "adimlar": adimlar}


@router.post("/api/panel/rota")
def rota(b_lat: float = Form(...), b_lon: float = Form(...), v_lat: float = Form(...), v_lon: float = Form(...), tur: str = Form("araba")):
    """En hızlı yol ve varsa başka yollar. Başlangıç gövdede gelir (adres satırına ve kayda düşmesin)."""
    if tur not in OSRM:
        raise HTTPException(400, "Yol türü geçersiz.")
    if not (_icinde(b_lat, b_lon) and _icinde(v_lat, v_lon)):
        raise HTTPException(400, "Yol tarifi yalnız Türkiye içinde çalışır.")
    u = f"http://127.0.0.1:{OSRM[tur]}/route/v1/driving/{b_lon:.6f},{b_lat:.6f};{v_lon:.6f},{v_lat:.6f}?overview=full&geometries=geojson&steps=true&alternatives=2"
    try:
        with urllib.request.urlopen(u, timeout=12) as r:
            d = json.loads(r.read())
        yollar = [_yol(y) for y in d["routes"][:3]]
        uc = max(w.get("distance") or 0 for w in d["waypoints"])
    except Exception:
        raise HTTPException(503, "Yol şu an hesaplanamadı. Google Haritalar düğmesini kullanabilirsin.") from None
    if tur in ("yurume", "bisiklet") and uc > 1500:                     # yürüme ve bisiklet verisi yalnız Ankara çevresini kapsar
        raise HTTPException(400, "Yürüme ve bisiklet tarifi yalnız Ankara çevresinde var. Arabayı seçebilirsin.")
    return {**yollar[0], "yollar": yollar, "turler": _turler()}


def _uzaklik(a, b, c, d) -> float:
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2))
    return 6371000 * math.hypot(x, math.radians(c - a))


@router.get("/api/panel/harita/yakin")
def yakin(anahtar: str, km: float = 6):
    """Konumu daha önce bulunmuş firmalar (yeni adres sorgusu yapılmaz; yalnız sokak ya da adres düzeyi)."""
    with M._konum.db() as c:
        satir = {r["anahtar"]: json.loads(r["veri"]) for r in c.execute("select anahtar, veri from konum")}
    ben = satir.get(anahtar)
    if not ben or not ben.get("lat"):
        return {"firmalar": []}
    F, out = M._index(), []
    for a, v in satir.items():
        if a == anahtar or a not in F or not v.get("lat") or v.get("kesinlik") == "yaklaşık":
            continue
        u = _uzaklik(ben["lat"], ben["lon"], v["lat"], v["lon"])
        if u <= min(max(km, 1), 50) * 1000:
            out.append({"anahtar": a, "ad": F[a]["ad"], "lat": v["lat"], "lon": v["lon"], "metre": round(u)})
    return {"firmalar": sorted(out, key=lambda x: x["metre"])[:80]}


@router.post("/api/panel/harita/ara")
def ara(q: str = Form(...)):
    """Yol tarifinin başlangıcı için yer arama: önce konumu bilinen firmalar, sonra harita."""
    K, q = M._konum, q.strip()[:120]
    if len(q) < 3:
        raise HTTPException(400, "En az 3 harf yaz.")
    with K.db() as c:
        satir = [(r["anahtar"], json.loads(r["veri"])) for r in c.execute("select anahtar, veri from konum")]
    F, kel = M._index(), K._kucuk(q).split()
    firma = [{"ad": F[a]["ad"], "alt": "Firma" + (", konumu yaklaşık" if v.get("kesinlik") == "yaklaşık" else ""), "lat": v["lat"], "lon": v["lon"]}
             for a, v in satir if a in F and v.get("lat") and all(x in K._kucuk(F[a]["ad"]) for x in kel)][:4]
    try:
        yer = K.ara(q)
    except Exception:
        if not firma:
            raise HTTPException(503, "Harita araması şu an çalışmıyor. Haritada tıklayarak da seçebilirsin.") from None
        yer = []
    out, gorulen = firma, set()
    for x in yer:
        ad, _, alt = x["ad"].partition(", ")
        alt = ", ".join(p for p in alt.split(", ") if p != "Türkiye" and not p.isdigit() and not p.endswith(" Bölgesi"))
        if (ad, alt) not in gorulen and _icinde(x["lat"], x["lon"]):
            gorulen.add((ad, alt))
            out.append({"ad": ad, "alt": ("Otobüs durağı, " if x["tur"] in K.DURAK else "") + alt, "lat": x["lat"], "lon": x["lon"]})
    return {"yerler": out}


def _musteri_konum(mid, adres: str) -> dict:
    """Teslimat adresi. Ankara varsayılmaz; bulunamazsa OSTİM'e düşmez, hata döner. Haritaya yalnız adres sorulur."""
    an, K = f"musteri:{mid}", M._konum
    k = K.kayitli(an, adres)
    if k:
        return k
    t = K._temiz(adres)
    parca = [x.strip() for x in t.split(",") if x.strip()]
    denenen = set()
    for q, kes in ((t, "adres"), (", ".join(parca[1:]), "sokak"), (", ".join(parca[-2:]), "yaklaşık"), (" ".join(t.split()[-2:]), "yaklaşık")):
        if not q or q in denenen:
            continue
        denenen.add(q)
        try:
            x = K._sor(q)
        except Exception:
            return {"hata": "Harita servisine ulaşılamadı. Biraz sonra tekrar dene."}
        if x:
            v = {**x, "kesinlik": kes, "sorgu": q}
            with K.db() as c:
                c.execute("insert or replace into konum values (?,?,?,?)", (an, adres, json.dumps(v, ensure_ascii=False), time.time()))
            return v
    return {"hata": "Müşterinin adresi haritada bulunamadı."}


@router.get("/api/panel/sevk-rota/{did}")
def sevk_rota(did: int):
    """Üretici firmadan proje sahibinin adresine: iki ucun konumu. Yolu /api/panel/rota hesaplar."""
    import sp_is as I
    import sp_veri as V
    with V.baglan() as c:
        d = c.execute("select proje_id, firma_anahtar, firma_ad from davet where id=?", (did,)).fetchone()
        if not d:
            raise HTTPException(404, "Pay bulunamadı.")
        pr = I.proje_al(c, d["proje_id"])
        s = I.sahip_bilgi(c, pr) if pr else {}
        sahip_anahtar = I.sahip_firma_anahtari(c, pr) if pr else ""
    f = M._index().get(d["firma_anahtar"]) or {}
    if not (f.get("adres") or "").strip():
        raise HTTPException(404, "Üretici firmanın adresi bilinmiyor.")
    if not (s.get("adres") or "").strip():
        raise HTTPException(404, "Müşterinin adresi bilinmiyor.")
    a = M._konum.bul(d["firma_anahtar"], f["adres"])
    if not a.get("lat"):
        raise HTTPException(404, "Üretici firmanın adresi haritada bulunamadı.")
    b = M._konum.bul(sahip_anahtar, s["adres"]) if sahip_anahtar else _musteri_konum(s["id"], s["adres"])
    if not b.get("lat"):
        raise HTTPException(404, b.get("hata") or "Müşterinin adresi haritada bulunamadı.")
    uc = lambda k, ad, adres: {"lat": k["lat"], "lon": k["lon"], "kesinlik": k.get("kesinlik", ""), "ad": ad, "adres": adres}  # noqa: E731
    return {"kalkis": uc(a, d["firma_ad"], f["adres"]),
            "varis": {**uc(b, s.get("unvan") or s.get("ad") or "Müşteri", s["adres"]), **M._harita_adresleri(s["adres"], b)}}
