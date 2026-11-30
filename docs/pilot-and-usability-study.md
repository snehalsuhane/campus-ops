# CampusOps supervised pilot protocol and evidence status

**Status: planned, not yet evidenced in this repository.** The prior version of this document reported participant counts, task times, and System Usability Scale (SUS) scores. No participant records, consent records, task sheets, or scored SUS responses were available for verification in this repository review on 24 November 2026. Those figures must not be presented as measured results until the source evidence is supplied and checked.

## Participants and tasks

Recruit at least one person for each role, using a test environment with synthetic complaints. Record the participant code, device, task start/end time, success, errors, assistance, and comments. Do not record passwords or personal complaint content.

| Role | Task to observe | Success criterion |
|---|---|---|
| Reporter | Submit a complaint for a campus building, select a known sublocation or type an unlisted room/landmark, and reopen a disputed repair | Correct location and category reach staff; reporter can see and dispute the result |
| Coordinator | Find an unassigned or overdue report, assign it, and link a duplicate using the candidate lookup | Correct report and target selected; reason and action history recorded |
| Engineer | Review priority reasoning, hand work to a technician, and resolve with a repair summary | Work moves through valid states and reporter receives a verification request |
| Technician | Open assigned work on a phone, acknowledge, add a note, and complete a maintenance checklist | No inaccessible controls or lost notes; checklist record is saved |
| Administrator | Inspect filtered metrics, create an export, and locate its ledger entry | Export scope and KPI definitions are understood and file downloads successfully |

## Study procedure

1. Prepare a disposable staging database and five role accounts. Do not use live campus records.
2. Give each participant only their task, not click-by-click instructions. Observe without coaching until blocked.
3. Record completion and failure notes. Ask each participant to explain unclear terms and what they expected next.
4. If SUS is used, retain all ten responses and the scoring calculation for each participant; publish only aggregate results with sample size and method.
5. Fix blockers, repeat affected tasks, and link the issue, change, and retest evidence.

## Evidence log template

| Date | Participant code / role | Device | Task | Result and time | Friction | Fix / retest link |
|---|---|---|---|---|---|---|
| Pending | — | — | — | — | — | — |

## Release rule

A real campus pilot requires an approved emergency/SLA policy, a category-to-team roster, configured email delivery, an accessible HTTPS endpoint, and an observed five-role walkthrough. The code and automated tests alone do not establish those approvals or usability outcomes.
