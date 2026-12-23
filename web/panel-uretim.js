/* OSTİM paneli: üretim takibi (window.SPU). #uretim görünümü, iş ayrıntıları, proje içi Üretim sekmesi ve yedek firma penceresi.
   panel.js'ten önce yüklenir; panel.js küresellerine (api, post, tost, modal, hashYaz, BEN), window.SP ve window.SPK'ya
   yalnız çağrı anında erişir. Ortak parçalar window.SPO'dadır. */
(() => {
  "use strict";
  if (!window.SPO) return;
  const S = window.SPO;
  const { ik, esc, sayi } = S;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  const SEBEPLER = ["Kapasite yetmedi", "Makine arızası", "Malzeme gelmedi", "Personel eksik"];
  const KIRMIZI = ["yetismiyor", "gecikti"];
  const KAYIT_IK = { basladi: "oynat", ilerleme: "yarim", hazir: "tik", sevk: "kamyon", teslim: "bayrak", tarih: "takvim", sorun: "uyari", sorun_kapandi: "tik",
    foto: "kamera", devir_cikti: "takas", devir_girdi: "takas", not: "duzenle", geri: "geri", yedek: "takas", musteri_tarih: "takvim", teslim_sorun: "uyari", teslim_cozum: "tik", iade: "geri", takip: "kamyon", ostimde: "paket", musteriye: "kamyon", ostim_sorun: "uyari", ostim_cozum: "tik" };
  const SUZGEC = [["geciken", "Geciken"], ["riskli", "Riskli"], ["yolunda", "Yolunda"], ["biten", "Biten"], ["hepsi", "Hepsi"]];
  const SUZGEC_BOS = { geciken: "Geciken iş yok", riskli: "Riskli iş yok", yolunda: "Yolunda giden açık iş yok", biten: "Son 60 günde biten iş yok", hepsi: "Üretimde iş yok" };

  // ---------------- yardımcılar ----------------
  const gecikmeli = (fn, ms) => {
    let z = 0;
    const g = (...a) => { clearTimeout(z); z = setTimeout(() => fn(...a), ms); };
    g.iptal = () => clearTimeout(z);
    return g;
  };
  const AY_EK = "da da da te da da de da de de ta da".split(" ");
  const gunde = iso => `${S.gunKisa(iso)}'${AY_EK[Number(String(iso).slice(5, 7)) - 1] || "de"}`;
  const miktar = (n, birim) => `${sayi(n)} ${birim || "adet"}`;
  const yuvarla = n => Math.round(n * 1000) / 1000;
  const uyol = (did, kid, ek = "") => `/api/panel/uretim/${encodeURIComponent(did)}/${encodeURIComponent(kid)}${ek}`;
  const pyol = (pid, ek = "") => `/api/panel/proje/${encodeURIComponent(pid)}${ek}`;
  const projeAdres = (pid, ek = "&s=uretim") => `#projeler?id=${encodeURIComponent(pid)}${ek}`;
  const mesajAdres = p => projeAdres(p.proje_id, `&s=mesajlar&k=${encodeURIComponent("firma:" + p.firma_anahtar)}`);
  const yerel = u => /^\/(?!\/)/.test(String(u || "")) ? String(u) : "";
  const rozet = r => (r && window.SPK?.rozetHtml?.(r)) || "";
  const yonetici = () => typeof BEN !== "undefined" && Boolean(BEN?.admin);
  const bugun = () => window.SP.bugun();
  const mesaj = (el, metin) => { if (!el) return; el.className = "mesaj" + (metin ? " hata" : ""); el.textContent = metin || ""; };
  const dinle = fn => { try { return window.SP?.dinle?.(fn) || (() => {}); } catch { return () => {}; } };
  const geldiMi = (tur, v, pid) => tur === "yeniden" || tur === "git" || Number(v?.proje_id) === Number(pid);

  /* Kapsayıcıyı yalnız içerik değiştiyse yeniden çizer. Açık bölümler, yazılmakta olan alanlar ve odak korunur:
     canlı yenileme kullanıcının yazdığını silmemeli. */
  function yaz(el, html) {
    if (!el || el._uHtml === html) return;
    const acik = new Map($$("details[data-u-ac]", el).map(d => [d.dataset.uAc, d.open]));
    const kirli = $$("input[id],select[id],textarea[id]", el).filter(i => !["file", "checkbox", "radio"].includes(i.type) && i.value !== i.defaultValue && i.tagName !== "SELECT").map(i => [i.id, i.value]);
    const a = document.activeElement, imlec = a && el.contains(a) && (a.tagName === "TEXTAREA" || a.type === "text") ? [a.id, a.selectionStart, a.selectionEnd] : null;
    const ciz = () => {
      el.innerHTML = html;
      $$("details[data-u-ac]", el).forEach(d => { if (acik.has(d.dataset.uAc)) d.open = acik.get(d.dataset.uAc); });
      kirli.forEach(([id, v]) => { const i = document.getElementById(id); if (i && el.contains(i)) i.value = v; });
    };
    if (window.SP?.odakKoru) window.SP.odakKoru(el, ciz); else ciz();
    if (imlec?.[0] && document.activeElement?.id === imlec[0]) { try { document.activeElement.setSelectionRange(imlec[1], imlec[2]); } catch {} }
    el._uHtml = html;
    S.canlandir(el);
  }
  const alanHata = (f, ad, metin) => {
    mesaj($("[data-u-hata]", f), metin);
    const i = f.elements[ad];
    if (i?.setAttribute) { i.setAttribute("aria-invalid", "true"); i.focus(); }
  };
  // Sayı alanını okur; sınır dışıysa hatayı alanın formunda gösterip null döner.
  function adetOku(f, ad, { enaz = 0, encok = Infinity, birim = "adet", acik = false } = {}) {
    const ham = String(f.elements[ad].value).trim(), v = ham.includes(",") ? ham.replace(/\./g, "").replace(",", ".") : ham, n = Number(v);
    if (!v || !Number.isFinite(n) || n < 0 || (acik ? n <= enaz : n < enaz)) { alanHata(f, ad, acik ? "Sıfırdan büyük bir sayı yaz." : `En az ${miktar(enaz, birim)} olmalı.`); return null; }
    if (n > encok) { alanHata(f, ad, `En çok ${miktar(encok, birim)} olabilir.`); return null; }
    return n;
  }
  const farkHtml = (n, birim) => n === null || n === undefined || !Number.isFinite(Number(n)) ? ""
    : Number(n) > 0 ? `<span class="sp-u-fark pahali">${esc(S.para(n, birim))} pahalı</span>`
      : Number(n) < 0 ? `<span class="sp-u-fark ucuz">${esc(S.para(-n, birim))} ucuz</span>` : '<span class="sp-u-fark">Aynı maliyet</span>';

  // ---------------- pay parçaları ----------------
  const payBul = (D, no) => (D?.proje?.paylar || []).find(p => p.anahtar === no);
  const erkenTarih = p => Boolean(p.tahmini && p.teslim && p.tahmini < p.teslim && p.asama !== "sevk" && p.asama !== "teslim");
  const yeniTarihVar = p => Boolean(p.tahmini && p.teslim && p.tahmini > p.teslim && p.asama !== "sevk" && p.asama !== "teslim");
  const yedekYazi = y => `${y.var ? `${sayi(y.var)} yaparım` : ""}${y.var && y.bekliyor ? ", " : ""}${y.bekliyor ? `${sayi(y.bekliyor)} bekliyor` : ""}` || (y.yok ? "hepsi yapamam dedi" : "cevap yok");

  function sureHtml(p) {
    if (p.durum === "teslim") return p.bitti ? `${esc(gunde(p.bitti))} yola çıktı, teslim alındı` : "Teslim alındı";
    if (p.durum === "sevk") return p.bitti ? `${esc(gunde(p.bitti))} yola çıktı` : "Yolda";
    const g = p.kalan_gun;
    if (g === null || g === undefined) return "Tarih verilmemiş";
    return g < 0 ? `<b class="sp-u-kirmizi">${sayi(-g)} gün gecikti</b>` : g === 0 ? '<b class="sp-u-kirmizi">Bugün son gün</b>' : `${sayi(g)} gün var`;
  }
  function payAlt(p, { yazar, icerde }) {
    const kirmizi = KIRMIZI.includes(p.durum), sorunlu = kirmizi || p.durum === "riskli", d = [];
    if (p.yedek) {
      const y = `${ik("takas")} Yedek çağrısı açık: ${esc(yedekYazi(p.yedek))}`;
      d.push(icerde ? `<button class="dug kucuk" type="button" data-sp-u="yedek-git" data-sp-u-no="${esc(p.yedek.id)}">${y}</button>` : `<a class="dug kucuk" href="${esc(projeAdres(p.proje_id))}" data-sp-u-yg="${esc(p.anahtar)}">${y}</a>`);
    } else if (kirmizi && yazar && p.kalan > 0) d.push(`<button class="dug kucuk ana" type="button" data-sp-u="yedek" data-sp-u-no="${esc(p.anahtar)}">${ik("takas")} Yedek bul</button>`);
    if (yeniTarihVar(p) && yazar) d.push(`<button class="dug kucuk" type="button" data-sp-u="tarih-kabul" data-sp-u-no="${esc(p.anahtar)}">${ik("takvim")} Yeni tarihi kabul et</button>`);
    if (sorunlu && yazar) d.push(`<a class="dug kucuk" href="${esc(mesajAdres(p))}" data-sp-u-ms="${esc(p.anahtar)}">${ik("sohbet")} Durumu sor</a>`);
    const metin = sorunlu && p.neden ? `<p class="sp-u-neden${kirmizi ? " kirmizi" : ""}">${esc(p.neden)}</p>` : "";
    const tarih = yeniTarihVar(p) ? `<p class="sp-u-neden sade">Firmanın yeni tarihi ${esc(S.tarih(p.tahmini))}, sözü ${esc(S.tarih(p.teslim))} idi.</p>` : erkenTarih(p) ? `<p class="sp-u-neden sade">Firma erken bitirecek: ${esc(S.tarih(p.tahmini))}. Sözü ${esc(S.tarih(p.teslim))} idi.</p>` : "";
    return metin || tarih || d.length ? `<div class="sp-u-alt2"><div>${metin}${tarih}</div>${d.length ? `<div class="sp-u-alt2-dug">${d.join("")}</div>` : ""}</div>` : "";
  }
  function seritHtml(P, ops) {
    return S.serit({
      satirlar: (P.paylar || []).map(p => ({
        anahtar: p.anahtar, basla: p.basla, teslim: p.teslim, tahmini: p.tahmini, bitti: p.bitti, oran: p.oran, durum: p.durum,
        ad: `<button class="sp-u-ad" type="button" data-sp-u="pay" data-sp-u-no="${esc(p.anahtar)}" >${logoK({ad:p.firma_ad,logo:p.logo})}<span>${esc(p.firma_ad)}</span></button>`,
        alt: `${esc(p.kalem_ad)}, ${esc(miktar(p.atanan, p.birim))}${p.devirden ? ", devraldı" : ""}`,
        sag: `${S.uretimCip(p.durum)}<span>${sureHtml(p)}</span>`,
        alt2: payAlt(p, ops), veri: ` data-u-satir="${esc(p.anahtar)}"`,
      })),
      isaretler: P.musteri_teslim ? [{ tarih: P.musteri_teslim, ad: "Müşteri teslimi" }] : [],
    });
  }
  // Satırın boş yerine basmak da payı açar; düğme ve bağlantılar kendi işini yapar.
  const satirBul = t => t.closest("a,button,input,select,textarea,label,summary") ? null : t.closest("[data-u-satir]");

  function oranHtml(P) {
    const l = P.paylar || [], birimler = new Set(l.map(p => p.birim || "adet"));
    const topla = k => l.reduce((t, p) => t + (Number(p[k]) || 0), 0);
    const v = { oran: P.oran, atanan: topla("atanan"), biten: topla("biten"), birim: birimler.size === 1 ? [...birimler][0] : "parça", durum: P.hepsi_teslim ? "teslim" : P.uretim_durum, anahtar: `proje-${P.id}` };
    return { mini: S.ilerleme(v, { mini: true }), tam: birimler.size === 1 ? S.ilerleme(v) : S.ilerleme(v, { mini: true }) };
  }

  // ---------------- ortak işlemler ----------------
  async function tarihKabul(p, dug, uygula) {
    if (!await S.onay({ baslik: "Firmanın yeni tarihi kabul edilsin mi?", metin: `${p.firma_ad} için yeni teslim tarihi ${S.tarih(p.tahmini)} olur ve iş bu tarihe göre izlenir. Müşteriye söylediğin tarih değişmez.`, evet: "Yeni tarihi kabul et" })) return;
    await window.SP.islem(dug, async () => {
      const r = await post(uyol(p.davet_id, p.kalem_id), { islem: "tarih_kabul" });
      tost("Yeni tarih kabul edildi.");
      uygula(r);
    });
  }
  async function tamamla(P, dug, sonra) {
    if (!await S.onay({ baslik: "Proje tamamlandı olarak işaretlensin mi?", metin: `${P.hepsi_teslim ? "" : "Daha teslim alınmamış iş var. "}Müşteriye ve iş verilen firmalara bildirim gider.`, evet: "Projeyi tamamla" })) return;
    await window.SP.islem(dug, async () => {
      await post(pyol(P.id, "/durum"), { islem: "tamamla", notu: "" });
      tost("Proje tamamlandı.");
      sonra();
    });
  }
  function teslimAc(P, uygula) {
    const oneri = P.musteri_gec && P.tahmini_bitis ? P.tahmini_bitis : P.erken_bitis || P.musteri_teslim || "";
    const kap = window.SP.modal("Müşteriye yeni teslim tarihi", `${P.kod}, ${P.sahip_ad || P.baslik}`, `<form class="form-iz" novalidate>
      <p class="kucuk">${P.musteri_teslim ? `Müşteri şu an ${esc(S.tarih(P.musteri_teslim))} tarihini biliyor. ` : ""}${P.tahmini_bitis ? `Üretimin beklenen bitişi ${esc(S.tarih(P.tahmini_bitis))}. ` : ""}Kaydedince müşteriye bildirim gider.</p>
      <label class="alan-g">Yeni teslim tarihi<input class="g sp-u-dar" type="date" name="tarih" min="${bugun()}" value="${esc(oneri)}"></label>
      <label class="alan-g">Müşteriye not (isteğe bağlı)<textarea class="g" name="notu" rows="3" maxlength="500" placeholder="Örn. Kaplama bir gün uzadı."></textarea></label>
      <p class="kucuk">Nota firma adı yazma; müşteri bu notu aynen görür.</p>
      <p class="mesaj" role="alert" data-u-hata></p>
      <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit">${ik("gonder")} Müşteriye bildir</button></div></form>`);
    const f = $("form", kap());
    f.elements.tarih.focus();
    f.addEventListener("input", e => e.target.removeAttribute("aria-invalid"));
    f.addEventListener("submit", e => {
      e.preventDefault();
      const tarih = f.elements.tarih.value;
      if (!tarih) return alanHata(f, "tarih", "Yeni teslim tarihini seç.");
      if (tarih < bugun()) return alanHata(f, "tarih", "Tarih bugünden önce olamaz.");
      window.SP.islem($('[type="submit"]', f), async () => {
        const r = await post(pyol(P.id, "/teslim-tarihi"), { tarih, notu: f.elements.notu.value.trim() });
        if (kap()) modal.close();
        tost("Yeni tarih müşteriye bildirildi.");
        uygula(r);
      }, { bekle: "Gönderiliyor", hataEl: $("[data-u-hata]", f) });
    });
  }

  // ---------------- fotoğraf ve geçmiş parçaları ----------------
  function fotoHtml(l, { yazar, firma }) {
    if (!l.length) return '<p class="kucuk sp-u-yok">Henüz fotoğraf yok.</p>';
    return `<ul class="sp-u-fotolar">${l.map(f => `<li>
      <button class="sp-u-foto" type="button" data-sp-u="foto-ac" data-sp-u-no="${esc(f.id)}" aria-label="${esc(`${f.kalem_ad || "Üretim"} fotoğrafını büyüt`)}"><img src="${esc(yerel(f.kucuk))}" alt="" loading="lazy"></button>
      <div class="sp-u-foto-yazi">${firma ? `<b>${esc(f.firma_ad)}</b>` : ""}<span>${esc(f.kalem_ad)}</span>${f.notu ? `<span>${esc(f.notu)}</span>` : ""}<small>${esc(S.tarihSaat(f.zaman))}</small>${f.musteriye_acik ? '<span class="cip yesil">Müşteri görüyor</span>' : '<span class="cip">Müşteriye kapalı</span>'}</div>
      ${yazar ? `<div class="sp-u-foto-dug"><button class="dug kucuk" type="button" data-sp-u="foto-musteri" data-sp-u-no="${esc(f.id)}">${ik(f.musteriye_acik ? "gozkapali" : "goz")} ${f.musteriye_acik ? "Müşteriye kapat" : "Müşteriye aç"}</button>${f.silinebilir ? `<button class="dug kucuk hayalet sp-p-tehlike" type="button" data-sp-u="foto-sil" data-sp-u-no="${esc(f.id)}" aria-label="Fotoğrafı sil" title="Fotoğrafı sil">${ik("cop")}</button>` : ""}</div>` : ""}
    </li>`).join("")}</ul>`;
  }
  function kayitHtml(l, { firma, hepsi, sinir = 8 }) {
    if (!l.length) return '<p class="kucuk sp-u-yok">Henüz hareket yok.</p>';
    const g = hepsi ? l : l.slice(0, sinir);
    return `<ol class="sp-u-kayitlar">${g.map(k => `<li class="t-${esc(k.tur)}"><span class="sp-u-kayit-ik">${ik(KAYIT_IK[k.tur] || "bilgi")}</span><div><b>${esc(k.metin)}</b><small>${esc([firma ? k.firma_ad : "", firma ? k.kalem_ad : "", k.kim && k.kim !== k.firma_ad ? `${k.kim} girdi` : "", S.tarihSaat(k.zaman)].filter(Boolean).join(", "))}</small></div></li>`).join("")}</ol>
      ${l.length > sinir && !hepsi ? `<button class="dug kucuk" type="button" data-sp-u="gecmis-hepsi">${sayi(l.length)} hareketin hepsini göster</button>` : ""}`;
  }
  // Fotoğraf düğmeleri iş ayrıntılarında ve sekmede aynı. Bu fonksiyon tıklamayı üstlendiyse true döner.
  function fotoTik(ad, no, dug, fotolar, yenile) {
    const f = fotolar.find(x => String(x.id) === String(no));
    if (!["foto-ac", "foto-musteri", "foto-sil"].includes(ad)) return false;
    if (!f) return true;
    if (ad === "foto-ac") window.SP.resim(f.buyuk, f.kalem_ad || "Üretim fotoğrafı", [f.firma_ad, S.tarihSaat(f.zaman)].filter(Boolean).join(", "));
    else if (ad === "foto-musteri") window.SP.islem(dug, async () => {
      await post(`/api/panel/uretim-foto/${encodeURIComponent(f.id)}/musteriye`, { acik: f.musteriye_acik ? 0 : 1 });
      tost(f.musteriye_acik ? "Fotoğraf müşteriye kapatıldı." : "Müşteri bu fotoğrafı artık görüyor.");
      await yenile();
    });
    else (async () => {
      if (!await S.onay({ baslik: "Fotoğraf silinsin mi?", metin: `${f.musteriye_acik ? "Müşteri de artık göremez. " : ""}Silinen fotoğraf geri gelmez.`, evet: "Fotoğrafı sil", tehlike: true })) return;
      await window.SP.islem(dug, async () => { await post(`/api/panel/uretim-foto/${encodeURIComponent(f.id)}/sil`); tost("Fotoğraf silindi."); await yenile(); });
    })();
    return true;
  }

  // ---------------- gönderimler ----------------
  // Her "yola çıktı" işareti ayrı bir karttır. on: aynı kart hem sekmede hem pencerede olabilir, alan kimlikleri karışmasın.
  const dijitalMi = t => Boolean(S.TUR[t]?.dijital);
  function gonderimHtml(l, { yazar, on, adres = "" }) {
    if (!l.length) return "";
    const hata = '<p class="mesaj" role="alert" data-u-hata></p>';
    const dugme = s => {
      if (!yazar) return "";
      const dij = dijitalMi(s.tur), b = esc(s.birim || "adet"), bek = yuvarla(s.bekleyen || 0), n = `${on}-${s.id}`;
      const yolu = s.aktarma ? s.yer : "musteri", bizde = yolu !== "musteri", alindi = !bek && s.alinan > 0, sor = bek || s.alinan;
      const sade = [
        yolu === "ostime" && bek > 0 ? `<button class="dug ana" type="button" data-sp-u="sv" data-sp-u-no="ostim_al:${s.id}">${ik("paket")} Teslim aldım</button>` : "",
        !bizde && bek > 0 ? `<button class="dug ana" type="button" data-sp-u="sv" data-sp-u-no="teslim:${s.id}">${ik("bayrak")} ${dij ? "Müşteri kabul etti" : "Müşteri teslim aldı"}${s.alinan > 0 || s.sorunlar?.length ? ` (${esc(miktar(bek, s.birim))})` : ""}</button>` : "",
        s.sorunlar?.length ? "" : `<button class="dug" type="button" data-sp-u="sv" data-sp-u-no="geri_al:${s.id}">${ik("geri")} ${!(s.alinan > 0) && yolu === "ostimde" ? "Teslim aldım işaretini geri al" : !(s.alinan > 0) && s.musteri_z ? "Müşteriye gönderdim işaretini geri al" : s.alinan > 0 ? (dij ? "Kabul işaretini geri al" : "Teslim işaretini geri al") : dij ? "Gönderildi işaretini geri al" : "Yola çıktı işaretini geri al"}</button>`,
      ].join("");
      const yolla = yolu === "ostimde" && bek > 0 && !(s.sorunlu > 0) ? `<form class="sp-u-ic" data-u-sv="musteriye:${s.id}" novalidate>${adres ? `<p class="kucuk"><b>Teslimat adresi:</b> ${esc(adres)}</p>` : ""}<div class="sp-u-alanlar"><label class="alan-g">Müşteriye giden kargo no (isteğe bağlı)<input class="g" id="${n}-mno" name="takip" type="text" maxlength="80" autocomplete="off"></label><button class="dug ana" type="submit">${ik("kamyon")} Müşteriye gönder (${esc(miktar(bek, s.birim))})</button></div>${hata}</form>` : "";
      return `${yolla}${sade ? `<div class="sp-sv-dug">${sade}</div>` : ""}
        ${sor > 0 ? `<details class="sp-p-ac" data-u-ac="${n}-sorun"><summary>${dij ? "Müşteri düzeltme istedi" : bizde ? "Gelen üründe sorun var" : alindi ? "Müşteri sonradan sorun bildirdi" : "Müşteri sorun bildirdi"}</summary><form class="sp-u-ic" data-u-sv="sorun:${s.id}" novalidate><div class="sp-u-alanlar">
          <label class="alan-g">Sorun ne?<select class="g" id="${n}-tur" name="tur">${(dij ? [["yanlis", "Yanlış ya da kusurlu"], ["eksik", "Eksik"]] : [["eksik", "Eksik geldi"], ["hasarli", "Hasarlı geldi"], ["yanlis", "Yanlış ya da kusurlu geldi"]]).map(([v, ad]) => `<option value="${v}">${ad}</option>`).join("")}</select></label>
          <label class="alan-g">Sorunlu miktar (${b})<input class="g" id="${n}-adet" name="adet" type="number" inputmode="decimal" min="0" max="${sor}" step="any" value="${sor}"></label></div>
          <label class="alan-g">${bizde ? "Sorunu kısaca yaz" : "Müşteri ne dedi?"}<textarea class="g" id="${n}-metin" name="metin" rows="2" maxlength="1000"></textarea></label>
          <p class="kucuk">Firma bu yazıyı görmez; yalnız sorunun türünü ve miktarını görür. ${bizde ? "Geri kalanı sende bekler, müşteriye gönderirsin. Müşteri de sorunun türünü ve miktarını görür, yazdığını görmez." : "Geri kalan miktar teslim alınmış sayılır."}</p>
          <div><button class="dug" type="submit">${ik("uyari")} Sorunu kaydet</button></div>${hata}</form></details>` : ""}
        ${bek > 0 ? `<details class="sp-p-ac" data-u-ac="${n}-takip"><summary>${dij ? "Teslim bağlantısını değiştir" : (s.musteri_z ? s.musteri_takip : s.takip) ? "Kargo numarasını düzelt" : "Kargo numarası ekle"}</summary><form class="sp-u-ic" data-u-sv="takip:${s.id}" novalidate><div class="sp-u-alanlar">
          <label class="alan-g">${dij ? "Teslim bağlantısı" : "Kargo ya da irsaliye no"}<input class="g" id="${n}-no" name="takip" type="${dij ? "url" : "text"}" maxlength="${dij ? 500 : 80}" autocomplete="off" value="${esc((s.musteri_z ? s.musteri_takip : s.takip) || "")}"></label>
          <button class="dug" type="submit">Kaydet</button></div>${hata}</form></details>` : ""}`;
    };
    const sorunDugme = (t, s) => {
      if (!yazar && t.durum === "acik") return "";   // iade, sipariş tamamlansa da yürür
      const dij = dijitalMi(s.tur), n = `${on}-t${t.id}`;
      if (t.durum === "acik") return `<form class="sp-u-ic sp-u-karar" data-u-sv="karar:${t.id}" novalidate><div class="sp-u-alanlar">
          <label class="alan-g">Ne yapılacak?<select class="g" id="${n}-cozum" name="cozum"><option value="">Seç</option>${dij ? "" : t.tur === "eksik" ? `<option value="yeniden_gonder">Eksik kalan firmada duruyor, göndersin</option>` : ""}<option value="yeniden_yap"${!dij && t.tur !== "eksik" ? " selected" : ""}>${dij ? "Firma düzeltip yeniden göndersin" : t.tur === "eksik" ? "Firmada kalmamış, yeniden yapıp göndersin" : "Firma yeniden yapıp göndersin"}</option>${!dij && t.tur !== "eksik" ? `<option value="yeniden_gonder">Firmanın elinde fazladan sağlam ürün var, onu göndersin</option>` : ""}<option value="kapat">${t.yer === "ostim" ? "Sorun yok, müşteriye gönderilecek" : "Sorun kapansın, teslim alındı sayılsın"}</option></select></label>
          <label class="alan-g">Not (isteğe bağlı)<input class="g" id="${n}-not" name="notu" type="text" maxlength="500"></label></div>
          ${t.tur !== "eksik" && !dij ? `<label class="sp-u-secenek"><input type="checkbox" name="iade" checked><span>${t.yer === "ostim" ? "Sorunlu ürün sende; firmaya geri göndereceksin." : "Sorunlu ürün iade edilsin: müşteri OSTİM'e gönderir, sen firmaya gönderirsin. Müşterinin göndereceği adresi nota yaz."}</span></label>` : ""}
          <p class="kucuk">${t.yer === "ostim" ? "Kararı firma da müşteri de görür; notu yalnız firma görür." : "Kararı ve notu müşteri de firma da görür."} Nota firma ya da müşteri adı yazma.</p>
          <div><button class="dug ana" type="submit">${ik("tik")} Kararı bildir</button></div>${hata}</form>`;
      const bize = ana => `<button class="dug${ana ? " ana" : ""}" type="button" data-sp-u="sv" data-sp-u-no="iade_ostim:${t.id}">${ik("paket")} İade bize ulaştı</button>`;
      if (t.iade === "bekliyor") return `<form class="sp-u-ic" data-u-sv="iade_gonder:${t.id}" novalidate><div class="sp-u-alanlar"><label class="alan-g">Müşterinin kargo no (isteğe bağlı)<input class="g" id="${n}-iade" name="takip" type="text" maxlength="80" autocomplete="off"></label><button class="dug" type="submit">${ik("kamyon")} Müşteri geri gönderdi</button>${bize(false)}</div>${hata}</form>`;
      if (t.iade === "yolda") return `<div class="sp-sv-dug">${bize(true)}</div>`;
      if (t.iade === "ostimde") return `<form class="sp-u-ic" data-u-sv="iade_firma:${t.id}" novalidate><div class="sp-u-alanlar"><label class="alan-g">Firmaya giden kargo no (isteğe bağlı)<input class="g" id="${n}-iadef" name="takip" type="text" maxlength="80" autocomplete="off"></label><button class="dug ana" type="submit">${ik("kamyon")} Firmaya gönderdik</button></div>${hata}</form>`;
      if (t.iade === "firmaya") return `<div class="sp-sv-dug"><button class="dug" type="button" data-sp-u="sv" data-sp-u-no="iade_al:${t.id}">${ik("paket")} Firma iadeyi aldı</button></div>`;
      return "";
    };
    return `<ul class="sp-svler">${l.map(s => `<li>${S.sevkiyat(s, { kim: "panel", dugme, sorunDugme })}</li>`).join("")}</ul>`;
  }
  async function gonderimTik(no, dug, l, uygula) {
    const [ad, id] = String(no).split(":"), s = l.find(x => String(x.id) === id);
    if (ad === "geri_al") {
      if (!s) return;
      const metin = !(s.alinan > 0) && s.aktarma && s.yer !== "ostime" ? (s.yer === "ostimde" ? "Gönderim yeniden OSTİM'e geliyor görünür. Firmaya haber gider." : "Gönderim yeniden sende görünür. Müşteriye haber gider.") : s.alinan > 0 ? `${miktar(s.alinan, s.birim)} ${s.kalem_ad} yeniden yolda görünür. Müşteri de böyle görür.` : `${miktar(s.adet, s.birim)} ${s.kalem_ad} yeniden gönderilmeyi bekler. Firmaya haber gider, müşterinin ekranından bu gönderim kalkar.`;
      if (!await S.onay({ baslik: "Bu işaret geri alınsın mı?", metin, evet: "Geri al" })) return;
    }
    const yol = ad.startsWith("iade_") ? `/api/panel/teslim-sorun/${encodeURIComponent(id)}` : `/api/panel/sevkiyat/${encodeURIComponent(id)}`;
    await window.SP.islem(dug, async () => { const r = await post(yol, { islem: ad }); tost({ ostim_al: "Teslim aldın. Şimdi müşteriye gönder.", teslim: "Teslim alındı olarak işaretlendi.", geri_al: "İşaret geri alındı.", iade_ostim: "İade OSTİM'e ulaştı. Şimdi firmaya gönder.", iade_al: "İade firmaya ulaştı olarak işaretlendi." }[ad] || "Kaydedildi."); uygula(r); });
  }
  function gonderimSun(f, l, uygula) {
    const [ad, id] = f.dataset.uSv.split(":"), e = f.elements;
    mesaj($("[data-u-hata]", f), "");
    let yol = `/api/panel/teslim-sorun/${encodeURIComponent(id)}`, v, tamam;
    if (ad === "musteriye") {
      yol = `/api/panel/sevkiyat/${encodeURIComponent(id)}`;
      v = { islem: ad, takip: e.takip.value.trim() }; tamam = "Müşteriye gönderildi. Müşteriye haber gitti.";
    } else if (ad === "sorun" || ad === "takip") {
      const s = l.find(x => String(x.id) === id);
      if (!s) return;
      yol = `/api/panel/sevkiyat/${encodeURIComponent(id)}`;
      if (ad === "sorun") {
        const n = adetOku(f, "adet", { acik: true, encok: s.bekleyen || s.alinan, birim: s.birim }); if (n === null) return;
        const metin = e.metin.value.trim();
        if (e.tur.value !== "eksik" && metin.length < 3) return alanHata(f, "metin", "Sorunu kısaca yaz.");
        v = { islem: "sorun", tur: e.tur.value, adet: n, metin }; tamam = "Sorun kaydedildi. Şimdi ne yapılacağına karar ver.";
      } else {
        const t = e.takip.value.trim();
        if (!t) return alanHata(f, "takip", dijitalMi(s.tur) ? "Bağlantıyı yaz." : "Numarayı yaz.");
        if (dijitalMi(s.tur) && !/^https?:\/\/\S+$/i.test(t)) return alanHata(f, "takip", "Bağlantı http:// ya da https:// ile başlamalı.");
        v = { islem: "takip", takip: t }; tamam = "Kaydedildi.";
      }
    } else if (ad === "karar") {
      if (!e.cozum.value) return alanHata(f, "cozum", "Ne yapılacağını seç.");
      v = { islem: "karar", cozum: e.cozum.value, notu: e.notu.value.trim(), iade: e.iade?.checked && e.cozum.value !== "kapat" ? 1 : 0 }; tamam = "Karar müşteriye ve firmaya bildirildi.";
    } else { v = { islem: ad, takip: e.takip.value.trim() }; tamam = ad === "iade_firma" ? "İade firmaya gönderildi. Firmaya haber gitti." : "İade yolda olarak işaretlendi."; }
    window.SP.islem($('[type="submit"]', f), async () => { const r = await post(yol, v); f.reset(); tost(tamam); uygula(r); }, { bekle: "Kaydediliyor", hataEl: $("[data-u-hata]", f) });
  }

  // ---------------- iş ayrıntıları ----------------
  function payAc(pid, no, { veri, degisti, alan, geri }) {
    let D = veri, istek = 0, hepsi = false, yukluyor = false, birak = () => {};
    const ilk = payBul(D, no);
    alan.innerHTML = `<article class="kart sp-u-pay">
      <div class="is-bas"><button type="button" class="dug" data-geri>${ik("geri")} Tüm işler</button>${logoK({ad:ilk.firma_ad,logo:ilk.logo},true)}<div><h2>${esc(ilk.firma_ad)}</h2><span class="kucuk">${esc(ilk.kalem_ad)} · ${esc(D.proje.kod)}</span></div></div>
      <nav class="is-nav" aria-label="İş ayrıntıları"></nav>
      <div data-u-b="durum" tabindex="-1">${S.iskelet(3)}</div><div data-u-b="islem"></div><section data-u-b="gon-kutu" hidden><h3>Gönderimler</h3><div data-u-b="gon"></div></section><div data-u-b="rota"></div><div data-u-b="form"></div>
      <section data-u-b="foto-kutu" hidden><div class="sp-u-bolum-bas"><h3>Fotoğraflar</h3><span data-u-ekle></span></div><p class="kucuk" role="status" data-u-yukleme></p><div data-u-b="foto"></div></section>
      <section data-u-b="gecmis-kutu" hidden><h3>Bu işin geçmişi</h3><div data-u-b="gecmis"></div></section><div data-u-b="hareket"></div></article>`;
    const kart = alan.firstElementChild, kap = () => kart.isConnected ? kart : null;
    const gruplar = [["İş takibi","durum","islem","form"],["Gönderimler ve sorunlar","gon-kutu"],["Rota","rota"],["Kargo hareketleri","hareket"],["Fotoğraflar","foto-kutu"],["Geçmiş","gecmis-kutu"]];
    let aktif = 0;
    const gezin = i => {
      aktif = i;
      gruplar.forEach(([, ...bolum], j) => bolum.forEach(ad => B(ad).classList.toggle("is-gizli", j !== i)));
      $$("[data-is-tab]", kart).forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.isTab === i)));
      const rota = $('[data-sp-u="rota"]', kart);
      if (i === 2 && rota && !rota.hidden && !rota.disabled) rotaAc(rota);
    };
    kart.querySelector("[data-geri]").onclick = geri;
    kart.querySelector("nav").onclick = e => { const b=e.target.closest("[data-is-tab]"); if(b) gezin(+b.dataset.isTab); };
    const K = kap(), B = ad => $(`[data-u-b="${ad}"]`, K), pay = () => payBul(D, no);

    function ciz() {
      const p = pay();
      if (!kap()) return;
      if (!p) {
        gezin(0); K.querySelector("nav").hidden = true;
        yaz(B("durum"), S.bos("Bu iş artık bu firmada değil", "Başka firmaya devredilmiş ya da kaldırılmış olabilir.", "paket"));
        ["islem", "rota", "form"].forEach(x => yaz(B(x), ""));
        B("gon-kutu").hidden = B("foto-kutu").hidden = B("gecmis-kutu").hidden = true;
        return;
      }

      const dij = dijitalMi(p.tur), benimSv = (D.sevkiyatlar || []).filter(x => Number(x.davet_id) === Number(p.davet_id) && Number(x.kalem_id) === Number(p.kalem_id));
      const yazar = D.yazabilir, kirmizi = KIRMIZI.includes(p.durum), gonderilecek = yuvarla(Math.max(0, p.biten - p.sevk_adet)), yolda = yuvarla(Math.max(0, p.sevk_adet - p.teslim_adet));
      const bilgi = [
        ["Teslim sözü", p.teslim ? `${esc(S.tarih(p.teslim))}, ${sureHtml(p)}` : "Tarih verilmemiş"],
        p.tahmini ? ["Firmanın yeni tarihi", `${esc(S.tarih(p.tahmini))}${erkenTarih(p) ? ' <span class="cip yesil">Erken bitecek</span>' : ""}`] : null,
        p.sevk_adet > 0 ? [dij ? "Müşteriye gönderilen" : "Yola çıkan", esc(miktar(p.sevk_adet, p.birim))] : null,
        p.teslim_adet > 0 ? [dij ? "Kabul edilen" : "Teslim alınan", esc(miktar(p.teslim_adet, p.birim))] : null,
        p.sorun ? ["Yetişmeyecek", `${esc(miktar(p.sorun.adet, p.birim))}${p.sorun.metin ? `, ${esc(p.sorun.metin)}` : ""}`] : null,
        p.malzeme ? ["Malzeme", esc(p.malzeme)] : null,
      ].filter(Boolean);
      yaz(B("durum"), `<div class="sp-u-pay-ust">${S.uretimCip(p.durum)}${p.asama !== p.durum ? `<span class="kucuk">${esc(S.UASAMA[p.asama] || "")}</span>` : ""}${p.hesap_var ? "" : '<span class="cip amber">Portal hesabı yok</span>'}</div>
        ${p.neden ? `<p class="sp-u-neden buyuk${kirmizi ? " kirmizi" : p.durum === "riskli" ? "" : " sade"}">${esc(p.neden)}</p>` : ""}
        ${S.ilerleme({ ...p, anahtar: `pencere-${p.anahtar}` })}
        <dl class="sp-p-dl">${bilgi.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>`);

      const dug = (is, ikon, ad, ana) => `<button class="dug${ana ? " ana" : ""}" type="button" data-sp-u="is" data-sp-u-no="${is}">${ik(ikon)} ${ad}</button>`;
      const yarisi = Number.isInteger(p.atanan) ? Math.ceil(p.atanan / 2) : yuvarla(p.atanan / 2), yari = p.biten < p.atanan / 2 && yarisi < p.atanan, d = [];
      if (p.asama === "bekliyor") d.push(dug("basladi", "oynat", "Başladı", true));
      if (yari) d.push(dug("yari", "yarim", "Yarısı bitti", p.asama === "uretimde"));
      if (p.biten < p.atanan) d.push(dug("hazir", "tik", "Hepsi bitti", p.asama === "uretimde" && !yari));
      if (yolda > 0 && !benimSv.length) d.push(dug("teslim", "bayrak", `Teslim alındı${p.teslim_adet > 0 || p.sevk_adet < p.atanan ? ` (${esc(miktar(yolda, p.birim))})` : ""}`, p.asama === "sevk"));
      if (p.sorun) d.push(dug("sorun_kapat", "tik", "Yetiştirecek, sorunu kapat"));
      if (yeniTarihVar(p)) d.push(`<button class="dug" type="button" data-sp-u="tarih-kabul" data-sp-u-no="${esc(no)}">${ik("takvim")} Yeni tarihi kabul et</button>`);
      if (p.yedek) d.push(`<a class="dug" href="${esc(projeAdres(p.proje_id))}" data-sp-u="git">${ik("takas")} Yedek çağrısı açık: ${esc(yedekYazi(p.yedek))}</a>`);
      else if (p.kalan > 0) d.push(`<button class="dug" type="button" data-sp-u="yedek" data-sp-u-no="${esc(no)}">${ik("takas")} Yedek bul</button>`);
      d.push(`<a class="dug" href="${esc(mesajAdres(p))}" data-sp-u="git">${ik("sohbet")} Durumu sor</a>`);
      if (p.sevk_adet > 0 && !benimSv.length) d.push(dug("geri_al", "geri", p.teslim_adet > 0 ? "Teslim işaretini geri al" : "Sevk işaretini geri al"));
      yaz(B("islem"), yazar ? `<p class="kucuk">Firma haber verdiyse onun adına işaretle.</p><div class="sp-p-dugler">${d.join("")}</div>` : "");

      B("gon-kutu").hidden = !benimSv.length;
      const sorunlu = benimSv.filter(s=>s.durum==="sorun" || s.sorunlar?.some(t=>t.durum==="acik") || S.iadeAcik(s,"panel"));
      const kalan = benimSv.filter(s=>!sorunlu.includes(s));
      const sevk = (l,on) => l.length ? gonderimHtml(l,{yazar,on,adres:D.proje?.teslim_adres}) : "";
      yaz(B("gon"), (sorunlu.length ? `<h3 class="bekleyen">${ik("uyari")} İşlem bekleyen gönderimler · ${sorunlu.length}</h3>${sevk(sorunlu,"svps")}` : "") +
        (sorunlu.length && kalan.length ? `<details class="sp-p-ac" data-u-ac="diger"><summary>Diğer gönderimler (${kalan.length})</summary>${sevk(kalan,"svp")}</details>` : sevk(kalan,"svp")));
      yaz(B("rota"), !dij && (gonderilecek > 0 || yolda > 0 || p.sevk_adet > 0) ? `<section class="sp-u-rota"><div class="sp-u-bolum-bas"><h3>Sevkiyat rotası</h3><button class="dug kucuk" type="button" data-sp-u="rota">${ik("konum")} Rotayı haritada göster</button></div><div data-u-rota></div></section>` : "");

      const hataP = '<p class="mesaj" role="alert" data-u-hata></p>', ad = esc(p.birim || "adet");
      const f = [];
      if (gonderilecek > 0) f.push(`<form class="sp-u-kutu" data-u-form="sevk" novalidate><h3>${esc(miktar(gonderilecek, p.birim))} gönderilmeyi bekliyor</h3><div class="sp-u-alanlar">
        <label class="alan-g">${dij ? "Gönderilen" : "Yola çıkan"} (${ad})<input class="g" id="sp-u-sevk" name="adet" type="number" inputmode="decimal" min="0" max="${gonderilecek}" step="any" value="${gonderilecek}"></label>
        <label class="alan-g">${dij ? "Teslim bağlantısı" : "Kargo ya da irsaliye no (isteğe bağlı)"}<input class="g" id="sp-u-takip" name="takip" type="${dij ? "url" : "text"}" maxlength="${dij ? 500 : 80}" autocomplete="off"${dij ? ' placeholder="https://"' : ""}></label>
        <button class="dug${p.asama === "hazir" ? " ana" : ""}" type="submit">${ik(dij ? "gonder" : "kamyon")} ${dij ? "Müşterinin incelemesine gönder" : "Yola çıktı"}</button></div>${hataP}</form>`);
      if (p.sevk_adet < p.atanan) f.push(`<form class="sp-u-kutu" data-u-form="ilerleme" novalidate><h3>Miktar gir</h3><div class="sp-u-alanlar">
        <label class="alan-g">Bugüne kadar toplam biten (${ad})<input class="g" id="sp-u-biten" name="adet" type="number" inputmode="decimal" min="0" max="${esc(p.atanan)}" step="any" value="${esc(p.biten)}"></label>
        <button class="dug" type="submit">Miktarı kaydet</button></div>${hataP}</form>`);
      if (p.sevk_adet < p.atanan) f.push(`<details class="sp-p-ac" data-u-ac="tarih"><summary>Yeni tahmini tarih</summary><form class="sp-u-ic" data-u-form="tarih" novalidate><div class="sp-u-alanlar">
        <label class="alan-g">Firma ne zaman bitirir?<input class="g" id="sp-u-tarih" name="tarih" type="date" min="${bugun()}" value="${esc(p.tahmini || "")}"></label>
        <button class="dug" type="submit">Tarihi kaydet</button>${p.tahmini ? dug("tarih_sil", "cop", "Yeni tarihi sil") : ""}</div>${hataP}</form></details>`);
      if (p.kalan > 0) f.push(`<details class="sp-p-ac" data-u-ac="sorun"><summary>Yetiştiremiyor</summary><form class="sp-u-ic" data-u-form="sorun" novalidate><div class="sp-u-alanlar">
        <label class="alan-g">Yetişmeyecek (${ad})<input class="g" id="sp-u-sorun" name="adet" type="number" inputmode="decimal" min="0" max="${esc(p.kalan)}" step="any" value="${esc(p.sorun?.adet ?? p.kalan)}"></label>
        <label class="alan-g">Sebep<input class="g" id="sp-u-sebep" name="sebep" type="text" maxlength="300" list="sp-u-sebepler" value="${esc(p.sorun?.metin || "")}"></label>
        <button class="dug" type="submit">${ik("uyari")} Yetiştiremiyor olarak işaretle</button></div>${hataP}</form></details>`);
      f.push(`<details class="sp-p-ac" data-u-ac="not"><summary>Not ekle</summary><form class="sp-u-ic" data-u-form="not" novalidate>
        <label class="alan-g">Not<textarea class="g" id="sp-u-not" name="notu" rows="3" maxlength="1000"></textarea></label><div><button class="dug" type="submit">Notu kaydet</button></div>${hataP}</form></details>`);
      yaz(B("form"), yazar ? `<div class="sp-u-formlar">${f.join("")}</div><datalist id="sp-u-sebepler">${SEBEPLER.map(s => `<option value="${esc(s)}"></option>`).join("")}</datalist>` : "");

      const benim = x => Number(x.davet_id) === Number(p.davet_id) && Number(x.kalem_id) === Number(p.kalem_id);
      const hareket = (D.kargo || []).filter(g => g.davet_id != null && g.kalem_id != null ? benim(g) : g.firma_ad === p.firma_ad && g.kalem_ad === p.kalem_ad);
      yaz(B("hareket"), hareket.map(g => S.kargo(g,{kim:"panel", son:Infinity, baslik:g.kalem_ad})).join(""));
      const varMi = [true, benimSv.length, !!B("rota").innerHTML, !!B("hareket").innerHTML, true, true];
      yaz(K.querySelector("nav"), gruplar.map(([ad],i) => varMi[i] ? `<button type="button" data-is-tab="${i}">${ad}${i===1 ? " · "+benimSv.length : ""}</button>` : "").join(""));
      if (!K.dataset.ilk && sorunlu.length) aktif=1;
      K.dataset.ilk="1";
      gezin(varMi[aktif] ? aktif : 0);
      const fotolar = (D.fotolar || []).filter(benim), kayitlar = (D.kayitlar || []).filter(benim);
      B("foto-kutu").hidden = B("gecmis-kutu").hidden = false;
      if (!yukluyor) yaz($("[data-u-ekle]", K), yazar ? `<label class="dug kucuk sp-u-dosya">${ik("kamera")} Fotoğraf ekle<input id="sp-u-dosya" type="file" accept="image/jpeg,image/png,image/webp" multiple></label>` : "");
      yaz(B("foto"), fotoHtml(fotolar, { yazar, firma: false }));
      yaz(B("gecmis"), kayitHtml(kayitlar, { firma: false, hepsi, sinir: 6 }));
    }
    const uygula = r => { istek++; D = r; ciz(); odakYerine(); degisti?.(r); };
    // Basılan düğme yeniden çizimle kalktıysa klavye kullanıcısı pencerenin başına döner.
    function odakYerine() { if (kap() && !K.contains(document.activeElement)) B("durum").focus({ preventScroll: true }); }
    async function yukle() {
      const n = ++istek;
      try {
        const r = await api(pyol(pid, "/uretim"));
        if (n !== istek || !kap()) return;
        D = r; ciz();
      } catch (e) {
        if (n !== istek || !kap()) return;
        if (!D) yaz(B("durum"), `${S.bos("Üretim bilgisi alınamadı", e.message, "uyari")}<div class="sp-p-orta"><button class="dug" type="button" data-sp-u="tekrar">${ik("yenile")} Tekrar dene</button></div>`);
      }
    }
    async function rotaAc(dug) {
      const p = pay(), yer = $("[data-u-rota]", K);
      if (!p || !yer) return;
      await window.SP.islem(dug, async () => {
        const r = await api("/api/panel/sevk-rota/" + encodeURIComponent(p.davet_id));
        if (!yer.isConnected) return;
        yer.innerHTML = `<p class="kucuk sp-u-rota-uc"><b>${esc(r.kalkis.ad)}</b> firmasından <b>${esc(r.varis.ad)}</b> adresine: ${esc(r.varis.adres)}</p><div data-u-harita></div>`;
        dug.hidden = true;
        await window.SPH.kur($("[data-u-harita]", yer), { ad: r.varis.ad, anahtar: "" }, r.varis, r.kalkis);
      }, { bekle: "Açılıyor" });
    }
    async function is(ad, dug) {
      const p = pay();
      if (!p) return;
      if (ad === "geri_al" && !await S.onay({ baslik: "Son işaret geri alınsın mı?", metin: p.teslim_adet > 0 ? "Son “teslim alındı” işareti kalkar; iş yeniden yolda görünür." : "Son “yola çıktı” işareti kalkar; iş yeniden gönderilmeyi bekler.", evet: "Geri al" })) return;
      const v = ad === "yari" ? { islem: "ilerleme", adet: Number.isInteger(p.atanan) ? Math.ceil(p.atanan / 2) : yuvarla(p.atanan / 2) } : ad === "tarih_sil" ? { islem: "tarih", tarih: "" } : { islem: ad };
      const tamam = { basladi: "Başladı olarak işaretlendi.", yari: "Yarısı bitti olarak işaretlendi.", hazir: "Hepsi bitti olarak işaretlendi.", teslim: "Teslim alındı.", geri_al: "Son işaret geri alındı.", sorun_kapat: "Sorun kapatıldı.", tarih_sil: "Yeni tarih silindi." }[ad];
      await window.SP.islem(dug, async () => { const r = await post(uyol(p.davet_id, p.kalem_id), v); tost(tamam || "Kaydedildi."); uygula(r); });
    }
    function sun(f) {
      const p = pay(), tur = f.dataset.uForm;
      if (!p) return;
      let yol = uyol(p.davet_id, p.kalem_id), v, tamam;
      mesaj($("[data-u-hata]", f), "");
      if (tur === "sevk" && dijitalMi(p.tur) && !/^https?:\/\/\S+$/i.test(f.elements.takip.value.trim())) return alanHata(f, "takip", "Müşterinin işi açacağı bağlantıyı yaz. http:// ya da https:// ile başlamalı.");
      if (tur === "sevk") {
        const n = adetOku(f, "adet", { acik: true, encok: yuvarla(p.biten - p.sevk_adet), birim: p.birim }); if (n === null) return;
        v = { islem: "sevk", adet: n, takip: f.elements.takip.value.trim() }; tamam = dijitalMi(p.tur) ? "Müşterinin incelemesine gönderildi." : `${miktar(n, p.birim)} OSTİM'e doğru yola çıktı.`;
      } else if (tur === "ilerleme") {
        const n = adetOku(f, "adet", { enaz: p.sevk_adet || 0, encok: p.atanan, birim: p.birim }); if (n === null) return;
        v = { islem: "ilerleme", adet: n }; tamam = "Miktar kaydedildi.";
      } else if (tur === "tarih") {
        const t = f.elements.tarih.value;
        if (!t) return alanHata(f, "tarih", "Yeni tarihi seç.");
        if (t < bugun()) return alanHata(f, "tarih", "Tarih bugünden önce olamaz.");
        v = { islem: "tarih", tarih: t }; tamam = "Yeni tarih kaydedildi.";
      } else if (tur === "sorun") {
        const n = adetOku(f, "adet", { acik: true, encok: p.kalan, birim: p.birim }); if (n === null) return;
        const sebep = f.elements.sebep.value.trim();
        if (!sebep) return alanHata(f, "sebep", "Sebebi yaz ya da listeden seç.");
        yol = uyol(p.davet_id, p.kalem_id, "/yetismiyor"); v = { adet: n, sebep }; tamam = "Yetiştiremiyor olarak işaretlendi. Şimdi yedek firma bulabilirsin.";
      } else {
        const notu = f.elements.notu.value.trim();
        if (!notu) return alanHata(f, "notu", "Notu yaz.");
        v = { islem: "not", notu }; tamam = "Not kaydedildi.";
      }
      window.SP.islem($('[type="submit"]', f), async () => {
        const r = await post(yol, v);
        f.reset();
        const d = f.closest("details"); if (d) d.open = false;
        tost(tamam);
        uygula(r);
      }, { bekle: "Kaydediliyor", hataEl: $("[data-u-hata]", f) });
    }
    async function fotoYukle(girdi) {
      const p = pay(), l = [...girdi.files].filter(f => /^image\//.test(f.type)), durum = $("[data-u-yukleme]", K);
      if (!p || !l.length || yukluyor) return;
      yukluyor = true;
      girdi.disabled = true; girdi.parentElement.classList.add("mesgul");
      let hata = "", tamam = 0;
      for (const [i, dosya] of l.entries()) {
        const fd = new FormData();
        fd.append("dosya", dosya); fd.append("notu", "");
        const bas = l.length > 1 ? `${i + 1} / ${l.length} fotoğraf yükleniyor` : "Fotoğraf yükleniyor";
        durum.textContent = `${bas}…`;
        try { await S.yuklePost(uyol(p.davet_id, p.kalem_id, "/foto"), fd, o => { durum.textContent = `${bas}, yüzde ${Math.round(o * 100)}`; }); tamam++; }
        catch (e) { hata = e.message; }
      }
      yukluyor = false;
      girdi.value = ""; girdi.disabled = false; girdi.parentElement.classList.remove("mesgul");
      durum.textContent = hata ? `Yüklenemeyen fotoğraf var. ${hata}` : "";
      if (tamam) { tost(tamam > 1 ? `${sayi(tamam)} fotoğraf eklendi.` : "Fotoğraf eklendi."); await yukle(); degisti?.(D); }
    }
    K.addEventListener("click", e => {
      const b = e.target.closest("[data-sp-u]");
      if (!b) return;
      const ad = b.dataset.spU, x = b.dataset.spUNo, p = pay();
      if (ad === "is") is(x, b);
      else if (ad === "sv") gonderimTik(x, b, D?.sevkiyatlar || [], uygula);
      else if (ad === "rota") rotaAc(b);
      else if (ad === "tekrar") yukle();
      else if (ad === "git") geri();
      else if (ad === "tarih-kabul" && p) tarihKabul(p, b, uygula);
      else if (ad === "yedek" && p) { yedekAc(p.davet_id, p.kalem_id, { bitince: degisti }); }
      else if (ad === "gecmis-hepsi") { hepsi = true; ciz(); odakYerine(); }
      else fotoTik(ad, x, b, D?.fotolar || [], async () => { await yukle(); odakYerine(); degisti?.(D); });
    });
    K.addEventListener("input", e => { e.target.removeAttribute("aria-invalid"); const f = e.target.closest("form"); if (f) mesaj($("[data-u-hata]", f), ""); });
    K.addEventListener("change", e => { if (e.target.id === "sp-u-dosya") fotoYukle(e.target); });
    K.addEventListener("submit", e => { e.preventDefault(); if (e.target.dataset.uSv) gonderimSun(e.target, D?.sevkiyatlar || [], uygula); else sun(e.target); });
    const gec = gecikmeli(() => (kap() ? yukle() : birak()), 400);
    birak = dinle((tur, v) => { if (!kap()) { birak(); return; } if (geldiMi(tur, v, pid)) gec(); });
    if (D) ciz();
    K.querySelector("[data-geri]").focus({ preventScroll: true });
    return () => { gec.iptal(); birak(); };
  }

  // ---------------- #uretim görünümü ----------------
  const kume = P => P.durum === "tamamlandi" ? "biten" : KIRMIZI.includes(P.uretim_durum) ? "geciken" : P.uretim_durum === "riskli" ? "riskli" : "yolunda";
  function projeKart(P) {
    const yazar = P.durum === "uretimde", d = [];
    if (yazar && P.musteri_gec) d.push(`<button class="dug kucuk" type="button" data-sp-u="teslim-tarihi" data-sp-u-no="${esc(P.id)}">${ik("takvim")} Müşteriye yeni tarih bildir</button>`);
    if (yazar && P.hepsi_teslim) d.push(`<button class="dug kucuk ana" type="button" data-sp-u="tamamla" data-sp-u-no="${esc(P.id)}">${ik("tik")} Projeyi tamamla</button>`);
    return `<article class="kart sp-u-proje k-${kume(P)}" aria-labelledby="sp-u-b-${esc(P.id)}">
      <header class="sp-u-proje-bas"><div class="sp-u-proje-ad"><span class="sp-p-kod">${esc(P.kod)}</span><h2 id="sp-u-b-${esc(P.id)}"><a href="${esc(projeAdres(P.id))}" data-sp-u-p="${esc(P.id)}">${esc(P.baslik)}</a></h2><span class="sp-u-musteri">${esc(P.sahip_ad)}</span></div>
        <div class="sp-u-proje-oran">${oranHtml(P).mini}</div></header>
      <div class="sp-u-tarih"><span>${P.musteri_teslim ? `Müşteriye söylenen teslim <b>${esc(S.tarih(P.musteri_teslim))}</b>` : "Müşteriye teslim tarihi söylenmemiş"}</span>${P.musteri_gec && P.tahmini_bitis ? `<span class="cip amber">Beklenen bitiş ${esc(S.tarih(P.tahmini_bitis))}</span>` : P.erken_bitis ? `<span class="cip yesil">Erken bitecek: ${esc(S.tarih(P.erken_bitis))}</span>` : ""}${P.durum === "tamamlandi" ? S.durumCip("tamamlandi") : ""}${d.join("")}</div>
      ${seritHtml(P, { yazar, icerde: false }) || '<p class="kucuk sp-u-yok">Bu projede iş verilen firma yok.</p>'}</article>`;
  }
  async function uretim(sec, p = {}) {
    let R = null, secim = SUZGEC.some(([k]) => k === p.d) ? p.d : "", istek = 0, kapali = false;
    sec.innerHTML = `<div class="bas"><div><h1>Üretim</h1><p>Teslim tarihlerini ve üretim ilerlemesini karşılaştırın. Gönderimler, sorunlar ve rota için bir firma seçin.</p></div></div>
      <div class="sp-u-liste-kap"><div class="kart filtre"><div class="ara-kutu">${ik("ara")}<input type="search" class="g" id="is-ara" aria-label="Üretimde ara" placeholder="Proje, kod, firma veya kalem ara…"></div>
        <select id="is-sira" class="g" aria-label="Üretim sıralaması"><option value="">Öncelik sırası</option><option value="teslim">En yakın teslim</option><option value="oran">En az ilerleyen</option><option value="ad">Proje adı</option></select>
        <div data-u-b="suzgec"></div></div><div class="sp-u-projeler" data-u-b="liste" aria-busy="true"><div class="kart">${S.iskelet(5)}</div></div></div>`;
    const suzgec = $('[data-u-b="suzgec"]', sec), kap = $('[data-u-b="liste"]', sec);
    const ara=$("#is-ara",sec), sira=$("#is-sira",sec);
    ara.oninput=sira.onchange=()=>{if(R) ciz();};
    function ciz() {
      const l = R.projeler || [], say = { geciken: 0, riskli: 0, yolunda: 0, biten: 0, hepsi: l.length };
      l.forEach(P => { say[kume(P)]++; });
      // Seçim yapılmadıkça en kötü dolu süzgeç açılır; ilk açılıştan sonra kendi kendine değişmez.
      if (!secim) secim = say.geciken ? "geciken" : say.riskli ? "riskli" : say.yolunda ? "yolunda" : "hepsi";
      if (!l.length) {
        yaz(suzgec, "");
        yaz(kap, `<div class="kart">${S.bos("Üretimde iş yok", "Müşteri teklifi onaylayınca üretim burada başlar. Firmaların ilerlemesini, gecikenleri ve teslim tarihlerini buradan izlersin.", "fabrika")}<div class="sp-p-orta"><a class="dug" href="#projeler">${ik("proje")} Projelere git</a></div></div>`);
        return;
      }
      yaz(suzgec, `<div class="f-cipler" role="group" aria-label="Duruma göre süz">${SUZGEC.map(([k, ad]) => `<button type="button" class="f-cip${k === secim ? " on" : k === "geciken" && say[k] ? " kirmizi" : ""}" aria-pressed="${k === secim}" data-sp-u="suzgec" data-sp-u-no="${k}">${ad}<em>${sayi(say[k])}</em></button>`).join("")}</div>`);
      const q=ara.value.trim().toLocaleLowerCase("tr");
      const g=l.filter(P=>(secim==="hepsi" || kume(P)===secim) && (!q || [P.baslik,P.kod,P.sahip_ad,...(P.paylar||[]).flatMap(x=>[x.firma_ad,x.kalem_ad])].join(" ").toLocaleLowerCase("tr").includes(q)));
      if (sira.value==="teslim") g.sort((a,b)=>(a.musteri_teslim||"9999").localeCompare(b.musteri_teslim||"9999"));
      if (sira.value==="oran") g.sort((a,b)=>a.oran-b.oran);
      if (sira.value==="ad") g.sort((a,b)=>a.baslik.localeCompare(b.baslik,"tr"));
      if (q && !g.length) { yaz(kap, S.bos("Aramayla eşleşen iş yok","Aramayı veya durum filtresini değiştirin.","ara")); return; }
      yaz(kap, g.length ? g.map(projeKart).join("") : `<div class="kart">${S.bos(SUZGEC_BOS[secim], "Öteki işler için başka bir süzgeç seç.", "tik")}<div class="sp-p-orta"><button class="dug" type="button" data-sp-u="suzgec" data-sp-u-no="hepsi">Hepsini göster</button></div></div>`);
    }
    async function yukle() {
      const n = ++istek;
      try {
        const r = await api("/api/panel/uretim");
        if (n !== istek || kapali) return;
        R = r; ciz();
      } catch (e) {
        if (n !== istek || kapali) return;
        if (!R) yaz(kap, `<div class="kart">${S.bos("Üretim bilgisi alınamadı", e.message, "uyari")}<div class="sp-p-orta"><button class="dug" type="button" data-sp-u="tekrar">${ik("yenile")} Tekrar dene</button></div></div>`);
      }
      kap.removeAttribute("aria-busy");
    }
    const projeBul = id => (R?.projeler || []).find(P => String(P.id) === String(id));
    const payAra = no => { for (const P of R?.projeler || []) { const x = (P.paylar || []).find(y => y.anahtar === no); if (x) return [P, x]; } return [null, null]; };
    const ac = no => { const [P, x] = payAra(no); if (x) location.hash = projeAdres(P.id) + "&pay=" + encodeURIComponent(no); };
    sec.addEventListener("click", e => {
      const b = e.target.closest("[data-sp-u]");
      if (!b) { const s = satirBul(e.target); if (s && !String(getSelection() || "")) ac(s.dataset.uSatir); return; }
      const ad = b.dataset.spU, no = b.dataset.spUNo;
      if (ad === "suzgec") { secim = no; hashYaz("uretim", { d: no }); ciz(); if (!sec.contains(document.activeElement)) $(`[data-sp-u="suzgec"][data-sp-u-no="${no}"]`, suzgec)?.focus(); }
      else if (ad === "tekrar") yukle();
      else if (ad === "pay") ac(no);
      else if (ad === "yedek") { const [, x] = payAra(no); if (x) yedekAc(x.davet_id, x.kalem_id, { bitince: yukle }); }
      else if (ad === "tarih-kabul") { const [, x] = payAra(no); if (x) tarihKabul(x, b, yukle); }
      else if (ad === "teslim-tarihi") { const P = projeBul(no); if (P) teslimAc(P, yukle); }
      else if (ad === "tamamla") { const P = projeBul(no); if (P) tamamla(P, b, yukle); }
    });
    const gec = gecikmeli(yukle, 600);
    const birak = dinle((tur, v) => { if (!sec.isConnected) { birak(); return; } if (tur === "yeniden" || tur === "git" || v?.proje_id) gec(); });
    const temizle = () => { kapali = true; gec.iptal(); birak(); };
    await yukle();
    if (!sec.isConnected) temizle();
    return temizle;
  }

  // ---------------- yedek çağrısı kartları ----------------
  const FIRMA_SIRA = { var: 0, secildi: 1, bekliyor: 2, yok: 3, secilmedi: 4 };
  const verilebilir = (Y, f) => yuvarla(Math.max(0, Math.min(Y.kalan, (Number(f.adet) || 0) - (Number(f.verilen) || 0))));
  function yedekFirmalar(Y) {
    const artan = f => f.fark === null || f.fark === undefined ? Infinity : Number(f.fark);
    return [...(Y.firmalar || [])].sort((a, b) => (FIRMA_SIRA[a.durum] ?? 9) - (FIRMA_SIRA[b.durum] ?? 9) || Number(b.yetisir === true) - Number(a.yetisir === true) || (artan(a) === artan(b) ? 0 : artan(a) - artan(b)));
  }
  function yedekFirmaHtml(Y, f, uygun, yazar) {
    const cevapli = f.durum === "var" || f.durum === "secildi", v = verilebilir(Y, f), acik = yazar && Y.durum === "acik";
    const bilgi = cevapli ? `<dl class="sp-u-cevap">
      <div><dt>Yapabileceği</dt><dd>${esc(miktar(f.adet, Y.birim))}${f.verilen > 0 ? `<small>${esc(miktar(f.verilen, Y.birim))} verildi</small>` : ""}</dd></div>
      <div><dt>Birim fiyat</dt><dd>${f.birim_fiyat === null || f.birim_fiyat === undefined ? "–" : esc(S.para(f.birim_fiyat, Y.para_birimi))}${farkHtml(f.fark, Y.para_birimi)}</dd></div>
      <div><dt>Bitirir</dt><dd>${esc(S.tarih(f.teslim))}${f.teslim ? `<span class="sp-u-fark ${f.yetisir ? "ucuz" : "pahali"}">${f.yetisir ? "Yetişiyor" : "İstenen tarihten geç"}</span>` : ""}</dd></div></dl>` : "";
    return `<li class="sp-u-yf d-${esc(f.durum)}"><div class="sp-u-yf-ad"><b>${esc(f.firma_ad)}</b><span class="cipler">${S.yedekCip(f.durum)}${uygun ? `<span class="cip koyu">${ik("tik")} En uygun</span>` : ""}${rozet(f.kapasite)}</span>${f.notu ? `<p>${esc(f.notu)}</p>` : ""}${f.cevap_giren ? `<small>Cevabı ${esc(f.cevap_giren)} girdi</small>` : ""}</div>
      ${bilgi}
      ${acik ? `<div class="sp-u-yf-dug">${cevapli && v > 0 ? `<form data-u-form="sec" data-u-yf="${esc(f.id)}" data-u-y="${esc(Y.id)}" novalidate><label><span class="sr">Verilecek ${esc(Y.birim)}, ${esc(f.firma_ad)}</span><input class="g" id="sp-u-sec-${esc(f.id)}" name="adet" type="number" inputmode="decimal" min="0" max="${v}" step="any" value="${v}"></label><button class="dug kucuk${uygun ? " ana" : ""}" type="submit" data-sp-u-ver="${esc(f.id)}">İşi ver</button><p class="mesaj" role="alert" data-u-hata></p></form>` : ""}${f.durum !== "secildi" && f.durum !== "secilmedi" ? `<button class="dug kucuk hayalet" type="button" data-sp-u="cevap" data-sp-u-no="${esc(f.id)}" data-sp-u-y="${esc(Y.id)}">${f.durum === "bekliyor" ? "Cevabı gir" : "Cevabı düzelt"}</button>` : ""}</div>` : ""}
    </li>`;
  }
  function yedekKart(Y, yazar) {
    const l = yedekFirmalar(Y), varlar = l.filter(f => f.durum === "var" && verilebilir(Y, f) > 0), uygun = varlar.length > 1 ? varlar[0] : null, acik = Y.durum === "acik";
    const ozet = [`İstenen tarih ${S.tarih(Y.teslim)}`, Y.sebep, Y.acan ? `${Y.acan} açtı` : ""].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join("");
    return `<article class="sp-u-yedek${acik ? " acik" : ""}" id="sp-u-y-${esc(Y.id)}" tabindex="-1">
      <div class="sp-u-yedek-bas"><div><h3>${esc(Y.kaynak_firma)} yerine ${esc(miktar(Y.adet, Y.birim))} ${esc(Y.kalem_ad)}</h3><div class="sp-u-yedek-ozet">${ozet}</div></div>${acik ? `<span class="cip ${Y.kalan > 0 ? "amber" : "yesil"}">${Y.kalan > 0 ? `${esc(miktar(Y.kalan, Y.birim))} açıkta` : "Tamamı verildi"}</span>` : `<span class="cip">${Y.durum === "iptal" ? "Çağrı kapatıldı" : "Tamamlandı"}</span>`}</div>
      ${S.cubuk({ miktar: Y.adet, atanan: yuvarla(Y.adet - Y.kalan), birim: Y.birim, anahtar: `yedek-${Y.id}`, paylar: (Y.firmalar || []).filter(f => f.verilen > 0).map(f => ({ ad: f.firma_ad, atanan: f.verilen, davet_id: f.id })) })}
      ${Y.notu ? `<p class="kucuk">Firmalara yazılan not: ${esc(Y.notu)}</p>` : ""}
      ${l.length ? `<ul class="sp-u-yfler">${l.map(f => yedekFirmaHtml(Y, f, uygun && f.id === uygun.id, yazar)).join("")}</ul>` : '<p class="kucuk">Bu çağrıda firma yok.</p>'}
      ${acik && yazar ? `<div class="sp-p-dugler"><button class="dug kucuk" type="button" data-sp-u="yedek-firma" data-sp-u-no="${esc(Y.id)}">${ik("arti")} Firma ekle</button><button class="dug kucuk hayalet sp-p-tehlike" type="button" data-sp-u="yedek-kapat" data-sp-u-no="${esc(Y.id)}">Çağrıyı kapat</button></div>` : ""}</article>`;
  }
  function yedekCevapAc(Y, f, uygula) {
    const yok = f.durum === "yok";
    const kap = window.SP.modal("Firma adına cevap", `${f.firma_ad}, ${Y.kalem_ad}`, `<form class="form-iz" novalidate>
      <p class="kucuk">Firma cevabını telefonla verdiyse buraya gir. İstenen: ${esc(miktar(Y.kalan, Y.birim))}, ${esc(S.tarih(Y.teslim))} tarihine kadar.</p>
      <div class="secim" role="radiogroup" aria-label="Firmanın cevabı">
        <label><input type="radio" name="karar" value="var"${yok ? "" : " checked"}><div><b>Yaparım</b><span>Tamamını ya da bir kısmını yapar</span></div></label>
        <label><input type="radio" name="karar" value="yok"${yok ? " checked" : ""}><div><b>Yapamam</b><span>Bu işi alamıyor</span></div></label></div>
      <div class="sp-u-alanlar" data-u-var${yok ? " hidden" : ""}>
        <label class="alan-g">Adet (${esc(Y.birim)})<input class="g" name="adet" type="number" inputmode="decimal" min="0" max="${esc(Y.kalan)}" step="any" value="${esc(f.adet || Y.kalan)}"></label>
        <label class="alan-g">Birim fiyat (${esc(Y.para_birimi || "TRY")})<input class="g" name="birim_fiyat" type="number" inputmode="decimal" min="0" step="any" value="${esc(f.birim_fiyat ?? "")}"></label>
        <label class="alan-g">Bitiş tarihi<input class="g" name="teslim" type="date" min="${bugun()}" value="${esc(f.teslim || Y.teslim || "")}"></label></div>
      <label class="alan-g">Not (isteğe bağlı)<textarea class="g" name="notu" rows="2" maxlength="1000">${esc(f.notu || "")}</textarea></label>
      <p class="mesaj" role="alert" data-u-hata></p>
      <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit">${ik("tik")} Cevabı kaydet</button></div></form>`);
    const fo = $("form", kap());
    $("input:checked", fo).focus();
    fo.addEventListener("input", e => { e.target.removeAttribute("aria-invalid"); mesaj($("[data-u-hata]", fo), ""); });
    fo.addEventListener("change", e => { if (e.target.name === "karar") $("[data-u-var]", fo).hidden = fo.elements.karar.value === "yok"; });
    fo.addEventListener("submit", e => {
      e.preventDefault();
      const v = { karar: fo.elements.karar.value, notu: fo.elements.notu.value.trim() };
      if (v.karar === "var") {
        const n = adetOku(fo, "adet", { acik: true, encok: Y.kalan, birim: Y.birim }); if (n === null) return;
        const fiyat = adetOku(fo, "birim_fiyat", { acik: true }); if (fiyat === null) return;
        if (!fo.elements.teslim.value) return alanHata(fo, "teslim", "Bitiş tarihini seç.");
        if (fo.elements.teslim.value < bugun()) return alanHata(fo, "teslim", "Tarih bugünden önce olamaz.");
        Object.assign(v, { adet: n, birim_fiyat: fiyat, teslim: fo.elements.teslim.value });
      }
      window.SP.islem($('[type="submit"]', fo), async () => {
        const r = await post(`/api/panel/yedek-davet/${encodeURIComponent(f.id)}/cevap`, v);
        if (kap()) modal.close();
        tost("Firmanın cevabı kaydedildi.");
        uygula(r);
      }, { bekle: "Kaydediliyor", hataEl: $("[data-u-hata]", fo) });
    });
  }
  // Hesabı olmayan firma konsorsiyuma giremez. Yanıt alınamazsa son sözü sunucu söyler.
  async function hesapVarMi(anahtar) {
    if (!yonetici()) return true;
    try { return Boolean((await api("/api/panel/firma-hesap?anahtar=" + encodeURIComponent(anahtar))).hesap); } catch { return true; }
  }
  function yedekFirmaEkle(Y, uygula) {
    const ac = () => window.SP.firmaSec({
      baslik: "Çağrıya firma ekle", alt: "Seçtiğin firmaya çağrı hemen gider. Yalnız portal hesabı olan firmalar eklenebilir.",
      haric: (Y.firmalar || []).map(f => f.firma_anahtar),
      sec: async f => {
        if (!await hesapVarMi(f.anahtar)) { tost(`${f.ad} için portal hesabı yok. Önce hesap aç, sonra çağrıya ekle.`, true); window.SP.firmaHesap({ anahtar: f.anahtar, ad: f.ad }, { geri: ac }); return; }
        const r = await post(`/api/panel/yedek/${encodeURIComponent(Y.id)}/firma`, { firmalar: JSON.stringify([f.anahtar]) });
        tost(`Çağrı ${f.ad} firmasına gönderildi.`);
        uygula(r);
      },
    });
    ac();
  }

  // ---------------- proje içi sekme ----------------
  function sekme(kap, pid, { projeYenile, secilen } = {}) {
    let D = null, istek = 0, kapali = false, hepsi = false;
    kap.innerHTML = `<div class="sp-u-sekme">
      <section class="kart" data-u-b="ozet" aria-label="Üretim özeti" tabindex="-1">${S.iskelet(4)}</section>
      <nav class="is-nav" aria-label="Üretim bölümleri" hidden></nav>
      <section class="kart" hidden><h2 class="sp-p-h2">Firmaların işleri</h2><div data-u-b="serit"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">Gönderimler ve teslim alma</h2><div data-u-b="gon"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">OSTİM onayı ve kalite belgeleri</h2><div data-u-b="kalite"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">Kargo hareketleri</h2><div data-u-b="kargo"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">Yedek firma çağrıları</h2><div data-u-b="yedek"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">Fotoğraflar</h2><div data-u-b="foto"></div></section>
      <section class="kart" hidden><h2 class="sp-p-h2">Geçmiş</h2><div data-u-b="gecmis"></div></section></div>`;
    const K = kap.firstElementChild, B = ad => $(`[data-u-b="${ad}"]`, K);
    const bolum = (ad, html) => { const el = B(ad); el.parentElement.hidden = !html; yaz(el, html); };
    const nav = K.querySelector(".is-nav");
    const bolumler = [["serit","Firma işleri"],["gon","Gönderimler"],["kalite","OSTİM onayı"],["kargo","Kargo hareketleri"],["yedek","Yedek firmalar"],["foto","Fotoğraflar"],["gecmis","Geçmiş"]];
    let secili = "serit";
    function bolumSec(kod) {
      secili = kod;
      bolumler.forEach(([ad]) => B(ad).parentElement.classList.toggle("is-gizli",ad!==kod));
      $$("[data-bolum]",nav).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.bolum===kod)));
    }
    nav.onclick = e => { const b=e.target.closest("[data-bolum]"); if(b) bolumSec(b.dataset.bolum); };
    function ozetHtml() {
      const P = D.proje, m = D.musteri || {}, yazar = D.yazabilir, d = [];
      const eski = m.ilk_teslim && m.teslim && m.ilk_teslim !== m.teslim ? `<s>${esc(S.tarih(m.ilk_teslim))}</s> ` : "";
      const teslim = m.teslim || P.musteri_teslim;
      if (yazar && P.hepsi_teslim) d.push(`<button class="dug ana" type="button" data-sp-u="tamamla">${ik("tik")} Projeyi tamamla</button>`);
      if (yazar) d.push(`<button class="dug${P.musteri_gec && !P.hepsi_teslim ? " ana" : ""}" type="button" data-sp-u="teslim-tarihi">${ik("takvim")} ${P.musteri_gec ? "Müşteriye yeni tarih bildir" : "Teslim tarihini değiştir"}</button>`);
      const kotu = KIRMIZI.includes(P.uretim_durum) || P.uretim_durum === "riskli";
      return `<div class="sp-u-ozet-bas"><h2 class="sp-p-h2">Üretim</h2>${P.uretim_durum ? S.uretimCip(P.uretim_durum) : ""}</div>
        ${kotu && P.neden ? `<p class="sp-u-neden buyuk${KIRMIZI.includes(P.uretim_durum) ? " kirmizi" : ""}">${esc(P.neden)}</p>` : ""}
        ${oranHtml(P).tam}
        ${D.eksik?.length ? `<p class="sp-u-neden sade">Bu oran yalnız firmalara verilen işi gösterir. Siparişten ${esc(S.eksikYazi(D.eksik))} hâlâ kimseye verilmedi.</p>` : ""}
        <dl class="sp-p-dl"><dt>Müşteriye söylenen teslim</dt><dd>${teslim ? `${eski}<b>${esc(S.tarih(teslim))}</b>` : "Henüz söylenmedi"}${m.notu ? `<br><small>${esc(m.notu)}</small>` : ""}</dd>
          ${P.tahmini_bitis ? `<dt>Beklenen bitiş</dt><dd>${esc(S.tarih(P.tahmini_bitis))}${P.musteri_gec ? ' <span class="cip amber">Müşteriye söylenenden geç</span>' : P.erken_bitis ? ' <span class="cip yesil">Söylenenden erken, müşteri de görüyor</span>' : ""}</dd>` : ""}
          ${P.maliyet_fark ? `<dt>Devirlerin maliyete etkisi</dt><dd class="${P.maliyet_fark > 0 ? "sp-u-amber" : "sp-u-yesil"}">${P.maliyet_fark > 0 ? "+" : "−"}${esc(S.para(Math.abs(P.maliyet_fark), P.para_birimi))}</dd>` : ""}</dl>
        ${d.length ? `<div class="sp-p-dugler">${d.join("")}</div>` : ""}`;
    }
    function ciz() {
      if (kapali || !D) return;
      const yazar = D.yazabilir, y = D.yedekler || [], acik = y.filter(x => x.durum === "acik"), eski = y.filter(x => x.durum !== "acik");
      yaz(B("ozet"), ozetHtml());
      bolum("serit", seritHtml(D.proje, { yazar, icerde: true }) || '<p class="kucuk sp-u-yok">Bu projede iş verilen firma yok.</p>');
      const sv = D.sevkiyatlar || [], bitik = s => S.sevkBitti(s);
      const suren = sv.filter(s => !bitik(s)), biten = sv.filter(bitik);
      bolum("gon", sv.length ? `${gonderimHtml(suren, { yazar, on: "svs", adres: D.proje?.teslim_adres }) || '<p class="kucuk sp-u-yok">Yolda ya da karar bekleyen gönderim yok.</p>'}${biten.length ? `<details class="sp-p-ac sp-u-bitik" data-u-ac="sv-biten"><summary>Tamamlanan gönderimler (${sayi(biten.length)})</summary>${gonderimHtml(biten, { yazar, on: "svb" })}</details>` : ""}` : "");
      if (window.SPKAL) { B("kalite").parentElement.hidden = false; SPKAL.panel(B("kalite"), pid); }
      bolum("kargo", (D.kargo || []).map(g => S.kargo(g, { kim: "panel", son: Infinity, baslik: `${g.firma_ad}, ${g.kalem_ad}` })).join(""));
      bolum("yedek", y.length ? `<div class="sp-u-yedekler">${acik.map(x => yedekKart(x, yazar)).join("")}${eski.length ? `<details class="sp-p-ac" data-u-ac="eski-yedek"><summary>Kapanan çağrılar (${sayi(eski.length)})</summary><div class="sp-u-yedekler">${eski.map(x => yedekKart(x, false)).join("")}</div></details>` : ""}</div>` : "");
      bolum("foto", (D.fotolar || []).length ? fotoHtml(D.fotolar, { yazar, firma: true }) : '<p class="kucuk sp-u-yok">Henüz fotoğraf yok. Firmalar portaldan ekler; sen de bir firmanın satırına basıp ekleyebilirsin.</p>');
      bolum("gecmis", kayitHtml(D.kayitlar || [], { firma: true, hepsi }));
      const bekleyen = sv.flatMap(s=>s.sorunlar||[]).filter(t=>t.durum==="acik").length;
      const gorunen = bolumler.filter(([ad])=>!B(ad).parentElement.hidden);
      nav.hidden=false;
      yaz(nav,gorunen.map(([ad,baslik])=>`<button type="button" data-bolum="${ad}">${baslik}${ad==="gon" && bekleyen ? `<span class="cip amber">${bekleyen} açık sorun</span>` : ""}${ad==="yedek" && acik.length ? " · "+acik.length : ""}</button>`).join(""));
      bolumSec(gorunen.some(([ad])=>ad===secili) ? secili : "serit");
    }
    const odakYerine = () => { if (!modal.open && (document.activeElement === document.body || !document.activeElement)) B("ozet").focus({ preventScroll: true }); };
    const uygula = r => { istek++; if (r?.proje) D = r; ciz(); odakYerine(); projeYenile?.(); };
    async function yenile() {
      const n = ++istek;
      try {
        const r = await api(pyol(pid, "/uretim"));
        if (n !== istek || kapali) return;
        D = r; ciz(); if (secilen) { ac(secilen); secilen = null; }
      } catch (e) {
        if (n !== istek || kapali) return;
        if (!D) yaz(B("ozet"), `${S.bos("Üretim bilgisi alınamadı", e.message, "uyari")}<div class="sp-p-orta"><button class="dug" type="button" data-sp-u="tekrar">${ik("yenile")} Tekrar dene</button></div>`);
      }
    }
    const yedekBul = id => (D?.yedekler || []).find(y => String(y.id) === String(id));
    const alan = document.createElement("div");
    kap.append(alan);
    let birakIs;
    const geri = () => {
      bolumSec("serit");
      birakIs?.(); alan.replaceChildren(); K.hidden = false; yenile();
      hashYaz("projeler", {id:pid,s:"uretim"});
      B("serit").scrollIntoView({block:"center"});
    };
    const ac = no => {
      if (!payBul(D,no)) return;
      K.hidden = true;
      hashYaz("projeler", {id:pid,s:"uretim",pay:no});
      birakIs = payAc(pid,no,{veri:D,degisti:uygula,alan,geri});
      alan.scrollIntoView({block:"start"});
    };
    async function yedekKapat(Y, dug) {
      if (!await S.onay({ baslik: "Yedek çağrısı kapatılsın mı?", metin: `${Y.kalan > 0 ? `Açıkta kalan ${miktar(Y.kalan, Y.birim)} ${Y.kaynak_firma} firmasında kalır. ` : ""}Cevap bekleyen firmalara çağrının kapandığı bildirilir.`, evet: "Çağrıyı kapat", tehlike: true })) return;
      await window.SP.islem(dug, async () => { const r = await post(`/api/panel/yedek/${encodeURIComponent(Y.id)}/kapat`); tost("Yedek çağrısı kapatıldı."); uygula(r); });
    }
    async function isiVer(fo) {
      const Y = yedekBul(fo.dataset.uY), f = (Y?.firmalar || []).find(x => String(x.id) === fo.dataset.uYf);
      if (!f) return;
      const n = adetOku(fo, "adet", { acik: true, encok: verilebilir(Y, f), birim: Y.birim });
      if (n === null) return;
      const fark = f.birim_fiyat === null || f.birim_fiyat === undefined || Y.eski_fiyat === null || Y.eski_fiyat === undefined ? null : yuvarla((f.birim_fiyat - Y.eski_fiyat) * n);
      const farkYazi = fark === null ? "" : fark > 0 ? ` Maliyet ${S.para(fark, Y.para_birimi)} artar.` : fark < 0 ? ` Maliyet ${S.para(-fark, Y.para_birimi)} azalır.` : " Maliyet değişmez.";
      if (!await S.onay({ baslik: `İş ${f.firma_ad} firmasına verilsin mi?`, metin: `${miktar(n, Y.birim)} ${Y.kalem_ad}, ${Y.kaynak_firma} firmasından alınır ve ${f.firma_ad} firmasına verilir. ${f.teslim ? `Yeni teslim tarihi ${S.tarih(f.teslim)}.` : ""}${farkYazi} İki firmaya da bildirim gider.`, evet: "İşi ver" })) return;
      await window.SP.islem($('[type="submit"]', fo), async () => {
        const r = await post(`/api/panel/yedek-davet/${encodeURIComponent(f.id)}/sec`, { adet: n });
        fo.reset();
        tost(`${miktar(n, Y.birim)} ${f.firma_ad} firmasına verildi.`);
        uygula(r);
      }, { bekle: "Veriliyor", hataEl: $("[data-u-hata]", fo) });
    }
    K.addEventListener("click", e => {
      const b = e.target.closest("[data-sp-u]");
      if (!b) { const s = satirBul(e.target); if (s && !String(getSelection() || "")) ac(s.dataset.uSatir); return; }
      const ad = b.dataset.spU, no = b.dataset.spUNo, p = payBul(D, no);
      if (ad === "tekrar") yenile();
      else if (ad === "sv") gonderimTik(no, b, D?.sevkiyatlar || [], uygula);
      else if (ad === "pay") ac(no);
      else if (ad === "yedek" && p) yedekAc(p.davet_id, p.kalem_id, { bitince: uygula });
      else if (ad === "yedek-git") { bolumSec("yedek"); const el = document.getElementById(`sp-u-y-${no}`); el?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); el?.focus({ preventScroll: true }); }
      else if (ad === "tarih-kabul" && p) tarihKabul(p, b, uygula);
      else if (ad === "teslim-tarihi") teslimAc({ ...D.proje, musteri_teslim: D.musteri?.teslim || D.proje.musteri_teslim }, uygula);
      else if (ad === "tamamla") tamamla(D.proje, b, () => { yenile(); projeYenile?.(); });
      else if (ad === "cevap") { const Y = yedekBul(b.dataset.spUY), f = (Y?.firmalar || []).find(x => String(x.id) === no); if (f) yedekCevapAc(Y, f, uygula); }
      else if (ad === "yedek-firma") { const Y = yedekBul(no); if (Y) yedekFirmaEkle(Y, uygula); }
      else if (ad === "yedek-kapat") { const Y = yedekBul(no); if (Y) yedekKapat(Y, b); }
      else if (ad === "gecmis-hepsi") { hepsi = true; ciz(); odakYerine(); }
      else fotoTik(ad, no, b, D?.fotolar || [], yenile);
    });
    K.addEventListener("input", e => { e.target.removeAttribute("aria-invalid"); const f = e.target.closest("form"); if (f) mesaj($("[data-u-hata]", f), ""); });
    K.addEventListener("submit", e => { e.preventDefault(); if (e.target.dataset.uSv) gonderimSun(e.target, D?.sevkiyatlar || [], uygula); else if (e.target.dataset.uForm === "sec") isiVer(e.target); });
    const gec = gecikmeli(yenile, 400);
    const birak = dinle((tur, v) => { if (!kapali && geldiMi(tur, v, pid)) gec(); });
    yenile();
    return { yenile: gec, kapat() { kapali = true; birakIs?.(); gec.iptal(); birak(); } };
  }

  // ---------------- yedek penceresi ----------------
  // Hesap açma penceresine gidip gelince seçilenler ve yazılanlar kaybolmasın.
  const TASLAK = new Map();
  function adayHtml(a, A, secili) {
    const var_ = a.hesap_var !== false;
    const bilgi = [
      a.bos_adet !== null && a.bos_adet !== undefined ? `Boşta ${miktar(a.bos_adet, A.birim)}` : "",
      a.birim_fiyat !== null && a.birim_fiyat !== undefined ? `Birim fiyatı ${S.para(a.birim_fiyat, A.para_birimi)}` : "",
      a.teslim ? `Verdiği tarih ${S.tarih(a.teslim)}` : "",
    ].filter(Boolean);
    const birimFark = a.birim_fiyat === null || a.birim_fiyat === undefined || A.eski_fiyat === null || A.eski_fiyat === undefined ? "" : farkHtml(yuvarla(a.birim_fiyat - A.eski_fiyat), A.para_birimi);
    return `<li><label class="sp-p-oneri${var_ ? "" : " davetli"}"><input type="checkbox" name="firma" value="${esc(a.firma_anahtar)}"${var_ ? secili.has(a.firma_anahtar) ? " checked" : "" : " disabled"}>
      <span class="sp-p-oneri-govde"><span class="sp-p-oneri-ad"><b>${esc(a.firma_ad)}</b>${rozet(a.kapasite)}${var_ ? "" : '<span class="cip amber">Portal hesabı yok</span>'}</span>
        ${bilgi.length ? `<span class="sp-u-aday-bilgi">${bilgi.map(x => `<span>${esc(x)}</span>`).join("")}${birimFark}</span>` : ""}
        ${(a.nedenler || []).length ? `<span class="sp-u-nedenler">${a.nedenler.slice(0, 3).map(n => `<span>${esc(n)}</span>`).join("")}</span>` : ""}
        ${a.risk ? `<span class="sp-p-risk">${ik("uyari")}<span>Risk kaydı: ${esc(a.risk_not || "kamu ilanlarında adı geçiyor")}</span></span>` : ""}</span></label>
      ${var_ ? "" : yonetici() ? `<button class="dug kucuk" type="button" data-sp-u="hesap" data-sp-u-no="${esc(a.firma_anahtar)}" data-u-ad="${esc(a.firma_ad)}">${ik("anahtar")} Hesap aç</button>` : '<small class="kucuk">Hesabı yönetici açar</small>'}</li>`;
  }
  async function yedekAc(did, kid, ops = {}) {
    const no = `${did}:${kid}`, T = TASLAK.get(no) || { secili: new Set(), ek: [] };
    TASLAK.set(no, T);
    const kap = window.SP.modal("Yedek firma bul", "", `<p class="sp-u-araniyor" role="status"><span class="donen" aria-hidden="true"></span> Uygun firmalar aranıyor</p>${S.iskelet(5)}`);
    const K = kap();
    let A;
    try { A = await api(uyol(did, kid, "/yedek-adaylar")); }
    catch (e) {
      if (!kap()) return;
      K.innerHTML = `${S.bos("Uygun firmalar getirilemedi", e.message, "uyari")}<div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Kapat</button><button class="dug" type="button" data-u-tekrar>${ik("yenile")} Tekrar dene</button></div>`;
      $("[data-u-tekrar]", K).onclick = () => yedekAc(did, kid, ops);
      return;
    }
    if (!kap()) return;
    $("#m-alt").textContent = `${A.kaynak_firma}, ${A.kalem_ad}`;
    if (!(A.acik > 0)) {
      K.innerHTML = `${S.bos("Devredilecek iş kalmadı", "Bu payın tamamı bitmiş ya da zaten yedek firmaya verilmiş.", "tik")}<div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Kapat</button></div>`;
      return;
    }
    const projede = A.projede || [], bilinen = new Set(projede.map(a => a.firma_anahtar)), oneriler = (A.oneriler || []).filter(a => !bilinen.has(a.firma_anahtar));
    oneriler.forEach(a => bilinen.add(a.firma_anahtar));
    T.ek = T.ek.filter(a => !bilinen.has(a.firma_anahtar));
    const hepsi = () => [...projede, ...oneriler, ...T.ek];
    const ilkTarih = T.teslim ?? (A.teslim && A.teslim >= bugun() ? A.teslim : "");
    K.innerHTML = `<form class="form-iz sp-u-yedek-form" novalidate>
      <p class="kucuk">${esc(A.kaynak_firma)} payı ${esc(miktar(A.atanan, A.birim))}, biten ${esc(miktar(A.biten, A.birim))}. En çok ${esc(miktar(A.acik, A.birim))} başka firmaya verilebilir.</p>
      <div class="sp-u-alanlar"><label class="alan-g">Kaç ${esc(A.birim || "adet")} gerekiyor?<input class="g" name="adet" type="number" inputmode="decimal" min="0" max="${esc(A.acik)}" step="any" value="${esc(T.adet ?? (Math.min(A.onerilen || A.acik, A.acik)))}"></label>
        <label class="alan-g">En geç ne zaman bitmeli?<input class="g" name="teslim" type="date" min="${bugun()}" value="${esc(ilkTarih)}"></label>
        <label class="alan-g">Sebep (yalnız OSTİM görür)<input class="g" name="sebep" type="text" maxlength="300" list="sp-u-y-sebepler" value="${esc(T.sebep ?? A.sebep ?? "")}"></label></div>
      <datalist id="sp-u-y-sebepler">${SEBEPLER.map(s => `<option value="${esc(s)}"></option>`).join("")}</datalist>
      <label class="alan-g">Firmalara not (isteğe bağlı)<textarea class="g" name="notu" rows="2" maxlength="1000" placeholder="Örn. Malzeme hazır, aynı gün teslim edilir.">${esc(T.notu || "")}</textarea></label>
      <div data-u-adaylar></div>
      <div><button class="dug" type="button" data-sp-u="baska">${ik("arti")} Başka firma ekle</button></div>
      <div class="sp-u-gonder"><p class="kucuk">Çağrıda ${esc(A.kaynak_firma)} adı ve sebep görünmez.</p><p class="mesaj" role="alert" data-u-hata></p>
        <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit"></button></div></div></form>`;
    const f = $("form", K), liste = $("[data-u-adaylar]", f), gonder = $('[type="submit"]', f), hataEl = $("[data-u-hata]", f);
    const gruplar = () => [["Bu projedeki firmalar", projede], ["Uygun öteki firmalar", oneriler], ["Senin eklediklerin", T.ek]].filter(([, l]) => l.length);
    const dugmeYaz = () => { const n = T.secili.size; gonder.innerHTML = `${ik("gonder")} ${n ? `${sayi(n)} firmaya acil çağrı gönder` : "Acil çağrı gönder"}`; };
    function listeCiz() {
      const uygun = new Set(hepsi().filter(a => a.hesap_var !== false).map(a => a.firma_anahtar));
      [...T.secili].forEach(x => { if (!uygun.has(x)) T.secili.delete(x); });
      const g = gruplar();
      yaz(liste, g.length ? g.map(([ad, l]) => `<fieldset class="sp-u-grup"><legend>${ad}</legend><ul class="sp-u-adaylar">${l.map(a => adayHtml(a, A, T.secili)).join("")}</ul></fieldset>`).join("") : '<p class="sp-u-yok">Kendiliğinden uygun firma bulunamadı. Tanıdığın bir firmayı “Başka firma ekle” ile ekle.</p>');
      dugmeYaz();
    }
    listeCiz();
    f.elements.adet.focus();
    f.addEventListener("input", e => {
      const i = e.target;
      i.removeAttribute("aria-invalid"); mesaj(hataEl, "");
      if (["adet", "teslim", "sebep", "notu"].includes(i.name)) T[i.name] = i.value;
    });
    f.addEventListener("change", e => {
      if (e.target.name !== "firma") return;
      if (e.target.checked) T.secili.add(e.target.value); else T.secili.delete(e.target.value);
      dugmeYaz();
    });
    f.addEventListener("click", e => {
      const b = e.target.closest("[data-sp-u]");
      if (b?.dataset.spU === "hesap") window.SP.firmaHesap({ anahtar: b.dataset.spUNo, ad: b.dataset.uAd }, { geri: () => yedekAc(did, kid, ops) });
      else if (b?.dataset.spU === "baska") window.SP.firmaSec({
        baslik: "Başka firma ekle", alt: "Seçtiğin firma çağrı listesine eklenir.", haric: [...hepsi().map(a => a.firma_anahtar), ...(A.kaynak_anahtar ? [A.kaynak_anahtar] : [])],
        sec: async x => {
          const hesap_var = await hesapVarMi(x.anahtar);
          T.ek.push({ firma_anahtar: x.anahtar, firma_ad: x.ad, bos_adet: null, birim_fiyat: null, teslim: null, nedenler: [], risk: x.risk ? 1 : 0, risk_not: "", hesap_var, kapasite: null });
          if (hesap_var) T.secili.add(x.anahtar);
          listeCiz();
          if (!hesap_var) tost(`${x.ad} için portal hesabı yok. Çağrı göndermek için önce hesap aç.`, true);
        },
      });
    });
    f.addEventListener("submit", e => {
      e.preventDefault();
      mesaj(hataEl, "");
      const adet = adetOku(f, "adet", { acik: true, encok: A.acik, birim: A.birim }); if (adet === null) return;
      const teslim = f.elements.teslim.value;
      if (!teslim) return alanHata(f, "teslim", "İşin en geç ne zaman bitmesi gerektiğini seç.");
      if (teslim < bugun()) return alanHata(f, "teslim", "Tarih bugünden önce olamaz.");
      if (!T.secili.size) { mesaj(hataEl, "Çağrı gönderilecek en az bir firma seç."); $('input[name="firma"]:not(:disabled)', f)?.focus(); return; }
      const n = T.secili.size;
      window.SP.islem(gonder, async () => {
        const r = await post("/api/panel/yedek", { davet_id: did, kalem_id: kid, adet, teslim, sebep: f.elements.sebep.value.trim(), notu: f.elements.notu.value.trim(), firmalar: JSON.stringify([...T.secili]) });
        TASLAK.delete(no);
        if (kap()) modal.close();
        tost(`Acil çağrı ${sayi(n)} firmaya gönderildi. Cevaplar projenin Üretim sekmesinde görünür.`);
        ops.bitince?.(r);
      }, { bekle: "Gönderiliyor", hataEl });
    });
  }

  window.SPU = { uretim, sekme, yedekAc };
})();
