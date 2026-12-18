"""Firma siteleri arşivi (data/site.db): sohbetin sorusuna uyan sayfalardan kısa alıntılar.

Arşivi radar/site_tara.py doldurur; burada yalnız okunur. İki kullanım:
- konu: "5 eksen CNC'si olan kim?" -> bütün sitelerde aranır, firma başına en uygun sayfa.
- tek firma: "Alfasis hangi sertifikalara sahip?" -> yalnız o firmanın sitesinde aranır.
"""
import json
import re
import sqlite3
import urllib.parse

import sp_veri as V

DUR = set("""hangi hangileri hangisi firma firmalar firmasi firmalari firmayi firmanin sirket sirketler sirketi sirketleri var mi mu
ne neler nedir olan olanlar yapan yapanlar yapiyor yapar yapabilen yapabilir ureten uretenler uretiyor uretir satan satanlar veren
verenler ostim ostimde ostimdeki osb alaninda alanindaki sektorunde konusunda ile ve veya icin bana bize listele getir goster bul
soyle kim kimler kimde kimin hakkinda bilgi ver is isi isler lazim ariyorum istiyorum en iyi tane kac ankara ankarada bir bu su o
de da mi misin musun nerede nereden nasil sahip olur bulunan bulunuyor calisan adli isimli kullanan kullaniyor hizmeti hizmet
kumesi kumesinde kumede arasinda icinde tum butun varsa lutfen merhaba selam acaba peki si su nin nun i u a e""".split())
NIYET = re.compile(r"firma|sirket|yapan|ureten|satan|kimde|olan kim|yapiyor|uretiyor|imalat|uretim|tedarik|hizmet|tezgah|makine|makina|"
                   r"sertifika|belge|lazim|ariyorum|yaptir")
ALINTI = 300
# Sayfada aranan işin çevresindeki izler: firma bu işi kendi mi yapıyor, yoksa ürünü mü satıyor?
YAPAR = re.compile(r"uretiyoruz|uretmekte|uretimi yap|imal et|imalati yap|imalatimiz|uretimimiz|uretim tesis|tesisimiz|fabrikamiz|atolye|"
                   r"makin[ae] park|tezgah park|makin[ae] listesi|parkurumuz|tezgahlarimiz|bunyemizde|fason|hizmeti ver|hizmet vermekte|"
                   r"hizmetlerimiz|isliyoruz|islenmekte|yapmaktayiz|yapmaktadir|yapilmaktadir|kapasitemiz|yapiyoruz|"
                   r"talasli imalat|uretim yetkinlik|uretim kabiliyet|uretim alt ?yapi|we manufacture|our machine|machine park")
SATAR = re.compile(r"satilik|ikinci el|2\. ?el|2 el|distribut|bayisi|bayilik|bayimiz|temsilci|mumessil|ithalat|stoktan|stoklarimiz|sepete|"
                   r"satis fiyat|fiyatlari|fiyat listesi|satisini|satis ve servis|satis sonrasi|makin[ae] satis|teknik servis|yetkili servis|"
                   r"toptan|perakende|markalarimiz|dealer|reseller|for sale")
SATICI_SORU = re.compile(r"\bsat(?:an|ici|is|in al)|bayi|distribut|tedarikci|temsilci")
ETIKET = {2: "KENDİ YAPIYOR", 1: "BELİRSİZ", 0: "SATICI OLABİLİR"}


def _kelimeler(q: str, cikar=()) -> list[str]:
    """FTS terimleri: sayı yanındaki kelimeyle birlikte ("5 eksen"), uzun kelimede ek atılıp önek aranır."""
    ham = [k for k in V.katla(q).split() if k not in DUR and k not in cikar]
    out, i = [], 0
    while i < len(ham):
        k = ham[i]
        if k.isdigit() and i + 1 < len(ham):
            out.append(f"{k} {_kok(ham[i + 1])}")
            i += 2
            continue
        if len(k) >= 3:
            out.append(_kok(k))
        i += 1
    return list(dict.fromkeys(out))[:5]


def _kok(k: str) -> str:
    return k[:len(k) - 3] if len(k) >= 9 else k[:6] if len(k) >= 7 else k


