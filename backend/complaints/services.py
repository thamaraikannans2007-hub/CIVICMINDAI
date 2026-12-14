"""Complaint lifecycle: submission, assignment, investigation, resolution, feedback.

All state changes go through this module so the transition rules in
``core.constants.ALLOWED_TRANSITIONS`` are enforced server side, every change is
written to the status history, and the right people are notified.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from audit_logs.services import record_audit
from complaints.models import CitizenFeedback, Complaint, ComplaintImage, ComplaintStatusHistory, OfficerRemark
from core.constants import (
    ALLOWED_TRANSITIONS,
    ComplaintStatus,
    ImageKind,
    NotificationType,
    Priority,
    Role,
)
from notifications import services as notification_service

logger = logging.getLogger("civicmind.complaints")

SLA_HOURS = {Priority.CRITICAL: 24, Priority.HIGH: 72, Priority.MEDIUM: 168, Priority.LOW: 336}


class InvalidTransition(APIException):
    status_code = 409
    default_detail = "This status change is not allowed for the complaint's current state."
    default_code = "invalid_transition"


class WorkflowError(APIException):
    status_code = 400
    default_detail = "The requested workflow action cannot be completed."
    default_code = "workflow_error"


def _assert_transition(complaint: Complaint, new_status: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(complaint.status, set())
    if new_status not in allowed:
        raise InvalidTransition(
            f"Cannot move complaint {complaint.complaint_id} from {complaint.status} to {new_status}."
        )


def transition(
    complaint: Complaint,
    new_status: str,
    *,
    actor=None,
    note: str = "",
    metadata: dict | None = None,
    notify: bool = True,
    request=None,
) -> ComplaintStatusHistory:
    """Validated status change + history + notification."""
    _assert_transition(complaint, new_status)
    with transaction.atomic():
        entry = complaint.record_status(new_status, actor=actor, note=note, metadata=metadata or {})
        if new_status == ComplaintStatus.COMPLETED:
            complaint.completed_at = timezone.now()
            complaint.save(update_fields=["completed_at", "updated_at"])
    record_audit(
        request,
        "COMPLAINT_STATUS_CHANGED",
        user=actor,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"from": entry.from_status, "to": entry.to_status, "note": note[:200]},
    )
    if notify:
        notification_service.notify_citizen(
            complaint,
            NotificationType.STATUS_CHANGED,
            f"{complaint.complaint_id} status updated",
            f"Your complaint '{complaint.title}' is now {complaint.get_status_display()}.",
            metadata={"status": new_status},
        )
    logger.info(
        "Complaint %s %s -> %s by %s", complaint.complaint_id, entry.from_status, entry.to_status, actor
    )
    return entry


def assign_department(
    complaint: Complaint,
    department,
    *,
    actor=None,
    source: str = "MANUAL",
    confidence: float | None = None,
    reason: str = "",
    request=None,
) -> Complaint:
    from assignments.models import ComplaintAssignment

    with transaction.atomic():
        ComplaintAssignment.objects.filter(complaint=complaint, is_active=True).update(
            is_active=False, ended_at=timezone.now()
        )
        ComplaintAssignment.objects.create(
            complaint=complaint,
            department=department,
            assigned_by=actor,
            source=source,
            reason=reason,
            ai_confidence=confidence,
            is_active=True,
        )
        complaint.department = department
        complaint.save(update_fields=["department", "updated_at"])
        if complaint.status in (ComplaintStatus.SUBMITTED, ComplaintStatus.AI_PROCESSED):
            _assert_transition(complaint, ComplaintStatus.DEPARTMENT_ASSIGNED)
            complaint.record_status(
                ComplaintStatus.DEPARTMENT_ASSIGNED,
                actor=actor,
                note=reason or f"Routed to {department.name}",
                metadata={"source": source, "confidence": confidence},
            )
    record_audit(
        request,
        "DEPARTMENT_ASSIGNED",
        user=actor,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"department": department.code, "source": source, "confidence": confidence},
    )
    notification_service.notify_citizen(
        complaint,
        NotificationType.DEPARTMENT_ASSIGNED,
        f"{complaint.complaint_id} routed to {department.name}",
        f"Your complaint has been routed to {department.name} for action.",
    )
    notification_service.notify_department(
        department,
        NotificationType.DEPARTMENT_ASSIGNED,
        f"New complaint {complaint.complaint_id}",
        f"{complaint.title} ({complaint.get_priority_display()} priority) is waiting for assignment.",
        complaint=complaint,
    )
    return complaint


def assign_officer(
    complaint: Complaint,
    officer,
    *,
    actor=None,
    reason: str = "",
    source: str = "MANUAL",
    request=None,
) -> Complaint:
    from assignments.models import ComplaintAssignment

    if officer.role == Role.CITIZEN:
        raise WorkflowError("A citizen account cannot be assigned to a complaint.")
    if complaint.department_id and not officer.can_access_department(complaint.department_id):
        raise ValidationError(
            {"officer": "The officer belongs to a different department than this complaint."}
        )
    department = complaint.department or officer.department
    if department is None:
        raise WorkflowError("Assign the complaint to a department before assigning an officer.")

    with transaction.atomic():
        ComplaintAssignment.objects.filter(complaint=complaint, is_active=True).update(
            is_active=False, ended_at=timezone.now()
        )
        ComplaintAssignment.objects.create(
            complaint=complaint,
            department=department,
            officer=officer,
            assigned_by=actor,
            source=source,
            reason=reason,
            is_active=True,
        )
        complaint.department = department
        complaint.assigned_officer = officer
        complaint.save(update_fields=["department", "assigned_officer", "updated_at"])
        if complaint.status in (
            ComplaintStatus.SUBMITTED,
            ComplaintStatus.AI_PROCESSED,
            ComplaintStatus.DEPARTMENT_ASSIGNED,
            ComplaintStatus.OFFICER_ASSIGNED,
        ):
            complaint.record_status(
                ComplaintStatus.OFFICER_ASSIGNED,
                actor=actor,
                note=reason or f"Assigned to {officer.display_name}",
                metadata={"officer_id": officer.officer_id or officer.id},
            )
    record_audit(
        request,
        "OFFICER_ASSIGNED",
        user=actor,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"officer": officer.email, "department": department.code},
    )
    notification_service.notify_officer(
        officer,
        complaint,
        NotificationType.OFFICER_ASSIGNED,
        f"Complaint {complaint.complaint_id} assigned to you",
        f"{complaint.title} has been assigned to you. Priority: {complaint.get_priority_display()}.",
    )
    notification_service.notify_citizen(
        complaint,
        NotificationType.OFFICER_ASSIGNED,
        f"Officer assigned to {complaint.complaint_id}",
        f"{officer.display_name} ({department.name}) will handle your complaint.",
    )
    return complaint


def accept_complaint(complaint: Complaint, *, officer, request=None) -> Complaint:
    if complaint.assigned_officer_id not in (None, officer.id):
        raise PermissionDenied("This complaint is assigned to another officer.")
    if complaint.status in (ComplaintStatus.DEPARTMENT_ASSIGNED, ComplaintStatus.OFFICER_ASSIGNED) and complaint.assigned_officer_id is None:
        assign_officer(
            complaint,
            officer,
            actor=officer,
            source="SELF_ACCEPT",
            reason="Claimed by an officer in the complaint department.",
            request=request,
        )
    transition(
        complaint,
        ComplaintStatus.ACCEPTED,
        actor=officer,
        note="Officer accepted the complaint.",
        request=request,
    )
    notification_service.notify_citizen(
        complaint,
        NotificationType.COMPLAINT_ACCEPTED,
        f"{complaint.complaint_id} accepted by the department",
        f"{officer.display_name} has accepted your complaint and will begin the investigation.",
    )
    return complaint


def start_investigation(complaint: Complaint, *, officer, note: str = "", request=None) -> Complaint:
    if complaint.status == ComplaintStatus.ADDITIONAL_WORK_REQUESTED:
        transition(
            complaint,
            ComplaintStatus.INVESTIGATION,
            actor=officer,
            note=note or "Additional work started.",
            request=request,
        )
    else:
        if complaint.status == ComplaintStatus.OFFICER_ASSIGNED:
            accept_complaint(complaint, officer=officer, request=request)
        transition(
            complaint,
            ComplaintStatus.INVESTIGATION,
            actor=officer,
            note=note or "Field investigation started.",
            request=request,
        )
    notification_service.notify_citizen(
        complaint,
        NotificationType.INVESTIGATION_STARTED,
        f"Investigation started for {complaint.complaint_id}",
        "The department has started working on your complaint.",
    )
    return complaint


def submit_resolution(
    complaint: Complaint,
    *,
    officer,
    description: str,
    images: list[ComplaintImage],
    request=None,
) -> Complaint:
    from core.constants import EVIDENCE_REQUIRED_CATEGORIES

    if complaint.evidence_required and not images:
        raise ValidationError({"images": "Resolution photographs are mandatory for this category."})
    if not description.strip():
        raise ValidationError({"resolution_description": "Describe the work that was completed."})
    if complaint.status not in (
        ComplaintStatus.INVESTIGATION,
        ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
        ComplaintStatus.AI_VERIFIED,
    ):
        raise InvalidTransition(
            f"Resolution evidence can only be submitted while investigating (current: {complaint.status})."
        )

    with transaction.atomic():
        complaint.resolution_description = description.strip()
        complaint.resolution_submitted_at = timezone.now()
        complaint.save(update_fields=["resolution_description", "resolution_submitted_at", "updated_at"])
        if complaint.status == ComplaintStatus.AI_VERIFIED:
            complaint.record_status(
                ComplaintStatus.RESOLUTION_SUBMITTED,
                actor=officer,
                note="New resolution evidence submitted after verification.",
            )
        elif complaint.status == ComplaintStatus.ADDITIONAL_WORK_REQUESTED:
            complaint.record_status(
                ComplaintStatus.INVESTIGATION,
                actor=officer,
                note="Additional work completed; resubmitting evidence.",
            )
            complaint.record_status(
                ComplaintStatus.RESOLUTION_SUBMITTED,
                actor=officer,
                note="Resolution evidence submitted.",
            )
        else:
            _assert_transition(complaint, ComplaintStatus.RESOLUTION_SUBMITTED)
            complaint.record_status(
                ComplaintStatus.RESOLUTION_SUBMITTED,
                actor=officer,
                note="Resolution evidence submitted.",
            )
    record_audit(
        request,
        "RESOLUTION_SUBMITTED",
        user=officer,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"images": len(images), "evidence_required": complaint.evidence_required},
    )
    notification_service.notify_citizen(
        complaint,
        NotificationType.RESOLUTION_UPLOADED,
        f"Resolution evidence uploaded for {complaint.complaint_id}",
        "The department has uploaded photographs of the completed work. AI verification is next.",
    )
    notification_service.notify_super_admins(
        NotificationType.RESOLUTION_APPROVAL_PENDING,
        f"Resolution pending approval: {complaint.complaint_id}",
        f"{complaint.title} is awaiting AI verification and officer approval.",
        complaint=complaint,
    )
    return complaint


def approve_resolution(complaint: Complaint, *, officer, note: str = "", request=None) -> Complaint:
    from image_verification.models import VerificationRun

    run = complaint.verification_runs.order_by("-created_at").first()
    if run is None:
        raise WorkflowError("AI verification must run before a resolution can be approved.")
    if run.status == "NOT_RESOLVED":
        raise WorkflowError(
            "AI verification reports the issue as not resolved. Request additional work instead."
        )
    if complaint.status not in (ComplaintStatus.AI_VERIFIED, ComplaintStatus.RESOLUTION_SUBMITTED):
        raise InvalidTransition(
            f"Only a verified resolution can be approved (current: {complaint.status})."
        )

    with transaction.atomic():
        run.decision = VerificationRun.Decision.APPROVED
        run.reviewed_by = officer
        run.reviewed_at = timezone.now()
        run.review_note = note[:500]
        run.save(update_fields=["decision", "reviewed_by", "reviewed_at", "review_note", "updated_at"])

        complaint.approved_by = officer
        complaint.resolution_approved_at = timezone.now()
        complaint.save(update_fields=["approved_by", "resolution_approved_at", "updated_at"])
        if complaint.status == ComplaintStatus.RESOLUTION_SUBMITTED:
            _assert_transition(complaint, ComplaintStatus.AI_VERIFIED)
            complaint.record_status(
                ComplaintStatus.AI_VERIFIED, actor=officer, note="Verification completed."
            )
        transition(
            complaint,
            ComplaintStatus.COMPLETED,
            actor=officer,
            note=note or "Resolution approved by the department.",
            notify=False,
            request=request,
        )
    record_audit(
        request,
        "RESOLUTION_APPROVED",
        user=officer,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"verification": run.status, "confidence": run.confidence},
    )
    department_name = complaint.department.name if complaint.department else "Municipal Corporation"
    notification_service.notify_citizen(
        complaint,
        NotificationType.COMPLAINT_COMPLETED,
        f"{complaint.complaint_id} has been resolved",
        (
            f"Department: {department_name}\n"
            f"Resolution status: Completed\n"
            f"AI verification: {run.get_status_display()}\n\n"
            "Your complaint resolution photographs are now available."
        ),
        metadata={"verification_status": run.status, "confidence": run.confidence},
    )
    return complaint


def request_additional_work(
    complaint: Complaint, *, officer, note: str = "", request=None
) -> Complaint:
    if not note.strip():
        raise ValidationError({"note": "Explain what additional work is required."})
    transition(
        complaint,
        ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
        actor=officer,
        note=note,
        request=request,
    )
    notification_service.notify_citizen(
        complaint,
        NotificationType.ADDITIONAL_WORK_REQUESTED,
        f"Additional work requested for {complaint.complaint_id}",
        "The department has identified more work required before the complaint can be closed.",
    )
    notification_service.notify_officer(
        officer,
        complaint,
        NotificationType.ADDITIONAL_WORK_REQUESTED,
        f"Additional work logged for {complaint.complaint_id}",
        note,
    )
    return complaint


def reject_complaint(complaint: Complaint, *, actor, reason: str, request=None) -> Complaint:
    if not reason.strip():
        raise ValidationError({"reason": "A rejection reason is required."})
    transition(
        complaint,
        ComplaintStatus.REJECTED,
        actor=actor,
        note=reason,
        request=request,
    )
    record_audit(
        request,
        "COMPLAINT_REJECTED",
        user=actor,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"reason": reason[:200]},
    )
    return complaint


def reopen_complaint(complaint: Complaint, *, citizen, reason: str, request=None) -> Complaint:
    if complaint.citizen_id != citizen.id:
        raise PermissionDenied("You can only reopen your own complaints.")
    if complaint.status not in (ComplaintStatus.COMPLETED, ComplaintStatus.REJECTED):
        raise WorkflowError("Only completed or rejected complaints can be reopened.")
    if not reason.strip():
        raise ValidationError({"reason": "Tell us why the issue is not resolved."})
    with transaction.atomic():
        complaint.reopened_count += 1
        complaint.last_reopened_at = timezone.now()
        complaint.completed_at = None
        complaint.save(update_fields=["reopened_count", "last_reopened_at", "completed_at", "updated_at"])
        complaint.record_status(
            ComplaintStatus.REOPENED,
            actor=citizen,
            note=reason,
            metadata={"reopened_count": complaint.reopened_count},
        )
        complaint.record_status(
            ComplaintStatus.INVESTIGATION,
            actor=citizen,
            note="Reopened for re-investigation.",
        )
    record_audit(
        request,
        "COMPLAINT_REOPENED",
        user=citizen,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"reason": reason[:200]},
    )
    if complaint.department:
        notification_service.notify_department(
            complaint.department,
            NotificationType.COMPLAINT_REOPENED,
            f"Complaint reopened: {complaint.complaint_id}",
            f"The citizen reports the issue is not resolved: {reason[:200]}",
            complaint=complaint,
        )
    notification_service.notify_super_admins(
        NotificationType.COMPLAINT_REOPENED,
        f"Reopened: {complaint.complaint_id}",
        reason,
        complaint=complaint,
    )
    return complaint


def record_feedback(
    complaint: Complaint, *, citizen, satisfied: bool, message: str = "", reopen: bool = False, request=None
) -> CitizenFeedback:
    if complaint.citizen_id != citizen.id:
        raise PermissionDenied("You can only review your own complaints.")
    if complaint.status != ComplaintStatus.COMPLETED:
        raise WorkflowError("Feedback can be submitted once the complaint is completed.")
    feedback = CitizenFeedback.objects.create(
        complaint=complaint, citizen=citizen, satisfied=satisfied, message=message.strip()
    )
    record_audit(
        request,
        "CITIZEN_FEEDBACK",
        user=citizen,
        entity_type="Complaint",
        entity_id=complaint.complaint_id,
        metadata={"satisfied": satisfied, "reopen_requested": reopen},
    )
    if complaint.department:
        notification_service.notify_department(
            complaint.department,
            NotificationType.CITIZEN_FEEDBACK,
            f"Citizen feedback on {complaint.complaint_id}",
            ("Citizen confirmed the resolution." if satisfied else f"Citizen reports the issue remains: {message[:180]}"),
            complaint=complaint,
        )
    if reopen or not satisfied:
        if reopen:
            feedback.reopened = True
            feedback.save(update_fields=["reopened"])
            reopen_complaint(complaint, citizen=citizen, reason=message or "Citizen reports the issue is unresolved.", request=request)
        notification_service.notify_super_admins(
            NotificationType.CITIZEN_FEEDBACK,
            f"Escalation: {complaint.complaint_id}",
            message or "Citizen is not satisfied with the resolution.",
            complaint=complaint,
        )
    return feedback


def add_remark(complaint: Complaint, *, officer, body: str, is_internal: bool = True) -> OfficerRemark:
    if not body.strip():
        raise ValidationError({"body": "Remark cannot be empty."})
    return OfficerRemark.objects.create(
        complaint=complaint, officer=officer, body=body.strip(), is_internal=is_internal
    )


def sla_due_at(complaint: Complaint):
    return complaint.created_at + timedelta(hours=SLA_HOURS[complaint.priority])


__all__ = [
    "InvalidTransition",
    "WorkflowError",
    "transition",
    "assign_department",
    "assign_officer",
    "accept_complaint",
    "start_investigation",
    "submit_resolution",
    "approve_resolution",
    "request_additional_work",
    "reject_complaint",
    "reopen_complaint",
    "record_feedback",
    "add_remark",
    "sla_due_at",
]
