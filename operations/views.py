import datetime
import json
import os
import re
from functools import wraps
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from .models import (
    Asset, Attachment, CATEGORIES, EscalationEvent, Incident, Location,
    Notification, PriorityDecision, Profile, ReportRun, STATES, WorkOrder,
)
from .services import (
    ApiError, apply_action, asset_history, calculate_period_metrics,
    create_maintenance_finding, create_maintenance_schedule, create_report_run,
    execute_report_run, has_scope, link_incidents, person, role,
    submit_complaint, submit_checklist, summary, visible_complaints,
    _occurrence_dict, _priority_decision_dict, _recurrence_flag,
    _report_run_dict, _schedule_dict,
)


def api(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return JsonResponse({'error': 'Please sign in to continue.'}, status=401)
        try:
            return view(request, *args, **kwargs)
        except ApiError as error:
            return JsonResponse({'error': str(error)}, status=error.status)
    return wrapped


def body(request):
    try:
        parsed = json.loads(request.body)
        if not isinstance(parsed, dict): raise ValueError()
        return parsed
    except (ValueError, UnicodeDecodeError):
        raise ApiError('Send a valid JSON object.')


@ensure_csrf_cookie
@require_http_methods(['GET'])
def session(request):
    return JsonResponse({'user': person(request.user) if request.user.is_authenticated else None,
                         'version': '1.0.0',
                         'prototype': settings.DEBUG or os.environ.get('CAMPUSOPS_SEED_DEMO') == '1'})


@require_http_methods(['POST'])
def sign_in(request):
    try:
        data = body(request)
        if not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str):
            raise ApiError('Enter a username and password.')
        user = authenticate(request, username=data.get('username'), password=data.get('password'))
        if user is None:
            return JsonResponse({'error': 'The username or password is incorrect.'}, status=401)
        login(request, user)
        return JsonResponse({'user': person(user)})
    except ApiError as error:
        return JsonResponse({'error': str(error)}, status=error.status)


@require_http_methods(['POST'])
def sign_out(request):
    logout(request)
    return JsonResponse({'ok': True})


@api
@require_http_methods(['GET'])
def registry(request):
    locations = [{'id': loc.pk, 'name': loc.name, 'full_name': loc.full_name, 'kind': loc.kind, 'parent_id': loc.parent_id}
                 for loc in Location.objects.filter(is_active=True).select_related('parent__parent').all()]
    assets = list(Asset.objects.filter(location__is_active=True).values('id', 'name', 'code', 'location_id', 'category'))
    staff = [person(u) for u in get_user_model().objects.filter(is_active=True, profile__role__in=['technician', 'engineer', 'coordinator'])]
    if role(request.user) in ['reporter', 'technician']:
        staff = []
    return JsonResponse({'locations': locations, 'assets': assets, 'categories': [{'id': k, 'name': v} for k, v in CATEGORIES],
                         'states': dict(STATES), 'staff': staff})


