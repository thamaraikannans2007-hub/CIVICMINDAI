"""Complaint aggregate: the record, its evidence, history and citizen feedback."""

from __future__ import annotations

import os

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from core.constants import (
    ComplaintCategory,
    ComplaintStatus,
    ImageKind,
    Priority,
    Role,
)
from core.models import TimeStampedModel


class ComplaintQuerySet(models.QuerySet):
    def for_user(self, user):
        """Row level scoping applied to every complaint queryset."""
        if user.role == Role.CITIZEN:
            return self.filter(citizen=user)
        if user.role == Role.SUPER_ADMIN:
            return self
        if user.role == Role.DEPARTMENT_ADMIN:
            return self.filter(department_id__in=user.scoped_department_ids())
        if user.role == Role.OFFICER:
            # Officers may *read* the whole register so that a complaint submitted by
            # a citizen is never invisible in the portal (AI routing may send it to a
            # different department than the officer's own). Every action is still
            # restricted to the officer's department in ComplaintViewSet._require_officer.
            return self
        return self.none()

    def open_items(self):
        return self.exclude(status__in=[ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED])

    def completed(self):
        return self.filter(status=ComplaintStatus.COMPLETED)

    def high_priority(self):
        return self.filter(priority__in=[Priority.HIGH, Priority.CRITICAL])


