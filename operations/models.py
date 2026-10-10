import uuid
from django.conf import settings
from django.db import models

CATEGORIES = [('lighting', 'Lighting'), ('electrical', 'Electrical'), ('hvac', 'Air conditioning'),
              ('plumbing', 'Water & plumbing'), ('safety', 'Fire & safety'), ('other', 'Other')]
PRIORITIES = [('critical', 'Critical'), ('urgent', 'Urgent'), ('normal', 'Normal')]
STATES = [('submitted', 'Needs assignment'), ('assigned', 'Assigned'), ('acknowledged', 'Acknowledged'),
          ('in_progress', 'In progress'), ('waiting', 'Waiting for parts'), ('resolved', 'Awaiting verification'),
          ('closed', 'Closed')]


class Profile(models.Model):
    ROLES = [('reporter', 'Reporter'), ('technician', 'Technician'), ('engineer', 'Engineer'),
             ('coordinator', 'Coordinator'), ('administrator', 'Administrator')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLES)
    designation = models.CharField(max_length=100, blank=True)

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
    priority = models.CharField(max_length=20, choices=PRIORITIES, default='normal')
    priority_reason = models.CharField(max_length=300)
    rule_version = models.CharField(max_length=20, default='prototype-v1')
    state = models.CharField(max_length=20, choices=STATES, default='submitted')
    revision = models.PositiveIntegerField(default=0)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_due = models.DateTimeField()
    resolution_due = models.DateTimeField()
    class Meta:
        indexes = [models.Index(fields=['assignee', 'state']), models.Index(fields=['state', 'resolution_due'])]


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

