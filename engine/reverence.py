"""Visual-only safeguards, shared by the planner, scene editor and renderers."""
import copy
import re
import unicodedata

RULE = """
ABSOLUTE VISUAL RULE, overriding all style, character, lighting and owner instructions:
Allah (God, the Creator, الله سبحانه وتعالى) must NEVER be depicted or personified,
including indirectly. No visible role, avatar, face, body, hand, shadow, point of view,
light figure, beam, glow, flash, sky sign, symbol, object, writing in the scenery, dialogue
bubble, lip sync or other visual proxy for God. The light rule for prophets, angels and
companions never applies to God. Never assign divine words to any actor. Preserve narration
and captions exactly. Keep the camera on the ordinary earthly place, the praying person
or listener's response. For a divine quotation or continuation, use narrator only, no
on-screen speaker, and set offscreen=true. Do not cut to a luminous character during a
reference to God even if a prophet is mentioned next. If alone, show the empty setting.
"""

def normalized(value):
    s = str(value or '').replace('ٱ', 'ا').replace('ـ', '')
    s = re.sub(r'(?i)\ballah\b', 'allah', s)
    s = re.sub(r'([a-z])([A-Z][a-z])', r'\1 \2', s)
    s = unicodedata.normalize('NFKD', s).casefold().replace('ى', 'ي')
    s = ''.join(c for c in s if unicodedata.category(c) not in ('Mn', 'Cf', 'Me'))
    return ' '.join(re.findall(r'[^\W_]+', s))


# Remove human names and honorifics only from the detection copy, NEVER the captions.
_NAMES = re.compile(
    r'\b(?:[وفبلك]?(?:عبد|عبيد|رسول|نبي|خليل|كليم|سيف|ولي|حبيب|اسد)\s*(?:الله|الرحمن|الرحيم|الخالق|الاله|القدير|القادر|العزيز|الكريم|الملك|الوهاب|الرحمان)'
    r'|(?:رضي|صلي|رحمه|رحمها) الله(?: عنه[ام]?| عليه)?|[وف]?رب (?:البيت|الاسرة|العمل|المنزل)'
    r'|(?:messenger|prophet|servant|friend) of (?:allah|god)|(?:abd|abdul|rasul|rasool) ?(?:allah|lah|rahman))\b')
_AR = (r'(?:[وف]?[بلك]?(?:الله|اللهم|لله|الاله|اله|الرب|ربنا|ربي|ربك|ربه|ربها|ربهم|ربكم|'
       r'رب العالمين|رب السموات|رب السماوات|رب العرش|الخالق|الرحمن|الرحمان|الذات الالهيه|الذات الالهية|'
       r'الهنا|الهي|الهك|الالهية|المولي عز وجل|الباري عز وجل|الحي القيوم|الواحد الاحد|ذو الجلال والاكرام|السميع البصير|رب العزة|المولي سبحانه|من خلقني)'
       r'|[وف]?(?:يا ?رب|يا رحمن|يا رحيم|يا الهي|سبحانه|عز وجل|جل جلاله|جل وعلا|تبارك وتعالي|قال تعالي|يقول تعالي|الحديث القدسي))')
_EN = (r'(?:allah(?:swt|taala)?|allaah|god|almighty|creator|deity|divine|rabb|'
       r'al rahman|ar rahman|ar rahmaan|lord of (?:the )?worlds|the lord|the most merciful)')
_REF = re.compile(r'\b(?:' + _AR + '|' + _EN + r')\b')
_SAID = re.compile(r'\b(?:[وف]?(?:قال|يقول|نادي|ينادي|اجاب|اوح[ىي]|يوحي|رد|سال|كلم|يكلم)'
                   r'(?:ه|ها|هم|ني|نا)?(?: (?:له|لها|لهم|اليه|لي))? (?:الله|الرب|ربه|ربي|ربنا|رب العالمين|رب العزة|الرحمن|الخالق|المولي|تعالي|عز وجل|جل جلاله|سبحانه)'
                   r'|[وف]?(?:الله|الرب|ربه|ربي|ربنا|الرحمن|الخالق)(?: (?:عز وجل|سبحانه وتعالي|تعالي))? (?:قال|يقول|ينادي|ناداه|يوحي)'
                   r'|[وف]?(?:يا عبادي|يا ابن ادم انك|قال في الحديث القدسي)|[وف]?(?:انا|اني انا) (?:الله|ربك|ربكم|الرحمن)'
                   r'|(?:god|allah|the lord) (?:said|says|replied|called))\b')
_PROXY = re.compile(r'\b(?:نور الهي|صوت (?:من السماء|سماوي|الهي)|شعاع الهي|نداء سماوي|تجلي الهي|'
                    r'heavenly voice|voice from (?:heaven|the sky)|godlight|godsvoice|godvoice|allahlight|'
                    r'noor allah|divinelight|divinevoice|al khaliq|al khalik)\b')


