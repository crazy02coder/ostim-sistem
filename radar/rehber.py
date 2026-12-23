"""OSTİM firma rehberi: ostim.org.tr sektör sayfalarındaki firmalar.

ostim.org.tr küme siteleriyle aynı altyapıda: /sektorler/<ad> sayfalarında firma
kartları (ad, telefon, e-posta, logo). 'Tüm X firmaları' grup sayfaları atlanır;
alt sektörler tek tek gezilir. robots.txt sadece /admin, /portal, /auth'u kapatıyor.

Çalıştırma:  python radar/rehber.py        (haftada bir yeter)
"""
import time

import ag
import ostim_cms as cms

SITE = "https://www.ostim.org.tr"


def db():
    c = ag.baglan()
    c.executescript("""
    create table if not exists rehber_firma(url text primary key, ad text, telefon text, eposta text, logo text, alindi real);
    create table if not exists rehber_sektor(sektor text, url text, primary key(sektor, url));  -- sektor: sektör sayfası adresi
    create table if not exists sektorler(url text primary key, ad text, grup text, firma_sayisi int, alindi real);
    """)
    return c


def sektor_firmalari(url: str, dur=None) -> list[dict]:
    firmalar, sayfa = {}, 1
    while sayfa <= 30:
        if dur and dur():
            break
        _, h = ag.getir(f"{url}?page={sayfa}" if sayfa > 1 else url)
        once = len(firmalar)
        for k in cms.kartlar(h, SITE):
            firmalar.setdefault(k["url"], k)
        if len(firmalar) == once or not cms.sonraki_sayfa_var(h, sayfa):
            break
        sayfa += 1
    return list(firmalar.values())


def calis(log=print, dur=None) -> str:
    c = db()
    _, h = ag.getir(SITE + "/firma-urunler")
    liste = cms.sektorler(h, SITE)
    if not liste:
        raise RuntimeError("sektör listesi bulunamadı (sayfa yapısı değişmiş olabilir)")
    log(f"{len(liste)} sektör bulundu")
    biten, firma_say = 0, set()
    for i, sk in enumerate(liste, 1):
        if dur and dur():
            log("durduruldu")
            break
        try:
            firmalar = sektor_firmalari(sk["url"], dur)
        except Exception as e:   # bir sektör düşerse diğerleri devam
            log(f"  {sk['ad']}: hata {e!r}"[:160])
            continue
        eski = c.execute("select count(*) from rehber_sektor where sektor=?", (sk["url"],)).fetchone()[0]
        # The sector list prints its own count; a big unexplained drop means the page changed, so old records stay
        if eski and len(firmalar) < eski * 0.5 and (sk.get("sayi") is None or len(firmalar) < sk["sayi"] * 0.5):
            log(f"  {sk['ad']}: {len(firmalar)} firma geldi, kayıtlı {eski}; eski veri korunuyor")
            continue
        simdi = time.time()
        for f in firmalar:
            c.execute("""insert into rehber_firma values (?,?,?,?,?,?)
                         on conflict(url) do update set ad=excluded.ad, telefon=excluded.telefon,
                         eposta=excluded.eposta, logo=excluded.logo, alindi=excluded.alindi""",
                      (f["url"], f["ad"], f["telefon"], f["eposta"], f["logo"], simdi))
            firma_say.add(f["url"])
        c.execute("delete from rehber_sektor where sektor=?", (sk["url"],))
        c.executemany("insert or ignore into rehber_sektor values (?,?)", [(sk["url"], f["url"]) for f in firmalar])
        c.execute("insert or replace into sektorler values (?,?,?,?,?)", (sk["url"], sk["ad"], sk["grup"], len(firmalar), simdi))
        c.commit()
        biten += 1
        if i % 20 == 0:
            log(f"{i}/{len(liste)} sektör, {len(firma_say)} firma")
    toplam = c.execute("select count(*) from rehber_firma").fetchone()[0]
    ozet = f"{biten}/{len(liste)} sektör tarandı, bu turda {len(firma_say)} firma, rehberde toplam {toplam}"
    log(ozet)
    return ozet


if __name__ == "__main__":
    calis()
