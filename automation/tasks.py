"""Sprint B/C/D: Outbox processor and overdue sweep.
M4: Maintenance occurrence generation.

These functions are designed to be called:
  - By Celery tasks (when Celery is configured).
  - By management commands (for local dev without a broker).
  - Directly in tests.

No Celery import at module level so the app runs without a broker installed.

Celery wiring (add to settings.py when Celery is introduced):
    CELERY_BEAT_SCHEDULE = {
        'process-outbox': {
            'task': 'automation.tasks.process_outbox',
            'schedule': 60,   # every 60 seconds
        },
        'sweep-overdue': {
            'task': 'automation.tasks.sweep_overdue',
            'schedule': 300,  # every 5 minutes
        },
        'generate-maintenance': {
            'task': 'automation.tasks.generate_maintenance_occurrences',
            'schedule': 3600,  # every hour
        },
        'generate-scheduled-reports': {
            'task': 'automation.tasks.generate_scheduled_reports',
            'schedule': 86400,  # daily check
        },
    }
"""
import logging
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from operations.models import (
    ActionLog, DeliveryAttempt, EscalationEvent,
    Notification, NotificationOutbox, ResponsibilityMapping, WorkOrder,
)
from operations.services import _make_event_key, _queue_event_for_recipients

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Retry policy (Sprint C)
# ---------------------------------------------------------------------------
MAX_ATTEMPTS_NORMAL = 5
MAX_ATTEMPTS_CRITICAL = 10
RETRY_BACKOFF = [60, 300, 900, 3600, 7200]   # seconds between retries


def _next_retry_delay(attempts: int) -> int:
    return RETRY_BACKOFF[min(attempts, len(RETRY_BACKOFF) - 1)]


# ---------------------------------------------------------------------------
# Sprint B/C: Outbox processor
# ---------------------------------------------------------------------------

def process_outbox(batch_size: int = 50, channels=None) -> dict:
    """Process pending outbox rows and attempt delivery.

    Returns a dict with counts: {'processed': N, 'sent': N, 'failed': N}.

    Safe to call concurrently: select_for_update(skip_locked=True) ensures
    each row is processed by at most one worker at a time.

    A failed email NEVER raises an exception that would roll back a workflow
    action — the outbox row is updated in its own transaction.
    """
    from .email_adapter import EmailDeliveryError, send_notification_email

    now = timezone.now()
    counts = {'processed': 0, 'sent': 0, 'failed': 0}

    pending = NotificationOutbox.objects.filter(
        status__in=['pending', 'failed'], next_retry_at__lte=now,
    )
    if channels is not None:
        pending = pending.filter(channel__in=channels)
    pending_ids = list(pending.order_by('pk').values_list('id', flat=True)[:batch_size])

    for item_id in pending_ids:
        counts['processed'] += 1
        try:
            with transaction.atomic():
                # Lock this row; skip if another worker got it.
                item = (
                    NotificationOutbox.objects
                    .select_for_update(skip_locked=True)
                    .filter(pk=item_id, status__in=['pending', 'failed'])
                    .first()
                )
                if item is None:
                    continue  # Another worker claimed it.

                item.status = 'processing'
                item.save(update_fields=['status'])

                if item.channel == 'inapp':
                    _deliver_inapp(item)
                    item.status = 'sent'
                    item.save(update_fields=['status', 'attempts'])
                    DeliveryAttempt.objects.create(outbox_item=item, outcome='success')
                    counts['sent'] += 1

                elif item.channel == 'email':
                    recipient = item.recipient
                    email = recipient.email
                    if not email:
                        # No email configured — mark sent (nothing to deliver).
                        item.status = 'sent'
                        item.save(update_fields=['status'])
                        DeliveryAttempt.objects.create(outbox_item=item, outcome='success',
                                                       error='No email address configured for user.')
                        counts['sent'] += 1
                    else:
                        try:
                            send_notification_email(email, item.event_type, item.payload)
                            item.status = 'sent'
                            item.attempts += 1
                            item.save(update_fields=['status', 'attempts'])
                            DeliveryAttempt.objects.create(outbox_item=item, outcome='success')
                            counts['sent'] += 1
                        except EmailDeliveryError as exc:
                            _handle_delivery_failure(item, str(exc), now)
                            DeliveryAttempt.objects.create(outbox_item=item, outcome='fail', error=str(exc))
                            counts['failed'] += 1

        except Exception as exc:
            logger.exception('Outbox processor error on item %s: %s', item_id, exc)
            counts['failed'] += 1

    return counts


