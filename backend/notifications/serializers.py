from rest_framework import serializers

from notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    complaint_code = serializers.CharField(source="complaint.complaint_id", read_only=True, default=None)
    type_label = serializers.CharField(source="get_notification_type_display", read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "notification_type",
            "type_label",
            "title",
            "message",
            "complaint",
            "complaint_code",
            "action_url",
            "metadata",
            "is_read",
            "read_at",
            "created_at",
        )
        read_only_fields = fields