def _ara(c, kel: list[str], n: int, site: str = "", veya: bool = False) -> list:
    # veya: match any term instead of all (bm25 still ranks pages with more/rarer terms first)
    sorgu = (" OR " if veya else " ").join(f'"{k}"*' for k in kel)
    ek, p = (" and s.site=?", [site]) if site else ("", [])
    return c.execute("select s.id, s.site, s.url, s.baslik, t.firmalar, substr(s.metin, 1, 20000) metin from "
                     "(select rowid, bm25(sayfa_fts, 3.0, 1.0) puan from sayfa_fts where sayfa_fts match ? order by puan limit ?) m "
                     f"join sayfa s on s.id=m.rowid join site t on t.site=s.site where 1=1{ek} order by m.puan",
                     [sorgu, 20000 if site else n, *p]).fetchall()


_DUZ = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _alinti(metin: str, kel: list[str]) -> str:
    """Aranan kelimelerin en çoğunu içeren pencere."""
    metin = " ".join((metin or "").split())
    duz = metin.replace("İ", "i").replace("I", "ı").lower().translate(_DUZ)
    yer = []
    if len(duz) == len(metin):
        for k in kel:
            yer += [(m.start(), k) for m in list(re.finditer(r"\b" + r"\W+".join(map(re.escape, k.split())), duz))[:60]]
    if not yer:
        return metin[:ALINTI]
    bas = max(yer, key=lambda y: (len({k for p, k in yer if y[0] <= p < y[0] + ALINTI - 60}), -y[0]))[0]
    bas = max(0, bas - 50)
    return ("…" if bas else "") + metin[bas:bas + ALINTI] + ("…" if bas + ALINTI < len(metin) else "")


def _baslikta(r, kel: list[str]) -> int:
    """How many searched terms appear in the page title/url (the page is about that thing)."""
    b = V.katla(f"{r['baslik']} {urllib.parse.unquote(r['url'])}").replace("-", " ").replace("/", " ")
    return sum(bool(re.search(r"\b" + re.escape(k), b)) for k in kel)


def _host(u: str) -> str:
    return (urllib.parse.urlsplit(u if "//" in (u or "") else "//" + (u or "")).hostname or "").removeprefix("www.")


def _izler(r, kel: list[str]) -> tuple[int, int]:
    """(yapar, satar): başlık ve adresteki iz 3, metinde aranan kelimenin çevresindeki iz 1 puan."""
    bas = V.katla(f"{r['baslik']} {urllib.parse.unquote(r['url'])}")
    y, s = 3 * bool(YAPAR.search(bas)), 3 * bool(SATAR.search(bas))
    metin = V.katla(r["metin"])
    parca = []
    for k in kel:
        parca += [metin[max(0, m.start() - 200):m.start() + 250] for m in list(re.finditer(r"\b" + re.escape(k), metin))[:6]]
    for d, i in ((YAPAR, 0), (SATAR, 1)):
        n = len({m.group(0) for p in parca for m in d.finditer(p)})
        y, s = (y + min(n, 4), s) if i == 0 else (y, s + min(n, 4))
    return y, s


_HOST = {"F": None, "h": {}}


def _sahip(r, F: dict, anahtar) -> dict | None:
    try:
        for x in json.loads(r["firmalar"] or "[]"):
            f = F.get(anahtar(x[1]))
            if f:
                return f
    except (ValueError, IndexError, TypeError):
        pass
    if _HOST["F"] is not F:
        _HOST.update(F=F, h={_host(f["web"]): f for f in F.values() if f["web"]})
    return _HOST["h"].get(_host(r["site"]))


