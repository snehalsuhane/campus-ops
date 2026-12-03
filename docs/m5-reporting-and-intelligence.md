# Milestone 5: Reconciled Operational Metrics, Management Reports, and Complaint Intelligence

This document describes the reporting implementation and the reporting-era NLP evaluation extension, alongside the current live NLP intake. Numerical NLP results below come from the command's curated example complaints; they are not a campus pilot or a validated operational dataset.

---

## 1. Executive Summary

Milestone 5 transforms operational records collected by CampusOps into auditable institutional intelligence, management visibility, and reproducible period reports. It solves three critical operational challenges:

1. **Reporting Integrity**: Separates raw student complaint volume from underlying canonical incidents to prevent duplicate reporting from inflating outage counts.
2. **Defensible Service-Level Metrics**: Implements mathematically unambiguous definitions for acknowledgement medians, resolution medians (strictly excluding pending cases), and SLA compliance rates.
3. **Evaluation-only triage comparison**: Compares a text classifier with a rule baseline and a keyword override. The live complaint workflow now uses the separate hybrid NLP pipeline in `operations/nlp_live.py` to set initial priority, deadlines and critical alerts; see `docs/api-and-permissions.md`.

---

## 2. Reconciled Metrics Engine (`R01`)

Implemented in `operations/services.py` via `calculate_period_metrics()`.

### 2.1 Mathematical Formulations

#### 1. Reconciled Volume & Deduplication Ratio
When $N$ students report the same burst pipe, they merge into 1 canonical incident.
$$\text{Complaint Count} = \text{Count of user-submitted complaint rows in period}$$
$$\text{Incident Count} = \text{Count of distinct canonical Incident IDs linked to those complaints}$$
$$\text{Deduplication Ratio} = \frac{\text{Complaint Count}}{\max(1, \text{Incident Count})}$$

#### 2. Median Acknowledgement Time ($T_{\text{ack}}$)
Computed exclusively for work orders where staff acknowledgement is recorded:
$$T_{\text{ack}} = \text{median}(\text{acknowledged\_at} - \text{created\_at}) \quad \text{(hours)}$$

#### 3. Median Resolution Time ($T_{\text{res}}$)
Unresolved or open tasks are strictly excluded from resolution time calculations to avoid distortion:
$$T_{\text{res}} = \text{median}(\text{resolved\_at} - \text{created\_at}) \quad \text{(hours, for resolved orders)}$$

#### 4. SLA Deadline Compliance Rate ($SLA_{\text{comp}}$)
* **Eligible Population (Denominator)**:
  $$\text{Eligible} = \text{WorkOrders resolved in period} + \text{WorkOrders open where } \text{resolution\_due} < \text{period\_end}$$
* **Compliant Population (Numerator)**:
  $$\text{Compliant} = \text{WorkOrders resolved in period where } \text{resolved\_at} \le \text{resolution\_due}$$
* **SLA Rate**:
  $$SLA_{\text{comp}} = \frac{\text{Compliant}}{\text{Eligible}} \times 100$$
  *(Defined as 100.0% when $\text{Eligible} = 0$)*

#### 5. Preventive Maintenance Compliance Rate ($PM_{\text{comp}}$)
$$\text{Due} = \text{Maintenance occurrences with due\_date in period}$$
$$\text{Completed} = \text{Due occurrences marked status='completed'}$$
$$PM_{\text{comp}} = \frac{\text{Completed}}{\text{Due}} \times 100$$
*(Defined as 100.0% when $\text{Due} = 0$)*

#### 6. Reopen Rate ($R_{\text{rate}}$)
$$\text{Reopened Count} = \text{Work orders in period with at least one 'reopen' ActionLog}$$
$$R_{\text{rate}} = \frac{\text{Reopened Count}}{\text{Total Resolved Orders}} \times 100$$
*(Defined as 0.0% when $\text{Total Resolved Orders} = 0$)*

---

## 3. Asynchronous Export Architecture (`R03`)

### 3.1 `ReportRun` Model Specification

Model located in `operations/models.py`:

```python
class ReportRun(models.Model):
    REPORT_TYPES = [
        ('weekly_operational', 'Weekly Operational Summary'),
        ('monthly_service', 'Monthly SLA & Service Trends'),
        ('raw_complaints', 'Complaints & Incidents Ledger'),
        ('maintenance_compliance', 'Preventive Maintenance Ledger'),
    ]
    FORMATS = [('csv', 'CSV (.csv)'), ('json', 'JSON (.json)')]
    STATUSES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    report_type = models.CharField(max_length=40, choices=REPORT_TYPES)
    export_format = models.CharField(max_length=10, choices=FORMATS, default='csv')
    status = models.CharField(max_length=20, choices=STATUSES, default='pending')
    parameters = models.JSONField(default=dict, blank=True)
    file_path = models.CharField(max_length=500, blank=True, null=True)
    file_size_bytes = models.PositiveIntegerField(default=0)
    row_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, null=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)
```

### 3.2 Security Controls & File Streaming

1. **Path Traversal / Local File Inclusion (LFI) Defense**:
   Before streaming any report file, the server resolves canonical paths with `os.path.realpath()` and verifies that the target resides strictly within `<BASE_DIR>/data/exports/`:
   ```python
   export_dir = os.path.realpath(os.path.join(settings.BASE_DIR, 'data', 'exports'))
   real_file_path = os.path.realpath(run.file_path)
   if not (real_file_path == export_dir or real_file_path.startswith(export_dir + os.sep)):
       raise ApiError('Access denied: invalid file path.', 403)
   ```
2. **HTTP Header Sanitization**:
   Filenames are scrubbed of carriage return (`\r`), newline (`\n`), and quote characters to prevent HTTP response splitting.
3. **Download Headers**:
   ```http
   X-Content-Type-Options: nosniff
   Cache-Control: private, no-cache, no-store, must-revalidate
   Content-Disposition: attachment; filename="report_1_monthly_service.csv"
   ```
4. **Role-Based Access Control**:
   Reporters receive `403 Forbidden` on all analytics endpoints. Engineers access only their requested runs; coordinators and administrators can view institutional runs.

### 3.3 Background Tasks & Automation

Implemented in `automation/tasks.py`:
* `generate_scheduled_reports()`: Called by the staging worker once per cycle. It requests weekly operational CSVs and monthly service JSONs using an active coordinator or administrator account. Celery Beat is described in source comments but is not configured in this repository.
* Management command:
  ```bash
  python manage.py generate_period_report --type monthly_service --format csv
  ```

---

## 4. Frontend Management Analytics Dashboard (`R02`)

Implemented in `frontend/src/main.tsx`:
* **Navigation Tab**: Appears conditionally for staff roles (`engineer`, `coordinator`, `admin`).
* **Period Presets**: Quick-select buttons for **Last 7 Days**, **Last 30 Days**, **Last 90 Days**, and custom calendar picker.
* **Hierarchical Filters**: Dropdowns for location (recursively expanding children) and service category.
* **KPI Widgets**:
  * Deduplication Ratio card highlighting complaint-to-incident consolidation.
  * SLA Compliance percentage card with eligible/compliant volume badges.
  * Median Acknowledgement and Resolution duration indicators.
  * Preventive Maintenance compliance gauge.
* **Workload Breakdown Meters**: Visual horizontal progress bars showing volume by category, task state, and priority.
* **Export Modal & Ledger**: Interface to launch asynchronous export jobs and monitor statuses in real time, with immediate download buttons.

---

## 5. Stage 6: Incident-Aware NLP & Hybrid Triage Gate (`N01`–`N03`)

Implemented in `operations/classifier.py`.

```mermaid
flowchart TD
    In[Evaluation input] --> RuleCheck{"Safety keyword check?"}
    RuleCheck -- Yes (Hazardous) --> Crit[Safety Rule Override<br/>Priority: Critical<br/>Confidence: 100%]
    RuleCheck -- No --> ML[TF-IDF + Centroid Cosine Classifier]
    ML --> Conf{"Model Confidence &ge; 0.80?"}
    Conf -- Yes --> Sug[Propose Predicted Category & Priority]
    Conf -- No --> Rev[Route to Coordinator Review Queue<br/>requires_human_review = True]
    Crit --> Result[Evaluation result]
    Sug --> Result
    Rev --> Result
```

### 5.1 Incident-Aware Splitting
Splitting duplicate complaints randomly across train and test sets creates artificial data leakage (the classifier memorizes words from one report and tests on another report of the exact same outage).

`incident_aware_split()` groups complaints strictly by `canonical_incident_id`:
$$\text{Train Incidents} \cap \text{Test Incidents} = \emptyset$$
$$\text{Leakage Count} = 0$$

### 5.2 Lightweight Pure-Python Text Classifier
* **Tokenization**: Lowercasing, alphanumeric extraction `[a-z0-9]+`, bigram generation (`words[i]_words[i+1]`), and domain stop-word removal.
* **TF-IDF**: Smooth inverse document frequency $\text{IDF}(w) = \ln\left(\frac{1 + N}{1 + \text{DF}(w)}\right) + 1.0$, with L2 vector normalisation.
* **Centroid Cosine Classification**: Calculates class centroid vectors $C_c = \frac{\sum_{d \in c} v_d}{\|\sum_{d \in c} v_d\|_2}$.
* **Calibrated Confidence**: Evaluates temperature-scaled softmax probabilities over non-negative cosine similarities:
  $$P(c|x) = \frac{\exp(\tau \cdot \text{sim}(x, C_c))}{\sum_k \exp(\tau \cdot \text{sim}(x, C_k))}$$

### 5.3 Hybrid Keyword Override
* Evaluates safety keywords (`spark`, `smoke`, `fire`, `gas leak`, `trapped`, `electrocution`, `bare wire`).
* If matched, priority is unconditionally forced to `critical` with `priority_source='safety_rule_override'` and confidence `1.0`.
* The override covers the configured keywords. Its recall on campus reports or other hazard descriptions has not been established here.

### 5.4 Evaluation results

`python manage.py evaluate_nlp --json` produces category and priority metrics, a confusion matrix, and the dataset summary for the records available when it runs. The command includes curated example complaints by default and may include local database complaints. This repository does not contain a saved evaluation run tied to a versioned, independently labelled campus dataset, so this document does not report performance percentages or claim operational accuracy.

---

## 6. Verification and Command Reference

### 6.1 Test Suite
The full `scripts/check.sh` run on 30 November 2026 found 69 backend tests, with 2 PostgreSQL-only tests skipped under SQLite; the frontend build passed. The named test classes below cover this document's features:
* `Sprint5AMetricsTests`: Mathematical validation of medians, SLA denominators, deduplication ratios.
* `Sprint5BReportingTests`: REST endpoints, ReportRun lifecycle, path traversal rejection, scheduled task generation.
* `Sprint5ENLPTests`: Incident grouping, TF-IDF vectorizer, keyword override, and evaluation review flag.

### 6.2 CLI Commands

```bash
# 1. Full integrity verification script (Django checks, migrations, tests, Vite build)
PATH="$(pwd)/.venv/bin:$PATH" ./scripts/check.sh

# 2. Generate a period report via management command
python manage.py generate_period_report --type monthly_service --format csv
python manage.py generate_period_report --type raw_complaints --format json --actor coordinator

# 3. Run Stage 6 NLP evaluation
python manage.py evaluate_nlp
python manage.py evaluate_nlp --json --threshold 0.85
```
