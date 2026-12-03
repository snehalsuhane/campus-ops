import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone

CATEGORIES = [('lighting', 'Lighting'), ('electrical', 'Electrical'), ('hvac', 'Air conditioning'),
              ('plumbing', 'Water & plumbing'), ('safety', 'Fire & safety'), ('other', 'Other')]
PRIORITIES = [('critical', 'Critical'), ('urgent', 'Urgent'), ('normal', 'Normal')]
STATES = [('submitted', 'Needs assignment'), ('assigned', 'Assigned'), ('acknowledged', 'Acknowledged'),
          ('in_progress', 'In progress'), ('waiting', 'Waiting for parts'), ('resolved', 'Awaiting verification'),
          ('closed', 'Closed'), ('merged', 'Merged into another incident')]

# WorkOrder source: what originated this work order.
WORK_ORDER_SOURCES = [
    ('complaint', 'User complaint'),
    ('staff_report', 'Staff-originated report'),
    ('maintenance', 'Preventive maintenance schedule'),
    ('bms_alert', 'BMS / sensor alert'),
]

# Notification outbox states.
OUTBOX_STATES = [
    ('pending', 'Pending'),
    ('processing', 'Processing'),
    ('sent', 'Sent'),
    ('failed', 'Failed'),
    ('dead_letter', 'Dead letter'),
]


class Profile(models.Model):
    ROLES = [('reporter', 'Reporter'), ('technician', 'Technician'), ('engineer', 'Engineer'),
             ('coordinator', 'Coordinator'), ('administrator', 'Administrator')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLES)
    designation = models.CharField(max_length=100, blank=True)
    email_notifications = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.user.get_full_name()} ({self.get_role_display()})'


class Location(models.Model):
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, choices=[('campus', 'Campus'), ('building', 'Building'), ('floor', 'Floor'), ('room', 'Room'), ('outdoor', 'Outdoor')])
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')
    is_active = models.BooleanField(default=True)

    @property
    def full_name(self):
        names, node, visited = [], self, set()
        while node and node.pk not in visited:
            visited.add(node.pk)
            names.append(node.name)
            node = node.parent
        return ' / '.join(reversed(names))

    def __str__(self):
        return self.full_name


class StaffScope(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='scopes')
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    category = models.CharField(max_length=20, choices=CATEGORIES, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'location', 'category'], name='unique_staff_scope')]


class Asset(models.Model):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=40, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name='assets')
    # M4 Sprint 0: extended asset metadata
    manufacturer = models.CharField(max_length=100, blank=True)
    model_number = models.CharField(max_length=80, blank=True)
    installed_at = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True,
                                    help_text='Inactive assets are archived; historical work orders are preserved.')

    def __str__(self):
        return f'{self.code} · {self.name}'


class ResponsibilityMapping(models.Model):
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='responsibilities')
    backup = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='backup_responsibilities')
    escalation_contact = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='escalation_responsibilities')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['location', 'category'], name='unique_responsibility')]


class Incident(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    # M4 Sprint D: canonical incident for shared-incident linking.
    # When canonical is set, this incident's work order has been merged into
    # the canonical incident's work order. All complaints are retained.
    canonical = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT,
                                  related_name='duplicates',
                                  help_text='Set when this incident is merged into another.')


class Complaint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='complaints')
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name='complaints')
    title = models.CharField(max_length=160)
    description = models.TextField()
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    location_detail = models.CharField(max_length=240, blank=True)
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.PROTECT)
    equipment_detail = models.CharField(max_length=240, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    # Legacy reports only; new intake derives priority from text and ignores this flag.
    safety_concern = models.BooleanField(default=False)
    nlp_suggestion = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    idempotency_key = models.CharField(max_length=80)
    payload_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['reporter', 'idempotency_key'], name='unique_reporter_submission')]
        ordering = ['-created_at']


