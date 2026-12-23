"""Portal and panel languages.

Interface texts: every visible text is collected from our own source files (web/*.js, *.html and the messages in api/sp_*.py),
translated once by the language model and stored in dil_sozluk. A text with values in it is stored as a template
("Son gün {0}"), so names, amounts and messages never leave the server; the browser matches and fills the values itself.
Messages and request texts written by people are translated only by the local translation service and cached by hash.
E-mails use the same dictionary for the recipient's language. Texts missing from the dictionary stay Turkish.
"""
import ast
import hashlib
import html as _html
import json
import re
import threading
import time
import traceback
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response

import sp_ai as A
import sp_bildirim as B
import sp_is as I
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
WEB = Path(__file__).resolve().parent.parent / "web"
API = Path(__file__).resolve().parent
DILLER = {"en": ("English", "English"), "de": ("Deutsch", "German"), "ar": ("العربية", "Arabic")}
PORTAL = ("portal.html", "portal.js", "portal-uretim.js", "portal-kapasite.js", "sp-ortak.js", "sp-3b.js", "sp-dfm.js", "sp-kalite.js", "sp-dil.js")
PANEL = ("panel.html", "panel.js", "panel-siparis.js", "panel-uretim.js", "panel-kapasite.js", "panel-ek.js", "panel-basvuru.js",
         "panel-harita.js", "panel-vakif.js", "panel-cv.js", "panel-asistan.js")
SUNUCU = ("siparis.py", "sp_yetki.py", "sp_is.py", "sp_bildirim.py", "sp_sevkiyat.py", "sp_uretim.py", "sp_uretim_uc.py",
          "sp_uretim_haber.py", "sp_ek.py", "sp_kapasite.py", "sp_kalite.py", "sp_basvuru.py", "sp_sira.py", "sp_kargo.py", "sp_fiyat.py")
YER = "\ue000"              # a value inside a text
SINIR = "\ue001"            # markup inside a text: splits it
GRUP = 40
EN_UZUN = 420               # longer texts are legal or help texts; a person translates them
OZNITELIK = re.compile(r'\b(?:placeholder|aria-label|title|alt|data-bekle|aria-description)\s*=\s*"([^"]*)"')
_onbellek: dict = {}
_is_kilit = threading.Lock()


# ---------------- collecting the texts ----------------
def _js_metinler(k: str) -> list[str]:
    """String and template values of a JS file. Template expressions become YER, or SINIR when they produce markup."""
    out, n = [], len(k)

    def dizi(i: int, tirnak: str) -> tuple[str, int]:
        s, i = [], i + 1
        while i < n and k[i] != tirnak:
            if k[i] == "\\" and i + 1 < n:
                h = k[i + 1]
                if h == "u" and re.match(r"[0-9a-fA-F]{4}", k[i + 2:i + 6]):
                    s.append(chr(int(k[i + 2:i + 6], 16)))
                    i += 6
                    continue
                s.append({"n": "\n", "t": " "}.get(h, h))
                i += 2
                continue
            if tirnak == "`" and k.startswith("${", i):
                bas = i + 2
                i = kod(bas, True)
                ifade = k[bas:i - 1]
                s.append(SINIR if "<" in ifade or re.match(r"\s*(?:S\.|SPO\.)?(?:ik|cip|etiket\w*Html|\w*(?:Html|HTML|Ciz|Kart|Form))\(", ifade) else YER)
                continue
            s.append(k[i])
            i += 1
        return "".join(s), i + 1

    def kod(i: int, ic: bool) -> int:
        derin, onceki = 0, ""
        while i < n:
            ch = k[i]
            if ch in "'\"`":
                v, i = dizi(i, ch)
                out.append(v)
                onceki = "x"
                continue
            if ch == "/" and k.startswith("//", i):
                i = (k.find("\n", i) + 1) or n
                continue
            if ch == "/" and k.startswith("/*", i):
                i = (k.find("*/", i) + 2) if k.find("*/", i) > 0 else n
                continue
            if ch == "/" and (not onceki or onceki in "(,=:[!&|?{};+-*%<>~^\n" or re.search(r"\b(?:return|typeof|case)\s*$", k[max(0, i - 12):i])):
                i, sinif = i + 1, False
                while i < n and k[i] != "\n":
                    if k[i] == "\\":
                        i += 2
                        continue
                    if k[i] == "[":
                        sinif = True
                    elif k[i] == "]":
                        sinif = False
                    elif k[i] == "/" and not sinif:
                        break
                    i += 1
                i, onceki = i + 1, "x"
                continue
            if ic and ch == "{":
                derin += 1
            elif ic and ch == "}":
                if derin == 0:
                    return i + 1
                derin -= 1
            if not ch.isspace():
                onceki = ch
            i += 1
        return i

    kod(0, False)
    return out


