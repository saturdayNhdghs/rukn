"""Sound design, made from scratch (no downloads): ambience per place, whooshes on cuts,
impacts, door, wind, birds, waves, city. Mixed under the voice with automatic ducking."""
import math, os, subprocess
import numpy as np

SR = 44100
rng = np.random.default_rng(7)


def _noise(n): return rng.standard_normal(n).astype(np.float32)


def _lp(x, a):   # one-pole low-pass, a in (0,1): smaller = darker
    from scipy.signal import lfilter
    return lfilter([a], [1, a - 1], x).astype(np.float32)


def _bp(x, lo, hi):
    from scipy.signal import butter, sosfilt
    sos = butter(2, [lo / (SR / 2), min(hi / (SR / 2), 0.99)], btype='band', output='sos')
    return sosfilt(sos, x).astype(np.float32)


def _env(n, att, rel):
    a = int(att * SR); r = int(rel * SR); e = np.ones(n, np.float32)
    if a: e[:a] = np.linspace(0, 1, a) ** 2
    if r: e[-r:] *= np.linspace(1, 0, r) ** 2
    return e


def _norm(x, peak=0.9):
    m = np.abs(x).max() or 1; return x / m * peak


# ---------------------------------------------------------------- one-shots
def whoosh(d=0.55):
    n = int(d * SR); x = _noise(n); t = np.linspace(0, 1, n)
    from scipy.signal import butter, sosfilt
    out = np.zeros(n, np.float32); step = 1024
    for i in range(0, n, step):   # sweeping band-pass
        f = 300 + 3200 * math.sin(math.pi * min(i / n, 1)) ** 1.5
        sos = butter(2, [f * 0.6 / (SR / 2), min(f * 1.5 / (SR / 2), 0.99)], btype='band', output='sos')
        out[i:i + step] = sosfilt(sos, x[i:i + step])
    e = np.sin(np.pi * t) ** 2
    return _norm(out * e, 0.5)


def impact(d=1.2):
    n = int(d * SR); t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * (55 * t - 18 * t ** 2)) * np.exp(-t * 4)
    click = _lp(_noise(n), 0.25) * np.exp(-t * 40)
    return _norm(boom * 0.9 + click * 0.6, 0.85)


def riser(d=1.0):
    n = int(d * SR); t = np.linspace(0, 1, n)
    x = _bp(_noise(n), 800, 7000) * t ** 2
    tone = np.sin(2 * np.pi * np.cumsum(200 + 900 * t ** 2) / SR) * 0.2 * t ** 3
    return _norm(x + tone, 0.4)


def door(d=1.4):
    n = int(d * SR); t = np.arange(n) / SR
    f = 380 + 160 * np.sin(2 * np.pi * 1.7 * t) + 60 * np.sin(2 * np.pi * 7 * t)
    creak = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (0.5 + 0.5 * np.sin(2 * np.pi * 23 * t))
    creak = _bp(creak.astype(np.float32), 300, 2500) * _env(n, 0.05, 0.3)
    thud = np.sin(2 * np.pi * 70 * t) * np.exp(-np.maximum(t - (d - 0.25), 0) * 30) * (t > d - 0.25)
    return _norm(creak * 0.6 + thud * 0.8, 0.6)


def pop(d=0.18):
    n = int(d * SR); t = np.arange(n) / SR
    return _norm(np.sin(2 * np.pi * (900 - 2500 * t) * t) * np.exp(-t * 30), 0.35)


def sparkle(d=0.9):
    n = int(d * SR); t = np.arange(n) / SR; out = np.zeros(n, np.float32)
    for k, f in enumerate((1568, 2093, 2637, 3136)):
        s = int(k * 0.08 * SR); tt = t[: n - s]
        out[s:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6)
    return _norm(out, 0.25)


