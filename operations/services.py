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
        'incident_id': complaint.incident_id,
        'canonical_id': complaint.incident.canonical_id,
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

    # Different revisions/escalation levels are distinct events. Retries of
    # the same action retain the same key.
    event_id = str(payload.get('event_id', f'revision:{work_order.revision}'))
    event_suffix = hashlib.sha256(event_id.encode()).hexdigest()[:16]
    event_key = _make_event_key(work_order.pk, event_type, recipient.pk, channel) + ':' + event_suffix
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
                payload={'title': title, 'reference': complaint.reference, 'event_id': 'submitted'},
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
                    payload={'title': title, 'reference': complaint.reference, 'event_id': 'submitted'},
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
        if action in ['acknowledge', 'start', 'wait', 'note', 'assign'] and not internal and complaint.reporter_id != user.pk:
            _queue_event_for_recipients(
                order, 'WORK_ORDER_UPDATED', [complaint.reporter], ['inapp'],
                payload={'title': complaint.title}, complaint_ref=complaint.reference,
            )
        if action == 'verify' and order.assignee_id and order.assignee_id != user.pk:
            _queue_event_for_recipients(
                order, 'REPAIR_VERIFIED', [order.assignee], ['inapp'],
                complaint_ref=complaint.reference,
            )
        if action == 'note' and internal and order.assignee_id and order.assignee_id != user.pk:
            _queue_event_for_recipients(
                order, 'STAFF_NOTE_ADDED', [order.assignee], ['inapp'],
                complaint_ref=complaint.reference,
            )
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


# ---------------------------------------------------------------------------
# M4 Sprint A: Asset service history
# ---------------------------------------------------------------------------

def asset_history(asset_id, user):
    """Return work orders associated with an asset, for the history API.

    Includes:
    - Work orders where WorkOrder.asset_id == asset_id  (maintenance WOs)
    - Work orders reachable via Complaint.asset_id == asset_id (complaint WOs)
    Both sets are unioned and deduplicated by work-order PK.
    """
    from django.db.models import Q
    if role(user) == 'reporter':
        raise ApiError('Asset history is accessible to staff only.', 403)
    try:
        asset = Asset.objects.get(pk=asset_id)
    except Asset.DoesNotExist:
        raise ApiError('Asset not found.', 404)

    # WOs directly linked (maintenance/staff_report source)
    direct_ids = set(
        WorkOrder.objects.filter(asset_id=asset_id).values_list('pk', flat=True)
    )
    # WOs from complaints that referenced this asset
    complaint_ids = set(
        WorkOrder.objects.filter(
            incident__complaints__asset_id=asset_id
        ).values_list('pk', flat=True)
    )
    all_ids = direct_ids | complaint_ids

    orders = (
        WorkOrder.objects
        .filter(pk__in=all_ids)
        .select_related('assignee', 'incident', 'maintenance_occurrence__schedule')
        .prefetch_related('priority_decisions', 'actions', 'incident__complaints')
        .order_by('-resolved_at', '-id')
    )

    history = []
    for order in orders:
        last_pd = order.priority_decisions.order_by('created_at').last()
        resolve_log = order.actions.filter(action='resolve').last()
        # Pick a complaint reference if this WO originated from a complaint.
        ref_complaint = order.incident.complaints.first()
        history.append({
            'work_order_id': order.pk,
            'reference': ref_complaint.reference if ref_complaint else f'MNT-{order.pk}',
            'source': order.get_source_display(),
            'source_key': order.source,
            'priority': last_pd.priority if last_pd else 'normal',
            'state': order.state,
            'assignee': person(order.assignee) if order.assignee else None,
            'root_cause': order.root_cause,
            'resolution_notes': resolve_log.note if resolve_log else '',
            'resolved_at': order.resolved_at.isoformat() if order.resolved_at else None,
            'created_at': order.incident.created_at.isoformat(),
        })

    # Sprint E: recurrence flag
    recurrence_flag, recent_count = _recurrence_flag(asset_id)

    return {
        'asset': {
            'id': asset.pk, 'name': asset.name, 'code': asset.code,
            'category': asset.category, 'manufacturer': asset.manufacturer,
            'model_number': asset.model_number,
            'installed_at': asset.installed_at.isoformat() if asset.installed_at else None,
            'is_active': asset.is_active,
        },
        'history': history,
        'total': len(history),
        'open': sum(1 for h in history if h['state'] not in ('closed', 'resolved', 'merged')),
        'recurrence_flag': recurrence_flag,
        'recent_incident_count': recent_count,
        'recurrence_window_days': 90,
    }


