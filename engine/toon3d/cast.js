
// ---------------- ركن هادئ cast: Arab / old-world people, animals, bubbles and the light figure ----------------
// Built on the Pen / blob / face helpers above (same module scope). Design canvas 600 x 1000, soles at y = 975.
FACE.happy = { eye: ["happy", "happy"], brow: [-3, -3], mouth: "smileWide" };
FACE.sad = { eye: ["lid", "lid"], brow: [-6, 4], mouth: "frown" };
FACE.angry = { eye: ["lid", "lid"], brow: [7, -4], mouth: "teeth" };
FACE.scared = { eye: ["small", "small"], brow: [-7, 2], mouth: "wave" };
FACE.sparkle = { eye: ["dot", "dot"], brow: [-4, -4], mouth: "grin" };
FACE.love = { eye: ["happy", "happy"], brow: [-2, 0], mouth: "smile" };
FACE.sleepy = { eye: ["dash", "dash"], brow: [0, -1], mouth: "o" };
FACE.snore = FACE.sleepy;
FACE.calm = { eye: ["dot", "dot"], brow: [0, -1], mouth: "smile" };
const EXPR_MAP = { normal: "neutral", happy: "happy", sad: "sad", angry: "angry", scared: "scared", surprised: "shock", sparkle: "sparkle",
  love: "love", sleepy: "sleepy", dizzy: "dazed", hurt: "pained" };
export const exprOf = (e) => EXPR_MAP[e] || (FACE[e] ? e : "neutral");
// talking: the same face with an open mouth
const talkFace = (expr, t) => {
  const k = `${expr}~${t > 0.55 ? 2 : 1}`;
  if (!FACE[k]) {
    const F = FACE[expr] || FACE.neutral;
    const happy = ["happy", "sparkle", "love", "grin", "calm"].includes(expr);
    FACE[k] = { ...F, mouth: t > 0.55 ? (happy ? "grin" : expr === "shock" ? "O" : "grin") : (happy ? "smile" : "o") };
  }
  return k;
};

export const SKIN_TONES = { light: "#f6d7bd", tan: "#e7b98e", brown: "#c48a5c", dark: "#8d5a3b" };
const HAIR_COLS = ["#2b211c", "#3b2a20", "#1e1714", "#5a3b2a"];
const GOLD = "#e3b23c";

const TYPE = {
  man: { a: 118, torso: 1.1, legs: 1.4, tw: 0.82, stout: false },
  big_man: { a: 124, torso: 1.15, legs: 1.3, tw: 1.02, stout: true },
  old_man: { a: 116, torso: 1.08, legs: 1.32, tw: 0.84, stout: false, old: true },
  woman: { a: 114, torso: 1.06, legs: 1.36, tw: 0.78, stout: false, fem: true },
  old_woman: { a: 114, torso: 1.04, legs: 1.26, tw: 0.84, stout: false, fem: true, old: true },
  boy: { a: 112, torso: 0.85, legs: 1.0, tw: 0.74, kid: true },
  girl: { a: 112, torso: 0.85, legs: 1.0, tw: 0.74, kid: true, fem: true },
};
/** scale of the card in the world: kids are smaller */
export const typeScale = (t) => (t === "boy" || t === "girl" ? 0.78 : t === "big_man" ? 1.04 : t === "old_woman" ? 0.95 : 1);

/** robe/abaya/thobe shape from the shoulders to the hem */
const robePts = (cx, top, bot, wTop, wBot, flare = 0.0, sway = 0) => {
  const pts = [], n = 14;
  // right side down, hem, left side up (clockwise on screen)
  for (let i = 0; i <= n; i++) { const t = i / n; pts.push([cx + (wTop + (wBot - wTop) * Math.pow(t, 1.4)) + sway * t * t, top + (bot - top) * t]); }
  for (let i = 1; i < 8; i++) { const t = i / 8; pts.push([cx + wBot + sway - 2 * wBot * t, bot + 6 * Math.sin(t * Math.PI) * flare]); }
  for (let i = n; i >= 0; i--) { const t = i / n; pts.push([cx - (wTop + (wBot - wTop) * Math.pow(t, 1.4)) + sway * t * t, top + (bot - top) * t]); }
  return pts;
};

const stripes = (p, pts, col, x0, x1, step, w) => p.clip(pts, () => { for (let x = x0; x < x1; x += step) p.stroke([[x, 0], [x, 1000]], w, col); });

