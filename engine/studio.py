"""الاستوديو: turn a character sheet, a photo, or just a name into a 3D model in the studio library.

python -m engine.main studio_build <item id>        build one item (from its pictures, or from its name and description)
python -m engine.main studio_build "" queued         build every item waiting in the queue (bulk import)
python -m engine.main studio_fetch <item id>         find a free photo on the internet (Openverse / Wikimedia Commons), then build

No paid image service: Claude reads the picture and writes the settings, and our own three.js builder makes the model
in headless Chromium (the same code the editor in the app uses), so a model looks the same on the phone and here.
"""
import base64, datetime, json, os, re, shutil, subprocess, sys, tempfile, time
import cv2, numpy as np, requests

from . import store, ai, reverence
from .publish import notify

LIB = store._p('studio.json')
WEB = os.path.join(os.path.dirname(__file__), 'studio3d')
UA = {'User-Agent': 'RuknStudio/1.0 (https://github.com/saturdayNhdghs/rukn; cartoon studio, educational)'}
VISION_MODEL = 'claude-sonnet-5-5'
KIND_AR = {'char': 'شخصية', 'outfit': 'ملابس', 'place': 'مكان', 'prop': 'غرض', 'animal': 'حيوان', 'face': 'تعبير'}
OPT = {
    'eyes': ['round', 'big', 'sleepy', 'narrow'], 'brows': ['thick', 'thin', 'none'], 'nose': ['button', 'small', 'long', 'none'],
    'hair': ['curls', 'twists', 'short', 'afro', 'long', 'ponytail', 'bun', 'spiky', 'bald'],
    'top': ['tee', 'shirt', 'hoodie', 'jacket', 'tank', 'thobe', 'abaya', 'dress'], 'print': ['none', 'xo', 'stripes', 'star', 'number', 'heart', 'flames', 'custom'],
    'sleeves': ['short', 'long'], 'bottom': ['joggers', 'jeans', 'shorts', 'skirt', 'none'], 'shoes': ['sneakers', 'boots', 'sandals', 'barefoot'],
    'headwear': ['none', 'cap', 'beanie', 'ghutra', 'turban', 'hijab', 'crown', 'bandana'], 'beard': ['none', 'short', 'full'],
    'species': ['human', 'cat', 'dog', 'bear', 'rabbit', 'fox', 'mouse', 'monkey', 'lion'], 'glasses': ['none', 'round', 'sun'],
}
SHAPES = 'box, rbox (rounded box, "round" 0-0.5), cylinder (size [radiusTop, radiusBottom, height]), cone ([radius, height]), sphere ([r]), ' \
         'ellipsoid ([rx, ry, rz]), torus ([radius, tube], optional "arc" degrees), capsule ([radius, length]), ' \
         'lathe ("profile": [[radius, y], ...] from bottom to top: vases, jars, bottles, lamps, domes), tube ("path": [[x,y,z], ...], size [radius]: necks, tails, handles, pipes, branches)'
TEXTURES = 'wood, stone, brick, fabric, stripes, metal, fur, leaves'

SPEC_DOC = f"""Character settings (JSON):
{{"style": "toon" (cel shading with ink lines) | "vinyl" (soft matte 3D toy, like chibi vinyl figures and Pinterest toy sheets),
 "species": {OPT['species']} (animal characters standing like people: cat, dog… use human otherwise),
 "animal": {{"muzzle": "#hex light fur round the mouth", "nose": "#hex nose and inner ears", "whiskers": bool, "stripes": bool (tabby stripes on the forehead), "stripe": "#hex"}} (only for animals),
 "body": {{"height": metres 0.9-1.95 (child 1.0-1.35, teen 1.4-1.65, adult 1.65-1.9), "head": 0.85-1.7 (chibi toys 1.4-1.7), "limbs": 0.8-1.6 thickness, "build": 0.8-1.4, "legs": 0.85-1.2, "arms": 0.9-1.1, "belly": 0-1, "armsOut": 0-40 degrees (open the arms for wide bodies: arms must never sink into the body)}},
 "skin": "#hex (for animals: the fur colour)", "ears": 1.0-2.0,
 "face": {{"eyes": {OPT['eyes']}, "eye": "#hex iris", "brows": {OPT['brows']}, "nose": {OPT['nose']}, "lashes": bool, "blush": bool, "freckles": bool}},
 "hair": {{"style": {OPT['hair']}, "color": "#hex", "fade": bool (short faded sides)}} (animals: spiky fur on the head = spiky, a mane = afro, plain = bald),
 "top": {{"type": {OPT['top']}, "color": "#hex", "color2": "#hex (print/stripes/trim)", "print": {OPT['print']}, "sleeves": {OPT['sleeves']}}},
 "bottom": {{"type": {OPT['bottom']} (none = under a thobe/abaya/dress), "color": "#hex", "cuffs": bool}},
 "socks": {{"color": "#hex", "stripe": "#hex or empty"}},
 "shoes": {{"type": {OPT['shoes']}, "color": "#hex", "trim": "#hex", "sole": "#hex"}},
 "headwear": {{"type": {OPT['headwear']}, "color": "#hex (ghutra: white = plain, red = shemagh)", "color2": "#hex (agal, cap peak, beanie fold)"}},
 "extras": {{"chain": bool, "glasses": {OPT['glasses']} (sun = dark sunglasses), "glassesColor": "#hex frame", "beard": {OPT['beard']}, "mustache": bool, "watch": bool, "backpack": bool, "earring": bool}}}}"""

COMMON = """Answer with JSON only. Also give: "name" (short Arabic name if none is given), "desc" (one Arabic sentence describing it),
"tags" (3-6 short Arabic tags), "colors" (up to 8 items {"c": "#hex", "n": "Arabic: where this colour is"}).
Never copy brand logos, trademarks or famous copyrighted characters: use plain colours or a simple generic shape instead.
If the request is a famous copyrighted character or a real public figure, answer {"refuse": "Arabic reason"} only."""

CHAR_SYS = f"""You are the modeller of a cartoon studio. You turn a character design (a character sheet, a drawing, a toy or a
description) into settings for our cartoon 3D character builder, matching the design as closely as the options allow:
species (an animal character stays that animal), skin or fur tone, hair or fur style and colour, every clothing colour, prints, shoes
(bare paws = barefoot), accessories and proportions (big head = child). A brand logo on clothes becomes the closest plain print
(flames for flame lettering, otherwise none); never write the brand.
{SPEC_DOC}
Return {{"spec": {{...all keys above...}}, "name", "desc", "tags", "colors",
 "bio": {{"age": "Arabic", "type": one Arabic word (مرح، سوداوي، سيكوباتي، مدلل، كشخة، طيب، غامض، واقعي، مغامر…), "personality": "Arabic line",
  "story": "two Arabic sentences", "catchphrase": "short Arabic line", "likes": "Arabic", "fears": "Arabic", "hooks": ["two Arabic story ideas"]}} (a fitting original character, never a real person)}}.
{COMMON}"""

OUTFIT_SYS = f"""You are the costume designer of a cartoon studio. Turn the outfit in the picture or description into these
clothing settings (only the clothing keys: top, bottom, socks, shoes, headwear, extras):
{SPEC_DOC}
Return {{"spec": {{"top", "bottom", "socks", "shoes", "headwear", "extras"}}, "name", "desc", "tags", "colors"}}.
{COMMON}"""

OBJ_SYS = f"""You are the modeller of a cartoon studio. Build the object or animal from simple solid shapes so it reads clearly
and looks like a charming cartoon toy (chunky, clean, recognisable silhouette, correct proportions and colours).
Units are metres, y is up, the front faces +z, the ground is y = 0 (the builder also sets the final size from "height").
Each part: {{"name": "unique_name", "shape": one of: {SHAPES}, "size": [...], "pos": [x, y, z] (centre), "rot": [deg x, deg y, deg z],
"color": "#hex", "texture": optional one of: {TEXTURES}, "parent": optional name of an earlier part (then pos/rot are relative to it)}}.
Cylinders, cones and capsules stand along y before "rot". Use 8-45 parts; mirror left/right pairs exactly; add the small details that
make it recognisable (eyes, handles, rims, legs, lids, buttons, labels as plain panels). Animals: body, neck, head, eyes, ears, legs,
feet, tail, in natural standing pose.
Return {{"height": real height in metres, "parts": [...], "name", "desc", "tags", "colors"}}.
{COMMON}"""

PERSONA_FACES = [
    (('سيكوباتي', 'مخيف', 'شرير'), ['neutral', 'evil', 'smirk', 'crazy', 'wink', 'determined']),
    (('سوداوي', 'نكدي', 'حزين'), ['bored', 'sad', 'skeptical', 'cry', 'sleepy', 'neutral']),
    (('مدلل',), ['smirk', 'angry', 'cry', 'love', 'proud', 'shy']),
    (('كشخة', 'مغرور'), ['smirk', 'proud', 'wink', 'determined', 'happy', 'skeptical']),
    (('مرح', 'مكّار', 'مكار'), ['happy', 'joytears', 'excited', 'wink', 'surprised', 'love']),
    (('غامض',), ['neutral', 'skeptical', 'determined', 'smirk', 'sad', 'surprised']),
    (('طيب', 'حنون'), ['happy', 'love', 'proud', 'shy', 'sad', 'surprised']),
    (('رياضي', 'مغامر', 'عادل'), ['determined', 'excited', 'happy', 'angry', 'surprised', 'proud']),
]
def faces_for(bio):
    t = ' '.join(str((bio or {}).get(k, '')) for k in ('type', 'personality'))
    for keys, faces in PERSONA_FACES:
        if any(k in t for k in keys): return faces
    return ['neutral', 'happy', 'surprised', 'angry', 'sad', 'skeptical']


