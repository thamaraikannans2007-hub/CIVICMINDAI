"""Assignment history and routing corrections."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.constants import DepartmentCode
from core.models import TimeStampedModel


class ComplaintAssignment(TimeStampedModel):
    """Append-only record of every department/officer assignment."""

    complaint = models.ForeignKey("complaints.Complaint", on_delete=models.CASCADE, related_name="assignments")
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT, related_name="assignments"
    )
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment_records",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments_made",
    )
    source = models.CharField(
        max_length=16,
        choices=[
            ("AI_ROUTING", "AI routing"),
            ("MANUAL", "Manual assignment"),
            ("REASSIGNMENT", "Reassignment"),
            ("SELF_ACCEPT", "Officer self-assigned"),
        ],
        default="MANUAL",
    )
    reason = models.CharField(max_length=255, blank=True)
    ai_confidence = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["complaint", "is_active"])]

    def __str__(self) -> str:
        target = self.officer.display_name if self.officer else self.department.name
        return f"{self.complaint.complaint_id} -> {target}"


class RoutingHistory(TimeStampedModel):
    """Every AI recommendation and manual correction, kept for audit."""

    complaint = models.ForeignKey(
        "complaints.Complaint", on_delete=models.CASCADE, related_name="routing_history"
    )
    recommended_code = models.CharField(max_length=40, choices=DepartmentCode.choices)
    confidence = models.FloatField(default=0.0)
    applied = models.BooleanField(default=False)
    corrected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="routing_corrections",
    )
    note = models.CharField(max_length=255, blank=True)
    model_version = models.CharField(max_length=60, blank=True)
    signals = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Routing history"

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} -> {self.recommended_code} ({self.confidence:.2f})"
