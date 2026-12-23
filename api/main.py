import asyncio
import io
import ipaddress
import json
import os
import socket
import platform
import threading
import urllib.error
import urllib.parse
import urllib.request
import re
import sqlite3
import time
import uuid
import subprocess
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import secrets

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool


class UTF8JSON(JSONResponse):
    # Safari, charset yazmayınca JSON'u latin-1 sanıp Türkçe harfleri bozuyor.
    media_type = "application/json; charset=utf-8"


ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
VERI = Path(os.environ.get("OSTIM_DATA") or ROOT / "data")   # sunucuda ROOT/data
DB = VERI / "ostim.db"
UPLOADS = VERI / "uploads"
MODEL_CFG = VERI / "model.json"   # {"url": "https://...trycloudflare.com", "model": "..."}

SYSTEM = ("Sen OSTİM Organize Sanayi Bölgesi'nin yapay zekâ asistanı OSTIMAI'sin. Türkçe, kısa ve açık cevap ver "
          "(en fazla 4-5 cümle). Cevabın sesli de okunabilir: madde işareti, tablo, emoji kullanma. "
          "Soruyla birlikte OSTİM firma kayıtları verilirse yalnızca onlara dayan, firma sayarken en fazla 6 ad ver; "
          "kayıtlarda olmayan firma adı uydurma. Kayıt verilmediyse belirli firma adı verme, bilmiyorsan söyle.")


def ask_model(q: str, system: str | None = None, gorseller: list | None = None):
    """Kaggle'daki Ollama'ya sorar (gorseller: base64 JPEG; gemma3 gibi görsel okuyan modelde). Olmazsa None."""
    try:
        cfg = json.loads(MODEL_CFG.read_text())
    except Exception:
        return None
    um = {"role": "user", "content": q}
    if gorseller:
        um["images"] = gorseller
    body = json.dumps({"model": cfg["model"], "stream": False, "think": False,
                       "messages": [{"role": "system", "content": system or SYSTEM}, um],
                       "options": {"temperature": 0.4, "num_predict": 400}}).encode()
    req = urllib.request.Request(cfg["url"].rstrip("/") + "/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            txt = json.loads(r.read())["message"]["content"]
    except Exception:
        return None
    if "</think>" in txt:
        txt = txt.split("</think>", 1)[1]
    return txt.strip() or None


import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_bulucu as _bulucu  # noqa: E402
import site_arsiv as _arsiv  # noqa: E402
import uni_kadro as _uni_kadro
import cokdil as _cokdil  # noqa: E402
import vektor as _vektor  # noqa: E402
_vektor.kur(VERI)


def ask_bulucu(q: str, system: str | None = None, gorseller: list | None = None):
    return _bulucu.sor_hizli([{"role": "system", "content": system or SYSTEM}, {"role": "user", "content": q}], gorseller)[0]


def _json_ollama(mesaj: list, sema: dict):
    try:
        cfg = json.loads(MODEL_CFG.read_text())
    except Exception:
        return None
    body = json.dumps({"model": cfg["model"], "stream": False, "think": False, "messages": mesaj, "format": sema,
                       "options": {"temperature": 0.2, "num_predict": 700}}).encode()
    req = urllib.request.Request(cfg["url"].rstrip("/") + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read())["message"]["content"].strip() or None
    except Exception:
        return None


def _json_bulucu(mesaj: list, sema: dict):
    return _bulucu.sor_hizli(mesaj, sema=sema, max_token=900, isi=0.2)[0]


AI_CFG = VERI / "ai.json"   # {"birincil": "bahadirai" | "bulucu"}


def _birincil() -> str:
    try:
        b = json.loads(AI_CFG.read_text()).get("birincil")
    except Exception:
        b = None
    return "bulucu" if b in ("bulucu", "gemini") else "bahadirai"   # eski "gemini" seçimi Finder'a geçer


def ask_any(q: str, system: str | None = None, gorseller: list | None = None):
    # Panelde seçilen AI önce; cevap veremezse (ya da model görsel okuyamıyorsa) diğeri yedek
    if _birincil() == "bulucu":
        return ask_bulucu(q, system, gorseller) or ask_model(q, system, gorseller)
    return ask_model(q, system, gorseller) or ask_bulucu(q, system, gorseller)


GORSEL_UZ = {"png", "jpg", "jpeg", "webp"}
DOSYA_METIN = 12000        # modele giden belge metni sınırı (harf); bağlam penceresi 8 bin token


def _xml_metin(veri: bytes, etiket: str, ayrac: str) -> str:
    import xml.etree.ElementTree as ET
    kok = ET.fromstring(veri)
    parca = []
    for el in kok.iter():
        if el.tag.endswith("}" + etiket) and el.text:
            parca.append(el.text)
        elif el.tag.endswith(ayrac):
            parca.append("\n")
    return "".join(parca)


def _dosya_icerik(yol: Path, ad: str) -> tuple[str, str | None]:
    """(belge metni, base64 JPEG görsel). Okunamayan dosyada ('', None)."""
    import base64
    import zipfile
    uz = ad.rsplit(".", 1)[-1].lower() if "." in ad else ""
    try:
        if uz in GORSEL_UZ:
            from PIL import Image
            im = Image.open(yol)
            im.thumbnail((1600, 1600))
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=85)
            return "", base64.b64encode(buf.getvalue()).decode()
        if uz == "pdf":
            from pypdf import PdfReader
            okuyucu = PdfReader(str(yol))
            metin = ""
            for sayfa in okuyucu.pages[:40]:
                metin += (sayfa.extract_text() or "") + "\n"
                if len(metin) > DOSYA_METIN:
                    break
            return metin, None
        if uz == "docx":
            with zipfile.ZipFile(yol) as z:
                return _xml_metin(z.read("word/document.xml"), "t", "}p"), None
        if uz == "xlsx":
            with zipfile.ZipFile(yol) as z:
                ortak = []
                if "xl/sharedStrings.xml" in z.namelist():
                    import xml.etree.ElementTree as ET
                    for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
                        ortak.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
                import xml.etree.ElementTree as ET
                satirlar = []
                for f in sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[:5]:
                    for row in ET.fromstring(z.read(f)).iter():
                        if not row.tag.endswith("}row"):
                            continue
                        hucre = []
                        for c in row:
                            v = next((x.text for x in c if x.tag.endswith("}v")), None)
                            if v is None:
                                v = "".join(t.text or "" for t in c.iter() if t.tag.endswith("}t"))
                            elif c.get("t") == "s" and v.isdigit() and int(v) < len(ortak):
                                v = ortak[int(v)]
                            hucre.append(v or "")
                        if any(hucre):
                            satirlar.append(" | ".join(hucre))
                    if sum(map(len, satirlar)) > DOSYA_METIN:
                        break
                return "\n".join(satirlar), None
        if uz in ("csv", "txt"):
            ham = yol.read_bytes()[:200_000]
            for enc in ("utf-8", "cp1254", "latin-1"):
                try:
                    return ham.decode(enc), None
                except UnicodeDecodeError:
                    continue
    except Exception as e:
        print("dosya okunamadı:", ad, type(e).__name__, e)
    return "", None


# Devam sorusu: "peki kimdir", "telefonu ne", "onun ödülleri", "ben X dedim". Konusu önceki sorudadır.
_DEVAM_BAS = re.compile(r"^\W*(?:peki|ya|ee+|e|hani|ama|hayır|yok|yani|başka|daha|tamam da|iyi de)\b", re.I)
_DEVAM_IZ = re.compile(r"\b(?:onun|ona|onu|onlar\w*|bunun|bunu|bunlar\w*|kendisi\w*|aynı|dedim|dedin|diyorsun|demiştim|sordum|yanlış|bahset\w*|"
                       r"detay\w*|devam|o kişi|bu kişi|o firma|bu firma)\b", re.I)
# Yalnız bu sözlerden oluşan soru kendi konusunu taşımaz ("telefonu ne", "nerede çalışıyor")
_DEVAM_KISA = re.compile(r"^(?:kim\w*|ne|nedir|neler\w*|neyi|nere\w*|kaç\w*|hangi\w*|nasıl|neden|niye|mi|mı|mu|mü|var|varmı|varmi|yok|telefon\w*|"
                         r"numara\w*|adres\w*|e|mail\w*|e-?posta\w*|site\w*|web|internet|ödül\w*|başarı\w*|görev\w*|unvan\w*|özgeçmiş\w*|"
                         r"iletişim\w*|iş|yapar|yapıyor|yapmış|çalış\w*|genel|olarak|ve|veya|bir|biraz|daha|anlat\w*|söyle|ver|göster|bilgi\w*|"
                         r"yaş\w*|mezun\w*|okul\w*|yıl\w*|zaman|kur\w*|sahibi|müdürü|başkanı|üye\w*|ürün\w*|belge\w*|sertifika\w*)$", re.I)
_KENDI_KONU = re.compile(r"ostim|firma|üret|yapan|satan|küme|üniversite|fakülte|bölüm|sanayi|arıyorum|lazım", re.I)


def _devam_konusu(q: str, onceki: list) -> str:
    """q bir devam sorusuysa konusunu taşıyan önceki kullanıcı sorusu, değilse boş."""
    def devam(x):
        x = x.strip()
        if _DEVAM_IZ.search(x):
            return True
        if _KENDI_KONU.search(x) or re.search(r"(?:^|\s)[A-ZÇĞİÖŞÜ][a-zçğıöşü]+\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]", x):   # kendi konusu ya da ad soyad var
            return False
        return bool(_DEVAM_BAS.search(x) or all(_DEVAM_KISA.match(w) for w in re.findall(r"[\w-]+", x.lower())))
    if not onceki or not devam(q):
        return ""
    return next((x.strip()[:200] for x in reversed(onceki) if not devam(x)), onceki[0].strip()[:200])


def ajan_cevap(q: str, onceki: list, firma: str, konu: str = "", son_cevap: str = ""):
    """Araştırma ajanı (radar/ajan.py): panelde seçilen AI önce, cevap vermezse diğeri. Olmazsa None."""
    import ajan
    sira = (_json_bulucu, _json_ollama) if _birincil() == "bulucu" else (_json_ollama, _json_bulucu)
    for fn in sira:
        try:
            c = ajan.calis(q, onceki, firma, fn, konu, son_cevap)
        except Exception as e:
            print("ajan hata:", type(e).__name__, e)
            c = None
        if c:
            return c
    return None


START = time.time()

# Dosya sınırları (sayfadaki sınırlarla aynı)
ALLOWED = {"pdf", "doc", "docx", "xls", "xlsx", "csv", "txt", "png", "jpg", "jpeg", "webp"}
MAX_FILES = 3
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_STORE_BYTES = 2 * 1024 * 1024 * 1024

@asynccontextmanager
async def _omur(app_):
    import traceback
    try:
        _isleri_kur()          # veri çekme işleri (aşağıda tanımlı)
    except Exception:
        traceback.print_exc()
    try:   # WhatsApp: daha önce QR okutulduysa kendiliğinden bağlan (OSTIM_WA=0 kapatır; deneme sunucusu için)
        _wa.HANDLER = _wa_handle
        if os.environ.get("OSTIM_WA", "1") != "0" and _wa.paired() and _wa.available():
            asyncio.create_task(_wa.connect())
    except Exception:
        traceback.print_exc()
    yield
    try:
        await _wa.shutdown()
    except Exception:
        pass


app = FastAPI(title="OSTİM API", default_response_class=UTF8JSON, lifespan=_omur)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB / "index.html", media_type="text/html; charset=utf-8")


@app.get("/bot", include_in_schema=False)
def bot_bilgi():
    return Response("OSTIM-Radar botu: OSTİM yönetim paneli için halka açık firma ve ilan sayfalarını okur.\n"
                    "Toplu taramada robots.txt kurallarına uyar ve aynı siteye en fazla ~1 istek/sn gönderir.\n"
                    "Panelde bir yetkili tek bir firmayı açtığında o firmanın birkaç sayfası kullanıcı isteğiyle okunur.\n"
                    "Giriş, CAPTCHA ya da bot korumasını hiçbir durumda aşmaya çalışmaz; engel görürse o kaynağı atlar.\n",
                    media_type="text/plain; charset=utf-8")


@app.get("/api")
def api_root():
    return {"ad": "OSTİM API", "durum": "çalışıyor"}


@app.get("/health")
def health():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as c:
        c.execute("create table if not exists ping(t real)")
        c.execute("insert into ping values (?)", (time.time(),))
        n = c.execute("select count(*) from ping").fetchone()[0]
    return {"ok": True, "makine": platform.machine(),
            "acik_kalma_sn": int(time.time() - START), "db_ping": n}


def _store_used() -> int:
    if not UPLOADS.exists():
        return 0
    return sum(p.stat().st_size for p in UPLOADS.iterdir() if p.is_file())


async def _save(up: UploadFile, saved: list) -> dict:
    name = Path(up.filename or "dosya").name
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise HTTPException(415, f"{name} eklenmedi: PDF, Word, Excel, metin ya da görsel olmalı.")
    safe = re.sub(r"[^\w.\-]+", "_", name)[:80]
    dest = UPLOADS / f"{uuid.uuid4().hex}_{safe}"
    size = 0
    saved.append(dest)
    with dest.open("wb") as out:
        while chunk := await up.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise HTTPException(413, f"{name} 20 MB sınırını aşıyor.")
            out.write(chunk)
    return {"ad": name, "boyut": size}


# ---------------- Halka açık sohbet: üyelik ve geçmiş ----------------
UYE_CEREZ, MISAFIR_CEREZ = "ostim_uye", "ostim_misafir"
UYE_SN = 90 * 86400
MISAFIR_HAK = 3          # üyeliksiz soru hakkı; sonra hesap açılır
IP_GUNLUK = 40           # aynı IP'den üyeliksiz günlük üst sınır (çerez silinerek kötüye kullanıma karşı)
_uye_hatali: dict[str, list[float]] = {}
_kayit_ip: dict[str, list[float]] = {}
AD_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû' .-]{2,40}")
EPOSTA_RE = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,24}")