MOODS = ['neutral', 'happy', 'excited', 'surprised', 'angry', 'sad', 'skeptical', 'shocked', 'smirk', 'bored', 'cry', 'scared', 'love', 'wink', 'sleepy', 'evil', 'crazy', 'disgust', 'shy', 'proud', 'confused', 'joytears', 'determined', 'sick', 'dizzy']
MOVES_OK = ['idle', 'walk', 'run', 'sneak', 'wave', 'talk', 'think', 'laugh', 'cheer', 'dance', 'sit', 'jump', 'clap', 'point', 'shrug', 'cry', 'scared', 'bow', 'salute', 'facepalm', 'angry', 'yawn', 'kick', 'phone', 'look', 'victory', 'hands']
NODES = ['root', 'hips', 'spine', 'neck', 'head', 'shoulderL', 'shoulderR', 'elbowL', 'elbowR', 'wristL', 'wristR', 'hipL', 'hipR', 'kneeL', 'kneeR', 'footL', 'footR']
HIDEABLE = ['hair', 'ear', 'nose', 'whisker', 'tail', 'tailtip', 'print', 'beard', 'lens', 'cap', 'beanie', 'ghutra', 'hijab', 'crown', 'hood', 'backpack', 'chain', 'shoe', 'sock', 'paw', 'sleeve', 'skirt', 'waist']
SHAPE_DOC = 'type circle {"c": [x, y], "r"} | ellipse {"c", "rx", "ry", "rot"} | line {"pts": [[x, y], ...], "w" 0.005-0.05} | poly {"pts"}; each with "color" and optional "fill": false'
PRO_CHAR_SYS = f"""You are the art director and modeller of a cartoon studio, polishing one character by eye, round after round.
The first picture(s) are the owner's design. The LAST picture is our current 3D model of it: four views on top (front, three-quarter,
side, back) and six faces below. Make the model match the design much better: silhouette, proportions, head size, colours, hair or fur
shape, face, clothes details, accessories, front and back.
{SPEC_DOC}
Extra keys for custom work (use them freely for anything the options above cannot make):
"addons": [{{"node": one of {NODES}, "shape": one of: {SHAPES}, "size", "pos", "rot", "color", "texture": optional {TEXTURES},
  "name": optional, "parent": optional name of an earlier addon (then pos/rot/size are relative to it)}}]
  Shapes fixed to a joint. On "head" the unit is the head radius: head centre is [0,0,0], top of the head y = 1, the face front z = 1,
  the sides x = ±1 (character faces +z; its left is +x). On every other joint the unit is metres from that joint (positions below).
  Good for: exact hair spikes, locks, quiffs, fur tufts, cheek fluff, horns, hats, masks, jewellery, belts, buckles, pockets, collars,
  gloves, bags, buttons, patches, plain logo shapes, tails, wings, etc. Up to 60 addons.
"hide": base parts to remove when an addon replaces them: {HIDEABLE}.
"faceMarks": shapes painted on the head skin: {SHAPE_DOC}. Face box: x 0-1 left to right as seen, y 0-1 top to bottom; eyes at y 0.5,
  x 0.39 and 0.61; mouth at y 0.7; x below 0 or above 1 wraps round the sides (-0.5 and 1.5 = back of the head). For freckles, scars,
  markings, make-up, tattoos, stripes, spots.
"top": {{..., "print": "custom", "printShapes": [same shape format, box 0-1 on the chest]}} for a chest graphic the presets lack
  (shapes only: never letters, words or brand marks).
The joints (metres, standing, character facing +z) and base part names are given below.
Return {{"notes": "one short Arabic line: what you changed", "done": true only if it already matches the design closely,
"spec": {{the FULL settings, including addons, hide and faceMarks}}}}. Keep what is right; fix what is wrong.
{COMMON}"""

PRO_OBJ_SYS = f"""You are the modeller of a cartoon studio, polishing one object or animal by eye, round after round.
The first picture(s) show the design (or there is only a description). The LAST picture is our current 3D model from four sides.
Make it match much better: silhouette, proportions, colours, the details that make it recognisable. Same part format as before:
{{"name", "shape": one of: {SHAPES}, "size", "pos", "rot", "color", "texture": optional {TEXTURES}, "parent": optional}}.
Units are metres, y up, front faces +z, ground y = 0. Up to 60 parts.
Return {{"notes": "one short Arabic line: what you changed", "done": true only if it already matches closely,
"height": metres, "parts": [the FULL part list]}}.
{COMMON}"""

PROP_IDS = ['table', 'round_table', 'chair', 'stool', 'sofa', 'armchair', 'bed', 'nightstand', 'desk', 'bookshelf', 'counter', 'fridge', 'plant', 'cactus', 'floor_lamp', 'tv',
            'school_desk', 'clinic_bed', 'jalsa', 'coffee_set', 'palm', 'tree', 'bush', 'rock', 'bench', 'street_lamp', 'tent', 'campfire', 'stall', 'crate', 'jar',
            'goods_shelf', 'cashier', 'car', 'goal', 'espresso', 'lantern', 'fence', 'umbrella', 'boat', 'board', 'tea_tray', 'paper', 'cake', 'phone', 'book', 'gift', 'cup', 'ball']
SET_EXAMPLE = {"kind": "place", "name": "مطبخ", "set": "room", "palette": {"wall": "#2BA8A6", "floor": "#C99B6B", "trim": "#F4EFE6", "accent": "#E0703A", "accent2": "#F2C14E"},
  "wall": {"mat": "plaster", "color": "#2BA8A6"}, "floor": {"mat": "wood", "color": "#C99B6B", "n": 10},
  "features": [{"type": "pool", "x": 0.3, "y": 1.8, "color": "#fff4dc", "power": 1.3}, {"type": "pendant", "x": -0.9, "z": -1.3, "len": 1.9, "color": "#5d6166"},
    {"type": "window", "x": 2.4, "y": 1.1, "w": 1.1, "h": 1.4, "view": "garden"}, {"type": "backsplash", "x": -2.2, "w": 2.4}, {"type": "cabinets", "x": -2.2, "y": 1.8, "w": 2.4}, {"type": "shelf", "x": 0.6, "y": 1.7, "w": 1.0}],
  "dressing": [{"prop": "counter", "x": -2.2, "z": -2.55}, {"prop": "plant", "x": -3.6, "z": -1.6, "s": 1.6}, {"prop": "round_table", "x": 0.6, "z": -1.7}, {"prop": "stool", "x": 1.25, "z": -1.5, "rot": -20}]}
