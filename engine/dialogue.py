"""Every character speaks in its own studio voice (ElevenLabs), the narrator tells the rest, like a radio play.
One sound track with word timings; each line knows who says it (so the right mouth moves and the right actor is cast).
Used by the «استوديو 3D» style. Lines in the story are the quoted parts: «...»; the speaker is the nearest character
name written before the quote (أبو سالم قال: «...»)."""
import os, re, json, shutil, tempfile, subprocess
import requests
from . import ai, store, studio, planner
from .render import duration

TITLES = ('الشيف', 'الجار', 'الشرطي', 'الأستاذ', 'الأستاذة', 'الدكتور', 'الدكتورة', 'عم', 'العم', 'خالة', 'الخالة', 'الشيخ')
TAIL_WORDS = ('النكدي', 'قيمر')
NOT_SPOKEN = ('ورقة', 'مكتوب', 'كتب', 'لوحة', 'رسالة', 'الضيوف', 'الناس', 'الجماهير', 'الجمهور', 'الكل', 'الجميع', 'يصفقون', 'يهتفون')
QUOTE = re.compile(r'«([^»]+)»')
TASH = re.compile(r'[\u064B-\u0652\u0670\u0640]')
# how a line is said, from the words just before it
EMO_WORDS = [('shout', ['صرخ', 'صاح', 'زعق', 'يصرخ', 'تصرخ', 'يصيح', 'تصيح', 'بأعلى صوت']), ('whisper', ['همس', 'يهمس', 'تهمس', 'بصوت واطي']),
             ('sad', ['بكى', 'بكت', 'يبكي', 'تبكي', 'حزين', 'بحزن', 'دموع']), ('scared', ['ارتجف', 'ارتجفت', 'خاف', 'خافت', 'مرعوب', 'برعب', 'بخوف']),
             ('angry', ['معصب', 'معصبة', 'غضب', 'بعصبية', 'بغضب', 'زعلان']), ('happy', ['ضحك', 'ضحكت', 'فرح', 'فرحان', 'بفرح', 'يضحك']),
             ('warm', ['بحنان', 'دافي', 'بهدوء', 'بحب', 'ابتسم', 'ابتسمت'])]
# ElevenLabs settings per feeling: steadier for calm lines, freer and stronger for shouting
EMO_SET = {'': (0.45, 0.25, 0), 'narrate': (0.62, 0.12, 0), 'shout': (0.22, 0.8, 3), 'angry': (0.3, 0.65, 2), 'scared': (0.3, 0.55, 0), 'sad': (0.55, 0.45, -1),
           'whisper': (0.7, 0.15, -7), 'happy': (0.35, 0.6, 1), 'excited': (0.35, 0.6, 1), 'warm': (0.6, 0.35, 0)}


def strip(t): return TASH.sub('', t or '')


def roster():
    """studio characters with their names and the short forms a story may use (الشيف بدر -> بدر)"""
    out = []
    for x in studio.lib().get('items', []):
        if x.get('kind') != 'char' or x.get('status') != 'ready' or not (x.get('name') or '').strip(): continue
        nm = x['name'].strip(); w = nm.split(); al = {nm}
        if len(w) > 1 and w[0] in TITLES: al.add(' '.join(w[1:]))
        if len(w) > 1 and w[-1] in TAIL_WORDS: al.add(' '.join(w[:-1]))
        out.append({'id': x['id'], 'name': nm, 'aliases': sorted(al, key=len, reverse=True), 'item': x})
    return out


def _names_in(text, ros):
    t = strip(text); hits = []
    for r in ros:
        for a in r['aliases']:
            for m in re.finditer(r'(?<![\u0600-\u06FF])[وفبل]?' + re.escape(a) + r'(?![\u0600-\u06FF])', t): hits.append((m.end(), r, m.start()))
    return sorted(hits, key=lambda h: h[0])


