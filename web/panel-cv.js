/* OSTİM panel: CV pool (window.CVH) and cluster candidates (window.KAD). Loaded before panel.js; uses its globals
   (api, post, tost, esc, ik, bosDurum, isk, yerelSayfa, fmt, hashYaz, guvenliUrl, kumeAd, logoK, modalAc) only at call time. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const katla = s => String(s || "").toLocaleLowerCase("tr");
  const bekle = ms => new Promise(r => setTimeout(r, ms));
  const renk = p => (p >= 75 ? "yesil" : p >= 60 ? "amber" : "");

  // ---------------- CV bul: bir firma için adaylar (firma penceresi ve CV sayfası) ----------------
  function adayHtml(r) {
    if (!r.adaylar.length) return `<p class="kucuk">${r.havuz ? "Havuzda bu işe uyan CV yok." + (r.tahmin ? " Firmanın açık ilanı da yok; aradığın kişiyi yazıp tekrar deneyebilirsin." : "") : "Havuzda henüz taranmış CV yok. Önce CV havuzu sayfasından yükle."}</p>`;
    return `<p class="kucuk" style="margin:0 0 6px">${esc(r.kaynak)} esas alındı.${r.tahmin ? " <b>Açık ilanı yok:</b> puan, yaptığı işe göre tahmindir. Aradığın kişiyi yazarsan sonuç kesinleşir." : ""}${r.ai ? "" : " Yapay zekâ şu an cevap vermedi; sıralama kabaca benzerliğe göre."}</p><ul class="liste">${r.adaylar.map(a => `<li style="align-items:flex-start">${a.puan != null ? `<span class="cip ${renk(a.puan)}"><b>${a.puan}</b></span>` : ""}
      <div class="govde"><b>${esc(a.ad || "Aday")}</b> · ${esc(a.meslek)}<div class="kucuk">${[a.deneyim ? `${a.deneyim} yıl deneyim` : "", a.egitim, a.sehir, a.telefon, a.eposta].filter(Boolean).map(esc).join(" · ")}</div>
      ${a.neden ? `<div class="kucuk">${esc(a.neden)}</div>` : ""}${a.eksik ? `<div class="kucuk"><b>Eksik:</b> ${esc(a.eksik)}</div>` : ""}</div>
      <a class="dug kucuk" href="/api/panel/cv/${a.id}/dosya">${ik("belge")} CV</a></li>`).join("")}</ul>`;
  }
  function bulFormu(el, { anahtar = "", ad = "" } = {}) {
    el.innerHTML = `<form class="cv-bul"><div class="cipler" style="align-items:stretch">${anahtar ? "" : `<input class="g" name="firma" maxlength="160" placeholder="Firma adı (OSTİM'de olması gerekmez)" aria-label="Firma adı" style="flex:1 1 220px">`}
      <input class="g" name="aranan" maxlength="500" placeholder="${anahtar ? "Aranan kişi (boşsa ilanına ve işine bakılır)" : "Aranan kişi, ör. 3 yıl deneyimli CNC operatörü"}" aria-label="Aranan kişi" style="flex:2 1 260px">
      <button class="dug ana" type="submit">${ik("ara")} CV bul</button></div></form><div class="cv-bul-son" style="margin-top:10px"></div>`;
    const f = $("form", el), son = $(".cv-bul-son", el), dug = $("button", f);
    f.onsubmit = async e => {
      e.preventDefault();
      dug.disabled = true; son.innerHTML = isk(3);
      try { son.innerHTML = adayHtml(await post("/api/panel/cv/ara", { anahtar, firma: f.firma?.value.trim() || ad, aranan: f.aranan.value.trim() })); }
      catch (x) { son.innerHTML = `<p class="kucuk">${esc(x.message)}</p>`; }
      dug.disabled = false;
    };
    return f;
  }
  function firmaIcin(anahtar, ad) {
    modalAc("CV bul", ad, '<div id="cv-m"></div>');
    bulFormu($("#cv-m"), { anahtar, ad }).requestSubmit();
  }

  // ---------------- öner: adaya firma, ilana aday ----------------
  const puanCip = p => p == null ? "" : `<span class="cip ${renk(p)}"><b>${p}</b></span>`;
  const metinKutu = m => `<div class="cv-metin" style="margin-top:8px"><textarea class="g" rows="9" readonly style="width:100%" aria-label="Firmaya gönderilecek metin">${esc(m)}</textarea>
    <div class="c-eylem" style="margin-top:6px"><button class="dug kucuk ana" type="button" data-kopya>Metni kopyala</button><span class="kucuk">Sistem göndermez. Metinde adayın adı ve telefonu yoktur.</span></div></div>`;
  async function kopyala(b) {
    const t = b.closest(".cv-metin").querySelector("textarea");
    try { await navigator.clipboard.writeText(t.value); tost("Kopyalandı."); } catch { t.select(); }
  }
  const onerDug = (o, veri) => `<button class="dug kucuk ${o ? "" : "ana"}" type="button" ${veri} ${o ? "disabled" : ""}>${o ? "Önerildi" : "Öner"}</button>`;
  async function onerTik(b, veri, bitince) {
    b.disabled = true;
    try {
      const r = await post("/api/panel/cv/oner", veri);
      b.textContent = "Önerildi"; b.classList.remove("ana");
      b.closest("li").querySelector(".govde").insertAdjacentHTML("beforeend", metinKutu(r.metin));
      bitince?.();
    } catch (x) { tost(x.message, true); b.disabled = false; }
  }
  function firmaOner(x, bitince) {
    modalAc("Firma öner", `${x.ad}, ${x.meslek}`, `<div class="ara-kutu">${ik("ara")}<input class="g" type="search" id="on-q" placeholder="Firma adı ya da iş alanı ara" aria-label="Firma ara"></div>
      <p class="kucuk" id="on-alt" role="status" style="margin:10px 0 6px"></p><ul class="liste" id="on-l">${isk(4)}</ul>`);
    const kutu = $("#on-l"), alt = $("#on-alt"), q = $("#on-q");
    let no = 0, zam;
    const yukle = async () => {
      const s = ++no, a = q.value.trim();
      try {
        const r = await api(`/api/panel/cv/${x.id}/firmalar?q=${encodeURIComponent(a)}`);
        if (s !== no || !kutu.isConnected) return;
        alt.textContent = a.length > 1 ? `${r.firmalar.length} sonuç. Puanı olmayan firma bu CV ile karşılaştırılmadı.` : `Bu adayın işine en yakın ${r.firmalar.length} firma. Başka firma için ara.`;
        kutu.innerHTML = r.firmalar.map(f => `<li style="align-items:flex-start">${logoK({ ad: f.ad, logo: f.logo })}<div class="govde"><b>${esc(f.ad)}</b> ${puanCip(f.puan)}${f.risk ? ' <span class="cip kirmizi">konkordato/iflas ilanı var</span>' : ""}
          <div class="kucuk">${esc(f.isi)}</div>${f.neden ? `<div class="kucuk">${esc(f.neden)}</div>` : ""}</div>${onerDug(f.onerildi, `data-on="${esc(f.anahtar)}"`)}</li>`).join("") || `<li>${bosDurum("Firma bulunamadı.")}</li>`;
      } catch (e) { if (s === no && kutu.isConnected) kutu.innerHTML = `<li class="kucuk">${esc(e.message)}</li>`; }
    };
    q.oninput = () => { clearTimeout(zam); zam = setTimeout(yukle, 250); };
    kutu.onclick = e => {
      const b = e.target.closest("[data-on]"), k = e.target.closest("[data-kopya]");
      if (k) kopyala(k);
      if (b) onerTik(b, { cv: x.id, tur: "firma", hedef: b.dataset.on }, bitince);
    };
    yukle();
  }
  async function ilanIcin(url, ad) {
    modalAc("İlana CV öner", ad, `<p class="kucuk" id="ia-alt" role="status">Havuzdaki CV'ler ilanla karşılaştırılıyor…</p><div id="ia-ara" hidden class="ara-kutu">${ik("ara")}<input class="g" type="search" id="ia-q" placeholder="Ad ya da meslek ara" aria-label="CV ara"></div><ul class="liste" id="ia-l">${isk(4)}</ul>`);
    const kutu = $("#ia-l"), alt = $("#ia-alt"), q = $("#ia-q");
    let r;
    try { r = await post("/api/panel/cv/ilan-aday", { url }); } catch (e) { if (kutu.isConnected) { alt.textContent = e.message; kutu.innerHTML = ""; } return; }
    if (!kutu.isConnected) return;
    alt.textContent = !r.adaylar.length ? "Havuzda henüz taranmış CV yok. Önce CV havuzu sayfasından yükle." : `${r.firma || "Firma adını gizlemiş"}: havuzdan seçip öner.${r.ai ? "" : " Yapay zekâ şu an cevap vermedi, puan yok."}`;
    $("#ia-ara").hidden = r.adaylar.length < 6;
    const ciz = () => {
      const k = katla(q.value.trim());
      kutu.innerHTML = r.adaylar.filter(a => !k || katla(a.ad + " " + a.meslek).includes(k)).slice(0, 50).map(a => `<li style="align-items:flex-start"><div class="govde"><b>${esc(a.ad)}</b> ${puanCip(a.puan)}
        <div class="kucuk">${[a.meslek, a.deneyim ? `${a.deneyim} yıl deneyim` : "", a.egitim, a.sehir].filter(Boolean).map(esc).join(" · ")}</div>
        ${a.neden ? `<div class="kucuk">${esc(a.neden)}</div>` : ""}${a.eksik ? `<div class="kucuk"><b>Eksik:</b> ${esc(a.eksik)}</div>` : ""}</div>
        <a class="dug kucuk" href="/api/panel/cv/${a.id}/dosya">${ik("belge")} CV</a>${onerDug(a.onerildi, `data-on="${a.id}"`)}</li>`).join("");
    };
    q.oninput = ciz;
    kutu.onclick = e => {
      const b = e.target.closest("[data-on]"), k = e.target.closest("[data-kopya]");
      if (k) kopyala(k);
      if (b) onerTik(b, { cv: b.dataset.on, tur: "ilan", hedef: url }, () => { r.adaylar.find(a => a.id === Number(b.dataset.on)).onerildi = true; });
    };
    ciz();
  }
  document.addEventListener("click", e => { const b = e.target.closest("[data-cv-oner]"); if (b) ilanIcin(b.dataset.cvOner, b.dataset.ad || ""); });

  // ---------------- sayfa: CV havuzu ----------------
  const DURUM = { ad_gerekli: ["amber", "Adını yaz"], yeni: ["mavi", "Sırada"], bekliyor: ["amber", "Yapay zekâ bekleniyor"] };
  async function havuz(sec) {
    const st = { f: "", q: "" };
    sec.innerHTML = `<div class="bas"><div><h1>CV havuzu</h1><p>Yüklenen CV'ler açık ilanlar ve firmalarla otomatik eşleşir. Uygun işi çıkan CV yanar; üzerine gelince firmaları görünür. Veri sahibi OSTİM'dir; bu sayfayı yalnız yöneticiler görür.</p></div>
        <div class="bas-dug"><button class="dug" id="cv-tara">${ik("yenile")} Hepsini şimdi tara</button></div></div>
      <div class="cv-arac"><div class="kart"><h2>CV yükle</h2><p class="kart-alt">PDF, DOCX, metin veya görsel seçin. Birden fazla CV yükleyebilirsiniz.</p><form id="cv-yukle" class="cv-yukle"><input type="file" name="dosyalar" multiple required accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp" aria-label="CV dosyaları">
        <label class="anahtar" style="margin:10px 0"><input type="checkbox" name="riza" value="1" required> Adaylar, CV'lerinin OSTİM'de saklanmasına ve firmalarla eşleştirilmesine açık rıza verdi</label>
        <button class="dug ana" type="submit">${ik("arti")} Yükle ve tara</button><p class="kucuk" id="cv-y-son" role="status" style="margin:8px 0 0"></p></form></div>
      <div class="kart"><h2>Pozisyona göre aday bul</h2><p class="kart-alt">Firma ve pozisyonu yazın. Havuzdaki uygun adayları karşılaştırın.</p><div id="cv-bul"></div></div></div>
      <div id="cv-istek"></div>
      <div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="cv-q" type="search" placeholder="Ad, meslek ya da beceri ara"></div><select class="g" id="cv-f" aria-label="Eşleşme durumu"></select><select class="g" id="cv-sira" aria-label="CV sıralaması"><option value="">Önerilen sıra</option><option value="uygun">Uygun iş sayısı</option><option value="deneyim">Deneyim</option><option value="ad">Ad · A → Z</option><option value="id">En yeni</option></select></div>
      <div class="kart"><p class="kucuk" id="cv-alt" role="status" style="margin:0 0 8px"></p><ul class="liste cv-liste" id="cv-liste">${isk(5)}</ul><div id="cv-sayfa"></div></div>`;
    bulFormu($("#cv-bul", sec));
    let d = null;
    const canli = () => sec.isConnected && !!$("#cv-liste", sec);
    const FILTRE = { "": ["Hepsi", () => true], uygun: ["Uygun işi var", x => x.uygun > 0], yok: ["Uygun iş çıkmadı", x => x.durum === "hazir" && !x.uygun], bekleyen: ["Bekleyen", x => x.durum !== "hazir"] };
    const simgeler = new Set("figma openjdk javascript linux android rust angular nextdotjs flutter ruby python docker git kubernetes tensorflow nodedotjs electron kotlin html5 laravel mongodb sqlite php typescript vuedotjs dotnet pytorch tailwindcss redis react swift css3 django mysql springboot go postgresql cplusplus".split(" "));
    function beceri(ad) {
      const kod = ad.toLowerCase().replace(/\s/g,"").replaceAll(".","dot").replaceAll("+","plus");
      const simge = ({java:"openjdk",vue:"vuedotjs",node:"nodedotjs",reactdotjs:"react","aspdotnetcore":"dotnet",dotnetcore:"dotnet","c#":"dotnet",spring:"springboot"})[kod] || kod;
      return `<span class="cip">${simgeler.has(simge) ? `<img width="15" height="15" loading="lazy" alt="" src="/static/lib/teknoloji/${simge}.svg">` : ""}${esc(ad)}</span>`;
    }
    const esSatir = e => `<li class="cv-es">${logoK({ad:e.firma, logo:e.logo})}<span class="cip ${renk(e.puan)}"><b>${e.puan}</b></span><div class="govde">${e.tur === "ilan" ? `<b>${esc(e.baslik)}</b> <span class="cip">açık ilan</span>` : '<span class="cip">ilan yok, işine göre tahmin</span>'}
      <div>${e.anahtar ? `<button class="cip mavi" type="button" data-firma="${esc(e.anahtar)}">${esc(e.firma)}</button>` : `<b>${esc(e.firma)}</b>`}</div>
      <div class="kucuk">${esc(e.neden)}${e.eksik ? ` <b>Eksik:</b> ${esc(e.eksik)}` : ""}</div></div>${e.tur === "ilan" ? `<a class="dug kucuk" href="${esc(guvenliUrl(e.hedef))}" target="_blank" rel="noopener">${ik("dis")} İlan</a>` : ""}</li>`;
    const kart = x => {
      const dr = DURUM[x.durum], ust = x.eslesmeler.filter(e => e.puan >= d.esik), alt = x.eslesmeler.filter(e => e.puan < d.esik);
      return `<li class="cv-k${x.uygun ? " yandi" : ""}" style="align-items:flex-start"><div class="govde">
        <div class="cipler"><b tabindex="0" class="cv-ad">${esc(x.ad || x.dosya_ad)}</b>${x.acik_is ? `<span class="cip yesil">${x.acik_is} açık iş</span>` : ""}${x.uygun > x.acik_is ? `<span class="cip mavi">${x.uygun - x.acik_is} olası firma</span>` : ""}${dr ? `<span class="cip ${dr[0]}">${dr[1]}</span>` : ""}
          ${x.firmalar.length ? `<div class="cv-ip" role="tooltip"><b>Eşleşen firmalar</b>${ust.slice(0, 8).map(e => `<div>${esc(e.firma)}${e.tur === "ilan" ? `: ${esc(e.baslik)}` : ""} <b>${e.puan}</b></div>`).join("")}</div>` : ""}</div>
        <div class="kucuk">${[x.meslek, x.deneyim ? `${x.deneyim} yıl deneyim` : "", x.egitim, x.sehir].filter(Boolean).map(esc).join(" · ")}</div>
        <div class="kucuk">${[x.telefon, x.eposta].filter(Boolean).map(esc).join(" · ")}</div>
        ${x.durum === "ad_gerekli" ? `<form class="cv-adform cipler" data-id="${x.id}" style="margin-top:6px"><input class="g" name="ad" required minlength="3" maxlength="80" placeholder="CV'deki ad okunamadı, adayın adını yaz" aria-label="Adayın adı"><button class="dug kucuk ana" type="submit">Kaydet ve tara</button></form>` : ""}
        <details style="margin-top:6px"><summary class="kucuk" style="cursor:pointer;font-weight:600">Eşleşmeler ve öneriler</summary>
          ${x.ozet ? `<p class="kucuk" style="margin:6px 0">${esc(x.ozet)}</p>` : ""}${x.beceriler.length ? `<div class="cipler">${x.beceriler.map(beceri).join("")}</div>` : ""}
          ${ust.length ? `<ul class="liste">${ust.slice(0, 8).map(esSatir).join("")}</ul>${ust.length > 8 ? `<details><summary class="kucuk" style="cursor:pointer">Uyan diğer ${ust.length - 8} firma</summary><ul class="liste">${ust.slice(8).map(esSatir).join("")}</ul></details>` : ""}` : `<p class="kucuk" style="margin:6px 0">${x.durum === "hazir" ? "Şu an tam uyan iş yok." : "Henüz taranmadı."}</p>`}
          ${alt.length ? `<details><summary class="kucuk" style="cursor:pointer">Düşük puanlılar (${alt.length})</summary><ul class="liste">${alt.map(esSatir).join("")}</ul></details>` : ""}
          ${x.oneriler.length ? `<div class="kucuk" style="font-weight:700;margin-top:8px">Bunları eklerse daha iyi olur</div><ul class="kucuk" style="margin:0;padding-left:18px;line-height:1.6">${x.oneriler.map(o => `<li>${esc(o)}</li>`).join("")}</ul>` : ""}
          ${x.onerilen.length ? `<div class="kucuk" style="font-weight:700;margin-top:10px">Önerdiklerin</div>${x.onerilen.map(o => `<details><summary class="kucuk" style="cursor:pointer">${esc(o.firma)}${o.baslik ? `: ${esc(o.baslik)}` : ""} · ${esc(o.kim)}, ${esc(fmt.once(o.zaman))}</summary>${metinKutu(o.metin)}<button class="dug kucuk hayalet" type="button" data-on-sil="${o.id}">Öneriyi kaldır</button></details>`).join("")}` : ""}
          <p class="kucuk" style="margin:8px 0 0">Rıza: ${esc(fmt.gun(new Date(x.riza_z * 1000).toISOString().slice(0, 10)))}, kaydeden ${esc(x.riza_kim)}${x.tarandi ? ` · son tarama ${esc(fmt.once(x.tarandi))}` : ""}</p></details>
        <div class="c-eylem" style="margin-top:6px"><a class="dug kucuk" href="/api/panel/cv/${x.id}/dosya">${ik("belge")} CV'yi aç</a>${x.ad && x.meslek ? `<button class="dug kucuk" type="button" data-cv-firma="${x.id}">${ik("firma")} Firma öner</button>` : ""}${x.ad ? `<button class="dug kucuk" type="button" data-cv-tara="${x.id}">${ik("yenile")} Tara</button><button class="dug kucuk hayalet" type="button" data-cv-duz="${x.id}">Bilgiyi düzelt</button>` : ""}
          <button class="dug kucuk hayalet" type="button" data-cv-sil="${x.id}">Sil</button></div></div></li>`;
    };
    const ciz = () => {
      $("#cv-f", sec).innerHTML = Object.entries(FILTRE).map(([k, [ad, fn]]) => `<option value="${k}" ${st.f===k?"selected":""}>${ad} (${d.cvler.filter(fn).length})</option>`).join("");
      const q = katla(st.q), l = d.cvler.filter(FILTRE[st.f][1]).filter(x => !q || katla([x.ad, x.meslek, x.sehir, x.egitim, ...x.beceriler].join(" ")).includes(q));
      const sirala = $("#cv-sira",sec).value;
      if (sirala) l.sort((a,b)=>sirala==="ad" ? (a.ad||"").localeCompare(b.ad||"","tr") : (b[sirala]||0)-(a[sirala]||0));
      $("#cv-alt", sec).textContent = d.tarama.calisiyor ? d.tarama.adim : `${d.cvler.length} CV, ${d.acik_ilan} açık ilan. Her gün yeni ilanlarla yeniden eşleştirilir.`;
      const yeni = d.istekler.filter(i => i.durum === "yeni");
      $("#cv-istek", sec).innerHTML = d.istekler.length ? `<div class="kart"><h2>Firmaların görüşmek istediği adaylar${yeni.length ? ` <span class="cip kirmizi">${yeni.length} yeni</span>` : ""}</h2><ul class="liste">${d.istekler.map(i => `<li><div class="govde"><b>${esc(i.firma_ad)}</b> → ${esc(i.ad)}, ${esc(i.meslek)}<div class="kucuk">${[i.telefon, i.eposta].filter(Boolean).map(esc).join(" · ")} · ${esc(fmt.once(i.zaman))}</div></div>
        <button class="dug kucuk ${i.durum === "yeni" ? "ana" : "hayalet"}" type="button" data-cv-istek="${i.id}" data-d="${i.durum === "yeni" ? "gorusuldu" : "yeni"}">${i.durum === "yeni" ? "Görüşüldü" : "Geri al"}</button></li>`).join("")}</ul></div>` : "";
      if (!l.length) { $("#cv-liste", sec).innerHTML = `<li>${bosDurum(d.cvler.length ? "Bu seçimde CV yok." : "Havuz boş.", d.cvler.length ? "" : "Yukarıdan CV yükle.")}</li>`; $("#cv-sayfa", sec).innerHTML = ""; return; }
      yerelSayfa($("#cv-sayfa", sec), l, 15, s => { $("#cv-liste", sec).innerHTML = s.map(kart).join(""); });
    };
    let izliyor = false;
    const izle = async () => {
      if (izliyor) return;
      izliyor = true;
      let biten = -1;
      while (canli()) {
        await bekle(3000);
        if (!canli()) break;
        let t;
        try { t = await api("/api/panel/cv/durum"); } catch { continue; }
        if (!canli()) break;
        $("#cv-alt", sec).textContent = t.adim;
        if (t.biten !== biten || !t.calisiyor) { biten = t.biten; if (!sec.querySelector("#cv-liste details[open], #cv-liste input:focus") || !t.calisiyor) await yukle(false); }
        if (!t.calisiyor) break;
      }
      izliyor = false;
    };
    const yukle = async (bak = true) => { d = await api("/api/panel/cv"); if (!canli()) return; ciz(); if (bak && d.tarama.calisiyor) izle(); };
    const yap = async (b, fn) => { if (b) b.disabled = true; try { await fn(); } catch (x) { tost(x.message, true); } if (b?.isConnected) b.disabled = false; };
    $("#cv-yukle", sec).onsubmit = e => {
      e.preventDefault();
      const f = e.target, son = $("#cv-y-son", sec);
      yap($("button", f), async () => {
        son.textContent = "Yükleniyor…";
        let r;
        try { r = await post("/api/panel/cv", new FormData(f)); } catch (x) { son.textContent = ""; throw x; }
        const h = r.sonuc.filter(x => x.hata);
        son.textContent = `${r.yuklenen} CV yüklendi.${h.length ? " Yüklenemeyen: " + h.map(x => `${x.dosya} (${x.hata})`).join("; ") : ""}`;
        f.reset(); await yukle();
      });
    };
    $("#cv-tara", sec).onclick = e => yap(e.currentTarget, async () => { await post("/api/panel/cv/tara", { id: 0 }); tost("Tarama başladı."); await yukle(); });
    $("#cv-f", sec).onchange = e => { st.f=e.target.value; ciz(); };
    $("#cv-sira",sec).onchange = ciz;
    let zam; $("#cv-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(ciz, 200); };
    $("#cv-istek", sec).onclick = e => { const b = e.target.closest("[data-cv-istek]"); if (b) yap(b, async () => { await post(`/api/panel/cv/istek/${b.dataset.cvIstek}`, { durum: b.dataset.d }); await yukle(); }); };
    const liste = $("#cv-liste", sec);
    liste.addEventListener("submit", e => { const f = e.target.closest(".cv-adform"); if (!f) return; e.preventDefault(); yap($("button", f), async () => { const x = d.cvler.find(c => c.id === Number(f.dataset.id)); await post(`/api/panel/cv/${x.id}/bilgi`, { ad: f.ad.value.trim(), telefon: x.telefon, eposta: x.eposta, sehir: x.sehir }); await yukle(); }); });
    liste.addEventListener("click", e => {
      const t = e.target.closest("[data-cv-tara]"), s = e.target.closest("[data-cv-sil]"), z = e.target.closest("[data-cv-duz]");
      const fo = e.target.closest("[data-cv-firma]"), ko = e.target.closest("[data-kopya]"), os = e.target.closest("[data-on-sil]");
      if (fo) firmaOner(d.cvler.find(c => c.id === Number(fo.dataset.cvFirma)), () => yukle(false).catch(() => {}));
      if (ko) kopyala(ko);
      if (os) yap(os, async () => { await post(`/api/panel/cv/oneri/${os.dataset.onSil}/sil`); await yukle(false); });
      if (t) yap(t, async () => { await post("/api/panel/cv/tara", { id: t.dataset.cvTara }); await yukle(); });
      if (s && confirm("Bu CV, dosyası ve eşleşmeleriyle birlikte kalıcı olarak silinsin mi?")) yap(s, async () => { await post(`/api/panel/cv/${s.dataset.cvSil}/sil`); tost("CV silindi."); await yukle(); });
      if (z) {
        const x = d.cvler.find(c => c.id === Number(z.dataset.cvDuz));
        modalAc("Aday bilgisi", x.dosya_ad, `<form id="cv-duz" class="form-iz">${[["ad", "Ad soyad", 80], ["telefon", "Telefon", 30], ["eposta", "E-posta", 120], ["sehir", "Yer", 60]].map(([k, a, n]) => `<label class="alan-g">${a}<input class="g" name="${k}" maxlength="${n}" value="${esc(x[k] || "")}"></label>`).join("")}<button class="dug ana" type="submit">Kaydet</button></form>`);
        $("#cv-duz").onsubmit = ev => { ev.preventDefault(); yap($("#cv-duz button"), async () => { await post(`/api/panel/cv/${x.id}/bilgi`, new FormData(ev.target)); $("#modal").close(); await yukle(); }); };
      }
    });
    await yukle();
  }
  window.CVH = { havuz, firmaIcin, ilanIcin };

  // ---------------- sayfa: küme adayları ----------------
  const AD = { davet: ["mavi", "Davet edildi"], sonra: ["amber", "Sonra bakılacak"], uygun_degil: ["", "Uygun değil"], uye_oldu: ["yesil", "Üye oldu"] };
  async function adaylar(sec, p) {
    const st = { k: p.k || "ossa", f: p.f || "acik", tur: p.tur || "", q: "" };
    sec.innerHTML = `<div class="bas"><div><h1>Küme adayları</h1><p>İşi kümeye benzeyen ama üye olmayan firmalar. OSTİM'de olmayan, internette bulunan firmalar da aranabilir. Davet metni hazırlanır, göndermek sizin işiniz.</p></div>
        <div class="bas-dug"><button class="dug ana" id="ka-net">${ik("web")} İnternette firma ara</button></div></div>
      <div class="cipler" id="ka-k" style="margin-bottom:10px"></div>
      <div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="ka-q" type="search" placeholder="Aday ya da iş ara"></div><div id="ka-f"></div></div>
      <div class="kart"><p class="kucuk" id="ka-alt" role="status" style="margin:0 0 8px"></p><ul class="liste" id="ka-liste">${isk(5)}</ul><div id="ka-sayfa"></div></div>`;
    let d = null;
    const canli = () => sec.isConnected && !!$("#ka-liste", sec);
    const DF = { acik: ["Bakılacak", x => !x.durum], davet: ["Davet edildi", x => x.durum === "davet" || x.durum === "uye_oldu"], sonra: ["Sonra", x => x.durum === "sonra"], uygun_degil: ["Uygun değil", x => x.durum === "uygun_degil"] };
    const TF = { "": ["Hepsi", () => true], ostim: ["OSTİM kayıtlarından", x => x.tur === "ostim"], dis: ["İnternetten", x => x.tur === "dis"] };
    const kart = x => {
      const a = AD[x.durum], site = guvenliUrl(x.web);
      return `<li style="align-items:flex-start"><span class="cip ${renk(x.puan)}" title="Kümeye benzerlik"><b>${x.puan}</b></span><div class="govde">
        <div class="cipler"><b>${esc(x.ad)}</b><span class="cip ${x.tur === "dis" ? "amber" : "koyu"}">${x.tur === "dis" ? "İnternetten" : "OSTİM kaydı"}</span>${a ? `<span class="cip ${a[0]}">${a[1]}</span>` : ""}</div>
        ${x.aciklama ? `<div class="kucuk">${esc(x.aciklama)}</div>` : ""}<ul class="kucuk" style="margin:4px 0 0;padding-left:18px;line-height:1.6">${x.neden.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
        <div class="kucuk">${[x.telefon, x.eposta, x.adres].filter(Boolean).map(esc).join(" · ")}</div>${x.kim && x.durum ? `<div class="kucuk">${esc(x.kim)}, ${esc(fmt.once(x.zaman))}</div>` : ""}
        <div class="c-eylem" style="margin-top:6px">${x.tur === "ostim" ? `<button class="dug kucuk" type="button" data-firma="${esc(x.anahtar)}">${ik("firma")} Firma kartı</button>` : ""}${site ? `<a class="dug kucuk" href="${esc(site)}" target="_blank" rel="noopener">${ik("web")} Site</a>` : ""}
          ${x.durum === "uye_oldu" ? "" : `<button class="dug kucuk ana" type="button" data-ka-davet="${esc(x.anahtar)}">Davet metni</button>
          ${[["davet", "Davet edildi"], ["sonra", "Sonra"], ["uygun_degil", "Uygun değil"]].filter(([k]) => k !== x.durum).map(([k, t]) => `<button class="dug kucuk" type="button" data-ka="${k}" data-a="${esc(x.anahtar)}">${t}</button>`).join("")}
          ${x.durum ? `<button class="dug kucuk hayalet" type="button" data-ka="" data-a="${esc(x.anahtar)}">İşareti kaldır</button>` : ""}`}</div></div></li>`;
    };
    const ciz = () => {
      hashYaz("kume-aday", { k: st.k, f: st.f, tur: st.tur });
      $("#ka-k", sec).innerHTML = d.kumeler.map(k => `<button class="cip ${st.k === k.kod ? "koyu" : ""}" type="button" data-k="${esc(k.kod)}">${kumeLogo(k.kod)}${esc(kumeAd(k.kod))}</button>`).join("");
      const say = (o, k) => d.adaylar.filter(o[k][1]).length;
      const secim = (o,ad,etiket) => `<select class="g" data-sec="${ad}" aria-label="${etiket}">${Object.keys(o).map(k=>`<option value="${k}" ${st[ad]===k?"selected":""}>${o[k][0]} (${say(o,k)})</option>`).join("")}</select>`;
      $("#ka-f",sec).innerHTML = secim(DF,"f","Davet durumu")+secim(TF,"tur","Aday kaynağı");
      const q = katla(st.q), l = d.adaylar.filter(DF[st.f][1]).filter(TF[st.tur][1]).filter(x => !q || katla([x.ad, x.aciklama, ...x.neden].join(" ")).includes(q));
      const t = d.tarama;
      $("#ka-alt", sec).textContent = t?.durum ? t.adim : `Kayıtlarda bu kümeye benzeyen ${fmt.sayi(d.toplam)} firma var; en uygun 40 tanesi listelenir.`;
      if (!l.length) { $("#ka-liste", sec).innerHTML = `<li>${bosDurum("Bu seçimde aday yok.")}</li>`; $("#ka-sayfa", sec).innerHTML = ""; return; }
      yerelSayfa($("#ka-sayfa", sec), l, 12, s => { $("#ka-liste", sec).innerHTML = s.map(kart).join(""); });
    };
    const yukle = async () => { d = await api("/api/panel/kume-aday?kume=" + encodeURIComponent(st.k)); if (canli()) { ciz(); if (d.tarama?.durum === "calisiyor") izle(); } };
    let izliyor = "";
    const izle = async () => {
      const k = st.k;
      if (izliyor === k) return;
      izliyor = k; $("#ka-net", sec).disabled = true;
      while (canli() && st.k === k) {
        await bekle(2500);
        let t;
        try { t = await api("/api/panel/kume-aday/durum?kume=" + k); } catch { continue; }
        if (!canli() || st.k !== k) break;
        $("#ka-alt", sec).textContent = t.adim;
        if (t.durum !== "calisiyor") { izliyor = ""; if (t.durum === "bitti") st.tur = "dis"; await yukle(); break; }
      }
      izliyor = ""; const b = $("#ka-net", sec); if (b) b.disabled = false;
    };
    $("#ka-k", sec).onclick = e => { const b = e.target.closest("[data-k]"); if (b) { st.k = b.dataset.k; $("#ka-liste", sec).innerHTML = isk(5); yukle().catch(x => tost(x.message, true)); } };
    $("#ka-f", sec).onchange = e => { st[e.target.dataset.sec]=e.target.value; ciz(); };
    let zam; $("#ka-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(ciz, 200); };
    $("#ka-net", sec).onclick = async () => { try { d.tarama = await post("/api/panel/kume-aday/internet", { kume: st.k }); ciz(); izle(); } catch (x) { tost(x.message, true); } };
    $("#ka-liste", sec).addEventListener("click", async e => {
      const i = e.target.closest("[data-ka]"), v = e.target.closest("[data-ka-davet]");
      if (i) { i.disabled = true; try { await post("/api/panel/kume-aday/isaret", { kume: st.k, anahtar: i.dataset.a, durum: i.dataset.ka }); await yukle(); } catch (x) { tost(x.message, true); i.disabled = false; } }
      if (v) {
        try {
          const m = await api("/api/panel/kume-aday/davet?kume=" + st.k + "&anahtar=" + encodeURIComponent(v.dataset.kaDavet));
          modalAc("Davet metni", m.konu, `<p class="kucuk">${[m.eposta, m.telefon].filter(Boolean).map(esc).join(" · ") || "Kayıtlı iletişim bilgisi yok."}</p><textarea class="g" id="ka-m" rows="13" style="width:100%">${esc(m.metin)}</textarea>
            <div class="c-eylem" style="margin-top:8px"><button class="dug ana" type="button" id="ka-kop">Kopyala</button>${m.eposta ? `<button class="dug" type="button" id="ka-ep">E-posta programında aç</button>` : ""}</div><p class="kucuk">Sistem göndermez. Gönderdikten sonra listeden “Davet edildi” diye işaretle.</p>`);
          $("#ka-kop").onclick = async () => { try { await navigator.clipboard.writeText($("#ka-m").value); tost("Kopyalandı."); } catch { $("#ka-m").select(); } };
          const ep = $("#ka-ep"); if (ep) ep.onclick = () => { location.href = `mailto:${encodeURIComponent(m.eposta)}?subject=${encodeURIComponent(m.konu)}&body=${encodeURIComponent($("#ka-m").value)}`; };
        } catch (x) { tost(x.message, true); }
      }
    });
    await yukle();
  }
  window.KAD = { adaylar };
})();
