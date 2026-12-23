"""Command line: python -m engine.main <action> [id] [arg]

actions: process, topic, prepare, render, replan, edit, publish, style, remind, alert
"""
import shutil, json, os, random, re, subprocess, sys, tempfile, time, traceback, datetime

from . import store, progress as checkpoints
from . import ai, planner, render as R, reverence
from .publish import youtube_upload, notify

APP_URL = os.environ.get('APP_URL', '')


def link(eid=None):
    """Tapping a notification opens the Android app itself (rukn://), never a web page."""
    try: native = store.settings().get('app_links', True)
    except Exception: native = True
    if native: return 'rukn://app/' + (f'ep={eid}' if eid else '')
    return APP_URL + (f'#ep={eid}' if eid and APP_URL else '')


def approve_link(eid):
    """The «أوافق» button under a notification: opens the app, which approves the episode at once."""
    try: native = store.settings().get('app_links', True)
    except Exception: native = True
    return ('rukn://app/' if native else APP_URL + '#') + f'approve={eid}'


def good_title(t):
    t = (t or '').replace('#shorts', '').strip()
    return t if sum(ch.isalpha() for ch in t) >= 4 else ''


def set_status(eid, status, **kw):
    m = store.meta(eid); m['status'] = status; m.update(kw); store.save_meta(eid, m); return m


def find_style(m, s):
    styles = [x for x in store.styles() if x.get('status') == 'ready' and x.get('id') not in BUILTIN_STYLES]
    sid = m.get('style')
    if sid in BUILTIN_STYLES: return dict(BUILTIN_STYLES[sid]) if BUILTIN_STYLES[sid] else None
    if sid and sid != 'auto':
        for st in styles:
            if st.get('id') == sid:
                st = dict(st)
                if st.get('use_palette') is False: st.pop('palette', None)
                return st
    if s.get('mix_styles') and styles:
        return random.choice(styles + [None])
    return None


# ---------------------------------------------------------------- actions
def process(eid):
    """Uploaded audio -> media branch -> transcript."""
    s = store.settings(); m = store.meta(eid)
    checkpoints.phase('audio')
    audio = store.inbox_take(eid, 'audio') or store.media_find(eid, 'audio')
    if not audio: raise RuntimeError('ما لقيت ملف الصوت لهذي الحلقة')
    set_status(eid, 'transcribing')
    ctx = ' '.join(x for x in (m.get('title', ''), m.get('source_name', ''), m.get('hint', '')) if x)
    checkpoints.phase('transcribe')
    tr = ai.transcribe(audio, prompt=ctx)
    checkpoints.phase('correct')
    tr = planner.fix_transcript(tr, s, ctx, protect=planner.story_mode(s, {'engine': m.get('style') or m.get('engine')}))
    store.save(store.ep_file(eid, 'transcript.json'), tr)
    flagged = sum(1 for x in tr['segments'] if x.get('flag'))
    factory = bool(s.get('factory'))
    st = 'needs_review' if (s.get('review_text', True) and not factory) else 'ready'
    set_status(eid, st, duration=tr['segments'][-1]['end'] if tr['segments'] else 0, flagged=flagged)
    if factory:   # factory mode: transcribe -> draw straight away, no review
        global CUR; CUR = eid
        render_ep(eid, replan=True)
        notify('حلقة جاهزة', f"{store.meta(eid).get('title') or 'مقطع جديد'}: انرسمت وتنتظر دورها في النشر", link(eid))
        return
    if st == 'needs_review':
        notify('النص جاهز للمراجعة', f"{m.get('title') or 'مقطع جديد'}: {len(tr['segments'])} سطر، منها {flagged} تحتاج نظرة", link(eid))


def _is_story(t):
    """a finished story rather than an idea: long, several sentences, or written dialogue in «»"""
    t = t or ''
    return len(t) >= 280 and (t.count('«') >= 2 or sum(t.count(c) for c in '.!؟…') >= 5)


def topic(eid):
    """Episode from a text idea: the model writes the story, edge-tts reads it."""
    s = store.settings(); m = store.meta(eid)
    set_status(eid, 'writing')
    checkpoints.phase('story')
    idea = (m.get('topic') or '').strip()
    if _is_story(idea):   # the owner pasted a finished story: it is read exactly as written, never rewritten
        lines = [x.strip() for x in re.split(r'\n+|\s{2,}', idea) if x.strip()]   # the app may join lines with double spaces
        title = lines[0] if lines and len(lines[0]) <= 60 and not any(c in lines[0] for c in '«».:،') else ''
        st = {'story': '\n'.join(lines[1:] if title else lines), 'title': title, 'lesson': ''}
    else:
        idea = idea or s.get('auto_topic_theme') or 'قصة قصيرة طريفة فيها عبرة'; secs = int(m.get('length') or s.get('story_seconds', 55)); st = None
        if (find_style(m, s) or {}).get('engine') == 'studio3d':   # our troupe, their personalities, every line with its speaker and tone
            try:
                from . import filmdirector
                st = filmdirector.write_story(idea, s, secs)
            except Exception as e: print('troupe writer failed, the plain writer takes over:', e)
        st = st or planner.write_story(idea, s, secs)
    if not isinstance(st, dict) or len(str(st.get('story', ''))) < 40:
        raise RuntimeError('النموذج ما كتب قصة صالحة، جرّب مرة ثانية')
    voice(eid, st['story'])
    m = store.meta(eid)
    m.update({'title': m.get('title') or st.get('title', ''), 'lesson': m.get('lesson') or st.get('lesson', ''), 'story': st['story'],
              'status': 'needs_review' if s.get('review_text', True) else 'ready', 'generated': True})
    store.save_meta(eid, m)


def voice(eid, story):
    """Narrator reads the story (with diacritics) -> audio.mp3 + timed transcript. Saved to the media branch at once."""
    s = store.settings(); m = store.meta(eid)
    checkpoints.phase('narrate')
    mp3 = store.media_path(eid, 'audio.mp3')
    rate = {'slow': '-15%', 'normal': '-5%', 'fast': '+8%'}.get(m.get('pace') or s.get('tts_pace', 'normal'), '-5%')
    pace = m.get('pace') or s.get('tts_pace', 'normal')
    # ElevenLabs whenever its key is there, unless the owner picked the free Microsoft voice
    eleven = {'voice': s.get('eleven_voice', '').strip(), 'speed': {'slow': 0.9, 'normal': 1.0, 'fast': 1.1}.get(pace, 1.0)} \
        if s.get('narrator') != 'edge' and os.environ.get('ELEVEN_API_KEY') else None
    tr = None
    if eleven is not None and m.get('style') == 'studio3d' and s.get('multi_voice', True):   # every studio character in its own voice
        try:
            from . import dialogue
            tr = dialogue.record(story, mp3, s)
            if tr:
                m = store.meta(eid); m.update(narrator_used='play', narrator_error='', voice_cast=tr.get('voice_cast', {})); store.save_meta(eid, m)
                store.save(store.ep_file(eid, 'transcript.json'), tr)
                try: store.media_commit()
                except Exception as e: print('early media save skipped:', e)
                return tr
        except Exception as e:
            import traceback; traceback.print_exc()
            notify('أصوات الشخصيات ما زبطت', f'قريتها بصوت الراوي بس: {str(e)[:150]}', link(eid), tags='warning')
    spoken = story
    if s.get('tashkeel', True):
        try: spoken = planner.diacritize(spoken, s)
        except Exception as e: print('diacritics skipped:', e)
    tr = ai.tts(spoken, mp3, s.get('tts_voice', 'ar-SA-HamedNeural'), rate=rate, eleven=eleven)
    m = store.meta(eid); m['narrator_used'] = ai.LAST_NARRATOR; m['narrator_error'] = ai.LAST_ELEVEN_ERR; store.save_meta(eid, m)
    if eleven is not None and ai.LAST_NARRATOR != 'eleven':
        notify('صوت ElevenLabs ما اشتغل', f'استخدمت الصوت المجاني بداله: {ai.LAST_ELEVEN_ERR}', link(eid), tags='warning')
    elif ai.LAST_ELEVEN_ERR:
        notify('غيّرت صوت ElevenLabs', ai.LAST_ELEVEN_ERR, link(eid), tags='warning')
    elif ai.LAST_NARRATOR == 'google':
        notify('صوت مايكروسوفت ما اشتغل', 'استخدمت صوت جوجل الاحتياطي. اضغط «أعد صوت الراوي» بعدين.', link(eid), tags='warning')
    if not s.get('caption_tashkeel', False):   # captions stay clean unless the owner wants the marks shown
        import re as _re
        strip = lambda x: _re.sub(r'[\u064B-\u0652\u0670]', '', x)
        for sg in tr['segments']:
            sg['text'] = strip(sg['text'])
            for w in sg.get('words', []): w['word'] = strip(w['word'])
    store.save(store.ep_file(eid, 'transcript.json'), tr)
    try: store.media_commit()   # keep the voice even if a long drawing job is stopped later
    except Exception as e: print('early media save skipped:', e)
    return tr


