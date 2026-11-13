# Staging Deployment, Operations, and Disaster Recovery Runbook

## 1. Overview & Architecture Topology

CampusOps is designed for containerized deployment with distinct web and background automation tiers sharing a relational database (PostgreSQL 16 in staging/production, SQLite 3 for local development) and persistent media storage.

```
                    ┌─────────────────────────┐
                    │      Reverse Proxy      │
                    │   (Nginx / Caddy / ALB) │
                    └────────────┬────────────┘
                                 │
                 HTTP :8000      │ Static / Media
                                 ▼
                    ┌─────────────────────────┐
                    │  CampusOps Web Service  │
                    │  (Django + React SPA)   │
                    └────────────┬────────────┘
                                 │
             ┌───────────────────┼───────────────────┐
             │                   │                   │
             ▼                   ▼                   ▼
    ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
    │  Relational DB  │ │ Persistent Disk │ │ Worker Service  │
    │  (Postgres 16)  │ │ (Media/Uploads) │ │ (Tasks / Sweep) │
    └─────────────────┘ └─────────────────┘ └─────────────────┘
```

### 1.1 Container Specification
- **Base OS**: Python 3.12-slim runtime with multi-stage Node 20 frontend build (`deploy/Dockerfile`).
- **Web Server**: Gunicorn WSGI HTTP server / Django runserver.
- **Worker Process**: Loop-driven runner invoking outbox dispatch (`process_outbox`), overdue escalation sweeps (`sweep_overdue`), and preventive maintenance generation (`generate_maintenance`).
- **Database Engine**: PostgreSQL 16 on staging/production; SQLite 3 WAL-mode on dev workstations.

---

## 2. Staging Deployment (`deploy/docker-compose.staging.yml`)

### 2.1 Starting the Staging Environment
To bootstrap a fresh staging instance with isolated PostgreSQL database, web service, and automated worker:

```bash
docker compose -f deploy/docker-compose.staging.yml up -d --build
```

### 2.2 Verifying Service Health
```bash
# Check container status and health probes
docker compose -f deploy/docker-compose.staging.yml ps

# Follow web service logs
docker compose -f deploy/docker-compose.staging.yml logs -f web

# Follow worker logs
docker compose -f deploy/docker-compose.staging.yml logs -f worker
```

---

## 3. Coordinated Backup & Restore Architecture

Backups in CampusOps must preserve relational database integrity alongside binary assets (user photo attachments and asynchronous export reports). A database snapshot without matching media creates dangling references; media without database records creates orphaned files.

### 3.1 Tooling
- **`scripts/backup.sh`**: Creates an atomic tarball archive containing:
  1. `db.dump` (PostgreSQL `pg_dump` binary or SQLite database file)
  2. `uploads/` (Occupant photo evidence)
  3. `exports/` (Generated CSV/JSON management reports)
  4. `manifest.json` (Commit hash, timestamp, engine type, sha256 checksums)
- **`scripts/restore.sh`**: Restores database and binary assets from a specified archive, with SHA256 integrity verification and automated database engine compatibility checks.
- **`scripts/verify_backup_restore.py`**: Automated end-to-end verification script testing complaint creation, backup generation, simulated data corruption, restore execution, and field-level record verification.

### 3.2 Manifest Schema (`manifest.json`)
```json
{
  "timestamp": "20261114_012125",
  "git_commit": "6f381c6",
  "db_engine": "sqlite3",
  "created_at": "2026-11-13T19:51:25Z",
  "files": {
    "db.dump": "3c7b...sha256",
    "uploads": "a81f...sha256"
  }
}
```

---

## 4. Operational Runbooks

### Runbook 1: Production Deployment & Database Migration

**Frequency**: On every release.  
**Pre-condition**: All checks pass (`./scripts/check.sh`).

1. **Pre-deployment Backup**:
   ```bash
   ./scripts/backup.sh
   ```
2. **Pull New Release Image / Code**:
   ```bash
   git pull origin main
   docker compose -f deploy/docker-compose.staging.yml build web worker
   ```
