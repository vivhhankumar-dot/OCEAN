/* OCEAN HUD — talks to Python through window.pywebview.api; Python pushes events via OCEAN.on(kind, data). */
(() => {
const $ = s => document.querySelector(s);
const api = () => (window.pywebview && window.pywebview.api) || null;
const call = (fn, ...a) => api() ? api()[fn](...a) : Promise.resolve(DEMO.call(fn, ...a));

const LIS = {}; function bus_on(k, f) { (LIS[k] = LIS[k] || []).push(f); }
const S = { state: 'idle', level: 0, target: 0, mic: false, screen: false, gesture: false, cam: false,
            rx: [], lastNet: null, msgs: 0, curAi: null, curMe: null };

/* ===================================================== ARC REACTOR CORE */
const cv = $('#core'), cx = cv.getContext('2d');
let W = 0, H = 0, DPR = Math.min(2, devicePixelRatio || 1);
function resize() { const r = cv.getBoundingClientRect(); W = r.width; H = r.height; cv.width = W * DPR; cv.height = H * DPR; cx.setTransform(DPR, 0, 0, DPR, 0, 0); }
addEventListener('resize', resize);
const COL = { idle: [255,128,64], listening: [150,200,255], thinking: [255,210,63], speaking: [255,128,64], error: [255,59,92] };
const CY = a => `rgba(200,140,255,${a})`, MG = a => `rgba(255,90,216,${a})`;
function hexPath(r, rot) { cx.beginPath(); for (let i = 0; i <= 6; i++) { const a = rot + i * Math.PI / 3 - Math.PI / 2;
  i ? cx.lineTo(Math.cos(a) * r, Math.sin(a) * r) : cx.moveTo(Math.cos(a) * r, Math.sin(a) * r); } }
let t0 = performance.now(), hidden = false;
document.addEventListener('visibilitychange', () => hidden = document.hidden);
const particles = Array.from({length: 70}, () => ({ a: Math.random()*6.283, r: Math.random(), s: .002 + Math.random()*.004 }));

let lastCore = 0;
function draw(now) {
  requestAnimationFrame(draw);
  const busy = S.state === 'speaking' || S.state === 'thinking' || S.level > .03;
  if (hidden || now - lastCore < (busy ? 33 : 50)) return;
  lastCore = now;
  if (cv.clientWidth !== Math.round(W) || cv.clientHeight !== Math.round(H)) resize();
  if (!W || !H) return;
  const t = (now - t0) / 1000;
  S.level += (S.target - S.level) * .22; S.target *= .9;
  cx.clearRect(0, 0, W, H);
  AV.tick(now, t);
}
function lookAt(x, y) { AV.look(x - .5, y - .5, true); }

/* ===================================================== HOLOGRAM PEDESTAL (canvas, under the avatar) */
function drawPedestal(X, Y, R, t, L) {
  const st = S.state, col = st === 'listening' ? [120, 200, 255] : st === 'thinking' ? [190, 150, 255] : [90, 160, 255];
  const c = a => `rgba(${col[0]},${col[1]},${col[2]},${a})`;
  // light beam rising from the disc
  const beam = cx.createLinearGradient(0, Y - R * 1.9, 0, Y);
  beam.addColorStop(0, c(0)); beam.addColorStop(1, c(.18 + L * .2));
  cx.fillStyle = beam; cx.beginPath(); cx.moveTo(X - R * .55, Y); cx.lineTo(X - R * .9, Y - R * 1.9); cx.lineTo(X + R * .9, Y - R * 1.9); cx.lineTo(X + R * .55, Y); cx.fill();
  // disc + rings (perspective ellipses)
  const ell = (r, a, w) => { cx.beginPath(); cx.ellipse(X, Y, r, r * .22, 0, 0, 6.283); cx.lineWidth = w; cx.strokeStyle = c(a); cx.stroke(); };
  const g = cx.createRadialGradient(X, Y, 0, X, Y, R * .62); g.addColorStop(0, c(.55 + L * .3)); g.addColorStop(1, c(0));
  cx.save(); cx.scale(1, .22); cx.fillStyle = g; cx.beginPath(); cx.arc(X, Y / .22, R * .62, 0, 6.283); cx.fill(); cx.restore();
  ell(R * .62, .9, 2.5); ell(R * .5, .5, 1.2); ell(R * (.78 + L * .08), .35 + L * .4, 1.5);
  cx.save(); cx.setLineDash([6, 10]); cx.lineDashOffset = -t * 30; ell(R * .92, .45, 1.2); cx.restore();
  // rising particles
  for (let i = 0; i < 26; i++) { const k = (i * 37.7 + t * (18 + i % 5 * 6)) % 100 / 100, a = i * 2.39;
    const px = X + Math.cos(a) * R * .5 * (1 - k * .4), py = Y - k * R * 1.7;
    cx.fillStyle = c((1 - k) * .7); cx.fillRect(px, py, 2, 2); }
}

/* ===================================================== OCEAN ORB CORE (no human face)
   A living energy orb drawn on the core canvas. Same API as the old avatar (tick / setMood / look / gesture):
   • idle: slow breathing glow, plasma swirling inside, thin rings drifting
   • listening: calm cyan, rings tighten, follows your cursor with a soft highlight
   • thinking: violet, rings spin faster, orbiting sparks
   • speaking: brighter, pulses with her voice level + a radial waveform around the orb
   • moods: smile/laugh = warm gold flash, sorry = soft red, surprised = white ripple; wave = ripple ring */
const AV = (() => {
  const el = $('#avatar'); if (el) el.style.display = 'none';
  let gx = 0, gy = 0, hx = 0, hy = 0, lookT = 0, mood = null, moodUntil = 0, ripples = [], prev = 0;
  const col = [90, 210, 255], tgt = [90, 210, 255];
  const bars = Array.from({ length: 120 }, () => 0);
  const sparks = Array.from({ length: 46 }, (_, i) => ({ a: Math.random() * 6.283, r: 1.15 + Math.random() * .9, s: (.15 + Math.random() * .45) * (i % 2 ? 1 : -1), z: Math.random() }));
  function setMood(m, ms) { mood = m; moodUntil = performance.now() + ms; if (m === 'surprised' || m === 'laugh') ripples.push({ t: performance.now(), c: [255, 255, 255] }); }
  function look(x, y) { gx = Math.max(-1, Math.min(1, x * 2)); gy = Math.max(-1, Math.min(1, y * 2)); lookT = performance.now(); }
  function gesture() { ripples.push({ t: performance.now(), c: col.slice() }); }
  addEventListener('mousemove', e => look(e.clientX / innerWidth - .5, e.clientY / innerHeight - .5));
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

  function tick(now, t) {
    if (!W || !H) return;
    if (!isFinite(S.level)) S.level = 0;                       // a bad level value must never kill the orb
    if (window.V3RING) return window.V3RING(cx, W, H, t, S, now);   // v3 layout: human avatar + hologram rings
    if (!isFinite(S.target)) S.target = 0;
    const st = S.state, L = Math.max(0, Math.min(1, S.level * 1.6)), moodOn = mood && now < moodUntil;
    // colour per state / mood
    const base = st === 'thinking' ? [170, 135, 255] : st === 'speaking' ? [110, 225, 255] : st === 'listening' ? [80, 205, 255] : [70, 170, 255];
    const m = !moodOn ? base : /smile|laugh/.test(mood) ? [255, 196, 110] : mood === 'sorry' ? [255, 110, 120] : base;
    for (let i = 0; i < 3; i++) { tgt[i] = m[i]; col[i] += (tgt[i] - col[i]) * .08; }
    if (now - lookT > 3500) { gx *= .96; gy *= .96; }
    hx += (gx - hx) * .07; hy += (gy - hy) * .07;
    const X = W / 2, Y = H * .45, breathe = Math.sin(t * 1.3) * .5 + .5;
    const R = Math.min(W, H) * .16 * (1 + breathe * .025 + L * .16);
    if (st === 'speaking' && L - prev > .18) ripples.push({ t: now, c: col.slice(), small: true });
    prev = L;
    cx.save();
    // outer glow
    let g = cx.createRadialGradient(X, Y, R * .4, X, Y, R * (2.6 + L * .6));
    g.addColorStop(0, rgba(col, .34 + L * .25)); g.addColorStop(.45, rgba(col, .10 + L * .08)); g.addColorStop(1, rgba(col, 0));
    cx.fillStyle = g; cx.beginPath(); cx.arc(X, Y, R * (2.6 + L * .6), 0, 6.283); cx.fill();
    // rings
    const spin = st === 'thinking' ? 1.8 : st === 'speaking' ? 1.0 : .35;
    const ring = (r, w, a, dash, sp) => { cx.save(); cx.translate(X, Y); cx.rotate(t * sp * spin);
      cx.setLineDash(dash); cx.lineWidth = w; cx.strokeStyle = rgba(col, a); cx.beginPath(); cx.arc(0, 0, r, 0, 6.283); cx.stroke(); cx.restore(); };
    const tight = st === 'listening' ? .94 : 1;
    ring(R * 1.42 * tight, 1.2, .55, [R * .9, R * .25], .25);
    ring(R * 1.7 * tight, 1, .32, [2, 9], -.18);
    ring(R * 2.02 * tight, 2.2, .22, [R * .35, R * 1.6], .1);
    // radial waveform while speaking / listening to the mic
    const amp = st === 'speaking' ? L : st === 'listening' ? L * .6 : 0;
    cx.lineWidth = 2; cx.strokeStyle = rgba(col, .75); cx.beginPath();
    for (let i = 0; i < bars.length; i++) {
      const a = i / bars.length * 6.283, n = (Math.sin(a * 5 + t * 7) + Math.sin(a * 11 - t * 9) * .6 + Math.sin(a * 3 + t * 3) * .4) / 2;
      bars[i] += (Math.max(0, n) * amp * R * .55 - bars[i]) * .35;
      const r0 = R * 1.14, r1 = r0 + 2 + bars[i];
      cx.moveTo(X + Math.cos(a) * r0, Y + Math.sin(a) * r0); cx.lineTo(X + Math.cos(a) * r1, Y + Math.sin(a) * r1);
    }
    cx.stroke();
    // orb body
    g = cx.createRadialGradient(X - R * .25 + hx * R * .18, Y - R * .3 + hy * R * .18, R * .05, X, Y, R);
    g.addColorStop(0, rgba([235, 250, 255], .95)); g.addColorStop(.28, rgba(col, .9)); g.addColorStop(.75, rgba(col.map(v => v * .45), .85));
    g.addColorStop(1, rgba(col.map(v => v * .25), .9));
    cx.fillStyle = g; cx.beginPath(); cx.arc(X, Y, R, 0, 6.283); cx.fill();
    // plasma swirling inside (additive)
    cx.save(); cx.beginPath(); cx.arc(X, Y, R * .985, 0, 6.283); cx.clip(); cx.globalCompositeOperation = 'lighter';
    for (let k = 0; k < 4; k++) {
      const a = t * (.5 + k * .23) * (k % 2 ? -1 : 1) * spin + k * 1.7, rr = R * (.35 + .12 * Math.sin(t * .9 + k));
      const px = X + Math.cos(a) * rr * .6 + hx * R * .12, py = Y + Math.sin(a * 1.3) * rr * .5 + hy * R * .12;
      const pg = cx.createRadialGradient(px, py, 0, px, py, R * (.55 + L * .3));
      pg.addColorStop(0, rgba(k % 2 ? [255, 255, 255] : col, .22 + L * .25)); pg.addColorStop(1, rgba(col, 0));
      cx.fillStyle = pg; cx.beginPath(); cx.arc(px, py, R * (.55 + L * .3), 0, 6.283); cx.fill();
    }
    cx.restore();
    // rim + specular highlight (drifts toward your cursor, like it's looking at you)
    cx.lineWidth = 1.6; cx.strokeStyle = rgba([220, 245, 255], .55 + L * .3); cx.beginPath(); cx.arc(X, Y, R, 0, 6.283); cx.stroke();
    const sx = X - R * .38 + hx * R * .22, sy = Y - R * .42 + hy * R * .22;
    g = cx.createRadialGradient(sx, sy, 0, sx, sy, R * .32); g.addColorStop(0, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    cx.fillStyle = g; cx.beginPath(); cx.arc(sx, sy, R * .32, 0, 6.283); cx.fill();
    // orbiting sparks
    for (const p of sparks) {
      p.a += p.s * .02 * (st === 'thinking' ? 3 : 1);
      const rr = R * p.r * (st === 'listening' ? .95 : 1), px = X + Math.cos(p.a) * rr, py = Y + Math.sin(p.a) * rr * .38;
      cx.fillStyle = rgba(col, .25 + p.z * .55); cx.fillRect(px, py, 1.5 + p.z * 1.5, 1.5 + p.z * 1.5);
    }
    // ripples (greeting wave, surprise, stressed syllables)
    ripples = ripples.filter(r => now - r.t < (r.small ? 700 : 1400));
    for (const r of ripples) { const k = (now - r.t) / (r.small ? 700 : 1400);
      cx.lineWidth = r.small ? 1.2 : 2.5; cx.strokeStyle = rgba(r.c, (1 - k) * (r.small ? .35 : .7));
      cx.beginPath(); cx.arc(X, Y, R * (1.05 + k * (r.small ? .6 : 1.6)), 0, 6.283); cx.stroke(); }
    cx.restore();
  }
  return { tick, setMood, look, gesture };
})();

// moods from what OCEAN is doing
bus_on('tool', d => { if (d.state === 'done') AV.setMood(/holo_model|holo_from|library|sketch/.test(d.name) ? 'surprised' : 'smile', 2200);
  else if (d.state === 'error') AV.setMood('sorry', 2600); });
bus_on('error', () => AV.setMood('sorry', 2600));
bus_on('user_text', () => AV.setMood('neutral', 600));
bus_on('wake', () => AV.gesture('wave', 1800));
let _greeted = false; bus_on('state', d => { if (d.state === 'speaking' && !_greeted) { _greeted = true; AV.gesture('wave', 2200); } });
bus_on('ai_text', d => { const x = (d.text || '').toLowerCase();
  if (/(ha ?ha|hehe|😂|🤣|😄|\blol\b|haha)/.test(x)) AV.setMood('laugh', 1600);
  else if (/(sorry|oops|maaf)/.test(x)) AV.setMood('sorry', 1400);
  else if (/(wow|great|awesome|badhiya|zabardast|😊|done)/.test(x)) AV.setMood('smile', 1800); });

/* ===================================================== NIGHT CITY BACKDROP (blue / violet neon, drawn once) */
(function cityBackdrop() {
  const bg = document.createElement('canvas'); bg.id = 'city-bg'; document.body.prepend(bg);
  let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  function paint() {
    const P = { sky: ['#07020f', '#14052a', '#22073f', '#07020f'], glowA: 'rgba(150,60,255,.18)', glowB: 'rgba(200,70,255,.13)',
          build: ['#1c0b3a', '#140829', '#0b0418'], litA: [190, 120, 255], litB: [255, 110, 230], streak: 'rgba(210,90,255,.5)', vig: 'rgba(6,2,14,.6)' };
    const w = bg.width = innerWidth, h = bg.height = innerHeight, c = bg.getContext('2d'); seed = 11;
    const sky = c.createLinearGradient(0, 0, 0, h);
    sky.addColorStop(0, P.sky[0]); sky.addColorStop(.5, P.sky[1]); sky.addColorStop(.78, P.sky[2]); sky.addColorStop(1, P.sky[3]);
    c.fillStyle = sky; c.fillRect(0, 0, w, h);
    for (let k = 0; k < 3; k++) { const gx = w * (.15 + k * .35), gl = c.createRadialGradient(gx, h * .55, 0, gx, h * .55, w * .35);
      gl.addColorStop(0, k === 1 ? P.glowA : P.glowB); gl.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = gl; c.fillRect(0, 0, w, h); }
    const horizon = h * .74;
    [[.6, P.build[0], .4, 1], [.8, P.build[1], .7, 2], [1, P.build[2], 1, 3]].forEach(([scale, col, lights, layer]) => {
      let x = -20;
      while (x < w + 20) {
        const bw = 16 + rnd() * 50 * scale, bh = (50 + rnd() * 300 * scale) * (layer === 3 && rnd() > .85 ? 1.8 : 1);
        const top = horizon - bh * (layer === 1 ? .75 : 1) + (layer - 1) * 26;
        c.fillStyle = col; c.fillRect(x, top, bw, h - top);
        for (let yy = top + 5; yy < h; yy += 7) for (let xx = x + 3; xx < x + bw - 3; xx += 6)
          if (rnd() > .9) { const a = rnd() > .45 ? P.litA : P.litB; c.fillStyle = `rgba(${a[0]},${a[1]},${a[2]},${.28 * lights + rnd() * .38 * lights})`; c.fillRect(xx, yy, 1.6, 1.6); }
        x += bw + rnd() * 7;
      }
    });
    c.strokeStyle = P.streak; c.lineWidth = 3;                        // neon streaks (top-right)
    for (let k = 0; k < 4; k++) { c.beginPath(); c.moveTo(w * .78 + k * 22, 0); c.lineTo(w, h * .08 + k * 14); c.stroke(); }
    const v = c.createRadialGradient(w / 2, h / 2, h * .3, w / 2, h / 2, h);
    v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, P.vig); c.fillStyle = v; c.fillRect(0, 0, w, h);
  }
  window.repaintCity = paint;
  paint(); let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(paint, 200); });
})();

