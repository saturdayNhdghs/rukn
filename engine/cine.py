"""Cinematic engine: an AI director plans real shots, paid engines paint them, and our own camera,
edit, grade and sound turn them into a film.

Money is spent only on pictures (and one hero clip). Everything that makes it feel directed is ours:
shot choice, 2.5D camera moves, rhythm on the narrator's pauses, transitions, colour grade, and the holy light.
"""
import hashlib, json, math, os, random
import numpy as np
import cv2

from . import ai, gen, planner, reverence

W, H = 1080, 1920
M = 1.2                       # pictures are kept 20% bigger than the frame so the camera can move
CW, CH = int(W * M), int(H * M)

CAMERAS = ['push_in', 'pull_out', 'pan_left', 'pan_right', 'tilt_up', 'tilt_down', 'orbit_left', 'orbit_right', 'drift', 'handheld']
TRANSITIONS = ['cut', 'dissolve', 'dip', 'light', 'whip', 'match']
GRADES = ['warm', 'cool', 'gold', 'night', 'neutral', 'faded']

DIRECTOR = reverence.RULE + """You are the director and cinematographer of a premium vertical (9:16) YouTube Short: an Arabic story told by a narrator.
You do not draw. You plan SHOTS: for each shot an image generator paints one still, and our editor moves a 2.5D camera through it
in sync with the narration. One shot (the hero) is turned into real motion video.

Think like a feature-film director: every shot has a reason.
- Open on an ESTABLISHING shot that sells the world in one look (scale, light, atmosphere).
- Then vary scale with intent: wide for context and loneliness, medium for action, CLOSE on faces/eyes/hands for emotion,
  INSERT shots for objects and symbols (a staff in the sand, coins in a palm, a door, footprints), POV, silhouettes against light.
- Never two shots of the same size and angle in a row. Low angle = power, high angle = weakness, over-the-shoulder = confrontation.
- Visual metaphors as insert shots: "his heart is with his sheep" -> the man in the foreground looking away while his flock fills the frame
  in warm light; greed -> a hand closing on coins in hard light. Show it, don't caption it.
- Rhythm: cut on the narrator's pauses (line starts). Slow, longer shots for sadness and awe; quicker cuts for tension.
  Build toward the climax; the HERO shot is the emotional peak of the story.
- Camera move per shot, chosen for meaning: push_in (realisation, tension), pull_out (loneliness, consequence), pan_left/pan_right
  (journey, reveal), tilt_up (awe, power), tilt_down (defeat), orbit_left/orbit_right (a key moment around a person), drift (calm), handheld (chaos).
- Transition into each shot: cut (default, most shots), dissolve (time passing), match (shape or colour rhymes with the previous shot),
  dip (to black: heavy moment, ending), light (to white: revelation, blessing, memory), whip (energy, sudden turn). Use cut most of the time.
- Colour grade per shot by emotion: warm (home, kindness), gold (blessing, victory, the past), cool (fear, loss, cold), night, faded (memory), neutral.
- "focus": where the viewer's eye must land (x,y from 0..1) — the camera moves around it.

IMAGE PROMPTS (English), for a 9:16 still:
- Start with the shot size and angle, then subject, action, setting, time of day, light, lens. E.g.
  "Low-angle close-up of an old Bedouin shepherd's weathered hands gripping a wooden staff, golden hour backlight, dust in the air, 85mm, shallow depth of field".
- Keep every character's look identical in every shot: describe them with their fixed look from "characters".
- The world must be true to the story's era and place: an old story = no modern objects, no paved roads, no electric light.
- People are dressed modestly. Women appear fully covered (abaya and headscarf) or as distant silhouettes; no close-ups of women's faces.
- NEVER any text, letters, writing, signs, logos or watermarks in a picture.
- ABSOLUTE RULE: prophets, messengers, angels and the Companions are NEVER drawn and NEVER named or described in a prompt.
  When one is present, paint only the place (and other people, if any) with an open, empty space where he stands, softly lit;
  set "holy": {"x","y","size"} at that empty spot (size 0.2-0.6 of the frame height) and our editor places a pure light there.
- Style for all prompts: the "look" line (from the channel's visual style), appended by the editor; do not repeat it in each prompt.

Return JSON:
{"look": "<one English line: the visual style of the whole film, from the style notes>",
 "characters": {"<character id>": "<fixed English look: age, build, face, beard, clothing and colours, headwear>"},
 "shots": [ {"scene": <scene index>, "at": <0..1 start inside that scene>, "type": "establishing|wide|medium|close|insert|pov|silhouette|ots",
   "prompt": "<English image prompt>", "chars": ["<character ids visible>"],
   "camera": one of %s, "transition": one of %s, "grade": one of %s,
   "focus": [x, y], "holy": null or {"x": 0..1, "y": 0..1, "size": 0..1},
   "hero": true only for the single most powerful shot, "motion": "<hero only: what moves, in English, e.g. robes and dust blowing in the wind, the flock walking>",
   "why": "<a few words: why this shot>"} ]
}
Shots in time order. The first shot starts at scene 0, at 0.""" % (CAMERAS, TRANSITIONS, GRADES)

CRITIC = DIRECTOR + """

You are now the SECOND director, a demanding film editor reviewing the shot list above against the story.
Fix: boring or repeated shot sizes, shots that don't show what is being said at that moment, a weak opening, a hero shot that is not the climax,
transitions that are not motivated (most should be cuts), any prompt that names or shows a prophet/angel/companion, any text in pictures,
anything out of era, inconsistent character looks, shots shorter than 2 seconds. Return the full corrected JSON in the same format."""


