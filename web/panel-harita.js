/* Firma penceresindeki harita: MapLibre GL, OpenFreeMap, uydu, 3B bina ve arazi, yakındaki firmalar, yol tarifi.
   Katman düzeni ve arazi yaklaşımı OSIRIS'ten (github.com/simplifaisoul/osiris, MIT) uyarlandı. Yol: sunucudaki OSRM.
   Dışa açılan: window.SPH = { kur(kap, firma, konum, sevk?) }. panel.js'teki $, esc, ik, api, post, tost kullanılır. */
(() => {
  "use strict";
  const OSTIM = { lat: 39.9742647, lon: 32.7428491 };
  const OFM = "https://tiles.openfreemap.org";
  const GORUNUMLER = [["sokak", "Sokak"], ["uydu", "Uydu"], ["gece", "Gece"]];
  const KATMANLAR = [["bina", "3B bina", "firma"], ["arazi", "Arazi", "harita"], ["yakin", "Yakındakiler", "kume"]];
  const sayi = (x, b = 0) => Number(x).toLocaleString("tr-TR", { maximumFractionDigits: b });
  const uzak = m => m >= 950 ? `${sayi(m / 1000, m < 9950 ? 1 : 0)} km` : `${sayi(Math.max(10, Math.round(m / 10) * 10))} m`;
  const sure = s => { const d = Math.max(1, Math.round(s / 60)); return d < 60 ? `${d} dk` : `${Math.floor(d / 60)} sa${d % 60 ? ` ${d % 60} dk` : ""}`; };
  const oku = (k, v) => { try { return localStorage.getItem("sph-" + k) ?? v; } catch { return v; } };
  const yaz = (k, v) => { try { localStorage.setItem("sph-" + k, v); } catch {} };
  const TURLER = [["araba", "Araba", "arabayla", '<path d="M4 16v-4l2-5.5h12l2 5.5v4"/><path d="M3 12h18v5H3z"/><circle cx="7" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>'],
    ["motor", "Motor", "motorla", '<circle cx="5.5" cy="16.5" r="3.5"/><circle cx="18.5" cy="16.5" r="3.5"/><path d="M5.5 16.5h6l3.5-5H8L5 9M15 11.5 13.5 6H17M15 11.5l3.5 5"/>'],
    ["yurume", "Yürüme", "yürüyerek", '<circle cx="13" cy="4" r="1.8"/><path d="m9 21 2.5-6.5L9.5 12l1-4.5L14 8l1.5 3 3 1"/><path d="m10.5 7.5-3.5 2V13M12 14.5l3 2 1 4.5"/>'],
    ["bisiklet", "Bisiklet", "bisikletle", '<circle cx="5.5" cy="16.5" r="3.5"/><circle cx="18.5" cy="16.5" r="3.5"/><path d="M5.5 16.5 9 9h6l3.5 7.5M9 9l3.5 7.5L15 9M8 9h2M15 9l-.8-3H17"/>']];
  const svg = (p, d = 0) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><g transform="rotate(${d} 12 12)">${p}</g></svg>`;
  const ACI = { "slight right": 45, right: 90, "sharp right": 135, uturn: 180, "sharp left": -135, left: -90, "slight left": -45 };
  const adimIkon = y => y === "depart" ? svg('<circle cx="12" cy="12" r="4.5"/>') : y === "arrive" ? ik("konum") : y === "roundabout" || y === "rotary" ? svg('<path d="M19 12a7 7 0 1 1-2.5-5.4"/><path d="M17 2.5v4.4h-4.4"/>') : svg('<path d="M12 20V5M6 11l6-6 6 6"/>', ACI[y] || 0);
  const rotaIkon = svg('<circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="5" r="2.5"/><path d="M8.5 19H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6.5"/>');
  const bosKume = () => ({ type: "FeatureCollection", features: [] });

  let kutuphane = null, acik = null;
  function yukle() {
    return kutuphane ||= new Promise((tamam, hata) => {
      const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "/static/lib/maplibre-gl.css?v=5.24.1"; document.head.append(l);
      const s = document.createElement("script"); s.src = "/static/lib/maplibre-gl.js?v=5.24.1"; s.onload = () => tamam(window.maplibregl);
      s.onerror = () => { kutuphane = null; hata(new Error("Harita açılamadı.")); }; document.head.append(s);
    });
  }
  const stil = g => g === "uydu" ? {
    version: 8, glyphs: OFM + "/fonts/{fontstack}/{range}.pbf",
    sources: {
      uydu: { type: "raster", tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}?blankTile=false"], tileSize: devicePixelRatio > 1.2 ? 128 : 256, maxzoom: 19,   // keskin ekranda bir kademe daha ayrıntılı karo; görüntü yoksa 404 gelir, üst karo kalır
        attribution: "Görüntü: Esri, Maxar, Earthstar Geographics" },
      openmaptiles: { type: "vector", url: OFM + "/planet" },
    },
    layers: [
      { id: "zemin", type: "background", paint: { "background-color": "#0A1018" } },
      { id: "uydu", type: "raster", source: "uydu", paint: { "raster-opacity": .95, "raster-saturation": -.22, "raster-contrast": .08 } },   // ham görüntü sarıya çalıyor
      { id: "uydu-yol", type: "symbol", source: "openmaptiles", "source-layer": "transportation_name", minzoom: 14,
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"], "text-size": 12 },
        paint: { "text-color": "#fff", "text-halo-color": "rgba(0,0,0,.75)", "text-halo-width": 1.4 } },
    ],
  } : `${OFM}/styles/${g === "gece" ? "dark" : "liberty"}`;

  // sevk: { ad, lat, lon } verilirse rota o noktadan çizilir (üretici firmadan müşteriye).
  let yolKapatti = false;   // kullanıcı yol tarifini kapattıysa sonraki firmalarda kendiliğinden açılmasın
  async function kur(kap, f, k, sevk = null) {
    acik?.kaldir();
    const hedef = [k.lon, k.lat], kesinlik = k.kesinlik === "yaklaşık" ? "Konum yaklaşık (bölge merkezi)" : k.kesinlik === "sokak" ? "Sokak düzeyinde konum" : "Adres düzeyinde konum";
    const gtarif = `https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=${k.lat.toFixed(6)},${k.lon.toFixed(6)}`;
    let gorunum = oku("gorunum", "uydu");
    if (!GORUNUMLER.some(x => x[0] === gorunum)) gorunum = "sokak";
    const binaSec = { uydu: false, diger: true }, binaYer = () => gorunum === "uydu" ? "uydu" : "diger";   // uyduda 3B kutular fotoğrafı kapatır
    const secili = { bina: binaSec[binaYer()], arazi: false, yakin: false };
    kap.innerHTML = `<div class="sph">
      <div class="sph-sahne"><div class="sph-harita" role="region" aria-label="${esc(f.ad)} konum haritası"></div><div class="sph-golge" aria-hidden="true"></div>
      <div class="sph-kunye"><b>${esc(f.ad)}</b><span${k.kesinlik === "yaklaşık" ? ' class="yaklasik"' : ""}>${kesinlik}</span></div>
      <div class="sph-ust">
        <div class="sph-gorunum" role="group" aria-label="Harita görünümü">${GORUNUMLER.map(([g, ad]) => `<button type="button" data-sph-g="${g}" aria-pressed="${g === gorunum}">${ad}</button>`).join("")}</div>
        <span class="sph-okuma" aria-hidden="true"></span>
      </div>
      <div class="sph-cubuk">
        <button type="button" data-sph="yol" aria-expanded="false">${rotaIkon}Yol tarifi</button>
        <div class="sph-katman" role="group" aria-label="Harita katmanları">${KATMANLAR.filter(([x]) => !(sevk && x === "yakin")).map(([x, ad, i]) => `<button type="button" class="${secili[x] ? " on" : ""}" data-sph-k="${x}" aria-pressed="${secili[x]}">${ik(i)}${ad}</button>`).join("")}</div>
        <a href="${esc(k.maps)}" target="_blank" rel="noopener" aria-label="Google Haritalar'da aç">${ik("konum")}Google</a>
        <a href="${esc(k.osm)}" target="_blank" rel="noopener" aria-label="OpenStreetMap'te aç">${ik("web")}OSM</a>
        <button type="button" data-sph="tam">${svg('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>')}Tam ekran</button>
      </div>
      <div class="sph-yol" hidden></div></div></div>`;
    const kok = kap.firstElementChild, yolKutu = $(".sph-yol", kok), sahne = $(".sph-harita", kok);
    let ML, map;
    try {
      ML = await yukle();
      if (!kok.isConnected) return;
      map = new ML.Map({ container: sahne, style: stil(gorunum), center: hedef, zoom: k.kesinlik === "yaklaşık" ? 14 : gorunum === "uydu" ? 17 : 15.6, pitch: gorunum === "uydu" ? 20 : 48, bearing: -16, maxPitch: 70, maxZoom: gorunum === "uydu" ? 19 : 22, attributionControl: { compact: true }, cooperativeGestures: true,
        locale: { "CooperativeGesturesHandler.WindowsHelpText": "Yakınlaştırmak için Ctrl tuşuyla kaydır", "CooperativeGesturesHandler.MacHelpText": "Yakınlaştırmak için ⌘ tuşuyla kaydır", "CooperativeGesturesHandler.MobileHelpText": "Haritayı iki parmakla gezdir", "NavigationControl.ZoomIn": "Yakınlaştır", "NavigationControl.ZoomOut": "Uzaklaştır", "NavigationControl.ResetBearing": "Kuzeye çevir" } });
    } catch (e) {   // WebGL yoksa eski gömülü harita kalır
      const d = .007;
      sahne.innerHTML = `<iframe class="harita-cerceve" title="${esc(f.ad)} konumu" loading="lazy" referrerpolicy="no-referrer" src="https://www.openstreetmap.org/export/embed.html?bbox=${[k.lon - d * 1.6, k.lat - d, k.lon + d * 1.6, k.lat + d].map(x => x.toFixed(5)).join(",")}&layer=mapnik&marker=${k.lat.toFixed(6)},${k.lon.toFixed(6)}"></iframe>`;
      $(".sph-ust", kok).hidden = $(".sph-katman", kok).hidden = true;
      $('[data-sph="yol"]', kok).outerHTML = `<a href="${gtarif}" target="_blank" rel="noopener">${rotaIkon}Yol tarifi</a>`;
      return;
    }
    map.addControl(new ML.NavigationControl({ visualizePitch: true }), "bottom-right");
    const okuma = $(".sph-okuma", kok), derece = x => x.toFixed(4).replace(".", ",");
    const okuYaz = n => { okuma.innerHTML = `<b>${derece(n.lat)}</b> <b>${derece(n.lng)}</b> yakınlık <b>${sayi(map.getZoom(), 1)}</b>`; };
    map.on("mousemove", e => okuYaz(e.lngLat)); map.on("move", () => okuYaz(map.getCenter())); okuYaz(map.getCenter());
    const igne = renk => { const d = document.createElement("div"); d.className = "sph-igne " + renk; d.innerHTML = "<i></i>"; return d; };
    const firmaIgne = igne("firma"); firmaIgne.title = f.ad;
    new ML.Marker({ element: firmaIgne, anchor: "bottom" }).setLngLat(hedef).addTo(map);

    const veri = { yakin: null }, yol = { baslangic: null, tur: "", aranan: "", bulunan: null, arac: "araba", turler: ["araba"], yollar: null, secili: 0, son: null, cizgi: null, isaret: null, sec: false, no: 0, kare: 0 };
    const altaGore = () => map.getStyle().layers.find(l => l.type === "symbol")?.id;
    function katmanKur() {
      const ayrinti = map.getStyle().layers.filter(l => l.type === "fill-extrusion" && !l.id.startsWith("sph-"));
      ayrinti.forEach(l => map.setLayoutProperty(l.id, "visibility", "none"));
      if (map.getSource("openmaptiles") && !map.getLayer("sph-bina")) map.addLayer({ id: "sph-bina", type: "fill-extrusion", source: "openmaptiles", "source-layer": "building", minzoom: 13.5, filter: ["!=", ["get", "hide_3d"], true],
        layout: { visibility: secili.bina ? "visible" : "none" },
        paint: { "fill-extrusion-color": gorunum === "gece" ? "#3b4150" : gorunum === "uydu" ? "#e9e4da" : "#d3d7dd", "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6], "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0], "fill-extrusion-opacity": gorunum === "uydu" ? .6 : .85 } }, altaGore());
      if (!map.getSource("sph-dem")) map.addSource("sph-dem", { type: "raster-dem", tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"], encoding: "terrarium", tileSize: 256, maxzoom: 13, attribution: "Yükseklik: Mapzen, AWS" });
      for (const s of ["yakin", "diger", "rota"]) if (!map.getSource("sph-" + s)) map.addSource("sph-" + s, { type: "geojson", data: bosKume() });
      if (!map.getLayer("sph-rota")) {
        const ortak = { type: "line", source: "sph-rota", layout: { "line-cap": "round", "line-join": "round" } };
        map.addLayer({ ...ortak, source: "sph-diger", id: "sph-diger-kenar", paint: { "line-color": "#0B1B24", "line-width": 8, "line-opacity": .55 } });
        map.addLayer({ ...ortak, source: "sph-diger", id: "sph-diger", paint: { "line-color": "#B4C3CC", "line-width": 4.5 } });
        map.addLayer({ ...ortak, id: "sph-rota-isik", paint: { "line-color": "#22D3EE", "line-width": 22, "line-blur": 16, "line-opacity": .45 } });
        map.addLayer({ ...ortak, id: "sph-rota-kenar", paint: { "line-color": "#0B1B24", "line-width": 10, "line-opacity": .9 } });
        map.addLayer({ ...ortak, id: "sph-rota", paint: { "line-color": "#22D3EE", "line-width": 6 } });
      }
      if (!map.getLayer("sph-yakin")) map.addLayer({ id: "sph-yakin", type: "circle", source: "sph-yakin", paint: { "circle-radius": 7, "circle-color": "#245A8C", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      veriKoy("yakin"); rotaKoy(); digerKoy(); arazi();
    }
    const arazi = () => map.setTerrain(secili.arazi ? { source: "sph-dem", exaggeration: 1.5 } : null);
    const nokta = x => ({ type: "Feature", geometry: { type: "Point", coordinates: [x.lon, x.lat] }, properties: x });
    const veriKoy = s => map.getSource("sph-" + s)?.setData(secili[s] && veri[s] ? { type: "FeatureCollection", features: veri[s].map(nokta) } : bosKume());
    const rotaKoy = (cizgi = yol.cizgi) => map.getSource("sph-rota")?.setData(cizgi?.length > 1 ? { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: cizgi } } : bosKume());
    const digerKoy = () => map.getSource("sph-diger")?.setData({ type: "FeatureCollection", features: (yol.yollar || []).flatMap((y, i) => i === yol.secili ? [] : [{ type: "Feature", properties: { i }, geometry: y.cizgi }]) });
    map.on("style.load", katmanKur);

    async function katman(ad, dug) {
      secili[ad] = !secili[ad]; dug.classList.toggle("on", secili[ad]); dug.setAttribute("aria-pressed", secili[ad]);
      if (ad === "bina") { binaSec[binaYer()] = secili.bina; if (map.getLayer("sph-bina")) map.setLayoutProperty("sph-bina", "visibility", secili.bina ? "visible" : "none"); if (secili.bina) map.easeTo({ pitch: 50, zoom: Math.max(map.getZoom(), 15) }); return; }
      if (ad === "arazi") { arazi(); map.easeTo(secili.arazi ? { pitch: 62, zoom: Math.min(map.getZoom(), 12.6) } : { center: hedef, pitch: 48, zoom: 15.6 }); return; }
      if (secili[ad] && !veri[ad]) {
        dug.disabled = true;
        try { const r = await api("/api/panel/harita/yakin?anahtar=" + encodeURIComponent(f.anahtar)); veri[ad] = r.firmalar || []; }
        catch (e) { secili[ad] = false; dug.classList.remove("on"); dug.setAttribute("aria-pressed", false); tost(e.message, true); }
        dug.disabled = false;
        if (!kok.isConnected) return;
      }
      veriKoy(ad);
      if (!secili[ad]) return;
      const l = veri[ad];
      if (!l.length) return tost("Yakında konumu bilinen başka firma yok.");
      const b = new ML.LngLatBounds(hedef, hedef); l.slice(0, 12).forEach(x => b.extend([x.lon, x.lat])); map.fitBounds(b, { padding: 60, maxZoom: 15.5 });
    }
    let balon = null;
    const balonAc = (yer, html) => { balon?.remove(); balon = new ML.Popup({ offset: 12, maxWidth: "280px" }).setLngLat(yer).setHTML(html).addTo(map); };
    map.on("click", e => {
      if (yol.sec) { yol.sec = false; yol.aranan = ""; sahne.classList.remove("secim"); return baslangic({ lat: e.lngLat.lat, lon: e.lngLat.lng }, "harita"); }
      const dy = map.getLayer("sph-diger") && map.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ["sph-diger"] })[0];
      if (dy) return yolSec(dy.properties.i);
      const x = map.queryRenderedFeatures(e.point, { layers: ["sph-yakin"].filter(l => map.getLayer(l)) })[0]; if (!x) return;
      const p = x.properties, yer = x.geometry.coordinates;
      balonAc(yer, `<b>${esc(p.ad)}</b><p>${uzak(p.metre)} uzakta</p><button type="button" class="dug kucuk" data-firma="${esc(p.anahtar)}">Firmayı aç</button>`);
    });
    for (const l of ["sph-yakin", "sph-diger"]) { map.on("mouseenter", l, () => { map.getCanvas().style.cursor = "pointer"; }); map.on("mouseleave", l, () => { map.getCanvas().style.cursor = ""; }); }

    // ---------------- yol tarifi ----------------
    function yolCiz(govde = "") {
      const s = (t, ad, i) => `<button type="button" data-sph-b="${t}" aria-pressed="${yol.tur === t}">${ik(i)}${ad}</button>`;
      yolKutu.innerHTML = `<div class="sph-yol-bas"><b>${sevk ? "Sevkiyat rotası" : "Yol tarifi: nereden?"}</b><button type="button" class="ikon-dug" data-sph="yolkapat" aria-label="Yol tarifini kapat">${ik("kapat")}</button></div>
        <div class="sph-bas-sec" role="group" aria-label="Başlangıç noktası">${sevk ? s("sevk", "Üretici firma", "firma") : s("ostim", "OSTİM merkezi", "firma")}${s("ben", "Konumum", "konum")}${s("harita", "Haritadan seç", "harita")}</div>
        ${yol.turler.length > 1 ? `<div class="sph-arac" role="group" aria-label="Nasıl gidilecek">${TURLER.filter(t => yol.turler.includes(t[0])).map(t => `<button type="button" data-sph-arac="${t[0]}" aria-pressed="${t[0] === yol.arac}">${svg(t[3])}${t[1]}</button>`).join("")}</div>` : ""}
        ${yol.tur === "harita" ? `<div class="sph-ara"><input class="g" type="search" data-sph-q aria-label="Başlangıç yeri ara" placeholder="Yer, adres ya da firma ara" autocomplete="off" enterkeyhint="search" maxlength="120" value="${esc(yol.aranan)}"><button type="button" class="dug kucuk ana" data-sph="ara">${ik("ara")}Ara</button></div>` : ""}
        <div class="sph-yol-govde" role="status">${govde}</div>`;
    }
    const yazi = t => yolCiz(`<p class="sph-not">${t}</p>`);
    function yolTemizle() {
      yol.no++; cancelAnimationFrame(yol.kare); yol.cizgi = null; yol.yollar = null; digerKoy(); yol.sec = false; sahne.classList.remove("secim"); yol.isaret?.remove(); yol.isaret = null; rotaKoy();
    }
    async function baslangic(b, tur) {
      yolTemizle(); yol.tur = tur; yol.son = b; const no = yol.no;
      const i = new ML.Marker({ element: igne("baslangic"), anchor: "center", draggable: true }).setLngLat([b.lon, b.lat]).addTo(map); yol.isaret = i;
      i.on("dragend", () => { const x = i.getLngLat(); yol.aranan = ""; baslangic({ lat: x.lat, lon: x.lng }, "harita"); });
      yolCiz('<p class="sph-not"><span class="donen"></span> Yol hesaplanıyor</p>');
      let r;
      try { r = await post("/api/panel/rota", { b_lat: b.lat, b_lon: b.lon, v_lat: k.lat, v_lon: k.lon, tur: yol.arac }); }
      catch (e) { if (no === yol.no) yolCiz(`<p class="sph-not hata">${esc(e.message)}</p><a class="dug kucuk" href="${gtarif}" target="_blank" rel="noopener">Google ile yol tarifi al</a>`); return; }
      if (no !== yol.no || !kok.isConnected) return;
      yol.turler = r.turler || ["araba"];
      if (r.metre < 60) return yazi("Başlangıç ile varış aynı yerde. Başka bir başlangıç seç.");
      yol.yollar = r.yollar || [r]; yolSec(0);
    }
    async function yerAra() {
      const g = $("[data-sph-q]", yolKutu), q = g.value.trim(), kutu = $(".sph-yol-govde", yolKutu); yol.aranan = q;
      if (q.length < 3) { kutu.innerHTML = '<p class="sph-not hata">En az 3 harf yaz.</p>'; return g.focus(); }
      yolTemizle(); yol.son = null; yol.sec = true; sahne.classList.add("secim"); const no = yol.no;
      kutu.innerHTML = '<p class="sph-not"><span class="donen"></span> Aranıyor</p>';
      try {
        const r = await post("/api/panel/harita/ara", { q }); if (no !== yol.no) return;
        yol.bulunan = r.yerler;
        kutu.innerHTML = r.yerler.length ? `<div class="sph-yerler">${r.yerler.map((y, n) => `<button type="button" data-sph-yer="${n}">${ik("konum")}<span><b>${esc(y.ad)}</b>${y.alt ? `<small>${esc(y.alt)}</small>` : ""}</span></button>`).join("")}</div>` : '<p class="sph-not">Bulunamadı. İlçe adını da yaz ya da haritada başlangıç noktasına tıkla.</p>';
      } catch (e) { if (no === yol.no) kutu.innerHTML = `<p class="sph-not hata">${esc(e.message)}</p>`; }
    }
    kok.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches("[data-sph-q]")) { e.preventDefault(); e.stopPropagation(); yerAra(); } });
    function yolSec(i, odak = false) {
      const r = yol.yollar?.[i]; if (!r) return;
      cancelAnimationFrame(yol.kare); yol.secili = i; const c = r.cizgi.coordinates, no = ++yol.no;
      const hizli = yol.yollar[0].saniye, fark = y => Math.round((y.saniye - hizli) / 60);
      yolCiz(`<div class="sph-ozet"><b>${sure(r.saniye)}</b><span>${uzak(r.metre)}, ${TURLER.find(t => t[0] === yol.arac)[2]}</span></div>${r.uzerinden ? `<p class="sph-not">${esc(r.uzerinden)} üzerinden</p>` : ""}
        ${yol.yollar.length > 1 ? `<div class="sph-yollar" role="group" aria-label="Yol seçenekleri">${yol.yollar.map((y, n) => `<button type="button" data-sph-y="${n}" aria-pressed="${n === i}"><span><b>${sure(y.saniye)}</b>${y.uzerinden ? `<small>${esc(y.uzerinden)}</small>` : ""}</span><span>${uzak(y.metre)}<small>${n === 0 ? "En hızlı" : fark(y) > 0 ? `${fark(y)} dk uzun` : "Aynı süre"}</small></span></button>`).join("")}</div>` : ""}
        <p class="sph-not">Şimdi çıkarsan tahmini varış <b>${new Date(Date.now() + r.saniye * 1000).toLocaleString("tr-TR", { hour: "2-digit", minute: "2-digit", ...(r.saniye > 36000 ? { day: "numeric", month: "long" } : {}) })}</b>.</p>
        <ol class="sph-adimlar">${r.adimlar.map((a, n) => `<li><button type="button" data-sph-adim="${n}">${adimIkon(a.yon)}<span>${esc(a.yazi)}</span>${a.metre ? `<small>${uzak(a.metre)}</small>` : ""}</button></li>`).join("")}</ol>
        ${yol.arac === "araba" ? '<p class="sph-not">Süreye trafik dahil değil.</p>' : yol.arac === "motor" ? '<p class="sph-not">Motor için araba yolu ve süresi kullanılır, trafik dahil değil.</p>' : ""}<a class="dug kucuk" href="${gtarif.replace("driving", { araba: "driving", motor: "driving", yurume: "walking", bisiklet: "bicycling" }[yol.arac])}" target="_blank" rel="noopener">${ik("dis")} Telefonda Google ile aç</a>`);
      yol.adimlar = r.adimlar; yol.cizgi = c; digerKoy();
      if (odak) $(`[data-sph-y="${i}"]`, yolKutu)?.focus({ preventScroll: true });
      const sinir = c.reduce((x, y) => x.extend(y), new ML.LngLatBounds(c[0], c[0]));
      const genis = kok.clientWidth > 700;
      map.fitBounds(sinir, { padding: genis ? { top: 90, bottom: 80, left: 50, right: 500 } : { top: 80, bottom: 70, left: 40, right: 40 }, maxZoom: 17, pitch: gorunum === "uydu" ? 0 : 30, bearing: 0, duration: AZ_HAREKET ? 0 : 900 });
      if (AZ_HAREKET) return rotaKoy();
      const t0 = performance.now(), ciz = t => {
        if (no !== yol.no) return;
        const o = Math.min(1, (t - t0) / 1100); rotaKoy(c.slice(0, Math.max(2, Math.ceil(c.length * (1 - (1 - o) ** 3)))));
        if (o < 1) yol.kare = requestAnimationFrame(ciz);
      };
      yol.kare = requestAnimationFrame(ciz);
    }
    function secBaslangic(t) {
      if (t === "sevk") return baslangic(sevk, "sevk");
      if (t === "ostim") return baslangic(OSTIM, "ostim");
      yolTemizle(); yol.tur = t; const no = yol.no;
      if (t === "harita") { yol.sec = true; sahne.classList.add("secim"); yol.aranan = ""; yazi("Yukarıdan ara ya da haritada başlangıç noktasına tıkla."); return $("[data-sph-q]", yolKutu)?.focus({ preventScroll: true }); }
      if (!navigator.geolocation) return yazi("Tarayıcın konum vermiyor. Haritadan seçebilirsin.");
      yazi("Konum izni bekleniyor");
      navigator.geolocation.getCurrentPosition(p => { if (no === yol.no) baslangic({ lat: p.coords.latitude, lon: p.coords.longitude }, "ben"); },
        () => { if (no === yol.no) yazi("Konumun alınamadı. Tarayıcıda izin ver ya da haritadan seç."); }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 });
    }
    function yolAc(ac) {
      yolKutu.hidden = !ac; const d = $('[data-sph="yol"]', kok); d.setAttribute("aria-expanded", ac);
      if (!ac) { yolTemizle(); yol.tur = ""; map.easeTo({ center: hedef, zoom: gorunum === "uydu" ? 17 : 15.6, pitch: gorunum === "uydu" ? 20 : 48, bearing: -16 }); d.focus({ preventScroll: true }); return; }
      secBaslangic(sevk ? "sevk" : "ostim");
    }

    kok.addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return; const d = b.dataset;
      if (d.sphG && d.sphG !== gorunum) { gorunum = d.sphG; yaz("gorunum", gorunum); $$("[data-sph-g]", kok).forEach(x => x.setAttribute("aria-pressed", x.dataset.sphG === gorunum)); map.setTerrain(null); map.setStyle(stil(gorunum), { diff: false });
        secili.bina = binaSec[binaYer()]; const bd = $('[data-sph-k="bina"]', kok); bd?.classList.toggle("on", secili.bina); bd?.setAttribute("aria-pressed", secili.bina);
        map.setMaxZoom(gorunum === "uydu" ? 19 : 22);
        if (gorunum === "uydu" && !yol.cizgi) map.easeTo({ center: hedef, zoom: 17, pitch: 20, offset: [!yolKutu.hidden && sahne.clientWidth > 720 ? -200 : 0, 0], duration: AZ_HAREKET ? 0 : 900 }); }
      else if (d.sphK) katman(d.sphK, b);
      else if (d.sphB) secBaslangic(d.sphB);
      else if (d.sph === "ara") yerAra();
      else if (d.sphYer) { const y = yol.bulunan[+d.sphYer]; yol.aranan = y.ad; baslangic(y, "harita"); }
      else if (d.sphY) yolSec(+d.sphY, true);
      else if (d.sphArac && d.sphArac !== yol.arac) { yol.arac = d.sphArac; if (yol.son && yol.tur && !yol.sec) baslangic(yol.son, yol.tur); else $$("[data-sph-arac]", yolKutu).forEach(x => x.setAttribute("aria-pressed", x.dataset.sphArac === yol.arac)); }
      else if (d.sphAdim) { const a = yol.adimlar?.[+d.sphAdim]; if (a?.nokta) map.easeTo({ center: a.nokta, zoom: 16.5 }); }
      else if (d.sph === "yol" || d.sph === "yolkapat") { const ac = d.sph === "yol" && yolKutu.hidden; if (!sevk) yolKapatti = !ac; yolAc(ac); }
      else if (d.sph === "tam") document.fullscreenElement ? document.exitFullscreen() : kok.requestFullscreen?.().catch(() => tost("Tam ekran açılamadı.", true));
    });
    const gozcu = new MutationObserver(() => { if (!kok.isConnected) bu.kaldir(); });
    const bu = { kaldir() { gozcu.disconnect(); yol.no++; cancelAnimationFrame(yol.kare); map.remove(); if (acik === bu) acik = null; } };
    acik = bu;
    if (sevk || !yolKapatti) map.once("load", () => { if (kok.isConnected && yolKutu.hidden) yolAc(true); });
    gozcu.observe(sevk ? document.body : document.getElementById("cekmece") || document.body, { childList: true, subtree: true });
  }
  window.SPH = { kur };
})();