/** ghutra / shmagh: the cloth behind the head (falls to the shoulders), then the top over the head with the agal */
const ghutraBehind = (p, H, cx, hc, col, light, thick, ow) => {
  const pts = [], W = H.a;
  pts.push([cx - 1.18 * W, hc + 1.25 * H.b], [cx - 1.22 * W, hc - 0.1 * H.b]);
  for (let i = 0; i <= 16; i++) { const a = Math.PI + (Math.PI * i) / 16; pts.push([cx + 1.18 * W * Math.cos(a), hc - 0.15 * H.b + 1.12 * H.b * Math.sin(a)]); }
  pts.push([cx + 1.22 * W, hc - 0.1 * H.b], [cx + 1.18 * W, hc + 1.25 * H.b], [cx + 0.6 * W, hc + 1.45 * H.b], [cx - 0.6 * W, hc + 1.45 * H.b]);
  p.shadedFill(pts, col, mul(col, [0.78, 0.78, 0.86]), light, 1.2 * W, 0.35);
  if (col !== "#ffffff" && col !== "#f7f4ee") p.clip(pts, () => { for (let k = -12; k < 12; k++) { p.stroke([[cx + k * 14, hc - 200], [cx + k * 14, hc + 300]], 3, "#ffffff"); p.stroke([[cx - 200, hc + k * 14], [cx + 200, hc + k * 14]], 3, "#ffffff"); } });
  p.inkRing(pts, ow * 0.85, thick);
};
const ghutraTop = (p, H, cx, hc, col, light, thick, ow, u) => {
  const W = H.a, top = [];
  const line = hc - 0.36 * H.b;
  for (let i = 0; i <= 20; i++) { const a = Math.PI + (Math.PI * i) / 20; top.push([cx + 1.1 * W * Math.cos(a), hc - 0.12 * H.b + 1.0 * H.b * Math.sin(a)]); }
  top.push([cx + 1.1 * W, line + 6 * u]);
  for (let i = 0; i <= 10; i++) { const t = i / 10; top.push([cx + 1.1 * W - 2.2 * W * t, line + 6 * u - 7 * u * Math.sin(t * Math.PI)]); }
  p.shadedFill(top, col, mul(col, [0.8, 0.8, 0.88]), light, 1.1 * W, 0.35);
  if (col !== "#ffffff" && col !== "#f7f4ee") p.clip(top, () => { for (let k = -12; k < 12; k++) { p.stroke([[cx + k * 14, hc - 200], [cx + k * 14, hc + 100]], 3, "#ffffff"); p.stroke([[cx - 200, hc + k * 14], [cx + 200, hc + k * 14]], 3, "#ffffff"); } });
  p.inkRing(top, ow * 0.85, thick);
  // agal: two black rings on the crown
  for (const dy of [0, 7 * u]) p.arc(cx, hc - 0.62 * H.b + dy, 0.88 * W, 0.16 * H.b, 190, 350, 5.5 * u, "#1a1418");
};
const turban = (p, H, cx, hc, col, light, thick, ow, u) => {
  const W = H.a, pts = [];
  const base = hc - 0.3 * H.b;
  for (let i = 0; i <= 24; i++) { const a = Math.PI + (Math.PI * i) / 24; pts.push([cx + 1.14 * W * Math.cos(a), base - 0.18 * H.b + 1.05 * H.b * Math.sin(a) - 0.25 * H.b * Math.sin(a) ** 4]); }
  pts.push([cx + 1.12 * W, base + 4 * u], [cx - 1.12 * W, base + 4 * u]);
  p.shadedFill(pts, col, mul(col, [0.74, 0.74, 0.84]), light, 1.1 * W, 0.4);
  p.clip(pts, () => { for (let k = 0; k < 5; k++) p.arc(cx + (k % 2 ? 10 : -10) * u, base - (12 + k * 16) * u, 1.25 * W, 0.4 * H.b, 195, 345, 2.2 * u, mul(col, [0.6, 0.6, 0.7])); });
  p.inkRing(pts, ow * 0.9, thick);
};
const hijabBehind = (p, H, cx, hc, col, light, thick, ow) => {
  const W = H.a, pts = [];
  for (let i = 0; i <= 24; i++) { const a = Math.PI + (Math.PI * i) / 24; pts.push([cx + 1.2 * W * Math.cos(a), hc - 0.05 * H.b + 1.2 * H.b * Math.sin(a)]); }
  pts.push([cx + 1.26 * W, hc + 0.9 * H.b], [cx + 1.05 * W, hc + 1.55 * H.b], [cx - 1.05 * W, hc + 1.55 * H.b], [cx - 1.26 * W, hc + 0.9 * H.b]);
  p.shadedFill(pts, col, mul(col, [0.72, 0.72, 0.82]), light, 1.2 * W, 0.35);
  p.inkRing(pts, ow * 0.9, thick);
};
const hijabFront = (p, H, cx, hc, col, light, thick, ow, u) => {
  const W = H.a, line = hc - 0.42 * H.b, pts = [];
  for (let i = 0; i <= 20; i++) { const a = Math.PI + (Math.PI * i) / 20; pts.push([cx + 1.06 * W * Math.cos(a), hc - 0.06 * H.b + 1.04 * H.b * Math.sin(a)]); }
  pts.push([cx + 1.08 * W, hc + 0.55 * H.b], [cx + 0.92 * W, hc + 0.5 * H.b]);
  for (let i = 0; i <= 10; i++) { const t = i / 10; pts.push([cx + 0.9 * W - 1.8 * W * t, line + 10 * u * Math.sin(t * Math.PI) * -1 + (t < 0.15 || t > 0.85 ? 0 : 0)]); }
  pts.push([cx - 0.92 * W, hc + 0.5 * H.b], [cx - 1.08 * W, hc + 0.55 * H.b]);
  p.shadedFill(pts, col, mul(col, [0.75, 0.75, 0.85]), light, 1.1 * W, 0.35);
  p.inkRing(pts, ow * 0.85, thick);
};
const crown = (p, H, cx, hc, u) => {
  const y0 = hc - 0.78 * H.b, w = 0.62 * H.a, h = 0.5 * H.b, pts = [[cx - w, y0], [cx - w, y0 - h * 0.7], [cx - w * 0.55, y0 - h * 0.3], [cx - w * 0.25, y0 - h], [cx, y0 - h * 0.35],
    [cx + w * 0.25, y0 - h], [cx + w * 0.55, y0 - h * 0.3], [cx + w, y0 - h * 0.7], [cx + w, y0]];
  p.poly(pts, GOLD, 4 * u);
  for (const [x, c] of [[-0.55, "#d6343a"], [0, "#2f7fd2"], [0.55, "#2f9c5a"]]) p.ell(cx + x * w, y0 - 0.15 * h, 4.5 * u, 4.5 * u, c, 1.6 * u);
  for (const x of [-0.25, 0.25]) p.dot(cx + x * w * 4 / 3 * 0.75, y0 - h - 2 * u, 4 * u, GOLD);
};
const beanie = (p, hp, H, cx, hc, col, light, thick, ow, u) => {
  const cut = hc - 0.3 * H.b, arc = hp.filter(([x, y]) => y < cut).map(([x, y]) => [cx + (x - cx) * 1.05, hc + (y - hc) * 1.06]);
  if (arc.length < 3) return;
  p.shadedFill(arc, col, mul(col, [0.66, 0.66, 0.76]), light, H.a, 0.35); p.poly(arc, null, ow);
  p.band([[cx - 1.06 * H.a, cut], [cx + 1.06 * H.a, cut]], shade(col, 0.82), 14 * u, 2.2 * u, "round");
  p.ell(cx, hc - 1.08 * H.b, 12 * u, 11 * u, shade(col, 1.1), 2.6 * u);
};

