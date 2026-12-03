#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DJANGO_DEBUG=0
export DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY:-deployment-check-only-secret-at-least-50-characters-long}"
export DJANGO_ALLOWED_HOSTS="${DJANGO_ALLOWED_HOSTS:-testserver,localhost,127.0.0.1}"
export DJANGO_HSTS_SECONDS=3600
export DJANGO_SSL_REDIRECT=1
export DJANGO_BEHIND_HTTPS_PROXY=1
python manage.py check --deploy
python manage.py collectstatic --noinput
python scripts/check_deployment.py
