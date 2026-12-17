"""Anlam araması (embedding): kelime aramasının kaçırdığı eş anlamlı ve başka dildeki ifadeleri bulur.

Model: intfloat/multilingual-e5-small (MIT), CTranslate2 int8'e çevrilmiş hali ~/servis/vektor/e5-small-int8.
Dizinler data/vektor/ altında (vektor_kur.py üretir):
  firma.npy (float16, satır başına bir firma) + firma.json (firma anahtarları, aynı sıra)
  sayfa.npy (float16, site arşivinde sayfa başına bir vektör) + sayfa_id.npy (sayfa.id, aynı sıra)
Arama: sorgu vektörü ile kosinüs benzerliği (vektörler normlu; nokta çarpımı). Dizin yoksa ya da model
yüklenemezse boş liste döner; kelime araması her zamanki gibi çalışır.
"""
import json
import os
import threading
from pathlib import Path

import numpy as np

MODEL = Path(os.environ.get("OSTIM_VEKTOR_MODEL", Path.home() / "servis" / "vektor" / "e5-small-int8"))
BOY = 192            # en çok token (sayfa başı ve firma metni için yeter)
VDIR: Path | None = None   # main kur() ile verir: VERI/vektor
# e5 benzerlikleri dar bir aralıkta toplanır (alakasız "merhaba nasılsın" bile ~0,87 alabiliyor). Bu yüzden mutlak
# eşik + en iyi skora yakınlık birlikte aranır ve anlam araması yalnız niyetli sorularda, kelime aramasını tamamlamak
# için kullanılır (çağıran taraf).
FIRMA_ESIK, SAYFA_ESIK = 0.85, 0.85
PAY = 0.015          # en iyi skordan en çok bu kadar düşük olanlar alınır

_kilit = threading.Lock()
_m = {"enc": None, "tok": None, "hata": False}
_dizin: dict = {}


def kur(veri_dizini: Path):
    global VDIR
    VDIR = Path(veri_dizini) / "vektor"


def _model():
    if _m["enc"] is not None or _m["hata"]:
        return _m["enc"], _m["tok"]
    with _kilit:
        if _m["enc"] is None and not _m["hata"]:
            try:
                import ctranslate2
                from tokenizers import Tokenizer
                tok = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
                tok.enable_truncation(max_length=BOY)
                tok.no_padding()
                _m["enc"] = ctranslate2.Encoder(str(MODEL), device="cpu", compute_type="int8",
                                                intra_threads=int(os.environ.get("OSTIM_VEKTOR_IS", "2")))
                _m["tok"] = tok
            except Exception as e:
                print("vektör modeli yüklenemedi:", type(e).__name__, e)
                _m["hata"] = True
    return _m["enc"], _m["tok"]


def gom(metinler: list[str], tur: str = "sorgu") -> np.ndarray | None:
    """Metinleri normlu vektörlere çevirir (float32, n x 384). tur: 'sorgu' ya da 'belge' (e5 önekleri)."""
    enc, tok = _model()
    if enc is None or not metinler:
        return None
    on = "query: " if tur == "sorgu" else "passage: "
    kod = tok.encode_batch([on + " ".join((m or "").split()) for m in metinler])
    parcalar = [k.tokens for k in kod]
    h = np.asarray(enc.forward_batch(parcalar).last_hidden_state, dtype=np.float32)
    maske = np.zeros(h.shape[:2], dtype=np.float32)
    for i, p in enumerate(parcalar):
        maske[i, :len(p)] = 1
    v = (h * maske[..., None]).sum(1) / np.maximum(maske.sum(1, keepdims=True), 1)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def _yukle(ad: str, kimlik: str):
    """Dizini (vektörler, kimlikler) belleğe alır; dosya değişince yeniden okur."""
    if VDIR is None:
        return None, None
    vy, ky = VDIR / f"{ad}.npy", VDIR / kimlik
    try:
        zaman = (vy.stat().st_mtime, ky.stat().st_mtime)
    except OSError:
        return None, None
    d = _dizin.get(ad)
    if d and d["zaman"] == zaman:
        return d["v"], d["k"]
    try:
        v = np.load(vy, mmap_mode=None).astype(np.float16, copy=False)
        k = json.loads(ky.read_text()) if kimlik.endswith(".json") else np.load(ky)
        if len(k) != len(v):
            return None, None
    except Exception as e:
        print("vektör dizini okunamadı:", ad, type(e).__name__, e)
        return None, None
    _dizin[ad] = {"zaman": zaman, "v": v, "k": k}
    return v, k


def _ara(ad: str, kimlik: str, q: str, n: int, esik: float, pay: float = PAY) -> list[tuple]:
    v, k = _yukle(ad, kimlik)
    if v is None or not (q or "").strip():
        return []
    s = gom([q], "sorgu")
    if s is None:
        return []
    puan = (v @ s[0].astype(np.float16)).astype(np.float32)
    n = min(n, len(puan))
    ust = np.argpartition(-puan, n - 1)[:n]
    ust = ust[np.argsort(-puan[ust])]
    if not len(ust) or puan[ust[0]] < esik:
        return []
    alt = max(esik, float(puan[ust[0]]) - pay)
    return [(k[i] if isinstance(k, list) else int(k[i]), float(puan[i])) for i in ust if puan[i] >= alt]


def firma_ara(q: str, n: int = 12) -> list[tuple[str, float]]:
    """[(firma anahtarı, benzerlik)], en benzerden başlayarak."""
    try:
        return _ara("firma", "firma.json", q, n, FIRMA_ESIK)
    except Exception as e:
        print("anlam araması (firma):", type(e).__name__, e)
        return []


def sayfa_ara(q: str, n: int = 40) -> list[tuple[int, float]]:
    """[(sayfa.id, benzerlik)] site arşivinden."""
    try:
        return _ara("sayfa", "sayfa_id.npy", q, n, SAYFA_ESIK, 0.02)
    except Exception as e:
        print("anlam araması (sayfa):", type(e).__name__, e)
        return []


def firma_metni(f: dict) -> str:
    """Firmanın vektörüne giren metin: iş alanları, sektörler, yetenekler, açıklama başı. Ad girmez: ada benzeyen
    kelimeler ('Demetal' ~ 'demet') yanlış eşleşme yaratıyordu; adla arama zaten kelime eşleşmesinde."""
    is_ = ", ".join(dict.fromkeys([*f.get("alanlar", []), *f.get("sektorler", []), *f.get("yetenekler", [])]))
    metin = f"{is_}. {(f.get('aciklama') or '')[:700]}".strip(" .")
    return metin or f.get("ad", "")
