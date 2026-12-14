"""Read-only diagnostic: why a citizen complaint is (or is not) visible to officers.

Run from the backend folder:
    .venv\\Scripts\\python.exe ..\\scripts\\diagnose_visibility.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from accounts.models import User  # noqa: E402
from complaints.models import Complaint  # noqa: E402
from core.constants import Role  # noqa: E402


def main() -> int:
    print("=== complaints (newest 12) ===")
    for complaint in Complaint.objects.select_related("department", "assigned_officer", "citizen").order_by("-id")[:12]:
        print(
            f"#{complaint.id:<4} {complaint.complaint_id:<12} "
            f"status={complaint.status:<24} "
            f"dept={getattr(complaint.department, 'code', None)!s:<22} "
            f"officer={getattr(complaint.assigned_officer, 'email', None)!s:<34} "
            f"citizen={complaint.citizen.email} "
            f"title={complaint.title[:34]!r}"
        )

    print("\n=== government accounts ===")
    officers = list(
        User.objects.filter(role__in=[Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN])
        .select_related("department")
        .order_by("id")
    )
    for officer in officers:
        visible = Complaint.objects.for_user(officer)
        print(
            f"id={officer.id:<4} {officer.email:<38} role={officer.role:<16} "
            f"active={officer.is_active!s:<5} dept={getattr(officer.department, 'code', None)!s:<22} "
            f"visible_complaints={visible.count()}"
        )
        if officer.role == Role.OFFICER and officer.department_id is None:
            print("      !! OFFICER WITHOUT DEPARTMENT: sees only complaints assigned directly to them")

    print("\n=== complaints no officer can see ===")
    unseen = []
    for complaint in Complaint.objects.all():
        if complaint.department_id is None and complaint.assigned_officer_id is None:
            unseen.append(complaint)
    if not unseen:
        print("(none: every complaint has a department)")
    for complaint in unseen:
        print(f"#{complaint.id} {complaint.complaint_id} status={complaint.status} title={complaint.title[:40]!r}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
