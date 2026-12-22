"""External AI services: transcription (Groq Whisper), text models (Claude or Groq), voice (edge-tts)."""
import base64, json, os, re, time
import requests

GROQ = 'https://api.groq.com/openai/v1'

# token use in this run, per model: {model: [input_tokens, output_tokens, calls]}
USAGE = {}
PRICES = {'claude-haiku-5-5': (0.10, 0.50), 'claude-sonnet-5-5': (2.0, 10.0), 'claude-opus-5-5': (4.0, 20.0)}   # USD per million tokens


def _count(model, i, o):
    u = USAGE.setdefault(model, [0, 0, 0]); u[0] += int(i or 0); u[1] += int(o or 0); u[2] += 1


def cost_usd(usage):
    tot = 0.0
    for model, (i, o, n) in usage.items():
        p = PRICES.get(model)
        if p: tot += i / 1e6 * p[0] + o / 1e6 * p[1]
    return tot


def _key(name):
    v = os.environ.get(name, '').strip()
    if not v: raise RuntimeError(f'المفتاح {name} غير موجود في أسرار GitHub (Secrets)')
    return v


# ---------------------------------------------------------------- transcription
def transcribe(audio_path, language='ar', prompt=''):
    """Return {'language', 'segments':[{start,end,text,words:[{word,start,end}],flag}]}."""
    path = audio_path
    if os.path.getsize(path) > 24 * 1024 * 1024:   # free tier limit 25MB: re-encode small
        import subprocess, tempfile
        small = os.path.join(tempfile.mkdtemp(), 'a.mp3')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-b:a', '48k', small], check=True)
        path = small
    for attempt in range(4):
        with open(path, 'rb') as f:
            r = requests.post(f'{GROQ}/audio/transcriptions', headers={'Authorization': 'Bearer ' + _key('GROQ_API_KEY')},
                              files={'file': (os.path.basename(path), f)},
                              data=[('model', 'whisper-large-v3'), ('language', language), ('response_format', 'verbose_json'),
                                    ('timestamp_granularities[]', 'word'), ('timestamp_granularities[]', 'segment'), ('temperature', '0')] + ([('prompt', prompt[:800])] if prompt else []),
                              timeout=300)
        if r.status_code == 429: time.sleep(20 * (attempt + 1)); continue
        r.raise_for_status(); break
    j = r.json()
    words = [{'word': w.get('word', '').strip(), 'start': float(w['start']), 'end': float(w['end'])} for w in (j.get('words') or [])]
    segs = []
    for s in j.get('segments') or []:
        st, en = float(s['start']), float(s['end'])
        sw = [w for w in words if st - 0.05 <= (w['start'] + w['end']) / 2 <= en + 0.05]
        segs.append({'start': st, 'end': en, 'text': s.get('text', '').strip(), 'words': sw,
                     'flag': (s.get('avg_logprob', 0) < -0.55) or (s.get('compression_ratio', 1) > 2.4)})
    if not segs and j.get('text'):
        segs = [{'start': 0.0, 'end': float(j.get('duration', 10)), 'text': j['text'].strip(), 'words': words, 'flag': False}]
    return {'language': language, 'segments': segs}


