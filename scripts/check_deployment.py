"""Read-only deployment smoke check against a built app and collected static files."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campusops.settings')
if os.environ.get('DJANGO_DEBUG') != '0':
    raise SystemExit('Set DJANGO_DEBUG=0 before running the deployment check.')

import django
django.setup()
from django.test import Client

client = Client()
page = client.get('/', secure=True)
assert page.status_code == 200, f'Root page returned {page.status_code}'
for route in ('/complaints', '/work', '/maintenance', '/reports', '/registry'):
    response = client.get(route, secure=True)
    assert response.status_code == 200, f'{route} returned {response.status_code}'
html = page.content.decode()
assets = re.findall(r'(?:src|href)="(/assets/[^" ]+)"', html)
assert assets, 'Frontend build has no linked static assets.'
for asset in assets:
    response = client.get(asset, secure=True)
    assert response.status_code == 200, f'{asset} returned {response.status_code}'
session = client.get('/api/session', secure=True)
assert session.status_code == 200, f'Session endpoint returned {session.status_code}'
print(f'Deployment smoke passed: root, session, {len(assets)} static assets.')
