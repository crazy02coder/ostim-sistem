"""CV havuzu: yöneticilerin yüklediği CV'ler, açık ilanlar ve firmalarla otomatik eşleşir.

Veri sahibi OSTİM. CV'yi yalnız yönetici yükler, görür ve siler; adayın açık rızası olmadan yükleme kabul edilmez.
Firmalar adı ve iletişim bilgisi olmayan özeti görür, görüşmek isterse istek OSTİM'e düşer.
Yapay zekâya giden metinden ad, telefon, e-posta, adres, doğum tarihi ve kimlik numarası çıkarılır.
Kayıt: data/cv.db ve data/cv/ (yalnız sunucuda, 0600).
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import traceback
import urllib.request
import uuid

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

import sp_bildirim as B
import sp_yetki as Y

M = None
router = APIRouter()
_O = [Depends(Y.origin_denetle)]
ESIK = 60                 # at or above this a match lights the CV up
ILAN_N, FIRMA_N, CV_N = 6, 6, 8
TAHMIN = 0.75             # no open ad: the score is a guess from the firm's line of work, so it counts for less
DOSYA_N = 20              # files in one upload
_KILIT = threading.Lock()
_TARA = {"calisiyor": False, "adim": "", "biten": 0, "toplam": 0}
_SIRA: list[int] = []


def kur(ana):
    global M
    M = ana


def _admin(request: Request):
    return M.admin_auth(M.panel_auth(request))


def _db():
    c = sqlite3.connect(M.VERI / "cv.db", timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    c.executescript("""
    create table if not exists cv(id integer primary key autoincrement, ad text not null default '', eposta text not null default '',
      telefon text not null default '', sehir text not null default '', meslek text not null default '', ozet text not null default '',
      beceriler text not null default '[]', deneyim real, egitim text not null default '', oneriler text not null default '[]',
      metin text not null, dosya text not null, dosya_ad text not null, ozut text not null unique, vektor blob, durum text not null default 'yeni',
      aday_iz text not null default '', riza_kim text not null, riza_z real not null, yukleyen text not null, olusturma real not null, tarandi real);
    create table if not exists eslesme(cv_id integer not null references cv(id) on delete cascade, tur text not null, hedef text not null,
      baslik text not null default '', firma text not null default '', anahtar text, puan integer not null, neden text not null default '',
      eksik text not null default '', zaman real not null, primary key(cv_id, tur, hedef));
    create table if not exists istek(id integer primary key autoincrement, cv_id integer not null references cv(id) on delete cascade,
      firma_anahtar text not null, firma_ad text not null, durum text not null default 'yeni', zaman real not null, unique(cv_id, firma_anahtar));
    """)
    return c


def _klasor():
    k = M.VERI / "cv"
    k.mkdir(parents=True, exist_ok=True)
    os.chmod(k, 0o700)
    return k


# ======================= metinden kişisel bilgi =======================
_EPOSTA = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TEL = re.compile(r"(?:\+?90|0)?[\s(.-]*5\d{2}[\s).-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}|(?:\+?90|0)[\s(.-]*[2-4]\d{2}[\s).-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}")
_OZEL_SATIR = re.compile(r"adres|do[ğg]um|\bt\.?\s?c\.?\b.*(no|kimlik)|kimlik no|medeni|baba ad|anne ad|uyru[ğg]|din\b|kan grubu|date of birth|address|nationality|marital", re.I)
_BASLIK = re.compile(r"özge[çc]mi[şs]|ozgecmis|curriculum|vitae|resume|^cv$|ki[şs]isel|ileti[şs]im|profil|hakk[ıi]mda|deneyim|e[ğg]itim|bilgiler|"
                     r"m[üu]hendis|teknisyen|tekniker|operat[öo]r|uzman|m[üu]d[üu]r|sorumlu|personel|developer|engineer|manager|üniversite", re.I)
_SEHIR = ("Ankara", "Yenimahalle", "Çankaya", "Keçiören", "Mamak", "Sincan", "Etimesgut", "Altındağ", "Pursaklar", "Gölbaşı", "Polatlı", "Batıkent",
          "İstanbul", "İzmir", "Bursa", "Konya", "Eskişehir", "Kırıkkale", "Kocaeli", "Kayseri", "Adana", "Antalya", "Samsun", "Gaziantep")


def _ad_bul(metin: str) -> str:
    m = re.search(r"ad[ıi]?\s*(?:ve\s*)?soyad[ıi]?\s*[:\-]?\s*([^\W\d_]+(?:\s+[^\W\d_]+){1,3})", metin, re.I)
    if m:
        return " ".join(m[1].split()).title()[:80] if m[1].isupper() else " ".join(m[1].split())[:80]
    for s in metin.splitlines()[:8]:
        kel = s.split()
        if 2 <= len(kel) <= 4 and all(re.fullmatch(r"[^\W\d_][^\W\d_.'-]*", k) and k[0].isupper() for k in kel) and not _BASLIK.search(s):
            return " ".join(k[0] + k[1:].replace("I", "ı").replace("İ", "i").lower() if k.isupper() else k for k in kel)
    return ""


def _gizle(metin: str, ad: str) -> str:
    """The CV text that may leave for the language model: no name, contact, address, birth date or ID number."""
    sat = [s for s in metin.splitlines() if not (_OZEL_SATIR.search(s) and len(s) < 160)]
    t = "\n".join(sat)
    t = _EPOSTA.sub("[e-posta]", t)
    t = _TEL.sub("[telefon]", t)
    t = re.sub(r"(?:https?://|www\.)\S+|linkedin\.com\S*", "[link]", t)
    t = re.sub(r"\b\d{11}\b", "[no]", t)
    for k in ad.split():
        if len(k) >= 2:
            esnek = "".join(f"[{h}]" for h in ({"i": "iİıI", "ı": "iİıI", "İ": "iİıI", "I": "iİıI"}.get(ch) or
                                               "".join(dict.fromkeys(ch.lower() + ch.upper())) for ch in k) if h)
            t = re.sub(rf"\b{esnek}\b", "[ad]", t)
    return t


# ======================= yapay zekâ =======================
def _ollama(mesaj: list, sema: dict, token: int):
    cfg = json.loads(M.MODEL_CFG.read_text())
    body = json.dumps({"model": cfg["model"], "stream": False, "think": False, "messages": mesaj, "format": sema,
                       "options": {"temperature": 0.1, "num_predict": token}}).encode()
    req = urllib.request.Request(cfg["url"].rstrip("/") + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"]


def _sor(sistem: str, soru: str, sema: dict, token: int = 1600) -> dict | None:
    mesaj = [{"role": "system", "content": sistem + " Sade Türkçe yaz. Cevap yalnız JSON."}, {"role": "user", "content": soru}]
    bul = lambda: M._bulucu.sor_hizli(mesaj, sema=sema, max_token=token, sure=40, isi=0.1)[0]
    yerel = lambda: _ollama(mesaj, sema, token)
    for fn in ((bul, yerel) if M._birincil() == "bulucu" else (yerel, bul)):
        try:
            ham = fn()
            d = json.loads(M._bulucu._json_kes(ham, sema) or ham) if ham else None
        except Exception:
            d = None
        if isinstance(d, dict) and all(k in d for k in sema["required"]):
            return d
    return None


_L = {"type": "array", "items": {"type": "string"}}
SEMA_OZET = {"type": "object", "properties": {"meslek": {"type": "string"}, "ozet": {"type": "string"}, "beceriler": _L,
             "deneyim_yil": {"type": "number"}, "egitim": {"type": "string"}}, "required": ["meslek", "ozet", "beceriler", "deneyim_yil", "egitim"]}
_PUAN = {"type": "object", "properties": {"no": {"type": "integer"}, "puan": {"type": "integer"}, "neden": {"type": "string"}, "eksik": {"type": "string"}},
         "required": ["no", "puan", "neden", "eksik"]}
SEMA_ESLES = {"type": "object", "properties": {"ilanlar": {"type": "array", "items": _PUAN}, "firmalar": {"type": "array", "items": _PUAN}, "oneriler": _L},
              "required": ["ilanlar", "firmalar", "oneriler"]}
SEMA_FIRMA = {"type": "object", "properties": {"adaylar": {"type": "array", "items": _PUAN}}, "required": ["adaylar"]}


def _kes(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def _puanlar(l, n: int) -> dict:
    """{index: item} with checked numbers; the model may skip or repeat items."""
    out = {}
    for x in l if isinstance(l, list) else []:
        try:
            no, p = int(x["no"]) - 1, max(0, min(100, int(x["puan"])))
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= no < n and no not in out:
            out[no] = {"puan": p, "neden": _kes(x.get("neden"), 260), "eksik": _kes(x.get("eksik"), 260)}
    return out


# ======================= eşleştirme =======================
_IV = {"iz": None, "ilan": [], "v": None}


def _ilanlar():
    """Açık ilanlar ve vektörleri (istihdam.json değişince yenilenir)."""
    M._ist_index()
    iz = M._IST["mt"]
    if _IV["iz"] != iz or _IV["v"] is None:
        try:
            l = json.loads(M._istihdam.CIKTI.read_text(encoding="utf-8")).get("ilanlar", [])
        except (OSError, ValueError):
            l = []
        bugun = time.strftime("%Y-%m-%d")
        l = [x for x in l if x.get("aktif") and (not x.get("son_basvuru") or x["son_basvuru"] >= bugun)]
        parca = [M._vektor.gom([f"{x['baslik']}. {x.get('meslek', '')}. {(x.get('aciklama') or '')[:700]}" for x in l[i:i + 16]], "belge")
                 for i in range(0, len(l), 16)]
        if any(p is None for p in parca):
            return l, None
        _IV.update(iz=iz, ilan=l, v=np.concatenate(parca) if parca else np.zeros((0, 384), np.float32))
    return _IV["ilan"], _IV["v"]


def _firma_isi(f: dict) -> str:
    """The firm's line of work for the model: directory and cluster records first; words found on its web site are only hints."""
    asil = ", ".join(dict.fromkeys(f["alanlar"][:5] + f["sektorler"][:4]))
    return (f"Asıl işi: {asil or 'kayıtlı değil, tanıtımından anla'}. Tanıtımı: {(f['aciklama'] or 'yok')[:400]}"
            + (f" Sitesinde geçen konular (kesin değil): {', '.join(f['yetenekler'][:6])}." if f["yetenekler"] else ""))


