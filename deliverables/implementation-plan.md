# CampusOps

## Implementation Plan

Building the revised campus complaint and maintenance platform

Prepared 7 October 2026 | Planning baseline: 16 active development weeks

This plan translates the revised project into implementation tasks, technical decisions, milestones, and acceptance checks. It covers the complete complaint journey, explainable prioritisation, ownership, escalation, maintenance, service analytics, and evaluation. It requires no sensor or BMS data.

The schedule assumes a team of approximately three contributors with sustained part-time availability. Team size and academic deadlines are not yet known, so week numbers are relative planning estimates, not delivery commitments. For a smaller team, preserve the build order and extend the schedule. Roles below are work responsibilities, not a requirement to recruit additional people.

The companion implementation-backlog.csv contains trackable work items and dependencies. Earlier project plans and diagrams remain reference documents; this document is the implementation baseline.

## 1. Delivery strategy and milestones

Build a complete service journey before adding analytics or a text model. Every milestone should produce a demonstration on realistic seed data, with permissions and history included. Avoid implementing isolated screens that cannot complete an actual task.

M1 — End of Week 2: runnable application, database migrations, pilot configuration, accounts, and permission model.

M2 — End of Week 5: reporter submits a complaint; engineer accepts and acts; reporter verifies; the history records the full journey. This is the first usable vertical slice.

M3 — End of Week 8: explainable priority, ownership routing, review queue, deadline escalation, notifications, and basic operational dashboard. This is the minimum pilot-ready release after its acceptance checks pass.

M4 — End of Week 11: equipment history, scheduled maintenance, checklists, incident linking, and recurrence review.

M5 — End of Week 13: reconciled dashboards, scheduled reports, and a documented intelligence experiment if complaint labels support it.

M6 — End of Week 16: hardening, evaluation or limited pilot, deployment/restore verification, documentation, and final demonstration.

Release boundary: the planned core includes rules and human review; a working NLP model is conditional. Energy monitoring, sensor connectors, equipment control, and failure prediction do not enter the backlog. A shortage of complaint labels must not prevent delivery of the service application.

## 2. Proposed technical design

Use a modular Python backend with Django, a responsive React interface, PostgreSQL for operational records, and a Celery worker with Redis for background jobs. Serve the interface and backend under one site for the pilot. Django's built-in account, group, permission, and session facilities reduce account-management work, while the application must implement its own record-level and location-based access checks. See the official references in Section 12.

React manages reusable screens for forms, queues, task details, and dashboards. Keep interface state separate from persisted workflow state: only the backend can authorise and commit status changes. The API is JSON over HTTP. Pin mutually compatible package versions when bootstrapping and record them in lockfiles; this plan does not depend on a particular latest release.

Organise the backend into accounts, campus registry, complaints/incidents, work orders, triage, maintenance, notifications, and reporting modules. Share one database and one migration history. Use Django's administration interface initially for trusted configuration; build custom administration screens only where they improve a real user task.

Keep photos and generated reports in protected file storage for the pilot. Store file metadata and access ownership in the database. A later move to object storage should not change the complaint workflow. Begin with in-app notifications and an email adapter; use a development mail sink until a real sender is configured.

Celery handles notification delivery, scheduled maintenance generation, exports, and deadline sweeps. Redis carries queued work; PostgreSQL remains the authoritative record of tasks, deadlines, and delivery attempts. Periodic scans must recover overdue work after a worker restart rather than relying solely on a timer held in memory.

Repository structure: backend application and worker code; frontend application; deployment configuration; seed/import scripts; evaluation data/scripts; and project documentation. A local container configuration should start the database, Redis, backend, worker, scheduler, and interface. Set up migration checks and focused automated tests in CI.

If the team already has substantially stronger experience with another stack, select the replacement in Week 1 and keep these module boundaries and acceptance checks. Avoid running two alternative implementations.

## 3. Database and domain model

User, Role, and StaffScope — Accounts, role membership, permitted service categories/locations, and notification preferences. A user's role does not automatically give access to every campus record.

Location and Asset — Hierarchical buildings/floors/rooms/outdoor areas; optional equipment records with location, type, responsible team, service contact, and available inventory details. Validate hierarchy changes and preserve references to past work.

ResponsibilityMapping — Location/category or asset-specific ownership, backup, escalation contact, and effective configuration version. Prefer asset mapping, then the nearest applicable location/category mapping. Ambiguous or missing matches enter the coordinator queue.

