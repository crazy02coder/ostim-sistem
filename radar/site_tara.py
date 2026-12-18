"""Firma sitelerini geniş tarama: her sitenin sayfaları (alt alan adları dahil) tam metinle ayrı veritabanına.

Canlı sistemden ayrı çalışır: kendi süreci, kendi veritabanı (data/site.db). ostim.db yalnız okunur; ag
modülünün yan dosyası (sertifika paketi) data/tara/ altına yazılır. Sohbet ve panel bu dosyayı kullanmaz.

Kurallar ag.al ile aynı: dürüst kimlik (OSTIM-Radar), robots.txt ve Crawl-delay, aynı sunucuya en az 1,2 sn ara.
Site engel, CAPTCHA ya da bot koruması gösterirse bırakılır; geçilmeye çalışılmaz. Önceki okumada alan adı
olmayan, engel gösteren ya da park edilmiş siteler hiç denenmez.

Her site: ana sayfa (künyedeki adres; www/şema varyantları), robots.txt'de bildirilen ya da bilinen yerdeki
site haritaları, sayfa linkleri. Aynı kayıtlı alan adının alt alan adları dahil; paylaşımlı platformlarda
(wixsite, blogspot...) yalnız firmanın kendi adresi. Önce sığ sayfalar. Sınır: site başına 80 HTML sayfası,
8 PDF, 15 dakika. Aynı metin, aynı sayfanın kopyası (canonical) ve tercih edilmeyen dil kopyaları atlanır
(Türkçe sayfa her zaman kalır); sayfaların yarısında tekrar eden satırlar (menü, alt bilgi) ana sayfa dışında
silinir. Betikle açılan sitelerde sayfa REA ile gerçek tarayıcıda okunur.

Arama dizini: SQLite FTS5, Türkçe harfler katlanır (ı=i, ş=s ...). Vektör araması sonra eklenecek.

Kullanım (sunucuda ~/ostim içinde):
  .venv/bin/python radar/site_tara.py calis [--paralel 8] [--sinir N]
  .venv/bin/python radar/site_tara.py site https://www.firma.com.tr     # tek site
  .venv/bin/python radar/site_tara.py durum
  .venv/bin/python radar/site_tara.py ara "5 eksen cnc işleme"
"""
import argparse
import collections
import hashlib
import heapq
import html as _html
import itertools
import json
import os
import queue
import re
import signal
import sqlite3
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("OSTIM_DATA", str(ROOT / "data" / "tara"))   # ag'ın yan dosyaları canlıdan ayrı dursun
os.environ.setdefault("OMP_THREAD_LIMIT", "1")                      # OCR (tesseract) tek çekirdek kullansın
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ag  # noqa: E402
import arama  # noqa: E402
import firma  # noqa: E402
import ocr  # noqa: E402
import tarayici  # noqa: E402

KAYNAK = ROOT / "data" / "ostim.db"      # yalnız okunur
DB = ROOT / "data" / "site.db"

SAYFA_SINIR, PDF_SINIR, REA_SINIR = 80, 8, 12
ISTEK_SINIR, SITE_SURE, DERINLIK = 220, 15 * 60, 6
HARITA_DOSYA, HARITA_URL, SORGU_CESIT = 8, 3000, 25
METIN_SINIR = 60_000
ATLA_ESKI = ("alan adı çözülemiyor", "engel", "park")

# Kayıtlı alan adı: Türkiye'nin ikinci seviyeleri ve sık görülen ülke ikinci seviyeleri
IKI_SEVIYE = re.compile(r"\.(?:com|net|org|gen|biz|info|web|tv|av|dr|bel|pol|k12|edu|gov|tsk|kep|name|tel|mil|bbs)\.tr$"
                        r"|\.(?:co|org|me|ltd|plc|ac)\.uk$|\.(?:com|net|org|co)\.[a-z]{2}$")
# Paylaşımlı barındırma: alt alan adı başka başka sahiplerin; kapsam firmanın tam adresi
PLATFORM = tuple(sorted(set(firma.YOLLU) | {
    "wordpress.com", "weebly.com", "wixsite.com", "tr.gg", "github.io", "netlify.app", "vercel.app", "web.app",
    "firebaseapp.com", "pages.dev", "herokuapp.com", "myshopify.com", "jimdo.com", "jimdofree.com", "jimdosite.com",
    "site123.me", "webflow.io", "squarespace.com", "godaddysites.com", "yolasite.com", "webs.com", "ueniweb.com",
    "tumblr.com", "000webhostapp.com", "azurewebsites.net", "myideasoft.com"}))
# Dizin, pazar yeri, arama motoru: firmanın kendi sitesi değil
ATLA = {d for d in arama.DIZIN if "." in d and d != "gov.tr"} | {"google.com", "google.com.tr", "goo.gl", "yandex.com.tr"}

DIZIN_IZIN: set = set()   # directory sites crawled on purpose (e.g. OSTİM's own subsidiaries); filled by `site --dizin`