@api
@require_http_methods(['GET', 'POST'])
def complaints(request):
    if request.method == 'POST':
        data = request.POST.dict() if request.content_type == 'multipart/form-data' else body(request)
        complaint, created = submit_complaint(request.user, data, request.headers.get('Idempotency-Key'), request.FILES.get('photo'))
        return JsonResponse({'complaint': summary(complaint)}, status=201 if created else 200)
    queryset = visible_complaints(request.user)
    queue = request.GET.get('queue', '')
    if queue and role(request.user) == 'reporter':
        raise ApiError('Staff queues are not available to reporters.', 403)
    if queue == 'unassigned':
        queryset = queryset.filter(incident__work_order__assignee__isnull=True).exclude(
            incident__work_order__state__in=['resolved', 'closed'])
    elif queue == 'overdue':
        now = timezone.now()
        queryset = queryset.exclude(incident__work_order__state__in=['resolved', 'closed']).filter(
            Q(incident__work_order__resolution_due__lt=now) |
            Q(incident__work_order__acknowledged_at__isnull=True,
              incident__work_order__acknowledgement_due__lt=now))
    elif queue == 'critical':
        queryset = queryset.exclude(incident__work_order__state__in=['resolved', 'closed'])
    elif queue:
        raise ApiError('Unknown staff queue.')
    if request.GET.get('priority'):
        latest_priority = PriorityDecision.objects.filter(
            work_order__incident_id=OuterRef('incident_id'),
        ).order_by('-created_at', '-pk').values('priority')[:1]
        queryset = queryset.annotate(
            effective_priority=Coalesce(Subquery(latest_priority), Value('normal')),
        ).filter(effective_priority=request.GET['priority'])
    for key, field in [('state', 'incident__work_order__state'), ('category', 'category')]:
        if request.GET.get(key):
            queryset = queryset.filter(**{field: request.GET[key]})
    if request.GET.get('q'):
        term = request.GET['q'][:160]
        queryset = queryset.filter(Q(title__icontains=term) | Q(reference__icontains=term) | Q(description__icontains=term))
    if request.GET.get('assigned') == 'me':
        queryset = queryset.filter(incident__work_order__assignee=request.user)
    if queue == 'critical':
        latest_priority = Subquery(PriorityDecision.objects.filter(
            work_order=OuterRef('incident__work_order')
        ).order_by('-created_at', '-id').values('priority')[:1])
        queryset = queryset.annotate(queue_priority=latest_priority).filter(queue_priority='critical')
    if queue:
        queryset = queryset.order_by('incident__work_order__resolution_due', 'created_at')
    paginator = Paginator(queryset, 30)
    page = paginator.get_page(request.GET.get('page', 1))
    return JsonResponse({'results': [summary(c) for c in page], 'count': paginator.count,
                         'page': page.number, 'pages': paginator.num_pages})


def get_complaint(request, complaint_id):
    complaint = visible_complaints(request.user).filter(pk=complaint_id).first()
    if not complaint:
        raise ApiError('This complaint was not found in your permitted records.', 404)
    return complaint


@api
@require_http_methods(['GET', 'POST'])
def detail(request, complaint_id):
    complaint = get_complaint(request, complaint_id)
    if request.method == 'POST':
        complaint = apply_action(request.user, complaint, body(request))
        complaint = get_complaint(request, complaint_id)
    order = complaint.incident.work_order
    actions = order.actions.select_related('actor').all()
    is_staff_view = role(request.user) != 'reporter' and has_scope(request.user, complaint.location, complaint.category)
    if not is_staff_view:
        actions = actions.filter(internal=False)
    data = summary(complaint)
    data['history'] = [{'id': a.pk, 'action': a.action, 'actor': person(a.actor), 'note': a.note,
                        'internal': a.internal, 'created_at': a.created_at.isoformat(),
                        'previous_state': a.previous_state, 'new_state': a.new_state} for a in actions]
    # Sprint A: include full priority decision history for staff.
    if is_staff_view:
        pds = order.priority_decisions.select_related('actor').all()
        data['priority_history'] = [_priority_decision_dict(pd) for pd in pds]
        # Sprint D: include escalation log for coordinators/managers.
        if role(request.user) in ['coordinator', 'administrator']:
            escs = order.escalation_events.order_by('created_at').all()
            data['escalation_log'] = [
                {'id': e.pk, 'threshold_type': e.threshold_type, 'level': e.escalation_level,
                 'contacts': e.contacts_notified, 'created_at': e.created_at.isoformat()}
                for e in escs
            ]
    return JsonResponse({'complaint': data})


@api
@require_http_methods(['GET'])
def attachment(request, attachment_id):
    file = Attachment.objects.filter(pk=attachment_id, complaint__in=visible_complaints(request.user)).first()
    if not file: raise ApiError('This photo is not accessible.', 404)
    try:
        response = FileResponse(file.file.open('rb'), content_type=file.content_type)
    except FileNotFoundError:
        raise ApiError('The photo file could not be found.', 404)
    response['Content-Disposition'] = 'inline; filename="complaint-photo.jpg"'
    response['Cache-Control'] = 'private, no-store'
    return response