/** a person seen from the front (or 3/4 with facing). O: {type, skin, top, bottom, pattern, head, head_color, extras[]} */
export const arabFront = (p, O, opts = {}) => {
  const Tt = TYPE[O.type] || TYPE.man;
  const { expr = "neutral", blink = 0, look = 0, facing = 0, seed = 3, L = "hang", R = "hang", tilt = 0, headTilt = 0, bob = 0, step = 0,
    mode = "stand", talk = 0, wv = 0, light = rad(-120) } = opts;
  const ex = O.extras || [], lid = lidOf(blink);
  const skin = SKIN_TONES[O.skin] || O.skin || SKIN;
  const H = headBlob(seed, Tt.a, facing), W = 2 * H.a, HH = 2 * H.b, u = W / 100, cx = 300, sole = 975;
  const sit = mode === "sit";
  const robe = !O.bottom || Tt.fem;
  const torsoL = Tt.torso, legsL = Tt.legs;
  const torsoBot = sit ? sole - 0.42 * HH : sole - legsL * HH - bob * HH;
  const chin = torsoBot - torsoL * HH, hc = chin - H.b, hipY = torsoBot - 0.12 * HH;
  const thick = thickAngle(light), ow = 5 * u;
  const top = O.top || "#f4f1ea", bottom = O.bottom || top;
  const hairCol = Tt.old ? "#e9e6e0" : (O.head === "hair" && O.head_color) || HAIR_COLS[seed % 4];
  const legCol = mix(bottom, INK, robe ? 0.35 : 0.55), armSkin = robe && !Tt.fem;
  const armCol = mix(top, INK, 0.2);
  const shoe = Tt.fem ? "#6b3b4a" : "#5a3b2a";
  p.rot = null;
  // ---- legs / feet ----
  const footY = sole - 4 * u;
  if (sit) {
    for (const side of [-1, 1]) {
      const h = [cx + side * 15 * u, hipY], k = [cx + side * 34 * u, hipY + 0.16 * HH], f = [cx + side * 40 * u, footY];
      p.stroke(curve(h, k, f), 6 * u, legCol);
      p.stroke([[f[0] - side * 2 * u, f[1]], [f[0] + side * 12 * u, f[1] - 3 * u]], 7.5 * u + 3, INK);
      p.stroke([[f[0] - side * 2 * u, f[1]], [f[0] + side * 12 * u, f[1] - 3 * u]], 7.5 * u, shoe);
    }
  } else {
    for (const side of [-1, 1]) {
      const up = step ? Math.max(0, Math.sin(Math.PI * 2 * (step + (side > 0 ? 0.5 : 0)))) * 34 : 0;
      const hx = cx + side * 15 * u, fx = cx + side * 21 * u, fy = footY - up;
      if (!robe) p.stroke(curve([hx, hipY], [(hx + fx) / 2 + side * 2 * u, (hipY + fy) / 2], [fx, fy]), 6 * u, legCol);
      else p.stroke([[fx, sole - 0.45 * HH - up], [fx, fy]], 5.6 * u, mix(skin, INK, 0.35));
      p.stroke([[fx - side * 3 * u, fy], [fx + side * 13 * u, fy + 0.5 * u]], 7.5 * u + 3, INK);
      p.stroke([[fx - side * 3 * u, fy], [fx + side * 13 * u, fy + 0.5 * u]], 7.5 * u, shoe);
    }
  }
  // ---- upper body ----
  p.rot = tilt ? [rad(tilt), cx, hipY] : null;
  if ((O.head || (Tt.fem ? "scarf" : "hair")) === "hair" && Tt.fem) { const hb = blobPts(cx, hc + 0.3 * HH, { ...H, a: H.a * 1.12, b: H.b * 1.4 }); p.poly(hb, hairCol, ow * 0.8); }
  const tw = Tt.tw;
  const T = { a: (tw / 2 * W) / 1.06, b: 0.5 * (torsoBot - (chin - 0.25 * HH)), nTop: 2.2, nBot: 2.6, egg: Tt.stout ? 0.2 : 0.12, asym: 0.04 * facing, rot: 0, noise: 0.006, seed: seed + 7 };
  const tcx = cx + 3 * u * facing, tcy = torsoBot - T.b, tp = blobPts(tcx, tcy, T);
  const S = (side) => [tcx + side * 0.85 * T.a, chin + 0.12 * HH];
  const arm = (side, pose) => {
    const s = S(side), X = (k) => tcx + side * (T.a * 1.1 + k * u);
    switch (pose) {
      case "point": return { pts: [s, [X(28), s[1] - 0.02 * HH], [X(62), s[1] - 0.1 * HH]], finger: true };
      case "up": return { pts: [s, [X(14), s[1] - 0.3 * HH], [X(22 + 6 * Math.sin(wv)), s[1] - 0.78 * HH]] };
      case "open": return { pts: [s, [X(26), s[1] - 0.2 * HH], [X(44), s[1] - 0.6 * HH]] };
      case "wave": return { pts: [s, [X(16), s[1] - 0.2 * HH], [X(30 + 10 * Math.sin(wv)), s[1] - 0.62 * HH]] };
      case "talk": { const k = Math.sin(wv); return { pts: [s, [X(22), s[1] + 0.32 * HH], [X(30 + 10 * k), s[1] + (0.02 - 0.08 * k) * HH]] }; }
      case "hip": return { pts: [s, [X(22), s[1] + 0.3 * HH], [tcx + side * T.a * 0.95, torsoBot - 0.3 * HH]] };
      case "fist": return { pts: [s, [X(20), s[1] + 0.28 * HH], [X(2 + 4 * Math.sin(wv * 2)), s[1] - 0.05 * HH]], front: true, fist: true };
      case "belly": return { pts: [s, [X(8), s[1] + 0.45 * HH], [tcx + side * 0.22 * T.a, torsoBot - 0.35 * HH]], front: true };
      case "lap": return { pts: [s, [X(6), s[1] + 0.5 * HH], [tcx + side * 0.3 * T.a, torsoBot - 0.12 * HH]], front: true };
      case "chin": return { pts: [s, [X(14), s[1] + 0.3 * HH], [cx + side * 0.35 * H.a, hc + 0.85 * H.b]], front: true };
      case "cheek": return { pts: [s, [X(16), s[1] + 0.05 * HH], [cx + side * (H.a + 2 * u), hc + 0.25 * H.b]] };
      case "cross": return { pts: [s, [X(2), s[1] + 0.38 * HH], [tcx - side * 0.45 * T.a, s[1] + 0.32 * HH]], front: true };
      case "reach": return { pts: [s, [X(36), s[1] + 0.05 * HH], [X(70), s[1] + 0.02 * HH]] };
      case "sneak": return { pts: [s, [X(24), s[1] + 0.1 * HH], [X(34), s[1] - 0.12 * HH]] };
      case "hold": return { pts: [s, [X(6), s[1] + 0.38 * HH], [tcx + side * 0.35 * T.a, s[1] + 0.5 * HH]], front: true };
      default: return { pts: [s, [X(4), s[1] + 0.48 * HH], [X(3), chin + 1.04 * HH]] };
    }
  };
  const arms = [arm(-1, L), arm(1, R)];
  const handCol = skin;
  const drawArm = (a) => {
    p.stroke(curve(a.pts[0], a.pts[1], a.pts[2]), 9 * u + 2.4 * ow / 5, INK);
    p.stroke(curve(a.pts[0], a.pts[1], a.pts[2]), 9 * u, armCol);
    const [hx, hy] = a.pts[2];
    p.ell(hx, hy, 6.2 * u, 6.2 * u, handCol, 2.2 * u);
    if (a.finger) { const dx = a.pts[2][0] - a.pts[1][0], dy = a.pts[2][1] - a.pts[1][1], l = Math.hypot(dx, dy); p.stroke([[hx, hy], [hx + dx / l * 15 * u, hy + dy / l * 15 * u]], 3.4 * u + 2, INK); p.stroke([[hx, hy], [hx + dx / l * 15 * u, hy + dy / l * 15 * u]], 3.4 * u, handCol); }
  };
  for (const a of arms) if (!a.front) drawArm(a);
  // body: a long robe (thobe / abaya / galabiya) or a tunic over trousers
  const sway = step ? 8 * u * Math.sin(Math.PI * 2 * step) : 0;
  if (robe) {
    const hem = sit ? sole - 0.16 * HH : sole - (Tt.fem ? 0.2 : 0.34) * HH - bob * HH;
    const rp = robePts(tcx, chin + 0.04 * HH, hem, 0.82 * T.a, (Tt.fem ? 1.25 : 1.05) * T.a * (Tt.stout ? 1.12 : 1), 1, sway);
    p.gradFill(rp, top, mul(top, [0.72, 0.73, 0.82]), light);
    if (O.pattern === "stripes") stripes(p, rp, mul(top, [0.75, 0.75, 0.82]), tcx - 1.5 * T.a, tcx + 1.5 * T.a, 22 * u, 5 * u);
    if (!Tt.fem) p.stroke([[tcx + 3 * u * facing, chin + 0.12 * HH], [tcx + 3 * u * facing, chin + 0.62 * HH]], 2 * u, mul(top, [0.62, 0.62, 0.7]));
    if (Tt.fem) p.clip(rp, () => p.band([[tcx - 1.3 * T.a, torsoBot - 0.2 * HH], [tcx + 1.3 * T.a, torsoBot - 0.2 * HH]], mul(top, [0.7, 0.7, 0.8]), 0.05 * HH, 0));
    p.inkRing(rp, ow, thick);
  } else {
    const sk = [[tcx - 0.94 * T.a, torsoBot - 0.2 * HH], [tcx + 0.94 * T.a, torsoBot - 0.2 * HH], [tcx + 1.02 * T.a, torsoBot + 0.18 * HH], [tcx - 1.02 * T.a, torsoBot + 0.18 * HH]];
    p.gradFill(sk, top, mul(top, SH_CLOTH), light); p.poly(sk, null, ow * 0.8);
    p.gradFill(tp, top, mul(top, SH_CLOTH), light);
    if (O.pattern === "stripes") stripes(p, tp, mul(top, [0.72, 0.72, 0.8]), tcx - 1.5 * T.a, tcx + 1.5 * T.a, 20 * u, 5 * u);
    p.clip(tp, () => p.band([[tcx - 1.4 * T.a, torsoBot - 0.22 * HH], [tcx + 1.4 * T.a, torsoBot - 0.22 * HH]], "#5a3b2a", 0.05 * HH, 1.2 * u));
    p.inkRing(tp, ow, thick);
  }
  for (const a of arms) if (a.front) drawArm(a);
  // ---- head ----
  const [cpx, cpy] = rotAbout([cx, chin], rad(tilt), [cx, hipY]);
  const Ah = tilt + headTilt;
  p.rot = Ah ? [rad(Ah), cx, chin, cpx - cx, cpy - chin] : null;
  const hk = O.head || (Tt.fem ? "scarf" : "hair"), hcol = O.head_color || (hk === "ghutra" ? "#ffffff" : hk === "scarf" ? "#3b2f4a" : hk === "turban" ? "#f1ece0" : "#2b211c");
  if (hk === "ghutra") ghutraBehind(p, H, cx, hc, hcol, light, thick, ow);
  if (hk === "scarf") hijabBehind(p, H, cx, hc, hcol, light, thick, ow);
  const hp = blobPts(cx, hc, H);
  p.shadedFill(hp, skin, mul(skin, SH_SKIN), light, H.a);
  p.inkRing(hp, ow, thick);
  if (hk === "hair") hatOn(p, { hat: "hair", hair: hairCol, jacket: top }, hp, H, cx, hc, light, seed, facing, false);
  else if (hk === "cap") hatOn(p, { hat: "cap", cap: hcol, jacket: top }, hp, H, cx, hc, light, seed, facing, false);
  else if (hk === "beanie") beanie(p, hp, H, cx, hc, hcol, light, thick, ow, u);
  else if (hk === "turban") turban(p, H, cx, hc, hcol, light, thick, ow, u);
  else if (hk === "ghutra") ghutraTop(p, H, cx, hc, hcol, light, thick, ow, u);
  else if (hk === "scarf") hijabFront(p, H, cx, hc, hcol, light, thick, ow, u);
  else if (Tt.old) for (const s of [-1, 1]) p.ell(cx + s * 0.92 * H.a, hc - 0.05 * H.b, 0.2 * H.a, 0.3 * H.b, "#ece9e3", 3 * u);
  const beardCol = Tt.old ? "#f1eee8" : hairCol;
  if (ex.includes("beard")) {
    const bd = blobPts(cx + 6 * u * facing, hc + 1.02 * H.b, { a: 0.7 * H.a, b: 0.56 * H.b, nTop: 2.6, nBot: 1.6, egg: -0.3, asym: 0, rot: 0, noise: 0.02, seed: seed + 4 });
    p.shadedFill(bd, beardCol, mul(beardCol, [0.82, 0.82, 0.9]), light, 0.6 * H.a, 0.3);
    p.inkRing(bd, ow * 0.8, thick);
  }
  let F = exprOf(expr);
  if (talk > 0.15) F = talkFace(F, talk);
  faceFront(p, cx, hc, W, F, facing, look, lid, hk === "ghutra" || hk === "turban", skin, ex.includes("mustache") || ex.includes("beard") ? beardCol : undefined, Tt.stout);
  if (Tt.old) for (const s of [-1, 1]) p.stroke([[cx + 7 * u * facing + s * 22 * u, hc + 6 * u], [cx + 7 * u * facing + s * 28 * u, hc + 12 * u]], 1.6 * u);
  if (ex.includes("glasses")) { for (const s of [-1, 1]) p.ell(cx + 7 * u * facing + s * 13 * u, hc, 11 * u, 10 * u, null, 2.6 * u); p.stroke([[cx + 7 * u * facing - 2 * u, hc - 2 * u], [cx + 7 * u * facing + 2 * u, hc - 2 * u]], 2.4 * u); }
  if (ex.includes("mask")) p.poly(rrect(cx - 0.98 * H.a, hc - 12 * u, cx + 0.98 * H.a, hc + 9 * u, 8 * u), "#1c1a22", 2 * u), [-1, 1].forEach((s) => p.ell(cx + 7 * u * facing + s * 13 * u, hc - 1 * u, 7 * u, 5 * u, "#ffffff", 0)), [-1, 1].forEach((s) => p.dot(cx + 7 * u * facing + s * 13 * u, hc - 1 * u, 3 * u));
  if (ex.includes("bandage")) p.band([[cx - 0.9 * H.a, hc - 0.55 * H.b], [cx + 0.7 * H.a, hc - 0.85 * H.b]], "#f4efe4", 12 * u, 1.8 * u, "round");
  if (ex.includes("crown")) crown(p, H, cx, hc, u);
  if (ex.includes("tear")) p.ell(cx + 7 * u * facing + 15 * u, hc + 14 * u, 3.5 * u, 5.5 * u, "#8fd0ff", 1.6 * u);
  if (ex.includes("sweat")) p.ell(cx + 1.02 * H.a, hc - 0.4 * H.b, 5 * u, 8 * u, "#9fd4ff", 2 * u);
  if (expr === "sparkle") for (const [x, y] of [[-1.25, -0.8], [1.3, -0.5], [1.15, -1.05]]) {
    const sx = cx + x * H.a, sy = hc + y * H.b, r = 11 * u, pts = [];
    for (let k = 0; k < 8; k++) { const rr = k % 2 ? r * 0.35 : r, a = rad(k * 45 - 90); pts.push([sx + rr * Math.cos(a), sy + rr * Math.sin(a)]); }
    p.poly(pts, "#ffe36a", 2 * u);
  }
  p.rot = null;
  for (const a of arms) if (a.fist) p.ell(a.pts[2][0], a.pts[2][1], 7.5 * u, 7 * u, handCol, 2.6 * u);
};
/** head centre in design units for a type (for bubbles above heads) */
export const headTop = (type, seed = 3, sit = false) => {
  const Tt = TYPE[type] || TYPE.man, H = headBlob(seed, Tt.a, 0), HH = 2 * H.b;
  const torsoBot = sit ? 975 - 0.42 * HH : 975 - Tt.legs * HH;
  return torsoBot - Tt.torso * HH - 2 * H.b;
};