# ---------------------------------------------------------------- beds (ambience)
def bed(kind, d):
    n = int(d * SR) + 1; t = np.arange(n) / SR
    if kind == 'desert':     # wind gusts
        w = _bp(_noise(n), 150, 1200); g = 0.55 + 0.45 * np.sin(2 * np.pi * 0.11 * t + 1) * np.sin(2 * np.pi * 0.037 * t)
        x = w * g
    elif kind == 'city':     # traffic rumble, passing cars, far horns, crowd murmur
        x = _lp(_noise(n), 0.02) * 2.5
        for k in range(int(d / 6) + 1):
            c = rng.uniform(0, d); w = rng.uniform(2.5, 4.5)
            m = np.exp(-((t - c) / (w / 3)) ** 2)
            x += _bp(_noise(n), 120, 900) * m * 0.8
        x += _bp(_noise(n), 300, 2500) * 0.18 * (0.7 + 0.3 * np.sin(2 * np.pi * 0.2 * t))
        for k in range(int(d / 15)):
            c = rng.uniform(1, max(d - 1, 1)); h = (t > c) & (t < c + 0.35)
            x += h * (np.sign(np.sin(2 * np.pi * 410 * t)) + np.sign(np.sin(2 * np.pi * 520 * t))) * 0.04
    elif kind == 'market':
        x = _bp(_noise(n), 250, 3000) * 0.5 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t)) + _lp(_noise(n), 0.03)
    elif kind == 'sea':
        x = _bp(_noise(n), 100, 2500) * (0.3 + 0.7 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 6.5)) ** 3)
    elif kind == 'garden':   # soft wind + bird chirps
        x = _bp(_noise(n), 200, 900) * 0.35
        for k in range(int(d / 2.5)):
            c = rng.uniform(0, max(d - 0.6, 0.1)); s = int(c * SR); L = int(0.25 * SR)
            tt = np.arange(min(L, n - s)) / SR; f0 = rng.uniform(2800, 4200)
            x[s:s + len(tt)] += np.sin(2 * np.pi * (f0 + 900 * np.sin(2 * np.pi * 18 * tt)) * tt) * np.exp(-tt * 14) * 0.5
    elif kind == 'night':    # crickets
        x = _bp(_noise(n), 200, 700) * 0.2
        ch = (np.sin(2 * np.pi * 4500 * t) * (np.sin(2 * np.pi * 28 * t) > 0.6) * (np.sin(2 * np.pi * 0.8 * t) > -0.2))
        x += ch.astype(np.float32) * 0.12
    else:                    # room tone
        x = _lp(_noise(n), 0.05) * 0.6
    return _norm(x.astype(np.float32), 0.35)


# ---------------------------------------------------------------- professional sound library (CC0, wyzowl/sfx-kit)
KIT_URL = 'https://github.com/wyzowl/sfx-kit'
_KIT = {'dir': None, 'index': None, 'cache': {}}


def kit():
    """Download the CC0 sound library once per run (about 120 MB). Returns its index, or None to use the built-in sounds."""
    if _KIT['index'] is not None: return _KIT['index'] or None
    import json
    d = os.environ.get('SFX_KIT') or os.path.join(os.path.expanduser('~'), '.cache', 'sfx-kit')
    try:
        if not os.path.exists(os.path.join(d, 'sounds.json')):
            subprocess.run(['git', 'clone', '-q', '--depth', '1', KIT_URL, d], check=True, timeout=240)
        idx = {x['id']: x for x in json.load(open(os.path.join(d, 'sounds.json')))['sounds']}
        _KIT.update(dir=d, index=idx); print(f'sound library ready: {len(idx)} sounds')
    except Exception as e:
        print('sound library not available, using built-in sounds:', e); _KIT['index'] = {}
    return _KIT['index'] or None


def kit_sound(sid):
    """(samples, sync_seconds, gain) for a library sound, loudness matched for use under a voice."""
    idx = kit()
    if not idx or sid not in idx: return None
    if sid in _KIT['cache']: return _KIT['cache'][sid]
    info = idx[sid]; path = os.path.join(_KIT['dir'], info['file'])
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    lufs = float(((info.get('level') or {}).get('lufs')) or -20)
    gain = 10 ** ((-21 - lufs) / 20)   # bring every sound to about -21 LUFS before the scene gain
    res = (x, float((info.get('sync') or {}).get('at') or 0), gain)
    _KIT['cache'][sid] = res
    return res


