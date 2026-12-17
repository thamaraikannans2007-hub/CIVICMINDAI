"""Authenticated delivery of private complaint photographs."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath

from django.http import HttpResponse
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from complaints.models import ComplaintImage
from core.evidence import user_can_view_evidence
from core.storage import open_evidence_file
from core.supabase_storage import EvidenceNotFound, EvidenceStorageError

logger = logging.getLogger("civicmind.storage")

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class EvidenceImageContentView(APIView):
    """Read the private object from storage after checking the caller's scope."""

    permission_classes = [IsAuthenticated]

    def get(self, request, image_id: int):
        image = (
            ComplaintImage.objects.select_related("complaint")
            .filter(pk=image_id)
            .first()
        )
        if image is None:
            raise NotFound("Evidence photograph not found.")
        if not user_can_view_evidence(request.user, image.complaint):
            raise PermissionDenied("You cannot view this complaint photograph.")

        try:
            with open_evidence_file(image.image) as stored_image:
                content = stored_image.read()
        except EvidenceNotFound as exc:
            raise NotFound("This photograph is missing from evidence storage.") from exc
        except EvidenceStorageError as exc:
            logger.warning("Could not read evidence image id=%s from storage", image.pk, exc_info=True)
            raise EvidenceFetchUnavailable() from exc
        except OSError as exc:
            logger.warning("Evidence image id=%s is unavailable", image.pk, exc_info=True)
            raise NotFound("This photograph is unavailable. Please upload it again.") from exc

        suffix = PurePosixPath(image.image.name or "").suffix.lower()
        response = HttpResponse(content, content_type=IMAGE_TYPES.get(suffix, "application/octet-stream"))
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class EvidenceFetchUnavailable(APIException):
    status_code = 503
    default_detail = "Evidence storage is temporarily unavailable. Please try again."
    default_code = "evidence_storage_unavailable"
