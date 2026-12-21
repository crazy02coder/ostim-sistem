"""Firma profili: künye sayfası + firmanın kendi web sitesi.

Künye: küme siteleri ve ostim.org.tr firma sayfaları (ostim_cms.detay).
Web sitesi, basamak basamak (biri olmazsa sıradaki):
  1. Düz okuma: adres varyantları (www, http/https), eksik ara sertifika AIA ile tamamlanır.
  2. Tarayıcı (REA + Chromium): metni betikle yüklenen ya da düz istekte açılmayan siteler.
  3. Görsel yazı (Tesseract OCR): resim ağırlıklı sayfalar, sertifika ve katalog görselleri.
  4. Katalog (PDF): broşür ve katalog dosyaları; taranmışsa OCR.
  5. Alan adı açılmıyorsa .com <-> .com.tr denenir (firma adıyla doğrulanırsa); olmazsa internet
     araması (arama.py) resmi siteyi bulur.
Ayrıştırma: Scrapling, trafilatura (ana metin), extruct (JSON-LD/OpenGraph), phonenumbers.
Toplu taramada robots.txt'ye uyulur; panelde kullanıcı firmayı açınca birkaç sayfa kullanıcı
isteğiyle okunur. Bot koruması ya da CAPTCHA hiçbir durumda aşılmaz.
"""
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse

from scrapling.parser import Selector

import ag
import arama
import ocr
import ostim_cms as cms
import tarayici

try:
    import trafilatura
except Exception:  # kütüphane yoksa ana metin Scrapling'den
    trafilatura = None
try:
    import extruct
except Exception:
    extruct = None
try:
    import phonenumbers
except Exception:
    phonenumbers = None

DETAY_SURE = 30 * 86400
WEB_SURE = 60 * 86400

OSTIM_ALANLARI = ("ostim.org.tr", "ostimsavunma.org", "htk.org.tr", "isim.org.tr", "medikalkume.com",
                  "ostimenerjik.com", "kaucukteknolojileri.com", "anadoluraylisistemler.org")
SOSYAL = {"linkedin": ("linkedin.com",), "instagram": ("instagram.com",), "facebook": ("facebook.com",),
          "x": ("twitter.com", "x.com"), "youtube": ("youtube.com",)}
ALT_SAYFA = [
    ("hakkinda", re.compile(r"hakk[ıi]m[ıi]zda|kurumsal|about|biz-kimiz|biz kimiz|firma-profili|profil|company|who-we-are", re.I)),
    ("urunler", re.compile(r"[üu]r[üu]nler|products|hizmetler|services|faaliyet|kabiliyet|capabilit|solutions|[çc][öo]z[üu]mler", re.I)),
    ("iletisim", re.compile(r"ileti[şs]im|contact", re.I)),
    ("kalite", re.compile(r"kalite|sertifika|belgeler|certificat|quality|akreditasyon|accreditation", re.I)),
]
GUCLU = {"hakkinda": re.compile(r"hakk[ıi]m[ıi]zda|about|biz-kimiz|biz kimiz|who-we-are|firma-profili", re.I),
         "urunler": re.compile(r"[üu]r[üu]nler|products|hizmetlerimiz|services", re.I)}
_BOS_SATIR = re.compile(r"l[üu]tfen\s.{0,40}se[çc]iniz|detaylar[ıi]\s+g[öo]r[üu]nt[üu]lemek|javascript|cookie|çerez|tüm hakları saklı|"
                        r"all rights reserved|sepete ekle|giriş yap|üye ol", re.I)


def _temiz_metin(t: str) -> str:
    """Menü/çerez/"kategori seçiniz" gibi satırları atar; aynı satırı bir kez bırakır."""
    out, gorulen = [], set()
    for sat in re.split(r"\n+", t or ""):
        s_ = sat.strip()
        if not s_ or s_ in gorulen or _BOS_SATIR.search(s_) and len(s_.split()) < 25:
            continue
        gorulen.add(s_)
        out.append(s_)
    return "\n".join(out)


# Yolu önemli olan siteler: adres köke indirilmez (linktr.ee/firma, sites.google.com/view/firma)
YOLLU = ("linktr.ee", "sites.google.com", "wixsite.com", "business.site", "blogspot.com", "bio.link", "linkr.bio",
         "beacons.ai", "webnode.com.tr", "webnode.com")
LINK_LISTESI = ("linktr.ee", "bio.link", "linkr.bio", "beacons.ai")
JS_KABUK = re.compile(r"""id=["'](?:root|app|__next|__nuxt|q-app)["'][^>]*>\s*</div>|enable javascript|javascript['’]?i etkinle|"""
                      r"wix-thunderbolt|ng-version=|data-reactroot", re.I)
GORSEL_ATLA = re.compile(r"logo|icon|ikon|favicon|sprite|flag|bayrak|avatar|loading|spinner|arrow|social|whatsapp|"
                         r"facebook|instagram|linkedin|twitter|youtube|placeholder|blank|pixel|banner-bg|pattern|shape|"
                         r"\.svg(\?|$)|\.ico(\?|$)", re.I)
GORSEL_DEGERLI = re.compile(r"sertifika|certificat|belge|\biso|aqap|katalog|catalog|bro[şs][üu]r|brochure|[üu]r[üu]n|"
                            r"product|kapasite|capabilit|makine|machine|referans|hizmet|service", re.I)
KATALOG = re.compile(r"katalog|catalog|bro[şs][üu]r|brochure|[üu]r[üu]n|product|tan[ıi]t[ıi]m|sunum|presentation|kalite|"
                     r"sertifika|certificat|\biso|aqap|referans|kapasite|capabilit|profil", re.I)
PARK = re.compile(r"domain (?:is )?for sale|bu alan ad[ıi] sat[ıi]l[ıi]k|parked domain|buy this domain|hugedomains|"
                  r"sedo\.com|alan ad[ıi] kiral[ıi]k|this domain has expired|alan ad[ıi]n[ıi]n s[üu]resi dolmu[şs]", re.I)

