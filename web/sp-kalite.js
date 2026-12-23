// Kalite belgeleri (ölçüm raporu, ilk parça onayı, malzeme sertifikası) ve OSTİM onayı. Portal ve panel ortak: window.SPKAL.
(() => {
  "use strict";
  const S = window.SPO, { esc, ik } = S;
  const TUR = [["olcum", "Ölçüm raporu"], ["ilk_parca", "İlk parça onayı"], ["sertifika", "Malzeme sertifikası"]];
  const DURUM = { bekliyor: ["amber", "Onay bekliyor"], onay: ["yesil", "Onaylandı"], ret: ["kirmizi", "Onaylanmadı"] };

  async function istek(yol, veri) {
    const ayar = { credentials: "same-origin", headers: { Accept: "application/json" } };
    if (veri) {
      ayar.method = "POST";
      ayar.body = veri instanceof FormData ? veri : Object.entries(veri).reduce((f, [k, v]) => (f.append(k, v), f), new FormData());
    }
    const c = await fetch(yol, ayar);
    let j = null; try { j = await c.json(); } catch {}
    if (!c.ok) { const d = j?.detail; throw new Error((typeof d === "string" && d) || d?.mesaj || "İşlem yapılamadı."); }
    return j;
  }
  const hata = h => S.tost({ baslik: "İşlem yapılamadı", metin: h.message, tur: "hata" });

  // Talep formundaki seçimler
  const formHtml = k => `<fieldset class="pt-grup sp-kal-istek"><legend>Kalite istekleri <small class="pt-istege">(isteğe bağlı)</small></legend>
      ${[["olcum", "Ölçüm raporu istiyorum", "Parçalar ölçülür, rapor size gelir."], ["ilk_parca", "İlk parçayı OSTİM onaylasın", "Seri üretim ilk parça onaylanınca başlar."], ["sertifika", "Malzeme sertifikası istiyorum", "Kullanılan malzemenin belgesi verilir."]]
        .map(([v, a, i]) => `<label class="onay"><input type="checkbox" name="kal-${v}"${k?.[v] ? " checked" : ""}><span>${a}<small>${i}</small></span></label>`).join("")}
      <label class="sp-kal-not">Kalite notu<input class="g" name="kal-notu" maxlength="500" autocomplete="off" value="${esc(k?.notu || "")}" placeholder="Örnek: Ø12 delik mutlaka ölçülsün"></label></fieldset>`;
  const formOku = f => { const e = f.elements; return e["kal-olcum"] ? { olcum: e["kal-olcum"].checked, ilk_parca: e["kal-ilk_parca"].checked, sertifika: e["kal-sertifika"].checked, notu: e["kal-notu"].value.trim() } : null; };
  const ozet = k => TUR.filter(([v]) => k?.[v]).map(([, a]) => a).join(", ");

  const belgeAd = b => `<b>${esc(b.tur_ad)}</b>${b.kalem_ad ? ` · ${esc(b.kalem_ad)}` : ""}`;
  const ac = b => `<a class="dug kucuk" href="${esc(b.url)}" target="_blank" rel="noopener">${ik("goz")} Aç</a>`;
  const yukleForm = (d, panel) => `<form class="sp-kal-yukle" data-kal-yukle novalidate>
      ${panel ? `<label>Firma<select class="g" name="davet_id">${d.firmalar.map(f => `<option value="${f.davet_id}">${esc(f.firma_ad)}</option>`).join("")}</select></label>` : ""}
      <label>Belge türü<select class="g" name="tur">${TUR.map(([v, a]) => `<option value="${v}">${a}</option>`).join("")}</select></label>
      ${!panel && d.kalemler?.length > 1 ? `<label>Kalem<select class="g" name="kalem_id"><option value="">Hepsi</option>${d.kalemler.map(k => `<option value="${k.id}">${esc(k.ad)}</option>`).join("")}</select></label>` : ""}
      <label>PDF ya da fotoğraf<input class="g" type="file" name="dosya" accept=".pdf,image/*" required></label>
      <button class="dug" type="submit">${ik("yukle")} Belgeyi yükle</button></form>`;

  // Aynı veri gelince yeniden çizilmez: yazılmakta olan form silinmesin.
  function kart(el, yol, ciz, bag) {
    let son = el.dataset.kal || "";
    const uygula = d => {
      const y = JSON.stringify(d);
      if (y === son && el.firstChild) return;
      son = el.dataset.kal = y;
      const h = ciz(d);
      el.innerHTML = h; el.hidden = !h;
    };
    el._kalUygula = uygula;
    if (!el._kalBag) { el._kalBag = 1; bag(el, d => el._kalUygula(d)); }
    istek(yol).then(uygula, h => { if (!el.firstChild) { el.hidden = false; el.innerHTML = `<p class="kucuk">${esc(h.message)}</p>`; } });
  }

  // ---------- panel ----------
  function panel(el, pid) {
    const kok = `/api/panel/proje/${Number(pid)}`;
    kart(el, `${kok}/kalite`, d => {
      const calisiyor = d.durum === "uretimde";
      const gon = d.gonderimler.map(g => `<li><div class="govde"><b>${esc(S.sayi(g.adet))} ${esc(g.birim)} ${esc(g.kalem_ad)}</b><div class="kucuk">${esc(g.firma_ad)}${g.eksik.length ? ` · Eksik belge: ${esc(g.eksik.join(", "))}` : ""}</div></div>
          ${g.kalite_z ? `<span class="cip yesil">OSTİM onayı: ${esc(g.kalite_veren)}</span>${calisiyor ? `<button class="dug kucuk hayalet" type="button" data-kal-sv="geri" data-id="${g.id}">Geri al</button>` : ""}`
            : calisiyor ? `<button class="dug kucuk ana" type="button" data-kal-sv="onay" data-id="${g.id}"${g.eksik.length ? " disabled" : ""}>${ik("tik")} OSTİM onayı ver</button>` : ""}</li>`).join("");
      const bel = d.belgeler.map(b => `<li><div class="govde">${belgeAd(b)} <span class="cip ${DURUM[b.durum][0]}">${DURUM[b.durum][1]}</span><div class="kucuk">${esc(b.firma_ad)} · ${esc(S.tarihSaat(b.olusturma))}${b.notu ? ` · ${esc(b.notu)}` : ""}${b.neden ? ` · Neden: ${esc(b.neden)}` : ""}</div></div>
          <div class="sp-kal-dug">${ac(b)}${b.durum !== "onay" ? `<button class="dug kucuk ana" type="button" data-kal-b="onay" data-id="${b.id}">Onayla</button>` : `<button class="dug kucuk" type="button" data-kal-b="${b.musteriye_acik ? "kapat" : "ac"}" data-id="${b.id}">${b.musteriye_acik ? "Müşteriden gizle" : "Müşteriye aç"}</button>`}${b.durum !== "ret" ? `<button class="dug kucuk hayalet" type="button" data-kal-b="ret" data-id="${b.id}">Reddet</button>` : ""}</div></li>`).join("");
      return `<label class="anahtar"><input type="checkbox" data-kal-kapi${d.kapi ? " checked" : ""}> Ürün müşteriye OSTİM onayından sonra gitsin</label>
        <p class="kucuk">${d.istenen.length ? `Müşteri şunları istedi: <b>${d.istenen.map(x => esc(x.ad)).join(", ")}</b>.` : "Müşteri belge istemedi."}${d.istek.notu ? ` Notu: ${esc(d.istek.notu)}` : ""}</p>
        <div class="sp-kal-sec" role="group" aria-label="İstenen belgeler">${TUR.map(([v, a]) => `<label class="anahtar"><input type="checkbox" data-kal-ist="${v}"${d.istek[v] ? " checked" : ""}> ${a}</label>`).join("")}</div>
        ${gon ? `<h3 class="sp-p-h3">OSTİM'deki ürünler</h3><ul class="liste">${gon}</ul>` : ""}
        ${bel ? `<h3 class="sp-p-h3">Belgeler</h3><ul class="liste">${bel}</ul><p class="kucuk">Belgede firma adı yazabilir. Müşteri belgeyi ancak sen açarsan görür.</p>` : ""}
        ${d.firmalar.length ? `<details class="sp-p-ac"><summary>Belge ekle</summary>${yukleForm(d, true)}</details>` : ""}`;
    }, (k, uygula) => {
      const gonder = async (yol, veri, dug, yazi) => {
        if (dug) dug.disabled = true;
        try { uygula(await istek(yol, veri)); if (yazi) S.tost({ baslik: yazi, tur: "basari" }); return true; }
        catch (h) { hata(h); return false; } finally { if (dug?.isConnected) dug.disabled = false; }
      };
      k.addEventListener("change", async e => {
        const t = e.target;
        if (t.matches("[data-kal-kapi]")) { if (!await gonder(`${kok}/kalite`, { kapi: t.checked ? 1 : 0 }, t, "Kaydedildi")) t.checked = !t.checked; }
        else if (t.matches("[data-kal-ist]")) {
          const v = { notu: JSON.parse(k.dataset.kal).istek.notu };
          k.querySelectorAll("[data-kal-ist]").forEach(x => { v[x.dataset.kalIst] = x.checked; });
          if (!await gonder(`${kok}/kalite`, { istek_json: JSON.stringify(v) }, t, "Kaydedildi")) t.checked = !t.checked;
        }
      });
      k.addEventListener("click", async e => {
        const sv = e.target.closest("[data-kal-sv]"), b = e.target.closest("[data-kal-b]");
        if (sv) {
          const onay = sv.dataset.kalSv === "onay";
          const n = onay ? await S.onay({ baslik: "OSTİM onayı verilsin mi?", metin: "Ürünü kontrol ettiğini ve müşteriye gidebileceğini kaydeder.", evet: "Onay ver", hayir: "Vazgeç", alan: { etiket: "Not (isteğe bağlı)", en: 500 } }) : true;
          if (n === false) return;
          gonder(`/api/panel/sevkiyat/${sv.dataset.id}/kalite`, { islem: sv.dataset.kalSv, notu: typeof n === "string" ? n : "" }, sv, onay ? "OSTİM onayı verildi" : "Onay geri alındı");
        } else if (b) {
          let neden = "";
          if (b.dataset.kalB === "ret") {
            const n = await S.onay({ baslik: "Belge onaylanmasın mı?", metin: "Firma nedeni görür ve yeni belge yükler.", evet: "Reddet", hayir: "Vazgeç", tehlike: true, alan: { etiket: "Neden", zorunlu: true, enaz: 3, en: 500 } });
            if (n === false || n === true) return;
            neden = n;
          }
          gonder(`/api/panel/kalite-belge/${b.dataset.id}`, { islem: b.dataset.kalB, neden }, b, "Kaydedildi");
        }
      });
      k.addEventListener("submit", e => yukle(e, `${kok}/kalite-belge`, uygula));
    });
  }
  async function yukle(e, yol, uygula) {
    const f = e.target.closest("[data-kal-yukle]");
    if (!f) return;
    e.preventDefault();
    if (!f.elements.dosya.files.length) { f.elements.dosya.focus(); S.tost({ baslik: "Dosya seçin", tur: "uyari" }); return; }
    const d = f.querySelector("[type=submit]"); d.disabled = true;
    try { uygula(await istek(yol, new FormData(f))); S.tost({ baslik: "Belge yüklendi", tur: "basari" }); }
    catch (h) { hata(h); } finally { if (d.isConnected) d.disabled = false; }
  }

  // ---------- portal ----------
  function musteri(el, pid) {
    if (!el) return;
    kart(el, `/api/portal/talep/${Number(pid)}/kalite`, d => {
      if (!d.istenen.length && !d.belgeler.length) return "";
      return `<h2>Kalite</h2>${d.istenen.length ? `<p class="kucuk">İstediğiniz belgeler: ${d.istenen.map(x => esc(x.ad)).join(", ")}</p>` : ""}
        ${d.kapi ? `<p class="pt-not">${ik("kalkan")}<span>Ürün size OSTİM onayından sonra gönderilir.</span></p>` : ""}
        ${d.belgeler.length ? `<ul class="liste">${d.belgeler.map(b => `<li><div class="govde">${belgeAd(b)}<div class="kucuk">OSTİM onayladı · ${esc(S.tarih(b.karar_z))}</div></div>${ac(b)}</li>`).join("")}</ul>` : ""}`;
    }, () => {});
  }
  function firma(el, did) {
    if (!el) return;
    const yol = `/api/portal/davet/${Number(did)}/kalite`;
    kart(el, yol, d => {
      if (!d.istenen.length && !d.belgeler.length && !d.yuklenebilir) return "";
      return `<h2>Kalite belgeleri</h2>${d.istenen.length ? `<p>Bu işte istenen: <b>${d.istenen.map(x => esc(x.ad)).join(", ")}</b>${d.istek.notu ? `. ${esc(d.istek.notu)}` : ""}</p>` : '<p class="kucuk">Bu işte belge istenmedi. İsterseniz yine de ekleyebilirsiniz.</p>'}
        ${d.istek.ilk_parca ? `<p class="pt-not">${ik("bilgi")}<span>Önce tek parça yapın, fotoğrafını ya da ölçüsünü yükleyin. OSTİM onaylayınca seri üretime geçin.</span></p>` : ""}
        ${d.belgeler.length ? `<ul class="liste">${d.belgeler.map(b => `<li><div class="govde">${belgeAd(b)} <span class="cip ${DURUM[b.durum][0]}">${DURUM[b.durum][1]}</span>${b.neden ? `<div class="kucuk">OSTİM'in notu: ${esc(b.neden)}</div>` : ""}</div>${ac(b)}</li>`).join("")}</ul>` : ""}
        ${d.yuklenebilir ? yukleForm(d, false) : ""}`;
    }, (k, uygula) => k.addEventListener("submit", e => yukle(e, yol, uygula)));
  }
  window.SPKAL = { formHtml, formOku, ozet, panel, musteri, firma };
})();
