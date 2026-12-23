"""İş günü ve mesai saati hesabı: hafta sonu, resmî tatil ve dinî bayram sayılmaz.

Arife ve 28 Ekim yarım gündür; müşteri lehine iş günü sayılmaz. Listede olmayan yılların bayramları ve idari izinler
panelden eklenir (ayar: ek_tatil, YYYY-AA-GG).
"""
from datetime import date, datetime, timedelta

import sp_veri as V

SABIT = {(1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 28), (10, 29)}
# (arife, bayramın son günü)
BAYRAM = [("2026-03-19", "2026-03-22"), ("2026-05-26", "2026-05-30"), ("2027-03-08", "2027-03-11"), ("2027-05-15", "2027-05-19"),
          ("2028-02-25", "2028-02-28"), ("2028-05-04", "2028-05-08")]
MESAI = (8, 18)


def tatil_mi(g: date, ek=None) -> bool:
    if g.weekday() >= 5 or (g.month, g.day) in SABIT:
        return True
    s = g.isoformat()
    return any(a <= s <= b for a, b in BAYRAM) or s in (V.ayar().get("ek_tatil") or [] if ek is None else ek)


def is_gunu_ekle(zaman: float, n: int) -> date:
    """Olay gününden sonraki n. iş günü (olay günü sayılmaz)."""
    g, ek = datetime.fromtimestamp(zaman, V.TZ).date(), V.ayar().get("ek_tatil") or []
    while n > 0:
        g += timedelta(days=1)
        if not tatil_mi(g, ek):
            n -= 1
    return g


def is_gunu_say(bas: date, son: date) -> int:
    """bas dâhil, son dâhil iş günü sayısı."""
    ek, n = V.ayar().get("ek_tatil") or [], 0
    while bas <= son:
        n += not tatil_mi(bas, ek)
        bas += timedelta(days=1)
    return n


def mesai_saat(bas: float, son: float) -> float:
    """İki an arasındaki mesai saati (iş günleri 08-18)."""
    a, b = datetime.fromtimestamp(bas, V.TZ), datetime.fromtimestamp(son, V.TZ)
    ek, top, g = V.ayar().get("ek_tatil") or [], 0.0, a.date()
    while g <= b.date() and (g - a.date()).days < 60:
        if not tatil_mi(g, ek):
            x = max(a, datetime(g.year, g.month, g.day, MESAI[0], tzinfo=V.TZ))
            y = min(b, datetime(g.year, g.month, g.day, MESAI[1], tzinfo=V.TZ))
            top += max((y - x).total_seconds(), 0)
        g += timedelta(days=1)
    return top / 3600


def itiraz(s: dict) -> dict | None:
    """Teslim alınan gönderim için itiraz süresi: {son, kalan, acik}. Süre kapalıysa (0) ya da teslim yoksa None."""
    n = int(V.ayar().get("itiraz_gun") or 0)
    if n <= 0 or not s.get("teslim_z") or (s.get("alinan") or 0) <= 1e-9:
        return None
    son, bugun = is_gunu_ekle(s["teslim_z"], n), V.bugun()
    return {"gun": n, "son": son.isoformat(), "kalan": is_gunu_say(bugun, son) if bugun <= son else 0, "acik": bugun <= son}
