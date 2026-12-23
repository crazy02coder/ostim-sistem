"""Site tarifleri: veri kaynaklarının sayfa yapısı, REA ile öğrenilen arka plan istekleri ve değişiklik denetimi.

AkademikIz'deki düzen: REA öğrenir, Scrapling tekrarlar; bozulunca REA yeniden öğrenir.
  * Öğrenme (REA): sayfa gerçek tarayıcıda açılır; çizilmiş DOM'daki kayıt sayısı ve sayfanın arka planda çektiği
    JSON istekleri (adres, yöntem, üst anahtarlar) kaydedilir. Aynı anda düz istekle de okunur, yapı parmak izi
    (en sık 300 'etiket.sınıf' imzası) ve Scrapling ayrıştırıcısının bulduğu kayıt sayısı saklanır.
  * Denetim (Scrapling): her gün sayfa düz istekle okunur, parmak izi saklı olanla kıyaslanır (Jaccard), ayrıştırıcı
    yeniden sayar. Kayıt sayısı sıfıra ya da yarının altına düşerse tarif 'bozuldu', yapı benzerliği %75'in altına
    inerse 'değişti' sayılır. Toplu işte bozulan ya da değişen tarifler REA ile kendiliğinden yeniden öğrenilir.
Kaynaklar kodda tek liste: OSTİM rehberi, OSTİM ve küme haberleri, küme üye listeleri, örnek künye sayfaları,
konkordato API'si. Belirli siteye özel ayrıştırıcı yok; hepsi mevcut genel ayrıştırıcılarla sayılır.
"""
import json
import re
import threading
import time
import urllib.parse
from collections import Counter

import ag
import kumeler as K
import kural
import ostim_cms as cms
import tarayici

SITE = "https://www.ostim.org.tr"
ESIK_BENZER = 0.75
_kilit = threading.Lock()
# Set by the API process: notice(text), one model question(messages, schema), agent job(kod, ad, sayfalar)
BILDIR = MODEL_SOR = AJAN = None


def _kunye_alan(h: str, url: str) -> int:
    d = cms.detay(h, url)
    return sum(1 for k in ("telefonlar", "adresler", "epostalar", "web", "faaliyet", "sertifikalar", "aciklama") if d.get(k))


def _ornek_kunye(c, kume: str | None) -> str:
    try:
        if kume:
            r = c.execute("select url from kume_firma where kume=? order by url limit 1", (kume,)).fetchone()
        else:
            r = c.execute("select url from rehber_firma order by url limit 1").fetchone()
        return r[0] if r else ""
    except Exception:
        return ""


def kaynaklar(c=None) -> list[dict]:
    """Denetlenen sayfalar. say(html, url) -> ayrıştırıcının bulduğu kayıt sayısı."""
    kapat = c is None
    c = c or ag.baglan()
    try:
        out = [
            {"kod": "ostim-sektor", "ad": "OSTİM rehberi: sektör listesi", "site": "ostim", "tur": "liste",
             "url": SITE + "/firma-urunler", "say": lambda h, u: len(cms.sektorler(h, SITE)), "birim": "sektör"},
            {"kod": "ostim-haber", "ad": "OSTİM haberleri", "site": "ostim", "tur": "haber",
             "url": SITE + kural.yol(SITE, "haber", "/haberler"), "say": lambda h, u: len(cms.haberler(h, SITE)), "birim": "haber"},
        ]
        u = _ornek_kunye(c, None)
        if u:
            out.append({"kod": "ostim-kunye", "ad": "OSTİM rehberi: örnek firma künyesi", "site": "ostim", "tur": "künye",
                        "url": u, "say": _kunye_alan, "birim": "alan"})
        for kod, ad, site in K.KUMELER:
            kisa = ad.replace("OSTİM ", "").replace(" Kümelenmesi", "")
            out.append({"kod": f"{kod}-uye", "ad": f"{kisa}: üye listesi", "site": kod, "tur": "liste",
                        "url": site + kural.yol(site, "uye", "/firmalar"),
                        "say": (lambda s_: lambda h, u: len(K.kartlar(h, s_)))(site), "birim": "firma"})
            out.append({"kod": f"{kod}-haber", "ad": f"{kisa}: haberler", "site": kod, "tur": "haber",
                        "url": site + kural.yol(site, "haber", "/haberler"), "say": (lambda s_: lambda h, u: len(cms.haberler(h, s_)))(site),
                        "birim": "haber"})
            u = _ornek_kunye(c, kod)
            if u:
                out.append({"kod": f"{kod}-kunye", "ad": f"{kisa}: örnek firma künyesi", "site": kod, "tur": "künye",
                            "url": u, "say": _kunye_alan, "birim": "alan"})
        out.append({"kod": "konkordato-api", "ad": "Konkordato ilanları (ajan API'si)", "site": "konkordato", "tur": "api",
                    "url": "https://www.konkordato.web.tr/api/ajan/ilanlar?il=Ankara&limit=5",
                    "say": lambda h, u: len((json.loads(h) or {}).get("ilanlar") or (json.loads(h) or {}).get("sonuclar") or []),
                    "birim": "ilan"})
        return out
    finally:
        if kapat:
            c.close()


