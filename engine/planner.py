"""Ask the text model to turn a transcript into a cartoon scene plan, and to edit scenes on request."""
import os, re, copy, json, random, math
from . import ai, reverence
from .draw import TYPES, ARMS, EXPRS, FLOOR, SKINS

BGS = [b for b in FLOOR if b != 'card']
SFX_MENU = {   # professional CC0 sounds (wyzowl sfx-kit); the director picks them like an editor
    'swish-medium': 'quick motion, grab, slap, hand gesture', 'whoosh-slow-medium': 'slow reveal, flashback, dream',
    'impact-medium-firm': 'hit, slap, object falls', 'impact-deep-hard': 'big fall, punch, body hits the ground',
    'cinematic-drum-big': 'dramatic reveal, shock, verdict', 'cinematic-thunder-big': 'storm, rage, fear',
    'boom-hit-soft': 'punchline lands, sudden realisation', 'riser-2s-soft': 'tension builds right before a reveal',
    'bass-rumble-medium': 'suspense, danger approaching', 'pop-medium-bubble': 'idea, surprise, speech bubble',
    'appear-poof': 'appears or vanishes suddenly', 'shimmer-medium-sparkle': 'magic, gold, joy, blessing',
    'money-coins-pour': 'money, coins, treasure', 'money-register': 'buying, selling, a price',
    'props-doorbell': 'doorbell', 'props-shop-bell': 'entering a shop', 'props-page-turn': 'book, letter, reading',
    'props-splash': 'water, falling into water', 'phone-ring-classic': 'phone call', 'time-clock': 'waiting, time passing',
    'celebration-applause-small': 'praise, applause', 'celebration-popper': 'celebration, wedding, good news',
    'notification-failure-fall': 'comic failure, plan backfires', 'mechanical-lock-heavy': 'lock, prison, heavy door shuts',
    'foley-wood-touch': 'knock on a door or wood', 'foley-fabric-slide': 'sneaking, clothes rustle'}
PROPS = ['throne', 'scroll', 'coins', 'chest', 'money_bag', 'sack', 'table', 'tea', 'food', 'book', 'lamp', 'door', 'heart', 'star', 'phone', 'key', 'camel', 'palm',
         'sheep', 'flock', 'goat', 'cow', 'horse', 'dog', 'cat', 'birds']
HEAD_PROPS = ['question', 'exclaim', 'hearts', 'dizzy', 'sweat', 'thought', 'speech']
ICONS = ['storm', 'heart', 'coin', 'sea', 'food', 'house', 'idea', 'question', 'sheep', 'flock', 'goat', 'cow', 'camel', 'horse', 'heart_sheep', 'money', 'family', 'moon']
EFFECTS = ['shake', 'fight', 'flash', 'rain', 'door_open']
HEADS = ['hair', 'beanie', 'cap', 'ghutra', 'turban', 'scarf', 'none']
EXTRAS = ['mask', 'beard', 'mustache', 'glasses', 'crown', 'bandage', 'sweat', 'tear']

