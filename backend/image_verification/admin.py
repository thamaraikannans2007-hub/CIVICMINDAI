from django.contrib import admin

from image_verification.models import ResolutionEvidence, VerificationRun


@admin.register(VerificationRun)
class VerificationRunAdmin(admin.ModelAdmin):
    list_display = ("complaint", "status", "confidence", "requires_human_review", "decision", "created_at")
    list_filter = ("status", "decision", "requires_human_review")
    search_fields = ("complaint__complaint_id",)
    readonly_fields = ("metrics", "explanation", "quality_flags")


@admin.register(ResolutionEvidence)
class ResolutionEvidenceAdmin(admin.ModelAdmin):
    list_display = ("complaint", "officer", "submitted_at")
    search_fields = ("complaint__complaint_id", "officer__email")
