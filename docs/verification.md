# CampusOps verification record

## NLP-only intake cleanup — 4 December 2026

- Confirmed the reporter safety checkbox is absent and removed the legacy safety flag from the current API response and frontend type. New reports ignore old-client flag values; historical database values remain intact.
- Live NLP priority sets the initial decision, deadlines and critical alert outbox events. Staff detail now describes the stored NLP result as the intake assessment and identifies rule, model and low-confidence fallback sources correctly. Human overrides remain audited.
- Fixed substring category matches, negated hazard lists and maintenance names such as fire extinguishers/smoke detectors. Added contextual urgent-service and immediate-hazard cases. Both live and evaluation rule paths use the same contextual matcher.
- Corrected curated incident 137 (failed emergency-exit guidance lighting) from Normal to Urgent to match the equivalent synthetic priority policy. Category labels remain illustrative and sometimes ambiguous.
- Added 25 text regression cases plus workflow checks for NLP-set deadlines, automatic critical alerts without a flag, ignored legacy flags, missing-model fallback, retry idempotency and atomic NLP failure. Full SQLite suite: 89 tests, 87 passed and 2 PostgreSQL-only tests skipped. Django system/migration checks, TypeScript validation and Vite build passed.
- Chromium acceptance passed against an isolated temporary SQLite database on localhost: reporter submission, removed checkbox, staff NLP assessment, assignment, progress/private notes, resolution, verification, reopening, technician handover, administrator views and 390px mobile layout. `CAMPUSOPS_CHROMIUM_EXECUTABLE` supports the installed browser revision.
- Retrained local model `hybrid-tfidf-logreg-2a6d6f790484-v2` on 116 development examples. Incident-separated split: 87 training / 29 holdout reports. Live hybrid category accuracy 93.1%, macro-F1 0.905; priority accuracy and macro-F1 100%; critical recall 100% (8/8). All 29 assessments carried a staff review indicator. Individual predictions: ignored local `data/nlp_holdout_results.csv`.
- These development holdout examples were inspected while tuning rules, so the scores are regression evidence, not an independent estimate of campus accuracy. No new PostgreSQL, external email delivery or real campus pilot validation was performed.

## PR #3 merge verification — 3 December 2026

Merged original-repository main `eeedd852` into fork main `0fff148`, retaining both histories. The shared ancestor is `ec105f3`: upstream changes run through 30 November and the fork's submission/Android changes are dated 3 December. Conflicts were resolved by combining the features rather than selecting a branch wholesale.

- Retained upstream reporting/analytics, NLP evaluation, campus intake catalog, staging worker, and backup/restore tooling, alongside the fork's submission UI, About page, LAN-compatible submission keys, Android client, and account-scoped notification feed.
- Retained this verification history despite upstream's deletion. Updated current scope descriptions to include M5 and Stage 6.
- Both historical `0004` migrations renamed the same work-order index. Their shared compatibility operation performs that rename once; merge migration `0007_merge_fork_and_upstream` joins both paths and explicitly reconciles the checklist reverse accessor. Existing migration names and both branches' added fields are retained.
- Added upgrade regression tests starting from each branch's migration leaf. Existing complaints, work-order revisions, location/equipment details, report parameters, and notification source identity survive. Fresh installation also passes.
- Full SQLite run: 80 tests, 78 passed and 2 PostgreSQL-only checks skipped. Full PostgreSQL 15.19 run: all 80 passed, including simultaneous requests and both migration upgrade paths. PostgreSQL 16 remains the staging/CI target.
- Django system check and migration-drift check passed. TypeScript validation and Vite production build passed.
- Deployment smoke passed for SPA routes, session endpoint, and collected static assets. The deployment check retains the existing optional HSTS subdomain/preload warnings; container launch was not exercised.
- Chromium acceptance passed using an isolated temporary database: submission, coordinator assignment, engineer progress/private notes, repair, reporter verification/reopening, technician handover, administrator registry, About page, Reports & Analytics, staff queues, and 390px mobile layout. The locally installed Chromium executable was selected explicitly because the cached browser revision differs from Playwright's default lookup.
- Corrected a browser assertion to target the priority explanation instead of also matching the audit timeline. Mocked standalone worker connection cleanup only in its transaction-wrapped test so PostgreSQL test transactions stay open.
- Every tracked file from both parents remains present. Android sources, APKs, and upstream demo deliverables match their respective parent blobs exactly. Application database and uploads were not migrated or replaced; browser and PostgreSQL verification used temporary databases.