STANDARD_PACE = "Use 8 to 16 scenes, each covering 1 to 3 segments."
SCHEMA = reverence.RULE + f"""
You are the director of a short vertical cartoon (YouTube Short) made from an Arabic story audio.
You get the transcript split into numbered segments. Plan the cartoon as JSON ONLY, no prose.

JSON shape (fill the keys in this order; think through the story first):
{{
 "story_summary": "3-4 English sentences: who is in the story, where it happens, what happens, and the punchline",
 "main_place": "where most of the story happens (pick the matching bg)",
 "title": "catchy Arabic title, max 60 chars, no emoji",
 "era": "modern" (cars, phones, today) or "old" (before cars: prophets' times, Bani Israel, old Arabia, Bedouin and folk tales) -> old stories get old places and traditional dress, never cars or towers,
 "description": "1-2 Arabic sentences teasing the story, no spoilers",
 "tags": ["3-6 Arabic tags"],
 "lesson": "one short Arabic sentence: the moral (may be empty)",
 "characters": {{ "<id>": {{"name": "Arabic name", "type": one of {list(TYPES)}, "skin": one of {list(SKINS)},
     "top": "#hex clothes color", "bottom": "#hex pants color", "pattern": "plain|stripes",
     "head": one of {HEADS}, "head_color": "#hex", "extras": subset of {EXTRAS[:6]} }} }},
 "speakers": ["<character id or 'narrator'> for EVERY segment, same count and order as the segments"],
 "scenes": [ {{
    "from": <first segment index of this scene>,
    "bg": one of {BGS}, "night": true|false, "dream": true|false,
    "camera": "wide|close|two|pan" (close = close-up on "focus"; two = two characters talking; pan = slow sideways move), "focus": "<character id for close-ups>",
    "actors": [ {{"id": "<character id>", "x": 0.15..0.85 OR [x_start, x_end] to walk, "move": [0..1, 0..1] (when the walk happens, fraction of scene),
                 "pose": "stand|sit|lie|run", "seat": "chair|stool|cushion|none" (only with sit), "facing": "left|right",
                 "arms": one of {list(ARMS)}, "expr": one of {list(EXPRS)}, "enter": "none|left|right|top|fade", "exit": "none|left|right|fade",
                 "extras": optional temporary extras like ["sweat"] or ["bandage"], "scale": optional 0.7..1.1,
                 "copies": 0..4 (draws a GROUP of look-alikes around this character: courtiers, guards, soldiers, crowd, students) }} ],
    "props": [ {{"type": one of {PROPS} , "x": 0..1, "y": optional 0..1 (omit to stand on the floor), "at": 0..1, "until": optional 0..1, "scale": optional}}
               OR head bubbles {{"type": one of {HEAD_PROPS}, "on": "<character id>", "at": 0..1, "until": optional, "icon": one of {ICONS} (for thought), "text": "max 4 Arabic words (for speech)"}} ],
    "effects": [ {{"type": one of {EFFECTS}, "at": 0..1, "until": 0..1, "x": 0..1 (fight position), "ids": ["characters hidden inside the fight cloud"]}} ],
    "sfx": [ {{"id": one of {list(SFX_MENU)}, "at": 0..1 (moment in the scene)}} ] (0-3 per scene; only for a sound the words or the action really suggest: {"; ".join(k + " = " + v for k, v in SFX_MENU.items())}),
    "changes": [ {{"at": 0..1, "id": "<character id>", any actor field to change mid-scene, e.g. "expr": "sparkle", "arms": "raise", "pose": "sit", "hide": true}}
                 or a camera cut inside the scene: {{"at": 0..1, "camera": "close", "focus": "<id>"}} ]
 }} ]
}}

Rules (this is a YouTube Short: it must never be boring):
- VARIETY: every character must look clearly different (body type, age, skin tone, beard, headwear and clothes colours); never dress two people alike.
  Vary the places too: move the story through different backgrounds when the words allow (inside/outside, day/night, desert/market/house/garden),
  and never keep the same background for more than two scenes in a row unless the story stays in one room.
- Read the WHOLE story first. Then go line by line: what is said in a segment is exactly what is on screen during it.
  If a line mentions people ("his courtiers told him", "the soldiers came", "the people laughed"), those people APPEAR in that scene
  (make a character for them and use "copies" for a group). If it mentions an object (gold, a letter, food, a camel), show the prop.
  If someone speaks, show THAT character speaking (camera close or two), with a short "speech" bubble for punchlines and key lines.
- Pace: a new scene or a camera cut every 2-5 seconds. {STANDARD_PACE}
  Alternate wide shots (set the place) with close-ups (reactions, punchlines) and two-shots (dialogue). Use "pan" for travel or crowds.
- Faces always react: use "changes" for surprise, anger, fear, joy at the exact moment the words say it. Funny moments get exaggerated reactions
  (exclaim/question/sweat/dizzy bubbles, shake effect).
- Stay in the main place; change bg only when the story moves (dream, trip, outside). A ruler sits on a throne in "palace" (prop throne + extra crown).
- Dress every character for THIS story's place, era and job, and make them look different from each other:
  Gulf man = white thobe (no "bottom") + ghutra/shmagh; Egyptian villager = galabiya (no "bottom", head "none" or "turban");
  modern man = shirt "top" + trousers "bottom" + head "hair"; old men get "beard"; kings get "crown"; thieves a "mask";
  women: abaya/dress "top" + "scarf" head in a fitting colour; children are boy/girl. Use different skins and colours per character.
- Be a CREATIVE director: turn hidden meanings into pictures. If a line says someone's heart or mind is with something
  ("his heart is with his sheep", "he only thinks of money"), show it: a "thought" bubble with the right icon (heart_sheep, flock, money, family...)
  and/or a cut-away scene to that thing (the flock grazing, the money). Show every animal and object that is mentioned (flock, camel, goat...).
  Memories and imagination are "dream" scenes. Small symbolic touches (hearts, question marks, sweat, stars) make it feel alive.
- ACT the feelings like a good animator: every actor has an "expr" that fits the line (happy, sad, angry, scared, surprised, love, hurt...),
  use "changes" to switch faces at the emotional beat (surprise -> sad, angry -> calm), give listeners a REACTION face to what they hear,
  and pick arms that sell the feeling (sad -> "lap", angry -> "angry", shock -> "raise", fear -> "cheeks"). Touching moments get a slow close-up.
- Sound effects are subtle: use "sfx" only for a clear, important sound (0 or 1 per scene).
- Max 3 different characters per scene (groups via "copies" do not count). Same look for a character in every scene. Spread actors x 0.15-0.85.
- A lying character (pose lie) needs x 0.4-0.6. Characters who talk face each other. Sitting needs a seat.
- The narrator/storyteller is NOT drawn unless he is part of the events.
- No gore or weapons in use; a beating is only the cartoon "fight" cloud. Historical rulers and ordinary people are fine as cartoons.
- Prophets, messengers, angels and the Prophet's companions are NEVER drawn as people. Give such a character "type": "light"
  (shown as a soft glowing light, no body or face). Only for those named people and angels. Never apply this to Allah.
- Names in Arabic. Output strictly valid JSON.
"""


def transcript_lines(tr):
    return '\n'.join(f"[{i}] ({s['start']:.1f}-{s['end']:.1f}s) {s['text']}" for i, s in enumerate(tr['segments']))


