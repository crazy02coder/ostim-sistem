/* Panel asistanı: Gemini Live ile sesli/yazılı asistan (sunucu köprüsü: /api/panel/asistan, api/asistan.py).
   Mikrofon 16 kHz PCM16 olarak gider, asistan sesi 24 kHz PCM16 olarak gelir. Araç eylemleri paneli yönetir
   (sayfa açma, firma detayı). Anahtar tarayıcıya hiç gelmez. */
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ARAC_AD = { firma_ara: "Firma rehberine bakıyor", firma_ac: "Firma kaydını açıyor", genel_durum: "Genel bakışa bakıyor",
    portal_durumu: "Sipariş portalına bakıyor", kume_analizi: "Kümelere bakıyor", bilgi_ara: "Arşivde arıyor", sayfa_ac: "Sayfayı açıyor" };
  const AZ_HAREKET = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MIK_ISLEMCI = `class P extends AudioWorkletProcessor{constructor(){super();this.r=sampleRate/16000;this.t=0;this.o=new Int16Array(1600);this.n=0;this.e=0}
process(g){const c=g[0]&&g[0][0];if(!c)return true;for(let j=0;j<c.length;j++){this.t+=1;if(this.t>=this.r){this.t-=this.r;const v=Math.max(-1,Math.min(1,c[j]));
this.o[this.n++]=v<0?v*32768:v*32767;this.e+=v*v;if(this.n===1600){this.port.postMessage({pcm:this.o.buffer.slice(0),s:Math.sqrt(this.e/1600)});this.n=0;this.e=0}}}return true}}
registerProcessor("ostim-mik",P)`;

  let ws = null, hazir = false, kapatildi = true, yenidenSayac = 0;
  let mik = null;               // {ctx, akis, dugum}
  let cal = null, sonraki = 0, kaynaklar = [];
  let acikSen = null, acikBen = null, kok, log, durumEl, mikDug, giris;

  // ---------------- arayüz ----------------
  function kur() {
    const dug = document.createElement("button");
    dug.className = "ast-ac"; dug.type = "button"; dug.setAttribute("aria-label", "Asistanı aç");
    dug.innerHTML = `<span class="ast-halka" aria-hidden="true"></span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg><span>Asistan</span>`;
    kok = document.createElement("aside");
    kok.className = "ast"; kok.hidden = true; kok.setAttribute("aria-label", "Panel asistanı");
    kok.innerHTML = `<header class="ast-ust"><div class="ast-kure" aria-hidden="true"><i></i><i></i><i></i></div>
        <div class="ast-baslik"><b>Asistan</b><small id="ast-durum" role="status" aria-live="polite">Bağlanıyor…</small></div>
        <button type="button" class="ast-x" aria-label="Asistanı kapat"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></header>
      <div class="ast-log" id="ast-log"><div class="ast-ipucu"><b>Ne öğrenmek istersiniz?</b><p>Bir soru seçin veya mikrofona dokunun.</p>
        <button type="button">Savunma kümesinde AS9100 belgeli firmaları göster</button>
        <button type="button">Bu haftanın riskli firmalarını listele</button>
        <button type="button">CNC işleme yapan firmaları bul</button></div></div>
      <form class="ast-alt" autocomplete="off">
        <button type="button" class="ast-mik" aria-pressed="false" aria-label="Mikrofonu aç"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button>
        <label class="ast-gizli" for="ast-metin">Asistana yaz</label>
        <input id="ast-metin" class="ast-metin" type="text" maxlength="2000" placeholder="Yazın…" enterkeyhint="send">
        <button type="submit" class="ast-gonder" aria-label="Gönder"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6"/></svg></button>
      </form>`;
    document.body.append(dug, kok);
    log = kok.querySelector("#ast-log"); durumEl = kok.querySelector("#ast-durum");
    mikDug = kok.querySelector(".ast-mik"); giris = kok.querySelector("#ast-metin");
    dug.addEventListener("click", () => kok.hidden ? ac() : kapat());
    kok.querySelector(".ast-x").addEventListener("click", kapat);
    log.addEventListener("click",e=>{
      const b=e.target.closest(".ast-ipucu button");
      if(b && !giris.value.trim()) { giris.value=b.textContent; giris.focus(); }
    });
    mikDug.addEventListener("click", () => mik ? mikKapat() : mikAc());
    kok.querySelector("form").addEventListener("submit", e => { e.preventDefault(); metinGonder(); });
    kok.addEventListener("keydown", e => { if (e.key === "Escape") kapat(); });
    document.addEventListener("keydown", e => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "a") { e.preventDefault(); kok.hidden ? ac() : kapat(); }
    });
  }

  function durum(metin, tur = "") {
    durumEl.textContent = metin;
    kok.dataset.durum = tur;
  }

  function balon(kim, metin = "") {
    log.querySelector(".ast-ipucu")?.remove();
    const p = document.createElement("p");
    p.className = "ast-b ast-" + kim;
    p.textContent = metin;
    log.append(p);
    kaydir();
    return p;
  }
  function not_(metin) {
    const p = document.createElement("p");
    p.className = "ast-not"; p.textContent = metin;
    log.append(p); kaydir();
  }
  const kaydir = () => { log.scrollTop = log.scrollHeight; };

  // ---------------- bağlantı ----------------
  function baglan() {
    if (ws && ws.readyState <= 1) return;
    hazir = false; durum("Bağlanıyor…", "bag");
    ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/api/panel/asistan");
    ws.binaryType = "arraybuffer";
    ws.onmessage = e => typeof e.data === "string" ? mesaj(JSON.parse(e.data)) : sesCal(e.data);
    ws.onclose = e => {
      hazir = false;
      if (kapatildi) return;
      if (e.code === 4401) { durum("Oturum yok, panele yeniden giriş yapın.", "hata"); mikKapat(); return; }
      if (yenidenSayac++ < 3) { durum("Yeniden bağlanıyor…", "bag"); setTimeout(baglan, 800 * yenidenSayac); }
      else { durum("Bağlantı kurulamadı.", "hata"); mikKapat(); }
    };
  }

  function mesaj(d) {
    switch (d.tur) {
      case "hazir": hazir = true; yenidenSayac = 0; durum(mik ? "Dinliyor" : "Hazır", mik ? "dinle" : ""); break;
      case "sen": (acikSen ||= balon("sen")).textContent += d.metin; kaydir(); break;
      case "asistan": acikSen = null; (acikBen ||= balon("ben")).textContent += d.metin; kaydir(); break;
      case "arac": durum(ARAC_AD[d.ad] || "Bakıyor…", "dusun"); not_(ARAC_AD[d.ad] || d.ad); break;
      case "eylem": eylem(d); break;
      case "kesildi": sesDurdur(); acikBen = null; break;
      case "bitti": acikSen = null; acikBen = null; if (!kaynaklar.length) durum(mik ? "Dinliyor" : "Hazır", mik ? "dinle" : ""); break;
      case "yeniden": try { ws.close(); } catch {} break;
      case "hata": durum(d.metin, "hata"); not_(d.metin); break;
    }
  }

  function eylem(d) {
    if (d.eylem === "git" && d.hash) {
      if (location.hash === "#" + d.hash) window.yonlendir?.();
      else location.hash = "#" + d.hash;
    } else if (d.eylem === "firma" && d.anahtar && typeof window.firmaAc === "function") {
      window.firmaAc({ anahtar: d.anahtar });
    }
  }

  function metinGonder() {
    const t = giris.value.trim();
    if (!t) return;
    if (!hazir) { durum("Henüz bağlı değil, birazdan tekrar deneyin.", "hata"); return; }
    sesDurdur();
    acikSen = null; acikBen = null;
    balon("sen", t);
    ws.send(JSON.stringify({ tur: "metin", metin: t }));
    giris.value = "";
    durum("Düşünüyor…", "dusun");
  }

  // ---------------- mikrofon ----------------
  async function mikAc() {
    try {
      const akis = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      const ctx = new AudioContext();
      await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([MIK_ISLEMCI], { type: "text/javascript" })));
      const kaynak = ctx.createMediaStreamSource(akis);
      const dugum = new AudioWorkletNode(ctx, "ostim-mik");
      dugum.port.onmessage = e => {
        if (hazir && ws?.readyState === 1) ws.send(e.data.pcm);
        if (!AZ_HAREKET) kok.style.setProperty("--seviye", Math.min(1, e.data.s * 6).toFixed(3));
      };
      kaynak.connect(dugum);
      mik = { ctx, akis, dugum };
      mikDug.setAttribute("aria-pressed", "true"); mikDug.setAttribute("aria-label", "Mikrofonu kapat");
      kok.classList.add("mik-acik");
      if (hazir) durum("Dinliyor", "dinle");
    } catch (e) {
      durum(e.name === "NotAllowedError" ? "Mikrofon izni verilmedi." : "Mikrofon açılamadı.", "hata");
    }
  }
  function mikKapat() {
    if (!mik) return;
    mik.akis.getTracks().forEach(t => t.stop());
    mik.ctx.close().catch(() => {});
    mik = null;
    if (hazir && ws?.readyState === 1) ws.send(JSON.stringify({ tur: "ses-bitti" }));
    mikDug.setAttribute("aria-pressed", "false"); mikDug.setAttribute("aria-label", "Mikrofonu aç");
    kok.classList.remove("mik-acik"); kok.style.setProperty("--seviye", 0);
    if (hazir) durum("Hazır");
  }

  // ---------------- asistan sesi ----------------
  function sesCal(buf) {
    cal ||= new AudioContext({ sampleRate: 24000 });
    if (cal.state === "suspended") cal.resume();
    const i16 = new Int16Array(buf), f = new Float32Array(i16.length);
    for (let i = 0; i < i16.length; i++) f[i] = i16[i] / 32768;
    const b = cal.createBuffer(1, f.length, 24000);
    b.copyToChannel(f, 0);
    const k = cal.createBufferSource();
    k.buffer = b; k.connect(cal.destination);
    sonraki = Math.max(sonraki, cal.currentTime + 0.03);
    k.start(sonraki); sonraki += b.duration;
    kaynaklar.push(k);
    durum("Konuşuyor", "konus");
    k.onended = () => {
      kaynaklar = kaynaklar.filter(x => x !== k);
      if (!kaynaklar.length && kok.dataset.durum === "konus") durum(mik ? "Dinliyor" : "Hazır", mik ? "dinle" : "");
    };
  }
  function sesDurdur() {
    kaynaklar.forEach(k => { try { k.stop(); } catch {} });
    kaynaklar = []; sonraki = 0;
  }

  // ---------------- aç / kapat ----------------
  function ac() {
    kok.hidden = false; kapatildi = false; yenidenSayac = 0;
    requestAnimationFrame(() => kok.classList.add("acik"));
    document.querySelector(".ast-ac").setAttribute("aria-expanded", "true");
    cal ||= new AudioContext({ sampleRate: 24000 });   // kullanıcı tıklamasıyla açılsın (otomatik oynatma kuralı)
    baglan();
    giris.focus();
  }
  function kapat() {
    kapatildi = true;
    mikKapat(); sesDurdur();
    try { ws?.close(); } catch {}
    ws = null; hazir = false;
    kok.classList.remove("acik");
    document.querySelector(".ast-ac").setAttribute("aria-expanded", "false");
    setTimeout(() => { if (kapatildi) kok.hidden = true; }, AZ_HAREKET ? 0 : 220);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", kur); else kur();
})();
