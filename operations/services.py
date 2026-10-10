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
from .models import (ActionLog, Asset, Attachment, CATEGORIES, Complaint, Incident, Location,
                     ResponsibilityMapping, WorkOrder)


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


def summary(complaint):
    order = complaint.incident.work_order
    now = timezone.now()
    overdue = order.state not in ['resolved', 'closed'] and (
        order.resolution_due < now or (not order.acknowledged_at and order.acknowledgement_due < now))
    return {'id': str(complaint.pk), 'reference': complaint.reference, 'title': complaint.title,
            'description': complaint.description, 'category': complaint.category,
            'location': {'id': complaint.location_id, 'name': complaint.location.full_name},
            'asset': {'id': complaint.asset_id, 'name': complaint.asset.name, 'code': complaint.asset.code} if complaint.asset else None,
            'priority': order.priority, 'priority_reason': order.priority_reason, 'state': order.state,
            'revision': order.revision, 'work_order_id': order.pk, 'overdue': overdue,
            'assignee': person(order.assignee) if order.assignee else None,
            'reporter': person(complaint.reporter), 'created_at': complaint.created_at.isoformat(),
            'acknowledgement_due': order.acknowledgement_due.isoformat(), 'resolution_due': order.resolution_due.isoformat(),
            'acknowledged_at': order.acknowledged_at.isoformat() if order.acknowledged_at else None,
            'resolved_at': order.resolved_at.isoformat() if order.resolved_at else None,
            'closed_at': order.closed_at.isoformat() if order.closed_at else None,
            'safety_concern': complaint.safety_concern,
            'attachments': [{'id': a.pk, 'name': a.name, 'url': f'/api/attachments/{a.pk}'} for a in complaint.attachments.all()]}


def decide_priority(title, description, safety, category, now):
    text = f'{title} {description}'.lower()
    if safety or any(word in text for word in ['electric shock', 'sparking', 'burning smell', 'smoke', 'trapped', 'on fire']):
        return 'critical', 'Reported safety concern. Immediate staff review is required.'
    hour = timezone.localtime(now).hour
    if category == 'lighting' and 'stair' in text and (hour >= 18 or hour < 6):
        return 'urgent', 'Staircase lighting reported at night; safe access may be affected.'
    if any(word in text for word in ['overflow', 'no water', 'power outage', 'flooding']):
        return 'urgent', 'Reported disruption to an essential service.'
    return 'normal', 'Routine service request; no reported safety or essential-service disruption.'


def find_owner(location, category):
    for loc_id in ancestors(location):
        mapping = ResponsibilityMapping.objects.filter(location_id=loc_id, category=category).select_related('owner').first()
        if mapping and mapping.owner.is_active and has_scope(mapping.owner, location, category):
            return mapping.owner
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
        priority, reason = decide_priority(title, description, safety, category, now)
        owner = find_owner(location, category)
        incident = Incident.objects.create()
        complaint = Complaint.objects.create(reference=f'COP-{now:%y}-{uuid.uuid4().hex[:6].upper()}',
            reporter=user, incident=incident, title=title, description=description, location=location, asset=asset,
            category=category, safety_concern=safety, idempotency_key=key, payload_hash=digest)
        hours = {'critical': (.25, 4), 'urgent': (2, 24), 'normal': (8, 72)}[priority]
        order = WorkOrder.objects.create(incident=incident, assignee=owner, priority=priority, priority_reason=reason,
            state='assigned' if owner else 'submitted', acknowledgement_due=now + timedelta(hours=hours[0]),
            resolution_due=now + timedelta(hours=hours[1]))
        ActionLog.objects.create(work_order=order, actor=user, action='submitted', new_state='submitted', note='Issue registered.')
        ActionLog.objects.create(work_order=order, actor=user, action='prioritised', note=f'{priority.title()}: {reason}')
        if owner:
            ActionLog.objects.create(work_order=order, actor=user, action='assigned', previous_state='submitted',
                                     new_state='assigned', note=f'Routed to {owner.get_full_name()} using the pilot responsibility map.')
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
        else:
            if not staff_can_act:
                raise ApiError('This work is not assigned to you or is outside your responsibility.', 403)
            transitions = {'acknowledge': (['assigned'], 'acknowledged'),
                           'start': (['acknowledged', 'waiting'], 'in_progress'),
                           'wait': (['acknowledged', 'in_progress'], 'waiting'),
                           'resolve': (['in_progress', 'waiting'], 'resolved')}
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
                if action == 'acknowledge': order.acknowledged_at = now
                if action == 'resolve': order.resolved_at = now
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
