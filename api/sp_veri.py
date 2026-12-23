"""Sipariş portalı: veritabanı, şema, zaman, ayar ve biçim yardımcıları.

Bağımlılık yok. `M` (api.main modülü) siparis.kur() ile buraya verilir; diğer sp_* modülleri
main'deki adlara çağrı anında `sp_veri.M` üzerinden erişir (from main import yok).
"""
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

M = None                      # api.main; kur() verir
TZ = ZoneInfo("Europe/Istanbul")
KVKK_SURUM = "2026-12-11"     # portal.html'deki aydınlatma metninin sürümü; kayıtta saklanır

PROJE_DURUM = {               # durum -> görünen ad
    "taslak": "Taslak",
    "yeni": "Yeni",
    "incelemede": "İncelemede",
    "firmalara_soruldu": "Firmalara soruldu",
    "teklif_musteride": "Teklif müşteride",
    "uretimde": "Üretimde",
    "tamamlandi": "Tamamlandı",
    "reddedildi": "Reddedildi",
    "musteri_reddetti": "Müşteri reddetti",
    "iptal": "İptal",
}
AKTIF_DURUM = ("yeni", "incelemede", "firmalara_soruldu", "teklif_musteride", "uretimde")
CEVAP_ACIK_DURUM = ("incelemede", "firmalara_soruldu")   # firma cevabı bu durumlarda değişebilir
DAVET_DURUM = {"bekliyor": "Cevap bekleniyor", "kabul": "Varım", "ret": "Yokum",
               "geri_alindi": "Geri alındı", "suresi_doldu": "Süresi doldu", "sonra": "Şu tarihten sonra"}
PARA_BIRIMI = ("TRY", "USD", "EUR")
IS_TURU = {"urun": "Ürün ve parça", "baski3d": "3D baskı", "yazilim": "Yazılım", "mobil": "Mobil uygulama",
           "yapayzeka": "Yapay zekâ", "grafik": "Grafik tasarım", "animasyon": "Animasyon ve video", "hizmet": "Hizmet"}
DIJITAL = ("yazilim", "mobil", "yapayzeka", "grafik", "animasyon")   # kargoyla değil bağlantıyla teslim edilir


def kur(ana):
    global M
    M = ana


# ---------------- yollar ----------------
def veri() -> Path:
    return Path(M.VERI)


def db_yol() -> Path:
    return veri() / "portal.db"


def dosya_kok() -> Path:
    return veri() / "siparis"


def ayar_yol() -> Path:
    return veri() / "portal_ayar.json"


def sifre_yol() -> Path:
    return veri() / "portal_eposta_sifre"


def site_db_yol() -> Path:
    # site_tara.py site.db'yi ROOT/data altında tutar (OSTIM_DATA'ya bakmaz); sunucuda ikisi aynı yer
    return Path(M.ROOT) / "data" / "site.db"


