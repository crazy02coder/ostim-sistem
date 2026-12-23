"""OSTİM Vakfı ekranları: marka koruma, dayanışma (zor durumdaki üyeler), iştirakler ve vakıf arşivine soru.

Veriler mevcut kaynaklardan okunur (firma dizini, site arşivi data/site.db, haberler, OSTİM İstihdam ilanları).
Panelde yapılan işaretler ve notlar ayrı dosyada tutulur: data/vakif.db (ana veritabanına dokunulmaz).
"""
import json
import re
from collections import Counter
import sqlite3
import time
import urllib.parse

from fastapi import APIRouter, Depends, Form, HTTPException, Request

M = None


def kur(ana):
    global M
    M = ana


def _giris(request: Request):
    return M.panel_auth(request)


router = APIRouter(prefix="/api/panel/vakif", dependencies=[Depends(_giris)])

# Foundation's subsidiaries as listed on ostimvakfi.com/tr/istirakler (public info)
ISTIRAKLER = [
    {"kod": "ostimtech", "firma": r"^ostim teknik univ", "ad": "OSTİM Teknik Üniversitesi", "web": "https://www.ostimteknik.edu.tr", "tel": "0312 386 10 92",
     "ara": r"ostim ?tech|ostim teknik|ostimteknik", "sohbet": r"ostim ?tech|ostim teknik univ|ostimteknik|\boteu\b", "is": "ostim teknik"},
    {"kod": "teknopark", "firma": r"^ostim teknopark", "ad": "OSTİM Teknopark", "web": "https://www.ostimteknopark.com.tr", "tel": "0312 386 37 07",
     "ara": r"teknopark", "is": "teknopark"},
    {"kod": "teknokent", "firma": r"teknokent", "ad": "ODTÜ-OSTİM Teknokent", "web": "https://www.odtuteknokent.com.tr", "tel": "0312 354 90 87",
     "ara": r"teknokent", "is": "teknokent"},
    {"kod": "yatirim", "firma": r"^ostim (endustriyel )?yatirim", "ad": "OSTİM Endüstriyel Yatırımlar (OSTİM Yatırım)", "web": "https://www.ostimyatirim.com.tr",
     "tel": "0312 385 34 09", "ara": r"ostim yat[ıi]r[ıi]m|endustriyel yatirim", "is": "ostim yatirim"},
    {"kod": "proje", "firma": r"proje (ve teknoloji )?gelisim", "ad": "OSTİM Proje ve Teknoloji Gelişim", "web": "https://www.ostimprojegelisim.com", "tel": "0312 386 01 22",
     "ara": r"proje gelisim|proje ve teknoloji gelisim", "is": "proje gelisim"},
    {"kod": "radyo", "firma": r"^ostim radyo|inovatif medya", "ad": "OSTİM Radyo (İnovatif Medya)", "web": "http://www.ostimradyo.com", "tel": "0312 386 01 22",
     "ara": r"ostim radyo|inovatif medya", "sohbet": r"ostim radyo|inovatif medya", "is": "inovatif medya"},
]
# Names/domains that belong to the OSTİM institutions themselves (not brand misuse)
KURUM = re.compile(r"ostim vakf|^ostim (osb|organize)|ostim kooperatif|ostim teknik univ|ostimtech|ostim teknopark|teknokent|"
                   r"ostim (endustriyel )?yatirim|proje (ve teknoloji )?gelisim|ostim radyo|inovatif medya|ostim savunma|"
                   r"ostim dis ticaret|ostim gazete|ostim enerjik|ostim istihdam|ostim medikal|ostim is makina")
KURUM_ALAN = {"ostim.org.tr", "ostimvakfi.com", "ostimvakfi.org", "ostimteknik.edu.tr", "ostimteknopark.com.tr", "ostimyatirim.com.tr",
              "ostimprojegelisim.com", "ostimradyo.com", "ostimsavunma.org", "ostimkooperatifi.com", "ostimgazetesi.com",
              "ostimenerjik.com", "ostimdisticaret.org", "ostimistihdam.com"}