_ASIL_KURAL = ("Firmanın ASIL işine bak: aday mesleğini o asıl işte yapmayacaksa (ör. metal atölyesine yazılımcı) puan 40'ın altında olsun. "
               "'Kesin değil' denen konulara tek başına dayanma. ")


def _ad_anahtar(ad: str) -> str | None:
    k = M._ist_anahtar(ad)
    return next((f["anahtar"] for f in M._index().values() if M._ist_anahtar(f["ad"]) == k), None) if k else None


def _ozetle(r) -> dict | None:
    return _sor("CV'yi özetlersin. Yalnız CV'de yazanlara dayan, uydurma. meslek: adayın yaptığı iş (ör. CNC torna operatörü). beceriler: en çok 12 kısa "
                "madde (makine, program, belge, dil, ehliyet). deneyim_yil: toplam iş deneyimi, yoksa 0. egitim: son mezuniyet ve bölüm. ozet: iki cümle. "
                "Ad, iletişim ve kişisel bilgi yazma.", "CV:\n" + _gizle(r["metin"], r["ad"])[:9000], SEMA_OZET, 900)


def _cv_ozet_metni(r) -> str:
    return (f"Meslek: {r['meslek']}\nDeneyim: {r['deneyim'] or 0:g} yıl\nEğitim: {r['egitim']}\nBeceriler: {', '.join(json.loads(r['beceriler']))}\n"
            f"Özet: {r['ozet']}" + (f"\nYer: {r['sehir']}" if r["sehir"] else ""))