# ---------------------------------------------------------------------------
# M4 Sprint E: Recurrence detection
# ---------------------------------------------------------------------------

def _recurrence_flag(asset_id, window_days=90, threshold=3):
    """Return (flag: bool, count: int) for asset-level fault recurrence.

    Counts only canonical incidents (canonical IS NULL) that have been
    resolved or closed in the last window_days. Merged incidents are excluded
    so that 10 complaints about one fault count as 1 incident, not 10.
    """
    from django.utils import timezone as tz
    from datetime import timedelta
    cutoff = tz.now() - timedelta(days=window_days)
    count = (
        WorkOrder.objects
        .filter(
            asset_id=asset_id,
            state__in=['resolved', 'closed'],
            resolved_at__gte=cutoff,
            incident__canonical__isnull=True,   # exclude merged incidents
        )
        .values('incident_id')
        .distinct()
        .count()
    )
    return count >= threshold, count


# ---------------------------------------------------------------------------
# M4 Sprint B: Maintenance schedule management
# ---------------------------------------------------------------------------

def create_maintenance_schedule(user, data):
    """Validate and create a MaintenanceSchedule. Returns the new schedule."""
    from .models import MaintenanceSchedule
    from datetime import date as date_type
    import datetime

    if role(user) not in ['coordinator', 'administrator']:
        raise ApiError('Only coordinators and administrators can create maintenance schedules.', 403)

    asset_id = data.get('asset_id')
    location_id = data.get('location_id')
    if bool(asset_id) == bool(location_id):
        raise ApiError('Provide exactly one of asset_id or location_id.')

    asset = location = None
    if asset_id:
        try:
            asset = Asset.objects.get(pk=asset_id)
        except Asset.DoesNotExist:
            raise ApiError('Asset not found.')
    if location_id:
        try:
            location = Location.objects.get(pk=location_id)
        except Location.DoesNotExist:
            raise ApiError('Location not found.')

    title = str(data.get('title', '')).strip()
    if not title:
        raise ApiError('A title is required.')

    try:
        interval = int(data.get('interval_days', 0))
        assert interval > 0
    except (TypeError, ValueError, AssertionError):
        raise ApiError('interval_days must be a positive integer.')

    try:
        start = datetime.date.fromisoformat(str(data.get('start_date', '')))
    except ValueError:
        raise ApiError('start_date must be a valid ISO date (YYYY-MM-DD).')

    category = data.get('category', '')
    if category not in dict(CATEGORIES):
        raise ApiError(f'Unknown category. Choose from: {", ".join(dict(CATEGORIES))}.')

    template = data.get('checklist_template', [])
    if not isinstance(template, list):
        raise ApiError('checklist_template must be a JSON array.')

    policy = data.get('generation_policy', 'catch_up')
    if policy not in ('catch_up', 'skip_missed'):
        raise ApiError('generation_policy must be "catch_up" or "skip_missed".')

    try:
        owner = get_user_model().objects.get(pk=int(data.get('owner_id', 0)), is_active=True)
    except (TypeError, ValueError, get_user_model().DoesNotExist):
        raise ApiError('Select an active staff member as owner.')

    schedule = MaintenanceSchedule.objects.create(
        asset=asset,
        location=location,
        category=category,
        title=title,
        description=str(data.get('description', '')).strip(),
        interval_days=interval,
        checklist_template=template,
        owner=owner,
        start_date=start,
        next_due_date=start,
        generation_policy=policy,
        created_by=user,
    )
    return schedule


def _schedule_dict(schedule):
    return {
        'id': schedule.pk,
        'title': schedule.title,
        'description': schedule.description,
        'category': schedule.category,
        'interval_days': schedule.interval_days,
        'asset_id': schedule.asset_id,
        'location_id': schedule.location_id,
        'owner': person(schedule.owner),
        'start_date': schedule.start_date.isoformat(),
        'next_due_date': schedule.next_due_date.isoformat(),
        'generation_policy': schedule.generation_policy,
        'version': schedule.version,
        'active': schedule.active,
        'checklist_template': schedule.checklist_template,
        'created_at': schedule.created_at.isoformat(),
    }