def revoice(eid):
    """Record the same story again (the narrator setting may have changed) and draw it with the scenes it already has."""
    m = store.meta(eid)
    if not m.get('story'): raise RuntimeError('هذي الحلقة من مقطع صوتي مرفوع، ما فيها قصة مكتوبة أعيد تسجيلها')
    d = os.path.join(store.MEDIA, eid)
    store.media_open()
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.startswith('audio') or f.startswith('video'): os.remove(os.path.join(d, f))
    voice(eid, m['story'])
    render_ep(eid)


def _audio(eid):
    a = store.media_find(eid, 'audio')
    if not a:
        m = store.meta(eid)
        if m.get('story'):   # written story whose voice got lost (e.g. a stopped job): read it again
            print('voice missing, recording the story again')
            voice(eid, m['story']); a = store.media_find(eid, 'audio')
        if not a: raise RuntimeError('ملف الصوت مفقود. لو المقطع مرفوع منك، ارفعه مرة ثانية.')
    return a


def render_ep(eid, replan=False, hint=''):
    checkpoints.phase('load')
    audio = _audio(eid)   # first: may re-record a lost narration, which also renews the transcript
    s = store.settings(); m = store.meta(eid)
    tr = store.load(store.ep_file(eid, 'transcript.json'))
    if not tr or not tr.get('segments'): raise RuntimeError('ما فيه نص لهذي الحلقة')
    style = find_style(m, s)
    plan_path = store.ep_file(eid, 'plan.json')
    plan = store.load(plan_path)
    set_status(eid, 'rendering')
    directed = planner.story_mode(s, style) if replan or not plan else plan.get('direction')
    if directed and not m.get('text_reviewed'):
        from .director import protect_text
        tr = protect_text(tr)
    if replan or not plan:
        checkpoints.phase('script')
        plan = None
        if (style or {}).get('engine') == 'studio3d':
            try:   # the film director stages the whole story (places, blocking, acting, camera, objects)
                from . import filmdirector
                plan = reverence.guard(filmdirector.make_plan(tr, s, style, hint), tr)
            except Exception as e:
                print('film director failed, the scene planner takes over:', e); plan = None
        if not plan: plan = planner.make_plan(tr, s, style, hint)
        store.save(plan_path, plan)
        plan['_fresh'] = True   # «draw it again completely»: the cinematic shots are planned from scratch too
        m = store.meta(eid)
        for k in ('title', 'description', 'lesson'):
            if plan.get(k) and not (good_title(m.get(k)) if k == 'title' else m.get(k)): m[k] = plan[k]
        if not m.get('tags'): m['tags'] = plan.get('tags', [])
        if style: m['style_used'] = style.get('id')
        store.save_meta(eid, m)
    else:
        # Re-rendering a cached plan skips the text model. Enforce the same rule here.
        checkpoints.phase('reuse')
        if plan.get('film') and plan.get('film_raw'):   # the film director's beats follow their lines on the current voice track
            try:
                from . import filmdirector
                plan = filmdirector.rebuild(plan, tr)
            except Exception as e: print('film rebuild skipped:', e)
        clean = reverence.guard(plan, tr)
        if clean != plan:
            store.save(plan_path, clean)
        plan = clean
    checkpoints.phase('setup')
    m = store.meta(eid)
    for kind in ('intro', 'outro'):
        if m.get(f'remove_{kind}'):
            old = store.media_find(eid, kind)
            if old: os.remove(old)
            m.pop(f'remove_{kind}'); store.save_meta(eid, m)
        new = os.path.join(store.DATA, 'inbox')
        if os.path.isdir(new) and any(f.startswith(f'{eid}-{kind}.') for f in os.listdir(new)):
            old = store.media_find(eid, kind)
            if old: os.remove(old)
            store.inbox_take(eid, kind)
    intro = store.media_find(eid, 'intro'); outro = store.media_find(eid, 'outro')
    out = store.media_path(eid, 'video.mp4')
    use3d = (style or {}).get('engine') == '3d' or m.get('engine') == '3d'
    usestudio = not use3d and (style or {}).get('engine') == 'studio3d'   # the studio's own characters: only this style reads the studio
    usetoon = not use3d and ((style or {}).get('engine') in ('toon3d', 'studio3d') or m.get('engine') == 'toon3d')
    if usetoon:
        from . import toon3d as RT
        if usestudio: from . import studioep as RT
        style = {**(style or {}), 'budget_min': float(s.get('toon_budget_min', 30))}   # small enough that it drops to 900p/720p on slow runners
    if use3d: from . import render3d as R3
    if use3d: style = {**(style or {}), 'q3d': m.get('q3d') or s.get('quality_3d', 'high'), 'budget_min': float(s.get('render_budget_min', 110))}
    cache = os.path.dirname(store.media_path(eid, 'cache/x'))   # finished scenes are kept here: later edits redraw only what changed
    os.makedirs(cache, exist_ok=True)
    style = {**(style or {}), '_cache': cache}
    import time as _t; _start = _t.time()
    kw = dict(style=style, mascot=s.get('mascot'),
              lesson=m.get('lesson', '') if m.get('mascot_outro', s.get('mascot_outro', True)) else '',
              brand=s.get('brand', 'ركن هادئ'), intro_audio=intro, outro_audio=outro,
              subscribe=s.get('subscribe_line', True) and m.get('mascot_outro', True), sfx=m.get('sfx_level') or s.get('sfx_level', 'light'))
    total = None; cs = s.get('cine') or {}
    paid_ok = cs.get('enabled') is not False   # the master switch for paid engines
    want_cine = paid_ok and ((m.get('engine') == 'cine') or ((style or {}).get('engine') == 'cine'))
    if (style or {}).get('engine') == 'aiworld' and not use3d and not usetoon:
        from . import gen, aiworld
        note = {}
        if not paid_ok: note['why'] = 'المحركات المدفوعة مطفية من الإعدادات'
        elif not gen.available(): note['why'] = 'مفتاح FAL_KEY مو موجود في أسرار GitHub (أو اسمه غلط)'
        else: kw['world_ai'] = lambda RR: aiworld.backgrounds(plan, tr, s, style, cache, store, RR.scenes, note)
        try:
            total = R.render(plan, tr, audio, out, **kw)
        finally:
            try: gen.save_spend(store, eid)
            except Exception as e: print('spend not saved:', e)
        m = store.meta(eid); m['engine_used'] = 'aiworld' if note.get('ok') else 'free'; m['cine_why'] = '' if note.get('ok') else note.get('why', '')
        store.save_meta(eid, m)
        if not note.get('ok') and note.get('why') and not note.get('budget') and paid_ok:
            notify('انرسمت بالخلفيات العادية', f"ما قدرت أرسم العالم بالذكاء الاصطناعي: {note['why']}", link(eid), tags='warning')
    if want_cine and plan.get('scenes') and all(sc.get('earth_only') for sc in plan['scenes']):
        # No paid visuals needed for an entirely local timeline.
        want_cine = False
        set_status(eid, 'rendering', engine_used='free', cine_why='رسم محلي للمشاهد المحمية')
    if want_cine:
        from . import gen, cine as C
        why = None
        if not gen.available():
            why = 'مفتاح FAL_KEY مو موجود في أسرار GitHub (أو اسمه غلط)'
            print('cinematic engine is on but FAL_KEY is not set: using the free engine')
        else:
            try:
                total = R.render(plan, tr, audio, out, cine=lambda RR: C.prepare(plan, tr, s, style, cache, store, RR), **kw)
                m = store.meta(eid); m['engine_used'] = 'cine'; m['cine_why'] = ''; store.save_meta(eid, m)
            except gen.BudgetError as e:
                why = str(e)
                print('cinematic engine stopped by the budget:', e)
                stt = store.state()
                if stt.get('budget_noted') != datetime.date.today().isoformat():
                    notify('الميزانية وصلت حدها', f'{e}. رسمت الحلقة بالمحرك المجاني، وما انصرف شي زيادة. تقدر ترفع الحد من الإعدادات.', link(eid), tags='moneybag')
                    stt['budget_noted'] = datetime.date.today().isoformat(); store.save_state(stt)
            except Exception as e:
                import traceback; traceback.print_exc()
                why = f'خطأ في المحرك السينمائي: {str(e)[:200]}'
                print('cinematic engine failed, using the free engine:', e)
            finally:
                try: gen.save_spend(store, eid)
                except Exception as e: print('spend not saved:', e)
    if total is None and usetoon:
        if usestudio and tr.get('voices') == 'play':
            from . import dialogue
            plan = dialogue.apply_to_plan(plan, tr); store.save(plan_path, plan)
        if usestudio:
            from . import studioep
            total = RT.render(plan if plan.get('film') else studioep.merge_scenes(plan, tr), tr, audio, out, **kw)
        else:
            total = RT.render(plan, tr, audio, out, **kw)
        m = store.meta(eid); m['engine_used'] = 'studio3d' if usestudio else 'toon3d'
        if usestudio: m['studio_cast'] = getattr(RT.render, 'cast_names', {})
        store.save_meta(eid, m)
        if usestudio and getattr(RT.render, 'studio', None):   # keep the actors and places: a later edit changes only what was asked
            pl = store.load(plan_path) or plan
            if getattr(RT.render, 'qa_plan', None): pl = RT.render.qa_plan   # the staging as corrected by the visual check
            pl['studio'] = {**(pl.get('studio') or {}), **RT.render.studio}; store.save(plan_path, pl)   # the director's objects stay too
    if total is None:
        total = (R3 if use3d else R).render(plan, tr, audio, out, **kw)
        if want_cine:
            m = store.meta(eid); m['engine_used'] = 'free'; m['cine_why'] = why or ''; store.save_meta(eid, m)
            if why and 'الميزانية' not in why and 'ميزانية' not in why:
                notify('انرسمت بالمحرك المجاني', f'ما قدرت أرسمها سينمائي: {why}', link(eid), tags='warning')
    checkpoints.phase('thumbnail')
    import cv2  # thumbnail for the app
    cap = cv2.VideoCapture(out); cap.set(cv2.CAP_PROP_POS_MSEC, min(total * 400, 20000)); ok, fr = cap.read()
    if ok: cv2.imwrite(store.media_path(eid, 'thumb.jpg'), cv2.resize(fr, (270, 480)), [cv2.IMWRITE_JPEG_QUALITY, 80])
    took = (_t.time() - _start) / 60
    try:
        stt = store.state(); k = 'render_min_3d' if use3d else 'render_min_toon' if usetoon else 'render_min_2d'
        stt[k] = round(took if not stt.get(k) else 0.6 * stt[k] + 0.4 * took, 1)
        # Keep the scheduler's existing fields. Learn minutes per minute of narration
        # separately, excluding edits that may have reused cached scenes.
        if plan.get('_fresh') and total > 0:
            kind = ('3d_' + style['q3d'] if use3d else 'toon3d' if usetoon else
                    'cine' if want_cine and not why else 'aiworld' if (style or {}).get('engine') == 'aiworld'
                    else 'hybrid' if (style or {}).get('engine') == 'hybrid' else '2d')
            history = stt.setdefault('render_rates', {})
            seconds = float(tr['segments'][-1].get('end') or total)
            if seconds >= 10:
                history[kind] = (history.get(kind, []) + [round(60 * took / seconds, 2)])[-7:]
        store.save_state(stt)
    except Exception as e: print('timing not saved:', e)
    set_status(eid, 'rendered', video_duration=round(total, 1), rendered_at=store.now_iso(), approved=m.get('approved', False), render_minutes=round(took, 1), intro_dur=round(R.duration(intro), 3) if intro else 0)
    return plan


