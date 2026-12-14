"""Government officer management, profile and workload."""

from __future__ import annotations

from django.db.models import Count, Q
from rest_framework import filters
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from accounts.models import User
from accounts.serializers import OfficerCreateSerializer, UserSerializer
from audit_logs.services import record_audit
from core.constants import ComplaintStatus, Role
from core.permissions import IsDepartmentAdmin, IsSuperAdmin
from core.responses import ok
from departments.models import Department

OFFICER_ROLES = [Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN]


class OfficerViewSet(ModelViewSet):
    """Super Admin manages every account; department admins see their own team."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["full_name", "email", "officer_id", "designation"]
    ordering_fields = ["full_name", "date_joined", "officer_id"]
    ordering = ["full_name"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        queryset = User.objects.filter(role__in=OFFICER_ROLES).select_related("department")
        if user.role == Role.SUPER_ADMIN:
            pass
        elif user.role == Role.DEPARTMENT_ADMIN:
            department_ids = user.scoped_department_ids()
            queryset = queryset.filter(
                Q(department_id__in=department_ids) | Q(departments__in=department_ids)
            ).distinct()
        else:
            raise PermissionDenied("Only administrators can list officer accounts.")
        params = self.request.query_params
        if params.get("department"):
            queryset = queryset.filter(department_id=params["department"])
        if params.get("is_active") in ("true", "false"):
            queryset = queryset.filter(is_active=params["is_active"] == "true")
        return queryset.annotate(
            open_cases=Count(
                "assigned_complaints",
                filter=~Q(assigned_complaints__status__in=[ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED]),
                distinct=True,
            )
        )

    def get_permissions(self):
        if self.action in ("create", "partial_update", "update", "destroy", "set_status"):
            return [IsAuthenticated(), IsDepartmentAdmin()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == "create":
            return OfficerCreateSerializer
        return UserSerializer

    def create(self, request, *args, **kwargs):
        if request.user.role != Role.SUPER_ADMIN:
            raise PermissionDenied("Only the Super Admin can register government officers.")
        serializer = OfficerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        officer = serializer.save()
        record_audit(
            request,
            "OFFICER_CREATED",
            entity_type="User",
            entity_id=officer.id,
            metadata={"role": officer.role, "department": officer.department_id},
        )
        return ok(UserSerializer(officer).data, status_code=201)

    def partial_update(self, request, *args, **kwargs):
        officer = self.get_object()
        if request.user.role != Role.SUPER_ADMIN:
            if not request.user.can_access_department(officer.department_id):
                raise PermissionDenied("You can only manage officers in your own department.")
            if officer.role != Role.OFFICER:
                raise PermissionDenied("Only the Super Admin can change administrative roles.")
            allowed = {"full_name", "designation", "contact_phone", "is_active"}
            if set(request.data) - allowed:
                raise PermissionDenied(
                    "Department admins may only edit name, designation, contact number and account status."
                )
        if "role" in request.data and request.data["role"] == Role.SUPER_ADMIN:
            if request.user.role != Role.SUPER_ADMIN:
                raise PermissionDenied("Only the Super Admin can grant Super Admin access.")
        serializer = UserSerializer(officer, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if "department" in request.data and request.data["department"]:
            department = Department.objects.filter(pk=request.data["department"]).first()
            if department is None:
                raise ValidationError({"department": "Unknown department."})
            officer.department = department
        if "departments" in request.data:
            if request.user.role != Role.SUPER_ADMIN:
                raise PermissionDenied("Only the Super Admin can change department access.")
            requested_ids = {int(pk) for pk in (request.data.get("departments") or [])}
            departments = list(Department.objects.filter(pk__in=requested_ids, is_active=True))
            if len(departments) != len(requested_ids):
                raise ValidationError({"departments": "Choose active departments only."})
            officer.departments.set(departments)
        if "role" in request.data:
            officer.role = request.data["role"]
        serializer.save()
        record_audit(
            request,
            "OFFICER_UPDATED",
            entity_type="User",
            entity_id=officer.id,
            metadata={"fields": list(request.data.keys())},
        )
        return ok(UserSerializer(officer).data)

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        officer = self.get_object()
        if request.user.role not in (Role.SUPER_ADMIN, Role.DEPARTMENT_ADMIN):
            raise PermissionDenied("Administrator privileges are required.")
        is_active = request.data.get("is_active")
        if is_active is None:
            raise ValidationError({"is_active": "Provide true or false."})
        if officer.id == request.user.id:
            raise ValidationError({"is_active": "You cannot change your own account status."})
        officer.is_active = bool(is_active)
        officer.save(update_fields=["is_active", "updated_at"])
        record_audit(
            request,
            "OFFICER_STATUS_CHANGED",
            entity_type="User",
            entity_id=officer.id,
            metadata={"is_active": officer.is_active},
        )
        return ok(UserSerializer(officer).data)

    @action(detail=True, methods=["get"])
    def workload(self, request, pk=None):
        officer = self.get_object()
        cases = officer.assigned_complaints
        return ok(
            {
                "officer": officer.display_name,
                "officer_id": officer.officer_id,
                "open": cases.exclude(
                    status__in=[ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED]
                ).count(),
                "completed": cases.filter(status=ComplaintStatus.COMPLETED).count(),
                "high_priority": cases.filter(status__in=[ComplaintStatus.INVESTIGATION]).high_priority().count(),
                "by_status": list(cases.values("status").annotate(count=Count("id")).order_by("status")),
            }
        )
