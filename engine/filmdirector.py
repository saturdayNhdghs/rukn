"""The studio3d film director and story writer.

write_story(): an idea -> a short Gulf-dialect comedy that uses the studio's own characters (their personalities, their catchphrases),
  written so the voice engine knows who says each line and how (the name and the tone right before every «quote»).
make_plan(): the recorded story -> a staged film: places, who stands where, who walks in, what each one does on each line,
  how the listeners react, where the camera looks, which objects are on screen and in whose hand.
The plan keeps the usual schema (scenes with actors and timed changes), so the 3D page draws it as before; plan['film'] = True."""
import json, os, re

from . import ai, store, studio, reverence

ACTS = {'idle': 'stands naturally (fidgets by itself)', 'talk': 'talks with hand gestures', 'point': 'points at someone or something', 'think': 'hand on chin, thinking',
        'laugh': 'laughs', 'cheer': 'arms up, celebrating', 'victory': 'small happy fist', 'dance': 'dances', 'clap': 'claps', 'jump': 'jumps',
        'wave': 'waves', 'shrug': 'shrugs: no idea', 'facepalm': 'hand on face (embarrassed / disbelief)', 'angry': 'angry gestures', 'crossarms': 'arms crossed (stubborn, cool, judging)',
        'hips': 'hands on hips (bossy, proud)', 'scratch': 'scratches head (confused)', 'scared': 'trembles with fear', 'cry': 'cries', 'sadstand': 'stands sad, head down',
        'look': 'looks around', 'watch': 'checks his watch (impatient)', 'behind': 'hands behind back (calm, old, sly)', 'bow': 'bows', 'salute': 'salutes',
        'kick': 'kicks', 'phone': 'talks on the phone', 'holdup': 'reads something held in the hand', 'yawn': 'yawns, stretches', 'sneak': 'sneaks',
        'eat': 'eats (hand to mouth, chewing)', 'carry': 'carries something big with both hands',
        'walk': '(automatic when x moves)', 'run': 'runs (with x moving)'}
SIT_OK = {'sit', 'sittalk', 'sitholdup', 'idle', 'talk', 'holdup', 'eat'}
EXPRS = ['normal', 'happy', 'sad', 'angry', 'scared', 'surprised', 'sparkle', 'love', 'sleepy', 'dizzy', 'hurt']
CAMS = ['wide', 'two', 'close', 'pan']
BG_OF = {'majlis': 'house', 'souq': 'market', 'dunes': 'desert', 'desertcamp': 'desert', 'oasis': 'desert', 'corniche': 'sea', 'beach': 'sea',
         'park': 'garden', 'stadium': 'garden', 'mountain': 'garden', 'street': 'street', 'citynight': 'street', 'mudvillage': 'street'}

WRITER_SYS = reverence.RULE + """
You are the head writer of a hit Gulf (Saudi/Khaleeji) animated comedy for YouTube Shorts. You write tight, hilarious, surprising little
films that people replay and share. Your cast is a fixed troupe of studio characters (below): use THEIR names, personalities, ages and
catchphrases; every line must sound like that exact person and nobody else.

Craft:
- Hook in the first sentence: a mystery, a disaster or an absurd situation that makes you need the end.
- Escalate: each character reacts in their own extreme way (the gloomy one predicts doom, the vain one cares about his look, the creepy
  neighbour knows too much, the kid wants cake NOW...). Clash personalities against each other. A false lead, then a twist.
- Land a real punchline at the end, ideally a callback to something set up earlier or to a character's catchphrase.
- Dialogue in natural spoken Gulf dialect (وش، ليش، الحين، يبه، والله، ترى، خلاص، يا ويلي...), short punchy lines (at most 12 words a line).
  Narration: short, simple, vivid Gulf-flavoured Arabic. No tashkeel.
- VERY IMPORTANT for the voices: before EVERY quote write the speaker's exact name and HOW they say it, in the same sentence, like:
    لولوة بكت: «أبي الكيكة الحين!»
    الجار سعيد همس: «أنا شفت كل شي.»
    أبو سالم ضحك بحنان: «يا وليدي...»
  Tone words to use: قال، صرخ، صاح، همس، بصوت واطي، بكى، بحزن، بخوف، ارتجف، بعصبية، معصب، ضحك، بفرح، بحنان، بهدوء، ببرود، بثقة.
  Quotes only in « ». Never two speakers in one quote. A group line (الضيوف، الكل) is narration, not a quote.
- Make it visual: name the places where things happen (المطبخ، المجلس، الشارع، البر، البحر، السوق، غرفة النوم...) and the objects
  the story turns on (ورقة، كيكة، جوال، مفتاح، صندوق...). Moving between places is fine, at most 4 places.
- Use 4 to 7 characters from the troupe (more is better when the idea gathers people). Never invent named characters outside the troupe.
- No real people, brands, politics, religion jokes, insults about groups, or anything unsuitable for families.
Output JSON only: {"title": "short catchy Arabic title", "story": "...", "lesson": "one short line, or empty"}"""