SERTIFIKA = [
    ("AS 9100", r"\b(?:AS|EN)[\s\-]?9100"), ("NADCAP", r"\bNADCAP\b"), ("IATF 16949", r"\b(?:IATF|ISO/TS)[\s\-]?16949"),
    ("OHSAS 18001", r"\bOHSAS[\s\-]?18001"), ("EN 15085", r"\bEN[\s\-]?15085"), ("EN 1090", r"\bEN[\s\-]?1090\b"),
    ("IRIS / ISO 22163", r"\bIRIS\b|\b22163\b"), ("ATEX", r"\bATEX\b"), ("TSE", r"\bTSE\b|\bTSEK\b"),
    ("CE", r"\bCE[\s\-](?:belge|işaret|marking|certif|sertifika|uygunluk)"), ("MIL-STD", r"\bMIL[\s\-]STD"),
    ("NATO / NCAGE", r"\bNCAGE\b|\bNATO\s+(?:stok|tedarik|code)"), ("DO-178", r"\bDO[\s\-]?178"),
]
ISO = re.compile(r"\bISO(?:/IEC)?[\s\-/]*(\d{4,5})(?![\d])", re.I)
AQAP = re.compile(r"\bAQAP[\s\-]?(\d{4})", re.I)
NCAGE = re.compile(r"\bNCAGE(?:\s*(?:kodu|code|no))?\s*[:\-]?\s*([A-Z0-9]{5})\b")
KURULUS = re.compile(r"\b(19[2-9]\d|20[0-2]\d)\s*(?:yılında|yılından|senesinde)?\s*(?:kurul|faaliyete|temel)|"
                     r"(?:since|founded in|established in|kuruluş)\s*:?\s*(19[2-9]\d|20[0-2]\d)", re.I)
EPOSTA = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,10}")

# Yetenek etiketleri: zincir hesabında alan adı gibi kullanılır (adlar ZINCIR anahtarlarını içerir)
YETENEK = {
    "Talaşlı imalat": ["talaşlı", "cnc", "torna", "freze", "işleme merkezi", "machining", "5 eksen", "5-axis"],
    "Döküm": [r"re:\bdöküm(?!an|antasyon|ent)", r"re:\bdökümhane", r"re:(?<![a-z])casting\b", "foundry"],
    "Dövme": ["dövme", "forging"],
    "Sac işleme": [r"\bsac\b", "abkant", "lazer kesim", "laser cutting", "sheet metal", "büküm"],
    # "kaynak" tek başına "kaynak/kaynaklar/insan kaynakları" (source) demek de olabilir; yalnız kaynak işi bağlamı sayılır
    "Kaynak": [r"re:\bkaynak(?:lı|li)?\s+(?:imalat|işle|işçi|makin|robot|atölye|hizmet|teknoloji|uygulama|üretim|konstrüksiyon|montaj|kalite|teli|dikiş|prosedür|yöntem|operatör)",
               r"re:\b(?:mig|mag|tig|argon|gazaltı|gaz altı|punta|lazer|robotik|tozaltı|toz altı|sürtünme|örtülü elektrot)(?:\s*/\s*\w+)?\s+kayna[kğ]", r"re:\bkaynakçı", r"re:\bkaynaklı\s+(?:imalat|konstrüksiyon|parça|birleştirme|çelik)",
               "welding", "welded"],
    "Kalıp": [r"re:kalıp(?!er)", "mould", "mold making", "tooling"],
    "Plastik enjeksiyon": ["plastik enjeksiyon", "injection mold", "plastik parça"],
    "Kauçuk / sızdırmazlık": ["kauçuk", "rubber", "elastomer", "sızdırmazlık", r"re:\bconta(?!ct|in|mi)"],
    "Kompozit": ["kompozit", "composite", "karbon fiber", "carbon fiber", "cam elyaf"],
    "Isıl işlem": ["ısıl işlem", "heat treatment", "sertleştirme", "nitrasyon"],
    "Yüzey işlem": ["kaplama", "eloksal", "anodiz", "galvaniz", "coating", "kumlama", "toz boya", "elektrostatik boya", "boyahane"],
    "Elektronik kart": ["elektronik kart", r"\bpcb", r"\bsmd\b", "pcba", "dizgi"],
    "Kablaj": ["kablaj", "kablo demeti", r"re:\b(?:wir(?:e|ing)|cable) harness"],
    "Elektromekanik": ["elektromekanik", "electromechanical", r"\bservo"],
    "Yazılım": ["yazılım", "software", r"re:\bgömülü\s+(?:yazılım|sistem|donanım)", r"re:\bembedded\s+(?:software|system|electronic|hardware)"],
    "Hidrolik / pnömatik": ["hidrolik", "pnömatik", "hydraulic", "pneumatic"],
    "Optik / elektro-optik": ["optik", "optic", "termal kamera", r"\blens"],
    "RF / haberleşme": [r"\brf\b", "anten", "antenna", "haberleşme", "telsiz", "radar"],
    "Test / ölçüm": [r"\btest\b", "ölçüm", "kalibrasyon", r"\bcmm\b", "metroloji"],
    "Montaj / entegrasyon": ["montaj", "assembly", "entegrasyon", "integration"],
    "Ar-Ge / tasarım": ["ar-ge", r"\barge\b", r"r&d", "tasarım", "design"],
    "Medikal": ["medikal", "medical", "tıbbi"],
    "Enerji": ["güneş enerji", "solar", "rüzgar", "batarya", "battery", "enerji"],
    "Raylı sistemler": ["raylı", "railway", "vagon", "lokomotif", "tramvay"],
    "Savunma / havacılık": ["savunma", "defence", "defense", "havacılık", "aerospace", "aviation"],
    "Otomotiv": ["otomotiv", "automotive"],
    "İş makineleri": [r"\biş makine", "construction machinery", "ekskavatör"],
}
_YETENEK_RE = {ad: [re.compile(k[3:] if k.startswith("re:") else k if k.startswith("\\b") else re.escape(k), re.I) for k in ks]
               for ad, ks in YETENEK.items()}
PROFIL_SURUM = 5          # web_profil biçimi; eskiler panelde açılınca ve toplu işte yeniden okunur
BELIRSIZ = {"Kaynak", "Yüzey işlem"}   # deseni sürüm 3'te sıkılaştı: eski kayıtlarda saklı metinle yeniden doğrulanır