def _deliver_inapp(item: NotificationOutbox) -> None:
    """Write a Notification row for in-app delivery."""
    payload = item.payload or {}
    message = _build_inapp_message(item.event_type, payload)
    Notification.objects.get_or_create(
        source_outbox=item,
        defaults={
            'recipient': item.recipient,
            'event_type': item.event_type,
            'complaint_ref': payload.get('complaint_ref', ''),
            'work_order': item.work_order,
            'message': message,
            'read': False,
        },
    )


def _build_inapp_message(event_type: str, payload: dict) -> str:
    ref = payload.get('complaint_ref', '')
    title = payload.get('title', '')
    messages = {
        'WORK_ORDER_ASSIGNED': f'You have been assigned complaint {ref}: {title}',
        'WORK_ORDER_REOPENED': f'Complaint {ref} has been reopened by the reporter.',
        'RESOLUTION_REQUESTED': f'Please verify that complaint {ref} is resolved.',
        'WORK_ORDER_UPDATED': f'Complaint {ref} has a new service update: {title}',
        'REPAIR_VERIFIED': f'The reporter confirmed the repair for complaint {ref}.',
        'STAFF_NOTE_ADDED': f'A staff update was added to complaint {ref}.',
        'CRITICAL_ALERT': f'CRITICAL complaint registered: {ref} — {title}',
        'ACK_ESCALATION': f'Escalation: complaint {ref} has not been acknowledged. Immediate action required.',
        'RESOLUTION_ESCALATION': f'Escalation: complaint {ref} is overdue for resolution.',
    }
    return messages.get(event_type, f'CampusOps update on {ref}.')


def _handle_delivery_failure(item: NotificationOutbox, error: str, now) -> None:
    """Update outbox row after a failed delivery attempt."""
    is_critical = item.event_type in ('CRITICAL_ALERT', 'ACK_ESCALATION', 'RESOLUTION_ESCALATION')
    max_attempts = MAX_ATTEMPTS_CRITICAL if is_critical else MAX_ATTEMPTS_NORMAL
    item.attempts += 1
    item.last_error = error[:1000]
    if item.attempts >= max_attempts:
        item.status = 'dead_letter'
        logger.error('Outbox item %s marked dead_letter after %d attempts: %s',
                     item.pk, item.attempts, error)
    else:
        item.status = 'failed'
        item.next_retry_at = now + timedelta(seconds=_next_retry_delay(item.attempts))
    item.save(update_fields=['status', 'attempts', 'last_error', 'next_retry_at'])


# ---------------------------------------------------------------------------
# Sprint D: Overdue sweep — idempotent escalation events
# ---------------------------------------------------------------------------

def sweep_overdue() -> dict:
    """Find overdue work orders and generate idempotent escalation events.

    Runs every 5 minutes (via Celery beat or management command).
    Safe to restart: the unique EscalationEvent.event_key prevents duplicates.

    Returns counts: {'ack_escalations': N, 'resolution_escalations': N}.
    """
    now = timezone.now()
    counts = {'ack_escalations': 0, 'resolution_escalations': 0}

    # --- Acknowledgement overdue ---
    ack_overdue = WorkOrder.objects.filter(
        state__in=['submitted', 'assigned'],   # not yet acknowledged
        acknowledgement_due__lt=now,
    ).select_related('incident', 'assignee')

    for order in ack_overdue:
        level = _current_escalation_level(order, 'ack')
        if level > 2:
            continue  # Already escalated to supervisor; nothing more to do.
        created = _fire_escalation(order, 'ack', level, now)
        if created:
            counts['ack_escalations'] += 1

    # --- Resolution overdue ---
    resolution_overdue = WorkOrder.objects.filter(
        state__in=['submitted', 'assigned', 'acknowledged', 'in_progress', 'waiting'],
        resolution_due__lt=now,
    ).select_related('incident', 'assignee')

    for order in resolution_overdue:
        level = _current_escalation_level(order, 'resolution')
        if level > 2:
            continue
        created = _fire_escalation(order, 'resolution', level, now)
        if created:
            counts['resolution_escalations'] += 1

    return counts


