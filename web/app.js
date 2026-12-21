/* OSTİM Asistan
   Sahne: OSTİM logosundaki "O". Ortada fabrikalarla dolu bir dünya, çevresinde 12 çivi.
   Soru gelince çiviler çıkar (düşünüyor), cevap gelince tek tek yerine çakılır.
   Altta sohbet kutusu: yaz, dosya ekle/sürükle ya da mikrofona bas. */
(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); };
  var body = document.body, form = $('#ask'), q = $('#q'), sendBtn = $('#send'), micBtn = $('#mic');
  var attachBtn = $('#attach'), fileIn = $('#file'), chipsEl = $('#chips'), thread = $('#thread');
  var note = $('#note'), live = $('#live'), tagEl = $('#tag'), dock = $('.dock'), topBar = $('.top');
  var reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  var NAILS = 12;
  var SECTORS = [
    ['Savunma ve havacılık', 'savunma ve havacılık'], ['Raylı sistemler', 'raylı sistemler'],
    ['İş ve inşaat makineleri', 'iş ve inşaat makineleri'], ['Medikal', 'medikal'],
    ['Enerji ve çevre', 'enerji ve çevre'], ['Kauçuk', 'kauçuk'],
    ['Talaşlı imalat (CNC)', 'talaşlı imalat (CNC)'], ['Döküm ve kalıp', 'döküm ve kalıp'],
    ['Elektrik ve elektronik', 'elektrik ve elektronik'], ['Yazılım ve bilişim', 'yazılım ve bilişim']
  ];
  var LIMIT = { count: 3, size: 20 * 1024 * 1024, ext: ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'csv', 'txt', 'png', 'jpg', 'jpeg', 'webp'] };
  var STATUS = { listening: 'Dinliyorum', thinking: 'Düşünüyorum', speaking: 'Cevabı okuyorum' };
  var PLACE = "Sorunuzu yazın…";
  var SPEAKER = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/></svg>';
  var FILE_ICON = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4"/></svg>';
  var KALEM_ICON = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/></svg>';
  var X_ICON = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';

  var state = 'idle', level = 0, speakPulse = 0, ring = new Float32Array(NAILS), hover = -1;
  var audio = { ctx: null, an: null, data: null, stream: null };
  var rec = null, heard = '', draft = '', heardAt = 0, listenStart = 0, listenTimer = 0;
  var files = [], hammerReq = false, preview = false, SOHBET = '', UYE = null, KALAN = null, BEKLEYEN = '';

  /* ---------- durum ---------- */
  function setState(s) {
    state = s; body.dataset.state = s;
    var lab = s === 'listening' ? 'Dinlemeyi bitir ve gönder' : s === 'speaking' ? 'Okumayı durdur' : 'Sesli sor';
    micBtn.setAttribute('aria-pressed', s === 'listening' ? 'true' : 'false');
    micBtn.setAttribute('aria-label', lab); micBtn.title = lab;
    micBtn.disabled = s === 'thinking';
    q.readOnly = s === 'listening';
    q.placeholder = s === 'listening' ? 'Dinliyorum. Konuştukça buraya yazılıyor.' : PLACE;
    updateSend();
    if (STATUS[s]) live.textContent = STATUS[s];
  }
  function updateSend() {
    sendBtn.disabled = state === 'thinking' || state === 'listening' || (!q.value.trim() && !files.length);
  }
  function showNote(t) { note.textContent = t; note.hidden = false; }
  function hideNote() { note.hidden = true; note.textContent = ''; }
  function autosize() { q.style.height = 'auto'; q.style.height = Math.min(q.scrollHeight, 150) + 'px'; q.style.overflowY = q.scrollHeight > 150 ? 'auto' : 'hidden'; updateSend(); }

  /* ---------- dosyalar ---------- */
  function fmtSize(b) {
    if (b < 1048576) return Math.max(1, Math.round(b / 1024)) + ' KB';
    return (b / 1048576).toFixed(1).replace('.', ',') + ' MB';
  }
  function addFiles(list) {
    var bad = [];
    Array.prototype.forEach.call(list || [], function (f) {
      var ext = f.name.indexOf('.') > -1 ? f.name.split('.').pop().toLowerCase() : '';
      if (LIMIT.ext.indexOf(ext) < 0) { bad.push(f.name + ' eklenmedi: PDF, Word, Excel, metin ya da görsel olmalı.'); return; }
      if (f.size > LIMIT.size) { bad.push(f.name + ' eklenmedi: 20 MB sınırını aşıyor.'); return; }
      if (files.some(function (g) { return g.name === f.name && g.size === f.size; })) return;
      if (files.length >= LIMIT.count) { bad.push('En fazla 3 dosya ekleyebilirsin. ' + f.name + ' eklenmedi.'); return; }
      files.push(f);
    });
    renderChips(); updateSend();
    if (bad.length) showNote(bad.join(' ')); else hideNote();
  }
  function renderChips() {
    chipsEl.textContent = '';
    files.forEach(function (f, i) {
      var li = document.createElement('li'); li.className = 'chip'; li.innerHTML = FILE_ICON;
      var nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = f.name; nm.title = f.name;
      var sz = document.createElement('span'); sz.className = 'sz'; sz.textContent = fmtSize(f.size);
      var x = document.createElement('button'); x.type = 'button'; x.innerHTML = X_ICON;
      x.setAttribute('aria-label', f.name + ' dosyasını kaldır');
      x.addEventListener('click', function () { files.splice(i, 1); renderChips(); updateSend(); q.focus(); });
      li.append(nm, sz, x); chipsEl.appendChild(li);
    });
  }
  attachBtn.addEventListener('click', function () { fileIn.click(); });
  fileIn.addEventListener('change', function () { addFiles(fileIn.files); fileIn.value = ''; q.focus(); });
  q.addEventListener('paste', function (e) {
    var cd = e.clipboardData;
    if (cd && cd.files && cd.files.length && !cd.getData('text')) { e.preventDefault(); addFiles(cd.files); }
  });
  // sayfanın her yerine sürükle-bırak
  var depth = 0;
  function hasFiles(e) { var t = e.dataTransfer && e.dataTransfer.types; return !!t && Array.prototype.indexOf.call(t, 'Files') > -1; }
  window.addEventListener('dragenter', function (e) { if (!hasFiles(e)) return; e.preventDefault(); depth++; body.classList.add('is-dropping'); });
  window.addEventListener('dragover', function (e) { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
  window.addEventListener('dragleave', function (e) { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) body.classList.remove('is-dropping'); });
  window.addEventListener('drop', function (e) {
    if (!hasFiles(e)) return; e.preventDefault(); depth = 0; body.classList.remove('is-dropping');
    addFiles(e.dataTransfer.files); q.focus();
  });

  /* ---------- sohbet ---------- */
  function addMsg(who, text) {
    var li = document.createElement('li'); li.className = 'msg msg-' + who;
    var p = document.createElement('p'); p.textContent = text; li.appendChild(p);
    thread.appendChild(li); body.classList.add('has-chat');
    thread.scrollTop = thread.scrollHeight;
    return li;
  }
  function ekCiz(bot, ekler) {
    if (!ekler || !ekler.length) return;
    var kap = document.createElement('div'); kap.className = 'ekler';
    ekler.forEach(function (e, i) {
      var k;
      if (e.tur === 'harita') {
        k = document.createElement('div'); k.className = 'ek ek-harita';
        var d = 0.006;
        k.innerHTML = '<iframe title="' + esc(e.ad) + ' haritası" loading="lazy" referrerpolicy="no-referrer" src="https://www.openstreetmap.org/export/embed.html?bbox=' +
          (e.lon - d * 1.6).toFixed(5) + ',' + (e.lat - d).toFixed(5) + ',' + (e.lon + d * 1.6).toFixed(5) + ',' + (e.lat + d).toFixed(5) +
          '&layer=mapnik&marker=' + e.lat + ',' + e.lon + '"></iframe><div class="ek-alt"><span><b>' + esc(e.ad) + '</b><small>' + esc(e.adres) +
          '</small></span><a href="' + esc(e.maps) + '" target="_blank" rel="noopener">Yol tarifi</a></div>';
      } else {
        k = document.createElement('a'); k.className = 'ek ek-' + e.tur; k.href = e.url; k.target = '_blank'; k.rel = 'noopener';
        k.innerHTML = (e.tur === 'pdf' ? '<span class="ek-resim"><img alt="" loading="lazy" src="/api/onizleme?url=' + encodeURIComponent(e.url) +
          '" onerror="this.parentNode.classList.add(\'yok\');this.remove()"><b>PDF</b></span>' : '<span class="ek-ikon">' + esc((e.host || '?')[0].toUpperCase()) + '</span>') +
          '<span class="ek-yazi"><b>' + esc(e.baslik) + '</b><small>' + esc(e.host) + (e.tur === 'pdf' ? ', PDF belge' : '') + '</small></span>';
      }
      k.style.setProperty('--i', i);
      kap.appendChild(k);
    });
    bot.appendChild(kap);
  }

  function renderAnswer(bot, answer, ekler, dil) {
    bot.firstChild.textContent = answer;
    bot.firstChild.setAttribute('dir', 'auto');
    dil = dil || DIL;
    ekCiz(bot, ekler);
    var say = document.createElement('button'); say.type = 'button'; say.className = 'say';
    say.innerHTML = SPEAKER + '<span>Sesli dinle</span>';
    say.addEventListener('click', function () { if (state === 'speaking') stopSpeaking(); else if (state === 'idle') speak(answer, dil); });
    bot.appendChild(say);
    thread.scrollTop = thread.scrollHeight;
  }

  async function ask(text, byVoice, fromBox, force) {
    text = (text || '').trim();
    if (state === 'thinking' && !force) return;
    if (!text && !files.length) { setState('idle'); showNote('Önce sorunu yaz ya da bir dosya ekle.'); q.focus(); return; }
    hideNote();
    var sent = files.slice();
    var me = addMsg('me', text || 'Dosya gönderdim.');
    if (sent.length) {
      var fl = document.createElement('p'); fl.className = 'files';
      fl.textContent = 'Ekler: ' + sent.map(function (f) { return f.name; }).join(', ');
      me.appendChild(fl);
    }
    var bot = addMsg('bot', '');
    bot.firstChild.innerHTML = '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span><span class="sr">Düşünüyorum</span>';
    var keep = q.value;
    if (fromBox) { q.value = ''; autosize(); }
    setState('thinking');

    var fd = new FormData();
    fd.append('soru', text);
    fd.append('sohbet', SOHBET);
    fd.append('dil', DIL);
    sent.forEach(function (f) { fd.append('dosyalar', f, f.name); });
    var hold = new Promise(function (r) { setTimeout(r, reduced ? 200 : 1500); });   // çivilerin çıkışı görünsün
    var data = null, err = '';
    try {
      var r = await fetch('/api/sor', { method: 'POST', body: fd });
      data = await r.json().catch(function () { return null; });
      if (r.status === 401 && data && data.detail && data.detail.kod === 'uyelik') {
        await hold; hammerReq = true;
        me.remove(); bot.remove();
        if (!thread.children.length) body.classList.remove('has-chat');
        if (fromBox) { q.value = keep || text; autosize(); }
        setState('idle'); BEKLEYEN = text; uyeAc('kayit', data.detail.mesaj); return;
      }
      if (!r.ok) err = data && typeof data.detail === 'string' ? data.detail : (data && data.detail && data.detail.mesaj) || 'Sunucu cevap veremedi (' + r.status + '). Biraz sonra tekrar gönder.';
    } catch (e) { err = 'Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar gönder.'; }
    await hold;

    hammerReq = true;                       // çiviler yerine çakılsın
    if (err || !data) {
      me.remove(); bot.remove();
      if (!thread.children.length) body.classList.remove('has-chat');
      if (fromBox) { q.value = keep || text; autosize(); }
      setState('idle');
      showNote(err || 'Cevap okunamadı. Tekrar gönder.');
      return;
    }
    files = []; renderChips();
    if (data.sohbet) SOHBET = data.sohbet;
    if (data.kalan != null) KALAN = data.kalan;
    gecmisYukle();
    var answer = data.cevap || '';
    var cevapDil = data.dil || 'tr';
    renderAnswer(bot, answer, data.ekler, cevapDil);
    live.textContent = 'Cevap hazır.';
    if (byVoice) speak(answer, cevapDil); else setState('idle');
  }
  function submitTyped() {
    if (state === 'speaking') stopSpeaking();
    if (state !== 'idle') return;
    ask(q.value, false, true);
  }
  form.addEventListener('submit', function (e) { e.preventDefault(); submitTyped(); });
  q.addEventListener('input', autosize);
  $('.oneriler').addEventListener('click', function(e) {
    var b = e.target.closest('[data-ornek]');
    if (!b || state !== 'idle' || q.value.trim()) return;
    q.value = b.dataset.ornek;
    q.dispatchEvent(new Event('input', {bubbles:true}));
    q.focus();
  });
  q.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!sendBtn.disabled) submitTyped(); }
  });
  function pickSector(i) {
    if (state === 'speaking') stopSpeaking();
    if (state !== 'idle') return;
    ask("OSTİM'de " + SECTORS[i][1] + ' alanında hangi firmalar var?', false, false);
  }

  /* ---------- sesli okuma ---------- */
  // Doğal sesler önce: Edge'in "Natural" sesleri, macOS/iOS'ta indirilen Premium ve Gelişmiş sesler; yoksa ilk Türkçe ses
  function voiceScore(v) {
    var n = (v.name + ' ' + (v.voiceURI || '')).toLowerCase();
    return (/natural/.test(n) ? 8 : /premium/.test(n) ? 6 : /enhanced|geliştirilmiş|gelişmiş/.test(n) ? 5 : /online|google|siri/.test(n) ? 3 : 0)
      + (/emel/.test(n) ? 1 : 0) - (/compact|espeak/.test(n) ? 1 : 0);
  }
  function pickVoice(dil) {
    var vs = window.speechSynthesis ? speechSynthesis.getVoices() : [], on = (dil || 'tr').toLowerCase();
    return vs.filter(function (v) { return (v.lang || '').toLowerCase().replace('_', '-').indexOf(on) === 0; })
      .sort(function (x, y) { return voiceScore(y) - voiceScore(x); })[0] || null;
  }
  // Kısaltmalar nokta yüzünden kesik okunmasın
  var OKUNUS = [[/Öğr\.\s*Üyesi/g, 'Öğretim Üyesi'], [/Öğr\.\s*Gör\./g, 'Öğretim Görevlisi'], [/Arş\.\s*Gör\./g, 'Araştırma Görevlisi'],
    [/Prof\./g, 'Profesör'], [/Doç\./g, 'Doçent'], [/Dr\./g, 'Doktor'], [/Ltd\.?\s*Şti\.?/gi, 'Limited Şirketi'], [/A\.\s?Ş\.?/g, 'Anonim Şirketi'],
    [/San\.\s*(?:ve|Ve)\s*Tic\./g, 'Sanayi ve Ticaret'], [/Müh\./g, 'Mühendislik'], [/https?:\/\/\S+/g, ''], [/[*_#`|]/g, ' ']];
  function okunur(t) { return OKUNUS.reduce(function (x, k) { return x.replace(k[0], k[1]); }, t).replace(/[ \t]+/g, ' ').trim(); }
  if (window.speechSynthesis) speechSynthesis.onvoiceschanged = pickVoice;
  function tarayiciOku(text, dil) {                 // yedek ve yabancı diller: tarayıcının kendi sesi
    if (!window.speechSynthesis) { setState('idle'); showNote('Bu tarayıcı yazıyı sesli okuyamıyor.'); return; }
    speechSynthesis.cancel();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = DIL_YER[dil] || 'tr-TR';
    var v = pickVoice(dil); if (v) u.voice = v;
    u.onboundary = function () { speakPulse = 1; };
    u.onend = u.onerror = function () { if (state === 'speaking') setState('idle'); };
    setState('speaking');
    speechSynthesis.speak(u);
  }
  // Metin cümlelere bölünür: ilk parça kısa (ses hemen başlasın), sonrakiler en çok 220 harf
  function parcala(t) {
    var o = [], c = '';
    t = t.replace(/^\s*(\d{1,2})[.)]\s+/gm, '$1, ');          // liste numarası adından kopmasın
    t = t.replace(/([^.!?:;,\s])\s*\n+\s*/g, '$1. ').replace(/\s+/g, ' ').trim();     // satır sonu = nefes
    (t.match(/[^.!?\n]+(?:[.!?]+(?=\s|$)|[.!?]+|\n+|$)/g) || [t]).forEach(function (p) {
      if (c && (c + p).length > (o.length ? 180 : 45) && c.trim().length > 12 && /[\s.!?]$/.test(c)) { o.push(c.trim()); c = ''; }
      c += p;
      while (c.length > 350) { var k = c.lastIndexOf(' ', 300); if (k < 1) k = 300; o.push(c.slice(0, k).trim()); c = c.slice(k); }
    });
    if (c.trim()) o.push(c.trim());
    return o.filter(function (x) { return /[0-9a-zçğıöşü]/i.test(x); });
  }
  var okuma = null;
  function speak(text, dil) {
    stopSpeaking();
    if (dil && dil !== 'tr') { tarayiciOku(text.replace(/https?:\/\/\S+/g, '').trim(), dil); return; }   // sunucu sesi yalnız Türkçe
    var temiz = okunur(text), ps = parcala(temiz), AC = window.AudioContext || window.webkitAudioContext;
    if (!ps.length) { setState('idle'); return; }
    if (!AC || !window.fetch || !window.AbortController) { tarayiciOku(temiz); return; }
    audio.ctx = audio.ctx || new AC();
    var ctx = audio.ctx, o = okuma = { iptal: new AbortController(), src: null, zaman: 0 };
    var acildi = ctx.state === 'running' ? Promise.resolve() : Promise.race([ctx.resume(), new Promise(function (r, red) { setTimeout(red, 2000); })]);
    function getir(i) {
      if (i >= ps.length) return null;
      var f = new FormData(); f.append('metin', ps[i]);
      var p = fetch('/api/ses', { method: 'POST', body: f, signal: o.iptal.signal }).then(function (r) {
        if (!r.ok) throw new Error('ses ' + r.status);
        return r.arrayBuffer();
      }).then(function (b) { return new Promise(function (ok, red) { ctx.decodeAudioData(b, ok, red); }); });
      p.catch(function () {});
      return p;
    }
    function cal(i, bekleyen) {
      if (okuma !== o) return;
      var sure = setTimeout(function () { yedek(i); }, 20000);
      Promise.all([bekleyen, acildi]).then(function (r) {
        clearTimeout(sure);
        if (okuma !== o) return;
        var sonraki = getir(i + 1), src = o.src = ctx.createBufferSource(), an = ctx.createAnalyser(), d = new Uint8Array(256);
        an.fftSize = 256;
        src.buffer = r[0]; src.connect(an); an.connect(ctx.destination);
        clearInterval(o.zaman);
        o.zaman = setInterval(function () {            // ekrandaki hareket gerçek sesi izler
          an.getByteTimeDomainData(d);
          for (var k = 0, m = 0; k < an.fftSize; k++) m = Math.max(m, Math.abs(d[k] - 128));
          speakPulse = Math.max(speakPulse, Math.min(1, m / 70));
        }, 50);
        src.onended = function () {
          if (okuma !== o) return;
          clearInterval(o.zaman);
          if (sonraki) cal(i + 1, sonraki); else { okuma = null; setState('idle'); }
        };
        src.start();
      }).catch(function () { clearTimeout(sure); yedek(i); });
    }
    function yedek(i) {
      if (okuma !== o) return;
      clearInterval(o.zaman); o.iptal.abort(); okuma = null;
      tarayiciOku(ps.slice(i).join(' '));
    }
    setState('speaking');
    cal(0, getir(0));
  }
  function stopSpeaking() {
    var o = okuma; okuma = null;
    if (o) { clearInterval(o.zaman); o.iptal.abort(); if (o.src) { try { o.src.stop(); } catch (e) {} } }
    if (window.speechSynthesis) speechSynthesis.cancel();
    if (state === 'speaking') setState('idle');
  }

  /* ---------- dil seçimi (çok dilli sohbet) ---------- */
  var DIL_YER = { tr: 'tr-TR', en: 'en-US', de: 'de-DE', fr: 'fr-FR', es: 'es-ES', it: 'it-IT', pt: 'pt-PT', ru: 'ru-RU', ar: 'ar-SA',
    ja: 'ja-JP', ko: 'ko-KR', zh: 'zh-CN', hi: 'hi-IN', ur: 'ur-PK', hr: 'hr-HR', et: 'et-EE', bs: 'bs-BA' };
  var DIL = 'tr';
  try { DIL = localStorage.getItem('ostim-dil') || 'tr'; } catch (e) {}
  if (!DIL_YER[DIL]) DIL = 'tr';
  var dilSec = document.getElementById('dil');
  if (dilSec) {
    dilSec.value = DIL;
    dilSec.addEventListener('change', function () {
      DIL = dilSec.value;
      try { localStorage.setItem('ostim-dil', DIL); } catch (e) {}
    });
  }

  /* ---------- mikrofon ---------- */
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function releaseMic() {
    if (audio.stream) { audio.stream.getTracks().forEach(function (t) { t.stop(); }); audio.stream = null; }
    audio.an = null;
  }
  async function startListening() {
    hideNote();
    if (!SR) { showNote('Bu tarayıcı sesi yazıya çeviremiyor. Chrome, Edge ya da Safari ile aç veya sorunu yaz.'); return; }
    if (!window.isSecureContext || !navigator.mediaDevices) { showNote('Mikrofon sadece güvenli bağlantıda (https) açılıyor.'); return; }
    try {
      audio.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      showNote('Mikrofon izni yok. Adres çubuğundaki mikrofon simgesinden izin ver, sonra tekrar bas.');
      return;
    }
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      audio.ctx = audio.ctx || new AC();
      if (audio.ctx.state === 'suspended') await audio.ctx.resume();
      var src = audio.ctx.createMediaStreamSource(audio.stream);
      audio.an = audio.ctx.createAnalyser(); audio.an.fftSize = 256; audio.an.smoothingTimeConstant = 0.7;
      audio.data = new Uint8Array(audio.an.frequencyBinCount);
      src.connect(audio.an);
    } catch (e) { audio.an = null; }

    draft = q.value.trim(); heard = ''; heardAt = listenStart = performance.now();
    rec = new SR();
    rec.lang = DIL_YER[DIL] || 'tr-TR'; rec.interimResults = true; rec.continuous = true;
    rec.onresult = function (e) {
      var t = '';
      for (var i = 0; i < e.results.length; i++) t += e.results[i][0].transcript;
      heard = t.trim(); heardAt = performance.now();
      q.value = (draft ? draft + ' ' : '') + heard; autosize();
    };
    rec.onerror = function (e) {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { cancelListening(); showNote('Ses tanıma izni verilmedi. Sorunu yazarak sorabilirsin.'); }
    };
    rec.onend = function () { if (state === 'listening') stopListening(); };
    setState('listening');
    try { rec.start(); } catch (e) { /* zaten çalışıyor */ }
    clearInterval(listenTimer);
    listenTimer = setInterval(function () {        // 15 sn ya da 2 sn sessizlik: gönder
      var n = performance.now();
      if (n - listenStart > 15000 || (heard && n - heardAt > 2000)) stopListening();
    }, 200);
  }
  async function stopListening() {
    if (state !== 'listening') return;
    clearInterval(listenTimer);
    if (rec) { rec.onend = null; try { rec.stop(); } catch (e) {} }
    releaseMic();
    setState('thinking');
    await new Promise(function (r) { setTimeout(r, 450); });   // son kelimeler yazıya dönsün
    if (rec) { rec.onresult = null; rec.onerror = null; rec = null; }
    if (!heard) {
      setState('idle'); q.value = draft; autosize(); hammerReq = true;
      showNote('Ses duyulmadı. Tekrar mikrofona bas ya da sorunu yaz.');
      return;
    }
    ask(q.value, true, true, true);
  }
  function cancelListening() {
    if (state !== 'listening') return;
    clearInterval(listenTimer);
    if (rec) { rec.onend = null; rec.onresult = null; rec.onerror = null; try { rec.abort(); } catch (e) {} rec = null; }
    releaseMic(); q.value = draft; autosize(); setState('idle');
  }
  micBtn.addEventListener('click', function () {
    if (state === 'listening') stopListening();
    else if (state === 'speaking') stopSpeaking();
    else if (state === 'idle') startListening();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (state === 'listening') cancelListening();
    else if (state === 'speaking') stopSpeaking();
  });
  document.addEventListener('visibilitychange', function () { if (document.hidden) cancelListening(); });

  /* ---------- ses şiddeti: çiviler ekolayzır gibi ---------- */
  function sampleAudio(dt, t) {
    var target = 0, i;
    if (state === 'listening' && audio.an) {
      audio.an.getByteFrequencyData(audio.data);
      var sum = 0;
      for (i = 0; i < 6; i++) {                   // 6 bant, aynalı 12 çivi
        var a = 0, from = 1 + i * 7;
        for (var k = from; k < from + 7; k++) a += audio.data[k];
        var v = Math.min(1, Math.pow(a / (7 * 255), 1.2) * 2.2);
        ring[i] = v; ring[NAILS - 1 - i] = v; sum += v;
      }
      target = Math.min(1, sum / 6 * 1.6);
    } else if (state === 'listening' && preview) {
      for (i = 0; i < 6; i++) { ring[i] = ring[NAILS - 1 - i] = 0.35 + 0.35 * Math.sin(t * 7 + i * 1.3); }
      target = 0.5;
    } else {
      for (i = 0; i < NAILS; i++) ring[i] *= Math.pow(0.02, dt);
    }
    if (state === 'speaking') { speakPulse = Math.max(0, speakPulse - dt * 2.2); target = 0.25 + speakPulse * 0.5; }
    level += (target - level) * Math.min(1, dt * 10);
    body.style.setProperty('--lv', reduced ? (state === 'listening' ? '0.5' : '0') : level.toFixed(3));
  }

  /* ---------- 3D sahne ---------- */
  var FONT_URL = 'https://cdn.jsdelivr.net/npm/three@0.160.0/examples/fonts/helvetiker_bold.typeface.json';
  var POS = [0, 1, 4, 5, 6, 7, 8, 9, 10, 11];      // 2 ve 3 boş: logodaki gibi "S" oraya oturur
  var ORDER = [2, 3, 4, 5, 6, 7, 8, 9, 0, 1];      // çekiç sırası: S'nin altından başlar, saat yönünde döner
  var STAG = 0.11;

  function makeScene(canvas) {
    var T = window.THREE;
    if (!T) return null;
    var renderer;
    try { renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true }); } catch (e) { return null; }
    var small = Math.min(innerWidth, innerHeight) < 700;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, small ? 1.5 : 2));
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap;

    var RED = 0xe31d1a, INK = 0x231f20, EL = 0.99;
    var scene = new T.Scene();
    var cam = new T.PerspectiveCamera(30, 1, 0.1, 200);
    scene.add(new T.HemisphereLight(0xffffff, 0xc9ccd1, 1.5));
    var key = new T.DirectionalLight(0xffffff, 2.6);
    key.position.set(-6, 10, 7); key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    var sc = key.shadow.camera; sc.left = -10; sc.right = 10; sc.top = 10; sc.bottom = -10; sc.near = 1; sc.far = 40;
    key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; key.shadow.radius = 4;
    scene.add(key); scene.add(key.target);
    var fill = new T.DirectionalLight(0xffe2e0, 0.6); fill.position.set(7, 4, -5); scene.add(fill);
    var floor = new T.Mesh(new T.PlaneGeometry(80, 80), new T.ShadowMaterial({ opacity: 0.16 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

    var tab = new T.Group(); scene.add(tab);
    var steel = new T.MeshStandardMaterial({ color: 0xc9ccd1, roughness: 0.28, metalness: 0.75 });
    var ink = new T.MeshStandardMaterial({ color: INK, roughness: 0.5, metalness: 0.15 });
    function redM() { return new T.MeshStandardMaterial({ color: RED, roughness: 0.42, metalness: 0.08 }); }
    var i, k, j;

    // göbek: dişli
    var TEETH = 28, hubS = new T.Shape(), st = Math.PI * 2 / TEETH;
    function pt(r, a2, first) { var x = Math.cos(a2) * r, y = Math.sin(a2) * r; if (first) hubS.moveTo(x, y); else hubS.lineTo(x, y); }
    for (k = 0; k < TEETH; k++) { var a0 = k * st; pt(1.6, a0 + st * 0.05, k === 0); pt(1.78, a0 + st * 0.28); pt(1.78, a0 + st * 0.62); pt(1.6, a0 + st * 0.85); }
    var hole = new T.Path(); hole.absarc(0, 0, 1.24, 0, Math.PI * 2, true); hubS.holes.push(hole);
    var hubG = new T.ExtrudeGeometry(hubS, { depth: 0.56, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.03, bevelSegments: 2, curveSegments: 72 });
    hubG.rotateX(-Math.PI / 2); hubG.translate(0, 0.03, 0);
    var hub = new T.Mesh(hubG, redM()); hub.castShadow = true; hub.receiveShadow = true; tab.add(hub);

    // çiviler: kırmızı dilim + çelik çivi başı + altında çelik gövde
    var RI = 1.9, RO = 2.9, NH = 0.42, SLOT = 0.085, HALF = Math.PI / NAILS, RC = (RI + RO) / 2;
    var ns = new T.Shape(), ao = HALF - Math.asin(SLOT / RO), ai = HALF - Math.asin(SLOT / RI);
    ns.moveTo(RI * Math.cos(-ai) - RC, RI * Math.sin(-ai));
    ns.lineTo(RO * Math.cos(-ao) - RC, RO * Math.sin(-ao));
    ns.absarc(-RC, 0, RO, -ao, ao, false);
    ns.lineTo(RI * Math.cos(ai) - RC, RI * Math.sin(ai));
    ns.absarc(-RC, 0, RI, ai, -ai, true);
    var nailG = new T.ExtrudeGeometry(ns, { depth: NH, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 2, curveSegments: 12 });
    nailG.rotateX(-Math.PI / 2); nailG.translate(0, 0.03, 0);
    var shankG = new T.CylinderGeometry(0.075, 0.075, 1, 20); shankG.translate(0, 0.5, 0);
    var capG = new T.CylinderGeometry(0.27, 0.27, 0.12, 32), capG2 = new T.CylinderGeometry(0.1, 0.1, 0.02, 20), dark = new T.MeshStandardMaterial({ color: 0x5e5a5c, roughness: 0.4, metalness: 0.6 });
    var flashG = new T.RingGeometry(0.4, 0.5, 48); flashG.rotateX(-Math.PI / 2);
    var nails = [], hits = [];
    for (j = 0; j < POS.length; j++) {
      var mid = -Math.PI / 2 + (POS[j] + 0.5) * 2 * HALF;
      var piv = new T.Group(); piv.rotation.y = -mid; tab.add(piv);
      var mat = new T.MeshStandardMaterial({ color: RED, roughness: 0.42, metalness: 0.08, emissive: RED, emissiveIntensity: 0 });
      var m = new T.Mesh(nailG, mat); m.position.x = RC; m.castShadow = true; m.receiveShadow = true; m.userData.i = j; piv.add(m);
      var cap = new T.Mesh(capG, steel); cap.position.y = NH + 0.12; cap.castShadow = true; m.add(cap);
      var dot = new T.Mesh(capG2, dark); dot.position.y = 0.065; cap.add(dot);
      var sh = new T.Mesh(shankG, steel); sh.position.x = RC; sh.castShadow = true; sh.visible = false; piv.add(sh);
      var fl = new T.Mesh(flashG, new T.MeshBasicMaterial({ color: RED, transparent: true, opacity: 0, depthWrite: false }));
      fl.position.set(RC, 0.006, 0); piv.add(fl);
      nails.push({ pos: POS[j], mid: mid, m: m, sh: sh, fl: fl, mat: mat, p: reduced ? 0 : 2.4, v: 0, mode: 0, slamAt: 0, flash: 0 });
      hits.push(m);
    }

    // çekiç: cevap gelince çivileri tek tek çakar
    var hm = new T.Group(); hm.visible = false; tab.add(hm);
    var arm = new T.Group(); arm.position.set(RC + 1.85, 1.15, 0); hm.add(arm);
    var handle = new T.Mesh(new T.CylinderGeometry(0.09, 0.1, 1.9, 16), ink); handle.rotation.z = Math.PI / 2; handle.position.x = -0.95; handle.castShadow = true; arm.add(handle);
    var grip = new T.Mesh(new T.CylinderGeometry(0.12, 0.12, 0.6, 16), redM()); grip.rotation.z = Math.PI / 2; grip.position.x = -0.2; arm.add(grip);
    var hhead = new T.Mesh(new T.BoxGeometry(0.48, 1.0, 0.52), steel); hhead.position.x = -1.85; hhead.castShadow = true; arm.add(hhead);
    var hseq = null;

    // dünya: fabrikalarla dolu, Ankara'da bir çivi
    var GR = 1.2, up = new T.Vector3(0, 1, 0);
    var globe = new T.Group(); globe.position.y = 1.55; tab.add(globe);
    var axis = new T.Group(); axis.rotation.z = 0.41; globe.add(axis);
    var spinG = new T.Group(); axis.add(spinG);
    var ball = new T.Mesh(new T.SphereGeometry(GR, 64, 48), new T.MeshStandardMaterial({ color: 0xffffff, roughness: 0.62, metalness: 0 }));
    ball.castShadow = true; spinG.add(ball);
    var gl = [], R2 = GR * 1.003;
    [-60, -30, 30, 60].forEach(function (lat) {
      var y = Math.sin(lat * Math.PI / 180) * R2, rr = Math.cos(lat * Math.PI / 180) * R2;
      for (var q2 = 0; q2 < 96; q2++) {
        var b0 = q2 / 96 * Math.PI * 2, b1 = (q2 + 1) / 96 * Math.PI * 2;
        gl.push(Math.cos(b0) * rr, y, Math.sin(b0) * rr, Math.cos(b1) * rr, y, Math.sin(b1) * rr);
      }
    });
    for (k = 0; k < 12; k++) {
      var lon = k / 12 * Math.PI * 2;
      for (j = 0; j < 48; j++) {
        var t0 = -Math.PI / 2 + j / 48 * Math.PI, t1 = t0 + Math.PI / 48;
        gl.push(Math.cos(t0) * Math.cos(lon) * R2, Math.sin(t0) * R2, Math.cos(t0) * Math.sin(lon) * R2,
                Math.cos(t1) * Math.cos(lon) * R2, Math.sin(t1) * R2, Math.cos(t1) * Math.sin(lon) * R2);
      }
    }
    var glG = new T.BufferGeometry(); glG.setAttribute('position', new T.Float32BufferAttribute(gl, 3));
    spinG.add(new T.LineSegments(glG, new T.LineBasicMaterial({ color: INK, transparent: true, opacity: 0.16 })));
    var eq = new T.Mesh(new T.TorusGeometry(GR * 1.004, 0.014, 6, 128), new T.MeshBasicMaterial({ color: RED }));
    eq.rotation.x = Math.PI / 2; spinG.add(eq);
    var fs = new T.Shape();
    [[-0.5, 0], [0.5, 0], [0.5, 1.1], [0.34, 1.1], [0.34, 0.5], [0.06, 0.78], [0.06, 0.5], [-0.22, 0.78], [-0.22, 0.5], [-0.5, 0.78]]
      .forEach(function (pp, n) { if (n) fs.lineTo(pp[0], pp[1]); else fs.moveTo(pp[0], pp[1]); });
    var facG = new T.ExtrudeGeometry(fs, { depth: 0.55, bevelEnabled: false }); facG.translate(0, 0, -0.275);
    var FN = small ? 90 : 130, cand = 700, placed = 0, GA = Math.PI * (3 - Math.sqrt(5));
    var fac = new T.InstancedMesh(facG, new T.MeshStandardMaterial({ color: INK, roughness: 0.55, metalness: 0.1 }), FN);
    var nrm = new T.Vector3(), qa = new T.Quaternion(), qb = new T.Quaternion(), mtx = new T.Matrix4(), sv = new T.Vector3(), pv = new T.Vector3();
    for (k = 0; k < cand && placed < FN; k++) {
      var yy = 1 - (k + 0.5) / cand * 2, rr2 = Math.sqrt(1 - yy * yy), th = GA * k;
      nrm.set(Math.cos(th) * rr2, yy, Math.sin(th) * rr2);
      var score = Math.sin(nrm.x * 3.1 + 1.3) + Math.sin(nrm.y * 2.7 + 0.4) + Math.sin(nrm.z * 3.7 + 2.1);
      if (score < -0.2 || Math.abs(yy) > 0.92) continue;
      qa.setFromUnitVectors(up, nrm); qb.setFromAxisAngle(up, Math.random() * Math.PI * 2); qa.multiply(qb);
      var s = 0.075 + Math.random() * 0.045; sv.set(s, s * (0.85 + Math.random() * 0.4), s);
      pv.copy(nrm).multiplyScalar(GR * 0.995);
      mtx.compose(pv, qa, sv); fac.setMatrixAt(placed++, mtx);
    }
    fac.count = placed; fac.instanceMatrix.needsUpdate = true; spinG.add(fac);
    var la = 39.93 * Math.PI / 180, lo = 32.86 * Math.PI / 180;
    var ank = new T.Vector3(Math.cos(la) * Math.cos(lo), Math.sin(la), -Math.cos(la) * Math.sin(lo));
    var pin = new T.Group(); pin.quaternion.setFromUnitVectors(up, ank); pin.position.copy(ank).multiplyScalar(GR); spinG.add(pin);
    var stem = new T.Mesh(new T.CylinderGeometry(0.02, 0.02, 0.36, 10), steel); stem.position.y = 0.18; pin.add(stem);
    var phead = new T.Mesh(new T.CylinderGeometry(0.1, 0.1, 0.05, 28), new T.MeshStandardMaterial({ color: RED, roughness: 0.4 }));
    phead.position.y = 0.38; pin.add(phead);

    // STİM: logodaki gibi O'nun boşluğuna oturur. İ siyah, noktası parlayan yapay zekâ yıldızı.
    var letters = new T.Group(); letters.visible = false; scene.add(letters);   // STİM sabit, dönmez
    var LH = 2.5, LW = 0, lettersOn = false, grow = 0, starG = null, star = null, star2 = null, starGlow = 0, starSpin = 0, sl = 1;
    fetch(FONT_URL).then(function (r) { return r.json(); }).then(function (font) {
      var res = font.resolution || 1000, x = 0, list = [];
      function glyph(c) {
        var g = font.glyphs[c]; if (!g) return null;
        var path = new T.ShapePath(), o = g.o.split(' '), f = 1 / res, n = 0;
        while (n < o.length) {
          var act = o[n++];
          if (act === 'm') { path.moveTo(o[n++] * f, o[n++] * f); }
          else if (act === 'l') { path.lineTo(o[n++] * f, o[n++] * f); }
          else if (act === 'q') { var ex = o[n++] * f, ey = o[n++] * f, cx = o[n++] * f, cy = o[n++] * f; path.quadraticCurveTo(cx, cy, ex, ey); }
          else if (act === 'b') { var bx = o[n++] * f, by = o[n++] * f, c1x = o[n++] * f, c1y = o[n++] * f, c2x = o[n++] * f, c2y = o[n++] * f; path.bezierCurveTo(c1x, c1y, c2x, c2y, bx, by); }
        }
        var geo = new T.ExtrudeGeometry(path.toShapes(), { depth: 0.45, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.008, bevelSegments: 2, curveSegments: 10 });
        return { geo: geo, ha: g.ha / res };
      }
      'STIM'.split('').forEach(function (c) { var gg = glyph(c); if (!gg) return; list.push({ c: c, geo: gg.geo, x: x }); x += gg.ha - 0.015; });
      if (list.length < 4) return;
      list[1].geo.computeBoundingBox();
      var kk = LH / list[1].geo.boundingBox.max.y, iMesh = null;
      list.forEach(function (it) {
        it.geo.scale(kk, kk, 1); it.geo.rotateX(-Math.PI / 2); it.geo.translate(0, 0.03, 0);
        var mesh = new T.Mesh(it.geo, redM()); mesh.position.x = it.x * kk;
        mesh.castShadow = true; mesh.receiveShadow = true; letters.add(mesh);
        if (it.c === 'I') iMesh = mesh;
      });
      LW = x * kk;
      iMesh.geometry.computeBoundingBox();
      var bb = iMesh.geometry.boundingBox, icx = iMesh.position.x + (bb.min.x + bb.max.x) / 2;
      // kelime içinde kelime: M'nin yüzünde koyu kırmızı tonla "AI"
      var ga = glyph('A'), gi = glyph('I'), mM = letters.children[3];
      if (ga && gi && mM) {
        mM.geometry.computeBoundingBox();
        var mb = mM.geometry.boundingBox, mcx = mM.position.x + (mb.min.x + mb.max.x) / 2;
        var ai = new T.Group(), ks = 0.9 / 0.72, tw = (ga.ha + gi.ha) * ks, toneM = new T.MeshStandardMaterial({ color: 0x8f0f0d, roughness: 0.5 });
        [[ga, 0], [gi, ga.ha * ks]].forEach(function (it) {
          var gg = it[0].geo; gg.scale(ks, ks, 0.06); gg.rotateX(-Math.PI / 2);
          var mm = new T.Mesh(gg, toneM); mm.position.x = it[1]; ai.add(mm);
        });
        ai.position.set(mcx - tw / 2, 0.49, -LH / 2 + 0.45); letters.add(ai);
      }
      var ss = new T.Shape(), R = 0.5, cc = 0.07;
      ss.moveTo(R, 0); ss.quadraticCurveTo(cc, cc, 0, R); ss.quadraticCurveTo(-cc, cc, -R, 0); ss.quadraticCurveTo(-cc, -cc, 0, -R); ss.quadraticCurveTo(cc, -cc, R, 0);
      var sg = new T.ExtrudeGeometry(ss, { depth: 0.12, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.02, bevelSegments: 2, curveSegments: 16 }); sg.translate(0, 0, -0.06);
      var smat = new T.MeshStandardMaterial({ color: RED, emissive: RED, emissiveIntensity: 0.4, roughness: 0.35 });
      starG = new T.Group(); starG.position.set(icx, 0.85, -(LH + 0.65)); starG.rotation.x = -EL; letters.add(starG);
      star = new T.Mesh(sg, smat); star.castShadow = true; starG.add(star);
      star2 = new T.Mesh(sg, smat); star2.scale.setScalar(0.38); star2.position.set(0.55, 0.5, 0); starG.add(star2);
      lettersOn = true; letters.visible = true; layout();
    }).catch(function () { /* yazı yüklenmezse sadece O kalır */ });

    /* etkileşim */
    var ray = new T.Raycaster(), ptr = new T.Vector2(), ptrIn = false, ptrDirty = false, down = null, moved = false;
    var mouse = { x: 0, y: 0, tx: 0, ty: 0, on: 0, onT: 0 }, dragVel = 0, spin = 0, gspin = 0, think = 0, kick = 0;
    window.addEventListener('pointermove', function (e) {
      mouse.tx = e.clientX / innerWidth * 2 - 1; mouse.ty = -(e.clientY / innerHeight) * 2 + 1;
      if (!mouse.onT) { mouse.x = mouse.tx; mouse.y = mouse.ty; }
      mouse.onT = e.pointerType === 'mouse' ? 1 : 0;
    }, { passive: true });
    document.documentElement.addEventListener('mouseleave', function () { mouse.onT = 0; });
    function setPtr(e) {
      var r = canvas.getBoundingClientRect();
      ptr.set((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ptrIn = true; ptrDirty = true;
    }
    canvas.addEventListener('pointermove', function (e) {
      setPtr(e);
      if (down) {
        if (Math.abs(e.clientX - down.sx) + Math.abs(e.clientY - down.sy) > 6) moved = true;
        dragVel = (e.clientX - down.x) * 0.006; down.x = e.clientX;
      }
    });
    canvas.addEventListener('pointerleave', function () { if (!down) { ptrIn = false; setHover(-1); } });
    canvas.addEventListener('pointerdown', function (e) {
      setPtr(e); pickHover(); down = { x: e.clientX, sx: e.clientX, sy: e.clientY }; moved = false;
      canvas.classList.add('is-drag'); try { canvas.setPointerCapture(e.pointerId); } catch (er) {}
    });
    function endDrag(e) {
      var tap = down && !moved && e.type === 'pointerup';
      down = null; canvas.classList.remove('is-drag');
      if (tap && hover > -1) pickSector(hover);
      if (e.pointerType !== 'mouse') { ptrIn = false; setHover(-1); }
    }
    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', endDrag);
    function setHover(n) {
      if (n === hover) return;
      hover = n; canvas.classList.toggle('is-point', n > -1);
      if (n > -1) tagEl.textContent = SECTORS[n][0];
      tagEl.classList.toggle('is-on', n > -1);
    }
    function pickHover() {
      ray.setFromCamera(ptr, cam);
      var h = ray.intersectObjects(hits, false);
      setHover(h.length ? h[0].object.userData.i : -1);
    }

    /* çerçeve: logo üst şerit ile alt bölüm arasına sığsın */
    var fr = { cy: 0, s: 0, tcy: 0, ts: 0, W: 1, H: 1 }, look = new T.Vector3(0, 0.1, 0), lookT = new T.Vector3(0, 0.1, 0);
    var ext = { x0: -3, x1: 3, z0: -3, z1: 3 };
    function layout() {
      var portrait = fr.W / fr.H < 0.6, compact = body.classList.contains('has-chat');
      if (!lettersOn || compact) ext = { x0: -3, x1: 3, z0: -3, z1: 3 };
      else if (portrait) {
        sl = 5.8 / LW; letters.position.set(-LW * sl / 2, 0, 4.2 + LH * sl);
        ext = { x0: -3, x1: 3, z0: -3, z1: 4.4 + LH * sl };
      } else {
        sl = 1; letters.position.set(2.0, 0, LH / 2);
        ext = { x0: -3, x1: 2.2 + LW, z0: -3, z1: 3 };
      }
      lookT.set((ext.x0 + ext.x1) / 2, 0.1, (ext.z0 + ext.z1) / 2);
      if (!fr.s) look.copy(lookT);
      key.target.position.set(lookT.x, 0, lookT.z); key.position.set(lookT.x - 6, 10, lookT.z + 7);
      var top = topBar.getBoundingClientRect().bottom, bot = dock.getBoundingClientRect().top - 6;
      var yan = compact && getComputedStyle(body).getPropertyValue('--yan-sahne').trim() === '1';
      if (yan) bot = fr.H - Math.min(top, fr.H * 0.12);
      var avail = compact ? Math.max(bot - top, 60) : Math.max(bot - top, fr.H * 0.36);
      var vspan = (ext.z1 - ext.z0) * Math.sin(EL) + 1.5, hspan = ext.x1 - ext.x0 + 0.8;
      fr.ts = Math.min(avail / vspan, fr.W * (yan ? 0.9 : 0.94) / hspan);
      fr.tcy = top + avail / 2;
      if (!fr.s) { fr.s = fr.ts; fr.cy = fr.tcy; }
    }
    function measure() {
      var W = canvas.clientWidth || innerWidth, H = canvas.clientHeight || innerHeight;
      renderer.setSize(W, H, false); fr.W = W; fr.H = H; cam.aspect = W / H;
      layout();
    }
    var ro = new ResizeObserver(measure); ro.observe(canvas); ro.observe(dock);
    new MutationObserver(function () { layout(); }).observe(body, { attributes: true, attributeFilter: ['class'] });
    var kuc = 0;
    measure();

    function hammer(at) {
      for (var n = 0; n < ORDER.length; n++) { var nl = nails[ORDER[n]]; nl.mode = 1; nl.slamAt = at + n * STAG; }
      hseq = { at: at };
    }
    if (!reduced) hammer(performance.now() / 1000 + 0.7);   // açılış: çekiç çivileri yerine çakar
    function ease(c, to, r, dt) { return c + (to - c) * Math.min(1, dt * r); }
    var wp = new T.Vector3();

    return function frame(dt, t) {
      if (hammerReq) { hammerReq = false; if (!reduced) hammer(t + 0.05); }
      if (state === 'thinking' || state === 'listening') {
        for (i = 0; i < nails.length; i++) if (nails[i].mode === 1) nails[i].mode = 0;
        hseq = null;
      }

      // kamera
      fr.s = ease(fr.s, fr.ts, 5, dt); fr.cy = ease(fr.cy, fr.tcy, 5, dt); look.lerp(lookT, Math.min(1, dt * 5));
      mouse.on = ease(mouse.on, reduced ? 0 : mouse.onT, 3, dt);
      mouse.x = ease(mouse.x, mouse.tx, 4, dt); mouse.y = ease(mouse.y, mouse.ty, 4, dt);
      var fov = cam.fov * Math.PI / 180, d = (fr.H / fr.s) / (2 * Math.tan(fov / 2));
      var el = EL + mouse.y * 0.05 * mouse.on, az = mouse.x * 0.1 * mouse.on;
      cam.position.set(look.x + Math.sin(az) * Math.cos(el) * d, look.y + Math.sin(el) * d, look.z + Math.cos(az) * Math.cos(el) * d);
      cam.lookAt(look);
      cam.setViewOffset(fr.W, fr.H, 0, fr.H / 2 - fr.cy, fr.W, fr.H);
      cam.updateProjectionMatrix();

      if (ptrIn && !down && ptrDirty) { ptrDirty = false; pickHover(); }

      // çiviler
      for (i = 0; i < nails.length; i++) {
        var n = nails[i], tgt = 0, ks = 90, cs = 13, ps = n.pos;
        if (n.mode === 1 && t >= n.slamAt) { n.mode = 2; n.v = -10; n.flash = 1; kick = 1; }
        if (n.mode === 2) {
          ks = 900; cs = 30;
          if (Math.abs(n.p) < 0.004 && Math.abs(n.v) < 0.05) n.mode = 0;
        } else if (n.mode === 0) {
          if (state === 'thinking') tgt = reduced ? 0.5 : 0.55 + 0.42 * Math.max(0, Math.sin(t * 5 - ps * Math.PI / 6));
          else if (state === 'listening') tgt = 0.06 + ring[ps] * 0.95;
          else if (state === 'speaking') tgt = 0.04 + (0.1 + speakPulse * 0.22) * (0.5 + 0.5 * Math.sin(t * 6 - ps * 0.9));
          else tgt = (i === hover ? 0.36 : 0) + (reduced ? 0 : 0.025 * (0.5 + 0.5 * Math.sin(t * 1.5 - ps * 0.52)));
        }
        if (n.mode !== 1) {
          var steps = Math.max(1, Math.ceil(dt / 0.004)), h = dt / steps;
          for (k = 0; k < steps; k++) { n.v += (ks * (tgt - n.p) - cs * n.v) * h; n.p += n.v * h; }
          if (n.p < -0.05) { n.p = -0.05; if (n.v < 0) n.v = 0; }
        }
        var lift = Math.max(0, n.p) * 0.85, o = Math.min(Math.max(n.p, 0), 1);
        n.m.position.y = n.p < 0 ? n.p * 0.6 : lift;
        n.m.position.x = RC + o * 0.22;
        n.m.rotation.z = o * 0.3;
        n.sh.visible = lift > 0.02;
        if (n.sh.visible) { n.sh.scale.y = lift + 0.02; n.sh.position.x = RC + o * 0.22; }
        n.mat.emissiveIntensity = ease(n.mat.emissiveIntensity, i === hover && state === 'idle' ? 0.22 : 0, 10, dt);
        if (n.flash > 0) {
          n.flash = Math.max(0, n.flash - dt * 2.2);
          n.fl.scale.setScalar(1 + (1 - n.flash) * 1.4); n.fl.material.opacity = n.flash * 0.55;
        }
      }

      // çekiç
      if (hseq) {
        var u = (t - hseq.at) / STAG, N = ORDER.length, ang, sw, sc2 = 1;
        if (u < 0) { ang = nails[ORDER[0]].mid; sw = -0.9 * Math.min(1, -u / 2); sc2 = Math.max(0, 1 + u / 4); }
        else if (u <= N - 1) {
          var jj = Math.floor(u), f = u - jj, a1 = nails[ORDER[jj]].mid, a2 = nails[ORDER[Math.min(N - 1, jj + 1)]].mid;
          if (a2 < a1) a2 += Math.PI * 2;
          ang = a1 + (a2 - a1) * (f * f * (3 - 2 * f)); sw = -0.9 * Math.sin(Math.PI * f);
        } else {
          var f2 = u - (N - 1); ang = nails[ORDER[N - 1]].mid; sw = -0.9 * Math.min(1, f2 / 2); sc2 = Math.max(0, 1 - (f2 - 2) / 3);
          if (f2 > 5) hseq = null;
        }
        hm.visible = !!hseq; hm.rotation.y = -ang; arm.rotation.z = sw; hm.scale.setScalar(Math.max(0.001, sc2));
      } else { hm.visible = true; hm.scale.setScalar(1); hm.rotation.y = -(Math.PI * 0.75); arm.rotation.z = reduced ? -0.3 : -0.32 - 0.08 * Math.sin(t * 2); }

      // tabla: sürükleyince döner, bırakınca logo yine düz durur
      if (!down) { dragVel *= Math.pow(0.04, dt); spin = ease(spin + dragVel, 0, 1.6, dt); } else spin += dragVel;
      tab.rotation.y = spin;
      hub.rotation.y += (reduced ? 0 : state === 'thinking' ? 1.6 : 0.08) * dt;
      gspin += (reduced ? 0 : state === 'thinking' ? 1.2 : state === 'speaking' ? 0.4 : 0.22) * dt;
      spinG.rotation.y = gspin;

      // dünya
      think = ease(think, state === 'thinking' && !reduced ? 1 : 0, 3, dt);
      kick *= Math.exp(-dt * 9);
      globe.position.y = 1.55 + (reduced ? 0 : Math.sin(t * 1.3) * 0.035) + think * 0.22 - kick * 0.08;
      axis.rotation.z = 0.41 + Math.sin(t * 2.6) * 0.17 * think;
      axis.rotation.x = Math.cos(t * 2.1) * 0.17 * think;
      globe.scale.setScalar(1 + level * 0.05 + kick * 0.025);

      // yazı ve yapay zekâ yıldızı
      if (lettersOn) {
        grow = ease(grow, 1, 4, dt); letters.scale.set(sl, sl * Math.max(0.01, grow), sl);
        kuc = ease(kuc, body.classList.contains('has-chat') ? 1 : 0, reduced ? 50 : 3.2, dt);
        letters.visible = kuc < 0.985;
        letters.children.forEach(function (ch, j) {
          var pp = Math.min(1, Math.max(0, kuc * 1.7 - j * 0.12)), e2 = pp * pp * (2.7 * pp - 1.7);
          ch.scale.setScalar(Math.max(0.001, 1 - e2)); ch.position.y = (ch.userData.y0 == null ? (ch.userData.y0 = ch.position.y) : ch.userData.y0) - pp * 1.2;
        });
        var gw = state === 'thinking' ? 1 : state === 'listening' ? 0.4 + level : state === 'speaking' ? 0.5 + speakPulse * 0.5 : 0.2;
        starGlow = ease(starGlow, gw, 6, dt);
        star.material.emissiveIntensity = 0.3 + starGlow * 1.3;
        starSpin += dt * (reduced ? 0 : state === 'thinking' ? 4 : 0.7);
        star.rotation.z = starSpin; star2.rotation.z = -starSpin * 1.4;
        starG.scale.setScalar((1 + (reduced ? 0 : Math.sin(t * 3) * 0.04) + starGlow * 0.15) * Math.max(0.001, 1 - kuc));
        starG.position.y = 0.85 + (reduced ? 0 : Math.sin(t * 1.6) * 0.07);
      }

      if (hover > -1) {
        nails[hover].m.getWorldPosition(wp); wp.y += 0.6; wp.project(cam);
        tagEl.style.left = ((wp.x + 1) / 2 * fr.W).toFixed(1) + 'px';
        tagEl.style.top = ((1 - wp.y) / 2 * fr.H).toFixed(1) + 'px';
      }
      renderer.render(scene, cam);
    };
  }

  /* ---------- döngü ---------- */
  var frame = makeScene($('#stage'));
  if (!frame) body.classList.add('no-gl');
  var last = performance.now();
  function loop(now) {
    requestAnimationFrame(loop);
    if (document.hidden) { last = now; return; }
    var dt = Math.min(0.05, (now - last) / 1000); last = now;
    var t = now / 1000;
    sampleAudio(dt, t);
    if (frame) frame(dt, t);
  }
  requestAnimationFrame(loop);
  requestAnimationFrame(function () { body.classList.remove('is-loading'); });

  /* ---------- geçmiş ve hesap ---------- */
  function apiJ(url, opt) {
    return fetch(url, opt).then(function (r) { return r.json().catch(function () { return null; }).then(function (j) {
      if (!r.ok) throw new Error(j && (typeof j.detail === 'string' ? j.detail : j.detail && j.detail.mesaj) || 'İstek başarısız (' + r.status + ').');
      return j; }); });
  }
  function postJ(url, o) { var fd = new FormData(); Object.keys(o || {}).forEach(function (k) { fd.append(k, o[k]); }); return apiJ(url, { method: 'POST', body: fd }); }
  var gec = $('#gecmis'), gDug = $('#gec-dug'), gListe = $('#g-liste'), gAlt = $('#g-alt'), uye = $('#uye');
  function esc(t) { return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function once(ts) { var d = Date.now() / 1000 - ts; return d < 3600 ? Math.max(1, Math.round(d / 60)) + ' dk' : d < 86400 ? Math.round(d / 3600) + ' sa' : Math.round(d / 86400) + ' gün'; }
  function gecAc(ac) {
    body.classList.toggle('gecmis-acik', ac); gDug.setAttribute('aria-expanded', ac ? 'true' : 'false');
    try { if (innerWidth > 900) localStorage.setItem('ostim-gecmis', ac ? '1' : '0'); } catch (e) {}
  }
  gDug.addEventListener('click', function () { gecAc(!body.classList.contains('gecmis-acik')); });
  $('#g-perde').addEventListener('click', function () { gecAc(false); });
  function altCiz() {
    gAlt.innerHTML = UYE ? '<div class="g-kim"><span class="g-av">' + esc((UYE.ad || '?')[0] + (UYE.soyad || '')[0]) + '</span><div><b>' + esc(UYE.ad + ' ' + UYE.soyad) + '</b><small>' + esc(UYE.eposta) + '</small></div></div><div class="g-eylem"><button type="button" id="g-cikis">Çıkış yap</button><button type="button" id="g-sil" class="g-tehlike">Hesabı sil</button></div>'
      : '<p class="g-misafir">Misafir olarak ' + (KALAN == null ? 3 : KALAN) + ' soru hakkın var. Hesap açınca sınırsız sorarsın, sohbetlerin saklanır.</p><div class="g-eylem"><button type="button" class="g-ana" id="g-kayit">Hesap aç</button><button type="button" id="g-giris">Giriş yap</button></div>';
    var x;
    if ((x = $('#g-kayit'))) x.onclick = function () { uyeAc('kayit'); };
    if ((x = $('#g-giris'))) x.onclick = function () { uyeAc('giris'); };
    if ((x = $('#g-cikis'))) x.onclick = function () { postJ('/api/uye/cikis').then(function () { UYE = null; SOHBET = ''; yeniSohbet(); benYukle(); }); };
    if ((x = $('#g-sil'))) x.onclick = function () { uyeAc('sil'); };
  }
  function gecmisYukle() {
    apiJ('/api/sohbetler').then(function (l) {
      gListe.innerHTML = (l || []).map(function (c) { return '<li class="' + (c.id === SOHBET ? 'on' : '') + '"><button type="button" class="g-oge" data-sid="' + esc(c.id) + '" title="' + esc(c.son || c.baslik) + '"><b>' + esc(c.baslik) + '</b>' + (c.son && c.son !== c.baslik ? '<span class="g-son">' + esc(c.son) + '</span>' : '') + '<small>' + once(c.guncel) + ' önce, ' + Math.round(c.n / 2) + ' soru</small></button><button type="button" class="g-x g-ad" data-gad="' + esc(c.id) + '" aria-label="Sohbeti yeniden adlandır" title="Yeniden adlandır">' + KALEM_ICON + '</button><button type="button" class="g-x" data-gsil="' + esc(c.id) + '" aria-label="Sohbeti sil">' + X_ICON + '</button></li>'; }).join('')
        || '<li class="g-bos">Henüz sohbet yok. İlk sorunu sor, burada görünsün.</li>';
    }).catch(function () {});
    altCiz();
  }
  function adDuzenle(dug) {
    var li = dug.closest('li'), oge = li.querySelector('.g-oge'), b = oge.querySelector('b'), eski = b.textContent;
    var inp = document.createElement('input');
    inp.className = 'g-ad-giris'; inp.value = eski; inp.maxLength = 120; inp.setAttribute('aria-label', 'Sohbetin yeni adı');
    oge.hidden = true; li.querySelectorAll('.g-x').forEach(function (x) { x.hidden = true; });
    li.insertBefore(inp, oge); inp.focus(); inp.select();
    var bitti = false;
    function kapat() { inp.remove(); oge.hidden = false; li.querySelectorAll('.g-x').forEach(function (x) { x.hidden = false; }); }
    function kaydet() {
      if (bitti) return; bitti = true;
      var yeni = inp.value.replace(/\s+/g, ' ').trim();
      if (!yeni || yeni === eski) { kapat(); return; }
      inp.disabled = true;
      postJ('/api/sohbet/' + encodeURIComponent(dug.dataset.gad) + '/ad', { baslik: yeni })
        .then(function (r) { b.textContent = r.baslik; kapat(); }, function (h) { kapat(); alert(h.message); });
    }
    inp.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); kaydet(); }
      else if (e.key === 'Escape') { e.preventDefault(); bitti = true; kapat(); dug.focus(); }
    });
    inp.addEventListener('blur', kaydet);
  }
  function benYukle() { apiJ('/api/uye/ben').then(function (d) { UYE = d.uye; KALAN = d.kalan; gecmisYukle(); }).catch(function () { altCiz(); }); }
  function yeniSohbet() { SOHBET = ''; thread.innerHTML = ''; body.classList.remove('has-chat'); hideNote(); gecmisYukle(); q.focus(); }
  $('#g-yeni').addEventListener('click', function () { yeniSohbet(); if (innerWidth <= 900) gecAc(false); });
  gListe.addEventListener('click', function (e) {
    var ad = e.target.closest('[data-gad]');
    if (ad) { adDuzenle(ad); return; }
    var sl = e.target.closest('[data-gsil]');
    if (sl) { if (!confirm('Bu sohbet silinsin mi?')) return; apiJ('/api/sohbet/' + sl.dataset.gsil, { method: 'DELETE' }).then(function () { if (sl.dataset.gsil === SOHBET) yeniSohbet(); else gecmisYukle(); }); return; }
    var o = e.target.closest('[data-sid]'); if (!o || state !== 'idle') return;
    apiJ('/api/sohbet/' + o.dataset.sid).then(function (d) {
      SOHBET = d.id; thread.innerHTML = '';
      d.mesajlar.forEach(function (m) { if (m.rol === 'kullanici') addMsg('me', m.metin); else renderAnswer(addMsg('bot', ''), m.metin, m.ekler); });
      gecmisYukle(); if (innerWidth <= 900) gecAc(false);
    }).catch(function (er) { showNote(er.message); });
  });
  function uyeSek(t) {
    ['kayit', 'giris', 'sil'].forEach(function (k) { $('#u-' + k).hidden = k !== t; });
    uye.querySelectorAll('[data-usek]').forEach(function (b) { b.classList.toggle('on', b.dataset.usek === t); });
    uye.querySelector('.u-sek').hidden = t === 'sil';
    $('#u-bas').textContent = t === 'kayit' ? 'Ücretsiz hesap aç' : t === 'giris' ? 'Giriş yap' : 'Hesabı sil';
    $('#u-hata').textContent = '';
  }
  function uyeAc(t, mesaj) {
    uyeSek(t); $('#u-not').textContent = mesaj || (t === 'sil' ? '' : 'Sohbetlerin saklansın, sınırsız sor.');
    if (!uye.open) uye.showModal();
    setTimeout(function () { var i = $('#u-' + t + ' input'); if (i) i.focus(); }, 60);
  }
  uye.addEventListener('click', function (e) { if (e.target === uye || e.target.closest('[data-ukapat]')) uye.close(); var b = e.target.closest('[data-usek]'); if (b) uyeSek(b.dataset.usek); });
  function formGonder(id, url, sonra) {
    $(id).addEventListener('submit', function (e) {
      e.preventDefault(); var f = e.target, o = {}, btn = f.querySelector('button[type=submit]');
      Array.prototype.forEach.call(f.elements, function (el) { if (el.name) o[el.name] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value; });
      btn.disabled = true; $('#u-hata').textContent = '';
      postJ(url, o).then(function (d) { btn.disabled = false; f.reset(); uye.close(); sonra(d); })
        .catch(function (er) { btn.disabled = false; $('#u-hata').textContent = er.message; });
    });
  }
  function girdi(d) {
    UYE = d.uye; gecmisYukle();
    if (BEKLEYEN) { var t = BEKLEYEN; BEKLEYEN = ''; q.value = ''; autosize(); ask(t, false, false); }
  }
  formGonder('#u-kayit', '/api/uye/kayit', girdi);
  formGonder('#u-giris', '/api/uye/giris', girdi);
  formGonder('#u-sil', '/api/uye/sil', function () { UYE = null; yeniSohbet(); benYukle(); });
  try { if (innerWidth > 900 && localStorage.getItem('ostim-gecmis') === '1') gecAc(true); } catch (e) {}
  benYukle();

  // önizleme: ?durum=thinking | listening | speaking, ?ornek=1 örnek sohbet
  var ps = new URLSearchParams(location.search), pv = ps.get('durum');
  if (pv && STATUS[pv]) { preview = true; setState(pv); }
  if (ps.get('ornek')) {
    addMsg('me', "OSTİM'de CNC işi yapan firmalar hangileri?");
    renderAnswer(addMsg('bot', ''), "Sorunu aldım. Firma bilgilerini şu an yüklüyorum. Hazır olunca OSTİM'de kim ne üretiyor, hangi firma hangi işi yapıyor, anlatacağım.");
  }
  setState(state);
})();
