"""Permission and workflow rules shared by all API entry points."""
import hashlib
import io
import json
import uuid
from datetime import timedelta
from PIL import Image, UnidentifiedImageError
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import (
    ActionLog, Asset, Attachment, CATEGORIES, Complaint, DeliveryAttempt,
    EscalationEvent, Incident, Location, Notification, NotificationOutbox,
    PriorityDecision, ResponsibilityMapping, WorkOrder,
)


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def role(user):
    return getattr(getattr(user, 'profile', None), 'role', 'reporter')


def ancestors(location):
    result, seen = [], set()
    while location and location.pk not in seen:
        seen.add(location.pk)
        result.append(location.pk)
        location = location.parent
    return result


def has_scope(user, location, category):
    if role(user) == 'administrator':
        return True
    if role(user) == 'reporter':
        return False
    return user.scopes.filter(location_id__in=ancestors(location)).filter(Q(category='') | Q(category=category)).exists()


def visible_complaints(user):
    base = Complaint.objects.select_related('location__parent__parent', 'asset', 'reporter',
                                             'incident__work_order__assignee').prefetch_related('attachments')
    if role(user) == 'reporter':
        return base.filter(reporter=user)
    if role(user) == 'administrator':
        return base
    locations = list(Location.objects.select_related('parent__parent').all())
    query = Q(pk__in=[])
    for scope in user.scopes.all():
        ids = [loc.pk for loc in locations if scope.location_id in ancestors(loc)]
        item = Q(location_id__in=ids)
        if scope.category:
            item &= Q(category=scope.category)
        query |= item
    if role(user) == 'technician':
        query &= Q(incident__work_order__assignee=user)
    # Staff may also submit a report as an occupant; this grants reporter access,
    # not permission to perform technical actions outside their staff scope.
    return base.filter(query | Q(reporter=user))


def person(user):
    return {'id': user.pk, 'name': user.get_full_name() or user.username, 'username': user.username,
            'role': role(user), 'designation': getattr(getattr(user, 'profile', None), 'designation', '')}


def _priority_decision_dict(pd):
    """Serialise a PriorityDecision for the API."""
    return {
        'id': pd.pk,
        'priority': pd.priority,
        'source': pd.source,
        'rule_id': pd.rule_id,
        'policy_version': pd.policy_version,
        'reason': pd.reason,
        'actor': person(pd.actor) if pd.actor else None,
        'override_safety_acknowledged': pd.override_safety_acknowledged,
        'created_at': pd.created_at.isoformat(),
    }


def summary(complaint):
    order = complaint.incident.work_order
    now = timezone.now()
    overdue = order.state not in ['resolved', 'closed'] and (
        order.resolution_due < now or (not order.acknowledged_at and order.acknowledgement_due < now))
    # priority and priority_reason read from PriorityDecision history (properties).
    return {
        'id': str(complaint.pk),
        'reference': complaint.reference,
        'title': complaint.title,
        'description': complaint.description,
        'category': complaint.category,
        'location': {'id': complaint.location_id, 'name': complaint.location.full_name},
        'asset': {'id': complaint.asset_id, 'name': complaint.asset.name, 'code': complaint.asset.code} if complaint.asset else None,
        'priority': order.priority,
        'priority_reason': order.priority_reason,
        'state': order.state,
        'revision': order.revision,
        'work_order_id': order.pk,
        'overdue': overdue,
        'assignee': person(order.assignee) if order.assignee else None,
        'reporter': person(complaint.reporter),
        'created_at': complaint.created_at.isoformat(),
        'acknowledgement_due': order.acknowledgement_due.isoformat(),
        'resolution_due': order.resolution_due.isoformat(),
        'acknowledged_at': order.acknowledged_at.isoformat() if order.acknowledged_at else None,
        'resolved_at': order.resolved_at.isoformat() if order.resolved_at else None,
        'closed_at': order.closed_at.isoformat() if order.closed_at else None,
        'safety_concern': complaint.safety_concern,
        'source': order.source,
        'attachments': [{'id': a.pk, 'name': a.name, 'url': f'/api/attachments/{a.pk}'} for a in complaint.attachments.all()],
    }


# ---------------------------------------------------------------------------
# Sprint A: Priority rules — returns (priority, reason, rule_id)
# ---------------------------------------------------------------------------