DIRECT_SYS = reverence.RULE + """
You are a legendary animation director (think Pixar timing + sitcom energy) staging a vertical 9:16 3D cartoon short from a recorded
Gulf-Arabic story. The audio is final: you decide everything the viewer SEES, line by line. Make every second alive and funny.

What you control (and must use):
1. SEQUENCES: a sequence = one place and time. Start a new one only when the story moves to another place or time (usually 2-5 for a
   minute). Pick the place id that matches the words (المطبخ -> kitchen, المجلس -> majlis, الشارع بالليل -> citynight ...).
2. BLOCKING: who is in the sequence, where they stand (x 0.12..0.88, keep 0.18+ apart), stand or sit (seat chair or cushion), who walks
   in when the story says they arrive (enter left/right + enter_seg = the line where it happens), who leaves (exit in a beat). Everyone the story puts there is visible, including silent
   ones. A group (الضيوف، الكل) = 2-3 silent troupe characters not used elsewhere. Max 6 actors at once.
3. ACTING on every line: the speaker gets an act that SELLS the line (accusing -> point, stubborn -> crossarms, shocked -> facepalm or
   scared, bragging -> hips, doubtful -> think or scratch, reading a note -> holdup, impatient -> watch, joy -> cheer/victory/dance,
   gloomy -> sadstand ...) and an expression. LISTENERS ARE NEVER STATUES: give the others reactions on the same or the next beat
   (a gasp: surprised, an eye-roll: crossarms, fear: scared, laughing at someone: laugh). Each character acts in their personality.
   Use "talk" for plain speaking. Vary: never the same act for the same person twice in a row unless it is a running gag.
4. CAMERA, cut on meaning: open each sequence "wide" (establish place + who is there) unless a close-up hook is funnier; "two" for a
   back-and-forth; "close" for punchlines, reveals, big emotions and REACTION SHOTS (cut to the listener's face right after a joke or a
   shock); "pan" to follow someone walking. Change the camera about every 2-4 seconds, never faster than 1.2 s, and not the same
   framing 3 times in a row. focus = the character the camera is about.
5. OBJECTS the story needs to be understood (the note, the cake, the phone, the mirror...): where they are (table / floor / hand), who holds
   them, and who they stand next to ("near": the mirror next to the one standing in front of it). Someone who reads a note holds it.
   EVERY physical action the narration states must be SEEN: eating (act "eat" while someone holds the food), jumping on a shoulder ("on"),
   opening, hiding, running. The ending must show the payoff (they eat the cake, they laugh together).
6. EFFECTS: "shake" on a scream or a crash, "flash" on a big reveal. Sparingly.
7. TIME: night if the story says ليل / ليلة / بالظلام.

Timing: beats are tied to transcript lines: "seg" = line index, "at" = 0..1 inside that line (0 = when the line starts; use ~0.6-0.9 for a
reaction that lands after the words). A walk: give "x": [from, to] in the act; it takes about 1.5 s.
The first line of the film must already look interesting (motion, a close-up, someone mid-action).

Use ONLY the ids given: character ids from the cast (you may add silent troupe extras with their studio id), place ids, act names,
expressions, cameras. Write JSON only:
{"title": "...", "description": "one Arabic sentence for YouTube", "tags": ["..."],
 "cast": {"<role_id ascii>": {"studio": "<studio id>", "name": "<Arabic name>"}},
 "sequences": [{"from": <first line index>, "place": "<place id>", "time": "day|night",
   "actors": [{"id": "<role_id>", "x": 0.3, "pose": "stand|sit", "seat": "chair|cushion|", "facing": "left|right|front", "enter": "left|right|fade|", "enter_seg": <line index when he walks in, if later than the sequence start>, "act": "<act>", "expr": "<expr>"}],
   "objects": [{"en": "paper note", "ar": "ورقة", "on": "table|floor|hand", "holder": "<role_id or empty>", "near": "<role_id it stands next to>"}],
   "beats": [{"seg": <line>, "at": 0.0, "camera": "wide|two|close|pan", "focus": "<role_id>", "fx": "shake|flash|",
              "acts": [{"id": "<role_id>", "act": "<act>", "expr": "<expr>", "x": [0.3, 0.6], "facing": "left|right", "to": "<role_id he faces / points at>", "exit": "left|right|", "on": "<role_id> | none"}]}]}]}
"to": whoever the character talks to, accuses or points at (an accusation must point AT the accused).
"on": a pet or a small character jumps onto that character's shoulder and rides there ("none" = gets down). Use it whenever the story says so.
An object held by someone who is not visible yet (hidden, arrives later) appears with him: give its holder.
Beats: at least one per line, usually 2 (the line + a reaction). Only the fields you need."""


