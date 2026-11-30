"""Probe Gunicorn locally while using the configured public host and proxy scheme."""
import os
import urllib.request

host = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost').split(',')[0].strip()
headers = {'Host': host}
if os.environ.get('DJANGO_BEHIND_HTTPS_PROXY') == '1':
    headers['X-Forwarded-Proto'] = 'https'
request = urllib.request.Request('http://127.0.0.1:8000/api/session', headers=headers)
with urllib.request.urlopen(request, timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
