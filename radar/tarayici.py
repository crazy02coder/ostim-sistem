"""REA (morluto/rea) ile gerçek tarayıcıda okuma.

Düz istekle metni gelmeyen siteler (betikle yüklenen, resim ağırlıklı ya da yavaş açılan) REA'nın
'launch' moduyla açılır: Chromium sayfayı çizer, REA çizilmiş DOM'u ve sayfanın arka planda çektiği
JSON yanıtlarını (ürün listesi, iletişim bilgisi gibi) kayda alır. Tarayıcı kendini gizlemez; sayfa
doğrulama ya da bot koruması gösterirse sonuç 'engel' sayılır ve geçilmeye çalışılmaz.

Kurulum: kurulum/okuma-araclari.sh (Node 24, rea-agents, playwright-core Chromium).
"""
import base64
import glob
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

import ag

ROOT = Path(__file__).resolve().parent.parent
GURULTU = ("google-analytics", "googletagmanager", "doubleclick", "facebook", "hotjar", "clarity.ms", "yandex",
           "gstatic", "fonts.googleapis", "cloudflareinsights", "tiktok", "linkedin", "analytics", "adservice",
           "googlesyndication", "youtube", "recaptcha", "hubspot", "tawk.to", "jivosite", "crisp.chat", "intercom")
_kilit = threading.Lock()      # aynı anda tek tarayıcı


@dataclass
class Yakalama:
    ok: bool
    html: str = ""
    son_url: str = ""
    json_metin: list = field(default_factory=list)
    hata: str = ""
    engel: bool = False
    sure_ms: int = 0
    istekler: list = field(default_factory=list)   # arka plan JSON istekleri: {url, yontem, tip, anahtarlar, boyut}


def rea_komut() -> list[str] | None:
    acik = os.environ.get("REA_BIN")
    if acik and Path(acik).exists():
        return [acik]
    yerel = ROOT / "node_modules" / ".bin" / "rea"
    if yerel.exists():
        return [str(yerel)]
    bulunan = shutil.which("rea")
    return [bulunan] if bulunan else None


def chromium() -> str | None:
    acik = os.environ.get("REA_CHROME")
    if acik and Path(acik).exists():
        return acik
    taban = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / ".cache/ms-playwright")
    desenler = ["chromium-*/chrome-linux*/chrome",
                "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"]
    bulunan = sorted(y for d in desenler for y in glob.glob(os.path.join(taban, d)))
    if bulunan:
        return bulunan[-1]
    mac = Path.home() / "Library/Caches/ms-playwright"
    bulunan = sorted(glob.glob(str(mac / desenler[1])))
    return bulunan[-1] if bulunan else None


def hazir() -> dict:
    return {"rea": bool(rea_komut()), "chromium": bool(chromium()), "node": bool(shutil.which("node"))}


def _json_metin(veri, out: list, sinir: int = 4000):
    """JSON yanıtındaki okunabilir metinleri (ad, başlık, açıklama gibi) toplar."""
    if sum(len(x) for x in out) > sinir:
        return
    if isinstance(veri, dict):
        for v in veri.values():
            _json_metin(v, out, sinir)
    elif isinstance(veri, list):
        for v in veri[:200]:
            _json_metin(v, out, sinir)
    elif isinstance(veri, str):
        t = " ".join(veri.split())
        if 12 <= len(t) <= 600 and t.count(" ") >= 2 and not t.startswith(("http", "{", "<", "/")) and t not in out:
            out.append(t)