UZANTI_ATLA = re.compile(r"\.(?:jpe?g|png|gif|webp|svg|bmp|ico|tiff?|heic|avif|mp[34]|m4[av]|avi|mov|wmv|webm|wav|ogg|"
                         r"flv|mkv|zip|rar|7z|tar|gz|tgz|bz2|xz|exe|msi|dmg|apk|iso|bin|docx?|xlsx?|pptx?|od[tsp]|rtf|"
                         r"csv|css|js|mjs|map|woff2?|ttf|otf|eot|json|xml|rss|atom|txt|dwg|dxf|stp|step|igs|iges|stl|"
                         r"eps|ai|psd)$", re.I)
# İzleme ve oturum parametreleri adresten atılır; sepete ekleme/çıkış gibi eylem linkleri hiç açılmaz
IZ_PARAM = re.compile(r"^(?:utm_\w*|fbclid|gclid|gbraid|wbraid|dclid|yclid|msclkid|mc_cid|mc_eid|_ga|_gl|srsltid|hsa_\w*|"
                      r"phpsessid|jsessionid|sessionid|sid|oscsid|zenid)$", re.I)
EYLEM_PARAM = re.compile(r"(?:^|&)(?:add[-_]to[-_]cart|remove[-_]item|logout|replytocom|wishlist|compare)\b", re.I)
DIL_KODU = set("tr en de ru ar fr es it fa az zh ja ko pt nl pl ro bg el uk ka he hu cs sr hr bs sq mk kk uz ur sv da fi"
               .split())
BOLGE = set("us gb uk au ca br cn tw hk sa ae eg ir at ch be mx pt nl pl ro bg gr ua kz uz az ru de fr es it tr".split())
DIL_PARAM = {"lang", "dil", "language", "lng", "hl", "locale"}
TR_HARF = set("ığşİĞŞ")
LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>", re.I | re.S)

TARAYICI = all(tarayici.hazir().get(x) for x in ("rea", "chromium"))
katla = arama._katla

_dur = threading.Event()
_yaz_kilit = threading.Lock()
_alan_kilit = threading.Lock()
_alanlar: dict[str, str] = {}      # kapsam anahtarı -> o alanı tarayan site (aynı siteye giden ikinci adres kopya sayılır)


class Bitir(Exception):
    """Site bırakılır (engel, bot koruması, 429, art arda hata); o ana kadar okunanlar kalır."""


class PdfImis(Exception):
    """HTML beklenen adres PDF döndü; PDF olarak yeniden sıraya girer."""


@dataclass
class Kapsam:
    alan: str          # kayıtlı alan adı; platformda firmanın tam host adı
    tam_host: bool
    yol: str = ""      # platformda yol önü (/view/firma)

    @property
    def anahtar(self) -> str:
        return self.alan.removeprefix("www.") + self.yol

    def icinde(self, u: str) -> bool:
        p = urllib.parse.urlsplit(u)
        h = (p.hostname or "").lower()
        if self.tam_host:
            if h.removeprefix("www.") != self.alan.removeprefix("www."):
                return False
        elif h != self.alan and not h.endswith("." + self.alan):
            return False
        return not self.yol or (p.path.rstrip("/") + "/").startswith(self.yol + "/")


# ---------------- adres yardımcıları ----------------
def alan_adi(host: str) -> str:
    host = host.lower().rstrip(".")
    if re.fullmatch(r"[\d.]+", host):
        return host
    parca = host.split(".")
    return ".".join(parca[-3:] if IKI_SEVIYE.search(host) else parca[-2:])


def kapsam_bul(u: str) -> Kapsam:
    h = (urllib.parse.urlsplit(u).hostname or "").lower()
    for y in PLATFORM:
        if h == y or h.endswith("." + y):
            yol = urllib.parse.urlsplit(firma.site_kok(u)).path.rstrip("/") if y in firma.YOLLU else ""
            return Kapsam(h, True, yol)
    return Kapsam(alan_adi(h), False)


def normal(u: str, taban: str = "") -> str:
    """Mutlak, kodlaması düzgün, parçasız (#), izleme parametresiz, sorgusu sıralı adres; geçersizse ''."""
    try:
        u = (u or "").strip()
        u = urllib.parse.urljoin(taban, u) if taban else u
        p = urllib.parse.urlsplit(u)
        if p.scheme.lower() not in ("http", "https") or not p.hostname:
            return ""
        host = p.hostname.lower().rstrip(".").encode("idna").decode("ascii")
        port = p.port
        net = host + (f":{port}" if port and port not in (80, 443) else "")
        yol = re.sub(r"/{2,}", "/", urllib.parse.quote(urllib.parse.unquote(p.path or "/"), safe="/:@!$&'()*+,;=-._~"))
        q = sorted((a, b) for a, b in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not IZ_PARAM.match(a))
        return urllib.parse.urlunsplit((p.scheme.lower(), net, yol, urllib.parse.urlencode(q), ""))
    except (ValueError, UnicodeError):
        return ""


def anahtar(u: str) -> str:
    """Görülen kümesi için: şema, www ve sondaki / ya da index.html farkı yok sayılır."""
    p = urllib.parse.urlsplit(u)
    yol = re.sub(r"/index\.(?:html?|php|aspx?)$", "/", p.path).rstrip("/") or "/"
    return (p.netloc or "").lower().removeprefix("www.") + yol + (f"?{p.query}" if p.query else "")


