"""Authorised, temporary access to complaint evidence photographs.

The bucket is private, so a URL only exists after Django has checked the caller
and asked Supabase to sign a link. This module is the single place where that
happens, so the rule set cannot drift between serializers.
"""

from __future__ import annotations

import logging

from django.urls import reverse

from core.constants import Role
from core.supabase_storage import EvidenceNotFound, EvidenceStorageError

logger = logging.getLogger("civicmind.storage")

#: Key used to memoise complaint lookups for the lifetime of one API response.
COMPLAINT_CACHE_KEY = "_evidence_complaints"


def user_can_view_evidence(user, complaint) -> bool:
    """Citizens see their own evidence; staff see their authorised scope."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if complaint is None:
        return False
    role = getattr(user, "role", None)
    if role == Role.SUPER_ADMIN:
        # Super Admin audits the whole system.
        return True
    if role == Role.CITIZEN:
        return complaint.citizen_id == user.id
    if role == Role.DEPARTMENT_ADMIN:
        return bool(user.can_access_department(complaint.department_id))
    if role == Role.OFFICER:
        if complaint.assigned_officer_id == user.id:
            return True
        return bool(user.can_access_department(complaint.department_id))
    return False


def evidence_complaint(image, context: dict):
    """Return (and memoise per response) the complaint an image belongs to."""
    complaint_id = getattr(image, "complaint_id", None)
    if complaint_id is None:
        return getattr(image, "complaint", None)
    cache = context.setdefault(COMPLAINT_CACHE_KEY, {})
    if complaint_id not in cache:
        from complaints.models import Complaint

        cache[complaint_id] = Complaint.objects.filter(pk=complaint_id).first()
    return cache[complaint_id]


def signed_evidence_url(image_field, *, request=None) -> str | None:
    """Temporary signed URL for an ``ImageField``, or ``None`` when unavailable.

    A missing object, an expired storage credential or a network failure must
    never break a complaint page: the photograph is reported as unavailable and
    the rest of the record is still returned.
    """
    if not image_field:
        return None
    name = getattr(image_field, "name", "") or ""
    if not name:
        return None
    try:
        url = image_field.url
    except EvidenceNotFound as exc:
        logger.warning("Evidence object is missing from storage: %s (%s)", name, exc)
        return None
    except EvidenceStorageError as exc:
        logger.warning("Could not sign an evidence URL for %s: %s", name, exc)
        return None
    except (NotImplementedError, ValueError, OSError) as exc:
        logger.warning("Evidence file is unavailable: %s (%s)", name, exc)
        return None
    if not url:
        return None
    if request is not None and url.startswith("/"):
        return request.build_absolute_uri(url)
    return url


def image_url_for_request(image, context: dict) -> str | None:
    """Signed URL for a ``ComplaintImage``, only when the caller may see it."""
    if image is None or not getattr(image, "image", None):
        return None
    request = context.get("request")
    user = getattr(request, "user", None) if request is not None else None
    if not user_can_view_evidence(user, evidence_complaint(image, context)):
        return None
    return signed_evidence_url(image.image, request=request)


def image_content_url_for_request(image, context: dict) -> str | None:
    """Authenticated API endpoint used by the app to load image bytes."""
    if image is None or not getattr(image, "image", None):
        return None
    request = context.get("request")
    user = getattr(request, "user", None) if request is not None else None
    if not user_can_view_evidence(user, evidence_complaint(image, context)):
        return None
    if request is None:
        return None
    path = reverse("evidence-image-content", kwargs={"image_id": image.pk})
    return request.build_absolute_uri(path)


def evidence_upload_error(exc: EvidenceStorageError, what: str = "the photographs") -> str:
    """Short, non-leaking message for a failed upload."""
    logger.exception("Evidence storage failure while uploading %s", what)
    return f"{what.capitalize()} could not be stored. Please try again. ({exc})"
