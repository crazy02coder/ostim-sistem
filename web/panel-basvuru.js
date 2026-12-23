/* OSTİM paneli: firma başvuruları sayfası (window.SPBAS). panel.js küresellerine yalnız çağrı anında erişir. */
(() => {
  "use strict";
  const DURUM = { bekliyor: ["amber", "Bekliyor"], onay: ["yesil", "Onaylandı"], ret: ["kirmizi", "Onaylanmadı"] };
  const satir = (ad, v) => (v ? `<dt>${ad}</dt><dd>${v}</dd>` : "");
  function kart(b) {
    const t = DURUM[b.durum], r = b.rehber;
    const eylem = b.durum !== "bekliyor" ? "" : !BEN?.admin ? '<p class="kucuk">Kararı yönetici verir.</p>'
      : b.hesap ? `<div class="uyari amber"><div>Bu firmanın zaten portal hesabı var: <b>${esc(b.hesap)}</b>. Şifresini unuttuysa firma rehberinden yenile.</div></div><button class="dug hayalet" type="button" data-bas-ret="${b.id}">Başvuruyu kapat</button>`
        : `<form class="bas-onay" data-bas-onay="${b.id}" novalidate><label class="alan-g">Kullanıcı adı<input class="g" name="kullanici_adi" value="${esc(b.kullanici_oner)}" maxlength="32" autocomplete="off" spellcheck="false"></label>
          <button class="dug ana" type="submit">${ik("tik")} Onayla ve hesap aç</button><button class="dug hayalet" type="button" data-bas-ret="${b.id}">Reddet</button></form>`;
    return `<article class="kart bas-kart" data-bas="${b.id}"><div class="kart-bas"><h2>${esc(b.unvan)}</h2><span class="cip ${t[0]}">${t[1]}</span></div>
      <dl class="m-bilgi">${satir("Yetkili", esc(b.ad))}${satir("Telefon", `<a href="tel:${esc(b.telefon.replace(/[^\d+]/g, ""))}">${esc(b.telefon)}</a>`)}${satir("E-posta", `<a href="mailto:${esc(b.eposta)}">${esc(b.eposta)}</a>`)}
        ${satir("Vergi no", esc(b.vergi_no))}${satir("Web", b.web ? `<a href="${esc(b.web)}" target="_blank" rel="noopener noreferrer">${esc(b.web)}</a>` : "")}${satir("Adres", esc(b.adres))}${satir("OSTİM'de mi", b.ostimde ? "Evet, kendisi böyle yazdı" : "Hayır")}
        ${satir("Ürünler", esc(b.urunler))}${satir("Makineler", esc(b.makineler))}${satir("Malzemeler", esc(b.malzemeler))}${satir("Belgeler", esc(b.sertifikalar))}${satir("Not", esc(b.notu))}
        ${satir("Rehberde", r ? `<button type="button" class="sp-p-link" data-firma="${esc(r.anahtar)}">${esc(r.ad)}</button>${r.telefon ? ` · rehberdeki telefon: ${esc(r.telefon)}` : ""}` : "Yok, onaylanınca eklenir")}
        ${satir("Başvuru", esc(SPO.tarihSaat(b.olusturma)))}${b.karar_z ? satir("Karar", `${esc(b.karar_veren)}, ${esc(SPO.tarihSaat(b.karar_z))}${b.neden ? ` · ${esc(b.neden)}` : ""}`) : ""}</dl>${eylem}</article>`;
  }
  async function sayfa(sec) {
    sec.innerHTML = `<div class="bas"><div><h1>Firma başvuruları</h1><p>Portaldan gelen başvurular. Onaylamadan önce rehberdeki telefondan arayıp başvuranın o firmadan olduğunu doğrula.</p></div></div><div data-bas-l>${isk(5)}</div>`;
    const el = sec.querySelector("[data-bas-l]");
    const yukle = async () => {
      const d = await api("/api/panel/basvurular"), bek = d.basvurular.filter(b => b.durum === "bekliyor"), eski = d.basvurular.filter(b => b.durum !== "bekliyor");
      el.innerHTML = `${bek.length ? bek.map(kart).join("") : `<div class="kart">${bosDurum("Bekleyen başvuru yok.", "Firmalar portalın giriş sayfasındaki “Firma başvurusu” bağlantısından başvurur.")}</div>`}
        ${eski.length ? `<details class="bas-eski"><summary>Sonuçlanan başvurular (${eski.length})</summary>${eski.map(kart).join("")}</details>` : ""}`;
    };
    el.addEventListener("submit", async e => {
      const f = e.target.closest("[data-bas-onay]");
      if (!f) return;
      e.preventDefault();
      if (!confirm("Bu firmaya portal hesabı açılsın mı?")) return;
      const b = f.querySelector("[type=submit]"); b.disabled = true;
      try {
        const r = await post(`/api/panel/basvuru/${f.dataset.basOnay}/onay`, { kullanici_adi: f.elements.kullanici_adi.value.trim() });
        f.outerHTML = `<div class="uyari yesil" data-dil-yok><div><b>Hesap açıldı.</b><br>Kullanıcı adı: <code>${esc(r.kullanici_adi)}</code><br>İlk şifre: <code>${esc(r.gecici_sifre)}</code><br>Şifreyi firmaya telefonla ilet (${esc(r.telefon)}). Bir daha gösterilmez.</div></div>`;
        tost("Hesap açıldı.");
      } catch (x) { tost(x.message, true); b.disabled = false; }
    });
    el.addEventListener("click", async e => {
      const b = e.target.closest("[data-bas-ret]");
      if (!b) return;
      const neden = prompt("Firmaya e-postayla gidecek neden:", "");
      if (neden === null) return;
      b.disabled = true;
      try { await post(`/api/panel/basvuru/${b.dataset.basRet}/ret`, { neden: neden.trim() }); tost("Başvuru kapatıldı."); await yukle(); }
      catch (x) { tost(x.message, true); b.disabled = false; }
    });
    await yukle();
  }
  window.SPBAS = { sayfa };
})();
