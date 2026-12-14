from rest_framework import filters
from rest_framework.generics import ListAPIView

from audit_logs.models import AuditLog
from audit_logs.serializers import AuditLogSerializer
from core.permissions import IsSuperAdmin


class AuditLogListView(ListAPIView):
    """System-wide audit trail, restricted to the Super Admin."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsSuperAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["action", "actor_email", "entity_type", "entity_id"]
    ordering_fields = ["created_at", "action"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = AuditLog.objects.select_related("actor").all()
        action = self.request.query_params.get("action")
        entity_type = self.request.query_params.get("entity_type")
        if action:
            queryset = queryset.filter(action=action)
        if entity_type:
            queryset = queryset.filter(entity_type=entity_type)
        return queryset
