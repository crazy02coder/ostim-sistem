"""OSTİM sitelerinin ortak altyapısı için ayrıştırıcılar (Scrapling ile).

ostim.org.tr ve küme siteleri (ostimsavunma.org, htk.org.tr, isim.org.tr, ...)
aynı içerik sistemini kullanıyor: firma kartları, firma künye sayfası, haber
kartları hepsinde aynı yapıda. Tek ayrıştırıcı hepsini kapsar; siteye özel yama yok.
"""
import json
import html as _html
import re
import urllib.parse

from scrapling.parser import Selector

TARIH = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})")


def temiz(s) -> str:
    return re.sub(r"\s+", " ", _html.unescape(str(s or ""))).strip()


def _metin(el) -> str:
    return temiz(el.get_all_text(separator=" ", strip=True)) if el is not None else ""


def iso_tarih(s: str):
    m = TARIH.search(s or "")
    if not m:
        return None
    g, a, y = m.groups()
    return f"{y}-{int(a):02d}-{int(g):02d}"


def _yol(href: str) -> str:
    return (href or "").split("?")[0].split("#")[0].rstrip("/")


def kartlar(h: str, site: str) -> list[dict]:
    """Firma liste sayfası (küme /firmalar ya da ostim.org.tr /sektorler/...) kartları."""
    s = Selector(h, url=site)
    out = {}
    for a in s.css('a[href^="/firmalar/"]'):
        baslik = a.css(".listCompanyTitle")
        if not baslik:
            continue
        yol = _yol(a.attrib.get("href", ""))
        if yol.count("/") != 2:          # /firmalar/slug dışındaki alt sayfaları alma
            continue
        url = site.rstrip("/") + yol
        tel = a.css(".listCompanyPhone")
        mail = a.css(".listCompanyMail")
        img = a.css("img::attr(src)").get()
        out[url] = {"url": url, "ad": _metin(baslik[0]) or temiz(a.attrib.get("title")),
                    "telefon": _metin(tel[0]) if tel else "", "eposta": _metin(mail[0]) if mail else "",
                    "logo": urllib.parse.urljoin(site, img) if img else ""}
    if not out:                          # layout changed: learned rule
        import kural
        return [{**k, "telefon": "", "eposta": "", "logo": ""} for k in kural.kartlar(h, site, "uye")]
    return list(out.values())


def sonraki_sayfa_var(h: str, sayfa: int) -> bool:
    return f"page={sayfa + 1}" in h


def detay(h: str, url: str) -> dict:
    """Firma künye sayfası: telefon, adres, e-posta, web, faaliyet, üyelik, sertifika, tanıtım."""
    s = Selector(h, url=url)
    ad = _metin(s.css("h1").first) if s.css("h1") else ""
    og = {m.attrib.get("property", "")[3:]: temiz(m.attrib.get("content")) for m in s.css('meta[property^="og:"]')}
    subeler, web, faaliyet, uyelik, sertifika = [], [], [], [], []
    for p in s.css("p.bg-primary-dark, p.bg-secondary, p.bg-primary"):   # site temasına göre başlık rengi değişiyor
        baslik = _metin(p)
        kutu = p.next
        if kutu is None:
            continue
        b = baslik.lower()
        if "web" in b:
            web += [temiz(x) for x in kutu.css("a::attr(href)").getall() if x.startswith("http")]
        elif "faaliyet" in b or "sektör" in b or "sektor" in b:
            faaliyet += [t for t in (_metin(x) for x in kutu.css("a, p")) if t]
        elif "üyelik" in b or "uyelik" in b:
            uyelik += [temiz(x.attrib.get("title")) for x in kutu.css("a[title]") if x.attrib.get("title")]
        elif "sertifika" in b:
            sertifika += [temiz(x.attrib.get("title")) for x in kutu.css("[title]") if x.attrib.get("title")]
        else:   # Merkez / Şube / Fabrika: <strong>Etiket</strong><p>değer</p> ...
            sube, etiket = {"ad": baslik}, None
            for el in kutu.children:
                if el.tag == "strong":
                    etiket = _metin(el)
                elif el.tag == "p" and etiket:
                    mailler = [x[7:] for x in el.css("a::attr(href)").getall() if x.lower().startswith("mailto:")]
                    deger = mailler or [_metin(el)]
                    sube.setdefault(etiket, []).extend(d for d in deger if d)
            if len(sube) > 1:
                subeler.append(sube)
    aciklama_el = s.css(".companyDesc")
    aciklama = _metin(aciklama_el.first) if aciklama_el else ""
    logo = s.css(".logo-box-detail img::attr(src)").get() or ""

    def topla(*etiketler):
        out = []
        for sb in subeler:
            for k, v in sb.items():
                if k != "ad" and any(e in k.lower() for e in etiketler):
                    out += [x for x in v if x not in out]
        return out

    # Sayfadaki schema.org Organization kaydı (kutular okunamazsa yedek)
    ld_tel, ld_mail, ld_adr, ld_web = [], [], [], []
    for sc in s.css('script[type="application/ld+json"]::text').getall():
        try:
            j = json.loads(sc)
        except ValueError:
            continue
        for o in (j.get("@graph") or [j]) if isinstance(j, dict) else j:
            if not isinstance(o, dict) or o.get("@type") != "Organization" or o.get("url", "").rstrip("/") != url.rstrip("/"):
                continue
            cp = o.get("contactPoint") or {}
            cp = cp[0] if isinstance(cp, list) and cp else cp
            ld_tel += [temiz(cp.get("telephone"))] if isinstance(cp, dict) and cp.get("telephone") else []
            ld_mail += [temiz(cp.get("email"))] if isinstance(cp, dict) and cp.get("email") else []
            adr = o.get("address") or {}
            ld_adr += [temiz(adr.get("streetAddress"))] if isinstance(adr, dict) and adr.get("streetAddress") else []
            sa = o.get("sameAs") or []
            ld_web += [temiz(x) for x in ([sa] if isinstance(sa, str) else sa) if isinstance(x, str) and x.startswith("http")]

    def birlestir(a, b):
        return list(dict.fromkeys([x for x in a + b if x and x != "-"]))

    return {
        "url": url, "ad": ad or og.get("title", "").split("|")[0].strip(),
        "telefonlar": birlestir(topla("telefon", "tel", "gsm", "faks"), ld_tel),
        "adresler": birlestir(topla("adres"), ld_adr),
        "epostalar": birlestir(topla("posta", "mail"), ld_mail),
        "web": birlestir(web, ld_web),
        "faaliyet": list(dict.fromkeys(faaliyet)),
        "uyelikler": list(dict.fromkeys(uyelik)),
        "sertifikalar": list(dict.fromkeys(sertifika)),
        "aciklama": aciklama[:5000],
        "logo": urllib.parse.urljoin(url, logo) if logo else og.get("image", ""),
        "subeler": subeler,
        "urunler_url": url.rstrip("/") + "/urunler",
    }


