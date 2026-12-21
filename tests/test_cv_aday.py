"""CV havuzu ve küme adayları: rıza, kişisel bilginin modele gitmemesi, firma görünümü, silme, yetki."""
import numpy as np
import pytest

CV = """AYŞE NUR YILDIZ
CNC Torna Operatörü
Doğum tarihi: 01.02.1990
Adres: Örnek Mah. 12. Sok. No:3 Yenimahalle
Telefon: 0532 111 22 33   E-posta: ayse.yildiz@ornek.example
TC Kimlik No: 12345678901
DENEYİM
Hassas CNC firmasında 5 yıl CNC torna operatörlüğü yaptım. Fanuc kontrol, teknik resim okuma ve kalite ölçümü.
EĞİTİM
Ostim Meslek Lisesi Makine bölümü
"""


@pytest.fixture
def cv(ana, V, firmalar, monkeypatch, tmp_path):
    import cv_havuz as C
    giden = []

    def sor(sistem, soru, sema, token=0):
        giden.append(soru)
        if sema is C.SEMA_OZET:
            return {"meslek": "CNC torna operatörü", "ozet": "Beş yıl CNC.", "beceriler": ["Fanuc", "Teknik resim"], "deneyim_yil": 5, "egitim": "Meslek lisesi"}
        if sema is C.SEMA_FIRMA:
            return {"adaylar": [{"no": 1, "puan": 88, "neden": "Aynı iş", "eksik": ""}]}
        return {"ilanlar": [{"no": 1, "puan": 82, "neden": "CNC ilanı", "eksik": "CAM"}], "firmalar": [{"no": 1, "puan": 70, "neden": "Talaşlı", "eksik": ""}, {"no": 99, "puan": 90, "neden": "", "eksik": ""}],
                "oneriler": ["CAM belgesi ekle"]}
    monkeypatch.setattr(C, "_sor", sor)
    monkeypatch.setattr(C, "_ilanlar", lambda: ([{"url": "https://i.example/1", "baslik": "CNC Operatörü", "firma": "Dış Firma A.Ş.", "aciklama": "CNC"}], np.ones((1, 4), np.float32)))
    monkeypatch.setattr(ana._vektor, "gom", lambda l, tur="sorgu": np.ones((len(l), 4), np.float32) / 2)
    monkeypatch.setattr(ana._vektor, "_yukle", lambda a, k: (np.ones((1, 4), np.float16), ["hassas cnc"]))
    # run the queue inline
    monkeypatch.setattr(C, "_siraya", lambda idler, zorla=False: [C._isle(i, zorla) for i in idler])
    C._HIZ.clear()
    C.giden = giden
    return C


def _yukle(p, metin=CV, riza="1", ad="ayse.txt"):
    return p.post("/api/panel/cv", data={"riza": riza}, files=[("dosyalar", (ad, metin.encode(), "text/plain"))])


def test_cv_akisi(cv, panel, panel_kullanici, istemci_yap, tmp_path):
    assert _yukle(panel, riza="").status_code == 400
    assert _yukle(panel_kullanici).status_code == 403 and panel_kullanici.get("/api/panel/cv").status_code == 403
    assert istemci_yap().get("/api/panel/cv").status_code == 401
    r = _yukle(panel)
    assert r.status_code == 200 and r.json()["yuklenen"] == 1, r.text
    assert "zaten var" in _yukle(panel).json()["sonuc"][0]["hata"]
    x = panel.get("/api/panel/cv").json()["cvler"][0]
    assert x["ad"] == "Ayşe Nur Yıldız" and x["telefon"].startswith("0532") and x["sehir"] == "Yenimahalle"
    assert x["uygun"] == 1 and [e["puan"] for e in x["eslesmeler"]] == [82, 52]   # a firm match without an ad counts for less
    assert x["firmalar"][0] == "Dış Firma A.Ş." and x["oneriler"] == ["CAM belgesi ekle"]
    for g in cv.giden:                      # nothing personal reaches the model
        k = g.lower()
        for iz in ("ayşe", "yıldız", "0532", "ornek.example", "12345678901", "01.02.1990", "örnek mah"):
            assert iz not in k, iz
    d = panel.get(f"/api/panel/cv/{x['id']}/dosya")
    assert d.status_code == 200 and panel_kullanici.get(f"/api/panel/cv/{x['id']}/dosya").status_code == 403
    a = panel.post("/api/panel/cv/ara", data={"firma": "Kayıtsız Ltd", "aranan": "CNC operatörü"}).json()["adaylar"][0]
    assert a["puan"] == 88 and a["ad"] == "Ayşe Nur Yıldız"
    assert panel.post(f"/api/panel/cv/{x['id']}/sil").status_code == 200
    assert panel.get("/api/panel/cv").json()["cvler"] == [] and not list((tmp_path / "cv").iterdir())


