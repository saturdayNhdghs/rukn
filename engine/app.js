/* ركن هادئ — app. Talks to your private GitHub repo (data + GitHub Actions). */
'use strict';
const API = 'https://api.github.com';
const WF = 'rukn.yml';
let cfg = JSON.parse(localStorage.getItem('rukn_cfg') || '{}');
let USER = JSON.parse(localStorage.getItem('rukn_user') || 'null');   // {u, role: 'admin' | 'viewer'}
const VIEWER = () => !!USER && USER.role === 'viewer';
// ---- accounts: users.json lives in the public app site, each user's key is locked with their own password
const b64e = buf => btoa(String.fromCharCode(...new Uint8Array(buf)));
const b64d = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
async function pwBits(pw, salt) {
  const k = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: 310000 }, k, 512));
}
async function lockFor(u, pw, role, token) {
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const bits = await pwBits(pw, salt);
  const ver = b64e(await crypto.subtle.digest('SHA-256', bits.slice(0, 32)));
  const key = await crypto.subtle.importKey('raw', bits.slice(32), 'AES-GCM', false, ['encrypt']);
  const tok = b64e(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(token)));
  const piv = crypto.getRandomValues(new Uint8Array(12)), tk = await tokKey(token);
  const pwx = b64e(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: piv }, tk, new TextEncoder().encode(pw)));
  return { u, role, salt: b64e(salt), ver, iv: b64e(iv), tok, pw: pwx, piv: b64e(piv), at: new Date().toISOString() };
}
// passwords are kept locked with the GitHub key, so only someone holding the key (the admin) can read them back
async function tokKey(token) { return crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', new TextEncoder().encode('rukn-pw:' + token)), 'AES-GCM', false, ['encrypt', 'decrypt']); }
async function readPw(rec) {
  if (!rec.pw || !cfg.token) return null;
  try { return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64d(rec.piv) }, await tokKey(cfg.token), b64d(rec.pw))); } catch (e) { return null; }
}
const DEF_ADMIN = ['Admin', '123456789'];
async function unlock(rec, pw) {
  const bits = await pwBits(pw, b64d(rec.salt));
  if (b64e(await crypto.subtle.digest('SHA-256', bits.slice(0, 32))) !== rec.ver) return null;
  const key = await crypto.subtle.importKey('raw', bits.slice(32), 'AES-GCM', false, ['decrypt']);
  return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64d(rec.iv) }, key, b64d(rec.tok)));
}
async function usersFile(fresh) {
  if (!fresh) { const c = sessionStorage.getItem('rukn_users'); if (c) return JSON.parse(c); }
  if (cfg.token && cfg.owner) {   // signed in: read the real file from GitHub (the website copy lags ~1 min behind)
    try { const r = await gh(`/repos/${cfg.owner}/${cfg.appRepo || 'rukn-app'}/contents/users.json?ref=main&t=${Date.now()}`);
      if (!r || !r.content) return null;
      const j = JSON.parse(b64dec(r.content)); sessionStorage.setItem('rukn_users', JSON.stringify(j)); return j; } catch (e) { return undefined; }
  }
  try { const r = await fetch('users.json?t=' + Date.now(), { cache: 'no-store' }); if (!r.ok) return null;
    const j = await r.json(); sessionStorage.setItem('rukn_users', JSON.stringify(j)); return j; } catch (e) { return undefined; }
}
async function saveUsers(j) {
  await putTo(`/repos/${cfg.owner}/${cfg.appRepo || 'rukn-app'}`, 'users.json', b64enc(JSON.stringify(j, null, 1)));
  sessionStorage.setItem('rukn_users', JSON.stringify(j));
}
const ownerOf = j => { const us = (j && j.users) || []; return (us.find(x => x.owner) || us.find(x => x.role === 'admin') || {}).u; };
function logout(msg) {
  const keep = { owner: cfg.owner, repo: cfg.repo, appRepo: cfg.appRepo };
  cfg = keep; localStorage.setItem('rukn_cfg', JSON.stringify(keep)); localStorage.removeItem('rukn_user'); localStorage.removeItem('rukn_busy');
  sessionStorage.clear(); forgetBusy(); liveReads.clear(); lastJob = null; clearCache(); resetMedia(); USER = null; document.body.classList.remove('viewer');
  if (msg) toast(msg); location.hash = '#login'; route();
}
const sha = {};          // path -> sha (for updates)
const blobs = {};        // media cache
let busy = JSON.parse(localStorage.getItem('rukn_busy') || 'null');
// coffee first: caramel, latte, mocha, cinnamon, honey… then a few others
const ACCENTS = ['#C68E4E', '#D2A679', '#E0A458', '#B5651D', '#A0522D', '#8B5A2B', '#6F4E37', '#C9A227', '#8E3B46', '#556B2F', '#2F6B5E', '#4F7DF0', '#B05CF0', '#8E8E8E'];
const BGS = ['#1B120D', '#2A1D16', '#3B2A20', '#121212', '#0F1B1E', '#F6EFE6', '#EFE3D3', '#E8D9C5', '#FBF8F3', '#FFFFFF'];
const FONTS = [['Tajawal', 'تجوّل'], ['Almarai', 'المراعي'], ['Cairo', 'القاهرة'], ['Noto Kufi Arabic', 'كوفي'], ['Readex Pro', 'ريدكس'], ['Changa', 'تشانجا'], ['El Messiri', 'المسيري'], ['IBM Plex Sans Arabic', 'بلكس']];
function loadFont(f) {
  let l = document.getElementById('gfont');
  if (!l) { l = document.createElement('link'); l.id = 'gfont'; l.rel = 'stylesheet'; document.head.appendChild(l); }
  l.href = 'https://fonts.googleapis.com/css2?family=' + encodeURIComponent(f) + ':wght@400;500;700&display=swap';
  document.documentElement.style.setProperty('--font', `'${f}', system-ui, sans-serif`);
}
const SHAPES = [['classic', 'كلاسيكي'], ['soft', 'ناعم'], ['modern', 'عصري']];
function hx(h) { h = h.replace('#', ''); return [0, 2, 4].map(i => parseInt(h.substr(i, 2), 16)); }
function toHex(c) { return '#' + c.map(v => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, '0')).join(''); }
function mixc(a, b, k) { const x = hx(a), y = hx(b); return toHex(x.map((v, i) => v + (y[i] - v) * k)); }
function lum(h) { const [r, g, b] = hx(h).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * r + .7152 * g + .0722 * b; }
const onColor = h => lum(h) > .45 ? '#121414' : '#FFFFFF';
function look() { return Object.assign({ accent: '#A0522D', bg: '#EFE3D3', shape: 'classic', font: 1, family: 'Almarai' }, JSON.parse(localStorage.getItem('rukn_look') || '{}')); }
function applyLook(L) {
  L = L || look(); const dark = lum(L.bg) < .2, acc = L.accent, ok = dark ? mixc(acc, '#FFFFFF', .25) : mixc(acc, '#000000', .2), warn = acc;
  const W = dark ? '#FFFFFF' : '#000000';
  const v = dark ? { s1: mixc(L.bg, W, .06), s2: mixc(L.bg, W, .11), s3: mixc(L.bg, W, .03), line: mixc(L.bg, W, .13), line2: mixc(L.bg, W, .2),
      tx: '#EEF3F1', tx2: '#CFE0DC', mut: mixc('#EEF3F1', L.bg, .35), chipbg: mixc(L.bg, acc, .22), chiptx: acc,
      warnbg: mixc(L.bg, acc, .14), warntx: mixc(acc, '#FFFFFF', .55), okbg: mixc(L.bg, acc, .2), oktx: mixc(acc, '#FFFFFF', .6), badbg: mixc(L.bg, '#E5534B', .22) }
    : { s1: mixc(L.bg, '#FFFFFF', .75), s2: mixc(L.bg, W, .06), s3: mixc(L.bg, '#FFFFFF', .6), line: mixc(L.bg, W, .1), line2: mixc(L.bg, W, .18),
      tx: '#1D2422', tx2: '#33403C', mut: '#5E6A66', chipbg: mixc(L.bg, acc, .2), chiptx: mixc(acc, '#000000', .45),
      warnbg: mixc(L.bg, acc, .14), warntx: mixc(acc, '#000000', .55), okbg: mixc(L.bg, acc, .18), oktx: mixc(acc, '#000000', .55), badbg: mixc(L.bg, '#E5534B', .18) };
  Object.assign(v, { bg: L.bg, acc, onacc: onColor(acc), acc2: ok, onacc2: onColor(ok), warn: dark ? '#F0A88E' : '#B3412B' });
  const r = document.documentElement.style; Object.entries(v).forEach(([n, x]) => r.setProperty('--' + n, x));
  loadFont(L.family || 'Tajawal');
  if (document.body) { document.body.className = 'st-' + L.shape; document.body.style.zoom = L.font || 1; }
  const m = document.querySelector('meta[name=theme-color]'); if (m) m.content = L.bg;
}
function setLook(p) { const L = Object.assign(look(), p); localStorage.setItem('rukn_look', JSON.stringify(L)); applyLook(L); }
applyLook(); document.addEventListener('DOMContentLoaded', () => applyLook());
const appName = () => localStorage.getItem('rukn_name') || (window.SETTINGS || {}).brand || 'ركن هادئ';

// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = n => Number(n || 0).toLocaleString('ar-SA');
const fmtT = s => { s = Math.max(0, s || 0); return `${num(Math.floor(s / 60))}:${String(Math.floor(s % 60)).padStart(2, '0').replace(/\d/g, d => '٠١٢٣٤٥٦٧٨٩'[d])}`; };
const today = () => new Date().toLocaleDateString('en-CA', { timeZone: (window.SETTINGS || {}).timezone || 'Asia/Riyadh' });
const NATIVE = () => window.RuknNative && window.RuknNative.postMessage;
async function downloadEp(id, title) {   // fast: hand the direct link to the browser / downloads, no copy through the app
  const u = await mediaStream(id, 'video.mp4');
  if (!u) return toast('الفيديو مو موجود', 'err');
  if (/^https?:/.test(u)) { if (NATIVE()) { window.RuknNative.postMessage(JSON.stringify({ type: 'download', url: u, name: (title || 'rukn').replace(/[\\/:*?"<>|]/g, '').slice(0, 60) + '.mp4' })); return; }
    toast('بدأ التنزيل، شوف التنزيلات في جوالك', 'ok'); { const a = document.createElement('a'); a.href = u; a.target = '_blank'; a.rel = 'noopener'; a.click(); } return; }
  return saveVideo(u, title);
}
async function saveVideo(url, title) {
  const name = ((title || 'video').replace(/[^\p{L}\p{N} _-]/gu, '').slice(0, 40) || 'video') + '.mp4';
  if (NATIVE()) { toast('يحفظ في المعرض…'); const b = await (await fetch(url)).blob();
    window.RuknNative.postMessage(JSON.stringify({ type: 'save', name, data: await bufB64(b) })); return; }
  const a = document.createElement('a'); a.href = url; a.download = name; a.click();
}
function copyText(t) {
  if (NATIVE()) { window.RuknNative.postMessage(JSON.stringify({ type: 'copy', text: t })); return; }
  navigator.clipboard.writeText(t).then(() => toast('انتسخ'), () => toast('ما قدرت أنسخ'));
}
function toast(msg, type, ms = 3500) {
  type = type || (/خطأ|ما قدرت|ما انحفظ|ما نجح|فشل|تعذر|اكتب|اختر|كبير/.test(msg) ? 'err' : 'ok');
  $$('.toast').forEach(x => x.remove());
  const t = document.createElement('div'); t.className = 'toast ' + type; t.setAttribute('role', 'status');
  t.innerHTML = `<b>${type === 'err' ? '!' : '✓'}</b><span>${esc(msg)}</span>`; t.onclick = () => t.remove();
  document.body.appendChild(t); setTimeout(() => t.classList.add('out'), ms); setTimeout(() => t.remove(), ms + 400);
}
function errAr(e) {
  e = String(e || '');
  if (/credit|balance|billing|402/i.test(e)) return 'رصيد Claude خلص أو ما فيه رصيد. اشحن من console.anthropic.com أو اختر النموذج المجاني.';
  if (/401|invalid.*key|authentication/i.test(e)) return 'مفتاح الخدمة غلط أو منتهي. حدّثه من الإعدادات.';
  if (/429|rate/i.test(e)) return 'الخدمة زحمة الحين. جرّب بعد شوي.';
  if (/صوت الراوي|edge|bing/i.test(e)) return 'خدمة صوت الراوي ما ردّت. جرّب مرة ثانية.';
  return e ? 'السبب: ' + e : 'صار خطأ. جرّب مرة ثانية.';
}
const kTok = n => n >= 1e6 ? num((n / 1e6).toFixed(1)) + ' مليون' : n >= 1000 ? num(Math.round(n / 1000)) + ' ألف' : num(n || 0);
const usd = v => '$' + (v < 0.01 ? (v || 0).toFixed(4) : v.toFixed(2)) + ` (≈ ${num((v * 3.75).toFixed(v * 3.75 < 0.1 ? 3 : 2))} ريال)`;
// the cinematic engine (paid pictures through fal.ai) and its monthly money limit, in riyals
function cineCard(s, st) {
  const c = s.cine || {}, mon = new Date().toISOString().slice(0, 7), g = ((st && st.gen_spend) || {})[mon] || {};
  const cap = +(c.monthly_sar || 100), used = (g.usd || 0) * 3.75, left = Math.max(0, cap - used), pct = Math.min(100, used / cap * 100);
  const PROF = [['eco_max', 'توفير', '٠٫٠٥ (عوالم AI) أو ٠٫١٥', 'صور سريعة بجودة أقل'], ['eco', 'اقتصادي', '٠٫٣ (عوالم AI) أو ٠٫٨', 'صور جيدة'],
    ['balanced', 'متوازن', '١٫٥–٢', 'نفس الوجوه في كل لقطة، وصورة الستايل مرجع'], ['full', 'كامل', '٢٫٥–٣', 'المتوازن + لقطة الذروة فيديو حقيقي']];
  const pf = c.profile || 'eco', cur = PROF.find(x => x[0] === pf) || PROF[1];
  const per = g.eps ? used / g.eps : ({ eco_max: 0.15, eco: 0.8, balanced: 1.8, full: 2.8 })[pf];
  return `<div class="row"><div class="grow"><b>المحركات المدفوعة (fal.ai)</b><div class="mut small">تشتغل بس مع ستايلات ✦. لو طفيتها، كل الحلقات تنرسم ببلاش.</div></div>
      <button class="sw ${c.enabled !== false ? 'on' : ''}" id="cineOn" role="switch" aria-checked="${c.enabled !== false}"></button></div>
    <span class="l">المستوى</span><div class="seg seg4">${PROF.map(([v, t]) => `<button data-cp="${v}" class="${pf === v ? 'on' : ''}">${t}</button>`).join('')}</div>
    <div class="mut small" id="cpHint"><b>${cur[1]}:</b> حوالي ${cur[2]} ريال للحلقة · ${cur[3]}. بالشهر تقريبًا ${num(Math.round(({ eco_max: 0.15, eco: 0.8, balanced: 1.8, full: 2.8 })[pf] * 30))} ريال لو حلقة كل يوم.</div>
    <label class="l" for="cineCap">الحد الشهري (ريال)</label><div class="row"><input type="number" id="cineCap" min="10" step="10" value="${esc(cap)}" class="grow"><button class="btn sm" id="cineSv">احفظ</button></div>
    <div class="meter"><i style="width:${pct.toFixed(0)}%"></i></div>
    <div class="grid2" style="gap:10px"><div><div class="mut small">صرفت هذا الشهر</div><b>${used.toFixed(1)} ريال</b></div><div><div class="mut small">الباقي</div><b>${left.toFixed(1)} ريال</b></div></div>
    <div class="mut small">${g.eps ? `${num(g.eps)} حلقة هالشهر · متوسطها ${per.toFixed(2)} ريال (صور ${((g.img || 0) * 3.75).toFixed(1)} · فيديو ${((g.video || 0) * 3.75).toFixed(1)}).` : ''}
      التعديلات تدفع بس على اللقطات اللي تغيّرت، وتغيير الصوت والكلام ببلاش.
      لو الحلقة بتتعدى الحد، تنرسم بالمحرك المجاني ويجيك إشعار. ما ينصرف ولا ريال فوق الحد.</div>
    <div class="mut small">يحتاج مفتاح <b>FAL_KEY</b> في أسرار GitHub.</div>`;
}
function bindCine(s, core) {
  const on = $('#cineOn'); if (!on) return;
  const save = async (patch, msg) => { try { await updJSON('data/settings.json', x => { x.cine = { ...(x.cine || {}), ...patch }; return x; }); s.cine = { ...(s.cine || {}), ...patch }; toast(msg, 'ok'); } catch (e) { toast(e.message, 'err'); } };
  on.onclick = () => { const v = !on.classList.contains('on'); on.classList.toggle('on', v); on.setAttribute('aria-checked', v); save({ enabled: v }, v ? 'المحركات المدفوعة شغّالة لستايلات ✦' : 'كل الحلقات بترسم ببلاش'); };
  $$('[data-cp]').forEach(b => b.onclick = () => { $$('[data-cp]').forEach(x => x.classList.remove('on')); b.classList.add('on');
    save({ profile: b.dataset.cp }, 'تغيّر المستوى').then(() => { $('#cineBox').innerHTML = cineCard(s, core.st); bindCine(s, core); }); });
  $('#cineSv').onclick = () => { const v = Math.max(10, +$('#cineCap').value || 100); save({ monthly_sar: v }, `الحد صار ${v} ريال بالشهر`).then(() => { $('#cineBox').innerHTML = cineCard(s, core.st); bindCine(s, core); }); };
}
function usageCard(s, st) {
  const u = (st && st.usage) || {}; const mon = new Date().toISOString().slice(0, 7); const m = u[mon] || {}; const t = u.total || {};
  const perEp = t.runs ? t.cost / Math.max(1, t.runs) : 0;
  const left = s.credit_usd ? +s.credit_usd - ((t.cost || 0) - (+s.credit_base || 0)) : null;
  return `<div class="grid2" style="gap:10px">
      <div><div class="mut small">هذا الشهر</div><b>${kTok((m.in || 0) + (m.out || 0))} توكن</b><div class="mut small">${usd(m.cost || 0)}</div></div>
      <div><div class="mut small">من البداية</div><b>${kTok((t.in || 0) + (t.out || 0))} توكن</b><div class="mut small">${usd(t.cost || 0)}</div></div></div>
    <div class="mut small">داخل: ${kTok(t.in)} · طالع: ${kTok(t.out)}${t.free ? ' · النموذج المجاني: ' + kTok(t.free) + ' (ببلاش)' : ''} · متوسط الشغلة: ${usd(perEp)}</div>
    ${left !== null ? `<div class="banner ${left < 0.5 ? '' : 'ok'}">الباقي من رصيدك تقريبًا: <b>${usd(Math.max(0, left))}</b>${perEp ? ` · يكفي حوالي ${num(Math.floor(Math.max(0, left) / perEp))} شغلة` : ''}</div>` : ''}
    <label class="l" for="cred">كم شحنت رصيد Claude؟ (دولار)</label><div class="row"><input type="number" id="cred" min="0" step="1" value="${esc(s.credit_usd || '')}" placeholder="مثلاً: 5" class="grow"><button class="btn sm pri" id="credSv">احفظ</button></div>
    <div class="mut small">الحساب تقريبي من عدد التوكنز وأسعار Anthropic. الرصيد الرسمي في console.anthropic.com</div>`;
}
function hex2hsl(h) {
  let [r, g, b] = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255); const mx = Math.max(r, g, b), mn = Math.min(r, g, b); let hh = 0, s = 0; const l = (mx + mn) / 2;
  if (mx !== mn) { const d = mx - mn; s = l > .5 ? d / (2 - mx - mn) : d / (mx + mn);
    hh = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; hh *= 60; }
  return [Math.round(hh), Math.round(s * 100), Math.round(l * 100)];
}
function hsl2hex(h, s, l) {
  s /= 100; l /= 100; const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  const f = n => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1))))).toString(16).padStart(2, '0');
  return ('#' + f(0) + f(8) + f(4)).toUpperCase();
}
function pickColor(title, cur, onPick) {   // modern in-app colour picker (instead of the old system dialog)
  let [h, s, l] = hex2hsl(/^#[0-9a-f]{6}$/i.test(cur) ? cur : '#C68E4E');
  const w = document.createElement('div'); w.className = 'sheet-bg';
  w.innerHTML = `<div class="sheet cp"><div class="sheet-msg">${esc(title)}</div>
    <div class="cp-prev"><i></i><input type="text" dir="ltr" maxlength="7" class="cp-hex"></div>
    <label class="l">اللون</label><input type="range" min="0" max="359" class="cp-h">
    <label class="l">التشبّع</label><input type="range" min="0" max="100" class="cp-s">
    <label class="l">الفتاحة</label><input type="range" min="4" max="97" class="cp-l">
    <div class="btns"><button class="btn pri" data-k="1">اعتمد</button><button class="btn ghost" data-k="0">إلغاء</button></div></div>`;
  const $w = q => w.querySelector(q);
  const sync = (fromHex) => {
    const c = hsl2hex(h, s, l);
    $w('.cp-prev i').style.background = c; if (!fromHex) $w('.cp-hex').value = c;
    $w('.cp-h').value = h; $w('.cp-s').value = s; $w('.cp-l').value = l;
    $w('.cp-h').style.background = 'linear-gradient(90deg,' + [0, 60, 120, 180, 240, 300, 360].map(x => hsl2hex(x % 360, Math.max(s, 40), 50)).join(',') + ')';
    $w('.cp-s').style.background = `linear-gradient(90deg,${hsl2hex(h, 0, l)},${hsl2hex(h, 100, l)})`;
    $w('.cp-l').style.background = `linear-gradient(90deg,#000,${hsl2hex(h, s, 50)},#fff)`;
  };
  $w('.cp-h').oninput = e => { h = +e.target.value; sync(); };
  $w('.cp-s').oninput = e => { s = +e.target.value; sync(); };
  $w('.cp-l').oninput = e => { l = +e.target.value; sync(); };
  $w('.cp-hex').oninput = e => { const v = e.target.value.trim(); if (/^#[0-9a-f]{6}$/i.test(v)) { [h, s, l] = hex2hsl(v); sync(true); } };
  w.onclick = e => { const k = e.target.dataset && e.target.dataset.k; if (k === undefined && e.target !== w) return;
    w.classList.add('out'); setTimeout(() => w.remove(), 180); if (k === '1') onPick(hsl2hex(h, s, l)); };
  document.body.appendChild(w); sync();
}
function ask(msg, okText = 'أكمل', danger = false) {
  return new Promise(res => {
    const w = document.createElement('div'); w.className = 'sheet-bg';
    w.innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><div class="sheet-msg">${esc(msg)}</div><div class="btns"><button class="btn ${danger ? 'danger' : 'pri'}" data-k="1">${esc(okText)}</button><button class="btn ghost" data-k="0">إلغاء</button></div></div>`;
    w.onclick = e => { const k = e.target.dataset.k; if (k !== undefined || e.target === w) { w.classList.add('out'); setTimeout(() => w.remove(), 180); res(k === '1'); } };
    document.body.appendChild(w);
  });
}
function player(id, kind = 'video') {
  return `<div class="player" data-ep="${esc(id)}" data-kind="${kind}"><div class="poster"><span class="pbtn" aria-hidden="true"><svg width="30" height="30" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5l12 7-12 7z"/></svg></span><span class="plabel">شغّل الحلقة</span></div></div>`;
}
async function mountPlayers() {
  for (const el of $$('.player')) {
    const id = el.dataset.ep;
    media(id, 'thumb.jpg').then(u => { if (u) el.querySelector('.poster').style.backgroundImage = `url(${u})`; });
    el.onclick = async () => {
      if (el.querySelector('video')) return;
      el.querySelector('.plabel').textContent = 'يحمّل…'; el.classList.add('loading');
      const u = await mediaStream(id, 'video.mp4');
      if (!u) { el.querySelector('.plabel').textContent = 'الفيديو مو موجود'; el.classList.remove('loading'); return; }
      const poster = el.querySelector('.poster').style.backgroundImage.replace(/^url\(["']?|["']?\)$/g, '');
      el.innerHTML = `<video src="${u}" controls playsinline autoplay preload="auto" ${poster ? `poster="${poster}"` : ''}></video>`;
      const v = el.querySelector('video'); v.onerror = async () => { const b = await media(id, 'video.mp4'); if (b && v.src !== b) { v.src = b; v.play().catch(() => 0); } };
    };
  }
}
function celebrate() {
  const cols = [getComputedStyle(document.documentElement).getPropertyValue('--acc'), getComputedStyle(document.documentElement).getPropertyValue('--acc2'), '#FFFFFF'];
  for (let i = 0; i < 36; i++) {
    const c = document.createElement('i'); c.className = 'confetti';
    c.style.left = Math.random() * 100 + 'vw'; c.style.background = cols[i % cols.length];
    c.style.setProperty('--dx', (Math.random() * 120 - 60) + 'px'); c.style.setProperty('--r', (Math.random() * 720 - 360) + 'deg');
    c.style.animationDelay = Math.random() * .3 + 's'; document.body.appendChild(c); setTimeout(() => c.remove(), 2200);
  }
}
const ICON = {
  back: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>',
  home: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z"/></svg>',
  list: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>',
  pal: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.2"/><circle cx="12" cy="7.5" r="1.2"/><circle cx="16" cy="10" r="1.2"/></svg>',
  set: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>',
  mic: '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
  up: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#F2B544" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4M6 10l6-6 6 6M4 20h16"/></svg>',
  warn: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#F2B544" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.3 3.9 2 18a2 2 0 0 0 1.7 3h16.6A2 2 0 0 0 22 18L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/></svg>',
};
const ART = `<svg class="art" width="120" height="120" viewBox="0 0 120 120" aria-hidden="true"><defs><radialGradient id="gl" cx=".5" cy=".45" r=".5"><stop offset="0" stop-color="var(--acc)" stop-opacity=".45"/><stop offset="1" stop-color="var(--acc)" stop-opacity="0"/></radialGradient></defs><circle cx="60" cy="56" r="56" fill="url(#gl)"/><path d="M60 22a30 30 0 1 0 26 45a24 24 0 1 1-26-45z" fill="var(--acc)"/><circle cx="30" cy="30" r="2.5" fill="var(--tx)"/><circle cx="92" cy="24" r="1.8" fill="var(--tx)"/><circle cx="98" cy="58" r="2.2" fill="var(--tx)"/></svg>`;
// the hero picture follows the day: coffee in the morning, a desert sunset after Asr, the crescent at night
function dayPart() { const d = new Date(), m = d.getHours() * 60 + d.getMinutes(); return m >= 300 && m < 900 ? 'morning' : m >= 900 && m < 1110 ? 'asr' : 'night'; }
const GLOW = `<defs><radialGradient id="gl" cx=".5" cy=".45" r=".5"><stop offset="0" stop-color="var(--acc)" stop-opacity=".45"/><stop offset="1" stop-color="var(--acc)" stop-opacity="0"/></radialGradient></defs><circle cx="60" cy="56" r="56" fill="url(#gl)"/>`;
const ART_COFFEE = `<svg class="art" width="120" height="120" viewBox="0 0 120 120" aria-hidden="true">${GLOW}
  <g class="steam" fill="none" stroke="var(--tx)" stroke-opacity=".55" stroke-width="3.2" stroke-linecap="round">
    <path d="M50 44c-5-6 5-10 0-17"/><path d="M61 42c-5-6 5-10 0-17"/><path d="M72 44c-5-6 5-10 0-17"/></g>
  <ellipse cx="60" cy="95" rx="34" ry="6" fill="var(--acc)" opacity=".55"/>
  <path d="M34 52h52v20a26 26 0 0 1-52 0z" fill="var(--acc)"/>
  <path d="M86 58h6a10 10 0 0 1 0 20h-7" fill="none" stroke="var(--acc)" stroke-width="5" stroke-linecap="round"/>
  <ellipse cx="60" cy="52" rx="26" ry="5" fill="var(--s2)"/><ellipse cx="60" cy="53" rx="22" ry="3.6" fill="var(--bg)"/></svg>`;
const ART_ASR = `<svg class="art" width="120" height="120" viewBox="0 0 120 120" aria-hidden="true">${GLOW}
  <circle cx="60" cy="62" r="20" fill="var(--acc)"/>
  <clipPath id="dc"><circle cx="60" cy="60" r="50"/></clipPath>
  <g clip-path="url(#dc)"><path d="M0 80q30-14 60-2t60-4v46H0z" fill="var(--s2)"/><path d="M0 88q32-10 62 0t58-6v38H0z" fill="var(--acc)" opacity=".35"/></g>
  <path d="M86 86l2-26" stroke="var(--tx)" stroke-opacity=".7" stroke-width="3" stroke-linecap="round"/>
  <g fill="var(--tx)" fill-opacity=".7"><path d="M88 60c-8-6-16-4-20 0 6-1 13-1 20 0z"/><path d="M88 60c4-8 12-10 18-8-6 1-12 4-18 8z"/><path d="M88 60c-3-8-9-12-15-12 5 3 10 7 15 12z"/><path d="M88 60c8-3 15 0 18 5-6-2-12-3-18-5z"/></g>
  <path d="M28 44q4-3 8 0M38 38q3-2 6 0" fill="none" stroke="var(--tx)" stroke-opacity=".6" stroke-width="2" stroke-linecap="round"/></svg>`;
function heroArt() { return { morning: ART_COFFEE, asr: ART_ASR }[dayPart()] || ART; }
const greet = () => { const h = new Date().getHours(), p = dayPart(); return p === 'morning' ? (h < 12 ? 'صباح الخير' : 'يومك سعيد') : p === 'asr' ? 'طاب يومك' : h < 5 ? 'سهرة هادئة 🌙' : 'مساء الخير 🌙'; };
const STATUS = { new: ['جديد', 'n'], transcribing: ['يتفرّغ', 'n'], writing: ['يكتب القصة', 'n'], needs_review: ['يحتاج مراجعة', ''],
  ready: ['جاهز', 'ok'], rendering: ['يترسم', 'n'], rendered: ['مرسومة', ''], approved: ['جاهزة للنشر', 'ok'], publishing: ['ينرفع', 'n'],
  scheduled: ['تمّت الجدولة', 'ok'], check_youtube: ['راجع يوتيوب', 'bad'], published: ['منشور', 'ok'], failed: ['فشل', 'bad'] };
const chip = st => { const [t, c] = STATUS[st] || [st || '—', 'n']; return `<span class="chip ${c}">${esc(t)}</span>`; };
const BG_AR = { room: 'غرفة', palace: 'قصر', house: 'بيت', street: 'شارع', market: 'سوق', desert: 'صحراء', sea: 'بحر', garden: 'حديقة' };

// ------------------------------------------------------------------ GitHub
function b64enc(str) { const b = new TextEncoder().encode(str); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }
function b64dec(b64) { const s = atob(b64.replace(/\n/g, '')); const b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return new TextDecoder().decode(b); }
async function bufB64(blob) { const b = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }

async function gh(path, opt = {}) {
  if (VIEWER() && opt.method && opt.method !== 'GET') throw new Error('حسابك للمشاهدة بس');
  const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), opt.method && opt.method !== 'GET' ? 120000 : 20000);
  let r;
  try { r = await fetch(API + path, { ...opt, signal: ctl.signal, headers: { Authorization: 'Bearer ' + cfg.token, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', ...(opt.headers || {}) } }); }
  catch (e) { throw new Error(e.name === 'AbortError' ? 'الاتصال بطيء، جرّب مرة ثانية' : 'ما فيه اتصال بالإنترنت'); }
  finally { clearTimeout(to); }
  if (r.status === 404) return null;
  if (!r.ok) { const t = await r.text(); throw new Error(`GitHub ${r.status}: ${t.slice(0, 160)}`); }
  if (r.status === 204) return true;
  const ct = r.headers.get('content-type') || '';
  return ct.includes('json') ? r.json() : r.blob();
}
const repo = () => `/repos/${cfg.owner}/${cfg.repo}`;
// Cache: screens open instantly from the last known data, then refresh quietly in the background.
let CACHE = {}; try { CACHE = JSON.parse(localStorage.getItem('rukn_cache2') || '{}'); } catch (e) { }
let saveT, bgPending = 0, bgChanged = false;
function saveCache() { clearTimeout(saveT); saveT = setTimeout(() => { try { localStorage.setItem('rukn_cache2', JSON.stringify(CACHE)); } catch (e) { CACHE = {}; } }, 400); }
const clone = v => v == null ? v : JSON.parse(JSON.stringify(v));
function bgDone() { if (--bgPending === 0 && bgChanged) { bgChanged = false; if (!$('main')?.dataset.dirty) route(true); } }
// Merge concurrent display reads. Explicit fresh reads (edits) always go to GitHub.
const pendingReads = new Map();
async function cached(key, fetcher, fresh) {
  const c = CACHE[key];
  if (c && !fresh && Date.now() - c.t <= 12000) return clone(c.v);
  if (fresh || !pendingReads.has(key)) {
    const request = fetcher().then(v => {
      if (pendingReads.get(key) === request) {
        CACHE[key] = { t: Date.now(), v }; saveCache();
        if (c && !fresh && JSON.stringify(v) !== JSON.stringify(c.v)) bgChanged = true;
      }
      return v;
    }).finally(() => { if (pendingReads.get(key) === request) pendingReads.delete(key); });
    pendingReads.set(key, request);
    if (c && !fresh) {
      bgPending++;
      request.catch(() => {}).finally(bgDone);
    }
  }
  if (c && !fresh) return clone(c.v);
  return clone(await pendingReads.get(key));
}
async function fetchJSON(path) {
  const j = await gh(`${repo()}/contents/${path}?ref=main&t=${Date.now()}`);
  if (j && j.sha) sha[path] = j.sha;
  if (!j || !j.content) return null;
  try { return JSON.parse(b64dec(j.content)); } catch (e) { return null; }
}
async function getJSON(path, dflt = null, fresh = false) {
  const v = await cached('f:' + path, () => fetchJSON(path), fresh);
  return v == null ? dflt : v;
}
const ghCached = (p, fresh) => cached('g:' + p, () => gh(p), fresh);
function clearCache() { pendingReads.clear(); CACHE = {}; saveCache(); }
async function putRaw(path, b64, msg) {
  for (let k = 0; k < 3; k++) {
    if (!sha[path]) { const j = await gh(`${repo()}/contents/${path}?ref=main`); if (j && j.sha) sha[path] = j.sha; }
    try {
      const j = await gh(`${repo()}/contents/${path}`, { method: 'PUT', body: JSON.stringify({ message: msg || 'app: ' + path, content: b64, branch: 'main', ...(sha[path] ? { sha: sha[path] } : {}) }) });
      sha[path] = j.content.sha; return j;
    } catch (e) { if (String(e).includes('409') || String(e).includes('422')) { delete sha[path]; continue; } throw e; }
  }
  throw new Error('تعذر الحفظ، جرب مرة ثانية');
}
async function putJSON(path, obj, msg) { const r = await putRaw(path, b64enc(JSON.stringify(obj, null, 1)), msg); pendingReads.delete('f:' + path); CACHE['f:' + path] = { t: Date.now(), v: clone(obj) }; saveCache(); return r; }
async function updJSON(path, fn, dflt = {}) { const cur = await getJSON(path, dflt, true); const nw = fn(cur) || cur; await putJSON(path, nw); return nw; }
async function delFile(path) {
  const j = await gh(`${repo()}/contents/${path}?ref=main`); if (!j) return;
  await gh(`${repo()}/contents/${path}`, { method: 'DELETE', body: JSON.stringify({ message: 'app: delete ' + path, sha: j.sha, branch: 'main' }) });
}
const mediaReads = new Map();
function resetMedia() {
  mediaReads.clear();
  for (const key of Object.keys(blobs)) {
    const url = blobs[key]; delete blobs[key];
    // Leave an open player alone. Release discarded images as soon as the page changes.
    if (![...document.querySelectorAll('video,audio')].some(x => x.src === url)) URL.revokeObjectURL(url);
  }
}
async function media(eid, name) {
  const k = eid + '/' + name;
  if (blobs[k]) return blobs[k];
  if (!mediaReads.has(k)) {
    const request = (async () => {
      const r = await fetch(`${API}${repo()}/contents/${k}?ref=media&t=${Date.now()}`, { headers: { Authorization: 'Bearer ' + cfg.token, Accept: 'application/vnd.github.raw' } });
      if (!r.ok) return null;
      const blob = await r.blob();
      if (mediaReads.get(k) !== request) return null;
      return (blobs[k] = URL.createObjectURL(blob));
    })().finally(() => { if (mediaReads.get(k) === request) mediaReads.delete(k); });
    mediaReads.set(k, request);
  }
  return mediaReads.get(k);
}
let pictureObserver;
function loadPicture(el) {
  if (!el.isConnected) return;
  media(el.dataset.album, el.dataset.pic).then(url => {
    if (!url || !el.isConnected) return;
    if (el.tagName === 'IMG') el.src = url;
    else el.style.backgroundImage = `url(${url})`;
  }).catch(() => {});
}
function lazyPictures(root) {
  if (!pictureObserver && 'IntersectionObserver' in window) {
    pictureObserver = new IntersectionObserver(items => {
      for (const x of items) if (x.isIntersecting) {
        pictureObserver.unobserve(x.target); loadPicture(x.target);
      }
    }, { rootMargin: '320px 0px' });
  }
  for (const el of $$('[data-pic]', root)) pictureObserver ? pictureObserver.observe(el) : loadPicture(el);
}
// stream big files (video/audio): GitHub gives a direct download link, so playback starts at once instead of downloading it all first
async function mediaStream(eid, name) {
  try {
    const r = await fetch(`${API}${repo()}/contents/${eid}/${name}?ref=media&t=${Date.now()}`, { headers: { Authorization: 'Bearer ' + cfg.token, Accept: 'application/vnd.github+json' } });
    if (r.ok) { const j = await r.json(); if (j && j.download_url) return j.download_url; }
  } catch (e) { }
  return media(eid, name);
}
const THREE_D = new Set(['badia3d', 'city3d', 'city3d_night']);
const QUAL = [['fast', 'سريع'], ['high', 'عالي'], ['max', 'أقصى']];
const PACES = [['slow', 'بطيء'], ['normal', 'عادي'], ['fast', 'سريع']];
const LENS = [[30, '٣٠ ث'], [45, '٤٥ ث'], [60, 'دقيقة'], [90, 'دقيقة ونص']];
function is3d(sid, styles) { return THREE_D.has(sid) || ((styles || []).find(x => x.id === sid) || {}).engine === '3d'; }
// the drawn episode the engine will use for today (approved ones first, then list order); no drawing needed
async function drawnPick(q, st) {
  const used = (st.days || {})[today()];
  const ms = (await Promise.all((q.items || []).map(i => getMeta(i).catch(() => ({}))))).filter(m => m.status === 'rendered' && !m.youtube_id && !m.deleted && m.id !== used);
  return ms.find(m => m.approved) || ms[0] || null;
}
// «أوافق»: from the list, the episode page, or the button under a notification
async function approveEp(id, btn) {
  if (VIEWER()) return toast('حسابك للمشاهدة بس', 'err');
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin"></span>'; }
  try {
    await updJSON(metaPath(id), x => ({ ...x, approved: true }));
    // An approval is not an instruction to publish immediately. Let the
    // runner compare the saved time in the channel's timezone.
    toast('تمت الموافقة. ركن يتحقّق من موعد الحلقة', 'ok');
    await clockCheck(true);
    clearCache(); route(true);
  } catch (e) { toast(e.message, 'err'); if (btn) { btn.disabled = false; btn.textContent = '✓ أوافق'; } }
}
function estMin(sid, q, styles, st, lenSec = 60) {   // learned from past runs (state.json), scaled by length and quality
  st = st || {};
  const eng = (sid || '').startsWith('hybrid') ? 'hybrid' : (sid || '').startsWith('cine_') ? 'cine' : ((styles || []).find(x => x.id === sid) || {}).engine;
  const k = eng === 'toon3d' || sid === 'toon3d' ? 'toon3d' : is3d(sid, styles) ? '3d_' + (q || 'high') : ['aiworld', 'cine', 'hybrid'].includes(eng) ? eng : '2d';
  const rates = st.render_rates?.[k];
  if (Array.isArray(rates)) {
    const sorted = rates.filter(r => Number.isFinite(r) && r > 0).sort((a,b) => a - b);
    if (sorted.length) {
      const m = Math.floor(sorted.length / 2);
      const median = sorted.length % 2 ? sorted[m] : (sorted[m-1] + sorted[m]) / 2;
      return Math.round(median * Math.max(1, lenSec) / 60) + 3;
    }
  }
  if (k === 'toon3d') return Math.round(24 * Math.max(0.25, lenSec / 60)) + 3;
  if (eng === 'aiworld' || (sid || '').startsWith('ai')) return Math.round(6 * Math.max(0.6, lenSec / 60)) + 4;
  if (eng === 'cine') return Math.round(12 * Math.max(0.7, lenSec / 60));   // waiting for the picture engine, plus our editor
  if (eng === 'hybrid') return Math.round(6 * Math.max(0.6, lenSec / 60)) + 12;   // a few 3D backgrounds
  if (!is3d(sid, styles)) return Math.round(6 * Math.max(0.6, lenSec / 60)) + 2;
  const f = { fast: 0.65, high: 1, max: 1.45 }[q || 'high'] || 1;
  return Math.min(125, Math.round(95 * f * Math.max(0.6, lenSec / 60)) + 3);   // the renderer keeps itself within ~2 hours
}
function fmtMin(m) {
  const v = Math.max(1, Math.round(m)), hours = Math.floor(v / 60), mins = v % 60;
  const h = hours < 3 ? ['', 'ساعة', 'ساعتين'][hours] : num(hours) + (hours <= 10 ? ' ساعات' : ' ساعة');
  const t = mins < 3 ? ['', 'دقيقة', 'دقيقتين'][mins] : num(mins) + (mins <= 10 ? ' دقائق' : ' دقيقة');
  return [h,t].filter(Boolean).join(' و');
}
function chooser({ title, styles, st, s, cur = {}, withLength = false, okText = 'ابدأ' }) {
  return new Promise(res => {
    let sty = cur.style || s.default_style || 'auto', q = cur.q3d || s.quality_3d || 'high', len = +(cur.length || s.story_seconds || 60), pace = cur.pace || s.tts_pace || 'normal';
    const w = document.createElement('div'); w.className = 'sheet-bg';
    const opts = [['auto', 'تلقائي']].concat(styles.filter(x => x.status === 'ready').map(x => [x.id, (x.name || x.owner_name || 'ستايل') + (x.builtin ? '' : x.engine === '3d' ? ' (3D)' : x.engine === 'hybrid' ? ' (عالم 3D)' : '')]));
    const draw = () => {
      const three = is3d(sty, styles);
      w.innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><div class="sheet-msg" style="text-align:start">${esc(title)}</div>
        <div><span class="l">الستايل</span><div class="pills">${opts.map(([v, t]) => `<button data-cs="${esc(v)}" class="${v === sty ? 'on' : ''}">${esc(t)}</button>`).join('')}</div></div>
        ${three ? `<div><span class="l">دقة الـ3D</span><div class="seg">${QUAL.map(([v, t]) => `<button data-cq="${v}" class="${v === q ? 'on' : ''}">${t}</button>`).join('')}</div></div>` : ''}
        ${withLength ? `<div><span class="l">رتم الراوي</span><div class="seg">${PACES.map(([v, t]) => `<button data-cp="${v}" class="${v === pace ? 'on' : ''}">${t}</button>`).join('')}</div></div>` : ''}
        ${withLength ? `<div><span class="l">طول القصة</span><div class="seg">${LENS.map(([v, t]) => `<button data-cl="${v}" class="${v === len ? 'on' : ''}">${t}</button>`).join('')}</div></div>` : ''}
        <div class="banner ok small">⏱ تقدير مبدئي للرسم${!withLength && !cur.duration && !cur.video_duration ? ' لدقيقة فيديو' : ''} · ${fmtMin(estMin(sty, q, styles, st, withLength ? len : +cur.duration || +cur.video_duration || 60))}${three ? ' · لو الجهاز أبطأ يخفف الدقة لحاله عشان يخلص' : ''}</div>
        <div class="btns"><button class="btn pri" data-k="1">${esc(okText)}</button><button class="btn ghost" data-k="0">إلغاء</button></div></div>`;
    };
    w.onclick = e => {
      const b = e.target.closest('button');
      if (b && b.dataset.cs !== undefined) { sty = b.dataset.cs; draw(); return; }
      if (b && b.dataset.cq) { q = b.dataset.cq; draw(); return; }
      if (b && b.dataset.cl) { len = +b.dataset.cl; draw(); return; }
      if (b && b.dataset.cp) { pace = b.dataset.cp; draw(); return; }
      const k = b ? b.dataset.k : (e.target === w ? '0' : undefined);
      if (k === undefined) return;
      w.classList.add('out'); setTimeout(() => w.remove(), 180);
      res(k === '1' ? { style: sty, q3d: q, length: len, pace, est: estMin(sty, q, styles, st, withLength ? len : +cur.duration || +cur.video_duration || 60) } : null);
    };
    draw(); document.body.appendChild(w);
  });
}
const ACT_AR = { check: 'فحص موعد النشر', process: 'تفريغ مقطع', topic: 'كتابة قصة ورسمها', prepare: 'تجهيز حلقة اليوم', render: 'رسم حلقة', replan: 'رسم حلقة من جديد',
  edit: 'تعديل حلقة', remix: 'تعديل الصوت', publish: 'رفع على يوتيوب', style: 'تحليل ستايل', style_test: 'صورة تجربة', cine_demo: 'صور الستايلات', remind: 'تذكير', alert: 'تنبيه', tick: 'فحص الجدول' };
const HEAVY = new Set(['process', 'topic', 'render', 'replan', 'edit', 'remix', 'publish', 'prepare']);
const PHASE = {
  audio: 'استلام الصوت', transcribe: 'تفريغ الصوت', correct: 'تدقيق النص', story: 'كتابة القصة', narrate: 'تسجيل الراوي',
  load: 'قراءة ملفات الحلقة', script: 'كتابة المشاهد', stage: 'توزيع الأدوار واللقطات', review: 'مراجعة الحوار والحركة',
  reuse: 'فحص المشاهد المحفوظة', edit: 'تعديل المشاهد', setup: 'تجهيز الرسم', background: 'تجهيز الخلفيات',
  probe: 'اختبار سرعة جهاز الرسم', draw: 'رسم الإطارات', blender: 'رسم المشاهد ثلاثية الأبعاد', compose: 'رسم الفيديو وتركيبه',
  mix: 'مزج الصوت', encode: 'تصدير الفيديو', thumbnail: 'تجهيز المعاينة', save: 'حفظ الملفات', sync: 'مزامنة النتيجة',
  changed: 'تغيّر الموعد أو الإذن', wait: 'انتظار موعد النشر', publish: 'الرفع إلى يوتيوب', style: 'تحليل الستايل', pick: 'اختيار حلقة اليوم'
};
const actionsUrl = () => 'https://github.com/' + encodeURIComponent(cfg.owner) + '/' + encodeURIComponent(cfg.repo) + '/actions';
const runTitle = (action, id) => (action + ' ' + (id || '')).trim();
const runStart = r => Date.parse(r.run_started_at || r.created_at);
const phaseName = row => Object.prototype.hasOwnProperty.call(PHASE, row.key) ? PHASE[row.key] : 'التنفيذ';
const elapsed = sec => sec < 60 ? num(Math.max(0, Math.floor(sec))) + ' ث' : num(Math.floor(sec / 60)) + ' د' + (sec % 60 >= 1 ? ' و' + num(Math.floor(sec % 60)) + ' ث' : '');
const PEND_MS = 3 * 60000;
function pend() { try { const p = JSON.parse(localStorage.getItem('rukn_pend') || '{}'); for (const k in p) if (Date.now() - p[k].at > PEND_MS) delete p[k]; return p; } catch (e) { return {}; } }
function setPend(key, v) { const p = pend(); if (v) p[key] = v; else delete p[key]; localStorage.setItem('rukn_pend', JSON.stringify(p)); }
const INFLIGHT = new Set();
let lastBtn = null;
document.addEventListener('click', e => { const b = e.target.closest && e.target.closest('button'); if (b) lastBtn = { b, at: Date.now() }; }, true);

// Share reads between the sheet and banner. Never cache a write or a pre-dispatch duplicate check.
const liveReads = new Map();
function liveRead(path, ms = 7000) {
  const old = liveReads.get(path);
  if (old && old.until > Date.now()) return old.value;
  for (const [k, v] of liveReads) if (v.until <= Date.now()) liveReads.delete(k);
  const value = gh(path, { cache: 'no-store' });
  liveReads.set(path, { value, until: Date.now() + ms });
  return value;
}
async function runningJobs(fresh = false) {
  const groups = await Promise.all(['in_progress', 'queued'].map(status => {
    const path = `${repo()}/actions/workflows/${WF}/runs?status=${status}&per_page=20`;
    return fresh ? gh(path, { cache: 'no-store' }) : liveRead(path);
  }));
  const jobs = new Map();
  for (const g of groups) for (const r of g?.workflow_runs || []) {
    const [act, id = ''] = String(r.display_title || '').trim().split(/\s+/, 2);
    if (Object.prototype.hasOwnProperty.call(ACT_AR, act) && !jobs.has(r.id))
      jobs.set(r.id, { run: r.id, act, id, status: r.status, at: runStart(r), raw: r });
  }
  return [...jobs.values()];
}
async function snapshot(run) {
  try {
    const path = `${repo()}/contents/current.json?ref=rukn-progress`;
    const file = run.status === 'completed' ? await gh(path, {cache:'no-store'}) : await liveRead(path);
    const snap = file?.content && JSON.parse(b64dec(file.content));
    if (snap?.format === 'rukn-progress-1' && String(run.id) === snap.run && (run.run_attempt || 1) === snap.attempt &&
        Number.isFinite(snap.updated) && Array.isArray(snap.steps) && snap.steps.length &&
        snap.steps.every(x => x && Number.isFinite(x.at) && typeof x.key === 'string')) return snap;
  } catch (_) {}
  return null;
}
async function inspectRun(run, previous) {
  if (!['in_progress','completed'].includes(run.status)) return { stage: 'بانتظار دوره' };
  const prior = previous?.snap;
  const valid = prior && prior.run === String(run.id) && prior.attempt === (run.run_attempt || 1);
  const next = await snapshot(run);
  const snap = valid && (!next || prior.updated > next.updated) ? prior : next;
  if (snap || run.status === 'completed') return { snap };
  // Old runners and repositories where checkpoints cannot be published.
  try {
    const result = await liveRead(`${repo()}/actions/runs/${run.id}/jobs`);
    const work = result?.jobs?.find(x => x.name === 'work');
    if (!work) return { stage: 'فحص الطلب' };
    if (work.status !== 'in_progress') return { stage: work.status === 'completed' ? 'انتظار تأكيد النتيجة' : 'بانتظار جهاز متاح' };
    const steps = work.steps || [], cur = steps.find(x => x.status === 'in_progress');
    if (steps.some(x => x.conclusion === 'failure')) return { stage: 'تعذّرت خطوة، بانتظار النتيجة' };
    if (cur?.name === 'Run') return { stage: 'المحرّك يعمل · بانتظار تفاصيل المراحل' };
    if (steps.some(x => x.name === 'Run' && x.conclusion === 'success')) return { stage: 'حفظ النتيجة' };
    return { stage: /packages|python|pip/i.test(cur?.name || '') ? 'تثبيت أدوات الرسم' : 'تجهيز جهاز التشغيل' };
  } catch (_) { return { stage: 'تعذّر تحديث التفاصيل، بحاول من جديد' }; }
}

// The bar always describes the active phase. The workflow is the only source of final success.
function phaseView(p) {
  const s = p?.snap, rows = s?.steps || [], cur = rows[rows.length - 1], ended = !!p?.result;
  const stopped = s?.failed || p?.result === 'bad' || p?.result === 'cancel';
  const finished = p?.result === 'ok';
  const complete = rows.slice(0, finished ? rows.length : -1).filter(r => !r.partial);
  const last = complete[complete.length - 1];
  const age = s ? Date.now() / 1000 - s.updated : 0;
  const stage = finished ? 'اكتملت العملية' : stopped ? (p?.result === 'cancel' ? 'أُوقفت العملية' : 'تعذّر الإكمال') + (cur ? ' عند ' + phaseName(cur) : '') :
    cur ? phaseName(cur) : p?.stage || 'بانتظار دوره';
  const measured = !ended && !stopped && Number.isSafeInteger(cur?.total) && cur.total > 0 &&
    Number.isSafeInteger(cur.done) && cur.done >= 0 && cur.done <= cur.total;
  const pct = measured ? Math.floor(100 * cur.done / cur.total) : null;
  const unit = cur?.key === 'stage' ? 'لقطة' : cur?.key === 'script' ? 'مقطع نصّي' : 'إطار';
  const count = measured && cur.key !== 'blender' ? num(cur.done) + ' من ' + num(cur.total) + ' ' + unit : '';
  let detail = '';
  if (p?.offline && !ended) detail = 'انقطع التحديث · بحاول من جديد';
  else if (!ended && !stopped && cur) {
    if (cur.key === 'wait') detail = 'الملف جاهز · ركن يراجع الموعد قبل الرفع';
    else if (age > 90 || age < -30) detail = 'بانتظار تحديث جديد من المحرّك';
    else if (pct === 100) detail = 'بانتظار تأكيد المرحلة';
    else if (measured && Number.isFinite(cur.eta) && cur.eta > 0) {
      const left = cur.eta - Math.max(0, age);
      if (left > 0) detail = 'باقي للمرحلة ' + (left < 60 ? 'أقل من دقيقة تقريبًا' : 'نحو ' + fmtMin(Math.ceil(left / 60)));
      else detail = 'بانتظار قياس جديد';
    } else if (measured && ['draw','encode','compose'].includes(cur.key)) detail = 'جاري قياس السرعة';
  }
  return { stage, rows, complete, last, ended, finished, stopped, pct, count, detail };
}
function meter(v) {
  return v.pct == null ? '' : `<span class="phasebar" role="progressbar" aria-label="${esc(v.stage)}" aria-valuenow="${v.pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${v.pct}%"></i></span>`;
}
function phaseCard(p, at, full) {
  const v = phaseView(p);
  const stamp = p?.end || Date.now();
  const spent = at ? (v.ended ? 'المدة ' : 'مضى ') + elapsed((stamp - at) / 1000) : '';
  const total = v.complete.length, badge = total === 1 ? 'اكتملت مرحلة' : total === 2 ? 'اكتملت مرحلتان' : 'اكتملت ' + num(total) + (total < 11 ? ' مراحل' : ' مرحلة');
  const done = !full && v.last ? `<span class="phase-done">✓ تمّ ${esc(phaseName(v.last))}</span>` : '';
  const rows = !full || !v.rows.length ? '' : `<div class="phase-list">${v.rows.map((r,i) => {
    const next = v.rows[i + 1], working = !next && !v.ended && !v.stopped, bad = !next && v.stopped;
    const end = next?.at || (v.ended && r.key === 'sync' ? p.end / 1000 : (!working ? p.snap.updated : null));
    const time = end && end > r.at ? elapsed(end - r.at) : '';
    const mark = r.partial ? '!' : bad ? '×' : working ? '<i class="spin"></i>' : '✓';
    return `<div class="phase-step ${working ? 'is-now' : r.partial || bad ? 'is-err' : ''}"><span class="phase-mark">${mark}</span><span class="grow">${esc(phaseName(r))}</span><small>${r.partial ? 'غير مكتملة' : bad ? 'توقّفت' : working ? 'الآن' : 'تمّ' + (time ? ' · ' + time : '')}</small></div>`;
  }).join('')}</div>`;
  return `<span class="phase-live${v.stopped ? ' is-err' : ''}">
    <span class="phase-row"><b class="grow">${esc(v.stage)}</b>${v.pct === null ? '' : `<b class="phase-pct">${num(v.pct)}٪</b>`}</span>
    ${meter(v)}${v.count ? `<span class="phase-amount">${v.count}</span>` : ''}
    ${v.detail ? `<span class="phase-note">${v.detail}</span>` : ''}
    <span class="phase-row phase-foot">${done || (total ? `<b>✓ ${badge}</b>` : '<span></span>')}<span>${spent}</span></span></span>${rows}`;
}
let prog = {}, busyHidden = false, lastJob = null, pollT, polling;
function showBusy() {
  let el = $('.busy');
  if (!busy || busyHidden) { el?.remove(); return; }
  const host = $('main'); if (!host) return;
  if (!el || el.parentNode !== host) {
    el?.remove(); el = document.createElement('div'); el.className = 'busy phase-banner';
    el.innerHTML = '<button class="grow phase-open" aria-label="عرض مراحل العملية"></button><button class="x" aria-label="إخفاء">✕</button>';
    host.prepend(el);
    el.querySelector('.phase-open').onclick = procSheet;
    el.querySelector('.x').onclick = () => { busyHidden = true; el.remove(); toast('تابع المراحل من «العمليات»'); };
  }
  const button = el.querySelector('.phase-open');
  const label = (busy.action === 'process' && prog.snap?.steps.some(s => s.key === 'load')) ? 'تجهيز الحلقة' : busy.label;
  button.innerHTML = `<span class="phase-caption">${esc(label)} · عرض المراحل ‹</span>` + phaseCard(prog, busy.at, false);
}
function forgetBusy() {
  busy = null; prog = {}; localStorage.removeItem('rukn_busy'); clearTimeout(pollT); showBusy();
}
async function dispatch(action, id = '', arg = '', label = '', expect = 0) {
  const key = action + ':' + id;
  if (INFLIGHT.has(key)) throw new Error('جاري إرسالها… لحظة');
  if (pend()[key]) throw new Error('الطلب وصل، وشغّال عليه. تشوفه في «العمليات»');
  if (busy && busy.action === action && busy.id === id && id && Date.now() - busy.at < 180000) throw new Error('شغّال عليها الحين، انتظر الإشعار');
  INFLIGHT.add(key);
  const btn = lastBtn && Date.now() - lastBtn.at < 1500 && document.contains(lastBtn.b) ? lastBtn.b : null, old = btn && btn.innerHTML;
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin"></span> جاري الإرسال…'; }
  const prev = busy, prevProg = prog, prevHidden = busyHidden;
  const b = { action, id, label: label || ACT_AR[action] || action, at: Date.now(), sending: true };
  busyHidden = false; prog = { stage: 'جاري الإرسال…' }; busy = b; showBusy();
  try {
    if (HEAVY.has(action)) {
      const jobs = await runningJobs(true).catch(() => []);
      const same = jobs.find(j => j.act === action && j.id === id) || (id && jobs.find(j => j.id === id && HEAVY.has(j.act)));
      if (same) throw new Error(`فيه «${ACT_AR[same.act]}» شغّال على هذي الحلقة الحين. انتظره، أو أوقفه من «العمليات».`);
    }
    const path = `${repo()}/actions/workflows/${WF}/dispatches`;
    const request = extra => gh(path, { method: 'POST', body: JSON.stringify({ ref: 'main', inputs: { action, id, arg }, ...extra }) });
    b.at = Date.now();
    let r;
    try { r = await request({ return_run_details: true }); }
    catch (e) {
      // Retry only an explicit rejection of the option. Never retry a timeout or an ambiguous write.
      if (!/GitHub 422:.*return_run_details/i.test(e.message)) throw e;
      r = await request({});
    }
    if (!r) throw new Error('تعذّر الوصول إلى ملف التشغيل في GitHub');
    b.run = r.workflow_run_id || r.id || null;
    delete b.sending;
    liveReads.clear();
    setPend(key, { action, id, at: b.at, run: b.run });
  } catch (e) {
    b.invalid = true;
    if (busy === b) { busy = prev?.invalid ? null : prev; prog = prevProg; busyHidden = prevHidden; showBusy(); if (busy) pollBusy(); }
    throw e;
  } finally {
    INFLIGHT.delete(key);
    if (btn && document.contains(btn)) { btn.disabled = false; btn.innerHTML = old; }
  }
  if (busy !== b) return;
  prog = { stage: 'وصل الطلب · بانتظار دوره' }; localStorage.setItem('rukn_busy', JSON.stringify(b));
  showBusy(); pollBusy();
}
async function findRun(b) {
  if (b.run) return gh(`${repo()}/actions/runs/${b.run}`, { cache: 'no-store' });
  const j = await gh(`${repo()}/actions/workflows/${WF}/runs?event=workflow_dispatch&per_page=30`, { cache: 'no-store' });
  const matches = (j?.workflow_runs || []).filter(r => String(r.display_title).trim() === runTitle(b.action, b.id) &&
    Date.parse(r.created_at) >= b.at - 1000 && Date.parse(r.created_at) < b.at + 180000);
  return matches.length === 1 ? matches[0] : null;
}
async function pollBusy() {
  clearTimeout(pollT);
  const b = busy;
  if (!b || b.sending || polling === b || document.hidden) return;
  polling = b;
  try {
    const run = await findRun(b);
    if (b !== busy) return;
    if (!run) {
      prog = { stage: 'بانتظار ظهور العملية في GitHub' };
      if (Date.now() - b.at > 180000) { forgetBusy(); toast('تعذّر ربط الطلب. تحقّق من «رابط صيانة» في الإعدادات'); }
      return;
    }
    if (!b.run) { b.run = run.id; localStorage.setItem('rukn_busy', JSON.stringify(b)); }
    const state = await inspectRun(run, prog);
    if (b !== busy) return;
    prog = state;
    if (run.status === 'completed') {
      const ok = run.conclusion === 'success' && !state.snap?.failed;
      const cancelled = run.conclusion === 'cancelled';
      lastJob = { ...b, ...state, end: Date.parse(run.updated_at) || Date.now(), result: ok ? 'ok' : cancelled ? 'cancel' : 'bad' };
      setPend(b.action + ':' + b.id, null); forgetBusy(); liveReads.clear();
      resetMedia(); clearCache();
      if (ok) celebrate();
      toast(ok ? '✓ اكتملت العملية · ' + b.label : cancelled ? 'توقّفت العملية' : 'تعذّرت العملية. راجع «رابط صيانة» في الإعدادات', ok ? 'ok' : 'err', 5000);
      if (!$('main')?.dataset.dirty) route(true); return;
    }
  } catch (_) { if (busy === b) prog = { ...prog, offline: true }; }
  finally {
    if (polling === b) polling = null;
    if (busy === b) { showBusy(); pollT = setTimeout(pollBusy, prog.offline ? 20000 : prog.snap ? 12000 : 8000); }
  }
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && busy) pollBusy(); });

function procSheet() {
  const w = document.createElement('div'); w.className = 'sheet-bg';
  w.innerHTML = '<div class="sheet phase-sheet" role="dialog" aria-label="العمليات"><div class="sheet-msg">العمليات</div><div class="mut"><span class="spin"></span> جاري التحديث…</div><button class="btn ghost" data-k="0">إغلاق</button></div>';
  document.body.appendChild(w);
  let timer, closing = false, stopping = false;
  const close = () => { closing = true; clearTimeout(timer); w.classList.add('out'); setTimeout(() => w.remove(), 180); };
  w.onclick = async e => {
    if (e.target === w || e.target.closest('[data-k="0"]')) return close();
    const b = e.target.closest('[data-stop]');
    if (!b || stopping) return;
    stopping = true;
    try {
      if (!await ask('توقف «' + ACT_AR[b.dataset.act] + '»؟ الشغل اللي سواه بيروح.', 'أوقف', true)) return;
      b.disabled = true; b.innerHTML = '<span class="spin"></span>';
      const { stop, act, id } = b.dataset;
      if (!await gh(`${repo()}/actions/runs/${stop}/cancel`, { method: 'POST' })) throw new Error('تعذّر العثور على العملية');
      if (id && /^\d{8}-/.test(id) && HEAVY.has(act)) {
        await updJSON(metaPath(id), x => x.youtube_id || x.status === 'published' ? x :
          ({ ...x, status: 'failed', error: 'أوقفتها أنت', failed_action: act === 'prepare' ? 'render' : act }));
      }
      setPend(act + ':' + id, null);
      if (busy && (busy.run ? String(busy.run) === stop : busy.id === id && busy.action === act)) forgetBusy();
      liveReads.clear(); toast('وصل طلب الإيقاف', 'ok');
    } catch (e) { toast(String(e.message).includes('403') ? 'المفتاح يحتاج صلاحية Actions: Read and write' : e.message, 'err'); }
    finally { stopping = false; b.disabled = false; b.textContent = 'أوقف'; }
  };
  async function draw() {
    if (closing || !w.isConnected) return;
    try {
      if (document.hidden || stopping) return;
      const jobs = await runningJobs();
      const p = pend();
      for (const key of new Set([...Object.keys(p), ...INFLIGHT])) {
        const [act, id] = key.split(':'), x = p[key];
        if (jobs.some(j => j.act === act && j.id === id) || (x && Date.now() - x.at > 90000)) continue;
        jobs.unshift({ act, id, at: x?.at || Date.now(), run: 0 });
      }
      const html = await Promise.all(jobs.map(async j => {
        const own = busy?.run && String(busy.run) === String(j.run);
        const [m, info] = await Promise.all([
          /^\d{8}-/.test(j.id) ? getMeta(j.id).catch(() => ({})) : {},
          own ? prog : j.run ? inspectRun(j.raw) : { stage: 'بانتظار تأكيد الطلب' }
        ]);
        const title = ['check','tick'].includes(j.act) && info.snap ? 'التشغيل التلقائي' : ACT_AR[j.act];
        return `<section><div class="proc"><div class="grow"><b>${esc(title)}</b><div class="mut small">${esc(m.title || m.topic || j.id)}</div></div>
          ${j.run ? `<button class="btn sm danger" data-stop="${esc(j.run)}" data-act="${esc(j.act)}" data-id="${esc(j.id)}">أوقف</button>` : ''}</div>${phaseCard(info, j.at, true)}</section>`;
      }));
      if (closing || stopping) return;
      if (lastJob && Date.now() - lastJob.end < 3600000 && !jobs.some(j => j.run === lastJob.run)) {
        html.push(`<section><div class="proc"><b>آخر عملية · ${esc(lastJob.label)}</b></div>${phaseCard(lastJob, lastJob.at, true)}</section>`);
      }
      w.querySelector('.sheet').innerHTML = `<div class="sheet-msg">العمليات</div>${html.join('') || '<div class="mut">ما فيه شي شغّال الحين.</div>'}<button class="btn ghost" data-k="0">إغلاق</button>`;
    } catch (_) {
      const el = w.querySelector('.sheet-msg'); if (el) el.textContent = 'تعذّر التحديث · بحاول من جديد';
    } finally { if (!closing && w.isConnected) timer = setTimeout(draw, 12000); }
  }
  draw();
}

async function putTo(repoPath, path, b64) {
  const cur = await gh(`${repoPath}/contents/${path}?ref=main`);
  await gh(`${repoPath}/contents/${path}`, { method: 'PUT', body: JSON.stringify({ message: 'app: ' + path, content: b64, branch: 'main', ...(cur && cur.sha ? { sha: cur.sha } : {}) }) });
}
function squareIcon(file) {   // crop to a 1024px square PNG
  return new Promise((res, rej) => { const im = new Image(); im.onload = () => { const s = Math.min(im.width, im.height), c = document.createElement('canvas'); c.width = c.height = 1024;
    c.getContext('2d').drawImage(im, (im.width - s) / 2, (im.height - s) / 2, s, s, 0, 0, 1024, 1024); c.toBlob(res, 'image/png'); }; im.onerror = rej; im.src = URL.createObjectURL(file); });
}
async function putSecret(name, value) {
  const k = await gh(`${repo()}/actions/secrets/public-key`); if (!k) throw new Error('403');
  const pk = Uint8Array.from(atob(k.key), c => c.charCodeAt(0));
  const sealed = window.sealBox(new TextEncoder().encode(value), pk);
  let s = ''; sealed.forEach(c => s += String.fromCharCode(c));
  await gh(`${repo()}/actions/secrets/${name}`, { method: 'PUT', body: JSON.stringify({ encrypted_value: btoa(s), key_id: k.key_id }) });
  if (name === 'NTFY_TOPIC') { cfg.ntfy = value; localStorage.setItem('rukn_cfg', JSON.stringify(cfg)); }
}
async function secretsStatus() {
  try { const j = await gh(`${repo()}/actions/secrets?per_page=50`); const have = new Set(((j && j.secrets) || []).map(x => x.name));
    $$('[id^=st_]').forEach(el => { const on = have.has(el.id.slice(3)); el.textContent = on ? '✓ محفوظ' : '— غير موجود'; el.style.color = on ? 'var(--acc2)' : 'var(--mut)'; });
  } catch (e) { $$('[id^=st_]').forEach(el => { el.textContent = '(يحتاج صلاحية Secrets)'; el.style.color = 'var(--warn)'; }); }
  try {   // tell the engine where the app lives (for notification links)
    const url = location.origin + location.pathname;
    const v = await gh(`${repo()}/actions/variables/APP_URL`);
    if (!v) await gh(`${repo()}/actions/variables`, { method: 'POST', body: JSON.stringify({ name: 'APP_URL', value: url }) });
    else if (v.value !== url) await gh(`${repo()}/actions/variables/APP_URL`, { method: 'PATCH', body: JSON.stringify({ name: 'APP_URL', value: url }) });
  } catch (e) { }
}

// ------------------------------------------------------------------ data
const BUILT = [
  { id: 'hybrid_badia', name: 'عالم 3D · بادية', tag: '2D+3D', desc: 'كرتون حر الحركة في بادية ثلاثية الأبعاد', rec: true },
  { id: 'hybrid', name: 'عالم 3D · مدينة', tag: '2D+3D', desc: 'كرتون حر الحركة في مدينة وبحر وبساتين 3D', rec: true },
  { id: 'city3d', name: 'مدينة واقعية', tag: '3D', desc: 'شوارع وسيارات ومبانٍ بإضاءة سينمائية' },
  { id: 'city3d_night', name: 'مدينة بالليل', tag: '3D', desc: 'أنوار الشوارع والمحلات والنوافذ' },
  { id: 'badia3d', name: 'بادية 3D', tag: '3D', desc: 'صحراء وغروب ذهبي وخطوط كرتونية' },
  { id: 'classic2d', name: 'كرتون كلاسيكي', tag: '2D', desc: 'الرسم الأساسي، الأسرع' }].map(x => ({ ...x, status: 'ready', builtin: true }));
// flat cartoon cards in an inked 3D storybook world (free, drawn on GitHub)
const TOON = [
  { id: 'toon3d', name: '★ كرتون 3D حكايات', desc: 'شخصيات كرتون مسطحة تمثّل داخل عالم ثلاثي الأبعاد بخطوط حبر وكاميرا سينمائية تتحرك، مجاني', rec: true }].map(x => ({ ...x, status: 'ready', builtin: true, engine: 'toon3d' }));
// AI-painted worlds with our own animated characters on top (recommended)
const AIW = [
  { id: 'ai3d', name: '✦ عالم AI ثلاثي الأبعاد', desc: 'شخصياتنا المتحركة في عوالم 3D يرسمها الذكاء الاصطناعي، حوالي ٣٠ هللة للحلقة', rec: true },
  { id: 'ai2d', name: '✦ رسم يدوي AI', desc: 'شخصياتنا المتحركة في خلفيات مرسومة باليد بالذكاء الاصطناعي، حوالي ٣٠ هللة للحلقة', rec: true }].map(x => ({ ...x, status: 'ready', builtin: true, engine: 'aiworld' }));
// the cinematic demo styles (paid pictures): their preview pictures are made once by the engine and kept in the media branch
const CINE = [
  { id: 'cine_epic', name: '✦ ملحمة الصحراء', desc: 'صحراء بحجم أفلام الملاحم، غروب ذهبي وغبار' },
  { id: 'cine_kingdoms', name: '✦ الممالك القديمة', desc: 'قصور وأسوار ومدن عظيمة من الزمن القديم' },
  { id: 'cine_oil', name: '✦ لوحة زيتية', desc: 'كأنها لوحة متحف تتحرك، ضربات فرشاة وضوء دافي' },
  { id: 'cine_lanterns', name: '✦ ليل وقناديل', desc: 'ليل عميق، قمر وقناديل وظلال دافية' },
  { id: 'cine_anime', name: '✦ أنمي سينمائي', desc: 'خلفيات مرسومة باليد، غيوم ناعمة وألوان حالمة' },
  { id: 'cine_3d', name: '✦ أنيميشن 3D', desc: 'شخصيات 3D ناعمة بجودة أفلام الأنيميشن' },
  { id: 'cine_magic', name: '✦ عالم الحكايات', desc: 'بساتين وغابات سحرية وأضواء خيالية' },
  { id: 'cine_future', name: '✦ مدينة المستقبل', desc: 'نيون وأبراج ومطر، للخيال العلمي' }].map(x => ({ ...x, status: 'ready', builtin: true, engine: 'cine' }));
async function loadCore(withStyles = true) {
  const [s, q, st, mine] = await Promise.all([getJSON('data/settings.json', {}), getJSON('data/queue.json', { items: [], ideas: [] }),
    getJSON('data/state.json', {}), withStyles ? getJSON('data/styles.json', []) : []]);
  window.SETTINGS = s; window.STATE = st; q.items = q.items || []; q.ideas = q.ideas || [];
  const ids = new Set(BUILT.concat(TOON, AIW, CINE).map(x => x.id)); const own = (Array.isArray(mine) ? mine : []).filter(x => !ids.has(x.id));
  return { s, q, st, styles: TOON.concat(AIW, BUILT, CINE, own), own };
}
const metaPath = id => `data/episodes/${id}/meta.json`;
const getMeta = id => getJSON(metaPath(id), { id });
const newId = () => new Date().toISOString().slice(0, 10).replace(/-/g, '') + '-' + Math.random().toString(16).slice(2, 8);

// ------------------------------------------------------------------ layout
function page(html, tab, foot = '') {
  paint(html, tab, foot);   // draw at once so every button exists right away (the fade comes from CSS)
}
function paint(html, tab, foot) {
  pictureObserver?.disconnect();
  $('#app').innerHTML = `<main>${html}</main>` + (foot ? `<div class="foot"><div>${foot}</div></div>` :
    tab ? `<nav class="tabs">${[['home', 'الرئيسية', ICON.home], ['queue', 'القائمة', ICON.list], ['styles', 'الستايلات', ICON.pal], ['settings', 'الإعدادات', ICON.set]]
      .map(([h, t, i]) => `<a href="#${h}" class="${h === tab ? 'on' : ''}"><i class="ic">${i}</i>${t}</a>`).join('')}</nav>` : '');
  if (!SILENT) window.scrollTo(0, 0); else $('main').classList.add('noanim');
  enhancePickers();
  showBusy();
}
// the phone's own pickers look dated (and the time one crashes inside the app): use our own sheets instead
function sheet(title, inner, onReady) {
  const w = document.createElement('div'); w.className = 'sheet-bg';
  w.innerHTML = `<div class="sheet"><div class="sheet-msg">${esc(title)}</div>${inner}</div>`;
  const close = () => { w.classList.add('out'); setTimeout(() => w.remove(), 180); };
  w.onclick = e => { if (e.target === w || (e.target.closest && e.target.closest('[data-close]'))) close(); };
  document.body.appendChild(w); onReady && onReady(w, close); return close;
}
const t12 = (hhmm, short = false) => { const [h, m] = String(hhmm || '18:00').split(':').map(Number); const ap = h < 12 ? (short ? 'ص' : 'صباحًا') : (short ? 'م' : 'مساءً');
  return `${arD(h % 12 || 12)}:${arD(String(m || 0).padStart(2, '0'))} ${ap}`; };
const arD = s => String(s).replace(/\d/g, d => '٠١٢٣٤٥٦٧٨٩'[d]);
function enhancePickers() {
  for (const sel of $$('select:not([data-x])')) {
    sel.dataset.x = '1'; sel.style.display = 'none';
    const b = document.createElement('button'); b.type = 'button'; b.className = 'field';
    const label = () => { const o = sel.options[sel.selectedIndex]; b.innerHTML = `<span class="grow">${esc(o ? o.text : '')}</span><i class="chev"></i>`; };
    label(); sel.after(b);
    b.onclick = () => {
      const title = (document.querySelector(`label[for="${sel.id}"]`) || {}).textContent || 'اختر';
      sheet(title, `<div class="opts">${[...sel.options].map(o => `<button type="button" data-v="${esc(o.value)}" class="${o.value === sel.value ? 'on' : ''}"><span class="grow">${esc(o.text)}</span><i class="tick"></i></button>`).join('')}</div>
        <button class="btn ghost" data-close>إلغاء</button>`, (w, close) => {
        w.querySelectorAll('[data-v]').forEach(x => x.onclick = () => { sel.value = x.dataset.v; label(); sel.dispatchEvent(new Event('change')); close(); });
        const on = w.querySelector('.opts .on'); if (on) on.scrollIntoView({ block: 'center' });
      });
    };
  }
  for (const inp of $$('input[data-time]:not([data-x])')) {
    inp.dataset.x = '1';
    const b = document.createElement('button'); b.type = 'button'; b.className = 'field';
    const show = () => { const [h, m] = (inp.value || '18:00').split(':').map(Number); const h12 = h % 12 || 12;
      b.innerHTML = `<span class="grow">${arD(h12)}:${arD(String(m).padStart(2, '0'))} ${h < 12 ? 'الصبح' : h < 16 ? 'الظهر' : h < 18 ? 'العصر' : 'المساء'}</span><i class="chev"></i>`; };
    show(); inp.after(b);
    b.onclick = () => {
      let [h, m] = (inp.value || '18:00').split(':').map(Number); let pm = h >= 12; let h12 = h % 12 || 12;
      sheet('وقت النشر', `<div class="tp"><div class="l">الساعة</div><div class="grid6">${[...Array(12)].map((_, i) => `<button data-h="${i + 1}">${num(i + 1)}</button>`).join('')}</div>
        <div class="l">الدقيقة</div><div class="grid6">${[0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55].map(x => `<button data-m="${x}">${arD(String(x).padStart(2, '0'))}</button>`).join('')}</div>
        <div class="seg"><button data-ap="am">صباحًا</button><button data-ap="pm">مساءً</button></div><div class="tp-now"></div></div>
        <div class="btns"><button class="btn pri" data-ok>اعتمد</button><button class="btn ghost" data-close>إلغاء</button></div>`, (w, close) => {
        const draw = () => {
          w.querySelectorAll('[data-h]').forEach(x => x.classList.toggle('on', +x.dataset.h === h12));
          w.querySelectorAll('[data-m]').forEach(x => x.classList.toggle('on', +x.dataset.m === m - m % 5));
          w.querySelectorAll('[data-ap]').forEach(x => x.classList.toggle('on', (x.dataset.ap === 'pm') === pm));
          w.querySelector('.tp-now').textContent = `${arD(h12)}:${arD(String(m).padStart(2, '0'))} ${pm ? 'مساءً' : 'صباحًا'}`;
        };
        w.querySelectorAll('[data-h]').forEach(x => x.onclick = () => { h12 = +x.dataset.h; draw(); });
        w.querySelectorAll('[data-m]').forEach(x => x.onclick = () => { m = +x.dataset.m; draw(); });
        w.querySelectorAll('[data-ap]').forEach(x => x.onclick = () => { pm = x.dataset.ap === 'pm'; draw(); });
        w.querySelector('[data-ok]').onclick = () => { const H = (h12 % 12) + (pm ? 12 : 0);
          inp.value = `${String(H).padStart(2, '0')}:${String(m).padStart(2, '0')}`; show(); inp.dispatchEvent(new Event('change')); close(); };
        draw();
      });
    };
  }
}
const topBar = (title, back = '#home', extra = '') => `<div class="top"><a class="back" href="${back}" aria-label="رجوع">${ICON.back}</a><h1 class="grow page-t">${title}</h1>${extra}</div>`;
const sw = (id, on, label, sub = '') => `<div class="card"><div class="row"><div class="grow"><div>${label}</div>${sub ? `<div class="mut small">${sub}</div>` : ''}</div><button class="sw ${on ? 'on' : ''}" id="${id}" role="switch" aria-checked="${!!on}" aria-label="${esc(label)}"></button></div></div>`;
function bindSw(id, fn) { const b = $('#' + id); if (b) b.onclick = () => { b.classList.toggle('on'); b.setAttribute('aria-checked', b.classList.contains('on')); fn(b.classList.contains('on')); }; }
let SILENT = false;
function loading() { $('#app').innerHTML = `<main class="noanim"><div class="sk" style="height:34px;width:45%"></div><div class="sk" style="height:200px"></div><div class="sk" style="height:70px"></div><div class="sk" style="height:70px"></div></main>`; }

// ------------------------------------------------------------------ views
const clockCode = "// ركن | الفحص الاحتياطي لحسابك. احتفظ بالمفتاح في خصائص المشروع فقط.\nconst RUKN_REPOSITORY = 'saturdayNhdghs/rukn';\nconst RUKN_WF = '/actions/workflows/rukn.yml/';\nfunction installRuknClock() {\n  const props = PropertiesService.getScriptProperties();\n  const info = ruknApi_('/actions/workflows/rukn.yml');\n  if (info.state !== 'active') throw new Error('فعّل ملف تشغيل ركن في GitHub أولًا');\n  const s = ruknFile_('settings.json');\n  if (!s) throw new Error('تعذّر قراءة إعدادات ركن');\n  // This test only verifies the connection. Installation does not publish or dispatch.\n  stopRuknClock();\n  ScriptApp.newTrigger('checkRukn').timeBased().everyMinutes(1).create();\n  props.deleteProperty('RUKN_SENT');\n  console.log('تم تثبيت فحص ركن كل دقيقة');\n}\nfunction stopRuknClock() {\n  ScriptApp.getProjectTriggers().forEach(t => {\n    if (t.getHandlerFunction() === 'checkRukn') ScriptApp.deleteTrigger(t);\n  });\n}\nfunction ruknApi_(path, payload) {\n  const token = PropertiesService.getScriptProperties().getProperty('RUKN_KEY');\n  if (!token) throw new Error('أضف RUKN_KEY إلى Script properties');\n  const opts = {method:payload ? 'post' : 'get', followRedirects:false, muteHttpExceptions:true,\n    headers:{Authorization:'Bearer ' + token.trim(),Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}};\n  if (payload) { opts.contentType = 'application/json'; opts.payload = JSON.stringify(payload); }\n  const response = UrlFetchApp.fetch('https://api.github.com/repos/' + RUKN_REPOSITORY + path, opts);\n  const code = response.getResponseCode();\n  if (code < 200 || code >= 300) throw new Error('GitHub ' + code + ' · راجع صلاحيات المفتاح وصلاحيته واسم المستودع');\n  return code === 204 ? {} : JSON.parse(response.getContentText());\n}\nfunction ruknFile_(name) {\n  const data = ruknApi_('/contents/data/' + name + '?ref=main');\n  return JSON.parse(Utilities.newBlob(Utilities.base64Decode(data.content.replace(/\\s/g,''))).getDataAsString('UTF-8'));\n}\nfunction checkRukn() {\n  const lock = LockService.getScriptLock();\n  if (!lock.tryLock(500)) return;\n  try {\n    const props = PropertiesService.getScriptProperties(), now = new Date();\n    const s = ruknFile_('settings.json');\n    const local = Utilities.formatDate(now, s.timezone || 'Asia/Riyadh', 'yyyy-MM-dd HH:mm');\n    const min = t => Number(t.slice(0,2))*60 + Number(t.slice(3,5));\n    const slot = s.publish_time || '18:00';\n    const diff = min(slot) - min(local.slice(11));\n    const day = local.slice(0,10);\n    const lead = Math.max(1, Number(s.review_hours) || 2) * 60 + 150;\n    if (diff > lead || diff < -360) return;\n    const tight = diff <= 15 && diff >= -10;\n    const gap = tight ? 2 : diff < 0 ? 10 : 15;\n    const last = (props.getProperty('RUKN_SENT') || '').split('|');\n    if (last[0] === day + slot && now.getTime()-Number(last[1]) < gap*60000 && !(tight && last[2] !== 'wait')) return;\n    const state = ruknFile_('state.json');\n    const id = (state.days || {})[day];\n    if (id) {\n      if (diff > 15) return;\n      if (!/^[\\w-]+$/.test(id)) throw new Error('معرّف الحلقة غير صالح');\n      const m = ruknFile_('episodes/' + id + '/meta.json');\n      if (m.youtube_id || m.deleted || ['scheduled','published','check_youtube','publishing'].includes(m.status)) return;\n      if (m.status !== 'rendered' && !(m.status === 'failed' && m.failed_action === 'publish' && m.retries < 2)) return;\n      if (!(m.approved || s.factory || s.if_no_review === 'auto') && (diff > 0 || (state.reminded || {})[day])) return;\n    }\n    const runs = ruknApi_(RUKN_WF + 'runs?per_page=12').workflow_runs || [];\n    if (runs.some(r => r.status !== 'completed')) return;\n    // Do not duplicate a recent GitHub check. Use a shorter interval near the deadline.\n    if (runs.some(r => (r.event === 'schedule' || /^check\\b/.test(r.display_title || '')) &&\n        r.conclusion === 'success' && now.getTime() - Date.parse(r.created_at) < (tight ? 60 : 240)*1000)) return;\n    ruknApi_(RUKN_WF + 'dispatches', {ref:'main',inputs:{action:'check',id:'',arg:''}});\n    props.setProperty('RUKN_SENT', [day + slot, String(now.getTime()), tight ? 'wait' : 'regular'].join('|'));\n  } finally { lock.releaseLock(); }\n}\n";
function clockInstructions() {
  sheet('الفحص والجوال مقفل', `<div class="clock-help">
    <p>يستمر فحص GitHub بعد إغلاق التطبيق، وقد يتأخر. هذا المؤقّت الإضافي يراجع الوقت كل دقيقة ويطلب من ركن فحص الدور عند الحاجة. لا يرفع فيديوهات.</p>
    <p>١. افتح مشروعًا خاصًا بك في Google Apps Script من المتصفّح. على الجوال اختر «موقع سطح المكتب». الصق الكود مكان المحتوى الافتراضي واحفظه.</p>
    <div class="btns"><button class="btn sm pri" id="copyClock">نسخ الكود</button><a class="btn sm" target="${NATIVE() ? '_self' : '_blank'}" rel="noopener noreferrer" href="https://script.new/">فتح المشروع</a></div>
    <p>٢. أنشئ مفتاح GitHub محدودًا بمستودع <bdi>${esc(cfg.repo)}</bdi> فقط، مع <bdi dir="ltr">Actions · Read and write</bdi><br><bdi dir="ltr">Contents · Read-only</bdi>. لا تستخدم مفتاح ركن الأساسي.</p>
    <a class="btn sm" href="https://github.com/settings/personal-access-tokens/new" rel="noopener noreferrer" target="${NATIVE() ? '_self' : '_blank'}">إنشاء مفتاح محدود</a>
    <p>٣. في إعدادات المشروع <bdi>Project Settings → Script properties</bdi> أضف <bdi>RUKN_KEY</bdi> وضع المفتاح في القيمة. لا تلصقه داخل الكود ولا تشارك المشروع.</p>
    <p>٤. شغّل <bdi>installRuknClock</bdi> مرة واحدة ووافق على الأذونات. راقب <bdi>Executions</bdi> للتأكد من نجاح الفحوص. لإيقاف المؤقّت شغّل <bdi>stopRuknClock</bdi>.</p>
    </div><button class="btn ghost" data-close>إغلاق</button>`, w => {
      w.querySelector('.sheet').classList.add('clock-sheet');
      w.querySelector('#copyClock').onclick = () => {
        const name = cfg.owner + '/' + cfg.repo;
        if (!/^[\w.-]+\/[\w.-]+$/.test(name)) return toast('راجع اسم المستودع', 'err');
        copyText(clockCode.replace('saturdayNhdghs/rukn', name));
      };
    });
}
function localMinutes(s, date = new Date()) {
  const time = new Intl.DateTimeFormat('en-GB', {timeZone:s.timezone || 'Asia/Riyadh',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(date);
  const minutes = v => { const [h,m] = v.split(':').map(Number); return h*60 + m; };
  return minutes(s.publish_time || '18:00') - minutes(time);
}
let checking = false;
async function clockCheck(manual = false) {
  if (!cfg.token || !USER || VIEWER() || checking || document.hidden) return;
  const status = $('#clockStatus'), button = $('#clockNow');
  const tell = t => { if (status?.isConnected) status.textContent = t; };
  checking = true;
  if (button) button.disabled = true;
  try {
    const s = await getJSON('data/settings.json', {}, true);
    const delta = localMinutes(s);
    const key = 'rukn_clock_' + repo() + '_' + s.publish_time;
    const urgent = delta <= 15 && delta >= -10;
    const near = delta <= Math.max(1, Number(s.review_hours || 2)) * 60 + 150 && delta >= -360;
    if (!manual && !near && !status) return;
    const history = await gh(`${repo()}/actions/workflows/${WF}/runs?per_page=20`, {cache:'no-store'});
    if (!history?.workflow_runs) throw new Error('تعذّر قراءة سجل التشغيل');
    const runs = history.workflow_runs;
    const checks = runs.filter(r => r.event === 'schedule' || /^check\b/.test(r.display_title || ''));
    const active = runs.find(r => r.status !== 'completed');
    const latest = checks[0];
    const when = latest ? new Date(latest.created_at).toLocaleString('ar-EG',{hour:'numeric',minute:'2-digit',day:'numeric',month:'short',timeZone:s.timezone || 'Asia/Riyadh'}) : '';
    if (active) {
      tell(checks.includes(active) ? 'فحص ركن قيد التنفيذ' : 'هناك عملية شغّالة. سيُعاد الفحص بعد انتهائها.');
      return;
    }
    tell(latest ? 'آخر تشغيل للفحص · ' + when + (latest.conclusion === 'success' ? '' : ' · راجع رابط صيانة') : 'لم يظهر فحص ضمن آخر العمليات');
    if (!manual) {
      const gap = urgent ? 90000 : 600000;
      if (!near || Date.now() - Number(localStorage.getItem(key) || 0) < gap ||
          (latest && Date.now() - Date.parse(latest.created_at) < gap)) return;
      const st = await getJSON('data/state.json', {}, true);
      const day = new Intl.DateTimeFormat('en-CA', { timeZone:s.timezone || 'Asia/Riyadh' }).format(new Date());
      const id = st.days?.[day];
      if (id) {
        if (delta > 15) return;
        const m = await getJSON(metaPath(id), {}, true);
        if (m.youtube_id || m.deleted || ['published','publishing','check_youtube','scheduled'].includes(m.status)) return;
        if (!(s.factory || s.if_no_review === 'auto' || m.approved) && (delta > 0 || st.reminded?.[day])) return;
      }
    }
    if (document.hidden || !cfg.token || !USER || VIEWER() || INFLIGHT.size) return;
    // Ask the server to evaluate the actual clock and permissions. No direct publish command.
    const sent = await gh(`${repo()}/actions/workflows/${WF}/dispatches`, {
      method:'POST',body:JSON.stringify({ref:'main',inputs:{action:'check',id:'',arg:''}})
    });
    if (!sent) throw new Error('لم يصل طلب الفحص');
    localStorage.setItem(key,String(Date.now())); liveReads.clear();
    tell('وصل طلب الفحص إلى GitHub · تابع النتيجة من العمليات');
  } catch (_) { tell('تعذّر تحديث الفحص. راجع رابط صيانة.'); }
  finally { checking = false; if (button) button.disabled = false; }
}
setInterval(() => clockCheck(), 60000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) clockCheck(); });
setTimeout(() => clockCheck(), 2500);

function youtubeNotice(m, s) {
  if (m.status === 'check_youtube' && !m.youtube_id) return '<a href="https://studio.youtube.com/" target="_blank" rel="noopener">تعذّر تأكيد الرفع. تحقّق في YouTube Studio قبل إعادة المحاولة ↗</a>';
  if (!m.youtube_id || (!m.scheduled_at && m.status !== 'check_youtube')) return '';
  const date = m.scheduled_at && new Date(m.scheduled_at);
  const time = date && !isNaN(date) ? date.toLocaleString('ar-EG', { timeZone: s.timezone || 'Asia/Riyadh', hour:'numeric', minute:'2-digit', day:'numeric', month:'short' }) : '';
  return `<div class="mut small">${time ? 'موعد يوتيوب · ' + esc(time) : 'رُفع الفيديو ولم يتأكد الموعد. راجع يوتيوب قبل أي محاولة جديدة.'}</div>
    <a href="https://studio.youtube.com/video/${encodeURIComponent(m.youtube_id)}/edit" target="_blank" rel="noopener">متابعة الفيديو في YouTube Studio ↗</a>`;
}
async function vHome() {
  const { s, q, st } = await loadCore(false);
  const tid = (st.days || {})[today()];
  const tm = tid ? await getMeta(tid) : null;
  const left = q.items.length;
  let todayHtml;
  if (tm) {
    const th = blobs[tid + '/thumb.jpg'];
    const go = tm.status === 'needs_review' ? `#review=${tid}` : `#editor=${tid}`;
    todayHtml = `<div class="card"><div class="row"><b class="grow">حلقة اليوم</b>${chip(tm.status)}</div>
      <div class="row" style="align-items:stretch"><img class="thumb" data-album="${esc(tid)}" data-pic="thumb.jpg" ${th ? `src="${th}"` : ''} alt="">
      <div class="grow" style="display:flex;flex-direction:column;gap:6px"><b class="t-title">${esc(tm.title || 'بدون عنوان')}</b>
      ${tm.source_name ? `<span class="mut">المصدر: ${esc(tm.source_name)}</span>` : ''}
      ${tm.video_duration ? `<span class="mut">المدة: ${fmtT(tm.video_duration)}</span>` : ''}
      ${tm.status === 'rendered' && !tm.approved ? `<span class="mut" style="color:var(--warn);margin-top:auto">${s.if_no_review === 'auto' ? `ينشر تلقائي ${t12(s.publish_time)} لو ما راجعت` : 'ينتظر موافقتك قبل النشر'}</span>` : ''}
      ${tm.approved && tm.status === 'rendered' ? `<span class="mut" style="color:var(--acc2);margin-top:auto">موافَق عليها، تنتشر ${t12(s.publish_time)}</span>` : ''}
      ${youtubeNotice(tm, s)}
      ${tm.status === 'published' && tm.youtube_id ? `<a href="https://youtube.com/shorts/${esc(tm.youtube_id)}" target="_blank" style="margin-top:auto">افتحها في يوتيوب</a>` : ''}
      ${tm.status === 'failed' ? `<span class="mut" style="color:var(--warn)">${esc(tm.error || '')}</span>` : ''}</div></div>
      <div class="btns"><a class="btn pri" href="${go}">راجع الحلقة</a>${tm.status === 'rendered' ? `<a class="btn" href="#publish=${tid}">النشر</a>` : ''}</div></div>`;
  } else {
    const dp = await drawnPick(q, st);
    window.DRAWN = dp;
    todayHtml = dp ? `<div class="card"><b>حلقة اليوم</b><div class="mut">عندك حلقة مرسومة جاهزة: <b>${esc(dp.title || 'بدون عنوان')}</b>. ${dp.approved || s.if_no_review === 'auto' || s.factory ? 'بتنتشر' : 'تنتظر موافقتك، وبتنتشر'} الساعة ${t12(s.publish_time)} بدون رسم جديد.</div>
      <button class="btn ghost" id="prepNow">انشرها الحين</button></div>` : `<div class="card"><b>حلقة اليوم</b><div class="mut">تنتشر الساعة ${t12(s.publish_time)}، وتتجهّز قبلها بـ${num(s.review_hours || 2)} ساعة، وبيجيك إشعار.</div>
      <button class="btn ghost" id="prepNow">جهّز حلقة اليوم الحين</button></div>`;
  }
  document.title = appName();
  page(`<button class="procbtn" id="procBtn" aria-label="العمليات"><span class="dot"></span>العمليات</button><div class="hero"><div class="grow"><div class="hi">${greet()}</div><h1>${esc(appName())}</h1><div class="sub">${tm ? 'حلقة اليوم ' + (STATUS[tm.status] || [''])[0] : 'كل يوم قصة جديدة'}</div></div>${heroArt()}</div>
    ${todayHtml}
    ${left <= (s.alert_threshold || 2) ? `<a class="banner" href="#add">${ICON.warn}<span class="grow">القائمة قربت تخلص: باقي ${num(left)} مقاطع</span><b>أضف</b></a>` : ''}
    <div class="grid3"><div class="stat"><b>${num(left)}</b><span class="mut small">في القائمة</span></div>
      <div class="stat"><b>${num(q.ideas.length)}</b><span class="mut small">أفكار</span></div>
      <div class="stat"><b>${t12(s.publish_time, true)}</b><span class="mut small">وقت النشر</span></div></div>
    <h2>آخر الحلقات</h2>
    <div class="eplist"><div class="sk" style="height:96px"></div></div>
    <a class="btn pri" href="#add">+ أضف مقطع</a>`, 'home');
  const p = $('#prepNow'); if (p) p.onclick = async () => {
    const dp = window.DRAWN;
    if (dp) {
      if (!await ask(`تنشر «${dp.title || 'الحلقة'}» على يوتيوب الحين؟ هي مرسومة، فما تاخذ غير دقايق.`, 'انشرها الحين')) return;
      if (!dp.approved) await updJSON(metaPath(dp.id), x => ({ ...x, approved: true }));
      return dispatch('prepare', today(), 'now', 'نشر «' + (dp.title || 'حلقة اليوم') + '»', 4).catch(e => toast(e.message, 'err'));
    }
    dispatch('prepare', today(), '', 'تجهيز حلقة اليوم').catch(e => toast(e.message, 'err'));
  };
  $('#procBtn').onclick = procSheet;
  runningJobs().then(j => { const n = j.filter(x => x.act !== 'tick' && x.act !== 'check').length; const b = $('#procBtn'); if (b && n) { b.classList.add('live'); b.lastChild.textContent = `العمليات (${num(n)})`; } }).catch(() => 0);
  lazyPictures($('main'));
  loadRecent($('.eplist'), tid);
}

async function loadRecent(list, tid) {
  try {
    const ids = await cached('episodeIds:' + repo(), async () => {
      const dirs = await gh(`${repo()}/contents/data/episodes?ref=main`, {cache:'no-store'});
      return (dirs || []).filter(x => x.type === 'dir').map(x => x.name).sort().reverse();
    });
    if (!list.isConnected) return;
    const wanted = ids.filter(id => id !== tid).slice(0,12);
    const recent = (await Promise.all(wanted.slice(0,8).map(getMeta))).filter(m => !m.deleted);
    if (recent.length < 8 && wanted.length > 8 && list.isConnected)
      recent.push(...(await Promise.all(wanted.slice(8).map(getMeta))).filter(m => !m.deleted).slice(0,8 - recent.length));
    if (!list.isConnected) return;
    list.innerHTML = recent.map(m => `<div class="ep" data-ep="${esc(m.id)}"><a class="epth" href="#${m.status === 'needs_review' ? 'review' : 'editor'}=${esc(m.id)}" aria-label="افتح"><i></i></a>
      <a class="epbody" href="#${m.status === 'needs_review' ? 'review' : 'editor'}=${esc(m.id)}"><b>${esc(m.title || m.topic || 'حلقة ' + (m.id || '').slice(6, 8) + '/' + (m.id || '').slice(4, 6))}</b>
        <span class="mut small">${esc(m.source_name || (m.generated ? 'قصة من Claude' : 'مقطع'))} · ${esc((m.id || '').slice(6, 8) + '/' + (m.id || '').slice(4, 6))}${m.video_duration ? ' · ' + fmtT(m.video_duration) : ''}</span>${chip(m.status)}</a>
      <button class="epmore" data-more="${esc(m.id)}" aria-label="خيارات">⋯</button></div>`).join('') || '<div class="mut">ما فيه حلقات للحين</div>';
    const byId = Object.fromEntries(recent.map(m => [m.id, m]));
    for (const el of $$('.ep', list)) {
      const m = byId[el.dataset.ep];
      if (m && (m.rendered_at || ['rendered', 'published', 'scheduled'].includes(m.status))) {
        const thumb = el.querySelector('.epth i');
        thumb.dataset.album = m.id; thumb.dataset.pic = 'thumb.jpg';
      }
    }
    lazyPictures(list);
    $$('[data-more]', list).forEach(b => b.onclick = () => epMenu(byId[b.dataset.more]));
  } catch (_) {
    if (!list.isConnected) return;
    list.innerHTML = '<button class="btn ghost">تعذّر تحميل الحلقات · حاول مرة ثانية</button>';
    list.firstChild.onclick = () => loadRecent(list, tid);
  }
}

function epMenu(m) {
  const stuck = ['rendering', 'writing', 'transcribing', 'publishing'].includes(m.status) && !(busy && busy.id === m.id);
  const w = document.createElement('div'); w.className = 'sheet-bg';
  w.innerHTML = `<div class="sheet"><div class="sheet-msg">${esc(m.title || m.topic || 'الحلقة')}</div>
    <a class="btn" href="#${m.status === 'needs_review' ? 'review' : 'editor'}=${esc(m.id)}" data-k="0">افتح</a>
    ${m.status === 'failed' || stuck ? `<button class="btn pri" data-k="retry">↻ ${stuck ? 'علقت؟ ' : ''}حاول مرة ثانية</button>` : ''}
    ${m.youtube_id ? `<a class="btn" href="https://youtube.com/shorts/${esc(m.youtube_id)}" target="_blank" data-k="0">افتحها في يوتيوب</a>` : ''}
    <button class="btn danger" data-k="del">احذف من القائمة</button><button class="btn ghost" data-k="0">إلغاء</button></div>`;
  const close = () => { w.classList.add('out'); setTimeout(() => w.remove(), 180); };
  w.onclick = async e => {
    const k = (e.target.closest('[data-k]') || {}).dataset?.k; if (k === undefined && e.target !== w) return; close();
    if (k === 'del') {
      if (!await ask('تحذف الحلقة من القائمة؟' + (m.youtube_id || m.status === 'published' ? ' (ما تنحذف من يوتيوب)' : ''), 'احذف', true)) return;
      await updJSON(metaPath(m.id), x => ({ ...x, deleted: true }));
      await updJSON('data/queue.json', x => { x.items = (x.items || []).filter(y => y !== m.id); return x; }, { items: [], ideas: [] });
      toast('انحذفت', 'ok'); route(true);
    } else if (k === 'retry') {
      const act = m.failed_action || (m.generated && !m.story ? 'topic' : m.status === 'publishing' ? 'publish' : m.status === 'transcribing' ? 'process' : 'render');
      try { await dispatch(act, m.id, '', act === 'publish' ? 'رفع الحلقة على يوتيوب' : act === 'topic' ? 'كتابة القصة ورسمها' : act === 'process' ? 'تفريغ المقطع' : 'رسم الحلقة', act === 'render' ? estMin(m.style, m.q3d, [], window.STATE || {}, m.video_duration || 60) : 0); toast('بدأ من جديد', 'ok'); route(true); }
      catch (er) { toast(er.message, 'err'); }
    }
  };
  document.body.appendChild(w);
}

async function vReview(id) {
  const [m, tr] = await Promise.all([getMeta(id), getJSON(`data/episodes/${id}/transcript.json`)]);
  if (!tr) { page(topBar('مراجعة النص') + `<div class="empty">النص لسه ما جهز. ${chip(m.status)}</div>`); return; }
  const flagged = tr.segments.filter(x => x.flag).length;
  page(topBar('مراجعة النص', '#home', '') + `<div class="mut">${esc(m.title || '')} · ${num(tr.segments.length)} سطر</div>
    <button class="btn" id="loadAu">▶ اسمع المقطع</button><audio id="au" controls style="width:100%;display:none"></audio>
    ${flagged ? `<div class="banner ok">الأسطر المعلّمة (${num(flagged)}) المفرّغ مو متأكد منها. اضغط على أي سطر عشان تسمعه وتعدّله.</div>` : ''}
    ${tr.segments.map((sg, i) => `<div class="line ${sg.flag ? 'flag' : ''}" data-i="${i}"><span class="t" data-play="${sg.start}">${fmtT(sg.start)}</span>
      <textarea class="grow" rows="2" data-i="${i}">${esc(sg.text)}</textarea></div>`).join('')}`, null,
    `<div class="btns"><button class="btn pri" id="ok">اعتمد النص</button></div>`);
  const ensureAu = async () => { const au = $('#au'); if (au.src) return au; $('#loadAu').innerHTML = '<span class="spin"></span> يحمّل الصوت…';
    const u = await mediaStream(id, (await audioName(id)) || 'audio.mp3'); if (!u) { $('#loadAu').textContent = 'الصوت مو موجود'; return null; }
    au.src = u; au.style.display = ''; $('#loadAu').remove(); return au; };
  $('#loadAu').onclick = async () => { const au = await ensureAu(); if (au) au.play(); };
  $$('[data-play]').forEach(e => e.onclick = async () => { const a = await ensureAu(); if (a) { a.currentTime = +e.dataset.play; a.play(); } });
  $$('textarea').forEach(t => { t.style.height = t.scrollHeight + 'px'; t.onfocus = () => { const a = $('#au'); if (a) { a.currentTime = tr.segments[+t.dataset.i].start; } }; });
  $('#ok').onclick = async () => {
    $('#ok').disabled = true;
    $$('textarea').forEach(t => { const sg = tr.segments[+t.dataset.i]; const v = t.value.trim(); if (v !== sg.text) { sg.text = v; sg.words = []; } sg.flag = false; });
    await putJSON(`data/episodes/${id}/transcript.json`, tr, 'app: review text');
    const rendered = ['rendered', 'failed', 'published'].includes(m.status);
    await updJSON(metaPath(id), x => { if (!rendered) x.status = 'ready'; x.text_reviewed = true; return x; });
    if (rendered && await ask('النص تغيّر. أعيد رسم الحلقة بالنص الجديد؟', 'ارسمها')) await dispatch('replan', id, '', 'إعادة رسم الحلقة');
    toast('انحفظ النص'); location.hash = rendered ? `#editor=${id}` : '#home';
  };
}
async function audioName(id) {
  const l = await ghCached(`${repo()}/contents/${id}?ref=media`); if (!Array.isArray(l)) return null;
  const f = l.find(x => x.name.startsWith('audio')); return f && f.name;
}

// Read-only shot notes from the existing episode files. Older plans have no screenplay.
function shotNotes(plan, tr, i) {
  const sc = plan.scenes[i], beat = plan.direction?.beats?.[sc.from];
  const name = id => id === 'narrator' ? 'الراوي' : (plan.characters?.[id]?.name || id || 'غير محدد');
  const cams = { close: 'قريبة', two: 'ثنائية', wide: 'واسعة', pan: 'متحرّكة' };
  const framing = c => (cams[c.camera] || 'عامة') + (c.focus && ['close', 'pan'].includes(c.camera) ? ' على ' + name(c.focus) : '');
  const lines = tr.segments.slice(sc.from, plan.scenes[i+1]?.from ?? tr.segments.length);
  const item = (label, value) => value ? `<div><b style="color:var(--acc)">${esc(label)}</b><div>${esc(value)}</div></div>` : '';
  const speech = Array.isArray(sc.dialogue)
    ? sc.dialogue.map(t => name(t.who) + ' «' + t.quote + '»').join(' · ') || 'سرد بصوت الراوي'
    : lines.map((_, j) => name(plan.speakers?.[sc.from + j])).join(' · ');
  const camera = [sc, ...(sc.changes || []).filter(c => c.camera)].map(framing).join(' ثم ');
  const move = (sc.actors || []).map(a => {
    const mount = a.mount === 'camel' ? 'على الناقة' : a.mount === 'horse' ? 'على الحصان' : '';
    const actions = [a.enter && a.enter !== 'none' ? 'يدخل' : '', mount ? 'يركب ' + (a.mount === 'camel' ? 'الناقة' : 'الحصان') : '',
      Array.isArray(a.x) ? (a.pose === 'run' ? 'ينطلق' : 'يتحرّك') + (a.x[1] > a.x[0] ? ' يمينًا' : ' يسارًا') : '',
      a.exit && a.exit !== 'none' ? 'يغادر' : ''];
    return actions.some(Boolean) ? name(a.id) + ' ' + actions.filter(Boolean).join(' ثم ') : '';
  }).filter(Boolean).join(' · ');
  const bubbles = (sc.props || []).filter(p => p.type === 'speech').map(p => name(p.on) + ' «' + p.text + '»').join(' · ');
  return `<div style="display:grid;gap:9px;line-height:1.7;overflow-wrap:anywhere;padding:10px 0 0">
    ${plan.direction?.review_incomplete ? '<div class="banner">تعذّرت بعض المراجعة الآلية. راجع المتكلمين والصورة.</div>' : ''}
    ${item('نص المشهد', beat?.text || lines.map(l => l.text).join(' '))}
    ${item('ما كتبه المخرج', beat?.action)}
    ${item('الكلام', speech)}
    ${item('الكاميرا', camera)}
    ${item('الحركة', move)}
    ${item('الفقاعات', bubbles)}
    ${item('فكرة الحلقة', plan.direction?.summary)}
  </div>`;
}

async function vEditor(id) {
  const [m, plan, core, tr] = await Promise.all([getMeta(id), getJSON(`data/episodes/${id}/plan.json`), loadCore(), getJSON(`data/episodes/${id}/transcript.json`, {segments:[]})]);
  const video = !!m.rendered_at || ['rendered', 'published', 'publishing'].includes(m.status);
  const scenes = (plan && plan.scenes) || [];
  let sel = 0;
  const styleOpts = [['auto', 'تلقائي']].concat(core.styles.filter(x => x.status === 'ready').map(x => [x.id, (x.name || x.owner_name || 'ستايل') + (x.builtin ? '' : x.engine === '3d' ? ' (3D)' : x.engine === 'hybrid' ? ' (عالم 3D)' : '')]));
  page(topBar('محرّر الحلقة', '#home', chip(m.status)) +
    (m.scheduled_at || m.status === 'check_youtube' ? `<div class="card">${youtubeNotice(m, core.s)}<span class="mut">تعديلاتك هنا لا تغيّر النسخة المرفوعة على يوتيوب.</span></div>` : '') +
    (m.status === 'failed' ? `<div class="banner bad">${esc(errAr(m.error))}</div><button class="btn pri" id="retry">↻ حاول مرة ثانية</button>` : '') +
    (m.status === 'needs_review' || m.status === 'ready' ? `<div class="banner">الحلقة لسه ما انرسمت.</div>
      <div class="btns">${m.status === 'needs_review' ? `<a class="btn" href="#review=${id}">راجع النص</a>` : ''}<button class="btn pri" id="draw">ارسمها الحين</button></div>` : '') +
    (video ? `${player(id)}
      <div class="btns"><button class="btn" id="dlTop">⬇ نزّل الفيديو</button><a class="btn pri" href="#publish=${id}">ارفع على يوتيوب</a></div>` : (m.status === 'rendering' ? '<div class="empty"><span class="spin"></span> يترسم…</div>' : '')) +
    (scenes.length ? `<div class="scenes">${scenes.map((sc, i) => { const t0 = i === 0 ? 0 : ((tr.segments[sc.from] || {}).start || 0);
      return `<button data-sc="${i}" class="${i === 0 ? 'on' : ''}"><b>${num(i + 1)}</b><span class="mut small">${esc(BG_AR[sc.bg] || sc.bg)}${sc.dream ? ' · حلم' : ''}</span><span class="mut small">${fmtT(t0)}</span></button>`; }).join('')}</div>
    <div class="card"><b id="scT">المشهد ١</b>
      <details style="background:var(--s2);border-radius:12px;padding:10px 12px"><summary style="font-weight:700;cursor:pointer">كيف كُتب هذا المشهد؟</summary>
        <div id="shotNotes" aria-live="polite">${shotNotes(plan, tr, 0)}</div>
      </details><label class="l" for="req">اطلب تعديل بالكلام</label>
      <textarea id="req" rows="2" placeholder="مثلاً: خلّ الحرامي يطيح على الأرض"></textarea>
      <div class="pills">${['غيّر الخلفية', 'زِد الحركة', 'خلّ الوجوه أكثر تعبير', 'أضف فقاعة تفكير'].map(x => `<button data-q="${x}">${x}</button>`).join('')}</div>
      <div class="btns"><button class="btn pri" id="apply">طبّق على هذا المشهد</button><button class="btn" id="applyAll">على الحلقة كلها</button></div></div>` : '') +
    `<h2>لمستك</h2>
    <div class="btns"><a class="btn" href="#record=${id}&intro">سجّل مقدمة ${m.has_intro ? '✓' : ''}</a><a class="btn" href="#record=${id}&outro">سجّل ختام ${m.has_outro ? '✓' : ''}</a></div>
    <div class="card"><label class="l" for="lesson">كلمتك في الختام (العبرة)</label><textarea id="lesson" rows="2">${esc(m.lesson || '')}</textarea></div>
    ${sw('mascot', m.mascot_outro !== false, 'شخصية القناة في الختام', 'تقول كلمتك ثم: اشترك عشان يوصلك الجديد')}
    <div class="card"><label class="l" for="style">الستايل</label><select id="style">${styleOpts.map(([v, t]) => `<option value="${esc(v)}" ${m.style === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>
      <div id="qWrap"><span class="l">دقة الـ3D</span><div class="seg">${QUAL.map(([v, t]) => `<button data-eq="${v}" class="${(m.q3d || core.s.quality_3d || 'high') === v ? 'on' : ''}">${t}</button>`).join('')}</div></div>
      <div class="mut small" id="eta"></div>${m.engine_used === 'free' && m.cine_why ? `<div class="banner">انرسمت بالمحرك المجاني بدل السينمائي: ${esc(m.cine_why)}</div>` : ''}${m.gen_cost ? `<div class="mut small">✦ الصور والفيديو السينمائي: ${(m.gen_cost.usd * 3.75).toFixed(2)} ريال (صور ${((m.gen_cost.img + (m.gen_cost.retries || 0)) * 3.75).toFixed(2)} · فيديو ${(m.gen_cost.video * 3.75).toFixed(2)})</div>` : ''}${m.usage ? `<div class="mut small">🔢 استهلاك هذي الحلقة: ${kTok((m.usage.in || 0) + (m.usage.out || 0))} توكن · ${usd(m.usage.cost || 0)}${m.usage.free ? ' · مجاني: ' + kTok(m.usage.free) : ''}</div>` : ''}</div>
    <div class="card"><span class="l">المؤثرات الصوتية في هذي الحلقة</span><div class="seg">${[['off', 'بدون'], ['light', 'خفيفة'], ['normal', 'واضحة']].map(([v, t]) => `<button data-esx="${v}" class="${(m.sfx_level || core.s.sfx_level || 'light') === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <button class="btn" id="remix">طبّق على الصوت بس (دقيقتين)</button><div class="mut small">يغيّر الصوت بدون ما يعيد رسم الحلقة.</div></div>
    <div class="btns"><button class="btn" id="save">احفظ وأعد الرسم</button><button class="btn ghost" id="replan">ارسمها من جديد كليًا</button></div>`,
    null, m.status === 'rendered' || m.status === 'failed' ? `<div class="btns"><a class="btn pri" href="#publish=${id}">التالي: النشر</a></div>` : '');
  mountPlayers();
  const rt = $('#retry'); if (rt) rt.onclick = async () => { const act = m.failed_action || (m.generated && !m.story ? 'topic' : 'render'); rt.disabled = true; rt.innerHTML = '<span class="spin"></span>';
    try { await dispatch(act, id, '', act === 'publish' ? 'رفع الحلقة على يوتيوب' : act === 'topic' ? 'كتابة القصة ورسمها' : 'رسم الحلقة'); toast('بدأ من جديد', 'ok'); route(true); } catch (e) { toast(e.message, 'err'); rt.disabled = false; } };
  const dt = $('#dlTop'); if (dt) dt.onclick = async () => { dt.innerHTML = '<span class="spin"></span>'; await downloadEp(id, m.title); dt.textContent = '⬇ نزّل الفيديو'; };
  $$('[data-sc]').forEach(b => b.onclick = () => { $$('[data-sc]').forEach(x => x.classList.remove('on')); b.classList.add('on'); sel = +b.dataset.sc; $('#scT').textContent = 'المشهد ' + num(sel + 1); $('#shotNotes').innerHTML = shotNotes(plan, tr, sel); });
  $$('[data-q]').forEach(b => b.onclick = () => { $('#req').value = b.dataset.q; });
  const askEdit = async (scene) => { const r = $('#req').value.trim(); if (!r) return toast('اكتب التعديل أول'); await dispatch('edit', id, JSON.stringify({ scene, request: r }), 'تعديل: ' + r.slice(0, 30)); $('#req').value = ''; };
  if ($('#apply')) { $('#apply').onclick = () => askEdit(sel); $('#applyAll').onclick = () => askEdit(-1); }
  bindSw('mascot', v => { m.mascot_outro = v; });
  let eq = m.q3d || core.s.quality_3d || 'high';
  const lenS = +m.duration || +tr?.segments?.[tr.segments.length - 1]?.end || +m.video_duration || 60;
  const eta = () => { const sid = $('#style').value; $('#qWrap').style.display = is3d(sid, core.styles) ? '' : 'none';
    $('#eta').textContent = '⏱ الرسم ياخذ تقريبًا ' + fmtMin(estMin(sid, eq, core.styles, core.st, lenS)); };
  $('#style').onchange = eta; $$('[data-eq]').forEach(b => b.onclick = () => { $$('[data-eq]').forEach(x => x.classList.remove('on')); b.classList.add('on'); eq = b.dataset.eq; eta(); }); eta();
  const expectNow = () => estMin($('#style').value, eq, core.styles, core.st, lenS);
  const saveMeta = () => updJSON(metaPath(id), x => { x.lesson = $('#lesson').value.trim(); x.mascot_outro = $('#mascot').classList.contains('on'); x.style = $('#style').value; x.q3d = eq; return x; });
  let esx = m.sfx_level || core.s.sfx_level || 'light';
  $$('[data-esx]').forEach(b => b.onclick = () => { $$('[data-esx]').forEach(x => x.classList.remove('on')); b.classList.add('on'); esx = b.dataset.esx; });
  $('#remix').onclick = async () => { const b = $('#remix'); b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try { await updJSON(metaPath(id), x => ({ ...x, sfx_level: esx })); await dispatch('remix', id, '', 'تعديل الصوت', 2); toast('بيتعدّل الصوت خلال دقيقتين', 'ok'); }
    catch (e) { toast(e.message, 'err'); } b.disabled = false; b.textContent = 'طبّق على الصوت بس (دقيقتين)'; };
  $('#save').onclick = async () => { await saveMeta(); await dispatch('render', id, '', 'إعادة الرسم', expectNow()); };
  $('#replan').onclick = async () => { if (!await ask('بيرسم المشاهد من الصفر، وتعديلاتك على المشاهد بتروح. أكمل؟', 'ارسمها من جديد', true)) return; await saveMeta(); await dispatch('replan', id, '', 'رسم الحلقة من جديد'); };
  const d = $('#draw'); if (d) d.onclick = async () => { await saveMeta(); await dispatch('replan', id, '', 'رسم الحلقة', expectNow() + 1); };
}

async function vRecord(id, kind) {
  page(topBar(kind === 'intro' ? 'سجّل مقدمة' : 'سجّل ختام', `#editor=${id}`) +
    `<div class="card t-body"><span class="small mut">اقتراح تقوله:</span><br>${kind === 'intro' ? 'حيّاكم في ركن هادئ، قصة اليوم…' : 'وش رأيكم في القصة؟ اكتبوا لي في التعليقات'}</div>
    <div style="text-align:center;padding:20px 0"><div id="tm" style="font-size:34px;font-weight:700">٠:٠٠</div></div>
    <button class="rec" id="rec" aria-label="ابدأ التسجيل">${ICON.mic}</button>
    <div class="mut" id="hint" style="text-align:center">اضغط وابدأ التسجيل</div>
    <audio id="pb" controls style="width:100%;display:none"></audio>
    <button class="btn ghost" id="del">احذف التسجيل الحالي من الحلقة</button>`, null,
    `<div class="btns"><button class="btn pri" id="use" disabled>استخدم التسجيل</button></div>`);
  let rec, chunks = [], blob, t0, tick;
  const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm'].find(x => window.MediaRecorder && MediaRecorder.isTypeSupported(x)) || '';
  $('#rec').onclick = async () => {
    if (rec && rec.state === 'recording') { rec.stop(); return; }
    try {
      const st = await navigator.mediaDevices.getUserMedia({ audio: true });
      rec = new MediaRecorder(st, mime ? { mimeType: mime } : {}); chunks = [];
      rec.ondataavailable = e => chunks.push(e.data);
      rec.onstop = () => { st.getTracks().forEach(t => t.stop()); clearInterval(tick); blob = new Blob(chunks, { type: rec.mimeType });
        $('#pb').src = URL.createObjectURL(blob); $('#pb').style.display = ''; $('#use').disabled = false; $('#rec').classList.remove('on'); $('#hint').textContent = 'اسمع التسجيل، أو سجّل من جديد'; };
      rec.start(); t0 = Date.now(); $('#rec').classList.add('on'); $('#hint').textContent = 'اضغط للإيقاف';
      tick = setInterval(() => { $('#tm').textContent = fmtT((Date.now() - t0) / 1000); }, 300);
    } catch (e) { toast('ما قدرت أفتح المايك: اسمح للتطبيق باستخدامه'); }
  };
  $('#use').onclick = async () => {
    $('#use').disabled = true; $('#use').innerHTML = '<span class="spin"></span>';
    const ext = blob.type.includes('mp4') ? 'm4a' : 'webm';
    await putRaw(`data/inbox/${id}-${kind}.${ext}`, await bufB64(blob), 'app: record ' + kind);
    await updJSON(metaPath(id), x => { x['has_' + kind] = true; delete x['remove_' + kind]; return x; });
    await dispatch('render', id, '', 'تركيب صوتك في الحلقة'); location.hash = `#editor=${id}`;
  };
  $('#del').onclick = async () => { await updJSON(metaPath(id), x => { x['remove_' + kind] = true; x['has_' + kind] = false; return x; }); toast('بينحذف مع الرسم الجاي'); };
}

async function vPublish(id) {
  const [m, { s, st }] = await Promise.all([getMeta(id), loadCore(false)]);
  if (m.status === 'check_youtube' && !m.youtube_id) {
    if (!await ask('تعذّر تأكيد الرفع السابق. افتح YouTube Studio أولًا. المتابعة قد تكرّر الفيديو إن كان مرفوعًا.', 'تحقّقت، الفيديو غير موجود', true)) {
      location.hash = '#editor=' + id; return;
    }
  }
  if (m.scheduled_at || (m.status === 'check_youtube' && m.youtube_id)) {
    page(topBar('متابعة النشر', '#editor=' + id) + `<div class="card">${youtubeNotice(m, s)}<button class="btn ghost" id="dlScheduled">نزّل الفيديو</button></div>`);
    $('#dlScheduled').onclick = () => downloadEp(id, m.title);
    return;
  }
  let mode = 'api';
  const isToday = (st.days || {})[today()] === id;
  page(topBar('النشر', `#editor=${id}`) +
    `<div><label class="l" for="ti">العنوان</label><input type="text" id="ti" value="${esc(m.title || '')}" maxlength="90"></div>
    <div><label class="l" for="de">الوصف</label><textarea id="de" rows="4">${esc(m.description || '')}</textarea>
      <div class="mut small" style="color:var(--acc2)">${m.source_name ? 'سطر المصدر ورابطه ينضافون تلقائي' : ''}</div></div>
    <div><label class="l" for="tg">الوسوم (افصل بفاصلة)</label><input type="text" id="tg" value="${esc((m.tags || []).join('، '))}"></div>
    ${sw('ai', m.ai_disclosure ?? s.ai_disclosure_default, 'تصريح المحتوى المولّد', 'غير مطلوب للكرتون. فعّله لو فيه صوت مولّد يشبه شخص حقيقي')}
    <span class="l">طريقة الرفع</span><div class="seg"><button class="on" data-m="api">تلقائي</button><button data-m="manual">يدوي</button></div>
    <div id="apiBox" class="card"><div class="mut">لو مشروعك في جوجل لسه ما انقبل في مراجعة يوتيوب، الفيديو بينرفع "خاص"، وبيجيك إشعار تحوّله لعلني من YouTube Studio.</div></div>
    <div id="manBox" class="card" style="display:none"><div class="btns"><button class="btn sm" id="cpT">انسخ العنوان</button><button class="btn sm" id="cpD">انسخ الوصف</button></div>
      <div class="mut">نزّل الفيديو وارفعه من تطبيق يوتيوب، وبعدها علّمها منشورة.</div><button class="btn ghost" id="mark">علّمها منشورة</button></div>`, null,
    `<div class="btns" id="fa"><button class="btn pri" id="now">انشر الحين</button>${isToday ? `<button class="btn" id="sched">بموعدها ${t12(s.publish_time)}</button>` : ''}</div>`);
  $$('[data-m]').forEach(b => b.onclick = () => { $$('[data-m]').forEach(x => x.classList.remove('on')); b.classList.add('on'); mode = b.dataset.m;
    $('#apiBox').style.display = mode === 'api' ? '' : 'none'; $('#manBox').style.display = mode === 'api' ? 'none' : '';
    $('#fa').innerHTML = mode === 'api' ? `<button class="btn pri" id="now">انشر الحين</button>${isToday ? `<button class="btn" id="sched">بموعدها ${t12(s.publish_time)}</button>` : ''}` : `<button class="btn pri" id="dl">نزّل الفيديو</button>`; bindF(); });
  bindSw('ai', () => { });
  const save = (extra = {}) => updJSON(metaPath(id), x => Object.assign(x, { title: $('#ti').value.trim(), description: $('#de').value.trim(),
    tags: $('#tg').value.split(/[،,]/).map(t => t.trim()).filter(Boolean), ai_disclosure: $('#ai').classList.contains('on') }, extra));
  const fullDesc = () => $('#de').value.trim() + (m.source_name || m.source_url ? `\n\nالمصدر: ${m.source_name || ''} ${m.source_url || ''}` : '');
  function bindF() {
    const n = $('#now'); if (n) n.onclick = async () => { await save({ approved: true }); await dispatch('publish', id, '', 'رفع الحلقة على يوتيوب'); location.hash = '#home'; };
    const sc = $('#sched'); if (sc) sc.onclick = async () => {
      try {
        await save({ approved: true });
        toast('تمت الموافقة. يبدأ الرفع في موعد ركن');
        clockCheck();
        location.hash = '#home';
      } catch (e) { toast(e.message, 'err'); }
    };
    const dl = $('#dl'); if (dl) dl.onclick = async () => { await save(); const u = await media(id, 'video.mp4'); if (!u) return toast('الفيديو مو موجود');
      saveVideo(u, $('#ti').value); };
  }
  bindF();
  $('#cpT').onclick = () => copyText($('#ti').value + ' #shorts');
  $('#cpD').onclick = () => copyText(fullDesc());
  $('#mark').onclick = async () => { await save({ status: 'published', published_at: new Date().toISOString(), manual: true });
    await updJSON('data/queue.json', q => { q.items = (q.items || []).filter(x => x !== id); return q; }); toast('تم'); location.hash = '#home'; };
}

async function vQueue() {
  const core = await loadCore(); const { s, q } = core;
  const metas = (await Promise.all(q.items.map(getMeta))).filter(m => !m.deleted);
  page(`<div class="row"><h1 class="grow">قائمة المقاطع</h1><a class="btn pri sm" href="#add">+ أضف</a></div>
    ${q.items.length <= (s.alert_threshold || 2) ? `<div class="banner">باقي ${num(q.items.length)} مقاطع. بنذكّرك لما توصل ${num(s.alert_threshold || 2)}.</div>` : ''}
    <div class="seg"><button data-o="seq" class="${s.order !== 'random' ? 'on' : ''}">بالترتيب</button><button data-o="random" class="${s.order === 'random' ? 'on' : ''}">عشوائي</button></div>
    ${metas.map((m, i) => `<div class="card"><div class="row"><span class="chip n">${num(i + 1)}</span><div class="grow"><div>${esc(m.title || m.topic || 'مقطع ' + (m.id || '').slice(6, 8) + '/' + (m.id || '').slice(4, 6))}</div>
      <div class="mut small">${esc(m.source_name || (m.generated ? 'قصة من Claude' : ''))}${m.duration ? ' · ' + fmtT(m.duration) : ''}${m.flagged ? ` · ${num(m.flagged)} أسطر تحتاج نظرة` : ''}</div></div>${chip(m.status === 'rendered' && (m.approved || s.if_no_review === 'auto' || s.factory) ? 'approved' : m.status)}</div>
      ${m.status === 'failed' ? `<div class="banner bad small">${esc(errAr(m.error))}</div>` : ''}
      ${m.status === 'rendered' && !m.approved && s.if_no_review !== 'auto' && !s.factory ? `<button class="btn pri" data-ok="${m.id}">✓ أوافق</button>` : ''}
      ${['new', 'failed', 'ready', 'writing'].includes(m.status) ? `<button class="btn pri" data-go="${m.id}">${m.status === 'failed' ? '↻ حاول مرة ثانية' : '✦ جهّزها الحين'}</button>` : ''}
      <div class="btns"><a class="btn sm" href="#${m.status === 'needs_review' ? 'review' : 'editor'}=${m.id}">افتح</a><button class="btn sm" data-up="${i}" ${i === 0 ? 'disabled' : ''}>لفوق</button><button class="btn sm ghost" data-del="${m.id}">احذف</button></div></div>`).join('') || `<div class="empty">${ART}<b>القائمة فاضية</b><br>أضف مقاطع عشان يكون عندك حلقات كل يوم</div>`}
    <h2>أفكار بدون صوت</h2><div class="mut">Claude يكتب القصة ويطلّع لها صوت راوي، وتراجعها قبل النشر</div>
    ${q.ideas.map((x, i) => `<div class="card"><div>${esc(x.text)}</div><div class="btns"><button class="btn sm pri" data-mk="${i}">✦ اصنعها الحين</button><button class="btn sm ghost" data-di="${i}">احذف</button></div></div>`).join('')}
    <div class="row"><input type="text" id="idea" placeholder="مثلاً: قصة التاجر والجمل الأعرج" class="grow"><button class="btn sm pri" id="addIdea">أضف</button></div>
    ${sw('auto', s.auto_topics, 'لو خلصت القائمة، Claude يختار موضوع من عنده', esc(s.auto_topic_theme || ''))}`, 'queue');
  $$('[data-o]').forEach(b => b.onclick = async () => { $$('[data-o]').forEach(x => x.classList.remove('on')); b.classList.add('on'); await updJSON('data/settings.json', x => { x.order = b.dataset.o; return x; }); });
  $$('[data-up]').forEach(b => b.onclick = async () => { const i = +b.dataset.up; await updJSON('data/queue.json', x => { const a = x.items; [a[i - 1], a[i]] = [a[i], a[i - 1]]; return x; }); route(); });
  $$('[data-ok]').forEach(b => b.onclick = () => approveEp(b.dataset.ok, b));
  $$('[data-del]').forEach(b => b.onclick = async () => { if (!await ask('تحذف المقطع من القائمة؟', 'احذف', true)) return; await updJSON('data/queue.json', x => { x.items = x.items.filter(y => y !== b.dataset.del); return x; }); route(); });
  const byId = Object.fromEntries(metas.map(m => [m.id, m]));
  $$('[data-go]').forEach(b => b.onclick = async () => {
    if (b.disabled) return; const m = byId[b.dataset.go];
    const ch = await chooser({ title: 'قبل ما نبدأ', styles: core.styles, st: core.st, s, cur: m, withLength: !!(m.generated && !m.story), okText: '✦ ابدأ' });
    if (!ch) return;
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    await updJSON(metaPath(m.id), x => ({ ...x, style: ch.style, q3d: ch.q3d, ...(m.generated && !m.story ? { length: ch.length, pace: ch.pace } : {}) }));
    const act = m.status === 'failed' ? (m.failed_action || (m.generated ? 'topic' : 'process')) : m.generated && !m.story ? 'topic' : m.status === 'ready' ? 'render' : 'process';
    try { await dispatch(act, m.id, '', act === 'topic' ? 'كتابة القصة ورسمها' : act === 'process' ? 'تفريغ المقطع' : 'رسم الحلقة', act === 'process' ? 3 : ch.est); toast('وصل الطلب. تابع المراحل من العمليات', 'ok'); route(true); }
    catch (e) { toast(e.message, 'err'); b.disabled = false; b.textContent = 'جهّزها الحين'; }
  });
  let making = false;
  $$('[data-mk]').forEach(b => b.onclick = async () => {
    if (making) return; making = true; $$('[data-mk]').forEach(x => x.disabled = true);
    const i = +b.dataset.mk, idea = q.ideas[i];
    const ch = await chooser({ title: 'قبل ما نبدأ: «' + idea.text + '»', styles: core.styles, st: core.st, s, withLength: true, okText: '✦ اصنعها' });
    if (!ch) { making = false; $$('[data-mk]').forEach(x => x.disabled = false); return; }
    b.innerHTML = '<span class="spin"></span>';
    try {
      const id = newId();
      await putJSON(metaPath(id), { id, status: 'new', created: new Date().toISOString(), topic: idea.text, title: '', source_name: '', generated: true, style: ch.style, q3d: ch.q3d, length: ch.length, pace: ch.pace, mascot_outro: true });
      await updJSON('data/queue.json', x => { x.ideas = (x.ideas || []).filter(y => (y.id || y.text) !== (idea.id || idea.text)); x.items = x.items || []; x.items.unshift(id); return x; });
      await dispatch('topic', id, '', 'كتابة القصة ورسمها', ch.est + 3);
      toast('بدأ. الوقت المتوقع ' + fmtMin(ch.est + 3), 'ok'); route(true);
    } catch (e) { toast(e.message, 'err'); making = false; $$('[data-mk]').forEach(x => x.disabled = false); b.textContent = '✦ اصنعها الحين'; }
  });
  $$('[data-di]').forEach(b => b.onclick = async () => { await updJSON('data/queue.json', x => { x.ideas.splice(+b.dataset.di, 1); return x; }); route(); });
  $('#addIdea').onclick = async () => { const v = $('#idea').value.trim(); if (!v) return; await updJSON('data/queue.json', x => { x.ideas = x.ideas || []; x.ideas.push({ id: newId(), text: v }); return x; }); route(); };
  bindSw('auto', v => updJSON('data/settings.json', x => { x.auto_topics = v; return x; }));
}

async function vAdd(prefill = '') {
  const { s, styles } = await loadCore();
  let file = null, st = 'auto', meta = {};
  page(topBar('إضافة مقطع', '#queue') +
    `<b>١. رابط المقطع الأصلي</b><div class="row"><input type="url" id="url" dir="ltr" placeholder="https://youtube.com/shorts/…" value="${esc(prefill)}" class="grow"><button class="btn sm" id="paste">الصق</button></div>
    <div id="info" class="mut"></div>
    <div><label class="l" for="src">اسم المصدر (الشيخ أو القناة)</label><input type="text" id="src"></div>
    <div><label class="l" for="ti">عنوان مبدئي</label><input type="text" id="ti"></div>
    <b>٢. ملف الصوت</b><label class="drop" for="file">${ICON.up}<span>اختر ملف من جوالك</span><span class="mut small">MP3 أو M4A أو WAV، أقل من ٤٠ ميقا</span></label>
    <input type="file" id="file" accept="audio/*,video/mp4" hidden><div id="fname" class="banner ok" style="display:none"></div>
    <b>٣. الستايل</b><div class="pills">${[['auto', 'تلقائي (ينوّع)']].concat(styles.filter(x => x.status === 'ready').map(x => [x.id, (x.name || x.owner_name || 'ستايل') + (x.builtin ? '' : x.engine === '3d' ? ' (3D)' : x.engine === 'hybrid' ? ' (عالم 3D)' : '')])).map(([v, t], i) => `<button data-st="${esc(v)}" class="${i === 0 ? 'on' : ''}">${esc(t)}</button>`).join('')}</div>`, null,
    `<div class="btns"><button class="btn pri" id="go">أضف للقائمة</button></div>`);
  const look = async () => { const u = $('#url').value.trim(); if (!/^https?:/.test(u)) return;
    try { const j = await (await fetch('https://noembed.com/embed?url=' + encodeURIComponent(u))).json();
      if (j.title) { meta = j; $('#info').textContent = `${j.title} · ${j.author_name || ''}`; if (!$('#src').value) $('#src').value = j.author_name || ''; if (!$('#ti').value) $('#ti').value = j.title.slice(0, 80); } } catch (e) { } };
  $('#url').onchange = look; if (prefill) look();
  window.ruknPaste = t => { $('#url').value = t || ''; look(); };
  $('#paste').onclick = async () => { if (NATIVE()) { window.RuknNative.postMessage(JSON.stringify({ type: 'paste' })); return; }
    try { $('#url').value = await navigator.clipboard.readText(); look(); } catch (e) { toast('الصق يدوي'); } };
  $('#file').onchange = e => { file = e.target.files[0]; if (file) { $('#fname').style.display = ''; $('#fname').textContent = `✓ ${file.name} · ${(file.size / 1048576).toFixed(1)} ميقا`; } };
  $$('[data-st]').forEach(b => b.onclick = () => { $$('[data-st]').forEach(x => x.classList.remove('on')); b.classList.add('on'); st = b.dataset.st; });
  $('#go').onclick = async () => {
    if (!file) return toast('اختر ملف الصوت');
    if (file.size > 40 * 1048576) return toast('الملف كبير، قصّه أو حوّله MP3');
    const go = $('#go'); go.disabled = true; go.innerHTML = '<span class="spin"></span> يرفع…';
    try {
      const id = newId(); const ext = (file.name.split('.').pop() || 'mp3').toLowerCase().replace(/[^a-z0-9]/g, '') || 'mp3';
      await putRaw(`data/inbox/${id}.${ext}`, await bufB64(file), 'app: upload audio');
      await putJSON(metaPath(id), { id, status: 'new', created: new Date().toISOString(), title: $('#ti').value.trim(), source_name: $('#src').value.trim(),
        source_url: $('#url').value.trim(), style: st, mascot_outro: true });
      await updJSON('data/queue.json', q => { q.items = q.items || []; q.items.push(id); return q; }, { items: [], ideas: [] });
      await dispatch('process', id, '', 'تفريغ المقطع');
      toast('انضاف، والتفريغ شغّال'); location.hash = '#queue';
    } catch (e) { toast(String(e.message || e)); go.disabled = false; go.textContent = 'أضف للقائمة'; }
  };
}

async function vStyles() {
  const { s, own } = await loadCore();
  const styles = own;
  const inventory = await ghCached(`${repo()}/contents/styles?ref=media`);
  const files = new Set((Array.isArray(inventory) ? inventory : []).map(f => f.name));
  const pic = name => files.has(name) ? name : null;
  const thumbs = styles.map(x => pic(x.id + '.jpg'));
  const ctests = styles.map(x => x.cine_test && pic(x.id + '_cine.jpg'));
  const cprev = CINE.map(x => pic(x.id + '.jpg'));
  const missing = cprev.filter(x => !x).length;
  let file = null;
  const LINE = ['بدون خطوط', 'خطوط رفيعة', 'خطوط متوسطة', 'خطوط سميكة'];
  page(`<h1>مكتبة الستايلات</h1>
    <h2 class="mut">كرتون 3D حكايات ★ جديد</h2>
    <div class="grid2">${TOON.map(x => `<div class="card" style="padding:0;overflow:hidden;gap:0"><div style="position:relative"><img loading="lazy" decoding="async" src="styles/${x.id}.jpg" alt="" style="width:100%;height:190px;object-fit:cover;display:block"><span class="tag3">3D</span><span class="tag3 tagrec">مجاني</span></div>
      <div class="stc"><b>${esc(x.name.replace('★ ', ''))}</b><div class="mut small">${esc(x.desc)}</div>
      <div class="btns"><button class="btn sm ${s.default_style === x.id ? 'pri' : ''}" data-def="${x.id}">${s.default_style === x.id ? '✓ الافتراضي' : 'خلّه الافتراضي'}</button></div></div></div>`).join('')}</div>
    <h2 class="mut">عوالم الذكاء الاصطناعي ✦ مع شخصياتنا المتحركة</h2>
    <div class="mut small">الذكاء الاصطناعي يرسم الأماكن بس، وشخصياتنا تتكلم وتتحرك وتتغير تعابيرها فوقها. كل مكان مختلف ينرسم مرة وحدة.</div>
    <div class="grid2">${AIW.map(x => `<div class="card" style="padding:0;overflow:hidden;gap:0"><div style="position:relative"><div class="ph-cine">${x.id === 'ai3d' ? '◆' : '✎'}</div><span class="tag3">AI</span><span class="tag3 tagrec">مقترح</span></div>
      <div class="stc"><b>${esc(x.name.replace('✦ ', ''))}</b><div class="mut small">${esc(x.desc)}</div>
      <div class="btns"><button class="btn sm ${s.default_style === x.id ? 'pri' : ''}" data-def="${x.id}">${s.default_style === x.id ? '✓ الافتراضي' : 'خلّه الافتراضي'}</button></div></div></div>`).join('')}</div>
    <h2 class="mut">سينمائية بصور ثابتة (تجريبي)</h2>
    <div class="mut small">تنرسم بالمحرك السينمائي. التكلفة حسب المستوى اللي تختاره في الإعدادات، من ١٥ هللة لين ٣ ريال للحلقة.</div>
    <div class="grid2">${CINE.map((x, i) => `<div class="card" style="padding:0;overflow:hidden;gap:0"><div style="position:relative">${cprev[i] ? `<img data-album="styles" data-pic="${esc(cprev[i])}" alt="" style="width:100%;height:190px;object-fit:cover;display:block">` : '<div class="ph-cine">✦</div>'}<span class="tag3">AI</span></div>
      <div class="stc"><b>${esc(x.name.replace('✦ ', ''))}</b><div class="mut small">${esc(x.desc)}</div>
      <div class="btns"><button class="btn sm ${s.default_style === x.id ? 'pri' : ''}" data-def="${x.id}">${s.default_style === x.id ? '✓ الافتراضي' : 'خلّه الافتراضي'}</button>${cprev[i] ? `<button class="btn sm ghost" data-redo="${x.id}">صورة ثانية</button>` : ''}</div></div></div>`).join('')}</div>
    ${missing ? `<button class="btn pri" id="cDemo">✦ ارسم صور الستايلات السينمائية (${num(missing)} صور، تقريبًا ${num(Math.ceil(missing * 0.03 * 3.75 * 10) / 10)} ريال)</button>` : ''}
    <h2 class="mut">جاهزة</h2>
    <div class="grid2">${BUILT.map(x => `<div class="card" style="padding:0;overflow:hidden;gap:0"><div style="position:relative"><img loading="lazy" decoding="async" src="styles/${x.id}.jpg" alt="" style="width:100%;height:120px;object-fit:cover;display:block"><span class="tag3">${x.tag}</span>${x.rec ? '<span class="tag3 tagrec">مقترح</span>' : ''}</div>
      <div class="stc"><b>${esc(x.name)}</b><div class="mut small">${esc(x.desc)}</div></div></div>`).join('')}</div>
    <div class="mut small">تختار الستايل لكل حلقة من المحرّر. الـ3D يحتاج تقريبًا ساعة للحلقة.</div>
    <h2 class="mut">ستايلاتك</h2>
    <div class="grid2">${styles.map((x, i) => `<div class="card" style="padding:0;overflow:hidden;gap:0"><div style="position:relative">${thumbs[i] ? `<img data-album="styles" data-pic="${esc(thumbs[i])}" alt="" style="width:100%;height:120px;object-fit:cover;display:block">` : '<div style="height:120px;background:var(--s2)"></div>'}${x.engine ? `<span class="tag3">${x.engine === '3d' ? '3D' : x.engine === 'hybrid' ? '2D+3D' : '2D'}</span>` : ''}</div>
      <div style="padding:10px 12px;display:flex;flex-direction:column;gap:6px"><b>${esc(x.name || x.owner_name)}</b><div class="mut small">${x.status === 'ready' ? (x.technique ? esc(x.technique) : 'جاهز') : 'يتحلل…'}</div>
      ${x.swatches ? `<div class="pal">${x.swatches.map(c => `<i style="background:${esc(c)}" title="${esc(c)}"></i>`).join('')}</div>` : ''}
      ${x.status === 'ready' && x.line !== undefined ? `<div class="mut small">${LINE[x.line] || ''}</div>` : ''}
      ${x.dna && x.dna.identity ? `<details class="dna"><summary class="small">DNA الستايل</summary><div class="mut small" dir="ltr">${Object.entries(x.dna).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join('<br>')}</div></details>` : ''}
      ${ctests[i] ? `<div class="small"><b>بالمحرك السينمائي:</b></div><img data-album="styles" data-pic="${esc(ctests[i])}" alt="" style="width:100%;border-radius:10px">` : ''}
      ${x.status === 'ready' && x.dna ? `<button class="btn sm" data-test="${esc(x.id)}">${ctests[i] ? 'جرّب صورة ثانية' : '✦ جرّب صورة سينمائية'} (حوالي ١٥ هللة)</button>` : ''}
      ${x.status === 'ready' && x.swatches && x.use_palette === undefined ? `<div class="small"><b>تستخدم ألوانه؟</b></div><div class="btns"><button class="btn sm pri" data-pal="${esc(x.id)}" data-v="1">إيه</button><button class="btn sm" data-pal="${esc(x.id)}" data-v="0">لا</button></div>`
        : x.use_palette !== undefined ? `<button class="btn sm ghost" data-pal="${esc(x.id)}" data-v="${x.use_palette ? 0 : 1}">${x.use_palette ? '✓ يستخدم ألوانه · غيّر' : 'الألوان الأصلية · غيّر'}</button>` : ''}
      <button class="btn sm ghost" data-rm="${esc(x.id)}">احذف</button></div></div>`).join('')}</div>
    ${styles.length ? '' : '<div class="mut">ما عندك ستايلات خاصة للحين. ارفع فيديو عاجبك، وClaude يطلّع ألوانه وطريقة رسمه.</div>'}
    <div class="card"><b>ستايل جديد</b>
      <label class="drop" for="vf">${ICON.up}<span>ارفع فيديو عاجبك</span><span class="mut small">أقل من ٤٠ ميقا</span></label><input type="file" id="vf" accept="video/*" hidden>
      <div id="vn" class="mut"></div>
      <label class="l" for="nm">اسم الستايل</label><input type="text" id="nm" placeholder="مثلاً: ليل وفوانيس">
      <label class="l" for="nt">ملاحظاتك عليه</label><textarea id="nt" rows="3" placeholder="مثلاً: أبي الألوان الدافية هذي، بس الحركة أسرع والخط أكبر"></textarea>
      <div class="mut small">Claude يقص لقطات من الفيديو، ويطلّع ألوانه وسمك خطوطه وطريقة رسمه وهل هو 2D أو 3D، ويحفظه كستايل تختاره لأي حلقة.</div>
      <button class="btn pri" id="an">حلّل واحفظ</button></div>
    ${sw('mix', s.mix_styles, 'نوّع بين الستايلات تلقائي', 'عشان القناة ما تبان قالب واحد')}`, 'styles');
  lazyPictures($('main'));
  $('#vf').onchange = e => { file = e.target.files[0]; if (file) $('#vn').textContent = '✓ ' + file.name; };
  $('#an').onclick = async () => {
    if (!file) return toast('اختر الفيديو'); if (file.size > 40 * 1048576) return toast('الفيديو كبير');
    $('#an').disabled = true; $('#an').innerHTML = '<span class="spin"></span> يرفع…';
    const id = 'st' + Math.random().toString(16).slice(2, 8); const ext = (file.name.split('.').pop() || 'mp4').toLowerCase();
    await putRaw(`data/inbox/style-${id}.${ext}`, await bufB64(file), 'app: style video');
    await updJSON('data/styles.json', x => { x = Array.isArray(x) ? x : []; x.push({ id, owner_name: $('#nm').value.trim(), owner_notes: $('#nt').value.trim(), status: 'analysing' }); return x; }, []);
    await dispatch('style', id, '', 'تحليل الستايل'); route();
  };
  $$('[data-pal]').forEach(b => b.onclick = async () => { const v = b.dataset.v === '1'; b.disabled = true;
    await updJSON('data/styles.json', x => x.map(y => y.id === b.dataset.pal ? { ...y, use_palette: v } : y), []);
    toast(v ? 'بيستخدم ألوان الفيديو' : 'بيستخدم الألوان الأصلية', 'ok'); route(true); });
  $$('[data-rm]').forEach(b => b.onclick = async () => { if (!await ask('تحذف الستايل؟', 'احذف', true)) return; await updJSON('data/styles.json', x => x.filter(y => y.id !== b.dataset.rm), []); route(); });
  bindSw('mix', v => updJSON('data/settings.json', x => { x.mix_styles = v; return x; }));
  const cd = $('#cDemo'); if (cd) cd.onclick = () => dispatch('cine_demo', '', '', 'رسم صور الستايلات', 4).then(() => toast('بدأ يرسم. يجيك إشعار لما تخلص', 'ok')).catch(e => toast(e.message, 'err'));
  $$('[data-redo]').forEach(b => b.onclick = () => dispatch('style_test', b.dataset.redo, '', 'صورة تجربة', 2).then(() => toast('يرسم صورة ثانية…', 'ok')).catch(e => toast(e.message, 'err')));
  $$('[data-test]').forEach(b => b.onclick = () => dispatch('style_test', b.dataset.test, '', 'صورة تجربة', 2).then(() => toast('يرسم صورة بالستايل. يجيك إشعار', 'ok')).catch(e => toast(e.message, 'err')));
  $$('[data-def]').forEach(b => b.onclick = async () => {
    try { await updJSON('data/settings.json', x => { x.default_style = b.dataset.def; return x; }); toast('صار الستايل الافتراضي للحلقات الجاية', 'ok'); route(true); } catch (e) { toast(e.message, 'err'); }
  });
}

async function vSettings() {
  const core = await loadCore(); const { s } = core;
  const prov = s.llm_provider === 'groq' ? 'groq' : (s.claude_model || '').includes('sonnet') ? 'sonnet' : 'haiku';
  page(`<div class="row"><h1 class="grow">الإعدادات</h1>
      <a class="btn sm" id="maintenance" href="${esc(actionsUrl())}" target="${NATIVE() ? '_self' : '_blank'}" rel="noopener noreferrer"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3h7v7m0-7L10 14m0-10H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-5"/></svg>رابط صيانة</a></div>
    <h2 class="mut">الجدول والمراجعة</h2>
    <div class="card"><label class="l" for="pt">وقت النشر اليومي</label><input type="hidden" data-time id="pt" value="${esc(s.publish_time || '18:00')}">
      <label class="l" for="rh">مهلة المراجعة قبل النشر (ساعات)</label><input type="number" id="rh" min="1" max="12" value="${esc(s.review_hours || 2)}">
      <span class="l">النشر</span><div class="seg"><button data-nr="wait" class="${s.if_no_review !== 'auto' ? 'on' : ''}">بعد موافقتي</button><button data-nr="auto" class="${s.if_no_review === 'auto' ? 'on' : ''}">تلقائي بدون موافقة</button></div>
      <div class="mut small" id="nrHint">${s.if_no_review === 'auto' ? 'النشر التلقائي لا يحتاج موافقة. عدّل النسخة قبل رفعها إلى يوتيوب.' : 'يجيك إشعار فيه زر «أوافق». تضغطه وتنتشر في وقتها.'}</div></div>
    <div class="card" id="directClock">
      <div class="row"><b class="grow">فحص موعد النشر</b><span class="chip ok">رفع مباشر</span></div>
      <div class="mut">يجهّز ركن الحلقة وينتظر موعدك قبل بدء الرفع. يفحص GitHub كل ٥ دقائق حسب توفّر الخدمة، ويفحص التطبيق كل دقيقة وهو مفتوح.</div>
      <div class="mut small" id="clockStatus" role="status">أراجع سجل الفحص…</div>
      <div class="btns"><button class="btn sm" id="clockNow">افحص الآن</button><button class="btn sm ghost" id="clockHelp">الفحص والجوال مقفل</button></div>
    </div>
    ${sw('creativeScenes', s.creative_scenes === true, 'كتابة المشاهد الإبداعية', 'يبني التشويق من كلام الراوي ويوقّت لقطات الكاميرا وردود الفعل مع الصوت. ينطبق على المشاهد الجديدة وإعادة الكتابة الكاملة، ويحافظ على ستايل الرسم.')}
    ${sw('fac', !!s.factory, 'وضع المصنع', 'تلصق المقاطع بس: يتفرّغ ويترسم على طول، وينشر في وقته بدون مراجعة')}
    ${sw('rt', s.review_text !== false, 'أبي أراجع النص قبل الرسم', 'يجيك إشعار بعد التفريغ (ما يشتغل مع وضع المصنع)')}
    <div class="card"><label class="l" for="al">نبّهني لما يبقى في القائمة (عدد المقاطع)</label><input type="number" id="al" min="0" max="20" value="${esc(s.alert_threshold ?? 2)}"></div>
    <h2 class="mut">الحلقات التلقائية</h2>
    <div class="card"><label class="l" for="dSt">الستايل الافتراضي</label><select id="dSt">${[['auto', 'تلقائي']].concat(core.styles.filter(x => x.status === 'ready').map(x => [x.id, (x.name || x.owner_name || 'ستايل') + (x.builtin ? '' : x.engine === '3d' ? ' (3D)' : x.engine === 'hybrid' ? ' (عالم 3D)' : '')])).map(([v, t]) => `<option value="${esc(v)}" ${(s.default_style || 'auto') === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>
      <span class="l">دقة الـ3D</span><div class="seg">${QUAL.map(([v, t]) => `<button data-dq="${v}" class="${(s.quality_3d || 'high') === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <span class="l">طول القصص اللي يكتبها Claude</span><div class="seg">${LENS.map(([v, t]) => `<button data-dl="${v}" class="${(+s.story_seconds || 60) === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="mut small" id="dEta"></div></div>
    <div class="card acct"><div class="row"><div class="grow"><b>${esc(USER ? USER.u : '')}</b><div class="mut small">${VIEWER() ? 'حساب مشاهدة' : 'مدير'}</div></div><button class="btn sm" id="out">تسجيل خروج</button></div></div>
    ${VIEWER() ? '' : `<h2 class="mut">الحسابات</h2><div class="card" id="usersBox"><div class="mut"><span class="spin"></span></div></div>`}
    <button class="btn" id="procS">العمليات الشغّالة وإيقافها</button>
    <h2 class="mut">الذكاء الاصطناعي للصور</h2>
    <div class="card" id="cineBox">${cineCard(s, core.st)}</div>
    <h2 class="mut">استهلاك Claude</h2>
    <div class="card" id="usage">${usageCard(s, core.st)}</div>
    <h2 class="mut">الذكاء الاصطناعي</h2>
    <div class="card"><span class="l">نموذج كتابة المشاهد</span><div class="seg"><button data-pv="haiku" class="${prov === 'haiku' ? 'on' : ''}">Claude Haiku</button><button data-pv="sonnet" class="${prov === 'sonnet' ? 'on' : ''}">Claude Sonnet</button><button data-pv="groq" class="${prov === 'groq' ? 'on' : ''}">مجاني</button></div>
      <div class="mut small">هايكو رخيص ويكفي. سونيت أذكى بس أغلى. المجاني ببلاش.</div></div>
    <div class="card"><label class="l" for="th">موضوع القصص التلقائية</label><input type="text" id="th" value="${esc(s.auto_topic_theme || '')}">
      <label class="l" for="vo">صوت الراوي</label><select id="vo">${[['ar-SA-HamedNeural', 'حامد (سعودي، رجالي)'], ['ar-SA-ZariyahNeural', 'زارية (سعودية، نسائي)'], ['ar-EG-ShakirNeural', 'شاكر (مصري، رجالي)'], ['ar-AE-HamdanNeural', 'حمدان (إماراتي، رجالي)'], ['ar-KW-FahedNeural', 'فهد (كويتي، رجالي)']].map(([v, t]) => `<option value="${v}" ${s.tts_voice === v ? 'selected' : ''}>${t}</option>`).join('')}</select>
      <span class="l">نوع الراوي</span><div class="seg"><button data-nar="edge" class="${s.narrator !== 'eleven' ? 'on' : ''}">مايكروسوفت · مجاني</button><button data-nar="eleven" class="${s.narrator === 'eleven' ? 'on' : ''}">ElevenLabs · أطبع</button></div>
      <div id="elBox" style="display:${s.narrator === 'eleven' ? 'flex' : 'none'};flex-direction:column;gap:8px">
        <label class="l" for="elv">رقم الصوت (Voice ID) من ElevenLabs</label><div class="row"><input type="text" id="elv" dir="ltr" value="${esc(s.eleven_voice || '')}" placeholder="مثلاً: 21m00Tcm4TlvDq8ikWAM" class="grow"><button class="btn sm" id="elvSv">احفظ</button></div>
        <div class="mut small">اختر صوت خليجي من <a href="https://elevenlabs.io/app/voice-library?language=ar" target="_blank">مكتبة الأصوات</a> واضغط عليه، وانسخ الـ Voice ID. والمفتاح تحطه تحت في «الربط بالخدمات». المجاني فيه ١٠ دقايق بالشهر ولا يسمح بالاستخدام التجاري، وللقنوات المربحة تحتاج اشتراك Starter. ولو صار فيه مشكلة، يرجع للصوت المجاني لحاله.</div></div>
      <span class="l">رتم الراوي</span><div class="seg">${PACES.map(([v, t]) => `<button data-tp="${v}" class="${(s.tts_pace || 'normal') === v ? 'on' : ''}">${t}</button>`).join('')}</div></div>
    <div class="card"><span class="l">المؤثرات الصوتية</span><div class="seg">${[['off', 'بدون'], ['light', 'خفيفة'], ['normal', 'واضحة']].map(([v, t]) => `<button data-sx="${v}" class="${(s.sfx_level || 'light') === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="mut small">خفيفة: صوت ناعم بين بعض المشاهد ولحظات مهمة بس، تحت صوت الراوي.</div></div>
    ${sw('tash', s.tashkeel !== false, 'تشكيل نص الراوي', 'Claude يشكّل القصة (ضمة وفتحة وكسرة) عشان الراوي ينطق صح')}
    ${sw('ctash', !!s.caption_tashkeel, 'أظهر التشكيل في الكتابة على الفيديو', 'مثل المقاطع اللي فيها الكلام مشكّل')}
    <h2 class="mut">المظهر</h2>
    <div class="card"><label class="l" for="an">اسم التطبيق</label><input type="text" id="an" value="${esc(appName())}">
      <span class="l">لون التطبيق</span>
      <div class="swatches">${ACCENTS.map(c => `<button data-ac="${c}" aria-label="${c}" class="${look().accent.toLowerCase() === c.toLowerCase() ? 'on' : ''}" style="background:${c}"></button>`).join('')}</div>
      <button class="btn ghost sm" id="acCustom">🎨 لون مخصص</button>
      <span class="l">نوع الخط</span>
      <div class="pills">${FONTS.map(([f, n]) => `<button data-ff="${f}" class="${(look().family || 'Almarai') === f ? 'on' : ''}" style="font-family:'${f}'">${n}</button>`).join('')}</div>
      <span class="l">حجم الخط</span>
      <div class="seg">${[[0.9, 'صغير'], [1, 'عادي'], [1.15, 'كبير'], [1.3, 'كبير جدًا']].map(([v, n]) => `<button data-fs="${v}" class="${(look().font || 1) == v ? 'on' : ''}">${n}</button>`).join('')}</div>
      <span class="l">نمط الشكل</span>
      <div class="shapes">${SHAPES.map(([k, n]) => `<button data-sh="${k}" class="${look().shape === k ? 'on' : ''}"><i style="${k === 'classic' ? 'background:var(--acc)' : ''}"></i><i style="${k === 'soft' ? 'border-radius:999px' : ''}${k === 'modern' ? 'box-shadow:0 3px 8px rgba(0,0,0,.25)' : ''}"></i><i></i><span class="small">${n}</span></button>`).join('')}</div>
      <span class="l">لون الخلفية</span>
      <div class="swatches">${BGS.map(c => `<button data-bg="${c}" aria-label="${c}" class="${look().bg.toLowerCase() === c.toLowerCase() ? 'on' : ''}" style="background:${c};border-color:${look().bg.toLowerCase() === c.toLowerCase() ? '' : 'var(--line2)'}"></button>`).join('')}</div>
      <button class="btn ghost sm" id="bgCustom">🎨 خلفية مخصصة</button>
      <button class="btn ghost sm" id="lookReset">رجّع الشكل الافتراضي</button></div>
    <h2 class="mut">أيقونة واسم التطبيق في الجوال</h2>
    <div class="card"><div class="mut small">تتغير في نسخة التطبيق الجاية: نغيّرها هنا، و GitHub يبني نسخة جديدة خلال ١٠ دقايق، وتثبّتها فوق القديمة.</div>
      <label class="l" for="apn">اسم الأيقونة</label><input type="text" id="apn" maxlength="30" value="${esc(appName())}">
      <label class="drop" for="api">${ICON.up}<span>اختر صورة الأيقونة</span><span class="mut small">مربعة، PNG أو JPG</span></label><input type="file" id="api" accept="image/*" hidden>
      <img id="apiPrev" alt="" style="display:none;width:96px;height:96px;border-radius:24px;margin:0 auto;object-fit:cover">
      <button class="btn pri" id="apiGo">ابنِ نسخة بالأيقونة والاسم</button></div>
    <h2 class="mut">الربط بالخدمات</h2>
    <div class="card"><div class="mut small">المفاتيح تنحفظ مشفّرة في أسرار GitHub مباشرة، وما تنحفظ في الجوال.</div>
      ${[['ANTHROPIC_API_KEY', 'مفتاح Claude', 'sk-ant-…'], ['GROQ_API_KEY', 'مفتاح Groq', 'gsk_…'], ['NTFY_TOPIC', 'قناة الإشعارات ntfy', 'rukn-…'],
        ['YT_CLIENT_ID', 'يوتيوب: Client ID', '….apps.googleusercontent.com'], ['YT_CLIENT_SECRET', 'يوتيوب: Client secret', 'GOCSPX-…'], ['YT_REFRESH_TOKEN', 'يوتيوب: Refresh token', '1//…'], ['ELEVEN_API_KEY', 'مفتاح ElevenLabs (اختياري، للراوي)', 'sk_…']]
        .map(([k, t, ph]) => `<div><label class="l" for="sec_${k}">${t} <span id="st_${k}" class="small"></span></label><div class="row"><input type="text" id="sec_${k}" dir="ltr" placeholder="${ph}" autocomplete="off" class="grow"><button class="btn sm" data-sec="${k}">احفظ</button></div></div>`).join('')}
    </div>
    <h2 class="mut">القناة</h2>
    <div class="card"><label class="l" for="br">اسم القناة</label><input type="text" id="br" value="${esc(s.brand || 'ركن هادئ')}">
      <label class="l" for="tg">وسوم ثابتة لكل حلقة</label><input type="text" id="tg" value="${esc((s.default_tags || []).join('، '))}"></div>
    ${sw('sub', s.subscribe_line !== false, 'جملة "اشترك" في الختام والوصف')}
    <button class="btn pri" id="sv">احفظ الإعدادات</button>
    <h2 class="mut">الاتصال</h2>
    <div class="card"><div class="mut">المستودع: ${esc(cfg.owner)}/${esc(cfg.repo)}</div>
      ${cfg.ntfy ? `<a class="btn" href="https://ntfy.sh/${encodeURIComponent(cfg.ntfy)}" target="_blank">افتح الإشعارات في ntfy</a>` : ''}
      <button class="btn ghost" id="conn">غيّر بيانات الاتصال</button></div>`, 'settings');
  let nr = s.if_no_review || 'wait', pv = prov;
  $$('[data-nr]').forEach(b => b.onclick = async () => {
    $$('[data-nr]').forEach(x => x.classList.remove('on')); b.classList.add('on'); nr = b.dataset.nr;
    $('#nrHint').textContent = nr === 'auto' ? 'النشر التلقائي لا يحتاج موافقة. عدّل النسخة قبل رفعها إلى يوتيوب.' : 'يجيك إشعار فيه زر «أوافق». تضغطه وتنتشر في وقتها.';
    try { await updJSON('data/settings.json', x => Object.assign(x, { if_no_review: nr })); toast(nr === 'auto' ? 'صار ينشر تلقائي' : 'صار ينتظر موافقتك', 'ok'); } catch (e) { toast(e.message, 'err'); }
  });
  $('#procS').onclick = procSheet;
  bindCine(s, core);
  if (VIEWER()) {   // viewers keep only their account card and the look of the app
    const main = $('main'); let keep = false;
    [...main.children].forEach(el => {
      if (el.tagName === 'H1' || el.querySelector('#maintenance') || el.classList.contains('acct')) return;
      if (el.tagName === 'H2') keep = /المظهر/.test(el.textContent);
      if (!keep) el.style.display = 'none';
    });
    const f = $('.foot'); if (f) f.style.display = 'none';
  }
  $('#out').onclick = async () => { if (await ask('تسجّل خروج من هذا الجوال؟', 'خروج')) logout('سجّلت خروج'); };
  if (!VIEWER()) usersBox();
  const cs = $('#credSv'); if (cs) cs.onclick = async () => { const v = +$('#cred').value; const base = ((core.st.usage || {}).total || {}).cost || 0;
    await updJSON('data/settings.json', x => { x.credit_usd = v || 0; x.credit_base = base; return x; }); s.credit_usd = v; s.credit_base = base; $('#usage').innerHTML = usageCard(s, core.st); toast('انحفظ، وبيحسب الباقي من الحين', 'ok'); vSettings(); };
  $$('[data-tp]').forEach(b => b.onclick = () => { $$('[data-tp]').forEach(x => x.classList.remove('on')); b.classList.add('on'); updJSON('data/settings.json', x => { x.tts_pace = b.dataset.tp; return x; }); });
  $$('[data-nar]').forEach(b => b.onclick = () => { $$('[data-nar]').forEach(x => x.classList.remove('on')); b.classList.add('on'); $('#elBox').style.display = b.dataset.nar === 'eleven' ? 'flex' : 'none';
    updJSON('data/settings.json', x => { x.narrator = b.dataset.nar; return x; }); });
  $('#elvSv').onclick = async () => { await updJSON('data/settings.json', x => { x.eleven_voice = $('#elv').value.trim(); return x; }); toast('انحفظ رقم الصوت', 'ok'); };
  $$('[data-sx]').forEach(b => b.onclick = () => { $$('[data-sx]').forEach(x => x.classList.remove('on')); b.classList.add('on'); updJSON('data/settings.json', x => { x.sfx_level = b.dataset.sx; return x; }); });
  const creative = $('#creativeScenes');
  creative.onclick = async () => {
    const enabled = !creative.classList.contains('on');
    creative.disabled = true;
    try {
      await updJSON('data/settings.json', x => { x.creative_scenes = enabled; return x; });
      s.creative_scenes = enabled;
      creative.classList.toggle('on', enabled);
      creative.setAttribute('aria-checked', String(enabled));
      toast(enabled ? 'تم تفعيل كتابة المشاهد الإبداعية' : 'رجعت كتابة المشاهد العادية', 'ok');
    } catch (e) {
      toast('تعذّر حفظ الإعداد، حاول مرة ثانية', 'err');
    } finally {
      creative.disabled = false;
    }
  };
  $('#clockNow').onclick = () => clockCheck(true);
  $('#clockHelp').onclick = clockInstructions;
  if (!VIEWER()) clockCheck();
  bindSw('fac', v => updJSON('data/settings.json', x => { x.factory = v; return x; }).then(() => toast(v ? 'وضع المصنع شغّال: أي مقطع تضيفه يتجهّز وينشر لحاله' : 'رجعت المراجعة قبل النشر', 'ok')));
  bindSw('tash', v => updJSON('data/settings.json', x => { x.tashkeel = v; return x; }));
  bindSw('ctash', v => updJSON('data/settings.json', x => { x.caption_tashkeel = v; return x; }));
  const dEta = () => { const lead = estMin($('#dSt').value, s.quality_3d, core.styles, core.st, +s.story_seconds || 60);
    $('#dEta').textContent = `⏱ الرسم ياخذ تقريبًا ${fmtMin(lead)}، فالتجهيز التلقائي يبدأ قبل النشر بـ${fmtMin(lead + 15 + 60 * Math.max(1, +s.review_hours || 2))} عشان تلحق تراجع.`; };
  const saveD = (k, v) => { s[k] = v; dEta(); return updJSON('data/settings.json', x => { x[k] = v; return x; }); };
  $('#dSt').onchange = () => saveD('default_style', $('#dSt').value);
  $$('[data-dq]').forEach(b => b.onclick = () => { $$('[data-dq]').forEach(x => x.classList.remove('on')); b.classList.add('on'); saveD('quality_3d', b.dataset.dq); });
  $$('[data-dl]').forEach(b => b.onclick = () => { $$('[data-dl]').forEach(x => x.classList.remove('on')); b.classList.add('on'); saveD('story_seconds', +b.dataset.dl); });
  dEta();
  $$('[data-pv]').forEach(b => b.onclick = () => { $$('[data-pv]').forEach(x => x.classList.remove('on')); b.classList.add('on'); pv = b.dataset.pv; });
  bindSw('rt', () => { }); bindSw('sub', () => { });
  const mark = (sel, b) => { $$(sel).forEach(x => x.classList.remove('on')); if (b) b.classList.add('on'); };
  $$('[data-ac]').forEach(b => b.onclick = () => { mark('[data-ac]', b); setLook({ accent: b.dataset.ac }); });
  $$('[data-bg]').forEach(b => b.onclick = () => { mark('[data-bg]', b); setLook({ bg: b.dataset.bg }); });
  FONTS.forEach(([f]) => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = 'https://fonts.googleapis.com/css2?family=' + encodeURIComponent(f) + ':wght@500&display=swap&text=' + encodeURIComponent(FONTS.find(x => x[0] === f)[1]); document.head.appendChild(l); });
  $$('[data-ff]').forEach(b => b.onclick = () => { mark('[data-ff]', b); setLook({ family: b.dataset.ff }); });
  $$('[data-fs]').forEach(b => b.onclick = () => { mark('[data-fs]', b); setLook({ font: +b.dataset.fs }); });
  $$('[data-sh]').forEach(b => b.onclick = () => { mark('[data-sh]', b); setLook({ shape: b.dataset.sh }); });
  $('#acCustom').onclick = () => pickColor('لون التطبيق', look().accent, c => { mark('[data-ac]'); setLook({ accent: c }); });
  $('#bgCustom').onclick = () => pickColor('لون الخلفية', look().bg, c => { mark('[data-bg]'); setLook({ bg: c }); });
  $('#lookReset').onclick = () => { localStorage.removeItem('rukn_look'); applyLook(); route(); };
  secretsStatus();
  let icoBlob = null;
  $('#api').onchange = async e => { const f = e.target.files[0]; if (!f) return; icoBlob = await squareIcon(f); $('#apiPrev').src = URL.createObjectURL(icoBlob); $('#apiPrev').style.display = 'block'; };
  $('#apiGo').onclick = async () => {
    const b = $('#apiGo'); const nm = $('#apn').value.trim() || 'ركن هادئ';
    if (!await ask(`نبني نسخة جديدة باسم "${nm}"${icoBlob ? ' وبالأيقونة الجديدة' : ''}؟`, 'ابنِ')) return;
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try {
      const ar = `/repos/${cfg.owner}/${cfg.appRepo || 'rukn-app'}`;
      await putTo(ar, 'flutter/app_name.txt', b64enc(nm));
      if (icoBlob) {
        await putTo(ar, 'flutter/icon.png', await bufB64(icoBlob));
        for (const sz of [192, 512]) {   // the same picture for notifications and the web app
          const im = await createImageBitmap(icoBlob); const c = document.createElement('canvas'); c.width = c.height = sz;
          c.getContext('2d').drawImage(im, 0, 0, sz, sz); const bl = await new Promise(r => c.toBlob(r, 'image/png'));
          await putTo(ar, `icon-${sz}.png`, await bufB64(bl));
        }
      }
      localStorage.setItem('rukn_name', nm);
      toast('بدأ البناء. بعد ١٠ دقايق نزّل النسخة الجديدة من صفحة الإصدارات', 'ok', 6000);
    } catch (e) { toast(String(e.message).includes('403') || String(e.message).includes('404') ? 'المفتاح يحتاج صلاحية على مستودع rukn-app (شوف الشرح)' : 'ما نجح: ' + e.message, 'err', 6000); }
    b.disabled = false; b.textContent = 'ابنِ نسخة بالأيقونة والاسم';
  };
  $$('[data-sec]').forEach(b => b.onclick = async () => {
    const k = b.dataset.sec, v = $('#sec_' + k).value.trim(); if (!v) return toast('الصق المفتاح أول');
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try { await putSecret(k, v); $('#sec_' + k).value = ''; toast('انحفظ ✓'); const st = $('#st_' + k); if (st) { st.textContent = '✓ محفوظ'; st.style.color = 'var(--acc2)'; } }
    catch (e) { toast(String(e.message || e).includes('403') ? 'المفتاح (Token) يحتاج صلاحية Secrets: Read and write' : 'ما انحفظ: ' + (e.message || e)); }
    b.disabled = false; b.textContent = 'احفظ';
  });
  $('#an').onchange = () => { const v = $('#an').value.trim(); if (v) localStorage.setItem('rukn_name', v); else localStorage.removeItem('rukn_name'); document.title = appName(); toast('تغيّر اسم التطبيق'); };
  $('#sv').onclick = async () => {
    await updJSON('data/settings.json', x => Object.assign(x, { publish_time: $('#pt').value || '18:00', review_hours: Math.max(1, +$('#rh').value || 2), if_no_review: nr,
      review_text: $('#rt').classList.contains('on'), alert_threshold: +$('#al').value || 0, llm_provider: pv === 'groq' ? 'groq' : 'claude',
      claude_model: pv === 'sonnet' ? 'claude-sonnet-5-5' : 'claude-haiku-5-5', auto_topic_theme: $('#th').value.trim(), tts_voice: $('#vo').value,
      brand: $('#br').value.trim() || 'ركن هادئ', default_tags: $('#tg').value.split(/[،,]/).map(t => t.trim()).filter(Boolean), subscribe_line: $('#sub').classList.contains('on') }));
    toast('انحفظت');
    window.SETTINGS = { ...s, publish_time: $('#pt').value || '18:00' };
    clockCheck(true);
  };
  $('#conn').onclick = () => { location.hash = '#setup'; };
}

async function usersBox() {
  const box = $('#usersBox'); if (!box) return;
  const got = await usersFile(true);
  if (got === undefined) { box.innerHTML = '<div class="mut">ما قدرت أقرأ قائمة الحسابات. <button class="btn sm" id="uRe">جرّب مرة ثانية</button></div>'; $('#uRe').onclick = usersBox; return; }
  const j = got || { owner: cfg.owner, repo: cfg.repo, appRepo: cfg.appRepo || 'rukn-app', users: [] };
  const own = ownerOf(j), iOwn = USER && USER.u === own;
  const tag = x => x.u === own ? 'مدير النظام' : x.role === 'admin' ? 'مدير' : 'مشاهدة بس';
  box.innerHTML = `${(j.users || []).map(x => `<button class="proc urow" data-eu="${esc(x.u)}"><div class="grow"><b>${esc(x.u)}</b>${USER && x.u === USER.u ? ' <span class="mut small">(أنت)</span>' : ''}
      <div class="mut small">${tag(x)}${x.off ? ' · <span class="bad">موقوف</span>' : ''}</div></div><i class="chev"></i></button>`).join('')}
    <label class="l" for="nu">حساب جديد</label><input type="text" id="nu" dir="auto" placeholder="اسم المستخدم">
    <input type="password" id="np" placeholder="كلمة المرور (٨ أحرف أو أكثر)" autocomplete="new-password">
    <div class="seg"><button data-nr2="viewer" class="on">مشاهدة بس</button><button data-nr2="admin">مدير</button></div>
    <button class="btn pri" id="addU">أضف الحساب</button>
    <div class="mut small">اضغط على أي حساب عشان تغيّر صلاحيته أو كلمة مروره، أو توقفه، أو تحذفه. أي تغيير يوصل لجواله أول ما يفتح التطبيق.</div>`;
  let role = 'viewer';
  box.querySelectorAll('[data-nr2]').forEach(b => b.onclick = () => { box.querySelectorAll('[data-nr2]').forEach(x => x.classList.remove('on')); b.classList.add('on'); role = b.dataset.nr2; });
  const save = async (msg) => { await saveUsers(j); toast(msg, 'ok'); usersBox(); };
  box.querySelectorAll('[data-eu]').forEach(b => b.onclick = () => {
    const x = j.users.find(y => y.u === b.dataset.eu); if (!x) return;
    const isOwn = x.u === own, me = USER && x.u === USER.u;
    if (isOwn && !iOwn) return toast('حساب مدير النظام يعدّله صاحبه بس', 'err');
    sheet(x.u, `${isOwn ? '<div class="mut small" style="text-align:center">مدير النظام: صلاحيته كاملة دايمًا وما ينحذف</div>' : `
        <span class="l">الصلاحية</span><div class="seg"><button data-r="viewer" class="${x.role !== 'admin' ? 'on' : ''}">مشاهدة بس</button><button data-r="admin" class="${x.role === 'admin' ? 'on' : ''}">مدير</button></div>`}
      <span class="l">كلمة المرور الحالية</span><div class="row pwshow"><input type="password" id="cpw" readonly class="grow" dir="ltr" value=""><button class="btn sm" id="cpwEye">إظهار</button></div>
      <label class="l" for="epw">كلمة مرور جديدة (اتركها فاضية لو ما تبي تغيّرها)</label><div class="row"><input type="text" id="epw" class="grow" dir="ltr" autocomplete="off"></div>
      <button class="btn pri" id="eSv">احفظ</button>
      ${isOwn || me ? '' : `<button class="btn" id="eOff">${x.off ? 'شغّل الحساب' : 'أوقف الحساب مؤقتًا'}</button><button class="btn danger" id="eDel">احذف الحساب</button>`}
      <button class="btn ghost" data-close>إلغاء</button>`, (w, close) => {
      let r = x.role;
      const cp = w.querySelector('#cpw'), eye = w.querySelector('#cpwEye');
      readPw(x).then(p => { if (p == null) { cp.type = 'text'; cp.value = ''; cp.placeholder = 'ما انحفظت. اكتب له كلمة جديدة تحت'; eye.remove(); } else cp.value = p; });
      eye.onclick = () => { const show = cp.type === 'password'; cp.type = show ? 'text' : 'password'; eye.textContent = show ? 'إخفاء' : 'إظهار'; };
      w.querySelectorAll('[data-r]').forEach(q => q.onclick = () => { w.querySelectorAll('[data-r]').forEach(z => z.classList.remove('on')); q.classList.add('on'); r = q.dataset.r; });
      w.querySelector('#eSv').onclick = async e => {
        const pw = w.querySelector('#epw').value, bt = e.currentTarget;
        if (pw && pw.length < 8) return toast('كلمة المرور لازم ٨ أحرف أو أكثر', 'err');
        if (me && r !== 'admin') return toast('ما تقدر تشيل صلاحية المدير من نفسك', 'err');
        bt.disabled = true; bt.innerHTML = '<span class="spin"></span>';
        try {
          if (pw) Object.assign(x, await lockFor(x.u, pw, r, cfg.token));
          x.role = isOwn ? 'admin' : r; await save('انحفظ'); close();
        } catch (er) { toast(er.message, 'err'); bt.disabled = false; bt.textContent = 'احفظ'; }
      };
      const off = w.querySelector('#eOff'); if (off) off.onclick = async () => { x.off = !x.off; if (!x.off) delete x.off; close(); await save(x.off ? 'انوقف الحساب' : 'رجع الحساب يشتغل'); };
      const del = w.querySelector('#eDel'); if (del) del.onclick = async () => {
        close(); if (!await ask(`تحذف حساب «${x.u}»؟`, 'احذف', true)) return;
        j.users = j.users.filter(y => y.u !== x.u); await save('انحذف الحساب');
      };
    });
  });
  $('#addU').onclick = async () => {
    const u = $('#nu').value.trim(), pw = $('#np').value, b = $('#addU');
    if (!u) return toast('اكتب اسم المستخدم', 'err');
    if (pw.length < 8) return toast('كلمة المرور لازم ٨ أحرف أو أكثر', 'err');
    if ((j.users || []).some(x => x.u.toLowerCase() === u.toLowerCase())) return toast('الاسم مستخدم', 'err');
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try { j.users = (j.users || []).concat([await lockFor(u, pw, role, cfg.token)]); await save('انضاف الحساب. يقدر يدخل بعد دقيقة'); }
    catch (e) { toast(String(e.message).includes('403') || String(e.message).includes('404') ? 'المفتاح يحتاج صلاحية على مستودع rukn-app' : e.message, 'err'); b.disabled = false; b.textContent = 'أضف الحساب'; }
  };
}
function vLogin(users) {
  page(`<div class="hero"><div class="grow"><div class="hi">${greet()}</div><h1>${esc(appName())}</h1><div class="sub">سجّل دخولك</div></div>${heroArt()}</div>
    <div class="card"><label class="l" for="lu">اسم المستخدم</label><input type="text" id="lu" dir="auto" autocomplete="username">
      <label class="l" for="lp">كلمة المرور</label><input type="password" id="lp" autocomplete="current-password"></div>
    <button class="btn pri" id="lg">دخول</button>
    <a class="mut small" href="#setup" style="text-align:center">أول مرة؟ اربط التطبيق بمفتاح GitHub</a>`);
  const go = async () => {
    const b = $('#lg'), u = $('#lu').value.trim(), pw = $('#lp').value;
    if (!u || !pw) return toast('اكتب اسم المستخدم وكلمة المرور');
    b.disabled = true; b.innerHTML = '<span class="spin"></span>';
    try {
      const find = j => j && (j.users || []).find(x => x.u.toLowerCase() === u.toLowerCase());
      let j = users, rec = find(j), tok = rec && await unlock(rec, pw).catch(() => null);
      if (!tok) { j = await usersFile(true); rec = find(j); tok = rec && await unlock(rec, pw).catch(() => null); }   // the saved list may be old
      if (!tok) throw new Error('اسم المستخدم أو كلمة المرور غلط');
      if (rec.off) throw new Error('حسابك موقوف. كلّم المدير');
      cfg = { ...cfg, owner: j.owner, repo: j.repo, appRepo: j.appRepo || 'rukn-app', token: tok }; localStorage.setItem('rukn_cfg', JSON.stringify(cfg));
      USER = { u: rec.u, role: rec.role }; localStorage.setItem('rukn_user', JSON.stringify(USER));
      document.body.classList.toggle('viewer', VIEWER()); toast('أهلًا ' + rec.u, 'ok'); location.hash = '#home'; route();
    } catch (e) { toast(e.message, 'err'); b.disabled = false; b.textContent = 'دخول'; }
  };
  $('#lg').onclick = go; $('#lp').onkeydown = e => { if (e.key === 'Enter') go(); };
}
async function ownerIn() {
  page('<div class="empty"><span class="spin"></span></div>');
  const j = await usersFile(true);
  if (j === undefined) { page(`<div class="empty"><b>ما قدرت أقرأ قائمة الحسابات</b><br><br><button class="btn pri" onclick="route()">جرّب مرة ثانية</button></div>`); return; }
  const all = (j && j.users) || [], own = all.find(x => x.owner);
  let u = own && own.u;
  if (!own) {   // first run (or the owner account got lost): the default Admin account
    const k = { owner: cfg.owner, repo: cfg.repo, appRepo: cfg.appRepo || 'rukn-app', users: all.filter(x => x.u.toLowerCase() !== DEF_ADMIN[0].toLowerCase()).map(x => { const y = { ...x }; delete y.owner; return y; }) };
    try { k.users.push(Object.assign(await lockFor(DEF_ADMIN[0], DEF_ADMIN[1], 'admin', cfg.token), { owner: true })); await saveUsers(k); }
    catch (e) { page(`<div class="empty"><b>${esc(e.message)}</b><br><br><button class="btn pri" onclick="route()">جرّب مرة ثانية</button></div>`); return; }
    u = DEF_ADMIN[0]; toast(`دخلت بحساب المدير: ${DEF_ADMIN[0]}`, 'ok', 5000);
  }
  USER = { u, role: 'admin' }; localStorage.setItem('rukn_user', JSON.stringify(USER));
  location.hash = '#home'; route();
}
function vSetup() {
  page(`<h1>ربط التطبيق</h1><div class="mut">التطبيق يحفظ بياناتك في مستودع GitHub الخاص فيك. البيانات هذي تنحفظ في جوالك بس.</div>
    <div class="card"><label class="l" for="ow">اسم حسابك في GitHub</label><input type="text" id="ow" dir="ltr" value="${esc(cfg.owner || '')}">
      <label class="l" for="rp">اسم المستودع</label><input type="text" id="rp" dir="ltr" value="${esc(cfg.repo || 'rukn')}">
      <label class="l" for="tk">المفتاح (Token)</label><input type="text" id="tk" dir="ltr" value="${esc(cfg.token || '')}" autocomplete="off">
      <label class="l" for="nf">اسم قناة الإشعارات في ntfy (اختياري)</label><input type="text" id="nf" dir="ltr" value="${esc(cfg.ntfy || '')}"></div>
    <button class="btn pri" id="sv">اتصل</button><div class="mut small">الخطوات بالتفصيل في دليل التركيب.</div>`);
  $('#sv').onclick = async () => {
    cfg = { owner: $('#ow').value.trim(), repo: $('#rp').value.trim(), token: $('#tk').value.trim(), ntfy: $('#nf').value.trim() };
    try { const r = await gh(repo()); if (!r) throw new Error('المستودع غير موجود أو المفتاح ما له صلاحية');
      localStorage.setItem('rukn_cfg', JSON.stringify(cfg)); toast('تم الاتصال'); location.hash = '#admin'; }
    catch (e) { toast(String(e.message || e)); }
  };
}

// ------------------------------------------------------------------ router
async function route(silent) {
  const h = decodeURIComponent(location.hash.slice(1) || 'home');
  if (h === 'setup') { vSetup(); return; }
  if (!cfg.token) { const j = await usersFile(); if (j && (j.users || []).length) vLogin(j); else vSetup(); return; }
  if (!USER) { await ownerIn(); return; }   // only someone who typed the real GitHub key gets here
  if (h === 'admin') { location.hash = '#settings'; return; }
  if (silent !== true) usersFile(true).then(j => {   // the admin deleted this account? sign out at once
    if (!j || !USER) return; const me = (j.users || []).find(x => x.u === USER.u);
    if (!me) return logout('حسابك انحذف من المدير');
    if (me.off) return logout('حسابك موقوف من المدير');
    if (me.role !== USER.role) { USER.role = me.role; localStorage.setItem('rukn_user', JSON.stringify(USER)); toast(me.role === 'admin' ? 'صرت مدير' : 'صار حسابك مشاهدة بس'); route(true); }
  });
  document.body.classList.toggle('viewer', VIEWER());
  if (silent) { const a = document.activeElement; if (a && /INPUT|TEXTAREA|SELECT/.test(a.tagName)) return; if ($('video') && !$('video').paused) return; }
  const ix = h.indexOf('='); const k = ix < 0 ? h : h.slice(0, ix); const rest = ix < 0 ? '' : h.slice(ix + 1);
  if (k === 'approve' && rest) { history.replaceState(null, '', '#home'); approveEp(rest); return route(); }
  SILENT = !!silent; const sy = window.scrollY;
  const lt = silent ? 0 : setTimeout(loading, 160);
  try {
    if (k === 'setup') vSetup();
    else if (k === 'review') await vReview(rest);
    else if (k === 'editor' || k === 'ep') await vEditor(rest);
    else if (k === 'record') { const [id, kind] = rest.split('&'); await vRecord(id, kind || 'intro'); }
    else if (k === 'publish') await vPublish(rest);
    else if (k === 'queue') await vQueue();
    else if (k === 'add') await vAdd(rest || '');
    else if (k === 'styles') await vStyles();
    else if (k === 'settings') await vSettings();
    else await vHome();
  } catch (e) {
    page(`<div class="empty">${ART}<b>ما قدرت أفتح الصفحة</b><br>${esc(String(e.message || e).includes('Failed to fetch') ? 'تأكد إن النت شغّال' : (e.message || e))}<br><br><button class="btn pri" onclick="route()">جرّب مرة ثانية</button></div>`, 'home');
  }
  clearTimeout(lt); if (silent) window.scrollTo(0, sy); SILENT = false;
  showBusy();
}
document.addEventListener('input', e => {
  const main = e.target.closest('main');
  if (main && e.target.matches('input,textarea,select')) main.dataset.dirty = '1';
});
window.addEventListener('hashchange', () => route());
// shared from YouTube app (share target)
(() => { const p = new URLSearchParams(location.search); const u = p.get('url') || (p.get('text') || '').match(/https?:\/\/\S+/)?.[0];
  if (u) { history.replaceState(null, '', location.pathname + '#add=' + encodeURIComponent(u)); } })();
if (navigator.serviceWorker) {
  const had = !!navigator.serviceWorker.controller; let reloaded = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (had && !reloaded) { reloaded = true; location.reload(); } });
  navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(r => r.update()).catch(() => { });
}
route(); if (busy) pollBusy();
