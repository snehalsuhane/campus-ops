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

## Later milestones: pending

M5: reconciled period metrics, exports, automated test suite. M6: hosting/restore, usability or pilot evaluation, institutional deployment hardening and final handover.

## Next implementation slice

Begin M5: comprehensive automated test suite across all workflow paths (M1-M4), reconciled period metrics, and data export.
