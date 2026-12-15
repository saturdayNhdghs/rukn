"""YouTube upload and phone notifications."""
import os, requests


def youtube_upload(video_path, title, description, tags, settings, ai_disclosure=False, publish_at=None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(None, refresh_token=os.environ['YT_REFRESH_TOKEN'], token_uri='https://oauth2.googleapis.com/token',
                        client_id=os.environ['YT_CLIENT_ID'], client_secret=os.environ['YT_CLIENT_SECRET'],
                        scopes=['https://www.googleapis.com/auth/youtube.upload'])
    yt = build('youtube', 'v3', credentials=creds, cache_discovery=False)
    status = {'privacyStatus': settings.get('privacy', 'public'), 'selfDeclaredMadeForKids': False,
              'containsSyntheticMedia': bool(ai_disclosure)}
    if publish_at:
        status['privacyStatus'] = 'private'; status['publishAt'] = publish_at
    body = {'snippet': {'title': title[:100], 'description': description[:4900], 'tags': tags[:15],
                        'categoryId': settings.get('category_id', '24'), 'defaultLanguage': 'ar', 'defaultAudioLanguage': 'ar'},
            'status': status}
    req = yt.videos().insert(part='snippet,status', body=body,
                             media_body=MediaFileUpload(video_path, mimetype='video/mp4', chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp['id']
    priv = resp.get('status', {}).get('privacyStatus', status['privacyStatus'])
    return vid, priv


def notify(title, message, click=None, tags='movie_camera', priority='default', actions=None):
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    if not topic:
        print('[notify]', title, message); return
    app = os.environ.get('APP_URL', '').strip()
    body = {'topic': topic, 'title': title, 'message': message, 'tags': [tags],
            'priority': {'low': 2, 'default': 3, 'high': 4}.get(priority, 3)}
    if click: body['click'] = click
    if actions: body['actions'] = [{'action': 'view', 'label': l, 'url': u, 'clear': True} for l, u in actions]   # buttons under the notification
    if app: body['icon'] = app.rstrip('/') + '/icon-192.png?v=coffee'   # new address so ntfy fetches the new icon
    try:
        requests.post('https://ntfy.sh/', json=body, timeout=20)
    except Exception as e:
        print('notify failed', e)