def _isle(cid: int, zorla: bool = False) -> None:
    with _db() as c:
        r = c.execute("select * from cv where id=?", (cid,)).fetchone()
    if not r or not r["ad"]:
        return                      # without a name we cannot strip it from the text: the admin types it first
    if not r["meslek"]:
        o = _ozetle(r)
        if not o or not _kes(o["meslek"], 120):
            with _db() as c:
                c.execute("update cv set durum='bekliyor' where id=?", (cid,))
            return
        bec = [_kes(x, 60) for x in o["beceriler"] if _kes(x, 60)][:12]
        g = M._vektor.gom([f"{o['meslek']}. {', '.join(bec)}. {o['egitim']}. {o['ozet']}"], "sorgu")
        try:
            yil = max(0.0, min(60.0, float(o["deneyim_yil"])))
        except (TypeError, ValueError):
            yil = 0.0
        with _db() as c:
            c.execute("update cv set meslek=?, ozet=?, beceriler=?, deneyim=?, egitim=?, vektor=?, aday_iz='' where id=?",
                      (_kes(o["meslek"], 120), _kes(o["ozet"], 500), json.dumps(bec, ensure_ascii=False), yil, _kes(o["egitim"], 160),
                       g[0].astype(np.float32).tobytes() if g is not None else None, cid))
            r = c.execute("select * from cv where id=?", (cid,)).fetchone()
    if not r["vektor"]:
        return
    v = np.frombuffer(r["vektor"], np.float32)
    ilan, iv = _ilanlar()
    if iv is not None and len(ilan):
        p = iv @ v
        ilan = [ilan[i] for i in np.argsort(-p)[:ILAN_N]]
    else:
        ilan = []
    F = M._index()
    fv, fk = M._vektor._yukle("firma", "firma.json")
    firma = []
    if fv is not None:
        for i in np.argsort(-(fv @ v.astype(np.float16)))[:60]:
            f = F.get(fk[i])
            if f and not f["risk"] and (f["yetenekler"] or len(f["aciklama"]) > 60):
                firma.append(f)
            if len(firma) == FIRMA_N:
                break
    iz = hashlib.sha1(json.dumps(["2"] + [[x["url"], x.get("aciklama")] for x in ilan] + [f["anahtar"] for f in firma], ensure_ascii=False).encode()).hexdigest()
    if iz == r["aday_iz"] and not zorla:
        with _db() as c:
            c.execute("update cv set tarandi=? where id=?", (time.time(), cid))
        return
    soru = ("ADAY:\n" + _cv_ozet_metni(r) + "\n\nİLANLAR:\n"
            + "\n\n".join(f"{i}. {x['baslik']} ({x.get('yer', '')}, {x.get('calisma', '')})\n{(x.get('aciklama') or '')[:900]}" for i, x in enumerate(ilan, 1))
            + "\n\nFİRMALAR (ilanı olmayabilir):\n"
            + "\n".join(f"{i}. {_firma_isi(f)}" for i, f in enumerate(firma, 1)))
    s = _sor("Sen bir işe alım uzmanısın. Adayı her ilan ve her firmayla karşılaştırıp 0-100 puan ver. İlanda istenen meslek, eğitim ve deneyim adayda yoksa "
             "puan 50'nin altında olsun; benzer kelime yetmez. " + _ASIL_KURAL +
             "neden: bir cümle. eksik: adayda olmayan şart, yoksa boş. oneriler: adaya en çok 4 kısa öneri; hangi belge, program ya da deneyimi eklerse bu "
             "işlere daha uygun olur. Adayda olmayan bir şeyi var gibi yazma.", soru, SEMA_ESLES)
    if not s:
        with _db() as c:
            c.execute("update cv set durum='bekliyor' where id=?", (cid,))
        return
    simdi, satir = time.time(), []
    for i, x in _puanlar(s["ilanlar"], len(ilan)).items():
        a = ilan[i]
        satir.append((cid, "ilan", a["url"], a["baslik"], a.get("firma") or "Firma adını gizlemiş", _ad_anahtar(a.get("firma") or ""), x["puan"], x["neden"], x["eksik"], simdi))
    for i, x in _puanlar(s["firmalar"], len(firma)).items():
        f = firma[i]
        satir.append((cid, "firma", f["anahtar"], "", f["ad"], f["anahtar"], round(x["puan"] * TAHMIN), x["neden"], x["eksik"], simdi))
    oner = [_kes(x, 200) for x in s["oneriler"] if _kes(x, 200)][:4] if isinstance(s["oneriler"], list) else []
    with _db() as c:
        if not c.execute("select 1 from cv where id=?", (cid,)).fetchone():
            return                  # deleted while the model was answering
        c.execute("delete from eslesme where cv_id=?", (cid,))
        c.executemany("insert or replace into eslesme values (?,?,?,?,?,?,?,?,?,?)", satir)
        c.execute("update cv set durum='hazir', oneriler=?, aday_iz=?, tarandi=? where id=?", (json.dumps(oner, ensure_ascii=False), iz, simdi, cid))


