# Kısmi teklif, sevkiyat/iade, iş türü: plan (13 Aralık 2026)

Durum: yalnız okuma ve tasarım yapıldı. Kod ve canlı sistem değişmedi.
Kullanıcı isteği: yap, test etme, doğrudan canlıya al.

## 1. Karşılanan miktar ve kısmi teklif
- Her yerde açık yaz: İstenen / Şu an karşılanan / Eksik.
- `sp_is.teklif_gonder`: `tam` şartı kalkar; en az bir firmaya iş verilmiş olması yeter. `panel_izin.teklif` aynı.
- Müşteri teklifinde kalem başına istenen, teklif edilen, eksik; onay penceresinde de yazar (`_musteri_teklifi`, `talep_listesi`, `portal.js teklifHtml / teklifKarar`).
- `teklif_gecmis` için `kapsam` sütunu (JSON). Bildirim metni teklifin kısmi olduğunu söyler.
- Panel: `CIZ.teklif`, `teklifForm`, `konsAltHtml`, `eylemlerHtml` içindeki `tam` şartları.

## 2. Sevkiyat, teslim, iade
- Yeni tablo `sevkiyat`: her gönderim ayrı satır (adet, alinan, geri, takip, durum, zamanlar).
  `uretim.sevk_adet = Σ(adet - geri)`, `teslim_adet = Σ alinan`. Eski kayıtlar için bir kez satır üret.
- Yeni tablo `teslim_sorun`: eksik / hasarlı / yanlış; adet, açıklama, durum, çözüm.
- Müşteri: "Teslim aldım" ya da "Sorun var". OSTİM karar verir: yeniden gönder (sevk düşer),
  yeniden yap (sevk ve biten düşer), kapat (teslim sayılır).
- Kargo no gönderime bağlı, sonradan düzeltilebilir, müşteri görür. Geri alınca iki tarafa haber gider.
- Çift tıklama koruması. Teslim edilmemiş iş varken "Tamamlandı" uyarsın; proje yeniden açılabilsin.

## 3. İş türü
- `proje.tur` ve `kalem.tur` (varsayılan `urun`), korumalı `alter table`.
- urun, baski3d, yazilim, mobil, yapayzeka, grafik, animasyon, hizmet. Türe göre birimler.
- Dijital işte kargo no yerine teslim bağlantısı, "yola çıktı" yerine "teslim edildi", malzeme alanı gizli.

## 4. Görünüm
- `.tablo td` hizası ve pay kutusu: `panel-siparis.css:331` kuralı her genişlikte geçerli olsun. "TRY" yerine "TL".
- Konsorsiyum taslağındaki metinler uygulanacak. "Panel hesabı" yerine "Portal hesabı".

## 5. Aynı ekranlardaki önemli hatalar
- Davet formu fiyatı hep ₺ gösteriyor (USD/EUR siparişte yanlış): `portal.js:1405`, `sp_is.davet_detay` para_birimi göndermiyor.
- Panelde "1.000" yazınca 1 okunuyor: `panel-siparis.js:412`, `panel-uretim.js:66`, `sp_is.sayi_oku`.
- 1 adetlik işte "Yarısı bitti" işin tamamını bitiriyor: `portal-uretim.js:16`.

## Yayın
`portal.db` ve dosyaları yedekle, `?v=` artır, sözdizimi denetle, `ostim-api` yeniden başlat, `/health` bak.
