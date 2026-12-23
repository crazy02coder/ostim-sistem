// 3B parça önizleme (STL, STEP) ve anında tahmini fiyat. Portal ve panel ortak: window.SP3B.
// three.js ve STEP okuyucu (occt-import-js) yalnız ilk açılışta CDN'den yüklenir.
(() => {
  "use strict";
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const CDN = "https://cdn.jsdelivr.net/npm/";
  const OCCT = CDN + "occt-import-js@0.0.23/dist/";
  const MALZEME = [["", "Bilmiyorum", 0], ["Çelik", "Çelik", 7.85], ["Paslanmaz çelik", "Paslanmaz çelik", 8.0], ["Alüminyum", "Alüminyum", 2.7],
    ["Pirinç", "Pirinç", 8.5], ["Bakır", "Bakır", 8.96], ["Titanyum", "Titanyum", 4.43], ["Dökme demir", "Dökme demir", 7.2],
    ["ABS", "ABS plastik", 1.04], ["PLA", "PLA plastik", 1.24], ["Naylon (PA)", "Naylon (PA)", 1.14], ["POM", "POM (Delrin)", 1.41], ["Kauçuk", "Kauçuk", 1.2]];
  const SUREC = ["", "CNC işleme", "Sac metal", "Döküm", "Plastik enjeksiyon", "3B baskı", "Kaynaklı imalat", "Kauçuk/conta", "Diğer"];
  const BIRIM = [["mm", 1], ["cm", 10], ["inç", 25.4], ["m", 1000]];
  const portalMi = () => location.pathname.startsWith("/portal");
  const sayi = (n, k = 0) => Number(n).toLocaleString("tr-TR", { maximumFractionDigits: k, minimumFractionDigits: 0 });
  const paraYaz = (n, b = "TRY") => { try { return Number(n).toLocaleString("tr-TR", { style: "currency", currency: b || "TRY", maximumFractionDigits: 0 }); } catch { return `${sayi(n)} ${b}`; } };
  const modelMi = ad => /\.(stl|step|stp)$/i.test(ad || "");

  let threeP = null, occtP = null;
  function three() {
    return threeP ||= Promise.all([
      import(CDN + "three@0.160.0/+esm"),
      import(CDN + "three@0.160.0/examples/jsm/controls/OrbitControls.js/+esm"),
    ]).then(([T, O]) => ({ T, OrbitControls: O.OrbitControls })).catch(h => { threeP = null; throw h; });
  }
  function occt() {
    return occtP ||= new Promise((coz, red) => {
      const s = document.createElement("script");
      s.src = OCCT + "occt-import-js.js";
      s.onload = () => window.occtimportjs({ locateFile: f => OCCT + f }).then(coz, red);
      s.onerror = () => red(new Error("STEP okuyucu yüklenemedi."));
      document.head.appendChild(s);
    }).catch(h => { occtP = null; throw h; });
  }

  // ---------- dosyadan üçgenler (Float32Array, 9 sayı = 1 üçgen) ----------
  function stlOku(buf) {
    const dv = new DataView(buf);
    if (buf.byteLength >= 84) {
      const n = dv.getUint32(80, true);
      if (84 + n * 50 === buf.byteLength) {
        const out = new Float32Array(n * 9);
        for (let i = 0; i < n; i++) for (let j = 0; j < 9; j++) out[i * 9 + j] = dv.getFloat32(84 + i * 50 + 12 + j * 4, true);
        return out;
      }
    }
    const metin = new TextDecoder().decode(buf), say = [];
    const re = /vertex\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)/g;
    for (let m; (m = re.exec(metin));) say.push(+m[1], +m[2], +m[3]);
    if (!say.length) throw new Error("STL dosyası okunamadı.");
    return new Float32Array(say.slice(0, say.length - (say.length % 9)));
  }
  async function stepOku(buf) {
    const oc = await occt();
    const r = oc.ReadStepFile(new Uint8Array(buf), { linearUnit: "millimeter", linearDeflectionType: "bounding_box_ratio", linearDeflection: 0.001, angularDeflection: 0.5 });
    if (!r?.success || !r.meshes?.length) throw new Error("STEP dosyası okunamadı.");
    const parcalar = [], yuzler = [];
    let bas = 0;                                      // first triangle of this body
    for (const m of r.meshes) {
      const p = m.attributes.position.array, ix = m.index?.array;
      if (ix) { const o = new Float32Array(ix.length * 3); for (let i = 0; i < ix.length; i++) { o[i * 3] = p[ix[i] * 3]; o[i * 3 + 1] = p[ix[i] * 3 + 1]; o[i * 3 + 2] = p[ix[i] * 3 + 2]; } parcalar.push(o); }
      else parcalar.push(Float32Array.from(p));
      for (const f of m.brep_faces || []) yuzler.push([bas + f.first, bas + f.last]);
      bas += parcalar[parcalar.length - 1].length / 9;
    }
    const top = parcalar.reduce((a, b) => a + b.length, 0), out = new Float32Array(top);
    let k = 0; for (const p of parcalar) { out.set(p, k); k += p.length; }
    return { ucgen: out, yuzler: yuzler.length ? yuzler : null };
  }

  // ---------- ölçüler (mm birimiyle) ----------
  function olc(v) {
    let hac = 0, alan = 0;
    const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < v.length; i += 9) {
      const ax = v[i], ay = v[i + 1], az = v[i + 2], bx = v[i + 3], by = v[i + 4], bz = v[i + 5], cx = v[i + 6], cy = v[i + 7], cz = v[i + 8];
      hac += (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)) / 6;
      const ux = bx - ax, uy = by - ay, uz = bz - az, wx = cx - ax, wy = cy - ay, wz = cz - az;
      const nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
      alan += Math.hypot(nx, ny, nz) / 2;
      for (let j = 0; j < 9; j += 3) for (let e = 0; e < 3; e++) { const d = v[i + j + e]; if (d < mn[e]) mn[e] = d; if (d > mx[e]) mx[e] = d; }
    }
    return { boyut: mx.map((x, e) => x - mn[e]), merkez: mx.map((x, e) => (x + mn[e]) / 2), hacim: Math.abs(hac), alan, ucgen: v.length / 9 };
  }

  // ---------- sonuç kartı ----------
  function sonucHtml(r) {
    const guven = { dusuk: "Düşük güven", orta: "Orta güven", yuksek: "Yüksek güven" }[r.guven] || "Düşük güven";
    const termin = r.termin_gun_ust ? `${r.termin_gun_alt || r.termin_gun_ust}–${r.termin_gun_ust} iş günü` : "";
    return `<div class="sp-tahmin-sonuc" role="status">
      <p class="sp-tahmin-aralik">${esc(paraYaz(r.alt, r.para_birimi))} – ${esc(paraYaz(r.ust, r.para_birimi))}</p>
      <p class="sp-tahmin-alt">KDV hariç toplam${r.birim_alt ? ` · adet başı ${esc(paraYaz(r.birim_alt, r.para_birimi))}–${esc(paraYaz(r.birim_ust, r.para_birimi))}` : ""}${termin ? ` · ${esc(termin)}` : ""}</p>
      <span class="sp-tahmin-guven ${esc(r.guven)}">${esc(guven)}</span>
      ${r.gerekce ? `<p class="sp-tahmin-gerekce">${esc(r.gerekce)}</p>` : ""}
      ${r.varsayimlar?.length ? `<ul class="sp-tahmin-vars">${r.varsayimlar.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <p class="sp-tahmin-not">${esc(r.not || "Tahmini aralıktır. Kesin fiyatı OSTİM firmaları teklifle verir.")}</p></div>`;
  }
  async function tahminIste(veri) {
    const f = new FormData();
    Object.entries(veri).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") f.append(k, v); });
    const c = await fetch("/api/portal/fiyat-tahmini", { method: "POST", body: f, credentials: "same-origin", headers: { Accept: "application/json" } });
    let j = null; try { j = await c.json(); } catch {}
    if (!c.ok) { const d = j?.detail; throw new Error((typeof d === "string" && d) || d?.mesaj || "Tahmin alınamadı."); }
    return j;
  }
  function bekleHtml() { return '<div class="sp-tahmin-bekle" role="status"><span class="sp-3b-donen" aria-hidden="true"></span>Yapay zekâ hesaplıyor, 10–60 saniye sürebilir…</div>'; }

  // Talep sayfasındaki kart: kalemlerden tahmin (son sonuç sayfa yenilenene kadar akılda kalır)
  const SON = new Map();
  function tahminKart(el, pid) {
    if (!el) return;
    el.innerHTML = `<h2>Tahmini fiyat</h2><p class="kucuk">Kalemlerinize göre yapay zekâ yaklaşık bir aralık çıkarır. Kesin fiyatı OSTİM verir.</p>
      <button type="button" class="dug" data-tahmin>Tahmini fiyatı gör</button><div class="sp-tahmin-yer" aria-live="polite"></div>`;
    const yer = el.querySelector(".sp-tahmin-yer"), d = el.querySelector("[data-tahmin]");
    if (SON.has(pid)) { yer.innerHTML = sonucHtml(SON.get(pid)); d.textContent = "Yeniden hesapla"; }
    d.addEventListener("click", async () => {
      d.disabled = true; yer.innerHTML = bekleHtml();
      try { const r = await tahminIste({ pid }); SON.set(pid, r); yer.innerHTML = sonucHtml(r); d.textContent = "Yeniden hesapla"; }
      catch (h) { yer.innerHTML = `<p class="sp-tahmin-hata" role="alert">${esc(h.message)}</p>`; }
      d.disabled = false;
    });
  }

  // ---------- 3B pencere ----------
  async function ac({ file, url, ad, pid } = {}) {
    ad = ad || file?.name || "Parça";
    const dlg = document.createElement("dialog");
    dlg.className = "sp-3b-pencere";
    dlg.setAttribute("aria-label", `${ad} 3B önizleme`);
    dlg.innerHTML = `<div class="sp-3b-bas"><h2>${esc(ad)}</h2><button type="button" class="sp-ikon-dug" data-kapat aria-label="Kapat">✕</button></div>
      <div class="sp-3b-govde">
        <div class="sp-3b-sahne"><div class="sp-tahmin-bekle"><span class="sp-3b-donen" aria-hidden="true"></span>Model yükleniyor…</div></div>
        <div class="sp-3b-yan">
          <dl class="sp-3b-olcu"></dl>
          <div class="sp-dfm" aria-live="polite"></div>
          <form class="sp-3b-form" novalidate>
            <div class="sp-3b-iki">
              <label>Malzeme<select name="malzeme">${MALZEME.map(([d, a]) => `<option value="${esc(d)}">${esc(a)}</option>`).join("")}</select></label>
              <label>Adet<input name="adet" type="number" min="1" step="1" value="1" inputmode="numeric"></label>
            </div>
            <div class="sp-3b-iki">
              <label>Üretim yöntemi<select name="surec">${SUREC.map(s => `<option value="${esc(s)}">${s ? esc(s) : "Bilmiyorum"}</option>`).join("")}</select></label>
              <label>Dosya birimi<select name="birim">${BIRIM.map(([a], i) => `<option value="${i}">${a}</option>`).join("")}</select></label>
            </div>
            <details class="sp-3b-ek"><summary>Yüzey işlemi ve tolerans <small>(isteğe bağlı)</small></summary>
              <label>Yüzey işlemi<input name="yuzey" maxlength="80" placeholder="ör. eloksal, boya, galvaniz"></label>
              <label>Tolerans<input name="tolerans" maxlength="80" placeholder="ör. ±0,05 mm"></label>
            </details>
            ${portalMi() ? '<button type="submit" class="dug ana">Tahmini fiyat al</button>' : ""}
          </form>
          <div class="sp-tahmin-yer" aria-live="polite"></div>
        </div>
      </div>`;
    document.body.appendChild(dlg);
    dlg.showModal();
    let kapali = false, cerceve = 0, ren = null, gozlem = null, olcum = null;
    const kapat = () => {
      if (kapali) return; kapali = true;
      cancelAnimationFrame(cerceve); gozlem?.disconnect();
      try { ren?.dispose(); ren?.forceContextLoss?.(); } catch {}
      dlg.close(); dlg.remove();
    };
    dlg.addEventListener("close", kapat);
    dlg.addEventListener("click", e => { if (e.target === dlg || e.target.closest("[data-kapat]")) kapat(); });
    const sahne = dlg.querySelector(".sp-3b-sahne"), olcuEl = dlg.querySelector(".sp-3b-olcu"), form = dlg.querySelector("form"), yer = dlg.querySelector(".sp-tahmin-yer");

    const olcuYaz = () => {
      if (!olcum) return;
      const k = BIRIM[+form.birim.value][1], b = olcum.boyut.map(x => x * k);
      const hacim = olcum.hacim * k ** 3 / 1000, alan = olcum.alan * k ** 2 / 100;
      const yog = MALZEME.find(m => m[0] === form.malzeme.value)?.[2] || 0, kg = yog ? hacim * yog / 1000 : 0;
      olcum.yaz = { olcu: b.map(x => sayi(x, 1)).join(" × "), hacim, alan, kg };
      olcuEl.innerHTML = `<div><dt>Ölçü (mm)</dt><dd>${esc(olcum.yaz.olcu)}</dd></div>
        <div><dt>Hacim</dt><dd>${esc(sayi(hacim, 2))} cm³</dd></div>
        <div><dt>Yüzey alanı</dt><dd>${esc(sayi(alan, 1))} cm²</dd></div>
        <div><dt>Ağırlık</dt><dd>${kg ? `${esc(sayi(kg, 2))} kg` : "Malzeme seçin"}</dd></div>`;
    };
    // Üretilebilirlik uyarıları: sorunlu yer modelde kırmızı görünür, sipariş durmaz.
    const dfmEl = dlg.querySelector(".sp-dfm");
    let uyarilar = [], secili = -1, boya = null;
    const dfmCiz = () => {
      dfmEl.innerHTML = !uyarilar.length ? '<p class="sp-dfm-iyi">Genel kontrolde sorun görünmedi. Son sözü OSTİM ustası söyler.</p>'
        : `<h3>Üretilebilirlik uyarıları</h3><ul>${uyarilar.map((u, i) => `<li><button type="button" data-dfm="${i}" aria-pressed="${secili === i}"${u.ucgenler.length ? "" : " disabled"}><b>${esc(u.baslik)}</b><span>${esc(u.metin)}</span></button></li>`).join("")}</ul><p class="kucuk">Uyarılar siparişinizi durdurmaz. Değerler geneldir, son kararı OSTİM verir.</p>`;
      boya?.(secili >= 0 ? uyarilar[secili].ucgenler : uyarilar.flatMap(u => u.ucgenler));
    };
    const dfmBak = () => {
      if (!olcum || !window.SPDFM) return;
      secili = -1;
      try { uyarilar = window.SPDFM.incele({ ucgen: olcum.v, yuzler: olcum.yuzler, k: BIRIM[+form.birim.value][1], surec: form.surec.value, tolerans: form.tolerans.value, olcum }); }
      catch (h) { console.error(h); dfmEl.innerHTML = ""; return; }
      dfmCiz();
    };
    dfmEl.addEventListener("click", e => { const d = e.target.closest("[data-dfm]"); if (d) { secili = secili === +d.dataset.dfm ? -1 : +d.dataset.dfm; dfmCiz(); dfmEl.querySelector(`[data-dfm="${d.dataset.dfm}"]`)?.focus(); } });
    form.addEventListener("change", e => { olcuYaz(); if (["birim", "surec", "tolerans"].includes(e.target.name)) dfmBak(); });
    form.addEventListener("submit", async e => {
      e.preventDefault();
      const d = form.querySelector("[type=submit]"); if (!d) return;
      d.disabled = true; yer.innerHTML = bekleHtml();
      const y = olcum?.yaz || {};
      try {
        yer.innerHTML = sonucHtml(await tahminIste({ pid, parca: ad, surec: form.surec.value, malzeme: form.malzeme.value, adet: Math.max(1, +form.adet.value || 1),
          olcu: y.olcu, hacim_cm3: y.hacim?.toFixed(3), alan_cm2: y.alan?.toFixed(2), agirlik_kg: y.kg ? y.kg.toFixed(4) : "",
          yuzey: form.yuzey.value, tolerans: form.tolerans.value }));
        yer.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      } catch (h) { yer.innerHTML = `<p class="sp-tahmin-hata" role="alert">${esc(h.message)}</p>`; }
      d.disabled = false;
    });

    try {
      const buf = file ? await file.arrayBuffer() : await fetch(url, { credentials: "same-origin" }).then(c => { if (!c.ok) throw new Error("Dosya indirilemedi."); return c.arrayBuffer(); });
      const step = /\.(step|stp)$/i.test(ad) || new TextDecoder().decode(buf.slice(0, 12)) === "ISO-10303-21";
      const [{ ucgen, yuzler }, { T, OrbitControls }] = await Promise.all([step ? stepOku(buf) : Promise.resolve({ ucgen: stlOku(buf), yuzler: null }), three()]);
      if (kapali) return;
      olcum = { ...olc(ucgen), v: ucgen.slice(), yuzler }; olcuYaz();     // the drawing below moves its own copy
      const g = new T.BufferGeometry();
      g.setAttribute("position", new T.BufferAttribute(ucgen, 3));
      g.translate(-olcum.merkez[0], -olcum.merkez[1], -olcum.merkez[2]);
      // parçayı en ince yönü yukarı bakacak şekilde yatır: dönerken hiç kenardan (çizgi gibi) görünmez
      const ince = olcum.boyut.indexOf(Math.min(...olcum.boyut));
      if (ince === 2) g.rotateX(-Math.PI / 2); else if (ince === 0) g.rotateZ(Math.PI / 2);
      g.computeVertexNormals(); g.computeBoundingBox();
      const kutu = g.boundingBox.getSize(new T.Vector3());
      const s = new T.Scene(); s.background = new T.Color(0xf4f5f7);
      s.add(new T.Mesh(g, new T.MeshStandardMaterial({ color: 0xc3c9d0, metalness: 0.3, roughness: 0.5, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })));
      const kirmizi = new T.Mesh(new T.BufferGeometry(), new T.MeshBasicMaterial({ color: 0xe31d1a, side: T.DoubleSide })); kirmizi.visible = false; s.add(kirmizi);
      boya = l => {
        const p = new Float32Array(l.length * 9);
        l.forEach((i, j) => p.set(ucgen.subarray(i * 9, i * 9 + 9), j * 9));
        kirmizi.geometry.dispose(); kirmizi.geometry = new T.BufferGeometry();
        kirmizi.geometry.setAttribute("position", new T.BufferAttribute(p, 3));
        kirmizi.visible = l.length > 0;
      };
      s.add(new T.LineSegments(new T.EdgesGeometry(g, 30), new T.LineBasicMaterial({ color: 0x3b4047 })));
      s.add(new T.HemisphereLight(0xffffff, 0x9aa0a8, 1.3));
      const isik = new T.DirectionalLight(0xffffff, 1.8); isik.position.set(1, 2, 1.3); s.add(isik);
      const isik2 = new T.DirectionalLight(0xffffff, 0.6); isik2.position.set(-1.2, 0.6, -1); s.add(isik2);
      const r = Math.max(kutu.x, kutu.y, kutu.z) || 1;
      const zemin = new T.GridHelper(r * 3, 24, 0xc9ced5, 0xdfe2e6); zemin.position.y = -kutu.y / 2 - r * 0.002; s.add(zemin);
      const kam = new T.PerspectiveCamera(38, 1, r / 100, r * 100);
      kam.position.set(r * 1.05, r * 0.95, r * 1.35);
      ren = new T.WebGLRenderer({ antialias: true });
      ren.setPixelRatio(Math.min(devicePixelRatio, 2));
      sahne.innerHTML = ""; sahne.appendChild(ren.domElement);
      ren.domElement.setAttribute("aria-label", "Parçayı döndürmek için sürükleyin, yakınlaştırmak için kaydırın");
      const kon = new OrbitControls(kam, ren.domElement);
      kon.enableDamping = true; kon.autoRotate = !matchMedia("(prefers-reduced-motion: reduce)").matches; kon.autoRotateSpeed = 1.2;
      kon.addEventListener("start", () => { kon.autoRotate = false; });
      const boyutla = () => { const w = sahne.clientWidth || 400, h = sahne.clientHeight || 320; ren.setSize(w, h, false); kam.aspect = w / h; kam.updateProjectionMatrix(); };
      gozlem = new ResizeObserver(boyutla); gozlem.observe(sahne); boyutla();
      const dongu = () => { if (kapali) return; kon.update(); ren.render(s, kam); cerceve = requestAnimationFrame(dongu); };
      dongu();
      setTimeout(() => { if (!kapali) dfmBak(); }, 60);
    } catch (h) {
      if (!kapali) sahne.innerHTML = `<p class="sp-tahmin-hata" role="alert">${esc(h?.message || "Model açılamadı.")}</p>`;
    }
  }

  window.SP3B = { ac, tahminKart, modelMi };
})();