class WorkOrder(models.Model):
    incident = models.OneToOneField(Incident, on_delete=models.PROTECT, related_name='work_order')
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='work_orders')
    # priority and priority_reason are intentionally NOT stored here.
    # Always read from PriorityDecision.objects.filter(work_order=self).last()
    # Use the .priority and .priority_reason properties below.
    source = models.CharField(max_length=20, choices=WORK_ORDER_SOURCES, default='complaint')
    source_ref = models.CharField(max_length=120, blank=True,
                                  help_text='Originating event ID for BMS alerts or maintenance occurrence ID')
    state = models.CharField(max_length=20, choices=STATES, default='submitted')
    revision = models.PositiveIntegerField(default=0)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_due = models.DateTimeField()
    resolution_due = models.DateTimeField()
    deadline_policy_version = models.CharField(max_length=20, default='prototype-v1')
    # M4 Sprint 0: direct asset link so maintenance WOs appear in asset history.
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='work_orders',
                              help_text='Populated for maintenance WOs; complaint WOs inherit via Complaint.asset.')
    # M4 Sprint 0: root cause recorded when marking resolved.
    root_cause = models.TextField(blank=True,
                                  help_text='Technician description of why the fault occurred.')
    # M4 Sprint D: incident-merge link. Set when this WO is absorbed into another.
    merged_into = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='merged_orders',
                                    help_text='Points to the canonical WO when this one is merged.')

    class Meta:
        indexes = [
            models.Index(fields=['assignee', 'state']),
            models.Index(fields=['state', 'resolution_due']),
            models.Index(fields=['state', 'acknowledgement_due']),
            models.Index(fields=['asset', 'state']),
        ]

    @property
    def priority(self):
        """Effective priority: always the most recent PriorityDecision."""
        last = self.priority_decisions.order_by('created_at').last()
        return last.priority if last else 'normal'

    @property
    def priority_reason(self):
        """Reason from the most recent PriorityDecision."""
        last = self.priority_decisions.order_by('created_at').last()
        return last.reason if last else ''


# ---------------------------------------------------------------------------
# Sprint A: Immutable priority decision history
# ---------------------------------------------------------------------------

class PriorityDecision(models.Model):
    """One immutable row per priority assessment or manual override.

    The latest row (by created_at) determines the effective priority.
    Never update an existing row — create a new one.
    """
    SOURCES = [
        ('system', 'System (rule-based)'),
        ('engineer', 'Engineer override'),
        ('coordinator', 'Coordinator override'),
    ]
    work_order = models.ForeignKey(WorkOrder, on_delete=models.PROTECT, related_name='priority_decisions')
    priority = models.CharField(max_length=20, choices=PRIORITIES)
    source = models.CharField(max_length=20, choices=SOURCES)
    rule_id = models.CharField(max_length=60, blank=True,
                               help_text='Rule identifier from decide_priority(); blank for human overrides')
    policy_version = models.CharField(max_length=20, default='prototype-v1')
    reason = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              help_text='Null for system decisions')
    override_safety_acknowledged = models.BooleanField(default=False,
        help_text='True when actor explicitly acknowledged overriding a safety-critical priority')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [models.Index(fields=['work_order', 'created_at'])]

    def __str__(self):
        return f'{self.get_priority_display()} ({self.get_source_display()}) @ {self.created_at:%Y-%m-%d %H:%M}'


# ---------------------------------------------------------------------------
# Sprint B/C/D: Notification infrastructure
# ---------------------------------------------------------------------------

class NotificationOutbox(models.Model):
    """Durable outgoing event written in the same transaction as the workflow action.

    One row per (recipient, channel). The outbox processor reads pending rows
    and delivers them, writing DeliveryAttempt rows for each try.
    """
    CHANNELS = [('inapp', 'In-app'), ('email', 'Email')]
    # event_key enforces idempotency: same event cannot be queued twice.
    # Key format includes work order, event type, recipient, channel, and event identity.
    event_key = models.CharField(max_length=250, unique=True)
    event_type = models.CharField(max_length=60)
    work_order = models.ForeignKey(WorkOrder, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='outbox_events')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='outbox_items')
    channel = models.CharField(max_length=10, choices=CHANNELS)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=OUTBOX_STATES, default='pending')
    attempts = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(default=timezone.now)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['status', 'next_retry_at']),
            models.Index(fields=['recipient', 'status']),
        ]

    def __str__(self):
        return f'{self.event_type} → {self.recipient_id} via {self.channel} [{self.status}]'


class Notification(models.Model):
    """In-app notification written by the outbox processor (never directly by workflow code)."""
    source_outbox = models.OneToOneField('NotificationOutbox', null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name='notification')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='notifications')
    event_type = models.CharField(max_length=60)
    work_order = models.ForeignKey(WorkOrder, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='notifications')
    complaint_ref = models.CharField(max_length=30, blank=True)
    message = models.TextField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['recipient', 'read', 'created_at'])]


class DeliveryAttempt(models.Model):
    """One row per outbox delivery attempt."""
    OUTCOMES = [('success', 'Success'), ('fail', 'Fail')]
    outbox_item = models.ForeignKey(NotificationOutbox, on_delete=models.CASCADE,
                                    related_name='delivery_attempts')
    attempted_at = models.DateTimeField(auto_now_add=True)
    outcome = models.CharField(max_length=10, choices=OUTCOMES)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ['attempted_at']


