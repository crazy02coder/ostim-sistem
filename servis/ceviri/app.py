"""OSTİM çeviri servisi: M2M100 418M (CTranslate2 int8) ile metin çevirisi.

POST /ceviri  JSON: {"metin": "...", "kaynak": "tr", "hedef": "en"}   (hedef bir liste de olabilir: ["en","de"])
     Alan adlarının İngilizcesi de kabul edilir: text / source (source_lang) / target (target_lang).
GET  /ceviri?metin=...&kaynak=tr&hedef=en
GET  /diller, GET /saglik
Doğrulama hatasında 422 değil, açıklamalı 400 döner. CORS her kaynağa açık.
Anahtar: CEVIRI_ANAHTAR tanımlıysa X-Api-Key başlığı (ya da ?anahtar=) gerekir.
"""
import os
import re
import threading
import time
from pathlib import Path

import ctranslate2
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from transformers import M2M100Tokenizer

MODEL = Path(os.environ.get("CEVIRI_MODEL", Path(__file__).with_name("model-m2m100-418m-int8")))
ANAHTAR = os.environ.get("CEVIRI_ANAHTAR", "").strip()
MAKS_HARF = 10000
# uygulama kodları -> M2M100 kodları
DILLER = {"tr": "tr", "en": "en", "de": "de", "fr": "fr", "es": "es", "it": "it", "pt": "pt", "ru": "ru", "ar": "ar",
          "ja": "ja", "ko": "ko", "zh": "zh", "zh-cn": "zh", "zh-hans": "zh", "hi": "hi", "ur": "ur", "hr": "hr", "et": "et",
          "bs": "bs", "nl": "nl", "pl": "pl", "uk": "uk", "el": "el", "bg": "bg", "ro": "ro", "fa": "fa", "az": "az",
          "ka": "ka", "kk": "kk", "uz": "uz", "sq": "sq", "sr": "sr", "sv": "sv", "da": "da", "fi": "fi", "no": "no",
          "cs": "cs", "sk": "sk", "hu": "hu", "he": "he", "id": "id", "ms": "ms", "vi": "vi", "th": "th"}

cevirmen = ctranslate2.Translator(str(MODEL), device="cpu", compute_type="int8", inter_threads=2, intra_threads=2)
belirtec = M2M100Tokenizer.from_pretrained(str(MODEL))
_kilit = threading.Lock()   # belirteç src_lang durumu paylaşılan; kısa kilit

app = FastAPI(title="OSTİM çeviri", docs_url="/belge", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], max_age=86400)


def hata(mesaj: str, kod: int = 400):
    return JSONResponse({"hata": mesaj, "detail": mesaj}, status_code=kod)


def dil(v):
    return DILLER.get(str(v or "").strip().lower().replace("_", "-"))


def cumleler(metin: str) -> list[str]:
    """Paragrafı cümlelere böler: kısa parçalar hem hızlı hem daha doğru çevrilir."""
    out = []
    for satir in metin.split("\n"):
        out += [p for p in re.split(r"(?<=[.!?…。！？])\s+", satir.strip()) if p]
        out.append("\n")
    return out[:-1] if out else []


def cevir(metin: str, kaynak: str, hedefler: list[str]) -> dict:
    parcalar = cumleler(metin)
    gercek = [p for p in parcalar if p != "\n"]
    with _kilit:
        belirtec.src_lang = kaynak
        tok = [belirtec.convert_ids_to_tokens(belirtec.encode(p)) for p in gercek]
    girdi, onek, sira = [], [], []
    for h in hedefler:
        for t in tok:
            girdi.append(t); onek.append([belirtec.lang_code_to_token[h]]); sira.append(h)
    sonuc = cevirmen.translate_batch(girdi, target_prefix=onek, beam_size=2, max_batch_size=64,
                                     max_decoding_length=256, repetition_penalty=1.1) if girdi else []
    cikti = {h: [] for h in hedefler}
    for h, s in zip(sira, sonuc):
        cikti[h].append(belirtec.decode(belirtec.convert_tokens_to_ids(s.hypotheses[0][1:]), skip_special_tokens=True))
    bitti = {}
    for h in hedefler:
        it, yazi = iter(cikti[h]), ""
        for p in parcalar:
            yazi += "\n" if p == "\n" else ((" " if yazi and not yazi.endswith("\n") else "") + next(it))
        bitti[h] = yazi
    return bitti


async def govde(request: Request) -> dict:
    d = dict(request.query_params)
    if request.method == "POST":
        tur = request.headers.get("content-type", "")
        try:
            if "json" in tur or not tur:
                j = await request.json()
                if isinstance(j, dict):
                    d.update(j)
            else:
                d.update({k: v for k, v in (await request.form()).items()})
        except Exception:
            pass
    return d


@app.api_route("/ceviri", methods=["GET", "POST"])
@app.api_route("/translate", methods=["GET", "POST"])
async def ceviri(request: Request):
    d = await govde(request)
    if ANAHTAR and (request.headers.get("x-api-key") or d.get("anahtar") or "") != ANAHTAR:
        return hata("Geçersiz ya da eksik anahtar (X-Api-Key).", 401)
    metin = d.get("metin", d.get("text", d.get("q")))
    kaynak_ham = d.get("kaynak", d.get("source", d.get("source_lang")))
    hedef_ham = d.get("hedef", d.get("target", d.get("target_lang")))
    if isinstance(metin, list):
        metin = "\n".join(str(x) for x in metin)
    if not isinstance(metin, str) or not metin.strip():
        return hata("'metin' boş olamaz.")
    if len(metin) > MAKS_HARF:
        return hata(f"'metin' en çok {MAKS_HARF} karakter olabilir.")
    kaynak = dil(kaynak_ham)
    if not kaynak:
        return hata(f"Kaynak dil desteklenmiyor: {kaynak_ham!r}. Liste: /diller")
    liste = hedef_ham if isinstance(hedef_ham, list) else [x for x in re.split(r"[,\s]+", str(hedef_ham or "")) if x]
    if not liste:
        return hata("'hedef' boş olamaz.")
    hedefler = []
    for h in liste:
        k = dil(h)
        if not k:
            return hata(f"Hedef dil desteklenmiyor: {h!r}. Liste: /diller")
        if k not in hedefler:
            hedefler.append(k)
    t0 = time.perf_counter()
    ayni = {h: metin for h in hedefler if h == kaynak}
    import anyio
    sonuc = await anyio.to_thread.run_sync(cevir, metin, kaynak, [h for h in hedefler if h != kaynak]) if len(ayni) < len(hedefler) else {}
    sonuc.update(ayni)
    sure = round(time.perf_counter() - t0, 3)
    if isinstance(hedef_ham, list) or len(hedefler) > 1:
        return {"ceviriler": {h: sonuc[h] for h in hedefler}, "kaynak": kaynak, "sure_sn": sure}
    h = hedefler[0]
    return {"ceviri": sonuc[h], "translation": sonuc[h], "kaynak": kaynak, "hedef": h, "sure_sn": sure}


@app.get("/diller")
def diller():
    return {"diller": sorted(DILLER)}


@app.get("/saglik")
def saglik():
    return {"tamam": True, "model": MODEL.name}
