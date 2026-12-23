// Üretilebilirlik kontrolü: üçgenlerden (ve STEP yüzeylerinden) sorunlu yerleri bulur. window.SPDFM.
// Sınırlar geneldir; OSTİM ustasının vereceği değerler gelince yalnız LIMIT tablosu değişir. Sipariş hiçbir uyarıda durmaz.
(() => {
  "use strict";
  // olcu: the largest box that fits (mm, long to short), duvar: thinnest wall (mm), delik: smallest hole (mm), derin: depth / diameter
  const LIMIT = {
    "": { olcu: [2000, 1000, 1000], duvar: 0.8, delik: 1, derin: 10 },
    "CNC işleme": { olcu: [1000, 600, 500], duvar: 0.8, delik: 1, derin: 10 },
    "Sac metal": { olcu: [3000, 1500, 1500], duvar: 0.5, delik: 1, derin: 0 },
    "Döküm": { olcu: [1500, 1000, 1000], duvar: 3, delik: 6, derin: 5 },
    "Plastik enjeksiyon": { olcu: [800, 600, 400], duvar: 1, delik: 1, derin: 8 },
    "3B baskı": { olcu: [400, 400, 400], duvar: 0.8, delik: 1, derin: 0 },
    "Kaynaklı imalat": { olcu: [6000, 2500, 2500], duvar: 1.5, delik: 3, derin: 10 },
    "Kauçuk/conta": { olcu: [1000, 1000, 300], duvar: 1, delik: 1.5, derin: 5 },
  };
  const EN_COK = 300000;            // triangles; larger models only get the size checks
  const say = (n, k = 1) => Number(n).toLocaleString("tr-TR", { maximumFractionDigits: k });

  function normaller(v, yon) {
    const n = v.length / 9, out = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const o = i * 9, ux = v[o + 3] - v[o], uy = v[o + 4] - v[o + 1], uz = v[o + 5] - v[o + 2], wx = v[o + 6] - v[o], wy = v[o + 7] - v[o + 1], wz = v[o + 8] - v[o + 2];
      const x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx, b = Math.hypot(x, y, z) || 1;
      out[i * 3] = yon * x / b; out[i * 3 + 1] = yon * y / b; out[i * 3 + 2] = yon * z / b;
    }
    return out;
  }
  function yonBul(v) {
    let h = 0;
    for (let i = 0; i < v.length; i += 9) h += v[i] * (v[i + 4] * v[i + 8] - v[i + 5] * v[i + 7]) - v[i + 1] * (v[i + 3] * v[i + 8] - v[i + 5] * v[i + 6]) + v[i + 2] * (v[i + 3] * v[i + 7] - v[i + 4] * v[i + 6]);
    return h < 0 ? -1 : 1;
  }

  // ---------- edges: neighbours and open borders ----------
  function kenarlar(v, boy) {
    const n = v.length / 9, adim = boy * 1e-5 || 1e-6, nokta = new Map(), no = new Int32Array(n * 3);
    for (let i = 0; i < n * 3; i++) {
      const a = `${Math.round(v[i * 3] / adim)},${Math.round(v[i * 3 + 1] / adim)},${Math.round(v[i * 3 + 2] / adim)}`;
      let k = nokta.get(a);
      if (k === undefined) nokta.set(a, k = nokta.size);
      no[i] = k;
    }
    const kn = new Map(), m = nokta.size;
    for (let i = 0; i < n; i++) for (let j = 0; j < 3; j++) {
      const a = no[i * 3 + j], b = no[i * 3 + (j + 1) % 3];
      if (a === b) continue;
      const k = a < b ? a * m + b : b * m + a, l = kn.get(k);
      if (l) l.push(i); else kn.set(k, [i]);
    }
    return kn;
  }

  // ---------- thin wall: short ray from each triangle centre into the material ----------
  function inceDuvar(v, N, boyut, mn, sinir) {
    const n = v.length / 9, en = Math.max(...boyut), h = Math.max(sinir, en / 64), bol = boyut.map(b => Math.max(1, Math.ceil(b / h) + 1));
    const izgara = new Map(), yari = h * 0.87;
    const hucre = (x, e) => Math.max(0, Math.min(bol[e] - 1, Math.floor((x - mn[e]) / h)));
    for (let i = 0; i < n; i++) {
      const o = i * 9, a = [0, 0, 0], b = [0, 0, 0];
      for (let e = 0; e < 3; e++) { a[e] = hucre(Math.min(v[o + e], v[o + 3 + e], v[o + 6 + e]), e); b[e] = hucre(Math.max(v[o + e], v[o + 3 + e], v[o + 6 + e]), e); }
      const cok = (b[0] - a[0] + 1) * (b[1] - a[1] + 1) * (b[2] - a[2] + 1) > 8, d = N[i * 3] * v[o] + N[i * 3 + 1] * v[o + 1] + N[i * 3 + 2] * v[o + 2];
      for (let x = a[0]; x <= b[0]; x++) for (let y = a[1]; y <= b[1]; y++) for (let z = a[2]; z <= b[2]; z++) {
        if (cok && Math.abs(N[i * 3] * (mn[0] + (x + 0.5) * h) + N[i * 3 + 1] * (mn[1] + (y + 0.5) * h) + N[i * 3 + 2] * (mn[2] + (z + 0.5) * h) - d) > yari) continue;
        const k = (x * bol[1] + y) * bol[2] + z, l = izgara.get(k);
        if (l) l.push(i); else izgara.set(k, [i]);
      }
    }
    const vur = (px, py, pz, dx, dy, dz, i) => {
      const o = i * 9, e1x = v[o + 3] - v[o], e1y = v[o + 4] - v[o + 1], e1z = v[o + 5] - v[o + 2], e2x = v[o + 6] - v[o], e2y = v[o + 7] - v[o + 1], e2z = v[o + 8] - v[o + 2];
      const qx = dy * e2z - dz * e2y, qy = dz * e2x - dx * e2z, qz = dx * e2y - dy * e2x, det = e1x * qx + e1y * qy + e1z * qz;
      if (Math.abs(det) < 1e-12) return Infinity;
      const tx = px - v[o], ty = py - v[o + 1], tz = pz - v[o + 2], u = (tx * qx + ty * qy + tz * qz) / det;
      if (u < -1e-6 || u > 1.000001) return Infinity;
      const rx = ty * e1z - tz * e1y, ry = tz * e1x - tx * e1z, rz = tx * e1y - ty * e1x, w = (dx * rx + dy * ry + dz * rz) / det;
      if (w < -1e-6 || u + w > 1.000001) return Infinity;
      return (e2x * rx + e2y * ry + e2z * rz) / det;
    };
    const kotu = [], alt = en * 1e-5, atla = Math.max(1, Math.ceil(n / 60000));
    let enAz = Infinity;
    for (let i = 0; i < n; i += atla) {
      const o = i * 9, p = [0, 1, 2].map(e => (v[o + e] + v[o + 3 + e] + v[o + 6 + e]) / 3), d = [-N[i * 3], -N[i * 3 + 1], -N[i * 3 + 2]];
      const a = [0, 1, 2].map(e => hucre(Math.min(p[e], p[e] + d[e] * sinir), e)), b = [0, 1, 2].map(e => hucre(Math.max(p[e], p[e] + d[e] * sinir), e));
      let yakin = Infinity;
      for (let x = a[0]; x <= b[0]; x++) for (let y = a[1]; y <= b[1]; y++) for (let z = a[2]; z <= b[2]; z++) for (const j of izgara.get((x * bol[1] + y) * bol[2] + z) || []) {
        // the ray must leave the material through a roughly parallel face
        if (j === i || N[j * 3] * d[0] + N[j * 3 + 1] * d[1] + N[j * 3 + 2] * d[2] < 0.7) continue;
        const t = vur(p[0], p[1], p[2], d[0], d[1], d[2], j);
        if (t > alt && t < yakin) yakin = t;
      }
      if (yakin < sinir) { kotu.push(i); if (yakin < enAz) enAz = yakin; }
    }
    return { kotu, enAz };
  }

  // ---------- holes ----------
  // Triangles of one surface: is it the inside of a cylinder? Returns {cap, derinlik}.
  function silindir(v, N, l, gevsek) {
    if (l.length < 4) return null;
    const n0 = l[0] * 3;
    let a = null, enB = 0.2;
    for (const i of l) {
      const x = N[n0 + 1] * N[i * 3 + 2] - N[n0 + 2] * N[i * 3 + 1], y = N[n0 + 2] * N[i * 3] - N[n0] * N[i * 3 + 2], z = N[n0] * N[i * 3 + 1] - N[n0 + 1] * N[i * 3], b = Math.hypot(x, y, z);
      if (b > enB) { enB = b; a = [x / b, y / b, z / b]; }
    }
    if (!a) return null;
    for (const i of l) if (Math.abs(N[i * 3] * a[0] + N[i * 3 + 1] * a[1] + N[i * 3 + 2] * a[2]) > 0.05) return null;
    const u = Math.abs(a[0]) < 0.9 ? [0, a[2], -a[1]] : [-a[2], 0, a[0]], ub = Math.hypot(...u); u.forEach((_, e) => { u[e] /= ub; });
    const w = [a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]];
    let sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, sxz = 0, syz = 0, sz = 0, m = 0, en = Infinity, bu = -Infinity;
    const nk = [];
    for (const i of l) for (let j = 0; j < 9; j += 3) {
      const o = i * 9 + j, x = v[o] * u[0] + v[o + 1] * u[1] + v[o + 2] * u[2], y = v[o] * w[0] + v[o + 1] * w[1] + v[o + 2] * w[2], t = v[o] * a[0] + v[o + 1] * a[1] + v[o + 2] * a[2];
      nk.push([x, y]); sx += x; sy += y; m++; if (t < en) en = t; if (t > bu) bu = t;
    }
    const ox = sx / m, oy = sy / m;                         // least squares circle around the mean
    for (const [x0, y0] of nk) { const x = x0 - ox, y = y0 - oy, z = x * x + y * y; sxx += x * x; syy += y * y; sxy += x * y; sxz += x * z; syz += y * z; sz += z; }
    const det = 2 * (sxx * syy - sxy * sxy);
    if (Math.abs(det) < 1e-12) return null;
    const cx = (sxz * syy - syz * sxy) / det, cy = (syz * sxx - sxz * sxy) / det, r = Math.sqrt(cx * cx + cy * cy + sz / m);
    if (!(r > 0)) return null;
    let sapma = 0;
    for (const [x, y] of nk) sapma = Math.max(sapma, Math.abs(Math.hypot(x - ox - cx, y - oy - cy) - r));
    if (sapma > r * (gevsek ? 0.06 : 0.03)) return null;
    let ice = 0; const dilim = new Set();
    for (const i of l) {
      const nx = N[i * 3] * u[0] + N[i * 3 + 1] * u[1] + N[i * 3 + 2] * u[2], ny = N[i * 3] * w[0] + N[i * 3 + 1] * w[1] + N[i * 3 + 2] * w[2];
      const o = i * 9, mx = (v[o] + v[o + 3] + v[o + 6]) / 3, my = (v[o + 1] + v[o + 4] + v[o + 7]) / 3, mz = (v[o + 2] + v[o + 5] + v[o + 8]) / 3;
      const x = mx * u[0] + my * u[1] + mz * u[2] - ox - cx, y = mx * w[0] + my * w[1] + mz * w[2] - oy - cy;
      ice += nx * x + ny * y < 0 ? 1 : -1;
      const bas = Math.atan2(y, x);
      dilim.add(Math.floor((bas + Math.PI) / (Math.PI / 4)) % 8);
    }
    return ice > 0 && dilim.size >= 4 ? { cap: 2 * r, derinlik: bu - en } : null;   // 4 of 8 sectors: rounded corners are not holes
  }
  function yuzeyAyir(N, kn, n) {                             // STL has no faces: join neighbours that turn less than 35 degrees
    const kom = Array.from({ length: n }, () => []), gor = new Uint8Array(n), out = [];
    for (const l of kn.values()) if (l.length === 2) {
      const [a, b] = l;
      if (N[a * 3] * N[b * 3] + N[a * 3 + 1] * N[b * 3 + 1] + N[a * 3 + 2] * N[b * 3 + 2] > 0.82) { kom[a].push(b); kom[b].push(a); }
    }
    for (let i = 0; i < n; i++) if (!gor[i]) {
      const g = [i]; gor[i] = 1;
      for (let k = 0; k < g.length; k++) for (const j of kom[g[k]]) if (!gor[j]) { gor[j] = 1; g.push(j); }
      if (g.length >= 8) out.push(g);
    }
    return out;
  }

  // ucgen: Float32Array in file units, yuzler: STEP faces [[first, last], …] or null, k: file unit in mm
  function incele({ ucgen, yuzler, k = 1, surec = "", tolerans = "", olcum }) {
    const L = LIMIT[surec] || LIMIT[""], u = [], n = ucgen.length / 9, b = olcum.boyut.map(x => x * k), en = Math.max(...b), uzun = Math.max(...olcum.boyut);
    const sirali = b.slice().sort((x, y) => y - x);
    if (en < 3) u.push({ baslik: "Dosya birimi yanlış olabilir", metin: `Parçanın en uzun yeri ${say(en, 2)} mm görünüyor. Dosya birimini kontrol edin.`, ucgenler: [] });
    else if (en > 6000) u.push({ baslik: "Dosya birimi yanlış olabilir", metin: `Parçanın en uzun yeri ${say(en / 1000)} metre görünüyor. Dosya birimini kontrol edin.`, ucgenler: [] });
    else if (sirali.some((x, i) => x > L.olcu[i])) u.push({ baslik: "Parça büyük", metin: `${surec || "Genel"} için alışılmış sınır ${L.olcu.join(" × ")} mm. OSTİM uygun tezgâhı ayrıca arar.`, ucgenler: [] });
    const tl = tolerans.match(/\d+(?:[.,]\d+)?/);
    if (tl) { const t = parseFloat(tl[0].replace(",", ".")) * (/mikron|µ|μ|micron/i.test(tolerans) ? 0.001 : 1); if (t > 0 && t < 0.01) u.push({ baslik: "Çok dar tolerans", metin: "±0,01 mm'den dar tolerans her tezgâhta tutmaz. Bu işi OSTİM kendisi inceler.", ucgenler: [], ostim: true }); }
    if (n > EN_COK) { u.push({ baslik: "Model çok ayrıntılı", metin: "Duvar ve delik kontrolü yapılmadı. OSTİM elle bakar.", ucgenler: [], bilgi: true }); return u; }
    const N = normaller(ucgen, yonBul(ucgen)), kn = kenarlar(ucgen, uzun), acik = new Set();
    let ak = 0;
    for (const l of kn.values()) if (l.length % 2) { ak++; l.forEach(i => acik.add(i)); }
    const bozuk = ak > kn.size * (yuzler ? 0.02 : 0) || olcum.hacim <= uzun ** 3 * 1e-9;
    if (bozuk) u.push({ baslik: "Model kapalı değil", metin: "Yüzeylerde açık kenar var; hacim ve fiyat yanlış çıkabilir. Dosyayı katı model olarak yeniden kaydedin.", ucgenler: [...acik] });
    if (!bozuk) {
      const mn = olcum.merkez.map((m, e) => m - olcum.boyut[e] / 2), d = inceDuvar(ucgen, N, olcum.boyut, mn, L.duvar / k);
      if (d.kotu.length) u.push({ baslik: "İnce duvar", metin: `En ince yer yaklaşık ${say(d.enAz * k, 2)} mm. ${surec || "Genel"} için en az ${say(L.duvar)} mm önerilir.`, ucgenler: d.kotu });
    }
    const gruplar = yuzler ? yuzler.map(([a, c]) => Array.from({ length: c - a + 1 }, (_, i) => a + i)) : bozuk ? [] : yuzeyAyir(N, kn, n);
    const dar = [], derin = [];
    for (const g of gruplar) {
      const s = silindir(ucgen, N, g, !yuzler);
      if (!s) continue;
      if (s.cap * k < L.delik * 0.98) dar.push({ g, x: s.cap * k });
      else if (L.derin && s.derinlik / s.cap > L.derin) derin.push({ g, x: s.derinlik / s.cap });
    }
    const yak = yuzler ? "" : " (yaklaşık)";
    if (dar.length) u.push({ baslik: "Küçük delik", metin: `En küçük delik çapı ${say(Math.min(...dar.map(d => d.x)), 2)} mm${yak}. ${surec || "Genel"} için en az ${say(L.delik)} mm önerilir.`, ucgenler: dar.flatMap(d => d.g) });
    if (derin.length) u.push({ baslik: "Derin delik", metin: `Bir deliğin derinliği çapının ${say(Math.max(...derin.map(d => d.x)), 0)} katı${yak}. ${L.derin} katından derini özel takım ister.`, ucgenler: derin.flatMap(d => d.g) });
    return u;
  }
  window.SPDFM = { incele, LIMIT };
})();
