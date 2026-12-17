"""Kümelerin kendini anlattığı sayfalar: hakkında, misyon-vizyon, yönetim, üyelik, iletişim, projeler, sosyal hesaplar.

Küme siteleri aynı altyapıda; sayfa adresleri siteden siteye değiştiği için menüdeki bağlantı yazısından bulunur.
Okunamayan bölüm boş kalır, önceki iyi kayıt silinmez.

Çalıştırma:  python radar/kume_bilgi.py [kod ...]
"""
import html
import json
import re
import time

import kumeler as K

SAYFA = {"hakkinda": r"hakk[ıi]nda|hakk[ıi]m[ıi]zda", "misyon": r"misyon|vizyon",
         "yonetim": r"yönetim (?:ve denetim )?kurulu", "uyelik": r"üyelik|üye olur|bize katıl"}
GOREV = re.compile(r"başkan|üye(?:si)?\b|sayman|sekreter|koordinatör|yönetici|müdür", re.I)
KURUL = re.compile(r"^(?:küme )?(?:yedek )?(yönetim|denetim|disiplin)(?: ve denetim)? kurulu(?:muz)?\s*:?$", re.I)
SOSYAL = {"LinkedIn": "linkedin.com", "Instagram": "instagram.com", "Facebook": "facebook.com", "X": "//x.com", "YouTube": "youtube.com"}


def _kucuk(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def satirlar(h: str) -> list[str]:
    """HTML parçası -> satırlar; başlıklar '# ' ile, liste maddeleri '• ' ile başlar."""
    h = re.sub(r"<(script|style|svg|form)\b.*?</\1>", " ", h, flags=re.S)
    h = re.sub(r"\s+", " ", h)
    h = re.sub(r"<p[^>]*>\s*<strong>([^<]{3,70})</strong>\s*:?\s*</p>", r"<h3>\1</h3>", h)
    h = re.sub(r"<h[1-6][^>]*>", "\n# ", h)
    h = re.sub(r"<li[^>]*>", "\n• ", h)
    h = re.sub(r"</(?:p|li|h[1-6]|div|tr|ul|ol)>|<br[^>]*>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", "", h)).replace("**", "").replace(" ", " ")
    out = [re.sub(r"\s+", " ", x).strip() for x in t.split("\n")]
    return [x for x in out if re.search(r"\w", x)]


def icerik(h: str) -> list[str]:
    m = re.search(r'<div class="icerik".*?(?=<section class="ek-dok|<aside)', h, re.S)
    return satirlar(m.group(0)) if m else []


def _kisi(s: str) -> dict:
    """'AD SOYAD (FİRMA)' ya da 'AD SOYAD - FİRMA'"""
    s = re.sub(r"^[•#*\s]+", "", s).strip()
    m = re.match(r"^(.+?)\s*\(\s*(.+?)\s*\)\.?$", s) or re.match(r"^(.+?)\s+[-–]\s+(.+)$", s)
    return {"ad": m.group(1).strip(), "firma": m.group(2).strip()} if m else {"ad": s, "firma": ""}


