"""Data stored in the repo: settings, queue, episodes, styles. Big files live on the 'media' branch."""
import json, os, shutil, subprocess, time, uuid, datetime
from threading import Lock

# Shallow fetches share .git/shallow.lock even if they target different refs.
FETCH_LOCK = Lock()

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
MEDIA = os.path.join(ROOT, '.media')          # worktree of the 'media' branch (created by media_open)

DEFAULT_SETTINGS = {
    "brand": "ركن هادئ",
    "timezone": "Asia/Riyadh",
    "publish_time": "18:00",
    "review_hours": 2,
    "if_no_review": "wait",          # wait | auto
    "review_text": True,
    "alert_threshold": 2,
    "order": "seq",                  # seq | random
    "auto_topics": True,
    "auto_topic_theme": "قصص وطرائف عربية قصيرة فيها عبرة",
    "llm_provider": "claude",        # claude | groq
    "claude_model": "claude-haiku-5-5",
    "groq_model": "openai/gpt-oss-120b",
    "tts_voice": "ar-SA-HamedNeural",
    "mascot": {"type": "man", "skin": "tan", "top": "#1f6f66", "head": "ghutra", "head_color": "#ffffff", "extras": ["glasses", "beard"]},
    "mascot_outro": True,
    "subscribe_line": True,
    "mix_styles": True,
    "ai_disclosure_default": False,
    "privacy": "public",
    "category_id": "24",
    "default_tags": ["قصص", "طرائف", "shorts"],
}


def _p(*a): return os.path.join(DATA, *a)


def load(path, default=None):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f)
    except Exception:
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def settings():
    s = dict(DEFAULT_SETTINGS); s.update(load(_p('settings.json'), {}) or {}); return s


def queue():
    q = load(_p('queue.json'), None) or {}
    q.setdefault('items', []); q.setdefault('ideas', []); return q


def save_queue(q): save(_p('queue.json'), q)


def state():
    return load(_p('state.json'), {}) or {}


def save_state(s): save(_p('state.json'), s)


def styles():
    return load(_p('styles.json'), []) or []


def save_styles(s): save(_p('styles.json'), s)


def ep_dir(eid): return _p('episodes', eid)


def meta(eid): return load(os.path.join(ep_dir(eid), 'meta.json'), {}) or {}


def save_meta(eid, m):
    m['updated'] = now_iso(); save(os.path.join(ep_dir(eid), 'meta.json'), m)


def ep_file(eid, name): return os.path.join(ep_dir(eid), name)


def new_id(): return datetime.datetime.utcnow().strftime('%Y%m%d') + '-' + uuid.uuid4().hex[:6]


def now_iso(): return datetime.datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'


def log(eid, msg):
    m = meta(eid); m.setdefault('log', []).append({'t': now_iso(), 'msg': msg}); m['log'] = m['log'][-30:]; save_meta(eid, m)


# ---------------------------------------------------------------- media branch (big files, history squashed)
def _git(*args, cwd=ROOT, check=True):
    return subprocess.run(['git'] + list(args), cwd=cwd, check=check, capture_output=True, text=True)


def media_open():
    """Make .media a checkout of branch 'media' (created empty if missing)."""
    if os.path.isdir(os.path.join(MEDIA, '.git')) or os.path.isfile(os.path.join(MEDIA, '.git')):
        return MEDIA
    os.makedirs(MEDIA, exist_ok=True)
    r = _git('ls-remote', '--heads', 'origin', 'media', check=False)
    if r.returncode == 0 and r.stdout.strip():
        with FETCH_LOCK:
            _git('fetch', '--depth', '1', 'origin', 'media')
        _git('worktree', 'add', '-f', '--detach', MEDIA, 'FETCH_HEAD')
    else:
        _git('worktree', 'add', '-f', '--detach', MEDIA)
        _git('checkout', '--orphan', 'media-tmp', cwd=MEDIA)
        _git('rm', '-rf', '--quiet', '.', cwd=MEDIA, check=False)
    return MEDIA


def media_path(eid, name):
    media_open(); d = os.path.join(MEDIA, eid); os.makedirs(d, exist_ok=True); return os.path.join(d, name)


def media_find(eid, prefix):
    media_open(); d = os.path.join(MEDIA, eid)
    if not os.path.isdir(d): return None
    for f in sorted(os.listdir(d)):
        if f.startswith(prefix): return os.path.join(d, f)
    return None


def media_put(eid, src, name, move=True):
    dst = media_path(eid, name)
    (shutil.move if move else shutil.copy)(src, dst)
    return dst


def media_commit(keep_episodes=20):
    """Squash the media branch to one commit holding only recent episodes."""
    if not os.path.isdir(MEDIA): return
    dirs = sorted([d for d in os.listdir(MEDIA) if not d.startswith('.')])
    for d in dirs[:-keep_episodes]:
        shutil.rmtree(os.path.join(MEDIA, d), ignore_errors=True)
    _shrink_big(MEDIA)
    _git('checkout', '--orphan', 'media-new', cwd=MEDIA, check=False)
    _git('add', '-A', '.', cwd=MEDIA)
    _git('-c', 'user.name=rukn-bot', '-c', 'user.email=bot@users.noreply.github.com', 'commit', '-q', '-m', 'media', '--allow-empty', cwd=MEDIA)
    for attempt in range(2):
        r = _git('push', '-f', 'origin', 'HEAD:refs/heads/media', cwd=MEDIA, check=False)
        if r.returncode == 0: return
        print('media push failed:', (r.stderr or r.stdout)[-600:], flush=True)
    raise RuntimeError('ما قدرت أحفظ الفيديو في GitHub: ' + (r.stderr or r.stdout or '')[-200:])


def _shrink_big(root, limit=95_000_000):
    """GitHub refuses any file over 100 MB: a video that big is encoded again to fit (same picture size, lower bitrate)"""
    for dp, _, files in os.walk(root):
        if '.git' in dp: continue
        for f in files:
            p = os.path.join(dp, f)
            if not f.endswith('.mp4') or os.path.getsize(p) <= limit: continue
            try:
                dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True).stdout.strip() or 0)
                if dur <= 0: continue
                kbps = int(limit * 0.85 * 8 / dur / 1000) - 192
                tmp = p + '.small.mp4'
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', p, '-c:v', 'libx264', '-preset', 'veryfast', '-b:v', f'{kbps}k', '-maxrate', f'{kbps}k',
                                '-bufsize', f'{kbps * 2}k', '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart', tmp], check=True)
                print(f'video too big for GitHub, encoded again: {f} {os.path.getsize(p) // 1_000_000} MB -> {os.path.getsize(tmp) // 1_000_000} MB', flush=True)
                os.replace(tmp, p)
            except Exception as e: print('could not shrink', p, e)


def inbox_take(eid, kind='audio'):
    """Move an uploaded file from data/inbox to the media branch. Returns media path or None."""
    inbox = _p('inbox')
    if not os.path.isdir(inbox): return None
    prefix = eid if kind == 'audio' else f'{eid}-{kind}'
    for f in sorted(os.listdir(inbox)):
        stem = f.rsplit('.', 1)[0]
        if stem == prefix:
            ext = f.rsplit('.', 1)[-1] if '.' in f else 'bin'
            return media_put(eid, os.path.join(inbox, f), f'{kind}.{ext}')
    return None
