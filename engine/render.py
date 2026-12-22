"""Turn a scene plan + transcript + audio into a vertical cartoon video."""
import math, os, random, subprocess, tempfile
import numpy as np
import cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

from . import draw as D, reverence, progress as checkpoints

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, '..', 'fonts')
PI = math.pi

DEFAULT_MASCOT = {'type': 'man', 'skin': 'tan', 'top': '#1f6f66', 'head': 'ghutra', 'head_color': '#ffffff',
                  'extras': ['glasses', 'beard']}


# ------------------------------------------------------------------ text
_fcache = {}
def font(weight, size):
    k = (weight, size)
    if k not in _fcache:
        _fcache[k] = ImageFont.truetype(os.path.join(FONTS, f'cairo-{weight}.ttf'), size, layout_engine=ImageFont.Layout.RAQM)
    return _fcache[k]


def text_img(s, fnt, color, stroke=0, stroke_col=(20, 16, 30, 255)):
    l, t, r, b = fnt.getbbox(s, direction='rtl', stroke_width=stroke)
    asc, desc = fnt.getmetrics()
    im = Image.new('RGBA', (max(1, r - l + 8 + stroke * 2), asc + desc + 8 + stroke * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - l + stroke, 4 + stroke), s, font=fnt, fill=color, direction='rtl',
                            stroke_width=stroke, stroke_fill=stroke_col)
    return np.array(im)


def wrap_block(text, weight, size, color, maxw, stroke=0, align='center', lh=1.55):
    """Render multi-line RTL text block into one RGBA array."""
    fnt = font(weight, size); words = text.split(); lines, cur = [], ''
    for w in words:
        trial = (cur + ' ' + w).strip()
        if cur and fnt.getlength(trial, direction='rtl') > maxw: lines.append(cur); cur = w
        else: cur = trial
    if cur: lines.append(cur)
    imgs = [text_img(l, fnt, color, stroke) for l in lines]
    if not imgs: return np.zeros((1, 1, 4), np.uint8)
    step = int(size * lh); wmax = max(i.shape[1] for i in imgs)
    out = np.zeros((step * (len(imgs) - 1) + imgs[-1].shape[0], wmax, 4), np.uint8)
    for k, im in enumerate(imgs):
        x = (wmax - im.shape[1]) // 2 if align == 'center' else wmax - im.shape[1]
        y = k * step; h = min(im.shape[0], out.shape[0] - y)
        region = out[y:y + h, x:x + im.shape[1]]
        a = im[:h, :, 3:4].astype(np.uint16)
        region[:] = ((im[:h].astype(np.uint16) * a + region.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)
        region[..., 3] = np.maximum(region[..., 3], im[:h, :, 3])
    return out


def blend(dst, src, x, y, alpha=1.0):
    h, w = src.shape[:2]
    x0, y0 = max(x, 0), max(y, 0); x1, y1 = min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0 or alpha <= 0: return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4].astype(np.uint16) * int(min(1, alpha) * 256) >> 8
    r = dst[y0:y1, x0:x1]
    r[:] = ((s[..., :3].astype(np.uint16) * a + r.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)


# ------------------------------------------------------------------ subtitles
class Subs:
    def __init__(self, words, size=70, offset=0.0):
        self.words = [[w['word'], w['start'] + offset, w['end'] + offset] for w in words if w['word'].strip()]
        phrases, cur = [], []
        for i, w in enumerate(self.words):
            cur.append(i)
            if w[0][-1] in '،؟.!?,:' or len(cur) >= 7: phrases.append(cur); cur = []
        if cur: phrases.append(cur)
        merged = []
        for p in phrases:
            if merged and len(p) == 1: merged[-1] += p
            else: merged.append(p)
        self.size = size
        self.phrases = [(p, self.words[p[0]][1], self.words[p[-1]][2]) for p in merged]
        self.cache = {}

    def _layout(self, pi):
        if pi in self.cache: return self.cache[pi]
        idx = self.phrases[pi][0]; size = self.size; fnt = font(700, size); sp = size * 0.3
        imgs = {i: {k: text_img(self.words[i][0], fnt, c, 5) for k, c in
                    [('on', (255, 255, 255, 255)), ('cur', (255, 205, 70, 255)), ('off', (200, 200, 210, 255))]} for i in idx}
        lines, line, lw = [], [], 0
        for i in idx:
            ww = imgs[i]['on'].shape[1]
            if line and lw + sp + ww > 960: lines.append(line); line, lw = [], 0
            lw += (sp if line else 0) + ww; line.append(i)
        lines.append(line)
        lh = int(size * 1.6); pos = {}
        for li, line in enumerate(lines):
            tot = sum(imgs[i]['on'].shape[1] for i in line) + sp * (len(line) - 1); x = (W + tot) / 2
            for i in line:
                ww = imgs[i]['on'].shape[1]; x -= ww; pos[i] = (int(x), li * lh); x -= sp
        if len(self.cache) > 6: self.cache.clear()
        self.cache[pi] = (imgs, pos, len(lines) * lh)
        return self.cache[pi]

    def draw(self, img, t):
        if not self.phrases: return
        cand = [i for i, p in enumerate(self.phrases) if t >= p[1] - 0.1]
        if not cand: return
        pi = cand[-1]
        if t > self.phrases[pi][2] + 1.5: return
        imgs, pos, th = self._layout(pi)
        e = min(1, max(0, (t - self.phrases[pi][1] + 0.1) / 0.25))
        y0 = 1640 - th // 2 + int((1 - e) * 20)
        for i in self.phrases[pi][0]:
            w, ws, we = self.words[i]
            k = 'cur' if ws <= t < we + 0.08 else ('on' if t >= ws else 'off')
            blend(img, imgs[i][k], pos[i][0], y0 + pos[i][1], e)


# ------------------------------------------------------------------ helpers
def holy_light(c, x, y, s, T, talk=0.0):
    """A person-sized soft light (no body, no face, no lines) for prophets, messengers and angels."""
    h = 420 * s; w = 140 * s; cy = y - h / 2; k = 1 + 0.03 * math.sin(T * 2) + 0.08 * talk
    for rr, a in ((1.8, 0.35), (1.3, 0.6), (1.0, 1.0), (0.75, 1.0), (0.5, 1.0)):
        g = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
        g.add_color_stop_rgba(0, 1, 1, 0.97, a); g.add_color_stop_rgba(0.65, 1, 0.95, 0.8, a * 0.85); g.add_color_stop_rgba(1, 1, 0.88, 0.6, 0)
        c.save(); c.translate(x, cy); c.scale(w * rr * k, h / 2 * rr * k); c.arc(0, 0, 1, 0, 2 * math.pi); c.set_source(g); c.fill(); c.restore()


def ease(x):
    x = min(max(x, 0), 1); return x * x * (3 - 2 * x)


def pop(u, at, d=0.08):
    x = (u - at) / d
    if x <= 0.001: return 0.0
    if x >= 1: return 1.0
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def envelope(wav_path):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', wav_path, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    hop = 16000 // FPS; n = max(1, len(a) // hop)
    r = np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(1)) if len(a) >= hop else np.zeros(1)
    p = np.percentile(r, 95) or 1
    return np.clip(r / p, 0, 1.3)


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


