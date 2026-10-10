# Campus Facility Service and Maintenance Intelligence Platform

Revised B.Tech project scope, problem statement, and implementation plan

Based on `BTech_Project_Campus_Facility_Intelligence_Platform.md.pdf` (Draft v1). This revision assumes **no access to live or historical sensor, meter, controller, or BMS telemetry**. It does not depend on obtaining that access later.

## 1. Scope analysis

The original proposal combines two kinds of work:

1. **Equipment intelligence:** acquiring BMS readings, detecting equipment anomalies, predicting failures, and analysing energy consumption.
2. **Facility service intelligence:** registering complaints, determining urgency, assigning responsibility, tracking resolution, analysing repeat issues, and organising maintenance.

The first depends on unavailable measurements. The second can operate independently using complaints, staff observations, equipment inventories, and maintenance records. The revised project should therefore be a standalone facility service platform, rather than a layer over the BMS.

The central loop becomes:

**Report → Classify → Prioritise → Assign → Act / Escalate → Verify → Record → Analyse → Plan maintenance**

### What stays, changes, and goes

| Original component | Revised scope | Reason / boundary |
|---|---|---|
| BMS, BACnet, Modbus, and sensor ingestion | Exclude | No live or historical telemetry is available. |
| Time-series pipeline and measurement dashboards | Exclude | No readings to ingest, store, or display. |
| Asset registry and ownership map | Retain | Populate manually or through inventory CSVs; allow room-level reporting when the exact asset is unknown. |
| Complaint portal and resolution workflow | Retain as the core | Produces its own operational records from day one. |
| Context-aware classification and priority | Retain, with rules first and NLP conditional on labels | Use complaint text, reported safety concerns, location, time, service impact, and recorded history. |
| Alarm filtering and deduplication | Adapt | Link duplicate complaints to a shared incident; preserve each reporter and their updates. No device-alarm processing. |
| Assignment, escalation, notifications | Retain | Driven by ownership, complaint priority, response deadlines, and maintenance due dates. |
| Fault and maintenance history | Retain | Use technician-confirmed findings and actions, not sensor events. |
| Recurring-fault detection | Adapt | Identify repeated reported issues or confirmed repairs for the same asset/location; separate duplicate reports from distinct failures. |
| Preventive maintenance | Retain in a limited form | Calendar-based inspections, checklists, and recurrence-triggered review tasks. Runtime-based maintenance is excluded unless staff supply reliable runtime records. |
| Predictive maintenance and equipment anomalies | Exclude | No validated failure forecasting, temperature/load anomaly detection, or remaining-life estimates. |
| Equipment health/status scores | Replace | Show service and maintenance status: open complaints, last inspection, overdue tasks, and recurrence. Do not imply physical health or live equipment state. |
| Energy monitoring, benchmarking, optimisation | Exclude | No measured kWh, load, occupancy, or equipment operating data. No savings claims. |
| Role-based dashboards and reports | Retain with revised metrics | Workload, pending work, acknowledgement/resolution time, overdue items, maintenance compliance, and repeat issues. |
| Configuration and audit trail | Retain | Editable categories, locations, owners, priority rules, service deadlines, and escalation chains. |

**Traceability to the original objectives:** retain O2, O4–O7, O11, and O12 with the revisions above; adapt O3 to complaint/task alerts and O8 to preventive maintenance; exclude O1, O9, and O10. O5's ML component remains conditional on a defensible complaint dataset.

## 2. Clean problem statement

Campus facility complaints and maintenance requests are communicated through fragmented channels such as calls and messages, making it difficult to maintain a complete record, determine urgency consistently, identify the responsible team, and track work to verified resolution. This leads to unclear ownership, delayed responses, weak accountability, and limited visibility into recurring issues and maintenance obligations.

There is a need for a centralised, role-based campus facility service and maintenance platform that captures complaints and staff-reported issues, assigns explainable priorities using report content and available context, routes work to the appropriate personnel, tracks acknowledgement and resolution, escalates overdue cases, and maintains an auditable service history. The platform should use records generated through these workflows to identify recurring reported problems, support scheduled preventive maintenance, and provide operational dashboards and periodic reports, without depending on sensor or BMS data.

**One-line version:** Build a campus facility platform that turns complaints and maintenance records into prioritised, assigned, traceable actions and insights for preventing recurring problems.

**Suggested project title:** CampusOps: An Intelligent Campus Complaint and Maintenance Management Platform.

