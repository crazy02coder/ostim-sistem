"""Firma için LinkedIn bilgisi: açık ilanlar ve çalışan profillerinin toplamı.

LinkedIn'e doğrudan gidilmez (robots.txt botlara kapalı, çalışan listeleri giriş ister). Bilgi arama
motorlarının herkese açık LinkedIn sonuçlarından gelir (arama.ara: SearXNG → DDGS → Brave → Serper).
Çalışanlar için isim saklanmaz ve gösterilmez (KVKK): yalnız kaç profil bulunduğu, okul ve alan
dağılımı tutulur; tek tek profiller için LinkedIn'in kendi araması bağlantı olarak verilir.
Sonuç firma başına 7 gün saklanır.
"""
import json
import urllib.error
import re
import time
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import arama

SURE = 7 * 86400

OKUL_KISA = {
    "odtü": "ODTÜ", "odtu": "ODTÜ", "metu": "ODTÜ", "middle east technical": "ODTÜ", "orta doğu teknik": "ODTÜ",
    "gazi": "Gazi Üniversitesi", "hacettepe": "Hacettepe Üniversitesi", "bilkent": "Bilkent Üniversitesi",
    "ankara üniversitesi": "Ankara Üniversitesi", "ankara university": "Ankara Üniversitesi",
    "ostim teknik": "OSTİM Teknik Üniversitesi", "ostim technical": "OSTİM Teknik Üniversitesi",
    "tobb": "TOBB ETÜ", "atılım": "Atılım Üniversitesi", "atilim": "Atılım Üniversitesi",
    "çankaya": "Çankaya Üniversitesi", "cankaya": "Çankaya Üniversitesi", "başkent": "Başkent Üniversitesi",
    "baskent": "Başkent Üniversitesi", "yıldırım beyazıt": "Ankara Yıldırım Beyazıt Üniversitesi",
    "ankara bilim": "Ankara Bilim Üniversitesi", "hacı bayram": "Ankara Hacı Bayram Veli Üniversitesi",
    "kırıkkale": "Kırıkkale Üniversitesi", "karabük": "Karabük Üniversitesi", "erciyes": "Erciyes Üniversitesi",
    "anadolu üniversitesi": "Anadolu Üniversitesi", "itü": "İTÜ", "istanbul technical": "İTÜ",
    "yıldız teknik": "Yıldız Teknik Üniversitesi", "selçuk": "Selçuk Üniversitesi", "sakarya": "Sakarya Üniversitesi",
    "anadolu teknik": "Anadolu Teknik Lisesi", "meslek yüksekokulu": "Meslek yüksekokulu",
}
ALANLAR = (
    ("Makine", r"makin|mechanical|mekanik"), ("Elektrik-elektronik", r"elektri|electr|elektron"),
    ("Yazılım", r"yazılım|software|developer|geliştirici|bilgisayar mühendis|computer eng"),
    ("Endüstri / üretim", r"endüstri|industrial|üretim|production|imalat|manufactur"),
    ("Kalite", r"kalite|quality"), ("Satış / pazarlama", r"satış|sales|pazarlama|marketing|ihracat|export"),
    ("Tasarım / Ar-Ge", r"tasarım|design|ar-?ge|r&d"), ("Satın alma / lojistik", r"satın ?alma|purchas|procure|lojistik|logistic|tedarik"),
    ("Finans / muhasebe", r"muhasebe|finans|account|finance"), ("İnsan kaynakları", r"insan kaynak|human resource|\bik\b|\bhr\b"),
    ("Yönetim", r"genel müdür|general manager|ceo|kurucu|founder|director|direktör|müdür|manager"),
    ("Teknisyen / operatör", r"teknisyen|technician|operatör|operator|usta|cnc"),
)


def _db():
    c = arama.db()
    c.execute("create table if not exists linkedin_firma(anahtar text primary key, veri text, alindi real)")
    return c


