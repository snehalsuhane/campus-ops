#!/usr/bin/env bash
# Coordinated restore script for CampusOps (Database + Attachments + Exports)
# Usage: bash scripts/restore.sh path/to/backup.tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <path-to-campusops-backup.tar.gz>" >&2
  exit 1
fi

ARCHIVE_PATH="$1"
if [[ ! -f "$ARCHIVE_PATH" ]]; then
  echo "Error: Backup file does not exist: $ARCHIVE_PATH" >&2
  exit 1
fi

TEMP_RESTORE=$(mktemp -d /tmp/campusops_restore_XXXXXX)
trap 'rm -rf "$TEMP_RESTORE"' EXIT

echo "--> Unpacking backup archive: $ARCHIVE_PATH"
python - "$ARCHIVE_PATH" <<'PY'
import sys, tarfile
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    for member in archive.getmembers():
        parts = member.name.split('/')
        if member.name.startswith('/') or '..' in parts or not (member.isfile() or member.isdir()):
            raise SystemExit(f'Unsafe backup archive member: {member.name}')
PY
tar -xzf "$ARCHIVE_PATH" -C "$TEMP_RESTORE"

if [[ ! -f "${TEMP_RESTORE}/manifest.json" ]]; then
  echo "Error: Invalid backup archive (manifest.json missing)." >&2
  exit 1
fi
if [[ ! -f "${TEMP_RESTORE}/checksums.sha256" ]]; then
  echo "Error: Backup checksums are missing." >&2
  exit 1
fi
(cd "$TEMP_RESTORE" && sha256sum --check --status checksums.sha256) || {
  echo "Error: Backup checksum verification failed." >&2
  exit 1
}

echo "--> Backup Manifest:"
cat "${TEMP_RESTORE}/manifest.json"
echo ""
python - "${TEMP_RESTORE}/manifest.json" <<'PY'
import json, os, sys
engine = json.load(open(sys.argv[1], encoding='utf-8')).get('db_engine')
target_pg = bool(os.environ.get('DATABASE_URL') or os.environ.get('CAMPUSOPS_DB_HOST'))
if engine not in ('sqlite3', 'postgresql') or (engine == 'postgresql') != target_pg:
    raise SystemExit('Backup database engine does not match the configured target.')
PY

# 1. Restore Database
if [[ -f "${TEMP_RESTORE}/db.sqlite3" ]]; then
  echo "--> Restoring SQLite database..."
  mkdir -p data
  cp "${TEMP_RESTORE}/db.sqlite3" data/campusops.sqlite3
elif [[ -f "${TEMP_RESTORE}/db.dump" ]]; then
  if [[ -z "${DATABASE_URL:-}" && -z "${CAMPUSOPS_DB_HOST:-}" ]]; then
    echo "Error: Backup contains PostgreSQL data, but no PostgreSQL connection is configured." >&2
    exit 1
  fi
  echo "--> Restoring PostgreSQL database from dump..."
  if [[ -n "${DATABASE_URL:-}" ]]; then
    pg_restore --clean --if-exists --no-owner --dbname="${DATABASE_URL}" "${TEMP_RESTORE}/db.dump"
  else
    PGPASSWORD="${CAMPUSOPS_DB_PASSWORD:?}" pg_restore --host="${CAMPUSOPS_DB_HOST}" \
      --username="${CAMPUSOPS_DB_USER:-campusops}" --dbname="${CAMPUSOPS_DB_NAME:-campusops}" \
      --clean --if-exists --no-owner "${TEMP_RESTORE}/db.dump"
  fi
fi

# 2. Restore Uploads & Exports
echo "--> Restoring uploads and exports..."
if [[ -d "${TEMP_RESTORE}/data/uploads" ]]; then
  mkdir -p data/uploads
  cp -r "${TEMP_RESTORE}/data/uploads/"* data/uploads/ 2>/dev/null || true
fi
if [[ -d "${TEMP_RESTORE}/data/exports" ]]; then
  mkdir -p data/exports
  cp -r "${TEMP_RESTORE}/data/exports/"* data/exports/ 2>/dev/null || true
fi

# 3. Verify Database Integrity
echo "--> Verifying restored database integrity..."
if command -v python >/dev/null 2>&1; then
  python manage.py check
  python manage.py makemigrations --check --dry-run
fi

echo "--> Coordinated restore completed successfully."
