"""Analytics aggregation queries (all computed from the database)."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from complaints.models import Complaint
from core.constants import ComplaintStatus, Priority, Role
from departments.models import Department
from image_verification.models import VerificationRun

OPEN_STATUSES = [
    ComplaintStatus.SUBMITTED,
    ComplaintStatus.AI_PROCESSED,
    ComplaintStatus.DEPARTMENT_ASSIGNED,
    ComplaintStatus.OFFICER_ASSIGNED,
    ComplaintStatus.ACCEPTED,
    ComplaintStatus.INVESTIGATION,
    ComplaintStatus.RESOLUTION_SUBMITTED,
    ComplaintStatus.AI_VERIFIED,
    ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
]


def scoped_complaints(user):
    """Every aggregate respects the caller's department scope."""
    queryset = Complaint.objects.all()
    if user.role == Role.CITIZEN:
        return queryset.filter(citizen=user)
    if user.role in (Role.OFFICER, Role.DEPARTMENT_ADMIN):
        return queryset.filter(department_id__in=user.scoped_department_ids())
    return queryset


def overview(user) -> dict:
    queryset = scoped_complaints(user)
    resolution = queryset.filter(completed_at__isnull=False).annotate(
        duration=ExpressionWrapper(F("completed_at") - F("created_at"), output_field=DurationField())
    )
    average_hours = resolution.aggregate(value=Avg("duration"))["value"]
    average_resolution_hours = round(average_hours.total_seconds() / 3600, 2) if average_hours else None

    counts = queryset.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
        pending=Count(
            "id",
            filter=Q(
                status__in=[
                    ComplaintStatus.SUBMITTED,
                    ComplaintStatus.AI_PROCESSED,
                    ComplaintStatus.DEPARTMENT_ASSIGNED,
                ]
            ),
        ),
        in_progress=Count(
            "id",
            filter=Q(
                status__in=[
                    ComplaintStatus.INVESTIGATION,
                    ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
                    ComplaintStatus.RESOLUTION_SUBMITTED,
                    ComplaintStatus.AI_VERIFIED,
                ]
            ),
        ),
        completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
        rejected=Count("id", filter=Q(status=ComplaintStatus.REJECTED)),
        high_priority=Count("id", filter=Q(priority__in=[Priority.HIGH, Priority.CRITICAL])),
        critical=Count("id", filter=Q(priority=Priority.CRITICAL)),
        reopened=Count("id", filter=Q(reopened_count__gt=0)),
    )
    counts["average_resolution_hours"] = average_resolution_hours
    counts["resolution_rate"] = (
        round(counts["completed"] * 100 / counts["total"], 1) if counts["total"] else 0.0
    )
    counts["high_priority_rate"] = (
        round(counts["high_priority"] * 100 / counts["total"], 1) if counts["total"] else 0.0
    )
    return counts


def by_department(user) -> list[dict]:
    queryset = scoped_complaints(user)
    rows = (
        queryset.values("department__name", "department__code", "department_id")
        .annotate(
            total=Count("id"),
            completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
            open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
            high_priority=Count("id", filter=Q(priority__in=[Priority.HIGH, Priority.CRITICAL])),
            reopened=Count("id", filter=Q(reopened_count__gt=0)),
        )
        .order_by("-total")
    )
    result = []
    for row in rows:
        department_id = row["department_id"]
        average = None
        if department_id:
            completed = queryset.filter(
                department_id=department_id, completed_at__isnull=False
            ).annotate(
                duration=ExpressionWrapper(
                    F("completed_at") - F("created_at"), output_field=DurationField()
                )
            )
            value = completed.aggregate(value=Avg("duration"))["value"]
            average = round(value.total_seconds() / 3600, 2) if value else None
        result.append(
            {
                "department": row["department__name"] or "Unassigned",
                "code": row["department__code"] or "UNASSIGNED",
                "department_id": department_id,
                "total": row["total"],
                "completed": row["completed"],
                "open": row["open"],
                "high_priority": row["high_priority"],
                "reopened": row["reopened"],
                "completion_rate": round(row["completed"] * 100 / row["total"], 1) if row["total"] else 0.0,
                "average_resolution_hours": average,
            }
        )
    return result


def by_category(user) -> list[dict]:
    return list(
        scoped_complaints(user)
        .values("category")
        .annotate(total=Count("id"), completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)))
        .order_by("-total")
    )


def by_priority(user) -> list[dict]:
    return list(
        scoped_complaints(user)
        .values("priority")
        .annotate(total=Count("id"), completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)))
        .order_by("priority")
    )


def by_status(user) -> list[dict]:
    return list(
        scoped_complaints(user).values("status").annotate(total=Count("id")).order_by("status")
    )


