"""Visual check of a staged film before the full drawing.

Every line of the story is drawn once as a still (the frames are exact: frame f always looks the same), the stills of each sequence go
on a numbered contact sheet next to a sheet of the cast, and Claude (vision) checks them against what the line should show: the speaker
in the picture and the camera on him, people facing / pointing at the right person, objects in the right hands, nobody inside furniture
or floating, the action of the line visible. Its corrections patch the director's sequences; the film is staged again and checked once
more. Only then is the whole film drawn. (Drawing stills costs seconds; drawing the whole film twice would cost half an hour.)"""
import json, os, shutil

from PIL import Image, ImageDraw, ImageFont

from . import ai, store, reverence
from . import toon3d as T

QA_SYS = reverence.RULE + """
You are the director's eye on a 3D cartoon. You get: a sheet of the cast (each character with its id), then for each sequence a sheet of
numbered stills, one per line of the story (the number is the line index), and what each line is and should show.
For every still check, strictly:
1. The SPEAKER of the line is in the picture and the camera is on him (close or two-shot), not hidden behind someone, not cut off.
2. People face and POINT at the right person ("he did it" -> pointing at that person; a listener looks at the speaker).
3. OBJECTS: the thing the line is about is visible and in the right hands (the reader holds the paper, the chef holds the cake).
4. Nobody stands inside furniture or another person, nobody floats.
5. The ACTION of the line is visible (eating, jumping on a shoulder, running in, crying...). A group action ("they all ate") needs a
   "wide" or "two" camera on that line so the group is seen doing it, with the act on every one of them.
Ignore drawing style and small details. Then fix the staging by patching sequences (same schema as given; "to" on an act = the character
he faces/points at; "on" = rides on that character's shoulder; objects with "holder"/"near"; beats with "camera"/"focus").
Return JSON only: {"problems": [{"line": n, "issue": "short"}], "patches": [{"index": <sequence index>, "sequence": {...complete corrected sequence...}}]}
All good = {"problems": [], "patches": []}."""


def _font(size):
    for p in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'):
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def keyframes(st, segs, fps):
    """one still in the middle of every line (a little after its start for very short lines): {line index: frame}"""
    out = {}
    for i, g in enumerate(segs):
        f = int(round((g['start'] + min(1.6, (g['end'] - g['start']) * 0.72)) * fps))   # late in the line: the action of the line has happened
        if 0 <= f < st['total']: out[i] = f
    return out


def _sheet(paths, labels, cols=4, w=230):
    ims = [Image.open(p).convert('RGB') for p in paths]
    h = int(w * ims[0].height / ims[0].width) if ims else 400
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * w, rows * (h + 26)), (30, 30, 34)); d = ImageDraw.Draw(sheet); fnt = _font(18)
    for k, (im, lab) in enumerate(zip(ims, labels)):
        x, y = (k % cols) * w, (k // cols) * (h + 26)
        sheet.paste(im.resize((w, h)), (x, y + 26)); d.text((x + 6, y + 3), str(lab), fill=(255, 220, 90), font=fnt)
    return sheet


def cast_sheet(cast_names, path):
    tiles, labels = [], []
    for rid, c in (cast_names or {}).items():
        sid = (c or {}).get('studio_id')
        th = os.path.join(store.ROOT, 'studio', 'char', sid or '', 'thumb.jpg')
        if sid and os.path.exists(th): tiles.append(th); labels.append(rid)
    if not tiles: return None
    _sheet(tiles, labels, cols=6, w=150).save(path, quality=80); return path


def check(web, st, plan, segs, cast_names, tmp, rnd=0, settings=None):
    """draw the stills, ask Claude; returns the director's sequences patched (or None when all is good / no check possible)"""
    raw = plan.get('film_raw') or {}
    if not raw.get('sequences') or not os.environ.get('ANTHROPIC_API_KEY'): return None
    kf = keyframes(st, segs, st.get('fps', 30))
    if not kf: return None
    out = os.path.join(tmp, f'qa{rnd}'); shutil.rmtree(out, ignore_errors=True)
    T.render_all(web, out, sorted(set(kf.values())), quality=0.8)
    seqs = raw['sequences']; starts = [q.get('from', 0) for q in seqs]
    images, desc = [], []
    cs = cast_sheet(cast_names, os.path.join(tmp, f'qa{rnd}_cast.jpg'))
    if cs: images.append(cs)
    speakers = plan.get('speakers') or []
    for k, q in enumerate(seqs):
        lo, hi = starts[k], (starts[k + 1] - 1 if k + 1 < len(starts) else len(segs) - 1)
        lines = [i for i in range(lo, hi + 1) if i in kf]
        if not lines: continue
        p = os.path.join(tmp, f'qa{rnd}_seq{k}.jpg')
        _sheet([os.path.join(out, f'f{kf[i]:05d}.jpg') for i in lines], lines).save(p, quality=80); images.append(p)
        desc.append(f"Sequence {k} (sheet {len(images) - 1}): " + ' | '.join(
            f"line {i}: {(speakers[i] if i < len(speakers) else 'narrator')} says «{segs[i].get('text', '')[:70]}»" for i in lines))
    s = dict(settings or store.settings()); s['llm_provider'] = 'claude'; s['claude_model'] = s.get('qa_model') or 'claude-sonnet-5-5'
    user = ('Sheet 0 is the cast (ids). ' + '\n'.join(desc) +
            f"\n\nThe director's sequences (index = position): {json.dumps(seqs, ensure_ascii=False)}\nCast ids: {json.dumps(raw.get('cast') or {}, ensure_ascii=False)}")
    try:
        r = ai.chat(QA_SYS, user, s, max_tokens=12000, images=images, json_mode=True)
    except Exception as e:
        print('visual check skipped:', str(e)[:160]); return None
    probs = (r.get('problems') or []) if isinstance(r, dict) else []
    print(f"visual check {rnd + 1}: {len(probs)} problems: " + '; '.join(f"{p.get('line')}: {str(p.get('issue'))[:70]}" for p in probs[:10]), flush=True)
    new = json.loads(json.dumps(raw)); n = 0
    for pt in (r.get('patches') or []) if isinstance(r, dict) else []:
        i, q = pt.get('index'), pt.get('sequence')
        if isinstance(i, int) and 0 <= i < len(new['sequences']) and isinstance(q, dict) and isinstance(q.get('beats'), list):
            q['from'] = new['sequences'][i].get('from', 0); new['sequences'][i] = q; n += 1
    return new if n else None