def _occurrence_dict(occ):
    return {
        'id': occ.pk,
        'schedule_id': occ.schedule_id,
        'schedule_title': occ.schedule.title,
        'due_date': occ.due_date.isoformat(),
        'status': occ.status,
        'work_order_id': occ.work_order_id,
        'schedule_version': occ.schedule_version,
        'completed_at': occ.completed_at.isoformat() if occ.completed_at else None,
        'completed_by': person(occ.completed_by) if occ.completed_by else None,
        'skipped_at': occ.skipped_at.isoformat() if occ.skipped_at else None,
        'skip_reason': occ.skip_reason,
        'has_checklist': hasattr(occ, 'checklist_result'),
    }


# ---------------------------------------------------------------------------
# M4 Sprint C: Checklist submission and findings
# ---------------------------------------------------------------------------

def submit_checklist(user, occurrence_id, data):
    """Submit a completed inspection checklist for an occurrence."""
    from .models import MaintenanceOccurrence, ChecklistResult
    if role(user) not in ['technician', 'engineer', 'coordinator', 'administrator']:
        raise ApiError('Only staff can submit inspection checklists.', 403)

    try:
        occurrence = MaintenanceOccurrence.objects.select_related('schedule').get(pk=occurrence_id)
    except MaintenanceOccurrence.DoesNotExist:
        raise ApiError('Occurrence not found.', 404)

    if occurrence.status == 'skipped':
        raise ApiError('This occurrence has been skipped and cannot be completed.')

    if hasattr(occurrence, 'checklist_result'):
        raise ApiError('A checklist has already been submitted for this occurrence.', 409)

    items = data.get('items', [])
    if not isinstance(items, list):
        raise ApiError('items must be a JSON array.')

    # Validate all required items are checked.
    snapshot = occurrence.schedule.checklist_template
    submitted_map = {str(i.get('id')): i for i in items}
    for tmpl_item in snapshot:
        if tmpl_item.get('required'):
            submitted = submitted_map.get(str(tmpl_item['id']))
            if not submitted or not submitted.get('checked'):
                raise ApiError(
                    f'Required item "{tmpl_item["label"]}" must be checked before submitting.'
                )

    findings_text = str(data.get('findings', '')).strip()
    has_findings = bool(findings_text)

    with transaction.atomic():
        result = ChecklistResult.objects.create(
            occurrence=occurrence,
            checklist_snapshot=snapshot,
            items=items,
            completed_by=user,
            findings=findings_text,
            has_findings=has_findings,
        )
        occurrence.status = 'completed'
        occurrence.completed_at = timezone.now()
        occurrence.completed_by = user
        occurrence.save(update_fields=['status', 'completed_at', 'completed_by'])
        if occurrence.work_order_id:
            WorkOrder.objects.filter(pk=occurrence.work_order_id).update(
                state='closed', closed_at=timezone.now()
            )

    return result


