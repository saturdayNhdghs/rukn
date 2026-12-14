"""Command line: python -m engine.main <action> [id] [arg]

actions: process, topic, prepare, render, replan, edit, publish, style, remind, alert
"""
import shutil, json, os, random, subprocess, sys, tempfile, traceback, datetime

from . import store
from . import ai, planner, render as R
from .publish import youtube_upload, notify

APP_URL = os.environ.get('APP_URL', '')


def link(eid=None):
    return APP_URL + (f'#ep={eid}' if eid and APP_URL else '')


def good_title(t):
    t = (t or '').replace('#shorts', '').strip()
    return t if sum(ch.isalpha() for ch in t) >= 4 else ''


def set_status(eid, status, **kw):
    m = store.meta(eid); m['status'] = status; m.update(kw); store.save_meta(eid, m); return m


def find_style(m, s):
    styles = [x for x in store.styles() if x.get('status') == 'ready']
    sid = m.get('style')
    if sid and sid != 'auto':
        for st in styles:
            if st.get('id') == sid: return st
    if s.get('mix_styles') and styles:
        return random.choice(styles + [None])
    return None


# ---------------------------------------------------------------- actions
def process(eid):
    """Uploaded audio -> media branch -> transcript."""
    s = store.settings(); m = store.meta(eid)
    audio = store.inbox_take(eid, 'audio') or store.media_find(eid, 'audio')
    if not audio: raise RuntimeError('ما لقيت ملف الصوت لهذي الحلقة')
    set_status(eid, 'transcribing')
    ctx = ' '.join(x for x in (m.get('title', ''), m.get('source_name', ''), m.get('hint', '')) if x)
    tr = ai.transcribe(audio, prompt=ctx)
    tr = planner.fix_transcript(tr, s, ctx)
    store.save(store.ep_file(eid, 'transcript.json'), tr)
    flagged = sum(1 for x in tr['segments'] if x.get('flag'))
    st = 'needs_review' if s.get('review_text', True) else 'ready'
    set_status(eid, st, duration=tr['segments'][-1]['end'] if tr['segments'] else 0, flagged=flagged)
    if st == 'needs_review':
        notify('النص جاهز للمراجعة', f"{m.get('title') or 'مقطع جديد'}: {len(tr['segments'])} سطر، منها {flagged} تحتاج نظرة", link(eid))


def topic(eid):
    """Episode from a text idea: the model writes the story, edge-tts reads it."""
    s = store.settings(); m = store.meta(eid)
    set_status(eid, 'writing')
    st = planner.write_story(m.get('topic') or s.get('auto_topic_theme') or 'قصة قصيرة طريفة فيها عبرة', s)
    if not isinstance(st, dict) or len(str(st.get('story', ''))) < 40:
        raise RuntimeError('النموذج ما كتب قصة صالحة، جرّب مرة ثانية')
    mp3 = store.media_path(eid, 'audio.mp3')
    tr = ai.tts(st['story'], mp3, s.get('tts_voice', 'ar-SA-HamedNeural'))
    store.save(store.ep_file(eid, 'transcript.json'), tr)
    m = store.meta(eid)
    m.update({'title': m.get('title') or st.get('title', ''), 'lesson': m.get('lesson') or st.get('lesson', ''), 'story': st['story'],
              'status': 'needs_review' if s.get('review_text', True) else 'ready', 'generated': True})
    store.save_meta(eid, m)


def _audio(eid):
    a = store.media_find(eid, 'audio')
    if not a: raise RuntimeError('ملف الصوت مفقود')
    return a


def render_ep(eid, replan=False, hint=''):
    s = store.settings(); m = store.meta(eid)
    tr = store.load(store.ep_file(eid, 'transcript.json'))
    if not tr or not tr.get('segments'): raise RuntimeError('ما فيه نص لهذي الحلقة')
    style = find_style(m, s)
    plan_path = store.ep_file(eid, 'plan.json')
    plan = store.load(plan_path)
    set_status(eid, 'rendering')
    if replan or not plan:
        plan = planner.make_plan(tr, s, style, hint)
        store.save(plan_path, plan)
        m = store.meta(eid)
        for k in ('title', 'description', 'lesson'):
            if plan.get(k) and not (good_title(m.get(k)) if k == 'title' else m.get(k)): m[k] = plan[k]
        if not m.get('tags'): m['tags'] = plan.get('tags', [])
        if style: m['style_used'] = style.get('id')
        store.save_meta(eid, m)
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
    if use3d: from . import render3d as R3
    if use3d: style = {**(style or {}), 'q3d': s.get('quality_3d', 'high')}
    total = (R3 if use3d else R).render(plan, tr, _audio(eid), out, style=style, mascot=s.get('mascot'),
                     lesson=m.get('lesson', '') if m.get('mascot_outro', s.get('mascot_outro', True)) else '',
                     brand=s.get('brand', 'ركن هادئ'), intro_audio=intro, outro_audio=outro,
                     subscribe=s.get('subscribe_line', True) and m.get('mascot_outro', True))
    import cv2  # thumbnail for the app
    cap = cv2.VideoCapture(out); cap.set(cv2.CAP_PROP_POS_MSEC, min(total * 400, 20000)); ok, fr = cap.read()
    if ok: cv2.imwrite(store.media_path(eid, 'thumb.jpg'), cv2.resize(fr, (270, 480)), [cv2.IMWRITE_JPEG_QUALITY, 80])
    set_status(eid, 'rendered', video_duration=round(total, 1), rendered_at=store.now_iso(), approved=m.get('approved', False))
    return plan