CREATIVE_DIRECTION = """
Creative direction for this episode. Keep all schema, accuracy, depiction and visual style rules.
Read the entire transcript first. Silently identify the question the viewer wants answered,
the exact line that changes our understanding, and the consequence. Never invent dialogue,
events, reactions contrary to the narration, or a mystery where none exists.
- Open on the most telling action or expression available in the FIRST line. Withhold the answer
  until it is spoken. Let a real gesture, object or composition return at the end with new meaning.
- Stage each beat as cause then consequence. Keep left/right positions, eyelines, props and
  movement continuous across cuts. In dialogue establish both people in a two-shot, isolate
  the speaker for the decisive words, then let the listener register them. Reserve the tightest
  framing for the turn. Hold the final reaction long enough to read. Vary this pattern by story.
- Example: for a question followed by an unexpected answer, hold the two-shot through the pause,
  cut to the respondent on the answer, then change the listener's expression after the key phrase.
  Encode this through actors, changes, camera and focus, never prose. Focus only on present actors.
- For precise sync, a changes entry may include "cue": <absolute segment index within this scene>
  alongside its normal fractional "at". This anchors the cut or gesture to that segment's START.
  For a delayed reaction use only "at". Avoid rapid cuts, gratuitous effects and repeated bubbles.
Return only the requested JSON.
"""

CREATIVE_REVIEW = """
Also edit for dramatic timing. Preserve intentional holds and visual callbacks. Repair premature
reveals, identical static coverage of consecutive beats, broken eyelines and close-ups targeting
absent actors. Use the timed transcript to place a motivated reaction or cut in changes. Keep
existing at fractions unless correcting timing. Return only fixes in the specified format.
"""


def _sync_cues(plan, tr):
    """Translate optional dialogue cues into the renderer's scene-relative times."""
    segments = tr['segments']
    scenes = plan.get('scenes') or []
    for i, scene in enumerate(scenes):
        first = scene.get('from') if i else 0
        stop = scenes[i + 1].get('from') if i + 1 < len(scenes) else len(segments)
        if not (isinstance(first, int) and isinstance(stop, int) and 0 <= first < stop <= len(segments)):
            continue
        start = segments[first]['start'] if i else 0
        end = segments[stop]['start'] if stop < len(segments) else segments[-1]['end']
        for change in scene.get('changes') or []:
            cue = change.pop('cue', None)
            if type(cue) is int and first <= cue < stop and end > start:
                change['at'] = (segments[cue]['start'] - start) / (end - start)


# Work in transcript coordinates, including the gap from the last scene to EOF.
# A single long line can't be split at a segment boundary; cut inside it instead.
MAX_SCENE_SECONDS = 6
MAX_HOLD = 5
CREATIVE_PACING = SCHEMA.replace(
    STANDARD_PACE,
    'Cover the entire transcript through its LAST line, 1-3 lines per scene, at most 6 seconds '
    'unless a single line runs longer. Use extra cuts inside long lines.'
)
CREATIVE_SCHEMA = CREATIVE_PACING + CREATIVE_DIRECTION + """
Keep JSON compact. Omit unused and default fields. Use a new scene for changes of place,
time, reality or cast, including the return from a memory. Distinguish an actual journey
from a place merely mentioned in dialogue. Never substitute an unrelated set for a cut.
An actor's exit or another's arrival must visibly change the staging. Separate walking
companions on screen. Keep dialogue natural and hold quiet moments without extra effects.
"""


def _coverage(tr, starts):
    """Keep the director's cuts. Split only overlong spans at real transcript boundaries."""
    segments = tr['segments']
    times = [s['start'] for s in segments] + [segments[-1]['end']]
    times[0] = 0
    boundaries = sorted({0, len(segments), *starts})
    windows = {}
    for first, end in zip(boundaries, boundaries[1:]):
        while first < end:
            stop = min(first + 3, end)
            while stop > first + 1 and times[stop] - times[first] > MAX_SCENE_SECONDS:
                stop -= 1
            windows[first] = stop
            first = stop
    return windows


def _usable_scenes(draft, n, cast):
    scenes = {}
    for sc in draft.get('scenes') or []:
        if not isinstance(sc, dict) or sc.get('bg') not in BGS:
            continue
        try:
            start = int(str(sc.get('from')))
        except ValueError:
            continue
        if not 0 <= start < n:
            continue
        actors = sc.get('actors') or []
        if any(not isinstance(a, dict) or a.get('id') not in cast for a in actors):
            continue
        if not actors and not sc.get('earth_only') and not sc.get('offscreen') and not any(isinstance(p, dict) and p.get('type') in PROPS for p in sc.get('props') or []):
            continue
        scenes[start] = {**sc, 'from': start}
    return scenes


