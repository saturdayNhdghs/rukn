"""Arabic voices for the studio cast.

ElevenLabs reads Arabic with the accent of the voice it is given: the account's own voices are mostly English (Liam, Charlie, Daniel...),
so the dialect came out broken. Here we take native Saudi / Gulf voices from the ElevenLabs Voice Library, add the best ones to the
account (as many as its free voice slots allow), and give every character one that fits its gender, age and personality,
spreading them so the main characters do not share a voice. A sample line is recorded for each character (heard in the studio)."""
import math, os, re, shutil, tempfile

import requests

from . import store, studio, ai

API = 'https://api.elevenlabs.io/v1'
ARABIC_ACCENT = ('saudi', 'gulf', 'khalee', 'khali', 'emirat', 'kuwait', 'qatar', 'bahrain', 'oman', 'najd', 'hijaz', 'arab', 'standard', 'msa', 'fusha',
                 'egypt', 'levant', 'jordan', 'syria', 'leban', 'palestin', 'iraq', 'morocc', 'alger', 'tunis', 'sudan', 'yemen', 'libya')
GULF = ('saudi', 'gulf', 'khaleeji', 'khaliji', 'emirati', 'kuwaiti', 'qatari', 'bahraini', 'omani', 'najdi', 'hijazi', 'jeddah', 'jeddawi', 'riyadh',
        'سعود', 'خليج', 'نجد', 'كويت', 'إمارات', 'امارات', 'قطر', 'بحرين', 'عمان', 'جدة', 'جداوي', 'الرياض')
NOT_GULF = ('egypt', 'masri', 'levant', 'syria', 'leban', 'jordan', 'palestin', 'iraq', 'morocc', 'maghreb', 'algeri', 'tunis', 'sudan',
            'مصر', 'شام', 'سوري', 'لبنان', 'أردن', 'فلسطين', 'عراق', 'مغرب', 'جزائر', 'تونس', 'سودان')


def _h(): return {'xi-api-key': os.environ['ELEVEN_API_KEY']}


def _text(v):
    vl = ' '.join(f"{x.get('accent', '')} {x.get('locale', '')}" for x in (v.get('verified_languages') or []) if isinstance(x, dict))
    return ' '.join(str(v.get(k) or '') for k in ('name', 'accent', 'description', 'descriptive', 'use_case', 'locale')).lower() + ' ' + vl.lower()


def library(pages=3):
    """Arabic voices from the public Voice Library (most used first), Gulf / Saudi ones marked"""
    seen, out = set(), []
    for q in ({'language': 'ar'}, {'language': 'ar', 'search': 'saudi'}, {'language': 'ar', 'search': 'gulf'}, {'language': 'ar', 'search': 'khaleeji'},
              {'language': 'ar', 'search': 'old'}, {'language': 'ar', 'search': 'child'}):
        for page in range(pages):
            try:
                r = requests.get(f'{API}/shared-voices', headers=_h(), timeout=60, params={**q, 'page_size': 100, 'page': page, 'sort': 'usage_character_count_1y'})
            except Exception as e: print('voice library failed:', e); break
            if not r.ok: print('voice library', r.status_code, r.text[:200]); break
            js = r.json()
            for v in js.get('voices') or []:
                if not v.get('voice_id') or v['voice_id'] in seen or not v.get('public_owner_id'): continue
                if v.get('rate') not in (None, 0, 1, 1.0): continue   # custom-priced voices cost extra: never
                seen.add(v['voice_id']); t = _text(v)
                acc = str(v.get('accent') or '').lower()
                v['_gulf'] = any(w in t for w in GULF) and not any(w in t for w in NOT_GULF)
                v['_other'] = any(w in t for w in NOT_GULF)
                if not any(w in acc for w in ARABIC_ACCENT): continue   # an Arabic accent only (a Hindi or English voice that "supports" Arabic still sounds foreign)
                v['_gulf'] = v['_gulf'] or any(w in acc for w in GULF)
                v['_msa'] = any(w in acc for w in ('standard', 'msa', 'fusha', 'arabic')) and not v['_other']
                out.append(v)
            if not js.get('has_more'): break
    print(f'voice library: {len(out)} Arabic voices, {sum(1 for v in out if v["_gulf"])} Gulf/Saudi', flush=True)
    return out