def edit(eid, arg):
    a = json.loads(arg or '{}'); s = store.settings()
    tr = store.load(store.ep_file(eid, 'transcript.json'))
    plan = store.load(store.ep_file(eid, 'plan.json')) or planner.make_plan(tr, s)
    new = planner.edit_plan(plan, tr, int(a.get('scene', -1)), a.get('request', ''), s)
    store.save(store.ep_file(eid, 'plan.json'), new)
    render_ep(eid)
    notify('التعديل جاهز', f"طبّقت: {a.get('request', '')[:80]}", link(eid))


def publish(eid):
    s = store.settings(); m = store.meta(eid)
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
    set_status(eid, 'publishing')
    vid, priv = youtube_upload(video, title, desc, tags, s, m.get('ai_disclosure', s.get('ai_disclosure_default', False)))
    set_status(eid, 'published', youtube_id=vid, privacy=priv, published_at=store.now_iso())
    q = store.queue(); q['items'] = [i for i in q['items'] if i != eid]; store.save_queue(q)
    extra = '' if priv == 'public' else ' (انرفع خاص: حوّله لعلني من YouTube Studio)'
    notify('انرفعت الحلقة', f'{title}{extra}', f'https://youtube.com/shorts/{vid}', tags='tada')


def style(sid):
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
    if frames:
        import shutil; shutil.copy(frames[1 if len(frames) > 1 else 0], store.media_path('styles', f'{sid}.jpg'))
    os.remove(src)
    st.update(res); st['status'] = 'ready'; st['name'] = st.get('owner_name') or res['name']
    store.save_styles(styles)
    notify('الستايل جاهز', f"انحفظ ستايل: {st['name']}")


# ---------------------------------------------------------------- scheduling
def next_episode():
    s = store.settings(); q = store.queue()
    cands = [i for i in q['items'] if store.meta(i).get('status') in ('ready', 'needs_review')]
    if not cands: return None
    ready = [i for i in cands if store.meta(i).get('status') == 'ready']
    pool = ready or cands
    return random.choice(pool) if s.get('order') == 'random' else pool[0]


def new_episode(**fields):
    eid = store.new_id()
    m = {'id': eid, 'status': 'new', 'created': store.now_iso(), 'style': 'auto', 'mascot_outro': True}
    m.update(fields); store.save_meta(eid, m)
    return eid


CUR = ''


def prepare(day):
    global CUR
    s = store.settings(); st = store.state()
    eid = next_episode()
    if not eid:
        q = store.queue()
        if q['ideas']:
            idea = q['ideas'].pop(0); store.save_queue(q)
            eid = new_episode(topic=idea.get('text'), title='', source_name='', generated=True)
        elif s.get('auto_topics'):
            eid = new_episode(topic=s.get('auto_topic_theme'), generated=True)
        else:
            notify('القائمة فاضية', 'ما فيه مقاطع ولا أفكار لحلقة اليوم. أضف من التطبيق.', link(), tags='warning', priority='high')
            return
        q = store.queue(); q['items'].append(eid); store.save_queue(q)
        CUR = eid
        topic(eid)
    CUR = eid
    m = store.meta(eid); m['day'] = day; store.save_meta(eid, m)
    st.setdefault('days', {})[day] = eid; store.save_state(st)
    render_ep(eid, replan=not os.path.exists(store.ep_file(eid, 'plan.json')))
    m = store.meta(eid)
    msg = f"{m.get('title') or 'حلقة اليوم'} جاهزة. "
    msg += 'بتنتظر موافقتك قبل النشر.' if s.get('if_no_review') == 'wait' else f"بتنتشر تلقائي الساعة {s.get('publish_time')} لو ما عدّلت."
    notify('حلقة اليوم جاهزة للمراجعة', msg, link(eid), tags='clapper', priority='high')


