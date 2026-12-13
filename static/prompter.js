// EDU-AI Teleprompter mit Aufnahme. Wird von app.py über window.Prompter gesteuert.
(function () {
  const LS = 'eduai-prompter';
  const state = {
    settings: Object.assign({ wpm: 140, font: 48, mirror: false, countdown: 3, device: '' },
      JSON.parse(localStorage.getItem(LS) || '{}')),
    project: null, key: null, words: 0,
    stream: null, ctx: null, analyser: null, recorder: null, chunks: [],
    recording: false, scrolling: false, pos: 0, lastT: 0, startT: 0, peakHold: -90,
  };
  const $ = (id) => document.getElementById(id);
  const save = () => localStorage.setItem(LS, JSON.stringify(state.settings));

  function build(root) {
    root.innerHTML = `
      <div class="pp-bar">
        <label>Mikrofon <select id="pp-dev"></select></label>
        <label>Tempo <input id="pp-wpm" type="range" min="80" max="220" step="5"> <b id="pp-wpm-v"></b> W/min</label>
        <label>Schrift <input id="pp-font" type="range" min="28" max="96" step="2"></label>
        <label><input id="pp-mirror" type="checkbox"> Spiegeln</label>
        <button id="pp-test" class="pp-btn pp-ghost">🎤 Pegel testen</button>
        <button id="pp-full" class="pp-btn pp-ghost" title="Vollbild (F)">⛶ Vollbild</button>
      </div>
      <div id="pp-stage" class="pp-stage">
        <div id="pp-view" class="pp-view"><div id="pp-text" class="pp-text"></div></div>
        <div class="pp-line"></div>
        <div id="pp-count" class="pp-count"></div>
        <div class="pp-hud">
          <span id="pp-rec" class="pp-rec">● REC</span>
          <span id="pp-time" class="pp-time">0:00</span>
          <div class="pp-meter"><div id="pp-level"></div></div>
          <span id="pp-db" class="pp-db">–</span>
        </div>
        <div class="pp-ctrl">
          <button id="pp-start" class="pp-btn pp-red">● Aufnahme starten</button>
          <button id="pp-pause" class="pp-btn pp-ghost" disabled>⏸ Text anhalten</button>
          <button id="pp-stop" class="pp-btn pp-green" disabled>■ Stopp &amp; speichern</button>
          <button id="pp-cancel" class="pp-btn pp-ghost" disabled>✕ Verwerfen</button>
          <button id="pp-reset" class="pp-btn pp-ghost">↺ Zum Anfang</button>
        </div>
        <div class="pp-keys">Leertaste: Text anhalten/weiter · ↑/↓: Tempo · Mausrad: Text verschieben · F: Vollbild</div>
      </div>`;
    const s = state.settings;
    $('pp-wpm').value = s.wpm; $('pp-wpm-v').textContent = s.wpm;
    $('pp-font').value = s.font; $('pp-mirror').checked = s.mirror;
    $('pp-wpm').oninput = (e) => { s.wpm = +e.target.value; $('pp-wpm-v').textContent = s.wpm; save(); };
    $('pp-font').oninput = (e) => { s.font = +e.target.value; applyStyle(); save(); };
    $('pp-mirror').onchange = (e) => { s.mirror = e.target.checked; applyStyle(); save(); };
    $('pp-dev').onchange = (e) => { s.device = e.target.value; save(); openMic(true); };
    $('pp-full').onclick = toggleFull;
    $('pp-test').onclick = async () => { await openMic(false); if (state.ctx.state === 'suspended') await state.ctx.resume(); };
    listDevices();
    $('pp-start').onclick = start;
    $('pp-pause').onclick = toggleScroll;
    $('pp-stop').onclick = () => stop(true);
    $('pp-cancel').onclick = () => stop(false);
    $('pp-reset').onclick = () => { state.pos = 0; render(); };
    $('pp-view').addEventListener('wheel', (e) => { e.preventDefault(); state.pos = Math.max(0, state.pos + e.deltaY); render(); }, { passive: false });
    applyStyle();
    window.addEventListener('resize', applyStyle);
    document.addEventListener('fullscreenchange', () => setTimeout(applyStyle, 50));
    requestAnimationFrame(tick);
  }

  function applyStyle() {
    const t = $('pp-text'); if (!t) return;
    t.style.fontSize = state.settings.font + 'px';
    const h = $('pp-view').clientHeight;
    t.style.paddingTop = (h * 0.26 - state.settings.font * 0.75) + 'px';
    t.style.paddingBottom = (h * 0.75) + 'px';
    $('pp-view').style.transform = state.settings.mirror ? 'scaleX(-1)' : '';
  }

  async function listDevices() {
    const sel = $('pp-dev'); if (!sel) return;
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput');
    if (!devs.some((d) => d.label)) { sel.innerHTML = '<option value="">Standard-Mikrofon</option>'; return; }
    sel.innerHTML = devs.map((d, i) => `<option value="${d.deviceId}">${d.label || 'Mikrofon ' + (i + 1)}</option>`).join('');
    if (state.settings.device && devs.some((d) => d.deviceId === state.settings.device)) sel.value = state.settings.device;
  }

  async function openMic(force) {
    if (state.stream && !force) return state.stream;
    if (state.stream) state.stream.getTracks().forEach((t) => t.stop());
    const audio = { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
    if (state.settings.device) audio.deviceId = { exact: state.settings.device };
    try {
      state.stream = await navigator.mediaDevices.getUserMedia({ audio });
    } catch (err) {
      alert('Kein Zugriff auf das Mikrofon: ' + err.message + '\nBitte im Browser erlauben.');
      throw err;
    }
    state.ctx = state.ctx || new AudioContext();
    const src = state.ctx.createMediaStreamSource(state.stream);
    state.analyser = state.ctx.createAnalyser(); state.analyser.fftSize = 2048;
    src.connect(state.analyser);
    await listDevices();
    return state.stream;
  }

  function meter() {
    if (!state.analyser) return;
    const buf = new Float32Array(state.analyser.fftSize);
    state.analyser.getFloatTimeDomainData(buf);
    let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v));
    const db = peak > 0 ? 20 * Math.log10(peak) : -90;
    state.peakHold = Math.max(db, state.peakHold - 0.6);
    const pct = Math.max(0, Math.min(100, (db + 60) / 60 * 100));
    const lvl = $('pp-level'); if (!lvl) return;
    lvl.style.width = pct + '%';
    lvl.className = db > -3 ? 'hot' : db > -24 ? 'ok' : 'low';
    $('pp-db').textContent = state.peakHold > -60 ? state.peakHold.toFixed(0) + ' dB' : '–';
    $('pp-db').className = 'pp-db ' + (state.peakHold > -3 ? 'hot' : state.peakHold > -24 ? 'ok' : 'low');
  }

  function render() {
    const t = $('pp-text'); if (t) t.style.transform = `translateY(${-state.pos}px)`;
  }

  function contentHeight() {
    const t = $('pp-text'); if (!t) return 0;
    const cs = getComputedStyle(t);
    return t.scrollHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  }

  function pxPerSecond() {
    if (!state.words) return 0;
    return contentHeight() / (state.words / state.settings.wpm * 60);
  }

  function tick(now) {
    const dt = state.lastT ? (now - state.lastT) / 1000 : 0; state.lastT = now;
    if (state.scrolling) {
      const max = contentHeight();
      state.pos = Math.min(max, state.pos + pxPerSecond() * dt); render();
    }
    if (state.recording) {
      const s = Math.floor((performance.now() - state.startT) / 1000);
      $('pp-time').textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
    }
    meter();
    requestAnimationFrame(tick);
  }

  function setButtons() {
    const r = state.recording;
    $('pp-start').disabled = r; $('pp-stop').disabled = !r; $('pp-cancel').disabled = !r;
    $('pp-pause').disabled = !r; $('pp-reset').disabled = r;
    $('pp-pause').textContent = state.scrolling ? '⏸ Text anhalten' : '▶ Text weiter';
    $('pp-rec').classList.toggle('on', r);
  }

  async function countdown(n) {
    const c = $('pp-count');
    for (let i = n; i > 0; i--) { c.textContent = i; c.classList.add('on'); await new Promise((r) => setTimeout(r, 1000)); }
    c.classList.remove('on'); c.textContent = '';
  }

  function pickMime() {
    const types = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4', 'audio/webm'];
    return types.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || '';
  }

  async function start() {
    if (!state.key) { alert('Bitte links zuerst einen Abschnitt wählen.'); return; }
    await openMic(false);
    if (state.ctx.state === 'suspended') await state.ctx.resume();
    $('pp-start').disabled = true;
    state.pos = 0; render();
    await countdown(state.settings.countdown);
    const mimeType = pickMime();
    state.chunks = [];
    state.recorder = new MediaRecorder(state.stream, { mimeType, audioBitsPerSecond: 256000 });
    state.recorder.ondataavailable = (e) => e.data.size && state.chunks.push(e.data);
    state.recorder.start(1000);
    state.recording = true; state.scrolling = true; state.startT = performance.now();
    setButtons();
  }

  function toggleScroll() { if (state.recording) { state.scrolling = !state.scrolling; setButtons(); } }

  async function stop(keep) {
    if (!state.recorder) return;
    const rec = state.recorder; state.recorder = null;
    const done = new Promise((r) => (rec.onstop = r));
    rec.stop(); await done;
    state.recording = false; state.scrolling = false; setButtons();
    if (!keep) { emitEvent('take_discarded', { key: state.key }); return; }
    const blob = new Blob(state.chunks, { type: rec.mimeType });
    const ext = rec.mimeType.includes('mp4') ? 'm4a' : rec.mimeType.includes('ogg') ? 'ogg' : 'webm';
    const btn = $('pp-start'); btn.disabled = true; btn.textContent = 'Speichere …';
    try {
      const res = await fetch(`/api/take/${encodeURIComponent(state.project)}/${encodeURIComponent(state.key)}?ext=${ext}`,
        { method: 'POST', body: blob });
      if (!res.ok) throw new Error(await res.text());
      emitEvent('take_saved', { key: state.key, seconds: (performance.now() - state.startT) / 1000 });
    } catch (err) {
      alert('Speichern fehlgeschlagen: ' + err.message);
    } finally {
      btn.textContent = '● Aufnahme starten'; btn.disabled = false;
    }
  }

  function toggleFull() {
    const st = $('pp-stage');
    if (document.fullscreenElement) document.exitFullscreen(); else st.requestFullscreen();
  }

  document.addEventListener('keydown', (e) => {
    if (!$('pp-stage') || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
    if (!$('pp-stage').offsetParent && !document.fullscreenElement) return; // Tab nicht sichtbar
    if (e.code === 'Space') { e.preventDefault(); toggleScroll(); }
    else if (e.code === 'ArrowUp') { e.preventDefault(); const s = state.settings; s.wpm = Math.min(220, s.wpm + 5); $('pp-wpm').value = s.wpm; $('pp-wpm-v').textContent = s.wpm; save(); }
    else if (e.code === 'ArrowDown') { e.preventDefault(); const s = state.settings; s.wpm = Math.max(80, s.wpm - 5); $('pp-wpm').value = s.wpm; $('pp-wpm-v').textContent = s.wpm; save(); }
    else if (e.code === 'KeyF') { toggleFull(); }
  });

  function showText() {
    const t = $('pp-text'); if (!t) return;
    t.innerHTML = state.html || '<p class="pp-hint">Links einen Abschnitt wählen.</p>';
    applyStyle(); render();
  }

  window.Prompter = {
    init(rootId) {
      const root = document.getElementById(rootId); if (!root) return false;
      if (!root.querySelector('#pp-stage')) { build(root); }
      showText(); return true;
    },
    load(project, key, html, words) {
      if (state.recording) return false;
      Object.assign(state, { project, key, html, words, pos: 0 });
      showText(); return true;
    },
    isRecording() { return state.recording; },
    refresh() { applyStyle(); render(); },
  };
})();
