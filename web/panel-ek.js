/* OSTİM paneli: sipariş ekleri (window.SPEK). Ödemeler, firma karnesi, aylık rapor sayfaları; proje özetinde ödeme kartı
   ve müşteri şifre sıfırlama. panel.js'ten önce yüklenir; panel.js küresellerine (api, post, tost, esc, ik, GORUNUM, BEN,
   bosDurum, isk) yalnız çağrı anında erişir. Ödemeler elle işlenir; gerçek ödeme altyapısı yoktur. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const tl = (n, pb = "TRY") => (pb === "TRY" ? "₺" : pb === "EUR" ? "€" : "$") + Number(n || 0).toLocaleString("tr-TR", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  const bugun = () => new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  const kutu = (ad, v, ton = "") => `<div class="ek-kutu ${ton}"><small>${esc(ad)}</small><b>${v}</b></div>`;

  // ---------------- proje özetinde ödeme kartı ----------------
  const BD = { bekliyor: ["amber", "Onay bekliyor"], onay: ["yesil", "Onaylandı"], ret: ["kirmizi", "Reddedildi"] };
  const bildirim = o => !o.bildirimler?.length ? "" : `<h3 class="sp-p-h3" style="margin:12px 0 4px">Müşterinin ödeme bildirimleri</h3><ul class="liste">${o.bildirimler.map(b => `<li style="align-items:flex-start"><div class="govde"><b>${tl(b.tutar, o.para_birimi)}</b> <span class="cip ${BD[b.durum][0]}">${BD[b.durum][1]}</span>
      <div class="kucuk">${esc(b.tarih)} · ${esc(b.bildiren)}${b.aciklama ? " · " + esc(b.aciklama) : ""}${b.neden ? ` · Neden: ${esc(b.neden)}` : ""}</div>
      <div class="c-eylem" style="margin-top:6px">${b.dekont ? `<a class="dug kucuk" href="/api/panel/dekont/${b.id}" target="_blank" rel="noopener">${ik("belge")} Dekont</a>` : '<span class="kucuk">Dekont eklenmedi</span>'}
      ${b.durum === "bekliyor" ? `<button class="dug kucuk ana" type="button" data-ek-bd="onay" data-id="${b.id}">Para geldi, onayla</button><button class="dug kucuk hayalet" type="button" data-ek-bd="ret" data-id="${b.id}">Reddet</button>` : ""}</div></div></li>`).join("")}</ul>`;
  async function odemeKart(el) {
    if (!el) return;
    const pid = el.dataset.ekOdeme;
    const ciz = o => {
      const pb = o.para_birimi;
      const firmaSec = o.firmalar.map(f => `<option value="${f.davet_id}">${esc(f.firma_ad)}</option>`).join("");
      el.innerHTML = `<div class="kart-bas"><h2 class="sp-p-h2">Ödemeler</h2><span class="kucuk">Elle işlenir</span></div>
        <div class="ek-kutular">${kutu("Müşteriden alınacak", tl(o.musteri.alinacak, pb))}${kutu("Alınan", tl(o.musteri.alinan, pb), "yesil")}${kutu("Müşteri borcu", tl(o.musteri.kalan, pb), o.musteri.kalan > 0 ? "amber" : "")}
          ${kutu("Firmalara düşen", tl(o.firma_borc, pb))}${kutu("Firmalara ödenen", tl(o.firma_odenen, pb), "yesil")}${kutu("Firmalara borç", tl(o.firma_kalan, pb), o.firma_kalan > 0 ? "amber" : "")}
          ${kutu("OSTİM payı", tl(o.ostim_pay, pb), "koyu")}${kutu("Kasada (alınan − ödenen)", tl(o.kasada, pb))}</div>
        ${o.firmalar.length ? `<ul class="liste ek-firma">${o.firmalar.map(f => `<li><div class="govde"><b>${esc(f.firma_ad)}</b><div class="kucuk">Hak ediş ${tl(f.borc, pb)} · ödenen ${tl(f.odenen, pb)}</div></div><span class="cip ${f.kalan > 0.009 ? "amber" : "yesil"}">${f.kalan > 0.009 ? `${tl(f.kalan, pb)} kaldı` : "Ödendi"}</span></li>`).join("")}</ul>` : ""}
        ${bildirim(o)}
        ${o.satirlar.length ? `<details class="ek-gecmis"><summary>Ödeme kayıtları (${o.satirlar.length})</summary><ul class="liste">${o.satirlar.map(s => `<li><div class="govde"><b>${s.tur === "musteri" ? "Müşteriden alındı" : `${esc(s.firma_ad)} firmasına ödendi`}: ${tl(s.tutar, pb)}</b><div class="kucuk">${esc(s.tarih)}${s.aciklama ? " · " + esc(s.aciklama) : ""} · ${esc(s.kaydeden)}</div></div><button class="dug kucuk hayalet" data-ek-odeme-sil="${s.id}" aria-label="Ödeme kaydını sil">Sil</button></li>`).join("")}</ul></details>` : ""}
        ${o.onayli ? `<form class="ek-form" data-ek-odeme-form>
          <select class="g" name="tur" aria-label="Ödeme türü"><option value="musteri">Müşteriden alındı</option>${firmaSec ? '<option value="firma">Firmaya ödendi</option>' : ""}</select>
          <select class="g" name="davet_id" aria-label="Firma" hidden>${firmaSec}</select>
          <input class="g" name="tutar" inputmode="decimal" placeholder="Tutar" required aria-label="Tutar">
          <input class="g" name="tarih" type="date" value="${bugun()}" aria-label="Tarih">
          <input class="g" name="aciklama" placeholder="Açıklama (havale, fatura no…)" maxlength="300" aria-label="Açıklama">
          <button class="dug ana kucuk" type="submit">Ödemeyi kaydet</button></form>` : '<p class="kucuk">Müşteri teklifi onaylayınca ödeme kaydı açılır.</p>'}`;
      const f = $("[data-ek-odeme-form]", el);
      f?.addEventListener("input",()=>{ f.dataset.degisti="1"; });
      if (f) {
        f.tur.onchange = () => { f.davet_id.hidden = f.tur.value !== "firma"; };
        f.onsubmit = async e => {
          e.preventDefault();
          const b = f.querySelector("button"); b.disabled = true;
          try { ciz(await post(`/api/panel/proje/${pid}/odeme`, new FormData(f))); tost("Ödeme kaydedildi."); }
          catch (x) { tost(x.message, true); b.disabled = false; }
        };
      }
    };
    el.innerHTML = isk(3);
    el.onclick = async e => {
      const bd = e.target.closest("[data-ek-bd]");
      if (bd) {
        const karar = bd.dataset.ekBd, neden = karar === "ret" ? prompt("Müşteriye gösterilecek neden:", "Hesapta bu tutar görünmüyor.") : "";
        if (neden === null || (karar === "onay" && !confirm("Para hesaba geçti mi? Onaylayınca alınan ödeme olarak yazılır."))) return;
        bd.disabled = true;
        try { ciz(await post(`/api/panel/odeme-bildirim/${bd.dataset.id}`, { karar, neden: neden.trim() })); tost(karar === "onay" ? "Ödeme onaylandı." : "Bildirim reddedildi, müşteriye haber verildi."); }
        catch (x) { tost(x.message, true); bd.disabled = false; }
        return;
      }
      const b = e.target.closest("[data-ek-odeme-sil]");
      if (!b || !confirm("Bu ödeme kaydı silinsin mi?")) return;
      try { ciz(await post(`/api/panel/odeme/${b.dataset.ekOdemeSil}/sil`)); } catch (x) { tost(x.message, true); }
    };
    try { ciz(await api(`/api/panel/proje/${pid}/odeme`)); } catch (x) { el.innerHTML = `<p class="kucuk">${esc(x.message)}</p>`; }
  }

  // ---------------- müşteri şifre sıfırlama ----------------
  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-ek-sifirla]");
    if (!b) return;
    if (!confirm("Müşteriye geçici şifre üretilsin mi? Açık oturumları kapanır, ilk girişte şifresini değiştirmesi istenir.")) return;
    b.disabled = true;
    try {
      const r = await post(`/api/panel/musteri/${b.dataset.ekSifirla}/sifirla`);
      b.outerHTML = `<div class="uyari amber"><div><b>Geçici şifre: <code>${esc(r.gecici_sifre)}</code></b><br>Müşteriye (${esc(r.eposta)}) telefonla ya da mesajla iletin. Bu şifre bir daha gösterilmez.</div></div>`;
    } catch (x) { tost(x.message, true); b.disabled = false; }
  });

  // ---------------- sayfa: ödemeler ----------------
  async function odemeler(sec) {
    sec.innerHTML = `<div class="bas"><div><h1>Ödemeler</h1><p>Onaylanan işlerde müşteriden alınacak, firmalara ödenecek ve OSTİM'e kalan. Müşteri havaleyi bildirince projenin Ödemeler sekmesinden onaylanır; ödemeler oradan elle de işlenir.</p></div></div><div id="ek-o">${isk(5)}</div>`;
    const d = await api("/api/panel/odemeler");
    const t = d.toplam;
    $("#ek-o", sec).innerHTML = `<div class="ek-kutular">${kutu("Müşterilerden alınacak", tl(t.alinacak))}${kutu("Alınan", tl(t.alinan), "yesil")}${kutu("Müşteri borcu", tl(t.alinacak - t.alinan), "amber")}
        ${kutu("Firmalara düşen", tl(t.firma_borc))}${kutu("Firmalara ödenen", tl(t.firma_odenen), "yesil")}${kutu("Firmalara borç", tl(t.firma_borc - t.firma_odenen), "amber")}${kutu("OSTİM payı", tl(t.ostim_pay), "koyu")}${kutu("Kasada", tl(t.kasada))}</div>
      <div class="kart">${d.projeler.length ? `<div class="tablo-kap"><table class="tablo"><thead><tr><th>Proje</th><th>Müşteri ödedi mi</th><th>Firmalara ödendi mi</th><th>OSTİM payı</th></tr></thead><tbody>
        ${d.projeler.map(o => `<tr class="tik" data-git="projeler?id=${o.proje_id}&amp;s=odeme"><td><b>${esc(o.kod || "")}</b><div class="kucuk">${esc(o.baslik)}</div>${o.bekleyen_bildirim ? `<span class="cip kirmizi">${o.bekleyen_bildirim} ödeme bildirimi onay bekliyor</span>` : ""}</td>
          <td>${o.musteri.kalan > 0.009 ? `<span class="cip amber">${tl(o.musteri.kalan, o.para_birimi)} bekliyor</span>` : '<span class="cip yesil">Ödedi</span>'}<div class="kucuk">${tl(o.musteri.alinan, o.para_birimi)} / ${tl(o.musteri.alinacak, o.para_birimi)}</div></td>
          <td>${o.firma_kalan > 0.009 ? `<span class="cip amber">${tl(o.firma_kalan, o.para_birimi)} borç</span>` : '<span class="cip yesil">Ödendi</span>'}<div class="kucuk">${tl(o.firma_odenen, o.para_birimi)} / ${tl(o.firma_borc, o.para_birimi)}</div></td>
          <td><b>${tl(o.ostim_pay, o.para_birimi)}</b></td></tr>`).join("")}</tbody></table></div>` : bosDurum("Onaylanan iş yok.", "Müşteri teklifi onaylayınca burada görünür.")}</div>`;
  }

  // ---------------- sayfa: firma karnesi ----------------
  const NOT = { iyi: ["yesil", "İyi"], orta: ["amber", "Orta"], zayif: ["kirmizi", "Zayıf"], yeni: ["", "Yeterli veri yok"] };
  async function karne(sec) {
    sec.innerHTML = `<div class="bas"><div><h1>Firma karnesi</h1><p>Teslim sözüne uyan, geciken, sorunlu ürün çıkan ve müşteri puanı alan firmalar. Firma önerisi bu karneyi de hesaba katar: zayıf karnede puan düşer, iyi karnede artar.</p></div></div><div class="kart" id="ek-k">${isk(5)}</div>`;
    const d = await api("/api/panel/firma-karne");
    $("#ek-k", sec).innerHTML = d.firmalar.length ? `<div class="tablo-kap"><table class="tablo"><thead><tr><th>Firma</th><th>Karne</th><th>İş</th><th>Zamanında</th><th>Geciken</th><th>Sorunlu ürün</th><th>Devir</th><th>Müşteri puanı</th></tr></thead><tbody>
      ${d.firmalar.map(f => { const n = NOT[f.not] || NOT.yeni; return `<tr class="tik" data-firma="${esc(f.anahtar)}"><td><b>${esc(f.ad)}</b><div class="kucuk">${esc(f.ozet)}</div></td><td><span class="cip ${n[0]}">${n[1]}</span></td>
        <td>${f.is}</td><td>${f.zamaninda}</td><td>${f.geciken ? `<b>${f.geciken}</b> <span class="kucuk">(${f.gecikme_gun} gün)</span>` : 0}</td>
        <td>${f.sorun_adet ? `<b>${Number(f.sorun_adet).toLocaleString("tr-TR")}</b>${f.sorun_oran != null ? ` <span class="kucuk">(%${(f.sorun_oran * 100).toLocaleString("tr-TR", { maximumFractionDigits: 1 })})</span>` : ""}` : 0}</td>
        <td>${f.devir}</td><td>${f.puan != null ? `${f.puan}/5 <span class="kucuk">(${f.puan_say})</span>` : "–"}</td></tr>`; }).join("")}</tbody></table></div>` : bosDurum("Henüz iş alan firma yok.");
  }

  // ---------------- sayfa: aylık rapor ----------------
  async function rapor(sec, p) {
    const ay = /^\d{4}-\d{2}$/.test(p.ay || "") ? p.ay : bugun().slice(0, 7);
    sec.innerHTML = `<div class="bas"><div><h1>Aylık rapor</h1><p>Ayın işleri, parası ve gecikmeleri. Excel ya da PDF olarak indirilebilir.</p></div>
      <div class="bas-dug"><input class="g" type="month" id="ek-ay" value="${ay}" aria-label="Ay">
        <a class="dug" id="ek-csv" href="/api/panel/rapor/ay?bicim=csv&ay=${ay}">${ik("belge")} Excel</a><a class="dug" id="ek-pdf" href="/api/panel/rapor/ay?bicim=pdf&ay=${ay}">${ik("pdf")} PDF</a></div></div><div id="ek-r">${isk(5)}</div>`;
    $("#ek-ay", sec).onchange = e => { location.hash = "rapor?ay=" + e.target.value; };
    const r = await api("/api/panel/rapor/ay?ay=" + ay);
    $("#ek-r", sec).innerHTML = `<div class="ek-kutular">${kutu("Gelen talep", r.gelen_talep)}${kutu("Onaylanan iş", r.onaylanan)}${kutu("Tamamlanan iş", r.tamamlanan)}
        ${kutu("Ciro", tl(r.ciro), "koyu")}${kutu("Firmalara düşen", tl(r.firma_maliyet))}${kutu("OSTİM payı", tl(r.ostim_pay), "yesil")}
        ${kutu("Müşteriden tahsilat", tl(r.tahsilat))}${kutu("Firmalara ödenen", tl(r.firmalara_odenen))}
        ${kutu("Gönderim", r.gonderim)}${kutu("Geciken teslim", r.geciken_teslim, r.geciken_teslim ? "amber" : "")}${kutu("Teslim sorunu", r.sorun, r.sorun ? "kirmizi" : "")}</div>
      <div class="kart"><div class="kart-bas"><h2>Onaylanan işler</h2></div>${r.onaylanan_isler.length ? `<ul class="liste">${r.onaylanan_isler.map(x => `<li><div class="govde"><b>${esc(x.kod || "")}</b> ${esc(x.baslik)}</div><b>${tl(x.tutar, x.para_birimi)}</b></li>`).join("")}</ul>` : bosDurum("Bu ay onaylanan iş yok.")}</div>`;
  }

  window.SPEK = { odemeKart, odemeler, karne, rapor };
})();
