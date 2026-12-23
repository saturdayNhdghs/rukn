// ستايل «استوديو 3D»: the story acted by the studio's own characters in its places, with its objects, like a small film.
// plan.json (from engine/studioep.py): { w, h, fps, total, cast: {id: {spec, light}}, places: {key: placeSpec}, objects: {type: objectSpec},
//   shots: [{a, b, set, place, time, dream, cam, focus, actors, changes, props, props3d, bubbles, fx, speakers}], mouth: "0123…" }
// Everything is a pure function of the frame number, so many workers can draw different frames at the same time.
// Life: moves blend into each other, bodies turn smoothly, heads look at whoever talks, eyes blink at natural moments,
// listeners nod, and the light (warm key, coloured bounce from the walls, depth of field) follows the place and the mood.
import * as S from './studio3d.js';
const THREE = S.THREE;
const rad = (d) => d * Math.PI / 180, clamp = (x, a, b) => Math.max(a, Math.min(b, x)), lerp = (a, b, t) => a + (b - a) * t;
const ease = (t) => t * t * (3 - 2 * t), SPREAD = 2.3;   // a vertical frame: people stand closer together
const hash = (s) => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return (h >>> 0) / 4294967296; };

// planner expressions -> our faces, and the body language that goes with them (standing, talking)
const EMO = {
  normal: ['neutral', 'idle', 'talk'], happy: ['happy', 'idle', 'talk'], sad: ['sad', 'sadstand', 'talk'], angry: ['angry', 'crossarms', 'angry'],
  scared: ['scared', 'scared', 'scared'], surprised: ['surprised', 'idle', 'talk'], sparkle: ['excited', 'idle', 'talk'], love: ['love', 'idle', 'talk'],
  sleepy: ['sleepy', 'yawn', 'talk'], dizzy: ['dizzy', 'look', 'talk'], hurt: ['cry', 'cry', 'talk'],
};
// the planner's arm words (from the 2D engine) -> natural moves; null = let the feeling and the talking decide
const armMove = (A) => { const a = A.arms, e = A.expr;
  if (a === 'raise') return ['happy', 'sparkle'].includes(e) ? 'cheer' : e === 'angry' ? 'angry' : null;
  if (a === 'cheeks') return e === 'scared' ? 'scared' : e === 'hurt' || e === 'sad' ? 'cry' : 'facepalm';
  return { point: 'point', angry: 'angry', think: 'think', cross: 'crossarms', wave: 'wave', sneak: 'sneak', surrender: 'scared', hips: 'hips', scratch: 'scratch', give: 'point' }[a] || null; };
// the warm edge light changes with the mood
const MOOD_RIM = { angry: ['#ff7a4a', 0.12], love: ['#ff8fb8', 0.1], sad: ['#9fb8ff', 0.04], scared: ['#a6b4ff', 0.06], sparkle: ['#ffd36a', 0.1] };

let P, stg, renderer, scene, camera, look, overlay;
const actors = {}, places = {}, sets = {}, objCache = {}, live = [];

