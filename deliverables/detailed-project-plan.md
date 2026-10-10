# CampusOps

## Detailed Project Plan

An intelligent campus complaint and maintenance management platform

Prepared for project-guide and facility-authority review | 7 October 2026

The project brings campus complaints, responsible teams, maintenance tasks, and service records into one system. Its purpose is to make the right work reach the right person, make progress visible, and help the facilities team learn from repeated problems.

This plan describes the proposed application and its day-to-day operation. The application uses reports and records entered by people; it does not require live or historical sensor data. The original technical architecture is retained separately. A new plain-language diagram accompanies this document.

## 1. The project and the problem it solves

Campus facilities include electrical installations, lighting, air conditioning, water and plumbing, lifts, and other shared infrastructure. Problems are reported by students, staff, residents, or the facilities team itself. When reports arrive through separate calls and message threads, it is difficult to establish what is urgent, who owns the work, whether anyone has acknowledged it, and whether the repair actually solved the problem.

The attached original plan identifies fragmented complaint handling, subjective priorities, unclear escalation, and incomplete repair history. CampusOps addresses these needs through a single service process. A complaint becomes an assigned task with a priority, a responsible person, deadlines, progress updates, and a documented outcome. Scheduled inspections and maintenance use the same task process.

Problem statement: Campus facility complaints and maintenance requests lack a unified process for consistent prioritisation, responsibility assignment, progress tracking, verified resolution, and learning from service history. A centralised, role-based platform is needed to capture reported issues, determine explainable priorities from available context, route work to the appropriate personnel, escalate delayed cases, and maintain an auditable record. The platform should use these records to support recurring-issue analysis, scheduled preventive maintenance, dashboards, and periodic reports without depending on sensor or BMS data.

The expected result is a working pilot application that a reporting user, technician, engineer, and facility manager can use together. The project includes the operational workflow, maintenance planning, service analytics, and an evaluated complaint-classification extension where suitable labelled data is available.

The application has four practical goals:

- Give each reported problem a visible owner and progress record.
- Help staff identify urgent work using consistent, reviewable reasoning.
- Make delayed work, recurring issues, and upcoming maintenance visible.
- Give management reliable service reports based on recorded activity.

## 2. How the whole project works

The plain-language overview diagram shows the complete service journey. The process begins with people reporting a problem, and ends with verified resolution and a retained service record. The reporting user sees the status throughout; engineers see their work queue; managers see urgent, escalated, and overdue cases.

Step 1 — Report. A student, staff member, resident, or technician enters a description and location. A photo and equipment reference are optional. The system supplies a tracking number.

Step 2 — Assess. The system identifies a service category and proposes a priority using report content and available context. Critical safety-related reports receive an immediate notification path. Uncertain cases are visible to a coordinator for review.

Step 3 — Assign. The system uses the campus responsibility map to find the appropriate engineer or team. It applies the approved response and resolution deadlines. If responsibility is missing, the report goes to an unassigned-work queue for a coordinator.

Step 4 — Act. The engineer acknowledges responsibility, assigns a technician if necessary, and records progress. The technician documents the work performed and findings before marking the issue resolved.

Step 5 — Verify. The reporting user confirms whether the issue is resolved. Cases are closed under the agreed verification policy, or reopened when the problem remains.

Step 6 — Learn. The platform retains the action history, identifies distinct recurring incidents, and produces operational reports. Repeated issues can lead to a planned inspection. Scheduled maintenance tasks enter the same assignment, deadline, action, and closure process.

Throughout this journey, missed deadlines trigger reminders and escalation to a backup or supervisor. Sending a notification and receiving an acknowledgement are recorded separately.

## 3. Users, responsibilities, and application screens

Reporting users — Students, staff, and residents receive a simple phone-friendly complaint form and a “My complaints” page. They can add information, see progress, confirm resolution, and request reopening. They do not choose the final technical priority.

Technicians — A “My work” page lists tasks by priority and deadline. A task page provides the issue description, location, relevant photos, history, and assigned engineer. Technicians record progress, repair actions, findings, and completion evidence.

Engineers and zone owners — A team work queue shows new, acknowledged, active, waiting, and overdue work. Engineers assign or reassign technicians, change a category or priority with a reason, review recurring issues, and manage maintenance tasks for their areas.

Facility head or coordinator — The management overview highlights critical reports, unassigned work, cases awaiting review, missed deadlines, and unresolved escalations. The authority can drill down to the responsible team, inspect the action history, and review weekly or monthly reports.

Administrators — Configuration pages manage user roles, buildings and rooms, equipment records, service categories, responsibility maps, deadlines, escalation contacts, and inspection schedules. Policy changes retain a change history.

