"""İnternette firma arama: önce sunucudaki SearXNG, olmazsa DDGS, sonra Brave Search API ve Serper.dev.

Firma OSTİM kaynaklarında yoksa ya da sitesi açılmıyorsa aynı adla internette aranır:
resmi site adayı, LinkedIn şirket sayfası, Google işletme bilgisi (Serper) ve ilk sonuçların
kısa özetleri kaydedilir. Anahtarlar panelden girilir (data/brave_key, data/serper_key), ortam
değişkeni (BRAVE_API_KEY, SERPER_API_KEY) yedektir; API anahtarı hiçbir yanıtta geri dönmez.
Arama sayfaları kazınmaz: yalnızca resmi API'ler. Brave saniyede 1 isteğe izin verir.
"""
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import ag

ANAHTAR_DOSYA = {"brave": ag.VERI / "brave_key", "serper": ag.VERI / "serper_key"}
ORTAM = {"brave": "BRAVE_API_KEY", "serper": "SERPER_API_KEY"}
SEARXNG = "http://127.0.0.1:8888/search"      # yalnız sunucunun içinden erişilir
MOTOR_AD = {"searxng": "SearXNG", "ddgs": "DDGS (anahtarsız)", "brave": "Brave API", "serper": "Serper (Google)"}
SURE = 60 * 86400
ARALIK = {"brave": 1.15, "serper": 0.3}
_son = {"brave": 0.0, "serper": 0.0}
_bekle_kadar: dict = {}     # motor -> (zaman, neden): kota ya da anahtar hatasında motoru bir süre atla
_kilit = threading.Lock()


class AramaYok(Exception):
    """Kayıtlı arama anahtarı yok ya da hepsi şu an kullanılamıyor."""


def anahtar(motor: str) -> str:
    try:
        k = ANAHTAR_DOSYA[motor].read_text().strip()
    except Exception:
        k = ""
    return k or os.environ.get(ORTAM[motor], "").strip()


def _searxng(q: str) -> dict:
    """Kendi SearXNG'miz: birçok arama motorunun sonucunu tek listede verir, anahtar istemez."""
    u = SEARXNG + "?" + urllib.parse.urlencode({"q": q, "format": "json", "language": "tr"})
    try:
        with urllib.request.urlopen(u, timeout=15) as r:
            j = json.loads(r.read(5_000_000))
    except Exception as e:
        raise RuntimeError(type(e).__name__) from None
    return {"sonuclar": [{"baslik": x.get("title") or "", "url": x["url"], "ozet": x.get("content") or "", "ek": []}
                         for x in j.get("results", [])[:15] if str(x.get("url", "")).startswith(("http://", "https://"))], "kg": None}


def _ddgs_var() -> bool:
    try:
        import ddgs  # noqa: F401
        return True
    except Exception:
        return False


def hazir() -> bool:
    return _ddgs_var() or any(anahtar(m) for m in ANAHTAR_DOSYA)


def _ddgs(q: str) -> dict:
    """AkademikIz'deki gibi anahtarsız DDGS (Brave/DuckDuckGo/Google sonuç sayfaları); motorlar sırayla denenir."""
    from ddgs import DDGS
    son_hata, t0 = None, time.time()
    for backend in ("brave", "duckduckgo", "auto"):
        if time.time() - t0 > 5:         # an engine is not answering: leave it to the next source instead of waiting again
            break
        try:
            rows = DDGS(timeout=6).text(q, max_results=10, region="tr-tr", backend=backend) or []
        except Exception as e:
            son_hata = e
            continue
        sonuc = [{"baslik": x.get("title", ""), "url": x.get("href", ""), "ozet": x.get("body", ""), "ek": []}
                 for x in rows if isinstance(x, dict) and str(x.get("href", "")).startswith(("http://", "https://"))]
        if sonuc:
            return {"sonuclar": sonuc, "kg": None, "alt_motor": backend}
    if son_hata:
        raise RuntimeError(str(son_hata)[:160])
    return {"sonuclar": [], "kg": None}


def db():
    c = ag.baglan()
    c.executescript("""
    create table if not exists firma_arama(anahtar text primary key, ad text, sorgu text, motor text, veri text, alindi real);
    create table if not exists arama_kullanim(gun text, motor text, n integer, hata integer, primary key(gun, motor));
    create table if not exists arama_durum(motor text primary key, son_ok real, son_hata real, hata text);
    """)
    return c


