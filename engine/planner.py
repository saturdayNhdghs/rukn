"""Ask the text model to turn a transcript into a cartoon scene plan, and to edit scenes on request."""
import copy, json, random
from . import ai
from .draw import TYPES, ARMS, EXPRS, FLOOR, SKINS

BGS = [b for b in FLOOR if b != 'card']
PROPS = ['coins', 'chest', 'money_bag', 'sack', 'table', 'tea', 'food', 'book', 'lamp', 'door', 'heart', 'star', 'phone', 'key', 'camel', 'palm']
HEAD_PROPS = ['question', 'exclaim', 'hearts', 'dizzy', 'sweat', 'thought', 'speech']
ICONS = ['storm', 'heart', 'coin', 'sea', 'food', 'house', 'idea', 'question']
EFFECTS = ['shake', 'fight', 'flash', 'rain', 'door_open']
HEADS = ['hair', 'beanie', 'cap', 'ghutra', 'turban', 'scarf', 'none']
EXTRAS = ['mask', 'beard', 'mustache', 'glasses', 'bandage', 'sweat', 'tear']

SCHEMA = f"""
You are the director of a short vertical cartoon (YouTube Short) made from an Arabic story audio.
You get the transcript split into numbered segments. Plan the cartoon as JSON ONLY, no prose.

JSON shape:
{{
 "title": "catchy Arabic title, max 60 chars, no emoji",
 "description": "1-2 Arabic sentences teasing the story, no spoilers",
 "tags": ["3-6 Arabic tags"],
 "lesson": "one short Arabic sentence: the moral (may be empty)",
 "characters": {{ "<id>": {{"name": "Arabic name", "type": one of {list(TYPES)}, "skin": one of {list(SKINS)},
     "top": "#hex clothes color", "bottom": "#hex pants color", "pattern": "plain|stripes",
     "head": one of {HEADS}, "head_color": "#hex", "extras": subset of {EXTRAS[:5]} }} }},
 "speakers": ["<character id or 'narrator'> for EVERY segment, same count and order as the segments"],
 "scenes": [ {{
    "from": <first segment index of this scene>,
    "bg": one of {BGS}, "night": true|false, "dream": true|false,
    "actors": [ {{"id": "<character id>", "x": 0.15..0.85 OR [x_start, x_end] to walk, "move": [0..1, 0..1] (when the walk happens, fraction of scene),
                 "pose": "stand|sit|lie|run", "seat": "chair|stool|cushion|none" (only with sit), "facing": "left|right",
                 "arms": one of {list(ARMS)}, "expr": one of {list(EXPRS)}, "enter": "none|left|right|top|fade", "exit": "none|left|right|fade",
                 "extras": optional temporary extras like ["sweat"] or ["bandage"], "scale": optional 0.7..1.1 }} ],
    "props": [ {{"type": one of {PROPS} , "x": 0..1, "y": optional 0..1 (omit to stand on the floor), "at": 0..1, "until": optional 0..1, "scale": optional}}
               OR head bubbles {{"type": one of {HEAD_PROPS}, "on": "<character id>", "at": 0..1, "until": optional, "icon": one of {ICONS} (for thought), "text": "max 4 Arabic words (for speech)"}} ],
    "effects": [ {{"type": one of {EFFECTS}, "at": 0..1, "until": 0..1, "x": 0..1 (fight position), "ids": ["characters hidden inside the fight cloud"]}} ],
    "changes": [ {{"at": 0..1, "id": "<character id>", any actor field to change mid-scene, e.g. "expr": "sparkle", "arms": "raise", "pose": "sit", "hide": true}} ]
 }} ]
}}

Rules:
- 3 to 8 scenes. A new scene when place or situation changes. Scenes are in order and "from" increases; the first scene has "from": 0.
- Max 3 actors per scene. Keep each character's look identical across scenes. Spread actors: x between 0.15 and 0.85, at least 0.22 apart.
- A lying character (pose lie) needs x between 0.4 and 0.6 and space around it.
- Characters that talk to each other face each other (left one faces right). Sitting needs a seat.
- Match the words: show objects the story mentions (gold -> chest/coins, money -> money_bag), use thought bubbles for dreams/ideas,
  "dream": true with bg "sea"/"garden" etc for dream scenes, "fight" effect for beatings (hide the fighters via "ids"), "dizzy" + "bandage" after a beating.
- Use "changes" to make faces react at the right moment (surprised, sparkle at treasure, love when touched, angry, scared).
- Speakers: who is talking in each segment ('narrator' if the storyteller narrates). Mouths move for the speaker.
- Be visual, funny and clear. Never show violence beyond the cartoon fight cloud. No religious figures drawn.
- Names in Arabic. Output strictly valid JSON.
"""


