"""Cartoon-3D engine («كرتون ثلاثي الأبعاد»): flat bean-head cartoon cards acting in an inked, painted 3D world.

The world, cameras and characters are drawn by three.js in headless Chromium (engine/toon3d/, no GPU needed).
This file turns the planner's scenes (timed to the voice) into plan.json for the page, renders the story frames
(in parallel workers), and puts them into the normal ركن هادئ video (intro, captions, outro, sound).
Look and ink from the cartoon-short kit, built on github.com/mromidev/claude-animated-shorts (MIT).
"""
import base64, functools, glob, hashlib, http.server, json, math, os, shutil, subprocess, sys, tempfile, threading, time
import numpy as np

from . import render as R2, progress as checkpoints

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'toon3d')
FPS = R2.FPS
SETS = ('room', 'palace', 'house', 'street', 'market', 'desert', 'sea', 'garden')
PROPS3D = {'throne', 'table', 'chest', 'coins', 'money_bag', 'sack', 'tea', 'food', 'book', 'scroll', 'lamp', 'door', 'palm', 'phone', 'key'}
SMALL = {'coins', 'money_bag', 'tea', 'food', 'book', 'scroll', 'phone', 'key'}
BUBBLES = {'speech', 'thought', 'question', 'exclaim', 'hearts', 'dizzy', 'sweat'}
SPREAD = 3.6


def _seed(s):
    return int(hashlib.md5(str(s).encode()).hexdigest()[:6], 16) % 60 + 3


def _type_scale(t):
    return 0.78 if t in ('boy', 'girl') else 1.04 if t == 'big_man' else 0.95 if t == 'old_woman' else 1.0


