// Generic story player: turns plan.json (scenes from the ركن هادئ planner, timed to the voice) into cameras, actors,
// props, bubbles and effects. Every value is a pure function of the frame, so any frame can be rendered alone.
import { M, camFromKeys, idle, blinkAt, walk, q, clamp, lerp, lerp3 } from './motion.js';

export const PLAN = await (await fetch('plan.json' + (location.search || ''))).json();
export const FPS = PLAN.fps || 30, TOTAL = PLAN.total;
const SHOTS = PLAN.shots;
const rad = (d) => d * Math.PI / 180;
const rng = (seed) => { let s = (seed * 2654435761) >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };
const smooth = M.smooth;
const SPREAD = 3.6;           // stage width for planner x 0..1
const CM = 2.25, DU = CM / 1000;  // design unit -> metres
const ASPECT = (PLAN.w || 1080) / (PLAN.h || 1920);

// ---------- light presets ----------
const BASE = {
  day: { az: 140, el: 46, sky: '#c4d6f2', ground: '#8a8262', hemi: 1.15, sun: '#fff1dc', sunI: 2.5, fog: '#cadcf0', fogNear: 70, fogFar: 900,
    skyTop: '#3f80d4', skyHor: '#c3daf2', sat: 1.1, waterDeep: '#2c6c8c', waterShal: '#5aaec4', glint: '#effaff', vig: 0.2 },
  golden: { az: 8, el: 9, sky: '#9a90c8', ground: '#6a4c40', hemi: 1.0, sun: '#ffb46c', sunI: 2.9, fog: '#f0b88c', fogNear: 60, fogFar: 760,
    skyTop: '#6f6eb0', skyHor: '#ffc27e', sunDisc: '#fff0c8', sunSize: 0.0035, sat: 1.12, gain: '#fff2e2', waterDeep: '#3d5a86', waterShal: '#d99a6e', glint: '#ffe2a8', vig: 0.26, cloud: '#ffe2c8' },
  night: { az: 120, el: 38, sky: '#4a5a9a', ground: '#2a2a3a', hemi: 0.72, sun: '#a9c0ff', sunI: 1.05, fog: '#1d2748', fogNear: 40, fogFar: 520,
    skyTop: '#0b1430', skyHor: '#2a3a6a', sunDisc: '#f4f0dc', sunSize: 0.0018, stars: 1, sat: 1.0, gain: '#e8ecff', lift: '#06080f', waterDeep: '#122442', waterShal: '#2a4a7a', glint: '#c8d8ff', vig: 0.3, night: true },
  inday: { az: 70, el: 55, sky: '#f4e2c8', ground: '#8a6a4a', hemi: 1.45, sun: '#fff0d6', sunI: 1.5, fog: '#e8d6b8', fogNear: 80, fogFar: 400,
    skyTop: '#e8d6b8', skyHor: '#e8d6b8', sat: 1.08, vig: 0.22, lampsOn: false },
  innight: { az: 70, el: 50, sky: '#d29a5a', ground: '#3a2418', hemi: 1.0, sun: '#ffc27a', sunI: 1.1, fog: '#2a1a12', fogNear: 60, fogFar: 300,
    skyTop: '#2a1a12', skyHor: '#2a1a12', sat: 1.12, gain: '#fff0dc', vig: 0.32, night: true },
};
const HORIZON = {   // per-set colour tweaks for the outdoor light
  desert: { day: { skyHor: '#f2dcb4', fog: '#f0d8b0', ground: '#c09a62', skyTop: '#4a8ad8' } },
  town: { day: { skyHor: '#e8dcc0', fog: '#e8d8bc', ground: '#a08060' } },
  sea: { day: { skyHor: '#cfe6f6', fog: '#d4e8f4' } },
  green: {},
};
const lightOf = (shot) => {
  const set = shot.set, inside = set === 'room' || set === 'palace';
  let k = shot.time || 'day';
  if (inside) k = k === 'night' ? 'innight' : 'inday';
  const L = { ...BASE[k] };
  const h = HORIZON[{ desert: 'desert', street: 'town', market: 'town', house: 'town', sea: 'sea', garden: 'green' }[set]] || {};
  Object.assign(L, (h[k] || {}));
  if (set === 'palace' && k === 'inday') Object.assign(L, { sky: '#f8ead2', hemi: 1.5, sunI: 1.4 });
  return L;
};