def humanless(text):
    return ' '.join(_NAMES.sub(' ', normalized(text)).split())


def mentions(text):
    x = humanless(text)
    return bool(_REF.search(x) or _PROXY.search(x) or _SAID.search(x))


def identity(value):
    """Identity labels differ from prose such as 'man praying to God'."""
    x = humanless(value)
    if not x:
        return False
    if x in {'رب', 'رب العالمين', 'المولي', 'الباري', 'الرحيم', 'الحي القيوم',
             'الواحد الاحد', 'المالك القدوس', 'الاله الحق', 'القدير', 'رب العزة', 'الرحمن الرحيم',
             'lord', 'the almighty', 'ilah', 'rab', 'rabb', 'arrahman', 'alrahman', 'the creator'}:
        return True
    return bool(_PROXY.search(x) or _REF.match(x) or re.search(
        r'\b(?:صوت|نور|نداء|كلام|يد|وجه|تجلي|خطاب|ضمير|شخصية|رمز|شعاع|يمثل|تمثيل) (?:الذات |من )?(?:الله|الرب|ربنا|الرحمن|الخالق|المولي|الهي|الالهية)\b'
        r'|\b(?:voice|hand|light|presence|symbol|image|form|representation)(?: of)? (?:god|allah|the lord)\b', x))


def forbidden(cid, char, role=''):
    if (normalized(cid).replace(' ', '') in {'allah', 'allahswt', 'god', 'godalmighty', 'allahlight',
             'divinepresence', 'voiceofallah', 'voiceofgod', 'thelord', 'allahvoice', 'allahgod'} or
            any(identity(s) for s in (cid, char.get('name'), char.get('role'), char.get('type'), role))):
        return True
    if char.get('type') == 'light' or char.get('light'):
        if mentions(char.get('name')) or mentions(char.get('role')) or mentions(role):
            return True
        return normalized(char.get('name')) in {
            '', 'نور', 'النور', 'صوت', 'النور السماوي', 'نور عظيم', 'نور من السماء',
            'شعاع', 'ضوء', 'light', 'voice', 'holy light', 'heavenly light', 'glow'}
    return False


def _earthly(scene, ids, narration):
    """No luminous figure, target, symbol or pointing-to-an-empty-slot substitute."""
    scene['earth_only'] = True
    scene['actors'] = [a for a in scene.get('actors', []) if a.get('id') in ids]
    scene['props'] = [p for p in scene.get('props', []) if not p.get('on') and
                      p.get('type') in {'door','table','chair','stool','chest','palm','rock','food',
                                        'cup','tea','camel','horse','flock','cow','goat','sheep','cat',
                                        'dog','birds','cart','sack','water','bread','jar','well'}]
    scene.update(effects=[], sfx=[], dream=False, cut=True)
    scene.pop('holy', None)
    scene.pop('light', None)
    scene.pop('focus', None)
    scene['camera'] = 'close' if len(ids) == 1 else 'wide'
    if len(ids) == 1:
        a = scene['actors'][0]
        if isinstance(a.get('x'), list) or a.get('pose') == 'lie' or a.get('mount') or any(
                a.get(k) not in (None, 'none') for k in ('enter','exit')):
            scene['camera'] = 'wide'
        else:
            scene['focus'] = a['id']
    for a in scene['actors']:
        if a.get('arms') == 'point' or (narration and a.get('arms') == 'talk'):
            a['arms'] = 'rest'
    changes = []
    for ch in scene.get('changes', []):
        if ch.get('id') not in ids:
            continue
        for key in ('camera', 'focus', 'hide', 'light', 'holy'):
            ch.pop(key, None)
        if ch.get('arms') == 'point' or (narration and ch.get('arms') == 'talk'):
            ch['arms'] = 'rest'
        changes.append(ch)
    scene['changes'] = changes
    if 'dialogue' in scene:
        scene['dialogue'] = [] if narration else [t for t in scene['dialogue'] if t.get('who') in ids]


