"""ستايل «استوديو 3D»: the story is acted by the studio's own 3D characters, in the studio's places, with its objects and animals.

Same frame pipeline as toon3d (headless Chromium workers, budget-based resolution, subtitles and sound from render.py),
but the page is engine/studio3d/episode.html (built with the studio builder), and the cast comes from data/studio.json.
Only this style reads the studio: the other styles never change.
"""
import hashlib, json, os, re, shutil, tempfile
import numpy as np

from . import store, ai, studio, progress as checkpoints
from . import toon3d as T
from . import render as R2

FPS = R2.FPS
WEB = os.path.join(os.path.dirname(__file__), 'studio3d')
FONT = os.path.join(os.path.dirname(__file__), 'toon3d', 'fonts', 'Lalezar-Regular.ttf')

# which studio places fit the planner's backgrounds (matched on the place name and tags)
BG_WORDS = {'market': ['سوق', 'بقالة', 'دكان'], 'desert': ['صحراء', 'كثبان', 'بادية', 'مخيم', 'بر'], 'garden': ['حديقة', 'واحة', 'مزرعة', 'نخيل'],
            'house': ['مجلس', 'بيت', 'مطبخ', 'طين', 'صالة'], 'room': ['غرفة', 'صالة', 'مجلس', 'فصل', 'عيادة', 'كوفي', 'مطبخ', 'مكتب'], 'palace': ['قصر', 'مجلس'],
            'sea': ['بحر', 'كورنيش', 'شاطئ'], 'street': ['مدينة', 'شارع', 'حارة', 'جبل', 'قرية']}
# planner objects -> studio objects (by name words)
OBJ_WORDS = {'tea': ['استكانة', 'شاي'], 'food': ['كبسة', 'صحن', 'أكل'], 'chest': ['صندوق', 'كنز'], 'coins': ['كنز', 'صندوق'], 'money_bag': ['كنز'],
             'lamp': ['فانوس'], 'palm': ['نخلة'], 'phone': ['جوال'], 'book': ['كتاب'], 'star': ['كأس'], 'heart': ['هدية'],
             'camel': ['جمل'], 'horse': ['حصان'], 'sheep': ['خروف'], 'flock': ['خروف'], 'goat': ['تيس'], 'cow': ['بقرة'], 'dog': ['كلب'], 'cat': ['قطو'],
             'birds': ['صقر', 'دجاجة', 'ببغاء']}
MODERN = ('tee', 'hoodie', 'jacket', 'tank', 'shirt')


def _h(s): return int(hashlib.md5(str(s).encode()).hexdigest()[:8], 16)


ANIMAL_WORDS = {'cat': ['قط', 'قطو', 'بس', 'هر'], 'dog': ['كلب', 'ذيب', 'ذئب', 'جرو'], 'fox': ['ثعلب'], 'bear': ['دب', 'غرير', 'باندا'],
                'rabbit': ['أرنب', 'ارنب'], 'mouse': ['فأر', 'فار', 'جرذ'], 'monkey': ['قرد'], 'lion': ['أسد', 'اسد', 'نمر', 'شبل']}


def _species(c):
    name = str(c.get('name', ''))
    for sp, words in ANIMAL_WORDS.items():
        if any(w in name for w in words): return sp
    return 'human'


def _gender_age(c):
    t = c.get('type', 'man')
    g = 'f' if t in ('woman', 'old_woman', 'girl') or c.get('head') == 'scarf' else 'm'
    age = 'child' if t in ('boy', 'girl') else 'old' if t.startswith('old') else 'adult'
    return g, age


def _studio_profile(x, spec):
    tr = studio._traits(x, spec)
    h = ((spec or {}).get('body') or {}).get('height', 1.25)
    va = str((x.get('voice') or {}).get('age', ''))
    age = {'child': 'child', 'old': 'old', 'young': 'adult', 'middle': 'adult'}.get(va) or ('child' if h < 1.4 else 'old' if (x.get('bio') or {}).get('age', '').startswith(('٧', '٦')) else 'adult')
    return tr['gender'], age, spec.get('species', 'human')


