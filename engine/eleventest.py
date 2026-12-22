"""اختبار ElevenLabs: نفس الطريق اللي تمشي فيه الحلقة بالضبط، بجملة قصيرة، والنتيجة تنحفظ في data/eleven_test.json.

python -m engine.main eleven_test

Steps (each one is checked and explained in Arabic):
  1. the key is in the GitHub secrets and reaches the job
  2. the account: plan, characters used / left this month
  3. the voices on the account
  4. the narrator voice the episodes will use (the one in the settings, or the automatic pick)
  5. a short Arabic sentence through the same call the episodes use (with word timings for the subtitles)
  6. the voice of one studio character (if the studio has characters)
"""
import json, os, shutil, subprocess, time
import requests

from . import store, ai
from .publish import notify

OUT = store._p('eleven_test.json')
SAMPLE = store._p('eleven_test.mp3')
API = 'https://api.elevenlabs.io/v1'
LINE = 'هلا والله! هذا اختبار صوت ركن هادئ. إذا تسمعني زين، الحلقة بتطلع بهالصوت.'


def _dur(path):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True, timeout=30).stdout
        return round(float(out.strip()), 2)
    except Exception:
        return 0.0


def _why(r):
    """ElevenLabs' own reason for a refusal, in one line"""
    try:
        d = r.json().get('detail')
    except Exception:
        d = r.text[:200]
    if isinstance(d, dict):
        st, msg = d.get('status') or d.get('code') or '', d.get('message') or ''
    elif isinstance(d, list):
        st, msg = '', '; '.join(str(x.get('msg', x)) for x in d)[:200]
    else:
        st, msg = '', str(d or '')[:200]
    ar = {'invalid_api_key': 'المفتاح غلط أو انمسح', 'missing_permissions': 'المفتاح ناقصه صلاحيات (فعّل كل الصلاحيات للمفتاح من elevenlabs.io)',
          'detected_unusual_activity': 'ElevenLabs قفل الحساب المجاني لأنه شاف استخدام من سيرفرات (GitHub). يحتاج باقة مدفوعة أو مفتاح من حساب مدفوع',
          'quota_exceeded': 'الرصيد خلص', 'voice_not_found': 'الصوت مو موجود', 'paid_plan_required': 'يحتاج باقة مدفوعة',
          'payment_required': 'يحتاج دفع', 'free_users_not_allowed': 'هذا مو متاح للحساب المجاني'}.get(st, '')
    return f"{ar + ' · ' if ar else ''}رد ElevenLabs: {r.status_code} {st} {msg}".strip()


