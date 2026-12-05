/* OCEAN · HOLO HUD core (design C, owner's pick 5 Dec 2026): JARVIS-style cyan arc reactor on the #core canvas.
   idle = slow spin, listening = brighter + mic ticks, thinking = fast counter-spin, speaking = ring pulses with her voice.
   Finger snap (bus 'snap') or Ctrl+Shift+S = power-up shockwave. Replaces the older avatar UI. */
(() => {
  const TAU = Math.PI * 2;
  const PAL = { idle: [25, 227, 255], listening: [94, 246, 255], thinking: [120, 200, 255], speaking: [60, 240, 255] };
  const col = [25, 227, 255];
  let lv = 0, spin = 0, last = 0, boost = 0, waves = [];
  const bars = new Float32Array(96);
  const rgba = (a, c = col) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

  function snap() { const n = performance.now(); waves.push(n, n + 160); boost = 1; }
  window.HUD_SNAP = snap;
  if (typeof window.bus_on === 'function') window.bus_on('snap', snap);
  addEventListener('keydown', e => { if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 's') { e.preventDefault(); snap(); } });

  function arc(g, X, Y, r, a0, a1, w, a, blur) {
    g.beginPath(); g.arc(X, Y, r, a0, a1); g.lineWidth = w; g.strokeStyle = rgba(a);
    g.shadowColor = rgba(.9); g.shadowBlur = blur || 0; g.stroke(); g.shadowBlur = 0;
  }

  window.V3RING = (g, W, H, t, S, now) => {
    const dt = Math.min(.05, last ? (now - last) / 1000 : .016); last = now;
    const st = S.state || 'idle', tgt = PAL[st] || PAL.idle;
    for (let i = 0; i < 3; i++) col[i] += (tgt[i] - col[i]) * .06;
    lv += (Math.max(0, Math.min(1, (S.level || 0) * 1.7)) - lv) * .25;
    boost *= Math.pow(.25, dt);
    const sp = (st === 'thinking' ? 1.6 : st === 'speaking' ? .7 : st === 'listening' ? .45 : .22) + boost * 2.2;
    spin += sp * dt;

    const X = W / 2, Y = H * .47, R = Math.min(W * .42, H * .40);
    g.clearRect(0, 0, W, H);
    g.save(); g.lineCap = 'butt';

    // ambient glow
    let gr = g.createRadialGradient(X, Y, R * .1, X, Y, R * 1.25);
    gr.addColorStop(0, rgba(.16 + lv * .14 + boost * .2)); gr.addColorStop(.5, rgba(.05)); gr.addColorStop(1, rgba(0));
    g.fillStyle = gr; g.fillRect(X - R * 1.3, Y - R * 1.3, R * 2.6, R * 2.6);

    // crosshair lines
    g.strokeStyle = rgba(.22); g.lineWidth = 1;
    g.beginPath();
    g.moveTo(X - R * 1.02, Y); g.lineTo(X - R * .66, Y); g.moveTo(X + R * .66, Y); g.lineTo(X + R * 1.02, Y);
    g.moveTo(X, Y - R * 1.02); g.lineTo(X, Y - R * .66); g.moveTo(X, Y + R * .66); g.lineTo(X, Y + R * 1.02);
    g.stroke();

    // outer thin ring + dotted ring
    arc(g, X, Y, R, 0, TAU, 1, .3);
    g.setLineDash([1.5, 7]); arc(g, X, Y, R * .94, spin * -.15, spin * -.15 + TAU, 1.2, .45); g.setLineDash([]);

    // tick ring (reacts to voice when speaking / listening)
    const NT = 96;
    for (let i = 0; i < NT; i++) {
      const target = (st === 'speaking' || st === 'listening') ? lv * (.35 + .65 * Math.abs(Math.sin(i * 1.7 + t * 6))) : 0;
      bars[i] += (target - bars[i]) * .3;
      const a = i / NT * TAU + spin * .1, r0 = R * .88, len = R * (.025 + bars[i] * .12);
      g.strokeStyle = rgba(.25 + bars[i] * .7); g.lineWidth = 2;
      g.beginPath(); g.moveTo(X + Math.cos(a) * r0, Y + Math.sin(a) * r0);
      g.lineTo(X + Math.cos(a) * (r0 - len), Y + Math.sin(a) * (r0 - len)); g.stroke();
    }

    // main thick segmented ring (4 arcs)
    const w1 = R * .045 * (1 + lv * .5);
    for (let k = 0; k < 4; k++) {
      const a0 = spin * .6 + k * TAU / 4 + .12, a1 = a0 + TAU / 4 - .42 + Math.sin(t * .7 + k) * .08;
      arc(g, X, Y, R * .72, a0, a1, w1, .85 + lv * .15, 14 + lv * 18);
    }
    // inner ring + dashed counter-ring
    arc(g, X, Y, R * .6, 0, TAU, 1, .35);
    g.setLineDash([R * .12, R * .05, R * .02, R * .05]);
    arc(g, X, Y, R * .5, -spin * 1.1, -spin * 1.1 + TAU, R * .012, .8, 8);
    g.setLineDash([]);
    // thinking: orbiting sparks
    if (st === 'thinking') for (let i = 0; i < 6; i++) {
      const a = spin * 2.4 + i * TAU / 6; g.fillStyle = rgba(.9);
      g.shadowColor = rgba(1); g.shadowBlur = 10; g.beginPath(); g.arc(X + Math.cos(a) * R * .6, Y + Math.sin(a) * R * .6, R * .012, 0, TAU); g.fill(); g.shadowBlur = 0;
    }

    // core: white ring + glowing disc
    const cr = R * .3 * (1 + lv * .06 + boost * .08);
    gr = g.createRadialGradient(X, Y, 0, X, Y, cr);
    gr.addColorStop(0, rgba(.55 + lv * .3)); gr.addColorStop(.75, rgba(.38)); gr.addColorStop(1, rgba(.12));
    g.fillStyle = gr; g.beginPath(); g.arc(X, Y, cr * .82, 0, TAU); g.fill();
    arc(g, X, Y, cr * .82, 0, TAU, R * .02, .95, 20);
    g.beginPath(); g.arc(X, Y, cr, 0, TAU); g.lineWidth = R * .008; g.strokeStyle = 'rgba(235,255,255,.95)';
    g.shadowColor = rgba(1); g.shadowBlur = 16; g.stroke(); g.shadowBlur = 0;
    // label
    g.font = `600 ${Math.round(R * .075)}px Consolas, monospace`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillStyle = 'rgba(235,255,255,.95)'; g.shadowColor = rgba(1); g.shadowBlur = 12;
    if (g.letterSpacing !== undefined) g.letterSpacing = `${Math.round(R * .025)}px`;
    g.fillText('OCEAN', X + (g.letterSpacing !== undefined ? R * .0125 : 0), Y); g.shadowBlur = 0;
    if (g.letterSpacing !== undefined) g.letterSpacing = '0px';

    // snap shockwaves
    waves = waves.filter(w0 => now - w0 < 1400);
    for (const w0 of waves) {
      const k = (now - w0) / 1400; if (k < 0) continue;
      arc(g, X, Y, R * (.3 + k * 1.1), 0, TAU, 2 + (1 - k) * 4, (1 - k) * .8, 20);
    }
    g.restore();
  };
})();
