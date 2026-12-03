#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! python -c "import django" >/dev/null 2>&1; then
  echo "Django is unavailable. Activate the project's Python environment and run: python -m pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f frontend/dist/index.html ]]; then
  echo "The frontend build is missing. Run: cd frontend && npm ci && npm run build" >&2
  exit 1
fi

mkdir -p data
python manage.py migrate
python manage.py seed_demo
if [[ ! -f data/nlp_model.joblib ]]; then
  python manage.py train_nlp
fi
export DJANGO_ALLOWED_HOSTS="${DJANGO_ALLOWED_HOSTS:-*}"
echo "CampusOps is available on this computer's LAN address at port 8001."
python manage.py runserver 0.0.0.0:8001
