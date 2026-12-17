"""Civic Mind AI URL configuration."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core.evidence_views import EvidenceImageContentView
from core.views import api_root, health_check, public_stats

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", api_root, name="api-root"),
    path("api/health/", health_check, name="health-check"),
    path("api/public/stats/", public_stats, name="public-stats"),
    path("api/evidence/<int:image_id>/content/", EvidenceImageContentView.as_view(), name="evidence-image-content"),
    path("api/auth/", include("accounts.urls")),
    path("api/citizens/", include("citizens.urls")),
    path("api/officers/", include("officers.urls")),
    path("api/departments/", include("departments.urls")),
    path("api/complaints/", include("complaints.urls")),
    path("api/assignments/", include("assignments.urls")),
    path("api/ai/", include("ai_services.urls")),
    path("api/verification/", include("image_verification.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/analytics/", include("analytics.urls")),
    path("api/audit-logs/", include("audit_logs.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
