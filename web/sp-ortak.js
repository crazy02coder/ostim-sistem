/* OSTİM sipariş portalı: panel ve portalın ortak arayüz parçaları (window.SPO). panel.js'e bağımlı değil. */
(() => {
  "use strict";

  const AZ = matchMedia("(prefers-reduced-motion: reduce)");
  const azHareket = () => AZ.matches;
  const bekle = ms => new Promise(r => setTimeout(r, ms));
  let SAYAC = 0;
  const yeniId = on => `${on}-${++SAYAC}`;
  const yerel = {
    al: k => { try { return localStorage.getItem(k); } catch { return null; } },
    yaz: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  };

  // ---------------- ikonlar ----------------
  const YENI_IK = {
    proje: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/><path d="M8 13h8M8 16.5h5"/>',
    zil: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
    zilkapali: '<path d="M8.7 3.4A6 6 0 0 1 18 8c0 3.1.6 5.2 1.3 6.6"/><path d="M17 17H3s3-2 3-9c0-.5.1-1 .2-1.5"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/><path d="m2 2 20 20"/>',
    ses: '<path d="M11 5 6 9H3v6h3l5 4Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.4 5.6a9 9 0 0 1 0 12.8"/>',
    sessiz: '<path d="M11 5 6 9H3v6h3l5 4Z"/><path d="m16 9 6 6M22 9l-6 6"/>',
    gonder: '<path d="M21 3 10 14"/><path d="M21 3 14.5 21l-4.5-7-7-4.5Z"/>',
    ek: '<path d="m21 11.5-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9"/>',
    saat: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    para: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.8"/><path d="M6 9.5v.01M18 14.5v.01"/>',
    kilit: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/><path d="M12 14.5v2"/>',
    anahtar: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.7 12.3 9.8-9.8"/><path d="m16 7 3 3M18.5 4.5l2 2"/>',
    kopyala: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    cop: '<path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="m5.5 6 1 14a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1l1-14"/><path d="M10 11v6M14 11v6"/>',
    duzenle: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16Z"/><path d="m13.5 6.5 4 4"/>',
    takvim: '<rect x="3" y="4.5" width="18" height="16" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/><path d="M7.5 13.5h.01M12 13.5h.01M16.5 13.5h.01M7.5 17h.01M12 17h.01"/>',
    paket: '<path d="M21 8 12 3 3 8v8l9 5 9-5Z"/><path d="m3 8 9 5 9-5M12 13v8"/><path d="m7.5 5.5 9 5"/>',
    anlasma: '<path d="m11 17 2 2a1 1 0 1 0 3-3"/><path d="m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.9-3.9a3 3 0 0 0-4.2 0l-.9.9a1 1 0 1 1-3-3l2.8-2.8a5.8 5.8 0 0 1 7.1-.9l.5.3a2 2 0 0 0 1.4.3L21 4"/><path d="m21 3 1 11h-2"/><path d="M3 3 2 14l6.5 6.5a1 1 0 1 0 3-3"/><path d="M3 4h8"/>',
    parilti: '<path d="M12 3c.6 4.2 2.8 6.4 7 7-4.2.6-6.4 2.8-7 7-.6-4.2-2.8-6.4-7-7 4.2-.6 6.4-2.8 7-7Z"/><path d="M19 2.5v4M17 4.5h4"/>',
    yukle: '<path d="M12 15V3"/><path d="m7 8 5-5 5 5"/><path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
    indir: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
    goz: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    gozkapali: '<path d="M10.6 5.1A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-2.2 3.2"/><path d="M6.6 6.6A16.6 16.6 0 0 0 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="m2 2 20 20"/>',
    bina: '<rect x="4" y="2.5" width="16" height="19" rx="1.5"/><path d="M9 21.5v-4h6v4"/><path d="M8.5 6.5h.01M12 6.5h.01M15.5 6.5h.01M8.5 10h.01M12 10h.01M15.5 10h.01M8.5 13.5h.01M12 13.5h.01M15.5 13.5h.01"/>',
    fabrika: '<path d="M2 20V9.5l5 3v-3l5 3v-3l5 3V4h4v16Z"/><path d="M2 20h20"/><path d="M7 16h1.5M11.5 16H13M16 16h1.5"/>',
    liste: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
    gecmis: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7.5V12l3 2"/>',
    bayrak: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    masaustu: '<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    masaustukapali: '<path d="M17 17H4.5a2 2 0 0 1-2-2V6a2 2 0 0 1 1.3-1.9"/><path d="M8.5 4h11a2 2 0 0 1 2 2v9a2 2 0 0 1-.4 1.2"/><path d="M8 21h8M12 17v4"/><path d="m2 2 20 20"/>',
    resim: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
    ayar: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    asagi: '<path d="m6 9 6 6 6-6"/>',
    geri: '<path d="M19 12H5"/><path d="m12 19-7-7 7-7"/>',
    bilgi: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4.5M12 8h.01"/>',
    hata: '<circle cx="12" cy="12" r="9"/><path d="m15 9-6 6M9 9l6 6"/>',
    kamyon: '<path d="M2 6h12v11H2z"/><path d="M14 10h4l4 4v3h-8z"/><circle cx="7" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
    kamera: '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13.5" r="3.5"/>',
    takas: '<path d="M4 8h14"/><path d="m14 4 4 4-4 4"/><path d="M20 16H6"/><path d="m10 12-4 4 4 4"/>',
    gosterge: '<path d="M4.5 18.5a9 9 0 1 1 15 0"/><path d="m12 14 4-5"/><circle cx="12" cy="14" r="1.4"/>',
    cark: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/><circle cx="12" cy="12" r="6.4"/>',
    oynat: '<path d="M7 4.5v15l12-7.5Z"/>',
    yarim: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18Z" fill="currentColor" stroke="none"/>',
  };
  Object.assign(YENI_IK, {
    kod: '<path d="m8 7-5 5 5 5M16 7l5 5-5 5M13.5 4.5l-3 15"/>',
    cepte: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 18.5h3"/>',
    firca: '<path d="M14.5 4.5 19.5 9.5 10 19l-6 1 1-6Z"/><path d="m12 7 5 5"/>',
    film: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7.5 5v14M16.5 5v14M3 9.7h4.5M3 14.3h4.5M16.5 9.7H21M16.5 14.3H21"/>',
    katman: '<path d="m12 3 9 5-9 5-9-5Z"/><path d="m3 12.5 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
  });
  const TEMEL_IK = {
    kapat: '<path d="M6 6l12 12M18 6 6 18"/>',
    tik: '<path d="M20 6 9 17l-5-5"/>',
    ok: '<path d="m9 6 6 6-6 6"/>',
    arti: '<path d="M12 5v14M5 12h14"/>',
    uyari: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/>',
    belge: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/>',
    pdf: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/>',
    sohbet: '<path d="M21 12a8 8 0 0 1-11.8 7L3 21l2-6A8 8 0 1 1 21 12Z"/>',
  };
  const panelIk = () => { try { if (typeof IK === "object" && IK) return IK; } catch {} return window.IK || null; };
  const ik = (ad, sinif = "") => `<svg class="i ${sinif}" viewBox="0 0 24 24" aria-hidden="true">${YENI_IK[ad] || panelIk()?.[ad] || TEMEL_IK[ad] || ""}</svg>`;

  // ---------------- biçim ----------------
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NF = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
  const sayi = n => NF.format(Number(n) || 0);
  const PARA_NF = new Map();
  function para(n, birim = "TRY") {
    if (n === null || n === undefined || n === "" || !Number.isFinite(+n)) return "–";
    const v = +n, k = Number.isInteger(v) ? 0 : 2, cins = birim || "TRY", a = `${cins}:${k}`;
    if (!PARA_NF.has(a)) {
      try { PARA_NF.set(a, new Intl.NumberFormat("tr-TR", { style: "currency", currency: cins, minimumFractionDigits: k, maximumFractionDigits: k })); }
      catch { return `${sayi(v)} ${cins}`; }
    }
    return PARA_NF.get(a).format(v);
  }
  const boyut = b => { b = Number(b) || 0; if (b < 1024) return `${b} B`; if (b < 1048576) return `${sayi(Math.round(b / 1024))} KB`; return `${new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 }).format(b / 1048576)} MB`; };

  const TZ = "Europe/Istanbul";
  const KISA = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric", timeZone: TZ });
  const UZUN = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", timeZone: TZ });
  const SAAT = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
  const GUN_P = new Intl.DateTimeFormat("en-GB", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: TZ });
  function anNesne(x) {
    if (x === null || x === undefined || x === "") return null;
    if (typeof x === "number" || /^\d+(\.\d+)?$/.test(x)) { const n = +x; return new Date(n > 1e11 ? n : n * 1000); }
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(x);
    const d = m ? new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], 9)) : new Date(x);
    return isNaN(d) ? null : d;
  }
  const gunIso = (d = new Date()) => { const p = {}; GUN_P.formatToParts(d).forEach(x => { p[x.type] = x.value; }); return `${p.year}-${p.month}-${p.day}`; };
  const gunNo = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || "")); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / 864e5 : NaN; };
  const tarih = x => { const d = anNesne(x); return d ? KISA.format(d) : "–"; };
  const saat = x => { const d = anNesne(x); return d ? SAAT.format(d) : ""; };
  const tarihSaat = x => { const d = anNesne(x); return d ? `${KISA.format(d)} ${SAAT.format(d)}` : "–"; };
  function zaman(x) {
    const d = anNesne(x);
    if (!d) return "";
    const s = (Date.now() - d.getTime()) / 1000;
    if (s < 45) return "az önce";
    if (s < 3600) return `${Math.max(1, Math.round(s / 60))} dk önce`;
    if (s < 86400) return `${Math.round(s / 3600)} sa önce`;
    if (s < 86400 * 7) return `${Math.round(s / 86400)} gün önce`;
    return KISA.format(d);
  }
  function kalan(iso) {
    const g = typeof iso === "number" ? gunIso(anNesne(iso)) : iso;
    const hedef = gunNo(g);
    if (isNaN(hedef)) return null;
    const gun = Math.round(hedef - gunNo(gunIso()));
    if (gun < 0) return { gun, metin: `${-gun} gün geçti`, seviye: "gecti" };
    if (gun === 0) return { gun, metin: "Bugün son gün", seviye: "acil" };
    return { gun, metin: `${gun} gün kaldı`, seviye: gun <= 3 ? "yakin" : "normal" };
  }
  const KALAN_GORUNUM = { normal: ["", "takvim"], yakin: ["amber", "saat"], acil: ["kirmizi", "saat"], gecti: ["gecti", "uyari"] };
  function tarihCip(iso, etiket = "") {
    const k = kalan(iso);
    if (!k) return "";
    const [ton, ikon] = KALAN_GORUNUM[k.seviye], t = tarih(iso);
    return `<span class="cip sp-tc ${ton}" title="${esc(etiket ? `${etiket}: ${t}` : t)}">${ik(ikon)}${etiket ? `<span class="sp-tc-et">${esc(etiket)}</span>` : ""}<span>${esc(k.metin)}</span><span class="sp-sr">, ${esc(t)}</span></span>`;
  }

  // ---------------- durum ----------------
  const DURUM = {
    taslak: { ad: "Taslak", ton: "gri" },
    yeni: { ad: "Yeni", ton: "kirmizi" },
    incelemede: { ad: "İncelemede", ton: "mavi" },
    firmalara_soruldu: { ad: "Firmalara soruldu", ton: "amber" },
    teklif_musteride: { ad: "Teklif müşteride", ton: "mavi" },
    uretimde: { ad: "Üretimde", ton: "koyu" },
    tamamlandi: { ad: "Tamamlandı", ton: "yesil" },
    reddedildi: { ad: "Reddedildi", ton: "gri" },
    musteri_reddetti: { ad: "Müşteri reddetti", ton: "gri" },
    iptal: { ad: "İptal", ton: "gri" },
  };
  const DAVET = {
    bekliyor: { ad: "Cevap bekleniyor", ton: "amber" },
    kabul: { ad: "Varım", ton: "yesil" },
    ret: { ad: "Yokum", ton: "kirmizi" },
    geri_alindi: { ad: "Geri alındı", ton: "gri" },
    suresi_doldu: { ad: "Süresi doldu", ton: "gri" },
    sonra: { ad: "Şu tarihten sonra", ton: "mavi" },
  };
  // Üretim: payın durumu (renk) ve aşaması (nerede)
  const URETIM = {
    yetismiyor: { ad: "Yetişmiyor", ton: "kirmizi" },
    gecikti: { ad: "Gecikti", ton: "kirmizi" },
    riskli: { ad: "Riskli", ton: "amber" },
    yolunda: { ad: "Yolunda", ton: "yesil" },
    sevk: { ad: "Yola çıktı", ton: "mavi" },
    teslim: { ad: "Teslim edildi", ton: "yesil" },
  };
  const UASAMA = { bekliyor: "Başlamadı", uretimde: "Üretimde", hazir: "Hazır", sevk: "Yola çıktı", teslim: "Teslim edildi" };
  const YEDEK = {
    bekliyor: { ad: "Cevap bekleniyor", ton: "amber" },
    var: { ad: "Yaparım dedi", ton: "yesil" },
    yok: { ad: "Yapamam dedi", ton: "gri" },
    secildi: { ad: "İş verildi", ton: "yesil" },
    secilmedi: { ad: "Seçilmedi", ton: "gri" },
  };
  const KAPASITE = {
    bos: { ad: "Yer var", ton: "yesil" },
    doluyor: { ad: "Doluyor", ton: "amber" },
    dolu: { ad: "Dolu", ton: "kirmizi" },
  };
  const ASAMA = {
    cevap_bekleniyor: { ad: "Cevap bekleniyor", ton: "amber" },
    degerlendiriliyor: { ad: "Değerlendiriliyor", ton: "mavi" },
    teklif_gitti: { ad: "Teklif müşteride", ton: "mavi" },
    onaylandi: { ad: "Onaylandı", ton: "yesil" },
    tamamlandi: { ad: "Tamamlandı", ton: "yesil" },
    kapandi: { ad: "Kapandı", ton: "gri" },
  };
  const cip = (t, d) => `<span class="cip sp-durum${t && t.ton !== "gri" ? ` ${t.ton}` : ""}" data-durum="${esc(d)}">${esc(t ? t.ad : d || "–")}</span>`;
  const durumCip = d => cip(DURUM[d] || ASAMA[d], d);
  const davetCip = d => cip(DAVET[d], d);
  const uretimCip = d => cip(URETIM[d], d);
  const yedekCip = d => cip(YEDEK[d], d);
  const kapasiteCip = d => cip(KAPASITE[d], d);

  const ADIM_SR = { tamam: "tamamlandı", simdi: "şu an bu adımda", bekliyor: "sırada", iptal: "durdu" };
  function adimlar(liste, { mini = false } = {}) {
    const l = Array.isArray(liste) ? liste : [];
    if (!l.length) return "";
    const li = l.map((a, i) => {
      const d = ADIM_SR[a.durum] ? a.durum : "bekliyor";
      const im = d === "tamam" ? ik("tik") : d === "iptal" ? ik("kapat") : `<span>${i + 1}</span>`;
      const t = !mini && a.tarih && d !== "bekliyor" ? tarih(a.tarih) : "";
      return `<li class="sp-adim ${d}"${d === "simdi" || d === "iptal" ? ' aria-current="step"' : ""}><span class="sp-adim-im" aria-hidden="true">${im}</span><span class="sp-adim-yazi"><b>${esc(a.ad)}</b>${t ? `<small>${esc(t)}</small>` : ""}<span class="sp-sr"> (${ADIM_SR[d]})</span></span></li>`;
    }).join("");
    const ol = `<ol class="sp-adimlar${mini ? " mini" : ""}" aria-label="İlerleme">${li}</ol>`;
    if (!mini) return ol;
    const su = l.find(a => a.durum === "iptal") || l.find(a => a.durum === "simdi") || [...l].reverse().find(a => a.durum === "tamam");
    return `<div class="sp-adimlar-mini">${ol}${su ? `<span class="sp-adim-su" aria-hidden="true">${esc(su.ad)}</span>` : ""}</div>`;
  }

  // ---------------- karşılanma çubuğu ----------------
  const PALET = 6;
  const yuzde = x => `${(x * 100).toFixed(3)}%`;
  const renkNo = (sira, i) => { const s = sira === null || sira === undefined || sira === "" || !Number.isFinite(+sira) ? i + 1 : +sira; return ((s - 1) % PALET + PALET) % PALET; };

  function cubuk(v = {}, { mini = false } = {}) {
    const miktar = Math.max(0, Number(v.miktar) || 0);
    const birim = v.birim || "adet";
    const paylar = (Array.isArray(v.paylar) ? v.paylar : []).filter(p => Number(p.atanan) > 0);
    const payToplam = paylar.reduce((t, p) => t + Number(p.atanan), 0);
    const verilen = v.atanan === null || v.atanan === undefined || v.atanan === "" ? 0 : Number(v.atanan) || 0;
    const atanan = Math.min(miktar, Math.max(0, verilen, payToplam));
    const acik = Math.max(0, miktar - atanan);
    const oran = x => (miktar > 0 ? Math.min(1, Math.max(0, x / miktar)) : 0);
    const tam = miktar > 0 && acik === 0;
    const anahtar = v.anahtar ?? v.kalem_id;
    const veriAnahtar = anahtar === null || anahtar === undefined || anahtar === "" ? "" : ` data-sp-anahtar="${esc(anahtar)}"`;

    if (mini) {
      const o = oran(atanan);
      const y = tam ? 100 : atanan > 0 ? Math.min(99, Math.max(1, Math.round(o * 100))) : 0;
      return `<span class="sp-mini${tam ? " tam" : ""}" role="img" aria-label="Karşılanma yüzde ${y}"${veriAnahtar}><span class="sp-mini-iz"><i data-k="o" data-b="0" data-g="${o}" data-t="d" style="width:${yuzde(o)}"></i></span><b data-sp-say="${y}">%${y}</b></span>`;
    }

    const dilimler = paylar.map((p, i) => ({ ad: p.ad || "Firma", adet: Number(p.atanan), renk: renkNo(p.sira, i), k: `p${p.davet_id ?? p.sira ?? i}` }));
    if (atanan > payToplam) dilimler.push({ ad: paylar.length ? "Diğer" : "Karşılanan", adet: atanan - payToplam, renk: paylar.length ? PALET - 1 : 0, k: "kalan" });
    let dolu = 0;
    const parcalar = dilimler.map((d, i) => {
      const b = dolu, g = Math.min(oran(d.adet), 1 - dolu);
      dolu += g;
      return `<i class="sp-dilim" data-k="${esc(d.k)}" data-b="${b}" data-g="${g}" data-t="d" style="left:${yuzde(b)};width:${yuzde(g)};--r:var(--sp-p${d.renk});--i:${i}"></i>`;
    }).join("");
    const acikAlan = acik > 0 && miktar > 0 ? `<i class="sp-acik-alan" data-k="acik" data-b="${dolu}" data-g="${1 - dolu}" data-t="a" style="left:${yuzde(dolu)};width:${yuzde(1 - dolu)}"></i>` : "";
    const teklif = v.teklif_edilen === null || v.teklif_edilen === undefined || v.teklif_edilen === "" ? null : Math.max(0, Number(v.teklif_edilen) || 0);
    const tx = teklif === null ? 0 : Math.min(oran(teklif), 0.996);
    const isaret = teklif === null || miktar <= 0 ? "" : `<i class="sp-teklif" data-k="teklif" data-b="${tx}" data-g="0" data-t="m" style="left:${yuzde(tx)}"></i>`;

    const be = esc(birim);
    const kutu = (ad, n, sinif = "") => `<span class="sp-uc${sinif}"><small>${ad}</small><span><b data-sp-say="${n}">${sayi(n)}</b> ${be}</span></span>`;
    const ust = miktar > 0
      ? `${kutu("İstenen", miktar)}${kutu("Karşılanan", atanan)}${tam ? `<span class="sp-uc tam"><small>Eksik</small><span class="sp-tam-yazi">${ik("tik")}Eksik yok</span></span>` : kutu("Eksik", acik, " eksik")}`
      : "<span>İstenen miktar girilmemiş</span>";
    const anahtarlar = paylar.length || teklif !== null
      ? `<ul class="sp-anahtar">${dilimler.map(d => `<li><i style="--r:var(--sp-p${d.renk})"></i><span>${esc(d.ad)}</span><b>${sayi(d.adet)}</b></li>`).join("")}${acik > 0 ? `<li class="acik"><i></i><span>Eksik</span><b>${sayi(acik)}</b></li>` : ""}${teklif !== null ? `<li class="teklif"><i></i><span>Firmaların yapabileceği toplam</span><b>${sayi(teklif)}</b></li>` : ""}</ul>`
      : "";

    let etiket = miktar > 0
      ? `İstenen ${sayi(miktar)} ${birim}. ${tam ? "Tamamı karşılanıyor, eksik yok." : `Karşılanan ${sayi(atanan)} ${birim}, eksik ${sayi(acik)} ${birim}.`}`
      : "İstenen miktar girilmemiş.";
    if (paylar.length) etiket += ` Firmalar: ${dilimler.map(d => `${d.ad} ${sayi(d.adet)} ${birim}`).join(", ")}.`;
    if (teklif !== null) etiket += ` Firmaların yapabileceği toplam ${sayi(teklif)} ${birim}.`;

    return `<div class="sp-cubuk${tam ? " tam" : ""}" role="img" aria-label="${esc(etiket)}"${veriAnahtar}><div class="sp-cubuk-ust">${ust}</div><div class="sp-plaka" style="--n:${dilimler.length}">${parcalar}${acikAlan}${isaret}</div>${anahtarlar}</div>`;
  }

  // ---------------- üretim: ilerleme plakası ve zaman şeridi ----------------
  const kes01 = x => Math.min(1, Math.max(0, Number(x) || 0));
  const gunKisa = iso => { const d = anNesne(iso); return d ? KISA_GUN.format(d) : "–"; };
  const KISA_GUN = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", timeZone: TZ });
  /* ilerleme({atanan, biten, birim, oran, beklenen, durum, asama, anahtar}, {mini}): dolu kısım yapılan iş, ince çizgi
     bugün olması gereken yer, aradaki şerit gerideki iş. */
  function ilerleme(v = {}, { mini = false } = {}) {
    const atanan = Math.max(0, Number(v.atanan) || 0), biten = Math.max(0, Number(v.biten) || 0);
    const o = v.oran === null || v.oran === undefined ? (atanan ? kes01(biten / atanan) : 0) : kes01(v.oran);
    const bitti = v.durum === "sevk" || v.durum === "teslim" || v.asama === "hazir" || o >= 1;
    const bk = v.beklenen === null || v.beklenen === undefined || bitti ? null : kes01(v.beklenen);
    const y = Math.round(o * 100), by = bk === null ? null : Math.round(bk * 100), be = v.birim || "adet";
    const geri = bk !== null && bk - o > 0.005, kirmizi = v.durum === "gecikti" || v.durum === "yetismiyor";
    const anahtar = v.anahtar ? ` data-sp-anahtar="${esc(v.anahtar)}"` : "";
    const etiket = `${sayi(biten)} / ${sayi(atanan)} ${be} bitti, yüzde ${y}.${by === null ? "" : ` Plana göre bugün yüzde ${by} olmalı.`}`;
    const plaka = `<span class="sp-il-iz"${mini ? "" : ` role="img" aria-label="${esc(etiket)}"`}>${geri ? `<i class="sp-il-geri" style="left:${yuzde(o)};width:${yuzde(bk - o)}"></i>` : ""}<i class="sp-il-dolu" data-sp-dol="${o}"${anahtar} style="width:${yuzde(o)}"></i>${bk === null ? "" : `<i class="sp-il-bugun" style="left:${yuzde(Math.min(bk, 0.997))}"></i>`}</span>`;
    const sinif = `${bitti ? " bitti" : ""}${kirmizi ? " kirmizi" : ""}`;
    if (mini) return `<span class="sp-il mini${sinif}" role="img" aria-label="${esc(etiket)}">${plaka}<b>%${y}</b></span>`;
    return `<div class="sp-il${sinif}"><div class="sp-il-ust"><span><b>${sayi(biten)}</b> / ${sayi(atanan)} ${esc(be)}</span><span class="sp-il-yuzde">%${y}</span></div>${plaka}${by === null ? "" : `<div class="sp-il-alt${geri ? " geri" : ""}"><span>${geri ? `Bugün %${by} olmalıydı` : `Plan bugün %${by}`}</span></div>`}</div>`;
  }
  /* serit({bas, bit, satirlar:[{anahtar, ad(html), alt(html), sag(html), alt2(html), basla, teslim, tahmini, bitti, oran, durum, renk, veri}],
     isaretler:[{tarih, ad}]}): ortak zaman ekseni; kırmızı dikey çizgi bugün. bas/bit verilmezse satırlardan bulunur. */
  function serit(v = {}) {
    const satirlar = Array.isArray(v.satirlar) ? v.satirlar : [], bugun = gunIso(), T = gunNo(bugun);
    if (!satirlar.length) return "";
    const isaretler = (v.isaretler || []).filter(x => x && !isNaN(gunNo(x.tarih)));
    const gunler = [v.bas, v.bit, bugun, ...isaretler.map(x => x.tarih), ...satirlar.flatMap(s => [s.basla, s.teslim, s.tahmini, s.bitti])].map(gunNo).filter(n => !isNaN(n));
    const ilk = Math.min(...gunler), son = Math.max(...gunler), bosluk = Math.max(1, Math.round((son - ilk) * 0.03));
    const A = ilk, B = son + bosluk, G = Math.max(1, B - A), yer = n => kes01((n - A) / G);
    const iso = n => new Date(n * 864e5).toISOString().slice(0, 10);
    const adim = G <= 16 ? 2 : G <= 45 ? 7 : G <= 100 ? 14 : 30, cizgiler = [];
    for (let n = A; n <= B - adim * 0.4; n += adim) cizgiler.push(n);
    const eksen = cizgiler.map(n => `<span style="left:${yuzde(yer(n))}">${esc(gunKisa(iso(n)))}</span>`).join("");
    const bugunX = yuzde(yer(T)), kesik = isaretler.map(x => `<i class="sp-sr-cizgi" style="left:${yuzde(yer(gunNo(x.tarih)))}"></i>`).join("");
    const li = satirlar.map((s, i) => {
      const b = gunNo(s.basla), e = gunNo(s.teslim), o = kes01(s.oran), bitti = s.durum === "sevk" || s.durum === "teslim";
      const sb = isNaN(b) ? A : b, se = isNaN(e) ? Math.max(sb + 1, T) : Math.max(e, sb + 0.5), l = yer(sb), w = Math.max(0.012, yer(se) - l);
      const gec = !bitti && !isNaN(e) && T > e ? `<i class="sp-sr-gec" style="left:${yuzde(yer(e))};width:${yuzde(yer(T) - yer(e))}"></i>` : "";
      const th = gunNo(s.tahmini), tahmin = !bitti && !isNaN(th) && th > se ? `<i class="sp-sr-tahmin" style="left:${yuzde(yer(se))};width:${yuzde(yer(th) - yer(se))}"></i>` : "";
      const bek = kes01((T - sb) / Math.max(1, se - sb)), geri = !bitti && s.durum !== "yolunda" && bek - o > 0.01 ? `<i class="sp-sr-geri" style="left:${yuzde(o)};width:${yuzde(bek - o)}"></i>` : "";
      const dt = gunNo(s.bitti), varis = bitti && !isNaN(dt) ? `<i class="sp-sr-varis" style="left:${yuzde(yer(dt))}"></i>` : "";
      const etiket = `${isNaN(b) ? "" : tarih(s.basla)} – ${isNaN(e) ? "tarih yok" : tarih(s.teslim)}, yüzde ${Math.round(o * 100)} bitti${!isNaN(th) ? `, yeni tahmin ${tarih(s.tahmini)}` : ""}${gec ? `, ${T - e} gün gecikti` : ""}`;
      return `<li class="sp-sr-satir d-${esc(s.durum || "yolunda")}" style="--i:${Math.min(i, 12)}${s.renk ? `;--r:${s.renk}` : ""}"${s.veri || ""}><div class="sp-sr-ad">${s.ad || ""}${s.alt ? `<small>${s.alt}</small>` : ""}</div><div class="sp-sr-yol" role="img" aria-label="${esc(etiket)}"><i class="sp-sr-bar" style="left:${yuzde(l)};width:${yuzde(w)}">${geri}<i class="sp-sr-dolu" data-sp-dol="${o}"${s.anahtar ? ` data-sp-anahtar="${esc(s.anahtar)}"` : ""} style="width:${yuzde(o)}"></i></i>${tahmin}${gec}${varis}${kesik}<i class="sp-sr-bugun" style="left:${bugunX}"></i></div>${s.sag ? `<div class="sp-sr-sag">${s.sag}</div>` : ""}${s.alt2 ? `<div class="sp-sr-alt2">${s.alt2}</div>` : ""}</li>`;
    }).join("");
    const isr = isaretler.map(x => { const y = yer(gunNo(x.tarih)); return `<span class="sp-sr-isaret${y > 0.6 ? " sol" : ""}" style="left:${yuzde(y)}">${ik("bayrak")}<span>${esc(x.ad)}, ${esc(gunKisa(x.tarih))}</span></span>`; }).join("");
    return `<div class="sp-serit"><div class="sp-sr-bas" aria-hidden="true"><div class="sp-sr-ad"></div><div class="sp-sr-eksen${isr ? " isaretli" : ""}">${eksen}<b class="sp-sr-bugun-yazi" style="--x:${bugunX}">Bugün</b>${isr}</div><div class="sp-sr-sag"></div></div><ol class="sp-sr-liste">${li}</ol></div>`;
  }
  /* ayHucre({ay, ad, oran, durum}): kapasite ısı hücresi; doluluk alttan yükselir. oran null ise boş hücre. */
  function ayHucre(a = {}) {
    if (a.oran === null || a.oran === undefined) return `<span class="sp-ay yok" role="img" aria-label="${esc(`${a.ad || ""}: kapasite girilmedi`)}"><b>–</b></span>`;
    const o = Math.max(0, Number(a.oran) || 0), y = Math.round(o * 100), d = KAPASITE[a.durum] ? a.durum : o >= 0.995 ? "dolu" : o >= 0.8 ? "doluyor" : "bos";
    return `<span class="sp-ay ${d}" style="--o:${Math.min(1, o).toFixed(3)}" role="img" aria-label="${esc(`${a.ad || ""}: yüzde ${y} dolu, ${KAPASITE[d].ad}`)}"><i></i><b>%${y}</b></span>`;
  }

  const HAFIZA = new Map();
  const hafizaYaz = (k, v) => { HAFIZA.delete(k); HAFIZA.set(k, v); if (HAFIZA.size > 400) HAFIZA.delete(HAFIZA.keys().next().value); };
  function anahtarBul(el, sec) {
    if (el.dataset.spAnahtar) return `${sec}|${el.dataset.spAnahtar}`;
    const ata = el.parentElement?.closest("[data-sp-anahtar],[data-git],[data-id],a[href]");
    const kok = ata ? ata.dataset.spAnahtar || ata.dataset.git || (ata.dataset.id ? `id:${ata.dataset.id}` : ata.getAttribute("href")) : location.hash.split("&")[0] || location.pathname;
    return `${sec}|${kok}|${[...(ata || document).querySelectorAll(sec)].indexOf(el)}`;
  }

  let GOZCU = null;
  const BEKLEYEN = new Map();
  function gorununce(el, fn) {
    if (!("IntersectionObserver" in window)) { requestAnimationFrame(() => requestAnimationFrame(fn)); return; }
    if (!GOZCU) {
      GOZCU = new IntersectionObserver(girdiler => girdiler.forEach(g => {
        if (!g.isIntersecting) return;
        const f = BEKLEYEN.get(g.target);
        GOZCU.unobserve(g.target);
        BEKLEYEN.delete(g.target);
        if (f) requestAnimationFrame(f);
      }), { threshold: 0.15 });
    }
    const onceki = BEKLEYEN.get(el);
    BEKLEYEN.set(el, onceki ? () => { onceki(); fn(); } : fn);
    GOZCU.observe(el);
  }

  function sayiHazirla(el, bas) {
    const hedef = Number(el.dataset.spSay);
    if (!Number.isFinite(hedef) || el.children.length || bas === hedef) return null;
    const son = el.textContent, m = /\d[\d.]*(,\d+)?/.exec(son);
    if (!m) return null;
    const on = son.slice(0, m.index), arka = son.slice(m.index + m[0].length);
    const kesir = m[1] ? m[1].length - 1 : 0;
    const nf = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: kesir, maximumFractionDigits: kesir });
    const w = el.getBoundingClientRect().width, gor = getComputedStyle(el).display;
    if (w && (gor === "inline" || gor === "inline-block")) Object.assign(el.style, { display: "inline-block", minWidth: `${w}px`, textAlign: "right" });
    el.textContent = on + nf.format(bas) + arka;
    return () => {
      const t0 = performance.now(), sure = 900;
      const kare = t => {
        const p = Math.min(1, (t - t0) / sure), e = 1 - Math.pow(1 - p, 3);
        el.textContent = p < 1 ? on + nf.format(bas + (hedef - bas) * e) : son;
        if (p < 1 && el.isConnected) requestAnimationFrame(kare);
      };
      requestAnimationFrame(kare);
    };
  }

  function cubukHazirla(c) {
    const k = anahtarBul(c, c.classList.contains("sp-mini") ? ".sp-mini" : ".sp-cubuk");
    const parcalar = [...c.querySelectorAll("[data-k]")], sayilar = [...c.querySelectorAll("[data-sp-say]")];
    const yeni = { p: {}, s: sayilar.map(s => Number(s.dataset.spSay) || 0) };
    parcalar.forEach(p => { yeni.p[p.dataset.k] = [Number(p.dataset.b) || 0, Number(p.dataset.g) || 0]; });
    const eski = HAFIZA.get(k);
    hafizaYaz(k, yeni);
    if (azHareket() || (eski && JSON.stringify(eski) === JSON.stringify(yeni))) return;
    const genislik = c.querySelector(".sp-plaka")?.clientWidth || 0;
    parcalar.forEach(p => {
      const [b, g] = yeni.p[p.dataset.k], o = eski?.p[p.dataset.k], t = p.dataset.t;
      let bas = "";
      if (o && g > 0 && (t === "d" || t === "a")) bas = `translateX(${((o[0] - b) / g) * 100}%) scaleX(${o[1] / g})`;
      else if (!o && t === "d") bas = "scaleX(0)";
      else if (o && t === "m" && genislik) bas = `translateX(${(o[0] - b) * genislik}px)`;
      const sol = !o && t !== "d";
      if (!bas && !sol) return;
      p.style.transition = "none";
      if (bas) p.style.transform = bas;
      if (sol) p.style.opacity = "0";
    });
    const baslat = sayilar.map((s, i) => sayiHazirla(s, eski ? eski.s[i] ?? 0 : 0)).filter(Boolean);
    void c.offsetWidth;
    gorununce(c, () => {
      parcalar.forEach(p => { p.style.transition = ""; p.style.transform = ""; p.style.opacity = ""; });
      baslat.forEach(f => f());
    });
  }

  function canlandir(kap) {
    if (!kap?.querySelectorAll) return;
    for (const [e] of BEKLEYEN) if (!e.isConnected) { GOZCU?.unobserve(e); BEKLEYEN.delete(e); }
    const bul = sec => [...(kap.matches?.(sec) ? [kap] : []), ...kap.querySelectorAll(sec)].filter(e => !e._spHazir && (e._spHazir = true));
    const cubukSec = ".sp-cubuk,.sp-mini";
    bul(cubukSec).forEach(cubukHazirla);
    bul(".sp-adimlar").forEach(o => {
      const k = anahtarBul(o, ".sp-adimlar"), lis = [...o.children];
      const i = lis.findIndex(li => li.classList.contains("simdi") || li.classList.contains("iptal"));
      const su = i < 0 ? lis.filter(li => li.classList.contains("tamam")).length : i;
      const eski = HAFIZA.get(k);
      hafizaYaz(k, su);
      if (eski !== undefined && su > eski && !azHareket()) o.classList.add("ilerledi");
    });
    bul("[data-sp-dol]").forEach(d => {
      const k = anahtarBul(d, "[data-sp-dol]"), yeni = Number(d.dataset.spDol) || 0, eski = HAFIZA.get(k);
      hafizaYaz(k, yeni);
      if (azHareket() || yeni <= 0 || eski === yeni) return;
      d.style.transition = "none";
      d.style.transform = `scaleX(${(eski ?? 0) / yeni})`;
      void d.offsetWidth;
      gorununce(d, () => { d.style.transition = ""; d.style.transform = ""; });
    });
    bul("[data-sp-say]").filter(s => !s.closest(cubukSec)).forEach(s => {
      const k = anahtarBul(s, "[data-sp-say]"), eski = HAFIZA.get(k);
      hafizaYaz(k, Number(s.dataset.spSay) || 0);
      if (azHareket()) return;
      const f = sayiHazirla(s, eski ?? 0);
      if (f) gorununce(s, f);
    });
  }

  // ---------------- ses ----------------
  const SES_K = "ostim-sp-ses", SES_SON = "ostim-sp-ses-son";
  const ETKILESIM = ["pointerdown", "keydown", "touchend"];
  const SESLER = {
    bildirim: [[880, 0, 0.3], [1320, 0.12, 0.34]],
    basari: [[784, 0, 0.16], [988, 0.08, 0.16], [1319, 0.16, 0.32]],
    uyari: [[660, 0, 0.24, "triangle"], [494, 0.16, 0.32, "triangle"]],
  };
  let ctx = null, sesKuruldu = false;
  const sesAcik = () => yerel.al(SES_K) !== "0";
  function ctxAc() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      try { ctx = new AC(); } catch { return null; }
    }
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    return ctx;
  }
  function nota(c, cikis, f, t0, sure, dalga = "sine", guc = 1) {
    const o = c.createOscillator(), g = c.createGain();
    o.type = dalga;
    o.frequency.setValueAtTime(f, t0);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(guc, t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + sure);
    o.connect(g);
    g.connect(cikis);
    o.start(t0);
    o.stop(t0 + sure + 0.05);
  }
  function cal(tur = "bildirim") {
    if (!sesAcik()) return false;
    const c = ctxAc();
    if (!c || c.state !== "running") return false;
    const ana = c.createGain();
    ana.gain.value = 0.15;
    ana.connect(c.destination);
    const t = c.currentTime + 0.02;
    (SESLER[tur] || SESLER.bildirim).forEach(([f, d, s, dalga]) => {
      nota(c, ana, f, t + d, s, dalga);
      nota(c, ana, f * 2, t + d, s * 0.6, "sine", 0.18);
    });
    setTimeout(() => ana.disconnect(), 1500);
    return true;
  }
  function sesKur() {
    if (sesKuruldu) return;
    sesKuruldu = true;
    const ilk = () => {
      if (!sesAcik()) return;
      const c = ctxAc();
      if (c && c.state === "running") ETKILESIM.forEach(t => document.removeEventListener(t, ilk, true));
    };
    ETKILESIM.forEach(t => document.addEventListener(t, ilk, true));
  }
  async function tekSes(tur) {
    if (!sesAcik()) return false;
    if (document.hidden) await bekle(250);
    const dene = () => {
      const t = Date.now(), son = Number(yerel.al(SES_SON)) || 0;
      if (son <= t && t - son < 1500) return false;
      const ok = cal(tur);
      if (ok) yerel.yaz(SES_SON, String(t));
      return ok;
    };
    if (!navigator.locks?.request) return dene();
    try {
      return await navigator.locks.request("ostim-sp-ses", { ifAvailable: true }, async kilit => {
        if (!kilit) return false;
        const ok = dene();
        await bekle(80);
        return ok;
      });
    } catch { return dene(); }
  }
  const sesDugme = () => {
    const a = sesAcik();
    return `<button type="button" class="sp-ikon-dug" data-sp-ses aria-pressed="${a}" aria-label="Bildirim sesi" title="${a ? "Bildirim sesi açık" : "Bildirim sesi kapalı"}">${ik(a ? "ses" : "sessiz")}</button>`;
  };
  function sesDegistir() {
    const acik = !sesAcik();
    yerel.yaz(SES_K, acik ? "1" : "0");
    if (acik) ctxAc()?.resume().then(() => cal("bildirim")).catch(() => {});
    dugmeleriGuncelle();
    return acik;
  }
  const ses = { kur: sesKur, cal, acik: sesAcik, degistir: sesDegistir, dugme: sesDugme };

  // ---------------- masaüstü bildirimi ----------------
  const MASA_K = "ostim-sp-masaustu";
  const masaDestek = () => "Notification" in window && window.isSecureContext !== false;
  const masaIzin = () => (masaDestek() ? Notification.permission : "yok");
  const masaAcik = () => masaIzin() === "granted" && yerel.al(MASA_K) !== "0";
  const masaBaslik = () => (masaIzin() === "denied" ? "Masaüstü bildirimleri tarayıcıda engelli" : masaAcik() ? "Masaüstü bildirimleri açık" : "Masaüstü bildirimlerini aç");
  async function masaIste() {
    if (!masaDestek()) return "yok";
    let s = Notification.permission;
    if (s === "default") { try { s = (await Notification.requestPermission()) || Notification.permission; } catch { s = Notification.permission; } }
    if (s === "granted") yerel.yaz(MASA_K, "1");
    dugmeleriGuncelle();
    return s;
  }
  function linkeGit(link, git) {
    if (!link) return;
    if (git) { git(link); return; }
    if (link.startsWith("#")) location.hash = link;
    else if (/^\/(?!\/)/.test(link)) location.href = link;
  }
  function masaGoster(baslik, govde = "", link = "", git, etiket = "") {
    if (!document.hidden || !masaAcik()) return null;
    try {
      const n = new Notification(baslik, { body: govde, tag: etiket || `sp-${Date.now()}`, icon: "/static/logo.png", lang: "tr" });
      n.onclick = () => { window.focus(); n.close(); linkeGit(link, git); };
      return n;
    } catch { return null; }
  }
  const masaDugme = () => {
    if (!masaDestek()) return "";
    const a = masaAcik();
    return `<button type="button" class="sp-ikon-dug" data-sp-masaustu aria-pressed="${a}" aria-label="Masaüstü bildirimleri" title="${masaBaslik()}">${ik(a ? "masaustu" : "masaustukapali")}</button>`;
  };
  async function masaTikla() {
    const i = masaIzin();
    if (i === "yok") return;
    if (i === "denied") { tost({ baslik: "Masaüstü bildirimleri engelli", metin: "Tarayıcının adres çubuğundaki site ayarlarından bu siteye bildirim izni ver.", tur: "uyari" }); return; }
    if (i === "default") {
      if (await masaIste() === "granted") tost({ baslik: "Masaüstü bildirimleri açıldı", metin: "Sekme arka plandayken yeni bildirimler masaüstünde görünür.", tur: "basari" });
      return;
    }
    yerel.yaz(MASA_K, masaAcik() ? "0" : "1");
    dugmeleriGuncelle();
  }
  const masaustu = { destek: masaDestek, izin: masaIzin, iste: masaIste, goster: masaGoster, dugme: masaDugme };

  function dugmeleriGuncelle() {
    const s = sesAcik(), m = masaAcik(), mb = masaBaslik();
    document.querySelectorAll("[data-sp-ses]").forEach(b => {
      b.setAttribute("aria-pressed", String(s));
      b.title = s ? "Bildirim sesi açık" : "Bildirim sesi kapalı";
      b.innerHTML = ik(s ? "ses" : "sessiz");
    });
    document.querySelectorAll("[data-sp-masaustu]").forEach(b => {
      b.setAttribute("aria-pressed", String(m));
      b.title = mb;
      b.innerHTML = ik(m ? "masaustu" : "masaustukapali");
    });
  }

  // ---------------- canlı akış ----------------
  function akis(url, { olay, yeniden, yokla, son = 0 } = {}) {
    const ilkSon = Number(son) || 0, gorulen = new Set();
    let sonId = ilkSon, es = null, kapali = false, acildi = false, tAcik = 0, koptu = false, hatalar = [], zam = null;
    const adres = () => (sonId > 0 ? `${url}${url.includes("?") ? "&" : "?"}son=${sonId}` : url);
    function isle(tur, veri, id) {
      if (tur === "bildirim") {
        const n = Number(id ?? veri?.id) || 0;
        if (n) {
          if (n <= ilkSon || gorulen.has(n)) return;
          gorulen.add(n);
          if (gorulen.size > 500) [...gorulen].slice(0, 250).forEach(x => gorulen.delete(x));
          if (n > sonId) sonId = n;
        }
      }
      try { olay?.(tur, veri, id); } catch (h) { console.error(h); }
    }
    function hata() {
      koptu = true;
      const t = Date.now();
      hatalar = hatalar.filter(x => t - x < 30000);
      hatalar.push(t);
      if (hatalar.length >= 3) yoklamaya();
      else zam = setTimeout(ac, 3000);
    }
    function ac() {
      clearTimeout(zam);
      if (kapali) return;
      if (!("EventSource" in window)) { yoklamaya(); return; }
      es?.close();
      acildi = false;
      let kaynak;
      try { kaynak = new EventSource(adres()); } catch { es = null; hata(); return; }
      es = kaynak;
      kaynak.onopen = () => {
        acildi = true;
        tAcik = Date.now();
        if (koptu) { koptu = false; try { yeniden?.(); } catch (h) { console.error(h); } }
      };
      kaynak.addEventListener("bildirim", e => { let v = null; try { v = JSON.parse(e.data); } catch { return; } isle("bildirim", v, Number(e.lastEventId) || v?.id); });
      ["yenile", "ai"].forEach(t => kaynak.addEventListener(t, e => { let v = null; try { v = JSON.parse(e.data); } catch {} isle(t, v); }));
      kaynak.onerror = () => {
        kaynak.close();
        if (es !== kaynak) return;
        es = null;
        if (kapali) return;
        if (acildi && Date.now() - tAcik > 5000) ac();
        else hata();
      };
    }
    function yoklamaya() {
      hatalar = [];
      const bitis = Date.now() + 120000;
      const tur = async () => {
        if (kapali) return;
        if (Date.now() >= bitis) { ac(); return; }
        if (yokla) {
          try {
            const l = await yokla(sonId);
            (Array.isArray(l) ? l : l?.bildirimler || []).slice().sort((a, b) => a.id - b.id).forEach(b => isle("bildirim", b, b.id));
          } catch {}
        }
        if (!kapali) zam = setTimeout(tur, 20000);
      };
      tur();
    }
    const cevrim = () => { if (!kapali && !es) { clearTimeout(zam); ac(); } };
    window.addEventListener("online", cevrim);
    ac();
    return {
      kapat() { kapali = true; clearTimeout(zam); es?.close(); es = null; window.removeEventListener("online", cevrim); },
      son: () => sonId,
    };
  }

  // ---------------- bildirim ----------------
  const BILDIRIM_TUR = { yola_cikti: "basari", teslim_edildi: "basari", devir: "basari", sonra_kabul: "basari", yetismiyor: "uyari", gecikti: "uyari", yedek: "uyari", teslim_tarihi: "uyari", hepsi: "basari", karsilanabilir: "basari", onay: "basari", sure: "uyari", davet_geri: "uyari", durum_reddet: "uyari", durum_iptal: "uyari" };
  const ISLENEN = new Set();
  let sonSes = 0, sonMasa = 0, masaSay = 0;
  function zilSalla() {
    if (azHareket()) return;
    document.querySelectorAll("#zil-dug, [data-sp-zil]").forEach(z => {
      z.classList.remove("sp-salla");
      void z.offsetWidth;
      z.classList.add("sp-salla");
      setTimeout(() => z.classList.remove("sp-salla"), 900);
    });
  }
  function bildirimGeldi(b, { git } = {}) {
    if (!b) return;
    if (b.id !== null && b.id !== undefined) {
      if (ISLENEN.has(b.id)) return;
      ISLENEN.add(b.id);
      if (ISLENEN.size > 300) ISLENEN.delete(ISLENEN.values().next().value);
    }
    const tur = BILDIRIM_TUR[b.tur] || "bilgi", simdi = Date.now(), baslik = b.baslik || "Yeni bildirim";
    if (simdi - sonSes > 1500) {
      sonSes = simdi;
      tekSes(tur === "bilgi" ? "bildirim" : tur);
      zilSalla();
    }
    tost({ baslik, metin: b.metin || "", tur, link: b.link || "", git: b.link ? git : undefined });
    if (document.hidden) {
      masaSay = simdi - sonMasa < 1500 ? masaSay + 1 : 1;
      sonMasa = simdi;
      if (masaSay > 1) masaGoster(`${masaSay} yeni bildirim`, baslik, b.link || "", git, "sp-toplu");
      else masaGoster(baslik, b.metin || "", b.link || "", git, `sp-${b.id ?? simdi}`);
    }
  }

  // ---------------- tost ----------------
  const TOST_IK = { bilgi: "zil", basari: "tik", uyari: "uyari", hata: "hata" };
  function tost({ baslik = "", metin = "", tur = "bilgi", link = "", eylem = "Aç", git, sure = 4000 } = {}) {
    let kap = document.getElementById("sp-tostlar");
    if (!kap) {
      kap = document.createElement("div");
      kap.id = "sp-tostlar";
      kap.className = "sp-tostlar";
      kap.setAttribute("role", "status");
      kap.setAttribute("aria-live", "polite");
      document.body.append(kap);
    }
    if (!TOST_IK[tur]) tur = "bilgi";
    const t = document.createElement("div");
    t.className = `sp-tost ${tur} dur`;
    const eylemVar = Boolean((link || git) && eylem);
    t.innerHTML = `<span class="sp-tost-ikon">${ik(TOST_IK[tur])}</span><div class="sp-tost-govde"><b>${esc(baslik)}</b>${metin ? `<p>${esc(metin)}</p>` : ""}${eylemVar ? `<button type="button" class="sp-tost-eylem">${esc(eylem)}${ik("ok")}</button>` : ""}</div><button type="button" class="sp-tost-kapat" aria-label="Bildirimi kapat" title="Kapat">${ik("kapat")}</button>${sure > 0 ? `<i class="sp-tost-sure" style="animation-duration:${sure}ms"></i>` : ""}`;
    while (kap.children.length >= 3) kap.lastElementChild.remove();
    kap.prepend(t);
    let kalanMs = sure, basT = 0, zam = null, bitti = false;
    const kapat = () => {
      if (bitti) return;
      bitti = true;
      clearTimeout(zam);
      t.classList.add("git");
      setTimeout(() => t.remove(), azHareket() ? 0 : 230);
    };
    const baslat = () => {
      if (sure <= 0 || zam || bitti) return;
      if (document.hidden) { document.addEventListener("visibilitychange", baslat, { once: true }); return; }
      basT = Date.now();
      zam = setTimeout(kapat, Math.max(800, kalanMs));
      t.classList.remove("dur");
    };
    const durdur = () => {
      if (!zam) return;
      clearTimeout(zam);
      zam = null;
      kalanMs -= Date.now() - basT;
      t.classList.add("dur");
    };
    t.addEventListener("mouseenter", durdur);
    t.addEventListener("mouseleave", () => { if (!t.contains(document.activeElement)) baslat(); });
    t.addEventListener("focusin", durdur);
    t.addEventListener("focusout", e => { if (!t.contains(e.relatedTarget) && !t.matches(":hover")) baslat(); });
    t.querySelector(".sp-tost-kapat").onclick = kapat;
    const ey = t.querySelector(".sp-tost-eylem");
    if (ey) ey.onclick = () => { kapat(); if (git) git(link); else linkeGit(link); };
    baslat();
    return { kapat };
  }

  // ---------------- sohbet ----------------
  function gunAdi(iso) {
    if (iso === gunIso()) return "Bugün";
    if (iso === gunIso(new Date(Date.now() - 864e5))) return "Dün";
    return UZUN.format(anNesne(iso));
  }
  function sohbet(kap, { yukle, gonder, bos: bosYazi = "", yerTutucu = "Mesajını yaz…" } = {}) {
    const id = yeniId("sp-s");
    kap.innerHTML = `<div class="sp-sohbet">
      <div class="sp-sohbet-govde"><div class="sp-sohbet-liste" role="log" aria-label="Mesajlar" tabindex="0">${iskelet(3)}</div>
      <button type="button" class="sp-yeni-mesaj" hidden>${ik("asagi")}Yeni mesaj</button></div>
      <form class="sp-yaz" novalidate>
        <label class="sp-sr" for="${id}">Mesaj</label>
        <textarea class="g" id="${id}" rows="1" maxlength="4000" placeholder="${esc(yerTutucu)}" aria-describedby="${id}-i ${id}-h" enterkeyhint="send"></textarea>
        <button type="submit" class="dug ana sp-gonder" aria-label="Gönder" title="Gönder">${ik("gonder")}</button>
        <span class="sp-sr" id="${id}-i">Enter gönderir, Shift ile Enter yeni satır açar.</span>
        <p class="sp-sohbet-hata" id="${id}-h" role="alert"></p>
      </form></div>`;
    const liste = kap.querySelector(".sp-sohbet-liste"), yeniDug = kap.querySelector(".sp-yeni-mesaj");
    const form = kap.querySelector(".sp-yaz"), ta = form.querySelector("textarea"), dug = form.querySelector(".sp-gonder"), hataEl = form.querySelector(".sp-sohbet-hata");
    let mesajlar = [], kapali = false, gonderiliyor = false, ilk = true, dugZam = null;

    const altta = () => liste.scrollHeight - liste.scrollTop - liste.clientHeight < 64;
    const alta = yumusak => liste.scrollTo({ top: liste.scrollHeight, behavior: yumusak && !azHareket() ? "smooth" : "auto" });
    const gunu = m => gunIso(anNesne(m.olusturma) || new Date());
    function mesajHtml(m, onceki, yeni) {
      const gun = gunu(m), ayir = !onceki || gunu(onceki) !== gun;
      const ayniKisi = !ayir && onceki.gonderen_tur === m.gonderen_tur && onceki.gonderen_ad === m.gonderen_ad && Boolean(onceki.benim) === Boolean(m.benim) && Math.abs((m.olusturma || 0) - (onceki.olusturma || 0)) < 300;
      const kim = m.benim ? '<span class="sp-sr">Sen: </span>' : ayniKisi ? `<span class="sp-sr">${esc(m.gonderen_ad)}: </span>` : `<b class="sp-kim">${esc(m.gonderen_ad)}</b>`;
      const an = anNesne(m.olusturma);
      return `${ayir ? `<div class="sp-gun" role="separator"><span>${esc(gunAdi(gun))}</span></div>` : ""}<div class="sp-mesaj${m.benim ? " benim" : ""}${m.gonderen_tur === "ostim" ? " ostim" : ""}${ayniKisi ? "" : " ilk"}${yeni ? " sp-gir-alt" : ""}" data-mesaj="${esc(m.id)}"><div class="sp-balon">${kim}<p${m.benim ? "" : " data-icerik"}>${esc(m.metin)}</p>${an ? `<time datetime="${an.toISOString()}" title="${esc(tarihSaat(m.olusturma))}">${esc(saat(m.olusturma))}</time>` : ""}</div></div>`;
    }
    function tumunuCiz() {
      liste.innerHTML = mesajlar.length
        ? mesajlar.map((m, i) => mesajHtml(m, mesajlar[i - 1], false)).join("")
        : bos(bosYazi || "Henüz mesaj yok", "İlk mesajı sen yaz; cevap gelince burada görünür.", "sohbet");
    }
    function ekle(m, kendi = false) {
      m = m?.mesaj || m;
      if (!m || kapali || mesajlar.some(x => x.id === m.id)) return;
      const onceki = mesajlar[mesajlar.length - 1];
      if (onceki && m.id < onceki.id) { mesajlar.push(m); mesajlar.sort((a, b) => a.id - b.id); tumunuCiz(); return; }
      const asagida = altta();
      mesajlar.push(m);
      if (mesajlar.length === 1) liste.innerHTML = "";
      liste.insertAdjacentHTML("beforeend", mesajHtml(m, onceki, true));
      if (kendi || m.benim || asagida) alta(true);
      else yeniDug.hidden = false;
    }
    async function yenile() {
      if (kapali) return;
      let l;
      try { l = await yukle(); }
      catch (h) {
        if (kapali) return;
        if (ilk) {
          liste.innerHTML = `<div class="sp-sohbet-yuk-hata">${ik("uyari")}<p>${esc(h?.message || "Mesajlar yüklenemedi.")}</p><button type="button" class="dug kucuk">Yeniden dene</button></div>`;
          liste.querySelector("button").onclick = () => { liste.innerHTML = iskelet(3); yenile(); };
        } else hataEl.textContent = h?.message || "Mesajlar yenilenemedi.";
        return;
      }
      if (kapali) return;
      l = Array.isArray(l) ? l : l?.mesajlar || [];
      const onu = (a, b) => a.every((m, i) => b[i] && b[i].id === m.id);
      if (!ilk && l.length <= mesajlar.length && onu(l, mesajlar)) return;
      if (ilk || !mesajlar.length || !onu(mesajlar, l)) {
        const asagida = ilk || altta();
        mesajlar = l.slice();
        tumunuCiz();
        if (asagida) alta(false);
        ilk = false;
        return;
      }
      l.slice(mesajlar.length).forEach(m => ekle(m));
    }
    function dugDurum(d) {
      clearTimeout(dugZam);
      dug.classList.remove("yukleniyor", "basari", "hata");
      if (d) dug.classList.add(d);
      dug.innerHTML = d === "yukleniyor" ? '<span class="donen" aria-hidden="true"></span>' : ik(d === "basari" ? "tik" : "gonder");
      dug.setAttribute("aria-label", d === "yukleniyor" ? "Gönderiliyor" : "Gönder");
      dug.setAttribute("aria-disabled", String(d === "yukleniyor"));
      if (d === "basari" || d === "hata") dugZam = setTimeout(() => dugDurum(""), 1200);
    }
    const boyutla = () => { ta.style.height = "auto"; ta.style.height = `${Math.min(ta.scrollHeight + 2, 160)}px`; };
    form.addEventListener("submit", async e => {
      e.preventDefault();
      const metin = ta.value.trim();
      if (!metin || gonderiliyor || kapali) return;
      gonderiliyor = true;
      hataEl.textContent = "";
      dugDurum("yukleniyor");
      try {
        const m = await gonder(metin);
        ta.value = "";
        boyutla();
        ekle(m, true);
        dugDurum("basari");
      } catch (h) {
        hataEl.textContent = h?.message || "Mesaj gönderilemedi. Bağlantını kontrol edip yeniden dene.";
        dugDurum("hata");
      } finally {
        gonderiliyor = false;
      }
    });
    ta.addEventListener("keydown", e => {
      if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229) return;
      e.preventDefault();
      form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true }));
    });
    ta.addEventListener("input", () => { boyutla(); if (hataEl.textContent) hataEl.textContent = ""; });
    liste.addEventListener("scroll", () => { if (!yeniDug.hidden && altta()) yeniDug.hidden = true; }, { passive: true });
    yeniDug.addEventListener("click", () => { yeniDug.hidden = true; alta(true); });
    yenile();
    return { yenile, ekle: m => ekle(m), kapat() { kapali = true; clearTimeout(dugZam); } };
  }

  // ---------------- dosya yükleme ----------------
  const KABUL = ".jpg,.jpeg,.png,.webp,.pdf,.stl,.step,.stp,image/jpeg,image/png,image/webp,application/pdf";
  const MODEL_RE = /\.(stl|step|stp)$/i, MODEL_SINIR = 50 * 1024 * 1024;
  const TUR_OK = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
  function dosyaDenetle(f, S) {
    if (/\.(heic|heif)$/i.test(f.name) || /hei[cf]/i.test(f.type)) return "HEIC biçimi desteklenmiyor. Fotoğrafı JPG ya da PNG olarak kaydedip yükle.";
    const model = MODEL_RE.test(f.name);
    if (!model && !TUR_OK.includes(f.type) && !/\.(jpe?g|png|webp|pdf)$/i.test(f.name)) return "Bu dosya türü yüklenemiyor. JPG, PNG, WEBP, PDF, STL ya da STEP seç.";
    if (!f.size) return "Dosya boş.";
    const sinir = model ? Math.max(S.boyut, MODEL_SINIR) : S.boyut;
    if (f.size > sinir) return `Dosya ${boyut(f.size)}; sınır ${boyut(sinir)}.`;
    return "";
  }
  function yuklePost(url, formData, ilerleme) {
    return new Promise((coz, reddet) => {
      const x = new XMLHttpRequest();
      x.open("POST", url);
      if (ilerleme) x.upload.onprogress = e => { if (e.lengthComputable) ilerleme(e.loaded / e.total); };
      x.onload = () => {
        let j = null;
        try { j = JSON.parse(x.responseText); } catch {}
        if (x.status >= 200 && x.status < 300) { ilerleme?.(1); coz(j); return; }
        const d = j?.detail;
        const h = new Error((typeof d === "string" ? d : d?.mesaj) || `Yükleme başarısız (${x.status}).`);
        h.durum = x.status;
        h.kod = typeof d === "object" && d ? d.kod || "" : "";
        reddet(h);
      };
      x.onerror = () => reddet(Object.assign(new Error("Bağlantı koptu, dosya yüklenemedi. Yeniden dene."), { durum: 0, kod: "" }));
      x.send(formData);
    });
  }
  function yukleyici(kap, { dosyalar = [], yukle, sil, salt = false, sinir = {} } = {}) {
    const S = { adet: 10, boyut: 15 * 1024 * 1024, ...sinir };
    const id = yeniId("sp-y");
    let ogeler = (dosyalar || []).map(d => ({ u: yeniId("d"), d, durum: "tamam" })), calisiyor = false;
    kap.innerHTML = `<div class="sp-yukleyici">${salt ? "" : `<div class="sp-birak">${ik("yukle")}<p><b>Dosyaları buraya bırak</b> ya da <button type="button" class="sp-sec" aria-describedby="${id}-k">dosya seç</button></p><small id="${id}-k">JPG, PNG, WEBP, PDF ya da 3B model (STL, STEP) · dosya başına en çok ${esc(boyut(S.boyut))} (3B model ${esc(boyut(MODEL_SINIR))}) · en çok ${S.adet} dosya</small></div><input type="file" multiple accept="${KABUL}" hidden><div class="sp-yuk-hata" role="alert"></div>`}<ul class="sp-dosyalar" aria-label="Dosyalar"></ul></div>`;
    const liste = kap.querySelector(".sp-dosyalar"), hataEl = kap.querySelector(".sp-yuk-hata"), girdi = kap.querySelector("input[type=file]"), alan = kap.querySelector(".sp-birak");

    const ad = x => x.d?.ad || x.file?.name || "Dosya";
    const pdfMi = x => (x.file ? x.file.type === "application/pdf" || /\.pdf$/i.test(x.file.name) : /pdf/i.test(x.d?.mime || "") || /\.pdf$/i.test(x.d?.ad || ""));
    const onizleme = x => x.onizleme || (x.d?.gorsel && x.d?.url) || "";
    const modelMi = x => MODEL_RE.test(ad(x)) || /^model\//.test(x.d?.mime || "");
    function ogeHtml(x) {
      const resim = onizleme(x);
      const durumYazi = { sirada: "Sırada", yukleniyor: `Yükleniyor %${Math.round((x.oran || 0) * 100)}`, hata: x.hata, siliniyor: "Kaldırılıyor…" }[x.durum]
        || [boyut(x.d?.boyut ?? x.file?.size), pdfMi(x) ? "PDF" : modelMi(x) ? "3B model" : ""].filter(Boolean).join(" · ");
      const govde = `<span class="sp-dosya-on" aria-hidden="true">${resim ? `<img src="${esc(resim)}" alt="" loading="lazy">` : ik(pdfMi(x) ? "pdf" : "belge")}</span><span class="sp-dosya-yazi"><b>${esc(ad(x))}</b><small>${esc(durumYazi)}</small></span>`;
      const ac = x.durum === "tamam" && x.d?.url ? `<a class="sp-dosya-ac" href="${esc(x.d.url)}" target="_blank" rel="noopener" title="${esc(ad(x))} (yeni sekmede açılır)">${govde}</a>` : `<span class="sp-dosya-ac">${govde}</span>`;
      const ilerlemeHtml = x.durum === "yukleniyor" ? `<span class="sp-ilerleme" role="progressbar" aria-label="${esc(ad(x))} yükleniyor" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round((x.oran || 0) * 100)}"><i style="--o:${x.oran || 0}"></i></span>` : "";
      const kaldir = !salt && (x.durum === "hata" || x.durum === "sirada" || (x.durum === "tamam" && sil)) ? `<button type="button" class="sp-ikon-dug kucuk" data-kaldir aria-label="${esc(ad(x))} dosyasını kaldır" title="Kaldır">${ik("kapat")}</button>` : "";
      const goster3b = modelMi(x) && (x.file || x.d?.url) && window.SP3B ? `<button type="button" class="dug kucuk sp-3b-dug" data-3b>3B göster</button>` : "";
      return `<li class="sp-dosya ${x.durum}${pdfMi(x) ? " pdf" : ""}" data-u="${x.u}">${ac}${ilerlemeHtml}${goster3b}${kaldir}</li>`;
    }
    function ciz() {
      liste.innerHTML = ogeler.length ? ogeler.map(ogeHtml).join("") : salt ? '<li class="sp-dosya-yok">Dosya eklenmemiş.</li>' : "";
      liste.hidden = !liste.innerHTML;
    }
    const guncelle = x => { const li = liste.querySelector(`[data-u="${x.u}"]`); if (li) li.outerHTML = ogeHtml(x); };
    function ilerlemeYaz(x) {
      const li = liste.querySelector(`[data-u="${x.u}"]`);
      if (!li) return;
      const y = Math.round(x.oran * 100);
      li.querySelector(".sp-ilerleme i")?.style.setProperty("--o", x.oran);
      li.querySelector(".sp-ilerleme")?.setAttribute("aria-valuenow", y);
      const s = li.querySelector(".sp-dosya-yazi small");
      if (s) s.textContent = `Yükleniyor %${y}`;
    }
    const hatalariYaz = l => { if (hataEl) hataEl.innerHTML = l.length ? `<ul>${l.map(([a, n]) => `<li>${ik("uyari")}<span><b>${esc(a)}</b> ${esc(n)}</span></li>`).join("")}</ul>` : ""; };
    async function sirayiIsle() {
      if (calisiyor || !yukle) return;
      calisiyor = true;
      for (let x = ogeler.find(o => o.durum === "sirada"); x; x = ogeler.find(o => o.durum === "sirada")) {
        x.durum = "yukleniyor";
        x.oran = 0;
        guncelle(x);
        try {
          const r = await yukle(x.file, oran => { x.oran = Math.max(0, Math.min(1, Number(oran) || 0)); ilerlemeYaz(x); });
          x.d = r?.dosya || r;
          x.durum = "tamam";
        } catch (h) {
          x.durum = "hata";
          x.hata = h?.message || "Yüklenemedi.";
        }
        guncelle(x);
      }
      calisiyor = false;
    }
    function ekle(gelen) {
      const hatalar = [];
      let yer = S.adet - ogeler.filter(x => x.durum !== "hata").length;
      [...gelen].forEach(f => {
        const neden = dosyaDenetle(f, S);
        if (neden) { hatalar.push([f.name, neden]); return; }
        if (yer <= 0) { hatalar.push([f.name, `Eklenemedi: en çok ${S.adet} dosya yüklenebilir.`]); return; }
        yer--;
        ogeler.push({ u: yeniId("d"), file: f, durum: "sirada", oran: 0, onizleme: /^image\/(jpeg|png|webp)$/.test(f.type) ? URL.createObjectURL(f) : "" });
      });
      hatalariYaz(hatalar);
      ciz();
      sirayiIsle();
    }
    liste.addEventListener("click", async e => {
      const g = e.target.closest("[data-3b]");
      if (g) {
        const x = ogeler.find(o => o.u === g.closest("[data-u]")?.dataset.u);
        if (x) window.SP3B?.ac({ file: x.file, url: x.d?.url, ad: ad(x) });
        return;
      }
      const b = e.target.closest("[data-kaldir]");
      if (!b) return;
      const x = ogeler.find(o => o.u === b.closest("[data-u]")?.dataset.u);
      if (!x) return;
      hatalariYaz([]);
      if (x.durum === "tamam") {
        x.durum = "siliniyor";
        guncelle(x);
        try { await sil(x.d); }
        catch (h) { x.durum = "tamam"; guncelle(x); hatalariYaz([[ad(x), h?.message || "Dosya kaldırılamadı."]]); return; }
      }
      const sira = ogeler.indexOf(x);
      ogeler = ogeler.filter(o => o !== x);
      if (x.onizleme) URL.revokeObjectURL(x.onizleme);
      ciz();
      const dugmeler = liste.querySelectorAll("[data-kaldir]");
      (dugmeler[Math.min(sira, dugmeler.length - 1)] || kap.querySelector(".sp-sec"))?.focus();
    });
    if (alan) {
      const sec = kap.querySelector(".sp-sec");
      alan.addEventListener("click", e => { if (e.target !== girdi && !e.target.closest(".sp-sec")) girdi.click(); });
      sec.addEventListener("click", () => girdi.click());
      girdi.addEventListener("change", () => { ekle(girdi.files); girdi.value = ""; });
      ["dragenter", "dragover"].forEach(t => alan.addEventListener(t, e => { e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = "copy"; alan.classList.add("uzerinde"); }));
      alan.addEventListener("dragleave", e => { if (!alan.contains(e.relatedTarget)) alan.classList.remove("uzerinde"); });
      alan.addEventListener("drop", e => { e.preventDefault(); alan.classList.remove("uzerinde"); if (e.dataTransfer?.files?.length) ekle(e.dataTransfer.files); });
    }
    ciz();
    return {
      dosyalar: () => ogeler.filter(o => o.durum === "tamam").map(o => o.d),
      bekleyen: () => ogeler.filter(o => o.durum === "sirada" || o.durum === "yukleniyor").length,
    };
  }

  // ---------------- onay penceresi ----------------
  function onay({ baslik = "Emin misin?", metin = "", evet = "Onayla", hayir = "Vazgeç", tehlike = false, alan = null, secim = null } = {}) {
    return new Promise(coz => {
      const onceki = document.activeElement, id = yeniId("sp-o");
      const d = document.createElement("dialog");
      d.className = `sp-onay${tehlike ? " tehlike" : ""}`;
      d.setAttribute("aria-labelledby", `${id}-b`);
      if (metin) d.setAttribute("aria-describedby", `${id}-m`);
      const enaz = alan ? Number(alan.enaz) || (alan.zorunlu ? 1 : 0) : 0;
      d.innerHTML = `<form class="sp-onay-ic" novalidate>
        <div class="sp-onay-bas">${tehlike ? `<span class="sp-onay-ikon">${ik("uyari")}</span>` : ""}<h2 id="${id}-b">${esc(baslik)}</h2></div>
        ${metin ? `<p id="${id}-m">${esc(metin)}</p>` : ""}
        ${secim ? `<fieldset class="sp-onay-sec"><legend>${esc(secim.etiket)}</legend>${secim.secenekler.map(([v, ad, alt]) => `<label><input type="radio" name="secim" value="${esc(v)}"${v === secim.deger ? " checked" : ""}><span><b>${esc(ad)}</b>${alt ? `<small>${esc(alt)}</small>` : ""}</span></label>`).join("")}</fieldset>` : ""}
        ${alan ? `<div class="sp-onay-alan"><label for="${id}-a">${esc(alan.etiket || "Not")}${alan.zorunlu ? "" : " <small>(isteğe bağlı)</small>"}</label><textarea class="g" id="${id}-a" rows="3" maxlength="${Number(alan.en) || 1000}" placeholder="${esc(alan.yerTutucu || "")}"${alan.zorunlu ? ' aria-required="true"' : ""} aria-describedby="${id}-h"></textarea><span class="sp-alan-hata" id="${id}-h"></span></div>` : ""}
        <div class="sp-onay-dug"><button type="button" class="dug" data-hayir>${esc(hayir)}</button><button type="submit" class="dug ana" data-evet>${esc(evet)}</button></div>
      </form>`;
      document.body.append(d);
      let sonuc = false, basilan = null;
      const form = d.querySelector("form"), ta = d.querySelector("textarea"), hataEl = d.querySelector(".sp-alan-hata");
      d.addEventListener("close", () => { d.remove(); if (onceki?.isConnected) onceki.focus?.(); coz(sonuc); }, { once: true });
      d.addEventListener("pointerdown", e => { basilan = e.target; });
      d.addEventListener("click", e => { if (e.target === d && basilan === d) d.close(); });
      d.querySelector("[data-hayir]").onclick = () => d.close();
      form.addEventListener("submit", e => {
        e.preventDefault();
        if (ta) {
          const v = ta.value.trim();
          if (v.length < enaz) {
            hataEl.textContent = enaz > 1 ? `En az ${enaz} harf yaz.` : "Bu alanı doldur.";
            ta.setAttribute("aria-invalid", "true");
            ta.focus();
            return;
          }
          sonuc = v;
        } else if (secim) sonuc = form.elements.secim.value;
        else sonuc = true;
        d.close();
      });
      if (ta) ta.addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true })); } });
      d.showModal();
      (ta || d.querySelector(tehlike ? "[data-hayir]" : "[data-evet]")).focus();
    });
  }

  // ---------------- boş durum, iskelet ----------------
  const bos = (baslik, alt = "", ikon = "proje") => `<div class="sp-bos"><span class="sp-bos-ikon">${ik(ikon)}</span><b>${esc(baslik)}</b>${alt ? `<p>${esc(alt)}</p>` : ""}</div>`;
  const ISK_G = [[72, 38], [58, 26], [84, 44], [46, 30]];
  const iskelet = (n = 4) => `<div class="sp-iskelet" role="status" aria-label="Yükleniyor">${Array.from({ length: n }, (_, i) => `<div class="sp-isk-satir" style="--i:${i}"><i class="sp-isk kare"></i><span><i class="sp-isk" style="width:${ISK_G[i % 4][0]}%"></i><i class="sp-isk kisa" style="width:${ISK_G[i % 4][1]}%"></i></span></div>`).join("")}</div>`;

  // ---------------- iş türleri ----------------
  // dijital: kargoyla değil bağlantıyla teslim edilir. Anahtarlar sunucudaki IS_TURU ile aynıdır.
  const _D = ["proje", "modül", "ekran", "saat", "gün", "ay"];
  const TUR = {
    urun: { ad: "Ürün ve parça", ikon: "paket", alt: "Metal, plastik, makine, montaj", birimler: ["adet", "kg", "m", "m²", "lt", "takım", "set"], malzeme: "Malzeme", ornek: "Paslanmaz çelik flanş üretimi", anlat: "Ürünü, kullanım amacını, ölçüleri, malzemeyi ve standartları yazın." },
    baski3d: { ad: "3D baskı", ikon: "katman", alt: "Prototip, model, parça", birimler: ["adet", "set", "gr", "saat"], malzeme: "Baskı malzemesi (PLA, reçine…)", ornek: "Cihaz kutusu için 3D baskı prototip", anlat: "Parçanın ölçüsünü, rengini, dayanımını yazın. 3D dosyanız varsa 3. adımda bağlantısını ya da görselini ekleyin." },
    yazilim: { ad: "Yazılım", ikon: "kod", alt: "Web sitesi, program, otomasyon", dijital: true, birimler: _D, malzeme: "Teknoloji (biliyorsanız)", ornek: "Stok takip programı", anlat: "Programı kimin, ne için kullanacağını ve yapmasını istediğiniz işleri yazın." },
    mobil: { ad: "Mobil uygulama", ikon: "cepte", alt: "iPhone ve Android", dijital: true, birimler: _D, malzeme: "Telefon (iPhone, Android)", ornek: "Servis takip mobil uygulaması", anlat: "Uygulamayı kimin kullanacağını, hangi ekranları ve özellikleri istediğinizi yazın." },
    yapayzeka: { ad: "Yapay zekâ", ikon: "parilti", alt: "Model, kütüphane, görüntü işleme", dijital: true, birimler: _D, malzeme: "Teknoloji (biliyorsanız)", ornek: "Kameradan hatalı ürün bulan yapay zekâ", anlat: "Yapay zekânın ne bulmasını ya da üretmesini istediğinizi ve elinizdeki verileri yazın." },
    grafik: { ad: "Grafik tasarım", ikon: "firca", alt: "Logo, katalog, ambalaj", dijital: true, birimler: ["tasarım", "sayfa", "proje", "saat"], malzeme: "Dosya biçimi (PDF, AI…)", ornek: "Ürün kataloğu tasarımı", anlat: "Tasarımın nerede kullanılacağını, ölçüsünü, renklerini ve beğendiğiniz örnekleri yazın." },
    animasyon: { ad: "Animasyon", ikon: "film", alt: "Tanıtım filmi, 3D animasyon", dijital: true, birimler: ["video", "saniye", "dakika", "proje"], malzeme: "Video biçimi (MP4, 4K…)", ornek: "Makine tanıtım animasyonu", anlat: "Videonun süresini, anlatacağı konuyu ve nerede yayınlanacağını yazın." },
    hizmet: { ad: "Diğer hizmet", ikon: "cark", alt: "Bakım, danışmanlık, montaj", birimler: ["iş", "saat", "gün", "ay", "adet", "proje"], malzeme: "Kullanılacak malzeme", ornek: "Yıllık makine bakımı", anlat: "Ne yapılmasını istediğinizi, yerini ve ne kadar süreceğini yazın." },
  };
  const TUR_BIRIM = [...new Set(Object.values(TUR).flatMap(t => t.birimler))];
  const turBul = t => TUR[t] || TUR.urun;
  const turCip = (t, hepsi = false) => (!TUR[t] || (t === "urun" && !hepsi) ? "" : `<span class="cip sp-tur">${ik(TUR[t].ikon)} ${esc(TUR[t].ad)}</span>`);

  // Kalem başına İstenen / Karşılanan / Eksik. l: sunucudaki kapsam listesi; ad2: ikinci sütunun adı.
  function kapsam(l, { ad2 = "Karşılanan" } = {}) {
    if (!l?.length) return "";
    const h = (ad, n, b, s = "") => `<div class="${s}"><dt>${ad}</dt><dd>${n === null ? `${ik("tik")}Yok` : `<b>${sayi(n)}</b> ${esc(b || "adet")}`}</dd></div>`;
    return `<ul class="sp-kapsam">${l.map(k => `<li><span class="sp-kapsam-ad">${esc(k.ad)}</span><dl>${h("İstenen", k.miktar, k.birim)}${h(ad2, k.verilen, k.birim)}${k.eksik > 0 ? h("Eksik", k.eksik, k.birim, "eksik") : h("Eksik", null, "", "tam")}</dl></li>`).join("")}</ul>`;
  }
  const eksikYazi = l => (l || []).filter(k => k.eksik > 0).map(k => `${sayi(k.eksik)} ${k.birim || "adet"} ${k.ad}`).join(", ");

  // ---------------- gönderim kartı ----------------
  // kim: musteri | firma | panel. Düğmeleri çağıran ekler: dugme(s) ve sorunDugme(t, s).
  const SV_CIP = {
    musteri: { ostime: ["OSTİM'e geliyor", "gri"], ostimde: ["OSTİM'de", "gri"], yolda: ["Size geliyor", "mavi"], sorun: ["OSTİM inceliyor", "amber"], teslim: ["Teslim aldınız", "yesil"], iade: ["Yenisi gelecek", "gri"] },
    firma: { ostime: ["OSTİM yolunda", "mavi"], ostimde: ["OSTİM'de", "mavi"], yolda: ["Müşteri yolunda", "mavi"], sorun: ["Sorun var", "kirmizi"], teslim: ["Teslim alındı", "yesil"], iade: ["Yeniden gönderilecek", "amber"] },
    panel: { ostime: ["OSTİM'e geliyor", "mavi"], ostimde: ["Müşteriye gönder", "amber"], yolda: ["Müşteri yolunda", "mavi"], sorun: ["Karar bekliyor", "kirmizi"], teslim: ["Teslim alındı", "yesil"], iade: ["Yeniden gönderilecek", "gri"] },
  };
  const SV_DIJ = { musteri: { yolda: "İncelemenizi bekliyor", teslim: "Kabul ettiniz", iade: "Yenisi gönderilecek" }, firma: { yolda: "Müşteri inceliyor", teslim: "Kabul edildi", sorun: "Düzeltme istendi" }, panel: { yolda: "Müşteri inceliyor", teslim: "Kabul edildi" } };
  // İade yolu: müşteri -> OSTİM -> firma. Müşteri yalnız ilk iki adımı görür.
  const IADE_SIRA = ["bekliyor", "yolda", "ostimde", "firmaya", "alindi"];
  const IADE_YAZI = {
    musteri: { bekliyor: "Sorunlu ürünü OSTİM'e geri gönderin.", yolda: "Gönderdiğiniz ürün OSTİM'e doğru yolda.", ostimde: "OSTİM geri gönderdiğiniz ürünü teslim aldı." },
    firma: { bekliyor: "Sorunlu ürün önce OSTİM'e gelecek, sonra size gönderilecek.", yolda: "Sorunlu ürün OSTİM'e doğru yolda. Sonra size gönderilecek.", ostimde: "Sorunlu ürün OSTİM'de. Size gönderilmesi bekleniyor.", firmaya: "Ürün size geri geliyor. Elinize ulaşınca aşağıdan işaretleyin.", alindi: "Ürün size geri geldi." },
    panel: { bekliyor: "Müşterinin ürünü OSTİM'e göndermesi bekleniyor.", yolda: "Müşteri gönderdi, ürün OSTİM'e doğru yolda.", ostimde: "Ürün OSTİM'de. Şimdi firmaya gönder.", firmaya: "OSTİM gönderdi, ürün firmaya doğru yolda.", alindi: "Ürün firmaya geri geldi." },
  };
  const iadeAcik = (s, kim = "panel") => (s.sorunlar || []).some(t => t.iade && t.iade !== "alindi" && !(kim === "musteri" && t.iade === "ostimde"));
  // Listede "tamamlanan" bölümüne inebilir mi: teslim alınmış olsa da süren iade varsa açıkta kalır.
  const sevkBitti = (s, kim = "panel") => (s.durum === "teslim" || s.durum === "iade") && !iadeAcik(s, kim);
  function iadeHtml(t, kim, b) {
    if (!t.iade) return t.durum !== "acik" && t.cozum !== "kapat" && t.tur !== "eksik" && kim !== "musteri" ? `<p class="alt">Bu ürün için iade istenmedi.</p>` : "";
    const i = IADE_SIRA.indexOf(t.iade), bitti = kim === "musteri" ? i >= 2 : i === 4;
    const bizde = t.yer === "ostim";   // sorun OSTİM'de çıktı, müşteriye hiç gitmedi
    const adim = [[bizde ? "OSTİM'de ayrıldı" : kim === "musteri" ? "Siz gönderdiniz" : "Müşteri gönderdi", bizde ? t.iade_ostim_z : t.iade_yol_z], ["OSTİM teslim aldı", t.iade_ostim_z],
      ...(kim === "musteri" ? [] : [[kim === "firma" ? "Size gönderildi" : "Firmaya gönderildi", t.iade_firma_z], [kim === "firma" ? "Siz teslim aldınız" : "Firma teslim aldı", t.iade === "alindi" ? t.iade_z : null]])];
    const no = [t.iade_takip && `${kim === "musteri" ? "Gönderdiğiniz kargo no" : "Müşterinin kargo no"}: ${t.iade_takip}`, t.iade_f_takip && `${kim === "firma" ? "Size gelen kargo no" : "Firmaya giden kargo no"}: ${t.iade_f_takip}`].filter(Boolean);
    return `<div class="sp-sv-iade${bitti ? " bitti" : ""}"><p>${ik(bitti ? "tik" : "geri")}<span><b>İade, ${sayi(t.adet)} ${b}.</b> ${esc(IADE_YAZI[kim][t.iade] || "")}</span></p>
      <ol class="sp-sv-adim">${adim.map(([a, z], n) => { if (bizde && n === 1) return ""; const d = n < i ? "tamam" : n === i ? "simdi" : ""; return `<li class="${d}"${d === "simdi" ? ' aria-current="step"' : ""}><i aria-hidden="true">${d === "tamam" ? ik("tik") : ""}</i><span><b>${a}</b>${z && d === "tamam" ? `<small>${esc(tarihSaat(z))}</small>` : d === "simdi" ? "<small>Bekleniyor</small>" : ""}</span></li>`; }).join("")}</ol>
      ${no.length ? `<p class="alt">${esc(no.join(". "))}</p>` : ""}</div>`;
  }
  // ---------------- kargo hareketleri ----------------
  // Ne zaman, kaç adet, kimden kime; biten sayı düştüyse nedeni aynı satırda. son: açıkta duran satır sayısı.
  function kargo(g, { kim = "panel", son = 12, baslik = "" } = {}) {
    if (!g?.satirlar?.length) return "";
    const b = esc(g.birim || "adet"), sayac = kim !== "musteri", yil = ` ${new Date().getFullYear()} `;
    // Sayının düştüğü ya da sorun çıkan son satır hep açıkta kalır; asıl sorulan odur.
    const onemli = g.satirlar.map(x => x.ton === "sorun").lastIndexOf(true), tabani = Math.max(0, g.satirlar.length - son);
    const eski = onemli < 0 ? tabani : Math.min(tabani, Math.max(0, onemli - 1));
    const tablo = l => `<table class="sp-kr-t"><thead><tr><th scope="col">Zaman</th><th scope="col">Ne oldu</th><th scope="col" class="n">${b[0].toLocaleUpperCase("tr") + b.slice(1)}</th>${sayac ? '<th scope="col" class="n">Biten</th>' : ""}</tr></thead><tbody>${l.map(x => `<tr class="${esc(x.ton)}"><td><time>${esc(String(tarihSaat(x.zaman)).replace(yil, " "))}</time></td><td>${esc(x.metin)}${x.dustu ? `<strong>${kim === "firma" ? "Biten sayınız" : "Biten sayısı"} düştü: ${sayi(x.dustu[0])} iken ${sayi(x.dustu[1])} oldu.</strong>` : ""}${x.yerine ? `<small>${x.yerine < x.adet ? `${sayi(x.yerine)} ${b} sorunlu ürünün yerine, ${sayi(x.adet - x.yerine)} ${b} yeni` : "Sorunlu ürünün yerine"}</small>` : ""}</td><td class="n">${sayi(x.adet)}</td>${sayac ? `<td class="n">${sayi(x.biten)}</td>` : ""}</tr>`).join("")}</tbody></table>`;
    const f = kim === "firma", uret = g.borc?.uret || 0, yolla = g.borc?.gonder || 0;
    const borc = uret || yolla ? `<p class="sp-kr-borc">${ik("uyari")}<span>${uret ? `<b>${f ? "Yeniden üretmeniz gereken" : "Firmanın yeniden üreteceği"}: ${sayi(uret)} ${b}</b>` : ""}${yolla ? `<span>Sorunlu ürünün yerine ${f ? "göndermeniz gereken" : "göndereceği"}: ${sayi(yolla)} ${b}</span>` : ""}</span></p>` : "";
    return `<div class="sp-kr">${baslik ? `<h4>${esc(baslik)}</h4>` : ""}<div class="son-hareket">${ik("kamyon")}<span>Son hareket · ${esc(tarihSaat(g.satirlar[g.satirlar.length-1].zaman))}<b>${esc(g.satirlar[g.satirlar.length-1].metin)}</b></span></div>${borc}<dl>${g.ozet.map(([a, n]) => `<div><dt>${esc(a)}</dt><dd>${sayi(n)} <small>${b}</small></dd></div>`).join("")}</dl>
      ${eski ? `<details data-u-ac="kr-${esc(g.davet_id || 0)}-${esc(g.kalem_id)}"><summary>Önceki ${sayi(eski)} hareketi göster</summary>${tablo(g.satirlar.slice(0, eski))}</details>` : ""}${tablo(g.satirlar.slice(eski))}</div>`;
  }
  const webMi = u => /^https?:\/\/\S+$/i.test(String(u || ""));
  function sevkiyat(s, { kim = "panel", dugme = null, sorunDugme = null } = {}) {
    const dij = Boolean(TUR[s.tur]?.dijital), iadede = s.durum !== "sorun" && iadeAcik(s, kim), [ad0, ton] = iadede ? ["İade sürüyor", "amber"] : SV_CIP[kim][s.durum] || ["", "gri"], ad = (!iadede && dij && SV_DIJ[kim][s.durum]) || ad0;
    const b = esc(s.birim || "adet"), bitti = s.durum === "teslim", takip = String(s.takip || "");
    const sonSorun = s.sorunlar?.[s.sorunlar.length - 1];
    const son = s.durum === "sorun" ? ["Sorun bildirildi", "sorun", sonSorun?.olusturma] : s.durum === "iade" ? [dij ? "Düzeltme istendi" : "Kabul edilmedi", "sorun", sonSorun?.olusturma]
      : [dij ? "Kabul" : "Teslim alma", bitti ? "tamam" : "simdi", bitti ? s.teslim_z : null];
    const adim = [[dij ? "Hazırlandı" : "Paketlendi", "tamam", null], [dij ? "Gönderildi" : "Yola çıktı", "tamam", s.gonderim], son];
    if (s.aktarma) {   // mal yolu: firma -> OSTİM -> müşteri
      const asama = s.yer === "ostime" ? 0 : s.yer === "ostimde" ? 1 : 2, d = n => (asama > n ? "tamam" : asama === n ? "simdi" : "");
      const orta = [[kim === "musteri" ? "OSTİM'e gönderildi" : kim === "firma" ? "Siz gönderdiniz" : "Firma gönderdi", "tamam", s.gonderim], ["OSTİM teslim aldı", d(0), s.ostim_z], [kim === "musteri" ? "Size gönderildi" : "Müşteriye gönderildi", d(1), s.musteri_z]];
      if (asama < 2 && son[1] === "sorun") {
        adim.splice(0, adim.length, ...orta.slice(0, asama+1), son);
      } else adim.splice(0, adim.length, ...orta, asama < 2 ? ["Teslim alma", "", null] : son);
    }
    const mno = kim === "panel" && s.musteri_takip ? `<div class="sp-sv-no">${ik("kamyon")}<span>Müşteriye giden kargo no: <b>${esc(s.musteri_takip)}</b></span></div>` : "";
    const no = !takip ? "" : dij
      ? (webMi(takip) ? `<a class="dug kucuk" href="${esc(takip)}" target="_blank" rel="noopener noreferrer">${ik("goz")} İşi aç ve incele<span class="sr"> (yeni sekmede açılır)</span></a>` : `<span>Bağlantı: ${esc(takip)}</span>`)
      : `<span>${kim === "panel" && s.aktarma ? "Firmanın kargo no" : "Kargo ya da irsaliye no"}: <b>${esc(takip)}</b></span>`;
    const kismi = s.alinan > 0 && !bitti ? `<p class="sp-sv-not">${ik("tik")}<span>${sayi(s.alinan)} ${b} sorunsuz teslim alındı.</span></p>` : "";
    const itiraz = s.itiraz && !(s.bekleyen > 0) ? `<p class="sp-sv-not sp-itiraz">${ik("saat")}<span>${s.itiraz.acik ? `İtiraz için ${sayi(s.itiraz.kalan)} iş günü kaldı, son gün ${esc(tarih(s.itiraz.son))}.` : `İtiraz süresi ${esc(tarih(s.itiraz.son))} günü doldu.`}</span></p>` : "";
    const ayri = kim === "musteri" && s.ayrilan > 0 ? `<p class="sp-sv-not">${ik("uyari")}<span>OSTİM kontrolünde ${sayi(s.ayrilan)} ${b} sorunlu bulundu, size gönderilmedi.</span></p>` : "";
    const sorunlar = (s.sorunlar || []).map(t => {
      const acik = t.durum === "acik", tad = dij ? "Düzeltme istendi" : t.tur_ad;
      const cozum = t.cozum === "yeniden_yap" && dij ? "Düzeltilip yeniden gönderilecek" : t.cozum_ad;
      const iade = dij ? "" : iadeHtml(t, kim, b);
      const fk = kim === "panel" ? "/api/panel" : "/api/portal", foto = (t.fotolar || []).length ? `<div class="sp-sv-foto">${t.fotolar.map(id => `<a href="${fk}/sorun-foto/${Number(id)}" target="_blank" rel="noopener"><img src="${fk}/sorun-foto/${Number(id)}?kucuk=1" alt="Sorun fotoğrafı" loading="lazy" width="72" height="72"></a>`).join("")}</div>` : "";
      return `<li class="${acik ? "acik" : "cozuldu"}"><small class="sorun-zaman">${t.olusturma ? "Bildirim · "+esc(tarihSaat(t.olusturma)) : ""}${t.cozum_z ? "   /   Karar · "+esc(tarihSaat(t.cozum_z)) : ""}</small><p>${ik(acik ? "uyari" : "tik")}<span><b>${esc(tad)}: ${sayi(t.adet)} ${b}</b>${t.metin ? `<em>${esc(t.metin)}</em>` : ""}</span></p>${foto}
        ${acik ? (kim === "panel" ? "" : `<p class="alt">${kim === "musteri" ? "OSTİM inceliyor. Ne yapılacağı burada yazacak." : "OSTİM ne yapılacağına karar verince size haber gelecek."}</p>`) : `<p class="alt">OSTİM'in kararı: <b>${esc(cozum)}</b>${t.cozum_not ? `. ${esc(t.cozum_not)}` : ""}</p>`}${iade}${sorunDugme?.(t, s) || ""}</li>`;
    }).join("");
    return `<article class="sp-sv d-${esc(s.durum)}"><header><div><b>${sayi(s.adet)} ${b} ${esc(s.kalem_ad)}</b>${kim === "panel" && s.firma_ad ? `<small>${esc(s.firma_ad)}</small>` : ""}</div><span class="cip ${ton}">${esc(ad)}</span></header>
      <ol class="sp-sv-adim${adim.length===4 ? " yol" : ""}" style="--adim:${adim.length}">${adim.map(([a, d, z]) => `<li class="${d}"${d === "simdi" ? ' aria-current="step"' : ""}><i aria-hidden="true">${d === "tamam" ? ik("tik") : d === "sorun" ? ik("uyari") : ""}</i><span><b>${a}</b>${z ? `<small>${esc(tarihSaat(z))}</small>` : d === "simdi" ? "<small>Bekleniyor</small>" : ""}</span></li>`).join("")}</ol>
      ${no ? `<div class="sp-sv-no">${ik(dij ? "belge" : "kamyon")}${no}</div>` : ""}${mno}${ayri}${kismi}${itiraz}${sorunlar ? `<ul class="sp-sv-sorun">${sorunlar}</ul>` : ""}${dugme?.(s) || ""}</article>`;
  }

  window.SPO = {
    TUR, TUR_BIRIM, turBul, turCip, kapsam, eksikYazi, sevkiyat, sevkBitti, iadeAcik, kargo,
    IK: YENI_IK, ik, esc, sayi, para, boyut, tarih, saat, tarihSaat, zaman, kalan, tarihCip,
    DURUM, DAVET, ASAMA, URETIM, UASAMA, YEDEK, KAPASITE, durumCip, davetCip, uretimCip, yedekCip, kapasiteCip, adimlar,
    cubuk, ilerleme, serit, ayHucre, gunKisa, canlandir,
    ses, masaustu, akis, bildirimGeldi, tost,
    sohbet, yukleyici, yuklePost, onay, bos, iskelet,
  };

  sesKur();
  document.addEventListener("click", e => {
    if (e.target.closest?.("[data-sp-ses]")) sesDegistir();
    else if (e.target.closest?.("[data-sp-masaustu]")) masaTikla();
  });
  window.addEventListener("storage", e => { if (e.key === SES_K || e.key === MASA_K) dugmeleriGuncelle(); });
})();