def _kucuk(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def db():
    c = ag.baglan()
    c.executescript("""
    create table if not exists firma_detay(url text primary key, ad text, veri text, durum text, alindi real);
    create table if not exists web_profil(site text primary key, veri text, durum text, alindi real);
    """)
    return c


# ---------------- künye sayfası ----------------
def detay_cek(url: str, urunler: bool = False) -> dict:
    """Küme ya da ostim.org.tr firma sayfasını okur ve kaydeder."""
    try:
        son, h = ag.getir(url)
        d = cms.detay(h, son)
        durum = "ok"
        if urunler:
            try:
                _, hu = ag.getir(d["urunler_url"])
                d["urunler"] = cms.urunler(hu, d["urunler_url"])
            except Exception:
                d["urunler"] = []
    except ag.Engel as e:
        d, durum = {"url": url, "not": str(e)}, "engel"
    except Exception as e:
        d, durum = {"url": url, "not": f"{type(e).__name__}: {e}"[:200]}, "hata"
    with db() as c:
        c.execute("insert or replace into firma_detay values (?,?,?,?,?)",
                  (url, d.get("ad"), json.dumps(d, ensure_ascii=False), durum, time.time()))
    d["durum"] = durum
    return d


# ---------------- firma web sitesi ----------------
def site_kok(adres: str) -> str:
    adres = (adres or "").strip()
    if not adres:
        return ""
    if not re.match(r"https?://", adres, re.I):
        adres = "https://" + adres
    p = urllib.parse.urlsplit(adres)
    host = p.netloc.lower().split("@")[-1]
    if not host or "." not in host:
        return ""
    parca = [x for x in p.path.split("/") if x]
    if parca and any(host == y or host.endswith("." + y) for y in YOLLU):
        n = 2 if parca[0] in ("view", "site") and len(parca) > 1 else 1
        return f"{p.scheme.lower()}://{host}/" + "/".join(parca[:n])
    return f"{p.scheme.lower()}://{host}"


def site_uygun(adres: str) -> bool:
    host = urllib.parse.urlsplit(adres).netloc.lower()
    if not host:
        return False
    hepsi = OSTIM_ALANLARI + tuple(a for v in SOSYAL.values() for a in v)
    return not any(host == a or host.endswith("." + a) for a in hepsi)


def _org(veri: dict) -> dict:
    """extruct çıktısından Organization benzeri ilk kaydın sade hali."""
    for sozdizimi in ("json-ld", "microdata"):
        for it in veri.get(sozdizimi) or []:
            tip = it.get("@type")
            tipler = tip if isinstance(tip, list) else [tip]
            if any(t and re.search(r"Organization|Business|Corporation|Company|Store|Manufactur", str(t)) for t in tipler):
                adr = it.get("address")
                if isinstance(adr, dict):
                    adr = " ".join(str(adr.get(k, "")) for k in ("streetAddress", "addressLocality", "addressRegion") if adr.get(k))
                logo = it.get("logo")
                if isinstance(logo, dict):
                    logo = logo.get("url")
                same = it.get("sameAs")
                return {k: v for k, v in {
                    "ad": it.get("name"), "resmi_ad": it.get("legalName"), "telefon": it.get("telephone"),
                    "eposta": it.get("email"), "adres": adr if isinstance(adr, str) else None,
                    "kurulus": it.get("foundingDate"), "calisan": it.get("numberOfEmployees"),
                    "logo": logo if isinstance(logo, str) else None,
                    "baglantilar": same if isinstance(same, list) else ([same] if isinstance(same, str) else None),
                }.items() if v}
    return {}


def _telefonlar(metin: str, tel_linkleri: list[str]) -> list[str]:
    out = []
    adaylar = [t for t in tel_linkleri]
    if phonenumbers:
        for t in adaylar + [metin[:60000]]:
            try:
                for m in phonenumbers.PhoneNumberMatcher(t, "TR"):
                    if phonenumbers.is_valid_number(m.number):
                        f = phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
                        if f not in out:
                            out.append(f)
            except Exception:
                pass
    else:
        for t in adaylar:
            t = re.sub(r"[^\d+]", "", t)
            if len(t) >= 10 and t not in out:
                out.append(t)
    return out[:6]


def _epostalar(metin: str, mailto: list[str], host: str) -> list[str]:
    adaylar = [m.split("?")[0] for m in mailto] + EPOSTA.findall(metin[:80000])
    out = []
    for e in adaylar:
        e = e.strip(".,;:()<>[]").lower()
        if (not EPOSTA.fullmatch(e) or re.search(r"\.(png|jpe?g|gif|webp|svg|css|js)$", e)
                or re.search(r"example|sentry|wixpress|domain\.com|email\.com|@2x", e)):
            continue
        if e not in out:
            out.append(e)
    kok = host.removeprefix("www.")
    out.sort(key=lambda e: (not e.endswith(kok), e))
    return out[:6]


def _sertifikalar(metin: str) -> list[str]:
    out = []
    for n in ISO.findall(metin):
        if not ("1900" <= n <= "2099") or len(n) == 5:   # yıl sanılmasın: ISO 2015 gibi
            ad = f"ISO {n}"
            if n == "17025":
                ad = "ISO/IEC 17025"
            if ad not in out:
                out.append(ad)
    for n in AQAP.findall(metin):
        if f"AQAP {n}" not in out:
            out.append(f"AQAP {n}")
    for ad, desen in SERTIFIKA:
        if re.search(desen, metin, re.I) and ad not in out:
            out.append(ad)
    return out


# Whoever built the web page signs it ("Web Tasarım & Yazılım: ..."): that is not the firm's own work
_IMZA = re.compile(r"(?:web|internet|site(?:si)?|sayfa(?:sı)?)\s*(?:site(?:si)?\s*)?(?:tasar[ıi]m\w*|yaz[ıi]l[ıi]m\w*|design\w*)(?:\s*(?:&|ve|,|/|-)\s*(?:tasar[ıi]m\w*|yaz[ıi]l[ıi]m\w*|kodlama\w*))?|"
                   r"(?:tasar[ıi]m|yaz[ıi]l[ıi]m)\s*(?:&|ve|/|-)\s*(?:yaz[ıi]l[ıi]m|tasar[ıi]m|kodlama)\s*:?|(?:tasar[ıi]m|yaz[ıi]l[ıi]m|design)\s*:|"
                   r"(?:web\s*)?design(?:ed)?\s*(?:&\s*develop\w*\s*)?by\b", re.I)
# Using or buying software is not making it: the tag needs signs that the firm develops software
_YAZILIM_ISI = re.compile(r"yaz[ıi]l[ıi]m(?:lar[ıi]?|sal)?\s+(?:ve\s+\w+\s+|,\s*\w+\s+)?(?:geli[şs]tir|tasarla|üret|çözüm|hizmet|proje|mühendis|firma|şirket|ekib|ekip|uzman|ürün|"
                          r"danışman|teknoloji|sektör|altyapı|mimari|a\.?\s?ş\b|ltd|san\b)|(?:gömülü|embedded)\s+(?:yaz[ıi]l[ıi]m|sistem|system|software|donanım|electronic)|"
                          r"software\s+(?:develop|solution|engineer|compan|product|platform|service)", re.I)
_YAZILIM_AD = re.compile(r"yaz[ıi]l[ıi]m|bilişim|bilisim|software|bilgi teknoloji|bilgisayar", re.I)


def yetenek_say(ad: str, metin: str, kimlik: str = "") -> int:
    """How often the text shows this capability. kimlik: firm name, sectors and page title."""
    if ad in ("Yazılım", "Ar-Ge / tasarım"):
        metin = _IMZA.sub(" ", metin)
    n = sum(len(d.findall(metin)) for d in _YETENEK_RE[ad])
    if ad == "Yazılım" and n and not _YAZILIM_AD.search(kimlik) and len({m.group(0).lower() for m in _YAZILIM_ISI.finditer(metin)}) < 2:
        return 0
    return n


def _yetenekler(metin: str, kimlik: str = "") -> list[dict]:
    out = []
    for ad in _YETENEK_RE:
        n = yetenek_say(ad, metin, kimlik)
        if n >= 2:
            out.append({"ad": ad, "n": n})
    out.sort(key=lambda x: -x["n"])
    return out[:10]


def _sayfa(h: str, adres: str) -> dict:
    s = Selector(h, url=adres)
    metin = cms.temiz(s.get_all_text(separator=" ", strip=True, ignore_tags=("script", "style", "noscript", "svg")))
    linkler = []
    for a in s.css("a[href]"):
        href = (a.attrib.get("href") or "").strip()
        if href and not href.startswith(("javascript:", "#")):
            linkler.append((urllib.parse.urljoin(adres, href), cms.temiz(a.get_all_text(separator=" ", strip=True))[:80]))
    meta = {(m.attrib.get("name") or m.attrib.get("property") or "").lower(): cms.temiz(m.attrib.get("content"))
            for m in s.css("meta[content]")}
    return {"s": s, "metin": metin, "linkler": linkler, "meta": meta,
            "baslik": cms.temiz(s.css("title::text").get()),
            "dil": (s.css("html::attr(lang)").get() or "").split("-")[0].lower(),
            "diller": sorted({(x or "").split("-")[0].lower() for x in s.css("link[hreflang]::attr(hreflang)").getall()} - {"", "x"})}


def _ana_metin(h: str, adres: str) -> str:
    if trafilatura:
        try:
            t = trafilatura.extract(h, url=adres, include_comments=False, include_tables=False, favor_precision=True)
            if t:
                return cms.temiz(t)
        except Exception:
            pass
    return ""


def _adres_adaylari(site: str) -> list[str]:
    """Önce künyedeki adres, sonra öbür şema, sonra www'li/www'siz hali (ww. yazım hatası düzeltilir)."""
    p = urllib.parse.urlsplit(site)
    host, yol = p.netloc, p.path
    hostlar = [host]
    if host.startswith("ww.") and not host.startswith("www."):
        hostlar += ["www." + host[3:], host[3:]]
    elif host.startswith("www."):
        hostlar.append(host[4:])
    else:
        hostlar.append("www." + host)
    out = []
    for h in hostlar:
        for sema in (p.scheme, "http" if p.scheme == "https" else "https"):
            u = f"{sema}://{h}{yol}"
            if u not in out:
                out.append(u)
    return out


def _tld_adaylari(site: str) -> list[str]:
    host = urllib.parse.urlsplit(site).netloc.lower().removeprefix("www.").removeprefix("ww.")
    if host.endswith(".com.tr"):
        alt = host[:-3]
    elif host.endswith(".com"):
        alt = host + ".tr"
    else:
        return []
    return [f"https://www.{alt}", f"https://{alt}"]


def _dns_hatasi(e) -> bool:
    return isinstance(getattr(e, "reason", None), socket.gaierror)


def _hata_metni(e) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    neden = getattr(e, "reason", e)
    if isinstance(neden, socket.gaierror):
        return "alan adı yok"
    if isinstance(neden, (TimeoutError, socket.timeout)) or isinstance(e, (TimeoutError, socket.timeout)):
        return "zaman aşımı"
    if isinstance(neden, ssl.SSLError):
        return "sertifika hatası"
    return f"{type(neden).__name__}"[:60]


def _ana_sayfa(site: str, kullanici: bool, ad: str, adimlar: list):
    """Ana sayfayı adres varyantlarıyla dener. Başarılıysa ag.Yanit, değilse son hatayı yükseltir."""
    dns_yok, son_hata, zaman_asimi = set(), None, 0
    adaylar = _adres_adaylari(site)
    for u in adaylar:
        h = urllib.parse.urlsplit(u).hostname
        if h in dns_yok:
            continue
        try:
            y = ag.al(u, zaman=15, kullanici=kullanici, gevsek_tls=True)
            if u != adaylar[0]:
                adimlar.append({"adim": "Adres denemesi", "sonuc": f"{u} açıldı"})
            return y
        except ag.Engel:
            raise
        except urllib.error.HTTPError as e:
            son_hata = e
            adimlar.append({"adim": "Düz okuma", "sonuc": f"{u}: HTTP {e.code}"})
            if e.code < 500:
                break
        except (urllib.error.URLError, OSError, ValueError) as e:
            son_hata = e
            if _dns_hatasi(e):
                dns_yok.add(h)
                continue
            adimlar.append({"adim": "Düz okuma", "sonuc": f"{u}: {_hata_metni(e)}"})
            if isinstance(e, ValueError):
                break
            if _hata_metni(e) == "zaman aşımı":
                zaman_asimi += 1
                if zaman_asimi >= 2:
                    break
    if son_hata is not None and _dns_hatasi(son_hata) and len(dns_yok) == len({urllib.parse.urlsplit(u).hostname for u in adaylar}):
        adimlar.append({"adim": "Düz okuma", "sonuc": f"{urllib.parse.urlsplit(site).hostname}: alan adı DNS'te yok (www'li ve www'siz)"})
        kel = arama.ayirt_edici(ad) if ad else []
        for u in _tld_adaylari(site) if kel else []:
            try:
                y = ag.al(u, zaman=12, kullanici=kullanici, gevsek_tls=True)
            except Exception:
                continue
            if any(k in arama._katla(y.metin[:300000]) for k in kel):
                adimlar.append({"adim": "Alan adı tahmini", "sonuc": f"{urllib.parse.urlsplit(u).hostname} açıldı ve firma adı sayfada geçiyor"})
                return y
    raise son_hata or ValueError("adres geçersiz")


def _gorsel_adaylari(s, adres: str, tur: str) -> list[tuple[str, int]]:
    out = []
    for img in s.css("img"):
        src = (img.attrib.get("data-src") or img.attrib.get("data-lazy-src") or img.attrib.get("data-original")
               or img.attrib.get("src") or "").strip()
        srcset = img.attrib.get("data-srcset") or img.attrib.get("srcset") or ""
        if srcset:
            parca = [x.strip().split(" ")[0] for x in srcset.split(",") if x.strip()]
            src = parca[-1] if parca else src
        if not src or src.startswith("data:"):
            continue
        u = urllib.parse.urljoin(adres, src)
        if not u.startswith("http"):
            continue
        alt = (img.attrib.get("alt") or "") + " " + (img.attrib.get("title") or "")
        dosya = urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit("/", 1)[-1])
        if GORSEL_ATLA.search(dosya) or GORSEL_ATLA.search(alt):
            continue
        try:
            w, h = int(img.attrib.get("width") or 0), int(img.attrib.get("height") or 0)
        except ValueError:
            w = h = 0
        if (w and w < 200) or (h and h < 100):
            continue
        puan = (3 if GORSEL_DEGERLI.search(dosya + " " + alt) else 0) + (2 if tur == "kalite" else 1 if tur in ("ana", "urunler") else 0)
        out.append((u, puan, cms.temiz(alt)[:140], tur, w))
    return out