3. **Apply Database Migrations**:
   ```bash
   docker compose -f deploy/docker-compose.staging.yml run --rm web python manage.py migrate --noinput
   ```
4. **Restart Services (Rolling)**:
   ```bash
   docker compose -f deploy/docker-compose.staging.yml up -d web worker
   ```
5. **Post-deployment Smoke Test**:
   ```bash
   .venv/bin/python scripts/browser_smoke.py
   ```

---

### Runbook 2: Daily Scheduled Backups & Offsite Storage

**Frequency**: Daily at 02:00 IST (20:30 UTC).  
**Cron configuration**:
```cron
30 20 * * * /app/scripts/backup.sh /var/backups/campusops >> /var/log/campusops_backup.log 2>&1
```

**Offsite Synchronization (S3 / Cloud Storage)**:
```bash
aws s3 sync /var/backups/campusops/ s3://campusops-disaster-recovery-backups/staging/ --storage-class STANDARD_IA
```

---

### Runbook 3: Disaster Recovery Restoration Drill

**Target RTO**: < 15 minutes.  
**Target RPO**: < 1 hour.

**Procedure**:
1. Identify the target backup archive:
   ```bash
   ls -lat data/backups/campusops_backup_*.tar.gz | head -n 1
   ```
2. Stop active workers to prevent concurrent writes:
   ```bash
   docker compose -f deploy/docker-compose.staging.yml stop worker web
   ```
3. Execute coordinated restore:
   ```bash
   ./scripts/restore.sh data/backups/campusops_backup_YYYYMMDD_HHMMSS.tar.gz
   ```
4. Run verification drill script:
   ```bash
   .venv/bin/python scripts/verify_backup_restore.py
   ```
5. Resume services:
   ```bash
   docker compose -f deploy/docker-compose.staging.yml start web worker
   ```

---

### Runbook 4: Secret Rotation

#### A. Django `SECRET_KEY`
1. Generate new 64-character cryptographic key:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
2. Update `SECRET_KEY` in environment file (`.env` or container orchestration secret manager).
3. Rolling restart `web` and `worker`. User sessions will be invalidated and require re-authentication.

#### B. Database Credentials
1. Create new user in PostgreSQL:
   ```sql
   CREATE USER campusops_new WITH PASSWORD 'new_secure_password';
   GRANT ALL PRIVILEGES ON DATABASE campusops_staging TO campusops_new;
   ```
2. Update `DATABASE_URL` in environment.
3. Restart `web` and `worker`.
4. Revoke and drop old PostgreSQL role after confirming zero connections.

---

### Runbook 5: Dead-Letter Queue & Failed Outbox Notification Recovery

When email delivery fails repeatedly (e.g., SMTP server downtime), notifications transition to `dead_letter` status after 5 attempts (10 for critical events) to prevent infinite loops.

1. **Inspect Dead-Letter Items**:
   ```sql
   SELECT id, event_type, recipient_id, attempts, last_error, created_at 
   FROM operations_notificationoutbox 
   WHERE status = 'dead_letter';
   ```
2. **Remediate Network / SMTP Cause**:
   Verify DNS, SMTP host connectivity, and credentials.
3. **Requeue Dead-Letter Items**:
   ```python
   # python manage.py shell
   from operations.models import NotificationOutbox
   from django.utils import timezone
   
   requeued = NotificationOutbox.objects.filter(status='dead_letter').update(
       status='pending',
       attempts=0,
       next_retry_at=timezone.now(),
   )
   print(f'Requeued {requeued} notifications for delivery.')
   ```
4. **Trigger Processor**:
   ```bash
   python manage.py process_outbox
   ```

---

### Runbook 6: Application Health Checks & Monitoring

The application exposes the following endpoints for load-balancer probes and monitoring:
- `GET /api/session`: HTTP 200 OK with session context (readiness probe).
- `GET /api/dashboard`: HTTP 200 OK with work queue aggregates (functional health check).
- `python manage.py check`: Database and configuration integrity.
