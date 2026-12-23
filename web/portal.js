/* OSTİM sipariş portalı: müşteri ve firma ekranları (window.SPO üzerine). */
(() => {
  "use strict";

  const $ = (s, k = document) => k.querySelector(s);
  const $$ = (s, k = document) => [...k.querySelectorAll(s)];
  const S = window.SPO;
  if (!S) {
    const y = $("#acilis-yazi");
    if (y) y.innerHTML = "<p>Portal yüklenemedi. Sayfayı yenileyin.</p>";
    return;
  }
  const { esc } = S;
  const AZ = matchMedia("(prefers-reduced-motion: reduce)");
  const GENIS = matchMedia("(min-width: 901px)");
  const KOYU = matchMedia("(prefers-color-scheme: dark)");
  const yerel = {
    al: k => { try { return localStorage.getItem(k); } catch { return null; } },
    yaz: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  };
  const sekmeDepo = {
    al: k => { try { return JSON.parse(sessionStorage.getItem(k) || "null"); } catch { return null; } },
    yaz: (k, v) => { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
    sil: k => { try { sessionStorage.removeItem(k); } catch {} },
  };

  // ---------------- ikonlar ----------------
  const PIK = {
    hesap: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    cikis: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
    tema: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z"/>',
    eposta: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    telefon: '<path d="M5 3h3l2 5-2.5 1.5a11 11 0 0 0 5 5L14 12l5 2v3a2 2 0 0 1-2 2A15 15 0 0 1 3 5a2 2 0 0 1 2-2Z"/>',
    konum: '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.5"/>',
    web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    yenile: '<path d="M20 11a8 8 0 0 0-14.9-3.9L3 9"/><path d="M3 4v5h5"/><path d="M4 13a8 8 0 0 0 14.9 3.9L21 15"/><path d="M21 20v-5h-5"/>',
    kalkan: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Z"/>',
    gelen: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1Z"/>',
  };
  const ik = (ad, sinif = "") => (PIK[ad] ? `<svg class="i ${sinif}" viewBox="0 0 24 24" aria-hidden="true">${PIK[ad]}</svg>` : S.ik(ad, sinif));

  // ---------------- sabitler ----------------
  const UYGULAMA = "OSTİM Sipariş Portalı";
  const AD_RE = /^[A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû' .-]{2,40}$/;
  const EPOSTA_RE = /^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,24}$/;
  const KULLANICI_RE = /^[a-z0-9][a-z0-9._-]{2,31}$/;
  const BIRIMLER = [...S.TUR_BIRIM, "diğer"];
  const PARA = [["TRY", "₺ TL"], ["USD", "$ USD"], ["EUR", "€ EUR"]];
  const HIZLI_SEBEP = ["Kapasite dolu", "Bu işi yapmıyoruz", "Süre yetmiyor", "Malzeme yok"];
  const YENI_TALEP_K = "ostim-portal-yeni-talep";
  const TEMA_K = "ostim-tema";
  const TUR_K = "ostim-portal-tur";
  const KAPALI = ["reddedildi", "musteri_reddetti", "iptal"];
  const M_DURUM = {
    taslak: ["Taslak", "gri"],
    yeni: ["Gönderildi", "mavi"],
    incelemede: ["İnceleniyor", "mavi"],
    firmalara_soruldu: ["Teklif hazırlanıyor", "amber"],
    teklif_musteride: ["Teklifiniz hazır", "kirmizi"],
    uretimde: ["Üretimde", "koyu"],
    tamamlandi: ["Tamamlandı", "yesil"],
    reddedildi: ["Karşılanamadı", "gri"],
    musteri_reddetti: ["Teklifi reddettiniz", "gri"],
    iptal: ["İptal edildi", "gri"],
  };
  const M_DURUM_NOT = {
    yeni: "Talebiniz OSTİM'e ulaştı; incelenmek üzere sırada.",
    incelemede: "OSTİM talebinizi inceliyor. Sorusu olursa size mesajla ulaşır.",
    firmalara_soruldu: "OSTİM uygun firmalardan fiyat ve süre topluyor. Teklif hazır olunca haber vereceğiz.",
    teklif_musteride: "Teklifiniz hazır. İnceleyip onaylayabilir ya da reddedebilirsiniz.",
    uretimde: "Üretim sürüyor. Gelişmeleri buradan izleyebilirsiniz.",
    tamamlandi: "Talebiniz tamamlandı. OSTİM'i tercih ettiğiniz için teşekkür ederiz.",
  };
  const MINI_ADIM = [["talep", "Talep gönderildi"], ["inceleme", "OSTİM inceliyor"], ["firmalar", "Firmalardan teklif alınıyor"], ["teklif", "Teklif"], ["uretim", "Üretim"], ["tamam", "Tamamlandı"]];
  const MINI_SIRA = { taslak: 0, yeni: 1, incelemede: 1, firmalara_soruldu: 2, teklif_musteride: 3, musteri_reddetti: 3, uretimde: 4, tamamlandi: 6, reddedildi: 1, iptal: 1 };
  const ASAMA_SIRA = { onaylandi: 0, teklif_gitti: 1, degerlendiriliyor: 2, cevap_bekleniyor: 3, tamamlandi: 4, kapandi: 5 };
  const MENU = {
    musteri: [["talepler", "Taleplerim", "liste"], ["talep/yeni", "Yeni talep", "arti"], ["mesajlar", "Mesajlar", "sohbet"], ["profil", "Profil", "hesap"]],
    firma: [["davetler", "Gelen projeler", "gelen"], ["uretimim", "Üretimim", "fabrika"], ["kapasite", "Kapasitem", "gosterge"], ["projelerim", "Projelerim", "proje"], ["odemelerim", "Ödemelerim", "para"], ["cv", "Çalışan bul", "hesap"], ["talepler", "Taleplerim", "liste"], ["mesajlar", "Mesajlar", "sohbet"], ["profil", "Profil", "hesap"]],
  };
  const BILDIRIM_IK = { odeme: "para", davet: "proje", davet_geri: "geri", teklif: "para", karar: "anlasma", onay: "anlasma", mesaj: "sohbet", durum_reddet: "uyari", durum_iptal: "uyari", durum_tamamla: "tik", sure: "saat",
    yetismiyor: "uyari", gecikti: "uyari", uretim: "fabrika", uretim_tarih: "takvim", yola_cikti: "kamyon", teslim_edildi: "tik", yedek: "uyari", yedek_cevap: "takas", yedek_kapandi: "bilgi", devir: "takas", devir_cikti: "takas", sonra_kabul: "takvim", teslim_tarihi: "takvim", kapasite: "gosterge", teslim_sorun: "uyari", teslim_cozum: "tik", sevk_geri: "geri", iade_gonder: "kamyon", iade_al: "tik", kalan: "proje" };
  const SUZGEC = [
    ["bekleyen", "Cevap bekleyen", d => !d.kilitli && (d.durum === "bekliyor" || d.durum === "suresi_doldu")],
    ["cevaplanan", "Cevaplananlar", d => ["kabul", "ret", "sonra"].includes(d.durum)],
    ["hepsi", "Hepsi", () => true],
  ];

  // ---------------- durum ----------------
  let BEN = null, KABUK = false, AKIS = null, OZET = {}, BEKLEYEN = "", ODAK = false, HAZIR = false;
  let BLD = { liste: [], okunmamis: 0, son: 0, okunduSon: 0 };
  let EKRAN = null, EKRAN_NO = 0, ALAN_NO = 0, ORNEK_ZAM = null;

  // ---------------- küçük yardımcılar ----------------
  const GUN_P = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Istanbul", year: "numeric", month: "2-digit", day: "2-digit" });
  const bugun = () => { const p = {}; GUN_P.formatToParts(new Date()).forEach(x => { p[x.type] = x.value; }); return `${p.year}-${p.month}-${p.day}`; };
  const tarihMi = v => /^\d{4}-\d{2}-\d{2}$/.test(v || "");
  const aralik = (b, s) => `${b ? S.tarih(b) : "Hemen"} – ${s ? S.tarih(s) : "–"}`;
  // "14 Oca 2027'den sonra": ekin ünlüsü yılın okunuşuna göre değişir
  const tarihtenSonra = t => `${S.tarih(t)}'${["dan", "den", "den", "ten", "ten", "ten", "dan", "den", "den", "dan"][Number(String(t).slice(3, 4))] || "den"} sonra`;
  const zamanSayi = x => (typeof x === "number" ? x : Number(x) || Date.parse(x) / 1000 || 0);
  const telefonGecerli = t => /^[0-9+()\s-]{7,20}$/.test(t) && (t.match(/\d/g) || []).length >= 7;
  const basHarf = s => String(s || "").trim().split(/\s+/).slice(0, 2).map(w => w[0] || "").join("").toLocaleUpperCase("tr") || "?";
  const dizi = v => (Array.isArray(v) ? v : String(v || "").split(/[,;\n]/)).map(x => String(x ?? "").trim()).filter(Boolean);
  const sayiYaz = n => (n === null || n === undefined || n === "" ? "" : String(n).replace(".", ","));
  function sayiOku(v) {
    if (typeof v === "number") return Number.isFinite(v) ? v : NaN;
    let s = String(v ?? "").replace(/[\s₺$€]/g, "");
    if (!s) return NaN;
    if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    return /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN;
  }
  function guvenliUrl(u) {
    const s = String(u || "").trim();
    if (!s) return "";
    try { const x = new URL(/^https?:\/\//i.test(s) ? s : `https://${s}`); return /^https?:$/.test(x.protocol) ? x.href : ""; } catch { return ""; }
  }
  function portalLink(l) {
    const s = String(l || "");
    if (s.startsWith("#")) return s;
    const i = s.indexOf("/portal#");
    return i >= 0 ? s.slice(i + 7) : "";
  }
  function duyur(metin, id = "duyuru") {
    const d = document.getElementById(id);
    if (!d) return;
    d.textContent = "";
    setTimeout(() => { d.textContent = metin; }, 120);
  }
  const rozet = (n, ne) => (Number(n) > 0 ? `<span class="pt-rozet" title="${esc(`${n} ${ne}`)}"><span aria-hidden="true">${n > 99 ? "99+" : n}</span><span class="sr">${esc(`${n} ${ne}`)}</span></span>` : "");
  function durumCip(d) {
    const [ad, ton] = M_DURUM[d] || [d || "–", "gri"];
    return `<span class="cip sp-durum${ton !== "gri" ? ` ${ton}` : ""}" data-durum="${esc(d)}">${esc(ad)}</span>`;
  }
  function miniAdim(d) {
    const s = MINI_SIRA[d] ?? 0, kapali = KAPALI.includes(d);
    const l = MINI_ADIM.map(([anahtar, ad], i) => ({ anahtar, ad: i === 0 && d === "taslak" ? "Taslak" : ad, durum: i < s ? "tamam" : i === s ? (kapali ? "iptal" : "simdi") : "bekliyor" }));
    return S.adimlar(l, { mini: true });
  }
  const baslikHtml = (h1, alt = "", sag = "") => `<header class="bas pt-bas pt-sayfa-bas"><div><small>${BEN?.tur === "firma" ? "Firma portalı" : "Müşteri portalı"}</small><h1 tabindex="-1">${esc(h1)}</h1>${alt ? `<p>${alt}</p>` : ""}</div>${sag ? `<div class="bas-dug">${sag}</div>` : ""}</header>`;
  const geriHtml = (href, yazi) => `<a class="pt-geri" href="${href}">${ik("geri")}<span>${esc(yazi)}</span></a>`;
  function yuklemeHata(h, tekrar = true) {
    const yok = h?.durum === 404;
    return `<div class="pt-hata-kutu" role="alert">${ik("uyari")}<div><b>${yok ? "Kayıt bulunamadı" : "Yüklenemedi"}</b><p>${esc(yok ? "Aradığınız kayıt yok ya da görüntüleme yetkiniz bulunmuyor." : h?.message || "Bir sorun oluştu.")}</p></div>${tekrar && !yok ? '<button type="button" class="dug kucuk" data-tekrar>Yeniden dene</button>' : ""}</div>`;
  }
  function hataTost(h, baslik = "İşlem tamamlanamadı") {
    if (h?.sessiz) return;
    S.tost({ baslik, metin: h?.message || "", tur: "hata", sure: 6000 });
  }

  // ---------------- sunucu ----------------
  const HATA_METNI = {
    0: "Sunucuya ulaşılamadı. Bağlantınızı kontrol edip yeniden deneyin.",
    400: "Girilen bilgileri kontrol edin.",
    401: "Oturumunuz kapandı; yeniden giriş yapın.",
    403: "Bu işlem için yetkiniz yok.",
    404: "Aradığınız kayıt bulunamadı.",
    409: "Bu işlem şu anda yapılamıyor. Sayfayı yenileyip tekrar deneyin.",
    413: "Dosya çok büyük.",
    422: "Girilen bilgileri kontrol edin.",
    429: "Çok fazla deneme yapıldı. Biraz bekleyip yeniden deneyin.",
    500: "Sunucuda bir sorun oluştu. Biraz sonra yeniden deneyin.",
  };
  class ApiHata extends Error {
    constructor(mesaj, durum = 0, kod = "") { super(mesaj); this.durum = durum; this.kod = kod; this.sessiz = false; }
  }
  function formVeri(veri) {
    if (veri instanceof FormData) return veri;
    const f = new FormData();
    Object.entries(veri || {}).forEach(([k, v]) => {
      if (v === null || v === undefined) return;
      f.append(k, v instanceof Blob ? v : typeof v === "object" ? JSON.stringify(v) : String(v));
    });
    return f;
  }
  async function api(yol, { veri, form = false } = {}) {
    const ayar = { method: veri === undefined ? "GET" : "POST", credentials: "same-origin", headers: { Accept: "application/json" } };
    if (veri !== undefined) ayar.body = formVeri(veri);
    let c;
    try { c = await fetch(yol, ayar); } catch { throw new ApiHata(HATA_METNI[0]); }
    let j = null;
    try { j = await c.json(); } catch {}
    if (c.ok) return j ?? {};
    const d = j?.detail, nesne = d && typeof d === "object" && !Array.isArray(d);
    const kod = nesne ? String(d.kod || "") : "";
    const mesaj = (typeof d === "string" && d) || (nesne && d.mesaj) || HATA_METNI[c.status] || HATA_METNI[c.status >= 500 ? 500 : 400];
    const h = new ApiHata(mesaj, c.status, kod);
    if (!form && c.status === 401) { h.sessiz = true; oturumKapandi(); }
    else if (!form && c.status === 403 && kod === "sifre_degis") { h.sessiz = true; sifreZorunlu(); }
    throw h;
  }
  const dosyaYukle = id => (file, ilerleme) => {
    const f = new FormData();
    f.append("dosya", file);
    return S.yuklePost(`/api/portal/talep/${id}/dosya`, f, ilerleme).then(r => r?.dosya || r, h => {
      if (h?.durum === 401) oturumKapandi();
      throw h;
    });
  };
  const dosyaSil = id => d => api(`/api/portal/talep/${id}/dosya/${d.id}/sil`, { veri: {} });

  // ---------------- form yardımcıları ----------------
  function alan({ ad, etiket, tur = "text", deger = "", ipucu = "", istege = false, gerekli = false, satir = 0, secenekler = null, oz = "", ek = "", sinif = "" }) {
    const id = `pa${++ALAN_NO}`, tarif = [ipucu ? `${id}-i` : "", `${id}-h`].filter(Boolean).join(" ");
    const ortak = `class="g" id="${id}" name="${esc(ad)}" aria-describedby="${tarif}"${gerekli ? ' aria-required="true"' : ""} ${oz}`;
    let girdi;
    if (secenekler) girdi = `<select ${ortak}>${secenekler.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(deger) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    else if (satir) girdi = `<textarea ${ortak} rows="${satir}">${esc(deger)}</textarea>`;
    else girdi = `<input ${ortak} type="${tur}" value="${esc(deger)}">`;
    if (tur === "password") ek = `<button type="button" class="pt-goster" data-goster aria-controls="${id}" aria-pressed="false" aria-label="Şifreyi göster">${ik("goz")}</button>`;
    return `<div class="alan-g pt-alan ${sinif}"><label for="${id}">${esc(etiket)}${istege ? ' <small class="pt-istege">(isteğe bağlı)</small>' : ""}</label>${ipucu ? `<small class="pt-ipucu" id="${id}-i">${esc(ipucu)}</small>` : ""}${ek ? `<div class="pt-girdi-ek">${girdi}${ek}</div>` : girdi}<span class="pt-alan-hata" id="${id}-h" data-hata="${esc(ad)}"></span></div>`;
  }
  function alanHata(f, ad, mesaj = "") {
    const el = f.querySelector(`[data-hata="${CSS.escape(ad)}"]`);
    if (el) el.textContent = mesaj;
    const g = f.elements[ad];
    if (g?.setAttribute) { if (mesaj) g.setAttribute("aria-invalid", "true"); else g.removeAttribute("aria-invalid"); }
  }
  function formHata(f, mesaj = "") {
    const el = f.querySelector("[data-form-hata]");
    if (el) el.textContent = mesaj;
  }
  function hatalariTemizle(f) {
    $$("[data-hata],[data-form-hata]", f).forEach(el => { el.textContent = ""; });
    $$("[aria-invalid]", f).forEach(el => el.removeAttribute("aria-invalid"));
  }
  function ilkHata(f) {
    const g = f.querySelector("[aria-invalid=true]");
    if (g) { g.focus(); return true; }
    const h = $$("[data-hata],[data-form-hata]", f).find(x => x.textContent.trim());
    if (h) { h.tabIndex = -1; h.focus(); return true; }
    return false;
  }
  function dugmeYukle(d, acik) {
    if (!d) return;
    if (acik) {
      d.dataset.yazi = d.innerHTML;
      d.setAttribute("aria-disabled", "true");
      d.classList.add("pt-yukleniyor");
      d.innerHTML = `<span class="donen" aria-hidden="true"></span>${esc(d.dataset.bekle || "Lütfen bekleyin…")}`;
    } else {
      d.removeAttribute("aria-disabled");
      d.classList.remove("pt-yukleniyor");
      if (d.dataset.yazi !== undefined) d.innerHTML = d.dataset.yazi;
      delete d.dataset.yazi;
    }
  }
  async function formIsle(f, is, hataFn) {
    const d = f.querySelector("[type=submit]");
    if (d?.getAttribute("aria-disabled") === "true") return;
    dugmeYukle(d, true);
    try { await is(); }
    catch (h) { if (!h?.sessiz) (hataFn || (x => formHata(f, x.message)))(h); }
    finally { if (d?.isConnected) dugmeYukle(d, false); }
  }
  function sifreGorunur(b) {
    const g = document.getElementById(b.getAttribute("aria-controls"));
    if (!g) return;
    const ac = g.type === "password";
    g.type = ac ? "text" : "password";
    b.setAttribute("aria-pressed", String(ac));
    b.setAttribute("aria-label", ac ? "Şifreyi gizle" : "Şifreyi göster");
    b.innerHTML = ik(ac ? "gozkapali" : "goz");
  }
  function musteriDogrula(f, v) {
    if (v.unvan.length < 2 || v.unvan.length > 160) alanHata(f, "unvan", "Şirket unvanını yazın (2–160 karakter).");
    if (v.vergi_no && !/^\d{10,11}$/.test(v.vergi_no)) alanHata(f, "vergi_no", "Vergi numarası 10, T.C. kimlik numarası 11 rakamdır.");
    if (!AD_RE.test(v.ad)) alanHata(f, "ad", v.ad ? "Adınızı yalnız harflerle yazın (2–40 karakter)." : "Adınızı yazın.");
    if (!AD_RE.test(v.soyad)) alanHata(f, "soyad", v.soyad ? "Soyadınızı yalnız harflerle yazın (2–40 karakter)." : "Soyadınızı yazın.");
    if (!telefonGecerli(v.telefon)) alanHata(f, "telefon", v.telefon ? "Geçerli bir telefon yazın (en az 7 rakam)." : "Telefon numaranızı yazın.");
    if (v.adres.length < 5 || v.adres.length > 300) alanHata(f, "adres", v.adres ? "Adres 5–300 karakter olmalı." : "Adresinizi yazın.");
  }
  function sifreDogrula(f) {
    const eski = f.elements.eski.value, yeni = f.elements.yeni.value, yeni2 = f.elements.yeni2.value;
    if (!eski) alanHata(f, "eski", "Şu anki şifrenizi yazın.");
    if (yeni.length < 8 || yeni.length > 128) alanHata(f, "yeni", yeni ? "Yeni şifre en az 8 karakter olmalı." : "Yeni şifrenizi yazın.");
    else if (yeni === eski) alanHata(f, "yeni", "Yeni şifre eskisinden farklı olmalı.");
    if (!f.elements.yeni.getAttribute("aria-invalid") && yeni2 !== yeni) alanHata(f, "yeni2", "Şifreler birbirini tutmuyor.");
    return ilkHata(f) ? null : { eski, yeni };
  }
  function sifreHata(f, h) {
    const m = h.message || "";
    if (/mevcut|eski|ilk şifre/i.test(m)) alanHata(f, "eski", m);
    else if (/yeni|karakter/i.test(m)) alanHata(f, "yeni", m);
    else formHata(f, m);
    ilkHata(f);
  }

  // ---------------- tema ----------------
  const temaTercih = () => yerel.al(TEMA_K) || "acik";
  const temaCoz = t => (t === "sistem" ? (KOYU.matches ? "koyu" : "acik") : t === "koyu" ? "koyu" : "acik");
  function temaAyarla(t) {
    yerel.yaz(TEMA_K, t);
    document.documentElement.dataset.tema = temaCoz(t);
    temaDugmeleri();
  }
  function temaDugmeleri() {
    const t = temaTercih(), koyu = temaCoz(t) === "koyu";
    $$("[data-tema-sec]").forEach(b => { const on = b.dataset.temaSec === t; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    const d = $("#tema-dug");
    if (d) { d.setAttribute("aria-pressed", String(koyu)); d.title = koyu ? "Koyu tema açık" : "Koyu temaya geç"; if (!d.firstChild) d.innerHTML = ik("tema"); }
  }

  // ---------------- görünüm ve yönlendirme ----------------
  function gorunum(ad) {
    $("#acilis").hidden = ad !== "acilis";
    $("#giris-ekran").hidden = ad !== "giris";
    $("#sifre-ekran").hidden = ad !== "sifre";
    $("#kabuk").hidden = ad !== "kabuk";
    if (ad !== "giris") clearTimeout(ORNEK_ZAM);
  }
  const hamHash = () => location.hash.replace(/^#\/?/, "");
  function hashOku() {
    const h = hamHash(), i = h.indexOf("?");
    return { yol: i < 0 ? h : h.slice(0, i), sorgu: new URLSearchParams(i < 0 ? "" : h.slice(i + 1)) };
  }
  function hashYaz(h, degistir = false) {
    if (degistir) { history.replaceState(null, "", `#${h}`); yonlendir(); }
    else if (hamHash() === h) yonlendir();
    else location.hash = h;
  }
  const ROTALAR = [
    { re: /^talepler$/, ac: () => ekranAc("talepler", taleplerEkrani) },
    { re: /^talep\/yeni$/, ac: () => ekranAc("talep/yeni", e => sihirbazEkrani(e, 0)) },
    { re: /^talep\/(\d+)\/duzenle$/, ac: m => ekranAc("talep/yeni", e => sihirbazEkrani(e, Number(m[1]))) },
    { re: /^talep\/(\d+)(?:\/(mesajlar|uretim))?$/, ac: m => ekranAc("talepler", e => talepEkrani(e, Number(m[1]), m[2] || "")) },
    { re: /^davetler$/, rol: "firma", ac: (m, q) => ekranAc("davetler", e => davetlerEkrani(e, q)) },
    { re: /^davet\/(\d+)$/, rol: "firma", ac: m => ekranAc("davetler", e => davetEkrani(e, Number(m[1]))) },
    { re: /^yedek\/(\d+)$/, rol: "firma", ac: m => ekranAc("davetler", e => (U ? U.yedekEkrani(e, Number(m[1])) : modulYok(e))) },
    { re: /^uretimim(?:\/(\d+))?$/, rol: "firma", ac: m => ekranAc("uretimim", e => (U ? U.uretimimEkrani(e, Number(m[1]) || 0) : modulYok(e))) },
    { re: /^kapasite$/, rol: "firma", ac: () => ekranAc("kapasite", e => (K ? K.kapasiteEkrani(e) : modulYok(e))) },
    { re: /^projelerim$/, rol: "firma", ac: () => ekranAc("projelerim", projelerimEkrani) },
    { re: /^cv$/, rol: "firma", ac: () => ekranAc("cv", cvEkrani) },
    { re: /^odemelerim$/, rol: "firma", ac: () => ekranAc("odemelerim", odemelerimEkrani) },
    { re: /^mesajlar$/, ac: (m, q) => ekranAc("mesajlar", e => mesajlarEkrani(e, q)) },
    { re: /^profil$/, ac: () => ekranAc("profil", profilEkrani) },
  ];
  function rotaBul(h) {
    const i = h.indexOf("?"), yol = i < 0 ? h : h.slice(0, i);
    const r = ROTALAR.find(x => x.re.test(yol));
    return r && (!r.rol || r.rol === BEN?.tur) ? r : null;
  }
  const varsayilanRota = () => (BEN?.tur === "firma" ? "davetler" : "talepler");
  function hedefRota() {
    const aday = BEKLEYEN || hamHash();
    BEKLEYEN = "";
    return aday && !/^(giris|kayit|basvuru)(\?|$)/.test(aday) && rotaBul(aday) ? aday : varsayilanRota();
  }
  function yonlendir() {
    const { yol, sorgu } = hashOku();
    if (!BEN) {
      if (yol === "kayit" || yol === "basvuru") girisGoster(yol);
      else { if (yol && yol !== "giris") BEKLEYEN = hamHash(); girisGoster("giris"); }
      return;
    }
    if (BEN.sifre_degismeli) { sifreEkrani(); return; }
    if (!yol || yol === "giris" || yol === "kayit" || yol === "basvuru") { hashYaz(varsayilanRota(), true); return; }
    kabukKur();
    const r = ROTALAR.find(x => x.re.test(yol));
    if (!r || (r.rol && r.rol !== BEN.tur)) { ekranAc("", bulunamadi); return; }
    r.ac(r.re.exec(yol), sorgu);
  }
  function ekranAc(menu, kur) {
    EKRAN?.kapat?.();
    const no = ++EKRAN_NO, kap = document.createElement("div");
    kap.className = "pt-ekran";
    $("#icerik").replaceChildren(kap);
    const e = { no, kap, odak: ODAK, canli: () => no === EKRAN_NO && !!BEN, kapat: null, yenile: null };
    ODAK = false;
    EKRAN = e;
    if (cekmece.open) {
      cekmeceKapat();
      if (e.odak) cekmece.addEventListener("close", () => {
        if (e.canli()) $("h1", kap)?.focus({ preventScroll: true });
      }, { once: true });
    }
    menuIsaretle(menu);
    menuleriKapat();
    window.scrollTo(0, 0);
    try { kur(e); } catch (h) { console.error(h); kap.innerHTML = yuklemeHata(h); }
  }
  function sayfaHazir(e, baslik) {
    document.title = baslik ? `${baslik} · ${UYGULAMA}` : UYGULAMA;
    if (!e.odak) return;
    e.odak = false;
    $("h1", e.kap)?.focus({ preventScroll: true });
  }
  function bulunamadi(e) {
    e.kap.innerHTML = `<h1 class="sr" tabindex="-1">Sayfa bulunamadı</h1><div class="pt-bos-buyuk">${S.bos("Sayfa bulunamadı", "Adres hatalı olabilir ya da bu sayfaya erişiminiz yok.", "uyari")}<a class="dug ana" href="#${varsayilanRota()}">Ana sayfaya dön</a></div>`;
    sayfaHazir(e, "Sayfa bulunamadı");
  }
  function modulYok(e) {
    e.kap.innerHTML = `<h1 class="sr" tabindex="-1">Ekran yüklenemedi</h1><div class="pt-bos-buyuk">${S.bos("Ekran yüklenemedi", "Sayfayı yenileyip tekrar deneyin.", "uyari")}<a class="dug ana" href="#${varsayilanRota()}">Ana sayfaya dön</a></div>`;
    sayfaHazir(e, "Ekran yüklenemedi");
  }

  // ---------------- giriş ----------------
  function sekmeKur(liste, sec) {
    liste.addEventListener("click", ev => { const b = ev.target.closest("[role=tab]"); if (b && liste.contains(b)) sec(b); });
    liste.addEventListener("keydown", ev => {
      const l = $$("[role=tab]", liste), i = l.indexOf(ev.target);
      if (i < 0) return;
      const j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: l.length - 1 }[ev.key];
      if (j === undefined) return;
      ev.preventDefault();
      const b = l[(j + l.length) % l.length];
      b.focus();
      sec(b);
    });
  }
  function sekmeIsaretle(liste, secili, paneller = true) {
    $$("[role=tab]", liste).forEach(b => {
      const on = b === secili;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      b.classList.toggle("on", on);
      if (paneller) { const p = document.getElementById(b.getAttribute("aria-controls")); if (p) p.hidden = !on; }
    });
  }
  function rolSec(rol) {
    const b = $(rol === "firma" ? "#sek-firma" : "#sek-musteri");
    sekmeIsaretle($(".pt-rol-sekme"), b);
    yerel.yaz(TUR_K, b.dataset.rol);
  }
  function girisGoster(mod = "giris", not = "") {
    gorunum("giris");
    const kayit = mod === "kayit", basvuru = mod === "basvuru", fk = $("#f-kayit"), fb = $("#f-basvuru"), degisti = fk.hidden === kayit || fb.hidden === basvuru;
    document.title = `${kayit ? "Hesap açın" : basvuru ? "Firma başvurusu" : "Giriş"} · ${UYGULAMA}`;
    rolSec(basvuru ? "firma" : kayit ? "musteri" : /^(davet|projelerim)/.test(BEKLEYEN) ? "firma" : yerel.al(TUR_K) === "firma" ? "firma" : "musteri");
    $("#f-giris").hidden = kayit;
    fk.hidden = !kayit;
    $("#f-firma").hidden = basvuru;
    fb.hidden = !basvuru;
    const n = $("#giris-not");
    n.hidden = !not;
    $("span", n).textContent = not;
    ornekBaslat();
    if (degisti && ODAK) $("#giris-kart [role=tabpanel]:not([hidden]) form:not([hidden]) input:not([type=hidden])")?.focus();
    ODAK = false;
  }
  function ornekBaslat() {
    const yer = $("#ornek-cubuk");
    if (!yer) return;
    clearTimeout(ORNEK_ZAM);
    const paylar = [{ ad: "1. firma", atanan: 5000, sira: 1 }, { ad: "2. firma", atanan: 4000, sira: 2 }, { ad: "3. firma", atanan: 3000, sira: 3 }];
    const ciz = n => { yer.innerHTML = S.cubuk({ miktar: 12000, birim: "adet", paylar: paylar.slice(0, n), anahtar: "pt-ornek" }); S.canlandir(yer); };
    if (AZ.matches) { ciz(3); return; }
    let n = 0;
    const adim = () => {
      if ($("#giris-ekran").hidden) return;
      ciz(n);
      const bekle = n === 3 ? 4200 : n === 0 ? 900 : 1300;
      n = (n + 1) % 4;
      ORNEK_ZAM = setTimeout(adim, bekle);
    };
    adim();
  }
  async function girisGonder(ev, tur) {
    ev.preventDefault();
    const f = ev.currentTarget;
    hatalariTemizle(f);
    let kimlik = f.elements.kimlik.value.trim();
    const sifre = f.elements.sifre.value;
    if (tur === "musteri") {
      kimlik = kimlik.toLowerCase();
      if (!EPOSTA_RE.test(kimlik)) alanHata(f, "kimlik", kimlik ? "Geçerli bir e-posta adresi yazın." : "E-posta adresinizi yazın.");
    } else {
      kimlik = kimlik.toLowerCase();
      if (!KULLANICI_RE.test(kimlik)) alanHata(f, "kimlik", kimlik ? "Kullanıcı adı küçük harf, rakam, nokta, tire ya da alt çizgiden oluşur." : "Kullanıcı adınızı yazın.");
    }
    if (!sifre) alanHata(f, "sifre", "Şifrenizi yazın.");
    if (ilkHata(f)) return;
    await formIsle(f, async () => {
      const r = await api("/api/portal/giris", { veri: { tur, kimlik, sifre }, form: true });
      girisTamam(r.ben);
    }, h => {
      formHata(f, h.message);
      if (h.durum === 400) { f.elements.sifre.value = ""; f.elements.sifre.focus(); }
    });
  }
  async function kayitGonder(ev) {
    ev.preventDefault();
    const f = ev.currentTarget, el = f.elements, d = n => (el[n]?.value || "").trim();
    hatalariTemizle(f);
    const v = { unvan: d("unvan"), vergi_no: d("vergi_no").replace(/\s/g, ""), ad: d("ad"), soyad: d("soyad"), eposta: d("eposta").toLowerCase(), telefon: d("telefon"), adres: d("adres"), sifre: el.sifre.value };
    musteriDogrula(f, v);
    if (!EPOSTA_RE.test(v.eposta) || v.eposta.length > 120) alanHata(f, "eposta", v.eposta ? "Geçerli bir e-posta adresi yazın." : "E-posta adresinizi yazın.");
    if (v.sifre.length < 8 || v.sifre.length > 128) alanHata(f, "sifre", v.sifre ? "Şifre en az 8 karakter olmalı." : "Bir şifre belirleyin.");
    if (!el.kvkk.checked) alanHata(f, "kvkk", "Devam etmek için aydınlatma metnini onaylayın.");
    if (ilkHata(f)) return;
    await formIsle(f, async () => {
      const r = await api("/api/portal/kayit", { veri: { ...v, kvkk: 1 }, form: true });
      girisTamam(r.ben, true);
    }, h => {
      if (h.durum === 409) alanHata(f, "eposta", h.message);
      else formHata(f, h.message);
      ilkHata(f);
    });
  }
  async function basvuruGonder(ev) {
    ev.preventDefault();
    const f = ev.currentTarget, el = f.elements, v = {};
    hatalariTemizle(f);
    for (const g of el) if (g.name && g.type !== "checkbox") v[g.name] = g.value.trim();
    v.eposta = v.eposta.toLowerCase();
    v.vergi_no = v.vergi_no.replace(/\s/g, "");
    if (v.unvan.length < 3) alanHata(f, "unvan", "Şirket unvanını yazın.");
    if (!/^\d{10,11}$/.test(v.vergi_no)) alanHata(f, "vergi_no", "Vergi numarası 10 ya da 11 rakam olmalı.");
    if (v.ad.length < 2) alanHata(f, "ad", "Yetkilinin adını soyadını yazın.");
    if (!EPOSTA_RE.test(v.eposta)) alanHata(f, "eposta", v.eposta ? "Geçerli bir e-posta adresi yazın." : "E-posta adresinizi yazın.");
    if (v.telefon.replace(/\D/g, "").length < 10) alanHata(f, "telefon", "Telefon numaranızı yazın.");
    if (v.adres.length < 5) alanHata(f, "adres", "Adresinizi yazın.");
    if (v.urunler.length < 3) alanHata(f, "urunler", "Ne ürettiğinizi kısaca yazın.");
    if (!el.kvkk.checked) alanHata(f, "kvkk", "Devam etmek için aydınlatma metnini onaylayın.");
    if (ilkHata(f)) return;
    await formIsle(f, async () => {
      await api("/api/portal/firma-basvuru", { veri: { ...v, kvkk: 1, ostimde: el.ostimde.checked ? 1 : 0 }, form: true });
      f.reset();
      hashYaz("giris", true);
      girisGoster("giris", "Başvurunuz OSTİM'e ulaştı. İnceleme bitince size haber vereceğiz.");
      rolSec("firma");
    }, h => formHata(f, h.message));
  }
  function girisTamam(ben, yeniHesap = false) {
    if (!ben || !ben.tur) return;
    BEN = ben;
    if (BEN.sifre_degismeli) { sifreEkrani(); return; }
    kabukKur();
    hashYaz(hedefRota(), true);
    if (yeniHesap) S.tost({ baslik: "Hesabınız açıldı", metin: "İlk talebinizi hemen oluşturabilirsiniz.", tur: "basari" });
  }
  function sifreEkrani() {
    gorunum("sifre");
    document.title = `Şifrenizi belirleyin · ${UYGULAMA}`;
    const h = hamHash();
    if (!BEKLEYEN && h && !/^(giris|kayit|basvuru)(\?|$)/.test(h)) BEKLEYEN = h;
    $("#f-sifre").elements.kullanici.value = BEN?.kullanici_adi || BEN?.eposta || "";
    $("#sifre-baslik").focus({ preventScroll: true });
  }
  async function sifreZorunluGonder(ev) {
    ev.preventDefault();
    const f = ev.currentTarget;
    hatalariTemizle(f);
    const v = sifreDogrula(f);
    if (!v) return;
    await formIsle(f, async () => {
      const r = await api("/api/portal/sifre", { veri: v });
      f.reset();
      S.tost({ baslik: "Şifreniz kaydedildi", metin: "Bundan sonra yeni şifrenizle giriş yapın.", tur: "basari" });
      girisTamam(r.ben || { ...BEN, sifre_degismeli: false });
    }, h => sifreHata(f, h));
  }
  function sifreZorunlu() {
    if (!BEN) return;
    BEN.sifre_degismeli = true;
    AKIS?.kapat();
    AKIS = null;
    sifreEkrani();
  }
  function oturumTemizle() {
    if (cekmece.open) cekmece.close();
    BEN = null;
    KABUK = false;
    AKIS?.kapat();
    AKIS = null;
    EKRAN?.kapat?.();
    EKRAN = null;
    EKRAN_NO++;
    OZET = {};
    BLD = { liste: [], okunmamis: 0, son: 0, okunduSon: 0 };
    menuleriKapat();
    $("#icerik").replaceChildren();
  }
  function oturumKapandi() {
    if (!BEN) return;
    const h = hamHash();
    oturumTemizle();
    if (h && !/^(giris|kayit|basvuru)(\?|$)/.test(h)) BEKLEYEN = h;
    history.replaceState(null, "", "#giris");
    girisGoster("giris", "Oturumunuz kapandı. Kaldığınız yerden devam etmek için yeniden giriş yapın.");
  }
  async function cikis() {
    menuleriKapat();
    try { await api("/api/portal/cikis", { veri: {}, form: true }); } catch {}
    oturumTemizle();
    BEKLEYEN = "";
    $$("#giris-ekran input[type=password], #f-sifre input").forEach(i => { i.value = ""; });
    history.replaceState(null, "", "#giris");
    girisGoster("giris");
  }

  // ---------------- kabuk ----------------
  function kabukKur() {
    gorunum("kabuk");
    if (KABUK) return;
    KABUK = true;
    $("#ses-yer").innerHTML = S.ses.dugme();
    $("#masaustu-yer").innerHTML = S.masaustu.dugme();
    kisiCiz();
    menuCiz();
    BLD = { liste: [], okunmamis: 0, son: 0, okunduSon: 0 };
    zilCiz();
    ozetYukle();
    bildirimleriYukle().then(() => { if (BEN && KABUK && !AKIS) akisBaslat(); });
  }
  function kisiCiz() {
    if (!BEN) return;
    const firma = BEN.tur === "firma";
    const ad = firma ? BEN.firma_ad || BEN.ad || "" : BEN.ad || "";
    const alt = firma ? `Firma hesabı${BEN.kullanici_adi ? ` · ${BEN.kullanici_adi}` : ""}` : BEN.unvan || BEN.eposta || "";
    yanKimlik();
    $("#kisi-avatar").textContent = basHarf(ad);
    $("#kisi-dug").setAttribute("aria-label", `Hesap menüsü: ${ad}`);
    $("#kisi-menu").innerHTML = `<div class="pt-kisi-bas"><span class="avatar" aria-hidden="true">${esc(basHarf(ad))}</span><div><b>${esc(ad)}</b><small>${esc(alt)}</small></div></div><hr>
      <a href="#profil">${ik("hesap")}Profil</a>
      <div class="mb" id="tema-et">Tema</div>
      <div class="secmeli" role="group" aria-labelledby="tema-et">${[["acik", "Açık"], ["koyu", "Koyu"], ["sistem", "Sistem"]].map(([k, a]) => `<button type="button" data-tema-sec="${k}" aria-pressed="false">${a}</button>`).join("")}</div>
      ${window.SPDIL ? `<div class="mb">Dil</div>${SPDIL.secici()}` : ""}
      <hr><button type="button" data-cikis>${ik("cikis")}Çıkış yap</button>`;
    window.SPDIL?.kaydet();
    temaDugmeleri();
  }
  const cekmece = $("#pt-cekmece"), yanDug = $("#pt-yan-dug"), yan = $("#rol-menu");
  const yanTercih = () => "ostim-portal-menu-" + BEN?.tur;
  function yanDurum() {
    const acik = GENIS.matches ? !yan.inert : cekmece.open;
    const ad = acik ? "Menüyü kapat" : "Menüyü aç";
    yanDug.setAttribute("aria-expanded", String(acik));
    yanDug.setAttribute("aria-label", ad);
    yanDug.title = ad;
    yanDug.setAttribute("aria-controls", GENIS.matches ? "rol-menu" : "pt-cekmece");
  }
  function yanGizle(kapali) {
    yan.inert = kapali;
    $(".pt-govde").classList.toggle("pt-yan-kapali", kapali);
  }
  function yanYerlestir() {
    if (cekmece.open) cekmece.close();
    if (GENIS.matches) $(".pt-govde").prepend(yan);
    else cekmece.append(yan);
    yanGizle(GENIS.matches && yerel.al(yanTercih()) === "kapali");
    yanDurum();
  }
  yanDug.onclick = () => {
    menuleriKapat();
    if (GENIS.matches) {
      yanGizle(!yan.inert);
      yerel.yaz(yanTercih(), yan.inert ? "kapali" : "acik");
    } else if (!cekmece.open) {
      cekmece.classList.remove("kapanis");
      cekmece.showModal();
    }
    yanDurum();
  };
  async function cekmeceKapat() {
    if (!cekmece.open || cekmece.classList.contains("kapanis")) return;
    cekmece.classList.add("kapanis");
    const gecis = cekmece.getAnimations().find(a => a.transitionProperty === "transform");
    if (gecis) {
      try { await gecis.finished; } catch { /* Ekran boyutu değişmiş olabilir. */ }
    }
    if (cekmece.open && cekmece.classList.contains("kapanis")) cekmece.close();
  }
  cekmece.addEventListener("cancel", ev => {
    ev.preventDefault();
    cekmeceKapat();
  });
  GENIS.addEventListener("change", yanYerlestir);
  cekmece.addEventListener("close", yanDurum);
  cekmece.onclick = ev => {
    if (ev.target.closest("a, [data-yan-kapat], [data-cikis]") || (ev.target === cekmece && ev.clientX >= cekmece.getBoundingClientRect().right)) cekmeceKapat();
  };
  function menuCiz() {
    const firma = BEN.tur === "firma", l = MENU[BEN.tur] || MENU.musteri;
    const grup = { [l[0][0]]: firma ? "Üretim" : "Sipariş", mesajlar: "Hesabım" };
    if (firma) grup.projelerim = "İş yönetimi";
    yan.innerHTML = `<div class="pt-hesap-ozet"><span class="avatar"></span><div><small>${firma ? "Firma" : "Müşteri"} portalı</small><strong></strong></div></div>
      <ul>${l.map(([h, a, i]) => `<li>${grup[h] ? `<small>${grup[h]}</small>` : ""}<a href="#${h}" data-menu="${h}">${ik(i)}<span>${a}</span><span class="pt-menu-say" data-say="${h}"></span></a></li>`).join("")}</ul>
      <button type="button" data-cikis>${ik("cikis")}Çıkış yap</button>`;
    yanKimlik();
    yanYerlestir();
    rozetCiz();
  }
  function yanKimlik() {
    if (!BEN || !$(".pt-hesap-ozet",yan)) return;
    const ad = BEN.firma_ad || BEN.unvan || BEN.ad || BEN.kullanici_adi || BEN.eposta || "OSTİM";
    $(".pt-hesap-ozet strong",yan).textContent = ad;
    $(".pt-hesap-ozet .avatar",yan).textContent = basHarf(ad);
  }
  function menuIsaretle(menu) {
    const etkin = menu === "talep/yeni" && BEN?.tur === "firma" ? "talepler" : menu;
    $$("#rol-menu a").forEach(a => { if (a.dataset.menu === etkin) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    $("#kabuk").dataset.rol = BEN?.tur || "";
  }
  function rozetCiz() {
    const say = { talepler: [OZET.talep_aktif, "aktif talep", true], mesajlar: [OZET.okunmamis_mesaj, "okunmamış mesaj"], davetler: [(Number(OZET.davet_bekleyen) || 0) + (Number(OZET.yedek_bekleyen) || 0), "cevap bekleyen iş"], uretimim: [OZET.uretim_kirmizi, "geciken iş"] };
    $$("#rol-menu [data-say]").forEach(el => {
      const [n, ne, gri] = say[el.dataset.say] || [];
      el.innerHTML = Number(n) > 0 ? `<b class="pt-rozet${gri ? " gri" : ""}" aria-hidden="true">${n > 99 ? "99+" : n}</b><span class="sr">, ${n} ${ne}</span>` : "";
    });
  }
  let OZET_ZAM = null;
  async function ozetYukle() {
    if (!BEN) return;
    try {
      OZET = (await api("/api/portal/ozet")) || {};
      if (Number.isFinite(OZET.okunmamis_bildirim)) { BLD.okunmamis = OZET.okunmamis_bildirim; zilCiz(); }
      rozetCiz();
    } catch {}
  }
  const ozetGecikmeli = () => { clearTimeout(OZET_ZAM); OZET_ZAM = setTimeout(ozetYukle, 600); };

  function menuAcKapa(dug, ac) {
    const kutu = document.getElementById(dug.getAttribute("aria-controls"));
    const acik = ac ?? dug.getAttribute("aria-expanded") !== "true";
    if (acik) menuleriKapat();
    dug.setAttribute("aria-expanded", String(acik));
    kutu?.classList.toggle("acik", acik);
    if (dug.id === "zil-dug") { if (acik) zilAcildi(); else zilKapandi(); }
  }
  function menuleriKapat() {
    $$(".pt-acilir [aria-expanded=true]").forEach(d => menuAcKapa(d, false));
  }

  // ---------------- bildirimler ----------------
  async function bildirimleriYukle() {
    try {
      const r = await api("/api/portal/bildirimler");
      BLD.liste = (r.bildirimler || []).slice();
      BLD.okunmamis = Number(r.okunmamis) || 0;
      BLD.son = Math.max(Number(r.son_id) || 0, ...BLD.liste.map(b => Number(b.id) || 0));
      zilCiz();
    } catch {}
  }
  function zilCiz(yeniGeldi = false) {
    const n = BLD.okunmamis;
    $("#zil-sayi").textContent = n > 0 ? (n > 99 ? "99+" : String(n)) : "";
    $("#zil-dug").setAttribute("aria-label", n > 0 ? `Bildirimler, ${n} okunmamış` : "Bildirimler");
    if (yeniGeldi) duyur(n > 0 ? `${n} okunmamış bildiriminiz var.` : "Yeni bildirim geldi.", "zil-duyuru");
    if ($("#zil-menu").classList.contains("acik")) zilListeCiz();
  }
  function bildirimHtml(b) {
    const yeni = !b.okundu;
    const ic = `<span class="pt-b-ikon">${ik(BILDIRIM_IK[b.tur] || "zil")}</span><span class="pt-b-yazi"><b>${esc(b.baslik || "Bildirim")}</b>${b.metin ? `<span>${esc(b.metin)}</span>` : ""}<small title="${esc(S.tarihSaat(b.olusturma))}">${esc(S.zaman(b.olusturma))}</small></span>${yeni ? '<i class="pt-b-nokta" aria-hidden="true"></i><span class="sr">(yeni)</span>' : ""}`;
    const link = portalLink(b.link);
    return `<li>${link ? `<a class="pt-bildirim${yeni ? " yeni" : ""}" href="${esc(link)}">${ic}</a>` : `<div class="pt-bildirim${yeni ? " yeni" : ""}">${ic}</div>`}</li>`;
  }
  function zilListeCiz() {
    const l = [...BLD.liste].sort((a, b) => (Number(b.id) || 0) - (Number(a.id) || 0));
    $("#zil-menu").innerHTML = `<div class="pt-zil-bas"><b id="zil-baslik">Bildirimler</b></div>${l.length ? `<ul class="pt-bildirimler" aria-labelledby="zil-baslik">${l.map(bildirimHtml).join("")}</ul>` : S.bos("Henüz bildirim yok", "Talepleriniz ve projelerinizle ilgili gelişmeler burada görünür.", "zil")}`;
  }
  async function zilAcildi() {
    zilListeCiz();
    const son = Math.max(BLD.son, ...BLD.liste.map(b => Number(b.id) || 0));
    if (!BLD.okunmamis || !son) return;
    try {
      const r = await api("/api/portal/bildirimler/okundu", { veri: { son_id: son } });
      BLD.okunduSon = son;
      BLD.okunmamis = Number(r?.okunmamis) || 0;
      zilCiz();
    } catch {}
  }
  function zilKapandi() {
    if (!BLD.okunduSon) return;
    BLD.liste.forEach(b => { if ((Number(b.id) || 0) <= BLD.okunduSon) b.okundu = true; });
  }
  function linkeGit(l) {
    const h = portalLink(l);
    if (!h) return;
    ODAK = true;
    hashYaz(h.slice(1));
  }
  function bildirimIsle(b) {
    if (!b || BLD.liste.some(x => x.id === b.id)) return;
    BLD.liste.unshift(b);
    if (BLD.liste.length > 60) BLD.liste.length = 60;
    if (!b.okundu) BLD.okunmamis++;
    BLD.son = Math.max(BLD.son, Number(b.id) || 0);
    zilCiz(true);
    S.bildirimGeldi(b, { git: linkeGit });
    ozetGecikmeli();
    canliYenile({ proje_id: b.proje_id, tur: b.tur });
  }
  let YENILE_ZAM = null, YENILE_VERI = [];
  function canliYenile(veri) {
    YENILE_VERI.push(veri || {});
    clearTimeout(YENILE_ZAM);
    YENILE_ZAM = setTimeout(() => {
      const l = YENILE_VERI;
      YENILE_VERI = [];
      if (!EKRAN?.yenile || !EKRAN.canli()) return;
      EKRAN.yenile({ pids: new Set(l.map(v => Number(v.proje_id) || 0)), mesaj: l.some(v => v.tur === "mesaj" || v.neden === "mesaj") });
    }, 800);
  }
  const ilgili = (v, pid) => !v || v.pids.has(0) || v.pids.has(Number(pid));

  // ---------------- üretim ve kapasite ekranları (ayrı dosyalar) ----------------
  const P = {
    $, $$, S, esc, AZ, GENIS, ik, api, alan, alanHata, formHata, hatalariTemizle, ilkHata, dugmeYukle, formIsle,
    bugun, tarihMi, aralik, sayiOku, sayiYaz, zamanSayi, rozet, durumCip, baslikHtml, geriHtml, yuklemeHata, hataTost, duyur,
    sekmeKur, sekmeIsaretle, sayfaHazir, bulunamadi, ozetGecikmeli, ilgili, hashYaz, ben: () => BEN, ozet: () => OZET, kapasite: null,
  };
  // Bir modül yüklenmezse ya da kurulurken hata verirse portalın geri kalanı çalışmaya devam eder
  const modulKur = f => { try { return f?.(P) || null; } catch (h) { console.error(h); return null; } };
  const K = modulKur(window.PT_KAPASITE);
  P.kapasite = K;
  const U = modulKur(window.PT_URETIM);

  function akisBaslat() {
    AKIS?.kapat();
    AKIS = S.akis("/api/portal/akis", {
      son: BLD.son,
      olay: (tur, veri) => {
        if (!BEN) return;
        if (tur === "bildirim") bildirimIsle(veri);
        else if (tur === "yenile") { canliYenile(veri); ozetGecikmeli(); }
      },
      yeniden: () => { if (!BEN) return; ozetYukle(); bildirimleriYukle(); canliYenile({}); },
      yokla: async sonId => (await api(`/api/portal/bildirimler?sonra=${encodeURIComponent(sonId)}`)).bildirimler || [],
    });
  }

  // ---------------- taleplerim ----------------
  function talepKart(t, i, gir) {
    const alt = t.kalem_ozet || (t.durum === "taslak" ? "Taslak; henüz gönderilmedi." : "Kalemleri OSTİM açıklamanızdan çıkaracak.");
    return `<li class="pt-kart${gir ? " gir" : ""}" style="--i:${i}">
      <div class="pt-kart-ust"><span class="pt-kart-sembol">${ik(t.durum==="uretimde"?"fabrika":t.durum==="teklif_musteride"?"para":"belge")}</span><span class="pt-kod">${esc(t.kod)}</span>${durumCip(t.durum)}${rozet(t.okunmamis, "okunmamış mesaj")}</div>
      <h2 class="pt-kart-baslik"><a class="pt-kart-bag" href="#talep/${t.id}">${esc(t.baslik)}</a></h2>
      ${t.durum === "tamamlandi" ? "" : U?.kartSatiri(t) || miniAdim(t.durum)}
      <p class="pt-kart-alt">${esc(alt)}</p>
      <div class="pt-kart-dip">${t.teklif ? `<span class="pt-kart-teklif">${ik("para")}<span>Teklif</span><b>${esc(S.para(t.teklif.tutar, t.teklif.para_birimi))}</b>${t.teklif.tam === false ? ' <small class="pt-kart-eksik">istenenin bir bölümü</small>' : ""}</span>` : ""}<span class="pt-kart-zaman">${esc(S.zaman(t.guncelleme || t.olusturma))}</span></div>
    </li>`;
  }
  function listeAraclari(yer, gruplar = []) {
    const bar = document.createElement("div");
    bar.className = "pt-liste-arac";
    bar.hidden = true;
    bar.innerHTML = `<div class="pt-durumlar">${gruplar.map(([ad, ikon],i)=>`<button type="button" aria-pressed="${i===0}">${ik(ikon)}<span>${ad}</span><b></b></button>`).join("")}</div>
      <div class="pt-liste-ara"><input class="g" type="search" aria-label="Başlık, kod veya kalem ara" placeholder="Başlık, kod veya kalem ara">
      <span role="status"></span><button type="button" class="dug">Temizle</button></div>`;
    yer.before(bar);
    const ara = $("input",bar), dugmeler = $$(".pt-durumlar button",bar);
    const bos = document.createElement("div");
    bos.className = "pt-bos-buyuk";
    bos.textContent = "Aramanıza uygun kayıt bulunamadı.";
    bos.hidden = true;
    yer.after(bos);
    let kayitlar = [], secim = 0;
    const kucult = s => s.toLocaleLowerCase("tr").replaceAll("ı","i");
    function suz() {
      const q = kucult(ara.value.trim());
      let n = 0;
      kayitlar.forEach(({veri,metin,kart})=>{
        kart.hidden = !!((gruplar.length && !gruplar[secim][2](veri)) || !metin.includes(q));
        if (!kart.hidden) n++;
      });
      dugmeler.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===secim)));
      $(".pt-liste-ara span",bar).textContent = n + " sonuç";
      bos.hidden = !kayitlar.length || !!n;
    }
    dugmeler.forEach((b,i)=>b.onclick=()=>{secim=i;suz();});
    ara.oninput = suz;
    $(".pt-liste-ara button",bar).onclick=()=>{secim=0;ara.value="";suz();ara.focus();};
    return veriler=>{
      const kartlar = $$(".pt-kartlar > .pt-kart",yer);
      kayitlar = kartlar.map((kart,i)=>{
        const veri=veriler[i], p=veri.proje || veri;
        return {kart,veri,metin:kucult([p.kod,p.baslik,veri.kalem_ozet].join(" "))};
      });
      bar.hidden = !kayitlar.length;
      dugmeler.forEach((b,i)=>{ $("b",b).textContent = veriler.filter(gruplar[i][2]).length; });
      suz();
    };
  }
  function taleplerEkrani(e) {
    e.kap.innerHTML = baslikHtml("Taleplerim", BEN.tur === "firma" ? "Firmanız adına açtığınız talepler." : "Açtığınız talepler ve size gelen teklifler.", `<a class="dug ana" href="#talep/yeni">${ik("arti")}Yeni talep</a>`) + `<div class="pt-liste-yer">${S.iskelet(4)}</div>`;
    sayfaHazir(e, "Taleplerim");
    const yer = $(".pt-liste-yer", e.kap);
    const filtrele = listeAraclari(yer,[
      ["Tüm talepler","liste",()=>true],
      ["Hazır teklifler","para",t=>t.durum==="teklif_musteride"],
      ["Üretimde","fabrika",t=>t.durum==="uretimde"],
      ["Taslaklar","belge",t=>t.durum==="taslak"]
    ]);
    let imza = "";
    async function yukle(ilk) {
      let r;
      try { r = await api("/api/portal/talepler"); }
      catch (h) { if (ilk && e.canli()) yer.innerHTML = yuklemeHata(h); return; }
      if (!e.canli()) return;
      const l = r.talepler || [], im = JSON.stringify(l);
      if (!ilk && im === imza) return;
      imza = im;
      yer.innerHTML = l.length
        ? `<ul class="pt-kartlar" aria-label="Talepler">${l.map((t, i) => talepKart(t, i, ilk)).join("")}</ul>`
        : `<div class="pt-bos-buyuk">${S.bos("Henüz talebiniz yok", "Ne yaptırmak istediğinizi anlatın: parça, 3D baskı, yazılım, tasarım. OSTİM işinizi uygun firmalara paylaştırsın, size tek teklif getirsin.", "proje")}<a class="dug ana" href="#talep/yeni">${ik("arti")}İlk talebinizi açın</a></div>`;
      filtrele(l);
      S.canlandir(yer);
    }
    e.yenile = () => yukle(false);
    yukle(true);
  }

  // ---------------- yeni talep sihirbazı ----------------
  const bosKalem = (tur = "urun") => ({ ad: "", miktar: "", birim: S.turBul(tur).birimler[0], tur, malzeme: "", aciklama: "" });
  const turSecHtml = secili => `<fieldset class="pt-tur"><legend>Ne yaptırmak istiyorsunuz?</legend>${Object.entries(S.TUR).map(([v, t]) => `<label><input type="radio" name="is_turu" value="${v}"${v === secili ? " checked" : ""}><span>${ik(t.ikon)}<span><b>${esc(t.ad)}</b><small>${esc(t.alt)}</small></span></span></label>`).join("")}</fieldset><p class="pt-tur-not">Birden çok iş varsa ana işi seçin. Sonraki adımda her kalemin türünü ayrı seçebilirsiniz.</p>`;
  const kalemDolu = k => [k.ad, k.miktar, k.malzeme, k.aciklama].some(x => String(x ?? "").trim());

  function sihirbazEkrani(e, id) {
    const T = { id: id || 0, kod: "", is_turu: "urun", baslik: "", aciklama: "", kalemler: [bosKalem()], bilmiyorum: false, butce: "", para_birimi: "TRY", baslangic: "", bitis: "", teslim_adres: "", kalite: {}, dosyalar: [] };
    let adim = 1, yuk = null, form = null, kayitZam = null, birak = false;

    const adim1 = () => `${turSecHtml(T.is_turu)}
      ${alan({ ad: "baslik", etiket: "Talep başlığı", deger: T.baslik, gerekli: true, ipucu: `Kısa ve açık olsun. Örnek: ${S.turBul(T.is_turu).ornek}`, oz: 'maxlength="160" autocomplete="off"' })}
      ${alan({ ad: "aciklama", etiket: "İşi anlatın", satir: 8, deger: T.aciklama, gerekli: true, ipucu: `${S.turBul(T.is_turu).anlat} Ayrıntı arttıkça teklif netleşir.`, oz: 'maxlength="5000"' })}
      <p class="pt-sayac" data-sayac>${T.aciklama.length} / 5000</p>`;

    const kalemlerHtml = () => T.kalemler.map((k, i) => {
      const tur = S.turBul(k.tur), birimler = [...new Set([...tur.birimler, "diğer", k.birim || tur.birimler[0]])];
      return `<fieldset class="pt-kalem-satir" data-i="${i}">
        <legend>${i + 1}. kalem</legend>
        ${T.kalemler.length > 1 ? `<button type="button" class="sp-ikon-dug kucuk pt-kalem-sil" data-kalem-sil="${i}" aria-label="${i + 1}. kalemi kaldır" title="Kaldır">${ik("cop")}</button>` : ""}
        ${alan({ ad: `k-tur-${i}`, etiket: "İş türü", deger: k.tur || "urun", sinif: "pt-k-tur", secenekler: Object.entries(S.TUR).map(([v, t]) => [v, t.ad]) })}
        ${alan({ ad: `k-ad-${i}`, etiket: "Kalem adı", deger: k.ad, sinif: "pt-k-ad", oz: 'maxlength="200" autocomplete="off"' })}
        ${alan({ ad: `k-miktar-${i}`, etiket: "Miktar", deger: k.miktar, sinif: "pt-k-miktar", oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
        ${alan({ ad: `k-birim-${i}`, etiket: "Birim", deger: k.birim, sinif: "pt-k-birim", secenekler: birimler.map(b => [b, b]) })}
        ${alan({ ad: `k-malzeme-${i}`, etiket: tur.malzeme, deger: k.malzeme, istege: true, sinif: "pt-k-malzeme", oz: 'maxlength="120" autocomplete="off"' })}
        ${alan({ ad: `k-aciklama-${i}`, etiket: "Açıklama", deger: k.aciklama, istege: true, sinif: "pt-k-aciklama", oz: 'maxlength="500" autocomplete="off"' })}
      </fieldset>`;
    }).join("") + (T.kalemler.length < 50 ? `<button type="button" class="dug pt-kalem-ekle" data-kalem-ekle>${ik("arti")}Kalem ekle</button>` : "");

    const adim2 = () => `
      <fieldset class="pt-grup">
        <legend>Kalemler</legend>
        <label class="onay pt-bilmiyorum"><input type="checkbox" name="bilmiyorum"${T.bilmiyorum ? " checked" : ""}><span>Kalemleri bilmiyorum, OSTİM açıklamadan çıkarsın</span></label>
        <div class="pt-kalem-liste"${T.bilmiyorum ? " hidden" : ""}>${kalemlerHtml()}</div>
        <span class="pt-alan-hata" data-hata="kalemler"></span>
      </fieldset>
      <fieldset class="pt-grup">
        <legend>Tarihler</legend>
        <div class="pt-iki">
          ${alan({ ad: "baslangic", etiket: "En erken başlangıç", tur: "date", deger: T.baslangic, istege: true, ipucu: "Boş bırakırsanız bugün sayılır.", oz: `min="${bugun()}"` })}
          ${alan({ ad: "bitis", etiket: "Son teslim tarihi", tur: "date", deger: T.bitis, gerekli: true, ipucu: "Ürünlerin elinizde olması gereken son gün.", oz: `min="${bugun()}"` })}
        </div>
      </fieldset>
      <fieldset class="pt-grup">
        <legend>Bütçe <small class="pt-istege">(isteğe bağlı)</small></legend>
        <div class="pt-butce">
          ${alan({ ad: "butce", etiket: "Tahmini bütçe", deger: T.butce, ipucu: "Örnek: 250.000", oz: 'inputmode="decimal" autocomplete="off" maxlength="20"' })}
          ${alan({ ad: "para_birimi", etiket: "Para birimi", deger: T.para_birimi, secenekler: PARA })}
        </div>
        <p class="pt-not">${ik("kilit")}<span>Bütçeniz yalnız OSTİM'de kalır; firmalarla paylaşılmaz.</span></p>
      </fieldset>
      <fieldset class="pt-grup">
        <legend>Teslimat adresi <small class="pt-istege">(isteğe bağlı)</small></legend>
        ${alan({ ad: "teslim_adres", etiket: "Ürünler nereye gelsin?", deger: T.teslim_adres, satir: 2, ipucu: "Boş bırakırsanız kayıtlı adresiniz kullanılır.", oz: 'maxlength="300"' })}
      </fieldset>
      ${window.SPKAL ? SPKAL.formHtml(T.kalite) : ""}`;

    const adim3 = () => {
      const kl = T.bilmiyorum ? [] : T.kalemler.filter(kalemDolu), b = sayiOku(T.butce);
      return `<section class="pt-sh-bolum" aria-labelledby="sh-dosya-b">
          <h3 id="sh-dosya-b">Dosyalar <small class="pt-istege">(isteğe bağlı)</small></h3>
          <p class="kucuk">Teknik çizim, fotoğraf ya da şartname ekleyin. Dosyalarınızı OSTİM inceler; gerekirse teklif istenen firmalarla paylaşır.</p>
          <div class="pt-yukleyici-yer"></div>
        </section>
        <section class="pt-sh-bolum" aria-labelledby="sh-ozet-b">
          <h3 id="sh-ozet-b">Özet</h3>
          <dl class="pt-dl pt-ozet">
            <div><dt>Başlık</dt><dd>${esc(T.baslik)}</dd></div>
            <div><dt>Açıklama</dt><dd class="pt-metin pt-kisalt">${esc(T.aciklama)}</dd></div>
            <div><dt>Kalemler</dt><dd>${kl.length ? `<ul class="pt-ozet-kalem">${kl.map(k => `<li><b>${esc(k.ad)}</b> · ${esc(S.sayi(sayiOku(k.miktar)))} ${esc(k.birim)}${k.malzeme ? ` · ${esc(k.malzeme)}` : ""}</li>`).join("")}</ul>` : "OSTİM açıklamanızdan çıkaracak."}</dd></div>
            <div><dt>Tarih</dt><dd>${esc(aralik(T.baslangic, T.bitis))}</dd></div>
            <div><dt>Bütçe</dt><dd>${T.butce !== "" && b >= 0 ? esc(S.para(b, T.para_birimi)) : "Belirtilmedi"}</dd></div>
            <div><dt>Teslimat adresi</dt><dd>${T.teslim_adres ? esc(T.teslim_adres) : "Kayıtlı adresiniz"}</dd></div>
            <div><dt>Kalite istekleri</dt><dd>${esc(window.SPKAL?.ozet(T.kalite) || "Yok")}</dd></div>
          </dl>
          <div class="pt-ozet-dug"><button type="button" class="dug kucuk" data-adim="1">${ik("duzenle")}İhtiyacı düzenle</button><button type="button" class="dug kucuk" data-adim="2">${ik("duzenle")}Kalemleri ve tarihleri düzenle</button></div>
        </section>
        <p class="pt-not">${ik("bilgi")}<span>Gönderdikten sonra talebinizi OSTİM inceler. Teklifiniz hazır olduğunda size bildirim ve e-posta gelir.</span></p>`;
    };

    function ciz() {
      const baslik = T.id ? "Talebi düzenle" : "Yeni talep";
      e.kap.innerHTML = `${geriHtml(T.id ? `#talep/${T.id}` : "#talepler", T.id ? "Talebe dön" : "Taleplerim")}
        ${baslikHtml(baslik, T.kod ? `<span class="pt-kod">${esc(T.kod)}</span> · Taslak; gönderene kadar yalnız siz görürsünüz.` : "Üç adımda talebinizi OSTİM'e iletin.")}
        <ol class="pt-sh-adimlar" aria-label="Adımlar">${["İhtiyaç", "Kalemler ve tarihler", "Dosyalar ve gönder"].map((a, i) => {
          const n = i + 1, d = n < adim ? "tamam" : n === adim ? "simdi" : "";
          return `<li class="${d}"${n === adim ? ' aria-current="step"' : ""}><span class="pt-sh-no" aria-hidden="true">${n < adim ? ik("tik") : n}</span><span>${a}</span>${n < adim ? '<span class="sr"> (tamamlandı)</span>' : ""}</li>`;
        }).join("")}</ol>
        <form class="kart pt-sh-form" novalidate>
          <h2 class="pt-sh-baslik" tabindex="-1"><span class="pt-sh-sira">Adım ${adim}/3</span>${["İhtiyacınız", "Kalemler ve tarihler", "Dosyalar ve gönderim"][adim - 1]}</h2>
          ${adim === 1 ? adim1() : adim === 2 ? adim2() : adim3()}
          <p class="pt-form-hata" role="alert" data-form-hata></p>
          <div class="pt-sh-alt">${adim > 1 ? `<button type="button" class="dug" data-geri>${ik("geri")}Geri</button>` : '<button type="button" class="dug hayalet" data-vazgec>Vazgeç</button>'}<button type="submit" class="dug ana" data-bekle="${adim === 3 ? "Gönderiliyor…" : "Kaydediliyor…"}">${adim === 3 ? `${ik("gonder")}Talebi gönder` : `İleri${ik("ok")}`}</button></div>
        </form>`;
      form = $(".pt-sh-form", e.kap);
      bagla();
      if (adim === 3 && T.id) yuk = S.yukleyici($(".pt-yukleyici-yer", e.kap), { dosyalar: T.dosyalar, yukle: dosyaYukle(T.id), sil: dosyaSil(T.id) });
      else yuk = null;
      sayfaHazir(e, baslik);
    }

    // İş türü değişince boş kalemler yeni türe geçer; yazılmış kaleme dokunulmaz.
    function turSec(v) {
      if (!S.TUR[v] || v === T.is_turu) return false;
      T.is_turu = v;
      T.kalemler = T.kalemler.map(k => (kalemDolu(k) ? k : bosKalem(v)));
      return true;
    }
    function oku() {
      if (!form?.isConnected) return;
      const el = form.elements, d = (n, yedek = "") => (el[n] ? String(el[n].value) : String(yedek ?? ""));
      if (adim === 1) { turSec(el.is_turu?.value); T.baslik = d("baslik").trim(); T.aciklama = d("aciklama").trim(); }
      if (adim === 2) {
        T.bilmiyorum = !!el.bilmiyorum?.checked;
        T.kalemler = T.kalemler.map((k, i) => ({ ad: d(`k-ad-${i}`, k.ad).trim(), miktar: d(`k-miktar-${i}`, k.miktar).trim(), birim: d(`k-birim-${i}`, k.birim) || "adet", tur: d(`k-tur-${i}`, k.tur) || "urun", malzeme: d(`k-malzeme-${i}`, k.malzeme).trim(), aciklama: d(`k-aciklama-${i}`, k.aciklama).trim() }));
        T.baslangic = d("baslangic");
        T.bitis = d("bitis");
        T.butce = d("butce").trim();
        T.para_birimi = d("para_birimi") || "TRY";
        T.teslim_adres = d("teslim_adres", T.teslim_adres).trim();
        T.kalite = window.SPKAL?.formOku(form) || T.kalite;
      }
      if (!T.id) sekmeDepo.yaz(YENI_TALEP_K, { is_turu: T.is_turu, baslik: T.baslik, aciklama: T.aciklama, kalemler: T.kalemler, bilmiyorum: T.bilmiyorum, butce: T.butce, para_birimi: T.para_birimi, baslangic: T.baslangic, bitis: T.bitis, kalite: T.kalite });
    }
    function kalemleriCiz() { $(".pt-kalem-liste", form).innerHTML = kalemlerHtml(); }
    function adimaGit(n) {
      adim = Math.max(1, Math.min(3, n));
      ciz();
      $(".pt-sh-baslik", e.kap)?.focus({ preventScroll: true });
      const ust = $(".pt-sh-adimlar", e.kap);
      if (ust && ust.getBoundingClientRect().top < 0) ust.scrollIntoView({ block: "start", behavior: AZ.matches ? "auto" : "smooth" });
    }
    function yukleniyor() {
      if (!(yuk?.bekleyen?.() > 0)) return false;
      formHata(form, "Dosyalar yükleniyor. Yükleme bitince devam edin.");
      return true;
    }
    function bagla() {
      form.addEventListener("input", ev => {
        if (ev.target.name === "aciklama") { const s = $("[data-sayac]", form); if (s) s.textContent = `${ev.target.value.length} / 5000`; }
        clearTimeout(kayitZam);
        kayitZam = setTimeout(oku, 300);
      });
      form.addEventListener("change", ev => {
        if (ev.target.name === "is_turu") {
          oku();
          const t = S.turBul(T.is_turu), ipucu = (n, y) => { const x = document.getElementById(form.elements[n].id + "-i"); if (x) x.textContent = y; };
          ipucu("baslik", `Kısa ve açık olsun. Örnek: ${t.ornek}`);
          ipucu("aciklama", `${t.anlat} Ayrıntı arttıkça teklif netleşir.`);
          return;
        }
        if (/^k-tur-\d+$/.test(ev.target.name)) {
          oku();
          const ad = ev.target.name, k = T.kalemler[Number(ad.slice(6))], t = S.turBul(k.tur);
          if (!t.birimler.includes(k.birim)) k.birim = t.birimler[0];
          kalemleriCiz();
          form.elements[ad]?.focus();
          oku();
          return;
        }
        if (ev.target.name === "bilmiyorum") { $(".pt-kalem-liste", form).hidden = ev.target.checked; alanHata(form, "kalemler", ""); }
        oku();
      });
      form.addEventListener("click", ev => {
        const b = ev.target.closest("button");
        if (!b || b.type === "submit") return;
        if (b.matches("[data-kalem-ekle]")) {
          oku();
          T.kalemler.push(bosKalem(T.kalemler[T.kalemler.length - 1]?.tur || T.is_turu));
          kalemleriCiz();
          form.elements[`k-ad-${T.kalemler.length - 1}`]?.focus();
        } else if (b.matches("[data-kalem-sil]")) {
          oku();
          const i = Number(b.dataset.kalemSil);
          T.kalemler.splice(i, 1);
          if (!T.kalemler.length) T.kalemler.push(bosKalem(T.is_turu));
          kalemleriCiz();
          oku();
          (form.querySelector(`[data-kalem-sil="${Math.min(i, T.kalemler.length - 1)}"]`) || form.querySelector("[data-kalem-ekle]"))?.focus();
          duyur(`${i + 1}. kalem kaldırıldı.`);
        } else if (b.matches("[data-geri]")) {
          if (yukleniyor()) return;
          oku();
          if (yuk) T.dosyalar = yuk.dosyalar();
          adimaGit(adim - 1);
        } else if (b.matches("[data-adim]")) {
          if (yukleniyor()) return;
          if (yuk) T.dosyalar = yuk.dosyalar();
          adimaGit(Number(b.dataset.adim));
        } else if (b.matches("[data-vazgec]")) {
          birak = true;
          if (!T.id) sekmeDepo.sil(YENI_TALEP_K);
          hashYaz(T.id ? `talep/${T.id}` : "talepler");
        }
      });
      form.addEventListener("submit", adimGonder);
    }

    function dogrula1() {
      if (T.baslik.length < 3 || T.baslik.length > 160) alanHata(form, "baslik", T.baslik ? "Başlık 3–160 karakter olmalı." : "Talebinize bir başlık verin.");
      if (T.aciklama.length < 10 || T.aciklama.length > 5000) alanHata(form, "aciklama", T.aciklama ? "Biraz daha ayrıntı yazın (10–5000 karakter)." : "Yapılmasını istediğiniz işi anlatın.");
      return !ilkHata(form);
    }
    function dogrula2() {
      if (!T.bilmiyorum) {
        const dolu = T.kalemler.map((k, i) => [k, i]).filter(([k]) => kalemDolu(k));
        if (!dolu.length) alanHata(form, "kalemler", "En az bir kalem girin ya da “Kalemleri bilmiyorum” seçeneğini işaretleyin.");
        else if (dolu.length > 50) alanHata(form, "kalemler", "En çok 50 kalem girebilirsiniz.");
        dolu.forEach(([k, i]) => {
          if (!k.ad || k.ad.length > 200) alanHata(form, `k-ad-${i}`, k.ad ? "Kalem adı en çok 200 karakter olabilir." : "Kalem adını yazın.");
          const m = sayiOku(k.miktar);
          if (!(m > 0 && m <= 1e9)) alanHata(form, `k-miktar-${i}`, k.miktar ? "Geçerli bir miktar yazın. Örnek: 1.500" : "Miktarı yazın.");
        });
      }
      const bt = bugun();
      if (T.baslangic && !tarihMi(T.baslangic)) alanHata(form, "baslangic", "Geçerli bir tarih seçin.");
      else if (T.baslangic && T.baslangic < bt) alanHata(form, "baslangic", "Başlangıç bugünden önce olamaz.");
      if (!tarihMi(T.bitis)) alanHata(form, "bitis", T.bitis ? "Geçerli bir tarih seçin." : "Son teslim tarihini seçin.");
      else if (T.bitis < bt) alanHata(form, "bitis", "Son teslim tarihi bugün ya da sonrası olmalı.");
      else if (T.baslangic && T.bitis < T.baslangic) alanHata(form, "bitis", "Son teslim tarihi başlangıçtan önce olamaz.");
      if (T.butce !== "") { const b = sayiOku(T.butce); if (!(b >= 0 && b <= 1e12)) alanHata(form, "butce", "Bütçeyi rakamla yazın. Örnek: 250.000"); }
      return !ilkHata(form);
    }
    async function kaydet() {
      const veri = {
        baslik: T.baslik,
        aciklama: T.aciklama,
        kalemler: T.bilmiyorum ? [] : T.kalemler.filter(kalemDolu).map(k => ({ ad: k.ad, miktar: sayiOku(k.miktar), birim: k.birim || "adet", tur: k.tur || "urun", malzeme: k.malzeme, aciklama: k.aciklama })),
        butce: T.butce === "" ? "" : sayiOku(T.butce),
        para_birimi: T.para_birimi || "TRY",
        baslangic: T.baslangic || "",
        bitis: T.bitis,
        teslim_adres: T.teslim_adres || "",
        kalite: T.kalite || {},
      };
      const r = await api(T.id ? `/api/portal/talep/${T.id}/guncelle` : "/api/portal/talep", { veri });
      const t = r.talep || r, yeni = !T.id;
      T.id = t.id;
      T.kod = t.kod || T.kod;
      T.dosyalar = t.dosyalar || T.dosyalar;
      if (yeni) { sekmeDepo.sil(YENI_TALEP_K); history.replaceState(null, "", `#talep/${T.id}/duzenle`); }
    }
    async function adimGonder(ev) {
      ev.preventDefault();
      oku();
      hatalariTemizle(form);
      if (adim === 1) { if (dogrula1()) adimaGit(2); return; }
      if (adim === 2) {
        if (!dogrula2()) return;
        await formIsle(form, async () => { await kaydet(); adimaGit(3); });
        return;
      }
      if (yukleniyor()) return;
      await formIsle(form, async () => {
        const r = await api(`/api/portal/talep/${T.id}/gonder`, { veri: {} });
        sekmeDepo.sil(YENI_TALEP_K);
        ozetGecikmeli();
        basariGoster(e, r.talep || { id: T.id, kod: T.kod });
      });
    }

    e.kapat = () => { clearTimeout(kayitZam); if (!T.id && !birak) oku(); };
    if (id) {
      e.kap.innerHTML = geriHtml("#talepler", "Taleplerim") + S.iskelet(4);
      api(`/api/portal/talep/${id}`).then(t => {
        if (!e.canli()) return;
        if (t.durum !== "taslak") { hashYaz(`talep/${id}`, true); return; }
        Object.assign(T, { kod: t.kod || "", baslik: t.baslik || "", aciklama: t.aciklama || "", para_birimi: t.para_birimi || "TRY", baslangic: t.baslangic || "", bitis: t.bitis || "", teslim_adres: t.teslim_adres || "", kalite: t.kalite || {}, dosyalar: t.dosyalar || [] });
        T.butce = t.butce === null || t.butce === undefined || t.butce === "" ? "" : sayiYaz(t.butce);
        T.kalemler = (t.kalemler || []).map(k => ({ ad: k.ad || "", miktar: sayiYaz(k.miktar), birim: k.birim || "adet", tur: S.TUR[k.tur] ? k.tur : "urun", malzeme: k.malzeme || "", aciklama: k.aciklama || "" }));
        T.is_turu = T.kalemler[0]?.tur || "urun";
        T.bilmiyorum = !T.kalemler.length;
        if (!T.kalemler.length) T.kalemler = [bosKalem()];
        ciz();
      }, h => { if (e.canli()) { e.kap.innerHTML = geriHtml("#talepler", "Taleplerim") + yuklemeHata(h); sayfaHazir(e, "Talep"); } });
    } else {
      const k = sekmeDepo.al(YENI_TALEP_K);
      if (k && typeof k === "object") Object.assign(T, k, { id: 0, kod: "", dosyalar: [] });
      if (!Array.isArray(T.kalemler) || !T.kalemler.length) T.kalemler = [bosKalem()];
      ciz();
    }
  }

  function basariGoster(e, t) {
    e.kapat?.();
    e.yenile = null;
    e.kap.innerHTML = `<div class="pt-basari" role="status">
      <svg class="pt-basari-tik" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="29"/><path d="m20 33 8.5 8.5L45 25"/></svg>
      <h1 tabindex="-1">Talebiniz OSTİM'e ulaştı</h1>
      <p class="pt-basari-kod">Talep kodunuz <b>${esc(t.kod || "")}</b></p>
      <p class="kucuk">OSTİM talebinizi inceleyip uygun firmalarla paylaşacak. Gelişmeleri buradan ve e-postayla bildireceğiz.</p>
      <div class="pt-basari-dug"><a class="dug ana" href="#talep/${t.id}">Talebi görüntüle${ik("ok")}</a><a class="dug" href="#talepler">Taleplerim</a></div>
    </div>`;
    document.title = `Talebiniz gönderildi · ${UYGULAMA}`;
    window.scrollTo(0, 0);
    $("h1", e.kap).focus({ preventScroll: true });
    let zam = setTimeout(() => { if (e.canli()) hashYaz(`talep/${t.id}`, true); }, 4500);
    const dur = () => { clearTimeout(zam); zam = null; };
    e.kap.addEventListener("pointerdown", dur, { once: true });
    e.kap.addEventListener("keydown", dur, { once: true });
    e.kapat = dur;
  }

  // ---------------- talep detayı ----------------
  function kalemListeHtml(l, durum) {
    if (!l?.length) return `<p class="kucuk">${["taslak", "yeni", "incelemede"].includes(durum) ? "Kalemleri OSTİM açıklamanızdan çıkaracak." : "Kalem bilgisi yok."}</p>`;
    return `<ol class="pt-kalemler">${l.map((k, i) => {
      const alt = [k.malzeme, k.aciklama].filter(Boolean).join(" · ");
      return `<li><span class="pt-kalem-no" aria-hidden="true">${i + 1}</span><div class="pt-kalem-yazi"><b>${esc(k.ad)}</b>${alt ? `<small>${esc(alt)}</small>` : ""}${S.turCip(k.tur)}</div><span class="pt-kalem-miktar">${esc(S.sayi(k.miktar))} <small>${esc(k.birim || "adet")}</small></span></li>`;
    }).join("")}</ol>`;
  }
  function teklifHtml(t) {
    const k = t.teklif, pb = k.para_birimi || t.para_birimi || "TRY", n = Number(k.firma_sayisi) || 0, eksik = S.eksikYazi(k.kapsam);
    const karar = k.karar === "onay"
      ? `<p class="pt-karar yesil">${ik("tik")}<span>Teklifi ${esc(S.tarih(k.karar_tarih))} tarihinde onayladınız.</span></p>`
      : k.karar === "ret"
        ? `<p class="pt-karar">${ik("kapat")}<span>Teklifi ${esc(S.tarih(k.karar_tarih))} tarihinde reddettiniz.</span></p>`
        : t.izin?.karar
          ? `<div class="pt-teklif-dug"><button type="button" class="dug ana" data-eylem="onay">${ik("tik")}${eksik ? "Bu kadarını onayla" : "Teklifi onayla"}</button><button type="button" class="dug" data-eylem="ret">Reddet</button></div>`
          : "";
    return `<section class="pt-teklif-kart gir" aria-labelledby="teklif-b">
      <div class="pt-teklif-ust"><h2 id="teklif-b">${ik("parilti")}OSTİM teklifi</h2>${k.tarih ? `<span class="kucuk">${esc(S.tarih(k.tarih))}</span>` : ""}</div>
      <p class="pt-teklif-tutar"><span class="sr">Toplam tutar: </span><b data-sp-say="${Number(k.tutar) || 0}" data-sp-anahtar="teklif-${t.id}">${esc(S.para(k.tutar, pb))}</b></p>
      <ul class="pt-teklif-bilgi">
        <li>${ik("takvim")}<span>Teslim</span><b>${esc(S.tarih(k.teslim))}</b></li>
        ${n > 0 ? `<li>${ik("fabrika")}<span>Yapan</span><b>${n > 1 ? `${n} OSTİM firması birlikte yapacak` : "Bir OSTİM firması yapacak"}</b></li>` : ""}
      </ul>
      ${k.notu ? `<p class="pt-teklif-not">${esc(k.notu)}</p>` : ""}
      ${k.kapsam?.length ? `<div class="pt-teklif-kapsam"><h3>${eksik ? "Bu teklif istediğinizin bir bölümünü karşılıyor" : "Bu teklif istediğinizin tamamını karşılıyor"}</h3>${S.kapsam(k.kapsam, { ad2: "Bu teklifte" })}
        ${!eksik ? "" : `<p>${ik("bilgi")}<span>${t.kalan_talep ? `Kalan miktar için <a href="#talep/${Number(t.kalan_talep.id)}">${esc(t.kalan_talep.kod)}</a> numaralı talep açıldı. OSTİM size ikinci bir teklif hazırlıyor.`
          : k.karar === "onay" ? (k.kalan_istek === 0 ? "Kalan miktarı istemediğinizi bildirdiniz." : "OSTİM kalan miktar için yeniden teklif toplayacak. Hazır olunca size haber gelir.")
            : k.karar === "ret" ? "Kalan miktar için OSTİM'e mesaj yazabilirsiniz."
              : "Yazan fiyat yalnız “Bu teklifte” miktarı içindir. Onaylarken kalan miktar için de teklif isteyip istemediğinizi seçersiniz."}</span></p>`}</div>` : ""}
      ${karar}
    </section>`;
  }
  function talepEkrani(e, id, bolum) {
    e.kap.innerHTML = geriHtml("#talepler", "Taleplerim") + S.iskelet(5);
    let T = null, imza = "", sohbet = null, yuk = null, dosyaImza = "";
    const b = n => $(`[data-b="${n}"]`, e.kap);
    const imzaAl = t => JSON.stringify({ ...t, okunmamis: 0, guncelleme: 0 });

    function iskelet() {
      e.kap.innerHTML = `${geriHtml("#talepler", "Taleplerim")}
        <div data-b="ust" class="pt-yigin"></div>
        <nav class="proje-yol" aria-label="Talep bölümleri">
          <button type="button" data-hedef="t-uretim" hidden>${ik("fabrika")} Üretim ve teslimat</button>
          <button type="button" data-hedef="t-odeme" hidden>${ik("para")} Ödemeler</button>
          <button type="button" data-hedef="t-detay">${ik("belge")} Talep ve dosyalar</button>
          <button type="button" data-hedef="t-mesajlar">${ik("sohbet")} Mesajlar</button>
        </nav>
        <section class="kart pt-takip" id="t-uretim" aria-labelledby="t-uretim-b" hidden><div data-b="takip"></div></section>
        <div data-b="teklif" class="pt-yigin pt-teklif-yer"></div>
        <section class="kart" id="t-odeme" data-b="odeme" aria-label="Ödeme" hidden></section>
        <div class="pt-detay-iz" id="t-detay">
          <div class="pt-detay-sol pt-yigin">
            <div data-b="govde" class="pt-yigin"></div>
            <section class="kart" aria-labelledby="t-dosya-b"><h2 id="t-dosya-b">Dosyalar</h2><div data-b="dosya" class="pt-dosya-yer"></div></section>
          </div>
          <aside class="pt-detay-sag pt-yigin" data-b="yan" aria-label="Talep bilgileri"></aside>
        </div>
        <section class="kart pt-mesaj-kart" id="t-mesajlar" aria-labelledby="t-mesaj-b">
          <div class="kart-bas"><h2 id="t-mesaj-b">OSTİM ile mesajlar</h2></div>
          <p class="kart-alt">Sorularınızı yazın; OSTİM ekibi buradan cevaplar.</p>
          <div data-b="sohbet"></div>
        </section>`;
      $(".proje-yol",e.kap).onclick = ev => {
        const dug = ev.target.closest("[data-hedef]");
        if (!dug) return;
        const hedef = $("#"+dug.dataset.hedef,e.kap);
        hedef.tabIndex=-1;
        hedef.focus({preventScroll:true});
        hedef.scrollIntoView({block:"start",behavior:AZ.matches?"auto":"smooth"});
      };
      e.kap.addEventListener("click", tikla);
    }
    // Üretim başlayınca ilerleyişi takip bölümü anlatır; eski adım çizelgesi onun yerini tekrar etmez
    const takipVar = () => !!(U && T.uretim);
    function ustHtml() {
      const t = T, iz = t.izin || {}, n = Number(t.okunmamis) || 0;
      const eylem = [
        iz.gonder ? `<button type="button" class="dug ana" data-eylem="gonder" data-bekle="Gönderiliyor…">${ik("gonder")}Talebi gönder</button>` : "",
        iz.duzenle ? `<a class="dug" href="#talep/${t.id}/duzenle">${ik("duzenle")}Düzenle</a>` : "",
        `<button type="button" class="dug" data-eylem="mesaj">${ik("sohbet")}Mesaj yaz${n ? `<span class="pt-rozet" aria-hidden="true">${n}</span><span class="sr"> (${n} okunmamış)</span>` : ""}</button>`,
        t.durum !== "taslak" ? `<button type="button" class="dug" data-eylem="tekrar" data-bekle="Hazırlanıyor…">${ik("yenile")}Aynısını tekrar iste</button>` : "",
        iz.iptal ? '<button type="button" class="dug hayalet pt-tehlike" data-eylem="iptal">Talebi iptal et</button>' : "",
      ].join("");
      const zaman = !takipVar() && t.adimlar?.length && t.durum !== "taslak"
        ? `<section class="kart pt-zaman" aria-label="Talebin ilerleyişi">${S.adimlar(t.adimlar)}${M_DURUM_NOT[t.durum] ? `<p class="pt-durum-not">${ik("bilgi")}<span>${esc(M_DURUM_NOT[t.durum])}</span></p>` : ""}</section>`
        : "";
      const kapanis = t.durum === "reddedildi" || t.durum === "iptal"
        ? `<div class="uyari">${ik("bilgi")}<div><b>${t.durum === "reddedildi" ? "OSTİM bu talebi karşılayamadı" : "Talep iptal edildi"}</b>${t.red_not ? `<p>${esc(t.red_not)}</p>` : ""}</div></div>`
        : "";
      const teklif = t.teklif && !takipVar() ? teklifHtml(t) : "";
      return `<header class="bas pt-bas">
          <div><div class="pt-ust-satir"><span class="pt-kod">${esc(t.kod)}</span>${durumCip(t.durum)}</div>
          <h1 tabindex="-1">${esc(t.baslik)}</h1>
          <p>${t.durum === "taslak" ? "Taslak; henüz OSTİM'e gönderilmedi." : `Oluşturma ${esc(S.tarih(t.olusturma))} · Son güncelleme ${esc(S.zaman(t.guncelleme))}`}</p></div>
          <div class="bas-dug">${eylem}</div>
        </header>
        ${t.durum === "taslak" ? `<div class="uyari amber">${ik("bilgi")}<span>Bu talep henüz gönderilmedi. Bilgileri kontrol edip “Talebi gönder”e basın.</span></div>` : ""}
        ${kapanis}
        ${t.kaynak ? `<div class="uyari mavi">${ik("bilgi")}<span>Bu talep, <a href="#talep/${Number(t.kaynak.id)}">${esc(t.kaynak.kod)}</a> siparişinizden kalan miktar için açıldı.</span></div>` : ""}
        ${iz.karar ? teklif + zaman : zaman + teklif}`;
    }
    function govdeHtml() {
      const t = T, n = t.kalemler?.length || 0;
      return `<section class="kart" aria-labelledby="t-ihtiyac-b"><h2 id="t-ihtiyac-b">İhtiyaç</h2><p class="pt-metin">${esc(t.aciklama)}</p></section>
        <section class="kart" aria-labelledby="t-kalem-b"><div class="kart-bas"><h2 id="t-kalem-b">Kalemler</h2>${n ? `<span class="kucuk">${n} kalem</span>` : ""}</div>${kalemListeHtml(t.kalemler, t.durum)}</section>`;
    }
    function yanHtml() {
      const t = T, aktif = !["taslak", "tamamlandi", ...KAPALI].includes(t.durum), butce = t.butce !== null && t.butce !== undefined && t.butce !== "";
      return `<section class="kart" aria-labelledby="t-tarih-b"><h2 id="t-tarih-b">Tarihler</h2>
          <dl class="pt-dl">
            <div><dt>En erken başlangıç</dt><dd>${t.baslangic ? esc(S.tarih(t.baslangic)) : "Hemen"}</dd></div>
            <div><dt>Son teslim</dt><dd>${esc(S.tarih(t.bitis))}${aktif && t.bitis ? S.tarihCip(t.bitis) : ""}</dd></div>
          </dl></section>
        <section class="kart" aria-labelledby="t-butce-b"><h2 id="t-butce-b">Bütçe</h2><p class="pt-butce-deger">${butce ? esc(S.para(t.butce, t.para_birimi)) : "Belirtilmedi"}</p><p class="pt-not kucuk">${ik("kilit")}<span>Bütçeniz firmalarla paylaşılmaz.</span></p></section>
        <section class="kart" aria-labelledby="t-adres-b"><div class="kart-bas"><h2 id="t-adres-b">Teslimat adresi</h2>${aktif || t.durum === "taslak" ? '<button type="button" class="dug kucuk hayalet" data-eylem="adres">Değiştir</button>' : ""}</div><p class="pt-metin">${t.teslim_adres ? esc(t.teslim_adres) : "Kayıtlı adresiniz"}</p></section>
        ${t.durum !== "taslak" && window.SPKAL ? '<section class="kart" data-b="kalite" aria-label="Kalite" hidden></section>' : ""}
        ${t.durum === "tamamlandi" ? '<section class="kart" data-b="puan" aria-label="İşi puanlayın"></section>' : ""}
        ${!t.teklif && !KAPALI.includes(t.durum) && window.SP3B ? '<section class="kart sp-tahmin-kart" data-b="tahmin" aria-label="Tahmini fiyat"></section>' : ""}`;
    }
    function dosyaCiz() {
      const iz = T.izin || {}, ekle = !!iz.dosya, sil = iz.dosya_sil ?? ["taslak", "yeni"].includes(T.durum);
      const im = JSON.stringify([ekle, sil, (T.dosyalar || []).map(d => d.id)]);
      if (im === dosyaImza || yuk?.bekleyen?.() > 0) return;
      dosyaImza = im;
      yuk = S.yukleyici(b("dosya"), { dosyalar: T.dosyalar || [], salt: !ekle, yukle: dosyaYukle(id), sil: sil ? dosyaSil(id) : undefined });
    }
    function ciz() {
      const takip = takipVar();
      b("ust").innerHTML = ustHtml();
      b("teklif").innerHTML = takip && T.teklif ? teklifHtml(T) : "";
      b("govde").innerHTML = govdeHtml();
      b("yan").innerHTML = yanHtml();
      dosyaCiz();
      puanCiz();
      odemeCiz();
      window.SP3B?.tahminKart(b("tahmin"), T.id);
      window.SPKAL?.musteri(b("kalite"), T.id);
      ["ust", "teklif", "govde", "dosya", "yan"].forEach(n => S.canlandir(b(n)));
      $("#t-uretim", e.kap).hidden = !takip;
      $('[data-hedef="t-uretim"]',e.kap).hidden=!takip;
      $('[data-hedef="t-odeme"]',e.kap).hidden=b("odeme").hidden;
      if (takip) U.takip(b("takip"), T.uretim, { pid: T.id, yenile: () => { yukle(false, true); ozetGecikmeli(); } });   // kendi hareketini kendisi canlandırır
    }
    function uygula(t) {
      if (!t) { yukle(false, true); return; }
      T = t;
      imza = imzaAl(t);
      ciz();
    }
    async function yukle(ilk, zorla = false) {
      let t;
      try { t = await api(`/api/portal/talep/${id}`); }
      catch (h) { if (ilk && e.canli()) { e.kap.innerHTML = geriHtml("#talepler", "Taleplerim") + yuklemeHata(h); sayfaHazir(e, "Talep"); } return; }
      if (!e.canli()) return;
      const im = imzaAl(t);
      if (!ilk && !zorla && im === imza) { T = t; odemeCiz(); return; }
      if (ilk) iskelet();
      uygula(t);
      if (!ilk) return;
      sayfaHazir(e, T.baslik);
      sohbet = S.sohbet(b("sohbet"), {
        yukle: () => api(`/api/portal/mesajlar?proje_id=${id}`).then(r => { okundu(); return r.mesajlar || []; }),
        gonder: metin => api("/api/portal/mesaj", { veri: { proje_id: id, metin } }).then(r => r.mesaj),
        bos: "Henüz mesaj yok",
        yerTutucu: "OSTİM'e mesajınızı yazın…",
      });
      if (bolum === "uretim" && takipVar()) requestAnimationFrame(() => { $("#t-uretim", e.kap)?.scrollIntoView({ block: "start" }); $("#t-uretim-b", e.kap)?.focus({ preventScroll: true }); });
      if (bolum === "mesajlar") requestAnimationFrame(() => { $("#t-mesajlar", e.kap)?.scrollIntoView({ block: "start" }); $("#t-mesajlar textarea", e.kap)?.focus({ preventScroll: true }); });
    }
    function okundu() {
      if (!T?.okunmamis) return;
      T.okunmamis = 0;
      $$('[data-eylem="mesaj"] .pt-rozet, [data-eylem="mesaj"] .sr', e.kap).forEach(x => x.remove());
      ozetGecikmeli();
    }
    async function talepGonder(d) {
      if (yuk?.bekleyen?.() > 0) { S.tost({ baslik: "Dosyalar yükleniyor", metin: "Yükleme bitince gönderebilirsiniz.", tur: "uyari" }); return; }
      dugmeYukle(d, true);
      try {
        const r = await api(`/api/portal/talep/${id}/gonder`, { veri: {} });
        ozetGecikmeli();
        basariGoster(e, r.talep || T);
      } catch (h) { hataTost(h, "Talep gönderilemedi"); }
      finally { if (d.isConnected) dugmeYukle(d, false); }
    }
    async function talepIptal() {
      const s = await S.onay({ baslik: "Talep iptal edilsin mi?", metin: "OSTİM bu talep üzerindeki çalışmayı durdurur.", evet: "Talebi iptal et", hayir: "Vazgeç", tehlike: true, alan: { etiket: "İptal nedeni", yerTutucu: "İsterseniz kısaca yazın", en: 1000 } });
      if (s === false || !e.canli()) return;
      try {
        const r = await api(`/api/portal/talep/${id}/iptal`, { veri: { notu: typeof s === "string" ? s : "" } });
        uygula(r.talep);
        ozetGecikmeli();
        S.tost({ baslik: "Talep iptal edildi", tur: "bilgi" });
      } catch (h) { hataTost(h, "Talep iptal edilemedi"); }
    }
    async function teklifKarar(karar) {
      const k = T.teklif;
      if (!k) return;
      const pb = k.para_birimi || T.para_birimi || "TRY";
      const eksik = S.eksikYazi(k.kapsam);
      const s = karar === "onay"
        ? await S.onay({ baslik: "Teklifi onaylıyor musunuz?", metin: `${S.para(k.tutar, pb)} tutarındaki teklifi onaylarsanız iş başlar. Teslim: ${S.tarih(k.teslim)}.${eksik ? ` Bu teklifte eksik olan: ${eksik}.` : ""}`, evet: "Teklifi onayla", hayir: "Vazgeç",
          secim: eksik ? { etiket: "Kalan miktar ne olsun?", deger: "1", secenekler: [["1", "Kalanı için de teklif istiyorum", "Bu bölüm şimdi başlar. OSTİM kalan miktar için size ayrı bir teklif getirir."], ["0", "Bu kadarı yeterli", "Yalnız bu teklifteki miktar yapılır."]] } : null })
        : await S.onay({ baslik: "Teklifi reddediyor musunuz?", metin: "Nedeninizi OSTİM ile paylaşın; gerekirse yeni bir teklif hazırlanabilir.", evet: "Teklifi reddet", hayir: "Vazgeç", tehlike: true, alan: { etiket: "Reddetme nedeni", zorunlu: true, enaz: 3, en: 1000, yerTutucu: "Örnek: Fiyat bütçemizin üzerinde" } });
      if (s === false || !e.canli()) return;
      try {
        const r = await api(`/api/portal/talep/${id}/karar`, { veri: karar === "onay" ? { karar, notu: "", kalan: typeof s === "string" ? s : "" } : { karar, notu: typeof s === "string" ? s : "" } });
        uygula(r.talep);
        ozetGecikmeli();
        S.tost(karar === "onay"
          ? { baslik: "Teklifi onayladınız", metin: s === "1" ? "İş başlıyor. Kalan miktar için de teklif istediğiniz OSTİM'e iletildi." : "İş başlıyor. Gelişmeleri buradan izleyebilirsiniz.", tur: "basari" }
          : { baslik: "Teklifi reddettiniz", metin: "Nedeniniz OSTİM'e iletildi.", tur: "bilgi" });
      } catch (h) { hataTost(h, "Kararınız kaydedilemedi"); }
    }
    function tikla(ev) {
      const d = ev.target.closest("[data-eylem]");
      if (!d || !T) return;
      const ne = d.dataset.eylem;
      if (ne === "mesaj") {
        $("#t-mesajlar", e.kap)?.scrollIntoView({ block: "start", behavior: AZ.matches ? "auto" : "smooth" });
        $("#t-mesajlar textarea", e.kap)?.focus({ preventScroll: true });
      } else if (ne === "gonder") talepGonder(d);
      else if (ne === "iptal") talepIptal();
      else if (ne === "onay" || ne === "ret") teklifKarar(ne);
      else if (ne === "tekrar") tekrarIste(d);
      else if (ne === "adres") adresDegistir();
    }
    async function tekrarIste(d) {
      if (!confirm("Bu işin bir kopyası taslak olarak açılsın mı? Tarihleri seçip gönderirsiniz.")) return;
      d.disabled = true;
      try { const r = await api(`/api/portal/talep/${id}/tekrar`, { veri: {} }); location.hash = `#talep/${Number(r.id)}/duzenle`; }
      catch (h) { hataTost(h, "Kopya açılamadı."); d.disabled = false; }
    }
    async function adresDegistir() {
      const yeni = prompt("Teslimat adresi (boş bırakırsanız kayıtlı adresiniz kullanılır):", T.teslim_adres || "");
      if (yeni === null) return;
      try { await api(`/api/portal/talep/${id}/adres`, { veri: { adres: yeni.trim() } }); S.tost({ baslik: "Teslimat adresi kaydedildi", tur: "basari" }); yukle(false, true); }
      catch (h) { hataTost(h, "Adres kaydedilemedi."); }
    }
    // Havale adımı: tutar, hesap ve "ödemeyi yaptım" bildirimi. Dekont isteğe bağlı.
    let odemeImza = "";
    async function odemeCiz(yeni) {
      const el = b("odeme");
      if (!el || !["uretimde", "tamamlandi"].includes(T.durum)) { if (el) el.hidden = true; return; }
      let o = yeni;
      if (!o) { try { o = await api(`/api/portal/talep/${id}/odeme`); } catch { return; } }
      if (!e.canli() || !o.onayli) return;
      const im = JSON.stringify(o);
      if (im === odemeImza) return;
      odemeImza = im;
      const p = n => esc(S.para(n, o.para_birimi)), h = o.hesap, bitti = o.kalan <= 0.009;
      const BD = { bekliyor: ["amber", "OSTİM kontrol ediyor"], onay: ["yesil", "Onaylandı"], ret: ["kirmizi", "Onaylanmadı"] };
      const onaysiz = o.bildirimler.filter(x => x.durum === "bekliyor").reduce((a, x) => a + x.tutar, 0);
      const oner = Math.max(0, (o.pesinat_kalan || o.kalan) - onaysiz);
      const satir = (ad, v, kopya) => v ? `<div><dt>${ad}</dt><dd>${esc(v)}${kopya ? ` <button type="button" class="dug kucuk hayalet" data-kopya="${esc(kopya)}">Kopyala</button>` : ""}</dd></div>` : "";
      $('[data-hedef="t-odeme"]',e.kap).hidden=false;
      el.hidden = false;
      el.innerHTML = `<div class="kart-bas"><h2>Ödeme</h2><span class="cip ${bitti ? "yesil" : "amber"}">${bitti ? "Ödendi" : `${p(o.kalan)} kaldı`}</span></div>
        <p class="pt-metin">Toplam ${p(o.alinacak)}, ödenen ${p(o.alinan)}.${!bitti && o.pesinat_kalan > 0 ? ` Başlangıçta istenen (%${Number(o.pesinat_oran)}): <b>${p(o.pesinat_kalan)}</b>.` : ""}</p>
        ${bitti ? "" : h ? `<dl class="pt-dl">${satir("Hesap sahibi", h.ad)}${satir("Banka", h.banka)}${satir("IBAN", h.iban.replace(/(.{4})(?=.)/g, "$1 "), h.iban)}${satir("Açıklamaya yazın", o.kod, o.kod)}</dl>` : '<p class="kucuk">Hesap bilgisi için OSTİM’e mesaj yazabilirsiniz.</p>'}
        ${bitti ? "" : `<form class="pt-odeme-form" novalidate><h3>Ödemeyi yaptım</h3>
          <label class="alan-g">Yatırdığınız tutar<input class="g" name="tutar" inputmode="decimal" required value="${oner ? esc(sayiYaz(oner)) : ""}"></label>
          <label class="alan-g">Tarih<input class="g" name="tarih" type="date" max="${bugun()}" value="${bugun()}"></label>
          <label class="alan-g">Not (isteğe bağlı)<input class="g" name="aciklama" maxlength="300"></label>
          <label class="alan-g">Dekont (isteğe bağlı; PDF ya da fotoğraf)<input class="g" name="dekont" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp"></label>
          <button class="dug ana" type="submit" data-bekle="Gönderiliyor…">Ödemeyi bildir</button></form>`}
        ${o.bildirimler.length ? `<h3>Bildirimleriniz</h3><ul class="pt-odeme-liste">${o.bildirimler.map(x => `<li><span>${esc(S.tarih(x.tarih))}</span><b>${p(x.tutar)}</b><span class="cip ${BD[x.durum][0]}">${BD[x.durum][1]}</span>${x.dekont ? `<a href="/api/portal/dekont/${Number(x.id)}" target="_blank" rel="noopener">Dekont</a>` : ""}${x.neden ? `<small>${esc(x.neden)}</small>` : ""}</li>`).join("")}</ul>` : ""}`;
      $$("[data-kopya]", el).forEach(d => { d.onclick = async () => { try { await navigator.clipboard.writeText(d.dataset.kopya); S.tost({ baslik: "Kopyalandı", tur: "basari" }); } catch { S.tost({ baslik: "Kopyalanamadı", tur: "hata" }); } }; });
      const f = $("form", el);
      if (f) f.onsubmit = async ev => {
        ev.preventDefault();
        const t = sayiOku(f.tutar.value), d = $('button[type="submit"]', f), dosya = f.dekont.files[0];
        if (!(t > 0)) { S.tost({ baslik: "Yatırdığınız tutarı yazın", tur: "hata" }); f.tutar.focus(); return; }
        const veri = { tutar: t, tarih: f.tarih.value, aciklama: f.aciklama.value.trim() };
        if (dosya) veri.dekont = dosya;
        dugmeYukle(d, true);
        try { const r = await api(`/api/portal/talep/${id}/odeme`, { veri }); S.tost({ baslik: "Ödeme bildiriminiz OSTİM’e iletildi", tur: "basari" }); odemeCiz(r); }
        catch (x) { hataTost(x, "Bildirim gönderilemedi"); }
        finally { if (d.isConnected) dugmeYukle(d, false); }
      };
    }
    async function puanCiz() {
      const el = $('[data-b="puan"]', e.kap);
      if (!el || el.dataset.yuklendi) return;
      el.dataset.yuklendi = "1";
      let x;
      try { x = await api(`/api/portal/talep/${id}/ek`); } catch { return; }
      if (x.puan) { el.innerHTML = `<h2>Puanınız</h2><p class="pt-puan-yildiz" aria-label="${x.puan.puan} / 5">${"★".repeat(x.puan.puan)}${"☆".repeat(5 - x.puan.puan)}</p>${x.puan.yorum ? `<p class="pt-metin">${esc(x.puan.yorum)}</p>` : ""}<p class="kucuk">Teşekkürler.</p>`; return; }
      if (!x.puanlanabilir) { el.remove(); return; }
      el.innerHTML = `<h2>İşi puanlayın</h2><form class="pt-puan" novalidate><fieldset><legend class="kucuk">İş nasıl geçti?</legend><div class="pt-puan-yildizlar">${[5, 4, 3, 2, 1].map(n => `<input type="radio" name="puan" value="${n}" id="pp-${n}"><label for="pp-${n}" title="${n} / 5">★</label>`).join("")}</div></fieldset>
        <textarea class="g" name="yorum" rows="2" maxlength="1000" placeholder="Eklemek istediğiniz (isteğe bağlı)"></textarea><button class="dug ana kucuk" type="submit">Puanı gönder</button></form>`;
      $("form", el).onsubmit = async ev => {
        ev.preventDefault();
        const f = ev.target;
        if (!f.puan.value) { S.tost({ baslik: "Bir puan seçin", tur: "hata" }); return; }
        try { await api(`/api/portal/talep/${id}/puan`, { veri: { puan: f.puan.value, yorum: f.yorum.value.trim() } }); delete el.dataset.yuklendi; puanCiz(); }
        catch (h) { hataTost(h, "Puan gönderilemedi."); }
      };
    }

    e.yenile = v => {
      if (!ilgili(v, id)) return;
      yukle(false);
      sohbet?.yenile();
    };
    e.kapat = () => sohbet?.kapat();
    yukle(true);
  }

  // ---------------- gelen projeler, projelerim ----------------
  const davetSira = s => (a, b) => (s === "bekleyen"
    ? String(a.cevap_son || "9999").localeCompare(String(b.cevap_son || "9999"))
    : zamanSayi(b.olusturma) - zamanSayi(a.olusturma));
  const uretimde = d => ["onaylandi", "tamamlandi"].includes(d.proje?.asama);
  function davetKart(d, i, gir, uretimBag = false) {
    const p = d.proje || {}, bekliyor = !d.kilitli && (d.durum === "bekliyor" || d.durum === "suresi_doldu");
    const zaman = bekliyor && d.cevap_son ? S.tarihCip(d.cevap_son, "Cevap") : d.cevap_tarih ? `<span class="pt-kart-zaman">Cevap ${esc(S.zaman(d.cevap_tarih))}</span>` : "";
    return `<li class="pt-kart${gir ? " gir" : ""}${bekliyor ? " pt-vurgu" : ""}" style="--i:${i}">
      <div class="pt-kart-ust"><span class="pt-kart-sembol">${ik(bekliyor?"saat":"proje")}</span><span class="pt-kod">${esc(p.kod)}</span><span class="pt-kart-cipler">${S.davetCip(d.durum)}${p.asama && p.asama !== "cevap_bekleniyor" ? S.durumCip(p.asama) : ""}</span>${rozet(d.okunmamis, "okunmamış mesaj")}</div>
      <h2 class="pt-kart-baslik"><a class="pt-kart-bag" href="#davet/${d.id}">${esc(p.baslik)}</a></h2>
      <p class="pt-kart-alt">${esc(d.kalem_ozet || "Kalem ayrıntıları proje sayfasında.")}</p>
      ${d.durum === "sonra" && d.baslar ? `<p class="pt-sonra-satir">${ik("takvim")}<span>${esc(tarihtenSonra(d.baslar))}</span></p>` : ""}
      <div class="pt-kart-dip"><span class="pt-mini-bilgi">${ik("takvim")}<span>İstenen: ${esc(aralik(d.istenen?.baslangic, d.istenen?.bitis))}</span></span>${zaman}${Number(d.atanan_toplam) > 0 ? `<span class="pt-mini-bilgi yesil">${ik("anlasma")}<span>Size ayrılan: ${esc(S.sayi(d.atanan_toplam))}</span></span>` : ""}</div>
      ${uretimBag && U && uretimde(d) && Number(d.atanan_toplam) > 0 ? `<a class="dug pt-kart-eylem" href="#uretimim/${d.id}">${ik("fabrika")}${d.proje.asama === "tamamlandi" ? "Üretim kayıtları" : "Üretimi güncelle"}</a>` : ""}
    </li>`;
  }
  function davetlerEkrani(e, q) {
    e.kap.innerHTML = baslikHtml("Gelen projeler", "Teklif davetlerini inceleyin ve yanıt sürelerini takip edin.", `<a class="dug" href="#kapasite">${ik("gosterge")}Kapasitem</a><a class="dug ana" href="#uretimim">${ik("fabrika")}Üretimim</a>`) +
      `<div class="pt-ust-serit" data-b="uyari"></div><div class="pt-ust-serit" data-b="yedek"></div>
      <div class="sekmeler pt-sekmeler pt-davet-durum" role="tablist" aria-label="Projeleri süz">${SUZGEC.map(([k, a]) => `<button type="button" role="tab" id="dv-s-${k}" data-s="${k}" aria-controls="dv-panel" aria-selected="false" tabindex="-1">${ik(k==="bekleyen"?"saat":k==="cevaplanan"?"tik":"gelen")}<span>${a}</span><span class="pt-sekme-say" data-say-s="${k}"></span></button>`).join("")}</div>
      <div class="pt-sekme-panel" id="dv-panel" role="tabpanel">${S.iskelet(4)}</div>`;
    sayfaHazir(e, "Gelen projeler");
    const panel = $("#dv-panel", e.kap), liste = $("[role=tablist]", e.kap);
    let secili = q.get("s") || "", veri = null, imza = "";
    const filtrele = listeAraclari(panel);
    const yedek = U?.yedekKutusu($('[data-b="yedek"]', e.kap), e);
    if (K) api("/api/portal/kapasite").then(r => { if (e.canli()) $('[data-b="uyari"]', e.kap).innerHTML = K.uyariHtml(r?.ozet); }).catch(() => {});
    function ciz(gir) {
      if (!veri) return;
      const s = SUZGEC.find(x => x[0] === secili) || SUZGEC[2];
      secili = s[0];
      sekmeIsaretle(liste, $(`[data-s="${secili}"]`, liste), false);
      panel.setAttribute("aria-labelledby", `dv-s-${secili}`);
      SUZGEC.forEach(([k, , fn]) => { const n = veri.filter(fn).length; $(`[data-say-s="${k}"]`, liste).textContent = String(n); });
      const l = veri.filter(s[2]).sort(davetSira(secili));
      const bos = { bekleyen: ["Cevap bekleyen proje yok", "OSTİM size yeni bir proje gönderdiğinde burada görünür; ayrıca e-posta alırsınız."], cevaplanan: ["Henüz cevap vermediniz", "Cevap verdiğiniz projeler burada listelenir."], hepsi: ["Henüz size gelen proje yok", "OSTİM size uygun bir proje bulduğunda burada görünür."] }[secili];
      panel.innerHTML = l.length ? `<ul class="pt-kartlar">${l.map((d, i) => davetKart(d, i, gir)).join("")}</ul>` : S.bos(bos[0], bos[1], "proje");
      filtrele(l);
      S.canlandir(panel);
    }
    sekmeKur(liste, btn => { secili = btn.dataset.s; history.replaceState(null, "", `#davetler?s=${secili}`); ciz(true); });
    async function yukle(ilk) {
      let r;
      try { r = await api("/api/portal/davetler"); }
      catch (h) { if (ilk && e.canli()) panel.innerHTML = yuklemeHata(h); return; }
      if (!e.canli()) return;
      const l = r.davetler || [], im = JSON.stringify(l);
      if (!ilk && im === imza) return;
      imza = im;
      veri = l;
      if (!SUZGEC.some(s => s[0] === secili)) secili = l.some(SUZGEC[0][2]) ? "bekleyen" : "hepsi";
      ciz(ilk);
    }
    e.yenile = () => { yukle(false); yedek?.yenile?.(); };
    yukle(true);
  }
  function projelerimEkrani(e) {
    e.kap.innerHTML = baslikHtml("Projelerim", "Kabul ettiğiniz projeleri ve firmanıza ayrılan işleri takip edin.") + `<div class="pt-liste-yer">${S.iskelet(4)}</div>`;
    sayfaHazir(e, "Projelerim");
    const yer = $(".pt-liste-yer", e.kap);
    const filtrele = listeAraclari(yer,[
      ["Tüm projeler","proje",()=>true],
      ["Onaylanan","anlasma",d=>d.proje?.asama==="onaylandi"],
      ["Tamamlanan","tik",d=>d.proje?.asama==="tamamlandi"],
      ["Yeni mesajı olanlar","sohbet",d=>Number(d.okunmamis)>0]
    ]);
    let imza = "";
    async function yukle(ilk) {
      let r;
      try { r = await api("/api/portal/davetler"); }
      catch (h) { if (ilk && e.canli()) yer.innerHTML = yuklemeHata(h); return; }
      if (!e.canli()) return;
      const l = (r.davetler || []).filter(d => Number(d.atanan_toplam) > 0 || d.durum === "kabul")
        .sort((a, b) => (ASAMA_SIRA[a.proje?.asama] ?? 9) - (ASAMA_SIRA[b.proje?.asama] ?? 9) || zamanSayi(b.olusturma) - zamanSayi(a.olusturma));
      const im = JSON.stringify(l);
      if (!ilk && im === imza) return;
      imza = im;
      yer.innerHTML = l.length
        ? `<ul class="pt-kartlar">${l.map((d, i) => davetKart(d, i, ilk, true)).join("")}</ul>`
        : `<div class="pt-bos-buyuk">${S.bos("Henüz projeniz yok", "“Varım” dediğiniz projeler ve size iş ayrılan projeler burada görünür.", "fabrika")}<a class="dug" href="#davetler">Gelen projelere bakın</a></div>`;
      filtrele(l);
      S.canlandir(yer);
    }
    e.yenile = () => yukle(false);
    yukle(true);
  }

  // ---------------- ödemelerim (firma) ----------------
  // Ödemeleri OSTİM elle işler. Firma yalnız kendi hak edişini görür; müşteri fiyatı ve OSTİM payı görünmez.
  function odemelerimEkrani(e) {
    e.kap.innerHTML = baslikHtml("Ödemelerim", "Size verilen işlerin tutarı, OSTİM'in ödediği ve kalan alacağınız.") + `<div class="pt-liste-yer">${S.iskelet(3)}</div>`;
    sayfaHazir(e, "Ödemelerim");
    const yer = $(".pt-liste-yer", e.kap);
    async function yukle(ilk) {
      let r;
      try { r = await api("/api/portal/odemelerim"); } catch (h) { if (ilk && e.canli()) yer.innerHTML = yuklemeHata(h); return; }
      if (!e.canli()) return;
      const p = (n, pb) => esc(S.para(n, pb));
      yer.innerHTML = r.isler.length ? `<div class="pt-odeme-ozet"><div><small>Alacağınız</small><b>${p(r.toplam_kalan)}</b></div><div><small>Bugüne kadar ödenen</small><b>${p(r.toplam_odenen)}</b></div></div>
        <ul class="pt-kartlar">${r.isler.map(i => `<li class="pt-kart"><div class="pt-kart-ust"><span class="pt-kod">${esc(i.kod || "")}</span>${i.kalan > 0.009 ? `<span class="cip amber">${p(i.kalan, i.para_birimi)} alacak</span>` : '<span class="cip yesil">Ödendi</span>'}</div>
          <h3><a href="#davet/${Number(i.davet_id)}">${esc(i.baslik)}</a></h3><p class="kucuk">Size verilen iş ${p(i.borc, i.para_birimi)} · ödenen ${p(i.odenen, i.para_birimi)}</p>
          ${i.odemeler.length ? `<ul class="pt-odeme-liste">${i.odemeler.map(o => `<li><span>${esc(S.tarih(o.tarih))}</span><b>${p(o.tutar, i.para_birimi)}</b>${o.aciklama ? `<small>${esc(o.aciklama)}</small>` : ""}</li>`).join("")}</ul>` : '<p class="kucuk">Henüz ödeme yapılmadı.</p>'}</li>`).join("")}</ul>`
        : `<div class="pt-bos-buyuk">${S.bos("Henüz ödeme yok", "Müşterinin onayladığı işleriniz burada, ödeme durumuyla görünür.", "para")}</div>`;
      S.canlandir(yer);
    }
    e.yenile = () => yukle(false);
    yukle(true);
  }

  // ---------------- çalışan bul (firma) ----------------
  // Adayın adı ve iletişimi firmaya gösterilmez; görüşme isteği OSTİM'e gider.
  function cvEkrani(e) {
    e.kap.innerHTML = baslikHtml("Çalışan bul", "OSTİM’in CV havuzundan size uygun adaylar. Adayın adı ve iletişimi OSTİM’dedir; görüşmek isterseniz OSTİM sizi buluşturur.") +
      `<section class="kart"><form class="pt-cv-form" novalidate><label class="alan-g">Kimi arıyorsunuz? (isteğe bağlı)<input class="g" name="aranan" maxlength="500" placeholder="Örnek: 3 yıl deneyimli CNC operatörü"><small class="kucuk">Boş bırakırsanız açık ilanlarınıza ve yaptığınız işe bakılır.</small></label>
        <button class="dug ana" type="submit" data-bekle="Aranıyor…">Bana CV bul</button></form></section><div class="pt-liste-yer" data-b="cv" aria-live="polite"></div>`;
    sayfaHazir(e, "Çalışan bul");
    const yer = $('[data-b="cv"]', e.kap), f = $("form", e.kap);
    f.onsubmit = async ev => {
      ev.preventDefault();
      const d = $("button", f);
      dugmeYukle(d, true); yer.innerHTML = S.iskelet(3);
      try {
        const r = await api("/api/portal/cv-bul", { veri: { aranan: f.aranan.value.trim() } });
        if (!e.canli()) return;
        yer.innerHTML = r.adaylar.length ? `<p class="kucuk">${r.tahmin ? "Açık ilanınız yok; uygunluk, yaptığınız işe göre tahmindir. Aradığınız kişiyi yazarsanız sonuç kesinleşir. " : ""}${r.ai ? "" : "Sıralama şu an kabaca benzerliğe göre yapıldı."}</p><ul class="pt-kartlar">${r.adaylar.map(a => `<li class="pt-kart"><div class="pt-kart-ust"><span class="pt-kod">Aday ${Number(a.id)}</span>${a.puan != null ? `<span class="cip ${a.puan >= 60 ? "yesil" : "amber"}">Uygunluk ${Number(a.puan)}/100</span>` : ""}</div>
          <h3>${esc(a.meslek)}</h3><p class="kucuk">${[a.deneyim ? `${esc(S.sayi(a.deneyim))} yıl deneyim` : "", esc(a.egitim)].filter(Boolean).join(" · ")}</p>
          <p class="kucuk">${a.beceriler.map(esc).join(", ")}</p>${a.neden ? `<p>${esc(a.neden)}</p>` : ""}${a.eksik ? `<p class="kucuk"><b>Eksik:</b> ${esc(a.eksik)}</p>` : ""}
          <button type="button" class="dug" data-iste="${Number(a.id)}"${a.istendi ? " disabled" : ""}>${a.istendi ? "İsteğiniz OSTİM’de" : "Görüşmek istiyorum"}</button></li>`).join("")}</ul>`
          : `<div class="pt-bos-buyuk">${S.bos("Uygun aday çıkmadı", r.tahmin ? "Açık ilanınız yok. Aradığınız kişiyi yazarak tekrar deneyin." : "Havuza yeni CV geldikçe tekrar deneyebilirsiniz.", "hesap")}</div>`;
      } catch (h) { if (e.canli()) yer.innerHTML = ""; hataTost(h, "Aday aranamadı"); }
      finally { if (d.isConnected) dugmeYukle(d, false); }
    };
    yer.onclick = async ev => {
      const d = ev.target.closest("[data-iste]");
      if (!d) return;
      d.disabled = true;
      try { await api("/api/portal/cv-iste", { veri: { id: d.dataset.iste } }); d.textContent = "İsteğiniz OSTİM’de"; S.tost({ baslik: "İsteğiniz OSTİM’e iletildi", tur: "basari" }); }
      catch (h) { d.disabled = false; hataTost(h, "İstek gönderilemedi"); }
    };
  }

  // ---------------- davet detayı ----------------
  function davetEkrani(e, id) {
    e.kap.innerHTML = geriHtml("#davetler", "Gelen projeler") + S.iskelet(5);
    let D = null, imza = "", kirli = false, bekleyenD = null, sohbet = null, dosyaImza = "", toplamZam = null;
    const b = n => $(`[data-b="${n}"]`, e.kap);
    const imzaAl = d => JSON.stringify({ ...d, okunmamis: 0 });
    const cevapForm = () => $(".pt-cevap-form", e.kap);

    function iskelet() {
      e.kap.innerHTML = `${geriHtml("#davetler", "Gelen projeler")}
        <div data-b="ust" class="pt-yigin"></div>
        <section data-b="firma-odeme" class="kart firma-odeme" hidden></section>
        <div class="pt-hap" data-b="hap" hidden><button type="button" class="cip mavi" data-yenile>${ik("yenile")}Yeni değişiklikler var · Yenile</button></div>
        <div class="pt-detay-iz">
          <div class="pt-detay-sol pt-yigin">
            <section class="kart" aria-labelledby="d-proje-b"><h2 id="d-proje-b">Proje</h2><div data-b="proje"></div></section>
            <section class="kart pt-cevap-kart" id="d-cevap" aria-labelledby="d-cevap-b"><h2 id="d-cevap-b">Cevabınız</h2><div data-b="cevap"></div></section>
            <section class="kart" data-b="kalite" aria-label="Kalite belgeleri" hidden></section>
          </div>
          <aside class="pt-detay-sag pt-yigin" aria-label="Proje bilgileri">
            <div data-b="yan" class="pt-yigin"></div>
            <section class="kart" aria-labelledby="d-dosya-b"><h2 id="d-dosya-b">Dosyalar</h2><div data-b="dosya"></div></section>
          </aside>
        </div>
        <section class="kart pt-mesaj-kart" id="d-mesajlar" aria-labelledby="d-mesaj-b">
          <div class="kart-bas"><h2 id="d-mesaj-b">OSTİM ile mesajlar</h2></div>
          <p class="kart-alt">Proje hakkındaki sorularınızı OSTİM'e yazın.</p>
          <div data-b="sohbet"></div>
        </section>`;
      e.kap.addEventListener("click", tikla);
      e.kap.addEventListener("input", girdi);
      e.kap.addEventListener("change", degisti);
      e.kap.addEventListener("submit", gonder);
    }
    function payHtml() {
      const satirlar = (D.kalemler || []).filter(k => Number(k.atanan) > 0);
      return `<section class="pt-pay-kart gir" aria-labelledby="pay-b">
        <div class="pt-pay-ust"><span class="pt-pay-ikon">${ik("anlasma")}</span><div><h2 id="pay-b">${D.proje?.asama === "tamamlandi" ? "Tamamlandı." : "Onaylandı."} Size verilen iş: <span data-sp-say="${Number(D.pay.tutar) || 0}" data-sp-anahtar="pay-${D.id}">${esc(S.para(D.pay.tutar, D.para_birimi))}</span></h2><p>Müşteri teklifi onayladı. Yapacağınız iş aşağıda.</p></div></div>
        <ul class="pt-pay-liste">${satirlar.map(k => {
          const m = Number(k.miktar) || 0, a = Number(k.atanan) || 0, o = m > 0 ? Math.min(1, a / m) : 0;
          return `<li><div class="pt-pay-satir"><b>${esc(k.ad)}</b><span><b>${esc(S.sayi(a))}</b> / ${esc(S.sayi(m))} ${esc(k.birim)}</span></div>
            <div class="pt-pay-cubuk" role="img" aria-label="${esc(`${k.ad}: toplam ${S.sayi(m)} ${k.birim} içinden ${S.sayi(a)} ${k.birim} sizde`)}"><i style="--o:${o}"></i></div>
            ${k.birim_fiyat ? `<small>${esc(S.para(k.birim_fiyat, D.para_birimi))} × ${esc(S.sayi(a))} = ${esc(S.para(Number(k.birim_fiyat) * a, D.para_birimi))}${k.teslim ? ` · Teslim ${esc(S.tarih(k.teslim))}` : ""}</small>` : ""}</li>`;
        }).join("")}</ul>
      </section>`;
    }
    function ustHtml() {
      const p = D.proje || {}, acik = !D.kilitli && D.durum !== "geri_alindi";
      return `<header class="bas pt-bas">
          <div><div class="pt-ust-satir"><span class="pt-kod">${esc(p.kod)}</span>${S.davetCip(D.durum)}${p.asama && p.asama !== "cevap_bekleniyor" ? S.durumCip(p.asama) : ""}</div>
          <h1 tabindex="-1">${esc(p.baslik)}</h1>
          <p>İstenen teslim: ${esc(aralik(p.baslangic, p.bitis))}</p></div>
          ${acik && D.cevap_son ? `<div class="bas-dug">${S.tarihCip(D.cevap_son, "Cevap son")}</div>`
            : U && D.pay && uretimde(D) ? `<div class="bas-dug"><a class="dug ana" href="#uretimim/${id}">${ik("fabrika")}${p.asama === "tamamlandi" ? "Üretim kayıtları" : "Üretimi güncelle"}</a></div>` : ""}
        </header>
        ${D.pay ? payHtml() : ""}
        ${D.notu ? `<div class="uyari mavi">${ik("sohbet")}<div><b>OSTİM'in notu</b><p>${esc(D.notu)}</p></div></div>` : ""}`;
    }
    function projeHtml() {
      const p = D.proje || {};
      return `${p.ozet ? `<div class="pt-ai-ozet">${ik("parilti")}<div><b>Kısa özet</b><p>${esc(p.ozet)}</p></div></div>` : ""}<p class="pt-metin" data-icerik>${esc(p.aciklama || "")}</p>`;
    }
    function yanHtml() {
      const p = D.proje || {};
      return `<section class="kart" aria-labelledby="d-istenen-b"><h2 id="d-istenen-b">İstenen tarihler</h2>
        <dl class="pt-dl"><div><dt>En erken başlangıç</dt><dd>${p.baslangic ? esc(S.tarih(p.baslangic)) : "Hemen"}</dd></div><div><dt>Son teslim</dt><dd>${esc(S.tarih(p.bitis))}</dd></div>${D.cevap_tarih ? `<div><dt>Cevabınız</dt><dd>${esc(S.tarihSaat(D.cevap_tarih))}</dd></div>` : ""}</dl></section>`;
    }
    function cevapOzetHtml() {
      if (D.durum === "ret") return `<div class="pt-cevap-ozet"><p><b>Cevabınız: Yokum</b></p>${D.ret_sebep ? `<p class="pt-metin">${esc(D.ret_sebep)}</p>` : ""}</div>`;
      if (D.durum !== "kabul" && D.durum !== "sonra") return `<p class="kucuk">Bu projeye cevap vermediniz.</p>${kalemListeHtml(D.kalemler, "")}`;
      let toplam = 0;
      const satir = (D.kalemler || []).map(k => {
        const a = Number(k.adet) || 0, fy = Number(k.birim_fiyat) || 0, t = a * fy;
        toplam += t;
        const alt = a > 0
          ? `${S.sayi(a)} / ${S.sayi(k.miktar)} ${k.birim} · birim ${S.para(fy, D.para_birimi)}${k.teslim ? ` · teslim ${S.tarih(k.teslim)}` : ""}`
          : `İstenen ${S.sayi(k.miktar)} ${k.birim} · bu kalemde yoksunuz`;
        return `<li><div class="pt-kalem-yazi"><b>${esc(k.ad)}</b><small>${esc(alt)}</small></div><span class="pt-kalem-miktar">${a > 0 ? esc(S.para(t, D.para_birimi)) : "–"}</span></li>`;
      }).join("");
      return `<div class="pt-cevap-ozet"><p><b>Cevabınız: ${D.durum === "sonra" ? "Şu tarihten sonra" : "Varım"}</b></p>${sonraNotHtml()}<ul class="pt-kalemler">${satir}</ul><div class="pt-toplam"><span>Genel toplam</span><b>${esc(S.para(toplam, D.para_birimi))}</b></div>${D.ret_sebep ? `<p class="pt-not">${ik("sohbet")}<span>Notunuz: ${esc(D.ret_sebep)}</span></p>` : ""}</div>`;
    }
    function sonraNotHtml() {
      if (!D.baslar) return "";
      if (D.durum === "sonra") return `<div class="uyari mavi">${ik("takvim")}<div><b>${esc(tarihtenSonra(D.baslar))} yapabilirsiniz dediniz</b>${D.kilitli ? "" : "<p>OSTİM başlangıç tarihinizi değerlendiriyor; kabul ederse size haber verir.</p>"}</div></div>`;
      if (D.durum === "kabul") return `<div class="uyari yesil">${ik("tik")}<div><b>OSTİM başlangıç tarihinizi kabul etti</b><p>En erken başlangıç: ${esc(S.tarih(D.baslar))}</p></div></div>`;
      return "";
    }
    function uyumYaz() {
      if (!K) return "";
      const u = D.kapasite;
      if (!u) return D.kapasite_girildi === false ? `<p class="pt-not pt-uyum-yer">${ik("gosterge")}<span><a href="#kapasite">Aylık kapasitenizi girin</a>, yoğun olduğunuzda sizi uyaralım.</span></p>` : "";
      const oner = tarihMi(u.erken_basla) && (u.durum === "dolu" || (u.kalemler || []).some(k => k.sigar === false));
      const html = K.uyumHtml(u, {
        ad: kid => (D.kalemler || []).find(k => k.kalem_id === kid)?.ad || "",
        eylem: oner ? '<button type="button" class="dug" data-eylem="tarihle-cevap">Bu tarihle cevap ver</button>' : "",
      });
      return html ? `<div class="pt-uyum-yer">${html}</div>` : "";
    }
    const satirHtml = (k, i) => `<fieldset class="pt-cevap-satir" data-i="${i}">
        <legend><b>${esc(k.ad)}</b>${S.turCip(k.tur)}<span>İstenen: ${esc(S.sayi(k.miktar))} ${esc(k.birim)}${k.malzeme ? ` · ${esc(k.malzeme)}` : ""}</span></legend>
        ${k.aciklama ? `<p class="kucuk pt-satir-aciklama" data-icerik>${esc(k.aciklama)}</p>` : ""}
        <div class="pt-cevap-alanlar">
          ${alan({ ad: `c${i}-adet`, etiket: `Yapabileceğiniz miktar (${k.birim || "adet"})`, deger: Number(k.adet) > 0 ? sayiYaz(k.adet) : "", ipucu: `En çok ${S.sayi(k.miktar)}`, oz: 'inputmode="decimal" autocomplete="off" maxlength="16"', ek: `<button type="button" class="dug kucuk pt-tamami" data-tamami="${i}" aria-label="${esc(`${k.ad}: istenen miktarın tamamı`)}">Tamamı</button>` })}
          ${alan({ ad: `c${i}-fiyat`, etiket: `Birim fiyat (${{ USD: "dolar", EUR: "euro" }[D.para_birimi] || "TL"})`, deger: Number(k.birim_fiyat) > 0 ? sayiYaz(k.birim_fiyat) : "", oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
          ${alan({ ad: `c${i}-teslim`, etiket: "Bitirme tarihi", tur: "date", deger: k.teslim || "", oz: `min="${bugun()}"` })}
          <p class="pt-satir-tutar"><span>Satır tutarı</span><b data-satir="${i}">–</b></p>
        </div>
      </fieldset>`;
    function formHtml() {
      const karar = { kabul: "var", sonra: "sonra", ret: "yok" }[D.durum] || "", k = D.kalemler || [], yapar = karar === "var" || karar === "sonra";
      return `${uyumYaz()}${sonraNotHtml()}${D.durum === "suresi_doldu" ? `<div class="uyari amber">${ik("saat")}<span>Cevap süresi doldu; yine de cevabınızı gönderebilirsiniz.</span></div>` : ""}
        ${D.cevap_tarih ? `<p class="pt-not">${ik("tik")}<span>Cevabınızı ${esc(S.tarihSaat(D.cevap_tarih))} tarihinde gönderdiniz. Teklif müşteriye gidene kadar değiştirebilirsiniz.</span></p>` : ""}
        <form class="pt-cevap-form" novalidate>
          <fieldset class="pt-secimler uc">
            <legend class="pt-lejant">Bu projede var mısınız?</legend>
            <label class="pt-secim var"><input type="radio" name="karar" value="var"${karar === "var" ? " checked" : ""}><span class="pt-secim-ikon">${ik("tik")}</span><b>Varım</b><small>İşin tamamını ya da bir kısmını üretebilirim.</small></label>
            <label class="pt-secim sonra"><input type="radio" name="karar" value="sonra"${karar === "sonra" ? " checked" : ""}><span class="pt-secim-ikon">${ik("takvim")}</span><b>Şu tarihten sonra</b><small>Şimdi doluyum, başlayabileceğim tarihi yazayım.</small></label>
            <label class="pt-secim yok"><input type="radio" name="karar" value="yok"${karar === "yok" ? " checked" : ""}><span class="pt-secim-ikon">${ik("kapat")}</span><b>Yokum</b><small>Bu projede yer alamıyorum.</small></label>
          </fieldset>
          <span class="pt-alan-hata" data-hata="karar"></span>
          <div class="pt-var pt-yigin"${yapar ? "" : " hidden"}>
            <div class="pt-sonra-alan"${karar === "sonra" ? "" : " hidden"}>${alan({ ad: "baslar", etiket: "En erken ne zaman başlayabilirsiniz?", tur: "date", deger: D.baslar || "", ipucu: "Teslim tarihleri bu tarihten sonra olmalı.", oz: `min="${bugun()}"` })}</div>
            ${k.length
              ? `<p class="kucuk">Her kalem için üretebileceğiniz miktarı, birim fiyatı ve teslim tarihini yazın. Yapamayacağınız kalemi boş bırakın.</p>
                 <div class="pt-cevap-satirlar">${k.map(satirHtml).join("")}</div>
                 <div class="pt-toplam"><span>Genel toplam</span><b data-toplam>${esc(S.para(0, D.para_birimi))}</b></div>`
              : `<div class="uyari mavi">${ik("bilgi")}<span>Bu projede henüz kalem yok. Sorularınızı aşağıdan OSTİM'e yazın.</span></div>`}
          </div>
          <div class="pt-yok pt-yigin"${karar === "yok" ? "" : " hidden"}>
            ${alan({ ad: "sebep", etiket: "Neden katılamıyorsunuz?", satir: 3, deger: karar === "yok" ? D.ret_sebep || "" : "", oz: 'maxlength="500"' })}
            <div class="cipler pt-hizli" role="group" aria-label="Hazır nedenler">${HIZLI_SEBEP.map(s => `<button type="button" class="cip" data-hizli="${esc(s)}">${esc(s)}</button>`).join("")}</div>
          </div>
          <div class="pt-not-alan"${karar ? "" : " hidden"}>${alan({ ad: "notu", etiket: "OSTİM'e not", istege: true, satir: 2, deger: yapar ? D.ret_sebep || "" : "", oz: 'maxlength="1000"' })}</div>
          <p class="pt-form-hata" role="alert" data-form-hata></p>
          <div class="pt-cevap-alt"><button type="submit" class="dug ana" data-bekle="Gönderiliyor…">${ik("gonder")}${D.cevap_tarih ? "Cevabı güncelle" : "Cevabı gönder"}</button></div>
        </form>`;
    }
    function cevapCiz() {
      const yer = b("cevap"), p = D.proje || {};
      if (D.durum === "geri_alindi") {
        yer.innerHTML = `<div class="uyari mavi">${ik("bilgi")}<span>OSTİM bu daveti geri aldı; bu proje için cevap gerekmiyor.</span></div>${kalemListeHtml(D.kalemler, "")}`;
        return;
      }
      if (D.kilitli) {
        const m = p.asama === "kapandi" ? "Proje kapandı; cevabınız artık değiştirilemez."
          : ["teklif_gitti", "onaylandi", "tamamlandi"].includes(p.asama) ? "Teklif müşteriye gitti; cevabınız kilitlendi." : "Cevabınız şu anda değiştirilemez.";
        yer.innerHTML = `<div class="uyari amber">${ik("kilit")}<span>${m}</span></div>${cevapOzetHtml()}`;
        return;
      }
      yer.innerHTML = formHtml();
      hesapla(false);
    }
    function dosyaCiz() {
      const l = D.proje?.dosyalar || [], im = JSON.stringify(l.map(x => x.id));
      if (im === dosyaImza) return;
      dosyaImza = im;
      S.yukleyici(b("dosya"), { dosyalar: l, salt: true });
    }
    function hesapla(canli = true) {
      const f = cevapForm();
      if (!f) return;
      let toplam = 0;
      (D.kalemler || []).forEach((k, i) => {
        const a = sayiOku(f.elements[`c${i}-adet`]?.value), fy = sayiOku(f.elements[`c${i}-fiyat`]?.value);
        const t = a > 0 && fy > 0 ? a * fy : 0;
        toplam += t;
        const el = $(`[data-satir="${i}"]`, f);
        if (el) el.textContent = t > 0 ? S.para(Math.round(t * 100) / 100, D.para_birimi) : "–";
      });
      toplam = Math.round(toplam * 100) / 100;
      clearTimeout(toplamZam);
      const yaz = () => {
        const el = $("[data-toplam]", f);
        if (!el) return;
        const yeni = document.createElement("b");
        yeni.dataset.toplam = "";
        yeni.dataset.spSay = String(toplam);
        yeni.dataset.spAnahtar = `dv-toplam-${id}`;
        yeni.textContent = S.para(toplam, D.para_birimi);
        el.replaceWith(yeni);
        S.canlandir(yeni.parentElement);
      };
      if (canli) toplamZam = setTimeout(yaz, 250);
      else yaz();
    }
    function uygula(d, ilk = false) {
      D = d;
      imza = imzaAl(d);
      bekleyenD = null;
      kirli = false;
      if (ilk) iskelet();
      b("hap").hidden = true;
      b("ust").innerHTML = ustHtml();
      b("proje").innerHTML = projeHtml();
      b("yan").innerHTML = yanHtml();
      cevapCiz();
      dosyaCiz();
      window.SPKAL?.firma(b("kalite"), id);
      S.canlandir(e.kap);
      if (!ilk) return;
      sayfaHazir(e, D.proje?.baslik || "Proje");
      const pid = D.proje?.id;
      sohbet = S.sohbet(b("sohbet"), {
        yukle: () => api(`/api/portal/mesajlar?proje_id=${pid}`).then(r => { if (D.okunmamis) { D.okunmamis = 0; ozetGecikmeli(); } return r.mesajlar || []; }),
        gonder: metin => api("/api/portal/mesaj", { veri: { proje_id: pid, metin } }).then(r => r.mesaj),
        bos: "Henüz mesaj yok",
        yerTutucu: "OSTİM'e mesajınızı yazın…",
      });
    }
    let odemeSira=0;
    async function firmaOdemesi(d) {
      const el=b("firma-odeme"), sira=++odemeSira;
      if (!el) return;
      if (!d.pay || !uretimde(d)) { el.hidden=true; return; }
      const bag = '<a class="bagla" href="#odemelerim">Tüm ödemeler</a>';
      try {
        const sonuc=await api("/api/portal/odemelerim");
        if (!e.canli() || sira!==odemeSira) return;
        const is=sonuc.isler.find(i=>Number(i.davet_id)===Number(id));
        if(!is) { el.hidden=true; return; }
        const tutar=n=>esc(S.para(n,is.para_birimi));
        el.hidden=false;
        const acik=el.querySelector("details")?.open;
        el.innerHTML=`<div class="kart-bas"><h2>Proje ödemeleri</h2>${bag}</div>
          <div class="ek-kutular">${[["İş bedeli",is.borc],["Ödenen",is.odenen],["Kalan alacak",is.kalan]].map(([a,v])=>`<div class="ek-kutu"><small>${a}</small><b>${tutar(v)}</b></div>`).join("")}</div>
          ${is.odemeler.length ? `<details ${acik?"open":""}><summary>Ödeme geçmişi (${is.odemeler.length})</summary><ul class="pt-odeme-liste">${is.odemeler.map(o=>`<li><span>${esc(S.tarih(o.tarih))}</span><b>${tutar(o.tutar)}</b><small>${esc(o.aciklama||"")}</small></li>`).join("")}</ul></details>` : ""}`;
      } catch {
        if (e.canli() && sira===odemeSira) { el.hidden=false; el.innerHTML=`Ödeme bilgisi alınamadı. ${bag}`; }
      }
    }
    async function yukle(ilk, zorla = false) {
      let d;
      try { d = await api(`/api/portal/davet/${id}`); }
      catch (h) { if (ilk && e.canli()) { e.kap.innerHTML = geriHtml("#davetler", "Gelen projeler") + yuklemeHata(h); sayfaHazir(e, "Proje"); } return; }
      if (!e.canli()) return;
      if (!ilk) firmaOdemesi(d);
      const im = imzaAl(d);
      if (!ilk && !zorla && im === imza) return;
      if (!ilk && !zorla && kirli) { bekleyenD = d; b("hap").hidden = false; return; }
      uygula(d, ilk);
      if (ilk) firmaOdemesi(d);
    }
    function girdi(ev) {
      if (!ev.target.closest(".pt-cevap-form")) return;
      kirli = true;
      if (/^c\d+-(adet|fiyat)$/.test(ev.target.name)) hesapla();
    }
    function degisti(ev) {
      const f = ev.target.closest(".pt-cevap-form");
      if (!f) return;
      kirli = true;
      if (ev.target.name === "baslar") teslimSiniri(f);
      if (ev.target.name === "karar") kararGoster(f, ev.target.value);
    }
    function kararGoster(f, v) {
      const yapar = v === "var" || v === "sonra";
      $(".pt-var", f).hidden = !yapar;
      $(".pt-sonra-alan", f).hidden = v !== "sonra";
      $(".pt-yok", f).hidden = v !== "yok";
      $(".pt-not-alan", f).hidden = false;
      hatalariTemizle(f);
      teslimSiniri(f);
      if (yapar) hesapla(false);
    }
    // Takvimde başlangıçtan önceki günler seçilemesin
    function teslimSiniri(f) {
      const bt = bugun(), bas = f.elements.karar.value === "sonra" ? f.elements.baslar.value : "";
      $$('input[name$="-teslim"]', f).forEach(g => { g.min = tarihMi(bas) && bas > bt ? bas : bt; });
    }
    // Kapasite şeridindeki öneriyi forma taşır; kullanıcının yazdığı tarihlere dokunmaz
    function tarihleCevap() {
      const f = cevapForm(), u = D.kapasite;
      if (!f || !u) return;
      const r = $('input[name="karar"][value="sonra"]', f), bt = bugun(), bas = f.elements.baslar;
      r.checked = true;
      if (!bas.value && tarihMi(u.erken_basla)) bas.value = u.erken_basla < bt ? bt : u.erken_basla;
      (D.kalemler || []).forEach((k, i) => {
        const g = f.elements[`c${i}-teslim`], bit = (u.kalemler || []).find(x => x.kalem_id === k.kalem_id)?.erken_bit;
        if (g && !g.value && tarihMi(bit)) g.value = bit;
      });
      kirli = true;
      kararGoster(f, "sonra");
      $(".pt-secimler", f).scrollIntoView({ block: "start", behavior: AZ.matches ? "auto" : "smooth" });
      const bosAdet = $$('input[name$="-adet"]', f).find(g => !g.value.trim());
      (bosAdet || bas).focus({ preventScroll: true });
      duyur("“Şu tarihten sonra” seçildi, tarihler dolduruldu. Miktar ve fiyatı yazıp gönderin.");
    }
    function tikla(ev) {
      const t = ev.target.closest("button");
      if (!t) return;
      if (t.matches("[data-yenile]")) {
        if (bekleyenD) uygula(bekleyenD);
        else yukle(false, true);
        duyur("Proje bilgileri güncellendi.");
        return;
      }
      if (t.matches('[data-eylem="tarihle-cevap"]')) { tarihleCevap(); return; }
      const f = t.closest(".pt-cevap-form");
      if (!f) return;
      if (t.matches("[data-tamami]")) {
        const i = Number(t.dataset.tamami), k = D.kalemler[i];
        f.elements[`c${i}-adet`].value = sayiYaz(k.miktar);
        alanHata(f, `c${i}-adet`, "");
        kirli = true;
        hesapla();
      } else if (t.matches("[data-hizli]")) {
        const ta = f.elements.sebep, s = t.dataset.hizli, v = ta.value.trim();
        if (!v.toLocaleLowerCase("tr").includes(s.toLocaleLowerCase("tr"))) ta.value = v ? `${v}, ${s.toLocaleLowerCase("tr")}` : s;
        alanHata(f, "sebep", "");
        kirli = true;
      }
    }
    async function gonder(ev) {
      const f = ev.target.closest(".pt-cevap-form");
      if (!f) return;
      ev.preventDefault();
      hatalariTemizle(f);
      const karar = f.elements.karar.value, notu = (f.elements.notu?.value || "").trim();
      let veri = null;
      if (!karar) alanHata(f, "karar", "Cevabınızı seçin.");
      else if (karar === "var" || karar === "sonra") {
        const k = D.kalemler || [], bt = bugun();
        const bas = karar === "sonra" ? f.elements.baslar.value : "";
        if (karar === "sonra") {
          if (!tarihMi(bas)) alanHata(f, "baslar", "Başlayabileceğiniz tarihi seçin.");
          else if (bas < bt) alanHata(f, "baslar", "Bugün ya da sonrası bir tarih seçin.");
        }
        if (!k.length) formHata(f, "Bu projede kalem yok; şimdilik yalnız “Yokum” diyebilirsiniz.");
        const satirlar = k.map((x, i) => {
          const hamA = f.elements[`c${i}-adet`].value.trim(), a = hamA ? sayiOku(hamA) : 0;
          const hamF = f.elements[`c${i}-fiyat`].value.trim(), fy = hamF ? sayiOku(hamF) : NaN;
          const ts = f.elements[`c${i}-teslim`].value;
          if (!(a >= 0) || a > Number(x.miktar)) alanHata(f, `c${i}-adet`, `0 ile ${S.sayi(x.miktar)} arasında bir miktar yazın.`);
          else if (a > 0) {
            if (!(fy > 0 && fy <= 1e9)) alanHata(f, `c${i}-fiyat`, hamF ? "Geçerli bir birim fiyat yazın. Örnek: 12,50" : "Birim fiyatı yazın.");
            if (!tarihMi(ts)) alanHata(f, `c${i}-teslim`, "Teslim tarihini seçin.");
            else if (ts < bt) alanHata(f, `c${i}-teslim`, "Bugün ya da sonrası bir tarih seçin.");
            else if (tarihMi(bas) && ts < bas) alanHata(f, `c${i}-teslim`, "Teslim, başlangıç tarihinizden önce olamaz.");
          }
          return { kalem_id: x.kalem_id, adet: a > 0 ? a : 0, birim_fiyat: a > 0 && fy > 0 ? fy : null, teslim: a > 0 && tarihMi(ts) ? ts : null };
        });
        if (k.length && !f.querySelector("[aria-invalid=true]") && !satirlar.some(s => s.adet > 0)) alanHata(f, "c0-adet", "En az bir kaleme miktar yazın.");
        veri = { karar, kalemler: satirlar, notu, ...(karar === "sonra" ? { baslar: bas } : {}) };
      } else {
        const sebep = f.elements.sebep.value.trim();
        if (sebep.length < 3 || sebep.length > 500) alanHata(f, "sebep", sebep ? "Nedeni 3–500 karakterle yazın." : "Neden katılamadığınızı kısaca yazın.");
        veri = { karar, sebep, notu };
      }
      if (notu.length > 1000) alanHata(f, "notu", "Not en çok 1000 karakter olabilir.");
      if (ilkHata(f)) return;
      await formIsle(f, async () => {
        const r = await api(`/api/portal/davet/${id}/cevap`, { veri });
        uygula(r);
        ozetGecikmeli();
        S.tost(karar === "var"
          ? { baslik: "Cevabınız gönderildi", metin: "OSTİM teklifi hazırlarken cevabınızı kullanacak.", tur: "basari" }
          : karar === "sonra" ? { baslik: "Cevabınız gönderildi", metin: "OSTİM başlangıç tarihinizi değerlendirip size haber verecek.", tur: "basari" }
          : { baslik: "Cevabınız kaydedildi", metin: "OSTİM'e iletildi. Teşekkürler.", tur: "basari" });
        const d = $(".pt-cevap-form [type=submit]", e.kap);
        if (!d) return;
        d.classList.add("pt-tamam");
        d.innerHTML = `${ik("tik")}Gönderildi`;
        setTimeout(() => { if (d.isConnected) { d.classList.remove("pt-tamam"); d.innerHTML = `${ik("gonder")}Cevabı güncelle`; } }, 1800);
      }, h => {
        if (h.durum === 409) { hataTost(h, "Cevap kaydedilemedi"); yukle(false, true); }
        else formHata(f, h.message);
      });
    }

    e.yenile = v => {
      if (D && !ilgili(v, D.proje?.id)) return;
      yukle(false);
      sohbet?.yenile();
    };
    e.kapat = () => { clearTimeout(toplamZam); sohbet?.kapat(); };
    yukle(true);
  }

  // ---------------- mesajlar ----------------
  function mesajlarEkrani(e, q) {
    e.kap.innerHTML = baslikHtml("Mesajlar", "OSTİM ile yazışmalarınız; her talep ve proje için ayrı.") +
      `<div class="pt-mesajlar"><nav class="pt-kutular kart" aria-label="Yazışmalar"><div data-b="liste">${S.iskelet(4)}</div></nav><section class="pt-kutu-sohbet kart" aria-label="Seçili yazışma"><div data-b="sohbet">${S.bos("Bir yazışma seçin", "Listeden bir talep ya da proje seçin.", "sohbet")}</div></section></div>`;
    sayfaHazir(e, "Mesajlar");
    const b = n => $(`[data-b="${n}"]`, e.kap), kap = $(".pt-mesajlar", e.kap);
    let kutular = [], secili = Number(q.get("p")) || 0, sohbet = null, imza = "";

    function kutuHtml(k) {
      const son = k.son && typeof k.son === "object" ? k.son : null, zaman = son ? son.olusturma : k.son, on = Number(k.proje_id) === secili;
      return `<li><button type="button" class="pt-kutu${on ? " secili" : ""}" data-p="${k.proje_id}"${on ? ' aria-current="true"' : ""}>
        <span class="pt-kutu-ikon" aria-hidden="true">${ik(k.rol === "davet" ? "fabrika" : "proje")}</span>
        <span class="pt-kutu-yazi"><b>${esc(k.baslik)}</b><small><span class="pt-kod">${esc(k.kod)}</span> · ${k.rol === "davet" ? "Gelen proje" : "Talebim"}</small>${son?.metin ? `<span class="pt-kutu-son">${esc(son.metin)}</span>` : ""}</span>
        <span class="pt-kutu-sag">${zaman ? `<small>${esc(S.zaman(zaman))}</small>` : ""}${rozet(k.okunmamis, "okunmamış mesaj")}</span>
      </button></li>`;
    }
    function listeCiz() {
      b("liste").innerHTML = kutular.length
        ? `<ul class="pt-kutu-liste">${kutular.map(kutuHtml).join("")}</ul>`
        : S.bos("Henüz yazışma yok", "Bir talep açtığınızda ya da size proje geldiğinde OSTİM ile buradan yazışabilirsiniz.", "sohbet");
    }
    function sohbetAc(pid, odak = false) {
      const k = kutular.find(x => Number(x.proje_id) === pid);
      if (!k) return;
      secili = pid;
      history.replaceState(null, "", `#mesajlar?p=${pid}`);
      sohbet?.kapat();
      const link = portalLink(k.link) || (k.rol === "davet" ? "" : `#talep/${pid}`);
      b("sohbet").innerHTML = `<div class="pt-kutu-bas"><button type="button" class="dug hayalet kucuk pt-kutu-geri" data-kutu-geri>${ik("geri")}Yazışmalar</button><div class="pt-kutu-bas-yazi"><b>${esc(k.baslik)}</b><small><span class="pt-kod">${esc(k.kod)}</span>${link ? ` · <a href="${esc(link)}">${k.rol === "davet" ? "Projeyi aç" : "Talebi aç"}</a>` : ""}</small></div></div><div data-b="s"></div>`;
      sohbet = S.sohbet(b("s"), {
        yukle: () => api(`/api/portal/mesajlar?proje_id=${pid}`).then(r => {
          if (Number(k.okunmamis) > 0) { k.okunmamis = 0; $(`.pt-kutu[data-p="${pid}"] .pt-rozet`, e.kap)?.remove(); ozetGecikmeli(); }
          return r.mesajlar || [];
        }),
        gonder: metin => api("/api/portal/mesaj", { veri: { proje_id: pid, metin } }).then(r => r.mesaj),
        bos: "Henüz mesaj yok",
        yerTutucu: "Mesajınızı yazın…",
      });
      kap.classList.add("sohbette");
      $$(".pt-kutu", e.kap).forEach(x => { const on = Number(x.dataset.p) === pid; x.classList.toggle("secili", on); if (on) x.setAttribute("aria-current", "true"); else x.removeAttribute("aria-current"); });
      if (odak) (GENIS.matches ? $("textarea", b("sohbet")) : $("[data-kutu-geri]", b("sohbet")))?.focus();
    }
    async function yukle(ilk) {
      let r;
      try { r = await api("/api/portal/kutular"); }
      catch (h) { if (ilk && e.canli()) b("liste").innerHTML = yuklemeHata(h); return; }
      if (!e.canli()) return;
      const l = r.kutular || [], im = JSON.stringify(l);
      if (!ilk && im === imza) return;
      imza = im;
      kutular = l;
      const odakP = document.activeElement?.closest?.(".pt-kutu")?.dataset.p;
      listeCiz();
      if (odakP) $(`.pt-kutu[data-p="${odakP}"]`, e.kap)?.focus();
      if (!ilk) return;
      if (secili && kutular.some(k => Number(k.proje_id) === secili)) sohbetAc(secili);
      else if (GENIS.matches && kutular.length) sohbetAc(Number(kutular[0].proje_id));
      else secili = 0;
    }
    e.kap.addEventListener("click", ev => {
      const p = ev.target.closest(".pt-kutu");
      if (p) { sohbetAc(Number(p.dataset.p), true); return; }
      if (ev.target.closest("[data-kutu-geri]")) {
        kap.classList.remove("sohbette");
        $(`.pt-kutu[data-p="${secili}"]`, e.kap)?.focus();
      }
    });
    e.yenile = v => {
      yukle(false);
      if (secili && ilgili(v, secili)) sohbet?.yenile();
    };
    e.kapat = () => sohbet?.kapat();
    yukle(true);
  }

  // ---------------- profil ----------------
  const sifreFormHtml = () => `<form class="kart pt-form" data-f="sifre" novalidate aria-labelledby="ps-b">
      <h2 id="ps-b">Şifre değiştir</h2>
      <input type="text" name="kullanici" autocomplete="username" value="${esc(BEN.kullanici_adi || BEN.eposta || "")}" hidden>
      ${alan({ ad: "eski", etiket: "Şu anki şifre", tur: "password", gerekli: true, oz: 'autocomplete="current-password" maxlength="128"' })}
      ${alan({ ad: "yeni", etiket: "Yeni şifre", tur: "password", gerekli: true, ipucu: "En az 8 karakter.", oz: 'autocomplete="new-password" maxlength="128"' })}
      ${alan({ ad: "yeni2", etiket: "Yeni şifre (tekrar)", tur: "password", gerekli: true, oz: 'autocomplete="new-password" maxlength="128"' })}
      <p class="pt-form-hata" role="alert" data-form-hata></p>
      <div class="pt-form-dug"><button type="submit" class="dug" data-bekle="Kaydediliyor…">Şifreyi değiştir</button></div>
    </form>`;
  const firmaFormHtml = p => `<form class="kart pt-form" data-f="profil" novalidate aria-labelledby="pf-b">
      <div class="kart-bas"><h2 id="pf-b">Firma bilgileri</h2>${p.guncelleme ? `<span class="kucuk">Son güncelleme ${esc(S.zaman(p.guncelleme))}</span>` : ""}</div>
      <p class="kart-alt"><b>${esc(p.firma_ad || BEN.firma_ad || "")}</b>${p.kullanici_adi || BEN.kullanici_adi ? ` · Kullanıcı adı: ${esc(p.kullanici_adi || BEN.kullanici_adi)}` : ""}</p>
      <p class="pt-not">${ik("bilgi")}<span>Bu bilgiler OSTİM'in size uygun projeleri bulmasına yardım eder.</span></p>
      ${alan({ ad: "urunler", etiket: "Ürün ve hizmetler", satir: 4, deger: p.urunler || "", ipucu: "Ürettiğiniz ürünler ve verdiğiniz hizmetler. Örnek: CNC torna, flanş, conta, kaynaklı imalat", oz: 'maxlength="2000"' })}
      ${alan({ ad: "malzemeler", etiket: "Elinizdeki malzemeler", satir: 3, deger: p.malzemeler || "", ipucu: "Stokta tuttuğunuz ya da sık işlediğiniz malzemeler. Örnek: AISI 304, St37, EPDM", oz: 'maxlength="2000"' })}
      ${alan({ ad: "kapasite", etiket: "Kapasite", satir: 2, deger: p.kapasite || "", ipucu: "Örnek: Aylık 50.000 adet conta, 2 vardiya", oz: 'maxlength="2000"' })}
      <fieldset class="pt-grup"><legend>Sorumlu kişi</legend>
        ${alan({ ad: "sorumlu_ad", etiket: "Ad soyad", deger: p.sorumlu_ad || "", oz: 'autocomplete="name" maxlength="80"' })}
        ${alan({ ad: "cep", etiket: "WhatsApp için cep telefonu", tur: "tel", deger: p.cep || "", ipucu: "Yeni iş davetleri ve hatırlatmalar WhatsApp'tan bu numaraya gelir. Sabit hatta gelmez.", oz: 'autocomplete="tel" inputmode="tel" maxlength="20" placeholder="05xx xxx xx xx"' })}
        <div class="pt-iki">${alan({ ad: "sorumlu_telefon", etiket: "Telefon", tur: "tel", deger: p.sorumlu_telefon || "", oz: 'autocomplete="tel" inputmode="tel" maxlength="20"' })}${alan({ ad: "sorumlu_eposta", etiket: "E-posta", tur: "email", deger: p.sorumlu_eposta || "", ipucu: "OSTİM'in e-postaları bu adrese gider.", oz: 'autocomplete="email" inputmode="email" autocapitalize="none" spellcheck="false" maxlength="120"' })}</div>
      </fieldset>
      <p class="pt-form-hata" role="alert" data-form-hata></p>
      <div class="pt-form-dug"><button type="submit" class="dug ana" data-bekle="Kaydediliyor…">Kaydet</button></div>
    </form>`;
  const musteriFormHtml = p => `<form class="kart pt-form" data-f="profil" novalidate aria-labelledby="pf-b">
      <h2 id="pf-b">Hesap bilgileri</h2>
      ${alan({ ad: "unvan", etiket: "Şirket unvanı", deger: p.unvan || "", gerekli: true, oz: 'autocomplete="organization" maxlength="160"' })}
      ${alan({ ad: "vergi_no", etiket: "Vergi numarası", deger: p.vergi_no || "", istege: true, ipucu: "Vergi no 10, şahıs şirketlerinde T.C. kimlik no 11 hanedir.", oz: 'inputmode="numeric" autocomplete="off" maxlength="11"' })}
      <div class="pt-iki">${alan({ ad: "ad", etiket: "Ad", deger: p.ad || "", gerekli: true, oz: 'autocomplete="given-name" maxlength="40"' })}${alan({ ad: "soyad", etiket: "Soyad", deger: p.soyad || "", gerekli: true, oz: 'autocomplete="family-name" maxlength="40"' })}</div>
      ${alan({ ad: "eposta_salt", etiket: "E-posta", tur: "email", deger: p.eposta || BEN.eposta || "", ipucu: "Giriş için kullanılır; değiştirmek için OSTİM'e yazın.", oz: "readonly" })}
      ${alan({ ad: "telefon", etiket: "Telefon", tur: "tel", deger: p.telefon || "", gerekli: true, oz: 'autocomplete="tel" inputmode="tel" maxlength="20"' })}
      ${alan({ ad: "adres", etiket: "Adres", satir: 2, deger: p.adres || "", gerekli: true, oz: 'autocomplete="street-address" maxlength="300"' })}
      <p class="pt-form-hata" role="alert" data-form-hata></p>
      <div class="pt-form-dug"><button type="submit" class="dug ana" data-bekle="Kaydediliyor…">Kaydet</button></div>
    </form>`;
  function bizdekiHtml(z) {
    const yet = dizi(z.yetenekler), ser = dizi(z.sertifikalar), web = guvenliUrl(z.web);
    const satir = (ikon, et, deger) => (deger ? `<div class="bilgi">${ik(ikon)}<div><small>${esc(et)}</small>${deger}</div></div>` : "");
    const icerik = [
      yet.length ? `<div class="pt-bizdeki-grup"><small>Yetenekler</small><div class="cipler">${yet.map(x => `<span class="cip">${esc(x)}</span>`).join("")}</div></div>` : "",
      ser.length ? `<div class="pt-bizdeki-grup"><small>Sertifikalar</small><div class="cipler">${ser.map(x => `<span class="cip mavi">${esc(x)}</span>`).join("")}</div></div>` : "",
      satir("web", "Web sitesi", web ? `<a href="${esc(web)}" target="_blank" rel="noopener noreferrer">${esc(String(z.web).replace(/^https?:\/\//i, ""))}</a>` : ""),
      satir("telefon", "Telefon", z.telefon ? `<span>${esc(z.telefon)}</span>` : ""),
      satir("eposta", "E-posta", z.eposta ? `<span>${esc(z.eposta)}</span>` : ""),
      satir("konum", "Adres", z.adres ? `<span>${esc(z.adres)}</span>` : ""),
    ].join("");
    return `<section class="kart pt-bizdeki" aria-labelledby="pb-b"><h2 id="pb-b">Bizdeki bilgiler</h2><p class="kart-alt">OSTİM kayıtlarında görünen bilgileriniz. Bir yanlışlık varsa OSTİM'e mesaj yazın.</p><div class="pt-yigin">${icerik || '<p class="kucuk">Kayıtlı bilgi bulunmuyor.</p>'}</div></section>`;
  }
  function profilEkrani(e) {
    const firma = BEN.tur === "firma";
    e.kap.innerHTML = baslikHtml("Profil", firma ? "Firmanızın OSTİM'e görünen bilgileri ve hesap ayarlarınız." : "Hesap ve iletişim bilgileriniz.") + `<div data-b="govde">${S.iskelet(4)}</div>`;
    sayfaHazir(e, "Profil");
    const yer = $('[data-b="govde"]', e.kap);
    async function kaydet(ev) {
      ev.preventDefault();
      const f = ev.currentTarget, d = n => (f.elements[n]?.value || "").trim();
      hatalariTemizle(f);
      let veri;
      if (firma) {
        veri = { urunler: d("urunler"), malzemeler: d("malzemeler"), kapasite: d("kapasite"), sorumlu_ad: d("sorumlu_ad"), sorumlu_telefon: d("sorumlu_telefon"), cep: d("cep"), sorumlu_eposta: d("sorumlu_eposta").toLowerCase() };
        ["urunler", "malzemeler", "kapasite"].forEach(n => { if (veri[n].length > 2000) alanHata(f, n, "En çok 2000 karakter yazabilirsiniz."); });
        if (veri.sorumlu_ad && (veri.sorumlu_ad.length < 2 || veri.sorumlu_ad.length > 80)) alanHata(f, "sorumlu_ad", "Ad soyad 2–80 karakter olmalı.");
        if (veri.sorumlu_telefon && !telefonGecerli(veri.sorumlu_telefon)) alanHata(f, "sorumlu_telefon", "Geçerli bir telefon yazın (en az 7 rakam).");
        if (veri.cep && !/^(\+?90|0)?5\d{9}$/.test(veri.cep.replace(/[\s()-]/g, ""))) alanHata(f, "cep", "Cep telefonunu 05xx xxx xx xx biçiminde yazın.");
        if (veri.sorumlu_eposta && !EPOSTA_RE.test(veri.sorumlu_eposta)) alanHata(f, "sorumlu_eposta", "Geçerli bir e-posta adresi yazın.");
      } else {
        veri = { unvan: d("unvan"), vergi_no: d("vergi_no").replace(/\s/g, ""), ad: d("ad"), soyad: d("soyad"), telefon: d("telefon"), adres: d("adres") };
        musteriDogrula(f, veri);
      }
      if (ilkHata(f)) return;
      await formIsle(f, async () => {
        await api("/api/portal/profil", { veri });
        S.tost({ baslik: "Bilgileriniz kaydedildi", tur: "basari" });
        try { const k = await api("/api/portal/ben"); if (k?.tur) { BEN = k; kisiCiz(); } } catch {}
      });
    }
    async function sifreDegistir(ev) {
      ev.preventDefault();
      const f = ev.currentTarget;
      hatalariTemizle(f);
      const v = sifreDogrula(f);
      if (!v) return;
      await formIsle(f, async () => {
        const r = await api("/api/portal/sifre", { veri: v });
        if (r?.ben?.tur) BEN = r.ben;
        f.reset();
        $$("[data-goster][aria-pressed=true]", f).forEach(sifreGorunur);
        S.tost({ baslik: "Şifreniz değiştirildi", metin: "Diğer cihazlardaki oturumlarınız kapatıldı.", tur: "basari" });
      }, h => sifreHata(f, h));
    }
    api("/api/portal/profil").then(p => {
      if (!e.canli()) return;
      yer.innerHTML = `<div class="pt-profil-iz">${firma ? firmaFormHtml(p) : musteriFormHtml(p)}<div class="pt-yigin">${firma ? bizdekiHtml(p.bizdeki || {}) : ""}${sifreFormHtml()}</div></div>`;
      $('[data-f="profil"]', yer).addEventListener("submit", kaydet);
      $('[data-f="sifre"]', yer).addEventListener("submit", sifreDegistir);
      const vergi = $('[name="vergi_no"]', yer);
      vergi?.addEventListener("input", () => { const v = vergi.value.replace(/\D/g, ""); if (v !== vergi.value) vergi.value = v; });
    }, h => { if (e.canli()) yer.innerHTML = yuklemeHata(h); });
  }

  // ---------------- olaylar ve açılış ----------------
  function kvkkAc() {
    const d = $("#kvkk-pencere"), g = $(".pt-kvkk-govde", d);
    if (d.open) return;
    if (!g.childElementCount) g.append($("#kvkk-metin").content.cloneNode(true));
    const onceki = document.activeElement;
    d.addEventListener("close", () => { if (onceki?.isConnected) onceki.focus(); }, { once: true });
    d.showModal();
    g.scrollTop = 0;
    g.focus();
  }
  function atla() {
    const hedef = !$("#kabuk").hidden ? $("#icerik h1") || $("#icerik") : !$("#giris-ekran").hidden ? $("#giris-kart") : $("#sifre-baslik");
    if (!hedef) return;
    if (!hedef.hasAttribute("tabindex")) hedef.tabIndex = -1;
    hedef.focus();
  }
  function olaylariBagla() {
    window.addEventListener("hashchange", () => { if (!HAZIR) return; ODAK = true; yonlendir(); });
    document.addEventListener("click", ev => {
      const t = ev.target;
      if (!(t instanceof Element)) return;
      const menuDug = t.closest("#zil-dug, #kisi-dug");
      if (menuDug) { menuAcKapa(menuDug); return; }
      if (!t.closest(".pt-acilir")) menuleriKapat();
      const b = t.closest("[data-cikis],[data-tema-sec],[data-goster],[data-kvkk],[data-tekrar],[data-atla],[data-ana],.pt-bildirim,.pt-kisi-menu a");
      if (!b) return;
      if (b.matches("[data-cikis]")) cikis();
      else if (b.matches("[data-tema-sec]")) temaAyarla(b.dataset.temaSec);
      else if (b.matches("[data-goster]")) sifreGorunur(b);
      else if (b.matches("[data-kvkk]")) kvkkAc();
      else if (b.matches("[data-tekrar]")) yonlendir();
      else if (b.matches("[data-atla]")) { ev.preventDefault(); atla(); }
      else if (b.matches("[data-ana]")) { ev.preventDefault(); ODAK = true; hashYaz(varsayilanRota()); }
      else menuleriKapat();
    });
    document.addEventListener("keydown", ev => {
      if (ev.key !== "Escape") return;
      const d = $(".pt-acilir [aria-expanded=true]");
      if (!d) return;
      menuleriKapat();
      d.focus();
    });
    $$(".pt-acilir").forEach(a => a.addEventListener("focusout", ev => {
      if (!ev.relatedTarget || a.contains(ev.relatedTarget)) return;
      const d = $("[aria-expanded=true]", a);
      if (d) menuAcKapa(d, false);
    }));
    document.addEventListener("input", ev => {
      const g = ev.target;
      if (!(g instanceof Element) || g.getAttribute("aria-invalid") !== "true") return;
      g.removeAttribute("aria-invalid");
      const f = g.form;
      if (f && g.name) { const el = f.querySelector(`[data-hata="${CSS.escape(g.name)}"]`); if (el) el.textContent = ""; }
    });
    const kvkk = $("#kvkk-pencere");
    kvkk.addEventListener("click", ev => { if (ev.target === kvkk || ev.target.closest("[data-kapat]")) kvkk.close(); });
    KOYU.addEventListener("change", () => { if (temaTercih() === "sistem") document.documentElement.dataset.tema = temaCoz("sistem"); temaDugmeleri(); });
    window.addEventListener("storage", ev => { if (ev.key === TEMA_K) { document.documentElement.dataset.tema = temaCoz(temaTercih()); temaDugmeleri(); } });

    sekmeKur($(".pt-rol-sekme"), b => rolSec(b.dataset.rol));
    $("#f-giris").addEventListener("submit", ev => girisGonder(ev, "musteri"));
    $("#f-firma").addEventListener("submit", ev => girisGonder(ev, "firma"));
    $("#f-kayit").addEventListener("submit", kayitGonder);
    $("#f-basvuru").addEventListener("submit", basvuruGonder);
    $("#f-sifre").addEventListener("submit", sifreZorunluGonder);
    $("#tema-dug").addEventListener("click", () => temaAyarla(temaCoz(temaTercih()) === "koyu" ? "acik" : "koyu"));
    const vergi = $("#k-vergi");
    vergi.addEventListener("input", () => { const v = vergi.value.replace(/\D/g, ""); if (v !== vergi.value) vergi.value = v; });
  }
  function acilisHata(h) {
    gorunum("acilis");
    const y = $("#acilis-yazi");
    y.innerHTML = `<p>${esc(h?.message || "Portal şu anda açılamıyor.")}</p><button type="button" class="dug">${ik("yenile")}Yeniden dene</button>`;
    $("button", y).addEventListener("click", () => { y.innerHTML = ""; oturumAc(); }, { once: true });
  }
  async function oturumAc() {
    let ben = null;
    try { ben = await api("/api/portal/ben", { form: true }); }
    catch (h) { if (h.durum !== 401) { acilisHata(h); return; } }
    BEN = ben?.tur ? ben : null;
    HAZIR = true;
    if (BEN?.sifre_degismeli) { sifreEkrani(); return; }
    yonlendir();
  }
  function basla() {
    $$("[data-goster]").forEach(b => { b.innerHTML = ik("goz"); });
    $$("[data-ikon]").forEach(el => el.insertAdjacentHTML("afterbegin", ik(el.dataset.ikon)));
    $("#giris-not").insertAdjacentHTML("afterbegin", ik("bilgi"));
    temaDugmeleri();
    olaylariBagla();
    oturumAc();
  }

  basla();
})();