# ---------------- veritabanı ----------------
SEMA = """
create table if not exists musteri(
  id integer primary key autoincrement,
  unvan text not null, vergi_no text not null default '', ad text not null, soyad text not null,
  eposta text not null unique, telefon text not null, adres text not null,
  sifre text not null, kvkk_zaman real not null, kvkk_surum text not null,
  olusturma real not null, son_giris real, aktif integer not null default 1);
create table if not exists firma_hesap(
  id integer primary key autoincrement,
  firma_anahtar text not null unique, firma_ad text not null,
  kullanici_adi text not null unique, sifre text not null,
  sifre_degismeli integer not null default 1, olusturan text not null default '',
  olusturma real not null, son_giris real, aktif integer not null default 1);
create table if not exists firma_profil(
  firma_anahtar text primary key,
  urunler text not null default '', malzemeler text not null default '', kapasite text not null default '',
  sorumlu_ad text not null default '', sorumlu_telefon text not null default '', sorumlu_eposta text not null default '',
  guncelleme real);
create table if not exists oturum(
  token_ozet text primary key, tur text not null, kimlik integer not null,
  olusturma real not null, bitis real not null);
create index if not exists oturum_k on oturum(tur, kimlik);
create table if not exists proje(
  id integer primary key autoincrement, kod text unique,
  sahip_tur text not null, sahip_id integer not null,
  baslik text not null, aciklama text not null default '',
  butce real, para_birimi text not null default 'TRY',
  baslangic text, bitis text,
  durum text not null default 'taslak',
  ai text, ai_durum text not null default 'yok', ai_adim text not null default '',
  ai_hata text not null default '', ai_alindi real, ai_model text not null default '',
  teklif_tutar real, teklif_maliyet real, teklif_teslim text, teklif_not text not null default '', teklif_tarih real,
  karar text not null default '', karar_tarih real, karar_not text not null default '',
  red_not text not null default '',
  olusturma real not null, guncelleme real not null, gonderim real);
create index if not exists proje_d on proje(durum, guncelleme);
create index if not exists proje_s on proje(sahip_tur, sahip_id);
create table if not exists kalem(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  sira integer not null default 0, ad text not null, miktar real not null,
  birim text not null default 'adet', malzeme text not null default '', aciklama text not null default '');
create index if not exists kalem_p on kalem(proje_id, sira);
create table if not exists dosya(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  yukleyen_tur text not null, yukleyen_id text not null, ad text not null, mime text not null,
  boyut integer not null, yol text not null, firmaya_acik integer not null default 1, olusturma real not null);
create index if not exists dosya_p on dosya(proje_id);
create table if not exists davet(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  firma_anahtar text not null, firma_ad text not null, durum text not null default 'bekliyor',
  cevap_son text, ret_sebep text not null default '', notu text not null default '',
  davet_eden text not null default '', cevap_giren text not null default '',
  olusturma real not null, cevap_tarih real,
  unique(proje_id, firma_anahtar));
create index if not exists davet_f on davet(firma_anahtar, durum);
create table if not exists davet_kalem(
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  adet real, birim_fiyat real, teslim text, atanan real not null default 0,
  primary key(davet_id, kalem_id));
create table if not exists teklif_gecmis(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  tutar real not null, maliyet real not null, teslim text, notu text not null default '',
  tarih real not null, karar text not null default '', karar_tarih real, karar_not text not null default '');
create index if not exists teklif_gecmis_p on teklif_gecmis(proje_id, id);
create table if not exists mesaj(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  kanal text not null, gonderen_tur text not null, gonderen_ad text not null,
  metin text not null, olusturma real not null);
create index if not exists mesaj_k on mesaj(proje_id, kanal, id);
create table if not exists okuma(
  okuyan text not null, kanal text not null, son_id integer not null default 0,
  primary key(okuyan, kanal));
create table if not exists bildirim(
  id integer primary key autoincrement, alici text not null, proje_id integer, tur text not null,
  baslik text not null, metin text not null default '', link text not null default '', olusturma real not null);
create index if not exists bildirim_a on bildirim(alici, id);
create table if not exists uyari_izi(anahtar text primary key, olusturma real not null);
create table if not exists eposta(
  id integer primary key autoincrement, alici text not null, konu text not null,
  govde_metin text not null, govde_html text not null default '', anahtar text not null default '',
  durum text not null default 'bekliyor', deneme integer not null default 0, hata text not null default '',
  olusturma real not null, gonderim real);
create index if not exists eposta_d on eposta(durum, id);
create index if not exists eposta_a on eposta(anahtar, gonderim);
create table if not exists wa_kuyruk(
  id integer primary key autoincrement, numara text not null, metin text not null,
  durum text not null default 'bekliyor', deneme integer not null default 0, hata text not null default '',
  olusturma real not null, gonderim real);
create index if not exists wa_kuyruk_d on wa_kuyruk(durum, id);

-- üretim takibi: pay = davet_kalem.atanan > 0 olan satır; satır yoksa pay henüz başlamamıştır
create table if not exists uretim(
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  biten real not null default 0, sevk_adet real not null default 0, teslim_adet real not null default 0,
  basladi_z real, hazir_z real, sevk_z real, teslim_z real,
  tahmini text, takip text not null default '',
  sorun_adet real, sorun text not null default '', sorun_z real,
  guncelleme real, primary key(davet_id, kalem_id));
create table if not exists uretim_kayit(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  davet_id integer references davet(id) on delete cascade,
  kalem_id integer references kalem(id) on delete cascade,
  tur text not null, adet real, metin text not null default '',     -- boşsa firma görmez
  panel_metin text not null default '', geri integer not null default 0,   -- doluysa panel bunu görür
  yazan_tur text not null, yazan text not null default '', olusturma real not null);
create index if not exists uretim_kayit_p on uretim_kayit(proje_id, id);
create table if not exists uretim_foto(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  yol text not null, kucuk text not null, boyut integer not null, genislik integer not null, yukseklik integer not null,
  notu text not null default '', yukleyen_tur text not null, yukleyen text not null default '',
  musteriye_acik integer not null default 0, acik_z real, olusturma real not null);
create index if not exists uretim_foto_p on uretim_foto(proje_id, id);
create table if not exists proje_uretim(      -- müşteriye söylenen yeni teslim tarihi (teklif satırı değişmez)
  proje_id integer primary key references proje(id) on delete cascade,
  teslim text not null, notu text not null default '', yazan text not null default '', guncelleme real not null);

-- "şu tarihten sonra" cevabı ve firma kapasitesi
create table if not exists davet_sonra(
  davet_id integer primary key references davet(id) on delete cascade,
  baslar text not null, kabul_eden text not null default '', kabul_z real, olusturma real not null);
create table if not exists kapasite(
  id integer primary key autoincrement, firma_anahtar text not null,
  alan text not null, birim text not null, aylik real not null, sira integer not null default 0,
  giren text not null default '', guncelleme real not null);
create index if not exists kapasite_f on kapasite(firma_anahtar);
create table if not exists musaitlik(
  firma_anahtar text primary key, dolu_bitis text not null, notu text not null default '',
  giren text not null default '', guncelleme real not null);
create table if not exists yuk_hat(           -- payın hangi kapasite satırına yazıldığı elle seçildiyse (0: hiçbiri)
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  kapasite_id integer not null, primary key(davet_id, kalem_id));

-- yedek firma: çağrı, çağrılan firmalar, devirler
create table if not exists yedek(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  adet real not null, teslim text not null, sebep text not null default '', notu text not null default '',
  durum text not null default 'acik', acan text not null default '', olusturma real not null, kapanma real);
create index if not exists yedek_p on yedek(proje_id, durum);
create table if not exists yedek_davet(
  id integer primary key autoincrement,
  yedek_id integer not null references yedek(id) on delete cascade,
  firma_anahtar text not null, firma_ad text not null, durum text not null default 'bekliyor',
  adet real, birim_fiyat real, teslim text, notu text not null default '', verilen real not null default 0,
  cevap_giren text not null default '', olusturma real not null, cevap_tarih real,
  unique(yedek_id, firma_anahtar));
create index if not exists yedek_davet_f on yedek_davet(firma_anahtar, durum);
create table if not exists devir(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  kaynak_davet_id integer not null references davet(id) on delete cascade,
  hedef_davet_id integer not null references davet(id) on delete cascade,
  yedek_id integer, adet real not null, eski_fiyat real, yeni_fiyat real, teslim text,
  yapan text not null default '', olusturma real not null);
create index if not exists devir_h on devir(hedef_davet_id, kalem_id);
create index if not exists devir_p on devir(proje_id);

-- gönderim: uretim.sevk_adet = toplam(adet-geri), uretim.teslim_adet = toplam(alinan); iptal olanlar sayılmaz
create table if not exists sevkiyat(
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  davet_id integer not null references davet(id) on delete cascade,
  kalem_id integer not null references kalem(id) on delete cascade,
  adet real not null, alinan real not null default 0, geri real not null default 0,
  takip text not null default '', iptal integer not null default 0,
  gonderen_tur text not null default '', gonderen text not null default '',
  gonderim real not null, teslim_z real);
create index if not exists sevkiyat_p on sevkiyat(proje_id, id);
create index if not exists sevkiyat_d on sevkiyat(davet_id, kalem_id);
create table if not exists teslim_sorun(      -- müşterinin teslimde bildirdiği eksik, hasarlı ya da yanlış ürün
  id integer primary key autoincrement,
  sevkiyat_id integer not null references sevkiyat(id) on delete cascade,
  tur text not null, adet real not null, metin text not null default '',
  durum text not null default 'acik', bildiren text not null default '', olusturma real not null,
  cozum text not null default '', cozum_not text not null default '', cozen text not null default '', cozum_z real,
  iade text not null default '', iade_takip text not null default '', iade_z real);
create index if not exists teslim_sorun_s on teslim_sorun(sevkiyat_id);
create table if not exists sorun_foto(        -- teslim sorununa eklenen fotoğraf (hasar kanıtı)
  id integer primary key autoincrement,
  sorun_id integer not null references teslim_sorun(id) on delete cascade,
  yol text not null, kucuk_yol text not null, ekleyen text not null default '', olusturma real not null);
create index if not exists sorun_foto_s on sorun_foto(sorun_id);
create table if not exists odeme(             -- elle işlenen ödemeler: müşteriden alınan ya da firmaya ödenen
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  tur text not null,                          -- musteri | firma
  davet_id integer references davet(id) on delete cascade,
  tutar real not null, tarih text not null, aciklama text not null default '',
  kaydeden text not null default '', olusturma real not null);
create index if not exists odeme_p on odeme(proje_id);
create index if not exists odeme_d on odeme(davet_id);
create table if not exists odeme_bildirim(    -- müşterinin "havaleyi yaptım" bildirimi; OSTİM onaylayınca odeme satırı olur
  id integer primary key autoincrement,
  proje_id integer not null references proje(id) on delete cascade,
  tutar real not null, tarih text not null, aciklama text not null default '',
  dekont_yol text not null default '', dekont_ad text not null default '', dekont_mime text not null default '',
  durum text not null default 'bekliyor',     -- bekliyor | onay | ret
  neden text not null default '', odeme_id integer, bildiren text not null default '', karar_veren text not null default '',
  olusturma real not null, karar_z real);
create index if not exists odeme_bildirim_p on odeme_bildirim(proje_id, durum);
create table if not exists puan(              -- müşterinin bitmiş işe verdiği puan
  proje_id integer primary key references proje(id) on delete cascade,
  musteri_id integer not null, puan integer not null, yorum text not null default '', olusturma real not null);
create table if not exists fiyat_tahmin(      -- anında fiyat tahminleri: ileride kendi modelimizi eğitmek için saklanır
  id integer primary key autoincrement, proje_id integer, kim_tur text not null, kim_id text not null,
  girdi text not null, cevap text not null, model text not null default '', olusturma real not null);
create index if not exists fiyat_tahmin_k on fiyat_tahmin(kim_tur, kim_id, olusturma);
create table if not exists firma_basvuru(     -- dışarıdan gelen firma başvuruları
  id integer primary key autoincrement, unvan text not null, vergi_no text not null default '', ad text not null,
  eposta text not null, telefon text not null, web text not null default '', adres text not null default '',
  urunler text not null default '', makineler text not null default '', malzemeler text not null default '',
  sertifikalar text not null default '', notu text not null default '', ostimde integer not null default 0,
  durum text not null default 'bekliyor',     -- bekliyor | onay | ret
  neden text not null default '', firma_anahtar text not null default '', karar_veren text not null default '', karar_z real,
  kvkk_zaman real not null, kvkk_surum text not null default '', olusturma real not null);
create index if not exists firma_basvuru_d on firma_basvuru(durum, olusturma);
create table if not exists kalite_belge(      -- ölçüm raporu, ilk parça onayı, malzeme sertifikası
  id integer primary key autoincrement, proje_id integer not null references proje(id) on delete cascade,
  davet_id integer not null references davet(id) on delete cascade, kalem_id integer, tur text not null,
  ad text not null, mime text not null, boyut integer not null default 0, yol text not null, notu text not null default '',
  yukleyen_tur text not null, yukleyen text not null default '', durum text not null default 'bekliyor',
  neden text not null default '', karar_veren text not null default '', karar_z real,
  musteriye_acik integer not null default 0, olusturma real not null);
create index if not exists kalite_belge_p on kalite_belge(proje_id, davet_id);
create table if not exists davet_sira(        -- cevap vermeyen firmadan sıradakine geçiş
  davet_id integer primary key references davet(id) on delete cascade,
  durum text not null,                        -- oneri | gecildi | bekle | yok | gerekmez
  yeni_anahtar text not null default '', yeni_ad text not null default '', karar_veren text not null default '', zaman real not null);
create table if not exists dil_sozluk(        -- arayüz ve bildirim çevirileri; aynı metin bir kez çevrilir
  dil text not null, kaynak text not null, ceviri text not null, elle integer not null default 0, zaman real not null,
  primary key(dil, kaynak));
create table if not exists alici_dil(alici text primary key, dil text not null, zaman real not null);
"""
# var olan tablolara sonradan eklenen sütunlar
_EK_SUTUN = (("kalem", "tur", "text not null default 'urun'"), ("proje", "kaynak_id", "integer"),
             ("proje", "kalan_istek", "integer"), ("teklif_gecmis", "kapsam", "text not null default ''"),
             ("uretim_kayit", "sevkiyat_id", "integer"),
             # iade yolu: müşteri -> OSTİM -> firma (iade_takip müşterinin, iade_f_takip OSTİM'in kargo numarası)
             ("teslim_sorun", "iade_yol_z", "real"), ("teslim_sorun", "iade_ostim_z", "real"),
             ("teslim_sorun", "iade_firma_z", "real"), ("teslim_sorun", "iade_f_takip", "text not null default ''"),
             # mal yolu: firma -> OSTİM -> müşteri. yer: ostime | ostimde | musteri (eski gönderimler ve dijital iş: doğrudan müşteri)
             ("sevkiyat", "yer", "text not null default 'musteri'"), ("sevkiyat", "ostim_z", "real"),
             ("sevkiyat", "musteri_z", "real"), ("sevkiyat", "musteri_takip", "text not null default ''"),
             ("teslim_sorun", "yer", "text not null default 'musteri'"),
             ("proje", "teslim_adres", "text not null default ''"),        # boşsa müşterinin kayıt adresi
             ("musteri", "sifre_degismeli", "integer not null default 0"),
             ("firma_profil", "cep", "text not null default ''"),
             ("proje", "kalite", "text not null default ''"),              # müşterinin istediği kalite belgeleri (JSON)
             ("proje", "kalite_kapi", "integer"),                          # OSTİM onayı: null istenen belgeye göre, 0 kapalı, 1 açık
             ("sevkiyat", "kalite_z", "real"), ("sevkiyat", "kalite_veren", "text not null default ''"),
             ("sevkiyat", "kalite_not", "text not null default ''"),
             ("davet", "davet_z", "real"))          # WhatsApp için cep telefonu


