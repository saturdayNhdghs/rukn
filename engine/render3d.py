"""3D episode renderer (Blender/Cycles). Same plan format and same call as render.render().
The story part is drawn in 3D; intro/outro cards, captions and sound reuse the 2D renderer."""
import json, math, os, subprocess, sys, tempfile, time
import numpy as np

from . import render as R2, progress as checkpoints


def _bpy():
    try:
        import bpy  # noqa
    except ImportError:
        print('installing Blender (bpy)…', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'bpy'], check=True)
    import bpy
    return bpy


F3 = 15                 # 3D frames per second (video stays 30 fps; in-between frames are blended)
# (render width, 3D fps, samples) from best to fastest; the renderer measures the machine and steps down to fit the time budget
LADDER = {'max': [(1080, 15, 8), (900, 15, 6), (720, 12, 5), (540, 12, 4), (432, 10, 3), (360, 8, 3)],
          'high': [(720, 15, 6), (720, 12, 5), (540, 12, 4), (432, 10, 3), (360, 8, 3)],
          'fast': [(540, 12, 4), (432, 10, 3), (360, 8, 3), (300, 8, 2)]}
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


# expression -> eye opening, eye width, brow angle (inner ends: + up / - down), brow height, mouth, head tilt (+ looks down)
FACE = {'normal': dict(eye=1.0, brow=0.0, mouth='flat', tilt=0.0),
        'happy': dict(eye=0.45, brow=0.12, browz=0.012, mouth='smile', tilt=-0.08),
        'sparkle': dict(eye=1.15, eyew=1.1, brow=0.15, browz=0.02, mouth='smile', tilt=-0.1),
        'love': dict(eye=0.55, brow=0.2, browz=0.01, mouth='smile', tilt=0.06, roll=0.08),
        'sad': dict(eye=0.7, brow=0.35, browz=0.01, mouth='frown', tilt=0.22),
        'hurt': dict(eye=0.35, brow=0.4, mouth='frown', tilt=0.15, roll=0.1),
        'angry': dict(eye=0.6, eyew=1.05, brow=-0.45, browz=-0.012, mouth='frown', tilt=0.08),
        'scared': dict(eye=1.35, eyew=1.15, brow=0.4, browz=0.03, mouth='o', tilt=-0.05, roll=0.05),
        'surprised': dict(eye=1.45, eyew=1.2, brow=0.05, browz=0.045, mouth='o', tilt=-0.15),
        'sleepy': dict(eye=0.18, brow=0.1, mouth='flat', tilt=0.18),
        'dizzy': dict(eye=0.8, brow=0.3, mouth='o', tilt=0.05, roll=0.2)}
EXPR_ARMS = {'angry': 'angry', 'scared': 'cheeks', 'surprised': 'raise', 'sad': 'lap', 'happy': 'talk', 'love': 'hold', 'hurt': 'hold'}