def free_slots():
    try:
        r = requests.get(f'{API}/user/subscription', headers=_h(), timeout=30); s = r.json()
        return max(0, int(s.get('voice_limit', 10)) - int(s.get('voice_slots_used', 0))), s
    except Exception as e:
        print('subscription check failed:', e); return 5, {}


def _pool(t):
    age = 'young' if t['age'] in ('child', 'young') else t['age'] if t['age'] in ('middle', 'old') else 'young'
    return (t['gender'], age)


def _score(v, g, age, tone=''):
    vg = str(v.get('gender') or '').lower(); va = str(v.get('age') or '').lower()
    if vg and vg[0] != g: return -99
    s = 0.0 if vg else -7
    s += 12 if v.get('_gulf') else 5 if v.get('_msa') else -6 if v.get('_other') else 0
    want = {'young': ('young',), 'middle': ('middle', 'middle_aged'), 'old': ('old',)}[age]
    s += 4 if any(w in va for w in want) else (1 if not va else -2)
    s += math.log10(1 + float(v.get('usage_character_count_1y') or 0)) * 0.6 + math.log10(1 + float(v.get('cloned_by_count') or 0)) * 0.8
    t = _text(v)
    s += sum(1.2 for w in str(tone).lower().split() if len(w) > 3 and w in t)
    if any(w in t for w in ('narrat', 'audiobook', 'story', 'character', 'animation', 'conversational', 'social')): s += 0.8
    return s


def pick_narrator(voices):
    """warm, calm, a storyteller or radio voice, Gulf accent, a grown man (the channel's narrator)"""
    def ns(v):
        t = _text(v); s = 0.0
        s += 6 if any(w in t for w in ('narrat', 'story', 'audiobook', 'podcast', 'documentar', 'radio', 'broadcast', 'إذاع', 'راوي', 'حكا')) else 0
        s += 4 if any(w in t for w in ('warm', 'calm', 'soft', 'sooth', 'deep', 'smooth', 'gentle', 'relax', 'velvet', 'rich', 'دافئ', 'هادئ', 'ناعم')) else 0
        s -= 4 if any(w in t for w in ('energetic', 'sharp', 'nasal', 'fast', 'hyper', 'excited', 'loud')) else 0
        s += 2 if 'middle' in str(v.get('age') or '') else 0
        s += math.log10(1 + float(v.get('usage_character_count_1y') or 0)) * 0.5 + math.log10(1 + float(v.get('cloned_by_count') or 0)) * 0.5
        return s
    c = [v for v in voices if v.get('_gulf') and str(v.get('gender') or '')[:1].lower() == 'm']
    return max(c, key=ns) if c else None