@api
@require_http_methods(['GET'])
def dashboard(request):
    queryset = visible_complaints(request.user)
    counts = dict(queryset.values_list('incident__work_order__state').annotate(total=Count('pk')))
    recent = [summary(c) for c in queryset[:8]]
    open_query = queryset.exclude(incident__work_order__state__in=['closed', 'resolved'])
    now = timezone.now()
    overdue = open_query.filter(
        Q(incident__work_order__resolution_due__lt=now) |
        Q(incident__work_order__acknowledged_at__isnull=True,
          incident__work_order__acknowledgement_due__lt=now)
    ).count()
    # Critical count: complaints whose latest PriorityDecision is 'critical'.
    latest_priority = Subquery(
        PriorityDecision.objects.filter(
            work_order=OuterRef('incident__work_order')
        ).order_by('-created_at', '-id').values('priority')[:1]
    )
    critical = open_query.annotate(
        latest_priority=latest_priority
    ).filter(latest_priority='critical').count()
    # M4 Sprint B: upcoming maintenance count
    from .models import MaintenanceOccurrence
    upcoming_maintenance = MaintenanceOccurrence.objects.filter(
        due_date__lte=timezone.localdate() + datetime.timedelta(days=30),
        status__in=['pending', 'generated'],
    ).count()

    # M4 Sprint E: recurring assets
    recurring_assets = []
    if role(request.user) not in ['reporter']:
        for asset in Asset.objects.filter(is_active=True).select_related('location')[:100]:
            flag, count = _recurrence_flag(asset.pk)
            if flag:
                # Find the most recent resolved WO for this asset
                latest_wo = WorkOrder.objects.filter(
                    asset_id=asset.pk, state__in=['resolved', 'closed']
                ).order_by('-resolved_at').first()
                recurring_assets.append({
                    'asset_id': asset.pk,
                    'asset_name': asset.name,
                    'asset_code': asset.code,
                    'incident_count': count,
                    'last_resolved': latest_wo.resolved_at.isoformat() if latest_wo and latest_wo.resolved_at else None,
                })

    return JsonResponse({
        'total': queryset.count(),
        'open': open_query.count(),
        'closed': counts.get('closed', 0),
        'awaiting_verification': counts.get('resolved', 0),
        'critical': critical,
        'unassigned': counts.get('submitted', 0),
        'overdue': overdue,
        'by_state': counts,
        'recent': recent,
        'upcoming_maintenance': upcoming_maintenance,
        'recurring_assets': recurring_assets,
    })


# ---------------------------------------------------------------------------
# Sprint B: Notifications API
# ---------------------------------------------------------------------------

@api
@require_http_methods(['GET'])
def notifications(request):
    """List in-app notifications for the current user, paginated."""
    qs = Notification.objects.filter(recipient=request.user).order_by('-created_at')
    if request.GET.get('unread_only') == 'true':
        qs = qs.filter(read=False)
    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get('page', 1))
    return JsonResponse({
        'results': [
            {'id': n.pk, 'event_type': n.event_type, 'message': n.message,
             'read': n.read, 'complaint_ref': n.complaint_ref,
             'work_order_id': n.work_order_id, 'created_at': n.created_at.isoformat()}
            for n in page
        ],
        'unread_count': qs.filter(read=False).count(),
        'count': paginator.count,
        'page': page.number,
        'pages': paginator.num_pages,
    })


@api
@require_http_methods(['GET'])
def notifications_unread_count(request):
    """Lightweight endpoint for the notification bell badge."""
    count = Notification.objects.filter(recipient=request.user, read=False).count()
    return JsonResponse({'unread_count': count})


@api
@require_http_methods(['GET'])
def mobile_notifications(request):
    """Ordered, account-scoped cursor feed for the native LAN listener.

    The first connection establishes a baseline rather than replaying all
    historical alerts. Persisted cursors catch up across network outages.
    """
    qs = Notification.objects.filter(recipient=request.user)
    after = request.GET.get('after')
    account_id = request.GET.get('account_id')
    if after is None or account_id != str(request.user.pk):
        latest = qs.order_by('-pk').values_list('pk', flat=True).first() or 0
        return JsonResponse({'user_id': request.user.pk, 'cursor': latest, 'results': []})
    try:
        after = int(after)
        if after < 0 or after > 2**63 - 1:
            raise ValueError()
    except (ValueError, TypeError):
        raise ApiError('Use a non-negative notification cursor.')
    rows = list(qs.filter(pk__gt=after).order_by('pk')[:100])
    return JsonResponse({
        'user_id': request.user.pk,
        'cursor': rows[-1].pk if rows else after,
        'results': [{'id': n.pk, 'event_type': n.event_type, 'message': n.message,
                     'read': n.read, 'complaint_ref': n.complaint_ref} for n in rows],
    })


@api
@require_http_methods(['POST'])
def notification_mark_read(request, notification_id):
    """Mark a single notification as read."""
    n = Notification.objects.filter(pk=notification_id, recipient=request.user).first()
    if not n:
        raise ApiError('Notification not found.', 404)
    n.read = True
    n.save(update_fields=['read'])
    return JsonResponse({'ok': True})


@api
@require_http_methods(['POST'])
def notifications_mark_all_read(request):
    """Mark all in-app notifications as read for the current user."""
    Notification.objects.filter(recipient=request.user, read=False).update(read=True)
    return JsonResponse({'ok': True})


# ---------------------------------------------------------------------------
# M4 Sprint A: Asset service history
# ---------------------------------------------------------------------------

@api
@require_http_methods(['GET'])
def asset_history_view(request, asset_id):
    """Return work order history for an asset (staff only)."""
    result = asset_history(asset_id, request.user)
    return JsonResponse(result)


# ---------------------------------------------------------------------------
# M4 Sprint B: Maintenance schedules & occurrences
# ---------------------------------------------------------------------------

@api
@require_http_methods(['GET', 'POST'])
def maintenance_schedules(request):
    """List or create maintenance schedules."""
    from .models import MaintenanceSchedule
    if request.method == 'POST':
        if role(request.user) not in ['coordinator', 'administrator']:
            raise ApiError('Only coordinators and administrators can create schedules.', 403)
        schedule = create_maintenance_schedule(request.user, body(request))
        return JsonResponse({'schedule': _schedule_dict(schedule)}, status=201)

    # GET — list schedules visible to the user
    if role(request.user) == 'reporter':
        raise ApiError('Asset schedules are accessible to staff only.', 403)
    qs = MaintenanceSchedule.objects.select_related('owner', 'asset', 'location').order_by('-created_at')
    schedules = [_schedule_dict(s) for s in qs]
    return JsonResponse({'schedules': schedules, 'count': len(schedules)})


@api
@require_http_methods(['GET', 'PATCH'])
def maintenance_schedule_detail(request, schedule_id):
    """Get or update a single maintenance schedule."""
    from .models import MaintenanceSchedule
    if role(request.user) == 'reporter':
        raise ApiError('Maintenance schedules are accessible to staff only.', 403)
    try:
        schedule = MaintenanceSchedule.objects.select_related('owner', 'asset', 'location').get(pk=schedule_id)
    except MaintenanceSchedule.DoesNotExist:
        raise ApiError('Schedule not found.', 404)

    if request.method == 'PATCH':
        if role(request.user) not in ['coordinator', 'administrator']:
            raise ApiError('Only coordinators and administrators can update schedules.', 403)
        data = body(request)
        update_fields = []
        if 'active' in data:
            schedule.active = bool(data['active'])
            update_fields.append('active')
        if 'interval_days' in data:
            try:
                interval = int(data['interval_days'])
                assert interval > 0
                schedule.interval_days = interval
                schedule.version += 1
                update_fields += ['interval_days', 'version']
            except (TypeError, ValueError, AssertionError):
                raise ApiError('interval_days must be a positive integer.')
        if 'description' in data:
            schedule.description = str(data['description']).strip()
            update_fields.append('description')
        if update_fields:
            schedule.save(update_fields=update_fields)

    return JsonResponse({'schedule': _schedule_dict(schedule)})