def _calistir(zorla: bool) -> None:
    try:
        while True:
            with _KILIT:
                if not _SIRA:
                    _TARA.update(calisiyor=False, adim="Tarama bitti.")
                    return
                cid = _SIRA.pop(0)
                _TARA["adim"] = f"{_TARA['biten'] + 1}. CV taranıyor ({_TARA['toplam']} CV)"
            try:
                _isle(cid, zorla)
            except Exception:
                traceback.print_exc()
            with _KILIT:
                _TARA["biten"] += 1
    except BaseException:
        with _KILIT:
            _TARA["calisiyor"] = False
        raise


def _siraya(idler: list[int], zorla: bool = False) -> None:
    with _KILIT:
        yeni = [i for i in idler if i not in _SIRA]
        _SIRA.extend(yeni)
        if _TARA["calisiyor"]:
            _TARA["toplam"] += len(yeni)
            return
        if not yeni:
            return
        _TARA.update(calisiyor=True, biten=0, toplam=len(yeni), adim="Başlıyor")
    threading.Thread(target=_calistir, args=(zorla,), daemon=True).start()


def gunluk(log=print, dur=lambda: False) -> str:
    """Zamanlanmış iş: yeni ilan geldiyse ya da yapay zekâ cevap verememişse CV'leri yeniden eşleştirir."""
    with _db() as c:
        idler = [r[0] for r in c.execute("select id from cv where ad!='' order by id")]
    for i, cid in enumerate(idler, 1):
        if dur():
            break
        try:
            _isle(cid)
        except Exception as e:
            log(f"CV {cid}: {type(e).__name__}")
    with _db() as c:
        n = c.execute("select count(distinct cv_id) from eslesme where puan>=?", (ESIK,)).fetchone()[0]
    return f"{len(idler)} CV tarandı, {n} tanesinin uygun işi var"