/** rukn arms -> [left pose, right pose] */
export const ARMS = { rest: ["hang", "hang"], talk: ["hang", "talk"], raise: ["up", "up"], surrender: ["open", "open"], sneak: ["sneak", "sneak"],
  cross: ["cross", "cross"], point: ["hang", "point"], cheeks: ["cheek", "cheek"], angry: ["fist", "fist"], give: ["hang", "reach"],
  hold: ["hold", "hold"], think: ["cross", "chin"], lap: ["lap", "lap"], wave: ["hang", "wave"] };

// ---------------- the holy light: prophets, messengers, angels and companions are never drawn, only light ----------------
export const lightFigure = (p, t = 0) => {
  const g = p.g; g.save();
  const cx = 300, top = 150, bot = 975, w = 150;
  // soft column the size of a person, with a brighter core and gentle rays
  for (let k = 0; k < 6; k++) {
    const s = 1 + k * 0.17, a = 0.2 - k * 0.028;
    const gr = g.createRadialGradient(cx, (top + bot) / 2, 10, cx, (top + bot) / 2, (bot - top) * 0.55 * s);
    gr.addColorStop(0, `rgba(255,252,235,${a * 2.2})`); gr.addColorStop(0.5, `rgba(255,240,190,${a})`); gr.addColorStop(1, "rgba(255,230,170,0)");
    g.fillStyle = gr; g.beginPath(); g.ellipse(cx, (top + bot) / 2, Math.min(290, w * s * 0.9), Math.min(470, (bot - top) * 0.5 * s * 0.92), 0, 0, Math.PI * 2); g.fill();
  }
  const core = g.createLinearGradient(cx - w, 0, cx + w, 0);
  core.addColorStop(0, "rgba(255,255,250,0)"); core.addColorStop(0.5, "rgba(255,255,250,.95)"); core.addColorStop(1, "rgba(255,255,250,0)");
  g.fillStyle = core; g.beginPath(); g.ellipse(cx, (top + bot) / 2, w * 0.62, (bot - top) * 0.48, 0, 0, Math.PI * 2); g.fill();
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2 + t * 0.4, r0 = 110, r1 = 230 + 30 * Math.sin(t * 2 + i);
    g.strokeStyle = `rgba(255,246,210,${0.18 + 0.08 * Math.sin(t * 3 + i)})`; g.lineWidth = 16; g.lineCap = "round";
    g.beginPath(); g.moveTo(cx + Math.cos(a) * r0 * 0.9, 560 + Math.sin(a) * r0 * 1.5); g.lineTo(cx + Math.cos(a) * Math.min(r1, 270), 560 + Math.sin(a) * Math.min(r1 * 1.5, 400)); g.stroke();
  }
  g.restore();
};

