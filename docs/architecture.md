# Technical architecture

CampusOps is a modular Django application with a React single-page interface. Django serves the production frontend build and JSON API from the same origin. PostgreSQL is the intended shared database; SQLite is the zero-service local default. Complaint photographs and generated files use protected application storage rather than a public media route.

```text
Browser
  ├─ React interface
  └─ Django JSON API
       ├─ accounts and scoped permissions
       ├─ campus registry and responsibility mapping
       ├─ complaints and incidents
       ├─ work-order workflow and audit history
       └─ dashboard summaries
            ├─ PostgreSQL / SQLite
            └─ protected file storage
```

The application runs a Django web process alongside separately invoked automation commands. The automation module provides a durable notification outbox, retryable email delivery, overdue escalation sweeps, and maintenance occurrence generation. Operators schedule these commands externally; the web process does not run them automatically. Period report generation is outside the submitted scope. The high-level technical diagram is available as `deliverables/architecture.svg`; the authority-facing project view is `deliverables/project-overview.pdf`.

## Module ownership

| Path | Responsibility |
|---|---|
| `campusops/` | Django settings, URL routing, and WSGI entry point. |
| `operations/models.py` | Persistent domain model and database constraints. |
| `operations/services.py` | Authorization, priority/routing, complaint creation, transitions, and policy closure. |
| `operations/views.py` | HTTP parsing, scoped queries, JSON responses, and protected downloads. |
| `operations/management/commands/` | Idempotent evaluation seed and explicit no-response closure. |
| `operations/tests.py` | Workflow, permissions, validation, attachment, and policy behavior. |
| `operations/test_concurrency.py` | PostgreSQL-only simultaneous-request behavior. |
| `frontend/src/` | Responsive role-based interface and styles. |
| `scripts/` | Portable setup, start, verification, PostgreSQL, and browser helpers. |

## Core record flow

Creating a complaint opens an incident and one work order in a single transaction. The priority rule records a readable explanation, and the nearest applicable responsibility mapping selects the initial owner. Missing ownership leaves the work visible to a coordinator.

Every workflow mutation checks role, location/category scope, current state, and revision. The transition and its `ActionLog` commit together. Reporter-safe timelines exclude internal notes. Photographs are decoded, constrained, re-encoded, and served only after complaint-level authorization.

The API and state-transition details are in `docs/api-and-permissions.md`. Implementation coverage and scope boundaries are in `docs/milestones.md`.

## Data and deployment boundaries

The repository contains demonstration seed definitions, never the generated local database. `data/`, uploads, screenshots, compiled assets, and dependencies are reproducible and ignored.

The Docker image uses a Node build stage and a Python runtime stage. `compose.yaml` adds PostgreSQL and publishes the development app on port 8001 for trusted-LAN demonstrations. This configuration uses development credentials and Django's development server; it is not a production deployment specification.