SET_SYS = f"""You are the set designer of a cartoon studio (a stylish clay / stop-motion look: soft light, harmonious saturated colours, simple shapes).
Design ONE place as a small 3D film set. The place is only the architecture and its light; furniture and objects are separate items placed in it ("dressing").
Units are metres, y up; actors stand around x -1.2..1.2, z -0.9..0.6; the camera looks toward -z from z = 5..8 and sees x about -2.8..2.8 at the back wall.
Return JSON {{"spec": {{...}}, "name", "desc" (one short Arabic line), "tags" (Arabic words), "colors"}}. spec fields:
- "set": "room" (walls, floor, ceiling; back wall at z = -2.9, side walls at x = ±5) | "sweep" (an endless curved studio backdrop in one colour) | "outdoor"
- "time": "day" | "golden" | "night" | "inside"
- "palette": {{"wall", "floor", "trim", "accent", "accent2"}}: 2-3 main colours that look great together (teal + terracotta + cream, powder blue tiles, mustard, sage + oak, coral + navy, purple + cyan neon...). Never grey and dull.
- room: "wall": {{"mat": plaster|tiles|brick|stone|mud|wood|stripes|dots|arches, "color", "color2"?, "n"? (tiles per texture), "size"? (metres per texture)}}, "band"?: {{"h": 0.8-1.2, "mat", "color", "rail"}} (a lower wall band),
  "floor": {{"mat": wood|tiles|stone|carpet|concrete|gridmat|checker via tiles kind, "color", "color2"?, "kind"?: "checker"|"subway", "gloss"?: 0-0.6}}
- sweep: "topColor", "floorColor"
- outdoor: "ground": {{"mat": sand|grass|stone|concrete|tiles, "color", "stripes"?}}, "near"?: {{"mat", "color", "w", "d", "z"}} (a paved or grassy strip where actors stand),
  "horizon": [{{"type": dunes|hills|mountains (with "height"), sea, water ("x","z","r"), city, palms, trees, houses, "color", "dist": 6-45}}],
  "buildings"?: [{{"x", "z" (-4..-6), "w", "h", "mat": plaster|mud|stone|brick, "color", "style"?: "najdi", "awning"?: colour, "sign"?: colour, "shutters"?: colour, "frame"?, "door"?, "rot"?}}],
  "sky"?: {{"clouds": 0-10, "sun": [x 0-1024, y 250-400]}}, "field"?: true, "stands"?: {{"dist"}}
- "features" (built into the place, on a "wall": back|left|right; back uses "x", side walls use "z"): window {{x|z, y, w, h, style?: "arch", view: sky|garden|city|sea|desert|night, frame?, curtains?: colour}},
  door {{x, w, h, color}}, frame {{x, y, w, h}} (abstract art), poster, shelf {{x, y, w}}, clock {{x, y}}, backsplash {{x, w, h, color}}, cabinets {{x, y, w, color}}, board {{x, y, w, h, color}},
  neon {{x, y, shape: circle|heart|star|crescent|bolt, size, color}}, arches {{n, w, h, gap, color, trim}}, columns {{n, gap, color}}, pendant {{x, z, len, color}} (hanging lamp),
  rug {{x, z, w, d, pattern: sadu|round|stripes|border, color, color2, round?}}, pool {{x, y, color, power 0.6-1.6}} (the soft light spot on the back wall behind the actors; almost always add one)
- "dressing": separate objects [{{"prop": one of {PROP_IDS}, "x", "z", "rot"?, "s"? (scale), "c"? (main colour), "c2"?}}]; keep x -1..1 with z > -1.5 free for the actors; 3-7 objects.
- "light"?: {{"exposure", "hemi", "key"}} only if needed. "sunDir"?: [x, -y, z] the sunlight direction through windows.
Make it rich but clean, like a frame from a good animated film. Example: {json.dumps(SET_EXAMPLE, ensure_ascii=False)}
{COMMON}"""
FEATURE_TYPES = ('window', 'door', 'frame', 'poster', 'shelf', 'clock', 'backsplash', 'cabinets', 'board', 'neon', 'arches', 'columns', 'pendant', 'rug', 'pool', 'prop')


def clean_set(sp):
    """keep a set spec inside what the builder understands"""
    sp = dict(sp or {}); out = {'kind': 'place', 'name': str(sp.get('name') or '')[:40]}
    out['set'] = sp.get('set') if sp.get('set') in ('room', 'sweep', 'outdoor') else 'room'
    if sp.get('time') in ('day', 'golden', 'night', 'inside'): out['time'] = sp['time']
    pal = sp.get('palette') or {}; out['palette'] = {k: _hex(pal.get(k), d) for k, d in (('wall', '#EFE3CF'), ('floor', '#C9A27A'), ('trim', '#FFFFFF'), ('accent', '#E0703A'), ('accent2', '#2F6F7A'))}
    def surf(d, mats, dflt):
        if not isinstance(d, dict): return None
        o = {'mat': d.get('mat') if d.get('mat') in mats else dflt, 'color': _hex(d.get('color'), out['palette']['wall'])}
        for k in ('color2', 'grout', 'rail'):
            if d.get(k): o[k] = _hex(d.get(k), '#ffffff')
        for k, lo, hi in (('n', 2, 16), ('size', 0.5, 6), ('h', 0.4, 1.6), ('gloss', 0, 0.7), ('w', 1, 60), ('d', 1, 30), ('z', -8, 4)):
            if isinstance(d.get(k), (int, float)): o[k] = max(lo, min(hi, float(d[k])))
        if d.get('kind') in ('checker', 'subway'): o['kind'] = d['kind']
        if d.get('stripes'): o['stripes'] = True
        if d.get('lines') is False: o['lines'] = False
        return o
    M = ('plaster', 'tiles', 'brick', 'stone', 'mud', 'wood', 'stripes', 'dots', 'arches', 'grass', 'sand', 'concrete', 'carpet', 'gridmat')
    for k, dflt in (('wall', 'plaster'), ('floor', 'wood'), ('band', 'plaster'), ('ground', 'sand'), ('near', 'tiles')):
        v = surf(sp.get(k), M, dflt)
        if v: out[k] = v
    for k in ('topColor', 'floorColor'):
        if sp.get(k): out[k] = _hex(sp[k], '#F2B33D')
    num = lambda v, lo, hi, d: max(lo, min(hi, float(v))) if isinstance(v, (int, float)) else d
    feats = []
    for f in (sp.get('features') or [])[:24]:
        if not isinstance(f, dict) or f.get('type') not in FEATURE_TYPES: continue
        g = {'type': f['type']}
        for k, v in f.items():
            if k == 'type': continue
            if isinstance(v, (int, float)) and k in ('x', 'y', 'z', 'w', 'h', 'd', 'len', 'size', 'power', 'angle', 'n', 'gap', 'rot', 's'): g[k] = num(v, -12, 12, 0)
            elif k in ('color', 'color2', 'frame', 'trim', 'curtains') and isinstance(v, str): g[k] = _hex(v, '#ffffff')
            elif k == 'wall' and v in ('back', 'left', 'right'): g[k] = v
            elif k == 'view' and v in ('sky', 'garden', 'city', 'sea', 'desert', 'night'): g[k] = v
            elif k == 'style' and v == 'arch': g[k] = v
            elif k == 'shape' and v in ('circle', 'heart', 'star', 'crescent', 'bolt'): g[k] = v
            elif k == 'pattern' and v in ('sadu', 'round', 'stripes', 'border'): g[k] = v
            elif k in ('round', 'shaft') and isinstance(v, bool): g[k] = v
            elif k == 'prop' and v in PROP_IDS: g[k] = v
            elif k == 'mat' and v in M: g[k] = v
        feats.append(g)
    out['features'] = feats
    hz = []
    for h in (sp.get('horizon') or [])[:6]:
        if isinstance(h, dict) and h.get('type') in ('dunes', 'hills', 'mountains', 'sea', 'water', 'city', 'palms', 'trees', 'houses'):
            hz.append({'type': h['type'], 'color': _hex(h.get('color'), '#8fa7c0'), **{k: num(h.get(k), -60, 60, None) for k in ('dist', 'height', 'x', 'z', 'r', 'scale') if isinstance(h.get(k), (int, float))}})
    if hz or out['set'] == 'outdoor': out['horizon'] = hz
    bl = []
    for b in (sp.get('buildings') or [])[:6]:
        if not isinstance(b, dict): continue
        g = {k: num(b.get(k), -20, 20, 0) for k in ('x', 'z', 'w', 'h', 'rot', 'depth') if isinstance(b.get(k), (int, float))}
        g['mat'] = b.get('mat') if b.get('mat') in ('plaster', 'mud', 'stone', 'brick') else 'plaster'; g['color'] = _hex(b.get('color'), '#E8D5B5')
        for k in ('awning', 'sign', 'shutters', 'frame', 'door'):
            if b.get(k): g[k] = _hex(b[k], '#ffffff')
        if b.get('style') == 'najdi': g['style'] = 'najdi'
        if b.get('ac'): g['ac'] = True
        bl.append(g)
    if bl: out['buildings'] = bl
    if isinstance(sp.get('sky'), dict): out['sky'] = {k: v for k, v in sp['sky'].items() if k in ('clouds', 'sun', 'top', 'mid', 'bottom')}
    if sp.get('field'): out['field'] = True
    if isinstance(sp.get('stands'), dict): out['stands'] = {'dist': num(sp['stands'].get('dist'), 8, 30, 15), 'color': _hex(sp['stands'].get('color'), '#39404e')}
    if isinstance(sp.get('light'), dict): out['light'] = {k: v for k, v in sp['light'].items() if k in ('exposure', 'hemi', 'key', 'hemiSky', 'keyColor', 'charRim', 'charBounce')}
    if isinstance(sp.get('sunDir'), list) and len(sp['sunDir']) == 3: out['sunDir'] = [num(v, -2, 2, 0) for v in sp['sunDir']]
    for k in ('w', 'd', 'h', 'back', 'shaft'):
        if isinstance(sp.get(k), (int, float)): out[k] = float(sp[k])
    dr = []
    for d in (sp.get('dressing') or [])[:12]:
        if not isinstance(d, dict): continue
        if d.get('prop') in PROP_IDS or d.get('item'):
            g = {('prop' if d.get('prop') in PROP_IDS else 'item'): d.get('prop') if d.get('prop') in PROP_IDS else str(d['item'])}
            for k in ('x', 'z', 'rot', 's', 'y'):
                if isinstance(d.get(k), (int, float)): g[k] = num(d[k], -12, 12, 0)
            for k in ('c', 'c2', 'c3'):
                if d.get(k): g[k] = _hex(d[k], '#ffffff')
            dr.append(g)
    out['dressing'] = dr
    return out


# ---------------------------------------------------------------- library on disk and in git
def lib():
    L = store.load(LIB, None) or {}
    L.setdefault('items', []); return L