def transcript_lines(tr):
    return '\n'.join(f"[{i}] ({s['start']:.1f}-{s['end']:.1f}s) {s['text']}" for i, s in enumerate(tr['segments']))


def make_plan(tr, settings, style=None, hint=''):
    user = 'Segments:\n' + transcript_lines(tr)
    if style and style.get('notes'): user += '\n\nVisual style notes from the channel owner: ' + style['notes']
    if style and style.get('prefer_bgs'): user += '\nPreferred backgrounds: ' + ', '.join(style['prefer_bgs'])
    if hint: user += '\n\nExtra instruction: ' + hint
    try:
        plan = ai.chat(SCHEMA, user, settings, max_tokens=7000)
        return sanitize(plan, tr)
    except Exception as e:
        print('planner failed, using fallback:', e)
        return fallback(tr)


def edit_plan(plan, tr, scene_idx, request, settings):
    sys = SCHEMA + '\nYou now EDIT an existing plan. Return the FULL updated plan JSON. Change only what the request asks.'
    user = ('Segments:\n' + transcript_lines(tr) + '\n\nCurrent plan:\n' + json.dumps(plan, ensure_ascii=False) +
            f'\n\nOwner request for scene index {scene_idx} (0-based; -1 means whole video): {request}')
    try:
        new = ai.chat(sys, user, settings, max_tokens=8000)
        return sanitize(new, tr)
    except Exception as e:
        print('edit failed:', e)
        return plan


def _num(v, lo, hi, d):
    try: return min(max(float(v), lo), hi)
    except Exception: return d


def _hex(v, d):
    v = str(v or '')
    return v if v.startswith('#') and len(v) in (4, 7) else d