Shared screens include a complaint/task detail page, an asset service-history page, a maintenance calendar, notifications, and reports. Each role sees the information relevant to its responsibility. Reporting users cannot view unrelated users' complaints or internal staff notes merely by knowing a tracking number.

## 4. Complaint registration and issue grouping

The registration form collects the description, building/floor/room or outdoor location, reported safety concern, and reporter details associated with their account. Category may be offered as a hint. A photo and equipment selection are optional, so a user can report a problem without knowing the equipment name.

The form should be short enough for regular use. The system validates required information and gives a clear confirmation with the complaint number. A technician can register an inspection finding without pretending to be a student complainant.

Several people may report the same outage. CampusOps can suggest linking reports based on location, category, time, and similar descriptions. Staff confirm uncertain matches. A shared incident then coordinates the repair, while each original complaint retains its reporter, submission time, and status updates. Linking reports does not delete them.

One outage reported by ten people is one incident with ten reports. Three separate failures of the same light after three completed repairs are three incidents. This distinction is necessary for meaningful recurring-issue analysis.

Example: Multiple hostel residents report that water is unavailable. The coordinator links the related reports to one incident and assigns the plumbing team once. Each resident can still follow the incident's progress through their complaint.

Intake also establishes a reliable starting point for service metrics. The recorded submission time measures when the platform received the report; it does not establish when the equipment physically failed.

## 5. Classification, priority, and human review

Service categories identify who should handle an issue: electrical, lighting, HVAC, water/plumbing, lift, fire/safety, or other agreed pilot services. The initial pilot can use a smaller category list. Configuration should support expanding it without redesigning the complaint process.

The priority levels are Critical (Red), Urgent (Blue), and Normal (Green), following the original proposal. Decisions consider reported safety impact, service disruption, location, time, affected users if reported, and previous recorded incidents. Unknown information remains unknown.

Illustrative examples for facility-team review:

- A reported electric shock or person trapped in a lift receives Critical handling and prompt staff notification.
- A dark hostel staircase at night can be Urgent because of access and safety implications.
- A single light failure in a non-critical area during the day can be Normal.

These are examples, not a fixed campus emergency policy. The team should agree category-specific rules and deadlines with the responsible authority. Each decision displays understandable reasons such as “staircase location + reported at night.” Capital letters, frustration, or a user's claim of urgency alone should not determine technical priority.

The first implementation uses explicit rules and structured information. An optional text-classification model can help infer category and suggest urgency once labelled complaints are available. The model must not delay the critical-report notification path or lower a safety-related rule's priority.

Low-confidence, conflicting, or poorly located complaints appear in a review queue. Staff can change the category, priority, or ownership and must record why. The saved correction becomes a useful example for later evaluation or model improvement.

English and mixed-language complaint handling can be explored using actual pilot needs. Language support should be tested on examples representative of users rather than assumed from a model's description.

## 6. Assignment, progress, escalation, and closure

Responsibility is configured by location and service category, with equipment ownership used when known. Each mapping contains a primary owner, backup, and escalation contact. A report about lighting in one hostel should reach the team assigned to that hostel's lighting, rather than every issue going to the facility head.

The ordinary status sequence is Submitted → Reviewed/Assigned → Acknowledged → In progress → Resolved → Closed. Optional states include Waiting for parts and Awaiting verification. A case may be reassigned, escalated, or reopened with a recorded reason.

Acknowledgement confirms that a staff member has accepted responsibility. It is separate from resolution. Each priority has an acknowledgement deadline and a resolution deadline. Policy specifies working hours, treatment of critical cases, waiting periods, and what happens to deadlines after reassignment or a priority change.

The platform checks due times in the background. An unacknowledged case or unresolved overdue case triggers the configured reminder and escalation chain. Escalation creates a visible record; a supervisor can see whom the system contacted and whether anyone responded. Failed notification attempts are retried and remain visible.

Before marking work resolved, the technician enters the action taken, findings, completion time, and supporting evidence where appropriate. Root cause is recorded only when established; “unknown” is a valid finding. Parts used and costs may be captured when available.

The reporting user is then asked to confirm resolution. If they report that the issue persists, the case reopens. If they do not respond, closure follows a documented policy rather than an unexplained automatic dismissal. Staff-originated maintenance tasks can require engineer verification instead.

Every transition records actor, time, previous state, new state, and reason where needed. Corrections and reassignment remain traceable. Deadline processing must survive restarts without creating duplicate escalations.

## 7. Equipment records and preventive maintenance

