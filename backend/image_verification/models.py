"""Verification results, resolution evidence submissions and duplicate reviews."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.constants import VerificationDecision, VerificationStatus
from core.models import TimeStampedModel


class ResolutionEvidence(TimeStampedModel):
    """One submission of completed work by an officer (a complaint may have several)."""

    complaint = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="resolution_submissions"
    )
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="resolution_submissions"
    )
    description = models.TextField()
    images = models.ManyToManyField("complaints.ComplaintImage", related_name="resolution_submissions")
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-submitted_at"]
        verbose_name_plural = "Resolution evidence"

    def __str__(self) -> str:
        return f"Evidence for {self.complaint.complaint_id}"


class VerificationRun(TimeStampedModel):
    """A before/after comparison with calibrated confidence and officer decision."""

    Decision = VerificationDecision
    Status = VerificationStatus

    complaint = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="verification_runs"
    )
    evidence = models.ForeignKey(
        ResolutionEvidence,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verification_runs",
    )
    before_image = models.ForeignKey(
        "complaints.ComplaintImage", on_delete=models.SET_NULL, null=True, related_name="before_runs"
    )
    after_image = models.ForeignKey(
        "complaints.ComplaintImage", on_delete=models.SET_NULL, null=True, related_name="after_runs"
    )
    status = models.CharField(
        max_length=24, choices=VerificationStatus.choices, default=VerificationStatus.INCONCLUSIVE, db_index=True
    )
    confidence = models.FloatField(default=0.0)
    resolution_probability = models.FloatField(default=0.0)
    issue_before = models.CharField(max_length=255, blank=True)
    issue_after = models.CharField(max_length=255, blank=True)
    visual_comparison = models.TextField(blank=True)
    explanation = models.TextField(blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    quality_flags = models.JSONField(default=list, blank=True)
    requires_human_review = models.BooleanField(default=True)
    model_version = models.CharField(max_length=80, blank=True)
    decision = models.CharField(
        max_length=16, choices=VerificationDecision.choices, default=VerificationDecision.PENDING, db_index=True
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="verification_reviews"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["complaint", "created_at"])]
        verbose_name = "AI verification result"

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} {self.status} ({self.confidence:.2f})"
