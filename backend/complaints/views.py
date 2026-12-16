"""Complaint API: citizen submission/tracking and government case management."""

from __future__ import annotations

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from ai_services.models import DuplicateSuggestion
from ai_services.services import ComplaintAIService
from audit_logs.services import record_audit
from complaints import services as workflow
from complaints.models import CitizenFeedback, Complaint, ComplaintImage
from complaints.serializers import (
    CitizenFeedbackSerializer,
    ComplaintCreateSerializer,
    ComplaintDetailSerializer,
    ComplaintListSerializer,
    OfficerRemarkSerializer,
    build_tracking,
)
from complaints.validators import validate_upload
from core.constants import ComplaintStatus, ImageKind, NotificationType, Priority, Role
from core.evidence import evidence_upload_error
from core.responses import created, ok
from core.supabase_storage import EvidenceStorageError
from departments.models import Department
from notifications import services as notification_service

logger = logging.getLogger("civicmind.complaints")

SCOPE_FILTERS = {
    "pending": [ComplaintStatus.SUBMITTED, ComplaintStatus.AI_PROCESSED, ComplaintStatus.DEPARTMENT_ASSIGNED],
    "assigned": [ComplaintStatus.OFFICER_ASSIGNED, ComplaintStatus.ACCEPTED],
    "in-progress": [ComplaintStatus.INVESTIGATION, ComplaintStatus.ADDITIONAL_WORK_REQUESTED],
    "investigation": [ComplaintStatus.INVESTIGATION, ComplaintStatus.ADDITIONAL_WORK_REQUESTED],
    "verification": [ComplaintStatus.RESOLUTION_SUBMITTED, ComplaintStatus.AI_VERIFIED],
    "completed": [ComplaintStatus.COMPLETED],
    "rejected": [ComplaintStatus.REJECTED],
}


