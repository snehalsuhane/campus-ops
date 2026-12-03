#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -z "${VIRTUAL_ENV:-}" && -f .venv/bin/activate ]]; then
  source .venv/bin/activate
fi
python - <<'PY'
import ipaddress
import socket
import subprocess
import sys
addresses = set()
if sys.platform == 'darwin':
    for interface in ['en0', 'en1', 'en2']:
        result = subprocess.run(['/usr/sbin/ipconfig', 'getifaddr', interface], capture_output=True, text=True)
        if result.returncode == 0:
            addresses.add(result.stdout.strip())
try:
    addresses.update(socket.gethostbyname_ex(socket.gethostname())[2])
except OSError:
    pass
print('\nCampusOps Android connection')
print('Connect your phone and laptop to the same Wi-Fi.')
for address in sorted(addresses):
    try:
        ip = ipaddress.ip_address(address)
        if ip.version == 4 and not ip.is_loopback and not ip.is_unspecified:
            print(f'Enter in the Android app: http://{ip}:8002')
    except ValueError:
        pass
print('If no address appears, find the Wi-Fi IP in your laptop network settings.')
print('Keep this terminal running. Allow incoming connections if your firewall asks.\n')
PY
if [[ ! -f frontend/dist/index.html ]]; then
  echo "Build the interface first: npm run build --prefix frontend" >&2
  exit 1
fi
python manage.py migrate
python manage.py seed_demo >/dev/null
export DJANGO_ALLOWED_HOSTS="${DJANGO_ALLOWED_HOSTS:-*}"
python manage.py run_mobile_notifications &
notification_worker=$!
trap 'kill "$notification_worker" 2>/dev/null || true; wait "$notification_worker" 2>/dev/null || true' EXIT
trap 'exit 0' INT TERM
python manage.py runserver 0.0.0.0:8002 --noreload
