"""Cartoon drawing primitives: people, props and backgrounds (cairo)."""
import math, random
import cairocffi as cairo

PI = math.pi
INK = (0.11, 0.09, 0.16)
LW_SCALE = 1.0   # outline thickness from the style (1 = normal)


def _lw(c, w):
    c.set_line_width(w * LW_SCALE)


def hexc(h, default=(0.5, 0.5, 0.5)):
    try:
        h = str(h).lstrip('#')
        if len(h) == 3: h = ''.join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:
        return default


def mix(a, b, k):
    return tuple(a[i] * (1 - k) + b[i] * k for i in range(3))


def fs(c, fill, lw=6, stroke=True):
    c.set_source_rgb(*fill)
    if stroke:
        c.fill_preserve(); c.set_source_rgb(*INK); _lw(c, lw); c.stroke()
    else:
        c.fill()


def rr(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -PI / 2, 0); c.arc(x + w - r, y + h - r, r, 0, PI / 2)
    c.arc(x + r, y + h - r, r, PI / 2, PI); c.arc(x + r, y + r, r, PI, 3 * PI / 2); c.close_path()


def circ(c, x, y, r):
    c.new_sub_path(); c.arc(x, y, max(r, 0.1), 0, 2 * PI)


def ell(c, x, y, rx, ry):
    c.save(); c.translate(x, y); c.scale(max(rx, .1), max(ry, .1)); c.new_sub_path(); c.arc(0, 0, 1, 0, 2 * PI); c.restore()


def limb(c, pts, w, col):
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    for lw, cc in ((w + 12, INK), (w, col)):
        c.move_to(*pts[0])
        for p in pts[1:]: c.line_to(*p)
        c.set_source_rgb(*cc); _lw(c, lw); c.stroke()


def star(c, x, y, r, rot=0, col=(1, .85, .2)):
    c.new_path()
    for i in range(10):
        a = rot + i * PI / 5 - PI / 2; q = r if i % 2 == 0 else r * 0.45
        c.line_to(x + q * math.cos(a), y + q * math.sin(a))
    c.close_path(); fs(c, col, 4)


def heart(c, x, y, s, col=(.95, .25, .35)):
    c.new_path(); c.move_to(x, y + s * 0.9)
    c.curve_to(x - s * 1.4, y - s * 0.1, x - s * 0.6, y - s * 1.1, x, y - s * 0.35)
    c.curve_to(x + s * 0.6, y - s * 1.1, x + s * 1.4, y - s * 0.1, x, y + s * 0.9); c.close_path(); fs(c, col, 4)


def sparkle(c, x, y, r, a=1.0):
    c.save(); c.set_source_rgba(1, 1, .8, max(0, min(1, a))); c.new_path()
    for i in range(8):
        ang = i * PI / 4; q = r if i % 2 == 0 else r * 0.18
        c.line_to(x + q * math.cos(ang), y + q * math.sin(ang))
    c.close_path(); c.fill(); c.restore()


def cloud(c, x, y, w, h, col=(1, 1, 1), lw=6, n=9, seed=0):
    rnd = random.Random(seed); c.new_path()
    for i in range(n):
        a = 2 * PI * i / n
        circ(c, x + w / 2 * math.cos(a), y + h / 2 * math.sin(a), min(w, h) * (0.28 + 0.06 * rnd.random()))
    ell(c, x, y, w / 2, h / 2)
    c.set_source_rgb(*INK); _lw(c, lw * 2); c.stroke_preserve(); c.set_source_rgb(*col); c.fill()


def coin(c, x, y, r=26):
    ell(c, x, y, r, r * 0.95); fs(c, hexc('#f3c13a'), 5)
    ell(c, x, y, r * .6, r * .55); c.set_source_rgb(*hexc('#d99a1e')); _lw(c, 4); c.stroke()


def bang(c, x, y, s=1.0, col=(1, .85, .2)):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.new_path(); c.move_to(-12, -70); c.line_to(12, -70); c.line_to(6, 10); c.line_to(-6, 10); c.close_path(); fs(c, col, 5)
    circ(c, 0, 32, 11); fs(c, col, 5); c.restore()


def qmark(c, x, y, s=1.0, col=(1, 1, 1)):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for lw, cc in ((26, INK), (14, col)):
        c.new_path(); c.arc(0, -40, 26, PI * 1.05, PI * 2.3); c.line_to(0, 0)
        c.set_source_rgb(*cc); _lw(c, lw); c.stroke()
    circ(c, 0, 28, 10); fs(c, col, 5); c.restore()


# ---------------------------------------------------------------- people
SKINS = {'light': '#f3cba8', 'tan': '#e2a878', 'brown': '#b97a4f', 'dark': '#8a5634'}
TYPES = {
    'man': dict(s=1.0, big=False, garment='shirt'),
    'big_man': dict(s=1.12, big=True, garment='shirt'),
    'old_man': dict(s=0.98, big=False, garment='thobe'),
    'woman': dict(s=0.95, big=False, garment='dress'),
    'old_woman': dict(s=0.93, big=False, garment='dress'),
    'boy': dict(s=0.72, big=False, garment='shirt'),
    'girl': dict(s=0.72, big=False, garment='dress'),
}
ARMS = {
    'rest': ((PI * 0.56, 0.1), (PI * 0.44, -0.1)),
    'talk': ((PI * 0.56, 0.1), (-PI * 0.12, -1.0)),
    'raise': ((-PI * 0.65, 0.3), (-PI * 0.35, -0.3)),
    'surrender': ((-PI * 0.8, 0.5), (-PI * 0.2, -0.5)),
    'sneak': ((PI * 0.1, -1.4), (PI * 0.2, -1.5)),
    'cross': ((PI * 0.15, -2.3), (PI * 0.2, -2.4)),
    'point': ((PI * 0.56, 0.1), (-0.12, 0.05)),
    'cheeks': ((-PI * 0.55, -1.5), (-PI * 0.45, 1.5)),
    'angry': ((-PI * 0.62, -0.6), (-PI * 0.38, 0.6)),
    'give': ((PI * 0.56, 0.1), (0.05, -0.15)),
    'hold': ((PI * 0.3, -0.9), (PI * 0.25, -0.95)),
    'think': ((PI * 0.56, 0.1), (PI * 0.15, -2.6)),
    'lap': ((PI * 0.35, -0.8), (PI * 0.3, -0.9)),
}
EXPRS = ('normal', 'happy', 'sad', 'angry', 'scared', 'surprised', 'sparkle', 'love', 'sleepy', 'dizzy', 'hurt')


