from django.contrib import admin

from ai_services.models import (
    AIPrediction,
    ComplaintEmbedding,
    DuplicateSuggestion,
    ModelArtifactRecord,
)


@admin.register(AIPrediction)
class AIPredictionAdmin(admin.ModelAdmin):
    list_display = ("complaint", "kind", "label", "confidence", "model_version", "created_at")
    list_filter = ("kind",)
    search_fields = ("complaint__complaint_id", "label")
    readonly_fields = ("payload", "created_at")


@admin.register(ModelArtifactRecord)
class ModelArtifactAdmin(admin.ModelAdmin):
    list_display = ("name", "version", "algorithm", "trained_at")
    readonly_fields = ("metrics",)


@admin.register(DuplicateSuggestion)
class DuplicateSuggestionAdmin(admin.ModelAdmin):
    list_display = ("complaint", "candidate", "similarity", "combined_score", "status")
    list_filter = ("status", "category_match")


@admin.register(ComplaintEmbedding)
class ComplaintEmbeddingAdmin(admin.ModelAdmin):
    list_display = ("complaint", "dim", "backend", "created_at")
