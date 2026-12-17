"""WhatsApp'a bağlı cihaz olarak bağlanma (QR) ve "Kendine mesaj" sohbetinde @OSTIMAI botu.

AkademikIz'deki düzenin aynısı: neonize (whatsmeow) tarayıcı açmadan WhatsApp Web protokolüyle bağlanır.
Telefonda WhatsApp → Bağlı cihazlar → Cihaz bağla ile paneldeki QR okutulur; oturum data/whatsapp.db'de saklanır,
sunucu yeniden başlayınca QR gerekmez. Yalnız bağlı hesabın kendi sohbeti ("Kendine mesaj") dinlenir;
başka kişilerden ya da gruplardan gelen mesajlar okunmaz. Bot "@OSTIMAI" ile başlayan mesajlara cevap verir,
cevapları BOT_MARK ile başlar (kendi cevabına cevap vermez).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path

import ag

log = logging.getLogger(__name__)
DB = ag.VERI / "whatsapp.db"
AYAR = ag.VERI / "whatsapp.json"     # {"hitap": "Orhan başkanım"}

# state: off (bağlı değil) | connecting | qr (okutulmayı bekliyor) | ready | error
_state: dict = {"state": "off", "qr": "", "qr_at": 0.0, "phone": "", "lid": "", "error": ""}
_client = None
_lock = asyncio.Lock()
_WHY = {"text": ""}
HANDLER = None              # async (metin) -> None; main.py bağlar
BOT_MARK = "🏭 "            # botun cevapları bununla başlar
_SENT: list[str] = []       # botun gönderdiği mesaj kimlikleri (döngü önleme)
_STARTED = {"at": 0.0}
KAYIT: list[dict] = []      # son mesajlar (panelde gösterilir): {zaman, yon, metin}


def ayar() -> dict:
    try:
        return json.loads(AYAR.read_text())
    except Exception:
        return {}


def ayar_kaydet(a: dict):
    AYAR.parent.mkdir(parents=True, exist_ok=True)
    AYAR.write_text(json.dumps(a, ensure_ascii=False))
    os.chmod(AYAR, 0o600)


def not_dus(yon: str, metin: str):
    KAYIT.append({"zaman": time.time(), "yon": yon, "metin": metin[:600]})
    del KAYIT[:-60]


def available() -> bool:
    try:
        import neonize  # noqa: F401
        import segno  # noqa: F401
        _WHY["text"] = ""
        return True
    except Exception as exc:  # noqa: BLE001 — paket ya da yerel kütüphane yok
        _WHY["text"] = "paket kurulu değil" if isinstance(exc, ModuleNotFoundError) else str(exc)[:160]
        return False


def paired() -> bool:
    return DB.exists() and DB.stat().st_size > 0


def status() -> dict:
    out = {k: _state[k] for k in ("state", "error")}
    phone = _state["phone"]
    out["phone"] = f"+{phone[:2]} {phone[2:5]} ••• {phone[-2:]}" if len(phone) > 7 else phone
    out["qr"] = _state["qr"] if _state["state"] == "qr" and time.time() - _state["qr_at"] < 60 else ""
    out["available"] = available()
    out["why"] = _WHY["text"]
    out["paired"] = paired()
    out["hitap"] = ayar().get("hitap", "")
    out["kayit"] = KAYIT[-30:]
    return out


def ready() -> bool:
    return _state["state"] == "ready" and _client is not None


def _set(**kw) -> None:
    _state.update(kw)


async def connect() -> dict:
    """Bağlanır; oturum yoksa QR üretir (status()["qr"] → SVG data URI)."""
    global _client
    async with _lock:
        if _client is not None and _state["state"] in ("connecting", "qr", "ready"):
            return status()
        if not available():
            _set(state="error", error="WhatsApp bileşeni (neonize) kurulu değil.")
            return status()
        import segno
        from neonize.aioze.client import NewAClient
        from neonize.events import ConnectedEv, DisconnectedEv, LoggedOutEv, MessageEv, PairStatusEv, TemporaryBanEv
        from neonize.proto.waCompanionReg.WAWebProtobufsCompanionReg_pb2 import DeviceProps

        DB.parent.mkdir(parents=True, exist_ok=True)
        client = NewAClient(str(DB), props=DeviceProps(os="OSTIMAI", platformType=DeviceProps.DESKTOP))

        async def on_qr(_c, data: bytes):
            _set(state="qr", qr=segno.make_qr(data).svg_data_uri(scale=6, border=2), qr_at=time.time(), error="")

        async def on_connected(c, _ev):
            phone, lid = "", ""
            try:
                me = await c.get_me()
                phone = me.JID.User
                try:
                    lid = me.LID.User      # yeni sürümlerde kendi sohbet LID ile gelir
                except Exception:  # noqa: BLE001
                    lid = ""
            except Exception:  # noqa: BLE001
                log.exception("WhatsApp: kendi numara okunamadı")
            _STARTED["at"] = _STARTED["at"] or time.time()
            _set(state="ready", qr="", phone=phone, lid=lid, error="")
            not_dus("sistem", "WhatsApp bağlandı")

        async def on_pair(_c, ev):
            if getattr(ev, "Error", ""):
                _set(state="error", error=f"Eşleştirme başarısız: {ev.Error}")

        async def on_logged_out(_c, _ev):
            await _drop(forget=True)
            _set(state="off", error="WhatsApp oturumu telefondan kapatıldı; yeniden bağlayın.")

        async def on_disconnected(_c, _ev):
            if _state["state"] == "ready":
                _set(state="connecting")   # whatsmeow kendiliğinden yeniden bağlanır

        async def on_ban(_c, ev):
            _set(state="error", error=f"WhatsApp geçici olarak engelledi ({getattr(ev, 'Code', '')}).")

        async def on_message(_c, ev):
            try:
                info, src = ev.Info, ev.Info.MessageSource
                me = {x for x in (_state.get("phone"), _state.get("lid")) if x}
                if not src.IsFromMe or src.IsGroup or src.Chat.User not in me or info.ID in _SENT:
                    return
                ts = info.Timestamp / 1000 if info.Timestamp > 1e11 else info.Timestamp
                if ts and ts < _STARTED["at"] - 30:      # bağlanırken gelen eski mesajlar cevaplanmaz
                    return
                m = ev.Message
                text = (m.conversation or m.extendedTextMessage.text or "").strip()
                if not text or text.startswith(BOT_MARK.strip()) or HANDLER is None:
                    return
                asyncio.create_task(HANDLER(text))
            except Exception:  # noqa: BLE001 — tek mesajın hatası bağlantıyı düşürmez
                log.exception("WhatsApp: mesaj işlenemedi")

        client.event(MessageEv)(on_message)
        client.qr(on_qr)
        client.event(ConnectedEv)(on_connected)
        client.event(PairStatusEv)(on_pair)
        client.event(LoggedOutEv)(on_logged_out)
        client.event(DisconnectedEv)(on_disconnected)
        client.event(TemporaryBanEv)(on_ban)
        _client = client
        _set(state="connecting", error="", qr="")
        try:
            task = await client.connect()
        except Exception as exc:  # noqa: BLE001
            _client = None
            _set(state="error", error=f"Bağlanılamadı ({type(exc).__name__}).")
            return status()

        def done(t: asyncio.Task):
            if t.cancelled():
                return
            exc = t.exception()
            if exc and _client is client:
                _set(state="error", error=f"Bağlantı kapandı ({type(exc).__name__}: {str(exc)[:120]}).")
        task.add_done_callback(done)
        return status()


async def _self_jid():
    if not ready():
        raise RuntimeError("WhatsApp bağlı değil (panel → WhatsApp → Bağla).")
    from neonize.utils.jid import build_jid
    phone = _state["phone"]
    if not phone:
        me = await _client.get_me()
        phone = me.JID.User
        _set(phone=phone)
    return build_jid(phone)


def _sakla(resp):
    _SENT.append(getattr(resp, "ID", ""))
    del _SENT[:-200]


async def reply(text: str) -> None:
    """Kendi sohbete cevap (uzun metin WhatsApp sınırına göre parçalanır)."""
    jid = await _self_jid()
    text = text.strip()
    not_dus("giden", text)
    while text:
        part, text = text[:3500], text[3500:]
        if text and "\n" in part:
            cut = part.rfind("\n")
            part, text = part[:cut], part[cut + 1:] + text
        _sakla(await asyncio.wait_for(_client.send_message(jid, BOT_MARK + part), 30))


def numara(telefon: str) -> str:
    """Türkiye numarasını WhatsApp biçimine çevirir (905xxxxxxxxx); olmazsa ''."""
    s = "".join(ch for ch in str(telefon or "") if ch.isdigit())
    if s.startswith("00"):
        s = s[2:]
    if len(s) == 11 and s.startswith("0"):
        s = "90" + s[1:]
    elif len(s) == 10 and s.startswith("5"):
        s = "90" + s
    return s if 11 <= len(s) <= 15 else ""


async def gonder_numara(telefon: str, text: str) -> None:
    """Başka bir numaraya düz mesaj (sipariş portalı bildirimi)."""
    if not ready():
        raise RuntimeError("WhatsApp bağlı değil.")
    no = numara(telefon)
    if not no:
        raise ValueError("Geçersiz telefon numarası.")
    from neonize.utils.jid import build_jid
    text = text.strip()[:3500]
    not_dus("giden", f"[{no}] {text}")
    _sakla(await asyncio.wait_for(_client.send_message(build_jid(no), text), 30))


async def belge(yol: Path, ad: str, aciklama: str = "") -> None:
    """PDF'i kendi sohbete belge olarak gönderir."""
    jid = await _self_jid()
    veri = Path(yol).read_bytes()
    not_dus("giden", f"[PDF] {ad}")
    try:
        resp = await asyncio.wait_for(_client.send_document(jid, veri, caption=BOT_MARK + aciklama, filename=ad,
                                                            mimetype="application/pdf"), 60)
    except TypeError:   # eski neonize: önce mesajı kur
        msg = await _client.build_document_message(veri, caption=BOT_MARK + aciklama, filename=ad, mimetype="application/pdf")
        resp = await asyncio.wait_for(_client.send_message(jid, msg), 60)
    _sakla(resp)


