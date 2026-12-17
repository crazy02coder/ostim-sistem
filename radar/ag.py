"""Ortak ağ katmanı: dürüst kimlik, robots.txt, boyut ve süre sınırı, TLS zinciri onarımı.

Bot kendini User-Agent ile açıkça tanıtır. Toplu taramada robots.txt'ye uyar (EngelRobots).
Panelde bir kullanıcı firmayı açtığında o firmanın birkaç sayfası kullanıcı isteğiyle okunabilir
(kullanici=True); robots.txt durumu kayda geçer. Site engel, CAPTCHA ya da bot koruması gösterirse
hiçbir durumda geçmeye çalışmaz (EngelKoruma); çağıran sıradaki kaynağa geçer.

Sunucu ara sertifikayı göndermiyorsa (Türkiye'de sık görülür) eksik halka AIA (caIssuers) ile
indirilir ve doğrulama açık kalarak yeniden denenir. Sertifika yine doğrulanamazsa (süresi dolmuş,
kendinden imzalı) ve çağıran izin verdiyse sayfa doğrulamasız okunur, durum 'doğrulanamadı' yazılır.
"""
import contextvars
import http.client
import ipaddress
import os
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERI = Path(os.environ.get("OSTIM_DATA") or ROOT / "data")
DB = VERI / "ostim.db"

UA = "OSTIM-Radar/1.0 (+https://92-5-172-112.sslip.io/bot)"
ARA = 1.2            # aynı siteye iki istek arası en az saniye
ROBOTS_SURE = 6 * 3600


class Engel(Exception):
    """Site izin vermiyor (robots.txt, 401/403, CAPTCHA ya da bot koruması). Geçilmez, atlanır."""


class EngelRobots(Engel):
    """robots.txt botlara kapalı. Toplu taramada atlanır; panelde kullanıcı açtığında sayfa bir kez okunabilir."""


class EngelKoruma(Engel):
    """401/403, CAPTCHA ya da bot koruması. Hiçbir durumda aşılmaya çalışılmaz."""


@dataclass
class Yanit:
    url: str
    son: str
    metin: str = ""
    ham: bytes = b""
    ctype: str = ""
    tls: str = "doğrulandı"      # doğrulandı | onarıldı (eksik ara sertifika AIA ile tamamlandı) | doğrulanamadı
    robots_kapali: bool = False  # robots.txt kapalıydı ama kullanıcı isteğiyle okundu


_robots: dict[str, tuple] = {}
_son: dict[str, float] = {}
_kilit = threading.Lock()

KORUMA = re.compile(r"cf-chl|challenge-platform|just a moment\.\.\.|captcha|attention required|ddos-guard|"
                    r"checking your browser|access denied", re.I)


def baglan() -> sqlite3.Connection:
    VERI.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def _kok(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def _robot(url: str):
    kok = _kok(url)
    with _kilit:
        r = _robots.get(kok)
    if r and time.time() - r[1] < ROBOTS_SURE:
        return r[0]
    rp = urllib.robotparser.RobotFileParser()
    try:
        req = urllib.request.Request(kok + "/robots.txt", headers={"User-Agent": UA})
        with _istek(req, 8, gevsek_tls=True)[0] as f:
            rp.parse(f.read(300_000).decode("utf-8", "replace").splitlines())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            rp.disallow_all = True
        elif e.code >= 500:
            rp.disallow_all = True      # RFC 9309: sunucu hatasında şimdilik girme
        else:
            rp.allow_all = True         # robots.txt yok: serbest
    except Exception:
        rp.allow_all = True             # robots.txt'ye ulaşılamadı; sayfa isteği zaten aynı hatayı verir
    with _kilit:
        _robots[kok] = (rp, time.time())
    return rp


def izinli(url: str) -> bool:
    return _robot(url).can_fetch(UA, url)


def _bekle(url: str):
    host = urllib.parse.urlsplit(url).netloc
    with _kilit:
        son = _son.get(host, 0)
        bekle = max(0.0, son + ARA - time.time())
        _son[host] = time.time() + bekle
    if bekle:
        time.sleep(bekle)


def _cozumle(ham: bytes, ctype: str) -> str:
    m = re.search(r"charset=([\w\-]+)", ctype or "", re.I)
    if not m:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w\-]+)', ham[:4000], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else "utf-8"
    try:
        return ham.decode(enc, "replace")
    except LookupError:
        return ham.decode("utf-8", "replace")


# ---------------- TLS: eksik ara sertifikayı AIA ile tamamla, doğrulamayı kapatmadan ----------------
try:
    import certifi
    _KOKLER = certifi.where()
except Exception:  # certifi yoksa sistem kökleri
    _KOKLER = ssl.get_default_verify_paths().cafile or "/etc/ssl/certs/ca-certificates.crt"
