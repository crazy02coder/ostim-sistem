"""Gizli küme: OSTİM kümelerinin üye firmalarını ve faaliyet alanlarını çeker.

Kümelerin siteleri aynı altyapıda: /firmalar listesi (sayfa başı 300 kart) ve
clusterScopeId (faaliyet alanı) filtresi. Firma listesi bir kez, sonra her alan
için filtreli liste çekilir; böylece firma -> alanlar eşleşmesi çıkar.
robots.txt sadece /admin, /portal, /auth'u kapatıyor.

Çalıştırma:  python radar/kumeler.py          (haftada bir yeter)
"""
import html
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = Path(os.environ.get("OSTIM_DATA") or ROOT / "data") / "ostim.db"
UA = {"User-Agent": "OSTIM-Radar/0.1"}
BEKLE = 1.5

KUMELER = [
    ("ossa", "OSTİM Savunma ve Havacılık Kümelenmesi", "https://www.ostimsavunma.org"),
    ("htk", "Haberleşme Teknolojileri Kümelenmesi", "https://www.htk.org.tr"),
    ("isim", "İş ve İnşaat Makineleri Kümelenmesi", "https://www.isim.org.tr"),
    ("medikal", "OSTİM Medikal Sanayi Kümelenmesi", "https://www.medikalkume.com"),
    ("enerji", "OSTİM Yenilenebilir Enerji ve Çevre Teknolojileri Kümelenmesi", "https://www.ostimenerjik.com"),
    ("kaucuk", "OSTİM Kauçuk Teknolojileri Kümelenmesi", "https://www.kaucukteknolojileri.com"),
    ("arus", "Anadolu Raylı Ulaşım Sistemleri Kümelenmesi", "https://www.anadoluraylisistemler.org"),
]

KART = re.compile(r'<a title="[^"]*" href="(/firmalar/[^"?#]+)">.*?<p class="listCompanyTitle[^"]*">(.*?)</p>', re.S)
SECENEK = re.compile(r'<select name="clusterScopeId".*?</select>', re.S)
ALAN = re.compile(r'<option value="(\d+)">(.*?)</option>', re.S)


EK = {"san", "sanayi", "sanayii", "tic", "ticaret", "ltd", "limited", "sti", "şti", "a.ş", "aş", "as", "anonim",
      "şirketi", "sirketi", "ve", "ith", "ihr", "ithalat", "ihracat", "paz", "pazarlama", "inş", "müh", "ins"}


def anahtar(ad: str) -> str:
    """Ünvan karşılaştırma anahtarı: küçük harf, noktalama ve şirket eklerini at, ilk 2 anlamlı kelime."""
    s = (ad or "").replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"[^\w\s]", " ", s)
    kel = [k for k in s.split() if k not in EK and len(k) > 1]
    return " ".join(kel[:2])


def temiz(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def getir(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def kartlar(h: str, site: str) -> dict:
    """{url: name} from a member list page; falls back to the learned rule when the layout has changed."""
    out = {site + yol: temiz(ad) for yol, ad in KART.findall(h)}
    if out:
        return out
    import kural
    return {k["url"]: k["ad"] for k in kural.kartlar(h, site, "uye")}


def liste(site: str, **params) -> tuple[dict, str]:
    """Tüm sayfaları gezer; {url: ad} ve ilk sayfanın HTML'i döner."""
    import kural
    yol, sp = kural.yol(site, "uye", "/firmalar"), kural.sayfa_adi(site, "uye")
    firmalar, ilk, sayfa = {}, "", 1
    while sayfa <= 20:
        q = urllib.parse.urlencode({**params, sp: sayfa})
        h = getir(f"{site}{yol}{'&' if '?' in yol else '?'}{q}")
        ilk = ilk or h
        once = len(firmalar)
        firmalar.update(kartlar(h, site))
        time.sleep(BEKLE)
        if len(firmalar) == once or f"{sp}={sayfa + 1}" not in h:
            break
        sayfa += 1
    return firmalar, ilk


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript("""
    create table if not exists kumeler(kod text primary key, ad text, site text, firma_sayisi int, alindi real);
    create table if not exists kume_firma(kume text, url text, ad text, primary key(kume, url));
    create table if not exists firma_alan(kume text, url text, alan text, primary key(kume, url, alan));
    """)
    return c


def kume_cek(c, kod: str, ad: str, site: str, log=print, dur=None):
    firmalar, ilk = liste(site)
    sec = SECENEK.search(ilk)
    alanlar = [(i, temiz(a)) for i, a in ALAN.findall(sec.group(0))] if sec else []
    eslesme = []
    for alan_id, alan_ad in alanlar:
        if dur and dur():
            raise RuntimeError("durduruldu; eski veri korunuyor")
        try:
            uyeler, _ = liste(site, clusterScopeId=alan_id)
        except Exception as e:
            log(f"  {kod} alan {alan_ad} hata {e!r}"[:160])
            continue
        eslesme += [(kod, u, alan_ad) for u in uyeler]
        for u, a in uyeler.items():
            firmalar.setdefault(u, a)
    # A sudden drop means the page changed, not that members left: keep the old records and let the recipe check handle it
    eski = c.execute("select count(*) from kume_firma where kume=?", (kod,)).fetchone()[0]
    if eski >= 4 and len(firmalar) < eski * 0.5:
        raise RuntimeError(f"{len(firmalar)} firma geldi, kayıtlı {eski}; sayfa değişmiş olabilir, eski veri korunuyor")
    eski_alan = c.execute("select count(*) from firma_alan where kume=?", (kod,)).fetchone()[0]
    alan_koru = eski_alan >= 4 and len(eslesme) < eski_alan * 0.5
    # Başarılı çekişten sonra eskisini değiştir (yarım kalırsa eski veri durur)
    c.execute("delete from kume_firma where kume=?", (kod,))
    if alan_koru:
        log(f"  {kod}: alan eşleşmesi {eski_alan} yerine {len(eslesme)}; eski eşleşmeler korunuyor")
    else:
        c.execute("delete from firma_alan where kume=?", (kod,))
    c.executemany("insert or ignore into kume_firma values (?,?,?)", [(kod, u, a) for u, a in firmalar.items()])
    c.executemany("insert or ignore into firma_alan values (?,?,?)", eslesme)
    c.execute("insert or replace into kumeler values (?,?,?,?,?)", (kod, ad, site, len(firmalar), time.time()))
    c.commit()
    log(f"{kod}: {len(firmalar)} firma, {len(alanlar)} alan, {len(eslesme)} firma-alan eşleşmesi")
    return len(firmalar)


def calis(sadece=None, log=print, dur=None):
    c = db()
    biten, toplam = [], 0
    for kod, ad, site in KUMELER:
        if sadece and kod not in sadece:
            continue
        if dur and dur():
            break
        try:
            toplam += kume_cek(c, kod, ad, site, log=log, dur=dur)
            biten.append(kod)
        except Exception as e:  # bir küme düşerse diğerleri devam
            log(f"{kod} hata {e!r}"[:200])
    import kume_bilgi
    kume_bilgi.calis(sadece, log=log, dur=dur)
    return f"{len(biten)} küme güncellendi, {toplam} üyelik"


if __name__ == "__main__":
    import sys
    calis(sys.argv[1:] or None)
