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

Complaint actions use a complaint-centred endpoint. Maintenance inspections and shared-incident linking use separate endpoints backed by the same domain records. Existing response schemas are typed in the React application.

Creation fields: title (5–160 characters), description (10–5,000), location ID, service category, optional asset ID, reported safety flag, and optional `photo`. A chosen asset must belong to the chosen location. Photos are decoded, restricted to JPEG/PNG and 20 megapixels / 5 MB, then re-encoded to JPEG to strip extraneous metadata. Idempotency is per account and hashes the normalised payload; changed payload with a reused key returns 409.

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

## Limits

Priority rules/deadlines and the 72-hour no-response policy are provisional. Priority decisions use configurable rules. Notifications and escalation are processed through the automation commands; email delivery requires a configured backend. SQLite supports local assessment and sequential acceptance checks; PostgreSQL is the verified concurrency target. Assignment directory names are available to engineers/coordinators/admin for workflow selection, while reporters and technicians receive no directory. Additional institutional identity integration, login throttling, and deployment hardening are later work.

## Android notification feed

`GET /api/mobile/notifications` requires the same session authentication as the web API. An initial request returns `{user_id, cursor, results: []}` to establish the current account's baseline. Subsequent requests include `account_id` and `after`; up to 100 rows are returned in ascending ID order. Only the current account's notifications are visible. A mismatched account resets the baseline, and an invalid cursor returns 400. Reading the feed does not mark notifications read.

Run `python manage.py run_mobile_notifications` for continuous local in-app delivery, or use `scripts/start-mobile.sh`, which starts it alongside the mobile server. The local worker does not send email. Each `Notification` can reference its source outbox event, so retries are idempotent while separate assignments/updates produce separate alerts.
