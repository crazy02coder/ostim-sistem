"""Zincir halkaları: yapay zekâ firmanın kaydını okuyup ne alıp ne sattığını çıkarır, sonra OSTİM kayıtlarından gerçek firmaları seçer.

Yalnız OSTİM verisi kullanılır; model listede olmayan firma ekleyemez. Gerçek alım satım kaydı yoktur, sonuç tahmindir.
Sonuç firma kaydı değişene ya da 60 gün geçene kadar saklanır. Model cevap vermezse None döner, main.panel_etki kural haritasını kullanır.
"""
import hashlib
import json
import time

import numpy as np

M = None
SURE = 60 * 86400
YON_N, ADAY_N = 4, 10            # items per direction, candidate firms per item
_BEKLE: dict = {}                # firm -> time of the last failed try; the model is not asked again for a while

_IS = {"type": "object", "properties": {"ad": {"type": "string"}, "neden": {"type": "string"}, "firma_isi": {"type": "string"},
                                        "alanlar": {"type": "array", "items": {"type": "integer"}}},
       "required": ["ad", "neden", "firma_isi", "alanlar"]}
SEMA_IS = {"type": "object", "properties": {
    "isler": {"type": "array", "items": {"type": "object", "properties": {"ad": {"type": "string"}, "kanit": {"type": "string"}}, "required": ["ad", "kanit"]}},
    "alir": {"type": "array", "items": _IS}, "satar": {"type": "array", "items": _IS}}, "required": ["isler", "alir", "satar"]}
SEMA_SEC = {"type": "object", "properties": {"secim": {"type": "array", "items": {"type": "object", "properties": {
    "no": {"type": "integer"}, "neden": {"type": "string"}}, "required": ["no", "neden"]}}}, "required": ["secim"]}


def kur(ana):
    global M
    M = ana