SOUND_WORDS = ('مؤثر', 'المؤثرات', 'اصوات', 'أصوات', 'الصوت', 'موسيقى', 'ساوند', 'sfx')


def sound_request(text):
    """'remove the sound effects' -> 'off', 'lower them' -> 'light', 'make them clearer' -> 'normal'; None if not about sound."""
    t = text or ''
    if not any(w in t for w in SOUND_WORDS): return None
    if any(w in t for w in ('الغ', 'ألغ', 'شيل', 'احذف', 'بدون', 'وقف', 'امسح', 'لا تحط')): return 'off'
    if any(w in t for w in ('ارفع', 'زيد', 'زود', 'علّ', 'اوضح', 'أوضح', 'واضح')): return 'normal'
    if any(w in t for w in ('خفف', 'اخفض', 'أخفض', 'وطي', 'نزّل', 'نزل', 'قلل', 'هادي', 'خفيف')): return 'light'
    return None


def remix(eid):
    """Rebuild only the sound (voice + effects at the episode's level) and put it on the finished picture: takes seconds."""
    s = store.settings(); m = store.meta(eid)
    checkpoints.phase('mix')
    video = store.media_find(eid, 'video')
    if not video: return render_ep(eid)
    tr = store.load(store.ep_file(eid, 'transcript.json')); plan = store.load(store.ep_file(eid, 'plan.json'))
    tmp = tempfile.mkdtemp()
    intro = store.media_find(eid, 'intro'); outro = store.media_find(eid, 'outro')
    lesson = m.get('lesson', '') if m.get('mascot_outro', s.get('mascot_outro', True)) else ''
    subscribe = s.get('subscribe_line', True) and m.get('mascot_outro', True)
    wav, i_d, s_d, o_d = R.build_audio(_audio(eid), intro, outro, os.path.join(tmp, 'mix.wav'), outro_pad=4.5 if (lesson or subscribe) and not outro else 0)
    rr = R.Renderer(plan, tr, find_style(m, s), None, lesson, s.get('brand', 'ركن هادئ'), i_d, o_d, None, s_d, subscribe)
    wav = R.add_sfx(rr, wav, tmp, (find_style(m, s) or {}).get('world'), m.get('sfx_level') or s.get('sfx_level', 'light'))
    out = os.path.join(tmp, 'v.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', video, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out], check=True)
    shutil.move(out, video)
    set_status(eid, 'rendered', rendered_at=store.now_iso(), intro_dur=round(i_d, 3))