PRIORITY_RULES = [
    # (rule_id, check_fn) → (priority, reason)
    # Rules are evaluated in order; first match wins.
    ('safety-v1',
     lambda text, safety, category, hour:
         ('critical', 'Reported safety concern or hazardous keywords. Immediate staff review is required.', 'safety-v1')
         if safety or any(w in text for w in ['electric shock', 'sparking', 'burning smell', 'smoke', 'trapped', 'on fire'])
         else None),
    ('stair-night-v1',
     lambda text, safety, category, hour:
         ('urgent', 'Staircase lighting reported at night; safe access may be affected.', 'stair-night-v1')
         if category == 'lighting' and 'stair' in text and (hour >= 18 or hour < 6)
         else None),
    ('service-disruption-v1',
     lambda text, safety, category, hour:
         ('urgent', 'Reported disruption to an essential service.', 'service-disruption-v1')
         if any(w in text for w in ['overflow', 'no water', 'power outage', 'flooding'])
         else None),
]
POLICY_VERSION = 'prototype-v1'


def decide_priority(title, description, safety, category, now):
    """Return (priority, reason, rule_id). First matching rule wins; falls back to 'normal'."""
    text = f'{title} {description}'.lower()
    hour = timezone.localtime(now).hour
    for rule_id, check in PRIORITY_RULES:
        result = check(text, safety, category, hour)
        if result:
            return result
    return 'normal', 'Routine service request; no reported safety or essential-service disruption.', 'routine-v1'


def find_owner(location, category):
    for loc_id in ancestors(location):
        mapping = ResponsibilityMapping.objects.filter(location_id=loc_id, category=category).select_related('owner').first()
        if mapping and mapping.owner.is_active and has_scope(mapping.owner, location, category):
            return mapping.owner
    return None


def find_responsibility(location, category):
    """Return the full ResponsibilityMapping (owner + backup + escalation_contact) or None."""
    for loc_id in ancestors(location):
        mapping = ResponsibilityMapping.objects.filter(
            location_id=loc_id, category=category
        ).select_related('owner', 'backup', 'escalation_contact').first()
        if mapping and mapping.owner.is_active and has_scope(mapping.owner, location, category):
            return mapping
    return None


def prepare_photo(photo):
    if not photo:
        return None
    if photo.size > 5 * 1024 * 1024:
        raise ApiError('Photos must be smaller than 5 MB.')
    raw = photo.read()
    try:
        image = Image.open(io.BytesIO(raw))
        if image.format not in ['PNG', 'JPEG'] or image.width * image.height > 20_000_000:
            raise ApiError('Use a JPEG or PNG photo up to 20 megapixels.')
        image.load()
        output = io.BytesIO()
        image.convert('RGB').save(output, format='JPEG', quality=90)
        return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ApiError('The photo is not a valid JPEG or PNG image.')


# ---------------------------------------------------------------------------
# Sprint B: Transactional notification outbox
# ---------------------------------------------------------------------------

def _make_event_key(work_order_id, event_type, recipient_id, channel):
    return f'{work_order_id}:{event_type}:{recipient_id}:{channel}'


def queue_notification(work_order, event_type, recipient, channel, payload=None,
                       complaint_ref='', is_critical=False):
    """Write one NotificationOutbox row in the CURRENT transaction.

    Must always be called inside a transaction.atomic() block alongside the
    workflow action that triggers it. If the transaction rolls back, this row
    is never committed.

    For critical alerts, next_retry_at is set to now (immediate).
    For normal events, next_retry_at is also now (immediate first attempt).
    """
    if payload is None:
        payload = {}
    payload.setdefault('complaint_ref', complaint_ref)
    payload.setdefault('event_type', event_type)

    event_key = _make_event_key(work_order.pk, event_type, recipient.pk, channel)
    NotificationOutbox.objects.get_or_create(
        event_key=event_key,
        defaults={
            'event_type': event_type,
            'work_order': work_order,
            'recipient': recipient,
            'channel': channel,
            'payload': payload,
            'status': 'pending',
            'next_retry_at': timezone.now(),
        }
    )


def _queue_event_for_recipients(work_order, event_type, recipients, channels,
                                 payload=None, complaint_ref='', is_critical=False):
    """Queue one outbox row per (recipient, channel) combination."""
    for recipient in recipients:
        for channel in channels:
            # Respect email_notifications preference for non-critical events.
            if channel == 'email' and not is_critical:
                pref = getattr(getattr(recipient, 'profile', None), 'email_notifications', True)
                if not pref:
                    continue
            queue_notification(work_order, event_type, recipient, channel,
                               payload=payload, complaint_ref=complaint_ref,
                               is_critical=is_critical)


# ---------------------------------------------------------------------------
# Core workflow
# ---------------------------------------------------------------------------