# ======================= firma için CV =======================
def _firmaya_uygun(ad: str, anahtar: str | None, aranan: str) -> dict:
    """Bir firma için en uygun CV'ler. Dönen satırlarda ad ve iletişim yoktur."""
    f = M._index().get(anahtar) if anahtar else None
    ilan = [x for x in M._ist_index().get(M._ist_anahtar(ad), []) if x.get("aktif")] if ad and M._ist_anahtar(ad) else []
    parca = []
    if aranan:
        parca.append("Aranan kişi: " + aranan)
    elif ilan:
        parca += [f"Açık ilan: {x['baslik']}. {(x.get('aciklama') or '')[:900]}" for x in ilan[:3]]
    if f:
        parca.append("Firmanın işi. " + _firma_isi(f))
    if not parca:
        raise HTTPException(400, "Bu firma için kayıtlı iş bilgisi yok. Aradığın kişiyi bir cümleyle yaz.")
    with _db() as c:
        l = [dict(r) for r in c.execute("select id, meslek, ozet, beceriler, deneyim, egitim, sehir, vektor from cv where meslek!='' and vektor is not null")]
    kaynak = "yazdığın arama" if aranan else f"{len(ilan)} açık ilan" if ilan else "firmanın yaptığı iş"
    tahmin = not aranan and not ilan
    if not l:
        return {"adaylar": [], "havuz": 0, "kaynak": kaynak, "ai": True, "tahmin": tahmin}
    g = M._vektor.gom([" ".join(parca)[:1500]], "belge")
    if g is None:
        raise HTTPException(503, "Arama şu an çalışmıyor, biraz sonra tekrar dene.")
    p = np.stack([np.frombuffer(r.pop("vektor"), np.float32) for r in l]) @ g[0]
    l = [l[i] for i in np.argsort(-p)[:CV_N]]
    s = _sor("Sen bir işe alım uzmanısın. Firmanın ihtiyacına göre her adaya 0-100 puan ver. Meslek uymuyorsa puan 50'nin altında olsun. " + ("" if aranan or ilan else _ASIL_KURAL) + "neden: bir cümle. "
             "eksik: adayda olmayan önemli şart, yoksa boş. Yalnız yazılanlara dayan.",
             "FİRMANIN İHTİYACI:\n" + "\n".join(parca) + "\n\nADAYLAR:\n" + "\n\n".join(f"{i}.\n{_cv_ozet_metni(r)}" for i, r in enumerate(l, 1)), SEMA_FIRMA, 1200)
    puan = _puanlar(s["adaylar"], len(l)) if s else {}
    out = []
    for i, r in enumerate(l):
        x = puan.get(i)
        if s and (not x or x["puan"] < 40):
            continue
        out.append({**r, "beceriler": json.loads(r["beceriler"]), "puan": round(x["puan"] * (TAHMIN if tahmin else 1)) if x else None, "neden": x["neden"] if x else "", "eksik": x["eksik"] if x else ""})
    out.sort(key=lambda x: -(x["puan"] or 0))
    return {"adaylar": out, "havuz": len(l), "kaynak": kaynak, "ai": bool(s), "tahmin": tahmin}