def _li(url: str) -> bool:
    h = (urllib.parse.urlsplit(url).hostname or "").lower()
    return h == "linkedin.com" or h.endswith(".linkedin.com")


def _ilgili(kel: list[str], metin: str) -> bool:
    m = arama._katla(metin)
    return bool(kel) and all(re.search(rf"\b{re.escape(k)}", m) for k in kel[:2])


def _okul(metin: str) -> str:
    m = metin.lower().replace("İ", "i")
    for k, ad in OKUL_KISA.items():
        if k in m:
            return ad
    r = re.search(r"([A-ZÇĞİÖŞÜ][\wçğıöşü]+(?: [A-ZÇĞİÖŞÜ][\wçğıöşü]+){0,3}) (Üniversitesi|University)", metin)
    return f"{r[1]} Üniversitesi" if r else ""


def _ara(sorgu: str) -> list[dict]:
    try:
        return arama.ara(sorgu).get("sonuclar") or []
    except Exception:
        return []


def firma(anahtar: str, ad: str, zorla: bool = False) -> dict:
    if not zorla:
        with _db() as c:
            r = c.execute("select veri, alindi from linkedin_firma where anahtar=?", (anahtar,)).fetchone()
        if r and time.time() - r["alindi"] < SURE:
            return {**json.loads(r["veri"]), "alindi": r["alindi"], "onbellek": True}
    kisa = arama.kisa_ad(ad)
    kel = [k for k in arama._katla(kisa).split() if len(k) > 2] or arama._katla(kisa).split()
    # şirket sayfası: daha önce firma aramasında bulunduysa onu kullan
    sirket = ((arama.kayitli(anahtar) or {}).get("linkedin") or {}).get("url", "")
    with ThreadPoolExecutor(4) as ex:            # the four searches run side by side
        is1, is2, ki1, ki2 = ex.map(_ara, (f'site:linkedin.com/jobs/view "{kisa}"', f'"{kisa}" linkedin iş ilanı Ankara',
                                           f'site:linkedin.com/in "{kisa}"', f'site:tr.linkedin.com/in "{kisa}" Ankara'))
    ilanlar, gorulen = [], set()
    for s in is1 + is2:
        u = re.sub(r"[?#].*$", "", s["url"])
        if not _li(u) or "/jobs/view/" not in u or u in gorulen:
            continue
        if not _ilgili(kel, s["baslik"] + " " + s["ozet"] + " " + u):
            continue
        gorulen.add(u)
        b = re.sub(r"\s*[|\-–]\s*LinkedIn.*$", "", s["baslik"]).strip()
        ilanlar.append({"baslik": b[:160], "url": u, "ozet": s["ozet"][:300]})
    profiller = {}
    for s in ki1 + ki2:
        u = re.sub(r"[?#].*$", "", s["url"])
        if not _li(u) or "/in/" not in u:
            continue
        metin = s["baslik"] + " " + s["ozet"]
        if _ilgili(kel, metin):
            profiller[u] = metin           # yalnız sayım için; isim saklanmaz
    okullar, alanlar = Counter(), Counter()
    for metin in profiller.values():
        if o := _okul(metin):
            okullar[o] += 1
        alanlar.update({ad_ for ad_, p in ALANLAR if re.search(p, metin, re.I)})
    q = urllib.parse.quote(kisa)
    veri = {
        "ilanlar": ilanlar[:12],
        "ekip": {"profil": len(profiller),
                 "okullar": [{"ad": k, "n": n} for k, n in okullar.most_common(8)],
                 "alanlar": [{"ad": k, "n": n} for k, n in alanlar.most_common(8)]},
        "sirket_url": sirket,
        "calisanlar_url": (sirket.rstrip("/") + "/people/") if sirket else f"https://www.linkedin.com/search/results/people/?keywords={q}",
        "ilan_ara_url": f"https://www.linkedin.com/jobs/search/?keywords={q}&location=Ankara",
        "ad": kisa,
    }
    with _db() as c:
        c.execute("insert or replace into linkedin_firma values (?,?,?)", (anahtar, json.dumps(veri, ensure_ascii=False), time.time()))
    return {**veri, "alindi": time.time(), "onbellek": False}