def spec_from_plan(c, era):
    """a character the studio does not have: built from the planner's description (type, skin, clothes, headwear)"""
    t = c.get('type', 'man'); g, age = _gender_age(c)
    skins = {'light': '#F1C9A5', 'fair': '#F1C9A5', 'tan': '#D6A06E', 'medium': '#C48A5C', 'brown': '#A9714A', 'dark': '#7A4E32', 'black': '#5E3A24'}
    sk = skins.get(str(c.get('skin', '')).lower(), '#C48A5C')
    top, bottom = c.get('top') or '#2f6f7a', c.get('bottom') or '#2C2825'
    head = c.get('head', 'hair'); ex = c.get('extras') or []
    body = {'man': {'height': 1.76}, 'big_man': {'height': 1.82, 'build': 1.3, 'belly': 0.8}, 'old_man': {'height': 1.7, 'belly': 0.3},
            'woman': {'height': 1.62}, 'old_woman': {'height': 1.55, 'belly': 0.3}, 'boy': {'height': 1.22}, 'girl': {'height': 1.18}}.get(t, {'height': 1.7})
    trad = era == 'old' or head in ('ghutra', 'turban', 'scarf')
    spec = {'body': body, 'skin': sk, 'face': {'eyes': 'big' if age == 'child' else 'round', 'lashes': g == 'f'},
            'hair': {'style': 'ponytail' if g == 'f' else 'bald' if t == 'old_man' else 'short', 'color': '#d9d9d9' if age == 'old' else '#2A221C'},
            'top': {'type': ('abaya' if g == 'f' else 'thobe') if trad else ('dress' if t == 'girl' else 'shirt' if age == 'adult' else 'tee'), 'color': top, 'print': 'none'},
            'bottom': {'type': 'none' if trad else 'jeans', 'color': bottom},
            'shoes': {'type': 'sandals' if trad else 'sneakers', 'color': '#6b4428', 'trim': '#3a2418', 'sole': '#e8dcc8'},
            'headwear': {'type': {'ghutra': 'ghutra', 'turban': 'turban', 'scarf': 'hijab', 'cap': 'cap', 'beanie': 'beanie'}.get(head, 'hijab' if g == 'f' and trad else 'none'),
                         'color': c.get('head_color') or ('#ffffff' if head == 'ghutra' else '#1b1b1d'), 'color2': '#1a1418'},
            'extras': {'beard': 'full' if 'beard' in ex or t == 'old_man' else 'none', 'mustache': 'mustache' in ex, 'glasses': 'round' if 'glasses' in ex else 'none', 'chain': False}}
    if 'crown' in ex: spec['headwear'] = {'type': 'crown', 'color': '#e3b23c'}
    return studio.clean_char(spec)


def _old_times(spec, g):
    """an old story: keep the studio character's face and body, but dress it in traditional clothes"""
    if (spec.get('top') or {}).get('type') in MODERN:
        col = (spec.get('top') or {}).get('color', '#f4f1ea')
        spec['top'] = {'type': 'abaya' if g == 'f' else 'thobe', 'color': '#1b1b1d' if g == 'f' else '#efe9dc', 'print': 'none'}
        spec['bottom'] = {'type': 'none', 'color': col}
        spec['shoes'] = {'type': 'sandals', 'color': '#6b4428', 'trim': '#3a2418', 'sole': '#e8dcc8'}
        if (spec.get('headwear') or {}).get('type') in (None, 'none', 'cap', 'beanie', 'bandana'):
            spec['headwear'] = {'type': 'hijab' if g == 'f' else 'ghutra', 'color': '#1b1b1d' if g == 'f' else '#ffffff', 'color2': '#1a1418'}
        for k in ('chain', 'backpack', 'watch'): spec.setdefault('extras', {})[k] = False
        spec.pop('addons', None)
    return spec