_PAKET = VERI / "ca-ek.pem"            # kökler + AIA ile bulunan ara sertifikalar
_PEM = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S)
_tls_kilit = threading.Lock()
_denenen_host: set = set()
_baglamlar: dict = {}


def _baglam(gevsek: bool = False) -> ssl.SSLContext:
    if gevsek:
        b = _baglamlar.get("gevsek")
        if b is None:
            b = ssl.create_default_context()
            b.check_hostname = False
            b.verify_mode = ssl.CERT_NONE
            _baglamlar["gevsek"] = b
        return b
    anahtar = _PAKET.stat().st_mtime if _PAKET.exists() else 0
    b = _baglamlar.get(("dogru", anahtar))
    if b is None:
        b = ssl.create_default_context(cafile=str(_PAKET) if anahtar else _KOKLER)
        _baglamlar.clear() if len(_baglamlar) > 6 else None
        _baglamlar[("dogru", anahtar)] = b
    return b


def _sert_bilgi(pem: str) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as fh:
        fh.write(pem)
        yol = fh.name
    try:
        return ssl._ssl._test_decode_cert(yol)  # noqa: SLF001 - yalnız ayrıştırma
    finally:
        os.unlink(yol)


def _ara_sert(pem: str) -> dict | None:
    """Ara (CA) sertifikaysa bilgisini döner; yaprak ve kök sertifika eklenmez."""
    try:
        b = _sert_bilgi(pem)
        if not b.get("subject") or b.get("issuer") == b["subject"]:
            return None
        bak = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        bak.load_verify_locations(cadata=pem)
        return b if bak.get_ca_certs() else None
    except (ssl.SSLError, ValueError, OSError):
        return None


def _sertler(veri: bytes) -> list[str]:
    bloklar = _PEM.findall(veri.decode("ascii", "ignore"))
    if bloklar:
        return bloklar[:16]
    try:
        pem = ssl.DER_cert_to_PEM_cert(veri)
        _sert_bilgi(pem)
        return [pem]
    except (ssl.SSLError, ValueError, OSError):
        pass
    openssl = shutil.which("openssl")
    if not openssl:
        return []
    try:
        r = subprocess.run([openssl, "pkcs7", "-inform", "PEM" if b"-----BEGIN" in veri[:80] else "DER", "-print_certs"],
                           input=veri, capture_output=True, timeout=10, check=True)
    except Exception:
        return []
    return _PEM.findall(r.stdout.decode("ascii", "ignore"))[:16]


def _tls_onar(url: str) -> bool:
    """Sunucunun göndermediği ara sertifikaları AIA caIssuers adresinden indirip ortak pakete ekler."""
    p = urllib.parse.urlsplit(url)
    host, port = p.hostname or "", p.port or 443
    with _tls_kilit:
        if host in _denenen_host:
            return False
        _denenen_host.add(host)
    try:
        bekleyen = [(_sert_bilgi(ssl.get_server_certificate((host, port), timeout=10)), 0)]
    except Exception:
        return False
    zincir, gorulen = [], set()
    for bilgi, seviye in bekleyen:
        if seviye >= 3 or bilgi.get("issuer") == bilgi.get("subject"):
            continue
        for adres in (bilgi.get("caIssuers") or ())[:3]:
            if urllib.parse.urlsplit(adres).scheme not in ("http", "https"):
                continue
            try:
                with urllib.request.urlopen(urllib.request.Request(adres, headers={"User-Agent": UA}), timeout=10) as r:
                    veri = r.read(1_000_001)
            except Exception:
                continue
            if len(veri) > 1_000_000:
                continue
            for aday in _sertler(veri):
                aday = aday.strip() + "\n"
                ara = _ara_sert(aday)
                if aday in gorulen or not ara or ara.get("subject") != bilgi.get("issuer"):
                    continue
                gorulen.add(aday)
                zincir.append(aday)
                bekleyen.append((ara, seviye + 1))
    if not zincir:
        return False
    with _tls_kilit:
        kokler = open(_KOKLER, encoding="ascii", errors="ignore").read()
        mevcut = _PAKET.read_text(encoding="ascii", errors="ignore") if _PAKET.exists() else ""
        ek = []
        for aday in [*_PEM.findall(mevcut), *zincir]:
            aday = aday.strip()
            if aday not in kokler and aday not in ek and _ara_sert(aday + "\n"):
                ek.append(aday)
        VERI.mkdir(parents=True, exist_ok=True)
        gecici = _PAKET.with_suffix(".tmp")
        gecici.write_text(kokler + "\n" + "\n".join(ek) + "\n", encoding="ascii")
        gecici.replace(_PAKET)
    return True


def _tls_hatasi(e: Exception) -> ssl.SSLError | None:
    neden = getattr(e, "reason", e)
    return neden if isinstance(neden, ssl.SSLError) else None