/* ===================================================== STATE */
const LABEL = { idle: ['STANDBY', 'Say something or press Ctrl+Alt+F'], listening: ['LISTENING', 'Go ahead, I\'m all ears'],
  thinking: ['PROCESSING', 'Working on it…'], speaking: ['SPEAKING', ''], error: ['OFFLINE', 'Check settings / internet'],
  connecting: ['CONNECTING', 'Linking to Gemini Live…'] };
function setState(st, sub) {
  S.state = st === 'connecting' ? 'thinking' : st;
  const [a, b] = LABEL[st] || LABEL.idle;
  $('#state-text').textContent = a; $('#state-sub').textContent = sub ?? b;
}

/* ===================================================== GAUGES / NET */
function gauge(name, pct, label) {
  const el = document.querySelector(`.gauge[data-g=${name}]`); if (!el) return;
  const v = pct == null ? 0 : pct;
  el.querySelector('.val').style.strokeDashoffset = 264 - 264 * v / 100;
  el.querySelector('b').textContent = pct == null ? 'AC' : Math.round(v) + '%';
  el.classList.toggle('hot', name !== 'bat' && v > 70); el.classList.toggle('crit', name === 'bat' ? v < 15 : v > 90);
  if (label) el.querySelector('small').textContent = label;
}
const fmtRate = b => b > 1048576 ? (b/1048576).toFixed(1) + ' MB/s' : (b/1024).toFixed(0) + ' KB/s';
function onStats(d) {
  gauge('cpu', d.cpu); gauge('ram', d.ram); gauge('bat', d.battery, d.plugged ? 'CHARGING' : 'BATTERY');
  $('#disk-bar').style.width = d.disk + '%'; $('#disk-val').textContent = Math.round(d.disk) + '%';
  $('#ram-detail').textContent = `${d.ram_used_gb} / ${d.ram_total_gb} GB`;
  if (S.lastNet) { const dt = Math.max(.2, d.time - S.lastNet.time);
    const rx = (d.net_rx - S.lastNet.net_rx) / dt, tx = (d.net_tx - S.lastNet.net_tx) / dt;
    $('#net-rx').textContent = fmtRate(rx); $('#net-tx').textContent = fmtRate(tx);
    S.rx.push(rx); if (S.rx.length > 60) S.rx.shift(); spark(); }
  S.lastNet = d;
}
const sp = $('#net-spark'), spx = sp.getContext('2d');
function spark() {
  const w = sp.width = sp.clientWidth * DPR, h = sp.height = 60 * DPR, max = Math.max(50000, ...S.rx);
  spx.clearRect(0, 0, w, h); spx.beginPath();
  S.rx.forEach((v, i) => { const x = i / 59 * w, y = h - v / max * (h - 6) - 3; i ? spx.lineTo(x, y) : spx.moveTo(x, y); });
  spx.strokeStyle = '#e04bff'; spx.lineWidth = 1.5 * DPR; spx.stroke();
  spx.lineTo(w, h); spx.lineTo(0, h); spx.closePath();
  const g = spx.createLinearGradient(0, 0, 0, h); g.addColorStop(0, 'rgba(224,75,255,.35)'); g.addColorStop(1, 'rgba(224,75,255,0)');
  spx.fillStyle = g; spx.fill();
}
$('#btn-speed').onclick = async () => {
  const b = $('#btn-speed'); b.classList.add('busy'); b.lastChild.textContent = 'TESTING…';
  $('#speed-result').classList.remove('hidden'); ['#sp-down','#sp-up','#sp-ping'].forEach(s => $(s).textContent = '…');
  const r = await call('speed_test');
  countUp('#sp-down', r.download_mbps); countUp('#sp-up', r.upload_mbps); countUp('#sp-ping', r.ping_ms || 0, 0);
  b.classList.remove('busy'); b.lastChild.textContent = `SPEED TEST · ${r.seconds_taken}s`;
};
function countUp(sel, val, dec = 1) { const el = $(sel), st = performance.now();
  (function f(n) { const k = Math.min(1, (n - st) / 700); el.textContent = (val * (1 - Math.pow(1 - k, 3))).toFixed(dec); if (k < 1) requestAnimationFrame(f); })(st); }

/* ===================================================== CHAT / CAPTION / OPS */
function caption(who, text) {
  $('#live-caption').classList.toggle('user', who === 'me');
  $('#live-caption .who').textContent = who === 'me' ? 'YOU' : 'OCEAN'; $('#caption-text').textContent = text;
}
function addMsg(who, text, stream) {
  const chat = $('#chat'); let el = stream ? (who === 'ai' ? S.curAi : S.curMe) : null;
  if (!el) { el = document.createElement('div'); el.className = 'msg ' + who;
    el.innerHTML = `<span class="meta">${who === 'ai' ? 'OCEAN' : 'YOU'} · ${new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</span><span class="tx"></span>`;
    chat.appendChild(el); $('#chat-count').textContent = ++S.msgs;
    if (stream) who === 'ai' ? S.curAi = el : S.curMe = el; }
  const tx = el.querySelector('.tx'); tx.textContent = stream ? tx.textContent + text : text;
  caption(who, tx.textContent.slice(-220)); chat.scrollTop = chat.scrollHeight;
}
const OPNAMES = { find_files:'Searching files', file_info:'Reading file details', move_files:'Moving files', copy_files:'Copying files',
  delete_files:'Recycling files', open_app:'Launching app', internet_speed:'Speed test', play_youtube:'YouTube', click_on:'Vision click',
  look_at_screen:'Reading screen', create_3d_model:'Building 3D model', modify_3d_model:'Editing 3D model', system_status:'System scan' };
function onTool(d) {
  const ops = $('#ops'); let li = d.state !== 'start' && ops.querySelector(`li[data-n="${d.name}"].start`);
  if (!li) { li = document.createElement('li'); li.dataset.n = d.name; ops.prepend(li); }
  li.className = d.state;
  const arg = d.args ? Object.values(d.args).filter(v => typeof v !== 'boolean').join(', ') : '';
  li.innerHTML = `<i>${d.state === 'start' ? '◌' : d.state === 'done' ? '✔' : '✖'}</i><b>${OPNAMES[d.name] || d.name}</b><span title="${(d.summary||arg).replace(/"/g,'')}">${d.state==='start'?arg:(d.summary||'')}</span>${d.ms?`<em style="font-style:normal">${d.ms}ms</em>`:''}`;
  while (ops.children.length > 30) ops.lastChild.remove();
}

/* ===================================================== CAMERA / HANDS / FACE */
const cam = $('#cam-canvas'), cc = cam.getContext('2d');
let lastVision = 0;
setInterval(() => {                                   // stale overlays (old hands/face) vanish after 0.4 s
  if (lastVision && performance.now() - lastVision > 400) { cc.clearRect(0, 0, cam.width, cam.height); lastVision = 0; }
}, 200);
const HAND = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
function onVision(d) {
  $('#cam-box').classList.add('live');
  const w = cam.width, h = cam.height; cc.clearRect(0, 0, w, h);
  if (!$('#cam-img').getAttribute('src')) { cc.fillStyle = 'rgba(6,10,16,.85)'; cc.fillRect(0, 0, w, h); }
  if (d.face && !$('#lock').classList.contains('hidden')) lockFace(d.face);
  if (d.face && d.face.length) { let sx = 0, sy = 0; d.face.forEach(p => { sx += p[0]; sy += p[1]; }); lookAt(sx / d.face.length, sy / d.face.length); }
  (d.hands || []).forEach(pts => {
    cc.strokeStyle = '#ffb048'; cc.lineWidth = 2; cc.shadowColor = '#ffb048'; cc.shadowBlur = 8;
    HAND.forEach(([a,b]) => { cc.beginPath(); cc.moveTo(pts[a][0]*w, pts[a][1]*h); cc.lineTo(pts[b][0]*w, pts[b][1]*h); cc.stroke(); });
    cc.shadowBlur = 0; pts.forEach((p,i) => { cc.fillStyle = (i===4||i===8) ? '#6fd6cf' : '#e6e1d8'; cc.beginPath(); cc.arc(p[0]*w, p[1]*h, i===8?4:2.2, 0, 6.3); cc.fill(); });
  });
  // face dots are drawn only on the Face ID lock screen (lockFace), never in the normal camera view
  lastVision = performance.now();
  if (d.gesture) { cc.fillStyle = '#6fd6cf'; cc.font = '11px Consolas'; cc.fillText('▶ ' + d.gesture.toUpperCase(), 8, h - 10); }
  $('#cam-mode').textContent = d.mode || 'TRACKING';
}
/* OCEAN Lens result card: photo, name, confidence bar, what was read, tip */
function showLens(d) {
  let el = $('#lens-card');
  if (!el) { el = document.createElement('div'); el.id = 'lens-card'; document.body.appendChild(el); }
  const c = Math.max(0, Math.min(100, d.conf | 0)), tone = c >= 80 ? 'hi' : c >= 55 ? 'mid' : 'lo';
  const esc = s => String(s || '').replace(/[&<>]/g, x => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[x]);
  el.className = 'show ' + tone;
  el.innerHTML = `<div class="lc-head"><span class="lc-tag">OCEAN LENS</span><span class="lc-time">${d.seconds}s</span>
    <button class="lc-x" aria-label="Close">×</button></div>
    <img class="lc-img" src="${d.src}" alt="">
    <div class="lc-name">${esc(d.name)}</div>
    <div class="lc-conf"><div class="lc-bar"><i style="width:${c}%"></i></div><b>${c}%</b><span>${c >= 80 ? 'sure' : c >= 55 ? 'likely' : 'not sure'}</span></div>
    ${d.evidence ? `<div class="lc-row"><em>Saw</em>${esc(d.evidence)}</div>` : ''}
    ${d.what ? `<div class="lc-row"><em>What</em>${esc(d.what)}</div>` : ''}
    ${d.tip && d.tip !== '-' && c < 70 ? `<div class="lc-tip">${esc(d.tip)}</div>` : ''}`;
  el.querySelector('.lc-x').onclick = () => el.className = '';
  clearTimeout(el._t); el._t = setTimeout(() => el.className = '', 25000);
}
function vis(id, on, txt) { const el = $(id); el.classList.toggle('on', on); el.querySelector('em').textContent = txt ?? (on ? 'ON' : 'OFF'); }

/* ===================================================== CONTROLS */
async function toggle(key, fn, btn, visId) {
  S[key] = !S[key]; $(btn).classList.toggle('on', S[key]);
  if (visId) vis(visId, S[key]);
  const r = await call(fn, S[key]);
  if (r && r.error) { S[key] = false; $(btn).classList.remove('on'); if (visId) vis(visId, false); toast(r.error); }
  if (key === 'gesture' && !S[key]) { $('#cam-box').classList.remove('live'); $('#cam-mode').textContent = 'IDLE'; }
}
$('#btn-mic').onclick = () => toggle('mic', 'set_mic', '#btn-mic');
$('#btn-screen').onclick = () => toggle('screen', 'set_screen_share', '#btn-screen', '#vis-screen');
$('#btn-gesture').onclick = () => toggle('gesture', 'set_gesture', '#btn-gesture', '#vis-gesture');
$('#btn-cam').onclick = () => toggle('camv', 'set_camera', '#btn-cam');
$('#btn-holo').onclick = () => { $('#holo').classList.contains('hidden') ? openHolo() : closeHolo(); };
$('#btn-face').onclick = async () => { $('#btn-face').classList.add('on'); vis('#vis-face', true, 'SCANNING'); vis('#vis-cam', true);
  const r = await call('face_scan'); $('#btn-face').classList.remove('on'); vis('#vis-cam', S.gesture);
  vis('#vis-face', !!(r && r.ok), r && r.ok ? (r.label || 'VERIFIED') : 'FAILED'); if (r && r.message) toast(r.message); };
