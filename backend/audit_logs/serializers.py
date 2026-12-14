from rest_framework import serializers

from audit_logs.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = (
            "id",
            "actor_email",
            "actor_role",
            "action",
            "entity_type",
            "entity_id",
            "metadata",
            "ip_address",
            "request_id",
            "created_at",
        )
        read_only_fields = fields