def _resimler(adaylar: list, og_resim: str, site_host: str) -> list[dict]:
    """Panel slaytı için sitenin vitrin görselleri: ürün, tesis, makine fotoğrafları (logo, ikon, sertifika taraması değil)."""
    puanli, gorulen = [], set()
    if og_resim and og_resim.startswith("http") and not GORSEL_ATLA.search(og_resim):
        puanli.append((6, og_resim, "", "ana"))
    for u, _, alt, tur, w in adaylar:
        dosya = urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit("/", 1)[-1]).lower()
        if re.search(r"\.(gif|bmp|tiff?)(\?|$)", dosya) or re.search(r"map|harita|qr|barkod|captcha|kalite-belge|sertifika", dosya):
            continue
        p = {"urunler": 3, "ana": 2, "hakkinda": 2, "kalite": 0, "iletisim": 0}.get(tur, 1)
        p += 2 if w >= 600 else 0
        p += 1 if alt else 0
        p += 1 if (urllib.parse.urlsplit(u).hostname or "").lower().removeprefix("www.") == site_host.removeprefix("www.") else 0
        puanli.append((p, u, alt, tur))
    out = []
    for p, u, alt, tur in sorted(puanli, key=lambda x: -x[0]):
        anahtar_ = re.sub(r"(-\d{2,4}x\d{2,4}|@\dx)(?=\.\w+$)", "", u.split("?")[0])   # aynı görselin boyut varyantları
        if anahtar_ in gorulen:
            continue
        gorulen.add(anahtar_)
        out.append({"url": u, "alt": alt, "sayfa": tur})
        if len(out) >= 12:
            break
    return out


