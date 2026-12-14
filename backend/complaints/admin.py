from django.contrib import admin

from complaints.models import (
    CitizenFeedback,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    OfficerRemark,
)


class ComplaintImageInline(admin.TabularInline):
    model = ComplaintImage
    extra = 0
    readonly_fields = ("sha256", "size_bytes", "width", "height", "created_at")


class StatusHistoryInline(admin.TabularInline):
    model = ComplaintStatusHistory
    extra = 0
    readonly_fields = ("from_status", "to_status", "actor", "note", "created_at")
    can_delete = False


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = (
        "complaint_id",
        "title",
        "category",
        "priority",
        "status",
        "department",
        "assigned_officer",
        "created_at",
    )
    list_filter = ("status", "priority", "category", "department")
    search_fields = ("complaint_id", "title", "description", "citizen__email")
    readonly_fields = ("complaint_id", "ai_summary", "ai_priority_explanation", "ai_model_versions", "created_at", "updated_at")
    inlines = [ComplaintImageInline, StatusHistoryInline]
    date_hierarchy = "created_at"


@admin.register(CitizenFeedback)
class CitizenFeedbackAdmin(admin.ModelAdmin):
    list_display = ("complaint", "satisfied", "reopened", "created_at")
    list_filter = ("satisfied", "reopened")


@admin.register(OfficerRemark)
class OfficerRemarkAdmin(admin.ModelAdmin):
    list_display = ("complaint", "officer", "is_internal", "created_at")
    search_fields = ("complaint__complaint_id", "body")