def yonetim(sat: list[str]) -> list[dict]:
    """Kurul sayfası -> [{kurul, gorev, ad, firma}]. Sitelerdeki beş ayrı yazım biçimini okur."""
    out, kurul, gorev, atla = [], "Yönetim Kurulu", "", False
    for ham in sat:
        s = re.sub(r"^[•#\s]+", "", ham).strip()
        if re.search(r"kurulu başkanları$", _kucuk(s)) or _kucuk(s).startswith("yedek"):
            atla = True                                    # geçmiş başkanlar ve yedekler listeye girmez
            continue
        if (m := KURUL.match(_kucuk(s))):
            kurul, gorev, atla = m.group(1).capitalize() + " Kurulu", "", False
            continue
        if atla:
            continue
        if (m := re.match(r"^([^:(]{3,60}?)\s*:\s*(.*)$", s)) and GOREV.search(_kucuk(m.group(1))):
            gorev, s = m.group(1).strip(), m.group(2).strip()
        elif (m := re.match(r"^(Küme Koordinatörü|Proje Yöneticisi|Koordinatör)\s+(\S.+)$", s)):
            gorev, s = m.group(1), m.group(2)
        elif GOREV.search(_kucuk(s)) and "(" not in s and " - " not in s and len(s) < 50:
            gorev, s = s, ""
        elif (m := re.match(r"^(.+? - .+?)\s*\((.+)\)$", s)):      # AD - FİRMA (Görev)
            s, gorev = m.group(1), m.group(2)
        elif not gorev and ham.startswith("•"):
            gorev = "Üye"                                  # yalnız kurum adı yazılmış liste
        elif not gorev:
            if out and not out[-1]["firma"] and " - " not in s and "(" not in s:
                out[-1]["firma"] = s                        # görev / ad / firma alt alta yazılmış
                continue
            if " - " not in s and "(" not in s:
                continue
            gorev = "Üye"
        if not s:
            continue
        g = re.sub(r"\s+", " ", _kucuk(gorev)).replace("yrd", "yardımcısı").replace("başkan yardımcısı.", "başkan yardımcısı")
        for ad in ("yönetim", "denetim", "disiplin"):
            if f"{ad} kurulu" in g:
                kurul = ad.capitalize() + " Kurulu"
                g = re.sub(rf"{ad} kurulu ?", "", g).strip()
        g = {"başkanı": "başkan", "üyesi": "üye", "sayman üyesi": "sayman", "sayman üye": "sayman"}.get(g, g)
        g = (g[:1].replace("i", "İ").upper() + g[1:]) or "Üye"
        g = g.replace("ur-ge", "UR-GE").replace("ypf", "YPF")
        ekip = re.search(r"koordinatör|yönetici", g, re.I)
        out.append({"kurul": "Ekip" if ekip else kurul, "gorev": g, **_kisi(s)})
        gorev = ""
    return [x for x in out if 4 < len(x["ad"]) < 60]


def misyon(sat: list[str]) -> list[dict]:
    """[{baslik, metin}]: Misyonumuz / Vizyonumuz / Stratejimiz"""
    out = []
    for s in sat:
        s = re.sub(r"^[•#\s]+", "", s).strip()
        m = re.match(r"^(misyonumuz|vizyonumuz|stratejimiz|hedeflerimiz|misyon|vizyon|hedefler)\b\s*:?\s*(.*)$", s.replace("İ", "i"), re.I)
        if m and (not m.group(2) or s[:3].isupper() or ":" in s[:16]):
            ad = _kucuk(m.group(1))
            out.append({"baslik": ad.capitalize(), "metin": s[len(s) - len(m.group(2)):].strip(" ;:") if m.group(2) else ""})
        elif out:
            out[-1]["metin"] = (out[-1]["metin"] + "\n" + s).strip()
    return [x for x in out if len(x["metin"]) > 20]


def projeler(h: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<a href="(/projeler/[^"]+)" class="project-list-card".*?</a>', h, re.S):
        k = m.group(0)
        b = re.search(r'card__title"[^>]*>(.*?)</h', k, re.S)
        a = re.search(r'card__description"[^>]*>(.*?)</div>', k, re.S)
        if b:
            out.append({"yol": m.group(1), "ad": K.temiz(b.group(1)), "metin": K.temiz(a.group(1))[:260] if a else ""})
    return out