def _uye_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
    create table if not exists uyeler(id integer primary key autoincrement, ad text, soyad text, eposta text unique,
        sifre text, olusturma real, son_giris real, kvkk real);
    create table if not exists uye_oturum(token text primary key, uye integer, bitis real);
    create table if not exists misafir(id text primary key, ip text, soru integer default 0, ilk real, son real);
    create table if not exists sohbetler(id text primary key, uye integer, misafir text, baslik text, olusturma real, guncel real);
    create table if not exists sohbet_mesaj(id integer primary key autoincrement, sohbet text, rol text, metin text, zaman real);
    create index if not exists sohbet_mesaj_s on sohbet_mesaj(sohbet, id);
    create index if not exists sohbetler_u on sohbetler(uye, guncel);
    create index if not exists sohbetler_m on sohbetler(misafir, guncel);
    """)
    return c


def _ip(request: Request) -> str:
    return request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0].strip()


def _uye(request: Request) -> dict | None:
    tok = request.cookies.get(UYE_CEREZ)
    if not tok:
        return None
    with _uye_db() as c:
        r = c.execute("""select u.id, u.ad, u.soyad, u.eposta from uye_oturum o join uyeler u on u.id=o.uye
                         where o.token=? and o.bitis>?""", (tok, time.time())).fetchone()
    return dict(r) if r else None


def _misafir(request: Request) -> str:
    m = request.cookies.get(MISAFIR_CEREZ, "")
    return m if re.fullmatch(r"[A-Za-z0-9_-]{20,64}", m) else ""


def _misafir_say(c, mid: str, ip: str) -> tuple[int, int]:
    r = c.execute("select soru from misafir where id=?", (mid,)).fetchone() if mid else None
    gun = c.execute("select coalesce(sum(soru),0) from misafir where ip=? and son>?", (ip, time.time() - 86400)).fetchone()[0]
    return (r["soru"] if r else 0), gun


def _sohbet_sahibi(c, sid: str, u: dict | None, mid: str) -> bool:
    if not sid or not re.fullmatch(r"[a-f0-9]{32}", sid):
        return False
    r = c.execute("select uye, misafir from sohbetler where id=?", (sid,)).fetchone()
    if not r:
        return False
    return (r["uye"] == u["id"]) if u else (r["uye"] is None and bool(mid) and r["misafir"] == mid)


def _uye_acik(u) -> dict:
    return {"ad": u["ad"], "soyad": u["soyad"], "eposta": u["eposta"]}


SES_CFG = Path(__file__).resolve().parent.parent / "data" / "ses.json"
SESLER = [   # Supertonic 3 sesleri: kod, cinsiyet, karakter, anlatım
    ("F1", "kadin", "Sakin", "Hafif kalın, dengeli ve ölçülü"), ("F2", "kadin", "Neşeli", "Parlak, genç ve enerjik"),
    ("F3", "kadin", "Spiker", "Net, haber sunar gibi"), ("F4", "kadin", "Özgüvenli", "Canlı, vurguları güçlü"),
    ("F5", "kadin", "Nazik", "Yumuşak ve yatıştırıcı"),
    ("M1", "erkek", "Enerjik", "Canlı, kendinden emin"), ("M2", "erkek", "Ciddi", "Kalın, sakin ve kurumsal"),
    ("M3", "erkek", "Sunucu", "Otoriter, güven veren"), ("M4", "erkek", "Arkadaş canlısı", "Yumuşak ve genç"),
    ("M5", "erkek", "Sıcak", "Sakin, hikâye anlatır gibi")]
SES_HIZ = {"yavas": 0.95, "normal": 1.1, "hizli": 1.25}


def _ses_ayar() -> dict:
    try:
        d = json.loads(SES_CFG.read_text())
    except Exception:
        d = {}
    return {"ses": d.get("ses") if d.get("ses") in [s[0] for s in SESLER] else "F1",
            "hiz": d.get("hiz") if d.get("hiz") in SES_HIZ else "normal"}


def _ses_uret(metin: str, ses: str, hiz: str) -> Response:
    istek = urllib.request.Request("http://127.0.0.1:8010/", headers={"Content-Type": "application/json"},
                                   data=json.dumps({"metin": metin, "ses": ses, "hiz": SES_HIZ[hiz]}).encode())
    try:
        with urllib.request.urlopen(istek, timeout=25) as r:
            return Response(r.read(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Ses şu an üretilemiyor.")


_SES_SAY: dict[str, list] = {}


@app.post("/api/ses")
def ses(request: Request, metin: str = Form("")):
    """Cevabı doğal Türkçe sesle okur (yerel ses servisi). Hata olursa tarayıcı kendi sesine döner."""
    metin = metin.strip()
    if not metin or len(metin) > 400:
        raise HTTPException(400, "Metin 1–400 karakter olmalı.")
    ip, z = _ip(request), time.time()
    son = [t for t in _SES_SAY.get(ip, []) if z - t < 60]
    if len(son) >= 90:
        raise HTTPException(429, "Biraz bekleyin.")
    if len(_SES_SAY) > 5000:
        _SES_SAY.clear()
    _SES_SAY[ip] = son + [z]
    return _ses_uret(metin, **_ses_ayar())


@app.post("/api/sor")
async def sor(request: Request, response: Response, soru: str = Form(""), sohbet: str = Form(""),
              dosyalar: list[UploadFile] | None = File(None), dil: str = Form("")):
    q = soru.strip()[:2000]
    q_asil = q          # kullanıcının yazdığı (kayda ve ekrana); q aşağıda Türkçeye çevrilmiş olabilir
    ups = [u for u in (dosyalar or []) if u.filename]
    if len(ups) > MAX_FILES:
        raise HTTPException(400, "En fazla 3 dosya gönderebilirsin.")
    if not q and not ups:
        raise HTTPException(400, "Soru boş geldi. Sorunu yaz ya da mikrofona basıp söyle.")
    u = _uye(request)
    ip = _ip(request)
    mid = "" if u else (_misafir(request) or secrets.token_urlsafe(24))
    if not u:
        with _uye_db() as c:
            n, gun = _misafir_say(c, mid, ip)
        if n >= MISAFIR_HAK or gun >= IP_GUNLUK:
            raise HTTPException(401, {"kod": "uyelik", "mesaj": f"{MISAFIR_HAK} soruluk deneme hakkın doldu. Devam etmek ve "
                                      "sohbetlerini saklamak için ücretsiz hesap aç ya da giriş yap."})

    # çok dilli sohbet: yabancı soru Türkçeye çevrilip Türkçe aranır, cevap sonda kullanıcının diline çevrilir
    soru_dil, yabanci = await run_in_threadpool(_cokdil.sec, dil, q)
    if soru_dil != "tr":
        tr = await run_in_threadpool(_cokdil.cevir, q, soru_dil, "tr")
        if tr:
            q = tr
        elif yabanci == soru_dil:
            yabanci = "tr"

    alinan, saved = [], []
    if ups:
        UPLOADS.mkdir(parents=True, exist_ok=True)
        if _store_used() > MAX_STORE_BYTES:
            raise HTTPException(507, "Dosya alanı dolu. Şimdilik dosyasız sor.")
        try:
            for up in ups:
                alinan.append(await _save(up, saved))
        except BaseException:
            for p in saved:  # yarım kalanları sil
                p.unlink(missing_ok=True)
            raise

    with _uye_db() as c:
        sid = sohbet if _sohbet_sahibi(c, sohbet, u, mid) else ""
        gecmis = [dict(r) for r in c.execute(
            "select rol, metin from (select id, rol, metin from sohbet_mesaj where sohbet=? order by id desc limit 6) order by id",
            (sid,))] if sid else []
    adlar = ", ".join(d["ad"] for d in alinan)
    soru_model = q or "Kullanıcı bir dosya gönderdi ama soru yazmadı; dosyanın ne olduğunu kısaca anlat."
    gorseller, belgeler, okunamayan = [], [], []
    for d, yol in zip(alinan, saved):
        metin, gorsel = await run_in_threadpool(_dosya_icerik, yol, d["ad"])
        if gorsel:
            gorseller.append(gorsel)
        elif metin.strip():
            belgeler.append((d["ad"], re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", metin)).strip()))
        else:
            okunamayan.append(d["ad"])
    if alinan:
        not_ = [f"(Kullanıcı şu dosyaları ekledi: {adlar}."]
        if gorseller:
            not_.append(f"{len(gorseller)} görsel bu mesaja ekli; soruyu görsele bakarak cevapla.")
        if belgeler:
            pay = DOSYA_METIN // len(belgeler)
            not_.append("Belge içerikleri aşağıda; cevabı bunlara dayandır.")
        if okunamayan:
            not_.append(f"Şu dosyalar okunamadı: {', '.join(okunamayan)}; bunu kısaca belirt.")
        soru_model += "\n\n" + " ".join(not_) + ")"
        for ad, metin in belgeler:
            soru_model += f"\n\n--- {ad} ---\n{metin[:pay]}" + (" …(devamı kısaltıldı)" if len(metin) > pay else "")
    onceki = [g["metin"] for g in gecmis if g["rol"] == "kullanici"]
    konu = _devam_konusu(q, onceki) if q else ""          # "peki telefonu ne": önceki soruyla birlikte aranır
    baglam = await run_in_threadpool(_firma_baglam, f"{konu} {q}".strip()) if q else ""
    parca = []
    if gecmis:
        parca.append("Önceki konuşma:\n" + "\n".join(("Kullanıcı: " if g["rol"] == "kullanici" else "Asistan: ") + g["metin"][:600]
                                                   for g in gecmis))
    if baglam:
        parca.append("Soruyla ilgili OSTİM firma kayıtları (yalnız bunlara dayan):\n" + baglam)
    parca.append(("Yeni soru: " if parca else "") + soru_model)
    cevap = None
    if q and not alinan:     # araştırma ajanı; model yanıt vermezse eski düz cevap
        son = next((g["metin"] for g in reversed(gecmis) if g["rol"] == "asistan"), "") if konu else ""
        cevap = await run_in_threadpool(ajan_cevap, q, onceki, baglam, konu, son.split("\n\nKaynaklar:")[0][:500])
    if not cevap:
        cevap = await run_in_threadpool(ask_any, "\n\n".join(parca), None, gorseller or None)
    yanitlandi = bool(cevap)
    if not cevap:
        cevap = ("Sorunu aldım ama yapay zekâ modeli şu an kapalı. Model açılınca aynı soruyu tekrar sor, "
                 "cevaplayacağım.")
    elif q:
        cevap += await run_in_threadpool(_harita_eki, q)
    if yabanci != "tr" and yanitlandi:
        cevap = await run_in_threadpool(_cevap_cevir, cevap, yabanci)
    simdi = time.time()
    with _uye_db() as c:
        if not sid:
            sid = uuid.uuid4().hex
            c.execute("insert into sohbetler values (?,?,?,?,?,?)",
                      (sid, u["id"] if u else None, None if u else mid, (q_asil or adlar or "Dosya")[:70], simdi, simdi))
        c.execute("insert into sohbet_mesaj(sohbet, rol, metin, zaman) values (?,?,?,?)",
                  (sid, "kullanici", (q_asil or "Dosya gönderdim.") + (f" [Ekler: {adlar}]" if adlar else ""), simdi))
        c.execute("insert into sohbet_mesaj(sohbet, rol, metin, zaman) values (?,?,?,?)", (sid, "asistan", cevap, simdi))
        c.execute("update sohbetler set guncel=? where id=?", (simdi, sid))
        kalan = None
        if not u:
            if yanitlandi:   # model cevap veremezse hak yanmaz
                c.execute("""insert into misafir values (?,?,1,?,?) on conflict(id) do update set soru=soru+1, son=?, ip=?""",
                          (mid, ip, simdi, simdi, simdi, ip))
            kalan = max(0, MISAFIR_HAK - _misafir_say(c, mid, ip)[0])
    if not u:
        response.set_cookie(MISAFIR_CEREZ, mid, max_age=365 * 86400, httponly=True, secure=True, samesite="lax", path="/")
    temiz, ekler = _ekleri_ayir(cevap)
    return {"soru": q_asil, "dosyalar": alinan, "cevap": temiz, "ekler": ekler, "sohbet": sid, "kalan": kalan, "dil": yabanci}


@app.get("/api/uye/ben")
def uye_ben(request: Request):
    u = _uye(request)
    if u:
        return {"uye": _uye_acik(u), "kalan": None, "hak": MISAFIR_HAK}
    mid = _misafir(request)
    with _uye_db() as c:
        n = _misafir_say(c, mid, _ip(request))[0] if mid else 0
    return {"uye": None, "kalan": max(0, MISAFIR_HAK - n), "hak": MISAFIR_HAK}


def _uye_oturum_ac(c, uid: int, response: Response, mid: str):
    tok = secrets.token_urlsafe(32)
    simdi = time.time()
    c.execute("delete from uye_oturum where bitis<?", (simdi,))
    c.execute("insert into uye_oturum values (?,?,?)", (tok, uid, simdi + UYE_SN))
    c.execute("update uyeler set son_giris=? where id=?", (simdi, uid))
    if mid:   # misafirken yazılan sohbetler hesaba geçer
        c.execute("update sohbetler set uye=?, misafir=null where misafir=? and uye is null", (uid, mid))
    response.set_cookie(UYE_CEREZ, tok, max_age=UYE_SN, httponly=True, secure=True, samesite="lax", path="/")


@app.post("/api/uye/kayit")
def uye_kayit(request: Request, response: Response, ad: str = Form(""), soyad: str = Form(""), eposta: str = Form(""),
              sifre: str = Form(""), kvkk: int = Form(0)):
    ip, simdi = _ip(request), time.time()
    son = [t for t in _kayit_ip.get(ip, []) if simdi - t < 3600]
    if len(son) >= 5:
        raise HTTPException(429, "Bu bağlantıdan kısa sürede çok hesap açıldı. Bir saat sonra tekrar dene.")
    ad, soyad, eposta = " ".join(ad.split()), " ".join(soyad.split()), eposta.strip().lower()
    if not AD_RE.fullmatch(ad) or not AD_RE.fullmatch(soyad):
        raise HTTPException(400, "Adını ve soyadını yaz (2-40 harf).")
    if len(eposta) > 120 or not EPOSTA_RE.fullmatch(eposta):
        raise HTTPException(400, "Geçerli bir e-posta adresi yaz.")
    if len(sifre) < 8:
        raise HTTPException(400, "Şifre en az 8 karakter olmalı.")
    if not kvkk:
        raise HTTPException(400, "Devam etmek için aydınlatma metnini onayla.")
    with _uye_db() as c:
        if c.execute("select 1 from uyeler where eposta=?", (eposta,)).fetchone():
            raise HTTPException(409, "Bu e-postayla açılmış bir hesap var. Giriş yap.")
        cur = c.execute("insert into uyeler(ad, soyad, eposta, sifre, olusturma, son_giris, kvkk) values (?,?,?,?,?,?,?)",
                        (ad, soyad, eposta, _hash(sifre), simdi, simdi, simdi))
        _uye_oturum_ac(c, cur.lastrowid, response, _misafir(request))
    _kayit_ip[ip] = son + [simdi]
    return {"uye": {"ad": ad, "soyad": soyad, "eposta": eposta}}


@app.post("/api/uye/giris")
def uye_giris(request: Request, response: Response, eposta: str = Form(""), sifre: str = Form("")):
    ip, simdi = _ip(request), time.time()
    son = [t for t in _uye_hatali.get(ip, []) if simdi - t < 600]
    if len(son) >= 8:
        raise HTTPException(429, "Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.")
    with _uye_db() as c:
        r = c.execute("select id, ad, soyad, eposta, sifre from uyeler where eposta=?", (eposta.strip().lower(),)).fetchone()
        if not r or not _dogru(sifre, r["sifre"]):
            _uye_hatali[ip] = son + [simdi]
            raise HTTPException(401, "E-posta ya da şifre yanlış.")
        _uye_hatali.pop(ip, None)
        _uye_oturum_ac(c, r["id"], response, _misafir(request))
    return {"uye": _uye_acik(r)}


@app.post("/api/uye/cikis")
def uye_cikis(request: Request, response: Response):
    tok = request.cookies.get(UYE_CEREZ)
    if tok:
        with _uye_db() as c:
            c.execute("delete from uye_oturum where token=?", (tok,))
    response.delete_cookie(UYE_CEREZ, path="/")
    return {"ok": True}


@app.post("/api/uye/sil")
def uye_sil(request: Request, response: Response, sifre: str = Form("")):
    """Hesabı ve bütün sohbetlerini kalıcı siler (şifre onayıyla)."""
    u = _uye(request)
    if not u:
        raise HTTPException(401, "Giriş yapılmamış.")
    with _uye_db() as c:
        r = c.execute("select sifre from uyeler where id=?", (u["id"],)).fetchone()
        if not r or not _dogru(sifre, r["sifre"]):
            raise HTTPException(400, "Şifre yanlış.")
        c.execute("delete from sohbet_mesaj where sohbet in (select id from sohbetler where uye=?)", (u["id"],))
        c.execute("delete from sohbetler where uye=?", (u["id"],))
        c.execute("delete from uye_oturum where uye=?", (u["id"],))
        c.execute("delete from uyeler where id=?", (u["id"],))
    response.delete_cookie(UYE_CEREZ, path="/")
    return {"ok": True}


@app.get("/api/sohbetler")
def sohbetler(request: Request):
    u, mid = _uye(request), _misafir(request)
    if not u and not mid:
        return []
    with _uye_db() as c:
        sql = """select s.id, s.baslik, s.guncel, (select count(*) from sohbet_mesaj m where m.sohbet=s.id) n,
                 (select substr(m.metin, 1, 160) from sohbet_mesaj m where m.sohbet=s.id and m.rol='kullanici'
                  order by m.id desc limit 1) son
                 from sohbetler s where {} order by s.guncel desc limit 100"""
        rows = c.execute(sql.format("s.uye=?"), (u["id"],)) if u else \
            c.execute(sql.format("s.misafir=? and s.uye is null"), (mid,))
        return [dict(r) for r in rows]


_KAYNAK_BLOK = re.compile(r"\n+\s*Kaynaklar:\s*\n(.+)$", re.S)
_HARITA_IZ = re.compile(r"\n*\[\[harita:(-?[\d.]+),(-?[\d.]+)\|([^|\]]*)\|([^\]]*)\]\]\s*$")
YER_SORU = re.compile(r"\b(nerede|nerde|neresi|nasıl gidilir|nasıl giderim|yol tarifi|adres\w*|konum\w*|harita\w*)\b", re.I)


_AD_ADAY = {"n": -1, "liste": []}


def _ad_adaylari() -> list[str]:
    """Çeviride korunacak firma adları (firma dizini değişince yenilenir)."""
    F = _index()
    if _AD_ADAY["n"] != len(F):
        _AD_ADAY["liste"] = _cokdil.ad_adaylari(f["ad"] for f in F.values())
        _AD_ADAY["n"] = len(F)
    return _AD_ADAY["liste"]


def _cevap_cevir(metin: str, hedef: str) -> str:
    """Türkçe cevabı hedef dile çevirir; saklı harita izi ve "Kaynaklar:" bloğu (adresler) olduğu gibi kalır."""
    sinir = min([m.start() for m in (_HARITA_IZ.search(metin), _KAYNAK_BLOK.search(metin)) if m] or [len(metin)])
    bas, kuyruk = metin[:sinir], metin[sinir:]
    ceviri = _cokdil.cevir_koruyarak(bas, "tr", hedef, _ad_adaylari())
    return (ceviri + ("\n\n" if kuyruk and not kuyruk.startswith("\n") else "") + kuyruk) if ceviri else metin


def _ekleri_ayir(metin: str) -> tuple[str, list[dict]]:
    """Model cevabındaki "Kaynaklar:" bloğunu ve saklı harita izini ayırır: (okunacak metin, ekler)."""
    ekler, t = [], metin or ""
    m = _HARITA_IZ.search(t)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        ekler.append({"tur": "harita", "lat": lat, "lon": lon, "ad": m.group(3), "adres": m.group(4),
                      "maps": f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"})
        t = t[:m.start()]
    m = _KAYNAK_BLOK.search(t)
    if m:
        for sat in m.group(1).splitlines():
            u = re.search(r"https?://\S+", sat)
            if not u:
                continue
            url = u.group(0).rstrip(").,")
            bas = sat[:u.start()].replace("PDF:", "").replace("[PDF]", "").strip(" -|:•")
            pdf = "pdf" in sat[:u.start()].lower() or urllib.parse.urlsplit(url).path.lower().endswith(".pdf")
            host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
            ekler.append({"tur": "pdf" if pdf else "link", "url": url, "baslik": bas or host, "host": host})
        t = t[:m.start()]
    return t.strip(), ekler


def _harita_eki(q: str) -> str:
    """Yer sorusunda (nerede, adres, yol tarifi) tek firma ya da OSTİM için saklanacak harita izi."""
    if not q or not YER_SORU.search(q):
        return ""
    try:
        f, tur = _firma_eslestir(q, 2)
        if tur == "ad" and len(f) == 1 and f[0].get("adres"):
            ad, adres, anahtar = f[0]["ad"], f[0]["adres"], f[0]["anahtar"]
        elif re.search(r"ostim", _kucuk(q)):
            ad, adres, anahtar = "OSTİM Organize Sanayi Bölgesi", "OSTİM OSB, Yenimahalle, Ankara", "__ostim_osb"
        else:
            return ""
        k = _konum.bul(anahtar, adres)
    except Exception:
        return ""
    if not k.get("lat"):
        return ""
    temiz = lambda x: re.sub(r"[\[\]|]", " ", x)
    return f"\n\n[[harita:{k['lat']:.6f},{k['lon']:.6f}|{temiz(ad)}|{temiz(adres)}]]"


ONIZLEME = VERI / "onizleme"


@app.get("/api/onizleme")
def pdf_onizleme(url: str):
    """Cevapta geçen bir PDF'in ilk sayfası (PNG). Yalnız bir asistan cevabında geçmiş adres önizlenir."""
    if not re.fullmatch(r"https?://\S{5,500}", url):
        raise HTTPException(400, "Geçersiz adres.")
    ONIZLEME.mkdir(parents=True, exist_ok=True)
    yol = ONIZLEME / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".png")
    if not yol.exists():
        with _uye_db() as c:
            if not c.execute("select 1 from sohbet_mesaj where rol='asistan' and instr(metin, ?) > 0 limit 1", (url,)).fetchone():
                raise HTTPException(404, "Önizleme yok.")
        try:
            y = _ag.al(url, zaman=20, max_bayt=15_000_000, kullanici=True, gevsek_tls=True, ikili=True, turler=r"pdf|octet-stream")
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "a.pdf").write_bytes(y.ham)
                subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-png", "-scale-to", "480", str(Path(d) / "a.pdf"), str(Path(d) / "s")],
                               capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
                png = sorted(Path(d).glob("s*.png"))
                if not png:
                    raise RuntimeError("çevrilemedi")
                yol.write_bytes(png[0].read_bytes())
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(404, "Önizleme alınamadı.") from None
    return FileResponse(yol, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/sohbet/{sid}")
def sohbet_oku(sid: str, request: Request):
    u, mid = _uye(request), _misafir(request)
    with _uye_db() as c:
        if not _sohbet_sahibi(c, sid, u, mid):
            raise HTTPException(404, "Sohbet bulunamadı.")
        r = c.execute("select baslik from sohbetler where id=?", (sid,)).fetchone()
        mesajlar = []
        for x in c.execute("select rol, metin, zaman from sohbet_mesaj where sohbet=? order by id", (sid,)):
            d = dict(x)
            if d["rol"] == "asistan":
                d["metin"], d["ekler"] = _ekleri_ayir(d["metin"])
            mesajlar.append(d)
        return {"id": sid, "baslik": r["baslik"], "mesajlar": mesajlar}


@app.post("/api/sohbet/{sid}/ad")
def sohbet_ad(sid: str, request: Request, baslik: str = Form("")):
    baslik = " ".join(baslik.split())[:120]
    if not baslik:
        raise HTTPException(400, "Sohbet adı boş olamaz.")
    u, mid = _uye(request), _misafir(request)
    with _uye_db() as c:
        if not _sohbet_sahibi(c, sid, u, mid):
            raise HTTPException(404, "Sohbet bulunamadı.")
        c.execute("update sohbetler set baslik=? where id=?", (baslik, sid))
    return {"ok": True, "baslik": baslik}


@app.delete("/api/sohbet/{sid}")
def sohbet_sil(sid: str, request: Request):
    u, mid = _uye(request), _misafir(request)
    with _uye_db() as c:
        if not _sohbet_sahibi(c, sid, u, mid):
            raise HTTPException(404, "Sohbet bulunamadı.")
        c.execute("delete from sohbet_mesaj where sohbet=?", (sid,))
        c.execute("delete from sohbetler where id=?", (sid,))
    return {"ok": True}


# ---------------- Yönetim paneli: giriş, oturum, kullanıcılar ----------------
import hashlib  # noqa: E402

PANEL_PASS = VERI / "panel_pass"   # eski tek şifre; ilk admin bununla oluşturulur
OTURUM_SN = 7 * 24 * 3600
CEREZ = "ostim_oturum"
_hatali: dict[str, list[float]] = {}         # ip -> yanlış deneme zamanları


def _hash(sifre: str, tuz: bytes | None = None) -> str:
    tuz = tuz or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", sifre.encode(), tuz, 200_000)
    return tuz.hex() + "$" + h.hex()


def _dogru(sifre: str, kayit: str) -> bool:
    try:
        tuz, _ = kayit.split("$", 1)
        return secrets.compare_digest(_hash(sifre, bytes.fromhex(tuz)), kayit)
    except Exception:
        return False


def _auth_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
    create table if not exists kullanicilar(ad text primary key, sifre text, admin int default 0, olusturma real);
    create table if not exists oturumlar(token text primary key, ad text, bitis real);
    """)
    if not c.execute("select 1 from kullanicilar limit 1").fetchone():
        try:
            ilk = PANEL_PASS.read_text().strip()
        except Exception:
            ilk = ""
        if ilk:
            c.execute("insert into kullanicilar values (?,?,1,?)", ("admin", _hash(ilk), time.time()))
            c.commit()
    return c


def _kullanici(request: Request):
    tok = request.cookies.get(CEREZ)
    if not tok:
        return None
    with _auth_db() as c:
        r = c.execute("""select k.ad, k.admin from oturumlar o join kullanicilar k on k.ad=o.ad
                         where o.token=? and o.bitis>?""", (tok, time.time())).fetchone()
        return dict(r) if r else None


def panel_auth(request: Request):
    u = _kullanici(request)
    if not u:
        raise HTTPException(401, "Oturum yok. Giriş yap.")
    return u


def admin_auth(u: dict = Depends(panel_auth)):
    if not u["admin"]:
        raise HTTPException(403, "Bu işlem için yönetici yetkisi gerekli.")
    return u


@app.get("/giris", include_in_schema=False)
def giris_sayfa(request: Request):
    if _kullanici(request):
        return RedirectResponse("/panel", 303)
    return FileResponse(WEB / "giris.html", media_type="text/html; charset=utf-8")


@app.post("/api/giris")
def giris(request: Request, response: Response, ad: str = Form(""), sifre: str = Form("")):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0].strip()
    simdi = time.time()
    son = [t for t in _hatali.get(ip, []) if simdi - t < 600]
    if len(son) >= 8:
        raise HTTPException(429, "Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.")
    with _auth_db() as c:
        r = c.execute("select ad, sifre from kullanicilar where ad=?", (ad.strip().lower(),)).fetchone()
        if not r or not _dogru(sifre, r["sifre"]):
            _hatali[ip] = son + [simdi]
            raise HTTPException(401, "Kullanıcı adı ya da şifre yanlış.")
        _hatali.pop(ip, None)
        tok = secrets.token_urlsafe(32)
        c.execute("delete from oturumlar where bitis<?", (simdi,))
        c.execute("insert into oturumlar values (?,?,?)", (tok, r["ad"], simdi + OTURUM_SN))
    response.set_cookie(CEREZ, tok, max_age=OTURUM_SN, httponly=True, secure=True, samesite="lax", path="/")
    return {"ok": True}


@app.post("/api/cikis")
def cikis(request: Request, response: Response):
    tok = request.cookies.get(CEREZ)
    if tok:
        with _auth_db() as c:
            c.execute("delete from oturumlar where token=?", (tok,))
    response.delete_cookie(CEREZ, path="/")
    return {"ok": True}


@app.get("/api/panel/ben")
def ben(u: dict = Depends(panel_auth)):
    return u


@app.get("/api/panel/kullanicilar", dependencies=[Depends(admin_auth)])
def kullanicilar():
    with _auth_db() as c:
        return [dict(r) for r in c.execute("select ad, admin, olusturma from kullanicilar order by ad")]


def _ad_gecerli(ad: str) -> str:
    ad = ad.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", ad):
        raise HTTPException(400, "Kullanıcı adı 3-32 karakter olmalı: harf, rakam, nokta, tire.")
    return ad


@app.post("/api/panel/kullanici", dependencies=[Depends(admin_auth)])
def kullanici_kaydet(ad: str = Form(""), sifre: str = Form(""), admin: int = Form(0)):
    ad = _ad_gecerli(ad)
    with _auth_db() as c:
        var = c.execute("select admin from kullanicilar where ad=?", (ad,)).fetchone()
        if sifre and len(sifre) < 8:
            raise HTTPException(400, "Şifre en az 8 karakter olmalı.")
        if not var:
            if not sifre:
                raise HTTPException(400, "Yeni kullanıcı için şifre gir.")
            c.execute("insert into kullanicilar values (?,?,?,?)", (ad, _hash(sifre), 1 if admin else 0, time.time()))
            return {"ok": True, "mesaj": f"{ad} eklendi."}
        if var["admin"] and not admin and c.execute("select count(*) from kullanicilar where admin=1").fetchone()[0] <= 1:
            raise HTTPException(400, "Son yöneticinin yetkisi kaldırılamaz.")
        if sifre:
            c.execute("update kullanicilar set sifre=? where ad=?", (_hash(sifre), ad))
            c.execute("delete from oturumlar where ad=?", (ad,))  # şifre değişince eski oturumlar düşer
        c.execute("update kullanicilar set admin=? where ad=?", (1 if admin else 0, ad))
        return {"ok": True, "mesaj": f"{ad} güncellendi."}


@app.delete("/api/panel/kullanici/{ad}")
def kullanici_sil(ad: str, u: dict = Depends(admin_auth)):
    ad = ad.strip().lower()
    if ad == u["ad"]:
        raise HTTPException(400, "Kendi hesabını silemezsin.")
    with _auth_db() as c:
        r = c.execute("select admin from kullanicilar where ad=?", (ad,)).fetchone()
        if not r:
            raise HTTPException(404, "Kullanıcı yok.")
        if r["admin"] and c.execute("select count(*) from kullanicilar where admin=1").fetchone()[0] <= 1:
            raise HTTPException(400, "Son yönetici silinemez.")
        c.execute("delete from kullanicilar where ad=?", (ad,))
        c.execute("delete from oturumlar where ad=?", (ad,))
    return {"ok": True}


@app.post("/api/panel/sifrem")
def sifrem(eski: str = Form(""), yeni: str = Form(""), u: dict = Depends(panel_auth)):
    if len(yeni) < 8:
        raise HTTPException(400, "Yeni şifre en az 8 karakter olmalı.")
    with _auth_db() as c:
        r = c.execute("select sifre from kullanicilar where ad=?", (u["ad"],)).fetchone()
        if not r or not _dogru(eski, r["sifre"]):
            raise HTTPException(400, "Mevcut şifre yanlış.")
        c.execute("update kullanicilar set sifre=? where ad=?", (_hash(yeni), u["ad"]))
    return {"ok": True}


def _ilan_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("""create table if not exists ilanlar(
        url text primary key, baslik text, tur text, kategori text, il text, sektor text,
        mahkeme text, dosya_no text, tarih text, kaynak text, alindi real)""")
    return c


@app.get("/panel", include_in_schema=False)
def panel(request: Request):
    if not _kullanici(request):
        return RedirectResponse("/giris", 303)
    return FileResponse(WEB / "panel.html", media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/api/panel/ozet", dependencies=[Depends(panel_auth)])
def panel_ozet():
    with _ilan_db() as c:
        one = lambda sql: c.execute(sql).fetchone()[0]
        return {
            "toplam": one("select count(*) from ilanlar"),
            "ankara": one("select count(*) from ilanlar where il='Ankara'"),
            "son7": one("select count(*) from ilanlar where tarih >= date('now','-7 day')"),
            "son_alim": one("select max(alindi) from ilanlar"),
            "iller": [r[0] for r in c.execute("select il from ilanlar where il is not null group by il order by count(*) desc")],
            "kategoriler": [r[0] for r in c.execute("select kategori from ilanlar where kategori is not null group by kategori order by count(*) desc")],
        }


@app.get("/api/panel/ilanlar", dependencies=[Depends(panel_auth)])
def panel_ilanlar(il: str = "", kategori: str = "", q: str = "", eslesen: int = 0, limit: int = 200,
                  sayfa: int = 0, boyut: int = 25):
    """İlan listesi. sayfa>0: {toplam, sayfa, boyut, satirlar} (radar tablosu, sayfalı); değilse düz liste (eski kullanım)."""
    sql, args = "select * from ilanlar where 1=1", []
    if il:
        sql += " and il=?"; args.append(il)
    if kategori:
        sql += " and kategori=?"; args.append(kategori)
    if q:
        sql += " and (baslik like ? or sektor like ? or mahkeme like ?)"; args += [f"%{q}%"] * 3
    sql += " order by tarih desc, alindi desc"
    if not sayfa and not eslesen:
        sql += " limit ?"; args.append(max(1, min(limit, 1000)))
    with _ilan_db() as c:
        rows = [dict(r) for r in c.execute(sql, args)]
    F = _index()

    def isle(r):
        a = _kume.anahtar(r["baslik"])
        f = F.get(a) if a else None
        r["anahtar"] = a if f else None
        r["kumeler"] = list(f["kumeler"]) if f else []
        r["rehberde"] = bool(f and any(k["tur"] == "rehber" for k in f["kaynaklar"]))
        r["firma_ad"] = f["ad"] if f else ""
        r["logo"] = f["logo"] if f else ""
        return r

    if eslesen:
        rows = [r for r in map(isle, rows) if r["anahtar"]]
    if sayfa:
        boyut = max(10, min(boyut, 100))
        toplam = len(rows)
        sayfa = max(1, min(sayfa, max(1, -(-toplam // boyut))))
        dilim = rows[(sayfa - 1) * boyut: sayfa * boyut]
        return {"toplam": toplam, "sayfa": sayfa, "boyut": boyut,
                "satirlar": dilim if eslesen else [isle(r) for r in dilim]}
    rows = rows[:max(1, min(limit, 1000))]
    return rows if eslesen else [isle(r) for r in rows]


import sys as _sys
_sys.path.insert(0, str(ROOT / "radar"))
import konkordato as _konk  # noqa: E402

DETAY_TTL = 24 * 3600  # ilan ayrıntısı 1 gün önbellekte; çizelge bu sürede güncellenebilir


@app.get("/api/panel/ilan", dependencies=[Depends(panel_auth)])
def panel_ilan(url: str):
    if not _konk.DETAY_URL.match(url):
        raise HTTPException(400, "Geçersiz ilan adresi.")
    with _ilan_db() as c:
        c.execute("create table if not exists ilan_detay(url text primary key, veri text, alindi real)")
        r = c.execute("select veri, alindi from ilan_detay where url=?", (url,)).fetchone()
        if r and time.time() - r["alindi"] < DETAY_TTL:
            return json.loads(r["veri"])
    try:
        d = _konk.detay(url)
    except Exception:
        if r:  # kaynak düştüyse eski kayıt
            return json.loads(r["veri"])
        raise HTTPException(502, "İlan ayrıntısı şu an alınamadı. Biraz sonra tekrar dene.")
    with _ilan_db() as c:
        c.execute("insert or replace into ilan_detay values (?,?,?)", (url, json.dumps(d, ensure_ascii=False), time.time()))
    return d


import kumeler as _kume  # noqa: E402


def _kume_db():
    c = _ilan_db()
    c.executescript("""
    create table if not exists kumeler(kod text primary key, ad text, site text, firma_sayisi int, alindi real);
    create table if not exists kume_firma(kume text, url text, ad text, primary key(kume, url));
    create table if not exists firma_alan(kume text, url text, alan text, primary key(kume, url, alan));
    """)
    return c


KUME_BILGI = {
    "ossa": "Savunma ve havacılık sanayiine parça, alt sistem, yazılım ve mühendislik hizmeti veren firmaların kümesi. "
            "Ana yüklenicilerin yerli tedarik zincirindeki talaşlı imalat, kablaj, elektronik ve test halkalarının çoğu bu üyelerde.",
    "htk": "Haberleşme, elektronik ve bilişim teknolojileri üreten firmaların kümesi: RF ve anten, telsiz, elektronik kart, "
           "gömülü yazılım, optik ve ağ ürünleri.",
    "isim": "İş ve inşaat makineleri ile bunların yedek parça, ataşman, hidrolik ve kabin gibi alt sistemlerini üreten firmaların kümesi.",
    "medikal": "Tıbbi cihaz, medikal sarf malzeme ve sağlık teknolojileri üreten firmaların kümesi.",
    "enerji": "Yenilenebilir enerji (güneş, rüzgâr), enerji depolama ve verimliliği ile çevre teknolojileri alanındaki firmaların kümesi.",
    "kaucuk": "Kauçuk ve elastomer parça, conta, sızdırmazlık elemanı ve kauçuk teknolojileri üreten firmaların kümesi.",
    "arus": "Raylı ulaşım araçları, bunların ana bileşenleri, hat, altyapı ve sinyalizasyon alanında çalışan firmaların kümesi. "
            "Türkiye geneline yayılır; üyelerin bir kısmı OSTİM dışındadır.",
}


def _kume_uyeleri(F: dict) -> dict:
    """Küme kodu -> o kümenin üyesi olan firmalar (indeksten)."""
    out = {}
    for f in F.values():
        for k in f["kumeler"]:
            out.setdefault(k, []).append(f)
    return out


@app.get("/api/panel/kumeler", dependencies=[Depends(panel_auth)])
def panel_kumeler():
    F = _index()
    uyeler = _kume_uyeleri(F)
    with _kume_db() as c:
        ks = [dict(r) for r in c.execute("""
            select k.kod, k.ad, k.site, k.firma_sayisi, k.alindi,
                   (select count(distinct alan) from firma_alan a where a.kume=k.kod) alan_sayisi
            from kumeler k order by k.firma_sayisi desc""")]
    for k in ks:
        u = uyeler.get(k["kod"], [])
        k["riskli"] = sum(1 for f in u if f["risk"])
        k["kopru"] = sum(1 for f in u if len(f["kumeler"]) >= 2)
        k["profil"] = sum(1 for f in u if f["web_durum"] == "ok")
        k["sertifikali"] = sum(1 for f in u if f["sertifikalar"])
        k["bilgi"] = KUME_BILGI.get(k["kod"], "")
    return ks


@app.get("/api/panel/kume", dependencies=[Depends(panel_auth)])
def panel_kume(kod: str):
    F = _index()
    url2f = {s_["url"]: f for f in F.values() for s_ in f["kaynaklar"]}
    with _kume_db() as c:
        k = c.execute("select * from kumeler where kod=?", (kod,)).fetchone()
        if not k:
            raise HTTPException(404, "Küme bulunamadı.")
        alanlar = {}
        for r in c.execute("select url, alan from firma_alan where kume=?", (kod,)):
            alanlar.setdefault(r["url"], []).append(r["alan"])
        firmalar = []
        for r in c.execute("select ad, url from kume_firma where kume=? order by ad", (kod,)):
            f = url2f.get(r["url"])
            firmalar.append({"ad": r["ad"], "url": r["url"], "alanlar": alanlar.get(r["url"], []),
                             "anahtar": f["anahtar"] if f else None, "logo": f["logo"] if f else "",
                             "risk": len(f["risk"]) if f else 0, "sertifikalar": f["sertifikalar"][:4] if f else [],
                             "web_durum": f["web_durum"] if f else None,
                             "diger_kumeler": [x for x in f["kumeler"] if x != kod] if f else []})
        dagilim = [dict(r) for r in c.execute(
            "select alan, count(*) n from firma_alan where kume=? group by alan order by n desc", (kod,))]
        haberler = [dict(r) for r in c.execute(
            "select url, baslik, tarih, gorsel from haberler where kaynak=? order by tarih desc, alindi desc limit 6", (kod,))] \
            if "haberler" in _tablolar(c) else []
    uye = [f for f in F.values() if kod in f["kumeler"]]

    def dag(fn, n):
        say = {}
        for f in uye:
            for x in fn(f):
                say[x] = say.get(x, 0) + 1
        return [{"ad": a, "n": m} for a, m in sorted(say.items(), key=lambda x: -x[1])[:n]]

    return {"kume": {**dict(k), "bilgi": KUME_BILGI.get(kod, "")}, "dagilim": dagilim, "firmalar": firmalar,
            "istatistik": {"uye": len(firmalar), "alan": len(dagilim), "profil": sum(1 for f in uye if f["web_durum"] == "ok"),
                           "kunye": sum(1 for f in uye if f["detay_durum"] == "ok"), "riskli": sum(1 for f in uye if f["risk"]),
                           "kopru": sum(1 for f in uye if len(f["kumeler"]) >= 2),
                           "sertifikali": sum(1 for f in uye if f["sertifikalar"])},
            "sertifika": dag(lambda f: f["sertifikalar"], 10), "sektor": dag(lambda f: f["sektorler"], 14),
            "yetenek": dag(lambda f: f["yetenekler"], 10),
            "riskli_uyeler": [_kisa(f) for f in sorted((f for f in uye if f["risk"]), key=lambda f: -len(f["risk"]))[:8]],
            "kopru_uyeler": [{"ad": f["ad"], "anahtar": f["anahtar"], "kumeler": f["kumeler"]}
                             for f in sorted((f for f in uye if len(f["kumeler"]) >= 2), key=lambda f: _tr_sira(f["ad"]))],
            "haberler": haberler}


@app.get("/api/panel/kume-bilgi", dependencies=[Depends(panel_auth)])
def panel_kume_bilgi(kod: str):
    """Kümenin kendi sitesinden okunan tanıtımı; kurul üyelerinin firması bizde varsa karta bağlanır."""
    with _kume_db() as c:
        k = c.execute("select kod, ad, site, firma_sayisi from kumeler where kod=?", (kod,)).fetchone()
        if not k:
            raise HTTPException(404, "Küme bulunamadı.")
        r = c.execute("select veri, alindi from kume_bilgi where kod=?", (kod,)).fetchone() if "kume_bilgi" in _tablolar(c) else None
    v, F = (json.loads(r["veri"]) if r else {}), _index()
    for x in v.get("yonetim") or []:
        a = _kume.anahtar(x["firma"]) if x.get("firma") else ""
        x["anahtar"] = a if a in F else None
    return {**v, **dict(k), "bilgi": KUME_BILGI.get(kod, ""), "alindi": r["alindi"] if r else None}


@app.get("/api/panel/kume-analiz", dependencies=[Depends(panel_auth)])
def panel_kume_analiz():
    firmalar = _index()
    with _kume_db() as c:
        kume_ad = {r["kod"]: r["ad"] for r in c.execute("select kod, ad from kumeler")}
        gruplar = {}
        for r in c.execute("select kume, ad, url from kume_firma"):
            a = _kume.anahtar(r["ad"])
            if a:
                gruplar.setdefault(a, []).append(dict(r))
        coklu = sorted(([{"ad": v[0]["ad"], "anahtar": k, "kumeler": sorted({x["kume"] for x in v})}
                         for k, v in gruplar.items() if len({x["kume"] for x in v}) > 1]),
                       key=lambda x: (-len(x["kumeler"]), x["ad"]))
        kirilgan = [dict(r) for r in c.execute("""
            select kume, alan, count(*) n from firma_alan
            where alan not like '%Diğer%' and alan not like '%Vakıf%' and alan not like '%Dernek%'
            group by kume, alan having n <= 3 order by n, kume""")]
        for x in kirilgan:
            x["firmalar"] = [{"ad": r["ad"], "anahtar": _kume.anahtar(r["ad"]), "url": r["url"]} for r in c.execute(
                """select k.ad, k.url from firma_alan a join kume_firma k on k.kume=a.kume and k.url=a.url
                   where a.kume=? and a.alan=? order by k.ad""", (x["kume"], x["alan"]))]
        radar = []
        for r in c.execute("select url, baslik, tur, tarih, il from ilanlar order by tarih desc"):
            ka = _kume.anahtar(r["baslik"])
            g = gruplar.get(ka)
            if g:
                radar.append({**dict(r), "anahtar": ka, "kume_firma": g[0]["ad"], "kumeler": sorted({x["kume"] for x in g})})
        for f in coklu + radar:
            f["logo"] = firmalar.get(f["anahtar"], {}).get("logo", "")
        for alan in kirilgan:
            for f in alan["firmalar"]:
                f["logo"] = firmalar.get(f["anahtar"], {}).get("logo", "")
        return {"kume_ad": kume_ad, "coklu": coklu, "kirilgan": kirilgan, "radar": radar}


from functools import lru_cache as _lru_cache  # noqa: E402


def _kucuk(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


# Süreç zinciri (tahmin). Her adım için: ona girdi veren adımlar, onun çıktısını kullanan adımlar.
# "Ar-Ge", "test" gibi her firmada geçen genel işler bilerek yok; yoksa her firma her firmaya bağlanıyordu.
ZINCIR = {
    "döküm": (["malzeme tedarik"], ["talaşlı", "ısıl işlem", "yüzey"]),
    "dövme": (["malzeme tedarik"], ["talaşlı", "ısıl işlem", "yüzey"]),
    "sac": (["malzeme tedarik", "kalıp"], ["kaynak", "yüzey", "kabin"]),
    "talaşlı": (["döküm", "dövme", "malzeme tedarik", "kalıp"], ["ısıl işlem", "yüzey", "yedek parça"]),
    "ısıl işlem": (["talaşlı", "döküm", "dövme"], ["yüzey", "yedek parça"]),
    "yüzey": (["talaşlı", "sac", "kaynak", "ısıl işlem"], ["yedek parça"]),
    "kaynak": (["sac", "malzeme tedarik"], ["yüzey", "zırh", "kara araçları", "kabin"]),
    "kalıp": (["talaşlı"], ["sac", "plastik", "kauçuk", "döküm"]),
    "plastik": (["kalıp", "malzeme tedarik"], ["yedek parça", "kara araçları"]),
    "kauçuk": (["kalıp", "malzeme tedarik"], ["yedek parça", "kara araçları", "iş makine"]),
    "kompozit": (["malzeme tedarik", "kalıp"], ["zırh", "hava / deniz", "insansız"]),
    "elektronik kart": (["malzeme tedarik"], ["kablaj", "elektromekanik", "haberleşme"]),
    "kablaj": (["elektronik kart", "malzeme tedarik"], ["elektromekanik", "kabin", "kara araçları", "hava / deniz"]),
    "elektromekanik": (["elektronik kart", "kablaj", "talaşlı"], ["robotik", "insansız", "kara araçları", "hava / deniz"]),
    "yazılım": ([], ["haberleşme", "insansız", "robotik"]),
    "haberleşme": (["elektronik kart", "yazılım"], ["kara araçları", "hava / deniz", "insansız"]),
    "hidrolik": (["talaşlı", "malzeme tedarik"], ["kara araçları", "yedek parça", "iş makine"]),
    "yedek parça": (["talaşlı", "döküm", "sac", "yüzey"], ["kara araçları", "hava / deniz", "zırh", "iş makine"]),
}
# Adımı iş adında tanıyan desenler (küme alanı, rehber sektörü ya da web yeteneği adı)
_TERIM_RE = {t: re.compile(r) for t, r in {
    "malzeme tedarik": r"malzeme tedarik|hammadde", "döküm": r"\bdöküm(?!an|antasyon|ent)", "dövme": r"\bdövme", "sac": r"\bsac\b",
    "talaşlı": r"talaşlı|\bcnc\b|torna|freze", "ısıl işlem": r"ısıl işlem", "yüzey": r"yüzey|kaplama|eloksal|galvaniz",
    "kaynak": r"\bkaynak(?!lar)", "kalıp": r"\bkalıp", "plastik": r"plastik", "kauçuk": r"kauçuk|sızdırmazlık",
    "kompozit": r"kompozit", "elektronik kart": r"elektronik kart|\bpcb", "kablaj": r"kablaj|kablo demeti|konnektör",
    "elektromekanik": r"elektromekanik", "haberleşme": r"haberleşme|\brf\b|anten", "yazılım": r"yazılım",
    "hidrolik": r"hidrolik|pnömatik", "yedek parça": r"yedek parça|yapısal montaj", "kabin": r"\bkabin",
    "kara araçları": r"kara araç|zırhlı araç|askeri araç", "hava / deniz": r"hava / deniz|hava ve deniz|deniz platform|havacılık",
    "zırh": r"\bzırh", "insansız": r"insansız", "robotik": r"robot", "iş makine": r"iş makine"}.items()}
ETIKET = {"malzeme tedarik": "Malzeme tedarik", "döküm": "Döküm", "dövme": "Dövme", "sac": "Sac şekillendirme",
          "talaşlı": "Talaşlı imalat", "ısıl işlem": "Isıl işlem", "yüzey": "Yüzey işlem", "kaynak": "Kaynak", "kalıp": "Kalıp",
          "plastik": "Plastik", "kauçuk": "Kauçuk", "kompozit": "Kompozit", "elektronik kart": "Elektronik kart",
          "kablaj": "Kablaj", "elektromekanik": "Elektromekanik", "haberleşme": "Haberleşme", "yazılım": "Yazılım",
          "hidrolik": "Hidrolik", "yedek parça": "Yedek parça ve montaj", "kabin": "Kabin", "kara araçları": "Kara araçları",
          "hava / deniz": "Hava ve deniz platformları", "zırh": "Zırh", "insansız": "İnsansız sistemler", "robotik": "Robotik",
          "iş makine": "İş makinesi"}
# Yerine geçmeyi ve zinciri anlamsızlaştıran genel alanlar
_GENEL_RE = re.compile(r"ar-?ge\b|ar&ge|\barge\b|tasarım|danışmanlık|destekleyici|diğer|çözüm ortaklığı|yardımcı|vakıf|dernek|"
                       r"eğitim|savunma sanayi")


def _yerine_alanlari(f) -> set:
    """Aynı işi yapan firmayı bulmak için: küme faaliyet alanları + rehber sektörleri (web etiketleri hariç)."""
    return set(f["alanlar"]) | set(f["sektorler"])


@_lru_cache(maxsize=8192)
def _adim(ad: str) -> tuple:
    k = _kucuk(ad)
    return tuple(t for t, rx in _TERIM_RE.items() if rx.search(k))


def _terimler(adlar) -> dict:
    """İş adlarından zincir adımlarını çıkarır: {adım: [eşleşen iş adları]}."""
    out = {}
    for a in adlar:
        for t in _adim(a):
            out.setdefault(t, []).append(a)
    return out


# Adımın çıktısı: kanıt cümlesinde "neden girdi verir" sorusunun cevabı
CIKTI = {"malzeme tedarik": "metal, plastik ve kimyasal hammadde, yarı mamul", "döküm": "dökme ham parça",
         "dövme": "dövme ham parça", "sac": "kesilmiş ve bükülmüş sac parça", "talaşlı": "işlenmiş hassas metal parça",
         "ısıl işlem": "sertleştirilmiş parça", "yüzey": "kaplanmış ya da boyanmış parça", "kaynak": "kaynaklı gövde ve konstrüksiyon",
         "kalıp": "kalıp ve fikstür", "plastik": "plastik parça", "kauçuk": "kauçuk parça ve conta", "kompozit": "kompozit parça",
         "elektronik kart": "dizgisi yapılmış elektronik kart", "kablaj": "kablo demeti", "elektromekanik": "elektromekanik alt sistem",
         "yazılım": "yazılım", "haberleşme": "haberleşme ve RF cihazı", "hidrolik": "hidrolik ve pnömatik sistem",
         "yedek parça": "yedek parça ve montajlı grup", "kabin": "kabin", "kara araçları": "kara aracı",
         "hava / deniz": "hava ve deniz platformu", "zırh": "zırh", "insansız": "insansız sistem", "robotik": "robotik sistem",
         "iş makine": "iş makinesi"}


def _etiket_kaynagi(f: dict, etiket: str, kume_adlari: dict) -> dict:
    """Bir iş etiketinin firmaya nereden geldiği: küme sitesindeki faaliyet alanı, OSTİM rehberi sektörü ya da web sitesi metni."""
    if etiket in f["alanlar"]:
        ks = [s_ for s_ in f["kaynaklar"] if s_["tur"] == "kume"]
        return {"ad": etiket, "kaynak": "küme sitesindeki faaliyet alanı",
                "nerede": ", ".join(KUME_KISA.get(s_["kume"], s_["kume"]) for s_ in ks) + " kümesi" if ks else "küme sitesi",
                "url": ks[0]["url"] if ks else ""}
    if etiket in f["sektorler"]:
        rs = [s_ for s_ in f["kaynaklar"] if s_["tur"] == "rehber"]
        return {"ad": etiket, "kaynak": "OSTİM firma rehberindeki sektör", "nerede": "ostim.org.tr", "url": rs[0]["url"] if rs else ""}
    return {"ad": etiket, "kaynak": "firma web sitesinin metni", "nerede": (f["web"] or "").replace("https://", "").replace("http://", ""),
            "url": f["web"] or ""}


@app.get("/api/panel/etki", dependencies=[Depends(panel_auth)])
def panel_etki(firma: str = "", ilan: str = "", anahtar: str = ""):
    """Bir firma düşerse zincirde kim etkilenir (tahmin). anahtar=firma anahtarı, firma=kaynak adresi ya da ilan=ilan adresi.
    Kurallar: aynı işi yapan firma 'yerine geçebilir' listesine girer, öncesi/sonrası sayılmaz.
    Önceki halka: firmanın işine girdi veren adımı yapanlar (firmanın kendi yaptığı adımlar hariç).
    Sonraki halka: firmanın çıktısını kullanan adımı yapanlar. Ar-Ge, tasarım, danışmanlık gibi genel alanlar kullanılmaz.
    Her bağ için kanıt döner: kural cümlesi ve her iki taraftaki iş etiketinin kaynağı.
    Önceki ve sonraki halkayı yapay zekâ firma kayıtlarından seçer (zincir_ai); cevap vermezse yukarıdaki kurallar kullanılır."""
    F = _index()
    hedef = F.get(anahtar) if anahtar else None
    if not hedef and firma:
        hedef = next((f for f in F.values() if any(k["url"] == firma for k in f["kaynaklar"])), None)
    if not hedef and ilan:
        with _ilan_db() as c:
            r = c.execute("select baslik from ilanlar where url=?", (ilan,)).fetchone()
        hedef = F.get(_kume.anahtar(r["baslik"])) if r else None
    if not hedef:
        return {"eslesme": None}
    kumeler = set(hedef["kumeler"])
    alan_n = {}
    for f in F.values():
        for a in _yerine_alanlari(f):
            alan_n[a] = alan_n.get(a, 0) + 1
    genel = lambda a: bool(_GENEL_RE.search(_kucuk(a))) and not _adim(a)
    hedef_isler = sorted(_yerine_alanlari(hedef), key=_tr_sira)
    ozel = {a for a in hedef_isler if not genel(a)}
    kendi = _terimler([a for a in _yerine_alanlari(hedef) | set(hedef["yetenekler"]) if not genel(a)])
    once_t, sonra_t = {}, {}   # adım -> hedefin hangi adımı yüzünden
    for t in kendi:
        o, s_ = ZINCIR.get(t, ([], []))
        for x in o:
            if x not in kendi:
                once_t.setdefault(x, []).append(t)
        for x in s_:
            if x not in kendi:
                sonra_t.setdefault(x, []).append(t)

    def kayit(f, es, adimlar=(), yon=""):
        r = {"ad": f["ad"], "anahtar": f["anahtar"], "url": f["kaynaklar"][0]["url"] if f["kaynaklar"] else "",
             "alanlar": sorted(set(es), key=lambda a: alan_n.get(a, 0))[:3],
             "ayni_kume": bool(set(f["kumeler"]) & kumeler), "kume_uyesi": bool(f["kumeler"]), "risk": bool(f["risk"]),
             "kumeler": f["kumeler"]}
        if adimlar:
            r["adim"] = ETIKET[adimlar[0]]
            r["adimlar"] = [ETIKET[t] for t in adimlar]
            hedef_t = sorted({h for t in adimlar for h in (once_t if yon == "once" else sonra_t).get(t, [])})
            r["hedef_adim"] = [ETIKET[h] for h in hedef_t]
            r["kanit"] = [_etiket_kaynagi(f, a, {}) for a in sorted(set(es), key=_tr_sira)[:4]]
        return r

    yerine, once_l, sonra_l = [], [], []
    ayni = {a: [] for a in ozel}
    once_say, sonra_say = dict.fromkeys(once_t, 0), dict.fromkeys(sonra_t, 0)
    for f in F.values():
        if f is hedef:
            continue
        fal = _yerine_alanlari(f)
        ortak = fal & ozel
        if ortak:   # aynı işi yapıyor: rakip/yedek, tedarikçi sayılmaz
            for a in ortak:
                ayni[a].append(f)
            r = kayit(f, ortak)
            r["_p"] = sum(1 / alan_n.get(a, 1) for a in ortak)   # nadir alanı paylaşan önce
            yerine.append(r)
            continue
        ter = _terimler([a for a in (fal or set(f["yetenekler"])) if not genel(a)])
        o = [t for t in ter if t in once_t]
        s_ = [t for t in ter if t in sonra_t]
        if o and len(o) >= len(s_):
            for t in o:
                once_say[t] += 1
            once_l.append(kayit(f, [a for t in o for a in ter[t]], o, "once"))
        elif s_:
            for t in s_:
                sonra_say[t] += 1
            sonra_l.append(kayit(f, [a for t in s_ for a in ter[t]], s_, "sonra"))
    yerine.sort(key=lambda x: (not x["ayni_kume"], -x["_p"], _tr_sira(x["ad"])))
    for r in yerine:
        r.pop("_p")
    sira = lambda x: (not x["ayni_kume"], not x["kume_uyesi"], not x["risk"], _tr_sira(x["ad"]))
    once_l.sort(key=sira)
    sonra_l.sort(key=sira)
    kume_ici = lambda f: bool(set(f["kumeler"]) & kumeler)
    isler = []
    for a in hedef_isler:
        if genel(a):
            isler.append({"alan": a, "genel": True, "n": alan_n.get(a, 1) - 1, "ornek": []})
        else:
            l = sorted(ayni[a], key=lambda f: (not kume_ici(f), bool(f["risk"]), _tr_sira(f["ad"])))
            isler.append({"alan": a, "genel": False, "n": len(l), "kaynak": _etiket_kaynagi(hedef, a, {}),
                          "ornek": [{"ad": f["ad"], "anahtar": f["anahtar"], "risk": bool(f["risk"])} for f in l[:8]]})
    isler.sort(key=lambda x: (x["genel"], x["n"], _tr_sira(x["alan"])))

    def gruplar(say, tt, yon):
        out = []
        for t, n in sorted(say.items(), key=lambda x: -x[1]):
            if not n:
                continue
            cumle = [f"{ETIKET[t]} yapanlar {CIKTI.get(t, ETIKET[t].lower())} üretir; bu, firmanın {ETIKET[h]} işine girdi olur."
                     if yon == "once" else
                     f"Firmanın {ETIKET[h]} çıktısı ({CIKTI.get(h, ETIKET[h].lower())}), {ETIKET[t]} yapanların girdisidir."
                     for h in tt[t][:3]]
            out.append({"adim": ETIKET[t], "icin": ", ".join(ETIKET[x] for x in tt[t]), "n": n, "aciklama": cumle})
        return out

    kanit_hedef = []
    for t, etiketler in kendi.items():
        kanit_hedef.append({"adim": ETIKET[t], "etiketler": [_etiket_kaynagi(hedef, a, {}) for a in sorted(set(etiketler), key=_tr_sira)[:5]]})
    zincir = {"kaynak": "kural", "adimlar": [ETIKET[t] for t in kendi], "kanit_hedef": kanit_hedef,
              "once": once_l[:400], "once_sayi": len(once_l), "once_neden": gruplar(once_say, once_t, "once"),
              "sonra": sonra_l[:400], "sonra_sayi": len(sonra_l), "sonra_neden": gruplar(sonra_say, sonra_t, "sonra")}
    ai = _zincir_ai.bul(hedef, {r["anahtar"] for r in yerine})
    if ai:
        ks = hedef["kaynaklar"]
        zincir = {"kaynak": "ai", "adimlar": [x["ad"] for x in ai["isler"]],
                  "kanit_hedef": [{"adim": x["ad"], "etiketler": [{"ad": x["kanit"], "kaynak": "firmanın kaydından", "nerede": "kaynak" if ks else "OSTİM kaydı",
                                                                   "url": ks[0]["url"] if ks else ""}]} for x in ai["isler"]]}
        for yon, ad in (("alir", "once"), ("satar", "sonra")):
            l, neden = [], []
            for g in ai[yon]:
                n = 0
                for a, sebep in g["firmalar"].items():
                    f = F.get(a)
                    if not f:
                        continue
                    n += 1
                    l.append({**kayit(f, _yerine_alanlari(f)), "adim": g["ad"], "adimlar": [g["ad"]], "hedef_adim": [hedef["ad"]],
                              "kanit": [{"ad": sebep, "kaynak": "yapay zekâ, firma kaydından", "nerede": f["web"] or "OSTİM kaydı", "url": f["web"] or ""}]})
                if n:
                    neden.append({"adim": g["ad"], "icin": "", "n": n, "aciklama": [g["neden"]]})
            zincir.update({ad: l, ad + "_sayi": len(l), ad + "_neden": neden})
    return {
        "eslesme": {"ad": hedef["ad"], "anahtar": hedef["anahtar"], "url": hedef["kaynaklar"][0]["url"] if hedef["kaynaklar"] else "",
                    "kumeler": sorted(kumeler), "alanlar": sorted(hedef["alanlar"]), "sektorler": sorted(hedef["sektorler"]),
                    "yetenekler": sorted(hedef["yetenekler"]), "risk": bool(hedef["risk"]), "logo": hedef["logo"]},
        **zincir,
        "yerine": yerine[:60], "yerine_sayi": len(yerine),
        "isler": isler,
        "kirilgan": [{"alan": x["alan"], "n": x["n"] + 1} for x in isler if not x["genel"] and x["n"] + 1 <= 3],
    }


# ---------------- Yapay zekâ servisi adresi (panelden) ----------------
def _ai_test(url: str) -> dict:
    try:
        req = urllib.request.Request(url.rstrip("/") + "/api/tags", headers={"User-Agent": "OSTIM"})
        with urllib.request.urlopen(req, timeout=8) as r:
            modeller = [m.get("name") for m in json.loads(r.read()).get("models", [])]
        return {"acik": True, "modeller": modeller}
    except Exception as e:
        return {"acik": False, "hata": type(e).__name__}


def _ai_ozet() -> dict:
    try:
        cfg = json.loads(MODEL_CFG.read_text())
    except Exception:
        cfg = {}
    url = cfg.get("url", "")
    return {"birincil": _birincil(),
            "bahadirai": {"url": url, "model": cfg.get("model", "gemma3:27b"), "durum": _ai_test(url) if url else None},
            "bulucu": _bulucu.durum()}


@app.get("/api/panel/ai", dependencies=[Depends(admin_auth)])
def ai_durum():
    return _ai_ozet()


@app.post("/api/panel/ai", dependencies=[Depends(admin_auth)])
def ai_kaydet(birincil: str = Form("bahadirai"), url: str = Form(""), model: str = Form("gemma3:27b")):
    if birincil not in ("bahadirai", "bulucu"):
        raise HTTPException(400, "Geçersiz seçim.")
    url, model = url.strip().rstrip("/"), (model.strip() or "gemma3:27b")
    if url and not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d+)?(/[\w.\-/]*)?", url):
        raise HTTPException(400, "Adres https:// ile başlamalı. Örnek: https://ornek-adres.trycloudflare.com")
    if not re.fullmatch(r"[\w.\-:/]{1,80}", model):
        raise HTTPException(400, "Model adı geçersiz.")
    MODEL_CFG.parent.mkdir(parents=True, exist_ok=True)
    if url:
        MODEL_CFG.write_text(json.dumps({"url": url, "model": model}, ensure_ascii=False))
    AI_CFG.write_text(json.dumps({"birincil": birincil}))
    d = _ai_ozet()
    b = d["bahadirai"]["durum"]
    if b and b.get("acik") and b.get("modeller") and model not in b["modeller"]:
        d["uyari"] = f"Serviste {model} yok. Yüklü olanlar: {', '.join(b['modeller'])}"
    return d


@app.get("/api/panel/ses", dependencies=[Depends(admin_auth)])
def ses_ayar_oku():
    return {**_ses_ayar(), "sesler": [dict(zip(("kod", "cinsiyet", "karakter", "anlatim"), s)) for s in SESLER]}


@app.post("/api/panel/ses", dependencies=[Depends(admin_auth)])
def ses_ayar_yaz(ses: str = Form(...), hiz: str = Form("normal"), dinle: int = Form(0)):
    """dinle=1 yalnız örnek okur, kaydetmez."""
    if ses not in [s[0] for s in SESLER] or hiz not in SES_HIZ:
        raise HTTPException(400, "Geçersiz ses seçimi.")
    if dinle:
        return _ses_uret("Merhaba, ben OSTİM asistanıyım. Size nasıl yardımcı olabilirim?", ses, hiz)
    SES_CFG.write_text(json.dumps({"ses": ses, "hiz": hiz}))
    return ses_ayar_oku()


@app.post("/api/panel/bulucu", dependencies=[Depends(admin_auth)])
def bulucu_ayar(islem: str = Form(...), kod: str = Form(""), anahtar: str = Form(""), no: int = Form(0)):
    """BahadırLLM Finder sağlayıcıları. Yazılan anahtar yönlendiricide şifrelenir, hiçbir yanıtta dönmez."""
    if kod and not re.fullmatch(r"[a-z0-9_-]{2,40}", kod):
        raise HTTPException(400, "Sağlayıcı adı geçersiz.")
    try:
        if islem == "dene":
            return _bulucu.dene()
        if islem == "ekle" and kod:
            k = re.sub(r"[^\x21-\x7e]", "", re.sub(r"\x1b\[20[01]~", "", anahtar))
            if not 8 <= len(k) <= 400:
                raise HTTPException(400, "Anahtar geçersiz görünüyor.")
            _bulucu.anahtar_ekle(kod, k)
        elif islem in ("ac", "kapat") and kod:
            _bulucu.ac_kapat(kod, islem == "ac")
        elif islem == "sil" and no > 0:
            _bulucu.anahtar_sil(no)
        else:
            raise HTTPException(400, "İşlem tanınmadı.")
    except _bulucu.BulucuHata as e:
        raise HTTPException(502, str(e)) from None
    return _bulucu.durum()


# ======================= Birleşik firma dizini, yeni panel uçları, işler =======================
import ag as _ag  # noqa: E402
import firma as _firma  # noqa: E402
import haberler as _haber  # noqa: E402
import isler as _isler  # noqa: E402
import rehber as _rehber  # noqa: E402
import arama as _arama  # noqa: E402
import konum as _konum  # noqa: E402
import ocr as _ocr  # noqa: E402
import tarayici as _tarayici  # noqa: E402
import whatsapp as _wa  # noqa: E402
import pdf as _pdf  # noqa: E402

_TR = str.maketrans({"ç": "c{", "ğ": "g{", "ı": "h{", "ö": "o{", "ş": "s{", "ü": "u{"})


def _tr_sira(s: str) -> str:
    """Türkçe alfabetik sıralama anahtarı (ç, ğ, ı, ö, ş, ü doğru yerde)."""
    return _kucuk(s).translate(_TR)


def _tablolar(c) -> set:
    return {r[0] for r in c.execute("select name from sqlite_master where type='table'")}


_IDX = {"surum": None, "F": {}}
_IDX_KILIT = threading.Lock()
_SURUM_TABLO = ["kume_firma", "firma_alan", "rehber_firma", "rehber_sektor", "sektorler", "firma_detay", "web_profil", "ilanlar",
                "firma_arama", "firma_secim", "basvuru_firma"]


def _surum(c, var: set) -> tuple:
    out = []
    for t in _SURUM_TABLO:
        if t in var:
            kol = ", max(alindi)" if t in ("rehber_firma", "sektorler", "firma_detay", "web_profil", "ilanlar", "firma_arama",
                                           "firma_secim", "basvuru_firma") else ""
            out.append(tuple(c.execute(f"select count(*), max(rowid){kol} from {t}").fetchone()))
    return tuple(out)


def _index() -> dict:
    """Tüm kaynakları firma anahtarına göre birleştirir: küme üyelikleri, rehber, künye, web profili, ilanlar.
    Veri değişmedikçe bellekten döner."""
    with _ilan_db() as c:
        var = _tablolar(c)
        surum = _surum(c, var)
        if _IDX["surum"] == surum:
            return _IDX["F"]
        with _IDX_KILIT:
            if _IDX["surum"] == surum:
                return _IDX["F"]
            F, url2a = {}, {}

            def al(ad):
                a = _kume.anahtar(ad)
                if not a:
                    return None, None
                f = F.get(a)
                if f is None:
                    f = F[a] = {"anahtar": a, "ad": (ad or "").strip(), "kumeler": set(), "alanlar": set(), "sektorler": set(),
                                "yetenekler": set(), "sertifikalar": set(), "kaynaklar": [], "telefon": "", "eposta": "",
                                "web": "", "logo": "", "adres": "", "aciklama": "", "risk": [],
                                "detay_durum": None, "web_durum": None, "web_kaynak": "", "web_eski": "",
                                "linkedin": "", "resim_sayi": 0, "secim": None}
                return a, f

            if "kume_firma" in var:
                for r in c.execute("select kume, url, ad from kume_firma"):
                    a, f = al(r["ad"])
                    if f:
                        f["kumeler"].add(r["kume"])
                        f["kaynaklar"].append({"tur": "kume", "kume": r["kume"], "url": r["url"]})
                        url2a[r["url"]] = a
            if "firma_alan" in var:
                for r in c.execute("select url, alan from firma_alan"):
                    a = url2a.get(r["url"])
                    if a:
                        F[a]["alanlar"].add(r["alan"])
            if "rehber_firma" in var:
                for r in c.execute("select url, ad, telefon, eposta, logo from rehber_firma"):
                    a, f = al(r["ad"])
                    if f:
                        f["kaynaklar"].append({"tur": "rehber", "url": r["url"]})
                        f["telefon"] = f["telefon"] or (r["telefon"] or "")
                        f["eposta"] = f["eposta"] or (r["eposta"] or "")
                        f["logo"] = f["logo"] or (r["logo"] or "")
                        url2a[r["url"]] = a
            if "rehber_sektor" in var:
                sad = {r["url"]: r["ad"] for r in c.execute("select url, ad from sektorler")} if "sektorler" in var else {}
                for r in c.execute("select sektor, url from rehber_sektor"):
                    a = url2a.get(r["url"])
                    if a:
                        F[a]["sektorler"].add(sad.get(r["sektor"], r["sektor"]))
            if "firma_detay" in var:
                for r in c.execute("select url, veri, durum from firma_detay"):
                    a = url2a.get(r["url"])
                    if not a:
                        continue
                    f = F[a]
                    if r["durum"] != "ok":
                        f["detay_durum"] = f["detay_durum"] or r["durum"]
                        continue
                    try:
                        d = json.loads(r["veri"])
                    except Exception:
                        continue
                    f["detay_durum"] = "ok"
                    f["telefon"] = f["telefon"] or next(iter(d.get("telefonlar") or []), "")
                    f["eposta"] = f["eposta"] or next(iter(d.get("epostalar") or []), "")
                    f["adres"] = f["adres"] or next(iter(d.get("adresler") or []), "")
                    f["web"] = f["web"] or next((w for w in d.get("web") or [] if _firma.site_uygun(_firma.site_kok(w))), "")
                    f["logo"] = d.get("logo") or f["logo"]
                    f["sertifikalar"].update(d.get("sertifikalar") or [])
                    if len(d.get("aciklama") or "") > len(f["aciklama"]):
                        f["aciklama"] = d["aciklama"]
            if "basvuru_firma" in var:                       # başvurusu onaylanıp rehberde olmayan firmalar
                for r in c.execute("select ad, telefon, eposta, web, adres, aciklama from basvuru_firma"):
                    a, f = al(r["ad"])
                    if f:
                        for k in ("telefon", "eposta", "web", "adres", "aciklama"):
                            f[k] = f[k] or (r[k] or "")
            # İnternet aramasının bulduğu resmi site: künyede site yoksa ya da künyedeki site kapalıysa o kullanılır
            ara_web = {}
            if "firma_arama" in var:
                for r in c.execute("select anahtar, veri from firma_arama"):
                    if r["anahtar"] not in F:
                        continue
                    try:
                        v = json.loads(r["veri"])
                    except Exception:
                        continue
                    if v.get("resmi_site"):
                        ara_web[r["anahtar"]] = v["resmi_site"]
                    if (v.get("linkedin") or {}).get("url"):
                        F[r["anahtar"]]["linkedin"] = v["linkedin"]["url"]
            # Panelde kullanıcının açıp doğruladığı bağlantılar: seçilen site ve LinkedIn öne geçer; rehber ya da ilan
            # sayfasından gelen telefon, e-posta, adres ve tanıtım yalnız boş alanı doldurur
            if "firma_secim" in var:
                for r in c.execute("select anahtar, veri from firma_secim"):
                    f = F.get(r["anahtar"])
                    if not f:
                        continue
                    try:
                        v = json.loads(r["veri"])
                    except Exception:
                        continue
                    if not isinstance(v, dict):
                        continue
                    f["secim"] = v
                    if (v.get("linkedin") or {}).get("url"):
                        f["linkedin"] = v["linkedin"]["url"]
                    for s in v.get("kaynaklar") or []:
                        f["telefon"] = f["telefon"] or next(iter(s.get("telefonlar") or []), "")
                        f["eposta"] = f["eposta"] or next(iter(s.get("epostalar") or []), "")
                        f["adres"] = f["adres"] or (s.get("adres") or "")
                        f["aciklama"] = f["aciklama"] or (s.get("aciklama") or "")
            wp = {r["site"]: r for r in c.execute("select site, veri, durum from web_profil")} if "web_profil" in var else {}
            for f in F.values():
                k = _firma.site_kok(f["web"]) if f["web"] else ""
                w = wp.get(k)
                yedek = ara_web.get(f["anahtar"])
                secilen = ((f["secim"] or {}).get("site") or {}).get("url")
                if secilen:
                    if _firma.site_kok(secilen) != k:
                        f["web_eski"], f["web"] = f["web"], secilen
                        k = _firma.site_kok(secilen)
                        w = wp.get(k)
                    f["web_kaynak"] = "secim"
                elif yedek and _firma.site_kok(yedek) != k and (not f["web"] or (w and w["durum"] in SITE_KAPALI)):
                    f["web_eski"], f["web"], f["web_kaynak"] = f["web"], yedek, "internet"
                    k = _firma.site_kok(yedek)
                    w = wp.get(k)
                if not w:
                    continue
                f["web_durum"] = w["durum"]
                if w["durum"] == "ok":
                    try:
                        v = json.loads(w["veri"])
                    except Exception:
                        continue
                    f["sertifikalar"].update(v.get("sertifikalar") or [])
                    yet = [y["ad"] for y in v.get("yetenekler") or []]
                    if int(v.get("surum") or 1) < _firma.PROFIL_SURUM:   # eski desenle çıkmış belirsiz yetenekler
                        sakli = " ".join(str(v.get(x) or "") for x in ("baslik", "aciklama", "hakkinda", "urun_metni",
                                                                          "kalite_metni", "gorsel_metin", "pdf_metin"))
                        yet = [y for y in yet if y not in _firma.BELIRSIZ or any(d.search(sakli) for d in _firma._YETENEK_RE.get(y, []))]
                    f["yetenekler"].update(yet)
                    f["resim_sayi"] = len(v.get("resimler") or [])
            if "ilanlar" in var:
                for r in c.execute("select url, baslik, tur, kategori, tarih, il from ilanlar order by tarih desc"):
                    f = F.get(_kume.anahtar(r["baslik"]))
                    if f:
                        f["risk"].append(dict(r))
            for f in F.values():
                for k in ("kumeler", "alanlar", "sektorler", "yetenekler", "sertifikalar"):
                    f[k] = sorted(f[k], key=_tr_sira)
            _IDX.update(surum=surum, F=F)
            return F


def _kisa(f: dict) -> dict:
    """Listelerde kullanılan firma özeti."""
    return {"anahtar": f["anahtar"], "ad": f["ad"], "kumeler": f["kumeler"], "sektorler": f["sektorler"][:3],
            "sektor_sayi": len(f["sektorler"]), "alan_sayi": len(f["alanlar"]), "telefon": f["telefon"],
            "eposta": f["eposta"], "web": f["web"], "logo": f["logo"], "sertifikalar": f["sertifikalar"][:6],
            "yetenekler": f["yetenekler"][:4], "risk": len(f["risk"]),
            "son_risk": f["risk"][0] if f["risk"] else None, "web_durum": f["web_durum"], "detay_durum": f["detay_durum"],
            "rehberde": any(k["tur"] == "rehber" for k in f["kaynaklar"])}


KUME_KISA = {"ossa": "Savunma", "htk": "Haberleşme", "isim": "İş makineleri", "medikal": "Medikal", "enerji": "Enerji",
             "kaucuk": "Kauçuk", "arus": "Raylı sistemler"}
SITE_KAPALI = ("alan adı çözülemiyor", "park", "ulaşılamıyor")


@app.get("/api/panel/genel", dependencies=[Depends(panel_auth)])
def panel_genel():
    """Genel bakış ekranı: bütün kaynaklardan sayılar, haftalık ilan akışı, riskli üyeler, işler."""
    F = _index()
    with _ilan_db() as c:
        var = _tablolar(c)
        one = lambda sql, *a: c.execute(sql, a).fetchone()[0]
        ilanlar = [dict(r) for r in c.execute("select url, baslik, tur, kategori, il, tarih, alindi from ilanlar order by tarih desc")]
        kumeler = [dict(r) for r in c.execute("""select k.kod, k.ad, k.firma_sayisi, k.alindi,
                    (select count(distinct alan) from firma_alan a where a.kume=k.kod) alan_sayisi
                    from kumeler k order by k.firma_sayisi desc""")] if "kumeler" in var else []
        haberler = [dict(r) for r in c.execute("select url, kaynak, baslik, tarih, gorsel from haberler order by tarih desc, alindi desc limit 6")] \
            if "haberler" in var else []
        rehber = one("select count(*) from rehber_firma") if "rehber_firma" in var else 0
        sektor = one("select count(*) from sektorler") if "sektorler" in var else 0
        detay = one("select count(*) from firma_detay where durum='ok'") if "firma_detay" in var else 0
        web = {r[0]: r[1] for r in c.execute("select durum, count(*) from web_profil group by durum")} if "web_profil" in var else {}
        son_alim = one("select max(alindi) from ilanlar")
    bugun = time.strftime("%Y-%m-%d")
    gun = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400))
    # son 12 hafta, pazartesi başlangıçlı
    import datetime as _dt
    pzt = _dt.date.today() - _dt.timedelta(days=_dt.date.today().weekday())
    haftalar = [{"baslangic": (pzt - _dt.timedelta(weeks=i)).isoformat(), "konkordato": 0, "iflas": 0, "diger": 0} for i in range(11, -1, -1)]
    for r in ilanlar:
        if not r["tarih"]:
            continue
        for h in reversed(haftalar):
            if r["tarih"] >= h["baslangic"]:
                if r["tarih"] <= bugun:
                    h[r["kategori"] if r["kategori"] in ("konkordato", "iflas") else "diger"] += 1
                break
    iller = {}
    for r in ilanlar:
        if r["il"]:
            iller[r["il"]] = iller.get(r["il"], 0) + 1
    for r in ilanlar[:8]:
        f = F.get(_kume.anahtar(r["baslik"]))
        r["anahtar"] = f["anahtar"] if f else None
        r["kumeler"] = f["kumeler"] if f else []
    # önce küme üyeleri, sonra en yeni ilan
    riskli = sorted((f for f in F.values() if f["risk"]),
                    key=lambda f: (0 if f["kumeler"] else 1, -int((f["risk"][0]["tarih"] or "0").replace("-", "") or 0)))
    coklu = sum(1 for f in F.values() if len(f["kumeler"]) >= 2)
    kapali = sum(1 for f in F.values() if f["web_durum"] in SITE_KAPALI)
    try:
        isler = [{k: i[k] for k in ("kod", "ad", "aktif", "calisiyor", "sonraki", "son")} for i in _isler.durum()]
    except Exception:
        isler = []
    return {
        "ilan": {"toplam": len(ilanlar), "ankara": sum(1 for r in ilanlar if r["il"] == "Ankara"),
                 "son7": sum(1 for r in ilanlar if (r["tarih"] or "") >= gun(7)),
                 "son30": sum(1 for r in ilanlar if (r["tarih"] or "") >= gun(30)),
                 "konkordato": sum(1 for r in ilanlar if r["kategori"] == "konkordato"),
                 "iflas": sum(1 for r in ilanlar if r["kategori"] == "iflas"),
                 "son_alim": son_alim, "haftalik": haftalar,
                 "iller": sorted(({"il": k, "n": v} for k, v in iller.items()), key=lambda x: -x["n"])[:8],
                 "son": ilanlar[:8]},
        "firma": {"tekil": len(F), "kume_uyesi": sum(1 for f in F.values() if f["kumeler"]), "rehber": rehber,
                  "sektor": sektor, "kunye": detay, "web": web.get("ok", 0), "web_toplam": sum(web.values()),
                  "riskli": len(riskli), "coklu": coklu, "site_kapali": kapali},
        "kumeler": kumeler,
        "riskli": [_kisa(f) for f in riskli[:8]],
        "haberler": haberler,
        "isler": isler,
        "ai": {"birincil": _birincil()},
    }


@app.get("/api/panel/firmalar", dependencies=[Depends(panel_auth)])
def panel_firmalar(q: str = "", kume: str = "", sektor: str = "", sertifika: str = "", durum: str = "",
                   sirala: str = "ad", sayfa: int = 1, boyut: int = 60):
    F = _index()
    tum = list(F.values())
    liste = tum
    if q.strip():
        qk = _kucuk(q.strip())
        liste = [f for f in liste if qk in _kucuk(f["ad"]) or any(qk in _kucuk(x) for x in f["alanlar"] + f["sektorler"] + f["yetenekler"])]
    if kume == "yok":
        liste = [f for f in liste if not f["kumeler"]]
    elif kume:
        liste = [f for f in liste if kume in f["kumeler"]]
    if sektor:
        liste = [f for f in liste if sektor in f["sektorler"] or sektor in f["alanlar"]]
    if sertifika:
        liste = [f for f in liste if sertifika in f["sertifikalar"]]
    if durum == "riskli":
        liste = [f for f in liste if f["risk"]]
    elif durum == "profil":
        liste = [f for f in liste if f["web_durum"] == "ok"]
    elif durum == "kopru":
        liste = [f for f in liste if len(f["kumeler"]) >= 2]
    elif durum == "site-kapali":
        liste = [f for f in liste if f["web_durum"] in SITE_KAPALI]
    elif durum == "kunyesiz":
        liste = [f for f in liste if f["detay_durum"] != "ok"]
    if sirala == "risk":
        liste.sort(key=lambda f: (-len(f["risk"]), _tr_sira(f["ad"])))
    elif sirala == "ters":
        liste.sort(key=lambda f: _tr_sira(f["ad"]), reverse=True)
    elif sirala == "alan":
        liste.sort(key=lambda f: (-len(f["alanlar"]), _tr_sira(f["ad"])))
    elif sirala == "kume":
        liste.sort(key=lambda f: (-len(f["kumeler"]), -len(f["alanlar"]), _tr_sira(f["ad"])))
    elif sirala == "sertifika":
        liste.sort(key=lambda f: (-len(f["sertifikalar"]), _tr_sira(f["ad"])))
    else:
        liste.sort(key=lambda f: _tr_sira(f["ad"]))
    boyut = max(10, min(boyut, 200))
    sayfa = max(1, sayfa)

    def say(fn):
        out = {}
        for f in tum:
            for x in fn(f):
                out[x] = out.get(x, 0) + 1
        return out

    sek = say(lambda f: f["sektorler"])
    ser = say(lambda f: f["sertifikalar"])
    return {
        "toplam": len(liste), "sayfa": sayfa, "boyut": boyut,
        "firmalar": [_kisa(f) for f in liste[(sayfa - 1) * boyut: sayfa * boyut]],
        "yuzler": {
            "kume": say(lambda f: f["kumeler"] or ["yok"]),
            "sektor": sorted(({"ad": k, "n": v} for k, v in sek.items()), key=lambda x: -x["n"])[:60],
            "sertifika": sorted(({"ad": k, "n": v} for k, v in ser.items()), key=lambda x: -x["n"])[:20],
            "durum": {"riskli": sum(1 for f in tum if f["risk"]), "profil": sum(1 for f in tum if f["web_durum"] == "ok"),
                      "kopru": sum(1 for f in tum if len(f["kumeler"]) >= 2),
                      "site-kapali": sum(1 for f in tum if f["web_durum"] in SITE_KAPALI),
                      "kunyesiz": sum(1 for f in tum if f["detay_durum"] != "ok")},
        },
    }


def _firma_bul(anahtar: str = "", url: str = "") -> dict:
    F = _index()
    f = F.get(anahtar) if anahtar else None
    if not f and url:
        f = next((x for x in F.values() if any(k["url"] == url for k in x["kaynaklar"])), None)
    if not f:
        raise HTTPException(404, "Firma bulunamadı.")
    return f


def _bahsi_gecen(baslik: str, F: dict) -> list:
    b = " " + re.sub(r"[^\w\s]", " ", _kucuk(baslik)) + " "
    return [a for a in F if len(a) >= 6 and " " in a and f" {a} " in b][:3]


@app.get("/api/panel/firma", dependencies=[Depends(panel_auth)])
def panel_firma(anahtar: str = "", url: str = ""):
    f = _firma_bul(anahtar, url)
    F = _index()
    urller = [k["url"] for k in f["kaynaklar"]]
    with _ilan_db() as c:
        var = _tablolar(c)
        detaylar = []
        if "firma_detay" in var and urller:
            q = ",".join("?" * len(urller))
            for r in c.execute(f"select url, veri, durum, alindi from firma_detay where url in ({q})", urller):
                try:
                    d = json.loads(r["veri"])
                except Exception:
                    d = {}
                detaylar.append({**d, "url": r["url"], "durum": r["durum"], "alindi": r["alindi"]})
        web = None
        site = _firma.site_kok(f["web"]) if f["web"] else ""
        if "web_profil" in var and site:
            r = c.execute("select veri, durum, alindi from web_profil where site=?", (site,)).fetchone()
            if r:
                web = {**json.loads(r["veri"]), "durum": r["durum"], "alindi": r["alindi"]}
        ozet = None
        if "firma_ozet" in var:
            r = c.execute("select metin, ai, alindi from firma_ozet where anahtar=?", (f["anahtar"],)).fetchone()
            ozet = dict(r) if r else None
        haberler = []
        if "haberler" in var:
            for r in c.execute("select url, kaynak, baslik, tarih from haberler order by tarih desc limit 600"):
                if f["anahtar"] in _bahsi_gecen(r["baslik"], F):
                    haberler.append(dict(r))
        kume_ad = {r["kod"]: r["ad"] for r in c.execute("select kod, ad from kumeler")} if "kumeler" in var else {}
    out = {k: v for k, v in f.items()}
    if not out["adres"]:
        out["adres"] = next((a for d in detaylar for a in d.get("adresler") or []), "")
    resimler = [{"i": i, "alt": r.get("alt", ""), "sayfa": r.get("sayfa", "")} for i, r in enumerate((web or {}).get("resimler") or [])]
    out.update({"detaylar": detaylar, "web_profil": web, "ozet": ozet, "haberler": haberler[:10],
                "kume_adlari": {k: kume_ad.get(k, k) for k in f["kumeler"]},
                "internet": _net_isaretle(f, _arama.kayitli(f["anahtar"])), "arama_hazir": _arama.hazir(), "resimler": resimler,
                "profil_surum": int((web or {}).get("surum") or 0), "guncel_surum": _firma.PROFIL_SURUM,
                "sertifika_bilgi": [_sertifika_anlam(x) for x in f["sertifikalar"]]})
    return out


RISK_SURE = 24 * 3600


@app.get("/api/panel/firma/risk", dependencies=[Depends(panel_auth)])
def firma_risk(anahtar: str):
    """konkordato.web.tr şirket sorgusu (ajan API'si, tek istek, 24 saat önbellek)."""
    f = _firma_bul(anahtar)
    with _ilan_db() as c:
        c.execute("create table if not exists risk_sorgu(anahtar text primary key, veri text, alindi real)")
        r = c.execute("select veri, alindi from risk_sorgu where anahtar=?", (f["anahtar"],)).fetchone()
    if r and time.time() - r["alindi"] < RISK_SURE:
        return {**json.loads(r["veri"]), "alindi": r["alindi"], "onbellek": True}
    try:
        u = "https://www.konkordato.web.tr/api/ajan/sirketler?" + urllib.parse.urlencode({"ad": f["anahtar"], "limit": 5})
        req = urllib.request.Request(u, headers={"User-Agent": _ag.UA})
        with urllib.request.urlopen(req, timeout=12) as resp:
            j = json.loads(resp.read())
        sonuc = [{**s, "eslesme": _kume.anahtar(s.get("unvan", "")) == f["anahtar"]} for s in j.get("sonuclar", [])]
        veri = {"toplam": j.get("toplam", len(sonuc)), "sonuclar": sonuc}
    except Exception as e:
        if r:
            return {**json.loads(r["veri"]), "alindi": r["alindi"], "onbellek": True, "uyari": "Kaynağa ulaşılamadı, son sonuç gösteriliyor."}
        return {"toplam": None, "sonuclar": [], "hata": f"Sorgu yapılamadı ({type(e).__name__})."}
    with _ilan_db() as c:
        c.execute("insert or replace into risk_sorgu values (?,?,?)", (f["anahtar"], json.dumps(veri, ensure_ascii=False), time.time()))
    return {**veri, "alindi": time.time(), "onbellek": False}


_KUNYE_KILIT, _WEB_KILIT = threading.Lock(), threading.Lock()   # aynı anda tek künye, tek site okuması


@app.post("/api/panel/firma/yenile", dependencies=[Depends(panel_auth)])
def firma_yenile(anahtar: str = Form(""), kapsam: str = Form("hepsi"), zorla: int = Form(0)):
    """Firmayı kaynaktan şimdi okur.
    kapsam: kunye (kart açılınca, hızlı), web (firma sitesi: düz okuma, REA, OCR, PDF), arama (internette ada göre arama),
    hepsi (künye + ürünler + site; site yoksa ya da açılmazsa internette arar). Panelden açılan firma kullanıcı isteğidir:
    robots.txt kapalı site bir kez okunur ve not düşülür; bot koruması hiçbir durumda geçilmez."""
    if kapsam not in ("kunye", "web", "arama", "hepsi"):
        raise HTTPException(400, "Geçersiz kapsam.")
    f = _firma_bul(anahtar)
    adimlar, webler = [], []
    if kapsam in ("kunye", "hepsi"):
        if not _KUNYE_KILIT.acquire(timeout=20):
            raise HTTPException(429, "Başka bir firma okunuyor. Birkaç saniye sonra tekrar dene.")
        try:
            for k in f["kaynaklar"][:2 if kapsam == "kunye" else 4]:
                d = _firma.detay_cek(k["url"], urunler=(kapsam == "hepsi"))
                adimlar.append({"kaynak": k["url"], "tur": "künye", "durum": d.get("durum")})
                webler += [w for w in d.get("web") or [] if _firma.site_uygun(_firma.site_kok(w))]
        finally:
            _KUNYE_KILIT.release()
    web_sonuc = None

    def site_oku(web):
        if not _WEB_KILIT.acquire(timeout=120):
            raise HTTPException(429, "Başka bir firma sitesi okunuyor. Biraz sonra tekrar dene.")
        try:
            v = _firma.web_cek(web, kullanici=True, ad=f["ad"])
        finally:
            _WEB_KILIT.release()
        adimlar.append({"kaynak": v.get("site"), "tur": "web sitesi", "durum": v.get("durum"), "not": v.get("not"),
                        "yontem": v.get("yontem")})
        return v

    if kapsam in ("web", "hepsi"):
        web = next(iter(webler), "") or _firma_bul(f["anahtar"])["web"]
        if web:
            web_sonuc = site_oku(web)
        else:
            adimlar.append({"kaynak": "", "tur": "web sitesi", "durum": "yok", "not": "Künyede web sitesi adresi yok."})
    ara = kapsam == "arama" or (kapsam == "hepsi" and (not web_sonuc or web_sonuc.get("durum") != "ok"))
    if ara:
        if not _arama.hazir():
            adimlar.append({"tur": "internet araması", "durum": "yok",
                            "not": "Arama anahtarı yok (Yapay zekâ → Arama servisleri)."})
        else:
            try:
                bilinen = tuple(x for x in [f["web"], f.get("web_eski")] if x)
                r = _arama.firma_ara(f["anahtar"], f["ad"], bilinen=bilinen, zorla=bool(zorla) or kapsam == "arama")
                adimlar.append({"tur": "internet araması", "durum": "ok" if r.get("motor") else "sonuç yok",
                                "not": f"{_arama.MOTOR_AD.get(r.get('motor'), '')}: site {r.get('resmi_site') or 'bulunamadı'}"
                                       f"{', LinkedIn bulundu' if r.get('linkedin') else ''}"})
                yeni = r.get("resmi_site")
                if yeni and _firma.site_kok(yeni) != _firma.site_kok(f["web"] or "") and kapsam != "kunye":
                    site_oku(yeni)
            except _arama.AramaYok as e:
                adimlar.append({"tur": "internet araması", "durum": "yok", "not": str(e)})
            except Exception as e:
                adimlar.append({"tur": "internet araması", "durum": "hata", "not": f"{type(e).__name__}: {e}"[:200]})
    return {**panel_firma(anahtar=f["anahtar"]), "adimlar": adimlar}


# ---------------- Profili seçilen bağlantıyla doldurma ----------------
# İnternet sonuçlarından biri ya da elle girilen bağlantı: kullanıcı önce açıp bakar, doğruysa "Profili bu bilgiyle doldur".
# LinkedIn ve sosyal medya okunmaz (oturum ister, bot kabul etmez); bağlantı profile eklenir. Firma sitesi baştan okunur.
# Rehber, ilan ya da haber sayfası bir kez okunur; firmaya ait telefon, e-posta, adres ve tanıtım profile eklenir.
# Elle girilen adres yalnız herkese açık ağdan okunur (yerel ve özel ağ adreslerine bağlanılmaz, tarayıcı açılmaz).
SOSYAL_AGLAR = {**_firma.SOSYAL, "tiktok": ("tiktok.com",)}
SOSYAL_AD = {"linkedin": "LinkedIn", "instagram": "Instagram", "facebook": "Facebook", "x": "X", "youtube": "YouTube",
             "tiktok": "TikTok"}
_SECIM_KILIT = threading.Lock()
_IKINCI_DUZEY = re.compile(r"com|org|net|gov|edu|gen|biz|info|av|bel|k12|tsk|pol|web|name|tel|dr|bbs|co|ac")
_ADRES = re.compile(r"adres(?:i|imiz)?\s*[:：\-]?\s*(.{12,200}?)\s*(?=\b(?:tel|telefon|gsm|cep|faks|fax|e-?posta|e-?mail|"
                    r"mail|web|www|harita|yol tarifi|yetkili|kategori|sekt[öo]r|[çc]al[ıi][şs]ma|hakk[ıi]nda|adres\w*)\b|$)", re.I)
_ADRES_IZ = re.compile(r"\d|\bmah|\bcad|\bsok|\bsk\b|bulv|\bblv|\bosb\b|sanayi|organize|/\s*\w+$", re.I)


def _sosyal_tur(host: str) -> str:
    host = (host or "").lower().removeprefix("www.")
    return next((ad for ad, alanlar in SOSYAL_AGLAR.items() for a in alanlar if host == a or host.endswith("." + a)), "")


def _kayitli_alan(host: str) -> str:
    """Kayıtlı alan adı: www.x.com.tr → x.com.tr, a.b.com → b.com."""
    p = (host or "").lower().split(".")
    n = 3 if len(p) >= 3 and len(p[-1]) == 2 and _IKINCI_DUZEY.fullmatch(p[-2]) else 2
    return ".".join(p[-n:])


def _baglanti_norm(url: str) -> str:
    """Seçilen ya da elle girilen bağlantıyı denetler ve sadeleştirir: yalnız http(s), alan adlı, standart port."""
    hata = HTTPException(400, "Geçerli bir web bağlantısı gir (ör. https://www.linkedin.com/company/firma-adi).")
    u = (url or "").strip()
    if not u or len(u) > 600 or re.search(r"\s", u):
        raise hata
    if not re.match(r"[a-z][a-z0-9+.\-]*://", u, re.I):
        u = "https://" + u.lstrip("/")
    try:
        p = urllib.parse.urlsplit(u)
        port = p.port
        host = (p.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError):
        raise hata from None
    if (p.scheme.lower() not in ("http", "https") or p.username or p.password or port not in (None, 80, 443)
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9\-]{1,59})", host)):
        raise hata
    yol = urllib.parse.quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
    sorgu = urllib.parse.quote(p.query, safe="/%:@!$&'()*+,;=-._~?")
    return f"{p.scheme.lower()}://{host}{f':{port}' if port else ''}{yol}{'?' + sorgu if sorgu else ''}"


def _baglanti_anahtar(u: str) -> str:
    """Karşılaştırma için: www'siz host + sondaki / atılmış yol + sorgu."""
    try:
        u = _baglanti_norm(u)
    except HTTPException:
        pass
    p = urllib.parse.urlsplit((u or "").strip())
    return (p.hostname or "").lower().removeprefix("www.") + p.path.rstrip("/") + (f"?{p.query}" if p.query else "")


def _baglanti_turu(f: dict, url: str, net: dict | None) -> str:
    """linkedin | sosyal | site (firmanın kendi sitesi) | sayfa (rehber, ilan, haber sayfası). Ağa çıkmaz."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")
    s = _sosyal_tur(host)
    if s:
        return "linkedin" if s == "linkedin" else "sosyal"
    if not host or _arama._dizin_mi(host):
        return "sayfa"
    net = net or {}
    resmi = {_arama._host(x) for x in (net.get("resmi_site"), (net.get("bilgi") or {}).get("web"), f.get("web")) if x}
    if host in resmi:
        return "site"
    kel = _arama.ayirt_edici(f["ad"])
    return "site" if kel and _arama._puan(kel, url, "") >= 3 else "sayfa"


def _net_isaretle(f: dict, net: dict | None) -> dict | None:
    """İnternet sonuçlarına bağlantı türünü ve profile eklenip eklenmediğini yazar (paneldeki seçilebilir liste için)."""
    if not net:
        return net
    sec = f.get("secim") or {}
    ekli = {_baglanti_anahtar(x["url"]) for x in [sec.get("linkedin") or {}, *(sec.get("sosyal") or {}).values(),
                                                  *(sec.get("kaynaklar") or [])] if isinstance(x, dict) and x.get("url")}
    site_host = _arama._host((sec.get("site") or {}).get("url") or "")

    def isaretle(x):
        u = x.get("url") or ""
        x["tur"] = _baglanti_turu(f, u, net)
        x["profilde"] = _baglanti_anahtar(u) in ekli or bool(site_host and x["tur"] == "site" and _arama._host(u) == site_host)

    for x in net.get("sonuclar") or []:
        isaretle(x)
    if (net.get("linkedin") or {}).get("url"):
        isaretle(net["linkedin"])
    if net.get("resmi_site"):
        net["resmi_profilde"] = bool(site_host and _arama._host(net["resmi_site"]) == site_host)
    return net


def _bilinen_baglantilar(f: dict, net: dict) -> set:
    """Aramada çıkmış ya da künyede kayıtlı bağlantılar; bunların dışındaki adres 'elle girilmiş' sayılır."""
    l = [x.get("url") for x in net.get("sonuclar") or []] + [(net.get("linkedin") or {}).get("url"), net.get("resmi_site"),
                                                             (net.get("bilgi") or {}).get("web"), f.get("web"), f.get("web_eski")]
    return {_baglanti_anahtar(x) for x in l if x}


def _secim_al(c, anahtar: str) -> dict:
    c.execute("create table if not exists firma_secim(anahtar text primary key, veri text, alindi real)")
    r = c.execute("select veri from firma_secim where anahtar=?", (anahtar,)).fetchone()
    try:
        v = json.loads(r["veri"]) if r else {}
    except Exception:
        v = {}
    return v if isinstance(v, dict) else {}


def _secim_guncelle(anahtar: str, fn):
    """firma_secim kaydını kilit altında okuyup değiştirir; boş kalırsa siler."""
    with _SECIM_KILIT, _ilan_db() as c:
        v = _secim_al(c, anahtar)
        fn(v)
        if v.get("site") or v.get("linkedin") or v.get("sosyal") or v.get("kaynaklar"):
            c.execute("insert or replace into firma_secim values (?,?,?)", (anahtar, json.dumps(v, ensure_ascii=False), time.time()))
        else:
            c.execute("delete from firma_secim where anahtar=?", (anahtar,))


def _ad_gecer(kel: list, metin: str) -> bool:
    t = _arama._katla(metin or "")
    return bool(kel) and any(re.search(rf"\b{re.escape(k)}", t) for k in kel)


def _ad_cevresi(metin: str, kel: list, once: int = 0, sonra: int = 420) -> str:
    """Sayfa metninde firma adının geçtiği yerlerin çevresi: rehber sayfasındaki yan listeden başka firmanın bilgisi karışmasın."""
    if not kel:
        return ""
    metin = metin[:120_000]
    tk = _arama._katla(metin)
    konum = None
    if len(tk) != len(metin):           # katlama uzunluğu değiştirdiyse (bağlı harf vb.) konumları harf harf eşle
        parcalar, konum = [], []
        for i, ch in enumerate(metin):
            k = _arama._katla(ch)
            parcalar.append(k)
            konum.extend([i] * len(k))
        tk = "".join(parcalar)
    parca, son = [], 0
    for m in re.finditer(rf"\b{re.escape(max(kel, key=len))}", tk):
        i = konum[m.start()] if konum else m.start()
        a, b = max(i - once, son), min(i + sonra, len(metin))
        if a < b:
            parca.append(metin[a:b])
            son = b
        if len(parca) >= 4:
            break
    return "\n".join(parca)


def _adres_bul(metin: str) -> str:
    """Metindeki "Adres:" etiketinin ardındaki adres (her "adres" geçişi ayrı denenir; e-posta/web adresi atlanır)."""
    metin = metin or ""
    for bas in re.finditer(r"\badres", metin, re.I):
        if re.search(r"(?:posta|mail|web|ip)\s*$", metin[max(0, bas.start() - 12):bas.start()], re.I):
            continue                      # "e-posta adresi", "web adresi" adres değil
        m = _ADRES.match(metin, bas.start())
        a = m.group(1).strip(" ,;:-") if m else ""
        if a and not re.search(r"@|https?:|www\.", a) and _ADRES_IZ.search(a):
            return a[:220]
    return ""


def _sayfa_bilgi(f: dict, url: str) -> dict:
    """Rehber, ilan ya da haber sayfasından firmaya ait iletişim bilgisi ve tanıtım. Kullanıcı seçtiği için bir kez okunur;
    robots.txt kapalıysa not düşülür, bot koruması geçilmez."""
    try:
        y = _ag.al(url, zaman=15, kullanici=True, gevsek_tls=True)
    except _ag.EngelKoruma as e:
        raise HTTPException(422, f"Sayfa okunamadı: {e}. Bot koruması geçilmez; bilgiyi sayfadan kendin kontrol et.") from None
    except Exception as e:
        if isinstance(getattr(e, "reason", e), _ag.YerelAdres):
            raise HTTPException(400, "Bu adres yerel ya da özel bir ağa yönleniyor; okunmadı.") from None
        raise HTTPException(422, f"Sayfa okunamadı ({_firma._hata_metni(e)}).") from None
    if not _genel_adres(urllib.parse.urlsplit(y.son).hostname or ""):
        raise HTTPException(400, "Bu adres okunamaz: herkese açık bir web sitesi değil.")
    h, son = y.metin, y.son
    s = _firma._sayfa(h, son)
    kel = _arama.ayirt_edici(f["ad"])
    if not _ad_gecer(kel, s["baslik"] + " " + s["metin"][:120_000]):
        raise HTTPException(422, "Sayfada bu firmanın adı geçmiyor; başka bir firmaya ait olabilir. Profil değiştirilmedi.")
    ana = _firma._ana_metin(h, son)
    yapisal = {}
    if _firma.extruct:
        try:
            yapisal = _firma.extruct.extract(h, base_url=son, syntaxes=["json-ld", "microdata"], uniform=True, errors="ignore")
        except Exception:
            yapisal = {}
    org = _firma._org(yapisal)
    if org and not _ad_gecer(kel, f"{org.get('ad') or ''} {org.get('resmi_ad') or ''}"):
        org = {}                          # sayfanın kendi kurumu (rehberin kendisi), firma değil
    sayfa_host = (urllib.parse.urlsplit(son).hostname or "").lower().removeprefix("www.")
    # Firmanın geçtiği bölge: ana metin firmadan söz ediyorsa o, değilse sayfa metninde adın geçtiği yerlerin çevresi
    bolge = ana if _ad_gecer(kel, ana[:5000]) else _ad_cevresi(s["metin"], kel)
    tel = [str(org["telefon"])] if org.get("telefon") else []
    tel += [t for t in _firma._telefonlar(bolge, []) if t not in tel]
    rehber = _kayitli_alan(sayfa_host)
    ep = [str(org["eposta"]).lower()] if org.get("eposta") else []
    ep += [e for e in _firma._epostalar(bolge, [], sayfa_host) if e not in ep]
    ep = [e for e in ep if not e.split("@")[-1].endswith(rehber)]     # rehberin kendi adresi değil
    adres = str(org.get("adres") or "") or _adres_bul(bolge)
    meta_acik = s["meta"].get("description") or s["meta"].get("og:description") or ""
    aciklama = next((t for t in (ana, meta_acik) if len(t) >= 60 and _ad_gecer(kel, t[:1500])), "")
    site = ""
    for l, t in s["linkler"]:
        lh = _arama._host(l)
        if (not l.startswith(("http://", "https://")) or not lh or _sosyal_tur(lh) or _arama._dizin_mi(lh)
                or _kayitli_alan(lh) == rehber or not _firma.site_uygun(l)):
            continue
        if kel and _arama._puan(kel, l, t) >= 3:
            site = _firma.site_kok(l)
            break
    return {"url": url, "host": sayfa_host, "baslik": (s["baslik"] or "")[:160], "aciklama": aciklama[:900],
            "telefonlar": tel[:3], "epostalar": ep[:3], "adres": adres[:220], "site": site,
            "robots": "kapalı" if y.robots_kapali else "", "alindi": time.time()}


@app.get("/api/panel/firma/baglanti", dependencies=[Depends(panel_auth)])
def firma_baglanti(anahtar: str = "", url: str = ""):
    """Elle girilen bağlantıyı denetler ve ne olduğunu söyler (LinkedIn, sosyal medya, firma sitesi, rehber sayfası). Ağa çıkmaz."""
    f = _firma_bul(anahtar)
    u = _baglanti_norm(url)
    host = _arama._host(u)
    return {"url": u, "host": host, "tur": _baglanti_turu(f, u, _arama.kayitli(f["anahtar"])),
            "ag": SOSYAL_AD.get(_sosyal_tur(host), "")}


@app.post("/api/panel/firma/doldur", dependencies=[Depends(panel_auth)])
def firma_doldur(anahtar: str = Form(""), url: str = Form(""), tur: str = Form("")):
    """Seçilen ya da elle girilen bağlantıyla firma profilini doldurur. tur: site (firmanın kendi sitesi: site olarak kaydedilir
    ve baştan okunur) ya da sayfa (rehber, ilan, haber sayfası); LinkedIn ve sosyal medya bağlantıdan anlaşılır."""
    f = _firma_bul(anahtar)
    u = _baglanti_norm(url)
    net = _arama.kayitli(f["anahtar"]) or {}
    elle = _baglanti_anahtar(u) not in _bilinen_baglantilar(f, net)
    oto = _baglanti_turu(f, u, net)
    tur = oto if oto in ("linkedin", "sosyal") or tur not in ("site", "sayfa") else tur
    host, simdi, eklenen = _arama._host(u), time.time(), []

    if tur == "linkedin":
        # Arama sonucundaki başlık ve özet saklanır; LinkedIn sayfası okunmaz
        b = next((x for x in [net.get("linkedin") or {}, *(net.get("sonuclar") or [])]
                  if x.get("url") and _baglanti_anahtar(x["url"]) == _baglanti_anahtar(u)), {})
        kayit = {"url": u, "baslik": (b.get("baslik") or "")[:160], "ozet": (b.get("ozet") or "")[:400], "alindi": simdi, "elle": elle}
        _secim_guncelle(f["anahtar"], lambda v: v.update(linkedin=kayit))
        eklenen.append("LinkedIn bağlantısı")
    elif tur == "sosyal":
        ad = _sosyal_tur(host)
        _secim_guncelle(f["anahtar"], lambda v: v.update(sosyal={**(v.get("sosyal") or {}), ad: {"url": u, "alindi": simdi, "elle": elle}}))
        eklenen.append(f"{SOSYAL_AD.get(ad, ad)} bağlantısı")
    else:
        if not _genel_adres(urllib.parse.urlsplit(u).hostname or ""):
            raise HTTPException(400, "Bu adres okunamaz: alan adı çözülemiyor ya da herkese açık bir web sitesi değil.")
        tok = _ag.GUVENLI.set(True) if elle else None

        def site_oku(site):
            if not _WEB_KILIT.acquire(timeout=120):
                raise HTTPException(429, "Başka bir firma sitesi okunuyor. Biraz sonra tekrar dene.")
            try:
                return _firma.web_cek(site, kullanici=True, ad=f["ad"])
            finally:
                _WEB_KILIT.release()

        try:
            if tur == "site":
                site = _firma.site_kok(u)
                w = site_oku(site)
                if w.get("durum") not in ("ok", "engel"):
                    raise HTTPException(422, f"Site okunamadı ({w.get('durum')}). {w.get('not') or ''} Profil değiştirilmedi.".strip())
                _secim_guncelle(f["anahtar"], lambda v: v.update(site={"url": site, "alindi": simdi, "elle": elle}))
                eklenen.append("web sitesi")
                if w.get("durum") == "engel":
                    eklenen.append("site bot erişimine kapalı, içerik okunamadı")
                else:
                    eklenen += [ad for ad, var in (("telefon", w.get("telefonlar")), ("e-posta", w.get("epostalar")),
                                                   ("sertifika", w.get("sertifikalar")), ("ürün ve hizmetler", w.get("urun_metni")),
                                                   ("hakkında", w.get("hakkinda") or w.get("aciklama"))) if var]
            else:
                k = _sayfa_bilgi(f, u)
                k["elle"] = elle
                bulunan = [ad for ad, var in (("telefon", k["telefonlar"]), ("e-posta", k["epostalar"]),
                                              ("adres", k["adres"] and not f["adres"]),
                                              ("tanıtım", k["aciklama"] and not f["aciklama"])) if var]
                yeni_site = k["site"] if k["site"] and (not f["web"] or f.get("web_durum") in SITE_KAPALI) else ""
                if not bulunan and not yeni_site and not k["aciklama"]:
                    raise HTTPException(422, "Sayfada bu firmaya ait telefon, e-posta, adres ya da tanıtım bulunamadı. Profil değiştirilmedi.")
                _secim_guncelle(f["anahtar"], lambda v: v.update(
                    kaynaklar=[k] + [x for x in v.get("kaynaklar") or [] if x.get("url") != u][:5]))
                eklenen += bulunan or ["kaynak bağlantısı"]
                if yeni_site:   # sayfada firmanın kendi sitesine bağlantı var, firmanın çalışan sitesi yok: site de okunur
                    w = site_oku(yeni_site)
                    if w.get("durum") in ("ok", "engel"):
                        _secim_guncelle(f["anahtar"], lambda v: v.update(site={"url": yeni_site, "alindi": simdi, "elle": elle,
                                                                               "kaynak": u}))
                        eklenen.append(f"sayfadaki firma sitesi ({_arama._host(yeni_site)})")
        finally:
            if tok is not None:
                _ag.GUVENLI.reset(tok)
    return {**panel_firma(anahtar=f["anahtar"]), "eklenen": eklenen}


@app.post("/api/panel/firma/doldur-geri", dependencies=[Depends(panel_auth)])
def firma_doldur_geri(anahtar: str = Form(""), url: str = Form("")):
    """Panelden eklenen bağlantıyı profilden çıkarır. Site seçimi kalkınca künyedeki ya da aramanın bulduğu site geri gelir."""
    f = _firma_bul(anahtar)
    if not url:
        raise HTTPException(400, "Bağlantı eksik.")

    def cikar(v):
        for alan in ("site", "linkedin"):
            if (v.get(alan) or {}).get("url") == url:
                v[alan] = None
        v["sosyal"] = {k: x for k, x in (v.get("sosyal") or {}).items() if (x or {}).get("url") != url}
        v["kaynaklar"] = [x for x in v.get("kaynaklar") or [] if x.get("url") != url]

    _secim_guncelle(f["anahtar"], cikar)
    return panel_firma(anahtar=f["anahtar"])


FIRMA_SYSTEM = ("Sen OSTİM yönetim paneli için firma özeti yazan bir analistsin. Yalnızca verilen bilgilere dayan; "
                "bilgi yoksa uydurma, 'bilgi yok' de. Türkçe, 4-6 cümle, düz metin yaz (madde işareti yok): firma ne yapıyor, "
                "hangi kümelerde ve sektörlerde, öne çıkan yetenek ve sertifikaları, tedarik zincirindeki yeri ve varsa risk "
                "işaretleri (konkordato/iflas ilanı, kapalı ya da bakımsız web sitesi). İnternet arama sonuçları başka bir "
                "firmaya ait olabilir: yalnız firma adıyla açıkça örtüşen bilgiyi kullan.")


@app.post("/api/panel/firma/ozet", dependencies=[Depends(panel_auth)])
def firma_ozet(anahtar: str = Form("")):
    d = panel_firma(anahtar=anahtar)
    web = d.get("web_profil") or {}
    satirlar = [f"Firma: {d['ad']}",
                f"Kümeler: {', '.join(d['kume_adlari'].values()) or 'yok'}",
                f"Küme faaliyet alanları: {', '.join(d['alanlar']) or 'yok'}",
                f"OSTİM rehberi sektörleri: {', '.join(d['sektorler']) or 'yok'}",
                f"Sertifikalar: {', '.join(d['sertifikalar']) or 'bilinmiyor'}",
                f"Web sitesinden çıkan yetenekler: {', '.join(d['yetenekler']) or 'yok'}",
                f"Web sitesi durumu: {d.get('web_durum') or 'okunmadı'}",
                f"Tanıtım: {(d.get('aciklama') or '')[:1200]}",
                f"Web sitesinden: {(web.get('hakkinda') or web.get('aciklama') or '')[:900]}",
                f"Ürün/hizmet sayfası: {(web.get('urun_metni') or '')[:500]}",
                f"Kalite/sertifika sayfası: {(web.get('kalite_metni') or '')[:400]}",
                f"Görsellerden okunan yazı (OCR): {(web.get('gorsel_metin') or '')[:400]}",
                f"Sitedeki PDF'ler: {(web.get('pdf_metin') or '')[:400]}",
                "Konkordato/iflas ilanları: " + ("; ".join(f"{r['tarih']} {r['tur'] or r['kategori']}" for r in d["risk"][:5]) or "yok")]
    sec = d.get("secim") or {}
    if (sec.get("linkedin") or {}).get("url"):
        L = sec["linkedin"]
        satirlar.append(f"LinkedIn (kullanıcı doğruladı): {L['url']} {L.get('baslik') or ''} {(L.get('ozet') or '')[:200]}"[:320])
    for s in (sec.get("kaynaklar") or [])[:3]:
        satirlar.append(f"Kullanıcının doğruladığı sayfa ({s.get('host')}): {s.get('baslik') or ''} — {(s.get('aciklama') or '')[:400]}"[:520])
    net = d.get("internet") or {}
    if net:
        kg = net.get("bilgi") or {}
        satirlar.append(f"İnternet araması: resmi site {net.get('resmi_site') or 'yok'}; LinkedIn {(net.get('linkedin') or {}).get('url') or 'yok'}; "
                        f"işletme bilgisi: {kg.get('aciklama') or kg.get('tur') or 'yok'}")
        satirlar += [f"Arama sonucu: {x.get('baslik', '')} — {x.get('ozet', '')}"[:260] for x in (net.get("sonuclar") or [])[:4]]
    metin = ask_any("\n".join(satirlar)[:5000], system=FIRMA_SYSTEM)
    if not metin:
        raise HTTPException(503, "Yapay zekâ şu an cevap vermiyor. Yapay zekâ ayarlarından BahadırAI adresini ya da BahadırLLM Finder'ı kontrol et.")
    with _ilan_db() as c:
        c.execute("create table if not exists firma_ozet(anahtar text primary key, metin text, ai text, alindi real)")
        c.execute("insert or replace into firma_ozet values (?,?,?,?)", (d["anahtar"], metin, _birincil(), time.time()))
    return {"metin": metin, "ai": _birincil(), "alindi": time.time()}


@app.get("/api/panel/ara", dependencies=[Depends(panel_auth)])
def panel_ara(q: str = ""):
    """Komut paletindeki genel arama: firma, ilan, faaliyet alanı/sektör, haber, küme."""
    qk = _kucuk(q.strip())
    bos = {"firmalar": [], "ilanlar": [], "alanlar": [], "haberler": [], "kumeler": []}
    if len(qk) < 2:
        return bos

    def puan(metin):
        m = _kucuk(metin)
        if m.startswith(qk):
            return 0
        if f" {qk}" in m:
            return 1
        return 2 if qk in m else None

    F = _index()
    firmalar = sorted(((p, f) for f in F.values() if (p := puan(f["ad"])) is not None),
                      key=lambda x: (x[0], -bool(x[1]["kumeler"]), -len(x[1]["risk"]), len(x[1]["ad"])))[:8]
    with _ilan_db() as c:
        var = _tablolar(c)
        ilanlar = sorted(((p, dict(r)) for r in c.execute("select url, baslik, tur, kategori, tarih, il from ilanlar")
                          if (p := puan(r["baslik"])) is not None), key=lambda x: (x[0], x[1]["tarih"] or ""))[:5]
        alan_say = {}
        for r in c.execute("select alan, count(*) n from firma_alan group by alan"):
            alan_say[r["alan"]] = ("alan", r["n"])
        if "sektorler" in var:
            for r in c.execute("select ad, firma_sayisi from sektorler"):
                alan_say.setdefault(r["ad"], ("sektör", r["firma_sayisi"]))
        alanlar = sorted(((p, a, t, n) for a, (t, n) in alan_say.items() if (p := puan(a)) is not None), key=lambda x: (x[0], -x[3]))[:6]
        haberler = sorted(((p, dict(r)) for r in c.execute("select url, kaynak, baslik, tarih from haberler")
                           if (p := puan(r["baslik"])) is not None), key=lambda x: (x[0], x[1]["tarih"] or ""))[:5] \
            if "haberler" in var else []
        kumeler = [dict(r) for r in c.execute("select kod, ad, firma_sayisi from kumeler") if puan(r["ad"]) is not None or qk in r["kod"]]
    return {"firmalar": [_kisa(f) for _, f in firmalar], "ilanlar": [r for _, r in ilanlar],
            "alanlar": [{"ad": a, "tur": t, "n": n} for _, a, t, n in alanlar], "haberler": [r for _, r in haberler],
            "kumeler": kumeler}


@app.get("/api/panel/ag", dependencies=[Depends(panel_auth)])
def panel_ag():
    """Gizli küme ağı: kümeler, kümeler arası köprü firmalar ve kümeleri bağlayan ortak yetenek temaları."""
    F = _index()
    with _kume_db() as c:
        kumeler = [dict(r) for r in c.execute("select kod, ad, firma_sayisi from kumeler")]
        tema = {}
        for r in c.execute("select kume, alan, count(*) n from firma_alan group by kume, alan"):
            al = _kucuk(r["alan"])
            for ad, desenler in _firma._YETENEK_RE.items():
                if any(d.search(al) for d in desenler):
                    tema.setdefault(ad, {}).setdefault(r["kume"], 0)
                    tema[ad][r["kume"]] += r["n"]
    dug = [{"id": "k:" + k["kod"], "tur": "kume", "ad": KUME_KISA.get(k["kod"], k["kod"]), "uzun": k["ad"], "n": k["firma_sayisi"]}
           for k in kumeler]
    bag = []
    for f in F.values():
        if len(f["kumeler"]) >= 2 or (f["risk"] and f["kumeler"]):
            dug.append({"id": "f:" + f["anahtar"], "tur": "firma", "ad": f["ad"], "anahtar": f["anahtar"],
                        "logo": f["logo"], "n": len(f["kumeler"]), "risk": bool(f["risk"])})
            bag += [{"a": "f:" + f["anahtar"], "b": "k:" + k, "w": 1} for k in f["kumeler"]]
    for ad, km in tema.items():
        if len(km) >= 2:
            dug.append({"id": "t:" + ad, "tur": "tema", "ad": ad, "n": sum(km.values())})
            bag += [{"a": "t:" + ad, "b": "k:" + k, "w": n} for k, n in km.items()]
    return {"dugumler": dug, "baglar": bag}


@app.get("/api/panel/haberler", dependencies=[Depends(panel_auth)])
def panel_haberler(q: str = "", kaynak: str = "", limit: int = 120):
    F = _index()
    with _ilan_db() as c:
        if "haberler" not in _tablolar(c):
            return {"haberler": [], "kaynaklar": {}}
        sql, args = "select url, kaynak, baslik, tarih, gorsel from haberler where 1=1", []
        if kaynak:
            sql += " and kaynak=?"; args.append(kaynak)
        sql += " order by tarih desc, alindi desc limit ?"; args.append(max(1, min(limit, 500)))
        rows = [dict(r) for r in c.execute(sql, args)]
        kaynaklar = {r[0]: r[1] for r in c.execute("select kaynak, count(*) from haberler group by kaynak")}
    if q.strip():
        qk = _kucuk(q.strip())
        rows = [r for r in rows if qk in _kucuk(r["baslik"])]
    for r in rows:
        r["firmalar"] = [{"anahtar": a, "ad": F[a]["ad"]} for a in _bahsi_gecen(r["baslik"], F)]
    return {"haberler": rows, "kaynaklar": kaynaklar}


# ---------------- işler (zamanlayıcı) ----------------
@app.get("/api/panel/isler", dependencies=[Depends(panel_auth)])
def panel_isler():
    return {"zamanlayici": _isler.zamanlayici_acik(), "isler": _isler.durum()}


@app.post("/api/panel/is/{kod}/calistir", dependencies=[Depends(admin_auth)])
def is_calistir(kod: str):
    try:
        _isler.simdi_calistir(kod)
    except KeyError:
        raise HTTPException(404, "Böyle bir iş yok.")
    if not _isler.zamanlayici_acik():
        raise HTTPException(409, "Zamanlayıcı bu süreçte kapalı (OSTIM_ISLER=0).")
    return {"ok": True}


@app.post("/api/panel/is/{kod}/durdur", dependencies=[Depends(admin_auth)])
def is_durdur(kod: str):
    return {"ok": _isler.durdur(kod)}


@app.post("/api/panel/is/{kod}/ayar", dependencies=[Depends(admin_auth)])
def is_ayar(kod: str, aktif: int = Form(-1), aralik_dk: int = Form(0)):
    if aralik_dk and not 15 <= aralik_dk <= 60 * 24 * 31:
        raise HTTPException(400, "Aralık 15 dakika ile 31 gün arasında olmalı.")
    try:
        _isler.ayarla(kod, None if aktif < 0 else bool(aktif), aralik_dk or None)
    except KeyError:
        raise HTTPException(404, "Böyle bir iş yok.")
    return {"ok": True}


@app.get("/api/panel/is/{kod}/kayitlar", dependencies=[Depends(panel_auth)])
def is_kayitlar(kod: str):
    return _isler.kayitlar(kod)


# ---------------- Firma eşleştirme (sohbet, WhatsApp) ----------------
_DUR_SOZ = set("""hangi hangileri hangisi firmalar firma firması firmaları firmayı şirket şirketler şirketi şirketleri var mı mi mu mü
ne neler nedir olan olanlar yapan yapanlar yapıyor üreten üretenler üretiyor ostim ostimde ostim'de osb alanında alanındaki
sektöründe sektör sektörde konusunda ile ve veya için bana bize listele getir göster bul söyle kim kimler hakkında bilgi ver
iş işi işler yapar yapabilir lazım arıyorum istiyorum en iyi tane kaç ankara bir bu şu""".split())
_ESANLAM = {"cnc": ["talaşlı", "cnc", "torna", "freze"], "talaşlı": ["talaşlı", "cnc"], "torna": ["torna", "talaşlı"],
            "savunma": ["savunma", "havacılık"], "havacılık": ["havacılık", "savunma"], "medikal": ["medikal", "tıbbi"],
            "tıbbi": ["tıbbi", "medikal"], "enerji": ["enerji", "güneş", "rüzgar"], "kauçuk": ["kauçuk", "conta", "elastomer"],
            "elektronik": ["elektronik", "kart"], "yazılım": ["yazılım", "bilişim"], "raylı": ["raylı", "demiryolu"],
            "kaynak": ["kaynak"], "boya": ["boya", "kaplama"], "plastik": ["plastik", "enjeksiyon"]}


def _kokler(q: str) -> list[list[str]]:
    out = []
    for w in re.findall(r"[0-9a-zçğıöşüâîû]+", _kucuk(q)):
        if len(w) < 3 or w in _DUR_SOZ:
            continue
        es = _ESANLAM.get(w) or _ESANLAM.get(w[:5]) or [w]
        out.append([x[:6] if len(x) > 7 else (x[:-2] if len(x) > 5 and x.endswith(("ler", "lar", "ları", "leri")) else x)
                    for x in es])
    return out


_SIK = {"F": None, "df": {}}


def _sik_kelime(w: str) -> bool:
    """True if the word appears in many firms' activity texts (an ordinary word, not a distinctive name)."""
    F = _index()
    if _SIK["F"] is not F:
        df: dict = {}
        for f in F.values():
            for x in set(re.sub(r"[^\w\s]", " ", _kucuk(" ".join([*f["alanlar"], *f["sektorler"], *f["yetenekler"],
                                                                   f["aciklama"][:600]]))).split()):
                df[x] = df.get(x, 0) + 1
        _SIK.update(F=F, df=df)
    return _SIK["df"].get(w, 0) >= 15


def _firma_eslestir(q: str, n: int = 8, anlam: bool = False) -> tuple[list[dict], str]:
    """(firmalar, tür). tür 'ad': soruda firma adı geçiyor; 'konu': iş/sektör eşleşmesi; '' hiçbiri.
    anlam: kelime eşleşmesi n'den az firma bulduysa anlam aramasıyla (embedding) en çok 4 firma tamamlanır;
    yalnız iş/üretim niyeti olan sorularda (sohbet bağlamı için)."""
    F = _index()
    b = " " + re.sub(r"[^\w\s]", " ", _kucuk(q)) + " "
    adda = [F[a] for a in F if len(a) >= 5 and f" {a} " in b]
    if not adda:   # tek kelimelik ayırt edici ad: "aselsan", "sıhhat"
        kel = [w for w in b.split() if len(w) >= 5 and w not in _DUR_SOZ]
        ilk = {}
        for a, f in F.items():
            ilk.setdefault(a.split(" ")[0], []).append(f)
        for w in kel:
            if w in ilk and len(ilk[w]) <= 4:
                # common word as a firm's first word ("Destek Makina"): only a name match if the rest of the
                # question fits that firm's name too, so "EVO Destek Sistemi" doesn't pull in "Destek ..." firms
                if _sik_kelime(w) and not all(any(p.startswith(x) for f in ilk[w] for p in _kucuk(f["ad"]).split())
                                              for x in kel if x != w):
                    continue
                adda += ilk[w]
    if not adda:   # unvandaki kelimelerin başı: "arca yazılım", "ilker çelik", "aspil"
        kel = [w for w in b.split() if len(w) >= 3 and w not in _DUR_SOZ and w not in
               {"firma", "firması", "firmasi", "firmalar", "şirket", "şirketi", "yapan", "olan", "özeti", "raporu", "ostimai"}]
        if kel:
            uy = [f for a, f in F.items() if all(any(p.startswith(w) for p in a.split()) for w in kel)]
            if 0 < len(uy) <= 12 and (len(kel) >= 2 or len(uy) <= 4):
                adda = uy
    if adda:
        return sorted(adda, key=lambda f: (not f["kumeler"], _tr_sira(f["ad"])))[:n], "ad"
    kok = _kokler(q)
    if not kok:
        return [], ""
    puan = []
    for f in F.values():
        alan = _kucuk(" ".join(f["alanlar"] + f["sektorler"] + f["yetenekler"]))
        ad, ac = _kucuk(f["ad"]), _kucuk(f["aciklama"][:600])
        p = 0
        for es in kok:
            if any(x in alan for x in es):
                p += 3
            elif any(x in ad for x in es):
                p += 2
            elif any(x in ac for x in es):
                p += 1
        if p >= 2 * len(kok) or (len(kok) == 1 and p >= 1):
            puan.append((p, f))
    puan.sort(key=lambda x: (-x[0], not x[1]["kumeler"], bool(x[1]["risk"]), _tr_sira(x[1]["ad"])))
    sonuc = [f for _, f in puan[:n]]
    if anlam and len(sonuc) < n and _arsiv.NIYET.search(_arsiv.V.katla(q)):
        ek = 0
        for a, _s in _vektor.firma_ara(q, 12):
            f = F.get(a)
            # güvenlik: anlamca yakın firmanın ad/faaliyet metninde sorudaki köklerden en az biri geçmeli
            metin = _kucuk(" ".join([f["ad"], *f["alanlar"], *f["sektorler"], *f["yetenekler"], f["aciklama"][:600]])) if f else ""
            if f and f not in sonuc and any(any(x in metin for x in es) for es in kok):
                sonuc.append(f)
                ek += 1
            if ek >= 4 or len(sonuc) >= n:
                break
    return sonuc, "konu" if sonuc else ""


# Sorudaki konu bir kümenin konusuysa (firma adı sanılmasın: "raylı" -> Raylı Sistemler Derneği)
KUME_SORU = {
    "arus": r"\b(?:arus\w*|raylı(?: ulaşım)?(?: sistem\w*)?)",
    "ossa": r"\b(?:ossa\w*|savunma\w*(?: sanayi\w*)?(?: ve havacılık\w*)?|havacılık\w*)",
    "htk": r"\b(?:htk\w*|haberleşme\w*(?: teknoloji\w*)?)",
    "isim": r"\b(?:işim kümesi\w*|iş ve inşaat makine\w*|iş makine\w*|inşaat makine\w*)",
    "medikal": r"\b(?:omsk\w*|medikal\w*(?: sanayi\w*)?)",
    "enerji": r"\b(?:enerjik\w*|yenilenebilir enerji\w*)",
    "kaucuk": r"\bkauçuk\w*(?: teknoloji\w*)?",
}


def _kume_satiri(kod: str, uye: int, secilen: int) -> str:
    """Kümenin kendisi hakkında tek satır: üye sayısı, kuruluş, başkan, koordinatör, site."""
    with _kume_db() as c:
        k = c.execute("select ad, site from kumeler where kod=?", (kod,)).fetchone()
        r = c.execute("select veri from kume_bilgi where kod=?", (kod,)).fetchone() if "kume_bilgi" in _tablolar(c) else None
    v = json.loads(r["veri"]) if r else {}
    kisi = [f"{x['kurul'] if x['gorev'] == 'Başkan' else ''} {x['gorev']}: {x['ad']}".strip() + (f" ({x['firma']})" if x.get("firma") else "")
            for x in v.get("yonetim") or [] if (x["kurul"], x["gorev"]) == ("Yönetim Kurulu", "Başkan") or "koordinatör" in _kucuk(x["gorev"])]
    return (f"KÜME {k['ad'] if k else kod} ({kod.upper()}): toplam {uye} üye firma"
            + (f", kuruluş {v['yil']}" if v.get("yil") else "") + (f"; {'; '.join(kisi[:3])}" if kisi else "")
            + (f"; site: {k['site']}" if k else "") + f". {KUME_BILGI.get(kod, '')} "
            + (f"Soruyla eşleşen üye sayısı {secilen}. " if secilen else "")
            + "Aşağıdakiler yalnız örnek üyelerdir; cevapta toplam sayıyı da söyle:")


def _firma_baglam(q: str, zorla: bool = False) -> str:
    """Halka açık sohbet için firma kayıtları (risk bilgisi verilmez).
    zorla: caller explicitly asked for a search (panel assistant tool), so search the archive even without intent words."""
    if kadro := _uni_kadro.baglam(q):      # üniversitede görev sorusu: resmî kadro kaydı yeter
        return kadro
    firmalar, tur = _firma_eslestir(q, 8, anlam=True)
    satir, b = [], " " + re.sub(r"[^\w\s]", " ", _kucuk(q)) + " "
    kod = next((k for k, d in KUME_SORU.items() if re.search(d, b)), None)
    if kod and not any(f" {f['anahtar']} " in b for f in firmalar):     # tam adıyla sorulan firma önce gelir
        uye = [f for f in _index().values() if kod in f["kumeler"]]
        kalan = _kokler(re.sub(KUME_SORU[kod], " ", b))
        if kalan:                       # "savunmada kablaj yapanlar": küme içinde konuya bakılır
            def uyar(f):
                m = _kucuk(" ".join([f["ad"], *f["alanlar"], *f["sektorler"], *f["yetenekler"], f["aciklama"][:600]]))
                return sum(any(x in m for x in es) for es in kalan)
            puan = sorted(((uyar(f), f) for f in uye), key=lambda x: -x[0])
            secim = [f for p, f in puan if p == len(kalan)]
        else:
            secim = []
        satir.append(_kume_satiri(kod, len(uye), len(secim)))
        firmalar = sorted(secim or uye, key=lambda f: (not f["telefon"], not f["web"], -len(f["sertifikalar"]), _tr_sira(f["ad"])))[:8]
    for f in firmalar:
        is_ = ", ".join((f["alanlar"] or f["sektorler"] or f["yetenekler"])[:4])
        satir.append(f"- {f['ad']}: {is_ or 'faaliyet bilgisi yok'}"
                     + (f"; kümeler: {', '.join(KUME_KISA.get(k, k) for k in f['kumeler'])}" if f["kumeler"] else "")
                     + (f"; web: {f['web']}" if f["web"] else "") + (f"; tel: {f['telefon']}" if f["telefon"] else "")
                     + (f"; sertifikalar: {', '.join(sorted(f['sertifikalar'])[:10])}" if tur == "ad" and f["sertifikalar"] else ""))
    ist = _vakif.istirak_sohbet(q)
    if ist:     # subsidiary with no firm record: drop look-alike firms, search its own site in the archive
        firmalar = [f for f in firmalar if re.search(ist["firma"], _vakif._katla(f["ad"]))]
        satir = [x for x in satir if not x.startswith("- ")] + [f"- {ist['ad']}: OSTİM iştiraki; web: {ist['web']}; tel: {ist['tel']}"]
    try:
        # "var mı"/"olan" also appear in questions about one named firm ("ARCA'nın EVO projesi var mı"), so they don't count here
        konulu = re.search(r"\b(?:yapan\w*|üreten\w*|satan\w*|firmalar\w*|arıyorum|lazım|kimde|kimler)\b|hangi firma", b)
        tek = firmalar[0] if tur == "ad" and len(firmalar) == 1 and not kod and not konulu else None
        if ist and not konulu:
            tek = ist
        ek = _arsiv.baglam(q, _index(), _kume.anahtar, tek, tur == "konu" or (zorla and not tek), anlam=_vektor.sayfa_ara)
    except Exception as e:
        print("site arşivi:", type(e).__name__, e)
        ek = ""
    return "\n\n".join(x for x in ("\n".join(satir), ek) if x)


# ---------------- Sertifika anlamları (PDF ve panel) ----------------
SERTIFIKA_BILGI = [
    (r"9001", "9001", "Kalite yönetimi", False), (r"14001", "14001", "Çevre yönetimi", False),
    (r"45001|18001", "45001", "İş sağlığı ve güvenliği", False), (r"27001", "27001", "Bilgi güvenliği", False),
    (r"9100", "AS9100", "Havacılık ve savunma kalite yönetimi", True), (r"13485", "13485", "Tıbbi cihaz kalite yönetimi", False),
    (r"16949", "IATF", "Otomotiv kalite yönetimi", False), (r"17025", "17025", "Akredite test ve kalibrasyon laboratuvarı", False),
    (r"50001", "50001", "Enerji yönetimi", False), (r"20000", "20000", "BT hizmet yönetimi", False),
    (r"22000|haccp", "22000", "Gıda güvenliği", False), (r"\bce\b", "CE", "AB uygunluk işareti", False),
    (r"\btse\b|\bts\s?\d", "TSE", "Türk Standartları belgesi", False), (r"nadcap", "NADCAP", "Havacılık özel süreç onayı", True),
    (r"tesis güvenlik|tesis guvenlik", "TGB", "MSB tesis güvenlik belgesi (gizlilik dereceli iş)", True),
    (r"eydep", "EYDEP", "SSB yerli tedarikçi değerlendirmesi", True), (r"aqap", "AQAP", "NATO kalite güvence standardı", True),
    (r"3834", "3834", "Kaynaklı imalat kalite gereksinimi", False), (r"15085", "15085", "Raylı araç kaynak sertifikası", False),
    (r"1090", "1090", "Çelik yapı imalatı uygunluğu", False), (r"atex", "ATEX", "Patlayıcı ortam ekipmanı", False),
    (r"mil-?std", "MIL", "Askerî standart uygunluğu", True), (r"ncage|nato stok", "NCAGE", "NATO tedarikçi kodu", True),
    (r"cmmi", "CMMI", "Yazılım süreç olgunluğu", False), (r"22163|iris", "IRIS", "Raylı sistemler kalite yönetimi", False),
]


def _sertifika_anlam(ad: str) -> dict:
    k = _kucuk(ad)
    for desen, kisa, anlam, kritik in SERTIFIKA_BILGI:
        if re.search(desen, k):
            return {"ad": ad, "kisa": kisa, "anlam": anlam, "kritik": kritik}
    return {"ad": ad, "kisa": re.sub(r"[^A-Z0-9]", "", ad.upper())[:4] or "✓", "anlam": "", "kritik": False}


# ---------------- Görsel vekili: firma sitesindeki fotoğraflar ----------------
GORSEL_DIR = VERI / "gorsel"


def _genel_adres(host: str) -> bool:
    try:
        return all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(host, None))
    except Exception:
        return False


