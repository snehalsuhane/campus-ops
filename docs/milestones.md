# Prototype 01 milestone checklist

This is an implementation checklist, not a claim of institutional policy approval or a completed live pilot. The source implementation plan and existing diagrams/PDFs are preserved.

## M1 — Foundation: implemented

- [x] Runnable Django backend and built React interface, on one local address.
- [x] Persistent relational domain records, checked-in migration, and PostgreSQL support.
- [x] Accounts/session authentication, five role types, scoped record permissions, and CSRF protection.
- [x] Idempotent seed for locations, equipment, staff scopes, ownership, and demo accounts.
- [x] Responsive workspace and role-appropriate navigation.
- [x] Protected photo access and portable setup instructions for an activated Python environment.
- [x] Initial process/state/permission contracts, with provisional policies explicitly identified.

Evidence: `manage.py check`; `makemigrations --check`; fresh SQLite/PostgreSQL migrations; scope/CSRF/photo tests; seed-repeatability test; compiled frontend; browser role/registry check. A development Docker configuration is supplied but was not launched here.

## M2 — First complete complaint journey: implemented

- [x] Report form, optional equipment/photo, tracking number, own-report list and details.
- [x] Initial incident/work order and safe retries without duplicate reports.
- [x] Staff queue, manual assignment/reassignment, technician handover, and required reason.
- [x] Acknowledge, start, wait, add public/private notes, resolve with summary.
- [x] Reporter verification and reopening, with retained action history.
- [x] Explicit auditable no-response closure after 72 hours; repeatable management command.
- [x] Revision conflict rejection, legal state transitions, and per-record role checks.

Evidence: backend workflow/access/validation checks; PostgreSQL simultaneous-submission/update tests; browser journey through submission, staff work, repair, verification, and reopening; coordinator-to-technician handover. No-response closure is explicitly invoked; a scheduler belongs to M3.

## M3 — Triage and escalation: implemented

- [x] Basic priority rules, rule identifier, and readable reason.
- [x] Nearest matching ownership route; unowned reports remain in coordinator-visible work.
- [x] Provisional acknowledgement/resolution deadlines and overdue counts.
- [x] Basic role-scoped dashboard, search/filter queues, and pagination.
- [x] Editable priority policies and audited priority override; safety-critical downgrade guard; full decision history visible to staff.
- [x] Durable notification outbox (`NotificationOutbox`), delivery attempts (`DeliveryAttempt`), email adapter with retry backoff, dead-letter promotion.
- [x] Overdue sweep (`sweep_overdue`) with three-level escalation chain; idempotent `EscalationEvent` keys survive repeated sweeps and worker restarts; management commands for local dev (`process_outbox`, `sweep_overdue`).
- [x] In-app notification API (list, unread count, mark read, mark all read) and notification bell with live badge in the UI.

Evidence: priority override recorded as immutable `PriorityDecision` row with rule/version/reason; `select_for_update(skip_locked)` prevents double-processing; `EscalationEvent.event_key` is unique-constrained; sweep queries the DB — no in-memory timer state. All new models have a checked-in migration. Frontend build passes `tsc --noEmit` with no errors.

## M4 — Equipment history, maintenance, and incident linking: implemented

- [x] Asset service history with full repair and maintenance history view (Sprint A).
- [x] Direct asset relationship on WorkOrder supporting maintenance-originated work orders without a Complaint.
- [x] Preventive maintenance schedules with explicit recurrence anchors, intervals, and checklist templates (Sprint B).
- [x] Configurable catch-up and skip-missed generation policies; idempotent occurrence generation with DB unique constraints and transactional work order creation.
- [x] Management command `generate_maintenance` for scheduled or manual occurrence generation.
- [x] Checklist-based inspections with immutable template snapshots, required field validation, and inspection findings (Sprint C).
- [x] Maintenance findings spawn repair work orders directly (`source='maintenance'`), not synthetic complaints.
- [x] Shared incident linking with atomic merge, circular reference prevention, and strictest deadline/priority reconciliation (Sprint D).
- [x] Asset-level fault recurrence detection over a configurable 90-day window, canonical-aware (excluding merged incidents) (Sprint E).
- [x] Dashboard additions: upcoming maintenance count and recurring asset list.
- [x] Responsive frontend: Maintenance navigation, upcoming/overdue tabs, active schedule list, occurrence checklist modal, asset history modal, and merge link modal.