$('#btn-settings').onclick = async () => { const c = await call('get_settings') || {};
  $('#s-key').value = c.api_key || ''; $('#s-name').value = c.user_name || ''; $('#s-voice').value = c.voice || 'Kore';
  $('#s-duplex').checked = !!c.half_duplex; $('#s-micstart').checked = !!c.mic_on_start; $('#s-autostart').checked = !!c.autostart;
  $('#s-yt').value = c.youtube_channel_url || ''; $('#s-facelock').checked = !!c.face_lock; $('#s-pin').value = (c.face_pin_hash || c.face_pin) ? '••••' : ''; $('#s-mail').value = c.email_address || ''; $('#s-mailpw').value = c.email_app_password || ''; $('#s-wake').checked = !!c.wake_word; $('#s-brief').checked = c.morning_briefing !== false; $('#s-tg').value = c.telegram_token || '';
  if (c.bot_username && !c.phone_paired) { const u = `https://t.me/${c.bot_username}?start=${c.pair_code}`;
    $('#s-pair').innerHTML = `📱 Pair in one tap: open <a href="#" id="s-pairlink">t.me/${c.bot_username}</a> → press <b>START</b> (or send <b>/pair ${c.pair_code}</b>)`;
    $('#s-pairlink').onclick = e => { e.preventDefault(); call('open_link', u); }; }
  else $('#s-pair').textContent = c.phone_paired ? '✅ Phone paired' : (c.telegram_token ? `Send  /pair ${c.pair_code}  to your bot from your phone` : 'Create a bot with @BotFather in Telegram, paste its token, save, then send /pair <code>');
  $('#s-pinch').value = c.pinch_k || 1; $('#s-pinch-v').textContent = '· ' + (c.pinch_k || 1); open('#settings'); loadMemory(); };
$('#s-pinch').oninput = e => $('#s-pinch-v').textContent = '· ' + e.target.value;
$('#get-bot').onclick = e => { e.preventDefault(); call('open_link', 'https://core.telegram.org/bots/tutorial#obtain-your-bot-token'); };
$('#get-apppw').onclick = e => { e.preventDefault(); call('open_link', 'https://myaccount.google.com/apppasswords'); };
async function loadMemory() { const r = await call('memory_list') || { facts: [], diary: [] };
  $('#mem-size').textContent = `· ${r.facts.length} facts · ${r.size_kb || 0} KB`;
  const ul = $('#mem-list'); ul.innerHTML = r.facts.length ? '' : '<li><span>Nothing yet — talk to OCEAN and she will learn.</span></li>';
  r.facts.forEach(f => { const li = document.createElement('li'); li.innerHTML = `<em>${f.kind}</em><span></span><button title="Forget">✕</button>`;
    li.querySelector('span').textContent = f.text; li.querySelector('button').onclick = async () => { await call('memory_delete', f.id); li.remove(); }; ul.appendChild(li); });
  const dl = $('#mem-diary'); dl.innerHTML = r.diary.length ? '' : '<li><span>No diary yet.</span></li>';
  r.diary.forEach(d => { const li = document.createElement('li'); li.innerHTML = `<b>${d.day}</b><span></span>`; li.querySelector('span').textContent = d.text; dl.appendChild(li); }); }
$('#s-enroll').onclick = async () => { close('#settings'); toast('Look at the camera for 4 seconds…'); const r = await call('enroll_face'); toast(r.message || 'Done'); };
$('#s-save').onclick = async () => { await call('save_settings', { api_key: $('#s-key').value.trim(), user_name: $('#s-name').value.trim() || 'Boss',
  voice: $('#s-voice').value, half_duplex: $('#s-duplex').checked, mic_on_start: $('#s-micstart').checked,
  autostart: $('#s-autostart').checked, youtube_channel_url: $('#s-yt').value.trim(), face_lock: $('#s-facelock').checked, face_pin: $('#s-pin').value.trim(), email_address: $('#s-mail').value.trim(), email_app_password: $('#s-mailpw').value.trim(), pinch_k: +$('#s-pinch').value, wake_word: $('#s-wake').checked, morning_briefing: $('#s-brief').checked, telegram_token: $('#s-tg').value.trim() }); close('#settings'); toast('Settings saved · reconnecting'); };
$('#get-key').onclick = e => { e.preventDefault(); call('open_link', 'https://aistudio.google.com/apikey'); };
document.querySelectorAll('[data-close]').forEach(b => b.onclick = () => close('#' + b.dataset.close));
document.querySelectorAll('.drawer').forEach(d => d.addEventListener('mousedown', e => { if (e.target === d) close('#' + d.id); }));
document.querySelectorAll('[data-win]').forEach(b => b.onclick = () => call('window', b.dataset.win));
document.querySelectorAll('[data-say]').forEach(b => b.onclick = () => send(b.dataset.say));
$('#cmd').onsubmit = e => { e.preventDefault(); const v = $('#cmd-input').value.trim(); if (v) { send(v); $('#cmd-input').value = ''; } };
addEventListener('keydown', e => { if (e.key === 'Escape') { document.querySelectorAll('.drawer:not(.hidden)').forEach(d => d.classList.add('hidden')); call('interrupt'); }
  if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') { e.preventDefault(); $('#cmd-input').focus(); } });
function send(text) { addMsg('me', text); call('send_text', text); }
function open(s) { $(s).classList.remove('hidden'); } function close(s) { $(s).classList.add('hidden'); }
let tt; function toast(m) { const el = $('#toast'); el.textContent = m; el.classList.add('show'); clearTimeout(tt); tt = setTimeout(() => el.classList.remove('show'), 3200); }

/* ===================================================== HOLOGRAM 2.0
   Every part is a SPEC {type,label,pos,size|radius|height,rot,color,mat,anim} → geometry is rebuilt from specs, so parts
   can be picked, moved, scaled, recoloured, mirrored, animated, exploded, labelled, saved (only on request) and exported. */
const HG = { specs: [], parts: [], strokes: [], cur: {}, hands: [], extr: null, yaw: .7, pitch: .42, zoom: 1, tz: 1,
             spin: true, open: false, hands_on: false, g: null, last: 0, dirty: true, title: '', sel: -1, view: 'solid',
             explode: 0, texplode: 0, labels: false, snap: true, undo: [], redo: [], scanAt: 0, t0: performance.now(),
             tool: 'free', user: [], shape: {}, drag: null, guide: false, pan: [0, 0, 0] };
const hc = $('#holo-canvas'), hx = hc.getContext('2d');
const COLORS = { cyan: '#7fe3ff', orange: '#ff9a4c', red: '#ff5a6e', green: '#6ff2a0', yellow: '#ffd56b', purple: '#c99bff', white: '#f2f6fb', blue: '#6aa8ff' };
function openHolo() { $('#holo').classList.remove('hidden'); HG.open = true; HG.dirty = true; }
function closeHolo() { $('#holo').classList.add('hidden', 'full'); $('#holo').classList.remove('full'); HG.open = false;
  if (HG.hands_on) { call('set_hand_mode', ''); setHandsBtn(false); } }
$('#holo-close').onclick = closeHolo;
$('#holo-hands').onclick = async () => { const on = !HG.hands_on;
  const r = await call('set_hand_mode', on ? 'holo' : ''); if (r && r.error) return toast(r.error); setHandsBtn(on); };
function setHandsBtn(on) { HG.hands_on = on; $('#holo-hands').classList.toggle('on', on); $('#holo-hands').textContent = on ? '✋ HANDS ON' : '✋ HANDS OFF'; }
function setHMode(m) { setHandsBtn(m === 'holo'); }
$('#holo-clear').onclick = () => { pushUndo(); clearHolo(); call('holo_clear'); };
$('#holo-extrude').onclick = async () => {
  if (!HG.strokes.length && !Object.keys(HG.cur).length) return toast('Draw something first — HANDS ON, then pinch to draw');
  const b = $('#holo-extrude'); b.classList.add('busy'); holoHint('Reading your sketch…');
  const r = await call('holo_sketch', ''); b.classList.remove('busy');
  if (r && r.error) { toast('AI busy — making a quick 3D from the lines instead'); extrude(); } };
$('#holo-form').onsubmit = e => { e.preventDefault(); const v = $('#holo-input').value.trim(); if (!v) return;
  $('#holo-input').value = ''; holoHint('Drawing with code…'); call('holo_design', v, !!HG.specs.length && /\b(make|change|add|remove|bigger|smaller|longer|shorter|wider|color|colour)\b/i.test(v)); };
function holoHint(t) { $('#holo-hint').textContent = t; }
function clearHolo() { HG.user = []; HG.shape = {}; HG.specs = []; HG.parts = []; HG.strokes = []; HG.cur = {}; HG.extr = null; HG.g = null;
  HG.title = ''; HG.sel = -1; $('#holo-dims').textContent = ''; $('#holo-name').textContent = 'WORKSPACE'; HG.dirty = true; }

/* ---------- geometry */
function rotFn(p) {
  const [rx, ry, rz] = (p.rot || [0,0,0]).map(v => (v || 0) * Math.PI / 180), [px, py, pz] = p.pos || [0,0,0];
  const cx1 = Math.cos(rx), sx1 = Math.sin(rx), cy1 = Math.cos(ry), sy1 = Math.sin(ry), cz1 = Math.cos(rz), sz1 = Math.sin(rz);
  return v => { let [x, y, z] = v;
    [y, z] = [y*cx1 - z*sx1, y*sx1 + z*cx1]; [x, z] = [x*cy1 + z*sy1, -x*sy1 + z*cy1]; [x, y] = [x*cz1 - y*sz1, x*sz1 + y*cz1];
    return [x + px, y + py, z + pz]; };
}
function partGeo(p) {
  const E = [], F = [], N = 16, t = p.type || 'box', R = rotFn(p);
  if (t === 'box') { const [a, b, c] = (p.size || [.1,.1,.1]).map(v => v / 2);
    const V = [[-a,-b,-c],[a,-b,-c],[a,b,-c],[-a,b,-c],[-a,-b,c],[a,-b,c],[a,b,c],[-a,b,c]].map(R);
    [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]].forEach(([i,j]) => E.push([V[i], V[j]]));
    [[0,1,2,3],[4,5,6,7],[0,1,5,4],[2,3,7,6],[1,2,6,5],[0,3,7,4]].forEach(f => F.push(f.map(i => V[i]))); }
  else if (t === 'cylinder' || t === 'cone' || t === 'torus') {
    if (t === 'torus') { const R0 = p.radius || .2, r0 = p.tube || R0 * .15, M = 18, K = 8;
      const P = (i, j) => { const a = i / M * 6.283, b = j / K * 6.283; return R([(R0 + r0 * Math.cos(b)) * Math.cos(a), (R0 + r0 * Math.cos(b)) * Math.sin(a), r0 * Math.sin(b)]); };
      for (let i = 0; i < M; i++) for (let j = 0; j < K; j++) { const a = P(i, j), b = P(i + 1, j), c = P(i + 1, j + 1), d = P(i, j + 1);
        F.push([a, b, c, d]); if (j % 2 === 0) E.push([a, b]); if (i % 3 === 0) E.push([a, d]); } }
    else { const r = p.radius || .05, h = (p.height || .1) / 2, rt = t === 'cone' ? 0.0001 : r;
      const B = [], T = []; for (let i = 0; i < N; i++) { const a = i / N * 6.283; B.push(R([Math.cos(a)*r, Math.sin(a)*r, -h])); T.push(R([Math.cos(a)*rt, Math.sin(a)*rt, h])); }
      for (let i = 0; i < N; i++) { const j = (i + 1) % N; E.push([B[i], B[j]]); if (t !== 'cone') E.push([T[i], T[j]]);
        if (i % 4 === 0) E.push([B[i], T[i]]); F.push([B[i], B[j], T[j], T[i]]); }
      F.push(B.slice()); if (t !== 'cone') F.push(T.slice()); } }
  else if (t === 'poly') { const pts = p.points, d = (p.depth || .2) / 2;
    const closed = pts.length > 8 && Math.hypot(pts[0][0] - pts[pts.length-1][0], pts[0][1] - pts[pts.length-1][1]) < .12;
    if (closed) { F.push(pts.map(q => [q[0], -d, q[1]])); F.push(pts.map(q => [q[0], d, q[1]])); }
    for (let i = 0; i < pts.length - 1; i++) { const a = pts[i], b = pts[i+1];
      const A1 = [a[0], -d, a[1]], B1 = [b[0], -d, b[1]], A2 = [a[0], d, a[1]], B2 = [b[0], d, b[1]];
      E.push([A1, B1], [A2, B2]); if (i % 5 === 0) E.push([A1, A2]); F.push([A1, B1, B2, A2]); } }
  else {                                                       // sphere / ellipsoid (scale) / capsule — smooth lathe
    const r = p.radius || .05, cap = t === 'capsule', hh = cap ? (p.height || .1) / 2 : 0, [kx, ky, kz] = p.scale || [1, 1, 1];
    const la = cap ? 13 : 12, lo = 24, rings = [];
    for (let i = 0; i <= 12; i++) { const th = i / 12 * Math.PI; rings.push([Math.sin(th), Math.cos(th) * r + (cap ? (i <= 6 ? hh : -hh) : 0)]);
      if (cap && i === 6) rings.push([1, -hh]); }
    const P = (i, j) => { const ph = j / lo * 6.283, [s, z] = rings[i]; return R([r * s * Math.cos(ph) * kx, r * s * Math.sin(ph) * ky, z * kz]); };
    for (let i = 0; i < la; i++) for (let j = 0; j < lo; j++) { const a = P(i, j), b = P(i, j + 1), c = P(i + 1, j + 1), d = P(i + 1, j);
      F.push([a, b, c, d]); if (i % 2 === 0 && i > 0) E.push([a, b]); if (j % 3 === 0) E.push([a, d]); } }
  let c = [0,0,0], n = 0; E.forEach(([a]) => { c[0]+=a[0]; c[1]+=a[1]; c[2]+=a[2]; n++; });
  let mnz = 1e9; E.forEach(s => s.forEach(v => { mnz = Math.min(mnz, v[2]); }));
  return { E, F, c: n ? c.map(v => v / n) : [0,0,0], minz: mnz };
}
function addPart(p, silent) {
  const spec = JSON.parse(JSON.stringify(p)); const g = partGeo(spec); g.born = performance.now();
  HG.specs.push(spec); HG.parts.push(g); fitHolo(); HG.dirty = true; if (!silent) syncSoon();
}
function rebuild(i) { const g = partGeo(HG.specs[i]); g.born = 0; HG.parts[i] = g; fitHolo(); HG.dirty = true; syncSoon(); }
function rebuildAll() { HG.parts = HG.specs.map(s => { const g = partGeo(s); g.born = 0; return g; }); fitHolo(); HG.dirty = true; syncSoon(); }
function fitHolo() {
  let mn = [1e9,1e9,1e9], mx = [-1e9,-1e9,-1e9];
  const all = HG.extr ? HG.extr : HG.parts;
  all.forEach(g => g.E.forEach(s => s.forEach(v => { for (let k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], v[k]); mx[k] = Math.max(mx[k], v[k]); } })));
  if (mn[0] > mx[0]) { HG.g = null; return; }
  const c = mn.map((v, k) => (v + mx[k]) / 2), r = Math.max(.05, Math.hypot(mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]) / 2);
  HG.g = HG.g ? { c: HG.g.c, r: HG.g.r, minz: mn[2] } : { c, r, minz: mn[2] };
  HG.g.tc = c; HG.g.tr = r; HG.g.minz = mn[2];
}
let syncT = null;
function syncSoon() { clearTimeout(syncT); syncT = setTimeout(() => call('holo_sync', { name: HG.title || $('#holo-name').textContent, specs: HG.specs }), 600); }