def _brows(c, ey, kind):
    c.set_source_rgb(*INK); _lw(c, 8); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for sx in (-1, 1):
        if kind == 'angry':
            c.move_to(sx * 52, ey - 32); c.line_to(sx * 14, ey - 18)
        elif kind in ('sad', 'scared'):
            c.move_to(sx * 50, ey - 22); c.line_to(sx * 14, ey - 34)
        elif kind == 'surprised':
            c.move_to(sx * 50, ey - 38); c.curve_to(sx * 40, ey - 46, sx * 22, ey - 46, sx * 14, ey - 38)
        else:
            continue
        c.stroke()


def face(c, spec, mouth, expr, blink, look):
    t = spec['type']; skin = hexc(SKINS.get(spec.get('skin', 'tan'), spec.get('skin', '#e2a878')))
    extras = spec.get('extras', []); head = spec.get('head', 'hair'); hc = hexc(spec.get('head_color', '#2b2b36'))
    female = t in ('woman', 'old_woman', 'girl')
    old = t in ('old_man', 'old_woman')
    # back of headwear
    if head in ('scarf',) or (female and head in ('hair', 'none')):
        sc = hexc(spec.get('head_color', '#7a3e8e')) if head == 'scarf' else hexc('#7a3e8e')
        ell(c, 0, 5, 112, 118); fs(c, mix(sc, (0, 0, 0), .15))
    if head == 'ghutra':
        c.new_path(); c.move_to(-95, -40); c.curve_to(-120, 40, -110, 110, -80, 140); c.line_to(80, 140)
        c.curve_to(110, 110, 120, 40, 95, -40); c.close_path(); fs(c, hc)
    circ(c, 0, 4, 80); fs(c, skin)
    ey = 8
    # stubble / beard
    if 'beard' in extras:
        bc = hexc('#e8e8e8') if old else hexc('#2a2226')
        c.save(); c.new_path(); c.move_to(-78, 10); c.curve_to(-80, 110, 80, 110, 78, 10); c.curve_to(50, 70, -50, 70, -78, 10)
        fs(c, bc, 5); c.restore()
    # headwear front
    if head == 'hair':
        if female:
            pass
        else:
            c.new_path(); c.arc(0, -4, 84, PI * 1.08, PI * 1.92); c.line_to(55, -48); c.line_to(-55, -48); c.close_path()
            fs(c, hexc('#e6e6e6') if old else hc)
    elif head == 'beanie':
        c.new_path(); c.arc(0, -10, 86, PI * 1.02, PI * 1.98); c.close_path(); fs(c, hc)
        rr(c, -92, -30, 184, 28, 12); fs(c, mix(hc, (1, 1, 1), .15))
    elif head == 'cap':
        c.new_path(); c.arc(0, -14, 82, PI * 1.02, PI * 1.98); c.close_path(); fs(c, hc)
        c.new_path(); c.move_to(20, -24); c.curve_to(80, -30, 120, -22, 130, -10); c.line_to(20, -10); c.close_path(); fs(c, mix(hc, (0, 0, 0), .2))
    elif head == 'ghutra':
        c.new_path(); c.arc(0, 4, 92, PI * 1.05, PI * 1.95); c.arc_negative(0, 4, 74, PI * 1.92, PI * 1.08); c.close_path(); fs(c, hc)
        rr(c, -82, -70, 164, 22, 11); fs(c, INK, 3)  # agal
    elif head == 'turban':
        ell(c, 0, -62, 92, 48); fs(c, hc)
        for k in range(3):
            c.move_to(-80 + k * 10, -70 + k * 14); c.curve_to(-20, -100 + k * 14, 30, -60 + k * 14, 85 - k * 8, -78 + k * 14)
            c.set_source_rgba(*INK, .5); _lw(c, 3); c.stroke()
    if head == 'scarf' or (female and head in ('hair', 'none')):
        sc = hexc(spec.get('head_color', '#8e4aa3')) if head == 'scarf' else hexc('#8e4aa3')
        c.new_path(); c.arc(0, 8, 92, PI * 1.05, PI * 1.95); c.arc_negative(0, 8, 70, PI * 1.92, PI * 1.08); c.close_path(); fs(c, sc)
    if 'mask' in extras:
        rr(c, -86, -2, 172, 46, 20); fs(c, hexc('#121218')); ey = 20
    # eyes
    white_lines = 'mask' in extras
    lc = (1, 1, 1) if white_lines else INK
    for sx in (-1, 1):
        ex = sx * 32
        if expr == 'dizzy':
            c.set_source_rgb(*lc); _lw(c, 6)
            for d in (-1, 1):
                c.move_to(ex - 13, ey - 13 * d); c.line_to(ex + 13, ey + 13 * d)
            c.stroke(); continue
        if blink or expr in ('sleepy', 'happy'):
            c.set_source_rgb(*lc); _lw(c, 5)
            if expr == 'happy':
                c.move_to(ex - 15, ey + 6); c.curve_to(ex - 5, ey - 6, ex + 5, ey - 6, ex + 15, ey + 6)
            else:
                c.move_to(ex - 15, ey + 2); c.curve_to(ex - 5, ey + 10, ex + 5, ey + 10, ex + 15, ey + 2)
            c.stroke(); continue
        if expr == 'love':
            heart(c, ex, ey, 16); continue
        r = 22 if expr in ('scared', 'surprised', 'sparkle') else 16
        ell(c, ex, ey, r, r * 1.1); fs(c, (1, 1, 1), 4)
        pr = r * (0.4 if expr == 'scared' else 0.55)
        circ(c, ex + look * r * 0.35, ey + 2, pr); c.set_source_rgb(*INK); c.fill()
        if expr == 'sparkle':
            sparkle(c, ex + look * r * 0.3, ey + 1, pr * 1.4)
        circ(c, ex + look * r * 0.35 - pr * 0.3, ey - pr * 0.3, pr * 0.3); c.set_source_rgb(1, 1, 1); c.fill()
        if expr == 'hurt' and sx == 1:
            circ(c, ex, ey, r + 10); c.set_source_rgba(.35, .15, .45, .6); _lw(c, 10); c.stroke()
    if 'glasses' in extras or (t == 'old_woman' and 'noglasses' not in extras):
        c.set_source_rgb(*INK); _lw(c, 4)
        for sx in (-1, 1):
            circ(c, sx * 32, ey, 26); c.stroke()
        c.move_to(-6, ey); c.line_to(6, ey); c.stroke()
    if not white_lines:
        _brows(c, ey, expr if expr in ('angry', 'sad', 'scared', 'surprised') else ('angry' if t == 'big_man' else ''))
    if old:
        for sx in (-1, 1):
            c.move_to(sx * 50, 48); c.curve_to(sx * 58, 58, sx * 56, 66, sx * 48, 72)
            c.set_source_rgba(*INK, .45); _lw(c, 3); c.stroke()
    # nose
    ell(c, 0, ey + 26, 12, 10); fs(c, mix(skin, (0.6, 0.3, 0.2), .25), 4)
    my = ey + 48
    if 'mustache' in extras or 'beard' in extras:
        mc = hexc('#e8e8e8') if old else hexc('#1e1a1e')
        c.new_path(); c.move_to(-42, ey + 42); c.curve_to(-20, ey + 26, 20, ey + 26, 42, ey + 42); c.curve_to(20, ey + 36, -20, ey + 36, -42, ey + 42)
        fs(c, mc, 4); my = ey + 58
    # mouth
    if mouth > 0.08 or expr == 'surprised':
        m = max(mouth, 0.7 if expr == 'surprised' else 0)
        h = 6 + 26 * min(m, 1.1)
        ell(c, 0, my, 18 + 6 * m, h / 2 + 2); fs(c, hexc('#7a2230'), 5)
        c.save(); ell(c, 0, my, 18 + 6 * m, h / 2 + 2); c.clip(); ell(c, 0, my + h / 2, 14, 8); c.set_source_rgb(*hexc('#e86a7a')); c.fill(); c.restore()
    else:
        c.set_source_rgb(*INK); _lw(c, 5)
        if expr in ('sad', 'scared', 'hurt', 'angry'):
            c.move_to(-18, my + 6); c.curve_to(-6, my - 6, 6, my - 6, 18, my + 6)
        elif expr in ('happy', 'love', 'sparkle'):
            c.move_to(-22, my - 4); c.curve_to(-8, my + 14, 8, my + 14, 22, my - 4)
        else:
            c.move_to(-18, my - 2); c.curve_to(-6, my + 8, 6, my + 8, 18, my - 2)
        c.stroke()
    if 'crown' in extras:
        c.new_path(); c.move_to(-70, -70); c.line_to(-70, -125); c.line_to(-35, -95); c.line_to(0, -140); c.line_to(35, -95); c.line_to(70, -125); c.line_to(70, -70); c.close_path()
        fs(c, hexc('#f3c13a'), 5)
        for x_ in (-35, 0, 35): circ(c, x_, -82, 8); fs(c, hexc('#d9474f'), 3)
    if 'bandage' in extras:
        c.save(); c.rotate(-0.35); rr(c, -95, -62, 190, 30, 8); fs(c, (.97, .96, .92), 4); c.restore()
    if 'sweat' in extras:
        c.new_path(); c.move_to(95, -40); c.curve_to(110, -15, 115, 0, 100, 5); c.curve_to(85, 0, 88, -15, 95, -40); fs(c, hexc('#8fd3ff'), 3)
    if 'tear' in extras:
        c.new_path(); c.move_to(38, ey + 24); c.curve_to(48, ey + 44, 44, ey + 56, 36, ey + 56); c.curve_to(28, ey + 56, 26, ey + 44, 38, ey + 24); fs(c, hexc('#8fd3ff'), 3)


