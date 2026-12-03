# CampusOps — Campus Facility Management

CampusOps brings campus complaints, service assignments, repair verification, and preventive maintenance into one role-based workspace. This repository contains the version 1.0 academic submission, with a Django backend, React interface, persistent records, and automated verification.

## Setup and launch

Use Python 3.12 and Node.js 20. Create or activate a virtual environment using your preferred tool, then run the setup script. The script installs development dependencies, builds the frontend, applies migrations, and loads demo accounts and the campus location catalog.

```bash
cd path/to/campusops
source /path/to/your/environment/bin/activate
bash scripts/setup.sh
```

Start the application:

```bash
bash scripts/start.sh
```

Open **http://127.0.0.1:8001** on the host computer. The server now binds to `0.0.0.0:8001`, so other devices on the same network can use the host computer's LAN address, for example **http://192.168.1.25:8001**. Run `hostname -I` on the host to find that address. Port 8001 is used because port 8000 was already occupied. The app serves the built React interface and the Django API from the same address. SQLite data and protected uploads persist under `data/`. The seed command can be rerun without deleting complaints or resetting changes/passwords.

If another device cannot connect, allow inbound TCP port 8001 in the host computer's firewall and check that both devices are on the same LAN. The development server is intended for a trusted local network only; use a proper production server, HTTPS, restricted `DJANGO_ALLOWED_HOSTS`, and authentication hardening before institutional deployment.

For interface development, run `npm run dev` inside `frontend/` while Django runs on port 8001. Vite proxies `/api` to Django. Use the built interface on port 8001 for the Django configuration link; the Vite server only proxies the API. The local server exposes the application to the same LAN, so use it only on a trusted network.

## Evaluation accounts

All newly seeded accounts use the password **`CampusOps@123`**. Enter the username and password on the sign-in screen. These accounts are supplied for assessment; institutional deployment requires managed accounts and unique credentials.

| Username | Role | What to try |
|---|---|---|
| `student` | Reporter | Submit and track complaints; confirm or reopen a repair. |
| `resident` | Second reporter | See that another reporter's complaints are inaccessible. |
| `engineer` | Engineer | Handle assigned campus work and assign a technician. |
| `technician` | Technician | See and act only on work assigned to this account. |
| `coordinator` | Coordinator | Review the campus queue and assign unowned work. |
| `admin` | Administrator | Use the campus registry and `/admin/` configuration. |

## Complaint workflow

1. Sign in as `student`, choose **New complaint**, and report a lighting issue in **Engineering Department 1 (ED1)**. Choose the building or area first, then its floor, room, or spot if listed. Each selection reveals the next level. Type the exact room or landmark when it is not listed. Equipment selection and a JPEG/PNG photo are optional.
2. Record the tracking number, then sign out and sign in as `coordinator`. Open the unassigned report and assign it to `engineer`.
3. Sign in as `engineer`. Open the report and select **Acknowledge task → Start work → Mark resolved**. Add a repair summary.
4. Sign in as `student` again. Open the report and **Confirm resolution**, or choose **Issue still exists** and give a reopening reason.
5. Review the activity timeline. Staff-only notes are hidden from reporters.

To demonstrate technician handover, use **Assign / reassign** as an engineer/coordinator, choose **Ravi Kumar**, and give a reason. The technician then sees the work in **My work**. No service-category owner is seeded; new reports remain visible for coordinator assignment until a real category-to-team roster is configured. Old demo locations are hidden from new intake but remain attached to historical complaints.

Location selection follows the same hierarchy in complaints, maintenance schedules, report filters, and exports. The existing `Location.parent` relationship stores this hierarchy; no new database migration is required. Administrators can add actual floors, rooms, corridors, or staircases in `/admin/` under **Locations**, setting their parent to the relevant building or floor (shared spots can use the existing Room kind). The seed catalog provides buildings and outdoor areas without inventing room numbers. Adding specific places creates database records, while existing complaints continue referencing their original location. Selecting a whole area in reports includes its descendants.

## Features