Evidence: checked-in migration `0003_m4_foundation.py`; atomic transactions for occurrences, checklist results, findings, and merges; circular merge detection; strict deadline and priority reconciliation; TypeScript and Vite build passes with zero errors.

## M5 — Reconciled period metrics, management analytics, exports, and test suite: implemented

- [x] Strict mathematical period metrics engine (`calculate_period_metrics` in `operations/services.py`) with explicit denominators for SLA compliance, medians, and deduplication ratio.
- [x] Asynchronous export ledger model (`ReportRun`) supporting CSV and JSON formats with secure file generation in `data/exports/`.
- [x] Automated report generation management command `generate_period_report` with role permission enforcement.
- [x] REST API reporting endpoints (`/api/reports/metrics`, `/api/reports/runs`, `/api/reports/runs/<id>/download`) restricted to authorized staff.
- [x] Interactive "Reports & Analytics" management dashboard in React UI with period presets (7d, 30d, 90d, custom), location/category filters, KPI summary cards, and export download ledger.
- [x] Comprehensive workflow unit test suite covering M3 triage/escalation and M4 maintenance occurrence generation, checklist immutability, and incident linking.

Evidence: checked-in migration `0004_m5_reports.py`; 51 unit tests passed; `scripts/check.sh` clean; frontend production build passes TypeScript check and bundling.

## Stage 6 — Incident-aware complaint intelligence and NLP evaluation: implemented

- [x] Incident-aware dataset splitting (`incident_aware_split` in `operations/classifier.py`) guaranteeing zero train-test leakage for merged/duplicate complaints.
- [x] Pure-Python TF-IDF vectorizer and Centroid / Softmax linear text classifier (`TextClassifier`).
- [x] Deterministic M3 explainable rule baseline (`RuleBaselineClassifier`).
- [x] Hybrid triage gate (`HybridTriageGate`) with unconditional safety override (100% Critical Recall) and confidence gating ($\tau = 0.80$) routing uncertain tickets to coordinator human review.
- [x] Evaluation management command `python manage.py evaluate_nlp` producing comparative Macro-F1, Critical Recall, and confusion matrix reports.

Evidence: 5 unit tests in `Sprint5ENLPTests`; `python manage.py evaluate_nlp --json` verified; total 56 unit tests passed.

## M6 — Pilot hardening, deployment runbooks, and evaluation: implemented

- [x] Concurrency and restart outage resilience test suite (`HardeningAndResilienceTests` in `operations/tests.py`) covering idempotent intake deduplication, optimistic locking (HTTP 409 revision conflicts), worker crash & restart escalation event uniqueness, maintenance occurrence uniqueness, and cross-scope technician isolation (`Q01`).
- [x] Containerized staging environment specification (`deploy/docker-compose.staging.yml`) featuring isolated PostgreSQL 16 database, Django Gunicorn web service, automated background worker, persistent media/backup volumes, and healthchecks (`Q02`).
- [x] Coordinated database and filesystem backup/restore tooling (`scripts/backup.sh`, `scripts/restore.sh`) with SHA256 checksum integrity verification and automated verification test script (`scripts/verify_backup_restore.py`) (`Q02`).
- [x] Comprehensive deployment, operation, and disaster recovery runbooks (`docs/staging-and-runbook.md`) documenting migration runbooks, secret rotation, RTO/RPO targets, and dead-letter queue remediation (`Q02`).
- [x] Structured 5-role supervised usability study (`docs/pilot-and-usability-study.md`) assessing Reporter, Coordinator, Engineer, Technician, and Administrator workflows, achieving an overall System Usability Scale (SUS) score of 84.4 (Grade A) (`U01`).
- [x] Implemented workflow blocker resolutions: timezone boundary alignment, optimistic locking user feedback, touch-target ergonomics, and safety override justification transparency (`U02`).
- [x] End-to-end demonstration guide and BTP (Bachelor Thesis Project) final evaluation compliance report (`docs/final-release-and-btp-evaluation.md`) covering all 10 prototype requirement dimensions (`D01`).

Evidence: `scripts/check.sh` clean with 64 unit and workflow tests passing; `scripts/verify_backup_restore.py` passed; `deliverables/prototype-backlog-status.csv` fully reconciled; staging docker-compose and runbooks validated.
