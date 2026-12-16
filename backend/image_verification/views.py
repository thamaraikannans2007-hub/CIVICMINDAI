"""Resolution evidence upload, AI verification and officer decisions."""

from __future__ import annotations

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from audit_logs.services import record_audit
from complaints import services as complaint_services
from complaints.models import Complaint, ComplaintImage
from complaints.validators import validate_upload
from core.constants import ImageKind, Role
from core.evidence import evidence_upload_error
from core.permissions import IsGovernmentStaff
from core.responses import created, ok
from core.supabase_storage import EvidenceStorageError
from image_verification.models import ResolutionEvidence, VerificationRun
from image_verification.pipeline import VerificationService
from image_verification.serializers import (
    ResolutionEvidenceSerializer,
    SubmitEvidenceSerializer,
    VerificationDecisionSerializer,
    VerificationRunSerializer,
)

logger = logging.getLogger("civicmind.verification")


def _scoped_complaint(request, pk: int) -> Complaint:
    """Government staff may only touch complaints inside their scope."""
    complaint = Complaint.objects.filter(pk=pk).first()
    if complaint is None:
        raise ValidationError({"detail": "Complaint not found."})
    user = request.user
    if user.role == Role.SUPER_ADMIN:
        return complaint
    if user.role in (Role.DEPARTMENT_ADMIN, Role.OFFICER):
        if complaint.assigned_officer_id == user.id or user.can_access_department(complaint.department_id):
            return complaint
    raise PermissionDenied("This complaint is outside your department's scope.")


class SubmitEvidenceView(APIView):
    """Officer uploads before/after evidence + a resolution description."""

    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def post(self, request, pk: int):
        complaint = _scoped_complaint(request, pk)
        serializer = SubmitEvidenceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        files = request.FILES.getlist("images") or request.FILES.getlist("images[]")
        if not files:
            raise ValidationError({"images": "Upload at least one resolution photograph."})
        if len(files) > 6:
            raise ValidationError({"images": "A maximum of 6 resolution photographs can be uploaded."})

        validated = []
        for uploaded in files:
            try:
                validated.append((uploaded, validate_upload(uploaded)))
            except DjangoValidationError as exc:
                raise ValidationError({"images": list(exc.messages)}) from exc

        try:
            with transaction.atomic():
                images = [
                    ComplaintImage.objects.create(
                        complaint=complaint,
                        kind=ImageKind.RESOLUTION,
                        image=uploaded,
                        caption=(
                            serializer.validated_data["captions"][index]
                            if index < len(serializer.validated_data.get("captions", []))
                            else ""
                        ),
                        uploaded_by=request.user,
                        sha256=meta["sha256"],
                        size_bytes=meta["size_bytes"],
                        content_type=meta["content_type"],
                        width=meta["width"],
                        height=meta["height"],
                    )
                    for index, (uploaded, meta) in enumerate(validated)
                ]
                evidence = ResolutionEvidence.objects.create(
                    complaint=complaint,
                    officer=request.user,
                    description=serializer.validated_data["resolution_description"],
                )
                evidence.images.set(images)
                complaint_services.submit_resolution(
                    complaint,
                    officer=request.user,
                    description=serializer.validated_data["resolution_description"],
                    images=images,
                    request=request,
                )
        except EvidenceStorageError as exc:
            # Nothing is persisted: the complaint keeps its previous status and
            # the officer can retry the upload once storage is reachable again.
            raise ValidationError(
                {"images": evidence_upload_error(exc, "the resolution photographs")}
            ) from exc

        record_audit(
            request,
            "RESOLUTION_EVIDENCE_UPLOADED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={"images": len(images)},
        )
        return created(
            {
                "evidence": ResolutionEvidenceSerializer(evidence, context={"request": request}).data,
                "complaint_status": complaint.status,
            }
        )


class RunVerificationView(APIView):
    """Run (or re-run) the AI before/after comparison."""

    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def post(self, request, pk: int):
        complaint = _scoped_complaint(request, pk)
        evidence = complaint.resolution_submissions.order_by("-submitted_at").first()
        if complaint.resolution_submitted_at is None:
            raise ValidationError(
                {"detail": "Upload resolution evidence before running AI verification."}
            )
        try:
            run = VerificationService.verify(complaint, evidence=evidence, request=request)
        except (ValueError, RuntimeError) as exc:
            raise ValidationError({"detail": str(exc)}) from exc

        if complaint.status == "RESOLUTION_SUBMITTED":
            complaint_services.transition(
                complaint,
                "AI_VERIFIED",
                actor=request.user,
                note=f"AI verification: {run.get_status_display()} ({run.confidence:.0%}).",
                notify=False,
                request=request,
            )
        return created(VerificationRunSerializer(run, context={"request": request}).data)


class VerificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk: int):
        complaint = Complaint.objects.filter(pk=pk).first()
        if complaint is None:
            raise ValidationError({"detail": "Complaint not found."})
        if request.user.role == Role.CITIZEN and complaint.citizen_id != request.user.id:
            raise PermissionDenied("You can only view your own complaints.")
        if request.user.is_government:
            _scoped_complaint(request, pk)
        runs = complaint.verification_runs.select_related("before_image", "after_image", "reviewed_by")
        return ok(VerificationRunSerializer(runs, many=True, context={"request": request}).data)


class VerificationDecisionView(APIView):
    """Officer keeps final authority: approve, request more work, or reject."""

    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def post(self, request, pk: int):
        complaint = _scoped_complaint(request, pk)
        serializer = VerificationDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        note = serializer.validated_data.get("note", "")

        run = complaint.verification_runs.order_by("-created_at").first()
        if run is None:
            raise ValidationError({"detail": "Run AI verification before making a decision."})

        if decision == "APPROVE":
            try:
                complaint_services.approve_resolution(
                    complaint, officer=request.user, note=note, request=request
                )
            except Exception as exc:  # noqa: BLE001 - surface workflow errors as 400/409
                raise ValidationError({"detail": str(exc)}) from exc
        elif decision == "ADDITIONAL_WORK":
            complaint_services.request_additional_work(
                complaint, officer=request.user, note=note, request=request
            )
            run.decision = VerificationRun.Decision.ADDITIONAL_WORK
            run.reviewed_by = request.user
            run.reviewed_at = __import__("django.utils.timezone", fromlist=["now"]).now()
            run.review_note = note[:500]
            run.save(update_fields=["decision", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        else:
            complaint_services.reject_complaint(
                complaint, actor=request.user, reason=note, request=request
            )
            run.decision = VerificationRun.Decision.REJECTED
            run.reviewed_by = request.user
            run.reviewed_at = __import__("django.utils.timezone", fromlist=["now"]).now()
            run.review_note = note[:500]
            run.save(update_fields=["decision", "reviewed_by", "reviewed_at", "review_note", "updated_at"])

        complaint.refresh_from_db()
        return ok(
            {
                "complaint_status": complaint.status,
                "verification": VerificationRunSerializer(run, context={"request": request}).data,
            }
        )


class VerificationModelView(APIView):
    """Model card for the verification pipeline (used by the admin UI)."""

    permission_classes = [IsAuthenticated, IsGovernmentStaff]

    def get(self, request):
        return ok(VerificationService.describe_model())