def person(c, spec, x, y, scale=0.9, facing=1, pose='stand', phase=0.0, arms='rest', expr='normal',
           mouth=0.0, blink=False, look=0.6, bob=0.0, lean=0.0, osc=0.0):
    t = spec.get('type', 'man'); T = TYPES.get(t, TYPES['man'])
    s = scale * T['s']; big = T['big']; garment = T['garment']
    skin = hexc(SKINS.get(spec.get('skin', 'tan'), spec.get('skin', '#e2a878')))
    top = hexc(spec.get('top', {'shirt': '#4a78c2', 'thobe': '#f4f4f4', 'dress': '#a35bb8'}[garment]))
    bottom = hexc(spec.get('bottom', '#2f2f3a'))
    shoe = INK if garment != 'dress' else hexc('#3a2530')
    c.save()
    if pose == 'lie':
        c.translate(x + 300 * s * facing, y - 95 * s); c.rotate(-PI / 2 * facing)
    else:
        c.translate(x, y + bob)
    c.scale(s * facing, s)
    sit = pose == 'sit'
    hipY = -130 if sit else -210
    shW = 120 if big else 82
    long_g = garment in ('thobe', 'dress')
    # legs
    if sit:
        for d in (-1, 1):
            limb(c, [(d * 26 + 10, hipY), (d * 26 + 120, hipY + 6), (d * 26 + 125, -10)], 44 if big else 36, bottom if not long_g else top)
            ell(c, d * 26 + 140, -8, 34, 16); fs(c, shoe)
    else:
        walking = pose in ('walk', 'run')
        amp = 75 if pose == 'run' else 55
        for d in (-1, 1):
            ph = phase + (0 if d < 0 else PI)
            sw = math.sin(ph) if walking else 0
            lift = max(0, math.cos(ph)) * (45 if pose == 'run' else 30) if walking else 0
            fx = d * 28 + sw * amp; kx = d * 24 + sw * amp * 0.55 + 14
            if not long_g:
                limb(c, [(d * 26, hipY), (kx, hipY / 2 - lift * .5), (fx, -lift)], 46 if big else 36, bottom)
            ell(c, fx + 18, -10 - lift, 36, 16); fs(c, shoe)
    # torso
    top_y = hipY - (220 if big else 180)
    c.save(); c.translate(0, hipY); c.rotate(lean + (0.18 if pose == 'run' else 0)); c.translate(0, -hipY)
    if long_g:
        hem = hipY + (60 if sit else 195)
        c.new_path(); c.move_to(-shW + 10, top_y + 20); c.line_to(shW - 10, top_y + 20)
        c.line_to(shW + 30, hem); c.line_to(-shW - 20, hem); c.close_path(); fs(c, top)
        if garment == 'thobe':
            c.move_to(0, top_y + 24); c.line_to(0, top_y + 90); c.set_source_rgba(*INK, .35); _lw(c, 3); c.stroke()
    else:
        def body():
            c.new_path(); c.move_to(-shW, top_y + 30); c.curve_to(-shW, top_y, shW, top_y, shW, top_y + 30)
            c.line_to(shW * 0.85, hipY + 20); c.line_to(-shW * 0.85, hipY + 20); c.close_path()
        body(); fs(c, top)
        if spec.get('pattern') == 'stripes':
            c.save(); body(); c.clip()
            for yy in range(int(top_y) + 22, int(hipY) + 30, 36): c.rectangle(-200, yy, 400, 16)
            c.set_source_rgb(*mix(top, (0, 0, 0), .85)); c.fill(); c.restore()
            body(); c.set_source_rgb(*INK); _lw(c, 6); c.stroke()
        if big:
            ell(c, 0, top_y + 6, 40, 16); c.set_source_rgb(*skin); c.fill()
    # arms
    A = ARMS.get(arms, ARMS['rest'])
    for d, ang in zip((-1, 1), A):
        sx, sy = d * (shW - 8), top_y + 34
        a1, bend = ang
        if arms in ('talk', 'angry') and d == 1: a1 += osc * 0.35; bend += osc * 0.3
        if arms == 'angry' and d == -1: a1 -= osc * 0.35
        if pose == 'run' and arms == 'rest':
            a1 = PI / 2 + d * 0.9 * math.sin(phase); bend = -0.8
        L = 115 if big else 95
        ex, ey = sx + L * math.cos(a1), sy + L * math.sin(a1)
        hx, hy = ex + L * math.cos(a1 + bend), ey + L * math.sin(a1 + bend)
        sleeve = skin if big and garment == 'shirt' else top
        limb(c, [(sx, sy), (ex, ey), (hx, hy)], 46 if big else 30, sleeve)
        circ(c, hx, hy, 24 if big else 19); fs(c, skin, 5)
    # head
    c.save(); c.translate(0, top_y - (80 if not big else 70)); c.rotate(lean * 0.5)
    face(c, spec, mouth, expr, blink, look)
    c.restore(); c.restore(); c.restore()


