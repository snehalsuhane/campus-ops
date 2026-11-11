"""Sprint C: Email adapter — wraps Django's send_mail.

This module is called only by the outbox processor (tasks.py).
Workflow code NEVER calls this directly; it only writes to NotificationOutbox.

Dev: set EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
Prod: configure SMTP via EMAIL_HOST / EMAIL_HOST_USER / EMAIL_HOST_PASSWORD env vars.
"""
from django.conf import settings
from django.core.mail import send_mail


class EmailDeliveryError(Exception):
    """Raised when send_mail fails; caught by the outbox processor to log the attempt."""
    pass


def send_notification_email(recipient_email: str, event_type: str, payload: dict) -> None:
    """Attempt to deliver one notification email.

    Raises EmailDeliveryError on failure.
    The outbox processor catches this and schedules a retry.
    """
    subject, body = _build_email(event_type, payload)
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@campusops.local')
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=from_email,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
    except Exception as exc:
        raise EmailDeliveryError(str(exc)) from exc


def _build_email(event_type: str, payload: dict) -> tuple[str, str]:
    """Return (subject, plain-text body) for a given event type."""
    ref = payload.get('complaint_ref', '')
    title = payload.get('title', 'Campus complaint')
    messages = {
        'WORK_ORDER_ASSIGNED': (
            f'[CampusOps] You have been assigned: {ref}',
            f'You have been assigned a campus service request.\n\nReference: {ref}\nTitle: {title}\n\n'
            f'Log in to CampusOps to view the full details and acknowledge the task.',
        ),
        'WORK_ORDER_REOPENED': (
            f'[CampusOps] Reopened: {ref}',
            f'The reporter has indicated the issue is still unresolved.\n\nReference: {ref}\n\n'
            f'Log in to CampusOps to review the complaint.',
        ),
        'RESOLUTION_REQUESTED': (
            f'[CampusOps] Please verify your complaint is resolved: {ref}',
            f'The team has marked your complaint as resolved.\n\nReference: {ref}\nTitle: {title}\n\n'
            f'Please log in to CampusOps to confirm the issue is fixed or reopen it if the problem persists.',
        ),
        'CRITICAL_ALERT': (
            f'[CampusOps] CRITICAL complaint registered: {ref}',
            f'A safety-critical complaint has been registered.\n\nReference: {ref}\nTitle: {title}\n\n'
            f'Log in to CampusOps immediately and ensure a technician is assigned.',
        ),
        'ACK_ESCALATION': (
            f'[CampusOps] Escalation — acknowledgement overdue: {ref}',
            f'The following complaint has not been acknowledged within the required deadline.\n\n'
            f'Reference: {ref}\nTitle: {title}\n\nPlease log in and acknowledge the assignment.',
        ),
        'RESOLUTION_ESCALATION': (
            f'[CampusOps] Escalation — resolution overdue: {ref}',
            f'The following complaint has not been resolved within the required deadline.\n\n'
            f'Reference: {ref}\nTitle: {title}\n\nPlease log in and update the status.',
        ),
        'INCIDENT_MERGED': (
            f'[CampusOps] Your report has been linked to another incident: {ref}',
            f'Your report has been linked to a related incident by our facilities team.\n\n'
            f'Reference: {ref}\nTitle: {title}\n\n'
            f'Your report is still tracked under {ref}. All progress updates will continue '
            f'to be reflected here. Log in to CampusOps to follow the repair.',
        ),
    }
    subject, body = messages.get(event_type, (
        f'[CampusOps] Notification: {ref}',
        f'You have a CampusOps notification.\n\nReference: {ref}\n\nLog in for details.',
    ))
    return subject, body