def voice_line(eid, arg):
    """Record ONE line again (same narrator), fit it into the same moment, put it into the story's sound; the picture stays as it is."""
    a = json.loads(arg or '{}'); i = int(a.get('i', -1)); new_text = (a.get('text') or '').strip()
    s = store.settings(); m = store.meta(eid)
    tp = store.ep_file(eid, 'transcript.json'); tr = store.load(tp)
    segs = (tr or {}).get('segments') or []
    if not (0 <= i < len(segs)): raise RuntimeError('ما لقيت هذا السطر')
    checkpoints.phase('narrate')
    seg = segs[i]; text = new_text or seg['text']
    audio = _audio(eid); tmp = tempfile.mkdtemp()
    spoken = text
    if s.get('tashkeel', True):
        try: spoken = planner.diacritize(text, s)
        except Exception as e: print('diacritics skipped:', e)
    pace = m.get('pace') or s.get('tts_pace', 'normal'); rate = {'slow': '-15%', 'normal': '-5%', 'fast': '+8%'}.get(pace, '-5%')
    eleven = {'voice': s.get('eleven_voice', '').strip(), 'speed': {'slow': 0.9, 'normal': 1.0, 'fast': 1.1}.get(pace, 1.0)} \
        if s.get('narrator') != 'edge' and os.environ.get('ELEVEN_API_KEY') else None
    if tr.get('voices') == 'play' and eleven is not None:   # a radio play: the same character's voice (or the narrator's), with the same feeling
        from . import dialogue
        nvid = (s.get('eleven_voice') or '').strip() or ai.eleven_voice_auto()
        clean, _, lw = dialogue.line_audio(spoken, seg.get('speaker_id', ''), seg.get('emo', ''), tmp, 'redo', nvid, eleven.get('speed', 1.0))
        ltr = {'segments': [{'words': lw}]}
    else:
        raw = os.path.join(tmp, 'line.mp3'); ltr = ai.tts(spoken, raw, s.get('tts_voice', 'ar-SA-HamedNeural'), rate=rate, eleven=eleven)
        clean = os.path.join(tmp, 'line.wav')   # no silence at either end
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', raw, '-ac', '2', '-ar', '44100', '-af',
                        'silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse', clean], check=True)
    d_new = max(0.2, R.duration(clean)); total = R.duration(audio)
    t0, t1 = float(seg['start']), float(seg['end']); nxt = float(segs[i + 1]['start']) if i + 1 < len(segs) else total
    slot = max(0.2, t1 - t0); room = max(slot, nxt - t0 - 0.06)
    tempo = 1.0
    if d_new > room: tempo = min(1.35, d_new / room)          # too long: a little faster (and it may use the pause after the line)
    elif d_new < slot * 0.8: tempo = max(0.85, d_new / slot)   # much shorter: a little slower
    fitted_len = d_new / tempo; rep = min(room, max(slot, fitted_len))
    piece = os.path.join(tmp, 'piece.wav')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', clean, '-af', f'atempo={tempo:.4f},apad,atrim=0:{rep:.3f},afade=t=in:d=0.02,afade=t=out:st={max(0, rep - 0.03):.3f}:d=0.03', piece], check=True)
    before = os.path.join(tmp, 'a.wav'); after = os.path.join(tmp, 'c.wav'); out = os.path.join(tmp, 'audio.mp3')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', audio, '-ac', '2', '-ar', '44100', '-af', f'atrim=0:{t0:.3f}', before], check=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', audio, '-ac', '2', '-ar', '44100', '-af', f'atrim=start={t0 + rep:.3f},asetpts=PTS-STARTPTS', after], check=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', before, '-i', piece, '-i', after, '-filter_complex', '[0:a][1:a][2:a]concat=n=3:v=0:a=1[o]', '-map', '[o]', '-b:a', '192k', out], check=True)
    store.media_open()
    keep = store.media_path(eid, 'audio_before_line.mp3')
    if not os.path.exists(keep): shutil.copy(audio, keep)   # the first original stays, to undo
    shutil.copy(out, audio)
    # the captions and timings of that line
    words = [w for g in (ltr or {}).get('segments', []) for w in (g.get('words') or [])]
    lead = float(words[0]['start']) if words else 0.0
    import re as _re
    strip = (lambda x: _re.sub(r'[\u064B-\u0652\u0670]', '', x)) if not s.get('caption_tashkeel', False) else (lambda x: x)
    seg['text'] = strip(text)
    if words: seg['words'] = [{'word': strip(w['word']), 'start': round(t0 + max(0, float(w['start']) - lead) / tempo, 3), 'end': round(min(t0 + rep, t0 + max(0, float(w['end']) - lead) / tempo), 3)} for w in words]
    seg['end'] = round(t0 + min(rep, fitted_len), 3)
    store.save(tp, tr)
    m = store.meta(eid); m.setdefault('line_redo', []).append({'i': i, 'text': seg['text'][:120], 'at': store.now_iso()}); store.save_meta(eid, m)
    remix(eid)
    notify('السطر انعاد ✨', f"سطر {i + 1}: {seg['text'][:70]}", link(eid))


def edit(eid, arg):
    a = json.loads(arg or '{}'); s = store.settings()
    lvl = sound_request(a.get('request', ''))
    if lvl:   # only the sound changes: no new drawing
        m = store.meta(eid); m['sfx_level'] = lvl; store.save_meta(eid, m)
        remix(eid)
        notify('التعديل جاهز', {'off': 'شلت المؤثرات الصوتية', 'light': 'خففت المؤثرات الصوتية', 'normal': 'وضّحت المؤثرات الصوتية'}[lvl], link(eid))
        return
    tr = store.load(store.ep_file(eid, 'transcript.json'))
    m = store.meta(eid)
    style = find_style(m, s) if m.get('style') in ('toon3d', 'studio3d') else None
    plan = store.load(store.ep_file(eid, 'plan.json'))
    if not m.get('text_reviewed') and ((plan or {}).get('direction') or planner.story_mode(s, style)):
        from .director import protect_text
        tr = protect_text(tr)
    index = int(a.get('scene', -1))
    if not plan and index >= 0:
        plan = planner.make_plan(tr, s, style)
    checkpoints.phase('edit')
    film = bool((plan or {}).get('film')) and index >= 0
    if film:   # the film director re-stages only that sequence from the owner's note
        from . import filmdirector
        new = filmdirector.edit(plan, tr, index, a.get('request', ''), s)
    else:
        new = planner.edit_plan(plan or {}, tr, index, a.get('request', ''), s, style)
        if (plan or {}).get('studio'): new['studio'] = json.loads(json.dumps(plan['studio']))   # same actors and places: only the asked scene changes
    if m.get('style') == 'studio3d' and index >= 0:   # «خلّهم في المطبخ»: a studio place named in the request moves this scene there
        try:
            from . import studioep
            req = a.get('request', '')
            hit = next((p for p in studioep.place_pool().values() if p['name'] and p['name'] in req), None)
            if hit: new.setdefault('studio', {}).setdefault('places', {})[str(index)] = hit['id']
        except Exception as e: print('place from the request skipped:', e)
    store.save(store.ep_file(eid, 'plan.json'), new)
    render_ep(eid)
    notify('التعديل جاهز', f"طبّقت: {a.get('request', '')[:80]}", link(eid))