def _model(settings, key, default='claude-opus-5-5'):
    s = dict(settings); s['llm_provider'] = 'claude'; s['claude_model'] = s.get(key) or default
    return s


def roster():
    out = []
    for x in studio.lib().get('items', []):
        if x.get('kind') != 'char' or x.get('status') != 'ready' or not x.get('spec_path'): continue
        b = x.get('bio') or {}
        out.append({'studio': x['id'], 'name': x.get('name', ''), 'age': str(b.get('age', ''))[:20], 'type': str(b.get('type', ''))[:40],
                    'personality': str(b.get('personality', '') or x.get('desc', ''))[:180], 'catchphrase': str(b.get('catchphrase', ''))[:80]})
    return out


def write_story(topic, settings, seconds=55):
    """an idea -> a story for our troupe (None if Claude is not available; the caller then uses the plain writer)"""
    if not os.environ.get('ANTHROPIC_API_KEY'): return None
    words = int(max(40, min(260, seconds * 2.3)))
    ros = roster()
    user = (f"Idea: {topic}\nLength: {int(words * 0.85)} to {words} words (read aloud in about {seconds} seconds).\n"
            f"The troupe: {json.dumps(ros, ensure_ascii=False)}")
    r = ai.chat(WRITER_SYS, user, _model(settings, 'writer_model'), max_tokens=3000, json_mode=True)
    return r if isinstance(r, dict) and len(str(r.get('story', ''))) >= 60 else None


def _ascii_id(s, used):
    b = re.sub(r'[^a-z0-9_]+', '_', str(s or '').lower()).strip('_')[:20] or 'role'
    if not b[0].isalpha(): b = 'r' + b
    k, i = b, 2
    while k in used: k = f'{b}{i}'; i += 1
    return k


def _num(v, d, lo=0.0, hi=1.0):
    try: return min(hi, max(lo, float(v)))
    except Exception: return d


def _context(segs, ros, by_id, places):
    voices = {}
    for g in segs:
        if g.get('speaker_id') and g['speaker_id'] in by_id: voices[g['speaker_id']] = g.get('who') or by_id[g['speaker_id']]['name']
    lines = '\n'.join(f"{i} [{g['start']:.1f}-{g['end']:.1f}s] {(g.get('who') or 'الراوي')}{' (' + g['emo'] + ')' if g.get('emo') else ''}: {g.get('text', '')}" for i, g in enumerate(segs))
    return (f"Transcript ({len(segs)} lines, {segs[-1]['end']:.1f} s):\n{lines}\n\n"
            f"Speaking characters (studio id: name): {json.dumps(voices, ensure_ascii=False)}\n"
            f"The whole troupe (for silent extras): {json.dumps(ros, ensure_ascii=False)}\n"
            f"Places: {json.dumps(places, ensure_ascii=False)}\n"
            f"Acts: {json.dumps(ACTS, ensure_ascii=False)}\nExpressions: {EXPRS}\n")


EDIT_SYS = DIRECT_SYS + """
NOW you re-stage ONE sequence after a note from the channel owner (Gulf Arabic, like a director on set: «خله جالس»، «قرّب الكاميرا عليها»،
«خلهم في المجلس»). Change exactly what he asks and whatever that needs; keep everything else of this sequence as it was. Same line range.
Return JSON {"sequence": {...one sequence in the schema...}, "cast": {"<new role id>": {"studio": "...", "name": "..."}} (new roles only)}"""