// ---------- talking and mouth ----------
const MOUTH = PLAN.mouth || '';
const mouthAt = (f) => { const c = MOUTH.charCodeAt(f) - 48; return c >= 0 && c <= 9 ? c / 9 : 0; };
const talking = (shot, id, f) => (shot.speakers || []).some((s) => s.id === id && f >= s.a && f <= s.b);

// ---------- actors ----------
const CH = PLAN.chars || {};
const headY = (T, ch, sit) => (975 - T.headTop(ch.O.type, ch.seed || 3, sit)) * DU * (ch.scale || 1);
/** actor state at frame f, with the scene's changes applied */
const actorState = (shot, f) => {
  const list = (shot.actors || []).map((a) => ({ ...a }));
  const byId = Object.fromEntries(list.map((a) => [a.id, a]));
  for (const c of shot.changes || []) {
    if (c.f > f || !c.id || !byId[c.id]) continue;
    const a = byId[c.id];
    for (const [k, v] of Object.entries(c)) if (!['f', 'id', 'camera', 'focus', 'at'].includes(k)) a[k] = v;
  }
  return list;
};
const zSlot = (i, n) => (n <= 1 ? 0 : [0.25, -0.45, 0.55, -0.85, 0.05][i % 5]);
// Match the existing wide animal card (ground y=585) to the seated actor.
const saddle = (a, ph = 0) => {
  const camel = a.mount === 'camel', size = camel ? 1.55 : 1.50;
  const lift = (camel ? 379 : 320) * DU * size;
  return { size, y: lift - 0.18 * (a.scale || 1) + 0.035 * Math.sin(ph * 4 * Math.PI) };
};
const posOf = (shot, a, i, n, f) => {
  const span = shot.b - shot.a;
  let x = Array.isArray(a.x) ? a.x : [a.x ?? 0.5, a.x ?? 0.5];
  const m0 = shot.a + (a.move ? a.move[0] : 0) * span, m1 = shot.a + (a.move ? a.move[1] : 1) * span;
  const k = clamp((f - m0) / Math.max(1, m1 - m0));
  let X = (lerp(x[0], x[1], k) - 0.5) * SPREAD, Y = 0, alpha = 1, walking = x[0] !== x[1] && f > m0 && f < m1;
  // entrances and exits
  const ein = clamp((f - shot.a) / Math.max(8, span * 0.22)), eout = clamp((shot.b - f) / Math.max(8, span * 0.22));
  const leave = shot.directed ? clamp((shot.b - f) / Math.max(10, span * 0.38)) : eout;
  const fin = clamp((f - shot.a) / 8), fout = clamp((shot.b - f) / 8);
  if (a.enter === 'left' || a.enter === 'right') { const s = a.enter === 'left' ? -1 : 1; X = lerp(s * 4.2, X, M.easeOut(ein)); walking = walking || ein < 1; }
  if (a.exit === 'left' || a.exit === 'right') { const s = a.exit === 'left' ? -1 : 1; X = shot.directed ? lerp(s * 5.3, X, leave * (2 - leave)) : lerp(s * 4.2, X, M.easeOut(eout)); walking = walking || (leave < 1); }
  if (a.enter === 'fade') alpha *= fin; if (a.exit === 'fade') alpha *= fout;
  if (a.enter === 'top') Y = 4 * (1 - M.back(ein));
  const dir = Math.sign(x[1] - x[0]) || (a.enter === 'left' ? 1 : a.enter === 'right' ? -1 : a.exit === 'left' ? -1 : a.exit === 'right' ? 1 : 0);
  return { X, Y, Z: zSlot(i, n), alpha, walking, dir };
};