The campus location hierarchy is Campus → Zone/Building → Floor → Room or outdoor area. Equipment can be added under a location with its name, type, identifier, responsible team, service contact, and available maintenance details. A full campus inventory is not required before accepting complaints.

An equipment page shows its registered details, reported issues, repair records, last recorded inspection, next planned inspection, and open tasks. These are service records. The page should not present an absence of complaints as evidence that the equipment is physically healthy.

Preventive maintenance is planned through calendar-based schedules, entered or reviewed by authorised staff. A schedule defines the equipment or location, interval/due date, checklist, assigned team, and verification requirement. On the due date or configured lead time, the platform creates a maintenance task in the same work queue as other assigned work.

The technician completes checklist items, adds observations, and records the outcome. A discovered problem may generate a linked repair task. The original inspection remains recorded, so managers can distinguish inspection completion from repair completion.

Recurring incidents provide a second source of maintenance work. For example, multiple separate repairs to the same light within an agreed period can trigger a review task. The engineer decides what to inspect and confirms the cause. The system flags repetition; it does not diagnose wiring, power quality, or hardware failure from complaint text alone.

This module supports planned inspections, servicing, and follow-up. It excludes failure forecasting, sensor-based condition monitoring, and runtime-triggered servicing unless reliable manual runtime records are introduced as a separately reviewed extension.

## 8. Dashboards, management reports, and notifications

The reporting user's dashboard answers “What happened to my complaint?” The technician's dashboard answers “What should I work on next?” The engineer's dashboard answers “What needs action in my area?” The facility head's dashboard answers “Where is work delayed, urgent, repeated, or unassigned?”

Management views include open and closed cases, critical/urgent cases, unassigned work, overdue acknowledgement, overdue resolution, maintenance due, and overdue inspections. Filters cover location, service category, responsible team, priority, and reporting period.

Reports show incoming and completed work, median acknowledgement and recorded resolution times, deadline compliance, reopened cases, recurring incidents, workload, and maintenance completion. Complaint counts and incident counts are shown separately where reports are linked.

Weekly reports focus on current backlog and work requiring action. Monthly reports show service trends, repeated issues, and maintenance compliance. Longer-term reports become meaningful as records accumulate. Annual reporting is supported but cannot present a year's real history before the platform has collected it or received valid records.

Notification events include assignment, critical reports, approaching/missed deadlines, escalation, request for verification, reopening, and maintenance due. Begin with in-app notifications and one available external channel, such as institute email. Additional channels depend on available accounts and service access.

The system retains notification attempts and failures. A message being sent is not proof that staff received or acted on it. Acknowledgement is recorded through a staff action. The application supports facility response but cannot identify an unreported emergency or replace the campus emergency procedure.

## 9. Information used and how the application is built

The project begins with a small manually prepared set of buildings/rooms, service categories, staff roles, responsibility mappings, and provisional policies for review. Equipment inventories and maintenance schedules can be entered manually or imported from structured files if available.

The platform then creates its own history: complaint descriptions, classification decisions, staff corrections, assignments, acknowledgement times, repair actions, verification, inspections, and notification records. Existing complaint or maintenance records may be imported if available and appropriately shared. The core application does not depend on obtaining them.

Broad technical design: one responsive web application connects to a backend that manages complaint handling, access permissions, assignment, maintenance, and reporting. A relational database stores operational records. File storage holds photos and exported reports. A background worker handles deadlines, scheduled tasks, notifications, and report generation.

Build these functions as modules within one backend plus a worker. Separate large distributed services are unnecessary for a pilot. The earlier architecture diagram documents these technical responsibilities; the new overview diagram explains the project to users and authorities.

Important records include users/roles, locations, equipment, complaints, shared incidents, work orders, actions, maintenance schedules, checklist results, priority decisions, escalation policies, notifications, and generated reports. Complaint and maintenance tasks share one underlying work-order process.

Keep access restricted by role and assigned area. Protect uploaded photos, staff notes, and user contact details. Validate files and form inputs, keep an audit history, and provide backups and a documented restore procedure. Policy configuration is versioned so staff can understand why a decision was made at a particular time.

No sensor connectors, time-series readings, energy dashboards, or equipment-control functions are included. Future BMS integration would be a separate expansion rather than a dependency of this build.

## 10. Detailed build sequence and deliverables

Stage 1 — Prepare the service process. Define pilot locations, participating users, service categories, role permissions, responsibility mappings, priority examples, deadlines, and closure rules. Produce the form design, screen sketches, initial data model, and reviewable configuration. Confirm who can validate policies and evaluate the pilot.

Stage 2 — Build one complete complaint journey. Implement login, submission, tracking numbers, owner assignment, acknowledgement, progress updates, resolution notes, verification, and action history. Deliver a working demonstration where a reporter and engineer complete a case from start to finish.