def baglam(q: str, F: dict, anahtar, firma: dict | None = None, konu: bool = False, n: int = 6, anlam=None) -> str:
    """Modele verilecek satırlar; ilgili bir şey yoksa ''.
    anlam: verilirse (vektor.sayfa_ara) konu aramasında kelime eşleşmesinin ardına anlamca yakın sayfalar eklenir."""
    yol = V.site_db_yol()
    if not yol.is_file() or not (firma or konu or NIYET.search(V.katla(q))):
        return ""
    kel = _kelimeler(q, set(V.katla(firma["ad"]).split()) if firma else ())
    satir = []
    try:
        c = sqlite3.connect(f"{yol.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        c.row_factory = sqlite3.Row
    except sqlite3.Error:
        return ""
    try:
        if firma:
            h = _host(firma["web"])
            s = c.execute("select site from site where site in (?,?,?,?) and sayfa>0 order by sayfa desc limit 1",
                          [f"{p}{w}{h}" for p in ("https://", "http://") for w in ("www.", "")]).fetchone() if h else None
            if not s:
                return ""
            rs = (_ara(c, kel, 0, s[0])[:20] or _ara(c, kel, 0, s[0], veya=True)[:20]) if kel else []
            # within one firm's site, a page whose title/url names the asked thing ("iştirakler", "başkan") goes first
            rs = sorted(rs, key=lambda r: -_baslikta(r, kel))[:3]
            if not rs:                          # "ne iş yapar": tanıtım sayfası, yoksa ana sayfa
                rs = c.execute("select id, site, url, baslik, metin from sayfa where site=? order by "
                               "(url like '%hakk%' or url like '%about%' or url like '%kurumsal%') desc, derinlik, id limit 1", (s[0],)).fetchall()
            satir = [f"- {firma['ad']}: \"{_alinti(r['metin'], kel)}\" (sayfa: {r['url']})" for r in rs]
        elif kel or anlam:
            aday: dict = {}                     # firma -> {sıra, sayfalar, yapar, satar}
            satirlar = _ara(c, kel, 160) if kel else []
            if anlam:                           # kelimenin kaçırdığı eş anlamlı ifadeler (embedding)
                gorulen = {r["id"] for r in satirlar}
                idler = [i for i, _ in anlam(q, 40) if i not in gorulen][:25]
                if idler:
                    sira = {i: k for k, i in enumerate(idler)}
                    ek = c.execute("select s.id, s.site, s.url, s.baslik, t.firmalar, substr(s.metin, 1, 20000) metin from sayfa s "
                                   f"join site t on t.site=s.site where s.id in ({','.join('?' * len(idler))})", idler).fetchall()
                    satirlar += sorted(ek, key=lambda r: sira[r["id"]])
            for i, r in enumerate(satirlar):
                f = _sahip(r, F, anahtar)
                if not f:
                    continue
                a = aday.setdefault(f["anahtar"], {"f": f, "sira": i, "s": [], "y": 0, "t": 0})
                if len(a["s"]) < 5:
                    y, t = _izler(r, kel)
                    a["s"].append((y - t, -i, r))
                    a["y"] += y
                    a["t"] += t
            satici_soru = bool(SATICI_SORU.search(V.katla(q)))
            for a in aday.values():
                a["sinif"] = 2 if a["y"] >= 2 and a["y"] > 1.5 * a["t"] else 0 if a["t"] >= 2 and a["t"] > a["y"] else 1
            sirali = sorted(aday.values(), key=lambda a: (0 if satici_soru else -a["sinif"], a["sira"]))
            for a in sirali[:n]:
                f = a["f"]
                r = (max(a["s"], key=lambda x: (_baslikta(x[2], kel), x[1])) if satici_soru
                     else max(a["s"], key=lambda x: (_baslikta(x[2], kel), *x[:2])))[2]
                satir.append(f"- {f['ad']}: \"{_alinti(r['metin'], kel)}\" (sayfa: {r['url']}) [{ETIKET[a['sinif']]}]"
                             + (f"; tel: {f['telefon']}" if f["telefon"] else ""))
    except sqlite3.Error as e:
        print("site arşivi:", type(e).__name__, e)
        return ""
    finally:
        c.close()
    return ("Firmaların kendi sitelerinden alıntılar (arşiv). Köşeli parantez, firmanın bu işi kendi mi yaptığını sayfadaki izlere göre "
            "gösterir. Kim yapıyor, üretiyor ya da kimde var diye sorulduysa yalnız KENDİ YAPIYOR olanları say. SATICI OLABİLİR olanı "
            "yapan gibi yazma; anacaksan \"satışını yapan\" diye ayır. BELİRSİZ olanı alıntı açıkça destekliyorsa kullan ve \"sitesinde "
            "geçiyor\" de. Alıntı soruya cevap vermiyorsa o firmayı hiç yazma:\n" + "\n".join(satir)) if satir else ""