def create_maintenance_finding(user, checklist_result_id, data):
    """Create a MaintenanceFinding and optionally a repair WorkOrder."""
    from .models import ChecklistResult, MaintenanceFinding

    if role(user) not in ['technician', 'engineer', 'coordinator', 'administrator']:
        raise ApiError('Only staff can record maintenance findings.', 403)

    try:
        result = ChecklistResult.objects.select_related(
            'occurrence__schedule'
        ).get(pk=checklist_result_id)
    except ChecklistResult.DoesNotExist:
        raise ApiError('Checklist result not found.', 404)

    description = str(data.get('description', '')).strip()
    if not description:
        raise ApiError('A finding description is required.')

    severity = data.get('severity', '')
    valid_severities = ['low', 'medium', 'high', 'critical']
    if severity not in valid_severities:
        raise ApiError(f'severity must be one of: {", ".join(valid_severities)}.')

    asset_id = data.get('asset_id')
    asset = None
    if asset_id:
        try:
            asset = Asset.objects.get(pk=asset_id)
        except Asset.DoesNotExist:
            raise ApiError('Asset not found.')

    with transaction.atomic():
        finding = MaintenanceFinding.objects.create(
            checklist_result=result,
            description=description,
            severity=severity,
            asset=asset,
        )
        # Optionally spawn a repair work order directly (source='maintenance').
        if data.get('create_repair', False):
            priority_map = {'critical': 'critical', 'high': 'urgent',
                            'medium': 'normal', 'low': 'normal'}
            repair_priority = priority_map[severity]
            hours = {'critical': (.25, 4), 'urgent': (2, 24), 'normal': (8, 72)}[repair_priority]
            now = timezone.now()
            repair_incident = Incident.objects.create()
            owner = find_owner(
                result.occurrence.schedule.location or (asset.location if asset else None),
                result.occurrence.schedule.category,
            )
            repair_wo = WorkOrder.objects.create(
                incident=repair_incident,
                source='maintenance',
                source_ref=f'finding:{finding.pk}',
                asset=asset,
                state='assigned' if owner else 'submitted',
                assignee=owner,
                acknowledgement_due=now + timedelta(hours=hours[0]),
                resolution_due=now + timedelta(hours=hours[1]),
                deadline_policy_version=POLICY_VERSION,
            )
            PriorityDecision.objects.create(
                work_order=repair_wo,
                priority=repair_priority,
                source='system',
                rule_id='maintenance_finding_severity',
                policy_version=POLICY_VERSION,
                reason=f'Severity {severity} maintenance finding: {description[:200]}',
                actor=None,
            )
            ActionLog.objects.create(
                work_order=repair_wo, actor=user, action='submitted',
                new_state=repair_wo.state,
                note=f'Repair work order generated from maintenance finding (occurrence {result.occurrence_id}).',
            )
            finding.repair_work_order = repair_wo
            finding.save(update_fields=['repair_work_order'])
            if owner:
                _queue_event_for_recipients(
                    repair_wo, 'WORK_ORDER_ASSIGNED', [owner], ['inapp', 'email'],
                    payload={'title': description[:120], 'reference': f'MNT-{repair_wo.pk}'},
                    complaint_ref='',
                    is_critical=(repair_priority == 'critical'),
                )

    return finding


# ---------------------------------------------------------------------------
# M4 Sprint D: Shared incident linking
# ---------------------------------------------------------------------------

def _resolve_canonical(incident):
    """Walk the canonical chain and return the root canonical incident."""
    seen, node = set(), incident
    while node.canonical_id and node.canonical_id not in seen:
        seen.add(node.pk)
        node = node.canonical
    return node