Stage 3 — Add priority, review, and escalation. Implement category/priority rules, readable decision reasons, the review/unassigned queue, deadline tracking, notifications, and supervisor escalation. Demonstrate a critical report, an uncertain case, a missing-owner case, and a missed deadline.

Stage 4 — Add maintenance and service history. Implement equipment records, maintenance schedules, checklists, task generation, repair records, and recurrence flags. Demonstrate a due inspection, a linked repair, and repeated independent incidents leading to a review task.

Stage 5 — Add management views and reporting. Implement dashboards, filters, workload summaries, deadline compliance, weekly/monthly exports, and scheduled generation. Check that displayed counts match the recorded complaints, incidents, and tasks.

Stage 6 — Develop and assess complaint intelligence. Begin collecting reviewed examples earlier in the build. Compare rule-based classification with a text model if sufficient labelled data exists. Add conservative duplicate suggestions and evaluate recurrence detection. Document the dataset, errors, and the limits of the results.

Stage 7 — Run a pilot and prepare handover. Invite a limited group in an academic building or hostel, subject to institutional arrangements. Observe task completion and staff feedback, fix usability issues, complete access/reliability checks, and deliver the final application and project report.

The schedule should be agreed against the academic calendar and team availability. These stages are dependency-based milestones, not a promise of a fixed duration. The minimum useful release is the complete complaint journey with priority rules, ownership, escalation, audit history, and basic dashboards. Maintenance and operational intelligence complete the planned project; NLP is conditional on evidence.

Deliverables include source code and deployment instructions, the working pilot application, seed configuration, user/admin guides, the two architecture views, evaluation results, any usable labelled dataset and model report, and the final BTP report and demonstration.

## 11. Evaluation and a representative demonstration

Operational checks cover ordinary and critical reports, missing ownership, uncertain classification, duplicate reports, reassignment, missed deadlines, waiting for parts, resolution verification, reopening, and scheduled maintenance. Verify that every action is traceable and different roles can perform only authorised actions.

Recurring-issue tests distinguish multiple reports about one outage from separate incidents after prior resolution. Maintenance tests confirm one task is created per due occurrence, checklist completion is retained, and retries do not create duplicate tasks. Notification tests exercise failed delivery and retry; deadline checks include worker/database restart.

Usability sessions ask users to report a problem, find its status, acknowledge an assignment, complete repair notes, and identify overdue work. Record completion success, time, and feedback. A live pilot can measure adoption, acknowledgement/resolution times, and deadline compliance. Claim improvement over the old process only when a comparable baseline exists.

For NLP, use independently reviewed labels and a held-out test set. Keep complaints belonging to the same incident and close paraphrases in the same split. Report category macro-F1, priority confusion, Critical-class recall/precision, and how often cases require human review. Synthetic examples are useful for scenario testing but cannot establish real-campus model accuracy. Without enough real examples, deliver rule-based triage and label the model experiment as a proof of concept.

A representative demonstration uses a hostel staircase light failure reported at night:

- A resident submits the location, description, and photo and receives a tracking number.
- The system proposes Urgent priority with a reason based on staircase access and reported time, then routes it to the hostel lighting owner.
- A second resident reports the same issue; staff link the reports to one incident.
- The owner misses the acknowledgement deadline, so the backup/supervisor is notified and the escalation is logged.
- A technician repairs the light, records the action, and marks the incident resolved. Reporters receive an update and verify the outcome under the closure policy.
- If later independent failures occur, the recurrence rule flags them for engineer review and a maintenance inspection can be scheduled.

The manager can follow the responsible person, delay, action taken, outcome, and recurrence from the same records. This demonstrates the project's practical contribution without inventing sensor readings, energy savings, or failure predictions.

## 12. Decisions needed for the pilot

The build can begin with a demonstration configuration. Before institutional use, the facilities team needs to confirm the pilot locations and services, participating owners and backups, priority examples, response/resolution policies, maintenance schedules, verification rules, and available notification channel.

These inputs are operational configuration, not a request for sensor access. If a complete equipment inventory is unavailable, begin with location-based complaints and add assets progressively. If historic complaint records are unavailable, accumulate history through use. If a live pilot cannot be arranged, evaluate the application through reviewed scenarios and usability sessions and describe the outcome as a prototype evaluation.

Success means that users can report and track problems, the responsible team can complete and document work, delayed cases become visible, scheduled inspections are followed through, and management can review trustworthy service records. The project remains useful from its first complete workflow, while longer-term analytics improve as genuine history accumulates.