def _yukselt(c) -> None:
    for tablo, sutun, tanim in _EK_SUTUN:
        if sutun not in {r[1] for r in c.execute(f"pragma table_info({tablo})")}:
            try:
                c.execute(f"alter table {tablo} add column {sutun} {tanim}")
            except sqlite3.OperationalError as e:         # başka süreç aynı anda eklediyse
                if "duplicate column" not in str(e):
                    raise
    # gönderim tablosundan önce işaretlenmiş sevkler tek gönderim olarak yazılır
    c.execute("insert into sevkiyat(proje_id, davet_id, kalem_id, adet, alinan, takip, gonderim, teslim_z) "
              "select d.proje_id, u.davet_id, u.kalem_id, u.sevk_adet, min(u.teslim_adet, u.sevk_adet), u.takip, "
              "coalesce(u.sevk_z, u.teslim_z, u.guncelleme, d.olusturma), u.teslim_z from uretim u join davet d on d.id=u.davet_id "
              "where u.sevk_adet>0 and not exists (select 1 from sevkiyat s where s.davet_id=u.davet_id and s.kalem_id=u.kalem_id)")
    c.commit()


_KUR_KILIT = threading.Lock()
_KURULU: set = set()


def db() -> sqlite3.Connection:
    """Yeni bağlantı (Row, foreign_keys açık). Şema ilk bağlantıda kurulur. Kapatmak çağıranın işi;
    çoğu yerde baglan() kullan."""
    yol = db_yol()
    yol.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(yol, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    k = str(yol)
    if k not in _KURULU:
        with _KUR_KILIT:
            if k not in _KURULU:
                c.execute("pragma journal_mode=wal")
                c.executescript(SEMA)
                _yukselt(c)
                _KURULU.add(k)
    return c


@contextmanager
def baglan():
    """with baglan() as c: ...  Hata yoksa commit, varsa rollback; her durumda kapatır."""
    c = db()
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def satir(r) -> dict | None:
    return dict(r) if r is not None else None


def kod_ver(c: sqlite3.Connection, proje_id: int) -> str:
    """Proje kodu: OST-<yıl>-<id 4 hane>. Ekleme sonrası çağrılır ve yazılır."""
    kod = f"OST-{datetime.now(TZ).year}-{proje_id:04d}"
    c.execute("update proje set kod=? where id=?", (kod, proje_id))
    return kod


# ---------------- zaman ----------------
def simdi() -> float:
    return time.time()


def bugun() -> date:
    return datetime.now(TZ).date()


def bugun_iso() -> str:
    return bugun().isoformat()


_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def iso_tarih(s) -> str | None:
    """'YYYY-MM-DD' geçerliyse aynısını, değilse None döner."""
    s = str(s or "").strip()
    if not _ISO_RE.fullmatch(s):
        return None
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def gun_sonu(iso: str) -> float:
    """Tarihin İstanbul saatiyle 23:59:59'u (Unix saniye). Cevap son tarihi ve proje bitişi buna göre."""
    d = date.fromisoformat(iso)
    return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=TZ).timestamp()


