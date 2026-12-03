# CampusOps project completion plan

**Review date:** 24 November 2026  
**Purpose:** Finish CampusOps as a dependable campus complaint and preventive maintenance system, with an honest demonstration and a safe path to an institutional pilot.  
**Status:** Historical planning snapshot from 24 November 2026. Several findings below were subsequently addressed in code and documentation. Use `docs/verification.md` for dated checks and `docs/staging-and-runbook.md` for current deployment instructions. No live campus pilot is evidenced here.

## 1. What success means

A reporter can submit a problem, see its status, and verify or dispute a repair. Staff can route, perform, and audit work within their assigned scope. Coordinators can spot unowned or overdue work and act before it is lost. Maintenance work, notifications, reports, and backups run reliably after restarts. A fresh staging installation starts from documented configuration, and its demo, security boundaries, and operational claims can be demonstrated with evidence.

The project already has a broad functional foundation: role-based API, complaint lifecycle, maintenance, outbox, escalation, analytics, and tests. The remaining work should favor reliability, accurate claims, and real task completion over additional modules.

## 2. Findings and priority

| ID | Priority | Finding and evidence | Consequence | Completion target |
|---|---|---|---|---|
| R1 | P0 | `deploy/docker-compose.staging.yml` sets `DEBUG`, `SECRET_KEY`, and `ALLOWED_HOSTS`, while `campusops/settings.py` reads `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS`. | Staging can start in debug mode with the local fallback secret and unrestricted hosts. | Align names, require secrets, and pass `python manage.py check --deploy` with deployment settings. |
| R2 | P0 | Staging web command calls `python manage.py seed`; the repository provides `seed_demo`. | A fresh staging web container fails during startup. | Choose an explicit demo-data policy; use the actual command only in demo environments and verify a fresh compose startup. |
| R3 | P0 | Staging and Dockerfile run `manage.py runserver`; docs describe Gunicorn, but `requirements.txt` has no Gunicorn. The build copies `frontend/dist`, while static asset serving in non-debug mode is not established. | Staging does not exercise the intended serving stack; the interface may render without its assets. | Add a supported WSGI server and static asset strategy, run a browser smoke test against `DJANGO_DEBUG=0`. |
| R4 | P0 | Staging compose embeds a database password and application secret and publishes PostgreSQL on host port 5432. | Reusable credentials and an exposed database make institutional deployment unsafe. | Inject secrets from external configuration, remove unnecessary DB host port, document rotation and restricted network access. |
| R5 | P1 | `automation/tasks.py` uses `datetime.date.today()` for maintenance generation despite Django's Asia/Kolkata timezone; reporting uses `timezone.localdate()`. | Near midnight, maintenance occurrences can be generated or missed on the wrong local day. | Use local date consistently and test the UTC/IST boundary. |
| R6 | P1 | The staging worker runs commands in a loop with `|| true`; scheduled reports are described but are not called by this worker. | Failures can be silent and periodic reports will not run in the supplied deployment. | Add explicit scheduling, error logging, liveness/health signals, and a failure/retry demonstration. |
| R7 | P1 | `operations/views.py` priority filtering uses PostgreSQL-specific `distinct('work_order_id')`; SQLite is the documented default. | A normal filtered complaint list can fail on local SQLite. | Replace with a portable latest-priority query and test the list filter on SQLite and PostgreSQL. |
| R8 | P1 | `docs/pilot-and-usability-study.md` reports participant counts, precise success rates, and SUS scores without raw study materials in the repo; `docs/final-release-and-btp-evaluation.md` uses accounts and locations that differ from `README.md` demo data. | Reviewers cannot reproduce the claimed evaluation or follow the demo script. | Verify source evidence, label illustrative data clearly if it is not measured, and rewrite the demo with seeded accounts and actual screens. |
| R9 | P1 | Production readiness has no visible automated deployment gate: `scripts/check.sh` only checks Django migrations/tests and frontend build. | A green local check cannot catch compose startup, static delivery, deployment settings, or worker behavior. | Add a fresh-environment smoke gate covering web, login, asset loading, submission, worker action, and export download. |
| R10 | P2 | `frontend/src/main.tsx` is an 881-line component and `operations/services.py` is 1,525 lines. | Future corrections are harder to review and can couple unrelated workflows. | After blockers are fixed, extract modules by workflow without changing behavior; retain integration coverage. |

