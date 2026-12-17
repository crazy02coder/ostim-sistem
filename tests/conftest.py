"""Sipariş portalı testleri: ortak kurulum.

api.main içe aktarılmadan önce ortam ayarlanır (OSTIM_DATA geçici klasör, işler/WhatsApp/uyarı kapalı).
Her test temiz bir portal.db ile çalışır: `V` fixture'ı main.VERI'yi testin tmp_path'ine çevirir.
Panel kullanıcıları main'in ostim.db'sinde (oturum boyu geçici klasör) durur.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
_VERI = Path(tempfile.mkdtemp(prefix="sp-test-"))
os.environ["OSTIM_DATA"] = str(_VERI)
os.environ["OSTIM_ISLER"] = "0"
os.environ["OSTIM_WA"] = "0"
os.environ["OSTIM_PORTAL_UYARI"] = "0"
sys.path.insert(0, str(KOK))

DURUMLU = ("sp_yetki", "sp_is", "sp_ai", "sp_bildirim")   # bellekte durum tutan modüller: test_sifirla()


@pytest.fixture(scope="session")
def ana():
    import api.main as m
    return m


@pytest.fixture
def V(ana, tmp_path, monkeypatch):
    """Temiz portal.db + ayar klasörü. sp_veri modülünü döndürür."""
    import sp_veri
    monkeypatch.setattr(ana, "VERI", tmp_path)
    for ad in DURUMLU:
        m = sys.modules.get(ad)
        if m is not None and hasattr(m, "test_sifirla"):
            m.test_sifirla()
    return sp_veri


@pytest.fixture
def istemci_yap(ana, V):
    """Her çağrı ayrı çerez kavanozlu yeni istemci (https: Secure çerezler gitsin)."""
    from fastapi.testclient import TestClient

    def yap():
        return TestClient(ana.app, base_url="https://testserver")
    return yap


def _panel_giris(ana, istemci, ad, sifre, admin):
    with ana._auth_db() as c:
        c.execute("insert or replace into kullanicilar values (?,?,?,?)", (ad, ana._hash(sifre), 1 if admin else 0, time.time()))
    r = istemci.post("/api/giris", data={"ad": ad, "sifre": sifre})
    assert r.status_code == 200, r.text
    return istemci


@pytest.fixture
def panel(ana, istemci_yap):
    """Yönetici (admin) panel kullanıcısıyla giriş yapmış istemci; kullanıcı adı 'test-admin'."""
    return _panel_giris(ana, istemci_yap(), "test-admin", "test-sifre-123", True)


@pytest.fixture
def panel_kullanici(ana, istemci_yap):
    """Admin olmayan panel kullanıcısı; kullanıcı adı 'test-kullanici'."""
    return _panel_giris(ana, istemci_yap(), "test-kullanici", "test-sifre-456", False)


def _firma(anahtar, ad, **k):
    f = {"anahtar": anahtar, "ad": ad, "kumeler": [], "alanlar": [], "sektorler": [], "yetenekler": [],
         "sertifikalar": [], "kaynaklar": [], "telefon": "", "eposta": "", "web": "", "logo": "", "adres": "",
         "aciklama": "", "risk": [], "detay_durum": None, "web_durum": None, "web_kaynak": "", "web_eski": "",
         "linkedin": "", "resim_sayi": 0, "secim": None}
    f.update(k)
    return f


SAHTE_FIRMALAR = {
    "kaucuk conta": _firma("kaucuk conta", "Kauçuk Conta Sanayi Ltd. Şti.", kumeler=["kaucuk"],
                           alanlar=["Kauçuk ve plastik ürünler"], sektorler=["Kauçuk"],
                           yetenekler=["Kauçuk / sızdırmazlık", "Kalıp"], sertifikalar=["ISO 9001"],
                           eposta="info@kauconta.example", telefon="0312 000 00 01",
                           aciklama="EPDM ve NBR conta, o-ring ve kauçuk kalıplama üretimi."),
    "elastomer teknik": _firma("elastomer teknik", "Elastomer Teknik A.Ş.", kumeler=["kaucuk"],
                               alanlar=["Kauçuk ve plastik ürünler"], yetenekler=["Kauçuk / sızdırmazlık"],
                               eposta="satis@elastomer.example",
                               aciklama="Kauçuk sızdırmazlık elemanları ve conta.",
                               risk=[{"url": "https://ilan.example/1", "baslik": "Elastomer Teknik A.Ş. konkordato",
                                      "tur": "Konkordato", "kategori": "konkordato", "tarih": "2026-11-01", "il": "Ankara"}]),
    "hassas cnc": _firma("hassas cnc", "Hassas CNC Makine San. Tic. Ltd. Şti.", kumeler=["ossa"],
                         alanlar=["Talaşlı imalat"], yetenekler=["Talaşlı imalat"], sertifikalar=["AS 9100"],
                         eposta="info@hassascnc.example", aciklama="5 eksen CNC işleme, hassas parça imalatı."),
    "arca yazilim": _firma("arca yazilim", "Arca Yazılım A.Ş.", kumeler=["htk"], alanlar=["Yazılım"],
                           yetenekler=["Yazılım"], aciklama="Gömülü yazılım ve web uygulamaları."),
}


@pytest.fixture
def firmalar(ana, monkeypatch):
    """main._index() yerine 4 sahte firma: 'kaucuk conta', 'elastomer teknik' (riskli), 'hassas cnc', 'arca yazilim'."""
    monkeypatch.setattr(ana, "_index", lambda: SAHTE_FIRMALAR)
    return SAHTE_FIRMALAR