def cast(plan, settings):
    """Give every story character a studio actor (Claude matches by role, age, gender and personality; a rule-based match if that fails)."""
    L = studio.lib(); era = plan.get('era', 'modern')
    pool = []
    for x in L.get('items', []):
        if x.get('kind') != 'char' or x.get('status') != 'ready' or not x.get('spec_path'): continue
        spec = store.load(os.path.join(store.ROOT, x['spec_path']), None)
        if spec: pool.append((x, spec))
    pcs = {k: v for k, v in (plan.get('characters') or {}).items() if isinstance(v, dict)}
    chosen = {}
    people = {k: v for k, v in pcs.items() if v.get('type') != 'light' and not v.get('light')}
    fixed = ((plan.get('studio') or {}).get('cast') or {})   # chosen at the first drawing: keep the same actors
    for pid, aid in fixed.items():
        if pid in people and any(x['id'] == aid for x, _ in pool): chosen[pid] = aid
    if pool and people and len(chosen) < len(people):
        try:
            st = dict(settings); st['llm_provider'] = 'claude' if os.environ.get('ANTHROPIC_API_KEY') else st.get('llm_provider')
            roster = [{'id': x['id'], 'name': x.get('name'), 'gender': _studio_profile(x, s)[0], 'age': _studio_profile(x, s)[1], 'species': s.get('species', 'human'),
                       'personality': (x.get('bio') or {}).get('type', ''), 'about': (x.get('bio') or {}).get('personality', '') or x.get('desc', '')} for x, s in pool]
            r = ai.chat('You cast a cartoon. Answer JSON only.',
                        f"Story: {plan.get('story_summary', '')}\nEra: {era}\nStory characters: {json.dumps({k: {'name': v.get('name'), 'type': v.get('type'), 'head': v.get('head')} for k, v in people.items()}, ensure_ascii=False)}\n"
                        f"Our studio actors: {json.dumps(roster, ensure_ascii=False)}\n"
                        'Give each story character the studio actor that fits best: same gender and age group, a personality that suits the role '
                        '(a villain gets a dark or sly actor, a kind elder a warm one), a human for a person and the matching animal for an animal. '
                        'Use each actor once. If nobody fits, use null. {"cast": {"<story id>": "<actor id or null>"}}', st, max_tokens=900)
            used = set(chosen.values())
            for pid, aid in ((r or {}).get('cast') or {}).items():
                if pid in people and pid not in chosen and aid and aid not in used and any(x['id'] == aid for x, _ in pool):
                    chosen[pid] = aid; used.add(aid)
        except Exception as e:
            print('casting by Claude failed, matching by rules:', e)
    used = set(chosen.values())
    for pid, c in people.items():   # rules for anyone left (and a sanity check on gender and age)
        g, age = _gender_age(c)
        if pid in chosen:
            x, s = next((x, s) for x, s in pool if x['id'] == chosen[pid])
            sg, sa, sp = _studio_profile(x, s)
            if sg != g or (age == 'child') != (sa == 'child'):
                used.discard(chosen.pop(pid))
            else: continue
        cands = []; want = _species(c)
        for x, s in pool:
            if x['id'] in used or s.get('species', 'human') != want: continue
            if want != 'human': cands.append((0, _h(pid + x['id']), x)); continue
            sg, sa, _ = _studio_profile(x, s)
            if sg != g or (age == 'child') != (sa == 'child'): continue
            cands.append((0 if (age == 'old') == (sa == 'old') else 1, _h(pid + x['id']), x))
        if cands:
            x = sorted(cands, key=lambda z: z[:2])[0][2]; chosen[pid] = x['id']; used.add(x['id'])
    out, names = {}, {}
    for pid, c in pcs.items():
        if c.get('type') == 'light' or c.get('light'):
            out[pid] = {'light': True}; continue
        if pid in chosen:
            x, s = next((x, s) for x, s in pool if x['id'] == chosen[pid])
            s = json.loads(json.dumps(s))
            if era == 'old': s = _old_times(s, _gender_age(c)[0])
            out[pid] = {'spec': s, 'studio': x['id']}; names[pid] = {'role': c.get('name', pid), 'actor': x.get('name', ''), 'studio_id': x['id']}
        else:
            sp = spec_from_plan(c, era); want = _species(c)
            if want != 'human':   # an animal the studio lacks: built as that animal in plain clothes
                sp.update(species=want, skin={'cat': '#E8963A', 'dog': '#C98A4A', 'fox': '#E0702A', 'bear': '#6b4428', 'rabbit': '#EFEFEF', 'mouse': '#9a9aa0', 'monkey': '#8a5a35', 'lion': '#D9A23C'}[want])
                sp['hair'] = {'style': 'afro' if want == 'lion' else 'bald', 'color': '#a0673a'}; sp['headwear'] = {'type': 'none'}
                sp['animal'] = {'muzzle': '#F3E3CF', 'nose': '#2a1a12', 'whiskers': want in ('cat', 'fox', 'mouse', 'rabbit', 'lion'), 'stripes': False, 'stripe': '#333333'}
                sp = studio.clean_char(sp)
            out[pid] = {'spec': sp}; names[pid] = {'role': c.get('name', pid), 'actor': '', 'studio_id': ''}
    return out, names