def _kes(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def _kayit(f: dict) -> str:
    """Everything we hold about the firm's work, for the first question."""
    try:
        w = M.panel_firma(anahtar=f["anahtar"]).get("web_profil") or {}
    except Exception:
        w = {}
    return "\n".join([f"Firma: {f['ad']}", f"Küme faaliyet alanları: {', '.join(sorted(f['alanlar'])) or 'yok'}",
                      f"OSTİM rehberi sektörleri: {', '.join(sorted(f['sektorler'])) or 'yok'}",
                      f"Sitesinde geçen konular (kesin değil): {', '.join(sorted(f['yetenekler'])) or 'yok'}",
                      f"Tanıtım: {_kes(f['aciklama'], 1500) or 'yok'}", f"Sitesinden: {_kes(w.get('hakkinda') or w.get('aciklama'), 1500) or 'yok'}",
                      f"Ürün ve hizmetleri: {_kes(w.get('urun_metni'), 1500) or 'yok'}"])


def _kisa(f: dict) -> str:
    return f"{', '.join((f['alanlar'] + f['sektorler'])[:4]) or 'alanı kayıtlı değil'}. {_kes(f['aciklama'], 180)}"


def _adaylar(x: dict, alan_ad: list[str], haric: set, F: dict, fv, fk) -> list[dict]:
    """OSTİM firms that may do the wanted work: by directory category first, then by meaning."""
    alan = {alan_ad[i - 1] for i in x["alanlar"] if isinstance(i, int) and 0 < i <= len(alan_ad)}
    g = M._vektor.gom([_kes(x["firma_isi"], 300)], "sorgu")
    if fv is None or g is None:
        l = [(1, f) for f in F.values() if f["anahtar"] not in haric and alan & (set(f["alanlar"]) | set(f["sektorler"]))]
        return [f for _, f in l][:ADAY_N]
    l = []
    for a, p in zip(fk, (fv.astype(np.float32) @ g[0].astype(np.float32)).tolist()):
        f = F.get(a)
        if f and a not in haric:
            l.append((len(alan & (set(f["alanlar"]) | set(f["sektorler"]))), p, f))
    alanli = [f for n, p, f in sorted((x for x in l if x[0]), key=lambda t: -(t[1] + 0.02 * min(t[0], 4)))][:ADAY_N - 3]
    var = {f["anahtar"] for f in alanli}
    return alanli + [f for _, _, f in sorted(l, key=lambda t: -t[1]) if f["anahtar"] not in var][:ADAY_N - len(alanli)]


def _hesapla(h: dict, haric: set) -> dict | None:
    F = M._index()
    alan_ad = sorted({a for f in F.values() for a in (*f["alanlar"], *f["sektorler"])})
    s = M._cv._sor(
        "Sen OSTİM sanayi bölgesinde tedarik zinciri uzmanısın. Firmanın kaydını oku. Yalnız kayda dayan, uydurma; 'kesin değil' denen konulara tek başına dayanma. "
        f"isler: firmanın asıl işleri (en çok 5) ve kanit: kayıttan kısa dayanak. alir: bu işi yapmak için başka firmalardan alacağı girdi ya da hizmetler "
        f"(en çok {YON_N}, en önemlisi önce). satar: ürettiğini kendi işinde kullanacak alıcı firma türleri (en çok {YON_N}). Firmanın kendi yaptığı işi alir'a yazma. "
        "Her satırda ad: 2-4 kelime; neden: bu firmaya özel bir kısa cümle; firma_isi: karşı firmanın yaptığı iş (arama cümlesi); "
        "alanlar: karşı firmanın bulunabileceği alan numaraları (en çok 4). İşi belli değilse listeleri boş bırak.",
        _kayit(h) + "\n\nALANLAR:\n" + "\n".join(f"{i}. {a}" for i, a in enumerate(alan_ad, 1)), SEMA_IS, 1800)
    if not s:
        return None
    fv, fk = M._vektor._yukle("firma", "firma.json")
    haric, sira, bolum = haric | {h["anahtar"]}, [], []
    for yon in ("alir", "satar"):
        for x in [x for x in s[yon] if isinstance(x, dict) and x.get("ad") and isinstance(x.get("alanlar"), list)][:YON_N]:
            l = _adaylar(x, alan_ad, haric, F, fv, fk)
            haric = haric | {f["anahtar"] for f in l}        # a firm is shown on one link only
            bas = len(sira)
            sira += [(yon, x, f) for f in l]
            bolum.append(f"{'FİRMAYA GİRDİ VEREBİLİR' if yon == 'alir' else 'FİRMANIN ÜRETTİĞİNİ KULLANABİLİR'}: {_kes(x['ad'], 60)} ({_kes(x['neden'], 160)})\n"
                         + "\n".join(f"{bas + i}. {_kisa(f)}" for i, f in enumerate(l, 1)))
    out = {"isler": [{"ad": _kes(x.get("ad"), 60), "kanit": _kes(x.get("kanit"), 200)} for x in s["isler"] if isinstance(x, dict) and x.get("ad")][:5],
           "alir": [], "satar": []}
    if not sira:
        return out
    k = M._cv._sor(
        "Sen tedarik zinciri uzmanısın. Bir firmanın olası tedarikçileri ve alıcıları için aday firmalar verildi. Yalnız gerçekten uyanları seç: adayın asıl işi, "
        "başlıktaki girdiyi üretmeli ya da firmanın ürettiğini kendi işinde kullanmalı. Benzer kelime yetmez; emin değilsen seçme. "
        "neden: adayın kaydına dayanan en çok 12 kelimelik cümle.",
        "FİRMA:\n" + h["ad"] + ". " + _kisa(h) + "\nİşleri: " + ", ".join(x["ad"] for x in out["isler"]) + "\n\n" + "\n\n".join(bolum), SEMA_SEC, 3600)
    if not k:
        return None
    grup: dict = {}
    for x in k["secim"] if isinstance(k["secim"], list) else []:
        try:
            yon, i, f = sira[int(x["no"]) - 1] if int(x["no"]) > 0 else (None, None, None)
        except (IndexError, KeyError, TypeError, ValueError):
            continue
        if not yon:
            continue
        g = grup.setdefault((yon, _kes(i["ad"], 60)), {"neden": _kes(i["neden"], 200), "firmalar": {}})
        g["firmalar"].setdefault(f["anahtar"], _kes(x.get("neden"), 160))
    for (yon, ad), g in grup.items():
        out[yon].append({"ad": ad, **g})
    return out


def bul(h: dict, haric: set) -> dict | None:
    """Kayıtlı ya da yeni hesaplanan zincir; yapay zekâ cevap vermezse None."""
    iz = hashlib.sha1(json.dumps(["1", h["ad"], sorted(h["alanlar"]), sorted(h["sektorler"]), sorted(h["yetenekler"]), h["aciklama"]],
                                 ensure_ascii=False).encode()).hexdigest()
    a, simdi = h["anahtar"], time.time()
    with M._ilan_db() as c:
        c.execute("create table if not exists firma_zincir(anahtar text primary key, iz text, veri text, alindi real)")
        r = c.execute("select iz, veri, alindi from firma_zincir where anahtar=?", (a,)).fetchone()
    if r and r["iz"] == iz and simdi - r["alindi"] < SURE:
        return json.loads(r["veri"])
    if simdi - _BEKLE.get(a, 0) < 600:
        return None
    try:
        v = _hesapla(h, haric)
    except Exception as e:
        print(f"zincir_ai: {type(e).__name__}: {e}")
        v = None
    if v is None:
        _BEKLE[a] = simdi
        return None
    with M._ilan_db() as c:
        c.execute("insert or replace into firma_zincir values (?,?,?,?)", (a, iz, json.dumps(v, ensure_ascii=False), time.time()))
    return v
