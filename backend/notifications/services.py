"""Notification creation + real-time delivery."""

from __future__ import annotations

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

from core.constants import NotificationType, Role
from notifications.models import Notification

logger = logging.getLogger("civicmind.notifications")


def group_name(user_id) -> str:
    return f"notifications_user_{user_id}"


def _push(notification: Notification) -> None:
    """Best-effort WebSocket push; the database row is the source of truth."""
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            group_name(notification.recipient_id),
            {
                "type": "notification.message",
                "payload": {
                    "id": notification.id,
                    "type": notification.notification_type,
                    "title": notification.title,
                    "message": notification.message,
                    "complaint_id": notification.complaint_id,
                    "complaint_code": getattr(notification.complaint, "complaint_id", None),
                    "action_url": notification.action_url,
                    "is_read": notification.is_read,
                    "created_at": notification.created_at.isoformat(),
                },
            },
        )
        Notification.objects.filter(pk=notification.pk).update(delivered_at=timezone.now())
    except Exception:  # noqa: BLE001
        logger.warning("Real-time push failed for notification %s", notification.pk, exc_info=True)


def notify(
    recipient,
    notification_type: str,
    title: str,
    message: str,
    *,
    complaint=None,
    action_url: str = "",
    metadata: dict | None = None,
) -> Notification | None:
    if recipient is None:
        return None
    notification = Notification.objects.create(
        recipient=recipient,
        recipient_role=getattr(recipient, "role", "") or "",
        notification_type=notification_type,
        title=title[:160],
        message=message,
        complaint=complaint,
        action_url=action_url,
        metadata=metadata or {},
    )
    _push(notification)
    return notification


def notify_citizen(complaint, notification_type, title, message, **kwargs):
    action_url = kwargs.pop("action_url", f"/citizen/complaints/{complaint.pk}")
    return notify(
        complaint.citizen,
        notification_type,
        title,
        message,
        complaint=complaint,
        action_url=action_url,
        **kwargs,
    )


def notify_officer(officer, complaint, notification_type, title, message, **kwargs):
    action_url = kwargs.pop("action_url", f"/admin/complaints/{complaint.pk}")
    return notify(
        officer,
        notification_type,
        title,
        message,
        complaint=complaint,
        action_url=action_url,
        **kwargs,
    )


def notify_department(department, notification_type, title, message, *, complaint=None, exclude_user_id=None):
    """Fan out to every active officer (and department admins) of a department."""
    if department is None:
        return []
    from accounts.models import User

    recipients = User.objects.filter(
        department=department,
        is_active=True,
        role__in=[Role.OFFICER, Role.DEPARTMENT_ADMIN],
    ).exclude(pk=exclude_user_id)
    created = []
    for recipient in recipients:
        created.append(
            notify(
                recipient,
                notification_type,
                title,
                message,
                complaint=complaint,
                action_url=f"/admin/complaints/{complaint.pk}" if complaint else "/admin/notifications",
            )
        )
    return created


def notify_super_admins(notification_type, title, message, *, complaint=None):
    from accounts.models import User

    return [
        notify(admin, notification_type, title, message, complaint=complaint, action_url="/admin/super/audit")
        for admin in User.objects.filter(role=Role.SUPER_ADMIN, is_active=True)
    ]


def unread_count(user) -> int:
    return Notification.objects.filter(recipient=user, is_read=False).count()


def mark_all_read(user) -> int:
    return Notification.objects.filter(recipient=user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
