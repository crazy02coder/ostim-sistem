"""Panel asistanı: Gemini Live ile sesli/yazılı konuşan, panelin kendi verisini araçlarla okuyan asistan.

Tarayıcı ↔ /api/panel/asistan (WebSocket) ↔ Gemini Live. Anahtar yalnız sunucuda (data/gemini_key) kalır.
Tarayıcıdan: ikili mesaj = 16 kHz mono PCM16 mikrofon sesi; metin mesaj = JSON {"tur": "metin"|"ses-bitti", ...}.
Tarayıcıya: ikili mesaj = 24 kHz PCM16 asistan sesi; metin mesaj = JSON {"tur": "hazir"|"sen"|"asistan"|"bitti"|
"kesildi"|"arac"|"eylem"|"hata", ...}. Araçlar yalnız okur; veri değiştiren ya da dışarı gönderen araç yoktur.
"""
import asyncio
import json
import os
import re
import time
import urllib.parse

from fastapi import APIRouter, WebSocket
from starlette.concurrency import run_in_threadpool

M = None   # main modülü (kur ile)
router = APIRouter()

MODEL = os.environ.get("ASISTAN_MODEL", "models/gemini-2.5-flash-native-audio-preview-12-2025")
SES = os.environ.get("ASISTAN_SES", "Charon")
KUMELER = {"ossa": "Savunma ve havacılık", "htk": "Haberleşme teknolojileri", "isim": "İş ve inşaat makineleri",
           "medikal": "Medikal", "enerji": "Enerji", "kaucuk": "Kauçuk", "arus": "Raylı sistemler"}
SAYFALAR = {"genel": "Genel bakış", "radar": "Zincir radarı", "projeler": "Sipariş projeleri", "uretim": "Üretim",
            "kapasite": "Kapasite", "odemeler": "Ödemeler", "karne": "Firma karnesi", "rapor": "Aylık rapor",
            "firmalar": "Firma rehberi", "kumeler": "Kümeler", "ag": "Gizli küme ağı", "kirilgan": "Kırılgan halkalar",
            "isilan": "İş ilanları", "haberler": "Haberler", "isler": "Zamanlanmış işler",
            "vakif-marka": "Vakıf: marka koruma", "vakif-dayanisma": "Vakıf: dayanışma (zor durumdaki üyeler)",
            "vakif-istirak": "Vakıf: iştirakler", "vakif-arsiv": "Vakıf arşivine soru"}
DURUMLAR = {"riskli": "risk kaydı olan", "profil": "web sitesi açık", "kopru": "iki ya da daha çok kümede",
            "site-kapali": "web sitesi kapalı", "kunyesiz": "künye bilgisi eksik"}
ATLA = {"logo", "gorseller", "gorsel", "html", "ham", "metin_ham", "kaynaklar", "okuma", "zincir_ham"}


def kur(ana):
    global M
    M = ana


def _anahtar() -> str:
    try:
        return (M.VERI / "gemini_key").read_text().strip()
    except OSError:
        return ""


# ---------------- araçlar ----------------
def _kirp(x, d=0):
    if isinstance(x, dict):
        return {k: _kirp(v, d + 1) for k, v in list(x.items())[:40] if k not in ATLA and v not in (None, "", [], {})}
    if isinstance(x, (list, tuple)):
        return [_kirp(v, d + 1) for v in list(x)[: (12 if d < 2 else 6)]]
    if isinstance(x, str):
        return x[:500]
    return x


def _json(x, sinir=9000) -> str:
    s = json.dumps(_kirp(x), ensure_ascii=False, default=str)
    return s if len(s) <= sinir else s[:sinir] + " …(kısaltıldı)"


def _firma_kisa(f: dict) -> dict:
    return {k: f.get(k) for k in ("ad", "anahtar", "kumeler", "sektorler", "yetenekler", "sertifikalar", "telefon",
                                  "eposta", "web", "risk", "son_risk")}


def _hash(sayfa: str, **p) -> str:
    p = {k: v for k, v in p.items() if v}
    return sayfa + ("?" + urllib.parse.urlencode(p) if p else "")