def gun_ekle(iso: str | None = None, gun: int = 0) -> str:
    d = date.fromisoformat(iso) if iso else bugun()
    return (d + timedelta(days=gun)).isoformat()


def gun_iso(ts: float | None) -> str | None:
    """Unix saniye -> İstanbul takvim günü."""
    return datetime.fromtimestamp(ts, TZ).date().isoformat() if ts else None


AYLAR = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
AYLAR_TAM = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def tarih_tr(iso: str | None) -> str:
    """'2026-12-11' -> '11 Ara 2026' (e-posta ve WhatsApp metinleri için)."""
    if not iso_tarih(iso):
        return iso or ""
    d = date.fromisoformat(iso)
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


# ---------------- biçim ----------------
def sayi_tr(n) -> str:
    """35000 -> '35.000'; 2.5 -> '2,5'."""
    if n is None:
        return "–"
    n = float(n)
    if n.is_integer():
        return f"{int(n):,}".replace(",", ".")
    tam, kes = f"{n:,.2f}".split(".")
    kes = kes.rstrip("0")
    return tam.replace(",", ".") + ("," + kes if kes else "")


PARA_IS = {"TRY": "₺", "USD": "$", "EUR": "€"}


def para_tr(n, birim: str = "TRY") -> str:
    """1250000 -> '₺1.250.000'; 12.5 -> '₺12,50'."""
    if n is None:
        return "–"
    n = float(n)
    if n.is_integer():
        s = f"{int(n):,}".replace(",", ".")
    else:
        tam, kes = f"{n:,.2f}".split(".")
        s = tam.replace(",", ".") + "," + kes
    return PARA_IS.get(birim, "") + s


