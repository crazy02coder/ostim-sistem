"""BahadırLLM Finder: sunucuda yerel çalışan FreeLLMAPI yönlendiricisine (127.0.0.1:3001) bağlantı.

Birden fazla ücretsiz yapay zekâ sağlayıcısını tek uçta toplar; biri cevap vermezse sıradakine geçer.
Panel oturumu ve istek anahtarı data/llm_bulucu.json dosyasındadır (izin 600), hiçbir yanıtta dönmez.
Sağlayıcı anahtarları yönlendiricide şifreli saklanır; panel onları yalnız yazar, geri okumaz.
"""
import json
import re
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TABAN = "http://127.0.0.1:3001"
AYAR = Path(__file__).resolve().parent.parent / "data" / "llm_bulucu.json"
AD = "BahadırLLM Finder"
DUZ_MODEL = "kilo-auto/free"   # JSON biçimi dolu ya da yoksa düz yazıyla ilk sorulan; kapalıysa "auto" dener
DUZ_TOKEN = 6000            # düz yazıda model önce düşünüp sonra JSON yazar
EN_AZ_TOKEN = 1600          # düşünen modeller cevaptan önce token harcar
_oturum = {"jeton": "", "zaman": 0.0}
_kilit = threading.Lock()
_son = threading.local()    # bu iş parçacığındaki son sorunun neden cevapsız kaldığı
BEKLE_SINIR = 65            # ücretsiz sınır bu süreden (sn) kısa sürede açılacaksa beklenir


# Sohbet: kullanıcı ekranda bekler. Takılan model beklenmez; süre dolunca sıradaki de sorulur, ilk gelen cevap kullanılır.
# Hepsine aynı anda sorulur. Google modellerinin her birinin ayrı günlük hakkı var (20); her soruda sıradaki denenir,
# hakkı biten anında reddeder ve bir sonrakine geçilir. Böylece hak modellere yayılır.
GOOGLE_SIRA = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite-preview",
               "gemini-3.5-flash", "gemini-robotics-er-2-preview", "gemini-3.6-flash")
PARALEL = ("gemma-4-26b-a4b-it", "nvidia/nemotron-3.5-super-vl:free")
IYI_BEKLE = 2.0               # sn: önce zayıf model cevap verdiyse iyisini en çok bu kadar bekle
AUTO_BEKLE = 2.5              # sn: hiçbiri cevap vermediyse yönlendiricinin kendi seçimi de başlar
_google_sayac = 0


def _puan(yol: str) -> int:
    """Cevabı yazan modelin güveni: 0 en iyi."""
    y = yol.lower()
    return 0 if "gemini" in y else 1 if "gemma" in y or "super" in y or "qwen" in y else 2


_ING = re.compile(r"\b(?:the|to|and|of|that|this|with|should|need|then|but|are|it|is)\b")
_NOT = re.compile(r"\b(?:the user|user'?s? (?:asks?|wants?|question)|i (?:need|should|must|have to|will|can)|let me|let's|we (?:need|should|must|have)|"
                  r"the (?:instructions?|system prompt|provided text|text says|question is)|okay, |might mean)\b", re.I)


def _dusunce(metin: str) -> bool:
    """Model cevap yerine kendi İngilizce düşünme notunu mu yazmış? Gerçek İngilizce cevap bu kalıpları taşımaz."""
    return len(_ING.findall(metin.lower())) >= 4 and bool(_NOT.search(metin))


class BulucuHata(Exception):
    pass


def _ayar() -> dict:
    try:
        return json.loads(AYAR.read_text())
    except Exception:
        return {}


def _istek(yol: str, veri=None, jeton: str = "", yontem: str | None = None, sure: float = 10):
    bas = {"Content-Type": "application/json"}
    if jeton:
        bas["Authorization"] = "Bearer " + jeton
    r = urllib.request.Request(TABAN + yol, data=None if veri is None else json.dumps(veri).encode(), headers=bas, method=yontem)
    with urllib.request.urlopen(r, timeout=sure) as y:
        ham = y.read()
        return (json.loads(ham) if ham else {}), y.headers


def neden() -> str:
    """Son sor() cevap alamadıysa sebebi: 'sinir' | 'sure' | 'anahtar' | 'kapali' | ''."""
    return getattr(_son, "neden", "")


