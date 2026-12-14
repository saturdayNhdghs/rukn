"""3D episode renderer (Blender/Cycles). Same plan format and same call as render.render().
The story part is drawn in 3D; intro/outro cards, captions and sound reuse the 2D renderer."""
import math, os, subprocess, sys, tempfile, time
import numpy as np

from . import render as R2


def _bpy():
    try:
        import bpy  # noqa
    except ImportError:
        print('installing Blender (bpy)…', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'bpy'], check=True)
    import bpy
    return bpy


F3 = 15                 # 3D frames per second (video stays 30 fps)
RW, RH = 540, 960       # 3D render size, upscaled to 1080x1920


def _hex(h, d='#ffffff'):
    h = (h or d).lstrip('#')
    if len(h) != 6: h = d.lstrip('#')
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def _reddish(h):
    try:
        r, g, b = (int((h or '').lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)); return r > 150 and g < 110 and b < 110
    except Exception: return False


ARMS = {  # (left side-raise, left forward, right side-raise, right forward) in degrees
    'rest': (8, 0, 8, 0), 'talk': (10, 25, 10, 35), 'raise': (150, 10, 150, 10), 'surrender': (160, 0, 160, 0),
    'point': (8, 0, 10, 85), 'angry': (35, 30, 35, 30), 'give': (10, 60, 10, 60), 'hold': (10, 55, 10, 55),
    'think': (8, 0, 25, 130), 'cross': (10, 70, 10, 70), 'cheeks': (40, 120, 40, 120), 'sneak': (20, 40, 20, 40), 'lap': (10, 40, 10, 40)}