## 3. Users and core modules

| User | Main actions |
|---|---|
| Students, staff, and residents | Submit a complaint, add location/photos, track progress, verify resolution, or reopen. |
| Technicians and zone engineers | View assigned work, acknowledge, update, document findings/actions, and mark work resolved. |
| Facility head / triage coordinator | Review urgent, unassigned, uncertain, escalated, and overdue cases; reassign and override decisions. |
| Administrator | Maintain accounts, locations, assets, responsibility maps, policies, and maintenance schedules. |

### A. Complaint intake and shared incidents

Capture description, location, optional equipment reference, photos, and an explicit reported safety concern. Give each complaint a tracking ID. Engineers can also register inspection findings directly. Similar reports may be suggested for linking to one incident; uncertain matches require review, and reports are never silently discarded.

### B. Explainable triage

Determine category and propose priority: **Critical (Red), Urgent (Blue), or Normal (Green)**. Show the reasons, for example “staircase lighting + reported at night.” Use available context only: a timetable is not proof of occupancy, and an unreported fault is unknown to the system.

Start with configurable rules and structured form fields. Add a text classifier when labelled examples are available. Safety-related rules override a lower model priority; uncertain cases go to human triage. Every manual override records the reason. Critical reported issues trigger immediate routing and notification without waiting for model processing. Initial rules and response deadlines should be reviewed with facility personnel.

### C. Work orders and accountability

Route by location and service category, with asset-owner routing when an asset is known. If no owner exists, place the case in a visible triage queue rather than dropping it. Keep acknowledgement and resolution deadlines separate.

Workflow:

**Submitted → Triaged → Assigned → Acknowledged → In progress → Resolved → Verified / Closed**

Allow reassignment, escalation, waiting-for-parts states, and reopening. Record who performed every transition and when. Resolution requires an action summary and technician findings; closure follows reporter verification or a documented closure policy. Multiple complaints linked to an incident retain their own reporter-facing status updates.

### D. Asset and maintenance management

Maintain campus/building/floor/room/asset hierarchy, owner and backup contacts, and service schedules. Generate calendar-based maintenance tasks with inspection checklists. Store repairs, parts used, technician-confirmed cause where known, and inspection outcomes. Recurrence can generate an inspection/review task; it must not automatically assert a root cause.

### E. Service analytics and reports

Show open/closed/overdue cases, response times, resolution times, compliance with service deadlines, workload, reopened cases, repeat issues, and completed/overdue maintenance. Filter by location, category, priority, and date. Generate weekly/monthly reports; annual reports work when a sufficient reporting period exists.

“No reported issues” must not be presented as “equipment healthy.” Reported complaint volume also depends on adoption, so a low count alone is not evidence of reliable equipment.

## 4. Data feasibility and the intelligence boundary

Sensor data and complaint data are separate requirements. Losing the former does not make complaint NLP impossible, but the attached plan's assumption that historical complaint exports can be obtained is still unconfirmed.

| Required information | Initial source | If unavailable |
|---|---|---|
| Location hierarchy | A manually curated pilot list | Start with a small building/hostel subset. |
| Categories, owners, escalation contacts | Facility-team input or a reviewable pilot configuration | Use an administrator-managed triage queue until ownership is defined. |
| Priority and deadline policies | Facility-team review | Document provisional rules; do not claim institution-approved emergency response. |
| Asset inventory | Manual entry or inventory CSV | Accept location/category reports without an asset ID. |
| Maintenance intervals | Existing schedules or staff-entered, reviewed policies | Demonstrate configurable schedules; do not invent technical servicing intervals. |
| Complaint text and labels | Consented/anonymised existing reports, if available; otherwise newly submitted and expert-labelled cases | Deliver rule-based triage; keep ML evaluation as a bounded research extension. |
| Recurrence and resolution history | Records created by the platform | Accumulate prospectively; initially state “insufficient history.” |

For an NLP study, compare a rule baseline with a lightweight text classifier on held-out, independently labelled complaints. Split by incident and keep near-duplicate texts/paraphrases together to avoid leakage. Report category macro-F1, priority confusion matrices, Critical-class recall/precision, and human-review coverage. Synthetic complaints may exercise the demo and test rules, but performance on synthetic text does not establish campus deployment accuracy. If only synthetic examples are available, label the result as a proof of concept.

Recurring-issue analysis should count distinct incidents or confirmed repairs, not every complaint about a single outage. Use “recorded resolution time” for ticket metrics; complaint timestamps alone do not establish failure onset, physical repair time, or equipment MTBF.

