"""Anlam araması dizinlerini üretir (data/vektor/). Uzun sürer; düşük öncelikle çalıştırılır:

    sudo systemd-run --unit=ostim-vektor-kur --nice=19 -p CPUQuota=300% -p User=ubuntu \\
        --working-directory=/home/ubuntu/ostim/api /home/ubuntu/ostim/.venv/bin/python vektor_kur.py

Önce firmalar (birkaç dakika), sonra site arşivi sayfaları (sayfa başına bir vektör: başlık + metnin başı).
Sayfa dizini her 2000 sayfada diske yazılır; yarıda kalırsa kaldığı yerden devam eder. Arşive sonradan eklenen
sayfalar için yeniden çalıştırmak yeter (yalnız yeniler işlenir). Veritabanlarına yalnız okumak için bağlanır.
"""
import json
import os
import sqlite3
import sys
import time

import numpy as np

os.environ.setdefault("OSTIM_VEKTOR_IS", "3")
sys.argv = sys.argv[:1]
import main as M  # noqa: E402
import vektor as VK  # noqa: E402

PARTI = 32
KAYIT = 2000


def _gom(metinler):
    v = VK.gom(metinler, "belge")
    if v is None:
        raise SystemExit("vektör modeli yüklenemedi; dizin yazılmadı")
    return v


def _yaz(ad: str, v: np.ndarray, k, kimlik: str):
    VK.VDIR.mkdir(parents=True, exist_ok=True)
    gv, gk = VK.VDIR / f".{ad}.npy", VK.VDIR / f".{kimlik}"
    np.save(gv, v.astype(np.float16))
    if kimlik.endswith(".json"):
        gk.write_text(json.dumps(k, ensure_ascii=False))
    else:
        np.save(gk, np.asarray(k, dtype=np.int64))
    os.replace(gv, VK.VDIR / f"{ad}.npy")
    os.replace(gk, VK.VDIR / kimlik)


def firmalar():
    F = M._index()
    anahtar = list(F)
    t = time.time()
    parca = []
    for i in range(0, len(anahtar), PARTI):
        parca.append(_gom([VK.firma_metni(F[a]) for a in anahtar[i:i + PARTI]]))
    _yaz("firma", np.vstack(parca), anahtar, "firma.json")
    print(f"firma: {len(anahtar)} firma, {time.time() - t:.0f} sn", flush=True)


def sayfalar():
    yol = VK.VDIR / "sayfa.npy"
    eski_v, eski_k = (np.load(yol), np.load(VK.VDIR / "sayfa_id.npy")) if yol.exists() else (None, None)
    bitmis = set(eski_k.tolist()) if eski_k is not None else set()
    c = sqlite3.connect(f"{(M.ROOT / 'data' / 'site.db').resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    idler = [r[0] for r in c.execute("select id from sayfa where length(metin) > 80 order by id") if r[0] not in bitmis]
    print(f"sayfa: {len(idler)} yeni sayfa işlenecek ({len(bitmis)} hazır)", flush=True)
    v_liste = [eski_v] if eski_v is not None else []
    k_liste = eski_k.tolist() if eski_k is not None else []
    yeni_v, t, son = [], time.time(), len(k_liste)
    for i in range(0, len(idler), PARTI):
        grup = idler[i:i + PARTI]
        ph = ",".join("?" * len(grup))
        satir = {r[0]: f"{r[1] or ''}. {(r[2] or '')[:1200]}" for r in
                 c.execute(f"select id, baslik, metin from sayfa where id in ({ph})", grup)}
        grup = [g for g in grup if g in satir]
        if not grup:
            continue
        yeni_v.append(_gom([satir[g] for g in grup]))
        k_liste += grup
        if len(k_liste) - son >= KAYIT or i + PARTI >= len(idler):
            v_liste += yeni_v
            yeni_v = []
            _yaz("sayfa", np.vstack(v_liste), k_liste, "sayfa_id.npy")
            v_liste = [np.load(yol)]
            son = len(k_liste)
            hiz = (i + PARTI) / max(time.time() - t, 1)
            print(f"sayfa: {len(k_liste)} hazır, {hiz:.1f} sayfa/sn, kalan ~{(len(idler) - i) / max(hiz, .1) / 60:.0f} dk", flush=True)
    c.close()


if __name__ == "__main__":
    VK.kur(M.VERI)
    firmalar()
    sayfalar()
    print("bitti", flush=True)
