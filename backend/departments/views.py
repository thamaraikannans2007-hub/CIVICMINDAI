from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from audit_logs.services import record_audit
from core.permissions import IsSuperAdmin
from departments.models import Department
from departments.serializers import DepartmentSerializer, DepartmentWriteSerializer


class DepartmentViewSet(ModelViewSet):
    """Read access for government staff; write access is Super Admin only."""

    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active", "code"]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "created_at"]
    lookup_field = "pk"

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return DepartmentWriteSerializer
        return DepartmentSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsSuperAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("active_only") == "true":
            queryset = queryset.filter(is_active=True)
        return queryset

    def perform_create(self, serializer):
        department = serializer.save()
        record_audit(
            self.request,
            "DEPARTMENT_CREATED",
            entity_type="Department",
            entity_id=department.id,
            metadata={"code": department.code},
        )

    def perform_update(self, serializer):
        department = serializer.save()
        record_audit(
            self.request,
            "DEPARTMENT_UPDATED",
            entity_type="Department",
            entity_id=department.id,
            metadata={"code": department.code, "is_active": department.is_active},
        )

    def perform_destroy(self, instance):
        # Departments are never deleted: complaints reference them forever.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        record_audit(
            self.request,
            "DEPARTMENT_DEACTIVATED",
            entity_type="Department",
            entity_id=instance.id,
        )