def _gorsel_al(url: str, boyut: int = 1400) -> Path:
    """Görseli bir kez indirir, küçültüp WebP olarak saklar. Yalnız herkese açık (global) adresler."""
    yol = GORSEL_DIR / (hashlib.sha1(f"{url}|{boyut}".encode()).hexdigest() + ".webp")
    if yol.exists():
        return yol
    host = urllib.parse.urlsplit(url).hostname or ""
    if not url.startswith(("http://", "https://")) or not _genel_adres(host):
        raise HTTPException(400, "Görsel adresi kabul edilmedi.")
    try:
        y = _ag.al(url, zaman=12, max_bayt=6_000_000, kullanici=True, ikili=True, turler=r"image/")
    except Exception as e:
        raise HTTPException(502, f"Görsel alınamadı ({type(e).__name__}).") from None
    if not _genel_adres(urllib.parse.urlsplit(y.son).hostname or ""):
        raise HTTPException(400, "Görsel adresi kabul edilmedi.")
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(y.ham))
        im.thumbnail((boyut, boyut))
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        GORSEL_DIR.mkdir(parents=True, exist_ok=True)
        im.save(yol, "WEBP", quality=82)
    except Exception:
        raise HTTPException(415, "Görsel çözülemedi.") from None
    return yol


def _firma_gorsel_url(f: dict, i: int) -> str:
    if i < 0:
        return f["logo"] or ""
    site = _firma.site_kok(f["web"]) if f["web"] else ""
    if not site:
        return ""
    with _ilan_db() as c:
        r = c.execute("select veri from web_profil where site=?", (site,)).fetchone()
    try:
        res = json.loads(r["veri"]).get("resimler") or [] if r else []
    except Exception:
        res = []
    return res[i]["url"] if 0 <= i < len(res) else ""


