"""Sipariş portalı: davet edilen firma süresinde cevap vermezse sıradaki uygun firmaya geçiş.

Süre mesai saatiyle sayılır (sp_takvim). Sıra, projenin öneri listesidir; daha önce davet edilmiş, hesabı olmayan ve
projenin sahibi olan firmalar atlanır. Varsayılan: OSTİM'e sorar. Ayardan otomatik açılabilir. İlk firmanın daveti
açık kalır; geç de olsa cevap verebilir.
"""
import json
import sys
import traceback

from fastapi import APIRouter, Depends, Form, HTTPException

import sp_bildirim as B
import sp_is as I
import sp_takvim as T
import sp_veri as V
import sp_yetki as Y

router = APIRouter()
_O = [Depends(Y.origin_denetle)]


def _sessiz(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        traceback.print_exc()


def siradaki(c, pr: dict) -> dict | None:
    """Öneri listesinde bu projeye hiç davet edilmemiş, portal hesabı açık ilk firma."""
    oneriler = I.ai_json(pr).get("oneriler")
    if not isinstance(oneriler, list) or not oneriler:
        return None
    once = {r[0] for r in c.execute("select firma_anahtar from davet where proje_id=?", (pr["id"],))}
    F = V.M._index()
    for o in I.oneri_tazele(c, pr, oneriler):
        if o.get("hesap_var") and o.get("anahtar") not in once and o.get("anahtar") in F:
            return {"anahtar": o["anahtar"], "ad": F[o["anahtar"]]["ad"]}
    return None


def _davet(did: int, anahtar: str, eden: str) -> str:
    """Sıradaki firmayı davet eder; firma adını döner."""
    F = V.M._index()
    with I.yaz() as c:
        d = I.davet_satir(c, did)
        if not d:
            raise I.bulunamadi()
        pr = I.proje_al(c, d["proje_id"])
        eklenen = I.davet_et(c, pr, F, json.dumps([anahtar]), "", d["notu"], eden)
        c.execute("insert into davet_sira(davet_id, durum, yeni_anahtar, yeni_ad, karar_veren, zaman) values (?,'gecildi',?,?,?,?) "
                  "on conflict(davet_id) do update set durum='gecildi', yeni_anahtar=excluded.yeni_anahtar, yeni_ad=excluded.yeni_ad, "
                  "karar_veren=excluded.karar_veren, zaman=excluded.zaman", (did, anahtar, F[anahtar]["ad"], eden, V.simdi()))
    if eklenen:
        _sessiz(sys.modules["siparis"]._davet_haberi, pr["id"], eklenen, F)
    _sessiz(B.yenile_proje, pr["id"], "davet")
    return F[anahtar]["ad"]


def panel_listesi(c, pr: dict) -> list[dict]:
    """Panelde karar bekleyen geçişler."""
    if pr["durum"] not in V.CEVAP_ACIK_DURUM:
        return []
    ls = [dict(r) for r in c.execute("select s.davet_id, d.firma_ad, s.zaman from davet_sira s join davet d on d.id=s.davet_id "
                                     "where d.proje_id=? and s.durum='oneri' and d.durum in ('bekliyor','suresi_doldu')", (pr["id"],))]
    if not ls:
        return []
    y = siradaki(c, pr)
    return [{**x, "yeni": y} for x in ls]


def tara() -> None:
    a = V.ayar()
    saat, simdi = float(a.get("sira_saat") or 0), V.simdi()
    if saat <= 0:
        return
    with I.yaz() as c:        # first run: invitations sent before this feature are left alone
        if c.execute("insert or ignore into uyari_izi(anahtar, olusturma) values ('sira:basladi',?)", (simdi,)).rowcount == 1:
            c.execute("insert or ignore into davet_sira(davet_id, durum, zaman) select id, 'bekle', ? from davet where durum='bekliyor'", (simdi,))
    with V.baglan() as c:
        ls = [dict(r) for r in c.execute(
            "select d.id, d.proje_id, d.firma_ad, coalesce(d.davet_z, d.olusturma) z from davet d join proje p on p.id=d.proje_id "
            "where d.durum='bekliyor' and p.durum='firmalara_soruldu' and not exists (select 1 from davet_sira s where s.davet_id=d.id)")]
    for d in ls:
        if T.mesai_saat(d["z"], simdi) < saat:
            continue
        try:
            _gecis(d, bool(a.get("sira_oto")), saat)
        except Exception:
            traceback.print_exc()


def _gecis(d: dict, oto: bool, saat: float) -> None:
    with V.baglan() as c:
        pr = I.proje_al(c, d["proje_id"])
        yeter = I.pay_ozet(I.pay_yukle(c, pr["id"]))["karsilanabilir"]
        y = None if yeter else siradaki(c, pr)
        if not (oto and y):
            c.execute("insert or ignore into davet_sira(davet_id, durum, zaman) values (?,?,?)",
                      (d["id"], "gerekmez" if yeter else "oneri" if y else "yok", V.simdi()))
    if yeter:
        return
    ad, link = f"{pr['kod']} {pr['baslik']}", f"#projeler?id={pr['id']}&s=konsorsiyum"
    sure = f"{V.sayi_tr(saat)} mesai saatidir"
    if y and oto:
        _davet(d["id"], y["anahtar"], "Otomatik")
        baslik, metin = "Sıradaki firmaya geçildi", f"{ad}. {d['firma_ad']} {sure} cevap vermedi; {y['ad']} davet edildi."
    elif y:
        baslik, metin = "Sıradaki firmaya geçilsin mi?", f"{ad}. {d['firma_ad']} {sure} cevap vermedi. Sırada {y['ad']} var."
    else:
        baslik, metin = "Cevap gelmedi, sırada firma yok", f"{ad}. {d['firma_ad']} {sure} cevap vermedi. Listeden yeni firma ekle."
    _sessiz(B.bildir, "ostim", "sure", baslik, metin, pr["id"], link)
    _sessiz(B.wa_bildir, f"{baslik}\n{metin}")
    _sessiz(B.yenile_proje, pr["id"], "davet")


if tara not in B.EK_TARAMA:
    B.EK_TARAMA.append(tara)


@router.post("/api/panel/davet/{did}/siradaki", dependencies=_O)
def panel_siradaki(did: int, islem: str = Form(""), u: dict = Depends(Y.panel)):
    """islem: davet (sıradaki firmayı davet et) | bekle (bu firmayı beklemeye devam et)"""
    if islem == "bekle":
        with I.yaz() as c:
            if c.execute("update davet_sira set durum='bekle', karar_veren=?, zaman=? where davet_id=? and durum='oneri'",
                         (u["ad"], V.simdi(), did)).rowcount != 1:
                raise I.bulunamadi()
        return {"tamam": True}
    if islem != "davet":
        raise HTTPException(400, "Geçersiz işlem.")
    with V.baglan() as c:
        d = I.davet_satir(c, did)
        if not d or not c.execute("select 1 from davet_sira where davet_id=? and durum='oneri'", (did,)).fetchone():
            raise I.bulunamadi()
        y = siradaki(c, I.proje_al(c, d["proje_id"]))
    if not y:
        raise HTTPException(409, "Sırada uygun firma kalmadı. Listeden elle firma ekle.")
    return {"firma_ad": _davet(did, y["anahtar"], u["ad"])}