def oku(site: str, getir=None, bekle=K.BEKLE) -> dict:
    getir = getir or K.getir
    ana = getir(site)
    menu = [(y.strip(), K.temiz(a)) for y, a in re.findall(r'<a[^>]+href="/?(kurumsal/[^"#]+)"[^>]*>(.*?)</a>', ana, re.S)]
    v = {"site": site, "kaynak": {}}
    m = re.search(r'<meta name="description" content="([^"]*)"', ana)
    v["ozet"] = K.temiz(m.group(1)) if m else ""
    v["sosyal"] = {}
    for u in re.findall(r'href="(https?://[^"]+)"', ana):
        for ad, alan in SOSYAL.items():
            if alan in u.replace("www.", "") and ad not in v["sosyal"]:
                u = html.unescape(u)
                if (g := re.search(r"accounts/login/\?next=(?:%2F|/)([\w.]+)", u)):
                    u = f"https://www.instagram.com/{g.group(1)}/"
                v["sosyal"][ad] = u.split("?")[0]
    ham = {}
    for ad, desen in SAYFA.items():
        for y, yazi in menu:
            if re.search(desen, _kucuk(yazi)) and not re.search(r"başvuru|yönetmeli|etik", _kucuk(yazi)):
                time.sleep(bekle)
                try:
                    ham[ad] = icerik(getir(f"{site}/{y}"))
                    v["kaynak"][ad] = f"{site}/{y}"
                except Exception:
                    ham[ad] = []
                break
    v["hakkinda"] = [x.lstrip("_ ") for x in ham.get("hakkinda", []) if not re.match(r"^\d{4} ?- ?\d{4} ?:|^# ?Yönetim Kurulu Başkanları|^Yönetim Kurulu Başkanları", x)]
    v["misyon"] = misyon(ham.get("misyon", []))
    v["yonetim"] = yonetim(ham.get("yonetim", []))
    v["uyelik"] = [x for x in (re.sub(r"[^\w\s.,;:'’\"“”()/&%+=•#–-]", "", y).strip() for y in ham.get("uyelik", []))
                   if not re.search(r"\biban\b|hesap ad|hesap no|banka|aidat|tıklay|indirin|aşağıdan ulaş|\(?ek-\d\)?(?:\.docx)?$", _kucuk(x))]
    yil = re.search(r"\b(19[89]\d|20[0-3]\d)\b(?=[^.]{0,400}(?:kurul|başla|bu yana|bir araya getir))", " ".join(v["hakkinda"]))
    v["yil"] = int(yil.group(1)) if yil else None
    for ad, yol in (("iletisim", "/iletisim"), ("projeler", "/projeler")):
        time.sleep(bekle)
        try:
            h = getir(site + yol)
        except Exception:
            h = ""
        if ad == "projeler":
            v[ad] = [{**p, "url": site + p.pop("yol")} for p in projeler(h)]
            continue
        s = [K.temiz(x) for x in re.findall(r'<div class="line"[^>]*>(.*?)</div>', h, re.S)]
        simge = re.findall(r'<div class="line"[^>]*>.*?bi-([a-z]+)', h, re.S)
        t = {}
        for i, x in zip(simge, s):
            if x:
                t.setdefault({"pin": "adres", "telephone": "telefon", "printer": "faks", "envelope": "eposta"}.get(i, i), x)
        v[ad] = t
    return v


def db():
    c = K.db()
    c.execute("create table if not exists kume_bilgi(kod text primary key, veri text, alindi real)")
    return c


def kaydet(c, kod: str, site: str, log=print):
    v = oku(site)
    r = c.execute("select veri from kume_bilgi where kod=?", (kod,)).fetchone()
    eski = json.loads(r[0]) if r else {}
    for a in ("hakkinda", "misyon", "yonetim", "uyelik", "iletisim", "projeler", "sosyal", "ozet", "yil"):
        v[a] = v.get(a) or eski.get(a) or v.get(a)
    c.execute("insert or replace into kume_bilgi values (?,?,?)", (kod, json.dumps(v, ensure_ascii=False), time.time()))
    c.commit()
    log(f"{kod}: küme bilgisi okundu ({len(v['hakkinda'])} satır tanıtım, {len(v['yonetim'])} kurul üyesi, {len(v['projeler'])} proje)")


def calis(sadece=None, log=print, dur=None):
    c = db()
    for kod, _, site in K.KUMELER:
        if (sadece and kod not in sadece) or (dur and dur()):
            continue
        try:
            kaydet(c, kod, site, log)
        except Exception as e:
            log(f"{kod} küme bilgisi hata {e!r}"[:200])


if __name__ == "__main__":
    import sys
    calis(sys.argv[1:] or None)