def tuzak(yol: str) -> bool:
    parca = [x for x in yol.split("/") if x]
    return len(parca) > 10 or len(yol) > 400 or any(n >= 3 for n in collections.Counter(parca).values())


def dil_kodu(s: str) -> str:
    m = re.fullmatch(r"([a-z]{2})(?:[-_]([a-z]{2}))?", (s or "").strip().lower())
    if not m or m.group(1) not in DIL_KODU:
        return ""
    if m.group(2) and m.group(2) != m.group(1) and m.group(2) not in BOLGE:   # "ar-ge" dil değil
        return ""
    return m.group(1)


def url_dili(u: str, k: Kapsam) -> str:
    p = urllib.parse.urlsplit(u)
    d = dil_kodu(next((x for x in p.path.split("/") if x), ""))
    if d:
        return d
    for a, b in urllib.parse.parse_qsl(p.query):
        if a.lower() in DIL_PARAM and dil_kodu(b):
            return dil_kodu(b)
    h = (p.hostname or "").lower()
    if not k.tam_host and h.endswith("." + k.alan):
        return dil_kodu(h[: -len(k.alan) - 1].split(".")[-1])        # en.firma.com.tr
    return ""


def tr_orani(metin: str):
    m = metin[:8000]
    harf = sum(ch.isalpha() for ch in m)
    return sum(ch in TR_HARF for ch in m) / harf if harf >= 200 else None


def yabanci(metin: str, attr: str, udil: str, tercih: str) -> bool:
    """Tercih edilen dilin dışında bir dil kopyası mı? Türkçe sayfa her zaman kalır."""
    isaret = udil or attr
    if not tercih or not isaret or isaret == tercih:
        return False
    o = tr_orani(metin)
    if isaret == "tr" or (o is not None and o >= 0.004):
        return False
    if o is None and not udil:          # az metin ve yalnız lang etiketi: karar verme
        return False
    return True


def hreflang(sel, taban: str) -> dict:
    out = {}
    for el in sel.css("link[hreflang]"):
        d, u = dil_kodu(el.attrib.get("hreflang") or ""), normal(el.attrib.get("href") or "", taban)
        if d and u:
            out.setdefault(d, u)
    return out


def ana_metin(h: str, u: str, sel) -> str:
    """Sayfanın asıl metni (trafilatura, tablolar dahil); az çıkarsa menü/üst/alt bant dışındaki tüm metin."""
    t = ""
    if firma.trafilatura:
        try:
            t = firma.trafilatura.extract(h, url=u, include_comments=False, include_tables=True, favor_recall=True) or ""
        except Exception:
            t = ""
    if len(t.split()) < 60:
        try:
            y = firma._temiz_metin(sel.get_all_text(separator="\n", strip=True, ignore_tags=(
                "script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form", "template", "iframe")))
        except Exception:
            y = ""
        if len(y.split()) > len(t.split()):
            t = y
    return "\n".join(x.strip() for x in t.split("\n") if x.strip())[:METIN_SINIR]


def _ozet_hash(metin: str) -> str:
    return hashlib.sha1(katla(metin).encode()).hexdigest()


