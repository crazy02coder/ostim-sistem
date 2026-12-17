"""Firma raporu PDF'i: HTML şablonu, REA için kurulu Chromium'da çizilip A4 PDF'e basılır.

Şablondaki her görsel veri adresi (data URI) olarak gömülür; Chromium ağdan bir şey çekmez.
Yazı tipi panelin Mona Sans'ı (web/fonts). Rapor: kimlik ve iletişim, sözel adres ve harita bağlantıları,
ne yaptığı, faaliyet alanları, sertifikalar, fotoğraflar, zincir etkisi (kanıtıyla) ve risk kayıtları.
"""
import base64
import html
import subprocess
import tempfile
import time
from pathlib import Path

import tarayici

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "web" / "fonts"
LOGO = ROOT / "web" / "logo.png"


def veri_uri(ham: bytes, tur: str) -> str:
    return f"data:{tur};base64," + base64.b64encode(ham).decode()


def bas(belge: str, zaman: int = 45) -> bytes:
    kabuk = sorted(Path.home().glob(".cache/ms-playwright/chromium_headless_shell-*/chrome-linux/headless_shell"))
    exe = str(kabuk[-1]) if kabuk else tarayici.chromium()
    if not exe:
        raise RuntimeError("Chromium kurulu değil (kurulum/okuma-araclari.sh).")
    with tempfile.TemporaryDirectory() as d:
        h = Path(d) / "rapor.html"
        h.write_text(belge, encoding="utf-8")
        out = Path(d) / "rapor.pdf"
        p = subprocess.run([exe] + ([] if kabuk else ["--headless=new"]) + ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                            "--hide-scrollbars", "--no-pdf-header-footer", "--no-first-run", "--disable-extensions",
                            "--run-all-compositor-stages-before-draw", "--virtual-time-budget=5000",
                            f"--user-data-dir={d}/profil", f"--print-to-pdf={out}", h.as_uri()],
                           capture_output=True, text=True, timeout=zaman, stdin=subprocess.DEVNULL)
        if not out.exists() or out.stat().st_size < 800:
            raise RuntimeError("PDF basılamadı: " + (p.stderr or "")[-200:])
        return out.read_bytes()


def _e(s) -> str:
    return html.escape(str(s or ""))


def _cipler(liste, sinif="cip") -> str:
    return "".join(f'<span class="{sinif}">{_e(x)}</span>' for x in liste)


