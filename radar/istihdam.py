"""OSTİM İstihdam Ofisi (ostimistihdam.com) iş ve staj ilanları.

Site OSTİM OSB'nin; ilanların sisteme alınması OSTİM Yönetim Kurulu Başkanı onayıyla yapılıyor
(2026-12-14). Okuma ag.getir ile: dürüst kimlik, robots.txt'ye uyum, istekler arası bekleme.
Yalnız herkese açık ilan sayfaları okunur; aday ve başvuru bilgisi (giriş gerektiren yerler) okunmaz.

Çalıştırma:  python3 -B radar/istihdam.py      →  data/istihdam.json
"""
import html
import json
import re
import sys
import time
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ag  # noqa: E402

KOK = "https://www.ostimistihdam.com"
CIKTI = ag.VERI / "istihdam.json"
ALANLAR = ("Meslek Kodu", "Çalışma Tipi", "Şehir", "Yayın Tarihi", "Son Başvuru", "Durum")
ANAHTAR = {"Meslek Kodu": "meslek", "Çalışma Tipi": "calisma", "Şehir": "yer",
           "Yayın Tarihi": "yayin", "Son Başvuru": "son_basvuru", "Durum": "durum"}


def _satirlar(sayfa: str) -> list[str]:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", sayfa, flags=re.S)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>|</td>|</span>|</a>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "\n", s))
    return [x.strip() for x in s.split("\n") if x.strip()]