def db():
    c = ag.baglan()
    c.executescript("""
    create table if not exists site_tarif(kod text primary key, veri text, durum text, ogrenildi real, denetim real);
    create table if not exists tarif_olay(id integer primary key autoincrement, kod text, zaman real, tur text, detay text);
    """)
    return c


def iskelet(h: str) -> list[str]:
    """Metinden bağımsız yapı: en sık 300 'etiket.sınıf' imzası (ilk iki sınıf, rakamlar atılır)."""
    say = Counter()
    for tag, cls in re.findall(r"<([a-zA-Z][\w-]*)\b[^>]*?\bclass=[\"']([^\"']*)[\"']", h):
        kl = [re.sub(r"\d+", "", x) for x in cls.split()[:2] if x and not re.fullmatch(r"[\d_-]+", x)]
        say[tag.lower() + ("." + ".".join(sorted(kl)) if kl else "")] += 1
    for tag in re.findall(r"<([a-zA-Z][\w-]*)\b(?![^>]*\bclass=)", h):
        say[tag.lower()] += 1
    return [k for k, _ in say.most_common(300)]


def jaccard(a: list, b: list) -> float:
    a, b = set(a), set(b)
    return round(len(a & b) / len(a | b), 3) if a or b else 1.0


def olay(c, kod: str, tur: str, detay: str):
    c.execute("insert into tarif_olay(kod, zaman, tur, detay) values (?,?,?,?)", (kod, time.time(), tur, detay[:400]))


def _statik(k: dict) -> tuple[str, int, str]:
    """(html, kayıt sayısı, hata). Toplu iş robots.txt'ye uyar."""
    try:
        y = ag.al(k["url"], zaman=20, turler=r"html|xml|text/plain|json")
        try:
            n = int(k["say"](y.metin, y.son))
        except Exception as e:
            return y.metin, 0, f"ayrıştırıcı hata verdi ({type(e).__name__})"
        return y.metin, n, ""
    except ag.Engel as e:
        return "", 0, f"engel: {e}"
    except Exception as e:
        if getattr(e, "code", None) in (404, 410):
            return "", 0, "sayfa kaldırılmış (404)"
        return "", 0, f"açılmadı ({type(e).__name__})"


def kayitli(c, kod: str) -> dict | None:
    r = c.execute("select veri, durum, ogrenildi, denetim from site_tarif where kod=?", (kod,)).fetchone()
    if not r:
        return None
    try:
        return {**json.loads(r["veri"]), "durum": r["durum"], "ogrenildi": r["ogrenildi"], "denetim": r["denetim"]}
    except Exception:
        return None


def ogren(kod: str, neden: str = "elle") -> dict:
    """REA + düz okuma ile tarifi (yeniden) öğrenir."""
    with db() as c:
        k = next((x for x in kaynaklar(c) if x["kod"] == kod), None)
    if not k:
        raise KeyError(kod)
    if not _kilit.acquire(timeout=5):
        raise RuntimeError("Başka bir tarif öğreniliyor. Biraz sonra tekrar dene.")
    try:
        h, n, hata = _statik(k)
        rea = {"ok": False}
        if k["tur"] != "api":
            y = tarayici.ac(k["url"], bekle_ms=2500, zaman=60)
            n_rea = 0
            if y.ok and y.html:
                try:
                    n_rea = int(k["say"](y.html, y.son_url or k["url"]))
                except Exception:
                    n_rea = 0
            rea = {"ok": y.ok, "hata": y.hata, "sure_ms": y.sure_ms, "n": n_rea, "engel": y.engel,
                   "istekler": y.istekler[:12], "son_url": y.son_url}
        veri = {"url": k["url"], "ad": k["ad"], "iskelet": iskelet(h) if h and k["tur"] != "api" else [],
                "n": n, "hata": hata, "rea": rea, "neden": neden,
                "betikle": bool(rea.get("n") and not n)}   # liste düz HTML'de yok, yalnız tarayıcıda çiziliyor
        durum = "tamam" if n else ("betikle" if veri["betikle"] else "bozuldu")
        with db() as c:
            once = int((kayitli(c, kod) or {}).get("n") or 0)
            if neden != "elle" and once and (n == 0 or (once >= 4 and n < once * 0.5)):
                veri["n"], durum = once, "bozuldu"      # keep the good baseline so the break stays visible
            c.execute("insert or replace into site_tarif values (?,?,?,?,?)",
                      (kod, json.dumps(veri, ensure_ascii=False), durum, time.time(), time.time()))
            api = f", {len(rea.get('istekler') or [])} arka plan isteği" if rea.get("ok") else \
                (f", REA: {rea.get('hata')}" if k["tur"] != "api" else "")
            olay(c, kod, "öğrenildi", f"{neden}: {n} {k['birim']} (düz okuma){api}"
                 + (f", tarayıcıda {rea.get('n')} {k['birim']}" if rea.get("ok") else "") + (f". {hata}" if hata else ""))
        return {"kod": kod, "durum": durum, **veri}
    finally:
        _kilit.release()