// ---------------- animals (side view, facing right) on a wide card: design 1000 x 600, ground at y = 585 ----------------
const legsAt = (p, xs, top, bot, w, col, ph = 0) => xs.forEach((x, i) => {
  const sw = ph ? 18 * Math.sin(Math.PI * 2 * (ph + (i % 2) * 0.5)) : 0;
  p.stroke([[x, top], [x + sw, bot]], w + 6, INK); p.stroke([[x, top], [x + sw, bot]], w, col);
  p.stroke([[x + sw - 4, bot], [x + sw + 10, bot]], w + 4, INK);
});
const eyeDot = (p, x, y, r = 7) => { p.ell(x, y, r * 1.9, r * 1.9, "#ffffff", 3); p.dot(x + 2, y + 1, r); };
export const animal = (p, kind, opts = {}) => {
  const { ph = 0, seed = 1, eat = 0, light = rad(-120) } = opts, thick = thickAngle(light), ow = 9;
  const body = (cx, cy, a, b, col, extra = {}) => { const pts = blobPts(cx, cy, { a, b, nTop: 2.2, nBot: 2.4, egg: 0, asym: 0.04, rot: 0, noise: 0.01, seed, ...extra }); p.shadedFill(pts, col, mul(col, [0.75, 0.75, 0.84]), light, a, 0.4); p.inkRing(pts, ow, thick); return pts; };
  switch (kind) {
    case "camel": {
      const col = "#d2a26a";
      legsAt(p, [330, 380, 610, 660], 400, 585, 20, mix(col, INK, 0.25), ph);
      p.stroke(curve([680, 340], [760, 250], [790, 160 + eat * 120]), 54 + 10, INK); p.stroke(curve([680, 340], [760, 250], [790, 160 + eat * 120]), 54, col);
      body(500, 360, 220, 90, col);
      const hump = blobPts(470, 270, { a: 110, b: 80, nTop: 2, nBot: 3, egg: 0.1, asym: 0, rot: 0, noise: 0.01, seed });
      p.shadedFill(hump, col, mul(col, [0.75, 0.75, 0.84]), light, 110, 0.4); p.inkRing(hump, ow, thick);
      const hy = 150 + eat * 120;
      body(830, hy, 66, 38, col, { rot: rad(8) });
      eyeDot(p, 838, hy - 12, 6); p.stroke([[880, hy + 12], [892, hy + 6]], 5);
      p.ell(790, hy - 36, 10, 16, col, 5);
      p.stroke(curve([285, 330], [250, 380], [262, 450]), 12, INK);
      return;
    }
    case "horse": {
      const col = ["#8a5a3a", "#5e3b26", "#c9b9a6", "#3a2a22"][seed % 4];
      legsAt(p, [330, 380, 610, 660], 390, 585, 22, mix(col, INK, 0.2), ph);
      p.stroke(curve([300, 330], [230, 380], [250, 470]), 34, "#2b1f1a");
      body(490, 340, 210, 85, col);
      p.stroke(curve([660, 320], [720, 240], [760, 170 + eat * 120]), 74, INK); p.stroke(curve([660, 320], [720, 240], [760, 170 + eat * 120]), 64, col);
      const hy = 170 + eat * 130;
      body(800, hy + 20, 70, 40, col, { rot: rad(30) });
      p.stroke(curve([700, 200], [660, 260], [650, 330]), 22, "#2b1f1a");
      eyeDot(p, 790, hy, 6); p.ell(760, hy - 38, 10, 18, col, 5);
      return;
    }
    case "cow": {
      const col = "#f4efe6";
      legsAt(p, [330, 380, 610, 660], 390, 585, 24, "#d8d0c4", ph);
      const b = body(500, 340, 220, 100, col);
      p.clip(b, () => { p.ell(430, 300, 60, 40, "#2a2226", 0); p.ell(590, 380, 50, 36, "#2a2226", 0); p.ell(350, 400, 30, 26, "#2a2226", 0); });
      p.inkRing(b, ow, thick);
      const hy = 290 + eat * 120;
      body(760, hy, 76, 62, col);
      p.ell(790, hy + 34, 44, 28, "#f2b8b0", 6); p.dot(780, hy + 34, 5); p.dot(804, hy + 34, 5);
      eyeDot(p, 760, hy - 14, 7);
      p.stroke(curve([720, hy - 52], [700, hy - 86], [730, hy - 96]), 12, "#efe4c8"); p.stroke(curve([790, hy - 52], [810, hy - 86], [784, hy - 96]), 12, "#efe4c8");
      p.stroke(curve([282, 320], [250, 380], [262, 470]), 10, INK);
      return;
    }
    case "sheep": {
      legsAt(p, [400, 440, 570, 610], 420, 585, 16, "#2a2226", ph);
      const pts = []; for (let i = 0; i < 28; i++) { const a = (i / 28) * Math.PI * 2, r = 1 + 0.12 * Math.cos(i * 2.2 + seed); pts.push([500 + 150 * r * Math.cos(a), 360 + 95 * r * Math.sin(a)]); }
      p.shadedFill(pts, "#f6f1e6", "#d6cfc0", light, 150, 0.4); p.inkRing(pts, ow, thick);
      p.clip(pts, () => { for (let i = 0; i < 10; i++) p.arc(420 + (i % 5) * 40, 320 + Math.floor(i / 5) * 60, 22, 18, 200, 340, 3, "#cfc6b4"); });
      const hy = 330 + eat * 110;
      body(668, hy, 50, 40, "#2f2a2e"); p.ell(632, hy - 34, 18, 10, "#2f2a2e", 6, 0, 360, -20);
      eyeDot(p, 680, hy - 6, 6);
      return;
    }
    case "goat": {
      const col = ["#b88c5a", "#e8e0d4", "#5a4a40"][seed % 3];
      legsAt(p, [420, 455, 580, 615], 410, 585, 14, mix(col, INK, 0.3), ph);
      body(510, 360, 130, 70, col);
      const hy = 290 + eat * 120;
      p.stroke([[620, 340], [650, hy + 20]], 38, INK); p.stroke([[620, 340], [650, hy + 20]], 30, col);
      body(680, hy, 48, 36, col, { rot: rad(20) });
      p.stroke(curve([660, hy - 30], [640, hy - 80], [610, hy - 86]), 10, "#6b5a48");
      p.stroke(curve([712, hy + 24], [716, hy + 54], [706, hy + 70]), 10, mix(col, INK, 0.4));
      eyeDot(p, 690, hy - 8, 6);
      p.stroke(curve([382, 330], [360, 300], [372, 282]), 10, INK);
      return;
    }
    case "dog": {
      const col = ["#c48a4a", "#e8dcc8", "#3a3230"][seed % 3];
      legsAt(p, [430, 460, 560, 590], 450, 585, 14, mix(col, INK, 0.25), ph);
      p.stroke(curve([392, 420], [350, 380], [360, 330 + 20 * Math.sin(ph * 20)]), 14, INK);
      body(500, 420, 110, 52, col);
      body(630, 360, 56, 50, col);
      p.ell(600, 340, 20, 36, mix(col, INK, 0.3), 6, 0, 360, 20);
      p.ell(684, 378, 20, 14, "#2a2226", 4); eyeDot(p, 640, 346, 6);
      return;
    }
    case "cat": {
      const col = ["#e8a04a", "#5a5250", "#f2eee6"][seed % 3];
      legsAt(p, [450, 470, 550, 570], 480, 585, 11, mix(col, INK, 0.25), ph);
      p.stroke(curve([418, 460], [370, 400], [392, 330]), 12, INK);
      body(500, 455, 90, 42, col);
      body(600, 400, 46, 40, col);
      for (const x of [576, 620]) p.poly([[x - 14, 372], [x, 340], [x + 12, 374]], col, 6);
      eyeDot(p, 590, 398, 5); eyeDot(p, 616, 398, 5);
      return;
    }
    case "bird": {
      const col = ["#3a3a48", "#d6553a", "#4a7ab8"][seed % 3], flap = Math.sin(ph * Math.PI * 2);
      body(500, 300, 60, 42, col);
      p.poly([[480, 290], [420, 250 - 60 * flap], [520, 280]], mix(col, "#ffffff", 0.2), 6);
      p.poly([[556, 296], [590, 304], [556, 312]], "#f2b23a", 5);
      eyeDot(p, 534, 290, 5);
      return;
    }
  }
};
export const ANIMAL_SCALE = { camel: 1.15, horse: 1.05, cow: 0.85, sheep: 0.52, goat: 0.5, dog: 0.42, cat: 0.3, bird: 0.22 };