class Complaint(TimeStampedModel):
    complaint_id = models.CharField(max_length=20, unique=True, blank=True, db_index=True)
    citizen = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="complaints",
    )

    title = models.CharField(max_length=200)
    description = models.TextField()
    category = models.CharField(
        max_length=40,
        choices=ComplaintCategory.choices,
        default=ComplaintCategory.OTHER_CIVIC,
        db_index=True,
    )
    category_source = models.CharField(
        max_length=16,
        choices=[("AI", "AI classifier"), ("CITIZEN", "Citizen selected"), ("OFFICER", "Officer corrected")],
        default="CITIZEN",
    )
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM, db_index=True
    )
    status = models.CharField(
        max_length=32, choices=ComplaintStatus.choices, default=ComplaintStatus.SUBMITTED, db_index=True
    )

    # location
    location_text = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    ward = models.CharField(max_length=50, blank=True)
    landmark = models.CharField(max_length=150, blank=True)
    latitude = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-90.0), MaxValueValidator(90.0)],
    )
    longitude = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-180.0), MaxValueValidator(180.0)],
    )
    incident_at = models.DateTimeField(default=timezone.now)

    # AI outputs (persisted, never recomputed on read)
    ai_summary = models.TextField(blank=True)
    ai_category = models.CharField(max_length=40, choices=ComplaintCategory.choices, blank=True)
    ai_category_confidence = models.FloatField(null=True, blank=True)
    ai_priority = models.CharField(max_length=10, choices=Priority.choices, blank=True)
    ai_priority_confidence = models.FloatField(null=True, blank=True)
    ai_priority_explanation = models.JSONField(default=dict, blank=True)
    ai_processed_at = models.DateTimeField(null=True, blank=True)
    ai_model_versions = models.JSONField(default=dict, blank=True)
    ai_error = models.TextField(blank=True)

    # routing
    recommended_department = models.ForeignKey(
        "departments.Department",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="recommended_complaints",
    )
    routing_confidence = models.FloatField(null=True, blank=True)
    routing_source = models.CharField(max_length=16, blank=True)

    # assignment
    department = models.ForeignKey(
        "departments.Department",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="complaints",
    )
    assigned_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_complaints",
    )

    # resolution
    resolution_description = models.TextField(blank=True)
    resolution_submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_complaints",
    )
    resolution_approved_at = models.DateTimeField(null=True, blank=True)

    # citizen feedback / reopen
    reopened_count = models.PositiveIntegerField(default=0)
    last_reopened_at = models.DateTimeField(null=True, blank=True)

    # duplicate handling
    duplicate_of = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reported_duplicates",
    )
    duplicate_similarity = models.FloatField(null=True, blank=True)

    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)
    version = models.PositiveIntegerField(default=0)

    objects = ComplaintQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["department", "status"]),
            models.Index(fields=["priority", "status"]),
            models.Index(fields=["citizen", "created_at"]),
            models.Index(fields=["category", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["citizen", "idempotency_key"],
                condition=models.Q(idempotency_key__gt=""),
                name="unique_citizen_idempotency_key",
            ),
            models.CheckConstraint(
                condition=models.Q(latitude__isnull=True)
                | (models.Q(latitude__gte=-90.0) & models.Q(latitude__lte=90.0)),
                name="valid_latitude",
            ),
            models.CheckConstraint(
                condition=models.Q(longitude__isnull=True)
                | (models.Q(longitude__gte=-180.0) & models.Q(longitude__lte=180.0)),
                name="valid_longitude",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.complaint_id or 'unsaved'} - {self.title}"

    def save(self, *args, **kwargs):
        is_new = self._state.adding
        with transaction.atomic():
            super().save(*args, **kwargs)
            if not self.complaint_id:
                self.complaint_id = f"CIV-{1000 + self.pk}"
                super().save(update_fields=["complaint_id"])
        if not is_new:
            self.version = (self.version or 0) + 1

    # ---- derived helpers -------------------------------------------------- #
    @property
    def evidence_required(self) -> bool:
        from core.constants import EVIDENCE_REQUIRED_CATEGORIES

        return self.category in EVIDENCE_REQUIRED_CATEGORIES

    @property
    def is_open(self) -> bool:
        return self.status not in (ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED)

    @property
    def is_overdue(self) -> bool:
        from datetime import timedelta

        sla_hours = {Priority.CRITICAL: 24, Priority.HIGH: 72, Priority.MEDIUM: 168, Priority.LOW: 336}
        return self.is_open and timezone.now() > self.created_at + timedelta(hours=sla_hours[self.priority])

    @property
    def resolution_hours(self):
        if not self.completed_at:
            return None
        return round((self.completed_at - self.created_at).total_seconds() / 3600, 2)

    @property
    def primary_image(self):
        return self.images.filter(kind=ImageKind.CITIZEN).order_by("created_at").first()

    @property
    def resolution_images(self):
        return self.images.filter(kind=ImageKind.RESOLUTION).order_by("created_at")

    def record_status(self, new_status, *, actor=None, note="", metadata=None):
        """Append a status history row (callers run the transition check first)."""
        previous = self.status
        self.status = new_status
        self.save(update_fields=["status", "updated_at"])
        return ComplaintStatusHistory.objects.create(
            complaint=self,
            from_status=previous,
            to_status=new_status,
            actor=actor,
            actor_role=getattr(actor, "role", "") or "",
            note=note[:500],
            metadata=metadata or {},
        )


class ComplaintImage(TimeStampedModel):
    """Original photographs are preserved byte-for-byte."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="images")
    kind = models.CharField(max_length=16, choices=ImageKind.choices, default=ImageKind.CITIZEN, db_index=True)
    image = models.ImageField(upload_to="evidence/")
    caption = models.CharField(max_length=200, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="uploaded_images"
    )
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    size_bytes = models.PositiveIntegerField(default=0)
    content_type = models.CharField(max_length=64, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["complaint", "kind"])]

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} {self.kind} {os.path.basename(self.image.name)}"


class ComplaintStatusHistory(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=32, choices=ComplaintStatus.choices, blank=True)
    to_status = models.CharField(max_length=32, choices=ComplaintStatus.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="status_changes"
    )
    actor_role = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name_plural = "Complaint status history"

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id}: {self.from_status} -> {self.to_status}"


class OfficerRemark(models.Model):
    """Internal investigation notes written by the assigned officer."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="remarks")
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="remarks"
    )
    body = models.TextField()
    is_internal = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Remark on {self.complaint.complaint_id}"


class CitizenFeedback(TimeStampedModel):
    """Citizen confirmation after a resolution is published."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="feedbacks")
    citizen = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedbacks")
    satisfied = models.BooleanField()
    message = models.TextField(blank=True)
    reopened = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_feedbacks",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Citizen feedback"

    def __str__(self) -> str:
        return f"{self.complaint.complaint_id} {'satisfied' if self.satisfied else 'unsatisfied'}"