# ---------------- tek ilanın detayı (LinkedIn'in giriş istemeyen herkese açık ilan sayfası) ----------------
import html as _html  # noqa: E402
import urllib.request  # noqa: E402

UA = "OSTIM-Radar/1.0 (+https://92-5-172-112.sslip.io/bot)"
_son_istek = [0.0]


def _ilan_id(url: str) -> str:
    m = re.search(r"/jobs/view/(?:[^/?#]*?-)?(\d{8,12})(?:[/?#]|$)", url or "")
    return m[1] if m else ""


def _temiz(s: str) -> str:
    s = re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", s or "")
    s = _html.unescape(re.sub(r"<[^>]+>", " ", s))
    return "\n".join(" ".join(x.split()) for x in s.splitlines() if x.strip())


def _getir(url: str) -> str:
    """LinkedIn'e kibar istek: istekler arası en az 3 sn, 429'da bir kez bekleyip tekrar. Engel aşılmaz."""
    for deneme in range(2):
        bekle = _son_istek[0] + 3 - time.time()
        if bekle > 0:
            time.sleep(bekle)
        _son_istek[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read(1_500_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429 and deneme == 0:
                time.sleep(5)
                continue
            raise
    return ""


def ilan_detay(url: str, zorla: bool = False) -> dict:
    """{baslik, firma, yer, aciklama, kriterler:[{ad, deger}], url}. Hata olursa {'hata': ...}."""
    jid = _ilan_id(url)
    if not jid:
        return {"hata": "LinkedIn ilan adresi tanınmadı."}
    with _db() as c:
        c.execute("create table if not exists linkedin_ilan(id text primary key, veri text, alindi real)")
        r = c.execute("select veri, alindi from linkedin_ilan where id=?", (jid,)).fetchone()
    if r and not zorla and time.time() - r["alindi"] < SURE:
        return {**json.loads(r["veri"]), "alindi": r["alindi"], "onbellek": True}
    try:
        h = _getir(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jid}")
    except Exception as e:
        return {"hata": f"LinkedIn ilanı vermedi ({getattr(e, 'code', type(e).__name__)}). Biraz sonra tekrar deneyin."}
    if re.search(r"authwall|checkpoint|captcha", h[:50000], re.I) or len(h) < 500:
        return {"hata": "LinkedIn bu ilanı giriş duvarının arkasına koydu; açılamadı."}
    def bul(p):
        m = re.search(p, h, re.S)
        return _temiz(m[1]) if m else ""
    veri = {
        "id": jid, "url": f"https://www.linkedin.com/jobs/view/{jid}/",
        "baslik": bul(r'<h2[^>]*top-card-layout__title[^>]*>(.*?)</h2>'),
        "firma": bul(r'topcard__org-name-link[^>]*>(.*?)</a>') or bul(r'topcard__flavor[^>]*>(.*?)</span>'),
        "yer": bul(r'topcard__flavor--bullet[^>]*>(.*?)</span>'),
        "aciklama": bul(r'show-more-less-html__markup[^>]*>(.*?)</div>')[:6000],
        "kriterler": [{"ad": _temiz(a), "deger": _temiz(b)} for a, b in re.findall(
            r'description__job-criteria-subheader[^>]*>(.*?)</h3>.*?description__job-criteria-text[^>]*>(.*?)</span>', h, re.S)],
    }
    if not veri["aciklama"]:
        return {"hata": "İlan sayfası geldi ama açıklama okunamadı."}
    with _db() as c:
        c.execute("insert or replace into linkedin_ilan values (?,?,?)", (jid, json.dumps(veri, ensure_ascii=False), time.time()))
    return {**veri, "alindi": time.time(), "onbellek": False}
