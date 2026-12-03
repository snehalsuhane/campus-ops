# CampusOps demonstration and evaluation status

**Status: local prototype under verification (30 November 2026).** This guide uses the seeded demo accounts and campus locations. The local automated suite passed on 30 November; staging, a supervised campus pilot, and policy approval remain pending.

## Demonstration setup

1. Activate Python 3.12 environment, run `bash scripts/setup.sh`, then `bash scripts/start.sh` on a trusted local machine. For staging, follow `docs/staging-and-runbook.md`; set `CAMPUSOPS_SEED_DEMO=1` only in an isolated demo environment.
2. Open the local URL printed by the start script. Demo accounts are `student`, `resident`, `engineer`, `technician`, `coordinator`, and `admin`, each with the seed password `CampusOps@123` when newly created.
3. Sign in as `student`. Submit an electrical or lighting report for `Engineering Department 1 (ED1)` and type an exact location such as `CSE office, second floor`. Save its tracking number. The user may choose a registered internal place if one is available; otherwise the detail field is required.
4. Sign in as `coordinator`. Open **Complaints → Unassigned**, find the report, and assign it to `engineer` with a reason. New reports are unassigned until the real category-to-team roster is configured.
5. Sign in as `engineer`. Acknowledge, start, add a note, and mark the work resolved with a repair summary. Review the priority reason and activity history.
6. Sign in as `student`. Confirm the repair or reopen it with a reason. Verify that staff-only notes are not visible to the reporter.
7. Sign in as `coordinator`. Use **Link duplicate incident** to search by tracking number, title, asset, or location; choose a result and provide a merge reason. Run this only with two disposable demo reports.
8. Sign in as `admin`. Review campus registry and Reports & Analytics. Create an export and confirm its file can be downloaded. Use the maintenance screen to inspect schedules and occurrences.

## Verification matrix

| Area | Repository evidence | Current limit |
|---|---|---|
| Complaint lifecycle, permissions, concurrency | `operations/tests.py`, `operations/test_concurrency.py` | PostgreSQL concurrency tests require a reachable PostgreSQL test service. |
| Priority, notification, escalation | `operations/services.py`, `automation/tasks.py`, backend tests | Emergency and SLA values are provisional until approved by facilities staff. |
| Maintenance and asset history | Backend tests, maintenance UI | Needs observed field use and a real asset/schedule register. |
| Reports and exports | Backend tests, `docs/m5-reporting-and-intelligence.md` | KPI interpretation needs sign-off from management. |
| NLP classifier | `operations/classifier.py`, `evaluate_nlp` command | Live hybrid NLP intake sets priority, deadlines and critical alerts; staff see the versioned assessment. Incident-separated development evaluation is provided; campus accuracy remains unvalidated. |
| Staging and recovery | Compose configuration, deployment check, backup/restore scripts | Container startup, external HTTPS, SMTP, and restore drill need to be verified in the target environment. |
| Usability | `docs/pilot-and-usability-study.md` | No verified participant records or SUS responses were available in this review. |

## Release decision

This repository can demonstrate the core workflow locally. Institutional use remains conditional on a configured category ownership roster, approved emergency/SLA policies, HTTPS and account provisioning, a successful staging deployment and backup restore drill, and a real supervised pilot. Record the date, environment, commands, results, and evidence artifacts for each gate in `docs/verification.md`.