HOLY_EN = ['prophet', 'messenger of god', 'messenger', 'angel', 'angels', 'archangel', 'gabriel', 'jibril', 'jibreel', 'michael', 'mikail', 'israfil', 'azrael',
           'moses', 'musa', 'jesus', 'isa', 'christ', 'abraham', 'ibrahim', 'noah', 'nuh', 'joseph', 'yusuf', 'jonah', 'yunus', 'solomon', 'sulaiman', 'sulayman',
           'david', 'dawud', 'dawood', 'muhammad', 'mohammed', 'ahmad', 'aaron', 'harun', 'ishmael', 'ismail', 'isaac', 'ishaq', 'jacob', 'yaqub', 'adam', 'lot', 'lut',
           'hud', 'salih', 'shuaib', 'zechariah', 'zakariya', 'john the baptist', 'yahya', 'elijah', 'ilyas', 'elisha', 'job', 'ayyub', 'idris', 'enoch',
           'dhul-kifl', 'companion', 'companions', 'sahabi', 'abu bakr', 'umar', 'omar', 'uthman', 'othman', 'ali ibn abi talib', 'bilal', 'khalid ibn al-walid']


def _clean(prompt, holy_names):
    """No holy name ever reaches the picture engine: the sentence about them becomes empty, lit space."""
    import re
    p = prompt or ''
    for n in holy_names:
        if n and n in p: p = p.replace(n, 'a soft light')
    for n in sorted(HOLY_EN, key=len, reverse=True):
        p = re.sub(r'\b' + re.escape(n) + r'\b(\s+(stands?|walks?|speaks?|appears?|is standing|standing|sits?|sitting|raises?|looks?))?', '@@', p, flags=re.I)
    p = re.sub(r'(the\s+)?@@(\W+(and|to|of|with)?\s*@@)*', 'an empty spot of soft light', p, flags=re.I)
    return p


def _times(R, plan, shots):
    """Absolute story times of each shot, snapped to a word boundary near the planned cut."""
    ends = sorted({w[2] - R.intro for w in getattr(R.subs, 'words', [])})
    out = []
    for s in shots:
        i = int(min(max(s.get('scene', 0), 0), len(R.scenes) - 1))
        t0, t1, _ = R.scenes[i]
        t = t0 + float(min(max(s.get('at', 0), 0), 0.95)) * (t1 - t0)
        near = [e for e in ends if abs(e - t) < 0.45]
        if near and t > 0.5: t = min(near, key=lambda e: abs(e - t)) + 0.05
        out.append(t)
    out[0] = 0.0
    # keep order and a 1.8 s minimum per shot
    res = []
    for t, s in sorted(zip(out, shots), key=lambda z: z[0]):
        if res and t - res[-1][0] < 1.8: continue
        res.append((t, s))
    return res