// ---------------- simple sets for places the studio does not have ----------------
const GRAD = (() => { const d = new Uint8Array([95, 95, 95, 255, 175, 175, 175, 255, 255, 255, 255, 255]); const t = new THREE.DataTexture(d, 3, 1); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t; })();
const mat = (c) => new THREE.MeshToonMaterial({ color: c, gradientMap: GRAD });
function makeSet(bg) {
  const g = new THREE.Group(), box = (w, h, d, c, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(c)); m.position.set(x, y, z); m.receiveShadow = m.castShadow = true; g.add(m); return m; };
  const floorC = { desert: '#e2c38e', sea: '#ecd7a6', garden: '#7fb35a', street: '#8d8f96', market: '#cdb48a', palace: '#e9dcc4', house: '#c9a67a', room: '#b98d62' }[bg] || '#c9a67a';
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(30, 20), mat(floorC)); fl.rotation.x = -Math.PI / 2; fl.position.z = -4; fl.receiveShadow = true; g.add(fl);
  const r = (i) => hash(bg + i);
  if (bg === 'room' || bg === 'house' || bg === 'palace') {
    const wall = bg === 'palace' ? '#f1e6cf' : bg === 'house' ? '#e8d6b8' : '#efe3cf';
    box(14, 4.6, 0.2, wall, 0, 2.3, -3.2); box(0.2, 4.6, 8, wall, -5.5, 2.3, 0.6); box(0.2, 4.6, 8, wall, 5.5, 2.3, 0.6);
    box(14, 0.25, 0.25, bg === 'palace' ? '#c9a227' : '#8a5a35', 0, 0.12, -3.05);
    box(1.6, 1.4, 0.06, '#9fd3f5', -2.4, 2.4, -3.08); box(1.75, 0.12, 0.1, '#8a5a35', -2.4, 1.66, -3.04); box(1.6, 1.4, 0.06, '#9fd3f5', 2.4, 2.4, -3.08);
    const rug = new THREE.Mesh(new THREE.PlaneGeometry(5, 3), mat(bg === 'palace' ? '#8e2b2b' : '#a0432b')); rug.rotation.x = -Math.PI / 2; rug.position.set(0, 0.01, -0.4); rug.receiveShadow = true; g.add(rug);
    if (bg === 'palace') for (const x of [-4.2, -1.4, 1.4, 4.2]) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.26, 4.4, 20), mat('#f6ecd6')); c.position.set(x, 2.2, -2.8); c.castShadow = true; g.add(c); }
  } else if (bg === 'street' || bg === 'market') {
    for (let i = 0; i < 7; i++) { const w = 1.6 + r(i) * 1.4, h = 2.4 + r(i + 9) * 3.5, x = -9 + i * 3; box(w, h, 2, ['#e8c8a0', '#d9b48a', '#c9a07a', '#e6d3b3', '#bfa58a'][i % 5], x, h / 2, -5 - r(i + 3) * 1.5);
      box(0.7, 1.1, 0.05, '#5a3a28', x, 0.55, -3.98 - r(i + 3) * 1.5); if (bg === 'market') { const aw = box(w * 0.95, 0.06, 1.1, ['#c0392b', '#2f6f7a', '#e67e22', '#1f6f46'][i % 4], x, 2.1, -3.5 - r(i + 3) * 1.5); aw.rotation.x = rad(14); } }
  } else if (bg === 'desert') {
    for (let i = 0; i < 6; i++) { const d = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 12), mat(i % 2 ? '#d9b57c' : '#e8c890')); d.scale.set(4 + r(i) * 4, 0.9 + r(i + 4) * 1.2, 2.5); d.position.set(-12 + i * 5, -0.2, -8 - r(i + 7) * 5); g.add(d); }
  } else if (bg === 'sea') {
    const w = new THREE.Mesh(new THREE.PlaneGeometry(60, 30), new THREE.MeshToonMaterial({ color: '#3d8fc4', gradientMap: GRAD })); w.rotation.x = -Math.PI / 2; w.position.set(0, 0.02, -19); g.add(w);
  } else if (bg === 'garden') {
    for (let i = 0; i < 6; i++) { const t = new THREE.Mesh(new THREE.SphereGeometry(0.9 + r(i) * 0.6, 18, 12), mat(i % 2 ? '#3f8a3a' : '#5aa04a')); t.position.set(-8 + i * 3.2, 2 + r(i + 2), -4.5 - r(i + 5) * 2); g.add(t);
      const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.16, 2, 10), mat('#7a5534')); tr.position.set(t.position.x, 1, t.position.z); g.add(tr); }
  }
  S.addInk(g, 0.012);
  return g;
}

// ---------------- the light figure (prophets, messengers, angels and companions are never drawn as people) ----------------
function lightFigure() {
  const g = new THREE.Group();
  const glow = (r, h, o) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 1.1, h, 32, 1, true), new THREE.MeshBasicMaterial({ color: '#fff6d8', transparent: true, opacity: o, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide })); m.position.y = h / 2; g.add(m); };
  glow(0.22, 1.85, 0.9); glow(0.34, 1.95, 0.35); glow(0.55, 2.05, 0.15);
  const pl = new THREE.PointLight('#fff1c4', 6, 4); pl.position.y = 1.2; g.add(pl);
  return { root: g, light: true, height: 1.9, pose() {}, setFace() {} };
}

// ---------------- bubbles over heads (speech with Arabic text, ?, !, hearts, dizzy, sweat, thought) ----------------
const bubbleTex = {};
function bubble(kind, text) {
  const key = kind + '|' + (text || '');
  if (bubbleTex[key]) return bubbleTex[key];
  const c = document.createElement('canvas'); c.width = 512; c.height = 320; const g = c.getContext('2d'); g.lineJoin = g.lineCap = 'round';
  const ink = '#1b1320';
  if (kind === 'speech' || kind === 'thought') {
    g.fillStyle = '#fff'; g.strokeStyle = ink; g.lineWidth = 10;
    g.beginPath(); g.roundRect(20, 20, 472, 210, 90); g.fill(); g.stroke();
    if (kind === 'speech') { g.beginPath(); g.moveTo(200, 222); g.lineTo(170, 300); g.lineTo(270, 224); g.fill(); g.stroke(); g.fillRect(190, 214, 90, 16); }
    else for (const [x, y, r] of [[190, 262, 22], [160, 298, 13]]) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.stroke(); }
    g.fillStyle = ink; g.textAlign = 'center'; g.textBaseline = 'middle'; g.direction = 'rtl';
    let size = 92; const t = (text || (kind === 'thought' ? '…' : '')).trim();
    do { g.font = `${size}px Lalezar, sans-serif`; size -= 6; } while (g.measureText(t).width > 420 && size > 36);
    g.fillText(t, 256, 128);
  } else {
    g.font = '220px Lalezar, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineWidth = 14; g.strokeStyle = ink;
    const sym = { question: '؟', exclaim: '!', dizzy: '✶', sweat: '' }[kind];
    if (kind === 'hearts') { for (const [x, y, s] of [[180, 170, 1], [330, 120, 0.7]]) { g.fillStyle = '#e8364a'; g.beginPath(); for (let i = 0; i <= 40; i++) { const a = i / 40 * Math.PI * 2; g.lineTo(x + 16 * Math.sin(a) ** 3 * 5 * s, y - (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) * 5 * s); } g.fill(); g.stroke(); } }
    else if (kind === 'sweat') { g.fillStyle = '#7cc3f5'; g.beginPath(); g.moveTo(256, 40); g.quadraticCurveTo(350, 200, 256, 260); g.quadraticCurveTo(162, 200, 256, 40); g.fill(); g.stroke(); }
    else { g.fillStyle = kind === 'exclaim' ? '#f2c21b' : kind === 'dizzy' ? '#f2c21b' : '#ffffff'; g.strokeText(sym, 256, 170); g.fillText(sym, 256, 170); }
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return (bubbleTex[key] = t);
}
const bubbleSprites = [];
function showBubble(i, kind, text, pos, scale, alpha) {
  let sp = bubbleSprites[i];
  if (!sp) { sp = new THREE.Sprite(new THREE.SpriteMaterial({ transparent: true, depthTest: false })); sp.renderOrder = 10; overlay.add(sp); bubbleSprites[i] = sp; }
  sp.material.map = bubble(kind, text); sp.material.opacity = alpha; sp.material.needsUpdate = true;
  sp.scale.set(scale * 1.6, scale, 1); sp.position.copy(pos); sp.visible = true;
}

