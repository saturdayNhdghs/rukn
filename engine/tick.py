"""Scheduler (driven by GitHub and independent clock checks). Standard library only, so it runs in seconds without installing anything.
Prints the action the heavy job should run, as GitHub Actions outputs."""
import base64, datetime, http.client, json, os, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from engine import store  # noqa: E402  (store uses the standard library only)


def others_busy():
    """Is another job already working? (then this check does nothing, so it never queues a second job behind it)"""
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


def window(s, now=None):
    """One source of truth shared by the daily check, monitor and queued jobs."""
    tz = ZoneInfo(s.get('timezone', 'Asia/Riyadh'))
    now = now or datetime.datetime.now(tz)
    hh, mm = map(int, str(s.get('publish_time', '18:00')).split(':')[:2])
    slot = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    hours = min(12, max(1, float(s.get('review_hours', 2))))
    # The engine only assigns an episode on its publication date.
    start = max(slot.replace(hour=0, minute=0), slot - datetime.timedelta(hours=hours))
    return now, start, slot


def api(path, body=None):
    """Use only this run's short-lived GitHub token. No channel access."""
    url = 'https://api.github.com/repos/' + os.environ['GITHUB_REPOSITORY'] + path
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
        headers={'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
                 'Accept': 'application/vnd.github+json', 'Cache-Control': 'no-cache',
                 'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28'})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read() or b'{}')


def remote(path):
    item = api('/contents/data/' + path + '.json?ref=main')
    return json.loads(base64.b64decode(item['content']))


WORKFLOW = '/actions/workflows/rukn.yml'
GRACE = datetime.timedelta(hours=6)
LOOKAHEAD = datetime.timedelta(hours=5)


def signal():
    # Never send a publish command. Rukn re-checks the latest commit, queue,
    # approvals and time, including once more after its serial work queue.
    runs = api(WORKFLOW + '/runs?branch=main&per_page=100')['workflow_runs']
    if any(r['status'] != 'completed' for r in runs):
        return False
    api(WORKFLOW + '/dispatches', {'ref':'main', 'inputs':{'action':'check'}})
    return True


def step(standby, cooldown):
    """Return seconds to next read, the next allowed signal, and a short status."""
    s = remote('settings')
    now, start, slot = window(s)
    if now >= slot + GRACE:
        start += datetime.timedelta(days=1)
        slot += datetime.timedelta(days=1)
    if now < start:
        if not standby or start - now > LOOKAHEAD:
            return 0, cooldown, f'Next check {start:%F %H:%M}'
        return min(300, (start-now).total_seconds()), cooldown, f'Standby until {start:%F %H:%M}'
    day = slot.date().isoformat()
    state = remote('state')
    eid = (state.get('days') or {}).get(day)
    if eid:
        m = remote('episodes/' + urllib.parse.quote(str(eid), safe='') + '/meta')
        status = m.get('status')
        if m.get('deleted') or m.get('youtube_id') or status in ('published','scheduled','check_youtube'):
            return 0, cooldown, 'Day closed. No upload requested.'
    if standby:
        return -1, cooldown, f'Check window open for {slot:%F %H:%M}'
    remaining = (slot-now).total_seconds()
    if eid:
        allowed = m.get('approved') or s.get('factory') or s.get('if_no_review') == 'auto'
        if status == 'rendered':
            wait = remaining - (EARLY*60 if allowed else 0)
            if wait > 0:
                return min(60, wait), cooldown, f'Monitoring {slot:%H:%M}'
            if not allowed and (state.get('reminded') or {}).get(day) is not None:
                return 0, cooldown, 'Waiting for approval'
        elif status == 'failed' and m.get('failed_action') == 'publish' and allowed and m.get('retries',0) < 2:
            if remaining > 0:
                return min(60, remaining), cooldown, 'Waiting for retry window'
        elif status == 'failed':
            return 0, cooldown, 'Review this episode in Rukn'
        else:
            return 60, cooldown, 'Episode is not ready'
    else:
        q = remote('queue')
        if not q.get('items') and not q.get('ideas') and not s.get('auto_topics', True):
            return 0, cooldown, 'Queue empty'
    # Retry if a check was lost or delayed, but do not stack work or
    # dispatch every minute for a queue which only has unprocessed items.
    phase = 'prepare' if not eid else 'upload' if remaining > 0 else 'due'
    key = (slot.isoformat(), eid, phase)
    if cooldown and cooldown[0] == key and time.monotonic() < cooldown[1]:
        return 60, cooldown, 'Waiting for check result'
    if not signal():
        return 30, cooldown, 'Rukn is working'
    delay = 120 if remaining <= EARLY*60 else 600
    return 30, (key, time.monotonic()+delay), f'Sent check at {now:%H:%M} for {slot:%H:%M}'


def monitor(standby):
    deadline = time.monotonic() + 320*60
    last = cooldown = None
    failures = 0
    while time.monotonic() < deadline:
        try:
            delay, cooldown, status = step(standby, cooldown)
            failures = 0
        except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
            failures += 1
            if failures >= 6 or getattr(e, 'code', None) in (401, 403, 422):
                raise
            print('Transient read or dispatch error:', type(e).__name__)
            time.sleep(30)
            continue
        if status != last:
            print(status)
            last = status
        if delay == -1:
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                f.write('ready=yes\n')
            return
        if delay == 0:
            return
        time.sleep(delay)
    print('Handing over to next clock run')


def decide(now=None):
    s = store.settings(); st = store.state(); q = store.queue()
    now, prep_dt, publish_dt = window(s, now)
    day = now.date().isoformat()
    eid = (st.get('days') or {}).get(day)
    if not eid:
        if prep_dt <= now < publish_dt + GRACE:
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
    if sys.argv[1:] in (['standby'], ['watch']):
        monitor(sys.argv[1] == 'standby')
        sys.exit(0)
    a, i, g = decide()
    if a and others_busy():
        print('another job is active')
        a, i, g = '', '', ''
    print('decided:', a or 'nothing', i)
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f:
            f.write(f'action={a}\nid={i}\narg={g}\n')