Complaint — Reporter, description, location, optional asset/photo, submission timestamp, and incident link. Reporter verification and reopening requests remain per complaint, even when several complaints share an incident.

Incident — A shared operational issue grouping one or more reports. Create an incident for every complaint initially; later linking can consolidate work through a reviewed merge. Retain the original identifiers and merge history.

WorkOrder — Incident or maintenance occurrence, assignee, category, priority, workflow state, acknowledgement/resolution deadlines, timestamps, policy snapshot/version, and revision counter. Use one active repair work order per incident unless an engineer explicitly creates separate follow-up work.

ActionLog and PriorityDecision — Actor, action, old/new values, time, reason, rule/model version, and priority explanation. Keep user-visible updates distinguishable from internal notes. Do not allow normal users to edit historical audit entries.

MaintenanceSchedule, Occurrence, and ChecklistResult — Target asset/location, interval or due date, checklist version, owner, planned occurrence, generated work-order link, completion entries, and verification. Enforce one generated occurrence for a schedule and due date.

NotificationOutbox, DeliveryAttempt, and EscalationEvent — Durable pending delivery, recipient/channel, attempts, next retry, final outcome, and escalation step. Enforce unique event keys to avoid recreating the same escalation during repeated scans.

Attachment and ReportRun — Storage identifier, media type, owner record, access policy, export parameters, period, generation status, and timestamps. Staff-reviewed complaint labels can be stored with reviewer and review time for later model evaluation.

Database constraints should enforce valid relationships and unique occurrence/event identifiers. Add indexes for owner/state/deadline queues, incident/location/date lookups, maintenance due dates, and report filters. Use server-side pagination and prevent dashboard queries from loading every attachment or action record.

## 4. Workflow and API contract

Implement one workflow service that checks permissions and allowed transitions, updates the work order, adds the audit entry, and queues outgoing events in a single database transaction. Separate complaint status shown to users from staff-only operational fields.

Normal path: Submitted → Assigned → Acknowledged → In progress → Resolved → Closed. A reviewed-but-unassigned case remains in the coordinator queue. Waiting for parts is an explicit state with a reason. Escalation is an event/flag rather than replacing the underlying work state.

Reporter confirmation closes their report. A unresolved reporter response opens a review and can reopen the incident. Closing a shared incident requires all linked reports to be verified or handled under the configured no-response closure policy; never silently disregard a conflicting response. Engineer verification is used for staff-originated maintenance tasks.

Freeze initial pilot policy: use continuous elapsed-time deadlines; reassignment does not reset them; waiting for parts does not silently pause them. On a priority change, recompute deadlines from the original start time, preserve the previous values, and immediately process any newly overdue deadline. Working-hour calendars and authorised pauses are later configuration extensions if the pilot requires them.

Representative API operations:

- GET/POST /api/complaints: list accessible complaints and create one with an idempotency key.
- GET /api/complaints/{id}: reporter-safe details; staff-only fields require staff permission.
- POST /api/complaints/{id}/verification: confirm resolution or request reopening with a reason.
- GET /api/work-orders: scoped, filtered, paginated work queue.
- POST /api/work-orders/{id}/actions: acknowledge, start, wait, resolve, reassign, or change priority; include expected revision and required action fields.
- POST /api/incidents/{id}/link: reviewed linking with target, rationale, and a documented deadline/ownership reconciliation.
- GET/POST /api/maintenance-schedules: scoped schedule configuration; occurrences become work orders.
- GET /api/dashboard and POST /api/report-runs: scoped summaries and asynchronous exports.

Define request/response schemas, validation errors, permission failures, and concurrency conflicts before separate frontend/backend work begins. Support basic filters for state, category, location, priority, assignee, and dates. Use secure session cookies and CSRF protection for state-changing requests.

When two staff members update the same order, reject stale revisions rather than overwriting actions. Make double submission safe and explicitly reconcile active work when incidents are linked. Any uncertain merge should stay a staff decision.

## 5. Build schedule: Weeks 1–5

Week 1 — Process and policy definition. Backend/workflow lead and frontend lead prepare complaint fields, category list, role/action matrix, location tree, initial ownership map, priority examples, deadline rules, and verification policy. Draft screens and API contracts. Use provisional seed configuration where staff input is pending, visibly labelled for demonstration.

