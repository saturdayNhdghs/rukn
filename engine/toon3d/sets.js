// The worlds of ركن هادئ: eight sets that match the planner's backgrounds. All built from primitives with painted
// textures and toon materials, so the ink pass outlines them. The stage is at the origin: actors stand along x in
// [-1.8, 1.8], z in [-0.9, 0.9]; the camera usually sits on +z looking toward -z.
import * as THREE from './lib/three.module.js';
import * as P from './paint.js';

export function buildSets(K) {
  const { add, tbox, box, toon, texM, M, scene } = K;
  const R = (s) => P.rng(s);
  const lamps = [];      // emissive lamp glass: brighter at night
  const glows = [];      // lamp halo sprites (night only)
  const windows = [];    // window panes: dark by day, warm at night
  const swayers = [];    // things that move a little every frame (palm fronds, cloth, water, boats)

  // ---------- shared materials ----------
  const mat = {
    sand: texM(P.sand(21), 30, 30), sandHill: toon({ color: '#e4c08a' }), sandFar: toon({ color: '#e9cc9c' }),
    adobe: [texM(P.adobe(22, 34, 74), 1, 1), texM(P.adobe(31, 28, 66), 1, 1), texM(P.adobe(41, 40, 80), 1, 1), texM(P.adobe(51, 22, 62), 1, 1), texM(P.adobe(61, 44, 86), 1, 1)],
    trim: toon({ color: '#c9ab7c' }), beam: texM(P.beam(2, [28, 38, 30]), 1, 1), wood: toon({ color: '#7a5434' }), woodDark: toon({ color: '#4f3422' }),
    door: [texM(P.doorTex(27, [28, 45, 34]), 1, 1), texM(P.doorTex(37, [200, 30, 34]), 1, 1), texM(P.doorTex(47, [150, 25, 30]), 1, 1)],
    shutter: toon({ color: '#3f6a6f' }), windowDark: new THREE.MeshBasicMaterial({ color: '#2a2230' }),
    stone: texM(P.stone(4, 32, 18, 62), 1, 1), rock: toon({ color: '#b98a5e' }), rockFar: toon({ color: '#c79a6c' }),
    palmBark: texM(P.palmBark(26), 1, 3), frond: toon({ color: '#5f8f3a', side: THREE.DoubleSide }), frondDark: toon({ color: '#4c7a30', side: THREE.DoubleSide }),
    dates: toon({ color: '#c8742c' }),
    tentBlack: texM(P.stripesTex(['#2e2624', '#4a3a32', '#2e2624', '#e8dcc0'], 3, 10), 2, 1), tentRed: texM(P.stripesTex(['#9c2a2a', '#e3c79a'], 5, 8), 2, 1),
    awn: [texM(P.stripesTex(['#b8322f', '#f1e2c0'], 6, 8), 1, 1), texM(P.stripesTex(['#2f6f7a', '#f1e2c0'], 7, 8), 1, 1), texM(P.stripesTex(['#d9a441', '#7a3a2a'], 8, 8), 1, 1), texM(P.stripesTex(['#3f7a3a', '#f1e2c0'], 9, 6), 1, 1)],
    kilim: [0, 1, 2].map((i) => texM(P.kilim(29 + i), 1, 1)),
    carpet: texM(P.carpet(23), 1, 1), carpet2: texM(P.carpet(33, '#1f4a6a', '#8c2430', '#e3b23c'), 1, 1),
    tiles: texM(P.tiles(24), 1, 1), tilesRoom: texM(P.tiles(34, '#e8d9bd', '#9c3a2a', '#4a3a2a'), 1, 1),
    plaster: texM(P.plaster(8, 38), 1, 1), plasterWarm: texM(P.plaster(18, 30), 1, 1), marble: texM(P.marble(10), 1, 1), marbleTop: toon({ color: '#ece2cf' }),
    gold: toon({ color: '#e3b23c' }), red: toon({ color: '#a5232c' }), redDeep: toon({ color: '#7d1a22' }), green: toon({ color: '#2f6f4a' }),
    grass: texM(P.grass(6), 30, 30), dirt: texM(P.dirt(7), 8, 8), leaves: texM(P.leaves(28), 2, 2), leavesB: texM(P.leaves(38, [90, 38, 32]), 2, 2),
    cypress: toon({ color: '#3f6b36' }), hedge: texM(P.leaves(48, [105, 38, 30]), 3, 1), trunk: toon({ color: '#6a4a32' }),
    terracotta: toon({ color: '#c0643a' }), pot2: toon({ color: '#2f6f7a' }), brass: toon({ color: '#c99a3a' }), iron: toon({ color: '#3a3532' }),
    cushion: [texM(P.stripesTex(['#8c2430', '#e3b23c', '#8c2430'], 11, 6, false), 1, 1), texM(P.stripesTex(['#1f4a6a', '#f1e2c0'], 12, 6, false), 1, 1), texM(P.stripesTex(['#2f6f4a', '#e3b23c'], 13, 6, false), 1, 1)],
    fabric: toon({ color: '#f4efe2', side: THREE.DoubleSide }), curtain: toon({ color: '#9c2430', side: THREE.DoubleSide }),
    fruit: ['#e2453c', '#f0a030', '#9ac24a', '#f2d24a', '#7a3a6a'].map((c) => toon({ color: c })),
    hill: toon({ color: '#7aa64c' }), hillFar: toon({ color: '#86ad60' }), mount: toon({ color: '#8fa7b8' }), snow: toon({ color: '#f4f6fa' }),
    plank: texM(P.planks(1), 1, 1), hull: texM(P.planks(5), 1, 1), sail: toon({ color: '#f1e9d6', side: THREE.DoubleSide }), rope: toon({ color: '#b59a6a' }),
    flower: ['#e2404a', '#f2d24a', '#f6f1e6', '#c25a9a', '#f08a2c'].map((c) => toon({ color: c })),
  };
  mat.lampGlass = new THREE.MeshBasicMaterial({ color: '#ffd88a' });
  const halo = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(255,214,140,.85)'); gr.addColorStop(0.35, 'rgba(255,190,110,.35)'); gr.addColorStop(1, 'rgba(255,170,90,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; })();
  const lampHalo = new THREE.SpriteMaterial({ map: halo, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true });

  const grp = (parent, x = 0, y = 0, z = 0, ry = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); g.rotation.y = ry; parent.add(g); return g; };
  const noShadow = (m) => { m.castShadow = false; return m; };

  // ---------- builders ----------
  const lantern = (g, x, y, z, s = 1, hang = 0) => {
    const l = grp(g, x, y, z);
    if (hang) add(new THREE.CylinderGeometry(0.01, 0.01, hang, 4), mat.iron, 0, hang / 2 + 0.2 * s, 0, l);
    add(new THREE.ConeGeometry(0.14 * s, 0.14 * s, 6), mat.brass, 0, 0.2 * s, 0, l);
    const gl = add(new THREE.CylinderGeometry(0.1 * s, 0.08 * s, 0.24 * s, 6), mat.lampGlass, 0, 0.04 * s, 0, l); lamps.push(gl);
    add(new THREE.CylinderGeometry(0.11 * s, 0.11 * s, 0.03 * s, 6), mat.brass, 0, -0.09 * s, 0, l);
    const sp = new THREE.Sprite(lampHalo); sp.scale.setScalar(1.6 * s); sp.position.set(0, 0.04 * s, 0); sp.userData.ndSkip = true; l.add(sp); glows.push(sp);
    return l;
  };
  const windowAt = (g, x, y, z, w, h, shutters = true, rot = 0) => {
    const wg = grp(g, x, y, z, rot);
    const pane = add(box(w, h, 0.06), mat.windowDark, 0, 0, 0, wg, { cast: false }); windows.push(pane);
    add(tbox(w + 0.16, 0.1, 0.16, 1), mat.beam, 0, -h / 2 - 0.04, 0.04, wg); add(tbox(w + 0.16, 0.08, 0.12, 1), mat.beam, 0, h / 2 + 0.04, 0.03, wg);
    if (shutters) for (const s of [-1, 1]) { const sh = add(box(w / 2, h, 0.04), mat.shutter, s * (w * 0.75 + 0.02), 0, 0.08, wg); sh.rotation.y = s * 0.35; }
    return wg;
  };
  const mashrabiya = (g, x, y, z, w, h) => {
    const m = grp(g, x, y, z);
    add(tbox(w, h, 0.5, 1), mat.wood, 0, 0, 0.2, m);
    const lat = new THREE.MeshToonMaterial({ gradientMap: K.grad, map: P.tex((() => { const c = document.createElement('canvas'); c.width = c.height = 128; const q = c.getContext('2d'); q.fillStyle = '#6b4428'; q.fillRect(0, 0, 128, 128); q.fillStyle = '#2a1a12'; for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) { q.beginPath(); q.arc(8 + i * 16, 8 + j * 16, 4.5, 0, 7); q.fill(); } return c; })(), 2, 3) });
    add(box(w - 0.12, h - 0.2, 0.04), lat, 0, 0, 0.46, m, { cast: false });
    add(tbox(w + 0.14, 0.12, 0.62, 1), mat.woodDark, 0, h / 2 + 0.04, 0.2, m); add(tbox(w + 0.14, 0.12, 0.62, 1), mat.woodDark, 0, -h / 2 - 0.04, 0.2, m);
    return m;
  };
  /** flat-roofed mud house; front faces +z of its group */
  const mudHouse = (g, x, z, w, d, h, ry = 0, o = {}) => {
    const r = R(o.seed || (x * 13 + z * 7) | 0), hg = grp(g, x, 0, z, ry);
    const wall = mat.adobe[(o.seed || Math.abs(Math.round(x * 3 + z))) % mat.adobe.length];
    add(tbox(w, h, d, 2.6), wall, 0, h / 2, 0, hg);
    add(tbox(w + 0.12, 0.18, d + 0.12, 1.5), mat.trim, 0, h + 0.09, 0, hg);
    // crenellated or rounded parapet
    const n = Math.max(3, Math.round(w / 0.7));
    for (let i = 0; i < n; i++) if (i % 2 === 0 || o.solidTop) add(tbox(w / n, 0.34, 0.2, 1.2), wall, -w / 2 + (i + 0.5) * w / n, h + 0.35, d / 2 - 0.05, hg);
    // protruding roof beams
    for (let i = 0; i < Math.round(w / 0.8); i++) add(new THREE.CylinderGeometry(0.06, 0.06, 0.5, 6), mat.woodDark, -w / 2 + 0.4 + i * 0.8, h - 0.32, d / 2 + 0.2, hg).rotation.x = Math.PI / 2;
    // door with a wooden frame and a step
    const dx = o.doorX ?? (r() - 0.5) * (w - 1.6) * 0.6;
    const dm = mat.door[Math.floor(r() * mat.door.length)];
    add(box(1.0, 2.05, 0.08), dm, dx, 1.03, d / 2 + 0.02, hg, { cast: false });
    add(tbox(1.3, 0.16, 0.2, 1), mat.beam, dx, 2.14, d / 2 + 0.05, hg);
    for (const s of [-1, 1]) add(tbox(0.12, 2.1, 0.14, 1), mat.beam, dx + s * 0.58, 1.05, d / 2 + 0.04, hg);
    add(tbox(1.4, 0.14, 0.45, 1), mat.stone, dx, 0.07, d / 2 + 0.22, hg);
    // windows
    const wins = o.windows ?? (h > 4 ? 2 : 1);
    for (let i = 0; i < wins; i++) { const wx = (i % 2 ? -1 : 1) * (w * 0.28) * (wins > 1 ? 1 : 0) + (wins === 1 ? (dx > 0 ? -w * 0.25 : w * 0.25) : 0); windowAt(hg, wx, h > 4 && i >= 0 ? h * 0.66 : 1.6, d / 2 + 0.03, 0.62, 0.78, r() < 0.7); }
    if (o.mash) mashrabiya(hg, -dx * 0.6, h * 0.62, d / 2, 1.5, 1.2);
    if (o.lamp !== false && r() < 0.8) lantern(hg, dx + 0.85, 2.3, d / 2 + 0.2, 0.9);
    // little roof details
    if (r() < 0.5) add(tbox(0.8, 0.5, 0.8, 1), wall, w * 0.25, h + 0.25, -d * 0.2, hg);
    if (o.awning) { const a = add(new THREE.PlaneGeometry(o.awning, 1.3), mat.awn[Math.floor(r() * 4)], dx, 2.55, d / 2 + 0.6, hg); a.rotation.x = -1.05; a.material.side = THREE.DoubleSide; }
    return hg;
  };
  const palm = (g, x, z, h = 6, lean = 0.12, s = 1, seed = 1) => {
    const r = R(seed), pg = grp(g, x, 0, z, r() * 6.28);
    const seg = 7; let px = 0, py = 0;
    for (let i = 0; i < seg; i++) {
      const t0 = i / seg, t1 = (i + 1) / seg, x0 = lean * h * t0 * t0, x1 = lean * h * t1 * t1;
      const len = Math.hypot(x1 - x0, h / seg), c = add(new THREE.CylinderGeometry(0.17 * s * (1 - 0.3 * t1), 0.2 * s * (1 - 0.3 * t0), len * 1.02, 8), mat.palmBark, (x0 + x1) / 2, h * (t0 + t1) / 2, 0, pg);
      c.rotation.z = -Math.atan2(x1 - x0, h / seg); px = x1; py = h * t1;
    }
    const crown = grp(pg, px, py, 0);
    for (let i = 0; i < 11; i++) {
      const L = (2.4 + r() * 0.8) * s, geo = new THREE.BoxGeometry(0.62 * s, 0.03, L, 1, 1, 8);
      const pa = geo.attributes.position;
      for (let k = 0; k < pa.count; k++) { const zz = pa.getZ(k) + L / 2, t = zz / L; pa.setY(k, pa.getY(k) - 0.95 * s * t * t + 0.25 * s * t); pa.setX(k, pa.getX(k) * (1 - 0.75 * t) * (1 + 0.3 * Math.sin(t * 3.14))); }
      geo.translate(0, 0, L / 2); geo.computeVertexNormals();
      const f = add(geo, i % 2 ? mat.frond : mat.frondDark, 0, 0, 0, crown);
      f.rotation.order = 'YXZ'; f.rotation.y = (i / 11) * Math.PI * 2 + r() * 0.3; f.rotation.x = -0.25 - r() * 0.35;
      swayers.push({ o: f, k: 0.04, base: f.rotation.x, ph: r() * 6 });
    }
    for (let i = 0; i < 4; i++) { const a = r() * 6.28; add(new THREE.SphereGeometry(0.16 * s, 8, 6), mat.dates, Math.cos(a) * 0.2, -0.25, Math.sin(a) * 0.2, crown).scale.y = 1.4; }
    return pg;
  };
  const tree = (g, x, z, h = 4, s = 1, m = mat.leaves) => {
    const t = grp(g, x, 0, z);
    add(new THREE.CylinderGeometry(0.14 * s, 0.22 * s, h * 0.55, 7), mat.trunk, 0, h * 0.27, 0, t);
    for (const [dx, dy, dz, r] of [[0, 0.72, 0, 1.25], [0.6, 0.6, 0.2, 0.85], [-0.55, 0.62, -0.15, 0.9], [0.1, 0.95, -0.3, 0.8]]) add(new THREE.IcosahedronGeometry(r * s, 1), m, dx * s, h * dy, dz * s, t);
    return t;
  };
  const cypress = (g, x, z, h = 6) => { const t = grp(g, x, 0, z); add(new THREE.CylinderGeometry(0.12, 0.16, 1, 6), mat.trunk, 0, 0.5, 0, t); const c = add(new THREE.SphereGeometry(1, 10, 10), mat.cypress, 0, 0.9 + h / 2, 0, t); c.scale.set(0.8, h / 2, 0.8); return t; };
  const bush = (g, x, z, s = 1, m = mat.leaves) => { const b = add(new THREE.IcosahedronGeometry(0.7 * s, 1), m, x, 0.35 * s, z, g); b.scale.y = 0.75; return b; };
  const rock = (g, x, z, s = 1, m = mat.rock, seed = 1) => { const r = R(seed); const o = add(new THREE.DodecahedronGeometry(s, 0), m, x, s * 0.35, z, g); o.rotation.set(r() * 3, r() * 3, r() * 3); o.scale.set(1, 0.6 + r() * 0.4, 1 + r() * 0.3); return o; };
  const pot = (g, x, z, s = 1, m = mat.terracotta, y = 0) => {
    const pts = []; for (let i = 0; i <= 10; i++) { const t = i / 10; pts.push(new THREE.Vector2((0.18 + 0.2 * Math.sin(t * Math.PI * 0.95) - 0.06 * t) * s, t * 0.62 * s)); }
    pts.push(new THREE.Vector2(0.15 * s, 0.66 * s)); return add(new THREE.LatheGeometry(pts, 14), m, x, y, z, g);
  };
  const crate = (g, x, z, s = 1, fruitIdx = 0, y = 0) => {
    const c = grp(g, x, y, z); add(tbox(0.7 * s, 0.32 * s, 0.5 * s, 0.6), mat.plank, 0, 0.16 * s, 0, c);
    const r = R(fruitIdx * 11 + 3);
    for (let i = 0; i < 9; i++) add(new THREE.SphereGeometry(0.075 * s, 8, 6), mat.fruit[fruitIdx % mat.fruit.length], (i % 3 - 1) * 0.2 * s + (r() - 0.5) * 0.04, 0.34 * s + (r() * 0.04), (Math.floor(i / 3) - 1) * 0.13 * s, c);
    return c;
  };
  const tent = (g, x, z, w = 5, d = 3.4, h = 2.3, ry = 0, m = mat.tentBlack) => {
    const t = grp(g, x, 0, z, ry);
    const sh = new THREE.Shape(); sh.moveTo(-d / 2, 0.7); sh.lineTo(-d / 2 + 0.3, h); sh.lineTo(d / 2 - 0.3, h); sh.lineTo(d / 2, 0.7); sh.lineTo(d / 2 + 0.2, 0.6); sh.lineTo(d / 2 - 0.1, h + 0.12); sh.lineTo(-d / 2 + 0.1, h + 0.12); sh.lineTo(-d / 2 - 0.2, 0.6);
    const geo = new THREE.ExtrudeGeometry(sh, { depth: w, bevelEnabled: false }); geo.translate(0, 0, -w / 2);
    const roof = add(geo, m, 0, 0, 0, t); roof.rotation.y = Math.PI / 2;
    add(new THREE.PlaneGeometry(w, h - 0.1), m, 0, (h - 0.1) / 2, -d / 2 + 0.25, t).material.side = THREE.DoubleSide;
    for (const s of [-1, 0, 1]) add(new THREE.CylinderGeometry(0.05, 0.05, h + 0.2, 6), mat.wood, s * (w / 2 - 0.2), (h + 0.2) / 2, d / 2 - 0.3, t);
    add(new THREE.PlaneGeometry(w * 0.9, 1.0), mat.carpet, 0, 0.02, 0.2, t).rotation.x = -Math.PI / 2;
    for (let i = 0; i < 3; i++) add(tbox(1.0, 0.3, 0.45, 0.8), mat.cushion[i], -1.4 + i * 1.4, 0.15, -d / 2 + 0.65, t);
    return t;
  };
  const column = (g, x, z, h = 5, r = 0.32, m = mat.marble) => {
    const c = grp(g, x, 0, z);
    add(tbox(r * 2.8, 0.3, r * 2.8, 1), mat.marbleTop, 0, 0.15, 0, c);
    add(new THREE.CylinderGeometry(r, r * 1.1, h - 0.6, 16), m, 0, h / 2, 0, c);
    add(tbox(r * 2.8, 0.3, r * 2.8, 1), mat.gold, 0, h - 0.15, 0, c);
    return c;
  };
  const archWall = (g, x, z, w, h, archW, archH, thick = 0.5, m = mat.plaster, ry = 0) => {
    const sh = new THREE.Shape(); sh.moveTo(-w / 2, 0); sh.lineTo(w / 2, 0); sh.lineTo(w / 2, h); sh.lineTo(-w / 2, h); sh.lineTo(-w / 2, 0);
    const hole = new THREE.Path(); hole.moveTo(-archW / 2, 0); hole.lineTo(-archW / 2, archH - archW / 2); hole.absarc(0, archH - archW / 2, archW / 2, Math.PI, 0, true); hole.lineTo(archW / 2, 0); hole.lineTo(-archW / 2, 0);
    sh.holes.push(hole);
    const geo = new THREE.ExtrudeGeometry(sh, { depth: thick, bevelEnabled: false, curveSegments: 16 }); geo.translate(0, 0, -thick / 2);
    const uv = geo.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) / 2.5, uv.getY(i) / 2.5);
    const o = add(geo, m, x, 0, z, g); o.rotation.y = ry; return o;
  };
  const dome = (g, x, y, z, r, m = mat.trim) => { const d = add(new THREE.SphereGeometry(r, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), m, x, y, z, g); return d; };
  const minaret = (g, x, z, h = 18) => {
    const t = grp(g, x, 0, z), wall = mat.adobe[4];
    add(new THREE.CylinderGeometry(1.1, 1.3, h * 0.7, 8), wall, 0, h * 0.35, 0, t);
    add(new THREE.CylinderGeometry(1.5, 1.2, 0.5, 8), mat.trim, 0, h * 0.7, 0, t);
    add(new THREE.CylinderGeometry(0.8, 0.9, h * 0.2, 8), wall, 0, h * 0.8, 0, t);
    dome(t, 0, h * 0.9, 0, 0.85, mat.trim); add(new THREE.ConeGeometry(0.1, 1.0, 6), mat.gold, 0, h * 0.9 + 1.2, 0, t);
    return t;
  };
  const boat = (g, x, z, ry = 0, s = 1) => {
    const b = grp(g, x, 0, z, ry);
    const hull = add(new THREE.SphereGeometry(1, 28, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), mat.hull, 0, 0.55 * s, 0, b); hull.scale.set(4.2 * s, 1.1 * s, 1.35 * s);
    add(tbox(7.6 * s, 0.12, 2.3 * s, 1), mat.plank, 0, 0.56 * s, 0, b);
    add(tbox(0.2, 0.9 * s, 0.6 * s, 1), mat.woodDark, 3.9 * s, 0.9 * s, 0, b).rotation.z = -0.5;
    add(new THREE.CylinderGeometry(0.08 * s, 0.1 * s, 6 * s, 8), mat.wood, 0.4 * s, 3.4 * s, 0, b).rotation.z = 0.08;
    const sh = new THREE.Shape(); sh.moveTo(-2.6 * s, 1.0 * s); sh.quadraticCurveTo(0.6 * s, 0.6 * s, 3.4 * s, 6.4 * s); sh.lineTo(-2.6 * s, 1.0 * s);
    const sail = add(new THREE.ShapeGeometry(sh, 12), mat.sail, 0.2 * s, 0.6 * s, 0.05, b);
    add(new THREE.CylinderGeometry(0.05 * s, 0.05 * s, 7.3 * s, 6), mat.wood, 0.4 * s, 4.0 * s, 0.08, b).rotation.z = -1.0;
    swayers.push({ o: b, boat: true, base: b.position.y, ph: x });
    return b;
  };
  const hills = (g, n, d0, d1, ms = [mat.hill, mat.hillFar], seed = 3, y = -12) => { const r = R(seed); for (let i = 0; i < n; i++) { const a = -Math.PI * 0.95 + r() * Math.PI * 0.9, d = d0 + r() * (d1 - d0); const h = add(new THREE.SphereGeometry(40 + r() * 40, 20, 10), ms[i % ms.length], Math.cos(a) * d, y, Math.sin(a) * d, g, { cast: false }); h.scale.y = 0.4 + r() * 0.3; } };
  const mountains = (g, n, d0, d1, m = mat.mount, snow = true, seed = 4) => { const r = R(seed); for (let i = 0; i < n; i++) { const a = -Math.PI + r() * Math.PI, d = d0 + r() * (d1 - d0), hh = 110 + r() * 130, rr = 100 + r() * 80; const t = grp(g, Math.cos(a) * d, -5, Math.sin(a) * d); add(new THREE.ConeGeometry(rr, hh, 7), m, 0, hh / 2, 0, t, { cast: false }); if (snow) add(new THREE.ConeGeometry(rr * 0.3, hh * 0.3, 7), mat.snow, 0, hh * 0.86, 0, t, { cast: false }); } };
  const ground = (g, m, size = 600, y = 0) => { const o = add(new THREE.PlaneGeometry(size, size), m, 0, y, 0, g, { cast: false }); o.rotation.x = -Math.PI / 2; return o; };
  const rug = (g, x, z, w, d, m = mat.carpet, ry = 0) => { const o = add(new THREE.PlaneGeometry(w, d), m, x, 0.012, z, g, { cast: false }); o.rotation.x = -Math.PI / 2; o.rotation.z = ry; return o; };

  K.builders = { lantern, pot, palm, tree, bush, rock, crate, column, tent, boat, windowAt };
  K.prop3d = (parent, type, x, y, z, sc) => makeProp3d(K, mat, parent, type, x, y, z, sc);
  const sets = {};
  const mk = (name, fn, o = {}) => { const g = new THREE.Group(); g.visible = false; scene.add(g); fn(g); sets[name] = { group: g, outdoor: o.outdoor !== false, interior: !!o.interior, ...o }; };

  // ===== desert: dunes, bedouin tents, an oasis =====
  mk('desert', (g) => {
    ground(g, mat.sand, 900);
    const r = R(5);
    for (let i = 0; i < 18; i++) { const a = -Math.PI * 0.98 + r() * Math.PI * 1.96, d = 26 + r() * 90; if (Math.sin(a) > 0.2 && d < 60) continue; const h = add(new THREE.SphereGeometry(8 + r() * 14, 24, 12), i % 2 ? mat.sandHill : mat.sandFar, Math.cos(a) * d, -3.5, Math.sin(a) * d, g, { cast: false }); h.scale.set(1.6, 0.42 + r() * 0.2, 1); h.rotation.y = r() * 3; }
    for (let i = 0; i < 8; i++) { const a = -Math.PI * 0.8 + r() * Math.PI * 0.6, d = 240 + r() * 160; const m = grp(g, Math.cos(a) * d, 0, Math.sin(a) * d); const hh = 22 + r() * 30; add(new THREE.CylinderGeometry(18 + r() * 20, 26 + r() * 20, hh, 7), mat.rockFar, 0, hh / 2, 0, m, { cast: false }); }
    tent(g, -5.2, -6.5, 5.4, 3.6, 2.4, 0.25, mat.tentBlack);
    tent(g, 5.5, -10, 4.6, 3.2, 2.2, -0.35, mat.tentRed);
    palm(g, 7.2, -4.5, 6.8, 0.15, 1, 1); palm(g, 8.6, -7.5, 5.4, -0.1, 0.9, 2); palm(g, -9, -13, 7.4, 0.12, 1, 3); palm(g, 3, -22, 6, 0.1, 1, 4);
    // oasis pool
    const pool = add(new THREE.CircleGeometry(3.4, 28), K.waterMat, 9.5, 0.03, -11, g, { cast: false }); pool.rotation.x = -Math.PI / 2; pool.userData.nd = K.waterNd; pool.receiveShadow = false;
    for (let i = 0; i < 7; i++) rock(g, -3 + r() * 9, -3 - r() * 6, 0.25 + r() * 0.35, mat.rock, i + 3);
    // campfire ring + pots
    const fire = grp(g, -2.6, 0, -2.2);
    for (let i = 0; i < 8; i++) { const a = i / 8 * 6.28; rock(fire, Math.cos(a) * 0.55, Math.sin(a) * 0.55, 0.16, mat.stone, i + 20); }
    for (let i = 0; i < 3; i++) add(new THREE.CylinderGeometry(0.06, 0.06, 0.9, 6), mat.woodDark, 0, 0.12, 0, fire).rotation.set(1.3, i * 2.1, 0);
    pot(g, -1.6, -2.6, 0.7, mat.brass); pot(g, 6.2, -7.2, 1, mat.terracotta); pot(g, 6.8, -6.8, 0.7, mat.terracotta);
  }, { horizon: 'desert' });

  // ===== street: an old town alley running away from the camera =====
  mk('street', (g) => {
    ground(g, mat.dirt, 500);
    const path = add(new THREE.PlaneGeometry(5.2, 90), mat.tilesRoom, 0, 0.01, -30, g, { cast: false }); path.rotation.x = -Math.PI / 2; path.material = texM(P.stone(14, 30, 16, 60, 96, 96), 3, 45);
    const r = R(9);
    for (const s of [-1, 1]) { let z = 9; while (z > -46) { const w = 4 + r() * 3, d = 5 + r() * 2, h = 3.4 + r() * 2.8; mudHouse(g, s * (3.6 + d / 2), z - w / 2, w, d, h, -s * Math.PI / 2, { seed: Math.round(z * 3 + s * 50 + 99), mash: r() < 0.35, awning: r() < 0.3 ? 1.6 : 0 }); z -= w + 0.1; } }
    mudHouse(g, 0, -52, 12, 6, 7, 0, { seed: 7, mash: true });
    minaret(g, 9, -70, 22);
    palm(g, -6.4, -6, 8, 0.1, 1, 11); palm(g, 7, -18, 8.5, -0.12, 1, 12);
    for (let i = 0; i < 5; i++) pot(g, (i % 2 ? 1 : -1) * 2.5, -3 - i * 6, 0.8 + r() * 0.5, i % 3 ? mat.terracotta : mat.pot2);
    for (let z = -4; z > -40; z -= 9) { const rope = add(new THREE.CylinderGeometry(0.015, 0.015, 7.2, 4), mat.rope, 0, 3.9, z, g); rope.rotation.z = Math.PI / 2; for (const x of [-1.6, 0, 1.6]) lantern(g, x, 3.35, z, 0.7, 0.4); }
    hills(g, 8, 200, 300, [mat.sandHill, mat.sandFar], 6, -14);
  }, { horizon: 'town' });

  // ===== market: the souq, stalls with awnings, fruit, pots and rugs =====
  mk('market', (g) => {
    ground(g, mat.dirt, 500);
    const r = R(13);
    const paveM = texM(P.stone(16, 28, 14, 58, 120, 120), 3, 40);
    const path = add(new THREE.PlaneGeometry(7, 80), paveM, 0, 0.01, -25, g, { cast: false }); path.rotation.x = -Math.PI / 2;
    for (const s of [-1, 1]) {
      let z = 8; let k = 0;
      while (z > -40) {
        const w = 4 + r() * 2, d = 5, h = 3.6 + r() * 2;
        mudHouse(g, s * (4.4 + d / 2), z - w / 2, w, d, h, -s * Math.PI / 2, { seed: Math.round(z * 5 + s * 70 + 31), lamp: false });
        // stall in front of the house
        const st = grp(g, s * 3.6, 0, z - w / 2, -s * Math.PI / 2);
        add(tbox(w * 0.8, 0.85, 0.9, 1), mat.plank, 0, 0.42, 0.2, st);
        for (let i = 0; i < 3; i++) crate(st, (i - 1) * w * 0.25, 0.2, 0.9, k * 3 + i, 0.85);
        for (const q of [-1, 1]) add(new THREE.CylinderGeometry(0.05, 0.05, 2.6, 6), mat.wood, q * w * 0.4, 1.3, 1.0, st);
        const aw = add(new THREE.PlaneGeometry(w * 0.9, 1.7), mat.awn[k % 4], 0, 2.65, 0.45, st); aw.rotation.x = -1.0;
        if (k % 2) { const rugm = add(new THREE.PlaneGeometry(1.1, 1.6), mat.kilim[k % 3], w * 0.25, 1.6, -0.48, st, { cast: false }); rugm.material.side = THREE.DoubleSide; }
        pot(st, -w * 0.42, 1.0, 0.8, k % 2 ? mat.terracotta : mat.pot2);
        lantern(st, 0, 2.25, 1.1, 0.8, 0.3);
        z -= w + 0.2; k++;
      }
    }
    mudHouse(g, 0, -46, 13, 6, 7.5, 0, { seed: 17, mash: true });
    minaret(g, -10, -64, 20);
    for (let z = 0; z > -36; z -= 6) { const c = add(new THREE.PlaneGeometry(7.6, 2.2), mat.awn[(z / -6) % 4], 0, 4.6, z, g, { cast: false }); c.rotation.x = Math.PI / 2; c.material.side = THREE.DoubleSide; }
    for (let i = 0; i < 6; i++) { const sk = grp(g, (r() - 0.5) * 4.6, 0, -3 - r() * 26); add(new THREE.CylinderGeometry(0.22, 0.28, 0.6, 8), mat.rope, 0, 0.3, 0, sk); add(new THREE.SphereGeometry(0.24, 8, 6), mat.fruit[i % 5], 0, 0.6, 0, sk).scale.y = 0.4; }
    hills(g, 6, 200, 300, [mat.sandHill, mat.sandFar], 8, -14);
  }, { horizon: 'town' });

  // ===== house: a courtyard in front of a two-storey family house =====
  mk('house', (g) => {
    ground(g, mat.dirt, 400);
    const r = R(15);
    const yard = add(new THREE.PlaneGeometry(12, 9), texM(P.stone(18, 34, 16, 70, 128, 128), 4, 3), 0, 0.012, -1, g, { cast: false }); yard.rotation.x = -Math.PI / 2;
    mudHouse(g, 0, -7.5, 11, 5, 6.4, 0, { seed: 21, mash: true, doorX: 0, windows: 2 });
    mudHouse(g, -8.5, -6, 5, 6, 4, 0.0, { seed: 22 }); mudHouse(g, 8.5, -6.5, 5, 6, 4.6, 0, { seed: 23 });
    for (const s of [-1, 1]) { add(tbox(0.4, 2.4, 10, 2.6), mat.adobe[2], s * 6.2, 1.2, -1.5, g); add(tbox(0.55, 0.16, 10.1, 1.5), mat.trim, s * 6.2, 2.48, -1.5, g); }
    // well
    const wl = grp(g, 3.6, 0, -3.2);
    add(new THREE.CylinderGeometry(0.75, 0.8, 0.9, 16, 1, true), mat.stone, 0, 0.45, 0, wl).material.side = THREE.DoubleSide;
    add(new THREE.TorusGeometry(0.77, 0.08, 6, 20), mat.stone, 0, 0.9, 0, wl).rotation.x = Math.PI / 2;
    const wd = add(new THREE.CircleGeometry(0.72, 16), K.waterMat, 0, 0.55, 0, wl, { cast: false }); wd.rotation.x = -Math.PI / 2; wd.userData.nd = K.waterNd;
    for (const s of [-1, 1]) add(new THREE.CylinderGeometry(0.06, 0.06, 1.9, 6), mat.wood, s * 0.75, 1.0, 0, wl);
    add(new THREE.CylinderGeometry(0.05, 0.05, 1.7, 6), mat.wood, 0, 1.9, 0, wl).rotation.z = Math.PI / 2;
    add(new THREE.CylinderGeometry(0.14, 0.11, 0.22, 10), mat.woodDark, 0.1, 1.3, 0, wl);
    palm(g, -4.4, -4.2, 7.5, 0.12, 1, 31); tree(g, 5, 4, 3.6, 0.9);
    for (const [x, z, s, m] of [[-2.2, -4.4, 1, mat.terracotta], [-2.9, -4.2, 0.7, mat.pot2], [2.4, -4.6, 0.9, mat.terracotta], [-5.3, 0.8, 1.1, mat.terracotta]]) { pot(g, x, z, s, m); bush(g, x, z, 0.35 * s).position.y = 0.66 * s; }
    const bench = grp(g, -3.8, 0, -1.2, 0.5); add(tbox(1.8, 0.12, 0.5, 1), mat.plank, 0, 0.45, 0, bench); for (const s of [-1, 1]) add(tbox(0.12, 0.45, 0.45, 1), mat.wood, s * 0.75, 0.22, 0, bench);
    const line = add(new THREE.CylinderGeometry(0.01, 0.01, 6, 4), mat.rope, 0, 2.6, -4.5, g); line.rotation.z = Math.PI / 2;
    for (let i = 0; i < 4; i++) { const c = add(new THREE.PlaneGeometry(0.7, 0.9), [mat.fabric, mat.curtain, mat.fabric, toon({ color: '#3f6fb5', side: THREE.DoubleSide })][i], -1.8 + i * 1.2, 2.15, -4.5, g); swayers.push({ o: c, k: 0.08, cloth: true, ph: i }); }
    palm(g, -14, -22, 9, 0.1, 1, 32); palm(g, 15, -18, 8, -0.1, 1, 33);
    hills(g, 8, 180, 300, [mat.sandHill, mat.sandFar], 10, -14);
  }, { horizon: 'town' });

  // ===== room: a family majlis inside a mud house =====
  mk('room', (g) => {
    const W = 11, D = 9, Hh = 3.8, z0 = -4;
    const fl = add(new THREE.PlaneGeometry(W, D + 6), texM(P.tiles(34, '#e3d3b2', '#9c3a2a', '#4a3a2a'), 5, 7), 0, 0, z0 + D / 2 - 1.5, g, { cast: false }); fl.rotation.x = -Math.PI / 2;
    rug(g, 0, -1.2, 5, 3.6, mat.carpet);
    const wallM = mat.plasterWarm;
    add(tbox(W, Hh, 0.3, 2.4), wallM, 0, Hh / 2, z0, g);
    for (const s of [-1, 1]) add(tbox(0.3, Hh, D + 6, 2.4), wallM, s * W / 2, Hh / 2, z0 + (D + 6) / 2, g);
    // dado band and skirting
    add(tbox(W, 0.9, 0.05, 1), toon({ color: '#b8885a' }), 0, 0.45, z0 + 0.17, g, { cast: false });
    for (const s of [-1, 1]) add(tbox(0.05, 0.9, D + 6, 1), toon({ color: '#b8885a' }), s * (W / 2 - 0.17), 0.45, z0 + (D + 6) / 2, g, { cast: false });
    const ceil = add(new THREE.PlaneGeometry(W, D + 6), mat.plaster, 0, Hh, z0 + (D + 6) / 2, g, { cast: false }); ceil.rotation.x = Math.PI / 2;
    for (let i = 0; i < 7; i++) noShadow(add(new THREE.CylinderGeometry(0.1, 0.1, W, 8), mat.woodDark, 0, Hh - 0.12, z0 + 0.6 + i * 1.6, g)).rotation.z = Math.PI / 2;
    // back wall: an arched window, two niches, shelf
    windowAt(g, 0, 2.2, z0 + 0.18, 1.1, 1.3, true);
    add(new THREE.CircleGeometry(0.55, 16, 0, Math.PI), mat.woodDark, 0, 2.85, z0 + 0.19, g, { cast: false });
    for (const s of [-1, 1]) { add(box(0.8, 1.2, 0.1), toon({ color: '#7a5a3a' }), s * 3.1, 2.0, z0 + 0.16, g, { cast: false }); pot(g, s * 3.1, z0 + 0.4, 0.55, s > 0 ? mat.pot2 : mat.terracotta, 1.45); }
    add(tbox(2.2, 0.08, 0.35, 1), mat.wood, 3.0, 2.9, z0 + 0.32, g);
    // majlis cushions along the back and left walls
    for (let i = 0; i < 4; i++) { add(tbox(1.5, 0.28, 0.8, 0.8), mat.cushion[i % 3], -3.3 + i * 2.2, 0.14, z0 + 0.6, g); add(tbox(1.4, 0.6, 0.22, 0.8), mat.cushion[(i + 1) % 3], -3.3 + i * 2.2, 0.55, z0 + 0.3, g); }
    for (let i = 0; i < 3; i++) { add(tbox(0.8, 0.28, 1.5, 0.8), mat.cushion[i % 3], -W / 2 + 0.55, 0.14, z0 + 2.2 + i * 1.7, g); add(tbox(0.22, 0.6, 1.4, 0.8), mat.cushion[(i + 2) % 3], -W / 2 + 0.26, 0.55, z0 + 2.2 + i * 1.7, g); }
    // low round table with a tea set, hanging lantern, door on the right wall
    const tb = grp(g, 0.4, 0, -1.6); add(new THREE.CylinderGeometry(0.7, 0.7, 0.06, 20), mat.brass, 0, 0.34, 0, tb); add(new THREE.CylinderGeometry(0.12, 0.2, 0.32, 8), mat.woodDark, 0, 0.16, 0, tb);
    pot(tb, -0.2, 0.05, 0.35, mat.brass, 0.37); for (let i = 0; i < 3; i++) add(new THREE.CylinderGeometry(0.05, 0.04, 0.09, 8), toon({ color: '#f1e9d6' }), 0.15 + i * 0.14, 0.42, 0.2 - i * 0.12, tb);
    lantern(g, 0, 3.0, -2.2, 1.3, 0.6); lantern(g, -3.6, 2.6, z0 + 0.5, 0.9);
    const dr = grp(g, W / 2 - 0.16, 0, -0.5, -Math.PI / 2); add(box(1.1, 2.2, 0.08), mat.door[0], 0, 1.1, 0, dr, { cast: false }); add(tbox(1.4, 0.18, 0.12, 1), mat.beam, 0, 2.28, 0.02, dr);
    rug(g, -W / 2 + 1.4, 1.5, 1.6, 3.6, mat.carpet2);
  }, { outdoor: false, interior: true });

  // ===== palace: a grand hall, columns and arches, red carpet up to the throne =====
  mk('palace', (g) => {
    const fl = add(new THREE.PlaneGeometry(30, 46), texM(P.tiles(44, '#efe6d2', '#2f6f7a', '#8a7a5a'), 10, 15), 0, 0, -8, g, { cast: false }); fl.rotation.x = -Math.PI / 2;
    const run = add(new THREE.PlaneGeometry(3.2, 30), texM(P.stripesTex(['#9c1f2a', '#9c1f2a', '#e3b23c'], 51, 3), 1, 10), 0, 0.012, -5, g, { cast: false }); run.rotation.x = -Math.PI / 2;
    const H2 = 8.5, back = -16;
    for (const s of [-1, 1]) {
      for (let i = 0; i < 6; i++) column(g, s * 4.6, 6 - i * 4, 6, 0.42);
      add(tbox(1.2, 1.4, 24, 2), mat.marbleTop, s * 4.6, 6.6, -4, g);
      for (let i = 0; i < 5; i++) { const a = archWall(g, s * 4.6, 4 - i * 4, 4, 1.2, 3.0, 1.0, 0.7, mat.marbleTop, Math.PI / 2); a.position.y = 5.4; }
      add(tbox(0.6, H2 + 2, 34, 3), mat.plaster, s * 9.5, (H2 + 2) / 2, -4, g);
      for (let i = 0; i < 4; i++) { const b = add(new THREE.PlaneGeometry(1.2, 3.2), mat.green, s * 9.15, 6.2, 2 - i * 5, g, { cast: false }); b.rotation.y = -s * Math.PI / 2; b.material = toon({ color: i % 2 ? '#2f6f4a' : '#8c2430', side: THREE.DoubleSide }); add(tbox(1.3, 0.12, 0.12, 1), mat.gold, s * 9.1, 7.85, 2 - i * 5, g).rotation.y = Math.PI / 2; }
      for (let i = 0; i < 3; i++) windowAt(g, s * 9.15, 7.5, -i * 7 - 1, 1.0, 1.8, false, -s * Math.PI / 2);
    }
    add(tbox(20, H2 + 2, 0.6, 3), mat.plaster, 0, (H2 + 2) / 2, back, g);
    const ceil = add(new THREE.PlaneGeometry(20, 34), mat.plasterWarm, 0, H2 + 1.6, -4, g, { cast: false }); ceil.rotation.x = Math.PI / 2;
    // dais + throne niche with red drapes
    for (let i = 0; i < 3; i++) add(tbox(7 - i * 1.2, 0.22, 3.4 - i * 0.6, 1), i % 2 ? mat.marbleTop : mat.marble, 0, 0.11 + i * 0.22, back + 2.4 - i * 0.3, g);
    archWall(g, 0, back + 0.35, 7, 7.6, 4.2, 6.4, 0.4, mat.marbleTop, 0);
    for (const s of [-1, 1]) {
      const geo = new THREE.PlaneGeometry(2.2, 6.6, 16, 1), pa = geo.attributes.position; for (let i = 0; i < pa.count; i++) pa.setZ(i, 0.12 * Math.sin(pa.getX(i) * 8)); geo.computeVertexNormals();
      add(geo, mat.curtain, s * 3.3, 3.4, back + 0.7, g);
      add(new THREE.TorusGeometry(0.16, 0.05, 6, 12), mat.gold, s * 3.0, 2.4, back + 0.85, g);
    }
    K.prop3d(g, 'throne', 0, 0.66, back + 2.2, 1.15);
    // hanging lamps
    for (let i = 0; i < 4; i++) for (const s of [-1, 1]) lantern(g, s * 2.4, 5.2, 3 - i * 4.5, 1.3, 2.4);
    for (const s of [-1, 1]) { pot(g, s * 3.2, back + 2.6, 1.3, mat.brass, 0.66); bush(g, s * 3.2, back + 2.6, 0.5, mat.leavesB).position.y = 1.5; }
  }, { outdoor: false, interior: true });

  // ===== sea: a beach, a wooden pier and a dhow on the water =====
  mk('sea', (g) => {
    const beach = add(new THREE.PlaneGeometry(400, 160), mat.sand, 0, 0, 74, g, { cast: false }); beach.rotation.x = -Math.PI / 2;
    const slope = add(new THREE.PlaneGeometry(400, 10), mat.sand, 0, -0.55, -3.8, g, { cast: false }); slope.rotation.x = -Math.PI / 2 - 0.12;
    const water = add(new THREE.PlaneGeometry(1400, 1400), K.waterMat, 0, -0.35, -700, g, { cast: false }); water.rotation.x = -Math.PI / 2; water.userData.nd = K.waterNd; water.receiveShadow = false;
    // pier
    const pier = grp(g, -3.2, 0, -2);
    add(tbox(2.2, 0.16, 16, 1), mat.plank, 0, 0.55, -8, pier);
    for (let i = 0; i < 6; i++) for (const s of [-1, 1]) add(new THREE.CylinderGeometry(0.12, 0.13, 2.2, 8), mat.woodDark, s * 1.0, -0.4, -1 - i * 3, pier);
    for (const s of [-1, 1]) add(tbox(0.1, 0.1, 16, 1), mat.wood, s * 1.05, 1.15, -8, pier);
    boat(g, 3.5, -13, 0.35, 1); boat(g, -16, -38, -0.2, 0.9); boat(g, 30, -80, 0.6, 1);
    palm(g, -7.5, 1.5, 7, 0.22, 1, 41); palm(g, 8, 3, 6.2, -0.18, 1, 42); palm(g, 10.5, 7, 7.4, -0.1, 1, 43);
    const r = R(44); for (let i = 0; i < 9; i++) rock(g, -10 + r() * 22, -3 - r() * 2.5, 0.25 + r() * 0.5, mat.stone, i + 40);
    const isl = grp(g, -120, -3, -420); add(new THREE.SphereGeometry(70, 20, 10), mat.sandHill, 0, 0, 0, isl, { cast: false }).scale.y = 0.25; for (let i = 0; i < 4; i++) palm(isl, -20 + i * 12, 4, 14, 0.1, 2, 50 + i);
    mountains(g, 5, 650, 800, mat.mount, false, 9);
    for (let i = 0; i < 3; i++) { const net = add(new THREE.PlaneGeometry(1.4, 1.0), mat.fabric, 6 + i * 0.4, 0.9, 1.5 + i * 0.3, g); net.rotation.y = -0.6; }
  }, { horizon: 'sea' });

  // ===== garden: grass, a fountain, hedges, flowers and fruit trees =====
  mk('garden', (g) => {
    ground(g, mat.grass, 600);
    const path = add(new THREE.PlaneGeometry(3.4, 40), texM(P.stone(19, 34, 12, 74, 128, 128), 2, 20), 0, 0.012, -12, g, { cast: false }); path.rotation.x = -Math.PI / 2;
    const cross = add(new THREE.PlaneGeometry(24, 3), texM(P.stone(19, 34, 12, 74, 128, 128), 12, 1.5), 0, 0.013, -7, g, { cast: false }); cross.rotation.x = -Math.PI / 2;
    const f = grp(g, 0, 0, -7);
    add(new THREE.CylinderGeometry(2.2, 2.3, 0.6, 24), mat.stone, 0, 0.3, 0, f);
    const fw = add(new THREE.CircleGeometry(2.0, 24), K.waterMat, 0, 0.55, 0, f, { cast: false }); fw.rotation.x = -Math.PI / 2; fw.userData.nd = K.waterNd;
    add(new THREE.CylinderGeometry(0.25, 0.35, 1.4, 12), mat.marble, 0, 1.2, 0, f); add(new THREE.CylinderGeometry(0.9, 0.5, 0.3, 16), mat.marbleTop, 0, 1.95, 0, f);
    const jet = add(new THREE.ConeGeometry(0.25, 0.7, 10), new THREE.MeshBasicMaterial({ color: '#cfeeff', transparent: true, opacity: 0.8 }), 0, 2.4, 0, f, { cast: false }); jet.userData.ndSkip = true;
    for (const s of [-1, 1]) { for (let i = 0; i < 4; i++) add(tbox(0.9, 0.9, 3.2, 1.2), mat.hedge, s * 3.2, 0.45, 1 - i * 4.4, g); }
    const r = R(51);
    for (let i = 0; i < 70; i++) { const x = (r() < 0.5 ? -1 : 1) * (2.1 + r() * 0.5), z = 2 - r() * 18; add(new THREE.SphereGeometry(0.09, 6, 5), mat.flower[i % 5], x, 0.16, z, g); }
    for (const [x, z, s] of [[-6, -3, 1], [6.5, -5, 1.1], [-7.5, -12, 1.2], [7.5, -14, 1], [-3.5, -18, 0.9], [4, -21, 1]]) { const t = tree(g, x, z, 4.2 * s, s); for (let k = 0; k < 6; k++) add(new THREE.SphereGeometry(0.12 * s, 8, 6), mat.fruit[(k + 1) % 2], (r() - 0.5) * 1.8 * s, 2.6 * s + r() * 1.2 * s, (r() - 0.2) * 1.2 * s, t); }
    for (let i = 0; i < 8; i++) cypress(g, (i % 2 ? 1 : -1) * (10 + r() * 3), -4 - i * 4, 6 + r() * 3);
    palm(g, -9, 3, 7.2, 0.12, 1, 61); palm(g, 9.5, 1, 6.8, -0.1, 1, 62);
    const bench = grp(g, -4.2, 0, -1.6, 0.3); add(tbox(1.9, 0.1, 0.5, 1), mat.plank, 0, 0.46, 0, bench); add(tbox(1.9, 0.5, 0.08, 1), mat.plank, 0, 0.8, -0.22, bench); for (const s of [-1, 1]) add(tbox(0.1, 0.46, 0.45, 1), mat.iron, s * 0.85, 0.23, 0, bench);
    const per = grp(g, 0, 0, -16); for (const s of [-1, 1]) add(tbox(0.3, 3.2, 0.3, 1), mat.wood, s * 1.8, 1.6, 0, per); add(tbox(4.2, 0.25, 0.4, 1), mat.wood, 0, 3.3, 0, per); for (let i = 0; i < 7; i++) add(new THREE.IcosahedronGeometry(0.4, 1), mat.leavesB, -1.8 + i * 0.6, 3.5 + (i % 2) * 0.15, 0, per);
    hills(g, 14, 150, 300, [mat.hill, mat.hillFar], 52); mountains(g, 8, 520, 720, mat.mount, true, 53);
  }, { horizon: 'green' });

  return { sets, lamps, glows, windows, swayers, mat };
}