class World:
    def __init__(self, S):
        self.S = S  # the scene3d module

    # ---------------------------------------------------------- environments
    def build(self, sc, style):
        S = self.S; bpy = S.bpy; C = S.C
        S.reset(); S.INK = None
        bg = sc.get('bg', 'room'); night = bool(sc.get('night'))
        pal = (style or {}).get('palette', {})
        self.interior = bg in ('room', 'palace')
        if self.interior:
            self._interior(bg, night, pal)
        else:
            sky = 'night' if night else (style or {}).get('sky', 'sunset')
            S.desert(sky)
            if bg in ('street', 'market', 'house'): self._town(bg)
            if bg == 'garden': self._garden()
            if bg == 'sea': self._sea()
            if bg == 'desert': self._desert_props()
        self.actors = {}; self.props = []

    def _interior(self, bg, night, pal):
        S = self.S; bpy = S.bpy; C = S.C
        wall = S.mat('wall_' + bg, _hex(pal.get('wall_top'), '#E7D3B0' if bg == 'room' else '#EADBB8'))
        floor = S.mat('floor', _hex(pal.get('floor'), '#9C6B45'))
        rug = S.mat('rug', _hex(pal.get('rug'), '#8E2F2F'))
        S.add('plane', (0, 2, 0), (8, 8, 1), m=floor, ink=0)
        S.add('cube', (0, 5.0, 2.5), (8, 0.1, 2.5), m=wall, ink=0)
        for x in (-5.2, 5.2): S.add('cube', (x, 1, 2.5), (0.1, 6, 2.5), m=wall, ink=0)
        S.add('cube', (0, 1.2, 0.01), (2.8, 1.6, 0.01), m=rug, ink=0)
        win = S.mat('window_night' if night else 'window', (0.12, 0.16, 0.35) if night else (1.0, 0.85, 0.6), emit=0.4 if night else 2.5)
        for x in (-2.6, 2.6):
            S.add('cube', (x, 4.88, 2.4), (0.7, 0.05, 0.9), m=win, ink=0.02)
        if bg == 'palace':
            gold = S.mat('gold', _hex('#D4A73A'), rough=0.35)
            for x in (-3.8, -1.6, 1.6, 3.8):
                S.add('cylinder', (x, 4.3, 2.3), (0.28, 0.28, 2.3), m=S.mat('pillar', _hex('#F1E6CF')), vertices=12, ink=0.02)
                S.add('cube', (x, 4.3, 4.55), (0.4, 0.4, 0.12), m=gold, ink=0.02)
            S.add('cube', (0, 4.9, 4.2), (5, 0.06, 0.12), m=gold, ink=0)
        world = bpy.data.worlds.new('w'); C.scene.world = world; world.use_nodes = True
        world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.04, 0.04, 1)
        warm = (1.0, 0.75, 0.48)
        for loc, e in (((0, 1.5, 3.6), 650 if not night else 380), ((-3, -2, 3), 250), ((3, -2, 3), 180)):
            bpy.ops.object.light_add(type='POINT', location=loc); L = C.active_object; L.data.energy = e; L.data.color = warm
            L.data.shadow_soft_size = 1.2
        if not night:
            bpy.ops.object.light_add(type='SUN', rotation=(math.radians(60), 0, math.radians(160)))
            C.active_object.data.energy = 1.5; C.active_object.data.color = (1, 0.85, 0.65)

    def _town(self, bg):
        S = self.S; mud = S.mat('mud', _hex('#C99B67')); dark = S.mat('opening', _hex('#3b2a20'))
        xs = [-6, -3.2, 3.2, 6] if bg != 'house' else [0]
        for k, x in enumerate(xs):
            y = 6.5 + (k % 2) * 0.8; w = 1.3 + (k % 3) * 0.2; h = 1.4 + (k % 2) * 0.6
            S.add('cube', (x, y, h), (w, 1.2, h), m=mud, ink=0.03)
            S.add('cube', (x, y - 1.22, 0.75), (0.32, 0.02, 0.75), m=dark, ink=0)
            S.add('cube', (x + 0.75, y - 1.22, h + 0.4), (0.22, 0.02, 0.22), m=dark, ink=0)
        if bg == 'market':
            for k, x in enumerate((-3.6, -1.2, 1.2, 3.6)):
                col = S.mat(f'canopy{k}', _hex(['#C8432F', '#2F7A6B', '#D9A33A', '#5B4A9C'][k]))
                S.add('cube', (x, 3.6, 0.45), (0.9, 0.45, 0.45), m=S.mat('stall', _hex('#8a5a35')), ink=0.02)
                S.add('cube', (x, 3.6, 1.75), (1.05, 0.6, 0.05), rot=(0.25, 0, 0), m=col, ink=0.02)
                for j in range(3):
                    S.add('uv_sphere', (x - 0.5 + j * 0.5, 3.4, 0.98), (0.16, 0.16, 0.16), m=S.mat(f'fruit{j}', _hex(['#E5862E', '#C93B3B', '#E8C84A'][j])), segments=8, ring_count=6, ink=0.01)
        if bg == 'house':
            S.add('cube', (0, 5.3, 0.9), (0.45, 0.02, 0.9), m=S.mat('door_wood', _hex('#6d4326')), ink=0.02)

    def _garden(self):
        S = self.S
        g = S.bpy.data.materials.get('sand')
        if g: g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*_hex('#7FA457'), 1)
        for p in [(-4.5, 6), (-2.5, 9), (3.5, 7), (5.5, 10)]: S.palm(p, 3.6)
        for k in range(10):
            S.add('uv_sphere', (-6 + k * 1.3, 4.5 + (k % 2), 0.45), (0.6, 0.5, 0.45), m=S.mat('bush', _hex('#4f7f3a')), segments=8, ring_count=6, ink=0.02)

    def _sea(self):
        S = self.S
        S.add('plane', (0, 34, 0.03), (60, 30, 1), m=S.mat('sea', _hex('#2C7FA8'), rough=0.15), ink=0)

    def _desert_props(self):
        S = self.S
        S.palm((-5, 9)); S.acacia((5.5, 11)); S.tent((7, 16), 0.4)

    # ---------------------------------------------------------- characters
    def person(self, aid, spec, X, Y, scale):
        S = self.S; bpy = S.bpy
        typ = spec.get('type', 'man'); head = spec.get('head', 'ghutra')
        female = typ in ('woman', 'old_woman', 'girl')
        s = scale * (0.72 if typ in ('boy', 'girl') else 1.0)
        top = spec.get('top') or ('#1d1a1c' if female else '#EEE9DF')
        if female: top = '#1d1a1c' if typ != 'girl' else top
        root = S.empty(aid, (X, Y, 0)); root.scale = (s * (1.2 if typ == 'big_man' else 1), s, s)
        body_m = S.mat('cloth_' + top, _hex(top))
        body = S.add('cylinder', (0, 0, 0.62), (0.26, 0.2, 0.62), m=body_m, parent=root, vertices=12)
        for v in body.data.vertices:
            if v.co.z < 0: v.co.x *= 1.15 if not female else 1.3; v.co.y *= 1.15
        S.add('uv_sphere', (0, -0.06, 1.5), (0.25, 0.23, 0.3), m=S.mat('face', _hex('#F4EFE6')), parent=root, segments=16, ring_count=10, smooth=True)
        hc = spec.get('head_color') or '#ffffff'
        if female or head == 'scarf':
            cloth = S.mat('hijab_' + (hc if not female or typ == 'girl' else '#151314'), _hex(hc if typ == 'girl' else '#151314'))
            self._drape(root, cloth)
        elif head in ('ghutra', 'shmagh') or (head not in ('turban', 'beanie', 'cap', 'hair', 'none')):
            cloth = S.checker_mat('shmagh', _hex('#C8232C'), _hex('#F5F1EA')) if (head == 'shmagh' or _reddish(hc)) else S.mat('ghutra', _hex('#F7F4EE'))
            self._drape(root, cloth)
            S.add('torus', (0, 0.03, 1.9), (0.31, 0.29, 0.6), m=S.mat('agal', _hex('#151515')), parent=root, major_radius=1, minor_radius=0.09, ink=0)
        elif head == 'turban':
            S.add('torus', (0, -0.02, 1.78), (0.27, 0.25, 0.9), m=S.mat('turban_' + hc, _hex(hc)), parent=root, major_radius=1, minor_radius=0.16, ink=0.015)
            S.add('uv_sphere', (0, -0.02, 1.8), (0.24, 0.22, 0.14), m=S.mat('turban_' + hc, _hex(hc)), parent=root, segments=12, ring_count=6)
        elif head in ('beanie', 'cap', 'hair'):
            S.add('uv_sphere', (0, -0.04, 1.66), (0.26, 0.24, 0.18), m=S.mat('cap_' + hc, _hex(hc)), parent=root, segments=12, ring_count=6)
        arm_m = body_m; hand_m = S.mat('hand', _hex('#E9C8A6'))
        arms = []
        for side in (-1, 1):
            piv = S.empty(f'{aid}_sh{side}', (0.3 * side, 0, 1.12), parent=root)
            S.add('cylinder', (0, 0, -0.27), (0.07, 0.07, 0.27), m=arm_m, parent=piv, vertices=8, ink=0.015)
            S.add('uv_sphere', (0, 0, -0.58), (0.075, 0.075, 0.075), m=hand_m, parent=piv, segments=8, ring_count=6, ink=0.01)
            arms.append(piv)
        for sx in (-0.1, 0.1):
            S.add('cube', (sx, -0.04, 0.03), (0.07, 0.11, 0.03), m=S.mat('sandal', _hex('#2a2320')), parent=root, ink=0.015)
        if typ in ('old_man', 'old_woman'):
            S.add('cylinder', (0.42, -0.1, 0.55), (0.025, 0.025, 0.55), m=S.mat('cane', _hex('#6b4a2c')), parent=root, vertices=6, ink=0.01)
        if 'crown' in (spec.get('extras') or []):
            S.add('cylinder', (0, 0.03, 2.02), (0.2, 0.2, 0.1), m=S.mat('gold', _hex('#D4A73A'), rough=0.35), parent=root, vertices=8, ink=0.015)
        self.actors[aid] = {'root': root, 'arms': arms, 'scale': s}
        return root

    def _drape(self, root, cloth):
        S = self.S
        g = S.add('cylinder', (0, 0.03, 1.45), (0.33, 0.31, 0.42), m=cloth, parent=root, vertices=16, smooth=True)
        for v in g.data.vertices:
            if v.co.z < 0: v.co.x *= 1.25; v.co.y *= 1.15
            if v.co.y < -0.5: v.co.y = -0.45 if v.co.z > 0 else -0.2
        S.add('uv_sphere', (0, 0.03, 1.86), (0.33, 0.31, 0.12), m=cloth, parent=root, segments=16, ring_count=8, smooth=True)

    def prop(self, p, X, Y):
        S = self.S; t = p.get('type')
        if t == 'camel': return S.camel('camel', (X, Y + 1.5, 0), math.radians(20))
        if t == 'palm': return S.palm((X, Y + 3))
        gold = S.mat('gold', _hex('#D4A73A'), rough=0.35); wood = S.mat('wood', _hex('#8a5a35'))
        if t == 'throne':
            r = S.empty('throne', (X, Y + 0.5, 0))
            S.add('cube', (0, 0, 0.45), (0.55, 0.5, 0.45), m=S.mat('velvet', _hex('#8E1F2F')), parent=r)
            S.add('cube', (0, 0.45, 1.3), (0.6, 0.08, 0.9), m=gold, parent=r); return r
        if t == 'table': return S.add('cube', (X, Y + 0.3, 0.42), (0.7, 0.45, 0.42), m=wood)
        if t in ('chest', 'sack', 'money_bag'):
            if t == 'chest': return S.add('cube', (X, Y, 0.3), (0.4, 0.28, 0.3), m=wood)
            return S.add('uv_sphere', (X, Y, 0.35), (0.3, 0.3, 0.35), m=S.mat('burlap', _hex('#B58B57')), segments=10, ring_count=6)
        if t == 'coins':
            r = S.empty('coins', (X, Y, 0))
            for k in range(6): S.add('cylinder', (math.cos(k) * 0.2, math.sin(k) * 0.2, 0.03 + k * 0.01), (0.1, 0.1, 0.02), m=gold, parent=r, vertices=12, ink=0.008)
            return r
        if t == 'door': return S.add('cube', (X, 4.85 if self.interior else 5.3, 0.95), (0.5, 0.05, 0.95), m=S.mat('door_wood', _hex('#6d4326')))
        if t == 'lamp':
            S.bpy.ops.object.light_add(type='POINT', location=(X, Y, 1.6)); L = S.C.active_object; L.data.energy = 120; L.data.color = (1, 0.7, 0.4)
            return S.add('uv_sphere', (X, Y, 1.6), (0.12, 0.12, 0.16), m=S.mat('lampglow', (1, 0.7, 0.35), emit=8), ink=0.01)
        return None


