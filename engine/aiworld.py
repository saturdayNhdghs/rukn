"""AI worlds behind our animated characters.

The picture engine paints only the PLACES (no people). Our own 2D characters act on top: they talk with the
narration, walk, change faces and cast shadows. Two looks:
  '3d'  a 3D animated-film world (soft global illumination, stylized depth)
  '2d'  a hand-painted 2D animation background (gouache, clean shapes) that matches the drawn characters
One picture per distinct place, cached by its exact prompt: a re-render or an edit pays only for new places.
"""
import hashlib, json, os
import cv2, numpy as np

from . import ai, gen, planner, reverence

W, H = 1080, 1920

LOOKS = {
    '3d': ('Stylized 3D animated feature film environment, soft global illumination, warm bounce light, gentle depth of field, '
           'rich materials, appealing rounded shapes, high-end animation studio render'),
    '2d': ('Hand-painted 2D animation background art, gouache and watercolour, clean painted shapes, soft gradients, '
           'storybook colours, classic animated feature background painting'),
}

PLACES_SYS = reverence.RULE + """You are the production designer of an animated Arabic story. Our own cartoon characters will be animated ON TOP of your backgrounds,
so every background is an EMPTY place: absolutely no people, no animals in the foreground, no text or signs.
For each scene write one background. Give scenes that happen in the same place the same "place" key (then the same painting is reused),
but make the film visually rich: different places, times of day, angles and moods whenever the story moves.

Framing rules (the characters stand on the ground at about 68% of the image height, in the middle of the frame):
- Eye-level camera, vertical 9:16 frame. The ground/floor is flat and open across the lower 35% of the picture, with the horizon or the
  base of the far wall at about 55-60% of the height. Keep the centre clear: details, furniture and props go to the sides and the back.
- Era-true and place-true: old stories = no modern objects. Gulf/Arab details where the story is Arab.

Return JSON: {"scenes": [{"scene": <index>, "place": "<short key>", "night": true|false,
  "prompt": "<English: the place, its architecture or nature, time of day, light and atmosphere, colours>"}]}"""


def plan_places(plan, tr, settings):
    scenes = [{'i': i, 'bg': sc.get('bg'), 'night': sc.get('night'), 'from': sc.get('from')} for i, sc in enumerate(plan.get('scenes', []))]
    user = (f'Story lines:\n{planner.transcript_lines(tr)}\n\nScenes (each starts at a line; "bg" is the rough kind of place):\n'
            f'{json.dumps(scenes, ensure_ascii=False)}\nEra: {plan.get("era", "old")}.')
    out = ai.chat(PLACES_SYS, user, settings, max_tokens=3500)
    res = {}
    for x in out.get('scenes') or []:
        try: res[int(x['scene'])] = x
        except Exception: pass
    return res


QC = """These are empty backgrounds for an animated story; characters will be drawn on top later. For each image answer ok=false if it shows
any person or face, any text/letters/signs, or if there is no open ground in the lower third for characters to stand on.
Return JSON {"results": [{"ok": true|false, "fix": "<short English fix>"}]}"""


