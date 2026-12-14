"""Audit logging service used across apps."""

from __future__ import annotations

import logging

from audit_logs.models import AuditLog
from core.utils import client_ip

logger = logging.getLogger("civicmind.audit")


def record_audit(
    request=None,
    action: str = "",
    *,
    user=None,
    entity_type: str = "",
    entity_id=None,
    metadata: dict | None = None,
) -> AuditLog | None:
    """Persist an audit entry. Never raises: auditing must not break a request."""
    try:
        actor = user if user is not None else getattr(request, "user", None)
        if actor is not None and not getattr(actor, "is_authenticated", False):
            actor = None
        entry = AuditLog.objects.create(
            actor=actor,
            actor_email=getattr(actor, "email", "") or "",
            actor_role=getattr(actor, "role", "") or "",
            action=action[:64],
            entity_type=entity_type[:64],
            entity_id=str(entity_id)[:64] if entity_id is not None else "",
            metadata=metadata or {},
            ip_address=(client_ip(request) or None) if request is not None else None,
            request_id=getattr(request, "request_id", "") if request is not None else "",
        )
        return entry
    except Exception:  # noqa: BLE001
        logger.exception("Failed to record audit action=%s", action)
        return None
