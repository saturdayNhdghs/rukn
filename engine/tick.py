"""Hourly scheduler. Standard library only, so it runs in seconds without installing anything.
Prints the action the heavy job should run, as GitHub Actions outputs."""
import datetime, os, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from engine import store  # noqa: E402  (store uses the standard library only)


def decide(now=None):
    s = store.settings(); st = store.state(); q = store.queue()
    tz = ZoneInfo(s.get('timezone', 'Asia/Riyadh'))
    now = now or datetime.datetime.now(tz)
    day = now.date().isoformat()
    hh, mm = [int(x) for x in str(s.get('publish_time', '18:00')).split(':')[:2]]
    publish_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    prep_dt = publish_dt - datetime.timedelta(hours=max(1, float(s.get('review_hours', 2))))
    eid = (st.get('days') or {}).get(day)
    if not eid:
        if prep_dt <= now < publish_dt + datetime.timedelta(hours=6):
            return 'prepare', day, ''
    else:
        m = store.meta(eid); status = m.get('status')
        if now >= publish_dt and status in ('rendered',):
            if m.get('approved') or s.get('if_no_review') == 'auto':
                return 'publish', eid, ''
            if (st.get('reminded') or {}).get(day) is None:
                return 'remind', eid, ''
        if status == 'failed' and m.get('failed_action') == 'publish' and now >= publish_dt and m.get('retries', 0) < 2:
            return 'publish', eid, ''
    left = sum(1 for i in q['items'] if store.meta(i).get('status') in ('new', 'transcribing', 'needs_review', 'ready'))
    if left <= int(s.get('alert_threshold', 2)) and st.get('alerted') != day and now.hour >= 10 and not q['ideas']:
        return 'alert', '', ''
    return '', '', ''


if __name__ == '__main__':
    a, i, g = decide()
    print('decided:', a or 'nothing', i)
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f:
            f.write(f'action={a}\nid={i}\narg={g}\n')