# ======================= panel uçları (yalnız yönetici) =======================
def _cv_nesne(r, es: list) -> dict:
    d = {k: r[k] for k in ("id", "ad", "eposta", "telefon", "sehir", "meslek", "ozet", "deneyim", "egitim", "dosya_ad", "durum", "riza_kim", "riza_z", "yukleyen",
                           "olusturma", "tarandi")}
    es = sorted((dict(e) for e in es), key=lambda e: (-(e["puan"] >= ESIK), e["tur"] != "ilan", -e["puan"]))
    uygun = [e for e in es if e["puan"] >= ESIK]
    return {**d, "beceriler": json.loads(r["beceriler"]), "oneriler": json.loads(r["oneriler"]), "eslesmeler": es, "uygun": len(uygun),
            "firmalar": list(dict.fromkeys(e["firma"] for e in uygun))}


@router.get("/api/panel/cv")
def cv_liste(u: dict = Depends(_admin)):
    with _db() as c:
        es: dict = {}
        for e in c.execute("select * from eslesme"):
            es.setdefault(e["cv_id"], []).append(e)
        l = [_cv_nesne(r, es.get(r["id"], [])) for r in c.execute("select * from cv order by id desc")]
        ist = [dict(r) for r in c.execute("select i.*, c.ad, c.meslek, c.telefon, c.eposta from istek i join cv c on c.id=i.cv_id order by i.durum desc, i.id desc")]
    firmalar = M._index()
    for cv in l:
        for eslesme in cv["eslesmeler"]:
            eslesme["logo"] = firmalar.get(eslesme.get("anahtar"), {}).get("logo", "")
    l.sort(key=lambda x: (x["uygun"] == 0, -x["id"]))
    return {"cvler": l, "istekler": ist, "tarama": dict(_TARA), "esik": ESIK, "acik_ilan": len(_ilanlar()[0])}


@router.get("/api/panel/cv/durum")
def cv_durum(u: dict = Depends(_admin)):
    return dict(_TARA)