**Priority meaning:** P0 blocks credible staging or safe pilot use. P1 threatens core correctness or evidence quality. P2 improves maintainability after the release path is reliable.

## 3. Execution sequence

### Phase A — Establish a reproducible baseline

1. Preserve the current working tree and record package/runtime versions. Do not overwrite the existing edit to `docs/m5-reporting-and-intelligence.md`.
2. Set up Python 3.12 dependencies, then run `manage.py check`, `makemigrations --check`, the Django tests, and the frontend build. Record failures with exact commands.
3. Run a fresh SQLite setup and a fresh PostgreSQL test database. Use seeded demo accounts to walk submission, assignment, resolution, reporter verification, maintenance, and report export.
4. Create a short evidence log for each acceptance run: command, environment, result, date, and artifact path.

**Exit:** Baseline failures are reproducible and the test environment is documented.

### Phase B — Make staging actually start and serve the app (R1–R4)

1. Change compose variables to the `DJANGO_*` names Django reads. Fail startup when required deployment values are missing.
2. Remove checked-in operational credentials and remove DB port publishing unless a specific staging need justifies it. Use an example configuration without real secret values.
3. Decide whether staging is a demo or a clean pilot. For a demo, call `seed_demo`; for a pilot, create users through a documented administrator bootstrap and avoid demo accounts.
4. Add Gunicorn or another supported WSGI server. Configure `collectstatic` and production asset serving through a reverse proxy or WhiteNoise. Verify the React entry page and every referenced asset under `DJANGO_DEBUG=0`.
5. Add web and worker health checks. Verify migrations, restart persistence, and the correct secret/host configuration with `check --deploy`.

**Exit:** `docker compose -f deploy/docker-compose.staging.yml up -d --build` starts cleanly from empty volumes; a browser can complete the core journey; the DB is not published externally by default.

### Phase C — Correct core workflow and automation (R5–R7)

1. Make complaint priority filtering database portable and verify that the *latest* priority decision controls filtering after an override.
2. Change maintenance generation to campus local date; test the IST midnight boundary, skip-missed/catch-up behavior, and repeated runs.
3. Give scheduled reports an actual trigger. Make worker failures visible in logs and health state, and prove that retries do not duplicate notifications, occurrences, or report runs.
4. Review the coordinator queue for unassigned and overdue work; confirm that each state provides a clear next action and accountable owner.

**Exit:** SQLite and PostgreSQL workflow checks pass; background tasks survive a forced restart and surface failures.

### Phase D — Validate the product with real users and evidence (R8–R9)

1. Reconcile `README.md`, staging runbook, milestone checklist, and final demo script to the implemented commands, URLs, accounts, and screens.
2. Audit every quantitative study and model claim. Retain measured claims only with participant/task records, scoring sheets, dataset version, split method, and reproducible output. Otherwise mark them as proposed evaluation targets or illustrative examples.
3. Run a small supervised test with at least one person in each role, especially a mobile reporter and field technician. Record completion, errors, time to submit/acknowledge, and observed friction. Fix blockers and repeat affected tasks.
4. Add a deployment smoke script or CI job: clean migration, login, complaint submission, staff action, protected attachment access, worker processing, export creation/download, and `DEBUG=0` asset loading.
5. Run a backup and restore drill using disposable data and verify database records plus uploaded files. Document recovery time and any manual steps.

**Exit:** The demonstration matches the running application; claims are traceable to evidence; the smoke gate and restore drill pass.