CSS = """
@font-face{font-family:"Mona Sans";src:url("FONT/mona-sans-latin-wdth-normal.woff2") format("woff2");font-weight:200 900;font-stretch:75% 125%}
@font-face{font-family:"Mona Sans";src:url("FONT/mona-sans-latin-ext-wdth-normal.woff2") format("woff2");font-weight:200 900;font-stretch:75% 125%;unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1E00-1E9F}
@page{size:A4;margin:13mm 13mm 16mm}
*{box-sizing:border-box;margin:0}
body{font-family:"Mona Sans",system-ui,sans-serif;color:#231F20;font-size:9.6pt;line-height:1.45;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.ust{display:flex;justify-content:space-between;align-items:center;padding-bottom:8px;border-bottom:3px solid #E31D1A}
.ust img{height:30px}
.ust .sag{text-align:right;font-size:8.2pt;color:#5E5A5C}
.ust .sag b{display:block;font-size:10pt;color:#231F20;font-weight:720}
.kimlik{display:flex;gap:16px;align-items:center;margin:16px 0 12px}
.plaka{flex:none;width:76px;height:76px;display:grid;place-items:center;background:#fff;border:1px solid #D9DBDF;clip-path:polygon(0 0,calc(100% - 12px) 0,100% 12px,100% 100%,0 100%)}
.plaka img{max-width:64px;max-height:64px;object-fit:contain}
.plaka span{font-size:26pt;font-weight:800;color:#E31D1A}
h1{font-size:19pt;line-height:1.12;font-weight:780;letter-spacing:-.01em}
.alt{margin-top:5px;color:#5E5A5C;font-size:9pt}
.risk{margin:10px 0 12px;padding:10px 14px;background:#FDECEC;border-left:5px solid #E31D1A;color:#8E1210}
.risk b{display:block;font-size:10.5pt;margin-bottom:3px}
.izgara{display:grid;grid-template-columns:1.65fr 1fr;gap:16px}
h2{font-size:10.5pt;font-weight:740;margin:14px 0 6px;padding-left:9px;border-left:4px solid #E31D1A;break-after:avoid}
.kutu{background:#F4F5F6;padding:10px 12px;clip-path:polygon(0 0,calc(100% - 10px) 0,100% 10px,100% 100%,0 100%)}
.kutu dt{font-size:7.8pt;color:#5E5A5C;margin-top:7px}
.kutu dt:first-child{margin-top:0}
.kutu dd{font-weight:600;overflow-wrap:anywhere}
.kutu a{color:#B91512;text-decoration:none;font-weight:650}
.cip{display:inline-block;margin:0 4px 4px 0;padding:2px 8px;background:#F4F5F6;border:1px solid #E3E5E8;font-size:8.3pt;border-radius:9px}
.cip.k{background:#231F20;color:#fff;border-color:#231F20}
.ser{display:flex;gap:8px;align-items:flex-start;margin-bottom:6px}
.ser i{flex:none;width:26px;height:26px;border-radius:50%;display:grid;place-items:center;background:#231F20;color:#fff;font-style:normal;font-size:7pt;font-weight:760}
.ser.kritik i{background:#E31D1A}
.ser small{display:block;color:#5E5A5C;font-size:7.8pt}
.foto{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:4px}
.foto img{width:100%;height:96px;object-fit:cover;border:1px solid #E3E5E8}
.zincir{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;break-inside:avoid}
.halka{border:1px solid #D9DBDF;padding:9px 10px;break-inside:avoid}
.halka .n{font-size:20pt;font-weight:800;line-height:1;color:#E31D1A}
.halka .b{font-weight:700;margin:2px 0 6px}
.halka li{font-size:8.3pt;margin-left:13px}
.halka li small{color:#5E5A5C}
.kanit{margin-top:8px;font-size:8.3pt;color:#3D393B;break-inside:avoid}
.kanit p{margin-bottom:3px;padding-left:10px;border-left:2px solid #D9DBDF}
.ozet{font-size:10pt;line-height:1.55}
.dip{position:fixed;bottom:-10mm;left:0;right:0;font-size:7.4pt;color:#8A8688;display:flex;justify-content:space-between}
"""