@router.post("/api/panel/cv", dependencies=_O)
async def cv_yukle(riza: str = Form(""), dosyalar: list[UploadFile] = File(...), u: dict = Depends(_admin)):
    if riza != "1":
        raise HTTPException(400, "Adayların açık rızası olmadan CV yüklenemez. Rıza kutusunu işaretle.")
    if len(dosyalar) > DOSYA_N:
        raise HTTPException(400, f"Bir seferde en çok {DOSYA_N} CV yüklenebilir.")
    sonuc, idler = [], []
    for d in dosyalar:
        ad = os.path.basename((d.filename or "cv").replace("\\", "/"))[:120]
        try:
            ham = await d.read(M.CV_MAX + 1)
            cid = await run_in_threadpool(_kaydet, ad, ham, u["ad"])
            idler.append(cid)
            sonuc.append({"dosya": ad, "id": cid})
        except HTTPException as e:
            sonuc.append({"dosya": ad, "hata": e.detail})
    _siraya(idler)
    return {"sonuc": sonuc, "yuklenen": len(idler)}


def _kaydet(ad: str, ham: bytes, kim: str) -> int:
    if len(ham) > M.CV_MAX:
        raise HTTPException(413, "CV en çok 6 MB olabilir.")
    ozut = hashlib.sha256(ham).hexdigest()
    with _db() as c:
        if c.execute("select 1 from cv where ozut=?", (ozut,)).fetchone():
            raise HTTPException(409, "Bu CV havuzda zaten var.")
    metin = M._cv_metin(ad, ham)
    if len(metin) < 150:
        raise HTTPException(422, "CV'den yeterli metin okunamadı.")
    uz = ad.rsplit(".", 1)[-1].lower() if "." in ad else "pdf"
    yol = _klasor() / f"{uuid.uuid4().hex}.{uz if uz in ('pdf', 'docx', 'txt', 'md', 'png', 'jpg', 'jpeg', 'webp') else 'pdf'}"
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(ham)
    e, t = _EPOSTA.search(metin), _TEL.search(metin)
    kisi, simdi = _ad_bul(metin), time.time()
    sehir = next((s for s in _SEHIR if re.search(rf"\b{s}\b", metin, re.I)), "")
    try:
        with _db() as c:
            return c.execute("insert into cv(ad, eposta, telefon, sehir, metin, dosya, dosya_ad, ozut, durum, riza_kim, riza_z, yukleyen, olusturma) "
                             "values (?,?,?,?,?,?,?,?,?,?,?,?,?)", (kisi, e[0] if e else "", " ".join(t[0].split()) if t else "", sehir, metin, yol.name, ad, ozut,
                                                                   "yeni" if kisi else "ad_gerekli", kim, simdi, kim, simdi)).lastrowid
    except sqlite3.IntegrityError:
        yol.unlink(missing_ok=True)
        raise HTTPException(409, "Bu CV havuzda zaten var.")


@router.post("/api/panel/cv/tara", dependencies=_O)
def cv_tara(id: int = Form(0), u: dict = Depends(_admin)):
    with _db() as c:
        idler = [r[0] for r in c.execute("select id from cv where ad!=''" + (" and id=?" if id else ""), (id,) if id else ())]
    if not idler:
        raise HTTPException(400, "Taranacak CV yok.")
    _siraya(idler, zorla=True)
    return dict(_TARA)


@router.post("/api/panel/cv/ara", dependencies=_O)
def cv_firma_ara(anahtar: str = Form(""), firma: str = Form(""), aranan: str = Form(""), u: dict = Depends(_admin)):
    """Yönetici: herhangi bir firma için (OSTİM'de olmasa da) CV bulur. Adları yalnız burada eklenir."""
    ad = M._index()[anahtar]["ad"] if anahtar in M._index() else _kes(firma, 160)
    r = _firmaya_uygun(ad, anahtar or _ad_anahtar(ad), _kes(aranan, 500))
    with _db() as c:
        kisi = {x["id"]: x for x in c.execute("select id, ad, telefon, eposta from cv")}
    for a in r["adaylar"]:
        k = kisi.get(a["id"])
        if k:
            a.update(ad=k["ad"], telefon=k["telefon"], eposta=k["eposta"])
    return r


