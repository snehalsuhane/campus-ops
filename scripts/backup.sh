#!/usr/bin/env bash
# Coordinated backup script for CampusOps (Database + Attachments + Exports)
# Supports both SQLite and PostgreSQL configurations.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="${CAMPUSOPS_BACKUP_DIR:-data/backups}"
mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
TEMP_STAGING=$(mktemp -d /tmp/campusops_backup_XXXXXX)
trap 'rm -rf "$TEMP_STAGING"' EXIT

echo "--> Starting CampusOps coordinated backup: ${TIMESTAMP}"

# 1. Backup Database
SQLITE_FILE="data/campusops.sqlite3"
if [[ ! -f "$SQLITE_FILE" && -f "data/db.sqlite3" ]]; then
  SQLITE_FILE="data/db.sqlite3"
fi

if [[ -n "${DATABASE_URL:-}" && "${DATABASE_URL}" =~ ^postgres ]]; then
  echo "    Backing up PostgreSQL database..."
  DB_ENGINE="postgresql"
  pg_dump "${DATABASE_URL}" --format=custom --file="${TEMP_STAGING}/db.dump"
elif [[ -n "${CAMPUSOPS_DB_HOST:-}" ]]; then
  echo "    Backing up PostgreSQL database..."
  DB_ENGINE="postgresql"
  PGPASSWORD="${CAMPUSOPS_DB_PASSWORD:?}" pg_dump --host="${CAMPUSOPS_DB_HOST}" \
    --username="${CAMPUSOPS_DB_USER:-campusops}" --dbname="${CAMPUSOPS_DB_NAME:-campusops}" \
    --format=custom --file="${TEMP_STAGING}/db.dump"
elif [[ -f "$SQLITE_FILE" ]]; then
  echo "    Backing up SQLite database (${SQLITE_FILE})..."
  DB_ENGINE="sqlite3"
  python - "$SQLITE_FILE" "${TEMP_STAGING}/db.sqlite3" <<'PY'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as source, sqlite3.connect(sys.argv[2]) as target:
    source.backup(target)
PY
else
  echo "    Warning: No database file found to backup."
  DB_ENGINE="none"
fi

# 2. Backup Uploads & Exports
echo "    Archiving protected uploads and exports..."
mkdir -p "${TEMP_STAGING}/data"
if [[ -d "data/uploads" ]]; then
  cp -r "data/uploads" "${TEMP_STAGING}/data/"
fi
if [[ -d "data/exports" ]]; then
  cp -r "data/exports" "${TEMP_STAGING}/data/"
fi

# 3. Create Manifest
GIT_COMMIT=$(git rev-parse --short HEAD 2>/dev/null || echo "unknown")
cat <<EOF > "${TEMP_STAGING}/manifest.json"
{
  "timestamp": "${TIMESTAMP}",
  "git_commit": "${GIT_COMMIT}",
  "db_engine": "${DB_ENGINE}",
  "created_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
EOF
(
  cd "$TEMP_STAGING"
  find . -type f ! -name checksums.sha256 -print0 | sort -z | xargs -0 sha256sum > checksums.sha256
)

# 4. Create Compressed Tarball
ARCHIVE_PATH="${BACKUP_DIR}/campusops_backup_${TIMESTAMP}.tar.gz"
tar -czf "$ARCHIVE_PATH" -C "$TEMP_STAGING" .
ARCHIVE_SIZE=$(du -h "$ARCHIVE_PATH" | cut -f1)

echo "--> Backup completed successfully: ${ARCHIVE_PATH} (${ARCHIVE_SIZE})"
echo "$ARCHIVE_PATH"
