# Contributing to CampusOps

CampusOps is a campus facility management application. Changes should preserve the complete complaint journey and the role boundaries documented in `docs/api-and-permissions.md`.

## Local setup

Requirements: Python 3.12, Node.js 20, npm, and a Python virtual environment. PostgreSQL 16 is optional for local development and required for validating concurrency behavior.

```bash
git clone REPOSITORY_URL campusops
cd campusops
python3 -m venv .venv
source .venv/bin/activate
bash scripts/setup.sh
bash scripts/start.sh
```

Open `http://127.0.0.1:8001`. Other devices on the same trusted network can use `http://<host-lan-ip>:8001` if the firewall permits port 8001.

Local databases, uploads, compiled assets, dependencies, screenshots, caches, and `.env` files are ignored. Never commit real complaint data, user contact details, credentials, or uploaded photographs.

## Branch and review workflow

1. Branch from the team's agreed integration branch using a short descriptive name, such as `feature/notification-outbox` or `fix/reopen-permissions`.
2. Keep each change focused. Include migrations whenever models change.
3. Update the relevant contract or milestone document when behavior or scope changes.
4. Run `bash scripts/check.sh` before opening a pull request.
5. Explain the user-visible behavior, validation performed, migrations/configuration required, and known limitations in the pull request.

Do not commit generated `frontend/dist`, `node_modules`, `data`, `test-results`, or Python cache directories. Planning PDFs and diagrams under `deliverables/` are intentional shared artifacts.

## Implementation rules

- Enforce permissions and workflow transitions in the backend. UI visibility is never an authorization boundary.
- Preserve the audit trail; do not update operational state without a corresponding action record.
- Require the current work-order revision for mutations and return a conflict for stale writes.
- Keep reports submitted by different people distinct, even when they later share an incident.
- Treat priority and deadlines as provisional until facility authorities approve them.
- Do not claim that a notification was received merely because delivery was attempted.
- Do not add sensor, energy, or predictive-maintenance features to the submitted scope without revising the project scope.

## Tests

`bash scripts/check.sh` runs Django checks, migration-drift checks, backend tests, TypeScript validation, and a production frontend build.

SQLite is the fast default. PostgreSQL exercises two additional simultaneous-request tests. Set `DATABASE_URL` to a PostgreSQL database whose role can create a test database, then run `python manage.py test operations`.

For browser checks, start CampusOps and run:

```bash
PLAYWRIGHT_BROWSERS_PATH=/tmp/campusops-browsers python -m playwright install chromium --only-shell
PLAYWRIGHT_BROWSERS_PATH=/tmp/campusops-browsers python scripts/browser_smoke.py
```

The browser suite writes ignored screenshots and creates clearly labelled demonstration records. Do not point it at institutional or production data.

## Configuration and migrations

Copy values from `.env.example` into your shell or environment manager; Django does not load `.env` automatically. Never commit secrets. Use `python manage.py makemigrations operations` for intentional model changes and inspect generated migrations before committing them.

Production deployment is outside the submitted scope. Before public or institutional deployment, replace the development server, disable debug mode, restrict allowed hosts, configure HTTPS and secure secrets, add login throttling/identity integration, and complete backup/restore and notification-worker validation.