def _py_metinler(k: str) -> list[str]:
    out = []
    a = ast.parse(k)
    belge = {id(x.body[0].value) for x in ast.walk(a) if isinstance(x, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
             and x.body and isinstance(x.body[0], ast.Expr)}
    parca = {id(v) for x in ast.walk(a) if isinstance(x, ast.JoinedStr) for v in x.values}
    for x in ast.walk(a):
        if isinstance(x, ast.JoinedStr):
            out.append("".join(v.value if isinstance(v, ast.Constant) else YER for v in x.values))
        elif isinstance(x, ast.Constant) and isinstance(x.value, str) and id(x) not in belge and id(x) not in parca:
            out.append(x.value)
    return out


_KOD = re.compile(r"[{}<>=\\_#@$|]|\b(?:select|insert|update|delete|create|values|null|px|rem|var|url|rgba?)\b|https?:|^[/.\-]|;|::|\w\.\w+\(|:\w+\]")
_TR = re.compile(r"[çğışöüÇĞİŞÖÜ]")


def _gorunur(t: str, html_ici: bool) -> bool:
    harf = re.sub(r"[\W\d_\ue000]", "", t)
    if len(harf) < 2 or len(t) > EN_UZUN or _KOD.search(t):
        return False
    if html_ici or _TR.search(t):
        return True
    return bool(re.match(r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+", t)) or len(re.findall(r"[a-zçğıöşü]{2,}", t)) >= 3 and " " in t and not re.search(r"[-/]", t)


def duz(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def _parcala(v: str) -> set:
    out = set()
    etiketli = bool(re.search(r"</?[a-z]", v))
    if etiketli:
        for m in OZNITELIK.finditer(v):
            for p in _html.unescape(m[1]).split(SINIR):
                if _gorunur(duz(p), True):
                    out.add(duz(p))
        v = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", SINIR, v)
        v = re.sub(r"<[^<>]*>", SINIR, v)
        v = re.sub(r"^[^<>]*>|<[^<>]*$", SINIR, v)
    for p in re.split(SINIR, _html.unescape(v)):
        p = duz(p)
        if _gorunur(p, etiketli):
            out.add(p)
            if YER in p:                       # the value may be an element of its own: keep the pieces too
                out |= {q for q in (duz(x) for x in p.split(YER)) if len(q) > 3 and _gorunur(q, etiketli) and (" " in q or _TR.search(q))}
    return out


def _numarala(t: str) -> str:
    i = -1

    def n(_):
        nonlocal i
        i += 1
        return "{%d}" % i
    return re.sub(YER, n, t)


def metinler() -> dict[str, set]:
    """{'portal': texts, 'panel': texts}; server messages belong to both."""
    imza = tuple((f, (WEB / f).stat().st_mtime) for f in PORTAL + PANEL if (WEB / f).exists())
    if _onbellek.get("imza") == imza:
        return _onbellek["metin"]
    out = {"portal": set(), "panel": set()}
    for kume, dosyalar in (("portal", PORTAL), ("panel", PANEL)):
        for f in dosyalar:
            try:
                k = (WEB / f).read_text(encoding="utf-8")
                for v in ([k] if f.endswith(".html") else _js_metinler(k)):
                    out[kume] |= _parcala(v)
            except Exception:
                traceback.print_exc()
    for f in SUNUCU:
        try:
            for v in _py_metinler((API / f).read_text(encoding="utf-8")):
                if _TR.search(v) or re.match(r"[A-Z][a-z]+", v):
                    out["portal"] |= _parcala(v)
        except Exception:
            traceback.print_exc()
    out = {k: {_numarala(t) for t in v if not t.startswith("[") and "JSON" not in t} for k, v in out.items()}
    out["panel"] = (out["panel"] | out["portal"])
    _onbellek.update(imza=imza, metin=out)
    return out


# ---------------- translating once ----------------
KURAL = ("You translate the interface of OSTİM's industrial order portal (Ankara, Turkey) from Turkish to {dil}. "
         "Return JSON {{\"c\": [...]}} with exactly one translation per numbered line, in the same order. Short, plain, natural interface "
         "wording; buttons stay as short as buttons. Keep {{0}}, {{1}} placeholders exactly as they are, each once. Keep OSTİM, KVKK, "
         "IBAN, file types, units and numbers. Terms: talep = request, teklif = quote, sevkiyat = shipment, küme = cluster, kalem = item, "
         "konsorsiyum = consortium, teminat = guarantee, üretici/firma = manufacturer/company.")
SEMA = {"type": "object", "required": ["c"], "properties": {"c": {"type": "array", "items": {"type": "string"}}}}


def _gecerli(k: str, c) -> bool:
    return isinstance(c, str) and 0 < len(c.strip()) < len(k) * 4 + 40 and \
        sorted(re.findall(r"\{\d\d?\}", k)) == sorted(re.findall(r"\{\d\d?\}", c)) and "<" not in c


def eksikler(dil: str) -> list[str]:
    m = metinler()
    with V.baglan() as c:
        var = {r[0] for r in c.execute("select kaynak from dil_sozluk where dil=?", (dil,))}
    portal = sorted(m["portal"] - var, key=len)
    return portal + sorted(m["panel"] - m["portal"] - var, key=len)


def _kaydet(dil: str, cift: list[tuple[str, str]], elle: int = 0):
    with I.yaz() as c:
        c.executemany("insert into dil_sozluk(dil, kaynak, ceviri, elle, zaman) values (?,?,?,?,?) on conflict(dil, kaynak) do update "
                      "set ceviri=excluded.ceviri, elle=excluded.elle, zaman=excluded.zaman where dil_sozluk.elle<1 or excluded.elle=1",
                      [(dil, k, duz(v), elle, V.simdi()) for k, v in cift])
    _onbellek.pop(f"s:{dil}", None)


def calis(log=print, dur=None) -> str:
    """Job: translate the texts that are not in the dictionary yet. Resumes where it stopped."""
    if not _is_kilit.acquire(blocking=False):
        return "zaten çalışıyor"
    try:
        toplam, bos = 0, 0
        sira = {d: eksikler(d) for d in DILLER}
        log(", ".join(f"{DILLER[d][0]}: {len(l)} eksik" for d, l in sira.items()))
        while any(sira.values()) and bos < 6:
            for dil, ls in sira.items():
                if dur and dur():
                    return f"durduruldu, {toplam} metin çevrildi"
                if not ls:
                    continue
                grup, sira[dil] = ls[:GRUP], ls[GRUP:]
                d, model = A.json_any([{"role": "system", "content": KURAL.format(dil=DILLER[dil][1])},
                                       {"role": "user", "content": "\n".join(f"{i}. {t}" for i, t in enumerate(grup, 1))}], SEMA, max_token=6000)
                c = (d or {}).get("c")
                if not isinstance(c, list) or len(c) != len(grup):
                    bos += 1
                    sira[dil] += grup if bos < 6 else []
                    time.sleep(5)
                    continue
                cift = [(k, re.sub(r"^\d+\.\s+", "", v)) for k, v in zip(grup, c) if _gecerli(k, v)]
                bos = 0 if cift else bos + 1
                _kaydet(dil, cift)
                toplam += len(cift)
                log(f"{DILLER[dil][0]}: +{len(cift)}, kalan {len(sira[dil])} ({model})")
        kalan = sum(len(eksikler(d)) for d in DILLER)
        return f"{toplam} metin çevrildi, {kalan} eksik" + (" (model yetişmedi, sonraki turda sürer)" if bos >= 6 else "")
    finally:
        _is_kilit.release()


# ---------------- dictionary use ----------------
def _sozluk(dil: str) -> dict:
    s = _onbellek.get(f"s:{dil}")
    if s and time.time() - s["z"] < 600:
        return s
    with V.baglan() as c:
        d = {r[0]: r[1] for r in c.execute("select kaynak, ceviri from dil_sozluk where dil=?", (dil,))}
    kalip = []
    for k, v in d.items():
        if "{0}" in k:
            p = re.split(r"\{\d\d?\}", k)
            kalip.append((sum(len(x) for x in p), re.compile("^" + "(.+?)".join(re.escape(x) for x in p) + "$", re.S), v))
    kalip.sort(key=lambda x: -x[0])
    s = _onbellek[f"s:{dil}"] = {"z": time.time(), "d": d, "k": kalip, "json": {}}
    return s


def metin_cevir(t: str, dil: str, derin: int = 0) -> str | None:
    """Dictionary translation of one text; None when it is not an interface text."""
    s, k = _sozluk(dil), duz(t)
    if k in s["d"]:
        return s["d"][k]
    if derin > 1 or len(k) > 600:
        return None
    for _, desen, v in s["k"]:
        if m := desen.match(k):
            g = [metin_cevir(x, dil, derin + 1) or x for x in m.groups()]
            return re.sub(r"\{(\d\d?)\}", lambda y: g[int(y[1])] if int(y[1]) < len(g) else "", v)
    return None


def _yerel(t: str, hedef: str) -> str | None:
    """Text written by a person: local translation service only, cached by hash."""
    import cokdil
    kaynak = cokdil.tespit(t)
    if kaynak == hedef:
        return None
    oz = hashlib.sha256(f"{hedef}\n{t}".encode()).hexdigest()
    with V.baglan() as c:
        c.execute("create table if not exists icerik_ceviri(ozet text primary key, ceviri text not null, zaman real not null)")
        r = c.execute("select ceviri from icerik_ceviri where ozet=?", (oz,)).fetchone()
    if r:
        return r[0]
    try:
        adlar = V.M._ad_adaylari()
    except Exception:
        adlar = ()
    satir = [x if not x.strip() else cokdil.cevir_koruyarak(x, kaynak, hedef, adlar) for x in t[:6000].split("\n")]
    if any(x is None for x in satir):
        return None
    v = "\n".join(satir)
    with I.yaz() as c:
        c.execute("insert or replace into icerik_ceviri values (?,?,?)", (oz, v, V.simdi()))
        c.execute("delete from icerik_ceviri where zaman<?", (V.simdi() - 180 * 86400,))
    return v


def dili(alici: str) -> str:
    try:
        with V.baglan() as c:
            r = c.execute("select dil from alici_dil where alici=?", ((alici or "").strip().lower(),)).fetchone()
        return r[0] if r and r[0] in DILLER else "tr"
    except Exception:
        return "tr"


def eposta_cevir(alici: str, konu: str, metin: str, govde: str) -> tuple[str, str, str]:
    """Called for every queued e-mail; unchanged for Turkish readers or when anything goes wrong."""
    dil = dili(alici)
    if dil == "tr":
        return konu, metin, govde
    try:
        def c(t: str) -> str:
            if not re.search(r"[^\W\d_]{2}", t) or t.strip().startswith(("http", "-- ")):
                return t
            v = metin_cevir(t, dil) or (_yerel(duz(t), dil) if len(t.split()) >= 4 else None)
            return t if not v else re.match(r"\s*", t)[0] + v + re.search(r"\s*$", t)[0]

        def konu_c(t: str) -> str:
            v = metin_cevir(t, dil)
            if v:
                return v
            bas, ay, son = t.partition(": ")
            return (metin_cevir(bas, dil) or bas) + ay + son

        def satir(t: str) -> str:
            m = re.match(r"^([^:]{2,60}): (.+)$", t)
            if m and (v := metin_cevir(m[1], dil)):
                return f"{v}: {metin_cevir(m[2], dil) or m[2]}"
            return c(t)
        yeni = re.sub(r">([^<>]+)<", lambda m: ">" + _html.escape(c(_html.unescape(m[1])), quote=False) + "<", govde)
        yeni = re.sub(r'<html\b([^>]*?)\blang="tr"', rf'<html\1lang="{dil}"' + (' dir="rtl"' if dil == "ar" else ""), yeni)
        return konu_c(konu), "\n".join(satir(x) for x in metin.split("\n")), yeni
    except Exception:
        traceback.print_exc()
        return konu, metin, govde


B.EPOSTA_CEVIR = eposta_cevir


# ---------------- endpoints ----------------
@router.get("/api/dil/{dil}/{sayfa}")
def sozluk(dil: str, sayfa: str, request: Request):
    """Public: only our own interface texts."""
    if dil not in DILLER or sayfa not in ("portal", "panel"):
        raise HTTPException(404, "Dil bulunamadı.")
    s = _sozluk(dil)
    if sayfa not in s["json"]:
        m = metinler()[sayfa]
        g = json.dumps({k: v for k, v in s["d"].items() if k in m}, ensure_ascii=False, separators=(",", ":"))
        s["json"][sayfa] = (g.encode(), '"' + hashlib.sha1(g.encode()).hexdigest()[:20] + '"')
    g, etag = s["json"][sayfa]
    bas = {"ETag": etag, "Cache-Control": "public, max-age=300"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=bas)
    return Response(g, media_type="application/json", headers=bas)


def _okuyan(request: Request) -> dict:
    k = Y.kim(request)
    if k:
        return {"alici": k["alici"], "eposta": k["eposta"]}
    u = Y.panel(request)
    return {"alici": f"panel:{u['ad']}", "eposta": ""}


@router.post("/api/dil/sec", dependencies=[Depends(Y.origin_denetle)])
def dil_sec(request: Request, dil: str = Form("tr"), o: dict = Depends(_okuyan)):
    """Remembers the reader's language for e-mails."""
    if dil != "tr" and dil not in DILLER:
        raise HTTPException(400, "Bu dil yok.")
    with I.yaz() as c:
        for a in {o["alici"].lower(), (o["eposta"] or "").lower()} - {""}:
            c.execute("insert or replace into alici_dil values (?,?,?)", (a, dil, V.simdi()))
    return {"dil": dil}


Y.HIZ.setdefault("ceviri", (60, 60))
Y._iz.setdefault("ceviri", {})


@router.post("/api/dil/icerik", dependencies=[Depends(Y.origin_denetle)])
def icerik(metin: str = Form(""), dil: str = Form("tr"), o: dict = Depends(_okuyan)):
    """One message or request text for a signed-in reader, translated on this server only."""
    if dil != "tr" and dil not in DILLER:
        raise HTTPException(400, "Bu dil yok.")
    t = metin.strip()
    if not 1 < len(t) <= 6000:
        return {"ceviri": None}
    Y.hiz_harca("ceviri", o["alici"], "Çok hızlı çeviri istendi. Biraz bekle.")
    return {"ceviri": _yerel(t, dil)}
