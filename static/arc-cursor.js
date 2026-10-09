// Arc Cursor: an original electric-arc trail that follows the cursor (vanilla JS, no dependencies)
// Usage:
//   import ArcCursor from '/static/arc-cursor.js';
//   const arc = ArcCursor({ colors: ['#00ff66', '#00e5ff'] });
//   arc.burst(x, y);   // manual discharge
//   arc.destroy();     // cleanup

const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
const hash = n => { const s = Math.sin(n * 127.1) * 43758.5453; return s - Math.floor(s); };
const toRgb = hex => {
  let h = String(hex).replace('#', '');
  if (h.length === 3) h = h.split('').map(c => c + c).join('');
  const n = parseInt(h, 16);
  return Number.isNaN(n) ? [255, 255, 255] : [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${clamp(a, 0, 1)})`;
const whiten = (c, k) => c.map(v => Math.round(v + (255 - v) * k));

export default function ArcCursor(options = {}) {
  const o = {
    colors: ['#00ff66', '#00e5ff'], // arc color, accent (forks and sparks)
    thickness: 1.5,   // core width in px
    glow: 1,          // halo strength, 0 to 2
    length: 0.45,     // seconds the arc trails behind the cursor
    bend: 12,         // how far filaments writhe, px
    crackle: 1.5,     // fast fine jitter, 0 to 3
    flicker: 0.5,     // brightness flicker, 0 to 1
    strands: 3,       // 1 to 4
    branches: 0.5,    // forks off the arc, 0 to 1
    charge: 0.5,      // sparks at the cursor tip, 0 to 1
    follow: 0.03,     // seconds the arc lags the pointer
    discharge: true,  // burst on click
    burstSize: 1,     // scale of click bolts (0.5 = half as long)
    respectReducedMotion: true, // set false to show the effect even if the OS has "reduce motion" on
    zIndex: 500,
    ...options
  };

  if (o.respectReducedMotion && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    console.info('[ArcCursor] disabled because the system "reduce motion" setting is on. Pass respectReducedMotion: false to override.');
    return { destroy() {}, burst() {} };
  }

  const c0 = toRgb(o.colors[0]);
  const c1 = toRgb(o.colors[1] || o.colors[0]);
  const core = whiten(c0, 0.8);

  const canvas = document.createElement('canvas');
  Object.assign(canvas.style, {
    position: 'fixed', inset: '0', width: '100%', height: '100%',
    pointerEvents: 'none', zIndex: String(o.zIndex)
  });
  canvas.setAttribute('aria-hidden', 'true');
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');

  let w = 1, h = 1, dpr = 1, raf = 0, alive = true;
  let last = performance.now() / 1000;
  let lastMove = -10;
  const target = { x: 0, y: 0, has: false };
  const smooth = { x: 0, y: 0 };
  const pts = [];
  const zaps = [];
  const sparks = [];

  const resize = () => {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth;
    h = window.innerHeight;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  };

  // A jagged lightning line between two points, ends pinned
  const jagged = (x0, y0, x1, y1, jit, step = 7) => {
    const dx = x1 - x0, dy = y1 - y0;
    const len = Math.hypot(dx, dy) || 1;
    const n = Math.max(2, Math.round(len / step));
    const nx = -dy / len, ny = dx / len;
    const out = [];
    for (let i = 0; i <= n; i++) {
      const u = i / n;
      const pin = Math.sin(u * Math.PI);
      const off = (Math.random() - 0.5) * 2 * jit * pin;
      out.push({ x: x0 + dx * u + nx * off, y: y0 + dy * u + ny * off });
    }
    return out;
  };

  const addZap = (points, life, color, width) => {
    zaps.push({ points, born: performance.now() / 1000, life, color, width });
  };

  const burst = (x, y) => {
    const count = 6 + Math.floor(Math.random() * 3);
    for (let i = 0; i < count; i++) {
      const ang = Math.random() * Math.PI * 2;
      const len = (55 + Math.random() * 90) * o.burstSize;
      const ex = x + Math.cos(ang) * len, ey = y + Math.sin(ang) * len;
      addZap(jagged(x, y, ex, ey, 14), 0.22 + Math.random() * 0.12, c1, o.thickness * 1.3);
      // sub-fork
      const mid = 0.45 + Math.random() * 0.3;
      const mx = x + Math.cos(ang) * len * mid, my = y + Math.sin(ang) * len * mid;
      const fa = ang + (Math.random() < 0.5 ? -1 : 1) * (0.5 + Math.random() * 0.6);
      const fl = len * (0.3 + Math.random() * 0.25);
      addZap(jagged(mx, my, mx + Math.cos(fa) * fl, my + Math.sin(fa) * fl, 8), 0.16 + Math.random() * 0.1, c1, o.thickness * 0.8);
    }
    for (let i = 0; i < 14; i++) spawnSpark(x, y, 160);
    wake();
  };

  const spawnSpark = (x, y, speed = 70) => {
    if (sparks.length > 90) return;
    const a = Math.random() * Math.PI * 2;
    const v = speed * (0.4 + Math.random() * 0.8);
    sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, born: performance.now() / 1000, life: 0.2 + Math.random() * 0.3 });
  };

  // Even-spaced samples along the recorded pointer path
  const resample = (step) => {
    const out = [];
    if (pts.length < 2) return out;
    out.push({ ...pts[0] });
    let carry = 0;
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i];
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.hypot(dx, dy);
      if (d === 0) continue;
      let pos = step - carry;
      while (pos <= d) {
        const k = pos / d;
        out.push({ x: a.x + dx * k, y: a.y + dy * k, t: a.t + (b.t - a.t) * k });
        pos += step;
      }
      carry = d - (pos - step);
    }
    out.push({ ...pts[pts.length - 1] });
    return out;
  };

  const drawStrand = (samples, s, now, frameIdx, flick) => {
    const n = samples.length;
    const P = [], A = [];
    const sign = s % 2 === 0 ? 1 : -1;
    const strandBend = s === 0 ? 0.55 : 0.9 + s * 0.2;
    for (let i = 0; i < n; i++) {
      const p = samples[i];
      const prev = samples[Math.max(i - 1, 0)], next = samples[Math.min(i + 1, n - 1)];
      const tx = next.x - prev.x, ty = next.y - prev.y;
      const tl = Math.hypot(tx, ty) || 1;
      const nx = -ty / tl, ny = tx / tl;
      const u = n > 1 ? i / (n - 1) : 1;
      const env = Math.sin(Math.PI * Math.pow(u, 0.7)); // pinned at tail and at the cursor
      const slow = Math.sin(i * 0.45 + now * 3.2 + s * 2.1) * 0.6 + Math.sin(i * 0.17 - now * 2 + s * 5.3) * 0.4;
      const rough = (hash(i * 7.3 + frameIdx * 13.1 + s * 91.7) - 0.5) * 2 * (o.crackle / 1.5);
      const off = (slow * 0.6 + rough * 0.55) * o.bend * strandBend * env * sign;
      P.push({ x: p.x + nx * off, y: p.y + ny * off });
      const age = clamp((now - p.t) / o.length, 0, 1);
      let a = Math.pow(1 - age, 1.3);
      if (s > 0) a *= clamp(0.55 + 0.45 * Math.sin(i * 0.3 + now * 4 + s), 0.2, 1);
      A.push(a * flick);
    }
    const thick = o.thickness * (s === 0 ? 1 : 0.65);
    const passes = [
      { w: thick * 6, a: 0.10 * o.glow, col: c0 },
      { w: thick * 2.6, a: 0.40, col: c0 },
      { w: thick, a: 0.95, col: core }
    ];
    for (const pass of passes) {
      if (pass.a <= 0) continue;
      for (let i = 1; i < n; i++) {
        const a = Math.min(A[i - 1], A[i]);
        if (a < 0.02) continue;
        ctx.strokeStyle = rgba(pass.col, pass.a * a);
        ctx.lineWidth = Math.max(0.4, pass.w * (0.5 + 0.5 * a));
        ctx.beginPath();
        ctx.moveTo(P[i - 1].x, P[i - 1].y);
        ctx.lineTo(P[i].x, P[i].y);
        ctx.stroke();
      }
    }
    return P;
  };

  const frame = ts => {
    raf = 0;
    if (!alive) return;
    const now = ts / 1000;
    const dt = Math.min(0.05, Math.max(0.001, now - last));
    last = now;

    if (target.has) {
      if (o.follow <= 0) {
        // zero lag: path points come straight from the pointer events (see onMove)
        smooth.x = target.x;
        smooth.y = target.y;
      } else {
        const k = 1 - Math.exp(-dt / o.follow);
        smooth.x += (target.x - smooth.x) * k;
        smooth.y += (target.y - smooth.y) * k;
        const lp = pts[pts.length - 1];
        if (!lp || Math.hypot(smooth.x - lp.x, smooth.y - lp.y) > 0.8) pts.push({ x: smooth.x, y: smooth.y, t: now });
      }
    }
    while (pts.length && now - pts[0].t > o.length) pts.shift();

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    const flick = 1 - o.flicker * 0.35 * Math.random();
    const frameIdx = Math.floor(now * 24);
    const samples = resample(6);

    if (samples.length > 3) {
      const strands = clamp(Math.round(o.strands), 1, 4);
      let mainPath = null;
      for (let s = 0; s < strands; s++) {
        const path = drawStrand(samples, s, now, frameIdx, flick);
        if (s === 0) mainPath = path;
      }
      // spawn short forks off the arc
      if (o.branches > 0 && mainPath && samples.length > 10 && Math.random() < o.branches * dt * 40) {
        const i = Math.floor(samples.length * (0.3 + Math.random() * 0.6));
        const p = mainPath[Math.min(i, mainPath.length - 1)];
        const q = mainPath[Math.max(i - 1, 0)];
        const base = Math.atan2(p.y - q.y, p.x - q.x);
        const a = base + (Math.random() < 0.5 ? -1 : 1) * (0.5 + Math.random() * 0.7);
        const l = 18 + Math.random() * 40;
        addZap(jagged(p.x, p.y, p.x + Math.cos(a) * l, p.y + Math.sin(a) * l, 7, 5), 0.12 + Math.random() * 0.12, c1, o.thickness * 0.8);
      }
    }

    // tip glow + charge sparks
    const tipLive = target.has && now - lastMove < 2.2;
    if (tipLive) {
      const resting = now - lastMove > o.length;
      const glowR = 16 * o.glow + 4;
      const g = ctx.createRadialGradient(smooth.x, smooth.y, 0, smooth.x, smooth.y, glowR);
      const strength = (resting ? 0.18 : 0.35) * flick * clamp(o.glow, 0, 1.5);
      g.addColorStop(0, rgba(core, strength));
      g.addColorStop(0.4, rgba(c0, strength * 0.5));
      g.addColorStop(1, rgba(c0, 0));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(smooth.x, smooth.y, glowR, 0, Math.PI * 2);
      ctx.fill();
      if (o.charge > 0 && Math.random() < o.charge * dt * (resting ? 50 : 22)) spawnSpark(smooth.x, smooth.y);
    }

    // zaps (forks and click bolts)
    for (let i = zaps.length - 1; i >= 0; i--) {
      const z = zaps[i];
      const age = (now - z.born) / z.life;
      if (age >= 1) { zaps.splice(i, 1); continue; }
      const a = (1 - age) * flick;
      const passes = [
        { w: z.width * 5, a: 0.10 * o.glow, col: z.color },
        { w: z.width * 2, a: 0.4, col: z.color },
        { w: z.width * 0.9, a: 0.9, col: whiten(z.color, 0.7) }
      ];
      for (const pass of passes) {
        ctx.strokeStyle = rgba(pass.col, pass.a * a);
        ctx.lineWidth = pass.w;
        ctx.beginPath();
        z.points.forEach((p, k) => (k ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.stroke();
      }
    }

    // sparks
    for (let i = sparks.length - 1; i >= 0; i--) {
      const sp = sparks[i];
      const age = (now - sp.born) / sp.life;
      if (age >= 1) { sparks.splice(i, 1); continue; }
      const px = sp.x, py = sp.y;
      sp.x += sp.vx * dt;
      sp.y += sp.vy * dt;
      sp.vx *= 0.94;
      sp.vy *= 0.94;
      ctx.strokeStyle = rgba(c1, (1 - age) * 0.9);
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(sp.x, sp.y);
      ctx.stroke();
    }

    ctx.globalCompositeOperation = 'source-over';

    if (pts.length > 1 || zaps.length || sparks.length || tipLive) raf = requestAnimationFrame(frame);
  };

  const wake = () => {
    if (raf || !alive || document.hidden) return;
    last = performance.now() / 1000;
    raf = requestAnimationFrame(frame);
  };

  const onMove = e => {
    if (!target.has) { smooth.x = e.clientX; smooth.y = e.clientY; pts.length = 0; }
    target.x = e.clientX;
    target.y = e.clientY;
    target.has = true;
    const nowS = performance.now() / 1000;
    lastMove = nowS;
    if (o.follow <= 0) {
      // use every coalesced pointer sample (often 120 to 1000 per second) for a smoother curve
      const evs = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
      for (const ev of evs.length ? evs : [e]) {
        const t = ev.timeStamp / 1000;
        const lp = pts[pts.length - 1];
        if (lp && Math.abs(ev.clientX - lp.x) < 0.3 && Math.abs(ev.clientY - lp.y) < 0.3) continue;
        pts.push({ x: ev.clientX, y: ev.clientY, t: Math.abs(t - nowS) < 1 ? t : nowS });
      }
    }
    wake();
  };
  const onPointerMove = e => { if (e.pointerType !== 'touch') onMove(e); };
  const onDown = e => {
    if (e.pointerType === 'touch') return; // touch is handled by the touch listeners below
    onMove(e);
    if (o.discharge) burst(e.clientX, e.clientY);
  };
  // Touch: touch events keep firing while the page scrolls, so scrolling still works
  const touchPoint = (e, t) => ({ clientX: t.clientX, clientY: t.clientY, timeStamp: e.timeStamp });
  const onTouchStart = e => {
    const t = e.touches[0];
    if (!t) return;
    target.has = false; // start a fresh path at the new finger position
    onMove(touchPoint(e, t));
    if (o.discharge) burst(t.clientX, t.clientY);
  };
  const onTouchMove = e => {
    const t = e.touches[0];
    if (t) onMove(touchPoint(e, t));
  };
  const onLeave = () => { target.has = false; };
  const onVis = () => { if (!document.hidden) wake(); };

  window.addEventListener('pointermove', onPointerMove, { passive: true });
  window.addEventListener('pointerdown', onDown, { passive: true });
  window.addEventListener('touchstart', onTouchStart, { passive: true });
  window.addEventListener('touchmove', onTouchMove, { passive: true });
  window.addEventListener('touchend', onLeave, { passive: true });
  window.addEventListener('touchcancel', onLeave, { passive: true });
  document.addEventListener('mouseleave', onLeave);
  window.addEventListener('blur', onLeave);
  window.addEventListener('resize', resize);
  document.addEventListener('visibilitychange', onVis);
  resize();

  return {
    burst,
    destroy() {
      alive = false;
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerdown', onDown);
      window.removeEventListener('touchstart', onTouchStart);
      window.removeEventListener('touchmove', onTouchMove);
      window.removeEventListener('touchend', onLeave);
      window.removeEventListener('touchcancel', onLeave);
      document.removeEventListener('mouseleave', onLeave);
      window.removeEventListener('blur', onLeave);
      window.removeEventListener('resize', resize);
      document.removeEventListener('visibilitychange', onVis);
      canvas.remove();
    }
  };
}