def _match(words, items):
    for x in items:
        text = ' '.join([x.get('name', ''), x.get('desc', ''), ' '.join(x.get('tags') or [])])
        if any(w in text for w in words): return x
    return None


BUILTIN_PLACES = os.path.join(WEB, 'places_builtin.json')
BG_DEFAULT = {'room': 'lib-pl-living', 'house': 'lib-pl-majlis', 'palace': 'lib-pl-majlis', 'market': 'lib-pl-souq', 'desert': 'lib-pl-dunes',
              'garden': 'lib-pl-park', 'sea': 'lib-pl-corniche', 'street': 'lib-pl-street'}
NIGHT_DEFAULT = {'street': 'lib-pl-citynight', 'desert': 'lib-pl-desertcamp', 'market': 'lib-pl-citynight'}
# planner objects the library may lack -> ready-made objects (engine/studio3d props catalog)
OBJ_BUILTIN = {'tea': 'tea_tray', 'lamp': 'lantern', 'lantern': 'lantern', 'palm': 'palm', 'chest': 'crate', 'tree': 'tree', 'table': 'table', 'chair': 'chair',
               'car': 'car', 'tent': 'tent', 'fire': 'campfire', 'campfire': 'campfire', 'boat': 'boat', 'bed': 'bed', 'sofa': 'sofa', 'tv': 'tv', 'plant': 'plant',
               'rock': 'rock', 'jar': 'jar', 'coffee': 'coffee_set', 'dallah': 'coffee_set', 'food': 'tea_tray', 'bench': 'bench', 'books': 'bookshelf', 'desk': 'desk',
               'fridge': 'fridge', 'board': 'board', 'ball': None}


def place_pool():
    """every place we can film in: the studio's own (3D sets first) and the built-in set library"""
    pool = {}
    try: builtin = json.load(open(BUILTIN_PLACES, encoding='utf-8'))
    except Exception: builtin = {}
    for pid, x in builtin.items():
        pool[pid] = {'id': pid, 'name': x.get('name', pid), 'desc': x.get('desc', ''), 'tags': x.get('tags') or [], 'spec': x['spec'], 'src': 'builtin'}
    L = studio.lib()
    for x in L.get('items', []):
        if x.get('kind') != 'place' or x.get('status') != 'ready' or not x.get('spec_path'): continue
        sp = store.load(os.path.join(store.ROOT, x['spec_path']), None)
        if not sp: continue
        pool[x['id']] = {'id': x['id'], 'name': x.get('name', ''), 'desc': x.get('desc', ''), 'tags': x.get('tags') or [], 'spec': sp, 'src': 'set' if sp.get('set') else 'photo'}
    return pool


