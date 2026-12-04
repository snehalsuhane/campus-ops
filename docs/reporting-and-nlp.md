# Reporting and NLP evaluation

CampusOps separates submitted complaint volume from shared incidents, records report exports in an audit ledger, and provides development evaluations for text classification. Metric calculations are in [operations/services.py](../operations/services.py); the API and role boundaries are described in [api-and-permissions.md](api-and-permissions.md).

## Metric definitions

The reporting period selects complaints by submission date, with optional category and location filters. Location scope includes descendants. Linked incidents are resolved to their canonical incident before collecting the associated work orders. Service metrics describe this complaint cohort and its recorded work-order milestones; they are not a separate cohort selected by resolution date.

| Metric | Definition |
|---|---|
| Complaint count | Submitted complaint rows in the selected period and scope. |
| Incident count | Distinct canonical incidents linked to those complaints. |
| Deduplication ratio | Complaint count divided by `max(1, incident count)`. Individual reports remain distinct when their incidents are linked. |
| Median acknowledgement time | Median nonnegative hours from incident creation to recorded work-order acknowledgement. Orders without acknowledgement are excluded. |
| Median resolution time | Median nonnegative hours from incident creation to recorded work-order resolution. Orders without a resolution timestamp are excluded. |
| SLA compliance | Compliant resolved orders divided by eligible orders, multiplied by 100. Eligible orders have a resolution timestamp, or are open with a resolution deadline before the period end. A resolved order is compliant when its resolution timestamp is on or before its deadline. |
| Preventive maintenance compliance | Completed maintenance occurrences divided by occurrences due in the period and scope, multiplied by 100. |
| Reopen rate | Distinct scoped work orders with a reopen action divided by the number of valid recorded resolution durations, multiplied by 100. Reopen actions are not separately filtered by action date. |

Missing medians are returned as null. SLA and maintenance compliance default to 100% when no orders or occurrences are eligible; these values should be read alongside their counts. Reopen rate defaults to 0% when no valid resolution durations exist. Deadlines remain provisional campus policy.

## Report exports and access

The analytics screen offers period presets, custom dates, location/category filters, workload breakdowns, and CSV/JSON exports. Each export has a `ReportRun` ledger entry recording its request, parameters, status, and output metadata. This supports tracing a downloaded file back to the request that produced it.

Report files stay under protected `data/exports/` storage. Downloads check the resolved file path, sanitize response filenames, and disable caching. Reporters cannot access analytics; engineers access their own export runs, while coordinators and administrators can inspect institutional runs.

The staging scheduler in [automation/worker.py](../automation/worker.py) processes notifications, overdue escalation, maintenance occurrences, and scheduled reports each cycle, then waits 60 seconds. Scheduled report generation checks weekly/monthly periods to avoid duplicate requests and uses an active coordinator or administrator account. No external task broker is required. A report may also be generated directly:

```bash
python manage.py generate_period_report --type monthly_service --format csv
python manage.py generate_period_report --type raw_complaints --format json --actor coordinator
```

## NLP design and evaluation methodology

The evaluation module, [operations/classifier.py](../operations/classifier.py), compares an explainable rule baseline, a pure-Python TF-IDF/centroid classifier, and a hybrid keyword override with a confidence threshold. The threshold marks uncertain predictions for human review in evaluation output; it does not create a coordinator review queue. Model scores do not establish calibrated probabilities or real-world safety guarantees.

The live intake pipeline in [operations/nlp_live.py](../operations/nlp_live.py) combines contextual hazard/service rules with TF-IDF/logistic regression. It sets initial priority, deadlines, and critical alerts, while the reporter-selected service category controls assignment. Staff can inspect the versioned assessment and override priority with an audited reason. Live assessment behavior is detailed in the [API contract](api-and-permissions.md).

Both evaluation paths group related complaints by canonical incident before splitting data. Keeping an incident entirely in one split prevents duplicate descriptions of the same outage from appearing in both training and test sets. Evaluation should report the dataset version, incident counts, split configuration, category/priority precision and recall, macro-F1, confusion matrices, and review coverage.

```bash
# Compare the evaluation classifiers.
python manage.py evaluate_nlp --json --threshold 0.85

# Train and evaluate the live hybrid pipeline.
python manage.py train_nlp
```

The evaluation command includes curated examples and may include local database complaints. Live training uses curated examples and the bundled synthetic CSV by default. These development examples do not establish accuracy on independently labelled campus reports. A campus evaluation requires a versioned dataset, reviewed labels, incident-separated holdout predictions, and documented error analysis. No verified campus performance percentages are claimed here.

## Verification

Backend tests cover metric denominators and medians, export permissions and path restrictions, scheduling, incident-separated evaluation, and live triage. See the [demonstration and evaluation guide](demo-and-evaluation.md) for evidence status and assessment scenarios, and the [README](../README.md#verification) for verification commands.