class ComplaintViewSet(ModelViewSet):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "priority", "category", "department", "assigned_officer"]
    search_fields = ["complaint_id", "title", "description", "location_text", "ward", "address"]
    ordering_fields = ["created_at", "updated_at", "priority", "status", "completed_at"]
    ordering = ["-created_at"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = (
            Complaint.objects.for_user(self.request.user)
            .select_related("citizen", "department", "assigned_officer", "recommended_department", "approved_by")
            .prefetch_related("images", "history", "verification_runs")
        )
        params = self.request.query_params
        scope = params.get("scope")
        if scope in SCOPE_FILTERS:
            queryset = queryset.filter(status__in=SCOPE_FILTERS[scope])
        if params.get("priority_in"):
            queryset = queryset.filter(priority__in=params["priority_in"].split(","))
        if params.get("unassigned") == "true":
            queryset = queryset.filter(assigned_officer__isnull=True)
        if params.get("high_priority") == "true":
            queryset = queryset.high_priority()
        if params.get("date_from"):
            queryset = queryset.filter(created_at__date__gte=params["date_from"])
        if params.get("date_to"):
            queryset = queryset.filter(created_at__date__lte=params["date_to"])
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return ComplaintCreateSerializer
        if self.action == "list":
            return ComplaintListSerializer
        return ComplaintDetailSerializer

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "request": self.request}

    # ------------------------------------------------------------------ #
    # Submission
    # ------------------------------------------------------------------ #
    def create(self, request, *args, **kwargs):
        if request.user.role != Role.CITIZEN:
            raise PermissionDenied("Only citizen accounts can submit complaints.")
        serializer = ComplaintCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        idempotency_key = (
            request.headers.get("X-Idempotency-Key")
            or request.data.get("idempotency_key")
            or ""
        )[:64]
        if idempotency_key:
            existing = Complaint.objects.filter(
                citizen=request.user, idempotency_key=idempotency_key
            ).first()
            if existing is not None:
                logger.info("Idempotent replay for %s", existing.complaint_id)
                return ok(
                    ComplaintDetailSerializer(existing, context={"request": request}).data,
                    meta={"replayed": True},
                )

        files = request.FILES.getlist("images") or request.FILES.getlist("images[]")
        if len(files) > 6:
            raise ValidationError({"images": "Upload at most 6 photographs per complaint."})
        validated = []
        for uploaded in files:
            try:
                validated.append((uploaded, validate_upload(uploaded)))
            except DjangoValidationError as exc:
                raise ValidationError({"images": list(exc.messages)}) from exc

        with transaction.atomic():
            complaint = Complaint.objects.create(
                citizen=request.user,
                idempotency_key=idempotency_key,
                status=ComplaintStatus.SUBMITTED,
                **serializer.validated_data,
            )
            for uploaded, meta in validated:
                try:
                    ComplaintImage.objects.create(
                        complaint=complaint,
                        kind=ImageKind.CITIZEN,
                        image=uploaded,
                        uploaded_by=request.user,
                        sha256=meta["sha256"],
                        size_bytes=meta["size_bytes"],
                        content_type=meta["content_type"],
                        width=meta["width"],
                        height=meta["height"],
                    )
                except EvidenceStorageError as exc:
                    # The atomic block rolls the complaint back: a complaint is
                    # never saved without the photographs the citizen attached.
                    raise ValidationError(
                        {"images": evidence_upload_error(exc, "the complaint photographs")}
                    ) from exc
            complaint.record_status(
                ComplaintStatus.SUBMITTED,
                actor=request.user,
                note="Complaint submitted by the citizen.",
            )

        record_audit(
            request,
            "COMPLAINT_SUBMITTED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={"images": len(validated), "category": complaint.category},
        )
        notification_service.notify_citizen(
            complaint,
            NotificationType.COMPLAINT_SUBMITTED,
            f"Complaint {complaint.complaint_id} registered",
            "We have received your complaint and our AI is reviewing it now.",
        )

        try:
            ComplaintAIService.process(complaint, request=request)
        except Exception:  # noqa: BLE001 - submission must still succeed
            logger.exception("AI processing failed during submission for %s", complaint.complaint_id)
            complaint.ai_error = "AI processing failed; manual routing required."
            complaint.save(update_fields=["ai_error", "updated_at"])

        complaint.refresh_from_db()
        return created(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    # ------------------------------------------------------------------ #
    # Reads
    # ------------------------------------------------------------------ #
    def retrieve(self, request, *args, **kwargs):
        complaint = self.get_object()
        record_audit(
            request,
            "COMPLAINT_VIEWED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
        )
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @action(detail=True, methods=["get"])
    def tracking(self, request, pk=None):
        complaint = self.get_object()
        return ok(build_tracking(complaint))

    # ------------------------------------------------------------------ #
    # Citizen actions
    # ------------------------------------------------------------------ #
    @action(detail=True, methods=["get", "post"], parser_classes=[MultiPartParser, FormParser, JSONParser])
    def images(self, request, pk=None):
        complaint = self.get_object()
        from image_verification.serializers import ComplaintImageSerializer

        if request.method == "GET":
            return ok(ComplaintImageSerializer(complaint.images.all(), many=True, context={"request": request}).data)

        if request.user.role != Role.CITIZEN or complaint.citizen_id != request.user.id:
            raise PermissionDenied("Only the complaint owner can add photographs.")
        if complaint.status in (ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED):
            raise ValidationError({"detail": "Closed complaints cannot accept new photographs."})
        files = request.FILES.getlist("images") or request.FILES.getlist("images[]")
        if not files:
            raise ValidationError({"images": "Select at least one image."})
        if complaint.images.filter(kind=ImageKind.CITIZEN).count() + len(files) > 8:
            raise ValidationError({"images": "A complaint can hold at most 8 citizen photographs."})

        saved = []
        for uploaded in files:
            try:
                meta = validate_upload(uploaded)
            except DjangoValidationError as exc:
                raise ValidationError({"images": list(exc.messages)}) from exc
            try:
                saved.append(
                    ComplaintImage.objects.create(
                        complaint=complaint,
                        kind=ImageKind.CITIZEN,
                        image=uploaded,
                        uploaded_by=request.user,
                        caption=request.data.get("caption", "")[:200],
                        sha256=meta["sha256"],
                        size_bytes=meta["size_bytes"],
                        content_type=meta["content_type"],
                        width=meta["width"],
                        height=meta["height"],
                    )
                )
            except EvidenceStorageError as exc:
                raise ValidationError(
                    {"images": evidence_upload_error(exc, "the additional photographs")}
                ) from exc
        record_audit(
            request,
            "COMPLAINT_IMAGES_ADDED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={"count": len(saved)},
        )
        return created(
            ComplaintImageSerializer(saved, many=True, context={"request": request}).data
        )

    @action(detail=True, methods=["post"])
    def feedback(self, request, pk=None):
        complaint = self.get_object()
        if request.user.role != Role.CITIZEN:
            raise PermissionDenied("Only citizens can submit feedback.")
        satisfied = request.data.get("satisfied")
        if satisfied is None:
            raise ValidationError({"satisfied": "Tell us whether the issue was resolved."})
        reopen = bool(request.data.get("reopen", False))
        feedback = workflow.record_feedback(
            complaint,
            citizen=request.user,
            satisfied=bool(satisfied),
            message=str(request.data.get("message", ""))[:2000],
            reopen=reopen,
            request=request,
        )
        complaint.refresh_from_db()
        return created(
            {
                "feedback": CitizenFeedbackSerializer(feedback).data,
                "complaint_status": complaint.status,
            }
        )

    # ------------------------------------------------------------------ #
    # Government actions
    # ------------------------------------------------------------------ #
    def _require_officer(self, complaint):
        user = self.request.user
        if user.role not in (Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN):
            raise PermissionDenied("A government officer account is required.")
        if user.role != Role.SUPER_ADMIN and not user.can_access_department(complaint.department_id):
            raise PermissionDenied("This complaint belongs to another department.")
        return user

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        complaint = self.get_object()
        officer = self._require_officer(complaint)
        workflow.accept_complaint(complaint, officer=officer, request=request)
        complaint.refresh_from_db()
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def investigate(self, request, pk=None):
        complaint = self.get_object()
        officer = self._require_officer(complaint)
        workflow.start_investigation(
            complaint, officer=officer, note=str(request.data.get("note", ""))[:500], request=request
        )
        complaint.refresh_from_db()
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="remarks")
    def add_remark(self, request, pk=None):
        complaint = self.get_object()
        officer = self._require_officer(complaint)
        remark = workflow.add_remark(
            complaint,
            officer=officer,
            body=str(request.data.get("body", "")),
            is_internal=bool(request.data.get("is_internal", True)),
        )
        return created(OfficerRemarkSerializer(remark).data)

    @action(detail=True, methods=["post"], url_path="request-work")
    def request_work(self, request, pk=None):
        complaint = self.get_object()
        officer = self._require_officer(complaint)
        workflow.request_additional_work(
            complaint, officer=officer, note=str(request.data.get("note", "")), request=request
        )
        complaint.refresh_from_db()
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        complaint = self.get_object()
        officer = self._require_officer(complaint)
        workflow.approve_resolution(
            complaint, officer=officer, note=str(request.data.get("note", ""))[:500], request=request
        )
        complaint.refresh_from_db()
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        complaint = self.get_object()
        actor = self._require_officer(complaint)
        if actor.role == Role.OFFICER and complaint.assigned_officer_id != actor.id:
            raise PermissionDenied("Only the assigned officer or an administrator can reject this complaint.")
        workflow.reject_complaint(
            complaint, actor=actor, reason=str(request.data.get("reason", "")), request=request
        )
        complaint.refresh_from_db()
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def reassign(self, request, pk=None):
        """Manual department/officer assignment and routing correction."""
        complaint = self.get_object()
        actor = self.request.user
        if actor.role not in (Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN):
            raise PermissionDenied("Only department administrators can reassign complaints.")
        department_id = request.data.get("department")
        officer_id = request.data.get("officer")
        reason = str(request.data.get("reason", ""))[:255]

        department = complaint.department
        if department_id:
            department = Department.objects.filter(pk=department_id, is_active=True).first()
            if department is None:
                raise ValidationError({"department": "Select an active department."})
            if actor.role == Role.DEPARTMENT_ADMIN and department.id != actor.department_id:
                raise PermissionDenied("You can only reassign within your own department.")
            if complaint.department_id != department.id:
                workflow.assign_department(
                    complaint,
                    department,
                    actor=actor,
                    source="REASSIGNMENT",
                    reason=reason or "Manual department correction",
                    request=request,
                )
                from assignments.models import RoutingHistory

                RoutingHistory.objects.create(
                    complaint=complaint,
                    recommended_code=department.code,
                    confidence=1.0,
                    applied=True,
                    corrected_by=actor,
                    note=reason or "Manual routing correction",
                    model_version="manual",
                )

        if officer_id:
            from accounts.models import User

            officer = User.objects.filter(pk=officer_id, is_active=True).first()
            if officer is None or officer.role == Role.CITIZEN:
                raise ValidationError({"officer": "Select an active government officer."})
            workflow.assign_officer(
                complaint, officer, actor=actor, reason=reason or "Manual assignment", request=request
            )

        complaint.refresh_from_db()
        record_audit(
            request,
            "COMPLAINT_REASSIGNED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={"department": complaint.department_id, "officer": complaint.assigned_officer_id},
        )
        return ok(ComplaintDetailSerializer(complaint, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="rerun-ai")
    def rerun_ai(self, request, pk=None):
        complaint = self.get_object()
        if request.user.role not in (Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN):
            raise PermissionDenied("Only administrators can re-run AI processing.")
        result = ComplaintAIService.process(complaint, request=request)
        complaint.refresh_from_db()
        return ok({"ai": result, "complaint": ComplaintDetailSerializer(complaint, context={"request": request}).data})

    @action(detail=True, methods=["get"], url_path="duplicates")
    def duplicates(self, request, pk=None):
        complaint = self.get_object()
        if request.user.role == Role.CITIZEN:
            raise PermissionDenied("Duplicate review is a government function.")
        from complaints.serializers import DuplicateSuggestionSerializer

        queryset = DuplicateSuggestion.objects.filter(complaint=complaint).select_related("candidate")
        return ok(DuplicateSuggestionSerializer(queryset, many=True).data)

    @action(detail=True, methods=["post"], url_path="duplicates/review")
    def review_duplicate(self, request, pk=None):
        complaint = self.get_object()
        if request.user.role not in (Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN):
            raise PermissionDenied("Only government staff can review duplicates.")
        suggestion_id = request.data.get("suggestion")
        decision = request.data.get("status")
        if decision not in ("CONFIRMED", "DISMISSED"):
            raise ValidationError({"status": "Choose CONFIRMED or DISMISSED."})
        suggestion = DuplicateSuggestion.objects.filter(pk=suggestion_id, complaint=complaint).first()
        if suggestion is None:
            raise ValidationError({"suggestion": "Duplicate suggestion not found for this complaint."})
        from ai_services.duplicates import DuplicateService

        DuplicateService().review(
            suggestion, status=decision, reviewer=request.user, note=str(request.data.get("note", ""))
        )
        record_audit(
            request,
            "DUPLICATE_REVIEWED",
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={"suggestion": suggestion_id, "decision": decision},
        )
        return ok({"id": suggestion.id, "status": suggestion.status})

    # ------------------------------------------------------------------ #
    # Dashboard aggregates
    # ------------------------------------------------------------------ #
    @action(detail=False, methods=["get"])
    def stats(self, request):
        queryset = Complaint.objects.for_user(request.user)
        counts = queryset.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(status__in=SCOPE_FILTERS["pending"])),
            assigned=Count("id", filter=Q(status__in=SCOPE_FILTERS["assigned"])),
            in_progress=Count("id", filter=Q(status__in=SCOPE_FILTERS["in-progress"])),
            verification=Count("id", filter=Q(status__in=SCOPE_FILTERS["verification"])),
            completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
            rejected=Count("id", filter=Q(status=ComplaintStatus.REJECTED)),
            high_priority=Count("id", filter=Q(priority__in=[Priority.HIGH, Priority.CRITICAL])),
            critical=Count("id", filter=Q(priority=Priority.CRITICAL)),
            reopened=Count("id", filter=Q(reopened_count__gt=0)),
        )
        recent = (
            queryset.select_related("department")
            .order_by("-updated_at")[:6]
        )
        return ok(
            {
                **counts,
                "recent": ComplaintListSerializer(recent, many=True, context={"request": request}).data,
                "by_status": list(queryset.values("status").annotate(count=Count("id")).order_by("status")),
                "by_priority": list(queryset.values("priority").annotate(count=Count("id")).order_by("priority")),
                "by_category": list(
                    queryset.values("category").annotate(count=Count("id")).order_by("-count")[:10]
                ),
            }
        )

    @action(detail=False, methods=["get"], url_path="recent-activity")
    def recent_activity(self, request):
        from complaints.models import ComplaintStatusHistory

        queryset = ComplaintStatusHistory.objects.filter(
            complaint__in=Complaint.objects.for_user(request.user)
        ).select_related("complaint", "actor")[:15]
        return ok(
            [
                {
                    "complaint_id": entry.complaint.complaint_id,
                    "complaint_pk": entry.complaint_id,
                    "title": entry.complaint.title,
                    "status": entry.to_status,
                    "status_label": entry.get_to_status_display(),
                    "note": entry.note,
                    "actor": entry.actor.display_name if entry.actor else "Civic Mind AI",
                    "at": entry.created_at,
                }
                for entry in queryset
            ]
        )