def denetle(kod: str) -> dict:
    """Scrapling ayrıştırıcısıyla yeniden sayar ve saklı yapıyla kıyaslar. Tarif yoksa öğrenir."""
    with db() as c:
        k = next((x for x in kaynaklar(c) if x["kod"] == kod), None)
        t = kayitli(c, kod) if k else None
    if not k:
        raise KeyError(kod)
    if not t:
        return {**ogren(kod, "ilk öğrenme"), "ilk": True}
    h, n, hata = _statik(k)
    benzer = jaccard(iskelet(h), t.get("iskelet") or []) if h and k["tur"] != "api" else 1.0
    once = int(t.get("n") or 0)
    if hata and not h and "404" not in hata:
        durum = "ulaşılamadı"
    elif n == 0 or (once >= 4 and n < once * 0.5):
        durum = "bozuldu"
    elif benzer < ESIK_BENZER:
        durum = "değişti"
    else:
        durum = "tamam"
    sonuc = {"kod": kod, "durum": durum, "benzerlik": benzer, "n": n, "once": once, "hata": hata}
    with db() as c:
        veri = {**{x: t[x] for x in t if x not in ("durum", "ogrenildi", "denetim")},
                "son": {"n": n, "benzerlik": benzer, "hata": hata, "zaman": time.time()}}
        c.execute("update site_tarif set veri=?, durum=?, denetim=? where kod=?",
                  (json.dumps(veri, ensure_ascii=False), durum, time.time(), kod))
        if durum != t.get("durum"):
            olay(c, kod, durum, f"{n} {k['birim']} (önce {once}), yapı benzerliği %{round(benzer * 100)}"
                 + (f". {hata}" if hata else ""))
    return sonuc


def _site(k: dict) -> str:
    p = urllib.parse.urlsplit(k["url"])
    return f"{p.scheme}://{p.netloc}"


def _bilinen(c, k: dict) -> list[str]:
    """Names already in our records for this list; public company names and news titles only."""
    try:
        if k["kod"] == "ostim-sektor":
            q, p = "select ad from sektorler", ()
        elif k["tur"] == "haber":
            q, p = "select baslik from haberler where url like ? order by alindi desc limit 80", (_site(k) + "/%",)
        elif k["tur"] == "liste":
            q, p = "select ad from kume_firma where kume=?", (k["site"],)
        else:
            return []
        return [r[0] for r in c.execute(q, p) if r[0]]
    except Exception:
        return []


def onar(k: dict, log=print) -> str:
    """Broken list page: rule from known names, then one model question. Returns the source of the rule or ''."""
    tur = {"haber": "haber", "liste": "uye"}.get(k["tur"])
    if not tur or k["kod"] == "ostim-sektor":
        return ""
    site = _site(k)
    with db() as c:
        adlar = _bilinen(c, k)
    if len(adlar) < 2:
        return ""
    sayfalar = []
    for u in [k["url"], *([] if not (ana := _sayfa(site + "/")) else kural.adaylar(ana, site, tur))]:
        if u not in [x[0] for x in sayfalar] and (h := _sayfa(u)):
            sayfalar.append((u, h))
    for kaynak in ("bilinen adlar", "model"):
        for u, h in sayfalar[:3]:
            r = kural.turet(h, site, adlar) if kaynak == "bilinen adlar" else kural.modele_sor(h, site, adlar, MODEL_SOR)
            if r:
                p = urllib.parse.urlsplit(u)
                kural.yaz(site, tur, {**r, "yol": p.path + (f"?{p.query}" if p.query else "")}, kaynak)
                log(f"  ↳ yeni kural bulundu ({kaynak}): {r['ad']}")
                return kaynak
    return ""


def _sayfa(url: str) -> str:
    try:
        return ag.al(url, zaman=20, turler=r"html|xml").metin
    except Exception:
        return ""


def _haber_ver(metin: str, log=print):
    log("  ↳ " + metin.replace("\n", " ")[:200])
    if BILDIR:
        try:
            BILDIR(metin)
        except Exception as e:
            log(f"  bildirim gönderilemedi ({type(e).__name__})")