def sanitize(p, tr):
    n = len(tr['segments'])
    out = {'title': str(p.get('title', ''))[:90], 'description': str(p.get('description', ''))[:600],
           'tags': [str(t)[:30] for t in (p.get('tags') or [])][:8], 'lesson': str(p.get('lesson', ''))[:120]}
    chars = {}
    for cid, c in (p.get('characters') or {}).items():
        if not isinstance(c, dict): continue
        cid = str(cid)[:24]
        chars[cid] = {'name': str(c.get('name', cid))[:30], 'type': c.get('type') if c.get('type') in TYPES else 'man',
                      'skin': c.get('skin') if c.get('skin') in SKINS else 'tan', 'top': _hex(c.get('top'), '#4a78c2'),
                      'bottom': _hex(c.get('bottom'), '#2f2f3a'), 'pattern': 'stripes' if c.get('pattern') == 'stripes' else 'plain',
                      'head': c.get('head') if c.get('head') in HEADS else 'hair', 'head_color': _hex(c.get('head_color'), '#2b2b36'),
                      'extras': [e for e in (c.get('extras') or []) if e in EXTRAS]}
    if not chars: return fallback(tr)
    out['characters'] = chars
    sp = [s if s in chars else 'narrator' for s in (p.get('speakers') or [])][:n]
    out['speakers'] = sp + ['narrator'] * (n - len(sp))
    scenes = []
    for sc in p.get('scenes') or []:
        if not isinstance(sc, dict): continue
        s = {'from': int(_num(sc.get('from', 0), 0, max(n - 1, 0), 0)), 'bg': sc.get('bg') if sc.get('bg') in BGS else 'room',
             'night': bool(sc.get('night')), 'dream': bool(sc.get('dream'))}
        acts = []
        for a in (sc.get('actors') or [])[:4]:
            if a.get('id') not in chars: continue
            x = a.get('x', 0.5)
            x = [_num(x[0], -0.1, 1.1, .3), _num(x[1], -0.1, 1.1, .6)] if isinstance(x, list) and len(x) == 2 else _num(x, 0.08, 0.92, 0.5)
            aa = {'id': a['id'], 'x': x, 'pose': a.get('pose') if a.get('pose') in ('stand', 'sit', 'lie', 'run', 'walk') else 'stand',
                  'facing': 'left' if a.get('facing') == 'left' else 'right', 'arms': a.get('arms') if a.get('arms') in ARMS else 'rest',
                  'expr': a.get('expr') if a.get('expr') in EXPRS else 'normal', 'enter': a.get('enter') if a.get('enter') in ('left', 'right', 'top', 'fade') else 'none',
                  'exit': a.get('exit') if a.get('exit') in ('left', 'right', 'fade') else 'none',
                  'extras': [e for e in (a.get('extras') or []) if e in EXTRAS]}
            if aa['pose'] == 'sit': aa['seat'] = a.get('seat') if a.get('seat') in ('chair', 'stool', 'cushion', 'none') else 'stool'
            if isinstance(a.get('move'), list) and len(a['move']) == 2: aa['move'] = [_num(a['move'][0], 0, 1, 0), _num(a['move'][1], 0, 1, .6)]
            if a.get('scale') is not None: aa['scale'] = _num(a['scale'], 0.6, 1.15, 0.9)
            acts.append(aa)
        s['actors'] = acts
        props = []
        for q in (sc.get('props') or [])[:8]:
            t = q.get('type')
            if t in HEAD_PROPS and q.get('on') in chars:
                pp = {'type': t, 'on': q['on'], 'at': _num(q.get('at', 0), 0, 1, 0)}
                if t == 'thought': pp['icon'] = q.get('icon') if q.get('icon') in ICONS else 'question'
                if t == 'speech': pp['text'] = ' '.join(str(q.get('text', '')).split()[:5])
            elif t in PROPS:
                pp = {'type': t, 'x': _num(q.get('x', .5), 0, 1, .5), 'at': _num(q.get('at', 0), 0, 1, 0)}
                if q.get('y') is not None: pp['y'] = _num(q['y'], 0.3, 0.75, 0.6)
                if q.get('scale') is not None: pp['scale'] = _num(q['scale'], 0.4, 1.8, 1)
            else:
                continue
            if q.get('until') is not None: pp['until'] = _num(q['until'], 0, 1, 1)
            props.append(pp)
        s['props'] = props
        effs = []
        for e in (sc.get('effects') or [])[:4]:
            if e.get('type') not in EFFECTS: continue
            ee = {'type': e['type'], 'at': _num(e.get('at', 0), 0, 1, 0), 'until': _num(e.get('until', 1), 0, 1, 1)}
            if e['type'] == 'fight':
                ee['x'] = _num(e.get('x', .45), .2, .8, .45); ee['ids'] = [i for i in (e.get('ids') or []) if i in chars]
            effs.append(ee)
        s['effects'] = effs
        chs = []
        for ch in (sc.get('changes') or [])[:10]:
            if ch.get('id') not in chars: continue
            cc = {'id': ch['id'], 'at': _num(ch.get('at', 0), 0, 1, 0)}
            for k in ('expr', 'arms', 'pose', 'facing', 'seat', 'hide', 'extras', 'x'):
                if k in ch: cc[k] = ch[k]
            if cc.get('expr') not in EXPRS: cc.pop('expr', None)
            if cc.get('arms') not in ARMS: cc.pop('arms', None)
            chs.append(cc)
        s['changes'] = chs
        scenes.append(s)
    scenes.sort(key=lambda z: z['from'])
    if not scenes: return fallback(tr)
    scenes[0]['from'] = 0
    out['scenes'] = scenes
    return out