def stage_plan(rr, plan, w=1080, h=1920):
    """The planner's scenes -> the page's shots (frames, cameras, actors, props, bubbles, effects, who talks when)."""
    fr = lambda t: int(round(t * FPS))
    chars = {}
    plan = getattr(rr, 'plan', plan)
    for cid, c in (plan.get('characters') or {}).items():
        t = c.get('type', 'man')
        O = {k: c.get(k) for k in ('type', 'skin', 'top', 'bottom', 'pattern', 'head', 'head_color') if c.get(k) not in (None, '')}
        O['extras'] = [x for x in (c.get('extras') or []) if x in ('mask', 'beard', 'mustache', 'glasses', 'crown', 'bandage')]
        if t == 'light' or c.get('light'): O['type'] = 'man'
        if O.get('type') not in ('man', 'big_man', 'old_man', 'woman', 'old_woman', 'boy', 'girl'): O['type'] = 'man'
        chars[cid] = {'O': O, 'light': t == 'light' or bool(c.get('light')), 'seed': _seed(cid), 'scale': _type_scale(O['type'])}
    segs = rr.segs; speakers = rr.speakers
    shots = []
    prev_dream = False
    for si, (t0, t1, sc) in enumerate(rr.scenes):
        a, b = fr(t0), max(fr(t0) + 6, fr(t1) - 1)
        span = max(1, b - a)
        at = lambda u: a + int(round(min(max(float(u or 0), 0), 1) * span))
        bg = sc.get('bg') if sc.get('bg') in SETS else 'room'
        shot = {'a': a, 'b': b, 'set': bg, 'time': 'night' if sc.get('night') else 'day', 'dream': bool(sc.get('dream')),
                'cam': sc.get('camera') if sc.get('camera') in ('wide', 'close', 'two', 'pan') else 'wide', 'focus': sc.get('focus'),
                'actors': [], 'changes': [], 'props': [], 'props3d': [], 'bubbles': [], 'fx': [], 'speakers': []}
        if sc.get('earth_only'):
            shot['cut'] = True
        elif shot['dream'] != prev_dream:
            shot['flashIn'] = True
        prev_dream = shot['dream']
        if 'dialogue' in sc:
            shot.update(directed=True, cut=bool(sc.get('cut')))
        acts = [x for x in (sc.get('actors') or []) if x.get('id') in chars]
        for x in acts:
            A = {k: x.get(k) for k in ('id', 'x', 'move', 'pose', 'seat', 'facing', 'arms', 'expr', 'enter', 'exit', 'copies', 'scale', 'mount', 'act', 'hide') if x.get(k) is not None}
            ex = [e for e in (x.get('extras') or []) if e in ('sweat', 'tear', 'bandage')]
            if ex: A['extras'] = ex
            if isinstance(A.get('x'), list) and len(A['x']) == 2: A['x'] = [float(A['x'][0]), float(A['x'][1])]
            else: A['x'] = float(A.get('x', 0.5)) if not isinstance(A.get('x'), list) else 0.5
            if A.get('enter') == 'none': A.pop('enter')
            if A.get('exit') == 'none': A.pop('exit')
            shot['actors'].append(A)
        # seats: a stool or cushion under sitting people; the throne goes behind the one who sits on it
        throne = next((p for p in (sc.get('props') or []) if p.get('type') == 'throne' and not p.get('on')), None)
        for i, A in enumerate(shot['actors']):
            if A.get('pose') != 'sit': continue
            X = ((A['x'][0] if isinstance(A['x'], list) else A['x']) - 0.5) * SPREAD
            Z = 0 if len(shot['actors']) <= 1 else [0.25, -0.45, 0.55, -0.85, 0.05][i % 5]
            if throne is not None and abs(float(throne.get('x', 0.5)) - (A['x'] if not isinstance(A['x'], list) else A['x'][0])) < 0.3:
                throne['_used'] = True; A['seatY'] = 0.52
                shot['props3d'].append({'type': 'throne', 'x': X, 'y': 0, 'z': Z - 0.58, 's': 1.0, 'a': a, 'b': b})
            elif A.get('seat') in ('chair', 'stool'):
                A['seatY'] = 0.4; shot['props3d'].append({'type': 'stool', 'x': X, 'y': 0, 'z': Z - 0.12, 's': 1.0, 'a': a, 'b': b})
            elif A.get('seat') == 'cushion' or bg in ('room', 'desert'):
                A['seatY'] = 0.08; shot['props3d'].append({'type': 'cushion', 'x': X, 'y': 0, 'z': Z - 0.05, 's': 1.0, 'a': a, 'b': b})
        for c in sc.get('changes') or []:
            C = {k: v for k, v in c.items() if k != 'at'}
            C['f'] = at(c.get('at', 0))
            if C.get('camera') and C['camera'] not in ('wide', 'close', 'two', 'pan'): C['camera'] = 'wide'
            shot['changes'].append(C)
        has_table = any(p.get('type') == 'table' and not p.get('on') for p in sc.get('props') or [])
        table_x = next((float(p.get('x', 0.5)) for p in sc.get('props') or [] if p.get('type') == 'table' and not p.get('on')), 0.5)
        for p in sc.get('props') or []:
            typ = p.get('type'); pa, pb = at(p.get('at', 0)), at(p.get('until', 1)) if p.get('until') is not None else b
            if p.get('on') or typ in BUBBLES:
                if typ in BUBBLES and p.get('on') in chars:
                    shot['bubbles'].append({'kind': typ, 'on': p['on'], 'a': pa, 'b': (min(b, pb - 1) if shot.get('directed') and typ == 'speech' else max(pb, pa + 24)), 'icon': p.get('icon') or 'idea', 'text': (p.get('text') or '')[:40]})
                continue
            if typ == 'throne' and p.get('_used'): continue
            x = float(p.get('x', 0.5))
            if typ in PROPS3D:
                X = (x - 0.5) * SPREAD
                if typ in SMALL and has_table and typ != 'money_bag':
                    shot['props3d'].append({'type': typ, 'x': (table_x - 0.5) * SPREAD + (x - table_x) * 0.6, 'y': 0.79, 'z': -0.95, 's': 1.0, 'a': pa, 'b': pb})
                else:
                    z = {'throne': -1.0, 'table': -0.95, 'chest': -0.6, 'door': -2.0, 'palm': -2.8, 'lamp': -0.9}.get(typ, 0.55)
                    s = float(p.get('scale') or 1) * (1.7 if typ in SMALL else 1.0)
                    y = 0.0 if p.get('y') is None or typ not in ('lamp', 'key', 'phone', 'scroll', 'book', 'coins') else (1 - float(p['y'])) * 2.0
                    shot['props3d'].append({'type': typ, 'x': X, 'y': y, 'z': z, 's': s, 'a': pa, 'b': pb})
            else:
                shot['props'].append({'type': typ, 'x': x, 'y': p.get('y'), 'a': pa, 'b': pb, 's': float(p.get('scale') or 1)})
        for e in sc.get('effects') or []:
            typ = e.get('type')
            if typ not in ('shake', 'fight', 'flash', 'rain', 'door_open'): continue
            E = {'type': typ, 'a': at(e.get('at', 0)), 'b': at(e.get('until', 1)) if e.get('until') is not None else b}
            if typ == 'fight': E['x'] = float(e.get('x', 0.5)); E['ids'] = [i for i in e.get('ids') or [] if i in chars]
            shot['fx'].append(E)
        # who is talking, from the transcript segments and the planner's speaker list
        if sc.get('offscreen'):
            shots.append(shot)
            continue
        if 'dialogue' in sc:
            # Exclusive ends prevent two mouths from moving on a change of speaker.
            previous = a - 1
            for turn in sc['dialogue']:
                lo, hi = max(a, previous + 1, fr(turn['start'])), min(b, fr(turn['end']) - 1)
                if lo <= hi and turn['who'] in chars:
                    shot['speakers'].append({'id': turn['who'], 'a': lo, 'b': hi})
                    previous = hi
            shots.append(shot)
            continue
        for i, s in enumerate(segs):
            spk = speakers[i] if i < len(speakers) else 'narrator'
            if spk not in chars: continue
            if sc.get('earth_only') and spk not in {x['id'] for x in acts}: continue
            sa, sb = fr(s['start']), fr(s['end'])
            if sb < a or sa > b: continue
            for wd in (s.get('words') or [{'start': s['start'], 'end': s['end']}]):
                wa, wb = fr(wd['start']), fr(wd['end'])
                if wb >= a and wa <= b: shot['speakers'].append({'id': spk, 'a': max(a, wa - 1), 'b': min(b, wb + 1)})
        # merge word intervals that touch
        sp = sorted(shot['speakers'], key=lambda z: (z['id'], z['a'])); merged = []
        for z in sp:
            if merged and merged[-1]['id'] == z['id'] and z['a'] <= merged[-1]['b'] + 4: merged[-1]['b'] = max(merged[-1]['b'], z['b'])
            else: merged.append(dict(z))
        shot['speakers'] = merged
        shots.append(shot)
    total = fr(rr.story_dur)
    if shots: shots[-1]['b'] = max(shots[-1]['b'], total - 1)
    # mouth openness for every story frame (from the voice envelope), one digit per frame
    mouth = ''.join(str(int(min(9, max(0, rr.mouth(f / FPS + rr.intro, True) * 9)))) for f in range(total))
    return {'w': w, 'h': h, 'fps': FPS, 'total': total, 'chars': chars, 'shots': shots, 'mouth': mouth}