@app.get("/api/panel/gorsel", dependencies=[Depends(panel_auth)])
def panel_gorsel(a: str, i: int = 0, k: int = 0):
    """Firmanın web sitesinden çıkan i. görsel (i=-1 logo). k=1 küçük önizleme. Yalnız o firmanın kayıtlı görselleri."""
    f = _firma_bul(a)
    url = _firma_gorsel_url(f, i)
    if not url:
        raise HTTPException(404, "Görsel yok.")
    yol = _gorsel_al(url, 480 if k else 1400)
    return FileResponse(yol, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})


# ---------------- Konum (OpenStreetMap) ----------------
def _harita_adresleri(adres: str, k: dict) -> dict:
    aranan = adres if _konum.il_bul(adres) else f"{adres}, Ankara"
    if k.get("lat"):
        maps = f"https://www.google.com/maps/search/?api=1&query={k['lat']:.6f},{k['lon']:.6f}"
        osm = f"https://www.openstreetmap.org/?mlat={k['lat']:.6f}&mlon={k['lon']:.6f}#map=17/{k['lat']:.5f}/{k['lon']:.5f}"
    else:
        maps = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(aranan)
        osm = "https://www.openstreetmap.org/search?query=" + urllib.parse.quote(aranan)
    return {"maps": maps, "osm": osm}


