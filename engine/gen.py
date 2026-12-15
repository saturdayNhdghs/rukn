"""Paid picture and video engines through one gateway (fal.ai), with a hard money limit.

Every call is priced before it is made. When the month's budget would be passed, the call is refused
(BudgetError) and the caller falls back to the free engine, so the channel never stops and never overspends.
"""
import json, os, time
import requests

QUEUE = 'https://queue.fal.run/'
SAR = 3.75   # riyals per dollar (fixed peg)

# models we use, with list prices as a fallback when the live price can't be read (USD)
MODELS = {
    'img': 'fal-ai/flux/dev',                       # worlds and places: per megapixel
    'img_fast': 'fal-ai/flux/schnell',              # the economy pictures: about a tenth of the price
    'img_ref': 'fal-ai/flux-pro/kontext',           # the same character again, from a reference picture: per image
    'depth': 'fal-ai/imageutils/depth',             # depth map for the 2.5D camera
    'video': 'fal-ai/ltx-2/image-to-video/fast',    # the hero shot: per second
}
LIST_PRICE = {'fal-ai/flux/schnell': 0.003, 'fal-ai/flux/dev': 0.025, 'fal-ai/flux-pro/kontext': 0.04, 'fal-ai/imageutils/depth': 0.002,
              'fal-ai/ltx-2/image-to-video/fast': 0.04}

SPENT = {'img': 0.0, 'video': 0.0, 'other': 0.0, 'retries': 0.0}   # this run, by kind (USD)


class BudgetError(RuntimeError):
    pass


def key():
    return os.environ.get('FAL_KEY', '').strip()


def available():
    return bool(key())


def _h():
    return {'Authorization': 'Key ' + key(), 'Content-Type': 'application/json'}


_live = {}


def price(model):
    """Live unit price from fal (cached for the run); the list price if that fails."""
    if model in _live: return _live[model]
    p = LIST_PRICE.get(model, 0.05)
    try:
        r = requests.get('https://api.fal.ai/v1/models/pricing', params={'endpoint_id': model}, headers=_h(), timeout=20)
        if r.ok:
            for it in r.json().get('prices', []):
                if it.get('endpoint_id') == model and it.get('unit_price') is not None: p = float(it['unit_price'])
    except Exception as e:
        print('live price not read, using list price:', model, e)
    _live[model] = p
    return p


# ------------------------------------------------------------------ the money limit
def month():
    import datetime
    return datetime.date.today().strftime('%Y-%m')


def ledger(store):
    st = store.state(); g = st.setdefault('gen_spend', {})
    return st, g.setdefault(month(), {'usd': 0.0, 'img': 0.0, 'video': 0.0, 'other': 0.0, 'eps': 0})


def left_usd(store):
    s = store.settings().get('cine') or {}
    cap = float(s.get('monthly_sar', 100)) / SAR
    _, m = ledger(store)
    return cap - m['usd'] - sum(SPENT.values())


def charge(store, kind, usd, retry=False):
    """Count money spent in this run (saved to the month at the end)."""
    SPENT['retries' if retry else kind] = SPENT.get('retries' if retry else kind, 0) + usd


def save_spend(store, eid=None):
    tot = sum(SPENT.values())
    if tot <= 0: return 0.0
    st, m = ledger(store)
    m['usd'] = round(m['usd'] + tot, 4); m['img'] = round(m['img'] + SPENT['img'] + SPENT['retries'], 4)
    m['video'] = round(m['video'] + SPENT['video'], 4); m['other'] = round(m['other'] + SPENT['other'], 4)
    if eid: m['eps'] = m.get('eps', 0) + 1
    g = st['gen_spend']; st['gen_spend'] = {k: g[k] for k in sorted(g)[-6:]}
    store.save_state(st)
    if eid and os.path.exists(store.ep_file(eid, 'meta.json')):
        me = store.meta(eid); e = me.get('gen_cost') or {'usd': 0.0, 'img': 0.0, 'video': 0.0, 'retries': 0.0, 'other': 0.0}
        for k in ('img', 'video', 'retries', 'other'): e[k] = round(e.get(k, 0) + SPENT.get(k, 0), 4)
        e['usd'] = round(e['usd'] + tot, 4); me['gen_cost'] = e; store.save_meta(eid, me)
    print(f'paid engines this run: ${tot:.3f} ({tot * SAR:.2f} SAR)')
    for k in SPENT: SPENT[k] = 0.0
    return tot


