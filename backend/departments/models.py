"""Government departments (created and managed by the Super Admin only)."""

from __future__ import annotations

from django.db import models

from core.constants import DepartmentCode
from core.models import TimeStampedModel


class Department(TimeStampedModel):
    code = models.CharField(max_length=40, choices=DepartmentCode.choices, unique=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    head_name = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Government department"
        indexes = [models.Index(fields=["is_active", "code"])]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def resolve(cls, code: str):
        """Return the department row for a routing code, creating it if missing."""
        from core.constants import CATEGORY_DEPARTMENT_MAP

        if not code:
            code = DepartmentCode.MUNICIPAL_CORPORATION
        department = cls.objects.filter(code=code).first()
        if department is not None:
            return department
        label = dict(DepartmentCode.choices).get(code, code.replace("_", " ").title())
        return cls.objects.create(code=code, name=label, description=f"Auto-provisioned for {label}.")

    @property
    def open_complaints(self) -> int:
        return self.complaints.exclude(status__in=["COMPLETED", "REJECTED"]).count()

    def default_category_codes(self) -> list[str]:
        from core.constants import CATEGORY_DEPARTMENT_MAP

        return [category for category, dept in CATEGORY_DEPARTMENT_MAP.items() if dept == self.code]