// ---------------- bubbles and icons ----------------
const ICON = {
  heart: (p, x, y, s) => { const pts = []; for (let i = 0; i <= 40; i++) { const t = (i / 40) * Math.PI * 2; pts.push([x + s * 16 * Math.sin(t) ** 3 / 16, y - s * (13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) / 16]); } p.poly(pts, "#e2404a", 6); },
  coin: (p, x, y, s) => { p.ell(x, y, s, s, GOLD, 6); p.ell(x, y, s * 0.6, s * 0.6, null, 4); },
  money: (p, x, y, s) => { for (const [dx, dy] of [[-0.5, 0.3], [0.5, 0.3], [0, -0.3]]) { p.ell(x + dx * s, y + dy * s, s * 0.55, s * 0.55, GOLD, 5); } },
  house: (p, x, y, s) => { p.poly([[x - s, y + s * 0.8], [x + s, y + s * 0.8], [x + s, y - s * 0.1], [x - s, y - s * 0.1]], "#e8c99a", 5); p.poly([[x - s * 1.2, y - s * 0.05], [x, y - s], [x + s * 1.2, y - s * 0.05]], "#b5523a", 5); p.poly([[x - s * 0.2, y + s * 0.8], [x + s * 0.2, y + s * 0.8], [x + s * 0.2, y + s * 0.3], [x - s * 0.2, y + s * 0.3]], "#6b4228", 4); },
  idea: (p, x, y, s) => { p.ell(x, y - s * 0.2, s * 0.8, s * 0.85, "#ffe36a", 6); p.poly([[x - s * 0.35, y + s * 0.6], [x + s * 0.35, y + s * 0.6], [x + s * 0.3, y + s * 0.95], [x - s * 0.3, y + s * 0.95]], "#aab0b8", 5); },
  question: (p, x, y, s) => { p.arc(x, y - s * 0.4, s * 0.55, s * 0.5, 190, 400, s * 0.3, INK); p.stroke([[x + s * 0.1, y + s * 0.1], [x, y + s * 0.35]], s * 0.3); p.dot(x, y + s * 0.85, s * 0.18); },
  moon: (p, x, y, s) => { p.ell(x, y, s, s, "#ffe9a8", 6); p.ell(x + s * 0.45, y - s * 0.3, s * 0.8, s * 0.8, "#ffffff", 0); },
  sea: (p, x, y, s) => { for (let k = 0; k < 3; k++) p.arc(x - s + k * s, y, s * 0.5, s * 0.35, 180, 360, s * 0.2, "#3a8fd0"); },
  storm: (p, x, y, s) => { p.ell(x, y - s * 0.3, s * 1.1, s * 0.6, "#8a95a8", 6); p.poly([[x - s * 0.1, y], [x + s * 0.3, y], [x, y + s * 0.5], [x + s * 0.35, y + s * 0.5], [x - s * 0.25, y + s * 1.2], [x, y + s * 0.65], [x - s * 0.35, y + s * 0.65]], "#ffd84a", 4); },
  food: (p, x, y, s) => { p.ell(x, y + s * 0.3, s * 1.1, s * 0.35, "#f4efe4", 5); p.ell(x - s * 0.3, y, s * 0.4, s * 0.35, "#d6703a", 5); p.ell(x + s * 0.3, y - s * 0.05, s * 0.38, s * 0.33, "#9ac24a", 5); },
  family: (p, x, y, s) => { for (const [dx, k] of [[-0.6, 1], [0.6, 1], [0, 0.7]]) { p.ell(x + dx * s, y - s * 0.3 * k, s * 0.3 * k, s * 0.3 * k, "#f6d7bd", 4); p.poly([[x + dx * s - s * 0.35 * k, y + s * 0.8], [x + dx * s + s * 0.35 * k, y + s * 0.8], [x + dx * s + s * 0.25 * k, y + s * 0.05], [x + dx * s - s * 0.25 * k, y + s * 0.05]], ["#4a7ab8", "#c25a7a", "#e8a04a"][Math.round(dx + 1)] || "#4a7ab8", 4); } },
};
const animalIcon = (kind) => (p, x, y, s) => { const g = p.g; g.save(); g.translate(x - s * 1.6, y - s * 1.2); g.scale(s / 200, s / 200); animal(p, kind === "flock" ? "sheep" : kind); g.restore(); };
for (const k of ["sheep", "goat", "cow", "camel", "horse", "flock"]) ICON[k] = animalIcon(k);
ICON.heart_sheep = (p, x, y, s) => { ICON.heart(p, x - s * 0.5, y, s * 0.7); ICON.sheep(p, x + s * 0.6, y + s * 0.1, s * 0.6); };
export const drawIcon = (p, kind, x, y, s) => (ICON[kind] || ICON.question)(p, x, y, s);

