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

## M3 — Triage and escalation: partial

- [x] Basic priority rules, rule identifier, and readable reason.
- [x] Nearest matching ownership route; unowned reports remain in coordinator-visible work.
- [x] Provisional acknowledgement/resolution deadlines and overdue counts.
- [x] Basic role-scoped dashboard, search/filter queues, and pagination.
- [ ] Editable priority policies and audited priority override.
- [ ] Durable notification outbox, delivery attempts, email integration, retries.
- [ ] Worker/scheduler, deadline escalation, and restart/recovery checks.
- [ ] Operational review and pilot-ready release gate.

M3 is not marked complete. Dashboard visibility does not imply notification delivery or real escalation.

## Later milestones: pending

M4: scheduled maintenance/checklists, equipment service views beyond inventory, shared-incident linking, recurrence. M5: reconciled period metrics, exports, optional evaluated NLP. M6: hosting/restore, usability or pilot evaluation, institutional deployment hardening and final handover.

## Next implementation slice

Add editable policies and priority overrides, then the database-backed notification outbox and worker. Generate escalation events from stored deadlines, make events idempotent, and verify worker restart and failed-delivery recovery. Complete M3 before adding maintenance scheduling.