def _complete_scenes(draft, tr, settings, user):
    """Recover missing spans even if a truncated model reply parsed as valid JSON."""
    n = len(tr['segments'])
    cast = {k: v for k, v in (draft.get('characters') or {}).items() if isinstance(v, dict)}
    scenes = _usable_scenes(draft, n, cast)
    windows = _coverage(tr, scenes)
    missing = [i for i in windows if i not in scenes]
    speakers = ((draft.get('speakers') or []) + ['narrator'] * n)[:n]
    for pos in range(0, len(missing), 7):
        batch = missing[pos:pos + 7]
        targets = {i: windows[i] - 1 for i in batch}
        context = [(i, sc['bg'], [a['id'] for a in sc.get('actors') or []])
                   for i, sc in sorted(scenes.items())]
        print('creative: recovering missing lines (inclusive)', targets, flush=True)
        request = (user + '\nExisting cast: ' + json.dumps(cast, ensure_ascii=False) +
                   '\nExisting scenes [from, place, actors]: ' + json.dumps(context, ensure_ascii=False) +
                   '\nMissing ranges {from: last segment inclusive}: ' + json.dumps(targets))
        repair = ai.chat(CREATIVE_SCHEMA + """
Fill ONLY the missing ranges. Start a scene at each required absolute "from" index. Add an
extra scene within a range if the story changes location or time. Match each beat to the
words there, showing the actions and reactions. Reuse cast IDs.
Return only {"characters": {only new characters}, "scenes": [...],
"voices": {"absolute segment index": "speaker id or narrator"}}. Do not renumber.
""", request, settings, max_tokens=5500)
        for cid, ch in (repair.get('characters') or {}).items():
            if isinstance(ch, dict):
                cast.setdefault(cid, ch)
        fixed = _usable_scenes(repair, n, cast)
        for first in batch:
            if first not in fixed:
                sec = round(tr['segments'][first]['start'])
                raise ValueError(f'ما اكتملت المشاهد عند الثانية {sec}. أعد كتابة المشاهد.')
            for i in range(first, windows[first]):
                if i in fixed:
                    scenes[i] = fixed[i]
                speakers[i] = (repair.get('voices') or {}).get(str(i), speakers[i])
    if not cast or not scenes:
        raise ValueError('الخطة بلا شخصيات أو مشاهد')
    draft.update(characters=cast, speakers=speakers, scenes=[scenes[i] for i in sorted(scenes)])
    _sync_cues(draft, tr)
    return sanitize(draft, tr, strict=True)


def _separate_pair(actors):
    """Keep overlapping faces readable while preserving travel and deliberate crossings."""
    if len(actors) != 2 or any(a['pose'] == 'lie' for a in actors):
        return
    paths = [a['x'] if isinstance(a['x'], list) else [a['x']] * 2 for a in actors]
    gap = [b - a for a, b in zip(*paths)]
    if max(map(abs, gap)) >= .27 or gap[0] * gap[1] < 0:
        return
    left, right = (0, 1) if sum(gap) >= 0 else (1, 0)
    for t in (0, 1):
        mid = min(.72, max(.28, (paths[left][t] + paths[right][t]) / 2))
        paths[left][t], paths[right][t] = mid - .16, mid + .16
    for actor, path in zip(actors, paths):
        actor['x'] = path if isinstance(actor['x'], list) else path[0]


def _direct_cuts(plan, tr):
    """Vary repeated framings and fill long holds without moving the story to a different set."""
    segments = tr['segments']
    scenes = plan['scenes']
    previous = None
    for index, sc in enumerate(scenes):
        start = segments[sc['from']]['start'] if index else 0
        end = (segments[scenes[index + 1]['from']]['start'] if index + 1 < len(scenes)
               else segments[-1]['end'])
        duration = end - start
        actors = sc['actors']
        _separate_pair(actors)
        ids = [a['id'] for a in actors if a['pose'] != 'lie']
        # A close-up tracks a fixed head position. Never target a walking or prone actor.
        stable = [a['id'] for a in actors if a['id'] in ids and not isinstance(a['x'], list)
                  and a['enter'] == a['exit'] == 'none']
        changes = sorted(sc['changes'], key=lambda c: c['at'])
        cuts = [sc] + [c for c in changes if c.get('camera')]
        place = (sc['bg'], sc['night'], sc['dream'])
        cast = tuple(sorted(a['id'] for a in actors))

        def frame(cut, at):
            hidden = {c.get('id') for c in changes if c['at'] <= at and c.get('hide')}
            present = [cid for cid in ids if cid not in hidden]
            safe = [cid for cid in stable if cid in present]
            t = start + at * duration
            speaker = next((sp for s, sp in zip(segments, plan['speakers'])
                            if s['start'] <= t < s['end'] and sp in safe), None)
            target = cut.get('focus') or sc.get('focus')
            if target not in safe:
                target = speaker or next(iter(safe), None)
            mode = cut.get('camera')
            if (mode == 'two' and len(present) < 2) or (mode == 'close' and not target):
                mode = 'wide'
            # For a repeated composition, prefer the speaking face, then the listener.
            if not mode or previous == (place, cast, mode, target if mode == 'close' else None):
                last = previous[-1] if previous else None
                target = next((x for x in [speaker, target, *safe] if x and x != last), None)
                if last and len(present) > 1 and speaker != target:
                    mode = 'two'
                elif target:
                    mode = 'close'
                elif previous and previous[2] == 'wide':
                    mode = 'pan'
                else:
                    mode = 'wide'
            cut['camera'] = mode
            if mode == 'close':
                cut['focus'] = target
            return (place, cast, mode, target if mode == 'close' else None)

        for j, cut in enumerate(cuts):
            a = cut.get('at', 0)
            b = cuts[j + 1]['at'] if j + 1 < len(cuts) else 1
            previous = frame(cut, a)
            count = math.ceil((b - a) * duration / MAX_HOLD)
            for k in range(1, count):
                extra = {'at': a + (b - a) * k / count}
                previous = frame(extra, extra['at'])
                changes.append(extra)
        sc['changes'] = sorted(changes, key=lambda c: c['at'])
    return plan


def story_mode(settings, style):
    return settings.get('creative_scenes') is True and (style or {}).get('engine') in ('toon3d', 'studio3d')


def make_plan(tr, settings, style=None, hint=''):
    return reverence.guard(_write_plan(tr, settings, style, hint), tr)