class World:
    def __init__(self, S):
        self.S = S  # the scene3d module

    # ---------------------------------------------------------- environments
    def build(self, sc, style, era='modern'):
        S = self.S; bpy = S.bpy; C = S.C
        S.reset(); S.INK = None
        self.actors = {}; self.props = []
        bg = sc.get('bg', 'room'); night = bool(sc.get('night'))
        pal = (style or {}).get('palette', {})
        self.interior = bg in ('room', 'palace')
        world = (style or {}).get('world')
        if self.interior:
            self._interior(bg, night, pal)
        elif world == 'city' and era != 'old' and bg in ('street', 'market', 'house'):
            self._city(bg, night, (style or {}).get('sky', 'sunset'))   # modern streets only for modern stories in town
        else:
            sky = 'night' if night else {'night': 'night'}.get((style or {}).get('sky'), 'sunset' if (style or {}).get('sky') != 'day' else 'day')
            S.desert(sky)
            if bg in ('street', 'market', 'house'): self._town(bg)
            if bg == 'garden': self._garden()
            if bg == 'sea': self._sea()
            if bg == 'desert': self._desert_props()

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
            gold = S.gold()
            for x in (-3.8, -1.6, 1.6, 3.8):
                S.add('cylinder', (x, 4.3, 2.3), (0.28, 0.28, 2.3), m=S.mat('pillar', _hex('#F1E6CF')), vertices=12, ink=0.02)
                S.add('cube', (x, 4.3, 4.55), (0.4, 0.4, 0.12), m=gold, ink=0.02)
            S.add('cube', (0, 4.9, 4.2), (5, 0.06, 0.12), m=gold, ink=0)
        # majlis furniture and details
        cushion = S.mat('cushion', _hex(pal.get('chair'), '#7A2E2E')); back = S.mat('cushion_back', _hex('#5E2222'))
        for x0, x1, y in ((-4.6, 4.6, 4.55),):
            S.add('cube', (0, y - 0.25, 0.22), ((x1 - x0) / 2, 0.45, 0.22), m=cushion, ink=0.015)
            S.add('cube', (0, y + 0.12, 0.62), ((x1 - x0) / 2, 0.12, 0.22), m=back, ink=0.015)
        for sd in (-1, 1):
            S.add('cube', (sd * 4.7, 1.5, 0.22), (0.45, 2.6, 0.22), m=cushion, ink=0.015)
            S.add('cube', (sd * 5.05, 1.5, 0.62), (0.12, 2.6, 0.22), m=back, ink=0.015)
        S.add('cube', (0, 1.2, 0.015), (2.8, 1.6, 0.012), m=S.brick_mat('carpet', _hex('#8E2F2F'), _hex('#6B1F2A'), _hex('#C9A25B'), 6), ink=0)
        S.add('cylinder', (-3.6, 3.7, 0.18), (0.55, 0.55, 0.18), m=S.mat('tray', _hex('#B8923F'), rough=0.3), vertices=24, ink=0.01)
        dl = S.mat('dallah', _hex('#C9A44C'), rough=0.25)
        S.add('cone', (-3.6, 3.7, 0.58), (0.13, 0.13, 0.22), m=dl, vertices=16, ink=0.01)
        S.add('uv_sphere', (-3.6, 3.7, 0.83), (0.07, 0.07, 0.07), m=dl, segments=10, ring_count=6, ink=0.01)
        for k in range(3): S.add('cylinder', (-3.3 + k * 0.12, 3.45, 0.41), (0.035, 0.035, 0.04), m=S.mat('cup', _hex('#F2EEE6')), vertices=10, ink=0.005)
        curtain = S.mat('curtain', _hex('#C9B27A'))
        for x in (-2.6, 2.6):
            for sd in (-1, 1):
                c = S.add('cube', (x + sd * 0.95, 4.8, 2.4), (0.22, 0.08, 1.25), m=curtain, ink=0)
                w = c.modifiers.new('wave', 'WAVE'); w.height = 0.04; w.width = 0.2; w.use_x = True; w.use_y = False
        glow = S.mat('chandelier', (1.0, 0.85, 0.6), emit=6)
        for k in range(6):
            a = k / 6 * math.tau; S.add('uv_sphere', (math.cos(a) * 0.45, 1.5 + math.sin(a) * 0.45, 4.1), (0.09, 0.09, 0.12), m=glow, segments=8, ring_count=6, ink=0)
        S.add('torus', (0, 1.5, 4.15), (0.5, 0.5, 0.5), m=S.gold(), major_radius=1, minor_radius=0.05, ink=0)
        S.add('cube', (0, 4.92, 3.0), (0.9, 0.03, 0.55), m=S.mat('frame_gold', _hex('#B8923F'), rough=0.3), ink=0)
        S.add('cube', (0, 4.89, 3.0), (0.8, 0.02, 0.46), m=S.noise_mat('painting', _hex('#c98f5a'), _hex('#4f6f8f'), 3, 0.9), ink=0)
        S.add('cylinder', (4.3, 4.3, 0.3), (0.25, 0.25, 0.3), m=S.mat('pot', _hex('#8a5a35')), vertices=12, ink=0.01)
        for k in range(5): S.add('cube', (4.3, 4.3, 0.9 + k * 0.05), (0.5, 0.06, 0.02), rot=(0.3, 0, k * 0.63), m=S.mat('leaf', _hex('#5b8a3a')), ink=0)
        world = bpy.data.worlds.new('w'); C.scene.world = world; world.use_nodes = True
        world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.04, 0.04, 1)
        warm = (1.0, 0.75, 0.48)
        for loc, e in (((0, 1.5, 3.6), 650 if not night else 380), ((-3, -2, 3), 250), ((3, -2, 3), 180)):
            bpy.ops.object.light_add(type='POINT', location=loc); L = C.active_object; L.data.energy = e; L.data.color = warm
            L.data.shadow_soft_size = 1.2
        if not night:
            bpy.ops.object.light_add(type='SUN', rotation=(math.radians(60), 0, math.radians(160)))
            C.active_object.data.energy = 1.5; C.active_object.data.color = (1, 0.85, 0.65)

    # ---------------------------------------------------------- realistic city street
    def _city(self, bg, night, sky):
        import random
        S = self.S; bpy = S.bpy; C = S.C; random.seed(11)
        night = night or sky == 'night'
        kind = 'night' if night else sky
        elev = S.phys_sky(kind, 200)
        asphalt = S.noise_mat('asphalt', S.hex2('#2b2c2f'), S.hex2('#4a4b4f'), 40, 0.75)
        walk = S.brick_mat('pavers', S.hex2('#BDB6A8'), S.hex2('#A8A194'), S.hex2('#7d776d'), 3.0)
        curb = S.mat('curb', S.hex2('#d8d3c8')); line = S.mat('lane', S.hex2('#EDE7D6'))
        S.add('plane', (0, 30, 0), (3.6, 40, 1), m=asphalt, ink=0)
        for sd in (-1, 1):
            S.add('cube', (sd * 5.0, 30, 0.08), (1.4, 40, 0.08), m=walk, ink=0)
            S.add('cube', (sd * 3.62, 30, 0.09), (0.08, 40, 0.09), m=curb, ink=0)
        dash = S.add('cube', (0, -4, 0.005), (0.07, 1.2, 0.005), m=line, ink=0)
        ar = dash.modifiers.new('a', 'ARRAY'); ar.count = 22; ar.relative_offset_displace = (0, 2.6, 0)
        S.add('plane', (0, 60, -0.01), (80, 60, 1), m=S.mat('lot', S.hex2('#9c8d76')), ink=0)
        facades = ['#E9DFC9', '#D9C3A0', '#F2EDE3', '#C9A27A', '#B9B3A8', '#E3CDB0', '#A7B4B8']
        signs = ['#C8232C', '#1F6F66', '#E0A526', '#2C5AA0', '#7A2F8E', '#D45D1E']
        win_on = S.glass_mat('win_on', S.hex2('#FFC98A'), emit=3.0); win = S.glass_mat('win', S.hex2('#3b4d5e'))
        frame_m = S.mat('frame', S.hex2('#5b534a'))
        for sd in (-1, 1):
            y = -6.0
            while y < 64:
                w = random.uniform(5.5, 8.5); floors = random.choice([2, 3, 3, 4, 5, 6]); h = floors * 3.2 + 0.6
                depth = 7.0; x = sd * (6.4 + depth / 2)
                fm = S.mat('facade' + str(random.randrange(len(facades))), S.hex2(random.choice(facades)), rough=0.9)
                S.add('cube', (x, y + w / 2, h / 2), (depth / 2, w / 2 - 0.08, h / 2), m=fm, ink=0)
                S.add('cube', (x, y + w / 2, h + 0.15), (depth / 2 + 0.1, w / 2, 0.15), m=frame_m, ink=0)   # parapet
                fx = sd * 6.38; bays = max(2, int(w / 1.8))
                wm = win_on if (night and random.random() < 0.7) else win
                wo = S.add('cube', (fx, y + 0.9, 4.3), (0.04, 0.45, 0.65), m=wm, ink=0)
                a1 = wo.modifiers.new('bays', 'ARRAY'); a1.count = bays; a1.use_relative_offset = False; a1.use_constant_offset = True; a1.constant_offset_displace = (0, (w - 1.4) / max(bays - 1, 1), 0)
                a2 = wo.modifiers.new('floors', 'ARRAY'); a2.count = floors - 1; a2.use_relative_offset = False; a2.use_constant_offset = True; a2.constant_offset_displace = (0, 0, 3.2)
                if floors > 1:
                    ac = S.add('cube', (fx - sd * 0.0 + sd * -0.25, y + w - 1.0, 3.6), (0.25, 0.35, 0.25), m=S.mat('ac', S.hex2('#d9d9d6')), ink=0)
                    a3 = ac.modifiers.new('f', 'ARRAY'); a3.count = floors - 1; a3.use_relative_offset = False; a3.use_constant_offset = True; a3.constant_offset_displace = (0, 0, 3.2)
                sc_m = S.mat('sign' + str(random.randrange(len(signs))), S.hex2(random.choice(signs)), emit=2.5 if night else 0.0)
                S.add('cube', (fx - sd * 0.06, y + w / 2, 2.75), (0.06, w / 2 - 0.4, 0.38), m=sc_m, ink=0)
                S.add('cube', (fx - sd * 0.02, y + w / 2, 1.2), (0.03, w / 2 - 0.6, 1.1), m=S.glass_mat('shopglass', S.hex2('#6f8a96'), emit=0.8 if night else 0), ink=0)
                S.add('cube', (fx - sd * 0.7, y + w / 2, 2.35), (0.7, w / 2 - 0.5, 0.04), rot=(0, sd * 0.22, 0), m=S.mat('awning' + str(random.randrange(3)), S.hex2(random.choice(['#8e2f2f', '#2f5f8e', '#3d6b3a']))), ink=0)
                y += w
        # skyline towers far away
        for k in range(9):
            x = random.uniform(-40, 40); hgt = random.uniform(30, 90); y = random.uniform(95, 130)
            S.add('cylinder' if k % 3 == 0 else 'cube', (x, y, hgt / 2), (random.uniform(3, 6), random.uniform(3, 6), hgt / 2),
                  m=S.glass_mat('tower' + str(k % 3), S.hex2(['#7f93a3', '#a39f95', '#5f7383'][k % 3]), emit=0.6 if night else 0), ink=0, **({'vertices': 10} if k % 3 == 0 else {}))
        # street lamps, palms, parked cars
        pole = S.mat('pole', S.hex2('#3a3d40'), rough=0.4); bulb = S.mat('bulb', (1.0, 0.82, 0.55), emit=12 if night else 0.5)
        for sd in (-1, 1):
            for k, y in enumerate(range(-2, 60, 11)):
                S.add('cylinder', (sd * 4.0, y, 2.6), (0.07, 0.07, 2.6), m=pole, vertices=8, ink=0)
                S.add('cube', (sd * 3.55, y, 5.15), (0.45, 0.05, 0.05), m=pole, ink=0)
                S.add('cube', (sd * 3.15, y, 5.05), (0.18, 0.1, 0.05), m=bulb, ink=0)
                if night and k < 3:
                    bpy.ops.object.light_add(type='POINT', location=(sd * 3.15, y, 4.8)); L = C.active_object; L.data.energy = 900; L.data.color = (1, 0.78, 0.5); L.data.shadow_soft_size = 0.4
            for y in range(4, 60, 13):
                S.palm((sd * 5.2, y), 4.2)
        colors = ['#B3261E', '#F2F2F0', '#1C1C1E', '#2F5D8C', '#9AA0A6', '#C9A66B', '#E7E3DA']
        for k, y in enumerate([3.5, 10, 18.5, 26, 37]):
            sd = -1 if k % 2 == 0 else 1
            self.car((sd * 3.0, y + random.uniform(-1, 1), 0), random.choice(colors), 0 if sd < 0 else math.pi)
        for k in range(4):   # people far down the street
            sd = random.choice((-1, 1)); y = random.uniform(9, 26)
            self.person(f'ped{k}', {'type': random.choice(['man', 'man', 'woman']), 'head': random.choice(['ghutra', 'shmagh'])}, sd * random.uniform(4.6, 5.6), y, 1.0)
            self.actors.pop(f'ped{k}', None)
        # light: sun from the sky's direction (golden backlight at sunset), cool fill, gentle haze via sky
        if not night:
            bpy.ops.object.light_add(type='SUN', rotation=(math.radians(90 - max(elev, 8)), 0, math.radians(200)))
            sun = C.active_object; sun.data.energy = 3.0 if sky == 'sunset' else 2.2
            sun.data.color = (1.0, 0.72, 0.48) if sky == 'sunset' else (1, 0.96, 0.9); sun.data.angle = math.radians(2)
        bpy.ops.object.light_add(type='SUN', rotation=(math.radians(50), 0, math.radians(20)))
        f = C.active_object; f.data.energy = 0.9 if not night else 0.25; f.data.color = (0.75, 0.82, 1.0); f.data.use_shadow = False

    def car(self, loc, color, yaw):
        S = self.S
        r = S.empty('car', loc); r.rotation_euler[2] = yaw
        paint = S.glass_mat('paint' + color, S.hex2(color)); paint.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.25
        glass = S.glass_mat('carglass', S.hex2('#1d2833')); tyre = S.mat('tyre', S.hex2('#151515')); rim = S.mat('rim', S.hex2('#b8bcc0'), rough=0.3)
        body = S.add('cube', (0, 0, 0.62), (0.88, 2.15, 0.32), m=paint, parent=r, ink=0)
        bv = body.modifiers.new('b', 'BEVEL'); bv.width = 0.12; bv.segments = 3
        cab = S.add('cube', (0, -0.15, 1.12), (0.8, 1.15, 0.27), m=glass, parent=r, ink=0)
        bv = cab.modifiers.new('b', 'BEVEL'); bv.width = 0.16; bv.segments = 3
        S.add('cube', (0, -0.15, 1.4), (0.72, 0.95, 0.03), m=paint, parent=r, ink=0)
        for x in (-0.86, 0.86):
            for y in (-1.35, 1.35):
                S.add('cylinder', (x, y, 0.36), (0.36, 0.36, 0.13), rot=(0, math.pi / 2, 0), m=tyre, parent=r, vertices=16, ink=0)
                S.add('cylinder', (x * 1.02, y, 0.36), (0.2, 0.2, 0.135), rot=(0, math.pi / 2, 0), m=rim, parent=r, vertices=12, ink=0)
        lt = S.mat('headlight', (1, 0.95, 0.85), emit=4); tl = S.mat('taillight', S.hex2('#C0161B'), emit=2)
        for x in (-0.6, 0.6):
            S.add('cube', (x, -2.15, 0.72), (0.18, 0.03, 0.07), m=lt, parent=r, ink=0)
            S.add('cube', (x, 2.15, 0.72), (0.18, 0.03, 0.07), m=tl, parent=r, ink=0)
        return r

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

    def _grass(self, area=(-9, 9, -4, 14), density=9000, color='#5E9B3A', length=0.16, dry=False):
        """Real grass blades (hair particles) on a patch of ground."""
        S = self.S; bpy = S.bpy
        x0, x1, y0, y1 = area
        patch = S.add('plane', ((x0 + x1) / 2, (y0 + y1) / 2, 0.01), ((x1 - x0) / 2, (y1 - y0) / 2, 1), m=S.mat('soil', _hex('#6b5638' if not dry else '#C9A46A')), ink=0)
        S.noline(patch)
        ps = patch.modifiers.new('grass', 'PARTICLE_SYSTEM').particle_system.settings
        def put(k, v):
            try: setattr(ps, k, v)
            except Exception: pass
        put('type', 'HAIR'); put('count', density); put('hair_length', length); put('use_advanced_hair', True)
        put('child_type', 'INTERPOLATED'); put('child_nbr', 3); put('child_percent', 3); put('rendered_child_count', 6); put('child_length', 0.9)
        put('root_radius', 0.6 if not dry else 0.35); put('tip_radius', 0.0); put('radius_scale', 0.012)
        put('factor_random', 0.25); put('brownian_factor', 0.06)
        gm = S.mat('grassblade' + ('dry' if dry else ''), _hex(color), rough=0.55)
        try: gm.node_tree.nodes['Principled BSDF'].inputs['Subsurface Weight'].default_value = 0.15
        except Exception: pass
        patch.data.materials.append(gm); ps.material = len(patch.data.materials)

    def _garden(self):
        S = self.S
        g = S.bpy.data.materials.get('sand')
        if g: g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*_hex('#5F8F3E'), 1)
        self._grass((-10, 10, -6, 16), 14000, '#4E8F2E', 0.2)
        for p in [(-4.5, 6), (-2.5, 9), (3.5, 7), (5.5, 10), (-6.5, 12), (7, 14)]: S.palm(p, 3.6)
        for k in range(12):
            S.add('uv_sphere', (-7 + k * 1.3, 4.5 + (k % 3), 0.45), (0.6, 0.5, 0.45), m=S.mat('bush', _hex('#3F7A2E')), segments=10, ring_count=8, ink=0.02, smooth=True)
        for k in range(18):   # flowers
            col = ['#E8C547', '#E15A5A', '#F2F2F2', '#B573D9'][k % 4]
            S.add('uv_sphere', (-5 + (k * 0.61) % 10, 1 + (k * 1.7) % 6, 0.22), (0.06, 0.06, 0.06), m=S.mat('flower' + col, _hex(col)), segments=8, ring_count=6, ink=0)

    def _sea(self):
        S = self.S; bpy = S.bpy
        water = bpy.data.materials.new('seawater'); water.use_nodes = True; nt = water.node_tree; b = nt.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (*_hex('#1F6E8C'), 1); b.inputs['Roughness'].default_value = 0.06
        try:
            b.inputs['Transmission Weight'].default_value = 0.0; b.inputs['Specular IOR Level'].default_value = 0.8
        except Exception: pass
        wv = nt.nodes.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 0.6; wv.inputs['Distortion'].default_value = 6
        bm = nt.nodes.new('ShaderNodeBump'); bm.inputs['Strength'].default_value = 0.25
        nt.links.new(wv.outputs['Fac'], bm.inputs['Height']); nt.links.new(bm.outputs['Normal'], b.inputs['Normal'])
        sea = S.add('plane', (0, 34, 0.03), (80, 30, 1), m=water, ink=0); S.noline(sea)
        S.add('cube', (0, 4.2, 0.035), (60, 0.12, 0.01), m=S.mat('foam', (0.95, 0.97, 0.98), emit=0.3), ink=0)
        for p in [(-6, 1.5), (6.5, 2.5)]: S.palm(p, 4.2)

    def _desert_props(self):
        S = self.S
        S.palm((-5, 9)); S.acacia((5.5, 11)); S.tent((7, 16), 0.4)

    # ---------------------------------------------------------- characters
    SKIN = {'light': '#F1C9A5', 'tan': '#D9A066', 'brown': '#A8693F', 'dark': '#6B4226'}

    def person(self, aid, spec, X, Y, scale):
        """A character with a real face (eyes, brows, nose, mouth) dressed by its spec: thobe/galabiya, shirt+trousers,
        abaya/dress; ghutra, shmagh, turban, cap, hair, scarf; beard, mustache, glasses, mask, crown, bandage."""
        S = self.S
        typ = spec.get('type', 'man'); head = spec.get('head', 'ghutra'); ex = set(spec.get('extras') or [])
        if typ == 'light':   # prophets, messengers, angels: never a body or a face, only a person-sized light
            root = S.empty(aid, (X, Y, 0)); root.scale = (scale, scale, scale)
            core = S.mat('holy_core', (1.0, 0.95, 0.82), emit=7)
            body = S.add('uv_sphere', (0, 0, 0.98), (0.36, 0.3, 0.98), m=core, parent=root, segments=32, ring_count=20, smooth=True, ink=0)
            S.noline(body)
            S.bpy.ops.object.light_add(type='POINT', location=(X, Y - 0.4, 1.1)); L = S.C.active_object
            L.data.energy = 300; L.data.color = (1.0, 0.92, 0.75); L.data.shadow_soft_size = 1.0; L.parent = root; L.location = (0, -0.4, 1.1)
            self.actors[aid] = {'root': root, 'arms': [S.empty(f'{aid}_a{i}', (0, 0, 0), parent=root) for i in (0, 1)], 'scale': scale,
                                'eyes': [], 'mouth': S.empty(f'{aid}_m', (0, 0, 0), parent=root), 'light': True}
            return root
        female = typ in ('woman', 'old_woman', 'girl'); old = typ in ('old_man', 'old_woman'); kid = typ in ('boy', 'girl')
        s = scale * (0.72 if kid else 1.0)
        skin = S.mat('skin_' + str(spec.get('skin', 'tan')), _hex(self.SKIN.get(spec.get('skin'), spec.get('skin') if str(spec.get('skin', '')).startswith('#') else '#D9A066')))
        top = spec.get('top') or ('#1d1a1c' if female else '#EEE9DF'); bottom = spec.get('bottom')
        root = S.empty(aid, (X, Y, 0)); root.scale = (s * (1.22 if typ == 'big_man' else 1), s, s)
        top_m = S.mat('cloth_' + top, tuple(c * 0.82 for c in _hex(top)))
        shoe = S.mat('shoe', _hex('#2a2320'))
        if bottom and not female:   # shirt + trousers
            pants = S.mat('pants_' + bottom, _hex(bottom))
            S.add('cylinder', (0, 0, 0.93), (0.27, 0.2, 0.33), m=top_m, parent=root, vertices=12)
            S.add('cylinder', (0, 0, 0.62), (0.255, 0.19, 0.05), m=S.mat('belt', _hex('#2b2420')), parent=root, vertices=12, ink=0)
            for sx in (-0.11, 0.11):
                S.add('cylinder', (sx, 0, 0.32), (0.1, 0.1, 0.32), m=pants, parent=root, vertices=10)
                S.add('cube', (sx, -0.05, 0.04), (0.08, 0.14, 0.04), m=shoe, parent=root, ink=0.015)
        else:                       # thobe / galabiya / abaya / long dress
            body = S.add('cylinder', (0, 0, 0.62), (0.26, 0.2, 0.62), m=top_m, parent=root, vertices=14)
            for v in body.data.vertices:
                if v.co.z < 0: v.co.x *= 1.15 if not female else 1.3; v.co.y *= 1.15
            if not female and not head in ('turban', 'none') and spec.get('pattern') != 'stripes':
                S.add('cylinder', (0, -0.2, 1.05), (0.012, 0.012, 0.16), m=S.mat('button', _hex('#cfc8b8')), parent=root, vertices=6, ink=0)
            for sx in (-0.1, 0.1):
                S.add('cube', (sx, -0.04, 0.03), (0.07, 0.11, 0.03), m=shoe, parent=root, ink=0.015)
        if spec.get('pattern') == 'stripes':
            for k in range(4):
                S.add('cylinder', (0, 0, 0.75 + k * 0.12), (0.275, 0.205, 0.015), m=S.mat('stripe', _hex('#2b2b36')), parent=root, vertices=12, ink=0)
        # head and face (face looks toward -y)
        S.add('cylinder', (0, -0.02, 1.25), (0.09, 0.09, 0.06), m=skin, parent=root, vertices=10, ink=0)
        S.add('uv_sphere', (0, -0.04, 1.5), (0.24, 0.23, 0.29), m=skin, parent=root, segments=18, ring_count=12, smooth=True)
        white = S.mat('eyewhite', (0.95, 0.95, 0.93), rough=0.3); pupil = S.mat('pupil', (0.02, 0.02, 0.025), rough=0.2)
        brow_c = '#cfcac2' if old else (spec.get('head_color') if head == 'hair' and spec.get('head_color') else '#2a2019')
        eyes = []
        for sx in (-0.085, 0.085):
            e = S.empty(f'{aid}_eye{sx}', (sx, -0.245, 1.56), parent=root)
            S.add('uv_sphere', (0, 0, 0), (0.05, 0.03, 0.058), m=white, parent=e, segments=12, ring_count=8, smooth=True, ink=0)
            S.add('uv_sphere', (0, -0.022, -0.004), (0.026, 0.015, 0.03), m=pupil, parent=e, segments=10, ring_count=6, smooth=True, ink=0)
            b = S.add('cube', (sx, -0.255, 1.645), (0.055, 0.012, 0.012), rot=(0, (-0.08 if sx < 0 else 0.08), 0), m=S.mat('brow_' + brow_c, _hex(brow_c)), parent=root, ink=0)
            b.name = f'{aid}_brow{0 if sx < 0 else 1}'
            eyes.append(e)
        nose = S.add('uv_sphere', (0, -0.285, 1.49), (0.035, 0.035, 0.05), m=skin, parent=root, segments=10, ring_count=6, smooth=True, ink=0)
        mouth = S.empty(f'{aid}_mouth', (0, -0.262, 1.4), parent=root)
        S.add('uv_sphere', (0, 0, 0), (0.06, 0.02, 0.02), m=S.mat('mouth', _hex('#5a1f1f'), rough=0.6), parent=mouth, segments=12, ring_count=6, ink=0)
        # smile / frown: a curved line that flips; tears, blush and sweat appear with feelings
        arc = S.empty(f'{aid}_arc', (0, -0.262, 1.41), parent=root)
        smile = S.add('torus', (0, 0, 0), (0.058, 0.03, 0.04), rot=(math.pi / 2, 0, 0), m=S.mat('mouth', _hex('#5a1f1f'), rough=0.6), parent=arc,
                      major_radius=1, minor_radius=0.16, major_segments=24, minor_segments=6, ink=0)
        import bmesh   # keep only the lower half of the ring -> a smile curve (flipped = frown)
        bm = bmesh.new(); bm.from_mesh(smile.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y > 0.15], context='VERTS'); bm.to_mesh(smile.data); bm.free()
        brows = [S.bpy.data.objects[f'{aid}_brow0'], S.bpy.data.objects[f'{aid}_brow1']]
        tears = []
        for sx in (-0.085, 0.085):
            tears.append(S.add('uv_sphere', (sx, -0.255, 1.49), (0.016, 0.012, 0.026), m=S.mat('tear', (0.55, 0.8, 1.0), emit=0.6), parent=root, segments=8, ring_count=6, ink=0))
        blush = [S.add('uv_sphere', (sx, -0.23, 1.47), (0.05, 0.012, 0.028), m=S.mat('blush', _hex('#F08A8A')), parent=root, segments=10, ring_count=6, ink=0) for sx in (-0.15, 0.15)]
        sweat = S.add('uv_sphere', (0.17, -0.2, 1.68), (0.02, 0.014, 0.03), m=S.mat('sweat', (0.65, 0.85, 1.0), emit=0.4), parent=root, segments=8, ring_count=6, ink=0)
        hc = spec.get('head_color') or '#ffffff'
        if female or head == 'scarf':
            col = hc if (spec.get('head_color') and head == 'scarf') else ('#151314' if not kid else hc)
            self._drape(S.mat('hijab_' + col, _hex(col)), root)
        elif head == 'turban':
            tm = S.mat('turban_' + hc, _hex(hc))
            S.add('torus', (0, 0, 1.74), (0.27, 0.26, 0.9), m=tm, parent=root, major_radius=1, minor_radius=0.16, ink=0.015)
            S.add('uv_sphere', (0, 0, 1.78), (0.24, 0.23, 0.16), m=tm, parent=root, segments=12, ring_count=6)
        elif head in ('beanie', 'cap'):
            cm = S.mat('cap_' + hc, _hex(hc))
            S.add('uv_sphere', (0, 0, 1.66), (0.255, 0.245, 0.19), m=cm, parent=root, segments=14, ring_count=7)
            if head == 'cap': S.add('cube', (0, -0.27, 1.68), (0.17, 0.1, 0.015), rot=(0.2, 0, 0), m=cm, parent=root, ink=0.01)
        elif head == 'hair':
            hm = S.mat('hair_' + ('#bdb8b0' if old else hc), _hex('#bdb8b0' if old else (hc if hc != '#ffffff' else '#20202a')))
            S.add('uv_sphere', (0, 0.03, 1.6), (0.255, 0.245, 0.24), m=hm, parent=root, segments=14, ring_count=8)
        elif head == 'none':
            if old: S.add('torus', (0, 0.02, 1.5), (0.24, 0.24, 0.5), m=S.mat('greyhair', _hex('#d8d4cc')), parent=root, major_radius=1, minor_radius=0.06, ink=0)
        else:   # ghutra / shmagh with agal
            cloth = S.checker_mat('shmagh', _hex('#C8232C'), _hex('#F5F1EA')) if (head == 'shmagh' or _reddish(hc)) else S.mat('ghutra', tuple(c * 0.86 for c in _hex('#F7F4EE')))
            self._drape(cloth, root)
            S.add('torus', (0, 0.03, 1.9), (0.31, 0.29, 0.6), m=S.mat('agal', _hex('#151515')), parent=root, major_radius=1, minor_radius=0.09, ink=0)
        if 'beard' in ex or (old and not female):
            bc = '#d8d4cc' if old else '#241a14'
            S.add('uv_sphere', (0, -0.15, 1.33), (0.2, 0.14, 0.15), m=S.mat('beard_' + bc, _hex(bc)), parent=root, segments=12, ring_count=8)
        if 'mustache' in ex or 'beard' in ex or (old and not female):
            S.add('cube', (0, -0.275, 1.445), (0.07, 0.02, 0.017), m=S.mat('stache', _hex('#d8d4cc' if old else '#241a14')), parent=root, ink=0)
        if 'glasses' in ex:
            gm = S.mat('glassframe', _hex('#111111'))
            for sx in (-0.085, 0.085): S.add('torus', (sx, -0.3, 1.56), (0.065, 0.065, 0.065), rot=(math.pi / 2, 0, 0), m=gm, parent=root, major_radius=1, minor_radius=0.12, ink=0)
        if 'mask' in ex:
            S.add('cube', (0, -0.255, 1.56), (0.22, 0.03, 0.06), m=S.mat('mask', _hex('#151515')), parent=root, ink=0)
        if 'bandage' in ex:
            S.add('cube', (0.12, -0.24, 1.66), (0.09, 0.02, 0.03), rot=(0, 0.5, 0), m=S.mat('bandage', _hex('#f2efe6')), parent=root, ink=0)
        if 'crown' in ex:
            S.add('cylinder', (0, 0.0, 1.98 if head in ('ghutra', 'shmagh') else 1.82), (0.2, 0.2, 0.1), m=S.gold(), parent=root, vertices=8, ink=0.015)
        arm_m = top_m; arms = []
        for side in (-1, 1):
            piv = S.empty(f'{aid}_sh{side}', (0.3 * side, 0, 1.12), parent=root)
            S.add('cylinder', (0, 0, -0.27), (0.07, 0.07, 0.27), m=arm_m, parent=piv, vertices=8, ink=0.015)
            S.add('uv_sphere', (0, 0, -0.58), (0.075, 0.075, 0.075), m=skin, parent=piv, segments=8, ring_count=6, ink=0.01)
            arms.append(piv)
        if old:
            S.add('cylinder', (0.42, -0.1, 0.55), (0.025, 0.025, 0.55), m=S.mat('cane', _hex('#6b4a2c')), parent=root, vertices=6, ink=0.01)
        # head pivot: everything above the neck turns and tilts together (for nodding, sad head down, surprise)
        hp = S.empty(f'{aid}_head', (0, -0.02, 1.27), parent=root)
        for o in list(root.children):
            if o is hp or o.name.startswith(f'{aid}_sh'): continue
            if o.location.z > 1.24:
                loc = o.location.copy(); o.parent = hp; o.location = loc - hp.location
        self.actors[aid] = {'root': root, 'arms': arms, 'scale': s, 'eyes': eyes, 'mouth': mouth, 'arc': arc, 'brows': brows,
                            'tears': tears, 'blush': blush, 'sweat': sweat, 'head': hp}
        for o in tears + blush + [sweat, arc]: o.hide_render = True
        for o in tears + blush + brows + [sweat, smile, nose] + [c for e in eyes for c in e.children] + list(mouth.children):
            S.noline(o)   # no ink lines on small face details: cleaner, more readable faces
        return root

    def _drape(self, cloth, root):
        S = self.S
        g = S.add('cylinder', (0, 0.03, 1.45), (0.33, 0.31, 0.42), m=cloth, parent=root, vertices=16, smooth=True)
        for v in g.data.vertices:
            if v.co.z < 0: v.co.x *= 1.25; v.co.y *= 1.15
            if v.co.y < -0.3: v.co.y = -0.3 if v.co.z > 0.3 else 0.05
        S.add('uv_sphere', (0, 0.03, 1.86), (0.33, 0.31, 0.12), m=cloth, parent=root, segments=16, ring_count=8, smooth=True)

    def beast(self, kind, loc):
        """Low-poly goat, cow, horse, dog or cat."""
        S = self.S; col = {'goat': '#8a6a4a', 'cow': '#F2EFE8', 'horse': '#8B5A2B', 'dog': '#A0703A', 'cat': '#9A9A9A'}[kind]
        size = {'goat': 0.8, 'cow': 1.25, 'horse': 1.35, 'dog': 0.55, 'cat': 0.4}[kind]
        r = S.empty(kind, loc); r.rotation_euler[2] = math.radians(-25); r.scale = (size, size, size)
        fur = S.mat('fur_' + kind, _hex(col)); dark = S.mat('hoof', _hex('#3b2a20'))
        S.add('cube', (0, 0, 0.75), (0.55, 0.25, 0.25), m=fur, parent=r)
        S.add('cube', (0.62, 0, 1.05 if kind == 'horse' else 0.95), (0.18, 0.14, 0.16), m=fur, parent=r)
        if kind == 'horse': S.add('cube', (0.45, 0, 0.98), (0.1, 0.1, 0.3), rot=(0, -0.6, 0), m=fur, parent=r)
        for x in (-0.4, 0.4):
            for y in (-0.15, 0.15):
                S.add('cube', (x, y, 0.27), (0.06, 0.06, 0.27), m=fur, parent=r); S.add('cube', (x, y, 0.03), (0.07, 0.07, 0.03), m=dark, parent=r, ink=0.01)
        if kind == 'cow':
            for sx, sy in ((-0.2, 0.26), (0.15, -0.26), (-0.35, -0.26)): S.add('cube', (sx, sy, 0.82), (0.12, 0.01, 0.1), m=S.mat('spot', _hex('#2a2626')), parent=r, ink=0)
        if kind in ('goat', 'cow'):
            for y in (-0.08, 0.08): S.add('cone', (0.62, y, 1.17), (0.03, 0.03, 0.12), m=S.mat('horn', _hex('#d8c8a8')), parent=r, vertices=6, ink=0.008)
        if kind in ('dog', 'cat'):
            for y in (-0.08, 0.08): S.add('cone', (0.66, y, 1.15), (0.05, 0.03, 0.08), m=fur, parent=r, vertices=4, ink=0.008)
        for y in (-0.07, 0.07): S.add('uv_sphere', (0.79, y, 1.0 if kind != 'horse' else 1.1), (0.025, 0.02, 0.025), m=S.mat('pupil', (0.02, 0.02, 0.025)), parent=r, segments=8, ring_count=6, ink=0)
        return r

    def prop(self, p, X, Y):
        S = self.S; t = p.get('type')
        if t == 'camel': return S.camel('camel', (X, Y + 1.5, 0), math.radians(20))
        if t == 'sheep': return S.sheep('sheep', (X, Y + 0.8, 0), math.radians(-30))
        if t == 'flock':
            r = S.empty('flock', (X, Y + 1.2, 0))
            for k, (dx, dy) in enumerate(((-1.2, 0.4), (-0.3, 1.1), (0.6, 0.2), (1.4, 0.9), (0.2, 1.9), (-1.0, 1.8))):
                S.sheep(f'fl{k}', (X + dx, Y + 1.2 + dy, 0), math.radians(-40 + k * 37))
            return r
        if t in ('goat', 'cow', 'horse', 'dog', 'cat'):
            return self.beast(t, (X, Y + 0.9, 0))
        if t == 'heart':
            r = S.empty('heart', (X, Y, 1.9)); hm = S.mat('heartglow', _hex('#E23B4E'), emit=1.5)
            for sx in (-0.13, 0.13): S.add('uv_sphere', (sx, 0, 0.1), (0.17, 0.12, 0.17), m=hm, parent=r, segments=16, ring_count=10, smooth=True, ink=0)
            S.add('cone', (0, 0, -0.1), (0.29, 0.12, 0.3), rot=(math.pi, 0, 0), m=hm, parent=r, vertices=24, ink=0)
            return r
        if t == 'palm': return S.palm((X, Y + 3))
        gold = S.gold(); wood = S.mat('wood', _hex('#8a5a35'))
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


