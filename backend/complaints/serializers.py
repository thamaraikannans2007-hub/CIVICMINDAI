"""Complaint serializers: citizen views, officer views, tracking timeline."""

from __future__ import annotations

from django.utils import timezone
from rest_framework import serializers

from complaints.models import (
    CitizenFeedback,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    OfficerRemark,
)
from core.constants import (
    TRACKING_STAGES,
    ComplaintCategory,
    ComplaintStatus,
    Priority,
)
from core.evidence import image_content_url_for_request, signed_evidence_url, user_can_view_evidence
from departments.serializers import DepartmentSerializer
from image_verification.serializers import ComplaintImageSerializer, ResolutionEvidenceSerializer, VerificationRunSerializer

CATEGORY_LABELS = dict(ComplaintCategory.choices)
PRIORITY_LABELS = dict(Priority.choices)


class ComplaintListSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    officer_name = serializers.CharField(source="assigned_officer.display_name", read_only=True, default=None)
    citizen_name = serializers.CharField(source="citizen.display_name", read_only=True)
    thumbnail = serializers.SerializerMethodField()
    thumbnail_content_url = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    resolution_hours = serializers.FloatField(read_only=True)

    class Meta:
        model = Complaint
        fields = (
            "id",
            "complaint_id",
            "title",
            "category",
            "category_label",
            "priority",
            "priority_label",
            "status",
            "status_label",
            "department",
            "department_name",
            "assigned_officer",
            "officer_name",
            "citizen_name",
            "ward",
            "location_text",
            "created_at",
            "updated_at",
            "completed_at",
            "thumbnail",
            "thumbnail_content_url",
            "is_overdue",
            "resolution_hours",
            "reopened_count",
        )
        read_only_fields = fields

    def get_thumbnail(self, obj):
        image = obj.primary_image
        if image is None:
            return None
        request = self.context.get("request")
        user = getattr(request, "user", None) if request is not None else None
        if not user_can_view_evidence(user, obj):
            return None
        # A temporary signed URL: the bucket is private and never served directly.
        return signed_evidence_url(image.image, request=request)

    def get_thumbnail_content_url(self, obj):
        image = obj.primary_image
        if image is None:
            return None
        return image_content_url_for_request(image, self.context)


class ComplaintStatusHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True, default=None)
    status_label = serializers.CharField(source="get_to_status_display", read_only=True)

    class Meta:
        model = ComplaintStatusHistory
        fields = (
            "id",
            "from_status",
            "to_status",
            "status_label",
            "actor_name",
            "actor_role",
            "note",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class OfficerRemarkSerializer(serializers.ModelSerializer):
    officer_name = serializers.CharField(source="officer.display_name", read_only=True, default=None)

    class Meta:
        model = OfficerRemark
        fields = ("id", "body", "is_internal", "officer_name", "created_at")
        read_only_fields = fields


class CitizenFeedbackSerializer(serializers.ModelSerializer):
    citizen_name = serializers.CharField(source="citizen.display_name", read_only=True)

    class Meta:
        model = CitizenFeedback
        fields = ("id", "satisfied", "message", "reopened", "citizen_name", "created_at")
        read_only_fields = ("id", "reopened", "citizen_name", "created_at")


class DuplicateSuggestionSerializer(serializers.ModelSerializer):
    candidate_code = serializers.CharField(source="candidate.complaint_id", read_only=True)
    candidate_title = serializers.CharField(source="candidate.title", read_only=True)
    candidate_status = serializers.CharField(source="candidate.status", read_only=True)
    candidate_pk = serializers.IntegerField(source="candidate.id", read_only=True)

    class Meta:
        from ai_services.models import DuplicateSuggestion

        model = DuplicateSuggestion
        fields = (
            "id",
            "candidate_pk",
            "candidate_code",
            "candidate_title",
            "candidate_status",
            "similarity",
            "combined_score",
            "category_match",
            "distance_m",
            "status",
            "reviewed_at",
            "note",
        )
        read_only_fields = fields


class ComplaintDetailSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    citizen = serializers.SerializerMethodField()
    department = DepartmentSerializer(read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    recommended_department_name = serializers.CharField(
        source="recommended_department.name", read_only=True, default=None
    )
    assigned_officer = serializers.SerializerMethodField()
    images = ComplaintImageSerializer(many=True, read_only=True)
    history = ComplaintStatusHistorySerializer(many=True, read_only=True)
    remarks = serializers.SerializerMethodField()
    feedbacks = CitizenFeedbackSerializer(many=True, read_only=True)
    verification_runs = VerificationRunSerializer(many=True, read_only=True)
    resolution_submissions = ResolutionEvidenceSerializer(many=True, read_only=True)
    duplicate_suggestions = serializers.SerializerMethodField()
    assignments = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    resolution_hours = serializers.FloatField(read_only=True)
    evidence_required = serializers.BooleanField(read_only=True)
    sla_due_at = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = (
            "id",
            "complaint_id",
            "title",
            "description",
            "category",
            "category_label",
            "category_source",
            "priority",
            "priority_label",
            "status",
            "status_label",
            "citizen",
            "location_text",
            "address",
            "ward",
            "landmark",
            "latitude",
            "longitude",
            "incident_at",
            "created_at",
            "updated_at",
            "ai_summary",
            "ai_category",
            "ai_category_confidence",
            "ai_priority",
            "ai_priority_confidence",
            "ai_priority_explanation",
            "ai_processed_at",
            "ai_model_versions",
            "ai_error",
            "recommended_department",
            "recommended_department_name",
            "routing_confidence",
            "routing_source",
            "department",
            "department_name",
            "assigned_officer",
            "resolution_description",
            "resolution_submitted_at",
            "completed_at",
            "approved_by",
            "resolution_approved_at",
            "reopened_count",
            "images",
            "history",
            "remarks",
            "feedbacks",
            "verification_runs",
            "resolution_submissions",
            "duplicate_suggestions",
            "assignments",
            "is_overdue",
            "resolution_hours",
            "evidence_required",
            "sla_due_at",
        )
        read_only_fields = fields

    def get_citizen(self, obj):
        request = self.context.get("request")
        is_owner = request and request.user.is_authenticated and request.user.id == obj.citizen_id
        if not is_owner and not (request and request.user.is_government):
            return {"display_name": obj.citizen.display_name}
        citizen = obj.citizen
        return {
            "id": citizen.id,
            "display_name": citizen.display_name,
            "email": citizen.email,
            "mobile": citizen.mobile,
            "address": citizen.address,
            "city": citizen.city,
            "ward": citizen.ward,
        }

    def get_assigned_officer(self, obj):
        officer = obj.assigned_officer
        if officer is None:
            return None
        return {
            "id": officer.id,
            "display_name": officer.display_name,
            "officer_id": officer.officer_id,
            "designation": officer.designation,
            "department": officer.department.name if officer.department else None,
            "email": officer.email,
            "contact_phone": officer.contact_phone,
        }

    def get_remarks(self, obj):
        request = self.context.get("request")
        queryset = obj.remarks.select_related("officer")
        if request and request.user.is_citizen:
            queryset = queryset.filter(is_internal=False)
        return OfficerRemarkSerializer(queryset, many=True).data

    def get_duplicate_suggestions(self, obj):
        from ai_services.models import DuplicateSuggestion

        queryset = DuplicateSuggestion.objects.filter(complaint=obj).select_related("candidate")
        return DuplicateSuggestionSerializer(queryset, many=True).data

    def get_assignments(self, obj):
        return [
            {
                "id": assignment.id,
                "department": assignment.department.name,
                "department_code": assignment.department.code,
                "officer": assignment.officer.display_name if assignment.officer else None,
                "assigned_by": assignment.assigned_by.display_name if assignment.assigned_by else "AI routing",
                "source": assignment.source,
                "reason": assignment.reason,
                "is_active": assignment.is_active,
                "created_at": assignment.created_at,
            }
            for assignment in obj.assignments.select_related("department", "officer", "assigned_by")
        ]

    def get_sla_due_at(self, obj):
        from complaints.services import sla_due_at

        return sla_due_at(obj).isoformat()


class ComplaintCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Complaint
        fields = (
            "title",
            "description",
            "category",
            "location_text",
            "address",
            "ward",
            "landmark",
            "latitude",
            "longitude",
            "incident_at",
        )

    def validate_title(self, value):
        cleaned = value.strip()
        if len(cleaned) < 8:
            raise serializers.ValidationError("Give the complaint a clear title (at least 8 characters).")
        return cleaned

    def validate_description(self, value):
        cleaned = value.strip()
        if len(cleaned) < 25:
            raise serializers.ValidationError(
                "Describe the problem in at least 25 characters so the department can act on it."
            )
        if len(cleaned) > 5000:
            raise serializers.ValidationError("Description is too long (maximum 5000 characters).")
        return cleaned

    def validate_location_text(self, value):
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise serializers.ValidationError("Add the location where the issue is visible.")
        return cleaned

    def validate_incident_at(self, value):
        if value and value > timezone.now() + timezone.timedelta(hours=1):
            raise serializers.ValidationError("The reported date and time cannot be in the future.")
        return value

    def validate(self, attrs):
        latitude = attrs.get("latitude")
        longitude = attrs.get("longitude")
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError(
                {"latitude": "Provide both latitude and longitude, or neither."}
            )
        return attrs


class TrackingStageSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    state = serializers.CharField()
    reached_at = serializers.DateTimeField(allow_null=True)
    note = serializers.CharField(allow_blank=True)


def build_tracking(complaint: Complaint) -> dict:
    """Map the status history onto the eight citizen-facing tracking stages."""
    history = list(complaint.history.all())
    reached: dict[str, ComplaintStatusHistory] = {}
    for entry in history:
        reached[entry.to_status] = entry

    # A later stage implies every earlier stage was reached.
    order = {status: index for index, status in enumerate(TRACKING_STAGES)}
    highest = -1
    for status in reached:
        if status in order:
            highest = max(highest, order[status])
    if complaint.status in order:
        highest = max(highest, order[complaint.status])
    if complaint.status == ComplaintStatus.COMPLETED:
        highest = len(TRACKING_STAGES) - 1
    if complaint.status == ComplaintStatus.REJECTED:
        highest = max(highest, 0)

    stages = []
    for index, status in enumerate(TRACKING_STAGES):
        entry = reached.get(status)
        if entry:
            state = "completed"
        elif index == highest + 1 and complaint.is_open:
            state = "current"
        elif index <= highest:
            state = "completed"
        else:
            state = "pending"
        stages.append(
            {
                "key": status,
                "label": ComplaintStatus(status).label,
                "state": state,
                "reached_at": entry.created_at if entry else None,
                "note": entry.note if entry else "",
            }
        )

    if complaint.status == ComplaintStatus.ADDITIONAL_WORK_REQUESTED:
        for stage in stages:
            if stage["key"] == ComplaintStatus.INVESTIGATION:
                stage["state"] = "current"
    return {
        "complaint_id": complaint.complaint_id,
        "status": complaint.status,
        "status_label": complaint.get_status_display(),
        "stages": stages,
        "history": ComplaintStatusHistorySerializer(history, many=True).data,
    }
