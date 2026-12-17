"""Araştırma ajanı: model adım adım internette arar, sayfa açar, link izler, sonra cevap verir.

Her adımda model tek bir eylem seçer (JSON): ara (Brave/Serper/DDGS API, arama.ara), ac (sayfayı oku; düz
istekle metin gelmezse REA ile gerçek tarayıcıda), cevap. Hangi sorgunun yazılacağına, hangi sayfanın ve
linkin açılacağına model karar verir; kodda kelime listesi yoktur.

Güvenlik: yalnız arama sonuçlarında ya da açılan sayfalarda görülen http(s) adresleri açılır, adres genel
(internet) IP'ye çözülmeli; robots.txt'e uyulur (ag.al), bot koruması / CAPTCHA geçilmez.
"""
import json
import re
import time
import urllib.parse

import ag
import arama

ADIM = 6
SURE = 12                      # saniye; web isteği uzun beklemesin
# "Bilmiyorum / kayıt yok" diyen cevap: hiç arama yapılmadan verilemez
YOK_DEDI = re.compile(r"bulunm[au]|bulamad|bulunam|yer almamakta|yer almıyor|rastlan[ma]|bilgim yok|bilgi yok|kayıt yok|"
                      r"bilmiyorum|ulaşamad|erişemiyorum|sahip değilim|ziyaret edebilir|web sitesini", re.I)
SEMA = {"type": "object", "required": ["eylem", "sorgu", "url", "cevap", "kaynak"], "properties": {
    "eylem": {"type": "string", "enum": ["ara", "ac", "cevap"]},
    "sorgu": {"type": "string"}, "url": {"type": "string"}, "cevap": {"type": "string"},
    "kaynak": {"type": "array", "items": {"type": "string"}}}}

SISTEM = (
    "Sen OSTİM Organize Sanayi Bölgesi asistanının araştırma ajanısın. Kullanıcının son sorusunu doğru cevaplamak "
    "için adım adım çalışırsın; her adımda yalnız bir eylem seçip yalnız JSON döndürürsün:\n"
    "- ara: internette arama yap; sorgu alanına kısa ve net bir arama sorgusu yaz (kurum adını tam yaz).\n"
    "- ac: bir sayfayı aç; url alanına arama sonuçlarında ya da açtığın sayfanın linklerinde gördüğün adresi aynen yaz. "
    "Aradığın bilgi alt sayfadaysa (yönetim, kadro, iletişim gibi) o linki aç.\n"
    "- cevap: bilgiyi bulduysan ya da arama gerekmiyorsa cevabı cevap alanına yaz; kaynak alanına dayandığın sayfa "
    "adreslerini koy.\n"
    "Kurallar: Kişi, unvan, görev, tarih, sayı, adres gibi doğrulanması ya da zamanla değişebilecek bilgiyi aramadan ve "
    "sayfada görmeden verme. Önceki asistan cevapları yanlış olabilir, onlara dayanma. Önce OSTİM'in resmî sitelerine "
    "(ostim.org.tr, ostimteknik.edu.tr ve alt alanları, ostimvakfi.com, ostimteknopark.com.tr gibi) bak. Arama özeti "
    "yetmiyorsa sayfayı aç. Bir kişinin unvanını sayfada yanındaki satırdan oku, başkasıyla karıştırma. Bulamazsan "
    "uydurma, bulamadığını söyle. Bir kişinin şu anki görevini resmî sayfadan göremediysen kesin konuşma: haberlerde böyle geçtiğini, "
    "güncelliğini doğrulayamadığını söyle; görmediğin hâlde resmî kaynakta yazıyor deme. Selamlaşma ve genel sohbet için aramadan cevap ver. OSTİM firma kayıtları verildiyse "
    "firma sorularında yalnız onlara dayan, en fazla 6 firma adı ver. Kayıtlarda firma sitesi alıntısı varsa ve soruya cevap "
    "veriyorsa önce onu kullan, kullandığın sayfa adreslerini kaynak alanına yaz; alıntı soruyla ilgisizse yok say. Kayıtlarda "
    "uygun firma çıkmazsa \"yok\" deme; \"kayıtlarımızda bulamadım\" de ve varsa en yakın işi yapanları ayrıca belirt. "
    "\"Verilen kayıtlar\", \"alıntı\", \"listelenen\" gibi sözler kullanma; kullanıcı kayıtları görmüyor.\n"
    "JSON alanları her zaman: eylem, sorgu, url, cevap (metin), kaynak (adres listesi); kullanmadığın alanı boş bırak.\n"
    "Cevap: Türkçe (ç, ğ, ı, ö, ş, ü harflerini doğru yaz), kısa (en fazla 4-5 cümle), sesli okunabilir; madde işareti, tablo, emoji, link yazma. "
    "Günlük konuşur gibi, doğal ve sade yaz; resmî yazı dili kullanma: \"bulunmaktadır\", \"bünyesinde\", \"şunlardır\", \"yer almaktadır\" yerine "
    "\"var\", \"içinde\", \"örneğin\" de. Kayıtlardaki etiketleri (KÜME, toplam, örnek üye, kendi yapıyor) aynen kopyalama, cümleye çevir. "
    "Tamamı büyük harfli firma adlarını baş harfi büyük yaz. Örnek: \"OSTİM'de bu alanda 170 firma var, İŞİM kümesinde toplanıyorlar. "
    "Kendi üretimini yapanlardan birkaçı Özteknik, Başkent Radyatör ve Pi Makina.\"")