// ---------------- building everything once ----------------
async function build() {
  P = await (await fetch('plan.json')).json();
  try { const f = new FontFace('Lalezar', 'url(Lalezar-Regular.ttf)'); await f.load(); document.fonts.add(f); } catch (e) { }
  const cv = document.getElementById('c'); cv.width = P.w; cv.height = P.h;
  stg = S.makeStage(cv, { keep: true, dpr: 1, noRing: true }); renderer = stg.renderer; scene = stg.scene; camera = stg.camera;
  stg.floor.visible = false; stg.ring.visible = false; stg.size(P.w, P.h); camera.fov = 40; camera.near = 0.05; camera.far = 160; camera.updateProjectionMatrix();
  Object.assign(stg.key.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, far: 60 }); stg.key.shadow.camera.updateProjectionMatrix();
  look = S.makeLook(renderer, P.w, P.h); overlay = new THREE.Scene();
  for (const [id, c] of Object.entries(P.cast)) {
    const a = c.light ? lightFigure() : S.buildCharacter(c.spec, { faceRes: 1024 });
    if (c.light) a.root.traverse((o) => o.layers.set(1));
    if (!c.light) S.addInk(a.root, 0.0045 * Math.max(0.8, (c.spec.body || {}).height / 1.25 || 1));
    a.root.visible = false; scene.add(a.root); actors[id] = a;
    if (a.rig) { a.hand = []; for (const n of ['wristL', 'wristR']) a.rig[n].traverse((o) => { if (o.userData.addon) a.hand.push(o); });
      a.hipY = a.rig.hips.position.y;
      const mk = (sp) => { const o = S.buildObject(sp); o.root.visible = false; o.root.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } }); scene.add(o.root); return o.root; };
      a.seat = mk({ builtin: 'chair', style: 'clay' }); a.cushion = mk({ kind: 'prop', style: 'clay', parts: [{ shape: 'rbox', size: [0.62, 0.11, 0.56], pos: [0, 0.055, 0], color: '#B23A3A', texture: 'sadu', round: 0.45 }] }); }
  }
  for (const [k, sp] of Object.entries(P.places || {})) { try { const p = await S.buildPlace(sp, { time: sp.time }); p.root.visible = false; scene.add(p.root); places[k] = p; } catch (e) { console.error('place', k, e); } }
  for (const shot of P.shots) if (!(shot.place && places[shot.place]) && !sets[shot.set]) { sets[shot.set] = makeSet(shot.set); sets[shot.set].visible = false; scene.add(sets[shot.set]); }
}

// one object (prop / animal) per shot entry, made once and reused
function objectFor(key, i) {
  const spec = P.objects && P.objects[key]; if (!spec) return null;
  const k = key + '#' + i; if (objCache[k]) return objCache[k];
  const o = S.buildObject(spec); if (spec.style !== 'clay') S.addInk(o.root, 0.005); o.root.traverse((m) => { if (m.isMesh) m.castShadow = true; }); o.root.visible = false; scene.add(o.root); return (objCache[k] = o);
}

