"""Create any missing standard government departments without demo data."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from core.constants import DepartmentCode
from departments.models import Department


class Command(BaseCommand):
    help = "Ensure the standard government department records exist."

    def handle(self, *args, **options):
        created = []
        with transaction.atomic():
            for code, label in DepartmentCode.choices:
                if Department.objects.filter(code=code).exists():
                    continue

                name = label
                if Department.objects.filter(name=name).exists():
                    name = f"{label} ({code.replace('_', ' ').title()})"

                department = Department.objects.create(
                    code=code,
                    name=name,
                    description=f"{label} handles the corresponding civic complaints.",
                )
                created.append(department.name)

        if created:
            self.stdout.write(self.style.SUCCESS(f"Created departments: {', '.join(created)}"))
        else:
            self.stdout.write("All standard government departments already exist.")