def liste() -> dict:
    with db() as c:
        ks = kaynaklar(c)
        out = []
        for k in ks:
            t = kayitli(c, k["kod"]) or {}
            out.append({"kod": k["kod"], "ad": k["ad"], "site": k["site"], "tur": k["tur"], "url": k["url"], "birim": k["birim"],
                        "durum": t.get("durum") or "öğrenilmedi", "ogrenildi": t.get("ogrenildi"), "denetim": t.get("denetim"),
                        "n": (t.get("son") or {}).get("n", t.get("n")), "n_ogrenme": t.get("n"),
                        "benzerlik": (t.get("son") or {}).get("benzerlik"), "hata": (t.get("son") or {}).get("hata") or t.get("hata"),
                        "rea": {x: (t.get("rea") or {}).get(x) for x in ("ok", "hata", "sure_ms", "n", "istekler", "engel")},
                        "betikle": t.get("betikle")})
        olaylar = [dict(r) for r in c.execute("select kod, zaman, tur, detay from tarif_olay order by id desc limit 40")]
    ad = {k["kod"]: k["ad"] for k in ks}
    for o in olaylar:
        o["ad"] = ad.get(o["kod"], o["kod"])
    return {"kaynaklar": out, "olaylar": olaylar, "rea": tarayici.hazir()}


def calis(log=print, dur=None, ogren_en_cok: int = 3) -> str:
    """Toplu denetim: hepsini Scrapling ile denetler; bozulan/değişenleri REA ile yeniden öğrenir (en çok 3)."""
    with db() as c:
        ks = kaynaklar(c)
    log(f"{len(ks)} kaynak denetlenecek.")
    say, yeniden, kapali = Counter(), [], []
    for k in ks:
        if dur and dur():
            log("Durduruldu.")
            break
        with db() as c:
            once = (kayitli(c, k["kod"]) or {}).get("durum")
        try:
            r = denetle(k["kod"])
        except Exception as e:
            log(f"✗ {k['ad']}: {type(e).__name__}: {e}"[:200])
            say["hata"] += 1
            continue
        say[r["durum"]] += 1
        isaret = "✓" if r["durum"] == "tamam" else "!"
        ek = f", yapı %{round(r.get('benzerlik', 1) * 100)}" if "benzerlik" in r else ""
        log(f"{isaret} {k['ad']}: {r['durum']} — {r.get('n', 0)} {k['birim']}" + (f" (önce {r['once']})" if r.get("once") else "")
            + ek + (f". {r['hata']}" if r.get("hata") else ""))
        if r["durum"] == "ulaşılamadı" and once == "tamam":
            kapali.append(k["ad"])
        if r["durum"] in ("bozuldu", "değişti") and not r.get("ilk"):
            yeniden.append(k)
            if r["durum"] == "bozuldu":
                kaynak = onar(k, log)
                if kaynak and (r2 := denetle(k["kod"]))["durum"] in ("tamam", "değişti"):
                    say["onarıldı"] += 1
                    _haber_ver(f"Site değişti: {k['ad']}. Yeni düzen kendiliğinden öğrenildi ({kaynak}), {r2['n']} {k['birim']} okunuyor. "
                               "Yapman gereken bir şey yok.", log)
                elif once != "bozuldu":
                    ajan = False
                    if AJAN:
                        try:
                            ajan = bool(AJAN(k["kod"], k["ad"]))
                        except Exception as e:
                            log(f"  ajan başlatılamadı ({type(e).__name__}: {e})"[:200])
                    _haber_ver(f"Site değişti: {k['ad']} artık okunamıyor ({r['n']} {k['birim']}, önce {r['once']}). Eski veriler duruyor, "
                               "silinmedi. " + ("Ajan düzeltme hazırlıyor; bitince onayını isteyeceğim." if ajan else
                                                "Düzeltmek için bana yazman gerekiyor."), log)
    if kapali:
        _haber_ver("Bugün açılmayan sayfalar: " + ", ".join(kapali[:6]) + ". Eski veriler duruyor, yarın yeniden denenecek.", log)
    for k in yeniden[:ogren_en_cok]:
        if dur and dur():
            break
        try:
            r = ogren(k["kod"], "denetimde bozuk/değişmiş bulundu")
            log(f"↻ {k['ad']}: REA ile yeniden öğrenildi — {r['n']} {k['birim']} (düz), "
                f"{(r.get('rea') or {}).get('n', 0)} (tarayıcı), {len((r.get('rea') or {}).get('istekler') or [])} arka plan isteği")
        except Exception as e:
            log(f"✗ {k['ad']}: yeniden öğrenilemedi ({e})"[:200])
    ozet = ", ".join(f"{k}: {v}" for k, v in say.items()) or "denetlenecek kaynak yok"
    if yeniden:
        ozet += f". Yeniden öğrenilen: {min(len(yeniden), ogren_en_cok)}"
    log(ozet)
    return ozet