def _current_escalation_level(order: WorkOrder, threshold_type: str) -> int:
    """Return the next escalation level (0 if none fired yet, 1 if level 0 exists, etc.)."""
    highest = (
        EscalationEvent.objects
        .filter(work_order=order, threshold_type=threshold_type)
        .order_by('-escalation_level')
        .values_list('escalation_level', flat=True)
        .first()
    )
    return 0 if highest is None else highest + 1


def _deadline_epoch_hour(order: WorkOrder, threshold_type: str) -> int:
    deadline = order.acknowledgement_due if threshold_type == 'ack' else order.resolution_due
    return int(deadline.timestamp()) // 3600


def _fire_escalation(order: WorkOrder, threshold_type: str, level: int, now) -> bool:
    """Create an EscalationEvent and queue notification outbox rows.

    Returns True if a new event was created (idempotent — returns False if already exists).
    """
    epoch_hour = _deadline_epoch_hour(order, threshold_type)
    event_key = f'{order.pk}:{threshold_type}:{level}:{epoch_hour}'

    # Determine who to notify at this level.
    contacts = _escalation_contacts(order, level)
    if not contacts:
        logger.warning('No escalation contacts found for WO %s level %d', order.pk, level)
        return False

    event_type = 'ACK_ESCALATION' if threshold_type == 'ack' else 'RESOLUTION_ESCALATION'

    with transaction.atomic():
        esc_event, created = EscalationEvent.objects.get_or_create(
            event_key=event_key,
            defaults={
                'work_order': order,
                'threshold_type': threshold_type,
                'escalation_level': level,
                'policy_version': 'prototype-v1',
                'contacts_notified': [c.pk for c in contacts],
            }
        )
        if not created:
            return False   # Already handled by a previous sweep or worker.

        # Find a complaint reference for notification payload.
        first_complaint = order.incident.complaints.first()
        complaint_ref = first_complaint.reference if first_complaint else ''
        title = first_complaint.title if first_complaint else ''

        _queue_event_for_recipients(
            order, event_type, contacts, ['inapp', 'email'],
            payload={'complaint_ref': complaint_ref, 'title': title, 'event_id': event_key},
            complaint_ref=complaint_ref,
            is_critical=True,
        )

        # Log the escalation in the work order's action history.
        contact_names = ', '.join(c.get_full_name() or c.username for c in contacts)
        from operations.services import role as get_role
        # Use a system-like actor: the first coordinator or admin.
        actor = (
            get_user_model().objects.filter(is_active=True, profile__role__in=['coordinator', 'administrator'])
            .first()
        )
        if actor:
            ActionLog.objects.create(
                work_order=order,
                actor=actor,
                action='escalation',
                previous_state=order.state,
                new_state=order.state,
                note=(
                    f'Automated escalation (level {level}): {threshold_type} deadline passed. '
                    f'Notified: {contact_names}.'
                ),
                internal=True,
            )

    logger.info('Escalation created: WO %s, type=%s, level=%d', order.pk, threshold_type, level)
    return True