def web_dir(dst):
    """Copy the page and build toon.js (Pen library + our cast in one module scope)."""
    if os.path.exists(dst): shutil.rmtree(dst)
    shutil.copytree(WEB, dst)
    with open(os.path.join(dst, 'toon.js'), 'w', encoding='utf-8') as f:
        f.write(open(os.path.join(WEB, 'toonbase.js'), encoding='utf-8').read())
        f.write('\n')
        f.write(open(os.path.join(WEB, 'cast.js'), encoding='utf-8').read())
    return dst


def _can_launch():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch(args=ARGS).close()
        return True
    except Exception as e:
        print('chromium not ready:', str(e)[:200], flush=True)
        return False


def ensure_browser():
    try:
        from playwright.sync_api import sync_playwright  # noqa
    except ImportError:
        print('installing playwright…', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'playwright'], check=True)
    if not _can_launch():
        print('installing chromium…', flush=True)
        subprocess.run([sys.executable, '-m', 'playwright', 'install', '--with-deps', 'chromium'], check=True)


# Linux runners often have a much faster Mesa renderer. Keep SwiftShader for
# machines without EGL and for retrying a worker after a graphics failure.
EGL_ARGS = ['--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist']
ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store'); super().end_headers()


def _open_page(playwright, url, errors, portable):
    options = [ARGS] if portable or not sys.platform.startswith('linux') else [EGL_ARGS, ARGS]
    for args in options:
        browser = None
        try:
            browser = playwright.chromium.launch(args=args)
            page = browser.new_page(viewport={'width': 1080, 'height': 1920})
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda m: m.type == 'error' and errors.append(m.text))
            page.goto(url)
            if args == EGL_ARGS and not page.evaluate("!!document.createElement('canvas').getContext('webgl2')"):
                raise RuntimeError('no WebGL2 context')
            page.wait_for_function('window.ready || window.err', timeout=60000 if args == EGL_ARGS else 240000)
            err = page.evaluate('window.err || null')
            if err:
                raise RuntimeError(f'toon3d page error: {err} {errors[-3:]}')
            return browser, page
        except Exception as exc:
            if browser:
                browser.close()
            if args == ARGS:
                raise
            print('toon3d: EGL unavailable, switching to SwiftShader:', str(exc)[:150], flush=True)


