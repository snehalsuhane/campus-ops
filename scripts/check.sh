#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test operations
npm run build --prefix frontend

echo "Backend checks and frontend build passed."
