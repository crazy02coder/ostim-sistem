"""sp_veri temel yardımcıları."""


def test_sema_kurulur_ve_baglan_commit_eder(V):
    with V.baglan() as c:
        c.execute("insert into proje(sahip_tur, sahip_id, baslik, olusturma, guncelleme) values ('musteri', 1, 'Deneme', 1, 1)")
        pid = c.execute("select last_insert_rowid()").fetchone()[0]
        kod = V.kod_ver(c, pid)
    assert kod.startswith("OST-") and kod.endswith(f"-{pid:04d}")
    with V.baglan() as c:
        assert c.execute("select kod, durum, ai_durum from proje where id=?", (pid,)).fetchone()["durum"] == "taslak"
    assert V.db_yol().exists()


def test_baglan_hata_olursa_geri_alir(V):
    try:
        with V.baglan() as c:
            c.execute("insert into proje(sahip_tur, sahip_id, baslik, olusturma, guncelleme) values ('musteri', 1, 'X', 1, 1)")
            raise RuntimeError("dur")
    except RuntimeError:
        pass
    with V.baglan() as c:
        assert c.execute("select count(*) from proje").fetchone()[0] == 0


def test_tarih_ve_bicim(V):
    assert V.iso_tarih("2026-12-11") == "2026-12-11"
    assert V.iso_tarih("2026-13-01") is None and V.iso_tarih("11.12.2026") is None and V.iso_tarih(None) is None
    assert V.tarih_tr("2026-12-11") == "11 Ara 2026"
    assert V.sayi_tr(35000) == "35.000" and V.sayi_tr(2.5) == "2,5"
    assert V.para_tr(1250000) == "₺1.250.000" and V.para_tr(12.5, "EUR") == "€12,50"
    assert V.kalem_ozet([{"ad": "EPDM conta", "miktar": 35000, "birim": "adet"}]) == "35.000 adet EPDM conta"
    assert V.kalem_ozet([{"ad": "a", "miktar": 1, "birim": "adet"}] * 3) == "1 adet a, 1 adet a, 1 kalem daha"
    assert V.katla("Kauçuk CONTA İŞLEME, Ø20") == "kaucuk conta isleme 20"
    # gün sonu İstanbul 23:59:59 = UTC 20:59:59
    import datetime
    assert datetime.datetime.fromtimestamp(V.gun_sonu("2026-12-11"), datetime.timezone.utc).hour == 20


def test_ayar_ve_sifre_dosyasi(V):
    a = V.ayar()
    assert a["eposta_acik"] is False and a["wa_acik"] is True
    V.ayar_kaydet({"adres": "ostim@example.com", "bilinmeyen": 1})
    assert V.ayar()["adres"] == "ostim@example.com" and "bilinmeyen" not in V.ayar()
    import stat
    assert stat.S_IMODE(V.ayar_yol().stat().st_mode) == 0o600
    V.eposta_sifre_yaz(" abcd efgh ")
    assert V.eposta_sifre() == "abcd efgh"
    assert stat.S_IMODE(V.sifre_yol().stat().st_mode) == 0o600
    V.eposta_sifre_sil()
    assert V.eposta_sifre() == ""


def test_portal_sayfasi_ve_panel_girisi(panel, firmalar, ana):
    assert panel.get("/api/panel/ben").json()["admin"] in (1, True)
    assert ana._index()["hassas cnc"]["ad"].startswith("Hassas")
