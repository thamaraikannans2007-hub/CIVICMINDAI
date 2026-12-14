"""Persistence models for AI output, embeddings and model metadata."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class AIPrediction(TimeStampedModel):
    """One row per AI inference so every decision stays explainable and auditable."""

    class Kind(models.TextChoices):
        CLASSIFICATION = "CLASSIFICATION", "Category classification"
        SUMMARY = "SUMMARY", "Summarisation"
        ROUTING = "ROUTING", "Department routing"
        PRIORITY = "PRIORITY", "Priority prediction"
        DUPLICATE = "DUPLICATE", "Duplicate detection"
        VERIFICATION = "VERIFICATION", "Image verification"

    complaint = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="predictions"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    label = models.CharField(max_length=64, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    model_version = models.CharField(max_length=80, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["complaint", "kind"])]
        verbose_name = "AI prediction"

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} {self.kind} {self.label} ({self.confidence or 0:.2f})"


class ComplaintEmbedding(models.Model):
    """Dense vector per complaint (pgvector column is added on PostgreSQL)."""

    complaint = models.OneToOneField(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="embedding"
    )
    vector = models.JSONField(default=list)
    dim = models.PositiveSmallIntegerField(default=0)
    backend = models.CharField(max_length=80, blank=True)
    text_hash = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Complaint embedding"

    def __str__(self) -> str:
        return f"embedding({self.complaint.complaint_id}, dim={self.dim})"


class ModelArtifactRecord(TimeStampedModel):
    """Metrics and metadata for each trained artifact (model card in the DB)."""

    name = models.CharField(max_length=80, unique=True)
    version = models.CharField(max_length=80)
    algorithm = models.CharField(max_length=80, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    training_size = models.PositiveIntegerField(default=0)
    holdout_size = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    trained_at = models.DateTimeField(null=True, blank=True)
    artifact_path = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} v{self.version} ({self.algorithm})"


class DuplicateSuggestion(TimeStampedModel):
    """A semantic duplicate candidate awaiting officer review."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        CONFIRMED = "CONFIRMED", "Confirmed duplicate"
        DISMISSED = "DISMISSED", "Not a duplicate"

    complaint = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="duplicate_suggestions"
    )
    candidate = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="duplicate_mentions"
    )
    similarity = models.FloatField()
    category_match = models.BooleanField(default=False)
    distance_m = models.FloatField(null=True, blank=True)
    combined_score = models.FloatField(default=0.0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_duplicates",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-combined_score"]
        constraints = [
            models.UniqueConstraint(
                fields=["complaint", "candidate"], name="unique_duplicate_pair"
            ),
            models.CheckConstraint(
                condition=~models.Q(complaint=models.F("candidate")), name="duplicate_pair_not_self"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} ~ {self.candidate.complaint_id} ({self.similarity:.2f})"
