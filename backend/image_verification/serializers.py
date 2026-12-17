from rest_framework import serializers

from complaints.models import ComplaintImage
from core.evidence import image_content_url_for_request, image_url_for_request
from image_verification.models import ResolutionEvidence, VerificationRun


class ComplaintImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    content_url = serializers.SerializerMethodField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.display_name", read_only=True, default=None)

    class Meta:
        model = ComplaintImage
        fields = (
            "id",
            "kind",
            "kind_label",
            "url",
            "content_url",
            "caption",
            "uploaded_by_name",
            "sha256",
            "size_bytes",
            "width",
            "height",
            "created_at",
        )
        read_only_fields = fields

    def get_url(self, obj) -> str | None:
        """Temporary signed URL, issued only to callers allowed to see the photo."""
        return image_url_for_request(obj, self.context)

    def get_content_url(self, obj) -> str | None:
        """Authenticated API URL used by the SPA to fetch private image bytes."""
        return image_content_url_for_request(obj, self.context)


class ResolutionEvidenceSerializer(serializers.ModelSerializer):
    images = ComplaintImageSerializer(many=True, read_only=True)
    officer_name = serializers.CharField(source="officer.display_name", read_only=True, default=None)
    officer_id_code = serializers.CharField(source="officer.officer_id", read_only=True, default=None)

    class Meta:
        model = ResolutionEvidence
        fields = ("id", "description", "officer_name", "officer_id_code", "images", "submitted_at")
        read_only_fields = fields


class VerificationRunSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    decision_label = serializers.CharField(source="get_decision_display", read_only=True)
    before_image_url = serializers.SerializerMethodField()
    after_image_url = serializers.SerializerMethodField()
    before_image_content_url = serializers.SerializerMethodField()
    after_image_content_url = serializers.SerializerMethodField()
    reviewed_by_name = serializers.CharField(source="reviewed_by.display_name", read_only=True, default=None)

    class Meta:
        model = VerificationRun
        fields = (
            "id",
            "status",
            "status_label",
            "confidence",
            "resolution_probability",
            "issue_before",
            "issue_after",
            "visual_comparison",
            "explanation",
            "metrics",
            "quality_flags",
            "requires_human_review",
            "model_version",
            "decision",
            "decision_label",
            "reviewed_by_name",
            "reviewed_at",
            "review_note",
            "before_image_url",
            "after_image_url",
            "before_image_content_url",
            "after_image_content_url",
            "created_at",
        )
        read_only_fields = fields

    def _image_url(self, image):
        return image_url_for_request(image, self.context)

    def get_before_image_url(self, obj):
        return self._image_url(obj.before_image)

    def get_after_image_url(self, obj):
        return self._image_url(obj.after_image)

    def get_before_image_content_url(self, obj):
        return image_content_url_for_request(obj.before_image, self.context)

    def get_after_image_content_url(self, obj):
        return image_content_url_for_request(obj.after_image, self.context)


class SubmitEvidenceSerializer(serializers.Serializer):
    resolution_description = serializers.CharField(max_length=5000)
    captions = serializers.ListField(
        child=serializers.CharField(max_length=200, allow_blank=True), required=False, default=list
    )

    def validate_resolution_description(self, value):
        cleaned = value.strip()
        if len(cleaned) < 20:
            raise serializers.ValidationError(
                "Describe the work completed in at least 20 characters so citizens and auditors can verify it."
            )
        return cleaned


class VerificationDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVE", "ADDITIONAL_WORK", "REJECT"])
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["decision"] in ("ADDITIONAL_WORK", "REJECT") and not attrs.get("note", "").strip():
            raise serializers.ValidationError({"note": "A reason is required for this decision."})
        return attrs
