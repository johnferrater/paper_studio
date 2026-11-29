from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.accounts.urls")),
    path("research/", include("apps.research.urls")),
    path("writing/", include("apps.writing.urls")),
    path("sources/", include("apps.sources.urls")),
    path("citations/", include("apps.citations.urls")),
    path("collaboration/", include("apps.collaboration.urls")),
    path("supervision/", include("apps.supervision.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("assistant/", include("apps.assistant.urls")),
    path("manage/audit-logs/", include("apps.audit.urls")),
]

# Serve uploaded files (from the media/ folder) while developing.
# This only works when DEBUG is True, so it is safe for production.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)