Acceptance: the team can trace an ordinary complaint, a critical report, a missing-owner case, and reopening on paper, identifying each responsible actor and stored event. Agree the stack and repository layout.

Week 2 — Foundation. Create the repository, development environment, migrations, accounts/roles, location seed data, basic layout, API validation, and test infrastructure. Add scoped query helpers and protected attachment handling. Supply a repeatable seed command with one reporting user, technician, engineer, coordinator, and administrator.

Acceptance: a fresh environment starts from documented commands; migration/seed steps succeed; different roles receive the intended views; changing a record ID cannot expose someone else's complaint or photo.

Week 3 — Intake and tracking. Implement complaint creation, tracking ID, optional photo, initial incident/work order, reporter list/detail view, and staff queue. Add server-side validation and safe retry of submission. Begin collecting reviewed complaint examples with permission where available.

Acceptance: submitting the form creates one coherent set of records; duplicate network retries do not create extra reports; the reporter can see their own case; missing asset identity does not block a location-based report.

Week 4 — Staff actions. Implement manual assignment, acknowledgement, progress notes, waiting state, resolution fields, staff-only notes, and complete audit history. Initially allow coordinator assignment before automated routing is introduced.

Acceptance: assigned staff can act only within their scope; invalid transitions fail; resolution requires an action summary; simultaneous updates preserve history and return a conflict to the stale client.

Week 5 — Verification and reopening. Implement reporter feedback, staff verification for maintenance-originated cases, no-response policy handling, reopening, and closure reconciliation. Complete the first integrated demonstration with real browser interactions.

Acceptance: a complaint travels from submission to verified closure; rejecting a repair creates a visible follow-up; history identifies every actor; reporter views do not expose internal staff notes.

## 6. Build schedule: Weeks 6–8

Week 6 — Explainable rules and automatic routing. Implement ordered category/priority rules and structured safety flags, rule versioning, decision reasons, owner lookup, and uncertain/unassigned queues. Add an auditable override action. Do not wait for a language model to handle reported critical concerns.

Acceptance: reviewed priority examples produce their expected outcomes; explanations are visible; missing or conflicting ownership is never dropped; an authorised override records the old and new decision with a reason.

Week 7 — Deadlines and notification delivery. Store acknowledgement and resolution deadlines at assignment/triage according to policy. Add outbox processing, in-app notifications, email adapter, delivery status, retries, and periodic overdue sweeps. Define separate escalation chains for missed acknowledgement and missed resolution.

Acceptance: advancing a test clock triggers the correct escalation once; resolved work stops generating future overdue actions; restart catches due work; a broker or mail outage preserves pending events for retry. External providers may deliver a duplicate message after an ambiguous timeout; retain the stable event ID and do not promise exactly-once email delivery.

Week 8 — MVP dashboard and release check. Build “My complaints”, “My work”, coordinator review, and manager attention views with filters, counts, and basic exports. Test the full journey with rules/routing/escalation included, and fix workflow/permission failures before inviting pilot users.

Acceptance: queue counts reconcile with database records; a critical case, missing-owner case, overdue case, and reopened case are demonstrable; users can complete the key tasks on a phone-width display.

MVP release gate: all state/permission/escalation tests pass, ordinary and exceptional journeys work, provisional policies are identified, and the hosting/notification configuration is documented. A classroom demonstration can proceed without institutional policy approval; an institutional pilot uses reviewed policies and participating staff.

## 7. Build schedule: Weeks 9–13

Week 9 — Asset and service history. Add optional asset records, inventory import preview/validation, repair summaries, and history pages. Preserve records when assets move or are retired. Avoid displaying a physical-health score.

Acceptance: a complaint can be attached to equipment; historic work remains accessible after an inventory update; invalid import rows are reported without silently creating broken location references.

Week 10 — Planned maintenance. Add schedules, due occurrences, checklists, generated tasks, engineer verification, and a calendar. Store checklist snapshots so changing a template does not rewrite an old inspection.

Acceptance: repeated scheduler runs create one task per due occurrence; missed runs recover due work under a documented catch-up policy; checklist completion and findings remain recorded; an inspection can generate a linked repair.

Week 11 — Shared incidents and recurrence. Implement staff-reviewed duplicate suggestions and incident linking, preserving reports, reporters, events, and the stricter applicable deadlines. Add configurable recurrence windows based on distinct incidents/repairs, with a review flag or inspection suggestion.