def _escalation_contacts(order: WorkOrder, level: int):
    """Return the list of users to notify at this escalation level.

    Level 0: primary assignee (or responsibility mapping owner)
    Level 1: backup from responsibility mapping
    Level 2: escalation_contact from mapping, or all active coordinators
    """
    # Find responsibility mapping for this work order.
    first_complaint = order.incident.complaints.select_related('location').first()
    if not first_complaint:
        return []

    location = first_complaint.location
    category = first_complaint.category
    from operations.services import find_responsibility
    mapping = find_responsibility(location, category)

    if level == 0:
        # Notify the current assignee, or the mapping owner if unassigned.
        contacts = []
        if order.assignee and order.assignee.is_active:
            contacts.append(order.assignee)
        elif mapping and mapping.owner.is_active:
            contacts.append(mapping.owner)
        return contacts

    elif level == 1:
        contacts = []
        if mapping and mapping.backup and mapping.backup.is_active:
            contacts.append(mapping.backup)
        # Also re-notify the assignee.
        if order.assignee and order.assignee.is_active:
            contacts.append(order.assignee)
        return contacts

    elif level == 2:
        contacts = []
        if mapping and mapping.escalation_contact and mapping.escalation_contact.is_active:
            contacts.append(mapping.escalation_contact)
        # Always notify all active coordinators at level 2.
        coordinators = list(
            get_user_model().objects.filter(is_active=True, profile__role__in=['coordinator', 'administrator'])
        )
        for c in coordinators:
            if c not in contacts:
                contacts.append(c)
        return contacts

    return []


# ---------------------------------------------------------------------------
# M4: Maintenance occurrence generation
# ---------------------------------------------------------------------------

def generate_maintenance_occurrences() -> dict:
    """Generate pending MaintenanceOccurrence rows for all active schedules.

    For each active schedule:
    1. Compute all due dates between start_date and today+7 using interval_days.
    2. For 'skip_missed' policy: only process dates from last_generated_at onward.
    3. Use get_or_create + DB unique constraint for idempotency under concurrent workers.
    4. Create the WorkOrder in the same transaction as the occurrence.
    5. Update schedule.next_due_date and last_generated_at.

    Returns: {'schedules_checked': N, 'occurrences_created': N, 'errors': N}
    """
    import datetime
    from django.db import IntegrityError
    from operations.models import (
        MaintenanceSchedule, MaintenanceOccurrence, WorkOrder,
        Incident, PriorityDecision, ActionLog,
    )
    from operations.services import find_owner, POLICY_VERSION

    today = timezone.localdate()
    horizon = today + datetime.timedelta(days=7)  # generate up to 7 days ahead
    counts = {'schedules_checked': 0, 'occurrences_created': 0, 'errors': 0}

    for schedule in MaintenanceSchedule.objects.filter(active=True).select_related('asset', 'location', 'owner'):
        counts['schedules_checked'] += 1
        try:
            # Determine the starting point based on generation policy.
            if schedule.generation_policy == 'skip_missed' and schedule.last_generated_at:
                anchor_start = schedule.last_generated_at.date()
            else:
                anchor_start = schedule.start_date

            # Enumerate all due dates in [anchor_start, horizon].
            due_dates = []
            n = 0
            while True:
                due = schedule.start_date + datetime.timedelta(days=schedule.interval_days * n)
                if due > horizon:
                    break
                if due >= anchor_start:
                    due_dates.append(due)
                n += 1

            for due_date in due_dates:
                try:
                    with transaction.atomic():
                        occ, created = MaintenanceOccurrence.objects.get_or_create(
                            schedule=schedule,
                            due_date=due_date,
                            defaults={
                                'status': 'generated',
                                'schedule_version': schedule.version,
                            },
                        )
                        if not created:
                            continue

                        # Determine priority from category and urgency.
                        # Maintenance tasks default to 'normal' unless safety category.
                        priority = 'urgent' if schedule.category == 'safety' else 'normal'
                        hours = {'critical': (.25, 4), 'urgent': (2, 24), 'normal': (8, 72)}[priority]
                        now = timezone.now()
                        due_dt = timezone.make_aware(
                            datetime.datetime.combine(due_date, datetime.time(8, 0))
                        )

                        target_location = schedule.location or (schedule.asset.location if schedule.asset else None)
                        owner = find_owner(target_location, schedule.category) if target_location else schedule.owner

                        maint_incident = Incident.objects.create()
                        wo = WorkOrder.objects.create(
                            incident=maint_incident,
                            source='maintenance',
                            source_ref=f'schedule:{schedule.pk}:occ:{occ.pk}',
                            asset=schedule.asset,
                            state='assigned' if owner else 'submitted',
                            assignee=owner,
                            acknowledgement_due=due_dt + datetime.timedelta(hours=hours[0]),
                            resolution_due=due_dt + datetime.timedelta(hours=hours[1]),
                            deadline_policy_version=POLICY_VERSION,
                        )
                        PriorityDecision.objects.create(
                            work_order=wo,
                            priority=priority,
                            source='system',
                            rule_id='maintenance_schedule_generation',
                            policy_version=POLICY_VERSION,
                            reason=f'Preventive maintenance: {schedule.title}',
                            actor=None,
                        )
                        ActionLog.objects.create(
                            work_order=wo, actor=schedule.owner,
                            action='submitted', new_state=wo.state,
                            note=f'Work order generated from maintenance schedule "{schedule.title}" (every {schedule.interval_days} days).',
                        )
                        occ.work_order = wo
                        occ.save(update_fields=['work_order'])
                        counts['occurrences_created'] += 1
                except IntegrityError:
                    # Race condition: another worker created this occurrence first.
                    logger.debug('Occurrence already created by another worker: %s %s', schedule.pk, due_date)
                except Exception as exc:
                    logger.error('Error generating occurrence for schedule %s on %s: %s', schedule.pk, due_date, exc)
                    counts['errors'] += 1

            # Update schedule metadata.
            future_dates = [
                schedule.start_date + datetime.timedelta(days=schedule.interval_days * n)
                for n in range(1000)
                if (schedule.start_date + datetime.timedelta(days=schedule.interval_days * n)) > today
            ]
            if future_dates:
                schedule.next_due_date = future_dates[0]
            schedule.last_generated_at = timezone.now()
            schedule.save(update_fields=['next_due_date', 'last_generated_at'])

        except Exception as exc:
            logger.error('Error processing schedule %s: %s', schedule.pk, exc)
            counts['errors'] += 1

    return counts