# ------------------------------------------------------------------ the renderer
class Renderer:
    def __init__(self, plan, transcript, style=None, mascot=None, lesson='', brand='ركن هادئ',
                 intro_dur=0.0, outro_dur=0.0, env=None, story_dur=None, subscribe=True):
        # Covers old JSON plans and all renderers inheriting this timeline.
        plan = reverence.guard(plan, transcript)
        self.plan = plan; self.style = style or {}; self.pal = self.style.get('palette', {})
        try:
            from . import draw as _D
            _D.LW_SCALE = [0.35, 0.75, 1.0, 1.5][int(min(max(round(float(self.style.get('line', 2))), 0), 3))]
        except Exception: pass
        self.mascot = mascot or DEFAULT_MASCOT; self.lesson = lesson.strip(); self.brand = brand
        self.intro = intro_dur; self.env = env if env is not None else np.zeros(1)
        segs = transcript.get('segments', [])
        self.segs = segs
        self.story_dur = story_dur or (segs[-1]['end'] + 0.6 if segs else 10)
        self.outro = outro_dur if outro_dur > 0 else (4.5 if (self.lesson or subscribe) else 0)
        self.outro_has_voice = outro_dur > 0
        self.subscribe = subscribe
        self.total = self.intro + self.story_dur + self.outro
        words = []
        for s in segs:
            ws = s.get('words') or []
            if not ws:
                toks = s['text'].split(); L = [len(w) + 2 for w in toks]; tot = sum(L) or 1; c0 = s['start']
                for w, l in zip(toks, L):
                    d = (s['end'] - s['start']) * l / tot; ws.append({'word': w, 'start': c0, 'end': c0 + d}); c0 += d
            words += ws
        self.subs = Subs(words, int(self.style.get('caption_size', 70)), offset=self.intro)
        self.chars = plan.get('characters', {})
        self.speakers = plan.get('speakers', [])
        self.scenes = self._timeline(plan.get('scenes', []))
        self.earth_times = [(lo, hi) for lo, hi, sc in self.scenes if sc.get('earth_only')]
        self.overlays = []
        self._txt = {}

    def _timeline(self, scenes):
        out = []; n = len(self.segs)
        for i, sc in enumerate(scenes):
            f = int(min(max(sc.get('from', 0), 0), max(n - 1, 0)))
            st = 0.0 if i == 0 else (self.segs[f]['start'] if n else 0)
            out.append([st, None, sc])
        out.sort(key=lambda z: z[0])
        for i in range(len(out)):
            out[i][1] = out[i + 1][0] if i + 1 < len(out) else self.story_dur
        return [o for o in out if o[1] - o[0] > 0.05] or [[0, self.story_dur, {'bg': 'room', 'actors': []}]]

    def speaker_at(self, t):
        for i, s in enumerate(self.segs):
            if s['start'] - 0.05 <= t < s['end'] + 0.05:
                return self.speakers[i] if i < len(self.speakers) else 'narrator'
        return None

    def mouth(self, T, on):
        if not on: return 0.0
        i = min(int(T * FPS), len(self.env) - 1)
        v = float(self.env[i]) if i >= 0 else 0
        return min(1.0, v * 1.1) if v > 0.12 else 0.0

    def head_props(self, c, sc, u, T, heads):
        """Thought and speech bubbles, hearts, question marks… next to a head (used by 2D, hybrid and 3D)."""
        for p in sc.get('props', []):
            if not p.get('on'): continue
            if p['on'] not in heads: continue
            a = pop(u, p.get('at', 0)) * (1 - ease((u - p.get('until', 2)) / 0.05))
            if a <= 0: continue
            hx, hy = heads[p['on']]; typ = p.get('type')
            if typ == 'question': D.qmark(c, hx + 40, hy - 180, a)
            elif typ == 'exclaim': D.bang(c, hx + 40, hy - 170, a)
            elif typ == 'hearts':
                for i in range(4):
                    q = ((T * 0.8) + i * 0.25) % 1
                    D.heart(c, hx + 60 * math.sin(i * 2 + T * 3), hy - 120 - q * 260, 26 + (i * 7) % 14)
            elif typ == 'dizzy':
                for i in range(3):
                    ang = T * 4 + i * 2 * PI / 3
                    D.star(c, hx + 100 * math.cos(ang), hy - 80 + 26 * math.sin(ang), 20, ang)
            elif typ == 'sweat':
                c.new_path(); c.move_to(hx + 90, hy - 60); c.curve_to(hx + 105, hy - 35, hx + 110, hy - 20, hx + 95, hy - 15)
                c.curve_to(hx + 80, hy - 20, hx + 83, hy - 35, hx + 90, hy - 60); D.fs(c, D.hexc('#8fd3ff'), 3)
            elif typ == 'thought':
                zoom = max(c.get_matrix()[0], 0.5); k = min(1.0, 1.1 / zoom)   # in close-ups the bubble stays bubble-sized on screen
                tx = hx + 150 * k; ty = hy - 330 * k
                x0, y0 = c.device_to_user(250, 200); x1, _ = c.device_to_user(W - 250, 0)
                tx = min(max(tx, x0), x1); ty = max(ty, y0)
                c.save(); c.translate(tx, ty); c.scale(k, k); c.translate(-tx, -ty)
                D.thought(c, tx, ty, p.get('icon', 'question'), min(1, a), T); c.restore()
            elif typ == 'speech':
                text = str(p.get('text', ''))[:40]
                img = self.text_cached(('sp', text), lambda: wrap_block(text, 800, 64, (20, 16, 30, 255), 520))
                bw, bh = img.shape[1] + 80, img.shape[0] + 50
                bx = min(max(hx, bw / 2 + 30), W - bw / 2 - 30); by = max(hy - 260, c.device_to_user(0, 200)[1])
                D.speech_box(c, bx, by, bw, bh, hx, hy - 110, a)
                dx, dy = c.user_to_device(bx, by)
                self.overlays.append((img, int(dx - img.shape[1] / 2), int(dy - img.shape[0] / 2 - 4), a))

    def _blit_bg(self, c, path):
        if not hasattr(self, '_bgsurf'): self._bgsurf = {}
        s = self._bgsurf.get(path)
        if s is None:
            import cv2
            im = cv2.imread(path)
            bgra = np.ascontiguousarray(np.dstack([im, np.full(im.shape[:2], 255, np.uint8)]))
            s = (cairo.ImageSurface.create_for_data(memoryview(bgra.reshape(-1)), cairo.FORMAT_RGB24, im.shape[1], im.shape[0], im.shape[1] * 4), bgra)
            self._bgsurf[path] = s
        surf = s[0]
        c.save(); c.scale(W / surf.get_width(), H / surf.get_height())
        c.set_source_surface(surf, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint(); c.restore()

    def _shadow(self, c, spec, st, interior, night):
        """Shadow of the 2D character cast on the 3D ground, matching the scene light (long and soft at sunset, short indoors)."""
        x, yf = st['x'], st['y']
        shx, sy, a = (0.3, -0.18, 0.38) if interior else ((0.2, -0.22, 0.22) if night else (0.9, -0.32, 0.45))
        c.save()
        c.translate(x, yf); c.transform(cairo.Matrix(1, 0, shx, sy, 0, 0)); c.translate(-x, -yf)
        c.push_group()
        D.person(c, spec, x, yf, st['scale'], st['facing'], st['pose'], st['phase'], st['arms'],
                 st['expr'], 0, 0, 0.8, st['bob'], st['lean'], st['osc'])
        pat = c.pop_group()
        for dx, k in ((0, 1.0), (4, 0.45), (-4, 0.45)):   # same light as the 3D world; a little softness at the edges
            c.save(); c.translate(dx, 0); c.set_source_rgba(0.06, 0.04, 0.03, a * k); c.mask(pat); c.restore()
        c.restore()

    def text_cached(self, key, fn):
        if key not in self._txt: self._txt[key] = fn()
        return self._txt[key]

    # ---------------------------------------------------------- scene
    def draw_scene(self, c, sc, t0, t1, t, T):
        dur = max(t1 - t0, 0.01); u = (t - t0) / dur
        bgname = sc.get('bg', 'room'); night = bool(sc.get('night')); floor = D.FLOOR.get(bgname, 1300)
        interior = bgname in ('room', 'palace')
        heads = {}
        acts = []
        for k, a in enumerate(sc.get('actors', [])):
            st = self.actor_state(a, sc, u, dur, k, T, floor, interior)
            if not st: continue
            acts.append(st)
            n = int(min(max(a.get('copies', 0) or 0, 0), 5))      # a group: courtiers, guards, crowd
            for j in range(n):
                cp = dict(st); out = -1 if st['x'] < W / 2 else 1; step = j + 1     # spread toward the nearer edge, in back rows
                cp['x'] = min(max(st['x'] + out * step * 78 * st['scale'], 50), W - 50)
                cp['scale'] = st['scale'] * (0.9 - 0.03 * step)
                cp['y'] = st['y'] - (34 if j % 2 == 0 else 14); cp['layer'] = st['layer'] - 0.5 - 0.1 * step; cp['id'] = f"{st['id']}#{j}"
                cp['mouth'] = st['mouth'] if j == 0 else 0; cp['phase'] = st['phase'] + j; cp['seat'] = None
                acts.append(cp)
        # camera: wide (default), close on one character, or two-shot; always a slow push for life
        cam = sc.get('camera', 'wide'); focus = sc.get('focus')
        for ch in sorted(sc.get('changes', []), key=lambda z: z.get('at', 0)):
            if ch.get('at', 0) <= u and ch.get('camera'): cam = ch['camera']; focus = ch.get('focus', focus)
        fx, fy, z = 540, 1150, ((1.14 + 0.05 * u) if interior else (1.0 + 0.06 * u))
        tgt = [s for s in acts if s['id'] == focus] or ([s for s in acts if '#' not in s['id']][:1] if cam == 'close' else [])
        if cam == 'close' and tgt:
            hx, hy = D.head_pos(tgt[0]['x'], tgt[0]['y'], tgt[0]['scale'], tgt[0]['spec'], tgt[0]['pose'], tgt[0]['facing'])
            fx, fy, z = hx, hy + 260, 1.75 + 0.08 * u
        elif cam == 'two':
            main = [s for s in acts if '#' not in s['id']][:2]
            if main: fx = sum(s['x'] for s in main) / len(main); fy = floor - 330; z = 1.35 + 0.05 * u
        elif cam == 'pan':
            fx = 540 + (u - 0.5) * 260; z = (1.2 if interior else 1.08)
        sh = 0
        for ef in sc.get('effects', []):
            if ef.get('type') in ('shake', 'fight') and ef.get('at', 0) <= u <= ef.get('until', 1): sh = 10
        c.save()
        c.translate(sh * math.sin(T * 61), sh * math.cos(T * 47))
        sy = 960 if cam == 'close' else 1150
        c.translate(540, sy); c.scale(z, z); c.translate(-fx, -fy if cam in ('close', 'two') else -1150)
        door = 0.0
        for ef in sc.get('effects', []):
            if ef.get('type') == 'door_open':
                a = ef.get('at', 0.5); door = ease((u - a) / 0.08) - ease((u - ef.get('until', a + 0.3)) / 0.08)
        if getattr(self, 'bgimgs', None) and id(sc) in self.bgimgs:
            self._blit_bg(c, self.bgimgs[id(sc)])   # hybrid: rich 3D world behind the 2D characters
        else:
            D.bg(c, bgname, T, self.pal, night, door)
        fight = None; fight_ids = set()
        for ef in sc.get('effects', []):
            if ef.get('type') == 'fight' and ef.get('at', 0) <= u <= ef.get('until', 1):
                fight = ef; fight_ids = set(ef.get('ids', []))
        for st in sorted(acts, key=lambda s: s['layer']):
            if st['seat'] and st['seat'] != 'none':
                D.seat(c, st['seat'], st['x'], floor + 30, 1.0, self.pal.get('chair', '#3f8f6b'))
        for p in sc.get('props', []):
            if p.get('on'): continue
            k = pop(u, p.get('at', 0)) * (1 - ease((u - p.get('until', 2)) / 0.05))
            if k <= 0: continue
            px = float(p.get('x', 0.5)) * W; py = floor if p.get('y') is None else float(p['y']) * H
            D.prop(c, p.get('type', 'coins'), px, py, k * float(p.get('scale', 1.0)), T)
        for st in sorted(acts, key=lambda s: s['layer']):
            if st['id'].split('#')[0] in fight_ids: continue
            spec = st['spec']
            if st['alpha'] < 1:
                c.push_group()
            if getattr(self, 'bgimgs', None) and spec.get('type') != 'light' and st['alpha'] >= 1:
                self._shadow(c, spec, st, interior, night)
            if spec.get('type') == 'light':   # prophets, messengers, angels: light, never a body or a face
                holy_light(c, st['x'], st['y'], st['scale'], T, st['mouth'])
            else:
                D.person(c, spec, st['x'], st['y'], st['scale'], st['facing'], st['pose'], st['phase'], st['arms'],
                         st['expr'], st['mouth'], st['blink'], 0.8, st['bob'], st['lean'], st['osc'])
            if st['alpha'] < 1:
                c.pop_group_to_source(); c.paint_with_alpha(max(0, st['alpha']))
            heads[st['id']] = D.head_pos(st['x'], st['y'], st['scale'], spec, st['pose'], st['facing'])
        if fight:
            D.fight_cloud(c, T, float(fight.get('x', 0.45)) * W, floor - 250)
        # head-attached props
        self.head_props(c, sc, u, T, heads)
        if sc.get('dream'):
            g = cairo.RadialGradient(540, 960, 400, 540, 960, 1100); g.add_color_stop_rgba(0, 1, 1, 1, 0); g.add_color_stop_rgba(1, .85, .9, 1, .85)
            c.rectangle(-200, -200, W + 400, H + 400); c.set_source(g); c.fill()
        if bgname == 'sea':
            hyb = bool(getattr(self, 'bgimgs', None))
            if hyb: c.push_group()
            D.waves(c, T, 1240, D.hexc('#1F6E8C' if hyb else '#1f4f8f'), 40, 2); D.waves(c, T, 1420, D.hexc('#185a74' if hyb else '#163f78'), 34, 4, 0.015)
            if hyb: c.pop_group_to_source(); c.paint_with_alpha(0.8)
        for ef in sc.get('effects', []):
            if ef.get('type') == 'rain':
                rnd = random.Random(int(T * 20))
                c.set_source_rgba(.8, .85, 1, .5); c.set_line_width(4)
                for i in range(80):
                    x = rnd.uniform(0, W); y = rnd.uniform(0, H); c.move_to(x, y); c.line_to(x - 12, y + 40)
                c.stroke()
        c.restore()
        a = 0.0
        for ef in sc.get('effects', []):
            if ef.get('type') == 'flash':
                d = abs(u - ef.get('at', 0)) * dur; a = max(a, 1 - d / 0.25)
        if a > 0:
            c.rectangle(0, 0, W, H); c.set_source_rgba(1, 1, 1, a); c.fill()

    def actor_state(self, a, sc, u, dur, k, T, floor, interior):
        aid = a.get('id'); spec = self.chars.get(aid)
        if spec is None: return None
        st = dict(a)
        for ch in sorted(sc.get('changes', []), key=lambda z: z.get('at', 0)):
            if ch.get('id') == aid and ch.get('at', 0) <= u:
                st.update({kk: vv for kk, vv in ch.items() if kk not in ('id', 'at')})
        if st.get('hide'): return None
        x = st.get('x', 0.5); pose = st.get('pose', 'stand'); facing = 1 if st.get('facing', 'right') == 'right' else -1
        moving = False; phase = 0.0
        if isinstance(x, (list, tuple)) and len(x) == 2:
            m0, m1 = st.get('move', [0.0, 0.6]) if isinstance(st.get('move'), (list, tuple)) else (0.0, 0.6)
            q = (u - m0) / max(m1 - m0, 0.01)
            moving = 0 < q < 1
            x = x[0] + (x[1] - x[0]) * ease(q) if not moving else x[0] + (x[1] - x[0]) * q
            if moving:
                facing = 1 if st['x'][1] > st['x'][0] else -1
        x = float(x) * W
        enter = st.get('enter', 'none'); alpha = 1.0; y = floor
        te = u * dur
        if enter in ('left', 'right') and te < 1.0:
            q = ease(te / 1.0); off = -260 if enter == 'left' else W + 260
            x = off + (x - off) * q; moving = True; facing = 1 if enter == 'left' else -1
        elif enter == 'top' and te < 0.6:
            y = -300 + (floor + 300) * (te / 0.6)
        elif enter == 'fade':
            alpha = min(1, te / 0.5)
        ex = st.get('exit', 'none'); tl = (1 - u) * dur
        if ex in ('left', 'right') and tl < 1.0:
            q = ease(1 - tl / 1.0); off = -260 if ex == 'left' else W + 260
            x = x + (off - x) * q; moving = True; facing = -1 if ex == 'left' else 1
        elif ex == 'fade' and tl < 0.6:
            alpha = min(alpha, tl / 0.6)
        if moving and pose not in ('run',): pose = 'walk'
        speed = 7.0 * float(self.style.get('pace', 1.0))
        if pose in ('walk', 'run'): phase = T * (speed * (1.6 if pose == 'run' else 1))
        Tg = self.intro + T
        talking = self.speaker_at(T) == aid
        mouth = self.mouth(Tg, talking)
        arms = st.get('arms', 'rest')
        if talking and arms == 'rest' and pose != 'lie': arms = 'talk'
        expr = st.get('expr', 'normal'); osc = math.sin(T * 5 + k) if talking or arms == 'angry' else 0
        if arms == 'angry': osc = math.sin(T * 9 + k)
        bob = 0.0
        if pose in ('walk', 'run'): bob = -abs(math.sin(phase)) * (16 if pose == 'run' else 12)
        if expr in ('scared',) and not moving: bob = -abs(math.sin(T * 30)) * 5
        if arms == 'angry': bob = -abs(math.sin(T * 9)) * 8
        scale = float(st.get('scale', 0.9 if interior else 0.8))
        if pose == 'lie':
            reach = 330 * scale
            x = max(x, reach + 60) if facing == 1 else min(x, W - reach - 60)
        extras = list(spec.get('extras', [])) + list(st.get('extras', []))
        sp = dict(spec); sp['extras'] = extras
        seed = (hash(aid) % 100) / 30
        return dict(id=aid, spec=sp, x=x, y=y, scale=scale, facing=facing, pose=pose, phase=phase, arms=arms, expr=expr,
                    mouth=mouth, blink=((T + seed) % 3.3) < 0.12 and expr not in ('scared', 'surprised'), bob=bob,
                    lean=float(st.get('lean', 0)), osc=osc, seat=st.get('seat') if pose == 'sit' else None,
                    alpha=alpha, layer=float(st.get('layer', k)))

    # ---------------------------------------------------------- cards
    def draw_card(self, c, t, dur, T, which):
        D.bg(c, 'card', T, self.pal)
        talking = (which == 'intro') or self.outro_has_voice
        m = self.mouth(T, talking)
        if not getattr(self, 'no_mascot', False): D.person(c, self.mascot, 540, 1340, 1.2, -1 if which == 'outro' else 1, 'stand', 0,
                 'talk' if m > 0 else ('raise' if which == 'outro' and t < 0.6 else 'rest'), 'happy' if m == 0 else 'normal',
                 m, ((T % 3.1) < 0.12), 0.0, 0, 0, math.sin(T * 5))
        brand = self.text_cached(('brand', self.brand), lambda: text_img(self.brand, font(800, 84), (242, 181, 68, 255), 6))
        self.overlays.append((brand, (W - brand.shape[1]) // 2, 150, min(1, t / 0.4)))
        if which == 'outro':
            if self.lesson:
                les = self.text_cached(('les', self.lesson), lambda: wrap_block(self.lesson, 800, 72, (255, 255, 255, 255), 920, 5))
                self.overlays.append((les, (W - les.shape[1]) // 2, 300, min(1, max(0, (t - 0.3) / 0.4))))
            if self.subscribe:
                sub = self.text_cached('sub', lambda: wrap_block('اشترك عشان يوصلك الجديد', 800, 66, (20, 16, 30, 255), 900))
                k = pop(t / max(dur, .1), 0.25, 0.12)
                if k > 0:
                    bw, bh = sub.shape[1] + 90, sub.shape[0] + 40
                    c.save(); c.translate(540, 1500); c.scale(k, k)
                    D.rr(c, -bw / 2, -bh / 2, bw, bh, bh / 2); D.fs(c, D.hexc('#f2b544'), 6); c.restore()
                    self.overlays.append((sub, (W - sub.shape[1]) // 2, 1500 - sub.shape[0] // 2 - 4, min(1, k)))

    # ---------------------------------------------------------- frame
    def frame(self, Tg):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(surf)
        self.overlays = []
        T = Tg - self.intro
        fade = 0.0; white = False
        if Tg < self.intro:
            self.draw_card(c, Tg, self.intro, Tg, 'intro')
        elif (T < self.story_dur and getattr(self, 'cine', None) and
              not any(lo <= T < hi for lo, hi in self.earth_times)):
            arr = np.ndarray((H, W, 4), np.uint8, surf.get_data())
            arr[..., :3] = self.cine.frame(T)[..., ::-1]; surf.mark_dirty()
            hl = self.cine.holy(T)
            if hl:   # prophets, messengers, angels: pure light in the empty space the picture keeps for them
                holy_light(c, hl[0], hl[1], hl[2] * H / 420, T, 0.0)
            g = cairo.LinearGradient(0, 1420, 0, 1920); g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(.4, 0, 0, 0, .55); g.add_color_stop_rgba(1, 0, 0, 0, .8)
            c.rectangle(0, 1420, W, 500); c.set_source(g); c.fill()
            if T < 0.4 and self.intro > 0: fade = 1 - T / 0.4
        elif T < self.story_dur:
            for i, (t0, t1, sc) in enumerate(self.scenes):
                if t0 <= T < t1 or (i == len(self.scenes) - 1 and T >= t0):
                    self.draw_scene(c, sc, t0, t1, T, T)
                    dream = bool(sc.get('dream')); white = dream or (i > 0 and self.scenes[i - 1][2].get('dream'))
                    if sc.get('earth_only'): white = False
                    fade = max(0, 1 - (T - t0) / 0.3) if (i > 0 or self.intro == 0) else max(0, 1 - (T - t0) / 0.3)
                    if i + 1 < len(self.scenes): fade = max(fade, max(0, 1 - (t1 - T) / 0.2) * 0.8)
                    break
            g = cairo.LinearGradient(0, 1420, 0, 1920); g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(.35, .05, .03, .08, .75); g.add_color_stop_rgba(1, .05, .03, .08, .9)
            c.rectangle(0, 1420, W, 500); c.set_source(g); c.fill()
        else:
            to = T - self.story_dur
            self.draw_card(c, to, self.outro, Tg, 'outro')
            fade = max(0, 1 - to / 0.35)
        if Tg > self.total - 0.6: fade = max(fade, (Tg - (self.total - 0.6)) / 0.6); white = False
        if fade > 0:
            c.rectangle(0, 0, W, H); (c.set_source_rgba(1, 1, 1, fade) if white else c.set_source_rgba(0, 0, 0, fade)); c.fill()
        surf.flush()
        img = np.ndarray((H, W, 4), np.uint8, surf.get_data())[..., [2, 1, 0]].copy()
        for (im, x, y, a) in self.overlays: blend(img, im, x, y, a * (1 - fade))
        if self.intro <= Tg < self.intro + self.story_dur: self.subs.draw(img, Tg)
        return img


# ------------------------------------------------------------------ audio + encode
def build_audio(main_audio, intro=None, outro=None, out_wav=None, outro_pad=0.0, story_pad=0.6):
    """Concatenate intro + story (+pad) + outro into one wav. Returns (path, intro_dur, story_dur, outro_dur)."""
    tmp = tempfile.mkdtemp()
    parts = []; durs = []
    for p in (intro, main_audio, outro):
        if p and os.path.exists(p):
            q = os.path.join(tmp, f'p{len(parts)}.wav')
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', p, '-ac', '2', '-ar', '44100', q], check=True)
            parts.append(q); durs.append(duration(q))
        else:
            parts.append(None); durs.append(0.0)
    intro_d, story_d, outro_d = durs
    story_d += story_pad
    inputs, filt, labels = [], [], []
    k = 0
    for i, p in enumerate(parts):
        if p is None: continue
        inputs += ['-i', p]
        pad = story_pad if i == 1 else 0
        filt.append(f'[{k}:a]apad=pad_dur={pad}[a{k}]'); labels.append(f'[a{k}]'); k += 1
    extra = outro_pad if outro_d == 0 else 0
    out_wav = out_wav or os.path.join(tmp, 'mix.wav')
    fc = ';'.join(filt) + ';' + ''.join(labels) + f'concat=n={k}:v=0:a=1,apad=pad_dur={extra}[out]'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + inputs + ['-filter_complex', fc, '-map', '[out]', out_wav], check=True)
    return out_wav, intro_d, story_d, outro_d


def add_sfx(R, wav, tmp, world=None, level='light'):
    if level == 'off': return wav
    try:
        from . import sfx as FX
        fx = FX.build([(a, b, c) for a, b, c in (getattr(R, 'scenes_audio', None) or R.scenes)], R.story_dur, R.intro, R.total, os.path.join(tmp, 'fx.wav'), world, level)
        return FX.mix_under(wav, fx, os.path.join(tmp, 'final.wav'))
    except Exception as e:
        print('sound effects skipped:', e); return wav


def render(plan, transcript, main_audio, out_path, style=None, mascot=None, lesson='', brand='ركن هادئ',
           intro_audio=None, outro_audio=None, subscribe=True, preview=False, progress=None, sfx=True, cine=None, world_ai=None):
    """Render full episode. preview=True makes a small fast version for the app. cine: a cinematic manifest (paid pictures)."""
    tmp = tempfile.mkdtemp()
    outro_text_dur = 4.5 if (lesson or subscribe) and not outro_audio else 0
    wav, i_d, s_d, o_d = build_audio(main_audio, intro_audio, outro_audio, os.path.join(tmp, 'mix.wav'), outro_pad=outro_text_dur)
    env = envelope(wav)
    R = Renderer(plan, transcript, style, mascot, lesson, brand, i_d, o_d, env, s_d, subscribe)
    total = R.total
    if world_ai or cine or (style or {}).get('engine') == 'hybrid':
        checkpoints.phase('background')
    if (style or {}).get('engine') == 'hybrid':
        try:
            from .render3d import backgrounds
            R.bgimgs = backgrounds(R.scenes, style, plan.get('era', 'modern'), tmp)
        except Exception as e:
            print('3D backgrounds failed, using drawn ones:', e)
    if world_ai:   # AI-painted places behind our animated characters ({} on any problem: the drawn places are used)
        bg = world_ai(R)
        if bg: R.bgimgs = bg
    if cine:
        from .cine import Cine
        man = cine(R) if callable(cine) else cine   # buys the pictures now that the timing is known
        R.cine = Cine(man, R)
        R.scenes_audio = R.cine.sound_scenes()
    if sfx: checkpoints.phase('mix')
    if sfx: wav = add_sfx(R, wav, tmp, (style or {}).get('world'), sfx if isinstance(sfx, str) else 'light')
    n = int(total * FPS)
    checkpoints.phase('compose', 0, n)
    vf = ['-vf', 'scale=540:960'] if preview else []
    crf = '28' if preview else '20'
    tmp_out = out_path + '.part.mp4'
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-i', wav, '-map', '0:v', '-map', '1:a'] + vf +
                          ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', crf, '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', tmp_out], stdin=subprocess.PIPE)
    for f in range(n):
        pr.stdin.write(R.frame(f / FPS).tobytes())
        if (f + 1) % 30 == 0: checkpoints.phase('compose', f + 1, n)
        if progress and f % 150 == 0: progress(f / n)
    pr.stdin.close()
    if pr.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp_out, out_path)
    checkpoints.phase('compose', n, n)
    return total


def stills(plan, transcript, main_audio, times, out_jpg, **kw):
    import cv2
    tmp = tempfile.mkdtemp()
    lesson = kw.get('lesson', ''); subscribe = kw.get('subscribe', True)
    wav, i_d, s_d, o_d = build_audio(main_audio, kw.get('intro_audio'), kw.get('outro_audio'), os.path.join(tmp, 'm.wav'),
                                     outro_pad=4.5 if (lesson or subscribe) and not kw.get('outro_audio') else 0)
    R = Renderer(plan, transcript, kw.get('style'), kw.get('mascot'), lesson, kw.get('brand', 'ركن هادئ'), i_d, o_d, envelope(wav), s_d, subscribe)
    ims = [cv2.resize(cv2.cvtColor(R.frame(t), cv2.COLOR_RGB2BGR), (360, 640)) for t in times]
    cv2.imwrite(out_jpg, np.hstack(ims))
    return R.total