// ---------- cameras ----------
const camCache = {};
const vt = (fov) => Math.tan(rad(fov / 2));
const ht = (fov) => vt(fov) * ASPECT;
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const len = (v) => Math.hypot(v[0], v[1], v[2]);
const fromAz = (c, d, az, y) => [c[0] + d * Math.sin(rad(az)), y, c[2] + d * Math.cos(rad(az))];
/** keys for one framing from frame a to b; prev = camera at a for a glide in (same place) */
const framing = (shot, mode, focus, a, b, r, first, T) => {
  const acts = actorState(shot, a).filter((x) => !x.hide);
  const P = acts.map((x, i) => ({ id: x.id, ...posOf(shot, x, i, acts.length, a), ch: CH[x.id] || { O: { type: 'man' } }, sit: !!x.mount || x.pose === 'sit', seatY: x.mount ? saddle(x).y : x.pose === 'sit' ? (x.seatY || 0) : 0 }));
  const P1 = acts.map((x, i) => ({ id: x.id, ...posOf(shot, x, i, acts.length, b) }));
  const xs = [...P.map((p) => p.X), ...P1.map((p) => p.X)].filter((x) => Math.abs(x) < 3.5);
  const cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0, spread = xs.length ? Math.max(...xs) - Math.min(...xs) : 0;
  const F = P.find((p) => p.id === focus) || P[0];
  const dur = b - a;
  const glide = (k0, k1, ease = 'smooth', g = Math.min(dur, Math.max(24, dur * 0.7))) => [{ f: a, ...k0 }, { f: a + g, ...k1, ease }, ...(g < dur ? [{ f: b, ...k1 }] : [])];
  const rider = acts.some((x) => x.mount);
  const moving = acts.some((x) => Array.isArray(x.x) || ['left', 'right'].includes(x.exit) || ['left', 'right'].includes(x.enter));
  const falling = (shot.changes || []).some((x) => x.pose === 'lie');
  if (shot.directed && (moving || rider || falling) && mode !== 'close') {
    // Keep departures visible. Tracking only follows the in-frame path, never an off-screen exit.
    const bounds = [];
    const anchor = (v) => (v - 0.5) * SPREAD;
    for (const x of acts) {
      const xs = Array.isArray(x.x) ? x.x : [x.x ?? 0.5];
      const pad = x.mount ? 1.46 : falling ? 1.25 : 0.76;
      for (const u of xs) bounds.push(anchor(u) - pad, anchor(u) + pad);
    }
    const low = Math.min(...bounds), high = Math.max(...bounds), center = (low + high) / 2;
    const track = mode === 'pan' && acts.length === 1 && Array.isArray(acts[0].x);
    const path = track ? acts[0].x : null;
    const half = track ? (rider ? 1.78 : 1.44) : Math.max(1.6, (high - low) * 0.53);
    const y = rider ? 1.42 : falling ? 0.95 : 1.14;
    const fov = 42, d = half / ht(fov) + 0.5;
    const key = (x, offset) => ({pos: [x + offset, y + 0.45, d], look: [x, y, 0], fov});
    const keys = track ? [{f:a, ...key(anchor(path[0]), -0.15)}, {f:b, ...key(anchor(path[1]), 0.15)}]
                       : glide(key(center, -0.45), key(center, 0.45), 'smooth', dur);
    return { keys, dof: { focus: d, cinf: 1 }, focus: [center,y,0], mode: 'wide' };
  }
  if (mode === 'close' && F) {
    const hy = (F.Y || 0) + headY(T, F.ch, F.sit) + (F.sit ? (F.seatY || 0) : 0);
    const head = [F.X, hy, F.Z];
    const az = (r() - 0.5) * 34, d = 2.35 * (F.ch.scale || 1), fov = 36;
    const look = [head[0], hy - 0.2 * (F.ch.scale || 1), head[2]];
    const k0 = { pos: fromAz(head, d * 1.16, az - 6, hy + 0.02), look, fov }, k1 = { pos: fromAz(head, d, az, hy - 0.02), look, fov: fov - 2 };
    return { keys: glide(k0, k1, 'smooth', dur), dof: { focus: d, cinf: 13 }, focus: head, mode };
  }
  if (mode === 'two' && P.length >= 2) {
    const o = P.filter((p) => p !== F).sort((p, q2) => Math.abs(p.X - F.X) - Math.abs(q2.X - F.X))[0];
    const m = [(F.X + o.X) / 2, 1.25, (F.Z + o.Z) / 2], sep = Math.abs(F.X - o.X);
    const fov = 40, hw = sep / 2 + 0.75, d = Math.max(2.6, hw / ht(fov));
    const az = (F.X < o.X ? -1 : 1) * (14 + r() * 12);
    const k0 = { pos: fromAz(m, d * 1.08, az - 5, 1.55), look: m, fov }, k1 = { pos: fromAz(m, d, az + 3, 1.5), look: [m[0], 1.22, m[2]], fov: fov - 1.5 };
    return { keys: glide(k0, k1, 'smooth', dur), dof: { focus: d, cinf: 9 }, focus: m, mode };
  }
  // wide / pan / establishing
  const fov = 44, hw = Math.max(1.4, spread / 2 + 0.95), d = Math.max(5.2, hw / ht(fov));
  const c = [cx, 1.05, 0], camH = 1.6 + r() * 1.0, az = (r() - 0.5) * 30;
  const S2 = PLAN.sets?.[shot.set] || {};
  const inside = shot.set === 'room' || shot.set === 'palace';
  if (first) {   // the hook: a crane down from high over the place onto the people (under the ceiling indoors)
    const k0 = inside ? { pos: fromAz(c, d * 1.45, az - 10, 3.2), look: [c[0], 1.6, c[2] - 3], fov: 50 } : { pos: fromAz(c, d * 2.3, az - 12, 7.5), look: [c[0], 2.2, c[2] - 4], fov: 50 };
    const k1 = { pos: fromAz(c, d, az, camH), look: c, fov };
    return { keys: glide(k0, k1, 'smooth', Math.min(dur, 60)), dof: { focus: d, cinf: 0 }, focus: c, mode: 'wide' };
  }
  if (mode === 'pan') {
    const span = Math.max(2.4, spread + 1.6), dir = r() < 0.5 ? -1 : 1;
    const k0 = { pos: [cx - dir * span / 2, camH, d * 0.85], look: [cx - dir * span / 2 + dir * 0.6, 1.1, 0], fov }, k1 = { pos: [cx + dir * span / 2, camH, d * 0.85], look: [cx + dir * span / 2 + dir * 0.6, 1.1, 0], fov };
    return { keys: [{ f: a, ...k0 }, { f: b, ...k1, ease: 'smooth' }], dof: { focus: d * 0.85, cinf: 3 }, focus: c, mode };
  }
  const move = Math.floor(r() * 4);
  let k0, k1;
  if (move === 0) { k0 = { pos: fromAz(c, d * 1.14, az, camH + 0.1), look: c, fov }; k1 = { pos: fromAz(c, d * 0.98, az, camH), look: c, fov: fov - 1 }; }            // push in
  else if (move === 1) { k0 = { pos: fromAz(c, d * 1.05, az, camH + (inside ? 1.0 : 2.2)), look: [c[0], 0.9, c[2]], fov }; k1 = { pos: fromAz(c, d, az, camH), look: c, fov }; }       // crane down
  else if (move === 2) { k0 = { pos: fromAz(c, d, az - 12, camH), look: c, fov }; k1 = { pos: fromAz(c, d, az + 6, camH + 0.2), look: c, fov: fov - 1 }; }           // arc
  else { k0 = { pos: fromAz([c[0] - 0.9, c[1], c[2]], d, az, camH), look: [c[0] - 0.4, c[1], c[2]], fov }; k1 = { pos: fromAz([c[0] + 0.4, c[1], c[2]], d, az, camH), look: c, fov }; } // truck
  return { keys: glide(k0, k1, 'smooth', dur), dof: { focus: d, cinf: S2.interior ? 2 : 0 }, focus: c, mode };
};
const shotCams = (si, T) => {
  if (camCache[si]) return camCache[si];
  const shot = SHOTS[si], r = rng(si * 7919 + 13);
  // cuts inside the scene ("changes" with a camera)
  const cuts = [{ f: shot.a, mode: shot.cam || 'wide', focus: shot.focus }];
  for (const c of shot.changes || []) if (c.camera) cuts.push({ f: Math.max(shot.a, Math.min(shot.b - 6, c.f)), mode: c.camera, focus: c.focus || shot.focus });
  cuts.sort((x, y) => x.f - y.f);
  const segs = cuts.map((c, i) => ({ a: c.f, b: i + 1 < cuts.length ? cuts[i + 1].f - 1 : shot.b, ...framing(shot, c.mode, c.focus, c.f, i + 1 < cuts.length ? cuts[i + 1].f - 1 : shot.b, r, si === 0 && i === 0, T) }));
  // same place as the last shot: glide from its last framing instead of a hard cut (continuous camera)
  if (si > 0 && SHOTS[si - 1].set === shot.set && !shot.cut) {
    const prev = shotCams(si - 1, T), last = prev[prev.length - 1], end = camFromKeys(last.keys, last.b);
    const s0 = segs[0], g = Math.min(18, Math.floor((s0.b - s0.a) * 0.4));
    if (g >= 10) {
      const target = camFromKeys(s0.keys, s0.a + g);
      s0.keys = [{ f: s0.a, pos: end.pos, look: end.look, fov: end.fov }, { f: s0.a + g, pos: target.pos, look: target.look, fov: target.fov, ease: 'smooth' }, ...s0.keys.filter((k) => k.f > s0.a + g)];
      s0.glideIn = g;
    }
  }
  return (camCache[si] = segs);
};
const kicksOf = (shot) => {
  const out = [];
  for (const e of shot.fx || []) if (e.type === 'shake') for (let f = e.a; f < Math.min(e.b, e.a + 24); f += 7) out.push({ f, a: 0.05 });
  for (const e of shot.fx || []) if (e.type === 'fight') for (let f = e.a; f < e.b; f += 9) out.push({ f, a: 0.025 });
  return out;
};