def kalip_sil(sayfalar: list) -> list:
    """Sayfaların yarısında geçen satırlar (menü, alt bilgi, adres bandı) ilk sayfa dışında silinir."""
    html = [p for p in sayfalar if p["tur"] == "html"]
    if len(html) >= 5:
        say = collections.Counter()
        for p in html:
            say.update(set(p["metin"].split("\n")))
        esik = max(3, len(html) // 2)
        kalip = {x for x, n in say.items() if n >= esik}
        for p in html[1:]:
            p["metin"] = "\n".join(x for x in p["metin"].split("\n") if x not in kalip)
    out, gor = [], set()
    for i, p in enumerate(sayfalar):
        if i and p["tur"] == "html" and len(p["metin"].split()) < 10:
            continue
        hs = _ozet_hash(p["metin"])
        if hs not in gor:
            gor.add(hs)
            out.append(p)
    return out


def harita(ana: str, k: Kapsam, getir, dur: threading.Event) -> list[str]:
    """robots.txt'de bildirilen site haritaları; yoksa bilinen üç yer. Dizin haritaları açılır."""
    p = urllib.parse.urlsplit(ana)
    kok = f"{p.scheme}://{p.netloc}"
    try:
        listeli = list(ag._robot(ana).site_maps() or [])
    except Exception:
        listeli = []
    bekleyen = list(dict.fromkeys(listeli or [kok + "/sitemap.xml", kok + "/sitemap_index.xml", kok + "/wp-sitemap.xml"]))
    okunan, urller, gorulen = 0, [], set()
    while bekleyen and okunan < HARITA_DOSYA and len(urller) < HARITA_URL and not dur.is_set():
        hu = normal(bekleyen.pop(0))
        if not hu or hu in gorulen or not k.icinde(hu):
            continue
        gorulen.add(hu)
        okunan += 1
        y = getir(hu, harita=True)
        if y is None:
            continue
        locs = [_html.unescape(x) for x in LOC.findall(y.metin)]
        if re.search(r"<sitemapindex", y.metin[:3000], re.I):
            bekleyen.extend(locs[:30])
        else:
            urller.extend(locs)
    return urller[:HARITA_URL]


# ---------------- tek site ----------------
def tara_site(s: dict, dur: threading.Event, _derin: int = 0) -> dict:
    site, t0 = s["site"], time.time()
    st = {"site": site, "durum": "ok", "notu": "", "kopya": "", "ana": "", "alan": "", "dil": "", "istek": 0,
          "harita": 0, "hostlar": [], "sayfalar": []}
    ad = s["firmalar"][0][1] if s.get("firmalar") else ""
    try:
        y = firma._ana_sayfa(s.get("baslangic") or site, False, ad, [])
    except ag.Engel as e:
        return {**st, "durum": "engel", "notu": str(e)[:200]}
    except Exception as e:
        return {**st, "durum": "yok" if firma._dns_hatasi(e) else "ulasilamiyor",
                "notu": (str(e) if isinstance(e, ValueError) else firma._hata_metni(e))[:200]}
    st["istek"] += 1
    ana = normal(y.son) or normal(y.url)
    if not ana or not y.metin.strip():
        return {**st, "durum": "bos", "notu": "ana sayfa boş"}
    k = kapsam_bul(ana)
    st.update(ana=ana, alan=k.anahtar)
    if not k.tam_host and k.alan in ATLA and k.alan not in DIZIN_IZIN:
        return {**st, "durum": "atlandi", "notu": f"{k.alan}: dizin ya da pazar yeri, firmanın kendi sitesi değil"}
    h = y.metin
    sp = firma._sayfa(h, ana)

    # Link listesi (linktr.ee vb.): içindeki gerçek siteye bir kez geç
    if k.tam_host and any(k.alan == x or k.alan.endswith("." + x) for x in firma.LINK_LISTESI):
        for link, _ in sp["linkler"]:
            n = firma.site_kok(normal(link))
            kn = kapsam_bul(n) if n else None
            if (_derin == 0 and kn and firma.site_uygun(n) and (kn.tam_host or kn.alan not in ATLA)
                    and not any(kn.alan == x or kn.alan.endswith("." + x) for x in firma.LINK_LISTESI)):
                return tara_site({**s, "baslangic": n}, dur, 1)
        return {**st, "durum": "atlandi", "notu": "link listesi sayfası; içinde firma sitesi yok"}
    if firma.PARK.search(sp["metin"][:5000]) and len(sp["metin"]) < 4000:
        return {**st, "durum": "park", "notu": "alan adı park edilmiş ya da satılık görünüyor"}
    with _alan_kilit:
        sahip = _alanlar.setdefault(k.anahtar, site)
    if sahip != site:
        return {**st, "durum": "kopya", "kopya": sahip, "notu": f"aynı siteye gidiyor: {sahip}"}

    # Betikle açılan site: ana sayfa gerçek tarayıcıda; metin belirgin artarsa site REA ile okunur
    rea_modu, ana_yontem, ana_ek = False, "duz", ""
    kelime = len(sp["metin"].split())
    if TARAYICI and (kelime < 120 or (firma.JS_KABUK.search(h[:200000]) and kelime < 400)):
        st["istek"] += 1
        yk = tarayici.ac(ana, kilit_bekle=900)
        if yk.engel:
            return {**st, "durum": "engel", "notu": "tarayıcıda bot doğrulaması göründü; geçilmedi"}
        if yk.ok and yk.html:
            sp2 = firma._sayfa(yk.html, ana)
            if len(sp2["metin"].split()) > kelime * 1.3 + 20:
                h, sp, rea_modu, ana_yontem = yk.html, sp2, True, "rea"
                ana_ek = "\n".join(yk.json_metin)[:4000]

    o = tr_orani(sp["metin"])
    attr_ana = dil_kodu(sp["s"].css("html::attr(lang)").get() or "")
    tercih = "tr" if (o or 0) >= 0.004 or attr_ana == "tr" or "tr" in hreflang(sp["s"], ana) else attr_ana
    st["dil"] = tercih

    p_ana = urllib.parse.urlsplit(ana)
    ana_host, https = p_ana.hostname, p_ana.scheme == "https"
    son_istek = {p_ana.netloc: time.time()}
    kuyruk, sira, cesit = [], itertools.count(), collections.Counter()
    gorulen, getirilen, kaydedilen, hashler = {anahtar(ana)}, {anahtar(ana)}, set(), set()
    hostlar, sayac = set(), collections.Counter()

    def ekle(u: str, derinlik: int, kaynak: str):
        u = normal(u)
        if not u or derinlik > DERINLIK or not k.icinde(u):
            return
        p = urllib.parse.urlsplit(u)
        if https and p.scheme == "http" and p.hostname == ana_host:
            u = "https" + u[4:]
            p = urllib.parse.urlsplit(u)
        a = anahtar(u)
        if a in gorulen:
            return
        gorulen.add(a)
        if UZANTI_ATLA.search(p.path) or tuzak(p.path):
            return
        if p.query:
            if EYLEM_PARAM.search(p.query):
                return
            cesit[p.netloc + p.path] += 1
            if cesit[p.netloc + p.path] > SORGU_CESIT:
                return
        d = url_dili(u, k)
        if tercih and d and d not in (tercih, "tr"):
            return
        pdf = p.path.lower().endswith(".pdf")
        if pdf and sayac["pdf"] >= PDF_SINIR:
            return
        if not ag.izinli(u):
            return
        if p.hostname not in hostlar and p.hostname != ana_host and not pdf:   # yeni alt alan adı: kökü de sıraya
            hostlar.add(p.hostname)
            ekle(f"{p.scheme}://{p.netloc}/", derinlik, "alt alan")
        heapq.heappush(kuyruk, (derinlik, pdf, p.path.count("/"), next(sira), u, kaynak))

    def bekle(u: str):
        host = urllib.parse.urlsplit(u).netloc
        try:
            cd = float(ag._robot(u).crawl_delay(ag.UA) or 0)
        except Exception:
            cd = 0.0
        kalan = son_istek.get(host, 0) + max(ag.ARA, cd) - time.time()
        if kalan > 0:
            dur.wait(kalan)
        son_istek[host] = time.time()

    def getir(u: str, pdf: bool = False, harita: bool = False):
        bekle(u)
        if dur.is_set():
            raise Bitir("durduruldu")
        st["istek"] += 1
        try:
            if pdf:
                y_ = ag.al(u, zaman=30, max_bayt=15_000_000, gevsek_tls=True, ikili=True, turler=r"pdf|octet-stream")
            elif harita:
                y_ = ag.al(u, zaman=20, max_bayt=6_000_000, gevsek_tls=True, turler=r"xml|text/plain")
            else:
                y_ = ag.al(u, zaman=15, gevsek_tls=True, turler=r"html")
            sayac["hata"] = sayac["yasak"] = 0
            return y_
        except ag.EngelRobots:
            return None
        except ag.EngelKoruma as e:
            if re.search(r"HTTP 40[13]", str(e)):          # tek sayfa kapalı olabilir; art arda üçse site kapalı
                sayac["yasak"] += 1
                if sayac["yasak"] >= 3:
                    raise Bitir("site sayfalara izin vermiyor (art arda 401/403), bırakıldı") from None
                return None
            raise Bitir(f"bot koruması göründü, bırakıldı ({e})") from None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise Bitir("site çok istek uyarısı verdi (HTTP 429), bırakıldı") from None
            if e.code >= 500:
                _hata()
            return None
        except ValueError as e:
            if not (pdf or harita) and "pdf" in str(e).lower():
                raise PdfImis() from None
            return None
        except Exception:
            _hata()
            return None

    def _hata():
        sayac["hata"] += 1
        if sayac["hata"] >= 8:
            raise Bitir("site art arda yanıt vermedi, bırakıldı")

    def kaydet(u, tur, baslik, aciklama, metin, derinlik, kaynak, yontem):
        st["sayfalar"].append({"url": u, "tur": tur, "baslik": (baslik or "")[:300], "aciklama": (aciklama or "")[:500],
                               "dil": "tr" if (tr_orani(metin) or 0) >= 0.004 else "", "metin": metin,
                               "derinlik": derinlik, "kaynak": kaynak, "yontem": yontem})

    def html_isle(u, h_, derinlik, kaynak, rea=True, yontem="duz", ek=""):
        sp_ = firma._sayfa(h_, u)
        metin = ana_metin(h_, u, sp_["s"])
        kel = len(metin.split())
        if (rea and rea_modu and sayac["rea"] < REA_SINIR
                and (kel < 120 or (firma.JS_KABUK.search(h_[:200000]) and kel < 400))):
            sayac["rea"] += 1
            st["istek"] += 1
            yk_ = tarayici.ac(u, bekle_ms=2500, kilit_bekle=900)
            if yk_.engel:
                raise Bitir("tarayıcıda bot doğrulaması göründü, bırakıldı")
            if yk_.ok and yk_.html:
                sp2_ = firma._sayfa(yk_.html, u)
                m2 = ana_metin(yk_.html, u, sp2_["s"])
                if len(m2.split()) > kel * 1.3 + 20:
                    sp_, metin, yontem, ek = sp2_, m2, "rea", "\n".join(yk_.json_metin)[:4000]
        sel = sp_["s"]
        for d, au in hreflang(sel, u).items():      # dil kopyaları: tercih edilen ve Türkçe sıraya, ötekiler atlanır
            if d in (tercih, "tr"):
                ekle(au, derinlik, "dil")
            else:
                gorulen.add(anahtar(au))
        if yabanci(sp_["metin"], dil_kodu(sel.css("html::attr(lang)").get() or ""), url_dili(u, k), tercih):
            return
        can = normal(sel.css('link[rel~="canonical"]::attr(href)').get() or "", u)
        if can and k.icinde(can) and anahtar(can) != anahtar(u):
            if anahtar(can) in kaydedilen:
                return
            gorulen.add(anahtar(can))
        else:
            can = ""
        if ek:
            metin = (metin + "\n" + ek)[:METIN_SINIR]
        if len(metin.split()) >= 15 or derinlik == 0:
            hs = _ozet_hash(metin)
            if hs not in hashler:
                hashler.add(hs)
                kaydedilen.update({anahtar(u)} | ({anahtar(can)} if can else set()))
                aciklama = sp_["meta"].get("description") or sp_["meta"].get("og:description") or ""
                kaydet(u, "html", sp_["baslik"], aciklama, metin, derinlik, kaynak, yontem)
                sayac["html"] += 1
        for link, _ in sp_["linkler"]:
            ekle(link, derinlik + 1, "link")

    def pdf_isle(u, ham, derinlik, kaynak):
        metin, ocr_mu = ocr.pdf(ham, sayfa=30, ocr_sayfa=2)
        metin = metin[:METIN_SINIR]
        if len(metin.split()) < 30:
            return
        hs = _ozet_hash(metin)
        if hs in hashler:
            return
        hashler.add(hs)
        kaydedilen.add(anahtar(u))
        sayac["pdf"] += 1
        ad_ = urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit("/", 1)[-1])
        kaydet(u, "pdf", ad_, "", metin, derinlik, kaynak, "ocr" if ocr_mu else "pdf")

    try:
        html_isle(ana, h, 0, "ana", rea=False, yontem=ana_yontem, ek=ana_ek)
        haritadaki = harita(ana, k, getir, dur)
        st["harita"] = len(haritadaki)
        for hu in haritadaki:
            ekle(hu, 2, "harita")
        while kuyruk and not dur.is_set():
            if time.time() - t0 > SITE_SURE:
                st["notu"] = f"süre sınırı ({SITE_SURE // 60} dk) doldu"
                break
            if st["istek"] >= ISTEK_SINIR:
                st["notu"] = "istek sınırı doldu"
                break
            if sayac["html"] >= SAYFA_SINIR and (sayac["pdf"] >= PDF_SINIR or not any(x[1] for x in kuyruk)):
                break
            derinlik, pdf, _, _, u, kaynak = heapq.heappop(kuyruk)
            if anahtar(u) in getirilen or (pdf and sayac["pdf"] >= PDF_SINIR) or (not pdf and sayac["html"] >= SAYFA_SINIR):
                continue
            getirilen.add(anahtar(u))
            try:
                y = getir(u, pdf=pdf)
            except PdfImis:
                getirilen.discard(anahtar(u))
                heapq.heappush(kuyruk, (derinlik, True, 0, next(sira), u, kaynak))
                continue
            if y is None:
                continue
            son = normal(y.son) or u
            if anahtar(son) != anahtar(u):
                if not k.icinde(son) or anahtar(son) in getirilen:
                    continue
                getirilen.add(anahtar(son))
                gorulen.add(anahtar(son))
            try:
                if pdf:
                    pdf_isle(son, y.ham, derinlik, kaynak)
                elif y.metin.strip():
                    html_isle(son, y.metin, derinlik, kaynak)
            except Bitir:
                raise
            except Exception:
                sayac["isleme_hatasi"] += 1
    except Bitir as e:
        st["notu"] = str(e)
    st["sayfalar"] = kalip_sil(st["sayfalar"])
    st["hostlar"] = sorted({urllib.parse.urlsplit(p["url"]).hostname for p in st["sayfalar"]})
    if not st["sayfalar"]:
        st["durum"] = "bos"
        st["notu"] = st["notu"] or "okunabilir metin çıkmadı"
    return st