@app.get("/api/panel/konum", dependencies=[Depends(panel_auth)])
def panel_konum(anahtar: str):
    d = panel_firma(anahtar=anahtar)
    adres = d.get("adres") or ""
    if not adres:
        return {"hata": "Firmanın adresi bilinmiyor."}
    k = _konum.bul(d["anahtar"], adres)
    return {**k, "adres": adres, **_harita_adresleri(adres, k)}


# ---------------- Haber ayrıntısı ----------------
@app.get("/api/panel/haber", dependencies=[Depends(panel_auth)])
def panel_haber(url: str):
    """Kayıtlı bir haberin metni (trafilatura). Yalnız haber tablosundaki adresler; 30 gün önbellek."""
    with _ilan_db() as c:
        h = c.execute("select url, kaynak, baslik, tarih, gorsel from haberler where url=?", (url,)).fetchone()
        if not h:
            raise HTTPException(404, "Haber bulunamadı.")
        c.execute("create table if not exists haber_detay(url text primary key, veri text, alindi real)")
        r = c.execute("select veri from haber_detay where url=?", (url,)).fetchone()
    h = dict(h)
    if r:
        veri = json.loads(r["veri"])
    else:
        veri = {"metin": "", "hata": ""}
        try:
            y = _ag.al(url, zaman=15, kullanici=True)
            import trafilatura
            veri["metin"] = (trafilatura.extract(y.metin, url=y.son, include_comments=False, include_tables=False,
                                                 favor_recall=True) or "")[:12000]
            og = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', y.metin)
            veri["gorsel"] = urllib.parse.urljoin(y.son, og.group(1)) if og else ""
        except Exception as e:
            veri["hata"] = f"Haber metni alınamadı ({type(e).__name__}). Kaynağında okuyabilirsin."
        if veri["metin"]:
            with _ilan_db() as c:
                c.execute("insert or replace into haber_detay values (?,?,?)", (url, json.dumps(veri, ensure_ascii=False), time.time()))
    F = _index()
    b = " " + re.sub(r"[^\w\s]", " ", _kucuk(h["baslik"] + " " + veri.get("metin", ""))) + " "
    firmalar = [_kisa(F[a]) for a in F if len(a) >= 6 and " " in a and f" {a} " in b][:10]
    return {**h, "metin": veri.get("metin", ""), "gorsel": h.get("gorsel") or veri.get("gorsel", ""), "hata": veri.get("hata", ""),
            "firmalar": firmalar, "kaynak_ad": KUME_KISA.get(h["kaynak"], "OSTİM" if h["kaynak"] == "ostim" else h["kaynak"])}