def web_cek(adres: str, kullanici: bool = False, ad: str = "", _derinlik: int = 0) -> dict:
    """Firma sitesinden profil çıkarır ve kaydeder. Durum: ok | engel | park | alan adı çözülemiyor | ulaşılamıyor.
    kullanici=True: panelde kullanıcı açtı (robots.txt kapalıysa yine okunur, daha çok görsel/PDF okunur)."""
    site = site_kok(adres)
    hazir_tar, hazir_ocr = tarayici.hazir(), ocr.hazir()
    tarayici_var = hazir_tar["rea"] and hazir_tar["chromium"]
    butce = {"tarayici": 4 if kullanici else 2, "gorsel": 6 if kullanici else 3, "pdf": 2 if kullanici else 1}
    adimlar, yontem = [], ["Düz okuma"]
    veri = {"site": site, "alindi": time.time(), "sayfalar": [], "adimlar": adimlar, "yontem": yontem,
            "kullanici_istegi": kullanici, "surum": PROFIL_SURUM,
            "araclar": ["Scrapling"] + [ad_ for ad_, m in (("trafilatura", trafilatura), ("extruct", extruct),
                                                           ("phonenumbers", phonenumbers)) if m]}
    durum = "ok"
    try:
        if not site:
            raise ValueError("adres geçersiz")
        tarayicida = False
        try:
            y = _ana_sayfa(site, kullanici, ad, adimlar)
            son, h = y.son, y.metin
        except ag.Engel:
            raise
        except Exception as e:
            # Düz istekte açılmayan (zaman aşımı, 5xx, bağlantı kesildi) site gerçek tarayıcıda denenir. Alan adı yoksa denenmez.
            if (_dns_hatasi(e) or not tarayici_var or isinstance(e, ValueError)
                    or (isinstance(e, urllib.error.HTTPError) and e.code < 500)):
                raise
            yk = tarayici.ac(site)
            butce["tarayici"] -= 1
            if yk.engel:
                raise ag.EngelKoruma(yk.hata) from None
            if not (yk.ok and yk.html):
                adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": yk.hata or "sayfa açılmadı"})
                raise
            adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": "düz istekte açılmayan site tarayıcıda açıldı"})
            y = ag.Yanit(url=site, son=yk.son_url or site, metin=yk.html)
            son, h, tarayicida = y.son, y.metin, True
            yontem.append("Tarayıcı (REA)")
            veri["json_metin"] = yk.json_metin[:40]
        if y.tls == "onarıldı":
            adimlar.append({"adim": "Sertifika", "sonuc": "sunucu ara sertifikayı göndermiyor; AIA ile tamamlandı, doğrulama açık"})
        elif y.tls == "doğrulanamadı":
            veri["sertifika_durum"] = "geçersiz"
            adimlar.append({"adim": "Sertifika", "sonuc": "geçersiz ya da süresi dolmuş (bakımsız site işareti); sayfa yine de okundu"})
        if y.robots_kapali:
            veri["robots"] = "kapalı"
            adimlar.append({"adim": "robots.txt", "sonuc": "botlara kapalı; panelden açıldığı için kullanıcı isteğiyle bir kez okundu"})
        veri["son_adres"] = son
        veri["sayfalar"].append({"url": son, "tur": "ana", "durum": "ok"})
        ana = _sayfa(h, son)
        host = urllib.parse.urlsplit(son).netloc.lower()
        # Link listesi sayfası (linktr.ee vb.): içindeki gerçek siteye geç
        if _derinlik == 0 and any(host == x or host.endswith("." + x) for x in LINK_LISTESI):
            gercek = next((l for l, _ in ana["linkler"] if l.startswith("http") and site_uygun(site_kok(l))
                           and not any(urllib.parse.urlsplit(l).netloc.lower().endswith(x) for x in LINK_LISTESI)
                           and not arama._dizin_mi(urllib.parse.urlsplit(l).netloc.lower().removeprefix("www."))), None)
            if gercek:
                v = web_cek(gercek, kullanici=kullanici, ad=ad, _derinlik=1)
                v = {**v, "site": site, "yonlendiren": host, "adimlar": [{"adim": "Link listesi", "sonuc": f"{host} sayfasındaki site: {site_kok(gercek)}"}] + v.get("adimlar", [])}
                with db() as c:
                    c.execute("insert or replace into web_profil values (?,?,?,?)",
                              (site, json.dumps(v, ensure_ascii=False), v["durum"], time.time()))
                return v
        kelime_duz = len(ana["metin"].split())
        if not tarayicida and tarayici_var and (kelime_duz < 120 or (JS_KABUK.search(h[:200000]) and kelime_duz < 400)):
            yk = tarayici.ac(son)
            butce["tarayici"] -= 1
            if yk.ok and yk.html:
                ana2 = _sayfa(yk.html, yk.son_url or son)
                k2 = len(ana2["metin"].split()) + sum(len(x.split()) for x in yk.json_metin)
                if k2 > kelime_duz * 1.3 + 20:
                    h, ana, tarayicida = yk.html, ana2, True
                    veri["json_metin"] = yk.json_metin[:40]
                    yontem.append("Tarayıcı (REA)")
                    adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": f"{k2} kelime (düz okumada {kelime_duz}); metin betikle yükleniyormuş"})
                else:
                    adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": "tarayıcıda da yeni metin çıkmadı"})
            elif yk.engel:
                adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": "sayfa bot doğrulaması gösterdi; geçilmedi"})
            else:
                adimlar.append({"adim": "Tarayıcı (REA)", "sonuc": yk.hata or "açılmadı"})
        if PARK.search(ana["metin"][:5000]) and len(ana["metin"]) < 4000:
            durum = "park"
            veri["not"] = "Alan adı park edilmiş ya da satılık görünüyor. Firma sitesi kapanmış olabilir."
        if _kucuk(host.removeprefix("www.")) != _kucuk(urllib.parse.urlsplit(site).netloc.removeprefix("www.")):
            veri["yonlendirme"] = host
        yapisal = {}
        if extruct:
            try:
                yapisal = extruct.extract(h, base_url=son, syntaxes=["json-ld", "opengraph", "microdata"],
                                          uniform=True, errors="ignore")
            except Exception:
                yapisal = {}
        org = _org(yapisal)
        og = (yapisal.get("opengraph") or [{}])[0] if yapisal.get("opengraph") else {}
        metinler = [ana["metin"]] + list(veri.get("json_metin") or [])
        ana_metin = _ana_metin(h, son)
        sayfa_metin = {"ana": ana_metin}
        tel_link = [l[4:] for l, _ in ana["linkler"] if l.lower().startswith("tel:")]
        mail_link = [l[7:] for l, _ in ana["linkler"] if l.lower().startswith("mailto:")]
        tum_linkler = list(ana["linkler"])
        gorsel_aday = _gorsel_adaylari(ana["s"], son, "ana")
        # alt sayfalar: hakkımızda, ürünler/hizmetler, iletişim, kalite/sertifika (aynı site)
        gorulen = {son.rstrip("/")}
        if durum == "ok":
            for tur, desen in ALT_SAYFA:
                adaylar = []
                for l, t in ana["linkler"]:
                    yol_ = urllib.parse.unquote(urllib.parse.urlsplit(l).path)
                    if (urllib.parse.urlsplit(l).netloc.lower() == host and l.rstrip("/") not in gorulen
                            and (desen.search(yol_) or desen.search(t)) and l not in adaylar
                            and not re.search(r"\.(pdf|jpe?g|png|zip|docx?)$", l, re.I)):
                        adaylar.append(l)
                guclu = GUCLU.get(tur)
                # "hakkımızda/about" adresi "kurumsal" kategori sayfasının önüne geçer; derin yol (kurumsal/hakkimizda) öne
                adaylar.sort(key=lambda l: (not (guclu and guclu.search(urllib.parse.unquote(l) + " " + dict(ana["linkler"]).get(l, ""))),
                                            -urllib.parse.urlsplit(l).path.strip("/").count("/")))
                for aday in adaylar[:3]:
                    if tur in sayfa_metin and len(sayfa_metin[tur].split()) >= 60:
                        break
                    gorulen.add(aday.rstrip("/"))
                    try:
                        ya = ag.al(aday, zaman=15, kullanici=kullanici, gevsek_tls=True)
                        hs, adr = ya.metin, ya.son
                        alt = _sayfa(hs, adr)
                        if tarayicida and len(alt["metin"].split()) < 120 and butce["tarayici"] > 0:
                            yk = tarayici.ac(adr, bekle_ms=2500)
                            butce["tarayici"] -= 1
                            if yk.ok and yk.html:
                                hs, alt = yk.html, _sayfa(yk.html, yk.son_url or adr)
                                metinler += yk.json_metin[:20]
                        metinler.append(alt["metin"])
                        yeni = _temiz_metin(_ana_metin(hs, adr) or alt["metin"][:3000])
                        if len(yeni.split()) > len(sayfa_metin.get(tur, "").split()):
                            sayfa_metin[tur] = yeni
                        tel_link += [l[4:] for l, _ in alt["linkler"] if l.lower().startswith("tel:")]
                        mail_link += [l[7:] for l, _ in alt["linkler"] if l.lower().startswith("mailto:")]
                        tum_linkler += alt["linkler"]
                        gorsel_aday += _gorsel_adaylari(alt["s"], adr, tur)
                        veri["sayfalar"].append({"url": aday, "tur": tur, "durum": "ok"})
                    except ag.Engel as e:
                        veri["sayfalar"].append({"url": aday, "tur": tur, "durum": "engel", "not": str(e)})
                    except Exception as e:
                        veri["sayfalar"].append({"url": aday, "tur": tur, "durum": _hata_metni(e)})
        kelime_sayfa = len(" ".join(metinler).split())
        # Görsel yazı (OCR): metin azsa, kalite sayfası varsa ya da sertifika/katalog görseli görünüyorsa
        if durum == "ok" and hazir_ocr["tesseract"] and hazir_ocr["pillow"] and gorsel_aday:
            sirali, gorulen_g = [], set()
            for u, p_, *_ in sorted(gorsel_aday, key=lambda x: -x[1]):
                if u not in gorulen_g:
                    gorulen_g.add(u)
                    sirali.append((u, p_))
            if kelime_sayfa >= 200 and "kalite" not in sayfa_metin:
                sirali = [x for x in sirali if x[1] >= 3]
            okunan, gorseller = [], []
            for u, _ in sirali[:butce["gorsel"]]:
                try:
                    yg = ag.al(u, zaman=15, max_bayt=6_000_000, kullanici=kullanici, gevsek_tls=True, ikili=True,
                               turler=r"image/|octet-stream")
                    t = ocr.gorsel(yg.ham)
                except Exception:
                    continue
                n = len(t.split())
                gorseller.append({"url": u, "kelime": n})
                if n >= 3:
                    okunan.append(t)
            if gorseller:
                veri["gorseller"] = gorseller
                veri["gorsel_metin"] = "\n".join(okunan)[:3000]
                if okunan:
                    yontem.append("Görsel yazı (OCR)")
                adimlar.append({"adim": "Görsel yazı (OCR)", "sonuc": f"{len(gorseller)} görsel tarandı, {len(okunan)} görselde yazı bulundu"})
                metinler.append(veri["gorsel_metin"])
        # Katalog / broşür / sertifika PDF'leri
        if durum == "ok" and (ocr.PdfReader or hazir_ocr["pdftoppm"]):
            pdf_aday, gorulen_p = [], set()
            for l, t in tum_linkler:
                if re.search(r"\.pdf(\?|#|$)", l, re.I) and l not in gorulen_p and KATALOG.search(urllib.parse.unquote(l) + " " + t):
                    gorulen_p.add(l)
                    pdf_aday.append((l, t))
            pdfler, okunan = [], []
            for l, t in pdf_aday[:butce["pdf"]]:
                try:
                    yp = ag.al(l, zaman=25, max_bayt=15_000_000, kullanici=kullanici, gevsek_tls=True, ikili=True,
                               turler=r"pdf|octet-stream")
                    metin_p, ocrli = ocr.pdf(yp.ham)
                except Exception as e:
                    pdfler.append({"url": l, "ad": t or urllib.parse.unquote(l.rsplit("/", 1)[-1]), "kelime": 0, "hata": _hata_metni(e)})
                    continue
                pdfler.append({"url": l, "ad": t or urllib.parse.unquote(l.rsplit("/", 1)[-1]), "kelime": len(metin_p.split()), "ocr": ocrli})
                if metin_p:
                    okunan.append(metin_p)
            if pdfler:
                veri["pdfler"] = pdfler
                veri["pdf_metin"] = "\n".join(okunan)[:4000]
                if okunan:
                    yontem.append("Katalog (PDF)")
                adimlar.append({"adim": "Katalog (PDF)", "sonuc": f"{len(pdfler)} PDF okundu" + (", taranmış sayfalar OCR ile" if any(p_.get("ocr") for p_ in pdfler) else "")})
                metinler.append(veri["pdf_metin"])
        tum = " \n".join(m for m in metinler if m)
        sosyal = {}
        for l, _ in ana["linkler"]:
            h2 = urllib.parse.urlsplit(l).netloc.lower()
            for ad_, alanlar in SOSYAL.items():
                if ad_ not in sosyal and any(h2 == a or h2.endswith("." + a) for a in alanlar) and len(urllib.parse.urlsplit(l).path) > 1:
                    sosyal[ad_] = l
        kur = KURULUS.search(tum)
        ncage = NCAGE.search(tum)
        _hk = _temiz_metin(sayfa_metin.get("hakkinda") or "")
        hakkinda = (_hk if len(_hk.split()) >= 40 else max([_hk, _temiz_metin(ana_metin or "")], key=lambda x: len(x.split()))) \
            or (ana["metin"][:1500] if tarayicida else "")
        if tarayicida:
            veri["araclar"].append("REA (Chromium)")
        if veri.get("gorseller"):
            veri["araclar"].append("Tesseract OCR")
        if veri.get("pdfler"):
            veri["araclar"].append("pypdf + poppler")
        veri.update({
            "baslik": ana["baslik"],
            "aciklama": ana["meta"].get("description") or og.get("og:description") or ana["meta"].get("og:description") or "",
            "hakkinda": hakkinda[:1500],
            "urun_metni": (sayfa_metin.get("urunler") or "")[:1200],
            "kalite_metni": (sayfa_metin.get("kalite") or "")[:800],
            "dil": ana["dil"], "diller": ana["diller"],
            "epostalar": _epostalar(tum, mail_link, host),
            "telefonlar": _telefonlar(sayfa_metin.get("iletisim") or tum, tel_link),
            "sosyal": sosyal,
            "sertifikalar": _sertifikalar(tum),
            "ncage": ncage.group(1) if ncage else None,
            "yetenekler": _yetenekler(tum, f"{ana['baslik']} {org.get('ad') or ''}"),
            "kurulus": org.get("kurulus") or (next(g for g in kur.groups() if g) if kur else None),
            "logo": org.get("logo") or og.get("og:image") or ana["meta"].get("og:image") or "",
            "resimler": _resimler(gorsel_aday, og.get("og:image") or ana["meta"].get("og:image") or "", host),
            "yapisal": org,
            "kelime": len(tum.split()),
        })
        if durum == "ok" and veri["kelime"] < 40:
            veri["not"] = "Sitede okunabilir metin çok az" + ("; tarayıcı ve görsel okuma da sonuç vermedi." if tarayici_var else
                                                             " (resim ya da betikle yüklenen site olabilir).")
    except ag.EngelRobots as e:
        durum, veri["engel_turu"] = "engel", "robots"
        veri["not"] = f"{e}. Toplu taramada okunmaz; firma panelden açılınca kullanıcı isteğiyle okunur."
    except ag.Engel as e:
        durum, veri["engel_turu"] = "engel", "koruma"
        veri["not"] = f"Site bot koruması gösteriyor ({e}). Aşılmaz; bilgiler internet aramasından tamamlanır."
    except urllib.error.URLError as e:
        neden = getattr(e, "reason", e)
        if isinstance(neden, socket.gaierror):
            durum, veri["not"] = "alan adı çözülemiyor", "Alan adı DNS'te yok (www'li ve www'siz denendi). Site kapanmış ya da adres yanlış olabilir."
        elif isinstance(neden, ssl.SSLError):
            durum, veri["not"] = "ulaşılamıyor", "Site sertifikası geçersiz ve sayfa açılmadı."
        else:
            durum, veri["not"] = "ulaşılamıyor", f"Site açılmadı ({_hata_metni(e)})."
    except Exception as e:
        durum, veri["not"] = "ulaşılamıyor", f"Site açılmadı ({_hata_metni(e)})."
    veri["durum"] = durum
    if site:
        with db() as c:
            c.execute("insert or replace into web_profil values (?,?,?,?)",
                      (site, json.dumps(veri, ensure_ascii=False), durum, time.time()))
    return veri


