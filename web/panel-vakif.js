/* OSTİM panel: OSTİM Vakfı screens (window.VKF). Brand protection, solidarity (members in trouble), subsidiaries,
   and questions to the foundation archive. Loaded before panel.js; uses its globals (api, post, tost, esc, ik, bosDurum,
   isk, yerelSayfa, fmt, hashYaz, guvenliUrl, kumeAd) only at call time. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const katla = s => String(s || "").toLocaleLowerCase("tr");
  const bas = (h, alt) => `<div class="bas"><div><h1>${esc(h)}</h1><p>${esc(alt)}</p></div></div>`;
  const notKutu = (s, ekran, durum) => `<details class="vk-not"${s.notu ? " open" : ""}><summary>${s.notu ? "Not" : "Not ekle"}</summary>
      <form data-vk-not="${esc(s.anahtar)}" data-ekran="${ekran}" data-durum="${esc(durum || "")}"><textarea class="g" name="notu" rows="2" maxlength="1000" aria-label="Not">${esc(s.notu || "")}</textarea>
      <button class="dug kucuk" type="submit">Notu kaydet</button>${s.kim ? `<span class="kucuk">${esc(s.kim)}, ${esc(fmt.once(s.zaman))}</span>` : ""}</form></details>`;

  async function isaretle(anahtar, ekran, durum, notu) {
    await post("/api/panel/vakif/isaret", { anahtar, ekran, durum, notu });
  }

  // ---------------- 1. marka koruma ----------------
  const MARKA_DURUM = { izinli: ["yesil", "İzinli"], incelenecek: ["amber", "İncelenecek"] };
  async function marka(sec, p) {
    const st = { f: p.f || "aday", q: p.q || "" };
    sec.innerHTML = bas("Marka koruma", "Adında ya da alan adında OSTİM geçen firmalar ve siteler. OSTİM adı ve logosu vakfın yazılı izni olmadan kullanılamaz; buradan inceleyip işaretleyebilirsin.") +
      `<div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="vm-q" type="search" placeholder="Firma ya da alan adı ara" value="${esc(st.q)}"></div><div class="cipler" id="vm-f"></div></div>
      <div class="kart"><p class="kucuk" id="vm-alt" style="margin:0 0 8px"></p><ul class="liste" id="vm-liste">${isk(5)}</ul><div id="vm-sayfa"></div></div>`;
    let d = await api("/api/panel/vakif/marka");
    if (!$("#vm-liste", sec)) return;
    const FILTRE = { aday: ["İncelenecek adaylar", s => !s.kurum && s.durum !== "izinli"], incelenecek: ["İşaretli: incelenecek", s => s.durum === "incelenecek"],
      izinli: ["İzinli", s => s.durum === "izinli"], kurum: ["OSTİM kurumları", s => s.kurum], hepsi: ["Hepsi", () => true] };
    const ciz = () => {
      hashYaz("vakif-marka", st);
      $("#vm-f", sec).innerHTML = Object.entries(FILTRE).map(([k, [ad, fn]]) => `<button class="cip ${st.f === k ? "koyu" : ""}" data-f="${k}">${ad} ${d.satirlar.filter(fn).length}</button>`).join("");
      const q = katla(st.q);
      const l = d.satirlar.filter(FILTRE[st.f][1]).filter(s => !q || katla(s.ad + " " + s.web).includes(q));
      $("#vm-alt", sec).textContent = `${l.length} kayıt. Kurum listesi (vakıf, OSB, kooperatif, iştirakler, kümeler) adaylardan otomatik ayrılır; yanlış ayrılan olursa "Hepsi"nden işaretle.`;
      if (!l.length) { $("#vm-liste", sec).innerHTML = `<li>${bosDurum("Bu seçimde kayıt yok.")}</li>`; $("#vm-sayfa", sec).innerHTML = ""; return; }
      yerelSayfa($("#vm-sayfa", sec), l, 15, sayfa => {
        $("#vm-liste", sec).innerHTML = sayfa.map((s, i) => {
          const dz = MARKA_DURUM[s.durum];
          const kanit = s.firma ? `<button class="dug kucuk" data-firma="${esc(s.firma)}">${ik("firma")} Firma kartı</button>` : "";
          const site = s.web ? `<a class="dug kucuk" href="${esc(guvenliUrl(s.web))}" target="_blank" rel="noopener">${ik("web")} Siteyi aç</a>` : "";
          return `<li class="gir" style="--i:${i};align-items:flex-start">${ik(s.tur === "site" ? "web" : "firma")}<div class="govde">
            <div class="cipler" style="margin-bottom:4px"><b>${esc(s.ad)}</b>${s.kurum ? '<span class="cip mavi">OSTİM kurumu</span>' : ""}${dz ? `<span class="cip ${dz[0]}">${dz[1]}</span>` : ""}</div>
            <div class="kucuk">${esc(s.neden)}${s.sayfa ? `, arşivde ${fmt.sayi(s.sayfa)} sayfa` : ""}</div>
            <div class="c-eylem" style="margin-top:6px">${kanit}${site}
              <button class="dug kucuk ${s.durum === "izinli" ? "ana" : ""}" data-vk-marka="izinli" data-a="${esc(s.anahtar)}">${ik("tik")} İzinli</button>
              <button class="dug kucuk ${s.durum === "incelenecek" ? "ana" : ""}" data-vk-marka="incelenecek" data-a="${esc(s.anahtar)}">${ik("uyari")} İncelenecek</button>
              ${s.durum ? `<button class="dug kucuk hayalet" data-vk-marka="" data-a="${esc(s.anahtar)}">İşareti kaldır</button>` : ""}</div>
            ${notKutu(s, "marka", s.durum)}</div></li>`;
        }).join("");
      });
    };
    const yenile = async () => { d = await api("/api/panel/vakif/marka"); ciz(); };
    $("#vm-f", sec).onclick = e => { const b = e.target.closest("[data-f]"); if (b) { st.f = b.dataset.f; ciz(); } };
    let zam; $("#vm-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(ciz, 200); };
    $("#vm-liste", sec).addEventListener("click", async e => {
      const b = e.target.closest("[data-vk-marka]"); if (!b) return;
      const s = d.satirlar.find(x => x.anahtar === b.dataset.a);
      b.disabled = true;
      try { await isaretle(b.dataset.a, "marka", b.dataset.vkMarka, s?.notu || ""); tost(b.dataset.vkMarka ? "İşaretlendi." : "İşaret kaldırıldı."); await yenile(); }
      catch (err) { tost(err.message, true); b.disabled = false; }
    });
    notBagla($("#vm-liste", sec), yenile);
    ciz();
  }

  function notBagla(kap, yenile) {
    kap.addEventListener("submit", async e => {
      const f = e.target.closest("[data-vk-not]"); if (!f) return;
      e.preventDefault();
      try { await isaretle(f.dataset.vkNot, f.dataset.ekran, f.dataset.durum, f.notu.value); tost("Not kaydedildi."); await yenile(); }
      catch (err) { tost(err.message, true); }
    });
  }

  // ---------------- 2. dayanışma ----------------
  const ISARET = { risk: ["kirmizi", "Konkordato / iflas ilanı"], site: ["amber", "Sitesi kapandı"], ilan: ["", "Açık ilanı kalmadı"] };
  async function dayanisma(sec, p) {
    const st = { f: p.f || "", kume: p.kume || "", q: p.q || "" };
    sec.innerHTML = bas("Dayanışma", "Zor durumda olabilecek üyeler için erken uyarı: konkordato ya da iflas ilanı, kapanan web sitesi, açık iş ilanı kalmaması. Sinyaller kesin değildir; firma kartından kontrol et, takibe al, not düş.") +
      `<div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="vd-q" type="search" placeholder="Firma ara" value="${esc(st.q)}"></div><div class="cipler" id="vd-f"></div></div>
      <div class="kart"><p class="kucuk" id="vd-alt" style="margin:0 0 8px"></p><ul class="liste" id="vd-liste">${isk(5)}</ul><div id="vd-sayfa"></div></div>`;
    let d = await api("/api/panel/vakif/dayanisma");
    if (!$("#vd-liste", sec)) return;
    const uy = s => (!st.f || (st.f === "takip" ? s.takip : s.isaretler.some(i => i.tur === st.f))) && (!st.kume || s.kume);
    const ciz = () => {
      hashYaz("vakif-dayanisma", st);
      const cip = (k, ad, n) => `<button class="cip ${st.f === k ? "koyu" : ""}" data-f="${k}">${ad}${n != null ? " " + fmt.sayi(n) : ""}</button>`;
      $("#vd-f", sec).innerHTML = cip("", "Hepsi", d.satirlar.length) + cip("takip", "Takipte", d.say.takip) + cip("risk", ISARET.risk[1], d.say.risk) +
        cip("site", ISARET.site[1], d.say.site) + cip("ilan", ISARET.ilan[1], d.say.ilan) + `<span style="width:10px"></span>` +
        `<button class="cip ${st.kume ? "koyu" : ""}" data-kume="1">Yalnız küme üyeleri</button>`;
      const q = katla(st.q);
      const l = d.satirlar.filter(uy).filter(s => !q || katla(s.ad).includes(q));
      $("#vd-alt", sec).textContent = `${fmt.sayi(l.length)} firma. Takiptekiler ve birden çok sinyali olanlar üstte.`;
      if (!l.length) { $("#vd-liste", sec).innerHTML = `<li>${bosDurum("Bu seçimde firma yok.")}</li>`; $("#vd-sayfa", sec).innerHTML = ""; return; }
      yerelSayfa($("#vd-sayfa", sec), l, 15, sayfa => {
        $("#vd-liste", sec).innerHTML = sayfa.map((s, i) => `<li class="gir" style="--i:${i};align-items:flex-start">${ik(s.isaretler.some(x => x.tur === "risk") ? "uyari" : "kalp")}<div class="govde">
          <div class="cipler" style="margin-bottom:4px"><button class="ad vk-ad" data-firma="${esc(s.anahtar)}" data-sekme="zincir">${esc(s.ad)}</button>${s.takip ? '<span class="cip koyu">Takipte</span>' : ""}${s.kumeler.map(k => `<span class="cip">${esc(kumeAd(k))}</span>`).join("")}</div>
          <ul class="vk-isaret">${s.isaretler.map(x => `<li><span class="cip ${ISARET[x.tur][0]}">${ISARET[x.tur][1]}</span><span class="kucuk">${esc(x.ayrinti)}</span></li>`).join("")}</ul>
          <div class="c-eylem" style="margin-top:6px"><button class="dug kucuk" data-firma="${esc(s.anahtar)}" data-sekme="zincir">${ik("kalkan")} Firma kartı</button>
            ${s.telefon ? `<a class="dug kucuk" href="tel:${esc(String(s.telefon).replace(/[^\d+]/g, ""))}">${ik("telefon")} Ara</a>` : ""}
            <button class="dug kucuk ${s.takip ? "ana" : ""}" data-vk-takip="${s.takip ? "" : "takip"}" data-a="${esc(s.anahtar)}">${ik("kalp")} ${s.takip ? "Takipten çıkar" : "Takibe al"}</button></div>
          ${notKutu(s, "dayanisma", s.takip ? "takip" : "")}</div></li>`).join("");
      });
    };
    const yenile = async () => { d = await api("/api/panel/vakif/dayanisma"); ciz(); };
    $("#vd-f", sec).onclick = e => {
      const b = e.target.closest("[data-f],[data-kume]"); if (!b) return;
      if (b.dataset.kume) st.kume = st.kume ? "" : "1"; else st.f = b.dataset.f;
      ciz();
    };
    let zam; $("#vd-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(ciz, 200); };
    $("#vd-liste", sec).addEventListener("click", async e => {
      const b = e.target.closest("[data-vk-takip]"); if (!b) return;
      const s = d.satirlar.find(x => x.anahtar === b.dataset.a);
      b.disabled = true;
      try { await isaretle(b.dataset.a, "dayanisma", b.dataset.vkTakip, s?.notu || ""); tost(b.dataset.vkTakip ? "Takibe alındı." : "Takipten çıkarıldı."); await yenile(); }
      catch (err) { tost(err.message, true); b.disabled = false; }
    });
    notBagla($("#vd-liste", sec), yenile);
    ciz();
  }

  // ---------------- 4. iştirakler ----------------
  async function istirak(sec) {
    sec.innerHTML = bas("İştirakler", "Vakfın bağlı kuruluş ve iştirakleri tek ekranda: haberler, açık iş ilanları ve sitelerindeki son duyurular.") +
      `<div class="firma-izgara" id="vi-liste">${'<div class="kart">' + isk(4) + "</div>"}</div>`;
    const d = await api("/api/panel/vakif/istirakler");
    if (!$("#vi-liste", sec)) return;
    $("#vi-liste", sec).innerHTML = d.istirakler.map((k, i) => `<article class="kart gir vk-istirak" style="--i:${i}">
      <div class="kart-bas"><h2>${esc(k.ad)}</h2>${k.firma ? `<button class="cip mavi" data-firma="${esc(k.firma)}">Kartı</button>` : ""}</div>
      <div class="cipler"><a class="cip" href="${esc(guvenliUrl(k.web))}" target="_blank" rel="noopener">${ik("web")} ${esc(k.web.replace(/^https?:\/\/(www\.)?/, ""))}</a>
        <a class="cip" href="tel:${esc(k.tel.replace(/\s/g, ""))}">${ik("telefon")} ${esc(k.tel)}</a>
        <span class="cip ${k.ilan.aktif ? "yesil" : ""}">${k.ilan.aktif} açık ilan</span>
        ${k.arsiv ? `<span class="cip">Arşivde ${fmt.sayi(k.arsiv.sayfa)} sayfa</span>` : '<span class="cip amber">Site arşivde yok</span>'}</div>
      ${k.haberler.length ? `<h3>Haberler</h3><ul class="liste">${k.haberler.map(h => `<li class="tik" data-haber="${esc(h.url)}"><div class="govde"><div class="ad" style="white-space:normal">${esc(h.baslik)}</div><div class="kucuk">${esc(fmt.gun(h.tarih))}</div></div></li>`).join("")}</ul>` : ""}
      ${k.ilan.son.length ? `<h3>Açık ilanlar</h3><ul class="liste">${k.ilan.son.map(x => `<li><div class="govde"><a class="ad" style="white-space:normal" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.baslik)}</a><div class="kucuk">${esc(fmt.gun(x.yayin))}</div></div></li>`).join("")}</ul>` : ""}
      ${k.arsiv?.son.length ? `<h3>Sitesinde son duyurular</h3><ul class="liste">${k.arsiv.son.map(x => `<li><div class="govde"><a class="ad" style="white-space:normal" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.baslik || x.url)}</a></div></li>`).join("")}</ul>` : ""}
      ${!k.haberler.length && !k.ilan.son.length && !k.arsiv?.son.length ? bosDurum("Şu an gösterecek haber ya da ilan yok.") : ""}</article>`).join("");
  }

  // ---------------- 7. vakıf arşivine soru ----------------
  const ORNEK = ["Vakıf ne zaman ve hangi amaçla kuruldu?", "Vakfın mütevelli heyeti başkanı kim?", "OSTİM Kooperatifi kaç üyeyle kuruldu?",
    "OSTİM markası hangi sınıflarda tescilli?", "Hayata Dair kitaplarında çırak yetiştirme hakkında ne yazıyor?"];
  async function arsiv(sec) {
    sec.innerHTML = bas("Vakıf arşivi", "Vakfın sitesi, Hayata Dair kitapları, vakıf senedi ve katalogları üzerinden soru sor. Cevaplar yalnız bu belgelere dayanır ve kaynağını gösterir.") +
      `<div class="kart"><form id="va-form" class="vk-sor"><input class="g" name="soru" id="va-q" maxlength="500" placeholder="Örneğin: OSTİM Vakfı ne zaman kuruldu?" aria-label="Soru" required>
        <button class="dug ana" type="submit">${ik("ara")} Sor</button></form>
        <div class="cipler" style="margin-top:8px">${ORNEK.map(o => `<button class="cip" type="button" data-ornek="${esc(o)}">${esc(o)}</button>`).join("")}</div></div>
      <div id="va-cevap"></div>`;
    const form = $("#va-form", sec), kutu = $("#va-cevap", sec);
    const sor = async q => {
      const b = $("button[type=submit]", form);
      b.disabled = true;
      kutu.innerHTML = `<div class="kart" aria-busy="true">${isk(3)}</div>`;
      try {
        const d = await post("/api/panel/vakif/sor", { soru: q });
        kutu.innerHTML = `<div class="kart gir"><h2>${esc(q)}</h2><div class="vk-cevap">${esc(d.cevap).replace(/\n/g, "<br>").replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (m, l) => l.split(",").map(n => { const k = d.kaynaklar[+n - 1]; return k ? `<a href="${esc(guvenliUrl(k.url))}" target="_blank" rel="noopener" title="${esc(k.baslik)}">[${+n}]</a>` : `[${n.trim()}]`; }).join(""))}</div>
          <h3>Kaynaklar</h3><ol class="vk-kaynak">${d.kaynaklar.map(k => `<li><a href="${esc(guvenliUrl(k.url))}" target="_blank" rel="noopener">${esc(k.baslik)}</a></li>`).join("")}</ol></div>`;
      } catch (err) { kutu.innerHTML = `<div class="kart">${bosDurum("Cevap alınamadı.", err.message)}</div>`; }
      b.disabled = false;
    };
    form.onsubmit = e => { e.preventDefault(); const q = $("#va-q", sec).value.trim(); if (q) sor(q); };
    sec.addEventListener("click", e => { const b = e.target.closest("[data-ornek]"); if (b) { $("#va-q", sec).value = b.dataset.ornek; sor(b.dataset.ornek); } });
  }

  window.VKF = { marka, dayanisma, istirak, arsiv };
})();
