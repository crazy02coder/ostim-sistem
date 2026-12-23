"""OSTİM ve küme sitelerinin haberleri (aynı altyapı, /haberler sayfası).

Her turda sitelerin son haber kartları alınır; yeni olanlar eklenir. Firma adları
haber başlıklarında geçiyorsa panel bunu firmaya bağlar.

Çalıştırma:  python radar/haberler.py
"""
import time

import ag
import kural
import ostim_cms as cms
from kumeler import KUMELER

SITELER = [("ostim", "OSTİM OSB", "https://www.ostim.org.tr")] + [(k, a, s) for k, a, s in KUMELER]


def db():
    c = ag.baglan()
    c.execute("""create table if not exists haberler(url text primary key, kaynak text, baslik text,
                 tarih text, gorsel text, alindi real)""")
    c.execute("create index if not exists haberler_tarih on haberler(tarih)")
    return c


def calis(log=print, dur=None) -> str:
    c = db()
    yeni = 0
    for kod, ad, site in SITELER:
        if dur and dur():
            break
        try:
            _, h = ag.getir(site + kural.yol(site, "haber", "/haberler"))
            kartlar = cms.haberler(h, site)
        except Exception as e:   # bir site düşerse diğerleri devam
            log(f"{kod}: hata {e!r}"[:160])
            continue
        n = 0
        for k in kartlar:
            cur = c.execute("insert or ignore into haberler values (?,?,?,?,?,?)",
                            (k["url"], kod, k["baslik"], k["tarih"], k["gorsel"], time.time()))
            n += cur.rowcount
        c.commit()
        yeni += n
        log(f"{kod}: {len(kartlar)} haber, {n} yeni")
    toplam = c.execute("select count(*) from haberler").fetchone()[0]
    ozet = f"{yeni} yeni haber, toplam {toplam}"
    log(ozet)
    return ozet


if __name__ == "__main__":
    calis()
