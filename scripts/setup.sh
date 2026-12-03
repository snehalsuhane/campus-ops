#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  echo "Activate a Python virtual environment before running this script." >&2
  exit 1
fi

python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
npm run build --prefix frontend
mkdir -p data
python manage.py migrate
python manage.py seed_demo
python manage.py train_nlp

echo "Setup complete. Start CampusOps with: bash scripts/start.sh"