def _acilis(e) -> float | None:
    """429 yanıtında sınırın kaç saniye sonra açılacağı (bilinmiyorsa None)."""
    try:
        ms = json.loads(e.read())["error"].get("retryAtMs")
        return max(1.0, ms / 1000 - time.time()) if ms else float(e.headers.get("Retry-After"))
    except Exception:
        return None


def _json_kes(metin: str, sema: dict) -> str:
    """Metinde şemaya benzeyen (zorunlu alanlarının en az yarısı olan) ilk JSON nesnesi; yoksa boş. Düz yazı modunda
    model nesnenin çevresine söz ya da düşünme notu ekleyebilir."""
    alan = set(sema.get("required") or sema.get("properties") or ())
    coz, i = json.JSONDecoder(), metin.find("{")
    for _ in range(60):
        if i < 0:
            break
        try:
            d, son = coz.raw_decode(metin, i)
            if isinstance(d, dict) and d and len(alan & set(d)) * 2 >= len(alan):
                return metin[i:son]
        except ValueError:
            pass
        i = metin.find("{", i + 1)
    return ""


def _semali(msj: list, sema: dict) -> list:
    """JSON biçimini desteklemeyen sağlayıcılar için şema sistem mesajına yazılır."""
    ek = ("Yalnız aşağıdaki JSON şemasına uyan tek bir JSON nesnesi yaz. Açıklama ya da başka metin ekleme.\n"
          + json.dumps(sema, ensure_ascii=False))
    if msj and msj[0].get("role") == "system":
        return [{**msj[0], "content": f"{msj[0]['content']}\n\n{ek}"}] + msj[1:]
    return [{"role": "system", "content": ek}] + msj


def _gorselli(mesajlar: list, gorseller: list | None) -> list:
    msj = [dict(m) for m in mesajlar]
    if gorseller:
        i = max((n for n, m in enumerate(msj) if m.get("role") == "user"), default=len(msj) - 1)
        msj[i]["content"] = [{"type": "text", "text": msj[i]["content"]}] + [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + g}} for g in gorseller]
    return msj


def sor(mesajlar: list, gorseller: list | None = None, sema: dict | None = None, max_token: int = 700,
        sure: float = 75, isi: float = 0.3, bekle: bool = False) -> tuple[str | None, str]:
    """(metin|None, 'sağlayıcı/model'). gorseller: base64 JPEG, son kullanıcı mesajına eklenir.
    sema verilirse önce JSON biçimini destekleyen sağlayıcılar, onlar dolu ya da kapalıysa şema metin olarak yazılıp
    bütün açık sağlayıcılar denenir. bekle: hepsi doluysa ve sınır az sonra açılacaksa süre yettikçe bir kez beklenir."""
    _son.neden = ""
    anahtar = _ayar().get("anahtar")
    if not anahtar:
        _son.neden = "kapali"
        return None, ""
    msj = _gorselli(mesajlar, gorseller)
    govde = {"model": "auto", "temperature": isi, "max_tokens": max(EN_AZ_TOKEN, max_token)}
    denemeler = [({**govde, "messages": msj}, 1.0)]
    if sema:
        duz = {**govde, "messages": _semali(msj, sema), "max_tokens": max(DUZ_TOKEN, max_token)}
        denemeler = [({**govde, "messages": msj, "response_format": {"type": "json_schema",
                                                                      "json_schema": {"name": "cevap", "schema": sema}}}, 0.5),
                     ({**govde, "messages": msj, "response_format": {"type": "json_object"}}, 0.5),
                     ({**duz, "model": DUZ_MODEL}, 0.6), (duz, 1.0)]
    bitis = time.time() + sure
    for tur in (0, 1):
        acilis = None
        for istek, pay in denemeler:
            kalan = bitis - time.time()
            if kalan < 4:
                _son.neden = _son.neden or "sure"
                return None, ""
            try:
                d, bas = _istek("/v1/chat/completions", istek, anahtar, sure=max(4, kalan * pay))
                metin = d["choices"][0]["message"].get("content") or ""
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    _son.neden = "sinir"
                    sn = _acilis(e)
                    acilis = sn if acilis is None else min(acilis, sn or acilis)
                else:
                    _son.neden = _son.neden or ("anahtar" if e.code in (401, 402, 403) else "kapali")
                continue
            except (TimeoutError, OSError) as e:
                asim = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
                _son.neden = _son.neden or ("sure" if asim else "kapali")
                continue
            except Exception:
                continue
            if "</think>" in metin:
                metin = metin.split("</think>", 1)[1]
            metin = metin.strip()
            if sema:
                metin = _json_kes(metin, sema)
            if metin and not _dusunce(metin):
                _son.neden = ""
                return metin, bas.get("X-Routed-Via") or d.get("model") or ""
        if tur or not bekle or acilis is None or acilis > BEKLE_SINIR or bitis - time.time() < acilis + 8:
            break
        time.sleep(acilis + 1)
    return None, ""