def head_pos(x, y, scale, spec, pose='stand', facing=1):
    T = TYPES.get(spec.get('type', 'man'), TYPES['man'])
    s = scale * T['s']
    hip = -130 if pose == 'sit' else -210
    top = hip - (220 if T['big'] else 180)
    hy = top - (70 if T['big'] else 80)
    if pose == 'lie':
        return x - 260 * s * facing, y - 95 * s
    return x, y + hy * s


# ---------------------------------------------------------------- furniture & props
def seat(c, kind, x, y, s=1.0, col='#3f8f6b'):
    c.save(); c.translate(x, y); c.scale(s, s)
    if kind == 'chair':
        k = hexc(col)
        rr(c, -150, -420, 300, 330, 60); fs(c, mix(k, (0, 0, 0), .1))
        rr(c, -170, -200, 340, 120, 30); fs(c, k)
        for d in (-1, 1): rr(c, d * 150 - 40, -260, 80, 190, 34); fs(c, mix(k, (0, 0, 0), .2))
        for d in (-1, 1): rr(c, d * 130 - 12, -90, 24, 90, 8); fs(c, hexc('#5b3a26'))
    elif kind == 'stool':
        rr(c, -95, -120, 190, 30, 10); fs(c, hexc('#8a5a3c'))
        for d in (-1, 1): rr(c, d * 70 - 12, -95, 24, 95, 6); fs(c, hexc('#6a4430'))
    elif kind == 'cushion':
        ell(c, 0, -40, 160, 46); fs(c, hexc('#b8323a'))
        rr(c, -170, -150, 70, 120, 30); fs(c, hexc('#d9a441'))
    c.restore()