/** bubbles on a 600 x 600 card. kind: speech | thought | question | exclaim | hearts | dizzy | sweat */
export const bubble = (p, kind, opts = {}) => {
  const { text = "", icon = "idea", t = 0, side = 1 } = opts, g = p.g;
  if (kind === "speech") {
    const pts = rrect(40, 90, 560, 400, 70); p.poly(pts, "#ffffff", 12);
    p.poly([[300 - 60 * side, 392], [300 - 130 * side, 520], [300 + 10 * side, 394]], "#ffffff", 0);
    p.stroke([[300 - 60 * side, 398], [300 - 130 * side, 520], [300 + 10 * side, 398]], 12);
    if (globalThis.DRAW_TEXT) globalThis.DRAW_TEXT(g, text, 300, 245, { size: 120, color: "#241726", maxW: 470 });
  } else if (kind === "thought") {
    const pts = []; for (let i = 0; i < 40; i++) { const a = (i / 40) * Math.PI * 2, r = 1 + 0.08 * Math.cos(a * 8); pts.push([300 + 240 * r * Math.cos(a), 230 + 170 * r * Math.sin(a)]); }
    p.poly(pts, "#ffffff", 12);
    for (const [x, y, r] of [[230 - 0 * side, 445, 34], [200, 520, 20]]) p.ell(300 + (x - 300) * side, y, r, r, "#ffffff", 10);
    drawIcon(p, icon, 300, 240, 80);
  } else if (kind === "question" || kind === "exclaim") {
    const s = 1 + 0.08 * Math.sin(t * 10), gg = g; gg.save(); gg.translate(300, 300); gg.scale(s, s); gg.translate(-300, -300);
    if (kind === "question") { p.arc(300, 200, 90, 80, 190, 400, 44, "#ffffff"); p.arc(300, 200, 90, 80, 190, 400, 26, INK); p.stroke([[318, 280], [300, 360]], 44, "#ffffff"); p.stroke([[318, 282], [300, 356]], 26); p.dot(300, 450, 30, "#ffffff"); p.dot(300, 450, 20); }
    else { p.poly([[262, 90], [338, 90], [318, 360], [282, 360]], "#ffd84a", 14); p.ell(300, 450, 34, 34, "#ffd84a", 14); }
    gg.restore();
  } else if (kind === "hearts") {
    for (let i = 0; i < 3; i++) { const k = (t * 0.6 + i / 3) % 1; ICON.heart(p, 220 + i * 80 + 20 * Math.sin(k * 6), 480 - k * 360, 40 + 20 * (1 - k)); }
  } else if (kind === "dizzy") {
    g.save(); g.translate(90, 200); fxStars(p, t); g.restore();
  } else if (kind === "stars") {
    for (let i = 0; i < 3; i++) { const k = (t * 0.5 + i / 3) % 1, x = 200 + i * 100, y = 460 - k * 300, r = 46 * (1 - 0.4 * k), pts = [];
      for (let j = 0; j < 10; j++) { const rr = j % 2 ? r * 0.42 : r, a2 = rad(j * 36 - 90); pts.push([x + rr * Math.cos(a2), y + rr * Math.sin(a2)]); }
      p.poly(pts, "#ffd84a", 8); }
  } else if (kind === "sweat") {
    p.ell(300, 300 + 40 * (t % 1), 40, 64, "#9fd4ff", 10);
  }
};

/** dust cloud puff (k 0..1 growth), for fights */
export const fxDust = (p, k, col = "#e8dcc4") => {
  const g = p.g; g.save(); g.globalAlpha = Math.max(0, 1 - k * k * 0.6);
  for (let i = 0; i < 7; i++) { const a = i / 7 * Math.PI * 2, r = 90 + 150 * k; p.ell(300 + Math.cos(a) * r, 620 + Math.sin(a) * r * 0.6, 120 + 60 * k, 100 + 50 * k, col, 12); }
  p.ell(300, 620, 170 + 110 * k, 140 + 80 * k, col, 0);
  g.restore();
};