// ---------- cards ----------
const actorCard = (T, ch, o, pos, extra = {}) => {
  const O = ch.O;
  const key = 'p' + (ch.seed || 0) + JSON.stringify(O).length + JSON.stringify(o);
  return { key, draw: (p) => T.arabFront(p, O, o), x: pos[0], y: pos[1], z: pos[2], s: ch.scale || 1, ...extra };
};
const lightCard = (T, f, pos, s = 1) => { const t = q((f / 30) % 6.283, 1); return { key: 'light' + t, draw: (p) => T.lightFigure(p, t), x: pos[0], y: pos[1], z: pos[2], s, add: true, blob: false, shadow: false, order: 6 }; };
const bubbleCard = (T, kind, o, pos, s = 0.62) => ({ kind: 'sq', key: 'b' + kind + JSON.stringify(o), draw: (p) => T.bubble(p, kind, o), x: pos[0], y: pos[1], z: pos[2], s, blob: false, shadow: false, order: 8 });
const ANIMALS = ['camel', 'horse', 'cow', 'sheep', 'goat', 'dog', 'cat'];

export const frameState = (f, T) => {
  let si = SHOTS.findIndex((s) => f >= s.a && f <= s.b); if (si < 0) si = f < SHOTS[0].a ? 0 : SHOTS.length - 1;
  const shot = SHOTS[si], L = lightOf(shot), segs = shotCams(si, T);
  const seg = segs.find((s) => f >= s.a && f <= s.b) || segs[segs.length - 1];
  const C = camFromKeys(seg.keys, f, { creep: 0.0012, kicks: kicksOf(shot) });
  const cards = [], tint = shot.time === 'golden' ? '#ffe2c8' : shot.time === 'night' ? (shot.set === 'room' || shot.set === 'palace' ? '#ffe6c8' : '#c8d2f0') : '#ffffff';
  const acts = actorState(shot, f).filter((a) => !a.hide);
  const hiddenByFight = new Set();
  for (const e of shot.fx || []) if (e.type === 'fight' && f >= e.a && f <= e.b) (e.ids || []).forEach((i) => hiddenByFight.add(i));
  // camera right vector on the ground, to turn faces toward each other on screen
  const cr = [C.look[2] - C.pos[2], 0, -(C.look[0] - C.pos[0])]; const crl = Math.hypot(cr[0], cr[2]) || 1; const scr = (X, Z) => -(X * cr[0] + Z * cr[2]) / crl;
  const placed = acts.map((a, i) => ({ a, ...posOf(shot, a, i, acts.length, f) }));
  placed.forEach(({ a, X, Y, Z, alpha, walking, dir }, i) => {
    const ch = CH[a.id] || { O: { type: 'man' }, seed: 3 };
    if (hiddenByFight.has(a.id)) return;
    if (ch.light) { cards.push(lightCard(T, f, [X, Y, Z], ch.scale || 1)); return; }
    const seed = ch.seed || 3, id = idle(f, seed + i);
    const talk = talking(shot, a.id, f);
    let facing = a.facing === 'left' ? -1 : a.facing === 'right' ? 1 : 0;
    if (!facing) { const others = placed.filter((p) => p.a !== a); if (others.length) { const sx = scr(X, Z), o = others.sort((p, q2) => Math.abs(p.X - X) - Math.abs(q2.X - X))[0]; facing = Math.sign(scr(o.X, o.Z) - sx) || 1; } }
    if (walking && dir) facing = Math.sign(scr(X + dir, Z) - scr(X, Z)) || facing;
    let arms = T.ARMS[a.arms] || T.ARMS.rest; if (talk && (a.arms || 'rest') === 'rest') arms = T.ARMS.talk;
    const run = a.pose === 'run', sit = a.pose === 'sit' || !!a.mount, lie = a.pose === 'lie' && !a.mount;
    const st = walking || run ? walk(f, shot.a, run ? 2.4 : 1.1, 0.8) : null;
    const mo = talk ? q(mouthAt(f) > 0.55 ? 0.8 : mouthAt(f) > 0.18 ? 0.4 : 0, 1) : 0;
    let expr = a.expr || 'normal'; if (lie && expr === 'normal') expr = 'sleepy';
    const o = { expr, blink: lie ? 1 : blinkAt(f, seed + i), look: q(facing * 0.5, 1), facing, seed, L: arms[0], R: arms[1], mode: sit ? 'sit' : 'stand',
      tilt: q(id.tilt + (run ? 8 * (dir || 1) : 0) + (talk ? 1.5 * Math.sin(f * 0.21) : 0), 1), headTilt: q(id.headTilt + (talk ? 2.5 * Math.sin(f * 0.37) : 0), 1),
      bob: q(id.bob + (talk ? 0.008 * Math.abs(Math.sin(f * 0.5)) : 0), 3), step: st ? q(st.phase, 2) : 0, talk: mo, wv: q((f * 0.22) % 6.283, 1) };
    const O = a.extras ? { ...ch.O, extras: [...(ch.O.extras || []), ...a.extras] } : ch.O;
    let y = Y, roll = 0, z = Z, x = X;
    if (a.mount) {
      const ph = walking ? q(walk(f, shot.a, run ? 3.4 : 1.75, 0.95).phase, 2) : 0;
      const seat = saddle(a, ph);
      const flip = dir ? dir < 0 : a.facing === 'left';
      // Reuse the original animal drawing, gait and colours. Both cards share one path.
      cards.push({ kind:'wide', key:'mount:' + a.mount + ':' + seed + ':' + ph,
        draw: (p) => T.animal(p, a.mount, {seed, ph, eat:0}),
        x:X, y:Y, z:Z - 0.06, s:seat.size, flip, tint, alpha });
      x += (flip ? 1 : -1) * (a.mount === 'camel' ? 0.11 : 0.04);
      y += seat.y;
      o.step = 0;
      o.facing = flip ? -1 : 1;
      o.tilt += (flip ? -1 : 1) * (run ? 5 : 0);
    } else if (sit) y += a.seatY || 0;
    if (lie) {
      const side = X > 0 ? 1 : -1;
      const fall = shot.directed && shot.changes.find((c) => c.id === a.id && c.pose === 'lie');
      const t = fall ? clamp((f - fall.f) / 12) : 1;
      const k = t * t * (1.5 - 0.5 * t);
      roll = side * Math.PI / 2 * k;
      y = (shot.directed ? 0.39 : 0.32) * k;
      if (shot.directed) x += side * 0.85 * k;
    }
    const s = (ch.scale || 1) * (a.scale || 1);
    cards.push(actorCard(T, { ...ch, O, scale: s }, o, [x, y, z], { tint, alpha, roll, blob: !a.mount }));
    // a crowd of look-alikes behind (courtiers, guards, people)
    const CROWD = ['#8c6a4a', '#5d7a8a', '#7a5a7a', '#6a7a4a', '#9a7a5a', '#4a5a7a'];
    for (let k = 0; k < Math.min(4, a.copies || 0); k++) {
      const HEADC = ['#f1ece0', '#2f2a36', '#8c2430', '#2f6f4a', '#d9c9a6', '#3f5f8a'];
      const Ok = { ...O, extras: (O.extras || []).filter((e) => e !== 'crown' && e !== 'mask'), top: CROWD[(seed + k) % CROWD.length], bottom: O.bottom ? '#3b3f52' : undefined,
        head_color: O.head === 'ghutra' ? (k % 2 ? '#ffffff' : '#d63c3c') : HEADC[(seed + k * 3) % HEADC.length] };
      const cs = seed + 17 * (k + 1), side = k % 2 ? 1 : -1, ox = side * (0.7 + 0.55 * Math.floor(k / 2)), oz = -1.1 - 0.5 * Math.floor(k / 2);
      const co = { ...o, expr: ['happy', 'surprised', 'scared', 'sad', 'sparkle'].includes(o.expr) ? o.expr : 'normal', seed: cs, talk: 0, blink: blinkAt(f, cs), facing: -side * 0, L: 'hang', R: 'hang', tilt: q(idle(f, cs).tilt, 1), headTilt: q(idle(f, cs).headTilt, 1), bob: q(idle(f, cs).bob, 3) };
      cards.push(actorCard(T, { ...ch, O: Ok, seed: cs, scale: s * 0.97 }, co, [X + ox, Math.max(0, y - (a.seatY || 0)), z + oz], { tint, alpha }));
    }
  });
  // bubbles over heads
  for (const b of shot.bubbles || []) {
    if (f < b.a || f > b.b) continue;
    const pl = placed.find((p) => p.a.id === b.on); if (!pl) continue;
    const ch = CH[b.on] || { O: { type: 'man' } };
    const hy = headY(T, ch, pl.a.pose === 'sit' || !!pl.a.mount) + (pl.a.mount ? saddle(pl.a).y : pl.a.seatY || 0);
    const side = pl.X > 0.8 ? -1 : 1, pop = M.back(clamp((f - b.a) / 6));
    const t = q(((f - b.a) / 30) % 1, 2);
    const s = (b.kind === 'speech' ? 0.78 : b.kind === 'thought' ? 0.72 : 0.5) * pop;
    if (s < 0.05) continue;
    cards.push(bubbleCard(T, b.kind, { text: b.text || '', icon: b.icon || 'idea', t: ['hearts', 'dizzy', 'sweat', 'question', 'exclaim'].includes(b.kind) ? t : 0, side: -side },
      [pl.X + side * 0.42, hy + 0.32, pl.Z + 0.1], s));
  }
  // animals and floating icons from the props list
  for (const p of shot.props || []) {
    if (f < p.a || f > p.b) continue;
    const X = (p.x - 0.5) * SPREAD;
    if (ANIMALS.includes(p.type) || p.type === 'flock') {
      const n = p.type === 'flock' ? 5 : 1, kind = p.type === 'flock' ? 'sheep' : p.type;
      for (let k = 0; k < n; k++) {
        const r = rng(k * 31 + Math.round(p.x * 100)), ox = n > 1 ? (r() - 0.5) * 3.2 : 0, oz = n > 1 ? -r() * 2.2 : 0;
        const flip = (X + ox) > 0.3, eat = q(Math.max(0, Math.sin(f * 0.03 + k * 1.7)) * 0.8, 1);
        cards.push({ kind: 'wide', key: 'an' + kind + k + eat, draw: (pp) => T.animal(pp, kind, { seed: k + (p.seed || 0), eat }), x: X + ox, y: 0, z: -1.3 + oz, s: (T.ANIMAL_SCALE[kind] || 0.6) * (p.s || 1), flip, tint });
      }
    } else if (p.type === 'birds') {
      for (let k = 0; k < 4; k++) { const t = (f - p.a) / 30; cards.push({ kind: 'wide', key: 'bird' + k + q((t * 3 + k * 0.3) % 1, 1), draw: (pp) => T.animal(pp, 'bird', { seed: k, ph: (t * 3 + k * 0.3) % 1 }), x: -4 + ((t * 1.4 + k * 1.3) % 9), y: 3.2 + k * 0.4 + 0.2 * Math.sin(t * 2 + k), z: -3 - k, s: 0.45, blob: false, shadow: false }); }
    } else if (p.type === 'heart' || p.type === 'star') {
      const y = p.y != null ? (1 - p.y) * 2.4 : 1.9;
      cards.push(bubbleCard(T, p.type === 'heart' ? 'hearts' : 'stars', { t: q(((f - p.a) / 30) % 1, 2) }, [X, y + 0.08 * Math.sin(f * 0.1), 0.4], 0.6));
    }
  }
  // effects
  let flash = 0, rain = 0;
  for (const e of shot.fx || []) {
    if (e.type === 'flash' && f >= e.a && f < e.a + 7) flash = Math.max(flash, 0.85 * (1 - (f - e.a) / 7));
    if (e.type === 'rain' && f >= e.a && f <= e.b) rain = Math.min(1, (f - e.a) / 10, (e.b - f) / 10 + 0.0001) || 1;
    if (e.type === 'fight' && f >= e.a && f <= e.b) {
      const X = ((e.x ?? 0.5) - 0.5) * SPREAD, k = q(((f - e.a) / 18) % 1, 2);
      cards.push({ key: 'fight' + k, draw: (p) => { T.fxDust(p, 0.35 + 0.25 * Math.sin(k * 6.28), '#f2e6cf'); p.g.save(); p.g.translate(90, 260); T.fxStars(p, k); p.g.restore(); }, x: X + 0.1 * Math.sin(f), y: 0.1, z: 0.2, s: 1.1, blob: false, shadow: false, order: 5, tint });
    }
  }
  // the first frames of a new place get a short white flash when the plan asks for a jump in time
  if (shot.flashIn && f - shot.a < 6) flash = Math.max(flash, 0.7 * (1 - (f - shot.a) / 6));
  const dof = { ...seg.dof };
  if (shot.directed) dof.cinf = Math.min(4, dof.cinf);
  if (seg.mode === 'close' || seg.mode === 'two') dof.focus = len(sub(C.pos, seg.focus));
  if (seg.glideIn && f < seg.a + seg.glideIn) dof.cinf *= smooth((f - seg.a) / seg.glideIn);
  return { set: shot.set, shot, shotIndex: si, light: L, cam: C, cards, dof, flash, rain, dream: shot.dream ? 1 : 0,
    shadowExt: seg.mode === 'close' ? 8 : seg.mode === 'two' ? 10 : 16 };
};
