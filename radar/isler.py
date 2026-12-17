"""İş zamanlayıcı: veri çekme işleri API servisinin içinde, sırayla çalışır.

Cron gerekmez. Her işin aralığı, açık/kapalı durumu ve son çalışmaları SQLite'ta
tutulur; panelden 'şimdi çalıştır', 'durdur', aralık değiştir yapılır. Aynı anda tek
iş çalışır (sitelere yük bindirmemek için). Birden çok süreç açılırsa dosya kilidi
sayesinde zamanlayıcıyı yalnız biri çalıştırır. OSTIM_ISLER=0 ise hiç başlamaz.
"""
import fcntl
import json
import os
import threading
import time
import traceback

import ag


class Is:
    def __init__(self, kod, ad, aciklama, aralik_dk, fn, ilk_dk=5, kaynak=""):
        self.kod, self.ad, self.aciklama, self.aralik_dk, self.fn, self.ilk_dk, self.kaynak = \
            kod, ad, aciklama, aralik_dk, fn, ilk_dk, kaynak


ISLER: dict[str, Is] = {}
_uyan = threading.Event()
_kilit_dosya = None
CALISAN = None          # şu an çalışan işin bağlamı
BASLADI = False


class Baglam:
    def __init__(self, kod):
        self.kod, self.basla, self.satirlar, self._dur = kod, time.time(), [], threading.Event()

    def log(self, *parca):
        self.satirlar.append(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in parca))
        if len(self.satirlar) > 500:
            del self.satirlar[:100]

    def durdu(self) -> bool:
        return self._dur.is_set()


def ekle(i: Is):
    ISLER[i.kod] = i


def db():
    c = ag.baglan()
    c.executescript("""
    create table if not exists is_ayar(kod text primary key, aktif int default 1, aralik_dk int, sonraki real);
    create table if not exists is_kayit(id integer primary key autoincrement, kod text, basla real, bitis real,
                                        durum text, ozet text, log text);
    create index if not exists is_kayit_kod on is_kayit(kod, basla);
    """)
    return c


def _ayarlari_hazirla():
    with db() as c:
        simdi = time.time()
        for i in ISLER.values():
            if not c.execute("select 1 from is_ayar where kod=?", (i.kod,)).fetchone():
                c.execute("insert into is_ayar values (?,?,?,?)", (i.kod, 1, i.aralik_dk, simdi + i.ilk_dk * 60))


def baslat():
    """Uygulama açılışında çağrılır. Kilidi alan süreç zamanlayıcıyı çalıştırır."""
    global _kilit_dosya, BASLADI
    if BASLADI or os.environ.get("OSTIM_ISLER", "1") == "0":
        return
    ag.VERI.mkdir(parents=True, exist_ok=True)
    try:
        with ag.baglan() as c:
            c.execute("pragma journal_mode=wal")   # okuma ve yazma birbirini daha az bekler
    except Exception:
        pass
    f = open(ag.VERI / "isler.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return
    _kilit_dosya = f
    _ayarlari_hazirla()
    BASLADI = True
    threading.Thread(target=_dongu, name="ostim-isler", daemon=True).start()


def _dongu():
    while True:
        try:
            with db() as c:
                sira = [r["kod"] for r in c.execute(
                    "select kod from is_ayar where aktif=1 and sonraki<=? order by sonraki", (time.time(),))]
            for kod in sira:
                if kod in ISLER:
                    _calistir(ISLER[kod])
        except Exception:
            traceback.print_exc()
        _uyan.wait(20)
        _uyan.clear()


def _calistir(i: Is):
    global CALISAN
    ctx = Baglam(i.kod)
    CALISAN = ctx
    durum, ozet = "tamam", ""
    try:
        sonuc = i.fn(ctx)
        ozet = sonuc if isinstance(sonuc, str) else json.dumps(sonuc, ensure_ascii=False)
        if ctx.durdu():
            durum = "durduruldu"
    except Exception as e:
        durum, ozet = "hata", f"{type(e).__name__}: {e}"[:300]
        ctx.log(traceback.format_exc()[-1200:])
    finally:
        CALISAN = None
        bitis = time.time()
        with db() as c:
            aralik = (c.execute("select aralik_dk from is_ayar where kod=?", (i.kod,)).fetchone() or [i.aralik_dk])[0]
            c.execute("insert into is_kayit(kod,basla,bitis,durum,ozet,log) values (?,?,?,?,?,?)",
                      (i.kod, ctx.basla, bitis, durum, ozet, "\n".join(ctx.satirlar[-300:])))
            # hata olursa bir saat sonra tekrar dene; yoksa normal aralık
            sonraki = bitis + (min(60, aralik) if durum == "hata" else aralik) * 60
            c.execute("update is_ayar set sonraki=? where kod=?", (sonraki, i.kod))


def simdi_calistir(kod: str):
    if kod not in ISLER:
        raise KeyError(kod)
    with db() as c:
        c.execute("update is_ayar set sonraki=0, aktif=1 where kod=?", (kod,))
    _uyan.set()


def durdur(kod: str) -> bool:
    ctx = CALISAN
    if ctx and ctx.kod == kod:
        ctx._dur.set()
        return True
    return False


def ayarla(kod: str, aktif=None, aralik_dk=None):
    if kod not in ISLER:
        raise KeyError(kod)
    with db() as c:
        if aktif is not None:
            c.execute("update is_ayar set aktif=? where kod=?", (1 if aktif else 0, kod))
        if aralik_dk:
            son = c.execute("select max(bitis) from is_kayit where kod=?", (kod,)).fetchone()[0]
            sonraki = (son or time.time()) + aralik_dk * 60
            c.execute("update is_ayar set aralik_dk=?, sonraki=? where kod=?", (aralik_dk, sonraki, kod))
    _uyan.set()


def durum() -> list[dict]:
    with db() as c:
        ayar = {r["kod"]: dict(r) for r in c.execute("select * from is_ayar")}
        out = []
        for i in ISLER.values():
            a = ayar.get(i.kod, {"aktif": 1, "aralik_dk": i.aralik_dk, "sonraki": None})
            son = c.execute("select basla, bitis, durum, ozet from is_kayit where kod=? order by basla desc limit 1",
                            (i.kod,)).fetchone()
            gecmis = [dict(r) for r in c.execute(
                "select durum, basla, bitis from is_kayit where kod=? order by basla desc limit 12", (i.kod,))]
            ctx = CALISAN
            out.append({
                "kod": i.kod, "ad": i.ad, "aciklama": i.aciklama, "kaynak": i.kaynak,
                "aktif": bool(a["aktif"]), "aralik_dk": a["aralik_dk"], "sonraki": a["sonraki"],
                "son": dict(son) if son else None, "gecmis": gecmis,
                "calisiyor": bool(ctx and ctx.kod == i.kod),
                "canli": (ctx.satirlar[-12:] if ctx and ctx.kod == i.kod else []),
                "basladi": ctx.basla if ctx and ctx.kod == i.kod else None,
            })
    return out


def kayitlar(kod: str, n: int = 15) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(
            "select id, durum, basla, bitis, ozet, log from is_kayit where kod=? order by basla desc limit ?", (kod, n))]


def zamanlayici_acik() -> bool:
    return BASLADI