def render_frames(web, out, frames, quality=0.93, log=None, portable=False):
    """Render the listed frames of the page in web/ to out/f0000.jpg… (one browser)."""
    from playwright.sync_api import sync_playwright
    os.makedirs(out, exist_ok=True)
    H = functools.partial(_Quiet, directory=web)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    errs = []
    try:
        with sync_playwright() as p:
            url = f'http://127.0.0.1:{srv.server_port}/index.html'
            b, pg = _open_page(p, url, errs, portable)
            t0 = time.time()
            for n, f in enumerate(frames):
                path = os.path.join(out, f'f{f:05d}.jpg')
                if os.path.exists(path): continue
                d = pg.evaluate('''([f, q]) => {
                    window.renderFrame(f);
                    const c = document.getElementById("c"), d = c.toDataURL("image/jpeg", q);
                    if (c.getContext("webgl2").isContextLost() || d === "data:,") {
                        throw Error("WebGL context lost");
                    }
                    return d;
                }''', [f, quality])
                tmp = path + '.part'
                with open(tmp, 'wb') as fh: fh.write(base64.b64decode(d.split(',', 1)[1]))
                os.replace(tmp, path)
                if log: log(n + 1, len(frames), time.time() - t0)
            b.close()
    finally:
        srv.shutdown()
        srv.server_close()
    if errs and not os.listdir(out): raise RuntimeError('toon3d: ' + '; '.join(errs[:3]))
    return errs