# ---------------- İlandaki firma: bizde yoksa internette / LinkedIn'de ----------------
@app.post("/api/panel/ilan/ara", dependencies=[Depends(panel_auth)])
def ilan_ara(url: str = Form("")):
    with _ilan_db() as c:
        r = c.execute("select baslik, il from ilanlar where url=?", (url,)).fetchone()
    if not r:
        raise HTTPException(404, "İlan bulunamadı.")
    ad = r["baslik"]
    il = (r["il"] or "Ankara").strip().title().replace("I", "I")
    try:
        sonuc = _arama.firma_ara("ilan:" + (_kume.anahtar(ad) or hashlib.sha1(ad.encode()).hexdigest()[:12]), ad, il=il)
    except _arama.AramaYok as e:
        raise HTTPException(400, str(e)) from None
    return {"ad": ad, "il": il, **{k: sonuc.get(k) for k in ("resmi_site", "linkedin", "bilgi", "sonuclar", "motor", "sorgu", "alindi")}}


# ---------------- Okuma araçları ve arama anahtarları ----------------
@app.get("/api/panel/araclar", dependencies=[Depends(panel_auth)])
def panel_araclar():
    return {"okuma": {**_tarayici.hazir(), **_ocr.hazir()}, "arama": _arama.durum(),
            "whatsapp": _wa.available(), "pdf": bool(_tarayici.chromium())}


