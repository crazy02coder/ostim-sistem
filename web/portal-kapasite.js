/* OSTİM sipariş portalı: firmanın "Kapasitem" ekranı ve doluluk şeritleri. portal.js, yardımcı torbasıyla (P) bir kez kurar. */
(() => {
  "use strict";

  window.PT_KAPASITE = P => {
    const { $, $$, S, esc, AZ, ik, api, alan, alanHata, formHata, hatalariTemizle, ilkHata, formIsle, bugun, tarihMi, sayiOku, sayiYaz, baslikHtml, yuklemeHata, sayfaHazir } = P;
    const IKON = { dolu: "uyari", doluyor: "gosterge", bos: "tik" };
    const HUCRE = new Map();   // "satır:ay" -> son çizilen doluluk; hücre yeniden çizilince oradan akar
    const tonu = d => (IKON[d] ? d : "bos");
    const ayni = (a, b) => String(a ?? "").trim().toLocaleLowerCase("tr") === String(b ?? "").trim().toLocaleLowerCase("tr");
    const miktarYaz = n => (sayiOku(S.sayi(n)) === Number(n) ? S.sayi(n) : sayiYaz(n));
    const yuzde = o => `%${S.sayi(Math.round((Number(o) || 0) * 100))}`;
    const gunYaz = iso => (!tarihMi(iso) ? "" : iso <= bugun() ? "bugün" : S.tarih(iso));

    // ---------------- öteki ekranlardaki şeritler ----------------
    const seritHtml = (ton, baslik, metin, ic = "", sag = "") => `<div class="pt-k-serit ${ton}"><span class="pt-k-serit-ikon">${ik(IKON[ton])}</span><div class="pt-k-serit-yazi"><b>${esc(baslik)}</b>${metin ? `<p>${esc(metin)}</p>` : ""}${ic}</div>${sag ? `<div class="pt-k-serit-sag">${sag}</div>` : ""}</div>`;

    function uyariHtml(ozet) {
      if (!ozet || (ozet.durum !== "dolu" && ozet.durum !== "doluyor")) return "";
      return seritHtml(ozet.durum, ozet.baslik, ozet.metin, "", '<a class="dug" href="#kapasite">Kapasitem</a>');
    }
    /* Bu iş kapasiteye sığıyor mu. İsteğe bağlı: ad(kalem_id) -> kalem adı, eylem -> şeridin sağına konacak hazır html. */
    function uyumHtml(uyum, { ad = null, eylem = "" } = {}) {
      if (!uyum) return "";
      const l = uyum.kalemler || [];
      const liste = l.length > 1 && l.some(k => k.sigar === false) ? `<ul class="pt-k-uyum">${l.map(k => {
        const yok = k.sigar === false, isim = ad?.(k.kalem_id) || "";
        const metin = yok ? `${isim ? `${k.hat} ` : ""}${yuzde(k.oran)} dolu, ${k.erken_bit ? `en erken ${S.tarih(k.erken_bit)} biter` : "önünüzdeki bir yıla sığmıyor"}` : "sığıyor";
        return `<li class="${yok ? "sigmaz" : "sigar"}">${ik(yok ? "uyari" : "tik")}<span><b>${esc(isim || k.hat)}</b>: ${esc(metin)}</span></li>`;
      }).join("")}</ul>` : "";
      return seritHtml(tonu(uyum.durum), uyum.baslik, uyum.metin, liste, eylem);
    }

    // ---------------- Kapasitem ----------------
    function kapasiteEkrani(e) {
      e.kap.innerHTML = baslikHtml("Kapasitem", "Ayda ne kadar üretebildiğinizi yazın; hangi ay dolu olduğunuzu ve yeni işe en erken ne zaman başlayabileceğinizi görün.") + `<div data-b="govde">${S.iskelet(5)}</div>`;
      sayfaHazir(e, "Kapasitem");
      let D = null, imza = "", formImza = "", kirli = false, degisim = 0, satirNo = 0, istekNo = 0, sonNo = 0, tamamZam = null;
      const baglanan = new Set();
      const b = n => $(`[data-b="${n}"]`, e.kap), form = () => $(".pt-k-form", e.kap), satirlar = () => $$(".pt-k-satir", e.kap);
      const hatlar = () => D.hatlar || [];
      const bagsiz = i => (i.hat_id === null || i.hat_id === undefined) && !i.elle;
      const formImzaAl = d => JSON.stringify([(d.hatlar || []).map(h => [h.id, h.alan, h.birim, h.aylik]), d.dolu_bitis || "", d.dolu_not || ""]);
      const yaz = (yer, html) => { if (yer._html === html) return false; yer._html = html; yer.innerHTML = html; return true; };
      const kaydir = (el, yer) => el?.scrollIntoView({ block: yer, behavior: AZ.matches ? "auto" : "smooth" });

      // ---- üst plaka; hiç bilgi girilmemişse neden girileceği ----
      function tanitimHtml() {
        const n = (D.isler || []).length;
        return `<section class="kart pt-k-tanitim" aria-labelledby="pt-k-ozet-b">
          <span class="pt-k-plaka-ikon">${ik("gosterge")}</span>
          <div>
            <h2 id="pt-k-ozet-b">Kapasitenizi yazın, doluluğunuzu biz hesaplayalım</h2>
            <ul>
              <li>${ik("tik")}<span>Onaylanan işleriniz kapasitenizden kendiliğinden düşülür.</span></li>
              <li>${ik("tik")}<span>Ayınız dolunca sizi uyarırız, yeni iş için en erken boş gününüzü gösteririz.</span></li>
              <li>${ik("tik")}<span>Gelen bir işin kapasitenize sığıp sığmadığını cevap vermeden önce görürsünüz.</span></li>
            </ul>
            ${n ? `<p>Şu an üretimde ${n} işiniz var. Kapasitenizi kaydedince doluluğunuz hemen hesaplanır.</p>` : ""}
            <p class="pt-k-ornek">Örnek satır: <b>CNC işleme, adet, ayda 8.000</b></p>
          </div>
        </section>`;
      }
      function ozetCiz() {
        const o = D.ozet;
        if (!o) { yaz(b("ozet"), tanitimHtml()); return; }
        const ton = tonu(o.durum);
        yaz(b("ozet"), `<section class="pt-k-plaka ${ton}" aria-labelledby="pt-k-ozet-b"><span class="pt-k-plaka-ikon">${ik(IKON[ton])}</span><div><h2 id="pt-k-ozet-b">${esc(o.baslik)}</h2>${o.metin ? `<p>${esc(o.metin)}</p>` : ""}${ton === "dolu" ? "<p>Gelen projelere “Şu tarihten sonra” diye cevap verebilirsiniz.</p>" : ""}</div></section>`);
      }

      // ---- satır düzenleyici ----
      function satirHtml(h = {}) {
        const k = ++satirNo, birimler = [...new Set([...(D.birimler || []), h.birim].filter(Boolean))];
        return `<div class="pt-k-satir" role="group" data-k="${k}" data-id="${esc(h.id || "")}">
          ${alan({ ad: `s${k}-alan`, etiket: "Üretim alanı", deger: h.alan || "", oz: 'list="pt-k-alanlar" autocomplete="off" maxlength="60"', sinif: "pt-k-s-alan" })}
          ${alan({ ad: `s${k}-aylik`, etiket: "Aylık miktar", deger: h.aylik ? miktarYaz(h.aylik) : "", oz: 'inputmode="decimal" autocomplete="off" maxlength="16"' })}
          ${alan({ ad: `s${k}-birim`, etiket: "Birim", secenekler: birimler.map(x => [x, x]), deger: h.birim || "" })}
          <button type="button" class="sp-ikon-dug pt-k-sil" data-sil title="Satırı sil">${ik("cop")}</button>
        </div>`;
      }
      function formCiz() {
        const l = hatlar(), dolu = tarihMi(D.dolu_bitis);
        satirNo = 0;
        form().innerHTML = `<div class="kart-bas"><h2 id="pt-k-form-b">Aylık kapasiteniz</h2><span class="kucuk" data-b="giren"></span></div>
          <p class="kart-alt">Her üretim alanı için normal bir ayda en çok ne kadar üretebildiğinizi yazın.</p>
          <div class="uyari amber pt-k-fark" data-b="fark" role="status" hidden>${ik("bilgi")}<div><b>Bu bilgiler başka bir yerden değiştirildi</b><p>Kaydederseniz sizin yazdıklarınız geçerli olur.</p><button type="button" class="dug" data-guncel>Güncel bilgileri göster</button></div></div>
          <div class="pt-k-satirlar">${(l.length ? l : [{}]).map(h => satirHtml(h)).join("")}</div>
          <button type="button" class="dug pt-k-ekle" data-ekle>${ik("arti")}Satır ekle</button>
          <datalist id="pt-k-alanlar">${(D.alanlar || []).map(x => `<option value="${esc(x)}"></option>`).join("")}</datalist>
          <div class="pt-k-dolu">
            <label class="anahtar pt-k-anahtar"><input type="checkbox" role="switch" name="dolu" aria-describedby="pt-k-dolu-i"${dolu ? " checked" : ""}><span>Şu tarihe kadar doluyum</span></label>
            <p class="kucuk" id="pt-k-dolu-i">Bu tarihe kadar yeni iş almadığınızı OSTİM görür.</p>
            <div class="pt-iki pt-k-dolu-alan"${dolu ? "" : " hidden"}>
              ${alan({ ad: "dolu_bitis", etiket: "Hangi tarihe kadar?", tur: "date", deger: dolu ? D.dolu_bitis : "", oz: `min="${bugun()}"` })}
              ${alan({ ad: "dolu_not", etiket: "Not", istege: true, deger: D.dolu_not || "", oz: 'maxlength="200" autocomplete="off"' })}
            </div>
          </div>
          <p class="pt-form-hata" role="alert" data-form-hata></p>
          <div class="pt-form-dug"><span class="kucuk pt-k-kirli" data-b="kirli">Doluluk, kaydettiğinizde güncellenir.</span><button type="submit" class="dug ana" data-bekle="Kaydediliyor…">Kaydet</button></div>`;
        kirli = false;
        formImza = formImzaAl(D);
        sirala();
      }
      function sirala() {
        satirlar().forEach((s, i) => {
          s.setAttribute("aria-label", `${i + 1}. satır`);
          $("[data-sil]", s).setAttribute("aria-label", `${i + 1}. satırı sil`);
        });
      }
      function isaretle(acik = true) {
        kirli = acik;
        if (acik) degisim++;
        b("kirli").classList.toggle("acik", acik);
      }
      const deger = (s, ad) => ($(`[name$="-${ad}"]`, s)?.value || "").trim().replace(/\s+/g, " ");
      const bosMu = s => !deger(s, "alan") && !deger(s, "aylik");
      function satirEkle(birim = "") {
        let s = birim ? satirlar().find(bosMu) : null;
        if (s) $('[name$="-birim"]', s).value = birim;
        if (!s || deger(s, "birim") !== birim) {
          $(".pt-k-satirlar", e.kap).insertAdjacentHTML("beforeend", satirHtml({ birim }));
          s = satirlar().at(-1);
        }
        isaretle();
        sirala();
        kaydir(s, "center");
        $("input", s).focus({ preventScroll: true });
      }
      function satirSil(d) {
        const s = d.closest(".pt-k-satir"), i = satirlar().indexOf(s);
        s.remove();
        isaretle();
        sirala();
        const komsu = satirlar()[i] || satirlar()[i - 1];
        (komsu ? $("[data-sil]", komsu) : $("[data-ekle]", e.kap)).focus();
      }
      function oku(f) {
        const dolular = satirlar().filter(s => !bosMu(s)), gorulen = [];
        const yeni = dolular.map(s => {
          const k = s.dataset.k, ad = deger(s, "alan"), birim = deger(s, "birim"), ham = deger(s, "aylik"), aylik = sayiOku(ham);
          if (ad.length < 2 || ad.length > 60) alanHata(f, `s${k}-alan`, ad ? "2–60 harfle yazın." : "Ne ürettiğinizi yazın.");
          else if (gorulen.some(x => ayni(x.ad, ad) && x.birim === birim)) alanHata(f, `s${k}-alan`, "Bu alan aynı birimle yukarıda var.");
          if (!(aylik > 0 && aylik <= 1e9)) alanHata(f, `s${k}-aylik`, ham ? "Geçerli bir miktar yazın. Örnek: 8.000" : "Aylık miktarı yazın.");
          gorulen.push({ ad, birim });
          return { ...(s.dataset.id ? { id: Number(s.dataset.id) } : {}), alan: ad, birim, aylik };
        });
        const acik = f.elements.dolu.checked, bitis = acik ? f.elements.dolu_bitis.value : "", notu = acik ? f.elements.dolu_not.value.trim() : "";
        if (acik && !tarihMi(bitis)) alanHata(f, "dolu_bitis", "Hangi tarihe kadar dolu olduğunuzu seçin.");
        else if (acik && bitis < bugun()) alanHata(f, "dolu_bitis", "Bugün ya da sonrası bir tarih seçin.");
        if (!yeni.length && !acik && !hatlar().length && !D.dolu_bitis) {
          const s = satirlar()[0];
          if (s) { alanHata(f, `s${s.dataset.k}-alan`, "Ne ürettiğinizi yazın."); alanHata(f, `s${s.dataset.k}-aylik`, "Aylık miktarı yazın."); }
          else formHata(f, "“Satır ekle”ye basıp en az bir üretim alanı yazın.");
        }
        return { dolular, veri: { hatlar: yeni, dolu_bitis: bitis, dolu_not: notu } };
      }
      /* Sunucu iletisi hangi alandan söz ediyorsa onun altında görünür. */
      function sunucuHata(f, dolular, h) {
        const m = h.message || "", sira = /^(\d+)\. satır/.exec(m), tirnak = /^“(.+?)”/.exec(m);
        let hedef = /doluyum/.test(m) ? "dolu_bitis" : /^Not /.test(m) ? "dolu_not" : "";
        if (sira && dolular[sira[1] - 1]) hedef = `s${dolular[sira[1] - 1].dataset.k}-${/birim/.test(m) ? "birim" : "alan"}`;
        else if (tirnak && !hedef) {
          const s = dolular.filter(x => ayni(deger(x, "alan"), tirnak[1])).at(-1);
          if (s) hedef = `s${s.dataset.k}-${/iki kez/.test(m) ? "alan" : "aylik"}`;
        }
        if (hedef) alanHata(f, hedef, m);
        else formHata(f, m);
        ilkHata(f);
      }
      function tamamGoster(d, acik) {
        clearTimeout(tamamZam);
        d.classList.toggle("pt-tamam", acik);
        d.innerHTML = acik ? `${ik("tik")}Kaydedildi` : "Kaydet";
        if (acik) tamamZam = setTimeout(() => tamamGoster(d, false), 1800);
      }
      async function kaydet(ev) {
        const f = ev.target.closest(".pt-k-form");
        if (!f) return;
        ev.preventDefault();
        const d = $("[type=submit]", f);
        if (d.getAttribute("aria-disabled") === "true") return;
        hatalariTemizle(f);
        const { dolular, veri } = oku(f);
        if (ilkHata(f)) return;
        if (!veri.hatlar.length && hatlar().length) {
          const tamam = await S.onay({ baslik: "Bütün satırlar silinsin mi?", metin: "Satır kalmazsa doluluğunuz hesaplanmaz, yoğun olduğunuzda sizi uyaramayız.", evet: "Satırları sil", hayir: "Vazgeç", tehlike: true });
          if (!tamam || !e.canli()) return;
        }
        const no = ++istekNo, surum = degisim;
        let bitti = false;
        tamamGoster(d, false);
        await formIsle(f, async () => {
          const r = await api("/api/portal/kapasite", { veri });
          if (!e.canli()) return;
          bitti = true;
          // form yeniden çizilmez: odak yerinde kalır, kayıt sürerken yazılan silinmez; yalnız yeni satırların kimliği işlenir
          veri.hatlar.forEach((g, i) => { const h = (r.hatlar || []).find(x => ayni(x.alan, g.alan) && ayni(x.birim, g.birim)); if (h) dolular[i].dataset.id = h.id; });
          formImza = formImzaAl(r);
          b("fark").hidden = true;
          isaretle(degisim !== surum);
          if (!kirli) {
            satirlar().forEach(s => { if (bosMu(s) && satirlar().length > 1 && !s.contains(document.activeElement)) s.remove(); });
            if (!satirlar().length) $(".pt-k-satirlar", f).innerHTML = satirHtml();
            sirala();
          }
          uygula(r, no);
          S.tost({ baslik: "Kapasiteniz kaydedildi", metin: r.ozet?.baslik || "", tur: "basari" });
        }, h => sunucuHata(f, dolular, h));
        if (bitti && d.isConnected) tamamGoster(d, true);
      }

      // ---- altı aylık doluluk ----
      function hatHtml(h, kisa) {
        const a = h.aylar?.[0] || {}, fazla = (Number(a.yuk) || 0) - (Number(a.aylik) || 0), erken = gunYaz(h.erken);
        const buAy = a.durum !== "dolu" ? `Bu ay ${S.sayi(a.bos)} ${h.birim} daha alabilirsiniz` : fazla > 0 ? `Bu ay ${S.sayi(fazla)} ${h.birim} fazla iş var` : "Bu ay yer kalmadı";
        return `<li class="pt-k-hat">
          <div class="pt-k-hat-ust"><div><h3>${esc(h.alan)}</h3><small>Ayda ${esc(S.sayi(h.aylik))} ${esc(h.birim)}</small></div>${S.kapasiteCip(h.durum)}</div>
          <ol class="pt-k-aylar">${(h.aylar || []).map(x => `<li data-hucre="${esc(`${h.id}:${x.ay}`)}">${S.ayHucre(x)}<small aria-hidden="true">${esc(kisa[x.ay] || x.ad)}</small></li>`).join("")}</ol>
          <p class="pt-k-hat-alt"><span>${esc(buAy)}</span><span>En erken boş gün: <b>${esc(erken || "bir yıl içinde yok")}</b></span></p>
        </li>`;
      }
      function dolulukCiz() {
        const kisa = Object.fromEntries((D.aylar || []).map(a => [a.ay, a.kisa])), n = (D.isler || []).filter(bagsiz).length;
        const yeni = yaz(b("doluluk"), `<h2 id="pt-k-dol-b">Altı aylık doluluk</h2>
          <p class="kart-alt">Onaylı işleriniz, başlangıçtan teslime kadar günlere eşit yayılır.</p>
          ${n ? `<p class="pt-not pt-k-eksik">${ik("bilgi")}<span>${n} iş henüz sayılmadı. <button type="button" class="pt-bag" data-sorulara>Alanını seçin</button></span></p>` : ""}
          <ul class="pt-k-hatlar">${hatlar().map(h => hatHtml(h, kisa)).join("")}</ul>`);
        if (yeni) hucreleriAkit();
      }
      function hucreleriAkit() {
        const degisen = [];
        $$("[data-hucre]", e.kap).forEach(li => {
          const c = $(".sp-ay", li), yeni = c?.style.getPropertyValue("--o");
          if (!yeni) return;
          const eski = HUCRE.get(li.dataset.hucre) ?? "0";
          HUCRE.set(li.dataset.hucre, yeni);
          if (eski !== yeni) degisen.push([c, eski, yeni]);
        });
        if (AZ.matches || !degisen.length) return;
        degisen.forEach(([c, eski]) => c.style.setProperty("--o", eski));
        void e.kap.offsetWidth;
        degisen.forEach(([c, , yeni]) => c.style.setProperty("--o", yeni));
      }

      // ---- işler: hangi alana yazılıyor ----
      const sureYaz = i => (i.basla && i.teslim ? `${S.tarih(i.basla)} – ${S.tarih(i.teslim)}` : i.teslim ? `teslim ${S.tarih(i.teslim)}` : "teslim tarihi yok");
      const isYazi = (i, yol, ek = "") => `<a class="pt-k-is-yazi" href="#${yol}/${encodeURIComponent(i.davet_id)}"><b>${esc(i.kalem_ad)}</b><span>${esc(`${S.sayi(i.atanan)} ${i.birim}, ${sureYaz(i)}`)}</span><small><span class="pt-kod">${esc(i.kod)}</span> ${esc(i.baslik)}</small>${ek ? `<small>${esc(ek)}</small>` : ""}</a>`;
      function isHtml(i) {
        const id = `pt-k-is-${i.davet_id}-${i.kalem_id}`, bagli = hatlar().find(h => h.id === i.hat_id), sor = bagsiz(i);
        // birimi tutan satır yoksa hepsi görünür (birim farklı yazılmış olabilir), yanına o birimle satır açma düğmesi gelir
        const uyan = hatlar().filter(h => h === bagli || ayni(h.birim, i.birim)), secenek = uyan.length ? uyan : hatlar();
        const secili = bagli ? String(bagli.id) : sor ? "" : "0";
        const opt = (v, t, ek = "") => `<option value="${esc(v)}"${String(v) === secili ? " selected" : ""}${ek}>${esc(t)}</option>`;
        return `<li class="pt-k-is" data-is="${esc(`${i.davet_id}:${i.kalem_id}`)}">
          ${isYazi(i, "uretimim")}
          <div class="alan-g pt-k-is-sec">
            <label for="${id}"><span class="sr">${esc(i.kalem_ad)}: </span>${sor ? "Alan seçin" : "Yazıldığı alan"}</label>
            <select class="g" id="${id}" data-bag data-secili="${esc(secili)}" aria-describedby="${id}-h">${sor ? opt("", "Seçin", " disabled") : ""}${secenek.map(h => opt(h.id, ayni(h.birim, i.birim) ? h.alan : `${h.alan} (${h.birim})`)).join("")}${opt("0", "Sayma")}</select>
            <span class="pt-alan-hata" id="${id}-h" role="alert"></span>
            ${sor && !uyan.length ? `<p class="kucuk">Bu işin birimi ${esc(i.birim)}; bu birimle yazılmış satırınız yok.</p><button type="button" class="dug" data-birim="${esc(i.birim)}">${ik("arti")}${esc(i.birim)} birimli satır ekle</button>` : ""}
          </div>
        </li>`;
      }
      function bekleyenHtml(i) {
        const h = hatlar().find(x => x.id === i.hat_id);
        return `<li class="pt-k-is tek">${isYazi(i, "davet", h ? `Onaylanırsa ${h.alan} alanına yazılır.` : "")}</li>`;
      }
      function islerCiz() {
        const isler = D.isler || [], bekleyen = D.bekleyen || [], soru = isler.filter(bagsiz), diger = isler.filter(i => !bagsiz(i));
        const odak = document.activeElement?.closest?.("[data-is]"), ne = document.activeElement?.tagName;
        const html = !hatlar().length ? "" : `<section class="kart" aria-labelledby="pt-k-is-b">
            <h2 id="pt-k-is-b">İşleriniz</h2>
            <p class="kart-alt">Onaylı her iş, yazıldığı alanın doluluğuna sayılır. “Sayma” derseniz iş doluluğa eklenmez.</p>
            ${soru.length ? `<div class="pt-k-soru" role="group" aria-labelledby="pt-k-soru-b"><h3 id="pt-k-soru-b">Hangi alana yazalım?</h3><p>${soru.length > 1 ? `Bu ${soru.length} iş` : "Bu iş"} henüz doluluğa sayılmıyor.</p><ul class="pt-k-is-liste">${soru.map(isHtml).join("")}</ul></div>` : ""}
            ${diger.length ? `<ul class="pt-k-is-liste">${diger.map(isHtml).join("")}</ul>` : soru.length ? "" : '<p class="kucuk">Şu an üretimde işiniz yok. Onaylanan işleriniz burada görünür.</p>'}
          </section>
          ${bekleyen.length ? `<section class="kart" aria-labelledby="pt-k-bek-b"><h2 id="pt-k-bek-b">Teklif aşamasındaki işler</h2><p class="kart-alt">Henüz kesinleşmedi; doluluğa sayılmıyor.</p><ul class="pt-k-is-liste">${bekleyen.map(bekleyenHtml).join("")}</ul></section>` : ""}`;
        if (!yaz(b("isler"), html) || !odak) return;
        $(`[data-is="${CSS.escape(odak.dataset.is)}"] ${ne === "SELECT" ? "select" : "a"}`, e.kap)?.focus({ preventScroll: true });
      }
      async function bagla(s) {
        const li = s.closest("[data-is]"), anahtar = li.dataset.is, [davet_id, kalem_id] = anahtar.split(":"), hata = $(".pt-alan-hata", li), secilen = s.value;
        if (baglanan.has(anahtar)) return;
        const is = (D.isler || []).find(i => `${i.davet_id}:${i.kalem_id}` === anahtar), h = hatlar().find(x => String(x.id) === secilen), no = ++istekNo;
        hata.textContent = "";
        s.removeAttribute("aria-invalid");
        baglanan.add(anahtar);
        li.classList.add("mesgul");
        s.setAttribute("aria-busy", "true");
        try {
          const r = await api("/api/portal/kapasite/bag", { veri: { davet_id, kalem_id, kapasite_id: secilen } });
          if (!e.canli()) return;
          baglanan.delete(anahtar);
          uygula(r, no);
          S.tost({ baslik: h ? `${h.alan} alanına yazıldı` : "Doluluğa sayılmıyor", metin: is?.kalem_ad || "", tur: "basari" });
        } catch (x) {
          if (x?.sessiz || !s.isConnected) return;
          s.value = s.dataset.secili;
          s.setAttribute("aria-invalid", "true");
          hata.textContent = x?.message || "Kaydedilemedi. Yeniden deneyin.";
        } finally {
          baglanan.delete(anahtar);
          li.classList.remove("mesgul");
          s.removeAttribute("aria-busy");
        }
      }

      // ---- veri ----
      function ciz() {
        const dolu = hatlar().length > 0;
        b("giren").textContent = D.guncelleme ? `${D.giren && D.giren !== "firma" ? "OSTİM girdi" : "Son güncelleme"}, ${S.zaman(D.guncelleme)}` : "";
        ozetCiz();
        $(".pt-k-iz", e.kap).classList.toggle("tek", !dolu);
        b("doluluk").hidden = !dolu;
        if (dolu) dolulukCiz();
        islerCiz();
      }
      /* Geç gelen eski yanıt yenisinin üstüne yazmasın diye istekler numaralı; yazılmakta olan form silinmez. */
      function uygula(r, no) {
        if (no < sonNo) return;
        sonNo = no;
        imza = JSON.stringify(r);
        D = { ...D, ...r };
        if (formImzaAl(D) !== formImza) {
          if (kirli || form().contains(document.activeElement)) b("fark").hidden = false;
          else formCiz();
        }
        ciz();
      }
      async function yukle() {
        const no = ++istekNo;
        let r;
        try { r = await api("/api/portal/kapasite"); }
        catch (h) { if (!D && e.canli()) b("govde").innerHTML = yuklemeHata(h); return; }
        if (!e.canli()) return;
        if (D) { if (JSON.stringify(r) !== imza) uygula(r, no); return; }
        D = r;
        sonNo = no;
        imza = JSON.stringify(r);
        b("govde").innerHTML = `<div data-b="ozet" class="pt-k-ozet"></div>
          <div class="pt-k-iz">
            <form class="kart pt-form pt-k-form" novalidate aria-labelledby="pt-k-form-b"></form>
            <section class="kart pt-k-doluluk" data-b="doluluk" aria-labelledby="pt-k-dol-b" hidden></section>
          </div>
          <div data-b="isler" class="pt-yigin pt-k-isler"></div>`;
        formCiz();
        ciz();
      }

      e.kap.addEventListener("submit", kaydet);
      e.kap.addEventListener("input", ev => { if (D && ev.target.closest(".pt-k-form")) isaretle(); });
      e.kap.addEventListener("change", ev => {
        const t = ev.target;
        if (t.matches("[data-bag]")) bagla(t);
        else if (t.name === "dolu") $(".pt-k-dolu-alan", e.kap).hidden = !t.checked;
        else if (/-aylik$/.test(t.name || "")) { const n = sayiOku(t.value); if (n > 0) t.value = miktarYaz(n); }
      });
      e.kap.addEventListener("click", ev => {
        const t = ev.target.closest("button");
        if (!t || !D) return;
        if (t.matches("[data-ekle]")) satirEkle();
        else if (t.matches("[data-birim]")) satirEkle(t.dataset.birim);
        else if (t.matches("[data-sil]")) satirSil(t);
        else if (t.matches("[data-guncel]")) { formCiz(); ciz(); $("input", form())?.focus(); }
        else if (t.matches("[data-sorulara]")) { const s = $(".pt-k-soru", e.kap); kaydir(s, "center"); $("select", s)?.focus({ preventScroll: true }); }
      });
      e.yenile = () => yukle();
      e.kapat = () => clearTimeout(tamamZam);
      yukle();
    }

    return { kapasiteEkrani, uyariHtml, uyumHtml };
  };
})();