def split(story, ros):
    """the story -> [{'who', 'id', 'text', 'emo'}]; who = '' is the narrator"""
    parts, pos, last = [], 0, None
    for m in QUOTE.finditer(story):
        before = story[pos:m.start()]
        if before.strip(): parts.append({'who': '', 'id': '', 'text': before.strip(' \n'), 'emo': ''})
        ctx = before[-200:]; sc = strip(ctx)
        cut0 = max(sc.rfind(c) for c in '.!؟…،\n')   # the quote belongs to the clause right before it
        clause = sc[cut0 + 1:] if cut0 >= 0 else sc
        hits = _names_in(clause, ros) if clause.strip() else []
        if hits: sp = hits[-1][1]                                    # «قال أبو سالم: ...»
        elif any(w in clause for w in NOT_SPOKEN): sp = None         # a written note, a sign, a crowd: the narrator reads it
        else:                                                        # the person the sentence before was about (… يبتسم. «...»)
            far = _names_in(ctx, ros); sp = far[-1][1] if far else last
        near = clause
        emo = next((e for e, ws in EMO_WORDS if any(w in near for w in ws)), '')
        q = m.group(1).strip()
        if not emo and sp:   # the character's nature: a psycho or a mysterious one speaks quietly, a gloomy one heavily
            ty = str(((sp.get('item') or {}).get('bio') or {}).get('type', ''))
            emo = 'whisper' if ty in ('سيكوباتي', 'غامض') else 'sad' if ty in ('سوداوي', 'سوداوية') else ''
        if not emo and q.endswith('!'): emo = 'excited'
        parts.append({'who': sp['name'] if sp else '', 'id': sp['id'] if sp else '', 'text': q, 'emo': emo})
        if sp: last = sp
        pos = m.end()
    tail = story[pos:]
    if tail.strip(): parts.append({'who': '', 'id': '', 'text': tail.strip(' \n'), 'emo': ''})
    out = []
    for p in parts:   # narration in one flowing piece (a quoted note read by the narrator joins it), no stray dots at the start
        p['text'] = p['text'].lstrip(' .،\n') if not p['id'] else p['text']
        if not strip(p['text']).strip(' .،…!؟:\n'): continue
        if out and not p['id'] and not out[-1]['id']: out[-1]['text'] = out[-1]['text'].rstrip() + ' ' + p['text']
        else: out.append(p)
    return out


_VOICES = {}
def _account_voices():
    if 'v' not in _VOICES:
        r = requests.get('https://api.elevenlabs.io/v1/voices', headers={'xi-api-key': os.environ['ELEVEN_API_KEY']}, timeout=60); r.raise_for_status()
        _VOICES['v'] = r.json().get('voices') or []
    return _VOICES['v']


def voice_of(sid):
    """(voice_id, pitch semitones, speed) for a studio character: its own recorded voice, or the best match for its personality"""
    it = studio.get_item(sid) if sid else None
    if not it: return None
    spec = store.load(os.path.join(store.ROOT, it.get('spec_path', '')), {}) if it.get('spec_path') else {}
    t = studio._traits(it, spec)
    vid = (it.get('voice') or {}).get('voice_id')
    if not vid:
        ranked = studio._rank_voices(t, _account_voices())
        if not ranked: return None
        vid = ranked[0]['voice_id']
    if store.settings().get('voice_pure', True) is not False:   # the voice exactly as ElevenLabs speaks it: no pitch or speed changes of ours
        return vid, 0.0, 1.0
    return vid, max(-2.0, min(2.0, float(t.get('pitch') or 0))), max(0.85, min(1.1, float(t.get('speed') or 1)))   # small pitch moves only: big ones sound broken


V3_TAG = {'shout': '[shouts]', 'whisper': '[whispers]', 'sad': '[sad]', 'angry': '[angry]', 'happy': '[happily]', 'excited': '[excited]', 'scared': '[nervously]', 'warm': '[warmly]'}


def _post(vid, body):
    import base64
    r = requests.post(f'https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128', timeout=300,
                      headers={'xi-api-key': os.environ['ELEVEN_API_KEY'], 'content-type': 'application/json'}, json=body)
    if r.status_code >= 400: raise RuntimeError(f'{r.status_code} {r.text[:160]}')
    js = r.json(); al = js.get('alignment') or js.get('normalized_alignment') or {}
    words, cur, s0, e0 = [], '', None, None
    for c, a, b in zip(al.get('characters', []), al.get('character_start_times_seconds', []), al.get('character_end_times_seconds', [])):
        if c.isspace():
            if cur: words.append({'word': cur, 'start': s0, 'end': e0}); cur = ''
            continue
        if not cur: s0 = a
        cur += c; e0 = b
    if cur: words.append({'word': cur, 'start': s0, 'end': e0})
    words = [w for w in words if not (w['word'].startswith('[') or w['word'].endswith(']'))]   # the feeling tag is not spoken
    return base64.b64decode(js['audio_base64']), words