@app.post("/api/panel/arama-ayar", dependencies=[Depends(admin_auth)])
def arama_ayar(brave: str = Form(""), serper: str = Form(""), sil: str = Form("")):
    """Brave / Serper anahtarını kaydeder (data/*_key, izin 600). Anahtar hiçbir yanıtta geri dönmez."""
    for motor, deger in (("brave", brave.strip()), ("serper", serper.strip())):
        if deger:
            if not re.fullmatch(r"[A-Za-z0-9_\-]{16,128}", deger):
                raise HTTPException(400, f"{_arama.MOTOR_AD[motor]} anahtarı geçersiz görünüyor.")
            yol = _arama.ANAHTAR_DOSYA[motor]
            yol.write_text(deger)
            os.chmod(yol, 0o600)
            _arama._bekle_kadar.pop(motor, None)
    if sil in _arama.ANAHTAR_DOSYA:
        _arama.ANAHTAR_DOSYA[sil].unlink(missing_ok=True)
    return _arama.durum()


# ---------------- Firma raporu (PDF) ----------------
RAPOR_DIR = VERI / "rapor"


def _rapor_veri(anahtar: str) -> dict:
    d = panel_firma(anahtar=anahtar)
    try:
        e = panel_etki(anahtar=d["anahtar"])
    except Exception:
        e = {}
    adres = d.get("adres") or ""
    k = _konum.bul(d["anahtar"], adres) if adres else {"hata": "adres yok"}
    harita = _harita_adresleri(adres, k) if adres else {}
    ozet = (d.get("ozet") or {}).get("metin") or ""
    if not ozet:
        try:
            ozet = firma_ozet(anahtar=d["anahtar"])["metin"]
        except Exception:
            ozet = (d.get("aciklama") or (d.get("web_profil") or {}).get("hakkinda") or "")[:900]

    def gom(url):
        try:
            return _pdf.veri_uri(_gorsel_al(url, 900).read_bytes(), "image/webp")
        except Exception:
            return ""
    resimler = [x for x in (gom(r["url"]) for r in ((d.get("web_profil") or {}).get("resimler") or [])[:4]) if x][:3]
    logo = gom(d["logo"]) if d.get("logo") else ""

    def kisa(liste, alan="neden"):
        return [{"ad": x["ad"], "not": ", ".join(x.get("alanlar") or []) if alan == "alanlar"
                 else f"{x.get('adim', '')}" + (f" → {', '.join(x.get('hedef_adim') or [])}" if x.get("hedef_adim") else "")}
                for x in liste[:5]]
    etki = {}
    if e.get("eslesme"):
        kanit = [c for g in (e.get("once_neden") or [])[:2] + (e.get("sonra_neden") or [])[:2] for c in g.get("aciklama", [])[:1]]
        etki = {"once_sayi": e.get("once_sayi", 0), "sonra_sayi": e.get("sonra_sayi", 0), "yerine_sayi": e.get("yerine_sayi", 0),
                "once": kisa(e.get("once") or []), "sonra": kisa(e.get("sonra") or []),
                "yerine": kisa(e.get("yerine") or [], "alanlar"), "kanit": kanit, "kirilgan": e.get("kirilgan") or []}
    kaynaklar = ["küme siteleri" if d["kumeler"] else "", "OSTİM rehberi" if any(x["tur"] == "rehber" for x in d["kaynaklar"]) else "",
                 "firma web sitesi" if d.get("web_durum") == "ok" else "", "konkordato.web.tr" if d["risk"] else "",
                 "OpenStreetMap" if k.get("lat") else ""]
    return {"ad": d["ad"], "logo": logo, "adres": adres, "telefon": d.get("telefon"), "eposta": d.get("eposta"),
            "web": d.get("web"), "kumeler": list(d["kume_adlari"].values()), "alanlar": d["alanlar"], "sektorler": d["sektorler"],
            "yetenekler": d["yetenekler"], "sertifikalar": [_sertifika_anlam(x) for x in d["sertifikalar"][:8]], "ozet": ozet,
            "resimler": resimler, "etki": etki, "risk": d["risk"], "maps": harita.get("maps", ""), "osm": harita.get("osm", ""),
            "konum": k if k.get("lat") else None,
            "konum_not": "Konum yaklaşık (bölge merkezi)." if k.get("kesinlik") == "yaklaşık" else "",
            "kaynaklar": [x for x in kaynaklar if x], "anahtar": d["anahtar"]}


def _rapor_pdf(anahtar: str) -> tuple[Path, dict]:
    """PDF'i üretir; aynı firma için 10 dakika içinde yeniden üretmez."""
    RAPOR_DIR.mkdir(parents=True, exist_ok=True)
    f = _firma_bul(anahtar)
    yol = RAPOR_DIR / (hashlib.sha1(f["anahtar"].encode()).hexdigest()[:16] + ".pdf")
    bilgi = RAPOR_DIR / (yol.stem + ".json")
    if yol.exists() and bilgi.exists() and time.time() - yol.stat().st_mtime < 600:
        return yol, json.loads(bilgi.read_text())
    v = _rapor_veri(f["anahtar"])
    yol.write_bytes(_pdf.firma_pdf(v))
    ozet = {k: v[k] for k in ("ad", "adres", "telefon", "eposta", "web", "maps", "osm", "konum", "anahtar")}
    ozet["etki"] = {k: v["etki"].get(k) for k in ("once_sayi", "sonra_sayi", "yerine_sayi")} if v["etki"] else {}
    ozet["risk"] = len(v["risk"])
    ozet["ozet"] = v["ozet"]
    bilgi.write_text(json.dumps(ozet, ensure_ascii=False))
    return yol, ozet


def _dosya_adi(ad: str) -> str:
    t = ad.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:60] + "-OSTIM-rapor.pdf"


@app.get("/api/panel/firma/pdf", dependencies=[Depends(panel_auth)])
def firma_pdf(anahtar: str):
    try:
        yol, o = _rapor_pdf(anahtar)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(503, f"Rapor üretilemedi: {e}"[:300]) from None
    return FileResponse(yol, media_type="application/pdf", filename=_dosya_adi(o["ad"]))


# ---------------- WhatsApp: @OSTIMAI botu ----------------
WA_TETIK = re.compile(r"^\s*@\s*ost[iİı]m\s*a[iİı]\b[\s:,.-]*", re.I)
WA_YARDIM = ("Her mesaja @OSTIMAI ile başlayın.\n\nÖrnekler:\n"
             "• @OSTIMAI bülten → bugünün iflas/konkordato ilanları ve haberler\n"
             "• @OSTIMAI CNC yapan firmalar\n"
             "• @OSTIMAI Aselsan özeti → PDF rapor, konum ve harita bağlantısı\n"
             "• @OSTIMAI 2 → son listedeki 2. firmanın raporu\n"
             "• @OSTIMAI riskli firmalar\n"
             "• @OSTIMAI ai <soru> → doğrudan yapay zekâya sorar (firma araması yapmaz)\n"
             "• @OSTIMAI <aklınıza gelen soru>")
WA_DURUM: dict = {"secenek": [], "zaman": 0.0}
_WA_SIRA = asyncio.Lock()


def _hitap() -> str:
    return (_wa.ayar().get("hitap") or "").strip()


def _bulten() -> str:
    simdi = time.time()
    with _ilan_db() as c:
        var = _tablolar(c)
        yeni = [dict(r) for r in c.execute("select * from ilanlar where alindi>? order by tarih desc, alindi desc limit 300",
                                           (simdi - 36 * 3600,))] if "ilanlar" in var else []
        son = c.execute("select baslik, tarih from ilanlar order by tarih desc limit 1").fetchone() if "ilanlar" in var else None
        haber = [dict(r) for r in c.execute("select kaynak, baslik, tarih from haberler where alindi>? order by tarih desc limit 4",
                                            (simdi - 36 * 3600,))] if "haberler" in var else []
    F = _index()
    gun = time.strftime("%d.%m.%Y")
    satir = [f"Bugünün bülteni ({gun})"]
    ostim = [(r, F[_kume.anahtar(r["baslik"])]) for r in yeni if _kume.anahtar(r["baslik"]) in F]
    if ostim:
        satir.append(f"\nOSTİM'e dokunan {len(ostim)} yeni ilan:")
        for r, f in ostim[:6]:
            satir.append(f"• {f['ad']} — {r.get('tur') or r.get('kategori') or 'ilan'}, {r.get('il') or ''}"
                         + (f" ({r['mahkeme']})" if r.get("mahkeme") else ""))
    if yeni:
        ank = sum(1 for r in yeni if _kucuk(r.get("il") or "") == "ankara")
        iflas = sum(1 for r in yeni if "iflas" in _kucuk((r.get("tur") or "") + (r.get("kategori") or "")))
        satir.append(f"\nSon 36 saatte {len(yeni)} yeni konkordato/iflas ilanı (Ankara {ank}, iflas {iflas}).")
        if not ostim:
            satir.append("Bunların hiçbiri OSTİM firması değil.")
    else:
        satir.append("\nSon 36 saatte yeni konkordato/iflas ilanı yok."
                     + (f" En son ilan: {son['tarih']} — {son['baslik'][:70]}." if son else ""))
    if haber:
        satir.append("\nHaberler:")
        satir += [f"• {KUME_KISA.get(h['kaynak'], 'OSTİM')}: {h['baslik'][:110]}" for h in haber]
    return "\n".join(satir)


WA_SAYFA = 20


def _wa_liste(firmalar: list[dict], baslik: str, bas: int = 0) -> list[dict]:
    if bas == 0:
        WA_DURUM.update(secenek=[f["anahtar"] for f in firmalar], zaman=time.time(), baslik=baslik)
    WA_DURUM["bas"] = bas
    F = _index()
    parca = [F[a] for a in WA_DURUM["secenek"][bas:bas + WA_SAYFA] if a in F] if bas else firmalar[:WA_SAYFA]
    toplam = len(WA_DURUM["secenek"])
    satir = [baslik + (f" ({toplam} firma)" if toplam > WA_SAYFA and bas == 0 else "")]
    for i, f in enumerate(parca, bas + 1):
        is_ = ", ".join((f["alanlar"] or f["sektorler"] or f["yetenekler"])[:2])
        satir.append(f"{i}. {f['ad']}" + (f" — {is_}" if is_ else "") + (" ⚠️ riskli" if f["risk"] else ""))
    if bas + WA_SAYFA < toplam:
        satir.append(f"\n{bas + WA_SAYFA}/{toplam} gösterildi. Sonrakiler için: @OSTIMAI devam")
    satir.append("\nRapor için: @OSTIMAI <numara> (ör. @OSTIMAI 1)")
    return [{"tur": "metin", "metin": "\n".join(satir)}]


def _wa_rapor(anahtar: str) -> list[dict]:
    yol, o = _rapor_pdf(anahtar)
    e = o.get("etki") or {}
    satir = [f"{o['ad']}", ""]
    if o.get("ozet"):
        satir.append(o["ozet"][:700])
    satir.append("")
    if o.get("adres"):
        satir.append(f"Adres: {o['adres']}")
    if o.get("telefon"):
        satir.append(f"Telefon: {o['telefon']}")
    if o.get("web"):
        satir.append(f"Web: {o['web']}")
    if e:
        satir.append(f"Zincir: {e.get('once_sayi', 0)} firma girdi veriyor, {e.get('sonra_sayi', 0)} firma çıktısını kullanıyor, "
                     f"{e.get('yerine_sayi', 0)} firma yerine geçebilir.")
    if o.get("risk"):
        satir.append(f"⚠️ {o['risk']} konkordato/iflas kaydı var.")
    out = [{"tur": "metin", "metin": "\n".join(satir).strip()},
           {"tur": "belge", "yol": str(yol), "ad": _dosya_adi(o["ad"]), "aciklama": f"{o['ad']} — firma raporu",
            "anahtar": o["anahtar"]}]
    if o.get("konum"):
        out.append({"tur": "konum", "lat": o["konum"]["lat"], "lon": o["konum"]["lon"], "ad": o["ad"], "adres": o.get("adres") or ""})
    if o.get("maps"):
        out.append({"tur": "metin", "metin": f"Google Haritalar: {o['maps']}"})
    return out


def wa_islem(metin: str) -> list[dict]:
    """@OSTIMAI'den sonraki metne cevap mesajları: [{tur: metin|belge|konum, ...}]. Panel denemesi de bunu kullanır."""
    t = (metin or "").strip()
    k = _kucuk(t).strip(" ?!.,")
    hitap = _hitap()
    if not k or re.fullmatch(r"(merhaba|selam|selamlar|selamün aleyküm|sa|slm|günaydın|iyi günler|iyi akşamlar|hey|naber)", k):
        selam = f"Merhaba {hitap}, bugün size nasıl yardımcı olabilirim?" if hitap else "Merhaba, bugün size nasıl yardımcı olabilirim?"
        return [{"tur": "metin", "metin": selam + "\n\n" + _bulten() +
                 "\n\nYazabilecekleriniz: bülten · <konu> yapan firmalar · <firma> özeti · riskli firmalar"}]
    ai = re.match(r"^(?:ai|yz)(?:\s*[-:,]\s*|\s+)(.+)$", t, re.I | re.S)
    if ai:   # "@OSTIMAI ai <soru>": firma eşleştirmesi yok, soru doğrudan modele
        soru = ai.group(1).strip()
        cevap = ask_any(soru, system=SYSTEM + " Cevabı WhatsApp'ta okuyacak OSTİM yöneticisine yaz; kibar ve kısa ol.")
        if not cevap:
            return [{"tur": "metin", "metin": "Yapay zekâ şu an cevap vermiyor. Biraz sonra tekrar deneyin."}]
        temiz, ekler = _ekleri_ayir(cevap + _harita_eki(soru))
        out = [{"tur": "metin", "metin": temiz + ("\n\nKaynaklar:\n" + "\n".join(("PDF: " if e["tur"] == "pdf" else "") + e["url"]
                                                                             for e in ekler if e["tur"] != "harita") if any(e["tur"] != "harita" for e in ekler) else "")}]
        out += [{"tur": "konum", "lat": e["lat"], "lon": e["lon"], "ad": e["ad"], "adres": e["adres"]} for e in ekler if e["tur"] == "harita"]
        return out
    if re.fullmatch(r"(yardım|yardim|help|komutlar|ne yapabilirsin)", k):
        return [{"tur": "metin", "metin": WA_YARDIM}]
    if re.search(r"\b(bülten|bulten|gündem|bugün ne var|ne var ne yok|son durum)", k):
        return [{"tur": "metin", "metin": _bulten()}]
    if re.fullmatch(r"(devam|sonraki|daha|daha fazla|devamı|devami)", k):
        sec = WA_DURUM.get("secenek") or []
        b = WA_DURUM.get("bas", 0) + WA_SAYFA
        if not sec or b >= len(sec) or time.time() - WA_DURUM["zaman"] > 3 * 3600:
            return [{"tur": "metin", "metin": "Listenin devamı yok. Yeni arama yapın: @OSTIMAI yazılım yapan firmalar"}]
        return _wa_liste([], WA_DURUM.get("baslik", "Firmalar") + " (devam)", b)
    if re.fullmatch(r"\d{1,3}", k):
        sec = WA_DURUM["secenek"]
        n = int(k)
        if not sec or time.time() - WA_DURUM["zaman"] > 3 * 3600:
            return [{"tur": "metin", "metin": "Seçilecek liste yok. Önce firma arayın: @OSTIMAI CNC yapan firmalar"}]
        if not 1 <= n <= len(sec):
            return [{"tur": "metin", "metin": f"1 ile {len(sec)} arasında bir numara yazın."}]
        return _wa_rapor(sec[n - 1])
    if re.search(r"\b(riskli|konkordato|iflas)", k):
        F = _index()
        riskli = sorted((f for f in F.values() if f["risk"]), key=lambda f: (not f["kumeler"], -len(f["risk"])))
        if not riskli:
            return [{"tur": "metin", "metin": "Konkordato/iflas kaydı olan OSTİM firması bulunmadı."}]
        return _wa_liste(riskli, f"Konkordato/iflas kaydı olan OSTİM firmaları ({sum(1 for f in F.values() if f['risk'])}):")
    rapor = re.search(r"\b(özet|özeti|özetini|rapor|raporu|raporunu|pdf|künye|künyesi|bilgi|detay)", k)
    temiz = re.sub(r"\b(özet\w*|rapor\w*|pdf|künye\w*|bilgi\w*|detay\w*|getir|gönder|ver|hazırla|çıkar)\b", " ", t, flags=re.I)
    firmalar, tur = _firma_eslestir(temiz, 400)
    if tur == "ad":
        if len(firmalar) == 1:
            return _wa_rapor(firmalar[0]["anahtar"])
        return _wa_liste(firmalar, "Bu adla birden çok firma var, hangisi?")
    if tur == "konu" and (rapor is None):
        return _wa_liste(firmalar, f"\"{temiz.strip()}\" için bulunan firmalar:")
    if rapor:
        return [{"tur": "metin", "metin": "Bu adla firma bulamadım. Unvandan iki kelime yazın, ör. @OSTIMAI Aselsan Elektronik özeti"}]
    baglam = _firma_baglam(t)
    cevap = ask_any(("Soruyla ilgili OSTİM firma kayıtları:\n" + baglam + "\n\nSoru: " + t) if baglam else t,
                    system=SYSTEM + " Cevabı WhatsApp'ta okuyacak OSTİM yöneticisine yaz; kibar ve kısa ol.")
    return [{"tur": "metin", "metin": cevap or "Yapay zekâ şu an cevap vermiyor. Biraz sonra tekrar deneyin."}]


async def _wa_handle(text: str) -> None:
    """Kendine mesaj sohbetinden gelen metin: @OSTIMAI ile başlamıyorsa yok sayılır."""
    m = WA_TETIK.match(text or "")
    if not m:
        return
    _wa.not_dus("gelen", text)
    try:
        async with _WA_SIRA:
            import site_ajan
            cevap = await run_in_threadpool(site_ajan.karar, text[m.end():])     # "evet 7": only from this chat, not the panel trial
            msgs = [{"tur": "metin", "metin": cevap}] if cevap else await run_in_threadpool(wa_islem, text[m.end():])
            for x in msgs:
                if x["tur"] == "metin":
                    await _wa.reply(x["metin"])
                elif x["tur"] == "belge":
                    await _wa.belge(Path(x["yol"]), x["ad"], x.get("aciklama", ""))
                elif x["tur"] == "konum":
                    await _wa.konum(x["lat"], x["lon"], x["ad"], x["adres"])
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        try:
            await _wa.reply(f"Bir hata oldu: {type(exc).__name__}. Biraz sonra yeniden deneyin.")
        except Exception:
            pass


@app.get("/api/panel/whatsapp", dependencies=[Depends(admin_auth)])
async def wa_durum():
    return _wa.status()


@app.post("/api/panel/whatsapp/bagla", dependencies=[Depends(admin_auth)])
async def wa_bagla():
    return await _wa.connect()