- Session login/logout, CSRF protection, five role types, and server-side location/category permissions.
- Responsive React overview, complaint lists with search/filters/pagination, task details, activity timeline, registry, maintenance management, and feature overview.
- Persistent complaints, incidents, work orders, protected photographs, and action history.
- Submission idempotency, legal state transitions, assignment validation, required repair summaries, and optimistic revision checks.
- Acknowledgement, progress, waiting-for-parts, resolution, reporter verification, and reopening.
- Explicit provisional no-response policy closure after 72 hours, using an audited management command.
- Rule-based priority with full audit history and staff override; nearest configured owner routing; provisional response/resolution deadlines and overdue visibility.
- Durable notification outbox with in-app and email delivery, retry backoff, and dead-letter handling.
- In-app notification bell with live unread badge; email adapter using Django's mail backend.
- Overdue sweep with three-level escalation chain; idempotent escalation events survive worker restarts.
- Asset service history with repair records and fault recurrence detection (90-day canonical-aware window).
- Preventive maintenance schedules with catch-up / skip-missed policies, checklist templates, and recurring occurrence generation.
- Checklist-based inspections with immutable snapshots, finding tracking, and direct repair work order generation.
- Shared incident linking with atomic merge, circular reference prevention, and strict deadline/priority reconciliation.
- Dedicated Maintenance management view for preventive schedules, overdue/upcoming occurrences, and checklist completion.
- Reconciled period metrics engine with mathematical deduplication ratios, SLA compliance rates, and median durations strictly excluding open cases.
- Interactive Reports & Analytics management dashboard in React with presets (7d, 30d, 90d, custom), location/category filters, and workload distribution meters.
- Export engine supporting CSV and JSON formats with an auditable ReportRun ledger, path traversal protection, and a staging worker scheduler.
- Incident-aware NLP complaint classifier and evaluation suite guaranteeing zero train-test data leakage across duplicate reports.
- Evaluated hybrid triage gate with deterministic safety keyword overrides and confidence thresholding. Live intake keeps rule-based priority and stores a versioned NLP suggestion for staff review when a trained model is available.
- Idempotent demonstration configuration and migrations. PostgreSQL connection support and local container configuration are provided.

M1 (application foundation), M2 (complete complaint journey), M3 (triage, notifications, and escalation), M4 (equipment history, maintenance, and incident linking), M5 (reconciled period metrics, reports, and exports), and Stage 6 (NLP intelligence extension) are implemented. The detailed checklist and evidence are in [docs/milestones.md](docs/milestones.md).

## Provisional workflow policy

Categories: lighting, electrical, HVAC, plumbing, safety, and other. A reported possible safety concern produces Urgent priority for staff review; an explicit immediate hazard in the description produces Critical priority. Essential-service descriptions and night-time staircase lighting can also produce Urgent priority. Otherwise the request is Normal. Staff can correct a priority with an audited reason. These rules are illustrative and have not been validated as campus emergency policy.

Provisional deadlines run continuously from submission: Critical acknowledgement 15 minutes / resolution 4 hours; Urgent 2 hours / 24 hours; Normal 8 hours / 72 hours. Reassignment, waiting, and reopening do not reset deadlines. Staff cannot silently close a reporter's repair in the normal workflow.

After a repair remains unverified for 72 hours, a coordinator/administrator may explicitly run:

```bash
python manage.py close_unverified --actor coordinator
```

The command records policy closure in the timeline and permits later reopening. It is repeatable and scoped to the chosen staff account. It is **not** automatically scheduled by the supplied scripts. A supervisor should review the provisional policy before institutional use.

To generate an auditable period report or raw data export via CLI:

```bash
python manage.py generate_period_report --type monthly_service --format csv
python manage.py generate_period_report --type raw_complaints --format json --actor coordinator
```

To run the incident-aware NLP evaluation comparing the rule baseline vs. statistical classifier:

```bash
python manage.py evaluate_nlp
# or for JSON output:
python manage.py evaluate_nlp --json
```

To train the advisory live classifier, run `python manage.py train_nlp`. It combines the 44 curated examples with 72 additional labeled synthetic examples in `datasets/complaints_synthetic.csv`, saves a local model under `data/`, and prints incident-separated holdout metrics for both the statistical model and a hybrid suggestion using domain terms. Individual holdout predictions go to `data/nlp_holdout_results.csv`; use `--csv` and `--output-csv` to choose other paths. New complaints store the hybrid's suggested category, priority, source, model version, and uncalibrated model scores; staff can see them in complaint details. Suggestions never change priority, routing, or deadlines. These synthetic examples do not establish real-world accuracy. Collect and label real campus complaints before considering automatic triage.

## Database options

SQLite is the default for self-contained local assessment. Set `DATABASE_URL` to use PostgreSQL without changing application code:

```bash
export DATABASE_URL=postgresql://campusops:YOUR_PASSWORD@127.0.0.1:5432/campusops
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8001
```

With Docker available, run `docker compose up --build`. The multi-stage image builds the frontend, installs the backend, starts PostgreSQL, applies migrations, and loads demo data. The application is available on port 8001. This is a development configuration; PostgreSQL migration and workflow tests were verified separately against an isolated PostgreSQL 16 instance.

Environment settings are documented in `.env.example`; Django reads exported environment variables, not the file automatically. Do not copy production credentials into the repository. `DJANGO_DEBUG=0` requires a separately configured secret key and proper static hosting; the development server is for local demonstration.

## Backup, restore, and disaster recovery

To perform an atomic, coordinated backup of the database and media assets:

```bash
bash scripts/backup.sh
```

To restore from an existing backup archive:

```bash
bash scripts/restore.sh data/backups/campusops_backup_<TIMESTAMP>.tar.gz
```

To execute an automated end-to-end backup and restore verification drill:

```bash
python scripts/verify_backup_restore.py
```

## Staging deployment

To bootstrap a containerized staging environment with PostgreSQL 16, Django Gunicorn web service, and background automation worker, first set the required `CAMPUSOPS_DB_PASSWORD`, `CAMPUSOPS_SECRET_KEY`, and `CAMPUSOPS_ALLOWED_HOSTS` values described in the runbook:

```bash
docker compose -f deploy/docker-compose.staging.yml up -d --build
```

Detailed operational runbooks, disaster recovery procedures, and secret rotation steps are documented in [docs/staging-and-runbook.md](docs/staging-and-runbook.md).

## Verification

```bash
bash scripts/check.sh
```

PostgreSQL adds two real simultaneous-request tests: concurrent duplicate submissions and concurrent stale actions. These are skipped under SQLite because its locking semantics differ. For an existing PostgreSQL test database, set `DATABASE_URL` and run the same Django tests; the database role needs permission to create its test database.

Browser acceptance tools use your existing environment as well:

```bash
PLAYWRIGHT_BROWSERS_PATH=/tmp/campusops-browsers python -m playwright install chromium --only-shell
PLAYWRIGHT_BROWSERS_PATH=/tmp/campusops-browsers python scripts/browser_smoke.py
```

Start the app first. This check creates a clearly named test report and updates demo work, exercises all five roles, and saves desktop/mobile screenshots under `test-results/`. Repeated runs preserve existing work. If browsers or local sockets are sandbox-restricted, run the test with the required environment permission rather than changing app permissions.

## Project structure

```text
campusops/                 Django configuration and SPA entry point
operations/                Domain records, permissions, workflow, API, seed and tests
automation/                Outbox processor, overdue sweeps, scheduled tasks and reports
frontend/src/              React application and responsive styles
scripts/                   Backup, restore, verification and startup scripts
deploy/                    Dockerfile and staging docker-compose configurations
docs/                      Architecture, API, runbooks, usability study, and BTP evaluation
deliverables/              Preserved plans, PDFs, diagrams, and prototype status tracker
data/                      Local database, exports, backups, and protected uploads
```

Team conventions and review expectations are in [CONTRIBUTING.md](CONTRIBUTING.md). The technical structure is summarised in [docs/architecture.md](docs/architecture.md), the API/permission contract is in [docs/api-and-permissions.md](docs/api-and-permissions.md), staging runbooks are in [docs/staging-and-runbook.md](docs/staging-and-runbook.md), the pending usability study protocol is in [docs/pilot-and-usability-study.md](docs/pilot-and-usability-study.md), and the final BTP evaluation and demonstration guide is in [docs/final-release-and-btp-evaluation.md](docs/final-release-and-btp-evaluation.md).

The core software milestones are implemented. Staging deployment, live campus policy approval, and the supervised pilot still require evidence in the target environment. Telemetry ingestion, IoT sensor connectors, and BMS continuous streaming are out of scope.

## Android app over local Wi-Fi

Install [CampusOps-Android.apk](deliverables/android/CampusOps-Android.apk) on an Android 8.0+ phone. Keep the phone and laptop on the same Wi-Fi, run `bash scripts/start-mobile.sh`, and enter the laptop address in the app's **Server** setting. The laptop provides the application and database; no public hosting is required. See the [Android installation guide](deliverables/android/README.md) for installation, connection troubleshooting, and rebuild instructions.