def _write_plan(tr, settings, style=None, hint=''):
    if story_mode(settings, style):
        from . import director
        return director.make_plan(tr, settings, style, hint)
    user = 'Segments:\n' + transcript_lines(tr)
    if style and style.get('notes'): user += '\n\nVisual style notes from the channel owner: ' + style['notes']
    if style and style.get('prefer_bgs'): user += '\nPreferred backgrounds: ' + ', '.join(style['prefer_bgs'])
    if hint: user += '\n\nExtra instruction: ' + hint
    try:
        creative = settings.get('creative_scenes') is True
        if creative:
            guide = '\nSuggested scene start indices: ' + str(list(_coverage(tr, [])))
            draft = ai.chat(CREATIVE_SCHEMA, user + guide, settings, max_tokens=7000)
            plan = _complete_scenes(draft, tr, settings, user)
        else:
            plan = sanitize(ai.chat(SCHEMA, user, settings, max_tokens=7000), tr)
        try: plan = check_plan(plan, tr, settings)
        except Exception as e: print('scene check skipped:', e)
        return _direct_cuts(plan, tr) if creative else plan
    except Exception as e:
        if settings.get('creative_scenes') is True:
            raise RuntimeError(f'توقّف الرسم لأن كتابة المشاهد لم تكتمل. {e}') from e
        print('planner failed, using fallback:', e)
        return fallback(tr)


CHECK_RULES = """
You are now the SECOND director checking a finished plan against the words, line by line, like a strict film editor.
For every scene, read the lines it covers. The picture must show exactly what is being said at that moment:
the people named are on screen (groups via "copies"), the place matches, objects mentioned appear as props,
the action said is the pose/arms/effect, the one speaking gets the close-up or a two-shot, and the sound effects fit.
Fix only scenes that do not match. Return JSON: {"fixes": [ {"scene": <index>, "new": <the full corrected scene object>} ],
"characters": {<only NEW characters you needed>}}. Keep "from" of each fixed scene unchanged. Return {"fixes": []} if all match."""


CHECK_SYS = SCHEMA + CHECK_RULES


def check_plan(plan, tr, settings):
    scenes = plan.get('scenes', []); n = len(tr['segments'])
    view = []
    for i, sc in enumerate(scenes):
        nxt = scenes[i + 1]['from'] if i + 1 < len(scenes) else n
        lines = ' / '.join(tr['segments'][k]['text'] for k in range(sc['from'], max(nxt, sc['from'] + 1)) if k < n)
        view.append(f'Scene {i} (lines {sc["from"]}-{max(nxt - 1, sc["from"])}): "{lines}"\n  plan: ' + json.dumps(sc, ensure_ascii=False))
    user = ('Characters:\n' + json.dumps(plan.get('characters', {}), ensure_ascii=False) + '\n\n' + '\n'.join(view))
    system = CHECK_SYS
    if settings.get('creative_scenes') is True:
        system = CREATIVE_PACING + CHECK_RULES + CREATIVE_REVIEW
        user += '\n\nTimed transcript:\n' + transcript_lines(tr)
    out = ai.chat(system, user, settings, max_tokens=7000)
    fixes = [f for f in (out.get('fixes') or []) if isinstance(f, dict) and isinstance(f.get('new'), dict)]
    if not fixes: print('scene check: all scenes match'); return plan
    new = copy.deepcopy(plan); new['characters'].update(out.get('characters') or {})
    for f in fixes:
        i = int(f.get('scene', -1))
        if 0 <= i < len(new['scenes']): f['new']['from'] = new['scenes'][i]['from']; new['scenes'][i] = f['new']
    print(f'scene check: fixed {len(fixes)} scene(s)')
    if settings.get('creative_scenes') is True:
        if len(_usable_scenes(new, n, new['characters'])) != len(scenes):
            raise ValueError('invalid scene correction')
        _sync_cues(new, tr)
        return sanitize(new, tr, strict=True)
    return sanitize(new, tr)


SCENE_EDIT_SYS = SCHEMA + """
You now EDIT ONE scene of an existing plan. Return JSON: {"scene": <the full updated scene object>, "characters": {<only NEW characters you added, if any>}}.
Keep everything in the scene that the request does not ask to change. Keep "from" the same."""


def edit_plan(plan, tr, scene_idx, request, settings, style=None):
    clean = reverence.guard(plan, tr)
    return reverence.guard(_edit(clean, tr, scene_idx, request, settings, style), tr)


def _edit(plan, tr, scene_idx, request, settings, style=None):
    if plan.get('direction') and 0 <= scene_idx < len(plan.get('scenes', [])):
        from . import director
        return director.edit(plan, tr, scene_idx, request, settings)
    if 0 <= scene_idx < len(plan.get('scenes', [])):
        sc = plan['scenes'][scene_idx]
        nxt = plan['scenes'][scene_idx + 1]['from'] if scene_idx + 1 < len(plan['scenes']) else len(tr['segments'])
        lines = '\n'.join(f"[{i}] {tr['segments'][i]['text']}" for i in range(sc['from'], max(nxt, sc['from'] + 1)) if i < len(tr['segments']))
        user = ('Whole story:\n' + transcript_lines(tr) + '\n\nCharacters:\n' + json.dumps(plan.get('characters', {}), ensure_ascii=False) +
                f'\n\nScene {scene_idx} covers these lines:\n{lines}\n\nCurrent scene:\n' + json.dumps(sc, ensure_ascii=False) +
                '\n\nOwner request: ' + request)
        try:
            out = ai.chat(SCENE_EDIT_SYS, user, settings, max_tokens=4000)
            new = copy.deepcopy(plan)
            new['characters'].update(out.get('characters') or {})
            s = out.get('scene') or out
            s['from'] = sc['from']
            new['scenes'][scene_idx] = s
            return sanitize(new, tr)
        except Exception as e:
            print('scene edit failed:', e)
            return plan
    return make_plan(tr, settings, style if story_mode(settings, style) else None, 'The owner asked for this change to the whole video: ' + request)