AMB = {'desert': 'desert', 'street': 'city', 'market': 'market', 'house': 'city', 'sea': 'sea', 'garden': 'garden',
       'room': 'room', 'palace': 'room', 'city': 'city'}
LEVEL = {'desert': 0.16, 'city': 0.14, 'market': 0.13, 'sea': 0.17, 'garden': 0.13, 'room': 0.06, 'night': 0.10}


def build(scenes, story_dur, intro, total, out_wav, world=None, level='light'):
    """scenes: [(t0, t1, scene_dict)] in story time. Returns path of the effects track (same length as the video)."""
    n = int(total * SR) + SR; mix = np.zeros(n, np.float32)

    master = {'off': 0.0, 'light': 0.32, 'normal': 0.6}.get(level, 0.32)
    light = level != 'normal'

    def put(x, at, gain):
        s = int(max(at, 0) * SR); e = min(n, s + len(x))
        if e > s: mix[s:e] += x[: e - s] * gain * master

    def hit(sid, at, gain=1.0, fallback=None):
        """Place a library sound so its sync point lands exactly on `at`."""
        k = kit_sound(sid)
        if k: x, sync, g = k; put(x, at - sync, g * gain)
        elif fallback is not None: put(fallback, at, gain * 0.6)

    for i, (t0, t1, sc) in enumerate(scenes):
        d = t1 - t0 + 0.6
        kind = 'night' if sc.get('night') and sc.get('bg') not in ('room', 'palace') else AMB.get(world if world == 'city' and sc.get('bg') in ('street', 'house', 'market') else sc.get('bg', 'room'), 'room')
        b = bed(kind, d) * _env(int(d * SR) + 1, 0.3, 0.5)
        put(b, intro + t0 - 0.2, LEVEL.get(kind, 0.1) * (0.45 if light else 0.75))
        T0 = intro + t0; dur = t1 - t0
        if i == 0: hit('boom-hit-soft', T0 + 0.05, 0.35)
        elif not light or i % 2 == 0 or sc.get('dream'): hit('whoosh-medium-soft', T0, 0.5, whoosh())   # light: a soft whoosh on every other cut
        for e in sc.get('effects') or []:
            at = T0 + float(e.get('at', 0) or 0) * dur; ty = e.get('type')
            if ty in ('shake', 'fight'): hit('impact-medium-firm' if light else 'impact-deep-hard', at, 0.7, impact())
            elif ty == 'flash': hit('cinematic-drum-big', at, 0.55, impact(0.8)) if light else (hit('riser-2s-soft', at, 0.6, riser()), hit('cinematic-drum-big', at, 0.7))
            elif ty == 'door_open': hit('foley-wood-touch', at, 0.6, door())
        if not light:
            for p in sc.get('props') or []:
                at = T0 + float(p.get('at', 0) or 0) * dur; ty = p.get('type')
                if ty in ('thought', 'speech'): hit('pop-medium-bubble', at, 0.5, pop())
                elif ty in ('coins', 'money_bag', 'chest'): hit('money-coins-pour', at, 0.5, sparkle())
                elif ty in ('star', 'heart', 'key', 'crown'): hit('shimmer-medium-sparkle', at, 0.5, sparkle())
        for x in (sc.get('sfx') or [])[: 1 if light else 3]:   # the director's chosen sound for this moment
            hit(x.get('id'), T0 + float(x.get('at', 0) or 0) * dur, 0.7)
    if total - (intro + story_dur) > 1: hit('shimmer-long-soft', intro + story_dur + 0.2, 0.4)
    if master == 0: mix[:] = 0
    import wave
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out_wav, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    return out_wav


def mix_under(voice_wav, fx_wav, out_wav):
    """Voice on top; effects duck automatically when someone speaks."""
    fc = ('[1:a]aformat=channel_layouts=stereo,volume=1.0[fx];[0:a]asplit=2[v][sc];'
          '[fx][sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=500[fxd];'
          '[v][fxd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', voice_wav, '-i', fx_wav, '-filter_complex', fc, '-map', '[out]', out_wav], check=True)
    return out_wav