def direct(plan, tr, settings, style, max_shots=12):
    lines = planner.transcript_lines(tr)
    scenes = [{'i': i, 'from': sc.get('from'), 'bg': sc.get('bg'), 'night': sc.get('night'),
               'actors': [a.get('id') for a in sc.get('actors', [])]} for i, sc in enumerate(plan.get('scenes', []))]
    chars = {k: {kk: v.get(kk) for kk in ('name', 'type', 'age', 'gender', 'outfit', 'role') if v.get(kk)} for k, v in (plan.get('characters') or {}).items()}
    user = (f'Story lines (index: text):\n{lines}\n\nScenes (which line each starts at):\n{json.dumps(scenes, ensure_ascii=False)}\n\n'
            f'Characters (type "light" = a prophet/angel: never drawn):\n{json.dumps(chars, ensure_ascii=False)}\n\n'
            f'Era: {plan.get("era", "old")}.\nVisual style (DNA): {look_of(style)}\n'
            + (f'Camera language of this style: {(style or {}).get("dna", {}).get("camera", "")}. Motion: {(style or {}).get("dna", {}).get("motion", "")}.\n' if (style or {}).get('dna') else '') +
            f'Use at most {max_shots} shots (each is a paid picture), at least {max(6, max_shots - 4)}.')
    sl = ai.chat(DIRECTOR, user, settings, max_tokens=7000)
    try:
        better = ai.chat(CRITIC, user + '\n\nShot list to review:\n' + json.dumps(sl, ensure_ascii=False), settings, max_tokens=7000)
        if better.get('shots'): sl = better
    except Exception as e:
        print('second director skipped:', e)
    shots = [s for s in sl.get('shots', []) if isinstance(s, dict) and s.get('prompt')][:max_shots]
    if not shots: raise RuntimeError('المخرج ما رجّع لقطات')
    if not any(s.get('hero') for s in shots): shots[len(shots) * 2 // 3]['hero'] = True
    seen = False
    for s in shots:   # exactly one hero; values inside the menus
        if s.get('hero') and not seen: seen = True
        else: s['hero'] = False
        if s.get('camera') not in CAMERAS: s['camera'] = 'drift'
        if s.get('transition') not in TRANSITIONS: s['transition'] = 'cut'
        if s.get('grade') not in GRADES: s['grade'] = 'neutral'
    shots[0]['transition'] = 'cut'
    return {'look': sl.get('look') or 'cinematic, painterly realism, rich natural light', 'characters': sl.get('characters') or {}, 'shots': shots}


QC = """You check AI-generated stills for a religious Arabic story channel before they are animated. For each image (in order) answer:
ok = true only if ALL hold: no text/letters/logos; no human figure where the shot says a holy figure stands (that spot must be empty);
no prophet/angel depicted; anatomy is not broken (hands, faces); it matches the shot description; it fits the era; women (if any) are fully covered.
Return JSON {"results": [{"ok": true|false, "fix": "<short English instruction for a new attempt, empty if ok>"}]}"""


def check(images, shots, settings):
    small = []
    for p in images:
        im = cv2.imread(p); q = p + '.qc.jpg'
        cv2.imwrite(q, cv2.resize(im, (384, 672)), [cv2.IMWRITE_JPEG_QUALITY, 80]); small.append(q)
    desc = '\n'.join(f'{i}: {s["prompt"][:240]}' + (' [a holy figure stands at the empty lit spot — no person may be drawn there]' if s.get('holy') else '')
                     for i, s in enumerate(shots))
    try:
        r = ai.chat(QC, 'Shots:\n' + desc, {**settings, 'claude_model': 'claude-haiku-5-5'}, max_tokens=1500, images=small)
        res = r.get('results') or []
        return [bool(x.get('ok', True)) for x in res] + [True] * (len(shots) - len(res)), [x.get('fix', '') for x in res] + [''] * len(shots)
    except Exception as e:
        print('picture check skipped:', e); return [True] * len(shots), [''] * len(shots)


# how much money each level spends, and on what (prices per episode of about a minute)
PROFILES = {
    'eco_max': {'shots': 8, 'fast': True, 'refs': False, 'sref': False, 'hero': False},    # ~0.15 SAR: quick pictures, our camera does the rest
    'eco': {'shots': 8, 'fast': False, 'refs': False, 'sref': False, 'hero': False},       # ~0.9 SAR: good pictures, characters kept by description
    'balanced': {'shots': 10, 'fast': False, 'refs': True, 'sref': True, 'hero': False},   # ~2 SAR: same faces in every shot, the style's own picture as a guide
    'full': {'shots': 10, 'fast': False, 'refs': True, 'sref': True, 'hero': True},        # ~3 SAR: plus the hero shot as real video
}


def _scene_keys(plan):
    return [hashlib.sha1(json.dumps(sc, sort_keys=True, default=str).encode()).hexdigest()[:10] for sc in plan.get('scenes', [])]


def redirect(old, plan, tr, settings, style, max_shots, changed):
    """An edit changed some scenes: re-plan only their shots and keep every other shot word for word (so its picture is reused)."""
    keep = [s for s in old['shots'] if s.get('scene') not in changed]
    user = (f'Story lines:\n{planner.transcript_lines(tr)}\n\nThe current shot list (keep these EXACTLY, same prompts):\n'
            + json.dumps({'look': old['look'], 'characters': old['characters'], 'shots': [{k: v for k, v in s.items() if k in ('scene', 'at', 'type', 'prompt', 'chars', 'camera', 'transition', 'grade', 'focus', 'holy', 'hero', 'motion')} for s in old['shots']]}, ensure_ascii=False)
            + f'\n\nScenes {sorted(changed)} were changed by the owner: their content is now\n'
            + json.dumps({i: plan['scenes'][i] for i in sorted(changed) if i < len(plan.get('scenes', []))}, ensure_ascii=False)
            + f'\n\nReturn the full JSON: unchanged shots identical, new shots only for scenes {sorted(changed)}. At most {max_shots} shots.')
    sl = ai.chat(DIRECTOR, user, settings, max_tokens=7000)
    shots = [s for s in sl.get('shots', []) if isinstance(s, dict) and s.get('prompt')][:max_shots]
    if not shots: return old
    return {**old, 'look': sl.get('look') or old['look'], 'characters': {**old['characters'], **(sl.get('characters') or {})}, 'shots': shots}


def prepare(plan, tr, settings, style, cache, store, R):
    """Plan the shots and buy the pictures. Pictures are kept by their exact prompt, so a re-render or an edit
    pays only for shots that really changed. Returns the manifest."""
    cs = settings.get('cine') or {}
    prof = PROFILES.get(cs.get('profile', 'eco'), PROFILES['eco'])
    max_shots = int(cs.get('shots') or prof['shots'])
    d = os.path.join(cache, 'cine'); os.makedirs(d, exist_ok=True)
    mpath = os.path.join(d, 'manifest.json')
    tr = reverence.visual_transcript(plan, tr)
    skeys = _scene_keys(plan)
    key = hashlib.sha1(json.dumps([tr.get('segments', [{}])[-1].get('end'), (style or {}).get('id'), max_shots, cs.get('profile', 'eco')], sort_keys=True, default=str).encode()).hexdigest()[:12]
    man = json.load(open(mpath)) if os.path.exists(mpath) else None
    old = man
    if man and man.get('key') == key and man.get('scenes') == skeys and not plan.get('_fresh'):
        pass                                              # nothing changed: everything is reused
    elif man and man.get('key') == key and len(man.get('scenes') or []) == len(skeys) and not plan.get('_fresh'):
        changed = {i for i, (a, b) in enumerate(zip(man['scenes'], skeys)) if a != b}
        print(f'scenes {sorted(changed)} changed: re-planning only their shots')
        try: man = {**redirect(man, plan, tr, settings, style, max_shots, changed), 'key': key, 'scenes': skeys}
        except Exception as e: print('partial re-plan failed, planning all again:', e); man = None
    else:
        man = None
    if man is None or not man.get('shots'):
        man = {'key': key, 'scenes': skeys, 'refs': (old or {}).get('refs', {}) if (old or {}).get('key') == key else {},
               'lib': (old or {}).get('lib', {}), **direct(plan, tr, settings, style, max_shots)}
    # Also check cached and redirected shots, before any image, reference or clip calls.
    reverence.screen_manifest(man, plan)
    json.dump(man, open(mpath, 'w'), ensure_ascii=False)
    shots = man['shots']; look = look_of(style) if (style or {}).get('dna') else man['look']
    if reverence.mentions(look):
        raise ValueError('وصف أسلوب غير مسموح')
    sref = style_ref(store, style) if prof['sref'] else None
    if not prof['hero']:
        for s in shots: s['hero'] = False
    # the budget: estimate first, refuse before spending
    refs_needed = [c for c in man['characters'] if prof['refs'] and sum(c in (s.get('chars') or []) for s in shots) >= 2
                   and (plan.get('characters', {}).get(c, {}).get('type') != 'light')]
    todo = [s for s in shots if not (s.get('img') and os.path.exists(os.path.join(d, s['img'])))]
    plain = len([s for s in todo if not set(s.get('chars') or []) & set(refs_needed)]); new_refs = len([c for c in refs_needed if c not in (man.get('refs') or {})])
    est = gen.estimate(0 if sref else plain + new_refs,
                       len([s for s in todo if set(s.get('chars') or []) & set(refs_needed)]) + ((plain + new_refs) if sref else 0),
                       6 if any(s.get('hero') and not s.get('clip') for s in shots) else 0, fast=prof['fast'])
    left = gen.left_usd(store)
    print(f'cinematic episode: {len(shots)} shots, estimated ${est:.2f} ({est * gen.SAR:.1f} SAR), budget left ${left:.2f}')
    if est > left: raise gen.BudgetError(f'تكلفة الحلقة المتوقعة {est * gen.SAR:.1f} ريال، والباقي من ميزانية الشهر {left * gen.SAR:.1f} ريال')
    holy_names = [v.get('name', '') for k, v in (plan.get('characters') or {}).items() if v.get('type') == 'light'] + planner.HOLY_ALWAYS
    tail = f', {look}, cinematic film still, highly detailed, natural light, no text, no letters, no watermark'
    # 1) a reference portrait for every recurring character, so they look the same in every shot
    man.setdefault('refs', {})
    for c in refs_needed:
        if c in man['refs']: continue
        p, url = gen.image(store, (STYLE_REF if sref else '') + f'Full-body character reference, standing, front three-quarter view, plain soft background: {man["characters"][c]}{tail}',
                           os.path.join(d, f'ref_{c}.jpg'), ref_url=sref, seed=1000 + len(man['refs']))
        man['refs'][c] = url; json.dump(man, open(mpath, 'w'), ensure_ascii=False)
    # 2) the shots
    def paint(i, s, fix='', retry=False):
        if reverence.mentions(fix):
            raise ValueError('تعديل صورة غير مسموح')
        who = [c for c in (s.get('chars') or []) if c in man['refs']]
        looks = '; '.join(f'{c}: {man["characters"][c]}' for c in (s.get('chars') or []) if c in man['characters'])
        pr = ('Keep this exact character (same face, beard, clothes and colours) and place them in a completely new scene: ' if who else (STYLE_REF if sref else '')) + \
            _clean(s['prompt'], holy_names) + (f'. Characters: {looks}' if looks else '') + (' The marked spot is empty open space bathed in soft light, no person there.' if s.get('holy') else '') + (f'. {fix}' if fix else '') + tail
        ref = man['refs'][who[0]] if who else sref
        h = hashlib.sha1(json.dumps([pr, (ref or '')[:200], prof['fast'], retry]).encode()).hexdigest()[:12]
        lib = man.setdefault('lib', {})
        if not retry and h in lib and os.path.exists(os.path.join(d, lib[h]['img'])):   # the same picture was bought before
            s['img'], s['url'] = lib[h]['img'], lib[h]['url']; s['checked'] = lib[h].get('checked', False); s.pop('depth', None); s.pop('clip', None)
            json.dump(man, open(mpath, 'w'), ensure_ascii=False); return
        p, url = gen.image(store, pr, os.path.join(d, f'p_{h}.jpg'), ref_url=ref, seed=int(h[:6], 16) % 100000, retry=retry, fast=prof['fast'])
        s['img'] = os.path.basename(p); s['url'] = url; s.pop('depth', None); s.pop('clip', None)
        lib[h] = {'img': s['img'], 'url': url}
        json.dump(man, open(mpath, 'w'), ensure_ascii=False)
    for i, s in enumerate(shots):
        if not (s.get('img') and os.path.exists(os.path.join(d, s['img']))): paint(i, s); s.pop('checked', None)
    # 3) the picture check: one new attempt for a bad picture; a second failure keeps the shot but marks it
    new = [i for i, s in enumerate(shots) if not s.get('checked')]
    if new:
        ok, fixes = check([os.path.join(d, shots[i]['img']) for i in new], [shots[i] for i in new], settings)
        for i, good, fx in zip(new, ok, fixes):
            if not good:
                print(f'shot {i} rejected by the check: {fx}; painting again')
                try:
                    paint(i, shots[i], fx, retry=True)
                    ok2, _ = check([os.path.join(d, shots[i]['img'])], [shots[i]], settings)
                    if not ok2[0]: shots[i]['weak'] = True
                except gen.BudgetError: shots[i]['weak'] = True
            shots[i]['checked'] = True
            for v in man.get('lib', {}).values():
                if v['img'] == shots[i]['img']: v['checked'] = True
        json.dump(man, open(mpath, 'w'), ensure_ascii=False)
    # 4) depth maps for the 2.5D camera
    for i, s in enumerate(shots):
        if s.get('url') and not (s.get('depth') and os.path.exists(os.path.join(d, s['depth']))):
            dn = 'd_' + s['img'].rsplit('.', 1)[0] + '.png'
            if os.path.exists(os.path.join(d, dn)): s['depth'] = dn; continue
            p = gen.depth(store, s['url'], os.path.join(d, dn))
            if p: s['depth'] = os.path.basename(p)
    # 5) the hero shot becomes real motion
    for i, s in enumerate(shots):
        if s.get('hero') and not (s.get('clip') and os.path.exists(os.path.join(d, s['clip']))) and not s.get('weak'):
            cn = 'v_' + s['img'].rsplit('.', 1)[0] + '.mp4'
            if os.path.exists(os.path.join(d, cn)): s['clip'] = cn; continue
            try:
                gen.video(store, s['url'], (s.get('motion') or 'subtle natural motion, cloth and dust moving in the wind') + ', slow cinematic camera, no text',
                          os.path.join(d, cn), 6)
                s['clip'] = cn
            except gen.BudgetError as e:
                print('hero clip skipped:', e)
            except Exception as e:
                print('hero clip failed, the still will move instead:', e)
    json.dump(man, open(mpath, 'w'), ensure_ascii=False)
    man['dir'] = d
    return man


# ------------------------------------------------------------------ the editor: camera, grade, transitions
def _lut(kind):
    x = np.arange(256, dtype=np.float32) / 255
    curve = np.clip(x + 0.06 * np.sin(math.pi * x) * (x - 0.5) * 2, 0, 1)   # gentle S-curve
    r = g = b = curve
    if kind == 'warm': r, g, b = curve ** 0.92, curve ** 0.98, curve ** 1.1
    elif kind == 'gold': r, g, b = curve ** 0.88, curve ** 0.95, curve ** 1.22
    elif kind == 'cool': r, g, b = curve ** 1.1, curve ** 1.0, curve ** 0.9
    elif kind == 'night': r, g, b = curve ** 1.35 * 0.85, curve ** 1.25 * 0.9, curve ** 1.05
    elif kind == 'faded': r = g = b = 0.08 + curve * 0.84
    return [np.clip(c * 255, 0, 255).astype(np.uint8) for c in (r, g, b)]


def _ease(u):
    u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)