def _latest_lib():
    """studio.json as it is on GitHub now (the app may have added items while we worked)."""
    if os.environ.get('GITHUB_ACTIONS') != 'true': return lib()
    try:
        with store.FETCH_LOCK:
            store._git('fetch', '-q', '--depth=1', 'origin', 'main')
        txt = store._git('show', 'FETCH_HEAD:data/studio.json', check=False).stdout
        L = json.loads(txt) if txt.strip() else {}
        L.setdefault('items', []); return L
    except Exception as e:
        print('could not read the latest studio.json:', e); return lib()


def save_item(item, extra_paths=()):
    """Merge one item into the newest studio.json and push it with its files at once."""
    for attempt in range(4):
        L = _latest_lib(); items = [x for x in L['items'] if x.get('id') != item['id']]
        items.append(item); L['items'] = items; store.save(LIB, L)
        if os.environ.get('GITHUB_ACTIONS') != 'true': return
        paths = ['data/studio.json'] + [p for p in extra_paths if os.path.exists(os.path.join(store.ROOT, p))]
        store._git('add', '-A', *paths)
        if store._git('diff', '--cached', '--quiet', check=False).returncode == 0: return
        store._git('-c', 'user.name=rukn-bot', '-c', 'user.email=bot@users.noreply.github.com', 'commit', '-q', '-m', f"studio: {item.get('name', item['id'])}")
        if store._git('pull', '-q', '--rebase', '--autostash', '-X', 'theirs', 'origin', 'main', check=False).returncode == 0 and \
                store._git('push', '-q', 'origin', 'HEAD:main', check=False).returncode == 0:
            return
        store._git('rebase', '--abort', check=False); time.sleep(4 + 3 * attempt)
    raise RuntimeError('ما قدرت أحفظ في الاستوديو (GitHub مشغول)، جرّب مرة ثانية')


def get_item(iid):
    it = next((x for x in _latest_lib()['items'] if x.get('id') == iid), None)
    if not it: raise RuntimeError('ما لقيت هذا العنصر في الاستوديو')
    return it


def _set(item, **kw):
    item.update(kw); item['updated'] = store.now_iso(); save_item(item)


