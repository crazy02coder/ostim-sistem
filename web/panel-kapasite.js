/* OSTİM paneli: firma kapasitesi (window.SPK). Aylık doluluk görünümü, kapasite rozeti ve firma kapasite penceresi.
   panel-siparis.js'ten sonra yüklenir; panel.js küresellerine (api, post, modal, hashYaz, BEN) ve window.SP'ye yalnız çağrı anında erişir. */
(() => {
  "use strict";
  if (!window.SPO) return;
  const S = window.SPO;
  const { ik, esc } = S;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  const SUZGEC = [["hepsi", "Hepsi"], ["dolu", "Dolu"], ["doluyor", "Doluyor"], ["bos", "Yer var"]];
  let tazele = null, satirNo = 0;   // tazele: açık görünümü yeniden okur; pencerede kaydedince beklemeden çağrılır

  // ---------------- yardımcılar ----------------
  const gecikmeli = (fn, ms) => {
    let z = 0;
    const g = () => { clearTimeout(z); z = setTimeout(fn, ms); };
    g.iptal = () => clearTimeout(z);
    return g;
  };
  const kucult = s => String(s ?? "").trim().toLocaleLowerCase("tr");
  const ayni = (a, b) => kucult(a) === kucult(b);
  const tarihMi = s => /^\d{4}-\d{2}-\d{2}$/.test(String(s || ""));
  // "8.000" sekiz bindir, "1,5" ve "1.5" bir buçuk.
  const sayiOku = v => {
    const s = String(v ?? "").replace(/\s/g, "");
    const t = /^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s) ? s.replace(/\./g, "").replace(",", ".") : s.replace(",", ".");
    return /^\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
  };
  const sayiYaz = n => { const s = S.sayi(n); return sayiOku(s) === Number(n) ? s : String(n).replace(".", ","); };
  const erkenYaz = iso => !tarihMi(iso) ? "Bir yıl içinde yok" : iso <= SP.bugun() ? "Bugün" : S.tarih(iso);
  const doluMu = f => tarihMi(f.dolu_bitis) && f.dolu_bitis >= SP.bugun();
  const firmaDurum = f => doluMu(f) ? "dolu" : f.ozet?.durum || ((f.hatlar || []).length ? "bos" : "");

  // ---------------- rozet ----------------
  function rozetHtml(r) {
    if (!r || !r.metin) return "";
    const t = S.KAPASITE[r.durum] || S.KAPASITE.bos;
    return `<span class="cip sp-k-rozet ${t.ton}" title="${esc(`${t.ad}. ${r.hat ? `${r.hat}: ` : ""}${r.metin}`)}">${ik("gosterge")}<span>${esc(r.metin)}</span></span>`;
  }

  // ---------------- #kapasite görünümü ----------------
  function hatHtml(h, aylar) {
    return `<div class="sp-k-hat">
      <div class="sp-k-hat-ad"><b>${esc(h.alan)}</b><small>Ayda ${esc(S.sayi(h.aylik))} ${esc(h.birim)}</small></div>
      <div class="sp-k-aylar">${(h.aylar || []).map((a, i) => `<span class="sp-k-ay"><small aria-hidden="true">${esc(aylar[i]?.kisa || a.ad)}</small>${S.ayHucre(a)}</span>`).join("")}</div>
      <div class="sp-k-erken"><small>En erken</small><b>${esc(erkenYaz(h.erken))}</b></div>
    </div>`;
  }
  function firmaHtml(f, aylar) {
    const l = f.hatlar || [], d = firmaDurum(f);
    return `<li class="sp-k-firma${d === "dolu" ? " dolu" : ""}">
      <div class="sp-k-firma-ad">
        <button type="button" data-sp-k-firma="${esc(f.firma_anahtar)}" aria-label="${esc(`${f.firma_ad}, kapasiteyi aç`)}">${esc(f.firma_ad)}</button>
        ${d ? `<span>${S.kapasiteCip(d)}</span>` : ""}
        ${doluMu(f) ? `<small class="sp-k-dolu-not">${esc(S.tarih(f.dolu_bitis))} tarihine kadar dolu${f.dolu_not ? `: ${esc(f.dolu_not)}` : ""}</small>` : ""}
      </div>
      <div class="sp-k-hatlar">${l.length ? l.map(h => hatHtml(h, aylar)).join("") : '<p class="kucuk">Aylık miktar girilmedi.</p>'}</div>
    </li>`;
  }

  async function kapasite(sec, p = {}) {
    let suz = SUZGEC.some(([k]) => k === p.d) ? p.d : "hepsi", R = null, imza = "", istek = 0, kapali = false, hepsiAcik = false;
    sec.innerHTML = `<div class="sp-k">
      <div class="bas"><div><h1>Kapasite</h1><p>Firmaların önümüzdeki altı ayda ne kadar dolu olduğu. Firmaya basınca kapasitesini ve işlerini görürsün.</p></div>
        <div class="bas-dug"><button class="dug ana" type="button" data-sp-k-gir>${ik("arti")} Firma kapasitesi gir</button></div></div>
      <div data-b="govde" aria-busy="true"><div class="kart">${S.iskelet(5)}</div></div></div>`;
    const govde = $('[data-b="govde"]', sec);
    const adresYaz = () => hashYaz("kapasite", suz === "hepsi" ? {} : { d: suz });

    function tabloHtml() {
      const l = R.firmalar || [], aylar = R.aylar || [], secili = suz === "hepsi" ? l : l.filter(f => firmaDurum(f) === suz);
      const say = k => (k === "hepsi" ? l.length : l.filter(f => firmaDurum(f) === k).length);
      if (!l.length) return `<section class="kart sp-k-bos">${S.bos("Henüz kapasite girilmedi", "Firmalar kapasitesini portaldaki Kapasitem ekranından yazar. Telefonda öğrendiysen sen de girebilirsin.", "gosterge")}</section>`;
      return `<section class="kart sp-k-kart" aria-label="Firmaların aylık doluluğu">
        <div class="f-cipler sp-k-suzgec" role="group" aria-label="Doluluğa göre süz">${SUZGEC.map(([k, ad]) => `<button type="button" class="f-cip${k === suz ? " on" : ""}" aria-pressed="${k === suz}" data-sp-k-suz="${k}">${ad}<em>${S.sayi(say(k))}</em></button>`).join("")}</div>
        ${secili.length ? `<div class="sp-k-bas" aria-hidden="true"><span>Firma</span><span class="sp-k-bas-hat"><span>Üretim alanı</span><span class="sp-k-aylar">${aylar.map(a => `<span>${esc(a.kisa || a.ad)}</span>`).join("")}</span><span>En erken</span></span></div>
        <ul class="sp-k-firmalar">${secili.map(f => firmaHtml(f, aylar)).join("")}</ul>`
          : `<div class="sp-k-bos">${S.bos("Bu durumda firma yok", "Öteki firmaları görmek için süzgeci değiştir.", "gosterge")}<button class="dug" type="button" data-sp-k-suz="hepsi">Hepsini göster</button></div>`}
      </section>`;
    }
    function girmeyenHtml() {
      const l = R.girmeyenler || [];
      if (!l.length) return "";
      const g = hepsiAcik ? l : l.slice(0, 8);
      return `<section class="kart sp-k-girmeyen" aria-labelledby="sp-k-gir-b">
        <div class="kart-bas"><h2 id="sp-k-gir-b">Kapasite girmeyen firmalar</h2><span class="kucuk">${S.sayi(l.length)} firma</span></div>
        <p class="kart-alt">Bu firmaların dolu olup olmadığını bilmiyoruz; iş verirken uyarı çıkmaz.</p>
        <ul>${g.map(f => `<li><span class="sp-k-g-ad"><b>${esc(f.firma_ad)}</b>${f.hesap_var ? "" : "<small>Portal hesabı yok</small>"}</span><button class="dug" type="button" data-sp-k-firma="${esc(f.firma_anahtar)}" aria-label="${esc(`${f.firma_ad}: kapasitesini gir`)}">Kapasitesini gir</button></li>`).join("")}</ul>
        ${l.length > g.length ? `<button class="dug" type="button" data-sp-k-hepsi>Hepsini göster (${S.sayi(l.length)})</button>` : ""}
      </section>`;
    }
    function ciz() {
      SP.odakKoru(govde, () => { govde.innerHTML = `<div class="sp-k-yigin" style="--sp-k-n:${(R.aylar || []).length || 6}">${tabloHtml()}${girmeyenHtml()}</div>`; });
    }
    async function yukle(canli = false) {
      const n = ++istek;
      let r;
      try { r = await api("/api/panel/kapasite"); }
      catch (e) {
        if (n !== istek || kapali || (canli && R)) return;
        govde.removeAttribute("aria-busy");
        govde.innerHTML = `<div class="kart sp-k-bos">${S.bos("Kapasiteler alınamadı", e.message, "uyari")}<button class="dug" type="button" data-sp-k-tekrar>${ik("yenile")} Tekrar dene</button></div>`;
        return;
      }
      if (n !== istek || kapali) return;
      govde.removeAttribute("aria-busy");
      const yeni = JSON.stringify(r);
      if (yeni === imza && $(".sp-k-yigin", govde)) return;
      imza = yeni; R = r;
      ciz();
    }
    const gec = gecikmeli(() => yukle(true), 700);
    sec.addEventListener("click", e => {
      const t = e.target;
      const s = t.closest("[data-sp-k-suz]");
      if (s) {
        suz = s.dataset.spKSuz; adresYaz(); ciz();
        $(`.f-cip[data-sp-k-suz="${suz}"]`, govde)?.focus({ preventScroll: true });
        return;
      }
      const f = t.closest("[data-sp-k-firma]");
      if (f) {
        const a = f.dataset.spKFirma, o = [...(R.firmalar || []), ...(R.girmeyenler || [])].find(x => x.firma_anahtar === a);
        firmaAc(a, o?.firma_ad || "");
        return;
      }
      if (t.closest("[data-sp-k-gir]")) { SP.firmaSec({ baslik: "Kapasitesi girilecek firma", alt: "Firma telefonda söylediyse onun adına girebilirsin.", sec: x => { firmaAc(x.anahtar, x.ad); } }); return; }
      if (t.closest("[data-sp-k-hepsi]")) { hepsiAcik = true; ciz(); return; }
      if (t.closest("[data-sp-k-tekrar]")) { govde.innerHTML = `<div class="kart">${S.iskelet(5)}</div>`; yukle(); }
    });
    const tz = () => yukle(true);
    tazele = tz;
    const birak = SP.dinle?.((tur, v) => { if (tur === "git" || tur === "yeniden" || (tur === "yenile" && v?.neden !== "mesaj")) gec(); });
    const temizle = () => { kapali = true; gec.iptal(); birak?.(); if (tazele === tz) tazele = null; };
    adresYaz();
    await yukle();
    if (!sec.isConnected) temizle();
    return temizle;
  }

  // ---------------- firma penceresi ----------------
  async function firmaAc(anahtar, ad = "") {
    if (!anahtar) return;
    const kap = SP.modal("Firma kapasitesi", ad, S.iskelet(4));
    const adres = "/api/panel/kapasite/firma";
    let D = null, imza = "", formImza = "", kirli = false, degisim = 0, istek = 0;
    const hatlar = () => D.hatlar || [];
    const bagsiz = i => (i.hat_id === null || i.hat_id === undefined) && !i.elle;
    const formOzu = d => JSON.stringify([(d.hatlar || []).map(h => [h.id, h.alan, h.birim, h.aylik]), d.dolu_bitis || "", d.dolu_not || ""]);
    const oku = () => api(`${adres}?anahtar=${encodeURIComponent(anahtar)}`);
    const b = n => { const k = kap(); return k && $(`[data-b="${n}"]`, k); };
    const satirlar = () => $$(".sp-k-satir", kap() || document.createElement("div"));
    const deger = (s, n) => ($(`[data-alan="${n}"]`, s)?.value || "").trim().replace(/\s+/g, " ");
    const bosMu = s => !deger(s, "alan") && !deger(s, "aylik");

    // ---- düzenleyici ----
    function satirHtml(h = {}) {
      const k = ++satirNo, birimler = [...new Set([...(D.birimler || []), h.birim].filter(Boolean))];
      const hata = n => `<small class="sp-k-hata" id="sp-k-h${k}-${n}" role="alert"></small>`;
      return `<div class="sp-k-satir" role="group" aria-label="Üretim alanı" data-id="${esc(h.id || "")}">
        <label class="alan-g"><span>Üretim alanı</span><input class="g" data-alan="alan" list="sp-k-alanlar" maxlength="60" autocomplete="off" aria-describedby="sp-k-h${k}-alan" value="${esc(h.alan || "")}">${hata("alan")}</label>
        <label class="alan-g"><span>Aylık miktar</span><input class="g" data-alan="aylik" inputmode="decimal" maxlength="16" autocomplete="off" aria-describedby="sp-k-h${k}-aylik" value="${esc(h.aylik ? sayiYaz(h.aylik) : "")}">${hata("aylik")}</label>
        <label class="alan-g"><span>Birim</span><select class="g" data-alan="birim">${birimler.map(x => `<option value="${esc(x)}"${x === h.birim ? " selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
        <button type="button" class="sp-ikon-dug sp-k-sil" data-sil aria-label="Satırı sil" title="Satırı sil">${ik("cop")}</button>
      </div>`;
    }
    function formDoldur() {
      const l = hatlar(), f = $("form", kap()), acik = tarihMi(D.dolu_bitis);
      b("satirlar").innerHTML = (l.length ? l : [{}]).map(h => satirHtml(h)).join("");
      f.elements.dolu.checked = acik;
      f.elements.dolu_bitis.value = acik ? D.dolu_bitis : "";
      f.elements.dolu_not.value = D.dolu_not || "";
      b("dolu-alan").hidden = !acik;
      b("fark").hidden = true;
      kirli = false;
      formImza = formOzu(D);
    }
    function satirEkle(birim = "") {
      let s = satirlar().find(bosMu);
      if (s && birim) $('[data-alan="birim"]', s).value = birim;
      if (!s) { b("satirlar").insertAdjacentHTML("beforeend", satirHtml({ birim })); s = satirlar().at(-1); }
      kirli = true; degisim++;
      s.scrollIntoView({ block: "nearest" });
      $("input", s).focus({ preventScroll: true });
    }
    function satirHata(s, n, metin) {
      const g = $(`[data-alan="${n}"]`, s);
      g.setAttribute("aria-invalid", "true");
      $(".sp-k-hata", g.parentElement).textContent = metin;
    }
    function hataTemizle(f) {
      $$("[aria-invalid]", f).forEach(x => x.removeAttribute("aria-invalid"));
      $$(".sp-k-hata", f).forEach(x => { x.textContent = ""; });
    }
    async function kaydet(f) {
      hataTemizle(f);
      const hataEl = $("[data-hata]", f), dolular = satirlar().filter(s => !bosMu(s)), gorulen = new Set();
      hataEl.className = "mesaj"; hataEl.textContent = "";
      const liste = dolular.map(s => {
        const alan = deger(s, "alan"), birim = deger(s, "birim"), aylik = sayiOku(deger(s, "aylik")), k = `${kucult(alan)}|${kucult(birim)}`;
        if (alan.length < 2) satirHata(s, "alan", "Firmanın ne ürettiğini yaz.");
        else if (gorulen.has(k)) satirHata(s, "alan", "Bu alan aynı birimle zaten var.");
        if (!(aylik > 0 && aylik <= 1e9)) satirHata(s, "aylik", deger(s, "aylik") ? "Geçerli bir miktar yaz. Örnek: 8.000" : "Aylık miktarı yaz.");
        gorulen.add(k);
        return { ...(s.dataset.id ? { id: Number(s.dataset.id) } : {}), alan, birim, aylik };
      });
      const acik = f.elements.dolu.checked, bitis = acik ? f.elements.dolu_bitis.value : "", notu = acik ? f.elements.dolu_not.value.trim() : "";
      if (acik && (!tarihMi(bitis) || bitis < SP.bugun())) {
        f.elements.dolu_bitis.setAttribute("aria-invalid", "true");
        b("dolu-hata").textContent = bitis ? "Bugün ya da sonrası bir tarih seç." : "Hangi tarihe kadar dolu olduğunu seç.";
      }
      const ilk = $("[aria-invalid]", f);
      if (ilk) { ilk.focus(); return; }
      if (!liste.length && !acik && !hatlar().length && !D.dolu_bitis) {
        hataEl.className = "mesaj hata"; hataEl.textContent = "En az bir üretim alanı yaz ya da dolu olduğu tarihi seç.";
        $("input", satirlar()[0])?.focus();
        return;
      }
      if (!liste.length && hatlar().length && !await S.onay({ baslik: "Bütün satırlar silinsin mi?", metin: "Satır kalmazsa bu firmanın doluluğu hesaplanmaz.", evet: "Satırları sil", tehlike: true })) return;
      const surum = degisim;
      await SP.islem($("[type=submit]", f), async () => {
        const n = ++istek, r = await post(adres, { anahtar, hatlar: JSON.stringify(liste), dolu_bitis: bitis, dolu_not: notu });
        S.tost({ baslik: "Kapasite kaydedildi", metin: ad || r.firma_ad || "", tur: "basari" });
        tazele?.();
        if (!kap() || n !== istek) return;
        // form yeniden çizilmez: kayıt sürerken yazılan silinmez; yalnız yeni satırların kimliği işlenir
        liste.forEach((g, i) => { const h = (r.hatlar || []).find(x => ayni(x.alan, g.alan) && ayni(x.birim, g.birim)); if (h) dolular[i].dataset.id = h.id; });
        formImza = formOzu(r);
        kirli = degisim !== surum;
        uygula(r);
      }, { bekle: "Kaydediliyor…", hataEl });
    }

    // ---- firmanın doluluğu ve işleri ----
    function dolulukHtml() {
      if (!hatlar().length) return "";
      const d = firmaDurum(D);
      return `<section class="sp-k-bolum" aria-labelledby="sp-k-dol-b"><div class="sp-k-bolum-bas"><h3 id="sp-k-dol-b">Altı aylık doluluk</h3>${d ? S.kapasiteCip(d) : ""}</div>
        <div class="sp-k-hatlar sp-k-dar">${hatlar().map(h => hatHtml(h, D.aylar || [])).join("")}</div></section>`;
    }
    const sureYaz = i => i.basla && i.teslim ? `${S.tarih(i.basla)} – ${S.tarih(i.teslim)}` : i.teslim ? `teslim ${S.tarih(i.teslim)}` : "teslim tarihi yok";
    const isYazi = (i, ek = "") => `<div class="sp-k-is-yazi"><b>${esc(i.kalem_ad)}</b><span>${esc(`${S.sayi(i.atanan)} ${i.birim}, ${sureYaz(i)}`)}</span><small><span class="sp-p-kod">${esc(i.kod)}</span> ${esc(i.baslik)}</small>${ek ? `<small>${esc(ek)}</small>` : ""}</div>`;
    function isHtml(i) {
      const a = `${i.davet_id}:${i.kalem_id}`, id = `sp-k-is-${i.davet_id}-${i.kalem_id}`, bagli = hatlar().find(h => h.id === i.hat_id), sor = bagsiz(i);
      // birimi tutan satır yoksa hepsi seçilebilir; birim farklı yazılmış olabilir
      const uyan = hatlar().filter(h => h === bagli || ayni(h.birim, i.birim)), l = uyan.length ? uyan : hatlar(), secili = bagli ? String(bagli.id) : sor ? "" : "0";
      const opt = (v, t, ek = "") => `<option value="${esc(v)}"${String(v) === secili ? " selected" : ""}${ek}>${esc(t)}</option>`;
      return `<li class="sp-k-is${sor ? " sor" : ""}" data-is="${esc(a)}">${isYazi(i)}
        <div class="alan-g sp-k-is-sec"><label for="${id}"><span class="sr">${esc(i.kalem_ad)}: </span>${sor ? "Satır seç" : "Yazıldığı satır"}</label>
          <select class="g" id="${id}" data-bag data-secili="${esc(secili)}" aria-describedby="${id}-h"${hatlar().length ? "" : " disabled"}>${sor ? opt("", hatlar().length ? "Seç" : "Önce satır ekle", " disabled") : ""}${l.map(h => opt(h.id, ayni(h.birim, i.birim) ? h.alan : `${h.alan} (${h.birim})`)).join("")}${opt("0", "Hiçbirine yazma")}</select>
          <small class="sp-k-hata" id="${id}-h" role="alert"></small>
          ${sor && hatlar().length && !uyan.length ? `<button type="button" class="dug" data-birim="${esc(i.birim)}">${ik("arti")} ${esc(i.birim)} birimli satır ekle</button>` : ""}</div></li>`;
    }
    function islerHtml() {
      const l = D.isler || [], bek = D.bekleyen || [], soru = l.filter(bagsiz), diger = l.filter(i => !bagsiz(i));
      return `<section class="sp-k-bolum" aria-labelledby="sp-k-is-b"><div class="sp-k-bolum-bas"><h3 id="sp-k-is-b">Bu firmanın işleri</h3></div>
        ${soru.length ? `<div class="uyari amber">${ik("uyari")}<div>${hatlar().length ? `${S.sayi(soru.length)} iş hiçbir satıra yazılmadı, doluluğa sayılmıyor. Satırını seç.` : `${S.sayi(soru.length)} iş doluluğa sayılmıyor. Önce yukarıda kapasite satırı ekle ve kaydet.`}</div></div>` : ""}
        ${l.length ? `<ul class="sp-k-isler">${[...soru, ...diger].map(isHtml).join("")}</ul>` : '<p class="kucuk">Üretimde işi yok. Onaylanan işler burada görünür.</p>'}</section>
        ${bek.length ? `<section class="sp-k-bolum" aria-labelledby="sp-k-bek-b"><div class="sp-k-bolum-bas"><h3 id="sp-k-bek-b">Teklif aşamasında, doluluğa sayılmıyor</h3></div>
        <ul class="sp-k-isler">${bek.map(i => { const h = hatlar().find(x => x.id === i.hat_id); return `<li class="sp-k-is tek">${isYazi(i, h ? `Onaylanırsa ${h.alan} satırına yazılır.` : "")}</li>`; }).join("")}</ul></section>` : ""}`;
    }
    async function bagla(s) {
      const li = s.closest("[data-is]"), [davet_id, kalem_id] = li.dataset.is.split(":"), hata = $(".sp-k-hata", li), secilen = s.value;
      if (s.getAttribute("aria-busy") === "true") { s.value = s.dataset.secili; return; }
      hata.textContent = "";
      s.removeAttribute("aria-invalid");
      s.setAttribute("aria-busy", "true");
      const n = ++istek;
      try {
        const r = await post("/api/panel/kapasite/bag", { davet_id, kalem_id, kapasite_id: secilen });
        s.removeAttribute("aria-busy");
        s.dataset.secili = secilen;
        tazele?.();
        if (!kap() || n !== istek) return;
        uygula(r);
        S.tost({ baslik: secilen === "0" ? "İş doluluğa sayılmıyor" : "İş satıra yazıldı", tur: "basari" });
      } catch (e) {
        s.removeAttribute("aria-busy");
        s.value = s.dataset.secili;
        s.setAttribute("aria-invalid", "true");
        hata.textContent = e.message;
      }
    }

    // ---- veri ----
    function altCiz() {
      b("giren").textContent = D.guncelleme ? `${D.giren === "firma" ? "Firma girdi" : D.giren ? `${D.giren} girdi` : "Son güncelleme"}, ${S.zaman(D.guncelleme)}` : "";
      const yer = b("isler"), odak = yer.contains(document.activeElement) ? document.activeElement.id : "";
      yer.innerHTML = dolulukHtml() + islerHtml();
      if (odak) document.getElementById(odak)?.focus({ preventScroll: true });
    }
    function uygula(r) {
      imza = JSON.stringify(r);
      D = { ...D, ...r };   // kayıt yanıtında alan ve birim önerileri gelmez, eskisi kalır
      if (formOzu(D) !== formImza) {
        if (kirli || $("form", kap()).contains(document.activeElement)) b("fark").hidden = false;
        else formDoldur();
      }
      altCiz();
    }
    function kur() {
      const k = kap();
      k.innerHTML = `<div class="sp-k-pencere">
        ${D.hesap_var ? "" : `<div class="uyari mavi">${ik("bilgi")}<div>Bu firmanın portal hesabı yok. Hesabı açılmadan konsorsiyuma giremez.${BEN?.admin ? ' <button class="sp-k-link" type="button" data-hesap>Hesap aç</button>' : ""}</div></div>`}
        <form class="sp-k-form" novalidate>
          <div class="sp-k-bolum-bas"><h3>Aylık kapasite</h3><small class="kucuk" data-b="giren"></small></div>
          <p class="kucuk">Firmanın normal bir ayda en çok ne kadar üretebildiğini yaz.</p>
          <div class="uyari amber" data-b="fark" role="status" hidden>${ik("bilgi")}<div>Kapasite başka bir yerden değiştirildi. Kaydedersen senin yazdıkların geçerli olur. <button class="sp-k-link" type="button" data-guncel>Güncel halini göster</button></div></div>
          <div class="sp-k-satirlar" data-b="satirlar"></div>
          <datalist id="sp-k-alanlar">${(D.alanlar || []).map(x => `<option value="${esc(x)}"></option>`).join("")}</datalist>
          <button type="button" class="dug sp-k-ekle" data-ekle>${ik("arti")} Satır ekle</button>
          <div class="sp-k-dolu">
            <label class="anahtar"><input type="checkbox" role="switch" name="dolu"><span>Şu tarihe kadar dolu</span></label>
            <div class="sp-k-dolu-alan" data-b="dolu-alan" hidden>
              <label class="alan-g"><span>Hangi tarihe kadar</span><input class="g" type="date" name="dolu_bitis" min="${esc(SP.bugun())}" aria-describedby="sp-k-dolu-h"><small class="sp-k-hata" id="sp-k-dolu-h" data-b="dolu-hata" role="alert"></small></label>
              <label class="alan-g"><span>Not (isteğe bağlı)</span><input class="g" name="dolu_not" maxlength="200" autocomplete="off"></label>
            </div>
          </div>
          <p class="mesaj" role="alert" data-hata></p>
          <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Kapat</button><button class="dug ana" type="submit">Kaydet</button></div>
        </form>
        <div class="sp-k-alt" data-b="isler"></div></div>`;
      formDoldur();
      altCiz();
      const f = $("form", k);
      f.addEventListener("submit", e => { e.preventDefault(); if ($("[type=submit]", f).disabled) return; kaydet(f); });
      f.addEventListener("input", () => { kirli = true; degisim++; });
      f.addEventListener("change", e => {
        const t = e.target;
        if (t.name === "dolu") { b("dolu-alan").hidden = !t.checked; if (t.checked) f.elements.dolu_bitis.focus(); }
        else if (t.dataset.alan === "aylik") { const n = sayiOku(t.value); if (n > 0) t.value = sayiYaz(n); }
      });
      const pencere = $(".sp-k-pencere", k);
      pencere.addEventListener("change", e => { if (e.target.matches("[data-bag]")) bagla(e.target); });
      pencere.addEventListener("click", e => {
        const t = e.target.closest("button");
        if (!t) return;
        if (t.matches("[data-ekle]")) satirEkle();
        else if (t.matches("[data-birim]")) satirEkle(t.dataset.birim);
        else if (t.matches("[data-guncel]")) { formDoldur(); $("input", b("satirlar"))?.focus(); }
        else if (t.matches("[data-hesap]")) SP.firmaHesap({ anahtar, ad: D.firma_ad || ad });
        else if (t.matches("[data-sil]")) {
          const s = t.closest(".sp-k-satir"), i = satirlar().indexOf(s);
          s.remove(); kirli = true; degisim++;
          const komsu = satirlar()[i] || satirlar()[i - 1];
          (komsu ? $("[data-sil]", komsu) : $("[data-ekle]", f)).focus();
        }
      });
      $("input", b("satirlar"))?.focus({ preventScroll: true });
    }
    async function yukle() {
      const n = ++istek;
      let r;
      try { r = await oku(); }
      catch (e) {
        const k = kap();
        if (D || !k || n !== istek) return;
        k.innerHTML = `${S.bos("Kapasite alınamadı", e.message, "uyari")}<div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Kapat</button><button class="dug ana" type="button" data-tekrar>Tekrar dene</button></div>`;
        $("[data-tekrar]", k).onclick = () => { k.innerHTML = S.iskelet(4); yukle(); };
        return;
      }
      if (!kap() || n !== istek) return;
      if (D) { if (JSON.stringify(r) !== imza) uygula(r); return; }
      D = r; imza = JSON.stringify(r);
      if (!ad && r.firma_ad) $("#m-alt").textContent = r.firma_ad;
      kur();
    }
    const gec = gecikmeli(() => { if (kap() && D && !$('[aria-busy="true"]', kap())) yukle(); }, 900);
    const birak = SP.dinle?.((tur, v) => {
      if (!kap()) { gec.iptal(); birak?.(); return; }
      if (tur === "yeniden" || (tur === "yenile" && v?.neden !== "mesaj")) gec();
    });
    modal.addEventListener("close", e => { if (e.target === modal) { gec.iptal(); birak?.(); } }, { once: true });
    await yukle();
  }

  window.SPK = { kapasite, rozetHtml, firmaAc };
})();