def _tarih(t: str) -> str:
    m = re.match(r"(\d\d)\.(\d\d)\.(\d{4})", t or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def adresler() -> list[str]:
    """Site haritasındaki iş ilanı adresleri ile staj ilanları listesindeki adresler."""
    _, sm = ag.getir(KOK + "/sitemap-1.xml")
    out = re.findall(r"<loc>\s*(%s/(?:is|staj)-ilanlari/[^<\s]+)" % re.escape(KOK), sm)
    for tur in ("is-ilanlari", "staj-ilanlari"):
        for sayfa in range(1, 30):
            try:
                _, metin = ag.getir(f"{KOK}/{tur}?page={sayfa}")
            except Exception:
                break
            yeni = [KOK + h for h in re.findall(r'href="(/%s/[^"?#]+)"' % tur, metin)]
            yeni += re.findall(r'href="(%s/%s/[^"?#]+)"' % (re.escape(KOK), tur), metin)
            yeni = [u for u in dict.fromkeys(yeni) if u not in out]
            if not yeni:
                break
            out += yeni
    return list(dict.fromkeys(out))


def ilan(url: str) -> dict:
    _, sayfa = ag.getir(url)
    sat = _satirlar(sayfa)
    baslik = html.unescape(re.sub(r"<[^>]+>", "", (re.search(r"<h1[^>]*>(.*?)</h1>", sayfa, re.S) or [None, ""])[1])).strip()
    firma, firma_url = "", ""
    for m in re.finditer(r'application/ld\+json[^>]*>(.*?)</script>', sayfa, re.S):
        try:
            d = json.loads(m[1])
        except ValueError:
            continue
        if d.get("@type") == "BreadcrumbList":
            for it in d.get("itemListElement", []):
                if str(it.get("item", "")).startswith("/firmalar/") and it.get("item", "").count("/") == 2:
                    firma, firma_url = it.get("name", ""), KOK + it["item"]
    gizli = "Firma bilgileri gizlenmiştir." in sat
    if not firma and not gizli:  # bazı ilanlarda yol kırıntısı yok: <title> "Başlık | Firma | OSTİM İstihdam Ofisi"
        tl = html.unescape((re.search(r"<title>(.*?)</title>", sayfa, re.S) or [None, ""])[1]).split("|")
        if len(tl) >= 3:
            firma = tl[-2].strip()
        m = re.search(r'og:url" content="[^"]*?(/firmalar/[^/"]+)', sayfa)
        firma_url = firma_url or (KOK + m[1] if m else "")
    r = {"url": url, "tur": "staj" if "/staj-ilanlari/" in url else "is", "baslik": baslik,
         "firma": firma, "firma_url": firma_url, "firma_gizli": gizli}
    for i, x in enumerate(sat):
        if x in ALANLAR and i + 1 < len(sat):
            r[ANAHTAR[x]] = sat[i + 1]
    if "İş İlanı Hakkında" in sat or "Staj İlanı Hakkında" in sat:
        b = sat.index("İş İlanı Hakkında") if "İş İlanı Hakkında" in sat else sat.index("Staj İlanı Hakkında")
        son = next((j for j in range(b + 1, len(sat)) if sat[j] in ("Pozisyon Bilgileri", "İlana Başvur")), len(sat))
        r["aciklama"] = "\n".join(sat[b + 1:son])[:4000]
    m = re.search(r"Alım:\s*(\d+)", " ".join(sat))
    if m:
        r["alim"] = int(m[1])
    r["yayin"], r["son_basvuru"] = _tarih(r.get("yayin", "")), _tarih(r.get("son_basvuru", ""))
    r["aktif"] = (r.get("durum", "").lower() != "pasif")
    return r


BILGI_SURUM = 2      # raise when firma_bilgi changes: older records are read again
_ADRES = re.compile(r"\b(mah(?:alle(?:si)?)?|cad(?:de(?:si)?)?|sok(?:ak|ağı)?|sk|cd|blv|bulvar[ıi]?|no|osb|organize sanayi|san(?:ayi)? sit(?:esi)?|kat|blok)\b\s*[.:/]?", re.I)


def _adres_mi(x: str) -> bool:
    return len(x) <= 260 and (len(_ADRES.findall(x)) >= 2 or (bool(re.search(r"\d", x)) and bool(_ADRES.search(x)) and len(x) <= 160))


def firma_bilgi(firma_url: str) -> dict:
    """Sitedeki firma sayfasından adres ve tanıtım. İkisi de isteğe bağlı: yalnız tanıtım yazan firma çok."""
    _, sayfa = ag.getir(firma_url)
    sat = _satirlar(sayfa)
    out = {"alindi": time.time(), "v": BILGI_SURUM, "adres": "", "tanitim": ""}
    if "Sirket Staj Ilanlari" not in sat:
        return out
    govde = sat[sat.index("Sirket Staj Ilanlari") + 2:]        # +2: section link, then the firm name again
    # the site's own footer starts with "Adres" followed by OSTİM's address
    son = next((i for i, x in enumerate(govde) if x == "Adres" and i + 1 < len(govde) and govde[i + 1].startswith("Ostim Organize Sanayi")), len(govde))
    govde = govde[:son]
    adres = next((x for x in govde[:4] if _adres_mi(x)), "")
    out["adres"] = adres
    out["tanitim"] = " ".join(x for x in govde if x != adres)[:1500]
    return out


def ostim_mi(adres: str) -> bool | None:
    """Adres OSTİM OSB'de mi? Adres yoksa None (bilinmiyor)."""
    if not adres:
        return None
    a = adres.replace("İ", "i").replace("I", "ı").lower()
    return "ostim" in a


def _sabirli(fn, url: str, dur=lambda: False):
    """The site answers 429 when pages are read back to back: wait and try the same page again, twice at most."""
    for bekle in (20, 60, 0):
        try:
            return fn(url)
        except urllib.error.HTTPError as e:
            if e.code != 429 or not bekle or dur():
                raise
            time.sleep(bekle)


def topla(log=print, dur=lambda: False, tam: bool = False) -> dict:
    """Günlük iş. Yeni ilanları ve hâlâ aktif görünenleri okur; pasifleşmiş eski ilanlar yeniden okunmaz
    (tam=True hepsini okur). İlan veren firmaların sayfası 30 günde bir okunur (adres → OSTİM etiketi)."""
    try:
        eski = json.loads(CIKTI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        eski = {"ilanlar": [], "firmalar": {}, "hatalar": []}
    onceki = {x["url"]: x for x in eski.get("ilanlar", [])}
    urls = adresler()
    oku = [u for u in urls if tam or u not in onceki or onceki[u].get("aktif")]
    oku += [h["url"] for h in eski.get("hatalar", []) if h["url"] not in oku]
    log(f"{len(urls)} ilan adresi, {len(oku)} tanesi okunacak")
    hatalar = []
    for i, u in enumerate(oku, 1):
        if dur():
            break
        try:
            onceki[u] = _sabirli(ilan, u, dur)
        except Exception as e:  # tek ilan hatası tüm işi durdurmaz
            hatalar.append({"url": u, "hata": f"{type(e).__name__}: {e}"[:200]})
        if i % 20 == 0:
            log(f"{i}/{len(oku)} ilan")
    firmalar = eski.get("firmalar", {})
    gerek = {x["firma_url"] for x in onceki.values() if x.get("firma_url")}
    for fu in sorted(gerek):
        if dur():
            break
        if fu in firmalar and firmalar[fu].get("v") == BILGI_SURUM and time.time() - firmalar[fu].get("alindi", 0) < 30 * 86400:
            continue
        try:
            firmalar[fu] = _sabirli(firma_bilgi, fu, dur)
        except Exception as e:
            log(f"firma okunamadı {fu}: {type(e).__name__}")
    for x in onceki.values():
        fb = firmalar.get(x.get("firma_url") or "", {})
        x["firma_adres"] = fb.get("adres", "")
        x["firma_tanitim"] = fb.get("tanitim", "")
        x["ostim_adres"] = ostim_mi(fb.get("adres", ""))
    veri = {"kaynak": KOK, "alindi": time.time(), "ilanlar": sorted(onceki.values(), key=lambda x: x.get("yayin", ""), reverse=True),
            "firmalar": firmalar, "hatalar": hatalar}
    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    tmp = CIKTI.with_suffix(".tmp")
    tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(CIKTI)
    il = veri["ilanlar"]
    ozet = f"{len(il)} ilan, {sum(x['aktif'] for x in il)} aktif, {len(firmalar)} firma, {len(hatalar)} hata"
    log(ozet)
    return {"ilan": len(il), "aktif": sum(x["aktif"] for x in il), "firma": len(firmalar), "hata": len(hatalar)}


if __name__ == "__main__":
    topla(tam="--tam" in sys.argv)