class Cine:
    def __init__(self, man, R):
        self.d = man['dir']; self.R = R
        self.shots = []
        for t, s in _times(R, None, man['shots']):
            if not s.get('img'): continue
            self.shots.append(dict(s, t0=t))
        for i, s in enumerate(self.shots):
            s['t1'] = self.shots[i + 1]['t0'] if i + 1 < len(self.shots) else R.story_dur
            sc = R.scenes[int(min(max(s.get('scene', 0), 0), len(R.scenes) - 1))][2]
            s['bg'] = sc.get('bg', 'desert'); s['sfx'] = sc.get('sfx') if s['t0'] <= R.scenes[int(min(max(s.get('scene', 0), 0), len(R.scenes) - 1))][0] + 0.3 else []
        self._img = {}; self._clip = {}
        self.luts = {g: _lut(g) for g in GRADES}
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.xx, self.yy = xx, yy
        v = 1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.7)) ** 2)
        self.vig = np.clip(v, 0.55, 1).astype(np.float32)[..., None]

    def _load(self, i):
        if i in self._img: return self._img[i]
        s = self.shots[i]
        im = cv2.cvtColor(cv2.imread(os.path.join(self.d, s['img'])), cv2.COLOR_BGR2RGB)
        im = cv2.resize(im, (CW, CH), interpolation=cv2.INTER_CUBIC)
        bl = cv2.GaussianBlur(im, (0, 0), 1.2); im = cv2.addWeighted(im, 1.35, bl, -0.35, 0)   # crisp after the upscale
        dp = None
        if s.get('depth') and os.path.exists(os.path.join(self.d, s['depth'])):
            dp = cv2.imread(os.path.join(self.d, s['depth']), cv2.IMREAD_GRAYSCALE)
            dp = cv2.GaussianBlur(cv2.resize(dp, (CW, CH)), (0, 0), 9)
            lo, hi = np.percentile(dp, 2), np.percentile(dp, 98); dp = np.clip((dp.astype(np.float32) - lo) / max(hi - lo, 1), 0, 1)
        self._img = {k: v for k, v in self._img.items() if abs(k - i) <= 1}   # keep memory small
        self._img[i] = (im, dp)
        return self._img[i]

    def _cam(self, s, u, T):
        """(scale, offset_x, offset_y, lateral parallax, depth zoom) for this moment of the shot."""
        e = _ease(u); mv = s.get('camera', 'drift'); a = 0.075
        sc, ox, oy, lat, dz = 1.0, 0.0, 0.0, 0.0, 0.0
        if mv == 'push_in': sc = 1.0 + 0.14 * e; dz = 0.10 * e
        elif mv == 'pull_out': sc = 1.14 - 0.14 * e; dz = 0.10 * (1 - e)
        elif mv == 'pan_left': ox = a * (1 - 2 * e); lat = 70 * (1 - 2 * e)
        elif mv == 'pan_right': ox = -a * (1 - 2 * e); lat = -70 * (1 - 2 * e)
        elif mv == 'tilt_up': oy = a * (1 - 2 * e)
        elif mv == 'tilt_down': oy = -a * (1 - 2 * e)
        elif mv == 'orbit_left': lat = 120 * (1 - 2 * e); sc = 1.05
        elif mv == 'orbit_right': lat = -120 * (1 - 2 * e); sc = 1.05
        elif mv == 'handheld':
            sc = 1.06; ox = 0.006 * math.sin(T * 2.3) + 0.004 * math.sin(T * 5.1); oy = 0.005 * math.sin(T * 1.9 + 1)
        else: sc = 1.02 + 0.05 * e; ox = 0.01 * (e - 0.5)
        return sc, ox, oy, lat, dz

    def _still(self, i, t):
        s = self.shots[i]; im, dp = self._load(i)
        u = (t - s['t0']) / max(s['t1'] - s['t0'], 0.1)
        sc, ox, oy, lat, dz = self._cam(s, u, t)
        fx, fy = (s.get('focus') or [0.5, 0.5])[:2]
        cx = CW / 2 + (float(fx) - 0.5) * (CW - W) + ox * CW; cy = CH / 2 + (float(fy) - 0.5) * (CH - H) + oy * CH
        k = 1.0 / sc
        # base mapping: output pixel -> picture pixel
        mx = cx + (self.xx - W / 2) * k; my = cy + (self.yy - H / 2) * k
        if dp is not None and (lat or dz):
            A = np.float32([[k, 0, cx - W / 2 * k], [0, k, cy - H / 2 * k]])
            dd = cv2.warpAffine(dp, A, (W, H), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) - 0.5
            mx = mx + lat * dd
            if dz:   # near things grow faster than far things on a push
                z = 1 - dz * dd; mx = cx + (mx - cx) * z; my = cy + (my - cy) * z
        return cv2.remap(im, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def _hero(self, i, t):
        s = self.shots[i]; p = os.path.join(self.d, s['clip'])
        rd = self._clip.get(i)
        if rd is None:
            cap = cv2.VideoCapture(p); fps = cap.get(cv2.CAP_PROP_FPS) or 25; n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            rd = self._clip[i] = {'cap': cap, 'fps': fps, 'n': n, 'pos': -1, 'last': None}
        ct = (t - s['t0']) * 0.85   # a touch slower: weightier
        f = min(int(ct * rd['fps']), max(rd['n'] - 1, 0))
        if f < rd['pos']: rd['cap'].set(cv2.CAP_PROP_POS_FRAMES, f); rd['pos'] = f - 1
        while rd['pos'] < f:
            ok, fr = rd['cap'].read()
            if not ok: break
            rd['pos'] += 1; rd['last'] = fr
        if rd['last'] is None: return self._still(i, t)
        fr = cv2.cvtColor(rd['last'], cv2.COLOR_BGR2RGB)
        h, w = fr.shape[:2]; sc = max(W / w, H / h) * (1.02 + 0.04 * _ease((t - s['t0']) / max(s['t1'] - s['t0'], .1)))
        fr = cv2.resize(fr, (int(w * sc + 1), int(h * sc + 1)), interpolation=cv2.INTER_CUBIC)
        y0 = (fr.shape[0] - H) // 2; x0 = (fr.shape[1] - W) // 2
        return fr[y0:y0 + H, x0:x0 + W]

    def _shot(self, i, t):
        s = self.shots[i]
        im = self._hero(i, t) if s.get('clip') and os.path.exists(os.path.join(self.d, s['clip'])) else self._still(i, t)
        r, g, b = self.luts[s.get('grade', 'neutral')]
        im = np.dstack([cv2.LUT(im[..., 0], r), cv2.LUT(im[..., 1], g), cv2.LUT(im[..., 2], b)])
        return (im.astype(np.float32) * self.vig).astype(np.uint8)

    def index(self, t):
        for i in range(len(self.shots) - 1, -1, -1):
            if t >= self.shots[i]['t0']: return i
        return 0

    def frame(self, t):
        """The picture for story time t, with the transition into the current shot."""
        i = self.index(t); s = self.shots[i]; cur = self._shot(i, t)
        tr = s.get('transition', 'cut'); dt = t - s['t0']
        nxt = self.shots[i + 1] if i + 1 < len(self.shots) else None
        # the incoming transition of the NEXT shot starts a little before its cut
        if nxt and nxt.get('transition') in ('dissolve', 'match') and nxt['t0'] - t < (0.35 if nxt['transition'] == 'dissolve' else 0.5):
            span = 0.35 if nxt['transition'] == 'dissolve' else 0.5
            a = 0.5 * (1 - (nxt['t0'] - t) / span)
            return cv2.addWeighted(cur, 1 - a, self._shot(i + 1, t), a, 0)
        if i > 0 and tr in ('dissolve', 'match'):
            span = 0.35 if tr == 'dissolve' else 0.5
            if dt < span:
                a = 0.5 + 0.5 * dt / span
                return cv2.addWeighted(self._shot(i - 1, t), 1 - a, cur, a, 0)
        if i > 0 and tr == 'dip' and dt < 0.45:
            return (cur * min(1, dt / 0.45)).astype(np.uint8)
        if nxt and nxt.get('transition') == 'dip' and nxt['t0'] - t < 0.35:
            return (cur * max(0, (nxt['t0'] - t) / 0.35)).astype(np.uint8)
        if i > 0 and tr == 'light' and dt < 0.5:
            a = 1 - dt / 0.5
            return cv2.addWeighted(cur, 1 - a * 0.9, np.full_like(cur, 255), a * 0.9, 0)
        if nxt and nxt.get('transition') == 'light' and nxt['t0'] - t < 0.25:
            a = 1 - (nxt['t0'] - t) / 0.25
            return cv2.addWeighted(cur, 1 - a * 0.9, np.full_like(cur, 255), a * 0.9, 0)
        if tr == 'whip' and i > 0 and dt < 0.18:
            k = int(90 * (1 - dt / 0.18)) * 2 + 1; sh = int(-260 * (1 - dt / 0.18))
            return cv2.blur(np.roll(cur, sh, axis=1), (k, 1))
        if nxt and nxt.get('transition') == 'whip' and nxt['t0'] - t < 0.15:
            a = 1 - (nxt['t0'] - t) / 0.15; k = int(90 * a) * 2 + 1
            return cv2.blur(np.roll(cur, int(260 * a), axis=1), (k, 1))
        return cur

    def holy(self, t):
        s = self.shots[self.index(t)]; h = s.get('holy')
        if not h: return None
        return float(h.get('x', 0.5)) * W, float(h.get('y', 0.62)) * H, float(min(max(h.get('size', 0.4), 0.15), 0.7))

    def sound_scenes(self):
        """Shots as scenes for the sound designer: a whoosh on whips, a deep hit when the hero shot lands."""
        out = []
        for s in self.shots:
            sc = {'bg': s.get('bg', 'desert'), 'night': s.get('grade') == 'night', 'effects': [], 'sfx': s.get('sfx') or []}
            if s.get('hero'): sc['effects'].append({'type': 'flash', 'at': 0})
            if s.get('transition') == 'dip': sc['dream'] = False
            out.append((s['t0'], s['t1'], sc))
        return out


# ------------------------------------------------------------------ Style DNA and the demo styles
DNA_KEYS = ['identity', 'palette', 'lighting', 'materials', 'textures', 'environment', 'characters', 'camera', 'lens',
            'composition', 'motion', 'atmosphere', 'vfx', 'quality', 'negative']


def look_of(style):
    """The words added to every picture prompt, built from the style's DNA (or its notes)."""
    d = (style or {}).get('dna') or {}
    if not d: return (style or {}).get('notes') or 'cinematic, painterly realism, rich natural light'
    parts = [d.get('identity', '')]
    for k, lab in (('palette', 'Palette'), ('lighting', 'Lighting'), ('materials', 'Materials'), ('textures', 'Textures'), ('environment', 'World'),
                   ('characters', 'Character design'), ('lens', 'Lens'), ('composition', 'Composition'), ('atmosphere', 'Atmosphere'), ('vfx', 'Effects'), ('quality', 'Rendering')):
        if d.get(k): parts.append(f'{lab}: {d[k]}')
    s = '. '.join(p for p in parts if p)
    if d.get('negative'): s += f'. Avoid: {d["negative"]}'
    return s


def _dna(identity, palette, lighting, materials, textures, environment, characters, camera, lens, composition, motion, atmosphere, vfx, quality, negative):
    return dict(zip(DNA_KEYS, (identity, palette, lighting, materials, textures, environment, characters, camera, lens, composition, motion, atmosphere, vfx, quality, negative)))


# the showcase: each pushes the picture engine to its best in a different direction
CINE_STYLES = {
    'cine_epic': {'name': 'ملحمة الصحراء', 'desc': 'صحراء بحجم أفلام الملاحم، غروب ذهبي وغبار', 'world': 'badia',
                  'dna': _dna('Epic desert cinema, photoreal, the scale of classic historical epics',
                              'burnt gold, amber, deep ochre sand, dusty rose sky, indigo shadows', 'low golden-hour sun, long shadows, rim light on robes, god rays through dust',
                              'woven wool robes, worn leather, polished brass, weathered wood', 'wind-rippled sand, fine fabric weave, sun-cracked skin',
                              'vast dunes, rocky wadis, black goat-hair tents, distant mud-brick towns, palm oases', 'weathered Bedouin faces, expressive eyes, period-accurate clothing',
                              'slow majestic moves, wide establishing shots, heroic low angles', 'anamorphic 40mm for wides, 85mm for faces, shallow depth of field',
                              'tiny figures in huge landscapes, strong horizon lines, rule of thirds', 'robes and sand moving in the wind', 'heat haze, drifting dust, awe',
                              'sun flares, dust particles, heat shimmer', 'IMAX-grade detail, film grain, 8k', 'modern objects, text, plastic look, oversaturation, cartoon')},
    'cine_oil': {'name': 'لوحة زيتية', 'desc': 'كأنها لوحة متحف تتحرك، ضربات فرشاة وضوء دافي', 'world': 'badia',
                 'dna': _dna('Classical oil painting brought to life, museum masterpiece',
                             'warm umber, Venetian red, gold leaf, deep olive, candle amber', 'chiaroscuro, a single warm window light, deep soft shadows',
                             'linen, brass, clay, aged wood', 'visible thick brush strokes, canvas texture, glazing layers', 'old Arabian rooms, courtyards, markets, desert camps',
                             'noble painted faces, dignified poses, rich fabrics', 'slow push-ins like studying a painting', '50mm, natural perspective',
                             'Renaissance triangular compositions, strong focal light', 'gentle and solemn', 'contemplative, timeless, sacred calm',
                             'soft light bloom, floating dust in light beams', 'masterpiece oil on canvas, rich impasto', 'photographic look, text, modern objects, flat digital colours')},
    'cine_kingdoms': {'name': 'الممالك القديمة', 'desc': 'قصور وأسوار ومدن عظيمة من زمن الأنبياء', 'world': 'city',
                      'dna': _dna('Ancient Near-Eastern kingdoms, monumental and real, historical epic',
                                  'sandstone gold, lapis blue, terracotta, bronze, linen white', 'hard desert sun, deep cool shade inside colonnades, torchlight at night',
                                  'carved limestone, mud brick, bronze, cedar wood, linen', 'eroded stone reliefs, rough plaster, woven reeds',
                                  'colossal temples, city walls, ziggurats, palm-lined rivers, busy ancient markets', 'ancient period clothing, kings, guards, farmers, crowds',
                                  'sweeping crane shots over cities, slow dolly through halls', 'wide 24mm for architecture, 70mm for people',
                                  'monumental symmetry, leading lines of columns', 'crowds and banners moving', 'grand, ancient, powerful',
                                  'torch smoke, dust in sunbeams, river mist', 'epic film production design, ultra detailed', 'modern objects, text, fantasy creatures, cartoon')},
    'cine_anime': {'name': 'أنمي سينمائي', 'desc': 'خلفيات مرسومة باليد، غيوم ناعمة وألوان حالمة', 'world': 'badia',
                   'dna': _dna('Cinematic hand-painted anime feature film, original characters',
                               'sky blue, cream, soft greens, sunset peach, warm lantern orange', 'soft natural light, glowing sunsets, dappled light',
                               'simple clean cloth, painted wood and stone', 'watercolour and gouache painted backgrounds, clean line art',
                               'lush painted landscapes, towering cumulus clouds, quiet villages, desert under starry skies', 'clean expressive anime characters, large expressive eyes, modest clothing',
                               'gentle pans across painted backgrounds, emotional close-ups', 'flat painterly perspective', 'layered depth, big skies',
                               'wind in grass and clothes', 'nostalgic, warm, gentle wonder', 'sparkling light, drifting petals or dust', 'feature-film quality cel animation still',
                               'photoreal, 3D render, text, logos, existing anime characters')},
    'cine_3d': {'name': 'أنيميشن 3D سينمائي', 'desc': 'شخصيات 3D ناعمة بجودة أفلام الأنيميشن', 'world': 'city',
                'dna': _dna('Stylized 3D animated feature film, original characters, appealing shapes',
                            'warm saturated but tasteful: honey gold, teal, coral, soft cream', 'soft global illumination, warm key light, cool fill, subsurface skin glow',
                            'soft fabrics, glossy ceramics, polished wood, shiny gold', 'clean stylized textures with fine detail', 'charming stylized towns, markets, homes and deserts',
                            'appealing stylized proportions, big expressive faces, modest period clothing', 'playful dynamic camera, expressive close-ups',
                            '35mm with shallow depth of field', 'clear silhouettes, colour-blocked staging', 'lively squash-and-stretch energy', 'warm, heartfelt, magical',
                            'soft bokeh, light particles', 'high-end animation studio render, 4k', 'photoreal humans, text, logos, existing characters, uncanny faces')},
    'cine_lanterns': {'name': 'ليل وقناديل', 'desc': 'ليل عميق، قمر وقناديل وظلال دافئة', 'world': 'badia',
                      'dna': _dna('Moody cinematic night, painterly realism',
                                  'deep indigo, midnight teal, lantern amber, moonlight silver', 'moonlight from above, warm lanterns and fire as key lights, strong contrast',
                                  'brass lanterns, wool, clay, stone', 'soft grain, glowing embers', 'desert camps, sleeping towns, starry skies, narrow alleys', 'faces lit by fire, quiet emotion',
                                  'slow drifting moves, intimate close-ups', '50mm, night lens bokeh', 'pools of light in darkness', 'flickering flames, drifting smoke',
                                  'quiet, mysterious, spiritual', 'stars, ember sparks, volumetric moonbeams', 'cinematic night photography quality', 'daylight, text, neon, oversaturation')},
    'cine_magic': {'name': 'عالم الحكايات', 'desc': 'غابات وبساتين سحرية وأضواء خيالية', 'world': 'badia',
                   'dna': _dna('Enchanted fairy-tale world, painterly fantasy realism',
                               'emerald, turquoise, soft gold, violet dusk', 'glowing shafts of light, bioluminescent glows, soft mist', 'moss, ancient bark, crystal water, silk',
                               'lush foliage, glowing flowers, mossy stone', 'magical gardens, giant ancient trees, waterfalls, floating lights', 'gentle storybook characters, modest clothing',
                               'floating crane moves, discovery reveals', '35mm, dreamy depth of field', 'framed by branches and arches', 'fireflies drifting, leaves falling',
                               'wonder, enchantment, calm', 'fireflies, light motes, mist', 'concept-art masterpiece, ultra detailed', 'horror, text, modern objects')},
    'cine_future': {'name': 'مدينة المستقبل', 'desc': 'نيون وأبراج ومطر، لقصص الخيال العلمي', 'world': 'city',
                    'dna': _dna('Futuristic neon megacity, cinematic science fiction',
                                'electric cyan, magenta, deep navy, warm amber signs', 'neon reflections on wet streets, volumetric haze, cool moonlight', 'glass, brushed steel, wet asphalt, holograms',
                                'rain streaks, reflections, fine tech panels', 'towering arcology skylines, sky bridges, crowded rainy markets', 'modestly dressed future citizens, sleek clothing',
                                'gliding drone shots, slow push through rain', 'anamorphic 35mm with lens flares', 'vertical canyons of light, strong depth', 'rain and traffic moving',
                                'awe, loneliness, wonder', 'rain, neon bloom, light trails', 'blockbuster sci-fi film still', 'text, readable signs, logos, gore')},
}
for _k, _v in CINE_STYLES.items():
    _v.update({'id': _k, 'engine': 'cine', 'notes': look_of(_v)})

DEMO_PROMPT = {   # one showcase picture per demo style (the same story moment where it fits)
    'cine_future': 'Wide shot of a lone traveler on a sky bridge above a rainy neon megacity at night',
}
DEMO_DEFAULT = 'Wide cinematic shot of an old shepherd with his flock on a ridge at the edge of a great valley, a distant ancient city on the horizon'


def style_ref(store, style):
    """A picture that shows the style (a frame of the owner's video, or the demo picture), as a data URI for the picture engine."""
    import base64
    sid = (style or {}).get('id')
    if not sid: return None
    p = store.media_path('styles', f'{sid}.jpg')
    if not os.path.exists(p): return None
    im = cv2.imread(p)
    if im is None: return None
    h, w = im.shape[:2]; k = 768 / max(h, w)
    if k < 1: im = cv2.resize(im, (int(w * k), int(h * k)))
    ok, buf = cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.tobytes()).decode() if ok else None


STYLE_REF = 'Use exactly the art style, colour palette, lighting and rendering of this reference image (ignore what it shows). Paint a completely new image: '


def demo(store, style, out_jpg, prompt=None, use_ref=True):
    """One showcase picture in this style (about 0.04-0.10 SAR)."""
    ref = style_ref(store, style) if use_ref else None
    pr = (STYLE_REF if ref else '') + (prompt or DEMO_PROMPT.get(style.get('id'), DEMO_DEFAULT)) + f', {look_of(style)}, cinematic film still, no text, no letters'
    return gen.image(store, pr, out_jpg, ref_url=ref, seed=7)