def _tek(istek: dict, anahtar: str, sema: dict | None, sure: float) -> tuple[str, str]:
    d, bas = _istek("/v1/chat/completions", istek, anahtar, sure=sure)
    metin = d["choices"][0]["message"].get("content") or ""
    if "</think>" in metin:
        metin = metin.split("</think>", 1)[1]
    metin = metin.strip()
    if sema:
        metin = _json_kes(metin, sema)
    if _dusunce(metin):
        print("düşünme notu atıldı:", bas.get("X-Routed-Via") or d.get("model") or "", flush=True)
        metin = ""
    return metin, bas.get("X-Routed-Via") or d.get("model") or ""


def sor_hizli(mesajlar: list, gorseller: list | None = None, sema: dict | None = None, max_token: int = 700,
              sure: float = 25, isi: float = 0.3) -> tuple[str | None, str]:
    """Modellere aynı anda sorar; ilk geleni değil, kısa süre içinde gelenlerin en iyisini döndürür."""
    global _google_sayac
    anahtar = _ayar().get("anahtar")
    if not anahtar:
        return None, ""
    msj = _gorselli(mesajlar, gorseller)
    govde = {"model": "auto", "temperature": isi, "max_tokens": max(EN_AZ_TOKEN, max_token), "messages": msj}
    duz = None
    if sema:
        govde["response_format"] = {"type": "json_schema", "json_schema": {"name": "cevap", "schema": sema}}
        duz = {k: v for k, v in govde.items() if k != "response_format"} | {"messages": _semali(msj, sema), "max_tokens": DUZ_TOKEN}
    gelen: queue.Queue = queue.Queue()
    bas = time.time()
    bitis = bas + sure
    bitti = threading.Event()

    def tek(istek, en_cok=sure):
        try:
            metin, yol = _tek(istek, anahtar, sema, max(2, min(en_cok, bitis - time.time())))
            return metin, (yol or istek["model"])
        except Exception:
            return "", ""

    def google(bas_no):
        for n in range(len(GOOGLE_SIRA)):
            if bitti.is_set() or time.time() > bitis - 2:
                break
            r = tek({**govde, "model": GOOGLE_SIRA[(bas_no + n) % len(GOOGLE_SIRA)]}, 7)
            if r[0]:
                gelen.put(("google", *r))
                return
        gelen.put(("google", "", ""))

    def oto():                                   # boş ya da saçma cevapta yönlendiriciye iki kez daha sorulur
        r = ("", "")
        for _ in range(3):
            if r[0] or bitti.is_set() or time.time() > bitis - 3:
                break
            r = tek(govde)
        gelen.put(("auto", *r))

    def baslat(ad, fn, *a):
        acik.add(ad)
        threading.Thread(target=fn, args=a, daemon=True).start()

    acik: set = set()
    _google_sayac += 1
    baslat("google", google, _google_sayac)
    for m in PARALEL:
        baslat(m, lambda m=m: gelen.put((m, *tek({**((duz if "nemotron" in m else None) or govde), "model": m}))))
    en_iyi, son, auto = None, bitis, False
    try:
        while True:
            simdi = time.time()
            if en_iyi and (en_iyi[0] == 0 or "google" not in acik or simdi >= son):
                return en_iyi[1], en_iyi[2]
            if not en_iyi and not auto and (not acik or simdi - bas >= AUTO_BEKLE):
                auto = True
                baslat("auto", oto)
            if simdi >= bitis or not acik:
                return (en_iyi[1], en_iyi[2]) if en_iyi else (None, "")
            dur = son if en_iyi else bitis if auto else min(bitis, bas + AUTO_BEKLE)
            try:
                ad, metin, yol = gelen.get(timeout=max(0.02, dur - simdi))
            except queue.Empty:
                continue
            acik.discard(ad)
            if metin and (not en_iyi or _puan(yol) < en_iyi[0]):
                if not en_iyi:
                    son = min(bitis, time.time() + IYI_BEKLE)
                en_iyi = (_puan(yol), metin, yol)
    finally:
        bitti.set()
        if en_iyi:
            print(f"model {en_iyi[2]} {time.time() - bas:.1f}s", flush=True)