def link_incidents(actor, canonical_incident_id, merge_incident_id, reason):
    """Merge merge_incident into canonical_incident atomically.

    - The merged work order is set to state='merged' and merged_into is set.
    - Incident.canonical is set on the merged incident.
    - Deadlines are reconciled to the stricter (earlier) of the two.
    - Priority is reconciled to the stricter (higher) of the two.
    - An IncidentLink audit row is created.
    - Reporters of the merged incident are notified via the outbox.
    """
    from .models import IncidentLink
    from django.db.models import Q as DQ

    if role(actor) not in ['coordinator', 'administrator']:
        raise ApiError('Only coordinators and administrators can link incidents.', 403)

    if canonical_incident_id == merge_incident_id:
        raise ApiError('Cannot link an incident to itself.')

    PRIORITY_ORDER = ['normal', 'urgent', 'critical']

    with transaction.atomic():
        try:
            canonical_inc = Incident.objects.select_for_update().get(pk=canonical_incident_id)
            merge_inc = Incident.objects.select_for_update().get(pk=merge_incident_id)
        except Incident.DoesNotExist:
            raise ApiError('One or both incidents not found.', 404)

        # Already merged?
        if merge_inc.canonical_id is not None:
            raise ApiError('The incident to be merged is already linked to another incident.')

        # Canonical must not itself be merged.
        if canonical_inc.canonical_id is not None:
            raise ApiError('Use the root canonical incident as the merge target.')

        # Circular link prevention: walk the canonical chain of canonical_inc.
        node = canonical_inc
        seen = {merge_incident_id}
        while node is not None:
            if node.pk in seen:
                raise ApiError('Linking these incidents would create a circular reference.')
            seen.add(node.pk)
            node = node.canonical if node.canonical_id else None

        # Fetch work orders.
        try:
            can_wo = WorkOrder.objects.select_for_update().get(incident=canonical_inc)
            mrg_wo = WorkOrder.objects.select_for_update().get(incident=merge_inc)
        except WorkOrder.DoesNotExist:
            raise ApiError('Both incidents must have an associated work order.')

        if mrg_wo.state in ('closed', 'merged'):
            raise ApiError('The incident to be merged is already closed or merged.')

        # Deadline reconciliation.
        new_ack = min(can_wo.acknowledgement_due, mrg_wo.acknowledgement_due)
        new_res = min(can_wo.resolution_due, mrg_wo.resolution_due)

        # Priority reconciliation (stricter wins).
        can_priority = can_wo.priority
        mrg_priority = mrg_wo.priority
        priority_before = can_priority
        if PRIORITY_ORDER.index(mrg_priority) > PRIORITY_ORDER.index(can_priority):
            new_priority = mrg_priority
            PriorityDecision.objects.create(
                work_order=can_wo,
                priority=new_priority,
                source='coordinator',
                rule_id='incident_merge_reconciliation',
                policy_version=POLICY_VERSION,
                reason=(
                    f'Priority elevated from {can_priority} to {mrg_priority} when '
                    f'incident #{merge_inc.pk} was merged. Reason: {reason}'
                ),
                actor=actor,
            )
        else:
            new_priority = can_priority

        # Create audit record.
        IncidentLink.objects.create(
            canonical=canonical_inc,
            merged=merge_inc,
            linked_by=actor,
            reason=reason,
            ack_deadline_before=can_wo.acknowledgement_due,
            ack_deadline_after=new_ack,
            res_deadline_before=can_wo.resolution_due,
            res_deadline_after=new_res,
            priority_before=priority_before,
            priority_after=new_priority,
        )

        # Update canonical work order deadlines.
        WorkOrder.objects.filter(pk=can_wo.pk).update(
            acknowledgement_due=new_ack,
            resolution_due=new_res,
            revision=can_wo.revision + 1,
        )
        ActionLog.objects.create(
            work_order=can_wo, actor=actor, action='incident_merged',
            previous_state=can_wo.state, new_state=can_wo.state,
            note=(
                f'Incident #{merge_inc.pk} merged into this incident. '
                f'Deadlines reconciled (ack → {new_ack.isoformat()}, '
                f'res → {new_res.isoformat()}). Reason: {reason}'
            ),
            internal=True,
        )

        # Mark merged work order.
        WorkOrder.objects.filter(pk=mrg_wo.pk).update(
            state='merged',
            merged_into=can_wo,
            revision=mrg_wo.revision + 1,
        )
        ActionLog.objects.create(
            work_order=mrg_wo, actor=actor, action='merged',
            previous_state=mrg_wo.state, new_state='merged',
            note=f'Merged into incident #{canonical_inc.pk} (WO #{can_wo.pk}). Reason: {reason}',
            internal=True,
        )

        # Mark merged incident as canonical.
        merge_inc.canonical = canonical_inc
        merge_inc.save(update_fields=['canonical'])

        # Notify reporters of the merged incident.
        canonical_complaint = canonical_inc.complaints.first()
        canonical_ref = canonical_complaint.reference if canonical_complaint else f'INC-{canonical_inc.pk}'
        for complaint in merge_inc.complaints.select_related('reporter').all():
            _queue_event_for_recipients(
                can_wo, 'INCIDENT_MERGED', [complaint.reporter], ['inapp'],
                payload={
                    'reference': complaint.reference,
                    'canonical_ref': canonical_ref,
                    'title': complaint.title,
                },
                complaint_ref=complaint.reference,
                is_critical=False,
            )

    return {
        'canonical_incident_id': canonical_inc.pk,
        'merged_incident_id': merge_inc.pk,
        'canonical_work_order_id': can_wo.pk,
        'new_ack_deadline': new_ack.isoformat(),
        'new_res_deadline': new_res.isoformat(),
        'priority_before': priority_before,
        'priority_after': new_priority,
    }