class EscalationEvent(models.Model):
    """One row per threshold-crossing per escalation level.

    The unique event_key prevents duplicate escalation records across
    worker restarts and repeated sweeps.

    Key format:
        "{work_order_id}:{threshold_type}:{escalation_level}:{deadline_epoch_hour}"

    deadline_epoch_hour = int(deadline.timestamp()) // 3600
    This keeps the key stable across repeated 5-minute sweeps.
    """
    THRESHOLD_TYPES = [('ack', 'Acknowledgement overdue'), ('resolution', 'Resolution overdue')]
    event_key = models.CharField(max_length=250, unique=True)
    work_order = models.ForeignKey(WorkOrder, on_delete=models.PROTECT, related_name='escalation_events')
    threshold_type = models.CharField(max_length=20, choices=THRESHOLD_TYPES)
    escalation_level = models.PositiveSmallIntegerField(
        help_text='0 = primary owner, 1 = backup, 2 = supervisor/coordinator')
    policy_version = models.CharField(max_length=20, default='prototype-v1')
    contacts_notified = models.JSONField(default=list,
                                         help_text='List of user IDs notified at this level')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['work_order', 'threshold_type', 'escalation_level'])]

    def __str__(self):
        return f'ESC-{self.work_order_id} {self.threshold_type} L{self.escalation_level}'


# ---------------------------------------------------------------------------
# Existing models (unchanged)
# ---------------------------------------------------------------------------

class ActionLog(models.Model):
    work_order = models.ForeignKey(WorkOrder, on_delete=models.PROTECT, related_name='actions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=30)
    previous_state = models.CharField(max_length=20, blank=True)
    new_state = models.CharField(max_length=20, blank=True)
    note = models.TextField(blank=True)
    internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['created_at', 'id']


class Attachment(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name='attachments')
    file = models.FileField(upload_to='complaint-photos/%Y/%m/')
    name = models.CharField(max_length=100)
    content_type = models.CharField(max_length=30)


# ---------------------------------------------------------------------------
# M4 Sprint B: Planned maintenance schedules and occurrences
# ---------------------------------------------------------------------------

GENERATION_POLICIES = [
    ('catch_up', 'Generate all missed occurrences on catch-up'),
    ('skip_missed', 'Skip missed periods; resume from today'),
]

OCCURRENCE_STATES = [
    ('pending', 'Pending generation'),
    ('generated', 'Work order generated'),
    ('completed', 'Inspection completed'),
    ('skipped', 'Skipped'),
]


class MaintenanceSchedule(models.Model):
    """Defines a recurring inspection or preventive maintenance task.

    Exactly one of asset/location must be set (enforced by DB constraint).
    When asset is set, the generated work order is asset-specific.
    When location is set, the generated work order covers the whole location.
    """
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.PROTECT,
                              related_name='schedules')
    location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name='schedules')
    category = models.CharField(max_length=20, choices=CATEGORIES)
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    interval_days = models.PositiveIntegerField(
        help_text='Recurrence interval in days (7, 30, 90, 180, 365).')
    checklist_template = models.JSONField(default=list,
        help_text='List of {id, label, required} items for the inspection checklist.')
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name='maintained_schedules')
    start_date = models.DateField(help_text='Recurrence anchor — first scheduled date.')
    next_due_date = models.DateField(help_text='Next expected occurrence date (maintained by generator).')
    last_generated_at = models.DateTimeField(null=True, blank=True)
    generation_policy = models.CharField(max_length=20, choices=GENERATION_POLICIES,
                                         default='catch_up')
    version = models.PositiveSmallIntegerField(default=1,
        help_text='Incremented when schedule parameters change; historical occurrences retain their snapshot.')
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name='created_schedules')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(asset__isnull=False, location__isnull=True) |
                    models.Q(asset__isnull=True, location__isnull=False)
                ),
                name='schedule_has_exactly_one_target',
            )
        ]
        ordering = ['next_due_date']

    def __str__(self):
        target = self.asset or self.location
        return f'{self.title} · every {self.interval_days}d · {target}'


