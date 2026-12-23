"""Puts the full text of every PDF on the OSTİM Vakfı site into the site archive (data/site.db).

The general crawler (site_tara.py) reads only the first 30 pages of a PDF and 8 PDFs per site; the foundation's books
are longer. Run after a crawl of that site, which replaces its rows: python radar/vakif_arsiv.py
Rows are updated in place, so page ids (and the vectors tied to them) stay valid. The old rows are saved first.
"""
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr
import site_tara as T

SITE = "https://www.ostimvakfi.com"
HOST = "www.ostimvakfi.com"
# Latin-5 text decoded as Latin-1 in one of the books
BOZUK = str.maketrans({"þ": "ş", "ý": "ı", "ð": "ğ", "Þ": "Ş", "Ý": "İ", "Ð": "Ğ"})


def al(u: str, en_cok: int) -> bytes:
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; archive-bot)"})
    with urllib.request.urlopen(r, timeout=60) as y:
        ham = y.read(en_cok + 1)
    if len(ham) > en_cok:
        raise ValueError("file too large")
    return ham


def baglantilar(c) -> dict[str, str]:
    """{pdf address: link text} from all known pages and the sitemap."""
    adres = {r[0] for r in c.execute("select url from sayfa where site=? and tur='html'", (SITE,))}
    try:
        adres |= set(re.findall(r"<loc>\s*([^<\s]+)", al(SITE + "/sitemap.xml", 5_000_000).decode("utf-8", "ignore")))
    except Exception as e:
        print("sitemap:", type(e).__name__)
    adres = sorted(u for u in adres if urllib.parse.urlsplit(u).hostname == HOST and not re.search(r"\.(pdf|jpe?g|png|xml)$", u, re.I))

    def bak(u):
        try:
            h = al(u, 5_000_000).decode("utf-8", "ignore")
        except Exception as e:
            print("page not read:", u, type(e).__name__)
            return []
        time.sleep(0.3)
        return [(urllib.parse.urljoin(u, html.unescape(m[1])), " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m[2])).split()))
                for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+\.pdf)["\'][^>]*>(.*?)</a>', h, re.I | re.S)]

    out: dict[str, str] = {}
    with ThreadPoolExecutor(3) as ex:
        for liste in ex.map(bak, adres):
            for p, ad in liste:
                if urllib.parse.urlsplit(p).hostname == HOST:
                    out[p] = out.get(p) or ad
    return out


def oku(ham: bytes) -> tuple[str, int, int]:
    """(text, pages, pages read by OCR). A page without a text layer is read from its picture."""
    with tempfile.TemporaryDirectory() as d:
        yol = os.path.join(d, "b.pdf")
        with open(yol, "wb") as fh:
            fh.write(ham)
        y = subprocess.run(["pdftotext", "-enc", "UTF-8", yol, "-"], capture_output=True, timeout=120)
        sayfalar = y.stdout.decode("utf-8", "ignore").split("\f")
        if sayfalar and not sayfalar[-1].strip():
            sayfalar.pop()

        def resim(i):
            on = os.path.join(d, f"s{i}")
            subprocess.run(["pdftoppm", "-r", "150", "-f", str(i + 1), "-l", str(i + 1), "-singlefile", "-png", yol, on],
                           capture_output=True, timeout=90)
            return i, ocr.temizle(ocr._tesseract(on + ".png")) if os.path.exists(on + ".png") else ""

        bos = [i for i, s in enumerate(sayfalar) if len(s.split()) < 8]
        n = 0
        with ThreadPoolExecutor(2) as ex:
            for i, m in ex.map(resim, bos):
                if len(m.split()) > len(sayfalar[i].split()):
                    sayfalar[i] = m
                    n += 1
    metin = "\n".join(" ".join(x.split()) for s in sayfalar for x in s.splitlines() if x.strip())
    metin = re.sub(r"(\w)[-\u00ad]\n(?=[a-zçğıöşü])", r"\1", metin)      # words split at the line end
    if metin.count("ý") + metin.count("þ") > 20:
        metin = metin.translate(BOZUK)
    return metin, len(sayfalar), n


def calis():
    c = T.db()
    pdfler, gorulen, yeni = baglantilar(c), set(), []
    print(len(pdfler), "PDF links", flush=True)
    for u, ad in pdfler.items():
        try:
            ham = al(u, 60_000_000)
            oz = hashlib.sha1(ham).hexdigest()
            if oz in gorulen or not ham.startswith(b"%PDF"):
                continue
            gorulen.add(oz)
            metin, sayfa, taranan = oku(ham)
        except Exception as e:
            print("not read:", u, type(e).__name__, e, flush=True)
            continue
        print(f"{ad or u}: {sayfa} pages, {taranan} by OCR, {len(metin)} letters", flush=True)
        if len(metin.split()) >= 30:
            yeni.append((u, ad or u.rsplit("/", 1)[-1], metin, "ocr" if taranan > sayfa / 2 else "pdf"))
    if not yeni:
        return
    eski = [dict(r) for r in c.execute("select * from sayfa where site=? and tur='pdf'", (SITE,))]
    yedek = T.DB.parent / f"vakif-pdf-yedek-{int(time.time())}.json"
    yedek.write_text(json.dumps(eski, ensure_ascii=False))
    var = {r["url"]: r for r in eski}
    with c:
        for u, ad, metin, yontem in yeni:
            e = var.get(u)
            if e and len(metin) < 0.8 * len(e["metin"]):
                print("kept the old text:", ad)
                continue
            if e:
                no = e["id"]
                c.execute("delete from sayfa_fts where rowid=?", (no,))
                c.execute("update sayfa set baslik=?, metin=?, kelime=?, yontem=?, alindi=? where id=?",
                          (ad, metin, len(metin.split()), yontem, time.time(), no))
            else:
                no = c.execute("insert into sayfa(site,url,tur,baslik,aciklama,dil,metin,kelime,derinlik,kaynak,yontem,alindi)"
                               " values (?,?,'pdf',?,'','tr',?,?,1,'link',?,?)",
                               (SITE, u, ad, metin, len(metin.split()), yontem, time.time())).lastrowid
            c.execute("insert into sayfa_fts(rowid, baslik, metin) values (?,?,?)", (no, T.katla(ad), T.katla(metin)))
        c.execute("update site set pdf=(select count(*) from sayfa where site=? and tur='pdf'),"
                  " bayt=(select sum(length(metin)) from sayfa where site=?) where site=?", (SITE, SITE, SITE))
    print("done;", len(yeni), "documents, backup", yedek.name, flush=True)


if __name__ == "__main__":
    calis()