def _ayristir(ham: str, site: str) -> Yakalama:
    try:
        doc = json.loads(ham)
    except ValueError:
        return Yakalama(ok=False, hata="REA çıktısı okunamadı")
    sonuc = doc.get("normalized_result")
    hatali = isinstance(sonuc, dict) and (sonuc.get("error") or sonuc.get("code"))
    if not isinstance(sonuc, dict) or hatali:
        e = sonuc if hatali else (doc.get("error") if isinstance(doc.get("error"), dict) else doc)
        return Yakalama(ok=False, hata=str(e.get("message") or e.get("code") or "REA hatası")[:200])
    y = Yakalama(ok=True, sure_ms=int(sonuc.get("duration_ms") or 0))
    istek = {}
    host = (urllib.parse.urlsplit(site).hostname or "").removeprefix("www.")
    for ev in (sonuc.get("events") or {}).get("items", []):
        tid, tur = ev.get("transaction_id"), ev.get("kind")
        if not tid:
            continue
        if tur == "request":
            istek[tid] = {"url": (ev.get("url") or {}).get("url", ""), "tip": ev.get("resource_type", ""),
                          "yontem": ev.get("method", "GET")}
        elif tur == "network-content" and tid in istek and ev.get("phase") != "request":
            govde = ev.get("body") or {}
            if govde.get("state") != "captured" or istek[tid]["tip"] not in ("xhr", "fetch"):
                continue
            u = istek[tid]["url"]
            h = urllib.parse.urlsplit(u).hostname or ""
            if any(g in h for g in GURULTU) or (host and host not in h):
                continue
            try:
                veri = base64.b64decode(govde.get("content", "")) if govde.get("encoding") == "base64" else \
                    str(govde.get("content", "")).encode()
                j = json.loads(veri.decode("utf-8", "replace"))
                _json_metin(j, y.json_metin)
                ust = j[0] if isinstance(j, list) and j and isinstance(j[0], dict) else j
                y.istekler.append({"url": u.split("#")[0][:300], "yontem": istek[tid]["yontem"], "tip": istek[tid]["tip"],
                                   "anahtarlar": sorted(ust)[:20] if isinstance(ust, dict) else [],
                                   "liste": len(j) if isinstance(j, list) else None, "boyut": len(veri)})
            except (ValueError, TypeError):
                pass
    for adim in reversed(sonuc.get("steps") or []):
        dom = (adim.get("artifacts") or {}).get("dom") or {}
        if dom.get("state") == "captured":
            y.html = (dom.get("value") or {}).get("text", "")
            break
    for adim in reversed(sonuc.get("steps") or []):
        if (adim.get("after_url") or {}).get("url"):
            y.son_url = adim["after_url"]["url"]
            break
    if y.html and len(y.html) < 8000 and ag.KORUMA.search(y.html):
        y.ok, y.engel, y.hata = False, True, "sayfa bot doğrulaması gösterdi; geçilmedi"
    return y


def ac(url: str, bekle_ms: int = 3500, zaman: int = 75, kilit_bekle: float = 90) -> Yakalama:
    """Sayfayı Chromium'da açar, kaydırır, çizilmiş DOM'u ve arka plandaki JSON yanıtlarını döner."""
    if ag.GUVENLI.get():   # elle girilen adres: tarayıcının yönlendirmeleri denetlenemediği için açılmaz
        return Yakalama(ok=False, hata="elle eklenen adres güvenlik için tarayıcıda açılmadı")
    komut, exe = rea_komut(), chromium()
    if not komut or not exe:
        return Yakalama(ok=False, hata="REA ya da Chromium kurulu değil")
    if not _kilit.acquire(timeout=kilit_bekle):
        return Yakalama(ok=False, hata="tarayıcı başka bir sitede meşgul")
    try:
        senaryo = {
            "browser": {"mode": "launch", "executable_path": exe, "headless": True},
            "start_url": {"url": url, "query": []},
            "environment": {"locale": "tr-TR", "timezone": "Europe/Istanbul", "service_workers": "allow"},
            "actions": [
                {"step_id": "bekle", "action": "wait_for_timeout", "duration_ms": bekle_ms},
                {"step_id": "kaydir", "action": "press", "locator": {"kind": "css", "selector": "body"},
                 "key": "End", "timeout_ms": 3000},
                {"step_id": "gec-yuklenen", "action": "wait_for_timeout", "duration_ms": 1200},
            ],
            "capture": {"at_end": ["dom", "url"], "events": ["network"],
                        "network": {"request_body": False, "response_body": True, "header_values": False}},
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(senaryo, fh)
            yol = fh.name
        bas = time.time()
        try:
            p = subprocess.run([*komut, "capture-browser-scenario", yol, "--format", "json"], capture_output=True,
                               text=True, timeout=zaman, env={**os.environ, "NO_COLOR": "1"})
            y = _ayristir(p.stdout, url)
            if not y.ok and not y.hata:
                y.hata = (p.stderr or "")[-200:]
        except subprocess.TimeoutExpired:
            y = Yakalama(ok=False, hata=f"tarayıcı {zaman} sn içinde bitiremedi")
        finally:
            os.unlink(yol)
        y.sure_ms = y.sure_ms or int((time.time() - bas) * 1000)
        return y
    finally:
        _kilit.release()