/* ---------- undo / redo */
function pushUndo() { HG.undo.push(JSON.stringify(HG.specs)); if (HG.undo.length > 60) HG.undo.shift(); HG.redo = []; }
function undoHolo() { if (!HG.undo.length) return toast('Nothing to undo'); HG.redo.push(JSON.stringify(HG.specs)); HG.specs = JSON.parse(HG.undo.pop()); HG.sel = -1; rebuildAll(); toast('↶ Undo'); }
function redoHolo() { if (!HG.redo.length) return toast('Nothing to redo'); HG.undo.push(JSON.stringify(HG.specs)); HG.specs = JSON.parse(HG.redo.pop()); HG.sel = -1; rebuildAll(); toast('↷ Redo'); }
addEventListener('keydown', e => { if (!HG.open || document.activeElement.tagName === 'INPUT') return;
  if (e.ctrlKey && e.key.toLowerCase() === 'z') { e.preventDefault(); undoHolo(); }
  if (e.ctrlKey && e.key.toLowerCase() === 'y') { e.preventDefault(); redoHolo(); }
  if (e.key === 'Delete' && HG.sel >= 0) editSel({ action: 'delete' }); });

/* ---------- animation of parts (spin / orbit / bob / swing / drop) */
function animXform(spec, g, t) {
  const a = spec.anim; if (!a) return null;
  const sp = a.speed || 1, ax = a.axis || 'z', c = a.center || g.c;
  const rot = (ang, cen) => v => { let x = v[0] - cen[0], y = v[1] - cen[1], z = v[2] - cen[2], C = Math.cos(ang), S = Math.sin(ang);
    if (ax === 'z') [x, y] = [x*C - y*S, x*S + y*C]; else if (ax === 'x') [y, z] = [y*C - z*S, y*S + z*C]; else [x, z] = [x*C + z*S, -x*S + z*C];
    return [x + cen[0], y + cen[1], z + cen[2]]; };
  if (a.type === 'spin') return rot(t * sp * 2, g.c);
  if (a.type === 'orbit') return rot(t * sp, c);
  if (a.type === 'swing') return rot(Math.sin(t * sp * 2) * (a.amount || .5), c);
  if (a.type === 'bob') { const dz = Math.sin(t * sp * 2.5) * (a.amount || .05); return v => [v[0], v[1], v[2] + dz]; }
  if (a.type === 'drop') { const tt = (performance.now() - (a.start || 0)) / 1000, floor = (HG.g ? HG.g.minz : 0), h0 = g.minz - floor;
    let z = 0; { let h = h0, v = 0, time = 0, dt = 1 / 60, gacc = 9.8; for (; time < tt && time < 6; time += dt) { v -= gacc * dt; h += v * dt; if (h < 0) { h = 0; v = -v * .55; if (Math.abs(v) < .2) v = 0; } } z = h - h0; }
    return v => [v[0], v[1], v[2] + z]; }
  return null;
}

/* ---------- render */
function holoLoop(now) {
  requestAnimationFrame(holoLoop);
  if (!HG.open || hidden) return;
  const animated = HG.specs.some(s => s.anim);
  const anim = HG.spin || animated || HG.hands.length || Object.keys(HG.cur).length || Object.keys(HG.shape).length ||
               HG.parts.some(g => now - g.born < 600) || Math.abs(HG.explode - HG.texplode) > .01 || now - HG.scanAt < 1600;
  if (!anim && !HG.dirty) return;
  if (now - HG.last < 32) return; HG.last = now; HG.dirty = false;
  const W2 = hc.clientWidth, H2 = hc.clientHeight; if (!W2) return;
  if (hc.width !== Math.round(W2 * DPR)) { hc.width = Math.round(W2 * DPR); hc.height = Math.round(H2 * DPR); }
  hx.setTransform(DPR, 0, 0, DPR, 0, 0); hx.clearRect(0, 0, W2, H2);
  HG.zoom += (HG.tz - HG.zoom) * .25; HG.explode += (HG.texplode - HG.explode) * .15;
  const geos = HG.extr || HG.parts, g = HG.g, t = (now - HG.t0) / 1000;
  HG.screen = [];
  if (g && geos.length) {
    g.c = g.c.map((v, k) => v + (g.tc[k] - v) * .15); g.r += (g.tr - g.r) * .15;
    if (HG.spin) HG.yaw += .008;
    const sc = Math.min(W2, H2) * .42 / g.r * HG.zoom, cx2 = W2 / 2, cy2 = H2 * .5;
    HG.sc = sc;
    const cy = Math.cos(HG.yaw), sy = Math.sin(HG.yaw), cp = Math.cos(HG.pitch), sp = Math.sin(HG.pitch);
    const pn = HG.pan, P = v => { const x0 = v[0] - g.c[0] - pn[0], y0 = v[1] - g.c[1] - pn[1], z0 = v[2] - g.c[2] - pn[2];
      const x = x0*cy - y0*sy, y = x0*sy + y0*cy, yy = y*cp - z0*sp, zz = y*sp + z0*cp, f = 3 / (3 + yy / g.r);
      return [cx2 + x*sc*f, cy2 - zz*sc*f, yy]; };
    // floor ring + grid when snapping
    hx.strokeStyle = 'rgba(111,214,207,.25)'; hx.lineWidth = 1; hx.setLineDash([1, 6]); hx.beginPath();
    for (let i = 0; i <= 48; i++) { const a = i/48*6.283, q = P([g.c[0] + Math.cos(a)*g.r*1.1, g.c[1] + Math.sin(a)*g.r*1.1, g.minz]); i ? hx.lineTo(q[0], q[1]) : hx.moveTo(q[0], q[1]); }
    hx.stroke(); hx.setLineDash([]);
    // per-part transform: born-grow, explode offset, animation
    const xf = geos.map((geo, i) => { const spec = HG.specs[i] || {};
      const k = Math.min(1, (now - (geo.born || 0)) / 500), e = 1 - Math.pow(1 - k, 3);
      const off = HG.explode > .01 ? geo.c.map((v, j) => (v - g.tc[j]) * HG.explode * 1.2) : [0, 0, 0];
      const A = HG.extr ? null : animXform(spec, geo, t);
      return v => { let w = grow(v, geo.c, e); if (A) w = A(w); return P([w[0] + off[0], w[1] + off[1], w[2] + off[2]]); }; });
    // SOLID 3D: opaque, lit like real plastic — no lines, no dots (painter's order, back faces culled)
    if (HG.view === 'solid') {
      const faces = [], Lg = [-.45, -.6, -.66];
      geos.forEach((geo, i) => { const T = xf[i], spec = HG.specs[i] || {}; geo.F.forEach(f => { const pts = f.map(T); let d = 0; pts.forEach(q => d += q[2]); faces.push([d / pts.length, pts, i, spec]); }); });
      faces.sort((a, b) => b[0] - a[0]);
      faces.forEach(([d, pts, i, spec]) => {
        if (pts.length < 3) return;
        let ar = 0; for (let k = 0; k < pts.length; k++) { const a = pts[k], b = pts[(k+1) % pts.length]; ar += a[0]*b[1] - b[0]*a[1]; }
        if (ar >= 0) return;                                             // back face
        const a = pts[0], b = pts[1], c = pts[2], u = [b[0]-a[0], b[1]-a[1], (b[2]-a[2]) * sc], v = [c[0]-a[0], c[1]-a[1], (c[2]-a[2]) * sc];
        let n = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]; const nl = Math.hypot(...n) || 1; n = n.map(x => x / nl);
        if (n[2] > 0) n = n.map(x => -x);
        const diff = Math.max(0, -(n[0]*Lg[0] + n[1]*Lg[1] + n[2]*Lg[2])), shade = .5 + .62 * diff, spec2 = Math.pow(diff, 18) * .35;
        const base = spec.mat === 'wood' ? [150, 96, 55] : spec.mat === 'metal' ? [175, 185, 200] : hexRgb(COLORS[spec.color] || spec.color || '#d9dee8');
        const m = base.map(x => Math.min(255, x * shade + 255 * spec2));
        hx.fillStyle = `rgb(${m[0]|0},${m[1]|0},${m[2]|0})`; hx.strokeStyle = hx.fillStyle; hx.lineWidth = .8;   // hairline in own colour hides seams
        hx.beginPath(); pts.forEach((q, k) => k ? hx.lineTo(q[0], q[1]) : hx.moveTo(q[0], q[1])); hx.closePath(); hx.fill(); hx.stroke(); });
    }
    // DOTS: the model as a glowing point cloud — dots along every edge, no lines, no faces
    if (HG.view === 'dots') {
      geos.forEach((geo, i) => { const T = xf[i], spec = HG.specs[i] || {}, sel = i === HG.sel;
        hx.fillStyle = sel ? '#ff9a4c' : (COLORS[spec.color] || spec.color || '#a0faff');
        geo.E.forEach(([a, b]) => { const p1 = T(a), p2 = T(b), n = Math.max(1, Math.min(40, Math.hypot(p2[0]-p1[0], p2[1]-p1[1]) / 7 | 0));
          for (let k = 0; k <= n; k++) { const x = p1[0] + (p2[0]-p1[0]) * k / n, y = p1[1] + (p2[1]-p1[1]) * k / n; hx.fillRect(x - 1.1, y - 1.1, 2.2, 2.2); } });
        const cs = T(geo.c); HG.screen[i] = cs; if (HG.labels || sel) drawLabel(cs, spec, sel, W2); });
    }
    // faces (glass / x-ray looks)
    if (HG.view === 'glass' || HG.view === 'xray') {
      const faces = [];
      geos.forEach((geo, i) => { const T = xf[i], spec = HG.specs[i] || {}; geo.F.forEach(f => { const pts = f.map(T); let d = 0; pts.forEach(q => d += q[2]); faces.push([d / pts.length, pts, i, spec]); }); });
      faces.sort((a, b) => b[0] - a[0]);
      faces.forEach(([d, pts, i, spec]) => {
        let ar = 0; for (let k = 0; k < pts.length; k++) { const a = pts[k], b = pts[(k+1) % pts.length]; ar += a[0]*b[1] - b[0]*a[1]; }
        const facing = ar < 0, lit = Math.min(1, Math.abs(ar) / (sc * sc * .02 + 1));
        const col = hexRgb(COLORS[spec.color] || spec.color || '#7fe3ff'), sel = i === HG.sel;
        let alpha = HG.view === 'solid' ? (facing ? .55 + lit * .35 : .25) : HG.view === 'xray' ? .04 : (facing ? .05 + lit * .1 : .03);
        if (spec.mat === 'metal') alpha = Math.max(alpha, facing ? .3 + lit * .4 : .15);
        if (spec.mat === 'wood') alpha = Math.max(alpha, .5);
        if (sel) alpha = Math.max(alpha, .22);
        const m = spec.mat === 'wood' ? [150, 96, 55] : spec.mat === 'metal' ? [150 + lit * 80, 165 + lit * 70, 185 + lit * 60] : col;
        hx.fillStyle = `rgba(${m[0]|0},${m[1]|0},${m[2]|0},${alpha})`;
        hx.beginPath(); pts.forEach((q, k) => k ? hx.lineTo(q[0], q[1]) : hx.moveTo(q[0], q[1])); hx.closePath(); hx.fill(); });
    }
    // edges: soft glow pass + bright pass (per colour), selected part in orange
    geos.forEach((geo, i) => { const T = xf[i], spec = HG.specs[i] || {}, sel = i === HG.sel;
      if (HG.view === 'dots' || (HG.view === 'solid' && !sel)) { HG.screen[i] = T(geo.c); if (HG.labels) drawLabel(HG.screen[i], spec, sel, W2); return; }
      const col = sel ? '#ff9a4c' : (COLORS[spec.color] || spec.color || '#a0faff');
      const neon = spec.mat === 'neon', glowW = neon ? 9 : sel ? 8 : 5;
      for (const [w, c] of [[glowW, hexA(col, neon ? .3 : .14)], [sel ? 2.2 : (HG.view === 'xray' ? .8 : 1.3), hexA(col, HG.view === 'xray' ? .5 : .95)]]) {
        hx.lineWidth = w; hx.strokeStyle = c; hx.beginPath();
        geo.E.forEach(([a, b]) => { const p1 = T(a), p2 = T(b); hx.moveTo(p1[0], p1[1]); hx.lineTo(p2[0], p2[1]); }); hx.stroke(); }
      const cs = T(geo.c); HG.screen[i] = cs;
      if (HG.labels || sel) drawLabel(cs, spec, sel, W2);
    });
    // faces of the selected part: remember their screen centres (for picking) + highlight the chosen face
    HG.faceScr = [];
    if (HG.sel >= 0 && geos[HG.sel] && !HG.extr) { const T = xf[HG.sel], geo = geos[HG.sel];
      faceList(HG.specs[HG.sel]).forEach(([fi, nm]) => { const f = geo.F[fi]; if (!f) return; const pts = f.map(T);
        const c = [0, 0]; pts.forEach(q => { c[0] += q[0] / pts.length; c[1] += q[1] / pts.length; }); HG.faceScr.push([c, nm, fi]);
        const on = HG.face && HG.face.i === HG.sel && HG.face.name === nm;
        hx.beginPath(); pts.forEach((q, k) => k ? hx.lineTo(q[0], q[1]) : hx.moveTo(q[0], q[1])); hx.closePath();
        if (on) { hx.fillStyle = 'rgba(255,154,76,.38)'; hx.fill(); hx.lineWidth = 2.5; hx.strokeStyle = '#ffb36b'; hx.stroke();
          hx.font = '700 11px Consolas'; hx.fillStyle = '#ffb36b'; hx.fillText(nm.toUpperCase() + ' FACE', c[0] + 8, c[1] - 8); }
        else if (HG.tool === 'select') { hx.fillStyle = 'rgba(255,176,72,.55)'; hx.beginPath(); hx.arc(c[0], c[1], 3, 0, 6.283); hx.fill(); } }); }
    // scan-build effect (bottom → top band right after a new model)
    const sk = (now - HG.scanAt) / 1500;
    if (sk >= 0 && sk < 1) { const y = H2 * (1 - sk); const gr = hx.createLinearGradient(0, y - 40, 0, y + 40);
      gr.addColorStop(0, 'rgba(111,214,207,0)'); gr.addColorStop(.5, 'rgba(111,214,207,.35)'); gr.addColorStop(1, 'rgba(111,214,207,0)');
      hx.fillStyle = gr; hx.fillRect(0, y - 40, W2, 80); hx.fillStyle = 'rgba(8,12,18,.55)'; hx.fillRect(0, 0, W2, y - 40); }
    const sweep = (now / 9) % (H2 + 160) - 80; const gr = hx.createLinearGradient(0, sweep - 60, 0, sweep + 60);
    gr.addColorStop(0, 'rgba(255,255,255,0)'); gr.addColorStop(.5, 'rgba(255,255,255,.04)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    hx.fillStyle = gr; hx.fillRect(0, sweep - 60, W2, 120);
  }
  const strokes = [...HG.strokes, ...Object.values(HG.cur)];
  for (const [w, col] of [[7, 'rgba(255,176,72,.22)'], [2.2, '#a0faff']]) {
    hx.lineWidth = w; hx.lineCap = 'round'; hx.lineJoin = 'round'; hx.strokeStyle = col;
    strokes.forEach(st => { if (!st || st.length < 2) return; hx.beginPath(); st.forEach((p, i) => i ? hx.lineTo(p[0]*W2, p[1]*H2) : hx.moveTo(p[0]*W2, p[1]*H2)); hx.stroke(); }); }
  drawShapePreviews();
  HG.hands.forEach(h => {
    if (h.pts) { hx.lineWidth = 1.2; hx.strokeStyle = 'rgba(255,200,130,.35)'; hx.beginPath();
      HAND.forEach(([a, b]) => { hx.moveTo(h.pts[a][0]*W2, h.pts[a][1]*H2); hx.lineTo(h.pts[b][0]*W2, h.pts[b][1]*H2); }); hx.stroke(); }
    const col = h.g === 'DRAW' ? '#6fd6cf' : h.g === 'CLEAR' ? '#ffd23f' : '#ffb048';
    hx.lineWidth = 2; hx.strokeStyle = col; hx.beginPath(); hx.arc(h.x*W2, h.y*H2, h.pinch ? 6 : 12, 0, 6.283); hx.stroke();
    if (h.hold) { hx.lineWidth = 3; hx.beginPath(); hx.arc(h.x*W2, h.y*H2, 20, -Math.PI/2, -Math.PI/2 + h.hold*6.283); hx.stroke(); }
    const tag = (h.side ? h.side + ' · ' : '') + (h.g || '');
    hx.font = '600 11px Consolas'; const tw = hx.measureText(tag).width;
    hx.fillStyle = 'rgba(10,15,22,.75)'; hx.fillRect(h.x*W2 + 16, h.y*H2 - 26, tw + 12, 18);
    hx.fillStyle = col; hx.fillText(tag, h.x*W2 + 22, h.y*H2 - 13); });
}
function drawLabel(cs, spec, sel, W2) {
  const size = spec.type === 'box' ? (spec.size || []).map(v => v.toFixed(2)).join(' × ') + ' m'
             : spec.type === 'sphere' ? `r ${(spec.radius || 0).toFixed(2)} m` : `r ${(spec.radius || 0).toFixed(2)} · h ${(spec.height || 0).toFixed(2)} m`;
  const txt = `${spec.label || spec.type}  ·  ${size}`, x = cs[0] + 26, y = cs[1] - 26;
  hx.setLineDash([3, 3]); hx.strokeStyle = sel ? '#ff9a4c' : 'rgba(160,250,255,.6)'; hx.lineWidth = 1;
  hx.beginPath(); hx.moveTo(cs[0], cs[1]); hx.lineTo(x, y + 8); hx.stroke(); hx.setLineDash([]);
  hx.font = '600 11px Consolas'; const tw = hx.measureText(txt).width;
  hx.fillStyle = 'rgba(10,15,22,.8)'; hx.fillRect(Math.min(x, W2 - tw - 14), y - 6, tw + 12, 18);
  hx.fillStyle = sel ? '#ffb36b' : '#bdf6ff'; hx.fillText(txt, Math.min(x, W2 - tw - 14) + 6, y + 7);
}
function hexRgb(h) { h = (h || '#7fe3ff').replace('#', ''); if (h.length === 3) h = h.split('').map(c => c + c).join(''); return [0, 2, 4].map(i => parseInt(h.substr(i, 2), 16)); }
function hexA(h, a) { const [r, g, b] = hexRgb(h); return `rgba(${r},${g},${b},${a})`; }
function grow(v, c, e) { return e >= 1 ? v : [c[0] + (v[0] - c[0]) * e, c[1] + (v[1] - c[1]) * e, c[2] + (v[2] - c[2]) * e]; }
requestAnimationFrame(holoLoop);

