"""Re-checks stored capability tags with the current patterns, using the archived page text (data/site.db).

Only removes tags the text does not support; never adds one and never visits a site.
  python radar/yetenek_duzelt.py           shows what would change
  python radar/yetenek_duzelt.py --yaz     writes it (the old list stays in the record as yetenekler_eski)
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ag  # noqa: E402
import firma as W  # noqa: E402

BAKILAN = ("Yazılım", "Ar-Ge / tasarım", "Kauçuk / sızdırmazlık", "Kalıp", "Kablaj", "Elektromekanik", "Optik / elektro-optik", "İş makineleri")
KESIN = ("Yazılım", "Kauçuk / sızdırmazlık")
# The looser words the tags used to be matched with
_ESKI = {k: re.compile(d, re.I) for k, d in {
    "Yazılım": "yazılım|software|gömülü|embedded", "Ar-Ge / tasarım": "tasarım|design|ar-ge|arge", "Kauçuk / sızdırmazlık": "conta",
    "Kalıp": "kalıp", "Kablaj": "harness", "Elektromekanik": "servo", "Optik / elektro-optik": "lens", "İş makineleri": "iş makine"}.items()}
_YASAL = re.compile(r"kvkk|gizlilik|cerez|cookie|privacy|aydinlatma|sozlesme|politika|policy", re.I)
SAKLI = ("baslik", "aciklama", "hakkinda", "urun_metni", "kalite_metni", "gorsel_metin", "pdf_metin")


def denetle(kimlikler: dict | None = None) -> list[tuple]:
    """[(site, profile, dropped tags)]. kimlikler: {site: firm names and sectors}."""
    arsiv = sqlite3.connect(f"file:{ag.VERI / 'site.db'}?mode=ro", uri=True)
    with W.db() as c:
        satir = c.execute("select site, veri from web_profil where durum='ok'").fetchall()
    out = []
    for site, ham in satir:
        v = json.loads(ham)
        bak = [y["ad"] for y in v.get("yetenekler") or [] if y["ad"] in BAKILAN]
        if not bak:
            continue
        sayfa = [r[0] or "" for r in arsiv.execute("select metin, url from sayfa where site=?", (site,)) if not _YASAL.search(r[1])]
        if not sayfa:
            continue                    # nothing to check against: leave the tags alone
        kimlik = f"{v.get('baslik') or ''} {(v.get('yapisal') or {}).get('ad') or ''} {(kimlikler or {}).get(site, '')}"
        metin = " \n".join(sayfa)[:3_000_000] + " \n" + " \n".join(str(v.get(k) or "") for k in SAKLI) + " \n" + kimlik
        # The archive holds page bodies only. No trace anywhere in the bodies means the word sat in the menu or footer
        # ("contact", the web agency's credit); for the other tags that is not proof, so a wrong match must be seen.
        dus = [ad for ad in bak if not W.yetenek_say(ad, metin, kimlik) and (ad in KESIN or _ESKI[ad].search(metin))]
        if dus:
            out.append((site, v, dus))
    return out


def uygula(liste: list[tuple]) -> int:
    with W.db() as c:
        for site, v, dus in liste:
            v.setdefault("yetenekler_eski", v["yetenekler"])
            v["yetenekler"] = [y for y in v["yetenekler"] if y["ad"] not in dus]
            c.execute("update web_profil set veri=? where site=?", (json.dumps(v, ensure_ascii=False), site))
    return len(liste)


def kimlik_kur(F: dict) -> dict:
    out: dict = {}
    for f in F.values():
        if f["web"]:
            k = W.site_kok(f["web"])
            out[k] = out.get(k, "") + " " + " ".join([f["ad"], *f["alanlar"], *f["sektorler"]])
    return out


if __name__ == "__main__":
    import os
    os.environ.update(OSTIM_ISLER="0", OSTIM_WA="0", OSTIM_PORTAL_UYARI="0")
    sys.path.insert(0, str(Path(__file__).parent.parent / "api"))
    import main as M
    l = denetle(kimlik_kur(M._index()))
    say: dict = {}
    for _, _, dus in l:
        for ad in dus:
            say[ad] = say.get(ad, 0) + 1
    print(len(l), "firma sitesi, kaldırılan etiketler:", say)
    if "--yaz" in sys.argv:
        print(uygula(l), "kayıt yazıldı")