class Renderer3D(R2.Renderer):
    def prerender(self, tmp, samples=6, progress=None):
        import importlib
        bpy = _bpy()
        from . import scene3d as S
        S.bpy = bpy; S.C = bpy.context
        W3 = World(S); self.frames = []
        n_total = int(sum(t1 - t0 for t0, t1, _ in self.scenes) * F3) + 1; done = 0; t_start = time.time()
        for si, (t0, t1, sc) in enumerate(self.scenes):
            W3.build(sc, self.style)
            acts = sc.get('actors') or []
            pos = {}
            for k, a in enumerate(acts):
                aid = a.get('id'); spec = self.chars.get(aid, {'type': 'man'})
                for c in range(1 + int(a.get('copies', 0) or 0)):
                    x = a.get('x', 0.5); x = x[0] if isinstance(x, list) else x
                    key = aid if c == 0 else f'{aid}#{c}'
                    X = (x - 0.5) * 5.0 + (c and (c % 2 * 2 - 1) * (0.9 * ((c + 1) // 2)) or 0)
                    Y = 0.0 + (0.9 if c else 0) + (0.8 if a.get('pose') == 'sit' else 0)
                    W3.person(key, spec, X, Y, float(a.get('scale', 1) or 1))
                    pos[key] = (a, X, Y)
            for p in sc.get('props') or []:
                if p.get('type') in ('thought', 'speech', 'heart', 'star'): continue
                X = (float(p.get('x', 0.5) or 0.5) - 0.5) * 5.0
                try: W3.prop(p, X, 0.6)
                except Exception as e: print('prop skipped', p.get('type'), e)
            cam = S.camera((0, -7, 1.8), (0, 1, 1.2), 30)
            q = (self.style or {}).get('q3d', 'high')
            rw = {'fast': 540, 'high': 720, 'max': 1080}.get(q, RW)
            S.setup_render(rw, rw * 16 // 9, 'CYCLES', samples + (2 if q == 'max' else 0))
            try: S.C.scene.render.use_persistent_data = True
            except Exception: pass
            S.C.scene.render.image_settings.file_format = 'JPEG'; S.C.scene.render.image_settings.quality = 92
            mode = sc.get('camera', 'wide'); focus = sc.get('focus')
            dur = max(t1 - t0, 0.05); nf = max(1, int(math.ceil(dur * F3)))
            centre = (sum(v[1] for v in pos.values()) / len(pos)) if pos else 0.0
            for k in range(nf):
                t = t0 + k / F3; u = k / max(nf - 1, 1)
                spk = self.speaker_at(t)
                for key, (a, X0, Y) in pos.items():
                    A = W3.actors[key]; root = A['root']
                    xs = a.get('x'); mv = a.get('move')
                    if isinstance(xs, list) and len(xs) == 2:
                        X = (R2.ease(u) * (xs[1] - xs[0]) + xs[0] - 0.5) * 5.0
                    elif isinstance(mv, list) and len(mv) == 2:
                        X = ((mv[0] + (mv[1] - mv[0]) * R2.ease(u)) - 0.5) * 5.0
                    else:
                        X = X0
                    talking = key.split('#')[0] == spk
                    bob = 0.03 * math.sin(t * 9) if talking else 0.008 * math.sin(t * 2 + X)
                    root.location = (X, Y, max(bob, 0) if talking else 0)
                    f = a.get('facing')
                    yaw = -50 if f == 'left' else 50 if f == 'right' else max(-35, min(35, (centre - X) * 18))
                    root.rotation_euler = (0, math.radians(3 * math.sin(t * 7)) if talking else 0, math.radians(yaw))
                    preset = a.get('arms') or ('talk' if talking else 'rest')
                    ls, lf, rs, rf = ARMS.get(preset, ARMS['rest'])
                    if talking and preset in ('rest', 'talk'):
                        lf += 15 * math.sin(t * 5); rf += 20 * math.sin(t * 6 + 1)
                    for side, (sr, fw) in zip((-1, 1), ((ls, lf), (rs, rf))):
                        A['arms'][0 if side < 0 else 1].rotation_euler = (math.radians(fw), math.radians(-sr * side), 0)
                # camera
                tgt_key = focus if focus in pos else (spk if spk in pos else None)
                if mode == 'close' and tgt_key:
                    _, X, Y = pos[tgt_key]; X = W3.actors[tgt_key]['root'].location.x
                    d = 2.8 - 0.25 * u
                    S.aim(cam, (X + 0.35, Y - d, 1.65), (X, Y, 1.45), 38)
                elif mode == 'two' and len(pos) >= 2:
                    xs2 = [W3.actors[k2]['root'].location.x for k2 in list(pos)[:2]]
                    mid = sum(xs2) / 2; d = 4.6 - 0.3 * u
                    S.aim(cam, (mid + 0.4, -d, 1.6), (mid, 0.5, 1.25), 32)
                elif mode == 'pan':
                    S.aim(cam, (-1.6 + 3.2 * u, -6.4, 1.7), (-0.8 + 1.6 * u, 1, 1.25), 30)
                else:
                    d = 6.8 - 0.6 * u
                    S.aim(cam, (0.3, -d, 1.85), (0.0, 1.0, 1.2), 30)
                if any(e.get('type') in ('shake', 'fight') for e in sc.get('effects') or []):
                    cam.location.x += 0.05 * math.sin(t * 40); cam.location.z += 0.04 * math.cos(t * 37)
                path = os.path.join(tmp, f'f{si:03d}_{k:04d}.jpg')
                S.C.scene.render.filepath = path
                bpy.ops.render.render(write_still=True)
                self.frames.append((t, path)); done += 1
                if progress and done % 15 == 0: progress(done / n_total)
            print(f'scene {si + 1}/{len(self.scenes)} done, {done} frames, {time.time() - t_start:.0f}s', flush=True)
        self.frames.sort()
        self._fi = 0; self._cache = (None, None)
        g = np.linspace(0, 1, 500)[:, None]
        self.grad = np.clip(np.interp(g, [0, .35, 1], [0, .75, .9]), 0, 1).astype(np.float32)[:, :, None]

    def story_img(self, T):
        import cv2
        fr = self.frames
        while self._fi + 1 < len(fr) and fr[self._fi + 1][0] <= T: self._fi += 1
        while self._fi > 0 and fr[self._fi][0] > T: self._fi -= 1
        path = fr[self._fi][1]
        if self._cache[0] != path:
            im = cv2.imread(path)[..., ::-1]
            self._cache = (path, cv2.resize(im, (R2.W, R2.H), interpolation=cv2.INTER_CUBIC))
        return self._cache[1].copy()

    def frame(self, Tg):
        T = Tg - self.intro
        if not (self.intro <= Tg < self.intro + self.story_dur):
            return super().frame(Tg)
        img = self.story_img(T)
        band = img[1420:].astype(np.float32)
        img[1420:] = (band * (1 - self.grad) + np.array([13, 8, 20], np.float32) * self.grad).astype(np.uint8)
        fade = 0.0
        for i, (t0, t1, sc) in enumerate(self.scenes):
            if t0 <= T < t1 or (i == len(self.scenes) - 1 and T >= t0):
                fade = max(0, 1 - (T - t0) / 0.25) * (0.85 if i else 1)
                if i + 1 < len(self.scenes): fade = max(fade, max(0, 1 - (t1 - T) / 0.15) * 0.6)
                break
        if Tg > self.total - 0.6: fade = max(fade, (Tg - (self.total - 0.6)) / 0.6)
        if fade > 0: img = (img * (1 - fade)).astype(np.uint8)
        self.subs.draw(img, Tg)
        return img


def render(plan, transcript, main_audio, out_path, style=None, mascot=None, lesson='', brand='ركن هادئ',
           intro_audio=None, outro_audio=None, subscribe=True, preview=False, progress=None, samples=6):
    tmp = tempfile.mkdtemp()
    outro_text_dur = 4.5 if (lesson or subscribe) and not outro_audio else 0
    wav, i_d, s_d, o_d = R2.build_audio(main_audio, intro_audio, outro_audio, os.path.join(tmp, 'mix.wav'), outro_pad=outro_text_dur)
    rr = Renderer3D(plan, transcript, style, mascot, lesson, brand, i_d, o_d, R2.envelope(wav), s_d, subscribe)
    rr.prerender(tmp, samples, progress)
    FPS = R2.FPS; n = int(rr.total * FPS); tmp_out = out_path + '.part.mp4'
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{R2.W}x{R2.H}', '-r', str(FPS), '-i', '-',
                           '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', tmp_out], stdin=subprocess.PIPE)
    for f in range(n):
        pr.stdin.write(np.ascontiguousarray(rr.frame(f / FPS)).tobytes())
    pr.stdin.close()
    if pr.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp_out, out_path)
    return rr.total