def run():
    steps = []; res = {'time': store.now_iso(), 'ok': False, 'steps': steps}
    def step(name, ok, detail):
        steps.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:300]}); print(('OK  ' if ok else 'BAD ') + name + ': ' + str(detail)[:300], flush=True)
        return ok
    def finish(summary):
        res['summary'] = summary
        store.save(OUT, res)
        notify('اختبار ElevenLabs ' + ('نجح ✅' if res['ok'] else 'فيه مشكلة ⚠️'), summary, None, tags='microphone')
        return res

    raw = os.environ.get('ELEVEN_API_KEY', ''); key = raw.strip()
    shape = f"يبدأ بـ {key[:3]}… وطوله {len(key)} حرف" + (' · فيه مسافة أو سطر زايد قبله أو بعده (لازم ينمسح)' if raw != key else '') if key else ''
    if not step('المفتاح', bool(key), ('موجود في أسرار GitHub ويوصل للمحرك · ' + shape) if key else 'ما وصل للمحرك. حطه في GitHub ← Settings ← Secrets باسم ELEVEN_API_KEY بالضبط'):
        return finish('المفتاح مو موجود في أسرار GitHub')
    H = {'xi-api-key': key}

    # 2. the account and how much is left
    try:
        r = requests.get(f'{API}/user/subscription', headers=H, timeout=60)
        if r.status_code >= 400:
            step('الحساب', False, _why(r) + ' (نكمل باقي الاختبار)')
        else:
            sub = r.json()
            used, limit = int(sub.get('character_count') or 0), int(sub.get('character_limit') or 0)
            res['quota'] = {'plan': sub.get('tier', ''), 'used': used, 'limit': limit, 'left': max(0, limit - used), 'reset': sub.get('next_character_count_reset_unix')}
            left = max(0, limit - used)
            step('الحساب', left > 300, f"الباقة: {sub.get('tier', '')} · مستخدم {used:,} من {limit:,} حرف · الباقي {left:,}" + ('' if left > 300 else ' ← الرصيد قرب يخلص'))
            if left < 120: return finish('رصيد ElevenLabs خلص هذا الشهر')
    except Exception as e:
        step('الحساب', False, f'ما قدرت أوصل ElevenLabs: {e} (نكمل)')

    # 3. voices on the account
    try:
        r = requests.get(f'{API}/voices', headers=H, timeout=60)
        if r.status_code >= 400:
            step('الأصوات', False, _why(r)); return finish(_why(r)[:150])
        vs = r.json().get('voices') or []
        res['voices'] = [{'name': v.get('name', ''), 'id': v.get('voice_id', ''), 'category': v.get('category', ''), 'labels': v.get('labels') or {}} for v in vs][:60]
        step('الأصوات', bool(vs), f"{len(vs)} صوت في حسابك: " + '، '.join((v.get('name') or '').split()[0] for v in vs[:12]))
        if not vs: return finish('ما فيه أصوات في حساب ElevenLabs')
    except Exception as e:
        step('الأصوات', False, str(e)); return finish('ما قدرت أقرأ الأصوات')

    # 4. the narrator voice the episodes use
    s = store.settings()
    chosen = (s.get('eleven_voice') or '').strip()
    if s.get('narrator') == 'edge':
        step('الراوي في الإعدادات', False, 'مختار الصوت المجاني (مايكروسوفت). الحلقات ما بتستخدم ElevenLabs إلا إذا غيرته من الإعدادات')
    ids = {v.get('voice_id'): v for v in vs}
    if chosen and chosen not in ids:
        step('الصوت المختار في الإعدادات', False, f'الصوت المختار ({chosen}) مو في حسابك، الحلقة بتختار صوت ثاني لحالها. الأحسن تمسحه أو تختار من الأصوات اللي فوق')
        chosen = ''
    vid = chosen or ai.eleven_voice_auto()
    vname = (ids.get(vid) or {}).get('name', vid)
    step('صوت الراوي', True, f"{vname} ({'من الإعدادات' if chosen else 'اختيار تلقائي'})")
    res['voice'] = {'id': vid, 'name': vname}

    # 5. the same call the episodes make
    tmp = os.path.join('/tmp', f'eleven-{int(time.time())}.mp3')
    try:
        t0 = time.time(); bounds = ai.tts_eleven(LINE, tmp, vid, 1.0)
        d = _dur(tmp); words = len(bounds or [])
        good = d > 1.5 and words >= 5
        step('تسجيل جملة تجريبية', good, f'طلع صوت مدته {d} ثانية في {round(time.time() - t0, 1)} ثانية، و{words} كلمة بتوقيتها للترجمة' + ('' if good else ' ← الصوت قصير أو بدون توقيت'))
        if good:
            shutil.copy(tmp, SAMPLE); res['sample'] = 'data/eleven_test.mp3'
    except Exception as e:
        step('تسجيل جملة تجريبية', False, str(e))
        pre = next((v for v in vs if v.get('category') == 'premade' and v.get('voice_id') != vid), None)
        if pre:
            try:
                ai.tts_eleven('اختبار.', tmp, pre['voice_id'], 1.0)
                step('تجربة بصوت جاهز من ElevenLabs', True, f"صوت {pre.get('name', '')} اشتغل، يعني المشكلة في الصوت {vname} بس، مو في الحساب")
                res['voice_hint'] = pre.get('voice_id')
            except Exception as e2:
                step('تجربة بصوت جاهز من ElevenLabs', False, f"حتى صوت {pre.get('name', '')} ما اشتغل، يعني المشكلة في الحساب أو المفتاح: {e2}")
        res['ok'] = False
        return finish('ElevenLabs رفض التسجيل: ' + str(e)[:120])

    # 6. a studio character voice (the studio picks voices by personality)
    try:
        from . import studio
        chars = [x for x in studio.lib().get('items', []) if x.get('kind') == 'char' and x.get('status') == 'ready']
        if chars:
            x = next((c for c in chars if c.get('voice')), chars[0])
            t = studio._traits(x, {})
            best = studio._rank_voices(t, vs)[0]
            step('صوت شخصية من الاستوديو', True, f"«{x.get('name', '')}» ياخذ صوت {best.get('name', '')} (بدون تسجيل، عشان ما نصرف رصيد)")
    except Exception as e:
        step('صوت شخصية من الاستوديو', True, f'تخطيته: {e}')

    res['ok'] = all(st['ok'] for st in steps if st['name'] in ('المفتاح', 'الأصوات', 'صوت الراوي', 'تسجيل جملة تجريبية'))
    return finish('كل شي تمام، الحلقة بتطلع بصوت ' + vname if res['ok'] else 'فيه خطوة فشلت، افتح النتيجة تشوف السبب')