def test_adi_okunamayan_cv_modele_gitmez(cv, panel):
    _yukle(panel, "ÖZGEÇMİŞ\n" + "kaynak işleri yaptım ve montajda çalıştım " * 6)
    x = panel.get("/api/panel/cv").json()["cvler"][0]
    assert x["durum"] == "ad_gerekli" and cv.giden == []
    assert panel.post(f"/api/panel/cv/{x['id']}/bilgi", data={"ad": "Can Er"}).status_code == 200
    assert panel.get("/api/panel/cv").json()["cvler"][0]["durum"] == "hazir"


def test_firma_adi_gormez(cv, V, ana, panel, istemci_yap):
    import sp_yetki as Y
    _yukle(panel)
    ana.app.dependency_overrides[Y.portal_firma] = lambda: {"tur": "firma", "firma_anahtar": "hassas cnc", "unvan": "Hassas CNC"}
    try:
        p = istemci_yap()
        r = p.post("/api/portal/cv-bul", data={"aranan": ""})
        assert r.status_code == 200, r.text
        a = r.json()["adaylar"][0]
        assert not {"ad", "telefon", "eposta", "metin", "sehir", "dosya"} & set(a) and "Ayşe" not in r.text
        assert p.post("/api/portal/cv-iste", data={"id": a["id"]}).status_code == 200
        assert p.post("/api/portal/cv-bul", data={}).json()["adaylar"][0]["istendi"]
    finally:
        ana.app.dependency_overrides.clear()
    i = panel.get("/api/panel/cv").json()["istekler"]
    assert len(i) == 1 and i[0]["firma_ad"] == "Hassas CNC" and i[0]["ad"] == "Ayşe Nur Yıldız"


def test_kume_adayi(V, ana, panel, firmalar, monkeypatch):
    import aday as A
    from copy import deepcopy
    F = {k: deepcopy(v) for k, v in firmalar.items()}
    for i in range(3):                      # members, plus outsiders that do and do not resemble them
        F[f"uye {i}"] = {**deepcopy(F["hassas cnc"]), "anahtar": f"uye {i}", "ad": f"Uyefirma{i} Makine"}
    F["aday cnc"] = {**deepcopy(F["hassas cnc"]), "anahtar": "aday cnc", "ad": "Adayfirma CNC", "kumeler": []}
    F["ayni"] = {**deepcopy(F["hassas cnc"]), "anahtar": "ayni", "ad": "Uyefirma1 Mak. San.", "kumeler": []}
    for i in range(8):                      # unrelated firms, so machining is distinctive for the cluster
        F[f"dolgu {i}"] = {**deepcopy(F["arca yazilim"]), "anahtar": f"dolgu {i}", "ad": f"Dolgufirma{i} Yazılım"}
    monkeypatch.setattr(ana, "_index", lambda: F)
    k = list(F)
    v = np.array([[0, 1, 0] if "cnc" in F[a]["aciklama"].lower() else [1, 0, 0] for a in k], np.float32)
    monkeypatch.setattr(ana._vektor, "_yukle", lambda a, b: (v, k))
    with ana._kume_db() as c:
        c.execute("insert or replace into kumeler values ('ossa','OSTİM Savunma','https://k.example',4,1)")
    d = panel.get("/api/panel/kume-aday?kume=ossa").json()
    assert [a["anahtar"] for a in d["adaylar"]] == ["aday cnc"] and "Talaşlı imalat" in d["adaylar"][0]["neden"][0]
    assert panel.post("/api/panel/kume-aday/isaret", data={"kume": "ossa", "anahtar": "aday cnc", "durum": "davet"}).status_code == 200
    assert panel.get("/api/panel/kume-aday?kume=ossa").json()["adaylar"][0]["durum"] == "davet"
    assert "Adayfirma CNC" in panel.get("/api/panel/kume-aday/davet?kume=ossa&anahtar=aday%20cnc").json()["metin"]