def trends(user, *, days: int = 30, months: int = 12) -> dict:
    queryset = scoped_complaints(user)
    since = timezone.now() - timedelta(days=days)
    daily_rows = (
        queryset.filter(created_at__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(
            created=Count("id"),
            completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
            high_priority=Count("id", filter=Q(priority__in=[Priority.HIGH, Priority.CRITICAL])),
        )
        .order_by("day")
    )
    monthly_rows = (
        queryset.annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(
            created=Count("id"),
            completed=Count("id", filter=Q(status=ComplaintStatus.COMPLETED)),
            reopened=Count("id", filter=Q(reopened_count__gt=0)),
        )
        .order_by("-month")[:months]
    )
    return {
        "daily": [
            {
                "date": row["day"].isoformat(),
                "created": row["created"],
                "completed": row["completed"],
                "high_priority": row["high_priority"],
            }
            for row in daily_rows
        ],
        "monthly": [
            {
                "month": row["month"].strftime("%Y-%m"),
                "created": row["created"],
                "completed": row["completed"],
                "reopened": row["reopened"],
            }
            for row in reversed(list(monthly_rows))
        ],
    }


def verification_outcomes(user) -> dict:
    queryset = VerificationRun.objects.filter(complaint__in=scoped_complaints(user))
    by_status = list(queryset.values("status").annotate(total=Count("id")).order_by("status"))
    aggregates = queryset.aggregate(
        total=Count("id"),
        average_confidence=Avg("confidence"),
        human_review=Count("id", filter=Q(requires_human_review=True)),
        approved=Count("id", filter=Q(decision="APPROVED")),
        additional_work=Count("id", filter=Q(decision="ADDITIONAL_WORK")),
        rejected=Count("id", filter=Q(decision="REJECTED")),
    )
    aggregates["average_confidence"] = (
        round(aggregates["average_confidence"], 4) if aggregates["average_confidence"] is not None else None
    )
    return {**aggregates, "by_status": by_status}


def geo_points(user, *, limit: int = 500) -> list[dict]:
    rows = (
        scoped_complaints(user)
        .filter(latitude__isnull=False, longitude__isnull=False)
        .values("complaint_id", "latitude", "longitude", "category", "priority", "status", "ward")
        .order_by("-created_at")[:limit]
    )
    return [
        {
            "complaint_id": row["complaint_id"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "category": row["category"],
            "priority": row["priority"],
            "status": row["status"],
            "ward": row["ward"],
        }
        for row in rows
    ]


def officer_workload(user) -> list[dict]:
    from accounts.models import User

    queryset = User.objects.filter(role__in=[Role.OFFICER, Role.DEPARTMENT_ADMIN], is_active=True)
    if user.role != Role.SUPER_ADMIN:
        department_ids = user.scoped_department_ids()
        queryset = queryset.filter(
            Q(department_id__in=department_ids) | Q(departments__in=department_ids)
        ).distinct()
    rows = []
    for officer in queryset.select_related("department"):
        cases = Complaint.objects.filter(assigned_officer=officer)
        rows.append(
            {
                "id": officer.id,
                "name": officer.display_name,
                "officer_id": officer.officer_id,
                "department": officer.department.name if officer.department else None,
                "open": cases.filter(status__in=OPEN_STATUSES).count(),
                "completed": cases.filter(status=ComplaintStatus.COMPLETED).count(),
            }
        )
    return sorted(rows, key=lambda row: row["open"], reverse=True)


def department_performance(user) -> list[dict]:
    """Completion rate + average resolution time + SLA breaches per department."""
    from complaints.services import SLA_HOURS

    rows = by_department(user)
    queryset = scoped_complaints(user)
    for row in rows:
        if not row["department_id"]:
            row["sla_breaches"] = 0
            continue
        breaches = 0
        for complaint in queryset.filter(
            department_id=row["department_id"], status__in=OPEN_STATUSES
        ).only("created_at", "priority"):
            if timezone.now() > complaint.created_at + timedelta(hours=SLA_HOURS[complaint.priority]):
                breaches += 1
        row["sla_breaches"] = breaches
    return rows


def monthly_report(user, *, month: str | None = None) -> dict:
    queryset = scoped_complaints(user)
    if month:
        year, _, month_number = month.partition("-")
        queryset = queryset.filter(created_at__year=int(year), created_at__month=int(month_number or 1))
        period = month
    else:
        now = timezone.now()
        queryset = queryset.filter(created_at__year=now.year, created_at__month=now.month)
        period = now.strftime("%Y-%m")
    return {
        "period": period,
        "totals": {
            "created": queryset.count(),
            "completed": queryset.filter(status=ComplaintStatus.COMPLETED).count(),
            "rejected": queryset.filter(status=ComplaintStatus.REJECTED).count(),
            "reopened": queryset.filter(reopened_count__gt=0).count(),
        },
        "by_department": by_department(user),
        "by_category": by_category(user),
        "by_priority": by_priority(user),
        "verification": verification_outcomes(user),
        "departments_active": Department.objects.filter(is_active=True).count(),
    }