def run(slots=None):
    if not os.environ.get('ELEVEN_API_KEY'): raise RuntimeError('أصوات الشخصيات تحتاج مفتاح ElevenLabs في أسرار GitHub')
    L = studio._latest_lib()
    chars = []
    for x in L['items']:
        if x.get('kind') != 'char' or x.get('status') != 'ready': continue
        spec = store.load(os.path.join(store.ROOT, x.get('spec_path', '')), {}) if x.get('spec_path') else {}
        chars.append((x, studio._traits(x, spec)))
    if not chars: raise RuntimeError('ما فيه شخصيات في الاستوديو')
    lib = library()
    if not lib: raise RuntimeError('ما لقيت أصوات عربية في مكتبة ElevenLabs')
    # Arabic voices already in the account are free to use
    mine = []
    try:
        r = requests.get(f'{API}/voices', headers=_h(), timeout=60)
        for v in r.json().get('voices') or []:
            lab = {k: str(x).lower() for k, x in (v.get('labels') or {}).items()}
            vv = {'voice_id': v['voice_id'], 'name': v.get('name', ''), 'gender': lab.get('gender', ''), 'age': lab.get('age', ''), 'accent': lab.get('accent', ''),
                  'description': lab.get('description', '') + ' ' + (v.get('description') or ''), 'descriptive': lab.get('descriptive', ''), 'use_case': lab.get('use_case', ''), 'owned': True}
            t = _text(vv); vv['_gulf'] = any(w in t for w in GULF) and not any(w in t for w in NOT_GULF); vv['_other'] = any(w in t for w in NOT_GULF)
            if 'arab' in t or vv['_gulf'] or str(v.get('name', '')).startswith('ركن'): mine.append(vv)
    except Exception as e: print('account voices failed:', e)
    n_new = int(slots or store.settings().get('eleven_voice_slots', 10))   # Voice Library voices do not use custom voice slots
    print(f'account: {len(mine)} Arabic voices already ({", ".join(v["name"] + " " + str(v.get("gender") or "?") for v in mine)}), adding up to {n_new}', flush=True)
    # the narrator: a warm, calm Gulf storyteller voice of its own (nobody in the cast shares it)
    narr = pick_narrator(lib + mine)
    if narr:
        try:
            raw = store.load(store._p('settings.json'), {}) or {}
            raw.update(eleven_voice=narr['voice_id'], eleven_voice_name=narr.get('name', ''), narrator='eleven'); store.save(store._p('settings.json'), raw)
            print('narrator:', narr.get('name'), narr.get('accent'), narr.get('descriptive'), flush=True)
            mine = [v for v in mine if v['voice_id'] != narr['voice_id']]; lib = [v for v in lib if v['voice_id'] != narr['voice_id']]
        except Exception as e: print('narrator not saved:', e)
    # how many voices each pool (gender x age) deserves: at least one where there are characters, the rest by how many characters
    need = {}
    for x, t in chars: need[_pool(t)] = need.get(_pool(t), 0) + 1
    def fits(v, p):   # right gender and an age that suits the pool (unknown age counts as young)
        va = str(v.get('age') or '').lower()
        return str(v.get('gender') or '')[:1].lower() == p[0] and (('old' in va) if p[1] == 'old' else ('middle' in va) if p[1] == 'middle' else ('old' not in va and 'middle' not in va))
    have = {p: [v for v in mine if v.get('_gulf') and fits(v, p)] for p in need}
    budget = n_new; want = {p: 0 for p in need}
    for p in sorted(need, key=lambda p: -need[p]):
        if not have[p] and budget > 0: want[p] += 1; budget -= 1
    while budget > 0:
        p = max(need, key=lambda p: need[p] / (1 + len(have[p]) + want[p]))
        if need[p] <= len(have[p]) + want[p]: break
        want[p] += 1; budget -= 1
    used = {v['voice_id'] for v in mine}; added = []
    for p, k in sorted(want.items(), key=lambda z: -need[z[0]]):
        cands = sorted([v for v in lib if v['voice_id'] not in used and str(v.get('gender') or '')[:1].lower() == p[0] and _score(v, p[0], p[1]) > 0],
                       key=lambda v: (0 if v.get('_gulf') else 1 if v.get('_msa') else 2, not fits(v, p), -_score(v, p[0], p[1])))
        for v in cands[:k]:
            try:
                r = requests.post(f"{API}/voices/add/{v['public_owner_id']}/{v['voice_id']}", headers={**_h(), 'content-type': 'application/json'}, timeout=60,
                                  json={'new_name': f"ركن {v.get('name', '')}"[:40]})
                if r.ok: nv = dict(v, voice_id=r.json().get('voice_id') or v['voice_id'], owned=True)
                else:   # no permission to add (or no room): use the library voice straight by its id if the plan allows it
                    print('could not add voice, trying it directly:', v.get('name'), r.status_code, r.text[:120])
                    tmp = tempfile.mkdtemp(prefix='vtest-')
                    try: ai.tts_eleven('هلا والله', os.path.join(tmp, 't.mp3'), v['voice_id']); nv = dict(v, direct=True)
                    except Exception as e: print('not usable directly either:', str(e)[:160]); continue
                    finally: shutil.rmtree(tmp, ignore_errors=True)
                used.add(v['voice_id'])
                have[p].append(nv); added.append(nv)
                print('added voice:', v.get('name'), v.get('accent'), v.get('gender'), v.get('age'), 'gulf' if v.get('_gulf') else '', flush=True)
            except Exception as e: print('add voice failed:', v.get('name'), e)
    # give each character a voice: the best fit in its pool, spread so the same voice repeats as little as possible
    count = {}; items, paths = [], []
    order = sorted(chars, key=lambda c: -(len(str((c[0].get('bio') or {}).get('personality', ''))) + (30 if (c[0].get('bio') or {}).get('catchphrase') else 0)))
    for x, t in order:
        p = _pool(t); pool = [v for v in (have.get(p) or [v for q in have for v in have[q] if q[0] == p[0]]) if str(v.get('gender') or '')[:1].lower() == p[0]]
        if not pool: print('no Arabic voice of the right gender for', x.get('name'), '- keeps the old one'); continue
        v = max(pool, key=lambda v: _score(v, p[0], p[1], t.get('tone', '')) - 6 * count.get(v['voice_id'], 0))
        count[v['voice_id']] = count.get(v['voice_id'], 0) + 1
        k = count[v['voice_id']] - 1   # a second / third character on the same voice: a little higher or lower so they still differ
        shift = [0, 1.0, -1.0, 1.8, -1.8][k % 5]
        base = 1.5 if t['age'] == 'child' else 0.0   # small moves only (the voice engine allows ±2): bigger ones sound broken
        t = dict(t, voice_id=v['voice_id'], voice_name=v.get('name', ''), accent=v.get('accent', ''), pitch=str(round(max(-2.0, min(2.0, base + shift)), 1)), arabic=True)
        tmp = tempfile.mkdtemp(prefix='voice-')
        try:
            raw = os.path.join(tmp, 'raw.mp3'); ai.tts_eleven(t['line'], raw, v['voice_id'], speed=1.0)
            folder = f"studio/{x.get('kind', 'char')}/{x['id']}"; os.makedirs(os.path.join(store.ROOT, folder), exist_ok=True)
            dst = os.path.join(store.ROOT, folder, 'voice.mp3'); studio._pitch(raw, dst, float(t['pitch']), float(t.get('speed') or 1))
            it = dict(x); it['voice'] = t; it['updated'] = store.now_iso()
            it['files'] = [f for f in (it.get('files') or []) if f.get('name') != 'voice.mp3'] + [{'name': 'voice.mp3', 'path': f'{folder}/voice.mp3', 'size': os.path.getsize(dst), 'auto': True}]
            items.append(it); paths.append(folder)
            print(f"{x.get('name')}: {v.get('name')} ({v.get('accent', '')}) pitch {t['pitch']}", flush=True)
        except Exception as e: print('sample failed:', x.get('name'), e)
        finally: shutil.rmtree(tmp, ignore_errors=True)
    if not items: raise RuntimeError('ما قدرت أسجّل أي صوت عربي')
    studio.save_items(items, paths, f'studio: أصوات عربية ({len(items)})')
    try:
        from .publish import notify
        notify('أصوات عربية للشخصيات 🔊', f'أضفت {len(added)} صوت عربي للحساب ووزعتها على {len(items)} شخصية. اسمعها في الاستوديو', None, tags='speaker')
    except Exception as e: print('notify skipped:', e)
    return {'added': [v.get('name') for v in added], 'cast': len(items)}


def narrator_only():
    """just choose (or change) the narrator voice"""
    used = {(x.get('voice') or {}).get('voice_id') for x in studio._latest_lib()['items'] if x.get('kind') == 'char'}
    lib = [v for v in library() if v['voice_id'] not in used]; narr = pick_narrator(lib)   # a voice of its own: never a character's
    if not narr: raise RuntimeError('ما لقيت صوت راوي خليجي مناسب')
    raw = store.load(store._p('settings.json'), {}) or {}
    raw.update(eleven_voice=narr['voice_id'], eleven_voice_name=narr.get('name', ''), narrator='eleven'); store.save(store._p('settings.json'), raw)
    print('narrator:', narr.get('name'), narr.get('accent'), narr.get('descriptive'), narr.get('use_case'), flush=True)
    return narr
