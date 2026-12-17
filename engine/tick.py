"""Scheduler (driven by GitHub and independent clock checks). Standard library only, so it runs in seconds without installing anything.
Prints the action the heavy job should run, as GitHub Actions outputs."""
import datetime, os, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from engine import store  # noqa: E402  (store uses the standard library only)


THREE_D = {'badia3d', 'city3d', 'city3d_night'}   # 'hybrid' draws only a few 3D backgrounds, so it is quick


def will_be_3d(s, q):
    """Will today's episode be drawn in 3D? (looks at the next episode's style, or the default style)"""
    try:
        styles = {x.get('id'): x for x in store.styles()}
        def is3d(sid): return sid in THREE_D or (styles.get(sid) or {}).get('engine') == '3d'
        for i in q.get('items', []):
            m = store.meta(i)
            if m.get('status') in ('ready', 'needs_review', 'new', 'rendered'):
                return is3d(m.get('style')) or m.get('engine') == '3d'
        return is3d(s.get('default_style'))
    except Exception:
        return False


def others_busy():
    """Is another job already working? (then this check does nothing, so it never queues a second job behind it)"""
    import json, urllib.request
    tok, repo, me = os.environ.get('GH_TOKEN'), os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_RUN_ID')
    if not tok or not repo: return False
    try:
        runs = []
        for st in ('in_progress', 'queued', 'waiting', 'pending'):
            req = urllib.request.Request(f'https://api.github.com/repos/{repo}/actions/runs?status={st}&per_page=30',
                                         headers={'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json'})
            runs += json.load(urllib.request.urlopen(req, timeout=15)).get('workflow_runs', [])
        now = datetime.datetime.now(datetime.timezone.utc)
        for r in runs:
            if str(r.get('id')) == str(me) or r.get('name') != 'rukn': continue
            if (r.get('display_title') or '').split(' ', 1)[0] not in ('tick', 'check'): return True          # something you started from the app
            t = datetime.datetime.fromisoformat((r.get('run_started_at') or r['created_at']).replace('Z', '+00:00'))
            if (now - t).total_seconds() > 150: return True            # an earlier check that found work (e.g. drawing today's episode)
    except Exception as e:
        print('could not check running jobs:', e)
    return False


EARLY = 15   # minutes: a check this close to publish time starts the upload job, which waits for the exact minute


def decide(now=None):
    s = store.settings(); st = store.state(); q = store.queue()
    tz = ZoneInfo(s.get('timezone', 'Asia/Riyadh'))
    now = now or datetime.datetime.now(tz)
    day = now.date().isoformat()
    hh, mm = [int(x) for x in str(s.get('publish_time', '18:00')).split(':')[:2]]
    publish_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    # start early enough: review time + how long the drawing takes for the style that will be used (learned from past runs)
    render_min = float(st.get('render_min_3d', 100)) if will_be_3d(s, q) else float(st.get('render_min_2d', 8))
    if s.get('default_style') == 'toon3d':
        render_min = max(render_min, float(st.get('render_min_toon') or 25))
    lead = max(1, float(s.get('review_hours', 2))) + (render_min + 15) / 60
    prep_dt = publish_dt - datetime.timedelta(hours=lead)
    if prep_dt.date() < publish_dt.date(): prep_dt = publish_dt.replace(hour=0, minute=0)
    eid = (st.get('days') or {}).get(day)
    if not eid:
        if prep_dt <= now < publish_dt + datetime.timedelta(hours=6):
            # Do not repeatedly start a heavy job for an empty queue.
            any_ready = any(not m.get('deleted') and not m.get('youtube_id') and
                            m.get('status') in ('ready', 'needs_review', 'rendered')
                            for m in (store.meta(i) for i in q.get('items', [])))
            if any_ready or q.get('ideas') or s.get('auto_topics'):
                return 'prepare', day, ''
    else:
        m = store.meta(eid); status = m.get('status')
        if m.get('deleted') or m.get('youtube_id') or status in ('published', 'scheduled', 'check_youtube'):
            return '', '', ''
        allowed = m.get('approved') or s.get('if_no_review') == 'auto' or s.get('factory')
        if status == 'rendered' and allowed and now >= publish_dt - datetime.timedelta(minutes=EARLY):
            return 'publish', eid, publish_dt.isoformat()
        if now >= publish_dt and status in ('rendered',):
            if (st.get('reminded') or {}).get(day) is None:
                return 'remind', eid, ''
        if status == 'failed' and allowed and m.get('failed_action') == 'publish' and now >= publish_dt and m.get('retries', 0) < 2:
            return 'publish', eid, publish_dt.isoformat()
    left = sum(1 for i in q['items'] if store.meta(i).get('status') in ('new', 'transcribing', 'needs_review', 'ready'))
    if left <= int(s.get('alert_threshold', 2)) and st.get('alerted') != day and now.hour >= 10 and not q['ideas']:
        return 'alert', '', ''
    return '', '', ''


if __name__ == '__main__':
    a, i, g = decide()
    if a and others_busy():
        print('another job is active')
        a, i, g = '', '', ''
    print('decided:', a or 'nothing', i)
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f:
            f.write(f'action={a}\nid={i}\narg={g}\n')