def fallback(tr):
    """Simple storyteller video used if the model fails: the narrator tells the story in a few settings."""
    n = len(tr['segments'])
    bgs = ['room', 'garden', 'street', 'desert', 'palace']
    chars = {'teller': {'name': 'الراوي', 'type': 'old_man', 'skin': 'tan', 'top': '#f4f4f4', 'bottom': '#2f2f3a', 'pattern': 'plain',
                        'head': 'ghutra', 'head_color': '#ffffff', 'extras': ['beard']}}
    scenes = []
    step = max(3, n // 4 or 1)
    for k, i in enumerate(range(0, max(n, 1), step)):
        scenes.append({'from': i, 'bg': bgs[k % len(bgs)], 'night': False, 'dream': False,
                       'actors': [{'id': 'teller', 'x': 0.5, 'pose': 'sit', 'seat': 'cushion', 'facing': 'right' if k % 2 else 'left',
                                   'arms': 'rest', 'expr': 'happy', 'enter': 'none', 'exit': 'none', 'extras': []}],
                       'props': [{'type': 'tea', 'x': 0.72, 'at': 0}], 'effects': [], 'changes': []})
    return {'title': '', 'description': '', 'tags': [], 'lesson': '', 'characters': chars, 'speakers': ['teller'] * n, 'scenes': scenes}


STORY_SYS = """You write short Arabic stories for a YouTube Shorts channel. Output JSON only:
{"title": "...", "story": "...", "lesson": "..."}
- story: 110 to 150 words, simple Arabic (light Gulf/Saudi flavour is fine), vivid, funny or touching, with dialogue lines,
  ending with a twist or a punchline. Use punctuation (، . ؟) so it reads well aloud. No emoji. Nothing sectarian, no real living people.
- lesson: one short sentence moral."""


def write_story(topic, settings):
    return ai.chat(STORY_SYS, 'الموضوع: ' + topic, settings, max_tokens=1500)


STYLE_SYS = """You analyse frames from a short video the channel owner likes, plus their notes, and return a style JSON for our cartoon renderer:
{"name": "short Arabic name", "notes": "English notes for the scene director about mood, pace and look",
 "palette": {"wall_top": "#hex", "wall_bottom": "#hex", "floor": "#hex", "rug": "#hex", "chair": "#hex", "sky": "#hex", "card_top": "#hex", "card_bottom": "#hex"},
 "pace": 0.8..1.4, "caption_size": 60..84, "prefer_bgs": subset of ["room","palace","house","street","market","desert","sea","garden"]}
Pick colours that echo the frames. JSON only."""


def analyse_style(frames, notes, settings):
    st = ai.chat(STYLE_SYS, 'Owner notes: ' + (notes or 'none'), settings, max_tokens=1200, images=frames)
    pal = {k: _hex(v, None) for k, v in (st.get('palette') or {}).items()}
    return {'name': str(st.get('name', 'ستايل جديد'))[:30], 'notes': str(st.get('notes', ''))[:600] + ('\n' + notes if notes else ''),
            'palette': {k: v for k, v in pal.items() if v}, 'pace': _num(st.get('pace', 1), 0.7, 1.5, 1),
            'caption_size': int(_num(st.get('caption_size', 70), 56, 90, 70)),
            'prefer_bgs': [b for b in (st.get('prefer_bgs') or []) if b in BGS]}


FIX_SYS = """You correct Arabic speech-to-text output. The audio is a short spoken story (often Egyptian or Gulf dialect, sometimes a sheikh telling a funny story).
The recogniser makes mistakes: wrong letters, split or merged words, words heard as similar-sounding wrong words.
Fix each line so it says what the speaker most likely said, keeping the dialect as spoken (do not convert to formal Arabic) and keeping the same meaning.
Use the context of the whole story. Add light punctuation (، . ؟). Do not add or remove content beyond fixing errors.
Return JSON only: {"lines": ["fixed line 0", "fixed line 1", ...]} with EXACTLY the same number of lines, in the same order."""


def fix_transcript(tr, settings, context=''):
    """Let the text model clean up recognition errors line by line. Keeps timings."""
    segs = tr.get('segments', [])
    if not segs: return tr
    user = (('Context: ' + context + '\n\n') if context else '') + 'Lines:\n' + '\n'.join(f'[{i}] {s["text"]}' for i, s in enumerate(segs))
    try:
        out = ai.chat(FIX_SYS, user, settings, max_tokens=4000).get('lines') or []
    except Exception as e:
        print('fix failed:', e); return tr
    if len(out) != len(segs): print('fix: line count mismatch, keeping original'); return tr
    for s, new in zip(segs, out):
        new = str(new).strip()
        if new and new != s['text']:
            s['raw'] = s['text']; s['text'] = new; s['words'] = []
    return tr