# ---------------------------------------------------------------------------
# M5: Scheduled periodic report generation
# ---------------------------------------------------------------------------

def generate_scheduled_reports() -> dict:
    """Generate periodic management reports (e.g. weekly operational or monthly service).

    Can be triggered via Celery Beat, cron, or direct invocation.
    Uses the first active coordinator or administrator as the system requester.
    Returns: {'reports_generated': N, 'errors': N, 'run_ids': [...]}
    """
    from operations.services import create_report_run, execute_report_run
    from operations.models import ReportRun

    User = get_user_model()
    admin_user = (
        User.objects.filter(is_active=True, profile__role__in=['coordinator', 'administrator'])
        .first()
    )
    if not admin_user:
        logger.warning('No active coordinator or administrator found for scheduled reports.')
        return {'reports_generated': 0, 'errors': 0, 'run_ids': []}

    counts = {'reports_generated': 0, 'errors': 0, 'run_ids': []}
    today = timezone.localdate()

    # Pre-configured periodic report definitions
    scheduled_configs = [
        (
            'weekly_operational',
            'csv',
            {'start_date': (today - timedelta(days=7)).isoformat(), 'end_date': today.isoformat()},
        ),
        (
            'monthly_service',
            'json',
            {'start_date': (today - timedelta(days=30)).isoformat(), 'end_date': today.isoformat()},
        ),
    ]

    for report_type, fmt, params in scheduled_configs:
        try:
            latest = ReportRun.objects.filter(report_type=report_type, export_format=fmt,
                                              parameters=params).order_by('-created_at').first()
            if latest:
                if latest.status == 'completed':
                    continue
                if latest.created_at and latest.created_at > timezone.now() - timedelta(minutes=15):
                    continue
            run = create_report_run(
                admin_user, report_type=report_type, export_format=fmt, parameters=params
            )
            run = execute_report_run(run.pk)
            if run.status == 'completed':
                counts['reports_generated'] += 1
                counts['run_ids'].append(run.pk)
            else:
                counts['errors'] += 1
        except Exception as exc:
            logger.error('Error generating scheduled report %s: %s', report_type, exc)
            counts['errors'] += 1

    return counts
