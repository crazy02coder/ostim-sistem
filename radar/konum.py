"""Firma adresini haritada göstermek için konum: OpenStreetMap Nominatim.

Nominatim kullanım kuralları: saniyede en fazla 1 istek, kendini tanıtan User-Agent, sonuç saklanır,
toplu adres çözme yok. Bu yüzden yalnızca panelde firma açılınca, o firmanın adresi için çağrılır;
sonuç `konum` tablosunda adresle birlikte saklanır (adres değişmedikçe bir daha sorulmaz).
Adres kendi ilinde aranır: kapı numarası, bina/teknopark, sokak, mahalle. Nominatim bulamayınca benzer bir sokak
döndürdüğü için her sonuç doğrulanır (sokak numarası/adı ve il tutmalı). Hiçbiri tutmazsa konum yoktur;
OSTİM'in ortasına düşülmez. Bulunamayan adres de 30 gün saklanır ki her açılışta yeniden sorulmasın.
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request

import ag

NOMINATIM = "https://nominatim.openstreetmap.org/search"
ANKARA_KUTU = "32.35,40.15,33.15,39.75"     # tercih kutusu (sınır değil): sol,üst,sağ,alt
_kilit = threading.Lock()
_son = [0.0]

KISALT = [(r"\bmah(?:allesi|\.)?(?=\s|$|,)", "Mahallesi"), (r"\bmh\.?(?=\s|$|,)", "Mahallesi"),
          (r"\bcad(?:desi|\.)?(?=\s|$|,)", "Caddesi"), (r"\bcd\.?(?=\s|$|,)", "Caddesi"),
          (r"\bsok(?:ak|\.)?(?=\s|$|,)", "Sokak"), (r"\bsk\.?(?=\s|$|,)", "Sokak"),
          (r"\bblv\.?(?=\s|$|,)", "Bulvarı"), (r"\bbulv\.?(?=\s|$|,)", "Bulvarı"),
          (r"\bbul\.", "Bulvarı"), (r"\bfsm\b", "Fatih Sultan Mehmet"), (r"\bm\. ?akif\b", "Mehmet Akif"),
          (r"\bosb\b", "Organize Sanayi Bölgesi"), (r"\bo\.s\.b\.?", "Organize Sanayi Bölgesi")]
ILLER = ("adana adıyaman afyonkarahisar ağrı aksaray amasya ankara antalya ardahan artvin aydın balıkesir bartın batman bayburt bilecik "
         "bingöl bitlis bolu burdur bursa çanakkale çankırı çorum denizli diyarbakır düzce edirne elazığ erzincan erzurum eskişehir "
         "gaziantep giresun gümüşhane hakkari hatay ığdır ısparta istanbul izmir kahramanmaraş karabük karaman kars kastamonu kayseri "
         "kilis kırıkkale kırklareli kırşehir kocaeli konya kütahya malatya manisa mardin mersin muğla muş nevşehir niğde ordu osmaniye "
         "rize sakarya samsun siirt sinop sivas şanlıurfa şırnak tekirdağ tokat trabzon tunceli uşak van yalova yozgat zonguldak").split()
ANKARA_ILCE = ("akyurt altındağ ayaş bala beypazarı çamlıdere çankaya çubuk elmadağ etimesgut evren gölbaşı güdül haymana kahramankazan "
               "kalecik keçiören kızılcahamam mamak nallıhan polatlı pursaklar sincan şereflikoçhisar yenimahalle").split()
YOL = r"(?:sokağı|sokak|caddesi|cadde|bulvarı|bulvar)"
BOS_ADRES = re.compile(r"girilmemiş|belirtilmemiş|bilinmiyor|adres yok", re.I)
OLUMSUZ_GUN = 30


def db():
    c = ag.baglan()
    c.execute("create table if not exists konum(anahtar text primary key, adres text, veri text, alindi real)")
    return c


def _kucuk(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def _temiz(adres: str) -> str:
    a = re.sub(r"\s+", " ", adres or "").strip(" ,.-")
    a = re.sub(r"\b(?:no|numara|kapı no)\s*[:.]?\s*[\w/\-]+", " ", a, flags=re.I)
    a = re.sub(r"\b(?:kat|daire|d|blok|ofis|iç kapı)\s*[:.]\s*[\w/\-]+", " ", a, flags=re.I)
    a = re.sub(r"\b\d{5}\b", " ", a)                    # posta kodu
    for desen, yerine in KISALT:
        a = re.sub(desen, yerine, a, flags=re.I)
    a = a.replace("/", ", ")
    return re.sub(r"\s*,\s*(,\s*)*", ", ", re.sub(r"\s+", " ", a)).strip(" ,")


def _yalin(s: str) -> str:
    return re.sub(r"[^a-zçğıöşü0-9/]+", " ", _kucuk(s)).strip()


def il_bul(adres: str) -> str:
    """Adreste yazan il (sonda olan); yoksa boş. "Çankırı Bulvarı" gibi yol adları il sayılmaz."""
    k = re.sub(r"\b\w+ (?=%s\b)" % YOL, " ", _yalin(_temiz(adres)).replace("/", " "))
    return next((x for x in reversed(k.split()) if x in ILLER), "")


def sorgular(adres: str) -> list[tuple[str, str, list[str]]]:
    """(sorgu, kesinlik, sonuçta bulunması gereken parçalar) listesi; en kesinden en kabaya."""
    ham = re.sub(r"\([^)]*\)", " ", re.split(r"\bşube\b", (adres or "").replace("İ", "i"), flags=re.I)[0])
    h = ham
    for desen, yerine in KISALT:
        h = re.sub(desen, yerine, h, flags=re.I)
    h = _kucuk(h)                                        # "/" ve "No:" durur: 1202/1. Cadde, No:1230-1 Sokak
    t = _temiz(ham)
    t = re.sub(r"^\s*merkez\s*:", " ", re.sub(r"\([^)]*\)", " ", t), flags=re.I).strip()
    k, yaz_il = _yalin(t), il_bul(t)
    il, kel = yaz_il or "ankara", _yalin(t).replace("/", " ").split()
    ilce = ""
    if yaz_il:
        n = len(kel) - 1 - kel[::-1].index(yaz_il)
        ilce = next((x for x in reversed(kel[:n]) if not x.isdigit() and x not in ("bölgesi", "mahallesi", "osb")), "")
        ilce = "" if re.fullmatch(YOL, ilce) or ilce == il else ilce
    elif kel and kel[-1] in ANKARA_ILCE:
        ilce = kel[-1]
    ostim = "ostim" in k
    osb = next((x for x in re.findall(r"([a-zçğıöşü]+) organize sanayi bölgesi", k) if x != "ostim"), "")
    if not yaz_il and not ilce and not osb:
        ilce = "ostim"                                   # şehirsiz adres OSTİM rehberinden gelir: "1235. CADDE No:46"
    yerler = list(dict.fromkeys([", ".join(x for x in (ilce, il) if x), *(["yenimahalle, ankara", "ostim, ankara"] if ilce == "ostim" or ostim else []),
                               *([f"{osb} organize sanayi bölgesi, {il}"] if osb else [])]))
    bolge = [osb] if osb else ["ostim"] if ostim else [ilce] if yaz_il and ilce else ["yenimahalle"] if il == "ankara" else []
    no = re.search(r"(?:bulvarı|caddesi|cadde|sokağı|sokak)[ ,]+(\d{1,4})(?=[/a-z]|\s|$)(?!\.| *[-/]? *\d* *(?:sokak|cadde))", h) or re.search(r"(?:\bno|\bnumara|dış kapı)\s*[:.]?\s*(\d{1,4})\b(?!\s*[-/]\s*\d+\s*(?:sok|cad))", h)
    out = []
    numarali = [re.sub(r"\s*-\s*", "/", x) for x in re.findall(r"(?<![\d/])(\d{1,4}(?:\s*[-/]\s*\d{1,2})?)\s*\.?\s*(?:sokak|sokağı|cadde)", h)]
    adli = [x.strip() for x in re.findall(r"((?:\d+\.? ?)?[a-zçğıöşü.]+(?: [a-zçğıöşü.]+){0,2} (?:sokağı|sokak|caddesi|bulvarı|yolu))\b", _kucuk(t))]
    adli = [re.sub(r"^.*(?:mahallesi|mahalle|bölgesi|osb|merkezi|sitesi|bina|sokak|caddesi|bulvarı) (?=\S+ \S+)", "", x) for x in adli]
    adli = [x for x in adli if not re.fullmatch(r"\d+\.? *%s" % YOL, x) and not re.search(r"(?:bulvarı|caddesi) (?:sokak|cadde)$", x)]
    if not numarali and not adli and not re.search(r"mahallesi", k):
        out.append((t if yaz_il else f"{t}, Ankara", "adres", [il, k.split()[0]] if k else [il]))
    if no:
        for x in [f"{n}. {tur}" for n in numarali for tur in ("Cadde", "Sokak")] + adli:
            ad = ["=" + x.split(".")[0]] if x[0].isdigit() and "yıl" not in x else [_yalin(x).rsplit(" ", 1)[0]]
            out.append((f"{x} {no.group(1)}, {yerler[0]}", "adres", [il, *ad, *bolge, f"#{no.group(1)}"]))
    if (m := re.search(r"([a-zçğıöşü]+) (plaza|iş merkezi|ticaret merkezi)\b", k)):
        out.append((f"{m.group(0)}, {il}", "adres", [il, m.group(0)]))
    if ostim and re.search(r"teknopark|teknoloji geliştirme", k):
        out.append(("Ostim Teknopark, Ankara", "yaklaşık", ["ostim teknopark"]))
    elif (m := re.search(r"([a-zçğıöşü]+) teknokent|teknopark istanbul", k)):
        out.append((f"{m.group(0)}, {il}", "yaklaşık", [il, m.group(0)]))
    for n in numarali:
        for yer in yerler:
            for tur in ("Cadde", "Sokak"):
                out.append((f"{n}. {tur}, {yer}", "sokak", [il, f"={n}", *bolge]))
    mah = next((m.split() for m in re.findall(r"([a-zçğıöşü]+(?: [a-zçğıöşü]+)?) mahallesi", k) if "ostim" not in m and "osb" not in m and "bölgesi" not in m), [])
    if len(mah) == 2 and mah[0] in ("merkezi", "tgb", "sitesi", "bina", "blok"):
        mah = mah[1:]
    if not mah:
        mah = (re.findall(r", ([a-zçğıöşü]{4,}), (?:%s)" % "|".join(ANKARA_ILCE), _kucuk(t)) or [""])[0].split()
    for x in adli:
        if mah and not ostim and x.endswith("bulvarı"):   # uzun bulvar: yalnız adresteki mahalleden geçen parçası
            out.append((f"{x}, {' '.join(mah)}, {yerler[0]}", "sokak", [il, _yalin(x).rsplit(" ", 1)[0], mah[-1]]))
            continue
        for yer in yerler:
            out.append((f"{x}, {yer}", "sokak", [il, _yalin(x).rsplit(" ", 1)[0], *(bolge if not ostim else ["yenimahalle"])]))
    if osb:
        out.append((f"{osb} organize sanayi bölgesi, {il}", "yaklaşık", [il, osb]))
    if mah:
        m, ad = " ".join(mah), mah[-1]
        if m != "batı sitesi":
            out.append((f"{m} mahallesi, {yerler[0]}", "yaklaşık", [il, ad]))
            out.append((f"{ad}, {yerler[0]}", "yaklaşık", [il, ad]))
    tekil = {}
    for q, kes, sart in out:
        tekil.setdefault(_kucuk(q), (q, kes, sart))
    return list(tekil.values())[:12]


def _tutar(x: dict, sart: list[str]) -> bool:
    """Sonuç aranan yer mi? '=1235' yolun kendi numarası, '#55' kapı numarası, diğerleri adında geçmeli."""
    tum, adlar = _yalin(x["ad"]), [_yalin(a) for a in x.get("adlar") or []]
    for s_ in sart:
        if s_[0] == "=":
            eski = [_yalin(a) for a in x.get("eski") or []] if s_[1:].isdigit() and int(s_[1:]) < 1000 else []
            if not any(a.split(" ")[0] == s_[1:] for a in adlar + eski):
                return False
        elif s_[0] == "#":
            if not re.match(rf"{s_[1:]}(?!\d)", x.get("kapi") or ""):
                return False
        elif _yalin(s_) not in tum and not any(_yalin(s_) in a for a in adlar):
            return False
    return True


def _istek(q: str, adet: int = 1) -> list[dict]:
    with _kilit:
        bekle = _son[0] + 1.1 - time.time()
        if bekle > 0:
            time.sleep(bekle)
        _son[0] = time.time()
    u = NOMINATIM + "?" + urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": adet, "countrycodes": "tr",
                                                  "accept-language": "tr", "viewbox": ANKARA_KUTU,
                                                  "namedetails": 1, "addressdetails": 1})
    req = urllib.request.Request(u, headers={"User-Agent": ag.UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        j = json.loads(r.read(500_000))
    return [{"lat": float(x["lat"]), "lon": float(x["lon"]), "ad": x.get("display_name", ""), "tur": x.get("type", ""),
             "adlar": [v for a, v in (x.get("namedetails") or {}).items() if a in ("name", "alt_name", "loc_name", "official_name", "short_name")]
             + [(x.get("address") or {}).get("road") or ""],
             "eski": [v for a, v in (x.get("namedetails") or {}).items() if a == "old_name"],
             "kapi": str((x.get("address") or {}).get("house_number") or "")} for x in j or []]


def _sor(q: str) -> dict | None:
    return next(iter(_istek(q)), None)


DURAK = {"bus_stop", "platform", "stop_position", "stop"}
_aranan: dict[str, list[dict]] = {}


def ara(q: str) -> list[dict]:
    """Haritada elle yer arama (yalnız kullanıcı Ara deyince; yazarken sorulmaz). Sonuç bellekte kalır, kayda geçmez."""
    t = re.sub(r"\s+", " ", q or "").strip(" ,")
    k = _kucuk(t)
    if k not in _aranan:
        j = _istek(t, 6) or (_istek(_temiz(t), 6) if _temiz(t) not in ("", t) else [])
        if len(_aranan) > 300:
            _aranan.clear()
        _aranan[k] = sorted(j, key=lambda x: x["tur"] in DURAK)      # aynı adlı otobüs durağı asıl yerin önüne geçmesin
    return _aranan[k]


def kayitli(anahtar_: str, adres: str) -> dict | None:
    with db() as c:
        r = c.execute("select adres, veri, alindi from konum where anahtar=?", (anahtar_,)).fetchone()
    if not r or (r["adres"] or "") != (adres or ""):
        return None
    try:
        v = json.loads(r["veri"])
    except Exception:
        return None
    if not v.get("lat") and time.time() - (r["alindi"] or 0) > OLUMSUZ_GUN * 86400:
        return None
    return {**v, "alindi": r["alindi"]}


def bul(anahtar_: str, adres: str) -> dict:
    """Saklı konum ya da Nominatim; {lat, lon, kesinlik, sorgu, ad} ya da {hata}."""
    if not (adres or "").strip() or BOS_ADRES.search(adres):
        return {"hata": "Firmanın adresi bilinmiyor."}
    k = kayitli(anahtar_, adres)
    if k:
        return k
    veri = None
    for q, kes, sart in sorgular(adres):
        try:
            x = next((y for y in _istek(q, 5) if _tutar(y, sart)), None)
        except Exception as e:   # Nominatim düşerse ya da sınır aşılırsa: adres yazı olarak kalır, kayda yazılmaz
            return {"hata": f"Harita servisine ulaşılamadı ({type(e).__name__})."}
        if x:
            veri = {**{a: x[a] for a in ("lat", "lon", "ad", "tur")}, "kesinlik": kes, "sorgu": q}
            break
    veri = veri or {"hata": "Konum bulunamadı. Adres haritada kayıtlı değil."}
    with db() as c:
        c.execute("insert or replace into konum values (?,?,?,?)", (anahtar_, adres, json.dumps(veri, ensure_ascii=False), time.time()))
    return {**veri, "alindi": time.time()}