@api
@require_http_methods(['GET'])
def maintenance_occurrences(request):
    """List upcoming and overdue occurrences (next 30 days + overdue)."""
    from .models import MaintenanceOccurrence
    if role(request.user) == 'reporter':
        raise ApiError('Maintenance occurrences are accessible to staff only.', 403)
    today = timezone.localdate()
    cutoff = today + datetime.timedelta(days=30)
    qs = (
        MaintenanceOccurrence.objects
        .select_related('schedule', 'completed_by')
        .filter(Q(due_date__lte=cutoff, status__in=['pending', 'generated']) |
                Q(status='skipped', skipped_at__date__gte=today - datetime.timedelta(days=30)))
        .order_by('due_date')
    )
    results = []
    for occ in qs:
        d = _occurrence_dict(occ)
        d['overdue'] = occ.due_date < today and occ.status in ('pending', 'generated')
        results.append(d)
    return JsonResponse({'occurrences': results, 'count': len(results)})


@api
@require_http_methods(['GET'])
def maintenance_occurrence_detail(request, occurrence_id):
    """Get a single occurrence with checklist status."""
    from .models import MaintenanceOccurrence
    if role(request.user) == 'reporter':
        raise ApiError('Maintenance occurrences are accessible to staff only.', 403)
    try:
        occ = (
            MaintenanceOccurrence.objects
            .select_related('schedule', 'completed_by')
            .get(pk=occurrence_id)
        )
    except MaintenanceOccurrence.DoesNotExist:
        raise ApiError('Occurrence not found.', 404)

    today = timezone.localdate()
    data = _occurrence_dict(occ)
    data['overdue'] = occ.due_date < today and occ.status in ('pending', 'generated')
    data['schedule_template'] = occ.schedule.checklist_template

    # Include checklist result if present.
    if hasattr(occ, 'checklist_result'):
        cr = occ.checklist_result
        data['checklist_result'] = {
            'id': cr.pk,
            'items': cr.items,
            'findings': cr.findings,
            'has_findings': cr.has_findings,
            'completed_by': person(cr.completed_by) if cr.completed_by else None,
            'created_at': cr.created_at.isoformat(),
        }

    return JsonResponse({'occurrence': data})


@api
@require_http_methods(['POST'])
def maintenance_checklist(request, occurrence_id):
    """Submit an inspection checklist for an occurrence."""
    result = submit_checklist(request.user, occurrence_id, body(request))
    return JsonResponse({
        'ok': True,
        'checklist_result_id': result.pk,
    }, status=201)


@api
@require_http_methods(['POST'])
def maintenance_findings(request, occurrence_id):
    """Record a maintenance finding from a submitted checklist."""
    from .models import MaintenanceOccurrence
    if role(request.user) == 'reporter':
        raise ApiError('Only staff can record findings.', 403)
    try:
        occ = MaintenanceOccurrence.objects.select_related('checklist_result').get(pk=occurrence_id)
    except MaintenanceOccurrence.DoesNotExist:
        raise ApiError('Occurrence not found.', 404)
    if not hasattr(occ, 'checklist_result'):
        raise ApiError('Submit the checklist before recording findings.', 400)
    finding = create_maintenance_finding(request.user, occ.checklist_result.pk, body(request))
    return JsonResponse({
        'ok': True,
        'finding_id': finding.pk,
        'repair_work_order_id': finding.repair_work_order_id,
    }, status=201)