@app.post("/api/panel/whatsapp/cikis", dependencies=[Depends(admin_auth)])
async def wa_cikis():
    return await _wa.logout()


@app.post("/api/panel/whatsapp/ayar", dependencies=[Depends(admin_auth)])
def wa_ayar(hitap: str = Form("")):
    a = _wa.ayar()
    a["hitap"] = " ".join(hitap.split())[:60]
    _wa.ayar_kaydet(a)
    return _wa.status()


@app.post("/api/panel/whatsapp/dene", dependencies=[Depends(admin_auth)])
async def wa_dene(metin: str = Form("")):
    """Paneldeki deneme sohbeti: WhatsApp'a gitmeden botun cevabını gösterir."""
    m = WA_TETIK.match(metin or "")
    govde = metin[m.end():] if m else metin
    msgs = await run_in_threadpool(wa_islem, govde)
    for x in msgs:
        if x["tur"] == "belge":
            x["url"] = "/api/panel/firma/pdf?anahtar=" + urllib.parse.quote(x.pop("anahtar"))
            x.pop("yol", None)
    return {"tetik": bool(m), "mesajlar": msgs}


# İş turu başına sayılar: künye okuma, web sitesi okuma (aynı anda kaç site), internette arama
KUNYE_N, WEB_N, WEB_PARALEL, ARAMA_N = 200, 40, 4, 15


def _arama_isi(ctx):
    """İnternette firma arama işi: sitesi olmayan, kapalı ya da robots.txt'si kapalı küme üyeleri önce."""
    if not _arama.hazir():
        ctx.log("Arama anahtarı kayıtlı değil (Yapay zekâ → Arama servisleri); atlandı.")
        return "anahtar yok, atlandı"
    F = _index()
    with _ilan_db() as c:
        bilinen = {r[0]: r[1] for r in c.execute("select anahtar, alindi from firma_arama")} if "firma_arama" in _tablolar(c) else {}
    sinir = time.time() - 60 * 86400
    aday = [f for f in F.values() if f["kumeler"] and bilinen.get(f["anahtar"], 0) < sinir
            and (not f["web"] or f["web_durum"] in SITE_KAPALI or f["web_durum"] == "engel")]
    aday.sort(key=lambda f: (bool(f["web"]), _tr_sira(f["ad"])))
    adet = ARAMA_N
    ctx.log(f"Sırada {len(aday)} küme üyesi var (sitesi yok/kapalı/engelli); bu tur {adet} tanesi aranacak.")
    bulundu = 0
    for f in aday[:adet]:
        if ctx.durdu():
            ctx.log("Durduruldu.")
            break
        try:
            r = _arama.firma_ara(f["anahtar"], f["ad"], bilinen=tuple(x for x in [f["web"]] if x))
        except _arama.AramaYok as e:
            ctx.log(f"Arama durdu: {e}")
            break
        except Exception as e:
            ctx.log(f"✗ {f['ad'][:60]}: {type(e).__name__}")
            continue
        site = r.get("resmi_site")
        bulundu += 1 if site else 0
        ctx.log(f"{'✓' if site else '·'} {f['ad'][:60]}: site {site or 'bulunamadı'}, LinkedIn {'var' if r.get('linkedin') else 'yok'}"
                f" ({_arama.MOTOR_AD.get(r.get('motor'), 'sonuç yok')})")
        if site and _firma.site_kok(site) != _firma.site_kok(f["web"] or ""):
            v = _firma.web_cek(site, ad=f["ad"])
            ctx.log(f"   ↳ site okundu: {v.get('durum')}")
    ozet = f"{min(len(aday), adet)} firma arandı, {bulundu} resmi site bulundu"
    ctx.log(ozet)
    return ozet


def _temizlik(ctx):
    simdi = time.time()
    with _auth_db() as c:
        n1 = c.execute("delete from oturumlar where bitis<?", (simdi,)).rowcount
    with _isler.db() as c:
        n2 = c.execute("""delete from is_kayit where basla<? and id not in
                          (select id from is_kayit order by basla desc limit 300)""", (simdi - 60 * 86400,)).rowcount
    with _ilan_db() as c:
        c.execute("create table if not exists ilan_detay(url text primary key, veri text, alindi real)")
        n3 = c.execute("delete from ilan_detay where alindi<?", (simdi - 30 * 86400,)).rowcount
    with _uye_db() as c:
        n4 = c.execute("delete from uye_oturum where bitis<?", (simdi,)).rowcount
        n4 += c.execute("delete from misafir where son<? and id not in (select misafir from sohbetler where misafir is not null)",
                        (simdi - 90 * 86400,)).rowcount
    n5 = 0
    for yol in list(RAPOR_DIR.glob("*")) if RAPOR_DIR.exists() else []:
        if simdi - yol.stat().st_mtime > 86400:
            yol.unlink(missing_ok=True)
            n5 += 1
    ozet = f"{n1} eski oturum, {n2} eski iş kaydı, {n3} eski ilan ayrıntısı, {n4} eski üye oturumu/misafir, {n5} eski rapor silindi"
    ctx.log(ozet)
    return ozet


def _dil_isi(ctx):
    import sp_dil
    ctx.log("Yazılar toplanıyor.")
    return sp_dil.calis(log=ctx.log, dur=ctx.durdu)


def _tarif_isi(ctx):
    import site_ajan
    import tarifler
    import sp_ai
    import sp_bildirim

    def bildir(metin: str):
        sp_bildirim.wa_bildir(metin)
        sp_bildirim.bildir("ostim", "site", "Site değişikliği", metin)

    site_ajan.WA = sp_bildirim.wa_bildir
    site_ajan.PANEL = lambda baslik, metin: sp_bildirim.bildir("ostim", "site", baslik, metin)
    tarifler.BILDIR = bildir
    tarifler.MODEL_SOR = lambda msj, sema: sp_ai.json_any(msj, sema, max_token=800)[0]
    tarifler.AJAN = site_ajan.baslat
    return tarifler.calis(log=ctx.log, dur=ctx.durdu)


def _ajan_acilis():
    import site_ajan
    import sp_bildirim
    site_ajan.WA = sp_bildirim.wa_bildir
    site_ajan.PANEL = lambda baslik, metin: sp_bildirim.bildir("ostim", "site", baslik, metin)
    site_ajan.acilis()


def _isleri_kur():
    I = _isler
    if I.ISLER:
        return
    try:
        _ajan_acilis()
    except Exception as e:
        print("ajan açılış denetimi kurulamadı:", e)
    try:
        with _kume_db() as c:
            son = c.execute("select max(alindi) from kumeler").fetchone()[0]
    except Exception:
        son = None
    kume_ilk = max(15, int(((son or 0) + 7 * 86400 - time.time()) / 60)) if son else 15
    I.ekle(I.Is("radar", "Zincir radarı", "Konkordato ve iflas ilanları (Ankara öncelikli, ülke geneli de).", 360,
                lambda ctx: _konk.calis(log=ctx.log, dur=ctx.durdu), ilk_dk=3, kaynak="konkordato.web.tr"))
    I.ekle(I.Is("haberler", "Haberler", "OSTİM ve küme sitelerinin son haberleri.", 720,
                lambda ctx: _haber.calis(log=ctx.log, dur=ctx.durdu), ilk_dk=6, kaynak="ostim.org.tr + küme siteleri"))
    I.ekle(I.Is("rehber", "OSTİM firma rehberi", "ostim.org.tr sektör sayfalarındaki bütün firmalar.", 7 * 1440,
                lambda ctx: _rehber.calis(log=ctx.log, dur=ctx.durdu), ilk_dk=10, kaynak="ostim.org.tr"))
    I.ekle(I.Is("kumeler", "Küme üyeleri", "Küme siteleri: üye firmalar, faaliyet alanları, tanıtım ve yönetim.", 7 * 1440,
                lambda ctx: _kume.calis(log=ctx.log, dur=ctx.durdu), ilk_dk=kume_ilk, kaynak="küme siteleri"))
    I.ekle(I.Is("kunye", "Firma künyeleri", f"Firma sayfalarından telefon, adres, web sitesi, sertifika. Her turda sıradaki {KUNYE_N} firma.", 60,
                lambda ctx: _firma.toplu_detay(log=ctx.log, dur=ctx.durdu, n=KUNYE_N), ilk_dk=25, kaynak="küme siteleri + ostim.org.tr"))
    I.ekle(I.Is("web", "Firma web siteleri", "Firma sitelerinden profil: düz okuma (Scrapling, trafilatura, extruct), gerekirse "
                f"REA ile tarayıcıda; görseller OCR ile, PDF'ler metin olarak okunur. Her turda sıradaki {WEB_N} site, aynı anda {WEB_PARALEL} site okunur.", 120,
                lambda ctx: _firma.toplu_web(log=ctx.log, dur=ctx.durdu, n=WEB_N, paralel=WEB_PARALEL), ilk_dk=45, kaynak="firma siteleri"))
    I.ekle(I.Is("arama", "İnternette firma arama", "Sitesi olmayan, kapalı ya da engelli küme üyelerini adıyla anahtarsız "
                "aramayla (SearXNG) arar; resmi site ve LinkedIn sayfasını bulur.", 360, _arama_isi,
                ilk_dk=50, kaynak="SearXNG, olmazsa DDGS"))
    I.ekle(I.Is("istihdam", "OSTİM İstihdam ilanları", "ostimistihdam.com iş ve staj ilanları; ilan veren firmanın adresiyle "
                "OSTİM / dışarıdan etiketi. Yeni ve aktif ilanlar okunur.", 1440,
                lambda ctx: _istihdam.topla(log=ctx.log, dur=ctx.durdu), ilk_dk=20, kaynak="ostimistihdam.com"))
    I.ekle(I.Is("cv", "CV eşleştirme", "CV havuzundaki adayları açık ilanlar ve firmalarla eşleştirir. Yeni ilan yoksa bir şey sormaz.", 1440,
                lambda ctx: _cv.gunluk(log=ctx.log, dur=ctx.durdu), ilk_dk=70, kaynak="CV havuzu"))
    I.ekle(I.Is("tarifler", "Site değişikliği denetimi", "Okuduğumuz sayfaların düzeni değişmiş mi diye bakar. Değişmişse yeni düzeni "
                "kendisi öğrenir; öğrenemezse eski veriyi korur, WhatsApp'tan haber verir ve onaylı ajanı çağırır.", 1440,
                _tarif_isi, ilk_dk=35, kaynak="ostim.org.tr + küme siteleri"))
    I.ekle(I.Is("dil", "Dil sözlüğü", "Portal ve paneldeki yazıları İngilizce, Almanca ve Arapçaya bir kez çevirip saklar. Yeni yazı yoksa bir şey sormaz.",
                1440, _dil_isi, ilk_dk=2, kaynak="kendi ekran yazılarımız"))
    I.ekle(I.Is("temizlik", "Temizlik", "Süresi dolan oturumlar, eski iş kayıtları ve eski önbellek.", 1440, _temizlik, ilk_dk=90))
    I.baslat()


# ---------------- Firma kariyer: OSTİM İstihdam ilanları ve LinkedIn (radar/istihdam.py, radar/linkedin.py) ----------------
import istihdam as _istihdam  # noqa: E402
import linkedin as _linkedin  # noqa: E402

_IST = {"mt": None, "idx": {}, "alindi": None}


def _ist_anahtar(ad: str) -> str:
    kel = [k for k in _arama._katla(_arama.kisa_ad(ad or "")).split() if len(k) > 1]
    return " ".join(kel[:2]) if len(kel) >= 2 else (kel[0] if kel and len(kel[0]) >= 5 else "")


def _ist_index() -> dict:
    """istihdam.json dosyası değiştikçe firma adına göre ilan dizini."""
    try:
        mt = _istihdam.CIKTI.stat().st_mtime
    except OSError:
        return {}
    if _IST["mt"] != mt:
        v = json.loads(_istihdam.CIKTI.read_text(encoding="utf-8"))
        idx = {}
        for x in v.get("ilanlar", []):
            k = _ist_anahtar(x.get("firma", ""))
            if k:
                idx.setdefault(k, []).append(x)
        _IST.update(mt=mt, idx=idx, alindi=v.get("alindi"))
    return _IST["idx"]


@app.get("/api/panel/firma/istihdam", dependencies=[Depends(panel_auth)])
def panel_firma_istihdam(anahtar: str):
    f = _firma_bul(anahtar)
    l = _ist_index().get(_ist_anahtar(f["ad"]), []) if _ist_anahtar(f["ad"]) else []
    l = sorted(sorted(l, key=lambda x: x.get("yayin", ""), reverse=True), key=lambda x: not x.get("aktif"))  # aktifler önce, yeniden eskiye
    alan = ("url", "tur", "baslik", "firma", "firma_url", "meslek", "calisma", "yer", "yayin", "son_basvuru", "aktif", "aciklama")
    ilk = l[0] if l else {}
    return {"ilanlar": [{k: x.get(k) for k in alan} for x in l[:30]], "toplam": len(l), "aktif": sum(1 for x in l if x.get("aktif")),
            "firma_url": ilk.get("firma_url", ""), "firma_adres": ilk.get("firma_adres", "") or f["adres"], "ostim_adres": ilk.get("ostim_adres"),
            "firma_tanitim": ilk.get("firma_tanitim", ""),
            "alindi": _IST["alindi"], "kaynak": _istihdam.KOK}


@app.get("/api/panel/firma/linkedin", dependencies=[Depends(panel_auth)])
def panel_firma_linkedin(anahtar: str, yenile: int = 0):
    f = _firma_bul(anahtar)
    return _linkedin.firma(f["anahtar"], f["ad"], zorla=bool(yenile))


def _ilan_firma_bilgi(x: dict, f: dict | None) -> dict:
    """İlan veren firmanın adresi ve tanıtımı: istihdam sitesinde boşsa kendi firma kaydımızdan tamamlanır."""
    f = f or {}
    return {"firma_adres": x.get("firma_adres") or f.get("adres", ""), "firma_tanitim": x.get("firma_tanitim") or (f.get("aciklama") or "")[:900],
            "firma_web": f.get("web", ""), "firma_tel": f.get("telefon", "")}


@app.get("/api/panel/ilan-firma-ara", dependencies=[Depends(panel_auth)])
def panel_ilan_firma_ara(ad: str):
    """Kaydımızda ve istihdam sitesinde bilgisi olmayan ilan sahibini internette arar (sonuç 60 gün saklanır)."""
    ad = " ".join(ad.split())[:160]
    _ist_index()
    if len(ad) < 3 or not any(x.get("firma") == ad for l in _IST["idx"].values() for x in l):
        raise HTTPException(404, "Bu firmanın ilanı yok.")
    try:
        r = _arama.firma_ara("ilan:" + _ist_anahtar(ad), ad)
    except Exception as e:
        raise HTTPException(503, f"İnternette arama şu an çalışmıyor: {e}"[:200])
    kg = r.get("bilgi") or {}
    return {"site": r.get("resmi_site") or "", "linkedin": (r.get("linkedin") or {}).get("url", ""), "adres": kg.get("adres") or "",
            "telefon": kg.get("telefon") or "", "aciklama": kg.get("aciklama") or "",
            "sonuclar": [{"baslik": s.get("baslik", ""), "url": s.get("url", ""), "ozet": (s.get("ozet") or "")[:200]} for s in (r.get("sonuclar") or [])[:4]]}


@app.get("/api/panel/is-ilanlari", dependencies=[Depends(panel_auth)])
def panel_is_ilanlari():
    """Bütün iş ilanları: OSTİM İstihdam'ın hepsi (OSTİM firması olsun olmasın) + firma pencerelerinde bulunmuş LinkedIn ilanları.
    etiket: ostim (kayıtlarımızda ya da adresi OSTİM'de) | disari (adresi OSTİM dışında) | bilinmiyor."""
    _ist_index()
    try:
        v = json.loads(_istihdam.CIKTI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        v = {"ilanlar": [], "alindi": None}
    F = _index()
    ad_anahtar = {}
    for f in F.values():
        k = _ist_anahtar(f["ad"])
        if k:
            ad_anahtar.setdefault(k, f["anahtar"])
    alan = ("url", "baslik", "firma", "firma_url", "meslek", "calisma", "yer", "yayin", "son_basvuru", "aktif", "firma_adres",
            "firma_tanitim", "firma_gizli", "aciklama", "alim")
    out = []
    for x in v.get("ilanlar", []):
        anahtar = ad_anahtar.get(_ist_anahtar(x.get("firma", ""))) if x.get("firma") else None
        etiket = "ostim" if (anahtar or x.get("ostim_adres") is True) else "disari" if x.get("ostim_adres") is False else "bilinmiyor"
        out.append({**{k: x.get(k) for k in alan}, **_ilan_firma_bilgi(x, F.get(anahtar)), "kaynak": "istihdam", "anahtar": anahtar,
                    "etiket": etiket})
    try:
        with _linkedin._db() as c:
            satirlar = c.execute("select anahtar, veri, alindi from linkedin_firma").fetchall()
    except Exception:
        satirlar = []
    gorulen = set()
    for r in satirlar:
        f = F.get(r["anahtar"])
        if not f:
            continue
        for x in json.loads(r["veri"]).get("ilanlar", []):
            if x["url"] in gorulen:
                continue
            gorulen.add(x["url"])
            out.append({"url": x["url"], "baslik": x["baslik"], "firma": f["ad"], "ozet": x.get("ozet", ""), "aktif": True,
                        "kaynak": "linkedin", "anahtar": f["anahtar"], "etiket": "ostim", "bulundu": r["alindi"]})
    return {"ilanlar": out, "alindi": v.get("alindi")}


@app.get("/api/panel/linkedin/ilan", dependencies=[Depends(panel_auth)])
def panel_linkedin_ilan(url: str, yenile: int = 0):
    return _linkedin.ilan_detay(url, zorla=bool(yenile))


# CV kontrolü: CV okunur, ilanla birlikte modele gider, sonuç döner. CV ve metni hiçbir yere yazılmaz (KVKK).
CV_MAX = 6 * 1024 * 1024
CV_SEMA = {"type": "object", "properties": {
    "karar": {"type": "string", "enum": ["uygun", "kısmen uygun", "uygun değil"]},
    "puan": {"type": "integer", "minimum": 0, "maximum": 100},
    "ozet": {"type": "string"},
    "guclu": {"type": "array", "items": {"type": "string"}},
    "eksik": {"type": "array", "items": {"type": "string"}},
    "oneriler": {"type": "array", "items": {"type": "string"}}},
    "required": ["karar", "puan", "ozet", "guclu", "eksik", "oneriler"]}


def _cv_metin(ad: str, ham: bytes) -> str:
    uz = (ad.rsplit(".", 1)[-1] if "." in ad else "").lower()
    metin = ""
    if uz == "pdf" or ham[:5] == b"%PDF-":
        try:
            from pypdf import PdfReader
            metin = "\n".join((s.extract_text() or "") for s in PdfReader(io.BytesIO(ham)).pages[:6])
        except Exception:
            metin = ""
        if len(metin.strip()) < 200:          # taranmış CV: OCR
            try:
                okunan, _ = _ocr.pdf(ham)
                metin = okunan if len(okunan) > len(metin) else metin
            except Exception:
                pass
    elif uz == "docx":
        import zipfile
        try:
            with zipfile.ZipFile(io.BytesIO(ham)) as z:
                x = z.read("word/document.xml").decode("utf-8", "replace")
            metin = re.sub(r"<[^>]+>", " ", re.sub(r"</w:p>", "\n", x))
        except Exception:
            metin = ""
    elif uz in ("txt", "md"):
        metin = ham.decode("utf-8", "replace")
    elif uz in ("png", "jpg", "jpeg", "webp"):
        try:
            metin = _ocr.gorsel(ham)
        except Exception:
            metin = ""
    else:
        raise HTTPException(400, "CV PDF, Word (.docx), resim ya da metin dosyası olmalı.")
    metin = "\n".join(" ".join(s.split()) for s in metin.splitlines() if s.strip())
    return metin[:12000]


def _ilan_metni(kaynak: str, url: str, yapistir: str) -> tuple[str, str]:
    """(ilan metni, not). Yapıştırılan metin varsa o kullanılır."""
    if yapistir.strip():
        return yapistir.strip()[:8000], ""
    if kaynak == "istihdam":
        _ist_index()
        try:
            v = json.loads(_istihdam.CIKTI.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            v = {"ilanlar": []}
        x = next((i for i in v["ilanlar"] if i["url"] == url), None)
        if not x:
            raise HTTPException(404, "İlan bulunamadı.")
        return (f"Pozisyon: {x.get('baslik')}\nFirma: {x.get('firma')}\nMeslek: {x.get('meslek', '')}\nÇalışma: {x.get('calisma', '')}\n"
                f"Yer: {x.get('yer', '')}\n\n{x.get('aciklama', '')}"), ""
    d = _linkedin.ilan_detay(url)
    if d.get("hata"):
        raise HTTPException(409, d["hata"] + " İlan metnini LinkedIn'den kopyalayıp kutuya yapıştırarak deneyebilirsiniz.")
    kr = "\n".join(f"{k['ad']}: {k['deger']}" for k in d.get("kriterler", []))
    return f"Pozisyon: {d['baslik']}\nFirma: {d['firma']}\nYer: {d['yer']}\n{kr}\n\n{d['aciklama']}", ""


@app.post("/api/panel/cv-kontrol", dependencies=[Depends(panel_auth)])
async def panel_cv_kontrol(kaynak: str = Form(...), url: str = Form(""), ilan_metin: str = Form(""), dosya: UploadFile = File(...)):
    if kaynak not in ("istihdam", "linkedin"):
        raise HTTPException(400, "Bilinmeyen ilan kaynağı.")
    ham = await dosya.read(CV_MAX + 1)
    if len(ham) > CV_MAX:
        raise HTTPException(413, "CV en çok 6 MB olabilir.")
    cv = await run_in_threadpool(_cv_metin, dosya.filename or "", ham)
    del ham
    if len(cv) < 150:
        raise HTTPException(422, "CV'den yeterli metin okunamadı. Metin içeren bir PDF ya da Word dosyası deneyin.")
    ilan_m, _ = await run_in_threadpool(_ilan_metni, kaynak, url, ilan_metin)
    mesaj = [
        {"role": "system", "content": "Sen bir işe alım uzmanısın. Adayın CV'sini iş ilanıyla karşılaştırırsın. Yalnız CV'de yazanlara "
         "dayan, uydurma. İlanda istenen her şartı (eğitim, bölüm, deneyim yılı, belge, ehliyet, askerlik, yazılım/makine bilgisi, dil) "
         "CV'de ara. Eksik listesinde CV'de bulunmayan ya da yetersiz olan şartları açıkça yaz. Öneriler adaya yöneliktir, kısa olsun. "
         "Puan 0-100: 75 ve üstü uygun, 45-74 kısmen uygun, altı uygun değil. Sade, günlük Türkçe yaz. Cevap yalnız JSON."},
        {"role": "user", "content": f"İLAN:\n{ilan_m}\n\n---\nCV:\n{cv}"}]
    sira = (_json_bulucu, _json_ollama) if _birincil() == "bulucu" else (_json_ollama, _json_bulucu)
    sonuc = None
    for fn in sira:
        try:
            ham_c = await run_in_threadpool(fn, mesaj, CV_SEMA)
            sonuc = json.loads(_bulucu._json_kes(ham_c, CV_SEMA) or ham_c) if ham_c else None
        except Exception:
            sonuc = None
        if isinstance(sonuc, dict) and sonuc.get("karar"):
            break
    if not isinstance(sonuc, dict) or not sonuc.get("karar"):
        raise HTTPException(503, "Yapay zekâ şu an cevap vermedi, biraz sonra tekrar deneyin.")
    return {"karar": sonuc.get("karar"), "puan": max(0, min(100, int(sonuc.get("puan") or 0))), "ozet": str(sonuc.get("ozet", ""))[:600],
            "guclu": [str(x)[:200] for x in sonuc.get("guclu", [])][:8], "eksik": [str(x)[:200] for x in sonuc.get("eksik", [])][:10],
            "oneriler": [str(x)[:200] for x in sonuc.get("oneriler", [])][:6], "yapistirilan": bool(ilan_metin.strip())}


# ---------------- Sipariş portalı (api/siparis.py ve sp_* modülleri) ----------------
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import siparis as _siparis  # noqa: E402
_siparis.kur(_sys.modules[__name__])
app.include_router(_siparis.router)

# ---------------- Firma haritası: yol tarifi, yakındaki firmalar, sevkiyat rotası ----------------
import harita_uc as _harita  # noqa: E402
_harita.kur(_sys.modules[__name__])
app.include_router(_harita.router)

# ---------------- Panel asistanı: Gemini Live sesli asistan (api/asistan.py) ----------------
import asistan as _asistan  # noqa: E402
_asistan.kur(_sys.modules[__name__])
app.include_router(_asistan.router)

# ---------------- OSTİM Vakfı ekranları: marka koruma, dayanışma, iştirakler, arşive soru (api/vakif.py) ----------------
import vakif as _vakif  # noqa: E402
_vakif.kur(_sys.modules[__name__])
app.include_router(_vakif.router)

# ---------------- Küme adayları: kümenin işine benzeyen ama üye olmayan firmalar (api/aday.py) ----------------
import aday as _aday  # noqa: E402
_aday.kur(_sys.modules[__name__])
app.include_router(_aday.router)

# ---------------- CV havuzu: yöneticinin yüklediği CV'ler, ilan ve firma eşleşmeleri (api/cv_havuz.py) ----------------
import cv_havuz as _cv  # noqa: E402
_cv.kur(_sys.modules[__name__])
app.include_router(_cv.router)

# ---------------- Zincir halkaları: yapay zekâ firma kayıtlarından seçer (api/zincir_ai.py) ----------------
import zincir_ai as _zincir_ai  # noqa: E402
_zincir_ai.kur(_sys.modules[__name__])