def _kaydet_kullanim(motor: str, ok: bool, hata: str = ""):
    gun = time.strftime("%Y-%m-%d")
    with db() as c:
        c.execute("insert into arama_kullanim values (?,?,1,?) on conflict(gun, motor) do update set n=n+1, hata=hata+?",
                  (gun, motor, 0 if ok else 1, 0 if ok else 1))
        if ok:
            c.execute("insert into arama_durum values (?,?,null,null) on conflict(motor) do update set son_ok=?",
                      (motor, time.time(), time.time()))
        else:
            c.execute("insert into arama_durum values (?,null,?,?) on conflict(motor) do update set son_hata=?, hata=?",
                      (motor, time.time(), hata, time.time(), hata))


def _istek(req: urllib.request.Request, motor: str) -> dict:
    with _kilit:
        bekle = _son[motor] + ARALIK[motor] - time.time()
        if bekle > 0:
            time.sleep(bekle)
        _son[motor] = time.time()
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.loads(r.read(3_000_000))
    except urllib.error.HTTPError as e:
        kalan = e.headers.get("X-RateLimit-Remaining", "") if e.headers else ""
        if e.code == 429 and motor == "brave" and not re.search(r"(^|,)\s*0\s*$", kalan):
            _bekle_kadar[motor] = (time.time() + 5, "saniyelik sınır")
            neden = "saniyelik istek sınırı"
        elif e.code in (402, 429):
            _bekle_kadar[motor] = (time.time() + 6 * 3600, "kota doldu")
            neden = "kota ya da kredi bitti"
        elif e.code in (401, 403, 422):
            _bekle_kadar[motor] = (time.time() + 24 * 3600, "anahtar geçersiz")
            neden = "anahtar geçersiz ya da yetkisiz"
        else:
            neden = f"HTTP {e.code}"
        _kaydet_kullanim(motor, False, neden)
        raise RuntimeError(neden) from None
    except Exception as e:
        _kaydet_kullanim(motor, False, type(e).__name__)
        raise RuntimeError(type(e).__name__) from None


def _host(u: str) -> str:
    return (urllib.parse.urlsplit(u).hostname or "").lower().removeprefix("www.")


def _brave(q: str) -> dict:
    u = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": q, "count": 10, "country": "TR", "search_lang": "tr", "safesearch": "moderate"})
    j = _istek(urllib.request.Request(u, headers={"X-Subscription-Token": anahtar("brave"), "Accept": "application/json"}),
               "brave")
    sonuc = [{"baslik": x.get("title", ""), "url": x.get("url", ""), "ozet": re.sub(r"<[^>]+>", "", x.get("description") or ""),
              "ek": [re.sub(r"<[^>]+>", "", e) for e in (x.get("extra_snippets") or [])][:3]}
             for x in (j.get("web") or {}).get("results", []) if isinstance(x, dict) and x.get("url")]
    return {"sonuclar": sonuc, "kg": None}


def _serper(q: str) -> dict:
    req = urllib.request.Request("https://google.serper.dev/search",
                                 data=json.dumps({"q": q, "gl": "tr", "hl": "tr", "num": 10}).encode(),
                                 headers={"X-API-KEY": anahtar("serper"), "Content-Type": "application/json"})
    j = _istek(req, "serper")
    sonuc = [{"baslik": x.get("title", ""), "url": x.get("link", ""), "ozet": x.get("snippet", ""), "ek": []}
             for x in j.get("organic", []) if isinstance(x, dict) and x.get("link")]
    kg = j.get("knowledgeGraph") if isinstance(j.get("knowledgeGraph"), dict) else None
    if kg:
        att = kg.get("attributes") or {}
        kg = {"ad": kg.get("title"), "tur": kg.get("type"), "web": kg.get("website"), "aciklama": kg.get("description"),
              "adres": att.get("Adres") or att.get("Address"), "telefon": att.get("Telefon") or att.get("Phone")}
    return {"sonuclar": sonuc, "kg": kg}


def _ara_ver(motor: str, sure: float) -> None:
    """A free engine that was slow and gave nothing is left alone for 15 minutes, if an engine with a key can answer."""
    if motor in ("searxng", "ddgs") and sure > 2.5 and any(
            anahtar(m) and (_bekle_kadar.get(m) or (0,))[0] <= time.time() for m in ANAHTAR_DOSYA):
        _bekle_kadar[motor] = (time.time() + 900, "yanıt vermiyor, kısa süre atlandı")


