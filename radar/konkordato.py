"""Zincir radarı: konkordato ve iflas ilanlarını biriktirir.

Kaynak: konkordato.web.tr'nin yapay zekâ ajanlarına açık, anahtarsız API'si
(/api/ajan/ilanlar, robots.txt'de izinli) ve RSS akışı. Her sorgu en fazla
20 kayıt döner; bu yüzden düzenli çalışıp yeni gelenleri SQLite'a ekler.

Çalıştırma:  python radar/konkordato.py         (cron ile 6 saatte bir)
"""
import html
import json
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = Path(os.environ.get("OSTIM_DATA") or ROOT / "data") / "ostim.db"
API = "https://www.konkordato.web.tr/api/ajan/ilanlar"
RSS = "https://www.konkordato.web.tr/rss"
UA = {"User-Agent": "OSTIM-Radar/0.1"}
BEKLE = 3  # istekler arası saniye; siteye yük bindirmemek için

# Ankara öncelikli; OSTİM firmalarının çoğu orada kayıtlı. Ülke geneli son ilanlar da alınır.
SORGULAR = [
    {"il": "Ankara", "tur": "konkordato"},
    {"il": "Ankara", "tur": "iflas"},
    {"il": "Ankara"},
    {"tur": "konkordato"},
    {"tur": "iflas"},
    {},
]

ALANLAR = ["baslik", "tur", "kategori", "il", "sektor", "mahkeme", "dosya_no", "tarih"]


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists ilanlar(
        url text primary key, baslik text, tur text, kategori text, il text, sektor text,
        mahkeme text, dosya_no text, tarih text, kaynak text, alindi real)""")
    c.execute("create index if not exists ilanlar_tarih on ilanlar(tarih)")
    return c


def getir(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def api_cek(params: dict) -> list[dict]:
    q = urllib.parse.urlencode({**params, "limit": 20})
    return json.loads(getir(f"{API}?{q}")).get("sonuclar", [])


def rss_cek() -> list[dict]:
    root = ET.fromstring(getir(RSS))
    out = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        if link:
            out.append({"url": link, "baslik": (it.findtext("title") or "").strip()})
    return out


def kaydet(c, kayitlar: list[dict], kaynak: str) -> int:
    yeni = 0
    for k in kayitlar:
        url = k.get("url")
        if not url:
            continue
        var = c.execute("select kaynak from ilanlar where url=?", (url,)).fetchone()
        if var is None:
            c.execute(f"insert into ilanlar(url,{','.join(ALANLAR)},kaynak,alindi) values (?{',?' * len(ALANLAR)},?,?)",
                      (url, *[k.get(a) for a in ALANLAR], kaynak, time.time()))
            yeni += 1
        elif kaynak == "api" and var[0] == "rss":
            # RSS'ten sadece başlık gelmişti; API'nin ayrıntılı kaydıyla doldur
            c.execute(f"update ilanlar set {','.join(a + '=?' for a in ALANLAR)}, kaynak='api' where url=?",
                      (*[k.get(a) for a in ALANLAR], url))
    c.commit()
    return yeni


DETAY_URL = re.compile(r"^https://www\.konkordato\.web\.tr/ilan/\d+$")


def _metin(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def detay(url: str) -> dict:
    """Tek ilanın ayrıntısı (panelde tıklanınca). Sitenin yazdığı yorum metni alınmaz, sadece olgular."""
    if not DETAY_URL.match(url):
        raise ValueError("geçersiz ilan adresi")
    h = getir(url).decode("utf-8", "replace")
    bakis = {}
    for k, v in re.findall(r"<li><strong>([^<]+?):</strong>(.*?)</li>", h, re.S):
        bakis[_metin(k)] = _metin(v)
    gov = re.search(r'href="(https://www\.ilan\.gov\.tr/ilan/\d+[^"]*)"', h)
    sirket = re.search(r"https://www\.konkordato\.web\.tr/sirket/\d+", h)
    sayi = re.search(r"<strong>(\d+) resmî ilan</strong>", h)
    cizelge = []
    ol = re.search(r'<ol class="surec">(.*?)</ol>', h, re.S)
    for li in re.findall(r"<li class=\"surec__adim[^\"]*\">(.*?)</li>", ol.group(1) if ol else "", re.S):
        tarih = re.search(r'datetime="([\d-]+)"', li)
        tur = re.search(r'<p class="surec__tur">(.*?)</p>', li, re.S)
        meta = re.search(r'<p class="surec__meta">(.*?)</p>', li, re.S)
        link = re.search(r'href="(/ilan/\d+)"', li)
        cizelge.append({
            "tarih": tarih.group(1) if tarih else None,
            "tur": _metin(re.sub(r'<span class="surec__rozet">.*?</span>', "", tur.group(1), flags=re.S)) if tur else "",
            "meta": _metin(meta.group(1)) if meta else "",
            "url": "https://www.konkordato.web.tr" + link.group(1) if link else url,
            "bu": "surec__adim--bu" in li or not link,
        })
    ozet = re.search(r'<p class="idetay-ozet__metin">(.*?)</p>', h, re.S)
    degerlendirme = []
    sec = re.search(r'<section class="idetay-kart idetay-analiz">(.*?)</section>', h, re.S)
    if sec:
        govde = re.sub(r'<h2 class="idetay-kart__baslik">.*?</h2>', "", sec.group(1), flags=re.S)
        govde = re.sub(r'<p class="idetay-analiz__not">.*?</p>', "", govde, flags=re.S)
        for etiket, icerik in re.findall(r"<(h3|p)\b[^>]*>(.*?)</\1>", govde, re.S):
            m = _metin(icerik)
            if m:
                degerlendirme.append({"tip": "baslik" if etiket == "h3" else "paragraf", "metin": m})
    return {
        "url": url,
        "ozet": _metin(ozet.group(1)) if ozet else None,
        "degerlendirme": degerlendirme,
        "ilan_turu": bakis.get("İlan türü"),
        "asama": bakis.get("Güncel aşama"),
        "konum": bakis.get("Konum / sektör"),
        "mahkeme": bakis.get("Mahkeme"),
        "ilan_tarihi": bakis.get("İlan tarihi"),
        "resmi_url": gov.group(1) if gov else None,
        "sirket_url": sirket.group(0) if sirket else None,
        "ilan_sayisi": int(sayi.group(1)) if sayi else len(cizelge),
        "cizelge": cizelge,
    }


def calis(log=print, dur=None):
    """Tüm sorguları ve RSS'i çeker. log: ilerleme yazısı; dur(): True dönerse yarıda bırakır."""
    c = db()
    toplam = 0
    for p in SORGULAR:
        if dur and dur():
            break
        try:
            yeni = kaydet(c, api_cek(p), "api")
            toplam += yeni
            log(f"api {p or 'tümü'}: {yeni} yeni")
        except Exception as e:  # bir sorgu düşerse diğerleri devam etsin
            log("api hata", p, repr(e)[:120])
        time.sleep(BEKLE)
    try:
        yeni = kaydet(c, rss_cek(), "rss")
        toplam += yeni
        log(f"rss: {yeni} yeni")
    except Exception as e:
        log("rss hata", repr(e)[:120])
    n = c.execute("select count(*) from ilanlar").fetchone()[0]
    ozet = f"{toplam} yeni ilan, toplam {n}"
    log(ozet)
    return ozet


if __name__ == "__main__":
    calis()
