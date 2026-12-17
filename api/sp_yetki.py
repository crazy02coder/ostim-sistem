"""Sipariş portalı: portal oturumu (çerez), Kim, yetki bağımlılıkları, Origin denetimi, hız sınırı,
portal hesapları (müşteri kaydı, giriş, şifre, firma hesabı) ve profil.

Portal hesapları panel kullanıcı tablosuna hiç girmez; panel yetkisi main'deki panel_auth/admin_auth ile alınır.
"""
import hashlib
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response

import sp_is as I
import sp_veri as V

CEREZ = "ostim_portal"
OTURUM_SN = 30 * 86400
KULLANICI_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
TELEFON_RE = re.compile(r"[0-9+()\s-]{7,20}")
VERGI_RE = re.compile(r"\d{10,11}")
PROFIL_ALAN = ("urunler", "malzemeler", "kapasite", "sorumlu_ad", "sorumlu_telefon", "sorumlu_eposta")
_HESAP_SQL = ("select id, firma_anahtar, firma_ad, kullanici_adi, aktif, son_giris, sifre_degismeli, olusturma, olusturan "
              "from firma_hesap")

# ---------------- hız sınırı (bellekte) ----------------
HIZ = {"giris_ip": (8, 600), "giris_hesap": (8, 600), "kayit": (5, 3600), "mesaj": (20, 60), "foto": (30, 600)}   # tür -> (sınır, sn)
_iz: dict[str, dict[str, list[float]]] = {t: {} for t in HIZ}
_iz_kilit = threading.Lock()


def test_sifirla() -> None:
    with _iz_kilit:
        for d in _iz.values():
            d.clear()


def _taze(tur: str, anahtar: str, simdi: float) -> list[float]:
    ls = [t for t in _iz[tur].get(anahtar, ()) if simdi - t < HIZ[tur][1]]
    if ls:
        _iz[tur][anahtar] = ls
    else:
        _iz[tur].pop(anahtar, None)
    return ls


def hiz_dolu(tur: str, anahtar: str) -> bool:
    with _iz_kilit:
        return len(_taze(tur, anahtar, time.time())) >= HIZ[tur][0]


def hiz_say(tur: str, anahtar: str) -> None:
    with _iz_kilit:
        simdi = time.time()
        _iz[tur][anahtar] = _taze(tur, anahtar, simdi) + [simdi]


def hiz_temizle(tur: str, anahtar: str) -> None:
    with _iz_kilit:
        _iz[tur].pop(anahtar, None)


def hiz_harca(tur: str, anahtar: str, mesaj: str) -> None:
    """Sınır doluysa 429; değilse bir hak harcar."""
    with _iz_kilit:
        simdi = time.time()
        ls = _taze(tur, anahtar, simdi)
        if len(ls) >= HIZ[tur][0]:
            raise HTTPException(429, mesaj)
        _iz[tur][anahtar] = ls + [simdi]


