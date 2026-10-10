import json
from functools import wraps
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import FileResponse, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from .models import Asset, Attachment, CATEGORIES, Location, Profile, STATES
from .services import ApiError, apply_action, has_scope, person, role, submit_complaint, summary, visible_complaints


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
    for key, field in [('state', 'incident__work_order__state'), ('priority', 'incident__work_order__priority'), ('category', 'category')]:
        if request.GET.get(key): queryset = queryset.filter(**{field: request.GET[key]})
    if request.GET.get('q'):
        from django.db.models import Q
        term = request.GET['q'][:160]
        queryset = queryset.filter(Q(title__icontains=term) | Q(reference__icontains=term) | Q(description__icontains=term))
    if request.GET.get('assigned') == 'me': queryset = queryset.filter(incident__work_order__assignee=request.user)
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
    actions = complaint.incident.work_order.actions.select_related('actor').all()
    if role(request.user) == 'reporter' or not has_scope(request.user, complaint.location, complaint.category):
        actions = actions.filter(internal=False)
    data = summary(complaint)
    data['history'] = [{'id': a.pk, 'action': a.action, 'actor': person(a.actor), 'note': a.note,
                        'internal': a.internal, 'created_at': a.created_at.isoformat(),
                        'previous_state': a.previous_state, 'new_state': a.new_state} for a in actions]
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
    from django.db.models import Q
    from django.utils import timezone
    overdue = open_query.filter(Q(incident__work_order__resolution_due__lt=timezone.now()) |
        Q(incident__work_order__acknowledged_at__isnull=True, incident__work_order__acknowledgement_due__lt=timezone.now())).count()
    return JsonResponse({'total': queryset.count(), 'open': open_query.count(), 'closed': counts.get('closed', 0),
                         'awaiting_verification': counts.get('resolved', 0), 'critical': open_query.filter(incident__work_order__priority='critical').count(),
                         'unassigned': counts.get('submitted', 0), 'overdue': overdue, 'by_state': counts, 'recent': recent})