const HELD = new Set(['crossarms', 'hips', 'behind', 'sadstand', 'holdup', 'phone', 'sneak', 'dance', 'cry', 'scared', 'think', 'eat', 'carry']);
const HAND = new Set(['scroll', 'paper', 'letter', 'note', 'phone', 'book', 'key', 'cup', 'coins']);
const flatOrSmall = (p) => HAND.has(p.type) || ['paper', 'phone', 'book', 'cup'].includes((P.objects && P.objects[p.type] || {}).builtin);
const handable = (p) => HAND.has(p.type) || ['paper', 'phone', 'book', 'cup'].includes((P.objects && P.objects[p.type] || {}).builtin);
// ---------------- where everybody is and what they do at frame f (pure, cheap: called for nearby frames too) ----------------
const speaking = (shot, id, f) => shot.speakers.some((z) => z.id === id && f >= z.a && f <= z.b);
function actorState(shot, A, f) { const st = { ...A, _actF: shot.a }; for (const c of shot.changes) if (c.f <= f && c.id === A.id) { Object.assign(st, c); if (c.act) st._actF = c.f; } return st; }
function camState(shot, f) { let cam = shot.cam, focus = shot.focus, since = shot.a; for (const c of shot.changes) if (c.f <= f && c.camera) { cam = c.camera; focus = c.focus || focus; since = c.f; } return { cam, focus, since }; }
const LCACHE = new Map();
function layout(shot, f) {
  f = clamp(f, shot.a, shot.b); const key = shot.a + ':' + f; if (LCACHE.has(key)) return LCACHE.get(key);
  const span = Math.max(1, shot.b - shot.a), u = (f - shot.a) / span, out = {}, acts = shot.actors.filter((A) => actors[A.id]);
  acts.forEach((A0, i) => {
    const A = actorState(shot, A0, f); if (A.hide) return;
    let x = A.x, walking = false;
    if (Array.isArray(A.x)) { const m = A.move || [0, 1], k = clamp((u - m[0]) / Math.max(0.01, m[1] - m[0]), 0, 1); x = lerp(A.x[0], A.x[1], ease(k)); walking = k > 0 && k < 1; }
    let X = (x - 0.5) * SPREAD, Z = acts.length <= 1 ? 0 : [0.2, -0.3, 0.45, -0.5, 0.0, -0.15][i % 6], alpha = 1, dir = Array.isArray(A.x) ? Math.sign(A.x[1] - A.x[0]) : 0;
    const fin = f - shot.a, fout = shot.b - f;
    if (A.enter && fin < 18) { const k = ease(fin / 18); if (A.enter === 'left') { X = lerp(-4.5, X, k); dir = 1; } else if (A.enter === 'right') { X = lerp(4.5, X, k); dir = -1; } else alpha = k; walking = walking || (A.enter !== 'fade' && k < 1); }
    if (A.exit && fout < 18) { const k = ease(1 - fout / 18); if (A.exit === 'left') { X = lerp(X, -4.5, k); dir = -1; } else if (A.exit === 'right') { X = lerp(X, 4.5, k); dir = 1; } else alpha = 1 - k; walking = walking || (A.exit !== 'fade' && k > 0); }
    const talk = speaking(shot, A.id, f), emo = EMO[A.expr] || EMO.normal, sit = (A.pose === 'sit' || A.pose === 'lie') && !walking;
    const floor = sit && (['cushion', 'floor', 'carpet', 'rug', 'ground', 'sand'].includes(A.seat) || (!A.seat && ['desert', 'sea'].includes(shot.set)));
    const am = armMove(A);
    let move = walking ? (A.pose === 'run' ? 'run' : A.arms === 'sneak' ? 'sneak' : 'walk') : floor ? (actors[A.id].robe ? 'kneel' : 'sitfloor') : sit ? (talk ? 'sittalk' : 'sit') : talk ? (am && !['crossarms', 'scared', 'cry'].includes(am) ? am : emo[2]) : (am || emo[1]);
    if (A.pose === 'run' && !walking) move = 'idle';
    // the director's act for this moment: a gesture lasts ~3 s, a held posture (arms crossed, hands on hips...) until the next act
    if (A.act && !walking && !floor && !['walk', 'run'].includes(A.act)) {   // walking comes from x moving, never on the spot
      const act = A.act, held = HELD.has(act), fresh = f - A._actF < 95;
      if (sit) move = act === 'talk' || act === 'sittalk' ? (talk ? 'sittalk' : 'sit') : act === 'holdup' || act === 'sitholdup' ? 'sitholdup' : act === 'eat' ? 'siteat' : move;
      else if (act === 'talk' || act === 'idle') move = talk ? (am && !['crossarms', 'scared', 'cry'].includes(am) ? am : emo[2]) : emo[1];
      else if (held || fresh) move = act;
    }
    out[A.id] = { A, X, Z, alpha, walking, dir, move, talk, sit, floor, i };
  });
  // small things in the air (a paper, a phone, a letter) are in somebody's hand: whoever the story names, else whoever stands closest
  [...shot.props3d, ...shot.props].forEach((p) => {
    if (f < p.a || f > p.b || !(p.hold || (HAND.has(p.type) && (p.y || 0) > 0.3 && (p.z === undefined || p.z > 0)))) return;
    if (p.hold && !out[p.hold]) return;   // its owner is not in the picture yet (hidden in the fridge...): nobody else takes it
    let id = p.hold && out[p.hold] ? p.hold : null;
    if (!id) { let best = 1e9; const px = p.x !== undefined && p.x <= 1.01 && p.z === undefined ? (p.x - 0.5) * SPREAD : p.x || 0;
      for (const k in out) { const d = Math.abs(out[k].X - px); if (!out[k].walking && !out[k].floor && d < best) { best = d; id = k; } } }
    const o = id && out[id]; if (!o || o.holds || o.walking) return;
    o.holds = p; const big = !flatOrSmall(p);
    if (!o.floor && (!o.talk || o.move === 'idle' || o.move === 'sit' || big)) o.move = big ? (o.sit ? 'sit' : 'carry') : o.sit ? 'sitholdup' : 'holdup';
  });
  // whoever reads or checks something takes the paper / phone / book that is in the scene
  for (const id in out) { const o = out[id]; if (o.holds || !['holdup', 'sitholdup', 'phone'].includes(o.move)) continue;
    const p = [...shot.props3d, ...shot.props].find((q) => f >= q.a && f <= q.b && handable(q) && !Object.values(out).some((z) => z.holds === q));
    if (p) o.holds = p; }
  if (LCACHE.size > 400) LCACHE.clear(); LCACHE.set(key, out); return out;
}
/** which way each body wants to face at frame f */
function facing(shot, f, L) {
  const out = {}, ids = Object.keys(L), spk = shot.speakers.filter((z) => f >= z.a && f <= z.b).map((z) => z.id);
  for (const id of ids) { const s = L[id], A = s.A;
    let yaw = A.facing === 'left' ? -35 : A.facing === 'right' ? 35 : 0;
    if (s.walking && s.dir) yaw = s.dir * 80;
    else if (A.to && L[A.to] && A.to !== id) { const dx = L[A.to].X - s.X, dz = L[A.to].Z - s.Z; yaw = clamp(Math.atan2(dx, Math.max(0.25, dz + 0.6)) * 180 / Math.PI, -75, 75); }   // faces / points at that one
    else { const other = spk.find((z) => z !== id && L[z]);
      if (other) yaw = L[other].X > s.X ? 36 : -36;
      else if (!A.facing && ids.length > 1) { const mx = ids.filter((z) => z !== id).reduce((a, z) => a + L[z].X, 0) / (ids.length - 1); yaw = mx > s.X ? 22 : -22; }
      if (s.talk && ids.length > 1) yaw *= 0.6; }   // a speaker opens up a little towards the camera
    out[id] = yaw; }
  return out;
}

