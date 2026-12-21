"""Sipariş portalı ekleri: ödeme, karne, uyarı, rapor, puan, tekrar sipariş, adres, hasar fotoğrafı, şifre sıfırlama."""
import io
import time


def _kur(V, ana, durum="uretimde"):
    """Müşteri + onaylı proje + kabul eden firma (100 adet x 12,5) + 1 gönderim + 1 açık hasar sorunu."""
    s = time.time()
    with V.baglan() as c:
        mid = c.execute("insert into musteri(unvan, ad, soyad, eposta, telefon, adres, sifre, kvkk_zaman, kvkk_surum, olusturma) "
                        "values ('Alıcı AŞ','Ayşe','Kaya','ayse@example.com','05321234567','Ankara merkez',?,1,'x',1)",
                        (ana._hash("musteri-sifre-1"),)).lastrowid
        pid = c.execute("insert into proje(sahip_tur, sahip_id, baslik, aciklama, durum, teklif_tutar, teklif_maliyet, karar, karar_tarih, "
                        "olusturma, guncelleme, gonderim, teslim_adres) values ('musteri',?,'Conta','Conta işi açıklaması',?,2000,1250,'onay',?,1,1,?,'Depo 3')",
                        (mid, durum, s, s)).lastrowid
        V.kod_ver(c, pid)
        kid = c.execute("insert into kalem(proje_id, ad, miktar, birim) values (?,'EPDM conta',100,'adet')", (pid,)).lastrowid
        did = c.execute("insert into davet(proje_id, firma_anahtar, firma_ad, durum, olusturma) values (?,'kaucuk conta','Kauçuk Conta','kabul',1)",
                        (pid,)).lastrowid
        c.execute("insert into davet_kalem(davet_id, kalem_id, adet, birim_fiyat, teslim, atanan) values (?,?,100,12.5,'2026-01-01',100)", (did, kid))
        sid = c.execute("insert into sevkiyat(proje_id, davet_id, kalem_id, adet, gonderim, yer) values (?,?,?,100,?, 'ostime')",
                        (pid, did, kid, s - 5 * 86400)).lastrowid
        tid = c.execute("insert into teslim_sorun(sevkiyat_id, tur, adet, metin, olusturma) values (?,'hasarli',20,'kırık',?)",
                        (sid, s - 3 * 86400)).lastrowid
    return {"mid": mid, "pid": pid, "did": did, "sid": sid, "tid": tid}


def _musteri(istemci_yap, sifre="musteri-sifre-1"):
    m = istemci_yap()
    r = m.post("/api/portal/giris", data={"tur": "musteri", "kimlik": "ayse@example.com", "sifre": sifre})
    assert r.status_code == 200, r.text
    return m


def test_odeme_takibi(V, ana, panel, firmalar):
    x = _kur(V, ana)
    o = panel.get(f"/api/panel/proje/{x['pid']}/odeme").json()
    assert o["musteri"]["alinacak"] == 2000 and o["firma_borc"] == 1250 and o["ostim_pay"] == 750
    r = panel.post(f"/api/panel/proje/{x['pid']}/odeme", data={"tur": "musteri", "tutar": "1500", "tarih": "2026-12-10"})
    assert r.status_code == 200, r.text
    o = panel.post(f"/api/panel/proje/{x['pid']}/odeme", data={"tur": "firma", "davet_id": x["did"], "tutar": "1000"}).json()
    assert o["musteri"]["kalan"] == 500 and o["firmalar"][0]["kalan"] == 250 and o["kasada"] == 500
    assert panel.post(f"/api/panel/proje/{x['pid']}/odeme", data={"tur": "firma", "davet_id": 999, "tutar": "5"}).status_code == 400
    t = panel.get("/api/panel/odemeler").json()["toplam"]
    assert t["alinan"] == 1500 and t["firma_odenen"] == 1000
    oid = o["satirlar"][0]["id"]
    assert panel.post(f"/api/panel/odeme/{oid}/sil").json()["musteri"]["alinan"] == 0


def test_karne_rapor_uyari(V, ana, panel, firmalar, monkeypatch):
    x = _kur(V, ana)
    k = {f["anahtar"]: f for f in panel.get("/api/panel/firma-karne").json()["firmalar"]}["kaucuk conta"]
    assert k["geciken"] == 1 and k["sorun_adet"] == 20 and k["hasarli"] == 20
    r = panel.get("/api/panel/rapor/ay").json()
    assert r["onaylanan"] == 1 and r["ciro"] == 2000 and r["ostim_pay"] == 750
    csv = panel.get("/api/panel/rapor/ay?bicim=csv")
    assert csv.status_code == 200 and "Ciro" in csv.content.decode("utf-8-sig")
    import sp_bildirim as B
    import sp_ek
    giden = []
    monkeypatch.setattr(B, "bildir", lambda *a, **kw: giden.append(a[2]))
    monkeypatch.setattr(B, "wa_bildir", lambda m: True)
    monkeypatch.setattr(sp_ek, "datetime", type("D", (), {"now": staticmethod(lambda: __import__("datetime").datetime(2026, 12, 15, 10)),
                                                          "fromtimestamp": __import__("datetime").datetime.fromtimestamp}))
    sp_ek.tara()
    assert any("Bekleyen ürün" in g for g in giden) and any("Karar bekleyen" in g for g in giden)
    n = len(giden)
    sp_ek.tara()
    assert len(giden) == n                                # aynı uyarı tekrar gitmez