## 5. Broad architecture

See `architecture.svg` / `architecture.png` for the diagram and `architecture.mmd` for its editable Mermaid equivalent.

The platform has one responsive web interface with role-specific views. An authenticated backend validates submissions, enforces permissions, and exposes the complaint, asset, maintenance, and reporting operations. Internally it contains modular triage, workflow, and analytics components. A background worker checks deadlines, generates maintenance tasks, retries notifications, and produces scheduled reports.

Use a relational database for users, roles, locations, assets, complaints, incidents, work orders, policies, maintenance records, decisions, and audit entries. Keep photos and exported reports in file/object storage. Analytics reads these operational records; it does not consume equipment measurements.

For a BTP, implement the backend as a **modular monolith plus a background worker**. The boxes represent responsibilities, not separate microservices. No telemetry gateway, streaming infrastructure, or time-series database is required. Preserve a clean API boundary so a separately scoped sensor integration could be added in future, without implementing speculative connectors now.

Notifications should start with in-app delivery and one available external channel, such as institute email. Track send attempts and failures; configure retries and escalation. Distinguish “notification sent” from “staff acknowledged.” Authentication, role and location permissions, protected attachment access, and audit logs apply across all modules.

## 6. Implementation plan

Illustrative sequence; adjust durations to the team size and academic calendar.

| Phase | Work | Exit criterion |
|---|---|---|
| 1. Scope and policies | Confirm pilot locations, categories, roles, ownership, response deadlines, forms, and closure rules. | Reviewable requirements and seed configuration. |
| 2. End-to-end foundation | Accounts, permissions, location registry, complaint submission, assignment, status updates, action log, and verification. | A complaint completes the full lifecycle with an audit trail. |
| 3. Triage and escalation | Rules, priority reasons, ownership routing, human review, notifications, and deadline jobs. | Demonstrate Critical routing, owner fallback, overdue escalation, and notification retry. |
| 4. Maintenance and operational views | Asset records, calendar tasks, checklists, role-specific dashboards, and exports. | A scheduled inspection becomes a work order and appears in reports. |
| 5. Intelligence extension | Duplicate suggestions, recurrence analysis, label collection, and an NLP baseline if data permits. | Repeat incidents are distinguishable from duplicate reports; model evidence is documented. |
| 6. Pilot and evaluation | Limited user trial, workflow/security checks, usability sessions, final documentation. | Working demo, evaluation results, limitations, and handover materials. |

**Minimum viable product:** complaint lifecycle, rule-based priority, owner routing, human triage, escalation, audit trail, role-specific dashboards, and basic reports.

**Complete revised BTP:** add scheduled maintenance, asset/service history, recurring-issue analysis, duplicate-link suggestions, scheduled reporting, and an evaluated NLP component when complaint labels permit.

**Future work:** BMS integration, energy analysis, equipment anomaly detection, runtime-based servicing, and predictive maintenance. These are outside the current implementation and its success criteria. A sensor simulator is unnecessary for this revised scope.

## 7. Evaluation and deliverables

Validate the system with ordinary, urgent, ambiguous, duplicate, unassigned, overdue, reopened, and recurring-issue scenarios. Include permission checks, rejected cross-role actions, incomplete ownership configuration, attachment access, job retries, and restart-safe deadline processing.

Measure routing correctness against reviewed ownership rules; completeness of audit trails; deadline/escalation correctness; maintenance task generation; task completion and usability; and NLP metrics only where labelled data supports them. Check priority changes and reassignment against explicit deadline policies. Validate that scheduled jobs do not create duplicate tasks or repeated escalation events after retries.

A small pilot can measure acknowledgement/resolution times and workflow adoption. Claim improvement over the old process only if a comparable baseline exists; otherwise report observed pilot outcomes. The platform can report urgent cases but cannot detect unreported emergencies or replace the campus emergency procedure.

Deliver a working application, configuration/seed data, architecture and data model, scenario test results, any labelled complaint dataset and NLP evaluation, pilot/usability report, deployment and user guides, and the final BTP report. Without a live pilot, describe the evaluation as a prototype study and demonstration.

**Scope conclusion:** This is a viable independent project with meaningful intelligence in triage, routing, recurrence, and maintenance planning. Its contribution is explainable and accountable facility-service coordination; measured energy optimisation and equipment failure prediction are removed.