# Elle girilen adres (panelde kullanıcı yazdı) okunurken yalnız herkese açık IP'lere bağlanılır. Denetim bağlantı anında
# yapılır: yönlendirme ve DNS değişimi de yakalanır; yerel, özel ve bulut iç ağı adreslerine (169.254.169.254 vb.) istek gitmez.
GUVENLI = contextvars.ContextVar("ag_guvenli", default=False)


class YerelAdres(OSError):
    """Güvenli kipte yerel ya da özel ağ adresine bağlanma denemesi."""


def _genel_baglan(adres, *a, **k):
    s = socket.create_connection(adres, *a, **k)
    try:
        ip = ipaddress.ip_address(str(s.getpeername()[0]).split("%")[0])
        if not ip.is_global or (ip.version == 6 and ip.ipv4_mapped and not ip.ipv4_mapped.is_global):
            raise YerelAdres(f"yerel ya da özel ağ adresi ({ip})")
    except BaseException:
        s.close()
        raise
    return s


class _GenelHTTP(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _genel_baglan


class _GenelHTTPS(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _genel_baglan


class _GenelHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_GenelHTTP, req)


class _GenelHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        ek = {"check_hostname": self._check_hostname} if getattr(self, "_check_hostname", None) is not None else {}
        return self.do_open(_GenelHTTPS, req, context=self._context, **ek)


def _ac(req: urllib.request.Request, zaman: float, baglam: ssl.SSLContext):
    if not GUVENLI.get():
        return urllib.request.urlopen(req, timeout=zaman, context=baglam)
    return urllib.request.build_opener(_GenelHTTPHandler(), _GenelHTTPSHandler(context=baglam)).open(req, timeout=zaman)


def _istek(req: urllib.request.Request, zaman: float, gevsek_tls: bool = False):
    """(yanıt, tls_durumu). HTTP hataları olduğu gibi yükselir."""
    try:
        return _ac(req, zaman, _baglam()), "doğrulandı"
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError as e:
        hata = _tls_hatasi(e)
        if hata is None:
            raise
        if (isinstance(hata, ssl.SSLCertVerificationError) and "local issuer" in str(hata) and not GUVENLI.get()
                and _tls_onar(req.full_url)):
            try:
                return _ac(req, zaman, _baglam()), "onarıldı"
            except urllib.error.HTTPError:
                raise
            except urllib.error.URLError as e2:
                if _tls_hatasi(e2) is None or not gevsek_tls:
                    raise
        elif not gevsek_tls:
            raise
        return _ac(req, zaman, _baglam(gevsek=True)), "doğrulanamadı"


def al(url: str, zaman: float = 12, max_bayt: int = 2_500_000, kullanici: bool = False, gevsek_tls: bool = False,
       ikili: bool = False, turler: str = r"html|xml|text/plain") -> Yanit:
    """Sayfayı ya da dosyayı okur. kullanici=True: panelde kullanıcı açtı; robots.txt kapalıysa yine okunur, not düşülür.
    Bot koruması ve 401/403 her zaman EngelKoruma'dır. ikili=True: ham baytlar (görsel, PDF), metin çözülmez."""
    kapali = not izinli(url)
    if kapali and not kullanici:
        raise EngelRobots("robots.txt botlara kapalı")
    _bekle(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "*/*" if ikili else "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        "Accept-Language": "tr,en;q=0.7"})
    try:
        r, tls = _istek(req, zaman, gevsek_tls)
        with r:
            ctype = r.headers.get("Content-Type", "")
            if ctype and not re.search(turler, ctype, re.I):
                raise ValueError(f"beklenen türde değil ({ctype.split(';')[0]})")
            ham = r.read(max_bayt + 1)
            son = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503):
            govde = e.read(20000).decode("utf-8", "replace") if e.fp else ""
            if e.code in (401, 403) or KORUMA.search(govde):
                raise EngelKoruma(f"site erişime izin vermiyor (HTTP {e.code})") from None
        raise
    if len(ham) > max_bayt:
        if ikili:
            raise ValueError(f"dosya çok büyük (>{max_bayt // 1_000_000} MB)")
        ham = ham[:max_bayt]
    y = Yanit(url=url, son=son, ham=ham if ikili else b"", ctype=ctype, tls=tls, robots_kapali=kapali)
    if not ikili:
        y.metin = _cozumle(ham, ctype)
        if len(y.metin) < 6000 and KORUMA.search(y.metin):
            raise EngelKoruma("bot koruması / doğrulama sayfası")
    if _kok(son) != _kok(url) and not izinli(son):
        if not kullanici:
            raise EngelRobots("yönlendirilen sitenin robots.txt'si botlara kapalı")
        y.robots_kapali = True
    return y


def getir(url: str, zaman: float = 12, max_bayt: int = 2_500_000, robots: bool = True) -> tuple[str, str]:
    """(son_adres, html) döner. İzin yoksa Engel, ağ hatasında urllib hatası fırlatır."""
    y = al(url, zaman=zaman, max_bayt=max_bayt, kullanici=not robots)
    return y.son, y.metin
