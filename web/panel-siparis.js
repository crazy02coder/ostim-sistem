/* OSTİM paneli: sipariş portalı. Projeler görünümü, zil bölümü, firma hesabı ve ayar pencereleri (window.SP); pencere,
   canlı olay ve firma seçme parçalarını panel-kapasite.js ile panel-uretim.js de buradan kullanır.
   panel.js'ten önce yüklenir; panel.js küresellerine (api, post, tost, modalAc, modal, bosDurum, hashYaz, BEN, ZIL,
   kumeAd, logoK) yalnız çağrı anında erişir. Ortak parçalar window.SPO'dadır. */
(() => {
  "use strict";
  if (!window.SPO) return;
  const S = window.SPO;
  const { ik, esc } = S;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  // Üretim sekmesi onaydan sonra çıkar; sekme çubuğu, klavye ve adres hep bu listeye bakar.
  const URETIMLI = ["uretimde", "tamamlandi"];
  const sekmeler = g => [["ozet", "Özet"], ...(URETIMLI.includes(g.P?.durum) ? [["uretim", "Üretim"], ["odeme", "Ödemeler"]] : []),
    ["inceleme", "İnceleme"], ["konsorsiyum", "Konsorsiyum"], ["mesajlar", "Mesajlar"], ["teklif", "Teklif"]];
  const sekmeVar = (g, k) => sekmeler(g).some(([x]) => x === k);
  const SUZGEC = [["aktif", "Aktif"], ["yeni", "Yeni"], ["incelemede", "İncelemede"], ["firmalara_soruldu", "Firmalara soruldu"],
    ["teklif_musteride", "Teklif müşteride"], ["uretimde", "Üretimde"], ["tamamlandi", "Tamamlandı"], ["kapali", "Kapalı"], ["hepsi", "Hepsi"]];
  const AKTIF = ["yeni", "incelemede", "firmalara_soruldu", "teklif_musteride", "uretimde"];
  const TEKLIF_GITTI = ["teklif_musteride", "uretimde", "tamamlandi", "musteri_reddetti"];
  const AI_ADIM = [["dosyalar", "Dosyalar okunuyor"], ["ai", "Yapay zekâ inceliyor"], ["eslestirme", "Firmalar eşleştiriliyor"]];
  const AI_TUR = { parca: "Parça", makine: "Makine", yazilim: "Yazılım", hizmet: "Hizmet", tasarim: "Tasarım", diger: "Diğer" };
  const BIRIMLER = S.TUR_BIRIM;
  const RET_SEBEP = ["Kapasite dolu", "Bu işi yapmıyoruz", "Süre yetmiyor", "Malzeme yok"];
  const KULLANICI_RE = /^[a-z0-9][a-z0-9._-]{2,31}$/;
  const EPOSTA_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  const D = {
    bildirimler: [], okunmamis: 0, sonId: 0, akis: null,
    gorunum: null, sonListe: "#projeler", modalNo: 0, portalUrl: "",
    taslak: {}, hesap: new Map(), hesapDugme: null,
  };

  // ---------------- yardımcılar ----------------
  const gecikmeli = (fn, ms) => {
    let z = 0;
    const g = (...a) => { clearTimeout(z); z = setTimeout(() => fn(...a), ms); };
    g.iptal = () => clearTimeout(z);
    return g;
  };
  const bugun = () => {
    const p = Object.fromEntries(new Intl.DateTimeFormat("en", { timeZone: "Europe/Istanbul", year: "numeric", month: "2-digit", day: "2-digit" })
      .formatToParts(new Date()).map(x => [x.type, x.value]));
    return `${p.year}-${p.month}-${p.day}`;
  };
  const gunEkle = (iso, n) => { const t = new Date(iso + "T12:00:00Z"); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
  // "14 Oca 2027'de", "14 Oca 2026'dan": ek, yılın okunuşuna uyar (altı, dokuz, otuz kalın; üç, dört, beş sert).
  const tarihte = iso => `${S.tarih(iso)}'${"da de de te te te da de de da".split(" ")[Number(String(iso).slice(3, 4))] || "de"}`;
  const tarihten = iso => `${tarihte(iso)}n`;
  const sayi = n => S.sayi(n || 0);
  const para = (n, birim) => S.para(n || 0, birim || "TRY");
  // Sıfır olmayan pay %0, tamamlanmamış iş %100 görünmesin
  const yuzde = v => { const x = Number(v) || 0, y = Math.round(x * 100); return x > 0 && x < 0.01 ? "%1'den az" : "%" + (x < 1 ? Math.min(99, y) : y); };
  const trKucuk = s => String(s || "").toLocaleLowerCase("tr");
  const satirlar = s => esc(s).replace(/\n/g, "<br>");
  const pyol = (id, ek = "") => `/api/panel/proje/${encodeURIComponent(id)}${ek}`;
  const dosyaYol = f => /^\/api\/panel\/sp-dosya\/\d+/.test(String(f.url || "")) ? f.url : `/api/panel/sp-dosya/${encodeURIComponent(f.id)}`;
  const SP_ADRES = /^#(projeler|uretim|kapasite)(\?|$)/;
  const projeLink = l => SP_ADRES.test(String(l || "")) ? String(l) : "#projeler";
  const bildirimLink = b => SP_ADRES.test(String(b.link || "")) ? b.link : b.proje_id ? `#projeler?id=${encodeURIComponent(b.proje_id)}` : "#projeler";
  const modelAd = m => { const [s, ...r] = String(m || "").split(":"); const ad = { bahadirai: "BahadırAI", bulucu: "BahadırLLM Finder", gemini: "Gemini" }[s]; return ad ? `${ad} (${r.join(":")})` : (m || "Yapay zekâ"); };
  const kumeAdi = k => typeof kumeAd === "function" ? kumeAd(k) : k;
  const logo = o => typeof logoK === "function" ? logoK(o) : "";
  const rozet = r => (r && window.SPK?.rozetHtml(r)) || "";
  const portalAdres = u => { const k = (/^https?:\/\//i.test(String(u || "")) ? String(u) : location.origin).replace(/\/+$/, ""); return /\/portal$/.test(k) ? k : k + "/portal"; };
  const karsilanmaOran = l => { const m = (l || []).reduce((t, x) => t + (x.miktar || 0), 0); return m ? (l || []).reduce((t, x) => t + Math.min(x.atanan || 0, x.miktar || 0), 0) / m : 0; };
  const mesaj = (el, metin, tur = "hata") => { if (!el) return; el.className = "mesaj" + (metin ? " " + tur : ""); el.textContent = metin || ""; };

  function sifreUret(n = 12) {
    const K = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
    for (;;) {
      const s = Array.from(crypto.getRandomValues(new Uint32Array(n)), x => K[x % K.length]).join("");
      if (/[A-Z]/.test(s) && /[a-z]/.test(s) && /\d/.test(s)) return s;
    }
  }
  async function kopyala(metin) {
    try { await navigator.clipboard.writeText(metin); return; } catch {}
    const t = document.createElement("textarea");
    t.value = metin; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    (modal.open ? modal : document.body).append(t);
    t.select();
    try { document.execCommand("copy"); } finally { t.remove(); }
  }
  function kopyaBagla(kap, basari = "Kopyalandı.") {
    $$("[data-sp-kopyala]", kap).forEach(b => b.addEventListener("click", async () => { await kopyala(b.dataset.spKopyala); tost(basari); }));
  }
  // Odak, yeniden çizilen kapta aynı kimlikli öğeye geri döner (canlı yenilemede klavye kullanıcısı yerini kaybetmez).
  function odakKoru(kap, fn) {
    const a = document.activeElement;
    const secici = a && a !== kap && kap.contains(a)
      ? (a.id ? "#" + CSS.escape(a.id) : [...a.attributes].filter(x => x.name.startsWith("data-sp-")).map(x => `[${x.name}="${CSS.escape(x.value)}"]`).join(""))
      : "";
    fn();
    if (secici) kap.querySelector(secici)?.focus({ preventScroll: true });
  }
  // Düğme meşgulken döner; hata ya hataEl'de ya da tostta görünür. Başarıda true döner.
  async function islem(dug, fn, { bekle = "", hataEl = null } = {}) {
    if (dug?.disabled) return false;
    const eski = dug ? dug.innerHTML : "";
    if (dug) { dug.disabled = true; dug.setAttribute("aria-busy", "true"); dug.innerHTML = `<span class="donen"></span> ${esc(bekle || dug.textContent.trim())}`; }
    if (hataEl) mesaj(hataEl, "");
    try { await fn(); return true; }
    catch (e) { if (hataEl && hataEl.isConnected) mesaj(hataEl, e.message); else tost(e.message, true); return false; }
    finally { if (dug && dug.isConnected) { dug.disabled = false; dug.removeAttribute("aria-busy"); dug.innerHTML = eski; } }
  }
  // Pencere içeriği işaretli kaba yazılır; dönen işlev kap hâlâ açıksa onu verir (pencere kapandıysa ya da başka içerik geldiyse null).
  function modalSP(baslik, alt, govde) {
    const id = ++D.modalNo;
    modalAc(baslik, alt, `<div class="sp-p-modal" data-sp-modal="${id}">${govde}</div>`);
    return () => (modal.open ? $(`#m-govde [data-sp-modal="${id}"]`) : null);
  }
  /* Açık pencerenin üstüne ikinci içerik (büyük resim, firma arama). Alttaki silinmez, gizlenir: Esc, çarpı, boşluğa basmak
     ve geri() onu yazılanlarla birlikte geri getirir. Altta pencere yoksa geri() pencereyi kapatır. */
  function ustPencere(baslik, alt, govde) {
    if (!modal.open) { const kap = modalSP(baslik, alt, govde); return { kap, geri: () => { if (kap()) modal.close(); } }; }
    const b = $("#m-baslik"), a = $("#m-alt"), m = $("#m-govde"), id = ++D.modalNo, dinleme = new AbortController(), { signal } = dinleme;
    const alttaki = [...m.children].filter(x => !x.hidden), eski = [b.textContent, a.textContent, m.scrollTop], odak = document.activeElement;
    const kap = () => (modal.open ? $(`#m-govde [data-sp-modal="${id}"]`) : null);
    const geri = () => {
      dinleme.abort();
      const k = kap();
      if (!k) return;
      k.remove();
      alttaki.forEach(x => { x.hidden = false; });
      [b.textContent, a.textContent, m.scrollTop] = eski;
      if (odak?.isConnected) odak.focus({ preventScroll: true });
    };
    const yakala = e => { if (kap()) { e.preventDefault(); e.stopImmediatePropagation(); geri(); } };
    alttaki.forEach(x => { x.hidden = true; });
    b.textContent = baslik; a.textContent = alt;
    m.insertAdjacentHTML("beforeend", `<div class="sp-p-modal" data-sp-modal="${id}">${govde}</div>`);
    m.scrollTop = 0;
    modal.addEventListener("cancel", e => { if (e.target === modal) yakala(e); }, { signal });
    modal.addEventListener("click", e => { if (e.target === modal || e.target.closest("[data-kapat]")) yakala(e); }, { capture: true, signal });
    modal.addEventListener("close", () => dinleme.abort(), { signal });
    return { kap, geri };
  }
  // Yalnız kendi sunucumuzdaki resim açılır.
  function resim(url, ad, alt = "") {
    const u = String(url || "");
    if (!/^\/(?!\/)/.test(u)) { tost("Resim açılamadı.", true); return; }
    const { kap, geri } = ustPencere(ad || "Resim", alt, `<figure class="sp-p-resim"><img src="${esc(u)}" alt="${esc(ad || "Resim")}"></figure><div class="m-linkler">${modal.open ? `<button class="dug" type="button" data-sp-ust-geri>${ik("geri")} Geri</button>` : ""}<a class="dug" href="${esc(u)}" target="_blank" rel="noopener">${ik("indir")} Yeni sekmede aç</a></div>`);
    const don = $("[data-sp-ust-geri]", kap());
    if (don) { don.onclick = geri; don.focus(); }
  }
  // Firma arama penceresi. Açık bir pencerenin içinden çağrılırsa önce o geri gelir, sec(f) ondan sonra çalışır.
  function firmaSec({ baslik = "Firma seç", alt = "", haric = [], sec } = {}) {
    const dis = new Set(haric || []), icerden = modal.open;
    const { kap, geri } = ustPencere(baslik, alt, `<div class="sp-k-sec">
      <div class="ara-kutu">${ik("ara")}<input class="g" type="search" maxlength="80" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="false" aria-controls="sp-k-sec-liste" aria-autocomplete="list" aria-label="Firma ara" placeholder="Firma adı yaz"></div>
      <p class="sp-k-sec-durum" role="status">En az 2 harf yaz.</p>
      <ul class="sp-k-sec-liste" id="sp-k-sec-liste" role="listbox" aria-label="Bulunan firmalar" hidden></ul>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-modal-alt"><button class="dug" type="button" data-sp-sec-vazgec>Vazgeç</button></div></div>`);
    const k = kap(), ara = $("input", k), liste = $("ul", k), durum = $('[role="status"]', k), hataEl = $("[data-sp-hata]", k);
    let sonuc = [], sonucQ = "", aktif = -1, istek = 0, mesgul = false;
    const isaretle = i => {
      aktif = i;
      [...liste.children].forEach((li, n) => { li.classList.toggle("on", n === i); li.setAttribute("aria-selected", String(n === i)); });
      const li = liste.children[i];
      if (li) { ara.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); } else ara.removeAttribute("aria-activedescendant");
    };
    const ciz = () => {
      liste.innerHTML = sonuc.map((f, i) => {
        const pasif = dis.has(f.anahtar), bilgi = [...(f.kumeler || []).map(kumeAdi), ...(f.sektorler || []).slice(0, 1)].join(", ") || "OSTİM rehberi";
        return `<li role="option" id="sp-k-sec-${i}" data-sp-secim="${i}" aria-selected="false"${pasif ? ' aria-disabled="true"' : ""}>${logo(f)}<span class="sp-k-sec-ad"><b>${esc(f.ad)}</b><small>${esc(bilgi)}</small></span>${f.risk ? '<span class="cip kirmizi">Risk ilanı var</span>' : ""}${pasif ? '<span class="cip">Zaten listede</span>' : ""}</li>`;
      }).join("");
      liste.hidden = !sonuc.length;
      ara.setAttribute("aria-expanded", String(sonuc.length > 0));
      isaretle(sonuc.findIndex(f => !dis.has(f.anahtar)));
    };
    async function bul() {
      const q = ara.value.trim(), n = ++istek;
      mesaj(hataEl, "");
      if (q.length < 2) { sonuc = []; sonucQ = q; ciz(); durum.textContent = "En az 2 harf yaz."; return; }
      durum.textContent = "Aranıyor…";
      let l = null, hata = "";
      try { l = (await api("/api/panel/ara?q=" + encodeURIComponent(q))).firmalar || []; } catch (e) { hata = e.message; }
      if (n !== istek || !kap()) return;
      sonuc = l || []; sonucQ = l ? q : ""; ciz();
      durum.textContent = !l ? "" : !l.length ? "Bu adla firma bulunamadı. Adın bir bölümünü yaz." : l.length < 8 ? `${sayi(l.length)} firma bulundu.` : "İlk 8 firma. Aradığın yoksa adın devamını yaz.";
      if (hata) mesaj(hataEl, `Arama yapılamadı. ${hata}`);
    }
    const bulGec = gecikmeli(bul, 250);
    async function secildi(i) {
      const f = sonuc[i];
      if (!f || mesgul || dis.has(f.anahtar)) return;
      mesgul = true;
      bulGec.iptal(); istek++;
      const li = liste.children[i];
      li.setAttribute("aria-busy", "true");
      li.insertAdjacentHTML("beforeend", '<span class="donen" aria-hidden="true"></span>');
      if (icerden) geri();
      try { await sec?.(f); geri(); }
      catch (e) {
        if (kap()) mesaj(hataEl, e.message); else tost(e.message, true);
        li.removeAttribute("aria-busy"); $(".donen", li)?.remove();
      } finally { mesgul = false; }
    }
    ara.addEventListener("input", bulGec);
    ara.addEventListener("keydown", e => {
      const n = sonuc.length;
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && n) { e.preventDefault(); isaretle(aktif < 0 ? (e.key === "ArrowDown" ? 0 : n - 1) : (aktif + (e.key === "ArrowDown" ? 1 : -1) + n) % n); }
      else if (e.key === "Enter") { e.preventDefault(); if (ara.value.trim() === sonucQ) secildi(aktif); else { bulGec.iptal(); bul(); } }
    });
    liste.addEventListener("mousedown", e => e.preventDefault());   // odak arama kutusunda kalsın
    liste.addEventListener("click", e => { const li = e.target.closest("[data-sp-secim]"); if (li) secildi(Number(li.dataset.spSecim)); });
    $("[data-sp-sec-vazgec]", k).onclick = geri;
    ara.focus();
  }

  // ---------------- bildirimler, zil, canlı akış ----------------
  function okunmamis() { return D.okunmamis; }
  function zilSayiYaz() {
    const el = $("#zil-sayi"); if (!el) return;
    const n = (ZIL?.yeni?.length || 0) + D.okunmamis;
    el.textContent = n ? (n > 99 ? "99+" : String(n)) : "";
    $("#zil-dug")?.setAttribute("aria-label", n ? `Bildirimler: ${n} okunmamış bildirim var` : "Bildirimler: okunmamış bildirim yok");
  }
  function zilBolumEkle(menu) {
    if (!menu) return;
    menu.querySelector(".sp-p-zil")?.remove();
    const l = D.bildirimler.slice(0, 5);
    const b = document.createElement("div");
    b.className = "sp-p-zil";
    b.innerHTML = `<div class="mb sp-p-zil-bas"><span>Sipariş</span>${D.okunmamis ? `<span class="cip kirmizi">${sayi(D.okunmamis)} yeni</span>` : ""}</div>
      ${l.map(x => `<button class="bildirim${x.okundu ? "" : " sp-p-okunmamis"}" data-git="${esc(bildirimLink(x))}"><i class="${x.okundu ? "sp-p-okundu" : ""}"></i><span><b>${esc(x.baslik)}</b>${x.okundu ? "" : '<span class="sr">, okunmadı</span>'}<br><span class="kucuk">${x.metin ? esc(x.metin) + " · " : ""}${esc(S.zaman(x.olusturma))}</span></span></button>`).join("")
        || '<p class="kucuk sp-p-zil-bos">Sipariş bildirimi yok.</p>'}
      <a href="#projeler">${ik("proje")} Projelere git</a><hr>`;
    b.addEventListener("click", e => { const t = e.target.closest("[data-git]"); if (t && location.hash === t.dataset.git) gorunumHaber("git", {}); });
    menu.prepend(b);
    okunduIsaretle();
  }
  async function okunduIsaretle() {
    if (!D.okunmamis && D.bildirimler.every(x => x.okundu)) return;
    const son = D.sonId;
    D.bildirimler.forEach(x => { if (x.id <= son) x.okundu = true; });
    D.okunmamis = 0; zilSayiYaz();
    try { const r = await post("/api/panel/sp-bildirimler/okundu", { son_id: son }); D.okunmamis = r.okunmamis || 0; zilSayiYaz(); } catch {}
  }
  async function bildirimYukle() {
    try {
      const r = await api("/api/panel/sp-bildirimler?sonra=0");
      D.bildirimler = (r.bildirimler || []).slice().sort((a, b) => b.id - a.id);
      D.okunmamis = r.okunmamis || 0;
      D.sonId = Math.max(D.sonId, r.son_id || 0, D.bildirimler[0]?.id || 0);
      zilSayiYaz();
    } catch {}
  }
  async function ozetYukle() {
    try {
      const o = await api("/api/panel/sp-ozet");
      const yaz = (id, n, ne) => { const r = $(id); if (r) { r.textContent = n ? (n > 99 ? "99+" : String(n)) : ""; r.title = n ? `${n} ${ne}` : ""; } };
      yaz("#say-projeler", o.yeni, "yeni proje");
      yaz("#say-uretim", o.uretim_kirmizi, "iş gecikti");
      if (typeof o.okunmamis_bildirim === "number") { D.okunmamis = o.okunmamis_bildirim; zilSayiYaz(); }
    } catch {}
  }
  const ozetGecikmeli = gecikmeli(ozetYukle, 1000);
  function git(l) { l = projeLink(l); if (location.hash === l) gorunumHaber("git", {}); else location.hash = l; }
  // Canlı olaylar önce kayıtlı dinleyicilere (üretim, kapasite, açık pencereler), sonra projeler görünümüne gider.
  const DINLEYEN = new Set();
  function dinle(fn) { DINLEYEN.add(fn); return () => { DINLEYEN.delete(fn); }; }
  function gorunumHaber(tur, veri) {
    for (const fn of [...DINLEYEN]) { try { fn(tur, veri || {}); } catch (e) { console.error(e); } }
    const v = D.gorunum;
    if (!v) return;
    if (!v.sec.isConnected) { D.gorunum = null; return; }
    v.haber(tur, veri || {});
  }
  function bildirimAl(b) {
    if (!b || !b.id || D.bildirimler.some(x => x.id === b.id)) return;
    D.bildirimler.unshift(b);
    D.bildirimler.sort((a, c) => c.id - a.id);
    if (D.bildirimler.length > 40) D.bildirimler.length = 40;
    D.sonId = Math.max(D.sonId, b.id);
    if (!b.okundu) D.okunmamis++;
    zilSayiYaz();
    const menu = $("#zil-menu");
    if (menu?.classList.contains("acik")) zilBolumEkle(menu);
    S.bildirimGeldi(b, { git: l => git(l || bildirimLink(b)) });
    ozetGecikmeli();
    gorunumHaber("bildirim", b);
  }
  function akisOlay(tur, veri) {
    if (tur === "bildirim") { bildirimAl(veri); return; }
    if (tur === "yenile" || tur === "ai") { ozetGecikmeli(); gorunumHaber(tur, veri); }
  }
  function baslat() {
    if (D.akis) return;
    D.akis = true;
    ozetYukle();
    bildirimYukle().then(() => {
      D.akis = S.akis("/api/panel/sp-akis", {
        son: D.sonId,
        olay: akisOlay,
        yeniden: () => { bildirimYukle(); ozetGecikmeli(); gorunumHaber("yeniden", {}); },
        yokla: async sonId => {
          const r = await api("/api/panel/sp-bildirimler?sonra=" + (Number(sonId) || 0));
          return (r.bildirimler || []).slice().sort((a, b) => a.id - b.id);
        },
      });
    });
  }

  // ---------------- liste ----------------
  async function portalKopyala() {
    let u = D.portalUrl || "";
    if (!u && BEN?.admin) { try { u = D.portalUrl = (await api("/api/panel/sp-ayar")).portal_url || ""; } catch {} }
    const a = portalAdres(u);
    await kopyala(a);
    tost("Portal adresi kopyalandı: " + a);
  }
  function satirHtml(r, i, yeni, giris) {
    const s = r.sahip || {}, l = `#projeler?id=${encodeURIComponent(r.id)}`;
    const kisi = s.unvan && s.ad && s.ad !== s.unvan ? s.ad : "";
    const karsi = r.davet_sayisi
      ? `${S.cubuk({ miktar: 1, atanan: Math.max(0, Math.min(1, Number(r.karsilanma) || 0)), anahtar: "sp-l-" + r.id }, { mini: true })}<small>${sayi(r.kabul_sayisi)}/${sayi(r.davet_sayisi)} firma</small>`
      : '<small class="sp-p-soluk">Davet yok</small>';
    const yakin = r.en_yakin?.tarih ? S.tarihCip(r.en_yakin.tarih, r.en_yakin.tur === "cevap" ? "Cevap" : "Bitiş") : "";
    return `<a class="sp-p-satir${giris ? " gir" : ""}${yeni ? " sp-p-yeni" : ""}" style="--i:${Math.min(i, 14)}" href="${l}" data-git="${l}" data-sp-satir="${esc(r.id)}">
      <span class="sp-p-s-kod">${esc(r.kod)}</span>
      <span class="sp-p-s-ana"><b>${esc(r.baslik)}</b><small>${esc(r.kalem_ozet || "Kalem yok")}</small></span>
      <span class="sp-p-s-musteri">${s.tur === "firma" ? '<span class="cip mavi">Firma</span>' : ""}<span>${esc(s.unvan || s.ad || "–")}</span>${kisi ? `<small>${esc(kisi)}</small>` : ""}</span>
      <span class="sp-p-s-durum">${S.durumCip(r.durum)}${r.ai_durum === "calisiyor" ? '<span class="cip mavi"><span class="donen"></span>AI</span>' : ""}</span>
      <span class="sp-p-s-karsi">${karsi}</span>
      <span class="sp-p-s-tarih">${yakin}</span>
      <span class="sp-p-s-son">${r.okunmamis ? `<span class="say kirmizi" title="${sayi(r.okunmamis)} okunmamış mesaj"><span class="sr">Okunmamış mesaj: </span>${sayi(r.okunmamis)}</span>` : ""}<time>${esc(S.zaman(r.guncelleme || r.olusturma))}</time></span>
    </a>`;
  }

  async function liste(sec, p) {
    let durum = SUZGEC.some(([k]) => k === p.durum) ? p.durum : "aktif";
    let q = String(p.q || "").trim().slice(0, 100), gorulen = null, istek = 0, kapali = false;
    sec.innerHTML = `<div class="bas"><div><h1>Projeler</h1><p>Müşteri talepleri, konsorsiyumlar ve teklifler</p></div>
      <div class="bas-dug sp-p-bas-dug">${S.ses.dugme()}${S.masaustu.dugme()}${BEN?.admin ? `<button class="dug" type="button" data-sp-ayar>${ik("ayar")} Ayarlar</button>` : ""}</div></div>
      <div class="kart sp-p-liste-kart">
        <div class="sp-p-suzgec">
          <div class="f-cipler" role="group" aria-label="Duruma göre süz">${SUZGEC.map(([k, ad]) => `<button type="button" class="f-cip${k === durum ? " on" : ""}" aria-pressed="${k === durum}" data-sp-durum="${k}">${ad}<em data-sp-sayac="${k}"></em></button>`).join("")}</div>
          <div class="ara-kutu sp-p-ara">${ik("ara")}<input class="g" type="search" maxlength="100" placeholder="Kod, başlık ya da müşteri ara" aria-label="Projelerde ara" value="${esc(q)}" data-sp-ara></div>
        </div>
        <div class="sp-p-liste" aria-busy="true">${S.iskelet(5)}</div>
      </div>`;
    const kap = $(".sp-p-liste", sec), ara = $("[data-sp-ara]", sec);
    const hashGuncelle = () => {
      const h = {};
      if (durum !== "aktif") h.durum = durum;
      if (q) h.q = q;
      hashYaz("projeler", h);
      D.sonListe = "#projeler" + (Object.keys(h).length ? "?" + new URLSearchParams(h) : "");
    };
    const bosHtml = () => `<div class="sp-p-bos">${S.bos(q ? "Aramaya uyan proje yok" : durum === "aktif" ? "Şu an aktif proje yok" : "Bu durumda proje yok",
      q || durum !== "aktif" ? "Aramayı değiştir ya da süzgeci kaldır." : "Müşteriler taleplerini portaldan gönderir; yeni talep gelince burada görünür ve bildirim alırsın.", "proje")}
      <div class="sp-p-orta">${q || durum !== "aktif" ? '<button class="dug" type="button" data-sp-temizle>Süzgeci kaldır</button>' : ""}<button class="dug" type="button" data-sp-portal-kopyala>${ik("kopyala")} Portal adresini kopyala</button></div></div>`;
    async function yukle(canli = false) {
      const n = ++istek;
      kap.setAttribute("aria-busy", "true");
      let r;
      try { r = await api(`/api/panel/projeler?durum=${encodeURIComponent(durum)}&q=${encodeURIComponent(q)}`); }
      catch (e) {
        if (n !== istek || kapali) return;
        kap.removeAttribute("aria-busy");
        if (!canli) kap.innerHTML = `${bosDurum("Projeler alınamadı.", e.message)}<div class="sp-p-orta"><button class="dug" type="button" data-sp-tekrar>${ik("yenile")} Tekrar dene</button></div>`;
        return;
      }
      if (n !== istek || kapali) return;
      kap.removeAttribute("aria-busy");
      const sayac = r.sayac || {}, l = r.projeler || [];
      $$("[data-sp-sayac]", sec).forEach(e => { const v = sayac[e.dataset.spSayac]; e.textContent = v ? sayi(v) : ""; });
      const yeniler = canli && gorulen ? new Set(l.filter(x => !gorulen.has(x.id)).map(x => x.id)) : new Set();
      gorulen = new Set(l.map(x => x.id));
      odakKoru(kap, () => {
        kap.innerHTML = l.length
          ? `<div class="sp-p-satir sp-p-satir-bas" aria-hidden="true"><span>Kod</span><span>Proje</span><span>Müşteri</span><span>Durum</span><span>Karşılanma</span><span>Tarih</span><span></span></div>${l.map((x, i) => satirHtml(x, i, yeniler.has(x.id), !canli)).join("")}`
          : bosHtml();
      });
      S.canlandir(kap);
    }
    const araGec = gecikmeli(() => { const y = ara.value.trim().slice(0, 100); if (y === q) return; q = y; hashGuncelle(); yukle(); }, 300);
    const canliYukle = gecikmeli(() => yukle(true), 800);
    const durumSec = k => {
      durum = k;
      $$("[data-sp-durum]", sec).forEach(b => { const on = b.dataset.spDurum === k; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
      hashGuncelle(); yukle();
    };
    sec.addEventListener("click", e => {
      const t = e.target;
      const d = t.closest("[data-sp-durum]"); if (d) { durumSec(d.dataset.spDurum); return; }
      if (t.closest("[data-sp-tekrar]")) { kap.innerHTML = S.iskelet(5); yukle(); return; }
      if (t.closest("[data-sp-portal-kopyala]")) { portalKopyala(); return; }
      if (t.closest("[data-sp-ayar]")) { ayarAc(); return; }
      if (t.closest("[data-sp-temizle]")) { q = ""; ara.value = ""; durumSec("aktif"); }
    });
    ara.addEventListener("input", araGec);
    ara.addEventListener("keydown", e => { if (e.key === "Escape" && ara.value) { e.preventDefault(); ara.value = ""; araGec(); } });
    hashGuncelle();
    const gor = { sec, haber: tur => { if (tur === "git") yukle(true); else canliYukle(); } };
    const temizle = () => { kapali = true; araGec.iptal(); canliYukle.iptal(); if (D.gorunum === gor) D.gorunum = null; };
    D.gorunum = gor;
    await yukle();
    if (!sec.isConnected) { temizle(); return () => {}; }
    return temizle;
  }

  // ---------------- detay: çatı ----------------
  const ADIM_AD = [["talep", "Talep"], ["inceleme", "İnceleme"], ["firmalar", "Firmalar"], ["teklif", "Teklif"], ["uretim", "Üretim"], ["tamam", "Tamamlandı"]];
  const ADIM_SIRA = { taslak: 0, yeni: 1, incelemede: 1, firmalara_soruldu: 2, teklif_musteride: 3, uretimde: 4, tamamlandi: 6 };
  const SEKME_FORM = { inceleme: "kalem", konsorsiyum: "atama", teklif: "teklif" };
  const CIZ = {};
  const renkNo = sira => (((Number(sira) || 1) - 1) % 6 + 6) % 6;
  // "1.000" bin demektir. Kutuya koyduğumuz 1,125 gibi sayılar karışmasın diye girdi() sonuna 0 ekler.
  const sayiOku = v => {
    if (typeof v === "number") return Number.isFinite(v) ? v : 0;
    let s = String(v ?? "").trim();
    if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    const n = Number(s);
    return Number.isFinite(n) ? n : 0;
  };
  const girdi = v => typeof v === "number" && /^\d{1,3}\.\d{3}$/.test(String(v)) ? `${v}0` : String(v ?? "");
  const pb = g => g.P.para_birimi || "TRY";
  const pbAd = b => ({ TRY: "TL", USD: "dolar", EUR: "euro" }[b] || b);

  function adimListe(P) {
    let su = ADIM_SIRA[P.durum], dur = -1;
    if (su === undefined) {
      dur = P.teklif?.karar === "onay" ? 4 : P.durum === "musteri_reddetti" || P.teklif?.tarih ? 3 : (P.davetler || []).length ? 2 : 1;
      su = dur;
    }
    const tarih = { talep: P.gonderim || P.olusturma, teklif: P.teklif?.tarih, uretim: P.teklif?.karar === "onay" ? P.teklif.karar_tarih : null };
    return ADIM_AD.map(([k, ad], i) => ({ anahtar: k, ad, durum: i === dur ? "iptal" : i < su ? "tamam" : i === su ? "simdi" : "bekliyor", tarih: tarih[k] || null }));
  }
  function eylemlerHtml(P) {
    const iz = P.izin || {}, davetVar = (P.davetler || []).some(d => d.durum !== "geri_alindi");
    let ana = "";
    if (iz.teklif && P.teklif?.tam) ana = `<button class="dug ana" type="button" data-sp-sekme-ac="teklif">${ik("para")} Teklifi hazırla</button>`;
    else if (iz.atama && kabulDavetler({ P }).length) ana = `<button class="dug ana" type="button" data-sp-sekme-ac="konsorsiyum">${ik("anlasma")} İşi firmalara dağıt</button>${iz.teklif ? `<button class="dug" type="button" data-sp-sekme-ac="teklif">${ik("para")} Bu kadarıyla teklif hazırla</button>` : ""}`;
    else if (iz.incele && !davetVar && P.ai?.durum !== "hazir") ana = `<button class="dug ana" type="button" data-sp-eylem="incele">${ik("parilti")} İncele</button>`;
    else if (iz.davet && !davetVar) ana = `<button class="dug ana" type="button" data-sp-eylem="konsorsiyum">${ik("anlasma")} Konsorsiyum oluştur</button>`;
    else if (iz.tamamla) ana = `<button class="dug ana" type="button" data-sp-eylem="tamamla">${ik("tik")} Projeyi tamamla</button>`;
    return ana
      + (iz.uretime_al ? `<button class="dug" type="button" data-sp-eylem="uretime_al">${ik("geri")} Yeniden üretime al</button>` : "")
      + (iz.yeniden ? `<button class="dug" type="button" data-sp-eylem="yeniden">${ik("gecmis")} Teklifi yeniden hazırla</button>` : "")
      + (iz.reddet ? '<button class="dug hayalet" type="button" data-sp-eylem="reddet">Reddet</button>' : "")
      + (iz.iptal ? '<button class="dug hayalet sp-p-tehlike" type="button" data-sp-eylem="iptal">İptal et</button>' : "");
  }
  // Müşteriye giden teklif işin tamamını karşılamıyorsa: ne istendi, ne verildi, ne eksik ve eksik için ne yapılır.
  function eksikHtml(P) {
    const t = P.teklif || {}, l = t.kapsam || [], k = P.kalan_proje;
    const kaynak = P.kaynak ? `<p class="sp-p-not">${ik("proje")}<span>Bu proje <a class="sp-p-link" href="#projeler?id=${Number(P.kaynak.id)}">${esc(P.kaynak.kod)} ${esc(P.kaynak.baslik)}</a> siparişinden kalan miktar için açıldı.</span></p>` : "";
    if (!TEKLIF_GITTI.includes(P.durum) || !l.some(x => x.eksik > 0)) return kaynak;
    const istek = t.karar !== "onay" ? "Müşteri teklifi onaylarken kalan miktarı isteyip istemediğini de seçecek."
      : t.kalan_istek === 1 ? "Müşteri kalan miktar için de teklif istiyor." : t.kalan_istek === 0 ? "Müşteri kalan miktarı istemedi." : "Müşteri kalan miktar için bir şey söylemedi.";
    const eylem = k ? `<a class="dug" href="#projeler?id=${Number(k.id)}">${ik("proje")} Kalan miktarın projesini aç (${esc(k.kod)})</a>`
      : P.izin?.kalan ? `<button class="dug${t.kalan_istek === 0 ? "" : " ana"}" type="button" data-sp-eylem="kalan">${ik("arti")} Kalan ${esc(S.eksikYazi(l).slice(0, 80))} için yeniden teklif topla</button>` : "";
    return `${kaynak}<section class="sp-p-eksik" aria-label="Eksik kalan miktar"><div class="sp-p-eksik-bas">${ik("uyari")}<div><b>Bu teklif istenenin tamamını karşılamıyor</b><span>${istek}</span></div></div>${S.kapsam(l, { ad2: "Teklifte var" })}${eylem ? `<div class="sp-p-dugler">${eylem}</div>` : ""}</section>`;
  }
  function basCiz(g) {
    const P = g.P, s = P.sahip || {}, el = $(".sp-p-bas", g.sec);
    const cevapSon = P.durum === "firmalara_soruldu" ? (P.davetler || []).filter(d => d.durum === "bekliyor" && d.cevap_son).map(d => d.cevap_son).sort()[0] : "";
    const bitis = !P.bitis ? "" : AKTIF.includes(P.durum) ? S.tarihCip(P.bitis, "Bitiş") : `<span class="cip">${ik("takvim")} Bitiş ${esc(S.tarih(P.bitis))}</span>`;
    odakKoru(el, () => {
      el.innerHTML = `<div class="sp-p-bas-ust"><span class="sp-p-kod">${esc(P.kod)}</span>${S.durumCip(P.durum)}${P.ai?.durum === "calisiyor" ? '<span class="cip mavi"><span class="donen"></span>AI inceliyor</span>' : ""}</div>
        <h1 class="sp-p-h1">${esc(P.baslik)}</h1>
        <div class="sp-p-bas-alt"><span class="sp-p-sahip">${ik(s.tur === "firma" ? "fabrika" : "bina")}<span>${esc(s.unvan || s.ad || "–")}</span>${s.tur === "firma" ? '<span class="cip mavi">Firma</span>' : ""}${s.unvan && s.ad && s.ad !== s.unvan ? `<small>${esc(s.ad)}</small>` : ""}</span>${cevapSon ? S.tarihCip(cevapSon, "Cevap") : ""}${bitis}</div>
        <div class="sp-p-adim-tam">${S.adimlar(adimListe(P))}</div><div class="sp-p-adim-mini">${S.adimlar(adimListe(P), { mini: true })}</div>
        ${eksikHtml(P)}
        <div class="sp-p-eylem">${eylemlerHtml(P)}</div>`;
    });
    S.canlandir(el);
  }
  function sekmeCiz(g) {
    const kap = $(".sp-p-sekmeler", g.sec);
    const msj = (g.P.kanallar || []).reduce((t, k) => t + (Number(k.okunmamis) || 0), 0);
    odakKoru(kap, () => {
      kap.innerHTML = sekmeler(g).map(([k, ad]) => {
        const on = k === g.sekme;
        return `<button type="button" role="tab" id="sp-p-t-${k}" aria-controls="sp-p-panel" aria-selected="${on}" tabindex="${on ? 0 : -1}"${on ? ' class="on"' : ""} data-sp-sekme="${k}">${ad}${k === "mesajlar" && msj ? `<span class="say kirmizi"><span class="sr">, okunmamış </span>${sayi(msj)}</span>` : ""}</button>`;
      }).join("") + '<span class="sp-p-cizgi" aria-hidden="true"></span>';
    });
    cizgiKoy(g);
  }
  function cizgiKoy(g) {
    requestAnimationFrame(() => {
      const kap = $(".sp-p-sekmeler", g.sec), b = kap && $("button.on", kap), c = kap && $(".sp-p-cizgi", kap);
      if (!b || !c) return;
      c.style.width = b.offsetWidth + "px"; c.style.transform = `translateX(${b.offsetLeft}px)`;
      // Altı sekme telefona sığmaz; açık olan hep görünür kalır.
      if (b.offsetLeft < kap.scrollLeft || b.offsetLeft + b.offsetWidth > kap.scrollLeft + kap.clientWidth) kap.scrollLeft = b.offsetLeft - 14;
    });
  }
  const detayHash = g => hashYaz("projeler", { id: g.id, s: g.sekme, ...(g.sekme === "mesajlar" && g.kanal ? { k: g.kanal } : {}) });
  function sekmeGec(g, k, odak = false) {
    if (!sekmeVar(g, k)) return;
    g.sekme = k;
    detayHash(g);
    $$(".sp-p-sekmeler [data-sp-sekme]", g.sec).forEach(b => { const on = b.dataset.spSekme === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
    cizgiKoy(g);
    panelCiz(g);
    if (odak) $(`#sp-p-t-${k}`, g.sec)?.focus();
  }
  function panelCiz(g) {
    const pan = $(".sp-p-panel", g.sec);
    if (g.sohbet && g.sekme !== "mesajlar") { g.sohbet.kapat(); g.sohbet = null; }
    if (g.sekme !== "uretim") uretimKapat(g);
    pan.setAttribute("aria-labelledby", "sp-p-t-" + g.sekme);
    $(".sp-p-pil", g.sec).hidden = true;
    odakKoru(pan, () => CIZ[g.sekme](g, pan));
    S.canlandir(pan);
    aiYoklaKur(g);
  }
  // Durum değişince açık sekme kalkmış olabilir (üretimdeki proje iptal edilirse).
  function sekmeDogrula(g) { if (!sekmeVar(g, g.sekme)) { g.sekme = "ozet"; detayHash(g); } }
  // Üretim sekmesi kendini yeniler; yeniden çizmek açık bölümleri ve yazılanları silerdi.
  const uretimAcik = g => g.sekme === "uretim" && Boolean(g.uretim);
  function tumunuCiz(g) { sekmeDogrula(g); basCiz(g); sekmeCiz(g); if (uretimAcik(g)) g.uretim.yenile(); else panelCiz(g); }
  function aiYoklaKur(g) {
    clearTimeout(g.aiZam);
    if (!g.kapali && g.P?.ai?.durum === "calisiyor") g.aiZam = setTimeout(() => yenile(g), 3000);
  }
  async function yenile(g, { zorla = false } = {}) {
    if (!g.sec.isConnected) { g.kapali = true; clearTimeout(g.aiZam); g.sohbet?.kapat(); uretimKapat(g); }
    if (g.kapali) return;
    if (g.yukleniyor) { g.tekrar = true; return; }
    g.yukleniyor = true;
    try {
      const Y = await api(pyol(g.id));
      if (g.kapali) return;
      g.P = Y;
      sekmeDogrula(g); basCiz(g); sekmeCiz(g);
      const form = SEKME_FORM[g.sekme];
      if (g.sekme === "mesajlar") { kanalCiz(g); if (g.sohbet) g.sohbet.yenile(); else panelCiz(g); }
      else if (uretimAcik(g)) g.uretim.yenile();
      else if (!zorla && g.sekme==="odeme" && $("[data-ek-odeme-form][data-degisti]",g.sec)) $(".sp-p-pil",g.sec).hidden=false;
      else if (!zorla && form && g.tk[form]) {
        if (g.sekme === "inceleme") { const a = $("[data-sp-ai]", g.sec); if (a) { odakKoru(a, () => aiCiz(g, a)); S.canlandir(a); } }
        $(".sp-p-pil", g.sec).hidden = false;
      } else panelCiz(g);
    } catch (e) {
      if (zorla && !g.kapali) tost(e.message, true);
    } finally {
      g.yukleniyor = false;
      if (g.tekrar && !g.kapali) { g.tekrar = false; yenile(g, { zorla }); } else aiYoklaKur(g);
    }
  }

  async function detay(sec, p) {
    const id = Number(p.id);
    if (!Number.isInteger(id) || id <= 0) { location.hash = "#projeler"; return () => {}; }
    const g = {
      id, sec, pay: p.pay, P: null, sohbet: null, uretim: null, aiZam: 0, kapali: false, yukleniyor: false, tekrar: false,
      sekme: "ozet", kanal: String(p.k || ""),
      tk: D.taslak[id] || (D.taslak[id] = {}),
    };
    sec.innerHTML = `<div class="sp-p-detay">${S.iskelet(4)}</div>`;
    g.P = await api(pyol(id));
    if (!sec.isConnected) return () => {};
    g.sekme = sekmeVar(g, p.s) ? p.s : !p.s && g.P.durum === "uretimde" ? "uretim" : "ozet";
    sec.innerHTML = `<div class="sp-p-detay">
      <div class="sp-p-ust"><a class="dug hayalet kucuk" href="${esc(D.sonListe)}">${ik("geri")} Projeler</a><div class="sp-p-bas-dug">${S.ses.dugme()}${S.masaustu.dugme()}</div></div>
      <header class="kart sp-p-bas" data-sp-anahtar="sp-p-${id}"></header>
      <div class="sp-p-pil" role="status" hidden><span>${ik("bilgi")} Yeni değişiklikler var</span><button type="button" class="dug kucuk" data-sp-pil>${ik("yenile")} Yenile</button></div>
      <div class="sp-p-sekmeler" role="tablist" aria-label="Proje bölümleri"></div>
      <section class="sp-p-panel" id="sp-p-panel" role="tabpanel" tabindex="-1"></section>
    </div>`;
    tumunuCiz(g);
    detayHash(g);
    const yenileGec = gecikmeli(() => yenile(g), 400);
    const kos = () => cizgiKoy(g);
    sec.addEventListener("click", e => detayTik(g, e));
    sec.addEventListener("input", e => detayGirdi(g, e));
    sec.addEventListener("change", e => detayDegisim(g, e));
    sec.addEventListener("submit", e => detaySunum(g, e));
    sec.addEventListener("keydown", e => sekmeTus(g, e));
    window.addEventListener("resize", kos);
    const gor = {
      sec,
      haber(tur, v) {
        if (tur === "git") { yenile(g, { zorla: true }); return; }
        // Kapasite olayında proje yok; davet kartlarındaki doluluk yine de değişmiş olabilir.
        if (tur === "yeniden" || Number(v?.proje_id) === id || (v?.neden === "kapasite" && g.sekme === "konsorsiyum")) yenileGec();
      },
    };
    D.gorunum = gor;
    return () => {
      g.kapali = true;
      clearTimeout(g.aiZam); yenileGec.iptal();
      g.sohbet?.kapat(); g.sohbet = null;
      uretimKapat(g);
      window.removeEventListener("resize", kos);
      if (D.gorunum === gor) D.gorunum = null;
    };
  }
  function sekmeTus(g, e) {
    const b = e.target.closest?.(".sp-p-sekmeler [data-sp-sekme]");
    if (!b) return;
    const l = sekmeler(g).map(([k]) => k), i = l.indexOf(b.dataset.spSekme);
    const yeni = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: l.length - 1 }[e.key];
    if (yeni === undefined) return;
    e.preventDefault();
    sekmeGec(g, l[(yeni + l.length) % l.length], true);
  }

  // ---------------- detay: olaylar ----------------
  const azHareket = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  function detayTik(g, e) {
    const t = e.target, b = s => t.closest(s);
    let x;
    if ((x = b(".sp-p-sekmeler [data-sp-sekme]"))) return sekmeGec(g, x.dataset.spSekme);
    if ((x = b("[data-sp-sekme-ac]"))) return sekmeGec(g, x.dataset.spSekmeAc, true);
    if (b("[data-sp-pil]")) return panelCiz(g);
    if ((x = b("[data-sp-eylem]"))) return eylem(g, x.dataset.spEylem, x);
    if ((x = b("[data-sp-resim]"))) return resimAc(g, Number(x.dataset.spResim));
    if (b("[data-sp-soru-ekle]")) return soruEkle(g);
    if ((x = b("[data-sp-kanal]"))) return kanalSec(g, x.dataset.spKanal);
    if (b("[data-sp-kalem-ekle]")) return kalemEkle(g);
    if ((x = b("[data-sp-kalem-sil]"))) return kalemSil(g, Number(x.dataset.spKalemSil));
    if (b("[data-sp-kalem-vazgec]")) { delete g.tk.kalem; return kalemYeniden(g, "[data-sp-kalem-ekle]"); }
    if (b("[data-sp-ai-uygula]")) return aiKalemUygula(g);
    if ((x = b("[data-sp-cevap]"))) { const d = davetBul(g, x.dataset.spCevap); return d && cevapAc(g, d); }
    if ((x = b("[data-sp-sonra-kabul]"))) return sonraKabul(g, Number(x.dataset.spSonraKabul), x);
    if ((x = b("[data-sp-geri]"))) return davetGeri(g, Number(x.dataset.spGeri), x);
    if ((x = b("[data-sp-hesap-ac]"))) return firmaHesap({ anahtar: x.dataset.spHesapAc, ad: x.dataset.spAd });
    if ((x = b("[data-sp-mesaj-kanal]"))) { g.kanal = x.dataset.spMesajKanal; return sekmeGec(g, "mesajlar", true); }
    if ((x = b("[data-sp-oneri-dagilim]"))) return oneriDagilim(g, x);
    if ((x = b("[data-sp-atama-kaydet]"))) return atamaKaydet(g, x);
    if ((x = b("[data-sp-hepsi]"))) {
      const i = $$("[data-sp-atama]", g.sec).find(y => y.dataset.spAtama === x.dataset.spHepsi);
      if (i) { i.value = x.dataset.spEn; i.dispatchEvent(new Event("input", { bubbles: true })); i.focus(); }
      return;
    }
    if (b("[data-sp-atama-vazgec]")) { delete g.tk.atama; return panelCiz(g); }
    if (b("[data-sp-teklif-vazgec]")) { delete g.tk.teklif; panelCiz(g); }
  }
  function detayGirdi(g, e) {
    const f = e.target.closest?.("[data-sp-form]");
    if (!f) return;
    e.target.removeAttribute("aria-invalid");
    const tur = f.dataset.spForm;
    if (tur === "kalem") g.tk.kalem = kalemOku(f);
    else if (tur === "atama") { g.tk.atama = atamaOku(f); atamaOnizle(g); }
    else if (tur === "teklif") { g.tk.teklif = teklifOku(f); teklifFark(g); }
    $$("[data-sp-kirli]", f).forEach(x => { x.hidden = false; });
  }
  function detayDegisim(g, e) {
    const c = e.target.closest?.("[data-sp-firmaya]");
    if (c) dosyaFirmaya(g, c);
  }
  function detaySunum(g, e) {
    const f = e.target.closest?.("[data-sp-form]");
    if (!f) return;
    e.preventDefault();
    if (f.dataset.spForm === "kalem") kalemKaydet(g, f);
    else if (f.dataset.spForm === "teklif") teklifGonder(g, f);
    else if (f.dataset.spForm === "atama") { const d = $("[data-sp-atama-kaydet]", g.sec); if (d && !d.disabled) atamaKaydet(g, d); }
  }
  async function eylem(g, ad, dug) {
    if (ad === "konsorsiyum") { oneriAc(g); return; }
    if (ad === "incele") {
      await islem(dug, async () => {
        const r = await post(pyol(g.id, "/incele"));
        g.P.ai = r.ai || { ...g.P.ai, durum: "calisiyor", adim: "dosyalar" };
        if (g.sekme !== "inceleme") sekmeGec(g, "inceleme");
        await yenile(g, { zorla: true });
      }, { bekle: "Başlatılıyor" });
      return;
    }
    if (ad === "kalan") {
      const eksik = S.eksikYazi(g.P.teklif?.kapsam);
      if (!await S.onay({ baslik: "Kalan miktar yeniden teklife çıksın mı?", metin: `${eksik} için yeni bir proje açılır. Firmaları seçip yeniden fiyat toplarsın, müşteriye ikinci bir teklif gider. Süren üretim değişmez.`, evet: "Yeni proje aç" })) return;
      await islem(dug?.isConnected ? dug : null, async () => {
        const r = await post(pyol(g.id, "/kalan"));
        tost("Kalan miktar için yeni proje açıldı.");
        location.hash = `#projeler?id=${Number(r.yeni)}&s=konsorsiyum`;
      }, { bekle: "Açılıyor" });
      return;
    }
    let notu = "";
    if (ad === "reddet") {
      const r = await S.onay({ baslik: "Talep reddedilsin mi?", metin: "Yazdığın sebep müşteriye iletilir; davet edilen firmalara da haber verilir.", evet: "Reddet", tehlike: true,
        alan: { etiket: "Ret sebebi", zorunlu: true, enaz: 3, en: 500, yerTutucu: "Örn. Bu işi şu an karşılayabilecek firma bulunamadı." } });
      if (r === false) return;
      notu = r;
    } else if (ad === "iptal") {
      const r = await S.onay({ baslik: "Proje iptal edilsin mi?", metin: "Müşteriye ve davet edilen firmalara bildirim gider. İptal geri alınamaz.", evet: "İptal et", tehlike: true,
        alan: { etiket: "Açıklama", en: 1000, yerTutucu: "Müşteri bu notu görür" } });
      if (r === false) return;
      notu = r;
    } else if (ad === "tamamla") {
      if (!await S.onay({ baslik: "Proje tamamlandı olarak işaretlensin mi?", metin: "Müşteriye ve iş verilen firmalara bildirim gider. Teslim alınmamış gönderim varsa önce Üretim sekmesinden bak.", evet: "Projeyi tamamla" })) return;
    } else if (ad === "uretime_al") {
      if (!await S.onay({ baslik: "Proje yeniden üretime alınsın mı?", metin: "Teslimat ve üretim işaretleri yeniden açılır. Müşteriye ve iş verilen firmalara bildirim gider.", evet: "Üretime al" })) return;
    } else if (ad === "yeniden") {
      if (!await S.onay({ baslik: "Teklif yeniden hazırlansın mı?", metin: "Proje “Firmalara soruldu” aşamasına döner; firmaların cevapları ve iş dağılımı yeniden düzenlenebilir. Gönderilen teklif geçmişte kalır.", evet: "Yeniden hazırla" })) return;
    } else return;
    await islem(dug?.isConnected ? dug : null, async () => {
      g.P = await post(pyol(g.id, "/durum"), { islem: ad, notu });
      tumunuCiz(g);
      tost({ reddet: "Talep reddedildi.", iptal: "Proje iptal edildi.", tamamla: "Proje tamamlandı.", uretime_al: "Proje yeniden üretimde.", yeniden: "Proje yeniden firmalara açıldı." }[ad]);
      if (ad === "yeniden") sekmeGec(g, "konsorsiyum");
    });
  }
  function resimAc(g, id) {
    const f = (g.P.dosyalar || []).find(x => x.id === id);
    if (f) resim(dosyaYol(f), f.ad, `${S.boyut(f.boyut)} · ${g.P.kod}`);
  }
  async function dosyaFirmaya(g, c) {
    const id = Number(c.dataset.spFirmaya), acik = c.checked;
    c.disabled = true;
    try {
      const r = await post(`/api/panel/sp-dosya/${id}/firmaya`, { acik: acik ? 1 : 0 });
      const f = (g.P.dosyalar || []).find(x => x.id === id);
      if (f) f.firmaya_acik = r.dosya ? r.dosya.firmaya_acik : acik;
      tost(acik ? "Dosyayı davet edilen firmalar görebilir." : "Dosya firmalardan gizlendi.");
    } catch (h) { c.checked = !acik; tost(h.message, true); }
    finally { c.disabled = false; }
  }
  function soruEkle(g) {
    const l = g.P.ai?.sonuc?.musteriye_sorular || [];
    if (!l.length) return;
    g.tk.mesaj = `Merhaba, talebinizi inceledik. Teklif hazırlayabilmemiz için şu noktaları netleştirmemiz gerekiyor:\n${l.map((x, i) => `${i + 1}. ${x}`).join("\n")}`;
    g.kanal = "musteri";
    sekmeGec(g, "mesajlar");
  }

  // ---------------- sekme: özet ----------------
  function kalemTablo(l) {
    if (!l?.length) return '<p class="kucuk sp-p-yok">Kalem yok.</p>';
    return `<div class="tablo-kap"><table class="tablo sp-p-tablo"><thead><tr><th>#</th><th>Kalem</th><th class="sag">Miktar</th><th>Malzeme</th><th>Açıklama</th></tr></thead><tbody>${l.map((k, i) => `<tr><td class="kucuk">${i + 1}</td><td><b>${esc(k.ad)}</b>${k.tur && k.tur !== "urun" ? `<br>${S.turCip(k.tur)}` : ""}</td><td class="sag sp-p-sayi">${sayi(k.miktar)} ${esc(k.birim)}</td><td>${esc(k.malzeme || "–")}</td><td class="kucuk">${esc(k.aciklama || "")}</td></tr>`).join("")}</tbody></table></div>`;
  }
  function dosyaListe(P) {
    const l = P.dosyalar || [];
    if (!l.length) return '<p class="kucuk sp-p-yok">Dosya eklenmemiş.</p>';
    return `<ul class="sp-p-dosyalar">${l.map(f => {
      const u = esc(dosyaYol(f)), resim = f.gorsel || /^image\//.test(f.mime || "");
      return `<li class="sp-p-dosya">${resim
        ? `<button type="button" class="sp-p-onizle" data-sp-resim="${esc(f.id)}" tabindex="-1" aria-hidden="true"><img src="${u}" alt="" loading="lazy"></button>`
        : `<a class="sp-p-onizle" href="${u}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">${ik("pdf")}</a>`}
        <div class="sp-p-dosya-ad">${resim ? `<button type="button" class="sp-p-link" data-sp-resim="${esc(f.id)}">${esc(f.ad)}</button>` : `<a class="sp-p-link" href="${u}" target="_blank" rel="noopener">${esc(f.ad)}<span class="sr"> (yeni sekmede açılır)</span></a>`}<small>${esc(S.boyut(f.boyut))}</small></div>
        <label class="anahtar sp-p-firmaya"><input type="checkbox" data-sp-firmaya="${esc(f.id)}"${f.firmaya_acik ? " checked" : ""}> Firmalar görebilir</label></li>`;
    }).join("")}</ul>`;
  }
  function gecmisKart(P) {
    const l = P.gecmis || [], b = P.para_birimi || "TRY";
    if (!l.length) return "";
    return `<div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">${ik("gecmis")} Teklif geçmişi</h2></div><ol class="sp-p-gecmis">${l.map((t, i) => {
      const karar = t.karar === "onay" ? '<span class="cip yesil">Onaylandı</span>' : t.karar === "ret" ? '<span class="cip kirmizi">Reddedildi</span>'
        : i === 0 && P.durum === "teklif_musteride" ? '<span class="cip amber">Cevap bekleniyor</span>' : '<span class="cip">Karar verilmedi</span>';
      return `<li><div class="sp-p-gecmis-ust"><b>${esc(para(t.tutar, b))}</b>${karar}</div><small>${esc(S.tarihSaat(t.tarih))} · maliyet ${esc(para(t.maliyet, b))}${t.teslim ? ` · teslim ${esc(S.tarih(t.teslim))}` : ""}</small>${S.eksikYazi(t.kapsam) ? `<p>Teklifte eksik: ${esc(S.eksikYazi(t.kapsam))}</p>` : ""}${t.karar_not ? `<p>Müşteri notu: ${esc(t.karar_not)}</p>` : ""}${t.notu ? `<p>Teklif notu: ${esc(t.notu)}</p>` : ""}</li>`;
    }).join("")}</ol></div>`;
  }
  CIZ.ozet = (g, pan) => {
    const P = g.P, s = P.sahip || {}, b = pb(g), tel = String(s.telefon || "").replace(/[^\d+]/g, "");
    const bilgi = (ikon, et, v) => v ? `<div class="bilgi">${ik(ikon)}<div><small>${et}</small><span>${v}</span></div></div>` : "";
    pan.innerHTML = `<div class="izgara i-21 sp-p-ozet">
      <div class="sp-p-sutun">
        <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Açıklama</h2></div>
          <div class="sp-p-metin"${P.aciklama ? " data-icerik" : ""}>${P.aciklama ? satirlar(P.aciklama) : '<span class="kucuk">Açıklama yazılmamış.</span>'}</div>
          ${P.red_not ? `<div class="uyari amber">${ik("uyari")}<div><b>Ret notu</b><br>${satirlar(P.red_not)}</div></div>` : ""}</div>
        <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Kalemler <span class="sp-p-adet">${sayi((P.kalemler || []).length)}</span></h2>${P.izin?.kalem ? `<button class="dug kucuk hayalet" type="button" data-sp-sekme-ac="inceleme">${ik("duzenle")} Düzenle</button>` : ""}</div>${kalemTablo(P.kalemler)}</div>
        <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Dosyalar <span class="sp-p-adet">${sayi((P.dosyalar || []).length)}</span></h2></div>${dosyaListe(P)}</div>
      </div>
      <div class="sp-p-sutun">
        <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Müşteri</h2>${s.tur === "firma" ? '<span class="cip mavi">Firma</span>' : ""}</div>
          <div class="sp-p-bilgiler">${bilgi("bina", "Unvan", esc(s.unvan))}${bilgi("kullanici", "Ad soyad", esc(s.ad))}${bilgi("telefon", "Telefon", tel ? `<a href="tel:${esc(tel)}">${esc(s.telefon)}</a>` : "")}${bilgi("eposta", "E-posta", s.eposta ? `<a href="mailto:${esc(s.eposta)}">${esc(s.eposta)}</a>` : "")}${bilgi("konum", "Adres", esc(s.adres))}${bilgi("belge", "Vergi no", esc(s.vergi_no))}${P.teslim_adres ? bilgi("konum", "Teslimat adresi", `<b>${esc(P.teslim_adres)}</b>`) : ""}</div>${s.tur === "musteri" && BEN?.admin ? `<div class="sp-p-dugler" style="margin-top:8px"><button class="dug kucuk" type="button" data-ek-sifirla="${esc(s.id)}">${ik("anahtar")} Müşteri şifresini sıfırla</button></div>` : ""}</div>
        <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Bütçe ve tarihler</h2></div>
          <dl class="sp-p-dl">
            <dt>Bütçe</dt><dd>${P.butce ? `<b>${esc(para(P.butce, b))}</b>` : "Belirtilmemiş"}<small class="sp-p-gizli">${ik("kilit")} Firmalara gösterilmez</small></dd>
            <dt>Başlangıç</dt><dd>${esc(S.tarih(P.baslangic))}</dd>
            <dt>Bitiş</dt><dd>${P.bitis ? `${esc(S.tarih(P.bitis))} ${AKTIF.includes(P.durum) ? S.tarihCip(P.bitis) : ""}` : "–"}</dd>
            <dt>Talep</dt><dd>${esc(S.tarihSaat(P.gonderim || P.olusturma))}</dd>
            <dt>Son değişiklik</dt><dd>${esc(S.zaman(P.guncelleme))}</dd>
            ${window.SPKAL?.ozet(P.kalite) ? `<dt>Kalite istekleri</dt><dd>${esc(SPKAL.ozet(P.kalite))}${P.kalite.notu ? `<small>${esc(P.kalite.notu)}</small>` : ""}</dd>` : ""}
          </dl></div>
        ${gecmisKart(P)}
        ${URETIMLI.includes(P.durum) && window.SPEK ? `<button class="dug" data-sp-sekme-ac="odeme">${ik("para")} Ödemeleri yönet</button>` : ""}
      </div></div>`;

  };

  // ---------------- sekme: üretim ----------------
  // İçini panel-uretim.js çizer ve yeniler; burada yalnız açılır ve kapanır.
  function uretimKapat(g) {
    const u = g.uretim;
    g.uretim = null;
    try { u?.kapat(); } catch (e) { console.error(e); }
  }
  CIZ.odeme = (g, pan) => {
    pan.innerHTML = `<section class="kart finans" data-ek-odeme="${esc(g.id)}">${S.iskelet(4)}</section>`;
    window.SPEK.odemeKart(pan.firstElementChild);
  };
  CIZ.uretim = (g, pan) => {
    uretimKapat(g);
    pan.innerHTML = '<div class="sp-p-uretim"></div>';
    try { g.uretim = window.SPU.sekme(pan.firstElementChild, g.id, { secilen: g.pay, projeYenile: () => yenile(g) }); g.pay = null; }
    catch (e) {
      console.error(e);
      pan.innerHTML = `<div class="kart">${S.bos("Üretim bölümü yüklenemedi", "Sayfayı yenile. Sorun sürerse sistem yöneticine haber ver.", "uyari")}</div>`;
    }
  };

  // ---------------- sekme: inceleme ----------------
  const kalemImza = l => JSON.stringify((l || []).map(k => [trKucuk(k.ad).trim(), Number(k.miktar) || 0, trKucuk(k.birim || "adet").trim()]));
  const aiFarkli = P => (P.ai?.sonuc?.kalemler || []).length > 0 && kalemImza(P.ai.sonuc.kalemler) !== kalemImza(P.kalemler);
  const cipler = (l, sinif = "") => (l || []).length ? `<div class="cipler">${l.map(x => `<span class="cip${sinif ? " " + sinif : ""}">${esc(x)}</span>`).join("")}</div>` : '<span class="kucuk">–</span>';
  CIZ.inceleme = (g, pan) => {
    pan.innerHTML = '<div class="sp-p-inceleme"><div data-sp-ai></div><div class="kart" data-sp-kalem></div></div>';
    aiCiz(g, $("[data-sp-ai]", pan));
    kalemCiz(g, $("[data-sp-kalem]", pan));
  };
  function aiCiz(g, el) {
    const P = g.P, ai = P.ai || {}, iz = P.izin || {};
    if (ai.durum === "calisiyor") {
      const i = Math.max(0, AI_ADIM.findIndex(([k]) => k === ai.adim));
      el.innerHTML = `<div class="kart sp-p-ai-is"><div class="kart-bas"><h2 class="sp-p-h2">${ik("parilti")} İnceleniyor</h2><span class="donen" aria-hidden="true"></span></div>
        ${S.adimlar(AI_ADIM.map(([k, ad], j) => ({ anahtar: k, ad, durum: j < i ? "tamam" : j === i ? "simdi" : "bekliyor" })))}
        <p class="kucuk" role="status">${esc(AI_ADIM[i][1])}… Sayfadan ayrılabilirsin; bitince bildirim gelir.</p></div>`;
    } else if (ai.durum === "hata") {
      el.innerHTML = `<div class="kart"><div class="uyari amber">${ik("uyari")}<div><b>İnceleme tamamlanamadı</b><br>${esc(ai.hata || "Yapay zekâ şu an cevap vermiyor.")}</div></div>
        <div class="sp-p-dugler">${iz.incele ? `<button class="dug ana" type="button" data-sp-eylem="incele">${ik("yenile")} Tekrar dene</button>` : ""}${iz.davet ? `<button class="dug" type="button" data-sp-eylem="konsorsiyum">${ik("liste")} Kural taramasıyla öner</button>` : ""}</div></div>`;
    } else if (ai.durum === "hazir") el.innerHTML = aiSonucHtml(g);
    else el.innerHTML = `<div class="kart">${S.bos("Henüz incelenmedi", "Yapay zekâ açıklamayı ve dosyaları okur; kalemleri, gereken yetenekleri ve uygun firmaları çıkarır.", "parilti")}${iz.incele ? `<div class="sp-p-orta"><button class="dug ana" type="button" data-sp-eylem="incele">${ik("parilti")} İncele</button></div>` : ""}</div>`;
  }
  function aiSonucHtml(g) {
    const P = g.P, ai = P.ai, iz = P.izin || {}, s = ai.sonuc, k = s || ai.kural || {}, fark = aiFarkli(P);
    const ust = s
      ? `${s.tur ? `<span class="cip koyu">${esc(AI_TUR[s.tur] || s.tur)}</span>` : ""}${s.ozet ? `<p class="sp-p-metin">${satirlar(s.ozet)}</p>` : ""}`
      : '<p class="kucuk">Yapay zekâ sonucu yok; yetenekler açıklamadan kurallarla çıkarıldı.</p>';
    const aiKalem = (s?.kalemler || []).length ? `<details class="sp-p-ac"${fark ? " open" : ""}><summary>Yapay zekânın çıkardığı kalemler (${sayi(s.kalemler.length)})${fark ? ' <span class="cip amber">Kayıtlı kalemlerden farklı</span>' : ""}</summary>
        <div class="tablo-kap"><table class="tablo sp-p-tablo"><thead><tr><th>Kalem</th><th class="sag">Miktar</th><th>Malzeme</th><th>Süreçler</th></tr></thead><tbody>${s.kalemler.map(x => `<tr><td><b>${esc(x.ad)}</b>${x.aciklama ? `<br><small class="kucuk">${esc(x.aciklama)}</small>` : ""}</td><td class="sag sp-p-sayi">${sayi(x.miktar)} ${esc(x.birim || "adet")}</td><td>${esc(x.malzeme || "–")}</td><td class="kucuk">${esc((x.surecler || []).join(", ") || "–")}</td></tr>`).join("")}</tbody></table></div>
        ${fark && iz.kalem ? `<div class="sp-p-dugler"><button class="dug kucuk" type="button" data-sp-ai-uygula>${ik("tik")} AI kalemlerini uygula</button></div>` : ""}</details>` : "";
    return `<div class="kart sp-p-ai">
      <div class="kart-bas"><h2 class="sp-p-h2">${ik("parilti")} ${s ? "Yapay zekâ incelemesi" : "Kural taraması"}</h2><span class="kucuk">${s ? esc(modelAd(ai.model)) + " · " : ""}${esc(S.zaman(ai.alindi))}</span></div>
      ${ust}
      <div class="sp-p-ai-iz">
        <div><h3>Gereken yetenekler</h3>${cipler(k.yetenekler)}</div>
        <div><h3>Arama terimleri</h3>${cipler(k.arama_terimleri, "mavi")}</div>
        <div><h3>Sertifikalar</h3>${cipler(k.sertifikalar)}</div>
      </div>
      ${(s?.belirsizlikler || []).length ? `<div class="uyari amber">${ik("uyari")}<div><b>Belirsizlikler</b><ul class="sp-p-madde">${s.belirsizlikler.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></div>` : ""}
      ${(s?.musteriye_sorular || []).length ? `<div class="sp-p-sorular"><h3>Müşteriye sorulacaklar</h3><ol class="sp-p-madde">${s.musteriye_sorular.map(x => `<li>${esc(x)}</li>`).join("")}</ol><button class="dug kucuk" type="button" data-sp-soru-ekle>${ik("sohbet")} Mesaja ekle</button></div>` : ""}
      ${aiKalem}
      ${iz.incele ? `<div class="sp-p-dugler sp-p-sag"><button class="dug hayalet kucuk" type="button" data-sp-eylem="incele">${ik("yenile")} Yeniden incele</button></div>` : ""}
    </div>`;
  }
  function kalemCiz(g, el) {
    const P = g.P;
    if (!P.izin?.kalem) { el.innerHTML = `<div class="kart-bas"><h2 class="sp-p-h2">Kalemler</h2><span class="kucuk">Bu aşamada değiştirilemez</span></div>${kalemTablo(P.kalemler)}`; return; }
    const l = g.tk.kalem || (P.kalemler || []).map(k => ({ id: k.id, ad: k.ad, miktar: k.miktar, birim: k.birim, tur: k.tur || "urun", malzeme: k.malzeme || "", aciklama: k.aciklama || "" }));
    const kirli = g.tk.kalem ? "" : " hidden";
    el.innerHTML = `<form class="sp-p-kalem-form" data-sp-form="kalem" novalidate>
      <div class="kart-bas"><h2 class="sp-p-h2">Kalemler</h2><span class="cip amber" data-sp-kirli${kirli}>Kaydedilmedi</span></div>
      <p class="kucuk">Firmalar her kalem için ne kadar yapabileceğini, birim fiyatını ve bitirme tarihini yazar. Cevabı olan kalem silinemez.</p>
      <div class="sp-p-kalemler">${l.length ? l.map(kalemSatir).join("") : '<p class="kucuk sp-p-yok">Kalem yok; en az bir kalem ekle.</p>'}</div>
      <datalist id="sp-p-birimler">${BIRIMLER.map(b => `<option value="${esc(b)}">`).join("")}</datalist>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-dugler"><button class="dug" type="button" data-sp-kalem-ekle>${ik("arti")} Kalem ekle</button><span class="sp-p-esnek"></span><button class="dug hayalet" type="button" data-sp-kalem-vazgec data-sp-kirli${kirli}>Vazgeç</button><button class="dug ana" type="submit">${ik("tik")} Kaydet</button></div>
    </form>`;
  }
  function kalemSatir(k, i) {
    const a = (ad, et, ic) => `<label class="alan-g sp-p-k-${ad}"><span>${et}<span class="sr"> (${i + 1}. kalem)</span></span>${ic}</label>`;
    return `<div class="sp-p-kalem"${k.id ? ` data-id="${esc(k.id)}"` : ""}>
      <span class="sp-p-kalem-no" aria-hidden="true">${i + 1}</span>
      ${a("ad", "Kalem adı", `<input class="g" name="ad" maxlength="200" value="${esc(k.ad)}" data-sp-k="ad-${i}">`)}
      ${a("tur", "İş türü", `<select class="g" name="tur" data-sp-k="tur-${i}">${Object.entries(S.TUR).map(([v, t]) => `<option value="${v}"${v === (k.tur || "urun") ? " selected" : ""}>${esc(t.ad)}</option>`).join("")}</select>`)}
      ${a("miktar", "Miktar", `<input class="g" name="miktar" type="number" inputmode="decimal" min="0" step="any" value="${esc(girdi(k.miktar))}" data-sp-k="miktar-${i}">`)}
      ${a("birim", "Birim", `<input class="g" name="birim" maxlength="20" list="sp-p-birimler" value="${esc(k.birim || "adet")}" data-sp-k="birim-${i}">`)}
      ${a("malzeme", "Malzeme", `<input class="g" name="malzeme" maxlength="120" value="${esc(k.malzeme || "")}" data-sp-k="malzeme-${i}">`)}
      ${a("aciklama", "Açıklama", `<input class="g" name="aciklama" maxlength="500" value="${esc(k.aciklama || "")}" data-sp-k="aciklama-${i}">`)}
      <button class="sp-ikon-dug kucuk sp-p-k-sil" type="button" data-sp-kalem-sil="${i}" aria-label="${i + 1}. kalemi sil" title="Kalemi sil">${ik("cop")}</button>
    </div>`;
  }
  function kalemOku(f) {
    return $$(".sp-p-kalem", f).map(r => {
      const v = n => $(`[name="${n}"]`, r).value;
      const k = { ad: v("ad"), miktar: v("miktar"), birim: v("birim"), tur: v("tur"), malzeme: v("malzeme"), aciklama: v("aciklama") };
      if (r.dataset.id) k.id = Number(r.dataset.id);
      return k;
    });
  }
  function kalemYeniden(g, odak) {
    const el = $("[data-sp-kalem]", g.sec);
    if (!el) return;
    kalemCiz(g, el);
    if (odak) $(odak, el)?.focus();
  }
  function kalemEkle(g) {
    const f = $('[data-sp-form="kalem"]', g.sec);
    if (!f) return;
    const l = kalemOku(f);
    if (l.length >= 50) { mesaj($("[data-sp-hata]", f), "En çok 50 kalem eklenebilir."); return; }
    const tur = l[l.length - 1]?.tur || "urun";
    l.push({ ad: "", miktar: "", birim: S.turBul(tur).birimler[0], tur, malzeme: "", aciklama: "" });
    g.tk.kalem = l;
    kalemYeniden(g, `[data-sp-k="ad-${l.length - 1}"]`);
  }
  function kalemSil(g, i) {
    const f = $('[data-sp-form="kalem"]', g.sec);
    if (!f) return;
    const l = kalemOku(f);
    l.splice(i, 1);
    g.tk.kalem = l;
    kalemYeniden(g, l.length ? `[data-sp-k="ad-${Math.min(i, l.length - 1)}"]` : "[data-sp-kalem-ekle]");
  }
  async function kalemKaydet(g, f) {
    const hataEl = $("[data-sp-hata]", f), l = kalemOku(f), temiz = [];
    const hata = (i, ad, m) => { mesaj(hataEl, m); const el = $(`[data-sp-k="${ad}-${i}"]`, f); el?.setAttribute("aria-invalid", "true"); el?.focus(); };
    if (!l.length) return mesaj(hataEl, "En az bir kalem olmalı.");
    if (l.length > 50) return mesaj(hataEl, "En çok 50 kalem olabilir.");
    for (const [i, k] of l.entries()) {
      const n = i + 1, ad = k.ad.trim(), miktar = sayiOku(k.miktar), birim = k.birim.trim() || "adet", malzeme = k.malzeme.trim(), aciklama = k.aciklama.trim();
      if (!ad || ad.length > 200) return hata(i, "ad", `${n}. kalemin adını yaz (en çok 200 karakter).`);
      if (!(miktar > 0 && miktar <= 1e9) || String(k.miktar).trim() === "") return hata(i, "miktar", `${n}. kalemin miktarı 0'dan büyük olmalı.`);
      if (birim.length > 20) return hata(i, "birim", `${n}. kalemin birimi en çok 20 karakter olabilir.`);
      if (malzeme.length > 120) return hata(i, "malzeme", `${n}. kalemin malzemesi en çok 120 karakter olabilir.`);
      if (aciklama.length > 500) return hata(i, "aciklama", `${n}. kalemin açıklaması en çok 500 karakter olabilir.`);
      temiz.push({ ...(k.id ? { id: k.id } : {}), ad, miktar, birim, tur: k.tur, malzeme, aciklama });
    }
    await islem($('button[type="submit"]', f), async () => {
      const r = await post(pyol(g.id, "/kalemler"), { kalemler: JSON.stringify(temiz) });
      g.P.kalemler = r.kalemler || g.P.kalemler;
      delete g.tk.kalem;
      tost("Kalemler kaydedildi.");
      await yenile(g, { zorla: true });
    }, { bekle: "Kaydediliyor", hataEl });
  }
  function aiKalemUygula(g) {
    const ai = g.P.ai?.sonuc?.kalemler || [];
    if (!ai.length) return;
    const mevcut = new Map((g.P.kalemler || []).map(k => [trKucuk(k.ad).trim(), k.id]));
    g.tk.kalem = ai.slice(0, 50).map(k => {
      const a = trKucuk(k.ad).trim(), id = mevcut.get(a);
      mevcut.delete(a);
      return { ...(id ? { id } : {}), ad: String(k.ad || "").slice(0, 200), miktar: k.miktar ?? "", birim: String(k.birim || "adet").slice(0, 20), tur: S.TUR[k.is_turu] ? k.is_turu : "urun",
        malzeme: String(k.malzeme || "").slice(0, 120), aciklama: String(k.aciklama || (k.surecler || []).join(", ")).slice(0, 500) };
    });
    kalemYeniden(g, "[data-sp-k=\"ad-0\"]");
    $("[data-sp-kalem]", g.sec)?.scrollIntoView({ behavior: azHareket() ? "auto" : "smooth", block: "start" });
    tost("Yapay zekâ kalemleri tabloya kondu; kontrol edip kaydet.");
  }

  // ---------------- sekme: konsorsiyum ----------------
  const davetBul = (g, id) => (g.P.davetler || []).find(d => d.id === Number(id));
  const kabulDavetler = g => (g.P.davetler || []).filter(d => d.durum === "kabul");
  function atamaHarita(g) {
    const m = {};
    kabulDavetler(g).forEach(d => (d.kalemler || []).forEach(x => { if (Number(x.adet) > 0) m[`${d.id}:${x.kalem_id}`] = Number(x.atanan) || 0; }));
    if (g.tk.atama) Object.entries(g.tk.atama).forEach(([a, v]) => { if (a in m) m[a] = v; });
    return m;
  }
  function atamaOku(f) {
    const m = {};
    $$("[data-sp-atama]", f).forEach(i => { m[i.dataset.spAtama] = i.value; });
    return m;
  }
  function payHesap(g, m) {
    const kabul = kabulDavetler(g);
    let maliyet = 0, hedef = 0, karsi = 0;
    const kalemler = (g.P.kalemler || []).map(k => {
      const paylar = [], miktar = Number(k.miktar) || 0;
      kabul.forEach(d => {
        const x = (d.kalemler || []).find(y => y.kalem_id === k.id);
        if (!x || !(Number(x.adet) > 0)) return;
        const v = Math.max(0, Math.min(sayiOku(m[`${d.id}:${k.id}`]), Number(x.adet)));
        if (v > 0) paylar.push({ davet_id: d.id, ad: d.firma_ad, atanan: v, sira: d.sira });
        maliyet += v * (Number(x.birim_fiyat) || 0);
      });
      const atanan = paylar.reduce((t, p) => t + p.atanan, 0);
      hedef += miktar;
      karsi += Math.min(atanan, miktar);
      return { k, paylar, atanan };
    });
    return { kalemler, maliyet, oran: hedef ? karsi / hedef : 0, tam: hedef > 0 && kalemler.every(x => x.atanan >= (Number(x.k.miktar) || 0) - 1e-9) };
  }
  function cubuklarHtml(g, h) {
    const kars = new Map((g.P.karsilanma || []).map(k => [k.kalem_id, k]));
    return h.kalemler.map(({ k, paylar, atanan }) => `<div class="sp-p-kc"><div class="sp-p-kc-bas"><b>${esc(k.ad)}</b>${k.malzeme ? `<span class="kucuk">${esc(k.malzeme)}</span>` : ""}</div>${S.cubuk({ kalem_id: k.id, miktar: k.miktar, birim: k.birim, atanan, teklif_edilen: kars.get(k.id)?.teklif_edilen ?? null, paylar })}</div>`).join("")
      || '<p class="kucuk sp-p-yok">Kalem yok.</p>';
  }
  // Firmanın verdiği tarih proje bitişine sığıyor mu. Bitiş tarihi yoksa söylenecek bir şey yok.
  function sigarCip(P, d) {
    const n = Number(d.baslar_gec) || 0;
    return !P.bitis ? "" : n > 0 ? `<span class="cip amber">${ik("uyari")} Proje bitişinden ${sayi(n)} gün sonra bitiriyor</span>` : `<span class="cip yesil">${ik("tik")} Proje tarihine sığıyor</span>`;
  }
  function davetKart(g, d, m) {
    const P = g.P, iz = P.izin || {}, b = pb(g), acik = Boolean(iz.atama), kabul = d.durum === "kabul", sonra = d.durum === "sonra";
    const kalem = new Map((P.kalemler || []).map(k => [k.id, k]));
    const satir = (d.kalemler || []).filter(x => Number(x.adet) > 0);
    const giren = String(d.cevap_giren || "").startsWith("panel:") ? `Cevabı OSTİM girdi (${d.cevap_giren.slice(6)})` : "";
    const dugmeler = [
      acik && ["bekliyor", "suresi_doldu", "kabul", "sonra", "ret"].includes(d.durum) ? `<button class="dug kucuk" type="button" data-sp-cevap="${d.id}">${ik("duzenle")} ${kabul || sonra || d.durum === "ret" ? "Cevabı düzenle" : "Firma adına cevap gir"}</button>` : "",
      d.durum !== "geri_alindi" ? `<button class="dug kucuk hayalet" type="button" data-sp-mesaj-kanal="firma:${esc(d.firma_anahtar)}">${ik("sohbet")} Mesaj</button>` : "",
      BEN?.admin && !d.hesap_var ? `<button class="dug kucuk hayalet" type="button" data-sp-hesap-ac="${esc(d.firma_anahtar)}" data-sp-ad="${esc(d.firma_ad)}">${ik("anahtar")} Hesap aç</button>` : "",
      (iz.davet || acik) && ["bekliyor", "kabul", "sonra", "suresi_doldu"].includes(d.durum) ? `<button class="dug kucuk hayalet sp-p-tehlike" type="button" data-sp-geri="${d.id}">${ik("kapat")} Daveti geri al</button>` : "",
    ].join("");
    // Tarihi kabul edilmemiş firmaya pay verilemez: pay sütunu yok, tutar teklif ettiğinin tamamıdır.
    const tablo = (kabul || sonra) && satir.length ? `<div class="tablo-kap"><table class="tablo sp-p-tablo"><thead><tr><th>Kalem</th><th class="sag">Yapabileceği</th><th class="sag">Birim fiyat</th><th>Bitirme tarihi</th>${kabul ? '<th class="sag">Bu firmaya ver</th>' : ""}<th class="sag">Tutar</th></tr></thead><tbody>${satir.map(x => {
      const k = kalem.get(x.kalem_id) || {}, a = `${d.id}:${x.kalem_id}`, v = m[a] ?? 0, en = Math.min(Number(x.adet), Number(k.miktar) || Number(x.adet));
      return `<tr><td><b>${esc(k.ad || "Kalem")}</b></td><td class="sag sp-p-sayi">${sayi(x.adet)} ${esc(k.birim || "")}</td><td class="sag sp-p-sayi">${esc(para(x.birim_fiyat, b))}</td><td>${x.teslim ? esc(S.tarih(x.teslim)) : "–"}</td>
        ${!kabul ? "" : `<td class="sag">${acik ? `<span class="sp-p-payk"><button type="button" class="sp-p-hepsi" data-sp-hepsi="${esc(a)}" data-sp-en="${girdi(en)}" aria-label="${esc(d.firma_ad)} firmasına hepsini ver (${sayi(en)})"${sayiOku(v) >= en ? " hidden" : ""}>Hepsini ver</button><input class="g sp-p-pay" type="number" inputmode="decimal" min="0" max="${en}" step="any" value="${esc(girdi(v))}" aria-label="${esc(d.firma_ad)} firmasına verilecek ${esc(k.ad || "kalem")} miktarı (en çok ${sayi(en)})" data-sp-atama="${esc(a)}"></span>` : `<span class="sp-p-sayi">${sayi(sayiOku(v))}</span>`}</td>`}
        <td class="sag sp-p-sayi"${kabul ? ` data-sp-tutar="${esc(a)}"` : ""}>${esc(para((kabul ? Math.min(sayiOku(v), Number(x.adet)) : Number(x.adet)) * (Number(x.birim_fiyat) || 0), b))}</td></tr>`;
    }).join("")}</tbody></table></div>` : "";
    return `<article class="sp-p-firma${d.durum === "geri_alindi" ? " sp-p-soluk" : ""}" style="--r:var(--sp-p${renkNo(d.sira)})" data-sp-davet="${d.id}">
      <header class="sp-p-firma-bas"><div class="sp-p-firma-ad">${logoK({ad:d.firma_ad, logo:d.logo})}<button type="button" class="sp-p-link" data-firma="${esc(d.firma_anahtar)}">${esc(d.firma_ad)}</button>
        <div class="sp-p-firma-alt">${S.davetCip(d.durum)}${d.durum === "geri_alindi" ? "" : rozet(d.kapasite)}${d.durum === "bekliyor" && d.cevap_son ? S.tarihCip(d.cevap_son, "Cevap") : ""}${d.cevap_tarih ? `<small>Cevap ${esc(S.zaman(d.cevap_tarih))}</small>` : ""}${giren ? `<small>${esc(giren)}</small>` : ""}${d.hesap_var ? `<span class="cip yesil">${ik("anahtar")} Portal hesabı var</span>` : ""}</div></div>
        <div class="sp-p-firma-dug">${dugmeler}</div></header>
      ${sonra ? `<div class="sp-p-sonra"><div class="sp-p-sonra-yazi">${ik("takvim")}<b>${d.baslar ? `${esc(tarihten(d.baslar))} sonra yapabilir` : "Başlama tarihi yazılmadı"}</b>${d.baslar ? sigarCip(P, d) : ""}</div>${acik ? `<button class="dug ana" type="button" data-sp-sonra-kabul="${d.id}">${ik("tik")} Tarihi kabul et</button>` : ""}</div>` : ""}
      ${kabul && d.baslar ? `<p class="sp-p-not sp-p-baslar">${ik("takvim")}<span>En erken ${esc(tarihte(d.baslar))} başlar</span>${Number(d.baslar_gec) > 0 ? sigarCip(P, d) : ""}</p>` : ""}
      ${(sonra || (kabul && d.baslar)) && d.ret_sebep ? `<p class="sp-p-not">${ik("bilgi")}<span><b>Firmanın notu:</b> ${esc(d.ret_sebep)}</span></p>` : ""}
      ${d.durum === "ret" ? `<p class="sp-p-not">${ik("bilgi")}<span><b>Sebep:</b> ${esc(d.ret_sebep || "Belirtilmedi")}</span></p>` : ""}
      ${d.notu ? `<p class="sp-p-not">${ik("sohbet")}<span>${esc(d.notu)}</span></p>` : ""}
      ${tablo}
    </article>`;
  }
  // Sıradaki iş: eksik varsa kim tamamlar, yoksa şimdi ne yapılır.
  function yolHtml(g, h) {
    const iz = g.P.izin || {}, kabul = kabulDavetler(g);
    if (!iz.atama || !kabul.length) return "";
    const yuv = n => Math.round(n * 1000) / 1000, cok = h.kalemler.length > 1;
    const l = h.kalemler.map(({ k, atanan }) => {
      const eksik = yuv(Math.max(0, (Number(k.miktar) || 0) - atanan));
      if (!eksik) return "";
      const toplam = kabul.reduce((t, d) => t + (Number((d.kalemler || []).find(x => x.kalem_id === k.id)?.adet) || 0), 0);
      const bos = yuv(Math.min(eksik, Math.max(0, toplam - atanan))), yeni = yuv(eksik - bos), b = esc(k.birim || "adet");
      const yazi = bos && yeni ? `Varım diyen firmalar <b>${sayi(bos)} ${b}</b> daha yapabilir. Kalan <b>${sayi(yeni)} ${b}</b> için yeni firma ekle.`
        : bos ? `Eksik <b>${sayi(eksik)} ${b}</b> için varım diyen firmalar yeterli, dağıtman kaldı.` : `Eksik <b>${sayi(eksik)} ${b}</b> için yeni firma ekle.`;
      return `<li>${cok ? `${esc(k.ad)}: ` : ""}${yazi}</li>`;
    }).filter(Boolean);
    if (!l.length) l.push(`<li>${g.tk.atama ? "Eksik kalmadı. Dağılımı kaydet, sonra teklifi hazırla." : "Eksik kalmadı. Şimdi müşteriye teklif hazırlayabilirsin."}</li>`);
    const var_ = h.kalemler.some(x => x.atanan < (Number(x.k.miktar) || 0) - 1e-9);
    if (var_ && iz.teklif && !g.tk.atama) l.push("<li>Beklemek istemezsen bu kadarıyla da teklif gönderebilirsin. Müşteri teklifte neyin eksik olduğunu görür.</li>");
    return `<div class="sp-p-yol">${ik("bilgi")}<div><b>Sıradaki iş</b><ul>${l.join("")}</ul></div></div>`;
  }
  function konsAltHtml(g, h) {
    const P = g.P, iz = P.izin || {}, kirli = Boolean(g.tk.atama), kabul = kabulDavetler(g).length;
    const aktif = (P.davetler || []).filter(d => d.durum !== "geri_alindi").length, oneren = (P.davetler || []).filter(d => d.durum === "sonra").length;
    return `<div class="sp-p-alt-ozet"><div><small>Firmalara ödenecek</small><b>${esc(para(h.maliyet, pb(g)))}</b></div><div><small>Firmalara verilen iş</small><b>${h.kalemler.length === 1 ? `${sayi(h.kalemler[0].atanan)} / ${sayi(h.kalemler[0].k.miktar)} ${esc(h.kalemler[0].k.birim || "")}` : yuzde(h.oran)}</b></div><div><small>Varım diyen firma</small><b>${sayi(kabul)} / ${sayi(aktif)}</b></div>${oneren ? `<div><small>Tarih öneren</small><b>${sayi(oneren)}</b></div>` : ""}</div>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-dugler">${iz.atama && kabul ? `${kirli ? '<button class="dug hayalet" type="button" data-sp-atama-vazgec>Vazgeç</button>' : ""}${kirli ? `<button class="dug ana" type="button" data-sp-atama-kaydet>${ik("tik")} Dağılımı kaydet</button>` : ""}` : ""}${!kirli && iz.teklif ? `<button class="dug ana" type="button" data-sp-sekme-ac="teklif">${ik("para")} ${h.tam ? "Teklifi hazırla" : "Bu kadarıyla teklif hazırla"}</button>` : ""}</div>`;
  }
  CIZ.konsorsiyum = (g, pan) => {
    const P = g.P, iz = P.izin || {};
    const l = (P.davetler || []).slice().sort((a, b) => (a.durum === "geri_alindi") - (b.durum === "geri_alindi") || (a.sira || 0) - (b.sira || 0) || a.id - b.id);
    if (!l.length) {
      pan.innerHTML = `<div class="kart">${S.bos("Henüz firma davet edilmedi", "Kalemleri karşılayacak firmaları seç. Davet edilen firmalar adet, birim fiyat ve teslim tarihiyle cevap verir.", "anlasma")}<div class="sp-p-orta">${iz.davet ? `<button class="dug ana" type="button" data-sp-eylem="konsorsiyum">${ik("anlasma")} Konsorsiyum oluştur</button>` : '<span class="kucuk">Bu aşamada davet gönderilemez.</span>'}</div></div>`;
      return;
    }
    const m = atamaHarita(g), h = payHesap(g, m);
    const sira = (P.sira || []).map(x => `<div class="uyari amber" data-sp-sira="${x.davet_id}">${ik("saat")}<div><b>${esc(x.firma_ad)} süresinde cevap vermedi</b><br>${x.yeni ? `Sırada <b>${esc(x.yeni.ad)}</b> var. İlk firmanın daveti açık kalır.` : "Sırada uygun firma kalmadı. Listeden elle ekle."}<div class="sp-p-dugler">${x.yeni ? `<button class="dug ana kucuk" type="button" data-sp-siradaki="davet">Sıradaki firmayı davet et</button>` : ""}<button class="dug kucuk" type="button" data-sp-siradaki="bekle">Beklemeye devam et</button></div></div></div>`).join("");
    pan.onclick = async ev => {
      const b = ev.target.closest("[data-sp-siradaki]");
      if (!b) return;
      await islem(b, async () => {
        const r = await post(`/api/panel/davet/${b.closest("[data-sp-sira]").dataset.spSira}/siradaki`, { islem: b.dataset.spSiradaki });
        tost(r.firma_ad ? `${r.firma_ad} davet edildi.` : "Firma beklenecek.");
        await yenile(g);
      });
    };
    pan.innerHTML = `<div class="sp-p-kons">${sira}
      <div class="ortaklik"><strong>${ik("anlasma")} Konsorsiyum</strong>
        <div>${l.filter(d => d.durum !== "geri_alindi").map((d,i) => `<button type="button" data-firma="${esc(d.firma_anahtar)}" style="--s:${Math.min(i,8)}">${logoK({ad:d.firma_ad,logo:d.logo})}<span>${esc(d.firma_ad)}</span>${d.durum === "kabul" ? ik("tik") : ""}</button>`).join("")}</div>
      </div>
      <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">${iz.atama ? "İşi firmalara dağıt" : "İş dağılımı"}</h2><div class="sp-p-dugler">${iz.atama && kabulDavetler(g).length ? `<button class="dug kucuk" type="button" data-sp-oneri-dagilim>${ik("parilti")} Benim yerime dağıt</button>` : ""}${iz.davet ? `<button class="dug kucuk" type="button" data-sp-eylem="konsorsiyum">${ik("arti")} Firma ekle</button>` : ""}</div></div>
        <div class="sp-p-cubuklar" data-sp-cubuklar>${cubuklarHtml(g, h)}</div><div data-sp-yol>${yolHtml(g, h)}</div></div>
      <form class="sp-p-firmalar" data-sp-form="atama" novalidate>${l.map(d => davetKart(g, d, m)).join("")}</form>
      <div class="kart sp-p-alt" data-sp-alt>${konsAltHtml(g, h)}</div>
    </div>`;
  };
  function atamaOnizle(g) {
    const m = atamaHarita(g), h = payHesap(g, m), b = pb(g);
    const c = $("[data-sp-cubuklar]", g.sec);
    if (c) { c.innerHTML = cubuklarHtml(g, h); S.canlandir(c); }
    const y = $("[data-sp-yol]", g.sec);
    if (y) y.innerHTML = yolHtml(g, h);
    $$("[data-sp-hepsi]", g.sec).forEach(b => { b.hidden = sayiOku(m[b.dataset.spHepsi]) >= sayiOku(b.dataset.spEn); });
    $$("[data-sp-tutar]", g.sec).forEach(td => {
      const [did, kid] = td.dataset.spTutar.split(":").map(Number), x = davetBul(g, did)?.kalemler?.find(y => y.kalem_id === kid);
      if (x) td.textContent = para(Math.min(sayiOku(m[td.dataset.spTutar]), Number(x.adet)) * (Number(x.birim_fiyat) || 0), b);
    });
    const a = $("[data-sp-alt]", g.sec);
    if (a) a.innerHTML = konsAltHtml(g, h);
  }
  function birlestir(g, r) {
    if (r.karsilanma) g.P.karsilanma = r.karsilanma;
    if (r.davetler) g.P.davetler = r.davetler;
    if (r.teklif) g.P.teklif = { ...g.P.teklif, ...r.teklif };
  }
  async function atamaKaydet(g, dug) {
    const f = $('[data-sp-form="atama"]', g.sec), hataEl = $("[data-sp-alt] [data-sp-hata]", g.sec);
    if (!f) return;
    const liste = [], toplam = {};
    for (const i of $$("[data-sp-atama]", f)) {
      const [davet_id, kalem_id] = i.dataset.spAtama.split(":").map(Number), v = sayiOku(i.value), en = Number(i.max);
      if (v < 0 || v > en + 1e-9) { mesaj(hataEl, `0 ile ${sayi(en)} arasında bir miktar yaz.`); i.setAttribute("aria-invalid", "true"); i.focus(); return; }
      liste.push({ davet_id, kalem_id, atanan: v });
      toplam[kalem_id] = (toplam[kalem_id] || 0) + v;
    }
    const asan = (g.P.kalemler || []).find(k => (toplam[k.id] || 0) > Number(k.miktar) + 1e-9);
    if (asan) { mesaj(hataEl, `“${asan.ad}” için firmalara verdiğin toplam, istenen ${sayi(asan.miktar)} ${asan.birim} miktarını aşıyor.`); return; }
    await islem(dug, async () => {
      birlestir(g, await post(pyol(g.id, "/atama"), { atamalar: JSON.stringify(liste) }));
      delete g.tk.atama;
      tost("Dağılım kaydedildi.");
      await yenile(g, { zorla: true });
    }, { bekle: "Kaydediliyor", hataEl });
  }
  async function oneriDagilim(g, dug) {
    if (g.tk.atama && !await S.onay({ baslik: "Önerilen dağılım uygulansın mı?", metin: "Kaydetmediğin değişiklikler silinir. İş, en uygun fiyat ve bitirme tarihine göre yeniden dağıtılır.", evet: "Dağıt" })) return;
    await islem(dug?.isConnected ? dug : null, async () => {
      birlestir(g, await post(pyol(g.id, "/atama"), { oneri: 1 }));
      delete g.tk.atama;
      tost("İş firmalara dağıtıldı.");
      await yenile(g, { zorla: true });
    }, { bekle: "Uygulanıyor" });
  }
  async function sonraKabul(g, id, dug) {
    const d = davetBul(g, id);
    if (!d?.baslar) return;
    const gec = g.P.bitis ? Number(d.baslar_gec) || 0 : 0;
    if (!await S.onay({ baslik: "Firmanın tarihi kabul edilsin mi?", metin: `${d.firma_ad} en erken ${tarihte(d.baslar)} başlar.${gec > 0 ? ` İşi proje bitişinden ${sayi(gec)} gün sonra bitiriyor.` : ""} Kabul edince firma işe hazır sayılır ve pay verebilirsin; firmaya haber gider.`, evet: "Tarihi kabul et" })) return;
    await islem(dug?.isConnected ? dug : null, async () => {
      g.P = await post(`/api/panel/davet/${id}/sonra-kabul`);
      tumunuCiz(g);
      tost(`${d.firma_ad} için tarih kabul edildi. Artık iş verebilirsin.`);
    }, { bekle: "Kaydediliyor" });
  }
  async function davetGeri(g, id, dug) {
    const d = davetBul(g, id);
    if (!d) return;
    if (!await S.onay({ baslik: "Davet geri alınsın mı?", metin: `${d.firma_ad} bu projeyi artık göremez; verdiği paylar sıfırlanır. Gerekirse yeniden davet edebilirsin.`, evet: "Geri al", tehlike: true })) return;
    await islem(dug?.isConnected ? dug : null, async () => {
      await post(`/api/panel/davet/${id}/geri`);
      tost(`${d.firma_ad} daveti geri alındı.`);
      await yenile(g, { zorla: true });
    });
  }

  // ---------------- sekme: mesajlar ----------------
  CIZ.mesajlar = (g, pan) => {
    const l = g.P.kanallar || [];
    if (!l.length) { pan.innerHTML = `<div class="kart">${S.bos("Mesaj kanalı yok", "", "sohbet")}</div>`; return; }
    if (!l.some(k => k.kanal === g.kanal)) g.kanal = (l.find(k => k.okunmamis > 0) || l[0]).kanal;
    detayHash(g);
    pan.innerHTML = '<div class="sp-p-mesajlar"><nav class="sp-p-kanallar" aria-label="Mesaj kanalları"></nav><div class="sp-p-sohbet"><div class="sp-p-sohbet-bas"></div><div data-sp-sohbet></div></div></div>';
    kanalCiz(g);
    sohbetAc(g);
  };
  function kanalCiz(g) {
    const nav = $(".sp-p-kanallar", g.sec);
    if (!nav) return;
    const l = g.P.kanallar || [], su = l.find(k => k.kanal === g.kanal);
    odakKoru(nav, () => {
      nav.innerHTML = l.map(k => {
        const on = k.kanal === g.kanal, n = on ? 0 : Number(k.okunmamis) || 0;
        const son = k.son ? `${k.son.gonderen_tur === "ostim" ? "OSTİM: " : ""}${k.son.metin}` : "Henüz mesaj yok";
        return `<button type="button" class="sp-p-kanal${on ? " on" : ""}" data-sp-kanal="${esc(k.kanal)}"${on ? ' aria-current="true"' : ""}><span class="sp-p-kanal-ik">${ik(k.kanal === "musteri" ? "kullanici" : "fabrika")}</span><span class="sp-p-kanal-yazi"><b>${esc(k.ad)}</b><small>${esc(son)}</small></span>${n ? `<span class="say kirmizi"><span class="sr">okunmamış </span>${sayi(n)}</span>` : ""}</button>`;
      }).join("");
    });
    const bas = $(".sp-p-sohbet-bas", g.sec);
    if (bas && su) bas.innerHTML = `<b>${esc(su.ad)}</b><small>${su.kanal === "musteri" ? "Proje sahibiyle yazışma; firmalar görmez." : "Bu firmayla yazışma; müşteri ve diğer firmalar görmez."}</small>`;
  }
  function kanalSec(g, k) {
    if (k === g.kanal && g.sohbet) return;
    g.kanal = k;
    detayHash(g);
    kanalCiz(g);
    sohbetAc(g);
  }
  function sohbetAc(g) {
    g.sohbet?.kapat();
    const kap = $("[data-sp-sohbet]", g.sec), kanal = g.kanal;
    if (!kap) return;
    const musteri = kanal === "musteri";
    g.sohbet = S.sohbet(kap, {
      yukle: async () => {
        const r = await api(pyol(g.id, "/mesajlar?kanal=" + encodeURIComponent(kanal)));
        const k = (g.P.kanallar || []).find(x => x.kanal === kanal);
        if (k?.okunmamis && !g.kapali) { k.okunmamis = 0; sekmeCiz(g); }
        return r.mesajlar || [];
      },
      gonder: async metin => (await post(pyol(g.id, "/mesaj"), { kanal, metin })).mesaj,
      bos: musteri ? "Müşteriyle henüz yazışma yok" : "Bu firmayla henüz yazışma yok",
      yerTutucu: musteri ? "Müşteriye yaz…" : "Firmaya yaz…",
    });
    if (g.tk.mesaj && musteri) {
      const ta = $("textarea", kap);
      if (ta) { ta.value = g.tk.mesaj.slice(0, 4000); ta.dispatchEvent(new Event("input")); ta.focus(); }
      delete g.tk.mesaj;
    }
  }

  // ---------------- sekme: teklif ----------------
  function dokum(g) {
    const kalem = new Map((g.P.kalemler || []).map(k => [k.id, k])), l = [];
    kabulDavetler(g).forEach(d => (d.kalemler || []).forEach(x => {
      const pay = Number(x.atanan) || 0, k = kalem.get(x.kalem_id) || {};
      if (pay > 0) l.push({ firma: d.firma_ad, sira: d.sira, kalem: k.ad || "Kalem", birim: k.birim || "", pay, fiyat: Number(x.birim_fiyat) || 0 });
    }));
    return l;
  }
  function dokumTablo(g) {
    const l = dokum(g), b = pb(g), t = g.P.teklif || {};
    if (!l.length) return '<p class="kucuk sp-p-yok">İş verilen firma yok.</p>';
    return `<div class="tablo-kap"><table class="tablo sp-p-tablo"><thead><tr><th>Firma</th><th>Kalem</th><th class="sag">Verilen iş</th><th class="sag">Birim fiyat</th><th class="sag">Tutar</th></tr></thead>
      <tbody>${l.map(x => `<tr><td><span class="sp-p-renk" style="--r:var(--sp-p${renkNo(x.sira)})"></span>${esc(x.firma)}</td><td>${esc(x.kalem)}</td><td class="sag sp-p-sayi">${sayi(x.pay)} ${esc(x.birim)}</td><td class="sag sp-p-sayi">${esc(para(x.fiyat, b))}</td><td class="sag sp-p-sayi">${esc(para(x.pay * x.fiyat, b))}</td></tr>`).join("")}</tbody>
      <tfoot><tr><th colspan="4">Firmalara ödenecek toplam</th><th class="sag sp-p-sayi">${esc(para(t.maliyet ?? l.reduce((s, x) => s + x.pay * x.fiyat, 0), b))}</th></tr></tfoot></table></div>`;
  }
  const teklifOku = f => ({ tutar: f.elements.tutar.value, teslim: f.elements.teslim.value, notu: f.elements.notu.value });
  function teklifForm(g) {
    const P = g.P, t = P.teklif || {}, iz = P.izin || {}, d = g.tk.teklif || {}, b = pb(g), kirli = g.tk.teklif ? "" : " hidden";
    const tutar = d.tutar ?? String(Math.round((Number(t.tutar) || Number(t.maliyet) || 0) * 100) / 100);
    const l = t.kapsam || [], eksik = S.eksikYazi(l);
    return `${l.length ? `<div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Teklifin kapsamı</h2></div>${S.kapsam(l, { ad2: "Bu teklifte" })}
        ${eksik ? `<div class="uyari amber sp-p-kapsam-not">${ik("uyari")}<div><b>${esc(eksik)} eksik</b><p>Teklifi bu kadarıyla gönderebilirsin. Müşteri neyin eksik olduğunu görür ve onaylarken kalanı da isteyip istemediğini seçer. Kalanı sonra ayrı bir teklifle tamamlarsın.</p></div></div><div class="sp-p-dugler"><button class="dug" type="button" data-sp-sekme-ac="konsorsiyum">${ik("anlasma")} Önce eksiği tamamla</button></div>` : ""}</div>` : ""}<div class="izgara i-21 sp-p-teklif-iz">
      <div class="kart"><div class="kart-bas"><h2 class="sp-p-h2">Hangi firma ne yapacak</h2><span class="kucuk">${sayi(t.firma_sayisi || 0)} firma</span></div>${dokumTablo(g)}</div>
      <form class="kart form-iz" data-sp-form="teklif" novalidate>
        <div class="kart-bas"><h2 class="sp-p-h2">Müşteriye teklif</h2><span class="cip amber" data-sp-kirli${kirli}>Kaydedilmedi</span></div>
        <label class="alan-g">${eksik ? "Bu miktar için müşteri fiyatı" : "Müşteri fiyatı"} (${esc(pbAd(b))})<input class="g sp-p-buyuk" name="tutar" type="number" inputmode="decimal" min="0" step="any" value="${esc(tutar)}" aria-describedby="sp-p-fark"></label>
        <div class="sp-p-fark" id="sp-p-fark" data-sp-fark></div>
        <label class="alan-g">Teslim tarihi<input class="g" name="teslim" type="date" min="${bugun()}" value="${esc(d.teslim ?? (t.teslim || t.teslim_hesap || ""))}"><small class="kucuk">Hesaplanan: ${t.teslim_hesap ? esc(S.tarih(t.teslim_hesap)) : "–"} (iş verilen firmaların en geç bitirme tarihi)</small></label>
        <label class="alan-g"><span>Not <small class="kucuk">(isteğe bağlı, müşteri görür)</small></span><textarea class="g" name="notu" rows="3" maxlength="1000">${esc(d.notu ?? (t.notu || ""))}</textarea></label>
        <p class="mesaj" role="alert" data-sp-hata></p>
        <div class="sp-p-dugler"><button class="dug hayalet" type="button" data-sp-teklif-vazgec data-sp-kirli${kirli}>Vazgeç</button>${iz.teklif ? `<button class="dug ana" type="submit">${ik("gonder")} ${eksik ? "Bu kadarıyla müşteriye gönder" : "Müşteriye gönder"}</button>` : '<span class="kucuk">Bu aşamada teklif gönderilemez.</span>'}</div>
      </form></div>`;
  }
  function teklifFark(g) {
    const f = $('[data-sp-form="teklif"]', g.sec), el = f && $("[data-sp-fark]", f);
    if (!el) return;
    const b = pb(g), maliyet = Number(g.P.teklif?.maliyet) || 0, fark = sayiOku(f.elements.tutar.value) - maliyet;
    el.className = "sp-p-fark" + (fark > 0 ? " yesil" : fark < 0 ? " kirmizi" : "");
    el.innerHTML = `<span>Firmalara ödenecek ${esc(para(maliyet, b))}</span><b>${fark > 0 ? "+" : fark < 0 ? "−" : ""}${esc(para(Math.abs(fark), b))}</b>${maliyet && fark ? `<span>${fark > 0 ? "kâr" : "zarar"} %${(Math.abs(fark) / maliyet * 100).toLocaleString("tr-TR", { maximumFractionDigits: 1 })}</span>` : ""}`;
  }
  async function teklifGonder(g, f) {
    const hataEl = $("[data-sp-hata]", f), v = teklifOku(f), tutar = sayiOku(v.tutar), b = pb(g);
    const alan = (ad, m) => { mesaj(hataEl, m); f.elements[ad].setAttribute("aria-invalid", "true"); f.elements[ad].focus(); };
    if (!(tutar > 0 && tutar <= 1e12)) return alan("tutar", "Müşteri fiyatı 0'dan büyük olmalı.");
    if (v.teslim && v.teslim < bugun()) return alan("teslim", "Teslim tarihi bugünden önce olamaz.");
    if (v.notu.trim().length > 1000) return alan("notu", "Not en çok 1000 karakter olabilir.");
    const teslim = v.teslim || g.P.teklif?.teslim_hesap || "";
    if (!await S.onay({ baslik: "Teklif müşteriye gönderilsin mi?", metin: `${para(tutar, b)}${teslim ? `, teslim ${S.tarih(teslim)}` : ""}.${S.eksikYazi(g.P.teklif?.kapsam) ? ` Bu teklif işin tamamını karşılamıyor; eksik: ${S.eksikYazi(g.P.teklif.kapsam)}. Müşteri bunu teklifte görür.` : ""} Müşteri bildirim ve e-postayla haberdar olur; fiyat ancak teklif yeniden hazırlanarak değişir.`, evet: "Müşteriye gönder" })) return;
    await islem($('button[type="submit"]', f), async () => {
      g.P = await post(pyol(g.id, "/teklif"), { tutar, teslim: v.teslim, notu: v.notu.trim() });
      delete g.tk.teklif;
      tumunuCiz(g);
      tost("Teklif müşteriye gönderildi.");
    }, { bekle: "Gönderiliyor", hataEl });
  }
  function teklifKart(g) {
    const P = g.P, t = P.teklif || {}, b = pb(g), iz = P.izin || {}, fark = (Number(t.tutar) || 0) - (Number(t.maliyet) || 0);
    const karar = t.karar === "onay" ? `<span class="cip yesil">${ik("tik")} Onaylandı</span>` : t.karar === "ret" ? '<span class="cip kirmizi">Reddedildi</span>' : '<span class="cip amber">Cevap bekleniyor</span>';
    return `<div class="kart sp-p-teklif-kart">
      <div class="kart-bas"><h2 class="sp-p-h2">Gönderilen teklif</h2>${karar}</div>
      <div class="sp-p-tutar">${esc(para(t.tutar, b))}</div>
      <dl class="sp-p-dl">
        <dt>Firmalara ödenecek</dt><dd>${esc(para(t.maliyet, b))} <small>(${fark >= 0 ? "+" : "−"}${esc(para(Math.abs(fark), b))})</small></dd>
        <dt>Teslim</dt><dd>${t.teslim ? esc(S.tarih(t.teslim)) : "–"}</dd>
        <dt>Gönderim</dt><dd>${esc(S.tarihSaat(t.tarih))}</dd>
        <dt>Firma sayısı</dt><dd>${sayi(t.firma_sayisi || 0)}</dd>
        ${t.notu ? `<dt>Not</dt><dd>${satirlar(t.notu)}</dd>` : ""}
        ${t.karar ? `<dt>Karar</dt><dd>${esc(S.tarihSaat(t.karar_tarih))}${t.karar_not ? `<br>“${esc(t.karar_not)}”` : ""}</dd>` : ""}
      </dl>
      <details class="sp-p-ac"><summary>Hangi firma ne yapacak</summary>${dokumTablo(g)}</details>
      ${iz.yeniden ? `<div class="sp-p-dugler"><button class="dug" type="button" data-sp-eylem="yeniden">${ik("gecmis")} Teklifi yeniden hazırla</button></div>` : ""}
    </div>`;
  }
  CIZ.teklif = (g, pan) => {
    const P = g.P, t = P.teklif || {}, iz = P.izin || {}, gitti = Boolean(t.tarih) && TEKLIF_GITTI.includes(P.durum);
    const ust = gitti ? teklifKart(g)
      : t.firma_sayisi > 0 ? teklifForm(g)
      : `<div class="kart">${S.bos("Önce işi en az bir firmaya ver", "Konsorsiyum sekmesinde “varım” diyen firmalara miktar yaz ve kaydet. Tamamı karşılanmasa da teklif gönderebilirsin.", "para")}<div class="sp-p-orta">${iz.atama && kabulDavetler(g).length ? `<button class="dug ana" type="button" data-sp-oneri-dagilim>${ik("parilti")} Benim yerime dağıt</button>` : ""}<button class="dug" type="button" data-sp-sekme-ac="konsorsiyum">${ik("anlasma")} Konsorsiyuma git</button></div></div>`;
    pan.innerHTML = `<div class="sp-p-teklif">${ust}${gecmisKart(P)}</div>`;
    if (!gitti && t.firma_sayisi > 0) teklifFark(g);
  };

  // ---------------- öneri penceresi ----------------
  function oneriSatir(o, enCok, secili) {
    const p = Math.max(0, Math.min(100, Math.round((Number(o.puan) || 0) / enCok * 100)));
    // Portal hesabı olmayan firma davet edilemez; önce hesabı açılır.
    const hesapDug = !o.hesap_var && BEN?.admin;
    return `<li class="sp-p-oneri-kart${o.davetli || !o.hesap_var ? " kapali" : ""}" data-sp-ad="${esc(trKucuk(o.ad))}"><label class="sp-p-oneri">
      <input type="checkbox" value="${esc(o.anahtar)}"${o.davetli || !o.hesap_var ? " disabled" : secili ? " checked" : ""}>
      ${logo(o)}
      <span class="sp-p-oneri-govde">
        <span class="sp-p-oneri-ad"><b>${esc(o.ad)}</b>${o.elle ? '<span class="cip koyu">Sen ekledin</span>' : ""}${o.davetli ? '<span class="cip">Davetli</span>' : ""}${rozet(o.kapasite)}${o.hesap_var ? '<span class="cip yesil">Portal hesabı var</span>' : '<span class="cip amber">Portal hesabı yok</span>'}${o.eposta_var ? "" : '<span class="cip amber">E-posta yok</span>'}</span>
        ${o.puan == null ? "" : `<span class="sp-p-puan"><span>Uygunluk</span><span class="sp-p-puan-iz" aria-hidden="true"><i style="width:${p}%"></i></span><b>${sayi(o.puan)} puan</b></span>`}
        ${(o.nedenler || []).length ? `<span class="sp-p-nedenler">${o.nedenler.slice(0, 4).map(n => `<span>${esc(n)}</span>`).join("")}</span>` : ""}
        ${(o.kumeler || []).length ? `<span class="cipler">${o.kumeler.slice(0, 3).map(k => `<span class="cip">${esc(kumeAdi(k))}</span>`).join("")}</span>` : ""}
        ${o.risk ? `<span class="sp-p-risk">${ik("uyari")}<span>Risk kaydı: ${esc(o.risk_not || "kamu ilanlarında adı geçiyor")}</span></span>` : ""}
      </span></label>
      ${hesapDug ? `<button class="dug kucuk sp-p-oneri-hesap" type="button" data-sp-hesap-ac="${esc(o.anahtar)}" data-sp-ad="${esc(o.ad)}">${ik("anahtar")} Hesap aç</button>` : ""}
    </li>`;
  }
  function oneriAc(g, onceki = {}) {
    const P = g.P, kap = modalSP("Firma öner ve davet et", `${P.kod} · ${P.baslik}`, S.iskelet(4));
    const st = { secim: new Set(onceki.secim || []), cevap_son: onceki.cevap_son || gunEkle(bugun(), 3), notu: onceki.notu || "", ek: onceki.ek || [] };
    const durumAl = () => {
      const f = $(".sp-p-oneri-form", kap() || document.createElement("div"));
      if (f) { st.cevap_son = f.elements.cevap_son.value; st.notu = f.elements.notu.value; }
      return { secim: [...st.secim], cevap_son: st.cevap_son, notu: st.notu, ek: st.ek };
    };
    async function yukle(yeniden) {
      let r;
      try { r = await api(pyol(g.id, `/oneriler?yenile=${yeniden ? 1 : 0}`)); }
      catch (e) {
        const k = kap();
        if (!k) return;
        k.innerHTML = `${bosDurum("Öneriler alınamadı.", e.message)}<div class="m-linkler"><button class="dug" type="button" data-sp-oneri-tekrar>${ik("yenile")} Tekrar dene</button></div>`;
        $("[data-sp-oneri-tekrar]", k).onclick = () => { k.innerHTML = S.iskelet(4); yukle(yeniden); };
        return;
      }
      // Elle eklenenlerin hesap ve davet durumu tazelenir (hesap yeni açılmış olabilir).
      st.ek = await Promise.all(st.ek.map(o => elleAl(o.anahtar).catch(() => o)));
      if (kap()) ciz(r);
    }
    const elleAl = async a => (await api(pyol(g.id, `/firma-ekle?anahtar=${encodeURIComponent(a)}`))).firma;
    function ciz(r) {
      const k = kap(), oneri = r.oneriler || [], onerilen = new Set(oneri.map(o => o.anahtar));
      st.ek = st.ek.filter(o => !onerilen.has(o.anahtar));
      const l = [...st.ek, ...oneri], enCok = Math.max(1, ...l.map(o => Number(o.puan) || 0));
      const secilir = new Set(l.filter(o => o.hesap_var && !o.davetli).map(o => o.anahtar));
      st.secim = new Set([...st.secim].filter(a => secilir.has(a)));
      k.innerHTML = `<form class="form-iz sp-p-oneri-form" novalidate>
        <div class="sp-p-oneri-ust"><span class="kucuk">${r.kaynak === "ai" ? "Yapay zekâ incelemesine" : "Kural taramasına"} göre ${sayi(oneri.length)} firma önerildi. Listede olmayan firmayı da ekleyebilirsin.</span>
          <span class="sp-p-oneri-dug"><button class="dug kucuk" type="button" data-sp-oneri-ekle>${ik("ara")} Başka firma ekle</button><button class="dug kucuk hayalet" type="button" data-sp-oneri-yenile>${ik("yenile")} Yeniden hesapla</button></span></div>
        ${l.length > 6 ? `<div class="ara-kutu">${ik("ara")}<input class="g" type="search" placeholder="Listede ara" aria-label="Önerilerde ara" data-sp-oneri-ara></div>` : ""}
        ${l.length ? `<ul class="sp-p-oneriler tam">${l.map(o => oneriSatir(o, enCok, st.secim.has(o.anahtar))).join("")}</ul>` : S.bos("Uygun firma bulunamadı", "“Başka firma ekle” ile rehberden kendin seç ya da kalemleri netleştirip yeniden hesapla.", "fabrika")}
        <div class="izgara i2 sp-p-oneri-ayar">
          <label class="alan-g">Cevap son tarihi<input class="g" type="date" name="cevap_son" min="${bugun()}" value="${esc(st.cevap_son)}"></label>
          <label class="alan-g"><span>Firmalara not <small class="kucuk">(isteğe bağlı)</small></span><textarea class="g" name="notu" rows="1" maxlength="1000" placeholder="Örn. numune isteniyorsa belirt">${esc(st.notu)}</textarea></label>
        </div>
        <p class="mesaj" role="alert" data-sp-hata></p>
        <div class="sp-p-modal-alt sp-p-oneri-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit" data-sp-gonder></button></div>
      </form>`;
      const f = $("form", k), gonder = $("[data-sp-gonder]", f);
      const say = () => { const n = st.secim.size; gonder.innerHTML = `${ik("gonder")} ${n ? `${sayi(n)} firmaya davet gönder` : "Önce firma seç"}`; gonder.disabled = !n; };
      say();
      f.addEventListener("change", e => {
        const c = e.target.closest('input[type="checkbox"]');
        if (!c) return;
        if (c.checked) st.secim.add(c.value); else st.secim.delete(c.value);
        say();
      });
      $("[data-sp-oneri-ara]", f)?.addEventListener("input", e => {
        const q = trKucuk(e.target.value.trim());
        $$(".sp-p-oneriler > li", f).forEach(li => { li.hidden = Boolean(q) && !li.dataset.spAd.includes(q); });
      });
      $("[data-sp-oneri-ekle]", f).onclick = () => firmaSec({
        baslik: "Başka firma ekle", alt: "OSTİM rehberindeki bütün firmalarda ara.", haric: l.map(o => o.anahtar),
        sec: async x => {
          const o = await elleAl(x.anahtar);
          if (!kap()) return;
          durumAl();
          st.ek = [o, ...st.ek.filter(y => y.anahtar !== o.anahtar)];
          if (o.hesap_var && !o.davetli) st.secim.add(o.anahtar);
          ciz(r);
          if (o.davetli) tost(`${o.ad} zaten davetli.`);
          else tost(o.hesap_var ? `${o.ad} eklendi ve seçildi.` : `${o.ad} eklendi. Davet için önce portal hesabını aç.`);
        },
      });
      $("[data-sp-oneri-yenile]", f).onclick = () => { durumAl(); k.innerHTML = S.iskelet(4); yukle(true); };
      f.addEventListener("click", e => {
        const h = e.target.closest("[data-sp-hesap-ac]");
        if (!h) return;
        const durum = durumAl();
        durum.secim.push(h.dataset.spHesapAc);   // hesabı açılırsa dönüşte seçili gelir
        firmaHesap({ anahtar: h.dataset.spHesapAc, ad: h.dataset.spAd }, { geri: () => oneriAc(g, durum) });
      });
      f.addEventListener("submit", async e => {
        e.preventDefault();
        const hataEl = $("[data-sp-hata]", f), cevap_son = f.elements.cevap_son.value, notu = f.elements.notu.value.trim();
        if (!st.secim.size) return mesaj(hataEl, "En az bir firma seç.");
        if (!cevap_son || cevap_son < bugun()) { mesaj(hataEl, "Cevap son tarihi bugün ya da sonrası olmalı."); f.elements.cevap_son.focus(); return; }
        if (notu.length > 1000) return mesaj(hataEl, "Not en çok 1000 karakter olabilir.");
        await islem(gonder, async () => {
          const r = await post(pyol(g.id, "/davet"), { firmalar: JSON.stringify([...st.secim]), cevap_son, notu });
          if (kap()) modal.close();
          tost(r.eklenen ? `${sayi(r.eklenen)} firmaya davet gönderildi.` : "Davetler güncellendi.");
          if (g.kapali) return;
          if (r.davetler) g.P.davetler = r.davetler;
          if (g.sekme !== "konsorsiyum") sekmeGec(g, "konsorsiyum");
          await yenile(g, { zorla: true });
        }, { bekle: "Gönderiliyor", hataEl });
      });
    }
    yukle(false);
  }

  // ---------------- firma adına cevap ----------------
  function cevapAc(g, d) {
    const P = g.P, b = pb(g), mevcut = new Map((d.kalemler || []).map(x => [x.kalem_id, x])), yok = d.durum === "ret", sonra = d.durum === "sonra";
    const payli = (d.kalemler || []).some(x => Number(x.atanan) > 0);
    const kap = modalSP("Firma adına cevap", `${d.firma_ad} · ${P.kod}`, `<form class="form-iz sp-p-cevap-form" novalidate>
      <p class="kucuk">Firma telefonla ya da e-postayla cevap verdiyse buraya gir; cevap “OSTİM girdi” notuyla kaydedilir.</p>
      <div class="secim sp-p-secim3" role="radiogroup" aria-label="Firmanın kararı">
        <label><input type="radio" name="karar" value="var"${yok || sonra ? "" : " checked"}><div><b>Varım</b><span>İşin tamamını ya da bir kısmını alabilir</span></div></label>
        <label><input type="radio" name="karar" value="sonra"${sonra ? " checked" : ""}><div><b>Şu tarihten sonra</b><span>Şu an dolu, verdiği tarihten sonra yapar</span></div></label>
        <label><input type="radio" name="karar" value="yok"${yok ? " checked" : ""}><div><b>Yokum</b><span>Bu işi alamıyor</span></div></label>
      </div>
      ${d.durum === "kabul" && d.baslar ? `<p class="sp-p-not" data-sp-baslar-not>${ik("bilgi")}<span>Firma en erken ${esc(tarihte(d.baslar))} başlayacak. “Varım” ile kaydedersen bu tarih silinir; kalsın istersen “Şu tarihten sonra”yı seç.</span></p>` : ""}
      <div class="sp-p-sonra-alan" data-sp-sonra${sonra ? "" : " hidden"}>
        <label class="alan-g">En erken ne zaman başlar?<input class="g" type="date" name="baslar" min="${bugun()}" max="${gunEkle(bugun(), 730)}" value="${esc(d.baslar || "")}" aria-describedby="sp-p-sonra-i"></label>
        <small class="kucuk" id="sp-p-sonra-i">Teslim tarihleri bu günden önce olamaz. Sen tarihi kabul edene kadar firmaya iş verilemez.${payli ? " Daha önce verilen iş geri alınır." : ""}</small>
      </div>
      <div class="sp-p-ck-liste" data-sp-var${yok ? " hidden" : ""}>${(P.kalemler || []).map(x => {
        const c = mevcut.get(x.id) || {};
        return `<fieldset class="kutu-f sp-p-ck" data-kalem="${esc(x.id)}" data-miktar="${esc(x.miktar)}" data-ad="${esc(x.ad)}"><legend>${esc(x.ad)} · ${sayi(x.miktar)} ${esc(x.birim)}</legend>
          <div class="sp-p-ck-iz">
            <label class="alan-g">Yapabileceği (${esc(x.birim || "adet")})<input class="g" name="adet" type="number" inputmode="decimal" min="0" max="${esc(x.miktar)}" step="any" value="${esc(girdi(c.adet))}" placeholder="0"></label>
            <label class="alan-g">Birim fiyat (${esc(pbAd(b))})<input class="g" name="birim_fiyat" type="number" inputmode="decimal" min="0" step="any" value="${esc(girdi(c.birim_fiyat))}"></label>
            <label class="alan-g">Bitirme tarihi<input class="g" name="teslim" type="date" min="${bugun()}" value="${esc(c.teslim || "")}"></label>
          </div><small class="kucuk" data-sp-ck-tutar></small></fieldset>`;
      }).join("")}</div>
      <div class="form-iz" data-sp-yok${yok ? "" : " hidden"}>
        <div class="f-cipler" role="group" aria-label="Hazır sebepler">${RET_SEBEP.map(s => `<button type="button" class="f-cip" data-sp-sebep="${esc(s)}">${esc(s)}</button>`).join("")}</div>
        <label class="alan-g">Sebep<textarea class="g" name="sebep" rows="2" maxlength="500">${esc(d.ret_sebep || "")}</textarea></label>
      </div>
      <label class="alan-g"><span>Not <small class="kucuk">(isteğe bağlı)</small></span><textarea class="g" name="notu" rows="2" maxlength="1000">${esc((yok ? "" : d.ret_sebep) || "")}</textarea></label>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit">${ik("tik")} Cevabı kaydet</button></div>
    </form>`);
    const f = $("form", kap()), hataEl = $("[data-sp-hata]", f);
    const tutarYaz = fs => {
      const a = sayiOku(fs.elements.adet.value), p = sayiOku(fs.elements.birim_fiyat.value);
      $("[data-sp-ck-tutar]", fs).textContent = a > 0 && p > 0 ? `Tutar: ${para(a * p, b)}` : "";
    };
    $$(".sp-p-ck", f).forEach(tutarYaz);
    f.addEventListener("change", e => {
      if (e.target.name !== "karar" && e.target.name !== "baslar") return;
      const k = f.elements.karar.value, n = $("[data-sp-baslar-not]", f), bas = k === "sonra" ? f.elements.baslar.value : "";
      $("[data-sp-var]", f).hidden = k === "yok";
      $("[data-sp-sonra]", f).hidden = k !== "sonra";
      $("[data-sp-yok]", f).hidden = k !== "yok";
      if (n) n.hidden = k !== "var";
      $$('[name="teslim"]', f).forEach(i => { i.min = bas > bugun() ? bas : bugun(); });
    });
    f.addEventListener("input", e => { e.target.removeAttribute("aria-invalid"); const fs = e.target.closest(".sp-p-ck"); if (fs) tutarYaz(fs); });
    f.addEventListener("click", e => { const s = e.target.closest("[data-sp-sebep]"); if (s) { f.elements.sebep.value = s.dataset.spSebep; f.elements.sebep.focus(); } });
    f.addEventListener("submit", async e => {
      e.preventDefault();
      const karar = f.elements.karar.value, notu = f.elements.notu.value.trim(), veri = { karar, notu };
      const hata = (el, m) => { mesaj(hataEl, m); el?.setAttribute("aria-invalid", "true"); el?.focus(); };
      if (karar !== "yok") {
        const l = [], ileri = karar === "sonra", ilk = ileri ? f.elements.baslar.value : bugun();
        if (ileri && (!ilk || ilk < bugun())) return hata(f.elements.baslar, "Firmanın başlayabileceği günü seç (bugün ya da sonrası).");
        for (const fs of $$(".sp-p-ck", f)) {
          const el = fs.elements, ad = fs.dataset.ad, adet = sayiOku(el.adet.value), miktar = Number(fs.dataset.miktar);
          if (adet < 0 || adet > miktar + 1e-9) return hata(el.adet, `${ad}: adet 0 ile ${sayi(miktar)} arasında olmalı.`);
          if (!adet) continue;
          const fiyat = sayiOku(el.birim_fiyat.value);
          if (!(fiyat > 0 && fiyat <= 1e9)) return hata(el.birim_fiyat, `${ad}: birim fiyat 0'dan büyük olmalı.`);
          if (!el.teslim.value || el.teslim.value < ilk) return hata(el.teslim, `${ad}: teslim tarihi ${ileri ? S.tarih(ilk) : "bugün"} ya da sonrası olmalı.`);
          l.push({ kalem_id: Number(fs.dataset.kalem), adet, birim_fiyat: fiyat, teslim: el.teslim.value });
        }
        if (!l.length) return hata($(".sp-p-ck input", f), `${ileri ? "“Şu tarihten sonra”" : "“Varım”"} için en az bir kalemde adet gir.`);
        veri.kalemler = JSON.stringify(l);
        if (ileri) veri.baslar = ilk;
      } else {
        const sebep = f.elements.sebep.value.trim();
        if (sebep.length < 3 || sebep.length > 500) return hata(f.elements.sebep, "Sebep 3–500 karakter olmalı.");
        veri.sebep = sebep;
      }
      if (notu.length > 1000) return hata(f.elements.notu, "Not en çok 1000 karakter olabilir.");
      await islem($('button[type="submit"]', f), async () => {
        await post(`/api/panel/davet/${d.id}/cevap`, veri);
        if (kap()) modal.close();
        tost(`${d.firma_ad} adına cevap kaydedildi.`);
        await yenile(g, { zorla: true });
      }, { bekle: "Kaydediliyor", hataEl });
    });
  }

  // ---------------- firma panel hesabı ----------------
  function sifreGoster(b) {
    const i = b.parentElement.querySelector("input"), ac = i.type === "password";
    i.type = ac ? "text" : "password";
    b.setAttribute("aria-pressed", String(ac));
    b.setAttribute("aria-label", ac ? "Şifreyi gizle" : "Şifreyi göster");
    b.title = b.getAttribute("aria-label");
    b.innerHTML = ik(ac ? "gozkapali" : "goz");
  }
  function hesapDugmeYaz(btn, h) {
    if (btn?.isConnected) btn.innerHTML = `${ik("anahtar")} ${h ? (h.aktif ? "Panel hesabı açık" : "Panel hesabı kapalı") : "Panel kullanıcısı aç"}`;
  }
  function hesapDegisti(anahtar, h) {
    D.hesap.set(anahtar, h || null);
    if (D.hesapDugme?.anahtar === anahtar) hesapDugmeYaz(D.hesapDugme.btn, h);
  }
  async function firmaHesapDugme(btn, f) {
    if (!btn || !f?.anahtar) return;
    D.hesapDugme = { btn, anahtar: f.anahtar };
    if (D.hesap.has(f.anahtar)) { hesapDugmeYaz(btn, D.hesap.get(f.anahtar)); return; }
    try {
      const r = await api("/api/panel/firma-hesap?anahtar=" + encodeURIComponent(f.anahtar));
      D.hesap.set(f.anahtar, r.hesap || null);
      hesapDugmeYaz(btn, r.hesap);
    } catch {}
  }
  async function firmaHesap(f, { geri } = {}) {
    if (!f?.anahtar) return;
    if (!BEN?.admin) { tost("Firma hesaplarını yalnız yöneticiler yönetebilir.", true); return; }
    const kap = modalSP("Firma panel hesabı", f.ad || "", S.iskelet(3));
    const geriDug = geri ? `<button class="dug hayalet" type="button" data-sp-hesap-geri>${ik("geri")} Önerilere dön</button><span class="sp-p-esnek"></span>` : "";
    let r;
    try { r = await api("/api/panel/firma-hesap?anahtar=" + encodeURIComponent(f.anahtar)); }
    catch (e) {
      const k = kap();
      if (k) k.innerHTML = `${bosDurum("Hesap bilgisi alınamadı.", e.message)}<div class="sp-p-modal-alt">${geriDug}<button class="dug" type="button" data-kapat>Kapat</button></div>`;
      if (k && geri) $("[data-sp-hesap-geri]", k).onclick = geri;
      return;
    }
    const k = kap();
    if (!k) return;
    hesapDegisti(f.anahtar, r.hesap);
    if (r.portal_url) D.portalUrl = r.portal_url;
    $("#m-alt").textContent = r.firma_ad || f.ad || "";
    const portal = portalAdres(r.portal_url);
    let hesap = r.hesap;
    const acForm = () => `<form class="form-iz sp-p-hesap-form" novalidate>
      <p class="kucuk">Firma bu hesapla portala girip davetleri görür, cevap verir ve mesajlaşır. İlk girişte şifresini değiştirmesi istenir.</p>
      <label class="alan-g">Kullanıcı adı<input class="g" name="kullanici_adi" maxlength="32" autocomplete="off" autocapitalize="none" spellcheck="false" value="${esc(r.oneri_kullanici || "")}" aria-describedby="sp-p-ka-i"><small class="kucuk" id="sp-p-ka-i">Küçük harf, rakam, nokta, alt çizgi ya da tire; 3–32 karakter.</small></label>
      <div class="alan-g"><label for="sp-p-ilk-sifre">İlk şifre</label><span class="sp-p-sifre"><input class="g" id="sp-p-ilk-sifre" name="sifre" type="password" autocomplete="new-password" spellcheck="false" maxlength="128" value="${esc(sifreUret())}"><button class="sp-ikon-dug kucuk" type="button" data-sp-goster aria-pressed="false" aria-label="Şifreyi göster" title="Şifreyi göster">${ik("goz")}</button><button class="dug kucuk" type="button" data-sp-oner>${ik("yenile")} Yeni öner</button></span></div>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-modal-alt">${geriDug}<button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit">${ik("anahtar")} Hesabı aç</button></div>
    </form>`;
    const varGorunum = h => `<dl class="sp-p-dl">
        <dt>Kullanıcı adı</dt><dd><b>${esc(h.kullanici_adi)}</b></dd>
        <dt>Durum</dt><dd>${h.aktif ? '<span class="cip yesil">Açık</span>' : '<span class="cip kirmizi">Kapalı</span>'}${h.sifre_degismeli ? ' <span class="cip amber">İlk şifre henüz değiştirilmedi</span>' : ""}</dd>
        <dt>Son giriş</dt><dd>${h.son_giris ? esc(S.tarihSaat(h.son_giris)) : "Henüz giriş yapmadı"}</dd>
        <dt>Açılış</dt><dd>${esc(S.tarihSaat(h.olusturma))}${h.olusturan ? ` · ${esc(h.olusturan)}` : ""}</dd>
        <dt>Portal</dt><dd><a href="${esc(portal)}" target="_blank" rel="noopener">${esc(portal)}</a></dd>
      </dl>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-modal-alt">${geriDug}<button class="dug${h.aktif ? " sp-p-tehlike" : ""}" type="button" data-sp-hesap-durum="${h.aktif ? 0 : 1}">${ik(h.aktif ? "kilit" : "anahtar")} ${h.aktif ? "Hesabı kapat" : "Hesabı aç"}</button><button class="dug ana" type="button" data-sp-sifirla>${ik("yenile")} Şifre sıfırla</button></div>`;
    const bilgiBlok = (kullanici, sifre) => {
      const metin = `Portal: ${portal}\nKullanıcı adı: ${kullanici}\nİlk şifre: ${sifre}\nİlk girişte şifreyi değiştirmeniz istenecek.`;
      return `<div class="form-iz"><div class="uyari mavi">${ik("bilgi")}<div>Bu bilgileri firmaya ilet. Şifre bir daha gösterilmez.</div></div>
        <pre class="sp-p-blok" tabindex="0" aria-label="Giriş bilgileri">${esc(metin)}</pre>
        <div class="sp-p-modal-alt">${geriDug}<button class="dug" type="button" data-sp-kopyala="${esc(metin)}">${ik("kopyala")} Kopyala</button><button class="dug ana" type="button" data-kapat>Tamam</button></div></div>`;
    };
    const ciz = (html, odak) => { k.innerHTML = html; kopyaBagla(k, "Giriş bilgileri kopyalandı."); if (odak) $(odak, k)?.focus(); };
    ciz(hesap ? varGorunum(hesap) : acForm());
    k.addEventListener("click", async e => {
      const t = e.target;
      if (t.closest("[data-sp-hesap-geri]")) { geri(); return; }
      const gs = t.closest("[data-sp-goster]"); if (gs) { sifreGoster(gs); return; }
      if (t.closest("[data-sp-oner]")) {
        const i = $('[name="sifre"]', k), gd = $("[data-sp-goster]", k);
        i.value = sifreUret();
        if (i.type === "password" && gd) sifreGoster(gd);
        return;
      }
      const sf = t.closest("[data-sp-sifirla]");
      if (sf) {
        if (!await S.onay({ baslik: "Şifre sıfırlansın mı?", metin: "Firmanın açık oturumları kapanır. Yeni ilk şifreyi firmaya iletmen gerekir.", evet: "Şifreyi sıfırla" })) return;
        const sifre = sifreUret();
        await islem(sf, async () => {
          hesap = (await post("/api/panel/firma-hesap/sifirla", { anahtar: f.anahtar, sifre })).hesap || hesap;
          hesapDegisti(f.anahtar, hesap);
          ciz(bilgiBlok(hesap.kullanici_adi, sifre), "[data-sp-kopyala]");
          tost("Şifre sıfırlandı.");
        }, { bekle: "Sıfırlanıyor", hataEl: $("[data-sp-hata]", k) });
        return;
      }
      const hd = t.closest("[data-sp-hesap-durum]");
      if (hd) {
        const aktif = hd.dataset.spHesapDurum === "1";
        if (!aktif && !await S.onay({ baslik: "Hesap kapatılsın mı?", metin: "Firma portala giremez; açık oturumları kapanır. Hesabı istediğinde yeniden açabilirsin.", evet: "Hesabı kapat", tehlike: true })) return;
        await islem(hd, async () => {
          hesap = (await post("/api/panel/firma-hesap/durum", { anahtar: f.anahtar, aktif: aktif ? 1 : 0 })).hesap || { ...hesap, aktif };
          hesapDegisti(f.anahtar, hesap);
          ciz(varGorunum(hesap), "[data-sp-hesap-durum]");
          tost(aktif ? "Hesap açıldı." : "Hesap kapatıldı.");
        }, { bekle: aktif ? "Açılıyor" : "Kapatılıyor", hataEl: $("[data-sp-hata]", k) });
      }
    });
    k.addEventListener("submit", async e => {
      e.preventDefault();
      const fo = e.target, hataEl = $("[data-sp-hata]", fo), ka = fo.elements.kullanici_adi, si = fo.elements.sifre;
      const kullanici = ka.value.trim().toLowerCase(), sifre = si.value;
      if (!KULLANICI_RE.test(kullanici)) { mesaj(hataEl, "Kullanıcı adı 3–32 karakter olmalı; küçük harf ya da rakamla başlamalı, yalnız a-z, 0-9, nokta, alt çizgi ve tire içerebilir."); ka.setAttribute("aria-invalid", "true"); ka.focus(); return; }
      if (sifre.length < 8 || sifre.length > 128) { mesaj(hataEl, "Şifre 8–128 karakter olmalı."); si.setAttribute("aria-invalid", "true"); si.focus(); return; }
      await islem($('button[type="submit"]', fo), async () => {
        hesap = (await post("/api/panel/firma-hesap", { anahtar: f.anahtar, kullanici_adi: kullanici, sifre })).hesap;
        hesapDegisti(f.anahtar, hesap);
        $("#m-baslik").textContent = "Hesap açıldı";
        ciz(bilgiBlok(kullanici, sifre), "[data-sp-kopyala]");
      }, { bekle: "Açılıyor", hataEl });
    });
  }

  // ---------------- ayarlar ----------------
  async function ayarAc() {
    if (!BEN?.admin) return;
    const kap = modalSP("Sipariş portalı ayarları", "E-posta, WhatsApp, portal adresi ve havale hesabı", S.iskelet(4));
    let a;
    try { a = await api("/api/panel/sp-ayar"); }
    catch (e) { const k = kap(); if (k) k.innerHTML = bosDurum("Ayarlar alınamadı.", e.message); return; }
    const k = kap();
    if (!k) return;
    D.portalUrl = a.portal_url || "";
    const e = a.eposta || {}, w = a.whatsapp || {}, h = a.havale || {}, r = a.kurallar || {};
    k.innerHTML = `<form class="form-iz sp-p-ayar" novalidate>
      <fieldset class="kutu-f"><legend>E-posta</legend>
        <label class="anahtar"><input type="checkbox" name="eposta_acik"${e.acik ? " checked" : ""}> E-posta bildirimleri açık</label>
        <div class="izgara i2">
          <label class="alan-g">Gmail adresi<input class="g" name="adres" type="email" autocomplete="off" spellcheck="false" value="${esc(e.adres || "")}" placeholder="ornek@gmail.com"></label>
          <label class="alan-g">Gönderen adı<input class="g" name="ad" maxlength="80" value="${esc(e.ad || "")}" placeholder="OSTİM Sipariş"></label>
        </div>
        <div class="alan-g"><label for="sp-p-uyg-sifre">Uygulama şifresi</label><span class="sp-p-sifre"><input class="g" id="sp-p-uyg-sifre" name="sifre" type="password" autocomplete="new-password" spellcheck="false" maxlength="64" placeholder="${e.sifre_var ? "Kayıtlı" : "16 haneli Gmail uygulama şifresi"}" aria-describedby="sp-p-uyg-i"><button class="sp-ikon-dug kucuk" type="button" data-sp-goster aria-pressed="false" aria-label="Şifreyi göster" title="Şifreyi göster">${ik("goz")}</button></span><small class="kucuk" id="sp-p-uyg-i">Boş bırakırsan kayıtlı şifre korunur.</small></div>
        ${e.sifre_var ? '<label class="anahtar"><input type="checkbox" name="sifre_sil"> Kayıtlı şifreyi sil</label>' : ""}
        <label class="alan-g">OSTİM bildirim adresi<input class="g" name="ostim_eposta" type="email" autocomplete="off" spellcheck="false" value="${esc(e.ostim_eposta || "")}" placeholder="Yeni talepler ve kararlar bu adrese de gider"></label>
        <p class="kucuk">Bugün gönderilen: <b>${sayi(e.bugun)}</b> / ${sayi(e.gunluk_sinir)}${e.bekleyen ? ` · kuyrukta ${sayi(e.bekleyen)}` : ""}</p>
        <div class="sp-p-dene"><input class="g" name="alici" type="email" autocomplete="off" aria-label="Deneme alıcısı" placeholder="Deneme alıcısı (boşsa Gmail adresi)"><button class="dug" type="button" data-sp-dene>${ik("gonder")} Deneme e-postası gönder</button></div>
        <p class="mesaj" role="status" data-sp-dene-sonuc></p>
      </fieldset>
      <fieldset class="kutu-f"><legend>WhatsApp</legend>
        <label class="anahtar"><input type="checkbox" name="wa_acik"${w.acik ? " checked" : ""}> WhatsApp bildirimleri açık</label>
        <div class="isik ${w.bagli ? "acik" : "kapali"}"><i></i><span>${w.bagli ? "Bağlı" : "Bağlı değil"}${w.hitap ? ` · Hitap: ${esc(w.hitap)}` : ""}</span></div>
        <p class="kucuk">Firma ve müşterilere bugün giden: <b>${sayi(w.bugun || 0)}</b>${w.bekleyen ? ` · sırada ${sayi(w.bekleyen)}` : ""}${w.hata ? ` · gitmeyen ${sayi(w.hata)}` : ""}</p>
      </fieldset>
      <fieldset class="kutu-f"><legend>Portal</legend>
        <label class="alan-g">Portal adresi<input class="g" name="portal_url" type="url" inputmode="url" spellcheck="false" value="${esc(a.portal_url || "")}" placeholder="${esc(location.origin)}"><small class="kucuk">Müşteri ve firmalara giden bağlantılar bu adresle kurulur: ${esc(portalAdres(a.portal_url))}</small></label>
      </fieldset>
      <fieldset class="kutu-f"><legend>Süreler</legend>
        <label class="alan-g">İtiraz süresi (iş günü)<input class="g" name="itiraz_gun" type="number" min="0" max="60" step="1" value="${Number(r.itiraz_gun) || 0}"><small class="kucuk">Müşteri teslimden sonra bu kadar iş günü içinde sorun bildirebilir. Hafta sonu ve resmî tatil sayılmaz. 0 ise süre yoktur. Satış şartına yazmadan önce avukata göster.</small></label>
        <label class="alan-g">Ek tatil günleri<input class="g" name="ek_tatil" autocomplete="off" value="${esc((r.ek_tatil || []).join(", "))}" placeholder="2027-01-04, 2029-02-14"><small class="kucuk">Resmî tatiller ve 2028 sonuna kadar bayramlar hazır. İdari izinleri buraya yaz.</small></label>
        <label class="alan-g">Sıradaki firma için bekleme (mesai saati)<input class="g" name="sira_saat" type="number" min="0" max="100" step="0.5" value="${Number(r.sira_saat) || 0}"><small class="kucuk">Firma bu sürede cevap vermezse listedeki sıradaki firma önerilir. Mesai 08:00–18:00. 0 ise kapalı.</small></label>
        <label class="anahtar"><input type="checkbox" name="sira_oto"${r.sira_oto ? " checked" : ""}> Bana sormadan sıradaki firmayı davet et</label>
      </fieldset>
      <fieldset class="kutu-f"><legend>Havale hesabı</legend>
        <p class="kucuk">Müşteri teklifi onaylayınca bu hesabı görür. IBAN boşsa ödeme bilgisi gösterilmez.</p>
        <label class="alan-g">IBAN<input class="g" name="iban" maxlength="40" autocomplete="off" spellcheck="false" value="${esc(h.iban || "")}" placeholder="TR…"></label>
        <div class="izgara i2">
          <label class="alan-g">Hesap sahibi<input class="g" name="hesap_ad" maxlength="120" value="${esc(h.hesap_ad || "")}"></label>
          <label class="alan-g">Banka<input class="g" name="banka" maxlength="80" value="${esc(h.banka || "")}"></label>
        </div>
        <label class="alan-g">Peşinat (%)<input class="g" name="pesinat" type="number" min="0" max="100" step="1" value="${Number(h.pesinat) || 0}"><small class="kucuk">0 ise istenmez. Üretimi durdurmaz, müşteriye başta ne kadar yatıracağını söyler.</small></label>
      </fieldset>
      <p class="mesaj" role="alert" data-sp-hata></p>
      <div class="sp-p-modal-alt"><button class="dug" type="button" data-kapat>Vazgeç</button><button class="dug ana" type="submit">${ik("tik")} Kaydet</button></div>
    </form>`;
    const f = $("form", k), el = f.elements;
    f.addEventListener("click", async ev => {
      const gs = ev.target.closest("[data-sp-goster]");
      if (gs) { sifreGoster(gs); return; }
      const dn = ev.target.closest("[data-sp-dene]");
      if (!dn) return;
      const sonuc = $("[data-sp-dene-sonuc]", f), alici = el.alici.value.trim();
      if (alici && !EPOSTA_RE.test(alici)) { mesaj(sonuc, "Alıcı adresi geçersiz."); el.alici.focus(); return; }
      await islem(dn, async () => {
        const r = await post("/api/panel/sp-ayar/dene", { alici });
        mesaj(sonuc, r.ok ? `Deneme e-postası gönderildi (${alici || e.adres || "Gmail adresi"}). Kayıtlı ayarlar kullanıldı.` : `Gönderilemedi: ${r.hata || "bilinmeyen hata"}`, r.ok ? "tamam" : "hata");
      }, { bekle: "Gönderiliyor", hataEl: sonuc });
    });
    f.addEventListener("input", ev => ev.target.removeAttribute("aria-invalid"));
    f.addEventListener("submit", async ev => {
      ev.preventDefault();
      const hataEl = $("[data-sp-hata]", f), adres = el.adres.value.trim(), ostim = el.ostim_eposta.value.trim(), url = el.portal_url.value.trim();
      const sifre = el.sifre.value.replace(/\s+/g, ""), sil = Boolean(el.sifre_sil?.checked);
      const hata = (i, m) => { mesaj(hataEl, m); i.setAttribute("aria-invalid", "true"); i.focus(); };
      if (adres && !EPOSTA_RE.test(adres)) return hata(el.adres, "Gmail adresi geçersiz.");
      if (ostim && !EPOSTA_RE.test(ostim)) return hata(el.ostim_eposta, "OSTİM bildirim adresi geçersiz.");
      if (url && !/^https?:\/\/[^\s/?#]+/i.test(url)) return hata(el.portal_url, "Portal adresi http:// ya da https:// ile başlamalı.");
      if (el.eposta_acik.checked && (!adres || (!sifre && (!e.sifre_var || sil)))) return hata(adres ? el.sifre : el.adres, "E-postayı açmak için Gmail adresi ve uygulama şifresi gerekli.");
      await islem($('button[type="submit"]', f), async () => {
        const y = await post("/api/panel/sp-ayar", {
          eposta_acik: el.eposta_acik.checked ? 1 : 0, adres, ad: el.ad.value.trim(), sifre, sifre_sil: sil ? 1 : 0,
          ostim_eposta: ostim, wa_acik: el.wa_acik.checked ? 1 : 0, portal_url: url,
          iban: el.iban.value.trim(), hesap_ad: el.hesap_ad.value.trim(), banka: el.banka.value.trim(), pesinat: el.pesinat.value || 0,
          itiraz_gun: el.itiraz_gun.value || 0, ek_tatil: el.ek_tatil.value.trim(), sira_saat: el.sira_saat.value || 0, sira_oto: el.sira_oto.checked ? 1 : 0,
        });
        D.portalUrl = y?.portal_url || "";
        if (kap()) modal.close();
        tost("Sipariş portalı ayarları kaydedildi.");
      }, { bekle: "Kaydediliyor", hataEl });
    });
  }

  // ---------------- dışa açılan ----------------
  const projeler = (sec, p = {}) => (p.id ? detay(sec, p) : liste(sec, p));
  window.SP = { projeler, baslat, okunmamis, zilSayiYaz, zilBolumEkle, firmaHesap, firmaHesapDugme,
    dinle, modal: modalSP, islem, odakKoru, resim, bugun, firmaSec };
})();