# ---------------- veritabanı ----------------
SEMA = """
create table if not exists site(
  site text primary key, firmalar text, eski_durum text, baslangic text,
  durum text not null default 'bekliyor', notu text, kopya text, ana text, alan text, dil text,
  sayfa int default 0, pdf int default 0, bayt int default 0, istek int default 0, harita int default 0,
  hostlar text, basla real, bitis real);
create index if not exists site_durum on site(durum);
create table if not exists sayfa(
  id integer primary key, site text not null, url text not null, tur text, baslik text, aciklama text, dil text,
  metin text, kelime int, derinlik int, kaynak text, yontem text, alindi real, unique(site, url));
create index if not exists sayfa_site on sayfa(site);
create virtual table if not exists sayfa_fts using fts5(baslik, metin, content='', contentless_delete=1,
  tokenize='unicode61 remove_diacritics 2');
"""


def db() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=60, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("pragma journal_mode=wal")
    c.execute("pragma synchronous=normal")
    c.executescript(SEMA)
    return c


def kaynak_siteler() -> list[dict]:
    """ostim.db'den (salt okunur) firma web adresleri ve önceki okuma durumu."""
    c = sqlite3.connect(f"file:{KAYNAK}?mode=ro", uri=True, timeout=60)
    try:
        siteler = {}
        for url, ad, veri in c.execute("select url, ad, veri from firma_detay where durum='ok'"):
            try:
                webler = json.loads(veri).get("web") or []
            except Exception:
                continue
            for k in dict.fromkeys(firma.site_kok(w) for w in ([webler] if isinstance(webler, str) else webler)):
                if k and firma.site_uygun(k):
                    siteler.setdefault(k, {"site": k, "firmalar": []})["firmalar"].append([url, ad])
        for site, veri, durum in c.execute("select site, veri, durum from web_profil"):
            if site in siteler:
                try:
                    son = json.loads(veri).get("son_adres") or ""
                except Exception:
                    son = ""
                siteler[site].update(eski_durum=durum, son_adres=son)
        return list(siteler.values())
    finally:
        c.close()