/* ---------- picking + editing the selected part */
function pickAt(x, y) {                                       // stage-normalised point → nearest part centre
  let best = -1, bd = 46; (HG.screen || []).forEach((q, i) => { if (!q) return; const d = Math.hypot(q[0] - x * W2(), q[1] - y * H2()); if (d < bd) { bd = d; best = i; } });
  return best;
}
const BOX_FACES = [[0, 'bottom', 2, -1], [1, 'top', 2, 1], [2, 'front', 1, -1], [3, 'back', 1, 1], [4, 'right', 0, 1], [5, 'left', 0, -1]];
function faceList(spec) {                                     // [face index in geo.F, name]
  if (!spec) return [];
  if (spec.type === 'box') return BOX_FACES.map(f => [f[0], f[1]]);
  if (spec.type === 'cylinder') return [[16, 'bottom'], [17, 'top']];
  if (spec.type === 'cone') return [[16, 'bottom']];
  return [];
}
function selectFace(name) {
  const i = HG.sel, spec = HG.specs[i]; if (i < 0 || !spec) return { error: 'Select a part first' };
  const ok = faceList(spec).some(f => f[1] === name); if (!ok) return { error: `A ${spec.type} has no ${name} face` };
  HG.face = { i, name }; HG.dirty = true; holoHint(`${name.toUpperCase()} face of ${spec.label || spec.type} — drag / say “push it 20 cm”, “pull it in 10 cm”`);
  return { done: 'face', face: name };
}
function pushFace(d) {                                        // move the chosen face outward (+) / inward (−), the opposite face stays put
  const f = HG.face, s = f && HG.specs[f.i]; if (!s) return { error: 'Select a face first (click a part, then its face)' };
  const info = BOX_FACES.find(b => b[1] === f.name) || (f.name === 'top' ? [0, 'top', 2, 1] : [0, 'bottom', 2, -1]);
  const ax = info[2], sg = info[3]; pushUndo();
  if (s.type === 'box') { const nv = Math.max(.01, s.size[ax] + d); d = nv - s.size[ax]; s.size[ax] = +nv.toFixed(3); }
  else { const nv = Math.max(.01, (s.height || .1) + d); d = nv - (s.height || .1); s.height = +nv.toFixed(3); }
  const local = [0, 0, 0]; local[ax] = sg * d / 2;
  const R = rotFn({ rot: s.rot, pos: [0, 0, 0] }), w = R(local); s.pos = s.pos.map((v, k) => +(v + w[k]).toFixed(3));
  rebuild(f.i); return { done: 'push', face: f.name, by_m: +d.toFixed(3) };
}
function pushFaceSilent(d) { const u = HG.undo.length; pushFace(d); if (HG.undo.length > u) HG.undo.pop(); }
function selectPart(i) { if (!HG.face || HG.face.i !== i) HG.face = null; HG.sel = i; HG.group = null; HG.dirty = true; if (i >= 0) { const s = HG.specs[i]; holoHint(`Selected: ${s.label || s.type} — say “make it red / bigger / delete / explain”`); }
  call('holo_selected', i, i >= 0 ? HG.specs[i] : null); }
function snapV(v) { return HG.snap ? Math.round(v / .05) * .05 : v; }
function editSel(c) {
  const i = HG.sel; if (i < 0 || !HG.specs[i]) return { error: 'Select a part first (tap it, or pinch it with the select tool)' };
  const s = HG.specs[i]; pushUndo();
  const grp = (HG.group && HG.group.includes(i) ? HG.group : [i]).map(k => HG.specs[k]).filter(Boolean);
  switch (c.action) {
    case 'color': grp.forEach(p => p.color = c.value); break;         // a group selection ("legs") is painted together
    case 'material': grp.forEach(p => p.mat = c.value); break;
    case 'scale': { const k = +c.value || 1.2; if (s.size) s.size = s.size.map(v => +(v * k).toFixed(3)); if (s.radius) s.radius = +(s.radius * k).toFixed(3); if (s.height) s.height = +(s.height * k).toFixed(3); break; }
    case 'stretch': { const ax = { x: 0, y: 1, z: 2 }[c.axis || 'z'], k = +c.value || 1.3; if (s.size) s.size[ax] = +(s.size[ax] * k).toFixed(3); else if (ax === 2 && s.height) s.height = +(s.height * k).toFixed(3); else if (s.radius) s.radius = +(s.radius * k).toFixed(3); break; }
    case 'move': { const d = c.value || [0, 0, 0]; s.pos = s.pos.map((v, k) => snapV(v + (d[k] || 0))); break; }
    case 'rotate': { const d = c.value || [0, 0, 90]; s.rot = (s.rot || [0, 0, 0]).map((v, k) => v + (d[k] || 0)); break; }
    case 'rename': s.label = c.value; break;
    case 'delete': HG.specs.splice(i, 1); HG.sel = -1; rebuildAll(); return { done: 'deleted' };
    case 'duplicate': case 'mirror': { const n = JSON.parse(JSON.stringify(s));
      if (c.action === 'mirror') { n.pos = [-s.pos[0], s.pos[1], s.pos[2]]; n.rot = (s.rot || [0, 0, 0]).map((v, k) => k === 0 ? v : -v); n.label = (s.label || s.type) + ' (mirror)'; }
      else n.pos = [s.pos[0] + .1, s.pos[1] + .1, s.pos[2]];
      addPart(n); HG.sel = HG.specs.length - 1; return { done: c.action }; }
    case 'animate': s.anim = c.value ? Object.assign({ start: performance.now() }, c.value) : null; break;
    case 'drop': s.anim = { type: 'drop', start: performance.now() }; break;
  }
  rebuild(i); return { done: c.action };
}

/* ---------- views, explode, labels, full-screen, guide */
function setView(v) { HG.view = v; document.querySelectorAll('[data-view]').forEach(b => b.classList.toggle('on', b.dataset.view === v)); HG.dirty = true; }
function setExplode(on) { HG.texplode = on ? .8 : 0; $('#hx-explode').classList.toggle('on', on); }
function setLabels(on) { HG.labels = on; $('#hx-labels').classList.toggle('on', on); HG.dirty = true; }
function setFull(on) { $('#holo').classList.toggle('full', on); $('#hx-full').classList.toggle('on', on); HG.dirty = true; setTimeout(() => HG.dirty = true, 300); }
function setGuide(on) { HG.guide = on; $('#holo-guide').classList.toggle('hidden', !on); $('#hx-guide').classList.toggle('on', on); }
document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => setView(b.dataset.view));
$('#hx-explode').onclick = () => setExplode(HG.texplode === 0);
$('#hx-labels').onclick = () => setLabels(!HG.labels);
$('#hx-full').onclick = () => setFull(!$('#holo').classList.contains('full'));
$('#hx-guide').onclick = () => setGuide(!HG.guide);
$('#hx-snap').onclick = () => { HG.snap = !HG.snap; $('#hx-snap').classList.toggle('on', HG.snap); toast(HG.snap ? 'Snap to 5 cm grid ON' : 'Snap OFF'); };
$('#hx-undo').onclick = undoHolo; $('#hx-redo').onclick = redoHolo;
$('#hx-lib').onclick = () => $('#holo-lib').classList.toggle('hidden');
$('#hx-save').onclick = async () => { const n = prompt('Save this hologram as:', ($('#holo-name').textContent || 'my build').toLowerCase()); if (!n) return;
  const r = await call('holo_save_ui', n, HG.specs); toast(r && r.saved ? '💾 Saved to gallery' : (r && r.error) || 'Could not save'); };
$('#hx-gallery').onclick = async () => { const r = await call('holo_gallery'); const ul = $('#holo-lib-list'); $('#holo-lib').classList.remove('hidden');
  ul.innerHTML = '<b>MY GALLERY</b>'; (r.items || []).forEach(n => { const b = document.createElement('button'); b.textContent = '◆ ' + n; b.onclick = () => { call('holo_open_saved', n); $('#holo-lib').classList.add('hidden'); }; ul.appendChild(b); });
  if (!(r.items || []).length) ul.innerHTML += '<i>Nothing saved yet — press 💾 or say “save this hologram”.</i>'; };
$('#hx-png').onclick = () => exportPNG();
$('#hx-stl').onclick = async () => { const r = await call('holo_export', 'stl'); toast(r.saved ? 'STL saved for 3D printing' : r.error); };
$('#hx-video').onclick = () => turntable();
document.querySelectorAll('[data-color]').forEach(b => b.onclick = () => { const r = editSel({ action: 'color', value: b.dataset.color }); if (r.error) toast(r.error); });
document.querySelectorAll('[data-mat]').forEach(b => b.onclick = () => { const r = editSel({ action: 'material', value: b.dataset.mat }); if (r.error) toast(r.error); });
document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { const a = b.dataset.edit;
  const r = editSel(a === 'bigger' ? { action: 'scale', value: 1.2 } : a === 'smaller' ? { action: 'scale', value: .83 } : { action: a }); if (r.error) toast(r.error); });
function exportPNG() { const url = hc.toDataURL('image/png'); call('holo_png', url).then(r => toast(r.saved ? 'Image saved' : (r.error || 'failed'))); }
async function turntable() {
  if (!HG.specs.length) return toast('Make a hologram first');
  if (!window.MediaRecorder) return toast('Video recording is not supported here');
  toast('🎬 Recording a 6 s turntable…'); const was = HG.spin; HG.spin = false;
  const stream = hc.captureStream(30), rec = new MediaRecorder(stream, { mimeType: 'video/webm;codecs=vp9', videoBitsPerSecond: 6e6 }), chunks = [];
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  const y0 = HG.yaw, t0 = performance.now(), spinIv = setInterval(() => { HG.yaw = y0 + (performance.now() - t0) / 6000 * 6.283; HG.dirty = true; }, 16);
  rec.start(); await new Promise(r => setTimeout(r, 6000)); rec.stop(); clearInterval(spinIv); HG.spin = was;
  await new Promise(r => rec.onstop = r);
  const buf = await new Blob(chunks, { type: 'video/webm' }).arrayBuffer(); let bin = ''; const u8 = new Uint8Array(buf);
  for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
  const r = await call('holo_turntable', btoa(bin)); toast(r.saved ? '🎬 Turntable video saved (9:16)' : (r.error || 'failed'));
}