def kalem_ozet(kalemler: list, n: int = 2) -> str:
    """[{'ad','miktar','birim'}] -> '35.000 adet EPDM conta, 200 kg kauçuk hammadde, 1 kalem daha'."""
    if not kalemler:
        return ""
    ilk = [f"{sayi_tr(k['miktar'])} {k.get('birim') or 'adet'} {k['ad']}" for k in kalemler[:n]]
    if len(kalemler) > n:
        ilk.append(f"{len(kalemler) - n} kalem daha")
    return ", ".join(ilk)


_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def katla(s) -> str:
    """Eşleştirme için: Türkçe küçük harf, aksansız, yalnız harf/rakam ve tek boşluk."""
    s = str(s or "").replace("İ", "i").replace("I", "ı").lower().translate(_KATLA)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[0-9a-z]+", s))


def jyukle(s, vars=None):
    try:
        return json.loads(s) if s else vars
    except (TypeError, ValueError):
        return vars


# ---------------- ayarlar ----------------
AYAR_VARSAYILAN = {
    "eposta_acik": False,      # Gmail gönderimi açık mı
    "adres": "",               # gönderen Gmail adresi
    "ad": "OSTİM Sipariş",     # gönderen adı
    "ostim_eposta": "",        # isteğe bağlı: OSTİM'e yeni proje ve müşteri kararı e-postası
    "wa_acik": True,           # yöneticinin WhatsApp kendine-mesaj bildirimi
    "portal_url": "",          # e-posta bağlantıları için kök adres; boşsa son istekten
    "banka": "",               # müşterinin havale yapacağı hesap
    "iban": "",
    "hesap_ad": "",
    "pesinat": 0,              # başta istenen yüzde (0: istenmez); üretimi durdurmaz, yalnız müşteriye gösterilir
    "itiraz_gun": 10,          # teslimden sonra kaç iş günü sorun bildirilebilir (0: süre yok)
    "ek_tatil": [],            # listede olmayan tatiller (YYYY-AA-GG)
    "sira_saat": 4,            # cevap gelmezse kaç mesai saati sonra sıradaki firma (0: kapalı)
    "sira_oto": False,         # sıradaki firmaya sormadan geçilsin mi
}


