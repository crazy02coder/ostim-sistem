"""OSTİM Teknik Üniversitesi görevlileri: üniversitenin kendi kadro sayfalarından okunan kayıt.

Üniversitenin sitesi sunucudan açılmıyor; internet aramasındaki eski haberler de eski başkanı/dekanı gösteriyor.
Bu yüzden görev soruları önce buradan cevaplanır. Kayıtta olmayan birim için internet araması sürer.
Görev değişince KADRO ve OKUNDU elle güncellenir.
"""
import re

import sp_veri as V

OKUNDU = "14.12.2026"
_A = "https://{}.ostimteknik.edu.tr/{}"
# (soruda aranan iz, birim, görev, kişi, sayfa)
KADRO = [
    (r"yapay ?zeka", "Yapay Zeka Mühendisliği", "Bölüm Başkanı", "Dr. Öğr. Üyesi Gülsüm Kayabaşı Koru", _A.format("mfyapayzeka", "academic-staff")),
    (r"yazilim", "Yazılım Mühendisliği", "Bölüm Başkanı", "Prof. Dr. Meltem Eryılmaz", _A.format("mfyazilim", "prof-dr-meltem-eryilmaz-bolum-baskan")),
    (r"bilgisayar muh", "Bilgisayar Mühendisliği", "Bölüm Başkanı", "Dr. Öğr. Üyesi Ahmet Özdil", _A.format("mfbilgisayar", "akademik-kadro-yeni")),
    (r"elektrik|elektronik", "Elektrik-Elektronik Mühendisliği", "Bölüm Başkanı", "Prof. Dr. İsmail Hakkı Altaş", _A.format("mfelektrik", "akademik-kadro")),
    (r"endustri", "Endüstri Mühendisliği (Türkçe)", "Bölüm Başkanı", "Doç. Dr. Adnan Abdulvahitoğlu", _A.format("mfendustri", "tr/akademik-kadro")),
    (r"makin[ae]", "Makine Mühendisliği", "Bölüm Başkanı", "Prof. Dr. Demiral Akbar", _A.format("mfmm", "academic-staff")),
    (r"nano", "Nanoteknoloji Mühendisliği", "Bölüm Başkanı", "Dr. Öğr. Üyesi Pelin Tören Özgün", _A.format("mfnanoteknoloji", "akademik-kadro")),
]
DEKAN = ("Mühendislik Fakültesi", "Dekanı", "Prof. Dr. Serdar Müldür", _A.format("mf", "yonetim"))
REKTOR = ("Rektörlüğü", "Rektör", "Prof. Dr. Murat Yülek", "https://www.ostimteknik.edu.tr/rektorluk")
BASKA = re.compile(r"yardimci|\beski\b|onceki|odtu|hacettepe|\bgazi\b|bilkent|\bitu\b|\bytu\b|baskent|cankaya|atilim|\btobb\b|yildirim beyazit")


def baglam(q: str) -> str:
    b = V.katla(q)
    if BASKA.search(b) or ("universite" in b and "ostim" not in b):
        return ""
    satir = []
    if re.search(r"bolum\w* (?:bask|sef)|muhendisli\w* bask|program\w* bask", b):
        satir = [k[1:] for k in KADRO if re.search(k[0], b)]
    elif "dekan" in b and "muhendis" in b:
        satir = [DEKAN]
    elif "rektor" in b:
        satir = [REKTOR]
    if not satir:
        return ""
    return (f"OSTİM Teknik Üniversitesi'nin kendi kadro sayfalarından ({OKUNDU} tarihinde okundu). Cevabı yalnız buradan ver, "
            "kişiyi başkasıyla değiştirme, görev süresi gibi burada yazmayan bir şey ekleme, sayfa adresini kaynak alanına yaz:\n"
            + "\n".join(f'- OSTİM Teknik Üniversitesi {birim}: "{gorev}: {kisi}" (sayfa: {u})' for birim, gorev, kisi, u in satir))