def submit_complaint(user, data, key, photo=None):
    if not isinstance(key, str) or not key.strip() or len(key) > 80:
        raise ApiError('A submission key is required to prevent duplicate reports.')
    if not isinstance(data.get('title', ''), str) or not isinstance(data.get('description', ''), str):
        raise ApiError('The title and description must be text.')
    title, description = data.get('title', '').strip(), data.get('description', '').strip()
    category = data.get('category', 'other')
    if not 5 <= len(title) <= 160:
        raise ApiError('Use a title between 5 and 160 characters.')
    if not 10 <= len(description) <= 5000:
        raise ApiError('Describe the issue in 10–5,000 characters.')
    if not isinstance(category, str) or category not in dict(CATEGORIES):
        raise ApiError('Select a valid service category.')
    try:
        location = Location.objects.get(pk=int(data.get('location_id', 0)))
        asset = Asset.objects.get(pk=int(data['asset_id'])) if data.get('asset_id') else None
    except (TypeError, ValueError, Location.DoesNotExist, Asset.DoesNotExist):
        raise ApiError('Select a valid location and equipment reference.')
    if asset and asset.location_id != location.pk:
        raise ApiError('The selected equipment belongs to a different location.')
    safety = data.get('safety_concern') in [True, 'true', '1']
    prepared = prepare_photo(photo)
    payload = {'title': title, 'description': description, 'category': category, 'location': location.pk,
               'asset': asset.pk if asset else None, 'safety': safety,
               'photo': hashlib.sha256(prepared).hexdigest() if prepared else None}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    # Per-user locking serialises concurrent retry requests on PostgreSQL.
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        existing = Complaint.objects.filter(reporter=user, idempotency_key=key).first()
        if existing:
            if existing.payload_hash != digest:
                raise ApiError('This submission key has already been used for another report.', 409)
            return existing, False
        now = timezone.now()
        priority, reason, rule_id = decide_priority(title, description, safety, category, now)
        owner = find_owner(location, category)
        mapping = find_responsibility(location, category)
        incident = Incident.objects.create()
        complaint = Complaint.objects.create(
            reference=f'COP-{now:%y}-{uuid.uuid4().hex[:6].upper()}',
            reporter=user, incident=incident, title=title, description=description,
            location=location, asset=asset, category=category, safety_concern=safety,
            idempotency_key=key, payload_hash=digest,
        )
        hours = {'critical': (.25, 4), 'urgent': (2, 24), 'normal': (8, 72)}[priority]
        order = WorkOrder.objects.create(
            incident=incident,
            assignee=owner,
            source='complaint',
            state='assigned' if owner else 'submitted',
            acknowledgement_due=now + timedelta(hours=hours[0]),
            resolution_due=now + timedelta(hours=hours[1]),
            deadline_policy_version=POLICY_VERSION,
        )
        # Sprint A: create the first (immutable) PriorityDecision row.
        PriorityDecision.objects.create(
            work_order=order,
            priority=priority,
            source='system',
            rule_id=rule_id,
            policy_version=POLICY_VERSION,
            reason=reason,
            actor=None,
        )
        ActionLog.objects.create(work_order=order, actor=user, action='submitted',
                                 new_state='submitted', note='Issue registered.')
        ActionLog.objects.create(work_order=order, actor=user, action='prioritised',
                                 note=f'{priority.title()}: {reason}')
        if owner:
            ActionLog.objects.create(work_order=order, actor=user, action='assigned',
                                     previous_state='submitted', new_state='assigned',
                                     note=f'Routed to {owner.get_full_name()} using the pilot responsibility map.')
            # Sprint B: queue assignment notification for the owner.
            _queue_event_for_recipients(
                order, 'WORK_ORDER_ASSIGNED', [owner], ['inapp', 'email'],
                payload={'title': title, 'reference': complaint.reference},
                complaint_ref=complaint.reference,
                is_critical=(priority == 'critical'),
            )
        # Sprint B: critical alert notification to coordinator/admin as well.
        if priority == 'critical':
            coordinators = list(
                get_user_model().objects.filter(
                    is_active=True, profile__role__in=['coordinator', 'administrator']
                ).exclude(pk=owner.pk if owner else -1)
            )
            if coordinators:
                _queue_event_for_recipients(
                    order, 'CRITICAL_ALERT', coordinators, ['inapp', 'email'],
                    payload={'title': title, 'reference': complaint.reference},
                    complaint_ref=complaint.reference,
                    is_critical=True,
                )
        if prepared:
            attachment = Attachment(complaint=complaint, name='Complaint photo.jpg', content_type='image/jpeg')
            attachment.file.save(f'{uuid.uuid4().hex}.jpg', ContentFile(prepared), save=True)
        return complaint, True


