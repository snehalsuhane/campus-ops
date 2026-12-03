# Technical architecture

CampusOps is a modular Django application with a React single-page interface. Django serves the production frontend build and JSON API from the same origin. PostgreSQL is the intended shared database; SQLite is the zero-service local default. Complaint photographs and generated files use protected application storage rather than a public media route.

```text
Browser
  ├─ React interface (dashboard, complaints, maintenance, reports)
  └─ Django JSON API & Background Tasks
       ├─ accounts and scoped permissions
       ├─ campus registry and responsibility mapping
       ├─ complaints, canonical incidents, and work orders
       ├─ priority decisions and audit history
       ├─ notification outbox and 3-tier escalation engine
       ├─ asset service history, schedules, and occurrence checklists
       ├─ reconciled period metrics and asynchronous ReportRun exports
       ├─ live hybrid NLP intake priority plus incident-aware evaluation
       └─ background tasks (outbox, sweeps, maintenance, reports)
            ├─ PostgreSQL / SQLite
            ├─ protected photo storage
            └─ data/exports/ (auditable report files)
```

The staging runtime uses Django WSGI through Gunicorn and the scheduler in `automation/worker.py`; local development uses Django’s development server. Tasks may also be invoked through management commands. The high-level technical diagram is available as `deliverables/architecture.svg`; the authority-facing project view is `deliverables/project-overview.pdf`.

## Module ownership

| Path | Responsibility |
|---|---|
| `campusops/` | Django settings, URL routing, and WSGI entry point. |
| `operations/models.py` | Persistent domain model (Complaints, WorkOrders, PriorityDecisions, Schedules, ReportRuns). |
| `operations/services.py` | Authorization, complaint lifecycle, period metrics engine, report execution, and incident linking. |
| `operations/nlp_live.py` | Versioned live TF-IDF/logistic regression plus contextual domain rules; cached bundled-model fallback. |
| `operations/classifier.py` | Incident-aware dataset splitting, pure-Python TF-IDF vectorizer, and hybrid safety triage gate. |
| `operations/views.py` | HTTP parsing, scoped queries, JSON responses, and path-traversal-hardened file streaming. |
| `operations/management/commands/` | Idempotent demo seed, policy closure, maintenance generation, period reports, and NLP evaluation. |
| `automation/tasks.py` | Outbox processor, overdue escalation sweep, maintenance occurrence generator, and scheduled report tasks. |
| `operations/tests.py` | Backend workflow, security, resilience, and NLP tests. The full operations suite ran 69 tests on 30 November 2026, with 2 PostgreSQL-only tests skipped under SQLite. |
| `operations/test_concurrency.py` | PostgreSQL-only simultaneous-request behavior. |
| `frontend/src/` | Responsive role-based interface, maintenance calendar, and management reports dashboard. |
| `scripts/` | Portable setup, start, check, coordinated backup/restore, verification drill, PostgreSQL, and browser helpers. |
| `deploy/` | Multi-stage Dockerfile and containerized staging deployment (`docker-compose.staging.yml`). |

## Core record flow

Creating a complaint opens an incident and one work order in a single transaction. The priority rule records a readable explanation, and the nearest applicable responsibility mapping selects the initial owner. Missing ownership leaves the work visible to a coordinator.

Every workflow mutation checks role, location/category scope, current state, and revision. The transition and its `ActionLog` commit together. Reporter-safe timelines exclude internal notes. Photographs are decoded, constrained, re-encoded, and served only after complaint-level authorization.

The API and state-transition details are in `docs/api-and-permissions.md`. Implemented milestones are in `docs/milestones.md`. Detailed specifications for M5 reporting and Stage 6 NLP are in `docs/m5-reporting-and-intelligence.md`. Staging runbooks and disaster recovery procedures are in `docs/staging-and-runbook.md`. The pending usability study protocol is in `docs/pilot-and-usability-study.md`. The final demonstration guide and capstone evaluation report are in `docs/final-release-and-btp-evaluation.md`.

## Data and deployment boundaries

The repository contains demonstration seed definitions, never the generated local database. `data/`, uploads, exports, backups, screenshots, compiled assets, and dependencies are reproducible and ignored.

The multi-stage Docker image uses a Node build stage and a Python runtime stage. Local development can run with SQLite zero-configuration (`./scripts/start.sh`) or development Docker Compose on port 8001 (`compose.yaml`). Staging deployment runs an isolated PostgreSQL 16 Alpine container, Django web application, and background automation worker with health checks (`deploy/docker-compose.staging.yml`). Operational runbooks, database migration guidelines, and disaster recovery procedures are documented in `docs/staging-and-runbook.md`.

## Android LAN client

The native Android wrapper and background notification service connect to the same Django application over local Wi-Fi. `scripts/start-mobile.sh` runs the local server and an in-app-only outbox worker; staging uses `automation/worker.py`. The account-scoped cursor feed preserves notification identity across retries, and notification taps open the corresponding complaint in the web interface. Installation and runtime limitations are documented in `deliverables/android/README.md`.
