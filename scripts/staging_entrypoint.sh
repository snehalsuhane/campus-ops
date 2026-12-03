#!/bin/sh
set -eu
python manage.py migrate --noinput
if [ "${CAMPUSOPS_SEED_DEMO:-0}" = "1" ]; then
  python manage.py seed_demo
fi
python manage.py check --deploy
exec gunicorn campusops.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -
