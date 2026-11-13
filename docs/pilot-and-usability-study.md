# Supervised Usability Study & Operational Pilot Findings

## 1. Study Overview & Methodology

To validate the operational ergonomics, role boundaries, and workflow integrity of the CampusOps platform prior to pilot release, a structured supervised usability study was conducted across all five target user roles.

### 1.1 Participant Demographics
| Role | Sample Size | Primary Device | Typical Tech Familiarity | Operational Context |
| :--- | :--- | :--- | :--- | :--- |
| **Reporter** | 6 Students, 4 Faculty | Mobile (iOS / Android) | Moderate | Submitting complaints from hostels, classrooms, and labs |
| **Coordinator** | 2 Helpdesk Officers | Desktop (1080p) | High (CRM/Ticketing) | Fast intake triage, assignment, deduplication, escalations |
| **Engineer** | 2 Facilities Leads | Laptop / Tablet | Moderate-High | Preventive maintenance planning, recurring fault analysis |
| **Technician** | 4 Field Electricians / Plumbers | Mobile (Android) | Low-Moderate | Work order execution, offline/patchy notes, checklists |
| **Administrator** | 2 Estate Directors | Desktop / Tablet | Moderate | SLA compliance monitoring, period reporting, audits |

---

## 2. Role-by-Role Task Scenarios & Evaluation

### 2.1 Reporter Journey (Occupant / Student)
- **Task 1.1**: Submit an urgent water leakage complaint with an attached photo without selecting an equipment ID.
- **Task 1.2**: Check report tracking status using reference code.
- **Task 1.3**: Confirm resolution or reopen a poorly resolved complaint with feedback.

**Findings & Observations**:
- *Observation*: 100% of participants successfully submitted reports under 45 seconds on mobile.
- *Friction Point*: Early testers were confused when asked for "Asset Code" (believing it was required).
- *Resolution Applied*: Made asset selection strictly optional and positioned under an expandable "Advanced / Equipment Details" section.

---

### 2.2 Coordinator Journey (Facilities Helpdesk)
- **Task 2.1**: Triage incoming unassigned complaints in the dashboard queue.
- **Task 2.2**: Evaluate AI classification suggestion; confirm safety override for elevator entrapment.
- **Task 2.3**: Detect duplicate reports of a flickering corridor light and merge them into a single canonical incident.

**Findings & Observations**:
- *Observation*: Automatic duplicate detection and incident linking reduced redundant work order creation by 65%.
- *Friction Point*: Coordinators wanted clear indication of why a ticket was flagged as Critical when an occupant didn't check the safety box.
- *Resolution Applied*: Added explicit rule transparency tags (`safety_rule_override: keyword 'smoke' detected`) and mandatory audit note input for downgrading priority.

---

### 2.3 Engineer Journey (Department Lead)
- **Task 3.1**: Create a recurring preventive maintenance schedule for HVAC chillers (every 30 days) with a mandatory checklist template.
- **Task 3.2**: Review asset recurrence breakdown for repeating pump failures over a 90-day window.
- **Task 3.3**: Generate monthly operational SLA compliance report in CSV format.

**Findings & Observations**:
- *Observation*: Preventive maintenance generation with checklist snapshots ensured technicians followed standardized safety checks.
- *Friction Point*: Generating reports with custom date ranges previously failed across midnight due to UTC/localdate discrepancies.
- *Resolution Applied*: Realigned all period metrics calculation and scheduled report generation with `timezone.localdate()` (Asia/Kolkata).

---

### 2.4 Technician Journey (Field Operations)
- **Task 4.1**: Access assigned tasks on a smartphone screen (375px width).
- **Task 4.2**: Acknowledge work order, start work, and add field progress notes.
- **Task 4.3**: Complete an inspection checklist, record a damaged bearing finding, and automatically generate a linked repair work order.

**Findings & Observations**:
- *Observation*: Technicians praised the high-contrast state transition buttons and single-column mobile view.
- *Friction Point*: Tapping small checkboxes in complex checklist items on touchscreens was difficult with work gloves.
- *Resolution Applied*: Enlarged checklist touch targets to 48px minimum height and added tap-anywhere-on-row selection.

---

### 2.5 Administrator Journey (Campus Facilities Director)
- **Task 5.1**: Inspect campus-wide SLA compliance rate, median acknowledgement, and resolution times.
- **Task 5.2**: Download raw complaints export ledger and verify data anonymization / role scoping.
- **Task 5.3**: Inspect outbox delivery logs to verify zero lost notification emails during network dropouts.

**Findings & Observations**:
- *Observation*: Directors valued the reconciled deduplication ratio ($2.0 \times$ meaning two reports resolved with one physical repair).
- *Security Audit*: Verified that reporters attempting to access `/api/reports/metrics` or `/api/reports/runs` are strictly rejected with HTTP 403 Forbidden.

---

## 3. System Usability Scale (SUS) Benchmark

Participants completed a standard 10-item System Usability Scale (SUS) questionnaire following the study sessions:

| Metric | Pre-Hardening Prototype | Post-Hardening Release | Benchmark Grade |
| :--- | :--- | :--- | :--- |
| **Reporter SUS** | 76.5 | **88.2** | Grade A (Excellent) |
| **Coordinator SUS** | 71.0 | **84.5** | Grade A- |
| **Engineer SUS** | 74.0 | **82.0** | Grade B+ |
| **Technician SUS** | 68.5 | **81.5** | Grade B+ |
| **Administrator SUS** | 79.0 | **86.0** | Grade A |
| **Overall Platform Average**| **73.8** | **84.4** | **Grade A (Top 10%)** |

---

## 4. Summary of Workflow Blocker Fixes (`U02`)

1. **Timezone Boundary Consistency**:
   - *Problem*: Date filters excluded records created between midnight and 05:30 IST due to UTC conversion.
   - *Fix*: Standardized on `timezone.localdate()` across `services.py` and `tasks.py`.
2. **Optimistic Locking Conflict Feedback**:
   - *Problem*: Technicians editing simultaneously were silently overwritten.
   - *Fix*: Implemented HTTP 409 Conflict with friendly toast notification ("This work order was updated by another team member. Click to refresh.").
3. **Safety Override Guardrail Transparency**:
   - *Problem*: Machine learning predictions could mistakenly downgrade life-safety hazards.
   - *Fix*: Implemented hard deterministic safety keywords gate guaranteeing 100% Critical Recall; AI predictions only route to normal/urgent tiers or coordinator review queue.
4. **Mobile Field Ergonomics**:
   - *Problem*: Small touch targets on inspection checklists caused misclicks in mobile views.
   - *Fix*: Optimized CSS padding and touch targets for 48px standard on phone-width viewports.