# ---------------------------------------------------------------- text model
def chat(system, user, settings, max_tokens=6000, images=None, json_mode=True):
    provider = settings.get('llm_provider', 'claude')
    if provider == 'claude' and not os.environ.get('ANTHROPIC_API_KEY'):
        provider = 'groq'   # fall back to the free model when no Claude key is set
    for attempt in range(4):
        try:
            if provider == 'claude':
                content = []
                for im in images or []:
                    content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                                                'data': base64.b64encode(open(im, 'rb').read()).decode()}})
                content.append({'type': 'text', 'text': user})
                r = requests.post('https://api.anthropic.com/v1/messages', timeout=max(240, int(max_tokens / 30)), headers={   # a long answer (the film director) takes minutes
                    'x-api-key': _key('ANTHROPIC_API_KEY'), 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
                    json={'model': settings.get('claude_model', 'claude-haiku-5-5'), 'max_tokens': max_tokens, 'system': system,
                          'messages': [{'role': 'user', 'content': content}]})
                if r.status_code in (429, 529, 500, 503): time.sleep(15 * (attempt + 1)); continue
                if r.status_code >= 400:   # say WHY (no credit, wrong model name...) instead of a bare "400 Bad Request"
                    try: why = (r.json().get('error') or {}).get('message') or r.text[:200]
                    except Exception: why = r.text[:200]
                    if 'credit balance' in why.lower(): raise RuntimeError('رصيد Claude في Anthropic خلص. اشحنه من console.anthropic.com (Plans & Billing) وبعدين أعد الرسم')
                    raise RuntimeError(f'Claude رفض الطلب ({r.status_code}): {why[:200]}')
                js = r.json(); us = js.get('usage') or {}
                _count(settings.get('claude_model', 'claude-haiku-5-5'), us.get('input_tokens', 0) + us.get('cache_read_input_tokens', 0) + us.get('cache_creation_input_tokens', 0), us.get('output_tokens', 0))
                text = ''.join(b.get('text', '') for b in js.get('content', []) if b.get('type') == 'text')
            else:
                text = _groq_chat(system, user, settings, max_tokens, images, json_mode)
                if text is None: time.sleep(20 * (attempt + 1)); continue
            if not json_mode: return text
            try:
                return parse_json(text)
            except ValueError as e:
                print('bad JSON from model, asking again:', e); bad = e
                user = user + '\n\nReturn strictly valid JSON. Inside strings never use the " character; use « » for quotes.'
                continue
        except (requests.Timeout, requests.ConnectionError):
            time.sleep(10)
    if 'bad' in locals(): raise RuntimeError('النموذج رجّع رد مو مرتب مرتين ورا بعض، جرّب مرة ثانية')
    raise RuntimeError('خدمة النموذج ما ردت بعد عدة محاولات')


GROQ_TEXT = ['openai/gpt-oss-120b', 'llama-3.3-70b-versatile', 'openai/gpt-oss-20b', 'llama-3.1-8b-instant']
GROQ_VISION = ['meta-llama/llama-4-scout-17b-16e-instruct', 'meta-llama/llama-4-maverick-17b-128e-instruct']


def _groq_chat(system, user, settings, max_tokens, images, json_mode):
    """Try the configured Groq model, then other known models (models get renamed/retired). None = retry later."""
    hdr = {'Authorization': 'Bearer ' + _key('GROQ_API_KEY')}
    first = settings.get('groq_model')
    cands = GROQ_VISION if images else ([first] if first else []) + [m for m in GROQ_TEXT if m != first]
    for model in cands:
        content = user
        if images:
            content = [{'type': 'text', 'text': user}] + [
                {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(open(im, 'rb').read()).decode()}}
                for im in images[:4]]
        for use_json in ([True, False] if json_mode else [False]):
            body = {'model': model, 'max_tokens': min(max_tokens, 8000), 'temperature': 0.6,
                    'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': content}]}
            if use_json: body['response_format'] = {'type': 'json_object'}
            r = requests.post(f'{GROQ}/chat/completions', timeout=240, json=body, headers=hdr)
            if r.status_code in (429, 500, 503): return None
            if r.ok:
                js = r.json(); us = js.get('usage') or {}
                _count('groq:' + str(js.get('model', 'free')), us.get('prompt_tokens', 0), us.get('completion_tokens', 0))
                return js['choices'][0]['message']['content']
            print(f'groq {model} -> {r.status_code}: {r.text[:300]}')
            if r.status_code == 400 and use_json: continue      # model may not support JSON mode; try plain
            break                                                # 404/403 etc: next model
    if images:   # no vision model available: analyse from the notes alone
        return _groq_chat(system, user + '\n(No images available; rely on the notes.)', settings, max_tokens, None, json_mode)
    raise RuntimeError('ما فيه نموذج متاح في Groq لحسابك')


def parse_json(text):
    text = text.strip()
    m = re.search(r'```(?:json)?\s*(.*?)```', text, re.S)
    if m: text = m.group(1)
    a, b = text.find('{'), text.rfind('}')
    if a >= 0 and b > a: text = text[a:b + 1]
    try:
        return json.loads(text)
    except ValueError:
        pass
    # models sometimes put raw quotes inside Arabic dialogue: try to mend the JSON
    try:
        from json_repair import repair_json
        out = repair_json(text, return_objects=True)
        if isinstance(out, (dict, list)) and out: return out
    except ImportError:
        pass
    fixed = re.sub(r'(?<=[\u0600-\u06FF\s:،!؟.])"(?=[\u0600-\u06FF\s])', '«', text)
    return json.loads(fixed)


