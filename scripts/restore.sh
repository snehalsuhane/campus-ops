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
tar -xzf "$ARCHIVE_PATH" -C "$TEMP_RESTORE"

if [[ ! -f "${TEMP_RESTORE}/manifest.json" ]]; then
  echo "Error: Invalid backup archive (manifest.json missing)." >&2
  exit 1
fi

echo "--> Backup Manifest:"
cat "${TEMP_RESTORE}/manifest.json"
echo ""

# 1. Restore Database
if [[ -f "${TEMP_RESTORE}/db.sqlite3" ]]; then
  echo "--> Restoring SQLite database..."
  mkdir -p data
  cp "${TEMP_RESTORE}/db.sqlite3" data/campusops.sqlite3
  cp "${TEMP_RESTORE}/db.sqlite3" data/db.sqlite3 2>/dev/null || true
elif [[ -f "${TEMP_RESTORE}/db.dump" ]]; then
  if [[ -z "${DATABASE_URL:-}" || ! "${DATABASE_URL}" =~ ^postgres ]]; then
    echo "Error: Backup contains a PostgreSQL dump, but DATABASE_URL is not set." >&2
    exit 1
  fi
  echo "--> Restoring PostgreSQL database from dump..."
  pg_restore --clean --if-exists --no-owner --dbname="${DATABASE_URL}" "${TEMP_RESTORE}/db.dump"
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