# ---------------- toplu işler (zamanlayıcı çağırır) ----------------
def _kunye_satiri(ad: str, d: dict, sure: float) -> str:
    """İş kaydı için tek satır: hangi firmada ne bulundu ya da neden alınamadı."""
    if d.get("durum") != "ok":
        return f"✗ {ad[:60]}: {d.get('durum')} ({(d.get('not') or '')[:90]}) {sure:.1f} sn"
    bulunan = [f"{len(d[k])} {e}" for k, e in (("telefonlar", "tel"), ("epostalar", "e-posta"), ("adresler", "adres"),
                                               ("web", "site"), ("sertifikalar", "sertifika"), ("faaliyet", "faaliyet"))
               if d.get(k)]
    if d.get("aciklama"):
        bulunan.append(f"tanıtım {len(d['aciklama'])} krk")
    return f"✓ {ad[:60]}: {', '.join(bulunan) or 'sayfa boş, bilgi yok'} · {sure:.1f} sn"


def toplu_detay(log=print, dur=None, n: int = 150) -> str:
    """Künyesi hiç alınmamış ya da 30 günden eski firmaları sırayla okur. Önce küme üyeleri.
    Kayda her firma için bir satır yazılır: bulunan alanlar ya da hata nedeni."""
    with db() as c:
        c.execute("create table if not exists rehber_firma(url text primary key, ad text, telefon text, eposta text, logo text, alindi real)")
        c.execute("create table if not exists kume_firma(kume text, url text, ad text, primary key(kume, url))")
        simdi = time.time()
        satirlar = [(r[0], r[1] or r[0]) for r in c.execute("""
            select url, max(ad) from (select url, ad, 0 o from kume_firma union select url, ad, 1 o from rehber_firma) x
            where url not in (select url from firma_detay
                              where (durum='ok' and alindi > ?) or (durum<>'ok' and alindi > ?))
            group by url order by min(o), url limit ?""", (simdi - DETAY_SURE, simdi - 3 * 86400, n))]
    log(f"Sırada {len(satirlar)} künye var (önce küme üyeleri, sonra OSTİM rehberi).")
    tamam = hata = 0
    alan_say = {"telefonlar": 0, "epostalar": 0, "adresler": 0, "web": 0, "sertifikalar": 0}
    for i, (u, ad) in enumerate(satirlar, 1):
        if dur and dur():
            log("Durduruldu.")
            break
        t0 = time.time()
        d = detay_cek(u)
        if d.get("durum") == "ok":
            tamam += 1
            for k in alan_say:
                alan_say[k] += 1 if d.get(k) else 0
        else:
            hata += 1
        log(_kunye_satiri(ad, d, time.time() - t0))
        if i % 25 == 0:
            log(f"— {i}/{len(satirlar)} künye okundu ({tamam} tamam, {hata} alınamadı)")
    ozet = f"{tamam} künye okundu, {hata} alınamadı, {len(satirlar) - tamam - hata} sırada kaldı"
    if tamam:
        ozet += (f". Bulunan: {alan_say['telefonlar']} telefon, {alan_say['epostalar']} e-posta, {alan_say['adresler']} adres, "
                 f"{alan_say['web']} web sitesi, {alan_say['sertifikalar']} sertifikalı firma")
    log(ozet)
    return ozet