// ---------------- one frame ----------------
window.renderFrame = (f) => {
  for (const o of live) o.visible = false; live.length = 0;
  for (const s of bubbleSprites) if (s) s.visible = false;
  const shot = P.shots.find((s) => f >= s.a && f <= s.b) || P.shots[P.shots.length - 1];
  const span = Math.max(1, shot.b - shot.a), T = f / P.fps;
  // the place and its light
  const pl = shot.place && places[shot.place];
  const world = pl ? pl.root : sets[shot.set]; if (world) { world.visible = true; live.push(world); }
  const night = shot.time === 'night', env = pl && pl.env;
  if (env) S.applyEnv(stg, env);
  else { const sky = night ? '#14203f' : { desert: '#f2c58a', sea: '#9fd3f5', garden: '#a9dcf5', street: '#b9d6ea' }[shot.set] || '#f3e6d2';
    scene.background = new THREE.Color(sky); scene.fog = new THREE.Fog(scene.background, 14, 40);
    stg.hemi.intensity = night ? 0.55 : 1.25; stg.key.intensity = night ? 0.9 : 2.6; stg.key.color.set(night ? '#a9b8ff' : '#ffdfae'); stg.key.position.set(night ? -6 : 8, 14, 8); stg.rim.intensity = night ? 1.6 : 1.1; }
  // the actors: position, a smooth turn of the body, moves that melt into each other
  const L = layout(shot, f), Y = {};
  { let wsum = 0; for (let k = 0; k < 10; k++) { const fk = Math.max(shot.a, f - k), w = 10 - k, Fk = facing(shot, fk, layout(shot, fk)); wsum += w; for (const id in L) Y[id] = (Y[id] || 0) + (Fk[id] ?? 0) * w; } for (const id in Y) Y[id] /= wsum; }
  const spkNow = shot.speakers.find((z) => f >= z.a && f <= z.b);
  for (const id of Object.keys(L)) {
    const s = L[id], A = s.A, a = actors[id]; if (!a) continue;
    a.root.visible = s.alpha > 0.02; live.push(a.root);
    a.root.position.set(s.X, 0, s.Z); a.root.scale.setScalar((A.scale || 1) * (s.alpha < 1 ? 0.85 + 0.15 * s.alpha : 1));
    a.root.rotation.y = rad(Y[id]);
    if (a.seat && s.sit && !s.floor) { const k2 = (a.hipY * 0.55 - 0.03) / 0.48, yy = rad(Y[id]); a.seat.scale.setScalar(k2); a.seat.position.set(s.X - Math.sin(yy) * 0.06 * k2, 0, s.Z - Math.cos(yy) * 0.06 * k2); a.seat.rotation.y = yy; a.seat.visible = true; live.push(a.seat); }
    if (a.cushion && s.floor) { a.cushion.position.set(s.X, 0, s.Z - 0.03); a.cushion.rotation.y = rad(Y[id]); a.cushion.scale.setScalar(Math.max(0.7, a.hipY / 0.5)); a.cushion.visible = true; live.push(a.cushion); }
    const tP = T + hash(id) * 10;
    if (a.rig) {
      let prev = null, w = 1;   // a new move fades in over 9 frames
      for (let k = 1; k <= 9; k++) { const fk = f - k; if (fk < shot.a) break; const Lk = layout(shot, fk)[id]; if (Lk && Lk.move !== s.move) { prev = Lk.move; w = ease(k / 9); break; } }
      if (prev) a.poseMix([[prev, tP, 1 - w], [s.move, tP, w]]); else a.pose(s.move, tP);
      // the head finds whoever is talking; a listener nods now and then
      if (spkNow && spkNow.id !== id && L[spkNow.id] && !s.walking) {
        const want = clamp((L[spkNow.id].X > s.X ? 40 : -40) - Y[id], -38, 38) * 0.55, nod = Math.max(0, Math.sin(tP * 2.6)) ** 6 * 6;
        a.rig.head.rotation.y += rad(want); a.rig.head.rotation.x += rad(nod);
      }
      if (a.hand && a.hand.length) {   // a cane or a cup shows only while that hand hangs down (never poking through people)
        a.root.updateMatrixWorld(true); const q = new THREE.Quaternion(), dn = new THREE.Vector3();
        for (const n of ['wristL', 'wristR']) { a.rig[n].getWorldQuaternion(q); dn.set(0, -1, 0).applyQuaternion(q); const ok = dn.y < -0.8; a.rig[n].traverse((o) => { if (o.userData.addon) o.visible = ok; }); }
      }
    } else a.pose(s.move, tP);
    const ex = A.extras || [], emo = EMO[A.expr] || EMO.normal;
    const face = ex.includes('tear') ? 'cry' : ex.includes('sweat') ? 'shy' : emo[0];
    const md = P.mouth.charCodeAt(f) - 48, mouth = s.talk ? clamp(md / 9 * (A.expr === 'angry' ? 1.35 : 1), 0, 1) : 0;   // shouting opens wider
    // natural blinks, plus one when the head turns a lot
    let blink = S.blinkAt(T + hash(id) * 37, hash(id));
    const turn = Math.abs((facing(shot, f, L)[id] ?? 0) - (facing(shot, Math.max(shot.a, f - 4), layout(shot, f - 4))[id] ?? 0));
    if (turn > 30) blink = Math.max(blink, 0.6);
    a.setFace(face, mouth, blink, [Math.sin(rad(Y[id])) * 0.6, 0], !!s.talk);
  }
  // a pet or a small character on somebody's shoulder (the director's "on")
  for (const id of Object.keys(L)) { const A = L[id].A, a = actors[id], t = A.on && actors[A.on];
    if (!a || !t || !t.rig || !L[A.on] || L[id].walking) continue;
    t.root.updateMatrixWorld(true); const sh = t.rig.shoulderL.getWorldPosition(new THREE.Vector3()), k = 0.42;
    a.root.scale.setScalar(k); a.root.rotation.y = t.root.rotation.y;
    a.root.position.set(sh.x, sh.y - (a.hipY * 0.55) * k + 0.03, sh.z - 0.02);
    if (a.rig) a.pose('sit', T + 3);
  }
  // objects and animals
  const heldBy = {};
  [...shot.props3d, ...shot.props].forEach((p, i) => {
    if (f < p.a || f > p.b) return; const o = objectFor(p.type, i); if (!o) return;
    o.root.visible = true; live.push(o.root);
    const hid = Object.keys(L).find((id) => L[id].holds === p), ha = hid && actors[hid]; o.root.userData.holder = hid || (p.near && L[p.near] ? null : null);
    if (hid) (heldBy[hid] = heldBy[hid] || []).push(o.root);
    if (p.hold && !L[p.hold]) { o.root.visible = false; return; }   // shows up with its owner
    if (ha && ha.rig) {   // in the hand, facing whoever holds it
      ha.root.updateMatrixWorld(true); const hk = ha.hipY / 0.5, w = ha.rig.wristR.getWorldPosition(new THREE.Vector3());
      if (!flatOrSmall(p)) {   // a cake, a box: between both hands, a little up
        if (!o.root.userData.sz) { o.root.scale.setScalar(1); o.root.rotation.set(0, 0, 0); o.root.position.set(0, 0, 0); o.root.updateMatrixWorld(true); const b = new THREE.Box3().setFromObject(o.root); o.root.userData.sz = Math.max(0.05, b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z); }
        const w2 = ha.rig.wristL.getWorldPosition(new THREE.Vector3()), mid = w.clone().add(w2).multiplyScalar(0.5);
        o.root.scale.setScalar(Math.min(1, 0.42 / o.root.userData.sz) * hk); o.root.rotation.set(0, rad(Y[hid] || 0), 0);
        o.root.position.set(mid.x, mid.y - 0.02 * hk, mid.z); return;
      }
      if (!o.root.userData.sz) { o.root.scale.setScalar(1); o.root.rotation.set(0, 0, 0); o.root.position.set(0, 0, 0); o.root.updateMatrixWorld(true); const b = new THREE.Box3().setFromObject(o.root); o.root.userData.sz = Math.max(0.05, b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z); }
      const flat = ['scroll', 'paper', 'letter', 'note'].includes(p.type) || (P.objects[p.type] || {}).builtin === 'paper';
      o.root.scale.setScalar(Math.min(1, 0.24 / o.root.userData.sz) * hk);
      o.root.rotation.set(flat ? -1.2 : 0, rad(Y[hid] || 0), 0, 'YXZ'); o.root.position.set(w.x, w.y - (flat ? 0.03 : 0.06) * hk, w.z + 0.02);
      return;
    }
    let x = p.x !== undefined && p.x <= 1.01 && p.z === undefined ? (p.x - 0.5) * SPREAD : p.x || 0, z = p.z !== undefined ? p.z : -0.9 - (i % 3) * 0.5;
    if (p.near && L[p.near]) { const n = L[p.near]; x = n.X + (n.X > 0 ? -0.6 : 0.6); z = n.Z - 0.15; }   // the mirror stands by the one in front of it
    o.root.position.set(x, p.y && p.z !== undefined ? p.y : 0, z);
    o.root.rotation.y = rad(-15 + (i % 3) * 15); o.root.scale.setScalar(p.s || 1);
  });
  // camera: framing by shot type, moved by the emotion of the moment (low angle for anger, high for fear, push-in for love)
  const { cam, focus, since } = camState(shot, f);
  const ids = Object.keys(L).filter((id) => actors[id] && actors[id].root.visible);
  const fa = actors[focus] && L[focus] ? focus : ids[0], As = fa && L[fa] ? L[fa].A : null;
  const emoNow = As ? As.expr || 'normal' : 'normal';
  const k = ease(clamp((f - since) / Math.max(1, shot.b - since), 0, 1));
  const xs = ids.map((id) => actors[id].root.position.x);
  let cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0; const wide = xs.length ? Math.max(...xs) - Math.min(...xs) : 0;
  if (wide > 2.6 && fa && actors[fa]) cx = clamp(actors[fa].root.position.x, Math.min(...xs) + 1.3, Math.max(...xs) - 1.3);   // a crowd wider than the frame: stay with the one it is about
  const tall = Math.max(1.2, ...ids.map((id) => actors[id].height || 1.6));
  const vf = rad(camera.fov) / 2, hf = Math.atan(Math.tan(vf) * camera.aspect);
  let tgt = new THREE.Vector3(cx, tall * 0.48, 0), dist = Math.max((Math.min(wide, 2.6) / 2 + 0.55) / Math.tan(hf), (tall * 1.25) / 2 / Math.tan(vf)) + 0.6, yawC = rad(lerp(-6, 6, hash(shot.a)) + lerp(-3, 3, k)), pitch = rad(6), aper = 5;
  if ((cam === 'close' || cam === 'two') && fa && actors[fa] && actors[fa].rig) {
    const ch = actors[fa], hp = ch.rig.head.getWorldPosition(new THREE.Vector3()), r = ch.headR || 0.17;
    if (cam === 'close') { tgt.copy(hp).add(new THREE.Vector3(0, -r * 0.9, 0)); dist = (r * 7.5) / 2 / Math.tan(vf) * (1 - 0.1 * k) + r; yawC = ch.root.rotation.y * 0.45; aper = 13; }
    else { const other = ids.find((z) => z !== fa); const op = other ? actors[other].root.position : ch.root.position;
      tgt.set((hp.x + op.x) / 2, hp.y - r * 2.2, 0); dist = Math.max((Math.abs(hp.x - op.x) / 2 + 0.45) / Math.tan(hf), (r * 12) / 2 / Math.tan(vf)) * (1 - 0.06 * k); yawC = rad(hp.x < op.x ? -12 : 12); aper = 9; }
  } else if (cam === 'pan') {
    const kp = ease(clamp((f - since) / (3.5 * P.fps), 0, 1)), fx0 = fa && actors[fa] ? actors[fa].root.position.x : cx;
    tgt.x = lerp(fx0 - 0.35, fx0 + 0.15, kp); yawC = rad(lerp(-10, 6, kp));
    dist = Math.max((tall * 1.25) / 2 / Math.tan(vf), (1.4 / 2 + 0.4) / Math.tan(hf)) + 0.4; }
  else dist *= 1 - 0.07 * k;   // slow dolly in on every wide shot
  if (emoNow === 'angry') pitch = rad(-4); else if (emoNow === 'scared' || emoNow === 'sad') pitch = rad(16); else if (emoNow === 'love') dist *= 1 - 0.05 * k;
  let shake = 0;
  for (const e of shot.fx) if (f >= e.a && f <= e.b && (e.type === 'shake' || e.type === 'fight')) shake = 0.03;
  if (emoNow === 'scared') shake = Math.max(shake, 0.008);
  if (speaking(shot, fa, f) && emoNow === 'angry') shake = Math.max(shake, 0.012);
  stg.target.copy(tgt); stg.dist = dist; stg.yaw = yawC; stg.pitch = pitch; stg.place();
  if (shake) { camera.position.x += Math.sin(f * 2.1) * shake; camera.position.y += Math.cos(f * 2.9) * shake; }
  if ((cam === 'close' || cam === 'two') && fa && actors[fa]) {
    const cp = camera.position.clone(), subj = actors[fa].rig ? actors[fa].rig.head.getWorldPosition(new THREE.Vector3()) : tgt.clone();
    const keep = new Set([fa]); if (cam === 'two') { const other = ids.find((z) => z !== fa); if (other) keep.add(other); }
    for (const id of ids) {
      if (keep.has(id)) continue; const a = actors[id]; if (!a.root.visible) continue;
      const p = a.root.position.clone(); p.y = (a.height || 1.5) * 0.6 * a.root.scale.y;
      const d = subj.clone().sub(cp), t = p.clone().sub(cp).dot(d) / d.lengthSq();
      if (t <= 0 || t >= 0.97) continue;   // behind the camera, or behind the subject
      const near = cp.clone().add(d.multiplyScalar(t)).distanceTo(p);
      if (near < 0.42 * a.root.scale.x + 0.12) { a.root.visible = false; if (a.seat) a.seat.visible = false; if (a.cushion) a.cushion.visible = false; for (const r of heldBy[id] || []) r.visible = false;
        for (const id2 of ids) if (L[id2].A.on === id) actors[id2].root.visible = false; }
    }
  }
  // bubbles (drawn sharp over the film look)
  shot.bubbles.forEach((bb, i) => {
    if (f < bb.a || f > bb.b || !actors[bb.on] || !actors[bb.on].root.visible) return;
    const ch = actors[bb.on], hp = ch.rig ? ch.rig.head.getWorldPosition(new THREE.Vector3()) : ch.root.position.clone().add(new THREE.Vector3(0, 1.9, 0));
    const r = ch.headR || 0.2, grow = ease(clamp((f - bb.a) / 6, 0, 1)), fade = clamp((bb.b - f) / 6, 0, 1);
    showBubble(i, bb.kind, bb.text, hp.clone().add(new THREE.Vector3(r * 1.6, r * 2.8, 0.1)), (bb.kind === 'speech' || bb.kind === 'thought' ? r * 4.2 : r * 2.6) * (0.6 + 0.4 * grow), fade);
  });
  // light on the characters: warm edge (coloured by the mood), bounce in the colour of the walls
  const rim = (env && env.charRim) || (night ? ['#8fb0ff', 0.4] : ['#ffc98a', 0.32]), mr = MOOD_RIM[emoNow];
  S.LOOK.rimColor.value.set(rim[0]); if (mr) S.LOOK.rimColor.value.lerp(new THREE.Color(mr[0]), 0.55); S.LOOK.rimK.value = rim[1] + (mr ? mr[1] : 0);
  const bo = (env && env.charBounce) || ['#ffffff', 0]; S.LOOK.bounceColor.value.set(bo[0]); S.LOOK.bounceK.value = bo[1];
  // grade: warm by day and for love, cold at night, colourless when sad, flashes and dreams; depth of field on the subject
  const focusD = fa && actors[fa] ? camera.position.distanceTo(actors[fa].rig ? actors[fa].rig.head.getWorldPosition(new THREE.Vector3()) : actors[fa].root.position) : dist;
  let flash = 0; for (const e of shot.fx) if (e.type === 'flash' && f >= e.a && f <= e.a + 8) flash = 1 - (f - e.a) / 8;
  if (f - shot.a < 3 && shot.flashIn) flash = Math.max(flash, 1 - (f - shot.a) / 3);
  const warm0 = env ? env.warm : night ? -0.9 : 0.5;
  look.set({ seed: f * 0.37, warm: emoNow === 'love' ? warm0 + 0.8 : emoNow === 'sad' ? warm0 - 0.8 : warm0, sat: emoNow === 'sad' ? 0.74 : emoNow === 'angry' ? 1.18 : 1.1,
    con: emoNow === 'angry' || emoNow === 'scared' ? 1.12 : 1.04, vig: emoNow === 'scared' || emoNow === 'sad' || night ? 0.55 : 0.3, dream: shot.dream ? 0.7 : 0, dark: night && !pl ? 0.08 : 0,
    expo: env ? env.exposure : 1, flash, focus: focusD, aper: aper * P.w / 1080 });
  look.render(scene, camera, overlay);
};

build().then(() => { window.renderFrame(0); window.ready = true; }).catch((e) => { window.err = String(e && e.stack || e); });
