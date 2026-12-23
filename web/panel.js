"use strict";
/* OSTİM yönetim paneli. Çerçevesiz; tek dosya. Görünümler hash ile (#genel, #radar, #firmalar ...). */

// ---------------- yardımcılar ----------------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const kucuk = s => String(s ?? "").replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase();
const AZ_HAREKET = matchMedia("(prefers-reduced-motion: reduce)").matches;
const NF = new Intl.NumberFormat("tr-TR");
const fmt = {
  sayi: n => NF.format(n ?? 0),
  gun: iso => { if (!iso) return "–"; const d = new Date(iso + (iso.length === 10 ? "T12:00:00" : "")); return isNaN(d) ? iso : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric" }); },
  kisaGun: iso => { if (!iso) return ""; const d = new Date(iso + "T12:00:00"); return isNaN(d) ? iso : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" }); },
  once: ts => {
    if (!ts) return "henüz yok";
    const s = Date.now() / 1000 - ts;
    if (s < 60) return "az önce";
    if (s < 3600) return Math.round(s / 60) + " dk önce";
    if (s < 86400) return Math.round(s / 3600) + " sa önce";
    if (s < 86400 * 30) return Math.round(s / 86400) + " gün önce";
    return new Date(ts * 1000).toLocaleDateString("tr-TR");
  },
  sonra: ts => {
    if (!ts) return "–";
    const s = ts - Date.now() / 1000;
    if (s <= 60) return "birazdan";
    if (s < 3600) return Math.round(s / 60) + " dk sonra";
    if (s < 86400) return Math.round(s / 3600) + " sa sonra";
    return Math.round(s / 86400) + " gün sonra";
  },
  sure: sn => sn < 60 ? Math.max(1, Math.round(sn)) + " sn" : sn < 3600 ? Math.round(sn / 60) + " dk" : (sn / 3600).toFixed(1) + " sa",
  aralik: dk => dk % 10080 === 0 ? (dk / 10080) + " hafta" : dk % 1440 === 0 ? (dk / 1440) + " gün" : dk % 60 === 0 ? (dk / 60) + " saat" : dk + " dk",
};
const guvenliUrl = u => /^https?:\/\//i.test(String(u || "")) ? String(u) : "";
const qs = o => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v != null && v !== false)).toString();
const bekle = ms => new Promise(r => setTimeout(r, ms));
let BEN = null;

async function api(yol, opt) {
  const r = await fetch(yol, opt);
  if (r.status === 401) { location.href = "/giris"; throw new Error("Oturum kapandı."); }
  let j = null;
  try { j = await r.json(); } catch { j = null; }
  if (!r.ok) throw new Error((j && (typeof j.detail === "string" ? j.detail : j.detail?.mesaj)) || `İstek başarısız (${r.status}).`);
  return j;
}
function post(yol, veri = {}) {
  const fd = veri instanceof FormData ? veri : Object.entries(veri).reduce((f, [k, v]) => (f.append(k, v), f), new FormData());
  return api(yol, { method: "POST", body: fd });
}
function tost(metin, hata = false) {
  const t = document.createElement("div");
  t.className = "tost" + (hata ? " hata" : "");
  t.innerHTML = `<i></i><span>${esc(metin)}</span>`;
  $("#tostlar").append(t);
  setTimeout(() => { t.classList.add("git"); setTimeout(() => t.remove(), 260); }, hata ? 6000 : 3800);
}
function sayac(el, hedef) {
  hedef = Number(hedef) || 0;
  if (AZ_HAREKET || hedef < 10) { el.textContent = fmt.sayi(hedef); return; }
  const t0 = performance.now(), sure = 850;
  const kare = t => { const p = Math.min(1, (t - t0) / sure), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt.sayi(Math.round(hedef * e)); if (p < 1) requestAnimationFrame(kare); };
  requestAnimationFrame(kare);
}
const sayaclar = kap => $$("[data-say]", kap).forEach(el => sayac(el, el.dataset.say));
const bastaHarf = ad => { const k = String(ad || "").replace(/[^\p{L}\p{N}\s]/gu, " ").trim().split(/\s+/).filter(Boolean); return ((k[0] || "?")[0] + (k[1] ? k[1][0] : "")).toLocaleUpperCase("tr"); };
const isk = (n = 4) => Array.from({ length: n }, (_, i) => `<div class="iskelet isk-s" style="width:${92 - (i % 3) * 18}%"></div>`).join("");
const bosDurum = (bas, alt = "") => `<div class="bos"><b>${esc(bas)}</b>${esc(alt)}</div>`;

function sayfalayici(kap, { sayfa, toplam, boyut, git }) {
  if (!kap) return;
  const n = Math.max(1, Math.ceil(toplam / boyut));
  if (n <= 1) { kap.innerHTML = ""; return; }
  const g = new Set([1, n, sayfa - 1, sayfa, sayfa + 1]);
  if (sayfa <= 3) [2, 3, 4].forEach(x => g.add(x));
  if (sayfa >= n - 2) [n - 1, n - 2, n - 3].forEach(x => g.add(x));
  const l = []; let o = 0;
  [...g].filter(x => x >= 1 && x <= n).sort((a, b) => a - b).forEach(x => { if (x - o > 1) l.push("…"); l.push(x); o = x; });
  const eski = kap._x;
  kap.innerHTML = `<nav class="sayfalar" aria-label="Sayfalar"><button class="sy-ok" data-sy="${sayfa - 1}" ${sayfa <= 1 ? "disabled" : ""} aria-label="Önceki sayfa">${ik("ok", "ters")}</button>
    <div class="sy-sayilar"><span class="sy-isaret" aria-hidden="true"></span>${l.map(x => x === "…" ? `<span class="sy-bos">…</span>` : `<button data-sy="${x}" class="${x === sayfa ? "on" : ""}"${x === sayfa ? ' aria-current="page"' : ""}>${x}</button>`).join("")}</div>
    <button class="sy-ok" data-sy="${sayfa + 1}" ${sayfa >= n ? "disabled" : ""} aria-label="Sonraki sayfa">${ik("ok")}</button>
    <span class="sy-bilgi">${fmt.sayi((sayfa - 1) * boyut + 1)}–${fmt.sayi(Math.min(toplam, sayfa * boyut))} / ${fmt.sayi(toplam)}</span></nav>`;
  requestAnimationFrame(() => { const b = $(".sy-sayilar button.on", kap), m = $(".sy-isaret", kap); if (!b || !m) return;
    if (eski != null) { m.style.transition = "none"; m.style.transform = `translateX(${eski}px)`; void m.offsetWidth; m.style.transition = ""; }
    m.style.width = b.offsetWidth + "px"; m.style.transform = `translateX(${b.offsetLeft}px)`; kap._x = b.offsetLeft; });
  kap.onclick = e => { const b = e.target.closest("[data-sy]"); if (!b || b.disabled) return; const y = +b.dataset.sy; if (y >= 1 && y <= n && y !== sayfa) git(y); };
}
function yerelSayfa(kap, liste, boyut, ciz) {
  let sayfa = 1;
  const goster = () => { ciz(liste.slice((sayfa - 1) * boyut, sayfa * boyut)); sayfalayici(kap, { sayfa, toplam: liste.length, boyut, git: y => { sayfa = y; goster(); } }); };
  goster();
}
const logHtml = st => st.map(x => `<span class="ls${x.includes("✓") ? " ok" : x.includes("✗") ? " hata" : ""}">${esc(x)}</span>`).join("");

// ---------------- ikonlar ----------------
const IK = {
  genel: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  radar: '<path d="M19.07 4.93A10 10 0 1 0 22 12"/><path d="M16.24 7.76A6 6 0 1 0 18 12"/><circle cx="12" cy="12" r="2"/><path d="m13.4 10.6 6.3-6.3"/>',
  uyari: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/>',
  firma: '<path d="M2 20h20"/><path d="M4 20V9l5 3V9l5 3V5h4l2 15"/><path d="M8 16h1M13 16h1"/>',
  kume: '<path d="M12 2 4 6.5v9L12 20l8-4.5v-9Z"/><path d="M12 11 4 6.5M12 11l8-4.5M12 11v9"/>',
  ag: '<circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M7.2 7.3 10.8 16M16.8 7.3 13.2 16M7.5 6h9"/>',
  kirik: '<path d="M9 17H7A5 5 0 0 1 7 7h2"/><path d="M15 7h2a5 5 0 0 1 4 8"/><path d="M8 12h3"/><path d="m2 2 20 20"/>',
  haber: '<path d="M4 4h13v16H6a2 2 0 0 1-2-2Z"/><path d="M17 8h3v10a2 2 0 0 1-2 2"/><path d="M8 8h5M8 12h5M8 16h3"/>',
  veri: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  is: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  ai: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/>',
  kullanici: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14c2 .7 3.5 2.8 3.5 6"/>',
  hesap: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  sohbet: '<path d="M21 12a8 8 0 0 1-11.8 7L3 21l2-6A8 8 0 1 1 21 12Z"/>',
  ara: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  dis: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
  yenile: '<path d="M20 11a8 8 0 0 0-14.9-3.9L3 9"/><path d="M3 4v5h5"/><path d="M4 13a8 8 0 0 0 14.9 3.9L21 15"/><path d="M21 20v-5h-5"/>',
  oynat: '<path d="M7 4.5v15l12-7.5Z"/>',
  dur: '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
  kapat: '<path d="M6 6l12 12M18 6 6 18"/>',
  telefon: '<path d="M5 3h3l2 5-2.5 1.5a11 11 0 0 0 5 5L14 12l5 2v3a2 2 0 0 1-2 2A15 15 0 0 1 3 5a2 2 0 0 1 2-2Z"/>',
  eposta: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  konum: '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.5"/>',
  sertifika: '<path d="M12 2.5 14.6 4l3 .2.9 2.9 2 2.3-1.1 2.8.3 3-2.6 1.6-1.3 2.7-3-.3L12 21l-2.4-1.8-3 .3-1.3-2.7-2.6-1.6.3-3-1.1-2.8 2-2.3.9-2.9 3-.2Z"/><path d="m8.8 12 2.2 2.2 4.4-4.4"/>',
  zincir: '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1"/>',
  tema: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z"/>',
  cikis: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
  arti: '<path d="M12 5v14M5 12h14"/>',
  ok: '<path d="m9 6 6 6-6 6"/>',
  kopru: '<path d="M3 18h18M5 18v-6M19 18v-6M3 12c3-4 15-4 18 0"/>',
  belge: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/>',
  kalkan: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Z"/>',
  grafik: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  wa: '<path d="M3.5 20.5 5 16a8.5 8.5 0 1 1 3.2 3.1Z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.6-2-1-.8.8a4 4 0 0 1-1.9-1.9l.8-.8-1-2Z"/>',
  tik: '<path d="M20 6 9 17l-5-5"/>',
  harita: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2Z"/><path d="M9 4v14M15 6v14"/>',
  pdf: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/>',
  ucak: '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z"/>',
  kule: '<path d="M4.9 16.1C1 12.2 1 5.8 4.9 1.9"/><path d="M7.8 4.7a6.1 6.1 0 0 0-.8 7.5"/><circle cx="12" cy="9" r="2"/><path d="M16.2 4.8c2 2 2.3 5.1.8 7.5"/><path d="M19.1 1.9a10 10 0 0 1 0 14.1"/><path d="M9.5 18h5"/><path d="m8 22 4-11 4 11"/>',
  kazici: '<rect x="2" y="16" width="11" height="4" rx="2"/><path d="M4 16v-5h5l2 5"/><path d="M9 11 15 6l5 6"/><path d="M20 12l-3 1 1 3 3-1Z"/>',
  kalp: '<path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7Z"/><path d="M3.2 12h6.3l.5-1 2 4.5 2-7 1.5 3.5h5.3"/>',
  simsek: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8Z"/>',
  tren: '<rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 11h14M12 3v8M8.5 14h.01M15.5 14h.01M8 17l-2.5 4M16 17l2.5 4"/>',
  lastik: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
  dur2: '<path d="M9 5v14M15 5v14"/>',
  menu: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
};
if (window.SPO) Object.assign(IK, SPO.IK);
const ik =(ad, sinif = "") => `<svg class="i ${sinif}" viewBox="0 0 24 24" aria-hidden="true">${IK[ad] || ""}</svg>`;

// ---------------- sabitler ----------------
const KUME_KISA = { ossa: "Savunma", htk: "Haberleşme", isim: "İş makineleri", medikal: "Medikal", enerji: "Enerji", kaucuk: "Kauçuk", arus: "Raylı sistemler" };
// Kümenin kendi kullandığı kısa ad (logosundaki). Kauçuk kümesinin kısaltması yok.
const KUME_KOD = { ossa: "OSSA", htk: "HTK", isim: "İŞİM", medikal: "OMSK", enerji: "ENERJİK", arus: "ARUS" };
const kumeLogo = k => `<span class="kume-logo"><img src="/static/kume/${esc(k)}.webp" alt="" onerror="this.parentNode.remove()"></span>`;
const kumeAd = k => KUME_KISA[k] || k;
const KUME_IKON = { ossa: "ucak", htk: "kule", isim: "kazici", medikal: "kalp", enerji: "simsek", kaucuk: "lastik", arus: "tren" };
const TUR_AD = { konkordato: "Konkordato", iflas: "İflas", diger: "Diğer" };
const SITE_KAPALI = ["alan adı çözülemiyor", "park", "ulaşılamıyor"];
const WEB_DURUM = { ok: ["yesil", "Okundu"], engel: ["amber", "Site izin vermiyor"], park: ["kirmizi", "Alan adı park edilmiş"],
  "alan adı çözülemiyor": ["kirmizi", "Alan adı çözülemiyor"], "ulaşılamıyor": ["kirmizi", "Ulaşılamıyor"] };
const IS_DURUM = { tamam: ["yesil", "Tamamlandı"], hata: ["kirmizi", "Hata"], durduruldu: ["", "Durduruldu"] };
const KAYNAK_DURUM = { aktif: "yesil", "sırada": "mavi", "isteğe bağlı": "mavi", "izin gerekli": "amber", "erişilemiyor": "kirmizi", "planlandı": "" };

const MENU = [
  { g: "İzleme" },
  { v: "genel", ad: "Genel bakış", i: "genel", acik: "Bütün kaynaklardan özet" },
  { v: "radar", ad: "Zincir radarı", i: "radar", say: "radar", acik: "Konkordato ve iflas ilanları" },
  { g: "Sipariş" }, { v: "projeler", ad: "Projeler", i: "proje", say: "projeler", kirmizi: true, acik: "Müşteri talepleri, konsorsiyumlar ve teklifler" },
  { v: "uretim", ad: "Üretim", i: "fabrika", say: "uretim", kirmizi: true, acik: "Onaylanan işler, gecikenler, yedek firmalar" },
  { v: "kapasite", ad: "Kapasite", i: "gosterge", acik: "Firmaların aylık doluluğu" },
  { v: "odemeler", ad: "Ödemeler", i: "belge", acik: "Müşteri ödedi mi, firmaya ödendi mi, OSTİM'e ne kaldı" },
  { v: "karne", ad: "Firma karnesi", i: "kalkan", acik: "Geciken, sorunlu ürün çıkaran ve puanı düşük firmalar" },
  { v: "rapor", ad: "Aylık rapor", i: "grafik", acik: "Ayın işleri, parası, gecikmeleri; Excel ve PDF" },
  { g: "Firmalar" },
  { v: "basvurular", ad: "Firma başvuruları", i: "belge", acik: "Portaldan başvuran firmalar; onaylayınca hesap açılır" },
  { v: "firmalar", ad: "Firma rehberi", i: "firma", acik: "Küme üyeleri ve OSTİM rehberi bir arada" },
  { v: "kumeler", ad: "Kümeler", i: "kume", acik: "Kümeler, faaliyet alanları, üyeler" },
  { v: "kume-aday", ad: "Küme adayları", i: "kopru", acik: "Kümeye benzeyen ama üye olmayan firmalar, internettekiler dahil" },
  { v: "ag", ad: "Gizli küme ağı", i: "ag", acik: "Kümeleri bağlayan firmalar ve yetenekler" },
  { v: "kirilgan", ad: "Kırılgan halkalar", i: "kirik", acik: "Az firmanın yaptığı işler, köprü firmalar" },
  { v: "isilan", ad: "İş ilanları", i: "is", acik: "OSTİM İstihdam ve LinkedIn ilanları, CV kontrolü" },
  { v: "cv", ad: "CV havuzu", i: "kullanici", admin: true, acik: "Yüklenen CV'ler, uygun ilan ve firmalar" },
  { g: "Vakıf" },
  { v: "vakif-marka", ad: "Marka koruma", i: "kalkan", acik: "Adında ya da sitesinde OSTİM geçenler; izinli, incelenecek" },
  { v: "vakif-dayanisma", ad: "Dayanışma", i: "kalp", acik: "Zor durumdaki üyeler için erken uyarı ve takip" },
  { v: "vakif-istirak", ad: "İştirakler", i: "kume", acik: "Bağlı kuruluşların haberleri ve ilanları" },
  { v: "vakif-arsiv", ad: "Vakıf arşivi", i: "belge", acik: "Vakıf belgeleri ve kitaplarına soru sor" },
  { g: "Veri" },
  { v: "haberler", ad: "Haberler", i: "haber", acik: "OSTİM ve küme haberleri" },
  { v: "isler", ad: "İşler", i: "is", nabiz: true, acik: "Zamanlanmış veri çekme işleri" },
  { g: "Sistem" },
  { v: "ai", ad: "Yapay zekâ", i: "ai", admin: true, acik: "BahadırAI ve BahadırLLM Finder ayarı, internet araması" },
  { v: "whatsapp", ad: "WhatsApp", i: "wa", admin: true, acik: "OSTIMAI'yi WhatsApp'a bağla" },
  { v: "kullanicilar", ad: "Kullanıcılar", i: "kullanici", admin: true, acik: "Panel kullanıcıları ve yetkiler" },
  { v: "hesap", ad: "Hesabım", i: "hesap", acik: "Şifre ve tema" },
  { href: "/", ad: "Sohbet sayfası", i: "sohbet", dis: true },
];

// ---------------- menü ve yönlendirme ----------------
function menuCiz() {
  const nav = $("#menu");
  const html = MENU.filter(m => !m.admin || BEN?.admin).map(m => {
    if (m.g) return `<p class="grup">${esc(m.g)}</p>`;
    if (m.href) return `<a href="${m.href}" target="_blank" rel="noopener" title="${esc(m.ad)}">${ik(m.i)}<span>${esc(m.ad)}</span>${ik("dis")}</a>`;
    return `<a href="#${m.v}" data-v="${m.v}" title="${esc(m.ad)}">${ik(m.i)}<span>${esc(m.ad)}</span>${m.say ? `<b class="say${m.kirmizi ? " kirmizi" : ""}" id="say-${m.say}"></b>` : ""}${m.nabiz ? `<i class="nabiz" id="nabiz-is"></i>` : ""}</a>`;
  }).join("");
  nav.innerHTML = `<span class="menu-isaret" id="menu-isaret" aria-hidden="true"></span>` + html;
}
function isaretKoy() {
  const a = $(`#menu a.on`), m = $("#menu-isaret");
  if (!a || !m) { if (m) m.style.opacity = 0; return; }
  m.style.transform = `translateY(${a.offsetTop}px)`;
  m.style.height = a.offsetHeight + "px";
  m.style.opacity = 1;
}

const GORUNUM = {};
let AKTIF = null, AKTIF_TEMIZLE = null;
function hashOku() {
  const h = location.hash.slice(1);
  const [v, q] = h.split("?");
  return { v: v || "genel", p: Object.fromEntries(new URLSearchParams(q || "")) };
}
function hashYaz(v, p) { history.replaceState(null, "", "#" + v + (qs(p) ? "?" + qs(p) : "")); }
async function yonlendir() {
  let { v, p } = hashOku();
  if (v === "riskli") { v = "radar"; p = { ...p, eslesen: "1" }; hashYaz(v, p); }
  const tanim = MENU.find(m => m.v === v);
  if (!GORUNUM[v] || (tanim?.admin && !BEN?.admin)) v = "genel";
  if (AKTIF_TEMIZLE) { try { AKTIF_TEMIZLE(); } catch {} AKTIF_TEMIZLE = null; }
  AKTIF = v;
  $$("#menu a[data-v]").forEach(a => a.classList.toggle("on", a.dataset.v === v));
  isaretKoy();
  const t = MENU.find(m => m.v === v);
  $("#baslik").outerHTML = `<span id="baslik">${esc(t ? t.ad : "")}</span>`;
  document.title = (t ? t.ad + " · " : "") + "OSTİM panel";
  $("#kabuk").classList.remove("mobil-acik"); $("#perde").classList.remove("acik");
  const main = $("#icerik");
  const sec = document.createElement("section");
  sec.className = "gorunum aktif";
  sec.id = "v-" + v;
  main.replaceChildren(sec);
  window.scrollTo({ top: 0 });
  try {
    const tem = await GORUNUM[v](sec, p);
    if (typeof tem === "function") { if (AKTIF === v) AKTIF_TEMIZLE = tem; else tem(); }
  } catch (e) {
    if (AKTIF === v) sec.innerHTML = `<div class="kart">${bosDurum("Veri alınamadı.", e.message)}<div class="daha"><button class="dug" onclick="yonlendir()">${ik("yenile")} Tekrar dene</button></div></div>`;
  }
}

// ---------------- genel bakış ----------------
let GENEL = null;
GORUNUM.genel = async sec => {
  sec.innerHTML = `<div class="bas"><div><h1>Genel bakış</h1><p>Yükleniyor…</p></div></div><div class="izgara i4">${`<div class="kart kpi">${isk(3)}</div>`.repeat(4)}</div>`;
  const d = await api("/api/panel/genel");
  GENEL = d; rozetler(d);
  const H = d.ilan.haftalik, top = H.map(h => h.konkordato + h.iflas + h.diger), mx = Math.max(1, ...top);
  const egri = (() => { const w = 96, h = 34, n = Math.max(1,top.length - 1), k = Math.max(1, ...top);
    const nok = top.map((v, i) => [i / n * w, h - v / k * h]);
    const yol = nok.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
    return `<svg class="cizgi" viewBox="0 0 96 34" aria-hidden="true"><path class="alan" d="${yol}L96,34L0,34Z"/><path d="${yol}"/></svg>`; })();
  const iller = d.ilan.iller, imx = Math.max(1, ...iller.map(x => x.n));
  const kmx = Math.max(1, ...d.kumeler.map(k => k.firma_sayisi));
  sec.innerHTML = `
  <div class="bas genel-bas"><div><h1>Tedarik zinciri</h1><p>OSTİM tedarik zincirinin bugünkü durumu. ${d.ilan.son_alim ? "Son güncelleme " + esc(fmt.once(d.ilan.son_alim)) : "İlk veri bekleniyor."}</p></div>
    <div class="bas-dug">${BEN.admin ? `<button class="dug ana" data-is="radar">${ik("oynat")} Radarı şimdi çalıştır</button>` : ""}</div></div>
  <div class="izgara i4">
    <div class="kart kpi egik gir" style="--i:0"><div class="e">${ik("radar")} Takipteki ilan</div><div class="s" data-say="${d.ilan.toplam}">0</div><div class="a">${fmt.sayi(d.ilan.son7)} tanesi son 7 günde</div>${egri}</div>
    <div class="kart kpi vurgu egik gir" style="--i:1;cursor:pointer" data-git="#radar?eslesen=1" role="button" tabindex="0"><div class="e">${ik("uyari")} Riskli firma</div><div class="s" data-say="${d.firma.riskli}">0</div><div class="a">İlanı çıkan OSTİM firması</div></div>
    <div class="kart kpi egik gir" style="--i:2"><div class="e">${ik("firma")} Firma</div><div class="s" data-say="${d.firma.tekil}">0</div><div class="a">${fmt.sayi(d.firma.kume_uyesi)} küme üyesi, ${fmt.sayi(d.firma.rehber)} rehber kaydı</div></div>
    <div class="kart kpi egik gir" style="--i:3"><div class="e">${ik("belge")} Profili çıkan</div><div class="s" data-say="${d.firma.kunye}">0</div><div class="a">${fmt.sayi(d.firma.web)} firma sitesi okundu${d.firma.site_kapali ? `, ${fmt.sayi(d.firma.site_kapali)} site kapalı` : ""}</div></div>
  </div>
  <div class="izgara i-21 bosluk">
    <div class="kart gir" style="--i:4">
      <div class="kart-bas"><h2>Zincir nabzı</h2><div class="lejant"><span><i style="background:var(--amber-c)"></i>Konkordato</span><span><i style="background:var(--kirmizi)"></i>İflas</span><span><i style="background:var(--sis-2)"></i>Diğer</span></div></div>
      <p class="kart-alt">Son 12 haftada yayımlanan konkordato ve iflas ilanları</p>
      <div class="sutun-g">${H.map((h, i) => { const t = h.konkordato + h.iflas + h.diger, yuk = t / mx * 145;
        const par = (n, s) => n ? `<b class="${s}" style="height:${n / Math.max(t, 1) * yuk}px"></b>` : "";
        return `<div class="sutun" tabindex="0" style="--i:${i}"><div class="ip">${esc(fmt.kisaGun(h.baslangic))} haftası: ${h.konkordato} konkordato, ${h.iflas} iflas${h.diger ? `, ${h.diger} diğer` : ""}</div><strong class="sutun-deger">${fmt.sayi(t)}</strong><div class="yigin">${par(h.konkordato, "k")}${par(h.iflas, "i")}${par(h.diger, "d")}</div><span>${esc(fmt.kisaGun(h.baslangic))}</span></div>`; }).join("")}</div>
    </div>
    <div class="kart gir" style="--i:5"><div class="kart-bas"><h2>İllere göre</h2><a class="bagla" href="#radar">Radar</a></div><p class="kart-alt">İlanların dağıldığı ilk 8 il</p>
      <div class="cubuklar">${iller.map((x, i) => `<div class="cubuk tik" style="--i:${i}" data-git="#radar?il=${encodeURIComponent(x.il)}"><span>${esc(x.il)}</span><i style="width:${x.n / imx * 100}%"${x.il === "Ankara" ? "" : ' class="gri"'}></i><em>${x.n}</em></div>`).join("") || bosDurum("İlan yok.")}</div></div>
  </div>
  <div class="izgara i2 bosluk">
    <div class="kart gir" style="--i:6"><div class="kart-bas"><h2>Riskli firmalar</h2><a class="bagla" href="#radar?eslesen=1">Tümü</a></div><p class="kart-alt">Konkordato ya da iflas ilanı çıkan OSTİM firmaları; önce küme üyeleri</p>
      <ul class="liste">${d.riskli.map((f, i) => `<li class="tik gir" style="--i:${i}" data-firma="${esc(f.anahtar)}" data-sekme="zincir">${logoK(f)}<div class="govde"><div class="ad">${esc(f.ad)}</div><div class="kucuk">${esc(fmt.gun(f.son_risk?.tarih))}, ${esc(f.son_risk?.tur || TUR_AD[f.son_risk?.kategori] || "ilan")}</div></div><div class="cipler">${f.kumeler.map(k => `<span class="cip kirmizi">${esc(kumeAd(k))}</span>`).join("") || '<span class="cip">Rehber</span>'}</div></li>`).join("") || `<li>${bosDurum("Şu an OSTİM firmasına ait ilan yok.", "İyi haber.")}</li>`}</ul></div>
    <div class="kart gir" style="--i:7"><div class="kart-bas"><h2>Son ilanlar</h2><a class="bagla" href="#radar">Zincir radarı</a></div><p class="kart-alt">En yeni konkordato ve iflas ilanları</p>
      <ul class="liste">${d.ilan.son.map((r, i) => `<li class="tik gir" style="--i:${i}" data-ilan="${esc(r.url)}" data-baslik="${esc(r.baslik)}"><span class="cip ${r.kategori === "iflas" ? "kirmizi" : r.kategori === "konkordato" ? "amber" : ""}">${esc(TUR_AD[r.kategori] || "İlan")}</span><div class="govde"><div class="ad">${esc(r.baslik)}</div><div class="kucuk">${esc(fmt.gun(r.tarih))}${r.il ? ", " + esc(r.il) : ""}</div></div>${r.anahtar ? `<button class="cip kirmizi" data-firma="${esc(r.anahtar)}" data-sekme="zincir">OSTİM</button>` : ""}</li>`).join("")}</ul></div>
  </div>
  <div class="izgara i3 bosluk">
    <div class="kart gir" style="--i:8"><div class="kart-bas"><h2>Kümeler</h2><a class="bagla" href="#kumeler">Aç</a></div><p class="kart-alt">Üye sayısına göre</p>
      <div class="cubuklar">${d.kumeler.map((k, i) => `<div class="cubuk tik" style="--i:${i}" data-git="#kumeler?k=${k.kod}"><span>${esc(kumeAd(k.kod))}</span><i style="width:${k.firma_sayisi / kmx * 100}%"></i><em>${k.firma_sayisi}</em></div>`).join("")}</div></div>
    <div class="kart gir" style="--i:9"><div class="kart-bas"><h2>İşler</h2><a class="bagla" href="#isler">Yönet</a></div><p class="kart-alt">Veri çekme işlerinin son durumu</p>
      <ul class="liste">${d.isler.map(j => `<li class="tik" data-git="#isler"><span class="durum ${j.calisiyor ? "amber canli" : j.son ? (IS_DURUM[j.son.durum] || [""])[0] : ""}"></span><div class="govde"><div class="ad">${esc(j.ad)}</div><div class="kucuk">${j.calisiyor ? "Çalışıyor" : j.son ? esc(fmt.once(j.son.bitis)) + ", " + esc((IS_DURUM[j.son.durum] || ["", j.son.durum])[1].toLowerCase()) : "Henüz çalışmadı"}</div></div><span class="kucuk">${j.aktif ? esc(fmt.sonra(j.sonraki)) : "kapalı"}</span></li>`).join("") || bosDurum("İş yok.")}</ul></div>
    <div class="kart gir" style="--i:10"><div class="kart-bas"><h2>Haberler</h2><a class="bagla" href="#haberler">Tümü</a></div><p class="kart-alt">OSTİM ve küme sitelerinden</p>
      <ul class="liste">${d.haberler.slice(0, 5).map(h => `<li class="tik" data-haber="${esc(h.url)}"><div class="govde"><div class="ad" style="white-space:normal">${esc(h.baslik)}</div><div class="kucuk">${esc(fmt.gun(h.tarih))}, ${esc(h.kaynak === "ostim" ? "OSTİM" : kumeAd(h.kaynak))}</div></div></li>`).join("") || `<li>${bosDurum("Henüz haber çekilmedi.", "Haberler işi ilk turda dolduracak.")}</li>`}</ul></div>
  </div>`;
  sayaclar(sec);
};