def _surumu(veri: str) -> int:
    try:
        return int(json.loads(veri).get("surum") or 1)
    except Exception:
        return 1


def web_adaylari(c, n: int):
    """Hiç okunmamış, 60 günden eski ya da eski biçimde (görselsiz, REA/OCR öncesi) okunmuş siteler."""
    sinir = time.time() - WEB_SURE
    taze = {r[0] for r in c.execute("select site, veri from web_profil where alindi > ?", (sinir,))
            if _surumu(r[1]) >= PROFIL_SURUM}
    adaylar, gorulen = [], set()
    for (veri,) in c.execute("select veri from firma_detay where durum='ok' order by alindi desc"):
        try:
            webler = json.loads(veri).get("web") or []
        except Exception:
            continue
        for w in webler:
            k = site_kok(w)
            if k and site_uygun(k) and k not in taze and k not in gorulen:
                gorulen.add(k)
                adaylar.append(k)
                break
        if len(adaylar) >= n:
            break
    return adaylar


def _web_satiri(v: dict, sure: float) -> str:
    site = (v.get("site") or "").replace("https://", "").replace("http://", "")[:60]
    if v.get("durum") != "ok":
        tur = f" ({v.get('engel_turu')})" if v.get("durum") == "engel" and v.get("engel_turu") else ""
        return f"✗ {site}: {v.get('durum')}{tur}. {(v.get('not') or '')[:110]} · {sure:.0f} sn"
    p = [f"{len([x for x in v.get('sayfalar', []) if x.get('durum') == 'ok'])} sayfa"]
    if v.get("yetenekler"):
        p.append("yetenek: " + ", ".join(y["ad"] for y in v["yetenekler"][:4]))
    if v.get("sertifikalar"):
        p.append("sertifika: " + ", ".join(v["sertifikalar"][:4]))
    if v.get("resimler"):
        p.append(f"{len(v['resimler'])} görsel")
    if v.get("gorsel_metin"):
        p.append("OCR metni")
    if v.get("pdfler"):
        p.append(f"{len(v['pdfler'])} PDF")
    yol = list(v.get("yontem", [])[1:])
    return f"✓ {site}: {'; '.join(p)}" + (f" · yol: {', '.join(yol)}" if yol else "") + f" · {sure:.0f} sn"