def apply_action(user, complaint, data):
    action = data.get('action')
    note = str(data.get('note', '')).strip()
    revision = data.get('revision')
    if type(revision) is not int or revision < 0:
        raise ApiError('The current task revision is required.')
    if len(note) > 5000:
        raise ApiError('Notes must be shorter than 5,000 characters.')
    with transaction.atomic():
        order = WorkOrder.objects.select_for_update().get(incident=complaint.incident)
        if order.revision != revision:
            raise ApiError('This task changed while you were editing it. Refresh and try again.', 409)
        old_state, current_role, now = order.state, role(user), timezone.now()
        is_reporter = user.pk == complaint.reporter_id
        privileged = current_role in ['coordinator', 'administrator']
        staff_can_act = has_scope(user, complaint.location, complaint.category) and (order.assignee_id == user.pk or privileged)
        if type(data.get('internal', False)) is not bool:
            raise ApiError('The staff-only flag must be true or false.')
        internal = data.get('internal', False)

        # ----------------------------------------------------------------
        # Sprint A: change_priority action — immutable override history
        # ----------------------------------------------------------------
        if action == 'change_priority':
            if current_role not in ['engineer', 'coordinator', 'administrator']:
                raise ApiError('Only engineers or coordinators can change a priority.', 403)
            if not has_scope(user, complaint.location, complaint.category):
                raise ApiError('This work is outside your responsibility area.', 403)
            new_priority = data.get('new_priority', '')
            if new_priority not in ['critical', 'urgent', 'normal']:
                raise ApiError('Select a valid priority: critical, urgent, or normal.')
            if not note:
                raise ApiError('A reason is required for every priority change.')

            current_priority = order.priority
            # Safety-critical downgrade guard.
            if current_priority == 'critical' and new_priority != 'critical':
                if not data.get('override_safety_acknowledged'):
                    raise ApiError(
                        'This complaint has a safety-critical priority. '
                        'Set override_safety_acknowledged=true to confirm you are intentionally lowering it.'
                    )

            override_acknowledged = bool(
                current_priority == 'critical' and new_priority != 'critical' and
                data.get('override_safety_acknowledged')
            )
            source_label = 'coordinator' if current_role in ['coordinator', 'administrator'] else 'engineer'
            # Recompute deadlines from original creation time (elapsed-time policy).
            hours = {'critical': (.25, 4), 'urgent': (2, 24), 'normal': (8, 72)}[new_priority]
            new_ack_due = complaint.created_at + timedelta(hours=hours[0])
            new_res_due = complaint.created_at + timedelta(hours=hours[1])
            old_ack_due, old_res_due = order.acknowledgement_due, order.resolution_due

            PriorityDecision.objects.create(
                work_order=order,
                priority=new_priority,
                source=source_label,
                rule_id='',
                policy_version=POLICY_VERSION,
                reason=note,
                actor=user,
                override_safety_acknowledged=override_acknowledged,
            )
            WorkOrder.objects.filter(pk=order.pk, revision=revision).update(
                acknowledgement_due=new_ack_due,
                resolution_due=new_res_due,
                revision=revision + 1,
            )
            ActionLog.objects.create(
                work_order=order, actor=user, action='change_priority',
                previous_state=old_state, new_state=old_state,
                note=(
                    f'Priority changed from {current_priority} → {new_priority}. '
                    f'Deadlines updated (ack: {old_ack_due.isoformat()} → {new_ack_due.isoformat()}, '
                    f'res: {old_res_due.isoformat()} → {new_res_due.isoformat()}). '
                    f'Reason: {note}'
                ),
                internal=True,
            )
            complaint.incident.refresh_from_db()
            return complaint

        # ----------------------------------------------------------------
        # Existing actions
        # ----------------------------------------------------------------
        if action in ['verify', 'reopen']:
            if not is_reporter:
                raise ApiError('Only the person who reported this issue can verify it.', 403)
            internal = False
            if action == 'verify':
                if old_state != 'resolved':
                    raise ApiError('Only a resolved issue can be verified.')
                order.state, order.closed_at = 'closed', now
                note = note or 'Reporter confirmed that the issue is resolved.'
            else:
                if old_state not in ['resolved', 'closed'] or not note:
                    raise ApiError('Give a reason for reopening a resolved or closed issue.')
                order.state = 'assigned' if order.assignee_id else 'submitted'
                order.acknowledged_at = order.resolved_at = order.closed_at = None
                note = f'Reopened: {note}'
                # Sprint B: notify assignee of reopening.
                if order.assignee:
                    _queue_event_for_recipients(
                        order, 'WORK_ORDER_REOPENED', [order.assignee], ['inapp'],
                        payload={'reference': complaint.reference},
                        complaint_ref=complaint.reference,
                    )
        elif action == 'assign':
            if not (current_role in ['engineer', 'coordinator', 'administrator'] and has_scope(user, complaint.location, complaint.category)):
                raise ApiError('You do not have permission to assign this work.', 403)
            if old_state in ['resolved', 'closed']:
                raise ApiError('Reopen this issue before assigning work.')
            try:
                target = get_user_model().objects.get(pk=int(data.get('assignee_id', 0)), is_active=True)
            except (ValueError, TypeError, get_user_model().DoesNotExist):
                raise ApiError('Select an active staff member.')
            if role(target) not in ['engineer', 'technician', 'coordinator'] or not has_scope(target, complaint.location, complaint.category):
                raise ApiError('The selected staff member is not responsible for this area and category.')
            if not note:
                raise ApiError('Add a reason for the assignment.')
            order.assignee, order.state = target, 'assigned'
            order.acknowledged_at = None
            note = f'Assigned to {target.get_full_name()}: {note}'
            # Sprint B: notify new assignee.
            _queue_event_for_recipients(
                order, 'WORK_ORDER_ASSIGNED', [target], ['inapp', 'email'],
                payload={'reference': complaint.reference, 'title': complaint.title},
                complaint_ref=complaint.reference,
            )
        else:
            if not staff_can_act:
                raise ApiError('This work is not assigned to you or is outside your responsibility.', 403)
            transitions = {
                'acknowledge': (['assigned'], 'acknowledged'),
                'start': (['acknowledged', 'waiting'], 'in_progress'),
                'wait': (['acknowledged', 'in_progress'], 'waiting'),
                'resolve': (['in_progress', 'waiting'], 'resolved'),
            }
            if action == 'note':
                if not note or old_state == 'closed':
                    raise ApiError('Add a note to an open task.')
            elif action in transitions:
                permitted, next_state = transitions[action]
                if old_state not in permitted:
                    raise ApiError('This action is not available at the current stage.')
                if action in ['resolve', 'wait'] and not note:
                    raise ApiError('Describe the repair or reason for waiting.')
                order.state = next_state
                if action == 'acknowledge':
                    order.acknowledged_at = now
                if action == 'resolve':
                    order.resolved_at = now
                    # Sprint B: notify reporter that resolution is awaiting verification.
                    reporter_user = complaint.reporter
                    _queue_event_for_recipients(
                        order, 'RESOLUTION_REQUESTED', [reporter_user], ['inapp', 'email'],
                        payload={'reference': complaint.reference, 'title': complaint.title},
                        complaint_ref=complaint.reference,
                    )
            else:
                raise ApiError('Unknown task action.')
        # The compare-and-swap also protects stale writes on the local SQLite prototype.
        changed = WorkOrder.objects.filter(pk=order.pk, revision=revision).update(
            assignee=order.assignee, state=order.state, acknowledged_at=order.acknowledged_at,
            resolved_at=order.resolved_at, closed_at=order.closed_at, revision=revision + 1)
        if not changed:
            raise ApiError('The task has changed. Refresh and try again.', 409)
        ActionLog.objects.create(work_order=order, actor=user, action=action, previous_state=old_state,
                                 new_state=order.state, note=note, internal=internal)
    complaint.incident.refresh_from_db()
    return complaint


def close_unverified(actor, now=None):
    """Explicitly invoked local policy: close after 72h without verification.

    Later milestones will schedule this operation through a reliable worker.
    """
    if role(actor) not in ['coordinator', 'administrator'] or not actor.is_active:
        raise ApiError('An active coordinator or administrator must run policy closure.', 403)
    now = now or timezone.now()
    cutoff = now - timedelta(hours=72)
    count = 0
    for complaint in visible_complaints(actor).filter(incident__work_order__state='resolved',
                                                     incident__work_order__resolved_at__lte=cutoff):
        with transaction.atomic():
            order = WorkOrder.objects.select_for_update().get(incident=complaint.incident)
            if order.state != 'resolved' or not order.resolved_at or order.resolved_at > cutoff:
                continue
            order.state, order.closed_at, order.revision = 'closed', now, order.revision + 1
            order.save(update_fields=['state', 'closed_at', 'revision'])
            ActionLog.objects.create(work_order=order, actor=actor, action='policy_close', previous_state='resolved',
                new_state='closed', note='Closed under the provisional 72-hour no-response policy. Reporter can reopen if the issue persists.')
            count += 1
    return count