VAKIF_SITE = ("https://www.ostimvakfi.com", "https://ostimvakfi.com", "http://www.ostimvakfi.com")
# Latin-5 text decoded as Latin-1 in one of the archived books ("Baþkaný" -> "Başkanı")
_BOZUK = str.maketrans({"þ": "ş", "ý": "ı", "ð": "ğ", "Þ": "Ş", "Ý": "İ", "Ð": "Ğ"})


def _db():
    yol = M.VERI / "vakif.db"
    yol.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(yol, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("create table if not exists isaret(anahtar text primary key, ekran text, durum text, notu text, kim text, zaman real)")
    return c


def _isaretler(ekran: str) -> dict:
    with _db() as c:
        return {r["anahtar"]: dict(r) for r in c.execute("select * from isaret where ekran=?", (ekran,))}


def _site_db():
    yol = M._arsiv.V.site_db_yol()
    if not yol.is_file():
        return None
    c = sqlite3.connect(f"{yol.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    c.row_factory = sqlite3.Row
    return c


def _katla(s: str) -> str:
    return M._arsiv.V.katla(s or "")


@router.post("/isaret")
def isaret(request: Request, anahtar: str = Form(...), ekran: str = Form(...), durum: str = Form(""), notu: str = Form("")):
    """Save a mark/note for a row on one of the foundation screens (empty durum and note removes it)."""
    if ekran not in ("marka", "dayanisma") or not anahtar.strip():
        raise HTTPException(400, "Geçersiz işaret.")
    if durum not in ("", "izinli", "incelenecek", "takip"):
        raise HTTPException(400, "Geçersiz durum.")
    u = M.panel_auth(request)
    with _db() as c:
        if not durum and not notu.strip():
            c.execute("delete from isaret where anahtar=?", (anahtar,))
        else:
            c.execute("insert or replace into isaret values (?,?,?,?,?,?)",
                      (anahtar, ekran, durum, notu.strip()[:1000], u.get("ad", ""), time.time()))
    return {"ok": True}


# ---------------- 1. marka koruma ----------------
@router.get("/marka")
def marka():
    """Firms whose name contains OSTİM, and archived sites whose domain contains 'ostim', excluding OSTİM's own institutions."""
    F = M._index()
    isr = _isaretler("marka")
    satir = []
    for f in F.values():
        ad = _katla(f["ad"])
        if "ostim" not in ad:
            continue
        kurum = bool(KURUM.search(ad))
        satir.append({"anahtar": "firma:" + f["anahtar"], "tur": "firma", "ad": f["ad"], "firma": f["anahtar"], "web": f["web"],
                      "neden": "Firma adında OSTİM geçiyor", "kurum": kurum})
    c = _site_db()
    if c:
        try:
            for r in c.execute("select site, firmalar, sayfa from site where site like '%ostim%' and sayfa>0"):
                host = (urllib.parse.urlsplit(r["site"]).hostname or "").removeprefix("www.")
                if "ostim" not in host:
                    continue
                try:
                    sahip = json.loads(r["firmalar"] or "[]")
                except ValueError:
                    sahip = []
                ad = sahip[0][1] if sahip else host
                fa = M._kume.anahtar(ad) if sahip else ""
                satir.append({"anahtar": "site:" + host, "tur": "site", "ad": ad, "firma": fa if fa in F else "", "web": r["site"],
                              "neden": f"Alan adında OSTİM geçiyor ({host})", "kurum": host in KURUM_ALAN or bool(KURUM.search(_katla(ad))),
                              "sayfa": r["sayfa"]})
        finally:
            c.close()
    for s in satir:
        m = isr.get(s["anahtar"]) or {}
        s.update(durum=m.get("durum", ""), notu=m.get("notu", ""), kim=m.get("kim", ""), zaman=m.get("zaman"))
    satir.sort(key=lambda s: (s["kurum"], s["durum"] == "izinli", M._tr_sira(s["ad"])))
    return {"satirlar": satir, "say": {"toplam": len(satir), "kurum": sum(s["kurum"] for s in satir),
                                       "incelenecek": sum(s["durum"] == "incelenecek" for s in satir),
                                       "izinli": sum(s["durum"] == "izinli" for s in satir)}}


# ---------------- 2. dayanışma ----------------
@router.get("/dayanisma")
def dayanisma():
    """Early-warning list: insolvency notices, closed websites, no open job ads left."""
    F = M._index()
    isr = _isaretler("dayanisma")
    ist = M._ist_index()
    satir = {}

    def ekle(f, isaret, agirlik, ayrinti=""):
        s = satir.setdefault(f["anahtar"], {"anahtar": f["anahtar"], "ad": f["ad"], "kumeler": f["kumeler"], "telefon": f["telefon"],
                                            "isaretler": [], "puan": 0})
        s["isaretler"].append({"tur": isaret, "ayrinti": ayrinti})
        s["puan"] += agirlik

    for f in F.values():
        if f["risk"]:
            r = f["risk"][0]
            ekle(f, "risk", 3, f"{r.get('tur') or r.get('kategori') or 'İlan'} · {r.get('tarih') or ''}")
        if f["web_durum"] in M.SITE_KAPALI and f["web"]:
            ekle(f, "site", 1, f"{f['web']} ({f['web_durum']})")
        k = M._ist_anahtar(f["ad"])
        l = ist.get(k) if k else None
        if l and not any(x.get("aktif") for x in l):
            son = max((x.get("yayin") or "" for x in l), default="")
            ekle(f, "ilan", 1, f"{len(l)} eski ilan, son {son[:10]}" if son else f"{len(l)} eski ilan")
    l = list(satir.values())
    for s in l:
        m = isr.get(s["anahtar"]) or {}
        s.update(takip=m.get("durum") == "takip", notu=m.get("notu", ""), kim=m.get("kim", ""), zaman=m.get("zaman"))
        s["kume"] = bool(s["kumeler"])
    l.sort(key=lambda s: (not s["takip"], -s["puan"], not s["kume"], M._tr_sira(s["ad"])))
    say = {t: sum(any(i["tur"] == t for i in s["isaretler"]) for s in l) for t in ("risk", "site", "ilan")}
    say["takip"] = sum(s["takip"] for s in l)
    return {"satirlar": l, "say": say}


# ---------------- 4. iştirakler ----------------
@router.get("/istirakler")
def istirakler():
    F = M._index()
    ist = M._ist_index()
    with M._ilan_db() as c:
        haber = [dict(r) for r in c.execute("select url, kaynak, baslik, tarih, gorsel from haberler order by tarih desc limit 2000")] \
            if "haberler" in M._tablolar(c) else []
    sc = _site_db()
    out = []
    try:
        for i in ISTIRAKLER:
            d = re.compile(i["ara"])
            host = urllib.parse.urlsplit(i["web"]).hostname.removeprefix("www.")
            kart = {k: i[k] for k in ("kod", "ad", "web", "tel")}
            kart["haberler"] = [h for h in haber if d.search(_katla(h["baslik"]))][:6]
            ilan = [x for k, l in ist.items() if i["is"] in k for x in l]
            kart["ilan"] = {"aktif": sum(1 for x in ilan if x.get("aktif")), "toplam": len(ilan),
                            "son": [{"baslik": x.get("baslik"), "url": x.get("url"), "yayin": x.get("yayin")}
                                    for x in sorted(ilan, key=lambda x: x.get("yayin") or "", reverse=True) if x.get("aktif")][:4]}
            fd = re.compile(i["firma"])     # stricter than the news pattern: must be the subsidiary's own record
            fa = next((f["anahtar"] for f in F.values() if fd.search(_katla(f["ad"]))), "")
            kart["firma"] = fa
            kart["logo"] = F.get(fa, {}).get("logo", "")
            kart["arsiv"] = None
            if sc:
                s = sc.execute("select site, sayfa, bitis from site where site in (?,?,?,?) order by sayfa desc limit 1",
                               [f"{p}{w}{host}" for p in ("https://", "http://") for w in ("www.", "")]).fetchone()
                if s:
                    son = sc.execute("select id, url, baslik from sayfa where site=? and tur='html' and (url like '%haber%' or "
                                     "url like '%duyuru%' or url like '%etkinlik%' or url like '%blog%' or url like '%news%' or "
                                     "url like '%event%' or url like '%basin%')", (s["site"],)).fetchall()
                    kart["arsiv"] = {"sayfa": s["sayfa"], "tarandi": s["bitis"], "son": _son_duyurular(son)}
            out.append(kart)
    finally:
        if sc:
            sc.close()
    return {"istirakler": out}


# ---------------- 7. vakıf arşivine soru ----------------
def _baslik(r) -> str:
    b, m = r["baslik"] or "", (r["metin"] or "")[:200].lower()
    if b.endswith(".pdf"):
        n = re.search(r"yayinlari\s*-\s*(\d)|yayınları\s*-\s*(\d)", _katla(m))
        if "hayat akarken" in m:
            return f"Hayata Dair {next(x for x in n.groups() if x)} (kitap)" if n else "Hayata Dair (kitap)"
        if "vakıf senedi" in m or "vakif senedi" in _katla(m):
            return "Vakıf Senedi (PDF)"
        return "Vakıf belgesi (PDF): " + " ".join((r["metin"] or "")[:60].split())
    return b.replace(" - OSTİM Vakfı", "")


_AKSAN = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _duz(metin: str) -> str:
    """Accent-free lower case with the length kept, so positions match the original text (_katla drops punctuation)."""
    return "".join(ch if len(ch) == 1 else ch[0] for ch in ("i" if h in "İI" else h.lower() for h in metin)).translate(_AKSAN)


def _pencereler(metinler: list[str], kel: list[str], boy: int = 900, en_cok: int = 10) -> list[tuple[int, str]]:
    """Best passages over all found documents: [(document no, passage)]. Rare search terms weigh more than common ones."""
    metinler = [" ".join((m or "").translate(_BOZUK).split()) for m in metinler]
    yer = []            # (document, position, term)
    for n, m in enumerate(metinler):
        d = _duz(m)
        for k in kel:
            yer += [(n, x.start(), k) for x in re.finditer(r"\b" + r"\W+".join(map(re.escape, k.split())), d)]
    say = Counter(k for _, _, k in yer)
    aday = []
    for n in range(len(metinler)):
        ls = sorted((p, k) for d, p, k in yer if d == n)
        son = 0
        for i, (p, _) in enumerate(ls):
            son = max(son, i)
            while son + 1 < len(ls) and ls[son + 1][0] < p + boy - 200:
                son += 1
            grup = Counter(k for _, k in ls[i:son + 1])
            aday.append((sum((1 + 0.2 * min(a - 1, 4)) / say[k] ** 0.5 for k, a in grup.items()), n, p))
    aday.sort(key=lambda a: (-a[0], a[1], a[2]))
    sec = []
    for _, n, p in aday:
        if all(n != b or abs(p - y) >= boy - 150 for b, y in sec):
            sec.append((n, p))
            if len(sec) >= en_cok:
                break
    out = []
    for n, p in sec:
        bas = max(0, p - 150)
        out.append((n, ("…" if bas else "") + metinler[n][bas:bas + boy] + "…"))
    return out or [(n, m[:boy]) for n, m in enumerate(metinler)]


@router.post("/sor")
def sor(soru: str = Form(...)):
    q = soru.strip()[:500]
    if len(q) < 3:
        raise HTTPException(400, "Soru çok kısa.")
    c = _site_db()
    if not c:
        raise HTTPException(503, "Site arşivi bulunamadı.")
    try:
        s = c.execute("select site from site where site in (?,?,?) order by sayfa desc limit 1", VAKIF_SITE).fetchone()
        if not s:
            raise HTTPException(503, "Vakıf sitesi arşivde yok.")
        kel = M._arsiv._kelimeler(q, {"ostim", "vakfi", "vakif", "vakfin", "vakfinin", "kitap", "kitabi", "kitabinda",
                                     "kitaplari", "kitaplarinda", "yaziyor", "yazar", "geciyor", "anlatiyor", "diyor"})
        rs = (M._arsiv._ara(c, kel, 0, s[0]) + M._arsiv._ara(c, kel, 0, s[0], veya=True)) if kel else []
        rs = list({r["id"]: r for r in rs}.values())[:10]
        if not rs:      # nothing matched: give the model the about/history pages
            rs = c.execute("select id, site, url, baslik, metin from sayfa where site=? and (url like '%hakkimizda%' or "
                           "url like '%tarihce%' or url like '%amac%') limit 4", (s[0],)).fetchall()
        # the shared search returns only the first 20,000 letters; books are far longer
        tam = [c.execute("select metin from sayfa where id=?", (r["id"],)).fetchone()[0] for r in rs]
        kaynak, parca, no = [], [], {}
        for n, p in _pencereler(tam, kel):
            if n not in no:
                kaynak.append({"baslik": _baslik(rs[n]), "url": rs[n]["url"]})
                no[n] = len(kaynak)
            parca.append(f"[{no[n]}] {kaynak[no[n] - 1]['baslik']}: {p}")
    finally:
        c.close()
    baglam = "\n\n".join(parca)[:10000]
    sistem = ("Sen OSTİM Vakfı çalışanlarına yardım eden bir arşiv asistanısın. Yalnız verilen alıntılara dayanarak kısa ve açık "
              "Türkçe cevap ver. Alıntılar kitaplardan kesilmiş parçalar olabilir; konuya değinen ne varsa derle. Her bilginin sonuna köşeli parantezle kaynak numarasını yaz, örnek [2]. Alıntılarda cevap yoksa "
              "ama soru belli bir kitabı soruyorsa ve bilgi başka belgedeyse bunu söyleyip o bilgiyi ver. Hiçbirinde yoksa yalnız 'Vakıf arşivinde bu bilgi yok.' de; tahmin etme.")
    cevap = M.ask_any(f"Soru: {q}\n\nArşivden alıntılar:\n{baglam}", sistem) if baglam else ""
    if not cevap:
        raise HTTPException(503, "Yapay zekâ şu an cevap vermedi, biraz sonra tekrar deneyin.")
    return {"cevap": cevap.strip(), "kaynaklar": kaynak}


_LISTE_YOL = re.compile(r"^(blog|haber\w*|duyuru\w*|etkinlik\w*|news|events?|basin\w*|category|kategori|tag|etiket|page|sayfa|arsiv)$")


def _baslik_temiz(b: str) -> str:
    """Drop the site name that CMSs append to page titles ("X - Ostim Radyo", "X Ostim ... A.Ş.")."""
    b = re.sub(r"\s+", " ", b or "").strip()
    parca = re.split(r"\s+[|–-]\s+", b)
    if len(parca) > 1 and len(" ".join(parca[:-1])) >= 12:
        b = " - ".join(parca[:-1])
    b = re.sub(r"\s+ostim\b[^.]*\ba\.?\s?ş\.?$", "", b, flags=re.I).strip()
    if b.isupper():                                  # "HAFTANIN ETKİNLİKLERİ" -> sentence case
        b = b[:1] + b[1:].replace("I", "ı").replace("İ", "i").lower()
    return b


def _son_duyurular(rows, n: int = 4) -> list[dict]:
    """Article pages only (not list/category/editor pages), newest first by CMS id in the URL, then year."""
    out, gor = [], set()
    for r in rows:
        yol = [x for x in urllib.parse.urlsplit(r["url"]).path.split("/") if x]
        if not yol or _LISTE_YOL.match(yol[-1].lower()) or yol[-1].count("-") < 2 or re.search(r"ekle|duzenle|giris|login", yol[-1]):
            continue
        baslik = _baslik_temiz(r["baslik"])
        k = _katla(baslik)
        if not baslik or k in gor:
            continue
        gor.add(k)
        yil = max((int(y) for y in re.findall(r"\b(20[0-3]\d)\b", f"{r['url']} {baslik}")), default=0)
        sira = int(m.group(1)) if (m := re.search(r"(\d{2,})/?$", r["url"])) else 0
        out.append(((sira, yil, r["id"]), {"baslik": baslik, "url": r["url"], "yil": yil or None}))
    return [x for _, x in sorted(out, key=lambda t: t[0], reverse=True)[:n]]


def istirak_sohbet(q: str) -> dict | None:
    """Subsidiary named in a chat question, as a firm-like record so the archive searches its own site.
    Only subsidiaries without their own firm record need this (OSTİMTECH, Radyo)."""
    k = _katla(q)
    for i in ISTIRAKLER:
        if i.get("sohbet") and re.search(i["sohbet"], k):
            return {"ad": i["ad"], "web": i["web"], "tel": i["tel"], "firma": i["firma"]}
    return None
