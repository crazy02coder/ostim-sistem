# OSTİM AI

OSTİM Yönetim Kurulu Başkanı için yapay zekâ sistemi: firma/radar paneli, sipariş portalı (3B model + anında fiyat tahmini), harita, ses ve çeviri servisleri.

- Canlı: https://92-5-172-112.sslip.io
- Panel: `/panel` · Sipariş portalı: `/portal`

## Yapı

| Klasör | İçerik |
|---|---|
| `api/` | FastAPI uygulaması (`api.main:app`), sipariş portalı modülleri (`sp_*.py`) |
| `web/` | Düz HTML/JS/CSS arayüz (panel, portal, `sp-3b.js` 3B görüntüleyici) |
| `radar/` | Firma/ilan tarama ve site okuma araçları |
| `servis/` | Ayrı servisler: ses (`ses_sunucu.py`), çeviri (`ceviri/app.py`) ve systemd birimleri |
| `kaggle/` | BahadırAI Kaggle (Ollama) başlatıcısı |
| `kurulum/` | Kurulum betikleri, `gereksinimler.txt` (sunucudaki Python paketleri) |
| `docs/` | Tasarım ve plan belgeleri |
| `tests/` | pytest testleri |

`data/` ve `data-yerel/` (sqlite veritabanları, kişisel veriler) ile tüm anahtarlar **git dışındadır**.

## Sunucu (Oracle Cloud)

| | |
|---|---|
| Hesap | Oracle Cloud, kiracı `ostimbahadir02`, bölge eu-frankfurt-1 |
| Instance | `ostim`, Ampere A1, 4 OCPU / 24 GB RAM, 96 GB disk, Ubuntu |
| IP | `92.5.172.112` (alan adı: `92-5-172-112.sslip.io`) |
| SSH | `ssh -i ~/.ssh/oracle_ostim ubuntu@92.5.172.112` — yalnız anahtarla, parola yok; `sudo` parolasız |
| Uygulama | `~/ostim` (venv `~/ostim/.venv`), yedekler `~/yedek/` |
| Ön yüz | Caddy (`/etc/caddy/Caddyfile`), otomatik HTTPS |