def _tts(text, out, vid, speed, emo, prev='', nxt=''):
    """multilingual v2 by default (clear, stable Arabic); the text before and after each line is sent along so a short piece keeps
    the tone of the whole sentence (no broken fragments). eleven_v3 only if chosen in the settings."""
    st = store.settings(); model = st.get('eleven_dialog_model', 'eleven_multilingual_v2')
    if model == 'eleven_v3':
        try:
            audio, words = _post(vid, {'text': (V3_TAG.get(emo, '') + ' ' + text).strip(), 'model_id': 'eleven_v3', 'language_code': 'ar',
                                       'voice_settings': {'stability': 0.5, 'similarity_boost': 0.8, 'speed': max(0.8, min(1.15, speed))}})
            open(out, 'wb').write(audio); return words
        except Exception as e: print('eleven_v3 refused, using multilingual v2:', str(e)[:160])
    stab, sty, _ = EMO_SET.get(emo, EMO_SET[''])
    if st.get('voice_pure', True) is not False:   # close to ElevenLabs' own defaults: the most natural, least broken speech
        vs = {'stability': 0.5 if emo != 'narrate' else 0.6, 'similarity_boost': 0.75, 'style': 0.0 if emo in ('', 'narrate', 'warm', 'whisper', 'sad') else 0.2, 'use_speaker_boost': True}
        if abs(speed - 1.0) > 0.01: vs['speed'] = max(0.9, min(1.05, speed))
    else:
        vs = {'stability': max(0.45, stab), 'similarity_boost': 0.8, 'style': min(0.5, sty), 'use_speaker_boost': True, 'speed': max(0.85, min(1.05, speed))}
    body = {'text': text, 'model_id': 'eleven_multilingual_v2', 'voice_settings': vs}
    if prev: body['previous_text'] = prev[-300:]
    if nxt: body['next_text'] = nxt[:300]
    try:
        audio, words = _post(vid, body)
        open(out, 'wb').write(audio); return words
    except Exception as e:
        print('multilingual v2 with settings refused, plain call:', str(e)[:160])
        return ai.tts_eleven(text, out, vid, speed)


def _clean(src, dst, semis=0.0, speed=1.0, gain=0):
    """wav without silence at the ends; character voices pitched (kids higher) without changing their speed"""
    k = 2 ** (semis / 12.0); flt = []
    pure = store.settings().get('voice_pure', True) is not False
    if semis and not pure: flt.append(f'asetrate=44100*{k:.4f},aresample=44100,atempo={max(0.5, min(2.0, 1 / k)):.4f}')
    if gain and not pure: flt.append(f'volume={gain}dB')
    # only the dead air at the ends goes, gently (a soft first or last sound of a word is never cut)
    flt.append('silenceremove=start_periods=1:start_threshold=-58dB:start_silence=0.06,areverse,silenceremove=start_periods=1:start_threshold=-58dB:start_silence=0.08,areverse')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-ac', '2', '-ar', '44100', '-af', ','.join(flt), dst], check=True)
    return duration(dst)


def line_audio(text, sid, emo, tmp, tag, narrator_vid, narrator_speed=1.0, prev='', nxt=''):
    """one line spoken by a character (sid) or the narrator (sid ''): returns (wav, seconds, words with times from 0)"""
    v = voice_of(sid) if sid else None
    vid, semis, speed = v if v else (narrator_vid, 0.0, narrator_speed)
    raw, wav = os.path.join(tmp, f'{tag}.mp3'), os.path.join(tmp, f'{tag}.wav')
    words = _tts(text, raw, vid, speed, emo if sid else 'narrate', prev, nxt)   # the narrator: steady, warm, unhurried
    lead = 0.0
    try:   # where the speech starts in the raw file, to move the word times with the trimmed silence
        out = subprocess.run(['ffmpeg', '-i', raw, '-af', 'silencedetect=n=-45dB:d=0.05', '-f', 'null', '-'], capture_output=True, text=True).stderr
        m = re.search(r'silence_end: ([\d.]+)', out); first = re.search(r'silence_start: ([\d.]+)', out)
        if m and first and float(first.group(1)) < 0.02: lead = float(m.group(1))
    except Exception: pass
    d = _clean(raw, wav, semis, 1.0, EMO_SET.get(emo, EMO_SET[''])[2] if sid else 0)
    w2 = [{'word': w['word'], 'start': max(0.0, (w['start'] - lead)), 'end': max(0.0, (w['end'] - lead))} for w in (words or [])]
    return wav, d, w2