def _slot_unchanged(eid, day):
    """Recheck the relevant remote records without touching any staged work.
    The initial episode/day assignment may still be local to this job.
    """
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return True
    head = store._git('rev-parse', 'HEAD').stdout.strip()
    latest = store._git('ls-remote', '--heads', 'origin', 'refs/heads/main').stdout.split()
    if not latest:
        raise RuntimeError('تعذّر التحقق من بيانات موعد النشر')
    if head == latest[0]:
        return True
    ref = 'refs/rukn/check-' + latest[0]
    if store._git('rev-parse', '--verify', '--quiet', ref, check=False).returncode:
        with store.FETCH_LOCK:
            store._git('fetch', '--no-write-fetch-head', '--no-tags', '--depth=1', 'origin', 'refs/heads/main:' + ref)

    def read(rev, path):
        result = store._git('show', rev + ':data/' + path + '.json', check=False)
        if result.returncode:
            if store._git('ls-tree', '--name-only', rev, '--', 'data/' + path + '.json').stdout.strip():
                raise RuntimeError('تعذّر قراءة بيانات النشر')
            return {}
        return json.loads(result.stdout)

    def signature(rev):
        s, state, q = read(rev, 'settings'), read(rev, 'state'), read(rev, 'queue')
        timing = tuple(s.get(k, store.DEFAULT_SETTINGS.get(k)) for k in
                       ('timezone', 'publish_time', 'if_no_review', 'factory', 'privacy'))
        return (timing, (state.get('days') or {}).get(day), eid in (q.get('items') or []),
                read(rev, 'episodes/' + eid + '/meta'))
    return signature('HEAD') == signature(ref)


def wait_until(eid, iso):
    """Never upload before the local setting. Do not trust a stale dispatch."""
    from zoneinfo import ZoneInfo
    from .tick import EARLY
    target = datetime.datetime.fromisoformat(iso)
    if target.tzinfo is None:
        raise ValueError('وقت النشر بلا منطقة زمنية')
    waiting = False
    while True:
        s = store.settings()
        tz = ZoneInfo(s.get('timezone', 'Asia/Riyadh'))
        now = datetime.datetime.now(tz)
        day = now.date().isoformat()
        hour, minute = map(int, s.get('publish_time', '18:00').split(':')[:2])
        slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        m = store.meta(eid)
        if (slot != target or (store.state().get('days') or {}).get(day) != eid or
                m.get('deleted') or m.get('youtube_id') or m.get('status') in ('published','scheduled','check_youtube') or
                not (m.get('approved') or s.get('if_no_review') == 'auto' or s.get('factory')) or
                not _slot_unchanged(eid, day)):
            print('slot changed, superseded or no longer approved, skipping upload')
            if waiting:
                checkpoints.phase('changed', partial=True)
            return False
        remaining = (slot - datetime.datetime.now(tz)).total_seconds()
        if remaining <= 0:
            return True
        if remaining > EARLY * 60 + 2:
            print('too early for the direct upload window')
            return False
        if not waiting:
            checkpoints.phase('wait')
            waiting = True
        time.sleep(min(30, remaining))


def publish(eid, at=''):
    s = store.settings(); m = store.meta(eid)
    if m.get('status') in ('published', 'scheduled', 'check_youtube') or m.get('youtube_id'):
        print('already uploaded or needs review'); return
    if m.get('deleted'): raise RuntimeError('الحلقة محذوفة')
    # Cache the file before the deadline. No YouTube request is sent here.
    video = store.media_find(eid, 'video')
    if not video: render_ep(eid); video = store.media_find(eid, 'video'); m = store.meta(eid)
    desc = (m.get('description') or '').strip()
    if m.get('source_name') or m.get('source_url'):
        desc += f"\n\nالمصدر: {m.get('source_name', '')} {m.get('source_url', '')}".rstrip()
    if s.get('subscribe_line', True): desc += f"\n\nاشترك في {s.get('brand', 'القناة')} عشان يوصلك الجديد"
    tags = list(dict.fromkeys((m.get('tags') or []) + s.get('default_tags', [])))
    desc += '\n\n' + ' '.join('#' + t.replace(' ', '_') for t in tags[:5])
    plan = store.load(store.ep_file(eid, 'plan.json')) or {}
    title = good_title(m.get('title')) or good_title(plan.get('title')) or 'قصة اليوم'
    if '#shorts' not in title.lower() and len(title) < 88: title += ' #shorts'
    if at:
        if not wait_until(eid, at):
            return
    else:
        _check_checkout()
    checkpoints.phase('publish')
    set_status(eid, 'publishing')
    vid, priv = youtube_upload(video, title, desc, tags, s, m.get('ai_disclosure', s.get('ai_disclosure_default', False)))
    set_status(eid, 'published', youtube_id=vid, privacy=priv, published_at=store.now_iso())
    q = store.queue(); q['items'] = [i for i in q['items'] if i != eid]; store.save_queue(q)
    extra = '' if priv == 'public' else ' (انرفع خاص: حوّله لعلني من YouTube Studio)'
    notify('انرفعت الحلقة', f'{title}{extra}', f'https://youtube.com/shorts/{vid}', tags='tada')


def style(sid):
    checkpoints.phase('style')
    s = store.settings(); styles = store.styles()
    st = next((x for x in styles if x.get('id') == sid), None)
    if st is None: raise RuntimeError('الستايل غير موجود')
    inbox = os.path.join(store.DATA, 'inbox'); src = None
    for f in (os.listdir(inbox) if os.path.isdir(inbox) else []):
        if f.startswith(f'style-{sid}'): src = os.path.join(inbox, f)
    if not src: raise RuntimeError('ما لقيت فيديو الستايل')
    tmp = tempfile.mkdtemp(); frames = []
    dur = R.duration(src) or 10
    for k in range(4):
        fp = os.path.join(tmp, f'f{k}.jpg')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(dur * (k + 0.5) / 4), '-i', src, '-frames:v', '1', '-vf', 'scale=512:-2', fp])
        if os.path.exists(fp): frames.append(fp)
    res = planner.analyse_style(frames, st.get('owner_notes', ''), s)
    try: res['swatches'] = swatches(frames)
    except Exception as e: print('swatches skipped:', e)
    if frames:
        import shutil; shutil.copy(frames[1 if len(frames) > 1 else 0], store.media_path('styles', f'{sid}.jpg'))
    os.remove(src)
    st.update(res); st['status'] = 'ready'; st['name'] = st.get('owner_name') or res['name']
    store.save_styles(styles)
    tested = style_test(sid, quiet=True) if res.get('dna') else False
    notify('الستايل جاهز', f"انحفظ ستايل: {st['name']}" + ('. وفيه صورة تجربة بالمحرك السينمائي، شوفها في الستايلات.' if tested else ''))


def style_test(sid, quiet=False):
    """A showcase picture of a style with the cinematic engine (the owner's style or a demo one)."""
    from . import gen, cine as C
    if not gen.available():
        if quiet: return False
        raise RuntimeError('المحرك السينمائي يحتاج مفتاح FAL_KEY في أسرار GitHub')
    st = dict(C.CINE_STYLES[sid]) if sid in C.CINE_STYLES else next((x for x in store.styles() if x.get('id') == sid), None)
    if not st: raise RuntimeError('الستايل غير موجود')
    demo_ = sid in C.CINE_STYLES
    out = store.media_path('styles', f'{sid}.jpg' if demo_ else f'{sid}_cine.jpg')
    try:
        C.demo(store, st, out, use_ref=not demo_)   # a demo style's first picture becomes its own reference later
        if not demo_:
            styles = store.styles()
            for x in styles:
                if x.get('id') == sid: x['cine_test'] = True
            store.save_styles(styles)
        return True
    except gen.BudgetError as e:
        if quiet: print('style test skipped:', e); return False
        raise
    finally:
        gen.save_spend(store)


