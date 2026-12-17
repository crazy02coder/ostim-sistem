"""Türkçe ses servisi (Supertonic 3). Yalnız 127.0.0.1:8010 dinler; dışarıya api/main.py'deki /api/ses açar.
POST / {"metin": "...", "ses": "F1", "hiz": 1.1} -> audio/mpeg. ses ve hiz yoksa ortamdaki SES ve HIZ geçerli."""
import io, json, os, re, threading, time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import soundfile as sf
from supertonic import TTS

KOK = os.path.dirname(os.path.abspath(__file__))
SES, ADIM, HIZ = os.environ.get("SES", "F1"), int(os.environ.get("ADIM", "6")), float(os.environ.get("HIZ", "1.1"))
EN_COK, SIRA = 400, threading.BoundedSemaphore(6)     # aynı anda en çok 6 istek bekler
KILIT, ONBELLEK, STIL = threading.Lock(), OrderedDict(), {}

_BIR = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_ON = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_AY = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def sayi(n: int) -> str:
    if n == 0:
        return "sıfır"
    o = []
    for b, ad in ((10**9, "milyar"), (10**6, "milyon"), (1000, "bin"), (1, "")):
        g, n = divmod(n, b)
        if not g:
            continue
        y, k = divmod(g, 100)
        p = ([] if not y else ["yüz"] if y == 1 else [_BIR[y], "yüz"]) + [_ON[k // 10], _BIR[k % 10]]
        o += ([] if b == 1000 and g == 1 else [x for x in p if x]) + ([ad] if ad else [])
    return " ".join(o)


def _rakam(s: str) -> str:      # baştaki sıfırlar okunur (0312), çok uzun sayı rakam rakam
    if len(s) > 12:
        return " ".join(sayi(int(x)) for x in s)
    bas = len(s) - len(s.lstrip("0"))
    return "sıfır " * bas + (sayi(int(s)) if s.strip("0") else "") if bas else sayi(int(s))


_HARF = dict(zip("ABCÇDEFGĞHIİJKLMNOÖPQRSŞTUÜVWXYZ",
                 "a be ce çe de e fe ge ğe he ı i je ke le me ne o ö pe kü re se şe te u ü ve ve iks ye ze".split()))
_KISA = {"ABD", "AB", "TSE", "OSB", "AVM"}     # ünlüsü olduğu hâlde harf harf okunanlar


def _buyuk(m) -> str:
    """Büyük harfli sözcük: ünlüsüzse harf harf (CNC: ce ne ce), değilse normal sözcük (BAŞKENT: Başkent)."""
    s = m[0]
    if s == "TL":
        return "lira"
    if s in _KISA or (len(s) <= 5 and not re.search("[AEIİOÖUÜ]", s)):
        return " ".join(_HARF[h] for h in s)
    return s[0] + s[1:].replace("I", "ı").replace("İ", "i").lower()


def oku(t: str) -> str:
    """Rakamları Türkçe yazıya çevirir: 29.01.2027, 35.000, 12,5, %20, 0312."""
    t = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b",
               lambda m: f"{sayi(int(m[1]))} {_AY[int(m[2])]} {sayi(int(m[3]))}" if 1 <= int(m[2]) <= 12 else m[0], t)
    t = re.sub(r"\b[A-ZÇĞİÖŞÜ]{2,}\b", _buyuk, t)
    t = re.sub(r"%\s*(?=\d)", "yüzde ", t).replace("₺", " lira").replace("&", " ve ")
    t = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b", lambda m: m[0].replace(".", ""), t)
    t = re.sub(r"\b(\d+),(\d+)\b", lambda m: f"{_rakam(m[1])} virgül {_rakam(m[2])}", t)
    t = re.sub(r"\d+", lambda m: f" {_rakam(m[0])} ", t)
    t = re.sub(r"\s+(['’.,;:!?])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def uret(metin: str, ses: str = SES, hiz: float = HIZ) -> bytes:
    k = (ses, hiz, metin)
    with KILIT:
        if k in ONBELLEK:
            ONBELLEK.move_to_end(k)
            return ONBELLEK[k]
        if ses not in STIL:
            STIL[ses] = TTS_.get_voice_style(ses)
        w, _ = TTS_.synthesize(oku(metin), voice_style=STIL[ses], lang="tr", total_steps=ADIM, speed=hiz)
        b = io.BytesIO()
        sf.write(b, w.squeeze(), TTS_.sample_rate, format="MP3")
        ONBELLEK[k] = b.getvalue()
        if len(ONBELLEK) > 200:
            ONBELLEK.popitem(last=False)
        return ONBELLEK[k]


class H(BaseHTTPRequestHandler):
    def _yaz(self, kod, govde, tur="text/plain"):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        self._yaz(200, b"ok")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            v = json.loads(self.rfile.read(min(n, 8000)))
            metin, ses, hiz = str(v["metin"]).strip(), str(v.get("ses") or SES), float(v.get("hiz") or HIZ)
            if not re.fullmatch(r"[FM][1-5]", ses) or not 0.8 <= hiz <= 1.5:
                raise ValueError
        except Exception:
            return self._yaz(400, b"metin yok")
        if not metin or len(metin) > EN_COK:
            return self._yaz(400, b"metin uzunlugu")
        if not SIRA.acquire(blocking=False):
            return self._yaz(503, b"dolu")
        try:
            t = time.time()
            b = uret(metin, ses, hiz)
            print(f"{len(metin)} harf {time.time() - t:.1f} s", flush=True)     # metin kayda yazılmaz
            self._yaz(200, b, "audio/mpeg")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print("hata", type(e).__name__, flush=True)
            self._yaz(500, b"hata")
        finally:
            SIRA.release()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    TTS_ = TTS(model_dir=os.path.join(KOK, "model"), auto_download=False, intra_op_num_threads=3, inter_op_num_threads=1)
    uret("Merhaba.")
    print("hazır", SES, flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8010), H).serve_forever()