def edit(plan, tr, i, request, settings):
    """the owner's note on one sequence: only that sequence is staged again, the rest of the film stays exactly the same"""
    from .studioep import place_pool
    raw = json.loads(json.dumps(plan.get('film_raw') or {}))
    if not raw.get('sequences') or not (0 <= i < len(raw['sequences'])): raise RuntimeError('ما لقيت هذا المشهد في خطة المخرج')
    segs = tr.get('segments') or []; ros = roster(); by_id = {r['studio']: r for r in ros}; pool = place_pool()
    places = [{'id': k, 'name': v.get('name', ''), 'about': str(v.get('desc', ''))[:80]} for k, v in pool.items()]
    cur = raw['sequences'][i]; nxt = raw['sequences'][i + 1]['from'] if i + 1 < len(raw['sequences']) else len(segs)
    user = (_context(segs, ros, by_id, places) + f"\nCurrent cast: {json.dumps(raw.get('cast') or {}, ensure_ascii=False)}\n"
            f"The sequence to re-stage (lines {cur['from']}..{nxt - 1}): {json.dumps(cur, ensure_ascii=False)}\n\nThe owner's note: {request}")
    r = ai.chat(EDIT_SYS, user, _model(settings, 'film_model'), max_tokens=6000, json_mode=True)
    q = r.get('sequence') if isinstance(r, dict) else None
    if not isinstance(q, dict): raise RuntimeError('المخرج ما رجّع مشهد صالح')
    raw['sequences'][i] = dict(q, **{'from': cur['from']})
    raw['cast'] = dict(raw.get('cast') or {}, **{k: v for k, v in ((r.get('cast') or {}) if isinstance(r.get('cast'), dict) else {}).items() if k not in (raw.get('cast') or {})})
    new = build_plan(raw, tr, by_id, pool)
    old_cast = (plan.get('studio') or {}).get('cast') or {}
    new['studio']['cast'] = dict(new['studio']['cast'], **{k: v for k, v in old_cast.items() if k in new['characters']})   # the same actors
    for k in ('title', 'description', 'tags', 'lesson'):
        if plan.get(k): new[k] = plan[k]
    return new


def rebuild(plan, tr):
    """the same direction on a newly recorded voice track (new timings): no model call, the beats follow their lines"""
    from .studioep import place_pool
    raw = plan.get('film_raw')
    if not raw or not raw.get('sequences'): return plan
    by_id = {r['studio']: r for r in roster()}
    new = build_plan(json.loads(json.dumps(raw)), tr, by_id, place_pool())
    old = plan.get('studio') or {}
    new['studio']['cast'] = dict(new['studio']['cast'], **{k: v for k, v in (old.get('cast') or {}).items() if k in new['characters']})
    for k in ('title', 'description', 'tags', 'lesson'):
        if plan.get(k): new[k] = plan[k]
    return new


REVIEW_SYS = reverence.RULE + """
You are the script supervisor of a 3D cartoon. Compare the director's staging (sequences JSON) with the transcript, line by line, and fix
what is missing or wrong BEFORE it is drawn. Check:
1. Every physical action the narration states is SEEN on its line: eating (act "eat" while someone holds the food), jumping onto someone's
   shoulder ("on": that character), opening, hiding, running in or out, reading a note ("holdup" and the note is an object), crying...
2. Every object the story names is in that sequence's objects, with "on" (hand/table/floor), the right "holder" (the one who uses it:
   the reader holds the note, the chef holds the cake) and "near" for big things (a mirror next to the one in front of it).
   Attributes matter: a burnt cake is "burnt cake".
3. Pointing and talking: whoever accuses or points has "to": the accused, and listeners face the speaker.
   Whoever speaks a line is an actor of that sequence and already visible on that line (enter_seg not later than the line). On the line
   itself the camera is "close" or "two" on the speaker (a reaction shot of a listener comes AFTER the words, at ~0.7).
4. The place matches the words (the kitchen when the text is in the kitchen), the time (night) is right, nobody walks in twice.
5. The ending shows the payoff of the story (they eat the cake, they laugh together), not people standing still.
Use only the ids, acts and places that already appear or are listed. Return JSON only:
{"patches": [{"index": <sequence index>, "sequence": {...the complete corrected sequence, same "from"...}}], "notes": ["short reason"]}
No problems = {"patches": [], "notes": []}."""