### Phase E — Final release review (R10 and release decision)

1. Extract the largest frontend/backend workflows only where it makes fixes safer. Avoid feature additions that delay the pilot.
2. Review accessibility on keyboard and mobile, error states, session expiration, and screen-reader labels in the five role journeys.
3. Freeze a release candidate, run the complete gate, record remaining limitations, and produce a concise operator handoff: deployment, configuration, backup, restore, monitoring, and incident response.

**Exit:** A reviewer can install, operate, demonstrate, and recover the project using checked-in instructions and linked evidence.

## 4. Recommended first work batch

Fix R1–R3 and R7 together, then run a fresh staging smoke test. These are concrete failures in the supplied deployment and common local workflow. Next, address credentials and worker scheduling before involving campus users. Documentation and evaluation claims should be corrected alongside each verified change, not left until the last day.

## 5. Improvements to existing features

These improve workflows already present in the app. Validate each with the affected role before treating it as complete.

| Feature | Priority | Observed gap | Improvement and acceptance check |
|---|---|---|---|
| Complaint intake | P1 | The form only offers `room` and `outdoor` locations, and defaults every report to lighting (`frontend/src/main.tsx`). This can misclassify problems in a building or shared area. | Let the reporter select a building or outdoor area, then select a known internal location if one exists or type the exact spot if it is missing. Require an intentional category choice. A reporter can file a corridor/building issue without selecting an unrelated room. |
| Duplicate incident linking | P1 | The UI asks staff to type a numeric incident ID; there is no visible candidate lookup in the linking form. | Search candidate reports by tracking number, asset, and location; show title and status before linking, then confirm the target. A coordinator can link a duplicate without inspecting database IDs. |
| Triage intelligence | P1 | The classifier has an evaluation command, while the complaint form and detail view do not visibly offer an AI suggestion or review step. The final demo guide describes one. | Either integrate a clearly labeled suggestion into coordinator triage with an audit trail and safety rule precedence, or remove this claim from the user demo. A coordinator can see what decided the priority and who may override it. |
| Staff queue | P1 | The dashboard shows aggregate unassigned/overdue counts; the complaint list offers general filters but no dedicated actionable queue. | Add direct links or saved views for unassigned, overdue, and critical work, sorted by deadline with owner and next action. A coordinator can reach and assign the oldest unowned item in two or three actions. |
| Updates and conflict recovery | P1 | Complaint lists and dashboard refresh after local actions; other users' changes are not reflected until refresh. The API returns a 409 for stale revisions. | Add a visible refresh control or modest polling while a work detail is open, and on 409 reload the detail while preserving the user's note for resubmission. A technician can recover from a concurrent edit without losing text. |
| Notifications | P2 | Unread count polls every 60 seconds; fetch and count failures are silently ignored in the frontend. | Show a retryable error state and a clear last updated indicator; refresh notifications after relevant actions. A user can tell whether the bell is current. |
| Maintenance | P2 | Occurrence generation exists, but supervisors need a clear exception path for missed or skipped inspections. | Make due/overdue/skipped states and reasons easy to review, and confirm that generated repair orders appear in normal staff queues. An engineer can explain every missed occurrence and its follow-up. |
| Reports | P2 | Metrics and exports are implemented, but the release needs clear metric definitions and data boundaries at the point of use. | Add inline definitions for SLA denominators, unresolved exclusions, deduplication, timezone, and export scope. A coordinator can reproduce a KPI from an exported sample. |
| Demo experience | P2 | Login autofills a shared demo password and the in-app project page still says `v0.5`/M5 while other docs claim later milestones. | Restrict demo role picker to demo mode and align the project page with the verified release status. A pilot user does not see demo credentials or stale milestone claims. |

Recommended order after the release blockers: staff queue, intake location/category selection, duplicate linking, conflict recovery, then maintenance/report clarity. Do not add classifier behavior until the actual triage decision and evaluation evidence are clear.

