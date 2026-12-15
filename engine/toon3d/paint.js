// Canvas2D painted textures (our own). All deterministic.
import * as THREE from './lib/three.module.js';

export const rng = (seed) => { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };
// Arabic text. The font loads before any painter runs (top-level await holds main.js back),
// otherwise the first signs are painted in a fallback font or as empty boxes.
export const AR_FONT = 'ArabicDisplay';
try { await document.fonts.load(`64px "${AR_FONT}"`, 'ابجد'); } catch (e) { console.log('Arabic font failed: ' + e); }
export const hasArabic = (t) => /[\u0600-\u06FF]/.test(t);
/** Set up a canvas for one line. Arabic must be drawn as a whole string: letter-by-letter breaks the joins. */
function textStyle(g, text, size, font) {
  const ar = hasArabic(text);
  g.direction = ar ? 'rtl' : 'ltr';
  g.font = font || (ar ? `${size}px "${AR_FONT}"` : `bold ${size}px DejaVu Serif, serif`);
  g.textBaseline = 'middle'; g.textAlign = 'center'; g.lineJoin = 'round';
  if ('letterSpacing' in g) g.letterSpacing = '0px';
}
/** One line of text, centred on x,y. Works for Arabic and Latin. Shrinks to fit maxW. */
export function drawText(g, text, x, y, { size = 72, color = '#2b2118', stroke = null, strokeWidth = 0, maxW = 0, font = null } = {}) {
  g.save(); textStyle(g, text, size, font);
  if (maxW && g.measureText(text).width > maxW) { size = Math.floor(size * maxW / g.measureText(text).width); textStyle(g, text, size, font); }
  if (stroke) { g.lineWidth = strokeWidth; g.strokeStyle = stroke; g.strokeText(text, x, y); }
  g.fillStyle = color; g.fillText(text, x, y); g.restore(); return size;
}
/** Carved or engraved line, as in helmetInside, but keeping Arabic letters joined. */
export function carvedText(g, text, x, y, size = 110) {
  g.save(); textStyle(g, text, size);
  g.fillStyle = '#d6cdbd'; g.fillText(text, x + 3, y + 4);
  g.fillStyle = '#16120f'; g.fillText(text, x, y);
  g.fillStyle = 'rgba(70,60,50,.9)'; g.fillText(text, x - 2, y - 3); g.restore();
}
/** A sign, label, newspaper headline or price tag. Lines split on \n. Returns a canvas for tex(). */
export function signCanvas(text, { w = 1024, h = 512, bg = '#f4e7c8', color = '#2b2118', border = '#2b2118', size = 150 } = {}) {
  const [c, g] = cv(w, h);
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  if (border) { g.strokeStyle = border; g.lineWidth = Math.round(h * 0.035); g.strokeRect(g.lineWidth, g.lineWidth, w - 2 * g.lineWidth, h - 2 * g.lineWidth); }
  const lines = text.split('\n'), step = h * 0.8 / lines.length;
  lines.forEach((t, i) => drawText(g, t, w / 2, h * 0.1 + step * (i + 0.5), { size: Math.min(size, step * 0.92), color, maxW: w * 0.86 }));
  return c;
}

const cv = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };
export const tex = (c, rx = 1, ry = 1) => {
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
};
const hsl = (h, s, l, a = 1) => `hsla(${h},${s}%,${l}%,${a})`;
const speckle = (g, w, h, r, n, cols, rad = [1, 3]) => { for (let i = 0; i < n; i++) { g.fillStyle = cols[(r() * cols.length) | 0]; g.beginPath(); g.ellipse(r() * w, r() * h, rad[0] + r() * rad[1], rad[0] + r() * rad[1] * 0.7, r() * 3, 0, 7); g.fill(); } };