@api
@require_http_methods(['POST'])
def maintenance_skip(request, occurrence_id):
    """Mark an occurrence as skipped (coordinator/administrator only)."""
    from .models import MaintenanceOccurrence
    if role(request.user) not in ['coordinator', 'administrator']:
        raise ApiError('Only coordinators and administrators can skip occurrences.', 403)
    try:
        occ = MaintenanceOccurrence.objects.get(pk=occurrence_id)
    except MaintenanceOccurrence.DoesNotExist:
        raise ApiError('Occurrence not found.', 404)
    if occ.status not in ('pending', 'generated'):
        raise ApiError('Only pending or generated occurrences can be skipped.')
    data = body(request)
    reason = str(data.get('reason', '')).strip()
    if not reason:
        raise ApiError('A skip reason is required.')
    occ.status = 'skipped'
    occ.skipped_at = timezone.now()
    occ.skip_reason = reason
    occ.save(update_fields=['status', 'skipped_at', 'skip_reason'])
    return JsonResponse({'ok': True})


# ---------------------------------------------------------------------------
# M4 Sprint D: Shared incident linking & incident detail
# ---------------------------------------------------------------------------

@api
@require_http_methods(['GET'])
def incident_detail(request, incident_id):
    """Return an incident with its complaints and work order."""
    if role(request.user) == 'reporter':
        raise ApiError('Incident details are accessible to staff only.', 403)
    try:
        incident = Incident.objects.select_related(
            'work_order__assignee', 'canonical'
        ).prefetch_related('complaints__reporter', 'duplicates').get(pk=incident_id)
    except Incident.DoesNotExist:
        raise ApiError('Incident not found.', 404)
    wo = incident.work_order
    complaints_data = [summary(c) for c in incident.complaints.all()]
    # Build canonical reference if merged.
    canonical_data = None
    if incident.canonical_id:
        can = incident.canonical
        canonical_ref_complaint = can.complaints.first()
        canonical_data = {
            'incident_id': can.pk,
            'reference': canonical_ref_complaint.reference if canonical_ref_complaint else f'INC-{can.pk}',
        }
    duplicates_data = []
    for dup in incident.duplicates.all():
        dup_complaint = dup.complaints.first()
        duplicates_data.append({
            'incident_id': dup.pk,
            'reference': dup_complaint.reference if dup_complaint else f'INC-{dup.pk}',
        })
    return JsonResponse({
        'incident': {
            'id': incident.pk,
            'work_order_id': wo.pk if wo else None,
            'state': wo.state if wo else None,
            'canonical': canonical_data,
            'duplicates': duplicates_data,
            'complaints': complaints_data,
        }
    })


@api
@require_http_methods(['GET'])
def incident_candidates(request, incident_id):
    if role(request.user) not in ['coordinator', 'administrator']:
        raise ApiError('Only coordinators and administrators can find duplicate incidents.', 403)
    source = visible_complaints(request.user).filter(incident_id=incident_id).first()
    if not source:
        raise ApiError('Incident not found.', 404)
    term = request.GET.get('q', '').strip()[:100]
    candidates = visible_complaints(request.user).exclude(incident_id=incident_id).filter(
        incident__canonical__isnull=True)
    if term:
        candidates = candidates.filter(Q(reference__icontains=term) | Q(title__icontains=term) |
                                       Q(asset__code__icontains=term) | Q(location__name__icontains=term))
    else:
        candidates = candidates.filter(Q(location_id=source.location_id) |
                                       Q(asset_id=source.asset_id, asset__isnull=False))
    candidates = candidates.order_by('-created_at')[:20]
    return JsonResponse({'results': [
        {'incident_id': c.incident_id, 'reference': c.reference, 'title': c.title,
         'location': c.location.full_name, 'state': c.incident.work_order.state}
        for c in candidates
    ]})


