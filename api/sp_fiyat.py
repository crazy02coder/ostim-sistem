"""Anında tahmini fiyat: müşterinin girdiği parça bilgisinden (ve varsa 3B dosyadan ölçülen hacim/ölçü) fiyat aralığı.

Şimdilik sistemdeki yapay zekâ (sp_ai.json_any: BahadırAI ya da BahadırLLM Finder) cevaplar. İsteme OSTİM'in
geçmiş tekliflerinden en çok 8 örnek eklenir (yalnız kalem, malzeme, miktar, tutar; müşteri/firma adı yok).
Her tahmin girdi ve cevabıyla fiyat_tahmin tablosuna yazılır: veri biriktikçe gerçek tekliflerle karşılaştırılıp
kendi modelimizi eğitmek için. Tahmin bağlayıcı değildir; kesin fiyatı OSTİM firmaları verir.
"""
from __future__ import annotations

import json
import re
import time
import traceback

from fastapi import APIRouter, Depends, Form, HTTPException

import sp_ai as A
import sp_bildirim as B
import sp_is as I
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]
SAATLIK_SINIR = 30          # bir hesap saatte en çok bu kadar tahmin ister
ORNEK_SAYI = 8

SURECLER = ("Belirsiz", "CNC işleme", "Sac metal", "Döküm", "Plastik enjeksiyon", "3B baskı", "Kaynaklı imalat",
            "Kauçuk/conta", "Elektronik", "Diğer")


def _sayi(v, en_cok: float = 1e9) -> float | None:
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return x if 0 <= x <= en_cok else None


def _sema() -> dict:
    s, n = {"type": "string"}, {"type": "number"}
    alan = {"alt": n, "ust": n, "para_birimi": s, "birim_alt": n, "birim_ust": n, "termin_gun_alt": n,
            "termin_gun_ust": n, "guven": {"type": "string", "enum": ["dusuk", "orta", "yuksek"]},
            "gerekce": s, "varsayimlar": {"type": "array", "items": s}}
    return {"type": "object", "properties": alan, "required": list(alan)}


def _ornekler(c) -> list[dict]:
    """Teklif verilmiş son işler: kalemler ve toplam tutar (isimsiz)."""
    out = []
    for p in c.execute("select id, teklif_tutar, para_birimi, teklif_teslim from proje where teklif_tutar is not null "
                       "order by teklif_tarih desc limit ?", (ORNEK_SAYI,)).fetchall():
        k = [f"{r['ad']} | {r['malzeme'] or '-'} | {r['miktar']:g} {r['birim']}"
             for r in c.execute("select ad, malzeme, miktar, birim from kalem where proje_id=? order by sira", (p["id"],))]
        if k:
            out.append({"kalemler": k[:6], "toplam": p["teklif_tutar"], "para": p["para_birimi"], "teslim": p["teklif_teslim"]})
    return out


def _talep_ozeti(c, pid: int, k: dict) -> dict:
    pr = I.talep_al(c, pid, k)
    kal = [f"{r['ad']} | {r['malzeme'] or '-'} | {r['miktar']:g} {r['birim']} | {r['aciklama'][:200]}"
           for r in c.execute("select ad, malzeme, miktar, birim, aciklama from kalem where proje_id=? order by sira", (pid,))]
    return {"baslik": pr["baslik"], "aciklama": (pr["aciklama"] or "")[:1500], "kalemler": kal[:20]}