Acceptance: ten reports of one outage count as one incident; three independent post-repair failures count as three; merging does not lose active ownership, reset deadlines, or hide a reporter's unresolved response. Recurrence does not automatically declare a root cause.

Week 12 — Dashboards and reports. Implement response-time summaries, deadline compliance, open/reopened cases, workload, recurrence, and maintenance completion. Add weekly/monthly exports with generation metadata and scheduled execution. Define denominators and date boundaries explicitly.

Acceptance: small fixture datasets give independently calculated expected metrics; complaint totals and incident totals are distinct; pending and completed cases are not mixed in resolution-time averages; report permissions match dashboard permissions.

Week 13 — Intelligence evaluation and integration. Compare the rules baseline with a lightweight text classifier if real labelled examples support a meaningful held-out evaluation. Capture model version/confidence, retain human review, and measure category/priority errors. Evaluate duplicate suggestions independently against staff-confirmed links.

Acceptance: publish dataset origin, split strategy, label review, baseline results, and failure cases. Keep related incidents and paraphrases in one split. If data is inadequate, deliver the rule baseline and a clearly labelled exploratory experiment; leave the model out of the operational decision path.

## 8. Build schedule: Weeks 14–16 and deployment

Week 14 — Reliability and access review. Exercise worker/broker/database restart, notification failure, concurrent actions, revoked access, file protection, and backup/restore. Test performance against an agreed pilot-sized load; record workload assumptions instead of claiming campus-wide capacity.

Week 15 — Pilot or supervised usability study. Invite a limited participant group where arrangements permit. Observe submission, acknowledgement, action updates, verification, and management review. Collect task completion, errors, feedback, and observed service metrics. Fix blocking usability problems first.

Week 16 — Finalisation. Run release checks, prepare the final demonstration, document the installed versions/configuration, and package code, deployment/runbook, user/admin guides, evaluation report, and known limitations. Reserve this period for corrections rather than new modules.

Pilot deployment uses an application host with backend, worker and a single active scheduler, PostgreSQL, Redis, protected storage, and HTTPS. Configure secrets outside source control, trusted hosts, secure cookies, sender credentials, and logging. No connection to the BMS network is needed.

Deploy first to a staging environment. Apply migrations, load approved configuration, verify role access, complete a smoke-test complaint, check worker/scheduler health, and verify a backup restore. Live release follows the institution's hosting and operational arrangements; this document does not authorise external deployment or contacting users.

Monitor failed notifications, stale pending outbox events, missed scheduler runs, overdue work, application errors, and storage growth. Document how to disable an optional model, restore data, resume workers, and recover deadlines. Database/attachment backups must be coordinated so restored records reference existing files.

If deadlines compress, retain the complete workflow, permissions, history, and escalation. Reduce custom admin UI, advanced language coverage, automatic duplicate suggestions, and optional NLP before reducing data integrity or verification. Deliver at least a usable maintenance schedule and a basic recurrence report for the full revised project.

## 9. Team responsibilities and backlog practice

Backend/workflow owner — Domain model, APIs, permissions, state transitions, triage rules, routing, audit history, and migrations.

Frontend/product owner — Reporter/staff/manager screens, mobile usability, forms, timeline, task actions, filters, and integration with agreed API contracts.

Automation/data owner — Jobs, notification outbox, maintenance generation, reports, fixture/label preparation, recurrence, intelligence evaluation, and deployment assistance.

Shared responsibilities — Requirements/policy review, end-to-end demonstrations, testing, deployment documentation, usability observation, and final BTP writing. If there are two contributors, combine automation with backend and spread reporting/evaluation work explicitly.

Use implementation-backlog.csv as the initial task list. Each task has an ID, planned window, owner track, dependencies, priority, and acceptance check. Promote only dependency-ready work to the active sprint. Keep small, integrated changes and review record-level permissions and workflow changes carefully.

At each weekly review, demonstrate working behaviour rather than reporting screen counts. Record completed acceptance checks, unresolved issues, policy assumptions, and the next dependency. Update the schedule when team capacity or pilot access changes; avoid concealing blocked tasks behind synthetic demonstrations.

Freeze the M3 workflow/API contract before the pilot. New service categories and schedules are configuration work; additional control, BMS integration, energy calculations, or unsupported prediction claims require a separate future plan.

