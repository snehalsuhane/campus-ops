# CampusOps API and permissions

All responses are JSON except protected photo downloads. Mutations use session authentication and Django CSRF protection. Fetch `GET /api/session` to initialise the CSRF cookie; send it as `X-CSRFToken` on POST requests. No public media route exists.

| Endpoint | Behaviour |
|---|---|
| `GET /api/session` | Current account or `null`; initialise CSRF cookie. |
| `POST /api/login` | `{username, password}`; rotate session/CSRF state on sign-in. |
| `POST /api/logout` | Invalidate the current session. |
| `GET /api/registry` | Locations, categories, equipment, and permitted role-specific assignment directory. |
| `GET /api/complaints` | Only accessible reports; `q`, `state`, `priority`, `category`, `assigned=me`, `page`; 30 per page. |
| `POST /api/complaints` | Create report/incident/work order transactionally; require `Idempotency-Key` header. JSON or multipart form. |
| `GET /api/complaints/{uuid}` | Accessible report, timeline, protected photo links, workflow revision. |
| `POST /api/complaints/{uuid}` | `{action, revision, note?, assignee_id?, internal?}`; update the work order transactionally. |
| `GET /api/attachments/{id}` | Photo accessible only through a permitted complaint. |
| `GET /api/dashboard` | Counts and recent reports within the account's record scope. |
| `GET /api/notifications` | User's in-app notification ledger with unread count; supports `unread=true` filter. |
| `POST /api/notifications/read` | `{ids?: number[], all?: boolean}`; mark notifications as read. |
| `GET /api/assets/{id}/history` | Scoped asset repair records, recent count, and 90-day recurrence flag. |
| `GET /api/maintenance/schedules` | List active inspection schedules for location/category scope. |
| `POST /api/maintenance/schedules` | Create or update recurring inspection schedule (coordinators/admins). |
| `GET /api/maintenance/occurrences` | Upcoming and overdue inspection occurrences (next 30 days + overdue). |
| `GET /api/maintenance/occurrences/{id}` | Occurrence inspection checklist snapshot and completion status. |
| `POST /api/maintenance/occurrences/{id}/checklist` | `{items, findings?}`; submit completed checklist results. |
| `POST /api/maintenance/occurrences/{id}/findings` | `{description, severity, create_repair?}`; record finding and spawn repair order. |
| `POST /api/maintenance/occurrences/{id}/skip` | `{reason}`; mark occurrence skipped with required justification. |
| `POST /api/incidents/{id}/link` | `{merge_incident_id, reason}`; atomic incident merge with stricter deadline inheritance. |
| `GET /api/reports/metrics` | Reconciled period metrics (`volume`, `service_levels`, `maintenance`, `breakdowns`). Staff only. |
| `GET /api/reports/runs` | List previously generated period reports and data export runs. Staff only. |
| `POST /api/reports/runs` | `{report_type, export_format, parameters}`; trigger asynchronous/on-demand export generation. Staff only. |
| `GET /api/reports/runs/{id}/download` | Stream CSV or JSON report file with strict path traversal checks and security headers. |

Complaint actions use a complaint-centred endpoint. Maintenance inspections and shared-incident linking use separate endpoints backed by the same domain records. Existing response schemas are typed in the React application.

Creation fields: title (5–160 characters), description (10–5,000), location ID, service category, optional asset ID and optional `photo`. A chosen asset must belong to the chosen location. Photos are decoded, restricted to JPEG/PNG and 20 megapixels / 5 MB, then re-encoded to JPEG to strip extraneous metadata. Idempotency is per account and hashes the normalised payload; changed payload with a reused key returns 409.

## Record access

| Role | Read | Act |
|---|---|---|
| Reporter | Own complaints and public timeline/photo only | Create; verify/reopen own resolved case. |
| Technician | Work assigned to self, within configured location/category scope | Acknowledge, start, wait, resolve, add notes. |
| Engineer | Complaints within location/category scope | Act on own assigned work; assign eligible scoped staff. |
| Coordinator | Complaints within configured scope | Assign; act within scope; explicitly apply no-response policy command. |
| Administrator | All operational records; configuration | Assign/act; configure users/locations/assets/scopes/maps; explicit policy command. |

Technical-work visibility for technicians requires both assignment and scope. Staff can also see complaints they personally submitted as reporting users; this does not grant technical actions outside their scope. Staff reporting outside their responsibility see only the reporter-safe timeline and can verify their own repairs. Parent-location scope extends to its descendants. Category-specific scopes do not include other categories. Staff-only notes never appear in reporter timelines. Staff cannot verify a repair on the reporter's behalf. Administrator access is explicit in the account profile; operational Django admin records are read-only to preserve workflow rules.

## Actions and concurrency

`acknowledge`: Assigned → Acknowledged. `start`: Acknowledged/Waiting → In progress. `wait`: Acknowledged/In progress → Waiting, with reason. `resolve`: In progress/Waiting → Resolved, with repair summary. `verify`: reporter changes Resolved → Closed. `reopen`: reporter changes Resolved/Closed → Assigned or Needs assignment, with reason. `assign`: engineer/coordinator/admin sets a valid scoped assignee and records a reason. `note`: assigned staff/coordinator/admin adds a non-empty update to an open case.