### Campus location registry requirements confirmed by the project owner

Replace the demonstration campus location catalog with the real campus catalog. Keep the location tree usable for complaint intake, staff scope, assets, maintenance, and reports. The following are separate buildings or campus sites, rather than rooms within one another:

| Group | Requested locations | Clarification |
|---|---|---|
| Engineering | Engineering Department 1 (ED1), Engineering Department 2 (ED2) | Each can contain departments, classrooms, and faculty offices; the exact internal list has not been supplied. |
| Science | Science Department 1 (SD1), Science Department 2 (SD2) | SD means Science Department. |
| Instrumentation | Central Instrumentation Facility 1 (CIF1), Central Instrumentation Facility 2 (CIF2) | CIF means Central Instrumentation Facility. |
| Teaching/library | Lecture Hall Complex (LHC), Lecture Hall 300, Lecture Hall 500, LDC | Hall 300 and Hall 500 are standalone selectable locations, separate from LHC. Display the library/offices building simply as `LDC`. |
| Residential | Girls Hostel 1, Boys Hostel 1, Boys Hostel 2, Merit Student Housing (MSH) | MSH means Merit Student Housing. |
| Other services | Mathematics Department, Health Center, Faculty Building 1, Faculty Building 2, Faculty Building 3, Mess Block | Each is a separate selectable location. |
| Outdoor | Street Lights | Use a selectable outdoor location; select a known road/segment if one exists, otherwise type a nearby landmark or road detail so a technician can find the faulty light. |

**Location entry behavior:** first choose a building or outdoor area. If it has known child locations, show those as choices. Include `Other / not listed` so the reporter can type a department, floor, room, road, or landmark. If no child locations exist, show the typed detail field immediately. Preserve both the selected registered location and any typed detail on the complaint; display both to staff and in exports. A known child location should remain selectable without requiring duplicate typing.

**Implementation sequence for the registry:** update the idempotent seed; change complaint location selection so building-level and outdoor reports are possible; add a typed internal-location detail to the complaint; update demo assets/examples and acceptance tests; check location filters and export labels. Retire old demo locations carefully because existing complaints, assets, and staff assignments may still reference them. Do not delete referenced locations as part of a seed rerun.

**Routing decision:** Select the responsible team from the complaint's service category, independent of the chosen building. Keep location only for finding the job and for staff/report visibility. Until the actual category-to-team roster is supplied, send unmatched complaints to the coordinator queue and do not invent named owners. Existing `ResponsibilityMapping` and `StaffScope` behavior needs to be revised and tested against this rule.

**Implementation completed 24 November 2026:** the catalog, select-or-type intake, persisted location detail, historical location retirement, and category-based routing are implemented. The seed has no invented category owners, so new work reaches the coordinator queue until actual owners are configured. Old complaints retain their location references. The local database was migrated and seeded. Backend tests (66, with 2 PostgreSQL-only skips), Django checks, migration check, and frontend build passed. The browser smoke test could not run in this sandbox because opening a local server socket returned `Operation not permitted`.

## 6. Verification performed for this review

- Repository and documentation inspected on 24 November 2026.
- `npm run build --prefix frontend` passed, including TypeScript checking and Vite build.
- `bash scripts/check.sh` could not run here: `python` is unavailable in the active shell; `/usr/bin/python3` exists but Django is not installed in that interpreter. Backend test status is therefore **unverified in this review**.
- No staging container or live pilot was started in this review. Findings R1–R4 and R6–R7 are source-level findings that need runtime confirmation after the staging fixes.

## 7. Scope boundary

Keep the release centered on complaint intake, accountable repair, preventive maintenance, notifications, and trustworthy reporting. IoT ingestion, BMS streaming, multi-campus tenancy, and new AI features can wait until the core campus workflow is proven in a pilot. Institutional emergency and SLA policy values must be approved by the responsible campus team before live use.