def cine_demo(which=''):
    """Showcase pictures for the demo cinematic styles that don't have one yet."""
    from . import cine as C
    ids = [which] if which in C.CINE_STYLES else [k for k in C.CINE_STYLES if not os.path.exists(store.media_path('styles', f'{k}.jpg')) or which == 'all']
    done = 0
    for k in ids:
        try: style_test(k); done += 1
        except Exception as e: print('demo failed:', k, e)
    notify('صور الستايلات السينمائية جاهزة', f'رسمت {done} من {len(ids)}. افتح الستايلات وشوفها.', link(), tags='art')


def swatches(frames, k=6):
    """The main colours of the video (k-means on its frames), most common first."""
    import cv2, numpy as np
    px = np.concatenate([cv2.resize(cv2.imread(f), (96, 170)).reshape(-1, 3) for f in frames]).astype(np.float32)
    _, lab, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    order = np.argsort(-np.bincount(lab.ravel(), minlength=k))
    return ['#%02X%02X%02X' % tuple(int(v) for v in cen[i][::-1]) for i in order]


# ---------------------------------------------------------------- scheduling
def next_episode():
    s = store.settings(); q = store.queue()
    days = store.state().get('days') or {}
    today = datetime.datetime.now(__import__('zoneinfo').ZoneInfo(s.get('timezone', 'Asia/Riyadh'))).date().isoformat()
    days_used = {v for d, v in days.items() if d == today}   # a drawn episode from a day that passed unpublished is used again
    cands = [i for i in q['items'] if store.meta(i).get('status') in ('ready', 'needs_review', 'rendered') and not store.meta(i).get('deleted') and not store.meta(i).get('youtube_id') and i not in days_used]
    if not cands: return None
    done = [i for i in cands if store.meta(i).get('status') == 'rendered']   # already drawn (factory mode) first
    done = [i for i in done if store.meta(i).get('approved')] + [i for i in done if not store.meta(i).get('approved')]   # the ones you approved first
    ready = [i for i in cands if store.meta(i).get('status') == 'ready']
    pool = done or ready or cands
    return random.choice(pool) if s.get('order') == 'random' else pool[0]


def new_episode(**fields):
    eid = store.new_id()
    s = store.settings()
    m = {'id': eid, 'status': 'new', 'created': store.now_iso(), 'style': s.get('default_style', 'auto'), 'mascot_outro': True}
    m.update(fields); store.save_meta(eid, m)
    return eid


CUR = ''


def prepare(day, now_pub=False):
    global CUR
    s = store.settings(); st = store.state()
    checkpoints.phase('pick')
    tz = __import__('zoneinfo').ZoneInfo(s.get('timezone', 'Asia/Riyadh'))
    if day != datetime.datetime.now(tz).date().isoformat():
        raise RuntimeError('تغيّر يوم النشر، راجع تاريخ الحلقة')
    assigned = (st.get('days') or {}).get(day)
    eid = assigned or next_episode()
    if eid:
        current = store.meta(eid)
        if current.get('youtube_id') or current.get('status') in ('published', 'scheduled', 'check_youtube'):
            print('day already served'); return
        if current.get('deleted'): raise RuntimeError('حلقة اليوم محذوفة')
    if not eid:
        q = store.queue()
        if q['ideas']:
            idea = q['ideas'].pop(0); store.save_queue(q)
            eid = new_episode(topic=idea.get('text'), title='', source_name='', generated=True,
                              **{k: idea[k] for k in ('style', 'q3d', 'length', 'pace') if idea.get(k)})
        elif s.get('auto_topics'):
            eid = new_episode(topic=s.get('auto_topic_theme'), generated=True)
        else:
            notify('القائمة فاضية', 'ما فيه مقاطع ولا أفكار لحلقة اليوم. أضف من التطبيق.', link(), tags='warning', priority='high')
            return
        q = store.queue(); q['items'].append(eid); store.save_queue(q)
        CUR = eid
        topic(eid)
    CUR = eid
    try:   # running close to (or after) the publish time: say so, so it doesn't look like nothing is happening
        tz = __import__('zoneinfo').ZoneInfo(s.get('timezone', 'Asia/Riyadh')); n = datetime.datetime.now(tz)
        hh, mm = [int(x) for x in str(s.get('publish_time', '18:00')).split(':')[:2]]
        drawn = store.meta(eid).get('status') == 'rendered' and store.media_find(eid, 'video')
        if not drawn and not now_pub and n >= n.replace(hour=hh, minute=mm, second=0) - datetime.timedelta(minutes=45) and day == n.date().isoformat():
            notify('بديت أجهز حلقة اليوم', f"وقت النشر {s.get('publish_time')} قريب، فبنشرها أول ما يخلص الرسم.", link(eid), tags='hourglass')
    except Exception as e:
        print('late notice skipped:', e)
    m = store.meta(eid); m['day'] = day; store.save_meta(eid, m)
    st.setdefault('days', {})[day] = eid; store.save_state(st)
    drew = store.meta(eid).get('status') != 'rendered' or not store.media_find(eid, 'video')
    if drew:
        render_ep(eid, replan=not os.path.exists(store.ep_file(eid, 'plan.json')))
    m = store.meta(eid)
    # finished at or after the publish time (e.g. the time was set just before): publish now instead of missing the day
    tz = __import__('zoneinfo').ZoneInfo(s.get('timezone', 'Asia/Riyadh')); now = datetime.datetime.now(tz)
    hh, mm = [int(x) for x in str(s.get('publish_time', '18:00')).split(':')[:2]]
    pub = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    allowed = m.get('approved') or s.get('if_no_review') == 'auto' or s.get('factory')
    if now_pub and m.get('status') == 'rendered':   # «انشرها الحين» from the app
        publish(eid); return
    from .tick import EARLY
    if allowed and now >= pub - datetime.timedelta(minutes=EARLY) and day == now.date().isoformat():
        late = now > pub + datetime.timedelta(minutes=2)
        publish(eid, pub.isoformat())
        if late and drew: notify('انتشرت متأخر شوي', f"الرسم خلص الساعة {now:%H:%M} بعد وقت النشر {s.get('publish_time')}، فنشرتها على طول.", link(eid), tags='clock')
        return
    msg = f"{m.get('title') or 'حلقة اليوم'} جاهزة. "
    msg += 'بتنتظر موافقتك قبل النشر.' if (s.get('if_no_review') == 'wait' and not s.get('factory')) else f"بتنتشر تلقائي الساعة {s.get('publish_time')} لو ما عدّلت."
    need = not (m.get('approved') or s.get('if_no_review') == 'auto' or s.get('factory'))
    notify('حلقة اليوم جاهزة' + (' للمراجعة' if need else ''), msg, link(eid), tags='clapper', priority='high',
           actions=[('أوافق ✓', approve_link(eid)), ('افتحها', link(eid))] if need else None)


def remind(eid):
    st = store.state(); st.setdefault('reminded', {})[store.meta(eid).get('day', '')] = True
    st['reminded'] = dict(list(st['reminded'].items())[-10:]); store.save_state(st)
    m = store.meta(eid)
    notify('الحلقة تنتظر موافقتك', f"{m.get('title') or 'حلقة اليوم'}: اضغط «أوافق» وتنتشر على طول", link(eid), tags='hourglass',
           priority='high', actions=[('أوافق ✓', approve_link(eid)), ('افتحها', link(eid))])


def alert():
    st = store.state(); st['alerted'] = datetime.datetime.now(__import__('zoneinfo').ZoneInfo(store.settings().get('timezone', 'Asia/Riyadh'))).date().isoformat(); store.save_state(st)
    s = store.settings(); q = store.queue()
    left = sum(1 for i in q['items'] if store.meta(i).get('status') in ('new', 'transcribing', 'needs_review', 'ready'))
    notify('القائمة قربت تخلص', f'باقي {left} مقاطع و{len(q["ideas"])} أفكار. أضف مقاطع جديدة.', link(), tags='warning')