def render_all(web, out, frames, workers=None, quality=0.93, progress=None):
    """Render the selected source frames and retry only missing files once."""
    if isinstance(frames, int):
        frames = list(range(frames))
    workers = workers or int(os.environ.get('TOON3D_WORKERS') or max(1, min(4, os.cpu_count() or 2)))
    os.makedirs(out, exist_ok=True)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    t0 = time.monotonic()
    total = len(frames)

    def pending():
        return [f for f in frames if not os.path.isfile(os.path.join(out, f'f{f:05d}.jpg'))]

    checkpoints.phase('draw', total - len(pending()), total)

    def report(done):
        checkpoints.phase('draw', done, total)
        print(f'  toon3d {done}/{total} frames, {(time.monotonic() - t0) / 60:.1f} min', flush=True)
        if progress:
            progress(done / max(total, 1))

    for attempt in range(2):
        todo = pending()
        if not todo:
            break
        if attempt:
            print(f'toon3d: retrying {len(todo)} frames on SwiftShader', flush=True)
        if workers <= 1 or len(todo) == 1:
            def log(n, count, dt):
                if n % 5 == 0:
                    checkpoints.phase('draw', total - count + n, total)
                if n % 60 == 0:
                    report(total - count + n)
            try:
                render_frames(web, out, todo, quality, log=log, portable=bool(attempt))
            except Exception:
                if attempt:
                    raise
            continue
        procs = []
        for i in range(min(workers, len(todo))):
            job = os.path.join(out, f'.job{i}.json')
            with open(job, 'w') as stream:
                json.dump({'web': web, 'out': out, 'frames': todo[i::workers], 'q': quality,
                           'portable': bool(attempt)}, stream)
            procs.append(subprocess.Popen([sys.executable, '-m', 'engine.toon3d', 'worker', job], cwd=root))
        last = sample = time.monotonic()
        while any(p.poll() is None for p in procs):
            time.sleep(1)
            if time.monotonic() - sample >= 10:
                sample = time.monotonic()
                done = total - len(pending())
                if sample - last >= 30:
                    report(done)
                    last = sample
                else:
                    checkpoints.phase('draw', done, total)
    missing = pending()
    if missing:
        raise RuntimeError(f'toon3d: {len(missing)} frames were not drawn')
    report(total)


def probe(web, out, total):
    """Measure steady frame cost separately from browser launch and shader compilation."""
    times = []
    sample = list(range(min(total, 4)))
    for portable in (False, True):
        try:
            render_frames(web, out, sample, log=lambda n, count, dt: times.append(dt), portable=portable)
            break
        except Exception:
            if portable:
                raise
            times.clear()
            shutil.rmtree(out, ignore_errors=True)
    if len(times) < 2:
        return 0
    return (times[-1] - times[0]) / (len(times) - 1)


def _source_frames(stage, step):
    """Keep exact shot/acting cues even when expensive animation is drawn on twos."""
    total = stage['total']
    if step == 1:
        return list(range(total))
    frames = set(range(0, total, step))
    frames.add(total - 1)
    for shot in stage['shots']:
        frames.add(shot['a'])
        frames.update(c['f'] for c in shot['changes'])
        for key in ('fx', 'props', 'props3d', 'bubbles'):
            frames.update(e['a'] for e in shot[key])
    return sorted(f for f in frames if 0 <= f < total)


