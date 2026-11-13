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
       ├─ incident-aware NLP classifier and hybrid safety triage gate
       └─ background tasks (outbox, sweeps, maintenance, reports)
            ├─ PostgreSQL / SQLite
            ├─ protected photo storage
            └─ data/exports/ (auditable report files)
```

The runtime operates with Django WSGI/ASGI serving the API and React interface, alongside background tasks callable via Celery Beat, cron, or explicit management commands. The high-level technical diagram is available as `deliverables/architecture.svg`; the authority-facing project view is `deliverables/project-overview.pdf`.

## Module ownership

| Path | Responsibility |
|---|---|
| `campusops/` | Django settings, URL routing, and WSGI entry point. |
| `operations/models.py` | Persistent domain model (Complaints, WorkOrders, PriorityDecisions, Schedules, ReportRuns). |
| `operations/services.py` | Authorization, complaint lifecycle, period metrics engine, report execution, and incident linking. |
| `operations/classifier.py` | Incident-aware dataset splitting, pure-Python TF-IDF vectorizer, and hybrid safety triage gate. |
| `operations/views.py` | HTTP parsing, scoped queries, JSON responses, and path-traversal-hardened file streaming. |
| `operations/management/commands/` | Idempotent demo seed, policy closure, maintenance generation, period reports, and NLP evaluation. |
| `automation/tasks.py` | Outbox processor, overdue escalation sweep, maintenance occurrence generator, and scheduled report tasks. |
| `operations/tests.py` | Comprehensive test suite (58 tests covering M1–M5 workflows, security checks, and NLP models). |
| `operations/test_concurrency.py` | PostgreSQL-only simultaneous-request behavior. |
| `frontend/src/` | Responsive role-based interface, maintenance calendar, and management reports dashboard. |
| `scripts/` | Portable setup, start, verification, PostgreSQL, and browser helpers. |

## Core record flow

Creating a complaint opens an incident and one work order in a single transaction. The priority rule records a readable explanation, and the nearest applicable responsibility mapping selects the initial owner. Missing ownership leaves the work visible to a coordinator.

Every workflow mutation checks role, location/category scope, current state, and revision. The transition and its `ActionLog` commit together. Reporter-safe timelines exclude internal notes. Photographs are decoded, constrained, re-encoded, and served only after complaint-level authorization.

The API and state-transition details are in `docs/api-and-permissions.md`. Implemented and pending milestones are in `docs/milestones.md`.

## Data and deployment boundaries

The repository contains demonstration seed definitions, never the generated local database. `data/`, uploads, screenshots, compiled assets, and dependencies are reproducible and ignored.

The Docker image uses a Node build stage and a Python runtime stage. `compose.yaml` adds PostgreSQL and publishes the development app on port 8001 for trusted-LAN demonstrations. This configuration uses development credentials and Django's development server; it is not a production deployment specification.