def hazirla(c: sqlite3.Connection):
    for s in kaynak_siteler():
        eski, firmalar = s.get("eski_durum"), json.dumps(s["firmalar"], ensure_ascii=False)
        atla = eski in ATLA_ESKI
        c.execute("insert or ignore into site(site, firmalar, eski_durum, baslangic, durum, notu) values (?,?,?,?,?,?)",
                  (s["site"], firmalar, eski, s.get("son_adres") or s["site"], "atlandi" if atla else "bekliyor",
                   f"önceki okumada: {eski}" if atla else None))
        c.execute("update site set firmalar=? where site=?", (firmalar, s["site"]))
    c.execute("update site set durum='bekliyor' where durum='calisiyor'")
    c.commit()
    for r in c.execute("select alan, site from site where durum='ok' and alan is not null"):
        _alanlar.setdefault(r["alan"], r["site"])


def yaz(c: sqlite3.Connection, st: dict):
    sayfalar = st.get("sayfalar") or []
    with _yaz_kilit:
        try:
            eski = [(r[0],) for r in c.execute("select id from sayfa where site=?", (st["site"],))]
            c.executemany("delete from sayfa_fts where rowid=?", eski)
            c.execute("delete from sayfa where site=?", (st["site"],))
            simdi = time.time()
            for p in sayfalar:
                cur = c.execute(
                    "insert or ignore into sayfa(site,url,tur,baslik,aciklama,dil,metin,kelime,derinlik,kaynak,yontem,alindi)"
                    " values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (st["site"], p["url"], p["tur"], p["baslik"], p["aciklama"], p["dil"], p["metin"],
                     len(p["metin"].split()), p["derinlik"], p["kaynak"], p["yontem"], simdi))
                if cur.rowcount:
                    c.execute("insert into sayfa_fts(rowid, baslik, metin) values (?,?,?)",
                              (cur.lastrowid, katla(f"{p['baslik']} {p['aciklama']}"), katla(p["metin"])))
            c.execute("update site set durum=?, notu=?, kopya=?, ana=?, alan=?, dil=?, sayfa=?, pdf=?, bayt=?, istek=?,"
                      " harita=?, hostlar=?, bitis=? where site=?",
                      (st["durum"], st.get("notu") or None, st.get("kopya") or None, st.get("ana") or None,
                       st.get("alan") or None, st.get("dil") or None, sum(p["tur"] == "html" for p in sayfalar),
                       sum(p["tur"] == "pdf" for p in sayfalar), sum(len(p["metin"]) for p in sayfalar),
                       st.get("istek", 0), st.get("harita", 0), json.dumps(st.get("hostlar") or []), simdi, st["site"]))
            c.commit()
        except Exception:
            c.rollback()
            raise