def save_eleven_quota():
    """how many ElevenLabs characters are left this month (shown in the app, next to the Claude balance)"""
    if not os.environ.get('ELEVEN_API_KEY'): return
    try:
        import requests
        r = requests.get('https://api.elevenlabs.io/v1/user/subscription', headers={'xi-api-key': os.environ['ELEVEN_API_KEY']}, timeout=20)
        if not r.ok: print('eleven quota:', r.status_code, r.text[:120]); return
        sub = r.json(); used, limit = int(sub.get('character_count') or 0), int(sub.get('character_limit') or 0)
        st = store.state(); st['eleven'] = {'plan': sub.get('tier', ''), 'used': used, 'limit': limit, 'left': max(0, limit - used),
                                            'reset': sub.get('next_character_count_reset_unix'), 'at': store.now_iso()}
        store.save_state(st); print(f'ElevenLabs: {used}/{limit} characters used this month')
    except Exception as e: print('eleven quota not saved:', e)


def save_usage(eid):
    """Add this run's token use to the episode and to the monthly totals (shown in the app)."""
    if not ai.USAGE: return
    try:
        cost = ai.cost_usd(ai.USAGE)
        tin = sum(v[0] for k, v in ai.USAGE.items() if not k.startswith('groq:')); tout = sum(v[1] for k, v in ai.USAGE.items() if not k.startswith('groq:'))
        fin = sum(v[0] + v[1] for k, v in ai.USAGE.items() if k.startswith('groq:'))
        st = store.state(); u = st.setdefault('usage', {}); mon = datetime.date.today().strftime('%Y-%m')
        for key in (mon, 'total'):
            b = u.setdefault(key, {'in': 0, 'out': 0, 'free': 0, 'cost': 0.0, 'runs': 0})
            b['in'] += tin; b['out'] += tout; b['free'] += fin; b['cost'] = round(b['cost'] + cost, 6); b['runs'] += 1
        st['usage'] = {k: u[k] for k in sorted(u)[-7:]} if len(u) > 8 else u
        st['usage']['total'] = u['total']; store.save_state(st)
        if eid and os.path.exists(store.ep_file(eid, 'meta.json')):
            m = store.meta(eid); e = m.get('usage') or {'in': 0, 'out': 0, 'free': 0, 'cost': 0.0}
            e['in'] += tin; e['out'] += tout; e['free'] += fin; e['cost'] = round(e['cost'] + cost, 6); m['usage'] = e; store.save_meta(eid, m)
        print(f'tokens: Claude {tin} in / {tout} out (${cost:.4f}), free model {fin}')
    except Exception as e:
        print('usage not saved:', e)


AR = {'revoice': 'إعادة صوت الراوي', 'remix': 'تعديل الصوت', 'process': 'التفريغ', 'topic': 'كتابة القصة', 'prepare': 'تجهيز حلقة اليوم', 'render': 'الرسم', 'replan': 'إعادة الرسم',
      'edit': 'التعديل', 'publish': 'النشر', 'studio_build': 'بناء مجسم في الاستوديو', 'studio_import': 'تركيب مكتبة الاستوديو', 'studio_voice': 'صوت شخصية', 'eleven_test': 'اختبار ElevenLabs', 'studio_fetch': 'جلب صورة من النت للاستوديو', 'studio_redraw': 'رسم الاستوديو من جديد', 'arabic_voices': 'أصوات عربية للشخصيات', 'voice_line': 'إعادة صوت سطر', 'style': 'الستايل', 'style_test': 'صورة التجربة', 'cine_demo': 'صور الستايلات', 'remind': 'التذكير', 'alert': 'التنبيه'}


BUILTIN_STYLES = {
    'badia3d': {'id': 'badia3d', 'name': 'بادية 3D', 'engine': '3d', 'world': 'badia', 'sky': 'sunset', 'line': 2,
                'notes': 'Bedouin/rural Gulf world: desert, farms, palms, tents, mud houses. Show every person, animal or object mentioned. '
                         'Prefer bgs desert, house, street, market, room, palace.', 'prefer_bgs': ['desert', 'house', 'market', 'room', 'palace']},
    'city3d': {'id': 'city3d', 'name': 'مدينة واقعية', 'engine': '3d', 'world': 'city', 'sky': 'sunset', 'line': 0,
               'notes': 'Modern Gulf city: streets with cars, shops, lamps, towers; interiors are a rich majlis. Prefer bgs street, market, house, room.',
               'prefer_bgs': ['street', 'market', 'house', 'room']},
    'city3d_night': {'id': 'city3d_night', 'name': 'مدينة بالليل', 'engine': '3d', 'world': 'city', 'sky': 'night', 'line': 0,
                     'notes': 'The same modern city at night: lit windows, street lamps, neon shop signs. Prefer bgs street, market, room.',
                     'prefer_bgs': ['street', 'market', 'room']},
    'hybrid_badia': {'id': 'hybrid_badia', 'name': 'عالم 3D · بادية', 'engine': 'hybrid', 'world': 'badia', 'sky': 'sunset', 'line': 3,
                     'notes': 'Flat 2D cartoon characters with bold outlines in a 3D Bedouin and old-Arabia world: desert, tents, palms, flocks, mud towns.',
                     'prefer_bgs': ['desert', 'market', 'house', 'garden', 'room', 'palace']},
    'hybrid': {'id': 'hybrid', 'name': 'عالم 3D · مدينة', 'engine': 'hybrid', 'world': 'city', 'sky': 'sunset', 'line': 3,
               'notes': 'Flat 2D cartoon characters with bold outlines inside a rich 3D world (real grass, sea, sky, shiny gold, real shadows). '
                        'Show every person, place and object mentioned.', 'prefer_bgs': ['garden', 'market', 'desert', 'palace', 'room', 'sea', 'street']},
    'classic2d': None,
}


def main():
    checkpoints.start()
    try:
        _run()
    finally:
        checkpoints.stop(sys.exc_info()[0] is not None)


def _check_checkout():
    # A queued workflow may point at the revision from before another upload.
    # Never start a second publication from a stale checkout.
    if os.environ.get('GITHUB_ACTIONS') != 'true': return
    head = store._git('rev-parse', 'HEAD').stdout.strip()
    latest = store._git('ls-remote', '--heads', 'origin', 'refs/heads/main').stdout.split()
    if latest and latest[0] == head: return
    if latest:
        # A README change or a new upload in the inbox does not affect this decision.
        ref = 'refs/rukn/verify-main'
        with store.FETCH_LOCK:
            store._git('fetch', '--no-write-fetch-head', '--no-tags', '--depth=1', 'origin', 'refs/heads/main:' + ref)
        paths = ['data/settings.json', 'data/state.json', 'data/episodes', 'data/queue.json']
        if not store._git('diff', '--name-only', 'HEAD', ref, '--', *paths).stdout.strip(): return
    raise RuntimeError('تغيّرت بيانات ركن أثناء الانتظار. تحقّق من آخر عملية قبل إعادة المحاولة.')