def backgrounds(scenes, style, era, tmp, scale=1.25, samples=16):
    """Hybrid look: one rich 3D background per place (sky, light, real shadows, grass, sea, shiny gold),
    the 2D cartoon characters are drawn on top. Returns {id(scene): png path}."""
    bpy = _bpy()
    from . import scene3d as S
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    S.bpy = bpy; S.C = bpy.context
    W3 = World(S); cache = {}; out = {}; t_start = time.time()
    w, h = int(R2.W * scale) // 2 * 2, int(R2.H * scale) // 2 * 2
    for t0, t1, sc in scenes:
        bg = sc.get('bg', 'room'); key = (bg, bool(sc.get('night')))
        disk = (style or {}).get('_cache')
        name = 'bg_%s_%d_%s_%s_%s.png' % (bg, int(key[1]), era, (style or {}).get('world'), (style or {}).get('sky'))
        if key not in cache and disk and os.path.exists(os.path.join(disk, name)):
            cache[key] = os.path.join(disk, name); print(f'background {bg} reused', flush=True)
        if key not in cache:
            W3.build(sc, style, era)
            if bg == 'desert':
                for gx, gy in ((-3.5, 1.5), (2.8, 3.0), (-1.0, 6.5), (4.5, 7.5), (-5.5, 9.0)):   # a few tufts of desert grass, not a carpet
                    W3._grass((gx - 0.6, gx + 0.6, gy - 0.4, gy + 0.4), 160, '#B9A24E', 0.22, dry=True)
            floor = R2.D.FLOOR.get(bg, 1300) / R2.H
            cam = S.camera((0, -8.2, 1.7), (0, 2, 1.5), 30); cam.data.sensor_width = 24
            lo, hi = -4.0, 6.0   # tilt so the 3D ground line sits where the 2D characters stand
            for _ in range(24):
                mid = (lo + hi) / 2; S.aim(cam, (0, -8.2, 1.7), (0, 2, mid))
                bpy.context.view_layer.update()
                y = 1 - world_to_camera_view(bpy.context.scene, cam, Vector((0, 0, 0))).y
                if y > floor: hi = mid   # ground drawn too low -> look further down
                else: lo = mid
            S.setup_render(w, h, 'CYCLES', samples, line=0)
            S.C.scene.render.image_settings.file_format = 'PNG'
            path = os.path.join(tmp, f'bg_{bg}_{int(key[1])}.png'); S.C.scene.render.filepath = path
            bpy.ops.render.render(write_still=True); cache[key] = path
            if disk:
                import shutil
                try: shutil.copy(path, os.path.join(disk, name))
                except Exception: pass
            print(f'background {bg}{" night" if key[1] else ""} ready ({time.time() - t_start:.0f}s)', flush=True)
        out[id(sc)] = cache[key]
    return out


