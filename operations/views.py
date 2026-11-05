import json
from functools import wraps
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from .models import (
    Asset, Attachment, CATEGORIES, EscalationEvent, Location,
    Notification, PriorityDecision, Profile, STATES, WorkOrder,
)
from .services import (
    ApiError, apply_action, has_scope, person, role,
    submit_complaint, summary, visible_complaints, _priority_decision_dict,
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
                         'prototype': True})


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
                 for loc in Location.objects.select_related('parent__parent').all()]
    assets = list(Asset.objects.values('id', 'name', 'code', 'location_id', 'category'))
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
    # Priority filter: resolve via PriorityDecision subquery since it's no longer a WorkOrder field.
    if request.GET.get('priority'):
        p = request.GET['priority']
        latest_pd_wos = (
            PriorityDecision.objects
            .order_by('work_order_id', '-created_at')
            .distinct('work_order_id')
            .filter(priority=p)
            .values_list('work_order_id', flat=True)
        )
        queryset = queryset.filter(incident__work_order_id__in=latest_pd_wos)
    for key, field in [('state', 'incident__work_order__state'), ('category', 'category')]:
        if request.GET.get(key):
            queryset = queryset.filter(**{field: request.GET[key]})
    if request.GET.get('q'):
        term = request.GET['q'][:160]
        queryset = queryset.filter(Q(title__icontains=term) | Q(reference__icontains=term) | Q(description__icontains=term))
    if request.GET.get('assigned') == 'me':
        queryset = queryset.filter(incident__work_order__assignee=request.user)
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