def firma_html(v: dict) -> str:
    """v: ad, logo (data uri), adres, telefon, eposta, web, kumeler, alanlar, sektorler, yetenekler, sertifikalar
    [{ad, anlam, kritik}], ozet, resimler [data uri], etki, risk, maps, osm, konum_not, tarih, kaynaklar."""
    css = CSS.replace("FONT/", FONT.as_uri() + "/")
    logo_ostim = veri_uri(LOGO.read_bytes(), "image/png") if LOGO.exists() else ""
    plaka = f'<img src="{v["logo"]}" alt="">' if v.get("logo") else f"<span>{_e((v.get('ad') or '?')[:1])}</span>"
    risk = ""
    if v.get("risk"):
        satir = "<br>".join(_e(f"{r.get('tarih', '')} · {r.get('tur') or r.get('kategori') or 'ilan'} · {r.get('il', '')} "
                                f"{r.get('mahkeme', '')}") for r in v["risk"][:4])
        risk = f'<div class="risk"><b>Dikkat: bu firma adına konkordato / iflas kaydı var</b>{satir}</div>'
    iletisim = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in (
        ("Adres", _e(v.get("adres")) or "Bilinmiyor"),
        ("Telefon", _e(v.get("telefon")) or "Bilinmiyor"),
        ("E-posta", _e(v.get("eposta")) or "Bilinmiyor"),
        ("Web sitesi", f'<a href="{_e(v["web"])}">{_e(v["web"].replace("https://", "").replace("http://", "").rstrip("/"))}</a>'
         if v.get("web") else "Bilinmiyor"),
        ("Haritada", (f'<a href="{_e(v["maps"])}">Google Haritalar</a> · <a href="{_e(v["osm"])}">OpenStreetMap</a>'
                      + (f'<br><small>{_e(v["konum_not"])}</small>' if v.get("konum_not") else "")) if v.get("maps") else "Adres yok"),
    ))
    sertifika = "".join(
        f'<div class="ser{" kritik" if s.get("kritik") else ""}"><i>{_e(s["kisa"])}</i><div><b>{_e(s["ad"])}</b>'
        f'<small>{_e(s.get("anlam") or "")}</small></div></div>' for s in v.get("sertifikalar") or []) or "<p>Bilinmiyor</p>"
    foto = ""
    if v.get("resimler"):
        foto = '<h2>Fotoğraflar (firma web sitesinden)</h2><div class="foto">' + \
               "".join(f'<img src="{r}" alt="">' for r in v["resimler"][:3]) + "</div>"
    e = v.get("etki") or {}

    def halka(baslik, n, liste, aciklama):
        li = "".join(f"<li>{_e(x['ad'])}<br><small>{_e(x.get('not', ''))}</small></li>" for x in liste[:5]) or "<li>Yok</li>"
        return f'<div class="halka"><div class="n">{n}</div><div class="b">{baslik}</div><small>{aciklama}</small><ul>{li}</ul></div>'

    zincir = ""
    if e:
        zincir = ('<h2>Zincir etkisi: bu firma durursa</h2><div class="zincir">'
                  + halka("Önceki halka", e.get("once_sayi", 0), e.get("once", []), "İşine girdi veren firmalar")
                  + halka("Sonraki halka", e.get("sonra_sayi", 0), e.get("sonra", []), "Çıktısını kullanan firmalar")
                  + halka("Yerine geçebilir", e.get("yerine_sayi", 0), e.get("yerine", []), "Aynı işi yapan firmalar")
                  + "</div>")
        kanit = (e.get("kanit") or [])[:4]
        if kanit or e.get("kirilgan"):
            zincir += '<div class="kanit"><b>Neye dayanıyor:</b>' + "".join(f"<p>{_e(k)}</p>" for k in kanit)
            if e.get("kirilgan"):
                zincir += "<p><b>Tek elde kalan işler:</b> " + _e(", ".join(f"{k['alan']} ({k['n']} firma)" for k in e["kirilgan"])) + "</p>"
            zincir += "</div>"
    alanlar = v.get("alanlar") or []
    return f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>{_e(v.get('ad'))}</title><style>{css}</style></head><body>
<div class="ust"><img src="{logo_ostim}" alt="OSTİM"><div class="sag"><b>Firma raporu</b>{_e(v.get('tarih'))} · OSTIMAI</div></div>
<div class="kimlik"><div class="plaka">{plaka}</div><div><h1>{_e(v.get('ad'))}</h1>
<div class="alt">{_cipler(v.get('kumeler') or [], 'cip k')}{_cipler((v.get('sektorler') or [])[:3])}</div></div></div>
{risk}
<div class="izgara"><div>
<h2>Ne yapıyor</h2><p class="ozet">{_e(v.get('ozet') or 'Bu firma için özet yok.')}</p>
{('<h2>Faaliyet alanları</h2><p>' + _cipler(alanlar[:18]) + '</p>') if alanlar else ''}
{('<h2>Web sitesinden çıkan yetenekler</h2><p>' + _cipler(v.get('yetenekler') or []) + '</p>') if v.get('yetenekler') else ''}
{foto}
</div><div>
<h2>İletişim ve adres</h2><dl class="kutu">{iletisim}</dl>
<h2>Sertifikalar</h2>{sertifika}
</div></div>
{zincir}
<div class="dip"><span>Kaynak: {_e(', '.join(v.get('kaynaklar') or []))}</span><span>OSTİM OSB · {_e(v.get('tarih'))}</span></div>
</body></html>"""


def firma_pdf(v: dict) -> bytes:
    v = {**v, "tarih": v.get("tarih") or time.strftime("%d.%m.%Y %H:%M")}
    return bas(firma_html(v))