def _run():
    action = sys.argv[1]; eid = sys.argv[2] if len(sys.argv) > 2 else ''; arg = sys.argv[3] if len(sys.argv) > 3 else ''
    # Re-evaluate after queueing on the current main branch. A manual upload,
    # a time change or a revoked approval may have superseded the first check.
    if action == 'check' or os.environ.get('RUKN_CLOCK') == 'true':
        from .tick import decide
        action, eid, arg = decide()
        if not action:
            print('nothing due')
            return
    if action in ('prepare', 'publish'):
        try:
            _check_checkout()
        except Exception:
            notify('توقّف النشر احتياطًا', 'تعذّر تأكيد آخر نسخة من بيانات الحلقة. راجع العمليات قبل المحاولة مجددًا.', link(), tags='warning')
            raise
    try:
        cur = store.meta(eid) if eid and action in ('process', 'topic') else {}
        if action == 'topic' and cur.get('story') and cur.get('status') not in ('failed', 'new', 'writing'):
            print('story already written, skipping duplicate request'); return
        if action == 'process' and os.path.exists(store.ep_file(eid, 'transcript.json')) and cur.get('status') not in ('failed', 'new', 'transcribing'):
            print('already transcribed, skipping duplicate request'); return
        if action == 'process': process(eid)
        elif action == 'topic': topic(eid); render_ep(eid, replan=True)
        elif action == 'prepare':
            date = datetime.datetime.now(__import__('zoneinfo').ZoneInfo(store.settings().get('timezone', 'Asia/Riyadh'))).date()
            prepare(eid or date.isoformat(), now_pub=(arg == 'now'))
        elif action == 'render': render_ep(eid); notify('المعاينة جاهزة', store.meta(eid).get('title', ''), link(eid))
        elif action == 'replan': render_ep(eid, replan=True, hint=arg); notify('رسمت الحلقة من جديد', store.meta(eid).get('title', ''), link(eid))
        elif action == 'edit': edit(eid, arg)
        elif action == 'revoice': revoice(eid); notify('سجّلت الصوت من جديد', store.meta(eid).get('title', ''), link(eid))
        elif action == 'remix': remix(eid); notify('الصوت جاهز', 'عدّلت صوت الحلقة بدون ما أعيد الرسم', link(eid))
        elif action == 'publish': publish(eid, arg if str(arg)[:2] == '20' else '')
        elif action == 'style': style(eid)
        elif action == 'style_test': style_test(eid); notify('صورة التجربة جاهزة', 'افتح الستايلات وشوفها', link(), tags='art')
        elif action == 'cine_demo': cine_demo(eid)
        elif action == 'remind': remind(eid)
        elif action == 'alert': alert()
        elif action == 'eleven_test':
            from . import eleventest
            eleventest.run()
        elif action == 'studio_build':
            from . import studio
            studio.build_queued() if (arg == 'queued' or not eid) else studio.build(eid, pro=True if arg == 'pro' else (False if arg == 'quick' else None))
        elif action == 'studio_import':
            from . import studio
            studio.import_pack(arg or 'data/library/starter.json')
        elif action == 'studio_voice':
            from . import studio
            studio.voices_all() if not eid else studio.make_voice(eid, arg or 0)
        elif action == 'studio_fetch':
            from . import studio
            studio.fetch(eid)
        elif action == 'voice_line': voice_line(eid, arg)
        elif action == 'arabic_voices':   # native Saudi / Gulf voices from the ElevenLabs library for the whole cast
            from . import voicecast
            voicecast.narrator_only() if arg == 'narrator' else voicecast.run(int(arg) if str(arg or '').isdigit() else None)
        elif action == 'studio_redraw':
            from . import studio
            studio.redraw(arg.split(',') if arg else None)
        else: raise SystemExit('unknown action ' + action)
    except Exception as e:
        traceback.print_exc()
        target = CUR if action == 'prepare' else eid
        if action in ('publish','prepare') and target and store.meta(target).get('status') == 'publishing':
            # Never retry an uncertain YouTube upload as a render.
            set_status(target, 'check_youtube', error='تعذّر تأكيد الرفع. راجع YouTube Studio قبل أي محاولة جديدة.')
            target = None
        if target and not store.meta(target).get('youtube_id') and action not in ('style', 'alert', 'style_test', 'cine_demo', 'studio_build', 'studio_fetch', 'studio_import', 'studio_voice', 'eleven_test', 'studio_redraw', 'arabic_voices'):
            try:
                m = store.meta(target); set_status(target, 'failed', error=str(e)[:300], failed_action='topic' if action == 'prepare' and m.get('generated') and not m.get('story') else ('render' if action == 'prepare' else action), retries=m.get('retries', 0) + (action == 'publish'))
            except Exception: pass
        notify('صار خطأ', f'{AR.get(action, action)}: {str(e)[:200]}', link(target) if target else None, tags='x', priority='high')
        raise SystemExit(1)
    finally:
        if sys.exc_info()[0] is None:
            checkpoints.phase('save')
        save_usage(CUR if action == 'prepare' else eid)
        if action not in ('tick', 'check', 'remind', 'alert'): save_eleven_quota()
        if os.path.isdir(store.MEDIA):
            store.media_commit()



BUILTIN_STYLES.update({   # flat bean-head cards in an inked, painted 3D world (free: rendered on GitHub by three.js)
    'toon3d': {'id': 'toon3d', 'name': 'كرتون 3D حكايات', 'engine': 'toon3d', 'line': 2,
               'notes': 'Flat 2D bean-head cartoon characters (thick plum outlines, deadpan faces that react strongly) acting inside a colourful, '
                        'inked 3D storybook world with gliding cameras and depth of field. Use many places, close-ups for reactions and punchlines, '
                        'wide shots to set each place, and show every animal and object mentioned.',
               'prefer_bgs': ['desert', 'market', 'street', 'house', 'room', 'palace', 'sea', 'garden']},
})
BUILTIN_STYLES.update({   # the studio's own 3D characters acting the story like a film (free: rendered on GitHub by three.js)
    'studio3d': {'id': 'studio3d', 'name': 'استوديو 3D (شخصياتي)', 'engine': 'studio3d', 'line': 2,
                 'notes': 'A cinematic 3D cartoon acted by our studio characters. Direct it like a real drama, never just people talking: every line carries a clear '
                          'emotion and the faces and bodies show it at the exact moment the words say it. Shouting and quarrels: expr "angry" with arms "angry" or '
                          '"point", a "shake" effect on the loudest line, an "exclaim" bubble, close-ups. Love and tenderness: expr "love", arms "hold", a "hearts" '
                          'bubble, slow two-shots. Fear: expr "scared", arms "surrender" or "cheeks", "sweat" bubble. Sadness and crying: expr "sad" or "hurt" with '
                          'extras ["tear"]. Joy: "happy" or "sparkle" with arms "raise". Calm, wise moments stay calm (expr "normal", arms "hold" or "think", wide or two '
                          'shots). Use "changes" to switch emotions mid-scene when the mood turns, and cut to a close-up on every emotional peak and punchline. '
                          'Keep each character the same person in every scene, give each a personality that shows in how they act, and use many places.',
                 'prefer_bgs': ['house', 'room', 'street', 'market', 'desert', 'garden', 'palace', 'sea']},
})
BUILTIN_STYLES.update({   # AI-painted worlds, our own animated characters on top
    'ai3d': {'id': 'ai3d', 'name': 'عالم AI ثلاثي الأبعاد', 'engine': 'aiworld', 'look': '3d', 'line': 2, 'sky': 'sunset',
             'notes': 'Flat 2D cartoon characters with clear outlines acting inside rich 3D animated-film worlds painted by AI. Use many different places.',
             'prefer_bgs': ['desert', 'market', 'house', 'street', 'garden', 'room', 'palace', 'sea']},
    'ai2d': {'id': 'ai2d', 'name': 'رسم يدوي AI', 'engine': 'aiworld', 'look': '2d', 'line': 2, 'sky': 'sunset',
             'notes': 'Flat 2D cartoon characters inside hand-painted 2D animation backgrounds painted by AI. Use many different places.',
             'prefer_bgs': ['desert', 'market', 'house', 'street', 'garden', 'room', 'palace', 'sea']},
})

try:   # the cinematic demo styles are built-in too
    from .cine import CINE_STYLES as _CS
    BUILTIN_STYLES.update({k: dict(v) for k, v in _CS.items()})
except Exception as _e:
    print('cinematic styles not loaded:', _e)


if __name__ == '__main__':
    main()