def urunler(h: str, url: str) -> list[str]:
    """Firma ürün alt sayfasındaki ürün adları (varsa)."""
    s = Selector(h, url=url)
    adlar = []
    # sağ sütundaki ürün kartları (sol sütunda üyelik logoları var, onlar alınmaz)
    for kart in s.css('.col-lg-9 [class*="row-cols"] > div'):
        bas = kart.css("h1, h2, h3, h4, h5, h6, .card-title, [class*=title]")
        t = (_metin(bas.first) if bas else "") or temiz(kart.css("a::attr(title)").get()) \
            or temiz(kart.css("img::attr(alt)").get()) or _metin(kart)
        if t and 2 < len(t) < 120 and t not in adlar:
            adlar.append(t)
    return adlar[:60]


def haberler(h: str, site: str) -> list[dict]:
    """Haber kartları: başlık, tarih, görsel, adres."""
    s = Selector(h, url=site)
    out = {}
    for a in s.css('a[href*="/haberler/"]'):
        yol = _yol(a.attrib.get("href", ""))
        if not re.search(r"/haberler/[^/]+$", yol):
            continue
        url = urllib.parse.urljoin(site, yol)
        bas = a.css("h1, h2, h3, h4, h5, h6, .card-title, [class*=title]")
        baslik = _metin(bas.first) if bas else (temiz(a.attrib.get("title")) or temiz(a.css("img::attr(alt)").get()))
        if not baslik or len(baslik) < 8:
            continue
        img = a.css("img::attr(src)").get()
        onceki = out.get(url)
        if onceki and len(onceki["baslik"]) >= len(baslik):
            continue
        out[url] = {"url": url, "baslik": baslik, "tarih": iso_tarih(_metin(a)),
                    "gorsel": urllib.parse.urljoin(site, img) if img else ""}
    if not out:                          # layout changed: learned rule
        import kural
        return [{**k, "baslik": k["ad"], "tarih": None, "gorsel": ""} for k in kural.kartlar(h, site, "haber")]
    return list(out.values())


def _sayi(s: str):
    m = re.search(r"\d+", (s or "").replace(".", ""))
    return int(m.group(0)) if m else None


def sektorler(h: str, site: str) -> list[dict]:
    """ostim.org.tr sektörleri: [{url, ad, grup, sayi}]. 'Tüm X firmaları' grup sayfaları atlanır
    (alt sektörlerin toplamı; ikinci kez çekmeye gerek yok)."""
    s = Selector(h, url=site)
    out = {}
    for kart in s.css(".sector-card-col"):
        grup = _metin(kart.css(".sector-card-title").first) if kart.css(".sector-card-title") else ""
        for a in kart.css('a[href^="/sektorler/"]'):
            yol = _yol(a.attrib.get("href", ""))
            etiket = a.css(".dropdown-item-label-wrap")
            ad = _metin(etiket.first) if etiket else _metin(a)
            if not ad or ad.lower().startswith("tüm ") or yol.count("/") != 2:
                continue
            say = a.css(".dropdown-item-count")
            out.setdefault(site.rstrip("/") + yol, {"url": site.rstrip("/") + yol, "ad": ad, "grup": grup,
                                                     "sayi": _sayi(_metin(say.first)) if say else None})
    if not out:   # yapı değişirse düz bağlantılarla devam
        for a in s.css('a[href^="/sektorler/"]'):
            yol = _yol(a.attrib.get("href", ""))
            ad = re.sub(r"\s+\d+$", "", _metin(a))
            if ad and not ad.lower().startswith("tüm ") and yol.count("/") == 2:
                out.setdefault(site.rstrip("/") + yol, {"url": site.rstrip("/") + yol, "ad": ad, "grup": "", "sayi": None})
    return list(out.values())