def _edit_plan_full(plan, tr, scene_idx, request, settings):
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


HOLY_ALWAYS = ['نبي', 'رسول', 'ملاك', 'ملائكة', 'الملائكة', 'جبريل', 'جبرائيل', 'ميكائيل', 'إسرافيل', 'اسرافيل', 'عزرائيل', 'ملك الموت',
               'عليه السلام', 'عليها السلام', 'صلى الله عليه', 'رضي الله عنه', 'صحابي', 'سيدنا']
HOLY_OLD = ['موسى', 'عيسى', 'إبراهيم', 'ابراهيم', 'نوح', 'يوسف', 'يونس', 'سليمان', 'داود', 'داوود', 'محمد', 'هارون', 'إسماعيل', 'اسماعيل',
            'إسحاق', 'اسحاق', 'يعقوب', 'أيوب', 'ايوب', 'زكريا', 'يحيى', 'صالح', 'هود', 'شعيب', 'لوط', 'إدريس', 'ادريس', 'الخضر', 'آدم', 'ادم',
            'أبو بكر', 'ابو بكر', 'عمر بن الخطاب', 'عثمان', 'علي بن أبي طالب']


def _holy(name, era):
    """Safety net: prophets, angels and companions are shown as light even if the model forgot.
    Prophets' personal names count only in old-era stories (today many people are called Yusuf or Muhammad)."""
    n = str(name or '')
    if any(h in n for h in HOLY_ALWAYS): return True
    n = n.strip()
    return era == 'old' and any(n == h or n.startswith(h + ' ') for h in HOLY_OLD)


CLOTHES = ['#8C4A2F', '#3F6E5A', '#2F4C7A', '#7A2E3B', '#C9A227', '#5B4A8B', '#D9CBB0', '#1F5C66', '#A0522D', '#6B7F3A', '#E8E2D4', '#4A4A52', '#B5651D', '#8E9AAF']
HEADCOL = ['#F2EFE6', '#C9302C', '#2B2B36', '#D8C8A8', '#3B5E8C', '#6E4B2A', '#E9D9B5', '#1E1E24']


def diversify(chars):
    """No two people look alike: different clothes colours, headwear colours, skin, and beards for the men."""
    import random as _r
    rnd = _r.Random(len(chars) * 7 + sum(len(k) for k in chars))
    used_top, used_head, used_look = set(), set(), set()
    skins = ['light', 'tan', 'brown', 'dark']
    for i, (cid, c) in enumerate(chars.items()):
        if c.get('type') == 'light': continue
        if c['top'].upper() in used_top:
            c['top'] = next((x for x in rnd.sample(CLOTHES, len(CLOTHES)) if x not in used_top), c['top'])
        used_top.add(c['top'].upper())
        look = (c['type'], c['head'], c['head_color'].upper())
        if look in used_look or (c['head'] != 'none' and c['head_color'].upper() in used_head and i > 0):
            if c['head'] in ('ghutra', 'turban', 'scarf', 'hair'):
                pool = ['#F2EFE6', '#C9302C', '#E9D9B5', '#D8C8A8', '#B23A3A'] if c['head'] == 'ghutra' else HEADCOL   # a ghutra is white, red or cream
                c['head_color'] = next((x for x in rnd.sample(pool, len(pool)) if x not in used_head), c['head_color'])
        used_head.add(c['head_color'].upper()); used_look.add((c['type'], c['head'], c['head_color'].upper()))
        if i > 0 and all(x.get('skin') == c['skin'] for x in list(chars.values())[:i] if x.get('type') != 'light') and rnd.random() < 0.5:
            c['skin'] = rnd.choice([k for k in skins if k != c['skin']])
        if c['type'] in ('man', 'old_man') and not ({'beard', 'mustache'} & set(c['extras'])) and rnd.random() < 0.6:
            c['extras'] = c['extras'] + [rnd.choice(['beard', 'mustache'])]
    return chars


