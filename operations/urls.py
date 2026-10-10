from django.urls import path
from . import views
urlpatterns = [path('session', views.session), path('login', views.sign_in), path('logout', views.sign_out),
               path('registry', views.registry), path('complaints', views.complaints),
               path('complaints/<uuid:complaint_id>', views.detail), path('attachments/<int:attachment_id>', views.attachment),
               path('dashboard', views.dashboard)]