export function planks(seed = 1, rot = 0) {
  const [c, g] = cv(512, 512), r = rng(seed), n = 8, w = 512 / n;
  for (let i = 0; i < n; i++) {
    const L = 52 + r() * 10, H = 30 + r() * 6;
    g.fillStyle = hsl(H, 42, L); g.fillRect(i * w, 0, w, 512);
    for (let k = 0; k < 14; k++) { g.strokeStyle = hsl(H - 4, 40, L - 10 - r() * 8, 0.5); g.lineWidth = 1 + r() * 2; g.beginPath(); const x = i * w + 4 + r() * (w - 8); g.moveTo(x, 0); g.bezierCurveTo(x + r() * 6 - 3, 170, x + r() * 6 - 3, 340, x + r() * 4 - 2, 512); g.stroke(); }
    const cut = r() * 512; g.fillStyle = 'rgba(40,24,14,.9)'; g.fillRect(i * w, cut, w, 4);
    for (const y of [cut - 18, cut + 18]) { g.fillStyle = '#2b2620'; g.beginPath(); g.arc(i * w + w * 0.3, y, 2.6, 0, 7); g.arc(i * w + w * 0.7, y, 2.6, 0, 7); g.fill(); }
    g.fillStyle = 'rgba(30,18,10,.95)'; g.fillRect(i * w, 0, 3, 512);
    if (r() < 0.5) { g.fillStyle = hsl(H, 40, L - 16, .8); g.beginPath(); g.ellipse(i * w + w / 2, r() * 512, 5, 9, 0, 0, 7); g.fill(); }
  }
  return c;
}
export function beam(seed = 2, base = [30, 40, 40]) {
  const [c, g] = cv(256, 512), r = rng(seed);
  g.fillStyle = hsl(base[0], base[1], base[2]); g.fillRect(0, 0, 256, 512);
  for (let k = 0; k < 40; k++) { g.strokeStyle = hsl(base[0] - 3, base[1], base[2] - 8 - r() * 10, .45); g.lineWidth = 1 + r() * 3; g.beginPath(); const x = r() * 256; g.moveTo(x, 0); g.bezierCurveTo(x + 8, 170, x - 8, 340, x + r() * 10 - 5, 512); g.stroke(); }
  return c;
}
/** rotting pile: wet dark lower part, moss, rot holes, pale fungus streaks */
export function rotten(seed = 3) {
  const [c, g] = cv(256, 1024), r = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, 1024); gr.addColorStop(0, '#6b4a2e'); gr.addColorStop(0.45, '#4f3722'); gr.addColorStop(0.8, '#33281c'); gr.addColorStop(1, '#22231a');
  g.fillStyle = gr; g.fillRect(0, 0, 256, 1024);
  for (let k = 0; k < 50; k++) { g.strokeStyle = `rgba(20,12,6,${.3 + r() * .4})`; g.lineWidth = 1 + r() * 3; g.beginPath(); const x = r() * 256; g.moveTo(x, 0); g.bezierCurveTo(x + 10, 300, x - 10, 700, x + r() * 10 - 5, 1024); g.stroke(); }
  // moss bands near the water line and patches
  for (let i = 0; i < 260; i++) { const y = 650 + Math.pow(r(), 0.6) * 374; g.fillStyle = hsl(85 + r() * 25, 45, 26 + r() * 14, .85); g.beginPath(); g.ellipse(r() * 256, y, 4 + r() * 12, 3 + r() * 6, 0, 0, 7); g.fill(); }
  for (let i = 0; i < 70; i++) { g.fillStyle = hsl(95, 40, 30 + r() * 10, .8); g.beginPath(); g.ellipse(r() * 256, r() * 650, 3 + r() * 8, 2 + r() * 5, 0, 0, 7); g.fill(); }
  // rot holes with cracks
  for (let i = 0; i < 9; i++) {
    const x = r() * 256, y = 200 + r() * 760, w = 10 + r() * 26, h = 18 + r() * 50;
    g.fillStyle = '#120c08'; g.beginPath(); g.ellipse(x, y, w, h, 0, 0, 7); g.fill();
    g.strokeStyle = '#8a6a48'; g.lineWidth = 3; g.beginPath(); g.ellipse(x - 2, y - 2, w, h, 0, 3.6, 5.6); g.stroke();
    g.strokeStyle = '#120c08'; g.lineWidth = 2.5; g.beginPath(); g.moveTo(x, y - h); g.lineTo(x + 6, y - h - 40 - r() * 60); g.moveTo(x, y + h); g.lineTo(x - 5, y + h + 30 + r() * 50); g.stroke();
  }
  // pale fungus spots
  for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(226,214,180,${.5 + r() * .4})`; g.beginPath(); g.ellipse(r() * 256, 150 + r() * 700, 2 + r() * 4, 2 + r() * 3, 0, 0, 7); g.fill(); }
  return c;
}
export function stone(seed = 4, hue = 36, sat = 14, lig = 66, bw = 128, bh = 64) {
  const [c, g] = cv(512, 512), r = rng(seed);
  g.fillStyle = '#4a4238'; g.fillRect(0, 0, 512, 512);
  for (let row = 0; row < 512 / bh; row++) for (let col = -1; col < 512 / bw + 1; col++) {
    const x = col * bw + (row % 2) * bw / 2, y = row * bh, L = lig - 6 + r() * 12;
    g.fillStyle = hsl(hue + r() * 8 - 4, sat, L); g.beginPath(); g.roundRect(x + 3, y + 3, bw - 6, bh - 6, 6); g.fill();
    g.fillStyle = hsl(hue, sat, L + 7, .6); g.fillRect(x + 6, y + 5, bw - 14, 5);
    g.fillStyle = hsl(hue, sat, L - 12, .5); g.fillRect(x + 6, y + bh - 10, bw - 12, 5);
    speckle(g, 0, 0, r, 0, ['#000']);
    for (let k = 0; k < 6; k++) { g.fillStyle = hsl(hue, sat, L - 8 - r() * 8, .6); g.beginPath(); g.ellipse(x + r() * bw, y + r() * bh, 2 + r() * 5, 1 + r() * 3, 0, 0, 7); g.fill(); }
  }
  return c;
}
export function mossy(c0, seed = 5, amt = 1) {
  const [c, g] = cv(c0.width, c0.height), r = rng(seed); g.drawImage(c0, 0, 0);
  for (let i = 0; i < 500 * amt; i++) { const y = c.height * (0.4 + 0.6 * Math.pow(r(), 0.5)); g.fillStyle = hsl(90 + r() * 30, 40, 28 + r() * 16, .85); g.beginPath(); g.ellipse(r() * c.width, y, 4 + r() * 10, 3 + r() * 6, 0, 0, 7); g.fill(); }
  // ivy strands with leaves
  for (let s = 0; s < 8 * amt; s++) {
    let x = r() * c.width, y = c.height;
    for (let k = 0; k < 40; k++) { x += (r() - 0.5) * 18; y -= 8 + r() * 6; g.fillStyle = hsl(100 + r() * 20, 45, 30 + r() * 15); g.beginPath(); g.ellipse(x, y, 7, 5, r() * 3, 0, 7); g.fill(); g.strokeStyle = '#1d2b14'; g.lineWidth = 1.5; g.stroke(); }
  }
  return c;
}
export function grass(seed = 6) {
  const [c, g] = cv(512, 512), r = rng(seed);
  g.fillStyle = '#6fa04a'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 90; i++) { g.fillStyle = hsl(85 + r() * 20, 42, 38 + r() * 14, .5); g.beginPath(); g.ellipse(r() * 512, r() * 512, 20 + r() * 50, 12 + r() * 30, r() * 3, 0, 7); g.fill(); }
  for (let i = 0; i < 1400; i++) { const x = r() * 512, y = r() * 512; g.strokeStyle = hsl(80 + r() * 30, 45, 30 + r() * 25, .9); g.lineWidth = 1.5; g.beginPath(); g.moveTo(x, y); g.lineTo(x + r() * 4 - 2, y - 5 - r() * 7); g.stroke(); }
  for (let i = 0; i < 30; i++) { g.fillStyle = ['#f3e27a', '#ffffff', '#e8a0c0'][i % 3]; g.beginPath(); g.arc(r() * 512, r() * 512, 2.5, 0, 7); g.fill(); }
  return c;
}
export function dirt(seed = 7) {
  const [c, g] = cv(512, 512), r = rng(seed);
  g.fillStyle = '#a88a62'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 300; i++) { g.fillStyle = hsl(30 + r() * 10, 25, 40 + r() * 25, .6); g.beginPath(); g.ellipse(r() * 512, r() * 512, 3 + r() * 14, 2 + r() * 8, r() * 3, 0, 7); g.fill(); }
  return c;
}
export function plaster(seed = 8, hue = 40) {
  const [c, g] = cv(256, 256), r = rng(seed);
  g.fillStyle = hsl(hue, 40, 86); g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 40; i++) { g.fillStyle = hsl(hue, 30, 76 + r() * 8, .5); g.beginPath(); g.ellipse(r() * 256, r() * 256, 10 + r() * 30, 6 + r() * 16, 0, 0, 7); g.fill(); }
  g.fillStyle = hsl(hue, 20, 60, .5); g.fillRect(0, 236, 256, 20);
  return c;
}
export function roof(seed = 9) {
  const [c, g] = cv(256, 256), r = rng(seed);
  g.fillStyle = '#7b2e1c'; g.fillRect(0, 0, 256, 256);
  for (let row = 0; row < 8; row++) for (let col = 0; col < 8; col++) {
    const x = col * 32 + (row % 2) * 16, y = row * 32; g.fillStyle = hsl(12 + r() * 8, 58, 42 + r() * 10);
    g.beginPath(); g.ellipse(x + 16, y + 16, 14, 17, 0, 0, Math.PI); g.lineTo(x + 2, y); g.fill();
    g.fillStyle = 'rgba(255,220,180,.25)'; g.fillRect(x + 6, y + 2, 5, 22);
  }
  return c;
}
export function marble(seed = 10) {
  const [c, g] = cv(256, 512), r = rng(seed);
  g.fillStyle = '#efe7d6'; g.fillRect(0, 0, 256, 512);
  for (let i = 0; i < 8; i++) { g.fillStyle = 'rgba(160,140,110,.25)'; g.fillRect(i * 32 + 2, 0, 6, 512); }
  for (let k = 0; k < 10; k++) { g.strokeStyle = 'rgba(150,140,130,.35)'; g.lineWidth = 1.5; g.beginPath(); let x = r() * 256, y = 0; g.moveTo(x, y); while (y < 512) { x += r() * 30 - 15; y += 20 + r() * 30; g.lineTo(x, y); } g.stroke(); }
  return c;
}
export function banner() {
  const [c, g] = cv(256, 512);
  g.fillStyle = '#b8282b'; g.fillRect(0, 0, 256, 512);
  g.fillStyle = '#8a1c22'; for (let i = 0; i < 5; i++) g.fillRect(20 + i * 50, 0, 12, 512);
  g.strokeStyle = '#e6b84a'; g.lineWidth = 12; g.strokeRect(14, 14, 228, 484);
  g.fillStyle = '#e6b84a'; g.font = 'bold 66px DejaVu Serif, serif'; g.textAlign = 'center'; g.fillText('SPQR', 128, 300);
  g.lineWidth = 9; g.beginPath(); g.arc(128, 180, 60, 0.4, Math.PI - 0.4, true); g.stroke();
  for (let i = 0; i < 9; i++) { const a = Math.PI + 0.35 + i * 0.3; g.beginPath(); g.ellipse(128 + Math.cos(a) * 60, 180 - Math.sin(a) * 60 * -1, 10, 5, a, 0, 7); g.fill(); }
  for (let i = 0; i < 9; i++) { g.beginPath(); g.moveTo(i * 32, 512); g.lineTo(i * 32 + 16, 470); g.lineTo(i * 32 + 32, 512); g.fillStyle = '#000'; g.globalCompositeOperation = 'destination-out'; g.fill(); g.globalCompositeOperation = 'source-over'; }
  return c;
}
/** interior of the helmet, planar-mapped: rusty iron + the carved message */
export function helmetInside(reveal = 1) {
  const [c, g] = cv(1024, 1024), r = rng(77);
  const gr = g.createRadialGradient(512, 512, 40, 512, 512, 520); gr.addColorStop(0, '#6d675e'); gr.addColorStop(0.7, '#575148'); gr.addColorStop(1, '#3a352f');
  g.fillStyle = gr; g.fillRect(0, 0, 1024, 1024);
  for (let i = 0; i < 220; i++) { g.fillStyle = hsl(22 + r() * 12, 55, 28 + r() * 16, .35 + r() * .4); g.beginPath(); g.ellipse(r() * 1024, r() * 1024, 4 + r() * 26, 3 + r() * 14, r() * 3, 0, 7); g.fill(); }
  for (let i = 0; i < 90; i++) { g.strokeStyle = `rgba(30,26,22,${.2 + r() * .3})`; g.lineWidth = 1 + r() * 2; g.beginPath(); const x = r() * 1024, y = r() * 1024; g.moveTo(x, y); g.lineTo(x + r() * 60 - 30, y + r() * 60 - 30); g.stroke(); }
  const lines = ['THE BRIDGE', 'IS NOT', 'SAFE'], ys = [400, 530, 670], sz = [104, 112, 150];
  g.textAlign = 'center'; g.textBaseline = 'middle';
  lines.forEach((t, li) => {
    if (hasArabic(t)) { carvedText(g, t, 512, ys[li], sz[li]); return; }
    g.font = `bold ${sz[li]}px DejaVu Serif, serif`;
    const w = g.measureText(t).width; let x = 512 - w / 2;
    for (const ch of t) {
      const cw = g.measureText(ch).width, a = (r() - 0.5) * 0.12, dy = (r() - 0.5) * 10;
      g.save(); g.translate(x + cw / 2, ys[li] + dy); g.rotate(a);
      g.fillStyle = '#d6cdbd'; g.fillText(ch, 3, 4);       // lit lower lip of the groove
      g.fillStyle = '#16120f'; g.fillText(ch, 0, 0);       // groove
      g.fillStyle = 'rgba(70,60,50,.9)'; g.fillText(ch, -2, -3);
      g.restore(); x += cw;
    }
  });
  // scratch-out flourish under the words
  g.strokeStyle = '#16120f'; g.lineWidth = 7; g.beginPath(); g.moveTo(330, 765); g.lineTo(700, 760); g.stroke();
  g.strokeStyle = '#cbbfa9'; g.lineWidth = 3; g.beginPath(); g.moveTo(332, 772); g.lineTo(702, 767); g.stroke();
  return c;
}
export function radial(col = '0,0,0', a = 0.55) {
  const [c, g] = cv(128, 128), gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, `rgba(${col},${a})`); gr.addColorStop(0.55, `rgba(${col},${a * 0.6})`); gr.addColorStop(1, `rgba(${col},0)`);
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128); return c;
}

// ---------------- ركن هادئ world painters (our own, same flat style with dark seams) ----------------
export function sand(seed = 21, base = [36, 52, 72]) {
  const [c, g] = cv(512, 512), r = rng(seed);
  g.fillStyle = hsl(base[0], base[1], base[2]); g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 70; i++) { g.fillStyle = hsl(base[0] + r() * 6 - 3, base[1] - 6, base[2] - 6 + r() * 10, .45); g.beginPath(); g.ellipse(r() * 512, r() * 512, 30 + r() * 70, 8 + r() * 16, r() * 0.4, 0, 7); g.fill(); }
  // wind ripples
  for (let k = 0; k < 26; k++) { g.strokeStyle = hsl(base[0], base[1] - 10, base[2] - 12, .35); g.lineWidth = 2; g.beginPath(); const y = r() * 512; g.moveTo(0, y); for (let x = 0; x <= 512; x += 32) g.lineTo(x, y + Math.sin(x * 0.03 + k) * 6); g.stroke(); }
  speckle(g, 512, 512, r, 500, [hsl(base[0], 30, base[2] - 20, .5), hsl(base[0], 40, base[2] + 10, .6)], [0.6, 1.4]);
  return c;
}
/** sun-dried mud plaster wall with a few exposed bricks and a darker plinth */
export function adobe(seed = 22, hue = 34, lig = 72) {
  const [c, g] = cv(512, 512), r = rng(seed);
  g.fillStyle = hsl(hue, 38, lig); g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 60; i++) { g.fillStyle = hsl(hue + r() * 6 - 3, 34, lig - 8 + r() * 12, .4); g.beginPath(); g.ellipse(r() * 512, r() * 512, 20 + r() * 50, 12 + r() * 30, r() * 3, 0, 7); g.fill(); }
  for (let k = 0; k < 4; k++) { // patches where the plaster fell off
    const x = r() * 420, y = 60 + r() * 360, w = 50 + r() * 60, h = 30 + r() * 40;
    g.fillStyle = hsl(hue - 4, 36, lig - 16); g.beginPath(); g.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, 0, 7); g.fill();
    g.save(); g.beginPath(); g.ellipse(x + w / 2, y + h / 2, w / 2 - 3, h / 2 - 3, 0, 0, 7); g.clip();
    for (let yy = y - 10; yy < y + h + 10; yy += 16) for (let xx = x - 20 + ((yy / 16) % 2) * 16; xx < x + w + 20; xx += 32) { g.fillStyle = hsl(hue - 6, 40, lig - 22 + r() * 8); g.fillRect(xx + 2, yy + 2, 28, 12); }
    g.restore();
  }
  for (let k = 0; k < 6; k++) { g.strokeStyle = hsl(hue, 30, lig - 25, .5); g.lineWidth = 1.5; g.beginPath(); let x = r() * 512, y = r() * 512; g.moveTo(x, y); for (let j = 0; j < 5; j++) { x += r() * 30 - 15; y += 10 + r() * 20; g.lineTo(x, y); } g.stroke(); }
  g.fillStyle = hsl(hue - 4, 30, lig - 18, .7); g.fillRect(0, 470, 512, 42);
  return c;
}
/** persian-style carpet (whole rug in one texture) */
export function carpet(seed = 23, base = '#8c2430', border = '#1f2f5a', accent = '#e3b23c') {
  const [c, g] = cv(512, 768), r = rng(seed);
  g.fillStyle = border; g.fillRect(0, 0, 512, 768);
  g.fillStyle = base; g.fillRect(40, 40, 432, 688);
  g.strokeStyle = accent; g.lineWidth = 6; g.strokeRect(30, 30, 452, 708); g.strokeRect(52, 52, 408, 664);
  for (let i = 0; i < 24; i++) { g.fillStyle = accent; g.beginPath(); const x = 20, y = 50 + i * 28; g.moveTo(x, y); g.lineTo(x + 8, y + 10); g.lineTo(x, y + 20); g.lineTo(x - 8, y + 10); g.fill(); g.beginPath(); g.moveTo(492, y); g.lineTo(500, y + 10); g.lineTo(492, y + 20); g.lineTo(484, y + 10); g.fill(); }
  // central medallion
  g.save(); g.translate(256, 384);
  for (const [rr, col] of [[150, border], [120, accent], [96, '#f1e2c0'], [70, base], [40, accent]]) { g.fillStyle = col; g.beginPath(); for (let k = 0; k < 16; k++) { const a = k / 16 * Math.PI * 2, R = rr * (k % 2 ? 0.78 : 1); g.lineTo(Math.cos(a) * R, Math.sin(a) * R * 1.4); } g.closePath(); g.fill(); }
  g.restore();
  for (let k = 0; k < 40; k++) { g.fillStyle = r() < 0.5 ? accent : '#f1e2c0'; g.beginPath(); g.arc(70 + r() * 372, 70 + r() * 628, 3 + r() * 4, 0, 7); g.fill(); }
  return c;
}
/** square geometric floor tiles */
export function tiles(seed = 24, a = '#e9dfc9', b = '#2f6f7a', grout = '#3a3028') {
  const [c, g] = cv(512, 512), r = rng(seed), n = 4, s = 512 / n;
  g.fillStyle = grout; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const x = i * s, y = j * s; g.fillStyle = a; g.fillRect(x + 3, y + 3, s - 6, s - 6);
    g.fillStyle = b; g.save(); g.translate(x + s / 2, y + s / 2); g.beginPath();
    for (let k = 0; k < 8; k++) { const ang = k / 8 * Math.PI * 2, R = (k % 2 ? 0.2 : 0.42) * s; g.lineTo(Math.cos(ang) * R, Math.sin(ang) * R); } g.closePath(); g.fill();
    g.fillStyle = a; g.beginPath(); g.arc(0, 0, s * 0.09, 0, 7); g.fill(); g.restore();
    g.fillStyle = 'rgba(255,255,255,.12)'; g.fillRect(x + 6, y + 6, s - 12, 6);
  }
  return c;
}
/** fabric with bold stripes (tents, awnings, cushions) */
export function stripesTex(cols = ['#b8322f', '#f1e2c0'], seed = 25, n = 8, vertical = true) {
  const [c, g] = cv(256, 256), r = rng(seed);
  for (let i = 0; i < n; i++) { g.fillStyle = cols[i % cols.length]; if (vertical) g.fillRect(i * 256 / n, 0, 256 / n + 1, 256); else g.fillRect(0, i * 256 / n, 256, 256 / n + 1); }
  for (let k = 0; k < 200; k++) { g.fillStyle = `rgba(0,0,0,${r() * 0.06})`; g.fillRect(r() * 256, r() * 256, 2, 2 + r() * 6); }
  return c;
}
export function palmBark(seed = 26) {
  const [c, g] = cv(128, 512), r = rng(seed);
  g.fillStyle = '#8a6a44'; g.fillRect(0, 0, 128, 512);
  for (let y = 0; y < 512; y += 26) { g.fillStyle = hsl(30, 35, 30 + r() * 10); g.beginPath(); g.moveTo(0, y + 26); g.lineTo(64, y + 6); g.lineTo(128, y + 26); g.lineTo(128, y + 30); g.lineTo(64, y + 12); g.lineTo(0, y + 30); g.fill(); }
  return c;
}
/** plain board door with iron studs */
export function doorTex(seed = 27, col = [28, 45, 34]) {
  const [c, g] = cv(256, 512), r = rng(seed);
  for (let i = 0; i < 4; i++) { g.fillStyle = hsl(col[0], col[1], col[2] + r() * 6); g.fillRect(i * 64, 0, 64, 512); g.fillStyle = 'rgba(20,12,6,.9)'; g.fillRect(i * 64, 0, 3, 512);
    for (let k = 0; k < 10; k++) { g.strokeStyle = hsl(col[0], col[1], col[2] - 8, .5); g.lineWidth = 1.5; g.beginPath(); const x = i * 64 + 6 + r() * 52; g.moveTo(x, 0); g.lineTo(x + r() * 6 - 3, 512); g.stroke(); } }
  for (const y of [90, 420]) { g.fillStyle = '#2a2420'; g.fillRect(0, y, 256, 16); for (let x = 16; x < 256; x += 40) { g.fillStyle = '#c9b48a'; g.beginPath(); g.arc(x, y + 8, 5, 0, 7); g.fill(); } }
  return c;
}
export function leaves(seed = 28, base = [100, 40, 36]) {
  const [c, g] = cv(256, 256), r = rng(seed);
  g.fillStyle = hsl(base[0], base[1], base[2]); g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 140; i++) { g.fillStyle = hsl(base[0] + r() * 20 - 10, base[1] + 5, base[2] - 8 + r() * 20, .8); g.beginPath(); g.ellipse(r() * 256, r() * 256, 6 + r() * 10, 3 + r() * 5, r() * 3, 0, 7); g.fill(); }
  return c;
}
/** a hanging rug / kilim for the souq */
export function kilim(seed = 29) {
  const [c, g] = cv(256, 384), r = rng(seed), cols = [['#9c2a2a', '#e3b23c', '#1f2f5a'], ['#2f6f4a', '#f1e2c0', '#8c2430'], ['#5a2a6a', '#e8a04a', '#f1e2c0']][seed % 3];
  g.fillStyle = cols[0]; g.fillRect(0, 0, 256, 384);
  for (let y = 20; y < 384; y += 60) for (let x = 0; x < 256; x += 64) { g.fillStyle = cols[1]; g.beginPath(); g.moveTo(x + 32, y); g.lineTo(x + 60, y + 26); g.lineTo(x + 32, y + 52); g.lineTo(x + 4, y + 26); g.fill(); g.fillStyle = cols[2]; g.beginPath(); g.moveTo(x + 32, y + 12); g.lineTo(x + 46, y + 26); g.lineTo(x + 32, y + 40); g.lineTo(x + 18, y + 26); g.fill(); }
  g.fillStyle = cols[2]; g.fillRect(0, 0, 256, 12); g.fillRect(0, 372, 256, 12);
  return c;
}