function logoK(f, buyuk = false) {
  const kaynak=String(f.logo||"").trim();
  const u = /(?:no[-_]?image|placeholder|default[-_]?logo|resim[-_]?yok|logo[-_]?yok|no[-_]?logo|gorsel[-_]?yok)/i.test(kaynak) ? "" : guvenliUrl(kaynak);
  const yedek = f.anahtar && u ? gorselUrl(f.anahtar,-1,true) : "";
  return `<span class="logo-k"${buyuk ? ' style="width:54px;height:54px"' : ""}>${u ? `<img class="logo-img" data-yedek="${esc(yedek)}" src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-harf="${esc(bastaHarf(f.ad))}">` : esc(bastaHarf(f.ad))}</span>`;
}
document.addEventListener("error", e => {
  const t=e.target;
  if (t.tagName!=="IMG" || !t.classList.contains("logo-img")) return;
  if(t.dataset.yedek) { const adres=t.dataset.yedek; delete t.dataset.yedek; t.src=adres; }
  else t.replaceWith(document.createTextNode(t.dataset.harf||""));
}, true);

function rozetler(d) {
  const r = $("#say-radar"), k = $("#say-riskli");
  if (r) r.textContent = d.ilan.son7 || "";
  if (k) k.textContent = d.firma.riskli || "";
}

// ---------------- zincir radarı ----------------
let RADAR_OZET = null;
GORUNUM.radar = async (sec, p) => {
  const st = { il: p.il ?? "", kategori: p.kategori ?? "", q: p.q ?? "", eslesen: p.eslesen === "1" };
  sec.innerHTML = `<div class="bas"><div><h1>Zincir radarı</h1><p id="r-alt">Konkordato ve iflas ilanları. Firma adı OSTİM kümeleri ya da rehberiyle eşleşirse işaretlenir.</p></div>
    <div class="bas-dug">${BEN.admin ? `<button class="dug" data-is="radar">${ik("yenile")} Şimdi güncelle</button>` : ""}</div></div>
    <div id="r-risk"></div><div class="radar-ozet" id="r-ozet" role="status"></div><div class="kart"><div class="filtre">
      <div class="ara-kutu">${ik("ara")}<input class="g" id="r-q" type="search" placeholder="Firma, sektör ya da mahkeme ara" value="${esc(st.q)}"></div>
      <select class="g" id="r-il" aria-label="İl"><option value="">Tüm iller</option></select>
      <select class="g" id="r-kat" aria-label="İlan türü"><option value="">Tüm türler</option></select>
      <label class="anahtar"><input type="checkbox" id="r-es"${st.eslesen ? " checked" : ""}> Sadece OSTİM'e dokunanlar</label>
    </div><div class="tablo-kap"><table class="tablo"><thead><tr><th>Tarih</th><th>Firma</th><th>İlan</th><th>İl</th><th>Sektör</th><th>Mahkeme</th><th></th></tr></thead><tbody id="r-liste"><tr><td colspan="7">${isk(5)}</td></tr></tbody></table></div><div id="r-sayfa"></div></div>`;
  st.sayfa = +p.sayfa || 1;
  api("/api/panel/ilanlar?" + qs({ eslesen: 1, sayfa: 1, boyut: 10 })).then(d => {
    const kap = $("#r-risk", sec); if (!kap || !d.satirlar.length) return;
    kap.innerHTML = `<div class="risk-bas">${ik("uyari")}<b>OSTİM'e dokunan son ilanlar</b><span class="kucuk">${fmt.sayi(d.toplam)} ilan bir OSTİM firmasıyla eşleşti. Firma profilini görmek için kartı seçin.</span></div>
      <div class="risk-kartlar">${d.satirlar.slice(0, 6).map((r, i) => `<button class="risk-kart egik" style="--i:${i}" data-firma="${esc(r.anahtar)}">${logoK({ ad: r.firma_ad || r.baslik, logo: r.logo })}<span><b>${esc(r.firma_ad || r.baslik)}</b><small>${esc(r.tur || TUR_AD[r.kategori] || "İlan")}, ${esc(fmt.gun(r.tarih))}</small></span></button>`).join("")}</div>`;
  }).catch(() => {});
  RADAR_OZET = RADAR_OZET || await api("/api/panel/ozet");
  const o = RADAR_OZET;
  o.iller.forEach(il => $("#r-il", sec).add(new Option(il, il)));
  o.kategoriler.forEach(k => $("#r-kat", sec).add(new Option(TUR_AD[k] || k, k)));
  $("#r-il", sec).value = st.il; $("#r-kat", sec).value = st.kategori;
  if (o.son_alim) $("#r-alt", sec).textContent = `Konkordato ve iflas ilanları. Son güncelleme ${fmt.once(o.son_alim)}. OSTİM kümeleri ya da rehberiyle eşleşen firmalar işaretlenir.`;
  const yukle = async () => {
    hashYaz("radar", { il: st.il, kategori: st.kategori, q: st.q, eslesen: st.eslesen ? "1" : "", sayfa: st.sayfa > 1 ? st.sayfa : "" });
    const d = await api("/api/panel/ilanlar?" + qs({ il: st.il, kategori: st.kategori, q: st.q, eslesen: st.eslesen ? 1 : "", sayfa: st.sayfa, boyut: 25 }));
    const rows = d.satirlar; st.sayfa = d.sayfa;
    const tb = $("#r-liste", sec);
    if (!tb) return;
    $("#r-ozet",sec).innerHTML=`<strong>${fmt.sayi(d.toplam)} ilan</strong><span>${esc(st.il||"Tüm iller")}</span><span>${esc(TUR_AD[st.kategori]||st.kategori||"Tüm türler")}</span>${st.eslesen ? "<span>OSTİM ile eşleşenler</span>" : ""}<a class="bagla" href="#radar">Filtreleri sıfırla</a>`;
    tb.innerHTML = rows.length ? rows.map((r, i) => `<tr class="gir" style="--i:${i}" ${r.anahtar ? `data-firma="${esc(r.anahtar)}"` : `data-ilan="${esc(r.url)}" data-baslik="${esc(r.baslik)}"`}>
      <td class="kucuk" style="white-space:nowrap">${esc(fmt.gun(r.tarih))}</td>
      <td><div class="ad">${esc(r.baslik)}</div><div class="cipler" style="margin-top:4px">${r.kumeler.map(k => `<button class="cip kirmizi" data-firma="${esc(r.anahtar)}" data-sekme="zincir">${esc(kumeAd(k))} kümesi</button>`).join("")}${r.anahtar && !r.kumeler.length ? `<button class="cip amber" data-firma="${esc(r.anahtar)}" data-sekme="zincir">OSTİM rehberinde</button>` : ""}${r.dosya_no ? `<span class="kucuk">${esc(r.dosya_no)}</span>` : ""}</div></td>
      <td><span class="cip ${r.kategori === "iflas" ? "kirmizi" : r.kategori === "konkordato" ? "amber" : ""}">${esc(r.tur || TUR_AD[r.kategori] || "–")}</span></td>
      <td>${esc(r.il || "–")}</td><td class="kucuk">${esc(r.sektor || "–")}</td><td class="kucuk">${esc(r.mahkeme || "–")}</td>
      <td class="sag">${r.anahtar ? `<button class="dug kucuk hayalet" data-ilan="${esc(r.url)}" data-baslik="${esc(r.baslik)}">İlan</button>` : `<span class="satir-menu">${ik("ok")}</span>`}</td></tr>`).join("")
      : `<tr><td colspan="7">${bosDurum("Bu filtreyle ilan yok.", "Filtreleri gevşetmeyi dene.")}</td></tr>`;
    sayfalayici($("#r-sayfa", sec), { sayfa: d.sayfa, toplam: d.toplam, boyut: d.boyut, git: y => { st.sayfa = y; yukle(); $("#r-liste", sec)?.closest(".kart")?.scrollIntoView({ behavior: AZ_HAREKET ? "auto" : "smooth", block: "start" }); } });
  };
  let zam;
  $("#r-q", sec).oninput = e => { st.q = e.target.value.trim(); st.sayfa = 1; clearTimeout(zam); zam = setTimeout(yukle, 260); };
  $("#r-il", sec).onchange = e => { st.il = e.target.value; st.sayfa = 1; yukle(); };
  $("#r-kat", sec).onchange = e => { st.kategori = e.target.value; st.sayfa = 1; yukle(); };
  $("#r-es", sec).onchange = e => { st.eslesen = e.target.checked; st.sayfa = 1; yukle(); };
  await yukle();
};

// ---------------- firma rehberi ----------------
// Rehber seçimlerinde veri ve değişim olayları select üzerinde kalır.
function rehberSecim(el) {
  if (!HTMLElement.prototype.showPopover) return;
  const etiket = el.getAttribute("aria-label");
  const kume = el.dataset.filtre === "kume";
  const satir = opt => {
    const ad = opt.textContent.replace(/ \([\d.]+\)$/, "");
    const say = opt.textContent.slice(ad.length).replace(/[()]/g, "");
    const logo = kume && KUME_KISA[opt.value] ? kumeLogo(opt.value) : "";
    return logo + '<span class="sec-ad">' + esc(ad) + '</span>' +
      (say ? '<small>' + esc(say) + '</small>' : "");
  };
  let dug = el._dug;
  if (!dug) {
    dug = el._dug = document.createElement("button");
    dug.type = "button";
    dug.className = "sec-dug";
    dug.dataset.kontrol = el.id;
    dug.setAttribute("aria-haspopup","dialog");
    dug.setAttribute("aria-expanded","false");
    el.hidden = true;
    el.after(dug);
    dug.onclick = () => {
      const pop = document.createElement("div");
      pop.className = "sec-menu";
      pop.popover = "auto";
      pop.setAttribute("role","dialog");
      pop.setAttribute("aria-label",etiket);
      pop.innerHTML = '<div class="sec-ara">'+ik("ara")+'<input type="search" autocomplete="off"></div><div class="sec-sonuc"></div>';
      const q = $("input",pop), liste = $(".sec-sonuc",pop);
      q.placeholder = etiket + " ara…";
      q.setAttribute("aria-label",q.placeholder);
      const katla = s => s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replaceAll("ı","i");
      function ciz() {
        const ara = katla(q.value.trim());
        liste.innerHTML = Array.from(el.options).filter(o =>
          katla(o.textContent + (kume ? " "+(KUME_KOD[o.value] || o.value) : "")).includes(ara)
        ).map(o => '<button type="button" data-index="'+o.index+'" aria-pressed="'+o.selected+'">'+
          satir(o)+(o.selected ? ik("tik") : "")+'</button>').join("") || '<p role="status">Eşleşen seçenek yok.</p>';
        liste.scrollTop = 0;
      }
      function yerlestir() {
        const r = dug.getBoundingClientRect();
        const alt = innerHeight-r.bottom-18, ust = r.top-18;
        const yukari = alt<310 && ust>alt;
        const w = Math.min(innerWidth-24,Math.max(300,r.width));
        Object.assign(pop.style, {
          width:w+"px", left:Math.max(12,Math.min(innerWidth-w-12,r.left))+"px",
          top:yukari?"auto":r.bottom+6+"px", bottom:yukari?innerHeight-r.top+6+"px":"auto",
          maxHeight:Math.min(420,Math.max(100,yukari?ust:alt))+"px"
        });
      }
      const kapat = () => { pop.hidePopover(); dug.focus({preventScroll:true}); };
      const sec = b => {
        const index = Number(b.dataset.index);
        kapat();
        if(index === el.selectedIndex) return;
        el.selectedIndex=index;
        rehberSecim(el);
        el.dispatchEvent(new Event("change",{bubbles:true}));
      };
      q.oninput=ciz;
      liste.onclick=e=>{ const b=e.target.closest("button"); if(b) sec(b); };
      pop.onkeydown=e=>{
        if(e.key==="Escape"){ e.preventDefault(); e.stopPropagation(); kapat(); return; }
        const opts=$$("button",liste);
        if(e.key==="Enter" && e.target===q && opts.length){ e.preventDefault(); sec(opts[0]); return; }
        if(!["ArrowDown","ArrowUp"].includes(e.key)) return;
        e.preventDefault();
        const i=opts.indexOf(e.target);
        const hedef=e.key==="ArrowDown" ? opts[i+1] : i===-1 ? opts.at(-1) : opts[i-1];
        (hedef||q).focus();
      };
      pop.onfocusout=e=>{ if(e.relatedTarget && !pop.contains(e.relatedTarget)) pop.hidePopover(); };
      const temizle = () => {
        dug.setAttribute("aria-expanded","false");
        window.removeEventListener("resize",yerlestir);
        window.removeEventListener("scroll",yerlestir);
        window.removeEventListener("hashchange",temizle);
        pop.remove();
      };
      pop.addEventListener("toggle",e=>{if(e.newState==="closed") temizle();});
      window.addEventListener("resize",yerlestir);
      window.addEventListener("scroll",yerlestir);
      window.addEventListener("hashchange",temizle);
      document.body.append(pop);
      ciz(); yerlestir(); pop.showPopover();
      dug.setAttribute("aria-expanded","true");
      q.focus({preventScroll:true});
      $('button[aria-pressed=true]',liste)?.scrollIntoView({block:"nearest"});
    };
  }
  const opt=el.selectedOptions[0] || el.options[0];
  dug.innerHTML = satir(opt) + ik("ok");
  dug.setAttribute("aria-label",etiket + ", " + opt.textContent);
}

GORUNUM.firmalar = async (sec, p) => {
  const st = { q: p.q || "", kume: p.kume || "", sektor: p.sektor || "", sertifika: p.sertifika || "", durum: p.durum || "", sirala: p.sirala || "ad", sayfa: 1 };
  sec.innerHTML = `<div class="bas"><div><h1>Firma rehberi</h1><p id="f-alt">Küme üyeleri, OSTİM firma rehberi, künye ve web sitesi bilgileri tek listede.</p></div></div>
  <div class="kart f-bar"><div class="filtre" style="margin:0"><div class="ara-kutu">${ik("ara")}<input class="g" id="f-q" type="search" aria-label="Firma adı, faaliyet alanı ya da sektör" placeholder="Firma adı, faaliyet alanı ya da sektör" value="${esc(st.q)}"></div>
      <select class="g" id="f-sek" aria-label="Sektör"><option value="">Tüm sektörler</option></select>
      <select class="g" id="f-ser" aria-label="Sertifika"><option value="">Tüm sertifikalar</option></select>
      <select class="g" id="f-sira" aria-label="Sıralama"><option value="ad">Ad · A → Z</option><option value="ters">Ad · Z → A</option><option value="alan">En çok faaliyet alanı</option><option value="kume">Küme üyeliğine göre</option><option value="risk">Riske göre</option><option value="sertifika">Sertifikaya göre</option></select></div>
    <div id="f-yuz"></div></div>
  <div class="f-ust"><p class="kucuk" id="f-say" style="margin:0"></p><div id="f-etkin" class="cipler"></div></div>
  <div class="firma-izgara" id="f-liste"></div><div class="daha" id="f-daha"></div>`;
  $("#f-sira", sec).value = st.sirala;
  let istekNo = 0;
  const yuzCiz = y => {
    const kumeler = Object.entries(y.kume).sort((a, b) => b[1] - a[1]);
    const dur = [["riskli", "İlanı çıkan", "uyari"], ["kopru", "Birden çok kümede", "kopru"], ["profil", "Web profili var", "web"], ["site-kapali", "Sitesi kapalı", "kapat"], ["kunyesiz", "Künyesi okunmamış", "belge"]];
    $("#f-yuz", sec).innerHTML = `<select class="g" aria-label="Küme" data-filtre="kume"><option value="">Tüm kümeler</option>${kumeler.map(([k,n])=>`<option value="${esc(k)}">${esc(k==="yok"?"Küme dışı":kumeAd(k))} (${fmt.sayi(n)})</option>`).join("")}</select>
      <select class="g" aria-label="Firma durumu" data-filtre="durum"><option value="">Tüm durumlar</option>${dur.map(([k,ad])=>`<option value="${k}">${ad} (${fmt.sayi(y.durum[k]||0)})</option>`).join("")}</select>
      <a class="dug" href="#firmalar">Temizle</a>`;
    $$("[data-filtre]",sec).forEach(el => {
      el.value = st[el.dataset.filtre];
      el.onchange = () => { st[el.dataset.filtre] = el.value; st.sayfa=1; yukle(); };
    });
    const sek = $("#f-sek", sec), ser = $("#f-ser", sec);
    sek.innerHTML = `<option value="">Tüm sektörler</option>` + (st.sektor && !y.sektor.some(x => x.ad === st.sektor) ? `<option>${esc(st.sektor)}</option>` : "") + y.sektor.map(x => `<option value="${esc(x.ad)}">${esc(x.ad)} (${fmt.sayi(x.n)})</option>`).join("");
    ser.innerHTML = `<option value="">Tüm sertifikalar</option>` + y.sertifika.map(x => `<option value="${esc(x.ad)}">${esc(x.ad)} (${fmt.sayi(x.n)})</option>`).join("");
    sek.value = st.sektor; ser.value = st.sertifika;
    $$(".f-bar select",sec).forEach(rehberSecim);
    const et = [st.kume && ["kume",st.kume==="yok"?"Küme dışı":kumeAd(st.kume)], st.durum && ["durum",dur.find(x=>x[0]===st.durum)?.[1] || st.durum],st.sektor && ["sektor", st.sektor], st.sertifika && ["sertifika", st.sertifika]].filter(Boolean);
    $("#f-etkin", sec).innerHTML = et.map(([k, v]) => `<button class="cip koyu" data-sil="${k}">${esc(v)} ${ik("kapat")}</button>`).join("");
  };
  const kartlar = (l, bas) => l.map((f, i) => `<button class="fk egik gir${f.risk ? " riskli" : ""}" title="${esc(f.ad)}" style="--i:${Math.min(i,6)}" data-firma="${esc(f.anahtar)}">
      <div class="fk-ust">${logoK(f)}<div style="min-width:0"><div class="ad">${esc(f.ad)}</div><div class="kucuk">${esc(f.sektorler[0] || (f.alan_sayi ? f.alan_sayi + " faaliyet alanı" : f.rehberde ? "OSTİM rehberi" : ""))}</div></div></div>
      <div class="cipler">${f.kumeler.map(k => `<span class="uye-logo" title="${esc(kumeAd(k))}">${kumeLogo(k)}<span>${esc(kumeAd(k))}</span></span>`).join("")}${f.risk ? `<span class="cip kirmizi">${ik("uyari")} ilan</span>` : ""}${f.sertifikalar.slice(0, 1).map(s => `<span class="rozet">${ik("sertifika")}${esc(s)}</span>`).join("")}</div>
      <div class="fk-alt">${f.telefon ? `<span title="${esc(f.telefon)}">${ik("telefon")}</span>` : ""}${f.eposta ? `<span title="${esc(f.eposta)}">${ik("eposta")}</span>` : ""}${f.web ? `<span title="${esc(f.web)}">${ik("web")}</span>` : ""}${f.web_durum && SITE_KAPALI.includes(f.web_durum) ? `<span class="cip kirmizi">site kapalı</span>` : f.web_durum === "ok" ? '<span class="cip yesil">web profili</span>' : ""}</div></button>`).join("");
  const yukle = async (ekle = false) => {
    const istek = ++istekNo;
    ekle = false;
    { hashYaz("firmalar", { q: st.q, kume: st.kume, sektor: st.sektor, sertifika: st.sertifika, durum: st.durum, sirala: st.sirala === "ad" ? "" : st.sirala }); $("#f-liste", sec).innerHTML = Array.from({ length: 6 }, () => `<div class="kart">${isk(3)}</div>`).join(""); }
    const d = await api("/api/panel/firmalar?" + qs({ ...st, boyut: 24 }));
    if (istek !== istekNo || !$("#f-liste", sec)) return;
    yuzCiz(d.yuzler);
    $("#f-say", sec).textContent = `${fmt.sayi(d.toplam)} firma`;
    const bas = (d.sayfa - 1) * d.boyut;
    if (ekle) $("#f-liste", sec).insertAdjacentHTML("beforeend", kartlar(d.firmalar, bas));
    else $("#f-liste", sec).innerHTML = d.firmalar.length ? kartlar(d.firmalar, 0) : `<div class="kart" style="grid-column:1/-1">${bosDurum("Bu filtreyle firma yok.")}</div>`;
    sayfalayici($("#f-daha", sec), { sayfa: d.sayfa, toplam: d.toplam, boyut: d.boyut, git: y => { st.sayfa = y; yukle(); $("#f-say", sec)?.scrollIntoView({ behavior: AZ_HAREKET ? "auto" : "smooth", block: "center" }); } });
  };
  sec.addEventListener("click", e => {
    const b = e.target.closest("#f-yuz button, #f-etkin button"); if (!b) return;
    if (b.dataset.sil) st[b.dataset.sil] = "";
    else return;
    st.sayfa = 1; yukle();
  });
  $("#f-sek", sec).onchange = e => { st.sektor = e.target.value; st.sayfa = 1; yukle(); };
  $("#f-ser", sec).onchange = e => { st.sertifika = e.target.value; st.sayfa = 1; yukle(); };
  let zam;
  $("#f-q", sec).oninput = e => { st.q = e.target.value.trim(); st.sayfa = 1; clearTimeout(zam); zam = setTimeout(() => yukle(), 280); };
  $("#f-sira", sec).onchange = e => { st.sirala = e.target.value; st.sayfa = 1; yukle(); };
  await yukle();
};

// ---------------- kümeler ----------------
GORUNUM.kumeler = async (sec, p) => {
  sec.innerHTML = `<div class="bas"><div><h1>Kümeler</h1><p id="k-alt">OSTİM kümeleri, faaliyet alanları ve üye firmalar.</p></div></div><div class="kume-seridi" id="k-kart">${'<div class="kart">' + isk(2) + "</div>"}</div><div id="k-detay"></div>`;
  const ks = await api("/api/panel/kumeler");
  if (!ks.length) { $("#k-kart", sec).innerHTML = `<div class="kart">${bosDurum("Küme verisi henüz çekilmedi.")}</div>`; return; }
  $("#k-alt", sec).textContent = `${ks.length} küme, ${fmt.sayi(ks.reduce((a, k) => a + k.firma_sayisi, 0))} üyelik. Son çekim ${fmt.once(Math.max(...ks.map(k => k.alindi)))}.`;
  $("#k-kart", sec).innerHTML = ks.map((k, i) => `<button class="kk egik gir" style="--i:${i}" data-kod="${esc(k.kod)}">${kumeLogo(k.kod)}<b data-say="${k.firma_sayisi}">0</b><span class="kk-ad">${KUME_KOD[k.kod] ? `<strong>${KUME_KOD[k.kod]}</strong> ` : ""}${esc(kumeAd(k.kod))}</span><small>${k.alan_sayisi ? k.alan_sayisi + " faaliyet alanı" : "Alan listesi yok"}${k.riskli ? `, <em class="kirmizi-y">${k.riskli} riskli</em>` : ""}</small></button>`).join("");
  sayaclar(sec);
  let veri = null, alan = "", ara = "", ilkAlan = p.alan || "";
  const ciz = () => {
    const mx = Math.max(1, ...veri.dagilim.map(x => x.n));
    const qq = kucuk(ara);
    const fl = alan ? veri.firmalar.filter(f => (!alan || f.alanlar.includes(alan)) && (!qq || kucuk(f.ad).includes(qq))) : [];
    const I = veri.istatistik || {};
    $("#k-detay", sec).innerHTML = `<div class="kart kume-bilgi gir">${kumeLogo(veri.kume.kod)}<div><h2><button type="button" class="kb-ad" data-kume-ac="${esc(veri.kume.kod)}">${esc(veri.kume.ad)}${KUME_KOD[veri.kume.kod] ? ` (${KUME_KOD[veri.kume.kod]})` : ""}</button></h2><p>${esc(veri.kume.bilgi || "")}</p>
      <div class="cipler">${[["uye", "üye"], ["alan", "faaliyet alanı"], ["kunye", "künyesi okundu"], ["profil", "web profili"], ["sertifikali", "sertifikalı"], ["kopru", "köprü firma"], ["riskli", "ilanı çıkan"]].map(([k, a]) => I[k] != null ? `<span class="cip ${k === "riskli" && I[k] ? "kirmizi" : ""}"><b>${fmt.sayi(I[k])}</b> ${a}</span>` : "").join("")}</div>
      ${!veri.dagilim.length && (veri.sektor || []).length ? `<p class="kucuk" style="margin-top:8px">Bu kümenin sitesinde faaliyet alanı listesi yok. Üyelerin OSTİM rehberindeki sektörleri: ${esc(veri.sektor.slice(0, 8).map(x => `${x.ad} (${x.n})`).join(", "))}.</p>` : ""}
      ${(veri.sertifika || []).length ? `<p class="kucuk" style="margin-top:4px">Sertifikalar: ${esc(veri.sertifika.map(x => `${x.ad} (${x.n})`).join(", "))}</p>` : ""}
      <button type="button" class="dug kucuk" style="margin-top:10px" data-kume-ac="${esc(veri.kume.kod)}">${ik("kume")} Küme hakkında</button></div></div>
      <div class="alan-detay">
      <div class="kart"><h2>Faaliyet alanları</h2><p class="kart-alt">${veri.dagilim.length ? "Üyeleri görmek için bir alan seçin." : "Küme faaliyet listesi paylaşılmamış. Rehberdeki sektörlere göre inceleyin."}</p>
        <div class="alanlar">${veri.dagilim.map(x => `<button class="alan-sec" aria-pressed="${x.alan===alan}" data-alan="${esc(x.alan)}"><span>${esc(x.alan)}</span><b>${x.n}</b><i style="width:${100*x.n/mx}%"></i></button>`).join("") || (veri.sektor||[]).map(x=>`<a class="dug" href="#firmalar?kume=${encodeURIComponent(veri.kume.kod)}&amp;sektor=${encodeURIComponent(x.ad)}">${esc(x.ad)} · ${x.n}</a>`).join("")}</div>
        <a class="dug" href="#firmalar?kume=${encodeURIComponent(veri.kume.kod)}">Küme üyelerini rehberde aç</a></div>
      <div class="kart" id="alan-uyeler" ${alan?"":"hidden"}><div class="kart-bas"><h2>${alan ? esc(alan) : "Üye firmalar"} <span class="kucuk">(${fl.length})</span></h2><a class="bagla" href="${esc(guvenliUrl(veri.kume.site))}" target="_blank" rel="noopener">Küme sitesi</a></div>
        <p class="kart-alt">${esc(veri.kume.ad)}</p>
        <div class="ara-kutu" style="margin-bottom:8px">${ik("ara")}<input class="g" id="k-ara" placeholder="Üyelerde ara" value="${esc(ara)}"></div>
        <ul class="liste" id="k-uye"></ul><div id="k-sayfa"></div></div></div>`;
    const uyeCiz = l => l.map((f, i) => `<li class="tik gir" style="--i:${i}" ${f.anahtar ? `data-firma="${esc(f.anahtar)}"` : `data-firma-url="${esc(f.url)}"`}>${logoK(f)}<div class="govde"><div class="ad">${esc(f.ad)}</div><div class="cipler" style="margin-top:3px">${f.alanlar.slice(0, 3).map(a => `<span class="cip">${esc(a)}</span>`).join("")}${f.alanlar.length > 3 ? `<span class="cip">+${f.alanlar.length - 3}</span>` : ""}</div></div><button class="dug kucuk" data-firma-url="${esc(f.url)}" data-sekme="zincir">${ik("kirik")} Düşerse?</button></li>`).join("") || `<li>${bosDurum("Eşleşen üye yok.")}</li>`;
    if (alan) yerelSayfa($("#k-sayfa", sec), fl, 12, (l) => { $("#k-uye", sec).innerHTML = uyeCiz(l); });
    $("#k-ara", sec).oninput = e => { ara = e.target.value; const pos = e.target.selectionStart; ciz(); const yeni = $("#k-ara", sec); yeni.focus(); yeni.setSelectionRange(pos, pos); };
    $$(".alan-sec", sec).forEach(b => b.onclick = () => { alan = alan === b.dataset.alan ? "" : b.dataset.alan; ara=""; hashYaz("kumeler",{k:veri.kume.kod,alan}); ciz(); if(alan) $("#alan-uyeler",sec).scrollIntoView({block:"start"}); });
  };
  let secimNo=0;
  const sec_ = async kod => {
    const sira=++secimNo;
    $$(".kk", sec).forEach(b => b.classList.toggle("on", b.dataset.kod === kod));
    hashYaz("kumeler", { k: kod });
    $("#k-detay", sec).innerHTML = `<div class="kart">${isk(6)}</div>`;
    const detay = await api("/api/panel/kume?kod=" + encodeURIComponent(kod));
    if (sira!==secimNo) return;
    veri=detay;
    alan = ilkAlan && veri.dagilim.some(x => x.alan === ilkAlan) ? ilkAlan : ""; ilkAlan = ""; ara = ""; ciz();
  };
  $("#k-kart", sec).onclick = e => { const b = e.target.closest(".kk"); if (b) sec_(b.dataset.kod); };
  sec.onclick = e => { const b = e.target.closest("[data-kume-ac]"); if (b) kumeAc(b.dataset.kumeAc); };
  await sec_(ks.some(k => k.kod === p.k) ? p.k : ks[0].kod);
};

