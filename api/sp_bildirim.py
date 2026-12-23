"""Sipariş portalı: canlı akış (SSE), bildirim kayıtları, e-posta kuyruğu, yönetici WhatsApp bildirimi, zamanlı uyarılar.

Yayın bellek içidir (tek uvicorn süreci): alıcı -> abone kuyrukları. Alıcılar: 'ostim' (tüm panel kullanıcıları),
'musteri:<id>', 'firma:<anahtar>'. bildir, olay, eposta_kuyrukla, wa_bildir ve yenile_proje kendi bağlantılarını açar;
iş işlemi commit edildikten sonra çağrılır. Müşteriye giden metinde firma adı, firmaya gidende müşteri ve bütçe yoktur.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import smtplib
import ssl
import threading
import time
from datetime import date, datetime
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import escape as _kac
from urllib.parse import urlencode

from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

import sp_veri as V

log = logging.getLogger("sp_bildirim")

AKIS_SN = 25                  # SSE akışı bu kadar sonra kapanır; istemci retry ile yeniden bağlanır
PING_SN = 15
KUYRUK_SINIR = 256
UYARI_SN = 600                # zamanlı uyarı taraması aralığı
GUNLUK_SINIR = 150            # İstanbul günü başına e-posta
DENEME = 3
WA_SAAT_SINIR = 30
WA_DIS_SAAT_SINIR = 30       # müşteri/firma numaralarına saatlik toplam
WA_DIS_ARALIK = 60           # aynı numaraya en az bu kadar saniye arayla; sonraki mesaj sırada bekler
WA_DIS_BEKLE = 6             # iki mesaj arası
KIRMIZI = "#E31D1A"

LOOP = None                   # uvicorn olay döngüsü (loop_yakala ve akış saklar)
_ABONE: dict[str, list] = {}  # alıcı -> [(döngü, kuyruk, başlangıç)]
_ABONE_KILIT = threading.Lock()
_ISLER: dict[str, threading.Thread] = {}
_IS_KILIT = threading.Lock()
_EPOSTA_UYAN = threading.Event()
_SMTP_KILIT = threading.Lock()
_ERTELE: dict[int, float] = {}            # e-posta id -> sonraki deneme (monotonic)
_BEKLE = {"sifre": "", "bitis": 0.0}      # Gmail girişi reddedilince aynı şifre bir süre denenmez
_WA_ZAMAN: list[float] = []
_WA_KILIT = threading.Lock()
_GOREVLER: set = set()
_WA_UYAN = threading.Event()


def test_sifirla() -> None:
    global LOOP
    LOOP = None
    with _ABONE_KILIT:
        _ABONE.clear()
    with _WA_KILIT:
        _WA_ZAMAN.clear()
    _ERTELE.clear()
    _BEKLE.update(sifre="", bitis=0.0)


def baslat() -> None:
    """siparis.kur çağırır. Zamanlı uyarı iş parçacığı bir kez başlar; e-posta göndericisi ilk kuyruklamada."""
    if os.environ.get("OSTIM_PORTAL_UYARI", "1") != "0":
        _is_baslat("uyari", _uyari_dongu)


def loop_yakala() -> None:
    global LOOP
    try:
        LOOP = asyncio.get_running_loop()
    except RuntimeError:
        pass


def _is_baslat(ad: str, hedef) -> None:
    with _IS_KILIT:
        t = _ISLER.get(ad)
        if t is not None and t.is_alive():
            return
        t = _ISLER[ad] = threading.Thread(target=hedef, name=f"sp-{ad}", daemon=True)
        t.start()


def _dongu():
    """Olay döngüsü dışından (iş parçacığı) WhatsApp göndermek için döngü; senkron uçlarda anyio'dan bulunur."""
    global LOOP
    if LOOP is not None and LOOP.is_running():
        return LOOP
    try:
        from anyio.from_thread import run_sync
        LOOP = run_sync(asyncio.get_running_loop)
        return LOOP
    except Exception:
        return None


