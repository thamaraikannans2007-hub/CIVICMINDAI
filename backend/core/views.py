"""Health check and API discovery endpoints."""

from __future__ import annotations

from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from core.responses import ok


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Liveness/readiness probe used by Render and monitoring."""
    database_ok = True
    database_error = None
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # noqa: BLE001 - surfaced in the payload
        database_ok = False
        database_error = str(exc)

    # Which storage actually holds complaint photographs. Reported here so a
    # deployment that lost its Supabase credentials is visible from one URL
    # instead of showing up as mysteriously missing images. No secret is echoed:
    # only the backend name and the bucket, which is not sensitive.
    from core.supabase_storage import supabase_configured
    from core.storage import evidence_storage_label

    storage_configured = supabase_configured()
    storage_required = str(getattr(settings, "EVIDENCE_STORAGE_BACKEND", "auto")).lower() == "supabase"
    storage_ok = storage_configured or not storage_required

    payload = {
        "status": "ok" if database_ok and storage_ok else "degraded",
        "service": "civic-mind-ai-api",
        "version": "1.0.0",
        "database": {"engine": settings.DB_ENGINE, "ok": database_ok, "error": database_error},
        "evidence_storage": {
            "backend": evidence_storage_label(),
            "bucket": settings.SUPABASE_STORAGE_BUCKET if storage_configured else None,
            "configured": storage_configured,
            "required": storage_required,
            "ok": storage_ok,
            "signed_url_ttl": settings.EVIDENCE_SIGNED_URL_TTL,
        },
        "ai": {
            "model_dir": str(settings.AI_MODEL_DIR),
            "embedding_backend": settings.AI_EMBEDDING_BACKEND,
            "pgvector_enabled": settings.PGVECTOR_ENABLED,
        },
        "realtime": {"channel_layer": settings.CHANNEL_LAYERS["default"]["BACKEND"]},
    }
    status_code = 200 if database_ok and storage_ok else 503
    return ok(payload, status_code=status_code)


@api_view(["GET"])
@permission_classes([AllowAny])
def public_stats(request):
    """Public, aggregate-only platform statistics (no personal data)."""
    from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F

    from complaints.models import Complaint
    from core.constants import ComplaintStatus
    from departments.models import Department
    from image_verification.models import VerificationRun

    complaints = Complaint.objects.all()
    resolution = complaints.filter(completed_at__isnull=False).annotate(
        duration=ExpressionWrapper(F("completed_at") - F("created_at"), output_field=DurationField())
    )
    average = resolution.aggregate(value=Avg("duration"))["value"]
    return ok(
        {
            "total_complaints": complaints.count(),
            "resolved_complaints": complaints.filter(status=ComplaintStatus.COMPLETED).count(),
            "departments": Department.objects.filter(is_active=True).count(),
            "categories_handled": complaints.values("category").distinct().count(),
            "average_resolution_hours": round(average.total_seconds() / 3600, 1) if average else None,
            "ai_verifications": VerificationRun.objects.count(),
            "verified_resolutions": VerificationRun.objects.filter(
                status__in=["VERIFIED_RESOLVED", "LIKELY_RESOLVED"]
            ).count(),
            "citizens_served": complaints.values("citizen").distinct().count(),
            "resolution_rate": round(
                complaints.filter(status=ComplaintStatus.COMPLETED).count() * 100 / max(1, complaints.count()), 1
            ),
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request):
    """Machine readable index of the public API surface."""
    return ok(
        {
            "name": "Civic Mind AI API",
            "version": "v1",
            "conventions": {
                "envelope": {"success": True, "data": "payload", "meta": "pagination/extra"},
                "auth": "Bearer <access_token>",
            },
            "endpoints": {
                "auth": [
                    "/api/auth/citizen/register/",
                    "/api/auth/citizen/login/",
                    "/api/auth/officer/login/",
                    "/api/auth/refresh/",
                    "/api/auth/logout/",
                    "/api/auth/password/forgot/",
                    "/api/auth/password/reset/",
                    "/api/auth/me/",
                ],
                "complaints": [
                    "/api/complaints/",
                    "/api/complaints/{id}/",
                    "/api/complaints/{id}/tracking/",
                    "/api/complaints/{id}/images/",
                    "/api/complaints/{id}/feedback/",
                ],
                "ai": [
                    "/api/ai/classify/",
                    "/api/ai/summarize/",
                    "/api/ai/route/",
                    "/api/ai/priority/",
                    "/api/ai/duplicates/",
                    "/api/ai/metrics/",
                ],
                "verification": [
                    "/api/verification/complaints/{id}/submit-evidence/",
                    "/api/verification/complaints/{id}/run/",
                    "/api/verification/complaints/{id}/decision/",
                ],
                "notifications": ["/api/notifications/", "/api/notifications/unread-count/"],
                "analytics": ["/api/analytics/overview/", "/api/analytics/trends/"],
                "health": ["/api/health/"],
            },
        }
    )