# ---------------------------------------------------------------- voice (for topics without audio)
def _edge(text, out_mp3, voice, rate):
    import asyncio, edge_tts

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary='WordBoundary')
        bounds = []
        with open(out_mp3, 'wb') as f:
            async for ch in comm.stream():
                if ch['type'] == 'audio': f.write(ch['data'])
                elif ch['type'] in ('WordBoundary', 'SentenceBoundary'):
                    st = ch['offset'] / 1e7; du = ch['duration'] / 1e7
                    bounds.append({'type': ch['type'], 'word': ch['text'], 'start': st, 'end': st + du})
        return bounds
    return asyncio.run(run())


def _even_bounds(text, mp3):
    """No timing info: spread the words over the audio length by their size."""
    import subprocess
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', mp3],
                               capture_output=True, text=True).stdout.strip() or 0)
    toks = text.split(); tot = sum(len(t) + 2 for t in toks) or 1; t = 0.25; usable = max(dur - 0.5, 1); out = []
    for w in toks:
        d = usable * (len(w) + 2) / tot; out.append({'type': 'WordBoundary', 'word': w, 'start': t, 'end': t + d * 0.92}); t += d
    return out


LAST_NARRATOR, LAST_ELEVEN_ERR = '', ''


def eleven_voice_auto():
    """No voice chosen in the settings: pick one from the account (an Arabic one first, else a deep male narrator)."""
    r = requests.get('https://api.elevenlabs.io/v1/voices', headers={'xi-api-key': _key('ELEVEN_API_KEY')}, timeout=60)
    if r.status_code == 401: raise RuntimeError('مفتاح ElevenLabs غلط')
    r.raise_for_status(); vs = r.json().get('voices') or []
    if not vs: raise RuntimeError('ما فيه أصوات في حساب ElevenLabs')
    txt = lambda v: (json.dumps(v.get('labels') or {}) + ' ' + (v.get('name') or '') + ' ' + (v.get('description') or '')).lower()
    for v in vs:
        if 'arab' in txt(v) or '"ar"' in txt(v): return v['voice_id']
    for name in ('Adam', 'Brian', 'Daniel', 'George', 'Bill', 'Callum'):
        for v in vs:
            if (v.get('name') or '').split()[0] == name: return v['voice_id']
    male = [v for v in vs if 'male' in txt(v) and 'female' not in txt(v)]
    return (male or vs)[0]['voice_id']


def tts_eleven(text, out_mp3, voice_id, speed=1.0, model='eleven_multilingual_v2'):
    """ElevenLabs voice (optional, needs ELEVEN_API_KEY). Returns word boundaries from its character timings."""
    r = requests.post(f'https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128', timeout=300,
                      headers={'xi-api-key': _key('ELEVEN_API_KEY'), 'content-type': 'application/json'},
                      json={'text': text, 'model_id': model, 'voice_settings': {'stability': 0.45, 'similarity_boost': 0.8, 'style': 0.25, 'speed': speed}})
    if r.status_code >= 400:   # say why, in words the owner can act on
        try: d = r.json().get('detail') or {}
        except Exception: d = {}
        st = (d.get('status') or d.get('code') or '') if isinstance(d, dict) else ''
        msg = (d.get('message') or '') if isinstance(d, dict) else str(d)
        why = {'invalid_api_key': 'مفتاح ElevenLabs غلط', 'quota_exceeded': 'رصيد ElevenLabs خلص هذا الشهر',
               'voice_not_found': 'رقم الصوت مو موجود في حسابك', 'max_character_limit_exceeded': 'القصة أطول من المسموح في باقتك',
               'paid_plan_required': 'هذا الصوت يحتاج اشتراك مدفوع', 'payment_required': 'هذا الصوت يحتاج اشتراك مدفوع',
               'only_for_creator+': 'هذا الصوت يحتاج باقة Creator', 'detected_unusual_activity': 'ElevenLabs أوقف الحساب المجاني مؤقتًا (نشاط غير معتاد)'}.get(st)
        if not why and 'free' in msg.lower(): why = 'هذا الصوت مو متاح للحساب المجاني'
        e = RuntimeError(f"{why or 'ElevenLabs رفض الطلب'} ({r.status_code} {st} {msg[:120]})".strip()); e.status = st; e.code = r.status_code
        raise e
    js = r.json()
    open(out_mp3, 'wb').write(base64.b64decode(js['audio_base64']))
    al = js.get('alignment') or js.get('normalized_alignment') or {}
    ch, st, en = al.get('characters', []), al.get('character_start_times_seconds', []), al.get('character_end_times_seconds', [])
    bounds, cur, s0, e0 = [], '', None, None
    for c, a, b in zip(ch, st, en):
        if c.isspace():
            if cur: bounds.append({'type': 'WordBoundary', 'word': cur, 'start': s0, 'end': e0}); cur = ''
            continue
        if not cur: s0 = a
        cur += c; e0 = b
    if cur: bounds.append({'type': 'WordBoundary', 'word': cur, 'start': s0, 'end': e0})
    return bounds


