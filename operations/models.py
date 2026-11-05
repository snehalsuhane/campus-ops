import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone

CATEGORIES = [('lighting', 'Lighting'), ('electrical', 'Electrical'), ('hvac', 'Air conditioning'),
              ('plumbing', 'Water & plumbing'), ('safety', 'Fire & safety'), ('other', 'Other')]
PRIORITIES = [('critical', 'Critical'), ('urgent', 'Urgent'), ('normal', 'Normal')]
STATES = [('submitted', 'Needs assignment'), ('assigned', 'Assigned'), ('acknowledged', 'Acknowledged'),
          ('in_progress', 'In progress'), ('waiting', 'Waiting for parts'), ('resolved', 'Awaiting verification'),
          ('closed', 'Closed')]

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


class Complaint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='complaints')
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name='complaints')
    title = models.CharField(max_length=160)
    description = models.TextField()
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.PROTECT)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    safety_concern = models.BooleanField(default=False)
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

    class Meta:
        indexes = [
            models.Index(fields=['assignee', 'state']),
            models.Index(fields=['state', 'resolution_due']),
            models.Index(fields=['state', 'acknowledgement_due']),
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
    # Key format: "{work_order_id}:{event_type}:{recipient_id}:{channel}"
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

