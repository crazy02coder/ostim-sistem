"""Capability tags: words from menus, credits and other words must not become a firm's work."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "radar"))
import firma as W  # noqa: E402


def adlar(metin, kimlik=""):
    return {y["ad"] for y in W._yetenekler(metin, kimlik)}


def test_metal_firmasi_yazilimci_degil():
    m = ("Bu özel web yazılımı firmamız için kodlanmıştır. Söz konusu yazılım 27 yıllık çalışmanın ürünüdür. "
         "Ücretsiz AJAN Drawing yazılımı. Yazılım hakkında bilgi. CNC plazma ile sac kesim. Sac büküm, cnc torna.")
    assert adlar(m, "Er-Tuğ Metal") == {"Sac işleme", "Talaşlı imalat"}


@pytest.mark.parametrize("m", ["Gömülü yazılım tasarlıyoruz. Yazılım geliştirme ve test.", "We offer software development and embedded systems."])
def test_yazilim_yapan_firma(m):
    assert "Yazılım" in adlar(m)


def test_yazilim_adinda_yeter():
    assert "Yazılım" in adlar("Yazılım ürünü. Yazılımlar.", "Toya Yazılım Ltd")


@pytest.mark.parametrize("m,ad", [("Contact us. Contact. Container contains.", "Kauçuk / sızdırmazlık"), ("Kaliper ve kaliper takımı", "Kalıp"),
                                  ("reservoir reservoir", "Elektromekanik"), ("geniş makine geniş makine parkı", "İş makineleri"),
                                  ("Web Tasarım & Yazılım: X Ajans. Designed by X. Web tasarım", "Ar-Ge / tasarım")])
def test_yanlis_kelime(m, ad):
    assert ad not in adlar(m)


def test_dogru_kelime_kalir():
    assert "Kauçuk / sızdırmazlık" in adlar("Conta ve contalar") and "İş makineleri" in adlar("İŞ MAKİNELERİ, iş makinesi") and "Kalıp" in adlar("kalıp, kalıpçılık")


def test_kayit_duzeltme(tmp_path, monkeypatch):
    import ag
    import yetenek_duzelt as Y
    monkeypatch.setattr(ag, "VERI", tmp_path)
    db = tmp_path / "o.db"

    def baglan():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("create table if not exists web_profil(site text primary key, veri text, durum text, alindi real)")
        return c
    monkeypatch.setattr(W, "db", baglan)
    s = sqlite3.connect(tmp_path / "site.db")
    s.execute("create table sayfa(site, url, metin)")
    s.executemany("insert into sayfa values (?,?,?)", [("a", "a/", "Rulman satışı"), ("b", "b/", "Kauçuk conta üretimi"), ("a", "a/kvkk", "kauçuk")])
    s.commit()
    v = json.dumps({"yetenekler": [{"ad": "Kauçuk / sızdırmazlık", "n": 2}, {"ad": "Ar-Ge / tasarım", "n": 2}]})
    with baglan() as c:
        c.executemany("insert into web_profil values (?,?,'ok',1)", [("a", v), ("b", v), ("arsivsiz", v)])
    l = Y.denetle()
    assert [(x[0], x[2]) for x in l] == [("a", ["Kauçuk / sızdırmazlık"])]    # design tag: no proof it is wrong, so it stays
    Y.uygula(l)
    with baglan() as c:
        k = json.loads(c.execute("select veri from web_profil where site='a'").fetchone()[0])
    assert [y["ad"] for y in k["yetenekler"]] == ["Ar-Ge / tasarım"] and len(k["yetenekler_eski"]) == 2