def toplu_web(log=print, dur=None, n: int = 40, paralel: int = 4) -> str:
    """Siteler aynı anda `paralel` kadar okunur (her site ayrı alan adı; aynı siteye yük binmez)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with db() as c:
        siteler = web_adaylari(c, n)
    paralel = max(1, min(int(paralel or 1), 12))
    log(f"Sırada {len(siteler)} site var (hiç okunmamış, 60 günden eski ya da eski biçimde okunmuş). Aynı anda {paralel} site okunur.")
    sayac, yol = {}, {}

    def oku(s_):
        if dur and dur():
            return None, 0
        t0 = time.time()
        return web_cek(s_), time.time() - t0

    i = 0
    with ThreadPoolExecutor(max_workers=paralel) as ex:
        isler = [ex.submit(oku, s_) for s_ in siteler]
        for f in as_completed(isler):
            try:
                v, sure = f.result()
            except Exception as e:
                log(f"✗ okuma hatası: {type(e).__name__}")
                continue
            if v is None:
                continue
            i += 1
            log(_web_satiri(v, sure))
            anahtar = v["durum"] + (f" ({'robots' if v.get('engel_turu') == 'robots' else 'koruma'})" if v["durum"] == "engel" else "")
            sayac[anahtar] = sayac.get(anahtar, 0) + 1
            for y in v.get("yontem", [])[1:]:
                yol[y] = yol.get(y, 0) + 1
            if i % 10 == 0:
                log(f"— {i}/{len(siteler)} site okundu")
    if dur and dur():
        log("Durduruldu.")
    ozet = ", ".join(f"{k}: {v}" for k, v in sayac.items()) or "okunacak yeni site yok"
    if yol:
        ozet += ". Yardımcı yollar: " + ", ".join(f"{k} {v}" for k, v in yol.items())
    log(ozet)
    return ozet