# ---------------------------------------------------------------- pictures
def to_jpeg(src, dst, long_side=1568):
    im = cv2.imread(src, cv2.IMREAD_UNCHANGED)
    if im is None: raise RuntimeError('ما قدرت أفتح الصورة ' + os.path.basename(src))
    if im.ndim == 2: im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 4:   # transparent sheet: put it on white
        a = im[:, :, 3:4].astype(np.float32) / 255; im = (im[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
    h, w = im.shape[:2]; k = min(1.0, long_side / max(h, w))
    if k < 1: im = cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(dst, im, [cv2.IMWRITE_JPEG_QUALITY, 90]); return dst


def cartoon_photo(src, dst, width=2048):
    """Paint a photo like a cartoon background: flat colours, soft edges, warm ink lines."""
    im = cv2.imread(src)
    h, w = im.shape[:2]; k = width / w; im = cv2.resize(im, (width, round(h * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    small = cv2.resize(im, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    for _ in range(4): small = cv2.bilateralFilter(small, 9, 40, 9)
    Z = small.reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0)
    _, lab, cen = cv2.kmeans(Z[::7].copy(), 14, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    d = ((Z[:, None, :] - cen[None, :, :]) ** 2).sum(-1); q = cen[d.argmin(1)].reshape(small.shape).astype(np.uint8)
    q = cv2.resize(q, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_LINEAR)
    q = cv2.addWeighted(q, 0.82, cv2.bilateralFilter(im, 7, 50, 7), 0.18, 0)
    hsv = cv2.cvtColor(q, cv2.COLOR_BGR2HSV); hsv[:, :, 1] = cv2.add(hsv[:, :, 1], 22); q = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    g = cv2.medianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), 7)
    edges = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 11, 6)
    edges = cv2.morphologyEx(edges, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ink = np.full_like(q, (20, 24, 40)); m = (edges < 128)[:, :, None]
    out = np.where(m, cv2.addWeighted(q, 0.35, ink, 0.65, 0), q)
    cv2.imwrite(dst, out, [cv2.IMWRITE_JPEG_QUALITY, 88]); return dst


# ---------------------------------------------------------------- the builder page (headless Chromium)
def build_models(job):
    """job = {kind, spec, backdrop?}; returns dict of data URLs / base64 from engine/studio3d/build.html"""
    from .toon3d import ensure_browser, ARGS
    ensure_browser()
    from playwright.sync_api import sync_playwright
    import http.server, threading, functools
    H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WEB); H.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=ARGS)
            pg = b.new_page(viewport={'width': 800, 'height': 600})
            errs = []; pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: print('page:', m.text) if m.type == 'error' else None)
            pg.add_init_script('window.JOB = ' + json.dumps(job, ensure_ascii=False) + ';')
            pg.goto(f'http://127.0.0.1:{srv.server_port}/build.html')
            pg.wait_for_function('window.RESULT || window.FAIL', timeout=240000)
            fail = pg.evaluate('window.FAIL || null')
            if fail: raise RuntimeError('البنّاء: ' + str(fail)[:300])
            res = pg.evaluate('window.RESULT'); b.close()
            return res
    finally:
        srv.shutdown()


def _write_data_url(d, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f: f.write(base64.b64decode(d.split(',', 1)[1] if d.startswith('data:') else d))
    return path


# ---------------------------------------------------------------- Claude
def _settings():
    s = dict(store.settings()); s['claude_model'] = s.get('studio_model') or VISION_MODEL; s['llm_provider'] = 'claude'
    return s


def _ask(system, text, images=(), max_tokens=7000, pro=False):
    if not os.environ.get('ANTHROPIC_API_KEY'):
        raise RuntimeError('الاستوديو يحتاج مفتاح Claude (ANTHROPIC_API_KEY) في أسرار GitHub عشان يقرأ الصور')
    st = _settings()
    if pro: st['claude_model'] = st.get('studio_pro_model') or VISION_MODEL
    r = ai.chat(system, text, st, max_tokens=max_tokens, images=list(images), json_mode=True)
    if isinstance(r, dict) and r.get('refuse'):
        raise RuntimeError(str(r['refuse'])[:200])
    return r


def _hex(v, d):
    v = str(v or '').strip()
    return v if re.fullmatch(r'#[0-9a-fA-F]{6}', v) else d


def clean_char(spec):
    """Keep only known keys and options so a model mistake never breaks the builder."""
    s = spec if isinstance(spec, dict) else {}
    pick = lambda v, opts, d: v if v in opts else d
    out = {}
    b = s.get('body') or {}; num = lambda v, lo, hi, d: max(lo, min(hi, float(v))) if isinstance(v, (int, float)) else d
    out['body'] = {'height': num(b.get('height'), 0.8, 2.0, 1.25), 'head': num(b.get('head'), 0.8, 1.75, 1.0), 'build': num(b.get('build'), 0.75, 1.45, 1.0),
                   'legs': num(b.get('legs'), 0.55, 1.25, 1.0), 'limbs': num(b.get('limbs'), 0.8, 1.6, 1.0), 'arms': num(b.get('arms'), 0.85, 1.15, 1.0), 'belly': num(b.get('belly'), 0, 1, 0), 'armsOut': num(b.get('armsOut'), 0, 45, 0)}
    out['species'] = pick(s.get('species'), OPT['species'], 'human')
    out['style'] = 'vinyl' if s.get('style') == 'vinyl' else 'toon'
    an = s.get('animal') or {}
    if out['species'] != 'human':
        out['animal'] = {'muzzle': _hex(an.get('muzzle'), '#F3E3CF'), 'nose': _hex(an.get('nose'), '#E58C9A'), 'whiskers': an.get('whiskers') is not False,
                         'stripes': bool(an.get('stripes')), 'stripe': _hex(an.get('stripe'), '#8a4b1c')}
    if 'skin' in s: out['skin'] = _hex(s.get('skin'), '#C48A5C')
    if 'ears' in s: out['ears'] = num(s.get('ears'), 0.9, 2.1, 1.4)
    f = s.get('face') or {}
    out['face'] = {'eyes': pick(f.get('eyes'), OPT['eyes'], 'round'), 'eye': _hex(f.get('eye'), '#140c08'), 'brows': pick(f.get('brows'), OPT['brows'], 'thick'),
                   'nose': pick(f.get('nose'), OPT['nose'], 'button'), 'lashes': bool(f.get('lashes')), 'blush': bool(f.get('blush')), 'freckles': bool(f.get('freckles'))}
    h = s.get('hair') or {}
    out['hair'] = {'style': pick(h.get('style'), OPT['hair'], 'short'), 'color': _hex(h.get('color'), '#2A221C'), 'fade': h.get('fade') is not False}
    t = s.get('top') or {}
    out['top'] = {'type': pick(t.get('type'), OPT['top'], 'tee'), 'color': _hex(t.get('color'), '#D8C2A6'), 'color2': _hex(t.get('color2'), '#2a1d16'),
                  'print': pick(t.get('print'), OPT['print'], 'none'), 'sleeves': pick(t.get('sleeves'), OPT['sleeves'], 'short')}
    bt = s.get('bottom') or {}
    out['bottom'] = {'type': pick(bt.get('type'), OPT['bottom'], 'joggers'), 'color': _hex(bt.get('color'), '#2C2825'), 'cuffs': bt.get('cuffs') is not False}
    so = s.get('socks') or {}
    out['socks'] = {'color': _hex(so.get('color'), '#F3F0EA'), 'stripe': _hex(so.get('stripe'), '') if so.get('stripe') else ''}
    sh = s.get('shoes') or {}
    out['shoes'] = {'type': pick(sh.get('type'), OPT['shoes'], 'sneakers'), 'color': _hex(sh.get('color'), '#EBE1D7'), 'trim': _hex(sh.get('trim'), '#1B1B1D'), 'sole': _hex(sh.get('sole'), '#E8DCC8')}
    hw = s.get('headwear') or {}
    out['headwear'] = {'type': pick(hw.get('type'), OPT['headwear'], 'none'), 'color': _hex(hw.get('color'), '#ffffff'), 'color2': _hex(hw.get('color2'), '#1a1418')}
    ex = s.get('extras') or {}
    out['extras'] = {k: bool(ex.get(k)) for k in ('chain', 'mustache', 'watch', 'backpack', 'earring')}
    g = ex.get('glasses'); out['extras']['glasses'] = g if g in OPT['glasses'] else ('round' if g is True else 'none')
    out['extras']['glassesColor'] = _hex(ex.get('glassesColor'), '#C9CCD1')
    out['extras']['beard'] = pick(ex.get('beard'), OPT['beard'], 'none')
    if out['top']['type'] in ('thobe', 'abaya', 'dress'): out['bottom']['type'] = 'none'
    # custom work from the pro build
    if s.get('addons') and clean_parts_ok(s['addons']):
        out['addons'] = [dict(p, node=p['node'] if p.get('node') in NODES else 'spine') for p in clean_parts(s['addons'], 60, keep=('node',))]
    if s.get('hide'): out['hide'] = [h for h in s['hide'] if h in HIDEABLE]
    if s.get('faceMarks'): out['faceMarks'] = clean_shapes(s['faceMarks'])
    if out['top']['print'] == 'custom':
        shapes = clean_shapes(t.get('printShapes'))
        if shapes: out['top']['printShapes'] = shapes
        else: out['top']['print'] = 'none'
    if s.get('name'): out['name'] = str(s['name'])[:40]
    if s.get('mood') in MOODS: out['mood'] = s['mood']
    if s.get('pose') in MOVES_OK: out['pose'] = s['pose']
    return out


def clean_shapes(lst, limit=60):
    out = []
    num = lambda v: isinstance(v, (int, float))
    pt = lambda q: isinstance(q, list) and len(q) >= 2 and num(q[0]) and num(q[1])
    for d in (lst or [])[:limit]:
        if not isinstance(d, dict) or d.get('type') not in ('circle', 'ellipse', 'line', 'poly'): continue
        q = {'type': d['type'], 'color': _hex(d.get('color'), '#000000')}
        if pt(d.get('c')): q['c'] = [round(float(d['c'][0]), 4), round(float(d['c'][1]), 4)]
        if isinstance(d.get('pts'), list): q['pts'] = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in d['pts'][:40] if pt(p)]
        for k in ('r', 'rx', 'ry', 'rot', 'w'):
            if num(d.get(k)): q[k] = float(d[k])
        if d.get('fill') is False: q['fill'] = False
        if d.get('stroke'): q['stroke'] = _hex(d.get('stroke'), q['color'])
        if ('c' in q) or len(q.get('pts', [])) >= 2: out.append(q)
    return out


SHAPE_SET = {'box', 'rbox', 'cylinder', 'cone', 'sphere', 'ellipsoid', 'torus', 'capsule', 'lathe', 'tube'}


def clean_parts_ok(parts):
    return any(isinstance(p, dict) and p.get('shape') in SHAPE_SET for p in (parts or []))


def clean_parts(parts, limit=60, keep=()):
    out = []
    for p in (parts or [])[:limit]:
        if not isinstance(p, dict) or p.get('shape') not in SHAPE_SET: continue
        q = {'shape': p['shape'], 'color': _hex(p.get('color'), '#999999')}
        for k in ('name', 'parent', 'texture') + tuple(keep):
            if isinstance(p.get(k), str): q[k] = p[k][:40]
        for k in ('size', 'pos', 'rot', 'scale'):
            v = p.get(k)
            if isinstance(v, list) and all(isinstance(x, (int, float)) for x in v): q[k] = [round(float(x), 4) for x in v[:3]]
        for k in ('profile', 'path'):
            v = p.get(k)
            if isinstance(v, list): q[k] = [[float(c) for c in pt[:3]] for pt in v[:40] if isinstance(pt, list) and all(isinstance(c, (int, float)) for c in pt)]
        for k in ('round', 'arc'):
            if isinstance(p.get(k), (int, float)): q[k] = float(p[k])
        out.append(q)
    if not out: raise RuntimeError('ما طلع شكل يتبنى من الصورة، جرّب صورة أوضح')
    return out


def _meta(item, r):
    if isinstance(r.get('bio'), dict) and not item.get('bio'):
        b = r['bio']; item['bio'] = {k: (str(b[k])[:300] if not isinstance(b[k], list) else [str(h)[:200] for h in b[k][:4]]) for k in ('age', 'type', 'personality', 'story', 'catchphrase', 'likes', 'fears', 'hooks') if b.get(k)}
    if re.fullmatch(r'[\s0-9a-fA-F_\-]{6,}|(?:img|image|photo|screenshot|pxl|dsc|wa)[\s0-9_\-]*', str(item.get('name') or ''), re.I): item['name'] = ''
    for k in ('name', 'desc'):
        if r.get(k) and not str(item.get(k) or '').strip(): item[k] = str(r[k])[:120]
    if r.get('tags') and not item.get('tags'): item['tags'] = [str(t)[:24] for t in r['tags'][:8]]
    if r.get('colors') and not item.get('colors'):
        item['colors'] = [{'c': _hex(c.get('c'), '#888888'), 'n': str(c.get('n', ''))[:40]} for c in r['colors'][:8] if isinstance(c, dict)]


# ---------------------------------------------------------------- building one item
def _pictures(item):
    """the item's own pictures (sheet / photo), newest first, ignoring what the builder made"""
    made = {'thumb.jpg', 'sheet.jpg', 'preview_tall.jpg', 'preview_wide.jpg', 'backdrop.jpg'}
    out = []
    for f in item.get('files') or []:
        p = os.path.join(store.ROOT, f.get('path', ''))
        if re.search(r'\.(png|jpe?g|webp)$', f.get('name', ''), re.I) and f.get('name') not in made and os.path.exists(p): out.append(p)
    return out


def _text_of(item):
    return f"Name: {item.get('name', '')}\nDescription: {item.get('desc', '')}\nTags: {', '.join(item.get('tags') or [])}\nColours given by the owner: {json.dumps(item.get('colors') or [], ensure_ascii=False)}"


def _holy(item):
    text = ' '.join([item.get('name', ''), item.get('desc', ''), ' '.join(item.get('tags') or [])])
    return reverence.mentions(text) or reverence.identity(item.get('name', '')) or bool(re.search(
        r'(?:نبي|رسول|الرسول|النبي|صحاب|صحابي|ملك من الملائكة|ملاك|جبريل|ميكائيل|عليه السلام|رضي الله)', text))


def _merge(a, b):
    """b over a, recursively for dicts; lists and values from b replace"""
    if not isinstance(a, dict) or not isinstance(b, dict): return b
    out = dict(a)
    for k, v in b.items(): out[k] = _merge(a.get(k), v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


def refine(kind, spec, pics, item, tmp, rounds=3):
    """the pro build: render, let Claude compare with the design and fix, a few rounds (like modelling by eye)"""
    notes = []
    for rnd in range(rounds):
        print(f'pro build round {rnd + 1}/{rounds}', flush=True)
        res = build_models({'kind': kind, 'spec': spec, 'preview': True})
        cur = _write_data_url(res['sheet'], os.path.join(tmp, f'round{rnd}.jpg')); to_jpeg(cur, cur)
        info = json.dumps(res.get('info') or {}, ensure_ascii=False)
        head = f"{_text_of(item)}\nRound {rnd + 1} of {rounds}." + ('' if pics else '\nThere is no design picture: judge against the description.')
        if kind == 'char':
            r = _ask(PRO_CHAR_SYS, f"{head}\nJoints and base parts: {info}\nCurrent settings: {json.dumps(spec, ensure_ascii=False)}", list(pics) + [cur], 14000, pro=True)
            new = clean_char(_merge(spec, r.get('spec') or {}))
            if 'addons' not in (r.get('spec') or {}) and spec.get('addons'): new['addons'] = spec['addons']
        else:
            r = _ask(PRO_OBJ_SYS, f"{head}\nSize now: {info}\nCurrent: {json.dumps({'height': spec['height'], 'parts': spec['parts']}, ensure_ascii=False)}", list(pics) + [cur], 14000, pro=True)
            new = dict(spec, height=float(r.get('height') or spec['height']), parts=clean_parts(r['parts'])) if clean_parts_ok(r.get('parts')) else spec
        if r.get('notes'): notes.append(str(r['notes'])[:140])
        spec = new
        if r.get('done'): break
    return spec, notes


def build(iid, quiet=False, pro=None):
    item = get_item(iid); kind = item.get('kind', 'char')
    pro = bool(item.get('pro')) if pro is None else pro
    if kind == 'face': raise RuntimeError('التعابير تنحفظ كمرجع، ما تتحول لمجسم')
    if kind in ('char', 'outfit') and _holy(item):
        _set(item, status='fix', error='ما نرسم الأنبياء والرسل والصحابة والملائكة كأشخاص. في الحلقات يظهرون نور فقط.')
        raise RuntimeError('ما نرسم الأنبياء والرسل والصحابة والملائكة كأشخاص')
    _set(item, status='building', error='')
    tmp = tempfile.mkdtemp(prefix='studio-'); folder = f"studio/{kind}/{iid}"; absf = os.path.join(store.ROOT, folder)
    try:
        pics = [to_jpeg(p, os.path.join(tmp, f'in{i}.jpg')) for i, p in enumerate(_pictures(item)[:3])]
        hint = _text_of(item) + ('\nThe pictures show the design.' if pics else '\nThere is no picture: design it from the text, in a friendly Gulf cartoon style.')
        job = {'kind': kind}
        if kind == 'char':
            r = _ask(CHAR_SYS, hint, pics); spec = clean_char(r.get('spec') or r); job['spec'] = spec
        elif kind == 'outfit':
            r = _ask(OUTFIT_SYS, hint, pics); spec = clean_char(r.get('spec') or r)
            spec = {k: spec[k] for k in ('top', 'bottom', 'socks', 'shoes', 'headwear', 'extras')}; job['spec'] = spec
        elif kind in ('prop', 'animal'):
            r = _ask(OBJ_SYS, hint, pics); spec = {'kind': kind, 'name': item.get('name', ''), 'height': float(r.get('height') or 1), 'parts': clean_parts(r.get('parts'))}; job['spec'] = spec
        elif kind == 'place':
            # a 3D film set; a photo (if any) is only the inspiration for the layout and the colours, never pasted in
            r = _ask(SET_SYS, hint + ('\nThe photo is the inspiration: keep its kind of place, layout and colours, as a clean stylish set.' if pics else ''), pics[:1])
            spec = clean_set(dict(r.get('spec') or r, name=item.get('name', ''))); job['spec'] = spec
        else:
            raise RuntimeError('نوع غير معروف: ' + kind)
        _meta(item, r)
        if kind == 'char': job['exprs'] = faces_for(item.get('bio'))
        notes = []
        if pro and kind in ('char', 'prop', 'animal'):
            spec, notes = refine(kind, spec, pics, item, tmp)
            job['spec'] = spec
        res = build_models(job)
        os.makedirs(absf, exist_ok=True)
        new = {}
        for key, name in (('glb', 'model.glb'), ('sheet', 'sheet.jpg'), ('thumb', 'thumb.jpg'), ('tall', 'preview_tall.jpg'), ('wide', 'preview_wide.jpg')):
            if res.get(key): _write_data_url(res[key], os.path.join(absf, name)); new[name] = f'{folder}/{name}'
        if kind == 'place' and spec.get('backdrop'): new['backdrop.jpg'] = f'{folder}/backdrop.jpg'
        with open(os.path.join(absf, 'spec.json'), 'w', encoding='utf-8') as f: json.dump(spec, f, ensure_ascii=False, indent=1)
        new['spec.json'] = f'{folder}/spec.json'
        files = [f for f in (item.get('files') or []) if f.get('name') not in new]
        for name, path in new.items(): files.append({'name': name, 'path': path, 'size': os.path.getsize(os.path.join(store.ROOT, path)), 'auto': True})
        item.update(files=files, status='ready', spec_path=f'{folder}/spec.json', thumb=new.get('thumb.jpg', ''), built=store.now_iso(), engine='studio3d', error='',
                    mode='pro' if pro and kind in ('char', 'prop', 'animal') else 'quick', pro_notes=notes)
        item['updated'] = store.now_iso()
        save_item(item, extra_paths=[folder])
        if not quiet: notify('صار جاهز في الاستوديو ✨', f"{KIND_AR.get(kind, '')}: {item.get('name', '')}" + (' (بناء احترافي)' if item.get('mode') == 'pro' else ''), None, tags='art')
        return item
    except Exception as e:
        try:
            item = get_item(iid); _set(item, status='fix', error=str(e)[:240])
        except Exception: pass
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build_queued():
    """bulk import: build everything waiting, one after another; one failure doesn't stop the rest"""
    todo = [x['id'] for x in _latest_lib()['items'] if x.get('status') == 'queued']
    ok, bad = 0, []
    for i, iid in enumerate(todo):
        print(f'studio {i + 1}/{len(todo)}: {iid}', flush=True)
        try:
            it = get_item(iid)
            if it.get('status') != 'queued': continue
            (fetch if it.get('source_wanted') == 'web' and not _pictures(it) and it.get('kind') in ('prop', 'animal') else build)(iid, quiet=True); ok += 1
        except Exception as e:
            print('failed:', iid, e); bad.append(iid)
    notify('خلص الاستيراد في الاستوديو', f'جاهز {ok}' + (f' · يحتاج تعديل {len(bad)}' if bad else ''), None, tags='art')
    if todo and not ok: raise RuntimeError('ما انبنى ولا عنصر، شوف سبب الخطأ تحت كل عنصر')


# ---------------------------------------------------------------- free pictures from the internet
def _translate(item):
    s = dict(store.settings()); s['llm_provider'] = 'claude' if os.environ.get('ANTHROPIC_API_KEY') else s.get('llm_provider', 'groq')
    r = ai.chat('You prepare image searches for a cartoon studio. Answer JSON only.',
                f"""Item kind: {item.get('kind')}. Name: {item.get('name')}. Description: {item.get('desc', '')}.
Give {{"q": "short English search query for a clear photo of exactly this thing (single object, plain view)", "q2": "a broader English query",
"refuse": "Arabic reason, only if it is a famous copyrighted character, a brand logo, or a real person"}}.""", s, max_tokens=300)
    if r.get('refuse'): raise RuntimeError(str(r['refuse'])[:200])
    return [q for q in (r.get('q'), r.get('q2'), item.get('name')) if q]


def web_images(query, n=8):
    """free-licensed photos: Openverse first, then Wikimedia Commons; each with its licence and author"""
    out = []
    try:
        r = requests.get('https://api.openverse.org/v1/images/', params={'q': query, 'page_size': 20, 'license_type': 'all-cc', 'mature': 'false', 'size': 'medium,large'}, headers=UA, timeout=30)
        if r.ok:
            for it in r.json().get('results', []):
                out.append({'url': it.get('url'), 'thumb': it.get('thumbnail') or it.get('url'), 'title': it.get('title') or '', 'creator': it.get('creator') or '',
                            'license': ' '.join(x for x in [(it.get('license') or '').upper(), it.get('license_version') or ''] if x), 'page': it.get('foreign_landing_url') or it.get('url'), 'from': 'Openverse'})
        else: print('openverse', r.status_code, r.text[:200])
    except Exception as e: print('openverse failed:', e)
    if len(out) < n:
        try:
            r = requests.get('https://commons.wikimedia.org/w/api.php', headers=UA, timeout=30, params={
                'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': query + ' filetype:bitmap', 'gsrnamespace': 6, 'gsrlimit': 15,
                'prop': 'imageinfo', 'iiprop': 'url|extmetadata', 'iiurlwidth': 1024})
            for pg in (r.json().get('query', {}).get('pages', {}) or {}).values():
                ii = (pg.get('imageinfo') or [{}])[0]; md = ii.get('extmetadata') or {}
                strip = lambda v: re.sub('<[^>]+>', '', str((md.get(v) or {}).get('value', '')))[:120]
                out.append({'url': ii.get('url'), 'thumb': ii.get('thumburl') or ii.get('url'), 'title': pg.get('title', '').replace('File:', ''), 'creator': strip('Artist'),
                            'license': strip('LicenseShortName'), 'page': ii.get('descriptionurl') or '', 'from': 'Wikimedia Commons'})
        except Exception as e: print('commons failed:', e)
    return [x for x in out if x.get('thumb')][:n]


def fetch(iid, quiet=False):
    item = get_item(iid); kind = item.get('kind', 'prop')
    if kind in ('char', 'outfit'):   # people are designed from the description, never from photos of real people
        return build(iid, quiet)
    _set(item, status='building', error='')
    tmp = tempfile.mkdtemp(prefix='web-')
    try:
        cands = []
        for q in ([item['q']] if item.get('q') else []) + _translate(item):
            cands = web_images(q)
            if len(cands) >= 3: break
        if not cands: raise RuntimeError('ما لقيت صورة مجانية لهذا الشي في النت. ارفع صورة بنفسك')
        files = []
        for c in cands[:8]:
            try:
                r = requests.get(c['thumb'], headers=UA, timeout=30)
                if not r.ok or len(r.content) < 3000: continue
                p = os.path.join(tmp, f'c{len(files)}.img'); open(p, 'wb').write(r.content)
                files.append((to_jpeg(p, p + '.jpg', 800), c))
                if len(files) >= 4: break
            except Exception as e: print('download failed:', e)
        if not files: raise RuntimeError('الصور اللي لقيتها ما نزلت، جرّب مرة ثانية')
        pick = _ask('You choose reference photos for a cartoon modeller. Answer JSON only.',
                    f"These are candidate photos numbered 0..{len(files) - 1} for: {item.get('name')} ({item.get('desc', '')}). "
                    'Pick the one that shows exactly this thing most clearly and completely (prefer a single subject, side or three-quarter view, '
                    'no people as the subject, no logos, no text). Answer {"pick": number, "ok": true} or {"ok": false} if none fits.', [f for f, _ in files], 300)
        if not pick.get('ok', True): raise RuntimeError('الصور اللي لقيتها ما تطابق الوصف، اكتب وصف أوضح أو ارفع صورة')
        i = int(pick.get('pick') or 0) if str(pick.get('pick', '0')).isdigit() else 0; i = max(0, min(len(files) - 1, i))
        src, c = files[i]
        # keep the full-size picture for places (backdrop); objects only need the thumbnail
        if kind == 'place' and c.get('url'):
            try:
                r = requests.get(c['url'], headers=UA, timeout=60)
                if r.ok and len(r.content) > 20000: p = os.path.join(tmp, 'full.img'); open(p, 'wb').write(r.content); src = to_jpeg(p, p + '.jpg', 2400)
            except Exception as e: print('full picture failed, using the preview:', e)
        folder = f'studio/{kind}/{iid}'; dst = os.path.join(store.ROOT, folder, 'ref.jpg'); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy(src, dst)
        item = get_item(iid)
        item['files'] = [f for f in (item.get('files') or []) if f.get('name') != 'ref.jpg'] + [{'name': 'ref.jpg', 'path': f'{folder}/ref.jpg', 'size': os.path.getsize(dst)}]
        item['source'] = {k: c.get(k, '') for k in ('title', 'creator', 'license', 'page', 'from')}
        save_item(item, extra_paths=[folder])
        return build(iid, quiet)
    except Exception as e:
        try: _set(get_item(iid), status='fix', error=str(e)[:240])
        except Exception: pass
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the starter library (one JSON pack → many items)
def save_items(items, paths, msg):
    """merge many items at once and push them with their files"""
    for attempt in range(4):
        L = _latest_lib(); ids = {x['id'] for x in items}
        L['items'] = [x for x in L['items'] if x.get('id') not in ids] + items
        if getattr(save_items, 'names', None): L['names'] = save_items.names
        store.save(LIB, L)
        if os.environ.get('GITHUB_ACTIONS') != 'true': return
        store._git('add', '-A', 'data/studio.json', *[p for p in paths if os.path.exists(os.path.join(store.ROOT, p))])
        if store._git('diff', '--cached', '--quiet', check=False).returncode == 0: return
        store._git('-c', 'user.name=rukn-bot', '-c', 'user.email=bot@users.noreply.github.com', 'commit', '-q', '-m', msg)
        if store._git('pull', '-q', '--rebase', '--autostash', '-X', 'theirs', 'origin', 'main', check=False).returncode == 0 and \
                store._git('push', '-q', 'origin', 'HEAD:main', check=False).returncode == 0:
            return
        store._git('rebase', '--abort', check=False); time.sleep(4 + 3 * attempt)
    raise RuntimeError('ما قدرت أحفظ المكتبة (GitHub مشغول)، جرّب مرة ثانية')


def import_pack(path='data/library/starter.json'):
    """Build a whole library pack written ahead of time: characters, outfits, objects, animals, faces and moves are built
    here for free (no AI); places are fetched from the internet afterwards (Claude picks the photo and designs the set)."""
    full = os.path.join(store.ROOT, path)
    pack = store.load(full, None)
    if not pack: raise RuntimeError('ما لقيت ملف المكتبة: ' + path)
    have = {x['id'] for x in _latest_lib()['items']}
    if pack.get('names'): save_items.names = pack['names']
    todo = [x for x in pack.get('items', []) if x.get('id') and (x['id'] not in have or pack.get('replace'))]
    print(f'library: {len(todo)} new of {len(pack.get("items", []))}', flush=True)
    batch, paths, done, places, bad = [], [], 0, [], []
    for i, x in enumerate(todo):
        kind = x.get('kind'); folder = f"studio/{kind}/{x['id']}"; absf = os.path.join(store.ROOT, folder)
        it = {k: v for k, v in x.items() if k not in ('spec',)}
        it.setdefault('tags', []); it.setdefault('colors', []); it['files'] = []; it['created'] = it['updated'] = store.now_iso(); it['library'] = pack.get('name', 'starter')
        try:
            if kind == 'place' and not (x.get('spec') or {}).get('set'):
                it['status'] = 'queued'; places.append(x['id'])
            elif kind == 'story':
                it['status'] = 'ready'
            else:
                job = {'kind': kind, 'spec': x.get('spec') or {}}
                if kind == 'char': job['spec'] = clean_char(job['spec']); job['exprs'] = faces_for(x.get('bio'))
                elif kind == 'outfit': job['spec'] = {k: v for k, v in clean_char(job['spec']).items() if k in ('top', 'bottom', 'socks', 'shoes', 'headwear', 'extras')}
                elif kind in ('prop', 'animal') and (x.get('spec') or {}).get('builtin'): job['spec'] = {'kind': kind, 'name': x.get('name', ''), 'builtin': x['spec']['builtin'], 'style': 'clay', **{k: x['spec'][k] for k in ('c', 'c2', 'c3') if x['spec'].get(k)}}
                elif kind in ('prop', 'animal'): job['spec'] = {'kind': kind, 'name': x.get('name', ''), 'height': float((x.get('spec') or {}).get('height') or 1), 'parts': clean_parts((x.get('spec') or {}).get('parts'))}
                elif kind == 'place': job['spec'] = clean_set(dict(x['spec'], name=x.get('name', '')))
                elif kind == 'motion': job.update(move=x.get('move', 'idle'), expr=x.get('expr', 'neutral'), spec=clean_char(job['spec']) if job['spec'] else {})
                elif kind == 'face': job.update(expr=x.get('expr', 'neutral'), spec=clean_char(job['spec']) if job['spec'] else {})
                res = build_models(job); os.makedirs(absf, exist_ok=True)
                for key, name in (('glb', 'model.glb'), ('sheet', 'sheet.jpg'), ('thumb', 'thumb.jpg'), ('tall', 'preview_tall.jpg'), ('wide', 'preview_wide.jpg')):
                    if res.get(key):
                        _write_data_url(res[key], os.path.join(absf, name)); it['files'].append({'name': name, 'path': f'{folder}/{name}', 'size': os.path.getsize(os.path.join(absf, name)), 'auto': True})
                if kind in ('char', 'outfit', 'prop', 'animal', 'place'):
                    with open(os.path.join(absf, 'spec.json'), 'w', encoding='utf-8') as f: json.dump(job['spec'], f, ensure_ascii=False, indent=1)
                    it['files'].append({'name': 'spec.json', 'path': f'{folder}/spec.json', 'size': os.path.getsize(os.path.join(absf, 'spec.json')), 'auto': True}); it['spec_path'] = f'{folder}/spec.json'
                it.update(status='ready', thumb=f'{folder}/thumb.jpg' if res.get('thumb') else '', engine='library', built=store.now_iso())
                paths.append(folder); done += 1
        except Exception as e:
            print('library item failed:', x.get('id'), e); it.update(status='fix', error=str(e)[:200]); bad.append(x['id'])
        batch.append(it)
        if len(batch) >= 20 or i == len(todo) - 1:
            print(f'library: saving {i + 1}/{len(todo)}', flush=True)
            save_items(batch, paths, f"studio library: {i + 1}/{len(todo)}"); batch, paths = [], []
    if os.environ.get('ELEVEN_API_KEY'):
        try: voices_all()
        except Exception as e: print('voices skipped:', e)
    notify('المكتبة انضافت للاستوديو 📚', f'انبنى {done} عنصر' + (f'، و{len(places)} مكان يجيبها من النت الحين' if places else '') + (f' · يحتاج تعديل {len(bad)}' if bad else ''), None, tags='books')
    ok = 0
    for pid in places:   # places without a ready design last: Claude designs each set
        try: build(pid, quiet=True); ok += 1
        except Exception as e: print('place failed:', pid, e)
    if places: notify('الأماكن جاهزة في الاستوديو 🏙️', f'جاهز {ok} من {len(places)}', None, tags='art')


def redraw(kinds=None):
    """draw every ready item again from its saved design (after the builder improves: hair, shoes, eyes, places); free, no AI"""
    kinds = set(kinds or ('char', 'outfit', 'prop', 'animal', 'place', 'motion', 'face'))
    items = [x for x in _latest_lib()['items'] if x.get('status') == 'ready' and x.get('kind') in kinds]
    stories = {}
    batch, paths, done, bad = [], [], 0, 0
    for i, it in enumerate(items):
        kind = it['kind']; folder = f"studio/{kind}/{it['id']}"; absf = os.path.join(store.ROOT, folder)
        try:
            spec = store.load(os.path.join(store.ROOT, it['spec_path']), None) if it.get('spec_path') else None
            if kind in ('motion', 'face'):
                base = next((c for c in items if c.get('kind') == 'char' and c.get('spec_path')), None)
                bspec = store.load(os.path.join(store.ROOT, base['spec_path']), {}) if base else {}
                job = {'kind': kind, 'spec': clean_char(bspec) if bspec else {}, 'move': it.get('move', 'idle'), 'expr': it.get('expr', 'neutral')}
            elif not spec: continue
            elif kind == 'place' and not spec.get('set'): continue   # photo places stay as they are
            else:
                job = {'kind': kind, 'spec': spec}
                if kind == 'char': job['exprs'] = faces_for(it.get('bio'))
            res = build_models(job); os.makedirs(absf, exist_ok=True)
            for key, name in (('glb', 'model.glb'), ('sheet', 'sheet.jpg'), ('thumb', 'thumb.jpg'), ('tall', 'preview_tall.jpg'), ('wide', 'preview_wide.jpg')):
                if res.get(key):
                    _write_data_url(res[key], os.path.join(absf, name))
                    if not any(f.get('name') == name for f in it.get('files') or []): it.setdefault('files', []).append({'name': name, 'path': f'{folder}/{name}', 'size': 0, 'auto': True})
            if res.get('thumb'): it['thumb'] = f'{folder}/thumb.jpg'
            it['updated'] = store.now_iso(); paths.append(folder); done += 1
        except Exception as e:
            print('redraw failed:', it.get('id'), e); bad += 1
        batch.append(it)
        if len(batch) >= 15 or i == len(items) - 1:
            # only the pictures change: anything the owner edited meanwhile (name, design, voice) is kept from the latest copy
            latest = {x['id']: x for x in _latest_lib()['items']}; merged = []
            for b in batch:
                cur = dict(latest.get(b['id']) or b)
                for k in ('files', 'thumb'): cur[k] = b.get(k, cur.get(k))
                cur['updated'] = store.now_iso(); merged.append(cur)
            print(f'redraw: {i + 1}/{len(items)}', flush=True); save_items(merged, paths, f'studio redraw: {i + 1}/{len(items)}'); batch, paths = [], []
    notify('رسمت الاستوديو من جديد 🎨', f'تحدّث {done} عنصر بالشكل الجديد' + (f' · ما زبط {bad}' if bad else ''), None, tags='art')


# ---------------------------------------------------------------- character voices (ElevenLabs): matched to the personality, a sample you can play
VOICE_NAMES = {   # premade voices that suit each kind of character (used only if the account has them)
    ('m', 'child'): ['Charlie', 'Liam', 'Will', 'Chris', 'Eric'], ('f', 'child'): ['Lily', 'Jessica', 'Laura', 'Alice', 'Matilda'],
    ('m', 'young'): ['Liam', 'Will', 'Chris', 'Eric', 'Charlie', 'Callum'], ('f', 'young'): ['Jessica', 'Laura', 'Matilda', 'Alice', 'Lily', 'Sarah'],
    ('m', 'middle'): ['Brian', 'Daniel', 'Roger', 'Callum', 'Adam', 'George'], ('f', 'middle'): ['Sarah', 'Matilda', 'Alice', 'Charlotte'],
    ('m', 'old'): ['Bill', 'George', 'Brian', 'Daniel'], ('f', 'old'): ['Charlotte', 'Matilda', 'Sarah', 'Alice'],
}


def _traits(item, spec):
    v = dict(item.get('voice') or {})
    if 'gender' not in v:
        hw = ((spec or {}).get('headwear') or {}).get('type'); top = ((spec or {}).get('top') or {}).get('type')
        v['gender'] = 'f' if hw == 'hijab' or top in ('abaya', 'dress') or ((spec or {}).get('face') or {}).get('lashes') else 'm'
    if 'age' not in v:
        h = (((spec or {}).get('body') or {}).get('height') or 1.25)
        v['age'] = 'child' if h < 1.4 else 'young' if h < 1.7 else 'middle'
    v.setdefault('tone', str((item.get('bio') or {}).get('type', '')))
    v.setdefault('pitch', 4 if v['age'] == 'child' else 0); v.setdefault('speed', 1.0)
    v.setdefault('line', f"أنا {item.get('name', '')}. {(item.get('bio') or {}).get('catchphrase', '')}".strip())
    return v


def _rank_voices(t, voices):
    pref = VOICE_NAMES.get((t['gender'], t['age']), [])
    words = set(str(t.get('tone', '')).lower().split())
    def score(v):
        lab = {k: str(x).lower() for k, x in (v.get('labels') or {}).items()}; name = (v.get('name') or '').split()[0]
        s = 0
        g = lab.get('gender', '')
        if g: s += 4 if (g.startswith('f') == (t['gender'] == 'f')) else -6
        age = lab.get('age', '')
        if age: s += 2 if (t['age'] in ('child', 'young') and 'young' in age) or (t['age'] == 'middle' and 'middle' in age) or (t['age'] == 'old' and 'old' in age) else 0
        desc = ' '.join([lab.get('description', ''), lab.get('descriptive', ''), lab.get('use_case', ''), (v.get('description') or '').lower()])
        s += sum(1 for w in words if w and w in desc)
        if name in pref: s += 3 - pref.index(name) * 0.3
        if 'arab' in desc or 'arabic' in lab.get('accent', ''): s += 2
        return s
    return sorted(voices, key=score, reverse=True)


def _pitch(src, dst, semis, speed=1.0):
    """raise or lower the voice (kids and small animals sound higher) without changing its speed"""
    k = 2 ** (semis / 12.0)
    tempo = max(0.5, min(2.0, speed / k))
    flt = f'asetrate=44100*{k:.4f},aresample=44100,atempo={tempo:.4f}' if semis else f'atempo={max(0.5, min(2.0, speed)):.4f}'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-af', flt, '-b:a', '128k', dst], check=True)


def make_voice(iid, alt=0, quiet=False):
    if not os.environ.get('ELEVEN_API_KEY'): raise RuntimeError('أصوات الشخصيات تحتاج مفتاح ElevenLabs في أسرار GitHub')
    item = get_item(iid)
    spec = store.load(os.path.join(store.ROOT, item.get('spec_path', '')), {}) if item.get('spec_path') else {}
    t = _traits(item, spec)
    r = requests.get('https://api.elevenlabs.io/v1/voices', headers={'xi-api-key': os.environ['ELEVEN_API_KEY']}, timeout=60)
    r.raise_for_status(); voices = r.json().get('voices') or []
    if not voices: raise RuntimeError('ما فيه أصوات في حساب ElevenLabs')
    ranked = _rank_voices(t, voices)
    if alt == 'next':   # try the next voice in the ranking
        cur = (item.get('voice') or {}).get('voice_id'); ids = [v['voice_id'] for v in ranked]
        alt = (ids.index(cur) + 1) if cur in ids else 1
    last = None
    for v in ranked[int(alt) % len(ranked):] + ranked[:int(alt) % len(ranked)]:
        tmp = tempfile.mkdtemp(prefix='voice-')
        try:
            raw = os.path.join(tmp, 'raw.mp3')
            line = t['line']
            try:
                from . import planner
                line = planner.diacritize(line, store.settings())   # vowelled, so names and dialect are said right
            except Exception as e: print('diacritics skipped:', e)
            ai.tts_eleven(line, raw, v['voice_id'], speed=1.0)
            folder = f"studio/{item.get('kind', 'char')}/{iid}"; os.makedirs(os.path.join(store.ROOT, folder), exist_ok=True)
            dst = os.path.join(store.ROOT, folder, 'voice.mp3'); _pitch(raw, dst, float(t.get('pitch') or 0), float(t.get('speed') or 1))
            item = get_item(iid)
            t.update(voice_id=v['voice_id'], voice_name=v.get('name', ''))
            item['voice'] = t
            item['files'] = [f for f in (item.get('files') or []) if f.get('name') != 'voice.mp3'] + [{'name': 'voice.mp3', 'path': f'{folder}/voice.mp3', 'size': os.path.getsize(dst), 'auto': True}]
            item['updated'] = store.now_iso(); save_item(item, extra_paths=[folder])
            if not quiet: notify('صوت الشخصية جاهز 🔊', f"{item.get('name', '')}: {v.get('name', '')}", None, tags='speaker')
            return item
        except Exception as e:
            last = e; print('voice failed, trying the next one:', v.get('name'), e)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    raise RuntimeError('ما قدرت أسوي الصوت: ' + str(last)[:200])


def voices_all(only_missing=True):
    L = _latest_lib(); done = 0
    for x in L['items']:
        if x.get('kind') != 'char' or x.get('status') != 'ready': continue
        if only_missing and any(f.get('name') == 'voice.mp3' for f in x.get('files') or []): continue
        try: make_voice(x['id'], quiet=True); done += 1
        except Exception as e: print('voice failed:', x.get('id'), e)
    if done: notify('أصوات الشخصيات جاهزة 🔊', f'سجّلت {done} صوت', None, tags='speaker')