@router.post("/api/panel/cv/istek/{iid}", dependencies=_O)
def cv_istek_durum(iid: int, durum: str = Form(""), u: dict = Depends(_admin)):
    if durum not in ("yeni", "gorusuldu"):
        raise HTTPException(400, "Geçersiz durum.")
    with _db() as c:
        if not c.execute("update istek set durum=? where id=?", (durum, iid)).rowcount:
            raise HTTPException(404, "İstek bulunamadı.")
    return {"ok": True}


@router.post("/api/panel/cv/{cid}/bilgi", dependencies=_O)
def cv_bilgi(cid: int, ad: str = Form(""), telefon: str = Form(""), eposta: str = Form(""), sehir: str = Form(""), u: dict = Depends(_admin)):
    ad = _kes(ad, 80)
    if len(ad) < 3:
        raise HTTPException(400, "Adayın adını yaz.")
    with _db() as c:
        r = c.execute("select durum from cv where id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "CV bulunamadı.")
        c.execute("update cv set ad=?, telefon=?, eposta=?, sehir=?, durum=case when durum='ad_gerekli' then 'yeni' else durum end where id=?",
                  (ad, _kes(telefon, 30), _kes(eposta, 120), _kes(sehir, 60), cid))
    if r["durum"] == "ad_gerekli":
        _siraya([cid])
    return {"ok": True}


@router.post("/api/panel/cv/{cid}/sil", dependencies=_O)
def cv_sil(cid: int, u: dict = Depends(_admin)):
    with _db() as c:
        r = c.execute("select dosya from cv where id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "CV bulunamadı.")
        c.execute("pragma secure_delete=on")
        c.execute("delete from cv where id=?", (cid,))
    (_klasor() / r["dosya"]).unlink(missing_ok=True)
    return {"ok": True}


@router.get("/api/panel/cv/{cid}/dosya")
def cv_dosya(cid: int, u: dict = Depends(_admin)):
    with _db() as c:
        r = c.execute("select dosya, dosya_ad from cv where id=?", (cid,)).fetchone()
    if not r or not (_klasor() / r["dosya"]).is_file():
        raise HTTPException(404, "CV bulunamadı.")
    return FileResponse(_klasor() / r["dosya"], filename=r["dosya_ad"], headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


# ======================= firma portalı =======================
SAATLIK = 12
_HIZ: dict = {}


@router.post("/api/portal/cv-bul", dependencies=_O)
def portal_cv_bul(aranan: str = Form(""), k: dict = Depends(Y.portal_firma)):
    an, simdi = k["firma_anahtar"], time.time()
    son = [z for z in _HIZ.get(an, []) if simdi - z < 3600]
    if len(son) >= SAATLIK:
        raise HTTPException(429, "Bu saat içinde çok arama yaptınız. Biraz sonra tekrar deneyin.")
    _HIZ[an] = son + [simdi]
    r = _firmaya_uygun(k["unvan"], an, _kes(aranan, 500))
    with _db() as c:
        istenen = {x[0] for x in c.execute("select cv_id from istek where firma_anahtar=?", (an,))}
    for a in r["adaylar"]:
        a["istendi"] = a["id"] in istenen
        a.pop("sehir", None)
    r.pop("havuz")
    return r


@router.post("/api/portal/cv-iste", dependencies=_O)
def portal_cv_iste(id: int = Form(...), k: dict = Depends(Y.portal_firma)):
    with _db() as c:
        r = c.execute("select meslek from cv where id=? and meslek!=''", (id,)).fetchone()
        if not r:
            raise HTTPException(404, "Aday bulunamadı.")
        yeni = c.execute("insert or ignore into istek(cv_id, firma_anahtar, firma_ad, zaman) values (?,?,?,?)",
                         (id, k["firma_anahtar"], k["unvan"], time.time())).rowcount
    if yeni:
        try:
            B.bildir("ostim", "cv", "Bir firma adayla görüşmek istiyor", f"{k['unvan']}, {r['meslek']} adayı (CV {id}).", None, "#cv")
        except Exception:
            traceback.print_exc()
    return {"ok": True}
