/* OCEAN v3.0 layout: human avatar video player, sidebar pages, Current Focus list, weather, mic waveforms */
(() => {
  const $ = s => document.querySelector(s);
  const S = window.S, HG = window.HG, bus_on = window.bus_on, selectPart = window.selectPart, rebuildAll = window.rebuildAll;
  // ---- human avatar: state-driven clips with crossfade
  const box = $('#avatar'); if (!box) return;
  /* 4 Dec 2026 (owner): no human avatar — one light moving OCEAN logo instead (less CPU/GPU). */
  const LOGO = true;
  if (LOGO) {                                 // the header logo (water waves + light ring), big in the centre
    const src = document.querySelector('.flogo-svg');
    if (src) { const big = src.cloneNode(true); big.classList.add('big-logo'); big.removeAttribute('aria-label');
      box.innerHTML = ''; box.appendChild(big); box.classList.add('logo'); }
    else box.style.display = 'none';
  }
  /* Always alive, never like a video:
     - calm: the idle clip (blinks, breathing, tiny head moves) plays continuously at a slowly changing speed, so
       she blinks and moves all the time and it never looks like the same loop; CSS adds a gentle drift + light sweep
     - speaking: the talk clip follows the voice level; on short silences it slows down instead of freezing, and
       after a longer pause she softly crossfades back to calm
     - thinking / listening: their own clips; expressions (sorry, namaste...) play once and crossfade back
     - uses the face-only set (avatar/v4) as soon as its core clips are ready, otherwise the v3 set */
  let BASE = 'avatar/v3/'; const V = {};
  let LOOPC = new Set(['idle', 'talk', 'listen', 'think']);
  function addClip(k, file) {
    if (LOGO || V[k]) return;
    const v = document.createElement('video'); v.src = BASE + file + '.mp4'; v.muted = true; v.playsInline = true; v.loop = false;
    v.preload = 'auto'; v.poster = BASE + 'poster.jpg'; box.appendChild(v); V[k] = v;
  }
  const getJ = u => fetch(u, { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  if (!LOGO) (async () => {
    const v4 = await getJ('avatar/v4/clips.json');
    let j = null;
    if (v4 && v4.ready) { BASE = 'avatar/v4/'; j = v4; box.classList.add('v4'); } else j = await getJ('avatar/v3/clips.json');
    addClip('life', 'idle'); addClip('talk', 'talk'); addClip('smile', 'smile');
    if (j) { LOOPC = new Set(j.loops || []); (j.clips || []).forEach(n => { if (!['idle', 'talk'].includes(n)) addClip(n, n); }); }
    V.life.loop = true; V.life.play().catch(() => {}); show('life');
  })();
  let cur = '', oneUntil = 0, lastExpr = 0, nextGesture = 0, lifeRate = .85, rateGoal = .85, silentSince = 0;
  function show(k) {
    if (k === cur || !V[k]) return; const prev = V[cur]; cur = k;
    for (const [n, v] of Object.entries(V)) v.classList.toggle('on', n === k);
    // keep the old clip moving while it fades out, then stop it (no frozen frame during the crossfade)
    for (const [n, v] of Object.entries(V)) if (n !== k && n !== 'life' && v !== prev) v.pause();
    if (prev && prev !== V.life) setTimeout(() => { if (V[cur] !== prev) prev.pause(); }, 800);
  }
  // play one expression once (sorry, namaste, surprised...) and then settle back
  function act(name, force) {
    const v = V[name] || (name === 'laugh' && V.smile) || null; if (!v) return false;
    const now = performance.now(); if (!force && now - lastExpr < 5000) return false;
    lastExpr = now; v.currentTime = 0; v.playbackRate = 1; v.loop = false; v.play().catch(() => {});
    oneUntil = now + Math.max(1200, ((v.duration || 2.6) * 1000) - 650);   // start the fade back before it ends
    show(name === 'laugh' && !V.laugh ? 'smile' : name); return true;
  }
  function calm() {
    if (!V.life) return;
    if (V.life.paused) V.life.play().catch(() => {});
    if (Math.random() < .02) rateGoal = .7 + Math.random() * .35;            // speed drifts, so no two loops look alike
    lifeRate += (rateGoal - lifeRate) * .05; V.life.playbackRate = lifeRate;
    show('life');
  }
  function loopClip(name, rate) { const v = V[name]; if (!v) return false; show(name); v.loop = true; v.playbackRate = rate || 1; if (v.paused) v.play().catch(() => {}); return true; }
  window.OCEAN_V3 = { act, smile: () => act('smile', true) };
  setInterval(() => {
    if (!V.life) return;
    const now = performance.now(), S = window.S || {}, st = S.state || 'idle';
    const L = isFinite(S.level) ? S.level : 0;
    box.classList.toggle('think', st === 'thinking' && !V.think);
    box.classList.toggle('listen', st === 'listening' && L > .04 && !V.listen);
    if (V.life.paused) V.life.play().catch(() => {});                      // the calm layer never stops
    if (now < oneUntil) return;                                        // an expression is playing
    if (st === 'speaking') {
      if (V.explain && L > .12 && now > nextGesture) {                 // now and then she explains with her hands
        nextGesture = now + 9000 + Math.random() * 7000;
        if (act('explain', true)) return;
      }
      const v = V.talk;
      if (L > .035) silentSince = 0; else if (!silentSince) silentSince = now;
      if (silentSince && now - silentSince > 700) return calm();       // a real pause: back to calm, softly
      show('talk');
      v.playbackRate = L > .035 ? Math.min(1.35, .85 + L * 1.2) : .45;   // lips follow the voice, slow on tiny gaps
      if (v.paused) v.play().catch(() => {});
      if (v.ended || v.currentTime > v.duration - .15) v.currentTime = Math.random() * 2;
      return;
    }
    silentSince = 0;
    if (st === 'thinking' && loopClip('think', .85)) return;           // working on something
    if (st === 'listening' && L > .04 && loopClip('listen', .9)) return; // you are talking: she listens
    calm();
  }, 90);
  // what she says / does -> which expression (only when it really fits, never constantly)
  const MOODS = [
    [/\b(sorry|maaf|maafi|galti|oops|apolog)/i, 'sorry'],
    [/\b(namaste|swagat|welcome back|aapka swagat)/i, 'namaste'],
    [/(haha|hehe|😂|🤣|\blol\b)/i, 'laugh'],
    [/\b(wow|arre wah|kya baat|amazing|incredible|kamaal)/i, 'surprised'],
    [/\b(congrat|badhai|zabardast|awesome|fantastic)/i, 'excited'],
    [/\b(bye|alvida|good night|shubh ratri|see you)/i, 'goodbye'],
    [/\b(confus|samajh nahi|not sure|pakka nahi)/i, 'confused'],
    [/\b(sad|dukh|afsos|sorry to hear)/i, 'sad'],
    [/\b(ho gaya|done|ready|complete|success|kar diya)\b/i, 'thumbs'],
    [/\b(haan|bilkul|of course|zaroor|sure)\b/i, 'nod'],
    [/\b(thank|shukriya|dhanyavaad)/i, 'grateful'],
    [/\b(idea|samajh gayi|got it|realised|realized)/i, 'realizing'],
    [/\b(love|pyaar|❤)/i, 'heart'],
    [/\b(impressive|shandaar|brilliant)/i, 'impressed'],
    [/\b(dekho|let me show|ye raha|here is)/i, 'present'],
    [/\b(suggest|mera sujhav|try karo)/i, 'suggest'],
    [/\b(proud|garv)/i, 'proud'],
    [/\b(confident|pakka|definitely)/i, 'confident'],
  ];
  if (typeof window.bus_on === 'function') {
    let turn = '', greeted = false;
    bus_on('ai_text', d => { turn += (d.text || '');
      const hit = MOODS.find(([re]) => re.test(d.text || '')); if (hit) act(hit[1]); });
    bus_on('turn_end', () => { turn = ''; });
    // empathy: her face reacts to what YOU say (falls back to clips that exist)
    const FEEL = [
      [/\b(sad|dukhi|udaas|upset|cry|ro raha|ro rahi|tension|pareshan|stress|tired|thak gaya|bura lag|akela)\b/i, ['sad', 'calm', 'sorry']],
      [/\b(gussa|angry|irritate|frustrat|pagal|bakwas|kaam nahi kar|not working|kharab)\b/i, ['calm', 'sorry', 'nod']],
      [/\b(thank|thanks|shukriya|dhanyavaad|love you|tum best|you are best|awesome|great job|well done|shabaash)\b/i, ['grateful', 'heart', 'smile']],
      [/\b(khush|happy|mast|maza aa|yay|jeet gaya|pass ho gaya|selected|mil gaya)\b/i, ['excited', 'happy', 'smile']],
      [/\b(joke|funny|hasao|mazak|lol|haha)\b/i, ['laugh', 'smile']],
      [/\b(hello|hi|namaste|good morning|good evening|ram ram|kaise ho)\b/i, ['namaste', 'wave', 'smile']],
      [/\b(kya|what|kaise|how|why|kyun)\b.*\?$/i, ['curious', 'think', 'listen']],
    ];
    let heard = '', feelT = 0;
    bus_on('user_text', d => {
      heard = (d.final || !d.stream) ? (d.text || '') : heard + (d.text || '');
      if (performance.now() - feelT < 4000) return;
      const hit = FEEL.find(([re]) => re.test(heard)); if (!hit) return;
      for (const n of hit[1]) if (act(n)) { feelT = performance.now(); break; }
    });
    bus_on('state', d => { if (d.state === 'speaking' && !greeted) { greeted = true; act(Math.random() < .5 ? 'namaste' : 'wave', true) || act('smile', true); } });
    bus_on('wake', () => act('wave', true) || act('smile', true));
    // what she is DOING -> expression
    const START = [[/holo_(model|modify|from|sketch|library)/, 'generating'], [/lens_identify|camera_vision/, 'scanning'],
      [/research|read_webpage|wikipedia|youtube_video|lens_details|read_document/, 'analyzing'], [/web_agent/, 'scanning'],
      [/code_task|self_upgrade/, 'focus'], [/speed|internet/, 'processing'], [/download/, 'downloading'], [/upload/, 'uploading'],
      [/phone|telegram|remote/, 'connecting'], [/study|explain_topic|solve/, 'explain'], [/calc|math/, 'calculating']];
    const DONE = [[/holo_(model|modify|from|sketch|library)/, 'proud'], [/lens_identify/, 'realizing'], [/code_task|self_upgrade/, 'success'],
      [/research|web_agent/, 'present']];
    bus_on('tool', d => { const n = d.name || '';
      if (d.state === 'error') return act(Math.random() < .5 ? 'sorry' : 'error', true);
      const tbl = d.state === 'start' ? START : d.state === 'done' ? DONE : [];
      const hit = tbl.find(([re]) => re.test(n)); if (hit) act(hit[1], true); });
    // idle life: now and then a small natural action (never the same twice in a row)
    const IDLE = ['softsmile', 'calm', 'observing', 'relaxed', 'stretching', 'curious', 'happy', 'content'];
    let lastIdle = '';
    setInterval(() => { const S = window.S || {}; if ((S.state || 'idle') !== 'idle' && S.state !== 'listening') return;
      const h = new Date().getHours(); if ((h >= 23 || h < 5) && Math.random() < .5) return act(Math.random() < .5 ? 'sleepy' : 'tired');
      const pool = IDLE.filter(n => n !== lastIdle && V[n]); if (!pool.length) return;
      lastIdle = pool[Math.floor(Math.random() * pool.length)]; act(lastIdle); }, 45000 + Math.random() * 30000);
    bus_on('error', () => act('sorry', true));
    bus_on('link', d => { const li = $('#core-ai'); if (li) { li.className = d.ok ? 'ok' : 'warn'; li.querySelector('b').textContent = d.ok ? 'Online' : (d.text || 'Offline'); } });
    bus_on('mic', d => { const li = $('#core-voice'); if (li) { li.className = d.on ? 'ok' : ''; li.querySelector('b').textContent = d.on ? 'Active' : 'Muted'; } });
    bus_on('camera', d => { const li = $('#core-vision'); if (li) { li.className = d.on ? 'ok' : ''; li.querySelector('b').textContent = d.on ? 'Active' : 'Ready'; } });
  }
  // ---- hologram rings + glowing pedestal behind the avatar (drawn on the #core canvas by app.js's loop)
  const sparks = Array.from({ length: 70 }, () => ({ a: Math.random() * 6.283, r: Math.random(), s: .2 + Math.random() * .6, y: Math.random() }));
  let lgS = 1, lgLast = '';
  if (LOGO) window.V3RING = (g, W, H, t, S, now) => {
    const L = Math.min(1, (isFinite(S.level) ? S.level : 0) * 1.8), st = S.state;
    // only a soft glow on the canvas; the logo itself is the SVG (its own GPU-cheap animations)
    const big = box.firstElementChild;
    if (big) {
      const goal = 1 + (st === 'speaking' ? L * .07 : st === 'listening' ? .03 : 0);
      lgS += (goal - lgS) * .25;
      big.style.transform = `scale(${lgS.toFixed(3)})`;
      if (st !== lgLast) { box.dataset.st = st || 'idle'; lgLast = st; }
      const X = W / 2, Y = H * .46, R = Math.min(W * .3, H * .32);
      const col = st === 'thinking' ? '255,200,90' : st === 'speaking' ? '255,106,213' : st === 'listening' ? '94,246,255' : '155,107,255';
      const gr = g.createRadialGradient(X, Y, R * .2, X, Y, R * 1.35);
      gr.addColorStop(0, `rgba(${col},${(.16 + L * .22).toFixed(3)})`); gr.addColorStop(1, `rgba(${col},0)`);
      g.fillStyle = gr; g.beginPath(); g.arc(X, Y, R * 1.35, 0, 6.283); g.fill();
      return;
    }
    const X = W / 2, Y = H * .46, R = Math.min(W * .34, H * .36);
    const col = st === 'thinking' ? [255, 200, 90] : st === 'speaking' ? [255, 90, 220] : st === 'listening' ? [90, 220, 255] : [190, 110, 255];
    const c = a => `rgba(${col[0]},${col[1]},${col[2]},${a})`;
    const sp = st === 'thinking' ? 1.5 : st === 'speaking' ? 1.1 : st === 'listening' ? .8 : .3;
    let gr = g.createRadialGradient(X, Y, R * .2, X, Y, R * 1.3); gr.addColorStop(0, c(.18 + L * .2)); gr.addColorStop(1, c(0));
    g.fillStyle = gr; g.beginPath(); g.arc(X, Y, R * 1.3, 0, 6.283); g.fill();
    g.lineCap = 'round';
    const arc = (r, a0, len, w, a) => { g.beginPath(); g.arc(X, Y, r, a0, a0 + len); g.lineWidth = w; g.strokeStyle = c(a); g.stroke(); };
    arc(R, t * sp, 4.2, R * .06, .95);
    arc(R * .8, -t * sp * 1.3, 3.3, R * .03, .7);
    g.setLineDash([2, 12]); arc(R * 1.15, t * .05, 6.283, 1.5, .4); g.setLineDash([]);
    // wave mark: the OCEAN logo, alive with her voice
    g.beginPath(); g.lineWidth = R * .07; g.strokeStyle = 'rgba(255,255,255,.95)';
    const amp = R * (.1 + (st === 'speaking' ? .14 * L + .05 : st === 'listening' ? .05 : 0));
    for (let i = 0; i <= 48; i++) { const u = i / 48, px = X - R * .5 + u * R, py = Y - R * .08 + Math.sin(u * 9.4 + t * sp * 3) * amp * Math.sin(u * 3.14);
      i ? g.lineTo(px, py) : g.moveTo(px, py); }
    g.stroke();
    g.fillStyle = 'rgba(255,255,255,.92)'; g.font = `700 ${Math.round(R * .2)}px Segoe UI, sans-serif`; g.textAlign = 'center';
    g.fillText('OCEAN', X, Y + R * .48);
  };
  if (!LOGO) window.V3RING = (g, W, H, t, S, now) => {
    const L = Math.min(1, (isFinite(S.level) ? S.level : 0) * 1.8), st = S.state;
    const X = W / 2, R = Math.min(W * .42, H * .44), Y = H * .44;
    const col = st === 'thinking' ? [255, 200, 90] : st === 'speaking' ? [255, 90, 220] : [190, 90, 255];
    const c = a => `rgba(${col[0]},${col[1]},${col[2]},${a})`;
    // back glow
    let gr = g.createRadialGradient(X, Y, R * .3, X, Y, R * 1.25); gr.addColorStop(0, c(.22 + L * .2)); gr.addColorStop(1, c(0));
    g.fillStyle = gr; g.beginPath(); g.arc(X, Y, R * 1.25, 0, 6.283); g.fill();
    // rotating ring arcs (like the reference)
    const arc = (r, a0, len, w, a, sp) => { g.beginPath(); g.arc(X, Y, r, a0 + t * sp, a0 + t * sp + len); g.lineWidth = w; g.strokeStyle = c(a); g.shadowColor = c(.9); g.shadowBlur = 14; g.stroke(); g.shadowBlur = 0; };
    const spd = st === 'thinking' ? 1.6 : st === 'speaking' ? .9 : .35;
    arc(R * 1.02, -2.4, 1.5, 4, .85, .25 * spd); arc(R * 1.02, .9, 1.1, 4, .75, .25 * spd);
    arc(R * 1.1, -1.2, .7, 2, .55, -.4 * spd); arc(R * 1.1, 2.0, .9, 2, .45, -.4 * spd);
    arc(R * .94, 3.6, .5, 6, .9, .6 * spd); arc(R * .94, .2, .35, 6, .8, .6 * spd);
    g.setLineDash([2, 10]); arc(R * 1.18, 0, 6.283, 1.2, .35, .05); g.setLineDash([]);
    // floating sparks
    for (const p of sparks) { p.y -= .0015 * p.s; if (p.y < 0) { p.y = 1; p.a = Math.random() * 6.283; }
      const px = X + Math.cos(p.a) * R * (.35 + p.r * .8), py = H * .86 - p.y * H * .8;
      g.fillStyle = c(.25 + p.y * .5); g.fillRect(px, py, 2, 2); }
    // pedestal (perspective rings + light beam)
    const PY = H * .86, PR = R * .95;
    gr = g.createLinearGradient(0, PY - R * 1.1, 0, PY); gr.addColorStop(0, c(0)); gr.addColorStop(1, c(.22 + L * .25));
    g.fillStyle = gr; g.beginPath(); g.moveTo(X - PR * .55, PY); g.lineTo(X - PR * .8, PY - R * 1.1); g.lineTo(X + PR * .8, PY - R * 1.1); g.lineTo(X + PR * .55, PY); g.fill();
    const ell = (r, a, w) => { g.beginPath(); g.ellipse(X, PY, r, r * .16, 0, 0, 6.283); g.lineWidth = w; g.strokeStyle = c(a); g.shadowColor = c(1); g.shadowBlur = 16; g.stroke(); g.shadowBlur = 0; };
    gr = g.createRadialGradient(X, PY, 0, X, PY, PR * .7); gr.addColorStop(0, 'rgba(255,240,255,.9)'); gr.addColorStop(.25, c(.7)); gr.addColorStop(1, c(0));
    g.save(); g.scale(1, .16); g.fillStyle = gr; g.beginPath(); g.arc(X, PY / .16, PR * .7, 0, 6.283); g.fill(); g.restore();
    ell(PR * .55, .95, 3); ell(PR * .75, .6, 2); ell(PR * (.95 + L * .05), .4 + L * .4, 2.5);
    g.setLineDash([4, 9]); g.lineDashOffset = -t * 40; ell(PR * 1.12, .45, 1.5); g.setLineDash([]);
  };
  // ---- conversation history: every finished caption moves up into the history list
  const capEl = $('#caption-text'), hist = $('#conv-hist');
  let lastCap = '', lastWho = '';
  if (capEl && hist) new MutationObserver(() => {
    const who = ($('#live-caption .who') || {}).textContent || '', txt = capEl.textContent || '';
    if (lastCap && who !== lastWho) { const d = document.createElement('div'); d.className = lastWho === 'YOU' ? 'me' : '';
      d.textContent = (lastWho === 'YOU' ? 'You: ' : '') + lastCap; hist.appendChild(d); while (hist.children.length > 8) hist.firstChild.remove(); }
    lastCap = txt; lastWho = who;
  }).observe($('#live-caption'), { childList: true, subtree: true, characterData: true });
  // ---- Hologram Mode (reference layout): labelled tools left, inspector tabs right, floating dock
  const holo = $('#holo');
  if (holo && window.HG) {
    const tools = $('#holo-tools'), stage = $('#holo-stage');
    const left = document.createElement('div'); left.id = 'hx-left'; holo.insertBefore(left, stage); left.appendChild(tools);
    const NAMES = { select: ['⌖', 'Select'], rotate: ['⟲', 'Rotate'], free: ['✎', 'Draw'], line: ['╱', 'Line'], rect: ['▭', 'Rectangle'],
      circle: ['◯', 'Circle'], tri: ['△', 'Triangle'], cube: ['⬚', 'Cube (3D)'], sphere: ['◍', 'Sphere'], cyl: ['▯', 'Cylinder'], cone: ['△', 'Cone'] };
    tools.querySelectorAll('button[data-tool]').forEach(b => { const n = NAMES[b.dataset.tool]; if (n) b.innerHTML = `<span class="ic">${n[0]}</span>${n[1]}`; });
    // dock
    const dock = document.createElement('div'); dock.id = 'hx-dock';
    const views = ['glass', 'dots', 'wire', 'solid'];
    [['↶', 'Undo', () => $('#hx-undo').click()], ['↷', 'Redo', () => $('#hx-redo').click()],
     ['✥', 'Move / select', () => tools.querySelector('[data-tool=select]').click()], ['⟲', 'Rotate view', () => tools.querySelector('[data-tool=rotate]').click()],
     ['⬡', 'Next view (holo / dots / lines / 3D)', () => { const i = (views.indexOf(HG.view) + 1) % views.length; const b = document.querySelector(`[data-view=${views[i]}]`); if (b) b.click(); }],
     ['◉', 'Auto-spin', e => { HG.spin = !HG.spin; e.currentTarget.classList.toggle('on', HG.spin); }]]
      .forEach(([ic, t, fn]) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = ic; b.title = t; b.onclick = fn; dock.appendChild(b); });
    stage.appendChild(dock);
    stage.insertAdjacentHTML('afterbegin', '<div id="hx-sidelight"></div><div id="hx-pedestal"></div>');
    // inspector
    const insp = document.createElement('div'); insp.id = 'hx-insp';
    insp.innerHTML = `<div class="hx-tabs"><button class="on" data-t="obj">Object</button><button data-t="mat">Material</button><button data-t="fx">Effects</button></div>
      <div class="hx-pane on" data-t="obj"><div class="hx-sel" id="hx-selname">Koi part select nahi</div>
        <div class="hx-row"><label>✥ Position</label><input data-k="pos" data-i="0"><input data-k="pos" data-i="1"><input data-k="pos" data-i="2"></div>
        <div class="hx-row"><label>⟲ Rotation</label><input data-k="rot" data-i="0"><input data-k="rot" data-i="1"><input data-k="rot" data-i="2"></div>
        <div class="hx-row"><label>⬚ Scale</label><input data-k="scale" data-i="0"><input data-k="scale" data-i="1"><input data-k="scale" data-i="2"></div>
        <h4>PARTS</h4><ul id="holo-parts"></ul></div>
      <div class="hx-pane" data-t="mat"><h4>COLOUR & MATERIAL</h4></div>
      <div class="hx-pane" data-t="fx"><h4>VIEW</h4></div>
      <div id="holo-chips"></div>`;
    holo.appendChild(insp);
    insp.querySelector('[data-t=mat].hx-pane').appendChild($('#holo-editbar'));
    const bars = [...holo.querySelectorAll(':scope > .holo-bar')];
    bars.forEach(b => insp.querySelector('[data-t=fx].hx-pane').appendChild(b));
    insp.appendChild($('#holo-form'));
    insp.querySelectorAll('.hx-tabs button').forEach(b => b.onclick = () => {
      insp.querySelectorAll('.hx-tabs button').forEach(x => x.classList.toggle('on', x === b));
      insp.querySelectorAll('.hx-pane').forEach(p => p.classList.toggle('on', p.dataset.t === b.dataset.t)); });
    ['Isko bada karo', 'Red colour karo', '3D mein dikhao', 'Ise samjhao'].forEach(t => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = t;
      b.onclick = () => { $('#holo-input').value = t; const f = $('#holo-form'); f.requestSubmit ? f.requestSubmit() : f.querySelector('button').click(); };
      $('#holo-chips').appendChild(b); });
    // object fields <-> selected part
    const fields = [...insp.querySelectorAll('.hx-row input')];
    const sizeOf = p => p.size ? p.size.slice() : [p.radius || 0, p.radius || 0, p.height || p.radius || 0];
    fields.forEach(inp => inp.onchange = () => {
      const p = HG.specs[HG.sel]; if (!p) return; const v = parseFloat(inp.value); if (!isFinite(v)) return;
      const k = inp.dataset.k, i = +inp.dataset.i;
      if (k === 'pos') { p.pos = (p.pos || [0, 0, 0]).slice(); p.pos[i] = v; }
      else if (k === 'rot') { p.rot = (p.rot || [0, 0, 0]).slice(); p.rot[i] = v; }
      else if (k === 'scale' && v > 0) { if (p.size) p.size[i] = +(p.size[i] * v).toFixed(3); else if (i === 2 && p.height) p.height = +(p.height * v).toFixed(3); else if (p.radius) p.radius = +(p.radius * v).toFixed(3); inp.value = '1.00'; }
      if (typeof rebuildAll === 'function') rebuildAll(); HG.dirty = true; });
    const COLS = { cyan: '#7fe3ff', orange: '#ff9a4c', red: '#ff5a6e', green: '#6ff2a0', yellow: '#ffd56b', purple: '#c99bff', white: '#ffffff', blue: '#6aa8ff', pink: '#ff7ad9' };
    let sig = '';
    setInterval(() => {
      if (holo.classList.contains('hidden')) return;
      const specs = HG.specs || [], p = specs[HG.sel];
      holo.classList.toggle('nosel', !p);
      const s2 = specs.map(q => (q.label || q.type) + (q.color || '') + (q.pos || '') + (q.rot || '')).join('|') + '#' + HG.sel + (HG.group || []).join(',');
      if (s2 === sig) return; sig = s2;
      $('#hx-selname').textContent = p ? `Selected: ${p.label || p.type}${HG.group && HG.group.length > 1 ? ` (+${HG.group.length - 1})` : ''}` : 'Koi part select nahi — list se chuno';
      fields.forEach(inp => { if (document.activeElement === inp) return; const k = inp.dataset.k, i = +inp.dataset.i;
        inp.disabled = !p; inp.value = !p ? '' : k === 'scale' ? '1.00' : ((p[k] || [0, 0, 0])[i] || 0).toFixed(k === 'rot' ? 0 : 2); });
      const ul = $('#holo-parts'); ul.innerHTML = '';
      specs.forEach((q, i) => { const li = document.createElement('li');
        li.className = (i === HG.sel || (HG.group || []).includes(i)) ? 'sel' : '';
        const c = COLS[q.color] || q.color || '#a0faff';
        li.innerHTML = `<i style="background:${c};box-shadow:0 0 6px ${c}"></i><span></span><small>${q.type || ''}</small>`; li.children[1].textContent = q.label || q.type || 'part';
        li.onclick = () => { if (typeof selectPart === 'function') { selectPart(i === HG.sel ? -1 : i); HG.dirty = true; } };
        ul.appendChild(li); });
      if (!specs.length) ul.innerHTML = '<li style="opacity:.6;cursor:default">Abhi koi model nahi — neeche likho ya bolo</li>';
    }, 250);
  }
  // ---- Face-Unlock screen (reference layout): brand + clock left, ring + brackets centre, status + progress right
  const lock = $('#lock');
  if (lock && !$('#lk-clock')) {
    const logo = ($('.flogo-svg') || {}).outerHTML || '';
    lock.insertAdjacentHTML('afterbegin', `<div id="lk-brand">${logo}<div><b>OCEAN</b><small>AI OPERATING SYSTEM</small></div></div>
      <div id="lk-clock"><div id="lk-time">--:--</div><div id="lk-date"></div></div>
      <div id="lk-pedestal"></div><div id="lk-brackets"></div><div id="lk-tag">OCEAN</div>`);
    const st = document.createElement('div'); st.id = 'lk-status'; st.innerHTML = '<div class="ico">☺</div>';
    st.appendChild(lock.querySelector('.lock-title')); st.appendChild(lock.querySelector('.lock-sub'));
    st.insertAdjacentHTML('beforeend', '<div id="lk-bar"><i></i></div>'); st.appendChild(lock.querySelector('.lock-hint'));
    lock.appendChild(st);
    lock.querySelector('.lock-title').textContent = 'Face Unlock';
    const btns = lock.querySelector('.lock-btns');
    btns.insertAdjacentHTML('beforeend', '<button id="lk-gear" title="Settings">⚙</button><button id="lk-power" title="Close OCEAN">⏻</button>');
    $('#lk-gear').onclick = () => { const b = $('#btn-settings'); if (b) b.click(); };
    $('#lk-power').onclick = () => { const b = document.querySelector('[data-win=close]'); if (b) b.click(); };
    const tickLk = () => { const d = new Date(); let h = d.getHours(), m = String(d.getMinutes()).padStart(2, '0'), ap = h >= 12 ? 'PM' : 'AM'; h = h % 12 || 12;
      $('#lk-time').innerHTML = `${String(h).padStart(2, '0')}:${m}<span>${ap}</span>`;
      $('#lk-date').textContent = d.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' }).replace(',', ''); };
    tickLk(); setInterval(tickLk, 5000);
  }
  // ---- sidebar pages
  document.querySelectorAll('#side .nv[data-page]').forEach(b => b.onclick = () => {
    document.querySelectorAll('#side .nv').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('#pages .page').forEach(p => p.classList.toggle('on', p.dataset.page === b.dataset.page));
  });
  // ---- Current Focus (the user's own to-do list, kept in this browser only)
  const KEY = 'ocean_focus';
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch (e) { return []; } };
  const save = l => { try { localStorage.setItem(KEY, JSON.stringify(l)); } catch (e) {} };
  function render() {
    const ul = $('#focus'); if (!ul) return; ul.innerHTML = '';
    load().forEach((t, i) => { const li = document.createElement('li'); li.className = t.done ? 'done' : '';
      li.innerHTML = '<span class="bx"></span><span></span><button class="rm" title="Remove">✕</button>'; li.children[1].textContent = t.text;
      li.onclick = e => { const l = load(); if (e.target.classList.contains('rm')) l.splice(i, 1); else l[i].done = !l[i].done; save(l); render(); };
      ul.appendChild(li); });
  }
  const ff = $('#focus-form'); if (ff) ff.onsubmit = e => { e.preventDefault(); const v = $('#focus-input').value.trim(); if (!v) return; const l = load(); l.push({ text: v, done: false }); save(l); $('#focus-input').value = ''; render(); };
  render();
  // ---- weather (wttr.in, no key)
  fetch('https://wttr.in/?format=j1').then(r => r.json()).then(j => { const c = j.current_condition[0], a = j.nearest_area[0];
    $('#wx-t').textContent = c.temp_C + '°C'; $('#wx-d').textContent = c.weatherDesc[0].value; $('#wx-p').textContent = a.areaName[0].value + ', ' + (a.country[0].value || '').slice(0, 2).toUpperCase(); }).catch(() => {});
  // ---- mic bar waveforms (react to voice level)
  const W = ['#wave-l', '#wave-r'].map(s => $(s)).filter(Boolean);
  let lastWave = 0;
  function wave(t) {
    requestAnimationFrame(wave);
    const L = (typeof window.S !== 'undefined' && isFinite(S.level)) ? Math.min(1, S.level * 1.8) : 0;
    // light on the laptop's iGPU: 30 fps while there is sound, 12 fps when quiet, nothing when minimised;
    // the canvas is only resized when its box changes (setting .width every frame re-allocates it)
    if (document.hidden || t - lastWave < (L > .05 ? 33 : 83)) return;
    lastWave = t;
    W.forEach((cv, side) => { if (cv.width !== cv.clientWidth) cv.width = cv.clientWidth; if (cv.height !== cv.clientHeight) cv.height = cv.clientHeight;
      const w = cv.width, h = cv.height, g = cv.getContext('2d'); g.clearRect(0, 0, w, h);
      const n = 46; for (let i = 0; i < n; i++) { const x = side ? i / n * w : w - i / n * w, f = 1 - i / n;
        const a = (.15 + L * .85) * f * (0.5 + 0.5 * Math.sin(t / 140 + i * .7)) * h * .45 + 1.5;
        g.fillStyle = `rgba(${230 - i * 2},${80 + i},255,${.35 + f * .6})`;
        g.fillRect(x - 1.5, h / 2 - a, 3, a * 2); } });
  }
  requestAnimationFrame(wave);
})();
/* network quality word (Excellent / Very Good / Average / Poor / Offline) from a tiny latency check every 20 s */
(() => {
  const box = document.querySelector('#net-quality'); if (!box) return;
  const set = (cls, word) => { box.className = 'q-' + cls; box.querySelector('b').textContent = word;
    const st = document.querySelector('#net-state'); if (st) st.textContent = word.toUpperCase(); };
  const probe = async () => { const t = performance.now(); const c = new AbortController(); const k = setTimeout(() => c.abort(), 4000);
    try { await fetch('https://1.1.1.1/cdn-cgi/trace?' + Date.now(), { mode: 'no-cors', cache: 'no-store', signal: c.signal }); return performance.now() - t; }
    catch (e) { return null; } finally { clearTimeout(k); } };
  async function check() {
    if (!navigator.onLine) return set('offline', 'Offline');
    const a = await probe(), b = await probe(), ms = [a, b].filter(x => x != null);
    if (!ms.length) return set('offline', 'Offline');
    const m = Math.min(...ms), lost = ms.length < 2;
    if (m < 80 && !lost) set('excellent', 'Excellent'); else if (m < 160 && !lost) set('verygood', 'Very Good');
    else if (m < 350) set('average', 'Average'); else set('poor', 'Poor');
  }
  check(); setInterval(check, 20000); addEventListener('online', check); addEventListener('offline', check);
  // when OCEAN runs a speed test by voice, show the numbers too
  if (typeof window.bus_on === 'function') window.bus_on('tool', d => {
    if (!/internet_speed|speed_test/.test(d.name || '') || d.state !== 'done') return;
    try { const r = JSON.parse(d.summary || '{}'); if (r.download_mbps == null) return;
      document.querySelector('#speed-result').classList.remove('hidden');
      document.querySelector('#sp-down').textContent = r.download_mbps; document.querySelector('#sp-up').textContent = r.upload_mbps;
      document.querySelector('#sp-ping').textContent = r.ping_ms ?? '—'; } catch (e) {}
  });
})();

/* 4 Dec 2026: pause every CSS animation + avatar video while OCEAN is minimised / hidden (saves CPU/GPU) */
document.addEventListener('visibilitychange', () => {
  document.body.classList.toggle('bg-hidden', document.hidden);
  document.querySelectorAll('#avatar video').forEach(v => { if (document.hidden) { if (!v.paused) { v.dataset.wasPlaying = '1'; v.pause(); } }
    else if (v.dataset.wasPlaying) { delete v.dataset.wasPlaying; v.play().catch(() => {}); } });
});
