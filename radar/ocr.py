"""Görsel ve PDF'ten yazı okuma.

Görseller: Pillow ile gri tona çevrilir, küçükse büyütülür, Tesseract (Türkçe + İngilizce) ile okunur.
PDF (katalog, broşür, sertifika): önce pypdf ile metin katmanı; metin yoksa (taranmış belge)
ilk sayfalar pdftoppm ile resme çevrilip Tesseract ile okunur. Araçlardan biri yoksa o kısım atlanır.
Kurulum: kurulum/okuma-araclari.sh (tesseract-ocr, tesseract-ocr-tur, poppler-utils, pillow, pypdf).
"""
import io
import os
import re
import shutil
import subprocess
import tempfile

try:
    from PIL import Image, ImageOps
except Exception:
    Image = None
try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

TESS = shutil.which("tesseract")
PDFTOPPM = shutil.which("pdftoppm")
_diller = None


def diller() -> list[str]:
    global _diller
    if _diller is None:
        _diller = []
        if TESS:
            try:
                r = subprocess.run([TESS, "--list-langs"], capture_output=True, text=True, timeout=10)
                _diller = [x.strip() for x in r.stdout.splitlines()[1:] if x.strip() and x.strip() != "osd"]
            except Exception:
                pass
    return _diller


def hazir() -> dict:
    return {"tesseract": bool(TESS), "diller": diller(), "pdftoppm": bool(PDFTOPPM),
            "pillow": Image is not None, "pypdf": PdfReader is not None}


def _dil() -> str:
    d = diller()
    secili = [x for x in ("tur", "eng") if x in d]
    return "+".join(secili or d[:1] or ["eng"])


def temizle(metin: str) -> str:
    """OCR çöpünü atar: harf oranı düşük, tek harfli ya da çok kısa satırlar gitmez."""
    out = []
    for satir in (metin or "").splitlines():
        s = " ".join(satir.split())
        if len(s) < 4:
            continue
        harf = sum(ch.isalpha() for ch in s)
        kelime = [w for w in re.findall(r"[^\W\d_]{2,}", s)]
        if harf / max(len(s), 1) < 0.55 or len(kelime) < 2:
            continue
        if s not in out:
            out.append(s)
    return "\n".join(out)


def _tesseract(yol: str, psm: int = 3, zaman: int = 45) -> str:
    try:
        r = subprocess.run([TESS, yol, "stdout", "-l", _dil(), "--psm", str(psm)], capture_output=True, text=True,
                           timeout=zaman)
        return r.stdout
    except Exception:
        return ""


def gorsel(ham: bytes) -> str:
    """Görseldeki yazıyı döner (yoksa boş). Simge boyutundaki görseller okunmaz."""
    if not (TESS and Image and ham):
        return ""
    try:
        im = Image.open(io.BytesIO(ham))
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        if im.width < 160 or im.height < 60:
            return ""
        if im.mode in ("RGBA", "LA", "P"):
            zemin = Image.new("RGB", im.size, "white")
            zemin.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
            im = zemin
        im = ImageOps.grayscale(im)
        uzun = max(im.size)
        if uzun < 1400:
            k = min(3.0, 1400 / uzun)
            im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        elif uzun > 4000:
            k = 4000 / uzun
            im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as fh:
            im.save(fh, "PNG")
            yol = fh.name
        try:
            return temizle(_tesseract(yol))
        finally:
            os.unlink(yol)
    except Exception:
        return ""


def pdf(ham: bytes, sayfa: int = 8, ocr_sayfa: int = 3) -> tuple[str, bool]:
    """(metin, ocr_kullanildi). Önce metin katmanı, yoksa ilk sayfalar OCR ile."""
    metin = ""
    if PdfReader and ham:
        try:
            okuyucu = PdfReader(io.BytesIO(ham))
            parcalar = []
            for s in okuyucu.pages[:sayfa]:
                try:
                    parcalar.append(s.extract_text() or "")
                except Exception:
                    continue
            metin = "\n".join(parcalar)
        except Exception:
            metin = ""
    metin = "\n".join(" ".join(x.split()) for x in metin.splitlines() if x.strip())
    if len(metin) >= 200 or not (PDFTOPPM and TESS and ham):
        return metin, False
    with tempfile.TemporaryDirectory() as d:
        yol = os.path.join(d, "belge.pdf")
        with open(yol, "wb") as fh:
            fh.write(ham)
        try:
            subprocess.run([PDFTOPPM, "-r", "150", "-f", "1", "-l", str(ocr_sayfa), "-png", yol, os.path.join(d, "s")],
                           capture_output=True, timeout=90)
        except Exception:
            return metin, False
        parcalar = [_tesseract(os.path.join(d, ad)) for ad in sorted(os.listdir(d)) if ad.endswith(".png")]
    return temizle("\n".join(parcalar)), True