def guard(source, tr):
    """Deterministic and idempotent. Also accepts saved plans from earlier releases."""
    plan = copy.deepcopy(source)
    characters = plan.get('characters') or {}
    direction = plan.get('direction') or {}
    roles = direction.get('roles') or {}
    beats = {b.get('i'): b for b in direction.get('beats', [])}
    blocked = {k for k, c in characters.items() if forbidden(k, c, roles.get(k)) or c.get('_offscreen')}
    blocked.update(k for k, role in roles.items() if identity(k) or identity(role))
    for k in blocked:
        characters.pop(k, None)
        roles.pop(k, None)
    lights = {k for k,c in characters.items() if c.get('type') == 'light' or c.get('light')}
    speakers = plan.get('speakers') or []
    segments = tr.get('segments') or []
    scenes = plan.get('scenes') or []
    continuation = False
    for si, sc in enumerate(scenes):
        start = int(sc.get('from', 0))
        stop = int(scenes[si+1]['from']) if si+1 < len(scenes) else len(segments)
        indices = range(start, min(stop, len(segments)))
        refs = {a.get('id') for a in sc.get('actors', [])}
        refs.update(ch.get('id') for ch in sc.get('changes', []))
        refs.update(ch.get('focus') for ch in sc.get('changes', []))
        refs.update(p.get('on') for p in sc.get('props', []))
        refs.update(t.get('who') for t in sc.get('dialogue', []))
        refs.add(sc.get('focus'))
        refs.update(speakers[i] for i in indices if i < len(speakers))
        invalid = any(k in blocked or identity(k) for k in refs if k)
        narration = invalid or bool(sc.get('offscreen'))
        sensitive = narration or bool(sc.get('earth_only'))
        for i in indices:
            beat = beats.get(i, {})
            text = segments[i].get('text', '')
            sentence = humanless(text)
            quote = bool(_SAID.search(sentence))
            if continuation and re.match(r'^(?:[وف]?(?:قال|قالت|اجاب|سالت|ساله|ثم|فقالت|فقال|سمع|التفت|عاد|ذهب))\b', sentence):
                continuation = False
            narration |= bool(beat.get('offscreen') or quote or continuation)
            # Carry a reporting clause across a segment break or a split quotation.
            continuation = (quote or continuation) and (text.rstrip().endswith(('،', ':', '«', '...'))
                or bool(re.search(r'(?:قال|يقول|نادي|اوح[ىي]) (?:الله|ربه|الرب|تعالي)(?: عز وجل| تعالي)?$', sentence)))
            sensitive |= mentions(text) or mentions(beat.get('action', ''))
        sensitive |= any(mentions(p.get('text', '')) or identity(p.get('icon')) for p in sc.get('props', []))
        sensitive |= any(mentions(t.get('quote', '')) for t in sc.get('dialogue', []))
        sensitive |= any(identity(a.get('type')) or a.get('light') for a in sc.get('actors', []))
        sensitive |= any(mentions(x.get('type')) for k in ('effects','props') for x in sc.get(k, []))
        if not (sensitive or narration):
            continue
        visible = {a['id'] for a in sc.get('actors', []) if a.get('id') in characters
                   and a['id'] not in lights and not a.get('light') and not identity(a.get('type'))}
        _earthly(sc, visible, narration)
        if narration:
            sc['offscreen'] = True
        for i in indices:
            if i < len(speakers) and (narration or speakers[i] not in visible):
                speakers[i] = 'narrator'
            if i in beats:
                b = beats[i]
                b['turns'] = [] if narration else [t for t in b.get('turns', []) if t.get('who') in visible]
                b['motion'] = [m for m in b.get('motion', []) if m.get('id') in visible]
                b['world'] = 'real'
                if not visible:
                    b['action'] = 'لقطة هادئة للمكان دون شخصيات أو رموز.'
                elif narration or refs.intersection(lights) or mentions(b.get('action')):
                    b['action'] = 'تبقى الكاميرا على ردّ فعل الحاضرين في المكان.'
                if narration:
                    b['offscreen'] = True
    for j, who in enumerate(speakers):
        if who in blocked or identity(who):
            speakers[j] = 'narrator'
    return plan


def visual_transcript(plan, tr):
    """The external image planners receive only an ordinary scene cue for protected lines."""
    result = copy.deepcopy(tr)
    segs = result.get('segments', [])
    scenes = plan.get('scenes') or []
    for i, sc in enumerate(scenes):
        if sc.get('earth_only'):
            end = scenes[i+1]['from'] if i+1 < len(scenes) else len(segs)
            for seg in segs[sc.get('from',0):end]:
                seg['text'] = 'A quiet view of the ordinary surroundings. Natural ambient lighting only.'
                seg.pop('raw', None)
                seg['words'] = []
    return result


def screen_manifest(man, plan):
    """Exclude protected scenes from paid image generation, including cached assets."""
    local = {i for i, sc in enumerate(plan.get('scenes', [])) if sc.get('earth_only')}
    names = man.get('characters') or {}
    rejected = {k for k, value in names.items() if identity(k) or mentions(value)}
    safe = []
    for s in man.get('shots', []):
        if int(s.get('scene', 0)) in local:
            continue  # render.py supplies the original deterministic scene in this interval
        if (any(k in rejected or identity(k) for k in s.get('chars') or []) or
                mentions(s.get('prompt')) or mentions(s.get('motion')) or
                isinstance(s.get('holy'), dict) and mentions(s['holy'])):
            raise ValueError('استُبعد وصف بصري غير مسموح به')
        safe.append(s)
    if not safe:
        raise ValueError('المشاهد تحتاج إلى الرسم المحلي')
    for k in rejected:
        names.pop(k, None)
        (man.get('refs') or {}).pop(k, None)
    man['shots'] = safe