def pick_places(shots, pool, scene_texts=None, summary='', fixed=None):
    """one place per scene: Claude reads the scenes and picks from our places; otherwise the background words decide"""
    pick = {int(k): v for k, v in (fixed or {}).items() if str(k).isdigit() and v in pool and int(k) < len(shots)}
    names = [{'id': p['id'], 'name': p['name'], 'about': p['desc'][:80]} for p in pool.values() if p['src'] != 'photo' or p['id'] == 'lib-pl-farm']
    if os.environ.get('ANTHROPIC_API_KEY') and names and len(pick) < len(shots):
        try:
            st = dict(store.settings()); st['llm_provider'] = 'claude'
            sc = [{'i': i, 'bg': sh['set'], 'night': sh.get('time') == 'night', 'text': (scene_texts or {}).get(i, '')[:160]} for i, sh in enumerate(shots)]
            r = ai.chat('You pick film locations for a cartoon. Answer JSON only.',
                        f"Story: {summary[:400]}\nScenes: {json.dumps(sc, ensure_ascii=False)}\nOur places: {json.dumps(names, ensure_ascii=False)}\n"
                        'For every scene pick the place that fits what happens there (a kitchen for cooking, a majlis for guests, a desert camp at night...). '
                        'Scenes that happen in the same location keep the same place. {"scenes": {"<i>": "<place id>"}}', st, max_tokens=900)
            for k, v in ((r or {}).get('scenes') or {}).items():
                if v in pool and str(k).isdigit() and int(k) not in pick: pick[int(k)] = v
        except Exception as e:
            print('places by Claude failed, picking by words:', e)
    for i, sh in enumerate(shots):
        if i in pick: continue
        bg, night = sh['set'], sh.get('time') == 'night'
        words = BG_WORDS.get(bg, [])
        cands = sorted([p for p in pool.values() if p['src'] != 'photo' and any(w in ' '.join([p['name'], ' '.join(p['tags'])]) for w in words)], key=lambda p: (p['src'] == 'builtin', p['id']))
        if night and bg in NIGHT_DEFAULT and NIGHT_DEFAULT[bg] in pool: pick[i] = NIGHT_DEFAULT[bg]
        elif cands and cands[0]['src'] != 'builtin': pick[i] = cands[0]['id']   # the studio's own place first
        elif BG_DEFAULT.get(bg) in pool: pick[i] = BG_DEFAULT[bg]
    return pick


def resources(shots, web, scene_texts=None, summary='', fixed=None):
    """places for the scenes (3D sets, with a night version when needed) and objects for the planner's props"""
    L = studio.lib(); items = [x for x in L.get('items', []) if x.get('status') == 'ready']
    pool = place_pool(); pick = pick_places(shots, pool, scene_texts, summary, fixed)
    resources.picks = {str(k): v for k, v in pick.items()}
    places = {}
    for i, sh in enumerate(shots):
        pid = pick.get(i)
        if not pid: continue
        p = pool[pid]; night = sh.get('time') == 'night'
        key = pid + ('@night' if night and p['src'] != 'photo' else '')
        if key not in places:
            sp = json.loads(json.dumps(p['spec']))
            if p['src'] == 'photo':
                src = os.path.join(store.ROOT, sp.get('backdrop', ''))
                if os.path.exists(src):
                    shutil.copy(src, os.path.join(web, f'place_{pid}.jpg')); sp['backdrop'] = f'place_{pid}.jpg'; sp['backdropH'] = 0.62; sp['backdropR'] = 1.25
                else: sp.pop('backdrop', None)
            elif night: sp['time'] = 'night'
            # library objects named in the dressing ("item": id) come in as their own specs
            for d in sp.get('dressing') or []:
                if d.get('item') and not d.get('spec'):
                    it = next((x for x in items if x['id'] == d['item'] and x.get('spec_path')), None)
                    if it: d['spec'] = store.load(os.path.join(store.ROOT, it['spec_path']), None)
            places[key] = sp
        sh['place'] = key
    objects = {}
    objs = [x for x in items if x.get('kind') in ('prop', 'animal') and x.get('spec_path')]
    want = {p['type'] for sh in shots for p in sh['props3d'] + sh['props']}
    for typ in want:
        x = _match(OBJ_WORDS.get(typ, [typ]), objs)
        if x:
            sp = store.load(os.path.join(store.ROOT, x['spec_path']), None)
            if sp: objects[typ] = sp; continue
        if OBJ_BUILTIN.get(typ): objects[typ] = {'builtin': OBJ_BUILTIN[typ], 'style': 'clay'}
    return places, objects


def web_dir(dst):
    if os.path.exists(dst): shutil.rmtree(dst)
    os.makedirs(dst)
    for f in ('studio3d.js', 'episode.js'): shutil.copy(os.path.join(WEB, f), dst)
    shutil.copy(os.path.join(WEB, 'episode.html'), os.path.join(dst, 'index.html'))
    if os.path.exists(FONT): shutil.copy(FONT, dst)
    return dst