# ---------------- oturum ve Kim ----------------
def _ozet(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def _token(request: Request | None) -> str:
    tok = request.cookies.get(CEREZ, "") if request is not None else ""
    return tok if 20 <= len(tok) <= 128 else ""


def oturum_ac(c, tur: str, kimlik: int, request: Request, response: Response) -> None:
    tok, simdi = secrets.token_urlsafe(32), V.simdi()
    c.execute("delete from oturum where bitis<?", (simdi,))
    if _token(request):
        c.execute("delete from oturum where token_ozet=?", (_ozet(_token(request)),))
    c.execute("insert into oturum(token_ozet, tur, kimlik, olusturma, bitis) values (?,?,?,?,?)",
              (_ozet(tok), tur, kimlik, simdi, simdi + OTURUM_SN))
    response.set_cookie(CEREZ, tok, max_age=OTURUM_SN, httponly=True, secure=request.url.scheme == "https",
                        samesite="lax", path="/")


def oturum_kapat(request: Request, response: Response) -> None:
    if _token(request):
        with V.baglan() as c:
            c.execute("delete from oturum where token_ozet=?", (_ozet(_token(request)),))
    response.delete_cookie(CEREZ, path="/")


def kim_getir(c, tur: str, kimlik: int) -> dict | None:
    """Kim; kapalı hesapta (aktif=0) None."""
    if tur == "musteri":
        r = c.execute("select id, unvan, ad, soyad, eposta, telefon, sifre_degismeli from musteri where id=? and aktif=1", (kimlik,)).fetchone()
        if not r:
            return None
        return {"tur": "musteri", "id": r["id"], "ad": f"{r['ad']} {r['soyad']}", "unvan": r["unvan"],
                "eposta": r["eposta"], "telefon": r["telefon"], "firma_anahtar": "", "firma_ad": "", "kullanici_adi": "",
                "sifre_degismeli": bool(r["sifre_degismeli"]), "alici": f"musteri:{r['id']}"}
    if tur == "firma":
        r = c.execute("select h.id, h.firma_anahtar, h.firma_ad, h.kullanici_adi, h.sifre_degismeli, "
                      "coalesce(p.sorumlu_eposta,'') eposta, coalesce(p.sorumlu_telefon,'') telefon from firma_hesap h "
                      "left join firma_profil p on p.firma_anahtar=h.firma_anahtar where h.id=? and h.aktif=1",
                      (kimlik,)).fetchone()
        if not r:
            return None
        return {"tur": "firma", "id": r["id"], "ad": r["firma_ad"], "unvan": r["firma_ad"], "eposta": r["eposta"],
                "telefon": r["telefon"], "firma_anahtar": r["firma_anahtar"], "firma_ad": r["firma_ad"],
                "kullanici_adi": r["kullanici_adi"], "sifre_degismeli": bool(r["sifre_degismeli"]),
                "alici": f"firma:{r['firma_anahtar']}"}
    return None


def kim(request: Request) -> dict | None:
    tok = _token(request)
    if not tok:
        return None
    with V.baglan() as c:
        o = c.execute("select tur, kimlik from oturum where token_ozet=? and bitis>?", (_ozet(tok), V.simdi())).fetchone()
        return kim_getir(c, o["tur"], o["kimlik"]) if o else None


# ---------------- bağımlılıklar ----------------
def portal_kim(request: Request) -> dict:
    k = kim(request)
    if not k:
        raise HTTPException(401, {"kod": "giris", "mesaj": "Oturumun kapandı. Yeniden giriş yap."})
    V.taban_kaydet(request)
    return k


def portal_tam(k: dict = Depends(portal_kim)) -> dict:
    if k["sifre_degismeli"]:
        raise HTTPException(403, {"kod": "sifre_degis", "mesaj": "Devam etmeden önce şifreni değiştir."})
    return k


def portal_firma(k: dict = Depends(portal_tam)) -> dict:
    if k["tur"] != "firma":
        raise I.bulunamadi()
    return k


def panel(request: Request) -> dict:
    """Panel kullanıcısı (main.panel_auth; M çağrı anında okunur)."""
    u = V.M.panel_auth(request)
    V.taban_kaydet(request)
    return u


def admin(request: Request) -> dict:
    return V.M.admin_auth(panel(request))


def origin_denetle(request: Request) -> None:
    """Durum değiştiren isteklerde Origin varsa isteğin kendi kökü olmalı (CSRF'e karşı)."""
    o = request.headers.get("origin")
    if o is None:
        return
    p = urlsplit(o.strip())
    host = request.headers.get("host", request.url.netloc).lower()
    semalar = {request.url.scheme, request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()} - {""}
    if not p.netloc or p.netloc.lower() != host or p.scheme.lower() not in semalar:
        raise HTTPException(403, "İstek başka bir adresten geldiği için engellendi.")


# ---------------- alan doğrulama ----------------
def ad_dogrula(s, mesaj: str) -> str:
    t = I.tek_satir(s)
    if not V.M.AD_RE.fullmatch(t):
        raise HTTPException(400, mesaj)
    return t


def eposta_dogrula(s, mesaj: str = "Geçerli bir e-posta adresi yaz.") -> str:
    t = str(s or "").strip().lower()
    if len(t) > 120 or not V.M.EPOSTA_RE.fullmatch(t):
        raise HTTPException(400, mesaj)
    return t


def telefon_dogrula(s, mesaj: str = "Telefonu yaz: yalnız rakam, boşluk, +, (, ) ve - (en az 7 rakam).") -> str:
    t = I.tek_satir(s)
    if not TELEFON_RE.fullmatch(t) or sum(ch.isdigit() for ch in t) < 7:
        raise HTTPException(400, mesaj)
    return t


def vergi_dogrula(s) -> str:
    t = re.sub(r"\s", "", str(s or ""))
    if t and not VERGI_RE.fullmatch(t):
        raise HTTPException(400, "Vergi numarası 10 ya da 11 rakam olmalı (boş da bırakabilirsin).")
    return t


def sifre_dogrula(s) -> str:
    s = str(s or "")
    if not 8 <= len(s) <= 128:
        raise HTTPException(400, "Şifre 8-128 karakter olmalı.")
    return s


def kullanici_dogrula(s) -> str:
    t = str(s or "").strip().lower()
    if not KULLANICI_RE.fullmatch(t):
        raise HTTPException(400, "Kullanıcı adı 3-32 karakter olmalı: küçük harf, rakam, nokta, alt çizgi ya da tire; "
                                 "harf ya da rakamla başlar.")
    return t


def musteri_alanlari(alanlar: dict) -> dict:
    """Verilen müşteri alanlarını doğrular (kayıt ve profil)."""
    kural = {
        "unvan": lambda v: I.metin(v, 2, 160, "Şirket unvanını yaz (2-160 harf)."),
        "vergi_no": vergi_dogrula,
        "ad": lambda v: ad_dogrula(v, "Adını yaz (2-40 harf)."),
        "soyad": lambda v: ad_dogrula(v, "Soyadını yaz (2-40 harf)."),
        "telefon": telefon_dogrula,
        "adres": lambda v: I.metin(v, 5, 300, "Adresi yaz (5-300 harf)."),
    }
    return {k: kural[k](v) for k, v in alanlar.items() if k in kural}


# ---------------- müşteri kaydı, giriş, şifre ----------------
def kayit(request: Request, response: Response, alanlar: dict, eposta, sifre, kvkk) -> dict:
    ip = V.M._ip(request)
    if hiz_dolu("kayit", ip):
        raise HTTPException(429, "Bu bağlantıdan kısa sürede çok hesap açıldı. Bir saat sonra tekrar dene.")
    a = musteri_alanlari({k: alanlar.get(k) for k in ("unvan", "vergi_no", "ad", "soyad", "telefon", "adres")})
    eposta = eposta_dogrula(eposta)
    sifre = sifre_dogrula(sifre)
    if not I.evet(kvkk):
        raise HTTPException(400, "Devam etmek için aydınlatma metnini onayla.")
    sifre_h, simdi = V.M._hash(sifre), V.simdi()
    try:
        with V.baglan() as c:
            if c.execute("select 1 from musteri where eposta=?", (eposta,)).fetchone():
                raise HTTPException(409, "Bu e-postayla açılmış bir hesap var. Giriş yap.")
            mid = c.execute("insert into musteri(unvan, vergi_no, ad, soyad, eposta, telefon, adres, sifre, kvkk_zaman, "
                            "kvkk_surum, olusturma, son_giris, aktif) values (?,?,?,?,?,?,?,?,?,?,?,?,1)",
                            (a["unvan"], a["vergi_no"], a["ad"], a["soyad"], eposta, a["telefon"], a["adres"], sifre_h,
                             simdi, V.KVKK_SURUM, simdi, simdi)).lastrowid
            oturum_ac(c, "musteri", mid, request, response)
            ben = kim_getir(c, "musteri", mid)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Bu e-postayla açılmış bir hesap var. Giriş yap.")
    hiz_say("kayit", ip)
    return ben


def giris(request: Request, response: Response, tur, kimlik, sifre) -> dict:
    tur = str(tur or "").strip()
    if tur not in ("musteri", "firma"):
        raise HTTPException(400, "Giriş türünü seç: müşteri ya da firma.")
    kimlik, sifre = str(kimlik or "").strip().lower(), str(sifre or "")
    ip, hesap = V.M._ip(request), f"{tur}:{kimlik}"
    if hiz_dolu("giris_ip", ip) or hiz_dolu("giris_hesap", hesap):
        raise HTTPException(429, "Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.")
    tablo, alan = ("musteri", "eposta") if tur == "musteri" else ("firma_hesap", "kullanici_adi")
    with V.baglan() as c:
        r = c.execute(f"select id, sifre, aktif from {tablo} where {alan}=?", (kimlik,)).fetchone()
        if r:
            dogru = V.M._dogru(sifre, r["sifre"])
        else:
            V.M._hash(sifre)          # olmayan hesapta da aynı süre: yanıt süresinden hesabın varlığı anlaşılmasın
            dogru = False
        if not dogru:
            hiz_say("giris_ip", ip)
            hiz_say("giris_hesap", hesap)
            raise HTTPException(400, "E-posta ya da şifre yanlış." if tur == "musteri" else "Kullanıcı adı ya da şifre yanlış.")
        if not r["aktif"]:
            raise HTTPException(403, "Hesabın kapalı. OSTİM ile iletişime geç.")
        hiz_temizle("giris_hesap", hesap)
        c.execute(f"update {tablo} set son_giris=? where id=?", (V.simdi(), r["id"]))
        oturum_ac(c, tur, r["id"], request, response)
        return kim_getir(c, tur, r["id"])


def sifre_degistir(request: Request, k: dict, eski, yeni) -> dict:
    """Şifreyi değiştirir, firmada 'ilk girişte değiştir' işaretini kaldırır, diğer oturumları kapatır."""
    yeni = sifre_dogrula(yeni)
    anahtar = f"sifre:{k['alici']}"
    if hiz_dolu("giris_hesap", anahtar):
        raise HTTPException(429, "Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.")
    tablo = "musteri" if k["tur"] == "musteri" else "firma_hesap"
    with V.baglan() as c:
        r = c.execute(f"select sifre from {tablo} where id=?", (k["id"],)).fetchone()
        if not r or not V.M._dogru(str(eski or ""), r["sifre"]):
            hiz_say("giris_hesap", anahtar)
            raise HTTPException(400, "Mevcut şifre yanlış.")
        if str(eski) == yeni:
            raise HTTPException(400, "Yeni şifre eskisiyle aynı olamaz.")
        c.execute(f"update {tablo} set sifre=?, sifre_degismeli=0 where id=?",
                  (V.M._hash(yeni), k["id"]))
        c.execute("delete from oturum where tur=? and kimlik=? and token_ozet!=?",
                  (k["tur"], k["id"], _ozet(_token(request))))
        return kim_getir(c, k["tur"], k["id"])


# ---------------- firma hesapları (panel, admin) ----------------
_GENEL_KELIME = {"ltd", "sti", "san", "tic", "ve", "as", "a", "s", "sanayi", "ticaret", "limited", "sirketi", "anonim",
                 "ith", "ihr", "ithalat", "ihracat", "paz", "pazarlama", "insaat", "muh", "muhendislik", "ltdsti"}


def hesap_nesne(r) -> dict:
    return {"firma_anahtar": r["firma_anahtar"], "firma_ad": r["firma_ad"], "kullanici_adi": r["kullanici_adi"],
            "aktif": bool(r["aktif"]), "son_giris": r["son_giris"], "sifre_degismeli": bool(r["sifre_degismeli"]),
            "olusturma": r["olusturma"], "olusturan": r["olusturan"]}


def profil_nesne(r) -> dict:
    return {**{a: r[a] for a in PROFIL_ALAN}, "guncelleme": r["guncelleme"]}


def kullanici_oner(c, ad: str) -> str:
    kelimeler = [w for w in V.katla(ad).split() if w not in _GENEL_KELIME]
    taban = ".".join(kelimeler[:2])[:24].strip(".") or "firma"
    if len(taban) < 3:
        taban = f"{taban}.firma"
    aday, i = taban, 2
    while c.execute("select 1 from firma_hesap where kullanici_adi=?", (aday,)).fetchone():
        aday, i = f"{taban}{i}", i + 1
    return aday


def firma_hesaplari() -> list[dict]:
    with V.baglan() as c:
        return [hesap_nesne(r) for r in c.execute(_HESAP_SQL + " order by firma_ad")]


def firma_hesap_bilgi(anahtar) -> dict:
    anahtar = I.tek_satir(anahtar)
    f = V.M._index().get(anahtar)
    with V.baglan() as c:
        h = c.execute(_HESAP_SQL + " where firma_anahtar=?", (anahtar,)).fetchone()
        if not f and not h:
            raise HTTPException(404, "Firma bulunamadı.")
        p = c.execute("select * from firma_profil where firma_anahtar=?", (anahtar,)).fetchone()
        oneri = h["kullanici_adi"] if h else kullanici_oner(c, f["ad"])
    return {"hesap": hesap_nesne(h) if h else None, "firma_ad": f["ad"] if f else h["firma_ad"],
            "oneri_kullanici": oneri, "profil": profil_nesne(p) if p else None, "portal_url": V.taban_url()}


def _profil_doldur(c, anahtar: str, f: dict) -> None:
    """Profil boşsa firma dizinindeki bilgiyle doldurulur; firma sonra düzeltir."""
    p = c.execute("select * from firma_profil where firma_anahtar=?", (anahtar,)).fetchone()
    if p and any((p[a] or "").strip() for a in PROFIL_ALAN):
        return
    eposta = (f.get("eposta") or "").strip().lower()
    if len(eposta) > 120 or not V.M.EPOSTA_RE.fullmatch(eposta):
        eposta = ""
    c.execute("insert into firma_profil(firma_anahtar, urunler, sorumlu_telefon, sorumlu_eposta) values (?,?,?,?) "
              "on conflict(firma_anahtar) do update set urunler=excluded.urunler, sorumlu_telefon=excluded.sorumlu_telefon, "
              "sorumlu_eposta=excluded.sorumlu_eposta",
              (anahtar, ", ".join(f.get("yetenekler") or []), (f.get("telefon") or "")[:40], eposta))


def firma_hesap_ac(anahtar, kullanici_adi, sifre, olusturan: str) -> dict:
    anahtar = I.tek_satir(anahtar)
    f = V.M._index().get(anahtar)
    if not f:
        raise HTTPException(404, "Firma bulunamadı.")
    kullanici_adi = kullanici_dogrula(kullanici_adi)
    sifre_h = V.M._hash(sifre_dogrula(sifre))
    try:
        with V.baglan() as c:
            if c.execute("select 1 from firma_hesap where firma_anahtar=?", (anahtar,)).fetchone():
                raise HTTPException(409, "Bu firmanın panel hesabı zaten var.")
            if c.execute("select 1 from firma_hesap where kullanici_adi=?", (kullanici_adi,)).fetchone():
                raise HTTPException(409, "Bu kullanıcı adı başka bir firmada kullanılıyor.")
            c.execute("insert into firma_hesap(firma_anahtar, firma_ad, kullanici_adi, sifre, sifre_degismeli, olusturan, "
                      "olusturma, aktif) values (?,?,?,?,1,?,?,1)",
                      (anahtar, f["ad"], kullanici_adi, sifre_h, olusturan, V.simdi()))
            _profil_doldur(c, anahtar, f)
            return hesap_nesne(c.execute(_HESAP_SQL + " where firma_anahtar=?", (anahtar,)).fetchone())
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Bu firma ya da kullanıcı adı için hesap zaten var.")


def _hesap_guncelle(anahtar, sql: str, degerler: tuple, oturum_sil: bool) -> dict:
    with V.baglan() as c:
        h = c.execute("select id from firma_hesap where firma_anahtar=?", (I.tek_satir(anahtar),)).fetchone()
        if not h:
            raise HTTPException(404, "Bu firmanın panel hesabı yok.")
        c.execute(sql, (*degerler, h["id"]))
        if oturum_sil:
            c.execute("delete from oturum where tur='firma' and kimlik=?", (h["id"],))
        return hesap_nesne(c.execute(_HESAP_SQL + " where id=?", (h["id"],)).fetchone())


def firma_hesap_sifirla(anahtar, sifre) -> dict:
    """Yeni ilk şifre; ilk girişte değiştirme zorunlu olur, açık oturumlar kapanır."""
    sifre_h = V.M._hash(sifre_dogrula(sifre))
    return _hesap_guncelle(anahtar, "update firma_hesap set sifre=?, sifre_degismeli=1 where id=?", (sifre_h,), True)


def firma_hesap_durum(anahtar, aktif: bool) -> dict:
    return _hesap_guncelle(anahtar, "update firma_hesap set aktif=? where id=?", (1 if aktif else 0,), not aktif)


# ---------------- profil (portal) ----------------
def profil(k: dict) -> dict:
    with V.baglan() as c:
        if k["tur"] == "musteri":
            m = c.execute("select unvan, vergi_no, ad, soyad, eposta, telefon, adres from musteri where id=?",
                          (k["id"],)).fetchone()
            return {"tur": "musteri", **dict(m)}
        h = c.execute("select firma_anahtar, firma_ad, kullanici_adi from firma_hesap where id=?", (k["id"],)).fetchone()
        p = V.satir(c.execute("select * from firma_profil where firma_anahtar=?", (h["firma_anahtar"],)).fetchone()) or {}
    f = V.M._index().get(h["firma_anahtar"]) or {}
    return {"tur": "firma", "firma_ad": h["firma_ad"], "kullanici_adi": h["kullanici_adi"],
            **{a: p.get(a) or "" for a in PROFIL_ALAN}, "cep": p.get("cep") or "", "guncelleme": p.get("guncelleme"),
            "bizdeki": {"yetenekler": list(f.get("yetenekler") or []), "sertifikalar": list(f.get("sertifikalar") or []),
                        "web": f.get("web") or "", "telefon": f.get("telefon") or "", "eposta": f.get("eposta") or "",
                        "adres": f.get("adres") or ""}}


def cep_dogrula(v) -> str:
    """WhatsApp için cep telefonu (05xx...)."""
    import whatsapp
    n = whatsapp.numara(v)
    if not n.startswith("905") or len(n) != 12:
        raise HTTPException(400, "Cep telefonunu 05xx xxx xx xx biçiminde yaz.")
    return I.tek_satir(v)


def _firma_profil_alanlari(alanlar: dict) -> dict:
    out = {}
    for a in ("urunler", "malzemeler", "kapasite"):
        if a in alanlar:
            out[a] = I.metin(alanlar[a], 0, 2000, "Ürünler, malzemeler ve kapasite en çok 2000 harf olmalı.", cok=True)
    for a, dogrula in (("sorumlu_ad", lambda v: ad_dogrula(v, "Sorumlu kişinin adını yaz (2-40 harf).")),
                       ("sorumlu_telefon", telefon_dogrula), ("cep", cep_dogrula), ("sorumlu_eposta", eposta_dogrula)):
        if a in alanlar:
            out[a] = dogrula(alanlar[a]) if I.tek_satir(alanlar[a]) else ""
    return out


def profil_kaydet(k: dict, alanlar: dict) -> dict:
    """Yalnız gönderilen alanlar değişir. Müşteride e-posta değişmez."""
    with V.baglan() as c:
        if k["tur"] == "musteri":
            a = musteri_alanlari(alanlar)
            if a:
                c.execute(f"update musteri set {', '.join(f'{x}=?' for x in a)} where id=?", (*a.values(), k["id"]))
        else:
            a = _firma_profil_alanlari(alanlar)
            c.execute("insert into firma_profil(firma_anahtar, guncelleme) values (?,?) "
                      "on conflict(firma_anahtar) do update set guncelleme=excluded.guncelleme",
                      (k["firma_anahtar"], V.simdi()))
            if a:
                c.execute(f"update firma_profil set {', '.join(f'{x}=?' for x in a)} where firma_anahtar=?",
                          (*a.values(), k["firma_anahtar"]))
    return profil(k)