def review(r, user, settings):
    """the script supervisor: missing actions, objects, speakers out of shot -> corrected sequences (the rest untouched)"""
    try:
        rv = ai.chat(REVIEW_SYS, user + f"\n\nThe director's staging: {json.dumps({'cast': r.get('cast'), 'sequences': r.get('sequences')}, ensure_ascii=False)}",
                     _model(settings, 'review_model'), max_tokens=12000, json_mode=True)
        n = 0
        for pt in (rv.get('patches') or []) if isinstance(rv, dict) else []:
            i = pt.get('index'); q = pt.get('sequence')
            if isinstance(i, int) and 0 <= i < len(r['sequences']) and isinstance(q, dict) and isinstance(q.get('beats'), list):
                q['from'] = r['sequences'][i].get('from', q.get('from')); r['sequences'][i] = q; n += 1
        print(f"script supervisor: {n} sequences corrected; {'; '.join(str(x)[:90] for x in (rv.get('notes') or [])[:6])}", flush=True)
    except Exception as e:
        print('script supervisor skipped:', str(e)[:160])
    return r


def make_plan(tr, settings, style=None, hint=''):
    """the whole film in one pass (Claude Opus by default; settings 'film_model')"""
    if not os.environ.get('ANTHROPIC_API_KEY'): raise RuntimeError('المخرج يحتاج مفتاح Claude')
    from .studioep import place_pool
    segs = tr.get('segments') or []
    if not segs: raise RuntimeError('ما فيه نص')
    ros = roster(); by_id = {r['studio']: r for r in ros}
    pool = place_pool()
    places = [{'id': k, 'name': v.get('name', ''), 'about': str(v.get('desc', ''))[:80]} for k, v in pool.items()]
    user = _context(segs, ros, by_id, places) + (f"\nThe channel owner asks: {hint}\n" if hint else '')
    user += (f"\nStyle notes: {style['notes']}\n" if style and style.get('notes') else '')
    last = None
    for attempt in range(2):
        try:
            r = ai.chat(DIRECT_SYS, user + (f'\n(Your previous answer failed: {last}. Return valid JSON in the schema.)' if last else ''),
                        _model(settings, 'film_model'), max_tokens=14000, json_mode=True)
            if isinstance(r, dict) and isinstance(r.get('sequences'), list) and settings.get('film_review', True) is not False:
                r = review(r, user, settings)
            plan = build_plan(r, tr, by_id, pool)
            print(f"film director: {len(plan['scenes'])} sequences, {sum(len(s['changes']) for s in plan['scenes'])} directed moments, "
                  f"cast {plan['studio']['cast']}", flush=True)
            return plan
        except Exception as e:
            last = str(e)[:200]; print('film director attempt failed:', last)
    raise RuntimeError(f'المخرج ما كمّل: {last}')


