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
elif [[ -f "$SQLITE_FILE" ]]; then
  echo "    Backing up SQLite database (${SQLITE_FILE})..."
  DB_ENGINE="sqlite3"
  # Use sqlite3 .backup if available for WAL safety, else standard copy
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$SQLITE_FILE" ".backup '${TEMP_STAGING}/db.sqlite3'"
  else
    cp "$SQLITE_FILE" "${TEMP_STAGING}/db.sqlite3"
  fi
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

# 4. Create Compressed Tarball
ARCHIVE_PATH="${BACKUP_DIR}/campusops_backup_${TIMESTAMP}.tar.gz"
tar -czf "$ARCHIVE_PATH" -C "$TEMP_STAGING" .
ARCHIVE_SIZE=$(du -h "$ARCHIVE_PATH" | cut -f1)

echo "--> Backup completed successfully: ${ARCHIVE_PATH} (${ARCHIVE_SIZE})"
echo "$ARCHIVE_PATH"