def _finish(src, dst):
    """Up to the video size, crisp."""
    im = cv2.imread(src)
    im = cv2.resize(im, (W, H), interpolation=cv2.INTER_CUBIC)
    bl = cv2.GaussianBlur(im, (0, 0), 1.0); im = cv2.addWeighted(im, 1.3, bl, -0.3, 0)
    cv2.imwrite(dst, im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return dst


def backgrounds(plan, tr, settings, style, cache, store, scenes, note):
    """{id(scene): picture path}. On any problem returns {} (the drawn backgrounds are used) and writes the reason in note['why']."""
    cs = settings.get('cine') or {}
    fast = cs.get('profile') == 'eco_max'
    look = LOOKS.get((style or {}).get('look', '3d'), LOOKS['3d'])
    d = os.path.join(cache, 'aiworld'); os.makedirs(d, exist_ok=True)
    lpath = os.path.join(d, 'lib.json')
    lib = json.load(open(lpath)) if os.path.exists(lpath) else {}
    try:
        if all(sc.get('earth_only') for _, _, sc in scenes):
            note['why'] = 'استُخدمت خلفيات المحرّك حفاظًا على حرمة المشاهد'
            note['budget'] = True  # intentional local rendering, no failure notification
            return {}
        places = plan_places(plan, reverence.visual_transcript(plan, tr), settings)
        holy = planner.HOLY_ALWAYS
        jobs = {}   # prompt hash -> (prompt, [scene ids])
        for i, (t0, t1, sc) in enumerate(scenes):
            if sc.get('earth_only'):
                continue
            pl = places.get(i) or {'prompt': f'an empty {sc.get("bg", "room")}', 'place': sc.get('bg', 'room')}
            night = bool(sc.get('night') if sc.get('night') is not None else pl.get('night'))
            pr = (f'Empty background, no people: {pl["prompt"]}' + (', at night, moonlight and warm lamps' if night and 'night' not in pl['prompt'].lower() else '')
                  + f'. Eye-level wide view, flat open ground across the lower third, clear centre. {look}. No people, no characters, no text, no letters.')
            if reverence.mentions(pr):
                continue
            for n in holy: pr = pr.replace(n, '')
            h = hashlib.sha1(json.dumps([pr, fast]).encode()).hexdigest()[:12]
            jobs.setdefault(h, (pr, []))[1].append(id(sc))
        todo = [h for h in jobs if not (h in lib and os.path.exists(os.path.join(d, lib[h])))]
        est = gen.estimate(len(todo), 0, 0, fast=fast)
        left = gen.left_usd(store)
        print(f'AI world: {len(jobs)} places ({len(todo)} new), estimated ${est:.3f} ({est * gen.SAR:.2f} SAR), budget left ${left:.2f}')
        if est > left: raise gen.BudgetError(f'تكلفة الخلفيات {est * gen.SAR:.2f} ريال، والباقي من ميزانية الشهر {left * gen.SAR:.2f} ريال')
        new = []
        for h in todo:
            raw = os.path.join(d, f'raw_{h}.jpg')
            gen.image(store, jobs[h][0], raw, seed=int(h[:6], 16) % 100000, fast=fast)
            lib[h] = _finish(raw, os.path.join(d, f'bg_{h}.jpg')).rsplit('/', 1)[-1]; new.append(h)
            json.dump(lib, open(lpath, 'w'))
        if new:   # check the new paintings once; one more try for a bad one
            small = []
            for h in new:
                q = os.path.join(d, f'qc_{h}.jpg'); cv2.imwrite(q, cv2.resize(cv2.imread(os.path.join(d, lib[h])), (360, 640))); small.append(q)
            try:
                r = ai.chat(QC, 'Backgrounds in order.', {**settings, 'claude_model': 'claude-haiku-5-5'}, max_tokens=800, images=small)
                for h, x in zip(new, r.get('results') or []):
                    if not x.get('ok', True):
                        print('background rejected:', x.get('fix')); raw = os.path.join(d, f'raw_{h}.jpg')
                        if reverence.mentions(x.get('fix', '')):
                            raise ValueError('وصف خلفية غير مسموح')
                        gen.image(store, jobs[h][0] + f'. {x.get("fix", "")}', raw, seed=int(h[6:12], 16) % 100000, retry=True, fast=fast)
                        _finish(raw, os.path.join(d, lib[h]))
            except gen.BudgetError: raise
            except Exception as e: print('background check skipped:', e)
            json.dump(lib, open(lpath, 'w'))
        out = {}
        for h, (pr, ids) in jobs.items():
            for sid in ids: out[sid] = os.path.join(d, lib[h])
        note['ok'] = True
        return out
    except gen.BudgetError as e:
        note['why'] = str(e); note['budget'] = True; print('AI world stopped by the budget:', e); return {}
    except Exception as e:
        import traceback; traceback.print_exc()
        note['why'] = f'خطأ في رسم الخلفيات: {str(e)[:200]}'; return {}