def test_musteri_puan_tekrar_adres_foto(V, ana, panel, firmalar, istemci_yap):
    x = _kur(V, ana, durum="tamamlandi")
    m = _musteri(istemci_yap)
    ek = m.get(f"/api/portal/talep/{x['pid']}/ek").json()
    assert ek["puanlanabilir"] and ek["teslim_adres"] == "Depo 3"
    assert m.post(f"/api/portal/talep/{x['pid']}/puan", data={"puan": "4", "yorum": "iyi"}).status_code == 200
    assert m.post(f"/api/portal/talep/{x['pid']}/puan", data={"puan": "5"}).status_code == 409
    yeni = m.post(f"/api/portal/talep/{x['pid']}/tekrar").json()["id"]
    with V.baglan() as c:
        p = c.execute("select durum, teslim_adres from proje where id=?", (yeni,)).fetchone()
        assert p["durum"] == "taslak" and p["teslim_adres"] == "Depo 3"
        assert c.execute("select count(*) from kalem where proje_id=?", (yeni,)).fetchone()[0] == 1
    assert m.post(f"/api/portal/talep/{yeni}/adres", data={"adres": "Fabrika kapısı"}).status_code == 200
    # hasar fotoğrafı
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(b, "PNG")
    r = m.post(f"/api/portal/teslim-sorun/{x['tid']}/foto", files={"dosya": ("h.png", b.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    assert m.get(f"/api/portal/sorun-foto/{fid}?kucuk=1").headers["content-type"] == "image/jpeg"
    assert panel.get(f"/api/panel/sorun-foto/{fid}").status_code == 200
    d = panel.get(f"/api/panel/proje/{x['pid']}").json()
    assert d["teslim_adres"] == "Depo 3"


def test_musteri_sifre_sifirla(V, ana, panel, istemci_yap):
    _kur(V, ana)
    mid = panel.get("/api/panel/musteriler?q=ayse").json()["musteriler"][0]["id"]
    gecici = panel.post(f"/api/panel/musteri/{mid}/sifirla").json()["gecici_sifre"]
    m = _musteri(istemci_yap, gecici)
    assert m.get("/api/portal/talepler").status_code == 403          # önce şifre değişmeli
    assert m.post("/api/portal/sifre", data={"eski": gecici, "yeni": "yeni-sifre-789"}).status_code == 200
    assert m.get("/api/portal/talepler").status_code == 200


def test_cep_dogrula_ve_whatsapp_numarasi(V, ana):
    import sp_bildirim as B
    import sp_yetki as Y
    assert B._cep("0312 354 00 00") == "" and B._cep("0532 123 45 67")
    assert Y.cep_dogrula("0532 123 45 67")
    import pytest
    with pytest.raises(Exception):
        Y.cep_dogrula("0312 354 00 00")


def test_havale_bildirimi(V, ana, panel, istemci_yap, firmalar):
    x = _kur(V, ana)
    pid = x["pid"]
    m = _musteri(istemci_yap)
    assert panel.post("/api/panel/sp-ayar", data={"iban": "TR00 0000"}).status_code == 400
    # example IBAN from the ISO 13616 registry
    r = panel.post("/api/panel/sp-ayar", data={"iban": "TR33 0006 1005 1978 6457 8413 26", "hesap_ad": "Deneme", "pesinat": "30"})
    assert r.status_code == 200 and r.json()["havale"]["iban"].startswith("TR33")
    o = m.get(f"/api/portal/talep/{pid}/odeme").json()
    assert o["alinacak"] == 2000 and o["pesinat_kalan"] == 600 and o["hesap"]["ad"] == "Deneme"
    assert "firmalar" not in o and "ostim_pay" not in o and "firma_borc" not in o
    # without a receipt, then with one
    assert m.post(f"/api/portal/talep/{pid}/odeme", data={"tutar": "600"}).status_code == 200
    r = m.post(f"/api/portal/talep/{pid}/odeme", data={"tutar": "400"}, files={"dekont": ("d.pdf", b"%PDF-1.4 deneme dekont icerigi", "application/pdf")})
    assert r.status_code == 200, r.text
    b2, b1 = r.json()["bildirimler"]
    assert b2["dekont"] and not b1["dekont"] and r.json()["alinan"] == 0
    assert m.get(f"/api/portal/dekont/{b2['id']}").status_code == 200 and panel.get(f"/api/panel/dekont/{b2['id']}").status_code == 200
    assert istemci_yap().get(f"/api/portal/dekont/{b2['id']}").status_code == 401
    assert m.post(f"/api/portal/talep/{pid}/odeme", data={"tutar": "1"}, files={"dekont": ("x.exe", b"MZ000000000000000000", "a/b")}).status_code == 415
    assert panel.get("/api/panel/odemeler").json()["projeler"][0]["bekleyen_bildirim"] == 2
    o = panel.post(f"/api/panel/odeme-bildirim/{b1['id']}", data={"karar": "onay"}).json()
    assert o["musteri"]["alinan"] == 600
    assert panel.post(f"/api/panel/odeme-bildirim/{b1['id']}", data={"karar": "onay"}).status_code == 409
    assert panel.post(f"/api/panel/odeme-bildirim/{b2['id']}", data={"karar": "ret"}).status_code == 400
    assert panel.post(f"/api/panel/odeme-bildirim/{b2['id']}", data={"karar": "ret", "neden": "Hesapta yok"}).status_code == 200
    o = m.get(f"/api/portal/talep/{pid}/odeme").json()
    assert o["alinan"] == 600 and o["pesinat_kalan"] == 0 and o["bildirimler"][0]["neden"] == "Hesapta yok"
    # removing the approved payment puts the notice back in the queue
    oid = panel.get(f"/api/panel/proje/{pid}/odeme").json()["satirlar"][0]["id"]
    o = panel.post(f"/api/panel/odeme/{oid}/sil").json()
    assert o["musteri"]["alinan"] == 0 and [b["durum"] for b in o["bildirimler"]] == ["ret", "bekliyor"]
