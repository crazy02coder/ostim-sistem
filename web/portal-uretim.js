/* OSTİM sipariş portalı: firmanın üretim ekranı, acil iş ekranı ve müşterinin takip bölümü.
   portal.js'ten önce yüklenir; yardımcılar P torbasından gelir. */
(() => {
  "use strict";

  window.PT_URETIM = P => {
    const { $, $$, S, esc, ik, api, alan, alanHata, formHata, hatalariTemizle, ilkHata, dugmeYukle, formIsle, bugun, tarihMi, sayiOku, sayiYaz, baslikHtml, geriHtml, yuklemeHata, hataTost, duyur, sayfaHazir, ozetGecikmeli, ilgili } = P;

    const SEBEPLER = ["Kapasite yetmedi", "Makine arızası", "Malzeme gelmedi", "Personel eksik"];
    const BASKA = "Başka sebep";
    const KAYIT_IK = { basladi: "oynat", ilerleme: "gosterge", hazir: "tik", sevk: "kamyon", teslim: "tik", tarih: "takvim", sorun: "uyari", sorun_kapandi: "tik", foto: "kamera", devir_cikti: "takas", devir_girdi: "takas", not: "sohbet", geri: "geri", yedek: "takas", musteri_tarih: "takvim", teslim_sorun: "uyari", teslim_cozum: "tik", iade: "geri", takip: "kamyon", ostimde: "paket", musteriye: "kamyon", ostim_sorun: "uyari", ostim_cozum: "tik" };
    const OLAY_IK = { onay: "tik", uretim: "fabrika", hazir: "tik", yolda: "kamyon", teslim: "tik", tarih: "takvim", foto: "kamera", sorun: "uyari", iade: "geri" };
    const say = n => Number(n) || 0;
    const yuvarla = n => Math.round(n * 1000) / 1000;
    const adetYaz = (n, birim) => `${S.sayi(n)} ${birim || "adet"}`;
    const yarisi = p => (Number.isInteger(say(p.atanan)) ? Math.ceil(say(p.atanan) / 2) : yuvarla(say(p.atanan) / 2));
    const gonderilmeyen = p => Math.max(0, yuvarla(say(p.biten) - say(p.sevk_adet)));
    const pasif = d => d?.getAttribute("aria-disabled") === "true";

    // Yalnız değişen parçayı yazar; içindeki odak, aynı işi yapan yeni düğmeye geçer.
    function parcaYaz(el, html) {
      if (!el || el._ptHtml === html) return false;
      const odak = el.contains(document.activeElement) ? document.activeElement : null;
      const anahtar = odak?.dataset?.is || "";
      el._ptHtml = html;
      el.innerHTML = html;
      if (odak) {
        const yeni = (anahtar && el.querySelector(`[data-is="${CSS.escape(anahtar)}"]`)) || el.querySelector("button,a[href]");
        yeni?.focus({ preventScroll: true });
      }
      S.canlandir(el);
      return true;
    }

    // ---------------- fotoğraf penceresi ----------------
    function fotoAc(liste, bas) {
      if (!liste.length) return;
      let i = Math.max(0, bas);
      const onceki = document.activeElement, d = document.createElement("dialog"), cok = liste.length > 1;
      d.className = "pt-u-foto-pencere";
      d.setAttribute("aria-label", "Fotoğraf");
      d.innerHTML = `<div class="pt-u-foto-ust"><span data-sira aria-live="polite"></span><button type="button" class="pt-u-foto-dug" data-kapat aria-label="Kapat">${ik("kapat")}</button></div>
        <div class="pt-u-foto-orta"><img alt=""></div>
        <div class="pt-u-foto-alt"><p data-yazi></p>${cok ? '<div><button type="button" class="dug" data-yon="-1">Önceki</button><button type="button" class="dug" data-yon="1">Sonraki</button></div>' : ""}</div>`;
      const goster = () => {
        const f = liste[i], yazi = [f.kalem_ad, f.notu].filter(Boolean).join(": ");
        const img = $("img", d);
        img.src = f.buyuk;
        img.alt = yazi || "Üretim fotoğrafı";
        $("[data-sira]", d).textContent = cok ? `${i + 1} / ${liste.length}` : "";
        $("[data-yazi]", d).textContent = [yazi, S.tarihSaat(f.zaman)].filter(Boolean).join(", ");
      };
      const git = y => { i = (i + y + liste.length) % liste.length; goster(); };
      const kapat = () => d.close();
      d.addEventListener("click", ev => {
        const b = ev.target.closest("button");
        if (b?.dataset.yon) git(Number(b.dataset.yon));
        else if (b || ev.target === d || ev.target.classList.contains("pt-u-foto-orta")) d.close();
      });
      d.addEventListener("keydown", ev => {
        if (!cok || (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft")) return;
        ev.preventDefault();
        git(ev.key === "ArrowRight" ? 1 : -1);
      });
      window.addEventListener("hashchange", kapat);
      d.addEventListener("close", () => { window.removeEventListener("hashchange", kapat); d.remove(); if (onceki?.isConnected) onceki.focus(); }, { once: true });
      goster();
      document.body.append(d);
      d.showModal();
      $("[data-kapat]", d).focus();
    }
    const fotoDugme = (f, i) => `<button type="button" class="pt-u-foto-ac" data-is="foto-${f.id}" data-foto="${i}" aria-label="${esc(`${[f.kalem_ad, f.notu].filter(Boolean).join(": ") || "Üretim fotoğrafı"}, ${S.tarih(f.zaman)}; büyüt`)}"><img src="${esc(f.kucuk)}" alt="" loading="lazy"></button>`;

    // ---------------- müşterinin ve firmanın gönderim işlemleri ----------------
    const dijitalMi = t => Boolean(S.TUR[t]?.dijital);
    const webMi = v => /^https?:\/\/\S+$/i.test(v);
    const sevkGonder = (yol, id, veri) => api(`/api/portal/${yol}/${Number(id)}`, { veri });
    async function bekleyerek(d, is, hata) {
      if (pasif(d)) return;
      dugmeYukle(d, true);
      try { await is(); } catch (h) { hataTost(h, hata); }
      finally { if (d.isConnected) dugmeYukle(d, false); }
    }
    // Sorun penceresi ayrı durur; sayfa canlı yenilense de yazılan silinmez.
    function sorunAc(s, sonra) {
      const encok = say(s.bekleyen) || say(s.bildirilebilir);
      const dij = dijitalMi(s.tur), birim = s.birim || "adet", onceki = document.activeElement, d = document.createElement("dialog");
      const turler = dij ? [["yanlis", "Yanlış ya da kusurlu"], ["eksik", "Eksik"]] : [["eksik", "Eksik geldi"], ["hasarli", "Hasarlı geldi"], ["yanlis", "Yanlış ya da kusurlu geldi"]];
      d.className = "sp-onay pt-u-sorun-pen";
      d.setAttribute("aria-label", dij ? "Düzeltme isteyin" : "Sorunu bildirin");
      d.innerHTML = `<form class="sp-onay-ic" novalidate>
        <div class="sp-onay-bas"><h2>${dij ? "Ne düzeltilsin?" : "Teslimatta sorun ne?"}</h2></div>
        <p>${esc(`${adetYaz(s.adet, birim)} ${s.kalem_ad}`)}. ${dij ? "Yazdığınız OSTİM'e gider, düzeltilmiş hâli size yeniden gönderilir." : "OSTİM'e hemen haber gider. Yeniden gönderim ya da iade için karar verilince burada görürsünüz."}</p>
        <fieldset class="pt-u-sebep"><legend>Sorunun türü</legend>${turler.map(([v, ad]) => `<label><input type="radio" name="tur" value="${v}"><span>${ad}</span></label>`).join("")}</fieldset><span class="pt-alan-hata" data-hata="tur"></span>
        ${alan({ ad: "adet", etiket: `Kaç ${birim} sorunlu?`, deger: encok === 1 || dij ? sayiYaz(encok) : "", ipucu: `En çok ${adetYaz(encok, birim)}. Kalanı ${dij ? "kabul edilmiş" : "sağlam teslim alınmış"} sayılır.`, gerekli: true, oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
        ${alan({ ad: "metin", etiket: dij ? "Ne değişsin?" : "Kısaca anlatın", satir: 3, ipucu: dij ? "" : "Örnek: İki kutu ezilmiş, flanşların yüzeyi çizik.", oz: 'maxlength="1000"' })}
        ${dij ? "" : `<label class="pt-u-foto-sec"><span>Fotoğraf ekleyin (isteğe bağlı, en çok 6)</span><input type="file" name="foto" accept="image/jpeg,image/png,image/webp" multiple></label>`}
        <p class="pt-form-hata" role="alert" data-form-hata></p>
        <div class="sp-onay-dug"><button type="button" class="dug" data-kapat>Vazgeç</button><button type="submit" class="dug ana" data-bekle="Gönderiliyor…">${dij ? "Düzeltme iste" : "Sorunu bildir"}</button></div></form>`;
      const f = $("form", d), kapat = () => d.close();
      window.addEventListener("hashchange", kapat);
      d.addEventListener("close", () => { window.removeEventListener("hashchange", kapat); d.remove(); if (onceki?.isConnected) onceki.focus(); }, { once: true });
      $("[data-kapat]", d).onclick = kapat;
      f.addEventListener("submit", async ev => {
        ev.preventDefault();
        hatalariTemizle(f);
        const tur = f.elements.tur.value, a = sayiOku(f.elements.adet.value), metin = f.elements.metin.value.trim();
        if (!tur) alanHata(f, "tur", "Sorunun türünü seçin.");
        if (!(a > 0 && a <= encok)) alanHata(f, "adet", `En çok ${adetYaz(encok, birim)} yazın.`);
        if (tur && tur !== "eksik" && metin.length < 3) alanHata(f, "metin", "Sorunu bir cümleyle anlatın.");
        if (ilkHata(f)) return;
        await formIsle(f, async () => {
          const r = await sevkGonder("sevkiyat", s.id, { islem: "sorun", tur, adet: a, metin });
          const fotolar = [...(f.elements.foto?.files || [])].slice(0, 6);
          let yuklenmedi = 0;
          for (const dosya of r?.sorun_id ? fotolar : []) {
            const fd = new FormData(); fd.append("dosya", dosya);
            try { await api(`/api/portal/teslim-sorun/${Number(r.sorun_id)}/foto`, { veri: fd }); } catch { yuklenmedi++; }
          }
          kapat();
          if (yuklenmedi) S.tost({ baslik: `${yuklenmedi} fotoğraf yüklenemedi`, metin: "JPG, PNG ya da WEBP, en çok 15 MB olmalı.", tur: "hata" });
          S.tost({ baslik: dij ? "Düzeltme isteğiniz iletildi" : "Sorun OSTİM'e iletildi", metin: "Karar verilince size haber gelecek.", tur: "basari" });
          sonra?.();
        });
      });
      document.body.append(d);
      d.showModal();
      $("input[name=tur]", d).focus();
    }
    const sevkListe = (l, ops) => `<ul class="sp-svler">${l.map(s => `<li>${S.sevkiyat(s, ops)}</li>`).join("")}</ul>`;
    const svDug = (is, id, ikon, yazi, ana = false) => `<button type="button" class="dug${ana ? " ana" : ""}" data-sv="${is}" data-no="${Number(id)}" data-is="sv-${is}-${Number(id)}" data-bekle="Kaydediliyor…">${ik(ikon)}${yazi}</button>`;
    const musteriSevk = (l, yazabilir) => sevkListe(l, {
      kim: "musteri",
      dugme: s => {
        if ((yazabilir || s.itiraz?.acik) && !(say(s.bekleyen) > 0) && say(s.bildirilebilir) > 0) return `<div class="sp-sv-dug">${svDug("sorun", s.id, "uyari", dijitalMi(s.tur) ? "Düzeltme istiyorum" : "Üründe sorun var")}</div>`;
        if (!yazabilir || !(say(s.bekleyen) > 0)) return "";
        const dij = dijitalMi(s.tur), kismi = say(s.bekleyen) < say(s.adet);
        return `<div class="sp-sv-dug">${svDug("teslim", s.id, "tik", `${dij ? "Kabul ediyorum" : "Teslim aldım"}${kismi ? ` (${esc(adetYaz(s.bekleyen, s.birim))})` : ""}`, true)}${svDug("sorun", s.id, "uyari", dij ? "Düzeltme istiyorum" : "Sorun var")}</div>`;
      },
      sorunDugme: t => (t.iade === "bekliyor" ? `<p class="alt">Sorunlu ürünü kargoya verince buradan haber verin. Adresi bilmiyorsanız OSTİM'e mesaj yazın.</p><div class="sp-sv-dug">${svDug("iade_gonder", t.id, "kamyon", "İadeyi gönderdim", true)}</div>` : ""),
    });
    const firmaSevk = (l, salt) => sevkListe(l, {
      kim: "firma",
      dugme: s => (!salt && say(s.bekleyen) > 0 && (!s.aktarma || s.yer === "ostime") ? `<div class="sp-sv-dug">${svDug("takip", s.id, "duzenle", dijitalMi(s.tur) ? "Bağlantıyı değiştir" : s.takip ? "Kargo numarasını düzelt" : "Kargo numarası ekle")}</div>` : ""),
      sorunDugme: t => (t.iade === "firmaya" ? `<div class="sp-sv-dug">${svDug("iade_al", t.id, "tik", "İadeyi teslim aldık", true)}</div>` : ""),
    });
    async function sevkTikla(d, l, sonra) {
      const is = d.dataset.sv, no = Number(d.dataset.no), s = l.find(x => Number(x.id) === no);
      if (is === "sorun") { if (s) sorunAc(s, sonra); return; }
      if (is === "teslim") {
        if (!s) return;
        const dij = dijitalMi(s.tur), ne = `${adetYaz(s.bekleyen, s.birim)} ${s.kalem_ad}`;
        if (!(await S.onay({ baslik: dij ? "İşi kabul ediyor musunuz?" : "Teslim aldınız mı?", metin: dij ? `${ne} kabul edilmiş sayılır.` : `${ne} eksiksiz ve sağlam geldi olarak kaydedilir. Eksik ya da hasarlı varsa önce “Sorun var”a basın.`, evet: dij ? "Kabul ediyorum" : "Teslim aldım", hayir: "Vazgeç" }))) return;
        await bekleyerek(d, async () => { await sevkGonder("sevkiyat", no, { islem: "teslim" }); S.tost({ baslik: dij ? "İşi kabul ettiniz" : "Teslim aldığınız kaydedildi", tur: "basari" }); sonra?.(); }, "Kaydedilemedi");
      } else if (is === "iade_gonder") {
        const v = await S.onay({ baslik: "İadeyi kargoya verdiniz mi?", metin: "Ürün OSTİM'e geri gelir. OSTİM'e hemen haber gider.", evet: "İadeyi gönderdim", hayir: "Vazgeç", alan: { etiket: "Kargo takip numarası", en: 80 } });
        if (v === false) return;
        await bekleyerek(d, async () => { await sevkGonder("teslim-sorun", no, { islem: is, takip: v === true ? "" : v }); S.tost({ baslik: "İade yolda", tur: "basari" }); sonra?.(); }, "Kaydedilemedi");
      } else if (is === "iade_al") {
        if (!(await S.onay({ baslik: "İade elinize ulaştı mı?", metin: "OSTİM'in size gönderdiği iade ürünü teslim aldığınız kaydedilir.", evet: "Teslim aldık", hayir: "Vazgeç" }))) return;
        await bekleyerek(d, async () => { await sevkGonder("teslim-sorun", no, { islem: is }); S.tost({ baslik: "İade alındı", tur: "basari" }); sonra?.(); }, "Kaydedilemedi");
      } else if (is === "takip" && s) {
        const dij = dijitalMi(s.tur);
        const v = await S.onay({ baslik: dij ? "Yeni teslim bağlantısı" : "Kargo ya da irsaliye no", metin: `${s.takip ? `Şu an yazan: ${s.takip}. ` : ""}${dij ? "Müşteri" : "OSTİM"} de görür.`, evet: "Kaydet", hayir: "Vazgeç", alan: { etiket: dij ? "Bağlantı (https://…)" : "Numara", zorunlu: true, enaz: 2, en: dij ? 500 : 80 } });
        if (!v || v === true) return;
        if (dij && !webMi(v)) { S.tost({ baslik: "Bağlantı geçersiz", metin: "http:// ya da https:// ile başlamalı.", tur: "hata" }); return; }
        await bekleyerek(d, async () => { await sevkGonder("sevkiyat", no, { islem: is, takip: v }); S.tost({ baslik: "Kaydedildi", tur: "basari" }); sonra?.(); }, "Kaydedilemedi");
      }
    }

    // ---------------- firma: pay kartı ----------------
    function payCip(p) {
      if (p.durum === "yolunda") return `<span class="cip${p.asama === "hazir" ? " yesil" : ""}">${esc(S.UASAMA[p.asama] || "Yolunda")}</span>`;
      return S.uretimCip(p.durum);
    }
    function payBilgi(p) {
      const kapandi = p.asama === "sevk" || p.asama === "teslim", yolda = Math.max(0, yuvarla(say(p.sevk_adet) - say(p.teslim_adet)));
      const satir = [];
      if (p.teslim) satir.push(`<span class="pt-u-tarih">${ik("takvim")}<span>Teslim: <b>${esc(S.tarih(p.teslim))}</b></span>${kapandi ? "" : S.tarihCip(p.teslim)}</span>`);
      if (p.tahmini && !kapandi) satir.push(`<span class="pt-u-tarih">${ik("saat")}<span>Yeni bitiş tarihiniz: <b>${esc(S.tarih(p.tahmini))}</b>${p.teslim && p.tahmini < p.teslim ? " (erken)" : ""}</span></span>`);
      if (yolda > 0 && p.asama !== "sevk") satir.push(`<span class="pt-u-tarih">${ik("kamyon")}<span>${esc(adetYaz(yolda, p.birim))} yolda</span></span>`);
      const uyar = !p.sorun && ["riskli", "gecikti", "yetismiyor"].includes(p.durum) && p.neden
        ? `<p class="pt-u-neden${p.durum === "riskli" ? " amber" : ""}">${ik("uyari")}<span>${esc(p.neden)}</span></p>` : "";
      return `<div class="pt-u-pay-ust"><div><h3>${esc(p.kalem_ad)}</h3>${p.malzeme ? `<p>${esc(p.malzeme)}</p>` : ""}</div>${payCip(p)}</div>
        ${uyar}${S.ilerleme(p)}
        <div class="pt-u-tarihler">${satir.join("")}</div>`;
    }
    function paySorun(p, salt) {
      if (!p.sorun || p.asama === "teslim" || p.asama === "sevk") return "";
      return `<div class="pt-u-sorun"><div>${ik("uyari")}<p><b>OSTİM'e haber verdiniz: ${esc(adetYaz(p.sorun.adet, p.birim))} yetişmiyor</b>${p.sorun.metin ? `<span>Sebep: ${esc(p.sorun.metin)}</span>` : ""}</p></div>${salt ? "" : '<button type="button" class="dug" data-is="sorun_kapat" data-bekle="Kaydediliyor…">Vazgeç, yetiştiriyorum</button>'}</div>`;
    }
    function payDugme(p, salt) {
      if (salt || p.asama === "teslim") return "";
      const ana = (is, ikon, yazi, ac) => `<button type="button" class="dug ana pt-u-ana" data-is="${is}"${ac ? ' aria-expanded="false"' : ""} data-bekle="Kaydediliyor…">${ik(ikon)}${yazi}</button>`;
      const iki = (is, ikon, yazi, ac = true) => `<button type="button" class="dug" data-is="${is}"${ac ? ' aria-expanded="false"' : ""}>${ik(ikon)}${yazi}</button>`;
      const foto = iki("foto", "kamera", "Fotoğraf ekle", false);
      if (p.asama === "sevk") return `<p class="pt-u-bekle">${ik(dijitalMi(p.tur) ? "goz" : "kamyon")}<span>${say(p.teslim_sorun) > 0 ? "Gönderdiğiniz üründe sorun var. OSTİM karar verince size haber gelecek." : dijitalMi(p.tur) ? "Müşteri inceliyor. Kabul edince iş kapanır." : "Gönderdiniz. OSTİM ürünü müşteriye ulaştırınca iş kapanır."}</span></p><div class="pt-u-iki">${foto}</div>`;
      const ilk = p.asama === "bekliyor" ? ana("basladi", "oynat", "Başladık") : p.asama === "hazir" ? (dijitalMi(p.tur) ? ana("sevk", "gonder", "Müşterinin incelemesine gönder", true) : ana("sevk", "kamyon", "Yola çıkar", true)) : ana("miktar", "duzenle", "Üretilen miktarı yaz", true);
      return `${ilk}<div class="pt-u-iki">${p.asama === "uretimde" && gonderilmeyen(p) > 0 ? iki("sevk", dijitalMi(p.tur) ? "gonder" : "kamyon", "Biteni gönder") : ""}${foto}${p.asama === "hazir" ? (say(p.sevk_adet) > 0 ? "" : iki("miktar", "duzenle", "Miktarı düzelt")) : `${iki("tarih", "takvim", "Yeni tarih ver")}${p.sorun ? "" : iki("sorun", "uyari", "Yetiştiremiyorum")}`}</div>`;
    }
    function payForm(p, tur) {
      const birim = p.birim || "adet", sayiOz = 'inputmode="decimal" autocomplete="off" maxlength="16"';
      const alt = yazi => `<p class="pt-form-hata" role="alert" data-form-hata></p><div class="pt-u-form-alt"><button type="button" class="dug" data-form-kapat>Vazgeç</button><button type="submit" class="dug ana" data-bekle="Kaydediliyor…">${yazi}</button></div>`;
      let ic = "";
      if (tur === "miktar") {
        const y = yarisi(p), kalan = Math.max(0, yuvarla(say(p.atanan) - say(p.biten))), ekle = kalan > 0;
        ic = `<div class="pt-u-hizli">${say(p.biten) < y && y < say(p.atanan) ? `<button type="button" class="dug" data-is="yarisi" data-bekle="Kaydediliyor…">${ik("yarim")}Yarısı bitti</button>` : ""}${say(p.biten) < say(p.atanan) ? `<button type="button" class="dug" data-is="hazir" data-bekle="Kaydediliyor…">${ik("tik")}Hepsi bitti</button>` : ""}</div>
          ${ekle ? alan({ ad: "adet", etiket: `Şimdi kaç ${birim} ürettiniz?`, deger: "", ipucu: `Şu an biten: ${adetYaz(p.biten, birim)}. Yazdığınız bunun üstüne eklenir. Kalan: ${adetYaz(kalan, birim)}.`, gerekli: true, oz: sayiOz }) : ""}
          ${!ekle || say(p.biten) > 0 ? `${ekle ? '<details class="pt-u-duzelt"><summary>Yanlış yazdım, toplamı düzelt</summary>' : ""}${alan({ ad: "toplam", etiket: `Doğru toplam (${birim})`, deger: ekle ? "" : sayiYaz(p.biten), ipucu: `Bugüne kadar biten bütün miktar. En çok ${adetYaz(p.atanan, birim)}.`, oz: sayiOz })}${ekle ? "</details>" : ""}` : ""}${alt("Miktarı kaydet")}`;
      } else if (tur === "sevk") {
        const g = gonderilmeyen(p);
        ic = `${alan({ ad: "adet", etiket: `${dijitalMi(p.tur) ? "Gönderilen" : "Yola çıkan"} miktar (${birim})`, deger: sayiYaz(g), ipucu: `Gönderilmeyi bekleyen: ${adetYaz(g, birim)}`, gerekli: true, oz: sayiOz })}
          ${dijitalMi(p.tur)
            ? alan({ ad: "takip", etiket: "Teslim bağlantısı", tur: "url", gerekli: true, ipucu: "Müşterinin işi açıp inceleyeceği adres. Örnek: https://…", oz: 'maxlength="500" autocomplete="off"' })
            : alan({ ad: "takip", etiket: "Kargo ya da irsaliye no", istege: true, ipucu: "Ürünü OSTİM'e gönderin. OSTİM kargoyu bu numarayla takip eder.", oz: 'maxlength="80" autocomplete="off"' })}${alt(dijitalMi(p.tur) ? "İncelemeye gönder" : "Yola çıktı")}`;
      } else if (tur === "tarih") {
        ic = `${alan({ ad: "tarih", etiket: "Ne zaman bitirirsiniz?", tur: "date", deger: p.tahmini || "", ipucu: p.teslim ? `Söz verdiğiniz tarih: ${S.tarih(p.teslim)}` : "", gerekli: true, oz: `min="${bugun()}"` })}
          ${alan({ ad: "notu", etiket: "OSTİM'e not", istege: true, oz: 'maxlength="300" autocomplete="off"' })}
          ${p.tahmini ? '<button type="button" class="pt-bag pt-u-tarih-sil" data-is="tarih_sil">Yeni tarihi kaldır, sözümdeki tarih geçerli</button>' : ""}${alt("Yeni tarihi bildir")}`;
      } else {
        ic = `${alan({ ad: "adet", etiket: `Yetişmeyecek miktar (${birim})`, deger: sayiYaz(p.kalan ?? yuvarla(say(p.atanan) - say(p.biten))), gerekli: true, oz: sayiOz })}
          <fieldset class="pt-u-sebep"><legend>Sebep</legend>${[...SEBEPLER, BASKA].map(s => `<label><input type="radio" name="sebep" value="${esc(s)}"><span>${esc(s)}</span></label>`).join("")}</fieldset>
          <span class="pt-alan-hata" data-hata="sebep"></span>
          <div data-baska hidden>${alan({ ad: "baska", etiket: "Sebebi kısaca yazın", oz: 'maxlength="200" autocomplete="off"' })}</div>
          ${alt("OSTİM'e bildir")}`;
      }
      return `<form class="pt-u-form" data-tur="${tur}" novalidate>${ic}</form>`;
    }

    /* Bir projenin pay kartları. Açık form ayrı bir kutuda durur; canlı yenileme yalnız bilgi ve düğmeleri tazeler. */
    function paylarKur(kap, did, { guncellendi = null, son = 3 } = {}) {
      const ul = document.createElement("ul"), kartlar = new Map();
      ul.className = "pt-u-paylar";
      kap.append(ul);
      let salt = false;
      const yol = k => `/api/portal/uretim/${did}/${k}`;

      function kartKur(p) {
        const li = document.createElement("li");
        li.className = "pt-u-pay";
        li.dataset.kalem = p.kalem_id;
        li.innerHTML = '<div data-p="bilgi"></div><div data-p="sorun"></div><nav class="is-nav" aria-label="Üretim bölümleri"></nav><div data-p="gon"></div><div data-p="kargo"></div><div data-p="form"></div><div data-p="yuk"></div><div class="pt-u-dugler" data-p="dug"></div><input type="file" accept="image/*" multiple hidden>';
        const k = { li, p, sv: [], form: "", yukleniyor: false };
        kartlar.set(String(p.kalem_id), k);
        return k;
      }
      const par = (k, ad) => k.li.querySelector(`:scope > [data-p="${ad}"]`);
      function acikIsaretle(k) {
        $$("[aria-expanded]", par(k, "dug")).forEach(b => b.setAttribute("aria-expanded", String(b.dataset.is === k.form)));
      }
      function ciz(k) {
        const p = k.p;
        k.li.dataset.durum = p.durum || "";
        parcaYaz(par(k, "bilgi"), payBilgi(p));
        parcaYaz(par(k, "sorun"), paySorun(p, salt));
        const suren = k.sv.filter(s => !(s.durum === "teslim" && S.sevkBitti(s, "firma"))), bitenler = k.sv.filter(s => !suren.includes(s)), iadeli = bitenler.filter(s => s.sorunlar?.length), biten = bitenler.length;
        parcaYaz(par(k, "gon"), k.sv.length ? `<div class="pt-u-gon"><h4>Gönderimleriniz</h4>${suren.length ? firmaSevk(suren, salt) : ""}${biten ? `<details class="pt-u-biten" data-u-ac="biten-${esc(k.p.kalem_id)}"><summary>${ik("tik")}${esc(`${biten} gönderim teslim alındı`)}. Tarih ve adetleri göster</summary><ul class="pt-u-dokum">${bitenler.filter(s => !iadeli.includes(s)).map(s => `<li><b>${esc(S.sayi(s.adet))} ${esc(s.birim || "adet")}</b><span>Siz gönderdiniz: ${esc(S.tarihSaat(s.gonderim))}</span>${s.ostim_z ? `<span>OSTİM teslim aldı: ${esc(S.tarihSaat(s.ostim_z))}</span>` : ""}${s.musteri_z ? `<span>Müşteriye gitti: ${esc(S.tarihSaat(s.musteri_z))}</span>` : ""}${s.teslim_z ? `<span>Müşteri teslim aldı: ${esc(S.tarihSaat(s.teslim_z))}</span>` : ""}${s.takip ? `<span>Kargo no: ${esc(s.takip)}</span>` : ""}</li>`).join("")}</ul></details>` : ""}${iadeli.length ? firmaSevk(iadeli, salt) : ""}</div>` : "");
        const krAcik = $("details", par(k, "kargo"))?.open;
        if (parcaYaz(par(k, "kargo"), S.kargo(k.kr, { kim: "firma", son, baslik: "Kargo hareketleri" })) && krAcik) $("details", par(k, "kargo"))?.setAttribute("open", "");
        parcaYaz(par(k, "dug"), payDugme(p, salt));
        const nav = k.li.querySelector(".is-nav");
        const yerler = [["dug","İşlemler"],["gon","Gönderimler · "+k.sv.length],["kargo","Kargo hareketleri"]].filter(([n])=>par(k,n).firstElementChild);
        parcaYaz(nav,yerler.map(([n,ad])=>`<button type="button" data-yer="${n}">${ad}</button>`).join(""));
        nav.hidden=yerler.length<2;
        nav.onclick=ev=>{
          const n=ev.target.dataset.yer;
          if(n) par(k,n).scrollIntoView({block:"center"});
        };
        if (k.form && (salt || p.asama === "sevk" || p.asama === "teslim")) formKapat(k, false);
        acikIsaretle(k);
      }
      function formKapat(k, odakla = true) {
        const onceki = k.form;
        k.form = "";
        par(k, "form").innerHTML = "";
        acikIsaretle(k);
        if (odakla) (par(k, "dug").querySelector(`[data-is="${onceki}"]`) || par(k, "dug").querySelector("button"))?.focus({ preventScroll: true });
      }
      function formAc(k, tur) {
        if (k.form === tur) { formKapat(k); return; }
        k.form = tur;
        const yer = par(k, "form");
        yer.innerHTML = payForm(k.p, tur);
        acikIsaretle(k);
        const g = $("input.g", yer);
        g?.focus({ preventScroll: true });
        if (g && g.type !== "date") g.select?.();
        yer.scrollIntoView({ block: "nearest", behavior: P.AZ?.matches ? "auto" : "smooth" });
      }
      function guncelle(veri) {
        salt = veri.yazabilir === false || (veri.proje?.durum && veri.proje.durum !== "uretimde");
        const gelen = new Set((veri.paylar || []).map(p => String(p.kalem_id)));
        for (const [a, k] of kartlar) if (!gelen.has(a)) { k.li.remove(); kartlar.delete(a); }
        (veri.paylar || []).forEach(p => {
          let k = kartlar.get(String(p.kalem_id));
          if (k) k.p = p;
          else { k = kartKur(p); ul.append(k.li); }
          k.sv = (veri.sevkiyatlar || []).filter(s => Number(s.kalem_id) === Number(p.kalem_id));
          k.kr = (veri.kargo || []).find(g => Number(g.kalem_id) === Number(p.kalem_id));
          ciz(k);
        });
      }
      function bitti(veri) {
        if (veri?.paylar) { guncelle(veri); guncellendi?.(veri); }
        ozetGecikmeli();
      }
      async function dugmeIslem(k, d, veri, mesaj) {
        if (pasif(d)) return;
        dugmeYukle(d, true);
        try {
          const r = await api(yol(k.p.kalem_id), { veri });
          if (!k.li.isConnected) return;
          if (d.isConnected) dugmeYukle(d, false);
          if (d.closest("form")) formKapat(k);
          bitti(r);
          duyur(mesaj);
        } catch (h) { hataTost(h, "Kaydedilemedi"); }
        finally { if (d.isConnected && pasif(d)) dugmeYukle(d, false); }
      }
      async function fotoYukle(k, dosyalar) {
        if (!dosyalar.length || k.yukleniyor) return;
        k.yukleniyor = true;
        const yer = par(k, "yuk");
        let tamam = 0;
        for (const [i, dosya] of dosyalar.entries()) {
          const ad = dosyalar.length > 1 ? `Fotoğraf yükleniyor (${i + 1} / ${dosyalar.length})` : "Fotoğraf yükleniyor";
          yer.innerHTML = `<div class="pt-u-yuk" role="progressbar" aria-label="${ad}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span>${ad}</span><i><b></b></i></div>`;
          const cubuk = yer.firstElementChild, f = new FormData();
          f.append("dosya", dosya);
          try {
            await S.yuklePost(`${yol(k.p.kalem_id)}/foto`, f, o => { cubuk.setAttribute("aria-valuenow", String(Math.round(o * 100))); cubuk.style.setProperty("--o", o); });
            tamam++;
          } catch (h) { hataTost(h, "Fotoğraf yüklenemedi"); break; }
        }
        k.yukleniyor = false;
        yer.innerHTML = "";
        if (!tamam || !k.li.isConnected) return;
        S.tost({ baslik: tamam > 1 ? `${tamam} fotoğraf eklendi` : "Fotoğraf eklendi", metin: "OSTİM görebilir.", tur: "basari" });
        try { const r = await api(`/api/portal/uretim/${did}`); if (k.li.isConnected) bitti(r); } catch {}
      }
      const kartBul = el => { const li = el.closest(".pt-u-pay"); return li && ul.contains(li) ? kartlar.get(li.dataset.kalem) : null; };

      ul.addEventListener("click", ev => {
        const d = ev.target.closest("button"), k = d && kartBul(d);
        if (!k) return;
        if (d.hasAttribute("data-form-kapat")) { formKapat(k); return; }
        if (d.dataset.sv) { sevkTikla(d, k.sv, async () => { try { const r = await api(`/api/portal/uretim/${did}`); if (k.li.isConnected) bitti(r); } catch {} }); return; }
        const is = d.dataset.is;
        if (["miktar", "sevk", "tarih", "sorun"].includes(is)) formAc(k, is);
        else if (is === "foto") { if (!k.yukleniyor) $("input[type=file]", k.li).click(); }
        else if (is === "basladi") dugmeIslem(k, d, { islem: "basladi" }, "Üretim başladı olarak kaydedildi.");
        else if (is === "yarisi") dugmeIslem(k, d, { islem: "ilerleme", adet: yarisi(k.p) }, "Yarısı bitti olarak kaydedildi.");
        else if (is === "hazir") dugmeIslem(k, d, { islem: "hazir" }, "Hepsi bitti olarak kaydedildi.");
        else if (is === "tarih_sil") dugmeIslem(k, d, { islem: "tarih", tarih: "" }, "Yeni tarih kaldırıldı.");
        else if (is === "sorun_kapat") dugmeIslem(k, d, { islem: "sorun_kapat" }, "OSTİM'e yetiştireceğiniz bildirildi.");
      });
      ul.addEventListener("change", ev => {
        const k = kartBul(ev.target);
        if (!k) return;
        if (ev.target.type === "file") { const l = [...ev.target.files]; ev.target.value = ""; fotoYukle(k, l); }
        else if (ev.target.name === "sebep") {
          const f = ev.target.form, baska = ev.target.value === BASKA;
          $("[data-baska]", f).hidden = !baska;
          alanHata(f, "sebep", "");
          if (baska) f.elements.baska.focus();
        }
      });
      ul.addEventListener("submit", async ev => {
        const f = ev.target.closest(".pt-u-form"), k = f && kartBul(f);
        if (!k) return;
        ev.preventDefault();
        hatalariTemizle(f);
        const p = k.p, tur = f.dataset.tur, a = f.elements.adet ? sayiOku(f.elements.adet.value) : 0;
        let hedef = yol(p.kalem_id), veri = null, basari = null;
        if (tur === "miktar") {
          const tp = f.elements.toplam, duzelt = Boolean(tp?.value.trim()), kalan = yuvarla(say(p.atanan) - say(p.biten));
          const x = duzelt || !f.elements.adet ? sayiOku(tp.value) : yuvarla(say(p.biten) + a);
          if (duzelt || !f.elements.adet) {
            if (!(x >= say(p.sevk_adet) && x <= say(p.atanan))) alanHata(f, "toplam", say(p.sevk_adet) > 0 ? `${S.sayi(p.sevk_adet)} ile ${S.sayi(p.atanan)} arasında bir miktar yazın. ${S.sayi(p.sevk_adet)} zaten yola çıktı.` : `En çok ${S.sayi(p.atanan)} yazın.`);
            if (f.elements.adet?.value.trim()) alanHata(f, "toplam", "Ya yeni ürettiğinizi ya da doğru toplamı yazın, ikisini birden değil.");
          } else if (!(a > 0 && a <= kalan)) alanHata(f, "adet", `0'dan büyük, en çok ${S.sayi(kalan)} yazın.`);
          veri = { islem: "ilerleme", adet: x };
        } else if (tur === "sevk") {
          const g = gonderilmeyen(p);
          if (!(a > 0 && a <= g)) alanHata(f, "adet", `En çok ${S.sayi(g)} gönderebilirsiniz. Fazlası bittiyse önce miktarı güncelleyin.`);
          const no = f.elements.takip.value.trim(), dij = dijitalMi(p.tur);
          if (dij && !webMi(no)) alanHata(f, "takip", "Bağlantı http:// ya da https:// ile başlamalı.");
          veri = { islem: "sevk", adet: a, takip: no };
          basari = { baslik: dij ? "İncelemeye gönderildi" : "Yola çıktı", metin: dij ? "Müşteriye ve OSTİM'e haber verildi." : "OSTİM'e haber verildi.", tur: "basari" };
        } else if (tur === "tarih") {
          const t = f.elements.tarih.value;
          if (!tarihMi(t)) alanHata(f, "tarih", "Bitiş tarihini seçin.");
          else if (t < bugun()) alanHata(f, "tarih", "Bugün ya da sonrası bir tarih seçin.");
          veri = { islem: "tarih", tarih: t, notu: f.elements.notu.value.trim() };
          basari = { baslik: "Yeni tarih bildirildi", metin: `${S.tarih(t)} tarihi OSTİM'e iletildi.`, tur: "basari" };
        } else {
          const en = p.kalan ?? yuvarla(say(p.atanan) - say(p.biten)), s = f.elements.sebep.value;
          const sebep = s === BASKA ? f.elements.baska.value.trim() : s;
          if (!(a > 0 && a <= en)) alanHata(f, "adet", `1 ile ${S.sayi(en)} arasında bir miktar yazın.`);
          if (!s) alanHata(f, "sebep", "Bir sebep seçin.");
          else if (sebep.length < 3) alanHata(f, "baska", "Sebebi kısaca yazın.");
          hedef += "/yetismiyor";
          veri = { adet: a, sebep };
          basari = { baslik: "OSTİM'e bildirildi", metin: "OSTİM sizinle iletişime geçecek.", tur: "bilgi" };
        }
        if (ilkHata(f)) return;
        if (tur === "sorun" && !(await S.onay({ baslik: `${adetYaz(a, p.birim)} yetişmiyor mu?`, metin: "OSTİM'e hemen haber gider; kalan iş için başka firma bulunabilir.", evet: "OSTİM'e bildir", hayir: "Vazgeç", tehlike: true }))) return;
        if (!f.isConnected) return;
        await formIsle(f, async () => {
          const r = await api(hedef, { veri });
          if (!k.li.isConnected) return;
          if (f.isConnected) formKapat(k);
          bitti(r);
          if (basari) S.tost(basari); else duyur("Miktar kaydedildi.");
        });
      });
      return { guncelle };
    }

    // ---------------- Üretimim ----------------
    function uretimimEkrani(e, did) {
      if (did) { isEkrani(e, did); return; }
      e.kap.innerHTML = `${baslikHtml("Üretimim", "İş ilerledikçe buradan bildirin; OSTİM ve müşteri durumu anında görür.")}<div data-b="kapasite"></div><div data-b="acik" class="pt-yigin">${S.iskelet(4)}</div><details class="pt-u-bitenler" hidden><summary></summary><div data-b="biten" class="pt-yigin"></div></details>`;
      sayfaHazir(e, "Üretimim");
      const b = n => $(`[data-b="${n}"]`, e.kap), bolumler = new Map();
      let hazir = false, istek = 0;
      const iadeVar = v => (v.sevkiyatlar || []).some(s => S.iadeAcik(s, "firma"));   // süren iade "Biten işler"e inmez
      const kapali = v => !iadeVar(v) && (v.proje?.durum === "tamamlandi" || (v.paylar || []).every(p => p.asama === "teslim"));
      function bolumKur(v) {
        const el = document.createElement("section"), id = `pt-u-is-${v.davet_id}`;
        el.className = "kart pt-u-is";
        el.setAttribute("aria-labelledby", id);
        el.innerHTML = `<header><h2 id="${id}"><a href="#uretimim/${Number(v.davet_id)}">${esc(v.proje?.baslik)}</a></h2><span class="pt-kod">${esc(v.proje?.kod)}</span></header>`;
        return { el, pay: paylarKur(el, v.davet_id) };
      }
      function yerlestir(yer, l) {
        l.forEach((v, i) => {
          let x = bolumler.get(v.davet_id);
          if (!x) { x = bolumKur(v); bolumler.set(v.davet_id, x); }
          // Üzerinde çalışılan kartı taşımak odağı düşürür; sıra bir sonraki açılışta düzelir.
          if (x.el.parentElement !== yer || (yer.children[i] !== x.el && !yer.contains(document.activeElement))) yer.insertBefore(x.el, yer.children[i] || null);
          x.pay.guncelle(v);
        });
      }
      async function yukle(ilk) {
        const no = ++istek;
        let r;
        try { r = await api("/api/portal/uretimim"); }
        catch (h) {
          if (!hazir && e.canli()) { b("acik").innerHTML = yuklemeHata(h); $("[data-tekrar]", b("acik"))?.addEventListener("click", () => yukle(true)); }
          return;
        }
        if (!e.canli() || no !== istek) return;
        const l = r.projeler || [], acik = l.filter(v => !kapali(v)), biten = l.filter(kapali);
        if (!hazir) { b("acik").innerHTML = ""; hazir = true; }
        parcaYaz(b("kapasite"), P.kapasite?.uyariHtml(r.kapasite) || "");
        $(".pt-u-yok", b("acik"))?.remove();
        const var_ = new Set(l.map(v => v.davet_id));
        for (const [a, x] of bolumler) if (!var_.has(a)) { x.el.remove(); bolumler.delete(a); }
        yerlestir(b("acik"), acik);
        yerlestir(b("biten"), biten);
        if (!acik.length) b("acik").insertAdjacentHTML("beforeend", `<div class="pt-bos-buyuk pt-u-yok">${S.bos("Şu anda üretimde işiniz yok", "Müşteri teklifi onaylayınca size ayrılan iş burada görünür.", "fabrika")}<a class="dug" href="#davetler">Gelen projelere bakın</a></div>`);
        const d = $(".pt-u-bitenler", e.kap);
        d.hidden = !biten.length;
        $("summary", d).textContent = `Biten işler (${biten.length})`;
        if (ilk) S.canlandir(e.kap);
      }
      e.yenile = () => yukle(false);
      yukle(true);
    }

    const kayitHtml = (l, ikonlar) => l.map(x => `<li>${ik(ikonlar[x.tur] || "bilgi")}<div><p>${x.kalem_ad ? `<b>${esc(x.kalem_ad)}</b> ` : ""}${esc(x.metin)}</p><time>${esc(S.tarihSaat(x.zaman))}</time></div></li>`).join("");

    function isEkrani(e, did) {
      e.kap.innerHTML = geriHtml("#uretimim", "Üretimim") + S.iskelet(5);
      let V = null, pay = null, hepsi = false, istek = 0;
      const b = n => $(`[data-b="${n}"]`, e.kap);
      function kur(v) {
        e.kap.innerHTML = `${geriHtml("#uretimim", "Üretimim")}
          <header class="bas pt-bas"><div><span class="pt-kod">${esc(v.proje?.kod)}</span><h1 tabindex="-1">${esc(v.proje?.baslik)}</h1></div><div class="bas-dug"><a class="dug" href="#davet/${Number(did)}">${ik("sohbet")}OSTİM'e mesaj yaz</a></div></header>
          <div class="pt-detay-iz"><div class="pt-detay-sol pt-yigin"><section class="kart pt-u-is" aria-label="Size verilen iş" data-b="pay"></section></div>
          <div class="pt-detay-sag pt-yigin"><section class="kart" aria-labelledby="pt-u-f-b"><h2 id="pt-u-f-b">Fotoğraflar</h2><div data-b="foto"></div></section>
          <section class="kart" aria-labelledby="pt-u-g-b"><h2 id="pt-u-g-b">Geçmiş</h2><div data-b="gecmis"></div></section></div></div>`;
        pay = paylarKur(b("pay"), did, { guncellendi: uygula, son: 20 });
        b("foto").addEventListener("click", fotoTikla);
        b("gecmis").addEventListener("click", ev => { if (ev.target.closest("[data-hepsi]")) { hepsi = !hepsi; gecmisCiz(); } });
        sayfaHazir(e, v.proje?.baslik || "Üretimim");
      }
      function gecmisCiz() {
        const l = V.kayitlar || [];
        parcaYaz(b("gecmis"), l.length ? `<ol class="pt-u-olaylar">${kayitHtml(hepsi ? l : l.slice(0, 6), KAYIT_IK)}</ol>${l.length > 6 ? `<button type="button" class="dug" data-hepsi data-is="hepsi" aria-expanded="${hepsi}">${hepsi ? "Son hareketleri göster" : `Hepsini göster (${l.length})`}</button>` : ""}` : '<p class="kucuk">Henüz hareket yok. Üretime başlayınca burada görünür.</p>');
      }
      function uygula(v) {
        V = v;
        const l = v.fotolar || [];
        parcaYaz(b("foto"), l.length
          ? `<ul class="pt-u-fotolar">${l.map((f, i) => `<li>${fotoDugme(f, i)}${f.musteriye_acik ? `<small>${ik("goz")}OSTİM müşteriye açtı</small>` : ""}${f.silinebilir ? `<button type="button" class="dug kucuk" data-sil="${Number(f.id)}" data-is="sil-${Number(f.id)}" data-bekle="Siliniyor…" aria-label="${esc(`${f.kalem_ad || "Üretim"} fotoğrafını sil`)}">Sil</button>` : ""}</li>`).join("")}</ul>`
          : '<p class="kucuk">Henüz fotoğraf yok. İşin yanındaki “Fotoğraf ekle” ile ekleyin. OSTİM açmadan müşteri göremez.</p>');
        gecmisCiz();
      }
      async function fotoTikla(ev) {
        const ac = ev.target.closest("[data-foto]"), sil = ev.target.closest("[data-sil]");
        if (ac) { fotoAc(V.fotolar, Number(ac.dataset.foto)); return; }
        if (!sil || pasif(sil)) return;
        if (!(await S.onay({ baslik: "Fotoğraf silinsin mi?", metin: "Silinen fotoğraf geri gelmez.", evet: "Fotoğrafı sil", hayir: "Vazgeç", tehlike: true })) || !sil.isConnected) return;
        dugmeYukle(sil, true);
        try { await api(`/api/portal/uretim-foto/${sil.dataset.sil}/sil`, { veri: {} }); await yukle(); }
        catch (h) { hataTost(h, "Fotoğraf silinemedi"); }
        finally { if (sil.isConnected) dugmeYukle(sil, false); }
      }
      async function yukle() {
        const no = ++istek;
        let v;
        try { v = await api(`/api/portal/uretim/${did}`); }
        catch (h) {
          if (!e.canli()) return;
          if (h.durum === 404) P.bulunamadi(e);
          else if (!V && !h.sessiz) {
            e.kap.innerHTML = `<h1 class="sr" tabindex="-1">Üretimim</h1>${geriHtml("#uretimim", "Üretimim")}${yuklemeHata(h)}`;
            $("[data-tekrar]", e.kap)?.addEventListener("click", yukle);
            sayfaHazir(e, "Üretimim");
          }
          return;
        }
        if (!e.canli() || no !== istek) return;
        if (!pay) kur(v);
        pay.guncelle(v);
        uygula(v);
      }
      e.yenile = v => { if (!V || ilgili(v, V.proje?.id)) yukle(); };
      yukle();
    }

    // ---------------- acil iş ----------------
    function yedekEkrani(e, ydid) {
      e.kap.innerHTML = geriHtml("#davetler", "Gelen projeler") + S.iskelet(4);
      let Y = null, kirli = false, duzenle = false, kuruldu = false, cevapAnahtar = "", dosyaImza = "", istek = 0;
      const b = n => $(`[data-b="${n}"]`, e.kap), form = () => $(".pt-cevap-form", e.kap);
      function kur() {
        e.kap.innerHTML = `${geriHtml("#davetler", "Gelen projeler")}<div data-b="ust"></div><div data-b="uyum"></div>
          <div class="pt-detay-iz"><div class="pt-detay-sol pt-yigin">
            <section class="kart" aria-labelledby="pt-u-y-is"><h2 id="pt-u-y-is">İstenen iş</h2><div data-b="is"></div></section>
            <section class="kart pt-cevap-kart" aria-labelledby="pt-u-y-cv"><h2 id="pt-u-y-cv">Cevabınız</h2><div data-b="cevap"></div></section></div>
          <div class="pt-detay-sag pt-yigin"><section class="kart" data-b="dosya-kart" aria-labelledby="pt-u-y-ds" hidden><h2 id="pt-u-y-ds">Dosyalar</h2><div data-b="dosya"></div></section></div></div>`;
        b("cevap").addEventListener("input", girdi);
        b("cevap").addEventListener("change", secim);
        b("cevap").addEventListener("click", tikla);
        b("cevap").addEventListener("submit", gonder);
        kuruldu = true;
      }
      function formHtml() {
        const c = Y.cevap || {}, karar = Y.durum === "var" ? "var" : Y.durum === "yok" ? "yok" : "", pb = Y.para_birimi || "TRY";
        const simge = { TRY: "₺", USD: "$", EUR: "€" }[pb] || pb, sigmaz = Y.kapasite?.kalemler?.some(k => k.sigar === false);
        // İstenen tarih hazır gelir; kapasiteye sığmıyorsa firma tarihi bilerek seçsin.
        const tarih = karar === "var" ? c.teslim || "" : !sigmaz && Y.teslim >= bugun() ? Y.teslim : "";
        return `<form class="pt-cevap-form" novalidate>
          <fieldset class="pt-secimler"><legend class="pt-lejant">Bu işi yapabilir misiniz?</legend>
            <label class="pt-secim var"><input type="radio" name="karar" value="var"${karar === "var" ? " checked" : ""}><span class="pt-secim-ikon">${ik("tik")}</span><b>Yaparım</b><small>Tamamını ya da bir kısmını üretirim.</small></label>
            <label class="pt-secim yok"><input type="radio" name="karar" value="yok"${karar === "yok" ? " checked" : ""}><span class="pt-secim-ikon">${ik("kapat")}</span><b>Yapamam</b><small>Bu işi alamıyorum.</small></label>
          </fieldset><span class="pt-alan-hata" data-hata="karar"></span>
          <div class="pt-yigin" data-k="var"${karar === "var" ? "" : " hidden"}><div class="pt-u-uc">
            ${alan({ ad: "adet", etiket: `Yapabileceğiniz miktar (${Y.birim || "adet"})`, deger: sayiYaz(karar === "var" ? c.adet : Y.adet), ipucu: `En çok ${S.sayi(Y.adet)}`, oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
            ${alan({ ad: "birim_fiyat", etiket: `Birim fiyat (${simge})`, deger: karar === "var" ? sayiYaz(c.birim_fiyat) : "", ipucu: "Örnek: 12,50", oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
            ${alan({ ad: "teslim", etiket: "Bitiş tarihi", tur: "date", deger: tarih, ipucu: Y.teslim ? `İstenen: ${S.tarih(Y.teslim)}` : "", oz: `min="${bugun()}"` })}</div>
            <div class="pt-toplam"><span>Toplam</span><b data-toplam aria-live="polite">–</b></div></div>
          <div data-k="not"${karar ? "" : " hidden"}>${alan({ ad: "notu", etiket: karar === "yok" ? "Neden yapamıyorsunuz?" : "OSTİM'e not", istege: true, satir: 2, deger: c.notu || "", oz: 'maxlength="500"' })}</div>
          <p class="pt-form-hata" role="alert" data-form-hata></p>
          <div class="pt-cevap-alt">${duzenle ? '<button type="button" class="dug" data-vazgec>Vazgeç</button>' : ""}<button type="submit" class="dug ana" data-bekle="Gönderiliyor…">${ik("gonder")}Cevabı gönder</button></div></form>`;
      }
      function ozetHtml() {
        const c = Y.cevap || {}, pb = Y.para_birimi || "TRY";
        if (Y.durum === "secildi") return `<div class="pt-u-sizin"><h3>${ik("tik")}İş sizin</h3><p>${esc(`${adetYaz(Y.verilen || c.adet, Y.birim)} ${Y.kalem_ad}`)} size verildi.${c.teslim ? ` Bitiş: ${esc(S.tarih(c.teslim))}.` : ""}</p>${Y.davet_id ? `<a class="dug ana" href="#uretimim/${Number(Y.davet_id)}">Üretimi güncelle</a>` : ""}</div>`;
        if (!Y.acik || Y.durum === "secilmedi") return `<div class="uyari mavi">${ik("bilgi")}<span>Bu iş başka şekilde çözüldü. Sizden beklenen bir şey yok.</span></div>`;
        const dug = `<button type="button" class="dug" data-duzenle>${ik("duzenle")}Cevabı değiştir</button>`;
        if (Y.durum === "yok") return `<div class="pt-cevap-ozet"><p><b>Yapamam dediniz</b></p>${c.notu ? `<p class="pt-metin">${esc(c.notu)}</p>` : ""}<div>${dug}</div></div>`;
        return `<div class="pt-cevap-ozet"><p><b>Yaparım dediniz.</b> OSTİM karar verince haber vereceğiz.</p><dl class="pt-dl"><div><dt>Miktar</dt><dd>${esc(adetYaz(c.adet, Y.birim))}</dd></div><div><dt>Birim fiyat</dt><dd>${esc(S.para(c.birim_fiyat, pb))}</dd></div><div><dt>Toplam</dt><dd><b>${esc(S.para(Math.round(say(c.adet) * say(c.birim_fiyat) * 100) / 100, pb))}</b></dd></div><div><dt>Bitiş</dt><dd>${esc(S.tarih(c.teslim))}</dd></div>${c.notu ? `<div><dt>Notunuz</dt><dd>${esc(c.notu)}</dd></div>` : ""}</dl><div>${dug}</div></div>`;
      }
      function cevapCiz(zorla = false) {
        const formda = Y.acik && (Y.durum === "bekliyor" || (duzenle && (Y.durum === "var" || Y.durum === "yok")));
        const a = JSON.stringify([Y.durum, Y.acik, Y.cevap, Y.verilen, Y.davet_id, Y.adet, Y.teslim, formda]);
        if (!zorla && a === cevapAnahtar) return;
        if (!zorla && formda && kirli && form()) return;
        cevapAnahtar = a;
        kirli = false;
        if (!formda) duzenle = false;
        b("cevap").innerHTML = formda ? formHtml() : ozetHtml();
        if (formda) hesapla();
      }
      function uygula(y, ilk) {
        Y = y;
        if (!kuruldu) kur();
        const acikIs = y.acik && y.durum !== "secildi" && y.durum !== "secilmedi", p = y.proje || {};
        if (ilk) b("ust").innerHTML = baslikHtml("Acil iş", `<span class="pt-kod">${esc(p.kod)}</span> ${esc(p.baslik)}`);
        parcaYaz(b("uyum"), (acikIs && P.kapasite?.uyumHtml(y.kapasite)) || "");
        parcaYaz(b("is"), `<p class="pt-u-istek"><b>${esc(adetYaz(y.adet, y.birim))}</b> ${esc(y.kalem_ad)}</p>
          <dl class="pt-dl">${y.teslim ? `<div><dt>İstenen tarih</dt><dd>${esc(S.tarih(y.teslim))}${acikIs ? S.tarihCip(y.teslim) : ""}</dd></div>` : ""}${y.malzeme ? `<div><dt>Malzeme</dt><dd>${esc(y.malzeme)}</dd></div>` : ""}${y.aciklama ? `<div><dt>Açıklama</dt><dd class="pt-metin">${esc(y.aciklama)}</dd></div>` : ""}${y.notu ? `<div><dt>OSTİM'in notu</dt><dd class="pt-metin">${esc(y.notu)}</dd></div>` : ""}</dl>`);
        const l = y.dosyalar || [], im = JSON.stringify(l.map(d => d.id));
        b("dosya-kart").hidden = !l.length;
        if (im !== dosyaImza) { dosyaImza = im; S.yukleyici(b("dosya"), { dosyalar: l, salt: true }); }
        cevapCiz(ilk);
        if (ilk) sayfaHazir(e, "Acil iş");
      }
      function hesapla() {
        const f = form(), el = f && $("[data-toplam]", f);
        if (!el) return;
        const a = sayiOku(f.elements.adet.value), fy = sayiOku(f.elements.birim_fiyat.value);
        el.textContent = a > 0 && fy > 0 ? S.para(Math.round(a * fy * 100) / 100, Y.para_birimi || "TRY") : "–";
      }
      function girdi(ev) {
        kirli = true;
        if (ev.target.name === "adet" || ev.target.name === "birim_fiyat") hesapla();
      }
      function secim(ev) {
        if (ev.target.name !== "karar") return;
        const f = ev.target.form, v = ev.target.value;
        kirli = true;
        $('[data-k="var"]', f).hidden = v !== "var";
        $('[data-k="not"]', f).hidden = false;
        const et = f.elements.notu.labels?.[0]?.firstChild;
        if (et) et.textContent = v === "yok" ? "Neden yapamıyorsunuz?" : "OSTİM'e not";
        alanHata(f, "karar", "");
      }
      function tikla(ev) {
        if (ev.target.closest("[data-duzenle]")) { duzenle = true; cevapCiz(true); form()?.querySelector("input:checked")?.focus(); }
        else if (ev.target.closest("[data-vazgec]")) { duzenle = false; cevapCiz(true); $("[data-duzenle]", e.kap)?.focus(); }
      }
      async function gonder(ev) {
        const f = ev.target.closest(".pt-cevap-form");
        if (!f) return;
        ev.preventDefault();
        hatalariTemizle(f);
        const karar = f.elements.karar.value, notu = f.elements.notu.value.trim();
        let veri = { karar, notu };
        if (!karar) alanHata(f, "karar", "“Yaparım” ya da “Yapamam” seçin.");
        else if (karar === "var") {
          const a = sayiOku(f.elements.adet.value), fy = sayiOku(f.elements.birim_fiyat.value), t = f.elements.teslim.value;
          if (!(a > 0 && a <= say(Y.adet))) alanHata(f, "adet", `En çok ${S.sayi(Y.adet)} yazın.`);
          if (!(fy > 0 && fy <= 1e9)) alanHata(f, "birim_fiyat", "Birim fiyatı yazın. Örnek: 12,50");
          if (!tarihMi(t)) alanHata(f, "teslim", "Bitiş tarihini seçin.");
          else if (t < bugun()) alanHata(f, "teslim", "Bugün ya da sonrası bir tarih seçin.");
          veri = { karar, adet: a, birim_fiyat: fy, teslim: t, notu };
        }
        if (ilkHata(f)) return;
        await formIsle(f, async () => {
          const y = await api(`/api/portal/yedek/${ydid}/cevap`, { veri });
          ozetGecikmeli();
          if (!e.canli()) return;
          kirli = duzenle = false;
          uygula(y, false);
          $("[data-duzenle]", e.kap)?.focus({ preventScroll: true });
          S.tost({ baslik: "Cevabınız gönderildi", metin: karar === "var" ? "OSTİM karar verince haber vereceğiz." : "OSTİM'e iletildi. Teşekkürler.", tur: "basari" });
        }, h => {
          if (h.durum === 409) { hataTost(h, "Cevap kaydedilemedi"); kirli = false; yukle(false); }
          else formHata(f, h.message);
        });
      }
      async function yukle(ilk) {
        const no = ++istek;
        let y;
        try { y = await api(`/api/portal/yedek/${ydid}`); }
        catch (h) {
          if (!e.canli()) return;
          if (h.durum === 404) P.bulunamadi(e);
          else if (!Y && !h.sessiz) {
            e.kap.innerHTML = `<h1 class="sr" tabindex="-1">Acil iş</h1>${geriHtml("#davetler", "Gelen projeler")}${yuklemeHata(h)}`;
            $("[data-tekrar]", e.kap)?.addEventListener("click", () => yukle(true));
            sayfaHazir(e, "Acil iş");
          }
          return;
        }
        if (e.canli() && no === istek) uygula(y, ilk || !Y);
      }
      // Yanıtta proje numarası yok; her yenilemede okunur, yazılan form korunur.
      e.yenile = () => yukle(false);
      yukle(true);
    }

    function yedekKutusu(kap, e) {
      kap.hidden = true;
      async function yenile() {
        let r;
        try { r = await api("/api/portal/yedekler"); } catch { return; }
        if (!e.canli()) return;
        const l = (r.yedekler || []).filter(y => y.acik), bekleyen = l.filter(y => y.durum === "bekliyor"), cevapli = l.filter(y => y.durum === "var" || y.durum === "yok");
        const tarih = y => (y.teslim ? `, ${S.gunKisa(y.teslim)} tarihine kadar` : "");
        parcaYaz(kap, l.length && (bekleyen.length || cevapli.length) ? `<section class="pt-u-acil" aria-label="Acil işler">${bekleyen.map(y => `<article><div>${ik("uyari")}<div><h2>Acil: ${esc(adetYaz(y.adet, y.birim))} ${esc(y.kalem_ad)}${esc(tarih(y))}</h2>${y.malzeme ? `<p>${esc(y.malzeme)}</p>` : ""}</div></div><a class="dug ana" data-is="y${Number(y.id)}" href="#yedek/${Number(y.id)}">Cevap ver</a></article>`).join("")}${cevapli.length ? `<ul>${cevapli.map(y => `<li><a data-is="y${Number(y.id)}" href="#yedek/${Number(y.id)}"><span>${esc(adetYaz(y.adet, y.birim))} ${esc(y.kalem_ad)}</span><b>${y.durum === "var" ? "Yaparım dediniz" : "Yapamam dediniz"}</b></a></li>`).join("")}</ul>` : ""}</section>` : "");
        kap.hidden = !kap.childElementCount;
      }
      yenile();
      return { yenile };
    }

    // ---------------- müşteri takibi ----------------
    const ACIK_OLAY = new Set(); // talep no: "Hepsini göster" açık kalsın, kap yeniden kurulsa da
    function takip(kap, u, { pid, yenile = null } = {}) {
      if (!kap || !u) return;
      let d = kap._ptTakip;
      if (!d || !d.kok.isConnected) {
        kap.innerHTML = `<div class="pt-u-takip"><div data-t="ust"></div><div data-t="adim" data-sp-anahtar="tk-${esc(pid)}"></div><div data-t="sevk"></div><div data-t="kargo"></div><div data-t="kalem"></div><div data-t="foto"></div><div data-t="olay"></div></div>`;
        d = kap._ptTakip = { kok: kap.firstElementChild, u };
        d.kok.addEventListener("click", ev => {
          const f = ev.target.closest("[data-foto]");
          if (f) { fotoAc(d.u.fotolar || [], Number(f.dataset.foto)); return; }
          const sv = ev.target.closest("[data-sv]");
          if (sv) { sevkTikla(sv, d.u.sevkiyatlar || [], () => d.yenile?.()); return; }
          if (!ev.target.closest("[data-hepsi]")) return;
          if (ACIK_OLAY.has(pid)) ACIK_OLAY.delete(pid); else ACIK_OLAY.add(pid);
          olayCiz();
        });
      } else if (d.u.baslik !== u.baslik) duyur(`${u.baslik}. ${u.metin || ""}`);
      d.u = u;
      d.yenile = yenile;
      const t = n => d.kok.querySelector(`:scope > [data-t="${n}"]`);
      function olayCiz() {
        const l = d.u.olaylar || [], acik = ACIK_OLAY.has(pid);
        parcaYaz(t("olay"), l.length ? `<h3>Hareketler</h3><ol class="pt-u-olaylar">${kayitHtml(acik ? l : l.slice(0, 5), OLAY_IK)}</ol>${l.length > 5 ? `<button type="button" class="dug" data-hepsi data-is="hepsi" aria-expanded="${acik}">${acik ? "Son hareketleri göster" : "Hepsini göster"}</button>` : ""}` : "");
      }
      const degisti = u.ilk_teslim && u.ilk_teslim !== u.teslim;
      // Başlık yerinde güncellenir: odak buraya verilmiş olabilir.
      if (!t("ust").firstChild) t("ust").innerHTML = '<div class="pt-u-tk-ust"><div><h2 id="t-uretim-b" tabindex="-1"></h2><p></p></div><div data-teslim></div></div>';
      const h2 = $("h2", t("ust")), pm = $("p", t("ust"));
      if (h2.textContent !== (u.baslik || "")) h2.textContent = u.baslik || "";
      if (pm.textContent !== (u.metin || "")) pm.textContent = u.metin || "";
      parcaYaz($("[data-teslim]", t("ust")), u.teslim ? `<div class="pt-u-teslim">${ik("takvim")}<div><p>Teslim: <b>${esc(S.tarih(u.teslim))}</b></p>${degisti ? `<p class="eski"><span class="sr">Önceki tarih: </span><s>${esc(S.tarih(u.ilk_teslim))}</s></p>` : ""}${u.erken_bitis ? `<p class="erken">Erken bitmesi bekleniyor: <b>${esc(S.tarih(u.erken_bitis))}</b></p>` : ""}${u.teslim_not ? `<p class="not">${esc(u.teslim_not)}</p>` : ""}</div></div>` : "");
      parcaYaz(t("adim"), S.adimlar(u.adimlar));
      const sl = u.sevkiyatlar || [], bitik = s => S.sevkBitti(s, "musteri"), suren = sl.filter(s => !bitik(s)), biten = sl.filter(bitik);
      const eskiAcik = $("details", t("sevk"))?.open;
      parcaYaz(t("sevk"), sl.length ? `<h3>${u.dijital ? "Size gönderilen işler" : "Size gönderilen ürünler"}</h3>${suren.length ? musteriSevk(suren, u.yazabilir) : ""}${biten.length ? `<details class="pt-u-bitik"${suren.length ? "" : " open"}><summary>${u.dijital ? "Tamamlanan" : "Teslim alınan"} gönderimler (${biten.length})</summary>${musteriSevk(biten, u.yazabilir)}</details>` : ""}` : "");
      if (eskiAcik && $("details", t("sevk"))) $("details", t("sevk")).open = true;
      const kl = u.kargo || [], krAcik = $$("details", t("kargo")).map(x => x.open);
      if (parcaYaz(t("kargo"), kl.length ? `<h3>Kargo hareketleri</h3>${kl.map(g => S.kargo(g, { kim: "musteri", baslik: g.kalem_ad })).join("")}` : "")) $$("details", t("kargo")).forEach((x, i) => { x.open = Boolean(krAcik[i]); });
      parcaYaz(t("kalem"), (u.kalemler || []).length ? `<ul class="pt-u-tk-kalemler">${u.kalemler.map(k => {
        const teslim = say(k.teslim), yolda = Math.max(0, yuvarla(say(k.yolda) - teslim)), tam = k.asama === "teslim" || (teslim > 0 && teslim >= say(k.miktar));
        const dij = dijitalMi(k.tur);
        const not = tam ? (dij ? "Tamamını kabul ettiniz" : "Tamamı teslim edildi") : [yolda > 0 ? `${adetYaz(yolda, k.birim)} ${dij ? "incelemenizde" : "yolda"}` : "", teslim > 0 ? `${adetYaz(teslim, k.birim)} ${dij ? "kabul edildi" : "teslim edildi"}` : ""].filter(Boolean).join(", ");
        return `<li><h3>${esc(k.ad)}</h3>${S.ilerleme({ atanan: k.miktar, biten: k.biten, birim: k.birim, oran: k.oran, asama: k.asama, anahtar: `tk-${pid}-${k.kalem_id}` })}${not ? `<p>${ik(tam ? "tik" : "kamyon")}${esc(not)}</p>` : ""}</li>`;
      }).join("")}</ul>` : "");
      const fl = u.fotolar || [];
      parcaYaz(t("foto"), fl.length ? `<h3>Üretimden fotoğraflar</h3><ul class="pt-u-serit">${fl.map((f, i) => `<li>${fotoDugme(f, i)}</li>`).join("")}</ul>` : "");
      olayCiz();
      const gruplar = [["kalem","Üretim"],["sevk","Gönderimler"],["kargo","Kargo hareketleri"],["foto","Fotoğraflar"],["olay","Geçmiş"]].filter(([k]) => t(k)?.firstElementChild);
      let nav = d.kok.querySelector(".is-nav");
      if (!nav) {
        nav = document.createElement("nav");
        nav.className="is-nav"; nav.setAttribute("aria-label","Teslimat ayrıntıları");
        t("adim").after(nav);
      }
      function secim(k) {
        d.acikBolum=k;
        gruplar.forEach(([ad]) => t(ad).classList.toggle("is-gizli",ad!==k));
        nav.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.bolum===k)));
      }
      parcaYaz(nav,gruplar.map(([k,ad])=>`<button type="button" data-bolum="${k}">${ad}</button>`).join(""));
      nav.onclick=e=>{ if(e.target.dataset.bolum) secim(e.target.dataset.bolum); };
      nav.hidden=gruplar.length<2;
      secim(gruplar.some(([k])=>k===d.acikBolum) ? d.acikBolum : suren.length ? "sevk" : gruplar[0]?.[0]);
    }

    function kartSatiri(t) {
      if (t?.uretim_oran === null || t?.uretim_oran === undefined) return "";
      const o = Math.min(1, Math.max(0, say(t.uretim_oran))), a = t.uretim_asama;
      const ad = a === "teslim" ? "Teslim edildi" : a === "yolda" ? "Yolda" : a === "hazir" ? "Hazır" : "Üretimde";
      return `<div class="pt-u-satir">${ik(a === "yolda" ? "kamyon" : a === "teslim" ? "tik" : "fabrika")}<b>${ad}</b><span aria-hidden="true">${S.ilerleme({ atanan: 100, biten: Math.round(o * 100), oran: o, asama: a, anahtar: `tks-${t.id}` }, { mini: true })}</span><span class="sr">yüzde ${Math.round(o * 100)} bitti</span></div>`;
    }

    return { uretimimEkrani, yedekEkrani, yedekKutusu, takip, kartSatiri };
  };
})();