class MaintenanceOccurrence(models.Model):
    """One scheduled inspection instance generated from a MaintenanceSchedule.

    The unique constraint on (schedule, due_date) makes generation idempotent:
    get_or_create() plus the DB constraint prevent duplicates even under
    concurrent workers.
    """
    schedule = models.ForeignKey(MaintenanceSchedule, on_delete=models.PROTECT,
                                 related_name='occurrences')
    due_date = models.DateField()
    work_order = models.OneToOneField(WorkOrder, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name='maintenance_occurrence')
    status = models.CharField(max_length=20, choices=OCCURRENCE_STATES, default='pending')
    schedule_version = models.PositiveSmallIntegerField(
        help_text='Snapshot of schedule.version at generation time.')
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name='completed_occurrences')
    skipped_at = models.DateTimeField(null=True, blank=True)
    skip_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['schedule', 'due_date'],
                                    name='unique_occurrence_per_schedule_date')
        ]
        ordering = ['due_date']

    def __str__(self):
        return f'{self.schedule.title} due {self.due_date} [{self.status}]'


# ---------------------------------------------------------------------------
# M4 Sprint C: Checklist results and maintenance findings
# ---------------------------------------------------------------------------

class ChecklistResult(models.Model):
    """Completed inspection record for a MaintenanceOccurrence.

    checklist_snapshot stores the template exactly as it was at submission —
    changes to the schedule template do not rewrite past inspection records.
    Items is a list of {id, label, checked, note}.
    """
    occurrence = models.OneToOneField(MaintenanceOccurrence, on_delete=models.PROTECT,
                                      related_name='checklist_result')
    checklist_snapshot = models.JSONField(
        help_text='Copy of schedule.checklist_template at submission time.')
    items = models.JSONField(
        help_text='List of {id, label, checked, note} — one entry per checklist item.')
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name='checklist_results')
    completed_at = models.DateTimeField(auto_now_add=True)
    findings = models.TextField(blank=True,
        help_text='Free-text summary of inspection findings; non-empty when has_findings is True.')
    has_findings = models.BooleanField(default=False)
    # Supervisor reopen audit fields.
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='reopened_checklists')
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        ordering = ['-completed_at']

    def __str__(self):
        return f'Checklist for {self.occurrence} by {self.completed_by}'


class MaintenanceFinding(models.Model):
    """A fault discovered during an inspection that requires a follow-up repair.

    Creates a WorkOrder directly (source='maintenance') — never a Complaint.
    A Complaint represents a user-submitted report; a Finding is a technician
    discovery. Using Complaint here would corrupt the complaint audit trail.
    """
    SEVERITIES = [
        ('low', 'Low — monitor at next inspection'),
        ('medium', 'Medium — schedule repair soon'),
        ('high', 'High — repair within this week'),
        ('critical', 'Critical — repair immediately'),
    ]
    checklist_result = models.ForeignKey(ChecklistResult, on_delete=models.PROTECT,
                                         related_name='finding_records')
    description = models.TextField()
    severity = models.CharField(max_length=20, choices=SEVERITIES)
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='maintenance_findings')
    repair_work_order = models.OneToOneField(WorkOrder, null=True, blank=True,
                                             on_delete=models.SET_NULL,
                                             related_name='maintenance_finding',
                                             help_text='Repair WO generated from this finding (source=maintenance).')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Finding ({self.severity}) — {self.description[:60]}'


# ---------------------------------------------------------------------------
# M4 Sprint D: Shared incident linking
# ---------------------------------------------------------------------------

class IncidentLink(models.Model):
    """Audit record for a coordinator-confirmed incident merge.

    canonical: the incident whose work order survives and continues.
    merged:    the incident whose work order is set to state='merged'.

    All complaints of the merged incident are retained; their reporters
    receive a notification and can follow the canonical work order's progress.
    Circular links are prevented in the service layer.
    """
    canonical = models.ForeignKey(Incident, on_delete=models.PROTECT,
                                  related_name='absorbed_incidents')
    merged = models.ForeignKey(Incident, on_delete=models.PROTECT,
                               related_name='merged_into_link')
    linked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  related_name='incident_links')
    reason = models.TextField()
    # Deadline audit: snapshot before and after reconciliation.
    ack_deadline_before = models.DateTimeField()
    ack_deadline_after = models.DateTimeField()
    res_deadline_before = models.DateTimeField()
    res_deadline_after = models.DateTimeField()
    # Priority audit.
    priority_before = models.CharField(max_length=20)
    priority_after = models.CharField(max_length=20)
    linked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['canonical', 'merged'],
                                    name='unique_incident_link')
        ]
        ordering = ['-linked_at']

    def __str__(self):
        return f'Incident {self.merged_id} → canonical {self.canonical_id} by {self.linked_by}'


# ---------------------------------------------------------------------------
# M5: Asynchronous report generation and data exports
# ---------------------------------------------------------------------------

class ReportRun(models.Model):
    """An asynchronous period report or ledger export request."""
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
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                    related_name='report_runs')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_report_type_display()} [{self.export_format.upper()}] - {self.status}'