## Submission checks — 3 December 2026

- Django system check: passed after resolving a conflicting maintenance-finding reverse accessor.
- Migration drift: no changes detected after adding migration `0004_fix_maintenance_finding_relation`. The migration also reconciles the existing work-order state choices and index name with the models.
- SQLite backend suite: 31 passed; 2 PostgreSQL-specific concurrency tests skipped.
- TypeScript validation and Vite build: passed.
- Typography: visible supporting text is at least 12px; desktop (1440px), tablet (1024px), and mobile (390px) browser checks passed without page overflow.
- Complaint filters: Normal, Urgent, Critical, and combined priority/status/category filters returned HTTP 200 in browser checks. Regression tests cover latest priority decisions, reporter access, and the default Normal priority.
- Chromium browser check: standard sign-in with empty credentials, authenticated feature overview, release wording, and sign-out passed. Desktop and 390px mobile layouts were captured and inspected; the login grid was corrected to prevent horizontal overflow.
- Screenshots: `test-results/submission-login-desktop.png`, `submission-login-mobile.png`, `submission-about-desktop.png`, and `submission-about-mobile.png`.

The results below are historical evidence; external services and institutional deployment were not revalidated for this submission update.

## Historical baseline

Historical baseline verified on 10 October 2026 using Python 3.12 and Node.js 18 in the development workspace. The collaboration workflow targets Node.js 20 in CI and Docker.

- Django system check: passed; no issues.
- Migration drift check: passed; no missing migrations.
- SQLite suite: 29 passed, 2 PostgreSQL-specific concurrency checks skipped.
- PostgreSQL 16 suite: all 31 passed, including simultaneous submission retries and simultaneous stale actions.
- Existing Python environment dependency check: no broken requirements.
- TypeScript checks and Vite production build: passed.
- Fresh-workspace setup using `scripts/setup.sh`: passed, including deterministic npm install; npm reported zero known vulnerabilities.
- Chromium service journey: passed for reporter submission, engineer acknowledgement/progress/private note/repair, reporter verification/reopening, coordinator assignment, technician acknowledgement, and administrator registry/progress.
- Responsive layout: browser screenshot inspection prompted a correction to the visually hidden table-header positioning. The mobile check now compares layout width against the configured 390px viewport rather than a potentially expanded `innerWidth`.

Screenshots are generated by `scripts/browser_smoke.py` under `test-results/`. Browser runs add clearly named demonstration reports and retain saved actions; these are not real campus records.

Dependency note: the initially installed Vite 6.3.5 reported an advisory and was replaced with 6.4.4. The clean `npm ci` run on 10 October reported zero known vulnerabilities. An earlier standalone audit request hit npm's retired quick-audit endpoint and returned HTTP 400; the reproducible install result is the current recorded check.

Not exercised: Docker container launch, GitHub-hosted CI execution, external email delivery, worker/escalation restart, institutional identity, public hosting, or a real-user pilot. The container/CI configuration is supplied for follow-up verification. These limitations do not prevent the verified local complaint journey.

## Android background notifications — 3 December 2026

- Android 1.1 build and `lintDebug` passed; APK signature matches the original 1.0 certificate for an in-place update.
- Backend suite: 37 passed; 2 PostgreSQL-specific concurrency checks skipped. New tests cover the account-scoped cursor feed, catch-up pagination, repeated assignment and repair cycles, private-note exclusion, delivery retry idempotency, and the in-app-only worker.
- TypeScript/Vite build and Django system/migration checks passed.
- Android 16 / API 36 emulator: notification permission granted, authenticated listener connected, app sent Home and swiped from Recents, real complaint submitted through the local API, assignment displayed as an Android system notification, and tapping it opened the matching complaint.
- Reassignment to the same engineer generated another system notification while the app was backgrounded and the screen was off.
- Test screenshots: ignored `test-results/android/background-system-notification.png`, `notification-opened-complaint.png`, and `screen-off-alerts.png`.
- Physical device and OEM battery behavior remain for the user's installation check. Forced Doze was not part of this acceptance run. Local polling requires a reachable laptop and may be delayed by battery restrictions; it cannot continue after Force stop or device reboot until the app is reopened.