# ---------------- panel: sağlayıcılar ve anahtarlar ----------------
def _jeton(yeni: bool = False) -> str:
    with _kilit:
        if _oturum["jeton"] and not yeni and time.time() - _oturum["zaman"] < 6 * 3600:
            return _oturum["jeton"]
        a = _ayar()
        if not a.get("sifre"):
            raise BulucuHata("Yönlendirici kurulmamış.")
        d, _ = _istek("/api/auth/login", {"email": a["eposta"], "password": a["sifre"]})
        _oturum.update(jeton=d["token"], zaman=time.time())
        return d["token"]


def _yonet(yol: str, veri=None, yontem: str | None = None):
    for deneme in (False, True):
        try:
            return _istek(yol, veri, _jeton(deneme), yontem)[0]
        except urllib.error.HTTPError as e:
            if e.code == 401 and not deneme:
                continue
            try:
                m = json.loads(e.read())["error"]["message"]
            except Exception:
                m = f"HTTP {e.code}"
            raise BulucuHata(str(m)[:200]) from None
        except BulucuHata:
            raise
        except Exception as e:
            raise BulucuHata(f"Yönlendiriciye ulaşılamadı ({type(e).__name__}).") from None
    raise BulucuHata("Yönlendirici oturumu açılamadı.")


def durum() -> dict:
    """{acik, hata, model_sayi, saglayicilar:[{kod, ad, model, anahtarsiz, acik, anahtarlar:[{id, maske}]}]}"""
    try:
        s, k = _yonet("/api/keys/providers"), _yonet("/api/keys")
    except BulucuHata as e:
        return {"ad": AD, "acik": False, "hata": str(e), "model_sayi": 0, "saglayicilar": []}
    kayit: dict = {}
    for x in k if isinstance(k, list) else k.get("keys", []):
        kayit.setdefault(x["platform"], []).append(x)
    liste = []
    for p in s.get("providers", []):
        if p.get("kind") != "chat" or not p.get("supportsChat") or not p.get("modelCount"):
            continue
        ks = kayit.get(p["platform"], [])
        liste.append({"kod": p["platform"], "ad": p["name"], "model": p["modelCount"], "anahtarsiz": bool(p["keyless"]),
                      "acik": any(x.get("enabled") for x in ks),
                      "anahtarlar": [{"id": x["id"], "maske": "" if p["keyless"] else (x.get("maskedKey") or "kayıtlı")} for x in ks]})
    liste.sort(key=lambda p: (not p["acik"], p["ad"].lower()))
    acik = [p for p in liste if p["acik"]]
    return {"ad": AD, "acik": bool(acik), "hata": "" if acik else "Açık sağlayıcı yok.",
            "model_sayi": sum(p["model"] for p in acik), "saglayicilar": liste}


def anahtar_ekle(kod: str, anahtar: str) -> None:
    _yonet("/api/keys", {"platform": kod, **({"key": anahtar} if anahtar else {})})


def ac_kapat(kod: str, acik: bool) -> None:
    ks = _yonet("/api/keys")
    ks = [x for x in (ks if isinstance(ks, list) else ks.get("keys", [])) if x["platform"] == kod]
    if not ks and acik:
        return anahtar_ekle(kod, "")
    for x in ks:
        _yonet(f"/api/keys/{int(x['id'])}", {"enabled": acik}, "PATCH")


def anahtar_sil(no: int) -> None:
    _yonet(f"/api/keys/{int(no)}", yontem="DELETE")


def dene() -> dict:
    t = time.time()
    metin, yol = sor([{"role": "user", "content": "OSTİM nedir? Türkçe tek cümleyle cevap ver."}], sure=45)
    return {"acik": bool(metin), "cevap": (metin or "")[:300], "yol": yol, "sure": round(time.time() - t, 1)}