def build_plan(r, tr, by_id, pool):
    segs = tr.get('segments') or []; n = len(segs)
    dur = float(tr.get('duration') or segs[-1]['end'])
    if not isinstance(r, dict) or not isinstance(r.get('sequences'), list) or not r['sequences']: raise RuntimeError('no sequences')
    # the cast: every voice is a role; the director's silent extras too
    roles, used = {}, set()
    for rid, c in (r.get('cast') or {}).items():
        c = c if isinstance(c, dict) else {'studio': c}
        if c.get('studio') not in by_id or c['studio'] in [v['studio'] for v in roles.values()]: continue
        k = _ascii_id(rid, used); used.add(k); roles[k] = {'studio': c['studio'], 'name': c.get('name') or by_id[c['studio']]['name'], 'alias': rid}
    for g in segs:
        sid = g.get('speaker_id')
        if sid in by_id and not any(v['studio'] == sid for v in roles.values()):
            k = _ascii_id(sid.replace('lib-', ''), used); used.add(k); roles[k] = {'studio': sid, 'name': g.get('who') or by_id[sid]['name'], 'alias': k}
    alias = {v['alias']: k for k, v in roles.items()}; alias.update({k: k for k in roles})
    rid_of = lambda x: alias.get(str(x or ''))
    by_studio = {v['studio']: k for k, v in roles.items()}
    speakers = [by_studio.get(g.get('speaker_id'), 'narrator') if g.get('speaker_id') else 'narrator' for g in segs]
    # sequences in order, the first from line 0
    seqs = []
    for q in r['sequences']:
        if not isinstance(q, dict): continue
        try: f = int(q.get('from', 0))
        except Exception: continue
        if 0 <= f < n and all(f != s['from'] for s, _ in seqs): seqs.append(({'from': f}, q))
    if not seqs: raise RuntimeError('no usable sequences')
    seqs.sort(key=lambda z: z[0]['from']); seqs[0][0]['from'] = 0
    raw = {k: r.get(k) for k in ('title', 'description', 'tags', 'cast')}; raw['sequences'] = [dict(q, **{'from': s['from']}) for s, q in seqs]
    t0s = [0.0 if k == 0 else segs[s['from']]['start'] for k, (s, _) in enumerate(seqs)]
    scenes, places, objects = [], {}, []
    for k, (s, q) in enumerate(seqs):
        t0 = t0s[k]; t1 = t0s[k + 1] if k + 1 < len(seqs) else dur; span = max(0.3, t1 - t0)
        last_seg = seqs[k + 1][0]['from'] - 1 if k + 1 < len(seqs) else n - 1
        pid = q.get('place') if q.get('place') in pool else None
        night = q.get('time') == 'night'
        sc = {'from': s['from'], 'bg': BG_OF.get(str(pid or '').replace('lib-pl-', ''), 'room'), 'night': night, 'dream': False,
              'actors': [], 'props': [], 'effects': [], 'changes': [], 'camera': 'wide', 'focus': None}
        if pid: places[str(k)] = pid
        xs, entries = {}, []
        for a in (q.get('actors') or [])[:6]:
            rid = rid_of(a.get('id')) if isinstance(a, dict) else None
            if not rid and isinstance(a, dict) and a.get('id') in by_id:   # a silent extra named by studio id
                rid = by_studio.get(a['id'])
                if not rid:
                    rid = _ascii_id(a['id'].replace('lib-', ''), used); used.add(rid); roles[rid] = {'studio': a['id'], 'name': by_id[a['id']]['name'], 'alias': rid}
                    by_studio[a['id']] = rid; alias[rid] = rid
            if not rid or any(x['id'] == rid for x in sc['actors']): continue
            sit = a.get('pose') == 'sit'
            A = {'id': rid, 'x': _num(a.get('x'), 0.5, 0.1, 0.9), 'pose': 'sit' if sit else 'stand', 'expr': a.get('expr') if a.get('expr') in EXPRS else 'normal',
                 'arms': 'rest', 'enter': a.get('enter') if a.get('enter') in ('left', 'right', 'fade') else 'none', 'exit': 'none', 'extras': []}
            if sit: A['seat'] = 'cushion' if a.get('seat') == 'cushion' else 'chair'
            if a.get('facing') in ('left', 'right'): A['facing'] = a['facing']
            if a.get('act') in ACTS and (not sit or a['act'] in SIT_OK): A['act'] = a['act']
            try: es = int(a.get('enter_seg', -1))
            except Exception: es = -1
            if s['from'] < es <= last_seg:   # walks in later: hidden until that line, then comes in from the side
                g = segs[es]; at = round(min(0.95, max(0.0, (g['start'] - t0) / span)), 3); side = -0.35 if a.get('enter') != 'right' else 1.35
                A['hide'] = True; A.pop('enter', None); entries.append((A, at, side))
            sc['actors'].append(A); xs[rid] = A['x']
        # spread people who stand on top of each other
        order = sorted(sc['actors'], key=lambda A: A['x'])
        for i in range(1, len(order)):
            if order[i]['x'] - order[i - 1]['x'] < 0.16: order[i]['x'] = min(0.9, order[i - 1]['x'] + 0.16); xs[order[i]['id']] = order[i]['x']
        for A, at, side in entries: sc['changes'].append({'at': at, 'id': A['id'], 'hide': False, 'x': [side, A['x']], 'move': [at, min(1.0, at + 2.0 / span)]})
        seated = {A['id'] for A in sc['actors'] if A['pose'] == 'sit'}
        # the beats -> timed changes inside this scene
        first_cam = True
        for b in sorted([b for b in (q.get('beats') or []) if isinstance(b, dict)], key=lambda b: (int(b.get('seg', 0)) if str(b.get('seg', '0')).lstrip('-').isdigit() else 0, _num(b.get('at'), 0))):
            try: si = int(b.get('seg', s['from']))
            except Exception: continue
            si = min(max(si, s['from']), last_seg)
            g = segs[si]; t = g['start'] + _num(b.get('at'), 0) * max(0.2, g['end'] - g['start'])
            at = round(min(1.0, max(0.0, (t - t0) / span)), 3)
            cam = b.get('camera') if b.get('camera') in CAMS else None; foc = rid_of(b.get('focus'))
            if cam:
                if first_cam and at < 0.05: sc['camera'], sc['focus'] = cam, foc
                else: sc['changes'].append({'at': at, 'camera': cam, **({'focus': foc} if foc else {})})
                first_cam = False
            if b.get('fx') in ('shake', 'flash'): sc['effects'].append({'type': b['fx'], 'at': at, 'until': min(1.0, at + 1.0 / span)})
            for a in (b.get('acts') or [])[:6]:
                rid = rid_of(a.get('id')) if isinstance(a, dict) else None
                if not rid or rid not in xs: continue
                C = {'at': at, 'id': rid}
                if a.get('act') in ACTS and a['act'] not in ('walk', 'run') and (rid not in seated or a['act'] in SIT_OK): C['act'] = a['act']
                if a.get('expr') in EXPRS: C['expr'] = a['expr']
                if a.get('facing') in ('left', 'right'): C['facing'] = a['facing']
                if rid_of(a.get('to')) and rid_of(a.get('to')) != rid: C['to'] = rid_of(a.get('to'))
                x = a.get('x')
                if isinstance(x, list) and len(x) == 2 and rid not in seated:
                    x1 = _num(x[1], xs[rid], 0.1, 0.9)
                    for _ in range(3):   # never walk into somebody
                        hit = next((xo for o2, xo in xs.items() if o2 != rid and abs(xo - x1) < 0.15), None)
                        if hit is None: break
                        x1 = min(0.9, max(0.1, hit + (0.16 if x1 >= hit else -0.16)))
                    if abs(x1 - xs[rid]) > 0.05:
                        C['x'] = [xs[rid], x1]; C['move'] = [at, min(1.0, at + (2.2 if a.get('act') != 'run' else 1.2) / span)]; xs[rid] = x1
                        if a.get('act') == 'run': C['pose'] = 'run'
                if a.get('on') is not None and str(a.get('on')) != '':
                    tgt = rid_of(a.get('on'))
                    if tgt and tgt != rid: C['on'] = tgt
                    elif str(a.get('on')).lower() in ('none', 'off', 'null'): C['on'] = None
                if a.get('exit') in ('left', 'right'):
                    C['x'] = [xs[rid], -0.4 if a['exit'] == 'left' else 1.4]; C['move'] = [at, min(1.0, at + 1.8 / span)]
                if len(C) > 2: sc['changes'].append(C)
        if not sc['focus']: sc['focus'] = next((sp for sp in speakers[s['from']:last_seg + 1] if sp in xs), sc['actors'][0]['id'] if sc['actors'] else None)
        for o in (q.get('objects') or [])[:3]:
            if isinstance(o, dict) and o.get('en'):
                objects.append({'scene': k, 'en': str(o['en'])[:40], 'ar': str(o.get('ar', ''))[:30], 'on': o.get('on') if o.get('on') in ('hand', 'table', 'floor') else 'floor',
                                'holder': rid_of(o.get('holder')) or '', 'near': rid_of(o.get('near')) or rid_of(o.get('holder')) or ''})
        scenes.append(sc)
    chars = {k: {'name': v['name'], 'type': 'man'} for k, v in roles.items()}
    return {'title': str(r.get('title', ''))[:80], 'description': str(r.get('description', ''))[:300], 'tags': [str(t)[:30] for t in (r.get('tags') or [])][:12],
            'lesson': '', 'characters': chars, 'speakers': speakers, 'scenes': scenes, 'film': True, 'film_raw': raw,
            'studio': {'cast': {k: v['studio'] for k, v in roles.items()}, 'places': places, 'objects': objects}}
