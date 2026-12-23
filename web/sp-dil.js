// Interface language layer for portal and panel (window.SPDIL). Turkish is the source; other languages come from /api/dil/<lang>/<page>.
// Texts are matched here in the browser: names, amounts and messages are never sent anywhere for the interface translation.
(() => {
  "use strict";
  const K = "ostim-arayuz-dil", DILLER = [["tr", "Türkçe"], ["en", "English"], ["de", "Deutsch"], ["ar", "العربية"]];
  const SAYFA = document.currentScript?.dataset.sayfa || "portal", kok = document.documentElement;
  const var_ = d => DILLER.some(x => x[0] === d);
  let dil = "tr";
  try {
    const u = new URLSearchParams(location.search).get("dil");
    if (var_(u)) localStorage.setItem(K, u);
    dil = localStorage.getItem(K) || "tr";
  } catch {}
  if (!var_(dil)) dil = "tr";
  const duz = s => s.replace(/\s+/g, " ").trim(), HARF = /\p{L}{2}/u;
  let S = null, KOVA = null, SONKOVA = null, GENEL = null;
  const bellek = new Map();

  // ---------- dates ----------
  const AY = [];
  if (dil !== "tr") for (let i = 0; i < 12; i++) {
    const g = new Date(2026, i, 15), a = (l, m) => new Intl.DateTimeFormat(l, { month: m }).format(g);
    const y = dil === "ar" ? "ar-u-nu-latn" : dil;
    AY.push([a("tr", "long"), a(y, "long")], [a("tr", "short"), a(y, "short")]);
  }
  const AYRE = AY.length ? new RegExp(`(\\d{1,2}) (${AY.map(x => x[0]).sort((a, b) => b.length - a.length).join("|")})(?![\\p{L}])`, "gu") : null;
  const AYM = new Map(AY);
  const tarih = s => AYRE ? s.replace(AYRE, (_, g, a) => `${g} ${AYM.get(a)}`) : s;

  // ---------- matching ----------
  const ilk = s => /^[\p{L}\p{N}]+/u.exec(s)?.[0] || "", son = s => /[\p{L}\p{N}]+$/u.exec(s)?.[0] || "";
  function kur(d) {
    S = new Map(Object.entries(d)); KOVA = new Map(); SONKOVA = new Map(); GENEL = [];
    const ekle = (m, a, x) => { const l = m.get(a); if (l) l.push(x); else m.set(a, [x]); };
    for (const [k, v] of S) {
      if (!k.includes("{0}")) continue;
      const p = k.split(/\{\d\d?\}/), x = { p, v, n: p.join("").length, re: null };
      const bas = /^([\p{L}\p{N}]+)[^\p{L}\p{N}]/u.exec(p[0])?.[1], bit = /[^\p{L}\p{N}]([\p{L}\p{N}]+)$/u.exec(p[p.length - 1])?.[1];
      if (bas) ekle(KOVA, bas, x); else if (bit) ekle(SONKOVA, bit, x); else GENEL.push(x);
    }
    const s = (a, b) => b.n - a.n;
    KOVA.forEach(l => l.sort(s)); SONKOVA.forEach(l => l.sort(s)); GENEL.sort(s);
  }
  const kac = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function bul(k, derin) {
    const t = S.get(k);
    if (t !== undefined) return t;
    if (derin > 1 || k.length > 600) return null;
    for (const l of [KOVA.get(ilk(k)), SONKOVA.get(son(k)), GENEL]) for (const x of l || []) {
      if (!k.startsWith(x.p[0]) || !k.endsWith(x.p[x.p.length - 1])) continue;
      x.re ||= new RegExp(`^${x.p.map(kac).join("(.+?)")}$`, "s");
      const m = x.re.exec(k);
      if (m) return x.v.replace(/\{(\d\d?)\}/g, (_, i) => { const g = m[+i + 1] ?? ""; return HARF.test(g) ? bul(g, derin + 1) ?? tarih(g) : g; });
    }
    return null;
  }
  function cevir(ham) {
    if (!S || typeof ham !== "string" || !HARF.test(ham)) return ham;
    const k = duz(ham);
    let v = bellek.get(k);
    if (v === undefined) {
      v = bul(k, 0);
      if (v === null) { const t = tarih(k); v = t === k ? null : t; }
      if (bellek.size > 8000) bellek.clear();
      bellek.set(k, v);
    }
    return v === null ? ham : /^\s*/.exec(ham)[0] + v + /\s*$/.exec(ham)[0];
  }

  // ---------- page ----------
  const OZ = ["placeholder", "aria-label", "title", "alt"], ATLA = "script,style,textarea,code,pre,[data-dil-yok],[data-icerik]";
  const cikan = new WeakMap();
  function yazi(n) {
    if (cikan.get(n) === n.data || !HARF.test(n.data)) return;
    const u = n.parentElement;
    if (!u || u.closest(ATLA)) return;
    const v = cevir(n.data);
    if (v === n.data) return;
    if (u.tagName === "OPTION" && !u.hasAttribute("value")) u.setAttribute("value", duz(u.textContent));   // the form keeps sending the Turkish value
    cikan.set(n, v); n.data = v;
  }
  function oznitelik(e, a) {
    const h = e.getAttribute(a);
    if (!h || e["_dil_" + a] === h || e.closest("[data-dil-yok]")) return;
    const v = cevir(h);
    if (v !== h) { e["_dil_" + a] = v; e.setAttribute(a, v); }
  }
  function tara(k) {
    if (k.nodeType === 3) { if (S) yazi(k); return; }
    if (k.nodeType !== 1 && k.nodeType !== 9) return;
    if (S) {
      const g = document.createTreeWalker(k, NodeFilter.SHOW_TEXT);
      const l = []; while (g.nextNode()) l.push(g.currentNode);
      l.forEach(yazi);
      const sec = OZ.map(a => `[${a}]`).join(",");
      [...(k.matches?.(sec) ? [k] : []), ...k.querySelectorAll(sec)].forEach(e => OZ.forEach(a => e.hasAttribute(a) && oznitelik(e, a)));
    }
    [...(k.matches?.("[data-icerik]") ? [k] : []), ...k.querySelectorAll("[data-icerik]")].forEach(e => { if (!e._icerik) { e._icerik = 1; GOZ.observe(e); } });
  }

  // ---------- texts written by people: translated on our own server, original one tap away ----------
  const icerikler = new Map();
  let kuyruk = Promise.resolve();
  const GOZ = new IntersectionObserver(l => l.forEach(x => { if (x.isIntersecting) { GOZ.unobserve(x.target); icerik(x.target); } }));
  function icerik(e) {
    const t = e.innerText.trim();
    if (t.length < 2 || !HARF.test(t) || (dil === "tr" && (/[ğışĞİŞ]/.test(t) || t.split(/\s+/).length < 3))) return;
    if (!icerikler.has(t)) icerikler.set(t, kuyruk = kuyruk.then(async () => {
      const f = new FormData(); f.append("metin", t); f.append("dil", dil);
      const c = await fetch("/api/dil/icerik", { method: "POST", body: f, credentials: "same-origin" });
      return c.ok ? (await c.json()).ceviri : null;
    }).catch(() => null));
    icerikler.get(t).then(v => {
      if (!v || duz(v) === duz(t) || !e.isConnected) return;
      const asil = e.innerHTML, y = document.createElement("span"), b = document.createElement("button");
      y.style.whiteSpace = "pre-line"; b.type = "button"; b.className = "dil-asil";
      let ceviri = true;
      const ciz = () => { if (ceviri) y.textContent = v; else y.innerHTML = asil; b.textContent = ceviri ? cevir("Çeviri. Aslını göster") : cevir("Çeviriyi göster"); };
      b.addEventListener("click", ev => { ev.preventDefault(); ev.stopPropagation(); ceviri = !ceviri; ciz(); });
      ciz(); e.replaceChildren(y, b);
    });
  }

  // ---------- right-to-left: mirror our own style rules in place (Arabic only) ----------
  function ayna() {
    const cift = [["margin-left", "margin-right"], ["padding-left", "padding-right"], ["left", "right"],
      ...["width", "style", "color"].map(x => [`border-left-${x}`, `border-right-${x}`]),
      ["border-top-left-radius", "border-top-right-radius"], ["border-bottom-left-radius", "border-bottom-right-radius"]];
    const gez = l => { for (const r of l) {
      if (r.type === CSSRule.KEYFRAMES_RULE) continue;
      if (r.style) {
        const s = r.style;
        for (const [a, b] of cift) {
          const x = s.getPropertyValue(a), y = s.getPropertyValue(b), xo = s.getPropertyPriority(a), yo = s.getPropertyPriority(b);
          if (x === y && xo === yo) continue;
          s.removeProperty(a); s.removeProperty(b);
          if (y) s.setProperty(a, y, yo);
          if (x) s.setProperty(b, x, xo);
        }
        const h = s.textAlign; if (h === "left" || h === "right") s.textAlign = h === "left" ? "right" : "left";
        const t = s.transform;
        if (t && /translateX\(/.test(t)) s.transform = t.replace(/translateX\(([^()]+)\)/g, (_, v) => `translateX(${v.trim().startsWith("-") ? v.trim().slice(1) : "-" + v.trim()})`);
      }
      if (r.cssRules?.length) gez(r.cssRules);
    } };
    for (const s of document.styleSheets) try { gez(s.cssRules); } catch {}
  }

  // ---------- picker ----------
  function sec(d) {
    if (!var_(d) || d === dil) return;
    try { localStorage.setItem(K, d); } catch {}
    const u = new URL(location.href); u.searchParams.delete("dil"); history.replaceState(null, "", u);
    kaydet(d, true).finally(() => location.reload());
  }
  function kaydet(d = dil, zorla = false) {
    let once = ""; try { once = localStorage.getItem(K + "-kayit") || "tr"; } catch {}
    if (once === d && !zorla) return Promise.resolve();
    const f = new FormData(); f.append("dil", d);
    return fetch("/api/dil/sec", { method: "POST", body: f, credentials: "same-origin" }).then(c => { if (c.ok) try { localStorage.setItem(K + "-kayit", d); } catch {} }).catch(() => {});
  }
  const secici = () => `<select class="dil-sec" data-dil-sec data-dil-yok aria-label="Dil / Language">${DILLER.map(([k, a]) => `<option value="${k}"${k === dil ? " selected" : ""}>${a}</option>`).join("")}</select>`;
  document.addEventListener("change", e => { if (e.target.matches?.("[data-dil-sec]")) sec(e.target.value); });
  window.SPDIL = { dil, cevir, sec, kaydet, secici };

  // ---------- start ----------
  const hazir = new Promise(r => document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", r, { once: true }) : r());
  const izle = () => {
    document.querySelectorAll("[data-dil-yer]").forEach(e => { e.innerHTML = secici(); });
    tara(document);
    new MutationObserver(l => { for (const m of l) {
      if (m.type === "childList") m.addedNodes.forEach(tara);
      else if (!S) continue;
      else if (m.type === "characterData") yazi(m.target);
      else oznitelik(m.target, m.attributeName);
    } }).observe(kok, S ? { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: OZ } : { subtree: true, childList: true });
  };
  if (dil === "tr") { hazir.then(izle); return; }
  kok.lang = dil;
  if (dil === "ar") kok.dir = "rtl";
  kok.style.visibility = "hidden";
  const ac = () => { kok.style.visibility = ""; };
  setTimeout(ac, 2500);
  for (const a of ["confirm", "alert"]) { const e = window[a].bind(window); window[a] = m => e(cevir(String(m ?? ""))); }
  const ep = window.prompt.bind(window); window.prompt = (m, v) => ep(cevir(String(m ?? "")), v);
  const yuk = fetch(`/api/dil/${dil}/${SAYFA}`).then(c => c.ok ? c.json() : Promise.reject()).then(kur).catch(() => {});
  if (dil === "ar") window.addEventListener("load", ayna, { once: true });
  Promise.all([yuk, hazir]).then(() => { izle(); ac(); });
})();