@router.post("/api/portal/fiyat-tahmini", dependencies=_O)
def fiyat_tahmini(pid: str = Form(""), parca: str = Form(""), surec: str = Form(""), malzeme: str = Form(""),
                  adet: str = Form("1"), olcu: str = Form(""), hacim_cm3: str = Form(""), alan_cm2: str = Form(""),
                  agirlik_kg: str = Form(""), yuzey: str = Form(""), tolerans: str = Form(""), not_: str = Form("", alias="not"),
                  k: dict = Depends(Y.portal_tam)):
    girdi = {"parca": I.tek_satir(parca)[:200], "surec": I.tek_satir(surec)[:60], "malzeme": I.tek_satir(malzeme)[:80],
             "adet": _sayi(adet, 1e7) or 1, "olcu_mm": I.tek_satir(olcu)[:80], "hacim_cm3": _sayi(hacim_cm3),
             "yuzey_alani_cm2": _sayi(alan_cm2), "agirlik_kg": _sayi(agirlik_kg), "yuzey_islem": I.tek_satir(yuzey)[:80],
             "tolerans": I.tek_satir(tolerans)[:80], "not": I.cok_satir(not_)[:1000]}
    with V.baglan() as c:
        son = c.execute("select count(*) from fiyat_tahmin where kim_tur=? and kim_id=? and olusturma>?",
                        (k["tur"], str(k["id"]), time.time() - 3600)).fetchone()[0]
        if son >= SAATLIK_SINIR:
            raise HTTPException(429, "Bir saatte çok fazla tahmin istendi. Biraz sonra tekrar dene.")
        p = I.tam_sayi(pid) if pid else None
        if p:
            girdi["talep"] = _talep_ozeti(c, p, k)
        if not (girdi["parca"] or girdi["hacim_cm3"] or girdi.get("talep")):
            raise HTTPException(400, "Parçayı kısaca yaz ya da bir 3B dosya aç.")
        ornek = _ornekler(c)
    sistem = ("Sen Ankara OSTİM Organize Sanayi Bölgesi'nde fason üretim fiyatlarını bilen bir maliyet mühendisisin. "
              "Verilen parça için Türkiye piyasasında, bugünkü malzeme ve işçilik fiyatlarıyla GERÇEKÇİ bir toplam fiyat "
              "ARALIĞI ver (alt-üst, KDV hariç, varsayılan TRY). Hesabı malzeme ağırlığı × kilo fiyatı, tahmini tezgâh/işçilik "
              "saati × saat ücreti, kurulum ve yüzey işlemi olarak düşün; adet arttıkça birim fiyat düşer. Bilgi azsa aralığı "
              "geniş tut ve guven='dusuk' de. Ölçü birimi mm, hacim cm³. 'gerekce' 2-3 kısa Türkçe cümle; 'varsayimlar' "
              "en çok 4 kısa madde. OSTİM'in geçmiş teklifleri ölçek için verildi; benzer iş varsa onlara yakın kal.")
    kullanici = ("Parça bilgisi:\n" + json.dumps(girdi, ensure_ascii=False) +
                 "\n\nOSTİM'in geçmiş teklifleri (isimsiz):\n" + json.dumps(ornek, ensure_ascii=False))
    d, model = A.json_any([{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}], _sema(), max_token=900)
    if not d:
        raise HTTPException(503, "Yapay zekâ şu an cevap vermiyor. Biraz sonra tekrar dene.")
    alt, ust = _sayi(d.get("alt"), 1e12), _sayi(d.get("ust"), 1e12)
    if alt is None or ust is None or ust <= 0:
        raise HTTPException(503, "Tahmin üretilemedi. Parçayı biraz daha ayrıntılı yazıp tekrar dene.")
    if alt > ust:
        alt, ust = ust, alt
    cevap = {"alt": round(alt), "ust": round(ust), "para_birimi": (d.get("para_birimi") or "TRY")[:5],
             "birim_alt": round(_sayi(d.get("birim_alt"), 1e12) or alt / girdi["adet"], 2),
             "birim_ust": round(_sayi(d.get("birim_ust"), 1e12) or ust / girdi["adet"], 2),
             "termin_gun_alt": int(_sayi(d.get("termin_gun_alt"), 3650) or 0),
             "termin_gun_ust": int(_sayi(d.get("termin_gun_ust"), 3650) or 0),
             "guven": d.get("guven") if d.get("guven") in ("dusuk", "orta", "yuksek") else "dusuk",
             "gerekce": str(d.get("gerekce") or "")[:600],
             "varsayimlar": [str(x)[:160] for x in (d.get("varsayimlar") or [])][:4]}
    with I.yaz() as c:
        c.execute("insert into fiyat_tahmin(proje_id, kim_tur, kim_id, girdi, cevap, model, olusturma) values (?,?,?,?,?,?,?)",
                  (girdi.get("talep") and p or None, k["tur"], str(k["id"]), json.dumps(girdi, ensure_ascii=False),
                   json.dumps(cevap, ensure_ascii=False), model, time.time()))
    t = re.search(r"\d+(?:[.,]\d+)?", girdi["tolerans"])
    mm = float(t.group().replace(",", ".")) * (0.001 if re.search(r"mikron|micron|[µμ]", girdi["tolerans"], re.I) else 1) if t else 0
    if 0 < mm < 0.01 and girdi.get("talep"):
        try:
            B.bildir("ostim", "kalite", "Çok dar tolerans istendi", f"{girdi['talep']['baslik']}: {girdi['tolerans']}. Bu parçayı OSTİM kendisi incelemeli.",
                     p, f"#projeler?id={p}")
        except Exception:
            traceback.print_exc()
    return {**cevap, "model": model, "not": "Tahmini aralıktır. Kesin fiyatı OSTİM firmaları teklifle verir."}


@router.get("/api/portal/fiyat-secenek")
def fiyat_secenek():
    return {"surecler": SURECLER}