def ara(sorgu: str) -> dict:
    """{'motor', 'sonuclar', 'kg'}; sıra: SearXNG, DDGS, Brave, Serper. Hiçbiri yoksa AramaYok."""
    hatalar, denendi = [], False
    for motor, fn in (("searxng", _searxng), ("ddgs", _ddgs), ("brave", _brave), ("serper", _serper)):
        if motor == "ddgs" and not _ddgs_var():
            continue
        if motor not in ("searxng", "ddgs") and not anahtar(motor):
            continue
        b = _bekle_kadar.get(motor)
        if b and b[0] > time.time():
            hatalar.append(f"{MOTOR_AD[motor]}: {b[1]}")
            continue
        denendi, t0 = True, time.time()
        try:
            r = fn(sorgu)
        except RuntimeError as e:
            if motor == "searxng":                       # kapalıysa her aramada beklemesin
                _bekle_kadar[motor] = (time.time() + 60, "kısa süre atlandı")
                _kaydet_kullanim(motor, False, str(e))
            _ara_ver(motor, time.time() - t0)
            hatalar.append(f"{MOTOR_AD[motor]}: {e}")
            continue
        _kaydet_kullanim(motor, True)
        if r["sonuclar"] or r["kg"]:
            return {"motor": motor, **r}
        _ara_ver(motor, time.time() - t0)
        hatalar.append(f"{MOTOR_AD[motor]}: sonuç yok")
    if not denendi and not hatalar:
        raise AramaYok("Arama motoru yok: sunucuda ddgs paketi kurulu değil.")
    if not denendi:
        raise AramaYok("; ".join(hatalar))
    return {"motor": None, "sonuclar": [], "kg": None, "hatalar": hatalar}


# ---------------- firma adına göre arama ----------------
HUKUKI = re.compile(r"\b(san(ayi|ayii)?|tic(aret)?|ltd|limited|şti|sti|şirketi|sirketi|a\.?\s?ş|a\.s|anonim|ve|ith(alat)?|"
                    r"ihr(acat)?|paz(arlama)?|dış|dis|ins(aat)?|taah(hüt)?|koll?|kooperatifi|org|loj|hiz(met(ler)?i?)?|"
                    r"müh|imalat|üretim|uretim|end(üstri(yel)?|ustri(yel)?)?)\b\.?", re.I)
GENEL = {"makina", "makine", "makinalari", "teknoloji", "teknolojileri", "teknolojisi", "elektronik", "savunma",
         "otomotiv", "enerji", "metal", "plastik", "kalip", "grup", "group", "sistem", "sistemleri", "systems",
         "technology", "technologies", "engineering", "industry", "industries", "international", "otomasyon",
         "kimya", "medikal", "havacilik", "kompozit", "kaucuk", "dokum", "muhendislik", "danismanlik", "yazilim",
         "bilisim", "elektrik", "insaat", "yapi", "celik", "turkiye", "turkey", "ankara", "ostim", "osgb",
         "is", "guvenligi", "saglik", "egitim", "mimarlik", "proje", "lojistik", "gida", "tekstil", "ambalaj",
         "hidrolik", "pnomatik", "optik", "kablo", "cam", "ahsap", "mobilya", "boya", "kaplama", "isil", "islem",
         "hassas", "parca", "yedek", "ticaret", "sanayi", "ve", "the", "of", "and", "co", "inc", "ltd", "tic", "san"}
DIZIN = ("linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "tiktok.com",
         "pinterest.com", "wikipedia.org", "ostim.org.tr", "ostimsavunma.org", "htk.org.tr", "isim.org.tr",
         "medikalkume.com", "ostimenerjik.com", "kaucukteknolojileri.com", "anadoluraylisistemler.org", "ostimteknopark.com.tr", "gov.tr",
         "kariyer.net", "secretcv.com", "yenibiris.com", "eleman.net", "sahibinden.com", "hepsiburada.com",
         "trendyol.com", "n11.com", "amazon.com", "amazon.com.tr", "armut.com", "bulurum.com", "firmasec.com",
         "europages", "kompass.com", "made-in-china.com", "alibaba.com", "tradekey.com", "globalpiyasa.com",
         "turkishexporter", "dnb.com", "bloomberg", "zoominfo.com", "rocketreach.co", "crunchbase.com",
         "glassdoor", "indeed.com", "google.com", "yandex", "foursquare.com", "tripadvisor", "cylex", "tuugo",
         "yelp.com", "opencorporates.com", "issuu.com", "scribd.com", "medium.com", "tobb.org.tr", "aso.org.tr",
         "ito.org.tr", "hurriyet.com.tr", "milliyet.com.tr", "sabah.com.tr", "aa.com.tr", "trthaber.com",
         "ntv.com.tr", "cnnturk.com", "haberturk.com", "sozcu.com.tr", "dunya.com", "ekonomim.com",
         "bloomberght.com", "defenceturk.net", "savunmasanayist.com", "ticaretsicil", "firmarehberi",
         "rehberi", "infobel", "companieshouse", "endeksa", "isbank", "garanti", "biz.ua", "linktr.ee", "bing.com")