def _genel(host: str) -> bool:
    import ipaddress
    import socket
    try:
        return all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(host, None))
    except Exception:
        return False


def _norm(u: str) -> str:
    return u.strip().split("#")[0].rstrip("/")


def _metin_linkler(html: str, taban: str) -> tuple[str, str, list]:
    """(başlık, sayfa metni, [(link yazısı, adres)]). Menü/üst/alt bant HTML'in kendi etiketinden atılır."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    baslik = " ".join(soup.title.get_text(" ").split())[:140] if soup.title else ""
    linkler, gor = [], set()
    for a in soup.find_all("a", href=True):
        u = urllib.parse.urljoin(taban, a["href"])
        if not u.startswith(("http://", "https://")) or _norm(u) in gor or _norm(u) == _norm(taban):
            continue
        y = " ".join((a.get_text(" ") or a.get("title") or "").split())[:60]
        if y:
            gor.add(_norm(u))
            linkler.append((y, u.split("#")[0]))
    for t in soup(["script", "style", "noscript", "svg", "template", "form", "head", "iframe"]):
        t.decompose()
    tam = soup.get_text("\n")
    for t in soup.find_all(["nav", "header", "footer"]):
        try:
            if len(t.get_text(" ")) < 0.6 * len(tam):
                t.decompose()
        except Exception:
            pass
    satir = [" ".join(x.split()) for x in soup.get_text("\n").split("\n")]
    metin = "\n".join(x for x in satir if x)
    if len(metin) < 200:
        metin = "\n".join(x for x in (" ".join(y.split()) for y in tam.split("\n")) if x)
    return baslik, metin, linkler


AC_SURE = 5                     # saniye: bir sayfanın açılması sohbeti bundan uzun bekletemez
_yavas: dict[str, float] = {}   # alan adı -> ne zamana kadar denenmesin


def _alan(url: str) -> str:
    h = (urllib.parse.urlsplit(url).hostname or "").split(".")
    return ".".join(h[-3:] if len(h) > 2 and h[-1] == "tr" else h[-2:])


def _sayfa_sureli(url: str) -> dict:
    """_sayfa, ama en çok AC_SURE saniye; cevap vermeyen alan adı 1 saat yeniden denenmez."""
    import queue
    import threading
    yok = {"hata": "site şu an cevap vermiyor; bu siteyi bir daha açma, arama sonuçlarındaki özetlerden cevapla"}
    if _yavas.get(_alan(url), 0) > time.time():
        return yok
    q: queue.Queue = queue.Queue()

    def is_():
        try:
            q.put(_sayfa(url))
        except Exception as e:
            q.put({"hata": type(e).__name__})
    threading.Thread(target=is_, daemon=True).start()
    try:
        return q.get(timeout=AC_SURE)
    except queue.Empty:
        _yavas[_alan(url)] = time.time() + 3600
        return yok


def _sayfa(url: str) -> dict:
    """Sayfayı okur: önce düz istek, metin çok azsa REA (gerçek tarayıcı)."""
    html, son, hata = "", url, ""
    try:
        y = ag.al(url, zaman=10)
        html, son = y.metin, y.son
    except ag.Engel as e:
        return {"hata": f"site izin vermiyor ({e})"}
    except Exception as e:
        hata = f"{type(e).__name__}"
        if "timed out" in str(e):              # sunucu hiç cevap vermiyor: tarayıcı da açamaz
            _yavas[_alan(url)] = time.time() + 3600
            return {"hata": "site şu an cevap vermiyor"}
    baslik, metin, ln = _metin_linkler(html, son) if html else ("", "", [])
    if len(metin) < 300:                       # betikle yüklenen sayfa: gerçek tarayıcıda dene
        try:
            import tarayici
            r = tarayici.ac(url, zaman=40, kilit_bekle=20)
            if r.ok and r.html:
                baslik, metin, ln = _metin_linkler(r.html, r.son_url or url)
                son = r.son_url or son
            elif r.engel:
                return {"hata": "sayfa bot doğrulaması gösterdi; geçilmedi"}
        except Exception:
            pass
    if not metin:
        return {"hata": hata or "sayfadan metin alınamadı"}
    return {"url": son, "baslik": baslik, "metin": metin, "linkler": ln}


SOHBET = re.compile(r"^\W*(?:merhaba|selam|günaydın|iyi (?:günler|akşamlar|geceler)|nasılsın|naber|teşekkür|sağ ?ol|tamam|görüşürüz)\b", re.I)
RESMI = ("ostimteknik.edu.tr", "ostim.org.tr", "ostimvakfi.com", "ostimteknopark.com.tr", "ostimsavunma.org")


DOLGU = re.compile(r"\b(?:ad[ıi]nda|isimli|diye|biri(?:si)?|var ?m[ıi]|kim(?:dir|di)?|acaba|peki|bana|söyle(?:r misin)?|lütfen|nedir|ne)\b|[?!]", re.I)


def _sade(soru: str) -> str:
    """Arama sorgusu: "ostimde X adında biri var mı" -> "ostim X". Dolgu sözler sonuçları bozuyor."""
    s = re.sub(r"\bostim['’]?(?:de|da|in|deki|daki)\b", "OSTİM", soru, flags=re.I)
    s = " ".join(DOLGU.sub(" ", s).split())
    return s if len(s) > 3 else soru


def _on_arama(soru: str, sure: float = 7.0) -> tuple[str, dict]:
    """Model düşünmeden önce: soruyu internette arar, çıkan ilk iki resmî sayfayı aynı anda okur.
    (gözlem metni, {adres: başlık}). Süre dolarsa eldekiyle döner; hata sohbeti durdurmaz."""
    from concurrent.futures import ThreadPoolExecutor, wait
    bas, gor, sat = time.time(), {}, []
    hv = ThreadPoolExecutor(max_workers=3)
    try:
        sonuc = hv.submit(arama.ara, soru[:200]).result(timeout=sure).get("sonuclar", [])[:8]
        for i, x in enumerate(sonuc, 1):
            gor[_norm(x["url"])] = x.get("baslik", "") or x["url"]
            sat.append(f"{i}. {x.get('baslik', '')[:100]}\n   {x['url']}\n   {' '.join([x.get('ozet', '')] + x.get('ek', []))[:300]}")

        def oku(u):
            y = ag.al(u, zaman=5)
            return _metin_linkler(y.metin, y.son)
        resmi = [x["url"] for x in sonuc if (urllib.parse.urlsplit(x["url"]).hostname or "").endswith(RESMI)
                 and _yavas.get(_alan(x["url"]), 0) < time.time()][:2]
        isler = {hv.submit(oku, u): u for u in resmi}
        wait(isler, timeout=max(0.5, min(1.5, sure - (time.time() - bas))))
        for f, u in isler.items():
            if f.done() and not f.exception() and len(f.result()[1]) > 100:
                b, metin, ln = f.result()
                for y, v in ln:
                    gor.setdefault(_norm(v), y)
                sat.append(f"Sayfa içeriği ({u}, {b}):\n{metin[:2500]}\nLinkler: " + "; ".join(f"{y} → {v}" for y, v in ln[:25])[:1200])
    except Exception as e:
        print("ön arama olmadı:", type(e).__name__, flush=True)
    finally:
        hv.shutdown(wait=False, cancel_futures=True)
    print(f"ön arama {time.time() - bas:.1f}s, {len(sat)} parça", flush=True)
    return "\n".join(sat), gor


def calis(soru: str, onceki_sorular: list, firma: str, sohbet, konu: str = "", son_yanit: str = "") -> str | None:
    """sohbet(messages, sema) -> str (JSON). Cevap metni (+ Kaynaklar bloğu) ya da None (model yanıt vermedi)."""
    bas = time.time()
    giris = []
    if onceki_sorular:
        giris.append("Kullanıcının önceki soruları:\n" + "\n".join("- " + x for x in onceki_sorular[-5:]))
    if firma:
        giris.append("Soruyla ilgili OSTİM firma kayıtları:\n" + firma)
    giris.append("Son soru: " + soru)
    if konu:
        giris.append(f"Bu bir devam sorusudur. Konusu önceki sorudaki kişi, firma ya da kurumdur: \"{konu}\". Yalnız onun hakkında "
                     "cevap ver; aramada onun adını yaz. Sonuçlar başka bir kişiyi anlatıyorsa onu anlatma. İstenen bilgi (ödül gibi) "
                     "onun hakkında bulunamıyorsa bulduğunu söyle, gerisini bulamadığını belirt."
                     + (f"\nÖnceki cevabın (yanlış olabilir): {son_yanit}" if son_yanit else ""))
    mesaj = [{"role": "system", "content": SISTEM}, {"role": "user", "content": "\n\n".join(giris)}]
    gorulen: dict[str, str] = {}               # adres -> başlık (açılabilir adresler)
    acilan: dict[str, str] = {}
    arsiv: dict[str, str] = {}                 # firma kayıtlarındaki site alıntıları: kaynak gösterilebilir, açılabilir
    for m in re.finditer(r'^- (.+?): ".*" \(sayfa: (\S+?)\)', firma or "", re.M):
        arsiv[_norm(m.group(2))] = gorulen[_norm(m.group(2))] = m.group(1)
    on: dict[str, str] = {}                    # ön aramada görülen adresler: kaynak gösterilebilir
    if not arsiv and "KÜME " not in (firma or "") and not SOHBET.search(soru):  # kendi kaydımızda karşılığı varsa internete gerek yok
        metin, on = _on_arama(_sade(konu or soru))
        if metin:
            gorulen.update(on)
            mesaj[1]["content"] += ("\n\nBu soru için internette şimdi yapılan aramanın sonuçları (cevap buradaysa hemen cevapla, "
                                    "eksikse ara ya da ac ile devam et; eski tarihli bilgiye karşı resmî sayfayı esas al, kaynak olarak da varsa resmî sayfayı yaz):\n" + metin)
    son_cevap = None
    arandi = uyarildi = False
    for adim in range(ADIM):
        kalan = ADIM - adim
        if kalan == 1 or time.time() - bas > SURE:
            mesaj.append({"role": "user", "content": "Son adım: artık cevap eylemini seç ve eldeki bilgiyle cevapla."})
        # eski gözlemleri kısalt: bağlam penceresi küçük
        for m in mesaj[2:-2]:
            if m["role"] == "user" and m["content"].startswith("Gözlem") and len(m["content"]) > 900:
                m["content"] = m["content"][:900] + " …(kısaltıldı)"
        t = time.time()
        ham = sohbet(mesaj, SEMA)
        sm = time.time() - t
        if not ham:
            return son_cevap
        try:
            k = json.loads(ham)
        except ValueError:
            m = re.search(r"\{.*\}", ham, re.S)
            try:
                k = json.loads(m.group(0)) if m else {}
            except ValueError:
                k = {}
        eylem = k.get("eylem")
        mesaj.append({"role": "assistant", "content": json.dumps(k, ensure_ascii=False)})
        if eylem == "cevap" and not (arandi or uyarildi or arsiv or on) and kalan > 2 and YOK_DEDI.search(k.get("cevap") or ""):
            uyarildi = True
            mesaj.append({"role": "user", "content": "Gözlem: kendin henüz arama yapmadın; bunu yapmadan bulunamadı denemez. Şimdi ara "
                          "eylemini seç, sorguya kurumun ve birimin tam adını yaz. Özet yetmezse resmî sayfayı aç."})
            print(f"ajan {adim + 1}: aramadan yok dedi, aramaya yollandı model {sm:.1f}s", flush=True)
            continue
        if eylem == "cevap" or kalan == 1 or time.time() - bas > SURE + 20:
            print(f"ajan {adim + 1}: cevap model {sm:.1f}s, toplam {time.time() - bas:.1f}s", flush=True)
            cevap = (k.get("cevap") or "").strip()
            if not cevap:
                return None
            kay = [((acilan.get(_norm(str(u))) or arsiv.get(_norm(str(u))) or on[_norm(str(u))]), str(u).strip()) for u in k.get("kaynak") or []
                   if _norm(str(u)) in acilan or _norm(str(u)) in on or (_norm(str(u)) in arsiv and      # yalnız cevapta adı geçen firmanın sayfası
                                                  arama._katla(arsiv[_norm(str(u))]).split()[0] in arama._katla(cevap))]
            if not kay and acilan:            # model açtığı sayfadan farklı yazdıysa: son açılan sayfa
                u = list(acilan)[-1]
                kay = [(acilan[u], u)]
            if kay:
                cevap += "\n\nKaynaklar:\n" + "\n".join(f"{b.replace('|', '–')} | {u}" for b, u in kay[:4])
            return cevap
        if eylem == "ara" and (k.get("sorgu") or "").strip():
            arandi = True
            try:
                r = arama.ara(k["sorgu"].strip()[:200])
                sat = []
                for i, x in enumerate(r.get("sonuclar", [])[:8], 1):
                    gorulen[_norm(x["url"])] = x.get("baslik", "")
                    oz = " ".join([x.get("ozet", "")] + x.get("ek", []))[:300]
                    sat.append(f"{i}. {x.get('baslik', '')[:100]}\n   {x['url']}\n   {oz}")
                gozlem = "Gözlem (arama sonuçları):\n" + ("\n".join(sat) or "Sonuç yok.")
            except Exception as e:
                gozlem = f"Gözlem: arama yapılamadı ({type(e).__name__}). Başka sorgu dene ya da eldekiyle cevapla."
        elif eylem == "ac" and (k.get("url") or "").strip():
            u = k["url"].strip()
            p = urllib.parse.urlsplit(u)
            if _norm(u) not in gorulen and _norm(u) not in acilan:
                gozlem = "Gözlem: bu adres sonuçlarda ya da sayfa linklerinde yok; yalnız gördüğün adresleri açabilirsin."
            elif p.scheme not in ("http", "https") or not p.hostname or not _genel(p.hostname):
                gozlem = "Gözlem: bu adres açılamaz."
            else:
                s = _sayfa_sureli(u)
                if s.get("hata"):
                    gozlem = f"Gözlem: sayfa açılamadı ({s['hata']}). Başka sonuç ya da link dene."
                else:
                    acilan[_norm(u)] = acilan[_norm(s["url"])] = s["baslik"] or u
                    for y, v in s["linkler"]:
                        gorulen.setdefault(_norm(v), y)
                    ln = "\n".join(f"- {y} → {v}" for y, v in s["linkler"][:70])
                    gozlem = (f"Gözlem (sayfa: {s['url']}, başlık: {s['baslik']}):\n{s['metin'][:4500]}\n\n"
                              f"Sayfadaki linkler:\n{ln[:2500]}")
        else:
            gozlem = "Gözlem: geçersiz eylem. ara, ac ya da cevap seç ve gerekli alanı doldur."
        mesaj.append({"role": "user", "content": gozlem})
        print(f"ajan {adim + 1}: {eylem} model {sm:.1f}s, araç {time.time() - t - sm:.1f}s | "
              f"{(k.get('sorgu') or k.get('url') or '')[:90]}", flush=True)
    return son_cevap