@api
@require_http_methods(['POST'])
def incident_link(request, incident_id):
    """Merge another incident into this canonical incident."""
    if role(request.user) not in ['coordinator', 'administrator']:
        raise ApiError('Only coordinators and administrators can link incidents.', 403)
    data = body(request)
    merge_id = data.get('merge_incident_id')
    reason = str(data.get('reason', '')).strip()
    if not merge_id:
        raise ApiError('merge_incident_id is required.')
    if not reason:
        raise ApiError('A reason is required when linking incidents.')
    result = link_incidents(request.user, incident_id, merge_id, reason)
    return JsonResponse(result, status=200)


# ---------------------------------------------------------------------------
# M5: Management Analytics, Metrics, and Export Views
# ---------------------------------------------------------------------------

@api
@require_http_methods(['GET'])
def reports_metrics(request):
    """Returns calculated period metrics for analytics dashboards."""
    if role(request.user) == 'reporter':
        raise ApiError('Reporters are not authorized to view management metrics.', 403)

    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    location_id = request.GET.get('location_id')
    category = request.GET.get('category')

    metrics = calculate_period_metrics(
        request.user,
        start_date=start_date,
        end_date=end_date,
        location_id=int(location_id) if location_id and location_id.isdigit() else None,
        category=category or None,
    )
    return JsonResponse({'metrics': metrics})


@api
@require_http_methods(['GET', 'POST'])
def reports_runs(request):
    """Lists previous report runs or triggers an asynchronous report export."""
    if role(request.user) == 'reporter':
        raise ApiError('Reporters are not authorized to access report exports.', 403)

    if request.method == 'GET':
        if role(request.user) in ['coordinator', 'administrator']:
            runs = ReportRun.objects.select_related('requested_by').all()[:50]
        else:
            runs = ReportRun.objects.filter(requested_by=request.user).select_related('requested_by')[:50]
        return JsonResponse({'results': [_report_run_dict(r) for r in runs]})

    # POST: create and run export
    data = body(request)
    report_type = data.get('report_type', 'monthly_service')
    export_format = data.get('export_format', 'csv')
    parameters = data.get('parameters', {})

    run = create_report_run(
        request.user,
        report_type=report_type,
        export_format=export_format,
        parameters=parameters,
    )
    run = execute_report_run(run.pk)
    return JsonResponse({'report_run': _report_run_dict(run)}, status=201)


@api
@require_http_methods(['GET'])
def reports_download(request, run_id):
    """Streams the generated report file to the client with strict permission and path traversal checks."""
    if role(request.user) == 'reporter':
        raise ApiError('Reporters are not authorized to download report exports.', 403)

    try:
        run = ReportRun.objects.select_related('requested_by').get(pk=run_id)
    except ReportRun.DoesNotExist:
        raise ApiError('Report run not found.', 404)

    # Permission check: coordinators/administrators or the user who requested it
    if role(request.user) not in ['coordinator', 'administrator'] and run.requested_by != request.user:
        raise ApiError('You do not have permission to download this report.', 403)

    if run.status != 'completed' or not run.file_path:
        raise ApiError('Report file is not ready or does not exist.', 404)

    export_dir = os.path.realpath(os.path.join(settings.BASE_DIR, 'data', 'exports'))
    real_file_path = os.path.realpath(run.file_path)

    # Strict Path Traversal / LFI Prevention: enforce that the target is inside data/exports/
    if not (real_file_path == export_dir or real_file_path.startswith(export_dir + os.sep)):
        raise ApiError('Access denied: invalid file path.', 403)

    if not os.path.isfile(real_file_path):
        raise ApiError('Report file does not exist on disk.', 404)

    raw_filename = os.path.basename(real_file_path)
    safe_filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', raw_filename)
    content_type = 'text/csv' if run.export_format == 'csv' else 'application/json'

    response = FileResponse(open(real_file_path, 'rb'), content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{safe_filename}"'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-cache, no-store, must-revalidate'
    return response