// Kümenin kendini anlattığı sayfa: tanıtım, yönetim, projeler, üyelik, iletişim (kümenin sitesinden okunur)
function metinCiz(sat) {
  let out = "", liste = [];
  const bosalt = () => { if (liste.length) out += `<ul class="kh-liste">${liste.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`; liste = []; };
  for (const s of sat) {
    const m = s.match(/^[•·\-–]\s*(.+)$/);
    if (m) { liste.push(m[1]); continue; }
    bosalt();
    const b = s.replace(/^# /, "");
    out += s.startsWith("# ") || (b.length < 80 && b.length > 6 && (b === b.toLocaleUpperCase("tr") || !/[.:;,…”"]$/.test(b))) ? `<h4>${esc(b)}</h4>` : `<p>${esc(b)}</p>`;
  }
  bosalt();
  return out;
}
async function kumeAc(kod) {
  modalAc(kumeAd(kod), "", isk(6));
  try {
    const [b, k] = await Promise.all([api("/api/panel/kume-bilgi?kod=" + encodeURIComponent(kod)), api("/api/panel/kume?kod=" + encodeURIComponent(kod))]);
    $("#m-baslik").textContent = b.ad;
    $("#m-alt").textContent = [KUME_KOD[kod], b.yil && `${b.yil} yılından beri`].filter(Boolean).join(", ");
    const I = k.istatistik || {}, il = b.iletisim || {}, hak = b.hakkinda || [], Y = b.yonetim || [];
    const tel = (il.telefon || "").replace(/[^\d+]/g, "").slice(0, 13);
    const kurullar = [...new Set(Y.map(x => x.kurul))].sort((a, c) => ["Yönetim Kurulu", "Denetim Kurulu", "Disiplin Kurulu", "Ekip"].indexOf(a) - ["Yönetim Kurulu", "Denetim Kurulu", "Disiplin Kurulu", "Ekip"].indexOf(c));
    let uz = 0; const kes = hak.findIndex(x => (uz += x.length) > 700), n = kes < 0 ? hak.length : kes + 1;
    $("#m-govde").innerHTML = `<div class="kh-ust">${kumeLogo(kod)}<div class="kh-say">${[["uye", "üye firma"], ["alan", "faaliyet alanı"], ["sertifikali", "sertifikalı üye"], ["kopru", "başka kümede de olan"]].filter(([a]) => I[a]).map(([a, t]) => `<div><b>${fmt.sayi(I[a])}</b><span>${t}</span></div>`).join("")}</div></div>
      <h3>Hakkında</h3>${hak.length ? metinCiz(hak.slice(0, n)) : `<p>${esc(b.ozet || b.bilgi || "Tanıtım bilgisi henüz okunmadı.")}</p>`}
      ${hak.length > n ? `<details class="kh-ac"><summary>Devamını oku</summary>${metinCiz(hak.slice(n))}</details>` : ""}
      ${(b.misyon || []).length ? `<div class="kh-iki">${b.misyon.map(x => `<div><h3>${esc(x.baslik)}</h3>${metinCiz(x.metin.split("\n"))}</div>`).join("")}</div>` : ""}
      ${kurullar.map(q => `<h3>${esc(q)}</h3><div class="kh-kurul">${Y.filter(x => x.kurul === q).map(x => `<div class="${/^başkan$/i.test(x.gorev) ? "bas-k" : ""}"><small>${esc(x.gorev)}</small><b>${esc(x.ad)}</b>${x.firma ? x.anahtar ? `<button type="button" class="kh-firma" data-firma="${esc(x.anahtar)}" data-modal-kapat>${esc(x.firma)}</button>` : `<span>${esc(x.firma)}</span>` : ""}</div>`).join("")}</div>`).join("")}
      ${(b.projeler || []).length ? `<h3>Projeler</h3><ul class="kh-proje">${b.projeler.map(p => `<li><a href="${esc(guvenliUrl(p.url))}" target="_blank" rel="noopener">${esc(p.ad)}</a>${p.metin ? `<p>${esc(p.metin)}${p.metin.length >= 260 ? "…" : ""}</p>` : ""}</li>`).join("")}</ul>` : ""}
      ${(k.haberler || []).length ? `<h3>Son haberler</h3><ul class="kh-proje">${k.haberler.slice(0, 5).map(h => `<li><button type="button" data-haber="${esc(h.url)}">${esc(h.baslik)}</button><p>${esc(fmt.gun(h.tarih))}</p></li>`).join("")}</ul>` : ""}
      ${(b.uyelik || []).length ? `<details class="kh-ac"><summary>Üye olmak için</summary>${metinCiz(b.uyelik)}${(b.kaynak || {}).uyelik ? `<p><a href="${esc(guvenliUrl(b.kaynak.uyelik))}" target="_blank" rel="noopener">Formlar ve güncel şartlar kümenin sitesinde</a></p>` : ""}</details>` : ""}
      ${Object.keys(il).length ? `<h3>İletişim</h3><dl class="m-bilgi">${il.adres ? `<dt>Adres</dt><dd>${esc(il.adres)}</dd>` : ""}${il.telefon ? `<dt>Telefon</dt><dd><a href="tel:${esc(tel)}">${esc(il.telefon)}</a></dd>` : ""}${il.eposta ? `<dt>E-posta</dt><dd><a href="mailto:${esc(il.eposta)}">${esc(il.eposta)}</a></dd>` : ""}</dl>` : ""}
      <div class="m-linkler"><a class="dug" href="${esc(guvenliUrl(b.site))}" target="_blank" rel="noopener">${ik("web")} Küme sitesi</a>${Object.entries(b.sosyal || {}).map(([a, u]) => `<a class="dug" href="${esc(guvenliUrl(u))}" target="_blank" rel="noopener">${esc(a)}</a>`).join("")}</div>
      ${b.alindi ? `<p class="kucuk" style="margin-top:14px">Bilgiler kümenin kendi sitesinden okundu, ${esc(fmt.once(b.alindi))}.</p>` : ""}`;
  } catch (e) { $("#m-govde").innerHTML = bosDurum(e.message); }
}

// ---------------- gizli küme ağı ----------------
const agKume = k => `<a class="aa-kume" href="#kumeler?k=${encodeURIComponent(k)}">
  ${kumeLogo(k)}<span>${esc(kumeAd(k))}</span></a>`;

function agFirma(f) {
  const hedef = f.anahtar ? `data-firma="${esc(f.anahtar)}"` : `data-firma-url="${esc(f.url)}"`;
  return `<button class="aa-firma" ${hedef}>${logoK(f)}<span>${esc(f.ad)}
    ${f.risk ? '<small class="aa-risk">İlan adıyla eşleşti</small>' : ""}</span>${ik("ok")}</button>`;
}

// Aynı arama ve küme seçimi, farklı veri gruplarında da geçerli kalır.
function agListe(kap, gruplar, kodlar) {
  let aktif = Math.max(0, gruplar.findIndex(g => g.veri.length));
  kap.innerHTML = `<div class="aa-tabs">${gruplar.map((g,i) => `<button data-grup="${i}">
    ${ik(g.ikon)}<span>${g.ad}</span><b>${fmt.sayi(g.veri.length)}</b></button>`).join("")}</div>
    <div class="aa-arac"><label class="ara-kutu">${ik("ara")}<input type="search" class="g" aria-label="Sonuçlarda ara"></label>
    <select class="g" id="kr-kume" aria-label="Küme" data-filtre="kume">
      <option value="">Tüm kümeler</option>
      ${kodlar.map(k=>`<option value="${esc(k)}">${esc(kumeAd(k))}</option>`).join("")}</select>
    <button class="dug" data-sifirla>Temizle</button></div>
    <div class="aa-bilgi"><span></span><strong aria-live="polite"></strong></div>
    <div class="aa-liste"></div><div class="aa-sayfa"></div>`;
  const ara = $("input", kap), secim = $("select", kap);
  rehberSecim(secim);
  function ciz() {
    const g = gruplar[aktif], q = kucuk(ara.value.trim());
    $$("[data-grup]",kap).forEach((b,i)=>b.setAttribute("aria-pressed",String(i===aktif)));
    ara.placeholder = g.ara;
    $(".aa-bilgi span",kap).textContent = g.bilgi;
    const liste = g.veri.filter(x=>{
      const ks = x.kumeler || [x.kume];
      return (!secim.value || ks.includes(secim.value)) &&
        (!q || kucuk([x.ad,x.alan,x.kume_firma,x.baslik,...(x.firmalar||[]).map(f=>f.ad),
          ...ks.flatMap(k=>[kumeAd(k),KUME_KOD[k]])].join(" ")).includes(q));
    });
    $(".aa-bilgi strong",kap).textContent = fmt.sayi(liste.length) + " sonuç";
    yerelSayfa($(".aa-sayfa",kap),liste,8, satirlar=>{
      $(".aa-liste",kap).innerHTML = satirlar.map(g.satir).join("") ||
        bosDurum("Eşleşen kayıt yok.", ara.value || secim.value ? "Filtreleri temizleyerek diğer kayıtları görebilirsiniz." : "");
    });
  }
  $$("[data-grup]",kap).forEach((b,i)=>b.onclick=()=>{aktif=i; ciz();});
  $("[data-sifirla]",kap).onclick=()=>{ara.value="";secim.value="";rehberSecim(secim);ciz();};
  ara.oninput=secim.onchange=ciz;
  ciz();
}

// Live cluster network: logos and names on a force layout that keeps drifting; bridge firms carry dots between their clusters.
// sec(kod|null): a cluster was focused or released, cift(kod): the shared-firm badge between the focused cluster and this one
function agKur(kap, veri, temaKutu, sec, cift) {
  const cv = document.createElement("canvas");
  kap.prepend(cv);
  const ctx = cv.getContext("2d"), ip = $(".ag-ip", kap), YAZI = "'Mona Sans', sans-serif";
  let W = 0, H = 0, gw = 0, gh = 0, taban = 1, zoom = 1, px = 0, py = 0, raf = 0, alfa = 1;
  let uzerinde = null, odak = null, tut = null, temaGoster = true, rozetler = [], renk = {};
  const resim = (src, yedek) => {
    const r = new Image(); r.referrerPolicy = "no-referrer";
    r.onerror = () => { if (yedek) { r.src = yedek; yedek = ""; } };
    r.src = src; return r;
  };
  const N = veri.dugumler.map((d, i) => {
    const n = { ...d, x: 0, y: 0, vx: 0, vy: 0, faz: i * 2.4, r: d.tur === "kume" ? 50 : d.tur === "tema" ? 34 : 19 };
    if (d.tur !== "tema") {
      const t = document.createElement("template");
      t.innerHTML = d.tur === "kume" ? kumeLogo(d.id.slice(2)) : logoK(d);
      const im = t.content.querySelector("img"), src = im?.getAttribute("src");
      if (src) n.logo = resim(src, im.dataset.yedek || "");
    }
    if (d.tur === "firma") {
      const k = d.ad.split(/\s+/), kisa = k.slice(0, 2).join(" ");
      n.kisa = kisa.length > 18 ? kisa.slice(0, 17) + "…" : kisa;
      n.harf = bastaHarf(d.ad);
    }
    return n;
  });
  const M = new Map(N.map(n => [n.id, n]));
  const L = veri.baglar.map(b => ({ a: M.get(b.a), b: M.get(b.b), w: b.w })).filter(l => l.a && l.b);
  const kom = new Map(N.map(n => [n, new Set([n])]));
  L.forEach(l => { kom.get(l.a).add(l.b); kom.get(l.b).add(l.a); });
  const kumeler = N.filter(n => n.tur === "kume");
  // number of firms two clusters share
  const ortak = (a, b) => [...kom.get(a)].filter(n => n.tur === "firma" && kom.get(b).has(n)).length;
  const gorunur = n => temaGoster || n.tur !== "tema";
  const renkOku = () => { const s = getComputedStyle(document.documentElement); ["--murekkep", "--kirmizi", "--sis-2", "--cizgi", "--amber-c", "--plaka", "--sis", "--mavi"].forEach(k => renk[k] = s.getPropertyValue(k).trim()); };
  renkOku();
  const boyut = () => {
    const r = kap.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (!r.width) return;
    const ilk = !W;
    W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr;
    taban = Math.min(1, Math.max(.58, W / 1350)); gw = W / taban; gh = H / taban;
    if (ilk) {
      kumeler.forEach((n, i) => { const a = i / kumeler.length * Math.PI * 2 - Math.PI / 2; n.x = gw / 2 + Math.cos(a) * gw * .32; n.y = gh / 2 + Math.sin(a) * gh * .32; });
      N.filter(n => n.tur !== "kume").forEach(n => { n.x = gw / 2 + (Math.random() - .5) * gw * .5; n.y = gh / 2 + (Math.random() - .5) * gh * .5; });
      if (AZ_HAREKET) for (let i = 0; i < 400; i++) adim();
    }
    alfa = Math.max(alfa, .5);
  };
  const guc = n => n.tur === "kume" ? 5200 : n.tur === "tema" ? 1100 : 620;
  function adim() {
    const V = N.filter(gorunur);
    for (let i = 0; i < V.length; i++) for (let j = i + 1; j < V.length; j++) {
      const a = V[i], b = V[j], dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy || .01, d = Math.sqrt(d2);
      const f = (guc(a) + guc(b)) / d2, fx = dx / d * f, fy = dy / d * f;
      a.vx -= fx; a.vy -= fy; b.vx += fx; b.vy += fy;
      const min = a.r + b.r + 20;                         // leaves room for the name under each node
      if (d < min) { const it = (min - d) / d * .5; if (a !== tut?.n) { a.x -= dx * it; a.y -= dy * it; } if (b !== tut?.n) { b.x += dx * it; b.y += dy * it; } }
    }
    L.forEach(l => {
      if (!gorunur(l.a)) return;
      const dx = l.b.x - l.a.x, dy = l.b.y - l.a.y, d = Math.sqrt(dx * dx + dy * dy) || 1, f = (d - (l.a.tur === "tema" ? 210 : 135)) * .03;
      l.a.vx += dx / d * f; l.a.vy += dy / d * f; l.b.vx -= dx / d * f; l.b.vy -= dy / d * f;
    });
    V.forEach(n => {
      n.vx += (gw / 2 - n.x) * .004; n.vy += (gh / 2 - n.y) * .008;
      if (n === tut?.n) { n.vx = n.vy = 0; return; }
      n.vx *= .55; n.vy *= .55;
      n.x = Math.max(n.r + 14, Math.min(gw - n.r - 14, n.x + n.vx * alfa));
      n.y = Math.max(n.r + 8, Math.min(gh - n.r - 28, n.y + n.vy * alfa));
    });
    alfa = Math.max(0, alfa * .986);
  }
  const yaz = (s, x, y, font, r) => {
    ctx.font = `${font} ${YAZI}`; ctx.lineWidth = 3.5; ctx.lineJoin = "round";
    ctx.strokeStyle = renk["--plaka"]; ctx.strokeText(s, x, y);
    ctx.fillStyle = r; ctx.fillText(s, x, y);
  };
  const logo = (n, en, boy) => {
    if (!(n.logo?.complete && n.logo.naturalWidth)) return false;
    const o = Math.min(en / n.logo.naturalWidth, boy / n.logo.naturalHeight), w = n.logo.naturalWidth * o, h = n.logo.naturalHeight * o;
    ctx.drawImage(n.logo, n.x - w / 2, n.y - h / 2, w, h);
    return true;
  };
  const ciz = t => {
    const dpr = window.devicePixelRatio || 1, k = taban * zoom, secili = uzerinde || odak, ks = secili && kom.get(secili);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.translate(px, py); ctx.scale(k, k);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    L.forEach(l => {
      if (!gorunur(l.a)) return;
      const tema = l.a.tur === "tema", vurgu = secili && (l.a === secili || l.b === secili), r = l.a.risk ? renk["--kirmizi"] : tema ? renk["--amber-c"] : renk["--mavi"];
      ctx.strokeStyle = vurgu ? r : renk["--sis-2"];
      ctx.globalAlpha = vurgu ? .9 : secili ? .1 : .38;
      ctx.lineWidth = (vurgu ? 1.2 : 0) + (tema ? Math.min(3.5, 1 + Math.log2(1 + l.w) * .4) : 1.3);
      ctx.setLineDash(tema ? [5, 5] : []); ctx.lineDashOffset = AZ_HAREKET ? 0 : -t / 70;
      ctx.beginPath(); ctx.moveTo(l.a.x, l.a.y); ctx.lineTo(l.b.x, l.b.y); ctx.stroke();
      if (!AZ_HAREKET && !tema && (!secili || vurgu)) {
        const p = (t / 2600 + l.a.faz) % 1;
        ctx.globalAlpha = 1; ctx.fillStyle = r;
        ctx.beginPath(); ctx.arc(l.a.x + (l.b.x - l.a.x) * p, l.a.y + (l.b.y - l.a.y) * p, vurgu ? 3.6 : 2.3, 0, 7); ctx.fill();
      }
    });
    ctx.setLineDash([]);
    rozetler = [];
    if (odak) kumeler.forEach(b => {
      const n = b === odak ? 0 : ortak(odak, b);
      if (!n) return;
      ctx.globalAlpha = .55; ctx.strokeStyle = renk["--mavi"]; ctx.lineWidth = Math.min(9, 3 + Math.sqrt(n));
      ctx.beginPath(); ctx.moveTo(odak.x, odak.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      rozetler.push({ b, n, x: (odak.x + b.x) / 2, y: (odak.y + b.y) / 2, en: 0 });
    });
    N.filter(gorunur).forEach(n => {
      const soluk = ks && !ks.has(n) && !(odak && n.tur === "kume");
      ctx.globalAlpha = soluk ? .18 : 1;
      if (n.tur === "tema") {
        ctx.font = `650 13px ${YAZI}`; const en = ctx.measureText(n.ad).width + 22;
        ctx.fillStyle = renk["--plaka"]; ctx.strokeStyle = renk["--amber-c"]; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.roundRect(n.x - en / 2, n.y - 14, en, 28, 8); ctx.fill(); ctx.stroke();
        ctx.fillStyle = renk["--murekkep"]; ctx.fillText(n.ad, n.x, n.y + 1);
        return;
      }
      const kume = n.tur === "kume", r = n.r + (n === uzerinde ? 3 : 0);
      if (n.risk && !AZ_HAREKET) {
        const p = (t / 1600) % 1;
        ctx.globalAlpha *= 1 - p; ctx.strokeStyle = renk["--kirmizi"]; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(n.x, n.y, r + 2 + p * 13, 0, 7); ctx.stroke(); ctx.globalAlpha = soluk ? .18 : 1;
      }
      ctx.fillStyle = "#fff"; ctx.strokeStyle = n.risk ? renk["--kirmizi"] : n === odak ? renk["--mavi"] : kume ? renk["--murekkep"] : renk["--sis-2"];
      ctx.lineWidth = n === odak ? 6 : kume ? 3.5 : n.risk ? 2.5 : 1.6;
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 7); ctx.fill(); ctx.stroke();
      if (!logo(n, r * 1.55, r * (kume ? .95 : 1.1))) { ctx.fillStyle = "#231f20"; ctx.font = `700 ${kume ? 18 : 12}px ${YAZI}`; ctx.fillText(kume ? n.ad : n.harf, n.x, n.y + 1); }
      if (kume) yaz(`${n.ad} · ${fmt.sayi(n.n)} üye`, n.x, n.y + r + 13, "720 15px", renk["--murekkep"]);
      else if (k > .7 || (ks && !soluk)) yaz(n.kisa, n.x, n.y + r + 9, "600 11px", n.risk ? renk["--kirmizi"] : renk["--sis"]);
    });
    ctx.globalAlpha = 1;
    rozetler.forEach(q => {
      const s = q.n + " ortak firma";
      ctx.font = `700 13px ${YAZI}`; q.en = ctx.measureText(s).width + 22;
      ctx.fillStyle = renk["--mavi"]; ctx.beginPath(); ctx.roundRect(q.x - q.en / 2, q.y - 14, q.en, 28, 14); ctx.fill();
      ctx.fillStyle = renk["--plaka"]; ctx.fillText(s, q.x, q.y + 1);
    });
  };
  const dongu = t => {
    if (W && kap.offsetParent) {
      if (alfa > .004 || tut?.n) adim();
      // slow drift; stops under the pointer so a node is easy to hit
      if (!AZ_HAREKET && !uzerinde && !tut) N.forEach(n => { n.x += Math.cos(t / 1300 + n.faz) * .13; n.y += Math.sin(t / 1500 + n.faz) * .13; });
      ciz(t);
    }
    raf = requestAnimationFrame(dongu);
  };
  const konum = e => { const r = cv.getBoundingClientRect(), sx = e.clientX - r.left, sy = e.clientY - r.top, k = taban * zoom; return { sx, sy, x: (sx - px) / k, y: (sy - py) / k }; };
  const rozetBul = p => rozetler.find(q => Math.abs(p.x - q.x) < q.en / 2 && Math.abs(p.y - q.y) < 16);
  const bul = p => { let en = null, ed = 1e9; N.filter(gorunur).forEach(n => { const d = Math.hypot(n.x - p.x, n.y - p.y); if (d < n.r + 6 && d < ed) { en = n; ed = d; } }); return en; };
  const yakinlas = (carpan, sx = W / 2, sy = H / 2) => {
    const z = Math.min(4, Math.max(.6, zoom * carpan)), o = z / zoom;
    px = sx - (sx - px) * o; py = sy - (sy - py) * o; zoom = z;
  };
  const odakla = n => { odak = n; };
  cv.addEventListener("pointermove", e => {
    const p = konum(e);
    if (tut) {
      if (!tut.oynadi && Math.hypot(p.sx - tut.sx, p.sy - tut.sy) < 5) return;
      tut.oynadi = true; ip.style.opacity = 0;
      if (tut.n) { tut.n.x = p.x; tut.n.y = p.y; alfa = Math.max(alfa, .25); }
      else { px = tut.px + p.sx - tut.sx; py = tut.py + p.sy - tut.sy; }
      return;
    }
    const q = rozetBul(p), n = uzerinde = q ? null : bul(p);
    cv.classList.toggle("isaret", !!(n || q));
    if (n) {
      const uye = [...kom.get(n)].filter(x => x.tur === "kume" && x !== n).map(x => esc(x.ad)).join(", ");
      ip.innerHTML = n.tur === "kume" ? `<b>${esc(n.uzun)}</b><br>${fmt.sayi(n.n)} üye. Ortak firmalarını görmek için basın.`
        : n.tur === "tema" ? `<b>${esc(n.ad)}</b><br>Ortak yetenek: ${uye}` : `<b>${esc(n.ad)}</b><br>${n.risk ? "İlanı çıkan firma" : "Köprü firma"}: ${uye}. Kartı açmak için basın.`;
      ip.style.left = Math.max(4, Math.min(W - 290, p.sx + 14)) + "px"; ip.style.top = Math.min(H - 80, p.sy + 14) + "px"; ip.style.opacity = 1;
    } else ip.style.opacity = 0;
  });
  cv.addEventListener("pointerleave", () => { if (!tut) uzerinde = null; ip.style.opacity = 0; });
  cv.addEventListener("pointerdown", e => {
    if (!e.isPrimary || e.button) return;
    const p = konum(e), q = rozetBul(p);
    tut = { n: q ? null : bul(p), q, sx: p.sx, sy: p.sy, px, py, oynadi: false };
    cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener("pointerup", e => {
    const s = tut; tut = null;
    if (e.pointerType !== "mouse") { uzerinde = null; ip.style.opacity = 0; }
    if (!s || s.oynadi) return;
    if (s.q) cift(s.q.b.id.slice(2));
    else if (!s.n) { odakla(null); sec(null); }
    else if (s.n.tur === "firma") firmaAc({ anahtar: s.n.anahtar });
    else if (s.n.tur === "tema") location.hash = "#firmalar?q=" + encodeURIComponent(s.n.ad.split(" ")[0]);
    else { odakla(s.n === odak ? null : s.n); sec(odak ? odak.id.slice(2) : null); }
  });
  cv.addEventListener("pointercancel", () => { tut = null; });
  cv.addEventListener("wheel", e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); const p = konum(e); yakinlas(Math.exp(-e.deltaY / 200), p.sx, p.sy); }, { passive: false });
  temaKutu.onchange = () => { temaGoster = temaKutu.checked; alfa = .6; };
  const ro = new ResizeObserver(boyut); ro.observe(kap);
  const mo = new MutationObserver(renkOku); mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-tema"] });
  boyut();
  raf = requestAnimationFrame(dongu);
  return {
    odakla: kod => odakla(kod ? M.get("k:" + kod) || null : null),
    zoom: yon => { if (yon) yakinlas(1.25 ** yon); else { zoom = 1; px = py = 0; alfa = .8; } },
    kapat: () => { cancelAnimationFrame(raf); ro.disconnect(); mo.disconnect(); },
  };
}

GORUNUM.ag = async (sec,p) => {
  const bas = `<div class="bas"><div><h1>Gizli küme ağı</h1><p>Kümeleri birbirine bağlayan firmalar ve ortak yetenekler. Bir kümeye basınca diğer kümelerle ortak firma sayıları görünür.</p></div></div>`;
  sec.innerHTML = bas + isk(5);
  const {dugumler,baglar} = await api("/api/panel/ag");
  const veri = new Map(dugumler.map(d=>[d.id,{...d,kod:d.id.slice(2),uyeler:new Map()}]));
  for (const {a,b,w} of baglar) veri.get(a).uyeler.set(b.slice(2),w);
  const tum = [...veri.values()];
  const ks = tum.filter(d=>d.tur==="kume").sort((a,b)=>b.n-a.n);
  if (!ks.length) {sec.innerHTML=bas+bosDurum("Küme kaydı yok.");return;}
  let merkez=ks.find(d=>d.kod===p.k)||ks[0], mod="ag", es=null, sayfa=0;
  const modlar = {ag:"Canlı ağ",firma:"Köprü firmalar",tema:"Yetenekler",risk:"Radar"};
  sec.innerHTML=bas+`<div class="ka-harita">
    <div class="ka-ust"><div class="ka-mod" role="group" aria-label="Ağ görünümü">
      ${Object.entries(modlar).map(([k,ad])=>`<button data-mod="${k}">${ad}</button>`).join("")}</div>
      <div class="ka-zoom"><button aria-label="Uzaklaştır" data-zoom="-1">−</button><button data-zoom="0" title="Yerleşimi sıfırla">Sığdır</button><button aria-label="Yakınlaştır" data-zoom="1">+</button></div></div>
    <div class="ka-canli"><div class="ag-kap"><div class="ag-ip"></div></div>
      <div class="ka-lejant"><span><i style="border-color:var(--murekkep);border-width:3px"></i>Küme</span><span><i></i>Köprü firma: birden çok kümeye üye</span>
        <span><i style="border-color:var(--kirmizi)"></i>İlanı çıkan firma</span><span><i style="border-color:var(--amber-c);border-radius:4px"></i>Ortak yetenek</span>
        <label class="anahtar"><input type="checkbox" checked> Yetenekler</label></div></div>
    <div class="ka-detay" hidden><button class="dug kucuk" data-geri>← Ağa dön</button>
      <b></b><input class="g" type="search" aria-label="Ağda ara"><div class="ka-say"><button data-yon="-1" aria-label="Önceki">‹</button><span></span><button data-yon="1" aria-label="Sonraki">›</button></div></div>
    <div class="ka-alan" role="group" aria-label="Etkileşimli küme ağı">
      <div class="ka-sahne"><svg aria-hidden="true"><defs>
        <marker id="ka-ok" markerUnits="userSpaceOnUse" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto-start-reverse"><path d="M1 1 11 6 1 11 4 6Z" fill="currentColor"/></marker>
      </defs><g></g></svg><div class="ka-noktalar"></div></div>
    </div>
    <div class="ka-alt"><span aria-live="polite"></span><a></a></div></div>`;
  const alan=$(".ka-alan",sec), sahne=$(".ka-sahne",sec), noktalar=$(".ka-noktalar",sec);
  const detay=$(".ka-detay",sec), ara=$("input",detay), alt=$(".ka-alt",sec);
  let canli=null, odakta=!!p.k;
  let noktalarVeri=[], hatlar=[], oran=1, zoom=1, x=0,y=0, dar=false, surukle=null;
  function tasi() {
    sahne.style.transform=`translate(${x}px,${y}px) scale(${oran*zoom})`;
  }
  function boyut() {
    dar=alan.clientWidth<750;
    const genislik=dar?592:1100, yukseklik=dar?878:706;
    oran=Math.min(alan.clientWidth/genislik,alan.clientHeight/yukseklik,1.35);
    zoom=1;x=y=0;tasi();
  }
  function yerlestir() {
    for (const n of noktalarVeri) {
      n.el.style.left=n.x+"px"; n.el.style.top=n.y+"px";
    }
    const m=noktalarVeri[0];
    for (const {n,hat} of hatlar) {
      const dx=n.x-m.x,dy=n.y-m.y,uz=Math.hypot(dx,dy)||1;
      const bas=m.r+8, son=uz-n.r-8;
      hat.setAttribute("d",son>bas ? `M${m.x+dx*bas/uz} ${m.y+dy*bas/uz} L${m.x+dx*son/uz} ${m.y+dy*son/uz}` : "");
    }
  }
  function ac(tur,hedef=null) {
    mod=tur;es=hedef;sayfa=0;ara.value="";
    ciz();
  }
  function ciz() {
    surukle=null;
    const harita=mod==="ag";
    $$("[data-mod]",sec).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.mod===mod)));
    $(".ka-canli",sec).hidden=!harita;
    alan.hidden=harita;
    if(harita) {
      detay.hidden=true;
      const kopru=[...tum].filter(d=>d.tur==="firma"&&d.n>1&&d.uyeler.has(merkez.kod)).length;
      $("span",alt).textContent=odakta ? `${merkez.uzun}: ${fmt.sayi(merkez.n)} üye, ${fmt.sayi(kopru)} köprü firma. Sayıya basınca ortak firmalar açılır, boş alana basınca seçim kalkar.` :
        "Sürükleyin, yakınlaştırın. Üstüne gelince yalnız o düğümün bağları kalır.";
      $("a",alt).hidden=!odakta;
      $("a",alt).href="#kumeler?k="+encodeURIComponent(merkez.kod);
      $("a",alt).textContent="Küme sayfası ↗";
      canli?.odakla(odakta?merkez.kod:null);
      return;
    }
    boyut();
    const k=merkez.kod, q=kucuk(ara.value.trim());
    const bagli=tum.filter(d=>d.uyeler.has(k));
    const liste=bagli.filter(d=>{
      if (es && !d.uyeler.has(es.kod)) return false;
      if (!(mod==="risk" ? d.risk : mod==="tema" ? d.tur==="tema" : d.tur==="firma" && d.n>1)) return false;
      return !q || kucuk([d.ad,...[...d.uyeler.keys()].map(kumeAd)].join(" ")).includes(q);
    }).sort((a,b)=>b.n-a.n||a.ad.localeCompare(b.ad,"tr"));
    const adet=Math.max(1,Math.ceil(liste.length/6));
    sayfa=Math.min(adet-1,Math.max(0,sayfa));
    const cevre=liste.slice(sayfa*6,sayfa*6+6);
    detay.hidden=false;
    $("b",detay).textContent=kumeAd(k)+(es?" ↔ "+kumeAd(es.kod):"")+" · "+liste.length+" sonuç";
    ara.placeholder=mod==="tema"?"Yetenek ara":"Firma veya küme ara";
    $(".ka-say",detay).hidden=adet===1;
    $(".ka-say span",detay).textContent=`${sayfa+1} / ${adet}`;
    $('[data-yon="-1"]',detay).disabled=!sayfa;
    $('[data-yon="1"]',detay).disabled=sayfa===adet-1;
    $("span",alt).textContent=mod==="risk" ? "İlanlarla ad eşleşmesi bulunan firmalar. Doğrulamak için firma kartını açın." :
      mod==="tema" ? "Yeteneklerdeki sayılar faaliyet kayıtlarını gösterir." : "Firma kartını açmak için adına dokunun.";
    $("a",alt).hidden=false;
    $("a",alt).href="#kumeler?k="+encodeURIComponent(k);
    $("a",alt).textContent=merkez.uzun+" ↗";
    const g=$("svg g",sahne);
    g.replaceChildren();noktalar.replaceChildren();
    noktalarVeri=[];hatlar=[];
    function ekle(d,i) {
      const ana=i<0, kume=d.tur==="kume", firma=d.tur==="firma";
      const aci=ana?0:i/cevre.length*2*Math.PI+(dar?Math.PI/6:0);
      const r=ana?102:96;
      const el=document.createElement("button");
      el.className="ka-dugum "+(ana?"ka-ana":firma?"ka-firma":"ka-tema");
      el.style.width=el.style.height=2*r+"px";
      const n={el,r,x:ana?0:Math.cos(aci)*(dar?218:440),y:ana?0:Math.sin(aci)*(dar?332:278)};
      if(dar && !ana) {
        n.x=Math.min(190,Math.max(-190,n.x));
        if(cevre.length<=2) {n.x=0;n.y=i===0?-300:300;}
      }
      noktalarVeri.push(n);
      if(kume) {
        el.innerHTML=`${kumeLogo(d.kod)}<b>${esc(kumeAd(d.kod))}</b><small>${fmt.sayi(d.n)} üye</small>`;
        el.setAttribute("aria-label",d.uzun+", "+d.n+" üye, "+"küme sayfasını aç");
        el.onclick=()=>{location.hash="#kumeler?k="+encodeURIComponent(k);};
      } else {
        el.innerHTML=`${firma?logoK(d):ik("ag")}<b>${esc(d.ad)}</b>
          <small>${esc([...d.uyeler.keys()].map(t=>KUME_KOD[t]||kumeAd(t)).join(" · "))}</small>
          ${d.risk?'<em>İlan eşleşmesi</em>':firma?"":`<em>${d.uyeler.get(k)} kayıt</em>`}`;
        el.onclick=()=>{
          if (firma) firmaAc({anahtar:d.anahtar});
          else location.hash="#firmalar?q="+encodeURIComponent(d.ad.split(" ")[0]);
        };
      }
      noktalar.append(el);
      if(ana) return;
      const hat=document.createElementNS("http://www.w3.org/2000/svg","path");
      hat.setAttribute("class","ka-hat");
      hat.style.strokeWidth="2";
      g.append(hat);
      hatlar.push({n,hat});
    }
    ekle(merkez,-1);cevre.forEach(ekle);
    if(!cevre.length) noktalar.insertAdjacentHTML("beforeend",'<div class="ka-bos">Eşleşen kayıt yok</div>');
    yerlestir();
  }
  $$("[data-mod]",sec).forEach(b=>b.onclick=()=>ac(b.dataset.mod));
  $("[data-geri]",sec).onclick=()=>ac("ag");
  $$("[data-yon]",sec).forEach(b=>b.onclick=()=>{sayfa+=Number(b.dataset.yon);boyut();ciz();});
  ara.oninput=()=>{sayfa=0;boyut();ciz();};
  $$("[data-zoom]",sec).forEach(b=>b.onclick=()=>{
    const yon=Number(b.dataset.zoom);
    if(mod==="ag"){canli.zoom(yon);return;}
    if(!yon){boyut();ciz();return;}
    const yeni=Math.min(3,Math.max(.6,zoom*1.25**yon));
    x*=yeni/zoom;y*=yeni/zoom;zoom=yeni;tasi();
  });
  let tikEngelle=false;
  alan.addEventListener("click",e=>{
    if(tikEngelle && e.detail){e.stopPropagation();e.preventDefault();}
    tikEngelle=false;
  },true);
  alan.onpointerdown=e=>{
    if(!e.isPrimary || e.button!==0) return;
    tikEngelle=false;
    const n=noktalarVeri.find(n=>n.el.contains(e.target));
    surukle={id:e.pointerId,n,x:n?n.x:x,y:n?n.y:y,sx:e.clientX,sy:e.clientY};
  };
  alan.ondragstart=e=>e.preventDefault();
  alan.onpointermove=e=>{
    const s=surukle;
    if(!s || s.id!==e.pointerId || !e.buttons) return;
    const dx=e.clientX-s.sx,dy=e.clientY-s.sy;
    if(!tikEngelle && Math.hypot(dx,dy)<5) return;
    if(!tikEngelle) {alan.setPointerCapture(e.pointerId);tikEngelle=true;}
    if(s.n) {
      s.n.x=s.x+dx/(oran*zoom);s.n.y=s.y+dy/(oran*zoom);
      yerlestir();
    } else {x=s.x+dx;y=s.y+dy;tasi();}
  };
  alan.onpointerup=alan.onpointercancel=alan.onlostpointercapture=()=>{surukle=null;};
  alan.onfocusin=e=>{
    if(!e.target.matches("button:focus-visible")) return;
    const a=alan.getBoundingClientRect(),b=e.target.getBoundingClientRect();
    if(b.left<a.left || b.right>a.right || b.top<a.top || b.bottom>a.bottom){
      x+=(a.left+a.right-b.left-b.right)/2;y+=(a.top+a.bottom-b.top-b.bottom)/2;tasi();
    }
  };
  canli=agKur($(".ag-kap",sec),{dugumler,baglar},$(".ka-lejant input",sec),kod=>{
    odakta=!!kod;
    if(kod) merkez=ks.find(d=>d.kod===kod);
    hashYaz("ag",kod?{k:kod}:{});ciz();
  },kod=>ac("firma",ks.find(d=>d.kod===kod)));
  ciz();
  const gozcu=new ResizeObserver(()=>{
    if(!alan.clientWidth) return;
    const eskiDar=dar;
    boyut();
    if(eskiDar!==dar) ciz();
  });
  gozcu.observe(alan);
  return ()=>{gozcu.disconnect();canli.kapat();};
};
// ---------------- kırılgan halkalar ----------------
GORUNUM.kirilgan = async sec => {
  const bas = `<div class="bas"><div><h1>Kırılgan halkalar</h1><p>Az sayıda firmaya bağlı faaliyetleri, ortak üyelikleri ve ilan eşleşmelerini inceleyin.</p></div></div>`;
  sec.innerHTML = bas + isk(6);
  const a = await api("/api/panel/kume-analiz");
  sec.innerHTML=bas+'<div class="aa aa-analiz"></div>';
  const uyelik = f=>`<div><small>Bulunduğu kümeler · ${f.kumeler.length}</small>
    <div class="aa-logolar">${f.kumeler.map(k=>agKume(k)).join("")}</div></div>`;
  agListe($(".aa",sec),[
    {ad:"Az firmalı faaliyetler",ikon:"uyari",veri:a.kirilgan,ara:"Faaliyet, firma veya küme ara",
      bilgi:"Küme rehberinde en fazla üç firmanın bildirdiği faaliyetler. En az firması olanlar önce gösterilir.",
      satir:x=>`<article class="aa-alan"><div><span class="aa-adet" data-n="${x.n}">${x.n===1?"Tek firma":x.n+" firma"}</span>
        <h3>${esc(x.alan)}</h3><a class="bagla" href="#kumeler?k=${encodeURIComponent(x.kume)}&amp;alan=${encodeURIComponent(x.alan)}">Faaliyeti aç ${ik("ok")}</a></div>
        <div><small>İlgili küme</small>${agKume(x.kume)}</div>
        <div><small>Faaliyeti bildiren firmalar</small>${x.firmalar.map(agFirma).join("")}</div></article>`},
    {ad:"Köprü firmalar",ikon:"kopru",veri:a.coklu,ara:"Firma veya küme ara",
      bilgi:"Birden fazla kümeye üye firmalar. Firma adına tıklayarak profilini açabilirsiniz.",
      satir:f=>`<article class="aa-ortak"><div>${agFirma(f)}</div>${uyelik(f)}</article>`},
    {ad:"Radar eşleşmeleri",ikon:"radar",veri:a.radar,ara:"Firma, ilan veya küme ara",
      bilgi:"Konkordato veya iflas ilanıyla ad benzerliği bulunan üyeler. Eşleşmeyi doğrulamak için ilanı inceleyin.",
      satir:r=>`<article class="aa-ortak"><div>${agFirma({...r,ad:r.kume_firma})}
        <small>${esc([fmt.gun(r.tarih), r.tur, r.il].filter(Boolean).join(" · "))}</small>
        <button class="bagla" data-ilan="${esc(r.url)}" data-baslik="${esc(r.baslik)}">İlanı incele ${ik("ok")}</button></div>${uyelik(r)}</article>`}
  ],Object.keys(a.kume_ad).sort((a,b)=>kumeAd(a).localeCompare(kumeAd(b),"tr")));
};

// ---------------- haberler ----------------
GORUNUM.isilan = async (sec, p) => {
  const st = { durum: p.durum ?? "acik", etiket: p.etiket || "", kaynak: p.kaynak || "", q: p.q || "" };
  sec.innerHTML = `<div class="bas"><div><h1>İş ilanları</h1><p>OSTİM İstihdam'daki bütün ilanlar (OSTİM dışından firmalar dahil) ve firma pencerelerinde bulunan LinkedIn ilanları. Her ilanda CV kontrolü yapılabilir; CV kaydedilmez.</p></div>
      <div class="bas-dug">${BEN.admin ? `<button class="dug" data-is="istihdam">${ik("yenile")} Şimdi güncelle</button>` : ""}</div></div>
    <div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="il-q" type="search" placeholder="Pozisyon, firma ya da ilçe ara" value="${esc(st.q)}"></div>
      <div class="cipler" id="il-f"></div></div>
    <div class="kart"><p class="kucuk" id="il-alt" style="margin:0 0 8px"></p><ul class="liste" id="il-liste">${isk(5)}</ul><div id="il-sayfa"></div></div>`;
  const d = await api("/api/panel/is-ilanlari");
  if (!$("#il-liste", sec)) return;
  const ETK = { ostim: ["koyu", "OSTİM firması"], disari: ["amber", "Dışarıdan"], bilinmiyor: ["", "Adresi bilinmiyor"] };
  const katla = s => String(s || "").toLocaleLowerCase("tr");
  const ciz = () => {
    hashYaz("isilan", st);
    const say = (alan, deger) => d.ilanlar.filter(x => (alan === "durum" ? (deger === "acik" ? x.aktif : true) : x[alan] === deger)).length;
    const cip = (alan, deger, ad) => `<button class="cip ${st[alan] === deger ? "koyu" : ""}" data-f="${alan}" data-d="${deger}">${ad}</button>`;
    $("#il-f", sec).innerHTML = cip("durum", "acik", `Açık ${say("durum", "acik")}`) + cip("durum", "", `Hepsi ${d.ilanlar.length}`) + `<span style="width:10px"></span>` +
      cip("etiket", "", "Her firma") + cip("etiket", "ostim", `OSTİM ${say("etiket", "ostim")}`) + cip("etiket", "disari", `Dışarıdan ${say("etiket", "disari")}`) + cip("etiket", "bilinmiyor", `Bilinmiyor ${say("etiket", "bilinmiyor")}`) +
      `<span style="width:10px"></span>` + cip("kaynak", "", "Her kaynak") + cip("kaynak", "istihdam", `OSTİM İstihdam ${say("kaynak", "istihdam")}`) + cip("kaynak", "linkedin", `LinkedIn ${say("kaynak", "linkedin")}`);
    const q = katla(st.q);
    const l = d.ilanlar.filter(x => (!st.durum || x.aktif) && (!st.etiket || x.etiket === st.etiket) && (!st.kaynak || x.kaynak === st.kaynak)
      && (!q || katla([x.baslik, x.firma, x.meslek, x.yer].join(" ")).includes(q)));
    $("#il-alt", sec).textContent = `${l.length} ilan. OSTİM İstihdam ilanları günde bir yenilenir, son çekim ${fmt.once(d.alindi)}. LinkedIn ilanları firma penceresi açıldıkça eklenir.`;
    if (!l.length) { $("#il-liste", sec).innerHTML = `<li>${bosDurum("Bu seçimde ilan yok.")}</li>`; $("#il-sayfa", sec).innerHTML = ""; return; }
    yerelSayfa($("#il-sayfa", sec), l, 15, sayfa => {
      $("#il-liste", sec).innerHTML = sayfa.map(x => {
        const e = ETK[x.etiket] || ETK.bilinmiyor;
        const firma = x.anahtar ? `<button class="cip mavi" data-firma="${esc(x.anahtar)}">${esc(x.firma)}</button>` : `<span class="kucuk"><b>${esc(x.firma || (x.firma_gizli ? "Firma adını gizlemiş" : "Firma adı verilmemiş"))}</b></span>`;
        const ust = `<div class="cipler" style="margin-bottom:4px">${firma}<span class="cip ${e[0]}">${e[1]}</span>${x.kaynak === "linkedin" ? '<span class="cip mavi">LinkedIn</span>' : ""}</div>`;
        if (x.kaynak === "istihdam") return istSatir(x, ust);
        return `<li class="tik" style="align-items:flex-start"><span class="cip yesil">açık</span><div class="govde">${ust}<a class="ad" style="white-space:normal" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.baslik)}</a>${x.ozet ? `<div class="kucuk">${esc(x.ozet.slice(0, 160))}</div>` : ""}
          <div class="c-eylem" style="margin-top:6px"><button class="dug kucuk" data-li-detay="${esc(x.url)}">${ik("belge")} Detay</button><button class="dug kucuk" data-cv="linkedin" data-url="${esc(x.url)}">${ik("belge")} CV kontrol et</button>${BEN.admin ? `<button class="dug kucuk" data-cv-oner="${esc(x.url)}" data-ad="${esc(x.baslik)}">${ik("arti")} Havuzdan CV öner</button>` : ""}</div>
          <div class="li-detay" hidden></div><div class="cv-kutu" hidden></div></div></li>`;
      }).join("");
    });
  };
  $("#il-f", sec).onclick = e => { const b = e.target.closest("[data-f]"); if (b) { st[b.dataset.f] = b.dataset.d; ciz(); } };
  let zam; $("#il-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(ciz, 200); };
  ilanEylemBagla($("#il-liste", sec));
  ciz();
};
GORUNUM.haberler = async (sec, p) => {
  const st = { kaynak: p.kaynak || "", q: p.q || "" };
  sec.innerHTML = `<div class="bas"><div><h1>Haberler</h1><p>OSTİM ve küme sitelerinin haberleri. Başlıkta adı geçen firmalar kartına bağlanır.</p></div><div class="bas-dug">${BEN.admin ? `<button class="dug" data-is="haberler">${ik("yenile")} Şimdi güncelle</button>` : ""}</div></div>
    <div class="filtre"><div class="ara-kutu">${ik("ara")}<input class="g" id="h-q" type="search" placeholder="Haberlerde ara" value="${esc(st.q)}"></div><div class="cipler" id="h-kay"></div></div><div class="firma-izgara" id="h-liste">${'<div class="kart">' + isk(3) + "</div>"}</div><div id="h-sayfa"></div>`;
  const yukle = async () => {
    hashYaz("haberler", st);
    const d = await api("/api/panel/haberler?" + qs(st));
    if (!$("#h-liste", sec)) return;
    const kay = Object.entries(d.kaynaklar);
    $("#h-kay", sec).innerHTML = `<button class="cip ${!st.kaynak ? "koyu" : ""}" data-k="">Hepsi</button>` + kay.map(([k, n]) => `<button class="cip ${st.kaynak === k ? "koyu" : ""}" data-k="${esc(k)}">${esc(k === "ostim" ? "OSTİM" : kumeAd(k))} ${n}</button>`).join("");
    const kart = (h, i) => `<article class="fk egik gir" style="--i:${i}" data-haber="${esc(h.url)}" role="button" tabindex="0">
      ${guvenliUrl(h.gorsel) ? `<img src="${esc(h.gorsel)}" alt="" loading="lazy" referrerpolicy="no-referrer" style="width:calc(100% + 32px);margin:-14px -16px 0;aspect-ratio:16/8;object-fit:cover;background:var(--plaka-2)" onerror="this.remove()">` : ""}
      <div class="kucuk">${esc(fmt.gun(h.tarih))}, ${esc(h.kaynak === "ostim" ? "OSTİM" : kumeAd(h.kaynak))}</div>
      <div class="ad">${esc(h.baslik)}</div>
      ${h.firmalar.length ? `<div class="cipler">${h.firmalar.map(f => `<button class="cip mavi" data-firma="${esc(f.anahtar)}">${esc(f.ad)}</button>`).join("")}</div>` : ""}</article>`;
    if (!d.haberler.length) { $("#h-liste", sec).innerHTML = `<div class="kart" style="grid-column:1/-1">${bosDurum("Henüz haber yok.", "Haberler işi 12 saatte bir çalışıyor.")}</div>`; $("#h-sayfa", sec).innerHTML = ""; return; }
    yerelSayfa($("#h-sayfa", sec), d.haberler, 12, l => { $("#h-liste", sec).innerHTML = l.map(kart).join(""); });
  };
  $("#h-kay", sec).onclick = e => { const b = e.target.closest("[data-k]"); if (b) { st.kaynak = b.dataset.k; yukle(); } };
  let zam; $("#h-q", sec).oninput = e => { st.q = e.target.value.trim(); clearTimeout(zam); zam = setTimeout(yukle, 260); };
  await yukle();
};

// ---------------- işler ----------------
const ARALIKLAR = [30, 60, 120, 180, 360, 720, 1440, 4320, 10080];
GORUNUM.isler = async sec => {
  sec.innerHTML = `<div class="bas"><div><h1>İşler</h1><p id="is-alt">Veri çekme işleri sunucunun içinde sırayla çalışır. Aynı anda tek iş çalışır; böylece kaynak sitelere yük binmez.</p></div></div><div class="izgara" id="is-liste">${'<div class="kart">' + isk(3) + "</div>"}</div>`;
  let zam = null, ilk = true;
  const ciz = async () => {
    const d = await api("/api/panel/isler");
    const kap = $("#is-liste", sec); if (!kap) return;
    $("#is-alt", sec).textContent = d.zamanlayici ? "Veri çekme işleri sunucuda arka planda çalışır; aynı anda tek iş çalışır. Web sitesi işi kendi içinde siteleri paralel okur." : "Zamanlayıcı bu sunucu sürecinde kapalı. İşler elle de çalıştırılamaz.";
    nabizGuncelle(d.isler);
    kap.innerHTML = d.isler.map((j, i) => {
      const [renk, ad] = j.calisiyor ? ["amber canli", "Çalışıyor"] : j.son ? IS_DURUM[j.son.durum] || ["", j.son.durum] : ["", "Henüz çalışmadı"];
      return `<div class="kart is-kart ${ilk ? "gir" : ""}" style="--i:${i}">
        <div><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3>${esc(j.ad)}</h3><span class="durum ${renk}">${esc(ad)}</span>${!j.aktif ? '<span class="cip">kapalı</span>' : ""}</div>
          <p class="kucuk" style="margin:4px 0 0">${esc(j.aciklama)}${j.kaynak ? ` Kaynak: ${esc(j.kaynak)}.` : ""}</p>
          <div class="is-meta"><span>Son: <b>${j.son ? esc(fmt.once(j.son.bitis)) : "–"}</b>${j.son ? ` (${esc(fmt.sure(j.son.bitis - j.son.basla))})` : ""}</span><span>Sonraki: <b>${j.aktif ? (j.calisiyor ? "çalışıyor" : esc(fmt.sonra(j.sonraki))) : "kapalı"}</b></span><span>Aralık: <b>${esc(fmt.aralik(j.aralik_dk))}</b></span></div>
          ${j.son?.ozet ? `<p class="kucuk" style="margin:8px 0 0">${esc(j.son.ozet)}</p>` : ""}
          ${j.calisiyor ? `<div class="serit"><i></i></div><pre class="canli-log">${logHtml(j.canli.length ? j.canli : ["Başladı…"])}</pre>` : ""}
          ${j.gecmis.length ? `<div class="gecmis" title="Son çalışmalar (yeniden eskiye)">${j.gecmis.map(g => `<i class="${esc(g.durum)}" title="${esc(fmt.once(g.basla))}: ${esc((IS_DURUM[g.durum] || ["", g.durum])[1])}"></i>`).join("")}</div>` : ""}
        </div>
        <div class="is-dug">${BEN.admin ? `${j.calisiyor ? `<button class="dug kucuk" data-dur="${esc(j.kod)}">${ik("dur")} Durdur</button>` : `<button class="dug kucuk ana" data-is="${esc(j.kod)}">${ik("oynat")} Şimdi çalıştır</button>`}
          <select class="g" style="width:auto;padding:6px 8px;font-size:13px" data-aralik="${esc(j.kod)}" aria-label="Aralık">${ARALIKLAR.concat(ARALIKLAR.includes(j.aralik_dk) ? [] : [j.aralik_dk]).map(a => `<option value="${a}"${a === j.aralik_dk ? " selected" : ""}>Her ${esc(fmt.aralik(a))}</option>`).join("")}</select>
          <label class="anahtar" title="Açık/kapalı"><input type="checkbox" data-aktif="${esc(j.kod)}"${j.aktif ? " checked" : ""}></label>` : ""}
          <button class="dug kucuk hayalet" data-kayit="${esc(j.kod)}" data-ad="${esc(j.ad)}">${ik("belge")} Kayıtlar</button></div></div>`;
    }).join("");
    ilk = false;
    const log = $(".canli-log", kap); if (log) log.scrollTop = log.scrollHeight;
    clearTimeout(zam);
    zam = setTimeout(ciz, d.isler.some(j => j.calisiyor) ? 2500 : 12000);
  };
  sec.onclick = async e => {
    const t = e.target.closest("[data-dur],[data-kayit]"); if (!t) return;
    if (t.dataset.dur) { await post(`/api/panel/is/${t.dataset.dur}/durdur`); tost("Durdurma isteği gönderildi. İş güvenli bir noktada duracak."); ciz(); }
    else isKayitlari(t.dataset.kayit, t.dataset.ad);
  };
  sec.onchange = async e => {
    const t = e.target;
    try {
      if (t.dataset.aralik) { await post(`/api/panel/is/${t.dataset.aralik}/ayar`, { aralik_dk: t.value }); tost("Aralık kaydedildi."); }
      else if (t.dataset.aktif) { await post(`/api/panel/is/${t.dataset.aktif}/ayar`, { aktif: t.checked ? 1 : 0 }); tost(t.checked ? "İş açıldı." : "İş kapatıldı."); }
      else return;
      ciz();
    } catch (err) { tost(err.message, true); }
  };
  await ciz();
  return () => clearTimeout(zam);
};
async function isKayitlari(kod, ad) {
  modalAc(ad + ": son çalışmalar", "", `<p class="kucuk">Yükleniyor…</p>`);
  const ls = await api(`/api/panel/is/${encodeURIComponent(kod)}/kayitlar`);
  $("#m-govde").innerHTML = ls.length ? ls.map((r, i) => { const st = (r.log || "").split("\n").filter(Boolean), ok = st.filter(x => x.includes("✓")).length, ht = st.filter(x => x.includes("✗")).length;
    return `<div class="kayit-blok"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span class="durum ${(IS_DURUM[r.durum] || [""])[0]}">${esc((IS_DURUM[r.durum] || ["", r.durum])[1])}</span><span class="kucuk">${esc(new Date(r.basla * 1000).toLocaleString("tr-TR"))}, ${esc(fmt.sure(r.bitis - r.basla))}</span>${ok ? `<span class="cip yesil">✓ ${ok} başarılı</span>` : ""}${ht ? `<span class="cip kirmizi">✗ ${ht} hatalı</span>` : ""}</div><p style="margin:6px 0">${esc(r.ozet || "")}</p>${st.length ? `<details${i === 0 ? " open" : ""}><summary class="kucuk" style="cursor:pointer">Kayıt satırları (${st.length})</summary>${ht ? `<label class="onay" style="margin:8px 0"><input type="checkbox" onchange="this.closest('details').querySelector('pre').classList.toggle('sadece-hata',this.checked)"> Sadece hatalar</label>` : ""}<pre class="canli-log uzun">${logHtml(st)}</pre></details>` : ""}</div>`; }).join("") : bosDurum("Bu iş henüz çalışmadı.");
}
async function isCalistir(kod) {
  try { await post(`/api/panel/is/${encodeURIComponent(kod)}/calistir`); tost("İş sıraya alındı. İşler ekranından izleyebilirsin."); nabizYokla(); }
  catch (e) { tost(e.message, true); }
}
function nabizGuncelle(isler) {
  const n = $("#nabiz-is"); if (!n) return;
  const cal = isler.some(j => j.calisiyor), hata = isler.some(j => j.son && j.son.durum === "hata");
  n.className = "nabiz" + (cal ? " calisiyor" : hata ? " hata" : "");
  n.title = cal ? "Bir iş çalışıyor" : hata ? "Son çalışmalardan biri hatalı" : "";
}
async function nabizYokla() { try { nabizGuncelle((await api("/api/panel/isler")).isler); } catch {} }

// ---------------- okuyan ses ----------------
let sesCalan = null;
async function sesKart(sec) {
  const kart = document.createElement("div"); kart.className = "kart bosluk"; sec.append(kart);
  let d = await api("/api/panel/ses");
  const secenek = (ad, v, b, alt, sec) => `<label><input type="radio" name="${ad}" value="${esc(v)}"${sec ? " checked" : ""}><div><b>${esc(b)}</b>${alt ? `<span>${esc(alt)}</span>` : ""}</div></label>`;
  const bul = k => d.sesler.find(s => s.kod === k);
  kart.innerHTML = `<h2>Okuyan ses</h2><p class="kart-alt">Asistan cevapları bu sesle okur. Dinle düğmesi yalnız örnek çalar; Kaydet'e basınca herkeste değişir.</p>
    <form class="form-iz" novalidate>
      <fieldset class="kutu-f"><legend>Cinsiyet</legend><div class="secim">${secenek("cinsiyet", "kadin", "Kadın", "", bul(d.ses).cinsiyet === "kadin")}${secenek("cinsiyet", "erkek", "Erkek", "", bul(d.ses).cinsiyet === "erkek")}</div></fieldset>
      <fieldset class="kutu-f"><legend>Karakter</legend><div class="secim ses-kr"></div></fieldset>
      <label class="alan-g">Okuma hızı<select class="g" name="hiz"><option value="yavas">Yavaş</option><option value="normal">Normal</option><option value="hizli">Hızlı</option></select></label>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="submit" class="dug ana">Kaydet</button><button type="button" class="dug" data-dinle>${ik("oynat")} Dinle</button></div>
      <p class="mesaj" role="status"></p></form>`;
  const f = $("form", kart), m = $(".mesaj", kart), dug = $("[data-dinle]", kart);
  const mesaj = (t, ok) => { m.textContent = t; m.className = "mesaj " + (ok ? "tamam" : "hata"); };
  const karakter = secili => { const ls = d.sesler.filter(s => s.cinsiyet === f.cinsiyet.value), k = ls.some(s => s.kod === secili) ? secili : ls[0].kod; $(".ses-kr", kart).innerHTML = ls.map(s => secenek("ses", s.kod, s.karakter, s.anlatim, s.kod === k)).join(""); };
  f.hiz.value = d.hiz; karakter(d.ses);
  f.onchange = e => { if (e.target.name === "cinsiyet") karakter(d.ses); mesaj(f.ses.value === d.ses && f.hiz.value === d.hiz ? "" : "Henüz kaydedilmedi.", true); };
  dug.onclick = async () => {
    sesCalan?.pause(); dug.disabled = true;
    const a = sesCalan = new Audio(); let url = "";
    try {
      const r = await fetch("/api/panel/ses", { method: "POST", body: new URLSearchParams({ ses: f.ses.value, hiz: f.hiz.value, dinle: 1 }) });
      if (!r.ok) throw new Error("Ses şu an üretilemiyor. Biraz sonra yeniden dene.");
      url = URL.createObjectURL(await r.blob()); a.src = url; a.onended = () => URL.revokeObjectURL(url);
      await a.play();
    } catch (er) { if (er.name !== "AbortError") mesaj(er.name === "NotAllowedError" ? "Tarayıcı sesi engelledi. Dinle'ye bir kez daha bas." : er.message); }
    dug.disabled = false;
  };
  f.onsubmit = async e => {
    e.preventDefault();
    try { d = await post("/api/panel/ses", { ses: f.ses.value, hiz: f.hiz.value }); const s = bul(d.ses); mesaj(`Kaydedildi. Asistan artık ${s.cinsiyet === "kadin" ? "kadın" : "erkek"}, ${s.karakter.toLocaleLowerCase("tr")} sesle okuyor.`, true); }
    catch (er) { mesaj(er.message); }
  };
}

// ---------------- yapay zekâ ----------------
GORUNUM.ai = async sec => {
  sec.innerHTML = `<div class="bas"><div><h1>Yapay zekâ</h1><p>Sohbete ve firma özetlerine hangi yapay zekânın cevap vereceğini seç. Seçilen kapalıysa diğeri yedek olarak cevap verir.</p></div></div>
  <div class="izgara i-21"><div class="kart"><form id="ai-form" class="form-iz" novalidate>
    <div class="secim"><label><input type="radio" name="birincil" value="bahadirai"><div><b>BahadırAI</b><span>Bizim model (Kaggle)</span></div></label><label><input type="radio" name="birincil" value="bulucu"><div><b>BahadırLLM Finder</b><span>Ücretsiz modeller arasından çalışanı bulur</span></div></label></div>
    <fieldset class="kutu-f"><legend>BahadırAI</legend><div id="ai-durum" class="isik"><i></i><span>Test ediliyor…</span></div>
      <label class="alan-g">Servis adresi<input class="g" name="url" type="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://ornek-adres.trycloudflare.com"></label>
      <label class="alan-g">Model<input class="g" name="model" autocomplete="off" spellcheck="false" placeholder="gemma3:27b"></label></fieldset>
    <fieldset class="kutu-f"><legend>BahadırLLM Finder</legend><div id="bl-durum" class="isik"><i></i><span>Bakılıyor…</span></div>
      <div id="bl-cevap" role="status"></div><div><button type="button" class="dug kucuk" id="bl-dene">${ik("oynat")} Bir soru sor ve dene</button></div></fieldset>
    <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="submit" class="dug ana">Kaydet ve test et</button><button type="button" class="dug" id="ai-test">${ik("yenile")} Tekrar test et</button></div>
    <p class="mesaj" id="ai-mesaj" role="status"></p></form></div>
    <div class="kart"><h2>Nasıl çalışır?</h2><p class="kart-alt">Kaggle oturumu açılınca tünel adresi değişir.</p>
      <ul class="liste"><li><span class="cip koyu">1</span><div class="govde">Kaggle'da önce Ollama kurulum hücresini, sonra tünel hücresini çalıştır.</div></li>
      <li><span class="cip koyu">2</span><div class="govde">Çıkan https adresini Servis adresi kutusuna yapıştır.</div></li>
      <li><span class="cip koyu">3</span><div class="govde">Kaydet ve test et. Işık yeşilse sohbet ve firma özetleri BahadırAI'dan gelir.</div></li></ul>
      <h2 style="margin-top:22px">Finder sağlayıcıları</h2><p class="kart-alt">Biri cevap vermezse sıradakine geçer. Ücretsiz anahtar ekledikçe model sayısı artar.</p>
      <ul class="blf-sag" id="bl-liste"></ul>
      <form id="bl-form" class="blf-ekle" style="margin-top:12px" novalidate><label class="alan-g">Sağlayıcı<select class="g" name="kod"></select></label>
        <label class="alan-g">API anahtarı<input class="g" name="anahtar" type="password" autocomplete="new-password" data-1p-ignore data-lpignore="true" spellcheck="false"></label><button type="submit" class="dug">${ik("arti")} Ekle</button></form>
      <p class="kucuk" style="margin-top:10px">Anahtar sunucuda şifreli saklanır, panel onu bir daha göstermez. Sorular açık olan sağlayıcılara gider; istemediğini kapat.</p></div></div>`;
  const f = $("#ai-form", sec);
  const isik = (id, r, m) => { const el = $(id, sec); el.className = "isik " + r; el.innerHTML = `<i></i><span>${m}</span>`; };
  const mesaj = (t, ok) => { const m = $("#ai-mesaj", sec); m.textContent = t; m.className = "mesaj " + (ok ? "tamam" : "hata"); };
  const bulucuCiz = u => {
    isik("#bl-durum", u.acik ? "acik" : "kapali", u.acik ? `Hazır. ${fmt.sayi(u.saglayicilar.filter(x => x.acik).length)} sağlayıcı, ${fmt.sayi(u.model_sayi)} model açık.` : esc(u.hata || "Kapalı."));
    const l = u.saglayicilar || [], gorunen = l.filter(x => x.anahtarlar.length || x.anahtarsiz);
    $("#bl-liste", sec).innerHTML = gorunen.map(x => `<li><div class="govde"><b>${esc(x.ad)}</b><small>${fmt.sayi(x.model)} model${x.anahtarsiz ? ", anahtar istemez" : x.anahtarlar.map(a => ", " + esc(a.maske)).join("")}</small></div><label class="anahtar"><input type="checkbox" role="switch" data-bl="${esc(x.kod)}"${x.acik ? " checked" : ""}><span class="sr">${esc(x.ad)} açık</span></label>${x.anahtarsiz ? "" : x.anahtarlar.map(a => `<button type="button" class="dug kucuk hayalet" data-bl-sil="${a.id}">Sil</button>`).join("")}</li>`).join("") || '<li class="kucuk">Sağlayıcı yok.</li>';
    const ks = $("#bl-form select", sec), eski = ks.value; ks.innerHTML = l.filter(x => !x.anahtarsiz).sort((a, b) => a.ad.localeCompare(b.ad, "tr")).map(x => `<option value="${esc(x.kod)}">${esc(x.ad)} (${x.model} model)</option>`).join(""); if (eski) ks.value = eski;
  };
  const ciz = d => {
    f.birincil.value = d.birincil;
    const b = d.bahadirai;
    if (!b.url) isik("#ai-durum", "", "Adres girilmemiş.");
    else if (b.durum?.acik) isik("#ai-durum", "acik", "Açık. Yüklü model: " + esc((b.durum.modeller || []).join(", ") || "yok"));
    else isik("#ai-durum", "kapali", `Ulaşılamıyor (${esc(b.durum?.hata || "?")}). Kaggle kapanmış olabilir.`);
    bulucuCiz(d.bulucu);
  };
  const yukle = async () => { const d = await api("/api/panel/ai"); f.url.value = d.bahadirai.url || ""; f.model.value = d.bahadirai.model || "gemma3:27b"; ciz(d); };
  f.onsubmit = async e => {
    e.preventDefault();
    if (f.url.value.trim() && !/^https?:\/\//.test(f.url.value.trim())) return mesaj("Adres https:// ile başlamalı.");
    mesaj("Kaydediliyor ve test ediliyor…", true);
    const fd = new FormData(f);
    try {
      const j = await post("/api/panel/ai", fd);
      ciz(j);
      const secili = j.birincil === "bulucu" ? j.bulucu.acik : j.bahadirai.durum?.acik, ad = j.birincil === "bulucu" ? "BahadırLLM Finder" : "BahadırAI";
      mesaj(j.uyari || (secili ? `Kaydedildi. ${ad} cevap veriyor.` : `Kaydedildi ama ${ad} şu an çalışmıyor; diğeri yedek olarak cevap verecek.`), secili && !j.uyari);
    } catch (err) { mesaj(err.message); }
  };
  const bulucu = async v => { try { bulucuCiz(await post("/api/panel/bulucu", v)); return true; } catch (er) { tost(er.message, true); yukle().catch(() => {}); return false; } };
  $("#bl-liste", sec).onchange = e => { const k = e.target.dataset.bl; if (k) { e.target.disabled = true; bulucu({ islem: e.target.checked ? "ac" : "kapat", kod: k }); } };
  $("#bl-liste", sec).onclick = e => { const b = e.target.closest("[data-bl-sil]"); if (b && confirm("Bu anahtar silinsin mi?")) bulucu({ islem: "sil", no: b.dataset.blSil }); };
  $("#bl-form", sec).onsubmit = async e => { e.preventDefault(); const q = e.target, v = q.anahtar.value.trim(); if (!v) return q.anahtar.focus(); if (await bulucu({ islem: "ekle", kod: q.kod.value, anahtar: v })) { q.anahtar.value = ""; tost("Anahtar eklendi."); } };
  $("#bl-dene", sec).onclick = async e => {
    const b = e.currentTarget, k = $("#bl-cevap", sec); b.disabled = true; k.innerHTML = '<p class="kucuk"><span class="donen"></span> Çalışan model aranıyor</p>';
    try { const r = await post("/api/panel/bulucu", { islem: "dene" }); k.innerHTML = r.acik ? `<p class="blf-cevap">${esc(r.cevap)}<br><small class="kucuk">${esc(r.yol)}, ${String(r.sure).replace(".", ",")} sn</small></p>` : '<p class="mesaj hata">Şu an cevap veren model bulunamadı.</p>'; }
    catch (er) { k.innerHTML = `<p class="mesaj hata">${esc(er.message)}</p>`; }
    b.disabled = false;
  };
  $("#ai-test", sec).onclick = async () => { mesaj("Test ediliyor…", true); await yukle(); mesaj("", true); };
  sesKart(sec).catch(e => tost(e.message, true));
  await yukle();
  sec.insertAdjacentHTML("beforeend", `<div class="izgara i2 bosluk"><div class="kart"><h2>İnternet araması</h2><p class="kart-alt">Firma sitesi yoksa ya da kapalıysa firma adıyla aranır, LinkedIn şirket sayfası bulunur. Kendi SearXNG sunucumuz birçok arama motoruna birden sorar; anahtar gerekmez.</p><div id="ar-d"></div></div>
    <div class="kart"><h2>Okuma araçları</h2><p class="kart-alt">Firma sitelerini okuyan araçların sunucudaki durumu.</p><ul class="liste" id="ar-a">${isk(4)}</ul></div></div>`);
  const arCiz = a => {
    const d = a.arama || a;
    $("#ar-d", sec).innerHTML = ["searxng", "ddgs", "brave", "serper"].filter(m => m === "searxng" || m === "ddgs" || (d[m] || {}).anahtar_var).map(m => { const x = d[m] || {}; return `<div class="isik ${x.anahtar_var ? (x.hata && !x.son_ok ? "kapali" : "acik") : ""}"><i></i><span style="flex:1"><b>${esc(x.ad || m)}</b>: ${x.anahtar_var ? `${m === "ddgs" ? "yedek, hazır" : m === "searxng" ? "hazır" : "kayıtlı"}. Bugün ${fmt.sayi(x.bugun)} istek${x.hata ? `. Son hata: ${esc(x.hata)}` : ""}${x.bekliyor ? ". Kota bekleniyor" : ""}` : "anahtar yok"}</span>${x.anahtar_var && !["ddgs", "searxng"].includes(m) ? `<button type="button" class="dug kucuk hayalet" data-arsil="${m}">Sil</button>` : ""}</div>`; }).join("") + `<p class="kucuk">${fmt.sayi(d.firma_sayi || 0)} firma internette arandı.</p>`;
  };
  const araclar = async () => { const a = await api("/api/panel/araclar"); arCiz(a); const o = a.okuma || {};
    $("#ar-a", sec).innerHTML = [["REA (tarayıcıyla okuma)", o.rea], ["Chromium", o.chromium], ["Node.js", o.node], ["Tesseract OCR" + (o.diller?.length ? ` (${o.diller.join(", ")})` : ""), o.tesseract], ["PDF sayfa çevirici (pdftoppm)", o.pdftoppm], ["PDF rapor", a.pdf], ["WhatsApp bileşeni", a.whatsapp]]
      .map(([ad, ok]) => `<li><span class="durum ${ok ? "yesil" : "kirmizi"}">${ok ? "hazır" : "yok"}</span><div class="govde">${esc(ad)}</div></li>`).join(""); };
  araclar().catch(() => {});
  sec.addEventListener("click", async e => { const b = e.target.closest("[data-arsil]"); if (!b) return; if (!confirm("Bu arama anahtarı silinsin mi?")) return; try { arCiz(await post("/api/panel/arama-ayar", { sil: b.dataset.arsil })); } catch (er) { tost(er.message, true); } });
};

// ---------------- kullanıcılar ----------------
GORUNUM.kullanicilar = async (sec, p) => {
  sec.innerHTML = `<div class="bas"><div><h1>Kullanıcılar</h1><p>Panele girebilecek kişiler. Yönetici kullanıcı ekleyip silebilir, işleri ve yapay zekâ ayarını yönetebilir.</p></div><div class="bas-dug"><button class="dug ana" id="u-yeni">${ik("arti")} Kullanıcı ekle</button></div></div>
  <div class="izgara i-21"><div class="kart"><div class="tablo-kap"><table class="tablo"><thead><tr><th>Kullanıcı</th><th>Yetki</th><th>Eklendi</th><th></th></tr></thead><tbody id="u-liste"></tbody></table></div></div>
  <div class="kart"><h2 id="u-baslik">Kullanıcı ekle</h2><p class="kart-alt" id="u-acik">Kullanıcı adı küçük harf; şifre en az 8 karakter.</p>
    <form id="u-form" class="form-iz" novalidate><label class="alan-g">Kullanıcı adı<input class="g" name="ad" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="ornek.kisi"></label>
    <label class="alan-g">Şifre<input class="g" name="sifre" type="password" autocomplete="new-password" placeholder="En az 8 karakter"></label>
    <label class="onay"><input name="admin" type="checkbox" value="1"> Yönetici</label>
    <div style="display:flex;gap:8px"><button type="submit" class="dug ana">Kaydet</button><button type="button" class="dug" id="u-iptal" hidden>Vazgeç</button></div>
    <p class="mesaj" id="u-mesaj" role="status"></p></form></div></div>`;
  const f = $("#u-form", sec);
  const mesaj = (t, ok) => { const m = $("#u-mesaj", sec); m.textContent = t; m.className = "mesaj " + (ok ? "tamam" : "hata"); };
  const sifirla = () => { f.reset(); f.ad.readOnly = false; $("#u-baslik", sec).textContent = "Kullanıcı ekle"; $("#u-iptal", sec).hidden = true; f.sifre.placeholder = "En az 8 karakter"; };
  const liste = async () => {
    const ls = await api("/api/panel/kullanicilar");
    $("#u-liste", sec).innerHTML = ls.map((k, i) => `<tr class="gir" style="--i:${i};cursor:default"><td><div style="display:flex;align-items:center;gap:10px"><span class="avatar" style="width:30px;height:30px;font-size:12px;background:${k.admin ? "var(--kirmizi)" : "var(--sis-2)"}">${esc(bastaHarf(k.ad))}</span><b>${esc(k.ad)}</b>${k.ad === BEN.ad ? '<span class="cip">sen</span>' : ""}</div></td>
      <td>${k.admin ? '<span class="cip kirmizi">Yönetici</span>' : '<span class="cip">Kullanıcı</span>'}</td><td class="kucuk">${esc(new Date(k.olusturma * 1000).toLocaleDateString("tr-TR"))}</td>
      <td class="sag" style="white-space:nowrap"><button class="dug kucuk" data-duzenle="${esc(k.ad)}" data-yonetici="${k.admin}">Düzenle</button>${k.ad === BEN.ad ? "" : ` <button class="dug kucuk" style="color:var(--kirmizi)" data-sil="${esc(k.ad)}">Sil</button>`}</td></tr>`).join("");
  };
  $("#u-liste", sec).onclick = async e => {
    const d = e.target.closest("button")?.dataset; if (!d) return;
    if (d.duzenle) {
      f.ad.value = d.duzenle; f.ad.readOnly = true; f.sifre.value = ""; f.admin.checked = d.yonetici === "1"; f.sifre.placeholder = "Değiştirmeyeceksen boş bırak";
      $("#u-baslik", sec).textContent = d.duzenle + " kullanıcısını düzenle"; $("#u-iptal", sec).hidden = false; mesaj("", true); f.sifre.focus();
    } else if (d.sil) {
      if (!confirm(d.sil + " kullanıcısı silinsin mi? Bu geri alınamaz.")) return;
      try { await api("/api/panel/kullanici/" + encodeURIComponent(d.sil), { method: "DELETE" }); tost(d.sil + " silindi."); liste(); } catch (err) { tost(err.message, true); }
    }
  };
  $("#u-iptal", sec).onclick = () => { sifirla(); mesaj("", true); };
  $("#u-yeni", sec).onclick = () => { sifirla(); f.ad.focus(); };
  f.onsubmit = async e => {
    e.preventDefault();
    if (!f.ad.value.trim()) return mesaj("Kullanıcı adını gir.");
    if (!f.ad.readOnly && !f.sifre.value) return mesaj("Yeni kullanıcı için şifre gir.");
    if (f.sifre.value && f.sifre.value.length < 8) return mesaj("Şifre en az 8 karakter olmalı.");
    const fd = new FormData(f); if (!f.admin.checked) fd.set("admin", "0");
    try { const j = await post("/api/panel/kullanici", fd); mesaj(j.mesaj, true); tost(j.mesaj); sifirla(); liste(); } catch (err) { mesaj(err.message); }
  };
  await liste();
  if (p.yeni) f.ad.focus();
};

// ---------------- hesabım ----------------
GORUNUM.hesap = async sec => {
  const tema = temaTercih();
  sec.innerHTML = `<div class="bas"><div><h1>Hesabım</h1><p>${esc(BEN.ad)}, ${BEN.admin ? "yönetici" : "kullanıcı"} hesabı.</p></div></div>
  <div class="izgara i2"><div class="kart"><h2>Şifremi değiştir</h2><p class="kart-alt">Şifre değişince diğer cihazlardaki oturumlar açık kalır; gerekirse yöneticiden kapatmasını iste.</p>
    <form id="s-form" class="form-iz" novalidate><label class="alan-g">Mevcut şifre<input class="g" name="eski" type="password" autocomplete="current-password"></label>
    <label class="alan-g">Yeni şifre<input class="g" name="yeni" type="password" autocomplete="new-password" placeholder="En az 8 karakter"></label>
    <div><button type="submit" class="dug ana">Şifreyi değiştir</button></div><p class="mesaj" id="s-mesaj" role="status"></p></form></div>
  <div class="kart"><h2>Görünüm</h2><p class="kart-alt">Panelin rengi bu tarayıcıda hatırlanır.</p>
    <div class="secim" style="grid-template-columns:repeat(3,1fr)" id="h-tema">${[["acik", "Açık"], ["koyu", "Koyu"], ["sistem", "Sistem"]].map(([k, a]) => `<label><input type="radio" name="tema" value="${k}"${tema === k ? " checked" : ""}><div><b>${a}</b></div></label>`).join("")}</div>
    <label class="onay" style="margin-top:14px"><input type="checkbox" id="h-dar"${$("#kabuk").classList.contains("dar") ? " checked" : ""}> Menüyü dar göster</label></div></div>`;
  const f = $("#s-form", sec);
  f.onsubmit = async e => {
    e.preventDefault(); const m = $("#s-mesaj", sec);
    if (!f.eski.value || f.yeni.value.length < 8) { m.className = "mesaj hata"; m.textContent = "Mevcut şifreyi ve en az 8 karakterlik yeni şifreyi gir."; return; }
    try { await post("/api/panel/sifrem", new FormData(f)); m.className = "mesaj tamam"; m.textContent = "Şifren değişti."; f.reset(); tost("Şifren değişti."); }
    catch (err) { m.className = "mesaj hata"; m.textContent = err.message; }
  };
  $("#h-tema", sec).onchange = e => temaAyarla(e.target.value);
  $("#h-dar", sec).onchange = e => daraltAyarla(e.target.checked);
};

// ---------------- firma kartı (çekmece) ----------------
let FIRMA = null, FIRMA_SEKME = "ozet", ONCEKI_ODAK = null;
const SEKMELER = [["ozet", "Özet"], ["zincir", "Zincir etkisi"], ["web", "Web profili"], ["ulasim","İletişim ve ulaşım"], ["kariyer", "İlanlar ve ekip"], ["radar", "Radar"], ["kaynak", "Kaynaklar"]];
async function firmaAc(kimlik, sekme = "ozet") {
  const c = $("#cekmece");
  if (c.hidden) ONCEKI_ODAK = document.activeElement;
  c.hidden = false; c.classList.remove("kapaniyor");
  void c.offsetWidth;   // gizliden açılınca geçiş animasyonu çalışsın
  c.classList.add("acik"); $("#cekmece-perde").classList.add("acik");
  c.innerHTML = `<div class="c-ust"><div class="c-satir"><span class="logo-k iskelet" style="width:54px;height:54px"></span><div style="flex:1">${isk(2)}</div><button class="ikon-dug" data-ckapat aria-label="Kapat">${ik("kapat")}</button></div><div style="height:16px"></div></div><div class="c-govde">${isk(8)}</div>`;
  try {
    FIRMA = await api("/api/panel/firma?" + qs(kimlik.anahtar ? { anahtar: kimlik.anahtar } : { url: kimlik.url }));
  } catch (e) {
    c.innerHTML = `<div class="c-ust"><div class="c-satir"><div style="flex:1"><h2>Firma açılamadı</h2></div><button class="ikon-dug" data-ckapat aria-label="Kapat">${ik("kapat")}</button></div><div style="height:16px"></div></div><div class="c-govde">${bosDurum(e.message)}</div>`;
    return;
  }
  cekmeceCiz(sekme);
  otoOku();
}
const gorselUrl = (a, i, k) => `/api/panel/gorsel?a=${encodeURIComponent(a)}&i=${i}${k ? "&k=1" : ""}`;
function cekmeceCiz(sekme, sessiz = false) {
  const f = FIRMA, c = $("#cekmece");
  const okunuyor = OKUMA && OKUMA.anahtar === f.anahtar;
  FIRMA_SEKME = sekme;
  const kumeCip = f.kumeler.map(k => `<span class="cip ${f.risk.length ? "kirmizi" : "koyu"}">${ik(KUME_IKON[k] || "kume")}${esc(kumeAd(k))} kümesi</span>`).join("");
  const site = guvenliUrl(f.web), kumeUrl = guvenliUrl(f.kaynaklar[0]?.url), res = f.resimler || [];
  c.classList.toggle("riskli", !!f.risk.length);
  c.innerHTML = `<div class="c-ust${res.length ? " resimli" : ""}">
      <div class="c-zemin" aria-hidden="true"${res.length ? ` style="background-image:url('${gorselUrl(f.anahtar, res[0].i, true)}')"` : ""}></div>
      <button class="ikon-dug c-kapat" data-ckapat aria-label="Kapat">${ik("kapat")}</button>
      <div class="c-kahraman">
        <div class="c-kimlik"><div class="c-plaka egik">${logoK(f, true)}</div>
          <div class="c-baslik"><h2 id="c-ad">${esc(f.ad)}</h2>
            <div class="cipler">${kumeCip}${f.kaynaklar.some(k => k.tur === "rehber") ? '<span class="cip">OSTİM rehberi</span>' : ""}${f.risk.length ? `<span class="cip kirmizi">${ik("uyari")} ${f.risk.length} ilan</span>` : ""}${f.web_durum && SITE_KAPALI.includes(f.web_durum) ? '<span class="cip kirmizi">sitesi kapalı</span>' : ""}</div>
            <div class="c-canli" id="c-canli" role="status"${okunuyor ? "" : " hidden"}><span class="donen"></span><span id="c-canli-m">${esc(okunuyor ? OKUMA.metin : "")}</span></div>
            <details class="firma-islem"><summary>İşlemler ▾</summary><div class="c-eylem"><a class="dug ana" href="/api/panel/firma/pdf?anahtar=${encodeURIComponent(f.anahtar)}" target="_blank" rel="noopener">${ik("pdf")} PDF rapor</a>
              ${site ? `<a class="dug cam" href="${esc(site)}" target="_blank" rel="noopener">${ik("web")} Web sitesi</a>` : ""}
              <button class="dug cam" id="c-yenile">${ik("yenile")} Profili şimdi oku</button>
              ${BEN?.admin && window.SP ? `<button class="dug cam" id="c-hesap">${ik("anahtar")} Panel hesabı</button>` : ""}
              ${BEN?.admin && window.CVH ? `<button class="dug cam" id="c-cv">${ik("kullanici")} CV bul</button>` : ""}
              ${window.SPK ? `<button class="dug cam" id="c-kapasite">${ik("gosterge")} Kapasite</button>` : ""}
              ${kumeUrl ? `<a class="dug cam" href="${esc(kumeUrl)}" target="_blank" rel="noopener">${ik("dis")} Kaynak sayfa</a>` : ""}</div></details></div></div>
        ${res.length ? `<div class="c-slider" id="c-slider"></div>` : ""}
      </div>
      <div class="sekmeler" role="tablist">${SEKMELER.filter(([k])=>k!=="radar" || f.risk.length).map(([k, a]) => `<button role="tab" data-sekme-git="${k}" aria-selected="${k === sekme}" class="${k === sekme ? "on" : ""}">${a}${k === "radar" && f.risk.length ? ` <span class="say kirmizi" style="font-size:11px">${f.risk.length}</span>` : ""}</button>`).join("")}<span class="cizgi-s"></span></div></div>
    <div class="c-govde" id="c-govde"></div>`;
  if (res.length) sliderKur($("#c-slider", c), f);
  $(".firma-islem",c).addEventListener("click",e=>{if(e.target.closest("a,button")) $(".firma-islem",c).open=false;});
  sekmeGit(sekme, !sessiz);
  $("#c-yenile").onclick = () => sekmeGit("web").then(() => profilOku());
  const ch = $("#c-hesap"); if (ch) { ch.onclick = () => SP.firmaHesap(f); SP.firmaHesapDugme(ch, f); }
  const cv = $("#c-cv"); if (cv) cv.onclick = () => CVH.firmaIcin(f.anahtar, f.ad);
  const ck = $("#c-kapasite"); if (ck) ck.onclick = () => SPK.firmaAc(f.anahtar, f.ad);
  if (!sessiz) setTimeout(() => $("[data-ckapat]", c)?.focus({ preventScroll: true }), 50);
}
function sliderKur(kap, f) {
  const res = f.resimler; let i = 0, zam = null, durdu = true;
  kap.innerHTML = `<div class="sl-kare">${res.map((r, j) => `<figure class="sl-oge${j ? "" : " on"}"><img src="${gorselUrl(f.anahtar, r.i)}" alt="${esc(r.alt || f.ad + " görseli")}" loading="${j < 2 ? "eager" : "lazy"}" decoding="async"></figure>`).join("")}</div>
    ${res.length > 1 ? `<div class="sl-kontrol"><button class="sl-ok" data-sl="-1" aria-label="Önceki görsel">${ik("ok", "ters")}</button><span class="sl-say" aria-live="polite">1 / ${res.length}</span><button class="sl-ok" data-sl="1" aria-label="Sonraki görsel">${ik("ok")}</button><button class="sl-ok" data-sldur aria-label="Otomatik geçişi durdur" aria-pressed="${durdu}">${ik(durdu ? "oynat" : "dur2")}</button></div>` : ""}`;
  const figs = () => $$(".sl-oge", kap);
  const git = j => { const l = figs(); if (!l.length) { kap.remove(); return; } i = (j + l.length) % l.length; l.forEach((x, n) => x.classList.toggle("on", n === i)); const sy = $(".sl-say", kap); if (sy) sy.textContent = `${i + 1} / ${l.length}`; };
  $$("img", kap).forEach(im => im.onerror = () => { im.closest("figure").remove(); git(i); });
  const oto = () => { clearInterval(zam); if (!durdu && res.length > 1) zam = setInterval(() => { if (!kap.isConnected) return clearInterval(zam); git(i + 1); }, 4200); };
  kap.addEventListener("mouseenter", () => clearInterval(zam)); kap.addEventListener("mouseleave", oto);
  kap.addEventListener("focusin", () => clearInterval(zam)); kap.addEventListener("focusout", oto);
  kap.addEventListener("click", e => { const b = e.target.closest("[data-sl]"); if (b) git(i + +b.dataset.sl);
    const d = e.target.closest("[data-sldur]"); if (d) { durdu = !durdu; d.setAttribute("aria-pressed", durdu); d.innerHTML = ik(durdu ? "oynat" : "dur2"); oto(); } });
  oto();
}
const KONUM = new Map();
async function haritaYukle(kap, f) {
  if (!kap) return;
  if (!f.adres) { kap.innerHTML = `<div class="harita-bos">${ik("harita")}<span>Adres bilinmiyor; künye okununca harita gelir.</span></div>`; return; }
  const key = f.anahtar + "|" + f.adres;
  let k = KONUM.get(key);
  if (!k) { try { k = await api("/api/panel/konum?anahtar=" + encodeURIComponent(f.anahtar)); } catch (e) { k = { hata: e.message }; } KONUM.set(key, k); }
  if (!kap.isConnected) return;
  if (k.lat) {
    await SPH.kur(kap, f, k);
  } else kap.innerHTML = `<div class="harita-bos">${ik("harita")}<span>${esc(k.hata || "Adres haritada bulunamadı.")}</span>${k.maps ? `<a class="dug kucuk" href="${esc(k.maps)}" target="_blank" rel="noopener">Google Haritalar'da ara</a>` : ""}</div>`;
}

// Kart açılınca eksik bilgiyi kaynaktan canlı okur: önce künye (küme sitesi / ostim.org.tr), sonra firma sitesi.
let OKUMA = null;
function okumaGoster(anahtar, metin) {
  OKUMA = anahtar ? { anahtar, metin } : null;
  const el = $("#c-canli"); if (!el) return;
  const goster = OKUMA && FIRMA && FIRMA.anahtar === anahtar;
  el.hidden = !goster;
  if (goster) $("#c-canli-m").textContent = metin;
}
function firmaGuncelle(d) {
  FIRMA = d;
  if (!["ozet", "web", "ulasim", "kaynak"].includes(FIRMA_SEKME)) return;   // zincir ve radar sekmesini bozma
  const y = $("#c-govde")?.scrollTop || 0;
  cekmeceCiz(FIRMA_SEKME, true);
  const g = $("#c-govde"); if (g) g.scrollTop = y;
}
async function otoOku(zorla = false) {
  // Okuma sunucudaki arka plan işinde (İşler: künye, web, internet araması); kart açılınca okunmaz, yalnız düğmeyle.
  if (!zorla) return;
  const f = FIRMA; if (!f || (OKUMA && OKUMA.anahtar === f.anahtar)) return;
  const anahtar = f.anahtar, simdi = Date.now() / 1000;
  const yeniDenendi = f.detaylar.some(d => simdi - (d.alindi || 0) < 3 * 86400);
  const kunye = f.kaynaklar.length && f.detay_durum !== "ok" && (zorla || !yeniDenendi);
  try {
    if (kunye) {
      okumaGoster(anahtar, "Künye okunuyor: " + [...new Set(f.kaynaklar.slice(0, 2).map(k => k.tur === "kume" ? kumeAd(k.kume) + " kümesi sitesi" : "ostim.org.tr"))].join(", "));
      if (FIRMA_SEKME === "ozet") firmaGuncelle(FIRMA);
      const d = await post("/api/panel/firma/yenile", { anahtar, kapsam: "kunye" });
      if (FIRMA?.anahtar !== anahtar) return;
      firmaGuncelle(d);
    }
    const g = FIRMA;
    if (zorla) return;
    const eski = g.web_profil && g.web_profil.durum === "ok" && (g.profil_surum || 0) < (g.guncel_surum || 0);
    if (g.web && (!g.web_profil || eski)) {
      okumaGoster(anahtar, "Firma sitesi okunuyor: " + g.web.replace(/^https?:\/\//, "").replace(/\/$/, ""));
      if (FIRMA_SEKME === "web") firmaGuncelle(FIRMA);
      const d = await post("/api/panel/firma/yenile", { anahtar, kapsam: "web" });
      if (FIRMA?.anahtar !== anahtar) return;
      firmaGuncelle(d);
    }
    const h = FIRMA;
    const siteYok = !h.web || (h.web_durum && (SITE_KAPALI.includes(h.web_durum) || h.web_durum === "engel"));
    if (h.arama_hazir && !h.internet && siteYok) {
      okumaGoster(anahtar, "İnternette ve LinkedIn'de aranıyor: " + h.ad);
      const d = await post("/api/panel/firma/yenile", { anahtar, kapsam: "arama" });
      if (FIRMA?.anahtar !== anahtar) return;
      firmaGuncelle(d);
    }
  } catch (e) {
    if (FIRMA?.anahtar === anahtar) tost(e.message, true);
  } finally {
    if (OKUMA?.anahtar === anahtar) {
      okumaGoster(null);
      if (FIRMA?.anahtar === anahtar) firmaGuncelle(FIRMA);
    }
  }
  if (FIRMA?.anahtar === anahtar && !FIRMA.ozet && !OZET_DENENDI.has(anahtar)) ozetCikar();
}
function cizgiKoy() {
  const b = $(".sekmeler button.on"), s = $(".sekmeler .cizgi-s");
  if (b && s) { s.style.width = b.offsetWidth + "px"; s.style.transform = `translateX(${b.offsetLeft}px)`; }
}
async function sekmeGit(k, animasyon = true) {
  if(k==="radar" && !FIRMA.risk.length) k="ozet";
  FIRMA_SEKME = k;
  $$(".sekmeler button").forEach(b => { const on = b.dataset.sekmeGit === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
  requestAnimationFrame(cizgiKoy);
  const g = $("#c-govde"); if (!g) return;
  const kutu = document.createElement("div"); kutu.className = animasyon ? "sekme" : "sekme sessiz";
  g.replaceChildren(kutu); g.scrollTop = 0;
  await ({ ozet: sekmeOzet, ulasim: (k,f)=>sekmeOzet(k,f,true), zincir: sekmeZincir, web: sekmeWeb, kariyer: sekmeKariyer, radar: sekmeRadar, kaynak: sekmeKaynak }[k])(kutu, FIRMA);
}
function bilgi(ikon, ad, deger) { return deger ? `<div class="bilgi">${ik(ikon)}<div><small>${esc(ad)}</small>${deger}</div></div>` : ""; }
function sekmeOzet(k, f, ulasim=false) {
  const d0 = f.detaylar.find(d => d.durum === "ok") || {};
  const w = f.web_profil || {};
  const sk = f.secim?.kaynaklar || [], sli = guvenliUrl(f.secim?.linkedin?.url);   // panelde seçilip doğrulanan kaynaklar
  const telefonlar = [...new Set([...(d0.telefonlar || []), ...(w.telefonlar || []), f.telefon, ...sk.flatMap(x => x.telefonlar || [])].filter(Boolean))].slice(0, 3);
  const epostalar = [...new Set([...(d0.epostalar || []), ...(w.epostalar || []), f.eposta, ...sk.flatMap(x => x.epostalar || [])].filter(Boolean))].slice(0, 3);
  const sosyal = Object.entries(f.secim?.sosyal || {}).filter(([, x]) => guvenliUrl(x?.url));
  const r0 = f.risk[0];
  const sb = f.sertifika_bilgi || f.sertifikalar.map(ad => ({ ad, kisa: ad.replace(/[^A-Z0-9]/gi, "").slice(0, 5), anlam: "" }));
  if (ulasim) {
    k.innerHTML=`    <div class="bilgi-iz" style="margin-top:14px">
      ${bilgi("telefon", "Telefon", telefonlar.map(t => `<a href="tel:${esc(t.replace(/[^\d+]/g, ""))}">${esc(t)}</a>`).join("<br>"))}
      ${bilgi("eposta", "E-posta", epostalar.map(e => `<a href="mailto:${esc(e)}">${esc(e)}</a>`).join("<br>"))}
      ${bilgi("web", "Web sitesi", guvenliUrl(f.web) ? `<a href="${esc(guvenliUrl(f.web))}" target="_blank" rel="noopener">${esc(f.web.replace(/^https?:\/\//, ""))}</a>` : "")}
      ${bilgi("konum", "Adres", f.adres ? `<span>${esc(f.adres)}</span>` : "")}
      ${bilgi("kullanici", "LinkedIn", sli ? `<a href="${esc(sli)}" target="_blank" rel="noopener noreferrer">${esc(kisaUrl(sli))}</a>` : "")}
      ${bilgi("ag", "Sosyal medya", sosyal.map(([ad, x]) => `<a href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener noreferrer">${esc(AG_AD[ad] || ad)}</a>`).join("<br>"))}
    </div>
    <div class="harita-kart" id="c-harita"><div class="harita-yer iskelet"></div></div>
`;
    haritaYukle($("#c-harita",k),f);
    return;
  }
  k.innerHTML = `

    ${f.risk.length ? `<div class="risk-yagmur" role="alert">${f.risk.slice(0, 3).map((x, i) => `<button class="risk-damla" style="--i:${i}" data-ilan="${esc(x.url)}" data-baslik="${esc(x.baslik)}">${ik("uyari")}<span><b>${esc(x.tur || TUR_AD[x.kategori] || "İlan")}</b> ${esc(fmt.gun(x.tarih))}${x.il ? ", " + esc(x.il) : ""}</span></button>`).join("")}${f.risk.length > 3 ? `<span class="risk-damla" style="--i:3">+${f.risk.length - 3} ilan</span>` : ""}</div>` : ""}
    ${r0 ? `<div class="uyari" style="margin-bottom:12px">${ik("uyari")}<span>Bu firma için ${f.risk.length} konkordato/iflas ilanı var. Son ilan: ${esc(fmt.gun(r0.tarih))}, ${esc(r0.tur || TUR_AD[r0.kategori] || "ilan")}. <button class="cip kirmizi" data-sekme-git="zincir">Zincir etkisi</button></span></div>` : ""}
    ${f.web_durum && SITE_KAPALI.includes(f.web_durum) ? `<div class="uyari amber" style="margin-bottom:12px">${ik("web")}<span>Web sitesi: ${esc((WEB_DURUM[f.web_durum] || [0, f.web_durum])[1])}. ${esc(w.not || "")} Kapanan site, sessiz düşüşün işareti olabilir.</span></div>` : ""}
    <div class="ozet-kutu" id="c-ozet">${OZET === f.anahtar ? `<div class="c-canli" role="status"><span class="donen"></span><span>Yapay zekâ firma bilgilerinden özet çıkarıyor</span></div>`
      : f.ozet_hata && !f.ozet ? `<div class="uyari amber">${ik("uyari")}<span>${esc(f.ozet_hata)}</span></div><div style="margin-top:8px"><button class="dug kucuk" id="c-ozet-dug">${ik("yenile")} Tekrar dene</button></div>`
      : f.ozet ? `<p class="${f.ozet.yeni ? "yeni" : ""}">${esc(f.ozet.metin)}</p><div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;gap:8px;flex-wrap:wrap"><span class="kucuk">Yapay zekâ özeti, ${esc(fmt.once(f.ozet.alindi))}. Yalnızca bu sayfadaki bilgilere dayanır.</span><button class="dug kucuk hayalet" id="c-ozet-dug">${ik("ai")} Yeniden çıkar</button></div>`
      : `<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><span class="kucuk">Bu firmanın ne yaptığını, zincirdeki yerini ve risk işaretlerini yapay zekâ özetlesin.</span><button class="dug kucuk ana" id="c-ozet-dug">${ik("ai")} Özet çıkar</button></div>`}</div>
    <section class="c-bolum"><h3>Bulunduğu kümeler</h3><div class="uyelikler">${f.kumeler.map(kod=>`<a href="#kumeler?k=${encodeURIComponent(kod)}">${kumeLogo(kod)}${esc(kumeAd(kod))}</a>`).join("") || "Küme üyeliği kayıtlı değil"}</div></section>
    ${sb.length ? `<div class="c-bolum"><h3>${ik("sertifika")} Sertifikalar</h3><div class="madalyalar">${sb.map((x, i) => `<div class="madalya${x.kritik ? " kritik" : ""}" style="--i:${i}" title="${esc(x.ad)}"><span class="m-disk"><b>${esc(x.kisa)}</b></span><span class="m-yazi"><b>${esc(x.ad)}</b><small>${esc(x.anlam || "Sertifika")}</small></span></div>`).join("")}</div></div>` : ""}
    ${!telefonlar.length && !epostalar.length && !f.web ? (OKUMA && OKUMA.anahtar === f.anahtar
      ? `<div class="uyari mavi" style="margin-top:12px;align-items:center"><span class="donen"></span><span>${esc(OKUMA.metin)}. Bilgiler birkaç saniyede burada.</span></div>`
      : f.detay_durum && f.detay_durum !== "ok"
        ? `<div class="uyari amber" style="margin-top:12px">${ik("uyari")}<span>Künye sayfası okunamadı (${f.detay_durum === "engel" ? "site izin vermiyor" : "sayfa açılamadı"}). <button class="cip amber" id="c-hemen">Tekrar dene</button></span></div>`
        : `<div class="uyari mavi" style="margin-top:12px">${ik("belge")}<span>Künye henüz okunmamış. <button class="cip mavi" id="c-hemen">Şimdi oku</button></span></div>`) : ""}
    ${f.alanlar.length ? `<div class="c-bolum"><h3>${ik("kume")} Küme faaliyet alanları</h3><div class="cipler">${f.alanlar.map(a => `<span class="cip">${esc(a)}</span>`).join("")}</div></div>` : ""}
    ${f.sektorler.length ? `<div class="c-bolum"><h3>${ik("firma")} OSTİM rehberi sektörleri</h3><div class="cipler">${f.sektorler.map(a => `<button class="cip" data-git="#firmalar?sektor=${encodeURIComponent(a)}">${esc(a)}</button>`).join("")}</div></div>` : ""}
    ${f.yetenekler.length ? `<div class="c-bolum"><h3>${ik("ai")} Web sitesinden çıkan yetenekler</h3><div class="cipler">${f.yetenekler.map(a => `<span class="cip mavi">${esc(a)}</span>`).join("")}</div></div>` : ""}
    ${f.aciklama ? `<div class="c-bolum"><h3>${ik("belge")} Tanıtım</h3><div class="katlanir" id="c-tanitim"><p>${esc(f.aciklama)}</p></div>${f.aciklama.length > 500 ? `<button class="dug kucuk hayalet" id="c-devam">Devamını göster</button>` : ""}</div>` : ""}
    ${f.haberler.length ? `<div class="c-bolum"><h3>${ik("haber")} Haberlerde</h3><ul class="liste">${f.haberler.map(h => `<li><div class="govde"><a class="ad" style="text-decoration:none;white-space:normal;display:block" href="${esc(guvenliUrl(h.url))}" target="_blank" rel="noopener">${esc(h.baslik)}</a><div class="kucuk">${esc(fmt.gun(h.tarih))}</div></div></li>`).join("")}</ul></div>` : ""}`;

  const od = $("#c-ozet-dug", k); if (od) od.onclick = () => ozetCikar();
  const hemen = $("#c-hemen", k); if (hemen) hemen.onclick = () => otoOku(true);
  const devam = $("#c-devam", k); if (devam) devam.onclick = () => { $("#c-tanitim", k).classList.toggle("acik"); devam.textContent = $("#c-tanitim", k).classList.contains("acik") ? "Kısalt" : "Devamını göster"; };
  if (!f.aciklama || f.aciklama.length <= 500) $("#c-tanitim", k)?.classList.add("acik");
}
let OZET = null;   // özeti çıkarılan firmanın anahtarı
const OZET_DENENDI = new Set();
async function ozetCikar() {
  if (!FIRMA || OZET === FIRMA.anahtar) return;
  const anahtar = FIRMA.anahtar;
  OZET = anahtar; OZET_DENENDI.add(anahtar);
  if (FIRMA_SEKME === "ozet") firmaGuncelle(FIRMA);
  let hata = "";
  try {
    const r = await post("/api/panel/firma/ozet", { anahtar });
    if (FIRMA?.anahtar === anahtar) FIRMA.ozet = { metin: r.metin, alindi: r.alindi, yeni: true };
  } catch (e) { hata = e.message; }
  OZET = null;
  if (FIRMA?.anahtar !== anahtar) return;
  FIRMA.ozet_hata = hata;
  if (FIRMA_SEKME === "ozet") firmaGuncelle(FIRMA);
  const p = $("#c-ozet p.yeni");
  if (p && !AZ_HAREKET) {
    const m = FIRMA.ozet.metin; p.classList.add("yaziyor");
    for (let i = 0; i <= m.length; i += 3) { if (!p.isConnected) return; p.textContent = m.slice(0, i); await bekle(12); }
    p.textContent = m; p.classList.remove("yaziyor");
  }
  if (FIRMA.ozet) FIRMA.ozet.yeni = false;
}
const ZINCIR_ACIK = "Önceki halka bu firmaya girdi verebilecekler, sonraki halka onun ürettiğini kullanabilecekler. Aynı işi yapanlar aşağıda ayrı durur. OSTİM kayıtlarından çıkarılmış tahmindir; gerçek alım satım verisi değil.";
async function sekmeZincir(k, f) {
  k.innerHTML = `<p class="kucuk" role="status">Yapay zekâ firma kayıtlarını okuyup zinciri çıkarıyor. İlk açılışta yarım dakika sürebilir.</p>` + isk(8);
  const e = await api("/api/panel/etki?anahtar=" + encodeURIComponent(f.anahtar));
  if (!k.isConnected) return;
  if (!e.eslesme) { k.innerHTML = bosDurum("Zincir hesaplanamadı.", "Bu firmanın iş alanı ya da sektör bilgisi yok."); return; }
  const kanitMetin = x => [(x.kanit || []).map(c => `${c.ad}: ${c.kaynak} (${c.nerede})`).join("\n"), x.hedef_adim?.length ? `Bağ: ${x.adim} → ${x.hedef_adim.join(", ")}` : ""].filter(Boolean).join("\n");
  const oge = (x, i) => `<button class="z-oge ${x.ayni_kume ? "ayni" : ""} ${x.risk ? "riskli" : ""}" style="--i:${i}" data-firma="${esc(x.anahtar)}" data-sekme="zincir" title="${esc(kanitMetin(x))}"><i></i><span class="z-ad"><b>${esc(x.ad)}</b><small>${esc(x.adim ? x.adim + (x.kanit?.[0] ? ", " + x.kanit[0].kaynak : "") : x.alanlar[0] || "")}</small></span></button>`;
  const bosMetin = e.adimlar.length ? "Bulunamadı." : "Bu firmanın işi kayıtlardan anlaşılamadı.";
  const kol = (id, bas, n, nd) => `<div class="z-kol z-yan" id="${id}"><h4>${bas} <span class="kucuk">(${fmt.sayi(n)})</span></h4>${nd.length ? `<div class="z-grup">${nd.slice(0, 4).map(g => `<button class="cip" data-zf="${esc(g.adim)}" title="${esc((g.aciklama || []).join("\n"))}">${esc(g.adim)} ${fmt.sayi(g.n)}</button>`).join("")}</div>` : ""}<div class="z-liste"></div><div class="z-sayfa"></div></div>`;
  const isSatir = x => `<div class="is-satir${x.n + 1 <= 3 ? " kirilgan" : ""}"><h5>${esc(x.alan)}${x.kaynak ? ` <span class="kucuk" style="font-weight:450">(${esc(x.kaynak.kaynak)})</span>` : ""}</h5><span class="n">${x.n ? fmt.sayi(x.n) + " firma daha yapıyor" : "Başka yapan yok"}</span>${x.ornek.length ? `<div class="cipler">${x.ornek.map(o => `<button class="cip ${o.risk ? "kirmizi" : ""}" data-firma="${esc(o.anahtar)}" data-sekme="zincir">${esc(o.ad)}</button>`).join("")}${x.n > x.ornek.length ? `<span class="kucuk">+${fmt.sayi(x.n - x.ornek.length)}</span>` : ""}</div>` : ""}</div>`;
  const ozel = e.isler.filter(x => !x.genel), genelAd = e.isler.filter(x => x.genel).map(x => x.alan);
  const cumle = l => l.flatMap(g => (g.aciklama || []).slice(0, 2).map(c => `<li>${esc(c)} <span class="kucuk">(${fmt.sayi(g.n)} firma)</span></li>`)).join("");
  k.innerHTML = `<div class="zincir-kap" id="z-kap">
    <h3 style="margin:0 0 6px;font-size:16px">Bu firma düşerse zincirde ne olur?</h3>
    <p class="kucuk" style="margin:0 0 6px" id="z-acik">${ZINCIR_ACIK}</p>
    <p class="kucuk" style="margin:0 0 6px"><span class="cip ${e.kaynak === "ai" ? "mavi" : "amber"}">${e.kaynak === "ai" ? "Yapay zekâ, OSTİM kayıtlarından seçti" : "Yapay zekâ cevap vermedi, hazır iş haritası kullanıldı"}</span></p>
    <p class="kucuk" style="margin:0 0 12px">${e.adimlar.length ? `Bu firmanın zincirdeki işleri: <b style="color:var(--murekkep)">${esc(e.adimlar.join(", "))}</b>.` : "Bu firmanın ne yaptığı kayıtlardan anlaşılamadı; sadece aynı işi yapanlar gösteriliyor."}</p>
    ${e.kirilgan.length ? `<div class="uyari" style="margin-bottom:12px">${ik("kirik")}<span>Kırılgan halka: ${e.kirilgan.map(x => `${esc(x.alan)} işini OSTİM'de yalnızca ${x.n} firma yapıyor`).join("; ")}.</span></div>` : ""}
    <div class="zincir" id="zincir"><svg class="baglar" aria-hidden="true"></svg>
      ${kol("z-once", "Önceki halka: girdi verenler", e.once_sayi, e.once_neden)}
      <button class="z-merkez" id="z-merkez">${esc(e.eslesme.ad)}<small>${esc(e.eslesme.kumeler.map(kumeAd).join(", ") || "Küme dışı")}</small></button>
      ${kol("z-sonra", "Sonraki halka: çıktısını kullananlar", e.sonra_sayi, e.sonra_neden)}</div>
    <details class="kanit-kutu" open><summary>${ik("belge")} Kanıt: bu bağlar nereden çıktı?</summary>
      <div class="kanit-iz">
        <div><h5>Firmanın işleri ve kaynağı</h5><ul>${(e.kanit_hedef || []).map(h => `<li><b>${esc(h.adim)}</b>: ${h.etiketler.map(t => `“${esc(t.ad)}” ${esc(t.kaynak)}${t.url ? ` (<a href="${esc(guvenliUrl(t.url))}" target="_blank" rel="noopener">${esc(t.nerede)}</a>)` : ` (${esc(t.nerede)})`}`).join("; ")}</li>`).join("") || "<li>Kanıt yok.</li>"}</ul></div>
        <div><h5>Önceki halka neden?</h5><ul>${cumle(e.once_neden) || "<li>Yok.</li>"}</ul></div>
        <div><h5>Sonraki halka neden?</h5><ul>${cumle(e.sonra_neden) || "<li>Yok.</li>"}</ul></div>
      </div><p class="kucuk">Firmanın üstüne gelince o bağın kanıtı görünür. Gruplara basınca liste süzülür.</p></details>
    <div class="yerine-serit"><h4>Yerine geçebilecekler: aynı işi yapan ${fmt.sayi(e.yerine_sayi)} firma</h4>
      ${ozel.map(isSatir).join("") || '<p class="kucuk">Karşılaştırılacak iş alanı yok.</p>'}
      ${genelAd.length ? `<p class="kucuk" style="margin:8px 0 0">${esc(genelAd.join(", "))} gibi genel alanlar hesaba katılmadı.</p>` : ""}</div></div>`;
  const z = $("#zincir", k);
  const kolon = (id, liste) => {
    const kap = $("#" + id, k); let filtre = "", sayfa = 1; const B = 6;
    const ciz = () => {
      const l = filtre ? liste.filter(x => (x.adimlar || []).includes(filtre)) : liste;
      const n = Math.max(1, Math.ceil(l.length / B)); sayfa = Math.min(sayfa, n);
      $(".z-liste", kap).innerHTML = l.slice((sayfa - 1) * B, sayfa * B).map(oge).join("") || `<p class="kucuk">${bosMetin}</p>`;
      $(".z-sayfa", kap).innerHTML = n > 1 ? `<button class="sy-ok" data-zs="-1" ${sayfa <= 1 ? "disabled" : ""} aria-label="Önceki">${ik("ok", "ters")}</button><span class="kucuk">${sayfa} / ${n}</span><button class="sy-ok" data-zs="1" ${sayfa >= n ? "disabled" : ""} aria-label="Sonraki">${ik("ok")}</button>` : "";
      requestAnimationFrame(() => zincirBaglari(z));
    };
    kap.addEventListener("click", ev => {
      const g = ev.target.closest("[data-zf]"); if (g) { filtre = filtre === g.dataset.zf ? "" : g.dataset.zf; sayfa = 1; $$("[data-zf]", kap).forEach(x => x.classList.toggle("koyu", x.dataset.zf === filtre)); ciz(); }
      const sb = ev.target.closest("[data-zs]"); if (sb && !sb.disabled) { sayfa += +sb.dataset.zs; ciz(); }
    });
    ciz();
  };
  kolon("z-once", e.once); kolon("z-sonra", e.sonra);
  z.addEventListener("pointerover", ev => { const o = ev.target.closest(".z-oge"); $$("path.vurgu", z).forEach(p => p.classList.remove("vurgu")); if (o) $(`path[data-yol="${o.dataset.yol}"]`, z)?.classList.add("vurgu"); });
  const ro = new ResizeObserver(() => { if (!z.isConnected) { ro.disconnect(); return; } zincirBaglari(z); });
  ro.observe(z);
  let zam;
  const oynat = () => {
    const zk = $("#z-kap", k); if (!zk) return;
    clearTimeout(zam); z.classList.remove("kirik"); zk.classList.remove("kirik"); $("#z-acik", k).textContent = ZINCIR_ACIK;
    zam = setTimeout(() => { if (!z.isConnected) return; z.classList.add("kirik"); zk.classList.add("kirik");
      $("#z-acik", k).textContent = `${e.eslesme.ad} düştü. Önceki halkadaki ${fmt.sayi(e.once_sayi)} firma bir müşterisini, sonraki halkadaki ${fmt.sayi(e.sonra_sayi)} firma bir tedarikçisini kaybedebilir. Aynı işi yapan ${fmt.sayi(e.yerine_sayi)} firma boşluğu doldurabilir.`; }, AZ_HAREKET ? 0 : 1100);
  };
  $("#z-merkez", k).onclick = oynat;
  oynat();
}
function zincirBaglari(z) {
  if (!z || !z.isConnected) return;
  const svg = $("svg.baglar", z), m = $(".z-merkez", z);
  if (getComputedStyle(svg).display === "none") return;
  const zr = z.getBoundingClientRect(), mr = m.getBoundingClientRect();
  const my = mr.top + mr.height / 2 - zr.top;
  const yol = [];
  let n = 0;
  $$("#z-once .z-oge", z).forEach(o => { const r = o.getBoundingClientRect(), x1 = r.right - zr.left, y1 = r.top + r.height / 2 - zr.top, x2 = mr.left - zr.left, cx = (x1 + x2) / 2; o.dataset.yol = n; yol.push(`<path class="akis" data-yol="${n}" style="--i:${n++}" d="M${x1},${y1} C${cx},${y1} ${cx},${my} ${x2},${my}"/>`); });
  $$("#z-sonra .z-oge", z).forEach(o => { const r = o.getBoundingClientRect(), x2 = r.left - zr.left, y2 = r.top + r.height / 2 - zr.top, x1 = mr.right - zr.left, cx = (x1 + x2) / 2; o.dataset.yol = n; yol.push(`<path class="akis" data-yol="${n}" style="--i:${n++}" d="M${x1},${my} C${cx},${my} ${cx},${y2} ${x2},${y2}"/>`); });
  svg.innerHTML = yol.join("");
}
function sekmeWeb(k, f) {
  const w = f.web_profil;
  const durum = w ? WEB_DURUM[w.durum] || ["", w.durum] : null;
  const kopyaYok = !w;
  const lst = (ad, l, fn) => l && l.length ? `<div class="c-bolum"><h3>${ad}</h3><div class="cipler">${l.map(fn).join("")}</div></div>` : "";
  k.innerHTML = `${f.alanlar.length ? `<h3>Faaliyet alanları</h3><div class="cipler">${f.alanlar.map(a=>`<span class="cip">${esc(a)}</span>`).join("")}</div>` : ""}
    <div class="kart-bas"><div><h3 style="margin:0;font-size:16px">Web profili</h3><p class="kucuk" style="margin:2px 0 0">${w ? `${esc(w.site)}, ${esc(fmt.once(w.alindi))} okundu` : f.web ? esc(f.web) + " henüz okunmadı" : "Künyede web sitesi adresi yok."}</p></div>
      ${durum ? `<span class="durum ${durum[0]}">${esc(durum[1])}</span>` : ""}</div>
    <div id="w-adim"></div>
    ${kopyaYok && OKUMA && OKUMA.anahtar === f.anahtar ? `<div class="bos"><span class="donen" style="width:22px;height:22px;color:var(--kirmizi)"></span><b style="margin-top:10px">${esc(OKUMA.metin)}</b>robots.txt kontrol ediliyor, sayfalar Scrapling ile ayrıştırılıyor.</div>` : kopyaYok ? `<div class="bos"><b>${f.web ? "Firma sitesi henüz okunmadı." : "Önce künye okunmalı."}</b>Profili oku: künye sayfası ve firma sitesi Scrapling ile okunur, ana metin trafilatura ile, yapısal veri extruct ile çıkarılır.<div class="daha"><button class="dug ana" id="w-oku">${ik("yenile")} Profili şimdi oku</button></div></div>` : `
    ${w.not ? `<div class="uyari ${w.durum === "ok" ? "mavi" : "amber"}" style="margin-top:12px">${ik("uyari")}<span>${esc(w.not)}</span></div>` : ""}
    ${w.baslik || w.aciklama ? `<div class="c-bolum"><h3>${ik("web")} ${esc(w.baslik || "Site")}</h3>${w.aciklama ? `<p>${esc(w.aciklama)}</p>` : ""}</div>` : ""}
    ${w.hakkinda ? `<div class="c-bolum"><h3>${ik("belge")} Hakkında</h3><div class="katlanir${w.hakkinda.length < 500 ? " acik" : ""}" id="w-hak"><p>${esc(w.hakkinda)}</p></div>${w.hakkinda.length >= 500 ? `<button class="dug kucuk hayalet" id="w-hak-dug">Devamını göster</button>` : ""}</div>` : ""}
    ${w.urun_metni ? `<div class="c-bolum"><h3>${ik("firma")} Ürün ve hizmetler</h3><p>${esc(w.urun_metni)}</p></div>` : ""}
    ${w.yetenekler?.length ? `<div class="c-bolum"><h3>${ik("ai")} Metinden çıkan yetenekler</h3><div class="cubuklar">${(() => { const mx = Math.max(...w.yetenekler.map(y => y.n)); return w.yetenekler.map((y, i) => `<div class="cubuk" style="--i:${i}"><span>${esc(y.ad)}</span><i class="amber" style="width:${y.n / mx * 100}%"></i><em>${y.n}</em></div>`).join(""); })()}</div></div>` : ""}
    ${lst(ik("sertifika") + " Sertifikalar", w.sertifikalar, s => `<span class="rozet">${ik("sertifika")}${esc(s)}</span>`)}
    ${lst(ik("eposta") + " E-posta", w.epostalar, e => `<a class="cip" href="mailto:${esc(e)}">${esc(e)}</a>`)}
    ${lst(ik("telefon") + " Telefon", w.telefonlar, t => `<a class="cip" href="tel:${esc(t.replace(/[^\d+]/g, ""))}">${esc(t)}</a>`)}
    ${lst(ik("ag") + " Sosyal hesaplar", Object.entries(w.sosyal || {}), ([ad, u]) => guvenliUrl(u) ? `<a class="cip mavi" href="${esc(guvenliUrl(u))}" target="_blank" rel="noopener">${esc({ linkedin: "LinkedIn", instagram: "Instagram", facebook: "Facebook", x: "X", youtube: "YouTube" }[ad] || ad)}</a>` : "")}
    ${w.kurulus || w.ncage ? `<div class="bilgi-iz" style="margin-top:16px">${bilgi("is", "Kuruluş", w.kurulus ? `<span>${esc(w.kurulus)}</span>` : "")}${bilgi("kalkan", "NCAGE kodu", w.ncage ? `<span>${esc(w.ncage)}</span>` : "")}</div>` : ""}
    ${w.sayfalar?.length ? `<div class="c-bolum"><h3>${ik("belge")} Okunan sayfalar</h3><ul class="liste">${w.sayfalar.map(s => `<li><span class="durum ${s.durum === "ok" ? "yesil" : "kirmizi"}"></span><div class="govde"><a class="kucuk" href="${esc(guvenliUrl(s.url))}" target="_blank" rel="noopener" style="word-break:break-all">${esc(s.url)}</a></div><span class="cip">${esc({ ana: "ana sayfa", hakkinda: "hakkında", urunler: "ürünler", iletisim: "iletişim" }[s.tur] || s.tur)}</span></li>`).join("")}</ul></div>` : ""}
    ${(f.resimler || []).length ? `<div class="c-bolum"><h3>${ik("web")} Siteden çıkan görseller (${f.resimler.length})</h3><div class="gorsel-iz">${f.resimler.map(r => `<a href="${gorselUrl(f.anahtar, r.i)}" target="_blank" rel="noopener"><img src="${gorselUrl(f.anahtar, r.i, true)}" alt="${esc(r.alt || "")}" loading="lazy" onerror="this.parentNode.remove()"></a>`).join("")}</div></div>` : ""}
    ${w.gorsel_metin ? `<div class="c-bolum"><h3>${ik("belge")} Görsellerden okunan yazı (OCR)</h3><p class="kucuk" style="white-space:pre-line">${esc(w.gorsel_metin.slice(0, 600))}</p></div>` : ""}
    ${(w.pdfler || []).length ? `<div class="c-bolum"><h3>${ik("pdf")} Okunan PDF kataloglar</h3><ul class="liste">${w.pdfler.map(x => `<li><div class="govde"><a class="kucuk" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.ad)}</a></div><span class="cip">${fmt.sayi(x.kelime)} kelime${x.ocr ? ", OCR" : ""}</span></li>`).join("")}</ul></div>` : ""}
    ${(w.adimlar || []).length ? `<div class="c-bolum"><h3>${ik("is")} Okuma adımları</h3><ul class="liste">${w.adimlar.map(x => `<li><div class="govde"><b style="font-weight:600">${esc(x.adim || "")}</b> <span class="kucuk">${esc(x.sonuc || "")}</span></div></li>`).join("")}</ul></div>` : ""}
    <p class="kucuk" style="margin-top:14px">Kullanılan araçlar: ${esc((w.araclar || []).join(", "))}. Bot robots.txt'ye uyar; engel görürse geçmez.</p>`}
    ${internetBolum(f)}`;
  const oku = $("#w-oku", k); if (oku) oku.onclick = () => profilOku();
  const ia = $("#w-ara", k); if (ia) ia.onclick = async () => { ia.disabled = true; ia.innerHTML = '<span class="donen"></span> Aranıyor'; try { const d = await post("/api/panel/firma/yenile", { anahtar: f.anahtar, kapsam: "arama", zorla: 1 }); if (FIRMA?.anahtar === f.anahtar) { FIRMA = d; cekmeceCiz("web", true); } } catch (er) { tost(er.message, true); ia.disabled = false; ia.textContent = "İnternette ara"; } };
  const hd = $("#w-hak-dug", k); if (hd) hd.onclick = () => { $("#w-hak", k).classList.toggle("acik"); hd.textContent = $("#w-hak", k).classList.contains("acik") ? "Kısalt" : "Devamını göster"; };
  netBagla(k, f);
}
// İnternet ve LinkedIn: sonuçlardan biri ya da elle girilen bağlantı seçilir; kullanıcı bağlantıyı açıp bakar, doğruysa profili doldurur
const BAG_TUR = {
  linkedin: ["LinkedIn", "LinkedIn bağlantısı profile eklenir. LinkedIn bot kabul etmediği için sayfa okunmaz."],
  sosyal: ["Sosyal medya", "Hesap bağlantısı profile eklenir. Sosyal medya sayfaları okunmaz."],
  site: ["Firma sitesi", "Firmanın web sitesi olarak kaydedilir ve baştan okunur: telefon, e-posta, ürünler, sertifikalar. Bir dakika kadar sürebilir."],
  sayfa: ["Rehber ya da ilan sayfası", "Sayfa bir kez okunur; firmaya ait telefon, e-posta, adres ve tanıtım profile eklenir. Profildeki bilgi silinmez."],
};
const AG_AD = { linkedin: "LinkedIn", instagram: "Instagram", facebook: "Facebook", x: "X", youtube: "YouTube", tiktok: "TikTok" };
const kisaUrl = u => String(u || "").replace(/^https?:\/\/(www\.)?/i, "").replace(/\/$/, "");
function netEklenenler(f) {
  const s = f.secim || {}, l = [];
  if (s.site?.url) l.push(["Firma sitesi", s.site, s.site.kaynak ? "Rehber sayfasındaki bağlantıdan bulundu" : "Web sitesi olarak kaydedildi"]);
  if (s.linkedin?.url) l.push(["LinkedIn", s.linkedin, s.linkedin.baslik || ""]);
  Object.entries(s.sosyal || {}).forEach(([ad, x]) => { if (x?.url) l.push([AG_AD[ad] || ad, x, ""]); });
  (s.kaynaklar || []).forEach(x => l.push(["Sayfa", x, [x.telefonlar?.length ? "Telefon: " + x.telefonlar.join(", ") : "", x.epostalar?.length ? "E-posta: " + x.epostalar.join(", ") : "", x.adres ? "Adres: " + x.adres : ""].filter(Boolean).join("; ")]));
  return l;
}
function netEklenen(f) {
  const l = netEklenenler(f);
  if (!l.length) return "";
  return `<div class="net-eklenen" tabindex="-1"><h4>Profile eklenenler</h4><ul class="liste">${l.map(([ad, x, alt]) => `<li>
    <span class="cip yesil">${ik("tik")} ${esc(ad)}</span>
    <div class="govde"><a class="kucuk net-url" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener noreferrer">${esc(kisaUrl(x.url))}</a>
      <div class="kucuk">${alt ? esc(alt) + ". " : ""}${x.elle ? "Elle eklendi" : "Aramadan seçildi"}, ${esc(fmt.once(x.alindi))}.</div></div>
    <button type="button" class="dug kucuk hayalet" data-net-geri="${esc(x.url)}" aria-label="${esc(ad)} bağlantısını profilden kaldır">Kaldır</button></li>`).join("")}</ul></div>`;
}
function netKart(ikon, ad, url, tur, ic, profilde) {
  return `<button type="button" class="bilgi net-sec net-kart${profilde ? " profilde" : ""}" data-net-url="${esc(url)}" data-net-tur="${esc(tur)}" aria-expanded="false" aria-controls="w-onay">${ik(ikon)}<span class="net-kart-ic"><small>${esc(ad)}${profilde ? ", profilde" : ""}</small>${ic}</span></button>`;
}
function netSatir(x) {
  const t = BAG_TUR[x.tur] || BAG_TUR.sayfa;
  return `<li class="net-oge${x.profilde ? " profilde" : ""}"><button type="button" class="net-sec" data-net-url="${esc(x.url)}" data-net-tur="${esc(x.tur || "sayfa")}" aria-expanded="false" aria-controls="w-onay">
    <span class="net-ad">${esc(x.baslik || kisaUrl(x.url))}</span>
    <span class="kucuk net-alt">${esc(x.host || "")}${x.ozet ? ": " + esc(x.ozet.slice(0, 180)) : ""}</span>
    <span class="net-cipler"><span class="cip">${esc(t[0])}</span>${x.ilgili ? '<span class="cip yesil">ilgili</span>' : ""}${x.profilde ? `<span class="cip koyu">${ik("tik")} profilde</span>` : ""}</span>
  </button></li>`;
}
function internetBolum(f) {
  const n = f.internet, kg = n?.bilgi || {}, li = n?.linkedin;
  const dug = f.arama_hazir ? `<button class="dug kucuk" id="w-ara">${ik("ara")} ${n ? "Yeniden ara" : "İnternette ara"}</button>` : `<span class="kucuk">İnternet araması şu an kullanılamıyor.</span>`;
  const resmi = guvenliUrl(n?.resmi_site) ? netKart("web", "Resmî site", n.resmi_site, "site", `<span>${esc(kisaUrl(n.resmi_site))}</span><span class="kucuk">${esc(n.resmi_neden || "")}</span>`, n.resmi_profilde)
    : guvenliUrl(f.web) ? netKart("web", "Resmî site", f.web, "site", `<span>${esc(kisaUrl(f.web))}</span><span class="kucuk">Rehberde kayıtlı site; aramada çıkmadı</span>`, f.web_kaynak === "secim")
    : bilgi("web", "Resmî site", "<span>Bulunamadı</span>");
  return `<div class="c-bolum" id="w-net"><h3>${ik("ara")} İnternet ve LinkedIn</h3>
    <p class="kucuk">${n ? `${esc(n.motor || "")} ile “${esc(n.sorgu || "")}” arandı, ${esc(fmt.once(n.alindi))}. ` : "Firma adıyla henüz aranmadı. "}Doğru sonucu seç, bağlantıyı açıp bak; uyuyorsa profili bu bilgiyle doldur.</p>
    ${netEklenen(f)}
    ${n ? `<div class="bilgi-iz net-kartlar">${resmi}
      ${guvenliUrl(li?.url) ? netKart("kullanici", "LinkedIn şirket sayfası", li.url, "linkedin", `<span>${esc(li.baslik || kisaUrl(li.url))}</span><span class="kucuk">${esc((li.ozet || "").slice(0, 160))}</span>`, li.profilde) : bilgi("kullanici", "LinkedIn şirket sayfası", "<span>Bulunamadı</span>")}
      ${kg.ad ? bilgi("firma", "Google işletme kaydı", `<span>${esc([kg.ad, kg.tur, kg.adres, kg.telefon].filter(Boolean).join(", "))}</span>`) : ""}</div>` : ""}
    ${(n?.sonuclar || []).length ? `<ul class="liste net-liste">${n.sonuclar.slice(0, 6).map(netSatir).join("")}</ul>` : ""}
    <form class="net-elle" id="w-elle" novalidate>
      <label class="alan-g" for="w-elle-url">Bağlantıyı kendin ekle</label>
      <div class="net-elle-sat"><input class="g" id="w-elle-url" name="url" type="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://www.linkedin.com/company/firma-adi" aria-describedby="w-elle-ip"><button class="dug">Seç</button></div>
      <small class="kucuk" id="w-elle-ip">LinkedIn, Instagram, firmanın sitesi ya da firmanın geçtiği bir rehber, ilan veya haber sayfası.</small>
    </form>
    <div class="net-ara">${dug}</div></div>`;
}
function netKapat() {
  $("#w-onay")?.remove();
  $$("[data-net-url][aria-expanded=true]").forEach(b => { b.setAttribute("aria-expanded", "false"); b.classList.remove("secili"); });
}
function netOnay(f, x, kaynak) {
  netKapat();
  const url = guvenliUrl(x.url); if (!url) return;
  const tur = BAG_TUR[x.tur] ? x.tur : "sayfa", host = x.host || kisaUrl(url).split("/")[0];
  const secenekli = tur === "site" || tur === "sayfa";
  const satir = kaynak.closest("li.net-oge"), kartlar = kaynak.closest(".net-kartlar");
  const el = document.createElement(satir ? "li" : "div");   // panel seçilen satırın, kartların ya da formun hemen altında açılır
  el.className = "net-onay"; el.id = "w-onay";
  el.setAttribute("role", "group"); el.setAttribute("aria-label", "Seçilen bağlantı: " + host);
  el.innerHTML = `<div class="net-onay-bas"><b>${esc(host)}</b><span class="cip" id="w-onay-tur">${esc(BAG_TUR[tur][0])}</span></div>
    <span class="kucuk net-url">${esc(kisaUrl(url))}</span>
    ${secenekli ? `<fieldset class="net-tur"><legend>Bu bağlantı ne?</legend>
      <label><input type="radio" name="w-tur" value="site"${tur === "site" ? " checked" : ""}> Firmanın kendi sitesi</label>
      <label><input type="radio" name="w-tur" value="sayfa"${tur === "sayfa" ? " checked" : ""}> Rehber, ilan ya da haber sayfası</label></fieldset>` : ""}
    <p class="kucuk net-acik" id="w-onay-acik">${esc(BAG_TUR[tur][1])}</p>
    <div class="net-onay-dug">
      <a class="dug" id="w-ac" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${ik("dis")} Bağlantıyı aç</a>
      <button type="button" class="dug ana" id="w-doldur">${ik("tik")} Profili bu bilgiyle doldur</button>
      <button type="button" class="dug hayalet" id="w-vazgec">Vazgeç</button>
    </div>
    <div class="net-durum" id="w-onay-durum" role="status" aria-live="polite"></div>`;
  (satir || kartlar || kaynak).after(el);
  if (kaynak.matches("[data-net-url]")) { kaynak.setAttribute("aria-expanded", "true"); kaynak.classList.add("secili"); }
  const sec = { url, tur };
  $$("input[name=w-tur]", el).forEach(r => r.onchange = () => { sec.tur = r.value; $("#w-onay-tur", el).textContent = BAG_TUR[r.value][0]; $("#w-onay-acik", el).textContent = BAG_TUR[r.value][1]; });
  $("#w-vazgec", el).onclick = () => { netKapat(); (kaynak.matches("form") ? kaynak.url : kaynak).focus({ preventScroll: true }); };
  $("#w-doldur", el).onclick = e => netDoldur(f, sec, e.currentTarget);
  el.scrollIntoView({ block: "nearest", behavior: AZ_HAREKET ? "auto" : "smooth" });
  $("#w-ac", el).focus({ preventScroll: true });
}
async function netDoldur(f, sec, b) {
  const el = b.closest("#w-onay"), durum = $("#w-onay-durum", el), eski = b.innerHTML;
  b.disabled = true; b.innerHTML = '<span class="donen"></span> Dolduruluyor';
  $$("input[name=w-tur]", el).forEach(r => r.disabled = true);
  durum.className = "net-durum";
  durum.textContent = sec.tur === "site" ? "Site okunuyor; bir dakika kadar sürebilir." : sec.tur === "sayfa" ? "Sayfa okunuyor." : "Kaydediliyor.";
  try {
    const d = await post("/api/panel/firma/doldur", { anahtar: f.anahtar, url: sec.url, tur: sec.tur });
    if (FIRMA?.anahtar !== f.anahtar) return;
    tost(d.eklenen?.length ? `Profile eklendi: ${d.eklenen.join(", ")}.` : "Profil güncellendi.");
    firmaGuncelle(d);
    $(".net-eklenen")?.focus();
  } catch (er) {
    if (!b.isConnected) { tost(er.message, true); return; }
    b.disabled = false; b.innerHTML = eski;
    $$("input[name=w-tur]", el).forEach(r => r.disabled = false);
    durum.className = "net-durum hata"; durum.textContent = er.message;
  }
}
async function netGeri(f, b) {
  b.disabled = true;
  try {
    const d = await post("/api/panel/firma/doldur-geri", { anahtar: f.anahtar, url: b.dataset.netGeri });
    if (FIRMA?.anahtar !== f.anahtar) return;
    tost("Bağlantı profilden kaldırıldı.");
    firmaGuncelle(d);
  } catch (er) { tost(er.message, true); if (b.isConnected) b.disabled = false; }
}
function netHata(form, metin) {
  const inp = form.url; let h = $(".net-hata", form);
  if (!metin) { h?.remove(); inp.removeAttribute("aria-invalid"); inp.setAttribute("aria-describedby", "w-elle-ip"); return; }
  if (!h) { h = document.createElement("small"); h.className = "net-hata"; h.id = "w-elle-hata"; h.setAttribute("role", "alert"); form.append(h); }
  h.textContent = metin; inp.setAttribute("aria-invalid", "true"); inp.setAttribute("aria-describedby", "w-elle-hata w-elle-ip");
}
function netBagla(k, f) {
  const kutu = $("#w-net", k); if (!kutu) return;
  kutu.addEventListener("click", e => {
    const s = e.target.closest("[data-net-url]");
    if (s) { if (s.getAttribute("aria-expanded") === "true") netKapat(); else netOnay(f, { url: s.dataset.netUrl, tur: s.dataset.netTur }, s); return; }
    const g = e.target.closest("[data-net-geri]"); if (g) netGeri(f, g);
  });
  const form = $("#w-elle", kutu);
  form.onsubmit = async e => {
    e.preventDefault();
    const inp = form.url, b = $("button", form), deger = inp.value.trim();
    netHata(form, "");
    if (!deger) { netHata(form, "Önce bir bağlantı yapıştır."); inp.focus(); return; }
    b.disabled = true;
    try {
      const d = await api(`/api/panel/firma/baglanti?anahtar=${encodeURIComponent(f.anahtar)}&url=${encodeURIComponent(deger)}`);
      if (!form.isConnected) return;
      inp.value = d.url;
      netOnay(f, { url: d.url, tur: d.tur, host: d.host }, form);
    } catch (er) { if (form.isConnected) { netHata(form, er.message); inp.focus(); } }
    finally { b.disabled = false; }
  };
}
function netKaynakSatirlari(f) {
  return netEklenenler(f).map(([ad, x]) => `<li><span class="cip yesil">Panelden eklendi</span><div class="govde"><a class="kucuk" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener noreferrer" style="word-break:break-all">${esc(x.url)}</a><div class="kucuk">${esc(ad)}, ${x.elle ? "elle eklendi" : "aramadan seçildi"}, ${esc(fmt.once(x.alindi))}</div></div></li>`).join("");
}
async function profilOku() {
  const anahtar = FIRMA.anahtar, dug = $("#c-yenile"), alan = $("#w-adim");
  if (dug) { dug.disabled = true; dug.innerHTML = `<span class="donen"></span> Okunuyor`; }
  const ADIM = ["Künye sayfası okunuyor (küme sitesi ya da ostim.org.tr)", "Ürünler sayfasına bakılıyor", "Firma sitesinin robots.txt kuralları kontrol ediliyor", "Ana sayfa ve alt sayfalar Scrapling ile ayrıştırılıyor", "Ana metin (trafilatura) ve yapısal veri (extruct) çıkarılıyor"];
  if (alan) alan.innerHTML = `<ul class="adimlar">${ADIM.map((a, i) => `<li data-i="${i}" style="animation-delay:${i * 60}ms"><i></i><span>${a}</span></li>`).join("")}</ul>`;
  let n = 0;
  const sur = () => { $$("#w-adim li").forEach((li, i) => { li.className = i < n ? "tamam" : i === n ? "sur" : ""; }); };
  sur();
  const zam = setInterval(() => { if (n < ADIM.length - 1) { n++; sur(); } }, 1400);
  try {
    const d = await post("/api/panel/firma/yenile", { anahtar, kapsam: "hepsi" });
    clearInterval(zam); n = ADIM.length; sur();
    await bekle(350);
    if (!FIRMA || FIRMA.anahtar !== anahtar) return;
    FIRMA = d;
    const w = d.adimlar.find(a => a.tur === "web sitesi");
    tost(w && w.durum === "ok" ? "Profil güncellendi." : w && w.not ? "Künye okundu. Site: " + w.not : "Künye okundu.");
    cekmeceCiz("web");
  } catch (e) {
    clearInterval(zam);
    $$("#w-adim li").forEach((li, i) => { if (i === n) li.className = "hata"; });
    tost(e.message, true);
    if (dug) { dug.disabled = false; dug.innerHTML = `${ik("yenile")} Profili şimdi oku`; }
  }
}
async function sekmeRadar(k, f) {
  k.innerHTML = `<h3 style="margin:0 0 8px;font-size:16px">Konkordato ve iflas ilanları</h3>
    ${f.risk.length ? `<ul class="liste">${f.risk.map((r, i) => `<li class="tik gir" style="--i:${i}" data-ilan="${esc(r.url)}" data-baslik="${esc(r.baslik)}"><span class="cip ${r.kategori === "iflas" ? "kirmizi" : "amber"}">${esc(TUR_AD[r.kategori] || "İlan")}</span><div class="govde"><div class="ad">${esc(r.tur || r.baslik)}</div><div class="kucuk">${esc(fmt.gun(r.tarih))}${r.il ? ", " + esc(r.il) : ""}</div></div>${ik("ok")}</li>`).join("")}</ul>`
      : bosDurum("Radarda bu firmaya ait ilan yok.", "Radar konkordato.web.tr'den 6 saatte bir yeni ilan alıyor.")}
    <div class="c-bolum"><h3>${ik("ara")} konkordato.web.tr şirket sorgusu</h3><div id="c-risk">${isk(2)}</div></div>`;
  try {
    const r = await api("/api/panel/firma/risk?anahtar=" + encodeURIComponent(f.anahtar));
    const kutu = $("#c-risk", k); if (!kutu) return;
    if (r.hata) { kutu.innerHTML = `<div class="uyari amber">${ik("uyari")}<span>${esc(r.hata)}</span></div>`; return; }
    kutu.innerHTML = (r.uyari ? `<div class="uyari amber" style="margin-bottom:8px">${ik("uyari")}<span>${esc(r.uyari)}</span></div>` : "") +
      (r.sonuclar.length ? `<ul class="liste">${r.sonuclar.map(s => `<li><span class="cip ${s.eslesme ? "kirmizi" : ""}">${s.eslesme ? "eşleşme" : "benzer ad"}</span><div class="govde"><div class="ad" style="white-space:normal">${esc(s.unvan)}</div><div class="kucuk">${esc(s.il || "")}${s.sektor ? ", " + esc(s.sektor) : ""}. ${s.ilan_sayisi} ilan, son ${esc(fmt.gun(s.son_ilan))}</div></div>${guvenliUrl(s.url) ? `<a class="dug kucuk hayalet" href="${esc(s.url)}" target="_blank" rel="noopener">${ik("dis")}</a>` : ""}</li>`).join("")}</ul>`
        : `<p class="kucuk">Bu adla kayıtlı konkordato ya da iflas dosyası bulunamadı.</p>`) +
      `<p class="kucuk" style="margin-top:8px">Sorgu ${esc(fmt.once(r.alindi))} yapıldı${r.onbellek ? " (24 saat saklanır)" : ""}.</p>`;
  } catch (e) { const kutu = $("#c-risk", k); if (kutu) kutu.innerHTML = `<p class="kucuk">${esc(e.message)}</p>`; }
}
function istSatir(x, ek = "") {
  return `<li class="tik gir" style="--i:0;align-items:flex-start"><span class="cip ${x.aktif ? "yesil" : ""}">${x.aktif ? "açık" : "kapandı"}</span>
    <div class="govde">${ek}<a class="ad" style="white-space:normal" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.baslik)}</a>
    <div class="kucuk">${[x.meslek, x.calisma, x.yer].filter(Boolean).map(esc).join(" · ")}</div>
    <div class="kucuk">Yayın ${esc(fmt.gun(x.yayin))}${x.son_basvuru ? ` · son başvuru ${esc(fmt.gun(x.son_basvuru))}` : ""}</div>
    ${x.aciklama || x.firma_tanitim || x.firma_adres ? `<details class="ist-detay" style="margin-top:6px"><summary class="kucuk" style="cursor:pointer;font-weight:600">İlan ve firma bilgisi</summary>
      ${x.firma || x.firma_gizli ? `<div class="kucuk" style="margin-top:6px;line-height:1.55"><b>${esc(x.firma || "Firma adını gizlemiş")}</b>${x.alim ? ` · ${esc(x.alim)} kişi alınacak` : ""}${x.firma_adres ? `<br>${esc(x.firma_adres)}` : ""}${x.firma_tanitim ? `<br>${esc(x.firma_tanitim)}` : ""}${x.firma_tel ? `<br>${esc(x.firma_tel)}` : ""}${x.firma_web ? `<br><a href="${esc(guvenliUrl(x.firma_web))}" target="_blank" rel="noopener">${esc(x.firma_web)}</a>` : ""}${x.firma_url ? `<br><a href="${esc(guvenliUrl(x.firma_url))}" target="_blank" rel="noopener">Firmanın istihdam sayfası</a>` : ""}
        ${ek && x.firma && !x.firma_tanitim && !x.firma_web ? `<br><span>Bu firmanın tanıtımı kayıtlarda yok.</span> <button type="button" class="dug kucuk" data-ilan-firma="${esc(x.firma)}">${ik("ara")} İnternette ara</button><span class="ilan-firma-son"></span>` : ""}</div>` : ""}
      ${x.aciklama ? `<div class="kucuk" style="white-space:pre-line;max-height:300px;overflow:auto;line-height:1.55;margin-top:8px">${esc(x.aciklama)}</div>` : ""}</details>` : ""}
    <div class="c-eylem" style="margin-top:6px"><button class="dug kucuk" data-cv="istihdam" data-url="${esc(x.url)}">${ik("belge")} CV kontrol et</button>${BEN.admin ? `<button class="dug kucuk" data-cv-oner="${esc(x.url)}" data-ad="${esc(x.baslik)}">${ik("arti")} Havuzdan CV öner</button>` : ""}</div>
    <div class="cv-kutu" hidden></div></div></li>`;
}
function ilanEylemBagla(k) {
  k.addEventListener("click", async ev => {
    const fb = ev.target.closest("[data-ilan-firma]");
    if (fb) {
      const son = fb.parentElement.querySelector(".ilan-firma-son");
      fb.disabled = true; son.textContent = " Aranıyor…";
      try {
        const d = await api("/api/panel/ilan-firma-ara?ad=" + encodeURIComponent(fb.dataset.ilanFirma));
        const bag = (u, ad) => guvenliUrl(u) ? `<a href="${esc(guvenliUrl(u))}" target="_blank" rel="noopener">${esc(ad)}</a>` : "";
        son.innerHTML = "<br>" + ([d.aciklama && esc(d.aciklama), d.adres && esc(d.adres), d.telefon && esc(d.telefon), d.site && "Site: " + bag(d.site, d.site), d.linkedin && bag(d.linkedin, "LinkedIn şirket sayfası")].filter(Boolean).join("<br>")
          || (d.sonuclar.length ? "Kesin eşleşme yok. Yakın sonuçlar:<br>" + d.sonuclar.map(x => bag(x.url, x.baslik)).join("<br>") : "İnternette de bir şey bulunamadı."));
        fb.remove();
      } catch (e) { son.textContent = " " + e.message; fb.disabled = false; }
      return;
    }
    const db = ev.target.closest("[data-li-detay]");
    if (db) {
      const kutu = db.closest(".govde").querySelector(".li-detay");
      if (!kutu.hidden) { kutu.hidden = true; return; }
      kutu.hidden = false; kutu.innerHTML = isk(3);
      try {
        const d = await api("/api/panel/linkedin/ilan?url=" + encodeURIComponent(db.dataset.liDetay));
        kutu.innerHTML = d.hata ? `<p class="kucuk">${esc(d.hata)}</p>` : `<div class="kucuk" style="margin:8px 0 4px">${[d.firma, d.yer].filter(Boolean).map(esc).join(" · ")}</div>
          ${d.kriterler?.length ? `<div class="cipler" style="margin-bottom:6px">${d.kriterler.map(c => `<span class="cip">${esc(c.ad)}: <b>${esc(c.deger)}</b></span>`).join("")}</div>` : ""}
          <div class="kucuk" style="white-space:pre-line;max-height:260px;overflow:auto;line-height:1.55">${esc(d.aciklama)}</div>`;
      } catch (e) { kutu.innerHTML = `<p class="kucuk">${esc(e.message)}</p>`; }
      return;
    }
    const cb = ev.target.closest("[data-cv]");
    if (cb) {
      const kutu = cb.closest(".govde").querySelector(".cv-kutu");
      if (!kutu.hidden) { kutu.hidden = true; return; }
      kutu.hidden = false;
      const li_ = cb.dataset.cv === "linkedin";
      kutu.innerHTML = `<div class="cv-form" style="margin-top:8px;padding:10px;border:1px solid var(--cizgi, #ddd);border-radius:10px">
        <label class="kucuk" style="display:block;margin-bottom:6px">Adayın CV'si (PDF, Word, resim) — dosya kaydedilmez, yalnız bu kontrol için okunur.</label>
        <input type="file" accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.txt" class="cv-dosya">
        ${li_ ? `<label class="kucuk" style="display:block;margin:8px 0 4px">İlan metni (isteğe bağlı; LinkedIn detayı gelmezse buraya yapıştırın)</label><textarea class="cv-ilan" rows="3" style="width:100%"></textarea>` : ""}
        <div class="c-eylem" style="margin-top:8px"><button class="dug ana cv-git">${ik("ai")} Kontrol et</button></div><div class="cv-sonuc"></div></div>`;
      $(".cv-git", kutu).onclick = async () => {
        const dosya = $(".cv-dosya", kutu).files[0], sonucK = $(".cv-sonuc", kutu), dug = $(".cv-git", kutu);
        if (!dosya) { tost("Önce CV dosyasını seçin.", true); return; }
        const fd = new FormData(); fd.append("kaynak", cb.dataset.cv); fd.append("url", cb.dataset.url); fd.append("dosya", dosya);
        const ta = $(".cv-ilan", kutu); if (ta) fd.append("ilan_metin", ta.value);
        dug.disabled = true; dug.innerHTML = '<span class="donen"></span> İnceleniyor';
        try {
          const r = await post("/api/panel/cv-kontrol", fd);
          const renk = r.karar === "uygun" ? "yesil" : r.karar === "kısmen uygun" ? "amber" : "kirmizi";
          const lst = (bas, l) => l.length ? `<div class="kucuk" style="margin:8px 0 2px;font-weight:700">${bas}</div><ul class="kucuk" style="margin:0;padding-left:18px;line-height:1.6">${l.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
          sonucK.innerHTML = `<div style="margin-top:10px"><span class="cip ${renk}">${esc(r.karar)}</span> <b>${r.puan}/100</b>
            <p class="kucuk" style="margin:6px 0 0;line-height:1.6">${esc(r.ozet)}</p>${lst("Güçlü yanlar", r.guclu)}${lst("Eksikler", r.eksik)}${lst("Öneriler", r.oneriler)}</div>`;
        } catch (e) { sonucK.innerHTML = `<p class="kucuk" style="margin-top:8px">${esc(e.message)}</p>`; }
        dug.disabled = false; dug.innerHTML = `${ik("ai")} Kontrol et`;
      };
    }
  });
}
// İlanlar ve ekip: OSTİM İstihdam ilanları (günlük çekim) + LinkedIn (arama motorundaki herkese açık sonuçlar)
async function sekmeKariyer(k, f) {
  k.innerHTML = `<h3 style="margin:0 0 8px;font-size:16px">OSTİM İstihdam ilanları</h3><div id="k-ist">${isk(3)}</div>
    <div class="c-bolum"><h3>${ik("is")} LinkedIn ilanları</h3><div id="k-li-ilan">${isk(2)}</div></div>
    <div class="c-bolum"><h3>${ik("kullanici")} LinkedIn'deki ekip</h3><div id="k-li-ekip">${isk(3)}</div></div>`;
  const satir = x => istSatir(x);
  api("/api/panel/firma/istihdam?anahtar=" + encodeURIComponent(f.anahtar)).then(d => {
    const kutu = $("#k-ist", k); if (!kutu) return;
    const yer = d.firma_adres ? `<div class="kucuk" style="margin-bottom:8px">${d.ostim_adres ? '<span class="cip koyu">OSTİM adresi</span>' : '<span class="cip amber">OSTİM dışı adres</span>'} ${esc(d.firma_adres)}</div>` : "";
    kutu.innerHTML = d.toplam ? `${yer}${d.firma_tanitim ? `<p class="kucuk" style="margin:0 0 8px">${esc(d.firma_tanitim)}</p>` : ""}<p class="kucuk" style="margin:0 0 8px">${d.aktif} açık, ${d.toplam - d.aktif} kapanmış ilan.${d.firma_url ? ` <a href="${esc(guvenliUrl(d.firma_url))}" target="_blank" rel="noopener">Firmanın istihdam sayfası</a>` : ""}</p>
      <ul class="liste">${d.ilanlar.map(satir).join("")}</ul>`
      : bosDurum("OSTİM İstihdam'da bu firmanın ilanı yok.", d.alindi ? ` İlanlar günde bir yenileniyor, son çekim ${fmt.once(d.alindi)}.` : " İlanlar henüz çekilmedi.");
  }).catch(e => { const kutu = $("#k-ist", k); if (kutu) kutu.innerHTML = `<p class="kucuk">${esc(e.message)}</p>`; });
  const li = async (yenile = 0) => {
    const ki = $("#k-li-ilan", k), ke = $("#k-li-ekip", k); if (!ki) return;
    if (yenile) { ki.innerHTML = isk(2); ke.innerHTML = isk(3); }
    try {
      const d = await api("/api/panel/firma/linkedin?" + qs({ anahtar: f.anahtar, yenile }));
      if (!$("#k-li-ilan", k)) return;
      ki.innerHTML = (d.ilanlar.length ? `<ul class="liste">${d.ilanlar.map(x => `<li class="tik" style="align-items:flex-start"><span class="cip mavi">LinkedIn</span><div class="govde"><a class="ad" style="white-space:normal" href="${esc(guvenliUrl(x.url))}" target="_blank" rel="noopener">${esc(x.baslik)}</a>${x.ozet ? `<div class="kucuk">${esc(x.ozet.slice(0, 160))}</div>` : ""}
          <div class="c-eylem" style="margin-top:6px"><button class="dug kucuk" data-li-detay="${esc(x.url)}">${ik("belge")} Detay</button><button class="dug kucuk" data-cv="linkedin" data-url="${esc(x.url)}">${ik("belge")} CV kontrol et</button></div>
          <div class="li-detay" hidden></div><div class="cv-kutu" hidden></div></div></li>`).join("")}</ul>`
        : `<p class="kucuk">Arama motorlarında bu firmanın LinkedIn ilanı görünmüyor.</p>`) +
        `<p class="kucuk" style="margin-top:6px"><a href="${esc(guvenliUrl(d.ilan_ara_url))}" target="_blank" rel="noopener">${ik("dis")} LinkedIn'de ilanlarını ara</a></p>`;
      const e = d.ekip, cipler = (l) => l.map(x => `<span class="cip">${esc(x.ad)} <b>${x.n}</b></span>`).join("");
      ke.innerHTML = (e.profil ? `<p class="kucuk" style="margin:0 0 8px">Arama motorlarında bu firmayı anan <b>${e.profil}</b> herkese açık LinkedIn profili bulundu. İsimler gösterilmez, yalnız dağılım.</p>
          ${e.okullar.length ? `<div class="kucuk" style="margin:0 0 4px">Okullar</div><div class="cipler" style="margin-bottom:10px">${cipler(e.okullar)}</div>` : ""}
          ${e.alanlar.length ? `<div class="kucuk" style="margin:0 0 4px">Alanlar</div><div class="cipler" style="margin-bottom:10px">${cipler(e.alanlar)}</div>` : ""}`
        : `<p class="kucuk">Arama motorlarında bu firmayı anan herkese açık LinkedIn profili bulunamadı.</p>`) +
        `<div class="c-eylem" style="margin-top:6px"><a class="dug kucuk" href="${esc(guvenliUrl(d.calisanlar_url))}" target="_blank" rel="noopener">${ik("dis")} Çalışanları LinkedIn'de gör</a>
          ${d.sirket_url ? `<a class="dug kucuk" href="${esc(guvenliUrl(d.sirket_url))}" target="_blank" rel="noopener">${ik("web")} Şirket sayfası</a>` : ""}
          <button class="dug kucuk" id="k-li-yenile">${ik("yenile")} Yeniden ara</button></div>
        <p class="kucuk" style="margin-top:6px">LinkedIn araması ${esc(fmt.once(d.alindi))} yapıldı${d.onbellek ? " (7 gün saklanır)" : ""}.</p>`;
      const yb = $("#k-li-yenile", k); if (yb) yb.onclick = () => li(1);
    } catch (err) { if (ki) ki.innerHTML = `<p class="kucuk">${esc(err.message)}</p>`; if (ke) ke.innerHTML = ""; }
  };
  li();
  ilanEylemBagla(k);
}
function sekmeKaynak(k, f) {
  const det = Object.fromEntries(f.detaylar.map(d => [d.url, d]));
  k.innerHTML = `<h3 style="margin:0 0 4px;font-size:16px">Bu bilgiler nereden geliyor?</h3><p class="kucuk" style="margin:0 0 12px">Aynı firma farklı sitelerde farklı yazılmış olabilir. Ad karşılaştırması ilk iki anlamlı kelimeye göre yapılır (“${esc(f.anahtar)}”).</p>
    <ul class="liste">${f.kaynaklar.map(s => { const d = det[s.url]; return `<li><span class="cip ${s.tur === "kume" ? "koyu" : ""}">${s.tur === "kume" ? esc(kumeAd(s.kume)) + " kümesi" : "OSTİM rehberi"}</span><div class="govde"><a class="kucuk" href="${esc(guvenliUrl(s.url))}" target="_blank" rel="noopener" style="word-break:break-all">${esc(s.url)}</a><div class="kucuk">${d ? `Künye ${d.durum === "ok" ? "okundu" : "alınamadı (" + esc(d.durum) + ")"}, ${esc(fmt.once(d.alindi))}` : "Künye henüz okunmadı"}</div></div></li>`; }).join("")}
    ${f.web_profil ? `<li><span class="cip mavi">Firma sitesi</span><div class="govde"><a class="kucuk" href="${esc(guvenliUrl(f.web_profil.site))}" target="_blank" rel="noopener">${esc(f.web_profil.site)}</a><div class="kucuk">${esc((WEB_DURUM[f.web_profil.durum] || [0, f.web_profil.durum])[1])}, ${esc(fmt.once(f.web_profil.alindi))}</div></div></li>` : ""}
    ${netKaynakSatirlari(f)}
    ${f.risk.length ? `<li><span class="cip kirmizi">konkordato.web.tr</span><div class="govde"><div class="kucuk">${f.risk.length} ilan eşleşti</div></div></li>` : ""}</ul>`;
}
function cekmeceKapat() {
  const c = $("#cekmece"); if (c.hidden) return;
  c.classList.add("kapaniyor"); c.classList.remove("acik"); $("#cekmece-perde").classList.remove("acik");
  setTimeout(() => { c.hidden = true; c.innerHTML = ""; FIRMA = null; }, 270);
  if (ONCEKI_ODAK && ONCEKI_ODAK.focus) ONCEKI_ODAK.focus({ preventScroll: true });
}

// ---------------- ilan penceresi ----------------
const modal = $("#modal");
function modalAc(baslik, alt, govde) { $("#m-baslik").textContent = baslik; $("#m-alt").textContent = alt; $("#m-govde").innerHTML = govde; if (!modal.open) modal.showModal(); $("#m-govde").scrollTop = 0; }
modal.addEventListener("click", e => { if (e.target === modal || e.target.closest("[data-kapat]")) modal.close(); });
async function ilanAc(url, baslik) {
  modalAc(baslik || "İlan", "", isk(6));
  try {
    const d = await api("/api/panel/ilan?url=" + encodeURIComponent(url));
    $("#m-alt").textContent = [d.ilan_turu, d.ilan_tarihi].filter(Boolean).join(", ");
    const bilgiler = [["Güncel aşama", d.asama ? `<span class="cip kirmizi">${esc(d.asama)}</span>` : "–"], ["Konum ve sektör", esc(d.konum) || "–"], ["Mahkeme", esc(d.mahkeme) || "–"], ["Şirketin ilan sayısı", d.ilan_sayisi || 1]];
    const dg = (d.degerlendirme || []).map(b => b.tip === "baslik" ? `<h3>${esc(b.metin)}</h3>` : `<p>${esc(b.metin)}</p>`).join("");
    const cz = (d.cizelge || []).map(c => `<li class="${c.bu ? "bu" : ""}"><b>${esc(fmt.gun(c.tarih))}</b>, ${c.bu ? esc(c.tur) + ' <span class="kucuk">(bu ilan)</span>' : `<a href="#" data-ilan-ic="${esc(c.url)}">${esc(c.tur)}</a>`}<div class="kucuk">${esc(c.meta)}</div></li>`).join("");
    $("#m-govde").innerHTML = `<dl class="m-bilgi">${bilgiler.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
      <div id="m-etki">${isk(2)}</div>
      ${d.ozet ? `<p>${esc(d.ozet)}</p>` : ""}
      ${cz ? `<h3>Şirketin süreç çizelgesi</h3><ol class="cizelge">${cz}</ol>` : ""}
      ${dg ? `<h3>Değerlendirme</h3>${dg}` : ""}
      <div class="m-linkler">${guvenliUrl(d.resmi_url) ? `<a class="dug ana" href="${esc(d.resmi_url)}" target="_blank" rel="noopener">Resmî ilan (ilan.gov.tr)</a>` : ""}<a class="dug" href="${esc(guvenliUrl(d.url))}" target="_blank" rel="noopener">konkordato.web.tr'de aç</a>${guvenliUrl(d.sirket_url) ? `<a class="dug" href="${esc(d.sirket_url)}" target="_blank" rel="noopener">Şirket dosyası</a>` : ""}</div>
      <p class="kucuk" style="margin-top:16px">Kaynak: konkordato.web.tr (ilan.gov.tr kaynaklı). Değerlendirme metni hukuki tavsiye değildir.</p>`;
    $$("[data-ilan-ic]", $("#m-govde")).forEach(a => a.onclick = ev => { ev.preventDefault(); ilanAc(a.dataset.ilanIc, baslik); });
    try {
      const e = await api("/api/panel/etki?ilan=" + encodeURIComponent(url));
      const kutu = $("#m-etki"); if (!kutu) return;
      kutu.innerHTML = e.eslesme ? `<div class="uyari" style="align-items:center;justify-content:space-between;flex-wrap:wrap">${logoK(e.eslesme)}<span style="flex:1">Bu firma bizde var: <b>${esc(e.eslesme.ad)}</b>${e.eslesme.kumeler.length ? ` (${esc(e.eslesme.kumeler.map(kumeAd).join(", "))} kümesi)` : ""}. Düşerse önceki halkada ${fmt.sayi(e.once_sayi)}, sonraki halkada ${fmt.sayi(e.sonra_sayi)} firma etkilenebilir; ${fmt.sayi(e.yerine_sayi)} firma yerine geçebilir.</span><button class="dug kucuk ana" data-firma="${esc(e.eslesme.anahtar)}" data-sekme="zincir" data-modal-kapat>Zincir etkisini aç</button><button class="dug kucuk" data-firma="${esc(e.eslesme.anahtar)}" data-modal-kapat>Firmayı aç</button></div>`
        : `<div class="uyari mavi" style="align-items:center;flex-wrap:wrap">${ik("ara")}<span style="flex:1">Bu firma OSTİM kümelerinde ya da rehberinde yok. İnternette ve LinkedIn şirket sayfalarında arayabilirim.</span><button class="dug kucuk ana" id="m-ara">İnternette ve LinkedIn'de bul</button></div><div id="m-ara-sonuc"></div>`;
      const ma = $("#m-ara"); if (ma) ma.onclick = async () => { ma.disabled = true; ma.innerHTML = '<span class="donen"></span> Aranıyor'; const ks = $("#m-ara-sonuc");
        try { const n = await post("/api/panel/ilan/ara", { url }); ks.innerHTML = internetBolum({ internet: n, arama_hazir: false }).replace(/<span class="kucuk">Arama anahtarı yok[^<]*<\/span>/, ""); ma.remove(); }
        catch (er) { ks.innerHTML = `<p class="mesaj hata">${esc(er.message)}</p>`; ma.disabled = false; ma.textContent = "Tekrar dene"; } };
    } catch { const kutu = $("#m-etki"); if (kutu) kutu.innerHTML = ""; }
  } catch (err) {
    $("#m-govde").innerHTML = bosDurum(err.message) + `<div class="m-linkler"><a class="dug" href="${esc(guvenliUrl(url))}" target="_blank" rel="noopener">Sitede aç</a></div>`;
  }
}

async function haberAc(url) {
  modalAc("Haber", "", isk(6));
  try {
    const h = await api("/api/panel/haber?url=" + encodeURIComponent(url));
    $("#m-baslik").textContent = h.baslik; $("#m-alt").textContent = `${fmt.gun(h.tarih)}, ${h.kaynak_ad}`;
    $("#m-govde").innerHTML = `${guvenliUrl(h.gorsel) ? `<img class="haber-gorsel" src="${esc(h.gorsel)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}
      ${h.metin ? h.metin.split(/\n+/).filter(Boolean).map(x => `<p>${esc(x)}</p>`).join("") : `<p class="kucuk">${esc(h.hata || "Metin alınamadı.")}</p>`}
      ${h.firmalar.length ? `<h3>Haberde geçen firmalar</h3><div class="cipler">${h.firmalar.map(f => `<button class="cip mavi" data-firma="${esc(f.anahtar)}" data-modal-kapat>${esc(f.ad)}</button>`).join("")}</div>` : ""}
      <div class="m-linkler"><a class="dug" href="${esc(guvenliUrl(h.url))}" target="_blank" rel="noopener">${ik("dis")} Kaynağında oku</a></div>`;
  } catch (e) { $("#m-govde").innerHTML = bosDurum(e.message) + `<div class="m-linkler"><a class="dug" href="${esc(guvenliUrl(url))}" target="_blank" rel="noopener">Kaynağında aç</a></div>`; }
}

// ---------------- WhatsApp ----------------
GORUNUM.whatsapp = async sec => {
  sec.innerHTML = `<div class="bas"><div><h1>WhatsApp</h1><p>OSTIMAI, WhatsApp'a bağlı cihaz olarak eklenir (AkademikIz'deki gibi QR ile). Yalnız "Kendine mesaj" sohbetini dinler; @OSTIMAI ile başlayan mesaja cevap verir.</p></div></div>
  <div class="izgara i-21"><div class="kart"><div class="kart-bas"><h2>Bağlantı</h2><span id="wa-d" class="durum"></span></div><div id="wa-g">${isk(3)}</div></div>
    <div class="kart"><h2>Nasıl bağlanır?</h2><ol class="wa-adim"><li>Bağla'ya bas, QR kod çıksın.</li><li>Telefonda WhatsApp, Ayarlar, Bağlı cihazlar, Cihaz bağla. QR'ı okut.</li><li>"Kendine mesaj" sohbetine <b>@OSTIMAI merhaba</b> yaz.</li></ol>
      <p class="kucuk" style="margin-top:10px">Örnekler: <b>@OSTIMAI yazılım yapan firmalar</b> (20'şer listeler, <b>@OSTIMAI devam</b> ile sonrakiler), <b>@OSTIMAI Arca Yazılım</b> (firma adıyla rapor, PDF ve konum), <b>@OSTIMAI 3</b> (listedeki 3. firma), <b>@OSTIMAI bülten</b>.</p>
      <form id="wa-h" class="form-iz" style="margin-top:12px"><label class="alan-g">Hitap<input class="g" name="hitap" placeholder="Orhan başkanım" maxlength="60"></label><div><button class="dug kucuk">Kaydet</button></div></form></div></div>
  <div class="izgara bosluk">
    <div class="kart"><h2>Son mesajlar</h2><p class="kart-alt">WhatsApp'tan gelen ve giden son mesajlar.</p><ul class="liste" id="wa-k"></ul></div></div>`;
  let zam = null;
  const ciz = d => {
    const ad = { off: ["", "Bağlı değil"], connecting: ["amber canli", "Bağlanıyor"], qr: ["amber canli", "QR bekleniyor"], ready: ["yesil", "Bağlı"], error: ["kirmizi", "Hata"] }[d.state] || ["", d.state];
    const el = $("#wa-d", sec); if (!el) return; el.className = "durum " + ad[0]; el.textContent = ad[1];
    $("#wa-g", sec).innerHTML = !d.available ? `<div class="uyari">${ik("uyari")}<span>WhatsApp bileşeni kurulu değil: ${esc(d.why)}</span></div>`
      : d.state === "ready" ? `<div class="wa-bagli">${ik("wa")}<div><b>${esc(d.phone || "Bağlı")}</b><p class="kucuk">Kendine mesaj sohbetine @OSTIMAI yazınca cevap gelir.</p></div></div><button class="dug" id="wa-c">${ik("cikis")} Bağlantıyı kes</button>`
      : d.state === "qr" && d.qr ? `<div class="wa-qr"><img src="${esc(d.qr)}" alt="WhatsApp QR kodu"></div><p class="kucuk">QR 60 saniyede bir yenilenir. Telefondan okut.</p>`
      : d.state === "connecting" ? `<p><span class="donen"></span> Bağlanıyor…</p>`
      : `${d.error ? `<div class="uyari" style="margin-bottom:10px">${ik("uyari")}<span>${esc(d.error)}</span></div>` : ""}<p class="kucuk">${d.paired ? "Daha önce eşleşmiş; Bağla deyince QR'sız bağlanır." : "Henüz eşleşmedi."}</p><button class="dug ana" id="wa-b">${ik("wa")} Bağla</button>`;
    const f = $("#wa-h", sec); if (document.activeElement !== f.hitap) f.hitap.value = d.hitap || "";
    $("#wa-k", sec).innerHTML = (d.kayit || []).slice().reverse().map(m => `<li><span class="cip ${m.yon === "gelen" ? "" : "koyu"}">${m.yon === "gelen" ? "Gelen" : "Giden"}</span><div class="govde"><div class="kucuk">${esc(new Date(m.zaman * 1000).toLocaleString("tr-TR"))}</div><div style="white-space:pre-line;font-size:13.5px">${esc(m.metin.slice(0, 300))}</div></div></li>`).join("") || `<li>${bosDurum("Henüz mesaj yok.")}</li>`;
    const b = $("#wa-b", sec); if (b) b.onclick = async () => { b.disabled = true; try { ciz(await post("/api/panel/whatsapp/bagla")); } catch (e) { tost(e.message, true); } yokla(); };
    const c = $("#wa-c", sec); if (c) c.onclick = async () => { if (!confirm("WhatsApp bağlantısı kesilsin mi? Tekrar bağlamak için QR okutman gerekir.")) return; try { ciz(await post("/api/panel/whatsapp/cikis")); } catch (e) { tost(e.message, true); } };
    clearTimeout(zam); zam = setTimeout(yokla, ["connecting", "qr"].includes(d.state) ? 2500 : 10000);
  };
  const yokla = async () => { if (!$("#wa-g", sec)) return; try { ciz(await api("/api/panel/whatsapp")); } catch {} };
  $("#wa-h", sec).onsubmit = async e => { e.preventDefault(); try { ciz(await post("/api/panel/whatsapp/ayar", { hitap: e.target.hitap.value })); tost("Hitap kaydedildi."); } catch (er) { tost(er.message, true); } };
  await yokla();
  return () => clearTimeout(zam);
};

// ---------------- komut paleti ----------------
const palet = $("#palet"), paletQ = $("#palet-q"), paletSonuc = $("#palet-sonuc");
let PALET_OGE = [], PALET_SECILI = 0, PALET_ZAM = null, PALET_SIRA = 0;
const KOMUTLAR = () => [
  { ad: "Radarı şimdi çalıştır", alt: "konkordato.web.tr'den yeni ilanları al", i: "oynat", admin: true, fn: () => isCalistir("radar") },
  { ad: "Firma rehberini güncelle", alt: "ostim.org.tr sektör sayfaları", i: "yenile", admin: true, fn: () => isCalistir("rehber") },
  { ad: "Firma künyelerini şimdi oku", alt: "Sıradaki 200 firma", i: "belge", admin: true, fn: () => isCalistir("kunye") },
  { ad: "Firma sitelerini şimdi oku", alt: "Sıradaki 40 site", i: "web", admin: true, fn: () => isCalistir("web") },
  { ad: "Haberleri güncelle", alt: "OSTİM ve küme siteleri", i: "haber", admin: true, fn: () => isCalistir("haberler") },
  { ad: "Kullanıcı ekle", alt: "Kullanıcılar", i: "kullanici", admin: true, fn: () => { location.hash = "#kullanicilar?yeni=1"; } },
  { ad: "Temayı değiştir", alt: "Açık ve koyu arasında", i: "tema", fn: () => temaAyarla(document.documentElement.dataset.tema === "koyu" ? "acik" : "koyu") },
  { ad: "Menüyü daralt ya da genişlet", alt: "Kenar menüsü", i: "ok", fn: () => daraltAyarla(!$("#kabuk").classList.contains("dar")) },
  { ad: "Çıkış yap", alt: "Oturumu kapat", i: "cikis", fn: cikis },
].filter(k => !k.admin || BEN?.admin);
function vurgula(metin, q) {
  if (!q) return esc(metin);
  const i = kucuk(metin).indexOf(kucuk(q));
  return i < 0 ? esc(metin) : esc(metin.slice(0, i)) + "<mark>" + esc(metin.slice(i, i + q.length)) + "</mark>" + esc(metin.slice(i + q.length));
}
function paletAc(ilk = "") {
  palet.hidden = false; paletQ.value = ilk; PALET_SECILI = 0; paletAra(); setTimeout(() => paletQ.focus(), 10);
}
function paletKapat() { palet.hidden = true; }
function paletCiz(gruplar, q) {
  PALET_OGE = [];
  paletSonuc.innerHTML = gruplar.filter(g => g.l.length).map(g => `<div class="p-grup">${esc(g.ad)}</div>` + g.l.map(o => { PALET_OGE.push(o); const n = PALET_OGE.length - 1;
    return `<button class="p-oge${n === PALET_SECILI ? " aktif" : ""}" role="option" data-n="${n}">${ik(o.i)}<span class="govde"><b>${vurgula(o.ad, q)}</b>${o.alt ? `<small>${esc(o.alt)}</small>` : ""}</span>${o.sag || ""}</button>`; }).join("")).join("")
    || `<div class="bos"><b>Sonuç yok.</b>Başka bir kelimeyle dene.</div>`;
}
function paletAra() {
  const q = paletQ.value.trim(), kq = kucuk(q);
  const sayfalar = MENU.filter(m => m.v && (!m.admin || BEN?.admin) && (!kq || kucuk(m.ad + " " + (m.acik || "")).includes(kq))).map(m => ({ ad: m.ad, alt: m.acik, i: m.i, fn: () => { location.hash = "#" + m.v; } }));
  const komutlar = KOMUTLAR().filter(k => !kq || kucuk(k.ad + " " + k.alt).includes(kq));
  const yerel = [{ ad: "Sayfalar", l: sayfalar }, { ad: "Komutlar", l: komutlar }];
  PALET_SECILI = 0;
  paletCiz(q.length >= 2 ? [{ ad: "Aranıyor…", l: [] }, ...yerel] : yerel, q);
  clearTimeout(PALET_ZAM);
  if (q.length < 2) return;
  const sira = ++PALET_SIRA;
  PALET_ZAM = setTimeout(async () => {
    try {
      const r = await api("/api/panel/ara?q=" + encodeURIComponent(q));
      if (sira !== PALET_SIRA || palet.hidden) return;
      paletCiz([
        { ad: "Firmalar", l: r.firmalar.map(f => ({ ad: f.ad, alt: [f.kumeler.map(kumeAd).join(", "), f.sektorler[0]].filter(Boolean).join(". ") || (f.rehberde ? "OSTİM rehberi" : ""), i: "firma", sag: f.risk ? '<span class="cip kirmizi">ilan</span>' : "", fn: () => firmaAc({ anahtar: f.anahtar }) })) },
        { ad: "İlanlar", l: r.ilanlar.map(x => ({ ad: x.baslik, alt: `${fmt.gun(x.tarih)}, ${x.tur || TUR_AD[x.kategori] || ""}${x.il ? ", " + x.il : ""}`, i: "radar", fn: () => ilanAc(x.url, x.baslik) })) },
        { ad: "Faaliyet alanları ve sektörler", l: r.alanlar.map(a => ({ ad: a.ad, alt: `${a.tur}, ${a.n} firma`, i: "kume", fn: () => { location.hash = "#firmalar?" + qs({ sektor: a.ad }); } })) },
        { ad: "Kümeler", l: r.kumeler.map(k => ({ ad: k.ad, alt: `${k.firma_sayisi} üye`, i: "kume", fn: () => { location.hash = "#kumeler?k=" + k.kod; } })) },
        { ad: "Haberler", l: r.haberler.map(h => ({ ad: h.baslik, alt: fmt.gun(h.tarih), i: "haber", fn: () => window.open(guvenliUrl(h.url), "_blank", "noopener") })) },
        ...yerel], q);
    } catch {}
  }, 170);
}
paletQ.addEventListener("input", paletAra);
paletQ.addEventListener("keydown", e => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (!PALET_OGE.length) return;
    PALET_SECILI = (PALET_SECILI + (e.key === "ArrowDown" ? 1 : -1) + PALET_OGE.length) % PALET_OGE.length;
    $$(".p-oge", paletSonuc).forEach(b => b.classList.toggle("aktif", +b.dataset.n === PALET_SECILI));
    $(".p-oge.aktif", paletSonuc)?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter") { e.preventDefault(); const o = PALET_OGE[PALET_SECILI]; if (o) { paletKapat(); o.fn(); } }
  else if (e.key === "Escape") paletKapat();
});
paletSonuc.addEventListener("click", e => { const b = e.target.closest(".p-oge"); if (b) { const o = PALET_OGE[+b.dataset.n]; paletKapat(); o && o.fn(); } });
paletSonuc.addEventListener("mousemove", e => { const b = e.target.closest(".p-oge"); if (b && +b.dataset.n !== PALET_SECILI) { PALET_SECILI = +b.dataset.n; $$(".p-oge", paletSonuc).forEach(x => x.classList.toggle("aktif", x === b)); } });
palet.addEventListener("click", e => { if (e.target === palet) paletKapat(); });

// ---------------- üst menüler, tema, oturum ----------------
function menuDegistir(id, ac) {
  $$(".menu-kutu.acik").forEach(m => { if (m.id !== id) { m.classList.remove("acik"); m.previousElementSibling?.setAttribute("aria-expanded", "false"); } });
  const m = $("#" + id), acilsin = ac ?? !m.classList.contains("acik");
  m.classList.toggle("acik", acilsin); m.previousElementSibling?.setAttribute("aria-expanded", acilsin);
  return acilsin;
}
function temaTercih() { try { return localStorage.getItem("ostim-tema") || "acik"; } catch { return "acik"; } }
function temaAyarla(t) {
  try { localStorage.setItem("ostim-tema", t); } catch {}
  document.documentElement.dataset.tema = t === "sistem" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "koyu" : "acik") : t;
  kisiMenuCiz();
}
function daraltAyarla(dar) {
  $("#kabuk").classList.toggle("dar", dar);
  const d = $("#daralt"); if (d) { d.setAttribute("aria-label", dar ? "Menüyü genişlet" : "Menüyü daralt"); d.title = d.getAttribute("aria-label"); d.setAttribute("aria-expanded", !dar); }
  try { localStorage.setItem("ostim-dar", dar ? "1" : "0"); } catch {}
  setTimeout(isaretKoy, 360);
}
function kisiMenuCiz() {
  const t = temaTercih();
  $("#kisi-menu").innerHTML = `<div class="mb">${esc(BEN?.ad || "")}<div class="kucuk" style="font-weight:450">${BEN?.admin ? "Yönetici" : "Kullanıcı"}</div></div><hr>
    <a href="#hesap">${ik("hesap")} Hesabım</a>
    <div class="mb">Tema</div><div class="secmeli">${[["acik", "Açık"], ["koyu", "Koyu"], ["sistem", "Sistem"]].map(([k, a]) => `<button class="${t === k ? "on" : ""}" data-tema-sec="${k}">${a}</button>`).join("")}</div>
    ${window.SPDIL ? `<div class="mb">Dil</div>${SPDIL.secici()}` : ""}
    <a href="/" target="_blank" rel="noopener">${ik("sohbet")} Sohbet sayfası</a><hr>
    <button data-cikis>${ik("cikis")} Çıkış yap</button>`;
}
function hizliMenuCiz() {
  $("#hizli-menu").innerHTML = `<div class="mb">Hızlı işlemler</div>
    <button data-palet>${ik("ara")} Firma ya da ilan ara</button>
    ${BEN.admin ? `<button data-is="radar">${ik("oynat")} Radarı şimdi çalıştır</button><button data-is="kunye">${ik("belge")} Künyeleri şimdi oku</button><a href="#kullanicilar?yeni=1">${ik("kullanici")} Kullanıcı ekle</a>` : ""}
    <hr><a href="#isler">${ik("is")} İşler</a>`;
}
let ZIL = { yeni: [], riskli: [] };
async function zilYukle() {
  try {
    const ls = await api("/api/panel/ilanlar?limit=60");
    let son = 0; try { son = +localStorage.getItem("ostim-son-gorus") || 0; } catch {}
    if (!son) { son = Date.now() / 1000 - 3 * 86400; }
    ZIL.yeni = ls.filter(r => r.alindi > son);
    ZIL.riskli = ls.filter(r => r.anahtar).slice(0, 5);
    const n = ZIL.yeni.length;
    $("#zil-sayi").textContent = n ? (n > 99 ? "99+" : n) : "";
  } catch {}
}
function zilCiz() {
  const y = ZIL.yeni.slice(0, 6), r = ZIL.riskli;
  $("#zil-menu").innerHTML = `<div class="mb">Yeni ilanlar ${ZIL.yeni.length ? `(${ZIL.yeni.length})` : ""}</div>
    ${y.map(x => `<button class="bildirim" data-ilan="${esc(x.url)}" data-baslik="${esc(x.baslik)}"><i class="${x.anahtar ? "" : "amber"}"></i><span><b style="font-weight:560">${esc(x.baslik)}</b><br><span class="kucuk">${esc(fmt.gun(x.tarih))}, ${esc(x.tur || TUR_AD[x.kategori] || "")}${x.anahtar ? ", OSTİM firması" : ""}</span></span></button>`).join("") || '<p class="kucuk" style="padding:4px 10px 8px;margin:0">Son bakışından beri yeni ilan yok.</p>'}
    ${r.length ? `<hr><div class="mb">OSTİM'e dokunan</div>${r.map(x => `<button class="bildirim" data-firma="${esc(x.anahtar)}" data-sekme="zincir"><i></i><span><b style="font-weight:560">${esc(x.baslik)}</b><br><span class="kucuk">${esc(x.kumeler.map(kumeAd).join(", ") || "OSTİM rehberi")}</span></span></button>`).join("")}` : ""}
    <hr><a href="#radar">${ik("radar")} Zincir radarına git</a>`;
  try { localStorage.setItem("ostim-son-gorus", String(Date.now() / 1000)); } catch {}
  ZIL.yeni = []; $("#zil-sayi").textContent = "";
}
async function cikis() { try { await post("/api/cikis"); } catch {} location.href = "/giris"; }

// ---------------- genel olaylar ----------------
document.addEventListener("click", e => {
  const t = e.target;
  if (t.closest("#hizli-dug")) { menuDegistir("hizli-menu"); return; }
  if (t.closest("#zil-dug")) { if (menuDegistir("zil-menu")) zilCiz(); return; }
  if (t.closest("#kisi-dug")) { menuDegistir("kisi-menu"); return; }
  const tema = t.closest("[data-tema-sec]"); if (tema) { temaAyarla(tema.dataset.temaSec); return; }
  if (!t.closest(".menu-kutu")) $$(".menu-kutu.acik").forEach(m => { m.classList.remove("acik"); m.previousElementSibling?.setAttribute("aria-expanded", "false"); });
  else if (t.closest("a,button")) setTimeout(() => $$(".menu-kutu.acik").forEach(m => m.classList.remove("acik")), 0);
  if (t.closest("[data-cikis]")) { cikis(); return; }
  if (t.closest("[data-palet],#ust-ara,#yan-ara")) { paletAc(); return; }
  if (t.closest("[data-ckapat]") || t === $("#cekmece-perde")) { cekmeceKapat(); return; }
  const sg = t.closest("[data-sekme-git]"); if (sg && FIRMA) { sekmeGit(sg.dataset.sekmeGit); return; }
  const is = t.closest("[data-is]"); if (is) { e.preventDefault(); isCalistir(is.dataset.is); return; }
  const h = t.closest("[data-firma],[data-firma-url],[data-ilan],[data-haber]");
  const lnk = t.closest("a[href]");
  if (h && !(lnk && h.contains(lnk) && lnk !== h)) {
    if (h.dataset.firma || h.dataset.firmaUrl) { e.preventDefault(); e.stopPropagation(); if (h.hasAttribute("data-modal-kapat")) modal.close(); firmaAc(h.dataset.firma ? { anahtar: h.dataset.firma } : { url: h.dataset.firmaUrl }, h.dataset.sekme || "ozet"); return; }
    if (h.dataset.ilan) { ilanAc(h.dataset.ilan, h.dataset.baslik); return; }
    if (h.dataset.haber) { haberAc(h.dataset.haber); return; }
  }
  const g = t.closest("[data-git]"); if (g && !t.closest("a")) { location.hash = g.dataset.git; return; }
});
document.addEventListener("keydown", e => {
  const yaziyor = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); palet.hidden ? paletAc() : paletKapat(); return; }
  if (e.key === "/" && !yaziyor && palet.hidden) { e.preventDefault(); paletAc(); return; }
  if (e.key === "Escape") {
    if (!palet.hidden) { paletKapat(); return; }
    if ($$(".menu-kutu.acik").length) { $$(".menu-kutu.acik").forEach(m => m.classList.remove("acik")); return; }
    if (!$("#cekmece").hidden && !modal.open) { cekmeceKapat(); return; }
  }
  if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches("[data-git][role=button]")) { e.preventDefault(); location.hash = document.activeElement.dataset.git; }
  if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches("article[data-haber]")) { e.preventDefault(); haberAc(document.activeElement.dataset.haber); }
});
$("#daralt").onclick = () => daraltAyarla(!$("#kabuk").classList.contains("dar"));
$("#menu-ac").onclick = () => { $("#kabuk").classList.add("mobil-acik"); $("#perde").classList.add("acik"); };
$("#perde").onclick = () => { $("#kabuk").classList.remove("mobil-acik"); $("#perde").classList.remove("acik"); };
window.addEventListener("hashchange", yonlendir);
let EGIK = null;
if (!AZ_HAREKET && matchMedia("(hover:hover)").matches) document.addEventListener("pointermove", e => {
  const el = e.target.closest ? e.target.closest(".egik") : null;
  if (EGIK && EGIK !== el) { EGIK.style.removeProperty("--rx"); EGIK.style.removeProperty("--ry"); EGIK = null; }
  if (!el) return;
  const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
  el.style.setProperty("--rx", (-y * 6).toFixed(2) + "deg"); el.style.setProperty("--ry", (x * 8).toFixed(2) + "deg"); EGIK = el;
}, { passive: true });
window.addEventListener("scroll", () => $("#ust").classList.toggle("golgeli", scrollY > 4), { passive: true });
window.addEventListener("resize", () => { isaretKoy(); cizgiKoy(); });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (temaTercih() === "sistem") temaAyarla("sistem"); });

if (window.VKF) { GORUNUM["vakif-marka"] = (sec, p) => VKF.marka(sec, p); GORUNUM["vakif-dayanisma"] = (sec, p) => VKF.dayanisma(sec, p);
  GORUNUM["vakif-istirak"] = sec => VKF.istirak(sec); GORUNUM["vakif-arsiv"] = sec => VKF.arsiv(sec); }
if (window.SPU) GORUNUM.uretim = (sec, p) => SPU.uretim(sec, p);
if (window.SPK) GORUNUM.kapasite = (sec, p) => SPK.kapasite(sec, p);
if (window.CVH) { GORUNUM.cv = sec => CVH.havuz(sec); GORUNUM["kume-aday"] = (sec, p) => KAD.adaylar(sec, p); }
if (window.SPBAS) GORUNUM.basvurular = sec => SPBAS.sayfa(sec);
if (window.SPEK) { GORUNUM.odemeler = sec => SPEK.odemeler(sec); GORUNUM.karne = sec => SPEK.karne(sec); GORUNUM.rapor = (sec, p) => SPEK.rapor(sec, p); }
if (window.SP) { GORUNUM.projeler = (sec, p) => SP.projeler(sec, p); const eskiZilYukle = zilYukle, eskiZilCiz = zilCiz; zilYukle = async () => { await eskiZilYukle(); SP.zilSayiYaz(); }; zilCiz = () => { eskiZilCiz(); SP.zilBolumEkle($("#zil-menu")); }; }
// ---------------- açılış ----------------
(async function baslat() {
  if (document.documentElement.classList.contains("dar-bas")) $("#kabuk").classList.add("dar");
  try { BEN = await api("/api/panel/ben"); } catch { return; }
  $("#ben-ad").textContent = BEN.ad; $("#ben-rol").textContent = BEN.admin ? "Yönetici" : "Kullanıcı";
  $("#avatar").textContent = $("#yan-avatar").textContent = bastaHarf(BEN.ad);
  menuCiz(); kisiMenuCiz(); hizliMenuCiz();
  await yonlendir();
  if (window.SP) SP.baslat();
  zilYukle(); nabizYokla();
  if (!GENEL) api("/api/panel/genel").then(d => { GENEL = d; rozetler(d); }).catch(() => {});
  setInterval(() => { nabizYokla(); zilYukle(); }, 60000);
})();
