from django.urls import path
from . import views

urlpatterns = [
    path('session', views.session),
    path('login', views.sign_in),
    path('logout', views.sign_out),
    path('registry', views.registry),
    path('complaints', views.complaints),
    path('complaints/<uuid:complaint_id>', views.detail),
    path('attachments/<int:attachment_id>', views.attachment),
    path('dashboard', views.dashboard),
    # M3 Sprint B: notification endpoints
    path('mobile/notifications', views.mobile_notifications),
    path('notifications', views.notifications),
    path('notifications/unread-count', views.notifications_unread_count),
    path('notifications/<int:notification_id>/read', views.notification_mark_read),
    path('notifications/mark-all-read', views.notifications_mark_all_read),
    # M4 Sprint A: asset service history
    path('assets/<int:asset_id>/history', views.asset_history_view),
    # M4 Sprint B: maintenance schedules and occurrences
    path('maintenance/schedules', views.maintenance_schedules),
    path('maintenance/schedules/<int:schedule_id>', views.maintenance_schedule_detail),
    path('maintenance/occurrences', views.maintenance_occurrences),
    path('maintenance/occurrences/<int:occurrence_id>', views.maintenance_occurrence_detail),
    path('maintenance/occurrences/<int:occurrence_id>/checklist', views.maintenance_checklist),
    path('maintenance/occurrences/<int:occurrence_id>/findings', views.maintenance_findings),
    path('maintenance/occurrences/<int:occurrence_id>/skip', views.maintenance_skip),
    # M4 Sprint D: incident linking
    path('incidents/<int:incident_id>', views.incident_detail),
    path('incidents/<int:incident_id>/candidates', views.incident_candidates),
    path('incidents/<int:incident_id>/link', views.incident_link),
    # M5: reporting and analytics endpoints
    path('reports/metrics', views.reports_metrics),
    path('reports/runs', views.reports_runs),
    path('reports/runs/<int:run_id>/download', views.reports_download),
]