async def konum(lat: float, lon: float, ad: str, adres: str) -> None:
    """Haritada açılan konum mesajı."""
    jid = await _self_jid()
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import LocationMessage, Message
    msg = Message(locationMessage=LocationMessage(degreesLatitude=lat, degreesLongitude=lon, name=ad[:100], address=adres[:200]))
    not_dus("giden", f"[Konum] {ad}")
    _sakla(await asyncio.wait_for(_client.send_message(jid, msg), 30))


async def _drop(forget: bool = False) -> None:
    global _client
    client, _client = _client, None
    if client is not None:
        for step in ("disconnect", "stop"):
            try:
                await asyncio.wait_for(getattr(client, step)(), 5)
            except Exception:  # noqa: BLE001
                pass
    if forget:
        for path in (DB, DB.with_name(DB.name + "-wal"), DB.with_name(DB.name + "-shm")):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.warning("WhatsApp oturum dosyası silinemedi: %s", path)


async def logout() -> dict:
    """Bağlı cihazı WhatsApp'tan çıkarır ve yerel oturumu siler."""
    if _client is not None and _state["state"] == "ready":
        try:
            await asyncio.wait_for(_client.logout(), 10)
        except Exception:  # noqa: BLE001
            log.warning("WhatsApp çıkışı sunucuya iletilemedi; yerel oturum yine de silinir")
    await _drop(forget=True)
    _set(state="off", qr="", phone="", error="")
    return status()


async def shutdown() -> None:
    await _drop(forget=False)