class Renderer3D(R2.Renderer):
    def prerender(self, tmp, samples=6, progress=None):
        import importlib
        bpy = _bpy()
        from . import scene3d as S
        S.bpy = bpy; S.C = bpy.context
        W3 = World(S); self._w3 = W3; self.frames = []
        story = sum(t1 - t0 for t0, t1, _ in self.scenes)
        q = (self.style or {}).get('q3d', 'high'); budget = float((self.style or {}).get('budget_min', 110)) * 60
        ladder = LADDER.get(q) or [(RW, F3, samples)]
        line = [0, 0.9, 1.4, 2.4][int(min(max(round(float((self.style or {}).get('line', 0 if (self.style or {}).get('world') == 'city' else 2))), 0), 3))]
        # measure this machine: one frame of the busiest scene at a mid setting
        busiest = max(range(len(self.scenes)), key=lambda i: len(self.scenes[i][2].get('actors') or []) + len(self.scenes[i][2].get('props') or []))
        W3.build(self.scenes[busiest][2], self.style, self.plan.get('era', 'modern'))
        S.camera((0.3, -7, 1.85), (0, 1, 1.2), 30)
        S.setup_render(432, 768, 'CYCLES', 3, line=line)
        S.C.scene.render.image_settings.file_format = 'JPEG'; S.C.scene.render.filepath = os.path.join(tmp, 'probe.jpg')
        bpy.ops.render.render(write_still=True)   # first render warms up (shader compile)
        t0p = time.time(); bpy.ops.render.render(write_still=True); probe = max(time.time() - t0p, 0.2)
        pick = ladder[-1]
        for (w, fps, sm) in ladder:
            est = probe * (w / 432) ** 2 * (0.35 + 0.65 * sm / 3) * story * fps
            if est <= budget: pick = (w, fps, sm); break
        RWq, F3q, SMq = pick
        cache = (self.style or {}).get('_cache')
        if cache:
            qf = os.path.join(cache, 'quality.json')
            try:
                prev = json.load(open(qf))
                if prev.get('q') == q: RWq, F3q, SMq = prev['w'], prev['fps'], prev['samples']; print('using this episode\'s earlier quality so finished scenes can be reused')
            except Exception: pass
            json.dump({'q': q, 'w': RWq, 'fps': F3q, 'samples': SMq}, open(qf, 'w'))
        self.f3 = F3q
        print(f'machine probe {probe:.2f}s/frame -> render {RWq}px, {F3q} fps, {SMq} samples, ~{probe * (RWq / 432) ** 2 * (0.35 + 0.65 * SMq / 3) * story * F3q / 60:.0f} min', flush=True)
        n_total = int(story * F3q) + 1; done = 0; t_start = time.time()
        cache = (self.style or {}).get('_cache'); used = set()
        elapsed_story = 0
        def timeline(seconds):
            checkpoints.phase('blender', round(1000 * seconds), round(1000 * story))
        timeline(0)
        for si, (t0, t1, sc) in enumerate(self.scenes):
            skey = self.scene_key(sc, t0, t1, RWq, F3q, SMq, line)
            if cache and self.from_cache(cache, skey, si, t0, t1, F3q, tmp):   # unchanged scene: reuse it, no drawing
                elapsed_story += t1 - t0
                timeline(elapsed_story)
                used.add(skey); done += int(math.ceil(max(t1 - t0, 0.05) * F3q)); print(f'scene {si + 1}/{len(self.scenes)} reused', flush=True); continue
            W3.build(sc, self.style, self.plan.get('era', 'modern'))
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
                if p.get('on') or p.get('type') in ('thought', 'speech', 'star', 'birds'): continue   # bubbles are drawn on top later
                X = (float(p.get('x', 0.5) or 0.5) - 0.5) * 5.0
                try: W3.prop(p, X, 0.6)
                except Exception as e: print('prop skipped', p.get('type'), e)
            cam = S.camera((0, -7, 1.8), (0, 1, 1.2), 30); cam.data.sensor_width = 24
            S.setup_render(RWq, RWq * 16 // 9, 'CYCLES', SMq, line=line)
            try: S.C.scene.render.use_persistent_data = True
            except Exception: pass
            S.C.scene.render.image_settings.file_format = 'JPEG'; S.C.scene.render.image_settings.quality = 92
            mode = sc.get('camera', 'wide'); focus = sc.get('focus')
            dur = max(t1 - t0, 0.05); nf = max(1, int(math.ceil(dur * F3q)))
            centre = (sum(v[1] for v in pos.values()) / len(pos)) if pos else 0.0
            for k in range(nf):
                t = t0 + k / F3q; u = k / max(nf - 1, 1)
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
                    if A.get('light'):
                        pulse = 1 + (0.08 * self.mouth(t + self.intro, True) if talking else 0.03 * math.sin(t * 2))
                        root.location = (X, Y, 0.03 * math.sin(t * 1.5)); sc0 = A['scale'] * pulse
                        root.scale = (sc0, sc0, sc0); root.rotation_euler = (0, 0, 0); continue
                    f = a.get('facing')
                    yaw = -50 if f == 'left' else 50 if f == 'right' else max(-35, min(35, (centre - X) * 18))
                    root.rotation_euler = (0, math.radians(3 * math.sin(t * 7)) if talking else 0, math.radians(yaw))
                    op = self.mouth(t + self.intro, talking) if talking else 0.0
                    st2 = self.actor_state(a, sc, u, dur, 0, t, 1300, W3.interior) or {}
                    expr = st2.get('expr') or a.get('expr') or 'normal'
                    self.act_face(A, expr, op, t, talking, key)
                    preset = st2.get('arms') or a.get('arms') or EXPR_ARMS.get(expr) or ('talk' if talking else 'rest')
                    ls, lf, rs, rf = ARMS.get(preset, ARMS['rest'])
                    if talking and preset in ('rest', 'talk'):
                        lf += 15 * math.sin(t * 5); rf += 20 * math.sin(t * 6 + 1)
                    for side, (sr, fw) in zip((-1, 1), ((ls, lf), (rs, rf))):
                        A['arms'][0 if side < 0 else 1].rotation_euler = (math.radians(fw), math.radians(-sr * side), 0)
                # camera: cinematic moves (eased dolly / crane / orbit / over-the-shoulder), depth of field, light handheld drift
                tgt_key = focus if focus in pos else (spk if spk in pos else None)
                live = {k2: W3.actors[k2]['root'].location.copy() for k2 in pos}
                self.cine(S, cam, mode, si, R2.ease(u), t, tgt_key, live)
                if any(e.get('type') in ('shake', 'fight') for e in sc.get('effects') or []):
                    cam.location.x += 0.05 * math.sin(t * 40); cam.location.z += 0.04 * math.cos(t * 37)
                path = os.path.join(tmp, f'f{si:03d}_{k:04d}.jpg')
                S.C.scene.render.filepath = path
                heads = {}
                if any(p.get('on') for p in sc.get('props') or []):   # where each head is on screen, for thought/speech bubbles
                    from bpy_extras.object_utils import world_to_camera_view
                    from mathutils import Vector
                    bpy.context.view_layer.update()
                    for key2 in pos:
                        if '#' in key2: continue
                        A2 = W3.actors[key2]; hw = A2['root'].matrix_world @ Vector((0, 0, 1.75 if not A2.get('light') else 1.9))
                        v = world_to_camera_view(bpy.context.scene, cam, hw)
                        heads[key2] = (v.x * R2.W, (1 - v.y) * R2.H)
                bpy.ops.render.render(write_still=True)
                self.frames.append((t, path, heads)); done += 1
                if k % 3 == 0 or k + 1 == nf:
                    timeline(elapsed_story + (t1 - t0) * (k + 1) / nf)
                if progress and done % 15 == 0: progress(done / n_total)
            elapsed_story += t1 - t0
            if cache:
                try: self.to_cache(cache, skey, si, tmp); used.add(skey)
                except Exception as e: print('scene cache skipped:', e)
            el = time.time() - t_start; per = el / max(done, 1); left = (story - t1) * F3q
            print(f'scene {si + 1}/{len(self.scenes)} done, {done} frames, {el:.0f}s ({per:.1f}s/frame)', flush=True)
            if left and el + per * left > budget * 1.15:   # running late: lighten the rest so the job always finishes
                F3q = max(6, int(F3q * 0.75)); SMq = max(2, SMq - 1); RWq = max(300, int(RWq * 0.85) // 2 * 2)
                print(f'running late -> rest at {RWq}px, {F3q} fps, {SMq} samples', flush=True)
        self.frames.sort(key=lambda f: (f[0], f[1]))
        if cache:   # keep only the scenes of this version
            for f in os.listdir(cache):
                k = f.split('.')[0]
                if k.startswith('s3_') and k not in used:
                    try: os.remove(os.path.join(cache, f))
                    except OSError: pass
        self._fi = 0; self._cache = (None, None)
        g = np.linspace(0, 1, 500)[:, None]
        self.grad = np.clip(np.interp(g, [0, .35, 1], [0, .75, .9]), 0, 1).astype(np.float32)[:, :, None]

    def cine(self, S, cam, mode, si, e, t, tgt, live):
        from mathutils import Vector
        hh = Vector((0.012 * math.sin(t * 1.3) + 0.007 * math.sin(t * 3.1), 0, 0.01 * math.sin(t * 1.7 + 1) + 0.005 * math.sin(t * 4.3)))
        keys = list(live); cen = (sum((live[k].x for k in keys), 0.0) / len(keys)) if keys else 0.0
        dof, fstop = None, 5.6
        if mode == 'close' and tgt:
            p = live[tgt]; head = Vector((p.x, p.y, 1.5 * self._scale(tgt)))
            ang = math.radians(-14 + 20 * e); d = 2.7 - 0.35 * e
            loc = head + Vector((math.sin(ang) * d, -math.cos(ang) * d, 0.12 - 0.08 * e))
            S.aim(cam, loc + hh, head + Vector((0, 0, -0.05)), 45); dof, fstop = head, 4.0
        elif mode == 'two' and len(keys) >= 2:
            spk = tgt if tgt in live else keys[0]; other = next(k for k in keys if k != spk)
            Sp, L = live[spk], live[other]
            side = 1 if L.x >= Sp.x else -1
            loc = Vector((L.x + 0.55 * side, L.y - 1.6, 1.72))   # over the listener's shoulder
            loc.x += -0.25 * side * e
            head = Vector((Sp.x, Sp.y, 1.45 * self._scale(spk)))
            S.aim(cam, loc + hh, head, 40); dof, fstop = head, 5.0
        elif mode == 'pan':
            S.aim(cam, Vector((-2.2 + 4.4 * e, -6.2, 1.6)) + hh, Vector((-1.0 + 2.0 * e, 1.0, 1.2)), 32); dof = Vector((cen, 0, 1.2))
        elif si == 0:   # opening: crane down from high and push in (establishing shot)
            z = 5.2 - 3.4 * e; d = 9.5 - 2.6 * e
            S.aim(cam, Vector((0.6 - 0.4 * e, -d, z)) + hh, Vector((cen, 1.0, 1.3 - 0.2 * (1 - e))), 28); dof = Vector((cen, 0, 1.2))
        else:           # wide: slow push-in with a little lateral drift
            d = 7.0 - 0.9 * e
            S.aim(cam, Vector((0.5 - 0.7 * e, -d, 1.9 - 0.15 * e)) + hh, Vector((cen * 0.6, 1.0, 1.2)), 30); dof = Vector((cen, 0, 1.2))
        if fstop >= 5.6: dof = None   # wide shots: everything sharp
        cam.data.dof.use_dof = dof is not None
        if dof is not None:
            cam.data.dof.focus_distance = (cam.location - dof).length; cam.data.dof.aperture_fstop = fstop

    def act_face(self, A, expr, op, t, talking, key):
        """Acting: eyes, brows, mouth, head and small extras follow the feeling of the moment."""
        if A.get('light') or 'arc' not in A: return
        F = FACE.get(expr, FACE['normal'])
        blink = ((t + hash(key) % 7) % 3.7) < 0.12 and expr not in ('sleepy',)
        ey = 0.12 if blink else F['eye']
        for e in A['eyes']: e.scale = (F.get('eyew', 1), 1, ey)
        for i, b in enumerate(A['brows']):
            side = -1 if i == 0 else 1
            b.rotation_euler = (0, side * F['brow'], 0); b.location.z = 1.645 - 1.27 + F.get('browz', 0) if b.parent is A['head'] else 1.645 + F.get('browz', 0)
        # mouth: talking opens the oval; otherwise a smile/frown curve or a small oval for surprise
        A['mouth'].hide_render = not (talking or F['mouth'] in ('o', 'flat'))
        if talking: A['mouth'].scale = (1.0 - 0.25 * op, 1, 1 + 2.6 * op + (0.6 if F['mouth'] == 'o' else 0))
        elif F['mouth'] == 'o': A['mouth'].scale = (0.75, 1, 2.6)
        else: A['mouth'].scale = (1, 1, 1)
        A['arc'].hide_render = talking or F['mouth'] not in ('smile', 'frown')
        A['arc'].rotation_euler = (0, math.pi if F['mouth'] == 'frown' else 0, 0)
        A['arc'].location.z = (1.41 - 1.27 if A['arc'].parent is A['head'] else 1.41) + (-0.012 if F['mouth'] == 'frown' else 0)
        cry = expr in ('sad', 'hurt')
        for k2, tr_ in enumerate(A['tears']):
            tr_.hide_render = not cry
            if cry: tr_.location.z = (1.49 - 1.27 if tr_.parent is A['head'] else 1.49) - ((t * 0.12 + k2 * 0.05) % 0.12)
        for bl in A['blush']: bl.hide_render = expr not in ('love', 'happy', 'sparkle')
        A['sweat'].hide_render = expr not in ('scared',)
        hd = A['head']   # head: down when sad, up when happy, back when surprised, nod when talking
        nod = 0.06 * math.sin(t * 6) * op if talking else 0
        hd.rotation_euler = (F['tilt'] + nod, F.get('roll', 0) * math.sin(t * 0.8), 0)

    def _scale(self, key):
        try: return self._w3.actors[key]['scale']
        except Exception: return 1.0

    def scene_key(self, sc, t0, t1, w, fps, samples, line):
        import hashlib
        ids = {a.get('id') for a in sc.get('actors') or []}
        blob = json.dumps([sc, {k: v for k, v in self.chars.items() if k in ids}, {k: v for k, v in (self.style or {}).items() if not k.startswith('_')},
                           round(t0, 3), round(t1, 3), w, fps, samples, line, self.plan.get('era'), 4], sort_keys=True, ensure_ascii=False, default=str)
        return 's3_' + hashlib.sha1(blob.encode()).hexdigest()[:16]

    def to_cache(self, cache, key, si, tmp):
        frames = [f for f in self.frames if os.path.basename(f[1]).startswith(f'f{si:03d}_')]
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '10', '-i', os.path.join(tmp, f'f{si:03d}_%04d.jpg'),
                        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p', os.path.join(cache, key + '.mp4')], check=True)
        json.dump([f[2] if len(f) > 2 else {} for f in sorted(frames)], open(os.path.join(cache, key + '.json'), 'w'))

    def from_cache(self, cache, key, si, t0, t1, fps, tmp):
        mp4, js = os.path.join(cache, key + '.mp4'), os.path.join(cache, key + '.json')
        if not (os.path.exists(mp4) and os.path.exists(js)): return False
        heads = json.load(open(js))
        r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', mp4, '-q:v', '2', '-start_number', '0', os.path.join(tmp, f'f{si:03d}_%04d.jpg')])
        n = len([f for f in os.listdir(tmp) if f.startswith(f'f{si:03d}_')])
        if r.returncode or n == 0: return False
        for k in range(n):
            self.frames.append((t0 + k / fps, os.path.join(tmp, f'f{si:03d}_{k:04d}.jpg'), heads[k] if k < len(heads) else {}))
        return True

    def _load(self, path):
        import cv2
        c = self._imgs
        if path not in c:
            if len(c) > 3: c.pop(next(iter(c)))
            im = cv2.resize(cv2.imread(path)[..., ::-1], (R2.W, R2.H), interpolation=cv2.INTER_LANCZOS4)
            blur = cv2.GaussianBlur(im, (0, 0), 1.6)
            c[path] = cv2.addWeighted(im, 1.7, blur, -0.7, 0)   # unsharp mask: crisp outlines after upscaling
        return c[path]

    def story_img(self, T):
        import cv2
        fr = self.frames
        if not hasattr(self, '_imgs'): self._imgs = {}
        while self._fi + 1 < len(fr) and fr[self._fi + 1][0] <= T: self._fi += 1
        while self._fi > 0 and fr[self._fi][0] > T: self._fi -= 1
        ta, pa = fr[self._fi][0], fr[self._fi][1]; a = self._load(pa)
        if self._fi + 1 < len(fr):
            tb, pb = fr[self._fi + 1][0], fr[self._fi + 1][1]
            if os.path.basename(pb)[:4] == os.path.basename(pa)[:4] and tb > ta:   # same scene: blend for smooth motion
                w = min(max((T - ta) / (tb - ta), 0), 1)
                pass   # (blending in-between frames made motion look soft; show each frame crisp)
        return a.copy()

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
        cur = None
        for i, (t0, t1, sc) in enumerate(self.scenes):
            if t0 <= T < t1 or (i == len(self.scenes) - 1 and T >= t0): cur = (t0, t1, sc); break
        heads = self.frames[self._fi][2] if len(self.frames[self._fi]) > 2 else {}
        if cur and heads and any(p.get('on') for p in cur[2].get('props') or []):
            import cairocffi as cairo
            bgra = np.ascontiguousarray(np.dstack([img[..., ::-1], np.full(img.shape[:2], 255, np.uint8)]))
            surf = cairo.ImageSurface.create_for_data(memoryview(bgra.reshape(-1)), cairo.FORMAT_RGB24, R2.W, R2.H, R2.W * 4)
            ctx = cairo.Context(surf); self.overlays = []
            u = (T - cur[0]) / max(cur[1] - cur[0], 0.01)
            self.head_props(ctx, cur[2], u, T, heads); surf.flush()
            img = bgra[..., [2, 1, 0]].copy()
            for (im2, x2, y2, a2) in self.overlays: R2.blend(img, im2, x2, y2, a2)
        if Tg > self.total - 0.6: fade = max(fade, (Tg - (self.total - 0.6)) / 0.6)
        if fade > 0: img = (img * (1 - fade)).astype(np.uint8)
        self.subs.draw(img, Tg)
        return img


def render(plan, transcript, main_audio, out_path, style=None, mascot=None, lesson='', brand='ركن هادئ',
           intro_audio=None, outro_audio=None, subscribe=True, preview=False, progress=None, samples=6, sfx=True):
    tmp = tempfile.mkdtemp()
    outro_text_dur = 4.5 if (lesson or subscribe) and not outro_audio else 0
    wav, i_d, s_d, o_d = R2.build_audio(main_audio, intro_audio, outro_audio, os.path.join(tmp, 'mix.wav'), outro_pad=outro_text_dur)
    rr = Renderer3D(plan, transcript, style, mascot, lesson, brand, i_d, o_d, R2.envelope(wav), s_d, subscribe)
    checkpoints.phase('probe')
    rr.prerender(tmp, samples, progress)
    if sfx: checkpoints.phase('mix')
    if sfx: wav = R2.add_sfx(rr, wav, tmp, (style or {}).get('world'), sfx if isinstance(sfx, str) else 'light')
    FPS = R2.FPS; n = int(rr.total * FPS); tmp_out = out_path + '.part.mp4'
    checkpoints.phase('encode', 0, n)
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{R2.W}x{R2.H}', '-r', str(FPS), '-i', '-',
                           '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', tmp_out], stdin=subprocess.PIPE)
    for f in range(n):
        pr.stdin.write(np.ascontiguousarray(rr.frame(f / FPS)).tobytes())
        if (f + 1) % 30 == 0:
            checkpoints.phase('encode', f + 1, n)
    pr.stdin.close()
    if pr.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp_out, out_path)
    checkpoints.phase('encode', n, n)
    return rr.total