def prop(c, kind, x, y, s=1.0, t=0.0, arg=None):
    c.save(); c.translate(x, y); c.scale(s, s)
    if kind == 'coins':
        for i in range(6): coin(c, -50 + (i % 3) * 45, -(i // 3) * 26)
    elif kind == 'chest':
        rr(c, -70, -80, 140, 80, 10); fs(c, hexc('#b8323a'))
        c.new_path(); c.move_to(-70, -80); c.line_to(-60, -130); c.line_to(60, -130); c.line_to(70, -80); c.close_path(); fs(c, hexc('#d9474f'))
        for i in range(7): circ(c, -45 + i * 15, -88 + 10 * math.sin(i), 8); fs(c, hexc('#f3c13a'), 3)
        ell(c, 0, -60, 16, 16); fs(c, hexc('#4fc3f7'), 4)
        for i in range(4): sparkle(c, 110 * math.cos(t * 2 + i * 1.6), -90 + 60 * math.sin(t * 3 + i), 16, .5 + .5 * math.sin(t * 6 + i))
    elif kind == 'money_bag':
        c.new_path(); c.move_to(-30, -150); c.curve_to(-110, -80, -110, 0, 0, 0); c.curve_to(110, 0, 110, -80, 30, -150); c.close_path(); fs(c, hexc('#3f9a55'))
        rr(c, -40, -165, 80, 26, 12); fs(c, hexc('#2c7040')); coin(c, 0, -70, 30)
    elif kind == 'sack':
        ell(c, 0, -80, 70, 85); fs(c, hexc('#a27b4f')); rr(c, -25, -175, 50, 24, 10); fs(c, hexc('#8a6440'))
    elif kind == 'table':
        rr(c, -110, -170, 220, 24, 6); fs(c, hexc('#5b3a26')); rr(c, -14, -150, 28, 150, 6); fs(c, hexc('#5b3a26'))
    elif kind == 'tea':
        rr(c, -30, -50, 60, 50, 10); fs(c, (1, 1, 1)); ell(c, 0, -50, 30, 8); fs(c, hexc('#a0522d'), 3)
        for i in range(2):
            c.move_to(-10 + i * 20, -60); c.curve_to(-20 + i * 20, -80 - 10 * math.sin(t * 3 + i), 0 + i * 20, -95, -10 + i * 20, -115)
            c.set_source_rgba(1, 1, 1, .6); _lw(c, 4); c.stroke()
    elif kind == 'food':
        ell(c, 0, -10, 110, 26); fs(c, (1, 1, 1)); ell(c, 0, -30, 80, 36); fs(c, hexc('#e8b04a'))
        for i in range(5): circ(c, -50 + i * 25, -40 - 10 * (i % 2), 12); fs(c, hexc('#a0522d'), 3)
    elif kind == 'book':
        c.new_path(); c.move_to(-90, -20); c.line_to(0, -40); c.line_to(90, -20); c.line_to(90, -110); c.line_to(0, -130); c.line_to(-90, -110); c.close_path(); fs(c, hexc('#f2ead8'))
        c.move_to(0, -40); c.line_to(0, -130); c.set_source_rgb(*INK); _lw(c, 4); c.stroke()
    elif kind == 'lamp':
        g = cairo.RadialGradient(0, -120, 5, 0, -120, 160); g.add_color_stop_rgba(0, 1, .85, .5, .55); g.add_color_stop_rgba(1, 1, .85, .5, 0)
        c.rectangle(-170, -290, 340, 340); c.set_source(g); c.fill()
        rr(c, -40, -170, 80, 110, 20); fs(c, hexc('#f5d27a')); rr(c, -20, -60, 40, 60, 6); fs(c, hexc('#7a4f2a'))
    elif kind == 'door':
        rr(c, -95, -320, 190, 320, 8); fs(c, hexc('#6b3f26')); circ(c, 60, -160, 9); fs(c, hexc('#e8c25a'), 3)
    elif kind == 'throne':
        rr(c, -130, -470, 260, 330, 40); fs(c, hexc('#8e2b3a'))
        rr(c, -105, -440, 210, 270, 30); fs(c, hexc('#b8323a'), 4)
        rr(c, -160, -190, 320, 90, 20); fs(c, hexc('#d9a441'))
        for d_ in (-1, 1): rr(c, d_ * 150 - 30, -110, 60, 110, 10); fs(c, hexc('#d9a441'))
        for d_ in (-1, 0, 1): circ(c, d_ * 70, -480 - (20 if d_ == 0 else 0), 22); fs(c, hexc('#f3c13a'), 4)
    elif kind == 'scroll':
        rr(c, -70, -150, 140, 120, 10); fs(c, hexc('#f2ead8'))
        for d_ in (-1, 1): ell(c, 0, -90 + d_ * 62, 80, 14); fs(c, hexc('#c9a46a'), 4)
        for i in range(4): c.move_to(-45, -125 + i * 22); c.line_to(45, -125 + i * 22)
        c.set_source_rgba(*INK, .45); _lw(c, 4); c.stroke()
    elif kind == 'heart':
        heart(c, 0, 0, 40)
    elif kind == 'star':
        star(c, 0, 0, 40, t)
    elif kind == 'phone':
        rr(c, -35, -70, 70, 130, 12); fs(c, INK); rr(c, -28, -60, 56, 100, 6); c.set_source_rgb(*hexc('#6fc3e8')); c.fill()
    elif kind == 'key':
        circ(c, -40, 0, 24); fs(c, hexc('#e8c25a')); rr(c, -16, -8, 90, 16, 4); fs(c, hexc('#e8c25a'))
    elif kind == 'camel':
        ell(c, 0, -170, 130, 70); fs(c, hexc('#c8a06a')); ell(c, -10, -230, 50, 40); fs(c, hexc('#c8a06a'))
        for dx in (-80, -40, 50, 90): limb(c, [(dx, -130), (dx, 0)], 22, hexc('#b88e58'))
        limb(c, [(110, -190), (170, -300)], 34, hexc('#c8a06a')); ell(c, 190, -305, 40, 26); fs(c, hexc('#c8a06a'))
        circ(c, 200, -315, 5); c.set_source_rgb(*INK); c.fill()
    elif kind in ('sheep', 'goat', 'cow', 'dog', 'cat', 'horse'):
        animal(c, kind, 0, 0, 1.0, t)
    elif kind == 'flock':   # a few sheep grazing together
        for i, (dx, dy, sc_) in enumerate(((-150, -20, 0.8), (40, -35, 0.75), (180, -10, 0.85), (-30, 10, 0.95))):
            animal(c, 'sheep', dx, dy, sc_, t + i * 0.7, -1 if i % 2 else 1)
    elif kind == 'birds':
        for i in range(4):
            bx = -150 + i * 90 + 30 * math.sin(t + i); by = -520 - 40 * math.sin(t * 1.3 + i * 2); w2 = 26 + 8 * math.sin(t * 8 + i)
            c.new_path(); c.move_to(bx - w2, by); c.curve_to(bx - w2 / 2, by - 18, bx - 6, by - 14, bx, by); c.curve_to(bx + 6, by - 14, bx + w2 / 2, by - 18, bx + w2, by)
            c.set_source_rgb(*INK); _lw(c, 6); c.stroke()
    elif kind == 'palm':
        limb(c, [(0, 0), (10, -200), (25, -380)], 34, hexc('#8a5a3c'))
        for a in range(6):
            ang = -PI / 2 + (a - 2.5) * 0.55
            c.new_path(); c.move_to(25, -380); c.curve_to(25 + 90 * math.cos(ang - .3), -380 + 90 * math.sin(ang - .3), 25 + 170 * math.cos(ang), -380 + 120 * math.sin(ang) + 60, 25 + 200 * math.cos(ang), -380 + 140 * math.sin(ang) + 90)
            c.set_source_rgb(*INK); _lw(c, 30); c.stroke_preserve(); c.set_source_rgb(*hexc('#3e8a4f')); _lw(c, 20); c.stroke()
    c.restore()


def animal(c, kind, x, y, s=1.0, t=0.0, face=1):
    """Simple cartoon animals standing on the floor at (x, y). face: 1 looks right, -1 left."""
    c.save(); c.translate(x, y); c.scale(s * face, s)
    bob = 3 * math.sin(t * 3)
    if kind == 'sheep':
        for dx in (-45, -15, 25, 50): limb(c, [(dx, -60), (dx, 0)], 14, hexc('#3b3533'))
        cloud(c, 0, -105 + bob, 190, 110, hexc('#F4F1EA'), 6, n=10, seed=3)
        ell(c, 98, -125 + bob, 34, 42); fs(c, hexc('#3b3533'))
        ell(c, 72, -140 + bob, 20, 10); fs(c, hexc('#3b3533'))
        circ(c, 108, -132 + bob, 6); c.set_source_rgb(1, 1, 1); c.fill(); circ(c, 110, -132 + bob, 3); c.set_source_rgb(0, 0, 0); c.fill()
    elif kind == 'goat':
        for dx in (-45, -15, 25, 50): limb(c, [(dx, -70), (dx, 0)], 13, hexc('#5a4030'))
        ell(c, 0, -110 + bob, 95, 50); fs(c, hexc('#8a6a4a'))
        ell(c, 100, -150 + bob, 30, 40); fs(c, hexc('#8a6a4a'))
        limb(c, [(92, -185 + bob), (70, -230 + bob)], 9, hexc('#d8c8a8')); limb(c, [(108, -185 + bob), (95, -232 + bob)], 9, hexc('#d8c8a8'))
        limb(c, [(110, -115 + bob), (114, -90 + bob)], 8, hexc('#ece4d4'))
        circ(c, 110, -155 + bob, 5); c.set_source_rgb(0, 0, 0); c.fill()
    elif kind == 'cow':
        for dx in (-70, -35, 40, 75): limb(c, [(dx, -90), (dx, 0)], 20, hexc('#f2efe8'))
        ell(c, 0, -150 + bob, 135, 70); fs(c, hexc('#f2efe8'))
        for (sx, sy, r) in ((-50, -165, 28), (20, -130, 22), (70, -170, 18)): ell(c, sx, sy + bob, r, r * 0.8); c.set_source_rgb(*hexc('#2a2626')); c.fill()
        ell(c, 140, -185 + bob, 45, 40); fs(c, hexc('#f2efe8')); ell(c, 158, -168 + bob, 30, 20); fs(c, hexc('#e8a0a0'))
        limb(c, [(125, -222 + bob), (110, -250 + bob)], 9, hexc('#d8c8a8')); limb(c, [(155, -222 + bob), (170, -250 + bob)], 9, hexc('#d8c8a8'))
        circ(c, 150, -195 + bob, 6); c.set_source_rgb(0, 0, 0); c.fill()
    elif kind == 'horse':
        for dx in (-70, -35, 45, 80): limb(c, [(dx, -110), (dx, 0)], 18, hexc('#6b4226'))
        ell(c, 0, -170 + bob, 125, 60); fs(c, hexc('#8b5a2b'))
        limb(c, [(100, -200 + bob), (150, -290 + bob)], 46, hexc('#8b5a2b')); ell(c, 175, -300 + bob, 48, 26); fs(c, hexc('#8b5a2b'))
        limb(c, [(85, -215 + bob), (130, -300 + bob)], 14, hexc('#2b1a10')); limb(c, [(-120, -180 + bob), (-150, -90 + bob)], 16, hexc('#2b1a10'))
        circ(c, 178, -310 + bob, 5); c.set_source_rgb(0, 0, 0); c.fill()
    elif kind in ('dog', 'cat'):
        col = hexc('#a0703a' if kind == 'dog' else '#9a9a9a')
        for dx in (-35, -15, 20, 38): limb(c, [(dx, -45), (dx, 0)], 11, col)
        ell(c, 0, -65 + bob, 60, 30); fs(c, col)
        ell(c, 62, -95 + bob, 30, 26); fs(c, col)
        if kind == 'dog': ell(c, 50, -112 + bob, 10, 20); fs(c, hexc('#6b4a26'))
        else:
            for ex in (48, 72): c.new_path(); c.move_to(ex - 10, -110 + bob); c.line_to(ex, -132 + bob); c.line_to(ex + 10, -110 + bob); c.close_path(); fs(c, col, 5)
        limb(c, [(-58, -70 + bob), (-85, -100 + 10 * math.sin(t * 6))], 8, col)
        circ(c, 70, -100 + bob, 4); c.set_source_rgb(0, 0, 0); c.fill()
    c.restore()


def thought(c, x, y, icon='question', a=1.0, t=0.0, w=400, h=280):
    c.push_group()
    cloud(c, x, y, w, h, (1, 1, 1), 6, n=12, seed=7)
    for i, r in enumerate((26, 18, 12)):
        circ(c, x - 120 - i * 36, y + h / 2 + 26 + i * 36, r); fs(c, (1, 1, 1), 5)
    if icon == 'storm':
        cloud(c, x, y - 20, 230, 110, hexc('#4a4f6a'), 5, seed=3)
        c.new_path(); c.move_to(x + 10, y + 20); c.line_to(x - 20, y + 90); c.line_to(x + 10, y + 85); c.line_to(x - 20, y + 150)
        c.set_source_rgb(1, .85, .2); _lw(c, 9); c.stroke()
    elif icon == 'heart': heart(c, x, y, 60)
    elif icon == 'coin':
        for i in range(3): coin(c, x - 50 + i * 50, y + 10 - (i % 2) * 20, 34)
    elif icon == 'sea':
        for i in range(3):
            c.new_path(); c.move_to(x - 140, y - 30 + i * 40)
            for k in range(8): c.line_to(x - 140 + k * 40, y - 30 + i * 40 + 12 * math.sin(k + t * 4))
            c.set_source_rgb(*hexc('#2c5f9e')); _lw(c, 12); c.stroke()
    elif icon == 'food': prop(c, 'food', x, y + 50, 1.0, t)
    elif icon == 'house':
        c.rectangle(x - 70, y - 20, 140, 100); fs(c, hexc('#c9a27a'))
        c.new_path(); c.move_to(x - 90, y - 20); c.line_to(x, y - 90); c.line_to(x + 90, y - 20); c.close_path(); fs(c, hexc('#8a3b2e'))
    elif icon in ('sheep', 'goat', 'cow', 'camel', 'horse'):
        if icon == 'camel': c.save(); c.translate(x - 30, y + 90); c.scale(0.45, 0.45); prop(c, 'camel', 0, 0, 1.0, t); c.restore()
        else: animal(c, icon, x - 20, y + 75, 0.7, t)
    elif icon == 'flock':
        for i, dx in enumerate((-90, 10, 100)): animal(c, 'sheep', x + dx - 20, y + 70 - (i % 2) * 20, 0.5, t + i)
    elif icon == 'heart_sheep':   # "his heart is with his sheep"
        heart(c, x - 75, y - 10, 42); animal(c, 'sheep', x + 30, y + 70, 0.55, t)
    elif icon == 'money':
        for i in range(3): coin(c, x - 50 + i * 50, y + 10 - (i % 2) * 20, 34)
        heart(c, x + 90, y - 60, 22)
    elif icon == 'family':
        for i, (dx, r) in enumerate(((-80, 34), (0, 40), (75, 26))):
            circ(c, x + dx, y - 30 - r * 0.2, r * 0.6); fs(c, hexc('#e2a878'), 5); rr(c, x + dx - r * 0.6, y + 5, r * 1.2, r * 1.6, 12); fs(c, hexc(['#4a78c2', '#a35bb8', '#e0a458'][i]), 5)
    elif icon == 'moon':
        circ(c, x, y, 70); c.set_source_rgb(*hexc('#ffe9a8')); c.fill(); circ(c, x + 30, y - 18, 62); c.set_source_rgb(1, 1, 1); c.fill()
    elif icon == 'idea':
        circ(c, x, y - 20, 55); fs(c, hexc('#ffe27a')); rr(c, x - 28, y + 32, 56, 36, 8); fs(c, hexc('#9aa'))
    else: qmark(c, x, y + 20, 1.1, hexc('#f2b544'))
    c.pop_group_to_source(); c.paint_with_alpha(max(0, min(1, a)))


def speech_box(c, x, y, w, h, tail_x, tail_y, a=1.0):
    c.push_group()
    rr(c, x - w / 2, y - h / 2, w, h, 40)
    c.move_to(tail_x - 30, y + h / 2 - 4); c.line_to(tail_x, tail_y); c.line_to(tail_x + 30, y + h / 2 - 4)
    fs(c, (1, 1, 1), 7)
    rr(c, x - w / 2 + 4, y - h / 2 + 4, w - 8, h - 8, 36); c.set_source_rgb(1, 1, 1); c.fill()
    c.pop_group_to_source(); c.paint_with_alpha(max(0, min(1, a)))


def fight_cloud(c, t, cx, cy):
    rnd = random.Random(int(t * 12))
    c.new_path()
    for i in range(14):
        a = rnd.random() * 2 * PI; r = rnd.random() * 150
        circ(c, cx + r * math.cos(a), cy + r * math.sin(a) * 0.7, 70 + rnd.random() * 60)
    c.set_source_rgb(*INK); _lw(c, 14); c.stroke_preserve(); c.set_source_rgb(*hexc('#e9e4dc')); c.fill()
    for i in range(3):
        a = rnd.random() * 2 * PI
        limb(c, [(cx + 120 * math.cos(a), cy + 90 * math.sin(a)), (cx + 260 * math.cos(a), cy + 190 * math.sin(a))], 30, hexc('#e2a878'))
        circ(c, cx + 270 * math.cos(a), cy + 200 * math.sin(a), 22); fs(c, hexc('#e2a878'), 5)
    for i in range(5):
        star(c, cx + rnd.uniform(-260, 260), cy + rnd.uniform(-220, 200), rnd.uniform(24, 42), rnd.random())


# ---------------------------------------------------------------- backgrounds
W, H = 1080, 1920
FLOOR = {'room': 1300, 'palace': 1300, 'house': 1290, 'street': 1300, 'market': 1300, 'desert': 1300,
         'sea': 1560, 'garden': 1300, 'card': 1320}


def bg(c, name, t, pal=None, night=False, door=0.0):
    pal = pal or {}
    name = name if name in FLOOR else 'room'
    if name == 'room': _room(c, t, pal, night)
    elif name == 'palace': _palace(c, t, pal)
    elif name == 'house': _house(c, t, pal, night, door)
    elif name == 'street': _street(c, t, pal, night)
    elif name == 'market': _market(c, t, pal)
    elif name == 'desert': _desert(c, t, pal, night)
    elif name == 'sea': _sea(c, t, pal)
    elif name == 'garden': _garden(c, t, pal)
    elif name == 'card': _card(c, t, pal)


def _sky(c, night, pal, h=1300, t=0.0):
    g = cairo.LinearGradient(0, 0, 0, h)
    if night:
        g.add_color_stop_rgb(0, *hexc('#0b1030')); g.add_color_stop_rgb(1, *hexc('#2c2f6b'))
    else:
        g.add_color_stop_rgb(0, *hexc(pal.get('sky', '#7fc4ec'))); g.add_color_stop_rgb(1, *hexc('#d8f0fb'))
    c.rectangle(0, 0, W, H); c.set_source(g); c.fill()
    if night:
        rnd = random.Random(3)
        for i in range(40):
            sparkle(c, rnd.random() * W, rnd.random() * 700, 6 + rnd.random() * 8, .4 + .5 * (0.5 + 0.5 * math.sin(t * 2 + i)))
        circ(c, 820, 260, 80); c.set_source_rgb(*hexc('#fff3c4')); c.fill()
        circ(c, 850, 240, 72); c.set_source_rgb(*hexc('#141a44')); c.fill()
    else:
        circ(c, 860, 230, 90); c.set_source_rgb(*hexc('#ffe27a')); c.fill()
        for i, (cx, cy) in enumerate([(200, 260), (620, 180)]):
            cloud(c, cx + 15 * math.sin(t * .5 + i), cy, 240, 90, (1, 1, 1), 0, seed=i)


def _room(c, t, pal, night):
    w1 = hexc(pal.get('wall_top', '#7a4f5f')); w2 = hexc(pal.get('wall_bottom', '#c88a68'))
    g = cairo.LinearGradient(0, 0, 0, 1300); g.add_color_stop_rgb(0, *w1); g.add_color_stop_rgb(1, *w2)
    c.rectangle(0, 0, W, 1300); c.set_source(g); c.fill()
    c.set_source_rgba(1, 1, 1, .05)
    for i in range(0, W + 120, 120):
        for j in range(60, 1300, 120): circ(c, i + (60 if (j // 120) % 2 else 0), j, 10); c.fill()
    fl = hexc(pal.get('floor', '#6a4430'))
    c.rectangle(0, 1240, W, 680); c.set_source_rgb(*fl); c.fill()
    c.rectangle(0, 1230, W, 22); c.set_source_rgb(*mix(fl, (0, 0, 0), .3)); c.fill()
    for i in range(-200, W + 200, 160):
        c.move_to(i, 1252); c.line_to(i - 90, 1920); c.set_source_rgba(0, 0, 0, .15); _lw(c, 4); c.stroke()
    ell(c, 540, 1370, 470, 90); fs(c, hexc(pal.get('rug', '#a33a3a')), 6)
    ell(c, 540, 1370, 400, 64); c.set_source_rgba(1, .85, .4, .5); _lw(c, 5); c.stroke()
    rr(c, 120, 300, 300, 380, 16); fs(c, hexc('#5a3624'), 8)
    c.rectangle(140, 320, 260, 340); c.set_source_rgb(*hexc('#14183a' if night else '#8fd0f0')); c.fill()
    circ(c, 330, 400, 44); c.set_source_rgb(*hexc('#fff3c4' if night else '#ffe27a')); c.fill()
    if night:
        for sx, sy in [(180, 360), (240, 470), (190, 560), (350, 590), (290, 520)]:
            sparkle(c, sx, sy, 10, .5 + .5 * math.sin(t * 3 + sx))
    c.rectangle(266, 320, 10, 340); c.rectangle(140, 485, 260, 10); c.set_source_rgb(*hexc('#5a3624')); c.fill()
    rr(c, 600, 330, 220, 170, 10); fs(c, hexc('#c9a24a'), 6); c.rectangle(625, 355, 170, 120); c.set_source_rgb(*hexc('#6fa7c8')); c.fill()
    c.move_to(625, 475); c.line_to(690, 400); c.line_to(740, 450); c.line_to(795, 390); c.line_to(795, 475); c.close_path(); c.set_source_rgb(*hexc('#4f8a54')); c.fill()
    if night:
        g = cairo.RadialGradient(960, 820, 10, 960, 820, 420); g.add_color_stop_rgba(0, 1, .85, .5, .45); g.add_color_stop_rgba(1, 1, .85, .5, 0)
        c.rectangle(0, 0, W, 1300); c.set_source(g); c.fill()
    rr(c, 900, 1000, 130, 24, 6); fs(c, hexc('#5b3a26')); rr(c, 950, 1020, 30, 220, 6); fs(c, hexc('#5b3a26'))
    c.move_to(960, 1000); c.line_to(960, 860); c.set_source_rgb(*INK); _lw(c, 6); c.stroke()
    c.new_path(); c.move_to(900, 870); c.line_to(1020, 870); c.line_to(990, 770); c.line_to(930, 770); c.close_path(); fs(c, hexc('#f5d27a'))


def _palace(c, t, pal):
    g = cairo.LinearGradient(0, 0, 0, 1300); g.add_color_stop_rgb(0, *hexc(pal.get('wall_top', '#2f4f6f'))); g.add_color_stop_rgb(1, *hexc(pal.get('wall_bottom', '#6a8fb0')))
    c.rectangle(0, 0, W, 1300); c.set_source(g); c.fill()
    for x in (60, 380, 700, 1020):
        c.new_path(); c.move_to(x - 120, 1240); c.line_to(x - 120, 520); c.curve_to(x - 120, 300, x + 120, 300, x + 120, 520); c.line_to(x + 120, 1240); c.close_path()
        c.set_source_rgba(0, 0, 0, .18); c.fill()
    for x in (220, 540, 860):
        rr(c, x - 34, 380, 68, 860, 10); fs(c, hexc('#e8dcc0'), 5)
        rr(c, x - 50, 360, 100, 30, 6); fs(c, hexc('#d9a441'), 4)
    c.rectangle(0, 1240, W, 680); c.set_source_rgb(*hexc(pal.get('floor', '#c9b089'))); c.fill()
    for i in range(0, W, 90):
        for j in range(1250, 1920, 90):
            if (i // 90 + j // 90) % 2: c.rectangle(i, j, 90, 90)
    c.set_source_rgba(0, 0, 0, .08); c.fill()
    rr(c, 240, 1290, 600, 200, 20); fs(c, hexc(pal.get('rug', '#8e2b3a')), 6)


def _house(c, t, pal, night, door):
    _sky(c, night, pal, t=t)
    c.rectangle(0, 1280, W, 640); c.set_source_rgb(*hexc('#1d3a2c' if night else '#5fa86b')); c.fill()
    c.rectangle(420, 700, 560, 590); fs(c, hexc(pal.get('house', '#c9a27a')), 7)
    c.new_path(); c.move_to(380, 720); c.line_to(700, 470); c.line_to(1020, 720); c.close_path(); fs(c, hexc('#8a3b2e'), 7)
    rr(c, 780, 820, 150, 150, 8); fs(c, hexc('#ffd77a' if night else '#8fd0f0'), 6)
    c.rectangle(851, 820, 8, 150); c.rectangle(780, 891, 150, 8); c.set_source_rgb(*INK); c.fill()
    c.rectangle(540, 990, 170, 300); fs(c, hexc('#120c10'), 6)
    dw = 170 * (1 - 0.8 * max(0, min(1, door)))
    c.rectangle(540, 990, dw, 300); fs(c, hexc('#6b3f26'), 6)
    circ(c, 540 + dw - 22, 1150, 9); fs(c, hexc('#e8c25a'), 3)
    for bx in (380, 1010): cloud(c, bx, 1270, 170, 110, hexc('#2e6a45'), 4, seed=bx)


def _street(c, t, pal, night):
    _sky(c, night, pal, t=t)
    cols = ['#d9b38c', '#c98a68', '#e0c9a6', '#b88a6a']
    for i, x in enumerate((-40, 260, 560, 860)):
        hgt = 560 + (i % 2) * 140
        c.rectangle(x, 1240 - hgt, 300, hgt); fs(c, hexc(cols[i]), 6)
        for wy in range(1240 - hgt + 60, 1140, 150):
            for wx in (x + 50, x + 170):
                rr(c, wx, wy, 80, 90, 8); fs(c, hexc('#ffd77a' if night else '#5a7f99'), 4)
    c.rectangle(0, 1240, W, 680); c.set_source_rgb(*hexc('#8a8478')); c.fill()
    c.rectangle(0, 1240, W, 30); c.set_source_rgb(*hexc('#b8b0a0')); c.fill()


def _market(c, t, pal):
    _sky(c, False, pal, t=t)
    c.rectangle(0, 700, W, 600); c.set_source_rgb(*hexc('#d9b38c')); c.fill()
    awn = ['#c0392b', '#2e86c1', '#d4ac0d', '#239b56']
    for i, x in enumerate((0, 280, 560, 840)):
        c.rectangle(x + 20, 900, 220, 340); fs(c, hexc('#8a5a3c'), 5)
        for k in range(5):
            c.rectangle(x + k * 48, 820, 48, 90); c.set_source_rgb(*(hexc(awn[i]) if k % 2 == 0 else (1, 1, 1))); c.fill()
        c.rectangle(x, 820, 240, 90); c.set_source_rgb(*INK); _lw(c, 5); c.stroke()
        for k in range(4): circ(c, x + 60 + k * 40, 1110, 18); fs(c, hexc(['#e67e22', '#c0392b', '#f1c40f', '#27ae60'][k]), 3)
    c.rectangle(0, 1240, W, 680); c.set_source_rgb(*hexc('#c9a27a')); c.fill()


def _desert(c, t, pal, night):
    _sky(c, night, pal, t=t)
    for i, (y0, col) in enumerate([(1000, '#e8c38a'), (1120, '#d9a95f'), (1240, '#c98f48')]):
        c.new_path(); c.move_to(0, H)
        for x in range(0, W + 41, 40): c.line_to(x, y0 + 40 * math.sin(x * 0.006 + i * 2))
        c.line_to(W, H); c.close_path(); c.set_source_rgb(*hexc(col)); c.fill()
    prop(c, 'palm', 900, 1180, 0.9)


def _garden(c, t, pal):
    _sky(c, False, pal, t=t)
    c.rectangle(0, 1100, W, 820); c.set_source_rgb(*hexc('#6dbb6a')); c.fill()
    for x in (80, 300, 820, 1000):
        limb(c, [(x, 1150), (x, 900)], 30, hexc('#8a5a3c')); cloud(c, x, 820, 220, 200, hexc('#3e8a4f'), 4, seed=x)
    for i in range(14):
        circ(c, 60 + i * 75, 1260 + 30 * (i % 2), 14); fs(c, hexc(['#f39c12', '#e84393', '#fdcb6e'][i % 3]), 3)


def _sea(c, t, pal):
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *hexc('#4a5a8a')); g.add_color_stop_rgb(.55, *hexc('#8aa3c8')); g.add_color_stop_rgb(1, *hexc('#8aa3c8'))
    c.rectangle(0, 0, W, H); c.set_source(g); c.fill()
    for i, (cx, cy) in enumerate([(200, 300), (800, 220), (520, 420)]):
        cloud(c, cx + 20 * math.sin(t + i), cy, 260, 110, hexc('#5f6c94'), 4, seed=i)
    waves(c, t, 1050, hexc('#2c5f9e'), 30, 0)


def waves(c, t, y0, col, amp, ph, k=0.012):
    c.new_path(); c.move_to(0, H)
    for x in range(0, W + 21, 20):
        c.line_to(x, y0 + amp * math.sin(x * k + t * 2.2 + ph) + amp * 0.4 * math.sin(x * k * 2.3 - t * 1.7))
    c.line_to(W, H); c.close_path(); fs(c, col, 6)


def _card(c, t, pal):
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *hexc(pal.get('card_top', '#0f1b1e'))); g.add_color_stop_rgb(1, *hexc(pal.get('card_bottom', '#1f3a3f')))
    c.rectangle(0, 0, W, H); c.set_source(g); c.fill()
    g = cairo.RadialGradient(540, 760, 20, 540, 760, 620); g.add_color_stop_rgba(0, 1, .8, .45, .28); g.add_color_stop_rgba(1, 1, .8, .45, 0)
    c.rectangle(0, 0, W, H); c.set_source(g); c.fill()
    rnd = random.Random(9)
    for i in range(24):
        sparkle(c, rnd.random() * W, rnd.random() * 1300, 5 + rnd.random() * 6, .25 + .35 * (0.5 + 0.5 * math.sin(t * 1.5 + i)))
    ell(c, 540, 1330, 380, 60); c.set_source_rgba(0, 0, 0, .25); c.fill()