def ayar() -> dict:
    a = dict(AYAR_VARSAYILAN)
    try:
        a.update({k: v for k, v in json.loads(ayar_yol().read_text()).items() if k in AYAR_VARSAYILAN})
    except Exception:
        pass
    return a


def ayar_kaydet(yeni: dict) -> dict:
    a = ayar()
    a.update({k: v for k, v in yeni.items() if k in AYAR_VARSAYILAN})
    yol = ayar_yol()
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(a, ensure_ascii=False, indent=1))
    os.chmod(yol, 0o600)
    return a


def eposta_sifre() -> str:
    try:
        return sifre_yol().read_text().strip()
    except Exception:
        return ""


def eposta_sifre_yaz(s: str):
    yol = sifre_yol()
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(s.strip())
    os.chmod(yol, 0o600)


def eposta_sifre_sil():
    try:
        sifre_yol().unlink()
    except FileNotFoundError:
        pass


SON_TABAN = {"url": ""}       # son isteğin kök adresi (portal_url boşsa e-posta bağlantıları için)


def taban_url() -> str:
    return (ayar().get("portal_url") or SON_TABAN["url"] or "").rstrip("/")


def taban_kaydet(request) -> None:
    try:
        SON_TABAN["url"] = str(request.base_url).rstrip("/")
    except Exception:
        pass