def _sade(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _sertifika_adi(s: str) -> str:
    """'AS9100', '9001' gibi söylenişleri paneldeki tam sertifika adına çevirir ('AS 9100', 'ISO 9001')."""
    s = s.strip()
    if not s:
        return ""
    adlar = [x["ad"] for x in M.panel_firmalar(boyut=1)["yuzler"]["sertifika"]]
    hedef = _sade(s)
    return next((a for a in adlar if _sade(a) == hedef), None) or next((a for a in adlar if hedef and hedef in _sade(a)), None) or s


def a_firma_ara(sorgu="", kume="", sertifika="", durum="", sirala="ad", **_):
    kume = kume if kume in KUMELER else ""
    durum = durum if durum in DURUMLAR else ""
    sirala = sirala if sirala in ("ad", "kume", "risk", "sertifika") else "ad"
    sertifika = _sertifika_adi(sertifika)
    r = M.panel_firmalar(q=sorgu.strip(), kume=kume, sertifika=sertifika, durum=durum, sirala=sirala, sayfa=1, boyut=10)
    sonuc = {"toplam": r["toplam"], "ilk_10": [_firma_kisa(f) for f in r["firmalar"]]}
    return _json(sonuc), {"eylem": "git", "hash": _hash("firmalar", q=sorgu.strip(), kume=kume, sertifika=sertifika,
                                                        durum=durum, sirala="" if sirala == "ad" else sirala)}


def a_firma_ac(ad="", anahtar="", **_):
    if not anahtar:
        r = M.panel_firmalar(q=ad.strip(), sayfa=1, boyut=3)
        if not r["firmalar"]:
            return json.dumps({"hata": f"'{ad}' adlı firma bulunamadı."}, ensure_ascii=False), None
        anahtar = r["firmalar"][0]["anahtar"]
    try:
        d = M.panel_firma(anahtar=anahtar)
    except Exception as e:
        return json.dumps({"hata": f"Firma açılamadı: {getattr(e, 'detail', e)}"}, ensure_ascii=False), None
    return _json(d), {"eylem": "firma", "anahtar": anahtar}


def a_genel_durum(**_):
    return _json(M.panel_genel()), {"eylem": "git", "hash": "genel"}


def a_portal_durumu(_u=None, **_):
    return _json(M._siparis.panel_sp_ozet(_u)), None


def a_kume_analizi(**_):
    return _json(M.panel_kume_analiz()), {"eylem": "git", "hash": "kumeler"}


def a_bilgi_ara(soru="", **_):
    metin = M._firma_baglam(soru.strip(), zorla=True) if soru.strip() else ""
    return (metin[:9000] or "Bu soruyla ilgili kayıt bulunamadı."), None


def a_sayfa_ac(sayfa="", **_):
    if sayfa not in SAYFALAR:
        return json.dumps({"hata": "Böyle bir sayfa yok.", "sayfalar": list(SAYFALAR)}, ensure_ascii=False), None
    return json.dumps({"acildi": SAYFALAR[sayfa]}, ensure_ascii=False), {"eylem": "git", "hash": sayfa}


ARAC_FN = {"firma_ara": a_firma_ara, "firma_ac": a_firma_ac, "genel_durum": a_genel_durum,
           "portal_durumu": a_portal_durumu, "kume_analizi": a_kume_analizi, "bilgi_ara": a_bilgi_ara,
           "sayfa_ac": a_sayfa_ac}


def _s(aciklama, enum=None):
    d = {"type": "STRING", "description": aciklama}
    if enum:
        d["enum"] = list(enum)
    return d


ARACLAR = [
    {"name": "firma_ara", "description": "OSTİM firma rehberinde firma arar, sayıyı ve ilk 10 firmayı döndürür; listeyi panelde ekranda da açar. "
     "Faaliyet alanı, ürün, firma adı, küme, sertifika ya da risk durumuna göre filtreler.",
     "parameters": {"type": "OBJECT", "properties": {
         "sorgu": _s("Firma adı, faaliyet alanı ya da sektör kelimesi (ör. 'kablaj', 'CNC'). Boş bırakılabilir."),
         "kume": _s("Küme kodu: " + ", ".join(f"{k}={v}" for k, v in KUMELER.items()), KUMELER),
         "sertifika": _s("Sertifika adı ya da numarası (ör. 'AS9100', '9001')."),
         "durum": _s("Durum filtresi: " + ", ".join(f"{k}={v}" for k, v in DURUMLAR.items()), DURUMLAR),
         "sirala": _s("Sıralama", ("ad", "kume", "risk", "sertifika"))}}},
    {"name": "firma_ac", "description": "Bir firmanın tüm kaydını (iletişim, faaliyet, sertifika, kümeler, risk kayıtları) getirir ve panelde detayını açar.",
     "parameters": {"type": "OBJECT", "properties": {"ad": _s("Firma adı"), "anahtar": _s("Biliniyorsa firma anahtarı")}}},
    {"name": "genel_durum", "description": "Panelin genel bakışı: toplam firma ve ilan sayıları, haftalık ilan akışı, riskli üyeler, çalışan işler. Genel bakış sayfasını açar.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "portal_durumu", "description": "Sipariş portalının özeti: yeni talepler, teklifler, bekleyen işler, okunmamış bildirimler.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "kume_analizi", "description": "Kümelerin (savunma, medikal, raylı sistemler vb.) üye sayıları ve analizi; kümeler sayfasını açar.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "bilgi_ara", "description": "OSTİM firma kayıtları ve firma web sitelerinin arşivinde (89 bin sayfa) serbest arama yapar; "
     "'kim X üretiyor', 'X yapan firmalar', bir firmanın ne yaptığı, ürünleri ve projeleri gibi sorular için alıntılı bilgi döndürür. "
     "Konuşulan bir firma hakkındaysa soruya HER ZAMAN firmanın adını da yaz (örnek: 'ARCA Yazılım EVO Destek Sistemi'); "
     "bulunamazsa farklı kelimelerle bir kez daha dene.",
     "parameters": {"type": "OBJECT", "properties": {"soru": _s("Aranacak soru, Türkçe")}, "required": ["soru"]}},
    {"name": "sayfa_ac", "description": "Paneldeki bir sayfayı ekranda açar.",
     "parameters": {"type": "OBJECT", "properties": {"sayfa": _s(", ".join(f"{k}={v}" for k, v in SAYFALAR.items()), SAYFALAR)},
                    "required": ["sayfa"]}},
]


def _sistem(u: dict) -> str:
    gun = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    t = time.localtime()
    return (
        f"Bugün {t.tm_mday:02d}.{t.tm_mon:02d}.{t.tm_year} {gun[t.tm_wday]}, saat {t.tm_hour:02d}:{t.tm_min:02d}.\n"
        "Sen OSTİM yönetim panelinin sesli asistanısın. Panel kullanıcısı OSTİM yönetimidir (başkan Orhan Aydın ve ekibi); "
        f"şu an konuşan kullanıcı: {u['ad']}.\n"
        "Kurallar:\n"
        "- Kısa, net ve saygılı konuş; kullanıcıya 'efendim' diye hitap et. Sesli konuştuğun için uzun liste okuma: "
        "en önemli 3-5 maddeyi söyle, gerisinin ekranda olduğunu belirt.\n"
        "- Kullanıcı hangi dilde konuşursa o dilde cevap ver; varsayılan Türkçe.\n"
        "- OSTİM, firmalar, siparişler, kümeler hakkındaki her bilgiyi araçlardan al; araç sonucunda olmayan sayı, "
        "firma ya da bilgi uydurma. Bulamazsan bulamadığını söyle.\n"
        "- Firma listesi, firma detayı ya da sayfa istendiğinde ilgili aracı çağır; araç ekranda da açar.\n"
        "- Veri değiştiremez, kimseye mesaj ya da e-posta gönderemezsin; böyle bir istek gelirse panelden nasıl "
        "yapılacağını söyle.\n"
        "- Risk kayıtları gizli yönetim bilgisidir; sadece sorulursa söyle."
    )


# ---------------- WebSocket köprüsü ----------------
@router.websocket("/api/panel/asistan")
async def asistan(ws: WebSocket):
    u = M._kullanici(ws)
    koken, host = ws.headers.get("origin", ""), ws.headers.get("host", "")
    if not u or (koken and urllib.parse.urlparse(koken).netloc != host):
        await ws.close(code=4401)
        return
    await ws.accept()

    async def yolla(**d):
        try:
            await ws.send_text(json.dumps(d, ensure_ascii=False))
        except Exception:
            pass

    anahtar = _anahtar()
    if not anahtar:
        await yolla(tur="hata", metin="Gemini anahtarı tanımlı değil (sunucuda data/gemini_key).")
        await ws.close()
        return
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        await yolla(tur="hata", metin="Sunucuda google-genai paketi kurulu değil.")
        await ws.close()
        return

    istemci = genai.Client(api_key=anahtar, http_options={"api_version": "v1beta"})
    ayar = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        input_audio_transcription={},
        output_audio_transcription={},
        system_instruction=_sistem(u),
        tools=[{"function_declarations": ARACLAR}],
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
        speech_config=types.SpeechConfig(
            language_code="tr-TR",
            voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=SES))),
    )
    try:
        async with istemci.aio.live.connect(model=MODEL, config=ayar) as s:
            await yolla(tur="hazir")

            async def tarayicidan():
                while True:
                    m = await ws.receive()
                    if m["type"] == "websocket.disconnect":
                        return
                    if m.get("bytes"):
                        await s.send_realtime_input(audio=types.Blob(data=m["bytes"], mime_type="audio/pcm;rate=16000"))
                    elif m.get("text"):
                        try:
                            d = json.loads(m["text"])
                        except ValueError:
                            continue
                        if d.get("tur") == "metin" and str(d.get("metin", "")).strip():
                            await s.send_realtime_input(text=str(d["metin"])[:2000])
                        elif d.get("tur") == "ses-bitti":
                            await s.send_realtime_input(audio_stream_end=True)

            async def modelden():
                while True:
                    async for r in s.receive():
                        if r.data:
                            await ws.send_bytes(r.data)
                        sc = r.server_content
                        if sc:
                            if sc.input_transcription and sc.input_transcription.text:
                                await yolla(tur="sen", metin=sc.input_transcription.text)
                            if sc.output_transcription and sc.output_transcription.text:
                                await yolla(tur="asistan", metin=sc.output_transcription.text)
                            if sc.interrupted:
                                await yolla(tur="kesildi")
                            if sc.turn_complete:
                                await yolla(tur="bitti")
                        if r.tool_call:
                            yanit = []
                            for fc in r.tool_call.function_calls or []:
                                await yolla(tur="arac", ad=fc.name)
                                fn = ARAC_FN.get(fc.name)
                                try:
                                    sonuc, eylem = (await run_in_threadpool(fn, _u=u, **dict(fc.args or {}))) if fn else \
                                        (json.dumps({"hata": "bilinmeyen araç"}), None)
                                except Exception as e:
                                    print("asistan araç:", fc.name, type(e).__name__, e)
                                    sonuc, eylem = json.dumps({"hata": "Araç çalışırken hata oluştu."}, ensure_ascii=False), None
                                if eylem:
                                    await yolla(tur="eylem", **eylem)
                                yanit.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"sonuc": sonuc}))
                            await s.send_tool_response(function_responses=yanit)
                        if r.go_away:
                            await yolla(tur="yeniden")

            gorevler = [asyncio.create_task(tarayicidan()), asyncio.create_task(modelden())]
            bitti, kalan = await asyncio.wait(gorevler, return_when=asyncio.FIRST_COMPLETED)
            for g in kalan:
                g.cancel()
            for g in bitti:
                if g.exception() and not isinstance(g.exception(), asyncio.CancelledError):
                    raise g.exception()
    except Exception as e:
        ad = type(e).__name__
        if ad not in ("WebSocketDisconnect", "ConnectionClosedOK", "CancelledError"):
            print("asistan:", ad, str(e)[:300])
            await yolla(tur="hata", metin="Asistan bağlantısı kesildi. Tekrar bağlanmayı dene.")
    try:
        await ws.close()
    except Exception:
        pass