def sanitize(p, tr, strict=False):
    n = len(tr['segments'])
    out = {'title': str(p.get('title', ''))[:90], 'description': str(p.get('description', ''))[:600], 'era': 'old' if p.get('era') == 'old' else 'modern',
           'tags': [str(t)[:30] for t in (p.get('tags') or [])][:8], 'lesson': str(p.get('lesson', ''))[:120]}
    chars = {}
    for cid, c in (p.get('characters') or {}).items():
        if not isinstance(c, dict): continue
        cid = str(cid)[:24]
        chars[cid] = {'name': str(c.get('name', cid))[:30], 'type': c.get('type') if (c.get('type') in TYPES or c.get('type') == 'light') else 'man',
                      'skin': c.get('skin') if c.get('skin') in SKINS else 'tan', 'top': _hex(c.get('top'), '#4a78c2'),
                      'bottom': _hex(c.get('bottom'), '#2f2f3a'), 'pattern': 'stripes' if c.get('pattern') == 'stripes' else 'plain',
                      'head': c.get('head') if c.get('head') in HEADS else 'hair', 'head_color': _hex(c.get('head_color'), '#2b2b36'),
                      'extras': [e for e in (c.get('extras') or []) if e in EXTRAS]}
        if reverence.forbidden(cid, c) or c.get('_offscreen'):
            chars[cid]['_offscreen'] = True
        if _holy(chars[cid]['name'], 'old' if p.get('era') == 'old' else 'modern'): chars[cid]['type'] = 'light'
    if not chars:
        if strict: raise ValueError('لا توجد شخصيات صالحة')
        return fallback(tr)
    diversify(chars)
    out['characters'] = chars
    sp = [s if s in chars else 'narrator' for s in (p.get('speakers') or [])][:n]
    out['speakers'] = sp + ['narrator'] * (n - len(sp))
    scenes = []
    for sc in p.get('scenes') or []:
        if not isinstance(sc, dict): continue
        s = {'from': int(_num(sc.get('from', 0), 0, max(n - 1, 0), 0)), 'bg': sc.get('bg') if sc.get('bg') in BGS else 'room',
             'night': bool(sc.get('night')), 'dream': bool(sc.get('dream')),
             'camera': sc.get('camera') if sc.get('camera') in ('wide', 'close', 'two', 'pan') else 'wide'}
        for flag in ('earth_only', 'offscreen'):
            if sc.get(flag) is True: s[flag] = True
        if sc.get('focus') in chars: s['focus'] = sc['focus']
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
            if a.get('mount') in ('camel', 'horse'): aa['mount'] = a['mount']
            if aa['pose'] == 'sit': aa['seat'] = a.get('seat') if a.get('seat') in ('chair', 'stool', 'cushion', 'none') else 'stool'
            if isinstance(a.get('move'), list) and len(a['move']) == 2: aa['move'] = [_num(a['move'][0], 0, 1, 0), _num(a['move'][1], 0, 1, .6)]
            if a.get('scale') is not None: aa['scale'] = _num(a['scale'], 0.6, 1.15, 0.9)
            if a.get('copies'): aa['copies'] = int(_num(a['copies'], 0, 4, 0))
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
        s['sfx'] = [{'id': x['id'], 'at': _num(x.get('at', 0), 0, 1, 0)} for x in (sc.get('sfx') or [])[:3] if isinstance(x, dict) and x.get('id') in SFX_MENU]
        chs = []
        for ch in (sc.get('changes') or [])[:14]:
            if ch.get('id') not in chars and not ch.get('camera'): continue
            cc = {'id': ch.get('id', ''), 'at': _num(ch.get('at', 0), 0, 1, 0)}
            for k in ('expr', 'arms', 'pose', 'facing', 'seat', 'hide', 'extras', 'x'):
                if k in ch: cc[k] = ch[k]
            if ch.get('camera') in ('wide', 'close', 'two', 'pan'):
                cc['camera'] = ch['camera']
                if ch.get('focus') in chars: cc['focus'] = ch['focus']
            if cc.get('expr') not in EXPRS: cc.pop('expr', None)
            if cc.get('arms') not in ARMS: cc.pop('arms', None)
            chs.append(cc)
        s['changes'] = chs
        scenes.append(s)
    scenes.sort(key=lambda z: z['from'])
    if not scenes:
        if strict: raise ValueError('لا توجد مشاهد صالحة')
        return fallback(tr)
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
  ending with a twist or a punchline. Use punctuation (، . ؟) so it reads well aloud. For dialogue use « » never the " character. No emoji. Nothing sectarian, no real living people.
- lesson: one short sentence moral."""


def write_story(topic, settings, seconds=55):
    words = int(max(20, min(240, seconds * 2.3)))   # narrator reads about 2.3 words a second
    sys_ = STORY_SYS.replace('110 to 150 words', f'about {int(words * 0.9)} to {words} words (it is read aloud in about {seconds} seconds)')
    return ai.chat(sys_, 'الموضوع: ' + topic, settings, max_tokens=2500)


TASHKEEL_SYS = """You are an expert Arabic voice editor for a Gulf (Saudi / Khaleeji) channel. Add diacritics (tashkeel) to a story that an Arabic
text-to-speech voice will read aloud, so every word comes out exactly the way a Gulf speaker says it: clear, natural, never broken.
- First decide the register. Our stories are almost always Gulf dialect, narration included. Then treat EVERY sentence as dialect:
  no classical case endings, no tanween, sukun on the end of words (قَالْ، رَاحْ، وِشْ، لَيْشْ، هَالْحِينْ، أَبِي، وَاجِدْ، زِيْنْ، مَا عَلَيْه، يَا وَلِيدِي).
  Only a story clearly written in standard Arabic gets standard vowelling (sukun before every pause).
- Mark smartly, not on every letter: always mark names (فَهْد، نَوَّاف، لُوْلُوَة، أُمّ سَالِم، أَبُو سَالِم), dialect words, every shadda, and any word a voice
  could read as a different word or in a classical way. Leave plain everyday words light. Too many marks make the voice sound formal and broken.