/** 3D props from the planner's list; returns a group placed at (x, y, z) */
export function makeProp3d(K, mat, parent, type, x, y, z, s = 1) {
  const { add, tbox, box, toon } = K;
  const g = new THREE.Group(); g.position.set(x, y, z); g.scale.setScalar(s); parent.add(g);
  const gold = mat.gold, wood = mat.wood;
  switch (type) {
    case 'throne': {
      add(tbox(1.3, 0.5, 1.0, 1), gold, 0, 0.25, 0, g); add(tbox(1.1, 0.16, 0.9, 1), mat.red, 0, 0.56, 0.02, g);
      add(tbox(1.3, 1.8, 0.18, 1), gold, 0, 1.35, -0.45, g); add(tbox(1.0, 1.45, 0.06, 1), mat.red, 0, 1.25, -0.34, g);
      for (const q of [-1, 1]) { add(tbox(0.16, 0.5, 0.9, 1), gold, q * 0.66, 0.78, 0, g); add(new THREE.SphereGeometry(0.11, 10, 8), gold, q * 0.66, 2.3, -0.45, g); }
      add(new THREE.SphereGeometry(0.2, 12, 10), gold, 0, 2.38, -0.45, g);
      break;
    }
    case 'table': add(tbox(1.4, 0.08, 0.8, 1), wood, 0, 0.75, 0, g); for (const [a, b] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) add(tbox(0.07, 0.75, 0.07, 1), mat.woodDark, a * 0.62, 0.37, b * 0.33, g); break;
    case 'chest': add(tbox(0.9, 0.5, 0.55, 1), mat.plank, 0, 0.25, 0, g); add(new THREE.CylinderGeometry(0.275, 0.275, 0.9, 12, 1, false, 0, Math.PI), mat.plank, 0, 0.5, 0, g).rotation.z = Math.PI / 2; for (const q of [-0.3, 0.3]) add(tbox(0.06, 0.52, 0.57, 1), gold, q, 0.26, 0, g); add(tbox(0.12, 0.14, 0.04, 1), gold, 0, 0.42, 0.29, g); break;
    case 'coins': for (let i = 0; i < 14; i++) add(new THREE.CylinderGeometry(0.08, 0.08, 0.02, 12), gold, ((i * 37) % 7 - 3) * 0.05, 0.01 + Math.floor(i / 5) * 0.02, ((i * 53) % 5 - 2) * 0.05, g); break;
    case 'money_bag': case 'sack': {
      const m = type === 'sack' ? mat.rope : toon({ color: '#b98a4a' });
      const b = add(new THREE.SphereGeometry(0.32, 14, 10), m, 0, 0.3, 0, g); b.scale.set(1, 1.1, 0.9);
      add(new THREE.ConeGeometry(0.14, 0.22, 10), m, 0, 0.7, 0, g); add(new THREE.TorusGeometry(0.1, 0.025, 6, 12), type === 'sack' ? mat.woodDark : gold, 0, 0.6, 0, g).rotation.x = Math.PI / 2;
      if (type === 'money_bag') for (let i = 0; i < 4; i++) add(new THREE.CylinderGeometry(0.07, 0.07, 0.02, 10), gold, 0.3 + i * 0.05, 0.01, 0.1 * (i % 2), g);
      break;
    }
    case 'tea': add(new THREE.CylinderGeometry(0.4, 0.4, 0.03, 18), mat.brass, 0, 0.02, 0, g); K.builders.pot(g, -0.12, 0, 0.32, mat.brass, 0.03); for (let i = 0; i < 3; i++) add(new THREE.CylinderGeometry(0.045, 0.035, 0.08, 8), toon({ color: '#f1e9d6' }), 0.15, 0.07, -0.15 + i * 0.13, g); break;
    case 'food': add(new THREE.CylinderGeometry(0.45, 0.35, 0.06, 18), toon({ color: '#f1e9d6' }), 0, 0.03, 0, g); add(new THREE.SphereGeometry(0.33, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2), toon({ color: '#e8c060' }), 0, 0.05, 0, g).scale.y = 0.45; add(new THREE.SphereGeometry(0.14, 10, 8), toon({ color: '#a85a3a' }), 0.05, 0.16, 0, g); break;
    case 'book': add(tbox(0.4, 0.08, 0.3, 1), toon({ color: '#7a2a3a' }), 0, 0.04, 0, g); add(tbox(0.38, 0.06, 0.28, 1), toon({ color: '#f4ecd8' }), 0.01, 0.045, 0, g); break;
    case 'scroll': add(new THREE.CylinderGeometry(0.06, 0.06, 0.5, 10), toon({ color: '#f1e2c0' }), 0, 0.06, 0, g).rotation.z = Math.PI / 2; for (const q of [-1, 1]) add(new THREE.CylinderGeometry(0.03, 0.03, 0.62, 6), mat.woodDark, 0, 0.06, 0, g).rotation.z = Math.PI / 2; break;
    case 'lamp': K.builders.lantern(g, 0, 0.12, 0, 1.4); break;
    case 'door': add(tbox(1.5, 2.6, 0.3, 1), mat.adobe[0], 0, 1.3, -0.2, g); add(box(1.0, 2.1, 0.06), mat.door[0], 0, 1.05, 0, g); break;
    case 'palm': K.builders.palm(g, 0, 0, 6.5, 0.12, 1, 77); break;
    case 'stool': add(new THREE.CylinderGeometry(0.28, 0.3, 0.38, 14), mat.wood, 0, 0.19, 0, g); add(new THREE.CylinderGeometry(0.3, 0.3, 0.06, 14), mat.cushion[0], 0, 0.41, 0, g); break;
    case 'cushion': add(tbox(0.9, 0.16, 0.7, 0.8), mat.cushion[1], 0, 0.08, 0, g); break;
    case 'phone': add(tbox(0.08, 0.15, 0.01, 1), toon({ color: '#1a1a22' }), 0, 0.08, 0, g); break;
    case 'key': add(new THREE.TorusGeometry(0.05, 0.015, 6, 12), gold, 0, 0.06, 0, g); add(tbox(0.16, 0.02, 0.02, 1), gold, 0.12, 0.06, 0, g); break;
    default: return null;
  }
  return g;
}