def record(story, out_mp3, settings):
    """the whole story as a radio play -> out_mp3; returns the transcript (segments with who speaks) or None if it cannot"""
    if not os.environ.get('ELEVEN_API_KEY'): return None
    ros = roster(); parts = split(story, ros)
    if not any(p['id'] for p in parts): return None   # no studio character speaks: the narrator alone is fine
    # vowel marks for the whole story at once, then the same split (so names are still found in the plain text)
    spoken = None
    if settings.get('play_tashkeel', False):
        try:
            d = planner.diacritize(story, settings)
            sp_parts = split(d, ros) if d else []
            if len(sp_parts) == len(parts): spoken = [p['text'] for p in sp_parts]
        except Exception as e: print('diacritics skipped:', e)
    pace = settings.get('tts_pace', 'normal'); nspeed = {'slow': 0.9, 'normal': 0.95, 'fast': 0.99}.get(pace, 0.95)   # a calm storyteller pace
    nvid = (settings.get('eleven_voice') or '').strip() or ai.eleven_voice_auto()
    tmp = tempfile.mkdtemp(prefix='play-'); pieces, segs, t = [], [], 0.0
    try:
        prev_id = None
        for i, p in enumerate(parts):
            text = (spoken[i] if spoken else p['text']).strip()
            prev = ' '.join(x['text'] for x in parts[max(0, i - 2):i]); nxt = ' '.join(x['text'] for x in parts[i + 1:i + 3])
            try: wav, d, words = line_audio(text, p['id'], p['emo'], tmp, f'l{i}', nvid, nspeed, prev, nxt)
            except Exception as e:
                print('line failed, the narrator reads it:', p['who'], e); wav, d, words = line_audio(text, '', '', tmp, f'l{i}', nvid, nspeed, prev, nxt)
            gap = 0.0 if prev_id is None else (0.12 if prev_id == p['id'] else 0.32 if not p['id'] else 0.22)
            if gap:
                g = os.path.join(tmp, f'g{i}.wav'); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'anullsrc=r=44100:cl=stereo:d={gap}', g], check=True)
                pieces.append(g); t += gap
            pieces.append(wav)
            plain = [strip(w['word']) if not settings.get('caption_tashkeel', False) else w['word'] for w in words]
            ws = [{'word': plain[k], 'start': round(t + w['start'], 3), 'end': round(t + min(w['end'], d), 3)} for k, w in enumerate(words)]
            if not ws: ws = [{'word': strip(text), 'start': round(t, 3), 'end': round(t + d, 3)}]
            # the narrator's lines are cut into sentences, a character's line stays one piece
            cur = []
            for w in ws:
                cur.append(w)
                if not p['id'] and re.search(r'[.!؟…]$', w['word']) and len(cur) >= 3:
                    segs.append({'start': cur[0]['start'], 'end': cur[-1]['end'], 'text': ' '.join(x['word'] for x in cur), 'words': cur, 'who': '', 'speaker_id': ''}); cur = []
            if cur: segs.append({'start': cur[0]['start'], 'end': cur[-1]['end'], 'text': ' '.join(x['word'] for x in cur), 'words': cur, 'who': p['who'], 'speaker_id': p['id'], 'emo': p['emo'] if p['id'] else ''})
            t += d; prev_id = p['id']
        lst = os.path.join(tmp, 'list.txt')
        with open(lst, 'w') as f: f.write(''.join(f"file '{x}'\n" for x in pieces))
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-b:a', '192k', out_mp3], check=True)
        cast = {}
        for p in parts:
            if p['id']: cast[p['who']] = p['id']
        return {'language': 'ar', 'segments': segs, 'duration': round(t, 3), 'voices': 'play', 'voice_cast': cast}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def apply_to_plan(plan, tr):
    """the planner's speakers and the studio cast follow the recorded voices: the one who speaks a line is the one whose mouth moves"""
    if not plan or not tr or tr.get('voices') != 'play': return plan
    chars = plan.get('characters') or {}; segs = tr.get('segments') or []
    ros = {r['name']: r for r in roster()}
    def find(who):
        r = ros.get(who); names = r['aliases'] if r else [who]
        for cid, c in chars.items():
            nm = strip((c or {}).get('name') or '')
            if any(a == nm or a in nm or (nm and nm in a) for a in names): return cid
        return None
    sp = list(plan.get('speakers') or [])
    sp += ['narrator'] * (len(segs) - len(sp))
    studio_cast = plan.setdefault('studio', {}).setdefault('cast', {})
    for i, g in enumerate(segs):
        if g.get('speaker_id'):
            cid = find(g.get('who', ''))
            if cid: sp[i] = cid; studio_cast[cid] = g['speaker_id']
        elif g.get('who', None) == '':
            sp[i] = 'narrator'
    plan['speakers'] = sp[:len(segs)]
    return plan