- Write numbers, dates and symbols as vowelled Arabic words (3 -> ثَلَاثْ، % -> بِالْمِيَّة).
- Do not change, add, remove or reorder any word, quote mark or punctuation (only the numbers-to-words rule may add words).
Return JSON only: {"text": "the same text with diacritics"}"""

_HARAKAT = re.compile(r'[\u064B-\u0652\u0670\u0640]')


def diacritize(text, settings):
    """Vowel the story for the voice. A stronger model does this (pronunciation matters more than a few halalas); the result is used
    only if every word is still the same word."""
    st = dict(settings or {})
    if os.environ.get('ANTHROPIC_API_KEY'): st.update(llm_provider='claude', claude_model=st.get('tashkeel_model') or 'claude-sonnet-5-5')
    out = ai.chat(TASHKEEL_SYS, text, st, max_tokens=6000)
    t = str((out or {}).get('text', '')).strip()
    plain = lambda s: [w for w in re.sub(r'[^\w\s]', ' ', _HARAKAT.sub('', s)).split()]
    a, b = plain(text), plain(t)
    if not t: return text
    if len(a) == len(b):
        bad = sum(1 for x, y in zip(a, b) if x != y and not any(ch.isdigit() for ch in x))
        if bad > max(1, len(a) // 25): print(f'diacritics skipped ({bad} words changed)'); return text
    elif abs(len(a) - len(b)) > max(3, len(a) // 10) or not any(ch.isdigit() for ch in text):
        print('diacritics skipped (word count changed)'); return text
    return t


STYLE_SYS = """You analyse frames from a short video the channel owner likes, plus their notes, and return a style JSON for our cartoon renderer:
{"name": "short Arabic name", "notes": "English notes for the scene director about mood, pace and look",
 "palette": {"wall_top": "#hex", "wall_bottom": "#hex", "floor": "#hex", "rug": "#hex", "chair": "#hex", "sky": "#hex", "card_top": "#hex", "card_bottom": "#hex"},
 "pace": 0.8..1.4, "caption_size": 60..84, "prefer_bgs": subset of ["room","palace","house","street","market","desert","sea","garden"],
 "engine": "3d" if everything is 3D-rendered, "hybrid" if the characters are flat 2D cartoons but the places are 3D-rendered (depth, real light and shadows), otherwise "2d",
 "sky": "sunset" or "day" or "night" (the usual outdoor sky in the frames),
 "line": 0..3 outline thickness around shapes (0 none, 1 thin, 2 medium, 3 thick),
 "shading": "flat" or "soft" or "toon" (how surfaces are shaded),
 "technique": "one short Arabic sentence describing how it is drawn (lines, shading, proportions, camera)",
 "dna": {"identity": "<English: what this look IS, e.g. hand-painted anime feature film / photoreal epic / stylized 3D animation>",
         "palette": "<English colour words>", "lighting": "...", "materials": "...", "textures": "...", "environment": "<the kind of worlds it shows>",
         "characters": "<how people are designed: proportions, faces, clothing>", "camera": "<shot sizes and moves it likes>", "lens": "...",
         "composition": "...", "motion": "...", "atmosphere": "...", "vfx": "<particles, glow, rain...>", "quality": "<render quality words>",
         "negative": "<what must never appear in this look>"}}
The "dna" is a precise, reusable recipe (English, a short phrase per field) so a picture generator can repaint ANY story in exactly this look.
Describe the look only, never the video's specific characters, brands or names. JSON only."""


def analyse_style(frames, notes, settings):
    st = ai.chat(STYLE_SYS, 'Owner notes: ' + (notes or 'none'), settings, max_tokens=2200, images=frames)
    pal = {k: _hex(v, None) for k, v in (st.get('palette') or {}).items()}
    return {'name': str(st.get('name', 'ستايل جديد'))[:30], 'notes': str(st.get('notes', ''))[:600] + ('\n' + notes if notes else ''),
            'palette': {k: v for k, v in pal.items() if v}, 'pace': _num(st.get('pace', 1), 0.7, 1.5, 1),
            'caption_size': int(_num(st.get('caption_size', 70), 56, 90, 70)),
            'prefer_bgs': [b for b in (st.get('prefer_bgs') or []) if b in BGS],
            'engine': {'3d': '3d', 'hybrid': 'hybrid'}.get(str(st.get('engine', '')).lower(), '2d'),
            'sky': st.get('sky') if st.get('sky') in ('sunset', 'day', 'night') else 'sunset',
            'line': int(_num(st.get('line', 2), 0, 3, 2)), 'shading': st.get('shading') if st.get('shading') in ('flat', 'soft', 'toon') else 'soft',
            'technique': str(st.get('technique', ''))[:160],
            'dna': {k: str(v)[:200] for k, v in (st.get('dna') or {}).items() if isinstance(v, (str, int, float)) and str(v).strip()}}


FIX_SYS = """You correct Arabic speech-to-text output. The audio is a short spoken story (often Egyptian or Gulf dialect, sometimes a sheikh telling a funny story).
The recogniser makes mistakes: wrong letters, split or merged words, words heard as similar-sounding wrong words.
Fix each line so it says what the speaker most likely said, keeping the dialect as spoken (do not convert to formal Arabic) and keeping the same meaning.
Use the context of the whole story. Add light punctuation (، . ؟). Do not add or remove content beyond fixing errors.
Return JSON only: {"lines": ["fixed line 0", "fixed line 1", ...]} with EXACTLY the same number of lines, in the same order."""


def fix_transcript(tr, settings, context='', protect=False):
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
            if protect:
                from .director import invented_attribution, words
                if invented_attribution(s['text'], new):
                    continue
                keep_times = words(s['text']) == words(new)
            else:
                keep_times = False
            s['raw'] = s['text']; s['text'] = new
            if not keep_times:
                s['words'] = []
    return tr