# ---------------- yardımcılar ----------------
def _kisa(s, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _tam(x, vars: int = 0) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return vars


def _sozluk(x) -> dict:
    return dict(x) if x else {}


def _birlestir(*parcalar) -> str:
    return " · ".join(str(p) for p in parcalar if p)


def _ad(p: dict) -> str:
    """'OST-2026-0005 EPDM conta': bildirim ve e-postalarda proje adı."""
    return " ".join(str(x) for x in (p.get("kod"), p.get("baslik")) if x) or "Proje"


def _panel_link(proje_id, kanal: str = "") -> str:
    if not proje_id:
        return "#projeler"
    q = {"id": proje_id}
    if kanal:
        q.update(s="mesajlar", k=kanal)
    return "#projeler?" + urlencode(q)


def _url(link: str, panel: bool = False) -> str:
    taban = V.taban_url()
    if not taban.startswith(("https://", "http://")):
        return ""
    return taban + ("/panel" if panel else "/portal") + (link or "")


def _sahip_alici(c, sahip_tur: str, sahip_id) -> str:
    if sahip_tur == "firma":
        r = c.execute("select firma_anahtar from firma_hesap where id=?", (sahip_id,)).fetchone()
        return f"firma:{r[0]}" if r else ""
    return f"musteri:{sahip_id}"


def _proje_sahibi(proje_id) -> str:
    with V.baglan() as c:
        p = c.execute("select sahip_tur, sahip_id from proje where id=?", (proje_id,)).fetchone()
        return _sahip_alici(c, p["sahip_tur"], p["sahip_id"]) if p else ""


def _davet_link(proje_id, alici: str) -> str:
    if not str(alici).startswith("firma:"):
        return "#davetler"
    with V.baglan() as c:
        r = c.execute("select id from davet where proje_id=? and firma_anahtar=?", (proje_id, alici[6:])).fetchone()
    return f"#davet/{r[0]}" if r else "#davetler"


def _hesap_aktif(c, anahtar: str) -> bool:
    return c.execute("select 1 from firma_hesap where firma_anahtar=? and aktif=1", (anahtar,)).fetchone() is not None


def firma_eposta(anahtar: str) -> str:
    """Firmanın bildirim adresi: panel profilindeki sorumlu, yoksa bizdeki firma kaydı."""
    with V.baglan() as c:
        r = c.execute("select sorumlu_eposta from firma_profil where firma_anahtar=?", (anahtar,)).fetchone()
    if r and r[0]:
        return r[0]
    try:
        return (V.M._index().get(anahtar) or {}).get("eposta") or ""
    except Exception:
        return ""


def _hitap() -> str:
    try:
        return (V.M._wa.ayar().get("hitap") or "").strip() or "Merhaba"
    except Exception:
        return "Merhaba"


# ---------------- canlı yayın ----------------
def _abone_ekle(alici: str, loop, kuyruk) -> None:
    an = time.monotonic()
    with _ABONE_KILIT:
        for a in list(_ABONE):        # temizlenmeden kalmış abonelikler (akış AKIS_SN'de kapanır)
            _ABONE[a] = [x for x in _ABONE[a] if an - x[2] < AKIS_SN + 60]
            if not _ABONE[a]:
                del _ABONE[a]
        _ABONE.setdefault(alici, []).append((loop, kuyruk, an))


def _abone_sil(alici: str, kuyruk) -> None:
    with _ABONE_KILIT:
        kalan = [x for x in _ABONE.get(alici, ()) if x[1] is not kuyruk]
        if kalan:
            _ABONE[alici] = kalan
        else:
            _ABONE.pop(alici, None)


def _abone_var(alici: str) -> bool:
    with _ABONE_KILIT:
        return bool(_ABONE.get(alici))


def _koy(kuyruk, paket) -> None:
    try:
        kuyruk.put_nowait(paket)
    except asyncio.QueueFull:
        pass


def _yayinla(alici: str, tur: str, veri: dict, kimlik: int | None = None) -> None:
    with _ABONE_KILIT:
        aboneler = list(_ABONE.get(alici, ()))
    for loop, kuyruk, _ in aboneler:
        try:
            loop.call_soon_threadsafe(_koy, kuyruk, (tur, veri, kimlik))
        except RuntimeError:          # döngü kapanmış
            _abone_sil(alici, kuyruk)


def ai_yayinla(proje_id: int, durum: str, adim: str = "") -> None:
    """Panele kalıcı olmayan `ai` olayı. yenile('ostim', pid, 'ai') bunu veritabanındaki durumla kendisi de yapar."""
    _yayinla("ostim", "ai", {"proje_id": proje_id, "durum": durum, "adim": adim})


# ---------------- bildirim kayıtları ----------------
def bildir(alici: str, tur: str, baslik: str, metin: str = "", proje_id: int | None = None, link: str = "") -> int:
    if not alici:
        return 0
    baslik, metin, link = _kisa(baslik, 200), _kisa(metin, 400), link or ""
    zaman = V.simdi()
    with V.baglan() as c:
        bid = c.execute("insert into bildirim(alici, proje_id, tur, baslik, metin, link, olusturma) values (?,?,?,?,?,?,?)",
                        (alici, proje_id, tur, baslik, metin, link, zaman)).lastrowid
    _yayinla(alici, "bildirim", {"id": bid, "tur": tur, "baslik": baslik, "metin": metin, "link": link,
                                 "proje_id": proje_id, "olusturma": zaman, "okundu": False}, bid)
    return bid


def yenile(alici: str, proje_id: int | None, neden: str) -> None:
    if not alici:
        return
    _yayinla(alici, "yenile", {"proje_id": proje_id, "neden": neden})
    if neden == "ai" and alici == "ostim" and proje_id and _abone_var(alici):
        with V.baglan() as c:
            r = c.execute("select ai_durum, ai_adim from proje where id=?", (proje_id,)).fetchone()
        if r:
            ai_yayinla(proje_id, r["ai_durum"], r["ai_adim"])


def yenile_proje(proje_id: int, neden: str) -> None:
    """'ostim', proje sahibi ve geri alınmamış davetli firmalara `yenile` (veri yalnız proje_id ve neden)."""
    with _ABONE_KILIT:
        if not _ABONE:
            return
    with V.baglan() as c:
        p = c.execute("select sahip_tur, sahip_id from proje where id=?", (proje_id,)).fetchone()
        if p is None:
            return
        alicilar = {"ostim", _sahip_alici(c, p["sahip_tur"], p["sahip_id"])}
        alicilar.update("firma:" + r[0] for r in c.execute(
            "select firma_anahtar from davet where proje_id=? and durum!='geri_alindi'", (proje_id,)))
    for a in alicilar:
        if a:
            _yayinla(a, "yenile", {"proje_id": proje_id, "neden": neden})


def okundu_isaretle(okuyan: str, kanal: str, son_id: int) -> None:
    son_id = _tam(son_id)
    if son_id <= 0:
        return
    with V.baglan() as c:
        tablo = "bildirim" if kanal == "bildirim" else "mesaj" if kanal.startswith("mesaj:") else ""
        if tablo:             # henüz olmayan bir id gelecekteki kayıtları okunmuş saydırmasın
            son_id = min(son_id, c.execute(f"select coalesce(max(id), 0) from {tablo}").fetchone()[0])
        if son_id > 0:
            c.execute("insert into okuma(okuyan, kanal, son_id) values (?,?,?) on conflict(okuyan, kanal) do update set "
                      "son_id=max(son_id, excluded.son_id)", (okuyan, kanal, son_id))


def _filigran(c, okuyan: str) -> int:
    r = c.execute("select son_id from okuma where okuyan=? and kanal='bildirim'", (okuyan,)).fetchone()
    return r[0] if r else 0


def bildirimler(okuyan: str, alici: str, sonra: int = 0, n: int = 30) -> dict:
    """Yeniden eskiye en çok n bildirim (sonra > 0 ise yalnız ondan yeniler)."""
    sonra, n = max(0, _tam(sonra)), max(1, min(_tam(n, 30), 100))
    with V.baglan() as c:
        izi = _filigran(c, okuyan)
        ls = [dict(r) for r in c.execute("select id, tur, baslik, metin, link, proje_id, olusturma from bildirim "
                                         "where alici=? and id>? order by id desc limit ?", (alici, sonra, n))]
        okunmamis = c.execute("select count(*) from bildirim where alici=? and id>?", (alici, izi)).fetchone()[0]
        son = c.execute("select coalesce(max(id), 0) from bildirim where alici=?", (alici,)).fetchone()[0]
    for b in ls:
        b["okundu"] = b["id"] <= izi
    return {"bildirimler": ls, "okunmamis": okunmamis, "son_id": son}


def okunmamis_sayi(okuyan: str, alici: str) -> int:
    with V.baglan() as c:
        return c.execute("select count(*) from bildirim where alici=? and id>?", (alici, _filigran(c, okuyan))).fetchone()[0]


# ---------------- SSE ----------------
def _sse(tur: str, veri: dict, kimlik: int | None = None) -> str:
    bas = f"id: {kimlik}\n" if kimlik is not None else ""
    return f"{bas}event: {tur}\ndata: {json.dumps(veri, ensure_ascii=False, separators=(',', ':'))}\n\n"


def _son_id(request) -> int:
    en = 0
    for s in (request.headers.get("last-event-id"), request.query_params.get("son")):
        en = max(en, _tam(str(s or "0").strip()))
    return min(en, 2 ** 62)


def _bildirim_sonra(okuyan: str, alici: str, son: int, n: int) -> list[dict]:
    with V.baglan() as c:
        izi = _filigran(c, okuyan)
        ls = [dict(r) for r in c.execute("select id, tur, baslik, metin, link, proje_id, olusturma from bildirim "
                                         "where alici=? and id>? order by id limit ?", (alici, son, n))]
    for b in ls:
        b["okundu"] = b["id"] <= izi
    return ls


async def akis_yaniti(request, alici: str, okuyan: str) -> StreamingResponse:
    """SSE: retry 3000; kaçırılan bildirimler (Last-Event-ID ya da ?son=) önce; 15 sn'de ping; AKIS_SN sonra kapanır."""
    loop_yakala()
    son = _son_id(request)

    async def akis():
        loop = asyncio.get_running_loop()
        kuyruk: asyncio.Queue = asyncio.Queue(maxsize=KUYRUK_SINIR)
        _abone_ekle(alici, loop, kuyruk)     # önce abone ol, sonra geçmişi oku: arada olay kaçmasın
        bekleyen = None
        try:
            yield "retry: 3000\n\n"
            gonderilen = set()
            if son > 0:
                for b in await run_in_threadpool(_bildirim_sonra, okuyan, alici, son, 50):
                    gonderilen.add(b["id"])
                    yield _sse("bildirim", b, b["id"])
            bitis = loop.time() + AKIS_SN
            ping = loop.time() + PING_SN
            while True:
                an = loop.time()
                if an >= bitis or await request.is_disconnected():
                    break
                if an >= ping:
                    yield ": ping\n\n"
                    ping = an + PING_SN
                if bekleyen is None:
                    bekleyen = asyncio.ensure_future(kuyruk.get())
                bitti, _ = await asyncio.wait({bekleyen}, timeout=max(0.05, min(bitis, ping, an + 5) - an))
                if not bitti:
                    continue
                tur, veri, kimlik = bekleyen.result()
                bekleyen = None
                if kimlik is None or kimlik not in gonderilen:
                    yield _sse(tur, veri, kimlik)
        finally:
            if bekleyen is not None:
                bekleyen.cancel()
            _abone_sil(alici, kuyruk)

    return StreamingResponse(akis(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


# ---------------- e-posta şablonu ----------------
YAZI = "font-family:Arial,Helvetica,sans-serif;"
ALT_NOT = "Bu e-posta OSTİM Sipariş Portalı tarafından otomatik gönderildi."


def sablon(baslik: str, paragraflar=(), satirlar=(), alinti: str = "", dugme: str = "", url: str = "",
           dip: str = "") -> tuple[str, str]:
    """E-posta gövdesi (metin, html): kırmızı başlık şeridi, bilgi satırları, isteğe bağlı alıntı, tek birincil düğme."""
    paragraflar = [p for p in paragraflar if p]
    satirlar = [(k, str(v)) for k, v in satirlar if v not in (None, "")]
    alinti = (alinti or "").strip()
    if not url.startswith(("https://", "http://")):
        url = ""
    if dugme and not url:
        paragraflar.append("Ayrıntılara OSTİM Sipariş Portalı'ndan ulaşabilirsiniz.")

    m = [baslik, ""]
    for p in paragraflar:
        m += [p, ""]
    if satirlar:
        m += [f"{k}: {v}" for k, v in satirlar] + [""]
    if alinti:
        m += ["> " + s for s in alinti.splitlines()] + [""]
    if dugme and url:
        m += [f"{dugme}: {url}", ""]
    if dip:
        m += [dip, ""]
    m += ["-- ", "OSTİM Sipariş Portalı", ALT_NOT]

    govde = [f'<h1 style="margin:0 0 16px;{YAZI}font-size:21px;line-height:1.3;font-weight:700;color:#231F20">'
             f'{_kac(baslik)}</h1>']
    govde += [f'<p style="margin:0 0 14px;{YAZI}font-size:15px;line-height:1.6;color:#231F20">{_kac(p)}</p>'
              for p in paragraflar]
    if satirlar:
        govde.append('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                     'style="margin:6px 0 22px;border-bottom:1px solid #E8EAED">' + "".join(
                         f'<tr><td style="padding:10px 16px 10px 0;border-top:1px solid #E8EAED;{YAZI}font-size:13px;'
                         f'color:#5E5A5C;white-space:nowrap;vertical-align:top">{_kac(k)}</td>'
                         f'<td style="padding:10px 0;border-top:1px solid #E8EAED;{YAZI}font-size:14px;line-height:1.5;'
                         f'font-weight:600;color:#231F20">{_kac(v)}</td></tr>' for k, v in satirlar) + "</table>")
    if alinti:
        govde.append(f'<div style="margin:0 0 22px;padding:12px 16px;border-left:3px solid {KIRMIZI};background:#F6F7F8;'
                     f'{YAZI}font-size:14px;line-height:1.6;color:#231F20">{_kac(alinti).replace(chr(10), "<br>")}</div>')
    if dugme and url:
        u = _kac(url, quote=True)
        govde.append(f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:8px 0 0"><tr>'
                     f'<td bgcolor="{KIRMIZI}" style="background:{KIRMIZI}"><a href="{u}" target="_blank" '
                     f'style="display:inline-block;padding:13px 26px;{YAZI}font-size:15px;font-weight:700;color:#FFFFFF;'
                     f'text-decoration:none">{_kac(dugme)}</a></td></tr></table>'
                     f'<p style="margin:14px 0 0;{YAZI}font-size:12px;line-height:1.5;color:#86827F">Düğme açılmazsa bu '
                     f'adresi tarayıcınıza yapıştırın:<br><a href="{u}" style="color:#B91512;word-break:break-all">'
                     f'{_kac(url)}</a></p>')
    if dip:
        govde.append(f'<p style="margin:20px 0 0;{YAZI}font-size:13px;line-height:1.5;color:#5E5A5C">{_kac(dip)}</p>')

    html_ = (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{_kac(baslik)}</title></head><body style="margin:0;padding:0;background:#EEF0F2">'
        '<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent">'
        f'{_kac(paragraflar[0] if paragraflar else baslik)}</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#EEF0F2">'
        '<tr><td align="center" style="padding:28px 12px">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" '
        'style="width:100%;max-width:600px;background:#FFFFFF;border:1px solid #DCDEE2">'
        f'<tr><td bgcolor="{KIRMIZI}" style="background:{KIRMIZI};padding:16px 32px">'
        f'<span style="{YAZI}font-size:17px;font-weight:800;letter-spacing:.08em;color:#FFFFFF">OSTİM</span>'
        f'<span style="{YAZI}font-size:13px;color:#FDECEC">&nbsp;&nbsp;Sipariş Portalı</span></td></tr>'
        f'<tr><td style="padding:32px 32px 30px">{"".join(govde)}</td></tr>'
        f'<tr><td style="padding:16px 32px;background:#F6F7F8;border-top:1px solid #E8EAED;{YAZI}font-size:12px;'
        f'line-height:1.5;color:#86827F">{_kac(ALT_NOT)}</td></tr>'
        '</table></td></tr></table></body></html>')
    return "\n".join(m), html_


# ---------------- e-posta kuyruğu ve gönderici ----------------
_EPOSTA_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")


class EpostaHatasi(Exception):
    def __init__(self, mesaj: str, kalici: bool = False, giris: bool = False):
        super().__init__(mesaj)
        self.kalici, self.giris = kalici, giris


def _eposta_temiz(s) -> str:
    s = str(s or "").strip().lower()
    return s if len(s) <= 120 and _EPOSTA_RE.fullmatch(s) else ""


def _eposta_hazir():
    """(ayar, şifre): gönderim açık ve adres + uygulama şifresi kayıtlıysa; değilse None."""
    a, sifre = V.ayar(), V.eposta_sifre()
    return (a, sifre) if a.get("eposta_acik") and a.get("adres") and sifre else None


def _ozet(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _gun_basi(simdi: float) -> float:
    return datetime.fromtimestamp(simdi, V.TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def _bugun_gonderilen(c, simdi: float | None = None) -> int:
    return c.execute("select count(*) from eposta where durum='gonderildi' and gonderim>=?",
                     (_gun_basi(simdi or V.simdi()),)).fetchone()[0]


EPOSTA_CEVIR = None          # set by sp_dil: (recipient, subject, text, html) -> the same in the recipient's language


def eposta_kuyrukla(alici: str, konu: str, metin: str, html: str = "", anahtar: str = "", aralik_sn: int = 0) -> bool:
    """Gönderim açıksa kuyruğa alır. anahtar + aralik_sn: aynı anahtarla bekleyen ya da son aralik_sn içinde
    gönderilmiş e-posta varsa almaz. Günlük sınır doluysa kayıt `sinir` olarak düşer."""
    alici = _eposta_temiz(alici)
    if not alici or _eposta_hazir() is None:
        return False
    konu = _kisa(konu, 160) or "OSTİM Sipariş Portalı"
    metin = (metin or "").strip() or konu
    if not html:
        html = sablon(konu, [p.strip() for p in re.split(r"\n\s*\n", metin) if p.strip()])[1]
    if EPOSTA_CEVIR:
        konu, metin, html = EPOSTA_CEVIR(alici, konu, metin, html)
    simdi = V.simdi()
    with V.baglan() as c:
        if anahtar and aralik_sn > 0 and c.execute(
                "select 1 from eposta where anahtar=? and (durum='bekliyor' or (durum='gonderildi' and gonderim>?)) limit 1",
                (anahtar, simdi - aralik_sn)).fetchone():
            return False
        durum = "sinir" if _bugun_gonderilen(c, simdi) >= GUNLUK_SINIR else "bekliyor"
        c.execute("insert into eposta(alici, konu, govde_metin, govde_html, anahtar, durum, hata, olusturma) "
                  "values (?,?,?,?,?,?,?,?)", (alici, konu, metin, html, anahtar or "", durum,
                                               "Günlük sınır doldu." if durum == "sinir" else "", simdi))
    if durum != "bekliyor":
        return False
    _is_baslat("eposta", _gonderici_dongu)
    _EPOSTA_UYAN.set()
    return True


def _smtp_gonder(a: dict, sifre: str, alici: str, konu: str, metin: str, govde_html: str) -> None:
    try:
        msg = EmailMessage()
        msg["From"] = Address(display_name=_kisa(a.get("ad") or "OSTİM Sipariş", 80), addr_spec=a["adres"])
        msg["To"] = Address(addr_spec=alici)
        msg["Subject"] = konu
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=a["adres"].rsplit("@", 1)[-1])
        msg["Auto-Submitted"] = "auto-generated"
        msg.set_content(metin)
        if govde_html:
            msg.add_alternative(govde_html, subtype="html")
    except (ValueError, TypeError, HeaderParseError):
        raise EpostaHatasi("E-posta hazırlanamadı: gönderen ya da alıcı adresi geçersiz.", kalici=True) from None
    try:
        with _SMTP_KILIT, smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
            s.login(a["adres"], re.sub(r"\s+", "", sifre))
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise EpostaHatasi("Gmail girişi reddedildi: adres ya da uygulama şifresi yanlış "
                           "(normal Gmail şifresi çalışmaz).", giris=True) from None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
        raise EpostaHatasi("Gmail adresi reddetti.", kalici=True) from None
    except (smtplib.SMTPException, OSError) as h:
        raise EpostaHatasi(f"E-posta gönderilemedi ({type(h).__name__}).") from None
    except Exception as h:            # ör. ASCII olmayan şifre: yeniden denemek düzeltmez
        raise EpostaHatasi(f"E-posta gönderilemedi ({type(h).__name__}).", kalici=True) from None


def _eposta_yaz(eid: int, durum: str, deneme: int, hata: str = "", gonderim: float | None = None) -> None:
    with V.baglan() as c:
        c.execute("update eposta set durum=?, deneme=?, hata=?, gonderim=coalesce(?, gonderim) where id=?",
                  (durum, deneme, hata[:300], gonderim, eid))


def _siradakini_gonder() -> bool:
    """Sıradaki e-postayı bir kez dener. Bir satır işlendiyse True."""
    an = time.monotonic()
    with V.baglan() as c:
        satirlar = c.execute("select id, alici, konu, govde_metin, govde_html, deneme from eposta "
                             "where durum='bekliyor' order by id limit 50").fetchall()
    r = next((x for x in satirlar if _ERTELE.get(x["id"], 0) <= an), None)
    if r is None:
        return False
    hazir = _eposta_hazir()
    if hazir is None:
        _eposta_yaz(r["id"], "hata", r["deneme"], "E-posta gönderimi kapalı.")
        return True
    a, sifre = hazir
    if _BEKLE["sifre"] == _ozet(sifre) and an < _BEKLE["bitis"]:
        return False
    with V.baglan() as c:
        dolu = _bugun_gonderilen(c) >= GUNLUK_SINIR
    if dolu:
        _eposta_yaz(r["id"], "sinir", r["deneme"], "Günlük sınır doldu.")
        return True
    deneme = r["deneme"] + 1
    try:
        _smtp_gonder(a, sifre, r["alici"], r["konu"], r["govde_metin"], r["govde_html"])
    except EpostaHatasi as h:
        if h.giris:
            _BEKLE.update(sifre=_ozet(sifre), bitis=an + 600)
        if h.kalici or deneme >= DENEME:
            _ERTELE.pop(r["id"], None)
            _eposta_yaz(r["id"], "hata", deneme, str(h))
        else:
            _ERTELE[r["id"]] = an + 60 * deneme
            _eposta_yaz(r["id"], "bekliyor", deneme, str(h))
        return True
    _ERTELE.pop(r["id"], None)
    _eposta_yaz(r["id"], "gonderildi", deneme, "", V.simdi())
    return True


def _gonderici_dongu() -> None:
    while True:
        _EPOSTA_UYAN.clear()
        try:
            isledi = _siradakini_gonder()
        except Exception:
            log.exception("E-posta göndericisi hata verdi")
            isledi = False
        if isledi:
            time.sleep(2)              # Gmail'e art arda yüklenmemek için
        else:
            _EPOSTA_UYAN.wait(30)


def eposta_dene(alici: str) -> dict:
    """Ayarlar penceresindeki deneme: kuyruğa girmeden hemen gönderir (gönderim kapalı olsa da)."""
    a, sifre = V.ayar(), V.eposta_sifre()
    if not (a.get("adres") and sifre):
        return {"ok": False, "hata": "Önce Gmail adresini ve uygulama şifresini kaydedin."}
    hedef = _eposta_temiz(alici or a["adres"])
    if not hedef:
        return {"ok": False, "hata": "Alıcı adresi geçersiz."}
    simdi = V.simdi()
    with V.baglan() as c:
        if _bugun_gonderilen(c, simdi) >= GUNLUK_SINIR:
            return {"ok": False, "hata": f"Bugünkü gönderim sınırı ({GUNLUK_SINIR}) doldu."}
    konu = "OSTİM Sipariş Portalı: e-posta denemesi"
    metin, govde = sablon("E-posta bağlantısı çalışıyor", [
        "Bu bir deneme e-postasıdır. Sipariş portalının bildirimleri bu adresten gönderilecek.",
        f"Gönderim zamanı: {datetime.fromtimestamp(simdi, V.TZ):%d.%m.%Y %H:%M}."],
        dugme="Paneli aç", url=_url("#projeler", panel=True))
    try:
        _smtp_gonder(a, sifre, hedef, konu, metin, govde)
        durum, hata = "gonderildi", ""
    except EpostaHatasi as h:
        durum, hata = "hata", str(h)
    with V.baglan() as c:
        c.execute("insert into eposta(alici, konu, govde_metin, govde_html, anahtar, durum, deneme, hata, olusturma, "
                  "gonderim) values (?,?,?,?,?,?,?,?,?,?)", (hedef, konu, metin, govde, "dene", durum, 1, hata, simdi,
                                                           V.simdi() if durum == "gonderildi" else None))
    if durum == "gonderildi":
        _BEKLE.update(sifre="", bitis=0.0)
        _EPOSTA_UYAN.set()
    return {"ok": durum == "gonderildi", "hata": hata}


def eposta_durum() -> dict:
    with V.baglan() as c:
        bugun = _bugun_gonderilen(c)
        bekleyen = c.execute("select count(*) from eposta where durum='bekliyor'").fetchone()[0]
        wa = dict(c.execute("select durum, count(*) from wa_kuyruk where olusturma>? group by 1", (_gun_basi(V.simdi()),)).fetchall())
    return {"gunluk_sinir": GUNLUK_SINIR, "bugun": bugun, "bekleyen": bekleyen, "wa": wa}


# ---------------- WhatsApp (yalnız yöneticinin kendine mesaj sohbeti) ----------------
async def _wa_gonder(metin: str) -> None:
    try:
        async with V.M._WA_SIRA:
            await V.M._wa.reply(metin)
    except Exception:
        log.warning("WhatsApp bildirimi gönderilemedi", exc_info=True)


def wa_bildir(metin: str) -> bool:
    """Açık ve bağlıysa sıraya alır (saatte en çok WA_SAAT_SINIR). Gönderim hatası yutulur."""
    try:
        if not V.ayar().get("wa_acik") or not V.M._wa.ready():
            return False
    except Exception:
        return False
    metin = str(metin or "").strip()
    while metin.startswith("@"):          # @OSTIMAI botunu tetiklemesin
        metin = metin[1:].lstrip()
    if not metin:
        return False
    zaman = time.time()
    with _WA_KILIT:
        _WA_ZAMAN[:] = [t for t in _WA_ZAMAN if zaman - t < 3600]
        if len(_WA_ZAMAN) >= WA_SAAT_SINIR:
            return False
        _WA_ZAMAN.append(zaman)
    try:
        try:
            calisan = asyncio.get_running_loop()
        except RuntimeError:
            calisan = None
        if calisan is not None:
            gorev = calisan.create_task(_wa_gonder(metin))
            _GOREVLER.add(gorev)
            gorev.add_done_callback(_GOREVLER.discard)
            return True
        loop = _dongu()
        if loop is not None:
            asyncio.run_coroutine_threadsafe(_wa_gonder(metin), loop)
            return True
    except Exception:
        log.warning("WhatsApp bildirimi sıraya alınamadı", exc_info=True)
    with _WA_KILIT:
        if zaman in _WA_ZAMAN:
            _WA_ZAMAN.remove(zaman)
    return False


async def _wa_numara_gonder(telefon: str, metin: str) -> None:
    async with V.M._WA_SIRA:
        await V.M._wa.gonder_numara(telefon, metin)


def wa_numaraya(telefon: str, metin: str) -> bool:
    """Müşteri/firma numarasına WhatsApp: kalıcı sıraya yazar; sınırlar dolunca mesaj atılmaz, bekler."""
    try:
        if not V.ayar().get("wa_acik"):
            return False
        no = V.M._wa.numara(telefon)
    except Exception:
        return False
    metin = str(metin or "").strip()
    if not no or not metin:
        return False
    _dongu()                                   # gönderici iş parçacığı olay döngüsünü kendi bulamaz
    simdi = V.simdi()
    with V.baglan() as c:
        if c.execute("select 1 from wa_kuyruk where numara=? and metin=? and olusturma>? and durum!='hata'",
                     (no, metin, simdi - 120)).fetchone():
            return True                        # çift tıklama
        c.execute("insert into wa_kuyruk(numara, metin, olusturma) values (?,?,?)", (no, metin, simdi))
    _is_baslat("wa", _wa_dongu)
    _WA_UYAN.set()
    return True


def _wa_siradaki() -> bool:
    """Sıradaki WhatsApp mesajını gönderir. Bir satır işlendiyse True."""
    simdi = V.simdi()
    with V.baglan() as c:
        c.execute("update wa_kuyruk set durum='hata', hata='24 saatte gönderilemedi.' where durum='bekliyor' and olusturma<?",
                  (simdi - 86400,))
        if c.execute("select count(*) from wa_kuyruk where gonderim>?", (simdi - 3600,)).fetchone()[0] >= WA_DIS_SAAT_SINIR:
            return False
        r = c.execute("select id, numara, metin, deneme from wa_kuyruk k where durum='bekliyor' and not exists("
                      "select 1 from wa_kuyruk g where g.numara=k.numara and g.gonderim>?) order by id limit 1",
                      (simdi - WA_DIS_ARALIK,)).fetchone()
    if r is None or LOOP is None or not LOOP.is_running() or not V.ayar().get("wa_acik") or not V.M._wa.ready():
        return False
    durum, hata = "gonderildi", ""
    try:
        asyncio.run_coroutine_threadsafe(_wa_numara_gonder(r["numara"], r["metin"]), LOOP).result(90)
    except Exception as h:
        hata = type(h).__name__
        # zaman aşımında mesaj gitmiş olabilir: iki kez göndermektense bırakılır
        durum = "hata" if isinstance(h, TimeoutError) or r["deneme"] + 1 >= DENEME else "bekliyor"
        log.warning("WhatsApp mesajı gönderilemedi: %s", hata)
    with V.baglan() as c:                      # gonderim denemede de yazılır: aynı numara hemen yeniden denenmez
        c.execute("update wa_kuyruk set durum=?, deneme=deneme+1, hata=?, gonderim=? where id=?",
                  (durum, hata, V.simdi(), r["id"]))
    return True


def _wa_dongu() -> None:
    while True:
        _WA_UYAN.clear()
        try:
            isledi = _wa_siradaki()
        except Exception:
            log.exception("WhatsApp göndericisi hata verdi")
            isledi = False
        if isledi:
            time.sleep(WA_DIS_BEKLE)
        else:
            _WA_UYAN.wait(15)


def wa_alici(alici: str, metin: str, link: str = "") -> bool:
    """Müşteriye ya da portal hesabı açık firmaya WhatsApp. Hesabı olmayan firmaya gitmez."""
    if not alici or alici == "ostim":
        return False
    if alici.startswith("firma:"):
        with V.baglan() as c:
            if not _hesap_aktif(c, alici[6:]):
                return False
    tel, url = _telefon(alici), _url(link) if link else ""
    return bool(tel) and wa_numaraya(tel, metin + (f"\n\n{url}" if url else ""))


def _firmaya_genis(alici: str, baslik: str, cumle: str, p: dict, link: str, satirlar=(), dugme: str = "Projeyi aç") -> None:
    """Firmaya e-posta ve WhatsApp (uygulama içi bildirim ayrıca yazılır)."""
    with V.baglan() as c:
        if not _hesap_aktif(c, alici.removeprefix("firma:")):
            return
    eposta = firma_eposta(alici.removeprefix("firma:"))
    if eposta:
        metin, govde = sablon(baslik, [cumle], [("Proje", _ad(p)), *satirlar], dugme=dugme, url=_url(link))
        eposta_kuyrukla(eposta, f"{baslik}: {_ad(p)}", metin, govde)
    wa_alici(alici, f"{baslik}.\nProje: {_ad(p)}" + (f"\n{cumle}" if cumle.rstrip(".") != baslik else ""), link)


def _cep(tel: str) -> str:
    """Yalnız cep numarası (90 5xx); sabit hatta WhatsApp gitmez."""
    try:
        n = V.M._wa.numara(tel)
    except Exception:
        return ""
    return tel if n.startswith("905") and len(n) == 12 else ""


def _telefon(alici: str) -> str:
    """Alıcının cep telefonu: müşteri kaydı ya da firmanın sorumlu kişisi, yoksa bizdeki firma kaydı."""
    try:
        tur, _, kimlik = alici.partition(":")
        with V.baglan() as c:
            if tur == "musteri":
                r = c.execute("select telefon from musteri where id=?", (int(kimlik),)).fetchone()
                return _cep((r[0] if r else "") or "")
            if tur == "firma":
                r = c.execute("select cep, sorumlu_telefon from firma_profil where firma_anahtar=?", (kimlik,)).fetchone()
                for t in ((r[0], r[1]) if r else ()) + ((V.M._index().get(kimlik) or {}).get("telefon") or "",):
                    if _cep(t):
                        return t
                return ""
    except Exception:
        log.warning("Alıcı telefonu bulunamadı", exc_info=True)
    return ""


# ---------------- olaylar ----------------
def _o_talep_geldi(p: dict, v: dict) -> None:
    pid, musteri = p.get("id"), v.get("musteri_ad") or ""
    link = _panel_link(pid)
    url = _url(link, panel=True)
    bildir("ostim", "talep", "Yeni proje talebi", _birlestir(_ad(p), musteri), pid, link)
    wa_bildir(f"{_hitap()}, yeni bir proje talebi geldi: {_ad(p)}" + (f" ({musteri})" if musteri else "") + "."
              + (f" Panel: {url}" if url else ""))
    hedef = V.ayar().get("ostim_eposta")
    if hedef:
        metin, govde = sablon("Yeni proje talebi geldi",
                              [f"{musteri or 'Bir müşteri'} portaldan yeni bir proje talebi gönderdi."],
                              [("Proje", _ad(p)), ("Müşteri", musteri), ("İstenen bitiş", V.tarih_tr(p.get("bitis")))],
                              dugme="Talebi incele", url=url)
        eposta_kuyrukla(hedef, f"Yeni proje talebi: {_ad(p)}", metin, govde)


def _o_ai_bitti(p: dict, v: dict) -> None:
    pid = p.get("id")
    if v.get("basarili"):
        bildir("ostim", "ai", "Yapay zekâ incelemesi hazır", _ad(p), pid, _panel_link(pid))
    else:
        bildir("ostim", "ai", "Yapay zekâ incelemesi tamamlanamadı", _birlestir(_ad(p), v.get("hata")), pid,
               _panel_link(pid))


def _o_davet(p: dict, v: dict) -> None:
    pid, d = p.get("id"), _sozluk(v.get("davet"))
    link = f"#davet/{d['id']}" if d.get("id") else "#davetler"
    son = V.tarih_tr(d.get("cevap_son"))
    bildir(v.get("alici") or "", "davet", "Yeni proje daveti",
           _birlestir(_ad(p), f"Cevap son tarihi {son}" if son else ""), pid, link)
    if v.get("eposta"):
        metin, govde = sablon(
            "OSTİM'den yeni proje daveti",
            ["OSTİM, aşağıdaki proje için firmanızın teklifini istiyor. Yapabileceğiniz adedi, birim fiyatı ve teslim "
             "tarihini portaldan iletebilirsiniz. Bu işi alamıyorsanız \"Yokum\" seçeneğiyle sebebini yazmanız yeterli."],
            [("Proje", _ad(p)), ("Kalemler", v.get("kalem_ozet")), ("Cevap son tarihi", son),
             ("OSTİM'in notu", d.get("notu"))],
            dugme="Daveti incele", url=_url(link),
            dip="Portala OSTİM'in size ilettiği kullanıcı adıyla giriş yapabilirsiniz.")
        eposta_kuyrukla(v["eposta"], f"Proje daveti: {_ad(p)}", metin, govde)
    wa_alici(v.get("alici") or "", "\n".join(x for x in (
        "OSTİM'den yeni proje daveti.", f"Proje: {_ad(p)}",
        f"Kalemler: {_kisa(v['kalem_ozet'], 400)}" if v.get("kalem_ozet") else "",
        f"Cevap son tarihi: {son}" if son else "", f"OSTİM'in notu: {_kisa(d['notu'], 400)}" if d.get("notu") else "",
        "\nBu işi yapabilir misiniz? Adet, fiyat ve tarih yazmak ya da \"Yokum\" demek için:") if x), link)


def _o_davet_geri(p: dict, v: dict) -> None:
    bildir(v.get("alici") or "", "davet_geri", "Davet geri alındı", f"{_ad(p)} için gönderilen davet geri alındı.",
           p.get("id"), "#davetler")
    if v.get("alici"):
        _firmaya_genis(v["alici"], "Davet geri alındı", "OSTİM bu proje için gönderdiği daveti geri aldı. Cevap vermenize gerek yok.",
                       p, "#davetler", dugme="Davetlerimi aç")


def _o_cevap(p: dict, v: dict) -> None:
    pid, d = p.get("id"), _sozluk(v.get("davet"))
    link = _panel_link(pid)
    baslik = {"kabul": "Varım cevabı geldi", "ret": "Yokum cevabı geldi",
              "sonra": f"{V.tarih_tr(d.get('baslar'))} sonrası için cevap geldi"}.get(d.get("durum"), "Firma cevabını güncelledi")
    bildir("ostim", "cevap", baslik, _birlestir(d.get("firma_ad") or "Firma", _ad(p)), pid, link)
    if v.get("hepsi"):
        bildir("ostim", "hepsi", "Davetli firmaların hepsi cevap verdi", _ad(p), pid, link)
    if v.get("karsilanabilir"):
        bildir("ostim", "karsilanabilir", "Tüm kalemler karşılanabiliyor",
               _birlestir(_ad(p), "Firmaların verdiği adetler talebi karşılıyor; payları atayıp teklifi hazırlayabilirsin."),
               pid, link)


def _o_teklif(p: dict, v: dict) -> None:
    pid = p.get("id")
    link = f"#talep/{pid}"
    tutar, teslim = v.get("tutar_metin") or "", V.tarih_tr(v.get("teslim"))
    eksik = v.get("eksik") or ""            # doluysa teklif talebin yalnız bir bölümünü karşılar
    baslik = "Talebinizin bir bölümü için teklif hazır" if eksik else "Teklifiniz hazır"
    bildir(v.get("alici") or "", "teklif", baslik,
           _birlestir(_ad(p), tutar, f"Şimdilik karşılanamayan: {eksik}" if eksik else "",
                      f"Teslim {teslim}" if teslim else ""), pid, link)
    if v.get("eposta"):
        metin, govde = sablon(
            baslik,
            ["OSTİM talebiniz için teklifini hazırladı. Teklifi portalda inceleyip onaylayabilir ya da reddedebilirsiniz."]
            + (["Bu teklif talebinizin bir bölümünü karşılıyor. Onaylarsanız bu bölüm başlar; eksik kalan için ayrıca teklif "
                "isteyebilirsiniz."] if eksik else []),
            [("Talep", _ad(p)), ("Teklifin kapsadığı", v.get("verilen") if eksik else ""), ("Şimdilik karşılanamayan", eksik),
             ("Tutar", tutar), ("Teslim tarihi", teslim)],
            dugme="Teklifi incele", url=_url(link))
        eposta_kuyrukla(v["eposta"], f"{baslik}: {_ad(p)}", metin, govde)
    wa_alici(v.get("alici") or "", "\n".join(x for x in (
        f"{baslik}.", f"Talep: {_ad(p)}", f"Tutar: {tutar}" if tutar else "", f"Teslim: {teslim}" if teslim else "",
        f"Şimdilik karşılanamayan: {eksik}" if eksik else "", "İnceleyip onaylamak için:") if x), link)


def _o_karar(p: dict, v: dict) -> None:
    pid = p.get("id")
    onay = v.get("karar") == "onay"
    musteri, notu = v.get("musteri_ad") or "", (v.get("notu") or "").strip()
    link = _panel_link(pid)
    url = _url(link, panel=True)
    baslik = "Müşteri teklifi onayladı" if onay else "Müşteri teklifi reddetti"
    bildir("ostim", "karar", baslik, _birlestir(_ad(p), musteri, (v.get("kalan_metin") or "").strip(), f"Not: {notu}" if notu else ""), pid, link)
    wa_bildir(f"{_hitap()}, müşteri teklifi {'onayladı' if onay else 'reddetti'}: {_ad(p)}"
              + (f" ({musteri})" if musteri else "") + "." + (f" {v['kalan_metin'].strip()}" if v.get("kalan_metin") else "")
              + (f" Not: {_kisa(notu, 300)}" if notu else "")
              + (f" Panel: {url}" if url else ""))
    hedef = V.ayar().get("ostim_eposta")
    if hedef:
        sonuc = ("onayladı. " + (v.get("kalan_metin") or "") + "Proje üretime geçti; payı olan firmalara bildirim gönderildi." if onay
                 else "reddetti. Panelden teklifi yeniden hazırlayabilirsin.")
        metin, govde = sablon(baslik, [f"{musteri or 'Müşteri'}, {_ad(p)} projesinin teklifini {sonuc}"],
                              [("Proje", _ad(p)), ("Müşteri", musteri), ("Müşterinin notu", notu)],
                              dugme="Projeyi aç", url=url)
        eposta_kuyrukla(hedef, f"{baslik}: {_ad(p)}", metin, govde)
    if not onay:
        return
    for f in v.get("firmalar") or []:
        f = _sozluk(f)
        alici, pay = f.get("alici") or "", f.get("pay_metin") or ""
        flink = _davet_link(pid, alici)
        bildir(alici, "onay", "Proje onaylandı", _birlestir(f"Onaylandı. Payınız: {pay}" if pay else "Onaylandı", _ad(p)),
               pid, flink)
        if f.get("eposta"):
            metin, govde = sablon(
                "Proje onaylandı, üretim başlıyor",
                ["Müşteri teklifi onayladı ve proje üretime geçti. Firmanıza ayrılan pay aşağıda; ayrıntılar ve OSTİM ile "
                 "yazışmalar portalda."],
                [("Proje", _ad(p)), ("Payınız", pay)],
                dugme="Projeyi aç", url=_url(flink))
            eposta_kuyrukla(f["eposta"], f"Proje onaylandı: {_ad(p)}", metin, govde)
        wa_alici(alici, f"Proje onaylandı, üretim başlıyor.\nProje: {_ad(p)}" + (f"\nPayınız: {pay}" if pay else "")
                 + "\nÜretime başlayınca portalda işaretleyin.", flink)


_DURUM_METIN = {   # işlem -> (OSTİM, proje sahibi, davetli firma) başlıkları
    "reddet": ("Proje reddedildi", "Talebiniz bu aşamada karşılanamıyor", "Proje kapandı"),
    "iptal": ("Proje iptal edildi", "Talebiniz iptal edildi", "Proje iptal edildi"),
    "tamamla": ("Proje tamamlandı", "Projeniz tamamlandı", "Proje tamamlandı"),
    "yeniden": ("Teklif yeniden hazırlanıyor", "Teklif yeniden hazırlanıyor", "Proje yeniden açıldı"),
    "uretime_al": ("Proje yeniden üretime alındı", "Siparişiniz yeniden açıldı", "Proje yeniden üretime alındı"),
}
_FIRMA_METIN = {
    "reddet": "OSTİM bu projeyi kapattı.",
    "iptal": "Proje iptal edildi.",
    "tamamla": "Proje tamamlandı. Emeğiniz için teşekkürler.",
    "yeniden": "Cevabınızı gözden geçirip güncelleyebilirsiniz.",
    "uretime_al": "Üretim ve gönderim bilgilerinizi yeniden güncelleyebilirsiniz.",
}


def _o_durum(p: dict, v: dict) -> None:
    pid, islem = p.get("id"), v.get("islem") or ""
    if islem not in _DURUM_METIN:
        return
    notu = (v.get("notu") or "").strip()
    b_ostim, b_sahip, b_firma = _DURUM_METIN[islem]
    sahip = _proje_sahibi(pid)
    for a in v.get("alicilar") or []:
        a = {"alici": a} if isinstance(a, str) else _sozluk(a)
        alici = a.get("alici") or ""
        if not alici:
            continue
        if alici == "ostim":
            bildir(alici, "durum_" + islem, b_ostim, _birlestir(_ad(p), notu), pid, _panel_link(pid))
        elif alici == sahip:
            link = f"#talep/{pid}"
            bildir(alici, "durum_" + islem, b_sahip, _birlestir(_ad(p), notu), pid, link)
            if islem in ("reddet", "iptal") and a.get("eposta"):
                giris = ("OSTİM talebinizi inceledi; bu aşamada karşılayamıyor." if islem == "reddet"
                         else "Talebiniz iptal edildi.")
                metin, govde = sablon(b_sahip, [giris + " Sorularınız için portaldan OSTİM'e yazabilirsiniz."],
                                      [("Talep", _ad(p)), ("OSTİM'in notu", notu)],
                                      dugme="Talebi aç", url=_url(link))
                eposta_kuyrukla(a["eposta"], f"{b_sahip}: {_ad(p)}", metin, govde)
            wa_alici(alici, f"{b_sahip}.\nProje: {_ad(p)}" + (f"\nOSTİM'in notu: {_kisa(notu, 400)}" if notu else ""), link)
        else:                 # davetli firma: OSTİM'in müşteriye yazdığı not firmaya gitmez
            bildir(alici, "durum_" + islem, b_firma, _birlestir(_ad(p), _FIRMA_METIN[islem]), pid, _davet_link(pid, alici))
            _firmaya_genis(alici, b_firma, _FIRMA_METIN[islem], p, _davet_link(pid, alici))


def _o_mesaj(p: dict, v: dict) -> None:
    pid, kanal, alici = p.get("id"), v.get("kanal") or "", v.get("alici") or ""
    yazi = (v.get("metin") or "").strip()
    if alici == "ostim":
        gonderen, plink = v.get("gonderen_ad") or "Portal", _panel_link(pid, kanal)
        bildir(alici, "mesaj", f"Yeni mesaj: {gonderen}", _birlestir(p.get("kod"), yazi), pid, plink)
        wa_bildir(f"{_hitap()}, size yeni mesaj var.\nGönderen: {gonderen}\nProje: {_ad(p)}\n\n{yazi[:1500]}\n\nPanel: {_url(plink, panel=True)}")
        hedef = V.ayar().get("ostim_eposta")
        if hedef:
            metin, govde = sablon(f"Size yeni mesaj var: {gonderen}", [f"{_hitap()}, size {gonderen} yeni mesaj gönderdi ({_ad(p)}):"], alinti=yazi[:2000],
                                  dugme="Mesajı aç", url=_url(plink, panel=True))
            eposta_kuyrukla(hedef, f"Size yeni mesaj var: {gonderen} · {_ad(p)}", metin, govde,
                            anahtar=f"mesaj-ostim:{pid}:{kanal}", aralik_sn=0)
        return
    if alici.startswith("firma:"):            # portal hesabı olmayan firmaya bildirim gitmez
        with V.baglan() as c:
            if not _hesap_aktif(c, alici[6:]):
                return
    link = f"#talep/{pid}/mesajlar" if kanal == "musteri" else _davet_link(pid, kanal)
    bildir(alici, "mesaj", "OSTİM'den yeni mesaj", _birlestir(_ad(p), yazi), pid, link)
    if v.get("gonderen_tur") == "ostim" and v.get("eposta"):
        metin, govde = sablon("OSTİM'den yeni mesaj", [f"OSTİM, {_ad(p)} hakkında size yazdı:"], alinti=yazi[:2000],
                              dugme="Mesajı yanıtla", url=_url(link),
                              dip="Yanıtınızı portaldan yazarsanız yazışma proje kaydında kalır.")
        eposta_kuyrukla(v["eposta"], f"Size OSTİM'den yeni mesaj var: {_ad(p)}", metin, govde,
                        anahtar=f"mesaj:{pid}:{kanal}", aralik_sn=0)
    if v.get("gonderen_tur") == "ostim":
        tel = _telefon(alici)
        if tel:
            wa_numaraya(tel, f"Size OSTİM'den yeni mesaj var.\nProje: {_ad(p)}\n\n{yazi[:1500]}\n\nYanıtlamak için: {_url(link)}")


_OLAYLAR = {"talep_geldi": _o_talep_geldi, "ai_bitti": _o_ai_bitti, "davet": _o_davet, "davet_geri": _o_davet_geri,
            "cevap": _o_cevap, "teklif": _o_teklif, "karar": _o_karar, "durum": _o_durum, "mesaj": _o_mesaj}


def olay(tur: str, **v) -> None:
    """Olay tablosu (plan, Görev 2): bildirim kaydı, gerekiyorsa e-posta ve WhatsApp. Hata yutulur; iş zaten kayıtlı."""
    islem = _OLAYLAR.get(tur)
    if islem is None:
        log.warning("Bilinmeyen sipariş olayı: %s", tur)
        return
    try:
        islem(_sozluk(v.get("proje")), v)
    except Exception:
        log.exception("Sipariş olayı işlenemedi: %s", tur)


# ---------------- zamanlı uyarılar ----------------
def _iz_al(c, anahtar: str) -> bool:
    """Uyarı anahtarını bir kez alır; daha önce alınmışsa False."""
    return c.execute("insert or ignore into uyari_izi(anahtar, olusturma) values (?,?)",
                     (anahtar, V.simdi())).rowcount == 1


def _davet_uyarisi(d: dict, simdi: float, bugun: date) -> int:
    if not V.iso_tarih(d["cevap_son"]):
        return 0
    son = V.gun_sonu(d["cevap_son"])
    pid, ad, tarih = d["proje_id"], _ad(d), V.tarih_tr(d["cevap_son"])
    if simdi > son:
        with V.baglan() as c:
            if c.execute("update davet set durum='suresi_doldu' where id=? and durum='bekliyor'", (d["id"],)).rowcount != 1:
                return 0
            _iz_al(c, f"davet:{d['id']}:gecti")
        bildir("ostim", "sure", "Cevap süresi doldu", _birlestir(f"{d['firma_ad']} cevap vermedi", ad), pid,
               _panel_link(pid))
        yenile_proje(pid, "davet")
        return 1
    if son - simdi > 86400:
        return 0
    with V.baglan() as c:
        if not _iz_al(c, f"davet:{d['id']}:24s"):
            return 0
        hesap = _hesap_aktif(c, d["firma_anahtar"])
    if d["olusturma"] >= son - 86400:      # davet son 24 saatte gitti: süre zaten davette yazıyor
        return 0
    baslik = f"Cevap süresi {'bugün' if d['cevap_son'] == bugun.isoformat() else 'yarın'} doluyor"
    link = f"#davet/{d['id']}"
    bildir("firma:" + d["firma_anahtar"], "sure", baslik, _birlestir(ad, f"Son tarih {tarih}"), pid, link)
    eposta = firma_eposta(d["firma_anahtar"]) if hesap else ""
    if eposta:
        metin, govde = sablon(
            baslik,
            [f"Bu proje davetine henüz cevap vermediniz. Cevap süresi {tarih} günü sona eriyor.",
             "Bu işi alamıyorsanız \"Yokum\" seçeneğiyle bildirmeniz OSTİM'in planlamasına yardımcı olur."],
            [("Proje", ad), ("Cevap son tarihi", tarih)],
            dugme="Cevap ver", url=_url(link))
        eposta_kuyrukla(eposta, f"{baslik}: {ad}", metin, govde)
    wa_alici("firma:" + d["firma_anahtar"], f"{baslik}.\nProje: {ad}\nBu davete henüz cevap vermediniz. Son tarih {tarih}.", link)
    return 1


def _bitis_uyarisi(p: dict, bugun: date) -> int:
    if not V.iso_tarih(p["bitis"]):
        return 0
    gun = (date.fromisoformat(p["bitis"]) - bugun).days
    seviye = "bitisgecti" if gun < 0 else "bitis1" if gun <= 1 else "bitis3" if gun <= 3 else ""
    if not seviye:
        return 0
    firmalar = []
    with V.baglan() as c:
        if not _iz_al(c, f"proje:{p['id']}:{seviye}"):
            return 0
        if p["durum"] == "uretimde":
            firmalar = [tuple(r) for r in c.execute(
                "select d.id, d.firma_anahtar from davet d where d.proje_id=? and d.durum='kabul' "
                "and exists(select 1 from davet_kalem k where k.davet_id=d.id and k.atanan>0)", (p["id"],))]
    baslik = ("Proje bitiş tarihi geçti" if gun < 0 else "Proje bitiş tarihi bugün" if gun == 0
              else f"Proje bitişine {gun} gün kaldı")
    tarih = V.tarih_tr(p["bitis"])
    bildir("ostim", "sure", baslik, _birlestir(_ad(p), f"Bitiş {tarih}", V.PROJE_DURUM.get(p["durum"], p["durum"])),
           p["id"], _panel_link(p["id"]))
    for davet_id, anahtar in firmalar:
        bildir("firma:" + anahtar, "sure", baslik, _birlestir(_ad(p), f"Bitiş {tarih}"), p["id"], f"#davet/{davet_id}")
        _firmaya_genis("firma:" + anahtar, baslik, f"Bitiş tarihi {tarih}. Son durumu portala yazın.", p, f"#davet/{davet_id}")
    return 1


def _teklif_uyarisi(p: dict) -> int:
    with V.baglan() as c:
        if not _iz_al(c, f"proje:{p['id']}:teklif3"):
            return 0
        sahip = _sahip_alici(c, p["sahip_tur"], p["sahip_id"])
    bildir("ostim", "sure", "Teklif 3 gündür müşteride", _birlestir(_ad(p), "Müşteri henüz karar vermedi"), p["id"],
           _panel_link(p["id"]))
    bildir(sahip, "sure", "Teklifiniz onayınızı bekliyor",
           _birlestir(_ad(p), "Teklifi inceleyip onaylayabilir ya da reddedebilirsiniz"), p["id"], f"#talep/{p['id']}")
    return 1


def uyari_tara(simdi: float | None = None) -> int:
    """Davet cevap süresi (24 sa kala, geçti), proje bitişi (3 gün, 1 gün, geçti), 3 gündür müşteride bekleyen teklif.
    Her uyarı uyari_izi anahtarıyla bir kez üretilir. Üretilen uyarı sayısını döner."""
    simdi = simdi or V.simdi()
    bugun = datetime.fromtimestamp(simdi, V.TZ).date()
    acik = ",".join("?" * len(V.CEVAP_ACIK_DURUM))
    with V.baglan() as c:
        davetler = [dict(r) for r in c.execute(
            "select d.id, d.proje_id, d.firma_anahtar, d.firma_ad, d.cevap_son, d.olusturma, p.kod, p.baslik "
            f"from davet d join proje p on p.id=d.proje_id where d.durum='bekliyor' and p.durum in ({acik})",
            V.CEVAP_ACIK_DURUM)]
        projeler = [dict(r) for r in c.execute(
            "select id, kod, baslik, durum, bitis, sahip_tur, sahip_id, teklif_tarih from proje "
            "where durum in ('firmalara_soruldu', 'teklif_musteride', 'uretimde')")]
    sayi = 0
    for d in davetler:
        sayi += _davet_uyarisi(d, simdi, bugun)
    for p in projeler:
        sayi += _bitis_uyarisi(p, bugun)
        if p["durum"] == "teklif_musteride" and p["teklif_tarih"] and simdi - p["teklif_tarih"] >= 3 * 86400:
            sayi += _teklif_uyarisi(p)
    return sayi


EK_TARAMA: list = []          # öteki modüllerin zamanlı taramaları (sp_uretim_haber ekler)


def _uyari_dongu() -> None:
    time.sleep(60)
    while True:
        for tara in list(EK_TARAMA):
            try:
                tara()
            except Exception:
                log.exception("Ek tarama hata verdi")
        try:
            uyari_tara()
            with V.baglan() as c:
                bekleyen = c.execute("select 1 from eposta where durum='bekliyor' limit 1").fetchone()
            if bekleyen:              # yeniden başlatmadan önce kuyrukta kalanlar
                _is_baslat("eposta", _gonderici_dongu)
                _EPOSTA_UYAN.set()
            with V.baglan() as c:
                bekleyen = c.execute("select 1 from wa_kuyruk where durum='bekliyor' limit 1").fetchone()
            if bekleyen:
                _is_baslat("wa", _wa_dongu)
        except Exception:
            log.exception("Zamanlı uyarı taraması hata verdi")
        time.sleep(UYARI_SN)
