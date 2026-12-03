from pathlib import Path
from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path, re_path


def index(request):
    built = Path(settings.BASE_DIR) / 'frontend' / 'dist' / 'index.html'
    if not built.exists():
        return HttpResponse('Build the interface with: cd frontend && npm run build', status=503)
    return HttpResponse(built.read_text())


urlpatterns = [path('admin/', admin.site.urls), path('api/', include('operations.urls')),
               path('', index), re_path(r'^(?:complaints|work|maintenance|reports|registry)/?$', index)]

