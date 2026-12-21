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
        if sema is C.SEMA_ALAN:
            sira = [x.split(". ", 1)[1] for x in soru.split("ALANLAR:\n")[1].splitlines()]
            return {"alanlar": [sira.index("Talaşlı imalat") + 1, 999]}
        if sema is C.SEMA_FPUAN:
            return {"firmalar": [{"no": 1, "puan": 70, "neden": "Talaşlı", "eksik": ""}, {"no": 99, "puan": 90, "neden": "", "eksik": ""}]}
        return {"ilanlar": [{"no": 1, "puan": 82, "neden": "CNC ilanı", "eksik": "CAM"}],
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


def test_ayni_isi_yapan_firma_metin_uzak_olsa_da_puanlanir(cv, ana, firmalar, monkeypatch):
    # 40 unrelated firms are closer by text; the firm in the candidate's own field must still be scored first
    F = {**firmalar, **{f"uzak {i}": {**firmalar["kaucuk conta"], "anahtar": f"uzak {i}", "ad": f"Uzak {i}"} for i in range(40)}}
    k = [a for a in F if a != "hassas cnc"] + ["hassas cnc"]
    monkeypatch.setattr(ana, "_index", lambda: F)
    monkeypatch.setattr(ana._vektor, "_yukle", lambda a, b: (np.array([[1, 0]] * (len(k) - 1) + [[0, 1]], np.float16), k))
    r = {"id": 0, "alan": '["Talaşlı imalat"]'}
    sec = [f["anahtar"] for f in cv._firma_sec(r, np.array([1, 0], np.float32), False)]
    assert sec[0] == "hassas cnc" and len(sec) == 6 and "elastomer teknik" not in sec


def test_oneri(cv, ana, panel, panel_kullanici, monkeypatch):
    _yukle(panel)
    cid = panel.get("/api/panel/cv").json()["cvler"][0]["id"]
    ilan = {"url": "https://i.example/1", "baslik": "CNC Operatörü", "firma": "Dış Firma A.Ş.", "aciklama": "CNC", "anahtar": None}
    monkeypatch.setattr(ana, "panel_is_ilanlari", lambda: {"ilanlar": [ilan]})
    f = panel.get(f"/api/panel/cv/{cid}/firmalar").json()["firmalar"]
    assert [(x["anahtar"], x["puan"], x["onerildi"]) for x in f] == [("hassas cnc", 52, False)]
    assert [x["anahtar"] for x in panel.get(f"/api/panel/cv/{cid}/firmalar?q=arca").json()["firmalar"]] == ["arca yazilim"]
    a = panel.post("/api/panel/cv/ilan-aday", data={"url": ilan["url"]}).json()["adaylar"]
    assert a[0]["puan"] == 88 and not a[0]["onerildi"] and "yıldız" not in cv.giden[-1].lower()
    for tur, hedef in (("firma", "arca yazilim"), ("ilan", ilan["url"]), ("ilan", ilan["url"])):
        r = panel.post("/api/panel/cv/oner", data={"cv": cid, "tur": tur, "hedef": hedef})
        assert r.status_code == 200 and not any(iz in r.json()["metin"] for iz in ("Ayşe", "Yıldız", "0532", "ornek.example")), r.text
    on = panel.get("/api/panel/cv").json()["cvler"][0]["onerilen"]
    assert [(o["tur"], o["firma"]) for o in on] == [("ilan", "Dış Firma A.Ş."), ("firma", "Arca Yazılım A.Ş.")]
    assert panel.post("/api/panel/cv/ilan-aday", data={"url": ilan["url"]}).json()["adaylar"][0]["onerildi"]
    assert panel.post(f"/api/panel/cv/oneri/{on[0]['id']}/sil").status_code == 200
    assert len(panel.get("/api/panel/cv").json()["cvler"][0]["onerilen"]) == 1
    assert panel.post("/api/panel/cv/oner", data={"cv": cid, "tur": "firma", "hedef": "yok"}).status_code == 404
    for y in (panel_kullanici.get(f"/api/panel/cv/{cid}/firmalar"), panel_kullanici.post("/api/panel/cv/oner", data={"cv": cid, "tur": "firma", "hedef": "arca yazilim"}),
              panel_kullanici.post("/api/panel/cv/ilan-aday", data={"url": ilan["url"]})):
        assert y.status_code == 403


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
