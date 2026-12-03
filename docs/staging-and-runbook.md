# CampusOps staging and operations runbook

**Release status:** configuration prepared; container startup still needs verification on a host with Docker access. Use a disposable staging database first. Do not expose this service for institutional use until HTTPS, account provisioning, category ownership, and policy values are approved.

## Configuration

The Compose file requires three environment variables before it will parse:

```bash
export CAMPUSOPS_DB_PASSWORD='replace-with-a-long-random-value'
export CAMPUSOPS_SECRET_KEY='replace-with-a-separate-long-random-value'
export CAMPUSOPS_ALLOWED_HOSTS='staging.example.edu'
```

Set `CAMPUSOPS_SEED_DEMO=1` only for an isolated demonstration. The default is `0`, so a fresh non-demo database has no shared demo accounts; create an administrator through `docker compose -f deploy/docker-compose.staging.yml exec web python manage.py createsuperuser` after startup. Configure real campus users through the approved account process. The database has no published host port. The web container is bound to host loopback port 8000; place a campus-managed HTTPS reverse proxy in front of it.

For an HTTPS proxy that sets `X-Forwarded-Proto: https`, set `CAMPUSOPS_BEHIND_HTTPS_PROXY=1`, `CAMPUSOPS_SECURE_COOKIES=1`, `CAMPUSOPS_SSL_REDIRECT=1`, and an approved `CAMPUSOPS_HSTS_SECONDS`. HSTS subdomain/preload choices belong to the campus domain owner. HTTP-only local staging can temporarily set `CAMPUSOPS_SECURE_COOKIES=0`; do not expose that configuration to users. Set `CAMPUSOPS_EMAIL_BACKEND` and SMTP environment variables before testing email delivery.

## Start and verify

```bash
docker compose -f deploy/docker-compose.staging.yml config --quiet
docker compose -f deploy/docker-compose.staging.yml up -d --build
docker compose -f deploy/docker-compose.staging.yml ps
docker compose -f deploy/docker-compose.staging.yml logs --tail=100 web worker
```

The image builds the React UI, collects static assets, and serves Django through Gunicorn with WhiteNoise for `/assets/`. The web entrypoint applies migrations and optionally seeds demo accounts. Its health check requests `/api/session`; the worker health check requires a recent successful cycle. A failed outbox delivery or other task failure prevents heartbeat renewal and appears in worker logs. The worker runs outbox delivery, overdue sweeps, maintenance generation, and scheduled reports every minute. Identical completed report parameters are not regenerated on the next cycle.

From a local checkout with dependencies and built frontend, run `bash scripts/check_deployment.sh` to check deployment settings, collect static files, and request the root page, session endpoint, and linked assets. In CI this runs after backend tests and the frontend build. For a full browser journey against running staging, set `BASE_URL` as supported by `scripts/browser_smoke.py` and use a disposable demo environment.

## Routine operation

- **Unassigned work:** coordinator opens Complaints → Unassigned and assigns a staff member. Configure actual category owners through responsibility mappings only after the campus roster is supplied. The map must have one unambiguous eligible owner per service category.
- **Overdue work:** coordinator opens Complaints → Overdue. Inspect the work order, assignment, and escalation history. Review worker health and outbox attempts if expected notifications are absent.
- **Skipped maintenance:** supervisors review the skipped section and its recorded reasons in Maintenance. Review linked repair work orders in the normal staff queue.
- **Exports:** coordinators and administrators use Reports & Analytics. Export files and their ledger are on the persistent export volume.
- **Dead letters:** inspect `NotificationOutbox` and `DeliveryAttempt` in the Django admin or shell; correct the address/SMTP failure before explicitly resetting an item for retry. Record the intervention.

## Backup and restore

The web image includes `scripts/backup.sh` and `scripts/restore.sh` plus PostgreSQL client tools. Run a backup with the same database and persistent upload/export volumes mounted:

```bash
docker compose -f deploy/docker-compose.staging.yml exec web bash scripts/backup.sh
```

Copy the resulting archive to controlled storage outside the container/volume. The backup includes a PostgreSQL dump or SQLite online backup, uploads, exports, a manifest, and SHA-256 checksums. Restore checks archive paths and hashes before writing. Stop web and worker writers before restoring and make a copy of the current state first. For PostgreSQL, execute restore from a one-off container with the database and volumes connected; document the exact command and operator in the incident record. Do not run the destructive restore drill on the live campus database. `scripts/verify_backup_restore.py` passed in a disposable SQLite workspace on 24 November 2026; PostgreSQL restore remains a target-environment gate.

## Release gates

Before a campus pilot, record the results of: fresh Compose startup, HTTPS login and session cookies, protected upload access, complaint journey across roles, critical notification email and retries, worker restart, report export, PostgreSQL concurrency tests, backup/restore including a photo, and a supervised five-role usability walkthrough. Record evidence in `docs/verification.md`. Provisional emergency and SLA rules require facilities-team approval before live operation.