class RendererToon(R2.Renderer):
    def prerender(self, tmp, progress=None):
        ensure_browser()
        web = web_dir(os.path.join(tmp, 'web'))
        budget = float((self.style or {}).get('budget_min', 150)) * 60
        workers = int(os.environ.get('TOON3D_WORKERS') or max(1, min(4, os.cpu_count() or 2)))
        st = stage_plan(self, self.plan)
        total = st['total']
        # Start with the smallest supported size. One warm measurement is enough
        # to choose a resolution without starting a browser for each candidate.
        plan_path = os.path.join(web, 'plan.json')
        def write_stage(w, h):
            st['w'], st['h'] = w, h
            with open(plan_path, 'w', encoding='utf-8') as stream:
                json.dump(st, stream, ensure_ascii=False)
        write_stage(720, 1280)
        pdir = os.path.join(tmp, 'probe')
        spf = probe(web, pdir, total)
        # CPU rendering already uses multiple cores inside a single browser.
        estimate = spf * total
        w, h = next(((w, h) for w, h in ((1080, 1920), (900, 1600))
                     if estimate * (w / 720) ** 2 * 1.15 <= budget), (720, 1280))
        step = 2 if estimate > budget * 1.1 else 1
        frames = _source_frames(st, step)
        print(f'toon3d: {w}x{h}, {len(frames)} drawings for {total} frames, '
              f'{spf:.2f}s per sample, {workers} workers', flush=True)
        self.frames_dir = os.path.join(tmp, 'frames')
        os.makedirs(self.frames_dir, exist_ok=True)
        if w == 720:
            for f in frames[:4]:
                src = os.path.join(pdir, f'f{f:05d}.jpg')
                if os.path.exists(src):
                    shutil.copy(src, self.frames_dir)
        else:
            write_stage(w, h)
        render_all(web, self.frames_dir, frames, workers, progress=progress)
        self.story_frames = total
        self.sources = list(range(total))
        if step == 2:
            drawn = set(frames)
            for i in range(1, total, 2):
                if i not in drawn:
                    self.sources[i] = i - 1
        self._cache = {}

    def story_img(self, T):
        import cv2
        i = min(max(int(round(T * FPS)), 0), self.story_frames - 1)
        i = self.sources[i]
        if i not in self._cache:
            if len(self._cache) > 4: self._cache.pop(next(iter(self._cache)))
            im = cv2.imread(os.path.join(self.frames_dir, f'f{i:05d}.jpg'))
            if im.shape[1] != R2.W: im = cv2.resize(im, (R2.W, R2.H), interpolation=cv2.INTER_CUBIC)
            self._cache[i] = im[..., ::-1]
        return self._cache[i].copy()

    def frame(self, Tg):
        T = Tg - self.intro
        if not (self.intro <= Tg < self.intro + self.story_dur):
            return super().frame(Tg)
        img = self.story_img(T)
        if Tg > self.total - 0.6: img = (img * (1 - (Tg - (self.total - 0.6)) / 0.6)).astype(np.uint8)
        self.subs.draw(img, Tg)
        return img


def render(plan, transcript, main_audio, out_path, style=None, mascot=None, lesson='', brand='ركن هادئ',
           intro_audio=None, outro_audio=None, subscribe=True, preview=False, progress=None, sfx=True, **_):
    tmp = tempfile.mkdtemp()
    outro_text_dur = 4.5 if (lesson or subscribe) and not outro_audio else 0
    wav, i_d, s_d, o_d = R2.build_audio(main_audio, intro_audio, outro_audio, os.path.join(tmp, 'mix.wav'), outro_pad=outro_text_dur)
    rr = RendererToon(plan, transcript, style, mascot, lesson, brand, i_d, o_d, R2.envelope(wav), s_d, subscribe)
    checkpoints.phase('probe')
    rr.prerender(tmp, progress)
    if sfx: checkpoints.phase('mix')
    if sfx: wav = R2.add_sfx(rr, wav, tmp, (style or {}).get('world'), sfx if isinstance(sfx, str) else 'light')
    n = int(rr.total * FPS); tmp_out = out_path + '.part.mp4'
    checkpoints.phase('encode', 0, n)
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{R2.W}x{R2.H}', '-r', str(FPS), '-i', '-',
                           '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-maxrate', '7M', '-bufsize', '14M', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', tmp_out], stdin=subprocess.PIPE)
    for f in range(n):
        pr.stdin.write(np.ascontiguousarray(rr.frame(f / FPS)).tobytes())
        if (f + 1) % 30 == 0:
            checkpoints.phase('encode', f + 1, n)
    pr.stdin.close()
    if pr.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp_out, out_path)
    checkpoints.phase('encode', n, n)
    shutil.rmtree(tmp, ignore_errors=True)
    return rr.total


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'worker':
        J = json.load(open(sys.argv[2]))
        render_frames(J['web'], J['out'], J['frames'], J.get('q', 0.93), portable=J.get('portable', False))
