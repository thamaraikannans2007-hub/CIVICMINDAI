"""Assignment and routing history endpoints."""

from __future__ import annotations

from django.db.models import Count, Q
from rest_framework import filters
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from accounts.models import User
from assignments.models import ComplaintAssignment, RoutingHistory
from complaints.models import Complaint
from core.constants import ComplaintStatus, Role
from core.permissions import IsGovernmentStaff
from core.responses import ok


class AssignmentListView(ListAPIView):
    permission_classes = [IsAuthenticated, IsGovernmentStaff]
    filter_backends = [filters.OrderingFilter]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user
        queryset = ComplaintAssignment.objects.select_related(
            "complaint", "department", "officer", "assigned_by"
        )
        if user.role == Role.OFFICER:
            queryset = queryset.filter(
                Q(officer=user) | Q(department_id__in=user.scoped_department_ids())
            )
        elif user.role == Role.DEPARTMENT_ADMIN:
            queryset = queryset.filter(department_id__in=user.scoped_department_ids())
        complaint_id = self.request.query_params.get("complaint")
        if complaint_id:
            queryset = queryset.filter(complaint_id=complaint_id)
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()[:200]
        return ok(
            [
                {
                    "id": item.id,
                    "complaint_id": item.complaint.complaint_id,
                    "complaint_pk": item.complaint_id,
                    "department": item.department.name,
                    "officer": item.officer.display_name if item.officer else None,
                    "assigned_by": item.assigned_by.display_name if item.assigned_by else "AI routing",
                    "source": item.source,
                    "reason": item.reason,
                    "ai_confidence": item.ai_confidence,
                    "is_active": item.is_active,
                    "created_at": item.created_at,
                }
                for item in queryset
            ]
        )


class RoutingHistoryListView(ListAPIView):
    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def get_queryset(self):
        queryset = RoutingHistory.objects.select_related("complaint", "corrected_by")
        complaint_id = self.request.query_params.get("complaint")
        if complaint_id:
            queryset = queryset.filter(complaint_id=complaint_id)
        return queryset[:200]

    def list(self, request, *args, **kwargs):
        return ok(
            [
                {
                    "id": item.id,
                    "complaint_id": item.complaint.complaint_id,
                    "recommended_department": item.recommended_code,
                    "confidence": item.confidence,
                    "applied": item.applied,
                    "corrected_by": item.corrected_by.display_name if item.corrected_by else None,
                    "note": item.note,
                    "model_version": item.model_version,
                    "signals": item.signals,
                    "created_at": item.created_at,
                }
                for item in self.get_queryset()
            ]
        )


class OfficerWorkloadView(APIView):
    """Workload board used by administrators before assigning cases."""

    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def get(self, request):
        user = request.user
        queryset = User.objects.filter(
            role__in=[Role.OFFICER, Role.DEPARTMENT_ADMIN], is_active=True
        ).select_related("department")
        if user.role != Role.SUPER_ADMIN:
            department_ids = user.scoped_department_ids()
            queryset = queryset.filter(
                Q(department_id__in=department_ids) | Q(departments__in=department_ids)
            ).distinct()

        rows = []
        for officer in queryset:
            cases = Complaint.objects.filter(assigned_officer=officer)
            open_cases = cases.exclude(
                status__in=[ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED]
            )
            rows.append(
                {
                    "id": officer.id,
                    "officer_id": officer.officer_id,
                    "name": officer.display_name,
                    "email": officer.email,
                    "designation": officer.designation,
                    "department": officer.department.name if officer.department else None,
                    "department_id": officer.department_id,
                    "open_cases": open_cases.count(),
                    "high_priority": open_cases.filter(priority__in=["HIGH", "CRITICAL"]).count(),
                    "completed": cases.filter(status=ComplaintStatus.COMPLETED).count(),
                    "by_status": list(
                        cases.values("status").annotate(count=Count("id")).order_by("status")
                    ),
                }
            )
        rows.sort(key=lambda row: row["open_cases"], reverse=True)
        return ok(rows)