def tts(text, out_mp3, voice='ar-SA-HamedNeural', rate='-5%', eleven=None):
    """Speak text (ElevenLabs if asked, else Microsoft voice, retried; Google voice as last backup). Returns transcript dict with word timings."""
    import time
    global LAST_NARRATOR, LAST_ELEVEN_ERR
    bounds, err = None, None; LAST_NARRATOR, LAST_ELEVEN_ERR = '', ''
    if eleven is not None:
        try:
            vid = (eleven.get('voice') or '').strip() or eleven_voice_auto()
            try:
                bounds = tts_eleven(text, out_mp3, vid, eleven.get('speed', 1.0))
            except RuntimeError as e1:
                # the chosen voice is not usable on this account (library voice on the free plan, wrong id…): try one of the account's own voices
                if getattr(e1, 'status', '') in ('invalid_api_key', 'quota_exceeded', 'detected_unusual_activity') or not (eleven.get('voice') or '').strip(): raise
                alt = eleven_voice_auto()
                print('ElevenLabs: chosen voice refused,', e1, '-> trying', alt)
                bounds = tts_eleven(text, out_mp3, alt, eleven.get('speed', 1.0))
                LAST_ELEVEN_ERR = f'الصوت اللي اخترته ما اشتغل ({e1})، استخدمت صوت ثاني من حسابك'
            print('narrator: ElevenLabs', vid); LAST_NARRATOR = 'eleven'
        except Exception as e:
            print('ElevenLabs failed, using the free voice:', e); bounds = None; LAST_ELEVEN_ERR = str(e)[:200]
    for k in range(0 if bounds else 3):
        try:
            bounds = _edge(text, out_mp3, voice, rate)
            if os.path.getsize(out_mp3) > 2000: LAST_NARRATOR = 'edge'; break
            bounds = None
        except Exception as e:
            err = e; print('edge-tts try', k + 1, 'failed:', e)
        time.sleep(3 * (k + 1))
    if not bounds:
        try:
            from gtts import gTTS
            gTTS(text, lang='ar', slow=rate.startswith('-1')).save(out_mp3)
            print('used Google voice backup'); LAST_NARRATOR = 'google'
        except Exception as e:
            raise RuntimeError(f'ما قدرت أطلّع صوت الراوي ({err or e})')
        bounds = []
    if not any(b['type'] == 'WordBoundary' for b in bounds) and not bounds:
        bounds = _even_bounds(text, out_mp3)
    words = [b for b in bounds if b['type'] == 'WordBoundary']
    if not words:   # only sentences: spread words
        for b in bounds:
            toks = b['word'].split(); n = max(len(toks), 1); d = (b['end'] - b['start']) / n
            words += [{'word': w, 'start': b['start'] + i * d, 'end': b['start'] + (i + 1) * d} for i, w in enumerate(toks)]
    # attach punctuation from the source text to words, then cut into segments
    toks = text.split(); j = 0
    for w in words:
        while j < len(toks) and w['word'].strip('،؟.!,:') not in toks[j]: j += 1
        if j < len(toks): w['word'] = toks[j]; j += 1
    segs, cur = [], []
    for w in words:
        cur.append(w)
        if w['word'][-1:] in '.؟!،' and len(cur) >= 4 or len(cur) >= 10:
            segs.append(cur); cur = []
    if cur: segs.append(cur)
    return {'language': 'ar', 'segments': [{'start': s[0]['start'], 'end': s[-1]['end'], 'text': ' '.join(x['word'] for x in s),
                                            'words': [{'word': x['word'], 'start': x['start'], 'end': x['end']} for x in s], 'flag': False}
                                           for s in segs]}