/* ---------- built-in library (instant, no internet) */
const LIB = {
  'Solar system': () => { const P = [{ type: 'sphere', label: 'Sun', pos: [0, 0, 0], radius: .35, color: 'yellow', mat: 'neon', anim: { type: 'spin', speed: .2 } }];
    [['Mercury', .55, .04, 'white', 1.6], ['Venus', .75, .06, 'orange', 1.2], ['Earth', .98, .065, 'blue', 1], ['Mars', 1.2, .05, 'red', .8],
     ['Jupiter', 1.55, .14, 'orange', .45], ['Saturn', 1.95, .12, 'yellow', .35], ['Uranus', 2.3, .09, 'cyan', .25], ['Neptune', 2.6, .09, 'blue', .2]].forEach(([n, d, r, c, s], k) => {
      const a = k * 1.3; P.push({ type: 'sphere', label: n, pos: [Math.cos(a) * d, Math.sin(a) * d, 0], radius: r, color: c, anim: { type: 'orbit', speed: s, center: [0, 0, 0] } });
      if (n === 'Saturn') P.push({ type: 'torus', label: 'Saturn ring', pos: [Math.cos(a) * d, Math.sin(a) * d, 0], radius: .2, tube: .015, rot: [70, 0, 0], color: 'yellow', anim: { type: 'orbit', speed: s, center: [0, 0, 0] } }); });
    return P; },
  'Atom': () => { const P = [];
    [[0, 0, 0], [.07, 0, .04], [-.06, .03, -.03], [.02, -.07, .05], [-.03, -.05, -.06], [.05, .06, -.02]].forEach((p, k) => P.push({ type: 'sphere', label: k % 2 ? 'Neutron' : 'Proton', pos: p, radius: .055, color: k % 2 ? 'white' : 'red' }));
    [[0, 0, 0], [60, 0, 0], [-60, 30, 0]].forEach((r, k) => { P.push({ type: 'torus', label: 'Orbit', pos: [0, 0, 0], radius: .5, tube: .004, rot: r, color: 'cyan' });
      const rr = r.map(v => v * Math.PI / 180), e = [.5, 0, 0]; let [x, y, z] = e; [y, z] = [y * Math.cos(rr[0]) - z * Math.sin(rr[0]), y * Math.sin(rr[0]) + z * Math.cos(rr[0])];
      P.push({ type: 'sphere', label: 'Electron', pos: [x, y, z], radius: .035, color: 'cyan', mat: 'neon', anim: { type: 'orbit', speed: 2 + k, center: [0, 0, 0], axis: k === 0 ? 'z' : k === 1 ? 'y' : 'x' } }); });
    return P; },
  'DNA helix': () => { const P = []; for (let i = 0; i < 16; i++) { const a = i * .55, z = i * .12 - .9;
      const A = [Math.cos(a) * .3, Math.sin(a) * .3, z], B = [-A[0], -A[1], z];
      P.push({ type: 'sphere', label: 'Base', pos: A, radius: .045, color: 'cyan', anim: { type: 'spin', speed: .4, center: [0, 0, z] } });
      P.push({ type: 'sphere', label: 'Base', pos: B, radius: .045, color: 'orange', anim: { type: 'spin', speed: .4, center: [0, 0, z] } });
      P.push({ type: 'cylinder', label: 'Bond', pos: [0, 0, z], radius: .012, height: .6, rot: [0, 90, a * 180 / Math.PI], color: 'white', anim: { type: 'spin', speed: .4, center: [0, 0, z] } }); }
    return P.map(p => (p.anim.center = [0, 0, 0], p)); },
  'Drone': () => { const P = [{ type: 'box', label: 'Body', pos: [0, 0, .1], size: [.3, .3, .08], color: 'white', mat: 'metal' }];
    [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([x, y], k) => { P.push({ type: 'cylinder', label: 'Arm', pos: [x * .2, y * .2, .11], radius: .015, height: .3, rot: [0, 90, x * y * 45], color: 'white' });
      P.push({ type: 'cylinder', label: 'Rotor', pos: [x * .32, y * .32, .16], radius: .13, height: .01, color: 'cyan', mat: 'neon', anim: { type: 'spin', speed: 6 } }); });
    return P.map(p => (p.anim || p.label === 'Body' ? p : p)).concat([]); },
  'Windmill': () => { const P = [{ type: 'cone', label: 'Tower', pos: [0, 0, .9], radius: .18, height: 1.8, color: 'white' }, { type: 'box', label: 'Head', pos: [0, -.1, 1.8], size: [.2, .3, .2], color: 'white', mat: 'metal' }];
    for (let k = 0; k < 3; k++) P.push({ type: 'box', label: 'Blade', pos: [0, -.28, 1.8 + .45], size: [.08, .02, .9], rot: [0, k * 120, 0], color: 'cyan', anim: { type: 'spin', speed: 1.2, axis: 'y', center: [0, -.28, 1.8] } });
    return P.map(p => { if (p.label === 'Blade') { const a = (P.indexOf(p) - 2) * 120 * Math.PI / 180; p.pos = [Math.sin(a) * .45, -.28, 1.8 + Math.cos(a) * .45]; p.rot = [0, (P.indexOf(p) - 2) * 120, 0]; } return p; }); },
  'Car': () => { const P = [{ type: 'box', label: 'Chassis', pos: [0, 0, .35], size: [1.8, .8, .35], color: 'red', mat: 'metal' }, { type: 'box', label: 'Cabin', pos: [-.1, 0, .65], size: [.9, .7, .3], color: 'cyan' }];
    [[.6, .45], [.6, -.45], [-.6, .45], [-.6, -.45]].forEach(([x, y]) => P.push({ type: 'cylinder', label: 'Wheel', pos: [x, y, .2], radius: .2, height: .14, rot: [90, 0, 0], color: 'white', anim: { type: 'spin', speed: 3, axis: 'y' } }));
    return P; },
  'Robot': () => [{ type: 'box', label: 'Torso', pos: [0, 0, 1], size: [.5, .3, .6], color: 'white', mat: 'metal' }, { type: 'box', label: 'Head', pos: [0, 0, 1.45], size: [.3, .25, .25], color: 'cyan', anim: { type: 'swing', speed: .8, amount: .4, center: [0, 0, 1.35] } },
    { type: 'box', label: 'Left arm', pos: [.35, 0, 1], size: [.12, .12, .5], color: 'white', anim: { type: 'swing', speed: 1.5, amount: .6, axis: 'x', center: [.35, 0, 1.25] } },
    { type: 'box', label: 'Right arm', pos: [-.35, 0, 1], size: [.12, .12, .5], color: 'white', anim: { type: 'swing', speed: 1.5, amount: -.6, axis: 'x', center: [-.35, 0, 1.25] } },
    { type: 'box', label: 'Left leg', pos: [.13, 0, .4], size: [.15, .15, .6], color: 'orange' }, { type: 'box', label: 'Right leg', pos: [-.13, 0, .4], size: [.15, .15, .6], color: 'orange' }],
  'House': () => [{ type: 'box', label: 'Walls', pos: [0, 0, 1.2], size: [4, 3, 2.4], color: 'white' }, { type: 'cone', label: 'Roof', pos: [0, 0, 3.1], radius: 2.8, height: 1.4, color: 'orange' },
    { type: 'box', label: 'Door', pos: [0, -1.52, .9], size: [.9, .05, 1.8], color: 'yellow', mat: 'wood' }, { type: 'box', label: 'Window', pos: [1.2, -1.52, 1.4], size: [.8, .05, .7], color: 'cyan' }, { type: 'box', label: 'Window', pos: [-1.2, -1.52, 1.4], size: [.8, .05, .7], color: 'cyan' }],
};
function loadLibrary(name) { const f = LIB[name]; if (!f) return false; pushUndo(); onHoloBegin({ title: name }); onHoloMeta({ name, dims: {} });
  f().forEach((p, k) => setTimeout(() => addPart(p), k * 40)); setTimeout(() => showDims({}, HG.specs.length), 900); $('#holo-lib').classList.add('hidden'); return true; }
(() => { const ul = $('#holo-lib-list'); ul.innerHTML = '<b>LIBRARY</b>'; Object.keys(LIB).forEach(n => { const b = document.createElement('button'); b.textContent = '◆ ' + n; b.onclick = () => loadLibrary(n); ul.appendChild(b); }); })();

/* ---------- events from Python */
function onHoloDraw(d) {
  openHolo(); holoHint(''); const id = d.id || 'x';
  if (d.action === 'start') shapeStart(id, d.x, d.y);
  else if (d.action === 'point') { if (!HG.cur[id] && !HG.shape[id] && !HG.drag) shapeStart(id, d.x, d.y); else shapeMove(id, d.x, d.y); }
  else if (d.action === 'end') shapeEnd(id);
  else if (d.action === 'clear') { pushUndo(); clearHolo(); toast('Hologram cleared'); }
  HG.dirty = true;
}
function smooth(pts) { return pts.map((p, i) => { const a = pts[Math.max(0, i-1)], b = pts[Math.min(pts.length-1, i+1)]; return [(a[0]+p[0]+b[0])/3, (a[1]+p[1]+b[1])/3]; }); }
function extrude() {
  if (!HG.strokes.length) return toast('Draw something first — turn HANDS ON and pinch to draw');
  pushUndo(); const strokes = HG.strokes; HG.strokes = [];
  strokes.forEach(st => addPart({ type: 'poly', label: 'Sketch', depth: .25, points: st.map(p => [(p[0] - .5) * 1.4, (1 - p[1]) * 1.4 - .2]) }));
  HG.spin = true; $('#holo-name').textContent = 'YOUR SKETCH · 3D'; $('#holo-dims').textContent = 'Extruded from your air drawing';
}
function onHoloBegin(d) { openHolo(); HG.specs = []; HG.parts = []; HG.extr = null; HG.strokes = []; HG.g = null; HG.tz = 1; HG.spin = true; HG.sel = -1;
  HG.texplode = 0; HG.explode = 0; HG.pan = [0, 0, 0]; HG.scanAt = performance.now(); HG.title = d.title || ''; $('#holo-name').textContent = 'BUILDING…'; $('#holo-dims').textContent = ''; holoHint(''); }
function onHoloMeta(d) { HG.title = d.name || HG.title; $('#holo-name').textContent = (d.name || 'MODEL').replace(/_/g, ' ').toUpperCase(); showDims(d.dims); }
function showDims(dm, n) { dm = dm || {}; $('#holo-dims').textContent = [dm.length_m && `L ${dm.length_m} m`, dm.width_m && `W ${dm.width_m} m`, dm.height_m && `H ${dm.height_m} m`, n && `${n} parts`].filter(Boolean).join('  ·  '); }
function onHoloModel(m) { onHoloBegin({}); setView('solid'); onHoloMeta({ name: m.name, dims: m.dims }); (m.parts || []).forEach(p => addPart(p, true)); showDims(m.dims, (m.parts || []).length); }
function onHoloCtrl(d) {
  if (d.undo) return undoHolo(); if (d.redo) return redoHolo();
  if (d.zoom && HG.tool === 'select' && HG.sel >= 0) { const s = HG.specs[HG.sel], k = 1 + d.zoom;        // two-hand scale of the selected part
    if (s.size) s.size = s.size.map(v => Math.max(.01, v * k)); if (s.radius) s.radius = Math.max(.005, s.radius * k); if (s.height) s.height = Math.max(.01, s.height * k);
    rebuild(HG.sel); return; }
  HG.spin = false; if (d.yaw) HG.yaw += d.yaw; if (d.pitch) HG.pitch = Math.max(-1.3, Math.min(1.3, HG.pitch + d.pitch));
  if (d.zoom) HG.tz = Math.max(.02, Math.min(3000, HG.tz * (1 + d.zoom))); HG.dirty = true; }
const PAINT = [[/roof|tile/i, 'red'], [/wall|building|floor|slab|tower|block|house|mall/i, 'white'], [/glass|window|facade/i, 'cyan'],
  [/road|street|lane|parking|asphalt|path/i, 'blue'], [/grass|lawn|tree|leaf|park|garden|bush/i, 'green'], [/water|pool|lake|river|fountain/i, 'blue'],
  [/door|wood|bench|table/i, 'orange'], [/car|vehicle|bus/i, '*'], [/person|people|man|woman|human|figure/i, '*'], [/light|lamp|sign|neon/i, 'yellow'],
  [/escalator|stair|lift|elevator/i, 'purple'], [/sun|gold/i, 'yellow']];
function paintAll(style) { pushUndo(); const pal = ['orange', 'red', 'green', 'yellow', 'purple', 'cyan', 'blue'];
  HG.specs.forEach((s, i) => { const hit = PAINT.find(([re]) => re.test(s.label || ''));
    s.color = hit ? (hit[1] === '*' ? pal[i % pal.length] : hit[1]) : pal[i % pal.length];
    if (/wood|door|bench/i.test(s.label || '')) s.mat = 'wood'; if (/metal|steel|car/i.test(s.label || '')) s.mat = 'metal'; });
  setView('solid'); rebuildAll(); toast('🎨 Painted'); }
function onHoloCmd(c) {
  if (c.cmd === 'paint') return paintAll(c.value);
  if (c.cmd === 'reset_view') return resetView();
  if (c.cmd === 'focus') { const i = HG.specs.findIndex(s => (s.label || '').toLowerCase().includes((c.label || '').toLowerCase())); if (i >= 0) flyTo(i); else toast('No part called ' + c.label); return; }                                     // voice commands from OCEAN's tools
  openHolo();
  if (c.cmd === 'edit' && /push|pull|extrude/.test(c.action)) { const r = pushFace((c.action === 'pull' ? -1 : 1) * (+c.value || .1)); if (r.error) toast(r.error); return; }
  if (c.cmd === 'face') { const r = selectFace(c.value); if (r.error) toast(r.error); return; }
  if (c.cmd === 'edit') { const r = editSel(c); if (r.error) toast(r.error); return; }
  if (c.cmd === 'select') {                           // "legs", "leg 1, leg 2", "seat and back", "all / poori chair" -> every match
    const raw = (c.label || '').toLowerCase().trim();
    const all = /^(all|everything|sab|sabhi|poora|poori|whole|full|model)\b/.test(raw) || (HG.title && raw === String(HG.title).toLowerCase());
    const num = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };
    const terms = raw.split(/,|\band\b|\baur\b|&/).map(t => t.trim()).filter(Boolean)
      .flatMap(t => [t, t.replace(/s$/, ''), t.replace(/\b(one|two|three|four|five|six)\b/g, m => num[m])]);
    const hits = HG.specs.map((s, k) => [k, (s.label || s.type || '').toLowerCase()])
      .filter(([k, l]) => all || terms.some(t => t && (l.includes(t) || t.includes(l)))).map(([k]) => k);
    selectPart(hits.length ? hits[0] : -1); HG.group = hits.length > 1 ? hits : null;
    if (!hits.length) toast('No part called ' + c.label); else if (hits.length > 1) toast(`✓ ${hits.length} parts selected`);
    return; }
  if (c.cmd === 'view') return setView(c.value);
  if (c.cmd === 'explode') return setExplode(!!c.value);
  if (c.cmd === 'labels') return setLabels(!!c.value);
  if (c.cmd === 'full') return setFull(!!c.value);
  if (c.cmd === 'guide') return setGuide(!!c.value);
  if (c.cmd === 'library') { if (!loadLibrary(c.value)) toast('Not in library: ' + c.value); return; }
  if (c.cmd === 'animate_all') { pushUndo(); (c.anims || []).forEach(a => { const s = HG.specs[a.i]; if (s) { s.anim = a.anim ? Object.assign({ start: performance.now() }, a.anim) : null; } }); rebuildAll(); return; }
  if (c.cmd === 'stop_anim') { HG.specs.forEach(s => s.anim = null); rebuildAll(); return; }
  if (c.cmd === 'drop_all') { HG.specs.forEach(s => s.anim = { type: 'drop', start: performance.now() }); HG.dirty = true; return; }
  if (c.cmd === 'undo') return undoHolo(); if (c.cmd === 'redo') return redoHolo();
  if (c.cmd === 'png') return exportPNG(); if (c.cmd === 'video') return turntable();
  if (c.cmd === 'rotate_view') { HG.spin = !!c.value; HG.dirty = true; }
}
let hdrag = null;
hc.addEventListener('mousedown', e => hdrag = [e.clientX, e.clientY]);
addEventListener('mouseup', () => hdrag = null);
addEventListener('mousemove', e => { if (!hdrag) return; onHoloCtrl({ yaw: (e.clientX - hdrag[0]) / 120, pitch: (e.clientY - hdrag[1]) / 160 }); hdrag = [e.clientX, e.clientY]; });
hc.addEventListener('wheel', e => { e.preventDefault(); const r = hc.getBoundingClientRect(), sx = (e.clientX - r.left) / r.width, sy = (e.clientY - r.top) / r.height;
  const k = Math.exp(-e.deltaY / 500), before = stageToWorld(sx, sy); HG.spin = false;
  HG.tz = Math.max(.02, Math.min(3000, HG.tz * k)); HG.zoom = HG.tz;                     // jump so the point stays under the cursor
  const g = HG.g; if (g) { HG.sc = Math.min(W2(), H2()) * .42 / g.r * HG.zoom; const after = stageToWorld(sx, sy);
    HG.pan = HG.pan.map((v, i) => v + before[i] - after[i]); } HG.dirty = true; }, { passive: false });