class RendererStudio(T.RendererToon):
    def prerender(self, tmp, progress=None):
        T.ensure_browser()
        web = web_dir(os.path.join(tmp, 'web'))
        budget = float((self.style or {}).get('budget_min', 40)) * 60
        workers = int(os.environ.get('TOON3D_WORKERS') or max(1, min(4, os.cpu_count() or 2)))
        st = T.stage_plan(self, self.plan)
        castmap, self.cast_names = cast(self.plan, store.settings())
        st['cast'] = castmap; st.pop('chars', None)
        texts = {}
        for i, (t0, t1, sc) in enumerate(getattr(self, 'scenes', []) or []):
            texts[i] = ' '.join((g.get('text') or '') for g in (self.segs or []) if g.get('start', 0) >= t0 - 0.05 and g.get('start', 0) < t1)
        st['places'], st['objects'] = resources(st['shots'], web, texts, (self.plan or {}).get('story_summary') or (self.plan or {}).get('description', ''), ((self.plan or {}).get('studio') or {}).get('places'))
        self.studio_picks = {'cast': {k: v['studio_id'] for k, v in self.cast_names.items() if v.get('studio_id')}, 'places': getattr(resources, 'picks', {})}
        total = st['total']; plan_path = os.path.join(web, 'plan.json')
        def write_stage(w, h):
            st['w'], st['h'] = w, h
            with open(plan_path, 'w', encoding='utf-8') as fh: json.dump(st, fh, ensure_ascii=False)
        write_stage(720, 1280)
        pdir = os.path.join(tmp, 'probe')
        spf = T.probe(web, pdir, total)
        estimate = spf * total
        w, h = next(((w, h) for w, h in ((1080, 1920), (900, 1600)) if estimate * (w / 720) ** 2 * 1.15 <= budget), (720, 1280))
        step = 2 if estimate > budget * 1.1 else 1
        frames = T._source_frames(st, step)
        print(f'studio3d: {w}x{h}, {len(frames)} drawings for {total} frames, {spf:.2f}s per sample, {workers} workers, '
              f'cast {json.dumps(self.cast_names, ensure_ascii=False)}', flush=True)
        self.frames_dir = os.path.join(tmp, 'frames'); os.makedirs(self.frames_dir, exist_ok=True)
        if w == 720:
            for f in frames[:4]:
                src = os.path.join(pdir, f'f{f:05d}.jpg')
                if os.path.exists(src): shutil.copy(src, self.frames_dir)
        else:
            write_stage(w, h)
        T.render_all(web, self.frames_dir, frames, workers, progress=progress)
        self.story_frames = total
        self.sources = list(range(total))
        if step == 2:
            drawn = set(frames)
            for i in range(1, total, 2):
                if i not in drawn: self.sources[i] = i - 1
        self._cache = {}


def render(plan, transcript, main_audio, out_path, style=None, mascot=None, lesson='', brand='ركن هادئ',
           intro_audio=None, outro_audio=None, subscribe=True, preview=False, progress=None, sfx=True, **_):
    import subprocess
    tmp = tempfile.mkdtemp()
    outro_text_dur = 4.5 if (lesson or subscribe) and not outro_audio else 0
    wav, i_d, s_d, o_d = R2.build_audio(main_audio, intro_audio, outro_audio, os.path.join(tmp, 'mix.wav'), outro_pad=outro_text_dur)
    rr = RendererStudio(plan, transcript, style, mascot, lesson, brand, i_d, o_d, R2.envelope(wav), s_d, subscribe)
    checkpoints.phase('probe')
    rr.prerender(tmp, progress)
    if sfx: checkpoints.phase('mix'); wav = R2.add_sfx(rr, wav, tmp, (style or {}).get('world'), sfx if isinstance(sfx, str) else 'light')
    n = int(rr.total * FPS); tmp_out = out_path + '.part.mp4'
    checkpoints.phase('encode', 0, n)
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{R2.W}x{R2.H}', '-r', str(FPS), '-i', '-',
                           '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', tmp_out], stdin=subprocess.PIPE)
    for f in range(n):
        pr.stdin.write(np.ascontiguousarray(rr.frame(f / FPS)).tobytes())
        if (f + 1) % 30 == 0: checkpoints.phase('encode', f + 1, n)
    pr.stdin.close()
    if pr.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp_out, out_path)
    checkpoints.phase('encode', n, n)
    render.cast_names = getattr(rr, 'cast_names', {}); render.studio = getattr(rr, 'studio_picks', None)
    shutil.rmtree(tmp, ignore_errors=True)
    return rr.total
