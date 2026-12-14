"""Citizen profile and dashboard summary."""

from __future__ import annotations

from django.db.models import Count, Q
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from accounts.serializers import ProfileUpdateSerializer, UserSerializer
from audit_logs.services import record_audit
from complaints.models import Complaint, ComplaintStatusHistory
from core.constants import ComplaintStatus
from core.permissions import IsCitizen
from core.responses import ok
from notifications.models import Notification


class CitizenProfileView(APIView):
    permission_classes = [IsAuthenticated, IsCitizen]

    def get(self, request):
        return ok(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(request, "CITIZEN_PROFILE_UPDATED", entity_type="User", entity_id=request.user.id)
        return ok(UserSerializer(request.user).data)


class CitizenDashboardView(APIView):
    """Overview cards + recent activity, computed from the database."""

    permission_classes = [IsAuthenticated, IsCitizen]

    def get(self, request):
        complaints = Complaint.objects.filter(citizen=request.user)
        counts = complaints.aggregate(
            total=Count("id"),
            pending=Count(
                "id",
                filter=Q(
                    status__in=[
                        ComplaintStatus.SUBMITTED,
                        ComplaintStatus.AI_PROCESSED,
                        ComplaintStatus.DEPARTMENT_ASSIGNED,
                        ComplaintStatus.OFFICER_ASSIGNED,
                        ComplaintStatus.ACCEPTED,
                    ]
                ),
            ),
            in_progress=Count(
                "id",
                filter=Q(
                    status__in=[
                        ComplaintStatus.INVESTIGATION,
                        ComplaintStatus.RESOLUTION_SUBMITTED,
                        ComplaintStatus.AI_VERIFIED,
                        ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
                    ]
                ),
            ),
            resolved=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
            reopened=Count("id", filter=Q(reopened_count__gt=0)),
        )
        activity = (
            ComplaintStatusHistory.objects.filter(complaint__citizen=request.user)
            .select_related("complaint")
            .order_by("-created_at")[:10]
        )
        recent_complaints = complaints.select_related("department", "assigned_officer").order_by("-created_at")[:5]
        from complaints.serializers import ComplaintListSerializer

        return ok(
            {
                **counts,
                "unread_notifications": Notification.objects.filter(
                    recipient=request.user, is_read=False
                ).count(),
                "recent_complaints": ComplaintListSerializer(
                    recent_complaints, many=True, context={"request": request}
                ).data,
                "recent_activity": [
                    {
                        "complaint_pk": entry.complaint_id,
                        "complaint_id": entry.complaint.complaint_id,
                        "title": entry.complaint.title,
                        "status": entry.to_status,
                        "status_label": entry.get_to_status_display(),
                        "note": entry.note,
                        "at": entry.created_at,
                    }
                    for entry in activity
                ],
            }
        )