function flyTo(i) { const geo = HG.parts[i]; if (!geo || !HG.g) return; let r = .02;
  geo.E.forEach(s => s.forEach(v => r = Math.max(r, Math.hypot(v[0] - geo.c[0], v[1] - geo.c[1], v[2] - geo.c[2]))));
  const from = HG.pan.slice(), to = geo.c.map((v, k) => v - HG.g.c[k]), z0 = HG.tz, z1 = Math.max(.02, Math.min(3000, HG.g.r / r * .55)), t0 = performance.now();
  HG.spin = false; selectPart(i);
  (function step(now) { const k = Math.min(1, (now - t0) / 700), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
    HG.pan = from.map((v, j) => v + (to[j] - v) * e); HG.tz = HG.zoom = z0 * Math.pow(z1 / z0, e); HG.dirty = true; if (k < 1) requestAnimationFrame(step); })(t0); }
function resetView() { HG.pan = [0, 0, 0]; HG.tz = 1; HG.dirty = true; }
let panDrag = null;
hc.addEventListener('mousedown', e => { if (!e.shiftKey) return; panDrag = [e.clientX, e.clientY]; e.stopImmediatePropagation(); }, true);
addEventListener('mousemove', e => { if (!panDrag) return; const d = screenDelta(-(e.clientX - panDrag[0]) / W2(), -(e.clientY - panDrag[1]) / H2());
  HG.pan = HG.pan.map((v, i) => v + d[i]); panDrag = [e.clientX, e.clientY]; HG.dirty = true; });
