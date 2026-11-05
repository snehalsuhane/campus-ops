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
    # Sprint B: notification endpoints
    path('notifications', views.notifications),
    path('notifications/unread-count', views.notifications_unread_count),
    path('notifications/<int:notification_id>/read', views.notification_mark_read),
    path('notifications/mark-all-read', views.notifications_mark_all_read),
]