All actions require the current integer revision. PostgreSQL locks the work order; compare-and-swap prevents accepting a stale revision. A second simultaneous change returns 409. Creation locks the reporting account on PostgreSQL, so parallel retries with the same key result in one creation. Audit entry and workflow transition commit together.

401 means sign-in required, 403 means the role/action is not permitted, 404 means the requested record is absent or not visible, 400 means validation/transition failure, and 409 means stale revision or idempotency conflict. The UI displays errors and refreshes stale task details.

## Reporting and Analytics Access & Security (M5)

Access to `/api/reports/metrics`, `/api/reports/runs`, and report downloads is strictly restricted to staff roles (`engineer`, `coordinator`, `administrator`). Reporters attempting access receive `403 Forbidden`.

- **Hierarchical Location Scoping**: `location_id` filters recursively expand via `descendants_and_self(location_id)` so parent buildings automatically aggregate child rooms.
- **Role Scoping**: Engineers only receive aggregated metrics and complaint rows within their active location and category responsibilities.
- **Path Traversal Protection**: Export downloads strictly enforce canonical path verification using `os.path.realpath()`. Any requested file path residing outside `<BASE_DIR>/data/exports/` is unconditionally rejected with `403 Forbidden`.
- **Download Header Hardening**: File responses include `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-cache, no-store, must-revalidate`, and sanitized filenames stripping special or newline characters.

## Machine Learning & Hybrid Triage (Stage 6)

Live complaint intake uses `operations/nlp_live.py`: a hybrid of contextual domain rules and scikit-learn TF-IDF/logistic regression. Its assessed priority sets the initial immutable priority decision, acknowledgement/resolution deadlines, and critical alert outbox events. The stored `nlp_suggestion` field retains its name for compatibility and records the intake assessment, including decision sources, version and uncalibrated model scores. Staff see this separately from later audited overrides. The reporter-selected category still controls routing.

- No manual safety flag is accepted as a triage input. A legacy `safety_concern` database column is retained for historical records, omitted from complaint responses, and always false for new reports. Old clients sending that field do not change triage or the idempotency fingerprint.
- Contextual hazard rules handle active smoke, sparking, trapped people and other immediate hazards. Word boundaries, negation and equipment-name handling reduce false Critical labels. These rules are part of the NLP pipeline; they are not a separate intake priority policy.
- Model predictions require a score of at least 0.80 when no domain rule applies. Otherwise the default label is used and `needs_review` is true. This indicator is visible in staff complaint details; it does not create a separate review queue.
- Missing saved model: use the cached classifier trained on bundled examples. Unavailable NLP: HTTP 503, no partial records; retry with the same submission key. Successful retries return the original assessment without rerunning NLP or duplicating alerts.
- `train_nlp` evaluates the live pipeline on incident-separated development examples and writes individual predictions to CSV. `evaluate_nlp` separately compares the historical pure-Python statistical classifier and hybrid gate. Neither synthetic evaluation establishes real campus accuracy.

## Concurrency & Hardening Guarantees (M6)

- **Optimistic Concurrency Control**: All state changes require an integer `revision` token. Simultaneous or stale updates are rejected with `409 Conflict`.
- **Intake Deduplication**: Submission endpoints require an `Idempotency-Key` header, caching request payloads so network retries return identical records without duplicate work orders.
- **Outbox Resilience**: Notification attempts execute in separate transactions with exponential retry backoff, transitioning to `dead_letter` status after 5 attempts (10 for critical alerts) without blocking core workflows.
- **Disaster Recovery**: Coordinated backup and restore scripts (`scripts/backup.sh`, `scripts/restore.sh`) bundle database dumps with photo uploads and report exports under SHA256 checksum manifests.

## Limits & Production Boundaries

Provisional deadlines run continuously from submission: Critical acknowledgement 15m / resolution 4h; Urgent 2h / 24h; Normal 8h / 72h. SQLite supports zero-service local development; PostgreSQL 16 is configured for staging (`deploy/docker-compose.staging.yml`). PostgreSQL concurrency tests and container startup remain target-environment verification gates.

Future institutional extensions beyond the prototype scope include campus Single Sign-On (SAML / OAuth2), WebPush PWA notifications, and multi-campus organizational federation. Real-time IoT sensor telemetry, BMS ingestion, and continuous energy monitoring remain explicitly out-of-scope by design.

## Limits

Priority rules/deadlines and the 72-hour no-response policy are provisional. Priority decisions use configurable rules. Notifications and escalation are processed through the automation commands; email delivery requires a configured backend. SQLite supports local assessment and sequential acceptance checks; PostgreSQL is the verified concurrency target. Assignment directory names are available to engineers/coordinators/admin for workflow selection, while reporters and technicians receive no directory. Additional institutional identity integration, login throttling, and deployment hardening are later work.

## Android notification feed

`GET /api/mobile/notifications` requires the same session authentication as the web API. An initial request returns `{user_id, cursor, results: []}` to establish the current account's baseline. Subsequent requests include `account_id` and `after`; up to 100 rows are returned in ascending ID order. Only the current account's notifications are visible. A mismatched account resets the baseline, and an invalid cursor returns 400. Reading the feed does not mark notifications read.

Run `python manage.py run_mobile_notifications` for continuous local in-app delivery, or use `scripts/start-mobile.sh`, which starts it alongside the mobile server. The local worker does not send email. Each `Notification` can reference its source outbox event, so retries are idempotent while separate assignments/updates produce separate alerts.