addEventListener('mouseup', () => panDrag = null);
addEventListener('keydown', e => { if (HG.open && e.key === '0' && document.activeElement.tagName !== 'INPUT') resetView(); });
hc.addEventListener('dblclick', e => { const r = hc.getBoundingClientRect(), i = pickAt((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
  if (i >= 0) flyTo(i); else { HG.spin = !HG.spin; HG.dirty = true; } });

/* ===================================================== SHAPE TOOLS + SELECT/MOVE (gesture + mouse) */
const TOOLS2D = ['line', 'rect', 'circle', 'tri'], TOOLS3D = ['cube', 'sphere', 'cyl', 'cone'];
document.querySelectorAll('#holo-tools [data-tool]').forEach(b => b.onclick = () => pickTool(b.dataset.tool));
function pickTool(t) {
  if (t === 'undo') return undoHolo();
  HG.tool = t; document.querySelectorAll('#holo-tools [data-tool]').forEach(b => b.classList.toggle('on', b.dataset.tool === t));
  if (t !== 'rotate') HG.spin = false;
  holoHint({ select: 'Pinch / click a part to select it, drag to move it · two hands = resize it', free: 'Pinch & move to draw freely', line: 'Pinch, drag, release → straight line', rect: 'Drag corner to corner', circle: 'Drag from centre outward',
    tri: 'Drag from top to base corner', cube: 'Drag to size a 3D cube', sphere: 'Drag from centre to size a sphere', cyl: 'Drag up to set the height',
    cone: 'Drag up to set the height', rotate: 'Mouse drag rotates · wheel zooms' }[t] || '');
}
function toolAt(x, y) {
  const st = $('#holo-stage').getBoundingClientRect();
  for (const b of document.querySelectorAll('#holo-tools [data-tool]')) { const r = b.getBoundingClientRect();
    const px = st.left + x * st.width, py = st.top + y * st.height;
    if (px >= r.left - 6 && px <= r.right + 6 && py >= r.top - 4 && py <= r.bottom + 4) return b.dataset.tool; }
  return null;
}
function shapePoints(t, a, b) {
  const [x0, y0] = a, [x1, y1] = b, P = [];
  if (t === 'line') return [a, b];
  if (t === 'rect') return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];
  if (t === 'tri') { const base = y1, w = Math.abs(x1 - x0) || .05; return [[x0, y0], [x0 + w, base], [x0 - w, base], [x0, y0]]; }
  if (t === 'circle') { const ar = W2() / H2(), r = Math.hypot((x1 - x0) * ar, y1 - y0);
    for (let i = 0; i <= 48; i++) { const q = i / 48 * 6.283; P.push([x0 + Math.cos(q) * r / ar, y0 + Math.sin(q) * r]); } return P; }
  return [a, b];
}
function W2() { return hc.clientWidth || 1; } function H2() { return hc.clientHeight || 1; }
function screenDelta(dx, dy) {                                // stage-normalised drag → world delta on the view plane
  const sc = (HG.sc || 300), u = dx * W2() / sc, v = -dy * H2() / sc, cy = Math.cos(HG.yaw), sy = Math.sin(HG.yaw);
  return [u * cy, -u * sy, v];
}
function stageToWorld(sx, sy) {
  const g = HG.g || { c: [0, 0, .5], r: 1, tc: [0, 0, .5], tr: 1, minz: 0 };
  if (!HG.g) HG.g = g;
  const d = screenDelta(sx - .5, sy - .5); return [g.c[0] + HG.pan[0] + d[0], g.c[1] + HG.pan[1] + d[1], g.c[2] + HG.pan[2] + d[2]];
}
function shape3D(t, a, b) {
  const A = stageToWorld(a[0], a[1]), B = stageToWorld(b[0], b[1]), d = Math.max(.03, Math.hypot(B[0] - A[0], B[1] - A[1], B[2] - A[2]));
  const r2 = v => Math.round((HG.snap ? Math.round(v / .05) * .05 : v) * 1000) / 1000;
  if (t === 'cube') return { type: 'box', label: 'Cube', pos: A.map(r2), size: [r2(d), r2(d), r2(d)], rot: [0, 0, 0], color: 'cyan' };
  if (t === 'sphere') return { type: 'sphere', label: 'Sphere', pos: A.map(r2), radius: r2(d), rot: [0, 0, 0], color: 'cyan' };
  const h = Math.max(.05, Math.abs(B[2] - A[2]) || d), mid = [A[0], A[1], (A[2] + B[2]) / 2];
  return { type: t === 'cyl' ? 'cylinder' : 'cone', label: t === 'cyl' ? 'Cylinder' : 'Cone', pos: mid.map(r2), radius: r2(Math.max(.04, h * .3)), height: r2(h), rot: [0, 0, 0], color: 'cyan' };
}
function shapeStart(id, x, y) {
  const t = toolAt(x, y);
  if (t) { HG.shape[id] = { palette: true }; pickTool(t); return; }
  if (HG.tool === 'select') {
    let bf = null, bd = 28; (HG.faceScr || []).forEach(([c, nm]) => { const d = Math.hypot(c[0] - x * W2(), c[1] - y * H2()); if (d < bd) { bd = d; bf = nm; } });
    if (bf && HG.sel >= 0) { selectFace(bf); pushUndo(); HG.drag = { id, last: [x, y], face: true }; return; }
    const i = pickAt(x, y); selectPart(i); if (i >= 0) { pushUndo(); HG.drag = { id, last: [x, y], i }; } return; }
  if (HG.tool === 'free' || HG.tool === 'rotate') { HG.cur[id] = [[x, y]]; HG.extr = null; return; }
  HG.shape[id] = { tool: HG.tool, a: [x, y], b: [x, y] };
}
function shapeMove(id, x, y) {
  if (HG.drag && HG.drag.id === id && HG.drag.face) { const dy = HG.drag.last[1] - y, dx = x - HG.drag.last[0];
    const dist = (Math.abs(dy) > Math.abs(dx) ? dy * H2() : dx * W2()) / (HG.sc || 300);
    if (Math.abs(dist) > .004) { const f = HG.face, s = f && HG.specs[f.i];
      if (s) { const n = BOX_FACES.find(b => b[1] === f.name) || [0, '', 2, 1]; pushFaceSilent(n[3] * (n[2] === 2 ? 1 : 1) * dist); }
      HG.drag.last = [x, y]; } return; }
  if (HG.drag && HG.drag.id === id) { const s = HG.specs[HG.drag.i]; const d = screenDelta(x - HG.drag.last[0], y - HG.drag.last[1]);
    s.pos = s.pos.map((v, k) => v + d[k]); HG.drag.last = [x, y]; HG.parts[HG.drag.i] = Object.assign(partGeo(s), { born: 0 }); HG.dirty = true; return; }
  const s = HG.shape[id];
  if (s) { if (!s.palette) s.b = [x, y]; return; }
  const st = HG.cur[id] || (HG.cur[id] = []); const l = st[st.length - 1];
  if (!l || Math.hypot(x - l[0], y - l[1]) > .003) st.push([x, y]);
}
function shapeEnd(id) {
  if (HG.drag && HG.drag.id === id && HG.drag.face) { HG.drag = null; syncSoon(); return; }
  if (HG.drag && HG.drag.id === id) { const i = HG.drag.i, s = HG.specs[i]; s.pos = s.pos.map(snapV); HG.drag = null; rebuild(i); return; }
  const s = HG.shape[id]; delete HG.shape[id];
  if (s) {
    if (s.palette || Math.hypot(s.b[0] - s.a[0], s.b[1] - s.a[1]) < .015) return;
    if (TOOLS2D.includes(s.tool)) { HG.strokes.push(shapePoints(s.tool, s.a, s.b)); call('holo_strokes', HG.strokes); }
    else { pushUndo(); addPart(shape3D(s.tool, s.a, s.b)); if ($('#holo-name').textContent === 'WORKSPACE') $('#holo-name').textContent = 'MY BUILD'; }
    return;
  }
  const st = HG.cur[id]; if (st && st.length > 2) { HG.strokes.push(smooth(st)); call('holo_strokes', HG.strokes); }
  delete HG.cur[id];
}
function drawShapePreviews() {
  const W = W2(), H = H2();
  for (const s of Object.values(HG.shape)) { if (s.palette) continue;
    hx.setLineDash([5, 5]); hx.lineWidth = 2; hx.strokeStyle = '#ffb36b';
    if (TOOLS2D.includes(s.tool)) { const P = shapePoints(s.tool, s.a, s.b); hx.beginPath(); P.forEach((q, i) => i ? hx.lineTo(q[0] * W, q[1] * H) : hx.moveTo(q[0] * W, q[1] * H)); hx.stroke(); }
    else { const r = Math.hypot((s.b[0] - s.a[0]) * W, (s.b[1] - s.a[1]) * H); hx.beginPath();
      if (s.tool === 'cube') hx.rect(s.a[0] * W - r / 2, s.a[1] * H - r / 2, r, r); else hx.arc(s.a[0] * W, s.a[1] * H, Math.max(4, r), 0, 6.283); hx.stroke();
      hx.fillStyle = '#ffd29a'; hx.font = '11px Consolas'; hx.fillText(s.tool.toUpperCase(), s.a[0] * W + 8, s.a[1] * H - 8); }
    hx.setLineDash([]); }
}
hc.addEventListener('mousedown', e => { if (HG.tool === 'rotate') return; const r = hc.getBoundingClientRect();
  HG.mouseDraw = true; shapeStart('mouse', (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height); e.stopImmediatePropagation(); hdrag = null; }, true);
addEventListener('mousemove', e => { if (!HG.mouseDraw) return; const r = hc.getBoundingClientRect();
  shapeMove('mouse', (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height); HG.dirty = true; });
addEventListener('mouseup', () => { if (HG.mouseDraw) { HG.mouseDraw = false; shapeEnd('mouse'); HG.dirty = true; } });

/* ===================================================== FACE ID LOCK */
const lk = $('#lock-canvas'), lx = lk.getContext('2d'); let lockFails = 0, lockBusy = false, hasPin = false, lockRetryT = 0;
function lockFace(pts) { lx.clearRect(0, 0, 300, 300); lx.fillStyle = '#ffb048';
  pts.forEach(p => lx.fillRect(p[0] * 300, p[1] * 300, 1.6, 1.6)); }
function lockAnim(now) { requestAnimationFrame(lockAnim); if ($('#lock').classList.contains('hidden')) return;
  lx.strokeStyle = 'rgba(255,176,72,.7)'; lx.lineWidth = 3; lx.beginPath(); const a = now / 400; lx.arc(150, 150, 142, a, a + 1.2); lx.stroke(); }
requestAnimationFrame(lockAnim);
let lockDone = false;
function unlockedUI() { lockDone = true; $('#lock').className = 'ok leaving';
  setTimeout(() => { $('#lock').className = 'hidden'; const a = $('#app'); a.classList.remove('reveal'); void a.offsetWidth; a.classList.add('reveal'); AV.setMood('smile', 2500); }, 800); }
function showLock(pin) { hasPin = !!pin; lockFails = 0; lockDone = false; $('#lock').className = ''; $('#lock-sub').textContent = 'Look at the camera';
  $('#lock-pin').classList.toggle('hidden', !hasPin); scanLock(); }
// on the lock screen just start typing the PIN digits
document.addEventListener('keydown', e => { const L = $('#lock'); if (!hasPin || !L || L.className.includes('hidden')) return;
  const inp = $('#lock-pin-input'); if (/^[0-9]$/.test(e.key) && document.activeElement !== inp) { inp.classList.remove('hidden'); inp.focus(); } });
async function scanLock() {
  if (lockBusy || lockDone) return; lockBusy = true; $('#lock').className = ''; $('#lock-sub').textContent = 'Scanning face…';
  const r = await call('face_unlock'); lockBusy = false;
  if (lockDone) return;                                   // already unlocked with the PIN
  if (r && r.ok) { lockDone = true; clearTimeout(lockRetryT);   // unlocked: no pending retry may re-open the lock
    $('#lock').className = 'ok'; $('#lock-sub').textContent = r.message || 'Welcome back';
    setTimeout(() => $('#lock').className = 'ok leaving', 650);
    setTimeout(() => { $('#lock').className = 'hidden'; const a = $('#app'); a.classList.remove('reveal'); void a.offsetWidth; a.classList.add('reveal'); AV.setMood('smile', 2500); }, 1200);
    return; }
  lockFails++; $('#lock').className = 'bad'; $('#lock-sub').textContent = ((r && r.message) || 'Face not recognised') + (lockFails < 12 ? ' · trying again…' : '');
  if (hasPin && lockFails >= 2) $('#lock-pin').classList.remove('hidden');
  clearTimeout(lockRetryT);
  if (lockFails < 12) lockRetryT = setTimeout(() => { if (!lockDone && !$('#lock').classList.contains('hidden')) scanLock(); }, 1800);   // keep looking
}
$('#lock-retry').onclick = scanLock;
$('#lock-pin').onclick = () => { $('#lock-pin-input').classList.remove('hidden'); $('#lock-pin-input').focus(); };
$('#lock-pin-input').onkeydown = async e => { if (e.key !== 'Enter') return; const r = await call('check_pin', e.target.value);
  e.target.value = ''; if (r && r.ok) { unlockedUI(); } else toast((r && r.message) || 'Wrong PIN'); };

/* ===================================================== EVENTS FROM PYTHON */
/* ---- Gallery: everything OCEAN made, slides in from the right when something new is ready ---- */
const GAL = { items: [], sel: null, thumbs: {} };
const ICON = { audio: '🎵', pdf: '📄', video: '🎬', image: '🖼' };
async function galLoad() { const a = api(); if (!a || !a.media_items) return; GAL.items = await a.media_items() || []; galRender(); }
function galOpen(on) { $('#gal').classList.toggle('closed', !on); if (on) galLoad(); }
async function galThumb(it, el) {
  if (GAL.thumbs[it.id]) { el.innerHTML = `<img src="${GAL.thumbs[it.id]}">`; return; }
  if (it.kind !== 'image' && it.kind !== 'video') { el.textContent = ICON[it.kind] || '📁'; return; }
  const u = await api().media_thumb(it.id); if (u) { GAL.thumbs[it.id] = u; el.innerHTML = `<img src="${u}">`; }
}
function galRender(newId) {
  $('#gal-n').textContent = GAL.items.length || '';
  const g = $('#gal-grid'); g.innerHTML = '';
  GAL.items.forEach(it => { const d = document.createElement('div'); d.className = 'gi' + (it.id === GAL.sel ? ' sel' : '') + (it.id === newId ? ' new' : '');
    const box = document.createElement('div'); box.style.cssText = 'width:100%;height:100%;display:grid;place-items:center'; d.appendChild(box);
    const tag = document.createElement('i'); tag.textContent = it.kind === 'video' ? '▶ VIDEO' : it.kind.toUpperCase(); d.appendChild(tag);
    d.onclick = () => galShow(it.id); g.appendChild(d); galThumb(it, box); });
  if (!GAL.sel && GAL.items[0]) galShow(GAL.items[0].id);
  if (!GAL.items.length) $('#gal-big').innerHTML = '<div class="cap">Nothing yet. Images, videos and files I make will show up here.</div>';
}
async function galShow(id) {
  const it = GAL.items.find(x => x.id === id); if (!it) return; GAL.sel = id;
  document.querySelectorAll('.gi').forEach((el, i) => el.classList.toggle('sel', GAL.items[i] && GAL.items[i].id === id));
  const b = $('#gal-big'); const when = new Date(it.t * 1000).toLocaleString();
  b.innerHTML = `<div id="gal-media" style="display:grid;place-items:center;min-height:120px;font-size:40px">${ICON[it.kind] || '📁'}</div>
    <div class="cap"></div><div class="acts"><button data-a="open">Open</button><button data-a="folder">Folder</button>
    <button data-a="email">Email me</button><button data-a="delete">Delete</button></div>`;
  b.querySelector('.cap').innerHTML = `<span></span><small></small>`;
  b.querySelector('.cap span').textContent = it.title; b.querySelector('.cap small').textContent = `${it.kind} · ${it.mb} MB · ${when}`;
  if (it.kind === 'image' || it.kind === 'video') { const u = GAL.thumbs[it.id] || await api().media_thumb(it.id);
    if (u) { GAL.thumbs[it.id] = u; b.querySelector('#gal-media').innerHTML = `<img src="${u}" title="Open">`;
      b.querySelector('#gal-media img').onclick = () => galAct('open'); } }
  b.querySelectorAll('.acts button').forEach(x => x.onclick = () => galAct(x.dataset.a));
}
async function galAct(a) {
  if (!GAL.sel) return; if (a === 'delete' && !confirm('Move this file to the Recycle Bin?')) return;
  const r = await api().media_act(GAL.sel, a) || {};
  toast(r.error ? '⚠ ' + r.error : a === 'email' ? (r.sent ? '📧 Emailed (and removed from the laptop)' : '⚠ ' + (r.error || 'not sent')) :
        a === 'delete' ? '🗑 Moved to Recycle Bin' : '✓ ' + a);
  if (a === 'delete' || a === 'email') { GAL.sel = null; galLoad(); }
}
$('#pill-gal').onclick = () => galOpen($('#gal').classList.contains('closed'));
$('#gal-x').onclick = () => galOpen(false);
setTimeout(galLoad, 2500);

window.OCEAN = { on(kind, d) {
  (LIS[kind] || []).forEach(f => { try { f(d); } catch (e) {} });
  switch (kind) {
    case 'stats': onStats(d); break;
    case 'state': setState(d.state, d.sub); break;
    case 'level': S.target = Math.max(S.target, d.v); break;
    case 'user_text': addMsg('me', d.text, d.stream); if (d.final) S.curMe = null; break;
    case 'ai_text': addMsg('ai', d.text, d.stream); break;
    case 'turn_end': S.curAi = null; S.curMe = null; break;
    case 'tool': onTool(d); break;
    case 'vision': onVision(d); break;
    case 'link': { const p = $('#pill-link'); p.className = 'pill ' + (d.ok ? 'ok' : d.warn ? 'warn' : 'bad'); p.lastChild.textContent = d.text; break; }
    case 'index': { const p = $('#pill-index'); p.className = 'pill ' + (d.state === 'ready' ? 'ok' : 'warn');
      p.lastChild.textContent = (d.state === 'ready' ? '' : 'Indexing ') + Number(d.files).toLocaleString() + ' files'; break; }
    case 'mic': S.mic = d.on; $('#btn-mic').classList.toggle('on', d.on); break;
    case 'screen': S.screen = d.on; $('#btn-screen').classList.toggle('on', d.on); vis('#vis-screen', d.on); break;
    case 'gesture': { const mm = d.on ? (d.mode || 'mouse') : null; S.gesture = mm === 'mouse'; $('#btn-gesture').classList.toggle('on', mm === 'mouse'); vis('#vis-gesture', !!mm, mm ? mm.toUpperCase() : 'OFF'); setHMode(mm); break; }
    case 'face': vis('#vis-face', !!d.ok, d.label); break;
    case 'lens_result': showLens(d); break;
    case 'cam_frame': if (!$('#lock').classList.contains('hidden')) $('.lock-ring').style.backgroundImage = `url(${d.src})`;
      $('#cam-img').src = d.src; $('#cam-box').classList.add('live'); break;
    case 'camera': vis('#vis-cam', d.on); if (!d.on) { $('#cam-img').removeAttribute('src'); $('#cam-box').classList.remove('live'); $('#cam-mode').textContent = 'IDLE'; } break;
    case 'cam_vision': S.camv = d.on; $('#btn-cam').classList.toggle('on', d.on); break;
    case 'hand_mode': setHMode(d.mode); break;
    case 'holo_open': openHolo(); break;
    case 'holo_close': closeHolo(); break;
    case 'holo_draw': onHoloDraw(d); break;
    case 'holo_model': onHoloModel(d.model); break;
    case 'holo_begin': onHoloBegin(d); break;
    case 'holo_part': addPart(d.part); break;
    case 'holo_meta': onHoloMeta(d); break;
    case 'holo_done': $('#holo-dims').textContent += `  ·  ${d.parts} parts · built in ${d.seconds}s`; break;
    case 'holo_hands': HG.hands = d.cursors || []; HG.dirty = true; break;
    case 'holo_ctrl': onHoloCtrl(d); break;
    case 'holo_cmd': onHoloCmd(d); break;
    case 'holo_status': $('#holo-hint').textContent = d.text; break;
    case 'lock': if (d.on) { if (!lockDone || d.force) showLock(d.pin); } else $('#lock').className = 'hidden'; break;
    case 'error': addMsg('ai', '⚠ ' + d.text); break;
    case 'lock_status': $('#lock-sub').textContent = d.text; break;
    case 'ai_doc': addMsg('ai', `📄 ${d.title}\n\n${d.text}\n\nSaved: ${d.path}`); S.curAi = null; break;
    case 'toast': toast(d.text); break;
    case 'media': { const it = d.item || d; GAL.items = [it, ...GAL.items.filter(x => x.id !== it.id)]; GAL.sel = it.id; $('#gal').classList.remove('closed');
      galRender(it.id); galShow(it.id); toast('🖼 New: ' + it.title); break; }
    case 'media_panel': galOpen(d.open !== false); break;
    case 'need_key': $('#btn-settings').click(); toast('Paste your free Gemini API key to wake me up'); break;
  } } };
function tick() { const d = new Date(); $('#clock').textContent = d.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) + ' · ' + d.toLocaleDateString([], {day:'2-digit',month:'short'}); }
setInterval(tick, 10000); tick();
resize(); requestAnimationFrame(draw);
window.addEventListener('pywebview' + 'ready', () => call('ui_ready', [innerWidth, innerHeight, devicePixelRatio, screen.width, screen.height]));

/* ===================================================== DEMO MODE (opened in a normal browser) */
const DEMO = { call(fn, ...a) {
  if (fn === 'speed_test') return new Promise(r => setTimeout(() => r({ download_mbps: 48.6, upload_mbps: 21.3, ping_ms: 18, seconds_taken: 2.9 }), 2900));
  if (fn === 'face_scan') return new Promise(r => { let k = 0; const iv = setInterval(() => { OCEAN.on('vision', { face: fakeFace(k++), mode: 'FACE SCAN' }); }, 60);
    setTimeout(() => { clearInterval(iv); r({ ok: true, label: 'BOSS ✓', message: 'Face matched: welcome back, Boss' }); }, 2600); });
  if (fn === 'send_text') { demoReply(a[0]); return {}; }
  if (fn === 'get_settings') return { voice: 'Kore', half_duplex: true, mic_on_start: true, user_name: 'Boss' };
  if (fn === 'set_gesture' && a[0]) demoHands();
  return {}; } };
// demo data ONLY for a plain browser preview: inside the app the backend can attach a few seconds late, and fake
// stats mixed with the real ones made battery/CPU jump up and down — so wait longer and stop the moment the app connects
let REAL = false; window.addEventListener('pywebview' + 'ready', () => { REAL = true; });
if (!api() && !/pywebview/i.test(navigator.userAgent) && !window.chrome?.webview) setTimeout(() => {
  if (api() || REAL) return;
  let rx = 0, tx = 0;
  const demoIv = setInterval(() => { if (api() || REAL) return clearInterval(demoIv); rx += 20000 + Math.random()*400000; tx += 5000 + Math.random()*60000;
    OCEAN.on('stats', { cpu: 12 + Math.random()*25, ram: 61 + Math.random()*4, ram_used_gb: 4.8, ram_total_gb: 7.7, battery: 84, plugged: true, disk: 71, net_rx: rx, net_tx: tx, time: Date.now()/1000 }); }, 1000);
  OCEAN.on('link', { ok: true, text: 'Gemini Live · Kore' });
  OCEAN.on('index', { state: 'ready', files: 214573 });
  OCEAN.on('mic', { on: true }); setState('listening');
  setTimeout(() => demoReply('Internet speed check karo'), 1500);
}, 400);
function demoReply(q) {
  setState('thinking'); OCEAN.on('tool', { name: /speed/i.test(q) ? 'internet_speed' : 'find_files', args: { query: q }, state: 'start' });
  setTimeout(() => { OCEAN.on('tool', { name: /speed/i.test(q) ? 'internet_speed' : 'find_files', state: 'done', ms: 2870, summary: '{"download_mbps":48.6,"upload_mbps":21.3,"ping_ms":18}' });
    setState('speaking'); const words = (/speed/i.test(q) ? 'Boss, aapka internet 48.6 Mbps download aur 21.3 Mbps upload de raha hai, ping sirf 18 milliseconds. Streaming ke liye bilkul perfect.' : 'Done, Boss. ' + q).split(' ');
    let i = 0; const iv = setInterval(() => { OCEAN.on('ai_text', { text: (i ? ' ' : '') + words[i], stream: true }); OCEAN.on('level', { v: .5 + Math.random()*.5 });
      if (++i >= words.length) { clearInterval(iv); OCEAN.on('turn_end', {}); setState('listening'); } }, 130); }, 1200);
}
function fakeFace(k) { const pts = []; for (let i = 0; i < 360; i++) { const a = i / 360 * 6.283 * 7, r = .5 * Math.sqrt(i / 360);
  pts.push([.5 + Math.cos(a) * r * .32 + Math.sin(k/6)*.01, .5 + Math.sin(a) * r * .8]); } return pts; }
function demoHands() { let k = 0; const iv = setInterval(() => { if (!S.gesture) return clearInterval(iv); k++;
  const bx = .45 + Math.sin(k/20)*.15, by = .62; const pts = [[bx, by]];
  [[-.12,-.08],[-.07,-.18],[-.02,-.26],[.03,-.2],[.09,-.18]].forEach((f, fi) => { for (let j = 1; j <= 4; j++) pts.push([bx + f[0]*j/4*1.4, by + f[1]*j/4*(fi === 1 && Math.sin(k/8) > .5 ? .5 : 1)]); });
  OCEAN.on('vision', { hands: [pts], gesture: Math.sin(k/8) > .5 ? 'pinch · drag' : 'pointer', mode: 'HAND CONTROL' }); }, 50); }
// expose the live state to v3.js (this file is one closure)
window.S = S; window.HG = HG; window.bus_on = bus_on; window.selectPart = selectPart; window.rebuildAll = rebuildAll;
})();