def remind(eid):
    st = store.state(); st.setdefault('reminded', {})[store.meta(eid).get('day', '')] = True
    st['reminded'] = dict(list(st['reminded'].items())[-10:]); store.save_state(st)
    m = store.meta(eid)
    notify('الحلقة تنتظر موافقتك', f"{m.get('title') or 'حلقة اليوم'}: افتح التطبيق ووافق عشان تنتشر", link(eid), tags='hourglass')


def alert():
    st = store.state(); st['alerted'] = datetime.datetime.now(__import__('zoneinfo').ZoneInfo(store.settings().get('timezone', 'Asia/Riyadh'))).date().isoformat(); store.save_state(st)
    s = store.settings(); q = store.queue()
    left = sum(1 for i in q['items'] if store.meta(i).get('status') in ('new', 'transcribing', 'needs_review', 'ready'))
    notify('القائمة قربت تخلص', f'باقي {left} مقاطع و{len(q["ideas"])} أفكار. أضف مقاطع جديدة.', link(), tags='warning')


AR = {'process': 'التفريغ', 'topic': 'كتابة القصة', 'prepare': 'تجهيز حلقة اليوم', 'render': 'الرسم', 'replan': 'إعادة الرسم',
      'edit': 'التعديل', 'publish': 'النشر', 'style': 'الستايل', 'remind': 'التذكير', 'alert': 'التنبيه'}


BUILTIN_STYLES = [{'id': 'badia3d', 'name': 'بادية ثلاثي الأبعاد', 'status': 'ready', 'engine': '3d', 'builtin': True, 'sky': 'sunset',
                   'notes': 'Bedouin/rural Gulf world in 3D: desert, farms, palms, tents, mud houses. Men in white thobe with white ghutra or red shmagh, '
                            'women in black abaya. Show every person, animal or object mentioned. Prefer close-ups on whoever speaks, cut every 2-3 s. '
                            'Prefer bgs desert, house, street, market, room, palace.',
                   'palette': {}, 'pace': 1.0, 'caption_size': 70, 'prefer_bgs': ['desert', 'house', 'street', 'market', 'room', 'palace']}]


def ensure_builtin_styles():
    """Add the ready-made styles once (if the owner deletes one later, it stays deleted)."""
    try:
        state = store.state(); done = set(state.get('builtin_styles', []))
        st = store.styles(); have = {x.get('id') for x in st}
        add = [b for b in BUILTIN_STYLES if b['id'] not in have and b['id'] not in done]
        if not add: return
        store.save_styles(st + add)
        for b in add:
            src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', b['id'] + '.jpg')
            if os.path.exists(src): shutil.copy(src, store.media_path('styles', b['id'] + '.jpg'))
        state['builtin_styles'] = sorted(done | {b['id'] for b in add}); store.save_state(state)
    except Exception as e:
        print('builtin styles skipped:', e)


def main():
    ensure_builtin_styles()
    action = sys.argv[1]; eid = sys.argv[2] if len(sys.argv) > 2 else ''; arg = sys.argv[3] if len(sys.argv) > 3 else ''
    try:
        if action == 'process': process(eid)
        elif action == 'topic': topic(eid); render_ep(eid, replan=True)
        elif action == 'prepare': prepare(eid or datetime.date.today().isoformat())
        elif action == 'render': render_ep(eid); notify('المعاينة جاهزة', store.meta(eid).get('title', ''), link(eid))
        elif action == 'replan': render_ep(eid, replan=True, hint=arg); notify('رسمت الحلقة من جديد', store.meta(eid).get('title', ''), link(eid))
        elif action == 'edit': edit(eid, arg)
        elif action == 'publish': publish(eid)
        elif action == 'style': style(eid)
        elif action == 'remind': remind(eid)
        elif action == 'alert': alert()
        else: raise SystemExit('unknown action ' + action)
    except Exception as e:
        traceback.print_exc()
        target = CUR if action == 'prepare' else eid
        if target and action not in ('style', 'alert'):
            try:
                m = store.meta(target); set_status(target, 'failed', error=str(e)[:300], failed_action='topic' if action == 'prepare' and m.get('generated') and not m.get('story') else ('render' if action == 'prepare' else action), retries=m.get('retries', 0) + (action == 'publish'))
            except Exception: pass
        notify('صار خطأ', f'{AR.get(action, action)}: {str(e)[:200]}', link(target) if target else None, tags='x', priority='high')
        raise SystemExit(1)
    finally:
        if os.path.isdir(store.MEDIA):
            store.media_commit()


if __name__ == '__main__':
    main()