Ücret notu: hesap deneme kredisinde (€250, ~7 Ocak'a kadar). Always Free sınırı ~2 OCPU / 12 GB; ücret çıkarsa instance 2 OCPU / 12 GB'a küçültülür (mevcut yük buna sığar).

### Servisler (systemd)

| Birim | Ne yapar | Adres |
|---|---|---|
| `ostim-api` | Ana uygulama (uvicorn `api.main:app`) | `127.0.0.1:8000` ← Caddy `/` |
| `ostim-ceviri` | Çeviri API (M2M100 418M, CTranslate2 int8), `~/servis/ceviri` | `127.0.0.1:8100` ← Caddy `/ceviri-api/*` |
| `ostim-llm` | FreeLLMAPI (LLM bulucu), `~/servis/llm` | yerel |
| `ostim-arama` | SearXNG arama, `~/servis/searxng` | yerel |
| `ostim-ses` | Ses servisi, `~/servis/ses` | yerel |
| `ostim-rota` | OSRM rota (podman), `~/servis/osrm` | `127.0.0.1:5000` |
| `ostim-tara` | Site tarayıcı (iş bitti, kapalı) | — |

```bash
sudo systemctl status ostim-api
```

```bash
journalctl -u ostim-api -n 100
```

### Güncelleme (deploy)

1. Değişen dosyaları ve gerekirse `data/portal.db`'yi `~/yedek/<tarih>-<ad>/` altına yedekle.
2. Dosyaları `scp` ile `~/ostim/...` altına kopyala.
3. `sudo systemctl restart ostim-api`
4. `/portal` 200 dönüyor mu, `journalctl` içinde Traceback var mı bak.
5. HTML'deki `?v=` sürümlerini artır (tarayıcı önbelleği).

## Panel asistanı (Gemini Live)

Panelin sağ altındaki **Asistan** düğmesi (kısayol Ctrl/Cmd+Shift+A). Sesli ya da yazılı konuşulur; asistan panel verisini araçlarla okur ve ekranda sayfa/firma açar.

- Sunucu: `api/asistan.py`, WebSocket `/api/panel/asistan` (yalnız panel oturumu). Tarayıcı: `web/panel-asistan.js`, `web/panel-asistan.css`.
- Model: `models/gemini-2.5-flash-native-audio-preview-12-2025`, ses Charon (ortam değişkeni `ASISTAN_MODEL`, `ASISTAN_SES`). Anahtar `data/gemini_key`; API sürümü `v1beta` açıkça verilmeli.
- Araçlar (yalnız okur): `firma_ara`, `firma_ac`, `genel_durum`, `portal_durumu`, `kume_analizi`, `bilgi_ara`, `sayfa_ac`.

## Çok dilli sohbet

Ana sohbet 17 dili anlar (tr, en, de, fr, es, it, pt, ru, ar, ja, ko, zh, hi, ur, hr, et, bs). Üstteki dil seçici mikrofonu ve sesli okumayı o dile alır; yazılan sorunun dili ayrıca kendiliğinden algılanır (`py3langid`).

Akış (`api/cokdil.py`, `main.sor`): soru Türkçeye çevrilir → arama ve cevap Türkçe yapılır → cevap kullanıcının diline çevrilir. Firma adları çeviriden önce `ZXQ1…` ile saklanır, sonra geri konur; "Kaynaklar" ve harita ekleri çevrilmez. Çeviri servisi cevap vermezse sohbet Türkçe devam eder. Yabancı dilde sesli okuma tarayıcının sesiyle yapılır (sunucu sesi yalnız Türkçe).

## Çeviri API

```
POST https://92-5-172-112.sslip.io/ceviri-api/ceviri
X-Api-Key: <CEVIRI_ANAHTAR>
{"metin": "...", "kaynak": "tr", "hedef": "en"}      → {"ceviri": "...", "sure_sn": 0.4}
{"metin": "...", "kaynak": "tr", "hedef": ["en","de"]} → {"ceviriler": {...}}
```

Diller: `GET /ceviri-api/diller`. Hatada açıklamalı 400 döner; CORS açık. Ölçüm: 1 dil ~0,2–0,7 sn, 16 dil tek istekte ~3,7 sn. omtis-v2 bu servisi kullanıyor.

Anahtar sunucuda:

```bash
ssh -i ~/.ssh/oracle_ostim ubuntu@92.5.172.112 'cat ~/servis/ceviri/ceviri.env'
```

## Anahtarların yeri (değerler git'te yok)

| Ne | Nerede |
|---|---|
| SSH anahtarı | Bu Mac: `~/.ssh/oracle_ostim` (başka yere kopyalama; yeni bilgisayar için ayrı anahtar ekle) |
| Çeviri anahtarı | Sunucu: `~/servis/ceviri/ceviri.env` |
| LLM anahtarları | Sunucu: `~/servis/llm/llm.env`, `~/ostim/data/llm_bulucu.json` |
| Gemini / Serper / Brave | Sunucu: `~/ostim/data/` altındaki anahtar dosyaları (panelden girilir) |
| Panel parolası, portal e-posta parolası | Sunucu: `~/ostim/data/` |

## Yerelde çalıştırma

```bash
python3 -m venv .venv && .venv/bin/pip install -r kurulum/gereksinimler.txt
```

```bash
.venv/bin/uvicorn api.main:app --reload
```

## Kurallar

- ilan.gov.tr taranmaz (kullanım şartları). ostimistihdam.com yalnız başkan onayı kapsamında.
- Kişisel veri tabloları yerele kopyalanmaz; LinkedIn verisi yalnız toplu (KVKK).
- Veritabanı değişikliğinden önce yedek alınır.

## Anlam araması (embedding)
- Model: `intfloat/multilingual-e5-small`, CTranslate2 int8 hali sunucuda `~/servis/vektor/e5-small-int8` (ayrı servis yok, API içinde yüklenir).
- Dizinler: `data/vektor/firma.npy|json` (firma başına bir vektör, ad girmez) ve `sayfa.npy|sayfa_id.npy` (site arşivi, sayfa başına bir vektör).
- Üretme: `api/vektor_kur.py` (dosya başındaki systemd-run komutu). Yarıda kalırsa kaldığı yerden devam eder; yeni sayfalar için tekrar çalıştırmak yeter.
- Kullanım: kelime araması az firma bulursa ve soruda iş niyeti varsa en çok 4 firma eklenir (sorudaki kökten biri firmanın metninde geçmeli). Site arşivinde kelimenin kaçırdığı sayfalar eklenir. Model/dizin yoksa sessizce kelime aramasıyla devam eder.
