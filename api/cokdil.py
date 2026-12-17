"""Çok dilli sohbet: yabancı dildeki soruyu Türkçeye çevirir, Türkçe cevabı kullanıcının diline geri çevirir.

Çeviri sunucudaki ostim-ceviri servisinden (M2M100, 127.0.0.1:8100); anahtarı ~/servis/ceviri/ceviri.env.
Dil algılama py3langid ile, yalnız desteklenen dillerle sınırlı. Kısa ya da belirsiz metin Türkçe sayılır.
Çeviri olmazsa None döner; sohbet Türkçe devam eder (tek kaynağa bağımlılık yok).
"""
import json
import os
import re
import urllib.request
from pathlib import Path

# kod: (kendi dilindeki adı, tarayıcı dil kodu)
DILLER = {
    "tr": ("Türkçe", "tr-TR"), "en": ("English", "en-US"), "de": ("Deutsch", "de-DE"), "fr": ("Français", "fr-FR"),
    "es": ("Español", "es-ES"), "it": ("Italiano", "it-IT"), "pt": ("Português", "pt-PT"), "ru": ("Русский", "ru-RU"),
    "ar": ("العربية", "ar-SA"), "ja": ("日本語", "ja-JP"), "ko": ("한국어", "ko-KR"), "zh": ("中文", "zh-CN"),
    "hi": ("हिन्दी", "hi-IN"), "ur": ("اردو", "ur-PK"), "hr": ("Hrvatski", "hr-HR"), "et": ("Eesti", "et-EE"),
    "bs": ("Bosanski", "bs-BA"),
}
URL = os.environ.get("CEVIRI_IC_URL", "http://127.0.0.1:8100/ceviri")
ENV = Path(os.environ.get("CEVIRI_ENV", Path.home() / "servis" / "ceviri" / "ceviri.env"))
LATIN_DISI = re.compile(r"[Ѐ-ӿ؀-ۿऀ-ॿ぀-ヿ㐀-鿿가-힯]")
_tanici = None


def _anahtar() -> str:
    try:
        for satir in ENV.read_text().splitlines():
            if satir.startswith("CEVIRI_ANAHTAR="):
                return satir.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def tespit(metin: str) -> str:
    """Metnin dil kodu; emin olunamazsa 'tr'."""
    global _tanici
    t = (metin or "").strip()
    if len(t) < 2:
        return "tr"
    try:
        if _tanici is None:
            from py3langid.langid import MODEL_FILE, LanguageIdentifier
            _tanici = LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)
            _tanici.set_languages(list(DILLER))
        dil, guven = _tanici.classify(t)
    except Exception as e:
        print("dil tespiti:", type(e).__name__, e)
        return "tr"
    if dil == "tr":
        return "tr"
    if LATIN_DISI.search(t):                       # Kiril, Arap, Çince vb. yazıda yanılma payı düşük
        return dil if guven >= 0.5 else "tr"
    if re.search(r"[ğışĞİŞ]", t) or len(t.split()) < 3:   # Türkçe harf ya da çok kısa: Türkçe say
        return "tr"
    return dil if guven >= 0.85 else "tr"


def sec(istenen: str, metin: str) -> tuple[str, str]:
    """(sorunun dili, cevabın dili). Soru dili metinden algılanır; cevap dili kullanıcının seçtiği dil
    (Türkçe dışı seçtiyse), yoksa sorunun dili."""
    soru = tespit(metin) if metin else "tr"
    istenen = (istenen or "").strip().lower()
    return soru, (istenen if istenen in DILLER and istenen != "tr" else soru)


def cevir(metin: str, kaynak: str, hedef: str) -> str | None:
    if not metin.strip() or kaynak == hedef:
        return metin
    anahtar = _anahtar()
    if not anahtar:
        return None
    istek = urllib.request.Request(URL, data=json.dumps({"metin": metin[:10000], "kaynak": kaynak, "hedef": hedef}).encode(),
                                   headers={"Content-Type": "application/json", "X-Api-Key": anahtar})
    try:
        with urllib.request.urlopen(istek, timeout=30) as r:
            return (json.loads(r.read()).get("ceviri") or "").strip() or None
    except Exception as e:
        print("çeviri:", type(e).__name__, e)
        return None


# ---------------- firma adlarını çeviriden korumak ----------------
# M2M100 "Örnek Makina" gibi adları da çeviriyor; adlar çeviriden önce ZXQ1, ZXQ2 … ile saklanır (denemede 17 dilde
# bozulmadan kalan biçim) ve sonra geri konur.
_YASAL = re.compile(r"\s+(?:San\.?|Sanayi|Tic\.?|Ticaret|Ltd\.?|Limited|A\.\s?Ş\.?|AŞ|Şti\.?|Anonim|İth\.?|İhr\.?|Paz\.?)(?=[\s,.]|$).*$", re.I)


def ad_adaylari(adlar) -> list[str]:
    """Firma adları ve hukuki eki atılmış kısa halleri ('Örnek Makina San. Tic. Ltd. Şti.' → 'Örnek Makina'), uzundan kısaya."""
    out = set()
    for a in adlar:
        a = (a or "").strip()
        if len(a) < 4:
            continue
        if len(a.split()) >= 2:          # tek kelimelik ad ('Enerji') sıradan kelimeyi de saklamasın
            out.add(a)
        kok = _YASAL.sub("", a).strip(" ,.")
        if kok != a and len(kok.split()) >= 2:
            out.add(kok)
    return sorted(out, key=len, reverse=True)


def cevir_koruyarak(metin: str, kaynak: str, hedef: str, adaylar=()) -> str | None:
    saklanan = []
    for a in adaylar:
        if a in metin:
            saklanan.append(a)
            metin = metin.replace(a, f"ZXQ{len(saklanan)}")
    c = cevir(metin, kaynak, hedef)
    if not c:
        return None

    def geri(m):
        i = int(m.group(1))
        return saklanan[i - 1] if 0 < i <= len(saklanan) else m.group(0)
    return re.sub(r"ZXQ\s?(\d+)", geri, c, flags=re.I)