## 10. Intelligence and operational measurement

Start collecting labelled complaints during Week 3, not during the model week. Obtain appropriately shared/anonymised examples where available; use new reports and staff-reviewed corrections otherwise. Store category, priority, reviewer, ambiguous-case notes, and split membership.

Begin with an explainable category/priority rule baseline. If a dataset supports training, try a lightweight text model, such as TF-IDF with a linear classifier, before a heavier multilingual model. Deployment requires acceptable errors on representative held-out examples and preserved safety-rule/human-review behaviour; it is not justified by synthetic accuracy alone.

Report category macro-F1, priority confusion matrix, Critical recall and precision, and review coverage. Report sample counts and per-class support so small test sets are not mistaken for reliable deployment evidence. Keep classifier correctness separate from real routing correctness, which also depends on the owner map.

Define acknowledgement time as first staff acceptance minus received time; recorded resolution time as resolution minus received time; and verification delay separately. Reopening remains visible, with a documented rule for final-resolution summaries. For linked reports, provide incident-level and reporter-level timings without counting the same repair repeatedly.

Deadline compliance needs a clear eligible population: completed cases within the reporting period and overdue still-open cases, with the calculation documented. Maintenance completion compares completed due occurrences with due occurrences. Missing or invalid timestamps are surfaced rather than converted to zero.

Record observed pilot metrics and usability outcomes. Compare with earlier practice only if equivalent baseline records exist. Complaints do not establish actual failure onset, equipment uptime, energy consumption, or savings.

## 11. Verification and release acceptance

Unit checks — Owner precedence/fallback, priority rules and overrides, legal transitions, deadline recomputation, recurrence grouping, and metric definitions. Use controllable clocks for deadline logic.

Integration checks — Complaint-to-work-order transactions; notification outbox and retry; maintenance occurrence uniqueness; shared incident linking; verification/reopening; and restart recovery. Use the real relational database for constraints and concurrent-action checks.

Browser checks — One full reporter-to-engineer-to-reporter journey plus a critical/unassigned escalation journey, a scheduled inspection, and linking/reopening. Validate phone-width layouts and readable priority labels beyond colour alone.

Access checks — Reporter A cannot retrieve reporter B's complaint, attachment, or export; a technician cannot act outside their assigned scope; a coordinator's permitted scope is enforced; revoked users lose access; staff-only notes never appear in reporter responses.

Release checks — Fresh installation and migrations succeed; configuration and secrets are documented; backups can be restored; deadline jobs catch up; permissions and acceptance scenarios pass; known limitations and provisional policies are visible; metric exports match recorded facts.

The final demonstration should include a normal resolved case, a critical report, an overdue escalation, a missing-owner case, several linked reports, a reopened repair, a planned inspection, a recurring-issue flag, and a manager's period report. All cases may use clearly labelled demonstration data if a live pilot is unavailable.

Definition of done for an individual task: implementation works in the integrated application, meaningful checks pass, API/data changes are documented, and the acceptance behaviour can be demonstrated. Definition of done for the project: the revised core workflows and maintenance/reporting modules are usable together, with evaluation and handover materials.

## 12. Immediate tasks and implementation references

First working session: agree contributor responsibilities and available weeks; create the repository; choose the initial three or four service categories and pilot location list; draft the permissions/state matrix; seed five role accounts; and write the first complaint creation and completion scenario.

Next working sessions: bootstrap backend/frontend/database, commit the first migration and seed command, agree the complaint/action API contracts, and build the submission-to-staff-queue slice. Do not begin with model training or manager charts while the service process is incomplete.

Official technical references used to check the implementation choices:

- Django authentication: built-in accounts, groups, permissions, and sessions; object/location access remains an application concern. https://docs.djangoproject.com/en/stable/topics/auth/
- React quick start: component-based interface construction. https://react.dev/learn
- Celery introduction: worker/task-queue architecture and broker requirement. https://docs.celeryq.dev/en/stable/getting-started/introduction.html
- PostgreSQL constraints: enforce key, uniqueness, and relationship rules at the database layer. https://www.postgresql.org/docs/current/ddl-constraints.html

These references support the proposed tooling. The schedule, workflow policies, schema, and acceptance gates are project design decisions derived from the revised CampusOps plan, not claims made by those documentation sources.