def _katla(s: str) -> str:
    s = (s or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


def kisa_ad(ad: str) -> str:
    """Sorguda kullanılan ad: hukuki ekler atılır, ilk 3 kelime."""
    t = re.sub(r"[\"'“”‘’()\[\]]", " ", ad or "")
    t = HUKUKI.sub(" ", t)
    kel = [w for w in re.split(r"[\s,;/]+", t) if w and w not in ("-", "&", ".")]
    return " ".join(kel[:3]).strip(" .-") or (ad or "").strip()


def ayirt_edici(ad: str) -> list[str]:
    """Adın firmaya özgü kelimeleri (katlanmış): genel sektör kelimeleri ve hukuki ekler hariç."""
    out = []
    for w in re.findall(r"[0-9a-z]+", _katla(HUKUKI.sub(" ", ad or ""))):
        if w in GENEL or (len(w) < 3 and not re.search(r"\d", w)) or w in out:
            continue
        out.append(w)
    return out[:4]


def _dizin_mi(host: str) -> bool:
    return any(host == d or host.endswith("." + d) or (("." not in d) and d in host) for d in DIZIN)


def _puan(ad_kel: list[str], url: str, baslik: str) -> int:
    host = _host(url)
    etiket = _katla(host.split(".")[0] if not host.startswith(("m.", "tr.", "en.")) else host.split(".")[1])
    p = 0
    if any(k in etiket for k in ad_kel) or (len(etiket) >= 4 and etiket in "".join(ad_kel)):
        p += 3
    if any(re.search(rf"\b{re.escape(k)}", _katla(baslik)) for k in ad_kel):
        p += 1
    return p


def secim(ad: str, r: dict, bilinen: tuple = ()) -> dict:
    """Arama sonucundan resmi site, LinkedIn sayfası ve kısa sonuç listesi çıkarır."""
    kel = ayirt_edici(ad)
    sonuclar = r.get("sonuclar") or []
    kg = r.get("kg") or None
    resmi, neden = None, ""
    if kg and kg.get("web") and kel and (_puan(kel, kg["web"], kg.get("ad") or "") >= 3
                                         or any(re.search(rf"\b{re.escape(k)}", _katla(kg.get("ad") or "")) for k in kel)):
        resmi, neden = kg["web"], "Google işletme kaydındaki site"
    if not resmi:
        for s in sonuclar[:8]:
            h = _host(s["url"])
            if not h or _dizin_mi(h):
                continue
            if _puan(kel, s["url"], s["baslik"]) >= 3:
                resmi, neden = s["url"], f"aramada adı ve alan adı eşleşen ilk site ({h})"
                break
    if resmi:
        p = urllib.parse.urlsplit(resmi)
        resmi = f"{p.scheme or 'https'}://{p.netloc.lower()}"
    linkedin = next(({"url": s["url"], "baslik": s["baslik"], "ozet": s["ozet"]} for s in sonuclar
                     if "linkedin.com/company/" in s["url"] and kel
                     and any(re.search(rf"\b{re.escape(k)}", _katla(s["baslik"] + " " + s["url"])) for k in kel)), None)
    liste, gorulen = [], set()
    for s in sonuclar:
        if s["url"] in gorulen:
            continue
        gorulen.add(s["url"])
        ilgili = _puan(kel, s["url"], s["baslik"]) > 0 or any(
            re.search(rf"\b{re.escape(k)}", _katla(s["ozet"])) for k in kel)
        liste.append({"baslik": s["baslik"][:160], "url": s["url"], "ozet": " ".join([s["ozet"], *s.get("ek", [])])[:400],
                      "host": _host(s["url"]), "ilgili": bool(ilgili)})
    bilinen_k = {_host(b) for b in bilinen if b}
    return {"resmi_site": resmi, "resmi_neden": neden, "yeni_site": bool(resmi and _host(resmi) not in bilinen_k),
            "linkedin": linkedin, "bilgi": kg, "sonuclar": liste[:8], "ayirt_edici": kel}


def kayitli(anahtar_: str) -> dict | None:
    with db() as c:
        r = c.execute("select veri, alindi from firma_arama where anahtar=?", (anahtar_,)).fetchone()
    if not r:
        return None
    try:
        return {**json.loads(r["veri"]), "alindi": r["alindi"]}
    except Exception:
        return None


def firma_ara(anahtar_: str, ad: str, bilinen: tuple = (), zorla: bool = False, il: str = "Ankara") -> dict:
    """Firma adıyla arar, sonucu 60 gün saklar. Önce tırnaklı ad + il, sonuç yoksa tırnaksız.
    LinkedIn şirket sayfası çıkmadıysa bir de site:linkedin.com/company sorgusu yapılır (AkademikIz'deki yol)."""
    if not zorla:
        k = kayitli(anahtar_)
        if k and time.time() - k["alindi"] < SURE and k.get("motor"):
            return {**k, "onbellek": True}
    kisa = kisa_ad(ad)
    il = (il or "Ankara").strip()
    sorgular = [f'"{kisa}" {il}', f"{kisa} OSTİM Ankara" if il == "Ankara" else f"{kisa} {il} firma"]
    r, sorgu = {"motor": None, "sonuclar": [], "kg": None}, sorgular[0]
    for sorgu in sorgular:
        r = ara(sorgu)
        if r["sonuclar"] or r["kg"]:
            break
    veri = {"sorgu": sorgu, "motor": r.get("motor"), "hatalar": r.get("hatalar") or [], "il": il, **secim(ad, r, bilinen)}
    if not veri["linkedin"] and veri["ayirt_edici"]:
        try:
            rl = ara(f'site:linkedin.com/company "{kisa}"')
            li = secim(ad, {"sonuclar": rl["sonuclar"], "kg": None}, bilinen)["linkedin"]
            if li:
                veri["linkedin"], veri["linkedin_sorgu"] = li, True
        except Exception:
            pass   # LinkedIn sorgusu olmazsa ana sonuç yine kaydedilir
    with db() as c:
        c.execute("insert or replace into firma_arama values (?,?,?,?,?,?)",
                  (anahtar_, ad, sorgu, r.get("motor"), json.dumps(veri, ensure_ascii=False), time.time()))
    return {**veri, "alindi": time.time(), "onbellek": False}


def durum() -> dict:
    """Panel için: hangi anahtar kayıtlı, son başarı/hata, bugünkü ve bu ayki istek sayısı."""
    gun, ay = time.strftime("%Y-%m-%d"), time.strftime("%Y-%m")
    out = {}
    with db() as c:
        for m in ANAHTAR_DOSYA:
            r = c.execute("select son_ok, son_hata, hata from arama_durum where motor=?", (m,)).fetchone()
            g = c.execute("select coalesce(sum(n),0), coalesce(sum(hata),0) from arama_kullanim where motor=? and gun=?",
                          (m, gun)).fetchone()
            a = c.execute("select coalesce(sum(n),0) from arama_kullanim where motor=? and gun like ?", (m, ay + "%")).fetchone()
            b = _bekle_kadar.get(m)
            out[m] = {"ad": MOTOR_AD[m], "anahtar_var": bool(anahtar(m)),
                      "dosyada": ANAHTAR_DOSYA[m].exists(), "son_ok": r["son_ok"] if r else None,
                      "son_hata": r["son_hata"] if r else None, "hata": r["hata"] if r else None,
                      "bugun": g[0], "bugun_hata": g[1], "bu_ay": a[0],
                      "bekliyor": b[1] if b and b[0] > time.time() else None}
        for m in ("searxng", "ddgs"):
            g = c.execute("select coalesce(sum(n),0), coalesce(sum(hata),0) from arama_kullanim where motor=? and gun=?", (m, gun)).fetchone()
            r = c.execute("select son_ok, son_hata, hata from arama_durum where motor=?", (m,)).fetchone()
            out[m] = {"ad": MOTOR_AD[m], "anahtar_var": m == "searxng" or _ddgs_var(), "bugun": g[0], "bugun_hata": g[1],
                      "son_ok": r["son_ok"] if r else None, "hata": r["hata"] if r else None, "bu_ay": None, "bekliyor": None}
        out["firma_sayi"] = c.execute("select count(*) from firma_arama").fetchone()[0]
    return out