def satir(st: dict, sure: float):
    s = st["site"].split("//")[-1][:50]
    if st["durum"] == "ok":
        html = sum(p["tur"] == "html" for p in st["sayfalar"])
        ek = [f"{html} sayfa"] + ([f"{len(st['sayfalar']) - html} PDF"] if len(st["sayfalar"]) > html else [])
        ek += [f"{len(st['hostlar'])} host"] if len(st["hostlar"]) > 1 else []
        ek += [f"haritada {st['harita']}"] if st.get("harita") else []
        ek += [f"dil {st['dil']}"] if st.get("dil") else []
        print(f"✓ {s}: {', '.join(ek)} · {st['istek']} istek · {sure / 60:.1f} dk"
              + (f" · {st['notu']}" if st.get("notu") else ""), flush=True)
    else:
        print(f"✗ {s}: {st['durum']} · {(st.get('notu') or '')[:140]} · {sure:.0f} sn", flush=True)


def _isci(c: sqlite3.Connection, q: queue.Queue):
    while not _dur.is_set():
        try:
            s = q.get_nowait()
        except queue.Empty:
            return
        with _yaz_kilit:
            c.execute("update site set durum='calisiyor', basla=? where site=?", (time.time(), s["site"]))
            c.commit()
        t = time.time()
        try:
            st = tara_site(s, _dur)
        except Exception as e:
            traceback.print_exc()
            st = {"site": s["site"], "durum": "hata", "notu": f"{type(e).__name__}: {e}"[:300], "sayfalar": []}
        if _dur.is_set():                    # yarım kalan site sonraki çalışmada baştan okunur
            with _yaz_kilit:
                c.execute("update site set durum='bekliyor' where site=?", (s["site"],))
                c.commit()
            return
        try:
            yaz(c, st)
        except Exception:
            traceback.print_exc()
            continue
        satir(st, time.time() - t)


def ozet(c: sqlite3.Connection) -> str:
    say = dict(c.execute("select durum, count(*) from site group by durum").fetchall())
    n, pdf, bayt = c.execute("select count(*), coalesce(sum(tur='pdf'),0), coalesce(sum(length(metin)),0) from sayfa").fetchone()
    son = c.execute("select count(*) from site where bitis > ?", (time.time() - 3600,)).fetchone()[0]
    kalan = say.get("bekliyor", 0) + say.get("calisiyor", 0)
    eta = f" · kalan {kalan} site ≈ {kalan / son:.1f} saat" if son and kalan else (f" · kalan {kalan} site" if kalan else "")
    return (" · ".join(f"{k} {v}" for k, v in sorted(say.items(), key=lambda x: -x[1]))
            + f"\n{n} sayfa ({pdf} PDF), {bayt / 1e6:.0f} MB metin · son 1 saatte {son} site{eta}")