# ------------------------------------------------------------------ calls
def run(model, args, timeout=600):
    """Submit to fal's queue and wait for the result."""
    r = requests.post(QUEUE + model, headers=_h(), data=json.dumps(args), timeout=60)
    if r.status_code == 401: raise RuntimeError('مفتاح FAL_KEY غلط أو منتهي')
    if r.status_code == 402 or 'balance' in r.text.lower() and r.status_code >= 400: raise BudgetError('رصيد fal.ai خلص')
    r.raise_for_status(); j = r.json()
    status_url, resp_url = j['status_url'], j['response_url']
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = requests.get(status_url, headers=_h(), timeout=30).json()
        if s.get('status') == 'COMPLETED': break
        if s.get('status') in ('FAILED', 'ERROR'): raise RuntimeError(f'{model}: {s}')
        time.sleep(2.5)
    else:
        raise RuntimeError(f'{model}: took too long')
    out = requests.get(resp_url, headers=_h(), timeout=60)
    out.raise_for_status()
    return out.json()


def fetch(url, path):
    r = requests.get(url, timeout=180); r.raise_for_status()
    with open(path, 'wb') as f: f.write(r.content)
    return path


def guard(store, usd):
    if usd > left_usd(store): raise BudgetError(f'ميزانية الشهر ما تكفي (${usd:.2f} مطلوبة)')


def image(store, prompt, out_jpg, ref_url=None, seed=None, retry=False, fast=False):
    """One 9:16 picture. With ref_url the same character is kept (Kontext). Returns (path, url)."""
    if ref_url:
        model = MODELS['img_ref']; cost = price(model)
        args = {'prompt': prompt, 'image_url': ref_url, 'aspect_ratio': '9:16', 'output_format': 'jpeg', 'safety_tolerance': '2'}
    elif fast:
        model = MODELS['img_fast']; cost = price(model)
        args = {'prompt': prompt, 'image_size': {'width': 768, 'height': 1344}, 'num_inference_steps': 4, 'enable_safety_checker': True, 'output_format': 'jpeg'}
    else:
        model = MODELS['img']; cost = price(model) * 1   # 768x1344 is just under one megapixel
        args = {'prompt': prompt, 'image_size': {'width': 768, 'height': 1344}, 'num_inference_steps': 28,
                'guidance_scale': 3.5, 'enable_safety_checker': True, 'output_format': 'jpeg'}
    if seed is not None: args['seed'] = int(seed)
    guard(store, cost)
    try:
        j = run(model, args)
    except BudgetError:
        raise
    except Exception as e:
        if not (ref_url or '').startswith('data:'): raise
        print('reference picture refused, painting without it:', e)
        return image(store, prompt.split(': ', 1)[-1] if prompt.startswith('Use exactly') else prompt, out_jpg, None, seed, retry, fast)
    charge(store, 'img', cost, retry)
    url = j['images'][0]['url']
    return fetch(url, out_jpg), url


def depth(store, url, out_png):
    cost = price(MODELS['depth'])
    try:
        guard(store, cost)
        j = run(MODELS['depth'], {'image_url': url}, timeout=180)
        charge(store, 'other', cost)
        im = j.get('image') or (j.get('images') or [{}])[0]
        return fetch(im['url'], out_png)
    except BudgetError:
        raise
    except Exception as e:
        print('depth map skipped:', e); return None


def video(store, url, prompt, out_mp4, seconds=6):
    model = MODELS['video']; cost = price(model) * seconds
    guard(store, cost)
    j = run(model, {'image_url': url, 'prompt': prompt, 'duration': seconds, 'resolution': '1080p', 'fps': 25, 'generate_audio': False}, timeout=900)
    charge(store, 'video', cost)
    return fetch(j['video']['url'], out_mp4)


def estimate(n_images, n_ref, hero_seconds, retries=0.15, fast=False):
    """Expected cost of one episode (USD)."""
    base = n_images * price(MODELS['img_fast' if fast else 'img']) + n_ref * price(MODELS['img_ref']) + (n_images + n_ref) * price(MODELS['depth']) \
        + hero_seconds * price(MODELS['video'])
    return round(base * (1 + retries), 3)