def calis(paralel: int, sinir: int):
    c = db()
    hazirla(c)
    satirlar = c.execute("select site, firmalar, baslangic from site where durum='bekliyor' order by "
                         "case when eski_durum='ok' then 0 when eski_durum is null then 1 else 2 end, rowid").fetchall()
    if sinir:
        satirlar = satirlar[:sinir]
    q = queue.Queue()
    for r in satirlar:
        q.put({"site": r["site"], "firmalar": json.loads(r["firmalar"] or "[]"), "baslangic": r["baslangic"]})
    print(f"{len(satirlar)} site sırada · {paralel} paralel · tarayıcı (REA) {'var' if TARAYICI else 'yok'}", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: _dur.set())
    signal.signal(signal.SIGINT, lambda *_: _dur.set())
    isciler = [threading.Thread(target=_isci, args=(c, q), daemon=True) for _ in range(max(1, paralel))]
    for t in isciler:
        t.start()
    son_ozet = time.time()
    while any(t.is_alive() for t in isciler):
        time.sleep(2)
        if time.time() - son_ozet > 600:
            with _yaz_kilit:
                print("— " + ozet(c).replace("\n", " | "), flush=True)
            son_ozet = time.time()
    with _yaz_kilit:
        print(("durduruldu — " if _dur.is_set() else "bitti — ") + ozet(c).replace("\n", " | "), flush=True)


def tek(adres: str):
    c = db()
    for r in c.execute("select alan, site from site where durum='ok' and alan is not null"):
        _alanlar.setdefault(r["alan"], r["site"])
    k = firma.site_kok(adres)
    r = c.execute("select site, firmalar, baslangic from site where site=?", (k,)).fetchone()
    if not r:
        c.execute("insert into site(site, firmalar, baslangic) values (?,?,?)", (k, "[]", k))
        c.commit()
    s = {"site": k, "firmalar": json.loads(r["firmalar"] or "[]") if r else [], "baslangic": r["baslangic"] if r else k}
    t = time.time()
    st = tara_site(s, _dur)
    yaz(c, st)
    satir(st, time.time() - t)
    for p in st["sayfalar"]:
        print(f"  {p['tur']:4} {len(p['metin'].split()):5} kel {p['dil'] or '--'} {p['yontem']:3} d{p['derinlik']} "
              f"{p['kaynak']:8} {p['url'][:110]}")


def ara(sorgu: str, n: int = 10):
    c = db()
    terim = list(dict.fromkeys(t for t in re.findall(r"[0-9a-z]+", katla(sorgu)) if len(t) >= 2))[:12]
    if not terim:
        print("sorgu boş")
        return
    fts = " OR ".join(f'"{t}"*' if len(t) >= 4 else f'"{t}"' for t in terim)
    rows = c.execute("select s.id, s.site, s.url, s.baslik, s.metin, m.puan from (select rowid, bm25(sayfa_fts, 3.0, 1.0)"
                     " as puan from sayfa_fts where sayfa_fts match ? order by puan limit 400) m join sayfa s on s.id=m.rowid"
                     " order by m.puan", (fts,)).fetchall()
    gor = set()
    for r in rows:
        if r["site"] in gor:
            continue
        gor.add(r["site"])
        f = c.execute("select firmalar from site where site=?", (r["site"],)).fetchone()
        adlar = ", ".join(x[1] for x in json.loads(f["firmalar"] or "[]")[:2]) if f else ""
        kat = katla(r["metin"])
        i = min([j for j in (kat.find(t) for t in terim) if j >= 0] or [0])
        print(f"{r['puan']:7.2f}  {adlar or r['site']}\n         {r['url'][:120]}\n         "
              f"{' '.join(r['metin'][max(0, i - 80): i + 220].split())}\n")
        if len(gor) >= n:
            break


def main():
    ap = argparse.ArgumentParser(description="Firma sitelerini geniş tarama ve tam metin arama")
    alt = ap.add_subparsers(dest="komut", required=True)
    a = alt.add_parser("calis")
    a.add_argument("--paralel", type=int, default=8)
    a.add_argument("--sinir", type=int, default=0)
    s = alt.add_parser("site")
    s.add_argument("adres")
    s.add_argument("--dizin", action="store_true", help="crawl even if the domain is on the directory skip list")
    alt.add_parser("durum")
    b = alt.add_parser("ara")
    b.add_argument("sorgu")
    b.add_argument("-n", type=int, default=10)
    x = ap.parse_args()
    if x.komut == "calis":
        calis(x.paralel, x.sinir)
    elif x.komut == "site":
        if x.dizin:
            DIZIN_IZIN.add(kapsam_bul(normal(x.adres) or x.adres).alan)
        tek(x.adres)
    elif x.komut == "durum":
        print(ozet(db()))
    else:
        ara(x.sorgu, x.n)


if __name__ == "__main__":
    main()
